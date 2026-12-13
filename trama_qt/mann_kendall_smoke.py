"""Mann–Kendall trend on the real Qt window:
``python -m trama_qt.mann_kendall_smoke FOLDER [--dark] [--size 1024x768]``, or from the portable
``Trama.exe --smoke FOLDER --only qt-mann-kendall [--theme dark] [--size 1024x768]``.

Conventions of ``python -m trama_qt --smoke``: the real screen, preferences in a temporary folder, synthetic
package data only, English then Italian. The window opens the command from the Analyze menu, refuses equal times
in the dialog before any worker starts, records both pages, checks Tab, F1 and Enter, then runs the three delivered
series (exact and normal, two-sided, Sen slope) through the dialog. In the first language the sheets are written
as the verifier's JSON and checked with the package verifier. A cell edit, an exclusion, undo and redo recalculate.
The project is saved and reopened with the same sheets.

Writes into FOLDER: ``<lang>-*.png``, and in the first language ``risultato-finestra.json`` and
``tendenza-mann-kendall.alab``; ``report.txt`` and ``status.txt``. Exit code 0 on PASS, 1 on FAIL.
A run under Xvfb is a simulated scale, not a native Windows DPI session.
"""
import importlib.util
import json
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

from analisi import mann_kendall as mk

from .smoke import LANGUAGES, Smoke

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "tests" / "data" / "mann_kendall"
SHEETS = ("serie", "pareggi", "costante", "tempi-duplicati")


def _module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fill(dialog, *, response="Valore", time="Tempo", method=mk.AUTOMATIC, alternative=mk.TWO_SIDED, sen=True):
    editor = dialog.mann_kendall
    editor.response.setCurrentIndex(editor.response.findData(response))
    if time:
        editor.time.setCurrentIndex(editor.time.findData(time))
    else:
        editor.time.setCurrentIndex(0)
    editor.method.setCurrentIndex(editor.method.findData(method))
    editor.alternative.setCurrentIndex(editor.alternative.findData(alternative))
    editor.sen.setChecked(sen)


