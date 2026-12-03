"""Quantile regression on the real Qt window:
``python -m trama_qt.quantile_smoke FOLDER [--dark] [--size 1024x768]``, or from the portable
``Trama.exe --smoke FOLDER --only qt-quantile-regression [--theme dark] [--size 1024x768]``.

Conventions of ``python -m trama_qt --smoke``: the real screen, preferences in a temporary folder, synthetic data
only, English then Italian. In each language the window gets the delivered cases as worksheets (numerica, categorica,
Previsioni, collineare), picks the analysis in the catalog of Analyze, has duplicated quantiles refused on the Model
page before any worker starts, records the five pages of the dialog (Tab, F1 and Enter are tried), fits the three
cases, has the collinear recipe refused, and runs the delivered verifier on the window's own results. The categorica
recipe also asks for bootstrap intervals (199 replicates) and the graph with the band between the quantiles. Then:
every result page is recorded and the coefficients are checked to show every stored digit; the graph is shown, its
title changed, the band switched off, the prediction sheet edited and undone, all without a new fit or a new
bootstrap; an estimation cell is edited (one fit per quantile), undone and redone; the project is saved and reopened
with identical sheets.

Writes into FOLDER: ``<lang>-*.png``; in the first language also ``quantili.png/.svg``, ``coefficienti.csv``,
``candidato.json`` (the verifier's JSON read from the window) and ``regressione-quantile.alab``; ``report.txt`` and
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

import pandas as pd  # noqa: E402
from PySide6 import __version__ as PYSIDE_VERSION  # noqa: E402
from PySide6.QtCore import QRect, Qt, QTimer  # noqa: E402
from PySide6.QtWidgets import QDialog, QFileDialog  # noqa: E402

from analisi import quantile_regression as qr  # noqa: E402

from .smoke import LANGUAGES, Smoke  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tests" / "data" / "quantile_regression"
SHEETS = {"numerica": "numerica", "categorica": "categorica", "Previsioni": "previsioni", "collineare": "collineare"}
CASES = ("numerica", "categorica", "sola_intercetta")
EXTRA = {qr.BOOTSTRAP: True, qr.REPLICATES: 199, qr.GRAPH: True, qr.GRAPH_PREDICTOR: "X", qr.GRAPH_BAND: True}


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _adapter():
    return _load("quantile_adapter_smoke", ROOT / "tests" / "quantile_adapter.py")


def _verifier():
    return _load("quantile_verifica_smoke", DATA / "verifica.py")


def recipe(adapter, case):
    options = adapter.recipe(case)
    return {**options, **EXTRA} if case == "categorica" else options


def fill(dialog, options):
    """Write ``options`` through the widgets of the Quantile regression editor."""
    editor = dialog.quantile

    def choose(box, value):
        box.setCurrentIndex(box.findData(value))

    choose(editor.response, options[qr.RESPONSE])
    for row, name in enumerate(editor.predictors.columns):
        if name != options[qr.RESPONSE]:
            editor.predictors.item(row, 0).setCheckState(
                Qt.CheckState.Checked if name in options[qr.PREDICTORS] else Qt.CheckState.Unchecked)
    editor.intercept.setChecked(bool(options.get(qr.INTERCEPT_ONLY)))
    choose(editor.labels, options.get(qr.ROW_LABELS) or "")
    editor.quantiles.setText("; ".join(qr.tau_text(value) for value in options[qr.QUANTILES]))
    for name, value in (options.get(qr.BASE_LEVELS) or {}).items():
        for row in range(editor.levels.rowCount()):
            if editor.levels.item(row, 0).text() == name:
                choose(editor.levels.cellWidget(row, 1), value)
    if options.get(qr.PREDICT_SHEET):
        choose(editor.sheet, options[qr.PREDICT_SHEET])
        for name, column in options[qr.PREDICT_COLUMNS].items():
            for row in range(editor.mapping.rowCount()):
                if editor.mapping.item(row, 0).text() == name:
                    choose(editor.mapping.cellWidget(row, 2), column)
        if options.get(qr.PREDICT_LABELS):
            choose(editor.predict_labels, options[qr.PREDICT_LABELS])
    editor.bootstrap.setChecked(bool(options.get(qr.BOOTSTRAP)))
    if options.get(qr.BOOTSTRAP):
        editor.replicates.setText(str(options[qr.REPLICATES]))
    if options.get(qr.GRAPH):
        editor.graph.setChecked(True)
        choose(editor.graph_predictor, options[qr.GRAPH_PREDICTOR])
        editor.band.setChecked(bool(options.get(qr.GRAPH_BAND)))


class QuantileSmoke(Smoke):
    def __init__(self, folder, dark=False, size=None):
        super().__init__(folder)
        self.dark = dark
        self.size = size
        self.saved = None
        self.reference = None
        self.adapter = _adapter()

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

    def wait(self, window=None, timeout=300):
        window = window or self.window
        end = time.monotonic() + timeout
        while window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(.02)
        self.app.processEvents()
        self.expect(window.job is None, "a calculation is still running")

    def ask(self, command, script, wait=False):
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
            if wait:   # a refusal of the worker opens the dialog again while the calculation ends
                self.wait()
        self.expect(seen, "the analysis dialog did not open")
        return seen

    def save_as(self, command, path):
        with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), "")):
            command()
        self.expect(path.exists() and path.stat().st_size > 0, f"{path.name} was not written")

    def pick(self, dialog):
        from .labels import method_label
        dialog.query.setText(method_label(qr.METHOD))
        items = [dialog.methods.topLevelItem(group).child(row)
                 for group in range(dialog.methods.topLevelItemCount())
                 for row in range(dialog.methods.topLevelItem(group).childCount())]
        dialog._picked(next(item for item in items if item.data(0, Qt.ItemDataRole.UserRole) == qr.METHOD))

    def dialog_script(self, case, record=False):
        options = recipe(self.adapter, case)

        def script(dialog):
            from PySide6.QtTest import QTest
            self.pick(dialog)
            fill(dialog, options)
            if record:
                dialog.quantile.quantiles.setText("0.35; 0.35")
                with mock.patch.object(qr, "_solve_dual", side_effect=AssertionError("a fit in the dialog")):
                    dialog.accept()
                self.expect(dialog.result is None and self.window.job is None and dialog.error_field == qr.QUANTILES
                            and dialog.tabs.currentIndex() == 1, "duplicated quantiles reached the worker")
                self.shot(dialog, "dialog-duplicated-quantiles")
                self.note(f"refused in the dialog: {dialog.banner.text()}")
                fill(dialog, options)
                self.expect(not dialog.banner.isVisible(), "the correction did not clear the banner")
                for index, name in enumerate(("data", "model", "intervals", "prediction", "graph")):
                    dialog.tabs.setCurrentIndex(index)
                    self.shot(dialog, f"dialog-{name}")
                dialog.tabs.setCurrentIndex(0)
                dialog.quantile.response.setFocus()
                focus = dialog.focusWidget()
                QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_Tab)
                self.expect(dialog.focusWidget() is not focus, "Tab did not move the focus")
                self.expect(dialog.run_button.isDefault(), "Run is not the default button")
                from PySide6.QtWidgets import QApplication
                from .shortcuts_dialog import ShortcutsDialog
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
                dialog.quantile.quantiles.setFocus()
                QTest.keyClick(dialog.quantile.quantiles, Qt.Key.Key_Return)
                self.expect(dialog.result is not None, "Enter did not run the analysis")
                if dialog.result is not None:
                    return True
            dialog.accept()
            self.expect(dialog.result is not None, f"the dialog was refused: {dialog.banner.text()!r}")
            return True
        return script

    def collinear(self):
        """The collinear recipe is refused in the dialog; the banner is the verifier's status."""
        window = self.window
        window.open_sheet(("data", "collineare"))
        runs = len(window.project.runs)
        banners = []
        options = recipe(self.adapter, "collineare")

        def refused(dialog):
            banners.append((dialog.banner.text(), dialog.error_field))
            self.shot(dialog, "dialog-collinear")
            return False

        def first(dialog):
            self.pick(dialog)
            fill(dialog, options)
            dialog.accept()
            if dialog.result is None:   # refused in the dialog
                return refused(dialog)
            return True                 # refused by the worker: the dialog opens again with the message

        scripts = [first, refused]
        self.ask(window.actions["quantile_regression"].trigger, lambda dialog: scripts.pop(0)(dialog), wait=True)
        self.expect(len(window.project.runs) == runs, "the collinear recipe created a result")
        self.expect(banners and banners[0][1] == qr.PREDICTORS, f"collinear refusal: {banners}")
        if banners:
            self.note(f"collinear: {banners[0][0]}")
        return banners[0][0] if banners else ""

    def verify(self, results):
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
        tolerance = json.loads((DATA / "tolleranze.json").read_text(encoding="utf-8"))
        actual = self.adapter.cases(results)
        verifier = _verifier()
        try:
            for case in sorted(expected.keys() | actual.keys()):
                if case not in expected or case not in actual:
                    raise ValueError(f"missing or unexpected case {case}")
                limits = tolerance.get(case, tolerance["default"])
                verifier.compare(expected[case], actual[case], case, limits["abs"], limits["rel"])
            self.note(f"verifier on the window's tables: PASS {len(expected)} cases")
        except ValueError as error:
            self.problem(f"verifier: {error}")
        return actual

    def digits(self, index, tables):
        """Every stored digit of the coefficients is on screen."""
        window = self.window
        window.open_sheet(("result", index))
        window.result_tabs.setCurrentIndex(list(tables).index(qr.COEFFICIENTS))
        model = window.result_tabs.currentWidget().model()
        frame = tables[qr.COEFFICIENTS]
        for column, header in enumerate(frame.columns, 1):
            for row in range(len(frame)):
                value = frame[header].iloc[row]
                if isinstance(value, str) or pd.isna(value):
                    continue
                shown = model.display_text(row, column)
                try:
                    same = float(shown.replace(",", ".")) == float(value)
                except ValueError:
                    same = False
                self.expect(same, f"{header} row {row} shown as {shown!r}, stored {value!r}")

    def without_refit(self, index):
        """Graph title and band, prediction sheet edit and undo: no new fit and no new bootstrap."""
        window = self.window
        run = window.project.runs[index]
        before = run.result.tables[qr.COEFFICIENTS].copy()
        counts = dict(qr.STATS)
        with mock.patch.object(qr, "_solve_dual", side_effect=AssertionError("a new fit")) as solve:
            window.open_sheet(("graph", index))
            window.project.apply_format(run, {**(run.style or {}), "title": "Quantili $x$"})
            window.show_sheet("graph", index)
            self.app.processEvents()
            self.expect(run.result.figure.axes[0].get_title() == "Quantili $x$", "title not applied")
            window.open_sheet(("data", "Previsioni"))
            window.edit_cell("Previsioni", 2, 2, "B")
            self.wait()
            status = window.project.runs[index].result.tables[qr.PREDICTIONS]["Status"].iloc[2]
            self.expect(status == qr.OK, f"the corrected prediction row is {status}")
            window.undo()
            self.wait()

            def band_off(dialog):
                dialog.quantile.band.setChecked(False)
                dialog.accept()
                return True

            window.open_sheet(("result", index))
            self.ask(window.change_parameters, band_off)
            self.wait()
            figure = window.project.runs[index].result.figure
            gids = [str(artist.get_gid()) for axis in figure.axes for artist in axis.collections]
            self.expect(qr.BAND_GID not in gids, "the band is still drawn")
            self.expect(not solve.called, "a graph, prediction or band change refitted")
        self.expect(qr.STATS == counts, f"work counters changed: {counts} -> {qr.STATS}")
        pd.testing.assert_frame_equal(window.project.runs[index].result.tables[qr.COEFFICIENTS], before,
                                      check_exact=True)
        self.note("graph title, band off, prediction sheet edit and undo: no new fit, no new bootstrap")

    def recalculate(self, index):
        window = self.window
        fits = qr.STATS["fits"]
        quantiles = len(window.project.runs[index].options[qr.QUANTILES])
        estimate = lambda: window.project.runs[index].result.tables[qr.COEFFICIENTS]["Estimate"].tolist()  # noqa
        before = estimate()
        window.open_sheet(("data", "categorica"))
        window.edit_cell("categorica", 0, 3, "40")
        self.wait()
        changed = estimate()
        self.expect(changed != before and qr.STATS["fits"] == fits + quantiles,
                    f"an estimation edit fitted {qr.STATS['fits'] - fits} times for {quantiles} quantiles")
        window.undo()
        self.wait()
        self.expect(estimate() == before, "undo did not restore the estimates")
        window.undo(redo=True)
        self.wait()
        self.expect(estimate() == changed, "redo did not restore the edited estimates")
        window.undo()
        self.wait()
        self.note(f"estimation edit, undo, redo: {qr.STATS['fits'] - fits} new fit(s) for {quantiles} quantiles, "
                  "estimates restored")

    def run_language(self, language):
        from analisi.i18n import set_language
        from . import theme
        from .window import MainWindow
        self.language = language
        set_language(language)
        theme.install_qt_translations(self.app, language)
        first = language == LANGUAGES[0]
        qr._CACHE.clear()
        qr._BOOT_CACHE.clear()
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
            results, index = {}, None
            for case in CASES:
                window.open_sheet(("data", self.adapter.sheet_of(case)))
                started = time.perf_counter()
                self.ask(window.actions["quantile_regression"].trigger,
                         self.dialog_script(case, record=case == "categorica"))
                self.wait()
                run = window.project.runs[-1]
                self.note(f"{case}: calculated in {time.perf_counter() - started:.2f} s")
                self.expect(run.calculation_error is None and run.result is not None,
                            f"{case} not calculated: {run.calculation_error}")
                results[case] = run.result
                if case == "categorica":
                    index = window.project.runs.index(run)
            results["collineare"] = self.collinear()
            candidate = self.verify(results)
            tables = window.project.runs[index].result.tables
            self.expect(list(tables) == [qr.COEFFICIENTS, qr.MODEL_FIT, qr.FITTED, qr.PREDICTOR_TABLE,
                                         qr.BOOTSTRAP_TABLE, qr.MAPPING, qr.PREDICTIONS, qr.GRAPH_PROFILE, qr.GRAPH_DATA,
                                         qr.NOTES], f"sheets {list(tables)}")
            boot = tables[qr.BOOTSTRAP_TABLE].set_index("Item")["Value"]
            self.note("bootstrap: " + ", ".join(f"{item} {value}" for item, value in boot.items()))
            window.open_sheet(("result", index))
            for position, name in enumerate(tables):
                window.result_tabs.setCurrentIndex(position)
                self.shot(window, f"page-{position + 1}")
                if first and name == qr.COEFFICIENTS:
                    self.save_as(window.export, self.folder / "coefficienti.csv")
                    exported = pd.read_csv(self.folder / "coefficienti.csv")
                    self.expect(exported["Estimate"].tolist() == tables[name]["Estimate"].tolist(),
                                "the CSV lost digits of the coefficients")
            self.digits(index, tables)
            window.open_sheet(("graph", index))
            self.expect(window.project.runs[index].result.figure is not None, "no graph")
            self.shot(window, "graph")
            if first:
                for suffix in ("png", "svg"):
                    self.save_as(window.export, self.folder / f"quantili.{suffix}")
            self.without_refit(index)
            self.recalculate(index)
            if first:
                (self.folder / "candidato.json").write_text(json.dumps(candidate, ensure_ascii=False, indent=1),
                                                            encoding="utf-8")
                self.reference = [(run_.title, dict(run_.options),
                                   {name: frame.copy() for name, frame in run_.result.tables.items()})
                                  for run_ in window.project.runs]
                self.saved = self.folder / "regressione-quantile.alab"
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
            for title, options, tables in self.reference:
                matches = [run for run in other.project.runs if run.title == title and run.options == options]
                if not self.expect(len(matches) == 1, f"reopened: {len(matches)} results for {title} {options}"):
                    continue
                reopened = matches[0]
                if not self.expect(list(reopened.result.tables) == list(tables), f"reopened sheets of {title}"):
                    continue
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
        lines = [f"Trama Qt · Quantile regression smoke · PySide6 {PYSIDE_VERSION} · platform "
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
    smoke = QuantileSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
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
        print("Usage: python -m trama_qt.quantile_smoke FOLDER [--dark] [--size 1024x768]")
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
    print(f"Quantile regression smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
