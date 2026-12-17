"""Regression cases for edits made through the Classic Qt project."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import pandas as pd

from analisi.grid_data import clipboard_rows, copy_block
from analisi.i18n import active_language, set_language
from trama_qt.project import Project


class WorksheetIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(set_language, active_language())
        set_language("en")
        self.project = Project()
        self.project.add_tables({"Data": pd.DataFrame({"X": [1, 2], "Y": [0.25, 0.5]})})
        self.sheet = self.project.tables["Data"]

    def test_decimal_edits_check_only_integers_that_survive_the_operation(self):
        for dtype, wide in (("Int64", -(2**53 + 1)), ("UInt64", 2**64 - 1)):
            with self.subTest(dtype=dtype):
                project = Project()
                project.add_tables({"A": pd.DataFrame({"ID": pd.Series([wide, 42, pd.NA], dtype=dtype)})})
                data = project.tables["A"]
                with self.assertRaisesRegex(ValueError, "precision"):
                    project.paste("A", 1, 0, [["0.5"]])
                self.assertEqual(int(data.raw.ID.iloc[0]), wide)
                self.assertFalse(project.history.changes)
                project.paste("A", 0, 0, [["0.5"], ["1.5"]], target_rows=[0, 2])
                self.assertEqual(data.raw.ID.tolist(), [0.5, 42, 1.5])
                project.undo()
                self.assertEqual(int(data.raw.ID.iloc[0]), wide)
                project.edit_cell("A", 0, 0, "0.5")
                self.assertEqual(data.raw.ID.iloc[0], 0.5)
                project.undo()
                self.assertEqual(int(data.raw.ID.iloc[0]), wide)

    def test_decimal_series_can_replace_but_never_round_a_wide_integer(self):
        from analisi.numeric_series import ARITHMETIC
        project = Project()
        project.add_tables({"A": pd.DataFrame({"X": [2**53 + 1, 1, 2]})})
        data = project.tables["A"]
        params = dict(mode=ARITHMETIC, start_text="0.5", step_text="1", count=2, confirm_replace=True)
        with self.assertRaises(ValueError):
            project.create_numeric_series("A", 1, 0, **params)
        self.assertFalse(project.history.changes)
        project.create_numeric_series("A", 0, 0, **params)
        self.assertEqual(data.raw.X.tolist(), [0.5, 1.5, 2.0])
        project.undo()
        self.assertEqual(data.raw.X.tolist(), [2**53 + 1, 1, 2])

    def test_validate_formulas_once_against_the_final_worksheet(self):
        from unittest.mock import patch
        from analisi import data
        self.sheet.set_formula("Total", "X + Y")
        for action in (lambda: self.project.edit_cell("Data", 0, 0, "4"),
                       lambda: self.project.paste("Data", 0, 0, [["5"]], paste_excluded={(0, 0)}),
                       lambda: self.project.clear("Data", (0, 0, 0, 0))):
            with patch.object(data, "formula", wraps=data.formula) as calls:
                action()
                self.assertEqual(calls.call_count, 1)
        self.assertTrue(pd.isna(self.sheet.frame().Total.iloc[0]))
        self.project.undo()
        self.assertEqual(self.sheet.excluded, {(0, 0)})
        self.assertTrue(pd.isna(self.sheet.frame().Total.iloc[0]))
        self.project.undo()
        self.assertEqual(self.sheet.frame().Total.iloc[0], 4.25)

    def test_failed_formula_check_keeps_edits_out_of_history(self):
        from unittest.mock import patch
        self.sheet.set_formula("Total", "X + Y")
        before = self.sheet.raw
        revision = self.project.revision
        with patch("analisi.data.formula", side_effect=ValueError("Invalid formula")):
            with self.assertRaisesRegex(ValueError, "Invalid formula"):
                self.project.paste("Data", 0, 0, [["5"]], paste_excluded={(0, 0)})
        self.assertIs(self.sheet.raw, before)
        self.assertFalse(self.sheet.excluded)
        self.assertEqual(self.project.revision, revision)

    def test_float_column_refuses_inexact_integer_without_partial_paste(self):
        self.project.toggle_exclusion("Data", [(1, 0)])
        raw = self.sheet.raw
        before = self.project.revision
        self.project.dirty = False
        for sign in ("", "-"):
            number = sign + str(2**53 + 1)
            with self.assertRaisesRegex(ValueError, "Y: .*precision"):
                self.project.paste("Data", 0, 0, [["99", "2"], ["98", number]])
            set_language("it")
            with self.assertRaisesRegex(ValueError, "precisione"):
                self.project.edit_cell("Data", 0, 1, number)
            set_language("en")
            self.assertIs(self.sheet.raw, raw)
            self.assertEqual(self.project.revision, before)
            self.assertFalse(self.project.dirty)
            self.assertEqual(self.sheet.excluded, {(1, 0)})

    def test_exact_int_and_scientific_clipboard_values_round_trip(self):
        self.project.paste("Data", 0, 0, [[str(2**53 + 1), str(2**53 + 2)]])
        self.assertEqual(int(self.sheet.raw.iat[0, 0]), 2**53 + 1)
        self.assertEqual(int(self.sheet.raw.iat[0, 1]), 2**53 + 2)
        source = pd.DataFrame({"Value": [1e23, 1.2345678901234567e+28]})
        for mark in (".", ","):
            rows = clipboard_rows(copy_block(source, (0, 0, 1, 0), set(), decimal_mark=mark))
            self.project.paste("Data", 0, 1, rows)
            self.assertEqual(list(self.sheet.raw.Y), list(source.Value))
        with TemporaryDirectory() as folder:
            path = Path(folder) / "Misure α.alab"
            self.project.save(path)
            reopened = Project()
            reopened.load(path)
            frame = reopened.tables["Data"].raw
            self.assertEqual(int(frame.iat[0, 0]), 2**53 + 1)
            self.assertEqual(list(frame.Y), list(source.Value))

    def test_masking_boolean_and_integer_cells_preserves_other_rows(self):
        frame = pd.DataFrame({
            "Flag": [True, False, True, False],
            "Key": [2**53 + 1, 2**53 + 3, 5, 6],
            "Value": [0.0, -0.0, None, 1.25],
        }, index=[5, 6, 8, 9])
        self.project.add_tables({"Flags": frame})
        sheet = self.project.tables["Flags"]
        self.project.toggle_exclusion("Flags", [(0, 0), (3, 0), (1, 1), (2, 2)])
        masked = sheet.frame(mask_excluded=True)
        self.assertEqual(str(masked.Flag.dtype), "boolean")
        self.assertEqual(masked.Flag.isna().tolist(), [True, False, False, True])
        self.assertEqual(int(masked.Key.iloc[0]), 2**53 + 1)
        self.assertTrue(pd.isna(masked.Key.iloc[1]))
        self.assertEqual(masked.attrs["excluded_cells"], {(0, "Flag"), (3, "Flag"), (1, "Key"), (2, "Value")})
        self.assertEqual(sheet.raw.Flag.tolist(), [True, False, True, False])
        self.assertEqual(int(sheet.raw.Key.iloc[1]), 2**53 + 3)
        self.project.undo()
        self.assertFalse(sheet.excluded)
        self.assertTrue(sheet.frame(mask_excluded=True).Flag.iloc[0])
