"""Pivot table on the real Qt window:
``python -m trama_qt.pivot_table_smoke FOLDER [--dark] [--size 1024x768]``, or from the portable
``Trama.exe --smoke FOLDER --only qt-pivot-table [--theme dark] [--size 1024x768]``.

Conventions of ``python -m trama_qt --smoke``: the real screen, preferences in a temporary folder, synthetic data
only, English then Italian. In each language the window imports ``vendite.csv`` of the package as a worksheet and
gets ``tipi`` (the number 1, the text "1" and the text "001" as keys) and a 50,000-row worksheet.

It opens **Analyze → Pivot table…** from the menu, checks the proposed recipe, the three pages, Tab, F1, a duplicate
name refused on its field and Enter, then runs the three cases of the package through the widgets of the dialog. In
the first language the Pivot table, Rows, Columns and Omitted rows sheets of every run are exported from the window
as CSV; with the row lists read from the **Show source rows…** dialog of every cell they become
``risultato-finestra.json``, checked with ``tests/data/pivot_table/verifica.py`` (in the second language the same
records come from the sheets on screen).

Then: every shown digit of the means and SDs; Show source rows from the cell menu, from Enter on a cell and from the
page button; Go to source row; the same records after the worksheet is sorted, a deleted record reported without
jumping elsewhere; an edit recalculated once, undo and redo; an excluded value that leaves Row count unchanged and
lowers N; copy with every digit; Use Result as Data; the project saved and reopened with identical sheets, recipe and
source rows; a recipe too large for the limits refused in the dialog before any table is built; 50,000 rows (dialog
and preview, calculation, an edit, the source rows of the grand total, undo).

Writes into FOLDER: ``<lang>-*.png``; in the first language also the exported CSV files,
``risultato-finestra.json`` and ``pivot-table.alab``; ``report.txt`` and ``status.txt``. Exit code 0 on PASS.
"""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile
import time
import traceback
from unittest import mock

import pandas as pd
from PySide6 import __version__ as PYSIDE_VERSION
from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtWidgets import QDialog, QFileDialog

from analisi import pivot_table as pt

from .smoke import LANGUAGES, Smoke

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tests" / "data" / "pivot_table"
SHEETS = (pt.PIVOT, pt.ROWS, pt.COLUMNS, pt.OMITTED)
KINDS = {pt.NUMBER: "numero", pt.TEXT: "testo", pt.MISSING: "mancante", pt.TOTAL: "totale"}
ALIASES = {"righe": "Rows", "n": "N", "somma": "Sum", "media": "Mean", "ds": "SD"}


def _module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _choose(box, value):
    box.setCurrentIndex(box.findData(value if value is not None else ""))


def fill(dialog, options):
    """A recipe through the widgets of the editor: keys, missing keys, totals, then the measures in order."""
    editor = dialog.pivot
    editor.rows.set_values(options.get(pt.ROW_KEYS) or [])
    _choose(editor.column_key, options.get(pt.COLUMN_KEY))
    _choose(editor.missing, options.get(pt.MISSING_KEYS, pt.OMIT))
    editor.total_row.setChecked(bool(options.get(pt.TOTAL_ROW)))
    editor.total_column.setChecked(bool(options.get(pt.TOTAL_COLUMN)))
    measures = options.get(pt.MEASURES) or []
    while len(editor.lines) < len(measures):
        editor.add.click()
    while len(editor.lines) > len(measures):
        editor.remove(editor.lines[-1])
    for line, measure in zip(editor.lines, measures):
        _choose(line.aggregation, measure[pt.AGGREGATION])
        if measure.get(pt.COLUMN):
            _choose(line.column, measure[pt.COLUMN])
        if measure.get(pt.ALIAS):
            line.alias.setText(measure[pt.ALIAS])
            line.alias.textEdited.emit(measure[pt.ALIAS])


