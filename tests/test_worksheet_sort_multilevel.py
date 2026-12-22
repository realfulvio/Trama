"""Unit and project integration tests for multi-level stable worksheet row sorting."""
from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

import numpy as np
import pandas as pd

from analisi import point_style as ps
from analisi.i18n import set_language
from analisi.presentation import graph_series
from analisi.worksheet_row_identity import current_spans, row_of
from analisi.worksheet_sort import (
    ASCENDING,
    DESCENDING,
    MAX_SORT_LEVELS,
    RowSortPlan,
    SortLevel,
    plan_row_sort,
    remap_selection_ranges_after_sort,
    sortable_columns,
    validate_row_sort_plan,
)
from analisi.worksheet_titles import WorksheetTitles
from trama_qt.project import Project, compute


def _righe_frame() -> pd.DataFrame:
    return pd.DataFrame({
        "id": pd.Series(
            ["R01", "R02", "R03", "R04", "R05", "R06", "R07", "R08", "R09", "R10", "R11", "R12"],
            dtype="string",
        ),
        "lotto": pd.Series(
            ["B", "A", "a", "A", "C", "A", "B", "b", pd.NA, "B", "C", "A"],
            dtype="string",
        ),
        "dose": pd.Series(
            [10.0, 2.0, 10.0, 10.0, np.nan, 10.0, 2.0, np.nan, 20.0, 10.0, 3.0, np.nan],
            dtype="float64",
        ),
        "tempo": pd.Series(
            [3.0, 2.0, 2.0, 1.0, 2.0, 1.0, 2.0, 3.0, 0.0, np.nan, 1.0, 0.0],
            dtype="float64",
        ),
        "misura": pd.Series(
            [1.123456789012345, 4.2, 4.3, 4.4, 4.5, 4.6, 4.7, 4.8, 4.9, 5.0, 5.1, 5.2],
            dtype="float64",
        ),
    })


