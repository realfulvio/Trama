"""K-medoids (PAM) on the real Qt window:
``python -m trama_qt.kmedoids_smoke FOLDER [--dark] [--size 1024x768]``, or from the portable
``Trama.exe --smoke FOLDER --only qt-kmedoids [--theme dark] [--size 1024x768]``.

Conventions of ``python -m trama_qt --smoke``: the real screen, preferences in a temporary folder, synthetic data
only, English then Italian. In each language the window gets the delivered worksheets (swap, parita) and opens
Analyze → K-medoids (PAM). The dialog: its three pages recorded; k = 10 on nine rows, k = 2.5, k = 1 and two equal
graph variables refused on their field before anything is computed; Tab, F1 and Enter. Then the three delivered cases
(Euclidean and Manhattan on swap, Manhattan with ties, duplicates and a missing value on parita); the window sheets go
through the delivered verifier; every number is shown with every stored digit and copied with every digit.

Then: both linked graphs, a point of the assignment graph clicked and its worksheet row opened, also for the two
equal rows of parita; a row of the assignments sheet opened from the result (double click / Show source row); the
graph variables and medoid markers changed with zero fits; a value excluded (one recalculation, one more omitted row),
undo and redo; the worksheet reordered and the rows still opened by identity; the project saved and reopened with
identical sheets, recipes and graph options; 4,001 complete rows refused in the dialog before any distance is computed;
4,000 rows × 6 variables computed with the SWAP progress in the status bar, then cancelled during SWAP with no result
published.

Writes into FOLDER: ``<lang>-*.png``; in the first language also ``risultato-finestra.json``, the copied text and
``kmedoids-pam.alab``; ``report.txt`` and ``status.txt``. Exit code 0 on PASS.
"""
import contextlib
import importlib.util
import io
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
from PySide6.QtWidgets import QDialog

from analisi import kmedoids as engine
from analisi import kmedoids_plot as plot

from .smoke import LANGUAGES, Smoke

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tests" / "data" / "kmedoids"
BIG_ROWS = engine.MAX_ROWS
BIG_VARIABLES = 6
BIG_K = 12


def _module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _choose(box, value):
    index = box.findData(value)
    if index < 0:
        raise ValueError(f"{box.objectName()}: no item {value!r}")
    box.setCurrentIndex(index)


def fill(dialog, options):
    """A recipe through the widgets of the editor."""
    editor = dialog.kmedoids
    if engine.VARIABLES in options:
        editor.variables.set_values(list(options[engine.VARIABLES]))
    if engine.ID in options:
        _choose(editor.identifier, options[engine.ID] or "")
    if engine.K in options:
        editor.k.setText(str(options[engine.K]))
    if engine.DISTANCE in options:
        _choose(editor.distance, options[engine.DISTANCE])
    for name, box in editor.graphs.items():
        if name in options:
            box.setChecked(bool(options[name]))
    for name, box in editor.axes.items():
        if name in options:
            _choose(box, options[name])


def fill_graph(dialog, options):
    editor = dialog.kmedoids
    for name, box in editor.boxes.items():
        if name in options:
            _choose(box, options[name])
    if plot.MARK in options:
        editor.mark.setChecked(bool(options[plot.MARK]))


def big_frame(rows=BIG_ROWS, variables=BIG_VARIABLES, groups=BIG_K):
    rng = np.random.default_rng(20261212)
    centres = rng.normal(0, 4, size=(groups, variables))
    values = centres[np.arange(rows) % groups] + rng.normal(0, 1, size=(rows, variables))
    frame = pd.DataFrame(values.round(6), columns=[f"V{index + 1}" for index in range(variables)])
    frame.insert(0, "ID", [f"n{row:05d}" for row in range(1, rows + 1)])
    return frame


