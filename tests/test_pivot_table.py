"""Pivot table engine (analisi.pivot_table): package cases, pandas comparison, types, missing keys, totals, limits,
provenance after edits and reorders, cancel."""
import json
import math
from pathlib import Path
import threading
import unittest
from unittest import mock

import numpy as np
import pandas as pd

from analisi import pivot_table as pt
from analisi.field_error import FieldError
from analisi.worksheet_row_identity import ROW_SPANS, after_insertion, after_permutation, current_spans, rows_of

from tests import pivot_table_adapter as adapter

DATA = Path(__file__).resolve().parent / "data" / "pivot_table"


def measure(aggregation, column=None, alias=None):
    return {pt.COLUMN: column, pt.AGGREGATION: aggregation, pt.ALIAS: alias}


def compare(expected, actual, label="$"):
    """The comparison of verifica.py (relative 1e-8, absolute 1e-10; int and float are numbers)."""
    if isinstance(expected, dict):
        assert isinstance(actual, dict) and set(expected) == set(actual), f"{label}: keys {list(expected)} {actual}"
        for key in expected:
            compare(expected[key], actual[key], f"{label}.{key}")
    elif isinstance(expected, list):
        assert isinstance(actual, list) and len(expected) == len(actual), f"{label}: list shape"
        for index, (left, right) in enumerate(zip(expected, actual)):
            compare(left, right, f"{label}[{index}]")
    elif type(expected) is float:
        assert type(actual) in (int, float) and math.isclose(expected, actual, rel_tol=1e-8, abs_tol=1e-10), \
            f"{label}: {expected!r} != {actual!r}"
    elif type(expected) is int:
        assert type(actual) in (int, float) and expected == actual, f"{label}: {expected!r} != {actual!r}"
    else:
        assert type(expected) is type(actual) and expected == actual, f"{label}: {expected!r} != {actual!r}"


class PackageCases(unittest.TestCase):
    def test_engine_matches_the_checker_of_the_package(self):
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
        compare(expected, json.loads(json.dumps(adapter.engine_cases(DATA / "dati"))))

    def test_documented_reference_values(self):
        frame = adapter.frames(DATA / "dati")["vendite"]
        result = pt.pivot_table(frame, adapter.recipe(pt.OMIT))
        table = result.tables[pt.PIVOT]
        names = list(table.columns)
        self.assertEqual(table.iat[0, names.index("Rows · A")], 3)
        self.assertEqual(table.iat[0, names.index("N · A")], 2)
        self.assertEqual(table.iat[0, names.index("Mean · A")], 3.0)
        self.assertEqual(table.iat[0, names.index("Sum · A")], 6.0)
        self.assertEqual(table.iat[len(table) - 1, names.index("Sum · [Total]")], 66.0)
        included = pt.pivot_table(frame, adapter.recipe(pt.INCLUDE)).tables[pt.PIVOT]
        self.assertEqual(included.iat[len(included) - 1, list(included.columns).index("Sum · [Total]")], 92.0)
        self.assertEqual(result.tables[pt.OMITTED]["Source row"].tolist(), [10, 11])
        self.assertEqual(result.tables[pt.OMITTED]["Reason"].tolist(), ["Missing key: Visita", "Missing key: Filiale"])


