"""Brant test of Ordinal logistic regression on the real Qt window:
``python -m trama_qt.ordinal_brant_smoke FOLDER [--dark] [--size 1024x768]``, or from the portable
``Trama.exe --smoke FOLDER --only qt-ordinal-brant [--theme dark] [--size 1024x768]``.

Conventions of ``python -m trama_qt --smoke`` (``trama_qt/smoke.py``): the real screen, preferences in a temporary
folder, synthetic data only (``tests/data/ordinal_brant/dati``), English then Italian. In each language it opens
``misto.csv``, picks the analysis in the catalog of Analyze, runs it with Brant test off, saves the project, reopens it
in a new window, turns Brant test on through Change parameters and checks that the ordinal sheets stay identical, records
the dialog and every page, then reverses Category order, drops a predictor and opens the worksheet with another
reference level. A change of the profiles and of Show graph alone must call neither the ordinal fit nor the test.
In the first language it also runs the five oracle cases through the dialog and exports the three Brant sheets of each
to ``FOLDER/casi/<case>/<sheet>.csv`` for ``tests/data/ordinal_brant/adattatore.py finestra``.

Writes into FOLDER: ``<lang>-*.png``, ``casi/``, ``brant.alab``, ``report.txt`` and ``status.txt``. Exit code 0 on
PASS, 1 on FAIL.
"""
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time
import traceback
from unittest import mock

os.environ.setdefault("MPLBACKEND", "QtAgg")  # before pyplot can be imported anywhere

import pandas as pd  # noqa: E402
from PySide6 import __version__ as PYSIDE_VERSION  # noqa: E402
from PySide6.QtCore import QRect, Qt  # noqa: E402
from PySide6.QtWidgets import QCheckBox, QDialog, QFileDialog  # noqa: E402

from analisi import ordinal_brant as brant, ordinal_logit as ol  # noqa: E402

from .smoke import LANGUAGES, Smoke  # noqa: E402

DATA = Path(__file__).resolve().parent.parent / "tests" / "data" / "ordinal_brant" / "dati"
STAGES = ["Low", "Medium", "High"]
MIXED = [*STAGES, "Very high"]
ORDINAL_SHEETS = [ol.COEFFICIENTS, ol.THRESHOLDS, ol.MODEL_FIT, ol.FITTED, ol.REFERENCES]
# Case -> (data file, predictors, categorical, order), as in tests/data/ordinal_brant/adattatore.py.
CASES = {
    "proporzionale": ("proporzionale", ["Treatment"], [], STAGES),
    "non-proporzionale": ("non-proporzionale", ["Treatment"], [], STAGES),
    "ordine-invertito": ("non-proporzionale", ["Treatment"], [], STAGES[::-1]),
    "misto": ("misto", ["X", "Group"], ["Group"], MIXED),
    "separazione": ("separazione", ["Treatment"], [], STAGES),
}


def check_items(box, names):
    for row in range(box.count()):
        item = box.item(row)
        item.setCheckState(Qt.CheckState.Checked if item.text() in names else Qt.CheckState.Unchecked)


def fill(dialog, predictors=None, categorical=None, order=None, brant_on=None, graph=None, clear_profiles=False):
    controls = {name: widget for name, (_, widget) in dialog.controls.items()}
    if clear_profiles:
        profiles = controls[ol.PROFILES]
        profiles.table.selectAll()
        profiles.remove_profiles()
    response = controls[ol.RESPONSE]
    if response.currentData() != "Stage":
        response.setCurrentIndex(response.findData("Stage"))
    if predictors is not None:
        check_items(controls[ol.PREDICTORS], predictors)
    if categorical is not None:
        check_items(controls[ol.CATEGORICAL], categorical)
    if order is not None:
        editor = controls[ol.ORDER]
        editor.state.order = list(order)
        editor._render()
    if brant_on is not None:
        controls[ol.BRANT].setChecked(brant_on)
    if graph is not None:
        controls[ol.GRAPH].setChecked(graph)


