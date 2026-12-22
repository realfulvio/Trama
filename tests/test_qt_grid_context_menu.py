"""Context menus of the Classica Qt grids: worksheet cells, column and row headings, result tables.

Every case opens the real menu of a real window. The clipboard is intercepted: nothing is written to the
system clipboard. Preferences go to a temporary folder for the whole module.
"""
import os
import statistics
import tempfile
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pandas as pd
import shiboken6
from PySide6.QtCore import QEvent, QPoint, QRect, QSettings, Qt, QTimer, SIGNAL
from PySide6.QtGui import QAction, QColor, QGuiApplication, QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMenu, QStyle

from analisi.i18n import set_language, tr, ui
from analisi.row_filter import MODE_ALL, NUM_GE, FilterCondition, RowFilter
from analisi.worksheet_column_identity import current_ids
from trama_qt import sheet as sheet_module
from trama_qt import theme
from trama_qt.grid_context_menu import fit_to_screen, key_hint
from trama_qt.frozen_panes import FreezeDialog
from trama_qt.sheet import FrameView
from trama_qt.strings import qt
from trama_qt.window import MainWindow

_PREFERENCES = None
_SAVED_ENVIRONMENT = {}
_ISOLATED = ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME",
             "XDG_CACHE_HOME")


def setUpModule():
    global _PREFERENCES
    _PREFERENCES = tempfile.TemporaryDirectory(prefix="trama-grid-menu-")
    for name in _ISOLATED:
        _SAVED_ENVIRONMENT[name] = os.environ.get(name)
        os.environ[name] = _PREFERENCES.name
    for scope_format in (QSettings.Format.NativeFormat, QSettings.Format.IniFormat):
        QSettings.setPath(scope_format, QSettings.Scope.UserScope, _PREFERENCES.name)


def tearDownModule():
    for name, value in _SAVED_ENVIRONMENT.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value
    _PREFERENCES.cleanup()


def sample():
    return pd.DataFrame({"Serie": ["A", "B", "C", "D", "E"], "X": [1., 2., 3., 5., 8.],
                         "Y": [1.125, 2.033333333333333, 4.0, 6.0, 9.0]})


def entries(menu):
    """(text without the key hint, enabled) of the visible commands, submenus included."""
    found = []
    for action in menu.actions():
        if action.isSeparator() or not action.isVisible():
            continue
        found.append((action.text().split("\t")[0], action.isEnabled()))
        if action.menu() is not None:
            found.extend(entries(action.menu()))
    return found


def drain():
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QApplication.processEvents()


class GridMenuCase(unittest.TestCase):
    language = "it"

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["trama-grid-menu"])

    def setUp(self):
        set_language(self.language)
        self.clipboard_before = QGuiApplication.clipboard().text()
        self.copied = []
        self.paste_text = ""
        clipboard = mock.Mock()
        clipboard.setText.side_effect = self._copy
        clipboard.text.side_effect = lambda *args: self.paste_text
        for patch in (mock.patch.object(sheet_module, "write_cell_text", side_effect=self._copy),
                      mock.patch.object(sheet_module, "QGuiApplication", **{"clipboard.return_value": clipboard})):
            patch.start()
            self.addCleanup(patch.stop)
        window = MainWindow()
        window.error = lambda error: self.fail(str(error))
        window.resize(1024, 768)
        window.project.add_tables({"Misure": sample(), "Archivio": sample()})
        window.project.set_sheet_frozen(("data", "Archivio"), True)
        window.show()
        self.window = window
        self.addCleanup(self._close)
        self.open("Misure")

    def _copy(self, text):
        self.copied.append(text)
        return True

    def _close(self):
        popup = QApplication.activePopupWidget()
        if popup is not None:
            popup.close()
        self.window.job = None
        for session in self.window.sessions:
            session.project.dirty = False
        self.window.close()
        self.window.deleteLater()
        drain()
        self.assertEqual(QGuiApplication.clipboard().text(), self.clipboard_before, "system clipboard touched")
        set_language("en")

    def open(self, title):
        self.window.show_sheet("data", title)
        self.settle()
        self.assertEqual(self.window.selected, ("data", title))

    def settle(self):
        for _ in range(2):
            self.app.processEvents()
            QTest.qWait(5)

    @property
    def view(self):
        return self.window.sheet

    def popup(self, opener, act=None):
        """Open a menu with ``opener``, read it, optionally act on it, then close it like Esc would."""
        seen = {}

        def visit():
            menu = QApplication.activePopupWidget()
            if not isinstance(menu, QMenu):
                return
            seen["menu"] = menu
            seen["entries"] = entries(menu)
            try:
                if act is not None:
                    act(menu)
            finally:
                if menu.isVisible():
                    menu.close()

        QTimer.singleShot(0, visit)
        opener()
        self.app.processEvents()
        self.assertIn("menu", seen, "menu not shown")
        return seen

    def cell_menu(self, row, column, act=None, view=None):
        view = view or self.view
        index = view.model().index(row, column)
        point = view.visualRect(index).center()
        self.assertEqual(view.indexAt(point), index)
        return self.popup(lambda: view._context_menu(point), act)

    def action(self, menu, text):
        found = [action for action in menu.actions() if action.text().split("\t")[0] == text]
        self.assertEqual(len(found), 1, f"{text!r} in {[a.text() for a in menu.actions()]}")
        return found[0]


