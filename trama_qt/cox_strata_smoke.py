"""Stratified Cox regression on the real Qt window: ``python -m trama_qt.cox_strata_smoke FOLDER [--dark]``.

Conventions of ``python -m trama_qt --smoke`` (``trama_qt/smoke.py``): the real screen, preferences in a temporary
folder, synthetic data only, English then Italian. In each language it opens ``tests/data/cox-strata/dati.csv``,
has a stratification column that is also a predictor, and then Exact ties with a stratum, refused in the dialog on the
Strata control, runs the stratified fit with the proportional hazards test and a survival profile in each stratum,
records the dialog and every result page, edits a cell, excludes a row and undoes (automatic recalculation), saves
the project and reopens it in a new window.

Writes into FOLDER: ``<lang>-*.png`` (as drawn at this scale); in the first language also ``cox-strata.alab``,
``coefficients.csv`` and ``strata.csv``; ``report.txt`` and ``status.txt``. Exit code 0 on PASS, 1 on FAIL.
"""
import os
from pathlib import Path
import sys
import tempfile
import time
import traceback
from unittest import mock

os.environ.setdefault("MPLBACKEND", "QtAgg")  # before pyplot can be imported anywhere

import pandas as pd  # noqa: E402
from PySide6 import __version__ as PYSIDE_VERSION  # noqa: E402
from PySide6.QtCore import QRect, Qt  # noqa: E402
from PySide6.QtWidgets import QDialog, QFileDialog  # noqa: E402

from analisi import cox_exact, cox_outputs as cox, cox_ph_test as ph, cox_strata  # noqa: E402

from .smoke import LANGUAGES, Smoke  # noqa: E402

CSV = Path(__file__).resolve().parent.parent / "tests" / "data" / "cox-strata" / "dati.csv"
SAVED = {"Time": "Tempo", "Event": "Evento", "Predictors": ["X", "Gruppo"], "Categorical predictors": ["Gruppo"]}
# Coefficients of ``atteso-coefficienti.csv`` (R survival), Efron.
EFRON = {"X": 0.453412631011355}


def choose(dialog, name, value):
    control = dialog.controls[name][1]
    if hasattr(control, "findData"):
        control.setCurrentIndex(control.findData(value))
    elif hasattr(control, "setChecked"):
        control.setChecked(bool(value))


def pick(dialog, name, names):
    box = dialog.controls[name][1]
    for index in range(box.count()):
        item = box.item(index)
        item.setCheckState(Qt.CheckState.Checked if item.text() in names else Qt.CheckState.Unchecked)


