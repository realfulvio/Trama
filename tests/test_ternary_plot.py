"""Unit tests for the pure Ternary plot engine (analisi.ternary_plot)."""
from __future__ import annotations

from io import BytesIO
from math import isclose, sqrt
import threading
import unittest

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.collections import PathCollection
import numpy as np
import pandas as pd

from analisi import ternary_plot as engine
from analisi import ternary_plot_labels
from analisi.analysis_chain import ChainCancelled
from analisi.i18n import set_language
from analisi.presentation import apply_style
from analisi.processing import FieldError
from analisi.workbench import GROUPS, METHODS, analyse as run_analysis


def _sample_frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "ID": ["S01", "S02", "S03", "S04", "S05", "S06", "S07", "S08", "S09", "S10"],
            "A": [100.0, 0.0, 0.0, 1.0, 20.0, 2.0, np.nan, 0.0, 4.0, 1.0],
            "B": [0.0, 1.0, 0.0, 1.0, 20.0, 3.0, 1.0, 0.0, -1.0, 1.0],
            "C": [0.0, 0.0, 5.0, 1.0, 20.0, 5.0, 2.0, 0.0, 1.0, 0.0],
            "Zona": ["Nord", "Nord", "Sud", "Nord", "Sud", "Sud", "Sud", "Nord", "Sud", "Nord"],
        }
    )


