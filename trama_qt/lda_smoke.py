"""Linear discriminant analysis on the real Qt window:
``python -m trama_qt.lda_smoke FOLDER [--dark] [--size 1024x768]``, or from the portable
``Trama.exe --smoke FOLDER --only qt-lda [--theme dark] [--size 1024x768]``.

Conventions of ``python -m trama_qt --smoke``: the real screen, preferences in a temporary folder, synthetic data
only, English then Italian. In each language the window imports the delivered CSV files with File → Import, excludes X
in S24 and AltY in E07 on the sheets, picks the analysis in the catalog of Analyze and runs both priors with the fold
validation, the new cases sheet and the linked graph. Every result page is exported with File → Export and the numbers
read back from those CSV files are compared with atteso.json. On the way a missing fold column is refused on its page
before any worker starts, a partition that leaves a class out is refused by the worker, Tab, Shift+Tab, F1, Enter and
Esc are tried, every stored digit is looked for on screen and on the clipboard (whose text is put back), a point of the
graph opens its row in the right sheet, the graph is exported as PNG, SVG and PDF, two classes are drawn on one axis,
an edit of the new cases and a new graph title fit nothing, an edited cell fits the samples that hold it, a long
calculation is cancelled and the project is saved and reopened.

Writes into FOLDER: ``<lang>-*.png``; in the first language also ``csv/``, ``finestra.json``, ``scartate.json``,
``punteggi.png``, ``punteggi.svg``, ``punteggi.pdf`` and ``lda.alab``; ``report.txt`` and ``status.txt``. Exit code 0
on PASS, 1 on FAIL.

``extract(FOLDER)`` is the window half of ``tests/lda_adapter.py``: both priors from the exported CSV files.
"""
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import traceback
from unittest import mock

os.environ.setdefault("MPLBACKEND", "QtAgg")  # before pyplot can be imported anywhere

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from analisi import lda as engine  # noqa: E402
from analisi import lda_plot as plot  # noqa: E402

from .elastic_net_smoke import _load, _size, choose  # noqa: E402
from .huber_smoke import HuberSmoke, _application, compare  # noqa: E402
from .smoke import LANGUAGES, Smoke  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tests" / "data" / "lda"
SHEETS = ("stima", "nuovi")
PAGES = ("data", "options", "validation", "new-cases")


def fill(dialog, recipe, linked=False):
    """Write ``recipe`` through the widgets of the editor."""
    editor = dialog.lda
    choose(editor.target, recipe[engine.CLASS])
    editor.predictors.set_values(recipe[engine.PREDICTORS])
    choose(editor.labels, recipe.get(engine.ROW_LABELS) or "")
    choose(editor.priors, recipe.get(engine.PRIORS, engine.EMPIRICAL))
    editor.validate.setChecked(bool(recipe.get(engine.VALIDATE)))
    choose(editor.fold, recipe.get(engine.FOLD) or "")
    editor.linked.setChecked(linked)
    choose(editor.sheet, recipe.get(engine.SHEET) or "")
    if recipe.get(engine.SHEET):
        for name, column in recipe[engine.COLUMNS].items():
            choose(editor._boxes()[name], column)
        choose(editor.sheet_labels, recipe.get(engine.SHEET_LABELS) or "")


