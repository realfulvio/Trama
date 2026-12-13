"""K-medoids (PAM) engine: the delivered oracle cases, ties, omitted rows, limits before allocation, the work budget,
cancellation and the result sheets. The oracle values in tests/data/kmedoids/atteso.json come from cluster::pam in R
and from the independent Python oracle of the package (oracolo.R, oracolo.py)."""
import contextlib
import io
import json
from pathlib import Path
import sys
import threading
import unittest
from unittest import mock

import numpy as np
import pandas as pd

from analisi import kmedoids as engine
from analisi.field_error import FieldError

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "kmedoids"
sys.path.insert(0, str(ROOT))
import kmedoids_adapter as adapter  # noqa: E402


def _frame(**columns):
    frame = pd.DataFrame(columns)
    frame.insert(0, "ID", [f"r{row + 1}" for row in range(len(frame))])
    return frame


def _options(k, distance=engine.EUCLIDEAN, variables=("X", "Y"), identifier="ID"):
    options = {engine.VARIABLES: list(variables), engine.K: k, engine.DISTANCE: distance}
    if identifier:
        options[engine.ID] = identifier
    return options


class OracleTests(unittest.TestCase):
    def test_euclidean_distances_keep_distinct_points_at_extreme_scales(self):
        points = np.array([[0., 1.], [1., 1.], [7., 2.], [9., 2.]])
        reference = engine.pam(points, 2, engine.EUCLIDEAN)
        for scale in (1e-200, 1e200):
            with self.subTest(scale=scale):
                fit = engine.pam(points * scale, 2, engine.EUCLIDEAN)
                np.testing.assert_array_equal(fit.medoids, reference.medoids)
                np.testing.assert_allclose(fit.nearest / scale, reference.nearest, rtol=1e-14)
                np.testing.assert_allclose(fit.silhouette, reference.silhouette, rtol=1e-14)
        mixed = np.array([[1e200, 1e-200], [1e200, 2e-200], [2e200, 0.]])
        self.assertEqual(engine.distance_matrix(mixed, engine.EUCLIDEAN)[0, 1], 1e-200)

    def test_out_of_range_distances_or_sums_never_publish_nonfinite_results(self):
        for distance in engine.DISTANCES:
            for extremes in ([-1e308, 0., 1e308], [0., 5e307, 7e307, 9e307]):
                with self.subTest(distance=distance, extremes=extremes):
                    with self.assertRaises(FieldError) as raised:
                        engine.run(_frame(X=extremes, Y=[0.] * len(extremes)), _options(2, distance))
                    self.assertEqual(raised.exception.field, engine.VARIABLES)

    def test_variable_names_cannot_overwrite_clusters_sizes_or_row_positions(self):
        names = ["Cluster", "Medoid", "Cluster (2)", "Source row", "Size", "Gruppo"]
        frame = _frame(**{name: np.arange(6.) + index + 10 for index, name in enumerate(names)})
        sheets, plan, fit = engine.run(frame, _options(2, variables=names))
        rows, medoids = sheets[engine.ASSIGNMENTS], sheets[engine.MEDOIDS]
        np.testing.assert_array_equal(rows["Cluster"], fit.labels + 1)
        np.testing.assert_array_equal(rows["Source row"], np.arange(1, 7))
        np.testing.assert_array_equal(medoids["Size"], np.bincount(fit.labels))
        np.testing.assert_array_equal(rows.iloc[:, len(engine.ASSIGNMENT_COLUMNS):], plan.values)
        np.testing.assert_array_equal(medoids.iloc[:, len(engine.MEDOID_COLUMNS):], plan.values[fit.medoids])
        for table in (rows, medoids):
            self.assertTrue(table.columns.is_unique)
            self.assertIn("Cluster (2)", table.columns)
            self.assertNotIn("Gruppo", table.columns)

    def test_delivered_cases_pass_the_verifier(self):
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
        limits = json.loads((DATA / "tolleranze.json").read_text(encoding="utf-8"))
        found = adapter.engine_result()
        sys.path.insert(0, str(DATA))
        try:
            import verifica
        finally:
            sys.path.remove(str(DATA))
        verifica.compare(expected, found, "$", **limits)
        self.assertEqual(found["swap_euclidean"]["medoids"], ["r1", "r2", "r7"])
        self.assertEqual(found["swap_manhattan"]["objective"], 68.0)
        self.assertAlmostEqual(found["swap_euclidean"]["objective"], 56.11480417853184, delta=1e-12)

    def test_verifier_command_line(self):
        directory = Path(__import__("tempfile").mkdtemp())
        path = directory / "risultato.json"
        path.write_text(json.dumps(adapter.engine_result()), encoding="utf-8")
        sys.path.insert(0, str(DATA))
        try:
            import verifica
            printed = io.StringIO()
            with contextlib.redirect_stdout(printed), mock.patch.object(sys, "argv", ["verifica.py", str(path)]):
                verifica.main()
        finally:
            sys.path.remove(str(DATA))
        self.assertEqual(printed.getvalue().strip(), "PASS")

    def test_random_cases_agree_with_the_exhaustive_oracle(self):
        """The package oracle tries every candidate of every BUILD and SWAP step: small integer grids make ties."""
        import tempfile
        sys.path.insert(0, str(DATA))
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                import oracolo
        finally:
            sys.path.remove(str(DATA))
        rng = np.random.default_rng(20261212)
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(oracolo, "folder", Path(folder)):
            for case in range(40):
                rows = int(rng.integers(7, 15))
                frame = pd.DataFrame({"ID": [f"p{row}" for row in range(rows)],
                                      "X": rng.integers(0, 5, rows).astype(float),
                                      "Y": rng.integers(0, 4, rows).astype(float)})
                distinct = len(frame[["X", "Y"]].drop_duplicates())
                k = int(rng.integers(2, min(4, distinct - 1) + 1))
                distance = (engine.EUCLIDEAN, engine.MANHATTAN)[case % 2]
                frame.to_csv(Path(folder) / "caso.csv", index=False)
                expected = oracolo.reference("caso.csv", k, distance.lower())
                found = adapter.from_sheets(engine.run(frame.astype({"ID": str}), adapter.options(k, distance))[0])
                with self.subTest(case=case, rows=rows, k=k, distance=distance):
                    self.assertEqual(found["medoids"], expected["medoids"])
                    self.assertEqual(found["assignment"], expected["assignment"])
                    np.testing.assert_allclose(found["trace"], expected["trace"], rtol=1e-12, atol=1e-12)
                    np.testing.assert_allclose([found["silhouette"][key] for key in expected["silhouette"]],
                                               list(expected["silhouette"].values()), rtol=1e-12, atol=1e-12)

    def test_trace_starts_with_build_then_decreasing_swaps(self):
        sheets = engine.run(adapter.frame("swap.csv"), adapter.options(3, engine.MANHATTAN))[0]
        trace = sheets[engine.TRACE]
        self.assertEqual(trace["Phase"].tolist()[:3], [engine.BUILD] * 3)
        self.assertTrue(set(trace["Phase"].tolist()[3:]) <= {engine.SWAP})
        swaps = trace[trace["Phase"] == engine.SWAP]
        self.assertTrue((swaps["Improvement"].astype(float) > 0).all())
        sums = trace["Sum of distances to medoids"].astype(float).tolist()
        self.assertEqual(sums, sorted(sums, reverse=True))
        summary = sheets[engine.SUMMARY].iloc[0]
        self.assertEqual(int(summary["Swaps"]), len(swaps))
        self.assertEqual(summary["Status"], engine.LOCAL)


