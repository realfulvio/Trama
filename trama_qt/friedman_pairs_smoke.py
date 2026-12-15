"""Paired rank permutations on the Friedman dialog:
``python -m trama_qt.friedman_pairs_smoke FOLDER [--dark] [--size 1024x768]``, or
``python -m trama_qt --smoke FOLDER --only qt-friedman-pairs``.

English then Italian, synthetic rows only. The dialog shows the method with a family, Tab, F1 and Enter run
an exact all-pairs analysis, and an explicit exact request past 18 informative subjects names the field.
A run under Xvfb is a simulated scale, not a native Windows DPI session.
"""
import os
from pathlib import Path
import sys
import tempfile
import traceback
from unittest import mock

import pandas as pd
from PySide6 import __version__ as PYSIDE_VERSION
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QDialog

from .smoke import LANGUAGES, Smoke

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tests" / "data" / "friedman_pairs"


def _nineteen():
    rows = []
    for subject in range(19):
        values = (1, 1, 2) if subject == 0 else (1, 2, 3)
        for group, value in zip("ABC", values):
            rows.append({"Response": value, "Group": group, "Subject": f"S{subject:02d}"})
    return pd.DataFrame(rows)


def choose(dialog, name, value):
    widget = dialog.controls[name][1]
    widget.setCurrentIndex(widget.findData(value))


def fill(dialog, *, family="All pairs", calculation="Exact", control=None):
    choose(dialog, "Response", "Response")
    choose(dialog, "Group", "Group")
    choose(dialog, "Subject", "Subject")
    choose(dialog, "Dunn comparisons", family)
    if control:
        choose(dialog, "Control group", control)
    choose(dialog, "Comparison method", "Paired rank permutation")
    choose(dialog, "P-value calculation", calculation)