class TernaryPlotEngineTests(unittest.TestCase):
    def setUp(self):
        set_language("en")
        engine.clear_cache()
        engine.reset_cache_stats()

    def tearDown(self):
        set_language("en")
        engine.clear_cache()

    def test_registered_in_workbench_and_graphing(self):
        self.assertIn(engine.METHOD, METHODS)
        self.assertIn(engine.METHOD, GROUPS["Graphing"])

    def test_exact_coordinates_rotation_and_skips(self):
        frame = _sample_frame()
        before = frame.copy(deep=True)

        opts = {
            engine.LEFT_A: "A",
            engine.RIGHT_B: "B",
            engine.TOP_C: "C",
            engine.ROW_ID: "ID",
            engine.GROUP: "Zona",
            engine.SCALE: engine.SCALE_PERCENT,
            engine.GRID_STEP: 20,
            engine.SHOW_IDS: False,
        }
        res = run_analysis(engine.METHOD, frame, opts)
        # Source worksheet must remain untouched
        pd.testing.assert_frame_equal(frame, before, check_exact=True)

        coords = res.tables[engine.COORDINATES_SHEET]
        skipped = res.tables[engine.SKIPPED_SHEET]
        self.assertEqual(list(coords["ID"]), ["S01", "S02", "S03", "S04", "S05", "S06", "S10"])
        self.assertEqual(list(coords["Source row"]), [1, 2, 3, 4, 5, 6, 10])
        self.assertEqual(dict(zip(skipped["ID"], skipped["Code"])), {"S07": "missing", "S08": "zero", "S09": "negative"})

        # Vertices, edge, and center
        by_id = {row["ID"]: row for _, row in coords.iterrows()}
        self.assertAlmostEqual(by_id["S01"]["x"], 0.0, places=12)
        self.assertAlmostEqual(by_id["S01"]["y"], 0.0, places=12)
        self.assertAlmostEqual(by_id["S02"]["x"], 1.0, places=12)
        self.assertAlmostEqual(by_id["S02"]["y"], 0.0, places=12)
        self.assertAlmostEqual(by_id["S03"]["x"], 0.5, places=12)
        self.assertAlmostEqual(by_id["S03"]["y"], sqrt(3.0) / 2.0, places=12)
        self.assertAlmostEqual(by_id["S10"]["x"], 0.5, places=12)
        self.assertAlmostEqual(by_id["S10"]["y"], 0.0, places=12)
        for sid in ("S04", "S05"):
            self.assertAlmostEqual(by_id[sid]["x"], 0.5, places=12)
            self.assertAlmostEqual(by_id[sid]["y"], sqrt(3.0) / 6.0, places=12)

        # Rotation B, C, A
        rot_opts = {**opts, engine.LEFT_A: "B", engine.RIGHT_B: "C", engine.TOP_C: "A"}
        rot_res = engine.ternary_plot(frame, rot_opts)
        rot_by_id = {row["ID"]: row for _, row in rot_res.tables[engine.COORDINATES_SHEET].iterrows()}
        self.assertAlmostEqual(rot_by_id["S01"]["x"], 0.5, places=12)
        self.assertAlmostEqual(rot_by_id["S01"]["y"], sqrt(3.0) / 2.0, places=12)
        self.assertAlmostEqual(rot_by_id["S06"]["x"], 0.6, places=12)
        self.assertAlmostEqual(rot_by_id["S06"]["y"], sqrt(3.0) * 0.2 / 2.0, places=12)

    def test_proportional_triples_and_extreme_rescaling(self):
        frame = pd.DataFrame(
            {
                "ID": ["Small", "Unit", "Large", "Huge", "Tiny"],
                "A": [2.0, 20.0, 2e6, 2e200, 2e-200],
                "B": [3.0, 30.0, 3e6, 3e200, 3e-200],
                "C": [5.0, 50.0, 5e6, 5e200, 5e-200],
            }
        )
        res = engine.ternary_plot(
            frame,
            {engine.LEFT_A: "A", engine.RIGHT_B: "B", engine.TOP_C: "C", engine.ROW_ID: "ID"},
        )
        coords = res.tables[engine.COORDINATES_SHEET]
        self.assertEqual(len(coords), 5)
        for _, row in coords.iterrows():
            self.assertTrue(isclose(float(row["Share A"]), 0.2, rel_tol=1e-12, abs_tol=1e-12))
            self.assertTrue(isclose(float(row["Share B"]), 0.3, rel_tol=1e-12, abs_tol=1e-12))
            self.assertTrue(isclose(float(row["Share C"]), 0.5, rel_tol=1e-12, abs_tol=1e-12))
            self.assertTrue(isclose(float(row["x"]), 0.55, rel_tol=1e-12, abs_tol=1e-12))
            self.assertTrue(isclose(float(row["y"]), sqrt(3.0) * 0.25, rel_tol=1e-12, abs_tol=1e-12))

        # Extreme values near float64 max (direct sum overflows, preventive rescaling succeeds)
        huge_frame = pd.DataFrame({"A": [1e308], "B": [1e308], "C": [1e308]})
        huge_res = engine.ternary_plot(huge_frame, {engine.LEFT_A: "A", engine.RIGHT_B: "B", engine.TOP_C: "C"})
        row0 = huge_res.tables[engine.COORDINATES_SHEET].iloc[0]
        self.assertTrue(isclose(float(row0["Share A"]), 1.0 / 3.0, rel_tol=1e-12, abs_tol=1e-12))
        self.assertTrue(isclose(float(row0["x"]), 0.5, rel_tol=1e-12, abs_tol=1e-12))
        self.assertTrue(isclose(float(row0["y"]), sqrt(3.0) / 6.0, rel_tol=1e-12, abs_tol=1e-12))

    def test_excluded_and_non_finite_and_no_valid_rows(self):
        frame = pd.DataFrame(
            {
                "ID": ["Excl", "Miss", "Inf", "Neg", "Zero", "Good"],
                "A": [1.0, None, float("inf"), -1.0, 0.0, 1.0],
                "B": [2.0, 1.0, 1.0, 2.0, 0.0, 0.0],
                "C": [3.0, 1.0, 1.0, 2.0, 0.0, 0.0],
            }
        )
        frame.attrs["excluded_cells"] = {(0, "A")}
        res = engine.ternary_plot(
            frame,
            {engine.LEFT_A: "A", engine.RIGHT_B: "B", engine.TOP_C: "C", engine.ROW_ID: "ID"},
        )
        coords = res.tables[engine.COORDINATES_SHEET]
        skipped = res.tables[engine.SKIPPED_SHEET]
        self.assertEqual(list(coords["ID"]), ["Good"])
        self.assertEqual(
            dict(zip(skipped["ID"], skipped["Code"])),
            {"Excl": "excluded", "Miss": "missing", "Inf": "non_finite", "Neg": "negative", "Zero": "zero"},
        )

        # When zero valid rows remain, raise descriptive FieldError and never emit a dummy figure
        bad = frame.iloc[:5].copy()
        bad.attrs["excluded_cells"] = {(0, "A")}
        with self.assertRaises(FieldError) as ctx:
            engine.ternary_plot(bad, {engine.LEFT_A: "A", engine.RIGHT_B: "B", engine.TOP_C: "C"})
        self.assertIn("No valid rows", str(ctx.exception))

    def test_recipe_validation_outside_gui(self):
        frame = _sample_frame()
        # Duplicate columns
        with self.assertRaises(FieldError) as ctx:
            engine.check_options(frame, {engine.LEFT_A: "A", engine.RIGHT_B: "A", engine.TOP_C: "C"})
        self.assertEqual(ctx.exception.field, engine.RIGHT_B)

        # Unknown column
        with self.assertRaises(FieldError) as ctx:
            engine.check_options(frame, {engine.LEFT_A: "A", engine.RIGHT_B: "B", engine.TOP_C: "MissingCol"})
        self.assertEqual(ctx.exception.field, engine.TOP_C)

        # Invalid scale & grid step
        with self.assertRaises(FieldError) as ctx:
            engine.check_options(frame, {engine.LEFT_A: "A", engine.RIGHT_B: "B", engine.TOP_C: "C", engine.SCALE: "Bad"})
        self.assertEqual(ctx.exception.field, engine.SCALE)

        with self.assertRaises(FieldError) as ctx:
            engine.check_options(frame, {engine.LEFT_A: "A", engine.RIGHT_B: "B", engine.TOP_C: "C", engine.GRID_STEP: 15})
        self.assertEqual(ctx.exception.field, engine.GRID_STEP)

        # Non-numeric / boolean column rejected
        bad_df = pd.DataFrame({"A": [True, False], "B": [1.0, 2.0], "C": [1.0, 2.0], "T": ["x", "y"]})
        with self.assertRaises(FieldError):
            engine.ternary_plot(bad_df, {engine.LEFT_A: "A", engine.RIGHT_B: "B", engine.TOP_C: "C"})
        with self.assertRaises(FieldError):
            engine.ternary_plot(bad_df, {engine.LEFT_A: "T", engine.RIGHT_B: "B", engine.TOP_C: "C"})

    def test_cache_reuse_on_style_changes_and_invalidation_on_data_changes(self):
        frame = _sample_frame()
        base = {
            engine.LEFT_A: "A",
            engine.RIGHT_B: "B",
            engine.TOP_C: "C",
            engine.ROW_ID: "ID",
            engine.GROUP: "Zona",
            engine.SCALE: engine.SCALE_PERCENT,
            engine.GRID_STEP: 20,
            engine.SHOW_IDS: False,
        }
        engine.ternary_plot(frame, base)
        self.assertEqual(engine.cache_stats(), {"computations": 1, "reused": 0})

        # Style-only changes must reuse normalized dataset without recomputation
        engine.ternary_plot(frame, {**base, engine.SCALE: engine.SCALE_FRACTION})
        engine.ternary_plot(frame, {**base, engine.GRID_STEP: 10})
        engine.ternary_plot(frame, {**base, engine.GRID_STEP: 25, engine.SHOW_IDS: True})
        self.assertEqual(engine.cache_stats(), {"computations": 1, "reused": 3})

        # Rotation invalidates cache
        engine.ternary_plot(frame, {**base, engine.LEFT_A: "B", engine.RIGHT_B: "C", engine.TOP_C: "A"})
        self.assertEqual(engine.cache_stats(), {"computations": 2, "reused": 3})

        # Data edit invalidates cache
        edited = frame.copy()
        edited.loc[3, "B"] = 4.0
        engine.ternary_plot(edited, base)
        self.assertEqual(engine.cache_stats(), {"computations": 3, "reused": 3})

    def test_vector_svg_pdf_export_equilateral_geometry_and_artist_count(self):
        frame = _sample_frame()
        res = engine.ternary_plot(
            frame,
            {
                engine.LEFT_A: "A",
                engine.RIGHT_B: "B",
                engine.TOP_C: "C",
                engine.ROW_ID: "ID",
                engine.GROUP: "Zona",
                engine.GRID_STEP: 25,
                engine.SHOW_IDS: True,
            },
        )
        fig = res.figure
        ax = fig.axes[0]
        self.assertEqual(ax.get_aspect(), 1.0)

        # Apply style and verify equilateral aspect and hidden rectangular spines survive
        apply_style(fig, {"title": "Custom Ternary", "frame": "box"})
        self.assertEqual(ax.get_aspect(), 1.0)
        self.assertFalse(any(spine.get_visible() for spine in ax.spines.values()))

        # Export to SVG and verify vector text/grid without rasterization
        svg_buf = BytesIO()
        fig.savefig(svg_buf, format="svg")
        svg_text = svg_buf.getvalue().decode("utf-8")
        self.assertNotIn("<image", svg_text)
        self.assertIn("ternary-grid", svg_text)
        self.assertIn("ternary-border", svg_text)

        # Export to PDF and verify valid non-empty vector PDF
        pdf_buf = BytesIO()
        fig.savefig(pdf_buf, format="pdf")
        pdf_bytes = pdf_buf.getvalue()
        self.assertTrue(pdf_bytes.startswith(b"%PDF-"))
        self.assertGreater(len(pdf_bytes), 2000)

        # Check resize preserves equilateral display aspect
        for size in ((4.0, 4.0), (10.0, 4.0), (4.0, 8.0)):
            fig.set_size_inches(*size)
            FigureCanvasAgg(fig).draw()
            p0 = ax.transData.transform((0.0, 0.0))
            p1 = ax.transData.transform((1.0, 0.0))
            p2 = ax.transData.transform((0.5, sqrt(3.0) / 2.0))
            width_px = abs(p1[0] - p0[0])
            height_px = abs(p2[1] - p0[1])
            self.assertAlmostEqual(height_px / width_px, sqrt(3.0) / 2.0, places=5)

        # O(1) artists on 5,000 rows
        rng = np.random.default_rng(7)
        big = pd.DataFrame(
            {
                "A": rng.uniform(1, 100, 5000),
                "B": rng.uniform(0, 100, 5000),
                "C": rng.uniform(0, 100, 5000),
                "G": np.where(np.arange(5000) % 2 == 0, "G1", "G2"),
            }
        )
        big_res = engine.ternary_plot(big, {engine.LEFT_A: "A", engine.RIGHT_B: "B", engine.TOP_C: "C", engine.GROUP: "G"})
        path_colls = [c for c in big_res.figure.axes[0].collections if isinstance(c, PathCollection)]
        self.assertEqual(len(path_colls), 2)

    def test_spatial_hit_index_coincident_and_visibility_and_cancel(self):
        frame = _sample_frame()
        res = engine.ternary_plot(
            frame,
            {engine.LEFT_A: "A", engine.RIGHT_B: "B", engine.TOP_C: "C", engine.ROW_ID: "ID", engine.GROUP: "Zona"},
        )
        meta = getattr(res.figure, engine.ATTR_DATA)
        hits = engine.find_candidates_at_data(meta, 0.5, sqrt(3.0) / 6.0, 0.02)
        self.assertEqual([meta["ids"][i] for i in hits], ["S04", "S05"])

        # Hide Nord -> only Sud (S05) remains clickable
        meta["group_entries"][0]["collection"].set_visible(False)
        hits_after_hide = engine.find_candidates_at_data(meta, 0.5, sqrt(3.0) / 6.0, 0.02)
        self.assertEqual([meta["ids"][i] for i in hits_after_hide], ["S05"])

        # Cancellation before calculation raises ChainCancelled cleanly
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(ChainCancelled):
            engine.ternary_plot(frame, {engine.LEFT_A: "A", engine.RIGHT_B: "B", engine.TOP_C: "C"}, cancel=cancel)

    def test_localized_labels_it_en(self):
        frame = _sample_frame()
        res = engine.ternary_plot(
            frame,
            {engine.LEFT_A: "A", engine.RIGHT_B: "B", engine.TOP_C: "C", engine.ROW_ID: "ID", engine.GROUP: "Zona"},
        )
        set_language("it")
        cap, headers = ternary_plot_labels.labels(engine.COORDINATES_SHEET, res.tables[engine.COORDINATES_SHEET])
        self.assertEqual(cap, "Coordinate")
        self.assertEqual(headers["Share A"], "Quota A (A)")
        skipped_it = ternary_plot_labels.cells(engine.SKIPPED_SHEET, res.tables[engine.SKIPPED_SHEET])
        self.assertIn("Valore mancante", list(skipped_it["Reason"]))
        self.assertIn("Somma nulla", list(skipped_it["Reason"]))
        self.assertIn("Valore negativo", list(skipped_it["Reason"]))


if __name__ == "__main__":
    unittest.main()
