"""Shewhart control charts on the real Qt window:
``python -m trama_qt.control_chart_smoke FOLDER [--dark] [--size 1024x768]``, or from the portable
``Trama.exe --smoke FOLDER --only qt-control-chart [--theme dark] [--size 1024x768]``.

Conventions of ``python -m trama_qt --smoke``: the real screen, preferences in a temporary folder, synthetic data
only, English then Italian. In each language the window gets the two delivered worksheets (individuali,
sottogruppi) and three sheets of edge cases: a value exactly on the upper limit with a blank middle row (bordi), a
constant reference (costante) and a reference that comes back after the monitoring (intercalata). It opens the
command from the Analyze menu, has the same level as reference and monitoring refused in the dialog before any table
is built, records both pages and the X̄–R fields, checks Tab, F1 and Enter, then runs I–MR (with the run rule) and
X̄–R (n = 3). In the first language the Limits, Points and Omitted rows sheets of both runs are exported from the
window as CSV, read back into the verifier's JSON (``risultato-finestra.json``) and checked against ``atteso.json``.

Then: every shown digit of the limits; the two linked charts (values and dispersion) with the same sequence axis and
the gap marked at position 11; a point of each chart selected and its worksheet rows opened, also after the worksheet
is reordered (by identity); the charts and a layout of both exported as PNG, SVG and PDF, the gap found between its
neighbours in the SVG; a monitoring edit that keeps the limits identical and a reference edit that recalculates them
once, with undo and redo; the edge cases; the project saved and reopened with identical sheets and recipe; 50,000
individual values (time of the calculation, of each chart, of a monitoring edit and of its undo).

Writes into FOLDER: ``<lang>-*.png``; in the first language also the exported CSV, PNG, SVG and PDF files,
``risultato-finestra.json`` and ``carte-di-controllo.alab``; ``report.txt`` and ``status.txt``. Exit code 0 on PASS.
"""
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time
import traceback
from unittest import mock

import numpy as np
import pandas as pd
from PySide6 import __version__ as PYSIDE_VERSION
from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtWidgets import QDialog, QFileDialog

from analisi import control_chart as cc
from analisi import control_chart_plot as plot

from .smoke import LANGUAGES, Smoke

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tests" / "data" / "control_chart"
SHEETS = ("individuali", "sottogruppi")
BIG_ROWS = 50_000


def _module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _choose(box, value):
    box.setCurrentIndex(box.findData(value))


def fill(dialog, options):
    """A recipe through the widgets of the editor; the phase before its levels, the chart before its fields."""
    editor = dialog.control_chart
    if cc.CHART in options:
        _choose(editor.chart, options[cc.CHART])
    for name, box in ((cc.VALUES, editor.values), (cc.PHASE, editor.phase)):
        if name in options:
            _choose(box, options[name])
    for name, box in editor.levels.items():
        if name in options:
            _choose(box, options[name])
    if cc.ORDER in options:
        _choose(editor.order, options[cc.ORDER] or cc.SHEET_ORDER)
    if cc.ID in options:
        _choose(editor.identifier, options[cc.ID] or "")
    if cc.SUBGROUP in options:
        _choose(editor.subgroup, options[cc.SUBGROUP])
    if cc.SIZE in options:
        editor.size.setValue(int(options[cc.SIZE]))
    if cc.RULE8 in options:
        editor.rule8.setChecked(bool(options[cc.RULE8]))


def edge_frames(upper):
    """bordi: a value exactly on the upper limit of the delivered reference, a blank middle row and a value just above;
    costante: a constant reference; intercalata: the reference comes back after a monitoring row."""
    reference = [10., 11., 10., 9., 10., 11., 9., 10.]
    bordi = pd.DataFrame({"id": [f"B{row:02d}" for row in range(1, 13)],
                          "Fase": ["base"] * 8 + ["monitoraggio"] * 4,
                          "Valore": reference + [upper, None, np.nextafter(upper, np.inf), 10.]})
    costante = pd.DataFrame({"id": [f"K{row}" for row in range(1, 8)], "Fase": ["base"] * 6 + ["monitoraggio"],
                             "Valore": [5.] * 6 + [5.5]})
    intercalata = pd.DataFrame({"id": [f"X{row}" for row in range(1, 7)],
                                "Fase": ["base", "base", "monitoraggio", "base", "monitoraggio", "monitoraggio"],
                                "Valore": [10., 11., 10., 9., 10., 11.]})
    return {"bordi": bordi, "costante": costante, "intercalata": intercalata}


