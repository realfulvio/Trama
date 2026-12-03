"""Time-dependent ROC on the real Qt window:
``python -m trama_qt.time_roc_smoke FOLDER [--dark] [--size 1024x768]``, or from the portable
``Trama.exe --smoke FOLDER --only qt-time-roc [--theme dark] [--size 1024x768]``.

Conventions of ``python -m trama_qt --smoke``: the real screen, preferences in a temporary folder, synthetic data
only, English then Italian. In each language it writes the delivered project ``esempio-iniziale.alab`` (worksheet
``dati``: the 9 subjects of the packet with codes 1/0; worksheet ``coorte``: 300 subjects with text codes
morte / censura) into FOLDER, opens it, picks the analysis in the catalog of Analyze, has a recipe without horizons
refused in the dialog before any worker starts, estimates the horizons 0; 3,5; 5; 8 with the linked AUC graph, records
the dialog, every result page and both graphs, checks the sheets against the packet (``atteso.json``), changes the
graph format and hides and shows the ROC graph without a new estimate, estimates the opposite direction, excludes a
score, undoes and redoes, edits a time, runs a percentile bootstrap on ``coorte`` (two runs with the same seed agree),
cancels a long bootstrap with the project unchanged, saves and reopens the project.

Writes into FOLDER: ``<lang>-*.png``; in the first language also ``roc.png/.svg/.pdf``, ``coordinate.csv``,
``candidato.json`` (the schema of ``atteso.json``, read from the sheets of the window) and
``roc-dipendente-dal-tempo.alab``; ``report.txt`` and ``status.txt``. Exit code 0 on PASS, 1 on FAIL.
"""
import json
import math
import os
from pathlib import Path
import runpy
import sys
import tempfile
import time
import traceback
from unittest import mock

os.environ.setdefault("MPLBACKEND", "QtAgg")  # before pyplot can be imported anywhere

import pandas as pd  # noqa: E402
from PySide6 import __version__ as PYSIDE_VERSION  # noqa: E402
from PySide6.QtCore import QRect, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog  # noqa: E402

from analisi import time_roc as troc  # noqa: E402
from analisi import time_roc_auc_plot as auc_plot  # noqa: E402

from .smoke import LANGUAGES, Smoke  # noqa: E402

DATA = Path(__file__).resolve().parent.parent / "tests" / "data" / "time_roc"
RECIPE = {troc.TIME: "Tempo", troc.STATUS: "Evento", troc.EVENT: "1", troc.CENSOR: "0", troc.SCORE: "Punteggio",
          troc.DIRECTION: troc.HIGHER, troc.ID: "ID", troc.HORIZONS: ["0", "3,5", "5", "8"]}
BOOTSTRAP = {troc.TIME: "Tempo", troc.STATUS: "Evento", troc.EVENT: "morte", troc.CENSOR: "censura",
             troc.SCORE: "Punteggio", troc.ID: "ID", troc.HORIZONS: ["0,25", "2,75", "6,25"], troc.BOOTSTRAP: True,
             troc.REPLICATES: "199", troc.SEED: "20261203"}


def fill(dialog, values):
    """Set recipe values through the widgets of the time-dependent ROC editor."""
    editor = dialog.time_roc
    boxes = {troc.TIME: editor.time, troc.STATUS: editor.status, troc.SCORE: editor.score,
             troc.DIRECTION: editor.direction, troc.ID: editor.subject}
    lines = {troc.EVENT: editor.event, troc.CENSOR: editor.censor, troc.REPLICATES: editor.replicates,
             troc.SEED: editor.seed, troc.LEVEL: editor.level}
    checks = {troc.BOOTSTRAP: editor.bootstrap, troc.SHOW_GRAPH: editor.graph, troc.LINKED_AUC: editor.linked}
    for name, value in values.items():
        if name in boxes:
            boxes[name].setCurrentIndex(boxes[name].findData(value))
        elif name in lines:
            lines[name].setText(str(value))
        elif name in checks:
            checks[name].setChecked(bool(value))
        elif name == troc.HORIZONS:
            editor.horizons.setText("; ".join(str(item) for item in value))
        else:  # pragma: no cover - a smoke typo
            raise KeyError(name)