class DiscriminantSmoke(HuberSmoke):
    """The window driver of the Huber smoke (import, dialogs, exports, screenshots) with the steps of this analysis."""

    action = "lda"
    model = engine
    graph_method = plot.METHOD

    def __init__(self, folder, dark=False, size=None):
        Smoke.__init__(self, folder)
        self.dark, self.size, self.saved = dark, size, None
        self.adapter = _load("lda_adapter_smoke", ROOT / "tests" / "lda_adapter.py")

    # -- driving -----------------------------------------------------------------------------------------------------
    def pick(self, dialog):
        from .labels import method_label
        dialog.query.setText(method_label(self.model.METHOD))
        items = [dialog.methods.topLevelItem(group).child(row)
                 for group in range(dialog.methods.topLevelItemCount())
                 for row in range(dialog.methods.topLevelItem(group).childCount())]
        dialog._picked(next(item for item in items if item.data(0, Qt.ItemDataRole.UserRole) == self.model.METHOD))

    def keys(self, dialog):
        """Tab, Shift+Tab and F1 on the first page (the driver of the Huber smoke, on this editor)."""
        with mock.patch.object(dialog, "huber", mock.Mock(response=dialog.lda.target)):
            super().keys(dialog)

    def script(self, recipe, linked=False, record=False):
        def script(dialog):
            from PySide6.QtTest import QTest
            self.pick(dialog)
            fill(dialog, recipe, linked)
            if not record:
                dialog.accept()
                self.expect(dialog.result is not None, f"the dialog was refused: {dialog.banner.text()!r}")
                return True
            choose(dialog.lda.fold, "")
            dialog.accept()
            self.expect(dialog.result is None and dialog.error_field == engine.FOLD and dialog.tabs.currentIndex() == 2
                        and dialog.focusWidget() is dialog.lda.fold, "no fold column was not refused on its field")
            self.shot(dialog, "dialog-fold-refused")
            self.note(f"refused in the dialog: {dialog.banner.text()}")
            fill(dialog, recipe, linked)
            self.expect(not dialog.banner.isVisible(), "the correction did not clear the banner")
            for index, name in enumerate(PAGES):
                dialog.tabs.setCurrentIndex(index)
                self.shot(dialog, f"dialog-{name}")
            self.note(f"dialog {dialog.width()}×{dialog.height()} logical pixels")
            self.keys(dialog)
            dialog.tabs.setCurrentIndex(3)
            dialog.lda.mapping.setFocus()
            QTest.keyClick(dialog.lda.mapping, Qt.Key.Key_Return)
            self.expect(dialog.result is not None, "Enter did not run the analysis")
            return True
        return script

    def analyse(self, recipe, linked=False, record=False, sheet="stima"):
        window = self.window
        window.open_sheet(("data", sheet))
        self.ask(window.actions[self.action].trigger, self.script(recipe, linked, record))
        run = next(item for item in reversed(window.project.runs) if item.method == self.model.METHOD)
        self.expect(run.calculation_error is None and run.result is not None, f"error: {run.calculation_error}")
        return run

    def exclude(self, title, row, column):
        window = self.window
        window.open_sheet(("data", title))
        position = list(window.project.tables[title].raw.columns).index(column)
        window.sheet.setCurrentIndex(window.sheet.model().index(row, position))
        window.toggle_exclusion()
        self.app.processEvents()
        self.wait()

    # -- both priors, from the exported files ------------------------------------------------------------------------
    def export_pages(self, run, folder):
        """File → Export of every result page of ``run``; the case and the discarded rows read back from the files."""
        window = self.window
        folder.mkdir(parents=True, exist_ok=True)
        window.open_sheet(("result", window.project.runs.index(run)))
        for position, title in enumerate(run.result.tables):
            window.result_tabs.setCurrentIndex(position)
            self.save_as(window.export, folder / f"{title}.csv")
        tables = self.adapter.from_csv(folder)
        return self.adapter.case(tables), [self.adapter.discarded(tables),
                                           self.adapter.discarded(tables, engine.EXTERNAL)]

    def cases(self, folder, empirical):
        found = {}
        for name, priors in self.adapter.CASES.items():
            run = empirical if priors == engine.EMPIRICAL else self.analyse(self.adapter.recipe(priors))
            found[name] = self.export_pages(run, folder / name)
        return {name: case for name, (case, _) in found.items()}, {name: rows for name, (_, rows) in found.items()}

    # -- steps -------------------------------------------------------------------------------------------------------
    def refused_by_the_worker(self):
        """A class that lies in one fold only: the dialog opens again on the fold, no result is added."""
        window, seen = self.window, []
        frame = window.project.tables["stima"].raw.copy()
        frame.attrs.clear()
        first = frame["Classe"].iloc[0]
        frame.loc[frame["Classe"] == first, "Fold"] = 2
        window.project.add_tables({"partizione": frame})
        recipe = self.adapter.recipe()

        def script(dialog):
            if not seen:
                seen.append(None)
                return self.script(recipe)(dialog)
            seen.append((dialog.error_field, dialog.banner.text(), dialog.lda.options() == recipe))
            self.shot(dialog, "dialog-partition-refused")
            return False
        runs = len(window.project.runs)
        window.open_sheet(("data", "partizione"))
        self.ask(window.actions[self.action].trigger, script)
        self.expect(len(seen) == 2 and seen[1][0] == engine.FOLD and seen[1][2] and "2" in seen[1][1]
                    and str(first) in seen[1][1] and len(window.project.runs) == runs, f"wrong partition: {seen}")
        self.note(f"class in one fold only: {seen[-1]}")

    def predictor_rows_on_error(self):
        """A collinear predictor reopens the styled list on the offending field."""
        window, seen = self.window, []
        frame = window.project.tables["stima"].raw.copy()
        frame.attrs.clear()
        frame["Copia"] = 2 * frame["X"]
        window.project.add_tables({"doppio": frame})
        recipe = {**self.adapter.recipe(sheet=None), engine.PREDICTORS: ["X", "Y", "Copia"]}

        def script(dialog):
            if not seen:
                seen.append(None)
                return self.script(recipe)(dialog)
            listing = dialog.lda.predictors.list
            self.shot(dialog, "dialog-predictors-refused")
            rows = [listing.visualItemRect(listing.item(i)) for i in range(listing.count())]
            self.expect(len(rows) >= 3 and all(a.bottom() < b.top() for a, b in zip(rows, rows[1:])),
                        f"overlapping predictor rows: {rows}")
            self.expect(dialog.lda.predictors.values() == recipe[engine.PREDICTORS], "predictor order changed")
            seen.append(dialog.error_field)
            return False

        runs = len(window.project.runs)
        window.open_sheet(("data", "doppio"))
        self.ask(window.actions[self.action].trigger, script)
        self.expect(seen == [None, engine.PREDICTORS] and len(window.project.runs) == runs,
                    f"unexpected collinearity result: {seen}")

    def escape(self):
        from PySide6.QtTest import QTest
        window, runs = self.window, len(self.window.project.runs)

        def script(dialog):
            self.pick(dialog)
            fill(dialog, self.adapter.recipe())
            QTest.keyClick(dialog, Qt.Key.Key_Escape)
            self.expect(dialog.result is None, "Esc left a result")
            return False
        window.open_sheet(("data", "stima"))
        self.ask(window.actions[self.action].trigger, script)
        self.expect(len(window.project.runs) == runs, "Esc added a result")

    def digits(self, run):
        window, tables, checked = self.window, run.result.tables, 0
        window.open_sheet(("result", window.project.runs.index(run)))
        for position, (title, frame) in enumerate(tables.items()):
            window.result_tabs.setCurrentIndex(position)
            model = window.result_tabs.currentWidget().model()
            for column, header in enumerate(frame.columns, start=1):
                if not pd.api.types.is_float_dtype(frame[header]):
                    continue
                for row, value in enumerate(frame[header]):
                    if np.isfinite(value):
                        checked += 1
                        shown = model.display_text(row, column).replace(",", ".")
                        self.expect(float(shown) == value, f"{title} {header} row {row + 1}: {shown!r} for {value!r}")
        self.note(f"{checked} numbers: every stored digit on screen")
        window.result_tabs.setCurrentIndex(list(tables).index(engine.MEANS))
        view, clipboard = window.result_tabs.currentWidget(), QApplication.clipboard()
        kept = clipboard.text()
        view.setCurrentIndex(view.model().index(1, 2))
        view.copy()
        copied = (clipboard.text().splitlines() or [""])[-1].replace(",", ".")
        clipboard.setText(kept)
        if self.expect(copied, "Copy left the clipboard empty (a locked Windows session has no clipboard)"):
            self.expect(float(copied) == tables[engine.MEANS].iloc[1, 1], f"a mean copied as {copied!r}")
            self.note(f"Copy: {copied}, every stored digit; the earlier clipboard text was put back")

    def _graph(self, parent):
        return next(i for i, item in enumerate(self.window.project.runs)
                    if item.method == self.graph_method and item.source.analysis_id == parent.uid)

    def graph(self, first, run):
        window, project, fits = self.window, self.window.project, engine.STATS["fits"]
        index = self._graph(run)
        for identifier, sheet in (("S03", "stima"), ("E03", "nuovi")):  # row 3 of both sheets
            window.open_sheet(("graph", index))
            self.wait()
            meta = getattr(project.runs[index].result.figure, plot.ATTR_DATA)
            window.page.lda_select(meta["names"].index(identifier))
            self.shot(window, f"graph-{sheet}")
            window.page.lda_row_action.trigger()
            self.app.processEvents()
            rows = sorted({item.row() for item in window.sheet.selectionModel().selectedRows()})
            self.expect(window.selected == ("data", sheet) and rows == [2], f"{identifier}: {window.selected} {rows}")
            self.shot(window, f"source-{sheet}")
        window.open_sheet(("graph", index))
        self.wait()
        window.page.lda_select(None)
        if first:
            for suffix in ("png", "svg", "pdf"):
                self.save_as(window.export, self.folder / f"punteggi.{suffix}")
        chart = project.runs[index]
        project.apply_format(chart, {**(chart.style or {}), "title": "LDA"})
        window.show_sheet("graph", index)
        self.wait()
        self.expect(project.runs[index].result.figure.axes[0].get_title() == "LDA", "title not applied")
        self.expect(engine.STATS["fits"] == fits, "the graph fitted again")
        self.note("S03 and E03 open row 3 of their own sheet; graph, title and exports: 0 fits")

    def two_classes(self):
        window = self.window
        frame = window.project.tables["stima"].raw.copy()
        frame.attrs.clear()
        labels = list(dict.fromkeys(frame["Classe"].dropna()))[:2]
        window.project.add_tables({"due": frame[frame["Classe"].isin(labels)].reset_index(drop=True)})
        run = self.analyse(self.adapter.recipe(), linked=True, sheet="due")
        self.expect("LD2" not in run.result.tables[engine.SCORES], "a second axis was invented")
        window.open_sheet(("graph", self._graph(run)))
        self.wait()
        self.shot(window, "graph-one-axis")

    def work_counts(self, run):
        """Which changes fit again: never the new cases or the graph; an estimation cell, the samples that hold it."""
        window, fits = self.window, engine.STATS["fits"]
        index = window.project.runs.index(run)
        external = lambda: run.result.tables[engine.EXTERNAL].copy()  # noqa: E731
        before = external()
        window.open_sheet(("data", "nuovi"))
        window.edit_cell("nuovi", 0, 2, "9")
        self.wait()
        run = window.project.runs[index]
        self.expect(not external().equals(before) and engine.STATS["fits"] == fits, "new cases edited: wrong or refitted")
        window.undo()
        self.wait()
        means = run.result.tables[engine.MEANS]
        window.open_sheet(("data", "stima"))
        window.edit_cell("stima", 0, 2, "1.5")
        self.wait()
        self.expect(not run.result.tables[engine.MEANS].equals(means) and engine.STATS["fits"] == fits + 3,
                    f"an edited cell fitted {engine.STATS['fits'] - fits} times")
        window.undo()
        self.wait()
        self.expect(run.result.tables[engine.MEANS].equals(means) and engine.STATS["fits"] == fits + 3,
                    "undo did not restore the fits from the cache")
        self.note("new cases edited: 0 fits; estimation cell edited: 3 fits (the model and two of three folds) shared "
                  "by both priors; undo: 0 fits")

    def cancel(self):
        window = self.window
        rng = np.random.default_rng(1)
        rows, names = 900_000, [f"P{i + 1}" for i in range(12)]
        code = rng.integers(0, 6, rows)
        frame = pd.DataFrame(rng.normal(size=(rows, len(names))) + 0.4 * code[:, None], columns=names)
        frame["G"], frame["F"] = np.array(list("ABCDEF"))[code], rng.integers(1, 11, rows)
        window.project.add_tables({"lungo": frame})
        runs, cached = len(window.project.runs), len(engine._CACHE)
        recipe = {engine.CLASS: "G", engine.PREDICTORS: names, engine.VALIDATE: True, engine.FOLD: "F"}
        window.open_sheet(("data", "lungo"))
        with mock.patch.object(engine, "estimate", wraps=engine.estimate) as estimated:
            self.ask(window.actions[self.action].trigger, self.script(recipe), wait=False)
            end = time.monotonic() + 60
            while window.job is not None and not estimated.called and time.monotonic() < end:
                self.app.processEvents()
                time.sleep(.005)
            if not self.expect(window.job is not None, "the long calculation ended before it could be cancelled"):
                return
            pressed = time.perf_counter()
            window.cancel_calculation()
            self.wait()
        latency = time.perf_counter() - pressed
        self.expect(len(window.project.runs) == runs, "cancel left a result")
        self.note(f"{rows:,} rows × {len(names)} predictors × 10 folds cancelled from the window during the fits: "
                  f"stopped in {latency * 1000:.0f} ms, no result; whole fits kept by the cache: "
                  f"{len(engine._CACHE) - cached}")

    def reopen(self, run):
        from .window import MainWindow
        other = MainWindow()
        other.error = lambda error: self.problem(f"error shown on reopen: {error}")
        other.show()
        try:
            fits = self.model.STATS["fits"]
            other.open_path(self.saved)
            self.wait(other)
            for index, item in enumerate(other.project.runs):
                other.open_sheet(("graph" if item.method == self.graph_method else "result", index))
                self.wait(other)
            self.expect(self.model.STATS["fits"] == fits, "reopening a valid project fitted again")
            again = next(item for item in other.project.runs if item.options == run.options)
            self.expect(self.adapter.case(again.result) == self.adapter.case(run.result), "reopened numbers differ")
            self.expect(all(item.result.figure is not None for item in other.project.runs
                            if item.method == self.graph_method), "reopened without the graph")
            self.shot(other, "reopened")
            self.note("saved and reopened: same numbers, recipe, map and graph; 0 fits")
        finally:
            other.project.dirty = False
            other.close()
            other.deleteLater()
            self.app.processEvents()

    # -- runs --------------------------------------------------------------------------------------------------------
    def open_window(self, language):
        with mock.patch("trama_qt.huber_smoke.DATA", DATA), mock.patch("trama_qt.huber_smoke.SHEETS", SHEETS):
            window = super().open_window(language)
        engine.clear_cache()
        self.exclude("stima", *self.adapter.EXCLUDED_TRAINING)
        self.exclude("nuovi", *self.adapter.EXCLUDED_NEW)
        return window

    def run_language(self, language):
        first = language == LANGUAGES[0]
        window = self.open_window(language)
        try:
            self.note(f"window {window.width()}×{window.height()} logical pixels")
            self.escape()
            self.refused_by_the_worker()
            run = self.analyse(self.adapter.recipe(), linked=True, record=True)
            window.open_sheet(("result", window.project.runs.index(run)))
            for position in range(window.result_tabs.count()):
                window.result_tabs.setCurrentIndex(position)
                self.shot(window, f"page-{position + 1}")
            self.digits(run)
            self.graph(first, run)
            with tempfile.TemporaryDirectory() as temporary:
                document, discarded = self.cases(self.folder / "csv" if first else Path(temporary), run)
            if first:
                for name, content in (("finestra", document), ("scartate", discarded)):
                    (self.folder / f"{name}.json").write_text(
                        json.dumps(content, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
            expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
            self.expect(compare(expected, document), "the exported numbers differ from atteso.json")
            self.note("both priors read back from the exported CSV files: within 1e-7 of atteso.json")
            self.note(f"discarded rows: {discarded['empiriche']}")
            self.work_counts(run)
            if first:
                self.saved = self.folder / "lda.alab"
                window.project.save(self.saved)
                self.reopen(run)
            self.two_classes()
            self.predictor_rows_on_error()
            self.cancel()
        except Exception:  # noqa: BLE001 - the report must say what broke, then the next language runs.
            self.problem("stopped:\n" + traceback.format_exc())
        finally:
            self.close_window()

    def report(self):
        status = super().report()
        path = self.folder / "report.txt"
        text = path.read_text(encoding="utf-8").replace("Huber regression smoke", self.model.METHOD + " smoke")
        path.write_text(text, encoding="utf-8")
        return status


def extract(folder):
    """Both priors computed in the window and read back from the CSV files it exports into ``folder``."""
    with tempfile.TemporaryDirectory() as config, tempfile.TemporaryDirectory() as shots, \
            mock.patch.dict(os.environ, {"APPDATA": config, "XDG_CONFIG_HOME": config}):
        _application()
        smoke = DiscriminantSmoke(shots)
        smoke.open_window("en")
        try:
            document, discarded = smoke.cases(Path(folder), smoke.analyse(smoke.adapter.recipe()))
        finally:
            smoke.close_window()
    if smoke.problems:
        raise RuntimeError("\n".join(smoke.problems))
    for name, rows in discarded.items():
        print(f"{name}: discarded {rows}")
    return document


def run(folder, languages=LANGUAGES, dark=False, size=None):
    from analisi.i18n import active_language, set_language
    from . import theme
    smoke = DiscriminantSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
    previous = active_language()
    try:
        for language in languages:
            smoke.run_language(language)
    finally:
        set_language(previous)
        theme.install_qt_translations(smoke.app, previous)
    return smoke.report()


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    size = argv[argv.index("--size") + 1] if "--size" in argv and argv.index("--size") + 1 < len(argv) else None
    folders = [argument for argument in argv if not argument.startswith("--") and argument != size]
    if len(folders) != 1:
        print("Usage: python -m trama_qt.lda_smoke FOLDER [--dark] [--size 1024x768]")
        return 2
    with tempfile.TemporaryDirectory() as config, \
            mock.patch.dict(os.environ, {"APPDATA": config, "XDG_CONFIG_HOME": config}):
        _application("--dark" in argv)
        status = run(folders[0], dark="--dark" in argv, size=size)
    print(f"Linear discriminant analysis smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
