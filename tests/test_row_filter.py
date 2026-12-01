"""Unit tests for view-level worksheet row filters, column identity tracking, and visible clipboard ops."""
import time
import unittest

import numpy as np
import pandas as pd

from analisi.data import Dataset
from analisi.grid_data import clear_block, copy_block, paste_block
from analisi.i18n import active_language, set_language
from analisi.row_filter import (
    IS_EMPTY,
    MODE_ALL,
    MODE_ANY,
    NOT_EMPTY,
    NUM_BETWEEN,
    NUM_EQ,
    NUM_GE,
    NUM_LE,
    TEXT_CONTAINS,
    TEXT_EQUALS,
    FilterCondition,
    RowFilter,
    evaluate_row_filter,
    filter_source_frame,
    parse_filter_number,
    sync_filter_columns,
    validate_row_filter,
)
from analisi.worksheet_column_identity import after_deletion, after_insertion, after_rename, current_ids, store


class RowFilterCoreTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(set_language, active_language())
        set_language("en")
        self.frame = pd.DataFrame({
            "ID": ["V01", "V02", "V03", "V04", "V05", "V06", "V07", "V08", "V09"],
            "Gruppo": ["Nord", "Sud", "NORD", "Sud", "Nord", "Est", "Nörd", "Nord", "Est"],
            "Valore": [7.5, 9.0, 8.0, np.nan, 12.0, 4.0, 8.0, 7.49, 9.0],
            "Nota": ["Attivo", "attivo", "In attesa", "Attivo", "ATTIVO con riserva", "Sospeso", "attívo", "attivo", "Attivo"],
        })
        self.ds = Dataset(self.frame)
        self.ds.set_number_format(["Valore"], {"mode": "fixed", "digits": 1})

    def _ids(self):
        return current_ids(self.ds.raw, self.ds.formulas)

    def _rows_for(self, spec: RowFilter) -> list[str]:
        frame, tokens, errors = filter_source_frame(self.ds)
        mask = evaluate_row_filter(spec, frame, tokens, formula_errors=errors)
        return self.ds.raw.loc[mask, "ID"].tolist()

    def test_parse_locale_numbers_and_bounds(self):
        self.assertEqual(parse_filter_number("7,5"), 7.5)
        self.assertEqual(parse_filter_number(" 7.5 "), 7.5)
        self.assertEqual(parse_filter_number("-8"), -8)
        for bad in ("", "   ", "nan", "inf", "1_000", "1,2,3", "abc"):
            with self.assertRaises(ValueError):
                parse_filter_number(bad)

        ids = self._ids()
        with self.assertRaises(ValueError):
            validate_row_filter(RowFilter(MODE_ALL, (FilterCondition(ids["Valore"], "Valore", NUM_BETWEEN, (9, 7)),)))
        with self.assertRaises(ValueError):
            validate_row_filter(RowFilter(MODE_ALL, (FilterCondition(ids["Nota"], "Nota", TEXT_EQUALS, ("",)),)))

    def test_criteria_and_unrounded_numeric_and_unicode_nfc(self):
        ids = self._ids()
        # Unrounded numeric precision: 7.49 displays as 7.5 when rounded to 1 decimal, must still fail >= 7.5!
        spec_ge = RowFilter(MODE_ALL, (
            FilterCondition(ids["Gruppo"], "Gruppo", TEXT_EQUALS, ("N\u006f\u0308rd",)),  # NFD
        ))
        self.assertEqual(self._rows_for(spec_ge), ["V07"])

        spec_attivi = RowFilter(MODE_ALL, (
            FilterCondition(ids["Gruppo"], "Gruppo", TEXT_EQUALS, ("nord",)),
            FilterCondition(ids["Valore"], "Valore", NUM_GE, (parse_filter_number("7,5"),)),
            FilterCondition(ids["Nota"], "Nota", TEXT_CONTAINS, ("attivo",)),
        ))
        self.assertEqual(self._rows_for(spec_attivi), ["V01", "V05"])

        spec_between = RowFilter(MODE_ALL, (
            FilterCondition(ids["Valore"], "Valore", NUM_BETWEEN, (7.5, 8.0)),
        ))
        self.assertEqual(self._rows_for(spec_between), ["V01", "V03", "V07"])

        spec_empty = RowFilter(MODE_ALL, (
            FilterCondition(ids["Valore"], "Valore", IS_EMPTY, ()),
        ))
        self.assertEqual(self._rows_for(spec_empty), ["V04"])

        spec_any = RowFilter(MODE_ANY, (
            FilterCondition(ids["Valore"], "Valore", IS_EMPTY, ()),
            FilterCondition(ids["Gruppo"], "Gruppo", TEXT_EQUALS, ("est",)),
        ))
        self.assertEqual(self._rows_for(spec_any), ["V04", "V06", "V09"])

        spec_eq_le = RowFilter(MODE_ALL, (
            FilterCondition(ids["Valore"], "Valore", NUM_EQ, (7.5,)),
        ))
        self.assertEqual(self._rows_for(spec_eq_le), ["V01"])

        spec_le = RowFilter(MODE_ALL, (
            FilterCondition(ids["Valore"], "Valore", NUM_LE, (7.49,)),
        ))
        self.assertEqual(self._rows_for(spec_le), ["V06", "V08"])

        spec_non_empty = RowFilter(MODE_ALL, (
            FilterCondition(ids["Valore"], "Valore", NOT_EMPTY, ()),
        ))
        self.assertEqual(len(self._rows_for(spec_non_empty)), 8)

    def test_integer_threshold_keeps_adjacent_large_values_distinct(self):
        middle = 2**53 + 1
        for spelling in (str(middle), f"{middle},0", f"{middle}.0", f"{middle}e0"):
            with self.subTest(spelling=spelling):
                self.assertEqual(parse_filter_number(spelling), middle)
        for dtype in ("float64", "Float64", "Int64", "UInt64", "object"):
            for sign in ((1,) if dtype == "UInt64" else (1, -1)):
                bound = sign * middle
                stored = [bound - 1, bound, bound + 1]
                if dtype in ("float64", "Float64"):
                    stored = [float(value) for value in stored]
                dataset = Dataset(pd.DataFrame({"Reading": pd.Series([*stored, None], dtype=dtype)}))
                frame, tokens, errors = filter_source_frame(dataset)
                for op, values, expected in (
                    (NUM_EQ, (bound,), [value == bound for value in stored]),
                    (NUM_GE, (bound,), [value >= bound for value in stored]),
                    (NUM_LE, (bound,), [value <= bound for value in stored]),
                    (NUM_BETWEEN, (bound, bound), [value == bound for value in stored]),
                ):
                    with self.subTest(dtype=dtype, bound=bound, op=op):
                        spec = RowFilter(MODE_ALL, (FilterCondition(tokens[0], "Reading", op, values),))
                        actual = evaluate_row_filter(spec, frame, tokens, formula_errors=errors)
                        self.assertEqual(actual.tolist(), [*expected, False])

    def test_excluded_cells_still_participate_unmasked(self):
        self.ds.excluded.add((0, 2))  # Exclude V01's Valore = 7.5
        ids = self._ids()
        spec = RowFilter(MODE_ALL, (FilterCondition(ids["Valore"], "Valore", NUM_GE, (7.5,)),))
        rows = self._rows_for(spec)
        self.assertIn("V01", rows)
        self.assertIn((0, 2), self.ds.excluded)

    def test_column_identity_follows_rename_and_rejects_deleted_homonym(self):
        ids = self._ids()
        spec = RowFilter(MODE_ALL, (
            FilterCondition(ids["Valore"], "Valore", NUM_GE, (8.0,)),
            FilterCondition(ids["Gruppo"], "Gruppo", TEXT_EQUALS, ("nord",)),
        ))
        # Rename Valore -> Punteggio
        renamed_raw = self.ds.raw.rename(columns={"Valore": "Punteggio"})
        store(renamed_raw, after_rename(self.ds.raw, {"Valore": "Punteggio"}))
        synced, dropped = sync_filter_columns(spec, renamed_raw, ())
        self.assertEqual(dropped, ())
        self.assertEqual(synced.conditions[0].column_id, ids["Valore"])
        self.assertEqual(synced.conditions[0].column_name, "Punteggio")

        # Delete Punteggio and re-insert a new column literally named Valore
        after_del = renamed_raw.drop(columns=["Punteggio"])
        store(after_del, after_deletion(renamed_raw, ["Punteggio"]))
        readded = after_del.copy()
        readded["Valore"] = 100.0
        store(readded, after_insertion(after_del, "Valore"))
        synced2, dropped2 = sync_filter_columns(synced, readded, ())
        self.assertEqual(dropped2, ("Punteggio",))
        self.assertEqual(len(synced2.conditions), 1)
        self.assertEqual(synced2.conditions[0].column_name, "Gruppo")

    def test_visible_copy_paste_clear_leave_hidden_rows_intact(self):
        # Rows 0 (V01) and 4 (V05) visible
        copied = copy_block(self.ds.raw, (0, 0, 4, 2), self.ds.excluded, decimal_mark=".", visible_rows=[0, 4])
        lines = [line.split("\t") for line in copied.strip().splitlines()]
        self.assertEqual(lines, [["V01", "Nord", "7.5"], ["V05", "Nord", "12.0"]])

        # Atomic pre-validation rejects bad number without touching any cell
        before = self.ds.raw.copy()
        with self.assertRaises(ValueError):
            paste_block(self.ds, 0, 2, [["99"], ["not_a_number"]], target_rows=[0, 4])
        pd.testing.assert_frame_equal(self.ds.raw, before)

        # Valid paste onto visible rows [0, 4] updates ONLY 0 and 4
        paste_block(self.ds, 0, 2, [["15,5"], ["20"]], target_rows=[0, 4])
        self.assertEqual(self.ds.raw.iat[0, 2], 15.5)
        self.assertEqual(self.ds.raw.iat[4, 2], 20.0)
        self.assertEqual(self.ds.raw.iat[1, 2], 9.0)
        self.assertEqual(self.ds.raw.iat[2, 2], 8.0)

        # Clear visible [0, 4] leaves 1,2,3 and their exclusions untouched
        self.ds.excluded = {(0, 2), (2, 2), (4, 2)}
        clear_block(self.ds, (0, 2, 4, 2), target_rows=[0, 4])
        self.assertTrue(pd.isna(self.ds.raw.iat[0, 2]))
        self.assertTrue(pd.isna(self.ds.raw.iat[4, 2]))
        self.assertEqual(self.ds.raw.iat[2, 2], 8.0)
        self.assertEqual(self.ds.excluded, {(2, 2)})

    def test_benchmark_50000_by_20_evaluation_speed(self):
        rng = np.random.default_rng(42)
        n = 50000
        data = {f"Num{i}": rng.normal(10.0, 3.0, size=n) for i in range(18)}
        data["Cat1"] = np.where(np.arange(n) % 2 == 0, "Nord-Attivo", "Sud")
        data["Cat2"] = np.where(np.arange(n) % 3 == 0, "Nörd", "Est")
        ds = Dataset(pd.DataFrame(data))
        ids = current_ids(ds.raw, ds.formulas)
        spec = RowFilter(MODE_ALL, (
            FilterCondition(ids["Num0"], "Num0", NUM_BETWEEN, (8.0, 12.0)),
            FilterCondition(ids["Cat1"], "Cat1", TEXT_CONTAINS, ("attivo",)),
        ))
        t0 = time.perf_counter()
        frame, tokens, errors = filter_source_frame(ds)
        mask = evaluate_row_filter(spec, frame, tokens, formula_errors=errors)
        dt = time.perf_counter() - t0
        self.assertEqual(len(mask), n)
        self.assertLess(dt, 0.5)


if __name__ == "__main__":
    unittest.main()