class BrantSmoke(Smoke):
    def __init__(self, folder, dark=False, size=None):
        super().__init__(folder)
        self.dark = dark
        self.size = size
        self.data = self.folder / "dati"
        self.data.mkdir(exist_ok=True)
        for path in DATA.glob("*.csv"):
            shutil.copyfile(path, self.data / path.name)
        frame = pd.read_csv(self.data / "misto.csv")
        # The same worksheet with B as the first level in text order, so B becomes the reference.
        frame.assign(Group=frame["Group"].map({"A": "Z", "B": "B", "C": "C"})).to_csv(
            self.data / "misto-riferimento.csv", index=False)

    def note(self, text):
        self.notes.append(f"[{self.language}] {text}")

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

    def expect(self, condition, text):
        if not condition:
            self.problem(text)
        return bool(condition)

    def wait(self, window=None, timeout=120):
        """Until the calculation ends; a dialog reopened by a failed calculation is recorded and closed."""
        from .analysis_dialog import AnalysisDialog
        window = window or self.window

        def reopened(dialog):
            self.problem(f"the calculation failed and reopened the dialog: {dialog.banner.text()!r}")
            return QDialog.DialogCode.Rejected

        end = time.monotonic() + timeout
        with mock.patch.object(AnalysisDialog, "exec", reopened):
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

    def pick(self, dialog):
        from .labels import method_label
        dialog.query.setText(method_label(ol.ORDINAL_LOGIT))
        items = [dialog.methods.topLevelItem(group).child(row)
                 for group in range(dialog.methods.topLevelItemCount())
                 for row in range(dialog.methods.topLevelItem(group).childCount())]
        dialog._picked(next(item for item in items if item.data(0, Qt.ItemDataRole.UserRole) == ol.ORDINAL_LOGIT))

    def analyze(self, window, path, predictors, categorical, order, brant_on, shots=False):
        """Open ``path`` and run the analysis from the catalog of Analyze; returns the index of the run."""
        window.open_path(path)
        self.wait(window)

        def script(dialog):
            self.pick(dialog)
            box = dialog.controls[ol.BRANT][1]
            self.expect(isinstance(box, QCheckBox) and not box.isChecked(), "Brant test is not an unchecked box")
            fill(dialog, predictors, categorical, order, brant_on)
            if shots:
                dialog.tabs.setCurrentIndex(0)
                self.shot(dialog, "dialog-data")
                dialog.tabs.setCurrentIndex(1)
                hint = dialog.findChild(type(dialog.banner), "brantHint")
                self.expect(hint is not None and hint.isVisible(), "the Brant note is not shown under the box")
                self.shot(dialog, "dialog-options")
                dialog.tabs.setCurrentIndex(0)
            dialog.accept()
            self.expect(dialog.result is not None, f"the dialog was refused: {dialog.banner.text()!r}")
            return True

        self.ask(window.actions["analyze"].trigger, script)
        self.wait(window)
        run = window.project.runs[-1]
        self.expect(run.calculation_error is None and run.result is not None,
                    f"not calculated: {run.calculation_error}")
        return window.project.runs.index(run)

    def change(self, window, index, **values):
        def script(dialog):
            fill(dialog, **values)
            dialog.accept()
            self.expect(dialog.result is not None, f"the change was refused: {dialog.banner.text()!r}")
            return True

        window.open_sheet(("result", index))
        self.wait(window)  # a reopened project calculates when its result is first shown
        self.ask(window.change_parameters, script)
        self.wait(window)
        return window.project.runs[index]

    def export_sheets(self, window, index, folder):
        folder.mkdir(parents=True, exist_ok=True)
        window.open_sheet(("result", index))
        names = list(window.project.runs[index].result.tables)
        for sheet in brant.SHEETS:
            window.result_tabs.setCurrentIndex(names.index(sheet))
            self.save_as(window.export, folder / f"{sheet}.csv")

    # -- scenario -------------------------------------------------------------------------------------
    def main_flow(self, window, first):
        started = time.perf_counter()
        index = self.analyze(window, self.data / "misto.csv", ["X", "Group"], ["Group"], MIXED, False, shots=True)
        self.note(f"first calculation (Brant off): {time.perf_counter() - started:.2f} s")
        run = window.project.runs[index]
        tables = run.result.tables
        self.expect(not set(brant.SHEETS) & set(tables), f"Brant sheets with the option off: {list(tables)}")
        fit = tables[ol.MODEL_FIT].iloc[0]
        self.expect((int(fit["N"]), int(fit["Incomplete rows"])) == (832, 2), f"model fit {fit.to_dict()}")
        reference = {name: tables[name].copy() for name in ORDINAL_SHEETS}
        saved = self.folder / f"brant-{self.language}.alab"
        window.project.save(saved)

        from .window import MainWindow
        other = MainWindow()
        other.error = lambda error: self.problem(f"error shown on reopen: {error}")
        available = self.screen_rect(other)
        width, height = self.size or (1600, 1000)
        other.resize(min(width, available.width()), min(height, available.height()))
        other.show()
        try:
            other.open_path(saved)
            self.wait(other)
            reopened = other.project.runs[0]
            self.expect(ol.BRANT not in reopened.options or reopened.options[ol.BRANT] is False,
                        "the reopened recipe has Brant on")
            run = self.change(other, 0, brant_on=True)
            tables = run.result.tables
            self.expect(run.options.get(ol.BRANT) is True, "the recipe did not keep Brant on")
            for name in ORDINAL_SHEETS:
                try:
                    pd.testing.assert_frame_equal(tables[name], reference[name], check_exact=True, obj=name)
                except AssertionError as error:
                    self.problem(f"turning Brant on changed {name}: {error}")
            self.expect(all(sheet in tables for sheet in brant.SHEETS), f"sheets {list(tables)}")
            test = tables[brant.TEST_SHEET]
            self.note("Brant on the reopened project: " + ", ".join(
                f"{term} χ² {row['Chi-square']!r} df {int(row['df'])} p {row['p']!r}" for term, row in test.iterrows()))
            other.open_sheet(("result", 0))
            names = list(tables)
            for sheet in brant.SHEETS:
                other.result_tabs.setCurrentIndex(names.index(sheet))
                self.shot(other, f"page-{sheet.lower().replace(' ', '-')}")
            other.result_tabs.setCurrentIndex(0)
            self.shot(other, "page-coefficients")
            if first:
                other.project.save(self.folder / "brant.alab")

            # Profiles and Show graph alone: neither the ordinal fit nor the Brant test runs again.
            calls = []
            with mock.patch.object(ol, "fit_model", side_effect=lambda *a, **k: calls.append("fit")), \
                    mock.patch.object(ol, "brant_test", side_effect=lambda *a, **k: calls.append("brant")):
                def profile(dialog):
                    profiles = dialog.controls[ol.PROFILES][1]
                    dialog.tabs.setCurrentIndex(dialog.tabs.count() - 1)
                    profiles.add.click()
                    profiles.table.item(0, 0).setText("Mid")
                    for col, name in enumerate(profiles.fields, 1):
                        choice = profiles.table.cellWidget(0, col)
                        if choice is not None:
                            choice.setCurrentText("B")
                        else:
                            profiles.table.item(0, col).setText("0")
                    fill(dialog, graph=True)
                    dialog.accept()
                    self.expect(dialog.result is not None, f"the profile was refused: {dialog.banner.text()!r}")
                    return True

                other.open_sheet(("result", 0))
                self.wait(other)
                self.ask(other.change_parameters, profile)
                self.wait(other)
            run = other.project.runs[0]
            self.expect(not calls, f"a graph-only change ran {calls}")
            self.expect(run.result.figure is not None and ol.PROFILE_TABLE in run.result.tables,
                        "the profile and graph were not added")
            for name in brant.SHEETS:
                try:
                    pd.testing.assert_frame_equal(run.result.tables[name], tables[name], check_exact=True, obj=name)
                except AssertionError as error:
                    self.problem(f"the graph-only change altered {name}: {error}")
            self.note("profile + Show graph: no new fit and no new Brant test; Brant sheets identical")

            # Reverse the order: slopes change sign and order, the statistics stay.
            before = run.result.tables[brant.TEST_SHEET]
            run = self.change(other, 0, order=MIXED[::-1], graph=False)
            after = run.result.tables[brant.TEST_SHEET]
            close = (after["Chi-square"] - before["Chi-square"]).abs().max() <= 1e-7 * before["Chi-square"].max()
            self.expect(close and after["df"].tolist() == before["df"].tolist(), "reversing the order changed χ²")
            thresholds = run.result.tables[brant.FITS_SHEET]["Threshold"].unique().tolist()
            self.expect(thresholds == [f"Stage > {label}" for label in MIXED[::-1][:-1]], f"thresholds {thresholds}")
            self.note("reversed Category order: same χ² and df, thresholds of the new order")

            # Drop Group: one predictor, df = (J − 2) × 1.
            run = self.change(other, 0, predictors=["X"], categorical=[], order=MIXED, clear_profiles=True)
            test = run.result.tables[brant.TEST_SHEET]
            self.expect(test.index.tolist() == ["X", brant.GLOBAL] and test["df"].tolist() == [2, 2],
                        f"test after dropping Group {test.to_dict()}")
            self.shot(other, "page-x-only")
            self.note(f"X alone: global χ² {float(test.loc[brant.GLOBAL, 'Chi-square'])!r}, df 2")
        finally:
            other.project.dirty = False
            other.close()
            other.deleteLater()
            self.app.processEvents()

        # Another reference level: the joint tests are the same.
        second = self.analyze(window, self.data / "misto-riferimento.csv", ["X", "Group"], ["Group"], MIXED, True)
        renamed = window.project.runs[second].result.tables
        self.expect(renamed[ol.REFERENCES].loc["Group", "Reference"] == "B", "B is not the reference")
        original = None
        if first:
            from analisi.workbench import analyse
            options = {ol.RESPONSE: "Stage", ol.PREDICTORS: ["X", "Group"], ol.CATEGORICAL: ["Group"],
                       ol.ORDER: MIXED, ol.BRANT: True}
            original = analyse(ol.ORDINAL_LOGIT, pd.read_csv(self.data / "misto.csv"), options).tables
            delta = (renamed[brant.TEST_SHEET]["Chi-square"] - original[brant.TEST_SHEET]["Chi-square"]).abs().max()
            self.expect(delta <= 1e-7, f"another reference changed χ² by {delta}")
            self.note(f"reference B instead of A: largest χ² difference {delta:.3g}")

    def oracle_cases(self, window):
        """The five cases of the package through the dialog; the Brant sheets exported as CSV."""
        for name, (source, predictors, categorical, order) in CASES.items():
            index = self.analyze(window, self.data / f"{source}.csv", predictors, categorical, order, True)
            self.export_sheets(window, index, self.folder / "casi" / name)
            if name == "separazione":
                window.open_sheet(("result", index))
                names = list(window.project.runs[index].result.tables)
                window.result_tabs.setCurrentIndex(names.index(brant.DIAGNOSTICS_SHEET))
                self.shot(window, "page-separation-diagnostics")
        self.note("five oracle cases exported from the window")

    def run_language(self, language):
        from analisi.i18n import set_language
        from . import theme
        from .window import MainWindow
        self.language = language
        set_language(language)
        theme.install_qt_translations(self.app, language)
        first = language == LANGUAGES[0]
        ol.clear_cache()
        self.window = window = MainWindow()
        window.error = lambda error: self.problem(f"error shown: {error}")
        available = self.screen_rect(window)
        width, height = self.size or (1600, 1000)
        window.resize(min(width, available.width()), min(height, available.height()))
        window.show()
        theme.keep_on_screen(window)
        self.app.processEvents()
        try:
            self.main_flow(window, first)
            if first:
                self.oracle_cases(window)
        except Exception:  # noqa: BLE001 - the report must say what broke, then the next language runs.
            self.problem("stopped:\n" + traceback.format_exc())
        finally:
            window.project.dirty = False
            window.close()
            window.deleteLater()
            self.app.processEvents()

    def report(self):
        screen = self.app.primaryScreen()
        geometry = screen.availableGeometry() if screen else QRect()
        lines = [f"Trama Qt · Brant test smoke · PySide6 {PYSIDE_VERSION} · platform {self.app.platformName()} · "
                 f"theme {'dark' if self.dark else 'light'} · window {self.size or (1600, 1000)}",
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
    smoke = BrantSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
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
        print("Usage: python -m trama_qt.ordinal_brant_smoke FOLDER [--dark] [--size 1024x768]")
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
        status = run(folders[0], dark=dark, size=size)
    print(f"Brant test smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
