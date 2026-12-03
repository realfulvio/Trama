"""Unit and integration tests for the Alluvial plot engine and native vector output."""
from __future__ import annotations

from contextlib import contextmanager
from fractions import Fraction
import io
import json
import re
import unittest

from matplotlib.colors import to_rgba
from matplotlib.patches import PathPatch
import numpy as np
import pandas as pd

from analisi import alluvial_plot as engine
from analisi.field_error import FieldError
from analisi.i18n import active_language, set_language
from analisi.presentation import apply_style, graph_groups
from analisi.workbench import GROUPS, METHODS, analyse


@contextmanager
def _language(code: str):
    prev = active_language()
    set_language(code)
    try:
        yield
    finally:
        set_language(prev)


def _visite_frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Campione": ["U01", "U02", "U03", "U04", "U05", "U06", "U07", "U08", "U09", "U10"],
            "Ingresso": ["A", "A", "A", "B $", "0", "B $", "0", "A", "B $", "A"],
            "Visita": ["B $", "B $", "B $", "A", "A", "B $", "B $", "A", None, "B $"],
            "Esito": ["X", "Y", "X", "Y", "X", "X", "Y", "C", "X", None],
            "Peso": [2, 1, 3, 4, 1, 2, 1, 2, 5, 2],
        }
    )


def _peso_invalido_frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Campione": ["U11", "U12"],
            "Ingresso": ["A", "B $"],
            "Visita": ["B $", "A"],
            "Esito": ["X", "Y"],
            "Peso": [2, 1.5],
        }
    )


def _bezier_thickness_at(patch: PathPatch, n_samples: int = 9) -> list[float]:
    verts = patch.get_path().vertices
    # verts layout: [M(x0,y0_top), C(xm,y0_top), C(xm,y1_top), C(x1,y1_top),
    #                L(x1,y1_bot), C(xm,y1_bot), C(xm,y0_bot), C(x0,y0_bot), CLOSE]
    y0_top, y1_top = float(verts[0][1]), float(verts[3][1])
    y1_bot, y0_bot = float(verts[4][1]), float(verts[7][1])
    out = []
    for k in range(n_samples + 1):
        t = k / n_samples
        one = 1.0 - t
        yt = (one * one * (one + 3.0 * t)) * y0_top + (t * t * (3.0 * one + t)) * y1_top
        yb = (one * one * (one + 3.0 * t)) * y0_bot + (t * t * (3.0 * one + t)) * y1_bot
        out.append(yt - yb)
    return out


