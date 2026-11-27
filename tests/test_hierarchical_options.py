import unittest

import numpy as np
import pandas as pd

from analisi import hierarchical


class HierarchicalOptionsTests(unittest.TestCase):
    def test_legacy_group_count_and_sample_standardization(self):
        frame = pd.DataFrame({"x": [0, 0, 3, 3], "y": [0, 1, 0, 1]})
        raw = hierarchical(frame, ["x", "y"], 2)
        self.assertEqual(raw.labels.tolist(), [1, 1, 2, 2])
        np.testing.assert_allclose(raw.tree[:, 2], [1, 1, (3 + np.sqrt(10)) / 2])

        fit = hierarchical(frame, ["x", "y"], 2, True, "average", "euclidean")
        expected = [[-1, -1], [-1, 1], [1, -1], [1, 1]]
        np.testing.assert_allclose(fit.scaled, np.sqrt(.75) * np.asarray(expected))
        self.assertEqual(fit.labels.nunique(), 2)

        override = hierarchical(frame, ["x", "y"], 2, True, column_scale="none")
        np.testing.assert_array_equal(override.tree, raw.tree)

    def test_column_standardization_precedes_row_centering(self):
        frame = pd.DataFrame({"x": [0, 1, 2, np.nan], "y": [10, 30, 20, 1e9]},
                             index=["r0", "r1", "r2", "missing"])
        fit = hierarchical(frame, ["x", "y"], None, column_scale="standardize",
                           row_scale="center")
        self.assertIsNone(fit.labels)
        self.assertEqual(fit.scaled.index.tolist(), ["r0", "r1", "r2"])
        np.testing.assert_allclose(fit.scaled, [[0, 0], [-.5, .5], [.5, -.5]])
        np.testing.assert_allclose(fit.distances, np.sqrt(.5) * np.array([1, 1, 2]))

    def test_column_clustering_transposes_after_scaling(self):
        frame = pd.DataFrame({"x": [1, 3, 5], "y": [2, 6, 10], "z": [7, 3, 2]},
                             index=["a", "b", "c"])
        fit = hierarchical(frame, ["z", "x", "y"], 2, axis="columns", column_scale="center")
        pd.testing.assert_frame_equal(fit.data, frame[["z", "x", "y"]].astype(float).T)
        self.assertEqual(fit.scaled.index.tolist(), ["a", "b", "c"])
        self.assertEqual(fit.scaled.columns.tolist(), ["z", "x", "y"])
        np.testing.assert_allclose(fit.scaled, [[3, -2, -4], [-1, 0, 0], [-2, 2, 4]])
        np.testing.assert_allclose(fit.distances, [np.sqrt(42), np.sqrt(86), np.sqrt(8)])
        self.assertEqual(fit.labels.index.tolist(), ["z", "x", "y"])
        self.assertEqual(fit.labels.tolist(), [1, 2, 2])

    def test_cut_height_excludes_equal_merges_and_numbers_groups_by_input_order(self):
        frame = pd.DataFrame({"x": [30, 0, 31, 1]})
        exact = hierarchical(frame, ["x"], None, cut_height=1)
        self.assertEqual(exact.labels.tolist(), [1, 2, 3, 4])
        above = hierarchical(frame, ["x"], None, cut_height=np.nextafter(1., np.inf))
        self.assertEqual(above.labels.tolist(), [1, 2, 1, 2])

    def test_identical_rows_have_valid_zero_distances(self):
        frame = pd.DataFrame({"x": [1, 1, 1]})
        zero = hierarchical(frame, ["x"], None, cut_height=0)
        np.testing.assert_array_equal(zero.distances, [0, 0, 0])
        self.assertEqual(zero.labels.tolist(), [1, 2, 3])
        self.assertEqual(hierarchical(frame, ["x"], None, cut_height=.1).labels.tolist(), [1, 1, 1])

    def test_group_count_handles_an_inverted_centroid_merge(self):
        frame = pd.DataFrame({"x": [0, 2, 1], "y": [0, 0, 1.8]})
        fit = hierarchical(frame, ["x", "y"], 2, linkage="centroid")
        np.testing.assert_allclose(fit.tree[:, 2], [2, 1.8])
        self.assertEqual(fit.labels.tolist(), [1, 1, 2])

    def test_linear_linkages_keep_their_own_heights(self):
        frame = pd.DataFrame({"x": [0., 2., 7., 15.]})
        for method, heights in (("centroid-linear", [2., 5.5, 94 / 9]),
                                ("median-linear", [2., 5.5, 9.375]),
                                ("ward-linear", [2., 22 / 3, 47 / 3])):
            with self.subTest(method=method):
                fit = hierarchical(frame, ["x"], 2, linkage=method, metric="cityblock")
                np.testing.assert_array_equal(fit.tree[:, :2], [[0, 1], [2, 4], [3, 5]])
                np.testing.assert_allclose(fit.tree[:, 2], heights, rtol=2e-15, atol=0)
                self.assertEqual(fit.labels.tolist(), [1, 1, 1, 2])

    def test_linear_merge_ties_and_inverted_cuts(self):
        frame = pd.DataFrame({"x": [0, 1, 2], "y": [0, 1, 0]})
        options = {"linkage": "centroid-linear", "metric": "cityblock"}
        count = hierarchical(frame, list(frame), 2, **options)
        np.testing.assert_array_equal(count.tree, [[0, 1, 2., 2], [2, 3, 1.5, 3]])
        self.assertEqual(count.labels.tolist(), [1, 1, 2])
        exact = hierarchical(frame, list(frame), None, cut_height=2., **options)
        just_above = hierarchical(frame, list(frame), None, cut_height=np.nextafter(2., np.inf), **options)
        self.assertEqual(exact.labels.tolist(), [1, 2, 3])
        self.assertEqual(just_above.labels.tolist(), [1, 1, 1])

    def test_inclusive_height_cut_follows_merge_order_across_disjoint_branches(self):
        from analisi.hierarchical_linkage import MERGE_SEQUENCE_CUT

        frame = pd.DataFrame({"x": [0., 1., 2., 20., 21.75], "y": [0., 1., 0., 10., 10.]})
        options = {"linkage": "centroid-linear", "metric": "cityblock", "height_cut_rule": MERGE_SEQUENCE_CUT}
        exact = hierarchical(frame, list(frame), None, cut_height=1.5, **options)
        self.assertEqual(exact.labels.tolist(), [1, 1, 1, 2, 2])
        below = hierarchical(frame, list(frame), None, cut_height=np.nextafter(1.5, 0), **options)
        self.assertEqual(below.labels.tolist(), [1, 2, 3, 4, 5])
        duplicate = pd.DataFrame({"x": [0, 0, 10]})
        zero = hierarchical(duplicate, ["x"], None, cut_height=0., **options)
        self.assertEqual(zero.labels.tolist(), [1, 1, 2])

    def test_linear_equal_distances_follow_later_input_slot_first(self):
        frame = pd.DataFrame({"x": [0, 1, 0, 1, 0]})
        fit = hierarchical(frame, ["x"], 3, linkage="centroid-linear")
        np.testing.assert_array_equal(fit.tree[:3], [[0, 2, 0., 2], [1, 3, 0., 2], [4, 5, 0., 3]])
        self.assertEqual(fit.labels.tolist(), [1, 2, 1, 2, 3])

    def test_linear_ties_use_last_observation_of_each_cluster(self):
        triangle = np.array([[0, 0], [1, 1], [2, 0]])
        frame = pd.DataFrame(triangle[np.arange(7) % 3], columns=["x", "y"])
        fit = hierarchical(frame, list(frame), None, linkage="centroid-linear", metric="cityblock")
        np.testing.assert_array_equal(fit.tree[-2:], [[8, 9, 2., 4], [10, 11, 1.5, 7]])

    def test_linear_ward_does_not_overflow_before_a_finite_merge(self):
        frame = pd.DataFrame({"x": [0., 8.95e307, 8.95e307, 0.], "y": [0., 0., 1e307, 1e307]})
        fit = hierarchical(frame, list(frame), None, linkage="ward-linear", metric="cityblock")
        np.testing.assert_allclose(fit.tree[:, 2] / 1e308, [.1, .1, 1.79], rtol=2e-15, atol=0)

    def test_linear_hierarchy_can_cancel_during_merges(self):
        from analisi.monte_carlo import MonteCarloCancelled

        class CancelAfterFirstMerge:
            polls = 0

            def is_set(self):
                self.polls += 1
                return self.polls >= 3

        frame = pd.DataFrame({"x": [0., 2., 7., 15.]})
        with self.assertRaises(MonteCarloCancelled):
            hierarchical(frame, ["x"], 2, linkage="ward-linear", cancel=CancelAfterFirstMerge())

    def test_pearson_distance_matches_one_minus_correlation(self):
        frame = pd.DataFrame([[1, 2, 3], [2, 4, 6], [3, 2, 1]], columns=list("xyz"))
        fit = hierarchical(frame, list(frame), 2, metric="correlation", row_scale="standardize")
        np.testing.assert_allclose(fit.distances, [0, 2, 2], atol=1e-15)
        np.testing.assert_allclose(fit.scaled, [[-1, 0, 1], [-1, 0, 1], [1, 0, -1]])
        self.assertEqual(fit.labels.tolist(), [1, 1, 2])

    def test_undefined_distances_and_standardization_raise(self):
        frame = pd.DataFrame([[.1, .1, .1], [0, 0, 0], [1, 2, 3]], columns=list("xyz"))
        for options, message in (({"metric": "correlation"}, "constant"),
                                 ({"metric": "cosine"}, "zero"),
                                 ({"row_scale": "standardize"}, "constant"),
                                 ({"linkage": "ward", "metric": "correlation"}, "Euclidean")):
            with self.subTest(options=options), self.assertRaisesRegex(ValueError, message):
                hierarchical(frame, list(frame), 2, **options)

    def test_centered_constant_row_has_zero_cosine_norm(self):
        frame = pd.DataFrame([[.1, .1, .1], [1, 2, 3], [2, 3, 1]], columns=list("xyz"))
        with self.assertRaisesRegex(ValueError, "zero"):
            hierarchical(frame, list(frame), 2, metric="cosine", row_scale="center")

    def test_invalid_counts_heights_axes_and_scaling_raise(self):
        frame = pd.DataFrame({"x": [1, 2, 3], "y": [7, 8, 9]})
        for count, options in ((0, {}), (3, {"axis": "columns"}), (1.5, {}), (True, {}),
                               (None, {"cut_height": np.inf}), (None, {"cut_height": -.01}),
                               (2, {"cut_height": .1}), (2, {"axis": "both"}),
                               (2, {"column_scale": "range"})):
            with self.subTest(count=count, options=options), self.assertRaises(ValueError):
                hierarchical(frame, list(frame), count, **options)

    def test_finite_input_and_observation_bound_for_each_axis(self):
        frame = pd.DataFrame({"x": [1, np.inf, 3]})
        with self.assertRaisesRegex(ValueError, "infinite"):
            hierarchical(frame, ["x"], None)

        many = pd.DataFrame(np.arange(3001.))
        for data, axis in ((many, "rows"), (many.T, "columns")):
            with self.subTest(axis=axis), self.assertRaisesRegex(ValueError, "3000"):
                hierarchical(data, list(data), None, axis=axis)
