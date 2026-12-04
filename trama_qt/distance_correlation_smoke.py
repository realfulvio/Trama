"""Distance correlation on the real Qt window:
``python -m trama_qt.distance_correlation_smoke FOLDER [--dark] [--size 1024x768]``, or from the portable
``Trama.exe --smoke FOLDER --only qt-distance-correlation [--theme dark] [--size 1024x768]``.

Conventions of ``python -m trama_qt --smoke``: the real screen, preferences in a temporary folder, synthetic data
only, English then Italian. In each language the window gets the four delivered worksheets (non-lineare,
multivariata, negativa, costante) and a synthetic one of 2,000 rows (grande). It opens the command from the Analyze
menu, has two overlapping blocks refused in the dialog before any worker starts, records both pages, checks Tab, F1
and Enter, then runs the five delivered cases through the dialog. The summary and test sheets of each case are
exported from the window as CSV and read back into the verifier's JSON (``risultato-finestra.json``), which the
delivered verifier checks. Then: every result page is recorded and the shown cells keep every stored digit; a z-score
of a constant column is refused on its field; the scatter plot of non-lineare gets a new title and is hidden and
shown again without a new calculation; a cell is edited, excluded, undone and redone; a Monte Carlo test on grande
is cancelled after it started and publishes nothing; the project is saved and reopened with identical sheets.

Writes into FOLDER: ``<lang>-*.png``; in the first language also ``dispersione.png/.svg``, the exported CSV files,
``risultato-finestra.json`` and ``correlazione-distanza.alab``; ``report.txt`` and ``status.txt``. Exit code 0 on
PASS, 1 on FAIL.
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

from analisi import distance_correlation as dc  # noqa: E402

from .smoke import LANGUAGES, Smoke  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tests" / "data" / "distance_correlation"
SHEETS = ("non-lineare", "multivariata", "negativa", "costante")
BIG_ROWS, BIG_PERMUTATIONS = 2_000, 600


def _module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _choose(box, value):
    box.setCurrentIndex(box.findData(value))


def fill(dialog, options):
    """A recipe through the widgets of the editor (blocks ticked in order, choices, typed fields, graph)."""
    editor = dialog.distance_correlation
    if dc.X_VARS in options:
        editor.x.set_values(list(options[dc.X_VARS]))
    if dc.Y_VARS in options:
        editor.y.set_values(list(options[dc.Y_VARS]))
    if dc.ID in options:
        _choose(editor.identifier, options[dc.ID] or "")
    for name, box in editor.combos.items():
        if name in options:
            _choose(box, options[name])
    for name, (_caption, edit) in editor.typed.items():
        if name in options:
            edit.setText(str(options[name]))
    if dc.SHOW_GRAPH in options:
        editor.graph.setChecked(bool(options[dc.SHOW_GRAPH]))


def _identity(run):
    """A saved analysis is found again by its worksheet and its recipe (the order of the runs may change)."""
    return run.title, json.dumps(run.options, sort_keys=True, default=str)


def big_frame():
    rng = np.random.default_rng(20261204)
    x = rng.normal(size=BIG_ROWS)
    return pd.DataFrame({"id": [f"g{row:04d}" for row in range(1, BIG_ROWS + 1)], "X": x,
                         "Y": np.cos(2 * x) + rng.normal(scale=.5, size=BIG_ROWS)})


class DistanceCorrelationSmoke(Smoke):
    def __init__(self, folder, dark=False, size=None):
        super().__init__(folder)
        self.dark = dark
        self.size = size
        self.saved = None
        self.reference = None
        self.adapter = _module("distance_correlation_adapter_smoke", ROOT / "tests" / "distance_correlation_adapter.py")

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

    def wait(self, window=None, timeout=180):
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
        self.expect(proposal[dc.X_VARS] == ["X1"] and proposal[dc.Y_VARS] == ["X2"] and proposal[dc.ID] == "id",
                    f"the dialog proposed {proposal}")
        fill(dialog, {dc.X_VARS: ["X1", "X2"], dc.Y_VARS: ["Y1", "X2"]})
        with mock.patch.object(dc, "estimate", side_effect=AssertionError("a calculation in the dialog")):
            dialog.accept()
        self.expect(dialog.result is None and self.window.job is None and dialog.error_field == dc.Y_VARS,
                    "overlapping blocks reached the worker")
        self.shot(dialog, "dialog-overlap")
        self.note(f"refused in the dialog: {dialog.banner.text()}")
        fill(dialog, self.adapter.recipe("multivariata-originale"))
        self.expect(not dialog.banner.isVisible(), "the correction did not clear the banner")
        self.shot(dialog, "dialog-variables")
        dialog.tabs.setCurrentIndex(1)
        self.shot(dialog, "dialog-test")
        fill(dialog, {dc.TEST: dc.MONTE_CARLO})
        self.shot(dialog, "dialog-monte-carlo")
        fill(dialog, {dc.TEST: dc.EXACT})
        dialog.tabs.setCurrentIndex(0)
        dialog.distance_correlation.identifier.setFocus()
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
        dialog.distance_correlation.identifier.setFocus()
        QTest.keyClick(dialog.distance_correlation.identifier, Qt.Key.Key_Return)
        self.expect(dialog.result is not None, f"Enter did not run the analysis: {dialog.banner.text()!r}")
        return dialog.result is not None

    def analyse(self, sheet, options):
        window = self.window
        window.open_sheet(("data", sheet))

        def script(dialog):
            fill(dialog, options)
            dialog.accept()
            return True

        self.ask(window.actions["distance_correlation"].trigger, script)
        self.wait()
        run = window.project.runs[-1]
        self.expect(run.calculation_error is None and run.result is not None,
                    f"{sheet} not calculated: {run.calculation_error}")
        return window.project.runs.index(run)

    def exported(self, index, case):
        """The summary and test sheets exported from the window as CSV, read back as frames."""
        window = self.window
        window.open_sheet(("result", index))
        tables = window.project.runs[index].result.tables
        frames = {}
        for title, stem in ((dc.SUMMARY, "sintesi"), (dc.TEST_SHEET, "test")):
            if title not in tables:
                continue
            window.result_tabs.setCurrentIndex(list(tables).index(title))
            path = self.folder / f"{case}-{stem}.csv"
            self.save_as(window.export, path)
            frames[title] = pd.read_csv(path, dtype=object, keep_default_na=False)
        return frames

    def digits(self, index):
        """The shown cells of the summary and of the test keep every stored digit."""
        window = self.window
        window.open_sheet(("result", index))
        tables = window.project.runs[index].result.tables
        for title in (dc.SUMMARY, dc.TEST_SHEET):
            if title not in tables:
                continue
            window.result_tabs.setCurrentIndex(list(tables).index(title))
            model = window.result_tabs.currentWidget().model()
            frame = tables[title]
            for column, header in enumerate(frame.columns, 1):
                value = frame[header].iloc[0]
                if isinstance(value, str) or not np.isfinite(float(value)):
                    continue
                shown = model.display_text(0, column).replace(".", "").replace(",", ".") \
                    if self.language == "it" and float(value).is_integer() and abs(float(value)) >= 1000 \
                    else model.display_text(0, column).replace(",", ".")
                self.expect(shown in (repr(float(value)), str(int(value)) if float(value).is_integer() else "")
                            or float(shown) == float(value), f"{title} · {header} shown as {shown!r}, stored {value!r}")

    def cases(self, first):
        found = {}
        indices = {}
        for case, (sheet, *_rest) in self.adapter.CASES.items():
            if case == "multivariata-originale":
                index = 0
            else:
                options = self.adapter.recipe(case, self.window.project.tables[sheet])
                options[dc.SHOW_GRAPH] = case == "non-lineare"  # the univariate case keeps its scatter plot
                index = self.analyse(sheet, options)
            indices[case] = index
            tables = self.window.project.runs[index].result.tables
            frames = self.exported(index, case) if first else tables
            found[case] = self.adapter.case(frames)
            self.digits(index)
        if first:
            path = self.folder / "risultato-finestra.json"
            path.write_text(json.dumps(found, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            verifier = _module("distance_correlation_verifica_smoke", DATA / "verifica.py")
            expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
            tolerance = json.loads((DATA / "tolleranze.json").read_text(encoding="utf-8"))
            errors = []
            verifier.compare(found, expected, "$", tolerance["assoluta"], tolerance["relativa"], errors)
            self.expect(not errors, "verifier on the exported tables: " + "; ".join(errors[:5]))
            self.note("verifier on the CSV exported from the window: " + ("PASS" if not errors else "FAIL"))
        return indices

    def zscore_refused(self):
        window = self.window
        window.open_sheet(("data", "costante"))

        def script(dialog):
            fill(dialog, {dc.X_VARS: ["X"], dc.Y_VARS: ["Y"], dc.SCALE: dc.ZSCORES})
            with mock.patch.object(dc, "estimate", side_effect=AssertionError("a calculation in the dialog")):
                dialog.accept()
            self.expect(dialog.result is None and dialog.error_field == dc.X_VARS,
                        f"a constant column was standardized: {dialog.banner.text()!r}")
            self.shot(dialog, "dialog-constant-z")
            self.note(f"z-score refused: {dialog.banner.text()}")
            return False

        self.ask(window.actions["distance_correlation"].trigger, script)

    def graph_only(self, index):
        """A new title and hiding/showing the scatter plot redraw it without a new estimate or test."""
        window = self.window
        run = window.project.runs[index]
        before = {name: frame.copy() for name, frame in run.result.tables.items()}
        with mock.patch.object(dc, "estimate", side_effect=AssertionError("a new estimate")) as estimate, \
                mock.patch.object(dc, "permutation_test", side_effect=AssertionError("a new test")) as test:
            window.open_sheet(("graph", index))
            window.project.apply_format(run, {**(run.style or {}), "title": "Dipendenza $x$"})
            window.show_sheet("graph", index)
            self.app.processEvents()
            self.expect(run.result.figure.axes[0].get_title() == "Dipendenza $x$", "title not applied")
            self.shot(window, "graph-title")
            for show in (False, True):
                window.open_sheet(("result", index))

                def script(dialog, show=show):
                    fill(dialog, {dc.SHOW_GRAPH: show})
                    dialog.accept()
                    return True
                self.ask(window.change_parameters, script)
                self.wait()
                figure = window.project.runs[index].result.figure
                self.expect((figure is not None) == show, f"Scatter plot {show} gave figure {figure}")
            self.expect(not estimate.called and not test.called, "a graph-only change calculated again")
        for name, frame in before.items():
            pd.testing.assert_frame_equal(window.project.runs[index].result.tables[name], frame, check_exact=True)
        self.note("graph title, scatter plot off and on: no new estimate or test, sheets unchanged")

    def recalculate(self, index):
        window = self.window
        n = lambda: int(window.project.runs[index].result.tables[dc.SUMMARY]["N"].iloc[0])  # noqa: E731
        window.open_sheet(("data", "multivariata"))
        window.edit_cell("multivariata", 7, 2, "15")  # m8, X2: the row becomes complete
        self.wait()
        self.expect(n() == 8 and dc.OMITTED_SHEET not in window.project.runs[index].result.tables,
                    "completing m8 did not add the row")
        window.open_sheet(("data", "multivariata"))
        window.sheet.setCurrentIndex(window.sheet.model().index(1, 3))  # m2, Y1
        window.toggle_exclusion()
        self.wait()
        omitted = window.project.runs[index].result.tables.get(dc.OMITTED_SHEET)
        self.expect(omitted is not None and omitted["Source row"].tolist() == [2]
                    and omitted["Reason"].tolist() == ["Y1: excluded"], "an excluded Y1 did not omit m2")
        window.undo()
        self.wait()
        self.expect(n() == 8, "undo did not restore m2")
        window.undo(redo=True)
        self.wait()
        self.expect(n() == 7, "redo did not exclude m2 again")
        window.undo()
        self.wait()
        window.undo()
        self.wait()
        found = self.adapter.case(window.project.runs[index].result.tables)
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))["multivariata-originale"]
        self.expect(abs(found["dcor"] - expected["dcor"]) < 1e-12 and found["n"] == 7,
                    f"after undo the analysis is not as before: {found}")
        self.note("edit, exclusion, undo and redo recalculated the analysis; back to the delivered values")

    def cancel(self):
        window = self.window
        window.open_sheet(("data", "grande"))
        options = {dc.X_VARS: ["X"], dc.Y_VARS: ["Y"], dc.ID: "id", dc.TEST: dc.MONTE_CARLO,
                   dc.PERMUTATIONS: BIG_PERMUTATIONS, dc.SEED: 7, dc.SHOW_GRAPH: False}
        runs = len(window.project.runs)

        def script(dialog):
            fill(dialog, options)
            dialog.accept()
            return True

        self.ask(window.actions["distance_correlation"].trigger, script)
        self.expect(window.job is not None, "the Monte Carlo test did not start")
        end = time.monotonic() + .6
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
        self.note(f"Monte Carlo test on {BIG_ROWS:,} rows cancelled after 0.6 s; stopped in {stopped:.2f} s, "
                  "nothing published")

    def run_language(self, language):
        from analisi.i18n import set_language
        from . import theme
        from .window import MainWindow
        self.language = language
        set_language(language)
        theme.install_qt_translations(self.app, language)
        theme.apply(self.app, dark=self.dark)
        first = language == LANGUAGES[0]
        dc._CACHE.clear()
        self.window = window = MainWindow()
        window.error = lambda error: self.problem(f"error shown: {error}")
        available = self.screen_rect(window)
        width, height = self.size or (1600, 1000)
        window.resize(min(width, available.width()), min(height, available.height()))
        window.show()
        theme.keep_on_screen(window)
        self.app.processEvents()
        try:
            window.project.add_tables({**{name: self.adapter.frame(name) for name in SHEETS}, "grande": big_frame()})
            window.project.dirty = False
            window.open_sheet(("data", "multivariata"))
            started = time.perf_counter()
            self.ask(window.actions["distance_correlation"].trigger, self.first_dialog)
            self.wait()
            run = window.project.runs[-1]
            self.note(f"multivariata, exact test over 5,040 permutations: {time.perf_counter() - started:.2f} s "
                      "(dialog included)")
            self.expect(run.calculation_error is None and run.result is not None,
                        f"not calculated: {run.calculation_error}")
            indices = self.cases(first)
            index = indices["multivariata-originale"]
            tables = window.project.runs[index].result.tables
            self.expect(list(tables) == [dc.SUMMARY, dc.TEST_SHEET, dc.VARIABLES_SHEET, dc.OMITTED_SHEET,
                                         dc.SETTINGS_SHEET], f"sheets {list(tables)}")
            window.open_sheet(("result", index))
            for position, _name in enumerate(tables):
                window.result_tabs.setCurrentIndex(position)
                self.shot(window, f"page-{position + 1}")
            graph = indices["non-lineare"]
            window.open_sheet(("graph", graph))
            self.expect(window.project.runs[graph].result.figure is not None, "no scatter plot for non-lineare")
            self.shot(window, "graph")
            if first:
                for suffix in ("png", "svg"):
                    self.save_as(window.export, self.folder / f"dispersione.{suffix}")
                svg = (self.folder / "dispersione.svg").read_text(encoding="utf-8")
                self.expect("<path" in svg and "<image" not in svg, "the SVG is not fully vector")
            window.open_sheet(("result", indices["negativa"]))
            self.shot(window, "negativa")
            window.open_sheet(("result", indices["costante"]))
            self.shot(window, "costante")
            self.zscore_refused()
            self.graph_only(graph)
            if first:
                self.reference = {_identity(run_): {name: frame.copy() for name, frame in run_.result.tables.items()}
                                  for run_ in window.project.runs if run_.result is not None}
            self.recalculate(index)
            self.cancel()
            if first:
                self.saved = self.folder / "correlazione-distanza.alab"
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
        dc._CACHE.clear()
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
            self.expect(found == len(self.reference), f"{found} of {len(self.reference)} analyses reopened")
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
        lines = [f"Trama Qt · Distance correlation smoke · PySide6 {PYSIDE_VERSION} · platform "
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
    smoke = DistanceCorrelationSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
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
        print("Usage: python -m trama_qt.distance_correlation_smoke FOLDER [--dark] [--size 1024x768]")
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
    print(f"Distance correlation smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
