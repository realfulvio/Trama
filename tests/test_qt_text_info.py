"""Classica Qt: import a text preamble together with the worksheet."""
import unittest
from unittest.mock import patch

from tests.test_qt_source_link import QApplication, SourceLinkWindowCase

TAGGED = ('<Notes>\r\nFirst, line\r\n\r\nSecond\r\n</Notes>\r\n'
          '<title>\r\nDose study\r\n</title>\r\n<INFO>\r\n"Lot, ID", "0017"\r\n'
          'Dose\t2.000000000000001\r\n</INFO>\r\nX;Y\r\n1;2,5\r\n2;4,5*\r\n')


def set_range(info, name, first, last):
    info.modes[name].setCurrentIndex(2)
    for box, value in zip(info.bounds[name], (first, last)):
        box.setValue(value)


@unittest.skipUnless(QApplication, "PySide6 required")
class TextInfoTests(SourceLinkWindowCase):
    def dialog(self, text=TAGGED, **kwargs):
        from trama_qt.text_import import TextImportDialog
        path = self.folder / "study.csv"
        path.write_bytes(text.encode("utf-8-sig"))
        dialog = TextImportDialog(self.window, path, **kwargs)
        self.addCleanup(dialog.deleteLater)
        return dialog

    def test_stars_before_and_after_in_preview_data_and_link_settings(self):
        text = "ID;Value\n001; *-1,25 \n002;2,5*\n003;*999\n004;*3,5*\n005;4,5\n"
        dialog = self.dialog(text)
        self.assertFalse(dialog.mark_excluded.isChecked())
        self.assertEqual(dialog.table.model().index(0, 1).data(), " *-1,25 ")
        dialog.missing.setText("999")
        dialog.mark_excluded.setChecked(True)
        dialog.link.setChecked(True)
        dialog.refresh_preview()
        self.assertEqual(dialog.table.model().index(0, 1).data(), "* -1.25")
        self.assertEqual(dialog.table.model().index(2, 1).data(), "")
        self.assertEqual(dialog.table.model().index(3, 1).data(), "* 3.5")
        dialog.accept()
        self.assertEqual(dialog.result.attrs["excluded"], [(0, 1), (1, 1), (3, 1)])
        self.assertEqual(dialog.result["ID"].tolist(), ["001", "002", "003", "004", "005"])
        self.assertTrue(dialog.link_spec.options.leading_star)
        again = self.dialog(text, preset=dialog.link_spec, relink=True)
        self.assertTrue(again.options().leading_star)
        again.star_position.setCurrentIndex(again.star_position.findData(False))
        again.refresh_preview()
        self.assertEqual(again.table.model().index(0, 1).data(), " *-1,25 ")
        self.assertFalse(again.options().leading_star)
        again.accept()
        legacy = self.dialog(text, preset=again.link_spec, relink=True)
        self.assertTrue(legacy.mark_excluded.isChecked())
        self.assertFalse(legacy.star_position.currentData())
        self.assertEqual(legacy.table.model().index(0, 1).data(), " *-1,25 ")

    def test_import_preamble_and_reopen(self):
        from PySide6.QtCore import Qt
        from trama_qt.text_import import TextImportDialog
        from trama_qt.project import Project
        from trama_qt.info_defaults import InfoDefaults
        self.window.info_defaults = InfoDefaults(True, False, (("Dose", ""), ("Device", "A")))
        self.window.project.new_table("Dose study")
        path = self.folder / "study.csv"
        path.write_bytes(TAGGED.encode("utf-8-sig"))

        def submit(dialog):
            self.assertEqual(dialog.table.model().headerData(0, Qt.Horizontal), "X")
            self.assertIn("0017", dialog.info.preview.toPlainText())
            dialog.bounds["first_row"].setText("2")
            dialog.mark_excluded.setChecked(True)
            dialog.accept()
            return dialog.DialogCode.Accepted

        with patch.object(TextImportDialog, "exec", submit):
            self.window.open_path(path, import_data=True)
        self.assertEqual(self.errors, [])
        project = self.window.project
        self.assertEqual(self.window.selected, ("data", "Dose study (2)"))
        target = self.folder / "test.alab"
        project.save(target)
        loaded = Project(1)
        loaded.load(target)
        for instance in (project, loaded):
            sheet, = instance.info_sheets.values()
            self.assertEqual(sheet.table, "Dose study (2)")
            self.assertEqual(sheet.notes, "First, line\n\nSecond")
            self.assertEqual(sheet.fields, (("Dose", "2.000000000000001"), ("Device", "A"), ("Lot, ID", "0017")))
            data = instance.tables[sheet.table]
            self.assertEqual(data.info["lot, id"], "0017")
            self.assertEqual(data.frame().iloc[0, 1], 4.5)
            self.assertTrue(data.frame(mask_excluded=True).isna().iloc[0, 1])

    def test_ranges_and_conflicts(self):
        dialog = self.dialog("Lot\t012\nfirst\nsecond\nX,Y\n1,2\n")
        set_range(dialog.info, "Info", 1, 1)
        set_range(dialog.info, "Notes", 1, 3)
        dialog.accept()
        self.assertIsNone(dialog.result)
        set_range(dialog.info, "Notes", 2, 6)
        dialog.accept()
        self.assertIsNone(dialog.result)
        set_range(dialog.info, "Notes", 2, 3)
        dialog.refresh_preview()
        self.assertFalse(dialog.link.isEnabled())
        dialog.accept()
        self.assertEqual(dialog.imported_info.fields, (("Lot", "012"),))
        self.assertEqual(dialog.imported_info.notes, "first\nsecond")
        self.assertEqual(dialog.result.values.tolist(), [[1, 2]])

    def test_keep_existing_identity_and_refresh_formula_context(self):
        from analisi.info import InfoSheet, NOTE_BOLD
        from trama_qt.text_import import TextImportDialog
        project = self.window.project
        project.new_table("Other")
        sheet = InfoSheet("Run", (("dose", "1"),), "Older", note_styles=((0, 5, NOTE_BOLD),))
        project.update_info_sheets({sheet.uid: sheet})
        path = self.folder / "study.csv"
        path.write_bytes(TAGGED.encode())

        def submit(dialog):
            dialog.info.target.setCurrentIndex(dialog.info.target.findData(sheet.uid))
            dialog.refresh_preview()
            self.assertIn("dose", dialog.info.preview.toPlainText())
            dialog.accept()
            return dialog.DialogCode.Accepted

        with patch.object(TextImportDialog, "exec", submit):
            self.window.open_path(path, import_data=True)
        self.assertEqual(self.errors, [])
        updated, = project.info_sheets.values()
        self.assertEqual(updated.uid, sheet.uid)
        self.assertEqual(updated.note_styles, sheet.note_styles)
        self.assertEqual(updated.notes, "Older\nFirst, line\n\nSecond")
        self.assertEqual(updated.fields[0], ("dose", "2.000000000000001"))
        for data in project.tables.values():
            self.assertEqual(data.info["dose"], "2.000000000000001")

    def test_invalid_input_never_reuses_previous_preview(self):
        for block in ("<Info>\nx,1\n", "<Info>\na,1\nA,2\n</info>\n", "<Info>\nA,2,3\n</Info>\n",
                      "<Title>\nx\ny\n</Title>\n", "<Notes>\nx\n</Notes>\n<Notes>\ny\n</Notes>\n"):
            with self.subTest(block=block):
                dialog = self.dialog(block + "X,Y\n1,2\n")
                dialog.accept()
                self.assertIsNone(dialog.result)
                self.assertTrue(dialog.summary.text())
        dialog = self.dialog()
        set_range(dialog.info, "Notes", 3, 5)
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertIsNone(dialog.imported_info)

    def test_independent_choices_raw_and_relink(self):
        dialog = self.dialog()
        dialog.info.modes["Info"].setCurrentIndex(0)
        dialog.accept()
        self.assertEqual(dialog.imported_info.fields, ())
        self.assertIn("First", dialog.imported_info.notes)
        dialog = self.dialog("<Notes>\nplain\n</Notes>\nA\n1\n")
        dialog.info.structured.setChecked(False)
        dialog.accept()
        self.assertEqual(list(dialog.result.columns), ["<Notes>"])
        self.assertIsNone(dialog.imported_info)
        dialog = self.dialog("X,Y\n1,2\n", relink=True)
        self.assertIsNone(dialog.info)
        dialog.accept()
        self.assertIsNotNone(dialog.link_spec)

    def test_ranges_override_tagged_section_and_preserve_multiline_csv(self):
        dialog = self.dialog('<Info>\nLot,1\n</Info>\n"Lot";1,20\nX,Y\n"a\nb",3\n')
        set_range(dialog.info, "Info", 4, 4)
        dialog.accept()
        self.assertEqual(dialog.imported_info.fields, (("Lot", "1,20"),))
        self.assertEqual(dialog.result.iloc[0, 0], "a\nb")

    def test_link_cannot_be_saved_with_incompatible_parse_settings(self):
        dialog = self.dialog("Lot,1\nX,Y\n1,2\n")
        dialog.link.setChecked(True)
        set_range(dialog.info, "Info", 1, 1)
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertIsNone(dialog.link_spec)
        dialog.link.setChecked(False)
        dialog.accept()
        self.assertEqual(dialog.imported_info.fields, (("Lot", "1"),))

    def test_cancel_and_duplicate_scope_leave_original_unchanged(self):
        from analisi.info import InfoSheet
        from trama_qt.text_import import TextImportDialog
        first = InfoSheet("A", (("Dose", "42"),))
        second = InfoSheet("B")
        project = self.window.project
        original = {s.uid: s for s in (first, second)}
        project.update_info_sheets(original)
        path = self.folder / "study.csv"
        path.write_text(TAGGED, encoding="utf-8")

        def reject(dialog):
            dialog.info.target.setCurrentIndex(dialog.info.target.findData(second.uid))
            dialog.accept()
            self.assertIsNone(dialog.result)
            self.assertIn("Dose", dialog.summary.text())
            dialog.info.target.setCurrentIndex(dialog.info.target.findData(first.uid))
            dialog.refresh_preview()
            self.assertIn("2.000000000000001", dialog.info.preview.toPlainText())
            return dialog.DialogCode.Rejected

        with patch.object(TextImportDialog, "exec", reject):
            self.window.open_path(path, import_data=True)
        self.assertFalse(self.errors)
        self.assertFalse(project.tables)
        self.assertEqual(project.info_sheets, original)