class StrataSmoke(Smoke):
    def __init__(self, folder, dark=False):
        super().__init__(folder)
        self.dark = dark
        self.saved = None
        self.reference = None

    def note(self, text):
        self.notes.append(f"[{self.language}] {text}")

    def expect(self, condition, text):
        if not condition:
            self.problem(text)
        return bool(condition)

    def shot(self, widget, name):
        from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
        for canvas in widget.findChildren(FigureCanvasQTAgg):
            if canvas.isVisible():
                canvas.draw()
        end = time.monotonic() + .25
        while time.monotonic() < end:
            self.app.processEvents()
            time.sleep(.01)
        super().shot(widget, name)

    def wait(self, window=None, timeout=120):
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

    def dialog_script(self, dialog):
        from .labels import method_label
        dialog.query.setText(method_label(cox.METHOD))
        items = [dialog.methods.topLevelItem(group).child(row)
                 for group in range(dialog.methods.topLevelItemCount())
                 for row in range(dialog.methods.topLevelItem(group).childCount())]
        dialog._picked(next(item for item in items if item.data(0, Qt.ItemDataRole.UserRole) == cox.METHOD))
        for name, value in (("Time", "Tempo"), ("Event", "Evento")):
            choose(dialog, name, value)
        pick(dialog, "Predictors", {"X", "Gruppo"})
        pick(dialog, "Categorical predictors", {"Gruppo"})
        choose(dialog, cox_exact.TIES, "Efron")
        # A column that plays another role is refused on the Strata control.
        choose(dialog, cox_strata.STRATA, "Gruppo")
        dialog.accept()
        # The virtual screen has no window manager: the dialog is not the active window, so it reports no focus
        # widget. The control that takes the focus is checked in tests/test_qt_cox_strata.py.
        self.expect(dialog.result is None and dialog.error_field == cox_strata.STRATA
                    and dialog.focusWidget() in (None, dialog.controls[cox_strata.STRATA][1]),
                    "a predictor as Strata was not refused on the Strata control")
        self.shot(dialog, "dialog-error-role")
        self.note(f"refused in the dialog: {dialog.banner.text()}")
        # Exact ties keep their choice and refuse the stratification on the same control.
        choose(dialog, cox_exact.TIES, cox_exact.EXACT)
        choose(dialog, cox_strata.STRATA, "Centro")
        dialog.accept()
        self.expect(dialog.result is None and dialog.error_field == cox_strata.STRATA
                    and dialog.controls[cox_exact.TIES][1].currentData() == cox_exact.EXACT,
                    "Exact ties with Strata were not refused with the method kept")
        self.shot(dialog, "dialog-error-exact")
        self.note(f"refused in the dialog: {dialog.banner.text()}")
        choose(dialog, cox_exact.TIES, "Efron")
        choose(dialog, ph.PH_TEST, True)
        choose(dialog, "Predict survival", True)
        editor = dialog.controls[cox.PROFILES][1]
        for stratum in ("Nord", "Sud"):
            editor.add_profile()
            row = editor.table.rowCount() - 1
            editor.table.item(row, 0).setText(stratum)
            editor.table.item(row, 1).setText("0,5")
            editor.table.cellWidget(row, 2).setCurrentText("B")
            editor.table.cellWidget(row, 3).setCurrentText(stratum)
        self.shot(dialog, "dialog")
        dialog.accept()
        self.expect(dialog.result is not None, f"the corrected dialog was refused: {dialog.banner.text()!r}")
        return True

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
        window.resize(min(1600, available.width()), min(1000, available.height()))
        window.show()
        theme.keep_on_screen(window)
        self.app.processEvents()
        try:
            window.open_path(CSV)
            self.wait()
            title = window.selected[1]
            started = time.perf_counter()
            self.ask(window.actions["analyze"].trigger, self.dialog_script)
            self.wait()
            run = window.project.runs[-1]
            index = window.project.runs.index(run)
            self.note(f"calculation (82 complete rows, 2 strata, test and two profiles): "
                      f"{time.perf_counter() - started:.2f} s")
            self.expect(run.calculation_error is None and run.result is not None,
                        f"not calculated: {run.calculation_error}")
            self.expect(run.options["Strata"] == "Centro", f"recipe {run.options}")
            tables = run.result.tables
            self.expect(list(tables)[:3] == ["Coefficients", "Model", "Reference levels"] and "Strata" in tables
                        and ph.SHEET in tables and "Predicted survival" in tables, f"sheets {list(tables)}")
            estimate = float(tables["Coefficients"].loc["X", "Estimate"])
            self.expect(abs(estimate - EFRON["X"]) <= 1e-7 * (1 + abs(EFRON["X"])),
                        f"X estimate {estimate!r} differs from R {EFRON['X']!r}")
            self.note("X {!r}, log-likelihood {!r}".format(estimate, tables["Model"].loc["Log likelihood", "Value"]))
            window.open_sheet(("result", index))
            for name in tables:
                window.result_tabs.setCurrentIndex(list(tables).index(name))
                self.shot(window, "page-" + name.lower().replace(" ", "-"))
                if first and name in ("Coefficients", "Strata"):
                    self.save_as(window.export, self.folder / f"{name.lower()}.csv")
            window.open_sheet(("graph", index))
            self.shot(window, "page-graph")
            if first:
                self.saved = self.folder / "cox-strata.alab"
                window.project.save(self.saved)
                self.reference = {name: frame.copy() for name, frame in tables.items()}
            self.recalculate(title, index)
            self.reopen()
        except Exception:  # noqa: BLE001 - the report must say what broke, then the next language runs.
            self.problem("stopped:\n" + traceback.format_exc())
        finally:
            window.project.dirty = False
            window.close()
            window.deleteLater()
            self.app.processEvents()

    def recalculate(self, title, index):
        window = self.window
        before = window.project.runs[index].result.tables["Strata"].copy()
        window.open_sheet(("data", title))
        window.edit_cell(title, 0, 5, "Sud")  # row 1 moves from Nord to Sud
        self.wait()
        after = window.project.runs[index].result.tables["Strata"]
        self.expect(after["N"].tolist() == [before["N"].iat[0] - 1, before["N"].iat[1] + 1],
                    f"moving a row between strata did not recalculate: {after['N'].tolist()}")
        window.undo()
        self.wait()
        restored = window.project.runs[index].result.tables["Strata"]
        self.expect(restored.equals(before), "undo did not restore the strata")
        self.note("moving a row to the other stratum recalculated; undo restored the strata")

    def reopen(self):
        from .window import MainWindow
        if self.saved is None:
            return
        other = MainWindow()
        other.error = lambda error: self.problem(f"error shown on reopen: {error}")
        other.show()
        try:
            other.open_path(self.saved)
            self.wait(other)
            other.open_sheet(("graph", 0))
            self.wait(other)
            reopened = other.project.runs[0]
            for name, frame in self.reference.items():
                try:
                    pd.testing.assert_frame_equal(reopened.result.tables[name], frame, obj=name)
                except AssertionError as error:
                    self.problem(f"reopened {name} differs: {error}")
            self.shot(other, "reopened")
            self.note("saved project reopened with identical sheets")
        finally:
            other.project.dirty = False
            other.close()
            other.deleteLater()
            self.app.processEvents()

    def report(self):
        screen = self.app.primaryScreen()
        geometry = screen.availableGeometry() if screen else QRect()
        lines = [f"Trama Qt · Stratified Cox smoke · PySide6 {PYSIDE_VERSION} · platform "
                 f"{self.app.platformName()} · theme {'dark' if self.dark else 'light'}",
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


def run(folder, languages=LANGUAGES, dark=False):
    from analisi.i18n import active_language, set_language
    from . import theme
    smoke = StrataSmoke(folder, dark)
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
    folders = [argument for argument in argv if not argument.startswith("--")]
    if len(folders) != 1:
        print("Usage: python -m trama_qt.cox_strata_smoke FOLDER [--dark]")
        return 2
    dark = "--dark" in argv
    with tempfile.TemporaryDirectory() as config, \
            mock.patch.dict(os.environ, {"APPDATA": config, "XDG_CONFIG_HOME": config}):
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtWidgets import QApplication
        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
        app = QApplication.instance() or QApplication([sys.argv[0]])
        app.setApplicationName("Trama")
        import matplotlib
        matplotlib.use("QtAgg")
        from . import theme
        theme.load_fonts()
        theme.apply(app, dark=dark)
        status = run(folders[0], dark=dark)
    print(f"Stratified Cox smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
