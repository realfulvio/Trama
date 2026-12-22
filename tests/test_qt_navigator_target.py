"""The navigator context menu names its target and keeps every command on it."""
from unittest.mock import patch
import unittest

import pandas as pd

try:
    from PySide6.QtCore import QEvent, QPoint, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QInputDialog, QLabel, QMenu, QMessageBox, QWidgetAction
except ImportError:
    QApplication = None

from analisi.i18n import tr
from analisi.info import InfoSheet
from analisi.presentation import Layout
from analisi.xy_series import XY_METHOD
from trama_qt.strings import qt


A = "Controllo & qualità · Campagna trattamenti primavera · Centro di riferimento · Lotto A01"
B = A[:-3] + "B02"
FOCUS = ("data", A)
TARGET = ("data", B)


@unittest.skipIf(QApplication is None, "PySide6 required")
class NavigatorTargetMenuTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from trama_qt import theme
        cls.app = QApplication.instance() or QApplication(["trama-qt-navigator-target"])
        theme.load_fonts()
        theme.apply(cls.app, dark=False)

    def setUp(self):
        from analisi.i18n import active_language, set_language
        from trama_qt import theme
        from trama_qt.window import MainWindow
        self._language = active_language()
        set_language("it")
        self.addCleanup(set_language, self._language)
        previous = theme.STATE["dark"]
        self.addCleanup(theme.apply, self.app, dark=previous)
        theme.set_mode("light", self.app, remember=False)
        self.window = MainWindow()
        self.addCleanup(self.close_window)
        self.window.show()
        self.refs = self.build_project()
        self.window.project.dirty = False
        self.app.processEvents()

    def close_window(self):
        if self.app.activePopupWidget() is not None:
            self.app.activePopupWidget().close()
        self.window.project.dirty = False
        self.window.close()
        self.window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def build_project(self):
        from trama_qt.project import compute

        w, p = self.window, self.window.project
        df = pd.DataFrame({"X": [1., 2., 3., 4.], "Y": [2., 5., 8., 9.]})
        p.add_tables({A: df, B: df.copy(), "Z03": df.copy()})
        graph = p.candidate(A, XY_METHOD, {"X": "X", "Y columns": ["Y"]})
        p.add_result(graph, compute(graph, p.input_frame(graph), xy_sources=p.xy_sources_snapshot(graph)))
        result = p.candidate(A, "Linear regression", {"X": "X", "Y": "Y"})
        p.add_result(result, compute(result, p.input_frame(result)))
        index = p.put_layout(Layout("Figure", 1, [graph.reference], "A4 portrait"))
        note = InfoSheet("Studio", notes="Giorno 1")
        p.update_info_sheets({note.uid: note})
        p.highlight_sheet(TARGET, "blue")
        p.set_sheet_frozen(("data", "Z03"), True)
        w.show_sheet(*FOCUS)
        self.app.processEvents()
        return {"altro": TARGET, "attivo": FOCUS, "congelato": ("data", "Z03"),
                "grafico": ("graph", 0), "risultato": ("result", 1), "layout": ("layout", index),
                "info": ("info", note.uid), "vuoto": None}

    def item_for(self, ref):
        nav = self.window.navigator
        nav.expandAll()
        for node in nav.findItems("", Qt.MatchFlag.MatchContains | Qt.MatchFlag.MatchRecursive):
            if tuple(node.data(0, Qt.ItemDataRole.UserRole) or ()) == ref:
                nav.scrollToItem(node)
                return node
        self.fail(f"Riferimento assente {ref}")

    def open_menu(self, ref):
        nav = self.window.navigator
        if ref is None:
            position = QPoint(-1, -1)
        else:
            item = self.item_for(ref)
            self.app.processEvents()
            position = nav.visualItemRect(item).center()
            self.assertIs(nav.itemAt(position), item)
        nav.customContextMenuRequested.emit(position)
        QTest.qWait(35)
        menu = self.app.activePopupWidget()
        self.assertIsInstance(menu, QMenu)
        self.assertTrue(menu.isVisible())
        self.addCleanup(self.close_menu, menu)
        return menu

    def close_menu(self, menu):
        try:
            visible = menu is not None and menu.isVisible()
        except RuntimeError:
            visible = False
        if visible:
            QTest.keyClick(menu, Qt.Key.Key_Escape)
        self.app.processEvents()

    @staticmethod
    def visible_actions(menu):
        return [action for action in menu.actions() if action.isVisible()]

    def header_action(self, menu):
        actions = self.visible_actions(menu)
        headers = [action for action in actions if action.objectName() == "navTarget"]
        self.assertEqual(len(headers), 1, "Serve una sola intestazione navTarget")
        self.assertIs(actions[0], headers[0], "L'intestazione deve essere la prima azione visibile")
        header = headers[0]
        self.assertFalse(header.isEnabled(), "L'intestazione non deve essere attivabile")
        return header

    @staticmethod
    def header_widgets(header):
        widget = header.defaultWidget() if isinstance(header, QWidgetAction) else None
        labels = ([widget] if isinstance(widget, QLabel) else widget.findChildren(QLabel)) if widget else []
        return widget, labels

    @staticmethod
    def header_visible_text(header):
        widget, labels = NavigatorTargetMenuTests.header_widgets(header)
        if widget:
            return " ".join(label.text() for label in labels if label.isVisible())
        return header.text().replace("&&", "&")

    def assert_full_title(self, header, title):
        widget, labels = self.header_widgets(header)
        full = [header.toolTip(), header.text().replace("&&", "&")]
        for item in ([widget] + labels if widget else []):
            full.extend([item.toolTip(), item.accessibleName()])
        self.assertIn(title, full, "Titolo integrale assente da suggerimento e nome accessibile")

    def assert_clean_separators(self, menu):
        actions = self.visible_actions(menu)
        start = 1 if actions and actions[0].objectName() == "navTarget" else 0
        core = [action.isSeparator() for action in actions[start:]]
        self.assertTrue(core)
        self.assertFalse(core[0], "Separatore iniziale")
        self.assertFalse(core[-1], "Separatore finale")
        self.assertFalse(any(first and second for first, second in zip(core, core[1:])),
                         "Separatori consecutivi")

    def test_header_targets_every_sheet_kind_and_general_menu_has_none(self):
        self.assertFalse(self.window.project.dirty)
        for case, ref in self.refs.items():
            with self.subTest(case=case):
                menu = self.open_menu(ref)
                title = self.window.project.sheet_title(ref) if ref else None
                if ref:
                    header = self.header_action(menu)
                    self.assertEqual(self.header_visible_text(header).strip() != "", True)
                    self.assert_full_title(header, title)
                    _, labels = self.header_widgets(header)
                    self.assertTrue(any(label.pixmap() is not None and not label.pixmap().isNull()
                                        for label in labels))
                    self.assertLessEqual(menu.width(), min(450, menu.screen().availableGeometry().width()))
                    self.assertLessEqual(menu.height(), menu.screen().availableGeometry().height())
                    self.assertEqual(self.window.selected, FOCUS)
                else:
                    self.assertFalse(any(action.objectName() == "navTarget" for action in menu.actions()))
                self.assert_clean_separators(menu)
                self.close_menu(menu)
        self.assertFalse(self.window.project.dirty)

    def test_folder_and_blank_area_keep_the_general_menu(self):
        nav = self.window.navigator
        folder = next(nav.topLevelItem(index) for index in range(nav.topLevelItemCount())
                      if nav.topLevelItem(index).childCount() > 0
                      and not nav.topLevelItem(index).data(0, Qt.ItemDataRole.UserRole))
        nav.scrollToItem(folder)
        position = nav.visualItemRect(folder).center()
        nav.customContextMenuRequested.emit(position)
        QTest.qWait(30)
        menu = self.app.activePopupWidget()
        self.assertIsInstance(menu, QMenu)
        self.addCleanup(self.close_menu, menu)
        self.assertFalse(any(action.objectName() == "navTarget" for action in menu.actions()))
        self.assertIn(self.window.actions["new_table"].text(),
                      [action.text() for action in menu.actions()])
        self.close_menu(menu)

    def test_long_title_keeps_both_ends_and_offers_the_full_name(self):
        menu = self.open_menu(TARGET)
        header = self.header_action(menu)
        visible = self.header_visible_text(header)
        self.assertIn("Controllo", visible)
        self.assertIn("B02", visible)
        self.assertIn("…", visible)
        self.assert_full_title(header, B)

    def test_ampersands_angle_brackets_accents_and_equal_names_stay_literal(self):
        p = self.window.project
        special = "A & B <prova> è à"
        p.add_tables({special: p.tables[A].raw.copy()})
        run = p.candidate(A, "Linear regression", {"X": "X", "Y": "Y"})
        from trama_qt.project import compute
        p.add_result(run, compute(run, p.input_frame(run)))
        p.rename_sheet(("result", len(p.runs) - 1), special)
        self.window.refresh()
        for ref in (("data", special), ("result", len(p.runs) - 1)):
            with self.subTest(ref=ref):
                menu = self.open_menu(ref)
                header = self.header_action(menu)
                visible = self.header_visible_text(header)
                self.assertIn("&", visible)
                self.assertIn("<prova>", visible)
                self.assertIn("è à", visible)
                self.assert_full_title(header, special)
                self.close_menu(menu)

    def test_b02_menu_keeps_every_command_and_groups_delete_apart(self):
        w = self.window
        menu = self.open_menu(TARGET)
        actions = self.visible_actions(menu)
        body = actions[1:]
        nonseparators = [action for action in body if not action.isSeparator()]
        texts = [action.text() for action in nonseparators]
        expected = {w.actions[key].text() for key in (
            "sheet_duplicate", "sheet_rename", "sheet_delete", "sheet_move_up", "sheet_move_down",
            "sheet_reorder", "sheet_freeze", "sheet_notes", "analyze", "new_graph",
            "duplicate_family", "save_family", "new_table")}
        expected.add(qt("qt.sheet_highlight"))
        expected.update({tr("nav.expand_all"), tr("nav.collapse_all")})
        self.assertEqual(set(texts), expected)
        self.assertEqual(len(texts), len(expected))
        all_actions = menu.actions()
        delete = next(action for action in all_actions if action.text() == w.actions["sheet_delete"].text())
        index = all_actions.index(delete)
        self.assertTrue(all_actions[index - 1].isSeparator(), "Elimina deve essere separato sopra")
        self.assertTrue(all_actions[index + 1].isSeparator(), "Elimina deve essere separato sotto")
        # Each group is contiguous in the menu, with separators between groups.
        groups = [
            [w.actions[key].text() for key in ("sheet_duplicate", "sheet_rename")]
            + [qt("qt.sheet_highlight")]
            + [w.actions[key].text() for key in ("sheet_move_up", "sheet_move_down", "sheet_reorder",
                                                  "sheet_freeze", "sheet_notes")],
            [w.actions[key].text() for key in ("analyze", "new_graph")],
            [w.actions["duplicate_family"].text(), w.actions["save_family"].text()],
            [w.actions["new_table"].text(), tr("nav.expand_all"), tr("nav.collapse_all")],
        ]
        flattened = [text for group in groups for text in group]
        self.assertEqual(len(flattened), len(expected) - 1)

        def index_of(text):
            return next(i for i, action in enumerate(all_actions) if action.isVisible() and action.text() == text)

        for group in groups:
            positions = sorted(index_of(text) for text in group)
            self.assertEqual(positions[-1] - positions[0], len(group) - 1, f"Gruppo non contiguo: {group}")
        self.assertLess(index_of(qt("qt.sheet_highlight")), index_of(w.actions["analyze"].text()))
        self.assertLess(index_of(w.actions["sheet_notes"].text()), index_of(w.actions["analyze"].text()))
        self.assertLess(index_of(w.actions["save_family"].text()), index_of(w.actions["sheet_delete"].text()))
        self.assertLess(index_of(w.actions["sheet_delete"].text()), index_of(w.actions["new_table"].text()))
        # The copies in this menu do not register the window shortcuts a second time.
        for text in (w.actions["sheet_rename"].text(), w.actions["analyze"].text(),
                     w.actions["save_family"].text()):
            self.assertEqual(next(action for action in nonseparators if action.text() == text).shortcut().toString(), "")
        self.assertEqual(w.actions["analyze"].shortcut().toString(), "Ctrl+Shift+A")
        self.close_menu(menu)

    def test_highlight_submenu_keeps_swatches_checks_and_target(self):
        w = self.window
        menu = self.open_menu(TARGET)
        palette_action = next(action for action in menu.actions()
                              if action.text() == qt("qt.sheet_highlight"))
        palette = palette_action.menu()
        self.assertIsNotNone(palette)
        self.assertEqual(len([action for action in palette.actions()
                              if action.isVisible() and not action.isSeparator()]), 9)
        checked = [action.text() for action in palette.actions() if action.isCheckable() and action.isChecked()]
        self.assertEqual(checked, [qt("qt.sheet_highlight_blue")])
        self.assertEqual([action.text() for action in palette.actions()],
                         [action.text() for action in self.window.sheet_highlight_menu.actions()])
        self.assertTrue(all(not action.icon().isNull() for action in palette.actions()
                            if not action.isSeparator() and action.text() != qt("qt.sheet_highlight_none")))
        menu.setActiveAction(palette_action)
        QTest.keyClick(menu, Qt.Key.Key_Right)
        QTest.qWait(40)
        self.assertTrue(palette.isVisible())
        choice = next(action for action in palette.actions() if action.text() == qt("qt.sheet_highlight_red"))
        palette.setActiveAction(choice)
        QTest.keyClick(palette, Qt.Key.Key_Return)
        QTest.qWait(40)
        self.app.processEvents()
        self.assertEqual(w.project.sheet_state(TARGET).get("highlight"), "red")
        self.assertFalse(w.project.sheet_state(FOCUS).get("highlight"))
        self.assertEqual(w.selected, FOCUS)

    def test_delete_confirmation_is_preserved_and_only_target_is_removed(self):
        w = self.window
        menu = self.open_menu(TARGET)
        delete = next(action for action in menu.actions() if action.text() == w.actions["sheet_delete"].text())
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No) as ask:
            delete.trigger()
            self.assertEqual(ask.call_count, 1)
        self.assertIn(B, w.project.tables)
        self.close_menu(menu)
        menu = self.open_menu(TARGET)
        delete = next(action for action in menu.actions() if action.text() == w.actions["sheet_delete"].text())
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes) as ask:
            delete.trigger()
            QTest.qWait(30)
            self.app.processEvents()
            self.assertEqual(ask.call_count, 1)
        self.assertNotIn(B, w.project.tables)
        self.assertIn(A, w.project.tables)
        self.assertEqual(w.selected, FOCUS)

    def test_keyboard_context_menu_arrows_enter_and_escape(self):
        w = self.window
        nav = w.navigator
        for key in ("shift", "menu"):
            item = self.item_for(TARGET)
            self.app.processEvents()
            nav.setFocus()
            nav.setCurrentItem(item)
            QTest.keyClick(nav, Qt.Key.Key_F10 if key == "shift" else Qt.Key.Key_Menu,
                           Qt.KeyboardModifier.ShiftModifier if key == "shift" else Qt.KeyboardModifier.NoModifier)
            QTest.qWait(45)
            menu = self.app.activePopupWidget()
            self.assertIsInstance(menu, QMenu, f"Nessun menu con {key}")
            self.assertTrue(self.header_visible_text(self.header_action(menu)).endswith("B02"))
            QTest.keyClick(menu, Qt.Key.Key_Down)
            QTest.qWait(10)
            first = menu.activeAction()
            self.assertIsNotNone(first)
            self.assertTrue(first.isEnabled())
            self.assertNotEqual(first.objectName(), "navTarget")
            QTest.keyClick(menu, Qt.Key.Key_Escape)
            self.app.processEvents()
            self.assertIsNone(self.app.activePopupWidget())
            self.assertEqual(w.selected, FOCUS)

    def test_keyboard_visits_every_action_and_never_the_title(self):
        menu = self.open_menu(TARGET)
        enabled = [action for action in self.visible_actions(menu)
                   if not action.isSeparator() and action.isEnabled() and action.objectName() != "navTarget"]
        self.assertTrue(enabled)
        seen = []
        for _ in range(len(enabled) + 4):
            QTest.keyClick(menu, Qt.Key.Key_Down)
            QTest.qWait(5)
            active = menu.activeAction()
            self.assertIsNotNone(active)
            self.assertTrue(active.isEnabled())
            self.assertNotEqual(active.objectName(), "navTarget")
            if active.text() in seen:
                break
            seen.append(active.text())
        self.assertEqual(set(seen), {action.text() for action in enabled})
        self.assertEqual(seen[-1], enabled[-1].text())
        QTest.keyClick(menu, Qt.Key.Key_Escape)

    def test_enter_renames_target_once_without_changing_page(self):
        w = self.window
        page = w.page
        menu = self.open_menu(TARGET)
        rename = next(action for action in menu.actions() if action.text() == w.actions["sheet_rename"].text())
        with patch.object(QInputDialog, "getText", return_value=("B02 rinominato", True)) as ask:
            menu.setActiveAction(rename)
            QTest.keyClick(menu, Qt.Key.Key_Return)
            QTest.qWait(40)
            self.app.processEvents()
            self.assertEqual(ask.call_count, 1)
        self.assertIn("B02 rinominato", w.project.tables)
        self.assertNotIn(B, w.project.tables)
        self.assertEqual(w.selected, FOCUS)
        self.assertIs(w.page, page)
        self.assertIn(A, w.project.tables)

    def test_busy_disables_commands_and_frozen_label_is_kept(self):
        w = self.window
        w.job = object()
        self.addCleanup(setattr, w, "job", None)
        w.update_actions()
        menu = self.open_menu(TARGET)
        self.header_action(menu)
        for text in (w.actions["sheet_duplicate"].text(), w.actions["sheet_rename"].text(),
                     w.actions["sheet_delete"].text(), w.actions["sheet_notes"].text(),
                     w.actions["duplicate_family"].text(), w.actions["save_family"].text(),
                     w.actions["analyze"].text(), w.actions["new_graph"].text(),
                     qt("qt.sheet_highlight")):
            action = next(item for item in menu.actions() if item.text() == text)
            self.assertFalse(action.isEnabled(), text)
        self.close_menu(menu)
        w.job = None
        w.update_actions()
        menu = self.open_menu(("data", "Z03"))
        freeze = next(action for action in menu.actions()
                      if action.text() in {qt("qt.sheet_freeze"), qt("qt.sheet_unfreeze")})
        self.assertEqual(freeze.text(), qt("qt.sheet_unfreeze"))
        self.close_menu(menu)
        w.project.set_sheet_state(self.refs["layout"], locked=True)
        w.refresh()
        menu = self.open_menu(self.refs["layout"])
        edit = next(action for action in menu.actions()
                    if action.text() == w.actions["edit_layout"].text())
        self.assertFalse(edit.isEnabled(), "Modifica layout deve rispettare il blocco")
        self.assert_clean_separators(menu)
        self.close_menu(menu)

    def test_first_last_positions_and_filtered_node(self):
        w = self.window
        first = self.open_menu(("data", A))
        texts = {action.text() for action in first.actions() if action.isVisible()}
        self.assertNotIn(w.actions["sheet_move_up"].text(), texts)
        self.assertIn(w.actions["sheet_move_down"].text(), texts)
        self.close_menu(first)
        last = self.open_menu(("data", "Z03"))
        texts = {action.text() for action in last.actions() if action.isVisible()}
        self.assertIn(w.actions["sheet_move_up"].text(), texts)
        self.assertNotIn(w.actions["sheet_move_down"].text(), texts)
        self.close_menu(last)
        w.sheet_search.setText("B02")
        self.app.processEvents()
        # The search results folder holds the visible B02 entry.
        nav = w.navigator
        results = next(nav.topLevelItem(index) for index in range(nav.topLevelItemCount())
                       if nav.topLevelItem(index) is w.search_results)
        matches = [results.child(index) for index in range(results.childCount())
                   if tuple(results.child(index).data(0, Qt.ItemDataRole.UserRole) or ()) == TARGET]
        self.assertEqual(len(matches), 1)
        nav.scrollToItem(matches[0])
        position = nav.visualItemRect(matches[0]).center()
        nav.customContextMenuRequested.emit(position)
        QTest.qWait(35)
        menu = self.app.activePopupWidget()
        self.assertIsInstance(menu, QMenu)
        self.addCleanup(self.close_menu, menu)
        self.assert_full_title(self.header_action(menu), B)
        self.close_menu(menu)
        w.sheet_search.setText("nessun foglio con questo nome")
        self.app.processEvents()
        menu = self.open_menu(None)
        self.assertFalse(any(action.objectName() == "navTarget" for action in menu.actions()))
        self.assertEqual(menu.actions()[0].text(), w.actions["new_table"].text())
        self.close_menu(menu)

    def test_stale_reference_never_hits_same_name_or_new_index_occupant(self):
        from trama_qt.project import compute
        w, p = self.window, self.window.project
        menu = self.open_menu(TARGET)
        rename = next(action for action in menu.actions() if action.text() == w.actions["sheet_rename"].text())
        p.delete_sheet(TARGET)
        p.add_tables({B: p.tables[A].raw.copy()})
        w.refresh()
        with patch.object(QInputDialog, "getText", return_value=("Nuovo B02", True)) as ask:
            rename.trigger()
            QTest.qWait(30)
            self.app.processEvents()
            self.assertEqual(ask.call_count, 0)
        self.assertIn(B, p.tables)
        self.assertNotIn("Nuovo B02", p.tables)
        self.assertEqual(w.selected, FOCUS)
        self.close_menu(menu)

        # A run at the same list index is a different sheet (UID) even with the same reference tuple.
        # A run added at the same list index is a different sheet (UID) with the same reference tuple.
        result_ref = ("result", 1)
        menu = self.open_menu(result_ref)
        rename = next(action for action in menu.actions() if action.text() == w.actions["sheet_rename"].text())
        p.delete_sheet(result_ref)
        new_run = p.candidate(A, "Linear regression", {"X": "X", "Y": "Y"})
        p.add_result(new_run, compute(new_run, p.input_frame(new_run)))
        new_uid = p.runs[1].uid
        w.refresh()
        self.assertEqual(p.sheet_identity(result_ref), ("result", new_uid))
        with patch.object(QInputDialog, "getText", return_value=("Non deve cambiare", True)) as ask:
            rename.trigger()
            QTest.qWait(30)
            self.app.processEvents()
            self.assertEqual(ask.call_count, 0)
        self.assertEqual(p.runs[1].uid, new_uid)
        self.assertNotEqual(p.sheet_title(result_ref), "Non deve cambiare")
        self.assertEqual(w.selected, FOCUS)
        self.close_menu(menu)

    def test_right_mouse_keeps_open_page_and_tree_selection(self):
        from PySide6.QtGui import QContextMenuEvent
        nav = self.window.navigator
        item = self.item_for(TARGET)
        self.app.processEvents()
        before = nav.currentItem()
        self.assertIsNot(before, item)
        position = nav.visualItemRect(item).center()
        viewport = nav.viewport()
        QTest.mouseClick(viewport, Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier, position)
        self.app.processEvents()
        if self.app.activePopupWidget() is None:
            event = QContextMenuEvent(QContextMenuEvent.Reason.Mouse, position, viewport.mapToGlobal(position))
            self.app.sendEvent(viewport, event)
        menu = self.app.activePopupWidget()
        self.assertIsInstance(menu, QMenu)
        self.addCleanup(self.close_menu, menu)
        self.assertTrue(self.header_visible_text(self.header_action(menu)).endswith("B02"))
        self.close_menu(menu)
        self.assertEqual(self.window.selected, FOCUS)
        self.assertIs(nav.currentItem(), before)

    def test_keyboard_without_current_item_never_targets_arbitrary_row(self):
        nav = self.window.navigator
        nav.setFocus()
        nav.expandAll()
        nav.scrollToTop()
        self.app.processEvents()
        target = self.item_for(TARGET)
        nav.scrollToTop()
        self.app.processEvents()
        pos = nav.visualItemRect(target).center()
        nav.setFixedHeight(2 * pos.y() + 2 * nav.frameWidth() + 1)
        nav.setCurrentItem(None)
        self.app.processEvents()
        self.assertIsNone(nav.currentItem())
        self.assertIs(nav.itemAt(nav.viewport().rect().center()), target)
        QTest.keyClick(nav, Qt.Key.Key_Menu)
        menu = self.app.activePopupWidget()
        self.assertIsInstance(menu, QMenu)
        self.addCleanup(self.close_menu, menu)
        self.assertNotIn("navTarget", [action.objectName() for action in menu.actions()])

    def test_rename_rechecks_identity_after_modal_input(self):
        w, p = self.window, self.window.project
        menu = self.open_menu(TARGET)
        rename = next(a for a in menu.actions() if a.text() == w.actions["sheet_rename"].text())

        def replace_during_input(*args, **kwargs):
            p.delete_sheet(TARGET)
            p.add_tables({B: p.tables[A].raw.copy()})
            return "Renamed replacement", True

        with patch.object(QInputDialog, "getText", side_effect=replace_during_input) as ask:
            rename.trigger()
            self.assertEqual(ask.call_count, 1)
        self.assertIn(B, p.tables)
        self.assertNotIn("Renamed replacement", p.tables)
        self.assertEqual(w.selected, FOCUS)

    def test_delete_rechecks_identity_after_confirmation(self):
        w, p = self.window, self.window.project
        menu = self.open_menu(TARGET)
        delete = next(a for a in menu.actions() if a.text() == w.actions["sheet_delete"].text())

        def replace_during_confirmation(*args, **kwargs):
            p.delete_sheet(TARGET)
            p.add_tables({B: p.tables[A].raw.copy()})
            return QMessageBox.StandardButton.Yes

        with patch.object(QMessageBox, "question", side_effect=replace_during_confirmation) as ask:
            delete.trigger()
            self.assertEqual(ask.call_count, 1)
        self.assertIn(B, p.tables)
        self.assertEqual(w.selected, FOCUS)

    def test_keyboard_viewport_event_uses_current_item_not_pointer(self):
        from PySide6.QtGui import QContextMenuEvent
        nav = self.window.navigator
        nav.setFocus()
        nav.setCurrentItem(self.item_for(TARGET))
        self.app.processEvents()
        other = self.item_for(FOCUS)
        pos = nav.visualItemRect(other).center()
        self.assertIs(nav.itemAt(pos), other)
        viewport = nav.viewport()
        event = QContextMenuEvent(QContextMenuEvent.Reason.Keyboard, pos, viewport.mapToGlobal(pos))
        self.app.sendEvent(viewport, event)
        self.app.processEvents()
        menu = self.app.activePopupWidget()
        self.assertIsInstance(menu, QMenu)
        self.addCleanup(self.close_menu, menu)
        self.assertTrue(self.header_visible_text(self.header_action(menu)).endswith("B02"))

    def test_menu_cannot_follow_same_uid_into_a_different_project(self):
        from trama_qt.project import Project
        w, original = self.window, self.window.project
        original.tables[B].uid = "same-test-id"
        other = Project()
        other.add_tables({B: original.tables[B].raw.copy()})
        other.tables[B].uid = original.tables[B].uid
        menu = self.open_menu(TARGET)
        rename = next(a for a in menu.actions() if a.text() == w.actions["sheet_rename"].text())
        w.project = other
        try:
            with patch.object(QInputDialog, "getText", return_value=("Wrong project", True)) as ask:
                rename.trigger()
                self.assertEqual(ask.call_count, 0)
            self.assertIn(B, other.tables)
        finally:
            w.project = original

    def test_thirty_openings_do_not_accumulate_menus_or_handlers(self):
        w = self.window
        nav = w.navigator
        item = self.item_for(TARGET)
        self.app.processEvents()
        position = nav.visualItemRect(item).center()
        for _ in range(30):
            nav.customContextMenuRequested.emit(position)
            QTest.qWait(5)
            menu = self.app.activePopupWidget()
            self.assertIsInstance(menu, QMenu)
            self.assertEqual(sum(1 for action in self.visible_actions(menu)
                                 if action.objectName() == "navTarget"), 1)
            QTest.keyClick(menu, Qt.Key.Key_Escape)
            self.app.processEvents()
            self.assertIsNone(self.app.activePopupWidget())
            self.assertEqual(w.selected, FOCUS)
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()
        self.assertEqual(len(w.findChildren(QMenu, "navigatorMenu")), 0)

    def test_double_click_and_drag_remain_available(self):
        w = self.window
        nav = w.navigator
        item = self.item_for(TARGET)
        self.app.processEvents()
        position = nav.visualItemRect(item).center()
        QTest.mouseClick(nav.viewport(), Qt.MouseButton.LeftButton,
                         Qt.KeyboardModifier.NoModifier, position)
        QTest.mouseDClick(nav.viewport(), Qt.MouseButton.LeftButton,
                          Qt.KeyboardModifier.NoModifier, position)
        QTest.qWait(40)
        self.app.processEvents()
        self.assertEqual(w.selected, TARGET)
        self.assertIsNone(self.app.activePopupWidget())
        w.show_sheet(*self.refs["layout"])
        self.app.processEvents()
        self.assertTrue(nav.dragEnabled())


if __name__ == "__main__":
    unittest.main()
