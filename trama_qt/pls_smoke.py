"""PLS regression on the real Qt window:
``python -m trama_qt.pls_smoke FOLDER [--dark] [--size 1024x768]``, or from the portable
``Trama.exe --smoke FOLDER --only qt-pls-regression [--theme dark] [--size 1024x768]``.

Conventions of ``python -m trama_qt --smoke``: the real screen, preferences in a temporary folder, synthetic data
only, English then Italian. In each language the window gets the delivered case as two worksheets (stima,
previsione), picks the analysis in the catalog of Analyze, has a fold column that is also a predictor refused on the
Model page before any worker starts, records the three pages of the dialog (Tab, F1 and Enter are tried), fits for
both scalings 1, 2 and 3 fixed components and the cross-validated model with the prediction sheet and the linked
graphs, and runs the delivered verifier on the window's own tables. Then: every result page is recorded, the
coefficients show every stored digit, Copy puts every digit on the clipboard, the two linked graphs are shown; the
graph title, the loadings shown and the prediction sheet are changed (and undone) without a new fit; an estimation
cell is edited (one fit), undone and redone (answered by the cache); the project is saved and reopened with identical
sheets.

Writes into FOLDER: ``<lang>-*.png``; in the first language also ``coefficienti.csv``, ``osservati-previsti.png``,
``rmsecv.png``, ``candidato.json`` (the verifier's JSON read from the window) and ``regressione-pls.alab``;
``report.txt`` and ``status.txt``. Exit code 0 on PASS, 1 on FAIL.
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

from analisi import pls_regression as pls  # noqa: E402
from analisi import pls_regression_plot as plot  # noqa: E402

from .smoke import LANGUAGES, Smoke  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tests" / "data" / "pls_regression"
SHEETS = ("stima", "previsione")


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _adapter():
    return _load("pls_adapter_smoke", ROOT / "tests" / "pls_adapter.py")


def choose(box, value):
    position = box.findData(value)
    if position < 0:
        raise AssertionError(f"{value!r} is not a choice of {box.objectName() or box}")
    box.setCurrentIndex(position)


def fill(dialog, recipe, linked=False):
    """Write ``recipe`` through the widgets of the PLS editor."""
    editor = dialog.pls
    choose(editor.response, recipe.get(pls.RESPONSE) or "")
    editor.predictors.set_values(recipe[pls.PREDICTORS])
    choose(editor.labels, recipe.get(pls.ROW_LABELS) or "")
    choose(editor.scaling, recipe.get(pls.SCALING, pls.STANDARDIZE))
    choose(editor.choice, recipe.get(pls.CHOICE, pls.CROSS_VALIDATION))
    editor.components.setValue(recipe.get(pls.COMPONENTS, 5))
    if recipe.get(pls.CHOICE) == pls.CROSS_VALIDATION:
        choose(editor.assignment, recipe.get(pls.ASSIGNMENT, pls.RANDOM))
        if recipe.get(pls.ASSIGNMENT) == pls.COLUMN:
            choose(editor.fold_column, recipe[pls.FOLD_COLUMN])
        else:
            editor.folds.setValue(recipe.get(pls.FOLDS, 5))
            editor.seed.setValue(recipe.get(pls.SEED, pls.DEFAULTS[pls.SEED]))
    choose(editor.loadings, recipe.get(pls.LOADINGS, pls.WEIGHTS))
    editor.scores.setChecked(bool(recipe.get(pls.SCORES, True)))
    editor.linked.setChecked(linked)
    choose(editor.sheet, recipe.get(pls.SHEET) or "")
    if recipe.get(pls.SHEET):
        for name, column in recipe[pls.COLUMNS].items():
            for row in range(editor.mapping.rowCount()):
                if editor.mapping.item(row, 0).text() == name:
                    choose(editor.mapping.cellWidget(row, 1), column)
        if recipe.get(pls.SHEET_LABELS):
            choose(editor.sheet_labels, recipe[pls.SHEET_LABELS])


class PlsSmoke(Smoke):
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
        dialog.query.setText(method_label(pls.METHOD))
        items = [dialog.methods.topLevelItem(group).child(row)
                 for group in range(dialog.methods.topLevelItemCount())
                 for row in range(dialog.methods.topLevelItem(group).childCount())]
        dialog._picked(next(item for item in items if item.data(0, Qt.ItemDataRole.UserRole) == pls.METHOD))

    def dialog_script(self, options, linked=False, record=False):
        def script(dialog):
            from PySide6.QtTest import QTest
            self.pick(dialog)
            fill(dialog, options, linked)
            if record:
                choose(dialog.pls.fold_column, "X1")
                with mock.patch.object(pls, "estimate", side_effect=AssertionError("a fit in the dialog")):
                    dialog.accept()
                self.expect(dialog.result is None and self.window.job is None
                            and dialog.error_field == pls.FOLD_COLUMN and dialog.tabs.currentIndex() == 1,
                            "a fold column that is a predictor reached the worker")
                self.shot(dialog, "dialog-fold-column-refused")
                self.note(f"refused in the dialog: {dialog.banner.text()}")
                fill(dialog, options, linked)
                self.expect(not dialog.banner.isVisible(), "the correction did not clear the banner")
                for index, name in enumerate(("data", "model", "prediction")):
                    dialog.tabs.setCurrentIndex(index)
                    self.shot(dialog, f"dialog-{name}")
                dialog.tabs.setCurrentIndex(0)
                dialog.pls.response.setFocus()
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
                dialog.pls.components.setFocus()
                QTest.keyClick(dialog.pls.components, Qt.Key.Key_Return)
                self.expect(dialog.result is not None, "Enter did not run the analysis")
                if dialog.result is not None:
                    return True
            dialog.accept()
            self.expect(dialog.result is not None, f"the dialog was refused: {dialog.banner.text()!r}")
            return True
        return script

    def analyse(self, options, linked=False, record=False):
        window = self.window
        window.open_sheet(("data", "stima"))
        started = time.perf_counter()
        self.ask(window.actions["pls_regression"].trigger, self.dialog_script(options, linked, record))
        self.wait()
        run = next(item for item in reversed(window.project.runs) if item.method == pls.METHOD)
        self.expect(run.calculation_error is None and run.result is not None,
                    f"not calculated: {run.calculation_error}")
        return run, time.perf_counter() - started

    def verify(self, runs):
        candidate = self.adapter.cases(runs)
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

    def _compare(self, expected, actual, label="$"):
        import math
        if isinstance(expected, dict):
            return isinstance(actual, dict) and set(expected) == set(actual) and all(
                self._compare(expected[key], actual[key], f"{label}.{key}") for key in expected)
        if isinstance(expected, list):
            return isinstance(actual, list) and len(expected) == len(actual) and all(
                self._compare(left, right) for left, right in zip(expected, actual))
        if type(expected) is float:
            return type(actual) in (int, float) and math.isclose(expected, actual, rel_tol=1e-8, abs_tol=1e-10)
        return expected == actual

    def digits(self, run):
        """Every stored digit of the coefficients is on screen and on the clipboard."""
        window = self.window
        index = window.project.runs.index(run)
        tables = run.result.tables
        window.open_sheet(("result", index))
        window.result_tabs.setCurrentIndex(list(tables).index(pls.COEFFICIENTS))
        view = window.result_tabs.currentWidget()
        model = view.model()
        frame = tables[pls.COEFFICIENTS]
        for header in ("Coefficient", "Standardized coefficient"):
            column = list(frame.columns).index(header) + 1
            for row in range(len(frame)):
                value = float(frame[header].iloc[row])
                if not np.isfinite(value):
                    continue
                shown = model.display_text(row, column).replace(",", ".")
                self.expect(float(shown) == value, f"{header} row {row + 1} shown as {shown!r}, stored {value!r}")
        column = list(frame.columns).index("Coefficient") + 1
        view.setCurrentIndex(model.index(1, column))
        view.copy()
        self.note("coefficients: every stored digit on screen")
        lines = QApplication.clipboard().text().splitlines()
        if self.expect(lines, "Copy left the clipboard empty (a locked Windows session has no clipboard)"):
            copied = lines[-1].replace(",", ".")
            if self.expect(float(copied) == float(frame["Coefficient"].iloc[1]),
                           f"coefficient copied as {copied!r}, stored {frame['Coefficient'].iloc[1]!r}"):
                self.note(f"Copy: {copied} on the clipboard, every stored digit")

    def graphs(self, first):
        window = self.window
        found = {}
        for index, item in enumerate(window.project.runs):
            if item.method in plot.METHODS:
                found[item.method] = index
        self.expect(set(found) == set(plot.METHODS), f"linked graphs: {sorted(found)}")
        for method, name in ((plot.OBSERVED_METHOD, "osservati-previsti"), (plot.RMSECV_METHOD, "rmsecv")):
            if method not in found:
                continue
            window.open_sheet(("graph", found[method]))
            self.wait()
            self.expect(window.project.runs[found[method]].result.figure is not None, f"{method}: no graph")
            self.shot(window, f"graph-{name}")
            if first:
                self.save_as(window.export, self.folder / f"{name}.png")
        return found

    def without_refit(self, index, graphs):
        """Graph title, loadings shown, prediction sheet edit and undo: no new fit."""
        window = self.window
        run = window.project.runs[index]
        before = run.result.tables[pls.COEFFICIENTS].copy()
        counts = dict(pls.STATS)
        with mock.patch.object(pls, "estimate", side_effect=AssertionError("a new fit")) as estimate:
            graph = window.project.runs[graphs[plot.OBSERVED_METHOD]]
            window.open_sheet(("graph", graphs[plot.OBSERVED_METHOD]))
            window.project.apply_format(graph, {**(graph.style or {}), "title": "PLS $\\hat{y}$"})
            window.show_sheet("graph", graphs[plot.OBSERVED_METHOD])
            self.app.processEvents()
            self.expect(graph.result.figure.axes[0].get_title() == "PLS $\\hat{y}$", "title not applied")
            window.open_sheet(("data", "previsione"))
            window.edit_cell("previsione", 2, 3, "0.5")
            self.wait()
            status = window.project.runs[index].result.tables[pls.PREDICTIONS]["Status"].iloc[2]
            self.expect(status == pls.PREDICTED, f"the completed prediction row is {status}")
            window.undo()
            self.wait()
            status = window.project.runs[index].result.tables[pls.PREDICTIONS]["Status"].iloc[2]
            self.expect(status == pls.MISSING_VALUE, f"undo left the prediction row {status}")

            def rotations(dialog):
                choose(dialog.pls.loadings, pls.ROTATIONS)
                dialog.accept()
                return True

            window.open_sheet(("result", index))
            self.ask(window.change_parameters, rotations)
            self.wait()
            tables = window.project.runs[index].result.tables
            self.expect("X rotations" in tables and "X weights" not in tables, f"loadings sheets {list(tables)}")
            self.expect(not estimate.called, "a graph, loadings or prediction change refitted")
        self.expect(pls.STATS == counts, f"work counters changed: {counts} -> {pls.STATS}")
        pd.testing.assert_frame_equal(window.project.runs[index].result.tables[pls.COEFFICIENTS], before,
                                      check_exact=True)
        self.note("graph title, loadings shown, prediction sheet edit and undo: no new fit")

    def recalculate(self, index):
        """An estimation cell edited: one fit per PLS model of the sheet; undo and redo come from the cache."""
        window = self.window
        models = sum(run.method == pls.METHOD for run in window.project.runs)
        fits = pls.STATS["fits"]
        coefficient = lambda: window.project.runs[index].result.tables[pls.COEFFICIENTS]["Coefficient"].tolist()  # noqa
        before = coefficient()
        window.open_sheet(("data", "stima"))
        window.edit_cell("stima", 0, 2, "2.5")
        self.wait()
        changed = coefficient()
        self.expect(changed != before and pls.STATS["fits"] == fits + models,
                    f"an estimation edit fitted {pls.STATS['fits'] - fits} times for {models} models")
        window.undo()
        self.wait()
        self.expect(coefficient() == before, "undo did not restore the coefficients")
        window.undo(redo=True)
        self.wait()
        self.expect(coefficient() == changed, "redo did not restore the edited coefficients")
        self.expect(pls.STATS["fits"] == fits + models, "undo or redo fitted again instead of using the cache")
        window.undo()
        self.wait()
        self.note(f"estimation edit, undo, redo: {pls.STATS['fits'] - fits} new fits for {models} PLS models, "
                  "coefficients restored")

    def run_language(self, language):
        from analisi.i18n import set_language
        from . import theme
        from .window import MainWindow
        self.language = language
        set_language(language)
        theme.install_qt_translations(self.app, language)
        first = language == LANGUAGES[0]
        pls.clear_cache()
        self.window = window = MainWindow()
        window.error = lambda error: self.problem(f"error shown: {error}")
        available = self.screen_rect(window)
        width, height = self.size or (1600, 1000)
        window.resize(min(width, available.width()), min(height, available.height()))
        window.show()
        theme.keep_on_screen(window)
        self.app.processEvents()
        try:
            window.project.add_tables({name: self.adapter.read(name) for name in SHEETS})
            window.project.dirty = False
            runs, main = {}, None
            for name, scaling in self.adapter.SCALINGS.items():
                fixed = {}
                for k in self.adapter.FIXED:
                    run, _ = self.analyse(self.adapter.recipe(scaling, k))
                    fixed[k] = run.result
                cv_first = scaling == pls.STANDARDIZE
                run, seconds = self.analyse(self.adapter.recipe(scaling), linked=cv_first, record=cv_first)
                self.note(f"{name}: cross-validated model with prediction sheet in {seconds:.2f} s")
                runs[name] = (fixed, run.result)
                if cv_first:
                    main = run
            candidate = self.verify(runs)
            tables = main.result.tables
            self.expect(list(tables) == [pls.SUMMARY, pls.CROSS_TABLE, pls.COEFFICIENTS, pls.VARIANCE, "X weights",
                                         pls.PREPROCESSING, pls.FITTED, pls.CV_PREDICTIONS, pls.SCORE_TABLE,
                                         pls.PREDICTIONS, pls.MAPPING_TABLE, pls.NOTES], f"sheets {list(tables)}")
            window.open_sheet(("result", window.project.runs.index(main)))
            for position, name in enumerate(tables):
                window.result_tabs.setCurrentIndex(position)
                self.shot(window, f"page-{position + 1}")
                if first and name == pls.COEFFICIENTS:
                    self.save_as(window.export, self.folder / "coefficienti.csv")
                    exported = pd.read_csv(self.folder / "coefficienti.csv")
                    self.expect(exported["Coefficient"].tolist() == tables[name]["Coefficient"].tolist(),
                                "the CSV lost digits of the coefficients")
            self.digits(main)
            graphs = self.graphs(first)
            index = window.project.runs.index(main)
            if plot.OBSERVED_METHOD in graphs:
                self.without_refit(index, graphs)
            self.recalculate(index)
            if first:
                (self.folder / "candidato.json").write_text(json.dumps(candidate, ensure_ascii=False, indent=1),
                                                            encoding="utf-8")
                self.reference = [(run_.title, dict(run_.options),
                                   {name: frame.copy() for name, frame in run_.result.tables.items()})
                                  for run_ in window.project.runs if run_.method == pls.METHOD]
                self.saved = self.folder / "regressione-pls.alab"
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
                    try:
                        pd.testing.assert_frame_equal(reopened.result.tables[name], frame, obj=name, check_exact=True)
                    except AssertionError as error:
                        self.problem(f"reopened {name} differs: {error}")
            linked = [run.method for run in other.project.runs if run.method in plot.METHODS]
            self.expect(sorted(linked) == sorted(plot.METHODS), f"reopened linked graphs: {linked}")
            self.shot(other, "reopened")
            self.note("saved project reopened with identical sheets and both linked graphs")
        finally:
            other.project.dirty = False
            other.close()
            other.deleteLater()
            self.app.processEvents()

    def report(self):
        screen = self.app.primaryScreen()
        geometry = screen.availableGeometry() if screen else QRect()
        lines = [f"Trama Qt · PLS regression smoke · PySide6 {PYSIDE_VERSION} · platform "
                 f"{self.app.platformName()} · theme {'dark' if self.dark else 'light'} · window "
                 f"{self.size or (1600, 1000)}",
                 f"Screen {screen.name() if screen else '?'}: available {geometry.width()}×{geometry.height()}, "
                 f"device pixel ratio {screen.devicePixelRatio() if screen else '?'}, "
                 f"logical DPI {screen.logicalDotsPerInch() if screen else '?'}",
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
    smoke = PlsSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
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
        print("Usage: python -m trama_qt.pls_smoke FOLDER [--dark] [--size 1024x768]")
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
    print(f"PLS regression smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