class StatisticsTests(unittest.TestCase):
    def test_agrees_with_pandas_pivot_table_without_missing_keys(self):
        rng = np.random.default_rng(7)
        frame = pd.DataFrame({"Site": rng.choice(["s1", "s2", "s3"], 400), "Dose": rng.choice([1, 2, 5, 10], 400),
                              "Arm": rng.choice(["A", "B"], 400), "Y": rng.normal(10, 3, 400)})
        frame.loc[rng.choice(400, 40, replace=False), "Y"] = np.nan
        statistics = [(pt.N, "count"), (pt.SUM, "sum"), (pt.MEAN, "mean"), (pt.MEDIAN, "median"),
                      (pt.SD, "std"), (pt.MINIMUM, "min"), (pt.MAXIMUM, "max")]
        options = {pt.ROW_KEYS: ["Site", "Dose"], pt.COLUMN_KEY: "Arm",
                   pt.MEASURES: [measure(name, "Y", name) for name, _ in statistics]}
        table = pt.pivot_table(frame, options).tables[pt.PIVOT]
        for name, function in statistics:
            reference = frame.pivot_table(index=["Site", "Dose"], columns="Arm", values="Y", aggfunc=function,
                                          sort=False)
            for _, row in table.iterrows():
                for arm in ("A", "B"):
                    expected = reference.loc[(row["Site"], row["Dose"]), arm]
                    actual = row[f"{name} · {arm}"]
                    if pd.isna(expected):
                        self.assertTrue(pd.isna(actual) or (name == pt.N and actual == 0))
                    else:
                        self.assertTrue(math.isclose(float(expected), float(actual), rel_tol=1e-12), (name, arm))

    def test_sums_and_means_are_exactly_rounded(self):
        frame = pd.DataFrame({"K": ["a"] * 4, "Y": [1e16, 1.0, -1e16, 1.0]})
        table = pt.pivot_table(frame, {pt.ROW_KEYS: ["K"], pt.MEASURES: [measure(pt.SUM, "Y", "s"),
                                                                           measure(pt.MEAN, "Y", "m")]}).tables[pt.PIVOT]
        self.assertEqual(table["s"].tolist(), [2.0])
        self.assertEqual(table["m"].tolist(), [0.5])

    def test_order_statistics_equal_numpy_bit_for_bit(self):
        rng = np.random.default_rng(7)
        values = rng.normal(0, 1e6, size=4000)
        values[::17] = np.nan
        frame = pd.DataFrame({"K": rng.integers(0, 300, size=values.size).astype(str), "Y": values})
        recipe = {pt.ROW_KEYS: ["K"], pt.MEASURES: [measure(pt.MEDIAN, "Y", "med"), measure(pt.MINIMUM, "Y", "min"),
                                                     measure(pt.MAXIMUM, "Y", "max")], pt.TOTAL_ROW: True}
        table = pt.pivot_table(frame, recipe).tables[pt.PIVOT]
        for position, key in enumerate(table["K"].iloc[:-1]):
            group = frame.loc[frame["K"] == key, "Y"].dropna().to_numpy()
            for name, function in (("med", np.median), ("min", np.min), ("max", np.max)):
                self.assertEqual(repr(float(table[name].iloc[position])), repr(float(function(group))), (key, name))
        finite = values[np.isfinite(values)]
        self.assertEqual(repr(float(table["med"].iloc[-1])), repr(float(np.median(finite))))
        huge = pd.DataFrame({"K": ["a", "a"], "Y": [1.5e308, 1.7e308]})  # numpy.median overflows to inf here
        self.assertEqual(pt.pivot_table(huge, {pt.ROW_KEYS: ["K"], pt.MEASURES: [measure(pt.MEDIAN, "Y", "m")]}
                                        ).tables[pt.PIVOT]["m"].tolist(), [1.5e308 / 2 + 1.7e308 / 2])

    def test_blank_excluded_text_and_non_finite_values_do_not_count(self):
        frame = pd.DataFrame({"K": ["a"] * 6, "Y": pd.Series([1.0, np.inf, "x", None, True, 3.0], dtype=object)})
        options = {pt.ROW_KEYS: ["K"], pt.MEASURES: [measure(pt.ROW_COUNT, alias="rows"), measure(pt.N, "Y", "n"),
                                                      measure(pt.MEAN, "Y", "mean"), measure(pt.SD, "Y", "sd")]}
        result = pt.pivot_table(frame, options)
        table = result.tables[pt.PIVOT]
        self.assertEqual((table["rows"].iloc[0], table["n"].iloc[0], table["mean"].iloc[0]), (6, 2, 2.0))
        self.assertAlmostEqual(table["sd"].iloc[0], math.sqrt(2.0))
        provenance = pt.provenance(result)
        self.assertEqual(pt.cell_rows(provenance, 0, 2).indices.tolist(), [0, 5])
        self.assertEqual(pt.cell_rows(provenance, 0, 1).indices.tolist(), list(range(6)))

    def test_excluded_cells_of_the_masked_worksheet(self):
        frame = pd.DataFrame({"K": ["a", "a", "b"], "Y": pd.array([2, None, 5], dtype="Int64")})
        frame.attrs["excluded_cells"] = {(1, "Y")}
        options = {pt.ROW_KEYS: ["K"], pt.MEASURES: [measure(pt.ROW_COUNT, alias="rows"), measure(pt.N, "Y", "n")]}
        result = pt.pivot_table(frame, options)
        self.assertEqual(result.tables[pt.PIVOT]["rows"].tolist(), [2, 1])
        self.assertEqual(result.tables[pt.PIVOT]["n"].tolist(), [1, 1])
        settings = dict(zip(result.tables[pt.SETTINGS]["Setting"], result.tables[pt.SETTINGS]["Value"]))
        self.assertEqual(settings["Excluded measure values"], 1)

    def test_empty_combination_and_single_value_statistics(self):
        frame = pd.DataFrame({"R": ["a", "a", "b"], "C": ["x", "y", "x"], "Y": [1.0, 2.0, None]})
        options = {pt.ROW_KEYS: ["R"], pt.COLUMN_KEY: "C",
                   pt.MEASURES: [measure(pt.ROW_COUNT, alias="rows"), measure(pt.N, "Y", "n"),
                                 measure(pt.SUM, "Y", "s"), measure(pt.SD, "Y", "sd"), measure(pt.MEDIAN, "Y", "md")]}
        table = pt.pivot_table(frame, options).tables[pt.PIVOT]
        row = table.iloc[1]  # b: x has a blank value, y never occurs
        self.assertEqual((row["rows · x"], row["rows · y"], row["n · x"], row["n · y"]), (1, 0, 0, 0))
        self.assertTrue(pd.isna(row["s · x"]) and pd.isna(row["s · y"]) and pd.isna(row["md · y"]))
        self.assertTrue(pd.isna(table.iloc[0]["sd · x"]))  # one value: no sample SD

    def test_totals_come_from_the_observations_not_from_cell_means(self):
        frame = pd.DataFrame({"R": ["a", "a", "a", "b"], "C": ["x", "x", "y", "y"], "Y": [1.0, 3.0, 8.0, 4.0]})
        options = {pt.ROW_KEYS: ["R"], pt.COLUMN_KEY: "C", pt.MEASURES: [measure(pt.MEAN, "Y", "m")],
                   pt.TOTAL_ROW: True, pt.TOTAL_COLUMN: True}
        table = pt.pivot_table(frame, options).tables[pt.PIVOT]
        self.assertEqual(table.iloc[0]["m · [Total]"], 4.0)  # (1 + 3 + 8) / 3, not (2 + 8) / 2
        self.assertEqual(table.iloc[2]["m · y"], 6.0)
        self.assertEqual(table.iloc[2]["m · [Total]"], 4.0)
        self.assertEqual(table.iloc[2]["R"], pt.TOTAL_LABEL)

    def test_several_statistics_of_one_measure_and_row_count_without_column(self):
        frame = pd.DataFrame({"R": ["a", "b", "a"], "Y": [1.0, 2.0, 5.0]})
        options = {pt.ROW_KEYS: ["R"], pt.MEASURES: [measure(pt.ROW_COUNT), measure(pt.MINIMUM, "Y"),
                                                      measure(pt.MAXIMUM, "Y"), measure(pt.MEDIAN, "Y")]}
        table = pt.pivot_table(frame, options).tables[pt.PIVOT]
        self.assertEqual(list(table.columns), ["R", "Row count", "Minimum of Y", "Maximum of Y", "Median of Y"])
        self.assertEqual(table["Median of Y"].tolist(), [3.0, 2.0])
        self.assertEqual(table["Row count"].dtype, np.int64)


