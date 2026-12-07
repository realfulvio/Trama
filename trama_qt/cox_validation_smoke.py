"""External validation of a Cox model on the real Qt window:
``python -m trama_qt.cox_validation_smoke FOLDER [--dark] [--size 1024x768]``, or from the portable
``Trama.exe --smoke FOLDER --only qt-cox-validation [--theme dark] [--size 1024x768]``.

Conventions of ``python -m trama_qt --smoke``: the real screen, preferences in a temporary folder, synthetic data
only, English then Italian. In each language it puts the two R cohorts of the packet into a new project (worksheets
``formazione``, 120 subjects, and ``validazione``, 54 subjects), picks the Cox regression in the catalog of Analyze,
has the Validation page refused before any worker starts (time unit not confirmed), fills the page with Tab and Return,
and checks the window's sheets against R survival: predictions first, then Harrell, Uno and Brier. It records the
dialog pages, every result page and both linked graphs, reads every digit of the C indices on screen, edits only the
validation worksheet (no refit, the linked graphs follow), changes the graph style without a new validation, undoes and
redoes, runs a bootstrap, cancels a long one with the project unchanged, renames the validation worksheet (the recipe
follows), saves and reopens the project.

Writes into FOLDER: ``<lang>-*.png``; in the first language also ``tabelle.json`` (the window's sheets, read by
``tests/data/cox_validation/confronto_r.py``), ``risultato.json`` (the isolated case of the packet, from the engine,
for ``verifica.py``), ``calibrazione.png/.svg``, ``validazione.csv`` and ``validazione-esterna-cox.alab``;
``report.txt`` and ``status.txt``. Exit code 0 on PASS, 1 on FAIL.
"""
import json
import math
import os
from pathlib import Path
import runpy
import sys
import tempfile
import time
import traceback
from unittest import mock

os.environ.setdefault("MPLBACKEND", "QtAgg")  # before pyplot can be imported anywhere

import pandas as pd  # noqa: E402
from PySide6 import __version__ as PYSIDE_VERSION  # noqa: E402
from PySide6.QtCore import QRect, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog  # noqa: E402

from analisi import cox_outputs as cox, cox_validation as cv, cox_validation_plot as plot  # noqa: E402

from .smoke import LANGUAGES, Smoke  # noqa: E402

DATA = Path(__file__).resolve().parent.parent / "tests" / "data" / "cox_validation"
ESTIMATION, VALIDATION = "formazione", "validazione"
MODEL = {"Time": "time", "Event": "event", "Predictors": ["x", "z"]}
PAGE = {cv.UNITS: True, cv.HORIZONS: "1; 2; 4", cv.TAU: "4", cv.CALIBRATION_TIME: "4", cv.GROUPS: "5"}
BOOTSTRAP = {cv.BOOTSTRAP: True, cv.REPLICATES: "200", cv.SEED: "134"}


def cohorts():
    folder = DATA / "dati" / "oracolo-r"
    return {ESTIMATION: pd.read_csv(folder / "oracolo-formazione.csv"),
            VALIDATION: pd.read_csv(folder / "oracolo-validazione.csv")}


def choose(box, value):
    position = box.findData(value)
    if position < 0:
        raise KeyError(f"{box.objectName()}: {value!r} not among {[box.itemData(i) for i in range(box.count())]}")
    box.setCurrentIndex(position)


def pick(dialog, name, names):
    box = dialog.controls[name][1]
    for index in range(box.count()):
        item = box.item(index)
        item.setCheckState(Qt.CheckState.Checked if item.text() in names else Qt.CheckState.Unchecked)


def fill(dialog, values):
    """Recipe values through the widgets of the Validation page (the sheet first: it enables the rest)."""
    editor = dialog.cox_validation
    lines = {cv.EVENT_VALUE: editor.event_value, cv.CENSOR_VALUE: editor.censor_value, cv.TAU: editor.tau,
             cv.CALIBRATION_TIME: editor.calibration_time, cv.GROUPS: editor.groups, cv.LEVEL: editor.level,
             cv.REPLICATES: editor.replicates, cv.SEED: editor.seed, cv.HORIZONS: editor.horizons}
    checks = {cv.ENABLE: editor.enable, cv.UNITS: editor.units, cv.BOOTSTRAP: editor.bootstrap,
              cv.CALIBRATION_GRAPH: editor.calibration_graph, cv.BRIER_GRAPH: editor.brier_graph}
    if cv.ENABLE in values:
        editor.enable.setChecked(bool(values[cv.ENABLE]))
    if cv.SHEET in values:
        choose(editor.sheet, values[cv.SHEET])
    for name, value in values.items():
        if name in (cv.ENABLE, cv.SHEET):
            continue
        if name in lines:
            lines[name].setText(str(value))
        elif name in checks:
            checks[name].setChecked(bool(value))
        elif name == cv.COLUMNS:
            for row in range(editor.mapping.rowCount()):
                key = editor.mapping.item(row, 0).data(Qt.ItemDataRole.UserRole)
                if key in value:
                    choose(editor.mapping.cellWidget(row, 1), value[key])
        else:  # pragma: no cover - a smoke typo
            raise KeyError(name)


