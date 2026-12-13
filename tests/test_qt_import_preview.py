"""Read-only text import previews, independently of worksheet row limits."""
import unittest
from unittest.mock import patch

from tests.test_qt_source_link import QApplication, SourceLinkWindowCase


@unittest.skipUnless(QApplication, "PySide6 required")
class ImportPreviewTests(SourceLinkWindowCase):
    def dialog(self, content, **kwargs):
        from trama_qt.text_import import TextImportDialog
        path = self.folder / "long name & 100%.csv"
        path.write_bytes(content.encode("utf-8-sig"))
        dialog = TextImportDialog(self.window, path, **kwargs)
        self.addCleanup(dialog.deleteLater)
        return dialog

    def test_placement_preview_and_link(self):
        dialog = self.dialog("A;B\n*1;2\n;\n3;4\n5;6\n")
        dialog.mark_excluded.setChecked(True)
        dialog.link.setChecked(True)
        box = dialog.placement
        box.mode.setCurrentIndex(box.mode.findData("columns"))
        box.count.setValue(3)
        box.skip_empty.setChecked(True)
        dialog.refresh_preview()
        model = dialog.table.model()
        self.assertEqual((model.rowCount(), model.columnCount()), (3, 2))
        self.assertEqual(model.index(0, 0).data(), "* 1")
        self.assertEqual(model.index(0, 1).data(), "4")
        dialog.accept()
        self.assertEqual(dialog.result.values.tolist(), [[1, 4], [2, 5], [3, 6]])
        self.assertEqual(dialog.link_spec.options.placement.inputs, ("A", "B"))
        again = self.dialog("A;B\n*1;2\n;\n3;4\n5;6\n", preset=dialog.link_spec, relink=True)
        self.assertEqual(again.placement.mode.currentData(), "columns")
        self.assertEqual(again.placement.count.value(), 3)
        self.assertTrue(again.placement.skip_empty.isChecked())
        self.assertFalse(again.placement.restart.isVisibleTo(again.placement))

    def test_relink_arrangement_keeps_named_input_order_until_explicit_reset(self):
        first = self.dialog("A;B;C\n1;2;3\n4;5;6\n")
        first.bounds["last_column"].setText("2")
        first.link.setChecked(True)
        first.placement.mode.setCurrentIndex(first.placement.mode.findData("transpose"))
        first.accept()
        for header in ("C;B;A", "B;C;B"):
            again = self.dialog(header + "\n3;2;1\n6;5;4\n", preset=first.link_spec, relink=True)
            model = again.table.model()
            if header.startswith("C"):
                self.assertEqual(model.index(0, 0).data(), "1")
                self.assertEqual(model.index(1, 1).data(), "5")
                again.accept()
                self.assertEqual(again.link_spec.options.placement.inputs, ("A", "B"))
            else:
                again.accept()
                self.assertIsNone(again.result)
            self.assertFalse(again.bounds["last_column"].isEnabled())
            again.use_link_columns.setChecked(False)
            self.assertTrue(again.bounds["last_column"].isEnabled())
            again.refresh_preview()
            self.assertEqual(model.index(0, 0).data(), "3")

    def test_unstack(self):
        dialog = self.dialog("X;G\n2;9\n*3,5;7\n4;9\n")
        dialog.unstack.setChecked(True)
        dialog.mark_excluded.setChecked(True)
        dialog.link.setChecked(True)
        dialog.refresh_preview()
        model = dialog.table.model()
        self.assertEqual((model.rowCount(), model.columnCount()), (2, 3))
        self.assertEqual(model.index(0, 0).data(), "* 3.5")
        self.assertEqual(model.index(0, 1).data(), "")
        self.assertEqual(model.index(1, 2).data(), "4")
        dialog.accept()
        self.assertEqual(dialog.result.attrs["excluded"], [(0, 0)])
        again = self.dialog("G;X\n7;9\n9;1\n", preset=dialog.link_spec, relink=True)
        self.assertEqual(again.options().unstack, ("X", "G"))
        self.assertEqual(again.unstack.data_column.value(), 2)
        self.assertEqual(again.unstack.group_column.value(), 1)
        again.unstack.group_column.setValue(2)
        again.accept()
        self.assertIsNone(again.result)

    def test_row_conditions_preview_import_and_relink(self):
        dialog = self.dialog("ID;X;State\n01;3;ok\n02;4;skip\n03;5;ok\n")
        dialog.link.setChecked(True)
        dialog.bounds["last_column"].setText("2")
        rule = dialog.conditions["omit"]
        rule.setChecked(True)
        rule.column.setValue(3)
        rule.value.setText("skip")
        dialog.refresh_preview()
        self.assertEqual(dialog.table.model().rowCount(), 2)
        dialog.accept()
        self.assertEqual(dialog.result["ID"].tolist(), ["01", "03"])
        again = self.dialog("State;ID;X\nskip;03;8\nok;02;1\n", preset=dialog.link_spec, relink=True)
        self.assertEqual(again.conditions["omit"].column.value(), 1)
        self.assertEqual(again.table.model().rowCount(), 1)
        self.assertEqual(again.options().row_conditions, dialog.link_spec.options.row_conditions)
        again.conditions["omit"].value.clear()
        again.accept()
        self.assertIsNone(again.result)
        missing = self.dialog("ID;X;Other\n01;2;ok\n", preset=dialog.link_spec, relink=True)
        missing.accept()
        self.assertIsNone(missing.result)

    def test_filter_without_header_keeps_position_and_drops_inactive_value(self):
        dialog = self.dialog("A;2\nB;\nC;9\n")
        dialog.header.setChecked(False)
        rule = dialog.conditions["omit"]
        rule.setChecked(True)
        rule.column.setValue(2)
        rule.value.setText("9")
        rule.operator.setCurrentIndex(rule.operator.findData("empty"))
        dialog.refresh_preview()
        self.assertFalse(rule.value.isEnabled())
        condition, = dialog.options().row_conditions
        self.assertEqual((condition.column, condition.value), (1, ""))
        self.assertEqual(dialog.table.model().rowCount(), 2)
        rule.setChecked(False)
        dialog.refresh_preview()
        self.assertEqual(dialog.options().row_conditions, ())
        self.assertEqual(dialog.table.model().rowCount(), 3)

    def test_limit_is_visual_and_all_columns_can_be_inspected(self):
        from PySide6.QtCore import Qt
        text = "ID;A;B;C;D;E;E\n" + "".join(
            f"{i:04d};a;b;c;d;e;{i},1200*\n" for i in range(1, 1003))
        dialog = self.dialog(text)
        dialog.mark_excluded.setChecked(True)
        dialog.link.setChecked(True)
        dialog.refresh_preview()
        model = dialog.table.model()
        self.assertEqual(model.rowCount(), 500)
        self.assertEqual(model.columnCount(), 7)
        self.assertEqual(model.headerData(6, Qt.Horizontal), "E (2)")
        self.assertEqual(model.index(499, 0).data(), "0500")
        dialog.key.setCurrentIndex(dialog.key.findData("ID"))
        dialog.all_rows.click()
        self.assertEqual(model.rowCount(), 1002)
        self.assertEqual(model.index(1001, 6).data(), "* 1002.1200")
        self.assertFalse(model.flags(model.index(1001, 6)) & Qt.ItemIsEditable)
        dialog.first_rows.click()
        self.assertEqual(model.rowCount(), 500)
        dialog.accept()
        self.assertEqual(dialog.result.shape, (1002, 7))
        self.assertEqual(dialog.result.iat[1001, 6], 1002.12)
        self.assertEqual(dialog.link_spec.key, "ID")
        self.assertIn((1001, 6), dialog.result.attrs["excluded"])

    def test_file_lines_are_physical_and_preserve_blanks_tabs_and_quotes(self):
        text = '<Notes>\r\nHello\r\n\r\nWorld\r</Notes>\nID,Text\n001,"a\nb\t!"\n'
        dialog = self.dialog(text)
        dialog.views.setCurrentWidget(dialog.raw_page)
        raw = dialog.raw_table.model()
        self.assertEqual([raw.index(i, 0).data() for i in range(raw.rowCount())],
                         ['<Notes>', 'Hello', '', 'World', '</Notes>', 'ID,Text', '001,"a', 'b\t!"'])
        self.assertEqual(dialog.table.model().rowCount(), 1)
        self.assertEqual(dialog.table.model().index(0, 1).data(), "a\nb\t!")
        dialog.bounds["first_row"].setText("99")
        dialog.refresh_preview()
        self.assertEqual(dialog.table.model().rowCount(), 0)
        self.assertEqual(raw.index(6, 0).data(), '001,"a')
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertEqual(dialog.views.currentIndex(), 0)
        self.assertEqual(dialog.summary.objectName(), "errorBanner")

    def test_virtual_rows_do_not_build_a_second_full_table(self):
        text = "ID,X,Y\n" + "".join(f"{i},{i},NA\n" for i in range(1, 50001))
        with patch("analisi.text_import.TextImport.table", side_effect=AssertionError("premature import")):
            dialog = self.dialog(text, relink=True)
            dialog.missing.setText("NA")
            dialog.bounds["skip_rows"].setText("1")
            dialog.refresh_preview()
            dialog.views.setCurrentWidget(dialog.raw_page)
            raw = dialog.raw_table.model()
            self.assertEqual(raw.rowCount(), 500)
            dialog.all_rows.click()
            self.assertEqual(raw.rowCount(), 50001)
            self.assertEqual(raw.index(50000, 0).data(), "50000,50000,NA")
            model = dialog.table.model()
            self.assertEqual(model.rowCount(), 25000)
            self.assertEqual(model.index(24999, 1).data(), "49999")
            self.assertEqual(model.index(24999, 2).data(), "")
            dialog.first_rows.click()
            self.assertEqual(raw.rowCount(), 500)
            self.assertEqual(model.rowCount(), 500)

    def test_open_uses_local_file_and_never_accepts_the_import(self):
        from PySide6.QtGui import QDesktopServices
        dialog = self.dialog('A,B\n10,20\n')
        dialog.views.setCurrentWidget(dialog.raw_page)
        with patch.object(QDesktopServices, 'openUrl', return_value=True) as opened:
            dialog.open_file.click()
            url, = opened.call_args.args
            self.assertTrue(url.isLocalFile())
            self.assertEqual(url.toLocalFile(), dialog.path.as_posix())
        self.assertIsNone(dialog.result)
        with patch.object(QDesktopServices, 'openUrl', return_value=False):
            dialog.open_file.click()
            self.assertFalse(dialog.open_error.isHidden())
        self.assertIsNone(dialog.result)

    def test_long_lines_have_a_full_text_view_and_reset_when_outside_limit(self):
        long_text = "A" * 32769 + "🧪"
        dialog = self.dialog("A;B\n" + "1;2\n" * 499 + "3;" + long_text)
        dialog.views.setCurrentWidget(dialog.raw_page)
        dialog.all_rows.click()
        raw = dialog.raw_table
        raw.setCurrentIndex(raw.model().index(500, 0))
        self.assertEqual(dialog.raw_line.text(), "3;" + long_text)
        self.assertTrue(dialog.raw_line.isReadOnly())
        dialog.first_rows.click()
        self.assertEqual(dialog.raw_line.text(), "")

    def test_short_window_keeps_file_and_preview_controls_visible(self):
        from PySide6.QtTest import QTest
        for relink in (False, True):
            with self.subTest(relink=relink):
                dialog = self.dialog("A;B\n1;2\n", relink=relink)
                dialog.resize(880, 490)
                dialog.show()
                try:
                    dialog.link.setChecked(True)
                    for page in (0, 1):
                        dialog.views.setCurrentIndex(page)
                        QTest.qWait(70)
                        bar = dialog.tabs.tabBar()
                        self.assertTrue(bar.rect().contains(bar.tabRect(bar.count() - 1)))
                        buttons = [dialog.first_rows, dialog.all_rows]
                        if page:
                            buttons.extend([dialog.open_file, dialog.raw_line])
                        for button in buttons:
                            visible = button.visibleRegion().boundingRect()
                            self.assertEqual(visible.size(), button.size(), button.objectName())
                finally:
                    dialog.reject()
