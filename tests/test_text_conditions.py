"""Conditional row selection before importing or refreshing a delimited worksheet."""
from pathlib import Path
import tempfile
import unittest

from analisi.source_link import link_record, read_link_record, record_key
from analisi.text_import import ImportOptions, TextImport
from tests.test_source_link import link_file, plan_for, column, _project


class ConditionTests(unittest.TestCase):
    def options(self, *conditions, **fields):
        from analisi.text_import import RowCondition
        return ImportOptions(row_conditions=tuple(RowCondition(*c) for c in conditions), **fields)

    def test_bounds_then_markers_then_omission_then_stride(self):
        text = TextImport.parse("ID;X;flag\n00;9;end\n01;0;N\n02;*1,2;N\n03;5;DEL\n"
                                "04;6;N\n05;9*;end\n06;17;N\n", ".csv")
        options = self.options(("start", "X", "ge", "1,2"), ("end", "flag", "eq", "end"),
                               ("omit", "flag", "contains", "EL"), mark_excluded=True, leading_star=True,
                               last_column=2, skip_rows=1, first_row=2)
        frame = text.table(options)
        self.assertEqual(frame["ID"].tolist(), ["02", "05"])
        self.assertEqual(frame["X"].tolist(), [1.2, 9.0])
        self.assertEqual(frame.attrs["excluded"], [(0, 1), (1, 1)])
        self.assertEqual(list(text.plan(options).rows), [3, 6])

    def test_empty_short_missing_and_literal_zero(self):
        text = TextImport.parse("a,001\nb,1\nc,NA*\nd\ne,  \nf,2\n", ".csv")
        options = self.options(("omit", 1, "empty", ""), header=False, missing_code="NA", mark_excluded=True)
        self.assertEqual(list(text.plan(options).rows), [0, 1, 5])
        self.assertEqual(list(text.plan(self.options(("omit", 1, "eq", "1"), header=False)).rows),
                         [0, 2, 3, 4, 5])
        self.assertEqual(list(text.plan(self.options(("omit", 1, "gt", "1"), header=False)).rows),
                         [0, 1, 2, 3, 4])
        self.assertEqual(list(text.plan(self.options(("start", 1, "eq", "1"),
                                                    ("end", 1, "eq", "1"), header=False)).rows), [1])

    def test_invalid_or_unmatched_rules_stop_instead_of_importing_different_rows(self):
        text = TextImport.parse("x,y\na,1\nb,2\n", ".csv")
        for rule in (("start", "x", "eq", "A"), ("end", "x", "eq", "z"),
                     ("omit", "y", "gt", "NaN"), ("omit", "x", "contains", ""),
                     ("omit", "y", "lt", "3"), ("end", "z", "eq", "a")):
            with self.subTest(rule=rule), self.assertRaises(ValueError):
                text.table(self.options(rule))

    def test_link_reopens_remaps_non_imported_column_and_undoes(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "rows.csv"
            path.write_text("ID,X,State\na,1,pass\nb,2,drop\nc,3,pass\n")
            options = self.options(("omit", "State", "eq", "drop"), last_column=2)
            project, title = link_file(path, options=options)
            saved = path.with_suffix(".alab")
            project.save(saved)
            project = _project()
            project.load(saved)
            link = project.tables[title].source_link
            self.assertEqual(record_key(link), "source_link_filtered")
            self.assertEqual(link.options, options)
            path.write_text("State,ID,X\ndrop,a,1\npass,b,5\npass,c,3\n")
            plan = plan_for(project, title)
            self.assertFalse(plan.problems)
            project.update_from_source(title, plan)
            self.assertEqual(column(project, title, "ID"), ["b", "c"])
            project.undo()
            self.assertEqual(column(project, title, "ID"), ["a", "c"])
            project.undo(redo=True)
            self.assertEqual(column(project, title, "X"), [5, 3])
            for header in ("ID,X,Other", "ID,X,State,State"):
                path.write_text(header + "\na,1,pass\n")
                with self.assertRaises(ValueError):
                    plan_for(project, title)
            for rules in (None, [{}], [dict(kind="omit", column=True, operator="eq", value="drop")],
                          [dict(kind="omit", column="State", operator="bad", value="drop")]):
                record = link_record(link)
                record["options"]["row_conditions"] = rules
                with self.assertRaises(ValueError):
                    read_link_record(record)

    def test_numeric_comparisons_keep_integer_precision_and_ignore_nonfinite_text(self):
        source = TextImport.parse("X\n9007199254740992\n9007199254740993\nNaN\nInf\n", ".csv", "Comma")
        for op, expected in (("gt", [1, 3, 4]), ("le", [2, 3, 4])):
            options = self.options(("omit", "X", op, "9007199254740992"))
            self.assertEqual(list(source.plan(options).rows), expected)

    def test_cancel_during_search_for_start(self):
        from analisi.text_import import ImportCancelled
        text = TextImport.parse("X\n" + "0\n" * 10000, ".csv", "Comma")
        checks = iter((False, True))
        with self.assertRaises(ImportCancelled):
            text.plan(self.options(("start", "X", "eq", "1")), cancel=lambda: next(checks))
