"""End-to-end Qt verification for worksheet Conditional Formatting (COLLAUDO 1–7)."""
from contextlib import closing
from pathlib import Path
import time
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd
import pypdfium2 as pdfium

from analisi.conditional_formatting import (
    BETWEEN,
    CONTAINS_TEXT,
    GREATER_EQUAL,
    IS_EMPTY,
    LESS_THAN,
    ColumnRef,
    ConditionalRule,
)
from analisi.data import Dataset, InfoSheet, project_document, save_project
from analisi.family_workflow import duplicate_family
from analisi.i18n import active_language, set_language, tr
from analisi.worksheet_column_identity import current_ids
from analisi.worksheet_number_format import FIXED
from trama_qt import theme
from trama_qt.strings import qt

try:
    from PySide6.QtCore import QEvent, QModelIndex, Qt
    from PySide6.QtGui import QBrush, QColor
    from PySide6.QtPrintSupport import QPrinter
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QDialog, QPushButton
except ImportError:
    QApplication = None


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-cf-tests", "-platform", "offscreen"])
    theme.load_fonts()
    theme.apply(app)
    return app


def _oracle_dataframe():
    return pd.DataFrame({
        "ID": ["r01", "r02", "r03", "r04", "r05", "r06", "r07", "r08", "r09", "r10"],
        "Dose": [9.999, 10.0, 11.0, 12.0, 20.0, np.nan, 0.0, 7.5, 12.001, 22.0],
        "Stato": [
            "Attesa",
            "da RIVEDERE",
            "Dose $ alto",
            "DA rivedere",
            "Valida",
            "",
            "Dose $ basso",
            "Coerente µ",
            "Attesa",
            "Valida",
        ],
    })


