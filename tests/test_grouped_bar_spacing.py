from io import BytesIO
import unittest
from xml.etree import ElementTree

import numpy as np
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg

from analisi.category_graphs import (
    BARS, GAP_BEFORE, GROUPED_BAR_SPACING, GROUPED_SERIES_ORDER, NEW_BLOCK, OVERLAY_SHORTER, POINTS, SERIES_PLACEMENT,
    STACKED, STACK_PREVIOUS, SUMMARIES, SUPERIMPOSED, category_graph, grouped_graph_metadata,
)


class GroupedBarSpacingTests(unittest.TestCase):
    def setUp(self):
        self.frame = pd.DataFrame({"Visit": ["Before", "After"], "A": [2., np.nan],
                                   "B": [3., 4.], "C": [7., 0.]})
        self.options = {"Variables": ["A", "B", "C"], "Row titles": "Visit", "Graph style": BARS}
        self.spacing = {"adjacent": 25., "groups": 125., "empty": 50., "leading": 75., "trailing": 50.}

    def chart(self, **options):
        return category_graph(self.frame, {**self.options, **options}, grouped=True)

    def left_edges(self, axes):
        bars = grouped_graph_metadata(axes)["handles"]
        return {key: [patch.get_x() for patch in bar.patches] for key, bar in bars.items()}

    def test_partial_missing_slot_and_real_zero_have_distinct_widths(self):
        expected = self.chart()
        result = self.chart(**{GROUPED_BAR_SPACING: self.spacing})
        axes, = result.figure.axes
        self.assertEqual(self.left_edges(axes), {"A": [.75], "B": [2., 6.5], "C": [3.25, 7.75]})
        self.assertEqual(axes.get_xlim(), (0., 9.25))
        np.testing.assert_array_equal(axes.get_xticks(), [2.5, 7.25])
        self.assertEqual([text.get_text() for text in axes.get_xticklabels()], ["Before", "After"])
        pd.testing.assert_frame_equal(result.tables["Graph data"], expected.tables["Graph data"])

    def test_zero_spacing_can_remove_a_missing_slot_without_removing_a_zero(self):
        setting = dict.fromkeys(self.spacing, 0)
        result = self.chart(**{GROUPED_BAR_SPACING: setting})
        axes, = result.figure.axes
        self.assertEqual(self.left_edges(axes), {"A": [0.], "B": [1., 3.], "C": [2., 4.]})
        self.assertEqual(axes.get_xlim(), (0., 5.))
        self.assertEqual([text.get_text() for text in axes.get_legend().get_texts()], ["A", "B", "C"])

    def test_stacks_and_overlays_share_a_slot_and_distancing_adds_the_extra_gap(self):
        placement = {"B": STACK_PREVIOUS, "C": GAP_BEFORE}
        result = self.chart(**{GROUPED_BAR_SPACING: self.spacing, SERIES_PLACEMENT: placement})
        axes, = result.figure.axes
        self.assertEqual(self.left_edges(axes), {"A": [.75], "B": [.75, 5.75], "C": [3.25, 8.25]})
        self.assertEqual(grouped_graph_metadata(axes)["handles"]["B"].patches[0].get_y(), 2.)
        overlay = self.chart(**{GROUPED_BAR_SPACING: self.spacing, "Placement of groups": SUPERIMPOSED})
        self.assertEqual(self.left_edges(overlay.figure.axes[0]), {"A": [.75], "B": [.75, 3.25], "C": [.75, 3.25]})

    def test_omitting_an_empty_stacked_row_keeps_it_in_the_sheet(self):
        self.frame.loc[1, ["A", "B", "C"]] = np.nan
        result = self.chart(**{GROUPED_BAR_SPACING: {**self.spacing, "empty": 0.},
                               "Placement of groups": STACKED})
        axes, = result.figure.axes
        self.assertEqual([text.get_text() for text in axes.get_xticklabels()], ["Before"])
        self.assertEqual(axes.get_xlim(), (0., 2.25))
        self.assertEqual(len(result.tables["Graph data"]), 6)

    def test_summary_bars_with_one_row_label_the_reordered_nonempty_series(self):
        self.frame = pd.DataFrame({"Visit": ["Before"], "A [Mean]": [2.], "B [Mean]": [np.nan], "C [Mean]": [0.]})
        self.options.update({"Input": SUMMARIES, "Variables": list(self.frame.columns[1:])})
        result = self.chart(**{GROUPED_BAR_SPACING: {**self.spacing, "empty": 0.},
                               GROUPED_SERIES_ORDER: ["C", "B", "A"]})
        axes, = result.figure.axes
        self.assertEqual([text.get_text() for text in axes.get_xticklabels()], ["C", "A"])
        self.assertEqual(axes.get_xlim(), (0., 3.5))
        self.assertEqual(len(result.tables["Graph data"]), 3)

    def test_overlay_layering_updates_when_estimates_cross_zero_or_change_order(self):
        self.frame.loc[:, "A"] = [5., -10.]
        self.frame.loc[:, "B"] = [3., -15.]
        choices = {SERIES_PLACEMENT: {"B": OVERLAY_SHORTER, "C": OVERLAY_SHORTER}}
        result = self.chart(**choices)
        handles = grouped_graph_metadata(result.figure.axes[0])["handles"]
        a, b = [handles[name].patches for name in "AB"]
        self.assertGreater(b[0].get_zorder(), a[0].get_zorder())
        self.assertGreater(a[1].get_zorder(), b[1].get_zorder())
        self.assertEqual((a[1].get_y(), a[1].get_height()), (0., -10.))
        self.frame.loc[0, "A"] = 2.
        updated = self.chart(**choices)
        handles = grouped_graph_metadata(updated.figure.axes[0])["handles"]
        self.assertGreater(handles["A"].patches[0].get_zorder(), handles["B"].patches[0].get_zorder())

    def test_dual_overlay_fills_follow_series_order_in_raster_and_vector(self):
        frame = pd.DataFrame({"A": [8.], "B": [2.], "C": [60.], "D": [10.]})
        colors = {"A": "red", "B": "yellow", "C": "blue", "D": "black"}
        for order, expected in (("ABCD", [255, 0, 0]), ("ACBD", [255, 0, 0]), ("DCBA", [0, 0, 255])):
            with self.subTest(order=order):
                result = category_graph(frame, {
                    "Variables": list("ABCD"), "Graph style": BARS, GROUPED_SERIES_ORDER: list(order),
                    SERIES_PLACEMENT: {name: OVERLAY_SHORTER for name in order[1:]},
                    "Series side": {"C": "Right", "D": "Right"}, "Right minimum": 0., "Right maximum": 100.,
                }, grouped=True)
                figure = result.figure
                left, right = figure.axes
                left.set_ylim(0., 10.)
                handles = grouped_graph_metadata(left)["handles"]
                for name, bar in handles.items():
                    patch, = bar.patches
                    patch.set_facecolor(colors[name])
                    patch.set_gid("bar-" + name)
                    self.assertIs(patch.axes, right if name in "CD" else left)
                canvas = FigureCanvasAgg(figure)
                for size in ((6., 4.), (9., 5.)):
                    figure.set_size_inches(*size)
                    canvas.draw()
                    image = np.asarray(canvas.buffer_rgba())
                    x, y = left.transAxes.transform((.53, .4))
                    np.testing.assert_array_equal(image[image.shape[0] - 1 - int(y), int(x), :3], expected)
                output = BytesIO()
                figure.savefig(output, format="svg")
                groups = ElementTree.fromstring(output.getvalue()).iter()
                ids = [g.get("id")[4:] for g in groups if (g.get("id") or "").startswith("bar-")]
                self.assertEqual(ids, list(reversed(order)))

    def test_intervals_remain_above_bar_fills_on_both_scales(self):
        frame = pd.DataFrame({"A [1]": [4.], "A [2]": [8.], "B [1]": [35.], "B [2]": [55.]})
        result = category_graph(frame, {
            "Variables": list(frame.columns), "Graph style": BARS, "Interval": "SD",
            "Input": "Raw replicates", SERIES_PLACEMENT: {"B": OVERLAY_SHORTER},
            "Series side": {"B": "Right"}, "Right minimum": 0., "Right maximum": 100.,
        }, grouped=True)
        left, right = result.figure.axes
        for name, bar in grouped_graph_metadata(left)["handles"].items():
            for i, patch in enumerate(bar.patches):
                patch.set_gid(f"fill-{name}-{i}")
            errors = bar._tramastat_grouped_series["errorbar"]
            for i, part in enumerate(errors.get_children()):
                part.set_gid(f"interval-{name}-{i}")
                self.assertIs(part.axes, right if name == "B" else left)
        output = BytesIO()
        result.figure.savefig(output, format="svg")
        ids = [node.get("id", "") for node in ElementTree.fromstring(output.getvalue()).iter()]
        fills = [i for i, label in enumerate(ids) if label.startswith("fill-")]
        intervals = [i for i, label in enumerate(ids) if label.startswith("interval-")]
        self.assertTrue(fills and intervals)
        self.assertLess(max(fills), min(intervals))

    def test_block_labels_fit_the_preview_and_return_to_horizontal_at_full_width(self):
        labels = ["First measurement", "Second measurement"]
        self.frame["Visit"] = labels
        result = self.chart(**{SERIES_PLACEMENT: {"B": OVERLAY_SHORTER, "C": NEW_BLOCK}})
        canvas = FigureCanvasAgg(result.figure)
        axes, = result.figure.axes
        for width, rotated in ((4., True), (14., False)):
            result.figure.set_size_inches(width, 4.)
            canvas.draw()
            ticks = axes.get_xticklabels()
            self.assertEqual([tick.get_text() for tick in ticks], labels * 2)
            self.assertEqual(any(tick.get_rotation() > 0 for tick in ticks), rotated)
            boxes = [tick.get_window_extent(canvas.get_renderer()) for tick in ticks]
            self.assertTrue(all(left.x1 < right.x0 for left, right in zip(boxes[:-1], boxes[1:], strict=True)))

    def test_invalid_settings_are_rejected(self):
        for value in (None, {}, {**self.spacing, "empty": 101}, {**self.spacing, "groups": np.nan},
                      {**self.spacing, "leading": False}, {**self.spacing, "adjacent": -1}):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "valid percentages"):
                self.chart(**{GROUPED_BAR_SPACING: value})
        with self.assertRaisesRegex(ValueError, "available for grouped bar"):
            self.chart(**{GROUPED_BAR_SPACING: self.spacing, "Graph style": POINTS})