class MenuLifetimeTests(GridMenuCase):
    def cycles(self, count):
        view = self.view
        drain()
        before = len(view.findChildren(QMenu))
        menus, durations = [], []
        for _ in range(count):
            start = time.perf_counter()
            seen = self.cell_menu(1, 1)
            durations.append(time.perf_counter() - start)
            menus.append(seen["menu"])  # Python references kept on purpose
        drain()
        alive = [menu for menu in menus if shiboken6.isValid(menu)]
        return len(view.findChildren(QMenu)) - before, alive, statistics.median(durations)

    def test_six_and_hundred_openings_leave_no_menu_behind_on_a_frozen_sheet(self):
        self.open("Archivio")
        self.assertTrue(self.view.model().read_only)
        shared = [self.window.actions[key] for key in ("delete_columns", "insert_cells", "number_format", "text_bold")]
        receivers = [action.receivers(SIGNAL("triggered(bool)")) for action in shared]
        for count in (6, 100):
            growth, alive, median = self.cycles(count)
            self.assertEqual(growth, 0, f"{count} openings left {growth} QMenu children")
            self.assertEqual(alive, [], "Qt menus still alive behind the Python references")
            self.assertLess(median, 0.5)
        for action, count in zip(shared, receivers):
            self.assertTrue(shiboken6.isValid(action), "a shared action was deleted with the menu")
            self.assertEqual(action.receivers(SIGNAL("triggered(bool)")), count, action.text())
            self.assertIn(action, self.window.actions.values())

    def test_heading_row_and_result_menus_are_released_too(self):
        view = self.view
        heading, rows = view.horizontalHeader(), view.verticalHeader()
        result = FrameView(pd.DataFrame({"r": [0.1234567890123456, 2.0]}), parent=self.window, host=self.window)
        result.resize(390, 190)
        result.show()
        self.addCleanup(result.deleteLater)
        drain()
        owners = (view, rows, result)
        before = [len(owner.findChildren(QMenu)) for owner in owners]
        for _ in range(6):
            self.popup(lambda: view._heading_menu(QPoint(heading.sectionViewportPosition(1) + 4, 4)))
            self.popup(lambda: rows._menu(QPoint(4, rows.sectionViewportPosition(1) + 4)))
            self.cell_menu(0, 0, view=result)
        drain()
        self.assertEqual([len(owner.findChildren(QMenu)) for owner in owners], before)

    def test_each_opening_runs_the_chosen_command_once(self):
        copy_text = tr("command.copy_cells")
        for _ in range(100):
            self.cell_menu(1, 2, act=lambda menu: self.action(menu, copy_text).trigger())
        self.assertEqual(len(self.copied), 100)
        self.assertEqual({text.rstrip("\r\n") for text in self.copied}, {"2.033333333333333".replace(".", sheet_module.clipboard_decimal_mark())})  # every digit


