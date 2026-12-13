"""Indexed text values must keep their group positions, order and exclusions."""
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from analisi.source_link import record_key, read_link_record, link_record
from analisi.text_import import ImportCancelled, ImportOptions, RowCondition, TextImport
from tests.test_source_link import link_file, plan_for, _project


class UnstackTests(unittest.TestCase):
    def test_numeric_gaps_and_ragged_groups_after_filtering(self):
        src = TextImport.parse("ID;X;G\na;*1,25;5\nb;9;3\nc;NA;5\nd;9;skip\ne;2,5*;05\n", ".csv")
        opt = ImportOptions(unstack=("X", "G"), missing_code="NA", mark_excluded=True, leading_star=True,
                            row_conditions=(RowCondition("omit", "G", "eq", "skip"),))
        frame = src.table(opt)
        self.assertEqual(list(frame), ["3", "4", "5"])
        self.assertEqual(frame.shape, (3, 3))
        self.assertEqual(frame["3"].dropna().tolist(), [9])
        self.assertTrue(frame["4"].isna().all())
        self.assertEqual(frame["5"].dropna().tolist(), [1.25, 2.5])
        self.assertTrue(pd.isna(frame.iat[1, 2]))
        self.assertEqual(frame.attrs["excluded"], [(0, 2), (2, 2)])
        self.assertEqual(src.table(opt, limit=(1, 2)).shape, (1, 2))

    def test_headerless_negative_groups_and_input_order(self):
        src = TextImport.parse("0\t008\n-2\t001\n0\t009\n-2\t004\n", ".tsv")
        opt = ImportOptions(header=False, unstack=(1, 0))
        frame = src.table(opt)
        self.assertEqual(list(frame), ["-2", "-1", "0"])
        self.assertEqual(frame["-2"].tolist(), ["001", "004"])
        self.assertEqual(frame["0"].tolist(), ["008", "009"])

    def test_missing_and_invalid_groups_do_not_move_values(self):
        for bad in ("A", "1.5", "1e2", "NA", "", "2*", "1_3"):
            src = TextImport.parse(f"X,G\n3,2\n4,{bad}\n", ".csv", "Comma")
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "2"):
                src.plan(ImportOptions(unstack=("X", "G"), missing_code="NA", mark_excluded=True))

    def test_sparse_limit_checked_before_building_rectangle(self):
        for data in ("1,1\n2,513\n", "2,1\n" * 4000 + "1,512\n", "2," + "9" * 6000 + "\n"):
            with self.assertRaises(ValueError):
                TextImport.parse(data, ".csv", "Comma").plan(ImportOptions(header=False, unstack=(0, 1)))
        src = TextImport.parse("X,G\n2,1\n1,512\n", ".csv")
        self.assertEqual(len(src.plan(ImportOptions(unstack=(0, 1))).columns), 512)
        with self.assertRaises(ValueError):
            src.plan(ImportOptions(unstack=("G", 1)))

    def test_cancel_during_grouping(self):
        src = TextImport.parse("X,G\n" + "2,1\n" * 5000, ".csv")
        checks = iter((False, True))
        with self.assertRaises(ImportCancelled):
            src.plan(ImportOptions(unstack=("X", "G")), cancel=lambda: next(checks))

    def test_link_round_trip_and_changed_headers(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "measure.csv"
            path.write_text("X,G\n7,2\n8,1\n9,2\n")
            opt = ImportOptions(unstack=("X", "G"))
            project, title = link_file(path, key=None, options=opt)
            saved = path.with_suffix(".alab")
            project.save(saved)
            project = _project()
            project.load(saved)
            link = project.tables[title].source_link
            self.assertEqual(record_key(link), "source_link_indexed")
            self.assertEqual(link.options, opt)
            path.write_text("G,X\n1,8\n2,7\n2,10\n")
            plan = plan_for(project, title)
            self.assertFalse(plan.problems)
            with self.assertRaises(ValueError):
                project.update_from_source(title, plan)
            project.update_from_source(title, plan, replace_rows=True)
            self.assertEqual(project.tables[title].raw["2"].tolist(), [7, 10])
            project.undo()
            self.assertEqual(project.tables[title].raw["2"].tolist(), [7, 9])
            path.write_text("G,G,X\n1,2,7\n")
            with self.assertRaises(ValueError):
                plan_for(project, title)
            for bad in (["G", "G"], [True, 1], ["X"], [None, "X"], "XY", []):
                record = link_record(link)
                record["options"]["unstack"] = bad
                with self.assertRaises(ValueError):
                    read_link_record(record)
