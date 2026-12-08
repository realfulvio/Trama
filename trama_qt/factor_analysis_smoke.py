"""Exploratory factor analysis on the real Qt window:
``python -m trama_qt.factor_analysis_smoke FOLDER [--dark] [--size 1024x768]``, or from the portable
``Trama.exe --smoke FOLDER --only qt-factor-analysis [--theme dark] [--size 1024x768]``.

Conventions of ``python -m trama_qt --smoke``: the real screen, preferences in a temporary folder, synthetic data
only, English then Italian. In each language it writes the delivered project ``esempio-iniziale.alab`` (worksheets
``due-fattori``, ``un-fattore`` with two incomplete rows, ``singolare`` with a duplicated column) into FOLDER, opens
it, picks the analysis in the catalog of Analyze, records both pages of the dialog, runs two factors with Varimax and
with no rotation and one factor, checks every sheet against the delivered oracle through the acceptance adapter, has
the singular worksheet refused in the dialog before any fit with the project unchanged, opens, restyles and exports
the scree plot without a new fit, edits a cell and excludes a row (one new fit each), undoes and redoes from the
cache, saves and reopens the project in a new window (identical sheets, no new fit).

Writes into FOLDER: ``<lang>-*.png``; in the first language also ``scree.png/.svg/.pdf``, the CSV export of every
sheet of each case under ``esportati/<case>/``, ``candidato-finestra.json`` (sheets of the window),
``candidato-esportato.json`` (exported CSV files) and ``analisi-fattoriale.alab``; ``report.txt`` and ``status.txt``.
Exit code 0 on PASS, 1 on FAIL.
"""
import importlib.util
import json
import math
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
from PySide6.QtCore import QRect, Qt  # noqa: E402
from PySide6.QtWidgets import QCheckBox, QDialog, QFileDialog, QLineEdit, QListWidget  # noqa: E402

from analisi import factor_analysis as efa  # noqa: E402

from .smoke import LANGUAGES, Smoke  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tests" / "data" / "factor_analysis"
SHEETS = ("due-fattori", "un-fattore", "singolare")
CASES = (("due-fattori-varimax", "due-fattori", 2, efa.VARIMAX),
         ("due-fattori-nessuna", "due-fattori", 2, efa.NO_ROTATION),
         ("un-fattore", "un-fattore", 1, efa.NO_ROTATION))


def _cell(value):
    if isinstance(value, float) and math.isnan(value):
        return None
    return value.item() if isinstance(value, np.generic) else value


def project():
    """The delivered CSV files as a Trama project: id as text, every other column numeric."""
    tables = []
    for name in SHEETS:
        frame = pd.read_csv(DATA / f"{name}.csv")
        tables.append({"title": name, "columns": [str(column) for column in frame.columns],
                       "kinds": ["text"] + ["numeric"] * (frame.shape[1] - 1),
                       "rows": [[_cell(value) for value in row] for row in frame.itertuples(index=False)],
                       "formulas": [], "analyses": [], "excluded": [], "table_format": "multivariable",
                       "graph_styles": {}})
    return {"version": 2, "tables": tables, "layouts": []}


def fill(dialog, values):
    for name, value in values.items():
        _kind, control = dialog.controls[name]
        if isinstance(control, QCheckBox):
            control.setChecked(bool(value))
        elif isinstance(control, QLineEdit):
            control.setText(str(value))
        elif isinstance(control, QListWidget):
            wanted = set(value)
            for row in range(control.count()):
                item = control.item(row)
                item.setCheckState(Qt.CheckState.Checked if item.text() in wanted else Qt.CheckState.Unchecked)
        else:
            control.setCurrentIndex(control.findData(value if value is not None else ""))


def _adapter():
    if str(ROOT / "tests") not in sys.path:
        sys.path.insert(0, str(ROOT / "tests"))
    import factor_analysis_adapter
    return factor_analysis_adapter


def verify(path):
    """Run the delivered verifier on ``path``: (passed, output)."""
    spec = importlib.util.spec_from_file_location("factor_verifica_smoke", DATA / "verifica.py")
    verifier = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(verifier)
    expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
    actual = json.loads(Path(path).read_text(encoding="utf-8"))
    tolerances = json.loads((DATA / "tolleranze.json").read_text(encoding="utf-8"))
    errors = []
    verifier.compare(actual, expected, "$", tolerances["assoluta"], tolerances["relativa"], errors)
    if errors:
        return False, "FAIL\n" + "\n".join(sorted(errors)[:30])
    return True, f"PASS: {len(expected)} casi"


