"""Ctrl+K and F1 share one way of reading names, menu paths and shortcuts.

The double submenu is a robustness fixture: the real menus are walked by QAction identity, without opening them.
"""
import os
import tempfile
import unittest

os.environ.setdefault("XDG_CONFIG_HOME", tempfile.mkdtemp(prefix="trama-discovery-"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QAction, QKeySequence
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QDialogButtonBox
except ImportError:
    QApplication = None

from analisi.i18n import set_language


def _app():
    app = QApplication.instance() or QApplication(["command-discovery", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class CommandDiscoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def tearDown(self):
        set_language("en")

    def window(self, language="it"):
        from trama_qt.window import MainWindow
        from trama_qt import theme
        set_language(language)
        theme.install_qt_translations(self.app, language)
        window = MainWindow()
        window.show()
        self.app.processEvents()
        self.addCleanup(self._close, window)
        return window

    def _close(self, window):
        for session in window.sessions:
            session.project.dirty = False
        window.close()
        window.deleteLater()
        self.app.processEvents()

    def search(self, window):
        from trama_qt.command_search import CommandSearchDialog
        dialog = CommandSearchDialog(window)
        dialog.open_search()
        self.app.processEvents()
        self.addCleanup(dialog.deleteLater)
        return dialog

    def keys(self, dialog, text):
        dialog.query.setText(text)
        self.app.processEvents()
        return [dialog.results.topLevelItem(i).data(0, Qt.ItemDataRole.UserRole)
                for i in range(dialog.results.topLevelItemCount())]

    def f1_rows(self, dialog, text):
        dialog.filter.setText(text)
        self.app.processEvents()
        rows = []
        for i in range(dialog.tree.topLevelItemCount()):
            group = dialog.tree.topLevelItem(i)
            if group.isHidden():
                continue
            for j in range(group.childCount()):
                item = group.child(j)
                if not item.isHidden():
                    rows.append(item.text(0))
        return rows

    def test_mixed_query_and_spaced_shortcut_agree(self):
        from trama_qt.command_search import action_caption
        from trama_qt.shortcuts_dialog import ShortcutsDialog
        window = self.window("it")
        menu = action_caption(window.command_menus["Edit"].title())
        copy = action_caption(window.actions["copy"].text())
        dialog = self.search(window)
        self.assertEqual(self.keys(dialog, menu + " Ctrl+C"), ["copy"])
        self.assertEqual(self.keys(dialog, menu + " Ctrl + C "), ["copy"])
        self.assertEqual(self.keys(dialog, ""), self.keys(dialog, "   "))
        self.assertGreater(len(self.keys(dialog, "")), 20)
        self.assertEqual(self.keys(dialog, "zzxx_inesistente_987"), [])
        guide = ShortcutsDialog(window)
        guide.show()
        self.app.processEvents()
        self.addCleanup(guide.deleteLater)
        self.assertEqual(self.f1_rows(guide, menu + " Ctrl+C"), [copy])
        self.assertIn(copy, self.f1_rows(guide, " Ctrl + C "))
        self.assertEqual(self.f1_rows(guide, "zzxx_inesistente_987"), [])
        close = guide.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Close)
        self.assertEqual(close.text().replace("&", ""), "Chiudi")

    def test_deep_path_homonyms_and_removed_path(self):
        window = self.window("en")
        calls = []
        for command, parent in (("qa_left", "File"), ("qa_right", "Tools")):
            action = QAction("Café && Δ", window)
            action.triggered.connect(lambda _checked=False, command=command: calls.append(command))
            window.actions[command] = action
            window.command_menus[parent].addAction(action)
        window.actions["qa_right"].setEnabled(False)
        deep = window.command_menus["Tools"].addMenu("Spettro").addMenu("Métriche")
        deep.addAction(window.actions["qa_left"])
        dialog = self.search(window)
        self.assertEqual(self.keys(dialog, "cafe Δ"), ["qa_left", "qa_right"])
        self.assertEqual(dialog.results.topLevelItem(0).text(0), "Café & Δ")
        self.assertEqual(self.keys(dialog, "spettro metriche cafe"), ["qa_left"])
        deep.removeAction(window.actions["qa_left"])
        dialog.refresh()
        self.assertEqual(self.keys(dialog, "spettro metriche cafe"), [])
        self.assertEqual(self.keys(dialog, "tools cafe"), ["qa_right"])
        QTest.keyClick(dialog.query, Qt.Key.Key_Return)
        self.assertEqual(calls, [])
        self.assertTrue(dialog.isVisible())
        window.actions["qa_right"].setEnabled(True)
        QTest.qWait(45)
        self.app.processEvents()
        dialog.results.setCurrentItem(dialog.results.topLevelItem(0))
        QTest.keyClick(dialog.query, Qt.Key.Key_Escape)
        self.assertEqual(calls, [])
        self.assertFalse(dialog.isVisible())

    def test_name_column_keeps_room_and_selection_survives_refresh(self):
        window = self.window("it")
        dialog = self.search(window)
        dialog.resize(700, 450)
        self.app.processEvents()
        viewport = dialog.results.viewport().width()
        self.assertGreaterEqual(dialog.results.columnWidth(0), min(180, int(0.32 * viewport)))
        dialog.query.setText("copia")
        self.app.processEvents()
        chosen = dialog.results.currentItem().data(0, Qt.ItemDataRole.UserRole)
        dialog.refresh()
        self.assertEqual(dialog.results.currentItem().data(0, Qt.ItemDataRole.UserRole), chosen)
        unavailable = dialog.results.topLevelItem(0)
        # A disabled row keeps a written status, not only a colour.
        window.actions[chosen].setEnabled(False)
        QTest.qWait(45)
        self.app.processEvents()
        row = next(dialog.results.topLevelItem(i) for i in range(dialog.results.topLevelItemCount())
                   if dialog.results.topLevelItem(i).data(0, Qt.ItemDataRole.UserRole) == chosen)
        self.assertTrue(row.text(3))
        self.assertFalse(dialog.run_button.isEnabled())

    def test_multiple_shortcuts_unicode_and_invisible_commands(self):
        window = self.window("en")
        action = QAction("Δelta zoom", window)
        action.setShortcuts([QKeySequence("Ctrl++"), QKeySequence("Ctrl+-")])
        window.actions["qa_zoom"] = action
        window.command_menus["View"].addAction(action)
        hidden = QAction("Hidden café", window)
        hidden.setVisible(False)
        hidden.setShortcut(QKeySequence("Ctrl+Shift+H"))
        window.actions["qa_hidden"] = hidden
        window.command_menus["View"].addAction(hidden)
        dialog = self.search(window)
        self.assertEqual(self.keys(dialog, "ctrl++"), ["qa_zoom"])
        self.assertIn("qa_zoom", self.keys(dialog, "ctrl + -"))
        self.assertNotIn("sheet_zoom_in", self.keys(dialog, "ctrl + -"))
        self.assertNotIn("qa_hidden", self.keys(dialog, "hidden"))
        self.assertEqual(self.keys(dialog, "Δelta"), ["qa_zoom"])
        self.assertIn("new_project", self.keys(dialog, "ctrl + shift + n"))
        from trama_qt.command_search import action_caption
        from trama_qt.shortcuts_dialog import ShortcutsDialog
        guide = ShortcutsDialog(window)
        self.addCleanup(guide.deleteLater)
        copy = action_caption(window.actions["copy"].text())
        project = action_caption(window.actions["new_project"].text())
        self.assertIn(copy, self.f1_rows(guide, "ctrl + c"))
        self.assertIn(project, self.f1_rows(guide, "ctrl + shift + n"))
        self.assertNotIn("Hidden café", self.f1_rows(guide, "hidden"))

    def test_english_close_uses_the_application_translator(self):
        from trama_qt.shortcuts_dialog import ShortcutsDialog
        window = self.window("en")
        dialog = self.search(window)
        close = dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Close)
        self.assertEqual(close.text().replace("&", ""), "Close")
        guide = ShortcutsDialog(window)
        self.addCleanup(guide.deleteLater)
        close = guide.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Close)
        self.assertEqual(close.text().replace("&", ""), "Close")


    def test_literal_ampersand_is_searchable_in_both_dialogs(self):
        from trama_qt.shortcuts_dialog import ShortcutsDialog
        window = self.window("en")
        window.actions["copy"].setText("Café && Delta")
        dialog = self.search(window)
        guide = ShortcutsDialog(window)
        self.addCleanup(guide.deleteLater)
        with self.subTest("Ctrl+K"):
            self.assertEqual(self.keys(dialog, "Café & Delta"), ["copy"])
        with self.subTest("F1"):
            self.assertEqual(self.f1_rows(guide, "cafe & Delta"), ["Café & Delta"])

    def test_enter_does_not_run_another_action_under_a_reused_key(self):
        window = self.window("en")
        window.actions["qa_example"] = QAction("Example original", window)
        dialog = self.search(window)
        self.assertEqual(self.keys(dialog, "Example original"), ["qa_example"])
        calls = []
        replacement = QAction("Replacement", window)
        replacement.triggered.connect(lambda: calls.append("replacement"))
        window.actions["qa_example"] = replacement
        QTest.keyClick(dialog.query, Qt.Key.Key_Return)
        self.assertEqual(calls, [])
        self.assertTrue(dialog.isVisible())
        dialog.refresh()
        self.assertEqual(self.keys(dialog, "Replacement"), ["qa_example"])
        QTest.keyClick(dialog.query, Qt.Key.Key_Return)
        self.assertEqual(calls, ["replacement"])

    def test_refresh_does_not_transfer_selection_when_command_disappears(self):
        window = self.window("en")
        calls = []
        for key in ("qa_first", "qa_second"):
            action = QAction("Example ambiguous", window)
            action.triggered.connect(lambda _checked=False, key=key: calls.append(key))
            window.actions[key] = action
        dialog = self.search(window)
        self.assertEqual(self.keys(dialog, "Example ambiguous"), ["qa_first", "qa_second"])
        window.actions["qa_first"].setVisible(False)
        self.app.processEvents()
        self.assertEqual(dialog.results.topLevelItemCount(), 1)
        dialog.refresh()
        QTest.keyClick(dialog.query, Qt.Key.Key_Return)
        self.assertEqual(calls, [])
        self.assertTrue(dialog.isVisible())
        dialog.results.setCurrentItem(dialog.results.topLevelItem(0))
        QTest.keyClick(dialog.query, Qt.Key.Key_Return)
        self.assertEqual(calls, ["qa_second"])

    def test_guide_omits_a_registered_action_that_is_hidden(self):
        from trama_qt.shortcuts_dialog import ShortcutsDialog
        window = self.window("en")
        window.actions["copy"].setVisible(False)
        guide = ShortcutsDialog(window)
        self.addCleanup(guide.deleteLater)
        self.assertEqual(self.f1_rows(guide, "Edit Ctrl+C"), [])

    def test_search_does_not_shadow_native_window_method(self):
        dialog = self.search(self.window("it"))
        self.assertTrue(callable(dialog.window))
        self.assertIs(dialog.window(), dialog)

    def test_full_shortcut_available_for_elided_search_and_no_stale_tooltip(self):
        window = self.window("en")
        title = "Extra long and unique example command " * 3
        action = QAction(title, window)
        action.setShortcuts([QKeySequence("Ctrl+Alt+Shift+F11"), QKeySequence("Ctrl+Alt+Shift+F12")])
        window.actions["qa_long"] = action
        dialog = self.search(window)
        self.assertEqual(self.keys(dialog, "unique example"), ["qa_long"])
        row = dialog.results.currentItem()
        self.assertGreater(dialog.results.fontMetrics().horizontalAdvance(row.text(2)), dialog.results.columnWidth(2))
        self.assertEqual(row.toolTip(2), row.text(2))
        self.assertEqual(row.toolTip(0), title)
        self.assertEqual(self.keys(dialog, "absent ZZ%%"), [])
        self.assertEqual(dialog.results.toolTip(), "")


if __name__ == "__main__":
    unittest.main()
