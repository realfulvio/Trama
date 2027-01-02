"""Regularized discriminant analysis on the real Qt window:
``python -m trama_qt.rda_smoke FOLDER [--dark] [--size 1024x768]``, or from the portable
``Trama.exe --smoke FOLDER --only qt-rda [--theme dark] [--size 1024x768]``.

Same conventions and window driver as the linear analysis (real screen, temporary preferences, synthetic data, English
then Italian). In each language the delivered CSV files are imported, the analysis is picked in the catalog of Analyze
and the seven fixed cases and the automatic choice are run, exported page by page and read back from the CSV files:
``finestra.json`` and ``finestra-it.json`` are the documents the delivered verifier reads. On the way: a wrong ``a``
refused on its field, a singular class refused by the worker and accepted once ``b`` is raised, the list of the
predictors under the error banner, Tab, Shift+Tab, F1, Enter, Esc, the close button and a double click on Run, every
digit on screen and on the clipboard, the loss graph with a winner, with a gap and with no winner, the work done after
each kind of edit, a long calculation cancelled, the project saved and reopened.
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

from analisi import lda, rda, rda_plot  # noqa: E402

from .ancova_panels import shown_number  # noqa: E402
from .elastic_net_smoke import _load, _size  # noqa: E402
from .huber_smoke import HuberSmoke, _application  # noqa: E402
from .lda_smoke import PAGES, ROOT, DiscriminantSmoke, fill as fill_linear  # noqa: E402
from .smoke import LANGUAGES, Smoke  # noqa: E402


def fill(dialog, recipe, linked=False):
    """Write ``recipe`` through the widgets of the editor."""
    editor = dialog.lda
    fill_linear(dialog, recipe, linked)
    editor.share.setText(shown_number(recipe[rda.SHARE]))
    editor.sphere.setText(shown_number(recipe[rda.SPHERE]))
    editor.automatic.setChecked(bool(recipe.get(rda.AUTOMATIC)))


class RegularizedSmoke(DiscriminantSmoke):
    action = "rda"
    model = rda
    graph_method = rda_plot.METHOD

    def __init__(self, folder, dark=False, size=None):
        Smoke.__init__(self, folder)
        self.dark, self.size, self.saved = dark, size, None
        self.adapter = _load("rda_adapter_smoke", ROOT / "tests" / "rda_adapter.py")

    def open_window(self, language):
        sheets = (*self.adapter.sheets(), *self.adapter.sheets(True))
        with mock.patch("trama_qt.huber_smoke.DATA", self.adapter.DATA), \
                mock.patch("trama_qt.huber_smoke.SHEETS", sheets):
            window = HuberSmoke.open_window(self, language)
        rda.clear_cache()
        return window

    def place(self, run):
        """The position of ``run``: two cases have the same recipe, so equality does not tell them apart."""
        return next(index for index, item in enumerate(self.window.project.runs) if item is run)

    def work(self, step, expected, what):
        """Run ``step`` and compare the (samples, factors, candidates) it computed."""
        before = tuple(rda.STATS.values())
        step()
        self.wait()
        found = tuple(now - then for now, then in zip(rda.STATS.values(), before))
        self.expect(found == expected, f"{what}: computed {found} instead of {expected}")
        self.note(f"{what}: samples, factors, candidates = {found}")

    # -- dialog ------------------------------------------------------------------------------------------------------
    def script(self, recipe, linked=False, record=False):
        def script(dialog):
            from PySide6.QtTest import QTest
            self.pick(dialog)
            fill(dialog, recipe, linked)
            if not record:
                dialog.run_button.click()
                dialog.run_button.click()  # a hasty second click starts nothing else
                self.expect(dialog.result is not None, f"the dialog was refused: {dialog.banner.text()!r}")
                return True
            editor = dialog.lda
            fill(dialog, recipe | {rda.AUTOMATIC: False}, linked)
            dialog.tabs.setCurrentIndex(1)
            self.shot(dialog, "dialog-options-fixed")
            editor.share.setText("1,5")
            dialog.tabs.setCurrentIndex(0)
            dialog.accept()
            self.expect(dialog.result is None and dialog.error_field == rda.SHARE and dialog.tabs.currentIndex() == 1
                        and dialog.focusWidget() is editor.share, "a = 1.5 was not refused on its field")
            self.shot(dialog, "dialog-share-refused")
            self.note(f"refused in the dialog: {dialog.banner.text()}")
            fill(dialog, recipe, linked)
            self.expect(not dialog.banner.isVisible(), "the correction did not clear the banner")
            self.expect([widget.isEnabled() for widget in (editor.share, editor.sphere, editor.automatic, editor.linked)]
                        == [False, False, True, True], "a control without effect is enabled")
            for index, name in enumerate(PAGES):
                dialog.tabs.setCurrentIndex(index)
                self.shot(dialog, f"dialog-{name}")
            self.note(f"dialog {dialog.width()}×{dialog.height()} logical pixels")
            self.keys(dialog)
            dialog.tabs.setCurrentIndex(2)
            editor.automatic.setFocus()
            QTest.keyClick(editor.automatic, Qt.Key.Key_Return)
            self.expect(dialog.result is not None, "Enter did not run the analysis")
            return True
        return script

    def escape(self):
        from PySide6.QtTest import QTest
        window, runs = self.window, len(self.window.project.runs)
        for leave in (lambda dialog: QTest.keyClick(dialog, Qt.Key.Key_Escape), lambda dialog: dialog.close()):
            def script(dialog, leave=leave):
                self.pick(dialog)
                fill(dialog, self.adapter.recipe())
                leave(dialog)
                self.expect(dialog.result is None, "Esc or the close button left a result")
                return False
            window.open_sheet(("data", "stima"))
            self.ask(window.actions[self.action].trigger, script)
        self.expect(len(window.project.runs) == runs, "Esc or the close button added a result")

    def refused_by_the_worker(self):
        """A singular class: the dialog opens again on b; raising b in that same dialog gives the model."""
        window, seen = self.window, []
        recipe = self.adapter.recipe(0.0, 0.0, collinear=True) | {lda.VALIDATE: False}

        def script(dialog):
            if not seen:
                seen.append(None)
                return self.script(recipe)(dialog)
            seen.append((dialog.error_field, dialog.tabs.currentIndex(), dialog.banner.text()))
            self.expect(dialog.focusWidget() is dialog.lda.sphere, "the focus is not on b")
            self.shot(dialog, "dialog-singular-refused")
            dialog.lda.sphere.setText(shown_number(0.5))
            self.expect(not dialog.banner.isVisible(), "the correction did not clear the banner")
            dialog.accept()
            return True
        runs = len(window.project.runs)
        window.open_sheet(("data", "stima-collineare"))
        self.ask(window.actions[self.action].trigger, script)
        self.expect(len(seen) == 2 and seen[1][:2] == (rda.SPHERE, 1) and "Zeta" in seen[1][2]
                    and len(window.project.runs) == runs + 1 and window.project.runs[-1].calculation_error is None,
                    f"singular class: {seen}")
        self.note(f"singular class: {seen[-1]}; accepted with b = 0.5")

    def add(self, title, change):
        frame = self.window.project.tables["stima"].raw.copy()
        frame.attrs.clear()
        frame[["X", "Y"]] = frame[["X", "Y"]].astype(float)
        change(frame)
        self.window.project.add_tables({title: frame})

    def predictor_rows_on_error(self):
        """Classes without any variance reopen the dialog on the predictors, whose rows stay apart."""
        window, seen = self.window, []

        def constant(frame):
            frame[["X", "Y"]] = frame.groupby("Classe")[["X", "Y"]].transform("first")
            frame["Z"] = frame["X"] - frame["Y"]
        self.add("costanti", constant)
        recipe = self.adapter.recipe() | {lda.SHEET: None, lda.PREDICTORS: ["X", "Y", "Z"], lda.VALIDATE: False}

        def script(dialog):
            if not seen:
                seen.append(None)
                return self.script(recipe)(dialog)
            listing = dialog.lda.predictors.list
            self.shot(dialog, "dialog-predictors-refused")
            rows = [listing.visualItemRect(listing.item(i)) for i in range(listing.count())]
            self.expect(len(rows) >= 3 and all(a.bottom() < b.top() for a, b in zip(rows, rows[1:])),
                        f"overlapping predictor rows: {rows}")
            self.expect(listing.viewport().height() >= 2 * rows[0].height(), "the list shows less than two rows")
            seen.append(dialog.error_field)
            return False
        runs = len(window.project.runs)
        window.open_sheet(("data", "costanti"))
        self.ask(window.actions[self.action].trigger, script)
        self.expect(seen == [None, lda.PREDICTORS] and len(window.project.runs) == runs, f"no variance: {seen}")

    # -- results -----------------------------------------------------------------------------------------------------
    def open_graph(self, run, name):
        window, index = self.window, self._graph(run)
        window.open_sheet(("graph", index))
        self.wait()
        self.shot(window, name)
        return window.project.runs[index].result.figure

    def graph(self, first, run):
        figure = self.open_graph(run, "graph")
        meta = getattr(figure, rda_plot.ATTR_DATA)
        self.expect(meta["chosen"][:2] == (0.0, 0.5), f"chosen on the graph: {meta['chosen']}")
        if first:
            for suffix in ("png", "svg", "pdf"):
                self.save_as(self.window.export, self.folder / f"log-loss.{suffix}")

        def singular(frame):
            rows = (frame["Classe"] == "B $") & (frame["Fold"] != "F1")
            frame.loc[rows, "Y"] = frame.loc[rows, "X"]

        def one_fold(frame):
            frame.loc[frame["Classe"] == "B $", "Fold"] = "F3"
        for title, change, name, failed in (("singolare", singular, "graph-gap", 1),
                                            ("senza", one_fold, "graph-no-winner", 12)):
            self.add(title, change)
            other = self.analyse(self.adapter.recipe(automatic=True), linked=True, sheet=title)
            count = (other.result.tables[rda.CANDIDATES]["Status"] == rda.FAILED).sum()
            self.expect(count == failed, f"{title}: {count} candidates are not estimable instead of {failed}")
            self.window.open_sheet(("result", self.place(other)))
            self.window.result_tabs.setCurrentIndex(1)
            self.shot(self.window, name.replace("graph", "candidates"))
            self.open_graph(other, name)

    def work_counts(self, run):
        window = self.window

        def edit(sheet, column, value):
            window.open_sheet(("data", sheet))
            window.edit_cell(sheet, 0, list(window.project.tables[sheet].raw.columns).index(column), value)

        def look():
            for index, item in enumerate(window.project.runs):
                window.open_sheet(("graph" if item.method == self.graph_method else "result", index))
                self.wait()
        before = run.result.tables[lda.EXTERNAL].copy()
        self.work(lambda: edit("nuovi", "AltX", "9"), (0, 0, 0), "new case edited")
        self.expect(not run.result.tables[lda.EXTERNAL].equals(before), "the new cases did not refresh")
        self.work(window.undo, (0, 0, 0), "undo")
        self.expect(run.result.tables[lda.EXTERNAL].equals(before), "undo changed the predictions")
        self.work(look, (0, 0, 0), "every page and graph opened")
        self.work(lambda: edit("stima", "X", "2"), (3, 25, 12), "estimation cell edited")
        self.work(window.undo, (0, 0, 0), "undo")
        self.work(lambda: window.undo(redo=True), (0, 0, 0), "redo")
        self.work(window.undo, (0, 0, 0), "undo")

    def cases(self, folder, automatic):
        """The whole contract from the files exported with File → Export."""
        window, found, column = self.window, {}, "X"
        for name, (a, b, priors, collinear, left_out) in self.adapter.CASES.items():
            sheet = self.adapter.sheets(collinear)[0]
            rows = [row for row, label in enumerate(window.project.tables[sheet].raw["ID"]) if label in left_out]
            for row in rows:
                self.exclude(sheet, row, column)
            run = self.analyse(self.adapter.recipe(a, b, priors, collinear), sheet=sheet)
            found[name] = self.export(run, folder / name)
            for _ in rows:
                window.undo()
                self.wait()
        return self.adapter.document(found, self.export(automatic, folder / "automatica"))

    def export(self, run, folder):
        folder.mkdir(parents=True, exist_ok=True)
        self.window.open_sheet(("result", self.place(run)))
        for position, title in enumerate(run.result.tables):
            self.window.result_tabs.setCurrentIndex(position)
            self.save_as(self.window.export, folder / f"{title}.csv")
        return self.adapter.from_csv(folder)

    def cancel(self):
        window, rng = self.window, np.random.default_rng(1)
        rows, names = 300_000, [f"P{i + 1}" for i in range(12)]
        code = rng.integers(0, 6, rows)
        frame = pd.DataFrame(rng.normal(size=(rows, len(names))) + 0.4 * code[:, None], columns=names)
        frame["G"], frame["F"] = np.array(list("ABCDEF"))[code], rng.integers(1, 11, rows)
        window.project.add_tables({"lungo": frame})
        runs, choices = len(window.project.runs), len(rda._CHOICES)
        recipe = {lda.CLASS: "G", lda.PREDICTORS: names, lda.VALIDATE: True, lda.FOLD: "F", rda.SHARE: 0.5,
                  rda.SPHERE: 0.1, rda.AUTOMATIC: True}
        window.open_sheet(("data", "lungo"))
        with mock.patch.object(rda, "_validate", wraps=rda._validate) as comparing:
            self.ask(window.actions[self.action].trigger, self.script(recipe), wait=False)
            end = time.monotonic() + 60
            while window.job is not None and not comparing.called and time.monotonic() < end:
                self.app.processEvents()
                time.sleep(.005)
            if not self.expect(window.job is not None, "the long calculation ended before it could be cancelled"):
                return
            self.shot(window, "calculating")
            pressed = time.perf_counter()
            window.cancel_calculation()
            self.wait()
        self.expect(len(window.project.runs) == runs and len(rda._CHOICES) == choices, "cancel left a result")
        self.note(f"{rows:,} rows × {len(names)} predictors × 10 folds × 12 combinations cancelled from the window: "
                  f"stopped in {(time.perf_counter() - pressed) * 1000:.0f} ms, no result")

    def reopen(self, run):
        from .window import MainWindow
        other = MainWindow()
        other.error = lambda error: self.problem(f"error shown on reopen: {error}")
        other.show()
        try:
            def look():
                other.open_path(self.saved)
                self.wait(other)
                for index, item in enumerate(other.project.runs):
                    other.open_sheet(("graph" if item.method == self.graph_method else "result", index))
                    self.wait(other)
            self.work(look, (0, 0, 0), "saved project reopened")
            again = next(item for item in other.project.runs if item.options == run.options)
            self.expect(self.adapter.grid(again.result) == self.adapter.grid(run.result), "reopened numbers differ")
            self.shot(other, "reopened")
        finally:
            other.project.dirty = False
            other.close()
            other.deleteLater()
            self.app.processEvents()

    # -- runs --------------------------------------------------------------------------------------------------------
    def run_language(self, language):
        first = language == LANGUAGES[0]
        window = self.open_window(language)
        try:
            self.note(f"window {window.width()}×{window.height()} logical pixels, platform "
                      f"{self.app.platformName()}, device pixel ratio {window.devicePixelRatioF()}, screen "
                      f"{window.screen().availableGeometry().width()}×{window.screen().availableGeometry().height()}")
            self.escape()
            run = self.analyse(self.adapter.recipe(automatic=True), linked=True, record=True)
            window.open_sheet(("result", self.place(run)))
            for position in range(window.result_tabs.count()):
                window.result_tabs.setCurrentIndex(position)
                self.shot(window, f"page-{position + 1}")
            self.digits(run)
            self.work_counts(run)
            if first:
                self.saved = self.folder / "rda.alab"
                window.project.save(self.saved)
                self.reopen(run)
            document = self.cases(self.folder / "csv" / language, run)
            name = "finestra.json" if first else f"finestra-{language}.json"
            (self.folder / name).write_text(json.dumps(document, ensure_ascii=False, indent=2, allow_nan=False),
                                            encoding="utf-8")
            self.adapter.compare(json.loads((self.adapter.DATA / "atteso.json").read_text("utf-8")), document)
            self.note("seven fixed cases and the grid read back from the exported CSV files: within 1e-10 of atteso.json")
            self.graph(first, run)
            self.refused_by_the_worker()
            self.predictor_rows_on_error()
            self.cancel()
        except Exception:  # noqa: BLE001 - the report must say what broke, then the next language runs.
            self.problem("stopped:\n" + traceback.format_exc())
        finally:
            self.close_window()


def run(folder, languages=LANGUAGES, dark=False, size=None):
    from analisi.i18n import active_language, set_language
    from . import theme
    smoke = RegularizedSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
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
        print("Usage: python -m trama_qt.rda_smoke FOLDER [--dark] [--size 1024x768]")
        return 2
    with tempfile.TemporaryDirectory() as config, \
            mock.patch.dict(os.environ, {"APPDATA": config, "XDG_CONFIG_HOME": config}):
        _application("--dark" in argv)
        status = run(folders[0], dark="--dark" in argv, size=size)
    print(f"Regularized discriminant analysis smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