def _number(value, integer=False):
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if not isinstance(value, str) and pd.isna(value):
        return None
    number = float(str(value).replace(",", ".")) if isinstance(value, str) else float(value)
    return int(number) if integer else number


def _level(kind, value):
    if kind in (pt.MISSING, pt.TOTAL) or value is None or (not isinstance(value, str) and pd.isna(value)):
        return {"tipo": KINDS[kind], "valore": None}
    if kind == pt.NUMBER:
        number = float(value)
        return {"tipo": KINDS[kind], "valore": int(number) if number.is_integer() else number}
    return {"tipo": KINDS[kind], "valore": str(value)}


class PivotSmoke(Smoke):
    def __init__(self, folder, dark=False, size=None):
        super().__init__(folder)
        self.dark = dark
        self.size = size
        self.saved = None
        self.reference = None
        self.adapter = _module("pivot_table_adapter_smoke", ROOT / "tests" / "pivot_table_adapter.py")
        self.bench = _module("pivot_table_bench_smoke", ROOT / "tests" / "bench_pivot_table.py")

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
                    elif dialog.isVisible():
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

    def index_of(self, run, window=None):
        runs = (window or self.window).project.runs
        return next(position for position, item in enumerate(runs) if item.uid == run.uid)

    def current(self, run, window=None):
        return next(item for item in (window or self.window).project.runs if item.uid == run.uid)

    def view(self, run, sheet=pt.PIVOT, window=None):
        window = window or self.window
        window.open_sheet(("result", self.index_of(run, window)))
        self.wait(window)
        window.result_tabs.setCurrentIndex(list(self.current(run, window).result.tables).index(sheet))
        self.app.processEvents()
        return window.result_tabs.currentWidget()

    def ids(self, sheet, rows, window=None):
        frame = (window or self.window).project.tables[sheet].raw
        return [frame["ID"].iloc[row] for row in rows]

    def rows_dialog(self, run, row, column, window=None):
        from .pivot_table import show_source_rows
        dialog = show_source_rows(window or self.window, self.current(run, window), row, column, exec_dialog=False)
        self.expect(dialog is not None, f"no source rows for cell ({row}, {column})")
        return dialog

    def dialog_ids(self, run, row, column, window=None):
        """The IDs listed by the Show source rows dialog of a cell (its Row column, read from the screen)."""
        dialog = self.rows_dialog(run, row, column, window)
        model = dialog.model
        rows = [int(model.data(model.index(position, 0))) - 1 for position in range(model.rowCount())]
        dialog.deleteLater()
        return self.ids(run.title, rows, window)

    # -- the dialog ----------------------------------------------------------------------------------------------
    def first_dialog(self, dialog):
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication
        from .shortcuts_dialog import ShortcutsDialog
        editor = dialog.pivot
        self.expect(editor is not None and dialog.tabs.count() == 3, "the pivot editor has not three pages")
        proposal = dialog.options()
        self.expect(proposal[pt.ROW_KEYS] == ["ID"] and [m[pt.AGGREGATION] for m in proposal[pt.MEASURES]]
                    == [pt.ROW_COUNT, pt.MEAN], f"the dialog proposed {proposal}")
        fill(dialog, self.adapter.recipe(pt.OMIT))
        editor.refresh_preview()
        for position, name in enumerate(("keys", "measures", "preview")):
            dialog.tabs.setCurrentIndex(position)
            self.shot(dialog, f"dialog-{name}")
            if name == "measures":
                from PySide6.QtWidgets import QScrollArea
                area = editor.grid_widget.parent()
                while area is not None and not isinstance(area, QScrollArea):
                    area = area.parent()
                self.expect(area is None or area.horizontalScrollBar().maximum() == 0,
                            "the measure lines are wider than the Measures page")
        self.expect("4 rows" in editor.preview_summary.text() or "4 righe" in editor.preview_summary.text(),
                    f"preview summary {editor.preview_summary.text()!r}")
        # A duplicate name is refused on its field before the worker starts.
        dialog.tabs.setCurrentIndex(1)
        editor.lines[2].alias.setText("N")
        editor.lines[2].alias.textEdited.emit("N")
        with mock.patch.object(pt, "_pivot", side_effect=AssertionError("table built in the dialog")):
            dialog.accept()
        self.app.processEvents()
        focused = [line.alias.hasFocus() for line in editor.lines[1:3]]
        self.expect(dialog.result is None and dialog.error_field == pt.MEASURES and any(focused),
                    f"duplicate name: field {dialog.error_field!r}, focus {focused}: {dialog.banner.text()!r}")
        self.shot(dialog, "dialog-duplicate")
        self.note(f"duplicate name refused on its field: {dialog.banner.text()}")
        editor.lines[2].alias.setText("Sum")
        editor.lines[2].alias.textEdited.emit("Sum")
        # Tab walks the measure line; F1 opens the shortcuts; Run is the default button.
        editor.lines[0].aggregation.setFocus()
        focus = dialog.focusWidget()
        QTest.keyClick(focus, Qt.Key.Key_Tab)
        self.expect(dialog.focusWidget() is not focus, "Tab did not move the focus")
        self.expect(dialog.run_button.isDefault() and not editor.add.autoDefault(), "Run is not the default button")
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
        editor.lines[4].alias.setFocus()
        QTest.keyClick(editor.lines[4].alias, Qt.Key.Key_Return)
        self.expect(dialog.result is not None, f"Enter did not run the pivot table: {dialog.banner.text()!r}")
        return dialog.result is not None

    def analyse(self, sheet, options, refused=None, shot=None):
        window = self.window
        window.open_sheet(("data", sheet))
        outcome = {}

        def script(dialog):
            fill(dialog, options)
            guard = (mock.patch.object(pt, "_pivot", side_effect=AssertionError("table built in the dialog"))
                     if refused is not None else contextlib.nullcontext())
            with guard:
                dialog.accept()
            outcome["field"], outcome["text"] = dialog.error_field, dialog.banner.text()
            if refused is not None or shot:
                dialog.tabs.setCurrentIndex(2)
                self.shot(dialog, shot or f"dialog-refused-{sheet}")
            return refused is None

        before = len(window.project.runs)
        started = time.perf_counter()
        self.ask(window.actions["pivot_table"].trigger, script)
        self.wait()
        outcome["seconds"] = time.perf_counter() - started
        if refused is not None:
            self.expect(outcome.get("field") == refused and len(window.project.runs) == before,
                        f"{sheet}: not refused on {refused}: {outcome}")
            return outcome
        run = next(item for item in reversed(window.project.runs) if item.method == pt.METHOD)
        self.expect(run.calculation_error is None and run.result is not None,
                    f"{sheet} not calculated: {run.calculation_error}")
        return run

    # -- checker -------------------------------------------------------------------------------------------------
    def exported(self, run, case):
        tables = {}
        for sheet in SHEETS:
            self.view(run, sheet)
            path = self.folder / f"{case}--{sheet}.csv"
            self.save_as(self.window.export, path)
            tables[sheet] = pd.read_csv(path, encoding="utf-8-sig", index_col=0, dtype=str, keep_default_na=False)
        return tables

    def records(self, run, tables):
        """The checker's records of a run from the sheets (exported or on screen) and the source rows dialog."""
        sheet = run.title
        rows, columns, pivot = tables[pt.ROWS], tables[pt.COLUMNS], tables[pt.PIVOT]
        omitted = self.ids(sheet, [int(_number(value)) - 1 for value in tables[pt.OMITTED]["Source row"]])
        levels = {}
        for _index, item in columns.iterrows():
            if item["Role"] != "Measure":
                continue
            levels.setdefault((item["Kind"], item["Value"], item["Label"]), {})[item["Alias"]] = \
                int(_number(item["Result column"])) - 1
        cells = []
        for row, item in enumerate(rows.itertuples(index=False)):
            for (kind, value, _label), place in levels.items():
                values = {key: pivot.iat[row, place[alias]] for key, alias in ALIASES.items()}
                cells.append({
                    "riga": _level(item.Kind, item.Value), "colonna": _level(kind, value),
                    "righe": _number(values["righe"], True), "n": _number(values["n"], True),
                    "somma": _number(values["somma"]), "media": _number(values["media"]), "ds": _number(values["ds"]),
                    "id_righe": self.dialog_ids(run, row, place["Rows"]),
                    "id_misura": self.dialog_ids(run, row, place["N"])})
        return {"omesse": omitted, "celle": cells}

    def verify(self, runs, first):
        found = {}
        for case, run in runs.items():
            tables = self.exported(run, case) if first else self.current(run).result.tables
            found[case] = self.records(run, tables)
        path = self.folder / ("risultato-finestra.json" if first else f"{self.language}-risultato-finestra.json")
        path.write_text(json.dumps(found, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
        printed = io.StringIO()
        source = "CSV exported from the window and the source rows dialog" if first else "sheets on screen"
        try:
            with contextlib.redirect_stdout(printed), mock.patch.object(sys, "argv", ["verifica.py", str(path)]):
                runpy.run_path(str(DATA / "verifica.py"), run_name="__main__")
        except SystemExit as error:
            self.problem(f"verifier on the {source}: {error}")
        else:
            self.note(f"verifier on the {source}: {printed.getvalue().strip()}")
        if not first:
            path.unlink(missing_ok=True)

    def digits(self, run):
        """Every stored digit of Mean and SD is on screen."""
        view = self.view(run)
        model = view.model()
        frame = self.current(run).result.tables[pt.PIVOT]
        shown = 0
        for column, name in enumerate(frame.columns):
            if not (name.startswith("Mean") or name.startswith("SD")):
                continue
            for row in range(len(frame)):
                value = frame.iat[row, column]
                if pd.isna(value):
                    continue
                text = model.display_text(row, column + 1).replace(",", ".")
                shown += 1
                self.expect(text in (repr(float(value)), repr(float(value)).removesuffix(".0")),
                            f"{name} row {row + 1} shown as {text!r}, stored {value!r}")
        return shown

    # -- source rows -------------------------------------------------------------------------------------------
    def source_rows(self, run):
        from PySide6.QtTest import QTest
        from analisi.worksheet_sort import DESCENDING
        from .pivot_table import select_source_row
        window = self.window
        names = list(self.current(run).result.tables[pt.PIVOT].columns)
        mean_a = names.index("Mean · A")
        view = self.view(run)
        view.setCurrentIndex(view.model().index(0, mean_a + 1))
        actions = view.context_actions(view.currentIndex())
        self.expect([action.text() for action in actions] == [pt_text("pivot.rows.action")],
                    f"cell menu {[action.text() for action in actions]}")
        opened = []
        original = QDialog.exec

        def capture(dialog):
            opened.append(dialog)
            dialog.show()
            self.app.processEvents()
            self.shot(dialog, f"source-rows-{len(opened)}")
            dialog.reject()
            return QDialog.DialogCode.Rejected

        with mock.patch.object(QDialog, "exec", capture):
            actions[0].trigger()
            view.setFocus()
            view.setCurrentIndex(view.model().index(1, names.index("Rows · [Total]") + 1))
            QTest.keyClick(view, Qt.Key.Key_Return)
            window.page.pivot_rows_action.trigger()
        self.expect(len(opened) == 3, f"the cell menu, Enter and the page button opened {len(opened)} dialogs")
        dialog = self.rows_dialog(run, 0, mean_a)
        self.expect(dialog.model.rowCount() == 2, f"Nord × A, Mean: {dialog.model.rowCount()} records")
        dialog.view.setCurrentIndex(dialog.model.index(1, 0))
        self.expect(dialog.go() and dialog.selected_row == 1, "Go to source row did not pick row 2")
        select_source_row(window, run.title, dialog.selected_row)
        self.expect(window.sheet.currentIndex().row() == 1, "the worksheet did not select row 2")
        self.shot(window, "source-row-selected")
        # Sorted worksheet: the same records, at their new rows.
        window.project.sort_rows(run.title, "Importo", DESCENDING)
        self.wait()
        self.expect(self.dialog_ids(run, 0, mean_a) == ["R01", "R02"], "after sorting Nord × A lists other rows")
        dialog = self.rows_dialog(run, 0, mean_a)
        dialog.show()
        self.shot(dialog, "source-rows-sorted")
        self.expect("moved" in dialog.model.data(dialog.model.index(0, 1)) or "spostat" in
                    dialog.model.data(dialog.model.index(0, 1)), "the moved state is not shown")
        dialog.reject()
        window.undo()
        self.wait()
        # A deleted record is reported; Go to source row stays where it is.
        position = window.project.tables[run.title].raw["ID"].tolist().index("R01")
        frozen = mock.patch.object(window, "refresh_runs", lambda *args, **kwargs: None)
        with frozen:
            window.project.delete_rows(run.title, [position])
            self.app.processEvents()
            dialog = self.rows_dialog(run, 0, mean_a)
            dialog.show()
            dialog.view.setCurrentIndex(dialog.model.index(0, 0))
            self.expect(not dialog.go() and dialog.selected_row is None and not dialog.message.isHidden(),
                        "a deleted record was opened")
            self.shot(dialog, "source-rows-deleted")
            dialog.reject()
        window.undo()
        self.wait()
        self.expect(window.project.tables[run.title].raw["ID"].iloc[0] == "R01", "undo did not restore R01")
        self.note("Show source rows from the cell menu, Enter and the page button; Go to source row; same records "
                  "after sorting; a deleted record reported without jumping")

    # -- edits -------------------------------------------------------------------------------------------------
    def edits(self, run):
        window = self.window
        title = run.title
        names = list(self.current(run).result.tables[pt.PIVOT].columns)
        tables = lambda: {name: frame.copy() for name, frame in self.current(run).result.tables.items()}  # noqa: E731
        before = tables()
        column = list(window.project.tables[title].raw.columns).index("Importo")
        window.open_sheet(("data", title))
        from analisi import workbench
        with mock.patch.object(workbench, "pivot_table", wraps=workbench.pivot_table) as traced:
            window.edit_cell(title, 2, column, "5")  # R03, blank before
            self.wait()
            pivots = sum(item.method == pt.METHOD and item.title == title for item in window.project.runs)
            self.expect(traced.call_count == pivots, f"an edit calculated {traced.call_count} times for {pivots} "
                        "pivot tables of the worksheet")
        table = self.current(run).result.tables[pt.PIVOT]
        self.expect(table.iat[0, names.index("N · A")] == 3 and table.iat[0, names.index("Sum · A")] == 11.0,
                    "the edit was not recalculated")
        window.undo()
        self.wait()
        for name, frame in before.items():
            pd.testing.assert_frame_equal(tables()[name], frame, check_exact=True, obj=name)
        window.undo(redo=True)
        self.wait()
        self.expect(self.current(run).result.tables[pt.PIVOT].iat[0, names.index("N · A")] == 3, "redo")
        window.undo()
        self.wait()
        # R01 excluded: Row count of Nord × A stays 3, N goes to 1.
        window.open_sheet(("data", title))
        window.sheet.select_block(0, column, 0, column, current_row=0, current_col=column)
        window.toggle_exclusion()
        self.wait()
        table = self.current(run).result.tables[pt.PIVOT]
        self.expect(table.iat[0, names.index("Rows · A")] == 3 and table.iat[0, names.index("N · A")] == 1,
                    "an excluded value changed Row count or not N")
        self.expect(self.dialog_ids(run, 0, names.index("N · A")) == ["R02"], "the excluded value is still listed")
        self.view(run)
        self.shot(window, "excluded-value")
        window.undo()
        self.wait()
        pd.testing.assert_frame_equal(tables()[pt.PIVOT], before[pt.PIVOT], check_exact=True)
        # Copy keeps every digit.
        view = self.view(run)
        nord_total = names.index("Mean · [Total]")
        view.setCurrentIndex(view.model().index(0, nord_total + 1))
        view.selectionModel().select(view.currentIndex(), view.selectionModel().SelectionFlag.ClearAndSelect)
        view.copy()
        from PySide6.QtGui import QGuiApplication
        copied = QGuiApplication.clipboard().text().strip()
        self.expect(copied == repr(26 / 3), f"copied {copied!r}")
        self.note(f"edit recalculated once, undo identical, redo; excluded value: Row count 3, N 1; copied {copied}")

    def use_as_data(self, run):
        window = self.window
        self.view(run)
        count = len(window.project.tables)
        window.use_result_as_data()
        self.app.processEvents()
        new = window.selected[1]
        self.expect(len(window.project.tables) == count + 1 and list(window.project.tables[new].raw.columns)[0]
                    == "Filiale", "Use Result as Data did not make a worksheet")
        self.shot(window, "result-as-data")

    # -- big --------------------------------------------------------------------------------------------------
    def big(self):
        window = self.window
        window.project.add_tables({"grande": self.bench.worksheet()})
        options = self.bench.recipe()
        refused = self.analyse("grande", self.bench.too_large(), refused=pt.ROW_KEYS, shot="dialog-too-large")
        self.note(f"ID as row key refused in the dialog before building anything: {refused.get('text')}")
        timings = {}

        def script(dialog):
            started = time.perf_counter()
            fill(dialog, options)
            dialog.pivot.refresh_preview()
            timings["preview"] = time.perf_counter() - started
            dialog.tabs.setCurrentIndex(2)
            self.shot(dialog, "big-preview")
            dialog.accept()
            return True

        window.open_sheet(("data", "grande"))
        started = time.perf_counter()
        self.ask(window.actions["pivot_table"].trigger, script)
        self.wait()
        total = time.perf_counter() - started
        run = next(item for item in reversed(window.project.runs) if item.method == pt.METHOD)
        self.expect(run.calculation_error is None, f"50,000 rows: {run.calculation_error}")
        started = time.perf_counter()
        self.view(run)
        shown = time.perf_counter() - started
        self.shot(window, "big-result")
        table = run.result.tables[pt.PIVOT]
        described = run.result.tables[pt.COLUMNS]
        column = int(described.loc[(described["Aggregation"] == pt.MEDIAN) & (described["Kind"] == pt.TOTAL),
                                   "Result column"].iloc[0]) - 1
        started = time.perf_counter()
        dialog = self.rows_dialog(run, len(table) - 1, column)
        dialog.show()
        self.app.processEvents()
        opened = time.perf_counter() - started
        records = dialog.model.rowCount()
        self.shot(dialog, "big-source-rows")
        dialog.reject()
        dialog.deleteLater()
        value = list(window.project.tables["grande"].raw.columns).index("Importo")
        window.open_sheet(("data", "grande"))
        started = time.perf_counter()
        window.edit_cell("grande", 49_999, value, "1234.5")
        self.wait()
        edit = time.perf_counter() - started
        started = time.perf_counter()
        window.undo()
        self.wait()
        undo = time.perf_counter() - started
        pd.testing.assert_frame_equal(self.current(run).result.tables[pt.PIVOT], table, check_exact=True)
        self.note(f"50,000 rows, 3 keys × 10 months, 6 statistics ({table.shape[0]:,} × {table.shape[1]}): dialog "
                  f"preview {timings['preview']:.2f} s, dialog + calculation {total:.2f} s, sheet shown {shown:.2f} s, "
                  f"source rows of the grand total ({records:,} records) {opened:.2f} s, edit {edit:.2f} s, undo "
                  f"{undo:.2f} s (identical sheet)")

    # -- languages ----------------------------------------------------------------------------------------------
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
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "vendite.csv"
                path.write_bytes((DATA / "dati" / "vendite.csv").read_bytes())
                window.open_path(path)
                self.wait()
            window.project.add_tables({"tipi": self.adapter.frames(DATA / "dati")["tipi"]})
            window.project.dirty = False
            sales = window.project.tables["vendite"].raw
            self.expect(sales["Filiale"].tolist()[4] == "001", "the import did not keep 001 as text")
            window.open_sheet(("data", "vendite"))
            self.expect(window.actions["pivot_table"].isEnabled(), "Pivot table… is disabled")
            self.ask(window.actions["pivot_table"].trigger, self.first_dialog)
            self.wait()
            runs = {"mancanti-omessi": next(item for item in reversed(window.project.runs)
                                            if item.method == pt.METHOD)}
            self.expect(runs["mancanti-omessi"].options == self.adapter.recipe(pt.OMIT),
                        f"recipe {runs['mancanti-omessi'].options}")
            runs["mancanti-inclusi"] = self.analyse("vendite", self.adapter.recipe(pt.INCLUDE))
            runs["chiavi-tipizzate"] = self.analyse("tipi", self.adapter.recipe(pt.OMIT))
            self.verify(runs, first)
            shown = sum(self.digits(run) for run in runs.values())
            self.note(f"{shown} means and SDs shown with every stored digit")
            for case, run in runs.items():
                tables = run.result.tables
                self.expect(list(tables) == list(pt.SHEETS), f"sheets {list(tables)}")
                for position, sheet in enumerate(tables):
                    if case == "mancanti-omessi" or sheet == pt.PIVOT:
                        self.view(run, sheet)
                        self.shot(window, f"result-{case}-{position + 1}")
            if first:
                self.reference = {self._identity(run): {name: frame.copy() for name, frame in
                                                        run.result.tables.items()} for run in runs.values()}
                self.saved = self.folder / "pivot-table.alab"
                window.project.save(self.saved)
                self.reopen()
            self.source_rows(runs["mancanti-omessi"])
            self.edits(runs["mancanti-omessi"])
            self.use_as_data(runs["mancanti-omessi"])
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
            found = 0
            for position, reopened in enumerate(other.project.runs):
                other.open_sheet(("result", position))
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
            self.expect(found == 3, f"{found} pivot tables reopened with the same recipe")
            first = next(run for run in other.project.runs if run.title == "vendite"
                         and run.options.get(pt.MISSING_KEYS) == pt.OMIT)
            names = list(first.result.tables[pt.PIVOT].columns)
            self.expect(self.dialog_ids(first, 0, names.index("Mean · A"), other) == ["R01", "R02"],
                        "the reopened project lists other source rows")
            self.note(f"reopened and recalculated in {time.perf_counter() - started:.2f} s: identical sheets and "
                      "recipes, source rows of Nord × A again R01 and R02")
            self.view(first, window=other)
            self.shot(other, "reopened")
        finally:
            other.project.dirty = False
            other.close()
            other.deleteLater()
            self.app.processEvents()

    def report(self):
        screen = self.app.primaryScreen()
        geometry = screen.availableGeometry() if screen else QRect()
        lines = [f"Trama Qt · pivot table smoke · PySide6 {PYSIDE_VERSION} · platform "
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


def pt_text(key):
    from analisi.i18n import tr
    return tr(key)


def _size(text):
    if not text:
        return None
    width, _, height = text.lower().partition("x")
    return int(width), int(height)


def run(folder, languages=LANGUAGES, dark=False, size=None):
    from analisi.i18n import active_language, set_language
    from . import theme
    smoke = PivotSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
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
        print("Usage: python -m trama_qt.pivot_table_smoke FOLDER [--dark] [--size 1024x768]")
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
    print(f"Pivot table smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