class KMedoidsSmoke(Smoke):
    def __init__(self, folder, dark=False, size=None):
        super().__init__(folder)
        self.dark = dark
        self.size = size
        self.saved = None
        self.reference = None
        self.graph_options = None
        self.adapter = _module("kmedoids_adapter_smoke", ROOT / "tests" / "kmedoids_adapter.py")
        self.verifier = _module("kmedoids_verifier_smoke", DATA / "verifica.py")

    def note(self, text):
        self.notes.append(f"[{self.language}] {text}")

    def expect(self, condition, text):
        if not condition:
            self.problem(text)
        return bool(condition)

    def wait(self, window=None, timeout=600):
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

    def index_of(self, run):
        return next(position for position, item in enumerate(self.window.project.runs) if item is run)

    def current(self, run):
        return next(item for item in self.window.project.runs if item.uid == run.uid)

    def graphs_of(self, run):
        """The linked graphs of an analysis: assignments first, then silhouette (None when absent)."""
        found = {child.method: child for child in self.window.project.runs
                 if getattr(child, "source", None) is not None and child.source.analysis_id == run.uid}
        return [found.get(method) for method in plot.METHODS]

    def selected_rows(self):
        return sorted({index.row() for index in self.window.sheet.selectionModel().selectedRows()})

    def worksheet_ids(self, sheet, rows):
        frame = self.window.project.tables[sheet].raw
        return [str(frame["ID"].iloc[row]) for row in rows]

    # -- the dialog ----------------------------------------------------------------------------------------------
    def refuse(self, dialog, options, field, name):
        fill(dialog, options)
        with mock.patch.object(engine, "distance_matrix", side_effect=AssertionError("distance in the dialog")), \
                mock.patch.object(engine, "calculate", side_effect=AssertionError("calculated in the dialog")):
            dialog.accept()
        self.expect(dialog.result is None and self.window.job is None and dialog.error_field == field,
                    f"{name}: not refused on {field} (field {dialog.error_field!r}, banner {dialog.banner.text()!r})")
        self.note(f"refused in the dialog ({name}): {dialog.banner.text()}")
        return dialog.banner.text()

    def first_dialog(self, dialog):
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication
        from .shortcuts_dialog import ShortcutsDialog
        editor = dialog.kmedoids
        proposal = dialog.options()
        self.expect(proposal.get(engine.VARIABLES) == ["X", "Y"] and proposal.get(engine.ID) == "ID"
                    and proposal.get(engine.K) == 3 and proposal.get(engine.DISTANCE) == engine.EUCLIDEAN
                    and proposal.get(engine.ASSIGNMENT_GRAPH) is True and proposal.get(engine.SILHOUETTE_GRAPH) is True
                    and proposal.get(engine.GRAPH_X) == "X" and proposal.get(engine.GRAPH_Y) == "Y",
                    f"the dialog proposed {proposal}")
        self.expect(editor.plan.isVisible() and "9" in editor.plan.text(), f"plan banner: {editor.plan.text()!r}")
        pages = [dialog.tabs.tabText(index) for index in range(dialog.tabs.count())]
        self.expect(len(pages) == 3, f"pages {pages}")
        for index in range(dialog.tabs.count()):
            dialog.tabs.setCurrentIndex(index)
            self.shot(dialog, f"dialog-page-{index + 1}")
        dialog.tabs.setCurrentIndex(0)
        self.refuse(dialog, {engine.K: 10}, engine.K, "k = 10 on 9 rows")
        self.shot(dialog, "dialog-k-refused")
        self.refuse(dialog, {engine.K: "2.5"}, engine.K, "k = 2.5")
        self.refuse(dialog, {engine.K: 1}, engine.K, "k = 1")
        self.refuse(dialog, {engine.K: 3, engine.GRAPH_X: "X", engine.GRAPH_Y: "X"}, engine.GRAPH_Y,
                    "equal graph variables")
        self.shot(dialog, "dialog-graph-refused")
        fill(dialog, {engine.GRAPH_Y: "Y"})
        dialog.tabs.setCurrentIndex(1)
        fill(dialog, {engine.DISTANCE: engine.MANHATTAN})
        self.expect(editor.distance_note.text() == self.tr("kmedoids.note.Manhattan"),
                    f"distance note {editor.distance_note.text()!r}")
        fill(dialog, {engine.DISTANCE: engine.EUCLIDEAN})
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
        editor.k.setFocus()
        QTest.keyClick(editor.k, Qt.Key.Key_Return)
        self.expect(dialog.result is not None, f"Enter did not run the analysis: {dialog.banner.text()!r}")
        return dialog.result is not None

    @staticmethod
    def tr(key, **values):
        from analisi.i18n import tr
        return tr(key, **values)

    def analyse(self, sheet, options, refused=None, shot=None):
        window = self.window
        window.open_sheet(("data", sheet))
        outcome = {}

        def script(dialog):
            fill(dialog, options)
            if refused is not None:
                with mock.patch.object(engine, "distance_matrix", side_effect=AssertionError("distance in dialog")):
                    dialog.accept()
            else:
                dialog.accept()
            outcome["field"], outcome["text"] = dialog.error_field, dialog.banner.text()
            if shot is not None:
                self.shot(dialog, shot)
            return refused is None

        before = len(window.project.runs)
        self.ask(window.actions["kmedoids"].trigger, script)
        self.wait()
        if refused is not None:
            self.expect(outcome.get("field") == refused and len(window.project.runs) == before,
                        f"{sheet}: not refused on {refused}: {outcome}")
            self.note(f"{sheet} refused in the dialog: {outcome.get('text')}")
            return None
        run = next(item for item in reversed(window.project.runs) if item.method == engine.METHOD)
        self.expect(run.calculation_error is None and run.result is not None,
                    f"{sheet} not calculated: {run.calculation_error}")
        return run

    # -- results ---------------------------------------------------------------------------------------------------
    def verify(self, runs, first):
        """The window sheets of the three delivered cases through the delivered verifier."""
        found = {case: self.adapter.from_sheets(run.result.tables) for case, run in runs.items()}
        path = self.folder / ("risultato-finestra.json" if first else f"{self.language}-risultato-finestra.json")
        path.write_text(json.dumps(found, indent=2), encoding="utf-8")
        printed = io.StringIO()
        try:
            with contextlib.redirect_stdout(printed), mock.patch.object(sys, "argv", ["verifica.py", str(path)]):
                self.verifier.main()
        except SystemExit as error:
            self.problem(f"verifier on the window sheets: {error}")
        else:
            self.note(f"verifier on the window sheets: {printed.getvalue().strip()}")

    def digits(self, run):
        """Every float of every sheet is shown with every stored digit."""
        window = self.window
        window.open_sheet(("result", self.index_of(run)))
        tables = run.result.tables
        checked = 0
        for position, (name, frame) in enumerate(tables.items()):
            window.result_tabs.setCurrentIndex(position)
            model = window.result_tabs.currentWidget().model()
            for row in range(len(frame)):
                for column, label in enumerate(frame.columns):
                    value = frame.iat[row, column]
                    if not isinstance(value, (float, np.floating)) or not np.isfinite(value):
                        continue
                    value = float(value)
                    shown = model.display_text(row, column + 1).replace(",", ".").replace("−", "-")
                    checked += 1
                    self.expect(shown in (repr(value), str(int(value)) if value.is_integer() else ""),
                                f"{name}/{label} row {row + 1} shown as {shown!r}, stored {value!r}")
        return checked

    def copied(self, run, first):
        """Copy of the silhouette sheet: every digit on the clipboard."""
        from PySide6.QtGui import QGuiApplication
        window = self.window
        window.open_sheet(("result", self.index_of(run)))
        tables = run.result.tables
        window.result_tabs.setCurrentIndex(list(tables).index(engine.SILHOUETTE))
        view = window.result_tabs.currentWidget()
        view.selectAll()
        view.copy()
        text = QGuiApplication.clipboard().text()
        if first:
            (self.folder / "silhouette-copiata.tsv").write_text(text, encoding="utf-8")
        values = [float(value) for value in tables[engine.SILHOUETTE]["Silhouette"]]
        normal = text.replace(",", ".")
        missing = [value for value in values if repr(value) not in normal]
        self.expect(not missing, f"copied silhouette lost digits: {missing[:3]}")
        self.note(f"silhouette sheet copied: {len(values)} values with every digit")

    def table_rows(self, run, sheet):
        """A row of the assignments sheet opens its worksheet row (Show source row, as the double click)."""
        window = self.window
        window.open_sheet(("result", self.index_of(run)))
        tables = run.result.tables
        window.result_tabs.setCurrentIndex(list(tables).index(engine.ASSIGNMENTS))
        view = window.result_tabs.currentWidget()
        frame = tables[engine.ASSIGNMENTS]
        target = len(frame) - 1
        view.setCurrentIndex(view.model().index(target, 1))
        self.shot(window, f"{sheet}-assignments")
        window.page.kmedoids_rows_action.trigger()
        self.app.processEvents()
        rows = self.selected_rows()
        wanted = str(frame["Row identifier"].iloc[target])
        self.expect(len(rows) == 1 and self.worksheet_ids(sheet, rows) == [wanted],
                    f"{sheet}: Show source row of {wanted} selected rows {rows}")
        return wanted

    # -- graphs ----------------------------------------------------------------------------------------------------
    def change_graph(self, graph, options):
        window = self.window
        window.open_sheet(("graph", self.index_of(graph)))
        self.wait()
        self.ask(window.change_parameters, lambda dialog: (fill_graph(dialog, options), dialog.accept(),
                                                           dialog.result is not None)[-1])
        self.wait()
        return self.current(graph)

    def click_point(self, graph, index, open_row=True):
        """A click on point ``index`` of a linked graph, then Show source row."""
        from matplotlib.backend_bases import MouseEvent
        from analisi.cluster_points import PLOT_POINTS
        window = self.window
        window.open_sheet(("graph", self.index_of(graph)))
        self.wait()
        canvas = window.page.canvases[0]
        canvas.draw()
        axis = next(axis for axis in canvas.figure.axes if hasattr(axis, PLOT_POINTS))
        x, y = axis.transData.transform(getattr(axis, PLOT_POINTS).coordinates[index])
        canvas.callbacks.process("button_press_event", MouseEvent("button_press_event", canvas, x, y, button=1))
        self.app.processEvents()
        if open_row:
            window.page.assignment_row_action.trigger()
            self.app.processEvents()
        return getattr(axis, PLOT_POINTS)

    def graphs(self, run, first):
        """Both linked graphs: a point and a bar opened in the worksheet; the axes and markers as presentation."""
        window = self.window
        assignment, silhouette = self.graphs_of(run)
        self.expect(assignment is not None and silhouette is not None, "the two linked graphs are missing")
        for graph, name in ((assignment, "assignment"), (silhouette, "silhouette")):
            window.open_sheet(("graph", self.index_of(graph)))
            self.wait()
            graph = self.current(graph)
            self.expect(graph.result is not None and graph.result.figure is not None, f"{name}: no figure")
            self.shot(window, f"graph-{name}")
            points = self.click_point(graph, 6)  # r7, a medoid
            rows = self.selected_rows()
            want = int(points.source.positions[6]) - 1
            self.expect(rows == [want] and self.worksheet_ids("swap", rows) == ["r7"],
                        f"{name}: the 7th point selected rows {rows}")
        self.shot(window, "graph-rows")
        if first:
            from analisi.presentation import Layout
            layout = Layout("K-medoids", 1, [self.current(assignment).reference, self.current(silhouette).reference])
            window.project.layouts.append(layout)
            for suffix in ("png", "svg", "pdf"):
                window.project.export_layout(layout, self.folder / f"layout.{suffix}")
            self.expect((self.folder / "layout.pdf").read_bytes().startswith(b"%PDF"), "layout.pdf is no PDF")
            window.project.layouts.remove(layout)
            self.note("both graphs exported in one layout as PNG, SVG and PDF")
        before = dict(engine.COUNTERS)
        started = time.perf_counter()
        changed = self.change_graph(assignment, {plot.X: "Y", plot.Y: "X", plot.MARK: False})
        elapsed = time.perf_counter() - started
        window.open_sheet(("graph", self.index_of(changed)))
        self.wait()
        changed = self.current(changed)
        axes = changed.result.figure.axes[0]
        self.expect(changed.options.get(plot.X) == "Y" and changed.options.get(plot.Y) == "X"
                    and changed.options.get(plot.MARK) is False, f"graph options not kept: {changed.options}")
        gids = {str(artist.get_gid()) for artist in axes.get_children()}
        self.expect(not any(gid.startswith(plot.GID_MEDOIDS) for gid in gids), "medoid markers still drawn")
        self.expect(axes.get_xlabel() == "Y" and axes.get_ylabel() == "X", "the axis titles did not follow")
        self.expect(engine.COUNTERS == before, f"changing the graph recalculated: {before} → {engine.COUNTERS}")
        self.shot(window, "graph-y-x-no-markers")
        self.note(f"graph X = Y, Y = X, markers off in {elapsed:.2f} s: fits, matrices and passes unchanged "
                  f"({engine.COUNTERS})")
        restored = self.change_graph(changed, {plot.X: "X", plot.Y: "Y", plot.MARK: True})
        self.expect(engine.COUNTERS == before, "restoring the graph recalculated")
        return restored

    def ties(self, run):
        """parita: the two equal rows r1, r2 open their own worksheet rows; the missing row is listed."""
        window = self.window
        assignment, _silhouette = self.graphs_of(run)
        self.click_point(assignment, 0, open_row=False)
        choices = window.page.assignment_row_choices
        self.expect(choices.isVisible() and choices.count() == 2,
                    f"parita: the two equal points offer {choices.count()} choices")
        self.shot(window, "parita-equal-points")
        opened = []
        for index in range(choices.count()):
            choices.setCurrentIndex(index)
            window.page.assignment_row_action.trigger()
            self.app.processEvents()
            opened.append(self.worksheet_ids("parita", self.selected_rows()))
            window.open_sheet(("graph", self.index_of(assignment)))
            self.wait()
            if index + 1 < 2:
                self.click_point(assignment, 0, open_row=False)
                choices = window.page.assignment_row_choices
        self.expect(sorted(opened) == [["r1"], ["r2"]], f"parita: the two equal points opened {opened}")
        window.open_sheet(("result", self.index_of(run)))
        tables = run.result.tables
        window.result_tabs.setCurrentIndex(list(tables).index(engine.OMITTED_SHEET))
        self.shot(window, "parita-omitted")
        window.open_sheet(("graph", self.index_of(assignment)))
        self.wait()
        self.shot(window, "parita-graph")
        self.note("parita: two rows with equal values open their own worksheet rows; 'assente' listed as omitted")

    # -- worksheet -------------------------------------------------------------------------------------------------
    def reorder(self, run):
        window = self.window
        window.open_sheet(("data", "swap"))
        window.sheet.select_block(6, 0, 6, 2, current_row=6, current_col=0)
        window.move_rows(6, 7, 0)  # r7 to the top
        self.wait()
        self.expect(window.project.tables["swap"].raw["ID"].iloc[0] == "r7", "the row did not move")
        run = self.current(run)
        self.expect(run.result is not None and run.calculation_error is None, "not recalculated after the move")
        found = self.table_rows(run, "swap")
        assignment, _silhouette = self.graphs_of(run)
        points = self.click_point(assignment, 0)
        rows = self.selected_rows()
        self.expect(self.worksheet_ids("swap", rows) == [str(self.current(run).result.tables[engine.ASSIGNMENTS]
                                                             ["Row identifier"].iloc[0])],
                    f"after the move, the first point opened rows {rows} ({points.source.positions[:3]})")
        self.shot(window, "reordered-rows")
        window.undo()
        self.wait()
        self.expect(window.project.tables["swap"].raw["ID"].iloc[0] == "r1", "undo did not restore the order")
        self.note(f"after a reorder the rows still open by identity ({found} from the assignments); undo restored")

    def edits(self, run):
        """A value excluded recalculates once with one more omitted row; undo and redo."""
        window = self.window
        summary = lambda: self.current(run).result.tables[engine.SUMMARY].iloc[0]  # noqa: E731
        before = summary()
        window.open_sheet(("data", "swap"))
        window.sheet.setCurrentIndex(window.sheet.model().index(3, 1))  # r4 / X
        analyses = sum(1 for item in window.project.runs if item.method == engine.METHOD and item.title == run.title)
        with mock.patch.object(engine, "calculate", wraps=engine.calculate) as traced:
            window.toggle_exclusion()
            self.wait()
            self.expect(traced.call_count == analyses,
                        f"an exclusion calculated {traced.call_count} times for {analyses} analyses of the sheet")
        after = summary()
        self.expect(int(after["N"]) == int(before["N"]) - 1 and int(after["Omitted rows"]) == 1,
                    f"after excluding r4/X: N {after['N']}, omitted {after['Omitted rows']}")
        omitted = self.current(run).result.tables.get(engine.OMITTED_SHEET)
        self.expect(omitted is not None and omitted["Row identifier"].astype(str).tolist() == ["r4"],
                    "r4 is not the omitted row")
        window.undo()
        self.wait()
        objective = "Sum of distances to medoids"
        self.expect(float(summary()[objective]) == float(before[objective]), "undo did not restore the sum")
        window.undo(redo=True)
        self.wait()
        self.expect(int(summary()["N"]) == int(before["N"]) - 1, "redo did not exclude again")
        window.undo()
        self.wait()
        self.note(f"a value excluded: each of the {analyses} analyses of the sheet recalculated once, r4 omitted; "
                  "undo, redo, undo")

    # -- limits ----------------------------------------------------------------------------------------------------
    def limits(self):
        window = self.window
        frame = big_frame(rows=BIG_ROWS + 1)
        window.project.add_tables({"oltre": frame})
        options = {engine.VARIABLES: [f"V{index + 1}" for index in range(BIG_VARIABLES)], engine.ID: "ID",
                   engine.K: BIG_K}
        self.analyse("oltre", options, refused=engine.VARIABLES, shot="dialog-rows-refused")
        window.project.add_tables({"grande": big_frame()})
        window.open_sheet(("data", "grande"))
        started = time.perf_counter()
        notes = []
        self.ask(window.actions["kmedoids"].trigger, lambda dialog: (fill(dialog, options), dialog.accept(),
                                                                       dialog.result is not None)[-1])
        job = window.job
        while window.job is not None:
            self.app.processEvents()
            text = job.control.note() if job is not None and job.control is not None else None
            if text and (not notes or notes[-1] != text):
                notes.append(text)
            time.sleep(.005)
        self.app.processEvents()
        total = time.perf_counter() - started
        run = next(item for item in reversed(window.project.runs) if item.method == engine.METHOD)
        self.expect(run.calculation_error is None, f"grande: {run.calculation_error}")
        swaps = [text for text in notes if "SWAP" in text]
        self.expect(len(notes) >= 2, f"no progress line in the status bar: {notes}")
        summary = run.result.tables[engine.SUMMARY].iloc[0]
        window.open_sheet(("result", self.index_of(run)))
        window.result_tabs.setCurrentIndex(list(run.result.tables).index(engine.TRACE))
        self.shot(window, "big-trace")
        self.note(f"{BIG_ROWS:,} rows × {BIG_VARIABLES} variables, k = {BIG_K}: dialog + calculation {total:.2f} s, "
                  f"{int(summary['Swaps'])} swaps, sum {float(summary['Sum of distances to medoids'])!r}; "
                  f"status bar lines {len(notes)} (SWAP {len(swaps)}), last: {notes[-1] if notes else None!r}")
        self.cancel(options)

    def cancel(self, options):
        from PySide6.QtTest import QTest
        window = self.window
        window.open_sheet(("data", "grande"))
        confirmed = [(run.uid, id(run.result)) for run in window.project.runs]
        recipes = len(window.project.tables["grande"].analyses)
        self.ask(window.actions["kmedoids"].trigger, lambda dialog: (fill(dialog, {**options, engine.K: BIG_K + 1}),
                                                                       dialog.accept(), dialog.result is not None)[-1])
        job = window.job
        assert job is not None and job.control is not None, "the calculation did not start"
        deadline = time.monotonic() + 60
        while not job.future.done() and job.control.progress()[0] <= 300:
            assert time.monotonic() < deadline, "SWAP did not start"
            self.app.processEvents()
            time.sleep(.005)
        stage = job.control.progress()[0]
        running = not job.future.done()
        if running:
            self.shot(window, "big-running")
            clicked = time.perf_counter()
            QTest.mouseClick(window.cancel_button, Qt.MouseButton.LeftButton)
            self.expect(job.control.cancel.is_set(), "Cancel did not reach the running job")
            self.wait(timeout=30)
            elapsed = time.perf_counter() - clicked
            self.expect([(run.uid, id(run.result)) for run in window.project.runs] == confirmed,
                        "cancellation changed the project results")
            self.expect(len(window.project.tables["grande"].analyses) == recipes, "cancellation saved a recipe")
            self.note(f"cancelled during SWAP (progress {stage}/1000): stopped in {elapsed:.3f} s, nothing published")
        else:
            self.problem("the calculation ended before SWAP could be cancelled")

    # -- languages -------------------------------------------------------------------------------------------------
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
            window.project.add_tables({"swap": self.adapter.frame("swap.csv"),
                                       "parita": self.adapter.frame("parita.csv")})
            window.project.dirty = False
            window.open_sheet(("data", "swap"))
            self.ask(window.actions["kmedoids"].trigger, self.first_dialog)
            self.wait()
            euclid = next(item for item in reversed(window.project.runs) if item.method == engine.METHOD)
            self.expect(euclid.calculation_error is None, f"not calculated: {euclid.calculation_error}")
            runs = {"swap_euclidean": euclid}
            runs["swap_manhattan"] = self.analyse("swap", self.adapter.options(3, engine.MANHATTAN)
                                                  | {engine.ASSIGNMENT_GRAPH: False, engine.SILHOUETTE_GRAPH: False})
            runs["ties"] = self.analyse("parita", {**self.adapter.options(2, engine.MANHATTAN),
                                                   engine.ASSIGNMENT_GRAPH: True, engine.SILHOUETTE_GRAPH: True})
            self.verify(runs, first)
            shown = sum(self.digits(run) for run in runs.values())
            self.note(f"{shown} numbers of the result sheets shown with every stored digit")
            self.copied(euclid, first)
            tables = euclid.result.tables
            self.expect(list(tables) == [name for name in engine.SHEETS if name != engine.OMITTED_SHEET],
                        f"sheets {list(tables)}")
            window.open_sheet(("result", self.index_of(euclid)))
            for position, _name in enumerate(tables):
                window.result_tabs.setCurrentIndex(position)
                self.shot(window, f"swap-page-{position + 1}")
            self.table_rows(euclid, "swap")
            self.graphs(euclid, first)
            self.ties(runs["ties"])
            if first:
                assignment = self.graphs_of(euclid)[0]
                self.change_graph(assignment, {plot.X: "Y", plot.Y: "X"})
                self.reference = {self._identity(run): {name: frame.copy() for name, frame in run.result.tables.items()}
                                  for run in window.project.runs if run.method == engine.METHOD}
                self.graph_options = [dict(run.options) for run in window.project.runs
                                      if run.method == plot.ASSIGNMENT_METHOD]
                self.saved = self.folder / "kmedoids-pam.alab"
                window.project.save(self.saved)
                self.reopen()
                self.change_graph(self.graphs_of(euclid)[0], {plot.X: "X", plot.Y: "Y"})
            self.reorder(euclid)
            self.edits(euclid)
            self.limits()
        except Exception:  # noqa: BLE001 - the report must say what broke, then the next language runs.
            self.problem("stopped:\n" + traceback.format_exc())
        finally:
            window.project.dirty = False
            window.close()
            window.deleteLater()
            self.app.processEvents()

    @staticmethod
    def _identity(run):
        return run.title, json.dumps(run.options, sort_keys=True, default=str)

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
            self.expect(len(other.project.runs) == len(self.window.project.runs),
                        f"reopened {len(other.project.runs)} sheets of {len(self.window.project.runs)}")
            found = 0
            graphs = []
            for position, reopened in enumerate(other.project.runs):
                other.open_sheet(("graph" if reopened.method in plot.METHODS else "result", position))
                self.wait(other)
                reopened = other.project.runs[position]
                if reopened.method == plot.ASSIGNMENT_METHOD:
                    graphs.append(dict(reopened.options))
                reference = self.reference.get(self._identity(reopened))
                if reference is None:
                    continue
                found += 1
                for name, frame in reference.items():
                    try:
                        pd.testing.assert_frame_equal(reopened.result.tables[name], frame, obj=name, check_exact=True)
                    except AssertionError as error:
                        self.problem(f"reopened run {position + 1} {name} differs: {error}")
            self.expect(found == len(self.reference), f"{found} analyses reopened with the same recipe")
            self.expect(graphs == self.graph_options,
                        f"graph options {graphs} after reopening, saved {self.graph_options}")
            self.note(f"reopened and recalculated in {time.perf_counter() - started:.2f} s: identical sheets, recipes "
                      "and graph options (X = Y, Y = X)")
            graph = next(position for position, run in enumerate(other.project.runs)
                         if run.method == plot.ASSIGNMENT_METHOD)
            other.open_sheet(("graph", graph))
            self.wait(other)
            self.shot(other, "reopened-graph")
        finally:
            other.project.dirty = False
            other.close()
            other.deleteLater()
            self.app.processEvents()

    def report(self):
        screen = self.app.primaryScreen()
        geometry = screen.availableGeometry() if screen else QRect()
        lines = [f"Trama Qt · K-medoids (PAM) smoke · PySide6 {PYSIDE_VERSION} · platform "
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
    smoke = KMedoidsSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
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
        print("Usage: python -m trama_qt.kmedoids_smoke FOLDER [--dark] [--size 1024x768]")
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
    print(f"K-medoids (PAM) smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
