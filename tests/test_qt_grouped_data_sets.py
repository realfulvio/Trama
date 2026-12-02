"""The grouped data-set tab keeps series identities across preview, cancel and apply."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import pandas as pd
from PySide6.QtCore import Qt
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QApplication

from analisi.category_graphs import BARS, GROUPED_SERIES_ORDER, category_graph
from analisi.i18n import active_language, set_language
from trama_qt.graph_format import GraphFormatDialog
from trama_qt.grouped_data_sets import GroupedDataSets
from trama_qt.project import Project, Run

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class GroupedDataSetOrderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.project = Project()
        frame = pd.DataFrame({"A": [2, 4], "B": [4, 8], "C": [8, 16]})
        self.project.add_tables({"Groups": frame})
        self.project.tables["Groups"].table_format = "grouped"
        self.options = {"Variables": list(frame.columns), "Graph style": BARS}
        result = category_graph(frame, self.options, grouped=True)
        self.project.add_result(Run("Grouped graph", "Groups", self.options, result=result), result)

    def open_editor(self):
        run = self.project.runs[0]
        dialog = GraphFormatDialog(None, run.result.figure.axes[0], run.style or {},
                                   grouped=self.project.grouped_format_inputs(run))
        self.addCleanup(dialog.deleteLater)
        self.addCleanup(dialog.close)
        panel = dialog.findChild(GroupedDataSets)
        dialog.tabs.setCurrentWidget(panel)
        return dialog, panel

    def apply(self, dialog):
        dialog.accept()
        self.assertIsNotNone(dialog.result)
        self.project.apply_format(self.project.runs[0], dialog.result,
                                  grouped_update=dialog.grouped_update, grouped_result=dialog.grouped_result)

    def test_move_buttons_preview_and_cancel(self):
        dialog, page = self.open_editor()
        self.assertTrue(page.isAncestorOf(dialog.preview_canvas))
        self.assertEqual(list(page.buttons), ["top", "up", "reverse", "down", "bottom"])
        self.assertFalse(page.buttons["top"].isEnabled())
        for button, expected in (("down", "BAC"), ("bottom", "BCA"), ("up", "BAC"),
                                 ("top", "ABC"), ("reverse", "CBA")):
            page.buttons[button].click()
            self.assertEqual(dialog.grouped_order, list(expected))
            self.assertEqual(dialog.preview_canvas.figure.axes[0]._tramastat_grouped["series_order"], list(expected))
            self.assertEqual(page.list.currentItem().text(), "A")
            self.assertEqual(dialog.series[dialog.selector.currentIndex()].name, "A")
        self.assertFalse(page.buttons["down"].isEnabled())
        dialog.reject()
        self.assertNotIn(GROUPED_SERIES_ORDER, self.project.runs[0].options)

    def test_order_mnemonics_from_the_list_in_both_languages(self):
        self.addCleanup(set_language, active_language())
        for language, letters in (("en", "DBUTR"), ("it", "GFSCI")):
            with self.subTest(language=language):
                set_language(language)
                dialog, page = self.open_editor()
                dialog.show()
                dialog.activateWindow()
                page.list.setFocus()
                self.assertTrue(QTest.qWaitForWindowActive(dialog))
                steps = (("down", "BAC"), ("bottom", "BCA"), ("up", "BAC"), ("top", "ABC"), ("reverse", "CBA"))
                for letter, (command, expected) in zip(letters, steps):
                    clicked = QSignalSpy(page.buttons[command].clicked)
                    key = getattr(Qt.Key, "Key_" + letter)
                    QTest.keyClick(page.list, key, Qt.KeyboardModifier.AltModifier)
                    self.assertTrue(clicked.count() or clicked.wait(1000), f"Alt+{letter} should move the series")
                    self.assertEqual(dialog.grouped_order, list(expected))
                    self.assertEqual(page.list.currentItem().text(), "A")
                dialog.reject()
                self.assertNotIn(GROUPED_SERIES_ORDER, self.project.runs[0].options)

    def test_visibility_undo_reopen_and_restore_original_order(self):
        dialog, page = self.open_editor()
        page.list.setCurrentRow(1)
        page.buttons["top"].click()
        item = page.list.currentItem()
        self.assertEqual(item.text(), "B")
        item.setCheckState(Qt.CheckState.Unchecked)
        self.apply(dialog)
        run = self.project.runs[0]
        self.assertEqual(run.options[GROUPED_SERIES_ORDER], ["B", "A", "C"])
        self.assertIs(run.style["series"]["grouped:1:B"]["visible"], False)
        self.project.undo()
        self.assertNotIn(GROUPED_SERIES_ORDER, self.project.runs[0].options)
        self.project.undo(redo=True)
        with TemporaryDirectory() as tmp:
            file = Path(tmp) / "Order.alab"
            self.project.save(file)
            reopened = Project()
            reopened.load(file)
            self.project = reopened
            run = reopened.runs[0]
            self.assertEqual(run.options[GROUPED_SERIES_ORDER], ["B", "A", "C"])
            self.assertIs(run.style["series"]["grouped:1:B"]["visible"], False)
            if run.result is None:
                run.result = category_graph(reopened.input_frame(run), run.options, grouped=True)
            dialog, page = self.open_editor()
            self.assertEqual(page.list.item(0).text(), "B")
            self.assertEqual(page.list.item(0).checkState(), Qt.CheckState.Unchecked)
            page.list.setCurrentRow(0)
            page.buttons["down"].click()
            self.apply(dialog)
            self.assertNotIn(GROUPED_SERIES_ORDER, run.options)
