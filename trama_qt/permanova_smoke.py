"""PERMANOVA on the real Qt window:
``python -m trama_qt.permanova_smoke FOLDER [--dark] [--size 1024x768]``, or from the portable
``Trama.exe --smoke FOLDER --only qt-permanova [--theme dark] [--size 1024x768]``.

Conventions of ``python -m trama_qt --smoke``: the real screen, preferences in a temporary folder, synthetic data
only, English then Italian. In each language the window gets the delivered worksheet (blocchi), the synthetic
tre-gruppi and a synthetic worksheet of 50,000 × 6 (grande). It opens the command from the Analyze menu, has a block
equal to the factor refused in the dialog before any worker starts, records both pages, checks Tab, F1 and Enter, then
runs the six reference cases through the dialog. The summary and table sheets of each case are exported from the
window as CSV and compared with the delivered ``atteso.json`` and the vegan reference (relative 1e-10), and the
values are written to ``risultato-finestra.json``. Then: every result page is recorded and the shown cells keep every
stored digit; Bray–Curtis with a negative value and the standardized distance with a constant response are refused
on their fields; a Monte Carlo p is repeated with the same seed and input; a cell is edited, excluded, undone and
redone; a Monte Carlo test on grande is cancelled after it started and publishes nothing; the project is saved and
reopened with identical sheets, and a value changed in the reopened project recalculates the analysis.

Writes into FOLDER: ``<lang>-*.png``; in the first language also the exported CSV files, ``risultato-finestra.json``
and ``permanova.alab``; ``report.txt`` and ``status.txt``. Exit code 0 on PASS, 1 on FAIL.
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

os.environ.setdefault("MPLBACKEND", "QtAgg")  # before pyplot can be imported anywhere

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from PySide6 import __version__ as PYSIDE_VERSION  # noqa: E402
from PySide6.QtCore import QRect, Qt, QTimer  # noqa: E402
from PySide6.QtWidgets import QDialog, QFileDialog  # noqa: E402

from analisi import permanova as pm  # noqa: E402

from .smoke import LANGUAGES, Smoke  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tests" / "data" / "permanova"
BIG_ROWS, BIG_PERMUTATIONS = 50_000, 999


def _module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _choose(box, value):
    box.setCurrentIndex(box.findData(value))


def fill(dialog, options):
    """A recipe through the widgets of the editor (responses ticked in order, columns, choices, typed fields)."""
    editor = dialog.permanova
    if pm.RESPONSES in options:
        editor.responses.set_values(list(options[pm.RESPONSES]))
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
    rng = np.random.default_rng(20261208)
    values = rng.normal(size=(BIG_ROWS, 6))
    labels = np.tile(["a", "b", "c"], BIG_ROWS // 3 + 1)[:BIG_ROWS]
    values[:, 0] += (labels == "b") * .05
    return pd.DataFrame({"Gruppo": labels, **{f"R{k + 1}": values[:, k] for k in range(6)}})


class PermanovaSmoke(Smoke):
    def __init__(self, folder, dark=False, size=None):
        super().__init__(folder)
        self.dark = dark
        self.size = size
        self.saved = None
        self.reference = None
        self.mc_p = None
        self.adapter = _module("permanova_adapter_smoke", ROOT / "tests" / "permanova_adapter.py")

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

    def first_dialog(self, dialog):
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication
        from .shortcuts_dialog import ShortcutsDialog
        proposal = dialog.options()
        self.expect(proposal[pm.RESPONSES] == ["X", "Y"] and proposal[pm.FACTOR] == "Gruppo"
                    and proposal.get(pm.ID) == "ID" and pm.BLOCK not in proposal, f"the dialog proposed {proposal}")
        fill(dialog, {pm.BLOCK: "Gruppo"})
        with mock.patch.object(pm, "calculate", side_effect=AssertionError("a calculation in the dialog")):
            dialog.accept()
        self.expect(dialog.result is None and self.window.job is None and dialog.error_field == pm.BLOCK,
                    "a block equal to the factor reached the worker")
        self.shot(dialog, "dialog-refused")
        self.note(f"refused in the dialog: {dialog.banner.text()}")
        fill(dialog, self.adapter.recipe("blocchi-euclidea-blocchi"))
        self.expect(not dialog.banner.isVisible(), "the correction did not clear the banner")
        self.expect(dialog.permanova.plan.isVisible() and "8" in dialog.permanova.plan.text(),
                    f"plan: {dialog.permanova.plan.text()!r}")
        self.shot(dialog, "dialog-data")
        dialog.tabs.setCurrentIndex(1)
        fill(dialog, {pm.P_VALUE: pm.AUTOMATIC})
        self.shot(dialog, "dialog-options")
        fill(dialog, {pm.P_VALUE: pm.EXACT})
        self.expect(dialog.permanova.typed[pm.PERMUTATIONS][1].isHidden(), "Permutations shown for Exact")
        self.shot(dialog, "dialog-exact")
        dialog.tabs.setCurrentIndex(0)
        dialog.permanova.columns[pm.FACTOR].setFocus()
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
        dialog.permanova.columns[pm.FACTOR].setFocus()
        QTest.keyClick(dialog.permanova.columns[pm.FACTOR], Qt.Key.Key_Return)
        self.expect(dialog.result is not None, f"Enter did not run the analysis: {dialog.banner.text()!r}")
        return dialog.result is not None

    def analyse(self, sheet, options):
        window = self.window
        window.open_sheet(("data", sheet))

        def script(dialog):
            fill(dialog, options)
            dialog.accept()
            return True

        self.ask(window.actions["permanova"].trigger, script)
        self.wait()
        run = window.project.runs[-1]
        self.expect(run.calculation_error is None and run.result is not None,
                    f"{sheet} not calculated: {run.calculation_error}")
        return len(window.project.runs) - 1

    def exported(self, index, case):
        """The summary and table sheets exported from the window as CSV, read back as frames."""
        window = self.window
        window.open_sheet(("result", index))
        tables = window.project.runs[index].result.tables
        frames = {}
        for title, stem in ((pm.SUMMARY, "sintesi"), (pm.TABLE, "tabella")):
            window.result_tabs.setCurrentIndex(list(tables).index(title))
            path = self.folder / f"{case}-{stem}.csv"
            self.save_as(window.export, path)
            frames[title] = pd.read_csv(path, dtype=object, keep_default_na=False)
        return frames

    def digits(self, index):
        """The shown cells of the summary and of the table keep every stored digit."""
        window = self.window
        window.open_sheet(("result", index))
        tables = window.project.runs[index].result.tables
        for title in (pm.SUMMARY, pm.TABLE):
            window.result_tabs.setCurrentIndex(list(tables).index(title))
            model = window.result_tabs.currentWidget().model()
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

    def cases(self, first):
        found, indices = {}, {}
        reference = self.adapter.expected()
        for case, (sheet, *_rest) in self.adapter.CASES.items():
            if case == "blocchi-euclidea-blocchi":
                index = 0
            else:
                options = self.adapter.recipe(case, self.window.project.tables[sheet])
                index = self.analyse(sheet, options)
            indices[case] = index
            tables = self.window.project.runs[index].result.tables
            frames = self.exported(index, case) if first else tables
            found[case] = self.adapter.case(frames)
            for key in (case, case + "@atteso"):
                if key in reference:
                    worst = self.adapter.differences(found[case], reference[key])
                    self.expect(worst and max(worst.values()) <= self.adapter.TOLERANCE, f"{key}: {worst}")
            self.digits(index)
        if first:
            path = self.folder / "risultato-finestra.json"
            path.write_text(json.dumps(found, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            self.note("6 cases exported from the window as CSV: within 1e-10 of atteso.json and vegan 2.6.4")
        return indices

    def refusals(self):
        window = self.window
        for sheet, options, field, name in (
                ("negativi", {**self.adapter.recipe("blocchi-bray-blocchi"), pm.ID: None}, pm.DISTANCE,
                 "bray-negative"),
                ("costante", {pm.RESPONSES: ["X", "Z"], pm.FACTOR: "Gruppo", pm.DISTANCE: pm.STANDARDIZED},
                 pm.RESPONSES, "standardized-constant")):
            window.open_sheet(("data", sheet))

            def script(dialog, options=options, field=field, name=name):
                fill(dialog, options)
                with mock.patch.object(pm, "calculate", side_effect=AssertionError("a calculation in the dialog")):
                    dialog.accept()
                self.expect(dialog.result is None and dialog.error_field == field,
                            f"{name} not refused on {field}: {dialog.banner.text()!r}")
                self.shot(dialog, f"dialog-{name}")
                self.note(f"refused: {dialog.banner.text()}")
                return False

            self.ask(window.actions["permanova"].trigger, script)

    def monte_carlo(self):
        """The same seed and input give the same Monte Carlo p."""
        options = {**self.adapter.recipe("tre-gruppi-euclidea-blocchi"), pm.P_VALUE: pm.MONTE_CARLO,
                   pm.PERMUTATIONS: 1999, pm.SEED: 20261208}
        first = self.analyse("tre-gruppi", options)
        second = self.analyse("tre-gruppi", options)
        runs = self.window.project.runs
        values = [runs[i].result.tables[pm.SUMMARY][["p", "Extreme permutations"]].iloc[0].tolist()
                  for i in (first, second)]
        self.expect(values[0] == values[1], f"Monte Carlo p differs with the same seed: {values}")
        self.mc_p = values[0][0]
        self.note(f"Monte Carlo B = 1999, seed 20261208, twice: p = {values[0][0]!r} both times")
        return first

    def recalculate(self, index):
        window = self.window
        summary = lambda: window.project.runs[index].result.tables[pm.SUMMARY].iloc[0]  # noqa: E731
        before = summary()["Pseudo-F"]
        window.open_sheet(("data", "blocchi"))
        window.edit_cell("blocchi", 0, 3, "2")  # r1, X: 1 → 2
        self.wait()
        self.expect(summary()["Pseudo-F"] != before, "editing r1 did not recalculate")
        window.open_sheet(("data", "blocchi"))
        window.sheet.setCurrentIndex(window.sheet.model().index(1, 4))  # r2, Y
        window.toggle_exclusion()
        self.wait()
        omitted = window.project.runs[index].result.tables.get(pm.OMITTED_SHEET)
        self.expect(omitted is not None and omitted["Source row"].tolist() == [2]
                    and omitted["Reason"].tolist() == ["Y: excluded"], "an excluded Y did not omit r2")
        window.undo()
        self.wait()
        self.expect(int(summary()["N"]) == 6, "undo did not restore r2")
        window.undo(redo=True)
        self.wait()
        self.expect(int(summary()["N"]) == 5, "redo did not exclude r2 again")
        window.undo()
        self.wait()
        window.undo()
        self.wait()
        self.expect(summary()["Pseudo-F"] == before, "after undo the analysis is not as before")
        self.note("edit, exclusion, undo and redo recalculated the analysis; back to the delivered values")

    def cancel(self):
        window = self.window
        window.open_sheet(("data", "grande"))
        options = {pm.RESPONSES: [f"R{k}" for k in range(1, 7)], pm.FACTOR: "Gruppo", pm.P_VALUE: pm.MONTE_CARLO,
                   pm.PERMUTATIONS: BIG_PERMUTATIONS, pm.SEED: 7}
        runs = len(window.project.runs)

        def script(dialog):
            fill(dialog, options)
            dialog.accept()
            return True

        self.ask(window.actions["permanova"].trigger, script)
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
        self.note(f"Monte Carlo test on {BIG_ROWS:,} × 6 rows (B = {BIG_PERMUTATIONS}) cancelled after 0.4 s; "
                  f"stopped in {stopped:.2f} s, nothing published")

    def run_language(self, language):
        from analisi.i18n import set_language
        from . import theme
        from .window import MainWindow
        self.language = language
        set_language(language)
        theme.install_qt_translations(self.app, language)
        theme.apply(self.app, dark=self.dark)
        first = language == LANGUAGES[0]
        pm._DISTANCES.clear()
        self.window = window = MainWindow()
        window.error = lambda error: self.problem(f"error shown: {error}")
        available = self.screen_rect(window)
        width, height = self.size or (1600, 1000)
        window.resize(min(width, available.width()), min(height, available.height()))
        window.show()
        theme.keep_on_screen(window)
        self.app.processEvents()
        try:
            blocchi = self.adapter.frame("blocchi")
            window.project.add_tables({
                "blocchi": blocchi, "tre-gruppi": self.adapter.frame("tre-gruppi"),
                "negativi": blocchi.assign(Y=blocchi["Y"] - 5), "costante": blocchi.assign(Z=3.0),
                "grande": big_frame()})
            window.project.dirty = False
            window.open_sheet(("data", "blocchi"))
            started = time.perf_counter()
            self.ask(window.actions["permanova"].trigger, self.first_dialog)
            self.wait()
            run = window.project.runs[-1]
            self.note(f"blocchi, exact test over 8 assignments: {time.perf_counter() - started:.2f} s "
                      "(dialog included)")
            self.expect(run.calculation_error is None and run.result is not None,
                        f"not calculated: {run.calculation_error}")
            indices = self.cases(first)
            index = indices["blocchi-euclidea-blocchi"]
            tables = window.project.runs[index].result.tables
            self.expect(list(tables) == [pm.SUMMARY, pm.TABLE, pm.GROUPS_SHEET, pm.BLOCKS_SHEET, pm.SETTINGS_SHEET],
                        f"sheets {list(tables)}")
            window.open_sheet(("result", index))
            for position, _name in enumerate(tables):
                window.result_tabs.setCurrentIndex(position)
                self.shot(window, f"page-{position + 1}")
            window.open_sheet(("result", indices["tre-gruppi-bray-blocchi"]))
            self.shot(window, "bray")
            self.refusals()
            mc = self.monte_carlo()
            window.open_sheet(("result", mc))
            self.shot(window, "monte-carlo")
            if first:
                self.reference = {_identity(run_): {name: frame.copy() for name, frame in run_.result.tables.items()}
                                  for run_ in window.project.runs if run_.result is not None}
            self.recalculate(index)
            self.cancel()
            if first:
                self.saved = self.folder / "permanova.alab"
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
        pm._DISTANCES.clear()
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
            for position, reopened in enumerate(other.project.runs):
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
            self.shot(other, "reopened-summary")
            before = other.project.runs[0].result.tables[pm.SUMMARY]["Pseudo-F"].iloc[0]
            other.open_sheet(("data", "blocchi"))
            other.edit_cell("blocchi", 5, 4, "9")  # r6, Y: 6 → 9
            self.wait(other)
            after = other.project.runs[0].result.tables[pm.SUMMARY]["Pseudo-F"].iloc[0]
            self.expect(after != before, "a value changed in the reopened project did not recalculate")
            self.note(f"reopened project, r6 Y changed: pseudo-F {float(before)!r} → {float(after)!r}")
        finally:
            other.project.dirty = False
            other.close()
            other.deleteLater()
            self.app.processEvents()

    def report(self):
        screen = self.app.primaryScreen()
        geometry = screen.availableGeometry() if screen else QRect()
        lines = [f"Trama Qt · PERMANOVA smoke · PySide6 {PYSIDE_VERSION} · platform {self.app.platformName()} · "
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
    smoke = PermanovaSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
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
        print("Usage: python -m trama_qt.permanova_smoke FOLDER [--dark] [--size 1024x768]")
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
    print(f"PERMANOVA smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
