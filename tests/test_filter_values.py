"""Core engine tests for distinct-values worksheet row filtering (VALUE_IN)."""
import unittest

import numpy as np
import pandas as pd

from analisi.conditional_formatting import FORMULA_ERROR
from analisi.data import Dataset
from analisi.i18n import active_language, set_language
from analisi.row_filter import (
    KEY_BOOL,
    KEY_EMPTY,
    KEY_NUMBER,
    KEY_TEXT,
    MODE_ALL,
    MODE_ANY,
    NUM_GE,
    VALUE_IN,
    FilterCondition,
    FilterValueKey,
    RowFilter,
    build_distinct_values_index,
    describe_condition,
    evaluate_condition,
    evaluate_row_filter,
    extend_index_with_missing,
    filter_source_frame,
    search_distinct_values,
    sync_filter_columns,
    validate_condition,
    validate_row_filter,
)
from analisi.worksheet_column_identity import after_deletion, after_insertion, after_rename, current_ids, store


def _campioni_dataset():
    frame = pd.DataFrame({
        "ID": [f"P{i:02d}" for i in range(1, 17)],
        "Centro": [
            "Nord", "Sud", "NORD", "Est", "Sud",
            "Caffè", "Caffe\u0300", "Caffe", None, "Nord",
            "B $", "Sud", "Ovest", "Nörd", "B $", None,
        ],
        "Dose": [1.0, 2.0, 3.0, 1.0, 3.0, 2.0, 4.0, 5.0, 4.0, 5.0, 4.0, 5.0, 2.0, 4.0, 3.0, 2.0],
        "Segnale": [
            1.2345678901234567, 1.24, 2.5, 2.5, 5.0,
            6.0, np.nan, 2.0, 4.0, 10.0,
            11.0, 12.0, 13.0, 14.0, 15.0, 16.0,
        ],
    })
    ds = Dataset(frame)
    ds.set_number_format(["Segnale"], {"mode": "fixed", "digits": 1})
    return ds


class DistinctValuesCoreTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(set_language, active_language())
        set_language("it")

    def test_first_appearance_order_counts_and_unicode_nfc(self):
        ds = _campioni_dataset()
        idx = build_distinct_values_index(ds.raw["Centro"], decimal_mark=",")
        observed = [[e.raw_value, e.count] for e in idx.entries]
        self.assertEqual(
            observed,
            [
                ["Nord", 3],
                ["Sud", 3],
                ["Est", 1],
                ["Caffè", 2],
                ["Caffe", 1],
                [None, 2],
                ["B $", 2],
                ["Ovest", 1],
                ["Nörd", 1],
            ],
        )

        # Literal substring search: caff finds both accented and unaccented; accented NFC/NFD finds only accented
        self.assertEqual([idx.entries[i].label for i in search_distinct_values(idx, "caff")], ["Caffè", "Caffe"])
        self.assertEqual([idx.entries[i].label for i in search_distinct_values(idx, "caffè")], ["Caffè"])
        self.assertEqual([idx.entries[i].label for i in search_distinct_values(idx, "caffe\u0300")], ["Caffè"])
        # Special regex characters are matched literally
        self.assertEqual([idx.entries[i].label for i in search_distinct_values(idx, "b $")], ["B $"])
        self.assertEqual([idx.entries[i].label for i in search_distinct_values(idx, "(vuote)")], ["(Vuote)"])

        # Selecting accented Caffè matches both NFC (P06) and NFD (P07) rows
        ids = current_ids(ds.raw, ds.formulas)
        caffe_key = idx.entries[3].key
        spec = validate_row_filter(RowFilter(MODE_ALL, (FilterCondition(ids["Centro"], "Centro", VALUE_IN, (caffe_key,)),)))
        frame, tokens, errors = filter_source_frame(ds)
        mask = evaluate_row_filter(spec, frame, tokens, formula_errors=errors)
        self.assertEqual(ds.raw.loc[mask, "ID"].tolist(), ["P06", "P07"])

    def test_combined_internal_or_with_and_and_or_modes(self):
        ds = _campioni_dataset()
        ids = current_ids(ds.raw, ds.formulas)
        frame, tokens, errors = filter_source_frame(ds)
        keys = (
            FilterValueKey(KEY_TEXT, "nord", "Nord"),
            FilterValueKey(KEY_TEXT, "b $", "B $"),
            FilterValueKey(KEY_EMPTY, None),
        )
        cond_values = FilterCondition(ids["Centro"], "Centro", VALUE_IN, keys)
        cond_dose = FilterCondition(ids["Dose"], "Dose", NUM_GE, (4.0,))

        mask_set = evaluate_row_filter(validate_row_filter(RowFilter(MODE_ALL, (cond_values,))), frame, tokens, formula_errors=errors)
        self.assertEqual(ds.raw.loc[mask_set, "ID"].tolist(), ["P01", "P03", "P09", "P10", "P11", "P15", "P16"])

        mask_all = evaluate_row_filter(validate_row_filter(RowFilter(MODE_ALL, (cond_values, cond_dose))), frame, tokens, formula_errors=errors)
        self.assertEqual(ds.raw.loc[mask_all, "ID"].tolist(), ["P09", "P10", "P11"])

        mask_any = evaluate_row_filter(validate_row_filter(RowFilter(MODE_ANY, (cond_values, cond_dose))), frame, tokens, formula_errors=errors)
        self.assertEqual(
            ds.raw.loc[mask_any, "ID"].tolist(),
            ["P01", "P03", "P07", "P08", "P09", "P10", "P11", "P12", "P14", "P15", "P16"],
        )

    def test_typed_keys_precision_and_no_destructive_float_coercion(self):
        # 1 and 1.0 coincide; 0, 0.0, -0.0 coincide; "1" (text) and True (bool) remain distinct
        mixed = pd.Series([1, 1.0, "1", True, False, 0, -0.0, None, "", "   "], dtype=object)
        idx = build_distinct_values_index(mixed, decimal_mark=".")
        kinds_counts = [(e.key.kind, e.key.value, e.count) for e in idx.entries]
        self.assertEqual(
            kinds_counts,
            [
                (KEY_NUMBER, 1, 2),
                (KEY_TEXT, "1", 1),
                (KEY_BOOL, True, 1),
                (KEY_BOOL, False, 1),
                (KEY_NUMBER, 0, 2),
                (KEY_EMPTY, None, 3),
            ],
        )
        # Disambiguated labels for 1 (number) vs "1" (text)
        labels = [e.label for e in idx.entries]
        self.assertNotEqual(labels[0], labels[1])

        # Evaluating each key matches ONLY its exact type
        self.assertEqual(evaluate_condition(mixed, validate_condition(FilterCondition("c", "M", VALUE_IN, (FilterValueKey(KEY_NUMBER, 1),)))).tolist(),
                         [True, True, False, False, False, False, False, False, False, False])
        self.assertEqual(evaluate_condition(mixed, validate_condition(FilterCondition("c", "M", VALUE_IN, (FilterValueKey(KEY_TEXT, "1"),)))).tolist(),
                         [False, False, True, False, False, False, False, False, False, False])
        self.assertEqual(evaluate_condition(mixed, validate_condition(FilterCondition("c", "M", VALUE_IN, (FilterValueKey(KEY_BOOL, True),)))).tolist(),
                         [False, False, False, True, False, False, False, False, False, False])
        self.assertEqual(evaluate_condition(mixed, validate_condition(FilterCondition("c", "M", VALUE_IN, (FilterValueKey(KEY_EMPTY, None),)))).tolist(),
                         [False, False, False, False, False, False, False, True, True, True])

        # Large integers beyond 2**53 stay distinct across Int64, UInt64, object, float64
        base = 2**53
        for dtype in ("Int64", "UInt64", "object"):
            s = pd.Series([base, base + 1, base + 2, None] if dtype != "UInt64" else [base, base + 1, base + 2], dtype=dtype)
            idx_big = build_distinct_values_index(s, number_format={"mode": "scientific", "digits": 2}, decimal_mark=".")
            num_entries = [e for e in idx_big.entries if e.key.kind == KEY_NUMBER]
            self.assertEqual([e.key.value for e in num_entries], [base, base + 1, base + 2])
            # Formatted scientific labels collide -> full exact integer labels shown
            self.assertEqual([e.label for e in num_entries], [str(base), str(base + 1), str(base + 2)])
            cond = validate_condition(FilterCondition("c", "Big", VALUE_IN, (FilterValueKey(KEY_NUMBER, base + 1),)))
            expected = [False, True, False, False] if len(s) == 4 else [False, True, False]
            self.assertEqual(evaluate_condition(s, cond).tolist(), expected)

    def test_formatted_numeric_collision_and_empty_like_literal_text(self):
        ds = _campioni_dataset()
        idx_it = build_distinct_values_index(ds.raw["Segnale"], number_format={"mode": "fixed", "digits": 1}, decimal_mark=",")
        self.assertEqual(idx_it.entries[0].label, "1,2345678901234567")
        self.assertEqual(idx_it.entries[1].label, "1,24")
        self.assertEqual(idx_it.entries[2].label, "2,5")
        self.assertEqual(idx_it.entries[2].count, 2)

        set_language("en")
        idx_en = build_distinct_values_index(ds.raw["Segnale"], number_format={"mode": "fixed", "digits": 1}, decimal_mark=".")
        self.assertEqual(idx_en.entries[0].label, "1.2345678901234567")
        self.assertEqual(idx_en.entries[1].label, "1.24")

        # Literal text resembling empty placeholder stays distinct from real empty cells
        set_language("it")
        s_lit = pd.Series([None, "(Vuote)", "  ", "Altro"], dtype=object)
        idx_lit = build_distinct_values_index(s_lit, decimal_mark=",")
        self.assertEqual(len(idx_lit.entries), 3)
        self.assertEqual(idx_lit.entries[0].key.kind, KEY_EMPTY)
        self.assertEqual(idx_lit.entries[0].count, 2)
        self.assertEqual(idx_lit.entries[0].label, "(Vuote)")
        self.assertEqual(idx_lit.entries[1].key.kind, KEY_TEXT)
        self.assertEqual(idx_lit.entries[1].raw_value, "(Vuote)")
        self.assertEqual(idx_lit.entries[1].count, 1)
        self.assertNotEqual(idx_lit.entries[1].label, idx_lit.entries[0].label)

        # Selecting literal "(Vuote)" does NOT match empty cells, and vice versa
        m_lit = evaluate_condition(s_lit, validate_condition(FilterCondition("c", "T", VALUE_IN, (idx_lit.entries[1].key,))))
        self.assertEqual(m_lit.tolist(), [False, True, False, False])
        m_emp = evaluate_condition(s_lit, validate_condition(FilterCondition("c", "T", VALUE_IN, (idx_lit.entries[0].key,))))
        self.assertEqual(m_emp.tolist(), [True, False, True, False])

    def test_empty_selection_survives_last_missing_boolean_being_filled(self):
        missing = FilterValueKey(KEY_EMPTY, None)
        cond = validate_condition(FilterCondition("id", "Flag", VALUE_IN, (missing,)))
        current = pd.Series([False, True, False], dtype=bool)
        self.assertEqual(evaluate_condition(current, cond).tolist(), [False, False, False])
        for dtype in ("category", "boolean"):
            with self.subTest(dtype=dtype):
                series = pd.Series([True, None, False, True], dtype=dtype)
                entries = build_distinct_values_index(series).entries
                self.assertEqual([(e.key.kind, e.key.value, e.count) for e in entries],
                                 [(KEY_BOOL, True, 2), (KEY_EMPTY, None, 1), (KEY_BOOL, False, 1)])
                self.assertEqual(evaluate_condition(series, cond).tolist(), [False, True, False, False])
                for keys, expected in (((True,), [True, False, False, True]),
                                       ((False,), [False, False, True, False]),
                                       ((True, False), [True, False, True, True])):
                    picked = tuple(FilterValueKey(KEY_BOOL, k) for k in keys)
                    only = validate_condition(FilterCondition("id", "Flag", VALUE_IN, picked))
                    self.assertEqual(evaluate_condition(series, only).tolist(), expected)
                    both = validate_condition(FilterCondition("id", "Flag", VALUE_IN, picked + (missing,)))
                    self.assertEqual(evaluate_condition(series, both).tolist(), [expected[0], True, *expected[2:]])

    def test_python_and_numpy_strings_share_one_count_and_first_spelling(self):
        for first in ("Caffè", np.str_("Caffè")):
            with self.subTest(first=type(first)):
                series = pd.Series([first, "CAFFÈ", np.str_("caffè"), "caffè", "Caffe"], dtype=object)
                entries = build_distinct_values_index(series).entries
                self.assertEqual([(e.label, e.count) for e in entries], [("Caffè", 4), ("Caffe", 1)])
                for entry in entries:
                    cond = validate_condition(FilterCondition("id", "Centro", VALUE_IN, (entry.key,)))
                    self.assertEqual(evaluate_condition(series, cond).sum(), entry.count)

    def test_fractional_decimal_keys_keep_all_digits_across_dtype_changes(self):
        from decimal import Decimal

        a = Decimal("1.00000000000000001")
        b = Decimal("1.00000000000000002")
        series = pd.Series([a, b, 1.0, a, Decimal("0.1"), 0.1], dtype=object)
        entries = build_distinct_values_index(series, decimal_mark=",").entries
        self.assertEqual([e.count for e in entries], [2, 1, 1, 1, 1])
        self.assertEqual(entries[0].label, "1,00000000000000001")
        self.assertEqual(len(set(e.label for e in entries)), len(entries))
        picked = validate_condition(FilterCondition("id", "Misura", VALUE_IN, (entries[0].key,)))
        self.assertEqual(evaluate_condition(series, picked).tolist(), [True, False, False, True, False, False])
        self.assertFalse(evaluate_condition(pd.Series([1., 1.5]), picked).any())

    def test_formula_error_not_confused_with_empty(self):
        s_err = pd.Series(["A", FORMULA_ERROR, None, "B"], dtype=object)
        idx = build_distinct_values_index(s_err)
        self.assertEqual([(e.key.kind, e.raw_value, e.count) for e in idx.entries], [
            (KEY_TEXT, "A", 1),
            (KEY_EMPTY, None, 1),
            (KEY_TEXT, "B", 1),
        ])
        m_emp = evaluate_condition(s_err, validate_condition(FilterCondition("c", "X", VALUE_IN, (FilterValueKey(KEY_EMPTY, None),))))
        self.assertEqual(m_emp.tolist(), [False, False, True, False])

        # Whole-column formula error produces empty index (no spurious empty values)
        idx_col_err = build_distinct_values_index(pd.Series([np.nan, np.nan]), formula_error=True)
        self.assertEqual(idx_col_err.entries, ())

    def test_validation_vanished_values_explicit_set_rename_delete_and_describe(self):
        # Empty VALUE_IN rejected
        with self.assertRaises(ValueError):
            validate_condition(FilterCondition("c1", "Centro", VALUE_IN, ()))

        # Explicit set does not auto-include new values
        ds = _campioni_dataset()
        idx_all = build_distinct_values_index(ds.raw["Centro"])
        all_keys = tuple(e.key for e in idx_all.entries)
        s_plus = pd.concat([ds.raw["Centro"], pd.Series(["NuovoCentro"])], ignore_index=True)
        mask = evaluate_condition(s_plus, validate_condition(FilterCondition("c1", "Centro", VALUE_IN, all_keys)))
        self.assertTrue(mask[:-1].all())
        self.assertFalse(mask[-1])

        # Vanished values appear with count 0 when extending index
        vanished_key = FilterValueKey(KEY_TEXT, "sparito", "Sparito")
        ext = extend_index_with_missing(idx_all, (all_keys[0], vanished_key))
        self.assertEqual(ext.entries[-1].key, vanished_key)
        self.assertEqual(ext.entries[-1].count, 0)
        self.assertTrue(ext.entries[-1].is_missing)
        self.assertEqual(ext.entries[-1].label, "Sparito")
        self.assertEqual(search_distinct_values(ext, "spar"), [len(ext.entries) - 1])

        # Rename & delete column identity tracking
        ids = current_ids(ds.raw, ds.formulas)
        spec = validate_row_filter(RowFilter(MODE_ALL, (FilterCondition(ids["Centro"], "Centro", VALUE_IN, (all_keys[0],)),)))
        renamed = ds.raw.rename(columns={"Centro": "Sede"})
        store(renamed, after_rename(ds.raw, {"Centro": "Sede"}))
        synced, dropped = sync_filter_columns(spec, renamed, ())
        self.assertEqual(dropped, ())
        self.assertEqual(synced.conditions[0].column_name, "Sede")
        self.assertEqual(synced.conditions[0].values, (all_keys[0],))

        after_del = renamed.drop(columns=["Sede"])
        store(after_del, after_deletion(renamed, ["Sede"]))
        readded = after_del.copy()
        readded["Sede"] = "Nord"
        store(readded, after_insertion(after_del, "Sede"))
        synced2, dropped2 = sync_filter_columns(synced, readded, ())
        self.assertIsNone(synced2)
        self.assertEqual(dropped2, ("Sede",))

        # Localized description
        set_language("it")
        c_many = validate_condition(FilterCondition("c1", "Centro", VALUE_IN, (
            FilterValueKey(KEY_TEXT, "nord", "Nord"),
            FilterValueKey(KEY_TEXT, "sud", "Sud"),
            FilterValueKey(KEY_EMPTY, None),
            FilterValueKey(KEY_TEXT, "est", "Est"),
        )))
        desc_it = describe_condition(c_many, ",")
        self.assertIn("(Vuote)", desc_it)
        self.assertIn("+1", desc_it)
        set_language("en")
        desc_en = describe_condition(c_many, ".")
        self.assertIn("(Empty)", desc_en)
        self.assertIn("+1", desc_en)


if __name__ == "__main__":
    unittest.main()
