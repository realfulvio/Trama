"""Angular starts, Euclidean dispersion and editable model selection."""
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd
from scipy.spatial.distance import cdist, pdist, squareform

from analisi import advanced, cluster_consensus, kmeans_geometry, kmeans_options as km
from analisi.field_error import FieldError
from analisi.stats import kmeans


class AngularKMeansTests(unittest.TestCase):
    def setUp(self):
        self.frame = pd.DataFrame([
            [7, 1, 3], [6, 2, 4], [1, 6, 2], [8, 5, 9],
            [2, 9, 1], [10, 4, 1], [4, 9, 4], [8, 13, 12],
        ], columns=["A", "B", "C"], dtype=float)

    def test_batch_and_sequential_distance_and_hartigan_transfer(self):
        settings = {"initial_rows": [0, 1], "distance": "correlation", "retain_initial": True}
        assignments = {
            "forgy-lloyd": [2, 2, 1, 2, 1, 2, 1, 1],
            "macqueen": [2, 2, 1, 2, 1, 2, 1, 1],
            "hartigan-wong": [1, 1, 1, 2, 1, 1, 1, 2],
        }
        for algorithm, labels in assignments.items():
            with self.subTest(algorithm=algorithm):
                fit = kmeans(self.frame, list(self.frame), 2, algorithm=algorithm, **settings)
                self.assertEqual(fit.labels.tolist(), labels)
                means = self.frame.groupby(labels).mean()
                np.testing.assert_allclose(fit.centers, means)
                np.testing.assert_array_equal(fit.initial_centers, self.frame.iloc[:2])
                residuals = self.frame.to_numpy() - means.loc[labels].to_numpy()
                self.assertAlmostEqual(fit.inertia, np.square(residuals).sum())
        first = kmeans(self.frame, list(self.frame), 2, algorithm="forgy-lloyd", max_iterations=1, **settings)
        np.testing.assert_array_equal(first.labels,
                                      cdist(self.frame, self.frame.iloc[:2], "correlation").argmin(axis=1) + 1)

    def test_selected_distance_defines_the_silhouette_for_all_observations(self):
        for metric in ("cosine", "correlation"):
            with self.subTest(metric=metric):
                result = advanced.kmeans_scan(self.frame, list(self.frame), max_k=3, min_k=2,
                                              criterion="manual", retain_fits=True, distance=metric)
                distances = squareform(pdist(self.frame, metric))
                for k, fit in result.report_fits.items():
                    expected = cluster_consensus.silhouette(distances, fit.labels)
                    self.assertAlmostEqual(result.metrics.at[k, "Silhouette"], expected)

    def test_undefined_direction_is_a_distance_field_error(self):
        for metric, row in (("cosine", [0., 0., 0.]), ("correlation", [4., 4., 4.])):
            with self.subTest(metric=metric):
                frame = self.frame.copy()
                frame.iloc[-1] = row
                with self.assertRaises(FieldError) as error:
                    kmeans(frame, list(frame), 2, distance=metric)
                self.assertEqual(error.exception.field, km.DISTANCE)

    def test_per_row_norm_does_not_overflow_or_underflow(self):
        observations = [[0., 1e-250, 0.], [1e240, 0., 0.]]
        centers = [[0., 1e200, 0.], [-1e-250, 0., 0.]]
        for metric in ("cosine", "correlation"):
            np.testing.assert_allclose(kmeans_geometry.assigned(observations, centers, metric), [0., 2.], atol=1e-15)

    @patch.dict("os.environ", {"TRAMA_PROCESSES": "1"})
    def test_gap_uses_squared_distances_between_points_in_the_selected_metric(self):
        def independent_dispersion(values, labels, metric):
            total = 0.
            for group in np.unique(labels):
                observations = values[labels == group]
                square = cdist(observations, observations, metric) ** 2
                total += square.sum() / (2 * len(observations))
            return total

        columns = list(self.frame)
        data = self.frame.to_numpy()
        for metric in ("cityblock", "cosine", "correlation"):
            with self.subTest(metric=metric):
                scan = advanced.kmeans_scan(self.frame, columns, min_k=2, max_k=2, criterion="gap",
                                            algorithm="lloyd", gap_replicates=5, seed=19,
                                            distance=metric, retain_fits=True)
                observed = independent_dispersion(data, scan.report_fits[2].labels, metric)
                self.assertAlmostEqual(scan.gap_dispersion.at[2], observed)
                self.assertFalse(np.isclose(observed, scan.metrics.at[2, "WSS"]))
                rng = np.random.default_rng(19)
                expected = []
                for _ in range(5):
                    simulated = rng.uniform(data.min(axis=0), data.max(axis=0), size=data.shape)
                    dummy = pd.DataFrame(simulated, columns=columns)
                    fit = kmeans(dummy, columns, 2, seed=19, distance=metric)
                    expected.append(np.log(independent_dispersion(simulated, fit.labels, metric)))
                self.assertAlmostEqual(scan.metrics.at[2, "Gap"], np.mean(expected) - np.log(observed))
                self.assertAlmostEqual(scan.metrics.at[2, "Gap SE"], np.std(expected) * np.sqrt(1 + 1 / 5))

    @patch.dict("os.environ", {"TRAMA_PROCESSES": "1"})
    def test_gap_uses_angular_coordinates_on_the_original_axes(self):
        frame = self.frame.assign(D=self.frame["A"] + 4)
        with patch.object(advanced, "_reference_inertias", wraps=advanced._reference_inertias) as calculate:
            result = advanced.kmeans_scan(frame, list(frame), min_k=2, max_k=2, criterion="gap",
                                          gap_replicates=5, algorithm="hartigan-wong", distance="cosine",
                                          gap_reference=km.GAP_PRINCIPAL_AXES)
        self.assertEqual(calculate.call_count, 5)
        for call in calculate.call_args_list:
            values, columns, _, _, fit_options, _ = call.args[0]
            self.assertEqual(columns, list(frame))
            self.assertEqual(fit_options["distance"], "cosine")
            np.testing.assert_allclose(values[:, -1] - values[:, 0], 4)
        self.assertTrue(np.isfinite(result.metrics.at[2, "Gap"]))
