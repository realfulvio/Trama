"""Imported model comparison binds archive rows to the original worksheet."""
from copy import deepcopy
import json
from math import log
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from analisi import advanced
from analisi.data import Dataset, load_project, load_tables, save_project
from analisi.kmeans_archive import ARCHIVE, bind_initial_centroids, restore
from analisi.kmeans_options import ALGORITHM, DISTANCE, HARTIGAN, INITIALIZATION, KMEANS_PLUS_PLUS, MANHATTAN, SELECTION
from analisi.kmeans_reports import ASSIGNMENTS, ASSIGNMENTS_TABLE, CENTROIDS, DISTANCES, GAP, INITIAL_CENTROIDS_TABLE
from analisi.workbench import analyse
from tests.test_legacy_recipes import source, var


def _fit_record(values, groups, offset):
    clusters = []
    total = 0.0
    for rows in groups:
        mean = sum(values[row] for row in rows) / len(rows)
        points = [{"id": row, "distance": abs(values[row] - mean)} for row in rows]
        total += sum(point["distance"] ** 2 for point in points)
        clusters.append({"points": points})
    observed = log(total)
    return {"status": "VALID", "wcss": total, "clusters": clusters,
            "gap": {"statistic": offset, "sd": 0.125, "logWObserved": observed,
                    "logWExpected": observed + offset}}


def initial_centroids_fixture(path, *, views=1, altered_center=None):
    """A synthetic archive with standardization and a maximum-k centroid view."""
    frame = pd.DataFrame({"Value": [0., 1., 2., 9., 10., 11., 20., 22.]})
    raw_values = frame["Value"]
    values = (raw_values - raw_values.mean()) / raw_values.std(ddof=1)
    initials = values.iloc[[6, 4, 0]].tolist()
    report = initials.copy()
    if altered_center is not None:
        report[0] = altered_center
    settings = {
        "data": {"variables": [var("value")]},
        "calc": {"algorithm": "HARTIGAN_WONG", "transform": "STANDARDIZE",
                 "distance": {"type": "EUCLIDIAN"}, "clusterMetrics": False,
                 "clusterCount": {"min": 2, "max": 3}, "maxIterCount": 30, "randomSeed": {"value": 77}},
        "graph": {"elbowPlot": True},
        "report": {"initialCentroids": True, "distances": True},
    }
    sheet, recipe, _ = source("K_MEANS_CLUSTERING", "0.0.0", settings, frame, {"value": ["Value"]})
    groups = {2: [[3, 4, 5, 6, 7], [0, 1, 2]], 3: [[6, 7], [3, 4, 5], [0, 1, 2]]}
    models = {str(k): _fit_record(values.tolist(), members, 0.) for k, members in groups.items()}
    for model in models.values():
        model.pop("gap")
        model["iterationCount"] = 2
    summary = {"rowsTotal": len(frame), "rowsAnalyzed": len(frame), "rowsSkipped": 0, "variablesCount": 1}
    with ZipFile(path, "w") as archive:
        def write(name, value):
            archive.writestr(name, json.dumps(value))

        write("document.json", {"sheets": {"data": ["source"], "analyses": ["fit"], "graphs": ["elbow"]}})
        write("data/sheets/source/sheet.json", {"title": "Signal", "table": {
            "uid": "input", "format": "multivariable", "dataFormat": "y_single", "dataSets": ["value"]}})
        result_sheets = [{"uid": "plot"}, *({"uid": f"view{i}"} for i in range(views))]
        write("analyses/fit/sheet.json", {**sheet, "title": "Manual clustering", "resultSheets": result_sheets})
        write("analyses/fit/parameters.json", recipe)
        write("analyses/fit/results.json", {
            "content": {"status": {"error": "VALID"}, "dataSummary": summary, "models": models}})
        write("analyses/fit/result_sheets/plot.json", {
            "name": "Elbow plot", "dataSheet": "scores", "graphId": 2})
        write("data/sheets/scores/sheet.json", {"table": {
            "uid": "scores", "format": "view", "dataFormat": "y_single", "xDataSet": "count", "dataSets": ["wss"]}})
        write("graphs/elbow/sheet.json", {"uid": "elbow", "fenID": 2, "title": "Manual WSS", "inputDataSets": ["wss"]})
        for i in range(views):
            view_id, data_id = f"view{i}", f"centers{i}"
            write(f"analyses/fit/result_sheets/{view_id}.json", {
                "name": INITIAL_CENTROIDS_TABLE, "dataSheet": data_id, "isVisible": True})
            write(f"data/sheets/{data_id}/sheet.json", {"table": {
                "uid": data_id, "format": "multivariable", "dataFormat": "y_single", "dataSets": ["label", "center"]}})
            archive.writestr(f"data/tables/{data_id}/data.csv",
                             "".join(f"Cluster {k},{value:.16g}\n" for k, value in enumerate(report, 1)))
        for uid, title in (("value", "Value"), ("label", "Cluster"), ("center", "Value"),
                           ("count", "Number of clusters"), ("wss", "WCSS")):
            write(f"data/sets/{uid}.json", {"title": title})
        archive.writestr("data/tables/input/data.csv", frame.to_csv(index=False, header=False))
        archive.writestr("data/tables/scores/data.csv",
                         "".join(f"{k},{model['wcss']}\n" for k, model in models.items()))
    return frame, initials