# Cell menu label -> command of the bar whose state it must follow.
MIRRORED = {
    "command.cut_cells": "cut", "command.copy_cells": "copy", "ribbon.paste": "paste",
    "Paste Special…": "paste_special", "Paste Transpose": "paste_transpose",
    "command.clear_selected_cells": "clear_cells", "command.toggle_exclusion": "exclude",
}
SHARED = ("insert_cells", "delete_cells", "insert_row", "delete_rows", "insert_column", "delete_columns",
          "cell_background", "clear_cell_background", "conditional_formatting", "number_format")
EDITING = ("command.cut_cells", "ribbon.paste", "Paste Special…", "Paste Transpose", "command.clear_selected_cells",
           "command.toggle_exclusion")


def label(key):
    return ui(key) if key[0].isupper() else tr(key)


class MenuStateTests(GridMenuCase):
    def bar_states(self):
        return {key: action.isEnabled() for key, action in self.window.actions.items()}

    def check_cell_menu_follows_the_bar(self, row=1, column=2):
        self.view.setCurrentIndex(self.view.model().index(row, column))  # A new current cell updates the bar.
        self.settle()
        before = self.bar_states()
        seen = self.cell_menu(row, column)
        self.assertEqual(self.bar_states(), before, "opening the menu changed a command of the bar")
        state = dict(seen["entries"])
        for key, bar_key in MIRRORED.items():
            self.assertEqual(state[label(key)], self.window.actions[bar_key].isEnabled(), key)
        for key in SHARED:
            action = self.window.actions[key]
            self.assertEqual(state[action.text().split("\t")[0]], action.isEnabled(), key)
        return state

    def test_frozen_sheet_cell_menu_matches_the_bar_and_copies_every_digit(self):
        self.open("Archivio")
        original = self.window.project.tables["Archivio"].raw.copy(deep=True)
        state = self.check_cell_menu_follows_the_bar()
        for key in EDITING:
            self.assertFalse(state[label(key)], key)
        for key in ("insert_row", "delete_rows", "insert_column", "delete_columns"):
            self.assertFalse(state[self.window.actions[key].text()], key)
        self.assertFalse(state[qt("qt.rename_column")])
        self.assertTrue(state[tr("command.copy_cells")])
        self.cell_menu(1, 2, act=lambda menu: self.action(menu, tr("command.copy_cells")).trigger())
        self.assertEqual([text.rstrip("\r\n") for text in self.copied], ["2.033333333333333".replace(".", sheet_module.clipboard_decimal_mark())])
        self.assertTrue(original.equals(self.window.project.tables["Archivio"].raw))

    def test_editable_sheet_cell_menu_matches_the_bar(self):
        state = self.check_cell_menu_follows_the_bar()
        for key in EDITING:
            self.assertTrue(state[label(key)], key)
        self.assertTrue(state[qt("qt.rename_column")])

    def test_running_calculation_disables_editing_but_not_copy(self):
        self.window.job = object()
        self.window.update_actions()
        state = self.check_cell_menu_follows_the_bar()
        for key in EDITING:
            self.assertFalse(state[label(key)], key)
        self.assertFalse(state[qt("qt.rename_column")])
        self.assertTrue(state[tr("command.copy_cells")])
        heading = self.view.horizontalHeader()
        seen = self.popup(lambda: self.view._heading_menu(QPoint(heading.sectionViewportPosition(1) + 4, 4)))
        names = dict(seen["entries"])
        for key in ("qt.column_width", "qt.rename_column", "qt.create_numeric_series", "qt.filter_rows",
                    "qt.formula_dependencies"):
            self.assertFalse(names[qt(key)], key)
        self.window.job = None
        self.window.update_actions()
        names = dict(self.popup(lambda: self.view._heading_menu(QPoint(heading.sectionViewportPosition(1) + 4, 4)))
                     ["entries"])
        self.assertTrue(all(names[qt(key)] for key in ("qt.column_width", "qt.rename_column")))

    def test_a_click_on_a_disabled_command_never_reaches_its_handler(self):
        self.open("Archivio")
        calls = []
        self.view.cut = lambda: calls.append("cut")
        self.view.clear = lambda: calls.append("clear")

        def click(menu):
            for text in (tr("command.cut_cells"), tr("command.clear_selected_cells")):
                action = self.action(menu, text)
                self.assertFalse(action.isEnabled())
                QTest.mouseClick(menu, Qt.MouseButton.LeftButton, pos=menu.actionGeometry(action).center())
            self.assertTrue(menu.isVisible())
            QTest.mouseClick(menu, Qt.MouseButton.LeftButton,
                             pos=menu.actionGeometry(self.action(menu, tr("command.copy_cells"))).center())

        self.cell_menu(1, 2, act=click)
        self.assertEqual(calls, [])
        self.assertEqual(len(self.copied), 1)

    def test_numeric_series_only_on_numeric_cells_and_freeze_on_calculated_ones(self):
        series = self.window.actions["create_numeric_series"].text()
        numeric = dict(self.cell_menu(1, 1)["entries"])
        self.assertTrue(numeric[series])
        self.assertNotIn(series, dict(self.cell_menu(1, 0)["entries"]))
        dataset = self.window.project.tables["Misure"]
        dataset.set_worksheet_formula(2, "=X * 2", replace_values=True)
        self.window.show_sheet("data", "Misure")
        self.settle()
        self.assertIn(2, self.view.model().calculated)
        calculated = dict(self.cell_menu(1, 2)["entries"])
        self.assertNotIn(series, calculated)
        self.assertTrue(calculated[tr("worksheet.formula.freeze")])

    def test_result_menu_keeps_the_analysis_command_first_with_the_clicked_cell(self):
        frame = pd.DataFrame({"r": [0.1234567890123456, 2.0, 3.5], "s": ["a", "b", "c"]})
        result = FrameView(frame, parent=self.window, host=self.window)
        result.resize(390, 190)
        result.show()
        self.addCleanup(result.deleteLater)
        received, ran = [], []
        extra = QAction("Test · Origine", result)
        extra.triggered.connect(lambda _checked=False: ran.append(1))
        result.context_actions = lambda index: received.append((index.row(), index.column())) or [extra]
        result.setCurrentIndex(result.model().index(0, 0))
        seen = self.cell_menu(2, 1, view=result, act=lambda menu: menu.actions()[0].trigger())
        self.assertEqual(received, [(2, 1)])
        self.assertEqual(ran, [1])
        self.assertEqual(seen["entries"][0], ("Test · Origine", True))
        self.assertEqual((result.currentIndex().row(), result.currentIndex().column()), (2, 1))
        # Inside a selection the selection and the current cell stay.
        result.selectionModel().clearSelection()
        result.setCurrentIndex(result.model().index(0, 0))
        result.selectionModel().select(result.model().index(1, 0), result.selectionModel().SelectionFlag.Select)
        self.cell_menu(1, 0, view=result)
        self.assertEqual(received[-1], (0, 0))
        names = [name for name, _ in seen["entries"]]
        self.assertEqual(names.count("Test · Origine"), 1)
        for key in ("cut", "paste", "clear_cells", "insert_row", "delete_rows"):
            self.assertNotIn(self.window.actions[key].text(), names)
        self.cell_menu(0, 1, view=result, act=lambda menu: self.action(menu, tr("command.copy_cells")).trigger())
        self.assertEqual(self.copied[-1].splitlines(), ["0.1234567890123456"])  # stored digits, not the format


