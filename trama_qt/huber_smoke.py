"""Huber robust regression on the real Qt window:
``python -m trama_qt.huber_smoke FOLDER [--dark] [--size 1024x768]``, or from the portable
``Trama.exe --smoke FOLDER --only qt-huber-regression [--theme dark] [--size 1024x768]``.

Conventions of ``python -m trama_qt --smoke``: the real screen, preferences in a temporary folder, synthetic data
only, English then Italian. In each language the window imports the delivered CSV files with File → Import, picks the
analysis in the catalog of Analyze and runs the three cases of ``tests/data/huber_regression``: k 1.345 with the
prediction sheet and the linked graph, k 1.1, and k 1.345 with row R08 excluded in the worksheet. Every result page is
exported with File → Export and the numbers read back from those CSV files are compared with atteso.json (MASS).
On the way k = 0 is refused on its page before any worker starts, collinear predictors are refused by the worker,
Tab, Shift+Tab, F1, Enter and Esc are tried, every stored digit is looked for on screen and on the clipboard (whose
text is put back), the graph is exported as SVG and PDF, an edit of the prediction sheet and a new graph title fit
nothing, an edited cell fits once, a long calculation is cancelled and the project is saved and reopened.

Writes into FOLDER: ``<lang>-*.png``; in the first language also ``csv/``, ``finestra.json``, ``scartate.json``,
``pesi.svg``, ``pesi.pdf`` and ``huber.alab``; ``report.txt`` and ``status.txt``. Exit code 0 on PASS, 1 on FAIL.

``extract(FOLDER)`` is the window half of ``tests/huber_adapter.py``: the three cases from the exported CSV files.
"""
import json
import math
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
from PySide6.QtCore import Qt, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog  # noqa: E402

from analisi import huber_regression as engine  # noqa: E402
from analisi import huber_regression_plot as plot  # noqa: E402

from .elastic_net_smoke import ElasticNetSmoke, _load, _size, choose  # noqa: E402
from .smoke import LANGUAGES, Smoke  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tests" / "data" / "huber_regression"
SHEETS = ("misure", "esterno", "collineare")
PAGES = ("data", "model", "prediction", "graph")
TOLERANCE = 1e-7


def fill(dialog, recipe, linked=False):
    """Write ``recipe`` through the widgets of the editor."""
    from .ridge_dialog import shown_number
    editor = dialog.huber
    choose(editor.response, recipe[engine.RESPONSE])
    editor.predictors.set_values(recipe[engine.PREDICTORS])
    choose(editor.labels, recipe.get(engine.ROW_LABELS) or "")
    editor.k.setText(shown_number(recipe.get(engine.K, 1.345)))
    editor.linked.setChecked(linked)
    choose(editor.sheet, recipe.get(engine.SHEET) or "")
    if recipe.get(engine.SHEET):
        for name, column in recipe[engine.COLUMNS].items():
            choose(editor._boxes()[name], column)
        choose(editor.sheet_labels, recipe.get(engine.SHEET_LABELS) or "")


def compare(expected, actual):
    """The rule of the delivered verifier: same structure, numbers within 1e-7 absolute plus relative."""
    if isinstance(expected, dict):
        return isinstance(actual, dict) and set(expected) == set(actual) and all(
            compare(value, actual[key]) for key, value in expected.items())
    if isinstance(expected, list):
        return isinstance(actual, list) and len(expected) == len(actual) and all(map(compare, expected, actual))
    if isinstance(expected, (int, float)) and not isinstance(expected, bool):
        return (type(actual) in (int, float)
                and math.isclose(actual, expected, abs_tol=TOLERANCE, rel_tol=0)
                or type(actual) in (int, float) and math.isclose(actual, expected, abs_tol=0, rel_tol=TOLERANCE))
    return expected == actual


