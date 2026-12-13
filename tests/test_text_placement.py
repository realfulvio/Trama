"""The preview, the imported sheet and refresh use the same source-to-destination mapping."""
from pathlib import Path
import tempfile
import unittest

import pandas as pd

from analisi.text_import import ImportCancelled, ImportOptions, RowCondition, TextImport
from analisi.source_link import link_record, read_link_record, record_key
from tests.test_source_link import link_file, plan_for, _project


def options(*args, **kwargs):
    from analisi.text_import import Placement
    return ImportOptions(placement=Placement(*args, **kwargs))


class PlacementTests(unittest.TestCase):
    def test_triplicates_by_rows_restart_after_five(self):
        src = TextImport.parse("Response\n" + "".join(f"{i}\n" for i in range(1, 31)), ".csv")
        opt = options("rows", 3, 5)
        expected = [[1, 2, 3, 16, 17, 18], [4, 5, 6, 19, 20, 21], [7, 8, 9, 22, 23, 24],
                    [10, 11, 12, 25, 26, 27], [13, 14, 15, 28, 29, 30]]
        self.assertEqual(src.table(opt).values.tolist(), expected)
        self.assertEqual(src.table(opt, limit=(1, 4)).values.tolist(), [[1, 2, 3, 16]])
        self.assertEqual(src.table(opt, columns=[4, 1]).iloc[4].tolist(), [29, 14])

    def test_row_major_order_and_padding_incomplete_groups(self):
        src = TextImport.parse("A;B;C\n1;2;3\n4;5;6\n7;8;9\n", ".csv")
        for opt, expected in (
                (options("transpose"), [[1, 4, 7], [2, 5, 8], [3, 6, 9]]),
                (options("rows", 4), [[1, 2, 3, 4], [5, 6, 7, 8], [9, -1, -1, -1]]),
                (options("columns", 4), [[1, 5, 9], [2, 6, -1], [3, 7, -1], [4, 8, -1]]),
                (options("rows", 2, 3), [[1, 2, 7, 8], [3, 4, 9, -1], [5, 6, -1, -1]])):
            with self.subTest(opt=opt):
                self.assertEqual(src.table(opt).fillna(-1).values.tolist(), expected)

    def test_empty_rows_after_filters_and_markers(self):
        from analisi.text_import import Placement
        src = TextImport.parse("State;A;B\nkeep;*2,125;NA\nok;NA*; \nskip;9;9\nkeep;;4,25*\n", ".csv")
        opt = ImportOptions(row_conditions=(RowCondition("omit", "State", "eq", "skip"),), first_column=2,
                            missing_code="NA", mark_excluded=True, leading_star=True,
                            placement=Placement("transpose", skip_empty=True))
        frame = src.table(opt)
        self.assertEqual(frame.fillna(-1).values.tolist(), [[2.125, -1], [-1, 4.25]])
        self.assertEqual(frame.attrs["excluded"], [(0, 0), (1, 1)])
        self.assertEqual(list(frame), ["Column 1", "Column 2"])

    def test_skip_blank_preserves_source_headers_indices_and_zero(self):
        src = TextImport.parse("A;B\n0;0\n;\n;3\n", ".csv")
        frame = src.table(options("keep", skip_empty=True))
        self.assertEqual(list(frame), ["A", "B"])
        self.assertEqual(frame.fillna(-1).values.tolist(), [[0, 0], [-1, 3]])
        with self.assertRaises(ValueError):
            TextImport.parse("A;B\n;\n", ".csv").table(options("keep", skip_empty=True))

    def test_unstack_then_transpose_preserves_exclusions(self):
        from analisi.text_import import Placement
        src = TextImport.parse("X;G\n01;9\n*02;7\n03;9\n", ".csv")
        opt = ImportOptions(mark_excluded=True, leading_star=True, unstack=("X", "G"),
                            placement=Placement("transpose"))
        frame = src.table(opt)
        self.assertEqual(frame.shape, (3, 2))
        self.assertEqual(frame.iloc[2].tolist(), ["01", "03"])
        self.assertEqual(frame.attrs["excluded"], [(0, 0)])
        self.assertTrue(pd.isna(frame.iat[1, 0]))

    def test_bound_positions_with_no_header_use_the_same_columns_for_skip_and_output(self):
        from analisi.source_link import bind_placement
        from analisi.text_import import Placement
        src = TextImport.parse("0;ignored;11\n;kept out;\n7;;99\n", ".csv")
        for mode, expected in (("keep", [[0, 11], [7, 99]]), ("transpose", [[0, 7], [11, 99]])):
            opt = ImportOptions(header=False, skip_columns=1, placement=Placement(mode, skip_empty=True))
            bound = bind_placement(src, opt, src.plan(opt))
            self.assertEqual(bound.placement.inputs, (0, 2))
            self.assertEqual(src.table(bound).values.tolist(), expected)

    def test_wide_header_cancel_and_mixed_positional_name_collision(self):
        labels = [str(n) for n in range(10_000)]
        src = TextImport([labels, ["1"] * len(labels)], len(labels), ";")
        opt = options("transpose", inputs=("9999", 1))
        with self.assertRaises(ImportCancelled):
            src.plan(opt, cancel=lambda: True)
        self.assertEqual(src.plan(opt).source.columns, (9999, 1))
        with self.assertRaises(ValueError):
            src.plan(options("transpose", inputs=("1", 1)))

    def test_partial_blocks_match_a_stream_of_individual_values(self):
        for size in range(1, 40):
            values = [str(n) for n in range(size)]
            src = TextImport([["X"]] + [[v] for v in values], 1, ",")
            for width in (1, 2, 5):
                for height in (1, 3, 10):
                    opt = options("rows", width, height)
                    result = src.fields(opt, src.plan(opt))[0]
                    expected = [[] for _ in range(min(height, (size + width - 1) // width))]
                    for index, value in enumerate(values):
                        expected[(index // width) % height].append(value)
                    self.assertEqual(result, [r + [""] * (len(expected[0]) - len(r)) for r in expected])

    def test_no_rectangle_allocated_for_large_or_invalid_output(self):
        src = TextImport.parse("X\n" + "1\n" * 20000, ".csv")
        for opt in (options("transpose"), options("columns", 2), options("rows", 2, 3)):
            with self.assertRaises(ValueError):
                src.plan(opt)
        with self.assertRaises(ImportCancelled):
            src.plan(options("columns", 300, skip_empty=True), cancel=lambda: True)
        with self.assertRaises(ValueError):
            TextImport.parse("X\n", ".csv").plan(options("transpose"))
        for args in (("bad",), ("rows", True), ("rows", 513), ("columns", 1, 5),
                     ("rows", 0), ("rows", 3, -1), ("transpose", 1, 0, "yes")):
            with self.subTest(args=args), self.assertRaises(ValueError):
                options(*args)

    def test_arranged_groups_cannot_shift_silently_on_refresh(self):
        from analisi.source_link import bind_placement
        from analisi.text_import import Placement
        src = TextImport.parse("X,G\n3,-1\n4,0\n", ".csv")
        opt = ImportOptions(unstack=("X", "G"), placement=Placement("transpose"))
        bound = bind_placement(src, opt, src.plan(opt))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "data.csv"
            path.write_text("X,G\n3,-1\n4,0\n")
            project, title = link_file(path, key=None, options=bound)
            saved = path.with_suffix(".alab")
            project.save(saved)
            project.load(saved)
            path.write_text("G,X\n0,7\n-1,3\n")
            self.assertEqual(plan_for(project, title).frame.values.tolist(), [[3], [7]])
            path.write_text("G,X\n1,7\n0,3\n")
            with self.assertRaisesRegex(ValueError, "group"):
                plan_for(project, title)

    def test_link_round_trip_and_extra_columns(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "measure.csv"
            path.write_text("X,Y\n7,2\n8,1\n9,2\n")
            opt = options("columns", 3, inputs=("X", "Y"))
            project, title = link_file(path, key=None, options=opt)
            saved = path.with_suffix(".alab")
            project.save(saved)
            project = _project()
            project.load(saved)
            link = project.tables[title].source_link
            self.assertEqual(record_key(link), "source_link_placed")
            self.assertEqual(link.options, opt)
            path.write_text("Y,X\n2,7\n1,8\n2,10\n")
            plan = plan_for(project, title)
            self.assertFalse(plan.problems)
            self.assertEqual(plan.frame.values.tolist(), [[7, 1], [2, 10], [8, 2]])
            project.update_from_source(title, plan, replace_rows=True)
            self.assertEqual(project.tables[title].raw.iloc[1, 1], 10)
            project.undo()
            self.assertEqual(project.tables[title].raw.iloc[1, 1], 9)
            path.write_text("Y,X\n2,7\n1,8\n2,10\n2,11\n")
            self.assertTrue(plan_for(project, title).problems)
            path.write_text("X,X\n2,1\n")
            with self.assertRaises(ValueError):
                plan_for(project, title)
            for bad in ({"mode": "bad"}, {"mode": "rows", "count": -2}, {"mode": "transpose", "inputs": [True]},
                        {"mode": "columns", "inputs": ["A", "A"]}, [], None):
                record = link_record(link)
                record["options"]["placement"] = bad
                with self.assertRaises(ValueError):
                    read_link_record(record)
