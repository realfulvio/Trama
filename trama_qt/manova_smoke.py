"""MANOVA on the real Qt window:
``python -m trama_qt.manova_smoke FOLDER [--dark] [--size 1024x768]``, or from the portable
``Trama.exe --smoke FOLDER --only qt-manova [--theme dark] [--size 1024x768]``.

Conventions of ``python -m trama_qt --smoke``: the real screen, preferences in a temporary folder, synthetic data
only, English then Italian. In each language the window gets the delivered worksheets (fattoriale, collineari) and a
copy of fattoriale with one empty cell (cella_vuota). It opens MANOVA from the Analyze menu, records both pages of
the dialog with the row preview, checks Tab, F1 and Enter, then runs the delivered one-factor and factorial cases
with all four statistics. In the first language the tests sheet of both runs is exported from the window as CSV,
normalized without recalculation (``risultato-finestra.csv``) and checked by the delivered verifier. Then: R1 with
Doppio_R1 reopens the dialog with the problem on the Responses field and publishes no result; an empty cell reopens
it on the interaction; the shown cells and Copy keep every digit; a change of the statistic reuses the fit; a
response cell is edited, a cell excluded, undone and redone; the project is saved and reopened with identical sheets
(original, recalculation and reopening are compared in ``raffronto.txt``); a running fit is cancelled and leaves the
last result; finally 50,000 rows × 6 responses with factors 4 × 3 and two covariates run through the dialog.

Writes into FOLDER: ``<lang>-*.png``; in the first language also the exported CSV files, ``risultato-finestra.csv``,
``raffronto.txt`` and ``manova.alab``; ``report.txt`` and ``status.txt``. Exit code 0 on PASS, 1 on FAIL.
"""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import traceback
from unittest import mock

import numpy as np
import pandas as pd
from PySide6 import __version__ as PYSIDE_VERSION
from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog

from analisi import manova as mv

from .smoke import LANGUAGES, Smoke

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tests" / "data" / "manova"
BIG_ROWS = 50_000


def _module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _choose(box, value):
    box.setCurrentIndex(box.findData(value) if value else (box.findData("") if box.findData("") >= 0 else -1))


def fill(dialog, options):
    """A recipe through the widgets of the editor (lists, factors, interaction, identifier, choices)."""
    editor = dialog.manova
    if mv.RESPONSES in options:
        editor.responses.set_values(list(options[mv.RESPONSES]))
    if mv.COVARIATES in options:
        editor.covariates.set_values(list(options[mv.COVARIATES] or []))
    if mv.FACTOR_A in options:
        _choose(editor.factor_a, options[mv.FACTOR_A])
    if mv.FACTOR_B in options:
        _choose(editor.factor_b, options[mv.FACTOR_B] or "")
    if mv.INTERACTION in options:
        editor.interaction.setChecked(bool(options[mv.INTERACTION]))
    if mv.ID in options:
        _choose(editor.identifier, options[mv.ID] or "")
    if mv.STATISTIC in options:
        _choose(editor.statistic, options[mv.STATISTIC])
    if mv.MATRICES in options:
        _choose(editor.matrices, options[mv.MATRICES])


def _identity(run):
    """A saved analysis is found again by its worksheet and its recipe (the order of the runs may change)."""
    return run.title, json.dumps(run.options, sort_keys=True, default=str)


def big_frame(rows=BIG_ROWS, seed=20261209):
    """50,000 rows × 6 responses, factors 4 × 3 and two covariates, generated here (never attached)."""
    rng = np.random.default_rng(seed)
    a = rng.integers(0, 4, rows)
    b = rng.integers(0, 3, rows)
    c1, c2 = rng.normal(10, 2, rows), rng.normal(0, 1, rows)
    noise = rng.normal(size=(rows, 6)) @ np.triu(np.full((6, 6), .3) + np.eye(6) * .7)
    y = noise + 0.2 * a[:, None] - 0.1 * b[:, None] + 0.05 * (a * b)[:, None] + 0.3 * c1[:, None] / 10 + 0.1 * c2[:, None]
    data = {"ID": [f"r{row:05d}" for row in range(1, rows + 1)], "A": [f"a{v + 1}" for v in a],
            "B": [f"b{v + 1}" for v in b], "C1": c1.round(4), "C2": c2.round(4)}
    data.update({f"Y{i + 1}": y[:, i].round(6) for i in range(6)})
    return pd.DataFrame(data)