class KeysTests(unittest.TestCase):
    def test_number_text_and_leading_zeros_are_different_keys(self):
        frame = pd.DataFrame({"K": pd.Series([1, "1", "001", 1.0, "1"], dtype=object), "Y": [1, 2, 3, 4, 5]})
        result = pt.pivot_table(frame, {pt.ROW_KEYS: ["K"], pt.MEASURES: [measure(pt.SUM, "Y", "s")]})
        table = result.tables[pt.PIVOT]
        self.assertEqual(table["K"].tolist(), [1, '"1"', "001"])
        self.assertEqual(table["s"].tolist(), [5.0, 7.0, 3.0])
        rows = result.tables[pt.ROWS]
        self.assertEqual(rows["Kind"].tolist(), ["Number", "Text", "Text"])
        self.assertEqual(rows["Value"].tolist(), [1, "1", "001"])

    def test_a_group_called_total_stays_a_group(self):
        frame = pd.DataFrame({"K": ["Totale", "[Total]", "Total"], "Y": [1.0, 2.0, 3.0]})
        table = pt.pivot_table(frame, {pt.ROW_KEYS: ["K"], pt.MEASURES: [measure(pt.SUM, "Y", "s")],
                                       pt.TOTAL_ROW: True}).tables[pt.PIVOT]
        self.assertEqual(table["K"].tolist(), ["Totale", '"[Total]"', "Total", "[Total]"])
        self.assertEqual(table["s"].tolist(), [1.0, 2.0, 3.0, 6.0])

    def test_missing_level_is_not_a_text_with_the_same_spelling(self):
        frame = pd.DataFrame({"K": pd.Series([None, "[Missing level]", "Livello mancante"], dtype=object),
                              "Y": [1.0, 2.0, 3.0]})
        result = pt.pivot_table(frame, {pt.ROW_KEYS: ["K"], pt.MEASURES: [measure(pt.SUM, "Y", "s")],
                                        pt.MISSING_KEYS: pt.INCLUDE})
        self.assertEqual(result.tables[pt.PIVOT]["K"].tolist(), ["[Missing level]", '"[Missing level]"',
                                                                 "Livello mancante"])
        self.assertEqual(result.tables[pt.ROWS]["Kind"].tolist(), ["Missing", "Text", "Text"])

    def test_explicit_category_order_wins(self):
        frame = pd.DataFrame({"K": ["low", "high", "mid", "low"], "Y": [1.0, 2.0, 3.0, 4.0]})
        frame.attrs["category_orders"] = {"K": ["str:high", "str:mid", "str:low"]}
        table = pt.pivot_table(frame, {pt.ROW_KEYS: ["K"], pt.MEASURES: [measure(pt.SUM, "Y", "s")]}).tables[pt.PIVOT]
        self.assertEqual(table["K"].tolist(), ["high", "mid", "low"])
        self.assertEqual(table["s"].tolist(), [2.0, 3.0, 5.0])

    def test_three_row_keys_in_order_of_first_combination(self):
        frame = pd.DataFrame({"A": ["x", "y", "x", "x"], "B": [2, 1, 1, 2], "C": ["p", "p", "q", "p"],
                              "Y": [1.0, 2.0, 3.0, 4.0]})
        table = pt.pivot_table(frame, {pt.ROW_KEYS: ["A", "B", "C"],
                                       pt.MEASURES: [measure(pt.ROW_COUNT, alias="n")]}).tables[pt.PIVOT]
        self.assertEqual(table[["A", "B", "C", "n"]].values.tolist(),
                         [["x", 2, "p", 2], ["y", 1, "p", 1], ["x", 1, "q", 1]])

    def test_column_names_resolve_collisions_deterministically(self):
        frame = pd.DataFrame({"R": ["a", "a"], "C": pd.Series([1, "1"], dtype=object), "Y": [1.0, 2.0]})
        result = pt.pivot_table(frame, {pt.ROW_KEYS: ["R"], pt.COLUMN_KEY: "C",
                                        pt.MEASURES: [measure(pt.SUM, "Y", "R")]})
        self.assertEqual(list(result.tables[pt.PIVOT].columns), ["R", "R · 1", 'R · "1"'])
        columns = result.tables[pt.COLUMNS]
        self.assertEqual(columns["Kind"].tolist(), [None, "Number", "Text"])
        self.assertEqual(columns["Alias"].tolist(), [None, "R", "R"])
        clash = pd.DataFrame({"R · x": ["a"], "C": ["x"], "Y": [1.0]})
        names = list(pt.pivot_table(clash, {pt.ROW_KEYS: ["R · x"], pt.COLUMN_KEY: "C",
                                            pt.MEASURES: [measure(pt.SUM, "Y", "R")]}).tables[pt.PIVOT].columns)
        self.assertEqual(names, ["R · x", "R · x (2)"])


