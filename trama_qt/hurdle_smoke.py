"""Hurdle count regression on the real Qt window:
``python -m trama_qt.hurdle_smoke FOLDER [--dark] [--size 1024x768]``, or from the portable
``Trama.exe --smoke FOLDER --only qt-hurdle-count [--theme dark] [--size 1024x768]``.

Conventions of ``python -m trama_qt --smoke``: the real screen, preferences in a temporary folder, synthetic data
only, English then Italian. In each language the window gets the delivered sheets (Conteggi, Scenari), opens the
command from the Analyze menu, has a recipe without predictors refused in the dialog before any worker starts,
records the five pages, checks Tab, F1 and Enter, fits the NB2 model, draws the graph of each valid scenario row
(no new estimation), switches to Poisson (the hurdle part is reused) and runs the delivered verifier on the window's
own tables and bars. Then: every result page is recorded and the shown cells keep every stored digit; the scenarios
are edited and undone and K changed without a new estimation; a count is edited, undone and redone; the project is
saved and reopened with identical sheets.

Writes into FOLDER: ``<lang>-*.png``; in the first language also ``masse.png/.svg``, ``previsioni.csv``,
``risultato.json`` (the verifier's JSON read from the window) and ``regressione-hurdle.alab``; ``report.txt`` and
``status.txt``. Exit code 0 on PASS, 1 on FAIL.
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

from analisi import hurdle_count as hc  # noqa: E402

from .smoke import LANGUAGES, Smoke  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tests" / "data" / "hurdle_count"
SHEETS = {"Conteggi": "conteggi", "Scenari": "scenari"}
PAGES = ("data", "zero", "count", "prediction", "graph")


def _module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _choose(box, value):
    box.setCurrentIndex(box.findData(value))


def fill(dialog, distribution=hc.NEGBIN):
    """The delivered recipe through the widgets of the hurdle editor."""
    editor = dialog.hurdle
    _choose(editor.count, "Y")
    _choose(editor.exposure, "E")
    for part, chosen in (("zero", ("Z", "Area")), ("count", ("X", "Area"))):
        table = editor.tables[part]
        for row, column in enumerate(table.columns):
            if column not in ("Y", "E"):
                table.item(row, 0).setCheckState(Qt.CheckState.Checked if column in chosen
                                                 else Qt.CheckState.Unchecked)
    for row in range(editor.levels.rowCount()):
        _choose(editor.levels.cellWidget(row, 1), "Nord")
    _choose(editor.distribution, distribution)
    _choose(editor.sheet, "Scenari")
    for row in range(editor.mapping.rowCount()):
        if editor.mapping.item(row, 0).text() == "E":
            _choose(editor.mapping.cellWidget(row, 2), "s_esposizione")
    _choose(editor.labels, "id")
    editor.graph.setChecked(True)
    editor.graph_row.setValue(1)
    editor.graph_k.setValue(5)


class HurdleSmoke(Smoke):
    def __init__(self, folder, dark=False, size=None):
        super().__init__(folder)
        self.dark = dark
        self.size = size
        self.saved = None
        self.reference = None
        self.adapter = _module("hurdle_adapter_smoke", ROOT / "tests" / "hurdle_adapter.py")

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

    def wait(self, window=None, timeout=120):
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
                except Exception as error:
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
        _choose(dialog.hurdle.count, "Y")
        with mock.patch.object(hc, "_fit_zero", side_effect=AssertionError("a fit in the dialog")):
            dialog.accept()
        self.expect(dialog.result is None and self.window.job is None
                    and dialog.error_field == hc.ZERO_PREDICTORS, "a recipe without predictors reached the worker")
        self.shot(dialog, "dialog-no-predictors")
        self.note(f"refused in the dialog: {dialog.banner.text()}")
        fill(dialog)
        self.expect(not dialog.banner.isVisible(), "the correction did not clear the banner")
        for index, name in enumerate(PAGES):
            dialog.tabs.setCurrentIndex(index)
            self.shot(dialog, f"dialog-{name}")
        dialog.tabs.setCurrentIndex(0)
        dialog.hurdle.count.setFocus()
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
        dialog.hurdle.count.setFocus()
        QTest.keyClick(dialog.hurdle.count, Qt.Key.Key_Return)
        self.expect(dialog.result is not None, f"Enter did not run the analysis: {dialog.banner.text()!r}")
        return dialog.result is not None

    def change(self, index, script):
        window = self.window
        window.open_sheet(("result", index))

        def run(dialog):
            script(dialog.hurdle)
            dialog.accept()
            return True
        self.ask(window.change_parameters, run)
        self.wait()
        return window.project.runs[index]

    def fits(self):
        return hc.STATS["zero_fits"], hc.STATS["count_fits"]

    def oracle(self, index):
        """NB2 with the graph of rows 1–3, then Poisson; the verifier reads the window's tables and bars."""
        before = self.fits()
        masses = {}
        run = self.window.project.runs[index]
        for row in (1, 2, 3):
            if row > 1:
                run = self.change(index, lambda editor, row=row: editor.graph_row.setValue(row))
            label = run.result.tables[hc.NEW_PREDICTIONS]["Label"].iloc[row - 1]
            masses[label] = self.adapter.graph_masses(run.result)
            if row == 2:
                self.window.open_sheet(("graph", index))
                self.shot(self.window, "graph-row-2")
        self.expect(self.fits() == before, "a graph row estimated again")
        found = {"nb2": self.adapter.case(run.result, masses)}
        run = self.change(index, lambda editor: _choose(editor.distribution, hc.POISSON))
        self.expect(self.fits() == (before[0], before[1] + 1), "Poisson did not reuse the hurdle part")
        found["poisson"] = self.adapter.case(run.result)
        verifier = _module("hurdle_verifica_smoke", DATA / "verifica.py")
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
        tolerance = json.loads((DATA / "tolleranze.json").read_text(encoding="utf-8"))
        for family in ("nb2", "poisson"):
            try:
                verifier.compare(expected[family], found[family], family, tolerance["assoluta"],
                                 tolerance["relativa"])
            except ValueError as error:
                self.problem(f"verifier: {error}")
        self.change(index, lambda editor: _choose(editor.distribution, hc.NEGBIN))
        self.expect(self.fits() == (before[0], before[1] + 1), "NB2 again was estimated again")
        self.note("graph rows 1–3, Poisson and back to NB2: 0 hurdle fits, 1 count fit; verifier PASS"
                  if not any("verifier" in problem for problem in self.problems) else "verifier FAIL")
        return found

    def digits(self, index, tables):
        """Every stored digit of the coefficients and of the predictions is on screen."""
        window = self.window
        window.open_sheet(("result", index))
        for title in (hc.COUNT_TABLE, hc.NEW_PREDICTIONS):
            window.result_tabs.setCurrentIndex(list(tables).index(title))
            model = window.result_tabs.currentWidget().model()
            frame = tables[title]
            for column, header in enumerate(frame.columns, 1):
                value = frame[header].iloc[1]
                if isinstance(value, str) or not np.isfinite(float(value)):
                    continue
                shown = model.display_text(1, column).replace(",", ".")
                self.expect(shown in (repr(float(value)), str(value), str(int(value)) if float(value).is_integer()
                                      else "") or float(shown) == float(value),
                            f"{title} · {header} shown as {shown!r}, stored {value!r}")

    def without_refit(self, index):
        window = self.window
        with mock.patch.object(hc, "_fit_zero", side_effect=AssertionError("a new fit")) as zero, \
                mock.patch.object(hc, "_fit_count", side_effect=AssertionError("a new fit")) as count:
            window.open_sheet(("data", "Scenari"))
            window.edit_cell("Scenari", 4, 4, "2")
            self.wait()
            status = window.project.runs[index].result.tables[hc.NEW_PREDICTIONS]["Status"].iloc[4]
            self.expect(status == hc.OK, f"the corrected exposure row is {status}")
            window.undo()
            self.wait()
            self.change(index, lambda editor: editor.graph_k.setValue(12))
            columns = window.project.runs[index].result.tables[hc.NEW_PREDICTIONS].columns
            self.expect("P(Y > 12)" in columns, "K did not reach the prediction table")
            self.change(index, lambda editor: editor.graph_k.setValue(5))
            self.expect(not zero.called and not count.called, "a prediction sheet or K change estimated again")
        self.note("scenario edit and undo, K = 12 and back: no new estimation")

    def recalculate(self, index):
        window = self.window
        before_fits = self.fits()
        estimate = lambda: window.project.runs[index].result.tables[hc.COUNT_TABLE]["Estimate"].tolist()  # noqa
        before = estimate()
        window.open_sheet(("data", "Conteggi"))
        row = int(np.flatnonzero(self.adapter.read("conteggi")["Y"].to_numpy() > 0)[0])
        window.edit_cell("Conteggi", row, 1, "9")
        self.wait()
        changed = estimate()
        self.expect(changed != before and self.fits()[1] == before_fits[1] + 1, "a count edit did not refit once")
        window.undo()
        self.wait()
        self.expect(estimate() == before, "undo did not restore the estimates")
        window.undo(redo=True)
        self.wait()
        self.expect(estimate() == changed, "redo did not restore the edited estimates")
        window.undo()
        self.wait()
        self.note(f"count edit, undo, redo: {self.fits()[1] - before_fits[1]} new count fit(s), estimates restored")

    def run_language(self, language):
        from analisi.i18n import set_language
        from . import theme
        from .window import MainWindow
        self.language = language
        set_language(language)
        theme.install_qt_translations(self.app, language)
        first = language == LANGUAGES[0]
        hc._CACHE.clear()
        self.window = window = MainWindow()
        window.error = lambda error: self.problem(f"error shown: {error}")
        available = self.screen_rect(window)
        width, height = self.size or (1600, 1000)
        window.resize(min(width, available.width()), min(height, available.height()))
        window.show()
        theme.keep_on_screen(window)
        self.app.processEvents()
        try:
            window.project.add_tables({title: self.adapter.read(name) for title, name in SHEETS.items()})
            window.project.dirty = False
            window.open_sheet(("data", "Conteggi"))
            started = time.perf_counter()
            self.ask(window.actions["hurdle_count"].trigger, self.first_dialog)
            self.wait()
            run = window.project.runs[-1]
            self.note(f"NB2 hurdle fitted in {time.perf_counter() - started:.2f} s (dialog included)")
            self.expect(run.calculation_error is None and run.result is not None,
                        f"not calculated: {run.calculation_error}")
            index = window.project.runs.index(run)
            candidate = self.oracle(index)
            tables = window.project.runs[index].result.tables
            window.open_sheet(("result", index))
            for position, name in enumerate(tables):
                window.result_tabs.setCurrentIndex(position)
                self.shot(window, f"page-{position + 1}")
                if first and name == hc.NEW_PREDICTIONS:
                    self.save_as(window.export, self.folder / "previsioni.csv")
                    exported = pd.read_csv(self.folder / "previsioni.csv")
                    columns = [column for column in hc.mass_columns(5) if column in exported]
                    self.expect(len(columns) == 7 and np.array_equal(
                        exported[columns].to_numpy(dtype=float)[:3], tables[name][columns].to_numpy(dtype=float)[:3]),
                        "the CSV lost digits of the predictions")
            self.digits(index, tables)
            window.open_sheet(("graph", index))
            self.expect(window.project.runs[index].result.figure is not None, "no graph")
            self.shot(window, "graph")
            if first:
                for suffix in ("png", "svg"):
                    self.save_as(window.export, self.folder / f"masse.{suffix}")
            self.without_refit(index)
            self.recalculate(index)
            if first:
                candidate.update({name: self.adapter.refused(self._refusal(name)) for name in
                                  self.adapter.ERROR_CASES})
                self.refusals_verified(candidate)
                (self.folder / "risultato.json").write_text(json.dumps(candidate, ensure_ascii=False, indent=1),
                                                           encoding="utf-8")
                self.reference = [{name: frame.copy() for name, frame in run_.result.tables.items()}
                                  for run_ in window.project.runs]
                self.saved = self.folder / "regressione-hurdle.alab"
                window.project.save(self.saved)
                self.reopen()
        except Exception:  # noqa: BLE001 - the report must say what broke, then the next language runs.
            self.problem("stopped:\n" + traceback.format_exc())
        finally:
            window.project.dirty = False
            window.close()
            window.deleteLater()
            self.app.processEvents()

    def refusals_verified(self, candidate):
        """The delivered verifier on the refusals read from the dialog banners."""
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
        tolerance = json.loads((DATA / "tolleranze.json").read_text(encoding="utf-8"))
        verifier = _module("hurdle_verifica_refusals", DATA / "verifica.py")
        try:
            for name in self.adapter.ERROR_CASES:
                verifier.compare(expected[name], candidate[name], name, tolerance["assoluta"], tolerance["relativa"])
        except Exception as error:  # noqa: BLE001 - the verifier raises its own report
            self.problem(f"verifier (refusals): {error}")
        else:
            self.note("refusals read from the dialog: verifier PASS ("
                      + ", ".join(f"{name} {candidate[name]['error']}" for name in self.adapter.ERROR_CASES) + ")")

    def _refusal(self, name):
        """The refusal the window shows for a delivered case, read from its dialog banner."""
        window = self.window
        title, = window.project.add_tables({name: self.adapter.read(name)})
        window.open_sheet(("data", title))
        shown = []

        def script(dialog):
            dialog.hurdle.count.setCurrentIndex(dialog.hurdle.count.findData("Y"))
            for part, chosen in (("zero", ("Z", "Area")), ("count", ("X", "Area"))):
                table = dialog.hurdle.tables[part]
                for row, column in enumerate(table.columns):
                    if column not in ("Y", "E"):
                        table.item(row, 0).setCheckState(Qt.CheckState.Checked if column in chosen
                                                         else Qt.CheckState.Unchecked)
            _choose(dialog.hurdle.exposure, "E")
            dialog.accept()
            return True

        def again(dialog):
            shown.append(dialog.banner.text())
            if name == "separazione":
                self.shot(dialog, "refused-separation")
            return False

        steps = [script, again]
        from .analysis_dialog import AnalysisDialog
        execute = AnalysisDialog.exec

        def exec_(dialog):
            step = steps.pop(0)
            QTimer.singleShot(0, lambda: (dialog.done(QDialog.DialogCode.Accepted) if step(dialog) and dialog.result
                                          else dialog.reject()))
            return execute(dialog)

        with mock.patch.object(AnalysisDialog, "exec", exec_):
            window.analyze(hc.METHOD)
            self.wait()
        from analisi.i18n import set_language
        text = shown[0] if shown else ""
        set_language(self.language)
        return text

    def reopen(self):
        from .window import MainWindow
        other = MainWindow()
        other.error = lambda error: self.problem(f"error shown on reopen: {error}")
        other.show()
        try:
            started = time.perf_counter()
            other.open_path(self.saved)
            self.wait(other)
            for index in range(len(self.reference)):
                other.open_sheet(("result", index))
                self.wait(other)
            self.note(f"reopened and recalculated in {time.perf_counter() - started:.2f} s")
            for index, tables in enumerate(self.reference):
                reopened = other.project.runs[index]
                for name, frame in tables.items():
                    try:
                        pd.testing.assert_frame_equal(reopened.result.tables[name], frame, obj=name, check_exact=True)
                    except AssertionError as error:
                        self.problem(f"reopened {name} differs: {error}")
            self.shot(other, "reopened")
            self.note("saved project reopened with identical sheets")
        finally:
            other.project.dirty = False
            other.close()
            other.deleteLater()
            self.app.processEvents()

    def report(self):
        screen = self.app.primaryScreen()
        geometry = screen.availableGeometry() if screen else QRect()
        lines = [f"Trama Qt · Hurdle count regression smoke · PySide6 {PYSIDE_VERSION} · platform "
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
    smoke = HurdleSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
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
        print("Usage: python -m trama_qt.hurdle_smoke FOLDER [--dark] [--size 1024x768]")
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
    print(f"Hurdle count regression smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
