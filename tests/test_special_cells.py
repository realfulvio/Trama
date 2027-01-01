"""Unit tests for the special cells scanner and classification logic (Classica Qt)."""
from __future__ import annotations

import datetime
from decimal import Decimal
import unittest

import numpy as np
import pandas as pd

from analisi.cell_search import cell_name
from analisi.data import Dataset
from trama_qt.special_cells import (
    KIND_EMPTY,
    KIND_EXCLUDED,
    KIND_NUMBER,
    KIND_TEXT,
    SpecialCellsScan,
    cell_matches_kind,
    clamp_ranges_to_raw,
    classify_cell_value,
    format_cell_value,
)


def _celle_dataset() -> Dataset:
    df = pd.DataFrame(
        {
            "ID": pd.Series(
                ["R01", "R02", "R03", "R04", "R05", "R06", "R07", "R08", "R09", "R10", "R11", "R12"],
                dtype="string",
            ),
            "Lotto": pd.Series(
                ["R", pd.NA, "001", "NA", " ", "0", "α", "Z", pd.NA, "1e4", "C", "a"],
                dtype="string",
            ),
            "Dose": pd.Series(
                [0.0, 2.0, pd.NA, 4.0, 0.0, pd.NA, -2.0, 3.141592653589793, 6.0, 77.00000000000001, 0.0, pd.NA],
                dtype="Float64",
            ),
            "Misura": pd.Series(
                [1.125, pd.NA, 9.0, 0.0, 17.0, -0.0, 12.0, pd.NA, 9.0, 2.0, 1.0000000000000002, 13.0],
                dtype="Float64",
            ),
            "Visibile": pd.Series([1, 1, 1, 0, 0, 1, 1, 1, 0, 1, 1, 1], dtype="Int64"),
        }
    )
    ds = Dataset(df, table_format="multivariable")
    ds.excluded.update({(2, 1), (4, 3), (10, 2)})  # B3, D5, C11
    return ds


