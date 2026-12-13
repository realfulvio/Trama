"""Ridge regression on the real Qt window:
``python -m trama_qt.ridge_smoke FOLDER [--dark] [--size 1024x768]``, or from the portable
``Trama.exe --smoke FOLDER --only qt-ridge-regression [--theme dark] [--size 1024x768]``.

Conventions of ``python -m trama_qt --smoke``: the real screen, preferences in a temporary folder, synthetic data
only, English then Italian. In each language the window gets the delivered case (worksheet ``collineare``), picks the
analysis in the catalog of Analyze, has a repeated λ refused on the Model page before any worker starts, records the
two pages of the dialog (Tab, F1 and Enter are tried), fits the fixed λ = 2.5 and the cross-validated model with the
linked RMSE–λ graph, and runs the delivered verifier on the window's own tables. Then: every result page is recorded,
the coefficients and the RMSE show every stored digit, Copy puts every digit on the clipboard, the linked graph is
shown with a logarithmic X axis; the graph title is changed without a new fit; a cell is edited (one fit), undone and
redone (answered by the cache); a cell is excluded and the row keeps its reason; the project is saved and reopened
with identical sheets.

Writes into FOLDER: ``<lang>-*.png``; in the first language also ``coefficienti.csv``, ``rmse-lambda.png``,
``candidato.json`` (the verifier's JSON read from the window) and ``regressione-ridge.alab``; ``report.txt`` and
``status.txt``. Exit code 0 on PASS, 1 on FAIL.
"""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import traceback
from unittest import mock

os.environ.setdefault("MPLBACKEND", "QtAgg")  # before pyplot can be imported anywhere

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from PySide6 import __version__ as PYSIDE_VERSION  # noqa: E402
from PySide6.QtCore import QRect, Qt, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog  # noqa: E402

from analisi import ridge_regression as ridge  # noqa: E402
from analisi import ridge_regression_plot as plot  # noqa: E402

from .smoke import LANGUAGES, Smoke  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tests" / "data" / "ridge_regression"
SHEET = "collineare"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _adapter():
    return _load("ridge_adapter_smoke", ROOT / "tests" / "ridge_adapter.py")


def choose(box, value):
    position = box.findData(value)
    if position < 0:
        raise AssertionError(f"{value!r} is not a choice of {box.objectName() or box}")
    box.setCurrentIndex(position)


def fill(dialog, recipe, linked=False):
    """Write ``recipe`` through the widgets of the ridge editor."""
    from .ridge_dialog import shown_number
    editor = dialog.ridge
    choose(editor.response, recipe.get(ridge.RESPONSE) or "")
    editor.predictors.set_values(recipe[ridge.PREDICTORS])
    choose(editor.labels, recipe.get(ridge.ROW_LABELS) or "")
    editor.standardize.setChecked(bool(recipe.get(ridge.STANDARDIZE, True)))
    choose(editor.choice, recipe.get(ridge.CHOICE, ridge.CROSS_VALIDATION))
    if recipe.get(ridge.CHOICE) == ridge.FIXED:
        value = recipe.get(ridge.LAMBDA, 1.0)
        editor.lambda_.setText(value if isinstance(value, str) else shown_number(value))
    else:
        values = recipe.get(ridge.LAMBDAS, ridge.DEFAULT_LAMBDAS)
        editor.lambdas.setText(values if isinstance(values, str) else "; ".join(shown_number(v) for v in values))
        editor.folds.setValue(recipe.get(ridge.FOLDS, 5))
        editor.seed.setValue(recipe.get(ridge.SEED, ridge.DEFAULTS[ridge.SEED]))
        editor.linked.setChecked(linked)