class AlluvialPlotEngineTests(unittest.TestCase):
    def setUp(self):
        engine.clear_cache()

    def test_workbench_catalog_placement_next_to_mosaic(self):
        graphing = list(GROUPS["Graphing"])
        self.assertIn(engine.METHOD, METHODS)
        self.assertIn("Mosaic plot", graphing)
        self.assertIn(engine.METHOD, graphing)
        self.assertEqual(graphing.index(engine.METHOD), graphing.index("Mosaic plot") + 1)

    def test_visite_three_stages_weighted_matches_specification(self):
        df = _visite_frame()
        opts = {
            engine.STAGES: ["Ingresso", "Visita", "Esito"],
            engine.COUNT: "Peso",
            engine.AXIS_MODE: engine.AXIS_COUNTS,
            engine.SHOW_LABELS: True,
        }
        res = analyse(engine.METHOD, df, opts)
        self.assertIsNotNone(res.figure)

        paths = res.tables[engine.PATHS_SHEET]
        nodes = res.tables[engine.NODES_SHEET]
        skipped = res.tables[engine.SKIPPED_SHEET]
        settings = res.tables[engine.SETTINGS_SHEET]["Value"]

        self.assertEqual(int(settings["Included rows"]), 8)
        self.assertEqual(int(settings["Excluded rows"]), 2)
        self.assertEqual(int(settings["Total count"]), 16)
        self.assertEqual(int(settings["Distinct paths"]), 7)

        # Literal values B $ and 0 preserved without TeX/numeric coercion
        ingresso_nodes = nodes[nodes["Stage"] == "Ingresso"]
        self.assertEqual(ingresso_nodes["Level"].tolist(), ["A", "B $", "0"])
        self.assertEqual(ingresso_nodes["Count"].tolist(), [8, 6, 2])
        self.assertEqual(ingresso_nodes["Fraction"].tolist(), [0.5, 0.375, 0.125])

        visita_nodes = nodes[nodes["Stage"] == "Visita"]
        self.assertEqual(visita_nodes["Level"].tolist(), ["B $", "A"])
        self.assertEqual(visita_nodes["Count"].tolist(), [9, 7])

        # Path A -> B $ -> X combines U01 (row 1, Peso=2) and U03 (row 3, Peso=3) = 5
        abx = paths[(paths["Ingresso"] == "A") & (paths["Visita"] == "B $") & (paths["Esito"] == "X")]
        self.assertEqual(len(abx), 1)
        self.assertEqual(int(abx.iloc[0]["Count"]), 5)
        self.assertAlmostEqual(float(abx.iloc[0]["Fraction"]), 5 / 16)
        self.assertEqual(int(abx.iloc[0]["Source row count"]), 2)
        self.assertEqual(abx.iloc[0]["Source rows"], "1, 3")

        # Skipped rows with first missing stage (U09 -> row 9 Visita, U10 -> row 10 Esito)
        self.assertEqual(skipped["Source row"].tolist(), [9, 10])
        self.assertEqual(skipped["First missing stage"].tolist(), ["Visita", "Esito"])
        self.assertEqual(skipped["Reason"].tolist(), ["Missing value", "Missing value"])

        # Ribbon width invariants (< 1e-9 everywhere along Bézier curve)
        meta = getattr(res.figure, engine.ATTR_DATA)
        patches = res.figure.axes[0]._tramastat_alluvial_ribbons
        seg_idx = 0
        for p in meta["paths"]:
            expected_w = float(p["count"])
            for seg in p["segments"]:
                self.assertLess(abs(seg["width_left"] - expected_w), 1e-9)
                self.assertLess(abs(seg["width_right"] - expected_w), 1e-9)
                for w_t in _bezier_thickness_at(patches[seg_idx]):
                    self.assertLess(abs(w_t - expected_w), 1e-9)
                seg_idx += 1

    def test_visite_two_stages_unweighted_matches_specification(self):
        df = _visite_frame()
        opts = {
            engine.STAGES: ["Ingresso", "Esito"],
            engine.COUNT: None,
            engine.AXIS_MODE: engine.AXIS_PERCENT,
        }
        res = analyse(engine.METHOD, df, opts)
        settings = res.tables[engine.SETTINGS_SHEET]["Value"]
        self.assertEqual(int(settings["Included rows"]), 9)
        self.assertEqual(int(settings["Excluded rows"]), 1)
        self.assertEqual(int(settings["Total count"]), 9)

        skipped = res.tables[engine.SKIPPED_SHEET]
        self.assertEqual(skipped["Source row"].tolist(), [10])
        self.assertEqual(skipped["First missing stage"].tolist(), ["Esito"])

        # In percentage mode, widths are 100 * count / total within 1e-9
        meta = getattr(res.figure, engine.ATTR_DATA)
        patches = res.figure.axes[0]._tramastat_alluvial_ribbons
        seg_idx = 0
        for p in meta["paths"]:
            expected_w = float(Fraction(int(p["count"]) * 100, 9))
            for seg in p["segments"]:
                self.assertLess(abs(seg["width_left"] - expected_w), 1e-9)
                self.assertLess(abs(seg["width_right"] - expected_w), 1e-9)
                for w_t in _bezier_thickness_at(patches[seg_idx]):
                    self.assertLess(abs(w_t - expected_w), 1e-9)
                seg_idx += 1

    def test_count_validation_rejects_non_positive_non_integer_and_oversize(self):
        # Explicit packet fixture peso-invalido.csv
        bad_df = _peso_invalido_frame()
        opts = {engine.STAGES: ["Ingresso", "Visita", "Esito"], engine.COUNT: "Peso"}
        with self.assertRaises(FieldError) as ctx:
            engine.check_options(bad_df, opts)
        self.assertEqual(ctx.exception.field, engine.COUNT)
        self.assertIn("row 2", str(ctx.exception))

        base = pd.DataFrame({"S1": ["A", "B"], "S2": ["X", "Y"]})
        invalid_cases = [
            ([0, 2], "zero"),
            ([-1, 2], "negative"),
            ([True, False], "boolean"),
            ([1, None], "missing"),
            ([1, float("nan")], "missing"),
            ([1, float("inf")], "non-finite"),
            ([1, 2**53 + 1], "exceeds"),
            ([2**53, 1], "exceeds"),
            (pd.array([1, pd.NA], dtype="Int64"), "missing"),
            (pd.array([1, pd.NA], dtype="UInt64"), "missing"),
            (["1", "1e100"], "exceeds"),
        ]
        for counts, tag in invalid_cases:
            df = base.assign(W=counts)
            with self.assertRaises(FieldError, msg=f"counts={counts}") as cctx:
                engine.check_options(df, {engine.STAGES: ["S1", "S2"], engine.COUNT: "W"})
            self.assertEqual(cctx.exception.field, engine.COUNT)
            self.assertIn(tag, str(cctx.exception).casefold())

        # Boundary exact 2^53 single row succeeds cleanly
        ok_df = pd.DataFrame({"S1": ["A"], "S2": ["X"], "W": [2**53]})
        res = analyse(engine.METHOD, ok_df, {engine.STAGES: ["S1", "S2"], engine.COUNT: "W"})
        self.assertEqual(int(res.tables[engine.SETTINGS_SHEET]["Value"]["Total count"]), 2**53)

    def test_literal_labels_cannot_collide_with_disambiguation(self):
        labels = [0, "0", "'0'", "0 [str]"]
        frame = pd.DataFrame({"S1": pd.Series(labels, dtype=object), "S2": ["X"] * len(labels)})
        stages = ["S1", "S2"]
        order = engine.proposed_levels(frame, stages)
        self.assertEqual(len(set(order["S1"])), len(labels))
        self.assertIn("'0'", order["S1"])
        self.assertIn("0 [str]", order["S1"])
        result = analyse(engine.METHOD, frame, {engine.STAGES: stages, engine.LEVEL_ORDERS: order})
        paths = getattr(result.figure, engine.ATTR_DATA)["paths"]
        self.assertEqual({path["tokens"][0] for path in paths}, {"int:0", "str:0", "str:'0'", "str:0 [str]"})
        self.assertEqual([path["count"] for path in paths], [1] * len(labels))

    def test_nullable_integer_snapshot_preserves_adjacent_large_categories(self):
        stages = ["S1", "S2"]
        frame = pd.DataFrame({"S1": pd.array([2**53, pd.NA], dtype="Int64"), "S2": ["X", "Y"]})
        initial = engine.frame_snapshot_signature(frame, stages, None)
        self.assertEqual(initial, engine.frame_snapshot_signature(frame.copy(), stages, None))
        frame.loc[0, "S1"] = 2**53 + 1
        self.assertNotEqual(initial, engine.frame_snapshot_signature(frame, stages, None))

    def test_excluded_cells_skip_entire_row_and_detect_new_levels(self):
        df = _visite_frame()
        df.attrs["excluded_cells"] = [(0, "Visita")]  # U01 excluded at Visita -> exits all stages
        opts = {
            engine.STAGES: ["Ingresso", "Visita", "Esito"],
            engine.COUNT: "Peso",
            engine.LEVEL_ORDERS: {
                "Ingresso": ["A", "B $", "0"],
                "Visita": ["B $", "A"],
                "Esito": ["X", "Y", "C"],
            },
        }
        res = analyse(engine.METHOD, df, opts)
        skipped = res.tables[engine.SKIPPED_SHEET]
        self.assertEqual(skipped.iloc[0]["Source row"], 1)
        self.assertEqual(skipped.iloc[0]["First missing stage"], "Visita")
        self.assertEqual(skipped.iloc[0]["Reason"], "Excluded cell")
        self.assertEqual(int(res.tables[engine.SETTINGS_SHEET]["Value"]["Total count"]), 14)

        # Disappeared level (if "0" rows were excluded) does NOT raise when confirmed order still lists "0"
        df2 = _visite_frame()
        df2.attrs["excluded_cells"] = [(4, "Ingresso"), (6, "Ingresso")]  # U05 and U07 excluded -> "0" disappears
        res2 = analyse(engine.METHOD, df2, opts)
        nodes2 = res2.tables[engine.NODES_SHEET]
        zero_row = nodes2[(nodes2["Stage"] == "Ingresso") & (nodes2["Level"] == "0")]
        self.assertEqual(int(zero_row.iloc[0]["Count"]), 0)

        # Newly appearing valid level absent from confirmed LEVEL_ORDERS raises FieldError(LEVEL_ORDERS)
        df3 = _visite_frame()
        df3.loc[1, "Visita"] = "Controllo"
        with self.assertRaises(FieldError) as nctx:
            analyse(engine.METHOD, df3, opts)
        self.assertEqual(nctx.exception.field, engine.LEVEL_ORDERS)
        self.assertIn("Visita", str(nctx.exception))
        self.assertIn("Controllo", str(nctx.exception))

    def test_level_order_reordering_moves_nodes_visually_and_preserves_colors(self):
        df = _visite_frame()
        base_opts = {
            engine.STAGES: ["Ingresso", "Esito"],
            engine.LEVEL_ORDERS: {"Ingresso": ["A", "B $", "0"], "Esito": ["X", "Y", "C"]},
            engine.AXIS_MODE: engine.AXIS_COUNTS,
        }
        res1 = analyse(engine.METHOD, df, base_opts)
        meta1 = getattr(res1.figure, engine.ATTR_DATA)
        stage0_1 = {n["label"]: n for n in meta1["nodes"] if n["stage_idx"] == 0}
        self.assertGreater(stage0_1["A"]["y0"], stage0_1["B $"]["y0"])
        self.assertGreater(stage0_1["B $"]["y0"], stage0_1["0"]["y0"])

        # Reordering 0 above A moves node 0 visually higher than A
        reordered_opts = {
            **base_opts,
            engine.LEVEL_ORDERS: {"Ingresso": ["0", "B $", "A"], "Esito": ["X", "Y", "C"]},
        }
        res2 = analyse(engine.METHOD, df, reordered_opts)
        meta2 = getattr(res2.figure, engine.ATTR_DATA)
        stage0_2 = {n["label"]: n for n in meta2["nodes"] if n["stage_idx"] == 0}
        self.assertGreater(stage0_2["0"]["y0"], stage0_2["B $"]["y0"])
        self.assertGreater(stage0_2["B $"]["y0"], stage0_2["A"]["y0"])

        # Switching Counts -> Percentages reuses cache and preserves category-to-color mapping
        before_agg = engine.STATS["aggregations"]
        before_reuse = engine.STATS["reused"]
        pct_opts = {**reordered_opts, engine.AXIS_MODE: engine.AXIS_PERCENT}
        res_pct = analyse(engine.METHOD, df, pct_opts)
        self.assertEqual(engine.STATS["aggregations"], before_agg)
        self.assertEqual(engine.STATS["reused"], before_reuse + 1)

        c_cnt = {p["labels"][0]: p["color"] for p in meta2["paths"]}
        c_pct = {p["labels"][0]: p["color"] for p in getattr(res_pct.figure, engine.ATTR_DATA)["paths"]}
        self.assertEqual(c_cnt, c_pct)

        # Custom Inspector fill color persists when switching Counts <-> Percentages
        style = {"groups": {"alluvial:cat:str:0": {"color": "#ff5500"}}}
        apply_style(res2.figure, style)
        new_style = engine.style_after_parameter_change(
            style,
            reordered_opts,
            pct_opts,
        )
        self.assertIn("groups", new_style)
        apply_style(res_pct.figure, new_style)
        self.assertEqual(len(graph_groups(res2.figure.axes[0])), len(graph_groups(res_pct.figure.axes[0])))

    def test_readability_limits_checked_before_building_artists(self):
        many_lvls = pd.DataFrame(
            {
                "S1": [f"L{i}" for i in range(engine.MAX_LEVELS_PER_STAGE + 1)],
                "S2": ["X"] * (engine.MAX_LEVELS_PER_STAGE + 1),
            }
        )
        with self.assertRaises(FieldError) as ctx1:
            analyse(engine.METHOD, many_lvls, {engine.STAGES: ["S1", "S2"]})
        self.assertIn(str(engine.MAX_LEVELS_PER_STAGE), str(ctx1.exception))

        # 17 x 17 = 289 distinct paths (> MAX_PATHS=256), each stage <= 17 <= 24
        s1, s2 = [], []
        for i in range(17):
            for j in range(17):
                s1.append(f"A{i}")
                s2.append(f"B{j}")
        many_paths = pd.DataFrame({"S1": s1, "S2": s2})
        with self.assertRaises(FieldError) as ctx2:
            analyse(engine.METHOD, many_paths, {engine.STAGES: ["S1", "S2"]})
        self.assertEqual(ctx2.exception.field, engine.STAGES)
        self.assertIn(str(engine.MAX_PATHS), str(ctx2.exception))

    def test_vector_exports_and_aggregated_artist_count(self):
        # 500 observations forming only 2 distinct paths -> 2 ribbons + 4 node patches, NOT 500 artists
        df = pd.DataFrame(
            {
                "S1": ["A"] * 300 + ["B"] * 200,
                "S2": ["X"] * 300 + ["Y"] * 200,
            }
        )
        res = analyse(engine.METHOD, df, {engine.STAGES: ["S1", "S2"]})
        ax = res.figure.axes[0]
        self.assertEqual(len(ax._tramastat_alluvial_ribbons), 2)
        self.assertEqual(len(ax._tramastat_alluvial_stage0_nodes) + len(ax._tramastat_alluvial_other_nodes), 4)

        for fmt in ("svg", "pdf", "png"):
            buf = io.BytesIO()
            res.figure.savefig(buf, format=fmt)
            data = buf.getvalue()
            self.assertGreater(len(data), 500)
            if fmt == "svg":
                svg_text = data.decode("utf-8")
                self.assertIn("alluvial-ribbon-", svg_text)
                self.assertIn("alluvial-node-", svg_text)

    def test_cross_stage_identical_levels_stay_separate_and_bilingual_labels(self):
        df = pd.DataFrame({"Before": ["Yes", "Yes", "No"], "After": ["Yes", "No", "No"]})
        with _language("it"):
            res = analyse(engine.METHOD, df, {engine.STAGES: ["Before", "After"], engine.AXIS_MODE: engine.AXIS_PERCENT})
            meta = getattr(res.figure, engine.ATTR_DATA)
            self.assertEqual(len([n for n in meta["nodes"] if n["stage_idx"] == 0]), 2)
            self.assertEqual(len([n for n in meta["nodes"] if n["stage_idx"] == 1]), 2)
            self.assertIn("Grafico alluviale:", res.figure.axes[0].get_title())
            self.assertEqual(res.figure.axes[0].get_ylabel(), "Percentuale sul totale (%)")
            res.figure.axes[0].get_figure()
            node_tip = engine.format_node_tooltip(meta["nodes"][0])
            self.assertIn("Conteggio:", node_tip)


if __name__ == "__main__":
    unittest.main()