class RecipeTests(unittest.TestCase):
    frame = pd.DataFrame({"K": ["a", "b"], "C": ["x", "y"], "Y": [1.0, 2.0]})

    def refuse(self, options, field, text):
        with self.assertRaises(FieldError) as caught:
            pt.plan(self.frame, options)
        self.assertEqual(caught.exception.field, field)
        self.assertIn(text, str(caught.exception))

    def test_refusals_name_their_field(self):
        self.refuse({pt.ROW_KEYS: [], pt.MEASURES: [measure(pt.ROW_COUNT)]}, pt.ROW_KEYS, "at least one row key")
        self.refuse({pt.ROW_KEYS: ["K"], pt.MEASURES: []}, pt.MEASURES, "Add at least one measure")
        self.refuse({pt.ROW_KEYS: ["K", "C", "Y", "K"], pt.MEASURES: [measure(pt.ROW_COUNT)]}, pt.ROW_KEYS, "at most 3")
        self.refuse({pt.ROW_KEYS: ["K"], pt.COLUMN_KEY: "K", pt.MEASURES: [measure(pt.ROW_COUNT)]}, pt.COLUMN_KEY,
                    "already a row key")
        self.refuse({pt.ROW_KEYS: ["K"], pt.MEASURES: [measure(pt.MEAN, "Y", "m"), measure(pt.SUM, "Y", "m")]},
                    pt.MEASURES, 'Measures 1 and 2 have the same name "m"')
        self.refuse({pt.ROW_KEYS: ["K"], pt.MEASURES: [measure(pt.MEAN, None, "m")]}, pt.MEASURES,
                    "choose the column")
        self.refuse({pt.ROW_KEYS: ["K"], pt.MEASURES: [measure(pt.MEAN, "K", "m")]}, pt.MEASURES, "is a key")
        self.refuse({pt.ROW_KEYS: ["K"], pt.MEASURES: [measure("Mode", "Y", "m")]}, pt.MEASURES, "aggregation")

    def test_limits_are_checked_before_the_result_is_built(self):
        frame = pd.DataFrame({"K": [f"k{i}" for i in range(1000)], "C": [f"c{i % 300}" for i in range(1000)],
                              "Y": np.arange(1000.0)})
        options = {pt.ROW_KEYS: ["K"], pt.COLUMN_KEY: "C", pt.MEASURES: [measure(pt.SUM, "Y", "s"),
                                                                          measure(pt.MEAN, "Y", "m")]}
        with mock.patch.object(pt, "_pivot", side_effect=AssertionError("allocated")):
            with self.assertRaises(FieldError) as caught:
                pt.pivot_table(frame, options)
        self.assertIn("601 columns; the limit is 512", str(caught.exception))
        with mock.patch.object(pt, "MAX_CELLS", 100), mock.patch.object(pt, "_pivot",
                                                                         side_effect=AssertionError("allocated")):
            with self.assertRaises(FieldError) as caught:
                pt.pivot_table(frame, {**options, pt.COLUMN_KEY: None})
        self.assertIn("3,000 cells (1,000 rows × 3 columns); the limit is 100", str(caught.exception))
        with mock.patch.object(pt, "WORK_LIMIT", 10):
            with self.assertRaises(FieldError) as caught:
                pt.plan(frame, {**options, pt.COLUMN_KEY: None})
        self.assertIn("visit 3,000 values", str(caught.exception))

    def test_cancel_stops_without_a_result(self):
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(pt.PivotCancelled):
            pt.pivot_table(self.frame, {pt.ROW_KEYS: ["K"], pt.MEASURES: [measure(pt.ROW_COUNT)]}, cancel=cancel)

    def test_preview_counts_everything_and_builds_the_head(self):
        frame = pd.DataFrame({"K": [f"k{i}" for i in range(40)], "C": [f"c{i % 15}" for i in range(40)],
                              "Y": np.arange(40.0)})
        result = pt.preview(frame, {pt.ROW_KEYS: ["K"], pt.COLUMN_KEY: "C", pt.MEASURES: [measure(pt.SUM, "Y", "s")],
                                    pt.TOTAL_ROW: True})
        self.assertEqual((result.rows, result.columns, len(result.table), len(result.table.columns)), (41, 16, 25, 12))
        full = pt.pivot_table(frame, {pt.ROW_KEYS: ["K"], pt.COLUMN_KEY: "C", pt.MEASURES: [measure(pt.SUM, "Y", "s")],
                                      pt.TOTAL_ROW: True}).tables[pt.PIVOT]
        pd.testing.assert_frame_equal(result.table, full.iloc[:25, :12])

    def test_canonical_fills_the_defaults(self):
        self.assertEqual(pt.canonical({pt.ROW_KEYS: ["K"], pt.MEASURES: [measure(pt.MEAN, "Y")]}),
                         {pt.ROW_KEYS: ["K"], pt.COLUMN_KEY: None,
                          pt.MEASURES: [{pt.COLUMN: "Y", pt.AGGREGATION: pt.MEAN, pt.ALIAS: "Mean of Y"}],
                          pt.MISSING_KEYS: pt.OMIT, pt.TOTAL_ROW: False, pt.TOTAL_COLUMN: False})