def candidate(sheets):
    """The items of ``atteso.json`` (horizon, counts, G, weight sums, AUC, ROC points) read from the result sheets."""
    summary, coordinates = sheets[troc.SUMMARY], sheets[troc.COORDINATES]
    items = []
    for _, row in summary.iterrows():
        horizon = float(row["Time"])
        points = coordinates[coordinates["Time"] == row["Time"]]
        items.append({
            "horizon": int(horizon) if horizon.is_integer() else horizon,
            "cases": int(row["Cases"]), "controls": int(row["Controls"]), "censored": int(row["Censored by time"]),
            "G": float(row["G(t)"]), "case_weight_sum": float(row["Case weight sum"]),
            "control_weight_sum": float(row["Control weight sum"]),
            "auc": None if math.isnan(row["AUC"]) else float(row["AUC"]),
            "roc": [{"threshold": None if math.isnan(point.Cutoff) else float(point.Cutoff),
                     "fpr": float(point.FPR), "tpr": float(point.TPR)} for point in points.itertuples()]})
    return items


def artists(figure):
    """ROC points read back from the drawn curves of the graph: {gid: [(fpr, tpr), ...]}."""
    return {line.get_gid(): list(zip(map(float, line.get_xdata()), map(float, line.get_ydata())))
            for line in figure.axes[0].lines if str(line.get_gid()).startswith("time-roc-curve-")}


def expected():
    return json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))


def verify(path):
    """The packet verifier on a candidate file: (passed, output)."""
    # The frozen application's executable cannot launch a standalone Python script.
    compare = runpy.run_path(str(DATA / "verifica.py"))["compare"]
    try:
        compare(expected(), json.loads(path.read_text(encoding="utf-8-sig")))
    except (OSError, ValueError, TypeError) as error:
        return False, f"FAIL — {error}"
    return True, "PASS"


