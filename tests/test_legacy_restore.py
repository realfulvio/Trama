import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

import numpy as np
import pandas as pd

from analisi.data import Dataset, load_project, load_tables, save_project
from analisi.legacy_restore import LEGACY_TITLE, SAVED_XY
from analisi.workbench import analyse


class LegacyRestoreTests(unittest.TestCase):
    def test_grouped_anova_plot_keeps_replicates_in_their_factor_cells(self):
        from analisi.anova_grouped_plot import METHOD, observations

        model = pd.DataFrame({
            "response": [3., 1., 5., 8., 7.],
            "factor0": ["Low", "High", "High", "Low", "High"],
            "factor1": ["B", "A", "A", "A", "B"],
            "factor2": ["Normal", "Extra", "Extra", "Normal", "Extra"],
        })
        table = observations(model, ["Light", "Treatment", "Water"], "Treatment")
        self.assertEqual(list(table["Row title"]), ["High, Extra", "Low, Normal"])
        self.assertEqual(table.attrs["worksheet_roles"]["y"], [["A [1]", "A [2]"], ["B [1]", "B [2]"]])
        np.testing.assert_array_equal(table.iloc[:, 1:].to_numpy(dtype=float), [[1., 5., 7., np.nan],
                                                                                [8., np.nan, 3., np.nan]])
        axes, = analyse(METHOD, table, {}).figure.axes
        self.assertEqual([tick.get_text() for tick in axes.get_xticklabels()], list(table["Row title"]))

    def test_grouped_anova_plot_draws_only_selected_series_in_saved_order(self):
        from analisi.anova_grouped_plot import METHOD, SERIES, observations
        model = pd.DataFrame({"response": [1., 2., 3., 4., 5., 6.],
                              "factor0": ["Day", "Night"] * 3,
                              "factor1": ["A", "A", "B", "B", "C", "C"]})
        table = observations(model, ["Batch", "Group"], "Group")
        drawn = analyse(METHOD, table, {SERIES: ["C", "A"]})
        groups = drawn.figure.axes[0].get_legend_handles_labels()[1]
        self.assertEqual(groups, ["C", "A"])
        self.assertEqual(set(drawn.tables["Graph data"]["Group"]), {"C", "A"})
        self.assertEqual(len(table.attrs["worksheet_roles"]["y"]), 3)
        with self.assertRaisesRegex(ValueError, "selected series"):
            analyse(METHOD, table, {SERIES: ["Unknown"]})

    def test_grouped_anova_mean_bars_use_the_saved_interval(self):
        from matplotlib.container import BarContainer
        from scipy.stats import t
        from analisi.anova_grouped_plot import BAR_INTERVAL, METHOD, SERIES, observations

        model = pd.DataFrame({"response": [2., 4., 6., 8., 10., 12.],
                              "factor0": ["Day"] * 3 + ["Night"] * 3,
                              "factor1": ["A"] * 6})
        table = observations(model, ["Batch", "Group"], "Group")
        for name, radius in (("SD", 2.), ("SEM", 2. / np.sqrt(3.)),
                             ("Confidence interval", 2. / np.sqrt(3.) * t.ppf(.975, 2))):
            with self.subTest(interval=name):
                result = analyse(METHOD, table, {SERIES: ["A"], BAR_INTERVAL: name})
                report = result.tables["Graph data"]
                np.testing.assert_allclose(report["Mean"], [4., 10.])
                np.testing.assert_allclose(report["Lower"], np.array([4., 10.]) - radius)
                np.testing.assert_allclose(report["Upper"], np.array([4., 10.]) + radius)
                self.assertTrue(any(isinstance(item, BarContainer) for item in result.figure.axes[0].containers))

    def test_grouped_anova_regrouping_keeps_only_current_graph_members(self):
        from analisi.legacy_restore import _saved_anova_graph_order

        members = {"a": "Low", "b": "High"}
        stale = ["b", "a", "old-a", "old-b"]
        paths = {"data/sets/a.json", "data/sets/b.json"}
        self.assertEqual(_saved_anova_graph_order(stale, members, paths), ["b", "a"])
        self.assertEqual(_saved_anova_graph_order(["b"], members, paths), ["b"])
        self.assertIsNone(_saved_anova_graph_order(["b", "old-a"], members, paths))
        self.assertIsNone(_saved_anova_graph_order(stale, members, paths | {"data/sets/old-a.json"}))
        self.assertIsNone(_saved_anova_graph_order(stale + ["a"], members, paths))

    def test_anova_comparison_plot_uses_absolute_interval_endpoints(self):
        from analisi.anova_comparison_plot import METHOD

        frame = pd.DataFrame({
            "Comparison": ["A$ − B", "A$ − C"], "Family": ["All", "All"],
            "Difference": [-5., 3.], "CI low": [-8., 1.], "CI high": [-1., 8.],
        })
        result = analyse(METHOD, frame, {})
        pd.testing.assert_frame_equal(result.tables["Comparison intervals"], frame)
        axes, = result.figure.axes
        self.assertEqual([tick.get_text() for tick in axes.get_yticklabels()], ["A$ − B", "A$ − C"])
        bars, = axes.containers
        segments = bars.lines[2][0].get_segments()
        np.testing.assert_array_equal([segment[:, 0] for segment in segments], [[-8., -1.], [1., 8.]])

    def test_imported_interval_graph_keeps_its_selected_comparison_family(self):
        from analisi.analysis_chain import result_frame
        from analisi.anova_comparison_plot import METHOD, SOURCE_TABLE
        from analisi.anova_terms import COMPARISON_CONFIDENCE

        columns = {"g": "Group", "b": "Batch", "y": "Value"}
        group, batch, response = ({"col": {"uid": uid, "idx": i, "title": title}}
                                  for i, (uid, title) in enumerate(columns.items()))
        terms = [{"varIdx": i, "varID": variable} for i, variable in enumerate((group, batch))]
        model = {"response": {"variable": {"id": response}, "definition": ""},
                 "predictor": {"variables": [{"id": variable, "effectType": "FIXED"} for variable in (group, batch)],
                               "definition": [[], [terms[0]], [terms[1]], terms]}}
        pairwise = {"design": "ALL_VS_ALL", "options": {"swapDirection": False},
                    "graph": {"confidenceIntervals": True},
                    "allVsAll": {"multipleComparisons": {"type": "STATISTICAL", "statistical": {
                        "test": "TUKEY", "options": {"significanceLevel": .01}}}}}
        post = {"type": "PAIRWISE_TESTS", "betweenFactorList": [{"varIdx": 0}],
                "withinFactorList": [{"varIdx": 1}], "withinAsSingleFamily": False, "pairwiseTests": pairwise}

        def comparison_family(level):
            pair = [{"var": {"factorList": [{"var": batch["col"], "value": level},
                                            {"var": group["col"], "value": name}]}} for name in ("A", "B")]
            return {"id": {"col": {"title": level}}, "value": {"contrast": {"id": pair}}}

        with TemporaryDirectory() as folder:
            source = Path(folder) / "separate.pzt"
            with ZipFile(source, "w") as archive:
                def write(name, record):
                    archive.writestr(name, json.dumps(record))

                write("document.json", {"sheets": {"data": ["raw"], "analyses": ["anova"], "graphs": ["ci"]}})
                write("data/sheets/raw/sheet.json", {"title": "Measurements", "table": {
                    "uid": "data", "format": "multivariable", "dataFormat": "y_single", "dataSets": list(columns)}})
                for uid, title in columns.items():
                    write(f"data/sets/{uid}.json", {"title": title, "format": "y_single"})
                archive.writestr("data/tables/data/data.csv", "".join(
                    f"{name},{level},{i * j + value}\n" for i, name in enumerate(("A", "B", "C"))
                    for j, level in enumerate(("Day", "Night"), 1) for value in (1, 2, 4)))
                write("analyses/anova/sheet.json", {"uid": "anova", "analysisClass": "MULTI_FACTOR_ANOVA",
                      "inputSheets": [{"uid": "raw"}], "isAllDataAnalyzed": True, "resultSheets": [{"uid": "view"}]})
                write("analyses/anova/parameters.json", {"analysisClass": "MULTI_FACTOR_ANOVA", "version": "0.0.0",
                      "content": {"model": model, "postTests": post}})
                write("analyses/anova/results.json", {"content": {"multipleComparisons": {
                    "status": "VALID", "families": {name: comparison_family(name) for name in ("Day", "Night")}}}})
                write("analyses/anova/result_sheets/view.json",
                      {"name": "Mul. comp. CI plot", "graphId": 2, "dataSheet": "bounds"})
                write("data/sheets/bounds/sheet.json", {"table": {
                    "dataFormat": "y_high_low", "dataSets": ["day-intervals", "night-intervals"]}})
                write("data/sets/day-intervals.json", {"title": "Day"})
                write("data/sets/night-intervals.json", {"title": "Night"})
                write("graphs/ci/sheet.json", {"uid": "ci", "title": "Night comparisons", "fenID": 2,
                      "inputDataSets": ["night-intervals"]})

            separate = load_tables(source, restore_legacy=True)["Measurements"]
            pooled_source = Path(folder) / "pooled.pzt"
            with ZipFile(source) as saved, ZipFile(pooled_source, "w") as pooled_archive:
                for path in saved.namelist():
                    data = saved.read(path)
                    if path == "analyses/anova/parameters.json":
                        params = json.loads(data)
                        settings = params["content"]["postTests"]
                        settings["withinAsSingleFamily"] = True
                        settings["pairwiseTests"]["allVsAll"]["multipleComparisons"]["statistical"]["test"] = "BONFERRONI_DUNN"
                        data = json.dumps(params)
                    elif path == "analyses/anova/results.json":
                        params = json.loads(data)
                        comparisons = params["content"]["multipleComparisons"]
                        comparisons["groups"] = comparisons.pop("families")
                        data = json.dumps(params)
                    pooled_archive.writestr(path, data)
            pooled = load_tables(pooled_source, restore_legacy=True)["Measurements"]

        for frame, family in ((separate, "Batch=Night"), (pooled, "All")):
            with self.subTest(family=family):
                self.assertEqual(len(frame.attrs["legacy_recipes"]), 2)
                (method, options), (graph_method, graph_options) = frame.attrs["legacy_recipes"]
                self.assertEqual(graph_method, METHOD)
                self.assertEqual(options[COMPARISON_CONFIDENCE], 99.)
                link = frame.attrs["legacy_analysis_sources"][1]
                self.assertEqual(link.table, SOURCE_TABLE)
                self.assertEqual(link.analysis_id, frame.attrs["legacy_analysis_ids"][0])
                table = result_frame(analyse(method, frame, options), SOURCE_TABLE)
                plotted = analyse(graph_method, table, graph_options).tables["Comparison intervals"]
                self.assertEqual(list(plotted["Family"]), [family] * 3)
                expected = table.loc[table["Comparison"].str.startswith("Batch=Night | "), ["CI low", "CI high"]]
                pd.testing.assert_frame_equal(plotted[["CI low", "CI high"]], expected)

    def test_zip_xy_graph_preserves_the_recorded_error_endpoints_through_alab(self):
        cases = (
            ("y_sd", "1,10,2\n", (8, 12)),
            ("y_sd_n", "1,10,2,5\n", (8, 12)),
            ("y_se", "1,10,2\n", (8, 12)),
            ("y_se_n", "1,10,2,5\n", (8, 12)),
            ("y_high_low", "1,10,,6\n", (6, 10)),
            ("y_plus_minus", "1,10,3,\n", (10, 13)),
        )
        with TemporaryDirectory() as folder:
            for mode, row, bounds in cases:
                with self.subTest(mode=mode):
                    source = Path(folder) / f"{mode}.pzt"
                    with ZipFile(source, "w") as archive:
                        def write(name, value):
                            archive.writestr(name, json.dumps(value))

                        write("document.json", {"sheets": {"data": ["raw"], "graphs": ["figure"]}})
                        write("data/sheets/raw/sheet.json", {"title": "Measurement", "table": {
                            "uid": "data", "format": "xy", "xDataSet": "x", "dataSets": ["y"], "dataFormat": mode,
                        }})
                        write("data/sets/x.json", {"title": "Time"})
                        write("data/sets/y.json", {"title": "Response"})
                        archive.writestr("data/tables/data/data.csv", row)
                        write("graphs/figure/sheet.json", {"title": "Uncertainty", "inputDataSets": ["y"]})
                    tables = load_tables(source, restore_legacy=True)
                    project = Path(folder) / f"{mode}.alab"
                    save_project(project, {name: Dataset(frame) for name, frame in tables.items()})
                    restored = load_project(project)["Imported graph · Uncertainty"]
                    method, options = restored.analyses[0]
                    fig = analyse(method, restored.frame(), options).figure
                    bars, = fig.axes[0].containers
                    lower, upper = bars.lines[2][0].get_segments()[0][:, 1]
                    np.testing.assert_allclose([lower, upper], bounds)
                    if mode in {"y_high_low", "y_plus_minus"}:
                        missing = "Y plus" if mode == "y_high_low" else "Y minus"
                        self.assertTrue(pd.isna(restored.frame()[missing].iloc[0]))

    def test_generated_coordinates_and_saved_views_round_trip(self):
        with TemporaryDirectory() as directory:
            directory = Path(directory)
            source = directory / "source.prism"
            with ZipFile(source, "w") as archive:
                def write(path, payload):
                    archive.writestr(path, json.dumps(payload))

                write("document.json", {"sheets": {"data": ["raw"], "analyses": ["fit"], "graphs": ["chart"]}})
                write("data/sheets/raw/sheet.json", {"title": "Raw", "table": {
                    "uid": "raw-table", "format": "column", "dataFormat": "y_single", "dataSets": ["raw-y"]}})
                write("data/sets/raw-y.json", {"title": "Values"})
                archive.writestr("data/tables/raw-table/data.csv", "1\n2\n")
                write("analyses/fit/sheet.json", {"title": "Original fit", "analysisClass": "UNKNOWN",
                                                 "resultSheets": [{"uid": "curve"}]})
                write("analyses/fit/result_sheets/curve.json", {"name": "Curve", "dataSheet": "curve-sheet"})
                write("data/sheets/curve-sheet/sheet.json", {"table": {
                    "uid": "curve-table", "format": "view", "dataFormat": "y_single", "xDataSetFormat": "series",
                    "xDataSet": "curve-x", "dataSets": ["curve-y"]}})
                write("data/sets/curve-x.json", {"title": "Dose", "replicates": [
                    {"@class": "SeriesReplicate", "startValue": .2, "interval": .4}]})
                write("data/sets/curve-y.json", {"title": "Treatment"})
                write("data/tables/curve-table/content.json", {"numberOfColumns": 1, "numberOfRows": 2})
                archive.writestr("data/tables/curve-table/data.csv", "1\n2\n")
                write("graphs/chart/sheet.json", {"title": "Original graph", "inputDataSets": ["curve-y"]})
            self.assertEqual(list(load_tables(source)), ["Raw"])
            tables = load_tables(source, restore_legacy=True)
            self.assertIn("Imported result · Original fit · Curve", tables)
            self.assertIn("Recalculation unavailable", tables["Raw"].attrs["import_warnings"][0])
            project = directory / "roundtrip.alab"
            save_project(project, {name: Dataset(frame) for name, frame in tables.items()})
            restored = load_project(project)["Imported graph · Original graph"]
            method, settings = restored.analyses[0]
            self.assertEqual(method, SAVED_XY)
            self.assertEqual(settings[LEGACY_TITLE], "Original graph")
            plot = analyse(method, restored.frame(), settings)
            axes = plot.figure.axes[0]
            self.assertEqual(axes.get_title(), "Original graph")
            self.assertEqual(axes.get_xlabel(), "Dose")
            self.assertAlmostEqual(axes.lines[0].get_xdata()[1], .6)
            self.assertEqual(list(axes.lines[0].get_ydata()), [1, 2])
