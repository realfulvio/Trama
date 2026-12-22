"""Unit checks for the pure helpers behind the interactive legend editor."""
import unittest

from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle

from trama_qt.legend_preview import describe_handle, normalize_search


class LegendPreviewHelperTests(unittest.TestCase):
    def test_search_normalization_is_unicode_and_case_insensitive(self):
        self.assertEqual(normalize_search("CAFFÈ"), normalize_search("Caffè"))
        self.assertEqual(normalize_search("Caffe\u0300"), normalize_search("caffè"))
        self.assertEqual(normalize_search("  dOsE  "), "  dose  ")
        self.assertIn("dose", normalize_search("Dose (line:1)"))

    def test_handle_descriptions_keep_real_colour_line_marker_and_transparency(self):
        first = Line2D([0], [0], color="C0", linestyle="-", marker="o", alpha=None)
        second = Line2D([0], [0], color="C1", linestyle="--", marker="s", alpha=None)
        self.assertNotEqual(describe_handle(first), describe_handle(second))
        self.assertIn("line:C0:-:o", describe_handle(first))
        self.assertIn("line:C1:--:s", describe_handle(second))
        patch = Rectangle((0, 0), 1, 1, facecolor="red", edgecolor="black", alpha=0.25)
        self.assertIn("patch:", describe_handle(patch))
        self.assertIn("0.25", describe_handle(patch))
        self.assertEqual(describe_handle(object()), "artist:object")
        self.assertEqual(describe_handle((first, second)),
                         "tuple:" + describe_handle(first) + "|" + describe_handle(second))


if __name__ == "__main__":
    unittest.main()
