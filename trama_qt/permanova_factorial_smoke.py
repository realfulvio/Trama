"""Factorial PERMANOVA on the real Qt window:
``python -m trama_qt.permanova_factorial_smoke FOLDER [--dark] [--size 1024x768]``, or from the portable
``Trama.exe --smoke FOLDER --only qt-permanova-factorial [--theme dark] [--size 1024x768]``.

Conventions of ``python -m trama_qt --smoke``: the real screen, preferences in a temporary folder, synthetic data
only, English then Italian. In each language the window gets the delivered worksheets (fattoriale and rango-ridotto)
and a synthetic worksheet of 50,000 × 6 with a 4 × 3 design (grande). It finds the command in a menu of the menu bar,
has Factor B equal to Factor A refused in the dialog before any worker starts, records both pages, checks Tab, F1
and Enter, then runs both models with the 216 permutations within the blocks. The model and term sheets are exported
from the window as CSV and read back by the adapter; with the refusal of the reduced-rank worksheet (read from the
banner of the dialog) they make ``risultato-finestra.json``, which the delivered ``verifica.py`` must PASS. Then: every
result page is recorded and the shown cells keep every stored digit, Copy writes them; empty cells with the
interaction and an exact test over the limit are refused on their fields; a Monte Carlo p is repeated with the same
seed; a cell is edited, excluded, undone and redone; a Monte Carlo test on grande is cancelled after it started and
publishes nothing; the project is saved and reopened with identical sheets, and a value changed in the reopened
project recalculates the analysis.

Writes into FOLDER: ``<lang>-*.png``; in the first language also the exported CSV files, ``risultato-finestra.json``
and ``permanova-fattoriale.alab``; ``report.txt`` and ``status.txt``. Exit code 0 on PASS, 1 on FAIL.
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

os.environ.setdefault("MPLBACKEND", "QtAgg")  # before pyplot can be imported anywhere

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from PySide6 import __version__ as PYSIDE_VERSION  # noqa: E402
from PySide6.QtCore import QRect, Qt, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog  # noqa: E402

from analisi import permanova_factorial as pf  # noqa: E402

from .smoke import LANGUAGES, Smoke  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tests" / "data" / "permanova_factorial"
BIG_ROWS, BIG_PERMUTATIONS = 50_000, 2_000


def _module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _choose(box, value):
    box.setCurrentIndex(box.findData(value))


def fill(dialog, options):
    """A recipe through the widgets of the editor (responses ticked in order, columns, choices, typed fields)."""
    editor = dialog.permanova_factorial
    if pf.RESPONSES in options:
        editor.responses.set_values(list(options[pf.RESPONSES]))
    for name, box in editor.columns.items():
        if name in options:
            _choose(box, options[name] or "")
    for name, box in editor.combos.items():
        if name in options:
            _choose(box, options[name])
    for name, (_caption, edit) in editor.typed.items():
        if name in options:
            edit.setText(str(options[name]))


def _identity(run):
    """A saved analysis is found again by its worksheet and its recipe (the order of the runs may change)."""
    return run.title, json.dumps(run.options, sort_keys=True, default=str)


def big_frame():
    rng = np.random.default_rng(20261210)
    a = np.resize(np.array(["a1", "a2", "a3", "a4"]), BIG_ROWS)
    b = np.resize(np.array(["b1", "b2", "b3"]), BIG_ROWS + BIG_ROWS // 7)[BIG_ROWS // 7:]
    values = rng.normal(size=(BIG_ROWS, 6))
    values[:, 0] += (a == "a2") * .05
    return pd.DataFrame({"A": a, "B": b, **{f"R{k + 1}": values[:, k] for k in range(6)}})


class FactorialPermanovaSmoke(Smoke):
    def __init__(self, folder, dark=False, size=None):
        super().__init__(folder)
        self.dark = dark
        self.size = size
        self.saved = None
        self.reference = None
        self.mc_p = None
        self.refused_reason = None
        self.adapter = _module("permanova_factorial_adapter_smoke", ROOT / "tests" / "permanova_factorial_adapter.py")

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
            time.sleep(.02)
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

    def menu_action(self):
        """The command as a menu of the menu bar shows it (Analyze)."""
        action = self.window.actions["permanova_factorial"]
        from .classic_bar import command_submenu
        menu = command_submenu(self.window, "Analyze", "qt.menu_multivariate")
        found = action in menu.actions()
        self.expect(found, "Factorial PERMANOVA is not in a menu of the menu bar")
        self.expect(action.isEnabled(), "the menu command is disabled with data loaded")
        if found:
            self.note(f"menu {menu.parentWidget().title()} → {menu.title()} → {action.text()}")
        return action

    def first_dialog(self, dialog):
        from PySide6.QtTest import QTest
        from .shortcuts_dialog import ShortcutsDialog
        editor = dialog.permanova_factorial
        proposal = dialog.options()
        self.expect(proposal[pf.RESPONSES] == ["Y1", "Y2"] and proposal.get(pf.FACTOR_A) == "A"
                    and proposal.get(pf.FACTOR_B) == "B" and proposal.get(pf.ID) == "ID"
                    and pf.BLOCK not in proposal and proposal[pf.MODEL] == pf.INTERACTION,
                    f"the dialog proposed {proposal}")
        fill(dialog, {pf.FACTOR_B: "A"})
        with mock.patch.object(pf, "calculate", side_effect=AssertionError("a calculation in the dialog")):
            dialog.accept()
        self.expect(dialog.result is None and self.window.job is None and dialog.error_field == pf.FACTOR_B,
                    "Factor B equal to Factor A reached the worker")
        self.shot(dialog, "dialog-refused")
        self.note(f"refused in the dialog: {dialog.banner.text()}")
        fill(dialog, self.adapter.recipe("interazione"))
        self.expect(not dialog.banner.isVisible(), "the correction did not clear the banner")
        text = editor.preview.text()
        self.expect("216" in text and "Blk II" in text and "H × C 3" in text, f"preview: {text!r}")
        self.shot(dialog, "dialog-data")
        dialog.tabs.setCurrentIndex(1)
        fill(dialog, {pf.P_VALUE: pf.AUTOMATIC})
        self.shot(dialog, "dialog-options")
        fill(dialog, {pf.MODEL: pf.ADDITIVE})
        self.shot(dialog, "dialog-additive")
        fill(dialog, {pf.MODEL: pf.INTERACTION, pf.P_VALUE: pf.EXACT})
        self.expect(editor.typed[pf.PERMUTATIONS][1].isHidden(), "Permutations shown for Exact")
        dialog.tabs.setCurrentIndex(0)
        editor.columns[pf.FACTOR_A].setFocus()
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
        editor.columns[pf.FACTOR_A].setFocus()
        QTest.keyClick(editor.columns[pf.FACTOR_A], Qt.Key.Key_Return)
        self.expect(dialog.result is not None, f"Enter did not run the analysis: {dialog.banner.text()!r}")
        return dialog.result is not None

    def analyse(self, sheet, options):
        window = self.window
        window.open_sheet(("data", sheet))

        def script(dialog):
            fill(dialog, options)
            dialog.accept()
            return True

        self.ask(window.actions["permanova_factorial"].trigger, script)
        self.wait()
        run = window.project.runs[-1]
        self.expect(run.calculation_error is None and run.result is not None,
                    f"{sheet} not calculated: {run.calculation_error}")
        return len(window.project.runs) - 1

    def exported(self, index, case):
        """The model and term sheets exported from the window as CSV, read back as frames."""
        window = self.window
        window.open_sheet(("result", index))
        tables = window.project.runs[index].result.tables
        frames = {}
        for title, stem in ((pf.MODEL_SHEET, "modello"), (pf.TERMS_SHEET, "termini")):
            window.result_tabs.setCurrentIndex(list(tables).index(title))
            path = self.folder / f"{case}-{stem}.csv"
            self.save_as(window.export, path)
            frames[title] = pd.read_csv(path, dtype=object, keep_default_na=False)
        return frames

    def digits_and_copy(self, index):
        """The shown cells of the model and term sheets keep every stored digit, and Copy writes them."""
        window = self.window
        window.open_sheet(("result", index))
        tables = window.project.runs[index].result.tables
        for title in (pf.MODEL_SHEET, pf.TERMS_SHEET):
            window.result_tabs.setCurrentIndex(list(tables).index(title))
            view = window.result_tabs.currentWidget()
            model = view.model()
            frame = tables[title]
            for row in range(len(frame)):
                for column, header in enumerate(frame.columns, 1):
                    value = frame[header].iloc[row]
                    if isinstance(value, str) or not np.isfinite(float(value)):
                        continue
                    text = model.display_text(row, column)
                    shown = text.replace(".", "").replace(",", ".") \
                        if self.language == "it" and float(value).is_integer() and abs(float(value)) >= 1000 \
                        else text.replace(",", ".")
                    self.expect(shown in (repr(float(value)), str(int(value)) if float(value).is_integer() else "")
                                or float(shown) == float(value),
                                f"{title} · {header} shown as {text!r}, stored {value!r}")
            column = list(frame.columns).index("SS term") + 1
            view.setCurrentIndex(model.index(0, column))
            view.copy()
            lines = QApplication.clipboard().text().splitlines()
            if self.expect(lines, "Copy left the clipboard empty (a locked Windows session has no clipboard)"):
                copied = lines[-1].replace(",", ".")
                self.expect(copied == repr(float(frame["SS term"].iloc[0])), f"SS term copied as {copied!r}")

    def refuse(self, sheet, options, field, name):
        """A recipe refused on ``field`` before the worker; returns the banner."""
        window = self.window
        window.open_sheet(("data", sheet))
        shown = []

        def script(dialog):
            fill(dialog, options)
            with mock.patch.object(pf, "calculate", side_effect=AssertionError("a calculation in the dialog")):
                dialog.accept()
            self.expect(dialog.result is None and dialog.error_field == field,
                        f"{name} not refused on {field}: {dialog.banner.text()!r}")
            self.shot(dialog, f"dialog-{name}")
            shown.append(dialog.banner.text())
            self.note(f"refused ({name}): {dialog.banner.text()}")
            return False

        self.ask(window.actions["permanova_factorial"].trigger, script)
        return shown[0] if shown else ""

    def cases(self, first, interaction_index):
        found, indices = {}, {"interazione": interaction_index}
        indices["additivo"] = self.analyse("fattoriale", self.adapter.recipe("additivo"))
        for model, index in indices.items():
            tables = self.window.project.runs[index].result.tables
            frames = self.exported(index, model) if first else tables
            found[model] = self.adapter.model_case(frames, self.adapter.recipe(model))
            self.digits_and_copy(index)
        banner = self.refuse("rango-ridotto", self.adapter.recipe("additivo"), pf.FACTOR_B, "rank-deficient")
        reason = self.adapter.refusal(banner)
        self.expect(reason == pf.RANK_DEFICIENT, f"the reduced-rank worksheet was refused as {reason!r}")
        found["rango-ridotto"] = {"stimabile": False, "motivo": reason}
        if first:
            path = (self.folder / "risultato-finestra.json").resolve()
            path.write_text(json.dumps(found, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
            check = subprocess.run([sys.executable, str(DATA / "verifica.py"), str(path)], capture_output=True,
                                   text=True) if not getattr(sys, "frozen", False) else None
            if check is not None:
                output = (check.stdout + check.stderr).strip()
                self.expect(check.returncode == 0, f"verifica.py: {output}")
                self.note(f"verifica.py on the CSV exported from the window: {output}")
            else:
                self.note("risultato-finestra.json written; run verifica.py on it (no Python in the frozen build)")
        worst, tails = self.adapter.compare_vegan(found)
        self.expect(worst <= self.adapter.TOLERANCE and not tails, f"vegan: {worst:.3e} {tails}")
        self.note(f"window values against vegan 2.6.4: SS, pseudo-F, R² within {worst:.1e}; omnibus tails identical")
        return indices

    def refusals(self):
        self.refuse("cella-vuota", {**self.adapter.recipe("interazione"), pf.BLOCK: None, pf.P_VALUE: pf.AUTOMATIC},
                    pf.MODEL, "empty-cell")
        self.refuse("fattoriale", {**self.adapter.recipe("additivo"), pf.BLOCK: None, pf.P_VALUE: pf.EXACT},
                    pf.P_VALUE, "exact-over-limit")

    def monte_carlo(self):
        """The same seed and input give the same Monte Carlo p."""
        options = {**self.adapter.recipe("additivo"), pf.BLOCK: None, pf.P_VALUE: pf.MONTE_CARLO,
                   pf.PERMUTATIONS: 1999, pf.SEED: 20261210}
        first = self.analyse("fattoriale", options)
        second = self.analyse("fattoriale", options)
        runs = self.window.project.runs
        values = [runs[i].result.tables[pf.TERMS_SHEET][["p", "Extreme permutations"]].values.tolist()
                  for i in (first, second)]
        self.expect(values[0] == values[1], f"Monte Carlo p differs with the same seed: {values}")
        self.mc_p = values[0][0][0]
        self.note(f"Monte Carlo B = 1999, seed 20261210, twice: p(A) = {values[0][0][0]!r} both times")
        return first

    def recalculate(self, index):
        window = self.window
        model = lambda: window.project.runs[index].result.tables[pf.MODEL_SHEET].iloc[0]  # noqa: E731
        before = model()["Pseudo-F"]
        y1 = list(self.adapter.frame().columns).index("Y1")
        window.open_sheet(("data", "fattoriale"))
        window.edit_cell("fattoriale", 0, y1, "11")  # U01, Y1: 10 → 11
        self.wait()
        self.expect(model()["Pseudo-F"] != before, "editing U01 did not recalculate")
        window.open_sheet(("data", "fattoriale"))
        window.sheet.setCurrentIndex(window.sheet.model().index(1, y1 + 1))  # U02, Y2
        window.toggle_exclusion()
        self.wait()
        omitted = window.project.runs[index].result.tables.get(pf.OMITTED_SHEET)
        self.expect(omitted is not None and omitted["Source row"].tolist() == [2]
                    and omitted["Reason"].tolist() == ["Y2: excluded"], f"an excluded Y2 did not omit U02: {omitted}")
        window.undo()
        self.wait()
        self.expect(int(model()["N"]) == 9, "undo did not restore U02")
        window.undo(redo=True)
        self.wait()
        self.expect(int(model()["N"]) == 8, "redo did not exclude U02 again")
        window.undo()
        self.wait()
        window.undo()
        self.wait()
        self.expect(model()["Pseudo-F"] == before, "after undo the analysis is not as before")
        self.note("edit, exclusion, undo and redo recalculated the analysis; back to the delivered values")

    def cancel(self):
        window = self.window
        window.open_sheet(("data", "grande"))
        options = {pf.RESPONSES: [f"R{k}" for k in range(1, 7)], pf.FACTOR_A: "A", pf.FACTOR_B: "B",
                   pf.MODEL: pf.INTERACTION, pf.P_VALUE: pf.MONTE_CARLO, pf.PERMUTATIONS: BIG_PERMUTATIONS,
                   pf.SEED: 7}
        runs = len(window.project.runs)

        def script(dialog):
            fill(dialog, options)
            dialog.accept()
            return True

        self.ask(window.actions["permanova_factorial"].trigger, script)
        self.expect(window.job is not None, "the Monte Carlo test did not start")
        end = time.monotonic() + .4
        while time.monotonic() < end:
            self.app.processEvents()
            time.sleep(.02)
        started = time.perf_counter()
        window.cancel_calculation()
        self.wait()
        stopped = time.perf_counter() - started
        published = [run for run in window.project.runs[runs:] if run.result is not None]
        self.expect(not published, "a cancelled test published a result")
        self.expect(stopped < 5, f"cancel took {stopped:.2f} s")
        self.note(f"Monte Carlo test on {BIG_ROWS:,} × 6 rows, 4 × 3 cells (B = {BIG_PERMUTATIONS:,}) cancelled after "
                  f"0.4 s; stopped in {stopped:.2f} s, nothing published")

    def big_run(self):
        """The 50,000 × 6 benchmark through the window: B = 99 on the 4 × 3 design with interaction."""
        options = {pf.RESPONSES: [f"R{k}" for k in range(1, 7)], pf.FACTOR_A: "A", pf.FACTOR_B: "B",
                   pf.MODEL: pf.INTERACTION, pf.P_VALUE: pf.MONTE_CARLO, pf.PERMUTATIONS: 99, pf.SEED: 1}
        started = time.perf_counter()
        index = self.analyse("grande", options)
        elapsed = time.perf_counter() - started
        self.note(f"{BIG_ROWS:,} × 6, 4 × 3 with interaction, B = 99 through the window: {elapsed:.2f} s "
                  "(dialog included)")
        return index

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
            window.project.add_tables({"fattoriale": self.adapter.frame(),
                                       "rango-ridotto": self.adapter.frame("rango-ridotto"),
                                       "cella-vuota": self.adapter.frame().iloc[[0, 1, 2, 3, 4, 6, 7]].reset_index(
                                           drop=True),
                                       "grande": big_frame()})
            window.project.dirty = False
            window.open_sheet(("data", "fattoriale"))
            started = time.perf_counter()
            self.ask(self.menu_action().trigger, self.first_dialog)
            self.wait()
            run = window.project.runs[-1]
            self.note(f"fattoriale, interaction, exact test over 216 permutations: "
                      f"{time.perf_counter() - started:.2f} s (dialog included)")
            self.expect(run.calculation_error is None and run.result is not None,
                        f"not calculated: {run.calculation_error}")
            indices = self.cases(first, len(window.project.runs) - 1)
            index = indices["additivo"]
            tables = window.project.runs[index].result.tables
            self.expect(list(tables) == [pf.MODEL_SHEET, pf.TERMS_SHEET, pf.DESIGN_SHEET, pf.SETTINGS_SHEET],
                        f"sheets {list(tables)}")
            window.open_sheet(("result", index))
            for position, _name in enumerate(tables):
                window.result_tabs.setCurrentIndex(position)
                # A narrow window swaps the tab bar for a list: its layout settles one event cycle later.
                self.app.processEvents()
                self.shot(window, f"page-{position + 1}")
            window.open_sheet(("result", indices["interazione"]))
            window.result_tabs.setCurrentIndex(1)
            self.shot(window, "interaction-terms")
            self.refusals()
            mc = self.monte_carlo()
            window.open_sheet(("result", mc))
            window.result_tabs.setCurrentIndex(1)
            self.shot(window, "monte-carlo")
            big = self.big_run()
            window.open_sheet(("result", big))
            self.shot(window, "grande")
            if first:
                self.reference = {_identity(run_): {name: frame.copy() for name, frame in run_.result.tables.items()}
                                  for run_ in window.project.runs if run_.result is not None}
            self.recalculate(index)
            window.open_sheet(("result", index))
            window.result_tabs.setCurrentIndex(list(window.project.runs[index].result.tables).index(pf.MODEL_SHEET))
            self.cancel()
            if first:
                self.saved = self.folder / "permanova-fattoriale.alab"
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
            found = set()
            for position, _reopened in enumerate(other.project.runs):
                other.open_sheet(("result", position))  # a reopened project calculates each result on first view
                self.wait(other)
                reopened = other.project.runs[position]
                reference = self.reference.get(_identity(reopened))
                if reference is None:
                    continue
                found.add(_identity(reopened))
                for name, frame in reference.items():
                    try:
                        pd.testing.assert_frame_equal(reopened.result.tables[name], frame, obj=name, check_exact=True)
                    except AssertionError as error:
                        self.problem(f"reopened run {position + 1} {name} differs: {error}")
            self.expect(len(found) == len(self.reference), f"{len(found)} of {len(self.reference)} analyses reopened")
            self.note(f"reopened and recalculated in {time.perf_counter() - started:.2f} s, identical sheets "
                      f"({len(other.project.runs)} analyses, Monte Carlo p {self.mc_p!r} again)")
            other.open_sheet(("result", 0))
            other.result_tabs.setCurrentIndex(0)
            self.shot(other, "reopened-model")
            before = other.project.runs[0].result.tables[pf.MODEL_SHEET]["Pseudo-F"].iloc[0]
            other.open_sheet(("data", "fattoriale"))
            other.edit_cell("fattoriale", 5, list(self.adapter.frame().columns).index("Y2"), "9")  # U06, Y2: 4 → 9
            self.wait(other)
            after = other.project.runs[0].result.tables[pf.MODEL_SHEET]["Pseudo-F"].iloc[0]
            self.expect(after != before, "a value changed in the reopened project did not recalculate")
            self.note(f"reopened project, U06 Y2 changed: pseudo-F {float(before)!r} → {float(after)!r}")
        finally:
            other.project.dirty = False
            other.close()
            other.deleteLater()
            self.app.processEvents()

    def report(self):
        screen = self.app.primaryScreen()
        geometry = screen.availableGeometry() if screen else QRect()
        lines = [f"Trama Qt · Factorial PERMANOVA smoke · PySide6 {PYSIDE_VERSION} · platform "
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
    smoke = FactorialPermanovaSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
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
        print("Usage: python -m trama_qt.permanova_factorial_smoke FOLDER [--dark] [--size 1024x768]")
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
    print(f"Factorial PERMANOVA smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