def _plain(value):
    if hasattr(value, "item"):
        value = value.item()
    return None if isinstance(value, float) and math.isnan(value) else value


def tables_json(tables):
    """The validation sheets as JSON records (the row names of Validation as a Measure column)."""
    out = {}
    for name in cv.SHEETS:
        frame = tables[name]
        if name == cv.VALIDATION_SHEET:
            frame = frame.reset_index()
        out[name] = [{key: _plain(value) for key, value in record.items()} for record in frame.to_dict("records")]
    return out


def comparison():
    return runpy.run_path(str(DATA / "confronto_r.py"))


class CoxValidationSmoke(Smoke):
    def __init__(self, folder, dark=False, size=None):
        super().__init__(folder)
        self.dark = dark
        self.size = size
        self.saved = None
        self.reference = None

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

    def wait(self, window=None, timeout=180):
        window = window or self.window
        end = time.monotonic() + timeout
        while window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(.02)
        self.app.processEvents()
        self.expect(window.job is None, "a calculation is still running")

    def ask(self, command, script):
        from .analysis_dialog import AnalysisDialog
        seen = []

        def exec_(dialog):
            seen.append(dialog)
            dialog.show()
            self.app.processEvents()
            accepted = script(dialog)
            return QDialog.DialogCode.Accepted if accepted and dialog.result else QDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", exec_):
            command()
        self.expect(seen, "the analysis dialog did not open")

    def save_as(self, command, path):
        with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), "")):
            command()
        self.expect(path.exists() and path.stat().st_size > 0, f"{path.name} was not written")

    def page_index(self, dialog):
        return next(i for i in range(dialog.tabs.count())
                    if dialog.tabs.widget(i).widget().layout() is dialog.cox_validation.form)

    def first_dialog(self, dialog):
        from PySide6.QtTest import QTest
        from .labels import method_label
        dialog.query.setText(method_label(cox.METHOD))
        items = [dialog.methods.topLevelItem(group).child(row)
                 for group in range(dialog.methods.topLevelItemCount())
                 for row in range(dialog.methods.topLevelItem(group).childCount())]
        dialog._picked(next(item for item in items if item.data(0, Qt.ItemDataRole.UserRole) == cox.METHOD))
        for name in ("Time", "Event"):
            choose(dialog.controls[name][1], MODEL[name])
        pick(dialog, "Predictors", set(MODEL["Predictors"]))
        editor = dialog.cox_validation
        self.expect(editor is not None and not editor.enable.isChecked(), "the Validation page is missing or on")
        page = self.page_index(dialog)
        fill(dialog, {cv.ENABLE: True, cv.SHEET: VALIDATION})
        self.expect(editor.current() == ("time", "event", {"x": "x", "z": "z"}),
                    f"identical names were not proposed: {editor.current()}")
        with mock.patch.object(cv, "fitted", side_effect=AssertionError("a fit in the dialog")):
            dialog.accept()
        self.expect(dialog.result is None and self.window.job is None and dialog.error_field == cv.UNITS,
                    f"the unconfirmed time unit reached the worker ({dialog.error_field})")
        self.expect(dialog.tabs.currentIndex() == page, "the refusal did not show the Validation page")
        self.shot(dialog, "dialog-refused")
        self.note(f"refused in the dialog: {dialog.banner.text()}")
        fill(dialog, PAGE)
        self.expect(not dialog.banner.isVisible(), "the correction did not clear the banner")
        dialog.tabs.setCurrentIndex(0)
        self.shot(dialog, "dialog-variables")
        dialog.tabs.setCurrentIndex(page)
        self.shot(dialog, "dialog-validation")
        editor.horizons.setFocus()
        self.app.processEvents()
        focus = dialog.focusWidget()
        QTest.keyClick(editor.horizons, Qt.Key.Key_Tab)
        self.expect(focus is None or dialog.focusWidget() is not focus, "Tab did not move the focus")
        editor.groups.setFocus()
        QTest.keyClick(editor.groups, Qt.Key.Key_Return)  # Return confirms
        self.expect(dialog.result is not None, f"Return did not confirm: {dialog.banner.text()!r}")
        return True

    def check_oracle(self, tables):
        found = comparison()["differences"](tables)
        for name, difference in found.items():
            self.expect(difference <= 1e-10, f"{name}: difference from R {difference:.3g}")
        self.note("R survival: " + ", ".join(f"{name} {difference:.2g}" for name, difference in found.items()))

    def check_digits(self, window, tables):
        """Every digit of Harrell C on screen and in Copy."""
        index = list(tables).index(cv.VALIDATION_SHEET)
        window.result_tabs.setCurrentIndex(index)
        view = window.result_tabs.currentWidget()
        model = view.model()
        frame = tables[cv.VALIDATION_SHEET]
        column = list(frame.columns).index("Estimate") + 1
        for row in range(2):
            value = float(frame["Estimate"].iloc[row])
            shown = model.display_text(row, column).replace(",", ".")
            self.expect(shown == repr(value), f"{frame.index[row]} shown as {shown!r}, value {value!r}")
        view.setCurrentIndex(model.index(0, column))
        view.copy()
        lines = QApplication.clipboard().text().splitlines()
        if not self.expect(lines, "Copy left the clipboard empty (a locked Windows session has no clipboard)"):
            return
        copied = lines[-1].replace(",", ".")
        self.expect(copied == repr(float(frame["Estimate"].iloc[0])), f"Harrell C copied as {copied!r}")

    def run_index(self, window, method):
        return next(i for i, run in enumerate(window.project.runs) if run.method == method)

    def second_sheet_only(self, index):
        """An edit of the validation worksheet: new metrics, the same fit, the linked graphs follow; undo, redo."""
        window = self.window
        fits = cv.STATS["fits"]
        before = window.project.runs[index].result.tables[cv.VALIDATION_SHEET].copy()
        window.open_sheet(("data", VALIDATION))
        window.edit_cell(VALIDATION, 0, 3, "3")  # x of V1
        self.wait()
        run = window.project.runs[index]
        changed = run.result.tables[cv.VALIDATION_SHEET].copy()
        self.expect(cv.STATS["fits"] == fits, f"an edit of the validation sheet refitted ({cv.STATS['fits'] - fits})")
        self.expect(not changed["Estimate"].equals(before["Estimate"]), "the metrics did not change")
        brier_index = self.run_index(window, plot.BRIER_METHOD)
        window.open_sheet(("graph", brier_index))
        self.wait()
        line = next(item for item in window.project.runs[brier_index].result.figure.axes[0].lines
                    if item.get_gid() == plot.GID_LINE)
        self.expect(list(map(float, line.get_ydata())) == run.result.tables[cv.BRIER_SHEET]["Brier"].tolist(),
                    "the Brier graph did not follow the new sheet")
        window.undo()
        self.wait()
        pd.testing.assert_frame_equal(window.project.runs[index].result.tables[cv.VALIDATION_SHEET], before)
        window.undo(redo=True)
        self.wait()
        pd.testing.assert_frame_equal(window.project.runs[index].result.tables[cv.VALIDATION_SHEET], changed)
        window.undo()
        self.wait()
        self.expect(cv.STATS["fits"] == fits, "undo or redo refitted the model")
        self.note("an edit of the validation sheet, undo and redo: new metrics, no refit, linked graphs followed")

    def style_without_validation(self, index):
        window = self.window
        calibration = self.run_index(window, plot.CALIBRATION_METHOD)
        child = window.project.runs[calibration]
        with mock.patch.object(cv, "validate", side_effect=AssertionError("a new validation")) as validate, \
                mock.patch.object(cv, "fitted", side_effect=AssertionError("a new fit")) as fit:
            window.open_sheet(("graph", calibration))
            window.project.apply_format(child, {**(child.style or {}), "title": "Calibrazione $t$"})
            window.show_sheet("graph", calibration)
            self.app.processEvents()
            title = window.project.runs[calibration].result.figure.axes[0].get_title()
            self.expect(title == "Calibrazione $t$", f"title not applied: {title!r}")
            self.expect(not validate.called and not fit.called, "a graph style repeated the validation")
        self.note("a style change of the linked calibration graph: no fit, no validation")

    def bootstrap(self, index):
        window = self.window

        def script(dialog):
            fill(dialog, BOOTSTRAP)
            dialog.tabs.setCurrentIndex(self.page_index(dialog))
            self.shot(dialog, "dialog-bootstrap")
            dialog.accept()
            return True

        window.open_sheet(("result", index))
        started = time.perf_counter()
        self.ask(window.change_parameters, script)
        self.wait()
        run = window.project.runs[index]
        self.expect(run.calculation_error is None, f"bootstrap not calculated: {run.calculation_error}")
        frame = run.result.tables[cv.VALIDATION_SHEET]
        self.note(f"bootstrap 54 × 200 in {time.perf_counter() - started:.2f} s; valid "
                  f"{frame['Valid replicates'].tolist()[:2]}, Harrell C {float(frame['CI lower'].iloc[0])!r}–"
                  f"{float(frame['CI upper'].iloc[0])!r}")
        self.expect(frame["Valid replicates"].iloc[0] == 200, "valid replicates")
        plots = [r for r in window.project.runs if r.method in plot.METHODS]
        self.expect(len(plots) == 2, f"{len(plots)} linked graphs after changing parameters")
        window.open_sheet(("result", index))
        window.result_tabs.setCurrentIndex(list(run.result.tables).index(cv.VALIDATION_SHEET))
        self.shot(window, "result-bootstrap")

    def cancel(self, index):
        window = self.window
        run = window.project.runs[index]
        options, result, count = dict(run.options), run.result, len(window.project.runs)

        def script(dialog):
            fill(dialog, {cv.REPLICATES: "100000"})
            dialog.accept()
            return True

        window.open_sheet(("result", index))
        self.ask(window.change_parameters, script)
        end = time.monotonic() + 10
        while window.job is not None and window.job.control.progress()[0] < 20 and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(.01)
        self.expect(window.job is not None, "the long bootstrap finished before it could be cancelled")
        window.cancel_calculation()
        self.wait()
        run = window.project.runs[index]
        self.expect(run.options == options and run.result is result and len(window.project.runs) == count,
                    "the cancelled bootstrap changed the project")
        self.note("a 100 000-replicate bootstrap cancelled from the window: recipe and result unchanged")

    def rename(self, index):
        window = self.window
        window.project.rename_sheet(("data", VALIDATION), "coorte esterna")
        self.expect(window.project.runs[index].options[cv.SHEET] == "coorte esterna",
                    "the recipe did not follow the renamed worksheet")
        window.project.rename_sheet(("data", "coorte esterna"), VALIDATION)
        self.wait()
        self.note("the recipe followed a renamed validation worksheet")

    def run_language(self, language):
        from analisi.i18n import set_language
        from . import theme
        from .window import MainWindow
        self.language = language
        set_language(language)
        theme.install_qt_translations(self.app, language)
        first = language == LANGUAGES[0]
        self.window = window = MainWindow()
        window.error = lambda error: self.problem(f"error shown: {error}")
        available = self.screen_rect(window)
        width, height = self.size or (1600, 1000)
        window.resize(min(width, available.width()), min(height, available.height()))
        window.show()
        theme.keep_on_screen(window)
        self.app.processEvents()
        try:
            cv.clear_cache()
            window.project.add_tables(cohorts())
            window.project.dirty = False
            window.show_sheet("data", ESTIMATION)
            self.app.processEvents()
            fits = cv.STATS["fits"]
            started = time.perf_counter()
            self.ask(window.actions["analyze"].trigger, self.first_dialog)
            self.wait()
            index = self.run_index(window, cox.METHOD)
            run = window.project.runs[index]
            self.note(f"fit, validation and both linked graphs: {time.perf_counter() - started:.2f} s")
            self.expect(run.calculation_error is None and run.result is not None,
                        f"not calculated: {run.calculation_error}")
            self.expect(cv.STATS["fits"] == fits + 1, f"{cv.STATS['fits'] - fits} fits for one analysis")
            self.expect(not set(cv.LINKED) & set(run.options), "the one-time graph requests stayed in the recipe")
            tables = run.result.tables
            self.check_oracle(tables)
            window.open_sheet(("result", index))
            for position, name in enumerate(tables):
                if name in cv.SHEETS:
                    window.result_tabs.setCurrentIndex(position)
                    self.shot(window, f"page-{position + 1}")
            self.check_digits(window, tables)
            if first:
                (self.folder / "tabelle.json").write_text(json.dumps(tables_json(tables)), encoding="utf-8")
                window.result_tabs.setCurrentIndex(list(tables).index(cv.VALIDATION_SHEET))
                self.save_as(window.export, self.folder / "validazione.csv")
                exported = pd.read_csv(self.folder / "validazione.csv")
                self.expect(exported["Estimate"].iloc[0] == tables[cv.VALIDATION_SHEET]["Estimate"].iloc[0],
                            "the CSV lost digits of Harrell C")
            for method in plot.METHODS:
                graph = self.run_index(window, method)
                window.open_sheet(("graph", graph))
                self.wait()
                self.expect(window.project.runs[graph].result.figure is not None, f"no {method}")
                self.shot(window, "graph-calibration" if method == plot.CALIBRATION_METHOD else "graph-brier")
                if first and method == plot.CALIBRATION_METHOD:
                    for suffix in ("png", "svg"):
                        self.save_as(window.export, self.folder / f"calibrazione.{suffix}")
            self.second_sheet_only(index)
            self.style_without_validation(index)
            self.rename(index)
            self.bootstrap(index)
            self.cancel(index)
            if first:
                self.reference = [{name: frame.copy() for name, frame in (r.result.tables if r.result else {}).items()}
                                  for r in window.project.runs]
                self.saved = self.folder / "validazione-esterna-cox.alab"
                window.project.save(self.saved)
                self.reopen()
                isolated = runpy.run_path(str(DATA / "risultato_motore.py"))["result"]()
                (self.folder / "risultato.json").write_text(json.dumps(isolated, indent=2), encoding="utf-8")
                compare = runpy.run_path(str(DATA / "verifica.py"))["compare"]
                try:
                    compare(json.loads((DATA / "atteso.json").read_text(encoding="utf-8")), isolated)
                    self.note("packet verifier on risultato.json (isolated engine case): PASS")
                except ValueError as error:
                    self.problem(f"packet verifier: {error}")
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
            cv.clear_cache()
            fits = cv.STATS["fits"]
            started = time.perf_counter()
            other.open_path(self.saved)
            self.wait(other)
            for index, run in enumerate(other.project.runs):
                if run.method in plot.METHODS:
                    other.open_sheet(("graph", index))
                    self.wait(other)
                    self.expect(other.project.runs[index].result.figure is not None, f"graph {index} not reopened")
            self.note(f"reopened and recalculated in {time.perf_counter() - started:.2f} s "
                      f"({cv.STATS['fits'] - fits} fit in the new window)")
            for index, tables in enumerate(self.reference):
                reopened = other.project.runs[index]
                for name, frame in tables.items():
                    try:
                        pd.testing.assert_frame_equal(reopened.result.tables[name], frame, obj=name, check_exact=True)
                    except AssertionError as error:
                        self.problem(f"reopened {name} differs: {error}")
            index = self.run_index(other, cox.METHOD)
            self.expect(not set(cv.LINKED) & set(other.project.runs[index].options), "graph requests were saved")
            self.expect(len([r for r in other.project.runs if r.method in plot.METHODS]) == 2,
                        "the reopened project does not have exactly two linked graphs")
            other.open_sheet(("graph", self.run_index(other, plot.CALIBRATION_METHOD)))
            self.shot(other, "reopened-calibration")
            self.note("saved project reopened with identical sheets and both graphs")
        finally:
            other.project.dirty = False
            other.close()
            other.deleteLater()
            self.app.processEvents()

    def report(self):
        screen = self.app.primaryScreen()
        geometry = screen.availableGeometry() if screen else QRect()
        scale = os.environ.get("QT_SCALE_FACTOR")
        lines = [f"Trama Qt · Cox external validation smoke · PySide6 {PYSIDE_VERSION} · platform "
                 f"{self.app.platformName()} · theme {'dark' if self.dark else 'light'} · window "
                 f"{self.size or (1600, 1000)}" + (f" · QT_SCALE_FACTOR={scale} (emulated)" if scale else ""),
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
    smoke = CoxValidationSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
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
        print("Usage: python -m trama_qt.cox_validation_smoke FOLDER [--dark] [--size 1024x768]")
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
    print(f"Cox external validation smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
