"""Spatial median as the PERMDISP centre.

``tests/data/pcoa/mediana`` is the package oracle: Euclidean distances in the original plane, the small-sample
correction, the blocked enumeration, and the Lingoes distances. ``verifica.py`` checks the engine and the same
numbers read from the window. A recipe without the new key stays on the centroid.
"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

import numpy as np
import pandas as pd

from analisi import pcoa
from analisi import pcoa_labels as labels
from analisi import pcoa_plot as plot
from analisi.data import Dataset, load_workspace, save_project
from analisi.i18n import set_language

ROOT = Path(__file__).resolve().parent
CONTRACT = ROOT / "data" / "pcoa" / "mediana"
sys.path.insert(0, str(ROOT))
from pcoa_adapter import median_contract  # noqa: E402


def _frame(name):
    return pd.read_csv(CONTRACT / name)


def _euclidean(**extra):
    options = {pcoa.VARIABLES: ["X", "Y"], pcoa.GROUP: "Gruppo", pcoa.ID: "ID", pcoa.DISTANCE: pcoa.EUCLIDEAN,
               pcoa.TEST: True, pcoa.CENTER: pcoa.MEDIAN, pcoa.BIAS: False, pcoa.SCHEME: pcoa.RESIDUALS,
               pcoa.PERMUTATIONS: 99, pcoa.SEED: 1}
    options.update(extra)
    return options


def verify_contract(payload):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "risultato.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        completed = subprocess.run([sys.executable, str(CONTRACT / "verifica.py"), str(path)],
                                   check=False, capture_output=True, text=True, cwd=CONTRACT)
    if completed.returncode != 0:
        raise AssertionError(completed.stdout + completed.stderr)


def _stars(figure):
    found = []
    for artist in figure.axes[0].lines:
        if artist.get_marker() == "*" and artist.get_gid() and artist.get_gid().startswith(plot.GID_CENTROIDS + "-"):
            if artist.get_gid() != f"{plot.GID_CENTROIDS}-legend":
                found.append((float(artist.get_xdata()[0]), float(artist.get_ydata()[0])))
    return found


class SpatialMedian(unittest.TestCase):
    def test_oracle_regenerates_the_committed_reference(self):
        completed = subprocess.run([sys.executable, str(CONTRACT / "oracolo.py")], check=True, capture_output=True,
                                   text=True, cwd=CONTRACT)
        actual = json.loads(completed.stdout)
        expected = json.loads((CONTRACT / "atteso.json").read_text(encoding="utf-8"))
        # Two eigendecompositions and a least-squares solve vary across LAPACK
        # builds (up to 50 ULP for F on Windows). Keep all other checks exact.
        got, want = actual.pop("lingoes"), expected.pop("lingoes")
        self.assertEqual(actual, expected)
        self.assertEqual(got.pop("positive_axes"), want.pop("positive_axes"))
        distances = got.pop("distances"), want.pop("distances")
        for observed, reference in (distances, (got, want)):
            self.assertEqual(observed.keys(), reference.keys())
            for key, value in reference.items():
                with self.subTest(field=key):
                    np.testing.assert_array_max_ulp(observed[key], value, maxulp=128)

    def test_engine_matches_the_contract(self):
        frame = _frame("mediana.csv")
        plain, _ = pcoa.run(frame, _euclidean())
        bias, _ = pcoa.run(frame, _euclidean(**{pcoa.BIAS: True}))
        blocked, _ = pcoa.run(frame, _euclidean(**{pcoa.BLOCK: "Blocco", pcoa.SCHEME: pcoa.CONDITIONAL,
                                                   pcoa.P_METHOD: pcoa.EXACT}))
        lingoes, _ = pcoa.run(_frame("lingoes.csv"), {pcoa.VARIABLES: ["X", "Y", "Z"], pcoa.GROUP: "Gruppo",
                                                      pcoa.ID: "ID", pcoa.DISTANCE: pcoa.BRAY, pcoa.TEST: True,
                                                      pcoa.CENTER: pcoa.MEDIAN, pcoa.SCHEME: pcoa.RESIDUALS,
                                                      pcoa.PERMUTATIONS: 99, pcoa.SEED: 1})
        verify_contract(median_contract(plain, bias, blocked, lingoes))
        self.assertIn(pcoa.CENTERS_SHEET, plain)
        self.assertEqual(list(plain[pcoa.CENTERS_SHEET]["Group"]), ["A", "B"])
        self.assertEqual(plain[pcoa.SETTINGS_SHEET].loc["Group center", "Value"], pcoa.MEDIAN)
        coordinates = plain[pcoa.COORDINATES]
        centres = plain[pcoa.CENTERS_SHEET]
        for level, row in (("A", "a3"), ("B", "b3")):
            point = coordinates.loc[coordinates["Row identifier"] == row, ["Axis 1", "Axis 2"]].iloc[0]
            centre = centres.loc[centres["Group"] == level, ["Axis 1", "Axis 2"]].iloc[0]
            np.testing.assert_allclose(centre.to_numpy(dtype=float), point.to_numpy(dtype=float), atol=1e-12)

    def test_the_graph_projects_the_full_space_median(self):
        sheets, _ = pcoa.run(_frame("mediana.csv"), _euclidean())
        drawn = plot.ordination_graph(sheets[pcoa.COORDINATES], {plot.CENTROIDS: True, plot.SEGMENTS: True})
        centres = sheets[pcoa.CENTERS_SHEET]
        expected = list(zip(centres["Axis 1"], centres["Axis 2"]))
        self.assertEqual(len(_stars(drawn.figure)), len(expected))
        for got, want in zip(_stars(drawn.figure), expected, strict=True):
            self.assertAlmostEqual(got[0], float(want[0]), places=10)
            self.assertAlmostEqual(got[1], float(want[1]), places=10)
        labels_drawn = [text.get_text() for text in drawn.figure.legends[0].get_texts()]
        self.assertIn("Spatial medians", labels_drawn)
        means = []
        coordinates = sheets[pcoa.COORDINATES]
        for level in ("A", "B"):
            rows = coordinates.loc[coordinates["Group"] == level, ["Axis 1", "Axis 2"]]
            means.append(rows.mean().to_numpy(dtype=float))
        self.assertGreater(abs(_stars(drawn.figure)[0][0] - means[0][0]), 1e-6)
        dispersion = plot.dispersion_graph(sheets[pcoa.DISTANCES_SHEET])
        self.assertEqual(dispersion.figure.axes[0].get_ylabel(), "Distance to spatial median")

    def test_changing_the_centre_reuses_the_ordination(self):
        frame = _frame("mediana.csv")
        pcoa._ORDINATIONS.clear()
        pcoa.COUNTERS["decompositions"] = 0
        pcoa.run(frame, _euclidean())
        self.assertEqual(pcoa.COUNTERS["decompositions"], 1)
        pcoa.run(frame, _euclidean(**{pcoa.CENTER: pcoa.CENTROID, pcoa.BIAS: True, pcoa.SEED: 9}))
        self.assertEqual(pcoa.COUNTERS["decompositions"], 1)

    def test_a_missing_centre_key_stays_on_the_centroid(self):
        frame = _frame("mediana.csv")
        options = {pcoa.VARIABLES: ["X", "Y"], pcoa.GROUP: "Gruppo", pcoa.TEST: True, pcoa.PERMUTATIONS: 99,
                   pcoa.SEED: 1}
        missing, _ = pcoa.run(frame, options)
        explicit, _ = pcoa.run(frame, {**options, pcoa.CENTER: pcoa.CENTROID})
        pd.testing.assert_series_equal(missing[pcoa.DISTANCES_SHEET][pcoa.DISTANCE_COLUMN],
                                        explicit[pcoa.DISTANCES_SHEET][pcoa.DISTANCE_COLUMN])
        self.assertNotIn(pcoa.CENTERS_SHEET, missing)
        self.assertNotIn(pcoa.CENTERS_ATTR, missing[pcoa.COORDINATES].attrs)
        self.assertEqual(missing[pcoa.SETTINGS_SHEET].loc["Not included", "Value"], "Supplementary rows")

    def test_group_spread_is_relative_to_the_group_not_the_axis_origin(self):
        x = np.array([0., 2., 4., 8.])
        for offset in (1e14, -1e14):
            with self.subTest(offset=offset):
                points = np.column_stack((x + offset, np.full(len(x), offset)))
                center, ok = pcoa.geometric_median(points)
                self.assertTrue(ok)
                np.testing.assert_array_equal(center - offset, [3., 0.])
                reversed_center, ok = pcoa.geometric_median(points[::-1])
                self.assertTrue(ok)
                np.testing.assert_array_equal(center, reversed_center)

    def test_median_distances_do_not_square_unscaled_coordinates(self):
        for scale in (1e-180, 1e180):
            points = np.array([[0.], [2.], [4.], [8.]]) * scale
            with self.subTest(scale=scale), np.errstate(over="raise"):
                distances, _, failures = pcoa.spatial_median_distances(points, np.zeros(4, dtype=int), ["A"])
                self.assertEqual(failures, [])
                np.testing.assert_allclose(distances / scale, [3., 1., 1., 5.], rtol=1e-12)

    def test_duplicates_scale_and_the_collinear_midpoint(self):
        cloud = np.array([[0.0, 0.0], [1.0, 0.0], [0.0, 1.0]])
        once, ok = pcoa.geometric_median(cloud)
        duplicated, duplicated_ok = pcoa.geometric_median(np.vstack([cloud, cloud]))
        scaled, scaled_ok = pcoa.geometric_median(cloud * 1e-8)
        huge, huge_ok = pcoa.geometric_median(cloud * 1e8)
        self.assertTrue(ok and duplicated_ok and scaled_ok and huge_ok)
        np.testing.assert_allclose(duplicated, once, atol=1e-10)
        np.testing.assert_allclose(scaled, once * 1e-8, rtol=1e-9, atol=1e-18)
        np.testing.assert_allclose(huge, once * 1e8, rtol=1e-9, atol=1e-6)
        even, even_ok = pcoa.geometric_median(np.array([[0.0, 0.0], [1.0, 0.0], [3.0, 0.0], [6.0, 0.0]]))
        self.assertTrue(even_ok)
        np.testing.assert_allclose(even, [2.0, 0.0], atol=1e-12)
        vertex, vertex_ok = pcoa.geometric_median(np.array([[-2.0, 0.0], [2.0, 0.0], [0.0, 1.0], [0.0, 20.0]]))
        self.assertTrue(vertex_ok)
        np.testing.assert_allclose(vertex, [0.0, 1.0], atol=1e-12)

    def test_a_missed_convergence_names_the_group_and_skips_inference(self):
        frame = pd.DataFrame({"X": [0.0, 1.0, 0.0, 4.0, 5.0, 4.0], "Y": [0.0, 0.0, 1.0, 0.0, 0.0, 1.0],
                              "Gruppo": ["A", "A", "A", "B", "B", "B"]})
        with mock.patch.object(pcoa, "MEDIAN_ITERATIONS", 0):
            sheets, outcome = pcoa.run(frame, {pcoa.VARIABLES: ["X", "Y"], pcoa.GROUP: "Gruppo", pcoa.TEST: True,
                                               pcoa.CENTER: pcoa.MEDIAN, pcoa.PERMUTATIONS: 99, pcoa.SEED: 1})
        self.assertEqual(outcome.failed_groups, ["A", "B"])
        self.assertNotIn(pcoa.DISTANCES_SHEET, sheets)
        self.assertNotIn(pcoa.TABLE, sheets)
        self.assertTrue(np.isnan(sheets[pcoa.SUMMARY]["F"].iloc[0]))
        self.assertTrue(np.isnan(sheets[pcoa.SUMMARY]["p"].iloc[0]))
        self.assertEqual(sheets[pcoa.SUMMARY]["Status"].iloc[0], "Spatial median did not converge for groups A, B")
        self.assertIn(pcoa.COORDINATES, sheets)
        set_language("it")
        try:
            shown = labels.cells(pcoa.SUMMARY, sheets[pcoa.SUMMARY])
            self.assertEqual(shown["Status"].iloc[0], "La mediana spaziale non è convergita per i gruppi A, B")
            settings = labels.cells(pcoa.SETTINGS_SHEET, sheets[pcoa.SETTINGS_SHEET])
            self.assertEqual(settings.loc["Convergenza", "Value"], shown["Status"].iloc[0])
        finally:
            set_language("en")

    def test_cancellation_publishes_nothing(self):
        event = threading.Event()
        event.set()
        points = np.array([[0.0, 0.0], [1.0, 2.0], [2.0, 0.5]])
        with self.assertRaises(pcoa.PcoaCancelled):
            pcoa.geometric_median(points, cancel=event)
        with self.assertRaises(pcoa.PcoaCancelled):
            pcoa.run(_frame("mediana.csv"), _euclidean(), cancel=event)

    def test_standardized_distance_still_runs(self):
        sheets, outcome = pcoa.run(_frame("lingoes.csv"), {pcoa.VARIABLES: ["X", "Y", "Z"], pcoa.GROUP: "Gruppo",
                                                           pcoa.DISTANCE: pcoa.STANDARDIZED, pcoa.TEST: True,
                                                           pcoa.CENTER: pcoa.MEDIAN, pcoa.PERMUTATIONS: 99,
                                                           pcoa.SEED: 2})
        self.assertTrue(np.isfinite(outcome.test.anova.f))
        self.assertEqual(len(sheets[pcoa.CENTERS_SHEET]), 2)

    def test_a_median_recipe_is_marked_for_an_older_release(self):
        frame = _frame("mediana.csv")
        median = _euclidean(**{pcoa.SCHEME: pcoa.RESIDUALS, pcoa.PAIRS: pcoa.PAIRS_NONE})
        centroid = {**median, pcoa.CENTER: pcoa.CENTROID}
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            save_project(folder / "mediana.alab", {"Misure": Dataset(frame, analyses=[(pcoa.METHOD, median)])})
            save_project(folder / "centroide.alab", {"Misure": Dataset(frame, analyses=[(pcoa.METHOD, centroid)])})
            saved = json.loads((folder / "mediana.alab").read_text(encoding="utf-8"))
            self.assertGreaterEqual(saved["version"], 50)
            self.assertLess(json.loads((folder / "centroide.alab").read_text())["version"], 48)
            reopened, _layouts = load_workspace(folder / "mediana.alab")
            self.assertEqual(reopened["Misure"].analyses[0][1][pcoa.CENTER], pcoa.MEDIAN)
            # The draft used format 48. Read it, but never write it back with that version.
            saved["version"] = 48
            draft = folder / "draft.alab"
            draft.write_text(json.dumps(saved), encoding="utf-8")
            restored, _ = load_workspace(draft)
            self.assertEqual(restored["Misure"].analyses[0][1][pcoa.CENTER], pcoa.MEDIAN)
            save_project(draft, restored)
            self.assertGreaterEqual(json.loads(draft.read_text(encoding="utf-8"))["version"], 50)

    def test_the_packaged_example_selects_the_spatial_median(self):
        path = ROOT.parent / "docs" / "examples" / "PCoA-PERMDISP-mediana.alab"
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertGreaterEqual(data["version"], 50)
        centres = [table["analyses"][0][1][pcoa.CENTER] for table in data["tables"]]
        self.assertEqual(centres, [pcoa.MEDIAN, pcoa.MEDIAN])


if __name__ == "__main__":
    unittest.main()
