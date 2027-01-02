"""Public command paths, density and artwork of the Classica Qt bars."""

from collections import Counter
import os
import unittest
from unittest.mock import patch

import pandas as pd

try:
    from PySide6.QtCore import QEvent, QPoint, QSize, Qt, QTimer
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QToolButton
except ImportError:
    QApplication = None

from analisi.i18n import active_language, set_language


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class ClassicChromeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from trama_qt import theme

        cls.app = QApplication.instance() or QApplication(["chrome", "-platform", os.getenv("QT_QPA_PLATFORM", "offscreen")])
        theme.load_fonts()
        theme.apply(cls.app)

    def window(self, language):
        from trama_qt.window import MainWindow

        self.addCleanup(set_language, active_language())
        set_language(language)
        w = MainWindow()
        self.addCleanup(self.close, w)
        w.resize(1024, 720)
        w.show()
        w.new_table()
        self.app.processEvents()
        return w

    def close(self, w):
        w.project.dirty = False
        w.close()
        w.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def test_menu_actions_are_reachable_in_one_column_at_most_one_submenu_deep(self):
        from trama_qt.classic_bar import MENUS

        for lang in ("it", "en"):
            w = self.window(lang)
            for title, keys in MENUS:
                with self.subTest(lang=lang, menu=title):
                    menu = w.command_menus[title]
                    expected = Counter(w.actions[k] for k in keys if k != "|")
                    actions = []
                    menu.popup(w.mapToGlobal(QPoint(2, 25)))
                    try:
                        self.app.processEvents()
                        visible = [a for a in menu.actions() if a.isVisible() and not a.isSeparator()]
                        geometry = [menu.actionGeometry(a) for a in visible]
                        self.assertEqual(len({r.x() for r in geometry}), 1)
                        self.assertLessEqual(len(visible), 26)
                        self.assertLessEqual(max(r.height() for r in geometry), menu.fontMetrics().height() + 8)
                        project_keys = []
                        for action in menu.actions():
                            if action.objectName() == "projectMenuEntry":
                                self.assertEqual(title, "Window")
                                project_keys.append(action.data())
                            elif action.menu() and action not in w.actions.values():
                                actions.extend(a for a in action.menu().actions() if a in w.actions.values())
                            elif not action.isSeparator():
                                actions.append(action)
                        if title == "Window":
                            self.assertEqual(project_keys, [s.key for s in w.sessions])
                        self.assertEqual(Counter(actions), expected)
                    finally:
                        menu.close()

    def test_long_menu_that_would_fit_in_two_columns_stays_scrollable_and_reaches_last_entry(self):
        from PySide6.QtWidgets import QMenu
        from trama_qt.classic_bar import _fit_menu_columns

        w = self.window("en")
        menu = QMenu(w)
        height = w.screen().availableGeometry().height()
        first = menu.addAction("A")
        row = menu.actionGeometry(first).height()
        for i in range(height // row + 3):
            last = menu.addAction(str(i))
        self.assertLess(menu.sizeHint().width(), w.screen().availableGeometry().width())
        _fit_menu_columns(menu, w)
        menu.popup(w.mapToGlobal(QPoint(2, 25)))
        self.app.processEvents()
        try:
            self.assertEqual(len({menu.actionGeometry(a).x() for a in menu.actions()}), 1)
            self.assertLessEqual(menu.height(), height)
            menu.setActiveAction(first)
            QTest.keyClick(menu, Qt.Key.Key_End)
            self.assertIs(menu.activeAction(), last)
            self.assertTrue(menu.rect().contains(menu.actionGeometry(last).center()))
            QTest.keyClick(menu, Qt.Key.Key_Home)
            self.assertIs(menu.activeAction(), first)
        finally:
            menu.close()
        menu.clear()
        menu.addAction("Short")
        _fit_menu_columns(menu, w)
        self.assertEqual(menu.styleSheet(), "")
        self.assertGreater(menu.maximumHeight(), height)

    def test_sheet_movement_and_special_cells_share_their_search_paths(self):
        from trama_qt.classic_bar import command_submenu
        from trama_qt.command_search import CommandSearchDialog

        for language, title in (("en", "Move sheet"), ("it", "Sposta foglio")):
            with self.subTest(language=language):
                w = self.window(language)
                edit = w.command_menus["Edit"]
                special = w.actions["go_to_special_cells"]
                self.assertIn(special, edit.actions())
                move = command_submenu(w, "Edit", "qt.menu_move_sheet")
                self.assertEqual(move.title(), title)
                actions = [w.actions[key] for key in ("sheet_move_up", "sheet_move_down")]
                self.assertEqual(move.actions(), actions)
                edit.popup(w.mapToGlobal(QPoint(2, 25)))
                try:
                    edit.setActiveAction(move.menuAction())
                    QTest.keyClick(edit, Qt.Key.Key_Right)
                    self.app.processEvents()
                    self.assertTrue(move.isVisible())
                    QTest.keyClick(move, Qt.Key.Key_Escape)
                    self.assertEqual(edit.activeAction(), move.menuAction())
                finally:
                    edit.close()
                search = CommandSearchDialog(w)
                self.assertIn(edit.title(), search.locations[special])
                for action in actions:
                    self.assertIn(f"{edit.title()} → {title}", search.locations[action])
                search.deleteLater()

    def test_right_opens_the_regressions_and_command_search_uses_the_same_path(self):
        from trama_qt.command_search import CommandSearchDialog

        for language, title in (("en", "Regression"), ("it", "Regressione")):
            w = self.window(language)
            menu = w.command_menus["Analyze"]
            group, = (a for a in menu.actions() if a.text() == title)
            menu.popup(w.mapToGlobal(QPoint(2, 25)))
            try:
                menu.setActiveAction(group)
                QTest.keyClick(menu, Qt.Key.Key_Right)
                self.app.processEvents()
                self.assertTrue(group.menu().isVisible())
                self.assertIn(w.actions["linear"], group.menu().actions())
                self.assertIn(w.actions["elastic_net"], group.menu().actions())
                QTest.keyClick(group.menu(), Qt.Key.Key_Escape)
                self.assertFalse(group.menu().isVisible())
                self.assertEqual(menu.activeAction(), group)
            finally:
                menu.close()
            search = CommandSearchDialog(w)
            self.assertIn(f"{menu.title()} → {title}", search.locations[w.actions["linear"]])
            self.assertIn(w.actions["save_as"], w.command_menus["File"].actions())
            search.deleteLater()

    def test_bars_have_scalable_icons_and_distinct_actions(self):
        from trama_qt import theme

        w = self.window("en")
        buttons = w.toolbar.buttons
        for key in ("undo", "redo", "paste_special", "formula", "send_word", "send_powerpoint", "print_preview"):
            self.assertEqual(buttons[key].iconSize(), QSize(16, 16), key)
            self.assertFalse(buttons[key].icon().pixmap(QSize(16, 16), 1.5).isNull(), key)
            self.assertEqual(buttons[key].defaultAction(), w.actions[key])
            self.assertTrue(buttons[key].toolTip())
        for keys in (("format_data_table", "variable_properties", "paste_table"), ("new_info", "about")):
            icons = [buttons[k].icon().pixmap(QSize(16, 16)).toImage() for k in keys]
            for i, icon in enumerate(icons):
                self.assertNotIn(icon, icons[:i], keys)
        for name, button in w.section_buttons.items():
            icon = theme.classic_icon("section_" + name, toolbar=True)
            self.assertFalse(icon.isNull())
            self.assertEqual(button.icon().pixmap(16).toImage(), icon.pixmap(16).toImage())
            self.assertEqual(button.defaultAction(), w.actions["section_" + name])

    def test_split_buttons_keep_default_actions_and_caption_pairs_fit_together(self):
        w = self.window("it")
        bar = w.toolbar
        for key, items in (("save", ("save", "save_as", "save_copy", "save_template")),
                           ("paste", ("paste", "paste_transpose", "paste_special", "paste_table"))):
            button = bar.buttons[key]
            self.assertIs(button.defaultAction(), w.actions[key])
            self.assertEqual(button.popupMode(), QToolButton.ToolButtonPopupMode.MenuButtonPopup)
            self.assertEqual(button.menu().actions(), [w.actions[k] for k in items])
        for width in (1600, 1024, 1920, 800, 1366):
            bar.setFixedWidth(width)
            self.app.processEvents()
            captioned = []
            for group in bar.groups:
                if not group.widget.isVisibleTo(bar) or not group.captioned:
                    continue
                styles = {button.toolButtonStyle() for button in group.captioned}
                self.assertEqual(len(styles), 1, (width, group.name))
                if Qt.ToolButtonStyle.ToolButtonTextBesideIcon in styles:
                    captioned.append(group.name)
                    for button in group.captioned:
                        self.assertGreaterEqual(button.width(), button.sizeHint().width(), (width, button.text()))
            if width == 1600:
                self.assertTrue(captioned)
            if bar.overflow.isVisible():
                self.assertFalse(captioned)

    def test_sort_arrow_opens_choices_without_triggering_the_sort_dialog(self):
        from trama_qt.sort_rows_dialog import SortRowsDialog

        w = self.window("it")
        w.project.add_tables({"XY": pd.DataFrame({"X": [3, 1, 2], "Y": [9, 1, 4]})})
        w.show_sheet("data", "XY")
        self.app.processEvents()
        button = w.toolbar.buttons["sort_rows"]
        self.assertTrue(button.isEnabled() and button.isVisible())
        menu = button.menu()
        seen = []

        def close_popup():
            if menu.isVisible():
                seen.extend(a for a in menu.actions() if not a.isSeparator())
                QTest.keyClick(menu, Qt.Key.Key_Escape)

        with patch.object(SortRowsDialog, "exec", return_value=0) as opened:
            QTimer.singleShot(100, close_popup)
            QTest.mouseClick(button, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                             QPoint(button.width() - 6, button.height() // 2))
            QTest.qWait(120)
            opened.assert_not_called()
            self.assertEqual(seen, [w.actions[key] for key in
                                    ("sort_by_x", "sort_by_row_title", "reverse_rows", "sort_rows")])
            QTest.mouseClick(button, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(8, 10))
            opened.assert_called_once()
