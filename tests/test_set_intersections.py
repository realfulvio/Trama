"""Unit tests for the Set intersections (UpSet) analysis engine."""
from __future__ import annotations

import io
from pathlib import Path
import sys
import unittest
import xml.etree.ElementTree as ET

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analisi import set_intersections as engine  # noqa: E402
from analisi.data import load_tables  # noqa: E402
from analisi.figure_export import export_figure  # noqa: E402
from analisi.i18n import set_language  # noqa: E402
from analisi.processing import FieldError  # noqa: E402

PACK_DIR = Path(__file__).resolve().parents[2] / "trama-intersezioni-insiemi-pack"


class SetIntersectionsEngineTests(unittest.TestCase):
    def setUp(self):
        engine.clear_cache()
        engine.STATS["aggregations"] = 0
        engine.STATS["reused"] = 0
        set_language("en")

    def tearDown(self):
        set_language("en")

    def test_precedence_excluded_then_invalid_then_missing(self):
        # Row 0: excluded in B AND invalid in A + missing in C -> must exit as excluded!
        # Row 1: no exclusions, missing in A AND invalid in C -> must raise FieldError on (row 2, C)!
        frame = pd.DataFrame(
            {
                "ID": ["R1", "R2", "R3"],
                "A": [2, pd.NA, 1],
                "B $": [1, 0, 1],
                "C": [pd.NA, 9, 0],
            }
        )
        frame.attrs["excluded_cells"] = [(0, "B $")]
        with self.assertRaises(FieldError) as ctx:
            engine.set_intersections(
                frame,
                {engine.SETS: ["A", "B $", "C"], engine.ROW_ID: "ID"},
            )
        self.assertEqual(ctx.exception.field, engine.SETS)
        self.assertEqual(ctx.exception.details["row"], "R2")
        self.assertEqual(ctx.exception.details["column"], "C")

        # Fix R2's C to valid 1; R1 still has invalid A=2, but B $ is excluded -> R1 exits as excluded!
        frame2 = frame.copy()
        frame2.loc[1, "C"] = 1
        frame2.attrs["excluded_cells"] = [(0, "B $")]
        res = engine.set_intersections(
            frame2,
            {engine.SETS: ["A", "B $", "C"], engine.ROW_ID: "ID"},
        )
        skipped = res.tables[engine.SKIPPED_SHEET]
        self.assertEqual(len(skipped), 2)
        self.assertEqual(list(skipped["Row label"]), ["R1", "R2"])
        self.assertEqual(list(skipped["Reason"]), ["Excluded cell", "Missing value"])
        self.assertEqual(int(res.tables[engine.SETTINGS_SHEET]["Value"]["Classified rows"]), 1)

    def test_nullable_booleans_and_numeric_types_accepted_while_text_rejected(self):
        frame = pd.DataFrame(
            {
                "S1": pd.array([True, False, True, pd.NA, False], dtype="boolean"),
                "S2": pd.array([1, 0, pd.NA, 1, 1], dtype="Int64"),
                "S3": pd.array([0.0, 1.0, 1.0, 0.0, np.nan], dtype="Float64"),
                "S4": [True, False, False, False, True],
            }
        )
        res = engine.set_intersections(
            frame,
            {engine.SETS: ["S1", "S2", "S3", "S4"], engine.INCLUDE_EMPTY: True},
        )
        self.assertEqual(int(res.tables[engine.SETTINGS_SHEET]["Value"]["Classified rows"]), 2)
        self.assertEqual(int(res.tables[engine.SETTINGS_SHEET]["Value"]["Missing-value rows"]), 3)
        inter = res.tables[engine.INTERSECTIONS_SHEET]
        self.assertEqual(list(inter["Mask"]), [4, 11])

        for bad_col in (
            pd.Series(["True", "False", "True"], dtype="string"),
            pd.Series(["Vero", "Falso", "Vero"], dtype="object"),
            pd.Series(["0", "1", "0"], dtype="string"),
            pd.Series([0, 1, 0.5], dtype="float64"),
            pd.Series([0, 1, np.inf], dtype="float64"),
            pd.Series([0, 1, -1], dtype="int64"),
        ):
            bad_df = pd.DataFrame({"A": bad_col, "B": [0, 1, 0], "C": [1, 0, 1]})
            with self.assertRaises(FieldError):
                engine.check_options(bad_df, {engine.SETS: ["A", "B", "C"]})

    def test_special_headers_and_4096_combinations_for_12_sets(self):
        # Construct all 2^12 = 4096 binary combinations with spaces, parentheses, and $ in names.
        k = 12
        names = [f"Set ({i + 1}) [$]" for i in range(k)]
        masks = np.arange(1 << k, dtype=np.uint16)
        data = {name: ((masks >> i) & 1).astype(np.int64) for i, name in enumerate(names)}
        # Add an extra copy of mask 7 so mask 7 has count=2 and ranks first!
        df = pd.DataFrame(data)
        df = pd.concat([df, df.iloc[[7]]], ignore_index=True)

        res = engine.set_intersections(
            df,
            {
                engine.SETS: names,
                engine.MAX_COMBINATIONS: 40,
                engine.INCLUDE_EMPTY: True,
            },
        )
        inter = res.tables[engine.INTERSECTIONS_SHEET]
        sets_tbl = res.tables[engine.SETS_SHEET]
        self.assertEqual(len(inter), 4096)
        self.assertEqual(len(sets_tbl), 12)
        self.assertEqual(int(inter["Mask"].iloc[0]), 7)
        self.assertEqual(int(inter["Count"].iloc[0]), 2)
        # Tie-breaking on count==1 must be ascending numeric mask (0, 1, 2, ...)
        self.assertEqual(list(inter["Mask"].iloc[1:6]), [0, 1, 2, 3, 4])
        self.assertEqual(int((inter["In graph"] == "Yes").sum()), 40)

        meta = getattr(res.figure, engine.ATTR_DATA)
        self.assertEqual(len(meta["plotted"]), 40)
        self.assertEqual(meta["omitted_count"], 4056)

        # Verify pure vector SVG export (0 raster <image> elements) and clean layout
        svg_buf = io.BytesIO()
        res.figure.savefig(svg_buf, format="svg")
        root = ET.fromstring(svg_buf.getvalue())
        self.assertEqual(len(root.findall(".//{http://www.w3.org/2000/svg}image")), 0)

    def test_cache_reused_when_display_options_change(self):
        df = pd.DataFrame(
            {
                "A": [0, 1, 1, 0, 1],
                "B": [0, 1, 0, 1, 1],
                "C": [0, 0, 1, 0, 1],
            }
        )
        res1 = engine.set_intersections(df, {engine.SETS: ["A", "B", "C"], engine.MAX_COMBINATIONS: 20, engine.INCLUDE_EMPTY: True})
        self.assertEqual(engine.STATS["aggregations"], 1)
        self.assertEqual(engine.STATS["reused"], 0)

        res2 = engine.set_intersections(df, {engine.SETS: ["A", "B", "C"], engine.MAX_COMBINATIONS: 10, engine.INCLUDE_EMPTY: False})
        self.assertEqual(engine.STATS["aggregations"], 1)
        self.assertEqual(engine.STATS["reused"], 1)
        # Denominator of shares stays 5 even when 000 is hidden!
        self.assertAlmostEqual(float(res2.tables[engine.INTERSECTIONS_SHEET]["Share"].iloc[0]), 1.0 / 5.0)
        meta2 = getattr(res2.figure, engine.ATTR_DATA)
        self.assertEqual([item["mask"] for item in meta2["plotted"]], [2, 3, 5, 7])

    def test_zero_classifiable_rows_explains_reason_with_empty_graph(self):
        df = pd.DataFrame({"A": [1, pd.NA], "B": [pd.NA, 0], "C": [0, 1]})
        df.attrs["excluded_cells"] = [(0, "C")]
        res = engine.set_intersections(df, {engine.SETS: ["A", "B", "C"]})
        self.assertEqual(len(res.tables[engine.INTERSECTIONS_SHEET]), 0)
        self.assertEqual(list(res.tables[engine.SETS_SHEET]["Count"]), [0, 0, 0])
        self.assertEqual(len(res.tables[engine.SKIPPED_SHEET]), 2)
        self.assertIsNotNone(res.figure)
        texts = [t.get_text() for t in res.figure.axes[0].texts]
        self.assertTrue(any("1 excluded" in t and "1 with missing" in t for t in texts), texts)

    def test_pack_csv_loader_if_present(self):
        if not PACK_DIR.is_dir():
            self.skipTest("Spec pack folder not present")
        adesioni = next(iter(load_tables(PACK_DIR / "adesioni.csv").values()))
        adesioni.attrs["excluded_cells"] = [(8, "C")]
        res = engine.set_intersections(adesioni, {engine.SETS: ["A", "B $", "C"], engine.ROW_ID: "ID"})
        self.assertEqual(int(res.tables[engine.SETTINGS_SHEET]["Value"]["Classified rows"]), 9)
        self.assertEqual(list(res.tables[engine.INTERSECTIONS_SHEET]["Mask"]), [0, 3, 5, 2, 6, 7])

    def test_long_names_render_cleanly_to_svg_and_pdf(self):
        names = [
            f"Long cohort column name ({i}) with spaces and $ symbols"
            for i in range(6)
        ]
        df = pd.DataFrame({n: [1, 0, 1, 0, 1, 1] for n in names})
        res = engine.set_intersections(df, {engine.SETS: names})
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            svg_path = Path(tmp) / "upset.svg"
            pdf_path = Path(tmp) / "upset.pdf"
            export_figure(res.figure, svg_path, {"format": "svg", "svg_text": "text"})
            export_figure(res.figure, pdf_path, {"format": "pdf"})
            self.assertTrue(svg_path.exists() and svg_path.stat().st_size > 1000)
            self.assertTrue(pdf_path.exists() and pdf_path.stat().st_size > 1000)


if __name__ == "__main__":
    unittest.main()