class TieTests(unittest.TestCase):
    def test_equal_rows_choose_the_earlier_position(self):
        frame = adapter.frame("parita.csv")
        sheets = engine.run(frame, adapter.options(2, engine.MANHATTAN))[0]
        self.assertEqual(sheets[engine.MEDOIDS]["Row identifier"].tolist(), ["r1", "r4"])
        swapped = frame.iloc[[1, 0, 2, 4, 3, 5, 6]].reset_index(drop=True)
        sheets = engine.run(swapped, adapter.options(2, engine.MANHATTAN))[0]
        self.assertEqual(sheets[engine.MEDOIDS]["Row identifier"].tolist(), ["r2", "r5"])

    def test_equidistant_row_joins_the_earlier_medoid(self):
        frame = _frame(X=[0., 0., 0., 10., 10., 10., 5.], Y=[0.] * 7)
        sheets = engine.run(frame, _options(2))[0]
        assignments = sheets[engine.ASSIGNMENTS]
        self.assertEqual(sheets[engine.MEDOIDS]["Row identifier"].tolist(), ["r1", "r4"])
        self.assertEqual(assignments["Medoid identifier"].iloc[6], "r1")
        flipped = _frame(X=[10., 10., 10., 0., 0., 0., 5.], Y=[0.] * 7)
        assignments = engine.run(flipped, _options(2))[0][engine.ASSIGNMENTS]
        self.assertEqual(assignments["Medoid identifier"].iloc[6], "r1")
        self.assertEqual(assignments["Cluster"].iloc[6], 1)

    def test_clusters_follow_the_final_medoids(self):
        frame = _frame(X=[9., 0., 9.1, 0.1, 9.2], Y=[0.] * 5)
        sheets = engine.run(frame, _options(2))[0]
        medoids = sheets[engine.MEDOIDS]
        self.assertEqual(medoids["Cluster"].tolist(), [1, 2])
        self.assertEqual(medoids["Source row"].tolist(), sorted(medoids["Source row"].tolist()))

    def test_single_row_cluster_has_silhouette_zero(self):
        frame = _frame(X=[0., 0.2, 0.4, 5., 5.2, 100.], Y=[0.] * 6)
        sheets = engine.run(frame, _options(3))[0]
        rows = sheets[engine.SILHOUETTE]
        single = rows[rows["Row identifier"] == "r6"].iloc[0]
        self.assertEqual(float(single["Silhouette"]), 0.0)
        self.assertTrue(pd.isna(single["Mean distance within cluster (a)"]))


