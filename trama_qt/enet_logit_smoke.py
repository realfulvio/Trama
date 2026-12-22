"""Binary elastic net logistic regression on the real Qt window:
``python -m trama_qt.enet_logit_smoke FOLDER [--dark] [--size 1024x768]``, or from the portable
``Trama.exe --smoke FOLDER --only qt-enet-logit [--theme dark] [--size 1024x768]``.

Conventions of ``python -m trama_qt --smoke``: the real screen, preferences in a temporary folder, synthetic data
only, English then Italian. In each language the window imports the two delivered CSV files with File → Import
(``stima``, ``esterno``), picks the analysis in the catalog of Analyze and runs the cases of
``tests/data/enet_logit/INIZIA-QUI.md``: fixed α 0.5 λ 2, strong α 0.75 λ 32, ridge α 0 λ 2 and the cross-validated
model (α 0.5, grid 0.125 / 0.5 / 2 / 8 / 32, folds from the column Fold) with the prediction sheet ``esterno`` and the
linked log-loss–λ graph. On the way α = 1 is refused on the Penalty page before any worker starts, the five pages of the
dialog are recorded and Tab, F1, Enter and Esc are tried. The case ``modifica`` is the edit of E01 (X = 8) in
``esterno``. The delivered verifier runs on what the window shows: the text of the result cells and the elements of the
linked graph (``finestra.json``). Then: every result page is recorded; coefficients, path, log-loss and probabilities
show every stored digit; Copy puts every digit on the clipboard; the graph has a logarithmic λ axis and the chosen λ
marked, and is exported as PNG, SVG and PDF; its title changes without a fit; one Undo restores the edited prediction;
an estimation cell is edited (one fit per model of the sheet), undone and redone (answered by the cache); a cell is
excluded and the row keeps its reason; a long calculation is cancelled from the window (latency measured, project
unchanged); Change parameters adds no second graph; the project is saved and reopened with identical sheets.

Writes into FOLDER: ``<lang>-*.png``; in the first language also ``coefficienti.csv``, ``log-loss-lambda.png``,
``.svg``, ``.pdf``, ``finestra.json`` and ``logistica-elastic-net.alab``; ``report.txt`` and ``status.txt``. Exit code 0
on PASS, 1 on FAIL.
"""
import importlib.util
import json
import math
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

from analisi import enet_logit as engine  # noqa: E402
from analisi import enet_logit_plot as plot  # noqa: E402

from .smoke import LANGUAGES, Smoke  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tests" / "data" / "enet_logit"
SHEETS = ("stima", "esterno")
PAGES = ("data", "penalty", "validation", "predictions", "graph")


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _adapter():
    return _load("enet_logit_adapter_smoke", ROOT / "tests" / "enet_logit_adapter.py")


def choose(box, value):
    position = box.findData(value)
    if position < 0:
        raise AssertionError(f"{value!r} is not a choice of {box.objectName() or box}")
    box.setCurrentIndex(position)


def fill(dialog, recipe, linked=False):
    """Write ``recipe`` through the widgets of the editor."""
    from .enet_logit_dialog import shown_share
    from .ridge_dialog import shown_number
    editor = dialog.enet_logit
    choose(editor.response, recipe.get(engine.RESPONSE) or "")
    editor.predictors.set_values(recipe[engine.PREDICTORS])
    choose(editor.event, recipe[engine.EVENT])
    choose(editor.labels, recipe.get(engine.ROW_LABELS) or "")
    alpha = recipe.get(engine.ALPHA, engine.DEFAULTS[engine.ALPHA])
    editor.alpha.setText(alpha if isinstance(alpha, str) else shown_share(alpha))
    choose(editor.choice, recipe.get(engine.CHOICE, engine.CROSS_VALIDATION))
    if recipe.get(engine.CHOICE) == engine.FIXED:
        value = recipe.get(engine.LAMBDA, 1.0)
        editor.lambda_.setText(value if isinstance(value, str) else shown_number(value))
    else:
        values = recipe.get(engine.LAMBDAS, engine.DEFAULT_LAMBDAS)
        editor.lambdas.setText(values if isinstance(values, str) else "; ".join(shown_number(v) for v in values))
        choose(editor.assignment, recipe.get(engine.ASSIGNMENT, engine.STRATIFIED))
        if recipe.get(engine.ASSIGNMENT) == engine.COLUMN:
            choose(editor.fold_column, recipe.get(engine.FOLD_COLUMN) or "")
        else:
            editor.folds.setValue(recipe.get(engine.FOLDS, engine.DEFAULTS[engine.FOLDS]))
            editor.seed.setValue(recipe.get(engine.SEED, engine.DEFAULTS[engine.SEED]))
        editor.linked.setChecked(linked)
    choose(editor.sheet, recipe.get(engine.SHEET) or "")
    if recipe.get(engine.SHEET):
        for name, column in recipe[engine.COLUMNS].items():
            for row in range(editor.mapping.rowCount()):
                if editor.mapping.item(row, 0).text() == name:
                    choose(editor.mapping.cellWidget(row, 1), column)
        choose(editor.sheet_labels, recipe.get(engine.SHEET_LABELS) or "")


