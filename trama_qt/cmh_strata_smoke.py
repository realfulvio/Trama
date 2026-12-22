"""Stratified 2×2 tables on the Qt window:
``python -m trama_qt.cmh_strata_smoke FOLDER [--dark] [--size 1024x768]``, or
``python -m trama_qt --smoke FOLDER --only qt-stratified-tables [--theme dark] [--size 1024x768]``.

English then Italian, light or dark. The dialog shows the mini-table, refuses an empty count before any worker,
and answers F1, Tab and Enter. One exact two-sided run is shown, edited, undone, saved and reopened.
A run under Xvfb is a simulated scale, not a native Windows DPI session.
"""
from math import isclose
import os
from pathlib import Path
import sys
import tempfile
import time
import traceback
from unittest import mock

import pandas as pd
from PySide6 import __version__ as PYSIDE_VERSION
from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtWidgets import QDialog

from analisi import cmh_strata as cmh

from .smoke import LANGUAGES, Smoke

DATA = Path(__file__).resolve().parent.parent / "tests" / "data" / "cmh_strata"


def load(name):
    return pd.read_csv(DATA / f"{name}.csv", dtype={"strato": str})


def fill(dialog):
    editor = dialog.cmh_strata
    editor.method.setCurrentIndex(editor.method.findData(cmh.EXACT))
    editor.alternative.setCurrentIndex(editor.alternative.findData(cmh.TWO_SIDED))
    editor.swap.setChecked(False)


