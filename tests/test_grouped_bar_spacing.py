from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree

import numpy as np
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.collections import LineCollection
from matplotlib.colors import to_rgba
from PIL import Image
import pypdfium2 as pdfium

from analisi.axis_breaks import AXIS_BREAKS
from analisi.category_graphs import (
    BAR_DIRECTION, BARS, DEFAULT_DIVIDER_COLOR, DIVIDER_STYLES, GAP_BEFORE, GROUPED_BAR_SPACING, GROUPED_SERIES_ORDER,
    HORIZONTAL_BARS, LINE_SYMBOLS, NEW_BLOCK, OVERLAY_SHORTER, POINTS, RIGHT_SIDE, SERIES_BOUNDARY_SPACING,
    SERIES_DIVIDERS, SERIES_PLACEMENT, SERIES_SIDE, SERIES_STYLE, STACKED, STACK_BY_AXIS, STACK_PREVIOUS, SUMMARIES,
    SUPERIMPOSED, SYMBOLS, category_graph, grouped_graph_metadata,
)
from analisi.data import Dataset, GROUPED_SERIES_DIVIDER_VERSION, load_workspace, project_document, save_project
from analisi.figure_export import export_figure
from analisi.presentation import apply_style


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

    def _bar_spans(self, axes, *, horizontal=False):
        bars = grouped_graph_metadata(axes)["handles"]
        spans = {}
        for name, bar in bars.items():
            if not hasattr(bar, "patches"):
                continue
            spans[name] = [
                (round(p.get_y(), 10), round(p.get_y() + p.get_height(), 10))
                if horizontal else
                (round(p.get_x(), 10), round(p.get_x() + p.get_width(), 10))
                for p in bar.patches
            ]
        return spans

    def _divider_coords(self, axes):
        coords = []
        horizontal = bool(getattr(axes, "_tramastat_horizontal_bars", False))
        for collection in axes.collections:
            if getattr(collection, "_tramastat_grouped_divider", False):
                for seg in collection.get_segments():
                    coords.append(round(float(seg[0, 1] if horizontal else seg[0, 0]), 10))
        return sorted(coords)

    def test_boundary_spacing_limits_and_acceptance_states(self):
        frame = pd.DataFrame({"Visita": ["Prima", "Dopo"], "A": [2., 3.], "B": [4., np.nan], "C": [8., 9.]})
        unit_spacing = {"adjacent": 25., "groups": 100., "empty": 0., "leading": 0., "trailing": 0.}
        base_opts = {"Variables": ["A", "B", "C"], "Row titles": "Visita", "Graph style": BARS,
                     GROUPED_BAR_SPACING: unit_spacing}

        # Default spacing without GROUPED_BAR_SPACING also scales adjacent gap cleanly
        auto_res = category_graph(frame, {"Variables": ["A", "B", "C"], "Row titles": "Visita", "Graph style": BARS,
                                          SERIES_BOUNDARY_SPACING: {"C": 200.}}, grouped=True)
        apply_style(auto_res.figure, {SERIES_DIVIDERS: {"C": {}}})
        auto_spans = self._bar_spans(auto_res.figure.axes[0])
        self.assertAlmostEqual(auto_spans["C"][0][0] - auto_spans["B"][0][1],
                               2.0 * (auto_spans["B"][0][1] - auto_spans["A"][0][0] - 0.0 - (auto_spans["B"][0][0] - auto_spans["A"][0][1] - auto_spans["A"][0][0]))
                               if False else 2.0 * (auto_spans["B"][0][0] - auto_spans["A"][0][1]), places=10)
        self.assertEqual(self._divider_coords(auto_res.figure.axes[0]),
                         [round((auto_spans["B"][0][1] + auto_spans["C"][0][0]) / 2.0, 10)])

        # base
        base = category_graph(frame, base_opts, grouped=True)
        axes, = base.figure.axes
        self.assertEqual(self._bar_spans(axes), {"A": [(0., 1.), (4.75, 5.75)], "B": [(1.25, 2.25)], "C": [(2.5, 3.5), (6., 7.)]})
        self.assertEqual(axes.get_xlim(), (0., 7.))

        # separator: C=200% + separator
        sep_res = category_graph(frame, {**base_opts, SERIES_BOUNDARY_SPACING: {"C": 200.}}, grouped=True)
        apply_style(sep_res.figure, {SERIES_DIVIDERS: {"C": {"color": "#28608f", "width": 1.5, "line_style": "dashed"}}})
        axes, = sep_res.figure.axes
        self.assertEqual(self._bar_spans(axes), {"A": [(0., 1.), (5., 6.)], "B": [(1.25, 2.25)], "C": [(2.75, 3.75), (6.25, 7.25)]})
        self.assertEqual(axes.get_xlim(), (0., 7.25))
        self.assertEqual(self._divider_coords(axes), [2.5])

        # first: C moved to first -> C boundary & divider ignored, spacing resets to base
        first_res = category_graph(frame, {**base_opts, GROUPED_SERIES_ORDER: ["C", "A", "B"],
                                           SERIES_BOUNDARY_SPACING: {"C": 200.}}, grouped=True)
        apply_style(first_res.figure, {SERIES_DIVIDERS: {"C": {"color": "#28608f"}}})
        axes, = first_res.figure.axes
        self.assertEqual(self._bar_spans(axes), {"C": [(0., 1.), (4.75, 5.75)], "A": [(1.25, 2.25), (6., 7.)], "B": [(2.5, 3.5)]})
        self.assertEqual(axes.get_xlim(), (0., 7.))
        self.assertEqual(self._divider_coords(axes), [])

        # move C back behind B -> boundary & divider take effect again
        restored_res = category_graph(frame, {**base_opts, GROUPED_SERIES_ORDER: ["A", "B", "C"],
                                              SERIES_BOUNDARY_SPACING: {"C": 200.}}, grouped=True)
        apply_style(restored_res.figure, {SERIES_DIVIDERS: {"C": {}}})
        axes, = restored_res.figure.axes
        self.assertEqual(self._bar_spans(axes), {"A": [(0., 1.), (5., 6.)], "B": [(1.25, 2.25)], "C": [(2.75, 3.75), (6.25, 7.25)]})
        self.assertEqual(self._divider_coords(axes), [2.5])

        # 0% and 500% limits
        zero_res = category_graph(frame, {**base_opts, SERIES_BOUNDARY_SPACING: {"B": 0.}}, grouped=True)
        apply_style(zero_res.figure, {SERIES_DIVIDERS: {"B": {"line_style": "solid"}}})
        axes, = zero_res.figure.axes
        self.assertEqual(self._bar_spans(axes)["B"], [(1., 2.)])
        self.assertEqual(self._divider_coords(axes), [1.])

        max_res = category_graph(frame, {**base_opts, SERIES_BOUNDARY_SPACING: {"B": 500.}}, grouped=True)
        apply_style(max_res.figure, {SERIES_DIVIDERS: {"B": {"line_style": "dotted"}}})
        axes, = max_res.figure.axes
        self.assertEqual(self._bar_spans(axes)["B"], [(2.25, 3.25)])
        self.assertEqual(self._divider_coords(axes), [1.625])

    def test_zero_value_bar_keeps_boundary_while_missing_or_nonbar_boundary_drops_it(self):
        unit_spacing = {"adjacent": 25., "groups": 100., "empty": 0., "leading": 0., "trailing": 0.}
        # B=0.0 is observed so boundary before C applies
        zero_frame = pd.DataFrame({"Visit": ["Only"], "A": [2.], "B": [0.], "C": [4.]})
        zero_res = category_graph(zero_frame, {
            "Variables": ["A", "B", "C"], "Row titles": "Visit", "Graph style": BARS,
            GROUPED_BAR_SPACING: unit_spacing, SERIES_BOUNDARY_SPACING: {"C": 300.},
        }, grouped=True)
        apply_style(zero_res.figure, {SERIES_DIVIDERS: {"C": {}}})
        axes, = zero_res.figure.axes
        self.assertEqual(self._bar_spans(axes), {"A": [(0., 1.)], "B": [(1.25, 2.25)], "C": [(3., 4.)]})
        self.assertEqual(self._divider_coords(axes), [2.625])

        # B=NaN with empty=50%: no bar for B in row 1 so C boundary does not apply
        nan_frame = pd.DataFrame({"Visit": ["Prima", "Dopo"], "A": [2., 3.], "B": [4., np.nan], "C": [8., 9.]})
        nan_res = category_graph(nan_frame, {
            "Variables": ["A", "B", "C"], "Row titles": "Visit", "Graph style": BARS,
            GROUPED_BAR_SPACING: {**self.spacing, "empty": 50.},
            SERIES_BOUNDARY_SPACING: {"C": 200.},
        }, grouped=True)
        apply_style(nan_res.figure, {SERIES_DIVIDERS: {"C": {}}})
        axes, = nan_res.figure.axes
        self.assertEqual(self._divider_coords(axes), [3.25])
        self.assertEqual(self._bar_spans(axes)["C"][1][0], self._bar_spans(axes)["A"][1][1] + 1.0)

        # Mixed series styles: Symbols series has no bar, so boundaries touching it drop
        for style_choice in (SYMBOLS, LINE_SYMBOLS):
            with self.subTest(style_choice=style_choice):
                mix_res = category_graph(zero_frame, {
                    "Variables": ["A", "B", "C"], "Row titles": "Visit", "Graph style": BARS,
                    GROUPED_BAR_SPACING: unit_spacing, SERIES_STYLE: {"B": style_choice},
                    SERIES_BOUNDARY_SPACING: {"B": 200., "C": 200.},
                }, grouped=True)
                apply_style(mix_res.figure, {SERIES_DIVIDERS: {"B": {}, "C": {}}})
                axes, = mix_res.figure.axes
                self.assertEqual(self._divider_coords(axes), [])
                self.assertEqual(self._bar_spans(axes), {"A": [(0., 1.)], "C": [(2.5, 3.5)]})

    def test_visibility_toggle_relative_stacks_gap_before_blocks_and_right_axis(self):
        unit_spacing = {"adjacent": 25., "groups": 100., "empty": 0., "leading": 0., "trailing": 0.}
        frame = pd.DataFrame({"Visit": ["Prima", "Dopo"], "A": [2., 3.], "B": [4., 5.], "C": [8., 9.]})
        opts = {"Variables": ["A", "B", "C"], "Row titles": "Visit", "Graph style": BARS,
                GROUPED_BAR_SPACING: unit_spacing, SERIES_BOUNDARY_SPACING: {"C": 200.}}
        res = category_graph(frame, opts, grouped=True)
        style = {SERIES_DIVIDERS: {"C": {"color": "#c0392b", "width": 2.0, "line_style": "solid"}}}
        apply_style(res.figure, style)
        axes, = res.figure.axes
        self.assertEqual(self._divider_coords(axes), [2.5, 7.5])

        # Hide boundary series B -> removes gap/divider for C and shifts bars back to normal spacing
        apply_style(res.figure, {**style, "series": {"grouped:1:B": {"visible": False}}})
        self.assertEqual(self._divider_coords(axes), [])
        self.assertEqual(self._bar_spans(axes), {"A": [(0., 1.), (4.75, 5.75)], "B": [(1.25, 2.25), (6., 7.)],
                                                 "C": [(2.5, 3.5), (7.25, 8.25)]})
        self.assertEqual(axes.get_xlim(), (0., 8.25))
        self.assertFalse(grouped_graph_metadata(axes)["handles"]["B"].patches[0].get_visible())

        # Restoring visibility restores custom boundary & divider
        apply_style(res.figure, style)
        self.assertEqual(self._divider_coords(axes), [2.5, 7.5])
        self.assertEqual(self._bar_spans(axes)["C"], [(2.75, 3.75), (7.75, 8.75)])
        self.assertEqual(axes.get_xlim(), (0., 8.75))

        # Relative stack at B + GAP_BEFORE at C doubles effective gap (adjacent + groups)
        stack_res = category_graph(frame, {
            **opts, GROUPED_BAR_SPACING: self.spacing,
            SERIES_PLACEMENT: {"B": STACK_PREVIOUS, "C": GAP_BEFORE},
        }, grouped=True)
        stack_style = {SERIES_DIVIDERS: {"C": {}}}
        apply_style(stack_res.figure, stack_style)
        axes, = stack_res.figure.axes
        # A/B occupy [0.75, 1.75]; base GAP_BEFORE = 0.25 + 1.25 = 1.5; 200% => 3.0 -> C starts at 4.75, divider at 3.25
        self.assertEqual(self._bar_spans(axes)["C"][0], (4.75, 5.75))
        self.assertEqual(self._divider_coords(axes)[0], 3.25)
        # Hiding only B keeps the boundary before C because A is still visible in that slot
        apply_style(stack_res.figure, {**stack_style, "series": {"grouped:1:B": {"visible": False}}})
        self.assertEqual(self._bar_spans(axes)["C"][0], (4.75, 5.75))
        self.assertEqual(self._divider_coords(axes)[0], 3.25)
        # Hiding both A and B leaves no visible bar in the previous slot, dropping boundary spacing & divider
        apply_style(stack_res.figure, {
            **stack_style, "series": {"grouped:1:A": {"visible": False}, "grouped:1:B": {"visible": False}},
        })
        self.assertEqual(self._bar_spans(axes)["C"][0], (3.25, 4.25))
        self.assertEqual(self._divider_coords(axes), [])

        # OVERLAY_SHORTER shares position with A so B's boundary is ignored
        shared_res = category_graph(frame, {
            "Variables": ["A", "B", "C"], "Row titles": "Visit", "Graph style": BARS,
            GROUPED_BAR_SPACING: unit_spacing,
            SERIES_PLACEMENT: {"B": OVERLAY_SHORTER}, SERIES_BOUNDARY_SPACING: {"B": 300.},
        }, grouped=True)
        apply_style(shared_res.figure, {SERIES_DIVIDERS: {"B": {"color": "#315570"}}})
        self.assertEqual(self._divider_coords(shared_res.figure.axes[0]), [])

        # STACK_BY_AXIS on right axis forms an adjacent stacked position whose entry boundary works
        right_res = category_graph(frame, {
            "Variables": ["A", "B", "C"], "Row titles": "Visit", "Graph style": BARS,
            GROUPED_BAR_SPACING: unit_spacing,
            SERIES_SIDE: {"B": RIGHT_SIDE, "C": RIGHT_SIDE},
            "Right minimum": 0., "Right maximum": 20.,
            SERIES_PLACEMENT: {"C": STACK_BY_AXIS},
            SERIES_BOUNDARY_SPACING: {"B": 300.},
        }, grouped=True)
        apply_style(right_res.figure, {SERIES_DIVIDERS: {"B": {"color": "#315570"}}})
        left, right = right_res.figure.axes
        # Row 0: A=[0,1], B/C=[1.75,2.75] (divider 1.375); gap 1.25 -> Row 1: A=[4,5], B/C=[5.75,6.75] (divider 5.375)
        self.assertEqual(self._divider_coords(left), [1.375, 5.375])
        self.assertEqual(self._bar_spans(left)["C"], [(1.75, 2.75), (5.75, 6.75)])
        self.assertIs(grouped_graph_metadata(left)["handles"]["C"].patches[0].axes, right)

        # NEW_BLOCK boundary start has no boundary spacing or divider
        block_res = category_graph(frame, {
            **opts, GROUPED_BAR_SPACING: self.spacing, SERIES_PLACEMENT: {"C": NEW_BLOCK},
        }, grouped=True)
        apply_style(block_res.figure, {SERIES_DIVIDERS: {"C": {}}})
        self.assertEqual(self._divider_coords(block_res.figure.axes[0]), [])

    def test_horizontal_bars_axis_breaks_legend_order_and_vector_raster_exports(self):
        unit_spacing = {"adjacent": 25., "groups": 100., "empty": 0., "leading": 0., "trailing": 0.}
        frame = pd.DataFrame({"Visit": ["Prima", "Dopo"], "A": [2., 95.], "B": [4., 105.], "C": [8., 110.]})
        opts = {"Variables": ["A", "B", "C"], "Row titles": "Visit", "Graph style": BARS,
                GROUPED_BAR_SPACING: unit_spacing, BAR_DIRECTION: HORIZONTAL_BARS,
                SERIES_BOUNDARY_SPACING: {"C": 200.}}
        horiz = category_graph(frame, opts, grouped=True)
        for line_style in DIVIDER_STYLES:
            with self.subTest(line_style=line_style):
                apply_style(horiz.figure, {
                    SERIES_DIVIDERS: {"C": {"color": "#d1495b", "width": 2.5, "line_style": line_style}}
                })
                axes, = horiz.figure.axes
                self.assertEqual(self._bar_spans(axes, horizontal=True),
                                 {"A": [(0., 1.), (5., 6.)], "B": [(1.25, 2.25), (6.25, 7.25)],
                                  "C": [(2.75, 3.75), (7.75, 8.75)]})
                self.assertEqual(self._divider_coords(axes), [2.5, 7.5])
                self.assertEqual([t.get_text() for t in axes.get_legend().get_texts()], ["A", "B", "C"])
                collections = [c for c in axes.collections if getattr(c, "_tramastat_grouped_divider", False)]
                self.assertEqual(len(collections), 1)
                self.assertLess(collections[0].get_zorder(), grouped_graph_metadata(axes)["handles"]["A"].patches[0].get_zorder())
                self.assertEqual(tuple(collections[0].get_colors()[0]), to_rgba("#d1495b"))
                self.assertEqual(float(collections[0].get_linewidths()[0]), 2.5)

        # Axis breaks propagate dividers across all split panels
        broken = category_graph(frame, {"Variables": ["A", "B", "C"], "Row titles": "Visit", "Graph style": BARS,
                                        GROUPED_BAR_SPACING: unit_spacing,
                                        SERIES_BOUNDARY_SPACING: {"C": 200.}}, grouped=True)
        apply_style(broken.figure, {
            AXIS_BREAKS: {"axis": "y", "gap": 0.05, "segments": [
                {"low": 0., "high": 12., "share": 50., "major_step": 4., "major_origin": 0.},
                {"low": 80., "high": 120., "share": 50., "major_step": 20., "major_origin": 80.},
            ]},
            SERIES_DIVIDERS: {"C": {"color": "#28608f", "width": 2.0, "line_style": "dash-dot"}},
        })
        self.assertGreaterEqual(len(broken.figure.axes), 2)
        for panel in broken.figure.axes:
            self.assertEqual(self._divider_coords(panel), [2.5, 7.5])

        with TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            svg_path = tmp_dir / "dividers.svg"
            pdf_path = tmp_dir / "dividers.pdf"
            png_path = tmp_dir / "dividers.png"
            export_figure(horiz.figure, svg_path, {"format": "svg", "width_mm": 140., "svg_text": "text"})
            root = ElementTree.fromstring(svg_path.read_bytes())
            svg_ids = [el.get("id") for el in root.iter() if el.get("id") is not None]
            self.assertEqual(len(svg_ids), len(set(svg_ids)))
            self.assertTrue(any("trama-series-divider" in i for i in svg_ids))
            export_figure(horiz.figure, pdf_path, {"format": "pdf", "width_mm": 140.})
            doc = pdfium.PdfDocument(str(pdf_path))
            try:
                self.assertEqual(len(doc), 1)
            finally:
                doc.close()
            export_figure(horiz.figure, png_path, {"format": "png", "width_mm": 140., "dpi": 150})
            with Image.open(png_path) as img:
                self.assertGreater(img.width, 100)

    def test_validation_and_alab_version_compatibility(self):
        for bad_spacing in ({"C": -1}, {"C": 501}, {"C": True}, {"C": np.nan}, {"": 100}):
            with self.subTest(bad_spacing=bad_spacing), self.assertRaisesRegex(ValueError, "0 to 500"):
                self.chart(**{SERIES_BOUNDARY_SPACING: bad_spacing})
        with self.assertRaisesRegex(ValueError, "without global stacks"):
            self.chart(**{SERIES_BOUNDARY_SPACING: {"B": 150.}, "Placement of groups": STACKED})
        with self.assertRaisesRegex(ValueError, "without global stacks"):
            self.chart(**{SERIES_BOUNDARY_SPACING: {"B": 150.}, "Graph style": POINTS})

        fig = self.chart().figure
        for bad_dividers in (
            [], {"C": {"unknown": 1}}, {"C": {"color": "none"}}, {"C": {"width": 0.05}},
            {"C": {"width": 73.0}}, {"C": {"line_style": "zigzag"}},
        ):
            with self.subTest(bad_dividers=bad_dividers), self.assertRaises(ValueError):
                apply_style(fig, {SERIES_DIVIDERS: bad_dividers})

        plain_ds = Dataset(self.frame.copy(), table_format="grouped",
                           analyses=[("Grouped graph", dict(self.options))])
        self.assertLess(project_document({"D": plain_ds})["version"], GROUPED_SERIES_DIVIDER_VERSION)

        styled_opts = {**self.options, SERIES_BOUNDARY_SPACING: {"C": 200.}, GROUPED_SERIES_ORDER: ["A", "B", "C"]}
        styled_style = {SERIES_DIVIDERS: {"C": {"color": DEFAULT_DIVIDER_COLOR, "width": 1.25, "line_style": "dotted"}}}
        styled_ds = Dataset(self.frame.copy(), table_format="grouped",
                            analyses=[("Grouped graph", styled_opts)], graph_styles={0: styled_style})
        self.assertEqual(project_document({"D": styled_ds})["version"], GROUPED_SERIES_DIVIDER_VERSION)
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "dividers.alab"
            save_project(path, {"D": styled_ds})
            raw_doc = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(raw_doc["version"], GROUPED_SERIES_DIVIDER_VERSION)
            loaded, _ = load_workspace(path)
            self.assertEqual(loaded["D"].analyses[0][1][SERIES_BOUNDARY_SPACING], {"C": 200.})
            self.assertEqual(loaded["D"].graph_styles[0][SERIES_DIVIDERS], styled_style[SERIES_DIVIDERS])