class DataTests(unittest.TestCase):
    def test_omitted_rows_and_reasons(self):
        frame = _frame(X=[0., 1., np.nan, 3., np.inf, 5., 6., 7.], Y=[0., 1., 2., "x", 4., 5., 6., 7.])
        frame["Y"] = frame["Y"].astype(object)
        sheets = engine.run(frame, _options(2))[0]
        omitted = sheets[engine.OMITTED_SHEET]
        self.assertEqual(omitted["Row identifier"].tolist(), ["r3", "r4", "r5"])
        self.assertEqual(omitted["Source row"].tolist(), [3, 4, 5])
        self.assertTrue(all(reason for reason in omitted["Reason"]))
        summary = sheets[engine.SUMMARY].iloc[0]
        self.assertEqual((int(summary["N"]), int(summary["Omitted rows"])), (5, 3))

    def test_identifier_is_only_a_caption(self):
        frame = _frame(X=[0., 0.1, 9., 9.1], Y=[0.] * 4)
        frame["ID"] = ["a", "a", "b", "b"]
        sheets = engine.run(frame, _options(2))[0]
        self.assertEqual(sheets[engine.ASSIGNMENTS]["Source row"].tolist(), [1, 2, 3, 4])
        without = engine.run(frame, _options(2, identifier=None))[0]
        pd.testing.assert_series_equal(sheets[engine.ASSIGNMENTS]["Distance to medoid"],
                                       without[engine.ASSIGNMENTS]["Distance to medoid"])

    def test_sum_and_mean_distance_are_labelled_apart(self):
        sheets = engine.run(adapter.frame("swap.csv"), adapter.options(3, engine.MANHATTAN))[0]
        medoids = sheets[engine.MEDOIDS]
        np.testing.assert_allclose(medoids["Mean distance to medoid"] * medoids["Size"],
                                   medoids["Sum of distances to medoids"], rtol=1e-15)
        self.assertEqual(float(medoids["Sum of distances to medoids"].sum()), 68.0)


class RefusalTests(unittest.TestCase):
    def check(self, frame, options, field):
        with mock.patch.object(engine, "distance_matrix", side_effect=AssertionError("allocated")), \
                mock.patch.object(engine, "cdist", side_effect=AssertionError("cdist")):
            with self.assertRaises(FieldError) as raised:
                engine.check_options(frame, options)
        self.assertEqual(raised.exception.field, field)
        return str(raised.exception)

    def test_k_is_checked(self):
        frame = adapter.frame("swap.csv")
        for k in (1, 2.5, "3", True, 0):
            self.check(frame, adapter.options(k, engine.EUCLIDEAN), engine.K)
        self.assertIn("9", self.check(frame, adapter.options(9, engine.EUCLIDEAN), engine.K))

    def test_k_against_distinct_points(self):
        frame = _frame(X=[0., 0., 0., 1., 1.], Y=[0.] * 5)
        message = self.check(frame, _options(3), engine.K)
        self.assertIn("2", message)

    def test_columns(self):
        frame = adapter.frame("swap.csv")
        self.check(frame, {**adapter.options(2, engine.EUCLIDEAN), engine.VARIABLES: ["X"]}, engine.VARIABLES)
        self.check(frame, {**adapter.options(2, engine.EUCLIDEAN), engine.VARIABLES: ["X", "X"]}, engine.VARIABLES)
        self.check(frame, {**adapter.options(2, engine.EUCLIDEAN), engine.VARIABLES: ["X", "Z"]}, engine.VARIABLES)
        self.check(frame, {**adapter.options(2, engine.EUCLIDEAN), engine.DISTANCE: "Cosine"}, engine.DISTANCE)

    def test_rows_beyond_the_limit_are_refused_before_allocation(self):
        rows = engine.MAX_ROWS + 1
        frame = pd.DataFrame({"X": np.arange(rows, dtype=float), "Y": np.zeros(rows)})
        with mock.patch.object(np, "unique", side_effect=AssertionError("distinct points counted")):
            message = self.check(frame, _options(3, identifier=None), engine.VARIABLES)
        self.assertIn(f"{rows:,}", message)
        self.assertIn(f"{rows * rows * 8:,}", message)

    def test_largest_supported_size_is_accepted(self):
        rows = engine.MAX_ROWS
        frame = pd.DataFrame({"X": np.arange(rows, dtype=float), "Y": np.zeros(rows)})
        plan = engine.check_options(frame, _options(3, identifier=None))
        self.assertEqual(plan.n, rows)

    def test_initial_work_check(self):
        with mock.patch.object(engine, "WORK_LIMIT", 100):
            with self.assertRaises(FieldError) as raised:
                engine.check_budget(10, 2, 3)
        self.assertEqual(raised.exception.field, engine.K)