class TimeRocSmoke(Smoke):
    def __init__(self, folder, dark=False, size=None):
        super().__init__(folder)
        self.dark = dark
        self.size = size
        self.saved = None
        self.reference = None
        self.project = self.folder / "esempio-iniziale.alab"
        self.project.write_bytes((DATA / "esempio-iniziale.alab").read_bytes())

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
        with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), "")):
            command()
        self.expect(path.exists() and path.stat().st_size > 0, f"{path.name} was not written")

    def pick(self, dialog):
        from .labels import method_label
        dialog.query.setText(method_label(troc.METHOD))
        items = [dialog.methods.topLevelItem(group).child(row)
                 for group in range(dialog.methods.topLevelItemCount())
                 for row in range(dialog.methods.topLevelItem(group).childCount())]
        dialog._picked(next(item for item in items if item.data(0, Qt.ItemDataRole.UserRole) == troc.METHOD))

    def first_dialog(self):
        def script(dialog):
            from PySide6.QtTest import QTest
            self.pick(dialog)
            proposal = dialog.options()
            self.expect(proposal[troc.TIME] == "Tempo" and proposal[troc.STATUS] == "Evento"
                        and proposal[troc.SCORE] == "Punteggio" and proposal[troc.ID] == "ID"
                        and (proposal[troc.EVENT], proposal[troc.CENSOR]) == ("1", "0"),
                        f"the dialog proposed {proposal}")
            with mock.patch.object(troc, "_horizons", side_effect=AssertionError("an estimate in the dialog")):
                dialog.accept()
            self.expect(dialog.result is None and self.window.job is None and dialog.error_field == troc.HORIZONS,
                        "a recipe without horizons reached the worker")
            self.shot(dialog, "dialog-no-horizons")
            self.note(f"refused in the dialog: {dialog.banner.text()}")
            fill(dialog, RECIPE)
            self.expect(not dialog.banner.isVisible(), "the correction did not clear the banner")
            dialog.tabs.setCurrentIndex(0)
            self.shot(dialog, "dialog-data")
            focus = dialog.focusWidget()
            QTest.keyClick(dialog, Qt.Key.Key_Tab)
            self.expect(dialog.focusWidget() is not focus, "Tab did not move the focus")
            dialog.tabs.setCurrentIndex(1)
            self.shot(dialog, "dialog-horizons")
            dialog.tabs.setCurrentIndex(2)
            self.shot(dialog, "dialog-bootstrap")
            dialog.tabs.setCurrentIndex(1)
            dialog.time_roc.horizons.setFocus()
            QTest.keyClick(dialog.time_roc.horizons, Qt.Key.Key_Return)  # Return confirms
            self.expect(dialog.result is not None, f"Return did not confirm: {dialog.banner.text()!r}")
            return True
        return script

    def check_sheets(self, sheets, key="high"):
        reference = expected()[key]
        got = candidate(sheets)
        if key == "low":
            got = [item for item in got if item["horizon"] == 5]
        path = self.folder / f"verifica-{self.language}-{key}.json"
        full = {"high": got if key == "high" else expected()["high"], "low": got if key == "low" else expected()["low"]}
        path.write_text(json.dumps(full), encoding="utf-8")
        passed, output = verify(path)
        path.unlink()
        self.expect(passed, f"packet verifier on the {key} sheets: {output}")
        self.expect(len(got) == len(reference), f"{key}: {len(got)} horizons")
        self.expect(list(sheets) == [troc.SUMMARY, troc.COORDINATES, troc.DATA_USED, troc.SETTINGS_SHEET],
                    f"sheets {list(sheets)}")

    def check_digits(self, window, sheets):
        """Every digit of the AUC and of the coordinates on screen and in Copy."""
        from PySide6.QtWidgets import QApplication as App
        window.result_tabs.setCurrentIndex(0)
        view = window.result_tabs.currentWidget()
        model = view.model()
        frame = sheets[troc.SUMMARY]
        column = list(frame.columns).index("AUC") + 1
        shown = model.display_text(1, column)
        self.expect(shown.replace(",", ".") == repr(float(frame["AUC"].iloc[1])), f"AUC shown as {shown!r}")
        view.setCurrentIndex(model.index(1, column))
        view.copy()
        copied = App.clipboard().text().splitlines()[-1]
        self.expect(copied == repr(float(frame["AUC"].iloc[1])), f"AUC copied as {copied!r}")
        window.result_tabs.setCurrentIndex(1)
        model = window.result_tabs.currentWidget().model()
        coordinates = sheets[troc.COORDINATES]
        tpr = list(coordinates.columns).index("TPR") + 1
        for row in range(len(coordinates)):
            text = model.display_text(row, tpr).replace(",", ".")
            if float(text) != float(coordinates["TPR"].iloc[row]):  # every digit: the text reads back exactly
                self.problem(f"TPR row {row} shown as {text!r}")
                break

    def without_estimate(self, index, graph_index):
        """Graph format, hiding and showing the ROC graph and the AUC graph: no new estimate."""
        window = self.window
        run = window.project.runs[index]
        before = run.result.tables[troc.SUMMARY].copy()
        with mock.patch.object(troc, "_horizons", side_effect=AssertionError("a new estimate")) as estimate:
            window.open_sheet(("graph", index))
            window.project.apply_format(run, {**(run.style or {}), "title": "ROC $t$"})
            window.show_sheet("graph", index)
            self.app.processEvents()
            self.expect(run.result.figure.axes[0].get_title() == "ROC $t$", "title not applied")
            child = window.project.runs[graph_index]
            window.open_sheet(("graph", graph_index))
            window.project.apply_format(child, {**(child.style or {}), "title": "AUC $t$"})
            window.show_sheet("graph", graph_index)
            self.app.processEvents()
            self.expect(window.project.runs[graph_index].result.figure.axes[0].get_title() == "AUC $t$",
                        "AUC graph title not applied")

            def change(values):
                def script(dialog):
                    fill(dialog, values)
                    dialog.accept()
                    return True
                return script

            for show in (False, True):
                window.open_sheet(("result", index))
                self.ask(window.change_parameters, change({troc.SHOW_GRAPH: show}))
                self.wait()
                shown = window.project.runs[index].result.figure is not None
                self.expect(shown == show, f"Show graph {show} gave a figure: {shown}")
            self.expect(not estimate.called, "a graph change estimated the ROC again")
        pd.testing.assert_frame_equal(window.project.runs[index].result.tables[troc.SUMMARY], before,
                                      check_exact=True)
        children = [r for r in window.project.runs if r.method == auc_plot.METHOD]
        self.expect(len(children) == 1, f"{len(children)} linked AUC graphs after changing parameters")
        self.note("ROC and AUC graph titles, Hide graph and Show graph: no new estimate, AUC summary unchanged")

    def recalculate(self, index, graph_index):
        window = self.window
        n = lambda: int(window.project.runs[index].result.tables[troc.SUMMARY]["N"].iloc[0])  # noqa: E731
        auc_line = lambda: window.project.runs[graph_index].result.figure.axes[0].lines  # noqa: E731
        window.open_sheet(("data", "dati"))
        window.sheet.setCurrentIndex(window.sheet.model().index(0, 3))  # the score of subject A
        window.toggle_exclusion()
        self.wait()
        self.expect(n() == 8, f"an excluded score left {n()} subjects")
        used = window.project.runs[index].result.tables[troc.DATA_USED]
        self.expect(used["Reason"].iloc[0] == troc.BLANK_SCORE, "Data used does not list the excluded score")
        window.undo()
        self.wait()
        self.expect(n() == 9, "undo did not restore the subject")
        window.undo(redo=True)
        self.wait()
        self.expect(n() == 8, "redo did not exclude the subject again")
        window.undo()
        self.wait()
        window.open_sheet(("data", "dati"))
        window.edit_cell("dati", 5, 1, "4.5")   # subject F: event at 5 becomes an event at 4.5
        self.wait()
        summary = window.project.runs[index].result.tables[troc.SUMMARY]
        self.expect(int(summary["Cases"].iloc[2]) == 4, f"an edited time gave {summary['Cases'].iloc[2]} cases at 5")
        window.open_sheet(("graph", graph_index))
        self.wait()
        line = next(item for item in auc_line() if item.get_gid() == auc_plot.GID_LINE)
        self.expect(float(line.get_ydata()[2]) == float(summary["AUC"].iloc[2]), "the AUC graph did not follow")
        window.undo()
        self.wait()
        self.check_sheets(window.project.runs[index].result.tables)
        self.note("exclusion, edit, undo and redo recalculated the analysis and the linked AUC graph")

    def bootstrap(self):
        window = self.window
        window.open_sheet(("data", "coorte"))

        def script(dialog):
            self.pick(dialog)
            fill(dialog, BOOTSTRAP)
            dialog.tabs.setCurrentIndex(2)
            self.shot(dialog, "dialog-bootstrap-on")
            dialog.accept()
            return True

        started = time.perf_counter()
        self.ask(window.actions["analyze"].trigger, script)
        self.wait()
        run = [r for r in window.project.runs if r.method == troc.METHOD][-1]
        self.expect(run.calculation_error is None, f"bootstrap not calculated: {run.calculation_error}")
        summary = run.result.tables[troc.SUMMARY]
        self.note(f"bootstrap 300 × 3 × 199 in {time.perf_counter() - started:.2f} s; valid replicates "
                  f"{summary['Valid replicates'].tolist()}, intervals {summary['Interval'].tolist()}")
        self.expect(summary["Valid replicates"].tolist()[1:] == [199, 199], "valid replicates")
        self.expect(run.result.tables[troc.SETTINGS_SHEET].loc["Seed", "Value"] == "20261203", "seed not saved")
        index = window.project.runs.index(run)
        window.open_sheet(("result", index))
        window.result_tabs.setCurrentIndex(0)
        self.shot(window, "result-bootstrap")
        before = summary.copy()
        troc._CACHE.clear()  # a real second bootstrap, not the cached one
        window.open_sheet(("result", index))
        window.recalculate()
        self.wait()
        pd.testing.assert_frame_equal(window.project.runs[index].result.tables[troc.SUMMARY], before,
                                      check_exact=True)
        self.note("the same seed gives the same intervals after a new calculation")
        return index

    def cancel(self, index):
        """A long bootstrap cancelled from the window leaves the last confirmed result and recipe."""
        window = self.window
        run = window.project.runs[index]
        options, result, count = dict(run.options), run.result, len(window.project.runs)

        def script(dialog):
            fill(dialog, {troc.REPLICATES: "10000"})
            dialog.accept()
            return True

        window.open_sheet(("result", index))
        self.ask(window.change_parameters, script)
        end = time.monotonic() + 10
        while window.job is not None and window.job.control.progress()[0] < 50 and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(.01)
        self.expect(window.job is not None, "the long bootstrap finished before it could be cancelled")
        window.cancel_calculation()
        self.wait()
        run = window.project.runs[index]
        self.expect(run.options == options and run.result is result and len(window.project.runs) == count,
                    "the cancelled bootstrap changed the project")
        self.note("a 10 000-replicate bootstrap cancelled from the window: recipe and result unchanged")

    def run_language(self, language):
        from analisi.i18n import set_language
        from . import theme
        from .window import MainWindow
        self.language = language
        set_language(language)
        theme.install_qt_translations(self.app, language)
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
            troc._CACHE.clear()
            window.open_path(self.project)
            self.wait()
            window.open_sheet(("data", "dati"))
            started = time.perf_counter()
            self.ask(window.actions["analyze"].trigger, self.first_dialog())
            self.wait()
            run = next(r for r in window.project.runs if r.method == troc.METHOD)
            index = window.project.runs.index(run)
            graph_index = next(i for i, r in enumerate(window.project.runs) if r.method == auc_plot.METHOD)
            self.note(f"first estimate with both graphs: {time.perf_counter() - started:.2f} s")
            self.expect(run.calculation_error is None and run.result is not None,
                        f"not calculated: {run.calculation_error}")
            tables = run.result.tables
            self.check_sheets(tables)
            points = artists(run.result.figure)
            coordinates = tables[troc.COORDINATES]
            drawn = sorted(points)
            self.expect(len(drawn) == 2 and points[drawn[0]] == list(zip(
                coordinates[coordinates["Time"] == 3.5]["FPR"], coordinates[coordinates["Time"] == 3.5]["TPR"])),
                "the drawn curve of 3.5 differs from the ROC coordinates")
            window.open_sheet(("result", index))
            for position, name in enumerate(tables):
                window.result_tabs.setCurrentIndex(position)
                self.shot(window, f"page-{position + 1}")
            self.check_digits(window, tables)
            if first:
                window.result_tabs.setCurrentIndex(1)
                self.save_as(window.export, self.folder / "coordinate.csv")
                exported = pd.read_csv(self.folder / "coordinate.csv")
                self.expect(exported["TPR"].tolist() == coordinates["TPR"].tolist(),
                            "the CSV lost digits of the coordinates")
            window.open_sheet(("graph", index))
            self.expect(window.project.runs[index].result.figure is not None, "no ROC graph")
            self.shot(window, "graph-roc")
            if first:
                for suffix in ("png", "svg", "pdf"):
                    self.save_as(window.export, self.folder / f"roc.{suffix}")
                svg = (self.folder / "roc.svg").read_text(encoding="utf-8")
                self.expect("<path" in svg and "<image" not in svg, "the SVG is not fully vector")
            window.open_sheet(("graph", graph_index))
            self.wait()
            self.expect(window.project.runs[graph_index].result.figure is not None, "no AUC graph")
            self.shot(window, "graph-auc")
            self.without_estimate(index, graph_index)
            window.open_sheet(("data", "dati"))

            def low(dialog):
                self.pick(dialog)
                fill(dialog, {**RECIPE, troc.DIRECTION: troc.LOWER, troc.HORIZONS: ["5"], troc.LINKED_AUC: False})
                dialog.accept()
                return True

            self.ask(window.actions["analyze"].trigger, low)
            self.wait()
            lower = [r for r in window.project.runs if r.method == troc.METHOD][-1]
            self.expect(lower.calculation_error is None and lower.method == troc.METHOD, "Lower not calculated")
            self.check_sheets(lower.result.tables, "low")
            self.recalculate(index, graph_index)
            boot = self.bootstrap()
            self.cancel(boot)
            if first:
                (self.folder / "candidato.json").write_text(json.dumps(
                    {"high": candidate(window.project.runs[index].result.tables),
                     "low": candidate(lower.result.tables)}, indent=1), encoding="utf-8")
                passed, output = verify(self.folder / "candidato.json")
                self.expect(passed, f"candidato.json: {output}")
                self.note(f"packet verifier on candidato.json: {output}")
                self.reference = [{name: frame.copy() for name, frame in run_.result.tables.items()}
                                  for run_ in window.project.runs]
                self.saved = self.folder / "roc-dipendente-dal-tempo.alab"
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
            for index, run in enumerate(other.project.runs):
                other.open_sheet(("graph", index))
                self.wait(other)
                if run.method in (troc.METHOD, auc_plot.METHOD) and run.options.get(troc.SHOW_GRAPH, True):
                    self.expect(other.project.runs[index].result.figure is not None, f"graph {index} not reopened")
            self.note(f"reopened and recalculated in {time.perf_counter() - started:.2f} s")
            for index, tables in enumerate(self.reference):
                reopened = other.project.runs[index]
                for name, frame in tables.items():
                    try:
                        pd.testing.assert_frame_equal(reopened.result.tables[name], frame, obj=name, check_exact=True)
                    except AssertionError as error:
                        self.problem(f"reopened {name} differs: {error}")
            graph_index = next(i for i, r in enumerate(other.project.runs) if r.method == auc_plot.METHOD)
            other.open_sheet(("graph", graph_index))
            self.shot(other, "reopened-auc")
            self.note("saved project reopened with identical sheets and both graphs")
        finally:
            other.project.dirty = False
            other.close()
            other.deleteLater()
            self.app.processEvents()

    def report(self):
        screen = self.app.primaryScreen()
        geometry = screen.availableGeometry() if screen else QRect()
        lines = [f"Trama Qt · time-dependent ROC smoke · PySide6 {PYSIDE_VERSION} · platform {self.app.platformName()} · "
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
    smoke = TimeRocSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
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
        print("Usage: python -m trama_qt.time_roc_smoke FOLDER [--dark] [--size 1024x768]")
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
    print(f"Time-dependent ROC smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