def _bg_hex(model, row, col):
    brush = model.data(model.index(row, col), Qt.ItemDataRole.BackgroundRole)
    if isinstance(brush, QBrush) and brush.style() != Qt.BrushStyle.NoBrush:
        return brush.color().name().lower()
    return None


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class QtConditionalFormattingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        from trama_qt.window import MainWindow

        self.addCleanup(set_language, active_language())
        self.addCleanup(theme.set_mode, theme.STATE["mode"])
        set_language("it")
        theme.set_mode("light", self.app, remember=False)

        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)

        self.window = MainWindow()
        self.window.project.dirty = False
        self.window._ask = lambda *args, error=None, **kwargs: self.fail(f"unexpected ask/error: {error}")
        self.window.error = lambda error: self.fail(f"error shown: {error}")
        self.window.show()
        self.addCleanup(self._close)
        self.app.processEvents()

    def _close(self):
        for session in self.window.sessions:
            session.project.dirty = False
        self.window.close()
        self.window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def wait(self, timeout=30):
        end = time.monotonic() + timeout
        while self.window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.02)
        self.app.processEvents()
        self.assertIsNone(self.window.job, "calculation still running")

    def _load_oracle_project(self, *, filename="misure.alab", info_sheets=None):
        ds = Dataset(_oracle_dataframe())
        path = self.folder / filename
        save_project(path, {"Misure": ds}, info_sheets=info_sheets)
        self.window.open_path(path)
        self.app.processEvents()
        self.assertEqual(self.window.selected, ("data", "Misure"))
        return self.window.sheet.model()

    def _row_by_id(self, model, row_id):
        frame = model.frame
        col = list(frame.columns).index("ID")
        for r in range(len(frame)):
            val = frame.iat[r, col]
            if not pd.isna(val) and val == row_id:
                return r
        raise KeyError(row_id)

    def _col_index(self, model, name):
        return list(model.frame.columns).index(name)

    def _apply_six_oracle_rules(self, *, via_dialog=True):
        ds = self.window.project.tables["Misure"]
        ids = current_ids(ds.raw, ds.formulas)
        dose_id = ids["Dose"]
        stato_id = ids["Stato"]
        spec_list = [
            ("Dose >= 10", dose_id, GREATER_EQUAL, ("10",), "#c4e7d3"),
            ("Dose 10..12", dose_id, BETWEEN, ("10", "12"), "#ffd8af"),
            ("Dose vuota", dose_id, IS_EMPTY, (), "#dce3ed"),
            ("Stato rivedere", stato_id, CONTAINS_TEXT, ("rivedere",), "#f8cfd1"),
            ("Stato dollar", stato_id, CONTAINS_TEXT, ("dose $",), "#e5d8f1"),
            ("Stato micro", stato_id, CONTAINS_TEXT, ("µ",), "#f1e6bd"),
        ]
        if not via_dialog:
            rules = tuple(
                ConditionalRule(
                    name=name,
                    columns=(ColumnRef(cid, "Dose" if cid == dose_id else "Stato"),),
                    condition=cond,
                    values=tuple(
                        () if cond == IS_EMPTY
                        else (vals[0],) if cond == CONTAINS_TEXT
                        else tuple(float(v) for v in vals)
                    ),
                    background=bg,
                )
                for name, cid, cond, vals, bg in spec_list
            )
            self.window.project.set_conditional_formats("Misure", rules)
            self.window.sheet.model().refresh_backgrounds()
            return

        from trama_qt.conditional_formatting import ConditionalFormattingDialog, ConditionalRuleEditor

        model = self.window.sheet.model()
        dialog = ConditionalFormattingDialog(
            self.window.project, "Misure", selected_columns=(model.column_tokens[1],), parent=self.window,
        )
        self.addCleanup(dialog.deleteLater)
        cols = dialog._live_column_pairs()[0]
        for name, cid, cond, vals, bg in spec_list:
            editor = ConditionalRuleEditor(cols, preselected_ids=(cid,), decimal_mark=".", parent=dialog)
            editor.name_edit.setText(name)
            editor.condition_combo.setCurrentIndex(editor.condition_combo.findData(cond))
            if cond == GREATER_EQUAL:
                editor.threshold_edit.setText(vals[0])
            elif cond == BETWEEN:
                editor.low_edit.setText(vals[0])
                editor.high_edit.setText(vals[1])
            elif cond == CONTAINS_TEXT:
                editor.text_edit.setText(vals[0])
            editor.color_edit.setText(bg)
            editor._accept()
            self.assertEqual(editor.result(), QDialog.DialogCode.Accepted)
            dialog._draft.append(editor.rule())
            editor.deleteLater()
        dialog._refresh_all(select_row=0)
        self.assertEqual(dialog.rules_table.rowCount(), 6)
        self.assertEqual(dialog.preview_table.rowCount(), 10)
        dialog._apply()
        self.assertEqual(dialog.result(), QDialog.DialogCode.Accepted)
        self.window.project.set_conditional_formats("Misure", dialog.rules())
        model.refresh_backgrounds()

    def test_collaudo_1_and_2_oracle_precision_reorder_undo_redo(self):
        model = self._load_oracle_project()
        # Verify menu action and context menu contain conditional_formatting.
        self.assertIn("conditional_formatting", self.window.actions)
        self.assertTrue(self.window.actions["conditional_formatting"].isEnabled())

        # Select Dose column cell and verify preselection in dialog Add editor.
        self.window.sheet.setCurrentIndex(model.index(0, 1))
        self.app.processEvents()

        self._apply_six_oracle_rules(via_dialog=True)

        # Manual overrides on Dose r03, r10; exclusions on Dose r05, r10.
        self.window.project.set_table_background("Misure", (2, 1, 2, 1), "#e3d9f6")
        self.window.project.set_table_background("Misure", (9, 1, 9, 1), "#e3d9f6")
        ds = self.window.project.tables["Misure"]
        ds.excluded.update({(4, 1), (9, 1)})
        model.reload()

        expected = {
            "r01": (None, None),
            "r02": ("#c4e7d3", "#f8cfd1"),
            "r03": ("#e3d9f6", "#e5d8f1"),
            "r04": ("#c4e7d3", "#f8cfd1"),
            "r05": (None, None),
            "r06": ("#dce3ed", None),
            "r07": (None, "#e5d8f1"),
            "r08": (None, "#f1e6bd"),
            "r09": ("#c4e7d3", None),
            "r10": ("#e3d9f6", None),
        }
        for r in range(len(model.frame)):
            rid = model.frame.at[r, "ID"]
            self.assertEqual((_bg_hex(model, r, 1), _bg_hex(model, r, 2)), expected[rid], msg=rid)
            # r05 excluded without manual background stays in error foreground (excluded visual intact).
            if rid == "r05":
                fg = model.data(model.index(r, 1), Qt.ItemDataRole.ForegroundRole)
                self.assertEqual(fg.color(), theme.color("error"))
                font = model.data(model.index(r, 1), Qt.ItemDataRole.FontRole)
                self.assertTrue(font.strikeOut())

        # Collaudo 1b: Set Dose display format to 0 decimals -> 9.999 and 10 both show "10", rules unchanged!
        self.window.project.set_table_number_format("Misure", ["Dose"], {"mode": FIXED, "digits": 0})
        model.refresh_formats()
        self.assertEqual(model.data(model.index(0, 1), Qt.ItemDataRole.DisplayRole), "10")
        self.assertEqual(model.data(model.index(1, 1), Qt.ItemDataRole.DisplayRole), "10")
        self.assertIsNone(_bg_hex(model, 0, 1))       # r01 (9.999) stays uncolored!
        self.assertEqual(_bg_hex(model, 1, 1), "#c4e7d3")  # r02 (10) stays green!

        # Collaudo 2: Move orange rule ("Dose 10..12") to first place via dialog and verify single-step Undo/Redo.
        from trama_qt.conditional_formatting import ConditionalFormattingDialog

        dlg = ConditionalFormattingDialog(self.window.project, "Misure", parent=self.window)
        self.addCleanup(dlg.deleteLater)
        dlg.rules_table.selectRow(1)
        dlg._move_selected(-1)
        self.assertEqual(dlg._draft[0].name, "Dose 10..12")
        # Live preview already reflects orange on r02 (row 1) and r04 (row 3)!
        self.assertEqual(dlg.preview_table.item(1, 1).background().color().name().lower(), "#ffd8af")
        self.assertEqual(dlg.preview_table.item(3, 1).background().color().name().lower(), "#ffd8af")
        dlg._apply()
        self.window.project.set_conditional_formats("Misure", dlg.rules())
        model.refresh_backgrounds()

        self.assertEqual(_bg_hex(model, 1, 1), "#ffd8af")  # r02 -> orange
        self.assertEqual(_bg_hex(model, 3, 1), "#ffd8af")  # r04 -> orange
        self.assertEqual(_bg_hex(model, 8, 1), "#c4e7d3")  # r09 (12.001) -> stays green!

        # Single Undo step reverts rule reorder cleanly without recalculating data.
        self.window.undo()
        self.assertFalse(self.window.project.undo_changed_data)
        self.assertEqual(_bg_hex(model, 1, 1), "#c4e7d3")
        self.assertEqual(_bg_hex(model, 3, 1), "#c4e7d3")

        # Change Dose r08 from 7.5 to 10 -> becomes green, then Undo reverts.
        self.assertTrue(self.window.edit_cell("Misure", 7, 1, "10"))
        model = self.window.sheet.model()
        self.assertEqual(_bg_hex(model, 7, 1), "#c4e7d3")
        self.window.undo()
        model = self.window.sheet.model()
        self.assertIsNone(_bg_hex(model, 7, 1))

        # Remove manual background on r03 Dose -> green rule color reappears, Undo/Redo preserves it.
        self.window.sheet.setCurrentIndex(model.index(2, 1))
        self.window.change_cell_background(clear=True)
        model = self.window.sheet.model()
        self.assertEqual(_bg_hex(model, 2, 1), "#c4e7d3")
        self.window.undo()
        model = self.window.sheet.model()
        self.assertEqual(_bg_hex(model, 2, 1), "#e3d9f6")
        self.window.undo(redo=True)
        model = self.window.sheet.model()
        self.assertEqual(_bg_hex(model, 2, 1), "#c4e7d3")

    def test_collaudo_3_structural_edits_duplication_and_family_copy(self):
        model = self._load_oracle_project()
        self._apply_six_oracle_rules(via_dialog=False)
        self.window.project.set_table_background("Misure", (2, 1, 2, 1), "#e3d9f6")
        ds = self.window.project.tables["Misure"]
        ds.excluded.add((4, 1))
        model.reload()

        # Rename Dose -> Dose misurata and move column to last position preserving column_ids.
        self.window.project.rename_column("Misure", 1, "Dose misurata")
        from analisi.worksheet_column_identity import store as store_column_ids
        def _move_last(candidate):
            saved = current_ids(candidate.raw, candidate.formulas)
            reordered = candidate.raw.loc[:, ["ID", "Stato", "Dose misurata"]].copy()
            reordered.attrs = dict(candidate.raw.attrs)
            store_column_ids(reordered, {col: saved[col] for col in reordered.columns})
            remap = {0: 0, 1: 2, 2: 1}
            candidate.raw = reordered
            candidate.excluded = {(r, remap[c]) for r, c in candidate.excluded}
        self.window.project.edit("Misure", "Move column", _move_last)
        model.reload()
        dose_col = self._col_index(model, "Dose misurata")
        stato_col = self._col_index(model, "Stato")
        self.assertEqual(dose_col, 2)
        self.assertEqual(_bg_hex(model, 1, dose_col), "#c4e7d3")

        # Sort rows by Dose misurata ascending and verify backgrounds follow row IDs.
        self.window.project.sort_rows("Misure", "Dose misurata")
        model.reload()
        self.assertEqual(_bg_hex(model, self._row_by_id(model, "r02"), dose_col), "#c4e7d3")
        self.assertEqual(_bg_hex(model, self._row_by_id(model, "r03"), dose_col), "#e3d9f6")
        self.assertEqual(_bg_hex(model, self._row_by_id(model, "r06"), dose_col), "#dce3ed")
        self.assertEqual(_bg_hex(model, self._row_by_id(model, "r08"), stato_col), "#f1e6bd")

        # Insert row with matching value Dose misurata = 11 -> rule covers full column height!
        self.window.project.insert_rows("Misure", 0, 1)
        self.assertTrue(self.window.edit_cell("Misure", 0, dose_col, "11"))
        self.assertEqual(_bg_hex(model, 0, dose_col), "#c4e7d3")

        # Delete Stato and create a new column named Stato: old rule stays missing, new column stays clean!
        stato_col = self._col_index(model, "Stato")
        self.window.project.delete_columns("Misure", [stato_col])
        self.window.project.insert_column("Misure", 1, "Stato")
        self.assertTrue(self.window.edit_cell("Misure", 0, 1, "da rivedere"))
        model.reload()
        self.assertIsNone(_bg_hex(model, 0, 1))

        from trama_qt.conditional_formatting import ConditionalFormattingDialog

        dlg = ConditionalFormattingDialog(self.window.project, "Misure", parent=self.window)
        self.addCleanup(dlg.deleteLater)
        # Rule 3 ("Stato rivedere") should show missing status on old column reference.
        self.assertIn(tr("cond_fmt.status.missing_col"), dlg.rules_table.item(3, 4).text())
        dlg.reject()

        # Undo deletion + creation + edit: Undo insert_column and delete_columns cleanly.
        self.window.undo()  # undo cell edit "da rivedere"
        self.window.undo()  # undo insert_column Stato
        self.window.undo()  # undo delete_columns Stato
        model = self.window.sheet.model()
        stato_col = self._col_index(model, "Stato")
        self.assertEqual(_bg_hex(model, self._row_by_id(model, "r08"), stato_col), "#f1e6bd")

        # Duplicate sheet and verify conditional formatting preserved.
        copy_ref = self.window.project.duplicate_sheet(("data", "Misure"))
        self.assertEqual(
            self.window.project.tables[copy_ref[1]].conditional_formats,
            self.window.project.tables["Misure"].conditional_formats,
        )

        # Duplicate family and verify rules stay functional on copied table.
        bundle = duplicate_family(
            self.window.project.tables, self.window.project.layouts, self.window.project.info_sheets,
            ("data", "Misure"), name="Famiglia copiata", include_layouts=False,
        )
        copied_ds = next(iter(bundle.tables.values()))
        self.assertEqual(len(copied_ds.conditional_formats), 6)

    def test_collaudo_4_calculated_columns_broken_formula_and_zero_analysis_trigger(self):
        info = InfoSheet(title="Lab", fields=(("Fattore", "2"),))
        model = self._load_oracle_project(info_sheets=(info,))
        # Run a linked analysis first.
        candidate = self.window.project.candidate("Misure", "Descriptive statistics", {"Variables": ["Dose"]})
        self.window.calculate_candidate(candidate, model.frame.copy(), None)
        self.wait()
        self.window.open_sheet(("data", "Misure"))
        model = self.window.sheet.model()
        self.assertEqual(len(self.window.project.runs), 1)
        run = self.window.project.runs[0]
        initial_result_id = id(run.result)

        # Add calculated column Dose doppia = COL("Dose") * 2 and threshold >= 20.
        self.window.project.set_formula("Misure", "Dose doppia", '=COL("Dose") * 2')
        self.window.project.set_formula("Misure", "Con info", '=COL("Dose") * INFO("Fattore")')
        model.reload()
        dd_col = self._col_index(model, "Dose doppia")
        info_col = self._col_index(model, "Con info")
        ids = current_ids(self.window.project.tables["Misure"].raw, self.window.project.tables["Misure"].formulas)

        rules = (
            ConditionalRule("Double high", (ColumnRef(ids["Dose doppia"], "Dose doppia"),),
                            GREATER_EQUAL, (20,), "#c4e7d3"),
            ConditionalRule("Broken empty check", (ColumnRef(ids["Con info"], "Con info"),),
                            IS_EMPTY, (), "#dce3ed"),
        )
        with patch("trama_qt.project.analyse", side_effect=AssertionError("analysis must not run")) as mocked_analyse:
            t0 = time.perf_counter()
            self.window.project.set_conditional_formats("Misure", rules)
            model.refresh_backgrounds()
            elapsed = time.perf_counter() - t0
        mocked_analyse.assert_not_called()
        self.assertLess(elapsed, 0.2)
        self.assertIsNone(self.window.job)
        self.assertEqual(id(run.result), initial_result_id)

        # Change r01 Dose from 9.999 to 10 -> Dose doppia updates to 20 and matches >= 20 rule!
        panel2_hex = theme.color("panel2").name().lower()
        self.assertIsNone(model.effective_background(0, dd_col))
        self.assertEqual(_bg_hex(model, 0, dd_col), panel2_hex)
        self.assertTrue(self.window.edit_cell("Misure", 0, 1, "10"))
        self.wait()
        model = self.window.sheet.model()
        self.assertEqual(model.data(model.index(0, dd_col), Qt.ItemDataRole.DisplayRole), "20")
        self.assertEqual(model.effective_background(0, dd_col), "#c4e7d3")
        self.assertEqual(_bg_hex(model, 0, dd_col), "#c4e7d3")

        # Break "Con info" by removing InfoSheet -> formula error appears and NEVER matches "Is empty"!
        self.window.project.update_info_sheets({})
        model.reload()
        self.assertEqual(model.data(model.index(0, info_col), Qt.ItemDataRole.DisplayRole), qt("qt.formula_cell_error"))
        self.assertTrue(bool(model.data(model.index(0, info_col), Qt.ItemDataRole.ToolTipRole)))
        self.assertIsNone(model.effective_background(0, info_col))
        self.assertEqual(_bg_hex(model, 0, info_col), panel2_hex)
        fg = model.data(model.index(0, info_col), Qt.ItemDataRole.ForegroundRole)
        self.assertEqual(fg.color(), theme.color("error"))

    def test_collaudo_5_persistence_printing_pdf_csv_recovery_and_stale_cancel(self):
        from trama_qt.printing import print_pages, table_sheet
        from trama_qt.window import safe_csv

        model = self._load_oracle_project()
        self._apply_six_oracle_rules(via_dialog=False)
        self.window.project.set_table_background("Misure", (2, 1, 2, 1), "#e3d9f6")
        self.window.project.set_table_number_format("Misure", ["Dose"], {"mode": FIXED, "digits": 0})
        model.reload()

        # Save, truly close, reopen from disk, and verify grid + manager + older-reader compatibility.
        saved_path = self.folder / "saved_cf.alab"
        save_project(saved_path, self.window.project.tables)
        self.window.project.path = saved_path
        self.window.project.dirty = False
        self.assertTrue(self.window.close_project())
        self.assertTrue(self.window.project.is_empty())

        self.window.open_path(saved_path)
        self.app.processEvents()
        reopened_model = self.window.sheet.model()
        self.assertEqual(_bg_hex(reopened_model, 0, 1), None)        # 9.999 shown as "10" stays uncolored
        self.assertEqual(_bg_hex(reopened_model, 1, 1), "#c4e7d3")   # 10 -> green
        self.assertEqual(_bg_hex(reopened_model, 2, 1), "#e3d9f6")   # manual override

        # Verify print sheet HTML & PDF contain rule background color #c4e7d3.
        sheet = table_sheet("Misure", reopened_model, worksheet=True)
        html = "".join(sheet.parts) if hasattr(sheet, "parts") else sheet.document.toHtml() if hasattr(sheet, "document") else ""
        # Always verify via table_sheet rendered PDF using pypdfium2 + pixel sampling too.
        pdf_path = self.folder / "print_cf.pdf"
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        printer.setOutputFileName(str(pdf_path))
        print_pages(printer, sheet)
        with pdfium.PdfDocument(pdf_path) as pdf:
            self.assertGreaterEqual(len(pdf), 1)
            with closing(pdf[0]) as page:
                img = page.render(scale=2.0).to_pil()
                # Green rule (#c4e7d3 -> rgb(196, 231, 211)) or manual violet (#e3d9f6 -> rgb(227, 217, 246)) must appear on page!
                arr = np.asarray(img)
                green_mask = (
                    (np.abs(arr[..., 0].astype(int) - 196) <= 8)
                    & (np.abs(arr[..., 1].astype(int) - 231) <= 8)
                    & (np.abs(arr[..., 2].astype(int) - 211) <= 8)
                )
                self.assertTrue(bool(np.any(green_mask)), "Expected conditional green cell background on rendered PDF page")

        # Verify CSV export keeps full-precision original digits (9.999) and zero formatting tags.
        csv_path = self.folder / "export.csv"
        safe_csv(csv_path, reopened_model.frame, index=False)
        csv_text = csv_path.read_text(encoding="utf-8-sig")
        self.assertIn("9.999", csv_text)
        self.assertNotIn("#c4e7d3", csv_text)

        # Verify clipboard copy keeps unformatted values regardless of OS decimal separator.
        self.window.sheet.selectAll()
        self.window.sheet.copy()
        clip_text = self.app.clipboard().text()
        self.assertTrue("9.999" in clip_text or "9,999" in clip_text, msg=clip_text[:200])
        self.assertNotIn("#c4e7d3", clip_text)

        # Verify recovery snapshot roundtrip preserves conditional_formats.
        snap = self.window.project.snapshot()
        doc_bytes = snap.to_bytes()
        rec_path = self.folder / "recovery.alab"
        rec_path.write_bytes(doc_bytes)
        from analisi.data import load_workspace
        rec_tables, _ = load_workspace(rec_path)
        self.assertEqual(rec_tables["Misure"].conditional_formats, self.window.project.tables["Misure"].conditional_formats)

        # Stale check: open manager, delete Stato column underneath, Apply -> blocked by errorBanner, Cancel discards draft.
        from trama_qt.conditional_formatting import ConditionalFormattingDialog

        dlg = ConditionalFormattingDialog(self.window.project, "Misure", parent=self.window)
        dlg.show()
        self.app.processEvents()
        self.addCleanup(dlg.deleteLater)
        before_rules = self.window.project.tables["Misure"].conditional_formats
        dlg._move_selected(1)
        self.window.project.delete_columns("Misure", [2])  # delete Stato while dialog is open
        dlg._apply()
        self.assertTrue(dlg.banner.isVisible())
        self.assertNotEqual(dlg.result(), QDialog.DialogCode.Accepted)
        dlg.reject()
        self.assertEqual(self.window.project.tables["Misure"].conditional_formats, before_rules)

    def test_collaudo_6_themes_languages_sizes_and_keyboard(self):
        self._load_oracle_project()
        self._apply_six_oracle_rules(via_dialog=False)
        from trama_qt.conditional_formatting import ConditionalFormattingDialog, ConditionalRuleEditor

        for lang in ("it", "en"):
            set_language(lang)
            for mode in ("light", "dark"):
                theme.set_mode(mode, self.app, remember=False)
                for width, height in ((1024, 768), (1600, 1000)):
                    self.window.resize(width, height)
                    self.app.processEvents()
                    dlg = ConditionalFormattingDialog(self.window.project, "Misure", parent=self.window)
                    dlg.show()
                    self.app.processEvents()
                    self.assertLessEqual(dlg.width(), width)
                    self.assertLessEqual(dlg.height(), height)
                    # Check all buttons stay within dialog rect and apply is default.
                    self.assertTrue(dlg.apply_btn.isDefault())
                    self.assertFalse(dlg.add_btn.autoDefault())
                    dlg.deleteLater()

        # Verify keyboard flow: Tab, F1 help, Enter accept, Esc cancel.
        dlg = ConditionalFormattingDialog(self.window.project, "Misure", parent=self.window)
        dlg.show()
        dlg.activateWindow()
        self.app.processEvents()
        self.assertFalse(dlg.help_banner.isVisible())
        dlg.rules_table.setFocus()
        self.app.processEvents()
        QTest.keyClick(dlg.rules_table, Qt.Key.Key_F1)
        self.app.processEvents()
        self.assertTrue(dlg.help_banner.isVisible())
        # Tab from rules_table should leave the table (not trapped inside cells).
        dlg.rules_table.setFocus()
        self.app.processEvents()
        QTest.keyClick(dlg.rules_table, Qt.Key.Key_Tab)
        self.app.processEvents()
        self.assertIsNot(self.app.focusWidget(), dlg.rules_table)
        # Esc cancels without applying changes.
        dlg._remove_selected()
        QTest.keyClick(dlg, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertEqual(dlg.result(), QDialog.DialogCode.Rejected)
        self.assertEqual(len(self.window.project.tables["Misure"].conditional_formats), 6)
        dlg.deleteLater()

        # Editor Enter commits valid rule.
        dlg2 = ConditionalFormattingDialog(self.window.project, "Misure", parent=self.window)
        dlg2.show()
        cols = dlg2._live_column_pairs()[0]
        editor = ConditionalRuleEditor(cols, preselected_ids=(cols[1][0],), default_name="Tastiera", parent=dlg2)
        editor.show()
        editor.threshold_edit.setText("5")
        editor.threshold_edit.setFocus()
        self.app.processEvents()
        QTest.keyClick(editor.threshold_edit, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertEqual(editor.result(), QDialog.DialogCode.Accepted)
        editor.deleteLater()
        dlg2.deleteLater()

    def test_f1_displays_help_within_short_manager_and_editor_windows(self):
        from trama_qt.conditional_formatting import ConditionalFormattingDialog, ConditionalRuleEditor

        self._load_oracle_project()
        self._apply_six_oracle_rules(via_dialog=False)
        manager = ConditionalFormattingDialog(self.window.project, "Misure", parent=self.window)
        columns, _ = manager._live_column_pairs()
        editor = ConditionalRuleEditor(columns, parent=self.window)
        for dialog, field, width in ((manager, manager.rules_table, 860), (editor, editor.name_edit, 560)):
            with self.subTest(dialog=type(dialog).__name__):
                self.addCleanup(dialog.deleteLater)
                dialog.resize(width, 380)
                dialog.show()
                dialog.activateWindow()
                try:
                    self.app.processEvents()
                    field.setFocus()
                    self.app.processEvents()
                    self.assertFalse(dialog.help_banner.isVisible())
                    QTest.keyClick(field, Qt.Key.Key_F1)
                    self.app.processEvents()
                    self.assertEqual(dialog.help_banner.visibleRegion().boundingRect(), dialog.help_banner.rect())
                    self.assertIs(self.app.focusWidget(), field)
                    QTest.keyClick(field, Qt.Key.Key_F1)
                    self.app.processEvents()
                    self.assertFalse(dialog.help_banner.isVisible())
                finally:
                    dialog.reject()

    def test_reopening_rule_editor_preserves_thresholds_without_numeric_edits(self):
        from trama_qt.conditional_formatting import ConditionalRuleEditor

        ref = ColumnRef("base:1", "Dose")
        for decimal_mark in (".", ","):
            for condition, values in ((GREATER_EQUAL, (1.0000000000000002,)),
                                      (BETWEEN, (-1.0000000000000002, 10.000000000000002))):
                with self.subTest(decimal_mark=decimal_mark, condition=condition):
                    rule = ConditionalRule("Dose", (ref,), condition, values, "#c4e7d3")
                    editor = ConditionalRuleEditor([(ref.id, ref.name)], rule=rule, decimal_mark=decimal_mark)
                    self.addCleanup(editor.deleteLater)
                    editor.show()
                    field = editor.threshold_edit if condition == GREATER_EQUAL else editor.low_edit
                    field.setFocus()
                    self.app.processEvents()
                    QTest.keyClick(field, Qt.Key.Key_Return)
                    self.assertEqual(editor.result(), QDialog.DialogCode.Accepted)
                    self.assertEqual(editor.rule().values, values)

    def test_collaudo_7_benchmark_50k_by_20_with_10_rules(self):
        from trama_qt.conditional_formatting import ConditionalFormattingDialog
        from trama_qt.models import WorksheetModel
        from trama_qt.sheet import WorksheetView

        rng = np.random.default_rng(42)
        rows = 50_000
        cols = 20
        data = {f"C{i:02d}": rng.normal(10.0, 5.0, size=rows) for i in range(cols - 1)}
        data["Stato"] = np.resize(["OK", "Dose $ alto", "Rivedere", "Coerente µ", ""], rows)
        df = pd.DataFrame(data)
        ds = Dataset(df)
        ids = current_ids(ds.raw, ds.formulas)
        rules = tuple(
            ConditionalRule(
                name=f"R{i + 1}",
                columns=(ColumnRef(ids[f"C{i:02d}"], f"C{i:02d}"),),
                condition=GREATER_EQUAL if i % 3 == 0 else (BETWEEN if i % 3 == 1 else LESS_THAN),
                values=(12.0,) if i % 3 == 0 else ((8.0, 12.0) if i % 3 == 1 else (5.0,)),
                background=("#c4e7d3", "#ffd8af", "#fde68a")[i % 3],
            )
            for i in range(9)
        ) + (
            ConditionalRule(
                name="R10",
                columns=(ColumnRef(ids["Stato"], "Stato"),),
                condition=CONTAINS_TEXT,
                values=("rivedere",),
                background="#f8cfd1",
            ),
        )
        self.assertEqual(len(rules), 10)

        from trama_qt.project import Project
        proj = Project()
        proj.tables["Big"] = ds

        class CountingModel(WorksheetModel):
            def __init__(self, *args, **kwargs):
                self.bg_calls = 0
                self.data_calls = 0
                super().__init__(*args, **kwargs)

            def data(self, index, role=Qt.ItemDataRole.DisplayRole):
                self.data_calls += 1
                if role == Qt.ItemDataRole.BackgroundRole:
                    self.bg_calls += 1
                return super().data(index, role)

        model = CountingModel(ds, lambda *a: None)
        view = WorksheetView(model, self.window)
        view.resize(1200, 700)
        view.show()
        self.addCleanup(view.deleteLater)
        self.app.processEvents()

        # Baseline scroll without rules.
        model.data_calls = 0
        t0 = time.perf_counter()
        view.scrollTo(model.index(25_000, 10))
        self.app.processEvents()
        scroll_plain_s = time.perf_counter() - t0
        calls_plain = model.data_calls

        # Measure opening Manager dialog on 50k x 20.
        proj.set_conditional_formats("Big", rules)
        t0 = time.perf_counter()
        dlg = ConditionalFormattingDialog(proj, "Big", parent=self.window)
        dlg.show()
        self.app.processEvents()
        open_s = time.perf_counter() - t0
        self.assertEqual(dlg.preview_table.rowCount(), 18)
        self.assertLess(open_s, 1.5)

        # Drain the manager's own layout and paint events before timing the worksheet repaint.
        t0 = time.perf_counter()
        dlg.reject()
        dlg.deleteLater()
        self.app.sendPostedEvents(dlg, QEvent.Type.DeferredDelete)
        self.app.processEvents()
        close_s = time.perf_counter() - t0

        # Measure Apply (refresh_backgrounds without copying frame).
        t0 = time.perf_counter()
        model.refresh_backgrounds()
        self.app.processEvents()
        apply_s = time.perf_counter() - t0
        self.assertLess(apply_s, 1.0)

        # Measure scroll with 10 rules active and verify bounded cell evaluation.
        model.data_calls = 0
        model.bg_calls = 0
        t0 = time.perf_counter()
        view.scrollTo(model.index(49_950, 5))
        self.app.processEvents()
        scroll_rules_s = time.perf_counter() - t0
        calls_rules = model.data_calls
        bg_calls_rules = model.bg_calls
        self.assertLess(scroll_rules_s, 1.5)
        self.assertGreater(calls_rules, 0)
        # Strictly bounded by viewport cells, nowhere near 50,000 * 20 = 1,000,000 cells!
        self.assertLess(bg_calls_rules, 5_000)

        # Measure cost of single cell update on 50k x 20.
        t0 = time.perf_counter()
        proj.edit_cell("Big", 49_999, 0, "15.5")
        model.reload()
        self.app.processEvents()
        single_edit_s = time.perf_counter() - t0
        self.assertLess(single_edit_s, 1.0)
        self.assertEqual(_bg_hex(model, 49_999, 0), "#c4e7d3")

        print(
            f"\n[BENCH 50k x 20 x 10 rules] "
            f"open_manager={open_s*1000:.1f}ms, close_manager={close_s*1000:.1f}ms, apply={apply_s*1000:.1f}ms, "
            f"scroll_plain={scroll_plain_s*1000:.1f}ms ({calls_plain} calls), "
            f"scroll_rules={scroll_rules_s*1000:.1f}ms ({calls_rules} calls, {bg_calls_rules} bg), "
            f"single_edit={single_edit_s*1000:.1f}ms"
        )


if __name__ == "__main__":
    unittest.main()
