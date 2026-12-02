import os
import unittest
from unittest.mock import patch

import pandas as pd
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from analisi.category_graphs import (BARS, GAP_BEFORE, GROUPED_BAR_SPACING, GROUPED_GRAPH, NEW_BLOCK,
                                     OVERLAY_SHORTER, RIGHT_SIDE, SERIES_PLACEMENT, SERIES_SIDE, STACK_BY_AXIS, SYMBOLS, category_graph)
from analisi.i18n import active_language, set_language, tr
from trama_qt.analysis_dialog import AnalysisDialog
from trama_qt.graph_format import GraphFormatDialog

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class GroupedBarSpacingDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def dialog(self, spacing=None):
        frame = pd.DataFrame({"Visit": ["First", "Second"], "A": [1., 2.], "B": [3., 4.]})
        options = {"Variables": ["A", "B"], "Row titles": "Visit", "Graph style": BARS}
        if spacing:
            options[GROUPED_BAR_SPACING] = spacing
        result = category_graph(frame, options, grouped=True)
        dialog = GraphFormatDialog(None, result.figure.axes[0], {}, grouped={"frame": frame, "options": options})
        self.addCleanup(dialog.deleteLater)
        self.addCleanup(dialog.close)
        return dialog, options

    def test_localized_controls_and_shared_preview(self):
        current = active_language()
        self.addCleanup(set_language, current)
        for language, caption in (("en", "Bar arrangement"), ("it", "Disposizione barre")):
            with self.subTest(language=language):
                set_language(language)
                dialog, options = self.dialog()
                dialog.tabs.setCurrentIndex(dialog.spacing_tab)
                self.assertEqual(dialog.tabs.tabText(dialog.spacing_tab), caption)
                field = dialog.spacing_controls["adjacent"]
                self.assertEqual(field.accessibleName(), tr("grouped.spacing.adjacent"))
                self.assertFalse(field.isEnabled())
                spacing_tab = dialog.tabs.currentWidget()
                self.assertTrue(spacing_tab.isAncestorOf(dialog.preview_canvas))
                dialog.spacing_enabled.setChecked(True)
                self.assertTrue(field.isEnabled())
                field.setValue(200.)
                self.assertTrue(dialog.preview())
                self.assertNotIn(GROUPED_BAR_SPACING, options)
                limits = dialog.preview_canvas.figure.axes[0].get_xlim()
                self.assertAlmostEqual(limits[1], 11.45)
                dialog.tabs.setCurrentWidget(dialog.appearance_page)
                self.assertTrue(dialog.tabs.currentWidget().isAncestorOf(dialog.preview_canvas))
                dialog.accept()
                self.assertEqual(QDialog.result(dialog), QDialog.DialogCode.Accepted)
                self.assertEqual(dialog.grouped_update[GROUPED_BAR_SPACING]["adjacent"], 200.)

    def test_disabling_custom_spacing_restores_automatic_geometry(self):
        dialog, options = self.dialog({"adjacent": 0., "groups": 0., "empty": 0., "leading": 0., "trailing": 0.})
        dialog.spacing_enabled.setChecked(False)
        dialog.accept()
        self.assertNotIn(GROUPED_BAR_SPACING, dialog.grouped_update)
        self.assertIn(GROUPED_BAR_SPACING, options)

    def test_per_series_placement_previews_separate_blocks(self):
        current = active_language()
        self.addCleanup(set_language, current)
        for language in ("en", "it"):
            with self.subTest(language=language):
                set_language(language)
                dialog, options = self.dialog()
                dialog.tabs.setCurrentWidget(dialog.appearance_page)
                dialog.selector.setCurrentIndex(1)
                field = dialog.grouped_place
                field.set(OVERLAY_SHORTER)
                self.assertEqual(field.currentText(), tr("grouped.placement.overlay_shorter"))
                field.set(NEW_BLOCK)
                self.assertEqual(field.currentText(), tr("grouped.placement.block"))
                self.assertTrue(dialog.preview())
                labels = dialog.preview_canvas.figure.axes[0].get_xticklabels()
                self.assertEqual([label.get_text() for label in labels], ["First", "Second"] * 2)
                self.assertNotIn(SERIES_PLACEMENT, options)
                dialog.accept()
                self.assertEqual(QDialog.result(dialog), QDialog.DialogCode.Accepted)
                self.assertEqual(dialog.grouped_update[SERIES_PLACEMENT], {"B": NEW_BLOCK})

    def test_stack_placement_tracks_the_axis_selected_in_the_dialog(self):
        current = active_language()
        self.addCleanup(set_language, current)
        for language in ("it", "en"):
            with self.subTest(language=language):
                set_language(language)
                dialog, _ = self.dialog()
                dialog.selector.setCurrentIndex(1)
                dialog.grouped_place.set(STACK_BY_AXIS)
                self.assertEqual(dialog.grouped_place.currentText(), tr("grouped.placement.stack_by_axis"))
                self.assertTrue(dialog.preview())
                bars = dialog.preview_canvas.figure.axes[0]._tramastat_grouped["handles"]
                self.assertEqual([p.get_y() for p in bars["B"].patches], [1., 2.])
                dialog.grouped_side.set(RIGHT_SIDE)
                self.assertTrue(dialog.preview())
                left, right = dialog.preview_canvas.figure.axes
                bars = left._tramastat_grouped["handles"]["B"].patches
                self.assertEqual([p.get_y() for p in bars], [0., 0.])
                self.assertIs(bars[0].axes, right)
                dialog.accept()
                self.assertEqual(dialog.grouped_update[SERIES_SIDE], {"B": RIGHT_SIDE})
                self.assertEqual(dialog.grouped_update[SERIES_PLACEMENT], {"B": STACK_BY_AXIS})

    def test_format_preview_paints_the_first_series_in_front_on_either_axis(self):
        frame = pd.DataFrame({"A": [8.], "B": [70.]})
        options = {"Variables": ["A", "B"], "Graph style": BARS, "Grouped series order": ["B", "A"],
                   "Series side": {"B": "Right"}, "Right minimum": 0., "Right maximum": 100.,
                   SERIES_PLACEMENT: {"A": OVERLAY_SHORTER}}
        figure = category_graph(frame, options, grouped=True).figure
        dialog = GraphFormatDialog(None, figure.axes[0], {}, grouped={"frame": frame, "options": options})
        self.addCleanup(dialog.deleteLater)
        self.addCleanup(dialog.close)
        self.assertTrue(dialog.preview())
        canvas = dialog.preview_canvas
        axes, right = canvas.figure.axes
        axes.set_ylim(0., 10.)
        handles = axes._tramastat_grouped["handles"]
        handles["A"].patches[0].set_facecolor("red")
        handles["B"].patches[0].set_facecolor("blue")
        canvas.draw()
        x, y = axes.transAxes.transform((.53, .4))
        image = canvas.buffer_rgba()
        self.assertEqual(list(image[image.shape[0] - 1 - int(y), int(x), k] for k in range(3)), [0, 0, 255])
        self.assertIs(handles["B"].patches[0].axes, right)

    def test_change_drawing_confirms_removing_bar_only_placements(self):
        frame = pd.DataFrame({"A": [1., 2.], "B": [2., 3.], "C": [3., 4.], "D": [4., 5.]})
        placement = {"B": OVERLAY_SHORTER, "C": NEW_BLOCK, "D": GAP_BEFORE}
        options = {"Variables": list(frame.columns), "Graph style": BARS, SERIES_PLACEMENT: placement}
        dialog = AnalysisDialog(None, frame, current=(GROUPED_GRAPH, options))
        self.addCleanup(dialog.deleteLater)
        field = dialog.controls["Graph style"][1]
        field.setCurrentIndex(field.findData(SYMBOLS))
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No) as confirm:
            dialog.accept()
            confirm.assert_called_once()
            self.assertIsNone(dialog.result)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes) as confirm:
            dialog.accept()
            confirm.assert_called_once()
            self.assertEqual(dialog.result[1][SERIES_PLACEMENT], {"D": GAP_BEFORE})