class FactorSmoke(Smoke):
    def __init__(self, folder, dark=False, size=None):
        super().__init__(folder)
        self.dark = dark
        self.size = size
        self.saved = None
        self.reference = None
        self.project = self.folder / "esempio-iniziale.alab"
        self.project.write_text(json.dumps(project(), ensure_ascii=False), encoding="utf-8")

    def note(self, text):
        self.notes.append(f"[{self.language}] {text}")

    def shot(self, widget, name):
        from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
        from PySide6.QtWidgets import QApplication
        for canvas in widget.findChildren(FigureCanvasQTAgg):
            if canvas.isVisible():
                canvas.draw()
        focus = QApplication.focusWidget()
        if focus is not None and widget is self.window:
            focus.clearFocus()
        end = time.monotonic() + .25
        while time.monotonic() < end:
            self.app.processEvents()
            time.sleep(.01)
        super().shot(widget, name)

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
        path.parent.mkdir(parents=True, exist_ok=True)
        with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), "")):
            command()
        self.expect(path.exists() and path.stat().st_size > 0, f"{path.name} was not written")

    def pick(self, dialog):
        from .labels import method_label
        dialog.query.setText(method_label(efa.METHOD))
        items = [dialog.methods.topLevelItem(group).child(row)
                 for group in range(dialog.methods.topLevelItemCount())
                 for row in range(dialog.methods.topLevelItem(group).childCount())]
        dialog._picked(next(item for item in items if item.data(0, Qt.ItemDataRole.UserRole) == efa.METHOD))

    def first_dialog(self, dialog):
        from PySide6.QtTest import QTest
        self.pick(dialog)
        proposal = dialog.options()
        expected = {efa.VARIABLES: ["X1", "X2", "X3", "X4", "X5", "X6"], efa.ID: "id", efa.FACTORS: 2,
                    efa.ROTATION: efa.VARIMAX, efa.POWER: 4, efa.TOLERANCE: 1e-05, efa.SCORES: False,
                    efa.SHOW_GRAPH: True, efa.PARALLEL: False, efa.SIMULATIONS: 499, efa.PERCENTILE: 95,
                    efa.SEED: 0}
        self.expect(proposal == expected, f"the dialog proposed {proposal}")
        self.shot(dialog, "dialog-variables")
        dialog.tabs.setCurrentIndex(1)
        fill(dialog, {efa.FACTORS: "4"})
        dialog.accept()
        self.expect(dialog.result is None and dialog.error_field == efa.FACTORS, "4 factors of 6 variables accepted")
        self.shot(dialog, "dialog-not-identified")
        self.note(f"refused in the dialog: {dialog.banner.text()}")
        fill(dialog, {efa.FACTORS: "2", efa.SCORES: True})
        self.expect(not dialog.banner.isVisible(), "the banner stayed after the correction")
        fill(dialog, {efa.ROTATION: efa.NO_ROTATION})
        self.expect(efa.TOLERANCE in dialog.hidden, "the tolerance shows without Varimax")
        fill(dialog, {efa.ROTATION: efa.VARIMAX})
        self.expect(efa.TOLERANCE not in dialog.hidden, "the tolerance is hidden with Varimax")
        self.shot(dialog, "dialog-model")
        focus = dialog.focusWidget()
        QTest.keyClick(dialog, Qt.Key.Key_Tab)
        self.expect(dialog.focusWidget() is not focus, "Tab did not move the focus")
        QTest.keyClick(dialog.controls[efa.FACTORS][1], Qt.Key.Key_Return)  # Return confirms (default button)
        self.expect(dialog.result is not None, f"Return did not confirm: {dialog.banner.text()!r}")
        return True

    def analysis(self, sheet, factors, rotation):
        window = self.window
        window.open_sheet(("data", sheet))

        def script(dialog):
            self.pick(dialog)
            fill(dialog, {efa.ID: "id", efa.FACTORS: factors, efa.ROTATION: rotation, efa.SCORES: True})
            dialog.accept()
            return True

        self.ask(window.actions["analyze"].trigger, script)
        self.wait()
        run = window.project.runs[-1]
        self.expect(run.calculation_error is None, f"{sheet} not calculated: {run.calculation_error}")
        return run

    def singular(self):
        """A duplicated column is refused in the dialog, before any fit, and the project does not change."""
        window = self.window
        window.open_sheet(("data", "singolare"))
        runs, tables, fits = len(window.project.runs), list(window.project.tables), efa.STATS["fits"]
        refused = []

        def script(dialog):
            self.pick(dialog)
            with mock.patch.object(efa, "fit", side_effect=AssertionError("a fit in the dialog")):
                dialog.accept()
            refused.append(dialog.banner.text())
            self.expect(dialog.result is None and dialog.error_field == efa.VARIABLES,
                        "the singular worksheet was accepted")
            self.shot(dialog, "dialog-singular")
            return False

        self.ask(window.actions["analyze"].trigger, script)
        self.wait()
        self.expect(len(window.project.runs) == runs and list(window.project.tables) == tables
                    and efa.STATS["fits"] == fits, "the singular worksheet changed the project or fitted")
        code = _adapter().error_code(refused[0]) if refused else None
        self.expect(code == "rango_insufficiente", f"the refusal reads {refused}")
        self.note(f"singolare refused before the fit: {refused[0] if refused else '?'}")
        return {"stato": code}

    def export_tables(self, index, name):
        """Every sheet of a run to CSV through the window's Export; returns the folder."""
        window = self.window
        run = window.project.runs[index]
        folder = self.folder / "esportati" / name
        window.open_sheet(("result", index))
        for position, title in enumerate(run.result.tables):
            window.result_tabs.setCurrentIndex(position)
            self.save_as(window.export, folder / f"{title}.csv")
        return folder

    def graph_only(self, index):
        """Opening, restyling and exporting the scree plot use the stored eigenvalues: no fit."""
        window = self.window
        run = window.project.runs[index]
        fits = efa.STATS["fits"]
        started = time.perf_counter()
        window.open_sheet(("graph", index))
        self.app.processEvents()
        self.note(f"scree plot opened in {time.perf_counter() - started:.3f} s")
        figure = window.project.runs[index].result.figure
        self.expect(figure is not None, "no scree plot")
        line = next((line for line in figure.axes[0].lines if line.get_gid() == efa.GID_EIGEN), None)
        eigen = run.result.tables[efa.EIGENVALUES]["Eigenvalue"].to_numpy(dtype=float)
        self.expect(line is not None and np.array_equal(np.asarray(line.get_ydata(), dtype=float), eigen),
                    "the scree plot does not draw the eigenvalues of the result")
        self.shot(window, "scree")
        window.project.apply_format(run, {**(run.style or {}), "title": "Scree $x$"})
        window.show_sheet("graph", index)
        self.app.processEvents()
        self.expect(run.result.figure.axes[0].get_title() == "Scree $x$", "title not applied")
        self.shot(window, "scree-title")
        if self.language == LANGUAGES[0]:
            for suffix in ("png", "svg", "pdf"):
                self.save_as(window.export, self.folder / f"scree.{suffix}")
            svg = (self.folder / "scree.svg").read_text(encoding="utf-8")
            self.expect("<path" in svg and "<image" not in svg and efa.GID_EIGEN in svg, "the SVG is not vector")
        self.expect(efa.STATS["fits"] == fits, "opening, restyling or exporting the graph fitted again")

    def recalculate(self, index):
        """Edit a cell and exclude a row of un-fattore: one fit each; undo and redo come from the cache."""
        window = self.window
        loadings = lambda: window.project.runs[index].result.tables[efa.LOADINGS]["Factor 1"].tolist()  # noqa: E731
        fit_row = lambda: window.project.runs[index].result.tables[efa.FIT].iloc[0]  # noqa: E731
        before, fits = loadings(), efa.STATS["fits"]
        window.open_sheet(("data", "un-fattore"))
        window.edit_cell("un-fattore", 1, 1, "0.5")  # r002, X1: the row becomes complete
        self.wait()
        self.expect(int(fit_row()["Rows used"]) == 124 and int(fit_row()["Rows omitted"]) == 1,
                    f"completing r002 did not add the row: {fit_row().to_dict()}")
        self.expect(efa.STATS["fits"] == fits + 1, "the edit did not fit exactly once")
        window.open_sheet(("data", "un-fattore"))
        model = window.sheet.model()
        window.sheet.setCurrentIndex(model.index(4, 1))
        window.sheet.selectRow(4)  # r005: the whole row
        window.toggle_exclusion()
        self.wait()
        omitted = window.project.runs[index].result.tables.get(efa.OMITTED_SHEET)
        self.expect(omitted is not None and 5 in omitted["Source row"].tolist()
                    and "base:5" in omitted["Row identity"].tolist(), "excluding r005 did not omit it")
        self.expect(int(fit_row()["Rows used"]) == 123, f"rows used after the exclusion: {fit_row()['Rows used']}")
        self.expect(efa.STATS["fits"] == fits + 2, "the exclusion did not fit exactly once")
        window.undo()
        self.wait()
        self.expect(int(fit_row()["Rows used"]) == 124, "undo did not restore r005")
        window.undo(redo=True)
        self.wait()
        self.expect(int(fit_row()["Rows used"]) == 123, "redo did not exclude r005 again")
        window.undo()
        self.wait()
        window.undo()
        self.wait()
        self.expect(loadings() == before, "after undo the loadings are not those of the delivered data")
        self.expect(efa.STATS["fits"] == fits + 2, "undo or redo fitted again instead of using the cache")
        self.note("edit and row exclusion: one fit each; undo and redo from the cache; back to the delivered data")

    def run_language(self, language):
        from analisi.i18n import set_language
        from . import theme
        from .window import MainWindow
        self.language = language
        set_language(language)
        theme.install_qt_translations(self.app, language)
        first = language == LANGUAGES[0]
        efa.clear_cache()
        self.window = window = MainWindow()
        window.error = lambda error: self.problem(f"error shown: {error}")
        available = self.screen_rect(window)
        width, height = self.size or (1600, 1000)
        window.resize(min(width, available.width()), min(height, available.height()))
        window.show()
        theme.keep_on_screen(window)
        self.app.processEvents()
        adapter = _adapter()
        try:
            window.open_path(self.project)
            self.wait()
            window.open_sheet(("data", "due-fattori"))
            started = time.perf_counter()
            self.ask(window.actions["analyze"].trigger, self.first_dialog)
            self.wait()
            self.note(f"first calculation: {time.perf_counter() - started:.2f} s")
            runs = {CASES[0][0]: window.project.runs[-1]}
            for name, sheet, factors, rotation in CASES[1:]:
                runs[name] = self.analysis(sheet, factors, rotation)
            candidate = {name: adapter.case(run.result.tables) for name, run in runs.items()}
            candidate["singolare"] = self.singular()
            path = self.folder / f"candidato-finestra-{language}.json"
            path.write_text(json.dumps(candidate, indent=1), encoding="utf-8")
            passed, output = verify(path)
            self.expect(passed, f"verifier on the window sheets: {output}")
            self.note(f"verifier on the sheets of the window: {output}")
            index = window.project.runs.index(runs[CASES[0][0]])
            window.open_sheet(("result", index))
            tables = runs[CASES[0][0]].result.tables
            for position, title in enumerate(tables):
                window.result_tabs.setCurrentIndex(position)
                self.shot(window, f"page-{position + 1:02d}")
                if title == efa.LOADINGS:
                    model = window.result_tabs.currentWidget().model()
                    value = float(tables[title]["Factor 1"].iloc[0])
                    self.expect(model.display_text(0, 1) == repr(value),
                                f"the loading shows {model.display_text(0, 1)!r} for {value!r}")
            if first:
                exported = {}
                for name, run in runs.items():
                    folder = self.export_tables(window.project.runs.index(run), name)
                    exported[name] = adapter.case(adapter.exported(folder))
                exported["singolare"] = candidate["singolare"]
                path = self.folder / "candidato-esportato.json"
                path.write_text(json.dumps(exported, indent=1), encoding="utf-8")
                passed, output = verify(path)
                self.expect(passed, f"verifier on the exported CSV files: {output}")
                self.note(f"verifier on the exported CSV files: {output}")
            self.graph_only(index)
            self.recalculate(window.project.runs.index(runs["un-fattore"]))
            if first:
                self.reference = [{name: frame.copy() for name, frame in run_.result.tables.items()}
                                  for run_ in window.project.runs]
                self.saved = self.folder / "analisi-fattoriale.alab"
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
        fits = efa.STATS["fits"]
        try:
            started = time.perf_counter()
            other.open_path(self.saved)
            self.wait(other)
            for position, reference in enumerate(self.reference):
                other.open_sheet(("result", position))  # a reopened project calculates each result on first view
                self.wait(other)
                reopened = other.project.runs[position]
                for name, frame in reference.items():
                    try:
                        pd.testing.assert_frame_equal(reopened.result.tables[name], frame, obj=name, check_exact=True)
                    except (AssertionError, KeyError) as error:
                        self.problem(f"reopened run {position + 1} {name} differs: {error}")
            other.open_sheet(("graph", 0))
            self.wait(other)
            self.note(f"reopened with {len(self.reference)} analyses in {time.perf_counter() - started:.2f} s, "
                      f"fits during the reopening: {efa.STATS['fits'] - fits}")
            self.expect(efa.STATS["fits"] == fits, "reopening with a valid cache fitted again")
            self.shot(other, "reopened-scree")
            other.open_sheet(("result", 0))
            other.result_tabs.setCurrentIndex(0)
            self.shot(other, "reopened-loadings")
        finally:
            other.project.dirty = False
            other.close()
            other.deleteLater()
            self.app.processEvents()

    def report(self):
        screen = self.app.primaryScreen()
        geometry = screen.availableGeometry() if screen else QRect()
        lines = [f"Trama Qt · Exploratory factor analysis smoke · PySide6 {PYSIDE_VERSION} · platform "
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
    smoke = FactorSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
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
        print("Usage: python -m trama_qt.factor_analysis_smoke FOLDER [--dark] [--size 1024x768]")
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
    print(f"Exploratory factor analysis smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