class HuberSmoke(ElasticNetSmoke):
    """The window driver of the elastic net smoke (import, dialogs, screenshots) with the steps of this analysis."""

    def __init__(self, folder, dark=False, size=None):
        Smoke.__init__(self, folder)
        self.dark, self.size, self.saved = dark, size, None
        self.adapter = _load("huber_adapter_smoke", ROOT / "tests" / "huber_adapter.py")

    # -- driving -----------------------------------------------------------------------------------------------------
    def pick(self, dialog):
        from .labels import method_label
        dialog.query.setText(method_label(engine.METHOD))
        items = [dialog.methods.topLevelItem(group).child(row)
                 for group in range(dialog.methods.topLevelItemCount())
                 for row in range(dialog.methods.topLevelItem(group).childCount())]
        dialog._picked(next(item for item in items if item.data(0, Qt.ItemDataRole.UserRole) == engine.METHOD))

    def keys(self, dialog):
        from PySide6.QtTest import QTest
        from .shortcuts_dialog import ShortcutsDialog
        dialog.tabs.setCurrentIndex(0)
        dialog.huber.response.setFocus()
        focus = dialog.focusWidget()
        QTest.keyClick(focus, Qt.Key.Key_Tab)
        self.expect(dialog.focusWidget() is not focus, "Tab did not move the focus")
        QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_Backtab)
        self.expect(dialog.focusWidget() is focus, "Shift+Tab did not come back")
        self.expect(dialog.run_button.isDefault(), "Run is not the default button")
        seen = []

        def close_shortcuts():
            shown = QApplication.activeModalWidget()
            seen.append(isinstance(shown, ShortcutsDialog))
            if isinstance(shown, QDialog) and shown is not dialog:
                shown.reject()
        QTimer.singleShot(150, close_shortcuts)
        QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_F1)
        QTest.qWait(250)
        self.expect(seen == [True] and dialog.isVisible(), "F1 did not open the shortcuts over the dialog")

    def script(self, recipe, linked=False, record=False):
        def script(dialog):
            from PySide6.QtTest import QTest
            self.pick(dialog)
            fill(dialog, recipe, linked)
            if not record:
                dialog.accept()
                self.expect(dialog.result is not None, f"the dialog was refused: {dialog.banner.text()!r}")
                return True
            dialog.huber.k.setText("0")
            dialog.accept()
            self.expect(dialog.result is None and dialog.error_field == engine.K and dialog.tabs.currentIndex() == 1
                        and dialog.focusWidget() is dialog.huber.k, "k = 0 was not refused on its field")
            self.shot(dialog, "dialog-k-refused")
            self.note(f"refused in the dialog: {dialog.banner.text()}")
            fill(dialog, recipe, linked)
            self.expect(not dialog.banner.isVisible(), "the correction did not clear the banner")
            for index, name in enumerate(PAGES):
                dialog.tabs.setCurrentIndex(index)
                self.shot(dialog, f"dialog-{name}")
            self.note(f"dialog {dialog.width()}×{dialog.height()} logical pixels")
            self.keys(dialog)
            dialog.tabs.setCurrentIndex(1)
            dialog.huber.k.setFocus()
            QTest.keyClick(dialog.huber.k, Qt.Key.Key_Return)
            self.expect(dialog.result is not None, "Enter did not run the analysis")
            return True
        return script

    def analyse(self, recipe, linked=False, record=False, sheet="misure"):
        window = self.window
        window.open_sheet(("data", sheet))
        self.ask(window.actions["huber_regression"].trigger, self.script(recipe, linked, record))
        run = next(item for item in reversed(window.project.runs) if item.method == engine.METHOD)
        self.expect(run.calculation_error is None and run.result is not None, f"error: {run.calculation_error}")
        return run

    def coefficients(self, run):
        return run.result.tables[engine.COEFFICIENTS]["Coefficient"].tolist()

    # -- the three cases, from the exported files --------------------------------------------------------------------
    def exclude_r08(self):
        window = self.window
        window.open_sheet(("data", "misure"))
        column = list(window.project.tables["misure"].raw.columns).index("y")
        window.sheet.setCurrentIndex(window.sheet.model().index(self.adapter.OUTLIER_ROW, column))
        window.toggle_exclusion()
        self.app.processEvents()
        self.wait()

    def export_pages(self, run, folder):
        """File → Export of every result page of ``run``; the case and the discarded rows read back from the files."""
        window = self.window
        folder.mkdir(parents=True, exist_ok=True)
        window.open_sheet(("result", window.project.runs.index(run)))
        for position, title in enumerate(run.result.tables):
            window.result_tabs.setCurrentIndex(position)
            self.save_as(window.export, folder / f"{title}.csv")
        tables = self.adapter.from_csv(folder)
        return self.adapter.case(tables), self.adapter.discarded(tables)

    def cases(self, folder, standard):
        adapter = self.adapter
        strict = self.analyse(adapter.recipe(1.1))
        found = {adapter.STANDARD: self.export_pages(standard, folder / adapter.STANDARD),
                 adapter.STRICT: self.export_pages(strict, folder / adapter.STRICT)}
        self.exclude_r08()
        self.window.open_sheet(("result", self.window.project.runs.index(standard)))
        self.window.result_tabs.setCurrentIndex(list(standard.result.tables).index(engine.DIAGNOSTICS))
        self.shot(self.window, "excluded-row")
        found[adapter.WITHOUT] = self.export_pages(standard, folder / adapter.WITHOUT)
        self.window.undo()
        self.wait()
        return {name: case for name, (case, _) in found.items()}, {name: rows for name, (_, rows) in found.items()}

    # -- steps -------------------------------------------------------------------------------------------------------
    def refused_by_the_worker(self):
        """Collinear predictors: the dialog opens again on the predictors, no result is added."""
        window, seen = self.window, []
        recipe = {**self.adapter.recipe(sheet=None), engine.ROW_LABELS: None}

        def script(dialog):
            if not seen:
                seen.append(None)
                return self.script(recipe)(dialog)
            seen.append((dialog.error_field, dialog.banner.text()))
            self.shot(dialog, "dialog-collinear-refused")
            return False
        runs = len(window.project.runs)
        window.open_sheet(("data", "collineare"))
        self.ask(window.actions["huber_regression"].trigger, script)
        self.expect(len(seen) == 2 and seen[1][0] == engine.PREDICTORS and len(window.project.runs) == runs,
                    f"collinear predictors: {seen}")
        self.note(f"collinear predictors: {seen[-1]}")

    def escape(self):
        from PySide6.QtTest import QTest
        window, runs = self.window, len(self.window.project.runs)

        def script(dialog):
            self.pick(dialog)
            fill(dialog, self.adapter.recipe())
            QTest.keyClick(dialog, Qt.Key.Key_Escape)
            self.expect(dialog.result is None, "Esc left a result")
            return False
        window.open_sheet(("data", "misure"))
        self.ask(window.actions["huber_regression"].trigger, script)
        self.expect(len(window.project.runs) == runs, "Esc added a result")

    def digits(self, run):
        window, tables, checked = self.window, run.result.tables, 0
        window.open_sheet(("result", window.project.runs.index(run)))
        for title, headers in ((engine.COEFFICIENTS, ("Coefficient", "Least-squares coefficient")),
                               (engine.DIAGNOSTICS, ("Observed", "Fitted", "Residual", "Weight")),
                               (engine.EXTERNAL, ("Prediction",))):
            window.result_tabs.setCurrentIndex(list(tables).index(title))
            model, frame = window.result_tabs.currentWidget().model(), tables[title]
            for header in headers:
                column = list(frame.columns).index(header) + 1
                for row, value in enumerate(frame[header]):
                    if np.isfinite(value):
                        checked += 1
                        shown = model.display_text(row, column).replace(",", ".")
                        self.expect(float(shown) == value, f"{title} {header} row {row + 1}: {shown!r} for {value!r}")
        self.note(f"{checked} numbers: every stored digit on screen")
        window.result_tabs.setCurrentIndex(list(tables).index(engine.COEFFICIENTS))
        view, clipboard = window.result_tabs.currentWidget(), QApplication.clipboard()
        kept = clipboard.text()
        view.setCurrentIndex(view.model().index(1, 2))
        view.copy()
        copied = (clipboard.text().splitlines() or [""])[-1].replace(",", ".")
        clipboard.setText(kept)
        if self.expect(copied, "Copy left the clipboard empty (a locked Windows session has no clipboard)"):
            self.expect(float(copied) == self.coefficients(run)[1], f"x copied as {copied!r}")
            self.note(f"Copy: {copied}, every stored digit; the earlier clipboard text was put back")

    def graph(self, first):
        window, project = self.window, self.window.project
        index = next(i for i, item in enumerate(project.runs) if item.method == plot.METHOD)
        window.open_sheet(("graph", index))
        self.wait()
        self.shot(window, "graph")
        if first:
            for suffix in ("svg", "pdf"):
                self.save_as(window.export, self.folder / f"pesi.{suffix}")
        run = project.runs[index]
        project.apply_format(run, {**(run.style or {}), "title": "Huber"})
        window.show_sheet("graph", index)
        self.wait()
        self.expect(project.runs[index].result.figure.axes[0].get_title() == "Huber", "title not applied")

    def work_counts(self, run):
        """Which changes fit again: never the prediction sheet or the graph, once an estimation cell."""
        window, fits = self.window, engine.STATS["fits"]
        prediction = lambda: run.result.tables[engine.EXTERNAL]["Prediction"].tolist()  # noqa: E731
        index = window.project.runs.index(run)
        before = prediction()
        window.open_sheet(("data", "esterno"))
        window.edit_cell("esterno", 0, 2, "21")
        self.wait()
        run = window.project.runs[index]
        self.expect(prediction()[0] != before[0] and engine.STATS["fits"] == fits, "external edit: wrong or refitted")
        window.undo()
        self.wait()
        models = sum(item.method == engine.METHOD for item in window.project.runs)
        coefficients = self.coefficients(run)
        window.open_sheet(("data", "misure"))
        window.edit_cell("misure", 0, 1, "1.5")
        self.wait()
        self.expect(self.coefficients(run) != coefficients and engine.STATS["fits"] == fits + models,
                    f"an edited cell fitted {engine.STATS['fits'] - fits} times for {models} models")
        window.undo()
        self.wait()
        self.expect(self.coefficients(run) == coefficients and engine.STATS["fits"] == fits + models,
                    "undo did not restore the fit from the cache")
        self.note(f"external edit: 0 fits; estimation cell edited: {models} fits for {models} models; undo: 0 fits")

    def cancel(self):
        window = self.window
        rng = np.random.default_rng(1)
        frame = pd.DataFrame(rng.normal(size=(600_000, 8)), columns=[f"P{i + 1}" for i in range(8)])
        frame["R"] = frame["P1"] + rng.standard_t(2, size=len(frame))
        window.project.add_tables({"lungo": frame})
        runs, cached = len(window.project.runs), len(engine._CACHE)
        recipe = {engine.RESPONSE: "R", engine.PREDICTORS: [f"P{i + 1}" for i in range(8)]}
        window.open_sheet(("data", "lungo"))
        self.ask(window.actions["huber_regression"].trigger, self.script(recipe), wait=False)
        end = time.monotonic() + 0.6
        while window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(.01)
        if not self.expect(window.job is not None, "the long calculation ended before it could be cancelled"):
            return
        pressed = time.perf_counter()
        window.cancel_calculation()
        self.wait()
        latency = time.perf_counter() - pressed
        self.expect(len(window.project.runs) == runs and len(engine._CACHE) == cached, "cancel left a result")
        self.note(f"600 000 rows × 8 predictors cancelled from the window: stopped in {latency * 1000:.0f} ms, no "
                  "result, nothing cached")

    def reopen(self, run):
        from .window import MainWindow
        other = MainWindow()
        other.error = lambda error: self.problem(f"error shown on reopen: {error}")
        other.show()
        try:
            fits = engine.STATS["fits"]
            other.open_path(self.saved)
            self.wait(other)
            for index, item in enumerate(other.project.runs):
                other.open_sheet(("graph" if item.method == plot.METHOD else "result", index))
                self.wait(other)
            self.expect(engine.STATS["fits"] == fits, "reopening a valid project fitted again")
            again = next(item for item in other.project.runs if item.options == run.options)
            self.expect(self.adapter.case(again.result) == self.adapter.case(run.result), "reopened numbers differ")
            self.expect(any(item.method == plot.METHOD and item.result.figure is not None
                            for item in other.project.runs), "reopened without the graph")
            self.shot(other, "reopened")
            self.note("saved and reopened: same numbers, recipe, map and graph; 0 fits")
        finally:
            other.project.dirty = False
            other.close()
            other.deleteLater()
            self.app.processEvents()

    # -- runs --------------------------------------------------------------------------------------------------------
    def open_window(self, language):
        from analisi.i18n import set_language
        from . import theme
        from .window import MainWindow
        self.language = language
        set_language(language)
        theme.install_qt_translations(self.app, language)
        engine.clear_cache()
        self.window = window = MainWindow()
        window.error = lambda error: self.problem(f"error shown: {error}")
        available = self.screen_rect(window)
        width, height = self.size or (1600, 1000)
        window.resize(min(width, available.width()), min(height, available.height()))
        window.show()
        theme.keep_on_screen(window)
        self.app.processEvents()
        for name in SHEETS:
            self.import_csv(DATA / f"{name}.csv")
        self.expect(all(name in window.project.tables for name in SHEETS), "a sheet was not imported")
        return window

    def close_window(self):
        self.window.project.dirty = False
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()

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
            self.graph(first)
            with tempfile.TemporaryDirectory() as temporary:
                document, discarded = self.cases(self.folder / "csv" if first else Path(temporary), run)
            if first:
                for name, content in (("finestra", document), ("scartate", discarded)):
                    (self.folder / f"{name}.json").write_text(
                        json.dumps(content, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
            expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
            self.expect(compare(expected, document), "the exported numbers differ from atteso.json")
            self.note("three cases read back from the exported CSV files: within 1e-7 of atteso.json")
            self.expect([row[0] for row in discarded["senza_R08"]] == ["R08", "R17", "R18"],
                        f"discarded rows: {discarded}")
            self.note(f"discarded rows: {discarded['senza_R08']}")
            self.work_counts(run)
            if first:
                self.saved = self.folder / "huber.alab"
                window.project.save(self.saved)
                self.reopen(run)
            self.cancel()
        except Exception:  # noqa: BLE001 - the report must say what broke, then the next language runs.
            self.problem("stopped:\n" + traceback.format_exc())
        finally:
            self.close_window()

    def report(self):
        status = super().report()
        path = self.folder / "report.txt"
        text = path.read_text(encoding="utf-8").replace("Elastic net regression smoke", "Huber regression smoke")
        path.write_text(text, encoding="utf-8")
        return status


def _application(dark=False):
    from PySide6.QtGui import QGuiApplication
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication.instance() or QApplication([sys.argv[0]])
    app.setApplicationName("Trama")
    import matplotlib
    matplotlib.use("QtAgg")
    from . import theme
    theme.load_fonts()
    theme.apply(app, dark=dark)
    return app


def extract(folder):
    """The three cases computed in the window and read back from the CSV files it exports into ``folder``."""
    with tempfile.TemporaryDirectory() as config, tempfile.TemporaryDirectory() as shots, \
            mock.patch.dict(os.environ, {"APPDATA": config, "XDG_CONFIG_HOME": config}):
        _application()
        smoke = HuberSmoke(shots)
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
    smoke = HuberSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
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
        print("Usage: python -m trama_qt.huber_smoke FOLDER [--dark] [--size 1024x768]")
        return 2
    with tempfile.TemporaryDirectory() as config, \
            mock.patch.dict(os.environ, {"APPDATA": config, "XDG_CONFIG_HOME": config}):
        _application("--dark" in argv)
        status = run(folders[0], dark="--dark" in argv, size=size)
    print(f"Huber regression smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
