"""Info defaults apply only to new sheets in Classic Qt."""
from datetime import date
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd
from PySide6.QtCore import QEvent, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog

from analisi.i18n import load_preferences, save_preferences
from analisi.info import DEFAULT_INFO_FIELDS, InfoSheet, MAX_INFO_SHEETS
from analisi.table_templates import TEMPLATES
from trama_qt.project import Project


class InfoDefaultsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["trama-defaults"])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "preferences.json"
        self.enterContext(patch("trama_qt.window.config_path", return_value=self.path))

    def window(self):
        from trama_qt.window import MainWindow
        window = MainWindow()
        window.error = lambda error: self.fail(str(error))
        window.show()
        self.app.processEvents()

        def close():
            for session in window.sessions:
                session.project.dirty = False
            window.close()
            window.deleteLater()
            self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.addCleanup(close)
        return window

    def test_settings_action_uses_saved_constants_after_restart_and_keeps_old_sheets(self):
        from trama_qt.classic_bar import MENUS
        save_preferences(self.path, unrelated=123)
        window = self.window()
        self.assertIn("info_defaults", dict(MENUS)["Settings"])
        window.create_worksheet(TEMPLATES[0], False)
        self.assertFalse(window.project.info_sheets)

        def edit(dialog):
            dialog.automatic.setChecked(True)
            dialog.table.setRowCount(0)
            for name, value in (("Code", "007"), ("Scale", "2,5")):
                dialog.add_field()
                row = dialog.table.currentRow()
                dialog.table.item(row, 0).setText(name)
                dialog.table.item(row, 1).setText(value)
            dialog.up.click()
            dialog.accept()
            return dialog.result()

        with patch("trama_qt.info_defaults.InfoDefaultsDialog.exec", edit):
            window.actions["info_defaults"].trigger()
        self.assertEqual(load_preferences(self.path)["unrelated"], 123)
        self.assertFalse(window.project.info_sheets)
        for active in (window, self.window()):
            active.create_worksheet(TEMPLATES[0], True)
            active.create_worksheet(TEMPLATES[0], True)
            sheets = list(active.project.info_sheets.values())
            self.assertEqual(len(sheets), 2)
            self.assertNotEqual(sheets[0].uid, sheets[1].uid)
            self.assertEqual([s.table for s in sheets], ["XY example", "XY example (2)"])
            self.assertNotEqual(sheets[0].title, sheets[1].title)
            self.assertEqual(sheets[0].fields, ((DEFAULT_INFO_FIELDS[0], date.today().isoformat()),
                                                ("Scale", "2,5"), ("Code", "007")))
            self.assertTrue(sheets[0].has_date_row)
            dataset = active.project.tables[sheets[0].table]
            dataset.set_formula("New", '=X * INFO("Scale")')
            self.assertAlmostEqual(dataset.frame()["New"].iloc[0], .25)
            path = self.path.with_suffix(".alab")
            active.project.save(path)
            reopened = Project()
            reopened.load(path)
            self.assertEqual(reopened.info_sheets, active.project.info_sheets)
            self.assertEqual(reopened.tables[sheets[1].table].info["code"], "007")

    def test_new_info_uses_custom_fields_when_auto_creation_is_off(self):
        from trama_qt.info_editor import InfoDetails
        save_preferences(self.path, info_defaults=dict(automatic=False, today=False, fields=[["Batch", "0"]]))
        window = self.window()
        window.new_table()
        self.assertFalse(window.project.info_sheets)

        def confirm(details):
            details.accept()
            return QDialog.DialogCode.Accepted

        with patch.object(InfoDetails, "exec", confirm):
            window.new_info()
        sheet, = window.project.info_sheets.values()
        self.assertEqual(sheet.fields, (("Batch", "0"),))
        self.assertFalse(sheet.has_date_row)
        self.assertEqual(sheet.table, next(iter(window.project.tables)))

    def test_invalid_preferences_fall_back_to_original_behavior(self):
        from trama_qt.info_defaults import InfoDefaults
        for invalid in [None, "bad", [], {}, {"automatic": "yes", "today": False, "fields": []},
                        {"automatic": True, "today": False, "fields": [["a", "1"], [" A", "2"]]},
                        {"automatic": True, "today": True, "fields": [[DEFAULT_INFO_FIELDS[0], "1"]]},
                        {"automatic": True, "today": False, "fields": [["Missing"]]}]:
            defaults = InfoDefaults.load({"info_defaults": invalid})
            self.assertFalse(defaults.automatic)
            self.assertEqual(defaults.sheet("New").fields, InfoSheet.new("New").fields)

    def test_create_from_current_sheet_copies_formatted_notes_and_protects_formulas(self):
        from trama_qt.info_editor import InfoDetails
        from analisi.info import NOTE_BOLD
        window = self.window()
        project = window.project
        project.new_table("A")
        project.new_table("B")
        source = InfoSheet("Run", (("Batch", "009"),), "Caffè", table="A", note_styles=((0, 5, NOTE_BOLD),))
        project.update_info_sheets({source.uid: source})
        project.tables["A"].set_formula("ID", '=INFO("Batch")')
        window.show_sheet("info", source.uid)

        def duplicate(dialog):
            dialog.mode.setCurrentIndex(1)
            self.assertEqual(dialog.scope.currentText(), "A")
            self.assertFalse(dialog.use_constants.isChecked())
            dialog.title.setText("Copy")
            dialog.accept()
            return dialog.DialogCode.Accepted

        with patch.object(InfoDetails, "exec", duplicate):
            window.new_info()
        first, second = project.info_sheets.values()
        self.assertNotEqual(first.uid, second.uid)
        self.assertEqual(second.title, "Copy")
        self.assertFalse(second.use_constants)
        self.assertEqual(second.fields, first.fields)
        self.assertEqual(second.note_styles, first.note_styles)
        self.assertEqual(second.notes, first.notes)
        self.assertEqual(project.tables["A"].frame().iloc[0]["ID"], "009")

        def link_elsewhere(dialog):
            dialog.mode.setCurrentIndex(1)
            dialog.scope.setCurrentIndex(2)
            self.assertTrue(dialog.use_constants.isEnabled())
            dialog.use_constants.setChecked(True)
            dialog.title.setText("Study B")
            dialog.accept()
            return dialog.DialogCode.Accepted

        with patch.object(InfoDetails, "exec", link_elsewhere):
            window.new_info()
        self.assertEqual(project.tables["B"].info["batch"], "009")

    def test_manual_info_with_duplicate_default_names_starts_inactive(self):
        from trama_qt.info_editor import InfoDetails
        save_preferences(self.path, info_defaults=dict(automatic=True, today=False, fields=[["Batch", "009"]]))
        window = self.window()
        window.new_table()

        def confirm(dialog):
            self.assertFalse(dialog.use_constants.isChecked())
            dialog.accept()
            return dialog.DialogCode.Accepted

        with patch.object(InfoDetails, "exec", confirm):
            window.new_info()
        sheet, extra = window.project.info_sheets.values()
        self.assertTrue(sheet.use_constants)
        self.assertFalse(extra.use_constants)
        self.assertEqual(window.project.tables[sheet.table].info["batch"], "009")

    def test_dialog_validates_names_and_preserves_empty_values(self):
        from trama_qt.info_defaults import InfoDefaults, InfoDefaultsDialog
        window = self.window()
        dialog = InfoDefaultsDialog(window, InfoDefaults())
        dialog.show()
        self.addCleanup(dialog.close)
        dialog.activateWindow()
        self.app.processEvents()
        self.assertTrue(QTest.qWaitForWindowActive(dialog))
        table = dialog.table
        self.assertEqual(table.rowCount(), len(DEFAULT_INFO_FIELDS) - 1)
        table.item(1, 0).setText("  " + table.item(0, 0).text().upper())
        dialog.accept()
        self.assertTrue(dialog.problem.isVisible())
        self.assertEqual(table.currentRow(), 1)
        dialog.remove_field()
        dialog.today.setChecked(False)
        table.item(0, 0).setText("  ")
        dialog.accept()
        self.assertTrue(dialog.problem.isVisible())
        table.item(0, 0).setText("  Trial  ")
        dialog.down.click()
        self.assertEqual(table.item(1, 0).text().strip(), "Trial")
        self.assertIs(self.app.activeWindow(), dialog)
        with patch.object(window, "show_shortcuts") as help_dialog:
            QTest.keyClick(table, Qt.Key.Key_F1)
            help_dialog.assert_called_once()
        QTest.keyClick(table, Qt.Key.Key_Return)
        self.assertEqual(dialog.result(), QDialog.DialogCode.Accepted)
        self.assertEqual(dialog.defaults.fields[1], ("Trial", ""))
        self.assertFalse(dialog.defaults.today)

    def test_direct_data_open_and_paste_create_links_but_loading_a_project_does_not(self):
        save_preferences(self.path, info_defaults=dict(automatic=True, today=False, fields=[["Batch", "009"]]))
        window = self.window()
        csv = self.path.with_name("Samples.csv")
        csv.write_text("X,Y\n0,1\n2,3\n", encoding="utf-8")
        window.open_path(csv)
        self.app.clipboard().setText("X\tY\n2\t3\n")
        window.paste_table()
        project = window.project
        self.assertEqual(len(project.tables), 2)
        self.assertEqual([s.table for s in project.info_sheets.values()], list(project.tables))
        for dataset in project.tables.values():
            self.assertEqual(dataset.info["batch"], "009")
        old = Project()
        old.new_table("Old")
        path = self.path.with_suffix(".alab")
        old.save(path)
        window.open_path(path)
        self.assertEqual(list(window.project.tables), ["Old"])
        self.assertFalse(window.project.info_sheets)

    def test_link_creation_preserves_supplied_info_on_repeated_table_names(self):
        from trama_qt.info_defaults import InfoDefaults
        project = Project()
        project.new_table("A")
        original = InfoSheet("Study", (("Code", "0005"),), table="A")
        project.add_tables({"A": pd.DataFrame(), "B": pd.DataFrame()}, (original,),
                           info_defaults=InfoDefaults(True, False, (("Code", "006"),)))
        self.assertEqual(len(project.info_sheets), 2)
        self.assertEqual(project.info_sheets[original.uid].table, "A (2)")
        self.assertEqual(project.tables["A (2)"].info["code"], "0005")
        self.assertEqual(project.tables["B"].info["code"], "006")
        self.assertNotIn("code", project.tables["A"].info)

    def test_cancel_and_write_error_leave_project_and_settings_alone(self):
        window = self.window()
        original = window.info_defaults

        def edit(dialog):
            dialog.automatic.setChecked(True)
            dialog.accept()
            return dialog.result()

        with patch("trama_qt.info_defaults.InfoDefaultsDialog.exec", return_value=QDialog.DialogCode.Rejected):
            window.actions["info_defaults"].trigger()
        self.assertFalse(self.path.exists())
        with (patch("trama_qt.info_defaults.InfoDefaultsDialog.exec", edit),
              patch("trama_qt.window.save_preferences", side_effect=OSError("read only")),
              patch.object(window, "error") as error):
            window.actions["info_defaults"].trigger()
            error.assert_called_once()
        self.assertEqual(window.info_defaults, original)
        self.assertFalse(window.project.dirty)

    def test_capacity_is_checked_before_any_new_table_is_added(self):
        from trama_qt.info_defaults import InfoDefaults
        project = Project()
        sheets = [InfoSheet(str(i)) for i in range(MAX_INFO_SHEETS - 1)]
        project.info_sheets = {s.uid: s for s in sheets}
        with self.assertRaises(ValueError):
            project.add_tables({"A": pd.DataFrame(), "B": pd.DataFrame()}, info_defaults=InfoDefaults(automatic=True))
        self.assertFalse(project.tables)
        self.assertFalse(project.dirty)
        self.assertEqual(len(project.info_sheets), len(sheets))
