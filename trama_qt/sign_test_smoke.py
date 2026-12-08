"""Exact sign test on the real Qt window:
``python -m trama_qt.sign_test_smoke FOLDER [--dark] [--size 1024x768]``, or from the portable
``Trama.exe --smoke FOLDER --only qt-sign-test [--theme dark] [--size 1024x768]``.

Conventions of ``python -m trama_qt --smoke``: the real screen, preferences in a temporary folder, synthetic data
only, English then Italian. In each language the window gets the three delivered worksheets (segni, coppie, piccoli),
a sheet of edge cases (bordi) and 50,000 synthetic pairs (grande). It opens the command from the Analyze menu, has the
same column as First and Second refused in the dialog before any worker starts, records both pages, checks Tab, F1
and Enter, then runs the six delivered cases in the three directions through the dialog. In the first language the
summary of every run is exported from the window as CSV and read back into the verifier's JSON
(``risultato-finestra.json``), which the delivered verifier checks. Then: the shown cells keep every stored digit; an
empty column, an infinite value and an excluded member of a pair are left out with their reason; the row detail
table is recorded; a cell is edited, excluded, undone and redone; the 50,000 pairs run with the detail table (time of
the calculation and of the grid, separately); before that, the project is saved and reopened with identical sheets.

Writes into FOLDER: ``<lang>-*.png``; in the first language also the exported CSV files, ``risultato-finestra.json``
and ``test-esatto-segni.alab``; ``report.txt`` and ``status.txt``. Exit code 0 on PASS, 1 on FAIL.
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

import numpy as np
import pandas as pd
from PySide6 import __version__ as PYSIDE_VERSION
from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtWidgets import QDialog, QFileDialog

from analisi import sign_test as st

from .smoke import LANGUAGES, Smoke

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tests" / "data" / "sign_test"
SHEETS = ("segni", "coppie", "piccoli")
BIG_PAIRS = 50_000


def _module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _choose(box, value):
    box.setCurrentIndex(box.findData(value))


def fill(dialog, options):
    """A recipe through the widgets of the editor (design, columns, identifier, typed fields, choices, detail)."""
    editor = dialog.sign_test
    if st.DESIGN in options:
        _choose(editor.design, options[st.DESIGN])
    for name, box in editor.columns.items():
        if name in options:
            _choose(box, options[name])
    if st.ID in options:
        _choose(editor.identifier, options[st.ID] or "")
    for name, edit in editor.typed.items():
        if name in options:
            edit.setText(str(options[name]))
    if st.ALTERNATIVE in options:
        _choose(editor.alternative, options[st.ALTERNATIVE])
    if st.DETAIL in options:
        editor.detail.setChecked(bool(options[st.DETAIL]))


def _identity(run):
    """A saved analysis is found again by its worksheet and its recipe (the order of the runs may change)."""
    return run.title, json.dumps(run.options, sort_keys=True, default=str)


def edge_frame():
    """Edge cases: an empty column, an infinite value, and pairs whose equal values sit on different rows."""
    return pd.DataFrame({"ID": [f"b{row}" for row in range(1, 7)],
                         "Vuota": [np.nan] * 6,
                         "Infinito": [1.0, np.inf, -2.0, 3.0, 4.0, -np.inf],
                         "A": [1.0, 2.0, 3.0, np.nan, 5.0, 6.0],
                         "B": [np.nan, 1.0, 2.0, 3.0, 7.0, 8.0]})


def big_frame():
    rng = np.random.default_rng(20261208)
    first = rng.normal(10, 2, size=BIG_PAIRS).round(3)
    second = (first + rng.normal(.05, 1, size=BIG_PAIRS)).round(3)
    return pd.DataFrame({"ID": [f"g{row:05d}" for row in range(1, BIG_PAIRS + 1)], "Prima": first, "Dopo": second})


class SignTestSmoke(Smoke):
    def __init__(self, folder, dark=False, size=None):
        super().__init__(folder)
        self.dark = dark
        self.size = size
        self.saved = None
        self.reference = None
        self.adapter = _module("sign_test_adapter_smoke", ROOT / "tests" / "sign_test_adapter.py")

    def note(self, text):
        self.notes.append(f"[{self.language}] {text}")

    def expect(self, condition, text):
        if not condition:
            self.problem(text)
        return bool(condition)

    def wait(self, window=None, timeout=300):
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

    def save_as(self, command, path):
        with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), "")):
            command()
        self.expect(path.exists() and path.stat().st_size > 0, f"{path.name} was not written")

    def first_dialog(self, dialog):
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication
        from .shortcuts_dialog import ShortcutsDialog
        editor = dialog.sign_test
        proposal = dialog.options()
        self.expect(proposal.get(st.ID) == "ID" and proposal.get(st.FIRST) == "Prima"
                    and proposal.get(st.SECOND) == "Dopo" and proposal[st.DESIGN] == st.ONE_SAMPLE,
                    f"the dialog proposed {proposal}")
        self.expect(not editor.columns[st.VALUES].isHidden() and editor.columns[st.FIRST].isHidden(),
                    "one sample does not show Values alone")
        self.shot(dialog, "dialog-one-sample")
        fill(dialog, {st.DESIGN: st.PAIRED, st.FIRST: "Prima", st.SECOND: "Prima"})
        with mock.patch.object(st, "calculate", side_effect=AssertionError("a calculation in the dialog")):
            dialog.accept()
        self.expect(dialog.result is None and self.window.job is None and dialog.error_field == st.SECOND,
                    "the same column as First and Second reached the worker")
        self.shot(dialog, "dialog-same-column")
        self.note(f"refused in the dialog: {dialog.banner.text()}")
        fill(dialog, self.adapter.recipe("appaiato"))
        self.expect(not dialog.banner.isVisible(), "the correction did not clear the banner")
        self.shot(dialog, "dialog-paired")
        dialog.tabs.setCurrentIndex(1)
        fill(dialog, {st.LEVEL: "abc"})
        dialog.accept()
        self.expect(dialog.result is None and dialog.error_field == st.LEVEL, "a level 'abc' was accepted")
        self.shot(dialog, "dialog-level-refused")
        fill(dialog, {st.LEVEL: 95})
        self.shot(dialog, "dialog-test")
        dialog.tabs.setCurrentIndex(0)
        editor.identifier.setFocus()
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
        dialog.tabs.setCurrentIndex(1)
        editor.typed[st.THRESHOLD].setFocus()
        QTest.keyClick(editor.typed[st.THRESHOLD], Qt.Key.Key_Return)
        self.expect(dialog.result is not None, f"Enter did not run the analysis: {dialog.banner.text()!r}")
        return dialog.result is not None

    def analyse(self, sheet, options):
        window = self.window
        window.open_sheet(("data", sheet))

        def script(dialog):
            fill(dialog, options)
            dialog.accept()
            return True

        self.ask(window.actions["sign_test"].trigger, script)
        self.wait()
        run = window.project.runs[-1]
        self.expect(run.calculation_error is None and run.result is not None,
                    f"{sheet} not calculated: {run.calculation_error}")
        return next(position for position, item in enumerate(window.project.runs) if item is run)

    def exported(self, index, stem):
        """The summary exported from the window as CSV, read back as a frame."""
        window = self.window
        window.open_sheet(("result", index))
        tables = window.project.runs[index].result.tables
        window.result_tabs.setCurrentIndex(list(tables).index(st.SUMMARY))
        path = self.folder / f"{stem}.csv"
        self.save_as(window.export, path)
        return pd.read_csv(path, dtype=object, keep_default_na=False)

    def digits(self, index):
        """The shown cells of the summary keep every stored digit."""
        window = self.window
        window.open_sheet(("result", index))
        tables = window.project.runs[index].result.tables
        window.result_tabs.setCurrentIndex(list(tables).index(st.SUMMARY))
        model = window.result_tabs.currentWidget().model()
        frame = tables[st.SUMMARY]
        for column, header in enumerate(frame.columns, 1):
            value = frame[header].iloc[0]
            if isinstance(value, str) or not np.isfinite(float(value)):
                continue
            shown = model.display_text(0, column).replace(",", ".")
            self.expect(shown in (repr(float(value)), str(int(value)) if float(value).is_integer() else "")
                        or float(shown) == float(value), f"{header} shown as {shown!r}, stored {value!r}")

    def cases(self, first):
        found = {}
        indices = {}
        for case, (sheet, _options) in self.adapter.CASES.items():
            summaries = {}
            for alternative in self.adapter.TAILS:
                index = self.analyse(sheet, self.adapter.recipe(case, alternative))
                indices[case, alternative] = index
                tag = {st.TWO_SIDED: "bilaterale", st.GREATER: "maggiore", st.LESS: "minore"}[alternative]
                summaries[alternative] = (self.exported(index, f"{case}-{tag}") if first
                                          else self.window.project.runs[index].result.tables[st.SUMMARY])
                self.digits(index)
            found[case] = self.adapter.case(summaries)
        if first:
            path = self.folder / "risultato-finestra.json"
            path.write_text(json.dumps(found, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            import subprocess
            result = subprocess.run([sys.executable, str(DATA / "verifica.py"), str(path)], capture_output=True,
                                    text=True, cwd=DATA)
            self.expect(result.returncode == 0, "verifier on the exported tables: " + result.stdout + result.stderr)
            self.note("verifier on the CSV exported from the window: " + result.stdout.strip())
        return indices

    def edges(self):
        window = self.window
        empty = self.analyse("bordi", {st.DESIGN: st.ONE_SAMPLE, st.VALUES: "Vuota", st.ID: "ID"})
        row = window.project.runs[empty].result.tables[st.SUMMARY].iloc[0]
        self.expect(row["n"] == 0 and row["Omitted rows"] == 6 and row["p status"] == st.NO_DATA
                    and row["Interval"] == st.NO_ESTIMATE, f"empty column: {row.to_dict()}")
        window.open_sheet(("result", empty))
        self.shot(window, "edge-empty")
        infinite = self.analyse("bordi", {st.DESIGN: st.ONE_SAMPLE, st.VALUES: "Infinito", st.ID: "ID",
                                          st.DETAIL: True})
        tables = window.project.runs[infinite].result.tables
        self.expect(tables[st.OMITTED_SHEET]["Reason"].tolist() == ["Infinito: not finite"] * 2,
                    "infinite values not left out as not finite")
        # Exclude B on row 5 (one member of a pair): only that row goes.
        window.open_sheet(("data", "bordi"))
        window.sheet.setCurrentIndex(window.sheet.model().index(4, 4))
        window.toggle_exclusion()
        self.wait()
        pairs = self.analyse("bordi", {st.DESIGN: st.PAIRED, st.FIRST: "A", st.SECOND: "B", st.ID: "ID",
                                       st.DETAIL: True})
        tables = window.project.runs[pairs].result.tables
        omitted = tables[st.OMITTED_SHEET]
        self.expect(omitted["Source row"].tolist() == [1, 4, 5]
                    and omitted["Reason"].tolist() == ["B: missing", "A: missing", "B: excluded"],
                    f"pairs: {omitted.to_dict('list')}")
        summary = tables[st.SUMMARY].iloc[0]
        self.expect(summary["n"] == 3 and summary["Negative"] == 2 and summary["Positive"] == 1,
                    "values were paired across rows")
        window.open_sheet(("result", pairs))
        window.result_tabs.setCurrentIndex(list(tables).index(st.DETAIL_SHEET))
        self.shot(window, "edge-pairs-detail")
        self.note("empty column, infinite values and an excluded member of a pair: left out with their reason; "
                  "no pairing across rows")

    def recalculate(self, index):
        window = self.window
        summary = lambda: window.project.runs[index].result.tables[st.SUMMARY].iloc[0]  # noqa: E731
        before = summary().copy()
        window.open_sheet(("data", "segni"))
        window.edit_cell("segni", 10, 1, "6")  # row 11 was blank: one more positive
        self.wait()
        self.expect((summary()["n"], summary()["Positive"], summary()["Omitted rows"]) == (11, 8, 0),
                    "completing row 11 did not add a positive")
        window.open_sheet(("data", "segni"))
        window.sheet.setCurrentIndex(window.sheet.model().index(0, 1))  # row 1, −4
        window.toggle_exclusion()
        self.wait()
        self.expect((summary()["Negative"], summary()["Omitted rows"]) == (1, 1), "excluding row 1 did not count")
        window.undo()
        self.wait()
        self.expect(summary()["Negative"] == 2, "undo did not restore row 1")
        window.undo(redo=True)
        self.wait()
        self.expect(summary()["Negative"] == 1, "redo did not exclude row 1 again")
        window.undo()
        self.wait()
        window.undo()
        self.wait()
        after = summary()
        self.expect(after.equals(before), f"after undo the analysis is not as before: {after.to_dict()}")
        self.note("edit, exclusion, undo and redo recalculated the analysis; back to the delivered values")

    def big(self, first):
        window = self.window
        window.project.add_tables({"grande": big_frame()})  # after the save: the project file stays small
        started = time.perf_counter()
        index = self.analyse("grande", {st.DESIGN: st.PAIRED, st.FIRST: "Prima", st.SECOND: "Dopo", st.ID: "ID",
                                        st.DETAIL: True, st.ALTERNATIVE: st.TWO_SIDED})
        total = time.perf_counter() - started
        tables = window.project.runs[index].result.tables
        self.expect(len(tables[st.DETAIL_SHEET]) == BIG_PAIRS, "detail rows missing")
        started = time.perf_counter()
        window.open_sheet(("result", index))
        window.result_tabs.setCurrentIndex(list(tables).index(st.DETAIL_SHEET))
        self.app.processEvents()
        grid = time.perf_counter() - started
        self.shot(window, "big-detail")
        row = tables[st.SUMMARY].iloc[0]
        self.note(f"{BIG_PAIRS:,} pairs with the detail table: dialog + calculation {total:.2f} s, grid of the detail "
                  f"{grid:.2f} s; n = {row['n']}, M = {row['M']}, p = {float(row['p'])!r}, k = {row['Rank k']}")
        if first:
            self.big_times = (total, grid)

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
            window.project.add_tables({**{name: self.adapter.frame(name) for name in SHEETS}, "bordi": edge_frame()})
            window.project.dirty = False
            window.open_sheet(("data", "coppie"))
            self.ask(window.actions["sign_test"].trigger, self.first_dialog)
            self.wait()
            run = window.project.runs[-1]
            self.expect(run.calculation_error is None and run.result is not None,
                        f"not calculated: {run.calculation_error}")
            indices = self.cases(first)
            index = indices["un_campione", st.TWO_SIDED]
            tables = window.project.runs[index].result.tables
            self.expect(list(tables) == [st.SUMMARY, st.OMITTED_SHEET, st.SETTINGS_SHEET], f"sheets {list(tables)}")
            window.open_sheet(("result", index))
            for position, _name in enumerate(tables):
                window.result_tabs.setCurrentIndex(position)
                self.shot(window, f"page-{position + 1}")
            for case in ("tutti_pari", "campione_piccolo"):
                window.open_sheet(("result", indices[case, st.TWO_SIDED]))
                window.result_tabs.setCurrentIndex(0)
                self.shot(window, case)
            self.edges()
            if first:
                self.reference = {_identity(run_): {name: frame.copy() for name, frame in run_.result.tables.items()}
                                  for run_ in window.project.runs if run_.result is not None}
            self.recalculate(index)
            if first:
                self.saved = self.folder / "test-esatto-segni.alab"
                window.project.save(self.saved)
                self.reopen()
            self.big(first)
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
            for position, reopened in enumerate(other.project.runs):
                other.open_sheet(("result", position))  # a reopened project calculates each result on first view
                self.wait(other)
                reopened = other.project.runs[position]
                reference = self.reference.get(_identity(reopened))
                if reference is None:
                    continue
                found += 1
                for name, frame in reference.items():
                    try:
                        pd.testing.assert_frame_equal(reopened.result.tables[name], frame, obj=name, check_exact=True)
                    except AssertionError as error:
                        self.problem(f"reopened run {position + 1} {name} differs: {error}")
            self.expect(found >= len(self.adapter.CASES) * 3, f"{found} analyses reopened")
            self.note(f"reopened and recalculated in {time.perf_counter() - started:.2f} s, identical sheets "
                      f"({found} analyses)")
            other.open_sheet(("result", 0))
            other.result_tabs.setCurrentIndex(0)
            self.shot(other, "reopened-summary")
        finally:
            other.project.dirty = False
            other.close()
            other.deleteLater()
            self.app.processEvents()

    def report(self):
        screen = self.app.primaryScreen()
        geometry = screen.availableGeometry() if screen else QRect()
        lines = [f"Trama Qt · Exact sign test smoke · PySide6 {PYSIDE_VERSION} · platform "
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
    smoke = SignTestSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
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
        print("Usage: python -m trama_qt.sign_test_smoke FOLDER [--dark] [--size 1024x768]")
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
    print(f"Exact sign test smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
