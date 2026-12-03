"""Unit, oracle, edge-case, vector export, and calculation-reuse tests for Mosaic plot."""
from __future__ import annotations

import math
from pathlib import Path
import tempfile
import unittest
from xml.etree import ElementTree as ET

import numpy as np
import pandas as pd

from analisi import mosaic_plot as mp
from analisi.category_order import WORKSHEET_ORDERS
from analisi.data import Dataset
from analisi.figure_export import export_figure
from analisi.graph_legend import typed_group_token
from analisi.i18n import active_language, set_language, translate_message
from analisi.presentation import apply_style, graph_groups
from analisi.processing import FieldError
from analisi.workbench import GRAPH_METHODS, GROUPS, METHODS, analyse
from trama_qt.labels import field_label


def _sample_counts_frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Gruppo": ["Nord $", "Nord $", "Nord $", "Sud", "Sud", "Est", "Est", "Nord $", "Sud"],
            "Livello": ["Alto", "Medio", "Basso", "Alto", "Medio", "Alto", "Medio", "Alto", None],
            "Conteggio": [7, 3, 5, 2, 8, 6, 4, 5, 100],
        }
    )


def _extract_oracle_shape(res, x_col: str, y_col: str) -> dict:
    cells_df = res.tables[mp.CELLS_SHEET]
    settings = res.tables[mp.SETTINGS_SHEET]["Value"]
    axes = res.figure.axes[0]
    patch_by_pair = {}
    for patch in axes.patches:
        gid = patch.get_gid() or ""
        if gid.startswith("mosaic-tile-"):
            _, _, si, sj = gid.split("-")
            patch_by_pair[(int(si), int(sj))] = [
                float(patch.get_x()),
                float(patch.get_y()),
                float(patch.get_width()),
                float(patch.get_height()),
            ]

    groups_seen = list(dict.fromkeys(str(v) for v in cells_df[x_col]))
    levels_seen = list(dict.fromkeys(str(v) for v in cells_df[y_col]))
    g_idx = {g: i for i, g in enumerate(groups_seen)}
    l_idx = {l: j for j, l in enumerate(levels_seen)}

    celle = []
    for _, row in cells_df.iterrows():
        gx = str(row[x_col])
        ly = str(row[y_col])
        obs = int(row["Observed"])
        rect = patch_by_pair.get((g_idx[gx], l_idx[ly])) if obs > 0 else None
        resid_raw = float(row["Pearson residual"])
        celle.append(
            {
                "cella": [gx, ly],
                "n": obs,
                "atteso": float(row["Expected"]),
                "percentuale_totale": float(row["Total percent (%)"]),
                "percentuale_gruppo": float(row["Group percent (%)"]),
                "residuo": None if not math.isfinite(resid_raw) else resid_raw,
                "rettangolo": rect,
            }
        )
    return {
        "n": int(settings["Total count"]),
        "scarti": int(settings["Rows discarded"]),
        "celle": celle,
    }


