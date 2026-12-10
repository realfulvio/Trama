"""Nested Gage R&R study on the real Qt window:
``python -m trama_qt.gage_rr_nested_smoke FOLDER [--dark] [--size 1024x768]``, or from the portable
``Trama.exe --smoke FOLDER --only qt-gage-rr-nested [--theme dark] [--size 1024x768]``.

Conventions of ``python -m trama_qt --smoke``: the real screen, preferences in a temporary folder, synthetic data
only, English then Italian. In each language the window gets the delivered worksheets (annidato, operatore-zero,
sbilanciato) and three built here: codici-distinti (the same study with codes that never recur), piatto-annidato
(every measurement equal) and, at the end, 50,000 measurements (10 operators × 500 parts × 10 replicates).

The command opens from the Analyze menu; Design = Nested changes the help text, the grid and the Model page; Tab, F1
and Enter are tried; the recurring codes are refused until the box is ticked; the limits 70 and 150 are typed. The
ANOVA, Variance components and Summary sheets are exported from the window as CSV (first language), read back into
the verifier's JSON (``risultato-finestra.json``) and checked with the delivered ``verifica.py``; in the second
language the window tables are checked. Then: every shown digit; sbilanciato refused at Hugo / P-03; distinct codes
run without the box; a zero total variance; the components and nested measurements graphs (part order changed
without the ANOVA, Hugo / P-02 opening its rows, also after the worksheet rows are moved; PNG, SVG and PDF without the
selection ring); an operator row of the Design sheet opening its rows; an edit with undo and redo; one measurement
excluded (not estimable) and undone; the project saved and reopened with identical sheets and recipes; the crossed
example project opened with its recipes, results and graphs unchanged; 50,000 measurements (dialog and calculation,
each graph, an edit, its undo).

Writes into FOLDER: ``<lang>-*.png``; in the first language also the exported CSV, PNG, SVG and PDF files,
``risultato-finestra.json`` and ``gage-rr-annidato.alab``; ``report.txt`` and ``status.txt``. Exit code 0 on PASS.
"""
import contextlib
import io
import os
from pathlib import Path
import sys
import tempfile
import time
import traceback
from unittest import mock

import numpy as np
import pandas as pd
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QDialog

from analisi import gage_rr as grr
from analisi import gage_rr_plot as plot

from .gage_rr_smoke import GageSmoke, _choose, _module, _text, fill as fill_crossed
from .smoke import LANGUAGES

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tests" / "data" / "gage_rr_nested"
DELIVERED = ("annidato", "operatore-zero", "sbilanciato")
VALUE_COLUMN = 4  # ID, Operatore, Pezzo, Replica, Misura
BIG = (10, 500, 10)
RECIPE = {grr.VALUES: "Misura", grr.PART: "Pezzo", grr.OPERATOR: "Operatore", grr.REPLICATE: "Replica", grr.ID: "ID",
          grr.DESIGN_TYPE: grr.NESTED, grr.LOCAL_CODES: True, grr.K: 6.0, grr.LSL: 70.0, grr.USL: 150.0}


def fill(dialog, options):
    """A recipe through the widgets of the editor: design first (it changes the page), then columns, model fields and
    the confirmation of the local part codes."""
    editor = dialog.gage_rr
    _choose(editor.design_box, options.get(grr.DESIGN_TYPE, grr.CROSSED))
    fill_crossed(dialog, options)
    if grr.LOCAL_CODES in options:
        editor.local_codes.setChecked(options[grr.LOCAL_CODES] is True)


def distinct_codes():
    frame = pd.read_csv(DATA / "dati" / "annidato.csv")
    frame["Pezzo"] = frame["Operatore"] + "-" + frame["Pezzo"]
    return frame


def flat():
    return pd.read_csv(DATA / "dati" / "annidato.csv").assign(Misura=12.5)