class FriedmanPairsSmoke(Smoke):
    def __init__(self, folder, dark=False, size=None):
        super().__init__(folder)
        self.dark = dark
        self.size = size

    def note(self, text):
        self.notes.append(f"[{self.language}] {text}")

    def expect(self, condition, text):
        if not condition:
            self.problem(text)
        return bool(condition)

    def wait(self, window=None, timeout=120):
        import time
        window = window or self.window
        end = time.monotonic() + timeout
        while window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(.01)
        self.app.processEvents()
        self.expect(window.job is None, "a calculation is still running")

    def keyboard(self, dialog):
        from PySide6.QtTest import QTest
        from .shortcuts_dialog import ShortcutsDialog
        fill(dialog)
        combo = dialog.controls["Comparison method"][1]
        combo.setFocus()
        self.app.processEvents()
        seen = []

        def close_shortcuts():
            shown = QApplication.activeModalWidget()
            seen.append(isinstance(shown, ShortcutsDialog))
            if isinstance(shown, QDialog) and shown is not dialog:
                shown.reject()

        QTimer.singleShot(150, close_shortcuts)
        QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_F1)
        QTest.qWait(300)
        self.expect(seen == [True] and dialog.isVisible(), "F1 did not open shortcuts")
        focus = dialog.focusWidget()
        QTest.keyClick(focus, Qt.Key.Key_Tab)
        self.expect(dialog.focusWidget() is not focus, "Tab did not move focus")
        self.expect(dialog.run_button.isDefault(), "Run is not the default button")
        dialog.tabs.setCurrentIndex(1)
        self.app.processEvents()
        self.shot(dialog, "dialog")
        dialog.controls["P-value calculation"][1].setFocus()
        QTest.keyClick(dialog.controls["P-value calculation"][1], Qt.Key.Key_Return)
        return dialog.result is not None

    def run_language(self, language):
        from analisi.i18n import set_language
        from . import theme
        from .analysis_dialog import AnalysisDialog
        from .window import MainWindow
        self.language = language
        set_language(language)
        theme.install_qt_translations(self.app, language)
        theme.apply(self.app, dark=self.dark)
        self.window = window = MainWindow()
        window.error = lambda error: self.problem(f"error shown: {error}")
        available = self.screen_rect(window)
        width, height = self.size or (1600, 1000)
        window.resize(min(width, available.width()), min(height, available.height()))
        window.show()
        theme.keep_on_screen(window)
        self.app.processEvents()
        try:
            window.project.add_tables({"pareggi": pd.read_csv(DATA / "pareggi.csv"), "diciannove": _nineteen()})
            window.project.dirty = False
            window.open_sheet(("data", "pareggi"))
            execute = AnalysisDialog.exec

            def exec_(dialog):
                def drive():
                    try:
                        if self.keyboard(dialog) and dialog.result:
                            dialog.done(QDialog.DialogCode.Accepted)
                        else:
                            self.problem(dialog.banner.text() or "the dialog did not run")
                            dialog.reject()
                    except Exception:  # noqa: BLE001
                        self.problem(traceback.format_exc())
                        dialog.reject()
                QTimer.singleShot(0, drive)
                return execute(dialog)

            with mock.patch.object(AnalysisDialog, "exec", exec_):
                window.analyze(method="Friedman")
            self.wait()
            run = window.project.runs[-1]
            self.expect(run.calculation_error is None and "Paired rank permutation" in run.result.tables,
                        f"not calculated: {run.calculation_error}")
            self.expect(run.options.get("P value") == "Automatic", "the global p method changed")
            window.show_sheet("result", len(window.project.runs) - 1)
            window.result_tabs.setCurrentIndex(list(run.result.tables).index("Paired rank permutation"))
            self.shot(window, "comparisons")
            self.limit(window)
            if language == LANGUAGES[0]:
                window.project.save(self.folder / "Friedman-permutazioni-appaiate.alab")
        except Exception:  # noqa: BLE001
            self.problem("stopped:\n" + traceback.format_exc())
        finally:
            window.project.dirty = False
            window.close()
            window.deleteLater()
            self.app.processEvents()

    def limit(self, window):
        from .analysis_dialog import AnalysisDialog
        execute = AnalysisDialog.exec
        seen = []

        def exec_(dialog):
            def drive():
                try:
                    if dialog.error_field:
                        self.shot(dialog, "exact-limit")
                        text = dialog.banner.text()
                        self.expect(dialog.error_field == "P-value calculation" and ("19" in text), text)
                        seen.append(text)
                        dialog.reject()
                    else:
                        window.open_sheet(("data", "diciannove"))
                        fill(dialog, calculation="Exact")
                        dialog.accept()
                        if dialog.result:
                            dialog.done(QDialog.DialogCode.Accepted)
                        else:
                            dialog.reject()
                except Exception:  # noqa: BLE001
                    self.problem(traceback.format_exc())
                    dialog.reject()
            QTimer.singleShot(0, drive)
            return execute(dialog)

        before = len(window.project.runs)
        window.open_sheet(("data", "diciannove"))
        with mock.patch.object(AnalysisDialog, "exec", exec_):
            window.analyze(method="Friedman")
            self.wait()
        self.expect(seen, "the exact-limit dialog did not open")
        self.expect(len(window.project.runs) == before, "an over-budget exact run was published")

    def report(self):
        screen = self.app.primaryScreen()
        geometry = screen.availableGeometry() if screen else None
        lines = [f"Trama Qt · Paired rank permutation smoke · PySide6 {PYSIDE_VERSION} · platform "
                 f"{self.app.platformName()} · theme {'dark' if self.dark else 'light'} · window "
                 f"{self.size or (1600, 1000)}",
                 f"Screen {screen.name() if screen else '?'}: available "
                 f"{geometry.width() if geometry else '?'}×{geometry.height() if geometry else '?'}, "
                 f"device pixel ratio {screen.devicePixelRatio() if screen else '?'}, "
                 f"logical DPI {screen.logicalDotsPerInch() if screen else '?'}",
                 "Scale: simulated when the platform is Xvfb or offscreen. Native 96 and 144 DPI are a separate check.",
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
    smoke = FriedmanPairsSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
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
        print("Usage: python -m trama_qt.friedman_pairs_smoke FOLDER [--dark] [--size 1024x768]")
        return 2
    dark = "--dark" in argv
    with tempfile.TemporaryDirectory() as config, \
            mock.patch.dict(os.environ, {"APPDATA": config, "XDG_CONFIG_HOME": config}):
        from PySide6.QtGui import QGuiApplication
        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
        app = QApplication.instance() or QApplication([sys.argv[0]])
        app.setApplicationName("Trama")
        from . import theme
        theme.load_fonts()
        theme.apply(app, dark=dark)
        status = run(folders[0], dark=dark, size=size)
    print(f"Paired rank permutation smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
