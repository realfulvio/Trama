"""Paired comparison of two time-dependent AUCs on the real Qt window:
``python -m trama_qt.time_roc_compare_smoke FOLDER [--dark] [--size 1024x768]``, or from the portable
``Trama.exe --smoke FOLDER --only qt-time-roc-compare [--theme dark] [--size 1024x768]``.

Conventions of ``python -m trama_qt --smoke``: the real screen, preferences in a temporary folder, synthetic data
only, English then Italian. In each language it copies the delivered project ``esempio-iniziale.alab`` into FOLDER
(worksheet ``dati``: the 15 rows of the packet; worksheet ``coorte``: 300 subjects with distinct times and two
scores), opens it, excludes A on R15 with the window command, picks the comparison in the catalog of Analyze, has a
recipe without horizons refused in the dialog before any worker starts, estimates the four packet cases (forward,
reverse, B lower, identity on a new column C that copies A with R14 blank) with the packet bootstrap, checks them
against ``atteso.json``, records the dialog pages, every result page and both graphs, checks every digit on screen and
in Copy, exports CSV/PNG/SVG/PDF, changes the graph format and hides and shows the difference graph without a new
estimate, edits, excludes, undoes and redoes, removes column B and restores it, runs a bootstrap on ``coorte`` twice
with the same seed, cancels a long bootstrap with the project unchanged, saves and reopens the project.

Writes into FOLDER: ``<lang>-*.png``; in the first language also ``differenza.png/.svg/.pdf``, ``confronto.csv``,
``candidato.json`` (the schema of ``atteso.json``, read from the sheets of the window) and
``confronto-auc-temporali.alab``; ``report.txt`` and ``status.txt``. Exit code 0 on PASS, 1 on FAIL.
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
from analisi import time_roc_compare as cmp  # noqa: E402
from analisi import time_roc_compare_plot as plot  # noqa: E402

from .smoke import LANGUAGES, Smoke  # noqa: E402

DATA = Path(__file__).resolve().parent.parent / "tests" / "data" / "time_roc_compare"
HORIZONS = ["0", "3,5", "5", "8", "9"]
PACKET = {troc.TIME: "Tempo", troc.STATUS: "Stato", troc.EVENT: "evento", troc.CENSOR: "censura",
          troc.ID: "ID", troc.HORIZONS: HORIZONS, troc.BOOTSTRAP: True, troc.REPLICATES: "199",
          troc.SEED: "20261203", troc.LEVEL: "95"}
CASES = {"forward": {cmp.SCORE_A: "A", cmp.SCORE_B: "B", cmp.DIRECTION_A: troc.HIGHER, cmp.DIRECTION_B: troc.HIGHER},
         "reverse": {cmp.SCORE_A: "B", cmp.SCORE_B: "A", cmp.DIRECTION_A: troc.HIGHER, cmp.DIRECTION_B: troc.HIGHER},
         "b_lower": {cmp.SCORE_A: "A", cmp.SCORE_B: "B", cmp.DIRECTION_A: troc.HIGHER, cmp.DIRECTION_B: troc.LOWER},
         "identical": {cmp.SCORE_A: "A", cmp.SCORE_B: "C", cmp.DIRECTION_A: troc.HIGHER,
                       cmp.DIRECTION_B: troc.HIGHER}}
COHORT = {troc.TIME: "Tempo", troc.STATUS: "Evento", troc.EVENT: "1", troc.CENSOR: "0", cmp.SCORE_A: "A",
          cmp.SCORE_B: "B", troc.ID: "ID", troc.HORIZONS: ["1", "2,5", "5"], troc.BOOTSTRAP: True,
          troc.REPLICATES: "199", troc.SEED: "7", cmp.LINKED_AUC: False}
R14, R15, COLUMN_A = 13, 14, 3  # worksheet rows (from 0) and the column of A


def fill(dialog, values):
    """Set recipe values through the widgets of the comparison editor."""
    editor = dialog.time_roc
    boxes = {troc.TIME: editor.time, troc.STATUS: editor.status, cmp.SCORE_A: editor.score,
             cmp.DIRECTION_A: editor.direction, cmp.SCORE_B: editor.score_b, cmp.DIRECTION_B: editor.direction_b,
             troc.ID: editor.subject}
    lines = {troc.EVENT: editor.event, troc.CENSOR: editor.censor, troc.REPLICATES: editor.replicates,
             troc.SEED: editor.seed, troc.LEVEL: editor.level}
    checks = {troc.BOOTSTRAP: editor.bootstrap, troc.SHOW_GRAPH: editor.graph, cmp.LINKED_AUC: editor.linked}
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


def _number(value):
    return None if value is None or (isinstance(value, float) and math.isnan(value)) else float(value)


def candidate_rows(sheets):
    """One case of ``atteso.json`` read from the result sheets."""
    summary = sheets[cmp.SUMMARY]
    rows = []
    for _, row in summary.iterrows():
        rows.append({"horizon": float(row["Time"]), "cases": int(row["Cases"]), "controls": int(row["Controls"]),
                     "censored": int(row["Censored by time"]), "auc_a": _number(row["AUC A"]),
                     "auc_b": _number(row["AUC B"]), "difference": _number(row[cmp.DIFFERENCE]),
                     "valid_replicates": int(row["Valid replicates"]) if "Valid replicates" in row else 0,
                     "lower": _number(row.get("Difference CI lower")),
                     "upper": _number(row.get("Difference CI upper"))})
    return rows


def included(sheets):
    used = sheets[cmp.DATA_USED]
    return [str(value) for value in used.loc[used["Used"] == troc.YES, "Subject ID"]]


def candidate(cases):
    """``{"included_ids", "forward", "reverse", "b_lower", "identical"}`` from the sheets of each case."""
    return {"included_ids": included(cases["forward"]),
            **{name: candidate_rows(cases[name]) for name in ("forward", "reverse", "b_lower", "identical")}}


def expected():
    return json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))


def verify(path):
    """The packet verifier on a candidate file: (passed, output)."""
    check = runpy.run_path(str(DATA / "verifica.py"), run_name="verifier")["check"]
    try:
        check(expected(), json.loads(path.read_text(encoding="utf-8-sig")))
    except (OSError, ValueError, TypeError) as error:
        return False, f"FAIL — {error}"
    return True, "PASS"


class TimeRocCompareSmoke(Smoke):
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
        dialog.query.setText(method_label(cmp.METHOD))
        items = [dialog.methods.topLevelItem(group).child(row)
                 for group in range(dialog.methods.topLevelItemCount())
                 for row in range(dialog.methods.topLevelItem(group).childCount())]
        dialog._picked(next(item for item in items if item.data(0, Qt.ItemDataRole.UserRole) == cmp.METHOD))

    def runs(self, method=cmp.METHOD):
        return [run for run in self.window.project.runs if run.method == method]

    def analyse(self, values, first=False):
        """A new comparison on the active worksheet through Analyze; returns the confirmed run."""
        def script(dialog):
            from PySide6.QtTest import QTest
            self.pick(dialog)
            if first:
                proposal = dialog.options()
                self.expect((proposal[troc.TIME], proposal[troc.STATUS], proposal[cmp.SCORE_A], proposal[cmp.SCORE_B],
                             proposal[troc.ID]) == ("Tempo", "Stato", "A", "B", "ID")
                            and (proposal[troc.EVENT], proposal[troc.CENSOR]) == ("evento", "censura"),
                            f"the dialog proposed {proposal}")
                with mock.patch.object(troc, "_horizons", side_effect=AssertionError("an estimate in the dialog")):
                    dialog.accept()
                self.expect(dialog.result is None and self.window.job is None
                            and dialog.error_field == troc.HORIZONS, "a recipe without horizons reached the worker")
                self.shot(dialog, "dialog-no-horizons")
                self.note(f"refused in the dialog: {dialog.banner.text()}")
                fill(dialog, {**values, cmp.SCORE_B: "A"})
                dialog.accept()
                self.expect(dialog.result is None and dialog.error_field == cmp.SCORE_B, "A = B reached the worker")
                self.note(f"A = B refused: {dialog.banner.text()}")
            fill(dialog, values)
            if first:
                self.expect(not dialog.banner.isVisible(), "the correction did not clear the banner")
                for position, name in enumerate(("dialog-data", "dialog-horizons", "dialog-bootstrap")):
                    dialog.tabs.setCurrentIndex(position)
                    self.shot(dialog, name)
                dialog.tabs.setCurrentIndex(0)
                focus = dialog.focusWidget()
                QTest.keyClick(dialog, Qt.Key.Key_Tab)
                self.expect(dialog.focusWidget() is not focus, "Tab did not move the focus")
                dialog.tabs.setCurrentIndex(1)
                dialog.time_roc.horizons.setFocus()
                QTest.keyClick(dialog.time_roc.horizons, Qt.Key.Key_Return)  # Return confirms
                self.expect(dialog.result is not None, f"Return did not confirm: {dialog.banner.text()!r}")
                return True
            dialog.accept()
            return True

        self.ask(self.window.actions["analyze"].trigger, script)
        self.wait()
        run = self.runs()[-1]
        self.expect(run.calculation_error is None and run.result is not None,
                    f"not calculated: {run.calculation_error}")
        return run

    def prepare_sheet(self):
        """Exclude A on R15 and add C = A with R14 blank, through window commands."""
        window = self.window
        window.open_sheet(("data", "dati"))
        window.sheet.setCurrentIndex(window.sheet.model().index(R15, COLUMN_A))
        window.toggle_exclusion()
        self.wait()
        window.sheet.setCurrentIndex(window.sheet.model().index(0, 4))
        from PySide6.QtWidgets import QInputDialog
        with mock.patch.object(QInputDialog, "getText", return_value=("C", True)):
            window.insert_column()
        self.wait()
        frame = window.project.tables["dati"].raw
        column = list(frame.columns).index("C")
        for row, value in enumerate(frame["A"]):
            if row != R14 and not pd.isna(value):
                window.edit_cell("dati", row, column, repr(float(value)))
        self.wait()
        self.note("A excluded on R15; column C copies A with R14 blank")

    def check_digits(self, run):
        """Every digit of AUC and difference on screen and in Copy."""
        from PySide6.QtWidgets import QApplication as App
        window = self.window
        index = window.project.runs.index(run)
        window.open_sheet(("result", index))
        window.result_tabs.setCurrentIndex(0)
        view = window.result_tabs.currentWidget()
        model = view.model()
        frame = run.result.tables[cmp.SUMMARY]
        for name in ("AUC A", "AUC B", cmp.DIFFERENCE, "Difference CI lower", "Difference CI upper", "G(t)"):
            column = list(frame.columns).index(name) + 1
            for row in range(len(frame)):
                value = float(frame[name].iloc[row])
                if value == value:
                    shown = model.display_text(row, column).replace(",", ".").replace("−", "-")
                    if float(shown) != value:
                        self.problem(f"{name} row {row} shown as {shown!r}")
        column = list(frame.columns).index(cmp.DIFFERENCE) + 1
        view.setCurrentIndex(model.index(2, column))
        view.copy()
        copied = App.clipboard().text().splitlines()[-1]
        self.expect(copied == repr(float(frame[cmp.DIFFERENCE].iloc[2])), f"difference copied as {copied!r}")

    def without_estimate(self, run, graph):
        """Graph formats and hiding and showing the difference graph: no new estimate."""
        window = self.window
        index, graph_index = window.project.runs.index(run), window.project.runs.index(graph)
        before = run.result.tables[cmp.SUMMARY].copy()
        with mock.patch.object(troc, "_horizons", side_effect=AssertionError("a new estimate")) as estimate:
            for position, title in ((index, "Δ $t$"), (graph_index, "AUC $t$")):
                target = window.project.runs[position]
                window.open_sheet(("graph", position))
                window.project.apply_format(target, {**(target.style or {}), "title": title})
                window.show_sheet("graph", position)
                self.app.processEvents()
                self.expect(window.project.runs[position].result.figure.axes[0].get_title() == title,
                            f"title of graph {position} not applied")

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
            self.expect(not estimate.called, "a graph change estimated the AUCs again")
        pd.testing.assert_frame_equal(window.project.runs[index].result.tables[cmp.SUMMARY], before,
                                      check_exact=True)
        self.expect(len(self.runs(plot.METHOD)) == 1, "the linked graph was duplicated")
        self.note("graph titles, Hide and Show of the difference graph: no new estimate, summary unchanged")

    def recalculate(self, run, graph):
        window = self.window
        index, graph_index = window.project.runs.index(run), window.project.runs.index(graph)
        summary = lambda: window.project.runs[index].result.tables[cmp.SUMMARY]  # noqa: E731
        window.open_sheet(("data", "dati"))
        window.sheet.setCurrentIndex(window.sheet.model().index(0, 4))  # B of R01
        window.toggle_exclusion()
        self.wait()
        self.expect(int(summary()["N"].iloc[0]) == 11, f"an excluded B left {summary()['N'].iloc[0]} subjects")
        used = window.project.runs[index].result.tables[cmp.DATA_USED]
        self.expect(used["Reason"].iloc[0] == cmp.BLANK_B, "Data used does not name score B")
        window.undo()
        self.wait()
        self.expect(int(summary()["N"].iloc[0]) == 12, "undo did not restore the subject")
        window.undo(redo=True)
        self.wait()
        self.expect(int(summary()["N"].iloc[0]) == 11, "redo did not exclude it again")
        window.undo()
        self.wait()
        window.open_sheet(("data", "dati"))
        window.edit_cell("dati", 7, 1, "4.5")  # R08: the event at 5 moves to 4.5
        self.wait()
        self.expect(int(summary()["Cases"].iloc[1]) == 3 and int(summary()["Cases"].iloc[2]) == 5,
                    "an edited time did not recalculate")
        window.open_sheet(("graph", graph_index))
        self.wait()
        line = next(item for item in window.project.runs[graph_index].result.figure.axes[0].lines
                    if item.get_gid() == plot.GID_B)
        self.expect(float(line.get_ydata()[2]) == float(summary()["AUC B"].iloc[2]), "the linked graph did not follow")
        window.undo()
        self.wait()
        # Removing score B: the comparison reports the missing column, Undo brings everything back.
        window.open_sheet(("data", "dati"))
        window.sheet.setCurrentIndex(window.sheet.model().index(0, 4))
        reopened = []

        def removed(dialog):  # the window reopens the recipe on the missing score; the person cancels
            reopened.append((dialog.error_field, dialog.banner.text()))
            self.shot(dialog, "removed-b-dialog")
            return False

        def delete():
            window.delete_columns()
            self.wait()

        self.ask(delete, removed)
        self.expect(reopened and reopened[0][0] == cmp.SCORE_B, f"removing B reopened {reopened}")
        self.note(f"column B removed: the recipe reopens on Score B ({reopened[0][1] if reopened else '-'})")
        window.undo()
        self.wait()
        self.expect(window.project.runs[index].calculation_error is None, "undo did not restore column B")
        self.note("exclusion of B, edit, undo, redo and removal of B recalculated the comparison and its graph")

    def bootstrap(self):
        window = self.window
        window.open_sheet(("data", "coorte"))
        started = time.perf_counter()
        run = self.analyse(COHORT)
        index = window.project.runs.index(run)
        summary = run.result.tables[cmp.SUMMARY]
        self.note(f"bootstrap 300 × 3 × 199 × 2 scores in {time.perf_counter() - started:.2f} s; valid "
                  f"{summary['Valid replicates'].tolist()}, intervals {summary['Interval'].tolist()}")
        self.expect(run.result.tables[cmp.SETTINGS_SHEET].loc["Seed", "Value"] == "7", "seed not saved")
        window.open_sheet(("result", index))
        window.result_tabs.setCurrentIndex(0)
        self.shot(window, "result-bootstrap")
        before = summary.copy()
        cmp._CACHE.clear()  # a real second bootstrap
        window.recalculate()
        self.wait()
        pd.testing.assert_frame_equal(window.project.runs[index].result.tables[cmp.SUMMARY], before, check_exact=True)
        self.note("the same seed gives the same intervals after a new calculation")
        return run

    def cancel(self, run):
        window = self.window
        index = window.project.runs.index(run)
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
            cmp._CACHE.clear()
            window.open_path(self.project)
            self.wait()
            self.prepare_sheet()
            started = time.perf_counter()
            cases = {}
            forward = self.analyse({**PACKET, **CASES["forward"], cmp.LINKED_AUC: True}, first=True)
            self.note(f"first comparison with bootstrap and both graphs: {time.perf_counter() - started:.2f} s")
            cases["forward"] = forward.result.tables
            for name in ("reverse", "b_lower", "identical"):
                cases[name] = self.analyse({**PACKET, **CASES[name], cmp.LINKED_AUC: False}).result.tables
            path = self.folder / f"candidato-{language}.json"
            path.write_text(json.dumps(candidate(cases), indent=1), encoding="utf-8")
            passed, output = verify(path)
            self.expect(passed, f"packet verifier: {output}")
            self.note(f"packet verifier on the four cases read from the window: {output}")
            graph = self.runs(plot.METHOD)[0]
            index, graph_index = window.project.runs.index(forward), window.project.runs.index(graph)
            window.open_sheet(("result", index))
            for position, _ in enumerate(forward.result.tables):
                window.result_tabs.setCurrentIndex(position)
                self.shot(window, f"page-{position + 1}")
            self.check_digits(forward)
            if first:
                window.result_tabs.setCurrentIndex(0)
                self.save_as(window.export, self.folder / "confronto.csv")
                exported = pd.read_csv(self.folder / "confronto.csv")
                self.expect(exported[cmp.DIFFERENCE].tolist()[1:4] ==
                            forward.result.tables[cmp.SUMMARY][cmp.DIFFERENCE].tolist()[1:4],
                            "the CSV lost digits of the difference")
            window.open_sheet(("graph", index))
            self.expect(window.project.runs[index].result.figure is not None, "no difference graph")
            self.shot(window, "graph-difference")
            if first:
                for suffix in ("png", "svg", "pdf"):
                    self.save_as(window.export, self.folder / f"differenza.{suffix}")
                svg = (self.folder / "differenza.svg").read_text(encoding="utf-8")
                self.expect("<path" in svg and "<image" not in svg, "the SVG is not fully vector")
            window.open_sheet(("graph", graph_index))
            self.wait()
            self.expect(window.project.runs[graph_index].result.figure is not None, "no linked AUC graph")
            self.shot(window, "graph-auc")
            self.without_estimate(window.project.runs[index], window.project.runs[graph_index])
            self.recalculate(window.project.runs[index], window.project.runs[graph_index])
            boot = self.bootstrap()
            self.cancel(boot)
            if first:
                (self.folder / "candidato.json").write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
                self.reference = [{name: frame.copy() for name, frame in run_.result.tables.items()}
                                  for run_ in window.project.runs]
                self.saved = self.folder / "confronto-auc-temporali.alab"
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
                if run.method in (cmp.METHOD, plot.METHOD) and run.options.get(troc.SHOW_GRAPH, True):
                    self.expect(other.project.runs[index].result.figure is not None, f"graph {index} not reopened")
            self.note(f"reopened and recalculated in {time.perf_counter() - started:.2f} s")
            for index, tables in enumerate(self.reference):
                reopened = other.project.runs[index]
                for name, frame in tables.items():
                    try:
                        pd.testing.assert_frame_equal(reopened.result.tables[name], frame, obj=name, check_exact=True)
                    except AssertionError as error:
                        self.problem(f"reopened {name} differs: {error}")
            graph_index = next(i for i, r in enumerate(other.project.runs) if r.method == plot.METHOD)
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
        lines = [f"Trama Qt · time-dependent AUC comparison smoke · PySide6 {PYSIDE_VERSION} · platform "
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
    smoke = TimeRocCompareSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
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
        print("Usage: python -m trama_qt.time_roc_compare_smoke FOLDER [--dark] [--size 1024x768]")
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
    print(f"Time-dependent AUC comparison smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
