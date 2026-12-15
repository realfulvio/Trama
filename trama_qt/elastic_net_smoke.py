"""Elastic net regression on the real Qt window:
``python -m trama_qt.elastic_net_smoke FOLDER [--dark] [--size 1024x768]``, or from the portable
``Trama.exe --smoke FOLDER --only qt-elastic-net [--theme dark] [--size 1024x768]``.

Conventions of ``python -m trama_qt --smoke``: the real screen, preferences in a temporary folder, synthetic data
only, English then Italian. In each language the window imports the two delivered CSV files with File → Import
(``stima``, ``nuove``), picks the analysis in the catalog of Analyze and runs the cases of
``tests/data/elastic_net/CONTROLLO.md``: fixed α 0.6 λ 0.4, the lasso without standardization, λ 100 (intercept only)
and the cross-validated model (grid 4 / 1 / 0.4 / 0.15 / 0.05 / 0.01, folds from the column Fold) with the prediction
sheet ``nuove`` and the two linked graphs. On the way λ = 0 is refused on the Penalty page before any worker starts,
the five pages of the dialog are recorded and Tab, F1, Enter and Esc are tried. The rule is then changed to one
standard error with Change parameters (no fit: the work counters say so) and the delivered verifier runs on the
window's own tables (``finestra.json``). Then: every result page is recorded; coefficients, path, MSE and predictions
show every stored digit; Copy puts every digit on the clipboard; both linked graphs have a logarithmic λ axis and the
two chosen λ marked, and are exported as PNG, SVG and PDF; a graph title changes without a fit; an edit of x alone in
``nuove`` changes a prediction with no fit; an estimation cell is edited (one fit per model of the sheet), undone and
redone (answered by the cache); a cell is excluded and the row keeps its reason; a long calculation is cancelled from
the window (latency measured, project unchanged); Change parameters adds no second graph; the project is saved and
reopened with identical sheets and both graphs.

Writes into FOLDER: ``<lang>-*.png``; in the first language also ``coefficienti.csv``, ``percorso-coefficienti.*``,
``mse-lambda.*`` (PNG, SVG, PDF), ``finestra.json`` and ``elastic-net.alab``; ``report.txt`` and ``status.txt``.
Exit code 0 on PASS, 1 on FAIL.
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

from analisi import elastic_net as engine  # noqa: E402
from analisi import elastic_net_plot as plot  # noqa: E402

from .smoke import LANGUAGES, Smoke  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tests" / "data" / "elastic_net"
SHEETS = ("stima", "nuove")
PAGES = ("data", "penalty", "validation", "prediction", "graphs")


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _adapter():
    return _load("elastic_net_adapter_smoke", ROOT / "tests" / "elastic_net_adapter.py")


def choose(box, value):
    position = box.findData(value)
    if position < 0:
        raise AssertionError(f"{value!r} is not a choice of {box.objectName() or box}")
    box.setCurrentIndex(position)


def fill(dialog, recipe, linked=False):
    """Write ``recipe`` through the widgets of the editor."""
    from .ridge_dialog import shown_number
    editor = dialog.elastic_net
    choose(editor.response, recipe.get(engine.RESPONSE) or "")
    editor.predictors.set_values(recipe[engine.PREDICTORS])
    choose(editor.labels, recipe.get(engine.ROW_LABELS) or "")
    alpha = recipe.get(engine.ALPHA, engine.DEFAULTS[engine.ALPHA])
    editor.alpha.setText(alpha if isinstance(alpha, str) else shown_number(alpha))
    editor.standardize.setChecked(bool(recipe.get(engine.STANDARDIZE, True)))
    choose(editor.choice, recipe.get(engine.CHOICE, engine.CROSS_VALIDATION))
    if recipe.get(engine.CHOICE) == engine.FIXED:
        value = recipe.get(engine.LAMBDA, 1.0)
        editor.lambda_.setText(value if isinstance(value, str) else shown_number(value))
    else:
        values = recipe.get(engine.LAMBDAS, engine.DEFAULT_LAMBDAS)
        editor.lambdas.setText(values if isinstance(values, str) else "; ".join(shown_number(v) for v in values))
        choose(editor.assignment, recipe.get(engine.ASSIGNMENT, engine.RANDOM))
        if recipe.get(engine.ASSIGNMENT, engine.RANDOM) == engine.RANDOM:
            editor.folds.setValue(recipe.get(engine.FOLDS, 5))
            editor.seed.setValue(recipe.get(engine.SEED, engine.DEFAULTS[engine.SEED]))
        else:
            choose(editor.fold_column, recipe.get(engine.FOLD_COLUMN) or "")
        choose(editor.rule, recipe.get(engine.RULE, engine.MINIMUM))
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
    frame["R"] = x[:, :3] @ np.array([1.0, -0.5, 0.25]) + rng.normal(size=rows)
    return frame


class ElasticNetSmoke(Smoke):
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
        """Tab moves the focus, F1 opens the shortcuts and keeps the dialog, Esc on a copy closes without a result."""
        from PySide6.QtTest import QTest
        from .shortcuts_dialog import ShortcutsDialog
        dialog.tabs.setCurrentIndex(0)
        dialog.elastic_net.response.setFocus()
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
                choose(dialog.elastic_net.choice, engine.FIXED)
                dialog.elastic_net.lambda_.setText("0")
                with mock.patch.object(engine, "estimate", side_effect=AssertionError("a fit in the dialog")):
                    dialog.accept()
                self.expect(dialog.result is None and self.window.job is None
                            and dialog.error_field == engine.LAMBDA and dialog.tabs.currentIndex() == 1
                            and dialog.focusWidget() is dialog.elastic_net.lambda_,
                            "λ = 0 reached the worker or the focus is not on λ")
                self.shot(dialog, "dialog-lambda-refused")
                self.note(f"refused in the dialog: {dialog.banner.text()}")
                fill(dialog, options, linked)
                self.expect(not dialog.banner.isVisible(), "the correction did not clear the banner")
                for index, name in enumerate(PAGES):
                    dialog.tabs.setCurrentIndex(index)
                    self.shot(dialog, f"dialog-{name}")
                self.keys(dialog)
                dialog.tabs.setCurrentIndex(1)
                dialog.elastic_net.lambdas.setFocus()
                QTest.keyClick(dialog.elastic_net.lambdas, Qt.Key.Key_Return)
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
        self.ask(window.actions["elastic_net"].trigger, self.dialog_script(options, linked, record))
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
            fill(dialog, self.adapter.fixed_recipe())
            QTest.keyClick(dialog, Qt.Key.Key_Escape)
            self.expect(dialog.result is None, "Esc left a result")
            return False

        window.open_sheet(("data", "stima"))
        self.ask(window.actions["elastic_net"].trigger, script)
        self.expect(len(window.project.runs) == runs, "Esc added a result")
        self.note("Esc closed the dialog without a result")

    def change_rule(self, index):
        """Change parameters → one standard error: the chosen λ moves to 0.05 without any fit."""
        window = self.window
        counts = dict(engine.STATS)

        def script(dialog):
            choose(dialog.elastic_net.rule, engine.ONE_SE)
            dialog.accept()
            return True

        window.open_sheet(("result", index))
        with mock.patch.object(engine, "estimate", side_effect=AssertionError("a new fit")) as estimate:
            self.ask(window.change_parameters, script)
            self.expect(not estimate.called, "the change of rule refitted")
        run = window.project.runs[index]
        self.expect(engine.STATS == counts, f"work counters changed: {counts} -> {engine.STATS}")
        chosen = self.adapter.chosen(run.result)["lam"]
        self.expect(chosen == 0.05, f"one standard error chose λ = {chosen}")
        self.note(f"rule changed to one standard error: λ = {chosen}, work counters unchanged {counts}")
        return run

    def verify(self, document, first):
        path = self.folder / ("finestra.json" if first else f"{self.language}-finestra.json")
        path.write_text(json.dumps(document, ensure_ascii=False, indent=1, allow_nan=False), encoding="utf-8")
        done = subprocess.run([sys.executable, "-I", str(DATA / "verifica.py"), str(path)], capture_output=True,
                              text=True, check=False) if not getattr(sys, "frozen", False) else None
        if done is None:   # the portable executable has no interpreter for the script: same comparison in-process
            expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
            ok = self._compare(expected, document)
            self.note(f"verifier on the window's tables (in-process): {'PASS' if ok else 'FAIL'}")
            self.expect(ok, "verifier: FAIL")
        else:
            self.note(f"verifier on the window's tables: {done.stdout.strip() or done.stderr.strip()}")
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
            return type(actual) in (int, float) and math.isclose(actual, expected, abs_tol=1e-8, rel_tol=0)
        return expected == actual

    def digits(self, run):
        """Every stored digit of coefficients, path, MSE and predictions is on screen and on the clipboard."""
        window = self.window
        index = window.project.runs.index(run)
        tables = run.result.tables
        window.open_sheet(("result", index))
        checked = 0
        for title, headers in ((engine.COEFFICIENTS, ("Coefficient", "Penalized coefficient", "Centre", "Scale")),
                               (engine.PATH, ("λ", "Intercept", "Objective", "Largest scaled KKT violation")),
                               (engine.VALIDATION, ("λ", "Mean MSE", "SE", "MSE fold 1", "MSE fold 2", "MSE fold 3")),
                               (engine.PREDICTIONS, ("Observed", "Fitted", "Residual", "Out-of-fold prediction")),
                               (engine.EXTERNAL, ("Prediction",))):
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
        model = view.model()
        frame = tables[engine.COEFFICIENTS]
        column = list(frame.columns).index("Coefficient") + 1
        view.setCurrentIndex(model.index(1, column))
        view.copy()
        self.note(f"{checked} numbers of coefficients, path, cross-validation and predictions: every stored digit on "
                  "screen")
        lines = QApplication.clipboard().text().splitlines()
        if self.expect(lines, "Copy left the clipboard empty (a locked Windows session has no clipboard)"):
            copied = lines[-1].replace(",", ".")
            if self.expect(float(copied) == float(frame["Coefficient"].iloc[1]),
                           f"X1 copied as {copied!r}, stored {frame['Coefficient'].iloc[1]!r}"):
                self.note(f"Copy: {copied} on the clipboard, every stored digit")

    def graphs(self, first):
        window = self.window
        found = {item.method: index for index, item in enumerate(window.project.runs) if item.method in plot.METHODS}
        if not self.expect(list(found) == list(plot.METHODS), f"linked graphs: {list(found)}"):
            return None
        for method, stem in ((plot.PATH_METHOD, "percorso-coefficienti"), (plot.MSE_METHOD, "mse-lambda")):
            index = found[method]
            window.open_sheet(("graph", index))
            self.wait()
            figure = window.project.runs[index].result.figure
            if self.expect(figure is not None, f"{method}: no graph"):
                axes = figure.axes[0]
                self.expect(axes.get_xscale() == "log", f"{method}: the λ axis is not logarithmic")
                gids = {line.get_gid() for line in axes.lines}
                self.expect({plot.GID_MINIMUM, plot.GID_ONE_SE} <= gids, f"{method}: chosen λ not marked ({gids})")
                data = getattr(figure, plot.ATTR_DATA)
                self.note(f"{method}: logarithmic λ axis, minimum λ = {data['minimum']}, one-SE λ = {data['one_se']}, "
                          f"chosen {data['chosen']}")
            self.shot(window, f"graph-{stem}")
            if first:
                for suffix in ("png", "svg", "pdf"):
                    self.save_as(window.export, self.folder / f"{stem}.{suffix}")
        if first:
            self.note("both graphs exported as PNG, SVG and PDF")
        return found[plot.MSE_METHOD]

    def without_refit(self, index, graph):
        """A new graph title: no new fit and identical coefficients."""
        window = self.window
        before = window.project.runs[index].result.tables[engine.COEFFICIENTS].copy()
        counts = dict(engine.STATS)
        title = "Elastic net: MSE / λ"
        with mock.patch.object(engine, "estimate", side_effect=AssertionError("a new fit")) as estimate:
            run = window.project.runs[graph]
            window.open_sheet(("graph", graph))
            window.project.apply_format(run, {**(run.style or {}), "title": title})
            window.show_sheet("graph", graph)
            self.app.processEvents()
            self.wait()
            self.expect(window.project.runs[graph].result.figure.axes[0].get_title() == title, "title not applied")
            self.expect(not estimate.called, "a graph change refitted")
        self.expect(engine.STATS == counts, f"work counters changed: {counts} -> {engine.STATS}")
        pd.testing.assert_frame_equal(window.project.runs[index].result.tables[engine.COEFFICIENTS], before,
                                      check_exact=True)
        self.note("graph title changed: no new fit")

    def external_edit(self, index):
        """x of E01 edited in the prediction sheet: its prediction changes, no fit."""
        window = self.window
        counts = dict(engine.STATS)
        prediction = lambda: window.project.runs[index].result.tables[engine.EXTERNAL]["Prediction"].tolist()  # noqa
        before = prediction()
        with mock.patch.object(engine, "estimate", side_effect=AssertionError("a new fit")) as estimate:
            window.open_sheet(("data", "nuove"))
            window.edit_cell("nuove", 0, 2, "2")
            self.wait()
            after = prediction()
            self.expect(after[0] != before[0] and after[1] == before[1] and after[4] == before[4],
                        f"E01 prediction {before[0]!r} -> {after[0]!r}")
            window.undo()
            self.wait()
            self.expect(prediction()[0] == before[0], "undo did not restore the prediction of E01")
            self.expect(not estimate.called, "an edit of the prediction sheet refitted")
        self.expect(engine.STATS == counts, f"work counters changed: {counts} -> {engine.STATS}")
        self.note(f"x of E01 edited: prediction {before[0]!r} -> {after[0]!r}, work counters unchanged ({counts}); "
                  "undone")

    def recalculate(self, index):
        """A cell edited: one fit per model of the sheet; undo and redo come from the cache."""
        window = self.window
        models = sum(run.method == engine.METHOD and run.title == "stima" for run in window.project.runs)
        fits = engine.STATS["fits"]
        coefficient = lambda: window.project.runs[index].result.tables[engine.COEFFICIENTS]["Coefficient"].tolist()  # noqa
        before = coefficient()
        window.open_sheet(("data", "stima"))
        window.edit_cell("stima", 0, 1, "1.5")
        self.wait()
        changed = coefficient()
        self.expect(changed != before and engine.STATS["fits"] == fits + models,
                    f"an edit fitted {engine.STATS['fits'] - fits} times for {models} models")
        window.undo()
        self.wait()
        self.expect(coefficient() == before, "undo did not restore the coefficients")
        window.undo(redo=True)
        self.wait()
        self.expect(coefficient() == changed, "redo did not restore the edited coefficients")
        self.expect(engine.STATS["fits"] == fits + models, "undo or redo fitted again instead of using the cache")
        window.undo()
        self.wait()
        self.note(f"cell edit, undo, redo: {engine.STATS['fits'] - fits} new fits for {models} models of the sheet, "
                  "coefficients restored")

    def exclude(self, index):
        """An excluded cell: the row stays in the table with its reason; undo restores."""
        window = self.window
        before = window.project.runs[index].result.tables[engine.COEFFICIENTS].copy()
        window.open_sheet(("data", "stima"))
        window.sheet.setCurrentIndex(window.sheet.model().index(4, 2))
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
        frame = long_sheet()
        window.project.add_tables({"lungo": frame})
        window.project.dirty = False
        runs = len(window.project.runs)
        cached = len(engine._CACHE)
        options = {engine.RESPONSE: "R", engine.PREDICTORS: [f"P{i + 1}" for i in range(8)],
                   engine.ALPHA: 0.5, engine.CHOICE: engine.CROSS_VALIDATION,
                   engine.LAMBDAS: list(np.geomspace(1.0, 1e-4, 40)), engine.ASSIGNMENT: engine.RANDOM,
                   engine.FOLDS: 10, engine.SEED: 5, engine.RULE: engine.MINIMUM}
        window.open_sheet(("data", "lungo"))
        self.ask(window.actions["elastic_net"].trigger, self.dialog_script(options), wait=False)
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
        self.note(f"200 000 rows × 8 predictors, 40 λ, 10 folds cancelled from the window after 0.4 s: stopped in "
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
            self.escape()
            fixed, seconds = self.analyse(self.adapter.fixed_recipe())
            self.note(f"fixed α = 0.6, λ = 0.4 in {seconds:.2f} s")
            lasso, seconds = self.analyse(self.adapter.lasso_recipe())
            self.note(f"lasso α = 1, λ = 0.4 without standardization in {seconds:.2f} s")
            intercept, seconds = self.analyse(self.adapter.intercept_recipe())
            self.note(f"λ = 100, intercept only, in {seconds:.2f} s")
            main, seconds = self.analyse(self.adapter.cv_recipe(), linked=True, record=True)
            self.note(f"cross-validated model (6 λ, folds from the column Fold) with nuove and the two linked graphs "
                      f"in {seconds:.2f} s; work counters {dict(engine.STATS)}")
            index = window.project.runs.index(main)
            tables = main.result.tables
            self.expect(list(tables) == list(engine.TITLES), f"sheets {list(tables)}")
            minimum = {name: frame.copy() for name, frame in tables.items()}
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
            one_se = self.change_rule(index)
            self.verify(self.adapter.document(fixed.result, lasso.result, intercept.result, minimum, one_se.result),
                        first)
            graph = self.graphs(first)
            if graph is not None:
                self.without_refit(index, graph)
            self.external_edit(index)
            self.recalculate(index)
            self.exclude(index)
            self.change_parameters(index)
            if first:
                self.reference = [(run_.title, dict(run_.options),
                                   {name: frame.copy() for name, frame in run_.result.tables.items()})
                                  for run_ in window.project.runs if run_.method == engine.METHOD]
                self.saved = self.folder / "elastic-net.alab"
                window.project.save(self.saved)
                self.reopen()
            self.cancel()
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
            for index, run in enumerate(other.project.runs):
                other.open_sheet(("graph" if run.method in plot.METHODS else "result", index))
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
            linked = [run.method for run in other.project.runs if run.method in plot.METHODS]
            self.expect(linked == list(plot.METHODS), f"reopened linked graphs: {linked}")
            for method in plot.METHODS:
                graph = next(index for index, run in enumerate(other.project.runs) if run.method == method)
                other.open_sheet(("graph", graph))
                self.wait(other)
                figure = other.project.runs[graph].result.figure
                self.expect(figure is not None and figure.axes[0].get_xscale() == "log",
                            f"reopened {method}: no graph or λ axis not logarithmic")
            self.shot(other, "reopened")
            self.note("saved project reopened with identical sheets, the external predictions and both linked graphs")
        finally:
            other.project.dirty = False
            other.close()
            other.deleteLater()
            self.app.processEvents()

    def report(self):
        screen = self.app.primaryScreen()
        geometry = screen.availableGeometry() if screen else QRect()
        lines = [f"Trama Qt · Elastic net regression smoke · PySide6 {PYSIDE_VERSION} · platform "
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
    smoke = ElasticNetSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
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
        print("Usage: python -m trama_qt.elastic_net_smoke FOLDER [--dark] [--size 1024x768]")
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
    print(f"Elastic net regression smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