class RidgeSmoke(Smoke):
    def __init__(self, folder, dark=False, size=None):
        super().__init__(folder)
        self.dark = dark
        self.size = size
        self.saved = None
        self.reference = None
        self.adapter = _adapter()

    def note(self, text):
        self.notes.append(f"[{self.language}] {text}")

    def shot(self, widget, name):
        """Draw the figures first: an idle matplotlib canvas would be grabbed before its first paint."""
        from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
        for canvas in widget.findChildren(FigureCanvasQTAgg):
            if canvas.isVisible():
                canvas.draw()
        end = time.monotonic() + .25
        while time.monotonic() < end:
            self.app.processEvents()
            time.sleep(.01)
        super().shot(widget, name)

    def expect(self, condition, text):
        if not condition:
            self.problem(text)
        return bool(condition)

    def wait(self, window=None, timeout=300):
        window = window or self.window
        end = time.monotonic() + timeout
        while window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(.02)
        self.app.processEvents()
        self.expect(window.job is None, "a calculation is still running")

    def ask(self, command, script, wait=False):
        from .analysis_dialog import AnalysisDialog
        seen = []
        execute = AnalysisDialog.exec

        def exec_(dialog):
            seen.append(dialog)
            errors = []

            def drive():
                try:
                    if script(dialog) and dialog.result:
                        dialog.done(QDialog.DialogCode.Accepted)
                    else:
                        dialog.reject()
                except Exception as error:
                    errors.append(error)
                    dialog.reject()

            QTimer.singleShot(0, drive)
            outcome = execute(dialog)
            if errors:
                raise errors[0]
            return outcome

        with mock.patch.object(AnalysisDialog, "exec", exec_):
            command()
            if wait:
                self.wait()
        self.expect(seen, "the analysis dialog did not open")
        return seen

    def save_as(self, command, path):
        with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), "")):
            command()
        self.expect(path.exists() and path.stat().st_size > 0, f"{path.name} was not written")

    def pick(self, dialog):
        from .labels import method_label
        dialog.query.setText(method_label(ridge.METHOD))
        items = [dialog.methods.topLevelItem(group).child(row)
                 for group in range(dialog.methods.topLevelItemCount())
                 for row in range(dialog.methods.topLevelItem(group).childCount())]
        dialog._picked(next(item for item in items if item.data(0, Qt.ItemDataRole.UserRole) == ridge.METHOD))

    def dialog_script(self, options, linked=False, record=False):
        def script(dialog):
            from PySide6.QtTest import QTest
            self.pick(dialog)
            fill(dialog, options, linked)
            if record:
                dialog.ridge.lambdas.setText("0,5; 0.5; 10")
                with mock.patch.object(ridge, "estimate", side_effect=AssertionError("a fit in the dialog")):
                    dialog.accept()
                self.expect(dialog.result is None and self.window.job is None
                            and dialog.error_field == ridge.LAMBDAS and dialog.tabs.currentIndex() == 1,
                            "a repeated λ reached the worker")
                self.shot(dialog, "dialog-lambda-refused")
                self.note(f"refused in the dialog: {dialog.banner.text()}")
                fill(dialog, options, linked)
                self.expect(not dialog.banner.isVisible(), "the correction did not clear the banner")
                for index, name in enumerate(("data", "model")):
                    dialog.tabs.setCurrentIndex(index)
                    self.shot(dialog, f"dialog-{name}")
                dialog.tabs.setCurrentIndex(0)
                dialog.ridge.response.setFocus()
                focus = dialog.focusWidget()
                QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_Tab)
                self.expect(dialog.focusWidget() is not focus, "Tab did not move the focus")
                self.expect(dialog.run_button.isDefault(), "Run is not the default button")
                from .shortcuts_dialog import ShortcutsDialog
                seen = []

                def close_shortcuts():
                    shown = QApplication.activeModalWidget()
                    seen.append(isinstance(shown, ShortcutsDialog))
                    if isinstance(shown, QDialog) and shown is not dialog:
                        shown.reject()
                QTimer.singleShot(150, close_shortcuts)
                QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_F1)
                QTest.qWait(250)
                self.expect(seen == [True], "F1 did not open the keyboard shortcuts")
                self.expect(dialog.isVisible(), "F1 closed the dialog")
                dialog.tabs.setCurrentIndex(1)
                dialog.ridge.lambdas.setFocus()
                QTest.keyClick(dialog.ridge.lambdas, Qt.Key.Key_Return)
                self.expect(dialog.result is not None, "Enter did not run the analysis")
                if dialog.result is not None:
                    return True
            dialog.accept()
            self.expect(dialog.result is not None, f"the dialog was refused: {dialog.banner.text()!r}")
            return True
        return script

    def analyse(self, options, linked=False, record=False):
        window = self.window
        window.open_sheet(("data", SHEET))
        started = time.perf_counter()
        self.ask(window.actions["ridge_regression"].trigger, self.dialog_script(options, linked, record))
        self.wait()
        run = next(item for item in reversed(window.project.runs) if item.method == ridge.METHOD)
        self.expect(run.calculation_error is None and run.result is not None,
                    f"not calculated: {run.calculation_error}")
        return run, time.perf_counter() - started

    def verify(self, fixed, cv):
        candidate = self.adapter.case(fixed, cv)
        path = self.folder / f"{self.language}-candidato.json"
        path.write_text(json.dumps(candidate, ensure_ascii=False, indent=1, allow_nan=False), encoding="utf-8")
        done = subprocess.run([sys.executable, str(DATA / "verifica.py"), str(path)], capture_output=True, text=True,
                              check=False) if not getattr(sys, "frozen", False) else None
        if done is None:   # the portable executable has no interpreter for the script: same comparison in-process
            expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
            ok = self._compare(expected, candidate)
            self.note(f"verifier on the window's tables (in-process): {'PASS' if ok else 'FAIL'}")
            self.expect(ok, "verifier: FAIL")
        else:
            self.note(f"verifier on the window's tables: {done.stdout.strip() or done.stderr.strip()}")
            self.expect(done.returncode == 0, f"verifier: {done.stdout} {done.stderr}")
        return candidate

    def _compare(self, expected, actual):
        """The rule of verifica.py: same keys and lengths, floats within 1e-11 relative (1e-12 absolute)."""
        import math
        if isinstance(expected, dict):
            return isinstance(actual, dict) and set(expected) == set(actual) and all(
                self._compare(value, actual[key]) for key, value in expected.items())
        if isinstance(expected, list):
            return isinstance(actual, list) and len(expected) == len(actual) and all(
                self._compare(left, right) for left, right in zip(expected, actual))
        if isinstance(expected, float):
            return type(actual) in (int, float) and math.isclose(actual, expected, abs_tol=1e-12, rel_tol=1e-11)
        return type(expected) is type(actual) and expected == actual

    def digits(self, run):
        """Every stored digit of the coefficients and of the RMSE is on screen and on the clipboard."""
        window = self.window
        index = window.project.runs.index(run)
        tables = run.result.tables
        window.open_sheet(("result", index))
        for title, headers in ((ridge.COEFFICIENTS, ("Coefficient", "Penalized coefficient")),
                               (ridge.COMPARISON, ("λ", "MSE", "RMSE"))):
            window.result_tabs.setCurrentIndex(list(tables).index(title))
            model = window.result_tabs.currentWidget().model()
            frame = tables[title]
            for header in headers:
                column = list(frame.columns).index(header) + 1
                for row in range(len(frame)):
                    value = float(frame[header].iloc[row])
                    if not np.isfinite(value):
                        continue
                    shown = model.display_text(row, column).replace(",", ".")
                    self.expect(float(shown) == value, f"{header} row {row + 1} shown as {shown!r}, stored {value!r}")
        window.result_tabs.setCurrentIndex(list(tables).index(ridge.COEFFICIENTS))
        view = window.result_tabs.currentWidget()
        model = view.model()
        frame = tables[ridge.COEFFICIENTS]
        column = list(frame.columns).index("Coefficient") + 1
        view.setCurrentIndex(model.index(1, column))
        view.copy()
        self.note("coefficients and λ comparison: every stored digit on screen")
        lines = QApplication.clipboard().text().splitlines()
        if self.expect(lines, "Copy left the clipboard empty (a locked Windows session has no clipboard)"):
            copied = lines[-1].replace(",", ".")
            if self.expect(float(copied) == float(frame["Coefficient"].iloc[1]),
                           f"coefficient copied as {copied!r}, stored {frame['Coefficient'].iloc[1]!r}"):
                self.note(f"Copy: {copied} on the clipboard, every stored digit")

    def graph(self, first):
        window = self.window
        found = [index for index, item in enumerate(window.project.runs) if item.method == plot.METHOD]
        if not self.expect(len(found) == 1, f"linked RMSE–λ graphs: {len(found)}"):
            return None
        index = found[0]
        window.open_sheet(("graph", index))
        self.wait()
        figure = window.project.runs[index].result.figure
        if self.expect(figure is not None, "RMSE–λ: no graph"):
            self.expect(figure.axes[0].get_xscale() == "log", "the λ axis is not logarithmic")
            texts = [text.get_text() for legend in figure.legends for text in legend.get_texts()]
            self.expect(any("2.5" in text or "2,5" in text for text in texts), f"legend without the chosen λ: {texts}")
            self.note(f"RMSE–λ graph, logarithmic λ axis, legend: {texts}")
        self.shot(window, "graph-rmse-lambda")
        if first:
            self.save_as(window.export, self.folder / "rmse-lambda.png")
        return index

    def without_refit(self, index, graph):
        """A new graph title: no new fit and identical coefficients."""
        window = self.window
        before = window.project.runs[index].result.tables[ridge.COEFFICIENTS].copy()
        counts = dict(ridge.STATS)
        with mock.patch.object(ridge, "estimate", side_effect=AssertionError("a new fit")) as estimate:
            run = window.project.runs[graph]
            window.open_sheet(("graph", graph))
            window.project.apply_format(run, {**(run.style or {}), "title": "Ridge: RMSE / λ"})
            window.show_sheet("graph", graph)
            self.app.processEvents()
            self.wait()
            self.expect(window.project.runs[graph].result.figure.axes[0].get_title() == "Ridge: RMSE / λ",
                        "title not applied")
            self.expect(not estimate.called, "a graph change refitted")
        self.expect(ridge.STATS == counts, f"work counters changed: {counts} -> {ridge.STATS}")
        pd.testing.assert_frame_equal(window.project.runs[index].result.tables[ridge.COEFFICIENTS], before,
                                      check_exact=True)
        self.note("graph title changed: no new fit")

    def recalculate(self, index):
        """A cell edited: one fit per ridge model of the sheet; undo and redo come from the cache."""
        window = self.window
        models = sum(run.method == ridge.METHOD for run in window.project.runs)
        fits = ridge.STATS["fits"]
        coefficient = lambda: window.project.runs[index].result.tables[ridge.COEFFICIENTS]["Coefficient"].tolist()  # noqa
        before = coefficient()
        window.open_sheet(("data", SHEET))
        window.edit_cell(SHEET, 0, 2, "-2.5")
        self.wait()
        changed = coefficient()
        self.expect(changed != before and ridge.STATS["fits"] == fits + models,
                    f"an edit fitted {ridge.STATS['fits'] - fits} times for {models} models")
        window.undo()
        self.wait()
        self.expect(coefficient() == before, "undo did not restore the coefficients")
        window.undo(redo=True)
        self.wait()
        self.expect(coefficient() == changed, "redo did not restore the edited coefficients")
        self.expect(ridge.STATS["fits"] == fits + models, "undo or redo fitted again instead of using the cache")
        window.undo()
        self.wait()
        self.note(f"cell edit, undo, redo: {ridge.STATS['fits'] - fits} new fits for {models} ridge models, "
                  "coefficients restored")

    def exclude(self, index):
        """An excluded cell: the row stays in the table with its reason; undo brings the model back."""
        window = self.window
        before = window.project.runs[index].result.tables[ridge.COEFFICIENTS].copy()
        window.open_sheet(("data", SHEET))
        window.sheet.setCurrentIndex(window.sheet.model().index(4, 2))
        window.toggle_exclusion()
        self.app.processEvents()
        self.wait()
        rows = window.project.runs[index].result.tables[ridge.PREDICTIONS]
        self.expect(rows["Status"].iloc[4] == ridge.EXCLUDED, f"excluded row is {rows['Status'].iloc[4]}")
        window.open_sheet(("result", index))
        self.shot(window, "excluded-row")
        window.undo()
        self.wait()
        try:
            pd.testing.assert_frame_equal(window.project.runs[index].result.tables[ridge.COEFFICIENTS], before,
                                          check_exact=True)
            self.note(f"excluded cell: row 5 {rows['Status'].iloc[4]} ({rows['Reason'].iloc[4]}); undo restored it")
        except AssertionError as error:
            self.problem(f"undo of the exclusion: {error}")

    def run_language(self, language):
        from analisi.i18n import set_language
        from . import theme
        from .window import MainWindow
        self.language = language
        set_language(language)
        theme.install_qt_translations(self.app, language)
        first = language == LANGUAGES[0]
        ridge.clear_cache()
        self.window = window = MainWindow()
        window.error = lambda error: self.problem(f"error shown: {error}")
        available = self.screen_rect(window)
        width, height = self.size or (1600, 1000)
        window.resize(min(width, available.width()), min(height, available.height()))
        window.show()
        theme.keep_on_screen(window)
        self.app.processEvents()
        try:
            window.project.add_tables({SHEET: self.adapter.read()})
            window.project.dirty = False
            fixed, seconds = self.analyse(self.adapter.fixed_recipe())
            self.note(f"fixed λ = 2.5 in {seconds:.2f} s")
            main, seconds = self.analyse(self.adapter.cv_recipe(), linked=True, record=True)
            self.note(f"cross-validated model (3 λ, 4 folds, seed 17) with the linked graph in {seconds:.2f} s")
            candidate = self.verify(fixed.result, main.result)
            tables = main.result.tables
            self.expect(list(tables) == [ridge.SUMMARY, ridge.COEFFICIENTS, ridge.PREDICTIONS, ridge.COMPARISON,
                                         ridge.FOLD_TABLE, ridge.NOTES], f"sheets {list(tables)}")
            window.open_sheet(("result", window.project.runs.index(main)))
            for position, name in enumerate(tables):
                window.result_tabs.setCurrentIndex(position)
                self.shot(window, f"page-{position + 1}")
                if first and name == ridge.COEFFICIENTS:
                    self.save_as(window.export, self.folder / "coefficienti.csv")
                    exported = pd.read_csv(self.folder / "coefficienti.csv")
                    self.expect(exported["Coefficient"].tolist() == tables[name]["Coefficient"].tolist(),
                                "the CSV lost digits of the coefficients")
            self.digits(main)
            index = window.project.runs.index(main)
            graph = self.graph(first)
            if graph is not None:
                self.without_refit(index, graph)
            self.recalculate(index)
            self.exclude(index)
            if first:
                (self.folder / "candidato.json").write_text(json.dumps(candidate, ensure_ascii=False, indent=1),
                                                            encoding="utf-8")
                self.reference = [(run_.title, dict(run_.options),
                                   {name: frame.copy() for name, frame in run_.result.tables.items()})
                                  for run_ in window.project.runs if run_.method == ridge.METHOD]
                self.saved = self.folder / "regressione-ridge.alab"
                window.project.save(self.saved)
                self.reopen()
        except Exception:  # noqa: BLE001 - the report must say what broke, then the next language runs.
            self.problem("stopped:\n" + traceback.format_exc())
        finally:
            window.project.dirty = False
            window.close()
            window.deleteLater()
            self.app.processEvents()

    def reopen(self):
        from .window import MainWindow
        other = MainWindow()
        other.error = lambda error: self.problem(f"error shown on reopen: {error}")
        other.show()
        try:
            ridge.clear_cache()
            started = time.perf_counter()
            other.open_path(self.saved)
            self.wait(other)
            for index in range(len(other.project.runs)):
                other.open_sheet(("result", index))
                self.wait(other)
            self.note(f"reopened and recalculated in {time.perf_counter() - started:.2f} s")
            for title, options, tables in self.reference:
                matches = [run for run in other.project.runs if run.title == title and run.options == options]
                if not self.expect(len(matches) == 1, f"reopened: {len(matches)} results for {title} {options}"):
                    continue
                reopened = matches[0]
                if not self.expect(list(reopened.result.tables) == list(tables), f"reopened sheets of {title}"):
                    continue
                for name, frame in tables.items():
                    other_frame = reopened.result.tables[name]
                    if "Row identity" in frame.columns:  # tokens of a new session, the same rows
                        frame, other_frame = frame.drop(columns=["Row identity"]), other_frame.drop(
                            columns=["Row identity"])
                    try:
                        pd.testing.assert_frame_equal(other_frame, frame, obj=name, check_exact=True)
                    except AssertionError as error:
                        self.problem(f"reopened {name} differs: {error}")
            linked = [run.method for run in other.project.runs if run.method == plot.METHOD]
            self.expect(linked == [plot.METHOD], f"reopened linked graph: {linked}")
            self.shot(other, "reopened")
            self.note("saved project reopened with identical sheets, the same folds and the linked graph")
        finally:
            other.project.dirty = False
            other.close()
            other.deleteLater()
            self.app.processEvents()

    def report(self):
        screen = self.app.primaryScreen()
        geometry = screen.availableGeometry() if screen else QRect()
        lines = [f"Trama Qt · Ridge regression smoke · PySide6 {PYSIDE_VERSION} · platform "
                 f"{self.app.platformName()} · theme {'dark' if self.dark else 'light'} · window "
                 f"{self.size or (1600, 1000)}",
                 f"Screen {screen.name() if screen else '?'}: available {geometry.width()}×{geometry.height()}, "
                 f"device pixel ratio {screen.devicePixelRatio() if screen else '?'}, "
                 f"logical DPI {screen.logicalDotsPerInch() if screen else '?'}, "
                 f"QT_SCALE_FACTOR {os.environ.get('QT_SCALE_FACTOR', '(not set)')}",
                 f"Screenshots: {self.shots}", ""]
        lines += self.notes + [""]
        lines += self.problems or ["No problems found."]
        (self.folder / "report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        status = "FAIL" if self.problems else "PASS"
        (self.folder / "status.txt").write_text(status + "\n", encoding="utf-8")
        return status


def _size(text):
    if not text:
        return None
    width, _, height = text.lower().partition("x")
    return int(width), int(height)


def run(folder, languages=LANGUAGES, dark=False, size=None):
    from analisi.i18n import active_language, set_language
    from . import theme
    smoke = RidgeSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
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
        print("Usage: python -m trama_qt.ridge_smoke FOLDER [--dark] [--size 1024x768]")
        return 2
    dark = "--dark" in argv
    with tempfile.TemporaryDirectory() as config, \
            mock.patch.dict(os.environ, {"APPDATA": config, "XDG_CONFIG_HOME": config}):
        from PySide6.QtGui import QGuiApplication
        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
        app = QApplication.instance() or QApplication([sys.argv[0]])
        app.setApplicationName("Trama")
        import matplotlib
        matplotlib.use("QtAgg")
        from . import theme
        theme.load_fonts()
        theme.apply(app, dark=dark)
        status = run(folders[0], dark=dark, size=size)
    print(f"Ridge regression smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
