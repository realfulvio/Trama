"""Unit tests for the duplicate-rows engine (analisi.duplicate_rows)."""
from __future__ import annotations

import csv
from datetime import date, datetime
import io
import unittest

import numpy as np
import pandas as pd

from analisi.data import Dataset
from analisi.i18n import active_language, set_language


def _duplicati_dataset() -> Dataset:
    rows = [
        ["R01", "A", 1.0, 1.125, 1],
        ["R02", "B", 2.0, 2.125, 1],
        ["R03", "a", 1.0, 3.125, 1],
        ["R04", "A", 1.0, 4.125, 0],
        ["R05", "B", 2.0, 5.125, 0],
        ["R06", "B", 2.0, 6.125, 1],
        ["R07", "C", None, 7.125, 1],
        ["R08", "C", None, 8.125, 1],
        ["R09", "C", 3.0, 9.125, 1],
        ["R10", "A", 1.0000000000000002, 10.125, 1],
        ["R11", "A", 1.0, 11.125, 1],
        ["R12", "001", 4.0, 12.125, 1],
        ["R13", "1", 4.0, 13.125, 1],
        ["R14", "Straße", 5.0, 14.125, 1],
        ["R15", "STRASSE", 5.0, 15.125, 1],
        ["R16", "B", 2.0, 16.125, 0],
        ["R17", None, None, 17.125, 1],
        ["R18", None, None, 18.125, 1],
        ["R19", "D", 0.0, 19.125, 1],
        ["R20", "D", -0.0, 20.125, 1],
    ]
    frame = pd.DataFrame(rows, columns=["ID", "Lotto", "Dose", "Misura", "Visibile"])
    frame["ID"] = frame["ID"].astype("string")
    frame["Lotto"] = frame["Lotto"].astype("string")
    dataset = Dataset(frame, table_format="multivariable")
    dataset.excluded = {(4, 3), (10, 2)}  # D5 (non-key) and C11 (key Dose)
    return dataset


