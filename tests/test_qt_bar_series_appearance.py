import os
import unittest

from matplotlib.colors import to_rgba
import pandas as pd
from PySide6.QtWidgets import QApplication, QPushButton

from analisi.category_graphs import BARS, SYMBOLS, category_graph
from analisi.data import Dataset
from analisi.grouped_bar_style import BAR_APPEARANCE
from analisi.presentation import graph_series
from trama_qt.graph_format import GraphFormatDialog

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class QtBarSeriesAppearanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_pattern_gallery_edits_and_exports_the_selected_series(self):
        from io import BytesIO
        from analisi.grouped_bar_style import PATTERNS
        from analisi.bar_tiles import BarTile

        frame = pd.DataFrame({"A": [2., 4.], "B": [3., 6.]})
        options = {"Variables": ["A", "B"], "Graph style": BARS}
        figure = category_graph(frame, options, grouped=True).figure
        dialog = GraphFormatDialog(None, figure.axes[0], {}, grouped={"frame": frame, "options": options})
        self.addCleanup(dialog.deleteLater)
        self.assertIs(dialog.tabs.currentWidget(), dialog.appearance_page)
        self.assertEqual(dialog.tabs.indexOf(dialog.appearance_page), 0)
        fields = dialog.series_bar_fields
        for key in PATTERNS:
            icon = fields.pattern.itemIcon(fields.pattern.findData(key))
            self.assertFalse(icon.pixmap(64, 16).isNull(), key)
        fields.pattern.set("brick")
        fields.colors["pattern_color"].setText("#d63360")
        self.assertTrue(fields.pattern_enabled.isChecked())
        fields.pattern_enabled.click()
        self.assertEqual(fields.pattern.value(), "none")
        fields.pattern_enabled.click()
        self.assertEqual(fields.pattern.value(), "brick")
        self.assertTrue(dialog.preview())
        preview = dialog.preview_canvas.figure
        first, second = graph_series(preview.axes[0])
        for patch in (first.artist.patches[0], preview.axes[0].get_legend().legend_handles[0]):
            effect, = patch.get_path_effects()
            self.assertIsInstance(effect, BarTile)
            self.assertEqual(effect.name, "brick")
            self.assertEqual(effect.color, to_rgba("#d63360"))
        self.assertFalse(second.artist.patches[0].get_path_effects())
        for fmt in ("png", "pdf", "svg"):
            data = BytesIO()
            preview.savefig(data, format=fmt)
            self.assertGreater(data.tell(), 1000)
            if fmt == "svg":
                self.assertIn(b"#d63360", data.getvalue())
                self.assertNotIn(b"<image", data.getvalue())
        dialog.global_bar_button.menu().actions()[0].trigger()
        dialog.selector.setCurrentIndex(1)
        self.assertEqual(fields.pattern.value(), "brick")
        dialog.reject()
        self.assertIsNone(dialog.result)
        self.assertFalse(graph_series(figure.axes[0])[0].artist.patches[0].get_path_effects())

    def test_grouped_fields_follow_bar_mode_and_preview_is_independent(self):
        frame = Dataset(pd.DataFrame({"Label": ["V1", "V2"], "A": [4., 8.], "B": [5., 10.]})).frame()
        options = {"Variables": ["A", "B"], "Row titles": "Label", "Graph style": BARS}
        figure = category_graph(frame, options, grouped=True).figure
        dialog = GraphFormatDialog(None, figure.axes[0], {}, grouped={"frame": frame, "options": options})
        self.addCleanup(dialog.deleteLater)
        fields = dialog.series_bar_fields
        pickers = fields.findChildren(QPushButton)
        self.assertEqual(len(pickers), 3)
        self.assertTrue(all(not button.icon().isNull() and button.toolTip() for button in pickers))
        fields.width.setText("2,5")
        fields.colors["border"].setText("#112233")
        fields.pattern.set("horizontal")
        self.assertTrue(dialog.preview())
        a = graph_series(dialog.preview_canvas.figure.axes[0])[0]
        self.assertEqual(a.artist.patches[0].get_linewidth(), 2.5)
        self.assertEqual(a.artist.patches[0].get_hatch(), "-")

        dialog.grouped_draw.set(SYMBOLS)
        self.assertTrue(dialog.series_bar_group.isHidden())
        self.assertTrue(dialog.preview())
        dialog.grouped_draw.set(BARS)
        self.assertFalse(dialog.series_bar_group.isHidden())
        self.assertEqual(fields.colors["border"].text(), "#112233")
        dialog.selector.setCurrentIndex(1)
        self.assertEqual(fields.colors["border"].text(), "")
        self.assertEqual(fields.pattern.value(), "")
        dialog.accept()
        appearance = dialog.result["series"]["grouped:1:A"][BAR_APPEARANCE]
        self.assertEqual(appearance, {"width": 2.5, "border": "#112233", "pattern": "horizontal"})
        self.assertNotEqual(graph_series(figure.axes[0])[0].artist.patches[0].get_edgecolor(), to_rgba("#112233"))
