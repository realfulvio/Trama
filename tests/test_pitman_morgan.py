"""Pitman–Morgan paired variances: the packaged cases, the rank check, and the S–D graph."""
import json
import unittest
from pathlib import Path

import pandas as pd

from analisi.field_error import FieldError
from analisi.pitman_morgan import (
    SHOW_GRAPH, SUMMARY, X, X_GREATER, X_SMALLER, Y, clear_cache, pitman_morgan,
)

HERE = Path(__file__).parent / "data" / "pitman_morgan"


def _summary(frame, **options):
    saved = {X: "X", Y: "Y", SHOW_GRAPH: False}
    saved.update(options)
    return pitman_morgan(frame, saved).tables[SUMMARY]["Value"]


class PitmanMorganTest(unittest.TestCase):
    def setUp(self):
        clear_cache()

    def test_packaged_cases_match_the_reference(self):
        expected = json.loads((HERE / "atteso.json").read_text(encoding="utf-8"))
        for name, case in expected.items():
            with self.subTest(name=name):
                sheet = "coppie" if name == "scambio" else name
                frame = pd.read_csv(HERE / f"{sheet}.csv")
                options = {X: "Y", Y: "X"} if name == "scambio" else {}
                row = _summary(frame, **options)
                self.assertEqual((int(row["n"]), int(row["Discarded"]), int(row["df"])),
                                 (case["n"], case["scarti"], case["gdl"]))
                for source, key in (("Variance X", "vX"), ("Variance Y", "vY"), ("Ratio X/Y", "rapporto"),
                                    ("r", "r"), ("t", "t"), ("Two-sided p", "bilaterale"),
                                    ("Var X greater p", "maggiore"), ("Var X smaller p", "minore")):
                    if case[key] is None:
                        self.assertTrue(row[source] is None or pd.isna(row[source]), source)
                    else:
                        self.assertAlmostEqual(float(row[source]), case[key], delta=1e-12)

    def test_the_three_alternatives_share_one_result(self):
        frame = pd.read_csv(HERE / "coppie.csv")
        rows = [_summary(frame, Alternative=choice) for choice in ("Two-sided", X_GREATER, X_SMALLER)]
        for row in rows[1:]:
            self.assertAlmostEqual(float(row["t"]), float(rows[0]["t"]), delta=1e-12)
        self.assertAlmostEqual(float(rows[0]["p"]), float(rows[0]["Two-sided p"]))
        self.assertAlmostEqual(float(rows[1]["p"]), float(rows[1]["Var X greater p"]))
        self.assertAlmostEqual(float(rows[2]["p"]), float(rows[2]["Var X smaller p"]))

    def test_translation_and_a_common_scale_leave_t_unchanged(self):
        frame = pd.read_csv(HERE / "coppie.csv")
        original = float(_summary(frame)["t"])
        shifted = frame.copy()
        shifted["X"] = shifted["X"] + 1e12
        shifted["Y"] = shifted["Y"] - 1e10
        self.assertAlmostEqual(float(_summary(shifted)["t"]), original, delta=1e-8)
        scaled = frame.copy()
        scaled["X"] = scaled["X"] * 2500
        scaled["Y"] = scaled["Y"] * 2500
        row = _summary(scaled)
        self.assertAlmostEqual(float(row["t"]), original, delta=1e-10)
        self.assertAlmostEqual(float(row["Ratio X/Y"]), float(_summary(frame)["Ratio X/Y"]), delta=1e-12)

    def test_duplicate_labels_stay_paired_by_row(self):
        frame = pd.DataFrame({"ID": ["a", "a", "b"], "X": [1, 2, 4], "Y": [2, 5, 3]})
        result = pitman_morgan(frame, {X: "X", Y: "Y", "Row identifier": "ID", SHOW_GRAPH: False})
        self.assertEqual(list(result.tables["Pairs"]["Identity"]), ["a", "a", "b"])
        self.assertEqual(int(result.tables[SUMMARY]["Value"]["n"]), 3)

    def test_an_excluded_cell_drops_only_that_pair(self):
        frame = pd.read_csv(HERE / "coppie.csv")
        frame.attrs["excluded_cells"] = [(0, "X")]
        row = _summary(frame)
        self.assertEqual((int(row["n"]), int(row["Discarded"])), (7, 3))

    def test_text_infinity_and_a_short_sample_are_refused(self):
        with self.assertRaises(FieldError) as caught:
            pitman_morgan(pd.DataFrame({"X": ["1", "two", "3"], "Y": [1, 2, 3]}), {X: "X", Y: "Y", SHOW_GRAPH: False})
        self.assertIn("contains", str(caught.exception))
        with self.assertRaises(FieldError) as caught:
            pitman_morgan(pd.DataFrame({"X": [1.0, float("inf"), 3.0], "Y": [1.0, 2.0, 3.0]}),
                          {X: "X", Y: "Y", SHOW_GRAPH: False})
        self.assertIn("not finite", str(caught.exception))
        with self.assertRaises(FieldError):
            pitman_morgan(pd.DataFrame({"X": [1, 2], "Y": [3, 4]}), {X: "X", Y: "Y", SHOW_GRAPH: False})

    def test_a_constant_sum_has_no_line_and_no_tail(self):
        frame = pd.DataFrame({"X": [1, 2, 3, 4], "Y": [9, 8, 7, 6]})
        result = pitman_morgan(frame, {X: "X", Y: "Y", SHOW_GRAPH: True})
        row = result.tables[SUMMARY]["Value"]
        self.assertTrue(row["r"] is None or pd.isna(row["r"]))
        lines = [artist for artist in result.figure.axes[0].lines if artist.get_gid() == "pm-line"]
        self.assertEqual(lines, [])

    def test_opening_the_graph_does_not_fit_again(self):
        frame = pd.read_csv(HERE / "coppie.csv")
        pitman_morgan(frame, {X: "X", Y: "Y", SHOW_GRAPH: False})
        again = pitman_morgan(frame, {X: "X", Y: "Y", SHOW_GRAPH: True})
        from analisi.pitman_morgan import COUNTERS
        self.assertEqual(COUNTERS["fits"], 1)
        self.assertEqual(COUNTERS["hits"], 1)
        self.assertTrue(any(artist.get_gid() == "pm-line" for artist in again.figure.axes[0].lines))
        points = again.figure.axes[0].collections[0]
        self.assertEqual(points.get_gid(), "pm-pairs")
        self.assertEqual(int(points.get_offsets().shape[0]), 8)


if __name__ == "__main__":
    unittest.main()