def blocks(menu):
    """The visible commands of each block between separators."""
    found, current = [], []
    for action in menu.actions():
        if action.isSeparator():
            found.append(current)
            current = []
        elif action.isVisible():
            current.append(action)
    found.append(current)
    return found


def luminance(colour):
    def channel(value):
        value /= 255
        return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4

    colour = QColor(colour)
    return 0.2126 * channel(colour.red()) + 0.7152 * channel(colour.green()) + 0.0722 * channel(colour.blue())


class MenuLayoutTests(GridMenuCase):
    language = "en"

    def heading_menu(self, act=None):
        heading = self.view.horizontalHeader()
        return self.popup(lambda: self.view._heading_menu(QPoint(heading.sectionViewportPosition(1) + 4, 4)), act)

    def row_menu(self, row, act=None):
        rows = self.view.verticalHeader()
        return self.popup(lambda: rows._menu(QPoint(4, rows.sectionViewportPosition(row) + 4)), act)

    def test_blocks_plain_separators_and_text_submenu(self):
        layout = {}

        def read(menu):
            layout["blocks"] = [[action.text().split("\t")[0] for action in block] for block in blocks(menu)]
            layout["submenu"] = [action for action in menu.actions() if action.menu() is not None]

        self.cell_menu(1, 1, act=read)
        bar = self.window.actions
        self.assertEqual(len(layout["blocks"]), 4)
        self.assertTrue(all(layout["blocks"]), "empty line in the menu")
        clipboard, structure, data, formatting = layout["blocks"]
        self.assertEqual(clipboard[:3], [tr("command.cut_cells"), tr("command.copy_cells"), tr("ribbon.paste")])
        self.assertIn(bar["insert_row"].text(), structure)
        self.assertIn(qt("qt.rename_column"), structure)
        self.assertEqual(data, [bar["create_numeric_series"].text(), tr("command.toggle_exclusion")])
        self.assertEqual(formatting[-1], tr("command.text_menu"))
        self.assertEqual([action.text() for action in layout["submenu"]], [tr("command.text_menu")])
        for opener in (self.heading_menu, lambda act: self.row_menu(1, act)):
            opener(lambda menu: self.assertTrue(all(blocks(menu)), [a.text() for a in menu.actions()]))

    def test_written_keys_are_the_real_ones_and_registered_once(self):
        bar = self.window.actions
        expected = {
            tr("command.cut_cells"): key_hint(QKeySequence.StandardKey.Cut),
            tr("command.copy_cells"): key_hint(QKeySequence.StandardKey.Copy),
            tr("ribbon.paste"): key_hint(QKeySequence.StandardKey.Paste),
            ui("Paste Special…"): bar["paste_special"].shortcut().toString(QKeySequence.SequenceFormat.NativeText),
            ui("Paste Transpose"): bar["paste_transpose"].shortcut().toString(QKeySequence.SequenceFormat.NativeText),
            tr("command.clear_selected_cells"): key_hint(Qt.Key.Key_Delete),
            tr("command.toggle_exclusion"): bar["exclude"].shortcut().toString(QKeySequence.SequenceFormat.NativeText),
            qt("qt.rename_column"): "",
        }
        own = {}

        def read(menu):
            for action in menu.actions():
                if action.parent() is menu:
                    own[action.text().split("\t")[0]] = action

        self.cell_menu(1, 1, act=read)
        for text, hint in expected.items():
            action = own[text]
            self.assertEqual(action.text(), f"{text}\t{hint}" if hint else text)
            self.assertTrue(action.shortcut().isEmpty(), f"{text} registers its key a second time")
        grid_keys = {action.shortcut().toString() for action in self.view.actions()}
        for key in (QKeySequence.StandardKey.Copy, QKeySequence.StandardKey.Cut, QKeySequence.StandardKey.Paste):
            self.assertIn(QKeySequence(key).toString(), grid_keys)
        # Heading commands act on the whole column: no key is written for them.
        self.heading_menu(lambda menu: self.assertFalse([a.text() for a in menu.actions() if "\t" in a.text()
                                                         and a.parent() is menu]))

    def test_menu_and_text_submenu_stay_on_screen_at_the_bottom_edge(self):
        view = self.view
        available = view.screen().availableGeometry()
        self.window.resize(available.width(), 500)
        self.window.move(available.left(), available.bottom() - 500 + 1)
        self.settle()
        view.setCurrentIndex(view.model().index(4, 1))  # Last row; the click lands below it, at the bottom edge.
        point = QPoint(view.columnViewportPosition(1) + 5, view.viewport().height() - 3)
        self.assertGreater(view.viewport().mapToGlobal(point).y(), available.bottom() - 80)  # above the status bar
        checked = {}

        def inspect(menu):
            self.assertTrue(available.contains(menu.geometry()), (menu.geometry(), available))
            last = [action for action in menu.actions() if not action.isSeparator()][-1]
            self.assertTrue(last.isEnabled())
            self.assertTrue(menu.rect().contains(menu.actionGeometry(last)))
            menu.setActiveAction(last)
            QTest.keyClick(menu, Qt.Key.Key_Right)
            QTest.qWait(50)
            submenu = last.menu()
            self.assertTrue(submenu.isVisible())
            self.assertTrue(available.contains(submenu.geometry()), (submenu.geometry(), available))
            final = [action for action in submenu.actions() if not action.isSeparator()][-1]
            self.assertTrue(submenu.rect().contains(submenu.actionGeometry(final)))
            checked["ok"] = True
            submenu.close()

        self.popup(lambda: view._context_menu(point), inspect)
        self.assertTrue(checked)

    def test_windows_popup_uses_work_area_including_on_a_secondary_screen(self):
        menu = QMenu(self.view)
        self.addCleanup(menu.deleteLater)
        menu.addAction("Copy")
        sub = menu.addMenu("Text")
        sub.addAction("Bold")
        # A screen to the left of the primary display, with a bottom taskbar.
        available = QRect(-1920, 0, 1920, 1032)
        fit_to_screen(menu, available)
        for popup in (menu, sub):
            popup.setGeometry(-225, 585, 274, 495)
            QApplication.sendEvent(popup, QEvent(QEvent.Type.Show))
            self.assertTrue(available.contains(popup.geometry()), popup.geometry())
            self.assertEqual(popup.geometry().bottom(), available.bottom())
            inside = QRect(-750, 145, 300, 225)
            popup.setGeometry(inside)
            QApplication.sendEvent(popup, QEvent(QEvent.Type.Show))
            self.assertEqual(popup.geometry(), inside)

    def test_a_short_free_area_makes_the_menu_scroll_without_new_colours(self):
        menu = QMenu(self.view)
        self.addCleanup(menu.deleteLater)
        for number in range(30):
            menu.addAction(f"Command {number}")
        submenu = menu.addMenu("Text")
        for number in range(30):
            submenu.addAction(f"Text {number}")
        taskbar = QRect(0, 0, 1024, 300)  # 1024 × 768 at 150 %: about 300 free pixels above a tall taskbar
        fit_to_screen(menu, taskbar)
        for target in (menu, submenu):
            self.assertEqual(target.styleSheet(), "QMenu { menu-scrollable: 1; }")
            self.assertLessEqual(target.maximumHeight(), taskbar.height())
            self.assertNotIn("#", target.styleSheet())
        short = QMenu(self.view)
        self.addCleanup(short.deleteLater)
        short.addAction("One")
        fit_to_screen(short, taskbar)
        self.assertEqual(short.styleSheet(), "")

    def test_disabled_commands_stay_readable_in_both_themes(self):
        style = QApplication.style()
        self.assertFalse(style.styleHint(QStyle.StyleHint.SH_Menu_AllowActiveAndDisabled))
        for tokens in (theme.LIGHT, theme.DARK):
            light, dark = sorted((luminance(tokens["menu_disabled"]), luminance(tokens["panel"])), reverse=True)
            self.assertGreaterEqual((light + 0.05) / (dark + 0.05), 3.0)


