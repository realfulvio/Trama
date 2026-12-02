import io
import json
import math
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")

from analisi.category_graphs import (
    BARS,
    BOTH_INTERVALS,
    HORIZONTAL_BARS,
    INTERLEAVED,
    LINE_SYMBOLS,
    PERCENT_STACKED,
    POINTS,
    RANGE,
    RIGHT_SIDE,
    SERIES_INTERVAL_DIRECTION,
    SERIES_PLACEMENT,
    SERIES_SIDE,
    SERIES_STYLE,
    STACK_BY_AXIS,
    STACK_PREVIOUS,
    STACKED,
    SUPERIMPOSED,
    SYMBOLS,
    UPPER_INTERVAL,
    category_graph,
)
from analisi.data import (
    GROUPED_ROW_TITLE_LABELS_VERSION,
    Dataset,
    load_workspace,
    project_document,
    save_project,
)
from analisi.grouped_bar_style import BAR_APPEARANCE
from analisi.i18n import active_language, set_language, tr
from analisi.observation_labels import (
    DEFAULT_LIMIT,
    LABELS,
    MAX_LIMIT,
    ROW_TITLE,
    label_layers,
    label_status_line,
    label_statuses,
    label_texts,
    validate_labels,
)
from analisi.presentation import apply_style


def _serie_dataset():
    raw = pd.DataFrame({
        "Row title": ["Ingresso", "R$2", "Duplicata", "Duplicata", "", "Dose $5", "Caffè α"],
        "A [1]": [2.0, 6.0, -3.0, 4.0, 8.0, 4.0, -4.0],
        "A [2]": [4.0, 8.0, -1.0, 6.0, 12.0, 8.0, -6.0],
        "B [1]": [10.0, np.nan, 2.0, -6.0, 1.0, -3.0, -4.0],
        "B [2]": [14.0, np.nan, 4.0, -2.0, 5.0, -5.0, -8.0],
    })
    return Dataset(raw=raw, table_format="grouped")


def _anchor_entries(figure, series_key, horizontal=False):
    layers = [layer for layer in label_layers(figure) if layer.series_key == series_key]
    assert len(layers) == 1
    layer = layers[0]
    axis = 0 if horizontal else 1
    return [
        (int(row), text.get_text(), float(anchor[axis]))
        for row, text, anchor in zip(layer.rows, layer.texts, layer._anchors, strict=True)
    ]


class GroupedRowLabelsEngineTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(set_language, active_language())

    def test_example_preserves_literal_titles_from_the_controlled_dataset(self):
        path = Path(__file__).resolve().parents[1] / "docs/examples/Etichette-righe-grafici-raggruppati.alab"
        dataset = next(iter(load_workspace(path)[0].values()))
        self.assertEqual(list(dataset.raw.iloc[:, 0].fillna("")), list(_serie_dataset().raw.iloc[:, 0]))

    def test_controlled_anchors_interleaved_stacked_and_horizontal(self):
        dataset = _serie_dataset()
        frame = dataset.frame(mask_excluded=True)
        base_options = {"Variables": ["A [1]", "A [2]", "B [1]", "B [2]"], "Graph style": BARS}
        style = {LABELS: [{"series": "grouped:1:B", "from": {"kind": ROW_TITLE}}]}

        res_inter = category_graph(frame, {**base_options, "Placement of groups": INTERLEAVED}, grouped=True)
        baseline_graph_data = res_inter.tables["Graph data"].copy()
        apply_style(res_inter.figure, style)
        # Re-applying style must not duplicate layers.
        apply_style(res_inter.figure, style)
        self.assertEqual(len(label_layers(res_inter.figure)), 1)
        pd.testing.assert_frame_equal(res_inter.tables["Graph data"], baseline_graph_data)
        self.assertEqual(
            _anchor_entries(res_inter.figure, "grouped:1:B"),
            [(1, "Ingresso", 12.0), (3, "Duplicata", 3.0), (4, "Duplicata", -4.0),
             (6, "Dose $5", -4.0), (7, "Caffè α", -6.0)],
        )

        res_stack = category_graph(frame, {**base_options, "Placement of groups": STACKED}, grouped=True)
        apply_style(res_stack.figure, style)
        self.assertEqual(
            _anchor_entries(res_stack.figure, "grouped:1:B"),
            [(1, "Ingresso", 15.0), (3, "Duplicata", 3.0), (4, "Duplicata", -4.0),
             (6, "Dose $5", -4.0), (7, "Caffè α", -11.0)],
        )

        res_horiz = category_graph(
            frame,
            {**base_options, "Placement of groups": STACKED, "Bar direction": HORIZONTAL_BARS},
            grouped=True,
        )
        apply_style(res_horiz.figure, style)
        self.assertEqual(
            _anchor_entries(res_horiz.figure, "grouped:1:B", horizontal=True),
            [(1, "Ingresso", 15.0), (3, "Duplicata", 3.0), (4, "Duplicata", -4.0),
             (6, "Dose $5", -4.0), (7, "Caffè α", -11.0)],
        )
        layer_h = label_layers(res_horiz.figure)[0]
        # Negative horizontal anchors align right; positive/zero align left.
        has_by_row = {int(r): text.get_ha() for r, text in zip(layer_h.rows, layer_h.texts, strict=True)}
        self.assertEqual(has_by_row[1], "left")
        self.assertEqual(has_by_row[4], "right")

    def test_literal_dollar_unicode_and_series_selection_a_only(self):
        frame = _serie_dataset().frame(mask_excluded=True)
        options = {
            "Variables": ["A [1]", "A [2]", "B [1]", "B [2]"],
            "Graph style": BARS,
            "Placement of groups": INTERLEAVED,
        }
        result = category_graph(frame, options, grouped=True)
        apply_style(result.figure, {LABELS: [{"series": "grouped:1:A", "from": {"kind": ROW_TITLE}}]})
        entries = _anchor_entries(result.figure, "grouped:1:A")
        self.assertEqual([row for row, _, _ in entries], [1, 2, 3, 4, 6, 7])
        by_row = {row: (txt, val) for row, txt, val in entries}
        self.assertEqual(by_row[2], ("R$2", 7.0))
        self.assertEqual(by_row[6], ("Dose $5", 6.0))
        self.assertEqual(by_row[7], ("Caffè α", -5.0))
        layer = label_layers(result.figure)[0]
        for text in layer.texts:
            self.assertFalse(text.get_parse_math())
        svg = io.BytesIO()
        result.figure.savefig(svg, format="svg")
        svg_text = svg.getvalue().decode("utf-8")
        self.assertIn("R$2", svg_text)
        self.assertIn("Dose $5", svg_text)
        self.assertIn("Caffè", svg_text)

    def test_other_grouped_styles_superimposed_percent_per_series_stack_center_and_line(self):
        frame = _serie_dataset().frame(mask_excluded=True)
        base = {"Variables": ["A [1]", "A [2]", "B [1]", "B [2]"]}
        label_b = {LABELS: [{"series": "grouped:1:B", "from": {"kind": ROW_TITLE}}]}

        # Superimposed bars
        res_sup = category_graph(frame, {**base, "Graph style": BARS, "Placement of groups": SUPERIMPOSED}, grouped=True)
        apply_style(res_sup.figure, label_b)
        self.assertEqual(_anchor_entries(res_sup.figure, "grouped:1:B")[0], (1, "Ingresso", 12.0))

        # 100% stacked (non-negative copy of positive subset)
        pos_df = pd.DataFrame({
            "Row title": ["R1", "R2"],
            "A": [3.0, 1.0],
            "B": [9.0, 3.0],
        })
        res_pct = category_graph(
            Dataset(raw=pos_df, table_format="grouped").frame(mask_excluded=True),
            {"Variables": ["A", "B"], "Graph style": BARS, "Placement of groups": PERCENT_STACKED},
            grouped=True,
        )
        apply_style(res_pct.figure, label_b)
        self.assertEqual(_anchor_entries(res_pct.figure, "grouped:1:B"), [(1, "R1", 100.0), (2, "R2", 100.0)])

        # Per-series Stack on previous & Stack until value axis changes (positive & negative kept apart)
        for placement in (STACK_PREVIOUS, STACK_BY_AXIS):
            opts = {
                **base,
                "Graph style": BARS,
                "Placement of groups": INTERLEAVED,
                SERIES_PLACEMENT: {"B": placement},
            }
            res_ps = category_graph(frame, opts, grouped=True)
            apply_style(res_ps.figure, label_b)
            entries = dict((r, val) for r, _, val in _anchor_entries(res_ps.figure, "grouped:1:B"))
            # Note: per-series stacked uses positive sum on row 1 (3+12=15) and separate pos/neg on row 7 (-5 + -6 = -11).
            self.assertAlmostEqual(entries[1], 15.0)
            self.assertAlmostEqual(entries[3], 3.0)
            self.assertAlmostEqual(entries[7], -11.0)

        # Center and interval + changing interval direction/type must NOT shift anchor
        res_sym = category_graph(frame, {**base, "Graph style": SYMBOLS, "Interval": "SD"}, grouped=True)
        apply_style(res_sym.figure, label_b)
        sym_entries = _anchor_entries(res_sym.figure, "grouped:1:B")
        res_sym_upper = category_graph(
            frame,
            {**base, "Graph style": SYMBOLS, "Interval": "Range", SERIES_INTERVAL_DIRECTION: {"B": UPPER_INTERVAL}},
            grouped=True,
        )
        apply_style(res_sym_upper.figure, label_b)
        self.assertEqual(sym_entries, _anchor_entries(res_sym_upper.figure, "grouped:1:B"))

        # Line and symbols (including per-series style mixed with Bars)
        res_line = category_graph(
            frame,
            {**base, "Graph style": BARS, SERIES_STYLE: {"B": LINE_SYMBOLS}},
            grouped=True,
        )
        apply_style(res_line.figure, label_b)
        self.assertEqual(
            _anchor_entries(res_line.figure, "grouped:1:B"),
            [(1, "Ingresso", 12.0), (3, "Duplicata", 3.0), (4, "Duplicata", -4.0),
             (6, "Dose $5", -4.0), (7, "Caffè α", -6.0)],
        )

    def test_incompatible_grouped_styles_and_missing_titles_suspend_with_clear_reason(self):
        frame = _serie_dataset().frame(mask_excluded=True)
        base = {"Variables": ["A [1]", "A [2]", "B [1]", "B [2]"]}
        label_b = {LABELS: [{"series": "grouped:1:B", "from": {"kind": ROW_TITLE}}]}

        for bad_style in (POINTS, RANGE):
            res = category_graph(frame, {**base, "Graph style": bad_style}, grouped=True)
            apply_style(res.figure, label_b)
            self.assertEqual(label_layers(res.figure), [])
            statuses = label_statuses(res.figure)
            self.assertEqual(statuses[0].state, "suspended")
            self.assertIn(statuses[0].reason, ("grouped_style", "no_series"))

        no_title_df = pd.DataFrame({"A": [1.0, 2.0], "B": [3.0, 4.0]})
        res_nt = category_graph(
            Dataset(raw=no_title_df, table_format="grouped").frame(mask_excluded=True),
            {"Variables": ["A", "B"], "Graph style": BARS},
            grouped=True,
        )
        apply_style(res_nt.figure, label_b)
        self.assertEqual(label_statuses(res_nt.figure)[0].reason, "no_title")

        empty_title_df = pd.DataFrame({"Row title": ["", "   "], "A": [1.0, 2.0], "B": [3.0, 4.0]})
        res_et = category_graph(
            Dataset(raw=empty_title_df, table_format="grouped").frame(mask_excluded=True),
            {"Variables": ["A", "B"], "Graph style": BARS},
            grouped=True,
        )
        apply_style(res_et.figure, label_b)
        self.assertEqual(label_statuses(res_et.figure)[0].reason, "no_usable_titles")

    def test_source_row_identity_duplicate_move_title_edit_and_exclusion(self):
        ds = _serie_dataset()
        opts = {"Variables": ["A [1]", "A [2]", "B [1]", "B [2]"], "Graph style": BARS}
        style = {LABELS: [{"series": "grouped:1:B", "from": {"kind": ROW_TITLE}}]}

        # Move first Duplicata (original row 3, mean +3) after original row 4 (-4), and rename remaining Duplicata.
        moved = ds.raw.iloc[[0, 1, 3, 2, 4, 5, 6]].reset_index(drop=True).copy()
        moved.loc[2, "Row title"] = "Modificata"
        ds_moved = Dataset(raw=moved, table_format="grouped")
        # Exclude original Dose $5 (row index 5 in moved).
        ds_moved.excluded.add((5, 3))
        ds_moved.excluded.add((5, 4))

        res = category_graph(ds_moved.frame(mask_excluded=True), opts, grouped=True)
        apply_style(res.figure, style)
        entries = _anchor_entries(res.figure, "grouped:1:B")
        self.assertEqual(
            entries,
            [(1, "Ingresso", 12.0), (3, "Modificata", -4.0), (4, "Duplicata", 3.0), (7, "Caffè α", -6.0)],
        )

    def test_right_y_axis_log_scale_hidden_series_and_manual_axis_clipping(self):
        raw = pd.DataFrame({
            "Row title": ["Uno", "Due", "Tre"],
            "A": [2.0, 4.0, 6.0],
            "B": [0.2, 5.0, 100.0],
        })
        frame = Dataset(raw=raw, table_format="grouped").frame(mask_excluded=True)
        options = {
            "Variables": ["A", "B"],
            "Graph style": BARS,
            "Bar baseline": 1.0,
            SERIES_SIDE: {"B": RIGHT_SIDE},
            "Right scale": "Log",
        }
        result = category_graph(frame, options, grouped=True)
        fig = result.figure
        style = {
            LABELS: [{"series": "grouped:1:B", "from": {"kind": ROW_TITLE}, "color": "#2866ae"}],
            "series": {"grouped:1:B": {BAR_APPEARANCE: {"pattern": "back_diagonal"}}},
        }
        apply_style(fig, style)
        fig.canvas.draw()
        layer = label_layers(fig)[0]
        # Layer uses right axis transform + shows right log anchor coordinates including log_downward (0.2 < 1.0).
        self.assertIs(layer._data, fig.axes[1].transData)
        self.assertEqual([t.get_text() for t in layer.texts], ["Uno", "Due", "Tre"])
        self.assertAlmostEqual(float(layer._anchors[0, 1]), 0.2)
        self.assertEqual(layer.texts[0].get_va(), "top")  # downward below baseline=1 on log
        self.assertEqual(layer.texts[1].get_va(), "bottom")
        self.assertEqual(layer.texts[0].get_color(), "#2866ae")

        # Clip right axis limits via Right minimum/maximum: limits preserved & layer.inside() drops "Tre".
        clipped = category_graph(
            frame,
            {**options, "Right minimum": 0.1, "Right maximum": 20.0},
            grouped=True,
        ).figure
        apply_style(clipped, style)
        clipped.canvas.draw()
        layer = label_layers(clipped)[0]
        self.assertEqual(clipped.axes[1].get_ylim(), (0.1, 20.0))
        self.assertEqual(layer.inside().tolist(), [True, True, False])

        # Also check left axis manual limits preserved on standard grouped graph with labels on A.
        left_clipped = category_graph(frame, {"Variables": ["A", "B"], "Graph style": BARS}, grouped=True).figure
        apply_style(left_clipped, {
            LABELS: [{"series": "grouped:1:A", "from": {"kind": ROW_TITLE}}],
            "axis": {"y": {"min": 0.0, "max": 5.0}},
        })
        left_clipped.canvas.draw()
        self.assertEqual(left_clipped.axes[0].get_ylim(), (0.0, 5.0))
        self.assertEqual(label_layers(left_clipped)[0].inside().tolist(), [True, True, False])

        # Hidden series must hide its labels from drawing (no observation-labels SVG group drawn).
        visible_svg = io.BytesIO()
        fig.savefig(visible_svg, format="svg")
        self.assertIn("observation-labels", visible_svg.getvalue().decode("utf-8"))
        hidden_style = deepcopy(style)
        hidden_style["series"]["grouped:1:B"]["visible"] = False
        apply_style(fig, hidden_style)
        svg = io.BytesIO()
        fig.savefig(svg, format="svg")
        svg_text = svg.getvalue().decode("utf-8")
        self.assertNotIn("observation-labels", svg_text)

    def test_limit_truncation_validation_and_alab_roundtrip(self):
        raw = pd.DataFrame({
            "Row title": [f"Cat {i}" for i in range(1, 16)],
            "A": [float(i) for i in range(1, 16)],
            "B": [float(i * 2) for i in range(1, 16)],
        })
        ds = Dataset(raw=raw, table_format="grouped")
        style = {LABELS: [{"series": "grouped:1:B", "from": {"kind": ROW_TITLE}, "limit": 5}]}
        opts = {"Variables": ["A", "B"], "Graph style": BARS}
        res = category_graph(ds.frame(mask_excluded=True), opts, grouped=True)
        apply_style(res.figure, style)
        status = label_statuses(res.figure)[0]
        self.assertEqual((status.candidates, status.shown, status.omitted, status.limit), (15, 5, 10, 5))
        set_language("it")
        msg = label_status_line(res.figure, style[LABELS])
        self.assertIn("5", msg)
        self.assertIn("10", msg)

        # Validation preserves legacy bar:1 rejection and forbids non-row-title source on grouped:
        with self.assertRaisesRegex(ValueError, "XY series and scatter"):
            validate_labels([{"series": "bar:1:B", "from": {"kind": ROW_TITLE}}])
        with self.assertRaises(ValueError):
            validate_labels([{"series": "grouped:1:B", "from": {"kind": "column", "name": "A"}}])
        with self.assertRaises(ValueError):
            validate_labels([{"series": "grouped:1:B", "from": {"kind": ROW_TITLE}, "limit": MAX_LIMIT + 1}])

        # Save and reopen .alab roundtrip requires a reader with grouped labels and restores style[LABELS].
        ds.analyses = [("Grouped graph", opts)]
        ds.graph_styles[0] = style
        doc = project_document({"Serie": ds})
        self.assertEqual(doc["version"], GROUPED_ROW_TITLE_LABELS_VERSION)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "grouped_labels.alab"
            save_project(path, {"Serie": ds})
            loaded = load_workspace(path)
            loaded_ds = loaded[0]["Serie"]
            self.assertEqual(loaded_ds.graph_styles[0][LABELS], style[LABELS])
            reopened = category_graph(loaded_ds.frame(mask_excluded=True), opts, grouped=True)
            apply_style(reopened.figure, loaded_ds.graph_styles[0])
            self.assertEqual(len(label_texts(reopened.figure)), 5)


if __name__ == "__main__":
    unittest.main()