BIG_OPTIONS = {mv.RESPONSES: [f"Y{i}" for i in range(1, 7)], mv.FACTOR_A: "A", mv.FACTOR_B: "B",
               mv.INTERACTION: True, mv.COVARIATES: ["C1", "C2"], mv.ID: "ID", mv.STATISTIC: mv.ALL}


class ManovaSmoke(Smoke):
    def __init__(self, folder, dark=False, size=None):
        super().__init__(folder)
        self.dark = dark
        self.size = size
        self.saved = None
        self.reference = None
        self.adapter = _module("manova_adapter_smoke", ROOT / "tests" / "manova_adapter.py")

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

    def ask(self, command, *scripts, window=None):
        """Run ``command`` with the analysis dialog driven by ``scripts`` in turn (a dialog reopened after a refusal
        on the worker gets the next script) and wait for the calculation. Returns the dialogs seen."""
        from .analysis_dialog import AnalysisDialog
        seen = []
        execute = AnalysisDialog.exec
        pending = list(scripts)

        def exec_(dialog):
            seen.append(dialog)
            script = pending.pop(0) if pending else (lambda _dialog: False)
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
            self.wait(window)
            self.app.processEvents()
        self.expect(seen, "the analysis dialog did not open")
        return seen

    def save_as(self, command, path):
        with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), "")):
            command()
        self.expect(path.exists() and path.stat().st_size > 0, f"{path.name} was not written")

    def menu_action(self):
        """The MANOVA command as the Analyze menu shows it."""
        action = self.window.actions["manova"]
        from .classic_bar import command_submenu
        menu = command_submenu(self.window, "Analyze", "qt.menu_comparisons")
        found = action in menu.actions()
        self.expect(found, "MANOVA is not in a menu of the menu bar")
        return action

    def first_dialog(self, dialog):
        from PySide6.QtTest import QTest
        from .shortcuts_dialog import ShortcutsDialog
        editor = dialog.manova
        proposal = dialog.options()
        self.expect(proposal.get(mv.FACTOR_A) == "Gruppo" and proposal.get(mv.FACTOR_B) == "Regime"
                    and proposal.get(mv.ID) == "id" and proposal[mv.RESPONSES] == []
                    and proposal[mv.STATISTIC] == mv.PILLAI, f"the dialog proposed {proposal}")
        self.shot(dialog, "dialog-empty")
        fill(dialog, self.adapter.recipe("due-fattori-dose"))
        self.expect("44" in editor.preview.text() and "M015" in editor.preview.text(),
                    f"row preview: {editor.preview.text()!r}")
        self.shot(dialog, "dialog-data")
        dialog.tabs.setCurrentIndex(1)
        self.shot(dialog, "dialog-model")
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
        editor.statistic.setFocus()
        QTest.keyClick(editor.statistic, Qt.Key.Key_Return)
        self.expect(dialog.result is not None, f"Enter did not run the analysis: {dialog.banner.text()!r}")
        return dialog.result is not None

    def analyse(self, sheet, options, command=None):
        window = self.window
        window.open_sheet(("data", sheet))
        runs = len(window.project.runs)

        def script(dialog):
            fill(dialog, options)
            dialog.accept()
            return True

        self.ask(command or self.menu_action().trigger, script)
        self.expect(len(window.project.runs) == runs + 1, f"{sheet}: no new analysis")
        run = window.project.runs[-1]
        self.expect(run.calculation_error is None and run.result is not None,
                    f"{sheet} not calculated: {run.calculation_error}")
        return next(position for position, item in enumerate(window.project.runs) if item is run)

    def refused(self, sheet, options, field, tag):
        """A recipe the worker refuses: the dialog reopens on ``field`` and no result is published."""
        window = self.window
        window.open_sheet(("data", sheet))
        runs = len(window.project.runs)
        reopened = []

        def first(dialog):
            fill(dialog, options)
            dialog.accept()
            return True

        def second(dialog):
            reopened.append((dialog.error_field, dialog.banner.text(), dialog.banner.isVisible()))
            if dialog.error_field == mv.RESPONSES:
                self.expect(dialog.tabs.currentIndex() == 0, "the Responses error is not on the Data page")
            # The reopened dialog lays its lists out after exec() starts: let it settle first.
            QTest.qWait(150)
            self.shot(dialog, f"refused-{tag}")
            return False

        self.ask(self.menu_action().trigger, first, second)
        self.expect(len(window.project.runs) == runs, f"{tag}: a result was published")
        self.expect(reopened and reopened[0][0] == field and reopened[0][2],
                    f"{tag}: the dialog did not reopen on {field}: {reopened}")
        if reopened:
            self.note(f"{tag}: refused on {reopened[0][0]}: {reopened[0][1]}")

    def exported(self, index, stem):
        """The tests sheet exported from the window as CSV, read back as text."""
        window = self.window
        window.open_sheet(("result", index))
        tables = window.project.runs[index].result.tables
        window.result_tabs.setCurrentIndex(list(tables).index(mv.TESTS))
        path = self.folder / f"{stem}.csv"
        self.save_as(window.export, path)
        return pd.read_csv(path, dtype=object, keep_default_na=False)

    def digits_and_copy(self, index):
        """The shown cells of the tests sheet keep every stored digit, and Copy writes them."""
        window = self.window
        window.open_sheet(("result", index))
        tables = window.project.runs[index].result.tables
        window.result_tabs.setCurrentIndex(list(tables).index(mv.TESTS))
        view = window.result_tabs.currentWidget()
        model = view.model()
        frame = tables[mv.TESTS]
        for row in range(len(frame)):
            for header in ("Value", "Approx. F", "p"):
                value = float(frame[header].iloc[row])
                if not np.isfinite(value):
                    continue
                shown = model.display_text(row, list(frame.columns).index(header) + 1).replace(",", ".")
                self.expect(shown == repr(value), f"{header} row {row + 1} shown as {shown!r}, stored {value!r}")
        column = list(frame.columns).index("p") + 1
        view.setCurrentIndex(model.index(0, column))
        view.copy()
        lines = QApplication.clipboard().text().splitlines()
        if self.expect(lines, "Copy left the clipboard empty (a locked Windows session has no clipboard)"):
            copied = lines[-1].replace(",", ".")
            self.expect(copied == repr(float(frame["p"].iloc[0])), f"p copied as {copied!r}")

    def cases(self, first):
        indices = {}
        found = {}
        for case in self.adapter.CASES:
            index = self.analyse("fattoriale", self.adapter.recipe(case))
            indices[case] = index
            found[case] = (self.exported(index, f"test-{case}") if first
                           else self.window.project.runs[index].result.tables[mv.TESTS])
            self.digits_and_copy(index)
        if first:
            # The verifier runs from its own folder: give it an absolute path.
            path = self.adapter.write(self.folder.resolve() / "risultato-finestra.csv", found)
            result = subprocess.run([sys.executable, str(DATA / "verifica.py"), str(path)], capture_output=True,
                                    text=True, cwd=DATA) if not getattr(sys, "frozen", False) else None
            if result is None:
                verifier = _module("manova_verifier", DATA / "verifica.py")
                with mock.patch.object(sys, "argv", ["verifica.py", str(path)]):
                    try:
                        verifier.main()
                        self.note("verifier on the CSV exported from the window: PASS")
                    except SystemExit as error:
                        self.problem(f"verifier on the exported tables: {error}")
            elif self.expect(result.returncode == 0, f"verifier: {result.stdout} {result.stderr}"):
                self.note(f"verifier on the CSV exported from the window: {result.stdout.strip()}")
        return indices

    def statistic_reuses_fit(self, index):
        window = self.window
        fits = mv.STATS["fits"]
        window.open_sheet(("result", index))

        def script(dialog):
            fill(dialog, {mv.STATISTIC: mv.WILKS, mv.MATRICES: mv.MATRICES_SSCP})
            dialog.accept()
            return True

        self.ask(window.change_parameters, script)
        tables = window.project.runs[index].result.tables
        self.expect(set(tables[mv.TESTS]["Statistic"]) == {"Wilks"} and mv.MATRIX_SHEET in tables,
                    "the statistic or the matrices did not change")
        self.expect(mv.STATS["fits"] == fits, f"changing the statistic fitted again ({mv.STATS['fits'] - fits})")
        window.result_tabs.setCurrentIndex(list(tables).index(mv.MATRIX_SHEET))
        self.shot(window, "matrices")
        self.note("statistic Wilks and matrices shown: the fit was reused (no new fit)")

    def recalculate(self, index):
        window = self.window
        value = lambda: float(window.project.runs[index].result.tables[mv.TESTS]["Value"].iloc[0])  # noqa: E731
        used = lambda: window.project.runs[index].result.tables[mv.SETTINGS_SHEET]["Value"]["Rows used"]  # noqa
        before = {name: frame.copy() for name, frame in window.project.runs[index].result.tables.items()}
        start = value()
        window.open_sheet(("data", "fattoriale"))
        window.edit_cell("fattoriale", 14, 6, "-0.5")  # M015: R3 was blank, the row enters
        self.wait()
        self.expect(used() == 45 and value() != start, "completing M015 did not recalculate")
        window.open_sheet(("data", "fattoriale"))
        window.sheet.setCurrentIndex(window.sheet.model().index(0, 4))  # M001 R1
        window.toggle_exclusion()
        self.wait()
        self.expect(used() == 44, "excluding a response cell did not leave the row out")
        omitted = window.project.runs[index].result.tables[mv.OMITTED_SHEET]
        self.expect(omitted["Reason"].tolist() == ["R1: excluded"], f"omitted rows: {omitted.to_dict('list')}")
        window.undo()
        self.wait()
        self.expect(used() == 45, "undo did not restore the excluded cell")
        window.undo(redo=True)
        self.wait()
        self.expect(used() == 44, "redo did not exclude the cell again")
        window.undo()
        self.wait()
        window.undo()
        self.wait()
        for name, frame in before.items():
            try:
                pd.testing.assert_frame_equal(window.project.runs[index].result.tables[name], frame, check_exact=True)
            except AssertionError as error:
                self.problem(f"after undo {name} differs: {error}")
        self.note("edit of a response, exclusion of a cell, undo and redo recalculated; back to the original values")

    def cancel(self, index):
        window = self.window
        run = window.project.runs[index]
        options, result = dict(run.options), run.result
        started = []
        original = mv.estimate

        def slow(prepared, cancel=None):
            started.append(time.perf_counter())
            while not cancel.is_set():
                time.sleep(.005)
            mv.check_cancel(cancel)
            return original(prepared, cancel)

        def script(dialog):
            fill(dialog, {mv.INTERACTION: False})
            dialog.accept()
            return True

        window.open_sheet(("result", index))
        mv.clear_cache()
        with mock.patch.object(mv, "estimate", side_effect=slow):
            from .analysis_dialog import AnalysisDialog
            execute = AnalysisDialog.exec

            def exec_(dialog):
                def drive():
                    script(dialog)
                    if dialog.result:
                        dialog.done(QDialog.DialogCode.Accepted)
                    else:
                        dialog.reject()
                QTimer.singleShot(0, drive)
                return execute(dialog)

            with mock.patch.object(AnalysisDialog, "exec", exec_):
                window.change_parameters()
            end = time.monotonic() + 10
            while not started and time.monotonic() < end:
                self.app.processEvents()
                time.sleep(.01)
            clicked = time.perf_counter()
            window.cancel_calculation()
            self.wait()
        run = window.project.runs[index]
        self.expect(started, "the fit did not start")
        self.expect(run.options == options and run.result is result, "cancelling changed the recipe or the result")
        self.note(f"cancel during the fit: last confirmed result kept, no partial result, latency "
                  f"{time.perf_counter() - clicked:.3f} s (fit held open by the smoke)")

    def big(self):
        window = self.window
        window.project.add_tables({"grande": big_frame()})  # after the save: the project file stays small
        mv.clear_cache()
        started = time.perf_counter()
        index = self.analyse("grande", BIG_OPTIONS)
        total = time.perf_counter() - started
        tables = window.project.runs[index].result.tables
        started = time.perf_counter()
        window.open_sheet(("result", index))
        window.result_tabs.setCurrentIndex(list(tables).index(mv.CELLS))
        self.app.processEvents()
        grid = time.perf_counter() - started
        self.shot(window, "big-cells")
        settings = tables[mv.SETTINGS_SHEET]["Value"]
        self.note(f"{BIG_ROWS:,} rows × 6 responses, 4 × 3 cells, 2 covariates: dialog + fit {total:.2f} s, grid "
                  f"{grid:.2f} s; rows used {settings['Rows used']}, model columns {settings['Model columns']}")

    def comparison(self, original, recalculated, reopened):
        lines = ["Raffronto MANOVA: output originale, ricalcolo dopo modifica e annullamento, riapertura del .alab", ""]
        for name, frame in original.items():
            for label, other in (("ricalcolo", recalculated), ("riapertura", reopened)):
                try:
                    pd.testing.assert_frame_equal(other[name], frame, check_exact=True)
                    lines.append(f"{name}: {label} identico (check_exact)")
                except (AssertionError, KeyError) as error:
                    lines.append(f"{name}: {label} DIVERSO: {error}")
                    self.problem(f"{name}: {label} differs")
        (self.folder / "raffronto.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")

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
            empty = self.adapter.frame("fattoriale")
            empty = empty[~((empty["Gruppo"] == "G2") & (empty["Regime"] == "R2"))].reset_index(drop=True)
            window.project.add_tables({"fattoriale": self.adapter.frame("fattoriale"),
                                       "collineari": self.adapter.frame("risposte-collineari"), "cella_vuota": empty})
            window.project.dirty = False
            window.open_sheet(("data", "fattoriale"))
            self.ask(self.menu_action().trigger, self.first_dialog)
            run = window.project.runs[-1]
            self.expect(run.calculation_error is None and run.result is not None,
                        f"not calculated: {run.calculation_error}")
            index = len(window.project.runs) - 1
            tables = run.result.tables
            self.expect(list(tables) == [mv.TESTS, mv.CELLS, mv.OMITTED_SHEET, mv.SETTINGS_SHEET],
                        f"sheets {list(tables)}")
            window.open_sheet(("result", index))
            for position, _name in enumerate(tables):
                window.result_tabs.setCurrentIndex(position)
                self.shot(window, f"page-{position + 1}")
            indices = self.cases(first)
            self.refused("collineari", {**self.adapter.recipe("due-fattori-dose"),
                                        mv.RESPONSES: ["R1", "R2", "Doppio_R1"]}, mv.RESPONSES, "collinear")
            self.refused("cella_vuota", self.adapter.recipe("due-fattori-dose"), mv.INTERACTION, "empty-cell")
            additive = self.analyse("cella_vuota", {**self.adapter.recipe("due-fattori-dose"),
                                                    mv.INTERACTION: False})
            self.expect(window.project.runs[additive].result is not None, "the additive model did not run")
            factorial = indices["due-fattori-dose"]
            if first:
                self.reference = {_identity(run_): {name: frame.copy() for name, frame in run_.result.tables.items()}
                                  for run_ in window.project.runs if run_.result is not None}
            original = {name: frame.copy() for name, frame in window.project.runs[factorial].result.tables.items()}
            self.recalculate(factorial)
            recalculated = {name: frame.copy() for name, frame in window.project.runs[factorial].result.tables.items()}
            if first:
                self.saved = self.folder / "manova.alab"
                window.project.save(self.saved)
                reopened = self.reopen()
                self.comparison(original, recalculated, reopened.get(_identity(window.project.runs[factorial]), {}))
            self.statistic_reuses_fit(factorial)
            self.cancel(factorial)
            self.big()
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
        reopened = {}
        try:
            started = time.perf_counter()
            other.open_path(self.saved)
            self.wait(other)
            found = 0
            for position in range(len(other.project.runs)):
                other.open_sheet(("result", position))  # a reopened project calculates each result on first view
                self.wait(other)
                run = other.project.runs[position]
                reference = self.reference.get(_identity(run))
                if reference is None or run.result is None:
                    continue
                found += 1
                reopened[_identity(run)] = {name: frame.copy() for name, frame in run.result.tables.items()}
                for name, frame in reference.items():
                    try:
                        pd.testing.assert_frame_equal(run.result.tables[name], frame, obj=name, check_exact=True)
                    except AssertionError as error:
                        self.problem(f"reopened run {position + 1} {name} differs: {error}")
            self.expect(found >= len(self.adapter.CASES) + 2, f"{found} analyses reopened")
            self.note(f"reopened and recalculated in {time.perf_counter() - started:.2f} s, identical sheets "
                      f"({found} analyses)")
            other.open_sheet(("result", 0))
            other.result_tabs.setCurrentIndex(0)
            self.shot(other, "reopened-tests")
        finally:
            other.project.dirty = False
            other.close()
            other.deleteLater()
            self.app.processEvents()
        return reopened

    def report(self):
        screen = self.app.primaryScreen()
        geometry = screen.availableGeometry() if screen else QRect()
        lines = [f"Trama Qt · MANOVA smoke · PySide6 {PYSIDE_VERSION} · platform {self.app.platformName()} · theme "
                 f"{'dark' if self.dark else 'light'} · window {self.size or (1600, 1000)}",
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
    smoke = ManovaSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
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
        print("Usage: python -m trama_qt.manova_smoke FOLDER [--dark] [--size 1024x768]")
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
        Path(folders[0]).mkdir(parents=True, exist_ok=True)
        status = run(folders[0], dark=dark, size=size)
    print(f"MANOVA smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
