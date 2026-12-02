import os
import unittest

import pandas as pd
from PySide6.QtWidgets import QApplication

from analisi.category_graphs import (
    BARS, RIGHT_SIDE, RIGHT_TICK_FIELDS, SERIES_SIDE, SHOW_RIGHT_TITLE, SHOW_UNUSED_LEFT_AXIS, category_graph,
)
from analisi.i18n import active_language, set_language, tr
from trama_qt.graph_format import GraphFormatDialog

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class GroupedRightAxisDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def dialog(self, style=None):
        frame = pd.DataFrame({"Visit": ["V1", "V2"], "A": [2., 3.], "B": [100., 200.]})
        options = {"Variables": ["A", "B"], "Row titles": "Visit", "Graph style": BARS}
        result = category_graph(frame, options, grouped=True)
        dialog = GraphFormatDialog(None, result.figure.axes[0], style or {},
                                   grouped={"frame": frame, "options": options})
        self.addCleanup(dialog.deleteLater)
        self.addCleanup(dialog.close)
        return dialog, options

    def test_right_axis_settings_enable_for_the_selected_series(self):
        self.addCleanup(set_language, active_language())
        set_language("it")
        dialog, options = self.dialog()
        self.assertFalse(dialog.right["title"].isEnabled())
        dialog.selector.setCurrentIndex(1)
        self.assertEqual(dialog.grouped_side.accessibleName(), tr("grouped.series.axis"))
        dialog.grouped_side.set(RIGHT_SIDE)
        self.assertEqual(dialog.grouped_side.currentText(), "Destra")
        self.assertTrue(dialog.right["title"].isEnabled())
        dialog.right["min"].setText("0")
        self.assertFalse(dialog.preview())
        self.assertIs(dialog.tabs.currentWidget(), dialog.axes_page)
        dialog.right["max"].setText("220,5")
        dialog.right["title"].setText("Mass")
        dialog.right["step"].setText("50")
        dialog.right["start"].setText("10")
        self.assertTrue(dialog.preview())
        self.assertEqual(dialog.preview_canvas.figure.axes[1].get_yticks().tolist(), [10., 60., 110., 160., 210.])
        self.assertNotIn(SERIES_SIDE, options)
        self.assertEqual(dialog.preview_canvas.figure.axes[1].get_ylim(), (0., 220.5))
        dialog.accept()
        self.assertEqual(dialog.grouped_update[SERIES_SIDE], {"B": RIGHT_SIDE})
        self.assertEqual(dialog.grouped_update["Right title"], "Mass")

    def test_right_axis_controls_keep_a_hidden_title_and_the_unused_left_axis(self):
        dialog, options = self.dialog()
        for index in range(2):
            dialog.selector.setCurrentIndex(index)
            dialog.grouped_side.set(RIGHT_SIDE)
        dialog.right["title"].setText("Mass")
        dialog.right["show_title"].setChecked(False)
        self.assertFalse(dialog.right["title"].isEnabled())
        dialog.right["unused_left"].setChecked(True)
        dialog.right["step"].setText("25")
        dialog.right["scale"].set("Log")
        self.assertFalse(dialog.right["step"].isEnabled())
        self.assertTrue(dialog.preview())
        self.assertEqual(dialog.preview_canvas.figure.axes[1].get_yscale(), "log")
        dialog.right["scale"].set("Linear")
        self.assertTrue(dialog.right["step"].isEnabled())
        self.assertTrue(dialog.preview())
        left, right = dialog.preview_canvas.figure.axes
        self.assertTrue(left.yaxis.get_visible())
        self.assertEqual(right.get_ylabel(), "")
        self.assertNotIn(SHOW_RIGHT_TITLE, options)
        dialog.accept()
        self.assertEqual(dialog.grouped_update["Right title"], "Mass")
        self.assertIs(dialog.grouped_update[SHOW_RIGHT_TITLE], False)
        self.assertIs(dialog.grouped_update[SHOW_UNUSED_LEFT_AXIS], True)
        self.assertEqual(dialog.grouped_update[RIGHT_TICK_FIELDS["step"]], 25.)

    def test_an_existing_linked_right_axis_blocks_an_independent_right_axis(self):
        dialog, _ = self.dialog({"linked_axes": {"y": {"multiplier": 2., "offset": 0., "label": "Converted"}}})
        dialog.selector.setCurrentIndex(1)
        dialog.grouped_side.set(RIGHT_SIDE)
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertIn("independent right Y axis", dialog.banner.text())