def long_sheet(rows=200_000, predictors=8, seed=1):
    """A synthetic sheet large enough for a calculation that can be cancelled."""
    rng = np.random.default_rng(seed)
    x = rng.normal(size=(rows, predictors))
    frame = pd.DataFrame(x, columns=[f"P{i + 1}" for i in range(predictors)])
    eta = x[:, :3] @ np.array([1.0, -0.5, 0.25])
    frame["Y"] = np.where(rng.random(rows) < 1 / (1 + np.exp(-eta)), "sì", "no")
    return frame


class EnetLogitSmoke(Smoke):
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

    def ask(self, command, script, wait=True):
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

    def import_csv(self, path):
        """File → Import of a text file: the import dialog proposes the columns, Import accepts them."""
        from .text_import import TextImportDialog

        def accept(dialog):
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result is not None else QDialog.DialogCode.Rejected

        with mock.patch.object(TextImportDialog, "exec", accept):
            self.window.open_path(path, import_data=True)
        self.wait()

    def pick(self, dialog):
        from .labels import method_label
        dialog.query.setText(method_label(engine.METHOD))
        items = [dialog.methods.topLevelItem(group).child(row)
                 for group in range(dialog.methods.topLevelItemCount())
                 for row in range(dialog.methods.topLevelItem(group).childCount())]
        dialog._picked(next(item for item in items if item.data(0, Qt.ItemDataRole.UserRole) == engine.METHOD))

    def keys(self, dialog):
        """Tab moves the focus, Run is the default button, F1 opens the shortcuts and keeps the dialog."""
        from PySide6.QtTest import QTest
        from .shortcuts_dialog import ShortcutsDialog
        dialog.tabs.setCurrentIndex(0)
        dialog.enet_logit.response.setFocus()
        focus = dialog.focusWidget()
        QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_Tab)
        self.expect(dialog.focusWidget() is not focus, "Tab did not move the focus")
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
        self.expect(seen == [True], "F1 did not open the keyboard shortcuts")
        self.expect(dialog.isVisible(), "F1 closed the dialog")

    def dialog_script(self, options, linked=False, record=False):
        def script(dialog):
            from PySide6.QtTest import QTest
            self.pick(dialog)
            fill(dialog, options, linked)
            if record:
                dialog.enet_logit.alpha.setText("1")
                with mock.patch.object(engine, "estimate", side_effect=AssertionError("a fit in the dialog")):
                    dialog.accept()
                self.expect(dialog.result is None and self.window.job is None
                            and dialog.error_field == engine.ALPHA and dialog.tabs.currentIndex() == 1
                            and dialog.focusWidget() is dialog.enet_logit.alpha,
                            "α = 1 reached the worker or the focus is not on α")
                self.shot(dialog, "dialog-alpha-refused")
                self.note(f"refused in the dialog: {dialog.banner.text()}")
                fill(dialog, options, linked)
                self.expect(not dialog.banner.isVisible(), "the correction did not clear the banner")
                for index, name in enumerate(PAGES):
                    dialog.tabs.setCurrentIndex(index)
                    self.shot(dialog, f"dialog-{name}")
                self.keys(dialog)
                dialog.tabs.setCurrentIndex(1)
                dialog.enet_logit.lambdas.setFocus()
                QTest.keyClick(dialog.enet_logit.lambdas, Qt.Key.Key_Return)
                self.expect(dialog.result is not None, "Enter did not run the analysis")
                if dialog.result is not None:
                    return True
            dialog.accept()
            self.expect(dialog.result is not None, f"the dialog was refused: {dialog.banner.text()!r}")
            return True
        return script

    def analyse(self, options, sheet="stima", linked=False, record=False):
        window = self.window
        window.open_sheet(("data", sheet))
        started = time.perf_counter()
        self.ask(window.actions["enet_logit"].trigger, self.dialog_script(options, linked, record))
        run = next(item for item in reversed(window.project.runs) if item.method == engine.METHOD)
        self.expect(run.calculation_error is None and run.result is not None,
                    f"not calculated: {run.calculation_error}")
        return run, time.perf_counter() - started

    def escape(self):
        """Esc in a fresh dialog: no result, no new run."""
        from PySide6.QtTest import QTest
        window = self.window
        runs = len(window.project.runs)

        def script(dialog):
            self.pick(dialog)
            fill(dialog, self.adapter.recipe("fisso"))
            QTest.keyClick(dialog, Qt.Key.Key_Escape)
            self.expect(dialog.result is None, "Esc left a result")
            return False

        window.open_sheet(("data", "stima"))
        self.ask(window.actions["enet_logit"].trigger, script)
        self.expect(len(window.project.runs) == runs, "Esc added a result")
        self.note("Esc closed the dialog without a result")

    def graph_of(self, run):
        found = [index for index, item in enumerate(self.window.project.runs)
                 if item.method == plot.METHOD and item.source is not None and item.source.analysis_id == run.uid]
        self.expect(len(found) == 1, f"linked log-loss–λ graphs: {len(found)}")
        return found[0] if found else None

    def verify(self, document, first):
        path = self.folder / ("finestra.json" if first else f"{self.language}-finestra.json")
        path.write_text(json.dumps(document, ensure_ascii=False, indent=1, allow_nan=False), encoding="utf-8")
        done = subprocess.run([sys.executable, str(DATA / "verifica.py"), str(path)], capture_output=True,
                              text=True, check=False) if not getattr(sys, "frozen", False) else None
        if done is None:   # the portable executable has no interpreter for the script: same comparison in-process
            expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
            ok = self._compare(expected, document)
            self.note(f"verifier on the window's tables and graph (in-process): {'PASS' if ok else 'FAIL'}")
            self.expect(ok, "verifier: FAIL")
        else:
            self.note(f"verifier on the window's tables and graph: {done.stdout.strip() or done.stderr.strip()}")
            self.expect(done.returncode == 0, f"verifier: {done.stdout} {done.stderr}")

    def _compare(self, expected, actual):
        """The rule of verifica.py: same keys and lengths, numbers within 1e-8, the rest exact."""
        if isinstance(expected, dict):
            return isinstance(actual, dict) and set(expected) == set(actual) and all(
                self._compare(value, actual[key]) for key, value in expected.items())
        if isinstance(expected, list):
            return isinstance(actual, list) and len(expected) == len(actual) and all(
                self._compare(left, right) for left, right in zip(expected, actual))
        if isinstance(expected, float):
            return type(actual) in (int, float) and math.isclose(actual, expected, abs_tol=1e-8, rel_tol=1e-8)
        return expected == actual

    def digits(self, run):
        """Every stored digit of the coefficients, path, log-loss and probabilities is on screen and on the clipboard."""
        window = self.window
        index = window.project.runs.index(run)
        tables = run.result.tables
        window.open_sheet(("result", index))
        checked = 0
        for title, headers in ((engine.COEFFICIENTS, ("Coefficient", "Standardized coefficient", "Centre", "Scale")),
                               (engine.PATH, ("λ", "Intercept", "Coefficient · X", "Coefficient · Z",
                                              "Penalized objective", "Largest KKT residual / n")),
                               (engine.COMPARISON, ("λ", "Mean log-loss", "Brier score")),
                               (engine.PREDICTIONS, ("Linear predictor", "P(event)", "Out-of-fold P(event)")),
                               (engine.EXTERNAL, ("Linear predictor", "P(event)"))):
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
                    checked += 1
                    self.expect(float(shown) == value, f"{title} {header} row {row + 1} shown as {shown!r}, "
                                                       f"stored {value!r}")
        window.result_tabs.setCurrentIndex(list(tables).index(engine.COEFFICIENTS))
        view = window.result_tabs.currentWidget()
        frame = tables[engine.COEFFICIENTS]
        view.setCurrentIndex(view.model().index(1, list(frame.columns).index("Coefficient") + 1))
        view.copy()
        self.note(f"{checked} numbers of coefficients, path, λ comparison, predictions and external predictions: "
                  "every stored digit on screen")
        lines = QApplication.clipboard().text().splitlines()
        if self.expect(lines, "Copy left the clipboard empty (a locked Windows session has no clipboard)"):
            copied = lines[-1].replace(",", ".")
            if self.expect(float(copied) == float(frame["Coefficient"].iloc[1]),
                           f"X copied as {copied!r}, stored {frame['Coefficient'].iloc[1]!r}"):
                self.note(f"Copy: {copied} on the clipboard, every stored digit")

    def graph(self, run, first):
        window = self.window
        index = self.graph_of(run)
        if index is None:
            return None
        window.open_sheet(("graph", index))
        self.wait()
        figure = window.project.runs[index].result.figure
        if self.expect(figure is not None, "log-loss–λ: no graph"):
            self.expect(figure.axes[0].get_xscale() == "log", "the λ axis is not logarithmic")
            self.expect(getattr(figure, plot.ATTR_DATA)["chosen"] == 0.5, "the graph does not mark λ = 0.5")
            texts = [text.get_text() for legend in figure.legends for text in legend.get_texts()]
            self.note(f"log-loss–λ graph, logarithmic λ axis, legend: {texts}")
        self.shot(window, "graph-log-loss-lambda")
        if first:
            for suffix in ("png", "svg", "pdf"):
                self.save_as(window.export, self.folder / f"log-loss-lambda.{suffix}")
            self.note("log-loss–λ exported as PNG, SVG and PDF")
        return index

    def without_refit(self, index, graph):
        """A new graph title: no new fit and identical coefficients."""
        window = self.window
        before = window.project.runs[index].result.tables[engine.COEFFICIENTS].copy()
        counts = dict(engine.STATS)
        with mock.patch.object(engine, "estimate", side_effect=AssertionError("a new fit")) as estimate:
            run = window.project.runs[graph]
            window.open_sheet(("graph", graph))
            window.project.apply_format(run, {**(run.style or {}), "title": "Elastic net logistic: log-loss / λ"})
            window.show_sheet("graph", graph)
            self.app.processEvents()
            self.wait()
            self.expect(window.project.runs[graph].result.figure.axes[0].get_title()
                        == "Elastic net logistic: log-loss / λ", "title not applied")
            self.expect(not estimate.called, "a graph change refitted")
        self.expect(engine.STATS == counts, f"work counters changed: {counts} -> {engine.STATS}")
        pd.testing.assert_frame_equal(window.project.runs[index].result.tables[engine.COEFFICIENTS], before,
                                      check_exact=True)
        self.note("graph title changed: no new fit")

    def modified(self, index, graph):
        """E01: X = 8 in ``esterno`` (the sheet ``aggiornato``): read from the window, no fit; one Undo restores it."""
        window = self.window
        counts = dict(engine.STATS)
        with mock.patch.object(engine, "estimate", side_effect=AssertionError("a new fit")) as estimate:
            before = self.adapter.from_window(window, index, graph)
            window.open_sheet(("data", "esterno"))
            window.edit_cell("esterno", 0, 1, "8")
            self.wait()
            after = self.adapter.from_window(window, index, graph)
            self.expect(after["probabilita"]["E01"] != before["probabilita"]["E01"], "E01 did not change")
            window.undo()
            self.wait()
            restored = self.adapter.from_window(window, index, graph)
            self.expect(restored == before, "one Undo did not restore the prediction of E01")
            self.expect(not estimate.called, "an edit of the prediction sheet refitted")
        self.expect(engine.STATS == counts, f"work counters changed: {counts} -> {engine.STATS}")
        self.note(f"E01 X = 8: P(event) {before['probabilita']['E01']!r} -> {after['probabilita']['E01']!r}, no fit; "
                  "one Undo restored it")
        return after

    def recalculate(self, index):
        """A cell edited: one fit per model of the sheet; undo and redo come from the cache."""
        window = self.window
        models = len({(tuple(sorted(map(str, run.options.items())))) for run in window.project.runs
                      if run.method == engine.METHOD and run.title == "stima"})
        fits = engine.STATS["fits"]
        coefficient = lambda: window.project.runs[index].result.tables[engine.COEFFICIENTS]["Coefficient"].tolist()  # noqa
        before = coefficient()
        window.open_sheet(("data", "stima"))
        window.edit_cell("stima", 0, 1, "3")
        self.wait()
        changed = coefficient()
        self.expect(changed != before and engine.STATS["fits"] - fits <= models,
                    f"an edit fitted {engine.STATS['fits'] - fits} times for {models} models")
        done = engine.STATS["fits"]
        window.undo()
        self.wait()
        self.expect(coefficient() == before, "undo did not restore the coefficients")
        window.undo(redo=True)
        self.wait()
        self.expect(coefficient() == changed, "redo did not restore the edited coefficients")
        self.expect(engine.STATS["fits"] == done, "undo or redo fitted again instead of using the cache")
        window.undo()
        self.wait()
        self.note(f"cell edit, undo, redo: {done - fits} new fits for {models} models of the sheet, "
                  "coefficients restored")

    def exclude(self, index):
        """An excluded cell: the row stays in the table with its reason; undo restores."""
        window = self.window
        before = window.project.runs[index].result.tables[engine.COEFFICIENTS].copy()
        window.open_sheet(("data", "stima"))
        window.sheet.setCurrentIndex(window.sheet.model().index(4, 1))
        window.toggle_exclusion()
        self.app.processEvents()
        self.wait()
        rows = window.project.runs[index].result.tables[engine.PREDICTIONS]
        self.expect(rows["Status"].iloc[4] == engine.EXCLUDED, f"excluded row is {rows['Status'].iloc[4]}")
        window.open_sheet(("result", index))
        self.shot(window, "excluded-row")
        window.undo()
        self.wait()
        try:
            pd.testing.assert_frame_equal(window.project.runs[index].result.tables[engine.COEFFICIENTS], before,
                                          check_exact=True)
            self.note(f"excluded cell: row 5 {rows['Status'].iloc[4]} ({rows['Reason'].iloc[4]}); undo restored it")
        except AssertionError as error:
            self.problem(f"undo of the exclusion: {error}")

    def cancel(self):
        """A long cross-validation cancelled from the window: no result, no cache entry, the window answers."""
        window = self.window
        window.project.add_tables({"lungo": long_sheet()})
        window.project.dirty = False
        runs = len(window.project.runs)
        cached = len(engine._CACHE)
        options = {engine.RESPONSE: "Y", engine.EVENT: "sì", engine.PREDICTORS: [f"P{i + 1}" for i in range(8)],
                   engine.ALPHA: 0.5, engine.CHOICE: engine.CROSS_VALIDATION,
                   engine.LAMBDAS: [float(value) for value in np.geomspace(1e4, 1.0, 30)],
                   engine.ASSIGNMENT: engine.STRATIFIED, engine.FOLDS: 10, engine.SEED: 5}
        window.open_sheet(("data", "lungo"))
        self.ask(window.actions["enet_logit"].trigger, self.dialog_script(options), wait=False)
        started = time.monotonic()
        while window.job is not None and time.monotonic() - started < 0.4:
            self.app.processEvents()
            time.sleep(.01)
        if not self.expect(window.job is not None, "the long calculation finished before it could be cancelled"):
            return
        pressed = time.perf_counter()
        window.cancel_calculation()
        self.wait()
        latency = time.perf_counter() - pressed
        self.expect(len(window.project.runs) == runs, "the cancelled calculation added a result")
        self.expect(len(engine._CACHE) == cached, "the cancelled calculation left a cached path")
        self.expect(latency < 2.0, f"cancel took {latency:.2f} s")
        self.note(f"200 000 rows × 8 predictors, 30 λ, 10 folds cancelled from the window after 0.4 s: stopped in "
                  f"{latency * 1000:.0f} ms, no result, nothing cached")

    def change_parameters(self, index):
        window = self.window
        methods = [run.method for run in window.project.runs]
        counts = dict(engine.STATS)
        window.open_sheet(("result", index))
        self.ask(window.change_parameters, lambda dialog: (dialog.accept(), True)[1])
        self.expect([run.method for run in window.project.runs] == methods, "Change parameters added a graph")
        self.expect(engine.STATS == counts, "Change parameters without a change fitted again")
        self.note("Change parameters, Run with the same recipe: no new graph, no new fit")

    def run_language(self, language):
        from analisi.i18n import set_language
        from . import theme
        from .window import MainWindow
        self.language = language
        set_language(language)
        theme.install_qt_translations(self.app, language)
        first = language == LANGUAGES[0]
        engine.clear_cache()
        self.window = window = MainWindow()
        window.error = lambda error: self.problem(f"error shown: {error}")
        available = self.screen_rect(window)
        width, height = self.size or (1600, 1000)
        window.resize(min(width, available.width()), min(height, available.height()))
        window.show()
        theme.keep_on_screen(window)
        self.app.processEvents()
        try:
            for name in SHEETS:
                self.import_csv(DATA / "dati" / f"{name}.csv")
            titles = list(window.project.tables)
            self.expect(all(name in titles for name in SHEETS), f"imported sheets: {titles}")
            window.project.dirty = False
            document = {}
            for name, label in (("fisso", "α 0.5, λ 2"), ("forte", "α 0.75, λ 32"), ("ridge", "α 0, λ 2")):
                run, seconds = self.analyse(self.adapter.recipe(name))
                self.note(f"{name} ({label}) in {seconds:.2f} s")
                document[name] = self.adapter.from_window(window, window.project.runs.index(run))
            main, seconds = self.analyse(self.adapter.recipe("cv"), linked=True, record=True)
            self.note(f"cross-validated model (5 λ, fold column Fold) with esterno and the linked graph in "
                      f"{seconds:.2f} s")
            index = window.project.runs.index(main)
            graph = self.graph_of(main)
            document["cv"] = self.adapter.from_window(window, index, graph)
            document["modifica"] = self.modified(index, graph)
            self.verify({name: document[name] for name in ("fisso", "cv", "forte", "modifica", "ridge")}, first)
            self.escape()
            tables = main.result.tables
            self.expect(list(tables) == list(engine.TITLES), f"sheets {list(tables)}")
            window.open_sheet(("result", index))
            for position, name in enumerate(tables):
                window.result_tabs.setCurrentIndex(position)
                self.shot(window, f"page-{position + 1}")
                if first and name == engine.COEFFICIENTS:
                    self.save_as(window.export, self.folder / "coefficienti.csv")
                    exported = pd.read_csv(self.folder / "coefficienti.csv")
                    self.expect(exported["Coefficient"].tolist() == tables[name]["Coefficient"].tolist(),
                                "the CSV lost digits of the coefficients")
            self.digits(main)
            graph = self.graph(main, first)
            if graph is not None:
                self.without_refit(index, graph)
            self.recalculate(index)
            self.exclude(index)
            self.change_parameters(index)
            self.cancel()
            if first:
                self.reference = [(run_.title, dict(run_.options),
                                   {name: frame.copy() for name, frame in run_.result.tables.items()})
                                  for run_ in window.project.runs if run_.method == engine.METHOD]
                self.saved = self.folder / "logistica-elastic-net.alab"
                window.project.delete_sheet(("data", "lungo"))  # the long sheet is not part of the project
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
            engine.clear_cache()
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
            graph = next((index for index, run in enumerate(other.project.runs) if run.method == plot.METHOD), None)
            if graph is not None:
                other.open_sheet(("graph", graph))
                self.wait(other)
                self.expect(other.project.runs[graph].result.figure.axes[0].get_xscale() == "log",
                            "reopened graph: λ axis not logarithmic")
            self.shot(other, "reopened")
            self.note("saved project reopened with identical sheets, the fold column, the external predictions and the "
                      "linked graph")
        finally:
            other.project.dirty = False
            other.close()
            other.deleteLater()
            self.app.processEvents()

    def report(self):
        screen = self.app.primaryScreen()
        geometry = screen.availableGeometry() if screen else QRect()
        lines = [f"Trama Qt · Binary elastic net logistic regression smoke · PySide6 {PYSIDE_VERSION} · platform "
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
    smoke = EnetLogitSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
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
        print("Usage: python -m trama_qt.enet_logit_smoke FOLDER [--dark] [--size 1024x768]")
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
    print(f"Binary elastic net logistic regression smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