class MenuBehaviourTests(GridMenuCase):
    def snapshot(self):
        view = self.view
        return (self.window.project.tables[self.window.selected[1]].raw.copy(deep=True), view.box(),
                (view.currentIndex().row(), view.currentIndex().column()), len(self.window.project.history.changes))

    def assert_same(self, before, after):
        self.assertTrue(before[0].equals(after[0]))
        self.assertEqual(before[1:], after[1:])

    def test_escape_keeps_data_selection_and_history(self):
        self.view.select_block(1, 1, 2, 2, current_row=1, current_col=1)
        self.settle()
        before = self.snapshot()
        self.cell_menu(2, 2, act=lambda menu: QTest.keyClick(menu, Qt.Key.Key_Escape))  # inside the block
        self.assert_same(before, self.snapshot())
        self.cell_menu(4, 0, act=lambda menu: QTest.keyClick(menu, Qt.Key.Key_Escape))  # outside: the cell moves
        after = self.snapshot()
        self.assertTrue(before[0].equals(after[0]))
        self.assertEqual((after[1], after[2], after[3]), ((4, 0, 4, 0), (4, 0), before[3]))

    def test_one_command_is_one_undoable_step_restored_exactly(self):
        original = self.window.project.tables["Misure"].raw.copy(deep=True)
        self.view.select_block(1, 1, 2, 2, current_row=1, current_col=1)
        self.settle()
        changes = len(self.window.project.history.changes)
        self.cell_menu(2, 2, act=lambda menu: self.action(menu, tr("command.clear_selected_cells")).trigger())
        self.settle()
        raw = self.window.project.tables["Misure"].raw
        self.assertEqual(len(self.window.project.history.changes), changes + 1)
        self.assertTrue(raw.iloc[1:3, 1:3].isna().all().all())
        self.assertEqual(raw.iloc[0, 1], 1.0)
        self.window.undo()
        self.settle()
        self.assertTrue(original.equals(self.window.project.tables["Misure"].raw))
        self.assertEqual(self.window.project.tables["Misure"].raw.iloc[1, 2], 2.033333333333333)

    def test_first_and_last_rows_follow_the_bar(self):
        up, down = (self.window.actions[key].text() for key in ("move_rows_up", "move_rows_down"))
        first = dict(MenuLayoutTests.row_menu(self, 0)["entries"])
        self.assertEqual((first[up], first[down]), (False, True))
        last = dict(MenuLayoutTests.row_menu(self, 4)["entries"])
        self.assertEqual((last[up], last[down]), (True, False))
        self.assertTrue(dict(self.cell_menu(4, 1)["entries"])[self.window.actions["delete_rows"].text()])

    def test_filtered_rows_clear_only_the_visible_cells(self):
        dataset = self.window.project.tables["Misure"]
        ids = current_ids(dataset.raw, ())
        self.window.row_filter.apply_filter(RowFilter(MODE_ALL, (FilterCondition(ids["X"], "X", NUM_GE, (3.0,)),)))
        self.settle()
        self.assertTrue(self.view.isRowHidden(1))
        self.view.select_block(0, 2, 4, 2, current_row=0, current_col=2)
        self.settle()
        heading = dict(MenuLayoutTests.heading_menu(self)["entries"])
        self.assertTrue(heading[self.window.actions["clear_row_filter"].text()])
        self.cell_menu(3, 2, act=lambda menu: self.action(menu, tr("command.clear_selected_cells")).trigger())
        self.settle()
        y = dataset.raw["Y"].tolist()
        self.assertEqual(y[:2], [1.125, 2.033333333333333])  # hidden rows untouched
        self.assertTrue(pd.isna(y[2:]).all())

    def test_fixed_panes_open_the_grid_menu_on_the_clicked_cell(self):
        view = self.view

        def answer():
            dialog = next(widget for widget in QApplication.topLevelWidgets()
                          if isinstance(widget, FreezeDialog) and widget.isVisible())
            dialog.rows.setValue(1)
            dialog.columns.setValue(1)
            QTest.keyClick(dialog.rows, Qt.Key.Key_Return)

        view.setCurrentIndex(view.model().index(1, 1))
        QTimer.singleShot(0, answer)
        self.window.actions["freeze_panes"].trigger()  # View → Freeze rows and columns…, as a person does it
        self.settle()
        corner = view.frozen_panes.pane_for(view.model().index(0, 0))
        self.assertIsNotNone(corner)
        view.setCurrentIndex(view.model().index(3, 2))
        point = corner.visualRect(view.model().index(0, 0)).center()
        seen = self.popup(lambda: corner._context_menu(point),
                          lambda menu: self.action(menu, tr("command.copy_cells")).trigger())
        self.assertIs(seen["menu"].parent(), view)
        self.assertEqual((view.currentIndex().row(), view.currentIndex().column()), (0, 0))
        self.assertEqual([text.rstrip("\r\n") for text in self.copied], ["A"])


if __name__ == "__main__":
    unittest.main()
