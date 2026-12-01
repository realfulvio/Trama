"""Meta-regression (REML) on the real Qt window:
``python -m trama_qt.meta_regression_smoke FOLDER [--dark]``.

Conventions of ``python -m trama_qt --smoke`` (``trama_qt/smoke.py``): the real screen, preferences in a temporary
folder, synthetic data only, English then Italian. In each language it opens ``tests/data/meta_regression/dati.csv``
(24 synthetic studies: weeks, setting, difference, ratio and SE; one blank effect, one blank moderator, two studies with
the same name), finds the analysis in the catalog, has a text column chosen as numeric and a missing reference level
refused in the dialog before any worker starts, runs the difference model, records the dialog and every result page,
switches to a ratio with Wald and back, edits two cells, excludes a cell and undoes (automatic recalculation), changes a
parameter and presses Cancel in the dialog, then saves the project and reopens it in a new window.

Writes into FOLDER: ``<lang>-*.png``; in the first language also ``profilo.png/.svg/.pdf``, ``coefficienti.csv`` and
``meta-regressione.alab``; ``report.txt`` and ``status.txt``. Exit code 0 on PASS, 1 on FAIL.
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
from PySide6.QtWidgets import QCheckBox, QDialog, QFileDialog, QPlainTextEdit  # noqa: E402

from analisi import meta_regression as mr  # noqa: E402

from .smoke import LANGUAGES, Smoke  # noqa: E402

CSV = Path(__file__).resolve().parent.parent / "tests" / "data" / "meta_regression" / "dati.csv"
COLUMNS = {"Study": "Studio", "Estimate": "Effetto", "Standard error": "Se", "Measure": "Difference",
           "Numeric moderators": ["Settimane"], "Categorical moderators": ["Modalita"],
           "Reference levels": "Modalita = Ambulatorio", "Inference": "Modified Knapp–Hartung",
           "Profile variable": "Settimane", "Profile values": "0; 12; 24"}


def fill(dialog, values):
    for name, value in values.items():
        _kind, control = dialog.controls[name]
        if isinstance(control, QCheckBox):
            control.setChecked(bool(value))
        elif isinstance(control, QPlainTextEdit):
            control.setPlainText(str(value))
        elif hasattr(control, "item"):
            for index in range(control.count()):
                item = control.item(index)
                item.setCheckState(Qt.CheckState.Checked if item.text() in value else Qt.CheckState.Unchecked)
        else:
            control.setCurrentIndex(control.findData(value if value is not None else ""))


class MetaRegressionSmoke(Smoke):
    def __init__(self, folder, dark=False):
        super().__init__(folder)
        self.dark = dark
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

    def first_dialog(self, dialog):
        from .labels import method_label
        dialog.query.setText(method_label(mr.METHOD))
        items = [dialog.methods.topLevelItem(group).child(row)
                 for group in range(dialog.methods.topLevelItemCount())
                 for row in range(dialog.methods.topLevelItem(group).childCount())]
        dialog._picked(next(item for item in items if item.data(0, Qt.ItemDataRole.UserRole) == mr.METHOD))
        self.shot(dialog, "dialog-empty")
        fill(dialog, {**COLUMNS, "Numeric moderators": ["Modalita"], "Categorical moderators": [],
                      "Reference levels": "", "Profile variable": None, "Profile values": ""})
        with mock.patch.object(mr, "_reml", side_effect=AssertionError("a fit in the dialog")):
            dialog.accept()
        self.expect(dialog.result is None and self.window.job is None, "a text moderator reached the worker")
        self.expect(dialog.focusWidget() is dialog.controls["Numeric moderators"][1], "Numeric moderators not focused")
        self.shot(dialog, "dialog-error")
        self.note(f"refused in the dialog: {dialog.banner.text()}")
        fill(dialog, {**COLUMNS, "Reference levels": "Modalita = Zeta"})
        with mock.patch.object(mr, "_reml", side_effect=AssertionError("a fit in the dialog")):
            dialog.accept()
        self.expect(dialog.result is None and dialog.focusWidget() is dialog.controls["Reference levels"][1],
                    "a missing reference level was not refused on its field")
        self.note(f"refused in the dialog: {dialog.banner.text()}")
        fill(dialog, COLUMNS)
        self.shot(dialog, "dialog-data")
        dialog.tabs.setCurrentIndex(1)
        self.shot(dialog, "dialog-model")
        dialog.tabs.setCurrentIndex(2)
        self.shot(dialog, "dialog-profile")
        dialog.tabs.setCurrentIndex(0)
        dialog.accept()
        self.expect(dialog.result is not None, f"the corrected dialog was refused: {dialog.banner.text()!r}")
        return True

    def change(self, index, values):
        def script(dialog):
            fill(dialog, values)
            dialog.accept()
            return True
        self.window.open_sheet(("result", index))
        self.wait()
        self.ask(self.window.change_parameters, script)
        self.wait()
        return self.window.project.runs[index]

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
            self.ask(window.actions["analyze"].trigger, self.first_dialog)
            self.wait()
            run = window.project.runs[-1]
            index = window.project.runs.index(run)
            self.note(f"first calculation (22 studies): {time.perf_counter() - started:.2f} s")
            self.expect(run.calculation_error is None and run.result is not None,
                        f"not calculated: {run.calculation_error}")
            tables = run.result.tables
            self.expect(list(tables) == [mr.MODEL_SHEET, mr.COEFFICIENT_SHEET, mr.STUDY_SHEET, mr.OMITTED_SHEET,
                                         mr.PROFILE_SHEET], f"sheets {list(tables)}")
            model = tables[mr.MODEL_SHEET].iloc[0]
            self.expect((model["N"], model["Rank"], model["Residual df"]) == (22, 3, 19),
                        f"N, rank, df: {model['N']}, {model['Rank']}, {model['Residual df']}")
            self.note(f"Tau² {model['Tau²']!r} ({model['Tau² status']}), residual SS at REML weights "
                      f"{model['Weighted residual SS (REML weights)']!r}, at tau² = 0 "
                      f"{model['Weighted residual SS (tau² = 0)']!r}")
            self.expect(tables[mr.OMITTED_SHEET]["Source row"].tolist() == [3, 19], "omitted rows are not 3 and 19")
            window.open_sheet(("result", index))
            for position, name in enumerate(tables):
                window.result_tabs.setCurrentIndex(position)
                self.shot(window, f"page-{position + 1}")
                if first and name == mr.COEFFICIENT_SHEET:
                    self.save_as(window.export, self.folder / "coefficienti.csv")
            window.open_sheet(("graph", index))
            self.expect(window.project.runs[index].result.figure is not None, "no graph")
            self.shot(window, "graph")
            if first:
                for suffix in ("png", "svg", "pdf"):
                    self.save_as(window.export, self.folder / f"profilo.{suffix}")
                svg = (self.folder / "profilo.svg").read_text(encoding="utf-8")
                self.expect("<path" in svg and "<image" not in svg, "the SVG is not fully vector")
                self.saved = self.folder / "meta-regressione.alab"
                window.project.save(self.saved)
                self.reference = {name: frame.copy() for name, frame in tables.items()}

            self.dismiss(index)
            run = self.change(index, {"Estimate": "Rapporto", "Measure": "Ratio", "Inference": "Wald"})
            self.expect(run.calculation_error is None and set(run.result.tables[mr.COEFFICIENT_SHEET]["Scale"])
                        == {mr.LOG_SCALE}, f"ratio run failed: {run.calculation_error}")
            self.shot(window, "ratio-graph")
            run = self.change(index, {"Estimate": "Effetto_quasi_lineare", "Measure": "Difference"})
            self.expect(run.calculation_error is None
                        and run.result.tables[mr.MODEL_SHEET]["Tau²"].tolist() == [0.0],
                        f"boundary run failed: {run.calculation_error}")
            self.note(f"boundary case: {run.result.tables[mr.MODEL_SHEET]['Tau² status'][0]}")
            run = self.change(index, COLUMNS)
            self.recalculate(title, index)
            self.reopen()
        except Exception:  # noqa: BLE001 - the report must say what broke, then the next language runs.
            self.problem("stopped:\n" + traceback.format_exc())
        finally:
            window.project.dirty = False
            window.close()
            window.deleteLater()
            self.app.processEvents()

    def dismiss(self, index):
        """Change parameters, edit the fields, then Cancel: the confirmed recipe and result stay as they were."""
        window = self.window
        run = window.project.runs[index]
        options, result = dict(run.options), run.result

        def script(dialog):
            fill(dialog, {"Inference": "Wald", "Profile values": "1; 2"})
            dialog.reject()
            return False

        window.open_sheet(("result", index))
        self.ask(window.change_parameters, script)
        self.wait()
        run = window.project.runs[index]
        self.expect(window.job is None and run.options == options and run.result is result,
                    "Cancel in the dialog changed the recipe")
        self.note("Change parameters → Cancel kept the confirmed recipe")

    def recalculate(self, title, index):
        window = self.window
        window.open_sheet(("data", title))
        window.edit_cell(title, 2, 3, "0.5")
        self.wait()
        window.edit_cell(title, 18, 1, "30")
        self.wait()
        tables = window.project.runs[index].result.tables
        self.expect(tables[mr.MODEL_SHEET]["N"].tolist() == [24] and mr.OMITTED_SHEET not in tables,
                    "completing rows 3 and 19 did not add the studies")
        window.open_sheet(("data", title))
        window.sheet.setCurrentIndex(window.sheet.model().index(0, 3))
        window.toggle_exclusion()
        self.wait()
        tables = window.project.runs[index].result.tables
        self.expect(tables.get(mr.OMITTED_SHEET) is not None and tables[mr.OMITTED_SHEET]["Source row"].tolist() == [1]
                    and tables[mr.MODEL_SHEET]["N"].tolist() == [23], "an excluded cell was not listed")
        window.undo()
        self.wait()
        self.expect(mr.OMITTED_SHEET not in window.project.runs[index].result.tables, "undo did not restore row 1")
        self.note("edits, exclusion and undo recalculated the analysis")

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
                    pd.testing.assert_frame_equal(reopened.result.tables[name], frame, obj=name, check_exact=False,
                                                  rtol=1e-12)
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
        lines = [f"Trama Qt · Meta-regression (REML) smoke · PySide6 {PYSIDE_VERSION} · platform "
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
    smoke = MetaRegressionSmoke(folder, dark)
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
        print("Usage: python -m trama_qt.meta_regression_smoke FOLDER [--dark]")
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
    print(f"Meta-regression smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
