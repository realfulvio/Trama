"""Crossed Gage R&R study on the real Qt window:
``python -m trama_qt.gage_rr_smoke FOLDER [--dark] [--size 1024x768]``, or from the portable
``Trama.exe --smoke FOLDER --only qt-gage-rr [--theme dark] [--size 1024x768]``.

Conventions of ``python -m trama_qt --smoke``: the real screen, preferences in a temporary folder, synthetic data
only, English then Italian. In each language the window gets the delivered worksheets (incrociato,
componenti-negative, errore-nullo, piatto, sbilanciato, replica-doppia, misura-mancante) and two built here: one
with a whole part × operator combination missing (cella-assente) and one with three replicates per combination
(tre-repliche). It opens the command from the Analyze menu, checks the proposed columns, Tab, F1 and Enter, types
the limits (and k = 5,15 with a decimal comma in Italian), then runs the five delivered recipes. In the first
language the ANOVA, Variance components and Summary sheets of every run are exported from the window as CSV, read
back into the verifier's TSV (``risultato-finestra.tsv``) and checked with ``verifica.py --vista finestra``.

Then: every shown digit of the components; the refusals in the dialog before any table is built (sbilanciato and
misura-mancante at P3 / O2, the replicate repeated in replica-doppia only with the Replicate role, the missing
combination); the two linked graphs, the % tolerance metric disabled without limits; a metric and a part order
changed without repeating the ANOVA; P2 / O1 selected in the interaction graph and its worksheet rows opened by
identity, also after the parts are reordered and after the worksheet rows are moved; both graphs exported as PNG,
SVG and PDF without the selection ring; an edit with undo and redo; one replicate excluded (not estimable) and the
same replicate excluded in every combination (still balanced); the project saved and reopened with identical sheets
and recipe; 50,000 measurements (dialog and calculation, each graph, an edit, its undo).

Writes into FOLDER: ``<lang>-*.png``; in the first language also the exported CSV, PNG, SVG and PDF files,
``risultato-finestra.tsv`` and ``gage-rr.alab``; ``report.txt`` and ``status.txt``. Exit code 0 on PASS.
"""
import contextlib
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
from PySide6.QtWidgets import QDialog, QFileDialog

from analisi import gage_rr as grr
from analisi import gage_rr_plot as plot

from .smoke import LANGUAGES, Smoke

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tests" / "data" / "gage_rr"
DELIVERED = ("incrociato", "componenti-negative", "errore-nullo", "piatto", "sbilanciato", "replica-doppia",
             "misura-mancante")
VALUE_COLUMN = 4  # ID, Pezzo, Operatore, Replica, Valore
BIG_ROWS = 50_000


def _module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _choose(box, value):
    box.setCurrentIndex(box.findData(value))


def _text(value):
    """A number as typed in the field of the active language."""
    from analisi.i18n import active_language
    text = repr(float(value)).removesuffix(".0")
    return text.replace(".", ",") if active_language() == "it" else text


def fill(dialog, options):
    """A recipe through the widgets of the editor; the limits left out are cleared."""
    editor = dialog.gage_rr
    for name, box in editor.boxes.items():
        if name in options:
            _choose(box, options[name] or "")
    if grr.MODEL in options:
        _choose(editor.model, options[grr.MODEL])
    for name, edit in editor.fields.items():
        if name in options:
            edit.setText(_text(options[name]))
        elif name != grr.K:
            edit.clear()


def missing_cell():
    """incrociato without P3 / O2: a combination with no measurement at all."""
    frame = pd.read_csv(DATA / "dati" / "incrociato.csv")
    return frame[~((frame["Pezzo"] == "P3") & (frame["Operatore"] == "O2"))].reset_index(drop=True)


def three_replicates():
    rng = np.random.default_rng(147)
    rows = [{"ID": f"{part}-{operator}-{replicate}", "Pezzo": f"P{part}", "Operatore": f"O{operator}",
             "Replica": replicate, "Valore": round(100 + 3 * part + operator + float(rng.normal(0, .5)), 4)}
            for part in range(1, 5) for operator in range(1, 4) for replicate in range(1, 4)]
    return pd.DataFrame(rows)


