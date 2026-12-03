"""Synthetic compatibility contracts for editable hierarchical ZIP imports."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import numpy as np
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.colors import to_hex
from matplotlib.container import ErrorbarContainer

from analisi.analysis_chain import result_frame
from analisi.data import Dataset, load_project, load_tables, save_project
from analisi.hierarchical_style import describe_hierarchical_artists
from analisi.i18n import ui
from analisi.presentation import apply_style
from analisi.result_display import DIGITS, P_STYLE
from analisi.legacy_recipes import restore_recipe
from analisi.workbench import analyse
from tests.test_legacy_recipes import source, var


def fixture():
    frame = pd.DataFrame({"Label": ["a", "b", "c", "d"], "A": [1., 4., 9., 2.],
                          "B": [3., 6., 4., 5.], "C": [2., 5., 5., 8.]})
    content = {
        "data": {"inputType": "ROWS_COLUMNS", "variables": [var(c) for c in "ABC"],
                 "label": {"type": "VARIABLE", "variable": var("label")}},
        "calc": {"columnTransform": "NONE", "rowTransform": "CENTER",
                 "distance": {"type": "EUCLIDIAN", "value": 2.0}, "linkage": "COMPLETE"},
        "defineClusters": {"rows": {"method": "NONE", "clusterCount": 2, "cutoffHeight": 1.},
                           "columns": {"method": "NUMBER_OF_CLUSTERS", "clusterCount": 2,
                                       "cutoffHeight": 1.}},
        "report": {"standardizedData": True, "distanceMatrix": True, "mergeMap": False,
                   "copheneticDistanceMatrix": False, "copheneticCorrelation": False,
                   "outputFullMatrix": False},
        "graph": {"plots": ["HEATMAP"]},
    }
    return source("HIERARCHICAL_CLUSTERING", "0.0.0", content, frame,
                  {**{c: [c] for c in "ABC"}, "label": ["Label"]})


def write_project(path, *, heatmap_sheet=None, graphs=(), row_only=False, evaluation=None, saved_groups=None,
                  distance_views=(), plots=None, generated_evaluation=False, request_evaluation=True, uncached_views=(), cache_present=True):
    """Write only synthetic content, including an independently saved result view."""
    sheet, parameters, sources = fixture()
    frame = sources["source"]
    content = parameters["content"]
    with ZipFile(path, "w") as archive:
        def write(name, obj):
            archive.writestr(name, json.dumps(obj))
        sheets = {"data": ["source"], "analyses": ["tree"]}
        if row_only:
            content["data"]["inputType"] = "ROWS"
            content["defineClusters"]["columns"] = {"method": "NONE"}
            content["graph"]["plots"] = ["DENDROGRAM", "HEATMAP"]
        if saved_groups is not None:
            content["defineClusters"]["rows"] = {"method": "NUMBER_OF_CLUSTERS", "clusterCount": len(saved_groups)}
            write("analyses/tree/results.json", {"content": {"rows": {"clusters": [
                {"points": [{"idx": row} for row in group]} for group in saved_groups
            ]}}})
        if plots is not None:
            content["graph"]["plots"] = plots
        if heatmap_sheet is not None:
            graphs = (*graphs, ("heatmap", "heatmap-data", heatmap_sheet))
        if graphs:
            sheets["graphs"] = [uid for uid, _, _ in graphs]
            sheet["graphs"] = [{"settings": {"uid": uid, "graph": {"dataSheet": source}}}
                               for uid, source, _ in graphs]
            for uid, _, document in graphs:
                write(f"graphs/{uid}/sheet.json", document)
        if evaluation:
            if request_evaluation:
                content["graph"]["plots"].append(evaluation.replace(" ", "_").upper())
            sheets.setdefault("graphs", []).extend(("evaluation", "another-graph"))
            view = {"uid": "evaluation-view", "name": f"{evaluation} (rows)",
                    "dataSheet": "evaluation-result", "graphId": 7}
            for uid, internal_id in (("evaluation", 7), ("another-graph", 9)):
                graph = {"uid": uid, "fenID": internal_id, "title": f"Plot {internal_id}",
                         "inputDataSets": ["evaluation-y"]}
                if generated_evaluation:
                    graph.update({"@class": "FENGraphSheet", "inputDataSets": [], "isAutoCreated": True})
                    if uid == "evaluation":
                        graph["title"] = f"{view['name']}: Imported clustering"
                write(f"graphs/{uid}/sheet.json", graph)
            if generated_evaluation:
                view["graphDefaults"] = {"type": "binary"}
            write("analyses/tree/result_sheets/evaluation-view.json", view)
            label, mode, values = {
                "Elbow plot": ("WCSS", "y_single", "1,40\n2,25\n3,3\n"),
                "Silhouette plot": ("Silhouette score", "y_single", "1,0\n2,0.7\n3,0.4\n"),
                "Gap plot": ("Gap statistics", "y_sd", "1,-0.2,0.05\n2,0.4,0.1\n3,0.6,0.2\n"),
            }[evaluation]
            write("data/sheets/evaluation-result/sheet.json", {"table": {"uid": "evaluation-table", "format": "xy",
                  "dataFormat": mode, "xDataSetFormat": "y_single", "xDataSet": "evaluation-x",
                  "dataSets": ["evaluation-y"]}})
            write("data/sets/evaluation-x.json", {"title": "Number of clusters"})
            write("data/sets/evaluation-y.json", {"title": label})
            archive.writestr("data/tables/evaluation-table/data.csv", values)
        empty_results = []
        for i, (name, graph_id) in enumerate(uncached_views):
            key = f"empty-{i}"
            metrics = name.startswith(("Elbow", "Silhouette"))
            table = {"uid": key, "format": "xy" if metrics else "multivariable",
                     "dataFormat": "y_single", "dataSets": ["A"]}
            if metrics:
                table.update(xDataSet="B", xDataSetFormat="y_single")
            write(f"data/sheets/{key}/sheet.json", {"uid": key, "table": table})
            if cache_present:
                archive.writestr(f"data/tables/{key}/data.csv", "")
            write(f"analyses/tree/result_sheets/{key}.json",
                  {"uid": key, "dataSheet": key, "graphId": graph_id, "name": name})
            empty_results.append({"uid": key})
            sheets.setdefault("graphs", []).append(key)
            binding = {"inputDataSets": [], "isAutoCreated": True} if cache_present else {"inputDataSets": ["A"]}
            write(f"graphs/{key}/sheet.json", {"uid": key, "@class": "FENGraphSheet", **binding,
                                              "title": f"Chart {i}", "fenID": graph_id})
        write("document.json", {"sheets": sheets})
        write("data/sheets/source/sheet.json", {"title": "Expression", "table": {
            "uid": "matrix", "format": "multivariable", "dataFormat": "y_single",
            "dataSets": ["label", "A", "B", "C"]}})
        for uid, name in [("label", "Label"), *[(c, c) for c in "ABC"]]:
            write(f"data/sets/{uid}.json", {"title": name})
        archive.writestr("data/tables/matrix/data.csv", frame.to_csv(index=False, header=False))
        result_sheets = [{"uid": "cached"}, *empty_results]
        for key, name, data_uid, graph_id in distance_views:
            result_sheets.append({"uid": key})
            write(f"analyses/tree/result_sheets/{key}.json",
                  {"uid": key, "name": name, "dataSheet": data_uid, "graphId": graph_id})
        if evaluation:
            result_sheets.append({"uid": "evaluation-view"})
        write("analyses/tree/sheet.json", {**sheet, "title": "Imported clustering", "resultSheets": result_sheets})
        write("analyses/tree/parameters.json", parameters)
        write("analyses/tree/result_sheets/cached.json", {"name": "Original values", "dataSheet": "cached-sheet",
                                                        "isVisible": True})
        write("data/sheets/cached-sheet/sheet.json", {"table": {
            "uid": "cached-table", "format": "view", "dataFormat": "y_single", "dataSets": ["cached-y"]}})
        write("data/sets/cached-y.json", {"title": "Archived"})
        archive.writestr("data/tables/cached-table/data.csv", "101\n202\n")


class HierarchicalRecipeTests(unittest.TestCase):
    def test_standalone_tree_imports_the_style_of_the_axis_orthogonal_to_distance(self):
        distance = {"orientation": "horizontal", "segments": [{
            "@class": "LinearAxisSegment", "lowerLimit": 0, "upperLimit": 10,
            "interval": 2, "startTicksValue": 0, "ticksVisibility": "all",
            "labelsSettings": {"isVisible": True}}]}
        leaves = {"orientation": "vertical", "segments_ext": [{
            "@class": "CategoricalAxisSegment", "labelsFormat": "values", "startLevelIndex": 1,
            "levelsIntervalFixed": True, "levelsInterval": 2, "labelsSettings": {
                "isVisible": True, "rotationAngle": 90, "textColor": "#121212ff",
                "font": {"family": "DejaVu Sans", "size": 11, "weight": "bold"}}}]}
        sheet = {"uid": "tree-view", "graph": {"dataSheet": "tree-data", "axisX": distance, "axisY": leaves,
                 "gdoSettingsExt": {"dendrogram": {
                     "@class": "DendrogramFigure::Settings", "branchesLink": "/rows/dendrogram"}}}}
        with TemporaryDirectory() as directory:
            source = Path(directory) / "tree.prismt"
            for mode in ("values", "levels"):
                with self.subTest(labels_format=mode):
                    leaves["segments_ext"][0]["labelsFormat"] = mode
                    write_project(source, row_only=True, graphs=(("tree-view", "tree-data", sheet),))
                    dataset = Dataset(load_tables(source, restore_legacy=True)["Expression"])
                    method, options = dataset.analyses[0]
                    self.assertEqual(options["Dendrogram orientation"], "Horizontal")
                    result = analyse(method, dataset.frame(), options)
                    apply_style(result.figure, dataset.graph_styles[0])
                    tree = describe_hierarchical_artists(result.figure)["row"]
                    axis = tree["axes"]
                    self.assertEqual(axis.get_xlim(), (0, 10))
                    np.testing.assert_allclose(axis.get_yticks(), [1.5, 3.5])
                    self.assertEqual([tick.get_text() for tick in axis.get_yticklabels()],
                                     [dataset.frame()["Label"].iloc[tree["leaf_order"][i]] for i in (1, 3)])
                    for tick in axis.get_yticklabels():
                        self.assertEqual((tick.get_color(), tick.get_rotation(), tick.get_fontsize()), ("#121212", 90, 11))
                        self.assertEqual(tick.get_fontweight(), "bold")

    def test_saved_category_colors_follow_cluster_membership_in_native_order(self):
        tree = {"uid": "tree-view", "title": "Branches", "graph": {
            "dataSheet": "tree-data", "gdoSettingsExt": {"dendrogram": {
                "@class": "DendrogramFigure::Settings", "uid": "clusters",
                "branchesLink": "/rows/dendrogram", "isColorLegendEnabled": True,
                "clustersLink": "/rows/clusters",
                "colormap": {"@class": "CategoricalColormap", "colorArrayType": "dataLines",
                             "colorsTransparencyPercent": 0, "outlierColor": "#202030ff",
                             "colors": {"0": "#a02010ff", "1": "#208040ff"}},
                "linesStrokeSettings": {"strokeThickness": 2.0}}}}}
        tree["graph"]["legends"] = [{
            "@class": "CategoricalSymbolsLegend", "colorSettings": ["clusters"],
            "title": {"text": {"string": "Study groups"}},
            "children": [
                {"@class": "SymbolLegend", "symbolFillColor": "#a02010ff", "title": {"text": {"string": "Saved A"}}},
                {"@class": "SymbolLegend", "symbolFillColor": "#208040ff", "title": {"text": {"string": "Saved B"}}},
            ],
        }]
        with TemporaryDirectory() as directory:
            source = Path(directory) / "tree.prismt"
            graphs = (("tree-view", "tree-data", tree),)
            write_project(source, row_only=True, graphs=graphs, saved_groups=[[2], [0, 1, 3]])
            data = Dataset(load_tables(source, restore_legacy=True)["Expression"])
            method, options = data.analyses[0]
            fitted = analyse(method, data.frame(), options)
            self.assertEqual(fitted.tables["Assignments"]["Cluster"].tolist(), [2, 2, 1, 2])
            style = data.graph_styles[0]["hierarchical"]["row"]
            self.assertEqual(style["palette"], ["#a02010", "#208040"])
            apply_style(fitted.figure, data.graph_styles[0])
            colors = describe_hierarchical_artists(fitted.figure)["row"]["branches"].get_colors()
            self.assertEqual([to_hex(color) for color in colors], ["#208040", "#208040", "#202030"])
            bar, = fitted.figure.legends
            self.assertEqual(bar.get_title().get_text(), "Study groups")
            self.assertEqual([item.get_text() for item in bar.get_texts()], ["Saved A", "Saved B"])
            self.assertEqual([to_hex(line.get_color()) for line in bar.legend_handles], ["#a02010", "#208040"])
            self.assertEqual(style["legend_entries"], [{"group": 1, "label": "Saved A"},
                                                       {"group": 2, "label": "Saved B"}])

            write_project(source, row_only=True, graphs=graphs, saved_groups=[[2, 1], [0, 1, 3]])
            invalid = Dataset(load_tables(source, restore_legacy=True)["Expression"])
            fallback = invalid.graph_styles[0]["hierarchical"]["row"]
            self.assertEqual(fallback, {"width": 2.})

    def test_uncached_graph_sheets_keep_their_order_axis_and_link_after_reopening(self):
        from trama_qt.project import Project, compute

        views = (("Elbow plot (rows)", 7), ("Elbow plot (columns)", 8),
                 ("Silhouette plot (rows)", 9), ("Silhouette plot (columns)", 10),
                 ("Heatmap of distances (rows)", 11), ("Heatmap of distances (columns", 12))
        with TemporaryDirectory() as directory:
            source = Path(directory) / "study.prism"
            saved = Path(directory) / "study.alab"
            write_project(source, plots=["DENDROGRAM", "ELBOW_PLOT", "SILHOUETTE_PLOT", "DISTANCES"],
                          uncached_views=views)
            project = Project()
            project.load(source)
            ids = [r.uid for r in project.runs]
            project.save(saved)
            project = Project()
            project.load(saved)
            parent, *children = project.runs
            self.assertEqual([r.uid for r in project.runs], ids)
            self.assertEqual([r.name for r in children], [f"Chart {i}" for i in range(6)])
            parent.result = compute(parent, project.input_frame(parent))
            for i, child in enumerate(children):
                axis = ("Row", "Column")[i % 2]
                self.assertEqual(child.source.analysis_id, parent.uid)
                self.assertEqual(child.source.table, f"{axis} Merges")
                self.assertEqual(child.options["Hierarchy axis"], axis + "s")
                result = compute(child, project.input_frame(child))
                plot = result.figure.axes[0]
                if i < 4:
                    report, column = ("Elbow data", "WCSS") if i < 2 else ("Silhouette data", "Mean silhouette")
                    expected = parent.result.tables[f"{axis} {report}"][column]
                    np.testing.assert_allclose(plot.lines[0].get_ydata(), expected)
                else:
                    matrix = plot.images[0].get_array()
                    self.assertEqual(matrix.shape, (4, 4) if i == 4 else (3, 3))
                    np.testing.assert_allclose(matrix, matrix.T)

    def test_missing_result_cache_recovers_explicit_graph_and_reads_remaining_results(self):
        with TemporaryDirectory() as directory:
            source = Path(directory) / "study.prism"
            write_project(source, plots=["DENDROGRAM", "ELBOW_PLOT"], cache_present=False,
                          uncached_views=(("Elbow plot (rows)", 5), ("Elbow plot (columns)", 6)))
            dataset = Dataset(load_tables(source, restore_legacy=True)["Expression"])
            self.assertEqual([(opts["Graph output"], opts.get("Hierarchy axis")) for _, opts in dataset.analyses],
                             [("Dendrogram", None), ("Elbow plot", "Rows"), ("Elbow plot", "Columns")])

    def test_uncached_graph_rejects_an_ambiguous_source_and_an_unrequested_plot(self):
        with TemporaryDirectory() as directory:
            source = Path(directory) / "study.prism"
            write_project(source, plots=["DENDROGRAM", "ELBOW_PLOT"], uncached_views=(
                ("Elbow plot (rows)", 7), ("Elbow plot (columns)", 7), ("Heatmap of distances (rows)", 8)))
            dataset = Dataset(load_tables(source, restore_legacy=True)["Expression"])
            self.assertEqual([method for method, _ in dataset.analyses], ["Hierarchical clustering"])

    def test_legacy_elbow_graph_links_only_to_its_numbered_result_view(self):
        with TemporaryDirectory() as directory:
            source = Path(directory) / "elbow.prismt"
            write_project(source, row_only=True, evaluation="Elbow plot")
            sheets = load_tables(source, restore_legacy=True)
            dataset = Dataset(sheets["Expression"])
            self.assertEqual(len(dataset.analyses), 2)
            self.assertIn("Imported graph · Plot 9", sheets)
            self.assertNotIn("Imported graph · Plot 7", sheets)
            method, options = dataset.analyses[1]
            self.assertEqual(method, "Hierarchy graph")
            self.assertEqual(options["Legacy sheet title"], "Plot 7")
            self.assertEqual(dataset.analysis_sources[1].analysis_id, dataset.analysis_ids[0])
            parent_method, parent_options = dataset.analyses[0]
            primary = analyse(parent_method, dataset.frame(), parent_options)
            child = analyse(method, result_frame(primary, "Merges"), options)
            np.testing.assert_allclose(child.figure.axes[0].lines[0].get_ydata(),
                                       primary.tables["Elbow data"]["WCSS"])

    def test_legacy_silhouette_links_only_the_identified_graph_and_recalculates(self):
        with TemporaryDirectory() as directory:
            source = Path(directory) / "silhouette.prismt"
            write_project(source, row_only=True, evaluation="Silhouette plot")
            sheets = load_tables(source, restore_legacy=True)
            dataset = Dataset(sheets["Expression"])
            self.assertIn("Imported graph · Plot 9", sheets)
            self.assertNotIn("Imported graph · Plot 7", sheets)
            self.assertEqual(len(dataset.analyses), 2)
            method, options = dataset.analyses[1]
            self.assertEqual(method, "Hierarchy graph")
            self.assertEqual(options["Graph output"], "Silhouette plot")
            self.assertEqual(options["Hierarchy axis"], "Rows")
            self.assertEqual(dataset.analysis_sources[1].analysis_id, dataset.analysis_ids[0])
            primary = analyse(dataset.analyses[0][0], dataset.frame(), dataset.analyses[0][1])
            expected = primary.tables["Silhouette data"]["Mean silhouette"]
            child = analyse(method, result_frame(primary, "Merges"), options)
            np.testing.assert_allclose(child.figure.axes[0].lines[0].get_ydata(), expected)
            self.assertTrue(np.isnan(expected.iloc[0]))

    def test_legacy_generated_silhouette_can_link_without_an_explicit_dataset(self):
        with TemporaryDirectory() as directory:
            source = Path(directory) / "silhouette.prismt"
            write_project(source, evaluation="Silhouette plot", generated_evaluation=True)
            sheets = load_tables(source, restore_legacy=True)
            dataset = Dataset(sheets["Expression"])
            links = [(index, options) for index, (method, options) in enumerate(dataset.analyses)
                     if method == "Hierarchy graph" and options["Graph output"] == "Silhouette plot"]
            (index, options), = links
            self.assertEqual(options["Legacy sheet title"], "Silhouette plot (rows): Imported clustering")
            self.assertEqual(dataset.analysis_sources[index].table, "Row Merges")
            self.assertEqual(dataset.analysis_sources[index].analysis_id, dataset.analysis_ids[0])
            self.assertIn("Graph unavailable for Plot 9.", " ".join(sheets["Expression"].attrs["import_warnings"]))

    def test_generated_hierarchy_gap_preserves_the_saved_reference_and_error_bars(self):
        with TemporaryDirectory() as directory:
            source = Path(directory) / "gap.prismt"
            write_project(source, evaluation="Gap plot", generated_evaluation=True, request_evaluation=False)
            tables = load_tables(source, restore_legacy=True)
            points = tables["Imported graph · Gap plot (rows): Imported clustering"]
            np.testing.assert_allclose(points[["X", "Y", "Y minus", "Y plus"]],
                                       [[1, -0.2, 0.05, 0.05], [2, 0.4, 0.1, 0.1], [3, 0.6, 0.2, 0.2]])
            method, options = points.attrs["legacy_recipes"][0]
            self.assertEqual(method, "Imported XY graph")
            note = options["Legacy import notes"]
            with patch("analisi.i18n._active", "en"):
                self.assertIn("Saved Gap values", ui(note))
            with patch("analisi.i18n._active", "it"):
                self.assertIn("Valori Gap e barre d’errore salvati", ui(note))
            result = analyse(method, points, options)
            bars, = [item for item in result.figure.axes[0].containers if isinstance(item, ErrorbarContainer)]
            errors, = bars.lines[2]
            np.testing.assert_allclose(errors.get_segments(), [
                [[1, -0.25], [1, -0.15]], [[2, 0.3], [2, 0.5]], [[3, 0.4], [3, 0.8]],
            ])
            self.assertNotIn("Imported graph · Plot 9", tables)
            self.assertEqual(len(Dataset(tables["Expression"]).analyses), 1)

    def test_generated_hierarchy_gap_links_to_the_live_parent_after_saving(self):
        from analisi.hierarchical_gap import COMPONENT_REFERENCE, GAP_DATA, GAP_REFERENCE, GAP_SD, GAP_SEED
        from trama_qt.project import Project, compute

        with TemporaryDirectory() as directory:
            source = Path(directory) / "gap.prismt"
            saved = Path(directory) / "gap.alab"
            write_project(source, evaluation="Gap plot", generated_evaluation=True)
            project = Project()
            project.load(source)
            self.assertNotIn("Imported graph · Gap plot (rows): Imported clustering", project.tables)
            original, = [run for run in project.runs if run.method == "Hierarchical clustering"]
            linked, = [run for run in project.runs if run.method == "Hierarchy graph"]
            self.assertEqual(linked.source.analysis_id, original.uid)
            project.save(saved)
            project = Project()
            project.load(saved)
            parent, = [run for run in project.runs if run.uid == original.uid]
            graph, = [run for run in project.runs if run.uid == linked.uid]
            self.assertEqual(graph.source.table, "Row Merges")
            self.assertEqual(graph.options["Hierarchy axis"], "Rows")
            self.assertEqual(parent.options[GAP_REFERENCE], COMPONENT_REFERENCE)
            self.assertEqual(parent.options[GAP_SEED], 1)
            self.assertTrue(parent.options[GAP_DATA])

            before = project.input_frame(parent)
            after = before.copy()
            after.loc[1, "A"] += 5.
            parent.result = compute(parent, before)
            initial = parent.result.tables["Row Gap data"]["Gap"].to_numpy()
            parent.result = compute(parent, after)
            table = parent.result.tables["Row Gap data"]
            self.assertFalse(np.allclose(table["Gap"], initial))
            with patch("analisi.hierarchical_workbench.gap_data", side_effect=AssertionError("duplicate simulation")):
                result = compute(graph, project.input_frame(graph))
            bars, = result.figure.axes[0].containers
            np.testing.assert_allclose(np.asarray(bars.lines[0].get_ydata(), dtype=float), table["Gap"])
            errors, = bars.lines[2]
            np.testing.assert_allclose(np.asarray(errors.get_segments())[:, :, 1],
                                       np.column_stack((table["Gap"] - table[GAP_SD],
                                                        table["Gap"] + table[GAP_SD])))

    def test_saved_heatmap_is_an_independent_view_of_the_live_tree(self):
        tree = {"uid": "tree-view", "title": "Branches", "graph": {
            "dataSheet": "tree-data",
            "axisY": {"orientation": "vertical", "title": {"isVisible": False},
                      "segments": [{"@class": "LinearAxisSegment",
                "lowerLimit": 0, "upperLimit": 12, "interval": 2, "startTicksValue": 0}]},
            "gdoSettingsExt": {"dendrogram": {
                "@class": "DendrogramFigure::Settings", "branchesLink": "/rows/dendrogram",
                "colormap": {"@class": "SingleColormap", "color": "#315C80ff"},
                "linesStrokeSettings": {"strokeThickness": 2.5, "strokeStyle": "dashed"}}}}}
        heat = {"uid": "heatmap", "title": "Matrix", "graph": {
            "dataSheet": "heatmap-data", "gdoSettingsExt": {"heatmap": {
                "@class": "HeatmapFigure::Settings", "isColorLegendEnabled": False}}}}
        wrong = deepcopy(heat)
        wrong.update(uid="unrelated", title="Unrelated matrix")
        with TemporaryDirectory() as directory:
            source = Path(directory) / "original.prismt"
            write_project(source, graphs=(("tree-view", "tree-data", tree),
                                          ("unrelated", "different-data", wrong)), heatmap_sheet=heat,
                          row_only=True)
            input_frame = load_tables(source, restore_legacy=True)["Expression"]
            warnings = " ".join(input_frame.attrs.get("import_warnings", []))
            self.assertIn("Unrelated matrix", warnings)
            self.assertNotIn("Graph unavailable for Matrix.", warnings)
            self.assertNotIn("Graph unavailable for Branches.", warnings)
            dataset = Dataset(input_frame)
            self.assertEqual([method for method, _ in dataset.analyses],
                             ["Hierarchical clustering", "Hierarchy graph"])
            self.assertEqual(dataset.analysis_sources[1].analysis_id, dataset.analysis_ids[0])
            self.assertEqual(dataset.analysis_sources[1].table, "Merges")
            self.assertEqual(dataset.analyses[1][1]["Legacy sheet title"], "Matrix")
            target = Path(directory) / "edited.alab"
            save_project(target, {"Expression": dataset})
            loaded = load_project(target)["Expression"]
            self.assertEqual(loaded.analyses, dataset.analyses)
            self.assertEqual(loaded.graph_styles, dataset.graph_styles)
            self.assertEqual(loaded.analysis_sources, dataset.analysis_sources)
            method, options = loaded.analyses[0]
            primary = analyse(method, loaded.frame(), options)
            apply_style(primary.figure, loaded.graph_styles[0])
            branch = describe_hierarchical_artists(primary.figure)["row"]
            self.assertEqual(branch["axes"].get_ylim(), (0., 12.))
            self.assertFalse(branch["axes"].yaxis.label.get_visible())
            self.assertTrue(any(label.get_visible() for label in branch["axes"].get_yticklabels()))
            self.assertEqual(to_hex(branch["branches"].get_colors()[0]), "#315c80")

            def raster(result):
                with patch("analisi.hierarchical_workbench.hierarchical",
                           side_effect=AssertionError("A view must reuse the fitted tree")):
                    method, options = loaded.analyses[1]
                    view = analyse(method, result_frame(result, "Merges"), options)
                apply_style(view.figure, loaded.graph_styles[1])
                artists = describe_hierarchical_artists(view.figure)
                self.assertFalse(artists["heatmap"]["colorbar"].ax.get_visible())
                return np.asarray(artists["heatmap"]["image"].get_array())

            before = raster(primary)
            edited = loaded.frame()
            edited.loc[0, "A"] = 25.
            after = raster(analyse(method, edited, options))
            self.assertEqual(before.shape, (4, 3))
            self.assertFalse(np.allclose(before, after))

    def test_imported_heatmap_style_follows_the_linked_graph_and_roundtrips(self):
        sheet = {"uid": "heatmap", "graph": {
            "dataSheet": "heatmap-data",
            "components": [{"@class": "DendrogramGraphComponent", "levelsSourceType": "rows",
                            "branchesLink": "/rows/dendrogram", "isVisible": True,
                            "colormap": {"@class": "SingleColormap", "color": "#2A7744ff"},
                            "linesStrokeSettings": {"strokeThickness": 1.5, "strokeStyle": "solid"},
                            "axis": {"orientation": "horizontal", "segments": [{
                                "@class": "LinearAxisSegment", "lowerLimit": 0, "upperLimit": 10,
                                "interval": 2, "startTicksValue": 0, "isReversed": True,
                                "ticksVisibility": "all", "labelsSettings": {"isVisible": True}}]}}],
            "gdoSettingsExt": {"heatmap": {
                "@class": "HeatmapFigure::Settings", "isColorLegendEnabled": False,
                "colormap": {"@class": "GradientColormap", "colorScheme": "Viridis",
                             "colorsTransparencyPercent": 0}}}}}
        with TemporaryDirectory() as directory:
            source = Path(directory) / "import.prism"
            write_project(source, heatmap_sheet=sheet)
            dataset = Dataset(load_tables(source, restore_legacy=True)["Expression"])
            saved = Path(directory) / "restored.alab"
            save_project(saved, {"Expression": dataset})
            restored = load_project(saved)["Expression"]
            self.assertEqual(restored.graph_styles, dataset.graph_styles)
            method, options = restored.analyses[0]
            before = analyse(method, restored.frame(), options)
            result = analyse(method, restored.frame(), options)
            apply_style(result.figure, restored.graph_styles[0])
            artists = describe_hierarchical_artists(result.figure)
            for color in artists["row"]["branches"].get_colors():
                self.assertEqual(to_hex(color), "#2a7744")
            np.testing.assert_allclose(artists["row"]["branches"].get_linewidths(), [1.5])
            axis = artists["row"]["axes"]
            self.assertEqual(axis.get_xlim(), (10., 0.))
            self.assertTrue(axis.axison)
            FigureCanvasAgg(axis.figure).draw()
            in_range = [t.label1.get_text() for t in axis.xaxis.get_major_ticks()
                        if 0 <= t.get_loc() <= 10 and t.label1.get_visible()]
            self.assertEqual(in_range, ["0", "2", "4", "6", "8", "10"])
            self.assertFalse(artists["heatmap"]["colorbar"].ax.get_visible())
            pd.testing.assert_frame_equal(before.tables["Row Merges"], result.tables["Row Merges"])

            segment = sheet["graph"]["components"][0]["axis"]["segments"][0]
            segment.pop("labelsSettings")  # Available limits alone cannot establish label visibility.
            segment.update(lowerLimit=1, startTicksValue=1)
            write_project(source, heatmap_sheet=sheet)
            offset = Dataset(load_tables(source, restore_legacy=True)["Expression"])
            distance = offset.graph_styles[0]["hierarchical"]["row"]["distance"]
            self.assertEqual(distance, {"minimum": 1., "maximum": 10., "reversed": True})

            sheet["graph"]["dataSheet"] = "another-table"
            write_project(source, heatmap_sheet=sheet)
            unlinked = Dataset(load_tables(source, restore_legacy=True)["Expression"])
            self.assertEqual(unlinked.graph_styles, {})
            self.assertEqual(unlinked.analyses[0][0], "Hierarchical clustering")

    def test_imported_colorbar_matches_only_its_own_heatmap_and_range_remains_automatic(self):
        legend = {"@class": "GradientColorLegend", "colorSettings": ["matrix-color"],
                  "orientation": "horizontal", "isReversedDirection": True,
                  "title": {"dockPosition": "above", "isVisible": True,
                            "text": {"string": "Log2($)", "formatting": [
                                {"range": "3", "attributes": {"baseline": "subscript"}}]}},
                  "labelsSettings": {"isVisible": True, "textColor": "#25533fff",
                                     "font": {"family": "DejaVu Sans", "size": 12}},
                  "scaleRange": {"from": 0, "to": 7}}
        unrelated = {**legend, "colorSettings": ["different-color"], "title": {"isVisible": False}}
        heatmap = {"@class": "HeatmapFigure::Settings", "uid": "matrix-color", "isColorLegendEnabled": True}
        sheet = {"uid": "heatmap", "graph": {"dataSheet": "heatmap-data", "legends": [unrelated, legend],
                 "gdoSettingsExt": {"heatmap": heatmap}}}
        with TemporaryDirectory() as directory:
            source = Path(directory) / "matrix.prism"
            write_project(source, heatmap_sheet=sheet)
            dataset = Dataset(load_tables(source, restore_legacy=True)["Expression"])
            method, options = dataset.analyses[0]
            style = dataset.graph_styles[0]
            frame = dataset.frame()
            frame.loc[0, "A"] += 140
            figure = analyse(method, frame, options).figure
            matrix = describe_hierarchical_artists(figure)["heatmap"]
            automatic_range = matrix["image"].get_clim()
            apply_style(figure, style)
            bar = describe_hierarchical_artists(figure)["heatmap"]["colorbar"]
            self.assertEqual(bar.ax.get_title(), "Log₂($)")
            self.assertFalse(bar.ax.title.get_parse_math())
            self.assertEqual(bar.orientation, "horizontal")
            self.assertTrue(bar.ax.xaxis.get_inverted())
            self.assertEqual(matrix["image"].get_clim(), automatic_range)
            tick = bar.ax.get_xticklabels()[0]
            self.assertEqual(tick.get_fontsize(), 12)
            self.assertEqual(tick.get_fontfamily(), ["DejaVu Sans"])
            self.assertEqual(tick.get_color(), "#25533f")

    def test_matrix_labels_survive_a_single_tree_import_and_reopen(self):
        column = {"@class": "CategoricalAxisSegment", "labelsFormat": "values",
                  "labelsSettings": {"rotationAngle": 90, "textColor": "#893023ff",
                                     "font": {"family": "DejaVu Sans", "size": 11, "weight": "bold"}},
                  "startLevelIndex": 1, "levelsIntervalFixed": True, "levelsInterval": 2}
        sheet = {"uid": "heatmap", "graph": {"dataSheet": "heatmap-data",
                 "axisX": {"orientation": "horizontal", "segments_ext": [column]},
                 "gdoSettingsExt": {"heatmap": {"@class": "HeatmapFigure::Settings"}}}}
        with TemporaryDirectory() as directory:
            source = Path(directory) / "matrix.prism"
            saved = Path(directory) / "matrix.alab"
            write_project(source, heatmap_sheet=sheet, row_only=True)
            dataset = Dataset(load_tables(source, restore_legacy=True)["Expression"])
            save_project(saved, {"Expression": dataset})
            for current in (dataset, load_project(saved)["Expression"]):
                (fit_method, fit_options), (view_method, view_options) = current.analyses
                fit = analyse(fit_method, current.frame(), fit_options)
                figure = analyse(view_method, result_frame(fit, "Merges"), view_options).figure
                apply_style(figure, current.graph_styles[1])
                artists = describe_hierarchical_artists(figure)
                self.assertNotIn("column", artists)
                label, = artists["heatmap"]["axes"].get_xticklabels()
                self.assertEqual((label.get_text(), label.get_rotation(), label.get_fontsize()), ("B", 90, 11))
                self.assertEqual(label.get_fontfamily(), ["DejaVu Sans"])
                self.assertEqual(label.get_fontweight(), "bold")
                self.assertEqual(label.get_color(), "#893023")

    def converted(self, args=None):
        args = fixture() if args is None else args
        found = restore_recipe(*args)
        self.assertIsNotNone(found, "The supported hierarchical recipe must be editable.")
        _, method, options = found
        return args[2]["source"], method, options

    def test_dual_axis_centering_reports_and_exact_small_tree(self):
        frame, method, options = self.converted()
        self.assertEqual(options["Direction"], "Rows and columns")
        self.assertEqual(options["Scale rows"], "Center")
        self.assertEqual(options["Scale columns"], "None")
        self.assertEqual(options["Row cut"], "No cut")
        self.assertEqual(options["Column cut"], "Count")
        self.assertEqual(options["Column clusters"], 2)
        self.assertEqual(options["Graph output"], "Heat map")
        self.assertEqual(options["Matrix format"], "Lower triangle")
        result = analyse(method, frame, options)
        expected = [[-1, 1, 0], [-1, 1, 0], [3, -2, -1], [-3, 0, 3]]
        np.testing.assert_allclose(result.tables["Scaled data"], expected)
        self.assertNotIn("Row Assignments", result.tables)
        self.assertEqual(result.tables["Column Assignments"]["Cluster"].tolist(), [1, 2, 2])
        np.testing.assert_allclose(result.tables["Row Merges"]["Distance"], [0, np.sqrt(14), np.sqrt(56)])
        np.testing.assert_allclose(result.tables["Column Merges"]["Distance"], [np.sqrt(12), np.sqrt(54)])
        distance = result.tables["Column Distance matrix"]
        np.testing.assert_allclose([distance.iat[1, 0], distance.iat[2, 0], distance.iat[2, 1]],
                                   np.sqrt([42, 54, 12]))
        self.assertTrue(np.isnan(distance.iat[0, 1]))
        self.assertEqual(len(result.figure.axes), 4)

    def test_restores_significant_digits_of_imported_clustering_tables(self):
        args = fixture()
        args[1]["content"]["output"] = {"significantDigitCount": 4,
                                         "pValueStyle": {"type": "P_VALUE_STYLE_GP"}}
        _, _, options = self.converted(args)
        self.assertEqual(options[DIGITS], 4)
        self.assertNotIn(P_STYLE, options)

    def test_imported_distances_recalculate_in_both_directions(self):
        for saved, native in (("MANHATTAN", "cityblock"), ("COSINE", "cosine"), ("PEARSON", "correlation")):
            with self.subTest(distance=saved):
                args = fixture()
                content = args[1]["content"]
                content["calc"].update(distance={"type": saved, "value": 2.0}, rowTransform="NONE")
                content["report"]["outputFullMatrix"] = True
                frame, method, options = self.converted(args)
                self.assertEqual(options["Distance"], native)
                report = analyse(method, frame, options).tables
                matrix = frame[["A", "B", "C"]].to_numpy(dtype=float)
                for axis, values in (("Row", matrix), ("Column", matrix.T)):
                    if saved == "MANHATTAN":
                        expected = np.abs(values[:, None, :] - values[None, :, :]).sum(axis=2)
                    elif saved == "COSINE":
                        unit = values / np.linalg.norm(values, axis=1, keepdims=True)
                        expected = 1 - unit @ unit.T
                    else:
                        expected = 1 - np.corrcoef(values)
                    np.testing.assert_allclose(report[f"{axis} Distance matrix"], expected, atol=1e-14)

    def test_imported_equal_and_size_weighted_average_distinguish_unequal_clusters(self):
        for saved, native, height in (("SINGLE", "single", 8.), ("SIMPLE_AVERAGE", "weighted", 11.),
                                      ("GROUP_AVERAGE", "average", 12.)):
            with self.subTest(linkage=saved):
                args = fixture()
                args[2]["source"]["A"] = [0., 2., 7., 15.]
                content = args[1]["content"]
                content["data"].update(inputType="ROWS", variables=[var("A")])
                content["calc"].update(linkage=saved, rowTransform="NONE")
                content["defineClusters"]["columns"] = {"method": "NONE"}
                frame, method, options = self.converted(args)
                self.assertEqual(options["Linkage"], native)
                merges = analyse(method, frame, options).tables["Merges"]
                self.assertEqual(float(merges["Distance"].iloc[-1]), height)

    def test_linear_linkage_recipe_recalculates_both_directions(self):
        for original in ("CENTROID", "MEDIAN", "WARD"):
            with self.subTest(linkage=original):
                args = fixture()
                content = args[1]["content"]
                content["calc"].update(linkage=original, distance={"type": "MANHATTAN"}, rowTransform="NONE")
                content["defineClusters"]["rows"] = {"method": "BASED_ON_HEIGHT", "cutoffHeight": 7.}
                frame, method, options = self.converted(args)
                self.assertEqual(options["Linkage"], original.lower() + "-linear")
                self.assertEqual(options["Distance"], "cityblock")
                result = analyse(method, frame, options)
                np.testing.assert_array_equal(result.tables["Row Merges"].iloc[0].to_numpy(), [1, 3, 6, 2])
                self.assertEqual(result.tables["Row Assignments"]["Cluster"].nunique(), 3)
                self.assertEqual(result.tables["Column Merges"].shape, (2, 4))

    def test_imported_height_cut_is_editable_for_either_direction(self):
        args = fixture()
        content = args[1]["content"]
        content["defineClusters"] = {
            "rows": {"method": "BASED_ON_HEIGHT", "cutoffHeight": 3.5},
            "columns": {"method": "BASED_ON_HEIGHT", "cutoffHeight": 5.},
        }
        frame, method, options = self.converted(args)
        self.assertEqual(options["Height cut rule"], "Merge order, at least one merge")
        self.assertEqual((options["Row cut"], options["Row cut height"]), ("Cut height", 3.5))
        self.assertEqual((options["Column cut"], options["Column cut height"]), ("Cut height", 5.))
        result = analyse(method, frame, options)
        self.assertEqual(result.tables["Row Assignments"]["Cluster"].nunique(), 3)
        self.assertEqual(result.tables["Column Assignments"]["Cluster"].nunique(), 2)

    def test_imported_distance_heat_maps_use_the_matching_tree_and_result_identity(self):
        def distance_graph(axis, graph_id, uid):
            return {"uid": uid, "fenID": graph_id, "graph": {
                "dataSheet": f"{uid}-data", "tableHandlingMode": "matrix",
                "gdoSettingsExt": {"heatmap": {"@class": "HeatmapFigure::Settings", "metric": "none"}},
                "components": [{"@class": "DendrogramGraphComponent", "branchesLink": f"/{axis}s/dendrogram",
                                "levelsSourceType": side} for side in ("rows", "columns")]}}

        with TemporaryDirectory() as directory:
            path = Path(directory) / "distances.prism"
            graphs = tuple((uid, f"{uid}-data", distance_graph(axis, number, uid))
                           for uid, axis, number in (("row", "row", 5), ("column", "column", 6), ("wrong", "row", 7)))
            write_project(path, graphs=graphs, plots=["DISTANCES"],
                          distance_views=(("row-view", "Heatmap of distances (rows)", "row-data", 5),
                                          ("column-view", "Heatmap of distances (columns", "column-data", 6),
                                          ("wrong-view", "Heatmap of distances (rows)", "wrong-data", 8)))
            dataset = Dataset(load_tables(path, restore_legacy=True)["Expression"])
            self.assertEqual([o["Graph output"] for _, o in dataset.analyses],
                             ["Row distance heat map", "Column distance heat map"])
            source, child = dataset.analyses
            parent = analyse(source[0], dataset.frame(), source[1])
            self.assertEqual(dataset.analysis_sources[1].table, "Column Merges")
            linked = analyse(child[0], result_frame(parent, "Column Merges"), child[1])
            for result, size in ((parent, 4), (linked, 3)):
                data = result.figure.axes[0].images[0].get_array()
                self.assertEqual(data.shape, (size, size))
                np.testing.assert_array_equal(data, data.T)

    def test_column_only_and_no_cut_ignore_inactive_count(self):
        args = fixture()
        content = args[1]["content"]
        content["data"]["inputType"] = "COLUMNS"
        content["defineClusters"]["rows"] = {"method": "NONE", "clusterCount": -10}
        content["defineClusters"]["columns"] = {"method": "NONE", "clusterCount": "unused"}
        frame, method, options = self.converted(args)
        self.assertEqual(options["Direction"], "Columns")
        result = analyse(method, frame, options)
        self.assertNotIn("Assignments", result.tables)
        self.assertEqual(len(result.tables["Merges"]), 2)

    def test_saved_merge_map_restores_named_children_for_both_directions(self):
        args = fixture()
        args[1]["content"]["report"]["mergeMap"] = True
        frame, method, options = self.converted(args)
        result = analyse(method, frame, options)
        self.assertTrue(options["Merge map"])
        rows = result.tables["Row Merge map"]
        self.assertEqual(list(rows.columns), ["Merge order", "Node 1", "Node 2", "Cophenetic distance"])
        self.assertEqual(rows["Merge order"].tolist(), [1, 2, 3])
        self.assertEqual(rows[["Node 1", "Node 2"]].values.tolist(),
                         [["a", "b"], ["Cluster 1", "d"], ["c", "Cluster 2"]])
        np.testing.assert_allclose(rows["Cophenetic distance"], np.sqrt([0, 14, 56]))

        columns = result.tables["Column Merge map"]
        self.assertEqual(columns[["Node 1", "Node 2"]].values.tolist(), [["B", "C"], ["A", "Cluster 1"]])
        np.testing.assert_allclose(columns["Cophenetic distance"], np.sqrt([12, 54]))
        legacy = analyse(method, frame, {k: v for k, v in options.items() if k != "Merge map"})
        self.assertNotIn("Row Merge map", legacy.tables)
        pd.testing.assert_frame_equal(legacy.tables["Row Merges"], result.tables["Row Merges"])

    def test_source_exclusion_recalculates_merge_map_with_remaining_labels(self):
        args = fixture()
        args[1]["content"]["report"]["mergeMap"] = True
        frame, method, options = self.converted(args)
        frame.loc[1, "A"] = np.nan
        rows = analyse(method, frame, options).tables["Row Merge map"]
        self.assertEqual(rows["Merge order"].tolist(), [1, 2])
        self.assertEqual(rows[["Node 1", "Node 2"]].values.tolist(),
                         [["a", "d"], ["c", "Cluster 1"]])

    def test_row_only_reports_and_legacy_dendrogram_priority(self):
        args = fixture()
        content = args[1]["content"]
        content["data"]["inputType"] = "ROWS"
        content["calc"]["rowTransform"] = "NONE"
        content["calc"]["columnTransform"] = "STANDARDIZE"
        content["defineClusters"]["rows"] = {"method": "NUMBER_OF_CLUSTERS", "clusterCount": 3}
        content["defineClusters"]["columns"] = {"method": "NONE"}
        content["report"].update({"standardizedData": False, "copheneticDistanceMatrix": True,
                                  "copheneticCorrelation": True, "outputFullMatrix": True})
        content["graph"]["plots"] = ["DENDROGRAM", "HEATMAP", "ELBOW_PLOT"]
        frame, method, options = self.converted(args)
        self.assertTrue(options["Standardize"])
        self.assertEqual(options["Graph output"], "Dendrogram")
        result = analyse(method, frame, options)
        self.assertTrue(options["Elbow data"])
        self.assertEqual(result.tables["Elbow data"]["Number of clusters"].tolist(), [1, 2, 3])
        self.assertNotIn("Scaled data", result.tables)
        self.assertIn("Cophenetic correlation", result.tables)
        self.assertFalse(result.tables["Cophenetic distances"].isna().any().any())

    def test_row_standardization_uses_available_cells_before_selecting_complete_observations(self):
        args = fixture()
        content = args[1]["content"]
        content["data"]["inputType"] = "ROWS"
        content["calc"].update(columnTransform="STANDARDIZE", rowTransform="NONE")
        content["defineClusters"]["columns"] = {"method": "NONE"}
        content["report"]["outputFullMatrix"] = True
        frame, method, options = self.converted(args)
        frame.loc[1, ["A", "B"]] = [np.nan, 30.]
        result = analyse(method, frame, options)
        selected = frame[options["Variables"]]
        expected = (selected - selected.mean()) / selected.std()
        pd.testing.assert_frame_equal(result.tables["Scaled data"], expected)
        self.assertEqual(result.tables["Distance matrix"].index.tolist(), ["a", "c", "d"])
        self.assertAlmostEqual(result.tables["Distance matrix"].loc["a", "c"],
                               np.linalg.norm(expected.loc[0] - expected.loc[2]))
        self.assertEqual(len(result.tables["Merges"]), 2)

        from analisi.hierarchical_workbench import SCALE_AVAILABLE
        native_options = {key: value for key, value in options.items() if key != SCALE_AVAILABLE}
        native = analyse(method, frame, native_options)
        self.assertEqual(native.tables["Scaled data"].index.tolist(), [0, 2, 3])
        self.assertNotAlmostEqual(native.tables["Distance matrix"].loc["a", "c"],
                                  result.tables["Distance matrix"].loc["a", "c"])

    def test_combined_import_recalculates_rows_with_available_values(self):
        args = fixture()
        content = args[1]["content"]
        content["calc"].update(columnTransform="STANDARDIZE", rowTransform="NONE")
        content["report"]["outputFullMatrix"] = True
        frame, method, options = self.converted(args)
        frame.loc[1, ["A", "B"]] = [np.nan, 30.]
        variables = frame[options["Variables"]]
        expected = (variables - variables.mean()) / variables.std()
        result = analyse(method, frame, options)

        pd.testing.assert_frame_equal(result.tables["Scaled data"], expected)
        distances = result.tables["Row Distance matrix"]
        self.assertEqual(distances.index.tolist(), ["a", "c", "d"])
        self.assertAlmostEqual(distances.loc["a", "c"], np.linalg.norm(expected.loc[0] - expected.loc[2]))

        col_distances = result.tables["Column Distance matrix"]
        self.assertEqual(col_distances.index.tolist(), ["B", "C"])
        self.assertAlmostEqual(col_distances.loc["B", "C"], np.linalg.norm(expected["B"] - expected["C"]))
        self.assertEqual(result.figure.axes[0].images[0].get_array().shape, (3, 2))
        self.assertEqual(result.tables["Column Assignments"].index.tolist(), ["A", "B", "C"])
        self.assertEqual(result.tables["Column Assignments"].shape, (3, 5))
        self.assertTrue(pd.isna(result.tables["Column Assignments"].loc["A", "Cluster"]))

        plot_options = {"Graph output": "Column distance heat map"}
        primary = analyse(method, frame, {**options, **plot_options})
        linked = analyse("Hierarchy graph", result_frame(result, "Row Merges"), plot_options)
        a, b = (plot.figure.axes[0].images[0].get_array() for plot in (primary, linked))
        np.testing.assert_array_equal(a, b)

    def test_scaling_precedes_filtering_in_each_clustering_direction(self):
        from scipy.spatial.distance import pdist, squareform
        for direction in ("ROWS", "COLUMNS", "ROWS_COLUMNS"):
            for column_scale, row_scale in (("NONE", "NONE"), ("CENTER", "NONE"), ("NONE", "STANDARDIZE"),
                                            ("STANDARDIZE", "CENTER"), ("CENTER", "STANDARDIZE")):
                with self.subTest(direction=direction, column_scale=column_scale, row_scale=row_scale):
                    args = fixture()
                    content = args[1]["content"]
                    content["data"]["inputType"] = direction
                    content["calc"].update(columnTransform=column_scale, rowTransform=row_scale)
                    content["defineClusters"]["columns"]["method"] = "NONE"
                    content["report"]["outputFullMatrix"] = True
                    frame, method, options = self.converted(args)
                    frame.loc[1, ["A", "B"]] = [np.nan, 30.]
                    scaled = frame[options["Variables"]]
                    if column_scale != "NONE":
                        centered = scaled - scaled.mean()
                        scaled = centered / scaled.std() if column_scale == "STANDARDIZE" else centered
                    if row_scale != "NONE":
                        centered = scaled.sub(scaled.mean(axis=1), axis=0)
                        scaled = centered.div(scaled.std(axis=1), axis=0) if row_scale == "STANDARDIZE" else centered
                    tables = analyse(method, frame, options).tables
                    pd.testing.assert_frame_equal(tables["Scaled data"], scaled)
                    axes = {"ROWS": ("Row",), "COLUMNS": ("Column",), "ROWS_COLUMNS": ("Row", "Column")}[direction]
                    for axis in axes:
                        table = tables[(axis + " " if len(axes) == 2 else "") + "Distance matrix"]
                        points = scaled.dropna() if axis == "Row" else scaled.dropna(axis=1).T
                        self.assertEqual(table.index.tolist(), ["a", "c", "d"] if axis == "Row" else ["B", "C"])
                        np.testing.assert_allclose(table, squareform(pdist(points)))

    def test_undefined_scaling_is_reported_even_if_the_other_axis_could_be_fitted(self):
        for direction in ("ROWS", "COLUMNS"):
            with self.subTest(direction=direction):
                args = fixture()
                content = args[1]["content"]
                content["data"]["inputType"] = direction
                content["defineClusters"]["columns"]["method"] = "NONE"
                content["calc"].update(columnTransform="NONE", rowTransform="STANDARDIZE")
                frame, method, options = self.converted(args)
                frame.loc[1, ["A", "B", "C"]] = [np.nan, 4., np.nan]
                with self.assertRaisesRegex(ValueError, "constant row"):
                    analyse(method, frame, options)

    def test_imported_count_cuts_keep_both_fits_when_data_reduce_an_axis(self):
        args = fixture()
        content = args[1]["content"]
        content["calc"].update(columnTransform="NONE", rowTransform="NONE")
        content["defineClusters"]["rows"] = {"method": "NUMBER_OF_CLUSTERS", "clusterCount": 2}
        content["defineClusters"]["columns"] = {"method": "NUMBER_OF_CLUSTERS", "clusterCount": 3}
        frame, method, options = self.converted(args)
        complete = analyse(method, frame, options)
        self.assertEqual(complete.notices, ())
        value = frame.loc[1, "A"]
        frame.loc[1, "A"] = np.nan
        reduced = analyse(method, frame, options)
        self.assertEqual(reduced.tables["Row Assignments"]["Cluster"].nunique(), 2)
        columns = reduced.tables["Column Assignments"]
        self.assertEqual(columns.index.tolist(), ["A", "B", "C"])
        self.assertTrue(pd.isna(columns.loc["A", "Cluster"]))
        self.assertEqual(columns["Cluster"].nunique(), 2)
        self.assertEqual(len(reduced.tables["Column Merges"]), 1)
        self.assertEqual(len(reduced.notices), 1)
        self.assertIn("complete columns", reduced.notices[0])
        self.assertEqual(options["Column clusters"], 3)
        frame.loc[1, "A"] = value
        restored = analyse(method, frame, options)
        self.assertEqual(restored.tables["Column Assignments"]["Cluster"].nunique(), 3)
        self.assertEqual(restored.notices, ())

    def test_count_cuts_can_reach_the_available_size_on_both_axes(self):
        args = fixture()
        content = args[1]["content"]
        content["calc"].update(columnTransform="NONE", rowTransform="NONE")
        for axis, count in (("rows", 4), ("columns", 3)):
            content["defineClusters"][axis] = {"method": "NUMBER_OF_CLUSTERS", "clusterCount": count}
        frame, method, options = self.converted(args)
        frame.loc[1, ["A", "B"]] = np.nan
        outcome = analyse(method, frame, options)
        self.assertEqual(outcome.tables["Row Assignments"]["Cluster"].nunique(), 3)
        self.assertEqual(outcome.tables["Column Assignments"]["Cluster"].dropna().tolist(), [1])
        self.assertEqual(len(outcome.notices), 2)

    def test_combined_import_handles_one_complete_column(self):
        args = fixture()
        content = args[1]["content"]
        content["data"]["variables"] = [var("A"), var("B")]
        content["calc"].update(columnTransform="STANDARDIZE", rowTransform="NONE")
        content["defineClusters"]["columns"] = {"method": "NONE"}
        content["report"].update(copheneticDistanceMatrix=True, copheneticCorrelation=True, mergeMap=True)
        frame, method, options = self.converted(args)
        frame.loc[1, "A"] = np.nan

        result = analyse(method, frame, options)
        self.assertEqual(result.tables["Column Distance matrix"].loc["B", "B"], 0.)
        self.assertEqual(result.tables["Column Cophenetic distances"].loc["B", "B"], 0.)
        self.assertTrue(np.isnan(result.tables["Column Cophenetic correlation"].iat[0, 0]))
        self.assertTrue(result.tables["Column Merge map"].empty)
        self.assertEqual(result.figure.axes[0].images[0].get_array().shape, (3, 1))
        graph = analyse("Hierarchy graph", result_frame(result, "Row Merges"),
                        {"Graph output": "Column distance heat map"})
        np.testing.assert_array_equal(graph.figure.axes[0].images[0].get_array(), [[0.]])

    def test_combined_import_keeps_row_gap_when_all_columns_are_incomplete(self):
        for transform in ("CENTER", "STANDARDIZE"):
            with self.subTest(transform=transform):
                args = fixture()
                content = args[1]["content"]
                content["data"]["variables"] = [var("A"), var("B")]
                content["calc"].update(columnTransform=transform, rowTransform="NONE")
                content["graph"]["plots"].append("GAP_PLOT")
                frame, method, options = self.converted(args)
                frame.loc[1, "A"] = np.nan
                frame.loc[2, "B"] = np.nan

                result = analyse(method, frame, options)
                self.assertEqual(len(result.tables["Row Merges"]), 1)
                self.assertEqual(len(result.tables["Row Gap data"]), 1)
                self.assertNotIn("Column Gap data", result.tables)
                self.assertIn("The combined heat map requires a complete column.",
                              [text.get_text() for text in result.figure.texts])
                linked = analyse("Hierarchy graph", result_frame(result, "Row Merges"),
                                 {"Graph output": "Gap plot"})
                self.assertEqual(len(linked.figure.axes), 1)

    def test_combined_import_keeps_column_fit_with_zero_or_one_complete_row(self):
        for first_complete in (False, True):
            with self.subTest(first_complete=first_complete):
                args = fixture()
                content = args[1]["content"]
                content["calc"].update(columnTransform="STANDARDIZE", rowTransform="NONE")
                content["defineClusters"]["columns"] = {"method": "NONE"}
                frame, method, options = self.converted(args)
                frame.loc[[1, 3], "A"] = np.nan
                frame.loc[2, "B"] = np.nan
                if not first_complete:
                    frame.loc[0, "B"] = np.nan

                result = analyse(method, frame, options)
                self.assertEqual(result.tables["Column Distance matrix"].loc["C", "C"], 0.)
                variables = frame[options["Variables"]]
                pd.testing.assert_frame_equal(result.tables["Scaled data"],
                                              (variables - variables.mean()) / variables.std())
                if first_complete:
                    self.assertEqual(result.tables["Row Distance matrix"].loc["a", "a"], 0.)
                    self.assertTrue(result.tables["Row Merges"].empty)
                    self.assertEqual(result.figure.axes[0].images[0].get_array().shape, (1, 1))
                else:
                    self.assertNotIn("Row Merges", result.tables)
                    self.assertIn("The combined heat map requires a complete row.",
                                  [text.get_text() for text in result.figure.texts])
                linked = analyse("Hierarchy graph", result_frame(result, "Column Merges"),
                                 {"Graph output": "Column distance heat map"})
                np.testing.assert_array_equal(linked.figure.axes[0].images[0].get_array(), [[0.]])
                np.testing.assert_array_equal(linked.figure.axes[-1].get_yticks(), [0.])

    def test_imported_row_number_labels_skip_incomplete_rows_without_renumbering(self):
        args = fixture()
        args[1]["content"]["data"]["label"] = {"type": "ROW_NUMBERS", "variable": None}
        frame, method, options = self.converted(args)
        frame.loc[1, "A"] = np.nan
        result = analyse(method, frame, options)
        self.assertEqual(result.tables["Row Distance matrix"].index.tolist(), ["#1", "#3", "#4"])

    def test_assignments_keep_unfitted_observations_and_original_labels(self):
        from analisi.legacy_mv_scatter import clustered_points

        args = fixture()
        args[1]["content"]["defineClusters"]["rows"]["method"] = "NUMBER_OF_CLUSTERS"
        frame, method, options = self.converted(args)
        frame.index = [0, 2, 4, 7]
        frame["Label"] = ["sample", "sample", None, "last"]
        frame["Note"] = ["first", "incomplete", "third", "last"]
        frame.loc[2, "C"] = np.nan
        result = analyse(method, frame, options)
        rows = result.tables["Row Assignments"]
        columns = result.tables["Column Assignments"]
        self.assertEqual(rows.index.tolist(), ["sample", "sample", "#5", "last"])
        pd.testing.assert_frame_equal(rows.drop(columns="Cluster").reset_index(drop=True),
                                      frame.reset_index(drop=True))
        self.assertTrue(pd.isna(rows["Cluster"].iloc[1]))
        self.assertEqual(columns.columns.tolist(), ["sample", "sample (2)", "#5", "last", "Cluster"])
        np.testing.assert_array_equal(columns.iloc[:, :-1], frame[["A", "B", "C"]].to_numpy().T)
        self.assertTrue(pd.isna(columns["Cluster"].loc["C"]))
        self.assertEqual(result.tables["Row Distance matrix"].index.tolist(), ["sample", "#5", "last"])

        points = clustered_points(result_frame(result, "Row Assignments"),
                                  {"x": "A", "y": "B", "labels": ["Cluster 1", "Cluster 2"], "hierarchy": True},
                                  {"Cluster 1": "#142c40", "Cluster 2": "#316a47"})
        self.assertEqual(points["Observation"].tolist(), ["sample", "#5", "last"])
        np.testing.assert_array_equal(points[["X", "Y"]], frame.loc[[0, 4, 7], ["A", "B"]])

    def test_saved_elbow_only_restores_the_plot(self):
        args = fixture()
        args[1]["content"]["graph"]["plots"] = ["ELBOW_PLOT"]
        frame, method, options = self.converted(args)
        self.assertEqual(options["Graph output"], "Elbow plot")
        result = analyse(method, frame, options)
        self.assertEqual(len(result.figure.axes), 2)
        self.assertEqual(result.tables["Row Elbow data"]["Number of clusters"].tolist(), [1, 2, 3])

    def test_missing_rows_keep_uid_roles_and_allow_original_label_column(self):
        args = fixture()
        frame = args[2]["source"]
        frame.loc[1, "B"] = np.nan
        frame.columns = ["Label", "Same", "Same (2)", "C"]
        frame.attrs["legacy_columns"].update({"A": ["Same"], "B": ["Same (2)"]})
        frame, method, options = self.converted(args)
        self.assertEqual(options["Variables"], ["Same", "Same (2)", "C"])
        result = analyse(method, frame, options)
        self.assertEqual(result.tables["Scaled data"].index.tolist(), [0, 1, 2, 3])
        np.testing.assert_allclose(result.tables["Scaled data"].loc[1], [-.5, np.nan, .5], equal_nan=True)
        self.assertEqual(result.tables["Row Distance matrix"].index.tolist(), ["a", "c", "d"])

    def test_unsupported_or_malformed_metadata_keeps_cached_fallback(self):
        paths = [
            (("data", "inputType"), "UNKNOWN"),
            (("calc", "rowTransform"), "LOG"),
            (("calc", "columnTransform"), "LOG"),
            (("calc", "linkage"), "UNRECOGNIZED"),
            (("calc", "distance", "type"), "UNRECOGNIZED"),
            (("defineClusters", "columns", "method"), "UNVERIFIED_CUT"),
            (("defineClusters", "columns", "clusterCount"), True),
            (("defineClusters", "columns", "clusterCount"), 4),
            (("defineClusters", "columns", "clusterCount"), float("nan")),
            (("report", "distanceMatrix"), "false"),
            (("report", "mergeMap"), "false"),
            (("graph", "plots"), ["UNRECOGNIZED"]),
        ]
        for path, value in paths:
            with self.subTest(path=path, value=value):
                args = fixture()
                obj = args[1]["content"]
                for key in path[:-1]:
                    obj = obj[key]
                obj[path[-1]] = value
                self.assertIsNone(restore_recipe(*args))

    def test_restore_edit_and_roundtrip_leave_archived_table_unchanged(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)/"import.prism"
            write_project(path)
            tables = load_tables(path, restore_legacy=True)
            dataset = Dataset(tables["Expression"])
            self.assertEqual(len(dataset.analyses), 1)
            method, options = dataset.analyses[0]
            original_options = deepcopy(options)
            original = analyse(method, dataset.frame(), options).tables["Scaled data"].copy()
            cached_name = next(name for name in tables if name.startswith("Imported result · "))
            archived = tables[cached_name].copy(deep=True)
            dataset.raw.loc[0, "A"] = 7
            changed = analyse(method, dataset.frame(), options).tables["Scaled data"]
            self.assertFalse(original.equals(changed))
            dataset.excluded.add((1, 2))
            omitted = analyse(method, dataset.frame(mask_excluded=True), options).tables["Scaled data"]
            self.assertEqual(omitted.index.tolist(), [0, 1, 2, 3])
            np.testing.assert_allclose(omitted.loc[1], [-.5, np.nan, .5], equal_nan=True)
            saved = Path(directory)/"restored.alab"
            projects = {name: dataset if name == "Expression" else Dataset(table) for name, table in tables.items()}
            save_project(saved, projects)
            reopened = load_project(saved)
            self.assertEqual(reopened["Expression"].analyses[0][1], original_options)
            pd.testing.assert_frame_equal(reopened[cached_name].raw, archived)
            actual = analyse(method, reopened["Expression"].frame(mask_excluded=True), options).tables["Scaled data"]
            pd.testing.assert_frame_equal(actual, omitted)


if __name__ == "__main__":
    unittest.main()
