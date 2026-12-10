"""Renaming a sheet from the picker in the status bar: Esc discards, Enter and leaving the field confirm."""
import unittest
from unittest.mock import patch

from matplotlib.figure import Figure
import pandas as pd

from analisi.reporting import Result

try:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QKeySequence, QShortcut
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QLineEdit, QVBoxLayout, QWidget
except ImportError:
    QApplication = None

SHEETS = (("data", "Measurements"), ("result", 0), ("graph", 0))


def graph_result():
    figure = Figure(figsize=(4, 3))
    figure.add_subplot().plot([1, 2, 3], [2, 4, 6])
    return Result({"Report": pd.DataFrame({"Slope": [2.0]})}, figure)


@unittest.skipIf(QApplication is None, "PySide6 is not installed")
class PickerAlone(unittest.TestCase):
    """The reproduction of the report: Esc, then the focus moves elsewhere."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_escape_discards_the_name_even_after_the_focus_moves(self):
        from trama_qt.sheet_picker import SheetNameTarget, SheetPicker

        frame = QWidget()
        self.addCleanup(frame.close)
        layout = QVBoxLayout(frame)
        picker = SheetPicker()
        picker.addItem("Misure")
        picker.set_context(SheetNameTarget("test", ("data", "source"), "Misure"))
        elsewhere = QLineEdit()
        layout.addWidget(picker)
        layout.addWidget(elsewhere)
        renames, shortcuts = [], []
        picker.renameRequested.connect(lambda *args: renames.append(args))
        # A window shortcut on Esc must not take the key away from the open field.
        shortcut = QShortcut(QKeySequence(Qt.Key.Key_Escape), frame)
        shortcut.activated.connect(lambda: shortcuts.append(True))
        frame.show()
        frame.activateWindow()
        QTest.qWaitForWindowActive(frame)
        self.app.processEvents()
        QTest.mouseClick(picker, Qt.MouseButton.LeftButton, pos=picker._field_rect().center())
        picker.editor.selectAll()
        QTest.keyClicks(picker.editor, "Va annullato")
        QTest.keyClick(picker.editor, Qt.Key.Key_Escape)
        self.assertTrue(picker.editor.isHidden())
        self.assertEqual(shortcuts, [])
        self.assertIs(QApplication.focusWidget(), picker)
        elsewhere.setFocus()
        self.app.processEvents()
        self.assertEqual(renames, [])
        # The next edit starts from the saved name, not from the discarded text.
        QTest.mouseClick(picker, Qt.MouseButton.LeftButton, pos=picker._field_rect().center())
        self.assertEqual(picker.editor.text(), "Misure")
        QTest.keyClick(picker.editor, Qt.Key.Key_Escape)
        self.assertEqual(renames, [])


@unittest.skipIf(QApplication is None, "PySide6 is not installed")
class PickerInTheWindow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from trama_qt.window import MainWindow

        self.window = w = MainWindow()
        self.addCleanup(self.close_window)
        w.project.add_tables({"Measurements": pd.DataFrame({"X": [1., 2., 3.], "Y": [2., 4., 6.]}),
                              "Other": pd.DataFrame({"X": [1., 2., 3.]})})
        run = w.project.candidate("Measurements", "Linear regression", {})
        w.project.add_result(run, graph_result())
        w.show_sheet("data", "Measurements")
        w.show()
        w.activateWindow()
        QTest.qWaitForWindowActive(w)
        self.errors = []
        w.error = lambda error: self.errors.append(str(error))
        self.app.processEvents()

    def close_window(self):
        for session in self.window.sessions:
            session.project.dirty = False
        self.window.close()
        self.app.processEvents()

    def titles(self):
        p = self.window.project
        return {ref: p.sheet_title(self.current(ref)) for ref in SHEETS}

    def current(self, ref):
        """The data sheet is addressed by its title, which a rename changes."""
        if ref[0] == "data":
            return ("data", next(title for title in self.window.project.tables if title != "Other"))
        return ref

    def begin(self, ref, text):
        w = self.window
        w.show_sheet(*self.current(ref))
        self.app.processEvents()
        picker = w.sheet_picker
        QTest.mouseClick(picker, Qt.MouseButton.LeftButton, pos=picker._field_rect().center())
        self.assertTrue(picker.editor.isVisible())
        picker.editor.selectAll()
        QTest.keyClicks(picker.editor, text)
        return picker

    def click_navigator(self, title):
        w = self.window
        item = next(item for item in w.navigator.findItems(title, Qt.MatchFlag.MatchRecursive)
                    if item.data(0, Qt.ItemDataRole.UserRole))
        w.navigator.scrollToItem(item)
        QTest.mouseClick(w.navigator.viewport(), Qt.MouseButton.LeftButton,
                         pos=w.navigator.visualItemRect(item).center())
        self.app.processEvents()

    def test_escape_keeps_every_sheet_name_and_the_undo_history(self):
        w = self.window
        before = self.titles()
        undo = w.actions["undo"].isEnabled(), w.actions["undo"].text()
        for ref in SHEETS:
            with self.subTest(sheet=ref[0]):
                picker = self.begin(ref, "Va annullato")
                QTest.keyClick(picker.editor, Qt.Key.Key_Escape)
                self.assertFalse(picker.editor.isVisible())
                self.assertIs(QApplication.focusWidget(), picker)
                self.click_navigator("Other")
                self.assertEqual(w.selected, ("data", "Other"))
                self.assertEqual(self.titles(), before)
                self.assertEqual((w.actions["undo"].isEnabled(), w.actions["undo"].text()), undo)
        self.assertEqual(self.errors, [])

    def test_enter_renames_once_with_undo_and_redo(self):
        w = self.window
        for ref in SHEETS:
            with self.subTest(sheet=ref[0]):
                before = w.project.sheet_title(self.current(ref))
                undo = w.actions["undo"].isEnabled(), w.actions["undo"].text()
                name = f"Confirmed {ref[0]}"
                picker = self.begin(ref, name)
                QTest.keyClick(picker.editor, Qt.Key.Key_Return)
                self.assertFalse(picker.editor.isVisible())
                self.assertEqual(w.project.sheet_title(self.current(ref)), name)
                self.assertEqual(picker.currentText(), name)
                if ref[0] == "data":
                    # A data sheet rename is not an undo step (as from Sheet → Rename): the history is unchanged.
                    self.assertEqual((w.actions["undo"].isEnabled(), w.actions["undo"].text()), undo)
                    continue
                w.actions["undo"].trigger()
                self.assertEqual(w.project.sheet_title(ref), before)
                self.assertEqual(picker.currentText(), before)
                w.actions["redo"].trigger()
                self.assertEqual(w.project.sheet_title(ref), name)
                self.assertEqual(picker.currentText(), name)
        self.assertEqual(self.errors, [])

    def test_leaving_for_the_navigator_renames_the_edited_sheet_only(self):
        w = self.window
        for ref in SHEETS:
            with self.subTest(sheet=ref[0]):
                before = self.titles()
                name = f"Left {ref[0]}"
                self.begin(ref, name)
                self.click_navigator("Other")
                self.assertEqual(w.selected, ("data", "Other"))
                self.assertFalse(w.sheet_picker.editor.isVisible())
                self.assertEqual(set(w.project.tables), {name if ref[0] == "data" else before[SHEETS[0]], "Other"})
                after = self.titles()
                self.assertEqual(after[ref], name)
                # The other run sheet keeps its own name (a data rename only renews generated run names).
                for other in SHEETS[1:]:
                    if other != ref and ref[0] != "data":
                        self.assertEqual(after[other], before[other])
        self.assertEqual(self.errors, [])

    def test_a_name_in_use_and_a_sheet_change_never_rename_another_sheet(self):
        w = self.window
        before = self.titles()
        picker = self.begin(SHEETS[0], "Other")
        QTest.keyClick(picker.editor, Qt.Key.Key_Return)
        self.assertEqual(len(self.errors), 1)
        self.assertEqual(self.titles(), before)
        self.assertEqual(set(w.project.tables), {"Measurements", "Other"})
        self.assertEqual(picker.currentText(), "Measurements")
        # Result and graph names may repeat: only the edited sheet takes the name.
        for ref in SHEETS[1:]:
            picker = self.begin(ref, "Other")
            QTest.keyClick(picker.editor, Qt.Key.Key_Return)
            self.assertEqual(w.project.sheet_title(ref), "Other")
        self.assertEqual(set(w.project.tables), {"Measurements", "Other"})
        self.assertEqual(len(self.errors), 1)
        # A sheet change while the name is still being typed discards it: the destination keeps its name.
        for ref in SHEETS:
            with self.subTest(sheet=ref[0]):
                snapshot = self.titles()
                self.begin(ref, "Unconfirmed")
                w.show_sheet("data", "Other")
                self.app.processEvents()
                self.assertEqual(self.titles(), snapshot)
                self.assertEqual(set(w.project.tables), {"Measurements", "Other"})
                self.assertFalse(w.sheet_picker.editor.isVisible())

    def test_a_project_tab_change_never_renames_the_other_project(self):
        w = self.window
        tabs = w.project_tabs
        first = w.project
        w.new_project()
        second = w.project
        second.add_tables({"Second": pd.DataFrame({"A": [1.0]})})
        w.show_sheet("data", "Second")
        self.app.processEvents()
        for source, target, index in ((first, second, 1), (second, first, 0)):
            with self.subTest(source=index):
                QTest.mouseClick(tabs, Qt.MouseButton.LeftButton, pos=tabs.tabRect(1 - index).center())
                self.app.processEvents()
                self.assertIs(w.project, source)
                tables = set(target.tables)
                ref = ("data", next(iter(source.tables)))
                w.show_sheet(*ref)
                self.app.processEvents()
                picker = w.sheet_picker
                QTest.mouseClick(picker, Qt.MouseButton.LeftButton, pos=picker._field_rect().center())
                picker.editor.selectAll()
                QTest.keyClicks(picker.editor, "Unconfirmed")
                QTest.mouseClick(tabs, Qt.MouseButton.LeftButton, pos=tabs.tabRect(index).center())
                self.app.processEvents()
                self.assertIs(w.project, target)
                self.assertEqual(set(target.tables), tables)
                self.assertFalse(picker.editor.isVisible())
        self.assertEqual(self.errors, [])

if __name__ == "__main__":
    unittest.main()