class ProvenanceTests(unittest.TestCase):
    def test_row_identities_follow_reorders_and_report_deleted_rows(self):
        frame = pd.DataFrame({"K": ["a", "b", "a", "b"], "Y": [1.0, 2.0, 3.0, 4.0]})
        frame.attrs[ROW_SPANS] = current_spans(frame)
        result = pt.pivot_table(frame, {pt.ROW_KEYS: ["K"], pt.MEASURES: [measure(pt.SUM, "Y", "s")]})
        provenance = pt.provenance(result)
        cell = pt.cell_rows(provenance, 0, 1)
        tokens = [provenance.tokens[i] for i in cell.indices]
        reordered = frame.iloc[[3, 2, 1, 0]].reset_index(drop=True)
        spans = after_permutation(frame, [3, 2, 1, 0])
        self.assertEqual(rows_of(spans, tokens), [3, 1])  # the two "a" rows, wherever they went
        self.assertEqual(reordered.loc[[3, 1], "Y"].tolist(), [1.0, 3.0])
        inserted = after_insertion(frame, 0, 2)
        self.assertEqual(rows_of(inserted, tokens), [2, 4])
        deleted = frame.drop(index=0).reset_index(drop=True)
        from analisi.worksheet_row_identity import after_deletion
        self.assertEqual(rows_of(after_deletion(frame, [0]), tokens), [None, 1])
        self.assertEqual(len(deleted), 3)

    def test_key_cells_and_totals_list_the_union(self):
        frame = adapter.frames(DATA / "dati")["vendite"]
        result = pt.pivot_table(frame, adapter.recipe(pt.OMIT))
        provenance = pt.provenance(result)
        ids = frame["ID"].tolist()
        key = pt.cell_rows(provenance, 0, 0)
        self.assertIsNone(key.measure)
        self.assertEqual([ids[provenance.positions[i]] for i in key.indices], ["R01", "R02", "R03", "R04"])
        last = len(result.tables[pt.PIVOT]) - 1
        total = pt.cell_rows(provenance, last, 0)
        self.assertEqual(len(total.indices), 10)
        self.assertIsNone(pt.cell_rows(provenance, last + 1, 0))


if __name__ == "__main__":
    unittest.main()
