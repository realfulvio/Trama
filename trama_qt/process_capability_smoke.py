"""Process capability on the real Qt window:
``python -m trama_qt.process_capability_smoke FOLDER [--dark] [--size 1024x768]``, or from the portable
``Trama.exe --smoke FOLDER --only qt-process-capability [--theme dark] [--size 1024x768]``.

Conventions of ``python -m trama_qt --smoke``: the real screen, preferences in a temporary folder, synthetic data
only, English then Italian. In each language the window gets the delivered worksheets lotti, ripetuti and singoli and a sheet of four equal values (costante). It
opens the command from the Analyze menu, has a recipe without limits and one with LSL above USL refused in the dialog
before any table is built (the field marked and focused), types the limits with the separator of the language, checks
Tab, F1 and Enter, then runs the delivered cases: base (lotti, LSL 8, USL 14), solo_superiore (lotti, USL 10),
variabilita_nulla (ripetuti), singoli (singoli), and modifica, reached by editing L34 of lotti from 16 to 13 in the
worksheet. The verifier's JSON is read from the tables of the window and from the elements of the linked histogram
(the mean line, the two curves' SDs); in the first language from the CSV exported from the window instead, written as
``finestra.json`` and checked by the delivered ``verifica.py``, also when running from the packaged executable.

Then: every shown digit of the summary and of the indices, a copied index with all its digits; the histogram (spec
lines, the two curves told apart by the line style, a limit off scale, the curves left out when an SD is zero or not
estimable) exported as PNG, SVG and PDF, also in a layout; a redraw and a change of the unit that do not compute the
statistics again; a limit changed (statistics reused, counted), a limit typed and then Cancel (nothing changes), the
previous limit typed back (identical tables); a discarded row and an out-of-specification row that open their
worksheet row, also after the worksheet is reordered; an excluded measurement; one Undo after the edit, Redo; the
project saved, closed and reopened with identical sheets and recipes; the delivered load sample (50,000 rows, 7,001
subgroups not adjacent and of different sizes): open, first calculation, drawing, limit change, edit and its Undo.

Writes into FOLDER: ``<lang>-*.png``; in the first language also the exported CSV, PNG, SVG and PDF files,
``finestra.json`` and ``capacita-di-processo.alab``; ``report.txt`` and ``status.txt``. Exit code 0 on PASS.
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

import pandas as pd
from PySide6 import __version__ as PYSIDE_VERSION
from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtWidgets import QDialog, QFileDialog

from analisi import process_capability as pc
from analisi import process_capability_plot as plot

from .smoke import LANGUAGES, Smoke

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tests" / "data" / "process_capability"
SHEETS = ("lotti", "ripetuti", "singoli")
CONSTANT = pd.DataFrame({"ID": ["K1", "K2", "K3", "K4"], "Lotto": [1, 1, 2, 2], "Misura": [10.0] * 4})
EXPORTED = (pc.SUMMARY, pc.INDICES, pc.DISCARDED)  # what the verifier's JSON reads


def _module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _choose(box, value):
    box.setCurrentIndex(box.findData(value))


def fill(dialog, options):
    """A recipe through the widgets of the editor; a limit or unit absent from ``options`` is left as it is, None
    empties it. Limits are typed with the separator of the language."""
    from .process_capability_dialog import shown_number
    editor = dialog.process_capability
    for name, box in ((pc.VALUES, editor.values), (pc.SUBGROUP, editor.subgroup), (pc.ID, editor.identifier)):
        if name in options:
            _choose(box, options[name] or "")
    for name, edit in editor.limits.items():
        if name in options:
            edit.setText(shown_number(options[name]))
            edit.textEdited.emit(edit.text())
    if pc.UNIT in options:
        editor.unit.setText(options[pc.UNIT] or "")
    if pc.HISTOGRAM in options:
        editor.histogram.setChecked(bool(options[pc.HISTOGRAM]))


def graph_elements(figure):
    """The mean as drawn (its line), the two SDs the graph holds (a curve is left out when its SD is zero or not
    estimable, the SD stays in the graph's data) and the curves actually drawn."""
    meta = getattr(figure, plot.ATTR_DATA)
    lines = {line.get_gid(): line for axes in figure.axes for line in axes.lines}
    mean = lines.get(plot.GID_MEAN)
    return {"mean": float(mean.get_xdata()[0]) if mean is not None else None,
            "within": meta["within"], "overall": meta["overall"],
            "curves": [gid for gid in (plot.GID_WITHIN, plot.GID_OVERALL) if gid in lines], "meta": meta}


class CapabilitySmoke(Smoke):
    def __init__(self, folder, dark=False, size=None):
        super().__init__(folder)
        self.dark = dark
        self.size = size
        self.saved = None
        self.reference = None
        self.adapter = _module("process_capability_adapter_smoke", ROOT / "tests" / "process_capability_adapter.py")
        self.expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
        self.verifier = _module("process_capability_verifier", DATA / "verifica.py")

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
        return next(position for position, item in enumerate(self.window.project.runs) if item.uid == run.uid)

    def current(self, run, window=None):
        return next(item for item in (window or self.window).project.runs if item.uid == run.uid)

    def histogram_of(self, run):
        return next((child for child in self.window.project.runs if child.method == plot.METHOD
                     and getattr(child, "source", None) is not None and child.source.analysis_id == run.uid), None)

    def drawn(self, run):
        """Open the linked histogram of ``run`` (drawn now if it was not) and return its elements."""
        chart = self.histogram_of(run)
        if not self.expect(chart is not None, f"{run.title}: no linked histogram"):
            return None
        self.window.open_sheet(("graph", self.index_of(chart)))
        self.wait()
        chart = self.histogram_of(run)
        return graph_elements(chart.result.figure)

    # -- the dialog ----------------------------------------------------------------------------------------------
    def first_dialog(self, dialog):
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication
        from .shortcuts_dialog import ShortcutsDialog
        editor = dialog.process_capability
        proposal = dialog.options()
        self.expect(proposal.get(pc.VALUES) == "Misura" and proposal.get(pc.SUBGROUP) == "Lotto"
                    and proposal.get(pc.ID) == "ID" and pc.LSL not in proposal and pc.USL not in proposal,
                    f"the dialog proposed {proposal}")
        self.shot(dialog, "dialog-data")
        with mock.patch.object(pc, "tables", side_effect=AssertionError("tables built in the dialog")):
            dialog.accept()
            self.expect(dialog.result is None and self.window.job is None and dialog.error_field == pc.LSL
                        and dialog.tabs.currentIndex() == 1 and editor.limits[pc.LSL].property("invalid")
                        and dialog.focusWidget() is editor.limits[pc.LSL], "a recipe without limits was not refused "
                        f"on LSL: {dialog.error_field}, {dialog.banner.text()!r}")
            self.shot(dialog, "dialog-no-limit")
            self.note(f"refused in the dialog: {dialog.banner.text()}")
            fill(dialog, {pc.LSL: 14.0, pc.USL: 8.0})
            self.expect(not dialog.banner.isVisible() and not editor.limits[pc.LSL].property("invalid"),
                        "typing a limit did not clear the error")
            dialog.accept()
            self.expect(dialog.result is None and dialog.error_field == pc.USL
                        and editor.limits[pc.USL].property("invalid"), "LSL above USL was not refused on USL")
            self.shot(dialog, "dialog-order")
            self.note(f"refused in the dialog: {dialog.banner.text()}")
        separator = "," if self.language == "it" else "."
        editor.limits[pc.LSL].setText(f"8{separator}0")
        editor.limits[pc.LSL].textEdited.emit(editor.limits[pc.LSL].text())
        editor.limits[pc.USL].setText("14")
        editor.unit.setText("mm")
        options = dialog.options()
        self.expect(options.get(pc.LSL) == 8.0 and options.get(pc.USL) == 14.0,
                    f"limits typed as 8{separator}0 and 14 read as {options.get(pc.LSL)!r}, {options.get(pc.USL)!r}")
        self.shot(dialog, "dialog-specification")
        editor.limits[pc.LSL].setFocus()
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
        editor.unit.setFocus()
        QTest.keyClick(editor.unit, Qt.Key.Key_Return)
        self.expect(dialog.result is not None, f"Enter did not run the analysis: {dialog.banner.text()!r}")
        return dialog.result is not None

    def analyse(self, sheet, options):
        window = self.window
        window.open_sheet(("data", sheet))
        outcome = {}

        def script(dialog):
            fill(dialog, {pc.LSL: None, pc.USL: None, **options})
            dialog.accept()
            outcome["field"], outcome["text"] = dialog.error_field, dialog.banner.text()
            return True

        self.ask(window.actions["process_capability"].trigger, script)
        self.wait()
        run = next(item for item in reversed(window.project.runs) if item.method == pc.METHOD)
        self.expect(run.calculation_error is None and run.result is not None,
                    f"{sheet} not calculated: {run.calculation_error} {outcome}")
        return run

    def change(self, run, options, accept=True):
        """Change parameters… of ``run`` with ``options`` typed, then Run (or Cancel)."""
        window = self.window
        window.open_sheet(("result", self.index_of(run)))

        def script(dialog):
            fill(dialog, options)
            if not accept:
                return False
            dialog.accept()
            return True

        self.ask(window.change_parameters, script)
        self.wait()
        return self.current(run)

    # -- results ---------------------------------------------------------------------------------------------------
    def exported(self, run, sheet, stem):
        window = self.window
        window.open_sheet(("result", self.index_of(run)))
        window.result_tabs.setCurrentIndex(list(run.result.tables).index(sheet))
        path = self.folder / f"{stem}.csv"
        self.save_as(window.export, path)
        return self.adapter.read_csv(path, index=sheet == pc.SUMMARY)

    def case(self, run, name, first):
        run = self.current(run)
        elements = self.drawn(run)
        if first:
            tables = {sheet: self.exported(run, sheet, f"{name}-{sheet.split()[-1].lower()}") for sheet in EXPORTED}
        else:
            tables = run.result.tables
        found = self.adapter.case(tables, elements)
        if not first:  # the copy read back from the CSV has no graph: the window values are compared as well
            found_table = self.adapter.case(run.result.tables)
            for key in ("media", "entro", "totale"):
                self.expect(found[key] == found_table[key] or (found[key] is None and found_table[key] is None),
                            f"{name}: {key} of the histogram {found[key]!r}, of the summary {found_table[key]!r}")
        return found

    def verify(self, found, first):
        found = {name: found[name] for name in self.expected}
        try:
            self.verifier.check(self.expected, found, "")
        except ValueError as error:
            self.problem(f"verifier on the {'CSV exported from' if first else 'tables of'} the window: {error}")
            return
        if first:
            path = self.folder / "finestra.json"
            path.write_text(json.dumps(found, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
            # In a portable build sys.executable is Trama.exe. Use the same verifier
            # directly and reload both files, including its duplicate-key checks.
            self.verifier.check(self.verifier.load(DATA / "atteso.json"), self.verifier.load(path), "")
            self.note(f"verifica.py finestra.json (exported CSV and histogram): PASS {len(found)}")
        else:
            self.note("verifier on the tables and histograms of the window: PASS")

    def digits(self, run):
        """The summary and the indices keep every stored digit on screen; a copied index keeps them too."""
        from PySide6.QtGui import QGuiApplication
        window = self.window
        window.open_sheet(("result", self.index_of(run)))
        tables = run.result.tables
        checked = 0
        for sheet in (pc.SUMMARY, pc.INDICES):
            window.result_tabs.setCurrentIndex(list(tables).index(sheet))
            view = window.result_tabs.currentWidget()
            model = view.model()
            frame = tables[sheet]
            column = list(frame.columns).index("Value") + 1
            for row in range(len(frame)):
                value = frame["Value"].iloc[row]
                if isinstance(value, str) or pd.isna(value):
                    continue
                value = float(value)
                shown = model.display_text(row, column).replace(",", ".").replace("−", "-")
                self.expect(shown == pc.number_text(value), f"{sheet} row {row + 1} shown as {shown!r}, "
                                                            f"stored {value!r}")
                checked += 1
        window.result_tabs.setCurrentIndex(list(tables).index(pc.INDICES))
        view = window.result_tabs.currentWidget()
        frame = tables[pc.INDICES]
        row = next(position for position in range(len(frame)) if frame["Dispersion"].iloc[position] == pc.WITHIN
                   and frame["Side"].iloc[position] == pc.WIDTH)
        view.setCurrentIndex(view.model().index(row, list(frame.columns).index("Value") + 1))
        view.selectionModel().select(view.currentIndex(), view.selectionModel().SelectionFlag.ClearAndSelect)
        view.copy()
        copied = QGuiApplication.clipboard().text().strip().replace(",", ".")
        self.expect(copied == repr(float(frame["Value"].iloc[row])), f"Cp copied as {copied!r}")
        self.note(f"{checked} values of the summary and indices shown with every digit; Cp copied as {copied}")

    def pages(self, run, tag):
        window = self.window
        window.open_sheet(("result", self.index_of(run)))
        for position, _name in enumerate(run.result.tables):
            window.result_tabs.setCurrentIndex(position)
            self.shot(window, f"{tag}-page-{position + 1}")

    def histogram(self, run, first):
        """The linked histogram: spec lines, two curves told apart by line style, exports, a layout, a redraw and a
        unit change that do not compute the statistics again."""
        window = self.window
        elements = self.drawn(run)
        chart = self.histogram_of(run)
        figure = chart.result.figure
        styles = {line.get_gid(): line.get_linestyle() for axes in figure.axes for line in axes.lines}
        self.expect(styles.get(plot.GID_WITHIN) != styles.get(plot.GID_OVERALL) and elements["curves"]
                    == [plot.GID_WITHIN, plot.GID_OVERALL], f"the two curves are not told apart: {styles}")
        legend = [text.get_text() for legend in figure.legends for text in legend.get_texts()]
        self.expect(any("2.6666666666666665" in text for text in legend) and any("8" in text for text in legend),
                    f"the legend lost digits: {legend}")
        self.shot(window, "histogram")
        if first:
            for suffix in ("png", "svg", "pdf"):
                self.save_as(window.export, self.folder / f"istogramma.{suffix}")
            svg = (self.folder / "istogramma.svg").read_text(encoding="utf-8")
            for gid in (plot.GID_WITHIN, plot.GID_OVERALL, plot.GID_LSL, plot.GID_USL, plot.GID_MEAN):
                self.expect(f'id="{gid}"' in svg, f"istogramma.svg has no {gid}")
            self.expect((self.folder / "istogramma.pdf").read_bytes().startswith(b"%PDF"), "the PDF is not a PDF")
            from analisi.presentation import Layout
            layout = Layout("Capacità", 1, [chart.reference])
            window.project.layouts.append(layout)
            try:
                for suffix in ("png", "svg", "pdf"):
                    window.project.export_layout(layout, self.folder / f"layout.{suffix}")
            finally:
                window.project.layouts.remove(layout)
            self.expect(plot.GID_WITHIN in (self.folder / "layout.svg").read_text(encoding="utf-8"),
                        "the layout SVG lost the curves")
            self.note("histogram exported as PNG, SVG and PDF and in a layout; spec lines, mean and both curves "
                      "found in the SVG")
        computed = pc.STATS["statistics"]
        with mock.patch.object(pc, "compute", wraps=pc.compute) as traced:
            window.open_sheet(("result", self.index_of(run)))
            window.open_sheet(("graph", self.index_of(self.histogram_of(run))))
            self.wait()
            redraw = traced.call_count
            reused = pc.STATS["reused"]
            started = time.perf_counter()
            changed = self.change(run, {pc.UNIT: "µm"})
            seconds = time.perf_counter() - started
            self.expect(traced.call_count == 0 and pc.STATS["statistics"] == computed
                        and pc.STATS["reused"] == reused + 1, f"a redraw or a unit change computed the statistics "
                                                              f"({traced.call_count}, {pc.STATS})")
        self.expect(redraw == 0, "a redraw computed the statistics")
        figure = self.histogram_of(changed).result.figure if self.histogram_of(changed).result else None
        if figure is None:
            figure = self.drawn(changed)["meta"] and self.histogram_of(changed).result.figure
        self.expect("µm" in figure.axes[0].get_xlabel(), f"the unit is not on the axis: {figure.axes[0].get_xlabel()}")
        self.change(changed, {pc.UNIT: "mm"})
        self.note(f"redraw and unit change (in {seconds:.3f} s) reused the statistics (counter {pc.STATS})")

    def limits(self, run):
        """A limit changed (statistics reused), typed and cancelled (nothing changes), typed back (identical)."""
        run = self.current(run)
        before = {name: frame.copy() for name, frame in run.result.tables.items()}
        computed, reused = pc.STATS["statistics"], pc.STATS["reused"]
        started = time.perf_counter()
        changed = self.change(run, {pc.USL: 15.0})
        seconds = time.perf_counter() - started
        self.expect(pc.STATS["statistics"] == computed and pc.STATS["reused"] == reused + 1,
                    f"a limit change computed the statistics: {pc.STATS}")
        self.expect(not changed.result.tables[pc.INDICES]["Value"].equals(before[pc.INDICES]["Value"]),
                    "a limit change did not change the indices")
        self.shot(self.window, "limit-changed")
        result = changed.result
        self.change(changed, {pc.USL: 99.0}, accept=False)
        after = self.current(run)
        self.expect(after.result is result and after.options[pc.USL] == 15.0, "Cancel changed the recipe or result")
        restored = self.change(after, {pc.USL: 14.0})
        for name, frame in before.items():
            try:
                pd.testing.assert_frame_equal(restored.result.tables[name], frame, obj=name, check_exact=True)
            except AssertionError as error:
                self.problem(f"the previous limit typed back: {name} differs: {error}")
        self.expect(pc.STATS["statistics"] == computed, "typing the limit back computed the statistics")
        self.note(f"USL 14 → 15 in {seconds:.3f} s with the statistics reused; Cancel kept recipe and result; 14 "
                  f"typed back gave identical sheets (computations {pc.STATS['statistics']}, reuses "
                  f"{pc.STATS['reused']})")

    def navigation(self, run):
        """A discarded row and an out-of-specification row open their worksheet row, also after a reorder."""
        window = self.window
        raw = lambda: window.project.tables["lotti"].raw  # noqa: E731

        def opened(title, position):
            window.open_sheet(("result", self.index_of(run)))
            tables = self.current(run).result.tables
            window.result_tabs.setCurrentIndex(list(tables).index(title))
            view = window.result_tabs.currentWidget()
            view.setCurrentIndex(view.model().index(position, 1))
            window.page.process_capability_rows_action.trigger()
            self.app.processEvents()
            rows = sorted({index.row() for index in window.sheet.selectionModel().selectedRows()})
            return [raw()["ID"].iloc[row] for row in rows]

        found = opened(pc.DISCARDED, 0)
        self.expect(found == ["L51"], f"the first discarded row opened {found}")
        outside = self.current(run).result.tables[pc.OUTSIDE]
        below = list(outside["Row identifier"]).index("L41")
        found = opened(pc.OUTSIDE, below)
        self.expect(found == ["L41"], f"the row below LSL opened {found}")
        self.shot(window, "outside-rows")
        window.open_sheet(("data", "lotti"))
        window.sheet.select_block(9, 0, 9, 2, current_row=9, current_col=0)
        window.move_rows(9, 10, 0)  # L41 to the top
        self.wait()
        self.expect(raw()["ID"].iloc[0] == "L41", "the row did not move")
        outside = self.current(run).result.tables[pc.OUTSIDE]
        found = opened(pc.OUTSIDE, list(outside["Row identifier"]).index("L41"))
        self.expect(found == ["L41"], f"after the reorder the row below LSL opened {found}")
        found = opened(pc.DISCARDED, 1)
        self.expect(found == ["L61"], f"after the reorder the second discarded row opened {found}")
        window.undo()
        self.wait()
        self.expect(raw()["ID"].iloc[9] == "L41", "undo did not restore the order")
        self.note("discarded and out-of-specification rows open their worksheet rows, also after a reorder; undo "
                  "restored the order")

    def edits(self, run, first):
        """L34 16 → 13 gives the modifica case; one Undo restores base, Redo modifica; an excluded measurement."""
        window = self.window
        run = self.current(run)
        before = {name: frame.copy() for name, frame in run.result.tables.items()}
        row = list(window.project.tables["lotti"].raw["ID"]).index("L34")
        with mock.patch.object(pc, "compute", wraps=pc.compute) as traced:
            window.open_sheet(("data", "lotti"))
            started = time.perf_counter()
            window.edit_cell("lotti", row, 2, "13")
            self.wait()
            edit = time.perf_counter() - started
            self.expect(traced.call_count == 1, f"the edit computed the statistics {traced.call_count} times")
        modifica = self.case(run, "modifica", first)
        started = time.perf_counter()
        window.undo()
        self.wait()
        undo = time.perf_counter() - started
        restored = self.current(run).result.tables
        for name, frame in before.items():
            try:
                pd.testing.assert_frame_equal(restored[name], frame, obj=name, check_exact=True)
            except AssertionError as error:
                self.problem(f"one Undo did not restore {name}: {error}")
        window.undo(redo=True)
        self.wait()
        self.expect(self.adapter.case(self.current(run).result.tables)["entro"] == self.expected["modifica"]["entro"],
                    "Redo did not give the modifica case back")
        window.undo()
        self.wait()
        # An excluded measurement: L41 leaves the calculation and is listed with its reason; Undo brings it back.
        window.open_sheet(("data", "lotti"))
        excluded = list(window.project.tables["lotti"].raw["ID"]).index("L41")
        window.sheet.select_block(excluded, 2, excluded, 2, current_row=excluded, current_col=2)
        window.toggle_exclusion()
        self.wait()
        tables = self.current(run).result.tables
        self.expect(int(tables[pc.SUMMARY].loc["Valid measurements N", "Value"]) == 9
                    and "L41" in list(tables[pc.DISCARDED]["Row identifier"]), "the excluded measurement is used")
        self.shot(window, "excluded")
        window.undo()
        self.wait()
        self.expect(int(self.current(run).result.tables[pc.SUMMARY].loc["Valid measurements N", "Value"]) == 10,
                    "undo did not bring the excluded measurement back")
        self.note(f"L34 16 → 13 in {edit:.3f} s (statistics computed once) gives modifica; one Undo ({undo:.3f} s) "
                  f"restores every sheet bit for bit; Redo and Undo again; an excluded measurement is listed and "
                  f"Undo brings it back")
        return modifica

    def degenerate(self, runs):
        window = self.window
        runs = {**runs, "costante": self.analyse("costante", self.adapter.BASE)}
        for name in ("variabilita_nulla", "singoli", "costante"):
            run = self.current(runs[name])
            elements = self.drawn(run)
            expected = [] if name == "costante" else [plot.GID_OVERALL]
            self.expect(elements["curves"] == expected, f"{name}: curves drawn {elements['curves']}")
            self.shot(window, f"{name}-histogram")
            window.open_sheet(("result", self.index_of(run)))
            window.result_tabs.setCurrentIndex(list(run.result.tables).index(pc.INDICES))
            self.shot(window, f"{name}-indices")
        far = self.analyse("lotti", {**self.adapter.BASE, pc.USL: 1000.0})
        elements = self.drawn(far)
        self.expect(elements["meta"]["shown"].get("usl") is False, "USL 1000 is drawn inside the axis")
        self.shot(window, "histogram-off-scale")
        self.note("within SD zero: no within curve, C indices not estimable; single measurements: the overall curve "
                  "only; all values equal: one bin, no curve; USL 1000 marked at the edge with its value in the legend")

    @staticmethod
    def generate_load(path):
        generator = _module("process_capability_load", DATA / "genera_carico.py")
        generator.generate(path)

    def big(self):
        """The delivered load sample through File → Open, the dialog, the histogram, a limit change, an edit."""
        window = self.window
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "carico.csv"
            self.generate_load(path)
            started = time.perf_counter()
            window.open_path(path)
            self.wait()
            opened = time.perf_counter() - started
        title = next(name for name in window.project.tables if name.startswith("carico"))
        pc.clear_cache()
        started = time.perf_counter()
        run = self.analyse(title, {pc.VALUES: "Misura", pc.SUBGROUP: "Lotto", pc.ID: "ID", pc.LSL: 7.0,
                                   pc.USL: 13.0, pc.UNIT: "mm", pc.HISTOGRAM: True})
        first = time.perf_counter() - started
        subgroups = run.result.tables[pc.SUBGROUPS]
        sizes = subgroups["n"].astype(int)
        self.expect(len(subgroups) == 7001 and sizes.min() != sizes.max()
                    and str(subgroups["Subgroup"].iloc[0]) == "17", "the load subgroups are not by key in the order "
                                                                    f"of first appearance: {subgroups.head(2)}")
        started = time.perf_counter()
        self.drawn(run)
        draw = time.perf_counter() - started
        self.shot(window, "load-histogram")
        computed = pc.STATS["statistics"]
        started = time.perf_counter()
        run = self.change(run, {pc.USL: 12.5})
        limit = time.perf_counter() - started
        self.expect(pc.STATS["statistics"] == computed, "the load limit change computed the statistics")
        before = run.result.tables[pc.INDICES].copy()
        window.open_sheet(("data", title))
        started = time.perf_counter()
        window.edit_cell(title, 49_999, 2, "20")
        self.wait()
        edit = time.perf_counter() - started
        started = time.perf_counter()
        window.undo()
        self.wait()
        undo = time.perf_counter() - started
        self.expect(self.current(run).result.tables[pc.INDICES].equals(before), "undo of the load edit")
        self.note(f"load 50,000 rows, 7,001 subgroups (sizes {sizes.min()}–{sizes.max()}, not adjacent): open "
                  f"{opened:.2f} s, dialog + first calculation {first:.2f} s, histogram {draw:.2f} s, limit change "
                  f"{limit:.2f} s (reused), edit {edit:.2f} s, Undo {undo:.2f} s")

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
        pc.clear_cache()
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
                                       "costante": CONSTANT.copy()})
            window.project.dirty = False
            window.open_sheet(("data", "lotti"))
            self.ask(window.actions["process_capability"].trigger, self.first_dialog)
            self.wait()
            runs = {"base": next(item for item in reversed(window.project.runs) if item.method == pc.METHOD)}
            for name in ("solo_superiore", "variabilita_nulla", "singoli"):
                sheet, recipe = self.adapter.CASES[name]
                runs[name] = self.analyse(sheet, recipe)
            self.expect(len(window.project.runs) == 8, f"{len(window.project.runs)} sheets after four analyses")
            self.expect(pc.LINKED not in runs["base"].options, "the linked-graph request stayed in the recipe")
            found = {name: self.case(run, name, first) for name, run in runs.items()}
            self.digits(self.current(runs["base"]))
            self.pages(self.current(runs["base"]), "base")
            self.histogram(runs["base"], first)
            self.limits(runs["base"])
            self.navigation(runs["base"])
            found["modifica"] = self.edits(runs["base"], first)
            self.verify(found, first)
            self.degenerate(runs)
            if first:
                self.reference = {self._identity(run): {name: frame.copy() for name, frame in run.result.tables.items()}
                                  for run in window.project.runs if run.method == pc.METHOD}
                self.saved = self.folder / "capacita-di-processo.alab"
                window.project.save(self.saved)
                self.reopen()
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
        self.window.project.dirty = False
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
                self.expect(reopened.calculation_error is None, f"reopened sheet {position + 1}: "
                                                                f"{reopened.calculation_error}")
                reference = self.reference.get(self._identity(reopened))
                if reference is None:
                    continue
                found += 1
                for name, frame in reference.items():
                    try:
                        pd.testing.assert_frame_equal(reopened.result.tables[name], frame, obj=name, check_exact=True)
                    except AssertionError as error:
                        self.problem(f"reopened run {position + 1} {name} differs: {error}")
            self.expect(found == len(self.reference), f"{found} of {len(self.reference)} analyses reopened with the "
                                                      "same recipe")
            self.note(f"saved, closed and reopened in {time.perf_counter() - started:.2f} s: {found} analyses with "
                      "identical recipes and sheets, histograms redrawn")
            chart = next(position for position, run in enumerate(other.project.runs) if run.method in plot.METHODS)
            other.open_sheet(("graph", chart))
            self.wait(other)
            self.shot(other, "reopened-histogram")
        finally:
            other.project.dirty = False
            other.close()
            other.deleteLater()
            self.app.processEvents()

    def report(self):
        screen = self.app.primaryScreen()
        geometry = screen.availableGeometry() if screen else QRect()
        lines = [f"Trama Qt · Process capability smoke · PySide6 {PYSIDE_VERSION} · platform "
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
    smoke = CapabilitySmoke(folder, dark, _size(size) if isinstance(size, str) else size)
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
        print("Usage: python -m trama_qt.process_capability_smoke FOLDER [--dark] [--size 1024x768]")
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
    print(f"Process capability smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