class BudgetAndCancelTests(unittest.TestCase):
    def values(self, rows=400, seed=3):
        rng = np.random.default_rng(seed)
        return rng.normal(size=(rows, 6))

    def test_swap_stops_with_an_error_beyond_the_budget(self):
        values = self.values()
        n, k = len(values), 8
        limit = engine.build_work(n, k) + engine.pass_work(n, k)  # BUILD and one pass, not two
        with mock.patch.object(engine, "WORK_LIMIT", limit):
            with self.assertRaises(FieldError) as raised:
                engine.pam(values, k, engine.EUCLIDEAN)
        self.assertEqual(raised.exception.field, engine.K)
        self.assertIn(f"{limit:,}", str(raised.exception))

    def test_cancel_during_swap(self):
        values = self.values()
        cancel = threading.Event()
        seen = []

        def note(phase, step, objective, improvement):
            seen.append(phase)
            if phase == engine.SWAP:
                cancel.set()

        with self.assertRaises(engine.KMedoidsCancelled):
            engine.pam(values, 8, engine.EUCLIDEAN, cancel=cancel, note=note)
        self.assertIn(engine.SWAP, seen)

    def test_cancel_during_matrix(self):
        cancel = threading.Event()
        before = dict(engine.COUNTERS)

        def progress(done, total):
            cancel.set()

        with mock.patch.object(engine, "BLOCK_CELLS", 400 * 10):
            with self.assertRaises(engine.KMedoidsCancelled):
                engine.pam(self.values(), 4, engine.EUCLIDEAN, cancel=cancel, progress=progress)
        self.assertEqual(engine.COUNTERS["fits"], before["fits"])

    def test_late_cancel_publishes_nothing(self):
        cancel = threading.Event()

        def progress(done, total):
            if done == total:
                cancel.set()

        with self.assertRaises(engine.KMedoidsCancelled):
            engine.run(adapter.frame("swap.csv"), adapter.options(3, engine.EUCLIDEAN), cancel=cancel,
                       progress=progress)

    def test_blocked_matrix_equals_the_whole_matrix(self):
        values = self.values(rows=97)
        whole = engine.distance_matrix(values, engine.MANHATTAN)
        with mock.patch.object(engine, "BLOCK_CELLS", 97 * 5):
            blocked = engine.distance_matrix(values, engine.MANHATTAN)
        np.testing.assert_array_equal(whole, blocked)

    def test_blocked_swap_equals_the_whole_swap(self):
        values = self.values(rows=150, seed=11)
        whole = engine.pam(values, 5, engine.EUCLIDEAN)
        with mock.patch.object(engine, "BLOCK_CELLS", 150 * 7):
            blocked = engine.pam(values, 5, engine.EUCLIDEAN)
        self.assertEqual(whole.medoids.tolist(), blocked.medoids.tolist())
        self.assertEqual(whole.objective, blocked.objective)
        np.testing.assert_allclose(whole.silhouette, blocked.silhouette, rtol=1e-13, atol=1e-15)

    def test_counters(self):
        before = dict(engine.COUNTERS)
        engine.run(adapter.frame("swap.csv"), adapter.options(3, engine.EUCLIDEAN))
        self.assertEqual(engine.COUNTERS["fits"] - before["fits"], 1)
        self.assertEqual(engine.COUNTERS["matrices"] - before["matrices"], 1)


class SheetTests(unittest.TestCase):
    def test_sheets_and_source_rows(self):
        sheets = engine.run(adapter.frame("parita.csv"), adapter.options(2, engine.MANHATTAN))[0]
        self.assertEqual(list(sheets), list(engine.SHEETS))
        # a frame that does not come from a worksheet has no row identities to open
        self.assertIsNone(getattr(sheets[engine.ASSIGNMENTS].attrs.get(engine.SOURCE_ATTR), "value", None))
        without = engine.run(adapter.frame("swap.csv"), adapter.options(3, engine.EUCLIDEAN))[0]
        self.assertNotIn(engine.OMITTED_SHEET, without)

    def test_linked_requests(self):
        self.assertEqual(engine.linked_requests({}), (False, False))  # one-shot: only an explicit request
        self.assertEqual(engine.linked_requests({engine.ASSIGNMENT_GRAPH: False, engine.SILHOUETTE_GRAPH: True}),
                         (False, True))


if __name__ == "__main__":
    unittest.main()
