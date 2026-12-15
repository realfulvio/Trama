import os
import unittest
from unittest.mock import patch

import pandas as pd
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from analisi.reporting import Result
from trama_qt.classic_bar import RESULT_TABLE_COMMANDS, SECTION_COMMANDS
from trama_qt.project import Run
from trama_qt.window import MainWindow

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class ResultTableShortcutsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = MainWindow()
        frame = pd.DataFrame({"n": [2, 4]})
        self.title, = self.window.project.add_tables({"Observations": frame})
        tables = {f"Output {index}": frame.assign(result=index) for index in range(1, 12)}
        self.window.project.runs.append(Run("Descriptive statistics", self.title, {}, Result(tables)))
        self.window.show_sheet("result", 0)
        self.window.show()
        self.window.activateWindow()
        self.app.processEvents()
        self.addCleanup(self.close_window)

    def close_window(self):
        for session in self.window.sessions:
            session.project.dirty = False
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()

    def test_select_through_menu_or_shortcut_keeps_every_selector_current(self):
        window = self.window
        tabs = window.result_tabs
        actions = [window.actions[key] for key in RESULT_TABLE_COMMANDS]
        self.assertEqual(len(actions), 9)
        self.assertTrue(actions[0].isChecked())
        self.assertEqual(window.result_table_menu.actions()[:9], actions)
        tabs.currentWidget().setFocus()
        QTest.keyClick(tabs.currentWidget(), Qt.Key.Key_9, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual((tabs.currentIndex(), window.status_results.currentIndex()), (8, 8))
        self.assertTrue(actions[8].isChecked())
        self.assertIs(self.app.focusWidget(), tabs.currentWidget())
        actions[1].trigger()
        self.assertEqual((tabs.currentIndex(), window.status_results.currentIndex()), (1, 1))
        self.assertTrue(actions[1].isChecked())
        self.assertFalse(actions[8].isChecked())
        window._pick_result_table(10)
        self.assertEqual(tabs.currentIndex(), 10)
        self.assertFalse(any(action.isChecked() for action in actions))

    def test_all_tabs_are_listed_and_ctrl_tab_stays_in_the_results(self):
        from trama_qt.project import Project
        w = self.window
        current = w.sessions.active
        w.sessions.add(Project())
        w.update_actions()
        menu = w.result_table_menu
        tabs = w.result_tabs
        self.assertEqual(len(menu.actions()), 14)
        self.assertTrue(menu.actions()[11].isSeparator())
        self.assertIn("Output 11", menu.actions()[10].text())
        menu.actions()[10].trigger()
        self.assertTrue(menu.actions()[10].isChecked())
        self.assertEqual(w.status_results.currentIndex(), 10)
        self.assertFalse(w.actions["next_project"].shortcuts())
        for key, index in (("next_result_tab", 0), ("previous_result_tab", 10)):
            self.assertTrue(w.actions[key].isEnabled())
            mods = Qt.KeyboardModifier.ControlModifier
            if index:
                mods |= Qt.KeyboardModifier.ShiftModifier
            QTest.keyClick(tabs.currentWidget(), Qt.Key.Key_Tab, mods)
            self.app.processEvents()
            self.assertIs(w.sessions.active, current)
            self.assertEqual(tabs.currentIndex(), index)
            self.assertEqual(w.status_results.currentIndex(), index)
            self.assertTrue(menu.actions()[index].isChecked())
        w.show_sheet("data", self.title)
        self.assertFalse(w.actions["next_result_tab"].shortcuts())
        self.assertEqual(w.actions["next_project"].shortcut().toString(), "Ctrl+Tab")
        self.assertFalse(any("Output" in a.text() for a in menu.actions()))
        QTest.keyClick(w.sheet, Qt.Key.Key_Tab, Qt.KeyboardModifier.ControlModifier)
        self.assertIsNot(w.sessions.active, current)

    def test_sheet_menu_is_scoped_checked_and_respects_cancelled_edits(self):
        w = self.window
        title, = w.project.add_tables({"R&D": pd.DataFrame({"n": [5]})})
        w.show_sheet("data", self.title)
        view = w.command_menus["View"].actions()
        self.assertIs(view[15], w.actions["restore_alerts"])
        self.assertEqual(view[17].menu().actions()[0], w.actions["section_data"])
        menu = w.sheet_menu
        self.assertIs(view[18].menu(), menu)
        self.assertIs(view[19].menu(), w.result_table_menu)
        menu.aboutToShow.emit()
        self.assertEqual(menu.actions()[:2], [w.actions["previous_in_section"], w.actions["next_in_section"]])
        self.assertTrue(menu.actions()[2].isSeparator())
        self.assertEqual([a.text() for a in menu.actions()[3:]], [self.title, "R&&D"])
        self.assertEqual([a.isChecked() for a in menu.actions()[3:]], [True, False])
        with patch.object(w, "settle_graph_draft", return_value=False):
            menu.actions()[4].trigger()
        self.assertEqual(w.selected, ("data", self.title))
        menu.actions()[4].trigger()
        self.assertEqual(w.selected, ("data", title))
        menu.aboutToShow.emit()
        self.assertEqual([a.isChecked() for a in menu.actions()[3:]], [False, True])
        self.assertFalse(menu.actions()[1].isEnabled())
        w.show_sheet("result", 0)
        menu.aboutToShow.emit()
        self.assertEqual(len(menu.actions()), 4)
        self.assertTrue(menu.actions()[3].isChecked())
        w.open_gallery()
        self.assertFalse(menu.menuAction().isEnabled())
        self.assertFalse(w.result_table_menu.menuAction().isEnabled())

    def test_old_sheet_menu_entry_cannot_open_another_projects_namesake(self):
        from trama_qt.project import Project
        w = self.window
        w.project.add_tables({"Second": pd.DataFrame({"n": [5]})})
        w.show_sheet("data", self.title)
        w.sheet_menu.aboutToShow.emit()
        stale = w.sheet_menu.actions()[-1]
        self.assertEqual(stale.text(), "Second")
        other = Project()
        other.add_tables({"First": pd.DataFrame({"n": [6]}), "Second": pd.DataFrame({"n": [7]})})
        w.switch_project(w.sessions.add(other))
        w.show_sheet("data", "First")
        stale.trigger()
        self.assertEqual(w.selected, ("data", "First"))

    def test_no_result_table_shortcuts_on_the_source_sheet(self):
        window = self.window
        window.show_sheet("data", self.title)
        self.app.processEvents()
        self.assertTrue(all(not window.actions[key].isEnabled() for key in RESULT_TABLE_COMMANDS))
        self.assertFalse(window.result_table_menu.menuAction().isEnabled())

    def test_section_navigation_uses_the_same_action_as_the_status_bar(self):
        window = self.window
        self.assertTrue(window.section_buttons["result"].isChecked())
        window.section_buttons["result"].click()
        self.assertTrue(window.section_buttons["result"].isChecked())
        for index, kind in enumerate(SECTION_COMMANDS, 1):
            button = window.section_buttons[kind]
            action = window.actions[f"section_{kind}"]
            self.assertIs(button.defaultAction(), action)
            self.assertIn(f"Alt+{index}", button.toolTip())
        self.assertTrue(window.section_buttons["layout"].isEnabled())
        table = window.result_tabs.currentWidget()
        table.setFocus()
        QTest.keyClick(table, Qt.Key.Key_1, Qt.KeyboardModifier.AltModifier)
        self.assertEqual(window.selected, ("data", self.title))
        self.assertTrue(window.section_buttons["data"].isChecked())
        self.assertFalse(window.section_buttons["result"].isChecked())

    def test_section_highlight_survives_cancelled_navigation(self):
        window = self.window
        with patch.object(window, "settle_graph_draft", return_value=False):
            window.section_buttons["data"].click()
        self.assertEqual(window.selected, ("result", 0))
        self.assertTrue(window.section_buttons["result"].isChecked())
        self.assertFalse(window.section_buttons["data"].isChecked())
