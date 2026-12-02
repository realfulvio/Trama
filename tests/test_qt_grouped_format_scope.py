"""Global grouped edits apply only the requested attributes to selected series."""
import os
import unittest

import pandas as pd
from PySide6.QtCore import QSize, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QToolButton

from analisi.category_graphs import BARS, category_graph
from analisi.grouped_bar_style import BAR_APPEARANCE, apply_appearance, bar_appearance
from analisi.observation_labels import LABELS
from analisi.presentation import graph_series
from trama_qt.graph_format import GraphFormatDialog
from trama_qt.grouped_format_scope import SeriesScopeDialog

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class GroupedFormatScopeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        frame = pd.DataFrame({"Visit": ["Before", "After"],
                              **{f"{name} [{rep}]": [rep, rep + 3] for name in "ABCD" for rep in (1, 2)}})
        options = {"Variables": list(frame.columns[1:]), "Row titles": "Visit", "Graph style": BARS, "Interval": "SEM"}
        figure = category_graph(frame, options, grouped=True).figure
        self.styles = {f"grouped:1:{name}": {"interval_width": i + 1, "interval_caps": cap,
                                            BAR_APPEARANCE: {"width": i + 1, "fill": "#339966"}}
                       for i, (name, cap) in enumerate(zip("ABCD", (9, 4, 8, 17.76)))}
        self.dialog = GraphFormatDialog(None, figure.axes[0], {"series": self.styles},
                                       grouped={"frame": frame, "options": options})
        self.addCleanup(self.dialog.deleteLater)
        self.addCleanup(self.dialog.close)

    def test_select_even_and_choose_anchor_preset(self):
        d = self.dialog
        picker = SeriesScopeDialog(d, (0,))
        self.addCleanup(picker.deleteLater)
        for key, expected in (("all", (0, 1, 2, 3)), ("none", ()), ("first", (0, 1)), ("second", (2, 3)),
                              ("odd", (0, 2)), ("even", (1, 3))):
            picker.select(key)
            self.assertEqual(picker.selected(), expected)
            self.assertEqual(picker.ok.isEnabled(), bool(expected))
        d.set_series_scope(picker.selected())
        self.assertEqual(d.read_style()["series"], self.styles)
        d.series_fields["interval_dashed"].choose(1)
        values = d.read_style()["series"]
        for key, fields in self.styles.items():
            cap = 4 if key.endswith(("B", "D")) else fields["interval_caps"]
            self.assertEqual(values[key], {**fields, "interval_caps": cap})
        d.selector.setCurrentIndex(0)
        self.assertFalse(d.scope_indexes)
        d.series_fields["interval_width"].setText("7")
        self.assertEqual(d.read_style()["series"]["grouped:1:D"]["interval_width"], 4)

    def test_custom_length_and_bar_properties_remain_individual(self):
        d = self.dialog
        d.set_series_scope((0, 3))
        d.series_fields["interval_dashed"].choose(7)
        d.series_bar_fields.colors["fill"].setText("#111111")
        values = d.read_style()["series"]
        for key, fields in self.styles.items():
            expected = fields
            if key.endswith(("A", "D")):
                expected = {**fields, "interval_dashed": True,
                            BAR_APPEARANCE: {**fields[BAR_APPEARANCE], "fill": "#111111"}}
            self.assertEqual(values[key], expected)
        d.reject()
        self.assertIsNone(d.result)

    def test_each_selected_series_uses_its_own_saved_cap_presets(self):
        dialog = self.dialog
        dialog.grouped_cap_presets = {"B": [8.88, 17.76], "D": [6., 12.]}
        dialog.set_series_scope((1, 3))
        cap = dialog.series_fields["interval_dashed"]
        cap.choose(4)
        styles = dialog.read_style()["series"]
        self.assertEqual([styles[f"grouped:1:{k}"]["interval_caps"] for k in "ABCD"], [9, 8.88, 8, 6])
        self.assertTrue(all(styles[f"grouped:1:{k}"]["interval_dashed"] for k in "BD"))
        dialog.selector.setCurrentIndex(3)
        self.assertEqual(cap.currentIndex(), 4)
        cap.choose(2)
        self.assertEqual(dialog.read_style()["series"]["grouped:1:D"]["interval_caps"], 12.)

    def test_selection_swatches_match_plotted_color_and_opacity(self):
        preview_series = graph_series(self.dialog.preview_canvas.figure.axes[0])
        for series, rgba in zip(preview_series, ((1, 0, 0, 1), (0, 1, 0, 0.5))):
            for patch in series.artist.patches:
                patch.set_facecolor(rgba)
        picker = SeriesScopeDialog(self.dialog, (0,))
        self.addCleanup(picker.deleteLater)
        for i, rgba in enumerate(((255, 0, 0, 255), (0, 255, 0, 128))):
            icon = picker.series_list.item(i).icon().pixmap(16, 16)
            self.assertEqual(icon.toImage().pixelColor(8, 8).getRgb(), rgba)

    def test_pattern_and_border_stay_visible_for_the_current_preview(self):
        preview = graph_series(self.dialog.preview_canvas.figure.axes[0])
        apply_appearance(preview[0].artist.patches[0], {"fill": "#ffffff", "pattern": "checker",
                                                       "pattern_color": "#008800", "border": "#ff0000", "width": 2})
        picker = SeriesScopeDialog(self.dialog, (0,))
        self.addCleanup(picker.deleteLater)
        for scale in (1., 1.5):
            icon = picker.series_list.item(0).icon().pixmap(QSize(36, 14), scale)
            self.assertEqual(icon.devicePixelRatio(), scale)
            image = icon.toImage()
            self.assertEqual(image.size(), QSize(36, 14) * scale)
            colors = {image.pixelColor(x, y).name() for x in range(image.width()) for y in range(image.height())}
            self.assertTrue({"#ff0000", "#008800", "#ffffff"} <= colors)

    def test_first_observation_override_does_not_replace_the_series_swatch(self):
        figure = self.dialog.preview_canvas.figure
        first = graph_series(figure.axes[0])[0].artist.patches[0]
        apply_appearance(first, {"fill": "#008800"})
        figure._tramastat_individual_bar_defaults = [(first, bar_appearance(first))]
        apply_appearance(first, {"fill": "#ff0000"})
        picker = SeriesScopeDialog(self.dialog, (0,))
        self.addCleanup(picker.deleteLater)
        image = picker.series_list.item(0).icon().pixmap(36, 14).toImage()
        self.assertEqual(image.pixelColor(18, 7).name(), "#008800")
        self.assertEqual(first.get_facecolor(), (1., 0., 0., 1.))

    def test_selection_commands_above_the_list_and_keyboard_confirmation(self):
        picker = SeriesScopeDialog(self.dialog, (1,))
        self.addCleanup(picker.deleteLater)
        picker.show()
        self.app.processEvents()
        buttons = [picker.findChild(QToolButton, "scope_" + key)
                   for key in ("all", "none", "even", "odd", "first", "second")]
        self.assertTrue(all(b.geometry().bottom() < picker.series_list.y() for b in buttons))
        self.assertTrue(all(left.x() < right.x() for left, right in zip(buttons, buttons[1:])))
        self.assertEqual(picker.series_list.currentRow(), 1)
        buttons[2].click()
        QTest.keyClick(picker.series_list, Qt.Key.Key_Return)
        self.assertEqual(picker.result(), picker.DialogCode.Accepted)
        self.assertEqual(picker.selected(), (1, 3))

    def test_row_labels_follow_selected_series(self):
        d = self.dialog
        d.set_series_scope((1, 3))
        d.grouped_row_labels.setChecked(True)
        d.grouped_row_label_limit.setText("1")
        d.accept()
        self.assertEqual([(r["series"], r["limit"]) for r in d.result[LABELS]],
                         [("grouped:1:B", 1), ("grouped:1:D", 1)])