@unittest.skipUnless(QApplication, "PySide6 required")
class PasteInfoTests(SourceLinkWindowCase):
    def setUp(self):
        super().setUp()
        import pandas as pd
        self.project = self.window.project
        self.project.add_tables({"Samples": pd.DataFrame({"X": [1, 2], "Y": [3, 4]})})
        self.window.open_sheet(("data", "Samples"))
        self.dataset = self.project.tables["Samples"]

    def paste(self, text, choose=None):
        from trama_qt.sheet import PasteSpecialDialog
        self.window.sheet.setCurrentIndex(self.window.sheet.model().index(0, 0))

        def drive(dialog):
            if choose:
                choose(dialog)
            dialog.accept()
            return dialog.DialogCode.Accepted if dialog.result_rows is not None else dialog.DialogCode.Rejected

        with patch("trama_qt.sheet.QGuiApplication") as app, patch.object(PasteSpecialDialog, "exec", drive):
            app.clipboard.return_value.text.return_value = text
            self.window.sheet.paste(special=True)

    def test_wrapped_placement_help_fits_after_switching_tabs(self):
        from analisi.i18n import set_language

        def choose(dialog):
            dialog.resize(820, 370)
            dialog.show()
            self.app.processEvents()
            box = dialog.placement
            for mode in ("transpose", "rows", "columns", "keep"):
                dialog.tabs.setCurrentIndex(0)
                self.app.processEvents()
                dialog.tabs.setCurrentIndex(dialog.tabs.count() - 1)
                box.mode.setCurrentIndex(box.mode.findData(mode))
                self.app.processEvents()
                hint = box.hint
                with self.subTest(mode=mode):
                    self.assertTrue(hint.isVisible())
                    # The scroll area's minimum layout must reserve space for all lines.
                    form = hint.parentWidget().layout()
                    item = form.itemAt(form.indexOf(hint))
                    self.assertGreaterEqual(item.minimumSize().height(), hint.heightForWidth(hint.maximumWidth()))
                    self.assertGreaterEqual(hint.height(), hint.heightForWidth(hint.width()))

        set_language("it")
        self.paste("11\t12\n21\t22", choose)

    def test_paste_placed_at_explicit_cell_and_undo(self):
        def choose(dialog):
            dialog.mark_excluded.setChecked(True)
            box = dialog.placement
            box.mode.setCurrentIndex(box.mode.findData("rows"))
            box.count.setValue(2)
            box.restart.setChecked(True)
            box.height_box.setValue(2)
            box.destination.setChecked(True)
            box.destination_row.setValue(2)
            box.destination_column.setValue(2)
            dialog.refresh_preview()
            self.assertEqual(dialog.preview.toPlainText(), "11\t12\t15\t16\n13\t* 14\t17\t18")

        self.paste("11\t12\t13\t14*\n15\t16\t17\t18", choose)
        self.assertFalse(self.errors)
        self.assertEqual(self.dataset.raw.iloc[1:, 1:].values.tolist(), [[11, 12, 15, 16], [13, 14, 17, 18]])
        self.assertEqual(self.dataset.excluded, {(2, 2)})
        self.window.undo()
        self.assertEqual(self.dataset.raw.values.tolist(), [[1, 3], [2, 4]])
        self.assertFalse(self.dataset.excluded)

    def test_placement_rejects_hidden_targets_without_pasting_notes(self):
        sheet = self.window.sheet
        sheet.hideRow(1)
        sheet.hideColumn(1)

        def choose(dialog):
            box = dialog.placement
            box.destination.setChecked(True)
            for row, col in ((2, 1), (1, 2)):
                box.destination_row.setValue(row)
                box.destination_column.setValue(col)
                self.assertIsNone(dialog.refresh_preview())
                self.assertTrue(dialog.problem.text())
                self.assertFalse(dialog.preview.toPlainText())

        self.paste("<Notes>\nLot 27\n</Notes>\n11\t12", choose)
        self.assertEqual(self.dataset.raw.values.tolist(), [[1, 3], [2, 4]])
        self.assertFalse(self.project.info_sheets)
        self.assertFalse(self.project.history.can_apply())

    def test_paste_indexed(self):
        def choose(dialog):
            dialog.bounds[0].setValue(2)
            dialog.unstack.setChecked(True)
            dialog.unstack.data_column.setValue(2)
            dialog.unstack.group_column.setValue(3)
            dialog.refresh_preview()
            self.assertEqual(dialog.preview.toPlainText(), "11\t12\n21\t22")

        self.paste("<Notes>\nSample\n</Notes>\nID\tX\tG\na\t12\t6\nb\t11\t5\nc\t21\t5\nd\t22\t6", choose)
        self.assertFalse(self.errors)
        self.assertEqual(self.dataset.raw.values.tolist(), [[11, 12], [21, 22]])
        self.window.undo()
        self.assertEqual(self.dataset.raw.values.tolist(), [[1, 3], [2, 4]])
        self.assertFalse(self.project.info_sheets)
        self.window.undo(redo=True)
        self.assertEqual(next(iter(self.project.info_sheets.values())).notes, "Sample")

    def test_paste_exclusions_are_part_of_the_same_edit(self):
        import pandas as pd

        def choose(dialog):
            dialog.mark_excluded.setChecked(True)
            dialog.missing.setText("NA")
            dialog.column_bounds[1].setValue(2)
            omit = dialog.conditions["omit"]
            omit.setChecked(True)
            omit.column.setValue(3)
            omit.operator.setCurrentIndex(omit.operator.findData("num_eq"))
            omit.value.setText("3.5")
            dialog.refresh_preview()
            self.assertEqual(dialog.preview.toPlainText(), "* 11\t12\n\t* 22")

        self.paste("*11\t12\t2\n99\t99\t3,50\nNA\t22*\t4", choose)
        self.assertFalse(self.errors)
        self.assertEqual(self.dataset.excluded, {(0, 0), (1, 1)})
        self.assertTrue(pd.isna(self.dataset.raw.iat[1, 0]))
        self.window.undo()
        self.assertEqual(self.dataset.raw.values.tolist(), [[1, 3], [2, 4]])
        self.assertFalse(self.dataset.excluded)
        self.window.undo(redo=True)
        self.assertEqual(self.dataset.excluded, {(0, 0), (1, 1)})

    def test_paste_exclusions_follow_visible_targets_and_leave_other_cells_alone(self):
        self.dataset.excluded = {(0, 1), (1, 1), (0, 0)}
        self.project.paste("Samples", 0, 1, [["5"], ["6"]], target_rows=[0, 2], paste_excluded=[(1, 0)])
        self.assertEqual(self.dataset.excluded, {(1, 1), (0, 0), (2, 1)})
        self.project.undo()
        self.assertEqual(self.dataset.excluded, {(0, 1), (1, 1), (0, 0)})

    def test_invalid_group_leaves_sheet_unchanged(self):
        self.paste("7\t4\n9\tbad", lambda dialog: dialog.unstack.setChecked(True))
        self.assertEqual(self.dataset.raw.values.tolist(), [[1, 3], [2, 4]])
        self.assertFalse(self.project.history.can_apply())

    def test_single_undo_for_tagged_cells_fields_and_notes(self):
        self.paste('<Info>\nLot\t0017\n</Info>\n<Notes>\nA\nB\n</Notes>\n11\t12\n21\t22')
        self.assertEqual(self.errors, [])
        self.assertEqual(self.dataset.raw.values.tolist(), [[11, 12], [21, 22]])
        sheet, = self.project.info_sheets.values()
        self.assertEqual((sheet.table, sheet.notes, self.dataset.info["lot"]), ("Samples", "A\nB", "0017"))
        self.window.undo()
        self.assertEqual(self.dataset.raw.values.tolist(), [[1, 3], [2, 4]])
        self.assertFalse(self.project.info_sheets)
        self.assertNotIn("lot", self.dataset.info)
        self.window.undo(redo=True)
        self.assertEqual(self.dataset.raw.values.tolist(), [[11, 12], [21, 22]])
        self.assertEqual(self.project.info_sheets[sheet.uid], sheet)

    def test_paste_ranges_filter_data_and_preserve_unrelated_edits(self):
        from analisi.info import InfoSheet
        from dataclasses import replace
        sheet = InfoSheet("Run", (("Lot", "0"),), "Older", table="Samples")
        self.project.update_info_sheets({sheet.uid: sheet})

        def choose(dialog):
            set_range(dialog.info, "Info", 1, 1)
            set_range(dialog.info, "Notes", 2, 2)
            dialog.info.target.setCurrentIndex(dialog.info.target.findData(sheet.uid))
            dialog.bounds[2].setValue(1)

        self.paste("Lot\t20\nNew\n11\t12\n0\t0\n21\t22", choose)
        self.assertEqual(self.errors, [])
        self.assertEqual(self.dataset.raw.values.tolist(), [[11, 12], [21, 22]])
        self.assertEqual(self.project.info_sheets[sheet.uid].notes, "Older\nNew")
        self.assertEqual(self.dataset.info["lot"], "20")
        self.window.undo()
        self.assertEqual(self.project.info_sheets[sheet.uid], sheet)
        self.assertEqual(self.dataset.info["lot"], "0")
        self.project.change_info(replace(sheet, notes="Later edit"))
        self.window.undo(redo=True)
        self.assertEqual(self.project.info_sheets[sheet.uid].notes, "Later edit")
        self.assertEqual(self.dataset.raw.values.tolist(), [[1, 3], [2, 4]])

    def test_invalid_preamble_leaves_cells_and_history_unchanged(self):
        self.paste("<Info>\nLot\t0017\nLot\t0018\n</Info>\n5\t6")
        self.assertEqual(self.dataset.raw.values.tolist(), [[1, 3], [2, 4]])
        self.assertFalse(self.project.info_sheets)
        self.assertFalse(self.project.history.can_apply())

    def test_invalid_cell_destination_rolls_back_info(self):
        from analisi.info import InfoSheet
        sheet = InfoSheet("Run", (("Lot", "7"),), table="Samples")
        with self.assertRaises(ValueError):
            self.project.paste("Samples", 0, 9, [["2"]], info=sheet)
        self.assertFalse(self.project.info_sheets)
        self.assertNotIn("lot", self.dataset.info)
        self.assertFalse(self.project.history.can_apply())

    def test_follow_table_rename_and_recalculate_formula_on_both_history_steps(self):
        from analisi.info import InfoSheet
        from dataclasses import replace
        sheet = InfoSheet("Run", (("Scale", "2"),), table="Samples")
        self.project.update_info_sheets({sheet.uid: sheet})
        self.dataset.set_formula("New", '=X * INFO("Scale")')
        update = replace(sheet, fields=(("Scale", "4"),))
        self.project.paste("Samples", 0, 0, [["5"]], info=update)
        self.assertEqual(self.dataset.frame()["New"].tolist(), [20, 8])
        self.project.rename_sheet(("data", "Samples"), "Moved")
        self.project.undo()
        self.assertEqual(self.dataset.frame()["New"].tolist(), [2, 4])
        self.assertEqual(self.project.info_sheets[sheet.uid].table, "Moved")
        self.project.undo(redo=True)
        self.assertEqual(self.dataset.frame()["New"].tolist(), [20, 8])

    def test_frozen_info_refuses_undo_without_partial_rollback(self):
        from analisi.info import InfoSheet
        sheet = InfoSheet("Run", (("Lot", "7"),), table="Samples")
        self.project.paste("Samples", 0, 0, [["5"]], info=sheet)
        self.project.set_sheet_state(("info", sheet.uid), locked=True)
        with self.assertRaises(ValueError):
            self.project.undo()
        self.assertEqual(self.dataset.raw.iloc[0, 0], 5)
        self.assertEqual(self.dataset.info["lot"], "7")