class MannKendallSmoke(Smoke):
    def __init__(self, folder, dark=False, size=None):
        super().__init__(folder)
        self.dark = dark
        self.size = size
        self.saved = None
        self.reference = None
        self.adapter = _module("mann_kendall_adapter_smoke", ROOT / "tests" / "mann_kendall_adapter.py")

    def note(self, text):
        self.notes.append(f"[{self.language}] {text}")

    def expect(self, condition, text):
        if not condition:
            self.problem(text)
        return bool(condition)

    def wait(self, window=None, timeout=120):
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
        editor = dialog.mann_kendall
        proposal = dialog.options()
        self.expect(proposal.get(mk.RESPONSE) == "Tempo" and proposal.get(mk.TIME) == "Valore"
                    and proposal.get(mk.P_METHOD) == mk.AUTOMATIC and proposal.get(mk.ALTERNATIVE) == mk.TWO_SIDED
                    and proposal.get(mk.SEN) is True, f"the dialog proposed {proposal}")
        self.shot(dialog, "dialog-data")
        dialog.tabs.setCurrentIndex(1)
        self.shot(dialog, "dialog-trend")
        from PySide6.QtWidgets import QLabel
        page = dialog.tabs.widget(1)
        notes = " ".join(label.text().lower() for label in page.findChildren(QLabel))
        self.expect("serial" in notes or "autocorrel" in notes or "stagional" in notes,
                    "the dependence note is not on the trend page")
        dialog.tabs.setCurrentIndex(0)
        editor.response.setFocus()
        self.app.processEvents()
        self.expect(dialog.focusWidget() is editor.response, "the response combo did not take focus")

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
        fill(dialog, method=mk.EXACT)
        editor.alternative.setFocus()
        QTest.keyClick(editor.alternative, Qt.Key.Key_Return)
        self.expect(dialog.result is not None, f"Enter did not confirm: {dialog.banner.text()!r}")
        return dialog.result is not None

    def refuse_duplicate_times(self, dialog):
        fill(dialog)
        with mock.patch.object(mk, "calculate", side_effect=AssertionError("a calculation in the dialog")):
            dialog.accept()
        self.expect(dialog.result is None and self.window.job is None and dialog.error_field == mk.TIME,
                    "equal times reached the worker")
        banner = dialog.banner.text()
        self.expect("2" in banner and "3" in banner, f"the refusal does not name rows 2 and 3: {banner!r}")
        self.shot(dialog, "dialog-duplicate-time")
        self.note(f"equal times refused in the dialog: {banner}")
        return False

    def analyse(self, sheet, method):
        window = self.window
        window.open_sheet(("data", sheet))

        def script(dialog):
            fill(dialog, method=method)
            dialog.accept()
            return True

        self.ask(window.actions["mann_kendall"].trigger, script)
        self.wait()
        run = window.project.runs[-1]
        self.expect(run.calculation_error is None and run.result is not None,
                    f"{sheet} {method} not calculated: {run.calculation_error}")
        return next(position for position, item in enumerate(window.project.runs) if item is run)

    def exclude_serie_row(self):
        window = self.window
        window.open_sheet(("data", "serie"))
        window.sheet.setCurrentIndex(window.sheet.model().index(5, 1))
        window.toggle_exclusion()
        self.wait()

    def cases(self, first):
        found = {}
        indices = {}
        for name in ("serie", "pareggi", "costante"):
            exact = self.analyse(name, mk.EXACT)
            normal = self.analyse(name, mk.NORMAL)
            indices[name] = exact
            if first:
                tables = self.window.project.runs
                found[name] = self.adapter.case_json(
                    tables[exact].result.tables[mk.SUMMARY], tables[exact].result.tables[mk.OMITTED_SHEET],
                    tables[normal].result.tables[mk.SUMMARY], tables[normal].result.tables[mk.OMITTED_SHEET])
        if first:
            path = self.folder / "risultato-finestra.json"
            path.write_text(json.dumps(found, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            verifier = _module("mann_kendall_verifier_smoke", PACKAGE / "verifica.py")
            expected = json.loads((PACKAGE / "atteso.json").read_text(encoding="utf-8"))
            try:
                verifier.compare(expected, verifier.reference())
                verifier.compare(expected, found)
            except ValueError as error:
                self.problem(f"verifier: {error}")
            else:
                self.note(f"PASS {path.name}")
        return indices

    def show_result(self, index, stem):
        window = self.window
        window.open_sheet(("result", index))
        tables = window.project.runs[index].result.tables
        for position, _name in enumerate(tables):
            window.result_tabs.setCurrentIndex(position)
            self.app.processEvents()
            self.shot(window, f"{stem}-{position + 1}")

    def recalculate(self, index):
        window = self.window
        summary = lambda: window.project.runs[index].result.tables[mk.SUMMARY].iloc[0]  # noqa: E731
        before = int(summary()["S"])
        window.open_sheet(("data", "serie"))
        self.expect(window.edit_cell("serie", 0, 1, "100"), "the cell edit did not apply")
        self.wait()
        self.expect(int(summary()["S"]) != before, "editing the first response did not change S")
        window.undo()
        self.wait()
        self.expect(int(summary()["S"]) == before, "undo did not restore S")
        window.undo(redo=True)
        self.wait()
        self.expect(int(summary()["S"]) != before, "redo did not edit the cell again")
        window.undo()
        self.wait()
        self.expect(int(summary()["S"]) == before, "the second undo did not restore S")
        self.note("edit, undo and redo recalculated S")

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
            frames = self.adapter.package_frames()
            for frame in frames.values():
                frame.attrs.pop("excluded_cells", None)
            window.project.add_tables({name: frames[name] for name in SHEETS})
            window.project.dirty = False
            window.open_sheet(("data", "serie"))
            self.ask(window.actions["mann_kendall"].trigger, self.first_dialog)
            self.wait()
            self.exclude_serie_row()
            indices = self.cases(first)
            self.show_result(indices["serie"], "serie")
            self.show_result(indices["pareggi"], "pareggi")
            self.show_result(indices["costante"], "costante")
            window.open_sheet(("data", "tempi-duplicati"))
            self.ask(window.actions["mann_kendall"].trigger, self.refuse_duplicate_times)
            self.recalculate(indices["serie"])
            if first:
                self.reference = {position: {name: frame.copy() for name, frame in run.result.tables.items()}
                                  for position, run in enumerate(window.project.runs) if run.result is not None}
                self.saved = self.folder / "tendenza-mann-kendall.alab"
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
            started = time.perf_counter()
            other.open_path(self.saved)
            self.wait(other)
            found = 0
            for position, frame in self.reference.items():
                other.open_sheet(("result", position))
                self.wait(other)
                reopened = other.project.runs[position]
                if reopened.result is None:
                    self.problem(f"reopened run {position + 1} has no result")
                    continue
                found += 1
                for name, expected in frame.items():
                    try:
                        pd.testing.assert_frame_equal(reopened.result.tables[name], expected, obj=name,
                                                      check_exact=True)
                    except AssertionError as error:
                        self.problem(f"reopened run {position + 1} {name} differs: {error}")
            self.expect(found == len(self.reference), f"{found} analyses reopened")
            self.note(f"reopened and recalculated in {time.perf_counter() - started:.2f} s, identical sheets "
                      f"({found} analyses)")
        finally:
            other.project.dirty = False
            other.close()
            other.deleteLater()
            self.app.processEvents()

    def report(self):
        screen = self.app.primaryScreen()
        geometry = screen.availableGeometry() if screen else QRect()
        lines = [f"Trama Qt · Mann–Kendall trend smoke · PySide6 {PYSIDE_VERSION} · platform "
                 f"{self.app.platformName()} · theme {'dark' if self.dark else 'light'} · window "
                 f"{self.size or (1600, 1000)}",
                 f"Screen {screen.name() if screen else '?'}: available {geometry.width()}×{geometry.height()}, "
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
    smoke = MannKendallSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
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
        print("Usage: python -m trama_qt.mann_kendall_smoke FOLDER [--dark] [--size 1024x768]")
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
    print(f"Mann–Kendall trend smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