def big_frame(rows=BIG_ROWS):
    rng = np.random.default_rng(20261209)
    values = rng.normal(50, 2, size=rows).round(4)
    values[rows // 3::997] = np.nan  # a gap every 997 rows of the monitoring
    reference = rows // 5
    return pd.DataFrame({"ID": [f"r{row:05d}" for row in range(1, rows + 1)],
                         "Fase": ["base"] * reference + ["monitoraggio"] * (rows - reference), "Valore": values})


def _svg_xs(svg, gid):
    """x of the markers in the group ``gid`` of a matplotlib SVG."""
    match = re.search(rf'<g id="{re.escape(gid)}">(.*?)</g>\s*</g>', svg, re.S)
    if match is None:
        return []
    return [float(value) for value in re.findall(r'<use [^>]*?x="([-0-9.e]+)"', match.group(1))]


class ControlChartSmoke(Smoke):
    def __init__(self, folder, dark=False, size=None):
        super().__init__(folder)
        self.dark = dark
        self.size = size
        self.saved = None
        self.reference = None
        self.adapter = _module("control_chart_adapter_smoke", ROOT / "tests" / "control_chart_adapter.py")
        self.upper = float(self.adapter.engine_tables(cc.IMR)[cc.LIMITS]["UCL"].iloc[0])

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

    def index_of(self, run):
        return next(position for position, item in enumerate(self.window.project.runs) if item is run)

    def charts_of(self, run):
        """The two linked charts of an analysis, values first."""
        found = {child.method: child for child in self.window.project.runs
                 if getattr(child, "source", None) is not None and child.source.analysis_id == run.uid}
        return [found.get(method) for method in plot.METHODS]

    # -- the dialog ----------------------------------------------------------------------------------------------
    def first_dialog(self, dialog):
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication
        from .shortcuts_dialog import ShortcutsDialog
        editor = dialog.control_chart
        proposal = dialog.options()
        self.expect(proposal.get(cc.VALUES) == "Valore" and proposal.get(cc.PHASE) == "Fase"
                    and proposal.get(cc.REFERENCE) == "base" and proposal.get(cc.MONITORING) == "monitoraggio"
                    and proposal.get(cc.ID) == "id" and proposal[cc.CHART] == cc.IMR, f"the dialog proposed {proposal}")
        self.expect(editor.subgroup.isHidden() and editor.size.isHidden(), "I–MR shows the subgroup fields")
        self.shot(dialog, "dialog-data")
        fill(dialog, {cc.MONITORING: "base"})
        with mock.patch.object(cc, "tables", side_effect=AssertionError("tables built in the dialog")):
            dialog.accept()
        self.expect(dialog.result is None and self.window.job is None and dialog.error_field == cc.MONITORING,
                    "the same level as reference and monitoring reached the worker")
        self.shot(dialog, "dialog-same-level")
        self.note(f"refused in the dialog: {dialog.banner.text()}")
        fill(dialog, {cc.MONITORING: "monitoraggio"})
        self.expect(not dialog.banner.isVisible(), "the correction did not clear the banner")
        fill(dialog, {cc.CHART: cc.XBAR})
        self.expect(not editor.subgroup.isHidden() and not editor.size.isHidden(), "X̄–R hides the subgroup fields")
        self.shot(dialog, "dialog-subgroups")
        fill(dialog, {cc.CHART: cc.IMR})
        dialog.tabs.setCurrentIndex(1)
        fill(dialog, {cc.RULE8: True})
        self.shot(dialog, "dialog-options")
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
        editor.rule8.setFocus()
        QTest.keyClick(editor.rule8, Qt.Key.Key_Return)
        self.expect(dialog.result is not None, f"Enter did not run the analysis: {dialog.banner.text()!r}")
        return dialog.result is not None

    def analyse(self, sheet, options, refused=None):
        window = self.window
        window.open_sheet(("data", sheet))
        outcome = {}

        def script(dialog):
            fill(dialog, options)
            dialog.accept()
            outcome["field"], outcome["text"] = dialog.error_field, dialog.banner.text()
            if refused is not None:
                self.shot(dialog, f"dialog-refused-{sheet}")
            return refused is None

        before = len(window.project.runs)
        self.ask(window.actions["control_chart"].trigger, script)
        self.wait()
        if refused is not None:
            self.expect(outcome.get("field") == refused and len(window.project.runs) == before,
                        f"{sheet}: not refused on {refused}: {outcome}")
            self.note(f"{sheet} refused in the dialog: {outcome.get('text')}")
            return None
        run = next(item for item in reversed(window.project.runs) if item.method == cc.METHOD)
        self.expect(run.calculation_error is None and run.result is not None,
                    f"{sheet} not calculated: {run.calculation_error}")
        self.expect(all(chart is not None and chart.result is not None for chart in self.charts_of(run)),
                    f"{sheet}: the two linked charts are missing")
        return run

    # -- results ---------------------------------------------------------------------------------------------------
    def exported(self, run, sheet, stem):
        window = self.window
        window.open_sheet(("result", self.index_of(run)))
        window.result_tabs.setCurrentIndex(list(run.result.tables).index(sheet))
        path = self.folder / f"{stem}.csv"
        self.save_as(window.export, path)
        return self.adapter.read_csv(path)

    def verify(self, runs, first):
        tables = {}
        for chart, run in runs.items():
            stem = {cc.IMR: "imr", cc.XBAR: "xbar"}[chart]
            tables[chart] = ({sheet: self.exported(run, sheet, f"{stem}-{sheet.split()[-1].lower()}")
                              for sheet in self.adapter.SHEETS} if first else run.result.tables)
        found = self.adapter.candidate(tables[cc.IMR], tables[cc.XBAR])
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
        verifier = _module("control_chart_verifier", DATA / "verifica.py")
        try:
            verifier.compare(expected, found, "risultati")
        except ValueError as error:
            self.problem(f"verifier on the {'exported' if first else 'window'} tables: {error}")
        else:
            self.note(f"verifier on the {'CSV exported from the window' if first else 'window tables'}: PASS")
        if first:
            path = self.folder / "risultato-finestra.json"
            path.write_text(json.dumps(found, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    def digits(self, run):
        """The shown limits keep every stored digit."""
        window = self.window
        window.open_sheet(("result", self.index_of(run)))
        tables = run.result.tables
        window.result_tabs.setCurrentIndex(list(tables).index(cc.LIMITS))
        model = window.result_tabs.currentWidget().model()
        frame = tables[cc.LIMITS]
        for row in range(len(frame)):
            for name in ("Center", "LCL", "UCL", "Sigma"):
                if name not in frame.columns:
                    continue
                value = float(frame[name].iloc[row])
                if not np.isfinite(value):
                    continue
                shown = model.display_text(row, list(frame.columns).index(name) + 1).replace(",", ".")
                self.expect(shown in (repr(value), str(int(value)) if value.is_integer() else ""),
                            f"{name} row {row + 1} shown as {shown!r}, stored {value!r}")

    def charts(self, run, tag, first):
        """Both linked charts: the same axis, the gap at 11, a point selected, its rows opened, exports."""
        from .window import export_graph
        window = self.window
        values, spread = self.charts_of(run)
        limits = set()
        for chart, name in ((values, "values"), (spread, "dispersion")):
            window.open_sheet(("graph", self.index_of(chart)))
            self.wait()
            figure = chart.result.figure
            axes = figure.axes[0]
            limits.add(tuple(axes.get_xlim()))
            gaps = [line for line in axes.lines if line.get_gid() == plot.GID_GAPS]
            if tag == "imr":
                self.expect(gaps and gaps[0].get_xdata().tolist() == [11.0], f"{name}: the gap is not at 11")
            self.shot(window, f"{tag}-{name}")
            if first:
                for suffix in ("png", "svg", "pdf"):
                    self.save_as(window.export, self.folder / f"{tag}-{name}.{suffix}")
                svg = (self.folder / f"{tag}-{name}.svg").read_text(encoding="utf-8")
                pdf = (self.folder / f"{tag}-{name}.pdf").read_bytes()
                self.expect(plot.GID_SELECTED not in svg, f"{tag}-{name}.svg: the selection ring is exported")
                self.expect(pdf.startswith(b"%PDF"), f"{tag}-{name}.pdf is not a PDF")
                if tag == "imr":
                    gap = _svg_xs(svg, plot.GID_GAPS)
                    near = sorted(_svg_xs(svg, plot.GID_POINTS) + _svg_xs(svg, plot.GID_BEYOND)
                                  + _svg_xs(svg, plot.GID_RUN))
                    self.expect(len(gap) == 1 and near and any(a < gap[0] < b for a, b in zip(near, near[1:])),
                                f"{tag}-{name}.svg: the gap marker is not between its neighbours ({gap})")
        self.expect(len(limits) == 1, f"the two charts do not share the axis: {limits}")
        # A point of the values chart, then its worksheet rows.
        window.open_sheet(("graph", self.index_of(values)))
        page = window.page
        meta = getattr(values.result.figure, plot.ATTR_DATA)
        target = meta["points"].index("I10" if tag == "imr" else "E")
        page.control_chart_select(target)
        self.expect(meta["points"][target] in page.control_chart_banner.text(), "the banner does not name the point")
        self.shot(window, f"{tag}-selected")
        page.control_chart_show_rows()
        self.app.processEvents()
        rows = sorted({index.row() for index in window.sheet.selectionModel().selectedRows()})
        self.expect(rows == ([9] if tag == "imr" else [12, 13, 14]), f"{tag}: point rows selected {rows}")
        self.shot(window, f"{tag}-rows")
        if first and tag == "imr":
            from analisi.presentation import Layout
            layout = Layout("Carte", 1, [values.reference, spread.reference], axis_alignment="x")
            window.project.layouts.append(layout)
            for suffix in ("png", "svg", "pdf"):
                window.project.export_layout(layout, self.folder / f"layout.{suffix}")
            layout_svg = (self.folder / "layout.svg").read_text(encoding="utf-8")
            self.expect((self.folder / "layout.pdf").read_bytes().startswith(b"%PDF")
                        and plot.GID_GAPS in layout_svg, "the layout export lost the gap")
            self.expect(plot.GID_SELECTED not in layout_svg, "the selection ring is in the layout export")
            window.project.layouts.remove(layout)
            figure = values.result.figure
            export_graph(figure, self.folder / "imr-values-copy.png")
            self.note("charts and a layout of both exported as PNG, SVG and PDF; the gap of the SVG lies between "
                      "positions 10 and 12")

    def reorder(self, run):
        """After the worksheet is reordered, a point still opens its own row (identity, not place)."""
        window = self.window
        window.open_sheet(("data", "individuali"))
        window.sheet.select_block(16, 0, 16, 2, current_row=16, current_col=0)
        window.move_rows(16, 17, 12)  # I17 above I13, inside the monitoring
        self.wait()
        frame = window.project.tables["individuali"].raw
        self.expect(frame["id"].iloc[12] == "I17", "the row did not move")
        values, _spread = self.charts_of(run)
        window.open_sheet(("graph", self.index_of(values)))
        self.wait()
        meta = getattr(values.result.figure, plot.ATTR_DATA)
        for label in ("I17", "I13"):
            window.open_sheet(("graph", self.index_of(values)))
            window.page.control_chart_select(meta["points"].index(label))
            window.page.control_chart_show_rows()
            self.app.processEvents()
            rows = sorted({index.row() for index in window.sheet.selectionModel().selectedRows()})
            self.expect(len(rows) == 1 and window.project.tables["individuali"].raw["id"].iloc[rows[0]] == label,
                        f"after the reorder {label} selected rows {rows}")
        self.shot(window, "reordered-rows")
        window.undo()
        self.wait()
        self.expect(window.project.tables["individuali"].raw["id"].iloc[12] == "I13", "undo did not restore the order")
        self.note("after a reorder the points open their own rows; undo restored the order")

    def edits(self, run):
        """A monitoring edit keeps the limits; a reference edit recalculates them once; undo and redo."""
        window = self.window
        limits = lambda: run_now().result.tables[cc.LIMITS].copy()  # noqa: E731
        run_now = lambda: next(item for item in window.project.runs if item.uid == run.uid)  # noqa: E731
        point = lambda label: run_now().result.tables[cc.POINTS].set_index("Point").loc[label]  # noqa: E731
        before = limits()
        with mock.patch.object(cc, "calculate", wraps=cc.calculate) as traced:
            window.open_sheet(("data", "individuali"))
            started = time.perf_counter()
            window.edit_cell("individuali", 11, 2, "10.9")  # I12, monitoring
            self.wait()
            monitoring = time.perf_counter() - started
            self.expect(traced.call_count == 1, f"a monitoring edit calculated {traced.call_count} times")
        self.expect(float(point("I12")["Individual value"]) == 10.9, "the monitoring point did not change")
        pd.testing.assert_frame_equal(limits(), before, check_exact=True)
        with mock.patch.object(cc, "calculate", wraps=cc.calculate) as traced:
            window.open_sheet(("data", "individuali"))
            window.edit_cell("individuali", 0, 2, "12")  # I01, reference
            self.wait()
            self.expect(traced.call_count == 1, f"a reference edit calculated {traced.call_count} times")
        self.expect(float(limits()["Center"].iloc[0]) == 10.25, "the reference edit did not move the center")
        started = time.perf_counter()
        window.undo()
        self.wait()
        undo = time.perf_counter() - started
        pd.testing.assert_frame_equal(limits()[["Center", "LCL", "UCL"]], before[["Center", "LCL", "UCL"]],
                                      check_exact=True)
        window.undo(redo=True)
        self.wait()
        self.expect(float(limits()["Center"].iloc[0]) == 10.25, "redo did not restore the reference edit")
        window.undo()
        self.wait()
        window.undo()
        self.wait()
        pd.testing.assert_frame_equal(limits(), before, check_exact=True)
        self.expect(float(point("I12")["Individual value"]) == 10.1, "undo did not restore I12")
        self.note(f"monitoring edit {monitoring:.3f} s with identical limits; reference edit recalculated once; "
                  f"undo {undo:.3f} s; redo and undo back to the delivered values")

    def edges(self):
        window = self.window
        base = {cc.CHART: cc.IMR, cc.VALUES: "Valore", cc.PHASE: "Fase", cc.REFERENCE: "base",
                cc.MONITORING: "monitoraggio", cc.ID: "id", cc.ORDER: cc.SHEET_ORDER, cc.RULE8: False}
        run = self.analyse("bordi", base)
        points = run.result.tables[cc.POINTS].set_index("Point")
        self.expect(float(points.loc["B09", "Individual value"]) == self.upper
                    and points.loc["B09", "Value signal"] == "" and points.loc["B11", "Value signal"] == cc.ABOVE,
                    "a value on the limit is a signal, or the next float is not")
        self.expect(points.loc["B10", "Status"] == cc.GAP and pd.isna(points.loc["B11", "Moving range"]),
                    "the blank middle row is not a gap that breaks the moving range")
        window.open_sheet(("result", self.index_of(run)))
        window.result_tabs.setCurrentIndex(list(run.result.tables).index(cc.POINTS))
        self.shot(window, "edge-on-limit")
        constant = self.analyse("costante", base)
        limits = constant.result.tables[cc.LIMITS]
        self.expect(limits["Note"].iloc[0] == cc.DEGENERATE and constant.result.notices == (cc.DEGENERATE_NOTICE,),
                    "a constant reference has no degenerate warning")
        window.open_sheet(("result", self.index_of(constant)))
        window.result_tabs.setCurrentIndex(list(constant.result.tables).index(cc.LIMITS))
        self.shot(window, "edge-constant")
        self.analyse("intercalata", base, refused=cc.PHASE)
        self.note("value on the limit not a signal; blank middle row a gap; constant reference degenerate with its "
                  "warning; a reference after the monitoring refused in the dialog")

    def big(self):
        window = self.window
        window.project.add_tables({"grande": big_frame()})  # after the save: the project file stays small
        started = time.perf_counter()
        run = self.analyse("grande", {cc.CHART: cc.IMR, cc.VALUES: "Valore", cc.PHASE: "Fase", cc.REFERENCE: "base",
                                      cc.MONITORING: "monitoraggio", cc.ID: "ID", cc.RULE8: True})
        total = time.perf_counter() - started
        times = []
        for chart in self.charts_of(run):
            started = time.perf_counter()
            window.open_sheet(("graph", self.index_of(chart)))
            self.wait()
            self.app.processEvents()
            times.append(time.perf_counter() - started)
        self.shot(window, "big-dispersion")
        before = run.result.tables[cc.LIMITS].copy()
        started = time.perf_counter()
        window.open_sheet(("data", "grande"))
        window.edit_cell("grande", BIG_ROWS - 1, 2, "60")
        self.wait()
        edit = time.perf_counter() - started
        current = next(item for item in window.project.runs if item.uid == run.uid)
        pd.testing.assert_frame_equal(current.result.tables[cc.LIMITS], before, check_exact=True)
        started = time.perf_counter()
        window.undo()
        self.wait()
        undo = time.perf_counter() - started
        self.note(f"{BIG_ROWS:,} values: dialog + calculation {total:.2f} s, values chart {times[0]:.2f} s, "
                  f"dispersion chart {times[1]:.2f} s, monitoring edit {edit:.2f} s (limits identical), "
                  f"undo {undo:.2f} s")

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
            window.project.add_tables({**{name: self.adapter.frame(name) for name in SHEETS},
                                       **edge_frames(self.upper)})
            window.project.dirty = False
            window.open_sheet(("data", "individuali"))
            self.ask(window.actions["control_chart"].trigger, self.first_dialog)
            self.wait()
            imr = next(item for item in reversed(window.project.runs) if item.method == cc.METHOD)
            self.expect(imr.calculation_error is None and imr.options.get(cc.RULE8) is True,
                        f"not calculated: {imr.calculation_error}")
            xbar = self.analyse("sottogruppi", self.adapter.RECIPES[cc.XBAR])
            self.expect(len(window.project.runs) == 6, f"{len(window.project.runs)} sheets after two analyses")
            self.verify({cc.IMR: imr, cc.XBAR: xbar}, first)
            for run in (imr, xbar):
                self.digits(run)
            tables = imr.result.tables
            self.expect(list(tables) == list(cc.SHEETS), f"sheets {list(tables)}")
            window.open_sheet(("result", self.index_of(imr)))
            for position, _name in enumerate(tables):
                window.result_tabs.setCurrentIndex(position)
                self.shot(window, f"imr-page-{position + 1}")
            window.open_sheet(("result", self.index_of(xbar)))
            window.result_tabs.setCurrentIndex(list(xbar.result.tables).index(cc.OMITTED))
            self.shot(window, "xbar-omitted")
            self.charts(imr, "imr", first)
            self.charts(xbar, "xbar", first)
            if first:
                self.reference = {self._identity(run): {name: frame.copy() for name, frame in run.result.tables.items()}
                                  for run in window.project.runs if run.method == cc.METHOD}
                self.saved = self.folder / "carte-di-controllo.alab"
                window.project.save(self.saved)
                self.reopen()
            self.reorder(imr)
            self.edits(imr)
            self.edges()
            self.big()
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
            for position, reopened in enumerate(other.project.runs):
                other.open_sheet(("graph" if reopened.method in plot.METHODS else "result", position))
                self.wait(other)
                reopened = other.project.runs[position]
                reference = self.reference.get(self._identity(reopened))
                if reference is None:
                    continue
                found += 1
                for name, frame in reference.items():
                    try:
                        pd.testing.assert_frame_equal(reopened.result.tables[name], frame, obj=name, check_exact=True)
                    except AssertionError as error:
                        self.problem(f"reopened run {position + 1} {name} differs: {error}")
            self.expect(found == 2, f"{found} analyses reopened with the same recipe")
            self.note(f"reopened and recalculated in {time.perf_counter() - started:.2f} s, identical sheets and "
                      f"recipes (phase, order, mapping, chart, n, rule)")
            chart = next(position for position, run in enumerate(other.project.runs) if run.method in plot.METHODS)
            other.open_sheet(("graph", chart))
            self.wait(other)
            self.shot(other, "reopened-chart")
        finally:
            other.project.dirty = False
            other.close()
            other.deleteLater()
            self.app.processEvents()

    def report(self):
        screen = self.app.primaryScreen()
        geometry = screen.availableGeometry() if screen else QRect()
        lines = [f"Trama Qt · Control charts smoke · PySide6 {PYSIDE_VERSION} · platform "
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
    smoke = ControlChartSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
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
        print("Usage: python -m trama_qt.control_chart_smoke FOLDER [--dark] [--size 1024x768]")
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
    print(f"Control charts smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