class StratifiedSmoke(Smoke):
    def __init__(self, folder, dark=False, size=None):
        super().__init__(folder)
        self.dark = dark
        self.size = size
        self.saved = None
        self.reference = None

    def note(self, text):
        self.notes.append(f"[{self.language}] {text}")

    def expect(self, condition, text):
        if not condition:
            self.problem(text)
        return bool(condition)

    def wait(self, window=None, timeout=60):
        window = window or self.window
        end = time.monotonic() + timeout
        while window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(.01)
        self.app.processEvents()
        self.expect(window.job is None, "a calculation is still running")

    def ask(self, command, script):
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
                except Exception as error:  # noqa: BLE001 - reported after the modal loop ends
                    errors.append(error)
                    dialog.reject()

            QTimer.singleShot(0, drive)
            outcome = execute(dialog)
            if errors:
                raise errors[0]
            return outcome

        with mock.patch.object(AnalysisDialog, "exec", exec_):
            command()
        self.expect(seen, "the analysis dialog did not open")

    def first_dialog(self, dialog):
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication
        from .shortcuts_dialog import ShortcutsDialog
        editor = dialog.cmh_strata
        self.shot(dialog, "dialog-data")
        self.expect(editor.preview.item(0, 0).text() == "a", "the mini-table does not show the exposed event")
        dialog.tabs.setCurrentIndex(1)
        self.app.processEvents()
        self.shot(dialog, "dialog-options")
        self.expect("OR > 1" in editor.direction_options.text(), "the options page does not say what OR > 1 means")
        self.expect(not editor.homogeneity.isChecked(), "the homogeneity box is not off by default")
        self.expect(editor.homogeneity.text() != "", "the homogeneity box has no caption")
        editor.homogeneity.setFocus()
        QTest.keyClick(editor.homogeneity, Qt.Key.Key_Space)
        self.expect(editor.homogeneity.isChecked(), "Space did not activate the homogeneity tests")
        self.shot(dialog, "dialog-homogeneity")
        dialog.tabs.setCurrentIndex(0)
        editor.method.setFocus()
        self.app.processEvents()
        self.expect(dialog.focusWidget() is editor.method, "the method combo did not take focus")

        def close_shortcuts():
            shown = QApplication.activeModalWidget()
            seen.append(isinstance(shown, ShortcutsDialog))
            if isinstance(shown, QDialog) and shown is not dialog:
                shown.reject()

        seen = []
        QTimer.singleShot(150, close_shortcuts)
        QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_F1)
        QTest.qWait(300)
        self.expect(seen == [True], "F1 did not open the keyboard shortcuts")
        self.expect(dialog.isVisible(), "F1 closed the analysis dialog")
        focus = dialog.focusWidget()
        QTest.keyClick(focus, Qt.Key.Key_Tab)
        self.expect(dialog.focusWidget() is not focus, "Tab did not move the focus")
        self.expect(dialog.run_button.isDefault(), "Run is not the default button")
        fill(dialog)
        editor.alternative.setFocus()
        QTest.keyClick(editor.alternative, Qt.Key.Key_Return)
        self.expect(dialog.result is not None, f"Enter did not confirm: {dialog.banner.text()!r}")
        return dialog.result is not None

    def check_homogeneity(self, result, expected):
        summary = result.tables[cmh.HOMOGENEITY_SHEET]
        details = result.tables[cmh.HOMOGENEITY_STRATA]
        self.expect(list(summary["Test"]) == [cmh.breslow_day.BRESLOW, cmh.breslow_day.TARONE],
                    "missing or reordered homogeneity tests")
        self.expect(len(details) == 4 and list(summary["Included strata"]) == [3, 3],
                    "the stratum with a deterministic margin must be reported but excluded")
        for actual, reference in zip(summary["Q"], expected, strict=True):
            self.expect(isclose(actual, reference, rel_tol=1e-12), f"expected Q={reference}, found {actual}")
        self.note(f"Breslow-Day and Tarone Q {summary['Q'].tolist()}")

    def refuse_empty(self, dialog):
        fill(dialog)
        with mock.patch.object(cmh, "calculate", side_effect=AssertionError("a calculation in the dialog")):
            dialog.accept()
        banner = dialog.banner.text()
        self.expect(dialog.result is None and dialog.error_field == cmh.B, f"the empty cell was not refused: {banner!r}")
        self.expect("2" in banner, f"the refusal does not name row 2: {banner!r}")
        self.shot(dialog, "dialog-empty-cell")
        self.note(f"empty count refused in the dialog: {banner}")
        return False

    def run_language(self, language):
        from analisi.i18n import set_language
        from . import theme
        from .window import MainWindow
        self.language = language
        set_language(language)
        theme.install_qt_translations(self.app, language)
        theme.apply(self.app, dark=self.dark)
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
            blank = load("strati").astype({"b": object})
            blank.loc[1, "b"] = None
            window.project.add_tables({"strati": load("strati"), "vuoto": blank})
            window.project.dirty = False
            window.open_sheet(("data", "strati"))
            self.ask(window.actions["stratified_tables"].trigger, self.first_dialog)
            self.wait()
            run = window.project.runs[-1]
            self.expect(run.calculation_error is None and run.result is not None,
                        f"the entered analysis did not finish: {run.calculation_error}")
            if run.result is not None:
                # Reference values from independent bisection on the three informative strata.
                original = (5.671575086062527, 5.6522488584553505)
                self.check_homogeneity(run.result, original)
                summary = run.result.tables[cmh.SUMMARY].iloc[0]
                self.note(f"observed {summary['Observed']}, MH odds ratio {summary['MH odds ratio']}, "
                          f"exact two-sided p {summary['Exact p two-sided']}")
                window.open_sheet(("result", len(window.project.runs) - 1))
                for position, _name in enumerate(run.result.tables):
                    window.result_tabs.setCurrentIndex(position)
                    self.app.processEvents()
                    self.shot(window, f"result-{position + 1}")
            window.open_sheet(("data", "vuoto"))
            self.ask(window.actions["stratified_tables"].trigger, self.refuse_empty)
            index = len(window.project.runs) - 1
            observed = lambda: int(window.project.runs[index].result.tables[cmh.SUMMARY]["Observed"].iloc[0])  # noqa: E731
            before = observed()
            window.open_sheet(("data", "strati"))
            self.expect(window.edit_cell("strati", 0, 1, "6"), "the cell edit did not apply")
            self.wait()
            self.expect(observed() == before - 1, "editing the first exposed-event count did not change T")
            self.check_homogeneity(window.project.runs[index].result, (5.363154015012597, 5.347933515167404))
            window.undo()
            self.wait()
            self.expect(observed() == before, "undo did not restore T")
            self.check_homogeneity(window.project.runs[index].result, original)
            self.note("edit and undo recalculated T and the homogeneity tests")
            if first:
                self.reference = {position: {name: frame.copy() for name, frame in item.result.tables.items()}
                                  for position, item in enumerate(window.project.runs) if item.result is not None}
                self.saved = self.folder / "Tabelle-stratificate.alab"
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
        from . import theme
        from .window import MainWindow
        other = MainWindow()
        other.error = lambda error: self.problem(f"error shown on reopen: {error}")
        width, height = self.size or (1600, 1000)
        available = self.screen_rect(other)
        other.resize(min(width, available.width()), min(height, available.height()))
        other.show()
        theme.keep_on_screen(other)
        try:
            other.open_path(self.saved)
            self.wait(other)
            found = 0
            for position, frames in self.reference.items():
                other.open_sheet(("result", position))
                self.wait(other)
                reopened = other.project.runs[position]
                if reopened.result is None:
                    self.problem(f"reopened run {position + 1} has no result")
                    continue
                found += 1
                for name, expected in frames.items():
                    try:
                        pd.testing.assert_frame_equal(reopened.result.tables[name], expected, obj=name)
                    except AssertionError as error:
                        self.problem(f"reopened run {position + 1} {name} differs: {error}")
            self.expect(found == len(self.reference), f"{found} analyses reopened")
            self.note(f"reopened {found} analyses")
        finally:
            other.project.dirty = False
            other.close()
            other.deleteLater()
            self.app.processEvents()

    def report(self):
        screen = self.app.primaryScreen()
        geometry = screen.availableGeometry() if screen else QRect()
        platform = self.app.platformName()
        simulated = platform in {"offscreen", "xcb"}
        lines = [f"Trama Qt · Stratified 2×2 tables smoke · PySide6 {PYSIDE_VERSION} · platform {platform} · "
                 f"theme {'dark' if self.dark else 'light'} · window {self.size or (1600, 1000)}",
                 f"Screen {screen.name() if screen else '?'}: available {geometry.width()}×{geometry.height()}, "
                 f"device pixel ratio {screen.devicePixelRatio() if screen else '?'}, "
                 f"logical DPI {screen.logicalDotsPerInch() if screen else '?'}",
                 "Scale: simulated (Xvfb or offscreen)." if simulated else "Scale: native.",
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
    smoke = StratifiedSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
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
        print("Usage: python -m trama_qt.cmh_strata_smoke FOLDER [--dark] [--size 1024x768]")
        return 2
    dark = "--dark" in argv
    with tempfile.TemporaryDirectory() as config, \
            mock.patch.dict(os.environ, {"APPDATA": config, "XDG_CONFIG_HOME": config}):
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtWidgets import QApplication
        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
        app = QApplication.instance() or QApplication([sys.argv[0]])
        app.setApplicationName("Trama")
        from . import theme
        theme.load_fonts()
        theme.apply(app, dark=dark)
        status = run(folders[0], dark=dark, size=size)
    print(f"Stratified 2×2 tables smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