class DuplicateRowsEngineTests(unittest.TestCase):
    def setUp(self):
        self._lang = active_language()
        set_language("en")

    def tearDown(self):
        set_language(self._lang)

    def _single_key(self, values):
        from analisi.duplicate_rows import DuplicateOptions, available_key_columns, find_duplicate_rows

        dataset = Dataset(pd.DataFrame({"Key": pd.Series(values, dtype=object)}), table_format="multivariable")
        key = available_key_columns(dataset)[0].column_id
        return find_duplicate_rows(dataset, DuplicateOptions((key,)))

    def test_decimal_keys_keep_all_digits_regardless_of_context(self):
        from decimal import Decimal, localcontext

        first = Decimal("0.111111111111111111111111111111")
        other = Decimal("0.111111111111111111111111111112")
        with localcontext() as ctx:
            ctx.prec = 12
            result = self._single_key([first, other, Decimal(str(first) + "0"), 1, Decimal("1.0")])
        self.assertEqual([g.rows_1based for g in result.groups], [(1, 3), (4, 5)])
        self.assertEqual(result.stored_key_text(0, 0), str(first))

    def test_datetimes_outside_nanosecond_range_and_precise_timestamps(self):
        result = self._single_key([
            datetime(1500, 1, 1), np.datetime64("1500-01-01"), datetime(2400, 1, 1),
            pd.Timestamp("2020-01-01T00:00:00.000000001"), pd.Timestamp("2020-01-01"),
            pd.Timestamp("2020-01-01T01:00:00+01:00"), pd.Timestamp("2020-01-01T00:00:00Z"),
        ])
        self.assertEqual([g.rows_1based for g in result.groups], [(1, 2), (6, 7)])

    def test_durations_cannot_be_confused_with_numbers_and_copy_as_durations(self):
        from datetime import timedelta

        result = self._single_key([
            np.timedelta64(1, "D"), 1, pd.Timedelta(hours=24), np.timedelta64("NaT", "ns"),
            timedelta(days=120000), np.timedelta64(120000, "D"),
        ])
        self.assertEqual([g.rows_1based for g in result.groups], [(1, 3), (5, 6)])
        self.assertEqual(result.stored_key_text(0, 0), str(np.timedelta64(1, "D")))
        self.assertEqual(result.stored_key_text(3, 0), "")

    def test_four_canonical_modes_on_duplicati_fixture(self):
        from analisi.duplicate_rows import DuplicateOptions, available_key_columns, find_duplicate_rows

        dataset = _duplicati_dataset()
        cols = available_key_columns(dataset)
        by_name = {opt.name: opt.column_id for opt in cols}
        keys = (by_name["Lotto"], by_name["Dose"])

        exact = find_duplicate_rows(dataset, DuplicateOptions(keys))
        self.assertEqual([list(g.rows_1based) for g in exact.groups], [[1, 4], [2, 5, 6, 16], [19, 20]])
        self.assertEqual(sorted(occ.row + 1 for occ in exact.subsequent_occurrences), [4, 5, 6, 16, 20])
        self.assertEqual([r + 1 for r in exact.discarded_rows], [7, 8, 11, 17, 18])
        self.assertEqual([r + 1 for r in exact.hidden_rows], [])

        nocase = find_duplicate_rows(dataset, DuplicateOptions(keys, ignore_case=True))
        self.assertEqual([list(g.rows_1based) for g in nocase.groups], [[1, 3, 4], [2, 5, 6, 16], [14, 15], [19, 20]])
        self.assertEqual(sorted(occ.row + 1 for occ in nocase.subsequent_occurrences), [3, 4, 5, 6, 15, 16, 20])
        self.assertEqual([r + 1 for r in nocase.discarded_rows], [7, 8, 11, 17, 18])

        partial = find_duplicate_rows(dataset, DuplicateOptions(keys, ignore_case=True, include_partial_empty=True))
        self.assertEqual(
            [list(g.rows_1based) for g in partial.groups],
            [[1, 3, 4], [2, 5, 6, 16], [7, 8], [14, 15], [19, 20]],
        )
        self.assertEqual(sorted(occ.row + 1 for occ in partial.subsequent_occurrences), [3, 4, 5, 6, 8, 15, 16, 20])
        self.assertEqual([r + 1 for r in partial.discarded_rows], [11, 17, 18])

        hidden_mask = dataset.raw["Visibile"].to_numpy() == 0
        visible = find_duplicate_rows(
            dataset,
            DuplicateOptions(keys, ignore_case=True, include_partial_empty=True, visible_only=True),
            hidden_mask=hidden_mask,
        )
        self.assertEqual(
            [list(g.rows_1based) for g in visible.groups],
            [[1, 3], [2, 6], [7, 8], [14, 15], [19, 20]],
        )
        self.assertEqual(sorted(occ.row + 1 for occ in visible.subsequent_occurrences), [3, 6, 8, 15, 20])
        self.assertEqual([r + 1 for r in visible.discarded_rows], [11, 17, 18])
        self.assertEqual([r + 1 for r in visible.hidden_rows], [4, 5, 16])

    def test_typed_values_no_type_confusion_no_strip_no_accent_fold_and_missing_marker(self):
        from analisi.duplicate_rows import DuplicateOptions, available_key_columns, find_duplicate_rows

        d1 = date(2025, 3, 10)
        dt1 = datetime(2025, 3, 10, 0, 0, 0)
        # Mixed typed column: bools, ints, floats, strings, dates, literal "NA", missing, spaces, accents
        frame = pd.DataFrame({
            "K1": pd.Series(
                [
                    True, 1, 1.0, "1", "True",
                    False, 0, -0.0, "0", "False",
                    "A", "A ", "caf\u00e9", "cafe\u0301",
                    d1, d1, dt1, "2025-03-10",
                    "NA", None, None,
                    (1 << 53), float(1 << 53), (1 << 53) + 1,
                ],
                dtype=object,
            ),
            "K2": pd.Series(
                [
                    1, 1, 1, 1, 1,
                    1, 1, 1, 1, 1,
                    1, 1, 1, 1,
                    1, 1, 1, 1,
                    "x", "x", "x",
                    1, 1, 1,
                ],
                dtype=object,
            ),
        })
        ds = Dataset(frame, table_format="multivariable")
        cols = available_key_columns(ds)
        keys = (cols[0].column_id, cols[1].column_id)
        res = find_duplicate_rows(ds, DuplicateOptions(keys, include_partial_empty=True))
        groups = [list(g.rows_1based) for g in res.groups]
        # 1 (int) == 1.0 (float) -> [2, 3]; NOT True (1) nor "1" (4)
        # 0 (int) == -0.0 (float) -> [7, 8]; NOT False (6) nor "0" (9)
        # "A" (11) != "A " (12); NFC "café" (13) != NFD "cafe\u0301" (14)
        # d1 == d1 -> [15, 16]; distinct from dt1 (17) and "2025-03-10" (18)
        # None == None -> [20, 21]; distinct from literal "NA" (19)
        # 2**53 (int) == float(2**53) -> [22, 23]; distinct from 2**53 + 1 (24)
        self.assertEqual(groups, [[2, 3], [7, 8], [15, 16], [20, 21], [22, 23]])

    def test_formula_columns_valid_and_broken_and_chunked_equivalence(self):
        from analisi.duplicate_rows import DuplicateOptions, DuplicateScan, available_key_columns, duplicate_source_frame

        frame = pd.DataFrame({"X": [1.0, 2.0, 1.0, 3.0], "Y": [10.0, 20.0, 10.0, 30.0]})
        ds = Dataset(frame, table_format="multivariable")
        ds.set_formula("SumXY", 'COL("X") + COL("Y")')
        cols = available_key_columns(ds)
        by_name = {c.name: c.column_id for c in cols}
        src_frame, tokens, errs, excl = duplicate_source_frame(ds)
        scan = DuplicateScan(
            src_frame,
            tokens,
            DuplicateOptions((by_name["SumXY"],)),
            excluded_cells=excl,
            formula_errors=errs,
            chunk=1,
        )
        steps = 0
        while not scan.step():
            steps += 1
        result = scan.result
        self.assertGreaterEqual(steps, 3)
        self.assertEqual([list(g.rows_1based) for g in result.groups], [[1, 3]])
        self.assertEqual(result.discarded_rows, ())

        # Broken formula column discards all rows when selected as a key.
        ds.formulas["Bad"] = 'COL("MissingCol") + 1'
        cols2 = available_key_columns(ds)
        by_name2 = {c.name: c.column_id for c in cols2}
        src_frame2, tokens2, errs2, excl2 = duplicate_source_frame(ds)
        scan2 = DuplicateScan(
            src_frame2,
            tokens2,
            DuplicateOptions((by_name2["Bad"],)),
            excluded_cells=excl2,
            formula_errors=errs2,
        )
        res2 = scan2.run()
        self.assertEqual(res2.groups, ())
        self.assertEqual([r + 1 for r in res2.discarded_rows], [1, 2, 3, 4])

    def test_tsv_copy_escaping_precision_and_subsequent_only(self):
        from analisi.duplicate_rows import DuplicateOptions, available_key_columns, find_duplicate_rows, format_duplicates_tsv

        frame = pd.DataFrame({
            "Label": ['a\tb', 'a\tb', 'quote"here\nline2', 'quote"here\nline2', 'unique'],
            "Val": [1.0000000000000002, 1.0000000000000002, -0.0, 0.0, 5.0],
        })
        ds = Dataset(frame, table_format="multivariable")
        cols = available_key_columns(ds)
        res = find_duplicate_rows(ds, DuplicateOptions((cols[0].column_id, cols[1].column_id)))

        full_tsv = format_duplicates_tsv(res, subsequent_only=False)
        parsed = list(csv.reader(io.StringIO(full_tsv), delimiter="\t"))
        self.assertEqual(len(parsed), 5)  # header + 4 rows
        self.assertEqual(parsed[1][5], "a\tb")
        self.assertEqual(parsed[1][6], "1.0000000000000002")
        self.assertEqual(parsed[3][5], 'quote"here\nline2')
        self.assertEqual(parsed[3][6], "-0")
        self.assertEqual(parsed[4][6], "0")

        sub_tsv = format_duplicates_tsv(res, subsequent_only=True)
        parsed_sub = list(csv.reader(io.StringIO(sub_tsv), delimiter="\t"))
        self.assertEqual(len(parsed_sub), 3)  # header + 2 subsequent rows
        self.assertEqual(parsed_sub[1][1], "2")   # row 2
        self.assertEqual(parsed_sub[1][3], "1")   # original first row 1
        self.assertEqual(parsed_sub[1][4], "2")   # group size 2
        self.assertEqual(parsed_sub[2][1], "4")   # row 4
        self.assertEqual(parsed_sub[2][3], "3")   # original first row 3
        self.assertEqual(parsed_sub[2][4], "2")   # group size 2

    def test_validation_rejects_empty_duplicate_or_over_five_keys(self):
        from analisi.duplicate_rows import DuplicateOptions, available_key_columns, find_duplicate_rows

        frame = pd.DataFrame({f"C{i}": [1, 1] for i in range(6)})
        ds = Dataset(frame, table_format="multivariable")
        cols = available_key_columns(ds)
        ids = [c.column_id for c in cols]
        with self.assertRaises(ValueError):
            find_duplicate_rows(ds, DuplicateOptions(()))
        with self.assertRaises(ValueError):
            find_duplicate_rows(ds, DuplicateOptions((ids[0], ids[0])))
        with self.assertRaises(ValueError):
            find_duplicate_rows(ds, DuplicateOptions(tuple(ids)))


if __name__ == "__main__":
    unittest.main()