class KMeansArchiveTests(unittest.TestCase):
    def setUp(self):
        values = [0., 2., 7., 10.]
        self.frame = pd.DataFrame({"Value": values, "Notes": ["a", "b", "c", "d"]})
        self.options = {"Variables": ["Value"], "Minimum k": 1, "Maximum k": 2, "Seed": 77,
                        ALGORITHM: HARTIGAN, "Criterion": "Consensus (17 indices)", "Gap simulations": 5,
                        ASSIGNMENTS: True}
        self.results = {"content": {"status": {"error": "VALID"},
                                    "dataSummary": {"variablesCount": 1, "rowsTotal": 4, "rowsSkipped": 0,
                                                    "rowsAnalyzed": 4},
                                    "models": {"1": _fit_record(values, [[0, 1, 2, 3]], 0.25),
                                               "2": _fit_record(values, [[2, 3], [0, 1]], 1.25)}}}

    def options_with_archive(self):
        saved = restore(self.frame, self.options, self.results)
        self.assertIsNotNone(saved)
        return {**self.options, ARCHIVE: saved}

    def test_reports_use_saved_memberships_and_gap_without_refitting(self):
        options = self.options_with_archive()
        with patch.object(advanced, "_scan_fit", side_effect=AssertionError("Unexpected live fit")), \
                patch.object(advanced, "_gap_scores", side_effect=AssertionError("Unexpected reference simulation")):
            unchanged = self.frame.assign(Notes="Changed descriptive column")
            result = analyse(SELECTION, unchanged, options)
        table = result.tables[ASSIGNMENTS_TABLE]
        np.testing.assert_array_equal(table["Cluster (k=2)"], [2, 2, 1, 1])
        self.assertEqual(table["Notes"].tolist(), ["Changed descriptive column"] * 4)
        self.assertEqual(result.tables["Selection"].loc["Result source", "Value"],
                         "Saved partitions and Gap statistics")
        self.assertNotIn("Gap simulations", result.tables["Selection"].index)
        self.assertEqual(result.tables["Cluster metrics"].loc[2, "Gap"], 1.25)

    def test_manhattan_archive_checks_distances_separately_from_wss(self):
        frame = self.frame.assign(Height=[0., 4., 14., 20.])
        options = {**self.options, "Variables": ["Value", "Height"], "Criterion": "Compare without recommendation",
                   DISTANCE: MANHATTAN, DISTANCES: True, "Show Gap plot": True, GAP: True}
        results = deepcopy(self.results)
        results["content"]["dataSummary"]["variablesCount"] = 2
        for model in results["content"]["models"].values():
            # The measurements are collinear. The Euclidean WSS scales by 5,
            # while the squared Manhattan pair dispersion scales by 9.
            model["gap"]["logWObserved"] += log(9)
            model["gap"]["logWExpected"] += log(9)
            model["wcss"] *= 5
            for group in model["clusters"]:
                for observation in group["points"]:
                    observation["distance"] *= 3
        archive = restore(frame, options, results)
        self.assertIsNotNone(archive)
        with patch.object(advanced, "_scan_fit", side_effect=AssertionError("Unexpected live fit")), \
                patch.object(advanced, "_gap_scores", side_effect=AssertionError("Unexpected reference simulation")):
            tables = analyse(SELECTION, frame, {**options, ARCHIVE: archive}).tables
        np.testing.assert_allclose(tables["Assigned distances"]["Distance (k=2)"], [3., 3., 4.5, 4.5])
        self.assertAlmostEqual(tables["Model metrics"].at[2, "WSS"], 32.5)
        self.assertEqual(tables["Selection"].at["Result source", "Value"], "Saved partitions and Gap statistics")
        self.assertAlmostEqual(tables["Gap statistics"].at[2, "Log WSS observed"], log(58.5))
        self.assertAlmostEqual(tables["Gap statistics"].at[2, "Mean log WSS reference"], log(58.5) + 1.25)
        self.assertAlmostEqual(tables["Gap statistics"].at[2, "Gap"], 1.25)
        results["content"]["models"]["2"]["wcss"] *= 9 / 5
        self.assertIsNone(restore(frame, options, results))

    def test_reported_maximum_k_centers_follow_the_owned_view_and_survive_alab(self):
        with TemporaryDirectory() as folder:
            original = Path(folder) / "original.prism"
            _, expected = initial_centroids_fixture(original)
            frame = load_tables(original, restore_legacy=True)["Signal"]
            project = Path(folder) / "workspace.alab"
            save_project(project, {"Signal": Dataset(frame)})
            reopened = load_project(project)["Signal"]
            method, options = reopened.analyses[0]
            self.assertTrue(options[CENTROIDS])
            self.assertEqual(options[ARCHIVE]["initial_rows"], [6, 4, 0])
            with patch.object(advanced, "_scan_fit", side_effect=AssertionError("Unexpected live fit")):
                tables = analyse(method, reopened.frame(), options).tables
            self.assertEqual(tables["Selection"].at["Result source", "Value"], "Saved partitions")
            self.assertEqual(tables["Selection"].at[INITIAL_CENTROIDS_TABLE, "Value"], "Saved for maximum k")
            self.assertEqual(tables[INITIAL_CENTROIDS_TABLE]["k"].tolist(), [3, 3, 3])
            np.testing.assert_allclose(tables[INITIAL_CENTROIDS_TABLE]["Initial center"], expected, atol=1e-12)

            edited = reopened.frame()
            edited.loc[0, "Value"] = -3.
            result = analyse(method, edited, options).tables
            self.assertEqual(result["Selection"].at["Result source", "Value"], "Recalculated in Trama")
            self.assertEqual(set(result[INITIAL_CENTROIDS_TABLE]["k"]), {2, 3})

    def test_unavailable_or_ambiguous_view_keeps_verified_partitions(self):
        for config in ({"views": 0}, {"views": 2}, {"altered_center": 99.}):
            with self.subTest(config=config), TemporaryDirectory() as folder:
                original = Path(folder) / "original.prism"
                initial_centroids_fixture(original, **config)
                frame = load_tables(original, restore_legacy=True)["Signal"]
                method, options = frame.attrs["legacy_recipes"][0]
                self.assertNotIn("initial_rows", options[ARCHIVE])
                with patch.object(advanced, "_scan_fit", side_effect=AssertionError("Unexpected live fit")):
                    tables = analyse(method, frame, options).tables
                self.assertEqual(tables["Selection"].at["Result source", "Value"], "Saved partitions")
                self.assertEqual(tables["Selection"].at[INITIAL_CENTROIDS_TABLE, "Value"], "Unavailable in saved fit")
                self.assertNotIn(INITIAL_CENTROIDS_TABLE, tables)

    def test_identical_source_observations_do_not_claim_an_initial_row(self):
        frame = self.frame.copy()
        frame.loc[2, "Value"] = 10.
        options = {**self.options_with_archive(), CENTROIDS: True}
        view = pd.DataFrame({"Cluster": ["Cluster 1", "Cluster 2"], "Value": [0., 10.]})
        view.attrs.update(legacy_snapshot_source_format="multivariable", legacy_y_format="y_single")
        bind_initial_centroids(frame, options, view)
        self.assertNotIn("initial_rows", options[ARCHIVE])

    def test_existing_archive_without_a_separate_fit_signature_still_opens(self):
        options = self.options_with_archive()
        options[ARCHIVE].pop("fit_source")
        with patch.object(advanced, "_scan_fit", side_effect=AssertionError("Unexpected live fit")):
            result = analyse(SELECTION, self.frame, options)
        self.assertEqual(result.tables["Selection"].loc["Result source", "Value"],
                         "Saved partitions and Gap statistics")

    def test_manual_partitions_without_saved_gap_remain_available_when_plot_changes(self):
        options = {**self.options, "Criterion": "Compare without recommendation"}
        for model in self.results["content"]["models"].values():
            model.pop("gap")
        saved = restore(self.frame, options, self.results)
        self.assertIsNotNone(saved)
        options[ARCHIVE] = saved
        with patch.object(advanced, "_scan_fit", side_effect=AssertionError("Unexpected observed refit")):
            original = analyse(SELECTION, self.frame, options)
            with_gap = analyse(SELECTION, self.frame, {**options, "Show Gap plot": True, "Gap simulations": 6})
        data = original.tables[ASSIGNMENTS_TABLE]
        np.testing.assert_array_equal(data["Cluster (k=2)"], [2, 2, 1, 1])
        pd.testing.assert_frame_equal(data, with_gap.tables[ASSIGNMENTS_TABLE])
        self.assertEqual(original.tables["Selection"].loc["Result source", "Value"], "Saved partitions")
        self.assertEqual(with_gap.tables["Selection"].loc["Result source", "Value"], "Saved partitions")
        self.assertEqual(with_gap.tables["Selection"].loc["Gap simulations", "Value"], 6)
        self.assertTrue(with_gap.tables["Model metrics"]["Gap"].notna().all())

    def test_saved_gap_stays_optional_without_invalidating_partitions(self):
        options = self.options_with_archive()
        settings = {**options, "Criterion": "Compare without recommendation", "Show Gap plot": True}
        with patch.object(advanced, "_scan_fit", side_effect=AssertionError("Unexpected observed refit")), \
                patch.object(advanced, "_gap_scores", side_effect=AssertionError("Unexpected simulations")):
            result = analyse(SELECTION, self.frame, settings)
        self.assertEqual(result.tables["Selection"].loc["Result source", "Value"],
                         "Saved partitions and Gap statistics")
        self.assertEqual(result.tables["Model metrics"].loc[2, "Gap"], 1.25)

    def test_iteration_report_reuses_recorded_counts_when_available(self):
        models = self.results["content"]["models"]
        models["1"]["iterationCount"] = 0
        models["2"]["iterationCount"] = 3
        options = {**self.options_with_archive(), "Report K-means fit diagnostics": True}
        with patch.object(advanced, "_scan_fit", side_effect=AssertionError("Unexpected live fit")):
            table = analyse(SELECTION, self.frame, options).tables["K-means fit diagnostics"]
        self.assertEqual(table["Iterations"].tolist(), [0, 3])
        self.assertEqual(table["Fit source"].tolist(), ["Saved fit"] * 2)
        self.assertEqual(table["Stop reason"].tolist(), ["Not recorded"] * 2)
        options[ARCHIVE]["models"][0].pop("iterations")
        options[ARCHIVE]["models"][1]["iterations"] = True
        result = analyse(SELECTION, self.frame, options)
        self.assertTrue(result.tables["K-means fit diagnostics"]["Iterations"].isna().all())
        self.assertEqual(result.tables["Selection"].at["Result source", "Value"],
                         "Saved partitions and Gap statistics")

    def test_edit_exclusion_or_configuration_change_recalculates(self):
        options = self.options_with_archive()
        edited = self.frame.copy()
        edited.loc[0, "Value"] = 1.
        excluded = self.frame.copy()
        excluded.loc[0, "Value"] = np.nan
        cases = ((edited, options), (excluded, options), (self.frame.iloc[::-1], options),
                 (self.frame, {**options, INITIALIZATION: KMEANS_PLUS_PLUS}))
        for frame, settings in cases:
            with self.subTest(rows=frame.index.tolist(), settings=settings.get(INITIALIZATION)):
                result = analyse(SELECTION, frame, settings)
                self.assertEqual(result.tables["Selection"].loc["Result source", "Value"],
                                 "Recalculated in Trama")

    def test_identical_measurements_in_distinct_clusters_have_ambiguous_identity(self):
        frame = self.frame.copy()
        frame.loc[1, "Value"] = 7.
        values = frame["Value"].tolist()
        data = self.results["content"]["models"]
        data["1"] = _fit_record(values, [[0, 1, 2, 3]], 0.25)
        data["2"] = _fit_record(values, [[0, 1], [2, 3]], 1.25)
        self.assertIsNone(restore(frame, self.options, self.results))
        data["2"] = _fit_record(values, [[0], [1, 2, 3]], 1.25)
        self.assertIsNotNone(restore(frame, self.options, self.results))

    def test_inconsistent_membership_or_wss_is_rejected(self):
        inconsistent = deepcopy(self.results)
        inconsistent["content"]["models"]["2"]["clusters"][0]["points"][0]["id"] = 0
        self.assertIsNone(restore(self.frame, self.options, inconsistent))
        inconsistent = deepcopy(self.results)
        inconsistent["content"]["models"]["2"]["wcss"] *= 1.01
        self.assertIsNone(restore(self.frame, self.options, inconsistent))
        options = self.options_with_archive()
        options[ARCHIVE]["models"][1]["groups"] = [1, 1, 1, 2]
        result = analyse(SELECTION, self.frame, options)
        self.assertEqual(result.tables["Selection"].loc["Result source", "Value"], "Recalculated in Trama")