def big_frame(seed=148):
    """10 operators × 500 parts of their own (local codes P-001…P-500 under every operator) × 10 replicates."""
    operators, parts, trials = BIG
    rng = np.random.default_rng(seed)
    operator_effect = rng.normal(0, 0.8, operators)
    part_effect = rng.normal(0, 2.0, (operators, parts))
    rows = []
    for operator in range(operators):
        for part in range(parts):
            for trial in range(trials):
                rows.append((f"O{operator + 1:02d}/P-{part + 1:03d}/{trial + 1}", f"O{operator + 1:02d}",
                             f"P-{part + 1:03d}", trial + 1,
                             round(100 + operator_effect[operator] + part_effect[operator, part]
                                   + float(rng.normal(0, 0.5)), 4)))
    return pd.DataFrame(rows, columns=["ID", "Operatore", "Pezzo", "Replica", "Misura"])


class NestedSmoke(GageSmoke):
    def __init__(self, folder, dark=False, size=None):
        super().__init__(folder, dark, size)
        self.adapter = _module("gage_rr_nested_adapter_smoke", ROOT / "tests" / "gage_rr_nested_adapter.py")

    def graphs_of(self, run):
        """The two linked graphs of a nested study, components first."""
        found = {child.method: child for child in self.window.project.runs
                 if getattr(child, "source", None) is not None and child.source.analysis_id == run.uid}
        return [found.get(method) for method in plot.NESTED_METHODS]

    # -- the dialog ----------------------------------------------------------------------------------------------
    def first_dialog(self, dialog):
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication
        from .shortcuts_dialog import ShortcutsDialog
        editor = dialog.gage_rr
        self.expect(editor.design_box.currentData() == grr.CROSSED, "the dialog does not start crossed")
        crossed = dialog.options()
        self.expect(grr.DESIGN_TYPE not in crossed and grr.LOCAL_CODES not in crossed,
                    f"a crossed recipe gained keys: {crossed}")
        note = editor.data_note.text()
        self.shot(dialog, "dialog-crossed")
        editor.design_box.setFocus()
        _choose(editor.design_box, grr.NESTED)
        self.app.processEvents()
        self.expect(editor.data_note.text() != note and editor.grid.model() is editor.nested_model
                    and editor.grid_model.rowCount() == 6 and editor.local_codes.isVisibleTo(dialog)
                    and not editor.model.isEnabled(), "Nested did not change note, grid, box and model")
        proposal = dialog.options()
        self.expect(proposal.get(grr.VALUES) == "Misura" and proposal.get(grr.PART) == "Pezzo"
                    and proposal.get(grr.OPERATOR) == "Operatore" and proposal.get(grr.REPLICATE) == "Replica"
                    and proposal.get(grr.ID) == "ID" and proposal[grr.DESIGN_TYPE] == grr.NESTED
                    and proposal[grr.LOCAL_CODES] is False, f"the dialog proposed {proposal}")
        with mock.patch.object(grr, "tables", side_effect=AssertionError("tables built in the dialog")):
            dialog.accept()
        self.expect(dialog.result is None and dialog.error_field == grr.LOCAL_CODES
                    and dialog.focusWidget() is editor.local_codes, "recurring codes not refused on the box")
        self.note(f"recurring codes refused until confirmed: {dialog.banner.text()}")
        self.shot(dialog, "dialog-codes-refused")
        QTest.keyClick(editor.local_codes, Qt.Key.Key_Space)
        self.expect(editor.local_codes.isChecked(), "Space did not tick the confirmation box")
        self.shot(dialog, "dialog-nested")
        focus = dialog.focusWidget()
        QTest.keyClick(focus, Qt.Key.Key_Tab)
        self.expect(dialog.focusWidget() is not focus, "Tab did not move the focus")
        dialog.tabs.setCurrentIndex(1)
        self.expect(not editor.model.isEnabled() and editor.model_note.text() == self.tr("grr.note.model_nested"),
                    "the Model page does not show the nested note")
        editor.fields[grr.LSL].setText(_text(70))
        editor.fields[grr.USL].setText(_text(150))
        self.shot(dialog, "dialog-model-nested")
        self.expect(dialog.run_button.isDefault(), "Run is not the default button")
        seen = []

        def close_shortcuts():
            shown = QApplication.activeModalWidget()
            seen.append(isinstance(shown, ShortcutsDialog))
            if isinstance(shown, QDialog) and shown is not dialog:
                shown.reject()
        QTimer.singleShot(150, close_shortcuts)
        editor.fields[grr.USL].setFocus()
        QTest.keyClick(editor.fields[grr.USL], Qt.Key.Key_F1)
        QTest.qWait(250)
        self.expect(seen == [True], "F1 did not open the keyboard shortcuts")
        self.expect(dialog.isVisible(), "F1 closed the dialog")
        QTest.keyClick(editor.fields[grr.USL], Qt.Key.Key_Return)
        self.expect(dialog.result is not None, f"Enter did not run the study: {dialog.banner.text()!r}")
        return dialog.result is not None

    @staticmethod
    def tr(key):
        from analisi.i18n import tr
        return tr(key)

    def analyse(self, sheet, options, refused=None, shot=None):
        window = self.window
        window.open_sheet(("data", sheet))
        outcome = {}

        def script(dialog):
            fill(dialog, options)
            guard = (mock.patch.object(grr, "tables", side_effect=AssertionError("tables built in the dialog"))
                     if refused is not None else contextlib.nullcontext())
            with guard:
                dialog.accept()
            outcome["field"], outcome["text"] = dialog.error_field, dialog.banner.text()
            outcome["grid"] = dialog.gage_rr.grid_state.text()
            outcome["defects"] = sorted(dialog.gage_rr.design.defects) if dialog.gage_rr.design else []
            if refused is not None or shot:
                self.shot(dialog, shot or f"dialog-refused-{sheet}")
            return refused is None

        before = len(window.project.runs)
        self.ask(window.actions["gage_rr"].trigger, script)
        self.wait()
        if refused is not None:
            self.expect(outcome.get("field") == refused and len(window.project.runs) == before,
                        f"{sheet}: not refused on {refused}: {outcome}")
            self.note(f"{sheet} refused in the dialog: {outcome.get('text')}")
            return outcome
        run = next(item for item in reversed(window.project.runs) if item.method == grr.METHOD)
        self.expect(run.calculation_error is None and run.result is not None,
                    f"{sheet} not calculated: {run.calculation_error}")
        self.expect(all(graph is not None and graph.result is not None for graph in self.graphs_of(run)),
                    f"{sheet}: the two linked graphs are missing")
        return run

    # -- results ---------------------------------------------------------------------------------------------------
    def verify(self, runs, first):
        found = {}
        for case, run in runs.items():
            if first:
                tables = {sheet: self.exported(run, sheet, f"{case}-{grr.SHEETS.index(sheet) + 1}")
                          for sheet in (grr.ANOVA, grr.COMPONENTS, grr.SUMMARY)}
            else:
                tables = run.result.tables
            found[case] = self.adapter.case(tables)
        found["sbilanciato"] = {"stimabile": False, "motivo": "unbalanced"}  # refused in the dialog, checked apart
        path = self.folder / ("risultato-finestra.json" if first else f"{self.language}-risultato-finestra.json")
        self.adapter.write(found, path)
        printed = io.StringIO()
        source = "CSV exported from the window" if first else "window tables"
        try:
            with contextlib.redirect_stdout(printed), mock.patch.object(sys, "argv", ["verifica.py", str(path)]):
                _module("gage_rr_nested_verifier", DATA / "verifica.py")
        except SystemExit as error:
            self.problem(f"verifier on the {source}: {error}")
        else:
            self.note(f"verifier on the {source}: {printed.getvalue().strip()}")
        if not first:
            path.unlink(missing_ok=True)

    def pick(self, run, part, operator):
        """Select a part of an operator on the nested graph of ``run`` and open its worksheet rows."""
        window = self.window
        _components, nested = self.graphs_of(self.current(run))
        window.open_sheet(("graph", self.index_of(nested)))
        self.wait()
        meta = getattr(self.current(nested).result.figure, plot.ATTR_DATA)
        index = next(position for position, (p, o) in enumerate(zip(meta["part"], meta["operator"]))
                     if (p, o) == (part, operator))
        window.page.gage_rr_select(index)
        self.expect(part in window.page.gage_rr_banner.text() and operator in window.page.gage_rr_banner.text(),
                    "the banner does not name the part and its operator")
        window.page.gage_rr_show_rows()
        self.app.processEvents()
        return meta

    def graphs(self, run, first):
        window = self.window
        components, nested = self.graphs_of(run)
        for graph, name in ((components, "components"), (nested, "nested")):
            window.open_sheet(("graph", self.index_of(graph)))
            self.wait()
            self.shot(window, f"graph-{name}")
        window.open_sheet(("graph", self.index_of(components)))
        box = window.page.gage_rr_metric
        with mock.patch.object(grr, "calculate", wraps=grr.calculate) as traced:
            box.setCurrentIndex(box.findData(plot.TOLERANCE_PERCENT))
            self.wait()
            self.expect(traced.call_count == 0, f"a metric change repeated the ANOVA {traced.call_count} times")
        self.shot(window, "graph-tolerance")
        window.page.gage_rr_metric.setCurrentIndex(window.page.gage_rr_metric.findData(plot.DEFAULTS[plot.METRIC]))
        self.wait()
        self.pick(run, "P-02", "Hugo")
        rows, ids = self.selected_ids("annidato")
        self.expect(ids == ["Hugo/P-02/1", "Hugo/P-02/2"], f"Hugo / P-02 selected rows {rows} ({ids})")
        self.shot(window, "rows-hugo-p02")
        window.open_sheet(("graph", self.index_of(nested)))
        self.shot(window, "graph-selected")
        if first:
            for graph, name in ((components, "components"), (nested, "nested")):
                window.open_sheet(("graph", self.index_of(graph)))
                self.wait()
                for suffix in ("png", "svg", "pdf"):
                    self.save_as(window.export, self.folder / f"graph-{name}.{suffix}")
                svg = (self.folder / f"graph-{name}.svg").read_text(encoding="utf-8")
                self.expect(plot.GID_SELECTED not in svg, f"graph-{name}.svg: the selection ring is exported")
                self.expect((self.folder / f"graph-{name}.pdf").read_bytes().startswith(b"%PDF"),
                            f"graph-{name}.pdf is not a PDF")
            self.note("both graphs exported as PNG, SVG and PDF, without the selection ring")
        window.open_sheet(("graph", self.index_of(nested)))
        with mock.patch.object(grr, "calculate", wraps=grr.calculate) as traced:
            window.page.gage_rr_order.setCurrentIndex(window.page.gage_rr_order.findData(plot.DESCENDING))
            self.wait()
            self.expect(traced.call_count == 0, f"a part order change repeated the ANOVA {traced.call_count} times")
        meta = self.pick(run, "P-02", "Hugo")
        self.expect(meta["parts"] == ["P-03", "P-02", "P-01"] * 2, f"descending part order {meta['parts']}")
        rows, ids = self.selected_ids("annidato")
        self.expect(ids == ["Hugo/P-02/1", "Hugo/P-02/2"], f"after reordering Hugo / P-02 selected {ids}")
        window.open_sheet(("graph", self.index_of(nested)))
        self.shot(window, "graph-descending")
        self.note(f"metric and part order changed without repeating the ANOVA; Hugo / P-02 opens rows "
                  f"{[row + 1 for row in rows]} ({', '.join(ids)}) in both part orders")

    def design_rows(self, run):
        from .gage_rr import _table_rows
        window = self.window
        window.open_sheet(("result", self.index_of(run)))
        window.result_tabs.setCurrentIndex(list(run.result.tables).index(grr.DESIGN))
        view = window.result_tabs.currentWidget()
        view.setCurrentIndex(view.model().index(1, 1))
        _table_rows(window, self.current(run), view, grr.DESIGN)
        self.app.processEvents()
        rows, ids = self.selected_ids("annidato")
        self.expect(rows == list(range(6, 12)) and all(text.startswith("Hugo/") for text in ids),
                    f"the Hugo row of Design selected {rows}")
        self.note(f"the Design row of Hugo opens worksheet rows {rows[0] + 1}–{rows[-1] + 1}")

    def reorder(self, run):
        window = self.window
        window.open_sheet(("data", "annidato"))
        window.sheet.select_block(8, 0, 9, VALUE_COLUMN, current_row=8, current_col=0)
        window.move_rows(8, 10, 0)
        self.wait()
        frame = window.project.tables["annidato"].raw
        self.expect(frame["ID"].iloc[:2].tolist() == ["Hugo/P-02/1", "Hugo/P-02/2"], "the rows did not move")
        self.pick(run, "P-02", "Hugo")
        rows, ids = self.selected_ids("annidato")
        self.expect(rows == [0, 1] and ids == ["Hugo/P-02/1", "Hugo/P-02/2"],
                    f"after the move Hugo / P-02 selected {rows} ({ids})")
        window.undo()
        self.wait()
        self.note("after moving the worksheet rows Hugo / P-02 opens its own rows; undo restored the order")

    def edits(self, run):
        window = self.window
        tables = lambda: {name: frame.copy() for name, frame in self.current(run).result.tables.items()}  # noqa: E731
        before = tables()
        with mock.patch.object(grr, "calculate", wraps=grr.calculate) as traced:
            window.open_sheet(("data", "annidato"))
            started = time.perf_counter()
            window.edit_cell("annidato", 0, VALUE_COLUMN, "93")
            self.wait()
            edit = time.perf_counter() - started
            self.expect(traced.call_count == 1, f"an edit calculated {traced.call_count} times")
        changed = tables()
        self.expect(changed[grr.ANOVA]["SS"].iloc[-1] != before[grr.ANOVA]["SS"].iloc[-1], "the edit changed nothing")
        window.undo()
        self.wait()
        for name, frame in before.items():
            pd.testing.assert_frame_equal(tables()[name], frame, check_exact=True, obj=name)
        window.undo(redo=True)
        self.wait()
        pd.testing.assert_frame_equal(tables()[grr.ANOVA], changed[grr.ANOVA], check_exact=True)
        window.undo()
        self.wait()
        window.open_sheet(("data", "annidato"))
        row = 10  # Hugo / P-03 / 1
        window.sheet.select_block(row, VALUE_COLUMN, row, VALUE_COLUMN, current_row=row, current_col=VALUE_COLUMN)
        window.toggle_exclusion()
        self.wait()
        error = self.current(run).calculation_error
        self.expect(error is not None and "Hugo" in str(error) and "P-03" in str(error),
                    f"one excluded measurement: {error!r}")
        window.open_sheet(("result", self.index_of(run)))
        self.shot(window, "excluded-not-estimable")
        window.undo()
        self.wait()
        self.expect(self.current(run).calculation_error is None, "undo did not restore the study")
        pd.testing.assert_frame_equal(tables()[grr.COMPONENTS], before[grr.COMPONENTS], check_exact=True)
        self.note(f"edit {edit:.3f} s (one calculation); undo with identical sheets; redo; one excluded measurement "
                  f"not estimable ({error}); undo restored it")

    def others(self):
        outcome = self.analyse("sbilanciato", RECIPE, refused=grr.VALUES)
        self.expect("Hugo" in outcome["text"] and "P-03" in outcome["text"] and outcome["defects"] == [5],
                    f"sbilanciato: the refusal does not name Hugo / P-03: {outcome}")
        run = self.analyse("codici-distinti", {**RECIPE, grr.LOCAL_CODES: False})
        summary = run.result.tables[grr.SUMMARY]["Value"]
        self.expect(summary["Part codes"].startswith("Not needed") and run.options[grr.LOCAL_CODES] is False,
                    f"distinct codes: {summary['Part codes']}")
        self.expect(run.result.tables[grr.ANOVA]["SS"].tolist() == [1200.0, 128.0, 12.0, 1340.0],
                    "distinct codes changed the ANOVA")
        run = self.analyse("piatto-annidato", RECIPE)
        components = run.result.tables[grr.COMPONENTS]
        self.expect((components["Variance"] == 0).all() and components[grr.SHARE].isna().all()
                    and run.result.tables[grr.SUMMARY]["Value"]["Number of distinct categories"] == grr.NDC_ZERO,
                    "zero total variance: shares or ndc not blank")
        window = self.window
        window.open_sheet(("result", self.index_of(run)))
        window.result_tabs.setCurrentIndex(list(grr.SHEETS).index(grr.COMPONENTS))
        self.shot(window, "result-zero-variance")
        self.note("sbilanciato refused at Hugo / P-03; codici-distinti runs without the box (same ANOVA); "
                  "piatto-annidato: components zero, shares and ndc blank with their reason")

    def crossed_example(self):
        """The crossed example project: recipes without the design key, results and graphs as before."""
        from . import theme
        from .window import MainWindow
        crossed = _module("gage_rr_adapter_crossed_smoke", ROOT / "tests" / "gage_rr_adapter.py")
        other = MainWindow()
        other.error = lambda error: self.problem(f"error shown in the crossed example: {error}")
        other.resize(1200, 800)
        other.show()
        theme.keep_on_screen(other)
        try:
            install_root = Path(sys.executable).parent if getattr(sys, "frozen", False) else ROOT
            other.open_path(install_root / "docs" / "examples" / "Gage-RR.alab")
            self.wait(other)
            studies = 0
            for position, run in enumerate(other.project.runs):
                other.open_sheet(("graph" if run.method in plot.METHODS else "result", position))
                self.wait(other)
                run = other.project.runs[position]
                self.expect(run.calculation_error is None, f"crossed example run {position + 1}: {run.calculation_error}")
                if run.method == grr.METHOD:
                    studies += 1
                    self.expect(grr.DESIGN_TYPE not in run.options, "the crossed example gained the design key")
                    case = "incrociato" if run.options[grr.MODEL] == grr.INTERACTION else "senza_interazione"
                    reference = crossed.engine_tables(case)
                    for name in crossed.SHEETS:
                        pd.testing.assert_frame_equal(run.result.tables[name], reference[name], check_exact=True,
                                                      obj=f"crossed {case} {name}")
            graphs = sorted(run.method for run in other.project.runs if run.method in plot.METHODS)
            self.expect(graphs == sorted(plot.CROSSED_METHODS * 2), f"crossed example graphs {graphs}")
            self.expect(studies == 2, f"{studies} crossed studies in the example")
            self.note("crossed example project: no design key, ANOVA/components/summary identical to the engine, "
                      "components and interaction graphs as before")
        finally:
            other.project.dirty = False
            other.close()
            other.deleteLater()
            self.app.processEvents()

    def big(self):
        window = self.window
        window.project.add_tables({"grande": big_frame()})  # after the save: the project file stays small
        options = {**RECIPE, grr.LSL: 80.0, grr.USL: 120.0}
        started = time.perf_counter()
        run = self.analyse("grande", options)
        total = time.perf_counter() - started
        times = []
        for graph in self.graphs_of(run):
            started = time.perf_counter()
            window.open_sheet(("graph", self.index_of(graph)))
            self.wait()
            self.app.processEvents()
            times.append(time.perf_counter() - started)
        self.shot(window, "big-nested")
        before = self.current(run).result.tables[grr.ANOVA].copy()
        started = time.perf_counter()
        window.open_sheet(("data", "grande"))
        window.edit_cell("grande", len(window.project.tables["grande"].raw) - 1, VALUE_COLUMN, "130")
        self.wait()
        edit = time.perf_counter() - started
        started = time.perf_counter()
        window.undo()
        self.wait()
        undo = time.perf_counter() - started
        pd.testing.assert_frame_equal(self.current(run).result.tables[grr.ANOVA], before, check_exact=True)
        summary = run.result.tables[grr.SUMMARY]["Value"]
        self.expect((summary["Operators"], summary["Parts per operator"], summary["Measurements per part"]) == BIG,
                    f"big design {summary['Operators']}×{summary['Parts per operator']}×"
                    f"{summary['Measurements per part']}")
        self.note(f"{np.prod(BIG):,} measurements (10 × 500 × 10): dialog + calculation {total:.2f} s, components "
                  f"graph {times[0]:.2f} s, nested graph {times[1]:.2f} s, edit {edit:.2f} s, undo {undo:.2f} s "
                  f"(identical ANOVA)")

    # -- languages -------------------------------------------------------------------------------------------------
    def copied(self, run):
        """Copy from the components sheet writes every stored digit of the Gage R&R % study variation."""
        window = self.window
        window.open_sheet(("result", self.index_of(run)))
        tables = run.result.tables
        window.result_tabs.setCurrentIndex(list(tables).index(grr.COMPONENTS))
        view = window.result_tabs.currentWidget()
        frame = tables[grr.COMPONENTS]
        view.setCurrentIndex(view.model().index(0, list(frame.columns).index(grr.STUDY_PERCENT) + 1))
        view.copy()
        lines = QApplication.clipboard().text().splitlines()
        if self.expect(lines, "Copy left the clipboard empty (a locked Windows session has no clipboard)"):
            copied, stored = lines[-1].replace(",", "."), repr(float(frame[grr.STUDY_PERCENT].iloc[0]))
            self.expect(copied == stored, f"% study variation copied as {copied!r}, stored {stored}")
            self.note(f"copy of the Gage R&R % study variation: {lines[-1]} (stored {stored})")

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
            window.project.add_tables({**{name: self.adapter.frame(name) for name in DELIVERED},
                                       "codici-distinti": distinct_codes(), "piatto-annidato": flat()})
            window.project.dirty = False
            window.open_sheet(("data", "annidato"))
            self.ask(window.actions["gage_rr"].trigger, self.first_dialog)
            self.wait()
            study = next(item for item in reversed(window.project.runs) if item.method == grr.METHOD)
            self.expect(study.calculation_error is None and study.options.get(grr.LSL) == 70.0
                        and study.options.get(grr.USL) == 150.0 and study.options.get(grr.LOCAL_CODES) is True
                        and study.options.get(grr.DESIGN_TYPE) == grr.NESTED,
                        f"not calculated as typed: {study.calculation_error} {study.options}")
            self.expect(grr.LINKED not in study.options, "the linked-graphs flag was saved in the recipe")
            runs = {"annidato": study, "operatore-zero": self.analyse("operatore-zero", RECIPE)}
            self.expect(len(window.project.runs) == 6, f"{len(window.project.runs)} sheets after two studies")
            self.verify(runs, first)
            for run in runs.values():
                self.digits(run)
            self.copied(study)
            tables = study.result.tables
            self.expect(list(tables) == list(grr.SHEETS), f"sheets {list(tables)}")
            window.open_sheet(("result", self.index_of(study)))
            for position, _name in enumerate(tables):
                window.result_tabs.setCurrentIndex(position)
                self.shot(window, f"result-{position + 1}")
            window.open_sheet(("result", self.index_of(runs["operatore-zero"])))
            window.result_tabs.setCurrentIndex(list(grr.SHEETS).index(grr.COMPONENTS))
            self.shot(window, "result-operatore-zero")
            self.graphs(study, first)
            self.design_rows(study)
            if first:
                self.reference = {self._identity(run): {name: frame.copy() for name, frame in run.result.tables.items()}
                                  for run in window.project.runs if run.method == grr.METHOD}
                self.saved = self.folder / "gage-rr-annidato.alab"
                window.project.save(self.saved)
                self.reopen()
                self.crossed_example()
            self.reorder(study)
            self.edits(study)
            self.others()
            self.big()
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
        try:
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
            self.expect(found == 2, f"{found} studies reopened with the same recipe")
            graphs = [run for run in other.project.runs if run.method in plot.METHODS]
            self.expect(len(graphs) == 4 and all(run.result is not None for run in graphs),
                        f"{len(graphs)} graphs reopened")
            self.note("reopened: identical sheets and recipes (design, confirmation, columns, k, limits), 4 graphs")
            other.open_sheet(("graph", other.project.runs.index(graphs[1])))
            self.wait(other)
            self.shot(other, "reopened-graph")
        finally:
            other.project.dirty = False
            other.close()
            other.deleteLater()
            self.app.processEvents()

    def report(self):
        status = super().report()
        path = self.folder / "report.txt"
        path.write_text(path.read_text(encoding="utf-8").replace("Gage R&R smoke", "Nested Gage R&R smoke", 1),
                        encoding="utf-8")
        return status


def _size(text):
    if not text:
        return None
    width, _, height = text.lower().partition("x")
    return int(width), int(height)


def run(folder, languages=LANGUAGES, dark=False, size=None):
    from analisi.i18n import active_language, set_language
    from . import theme
    smoke = NestedSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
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
        print("Usage: python -m trama_qt.gage_rr_nested_smoke FOLDER [--dark] [--size 1024x768]")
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
    print(f"Nested Gage R&R smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