def big_frame():
    """The delivered generator (seed 147): 500 parts × 10 operators × 10 replicates."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "benchmark.csv"
        generator = _module("gage_rr_benchmark_data", DATA / "genera_benchmark.py")
        generator.main([str(path), "--seme", "147"])
        return pd.read_csv(path)


class GageSmoke(Smoke):
    def __init__(self, folder, dark=False, size=None):
        super().__init__(folder)
        self.dark = dark
        self.size = size
        self.saved = None
        self.reference = None
        self.adapter = _module("gage_rr_adapter_smoke", ROOT / "tests" / "gage_rr_adapter.py")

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

    def save_as(self, command, path):
        with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), "")):
            command()
        self.expect(path.exists() and path.stat().st_size > 0, f"{path.name} was not written")

    def index_of(self, run):
        return next(position for position, item in enumerate(self.window.project.runs) if item.uid == run.uid)

    def current(self, run):
        return next(item for item in self.window.project.runs if item.uid == run.uid)

    def graphs_of(self, run):
        """The two linked graphs of a study, components first."""
        found = {child.method: child for child in self.window.project.runs
                 if getattr(child, "source", None) is not None and child.source.analysis_id == run.uid}
        return [found.get(method) for method in plot.CROSSED_METHODS]

    # -- the dialog ----------------------------------------------------------------------------------------------
    def first_dialog(self, dialog):
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication
        from .shortcuts_dialog import ShortcutsDialog
        editor = dialog.gage_rr
        proposal = dialog.options()
        self.expect(proposal.get(grr.VALUES) == "Valore" and proposal.get(grr.PART) == "Pezzo"
                    and proposal.get(grr.OPERATOR) == "Operatore" and proposal.get(grr.REPLICATE) == "Replica"
                    and proposal.get(grr.ID) == "ID" and proposal[grr.MODEL] == grr.INTERACTION
                    and proposal[grr.K] == 6.0, f"the dialog proposed {proposal}")
        self.expect(editor.grid_model.rowCount() == 3 and editor.grid_model.columnCount() == 2
                    and not editor.design.defects, "the grid does not show the balanced 3 × 2 design")
        self.shot(dialog, "dialog-data")
        dialog.tabs.setCurrentIndex(1)
        editor.fields[grr.LSL].setText(_text(120))
        editor.fields[grr.USL].setText(_text(80))
        with mock.patch.object(grr, "tables", side_effect=AssertionError("tables built in the dialog")):
            dialog.accept()
        self.expect(dialog.result is None and dialog.error_field in (grr.LSL, grr.USL),
                    "LSL above USL reached the worker")
        self.note(f"limits in the wrong order refused: {dialog.banner.text()}")
        editor.fields[grr.LSL].setText(_text(80))
        editor.fields[grr.USL].setText(_text(120))
        self.shot(dialog, "dialog-model")
        dialog.tabs.setCurrentIndex(0)
        editor.boxes[grr.ID].setFocus()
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
        editor.fields[grr.USL].setFocus()
        QTest.keyClick(editor.fields[grr.USL], Qt.Key.Key_Return)
        self.expect(dialog.result is not None, f"Enter did not run the study: {dialog.banner.text()!r}")
        return dialog.result is not None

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
    def exported(self, run, sheet, stem):
        window = self.window
        window.open_sheet(("result", self.index_of(run)))
        window.result_tabs.setCurrentIndex(list(run.result.tables).index(sheet))
        path = self.folder / f"{stem}.csv"
        self.save_as(window.export, path)
        return self.adapter.read_csv(path, index=True)

    def verify(self, runs, first):
        found = {}
        for case, run in runs.items():
            if first:
                found[case] = {sheet: self.exported(run, sheet, f"{case}-{grr.SHEETS.index(sheet) + 1}")
                               for sheet in self.adapter.SHEETS}
            else:
                found[case] = run.result.tables
        path = self.folder / ("risultato-finestra.tsv" if first else f"{self.language}-risultato-finestra.tsv")
        self.adapter.write(self.adapter.candidate(found), path)
        verifier = _module("gage_rr_verifier", DATA / "verifica.py")
        printed = io.StringIO()
        source = "CSV exported from the window" if first else "window tables"
        try:
            with contextlib.redirect_stdout(printed):
                verifier.main([str(path), "--vista", "finestra"])
        except SystemExit as error:
            self.problem(f"verifier on the {source}: {error}")
        else:
            self.note(f"verifier on the {source}: {printed.getvalue().strip()}")
        if not first:
            path.unlink(missing_ok=True)

    def digits(self, run):
        """The shown components keep every stored digit."""
        window = self.window
        window.open_sheet(("result", self.index_of(run)))
        tables = run.result.tables
        for sheet, names in ((grr.COMPONENTS, ("Variance", "SD", "Study variation", grr.SHARE, grr.STUDY_PERCENT,
                                                grr.TOLERANCE_PERCENT)), (grr.ANOVA, ("SS", "MS", "F", "p"))):
            window.result_tabs.setCurrentIndex(list(tables).index(sheet))
            model = window.result_tabs.currentWidget().model()
            frame = tables[sheet]
            for row in range(len(frame)):
                for name in names:
                    value = frame[name].iloc[row]
                    if not isinstance(value, (float, np.floating)) or not np.isfinite(value):
                        continue
                    shown = model.display_text(row, list(frame.columns).index(name) + 1).replace(",", ".")
                    self.expect(float(shown) == float(value) and shown in (repr(float(value)),
                                                                           repr(float(value)).removesuffix(".0")),
                                f"{sheet} {name} row {row + 1} shown as {shown!r}, stored {value!r}")

    def selected_ids(self, sheet):
        window = self.window
        rows = sorted({index.row() for index in window.sheet.selectionModel().selectedRows()})
        return rows, window.project.tables[sheet].raw["ID"].iloc[rows].tolist()

    def pick(self, run, part, operator):
        """Select a combination on the interaction graph of ``run`` and open its worksheet rows."""
        window = self.window
        _components, interaction = self.graphs_of(self.current(run))
        window.open_sheet(("graph", self.index_of(interaction)))
        self.wait()
        meta = getattr(self.current(interaction).result.figure, plot.ATTR_DATA)
        index = next(position for position, (p, o) in enumerate(zip(meta["part"], meta["operator"]))
                     if (p, o) == (part, operator))
        window.page.gage_rr_select(index)
        self.expect(part in window.page.gage_rr_banner.text(), "the banner does not name the part")
        window.page.gage_rr_show_rows()
        self.app.processEvents()
        return meta

    def graphs(self, run, first):
        """Both linked graphs: metric and order changed without the ANOVA, P2 / O1 opened, exports."""
        window = self.window
        components, interaction = self.graphs_of(run)
        for graph, name in ((components, "components"), (interaction, "interaction")):
            window.open_sheet(("graph", self.index_of(graph)))
            self.wait()
            self.shot(window, f"graph-{name}")
        window.open_sheet(("graph", self.index_of(components)))
        box = window.page.gage_rr_metric
        tolerance = box.model().item(box.findData(plot.TOLERANCE_PERCENT))
        self.expect(tolerance.isEnabled(), "% tolerance disabled although the study has limits")
        with mock.patch.object(grr, "calculate", wraps=grr.calculate) as traced:
            box.setCurrentIndex(box.findData(plot.TOLERANCE_PERCENT))
            self.wait()
            self.expect(traced.call_count == 0, f"a metric change repeated the ANOVA {traced.call_count} times")
        graph = self.current(components)
        meta = getattr(graph.result.figure, plot.ATTR_DATA)
        self.expect(graph.options.get(plot.METRIC) == plot.TOLERANCE_PERCENT and meta["metric"] == plot.TOLERANCE_PERCENT,
                    "the metric did not change")
        self.shot(window, "graph-tolerance")
        window.page.gage_rr_metric.setCurrentIndex(window.page.gage_rr_metric.findData(plot.DEFAULTS[plot.METRIC]))
        self.wait()
        self.expect(self.current(components).options.get(plot.METRIC) == plot.DEFAULTS[plot.METRIC],
                    "the metric did not come back")
        meta = self.pick(run, "P2", "O1")
        self.shot(window, "rows-p2-o1")
        rows, ids = self.selected_ids("incrociato")
        self.expect(ids == ["2-1-1", "2-1-2"], f"P2 / O1 selected rows {rows} ({ids})")
        window.open_sheet(("graph", self.index_of(interaction)))
        self.shot(window, "graph-selected")
        if first:
            for graph, name in ((components, "components"), (interaction, "interaction")):
                window.open_sheet(("graph", self.index_of(graph)))
                self.wait()
                for suffix in ("png", "svg", "pdf"):
                    self.save_as(window.export, self.folder / f"graph-{name}.{suffix}")
                svg = (self.folder / f"graph-{name}.svg").read_text(encoding="utf-8")
                self.expect(plot.GID_SELECTED not in svg, f"graph-{name}.svg: the selection ring is exported")
                self.expect((self.folder / f"graph-{name}.pdf").read_bytes().startswith(b"%PDF"),
                            f"graph-{name}.pdf is not a PDF")
            self.note("both graphs exported as PNG, SVG and PDF, without the selection ring")
        # Parts in descending mean: the same combination opens the same rows.
        window.open_sheet(("graph", self.index_of(interaction)))
        with mock.patch.object(grr, "calculate", wraps=grr.calculate) as traced:
            window.page.gage_rr_order.setCurrentIndex(window.page.gage_rr_order.findData(plot.ORDERS[2]))
            self.wait()
            self.expect(traced.call_count == 0, f"a part order change repeated the ANOVA {traced.call_count} times")
        meta = self.pick(run, "P2", "O1")
        self.expect(meta["parts"] == ["P3", "P2", "P1"], f"descending part order {meta['parts']}")
        rows, ids = self.selected_ids("incrociato")
        self.expect(ids == ["2-1-1", "2-1-2"], f"after reordering the parts P2 / O1 selected {ids}")
        window.open_sheet(("graph", self.index_of(interaction)))
        self.shot(window, "graph-descending")
        self.note(f"metric and part order changed without repeating the ANOVA; P2 / O1 opens rows "
                  f"{[row + 1 for row in rows]} ({', '.join(ids)}) in both part orders")

    def no_limits(self, run):
        components, _interaction = self.graphs_of(run)
        self.window.open_sheet(("graph", self.index_of(components)))
        self.wait()
        box = self.window.page.gage_rr_metric
        self.expect(not box.model().item(box.findData(plot.TOLERANCE_PERCENT)).isEnabled(),
                    "% tolerance enabled although the study has no limits")
        self.shot(self.window, "graph-additive")

    def reorder(self, run):
        """After the worksheet rows are moved, P2 / O1 still opens its own rows (identity, not place)."""
        window = self.window
        window.open_sheet(("data", "incrociato"))
        window.sheet.select_block(4, 0, 5, VALUE_COLUMN, current_row=4, current_col=0)
        window.move_rows(4, 6, 0)
        self.wait()
        frame = window.project.tables["incrociato"].raw
        self.expect(frame["ID"].iloc[:2].tolist() == ["2-1-1", "2-1-2"], "the rows did not move")
        self.pick(run, "P2", "O1")
        rows, ids = self.selected_ids("incrociato")
        self.expect(rows == [0, 1] and ids == ["2-1-1", "2-1-2"], f"after the move P2 / O1 selected {rows} ({ids})")
        self.shot(window, "moved-rows")
        window.undo()
        self.wait()
        self.expect(window.project.tables["incrociato"].raw["ID"].iloc[4] == "2-1-1", "undo did not restore the rows")
        self.note("after moving the worksheet rows P2 / O1 opens its own rows; undo restored the order")

    def edits(self, run):
        """An edit recalculates once; undo restores identical sheets; redo; one replicate excluded."""
        window = self.window
        tables = lambda: {name: frame.copy() for name, frame in self.current(run).result.tables.items()}  # noqa: E731
        before = tables()
        with mock.patch.object(grr, "calculate", wraps=grr.calculate) as traced:
            window.open_sheet(("data", "incrociato"))
            started = time.perf_counter()
            window.edit_cell("incrociato", 0, VALUE_COLUMN, "93")
            self.wait()
            edit = time.perf_counter() - started
            studies = sum(item.method == grr.METHOD and item.title == "incrociato" for item in window.project.runs)
            self.expect(traced.call_count == studies, f"an edit calculated {traced.call_count} times for {studies} "
                        "studies of the worksheet")
        changed = tables()
        self.expect(changed[grr.ANOVA]["SS"].iloc[-1] != before[grr.ANOVA]["SS"].iloc[-1], "the edit changed nothing")
        started = time.perf_counter()
        window.undo()
        self.wait()
        undo = time.perf_counter() - started
        for name, frame in before.items():
            pd.testing.assert_frame_equal(tables()[name], frame, check_exact=True, obj=name)
        window.undo(redo=True)
        self.wait()
        pd.testing.assert_frame_equal(tables()[grr.ANOVA], changed[grr.ANOVA], check_exact=True)
        window.undo()
        self.wait()
        # One replicate excluded: P1 / O1 has one measurement, the others two.
        window.open_sheet(("data", "incrociato"))
        window.sheet.select_block(0, VALUE_COLUMN, 0, VALUE_COLUMN, current_row=0, current_col=VALUE_COLUMN)
        window.toggle_exclusion()
        self.wait()
        error = self.current(run).calculation_error
        self.expect(error is not None and "P1" in str(error), f"one excluded replicate: {error!r}")
        window.open_sheet(("result", self.index_of(run)))
        self.shot(window, "excluded-not-estimable")
        window.undo()
        self.wait()
        self.expect(self.current(run).calculation_error is None, "undo did not restore the study")
        pd.testing.assert_frame_equal(tables()[grr.COMPONENTS], before[grr.COMPONENTS], check_exact=True)
        self.note(f"edit {edit:.3f} s (one calculation per study of the sheet); undo {undo:.3f} s with identical sheets; redo; one "
                  f"excluded replicate not estimable ({error}); undo restored it")

    def refusals(self):
        base = {grr.VALUES: "Valore", grr.PART: "Pezzo", grr.OPERATOR: "Operatore", grr.REPLICATE: "Replica",
                grr.ID: "ID"}
        for sheet in ("sbilanciato", "misura-mancante"):
            outcome = self.analyse(sheet, base, refused=grr.VALUES)
            self.expect("P3" in outcome["text"] and "O2" in outcome["text"] and (2, 1) in outcome["defects"],
                        f"{sheet}: the refusal does not name P3 / O2: {outcome}")
        outcome = self.analyse("replica-doppia", base, refused=grr.REPLICATE)
        self.expect("P3" in outcome["text"] and "O2" in outcome["text"], f"replica-doppia: {outcome}")
        run = self.analyse("replica-doppia", {**base, grr.REPLICATE: ""})
        self.expect(run.result.tables[grr.SUMMARY]["Value"].get("Measurements per combination") == 2,
                    "replica-doppia without the Replicate role is not a 2-trial study")
        outcome = self.analyse("cella-assente", base, refused=grr.VALUES)
        self.expect("P3" in outcome["text"] and "O2" in outcome["text"], f"cella-assente: {outcome}")
        # The same replicate excluded in every combination: still balanced, with two trials.
        window = self.window
        window.open_sheet(("data", "tre-repliche"))
        frame = window.project.tables["tre-repliche"].raw
        for row in np.flatnonzero(frame["Replica"].to_numpy() == 3).tolist():
            window.sheet.select_block(row, VALUE_COLUMN, row, VALUE_COLUMN, current_row=row, current_col=VALUE_COLUMN)
            window.toggle_exclusion()
        self.wait()
        run = self.analyse("tre-repliche", base)
        summary = run.result.tables[grr.SUMMARY]["Value"]
        self.expect(summary.get("Measurements per combination") == 2 and summary.get("Omitted rows") == 12,
                    f"replicate 3 excluded everywhere: {dict(summary)}")
        self.note("refused in the dialog: sbilanciato and misura-mancante at P3 / O2, replica-doppia with the "
                  "Replicate role, the missing combination; replica-doppia without the role and tre-repliche with "
                  "replicate 3 excluded everywhere run (2 trials)")

    def big(self):
        window = self.window
        window.project.add_tables({"grande": big_frame()})  # after the save: the project file stays small
        options = {grr.VALUES: "Valore", grr.PART: "Pezzo", grr.OPERATOR: "Operatore", grr.REPLICATE: "Replica",
                   grr.ID: "ID", grr.LSL: 80.0, grr.USL: 120.0}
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
        self.shot(window, "big-interaction")
        before = self.current(run).result.tables[grr.ANOVA].copy()
        started = time.perf_counter()
        window.open_sheet(("data", "grande"))
        window.edit_cell("grande", BIG_ROWS - 1, VALUE_COLUMN, "130")
        self.wait()
        edit = time.perf_counter() - started
        started = time.perf_counter()
        window.undo()
        self.wait()
        undo = time.perf_counter() - started
        pd.testing.assert_frame_equal(self.current(run).result.tables[grr.ANOVA], before, check_exact=True)
        started = time.perf_counter()
        window.open_sheet(("result", self.index_of(run)))
        for position in range(window.result_tabs.count()):
            window.result_tabs.setCurrentIndex(position)
            self.app.processEvents()
        browse = time.perf_counter() - started
        self.note(f"{BIG_ROWS:,} measurements: dialog + calculation {total:.2f} s, components graph {times[0]:.2f} s, "
                  f"interaction graph {times[1]:.2f} s, edit {edit:.2f} s, undo {undo:.2f} s (identical ANOVA), "
                  f"all result pages {browse:.2f} s")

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
            window.project.add_tables({**{name: self.adapter.frame(name) for name in DELIVERED},
                                       "cella-assente": missing_cell(), "tre-repliche": three_replicates()})
            window.project.dirty = False
            window.open_sheet(("data", "incrociato"))
            self.ask(window.actions["gage_rr"].trigger, self.first_dialog)
            self.wait()
            study = next(item for item in reversed(window.project.runs) if item.method == grr.METHOD)
            self.expect(study.calculation_error is None and study.options.get(grr.LSL) == 80.0
                        and study.options.get(grr.USL) == 120.0, f"not calculated: {study.calculation_error}")
            self.expect(grr.LINKED not in study.options, "the linked-graphs flag was saved in the recipe")
            runs = {"incrociato": study}
            for case, (sheet, options) in self.adapter.CASES.items():
                if case == "incrociato":
                    continue
                options = {**options, grr.REPLICATE: ""}
                runs[case] = self.analyse(sheet, options, shot="dialog-k" if case == "senza_interazione" else None)
            self.expect(runs["senza_interazione"].options.get(grr.K) == 5.15, "k typed as 5,15 was not read")
            self.expect(len(window.project.runs) == 15, f"{len(window.project.runs)} sheets after five studies")
            self.verify(runs, first)
            for run in runs.values():
                self.digits(run)
            tables = study.result.tables
            self.expect(list(tables) == list(grr.SHEETS), f"sheets {list(tables)}")
            window.open_sheet(("result", self.index_of(study)))
            for position, _name in enumerate(tables):
                window.result_tabs.setCurrentIndex(position)
                self.shot(window, f"result-{position + 1}")
            for case in ("componenti_negative", "piatto"):
                window.open_sheet(("result", self.index_of(runs[case])))
                window.result_tabs.setCurrentIndex(list(grr.SHEETS).index(grr.COMPONENTS))
                self.shot(window, f"result-{case}")
            self.graphs(study, first)
            self.no_limits(runs["senza_interazione"])
            if first:
                self.reference = {self._identity(run): {name: frame.copy() for name, frame in run.result.tables.items()}
                                  for run in window.project.runs if run.method == grr.METHOD}
                self.saved = self.folder / "gage-rr.alab"
                window.project.save(self.saved)
                self.reopen()
            self.reorder(study)
            self.edits(study)
            self.refusals()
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
            self.expect(found == 5, f"{found} studies reopened with the same recipe")
            graphs = [run for run in other.project.runs if run.method in plot.METHODS]
            self.expect(len(graphs) == 10 and all(run.result is not None for run in graphs),
                        f"{len(graphs)} graphs reopened")
            self.note(f"reopened and recalculated in {time.perf_counter() - started:.2f} s, identical sheets and "
                      f"recipes (columns, model, k, limits), 10 linked graphs")
            other.open_sheet(("graph", other.project.runs.index(graphs[1])))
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
        lines = [f"Trama Qt · Gage R&R smoke · PySide6 {PYSIDE_VERSION} · platform "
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
    smoke = GageSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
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
        print("Usage: python -m trama_qt.gage_rr_smoke FOLDER [--dark] [--size 1024x768]")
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
    print(f"Gage R&R smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