class MultiLevelSortEngineTests(unittest.TestCase):
    def tearDown(self):
        set_language("en")

    def _project_with_righe(self) -> tuple[Project, str]:
        project = Project()
        title, = project.add_tables({"righe": _righe_frame()})
        return project, title

    def test_three_protocol_permutations_and_stability(self):
        project, title = self._project_with_righe()
        ds = project.tables[title]

        p1 = plan_row_sort(ds, [("dose", DESCENDING)])
        self.assertEqual(
            ds.raw.iloc[p1.order]["id"].tolist(),
            ["R09", "R01", "R03", "R04", "R06", "R10", "R11", "R02", "R07", "R05", "R08", "R12"],
        )
        self.assertEqual(len(p1.levels), 1)
        self.assertTrue(p1.changed)
        self.assertGreater(p1.moved_rows, 0)

        p2 = plan_row_sort(ds, [("dose", DESCENDING), ("lotto", DESCENDING)])
        self.assertEqual(
            ds.raw.iloc[p2.order]["id"].tolist(),
            ["R09", "R01", "R10", "R03", "R04", "R06", "R11", "R07", "R02", "R05", "R08", "R12"],
        )
        self.assertEqual(len(p2.levels), 2)

        p3 = plan_row_sort(ds, [("lotto", ASCENDING), ("dose", DESCENDING), ("tempo", ASCENDING)])
        self.assertEqual(
            ds.raw.iloc[p3.order]["id"].tolist(),
            ["R04", "R06", "R03", "R02", "R12", "R01", "R10", "R07", "R08", "R11", "R05", "R09"],
        )
        self.assertEqual(len(p3.levels), 3)
        self.assertEqual(
            [lvl.key_name for lvl in p3.levels],
            ["lotto", "dose", "tempo"],
        )
        self.assertEqual(
            [lvl.direction for lvl in p3.levels],
            [ASCENDING, DESCENDING, ASCENDING],
        )

    def test_five_levels_duplicates_limits_and_visible_heading_changes(self):
        project = Project()
        frame = pd.DataFrame({
            "k1": ["A", "A", "A", "A", "A", "A"],
            "k2": [1, 1, 1, 1, 1, 1],
            "k3": ["x", "x", "y", "x", "x", "x"],
            "k4": [10, 20, 10, 20, 20, 20],
            "k5": [2, 1, 1, 2, 1, np.nan],
            "k6": ["a", "b", "c", "d", "e", "f"],
        })
        title, = project.add_tables({"cinque": frame})
        ds = project.tables[title]
        self.assertEqual(MAX_SORT_LEVELS, 5)

        plan = plan_row_sort(
            ds,
            [("k1", ASCENDING), ("k2", DESCENDING), ("k3", ASCENDING), ("k4", DESCENDING), ("k5", ASCENDING)],
        )
        # k3='x' before 'y'; within k3='x': k4=20 before k4=10; within k4=20: k5=1 (b, e), k5=2 (d), k5=NaN (f).
        self.assertEqual(ds.raw.iloc[plan.order]["k6"].tolist(), ["b", "e", "d", "f", "a", "c"])

        # More than 5 levels rejected.
        with self.assertRaises(ValueError):
            plan_row_sort(ds, [(f"k{i}", ASCENDING) for i in range(1, 7)])

        # Empty levels rejected.
        with self.assertRaises(ValueError):
            plan_row_sort(ds, [])

        # Duplicate physical key rejected even if specified by index vs name or custom visible headings.
        ds.worksheet_titles = WorksheetTitles(columns={"base:1": "Stesso titolo", "base:2": "Stesso titolo"})
        # Two distinct physical columns with identical visible heading are allowed.
        ok_plan = plan_row_sort(ds, [("k1", ASCENDING), ("k2", DESCENDING)])
        self.assertEqual(len(ok_plan.levels), 2)
        # Same physical column twice is rejected.
        with self.assertRaises(ValueError):
            plan_row_sort(ds, [("k1", ASCENDING), (0, DESCENDING)])
        with self.assertRaises(ValueError):
            plan_row_sort(ds, [("k2", ASCENDING), ("k2", DESCENDING)])

    def test_calculated_column_rejected_in_any_level_and_plan_revalidation(self):
        project, title = self._project_with_righe()
        ds = project.tables[title]
        project.set_formula(title, "doppio", "=dose * 2")

        with self.assertRaises(ValueError):
            plan_row_sort(ds, [("doppio", ASCENDING)])
        with self.assertRaises(ValueError):
            plan_row_sort(ds, [("lotto", ASCENDING), ("doppio", DESCENDING)])
        with self.assertRaises(ValueError):
            plan_row_sort(ds, [("lotto", ASCENDING), ("dose", DESCENDING), ("doppio", ASCENDING)])

        # Tampered plan with calculated column in level 2 must fail revalidation in project.sort_rows.
        valid = plan_row_sort(ds, [("lotto", ASCENDING), ("dose", DESCENDING)])
        bad_levels = (
            valid.levels[0],
            SortLevel("doppio", 5, 5, DESCENDING, "formula:doppio"),
        )
        tampered_calc = RowSortPlan(
            key_name=valid.key_name,
            raw_column=valid.raw_column,
            display_column=valid.display_column,
            direction=valid.direction,
            row_count=valid.row_count,
            order=valid.order.copy(),
            inverse=valid.inverse.copy(),
            changed=valid.changed,
            levels=bad_levels,
            moved_rows=valid.moved_rows,
        )
        with self.assertRaises(ValueError):
            validate_row_sort_plan(ds, tampered_calc)
        with self.assertRaises(ValueError):
            project.sort_rows(title, plan=tampered_calc)

        # Tampered inverse that does not match order must be rejected.
        bad_inverse = RowSortPlan(
            key_name=valid.key_name,
            raw_column=valid.raw_column,
            display_column=valid.display_column,
            direction=valid.direction,
            row_count=valid.row_count,
            order=valid.order.copy(),
            inverse=np.arange(valid.row_count, dtype=np.intp),
            changed=valid.changed,
            levels=valid.levels,
            moved_rows=valid.moved_rows,
        )
        with self.assertRaises(ValueError):
            validate_row_sort_plan(ds, bad_inverse)
        with self.assertRaises(ValueError):
            project.sort_rows(title, plan=bad_inverse)

    def test_unicode_canonical_large_integers_nan_and_no_text_to_number_coercion(self):
        project = Project()
        big_a = 2**53 + 1
        big_b = 2**53 + 2
        big_c = 2**53
        frame = pd.DataFrame({
            "etichetta": pd.Series(["e\u0301lan", "Élan", "e\u0301lan", "alpha", None], dtype="string"),
            "grande_int": pd.Series([big_b, big_a, big_c, pd.NA, big_a], dtype="Int64"),
            "grande_obj": pd.Series([big_b, big_a, None, big_c, big_a], dtype=object),
            "codice_testo": pd.Series(["10", "2", "10", "1", ""], dtype="string"),
            "id": ["R1", "R2", "R3", "R4", "R5"],
        })
        title, = project.add_tables({"casi": frame})
        ds = project.tables[title]

        # Canonical NFC/NFD equal strings tie-break by large 64-bit integer without float64 rounding!
        plan = plan_row_sort(ds, [("etichetta", ASCENDING), ("grande_int", ASCENDING)])
        self.assertEqual(ds.raw.iloc[plan.order]["id"].tolist(), ["R4", "R3", "R2", "R1", "R5"])

        # Object column with large integers + None also preserves exact integer order.
        plan_obj = plan_row_sort(ds, [("grande_obj", ASCENDING)])
        self.assertEqual(ds.raw.iloc[plan_obj.order]["id"].tolist(), ["R4", "R2", "R5", "R1", "R3"])

        # Text column containing digits sorts lexicographically ("1" < "10" < "2"), NEVER coerced to number.
        plan_txt = plan_row_sort(ds, [("codice_testo", ASCENDING)])
        self.assertEqual(ds.raw.iloc[plan_txt.order]["id"].tolist(), ["R4", "R1", "R3", "R2", "R5"])

    def test_project_multilevel_atomic_undo_redo_noop_stale_and_graph_point_style(self):
        with tempfile.TemporaryDirectory() as tmp:
            project, title = self._project_with_righe()
            ds = project.tables[title]

            # Add an XY series graph and attach an individual point style to R04 (0-based row 3, 1-based row 4).
            run = project.candidate(title, "XY series", {"X": "tempo", "Y columns": ["misura"]})
            project.add_result(run, compute(run, ds.frame(mask_excluded=True)))
            series = graph_series(run.result.figure.axes[0])[0]
            pmap = ps.point_map(series.artist)
            r04_vertex = int(np.flatnonzero(pmap.rows == 4)[0])
            rec = {
                "series": series.key,
                "source": ps.source_record(pmap, r04_vertex),
                "color": "#c63535",
                "marker": "s",
                "marker_size": 9,
            }
            style = dict(run.style or {})
            style[ps.POINTS] = [rec]
            project.apply_format(run, style)

            # Exclude and style R06 (row index 5, col 4 = "misura") before sorting.
            ds.excluded.add((5, 4))
            ds.cell_backgrounds[(5, "misura")] = "#d4e4f6"
            ds.row_heights[5] = 36

            # Build stale plan BEFORE editing dose.
            stale_rev = project.revision
            stale_plan = plan_row_sort(
                ds,
                [("lotto", ASCENDING), ("dose", DESCENDING), ("tempo", ASCENDING)],
                source_revision=stale_rev,
            )
            project.edit_cell(title, 0, 2, "99")
            with self.assertRaises(ValueError):
                project.sort_rows(title, plan=stale_plan)
            project.undo()

            # Apply 3-level sort atomically.
            rev_before = project.revision
            hist_before = project.history.position
            affected = project.sort_rows(
                title,
                [("lotto", ASCENDING), ("dose", DESCENDING), ("tempo", ASCENDING)],
            )
            self.assertEqual(affected, [run])
            self.assertEqual(project.history.position, hist_before + 1)
            self.assertEqual(
                ds.raw["id"].tolist(),
                ["R04", "R06", "R03", "R02", "R12", "R01", "R10", "R07", "R08", "R11", "R05", "R09"],
            )
            # R06 moved from index 5 to index 1, keeping exclusion, background, height, and stored value.
            self.assertIn((1, 4), ds.excluded)
            self.assertEqual(ds.cell_backgrounds.get((1, "misura")), "#d4e4f6")
            self.assertEqual(ds.row_heights.get(1), 36)
            self.assertEqual(float(ds.raw.loc[1, "misura"]), 4.6)

            # Recalculate graph: R04 moved from 1-based row 4 -> 1-based row 1; point style MUST resolve to R04 only!
            run.result = compute(run, ds.frame(mask_excluded=True))
            new_series = graph_series(run.result.figure.axes[0])[0]
            new_pmap = ps.point_map(new_series.artist)
            status = ps.resolve(rec["source"], new_pmap)
            self.assertTrue(status.ok)
            self.assertEqual(int(new_pmap.rows[status.index]), 1)
            self.assertEqual(ds.raw.iloc[int(new_pmap.rows[status.index]) - 1]["id"], "R04")
            self.assertEqual(row_of(current_spans(ds.raw), "base:4"), 1)

            # Repeating the same 3-level sort is a true no-op.
            rev_after = project.revision
            hist_after = project.history.position
            project.dirty = False
            self.assertIsNone(
                project.sort_rows(title, [("lotto", ASCENDING), ("dose", DESCENDING), ("tempo", ASCENDING)])
            )
            self.assertEqual(project.revision, rev_after)
            self.assertEqual(project.history.position, hist_after)
            self.assertFalse(project.dirty)

            # Single atomic Undo restores original order and R06 metadata.
            project.undo()
            self.assertEqual(ds.raw["id"].tolist(), [f"R{i:02d}" for i in range(1, 13)])
            self.assertIn((5, 4), ds.excluded)
            self.assertEqual(ds.row_heights.get(5), 36)

            # Redo + save + reopen preserves order and row identity.
            project.undo(redo=True)
            out_path = Path(tmp) / "multi.alab"
            project.save(out_path)
            reopened = Project()
            reopened.load(out_path)
            rds = reopened.tables[title]
            self.assertEqual(
                rds.raw["id"].tolist(),
                ["R04", "R06", "R03", "R02", "R12", "R01", "R10", "R07", "R08", "R11", "R05", "R09"],
            )
            self.assertIn((1, 4), rds.excluded)
            self.assertEqual(row_of(current_spans(rds.raw), "base:6"), 2)

    def test_discontiguous_selection_remapping(self):
        # Permutation: old [0, 1, 2, 3, 4] -> new positions [3, 0, 4, 1, 2]
        order = np.array([1, 3, 4, 0, 2], dtype=np.intp)
        inv = np.empty(5, dtype=np.intp)
        inv[order] = np.arange(5, dtype=np.intp)
        # Discontiguous ranges: row 0 col 4 and row 2 col 4 -> move to rows 3 and 4 (adjacent!)
        ranges, cur_r, cur_c = remap_selection_ranges_after_sort(inv, 5, [(0, 4, 0, 4), (2, 4, 2, 4)], 2, 4)
        self.assertEqual(ranges, [(3, 4, 4, 4)])
        self.assertEqual((cur_r, cur_c), (4, 4))
        # Discontiguous ranges staying disjoint: row 1 (to 0) and row 2 (to 4) -> stay two ranges, never select 1..3!
        ranges2, cur_r2, cur_c2 = remap_selection_ranges_after_sort(inv, 5, [(1, 2, 1, 2), (2, 2, 2, 2)], 1, 2)
        self.assertEqual(ranges2, [(0, 2, 0, 2), (4, 2, 4, 2)])
        self.assertEqual((cur_r2, cur_c2), (0, 2))


if __name__ == "__main__":
    unittest.main()