class MosaicPlotEngineTests(unittest.TestCase):
    def setUp(self):
        mp.clear_cache()

    def test_registered_in_catalog_graphing_and_graph_methods(self):
        self.assertIn(mp.METHOD, METHODS)
        self.assertIn(mp.METHOD, GROUPS["Graphing"])
        self.assertIn(mp.METHOD, GRAPH_METHODS)
        self.assertEqual(set(METHODS[mp.METHOD]), {mp.CATEGORY_X, mp.CATEGORY_Y, mp.COUNT, mp.COLOR_MODE, mp.TILE_VALUES})

    def test_counts_aggregation_geometry_special_chars_and_zero_cells(self):
        frame = _sample_counts_frame()
        res = analyse(
            mp.METHOD,
            frame,
            {mp.CATEGORY_X: "Gruppo", mp.CATEGORY_Y: "Livello", mp.COUNT: "Conteggio"},
        )
        extracted = _extract_oracle_shape(res, "Gruppo", "Livello")
        self.assertEqual(extracted["n"], 40)
        self.assertEqual(extracted["scarti"], 1)

        by_pair = {(c["cella"][0], c["cella"][1]): c for c in extracted["celle"]}
        self.assertEqual(by_pair[("Nord $", "Alto")]["n"], 12)
        self.assertAlmostEqual(by_pair[("Nord $", "Alto")]["atteso"], 10.0)
        self.assertAlmostEqual(by_pair[("Nord $", "Alto")]["percentuale_totale"], 30.0)
        self.assertAlmostEqual(by_pair[("Nord $", "Alto")]["percentuale_gruppo"], 60.0)
        self.assertAlmostEqual(by_pair[("Nord $", "Alto")]["residuo"], (12 - 10) / math.sqrt(10))
        self.assertEqual(by_pair[("Nord $", "Alto")]["rettangolo"], [0.0, 0.0, 0.5, 0.6])

        self.assertEqual(by_pair[("Sud", "Basso")]["n"], 0)
        self.assertAlmostEqual(by_pair[("Sud", "Basso")]["atteso"], 1.25)
        self.assertIsNone(by_pair[("Sud", "Basso")]["rettangolo"])
        self.assertEqual(by_pair[("Est", "Basso")]["n"], 0)
        self.assertIsNone(by_pair[("Est", "Basso")]["rettangolo"])

        axes = res.figure.axes[0]
        # 7 non-zero tiles only -> 7 rectangle patches.
        self.assertEqual(len(axes.patches), 7)
        # Dynamic title and literal tick text without mathtext parsing.
        self.assertIn("Gruppo", axes.get_title())
        self.assertIn("Livello", axes.get_title())
        self.assertFalse(axes.title.get_parse_math())
        x_tick_texts = [t.get_text() for t in axes.get_xticklabels()]
        self.assertEqual(x_tick_texts, ["Nord $", "Sud", "Est"])
        for tick in axes.get_xticklabels():
            self.assertFalse(tick.get_parse_math())

    def test_raw_observations_without_count_column(self):
        rows = []
        for g, lvl, n in [
            ("Nord $", "Alto", 12),
            ("Nord $", "Medio", 3),
            ("Nord $", "Basso", 5),
            ("Sud", "Alto", 2),
            ("Sud", "Medio", 8),
            ("Est", "Alto", 6),
            ("Est", "Medio", 4),
        ]:
            rows.extend({"Gruppo": g, "Livello": lvl} for _ in range(n))
        frame = pd.DataFrame(rows)
        res = analyse(mp.METHOD, frame, {mp.CATEGORY_X: "Gruppo", mp.CATEGORY_Y: "Livello"})
        extracted = _extract_oracle_shape(res, "Gruppo", "Livello")
        self.assertEqual(extracted["n"], 40)
        self.assertEqual(extracted["scarti"], 0)

    def test_worksheet_category_order_and_typed_identities(self):
        frame = pd.DataFrame(
            {
                "X": [1, "1", 1, "1", 2],
                "Y": ["A", "B", "B", "A", "A"],
            }
        )
        frame.attrs[WORKSHEET_ORDERS] = {
            "X": [typed_group_token(2), typed_group_token("1"), typed_group_token(1)],
            "Y": [typed_group_token("B"), typed_group_token("A")],
        }
        res = analyse(mp.METHOD, frame, {mp.CATEGORY_X: "X", mp.CATEGORY_Y: "Y"})
        df = res.tables[mp.CELLS_SHEET]
        self.assertEqual(df["X"].tolist(), [2, 2, "1", "1", 1, 1])
        self.assertEqual(df["Y"].tolist(), ["B", "A", "B", "A", "B", "A"])
        axes = res.figure.axes[0]
        # Ambiguous display labels between str '1' and int 1 are safely preserved without collision.
        self.assertEqual(len(axes.get_xticklabels()), 3)

    def test_zero_marginal_level_stays_in_table_with_expected_zero_empty_residual_and_absent_tile(self):
        frame = pd.DataFrame(
            {
                "X": ["A", "A", "B", "B"],
                "Y": ["Presente", "Vuoto", "Presente", "Vuoto"],
                "N": [4, 0, 6, 0],
            }
        )
        res = analyse(mp.METHOD, frame, {mp.CATEGORY_X: "X", mp.CATEGORY_Y: "Y", mp.COUNT: "N"})
        df = res.tables[mp.CELLS_SHEET]
        zero_rows = df[df["Y"] == "Vuoto"]
        self.assertEqual(len(zero_rows), 2)
        self.assertTrue((zero_rows["Observed"] == 0).all())
        self.assertTrue((zero_rows["Expected"] == 0.0).all())
        self.assertTrue(zero_rows["Pearson residual"].isna().all())

        # On the plot, only the two non-zero cells exist, and the zero-marginal level is omitted.
        axes = res.figure.axes[0]
        self.assertEqual(len(axes.patches), 2)
        legend_labels = [t.get_text() for t in axes.get_legend().get_texts()]
        self.assertEqual(legend_labels, ["Presente"])

    def test_zero_marginal_group_stays_in_table_and_has_no_plot_width(self):
        frame = pd.DataFrame(
            {
                "X": ["ZeroGrp", "Attivo"],
                "Y": ["L1", "L1"],
                "N": [0, 5],
            }
        )
        res = analyse(mp.METHOD, frame, {mp.CATEGORY_X: "X", mp.CATEGORY_Y: "Y", mp.COUNT: "N"})
        df = res.tables[mp.CELLS_SHEET]
        z_row = df[df["X"] == "ZeroGrp"].iloc[0]
        self.assertEqual(int(z_row["Observed"]), 0)
        self.assertEqual(float(z_row["Expected"]), 0.0)
        self.assertTrue(math.isnan(float(z_row["Pearson residual"])))
        self.assertTrue(math.isnan(float(z_row["Group percent (%)"])))

        axes = res.figure.axes[0]
        self.assertEqual(len(axes.patches), 1)
        self.assertEqual([t.get_text() for t in axes.get_xticklabels()], ["Attivo"])

    def test_excluded_cells_in_categories_skip_row_while_excluded_or_bad_count_fails_with_field_and_row(self):
        # Dataset marks excluded cell in category Y on row 0 -> row skipped, counted in Rows discarded.
        ds = Dataset(pd.DataFrame({"X": ["A", "B", "B"], "Y": ["L1", "L1", "L2"], "N": [10, 4, 6]}))
        ds.excluded.add((0, 1))  # exclude Y at row 0 -> entire row 0 skipped even though N=10
        res = analyse(
            mp.METHOD,
            ds.frame(mask_excluded=True),
            {mp.CATEGORY_X: "X", mp.CATEGORY_Y: "Y", mp.COUNT: "N"},
        )
        self.assertEqual(int(res.tables[mp.SETTINGS_SHEET]["Value"]["Total count"]), 10)
        self.assertEqual(int(res.tables[mp.SETTINGS_SHEET]["Value"]["Rows discarded"]), 1)

        # Excluded cell in Count on a row where both X and Y are valid -> rejected with Count + row number.
        ds_bad = Dataset(pd.DataFrame({"X": ["A", "B"], "Y": ["L1", "L2"], "N": [5, 7]}))
        ds_bad.excluded.add((1, 2))  # row 2 (1-based) Count excluded
        with self.assertRaises(FieldError) as ctx:
            analyse(
                mp.METHOD,
                ds_bad.frame(mask_excluded=True),
                {mp.CATEGORY_X: "X", mp.CATEGORY_Y: "Y", mp.COUNT: "N"},
            )
        self.assertEqual(ctx.exception.field, mp.COUNT)
        self.assertIn("2", str(ctx.exception))
        prev = active_language()
        try:
            set_language("it")
            translated = translate_message(str(ctx.exception), mp.ERROR_PREFIX, convert={"field": field_label})
            self.assertIn("Conteggio", translated)
            self.assertIn("2", translated)
        finally:
            set_language(prev)

        # Missing, negative, non-integer, non-finite, boolean counts with valid categories fail with field & row.
        bad_counts = [
            (["A", "B"], ["L1", "L2"], [3, None], "2"),
            (["A", "B"], ["L1", "L2"], [3, -2], "2"),
            (["A", "B"], ["L1", "L2"], [3, 1.5], "2"),
            (["A", "B"], ["L1", "L2"], [3, float("inf")], "2"),
            (["A", "B"], ["L1", "L2"], [True, 4], "1"),
            (["A", "B"], ["L1", "L2"], [3, "abc"], "2"),
        ]
        for xs, ys, cs, expected_row in bad_counts:
            bad_df = pd.DataFrame({"X": xs, "Y": ys, "N": cs})
            with self.subTest(bad=cs), self.assertRaises(FieldError) as ctx:
                analyse(mp.METHOD, bad_df, {mp.CATEGORY_X: "X", mp.CATEGORY_Y: "Y", mp.COUNT: "N"})
            self.assertEqual(ctx.exception.field, mp.COUNT)
            self.assertIn(mp.COUNT, str(ctx.exception))
            self.assertIn(expected_row, str(ctx.exception))

    def test_distinct_variables_and_total_zero_rejected(self):
        frame = pd.DataFrame({"X": ["A", "B"], "Y": ["L1", "L2"], "N": [0, 0]})
        with self.assertRaises(FieldError) as ctx:
            analyse(mp.METHOD, frame, {mp.CATEGORY_X: "X", mp.CATEGORY_Y: "X"})
        self.assertEqual(ctx.exception.field, mp.CATEGORY_Y)

        with self.assertRaises(FieldError) as ctx2:
            analyse(mp.METHOD, frame, {mp.CATEGORY_X: "X", mp.CATEGORY_Y: "Y", mp.COUNT: "Y"})
        self.assertEqual(ctx2.exception.field, mp.COUNT)

        with self.assertRaises(FieldError) as ctx3:
            analyse(mp.METHOD, frame, {mp.CATEGORY_X: "X", mp.CATEGORY_Y: "Y", mp.COUNT: "N"})
        self.assertEqual(ctx3.exception.field, mp.COUNT)

    def test_cardinality_limits_rejected_before_combinatorial_materialization(self):
        too_many_x = pd.DataFrame(
            {
                "X": [f"G{i}" for i in range(17)] * 200,
                "Y": ["L1", "L2"] * 1700,
            }
        )
        with self.assertRaises(FieldError) as ctx_x:
            analyse(mp.METHOD, too_many_x, {mp.CATEGORY_X: "X", mp.CATEGORY_Y: "Y"})
        self.assertEqual(ctx_x.exception.field, mp.CATEGORY_X)

        too_many_y = pd.DataFrame(
            {
                "X": ["G1", "G2"] * 1700,
                "Y": [f"L{i}" for i in range(17)] * 200,
            }
        )
        with self.assertRaises(FieldError) as ctx_y:
            analyse(mp.METHOD, too_many_y, {mp.CATEGORY_X: "X", mp.CATEGORY_Y: "Y"})
        self.assertEqual(ctx_y.exception.field, mp.CATEGORY_Y)

    def test_residual_color_mode_diverging_neutral_zero_and_no_significance_language(self):
        frame = _sample_counts_frame()
        res = analyse(
            mp.METHOD,
            frame,
            {
                mp.CATEGORY_X: "Gruppo",
                mp.CATEGORY_Y: "Livello",
                mp.COUNT: "Conteggio",
                mp.COLOR_MODE: mp.COLOR_BY_RESIDUAL,
                mp.TILE_VALUES: mp.VALUES_PERCENTAGES,
            },
        )
        fig = res.figure
        self.assertEqual(len(fig.axes), 2)
        axes, cax = fig.axes
        cbar = getattr(axes, "_tramastat_mosaic_colorbar", None)
        self.assertIsNotNone(cbar)
        self.assertEqual(cbar.norm.vcenter, 0.0)
        # Zero maps strictly to neutral light center (#f7f7f7).
        neutral = cbar.cmap(cbar.norm(0.0))
        self.assertGreater(neutral[0], 0.93)
        self.assertGreater(neutral[1], 0.93)
        self.assertGreater(neutral[2], 0.93)

        # Positive residual maps warmer/reddish; negative maps cool/bluish.
        pos = cbar.cmap(cbar.norm(1.5))
        neg = cbar.cmap(cbar.norm(-1.5))
        self.assertGreater(pos[0], pos[2])
        self.assertGreater(neg[2], neg[0])

        # Verify no p-value or statistical-significance framing anywhere in labels or tables.
        all_texts = [
            axes.get_title(),
            cbar.ax.get_ylabel(),
            *[t.get_text() for t in cbar.ax.get_yticklabels()],
            *res.tables[mp.CELLS_SHEET].columns.tolist(),
        ]
        joined = " ".join(str(x).casefold() for x in all_texts)
        self.assertNotIn("p-value", joined)
        self.assertNotIn("signific", joined)

    def test_count_reuse_on_style_option_change_and_inspector_groups(self):
        frame = _sample_counts_frame()
        before_agg = mp.STATS["aggregations"]
        before_reuse = mp.STATS["reused"]

        res_cat = analyse(
            mp.METHOD,
            frame,
            {
                mp.CATEGORY_X: "Gruppo",
                mp.CATEGORY_Y: "Livello",
                mp.COUNT: "Conteggio",
                mp.COLOR_MODE: mp.COLOR_BY_CATEGORY,
                mp.TILE_VALUES: mp.VALUES_COUNTS,
            },
        )
        self.assertEqual(mp.STATS["aggregations"], before_agg + 1)

        # Switching color mode and tile values on identical data/order/exclusions reuses counts without re-aggregating.
        res_resid = analyse(
            mp.METHOD,
            frame,
            {
                mp.CATEGORY_X: "Gruppo",
                mp.CATEGORY_Y: "Livello",
                mp.COUNT: "Conteggio",
                mp.COLOR_MODE: mp.COLOR_BY_RESIDUAL,
                mp.TILE_VALUES: mp.VALUES_PERCENTAGES,
            },
        )
        self.assertEqual(mp.STATS["aggregations"], before_agg + 1)
        self.assertEqual(mp.STATS["reused"], before_reuse + 1)
        pd.testing.assert_frame_equal(res_cat.tables[mp.CELLS_SHEET], res_resid.tables[mp.CELLS_SHEET])

        # Recolor via apply_style keeps tile separation edge and syncs legend swatches.
        groups = graph_groups(res_cat.figure.axes[0])
        self.assertEqual([g.name for g in groups], ["Alto", "Medio", "Basso"])
        apply_style(res_cat.figure, {"groups": {groups[0].key: {"color": "#1155cc"}}})
        fc = groups[0].artists[0][0].get_facecolor()
        self.assertAlmostEqual(float(fc[2]), 0xCC / 255.0, places=2)

    def test_tiny_tile_omits_overlapping_text_while_keeping_metadata_and_native_vector_exports(self):
        # One huge cell and one tiny cell (1 vs 999) + SVG/PDF export check.
        frame = pd.DataFrame(
            {
                "X": ["Grande", "Piccolo", "Grande", "Piccolo"],
                "Y": ["A", "A", "B", "B"],
                "N": [500, 1, 500, 1],
            }
        )
        res = analyse(
            mp.METHOD,
            frame,
            {
                mp.CATEGORY_X: "X",
                mp.CATEGORY_Y: "Y",
                mp.COUNT: "N",
                mp.TILE_VALUES: mp.VALUES_COUNTS,
            },
        )
        axes = res.figure.axes[0]
        # Piccolo column is width 2/1002 (~0.8 pt) -> tiny tiles must skip internal text labels.
        drawn_texts = [t.get_text() for t in axes.texts]
        self.assertIn("500", drawn_texts)
        self.assertNotIn("1", drawn_texts)
        meta = getattr(res.figure, mp.ATTR_DATA)
        self.assertEqual(len(meta["tiles"]), 4)
        self.assertIn("1", mp.format_tile_tooltip(meta["tiles"][2]))

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            png_path = root / "mosaic.png"
            svg_path = root / "mosaic.svg"
            pdf_path = root / "mosaic.pdf"
            export_figure(res.figure, png_path, {"format": "png", "dpi": 120})
            export_figure(res.figure, svg_path, {"format": "svg", "svg_text": "text"})
            export_figure(res.figure, pdf_path, {"format": "pdf"})

            self.assertGreater(png_path.stat().st_size, 1000)
            svg_text = svg_path.read_text(encoding="utf-8")
            tree = ET.fromstring(svg_text)
            gids = [el.attrib.get("id", "") for el in tree.iter() if el.attrib.get("id", "").startswith("mosaic-tile-")]
            self.assertEqual(len(gids), 4)
            self.assertNotIn("<image ", svg_text)
            self.assertTrue(pdf_path.read_bytes().startswith(b"%PDF-"))


if __name__ == "__main__":
    unittest.main()