class SpecialCellsEngineTests(unittest.TestCase):
    def test_value_classification_semantics(self):
        # Empty values
        for val in (None, pd.NA, float("nan"), np.nan, pd.NaT, "", Decimal("NaN")):
            self.assertEqual(classify_cell_value(val), KIND_EMPTY, f"expected empty for {val!r}")

        # Numbers: finite numeric values including +-0, excluding booleans and infinities
        for val in (
            0,
            0.0,
            -0.0,
            1,
            -42,
            3.141592653589793,
            1.0000000000000002,
            np.int64(7),
            np.float64(-0.0),
            Decimal("1.5"),
        ):
            self.assertEqual(classify_cell_value(val), KIND_NUMBER, f"expected number for {val!r}")

        # Text: non-empty strings even if numeric-looking, "NA", single space, leading zeros
        for val in ("001", "NA", " ", "   ", "0", "1e4", "α", "a", np.str_("42")):
            self.assertEqual(classify_cell_value(val), KIND_TEXT, f"expected text for {val!r}")

        # Non-classified types: booleans, infinities, dates, timestamps, timedeltas, complex
        for val in (
            True,
            False,
            np.bool_(True),
            np.bool_(False),
            float("inf"),
            float("-inf"),
            np.float64("inf"),
            Decimal("Infinity"),
            pd.Timestamp("2026-01-01"),
            datetime.date(2026, 1, 1),
            datetime.datetime(2026, 1, 1, 12, 0),
            pd.Timedelta("1D"),
            complex(1, 2),
        ):
            self.assertIsNone(classify_cell_value(val), f"expected None for {val!r}")

    def test_format_cell_value_preserves_precision_and_whitespace(self):
        self.assertEqual(format_cell_value(1.0000000000000002), "1.0000000000000002")
        self.assertEqual(format_cell_value(-0.0), "-0")
        self.assertEqual(format_cell_value("001"), "001")
        self.assertEqual(format_cell_value("NA"), "NA")
        self.assertEqual(format_cell_value(" "), '" "')
        self.assertIn(" ", format_cell_value(" ", for_detail=True))
        long_str = "A" * 200
        self.assertEqual(format_cell_value(long_str), long_str)

    def test_scan_sheet_selection_visible_and_orthogonal_exclusions(self):
        ds = _celle_dataset()
        vis_hidden = (ds.raw["Visibile"] != 1).to_numpy(dtype=bool)

        def run_kind(kind, ranges=None, hidden_mask=None, visible_only=False):
            scan = SpecialCellsScan(
                ds,
                kind,
                ranges=ranges,
                hidden_mask=hidden_mask,
                visible_only=visible_only,
                chunk=3,
            )
            res = scan.run()
            self.assertEqual(sum(c.total for c in res.column_summaries), res.total_matches)
            return [cell_name(r, c) for r, c in zip(res.rows.tolist(), res.view_cols.tolist())]

        self.assertEqual(run_kind(KIND_EMPTY), ["B2", "D2", "C3", "C6", "D8", "B9", "C12"])
        self.assertEqual(run_kind(KIND_EXCLUDED), ["B3", "D5", "C11"])
        # Excluded values stay classified in their natural type too
        self.assertIn("B3", run_kind(KIND_TEXT))
        self.assertIn("D5", run_kind(KIND_NUMBER))
        self.assertIn("C11", run_kind(KIND_NUMBER))

        # Selection B2:D10 -> rows 1..9, cols 1..3
        b2_d10 = [(1, 1, 9, 3)]
        self.assertEqual(run_kind(KIND_EMPTY, ranges=b2_d10), ["B2", "D2", "C3", "C6", "D8", "B9"])
        self.assertEqual(run_kind(KIND_EXCLUDED, ranges=b2_d10), ["B3", "D5"])
        self.assertEqual(run_kind(KIND_TEXT, ranges=b2_d10), ["B3", "B4", "B5", "B6", "B7", "B8", "B10"])

        # Filtered visible_only=True on B2:D10
        self.assertEqual(
            run_kind(KIND_EMPTY, ranges=b2_d10, hidden_mask=vis_hidden, visible_only=True),
            ["B2", "D2", "C3", "C6", "D8"],
        )
        self.assertEqual(
            run_kind(KIND_EXCLUDED, ranges=b2_d10, hidden_mask=vis_hidden, visible_only=True),
            ["B3"],
        )

        # Filtered visible_only=False keeps hidden matches and counts them
        scan_all = SpecialCellsScan(ds, KIND_EMPTY, ranges=b2_d10, hidden_mask=vis_hidden, visible_only=False)
        res_all = scan_all.run()
        self.assertEqual(res_all.total_matches, 6)
        self.assertEqual(res_all.hidden_matches, 1)  # B9 is on row 9 (Visibile=0)
        self.assertEqual(res_all.visible_matches, 5)

    def test_disjoint_overlapping_and_out_of_bounds_ranges(self):
        ds = _celle_dataset()
        raw_ranges = [(1, 1, 5, 2), (2, 1, 8, 3), (20, 0, 50, 8)]
        clamped = clamp_ranges_to_raw(ds, raw_ranges)
        self.assertTrue(all(0 <= t <= b < 12 and 0 <= l <= r < 5 for t, l, b, r in clamped))

        scan = SpecialCellsScan(ds, KIND_EMPTY, ranges=raw_ranges, chunk=2)
        res = scan.run()
        addrs = [cell_name(r, c) for r, c in zip(res.rows.tolist(), res.view_cols.tolist())]
        self.assertEqual(len(addrs), len(set(addrs)))
        self.assertEqual(addrs, ["B2", "C3", "C6", "D8", "B9"])

        empty_res = SpecialCellsScan(ds, KIND_EMPTY, ranges=[(15, 0, 25, 4)]).run()
        self.assertEqual(empty_res.total_matches, 0)

    def test_mixed_object_dtypes_booleans_dates_infinities_formulas_and_column_order(self):
        df = pd.DataFrame(
            {
                "Mixed": pd.Series(
                    [None, "", " ", "001", "NA", 0, -0.0, True, False, float("inf"), float("-inf"), float("nan"), pd.Timestamp("2026-06-01")],
                    dtype=object,
                ),
                "BoolCol": pd.Series([True, False, pd.NA, True, False, True, False, True, False, True, False, True, False], dtype="boolean"),
                "DateCol": pd.to_datetime(["2026-01-01", pd.NaT] + ["2026-01-03"] * 11),
            }
        )
        ds = Dataset(df, table_format="multivariable")
        ds.formulas["Calc"] = "1 + 1"  # Calculated column must be ignored (only DataSet.raw)

        res_empty = SpecialCellsScan(ds, KIND_EMPTY).run()
        self.assertEqual(
            [cell_name(r, c) for r, c in zip(res_empty.rows.tolist(), res_empty.view_cols.tolist())],
            ["A1", "A2", "C2", "B3", "A12"],
        )
        res_num = SpecialCellsScan(ds, KIND_NUMBER).run()
        self.assertEqual(
            [cell_name(r, c) for r, c in zip(res_num.rows.tolist(), res_num.view_cols.tolist())],
            ["A6", "A7"],
        )
        res_text = SpecialCellsScan(ds, KIND_TEXT).run()
        self.assertEqual(
            [cell_name(r, c) for r, c in zip(res_text.rows.tolist(), res_text.view_cols.tolist())],
            ["A3", "A4", "A5"],
        )

        # Custom column_order placing formula first shifts view columns by +1, still excluding formula
        ds.column_order = ("Calc", "Mixed", "BoolCol", "DateCol")
        ds.excluded.add((5, 0))  # Mixed row 6 -> view col 1 (B6)
        res_excl = SpecialCellsScan(ds, KIND_EXCLUDED).run()
        self.assertEqual(
            [cell_name(r, c) for r, c in zip(res_excl.rows.tolist(), res_excl.view_cols.tolist())],
            ["B6"],
        )
        self.assertTrue(cell_matches_kind(ds, 5, 0, KIND_EXCLUDED))
        self.assertTrue(cell_matches_kind(ds, 5, 0, KIND_NUMBER))

    def test_categorical_cells_use_labels_and_missing_values_not_integer_codes(self):
        ds = Dataset(pd.DataFrame({
            "Text": pd.Categorical(["B", "A", "", None], categories=["A", "B", ""]),
            "Reading": pd.Categorical([5, 4, 0, None]),
            "Flag": pd.Categorical([True, None, True, False]),
        }), table_format="multivariable")
        for kind, expected in ((KIND_EMPTY, ["C2", "A3", "A4", "B4"]),
                               (KIND_NUMBER, ["B1", "B2", "B3"]),
                               (KIND_TEXT, ["A1", "A2"])):
            with self.subTest(kind=kind):
                result = SpecialCellsScan(ds, kind, chunk=1).run()
                addresses = []
                for r, c in zip(result.rows.tolist(), result.view_cols.tolist()):
                    addresses.append(cell_name(r, c))
                    self.assertTrue(cell_matches_kind(ds, r, c, kind), (r, c, kind))
                    self.assertEqual(classify_cell_value(result.cell_value(r, c)), kind)
                self.assertEqual(addresses, expected)

    def test_excluded_period_displays_the_period_instead_of_its_internal_ordinal(self):
        periods = pd.period_range("2026-01", periods=2, freq="M")
        ds = Dataset(pd.DataFrame({"Month": periods}), table_format="multivariable")
        ds.excluded.add((1, 0))
        result = SpecialCellsScan(ds, KIND_EXCLUDED).run()
        self.assertEqual(result.cell_value(1, 0), periods[1])

    def test_incremental_step_and_progress(self):
        ds = _celle_dataset()
        scan = SpecialCellsScan(ds, KIND_NUMBER, chunk=4)
        steps = 0
        while not scan.done:
            self.assertGreaterEqual(scan.progress, 0.0)
            self.assertLessEqual(scan.progress, 1.0)
            scan.step()
            steps += 1
        self.assertEqual(steps, 3)
        self.assertEqual(scan.progress, 1.0)
        self.assertEqual(scan.result.total_matches, 31)


if __name__ == "__main__":
    unittest.main()
