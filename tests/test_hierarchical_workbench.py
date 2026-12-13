import unittest

import numpy as np
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from scipy.cluster.hierarchy import leaves_list

from analisi.hierarchical_style import apply_hierarchical_style

from analisi.hierarchical_workbench import _coordinates, hierarchical_result
from analisi.stats import hierarchical


class HierarchicalWorkbenchTests(unittest.TestCase):
    def setUp(self):
        self.frame = pd.DataFrame({"Label": ["one", "two", "three", "four"],
                                   "A": [0., .2, 9., 10.], "B": [0., 0., 9., 9.],
                                   "C": [1., 2., 10., 11.]})
        self.options = {"Variables": ["A", "B", "C"], "Observation labels": "Label",
                        "Clusters": 2, "Standardize": False, "Linkage": "average"}

    def test_linked_scatter_can_choose_coordinates_for_each_fitted_axis(self):
        from unittest.mock import patch
        from analisi.analysis_chain import result_frame
        from analisi.field_error import FieldError
        from analisi.hierarchical_workbench import (
            CLUSTERED_DATA_PLOT, PROJECTION_FIELDS, hierarchy_graph, hierarchy_projection_choices,
        )
        from analisi.worksheet_column_identity import COLUMN_IDS
        from analisi.worksheet_row_identity import ROW_SPANS, after_permutation

        frame = self.frame.copy()
        frame.attrs.update({COLUMN_IDS: {"A": "col-a", "B": "col-b", "C": "col-c"},
                            ROW_SPANS: (("source", 0, len(frame)),)})
        options = {**self.options, "Direction": "Rows and columns", "Column clusters": 1}
        parent = hierarchical_result(frame, options)
        source = result_frame(parent, "Row Merges")
        choices = hierarchy_projection_choices(source)
        row_x, row_y = PROJECTION_FIELDS["Row"]
        col_x, col_y = PROJECTION_FIELDS["Column"]
        row = dict((label, token) for token,label in choices[row_x])
        col = dict((label, token) for token,label in choices[col_x])
        graph_options = {"Graph output": CLUSTERED_DATA_PLOT, "Ellipse": "Data ellipse",
                         row_x: row["C"], row_y: row["A"],
                         col_x: col["three"], col_y: col["one"]}
        with patch("analisi.hierarchical_workbench.hierarchical", side_effect=AssertionError("unexpected fit")):
            result = hierarchy_graph(source, graph_options)
        row_plot, col_plot = result.figure.axes
        self.assertEqual((row_plot.get_xlabel(), row_plot.get_ylabel()), ("C","A"))
        self.assertEqual((col_plot.get_xlabel(), col_plot.get_ylabel()), ("three","one"))
        pools = result.tables["Confidence overlays"]
        self.assertEqual(pools["Hierarchy axis"].tolist(), ["Rows","Rows","Columns"])
        self.assertAlmostEqual(pools["Center X"].iloc[-1], frame.loc[2, self.options["Variables"]].mean())
        order = np.array([3, 0, 2, 1])
        moved = frame.iloc[order].reset_index(drop=True)
        moved.attrs[ROW_SPANS] = after_permutation(frame, order)
        new_parent = hierarchical_result(moved, options)
        moved_graph = hierarchy_graph(result_frame(new_parent, "Row Merges"), graph_options)
        moved_plot = moved_graph.figure.axes[1]
        self.assertEqual((moved_plot.get_xlabel(), moved_plot.get_ylabel()), ("three","one"))
        np.testing.assert_array_equal(moved_plot.collections[0].get_offsets(),
                                      col_plot.collections[0].get_offsets())
        with self.assertRaises(FieldError) as error:
            hierarchy_graph(source, {**graph_options, col_x:col["one"]})
        self.assertEqual(error.exception.field, col_y)
        with self.assertRaises(FieldError) as error:
            hierarchy_graph(source, {**graph_options, row_x:"unavailable"})
        self.assertEqual(error.exception.field, row_x)

    def test_projection_choices_distinguish_repeated_observation_labels(self):
        from analisi.analysis_chain import result_frame
        from analisi.hierarchical_workbench import (
            CLUSTERED_DATA_PLOT, PROJECTION_FIELDS, hierarchy_graph, hierarchy_projection_choices,
        )
        from analisi.worksheet_row_identity import ROW_SPANS

        frame = self.frame.assign(Label=["repeated", "repeated", "same · #1", "last"])
        frame.attrs[ROW_SPANS] = (("source", 0, len(frame)),)
        fit = hierarchical_result(frame, {**self.options, "Direction": "Columns", "Column clusters": 1})
        source = result_frame(fit, "Merges")
        x, y = PROJECTION_FIELDS["Column"]
        choices = hierarchy_projection_choices(source)[x]
        self.assertEqual(len(set(label for _, label in choices)), len(choices))
        self.assertEqual([label for _, label in choices[:2]], ["repeated · #1", "repeated · #2"])
        graph = hierarchy_graph(source, {"Graph output": CLUSTERED_DATA_PLOT,
                                         x: choices[1][0], y: choices[0][0]})
        ax = graph.figure.axes[0]
        self.assertEqual((ax.get_xlabel(), ax.get_ylabel()), ("repeated · #2", "repeated · #1"))

    def test_linked_scatter_contours_reuse_the_two_fitted_cuts(self):
        from unittest.mock import patch
        from analisi.analysis_chain import result_frame
        from analisi.cluster_points import PLOT_POINTS
        from analisi.ellipse_workbench import ALL_POINTS, DATA_ELLIPSE
        from analisi.hierarchical_workbench import CLUSTERED_DATA_PLOT, hierarchy_graph
        from analisi.worksheet_row_identity import ROW_SPANS

        frame = pd.DataFrame({"A": [1., 1., 3., 3., 21., 21., 23., 23.],
                              "B": [2., 4., 2., 4., 25., 27., 25., 27.],
                              "C": [10., 11., 13., 15., 4., 5., 8., 9.]})
        frame.attrs.update(dataset_uid="source", **{ROW_SPANS: ()})
        fit = hierarchical_result(frame, {**self.options, "Observation labels": None,
                                          "Direction": "Rows and columns", "Column clusters": 1})
        source = result_frame(fit, "Row Merges")
        options = {"Graph output": CLUSTERED_DATA_PLOT}
        before = hierarchy_graph(source, options)
        with patch("analisi.hierarchical_workbench.hierarchical", side_effect=AssertionError("unexpected fit")):
            after = hierarchy_graph(source, {**options, "Ellipse": DATA_ELLIPSE, "Level (%)": 90})
            pooled = hierarchy_graph(source, {**options, "Hierarchy axis": "Rows", "Ellipse": DATA_ELLIPSE,
                                              "Ellipse grouping": ALL_POINTS})
        report = after.tables["Confidence overlays"]
        self.assertEqual(report["Hierarchy axis"].tolist(), ["Rows", "Rows", "Columns"])
        self.assertEqual(report["N"].tolist(), [4, 4, 3])
        self.assertEqual(report["Level (%)"].tolist(), [90, 90, 90])
        self.assertEqual(report["Center X"].iloc[:2].tolist(), [2., 22.])
        self.assertEqual(report["Center Y"].iloc[:2].tolist(), [3., 26.])
        self.assertEqual(pooled.tables["Confidence overlays"]["N"].tolist(), [8])
        for old, new in zip(before.figure.axes, after.figure.axes, strict=True):
            for orig, edited in zip(old.collections, new.collections, strict=True):
                np.testing.assert_array_equal(orig.get_offsets(), edited.get_offsets())
            if old.get_title().endswith("(rows)"):
                self.assertEqual(len(new.lines), 2)
                for artist, contour in zip(new.collections, new.lines, strict=True):
                    np.testing.assert_allclose(artist.get_facecolor()[0], contour.get_color())
                orig, edited = getattr(old, PLOT_POINTS), getattr(new, PLOT_POINTS)
                np.testing.assert_array_equal(orig.coordinates, edited.coordinates)
                self.assertIs(orig.source, edited.source)

    def test_linked_scatter_requires_two_coordinates_for_contours(self):
        from analisi.analysis_chain import result_frame
        from analisi.field_error import FieldError
        from analisi.hierarchical_workbench import CLUSTERED_DATA_PLOT, hierarchy_graph

        fit = hierarchical_result(self.frame, {**self.options, "Variables": ["A"]})
        source = result_frame(fit, "Merges")
        options = {"Graph output": CLUSTERED_DATA_PLOT}
        self.assertEqual(hierarchy_graph(source, options).tables, {})
        with self.assertRaises(FieldError) as error:
            hierarchy_graph(source, {**options, "Ellipse": "Convex hull"})
        self.assertEqual(error.exception.field, "Ellipse")

    def test_cut_colors_and_horizontal_labels_follow_tree_leaves(self):
        options = {**self.options, "Row cut": "Cut height", "Row cut height": 2.,
                   "Dendrogram orientation": "Horizontal", "Label interval (0 = automatic)": 2,
                   "Label type": "Letters"}
        result = hierarchical_result(self.frame, options)
        self.assertEqual(result.tables["Assignments"]["Cluster"].tolist(), [1, 1, 2, 2])
        ax, = result.figure.axes
        self.assertEqual(ax.get_xlabel(), "Merge distance")
        self.assertEqual([tick.get_text() for tick in ax.get_yticklabels()], ["A", "C"])
        self.assertEqual(len(set(map(tuple, ax.collections[0].get_colors()))), 3)
        np.testing.assert_equal(ax.lines[0].get_xdata(), [2, 2])
        self.assertEqual(len(ax.collections[0].get_segments()), 3)

    def test_styled_tree_labels_follow_the_merge_table_even_after_subsampling(self):
        frame = pd.DataFrame({"Label": ["near A", "far A", "near B", "far B", "isolated"],
                              "X": [0., 9., .1, 9.15, 25.]})
        for interval in (1, 2):
            for orientation in ("Horizontal", "Vertical"):
                with self.subTest(interval=interval, orientation=orientation):
                    result = hierarchical_result(frame, {
                        "Variables": ["X"], "Observation labels": "Label",
                        "Label interval (0 = automatic)": interval, "Dendrogram orientation": orientation})
                    order = leaves_list(result.tables["Merges"].to_numpy())
                    expected = frame["Label"].iloc[order].tolist()
                    axis = result.figure.axes[0]
                    ticks = axis.get_yticklabels if orientation == "Horizontal" else axis.get_xticklabels
                    self.assertEqual([tick.get_text() for tick in ticks()], expected[::interval])
                    apply_hierarchical_style(result.figure, {"row": {"labels": {"interval": 1}}})
                    self.assertEqual([tick.get_text() for tick in ticks()], expected)

    def test_elbow_uses_within_cluster_sums_on_the_fitted_tree(self):
        data = pd.DataFrame({"X": [0., 1., 3.]})
        options = {"Variables": ["X"], "Clusters": 1, "Graph output": "Elbow plot"}
        for offset in (0., 2.**40):
            with self.subTest(offset=offset):
                result = hierarchical_result(data + offset, options)
                table = result.tables["Elbow data"]
                self.assertEqual(table["Number of clusters"].tolist(), [1, 2])
                np.testing.assert_allclose(table["WCSS"], [14/3, .5], rtol=0, atol=1e-14)
                line, = result.figure.axes[0].lines
                np.testing.assert_array_equal(line.get_xdata(), [1, 2])
                np.testing.assert_allclose(line.get_ydata(), [14/3, .5], rtol=0, atol=1e-14)

    def test_optional_elbow_data_reports_rows_and_columns_with_existing_graph(self):
        options = {**self.options, "Direction": "Rows and columns", "Elbow data": True}
        result = hierarchical_result(self.frame, options)
        row = result.tables["Row Elbow data"]
        col = result.tables["Column Elbow data"]
        for axis, values, output in [("rows", self.frame.iloc[:, 1:].to_numpy(), row),
                                     ("columns", self.frame.iloc[:, 1:].to_numpy().T, col)]:
            self.assertEqual(len(output), len(values) - 1)
            expected = np.square(values - values.mean(axis=0)).sum()
            self.assertAlmostEqual(output["WCSS"].iloc[0], expected)
            self.assertTrue(np.all(np.diff(output["WCSS"]) <= 0))
        self.assertEqual(result.figure.axes[0].get_title(), "Dendrogram of rows")

    @staticmethod
    def _silhouette_oracle(tree, distances):
        n = len(distances)
        groups = {i: [i] for i in range(n)}
        scores = [np.nan] * (n - 1)
        for node, (a, b, _, _) in enumerate(tree, n):
            groups[node] = groups.pop(int(a)) + groups.pop(int(b))
            if len(groups) < 2:
                break
            values = []
            for group, members in groups.items():
                for index in members:
                    if len(members) == 1:
                        values.append(0.)
                        continue
                    a = distances[index, members].sum() / (len(members) - 1)
                    b = min(distances[index, rivals].mean() for key, rivals in groups.items() if key != group)
                    values.append((b - a) / max(a, b) if a or b else 0.)
            scores[len(groups) - 1] = np.mean(values)
        return scores

    def test_hierarchy_silhouette_data_uses_both_fitted_axes_and_the_selected_distance(self):
        from scipy.spatial.distance import pdist, squareform

        frame = pd.DataFrame({
            "A": [1., 1., 2., 4., 7., 8., 10., np.nan],
            "B": [2., 1., 3., 6., 6., 9., 5., 8.],
            "C": [10., 6., 0., 5., 9., 2., 8., 6.],
            "D": [7., 2., 4., 4., 5., 3., 4., 5.],
        })
        options = {"Variables": list(frame), "Direction": "Rows and columns", "Linkage": "complete",
                   "Scale columns": "Center", "Distance": "cityblock", "Scaled data": True}
        base = hierarchical_result(frame, options)
        result = hierarchical_result(frame, {**options, "Silhouette data": True})
        for name, old in base.tables.items():
            pd.testing.assert_frame_equal(result.tables[name], old)
        values = base.tables["Scaled data"].to_numpy()
        for axis, points in (("Row", values), ("Column", values.T)):
            tree = result.tables[f"{axis} Merges"].to_numpy()
            expected = self._silhouette_oracle(tree, squareform(pdist(points, "cityblock")))
            table = result.tables[f"{axis} Silhouette data"]
            np.testing.assert_array_equal(table["Number of clusters"], np.arange(1, len(points)))
            np.testing.assert_allclose(table["Mean silhouette"], expected, rtol=0, atol=2e-15)
        self.assertEqual(result.figure.axes[0].get_title(), "Dendrogram of rows")

    def test_hierarchy_silhouette_plot_can_link_to_merges_without_refitting(self):
        from unittest.mock import patch
        from analisi.analysis_chain import result_frame
        from analisi.workbench import analyse

        options = {**self.options, "Direction": "Rows and columns", "Distance": "cityblock",
                   "Column clusters": 2}
        source = hierarchical_result(self.frame, options)
        output = {"Graph output": "Silhouette plot"}
        primary = hierarchical_result(self.frame, {**options, **output})
        with patch("analisi.hierarchical_workbench.hierarchical", side_effect=AssertionError("unexpected fit")):
            linked = analyse("Hierarchy graph", result_frame(source, "Row Merges"),
                             {**output, "Hierarchy axis": "Columns"})
        self.assertEqual(len(primary.figure.axes), 2)
        axis, = linked.figure.axes
        line = axis.lines[0]
        np.testing.assert_array_equal(line.get_xdata(), primary.tables["Column Silhouette data"]["Number of clusters"])
        np.testing.assert_allclose(line.get_ydata(), primary.tables["Column Silhouette data"]["Mean silhouette"])
        self.assertTrue(all(k == int(k) for k in axis.get_xticks()))

    def test_hierarchy_silhouette_undefined_single_cluster_and_zero_distances(self):
        for values in ([0., 2.], [1., 1., 1., 1.]):
            with self.subTest(values=values):
                result = hierarchical_result(pd.DataFrame({"A": values}),
                                             {"Variables": ["A"], "Graph output": "Silhouette plot"})
                scores = result.tables["Silhouette data"]["Mean silhouette"].to_numpy()
                self.assertTrue(np.isnan(scores[0]))
                np.testing.assert_array_equal(scores[1:], np.zeros(len(values) - 2))

    def test_hierarchy_silhouette_ratios_do_not_overflow(self):
        points = pd.DataFrame({"X": [0., 9e307, 1.7e308]})
        result = hierarchical_result(points, {"Variables": ["X"], "Distance": "cityblock", "Linkage": "single",
                                              "Graph output": "Silhouette plot"})
        self.assertAlmostEqual(result.tables["Silhouette data"].iat[1, 1], (2 - 8/9 - 8/17) / 3)

    def test_hierarchy_silhouette_can_be_cancelled_between_cuts(self):
        from analisi.monte_carlo import MonteCarloCancelled

        class Interrupt:
            remaining = 7

            def is_set(self):
                self.remaining -= 1
                return self.remaining <= 0

        with self.assertRaises(MonteCarloCancelled):
            hierarchical_result(pd.DataFrame({"X": np.arange(20.)}),
                                {"Variables": ["X"], "Silhouette data": True}, cancel=Interrupt())

    @staticmethod
    def _gap_oracle(tree, points):
        groups = {i: [i] for i in range(len(points))}
        wcss = []
        for node, (a, b, _, _) in enumerate(tree, len(points)):
            groups[node] = groups.pop(int(a)) + groups.pop(int(b))
            wcss.append(sum(
                np.square(block - block.mean(axis=0)).sum()
                for block in (points[members] for members in groups.values())
            ))
        return np.log(wcss[::-1])

    def test_gap_on_both_axes_matches_direct_centroid_dispersion(self):
        from scipy.cluster.hierarchy import linkage
        from scipy.spatial.distance import pdist

        options = {**self.options, "Direction": "Rows and columns", "Linkage": "complete",
                   "Scale columns": "Center", "Distance": "cityblock", "Scaled data": True}
        base = hierarchical_result(self.frame, options)
        result = hierarchical_result(self.frame, {**options, "Gap data": True,
                                                 "Gap reference datasets": 7, "Gap seed": 91})
        for name, old in base.tables.items():
            pd.testing.assert_frame_equal(result.tables[name], old)
        values = base.tables["Scaled data"].to_numpy()
        for axis, points in (("Row", values), ("Column", values.T)):
            tree = result.tables[f"{axis} Merges"].to_numpy()
            observed = self._gap_oracle(tree, points)
            references = []
            for index in range(7):
                reference = np.random.default_rng([91, index]).uniform(
                    points.min(axis=0), points.max(axis=0), points.shape)
                references.append(self._gap_oracle(linkage(pdist(reference, "cityblock"), "complete"), reference))
            mean = np.mean(references, axis=0)
            gap = mean - observed
            se = np.std(references, axis=0) * np.sqrt(1 + 1/7)
            recommended = next((i for i in range(len(gap) - 1) if gap[i] >= gap[i + 1] - se[i + 1]),
                               len(gap) - 1)
            table = result.tables[f"{axis} Gap data"]
            np.testing.assert_array_equal(table["Number of clusters"], np.arange(1, len(points)))
            np.testing.assert_allclose(table["Log W observed"], observed, rtol=0, atol=8e-15)
            np.testing.assert_allclose(table["Mean log W reference"], mean, rtol=0, atol=8e-15)
            np.testing.assert_allclose(table["Gap"], gap, rtol=0, atol=8e-15)
            np.testing.assert_allclose(table["Gap SE"], se, rtol=0, atol=8e-15)
            np.testing.assert_array_equal(table["Recommended"], np.arange(len(gap)) == recommended)
        self.assertEqual(result.figure.axes[0].get_title(), "Dendrogram of rows")

    def test_linear_ward_gap_uses_linear_reference_fits_for_primary_and_linked_plots(self):
        from scipy.cluster.hierarchy import linkage
        from scipy.spatial.distance import pdist
        from analisi.analysis_chain import result_frame
        from analisi.workbench import analyse

        options = {**self.options, "Linkage": "ward-linear", "Distance": "cityblock",
                   "Scale columns": "None", "Gap reference datasets": 5, "Gap seed": 91,
                   "Scaled data": True}
        source = hierarchical_result(self.frame, options)
        fitted = hierarchical_result(self.frame, {**options, "Gap data": True})
        values = source.tables["Scaled data"].to_numpy()
        logs = []
        for index in range(5):
            reference = np.random.default_rng([91, index]).uniform(
                values.min(axis=0), values.max(axis=0), values.shape)
            # Ward on square roots gives the same merge order under the linear recurrence.
            tree = linkage(np.sqrt(pdist(reference, "cityblock")), method="ward")
            logs.append(self._gap_oracle(tree, reference))
        table = fitted.tables["Gap data"]
        np.testing.assert_allclose(table["Mean log W reference"], np.mean(logs, axis=0), atol=8e-15, rtol=0)
        graph = analyse("Hierarchy graph", result_frame(source, "Merges"), {"Graph output": "Gap plot"})
        np.testing.assert_allclose(np.asarray(graph.figure.axes[0].lines[0].get_ydata(), dtype=float),
                                   table["Gap"], atol=8e-15, rtol=0)

    def test_gap_linked_plot_reuses_parent_settings_and_observed_merges(self):
        from unittest.mock import patch
        from analisi.analysis_chain import result_frame
        from analisi.workbench import analyse

        options = {**self.options, "Direction": "Rows and columns", "Gap reference datasets": 5, "Gap seed": 3}
        source = hierarchical_result(self.frame, options)
        output = {"Graph output": "Gap plot"}
        primary = hierarchical_result(self.frame, {**options, **output})
        with patch("analisi.hierarchical_workbench.hierarchical", side_effect=AssertionError("unexpected fit")):
            linked = analyse("Hierarchy graph", result_frame(source, "Row Merges"),
                             {**output, "Hierarchy axis": "Columns"})
        self.assertEqual(len(primary.figure.axes), 2)
        axis, = linked.figure.axes
        table = primary.tables["Column Gap data"]
        np.testing.assert_array_equal(axis.lines[0].get_xdata(), table["Number of clusters"])
        np.testing.assert_array_equal(axis.lines[0].get_ydata(), table["Gap"])
        self.assertTrue(all(k == int(k) for k in axis.get_xticks()))

    def test_gap_handles_zero_dispersion_and_unrepresentable_sums_of_squares(self):
        options = {"Variables": ["X"], "Distance": "cityblock", "Linkage": "single",
                   "Graph output": "Gap plot", "Gap reference datasets": 5}
        result = hierarchical_result(pd.DataFrame({"X": [1., 1., 1.]}), options)
        self.assertTrue(result.tables["Gap data"]["Gap"].isna().all())
        self.assertFalse(result.tables["Gap data"]["Recommended"].any())
        ordinary = hierarchical_result(pd.DataFrame({"X": [0., 0.9, 1.7]}), options).tables["Gap data"]
        large = hierarchical_result(pd.DataFrame({"X": [0., 9e307, 1.7e308]}), options).tables["Gap data"]
        np.testing.assert_allclose(large["Gap"], ordinary["Gap"], rtol=0, atol=1e-14)
        np.testing.assert_allclose(large["Log W observed"] - ordinary["Log W observed"], 2*np.log(1e308),
                                   rtol=0, atol=3e-13)

    def test_component_reference_uses_manhattan_pair_dispersion_at_every_cut(self):
        from scipy.spatial.distance import pdist
        from analisi.hierarchical_gap import COMPONENT_REFERENCE, GAP_REFERENCE, GAP_SD

        options = {**self.options, "Distance": "cityblock", "Graph output": "Gap plot",
                   "Scaled data": True, "Gap reference datasets": 5, "Gap seed": 1,
                   GAP_REFERENCE: COMPONENT_REFERENCE}
        result = hierarchical_result(self.frame, options)
        points = result.tables["Scaled data"].to_numpy()
        tree = result.tables["Merges"].to_numpy()
        groups = {i: [i] for i in range(len(points))}
        expected = []
        for node, (left, right, *_) in enumerate(tree, len(points)):
            groups[node] = groups.pop(int(left)) + groups.pop(int(right))
            expected.append(sum(np.square(pdist(points[rows], "cityblock")).sum() / len(rows)
                                for rows in groups.values()))
        table = result.tables["Gap data"]
        np.testing.assert_allclose(table["Log W observed"], np.log(expected[::-1]))
        self.assertIn(GAP_SD, table)
        self.assertTrue(np.isfinite(table["Mean log W reference"]).all())
        self.assertTrue((table[GAP_SD] > 0).all())
        repeated = hierarchical_result(self.frame, options).tables["Gap data"]
        pd.testing.assert_frame_equal(repeated, table)

    def test_component_reference_validates_work_and_metric(self):
        from analisi.field_error import FieldError
        from analisi.hierarchical_gap import COMPONENT_REFERENCE, GAP_REFERENCE
        from analisi.hierarchical_workbench import check_hierarchical_options

        options = {"Variables": ["X", "Y"], "Gap data": True, GAP_REFERENCE: COMPONENT_REFERENCE}
        frame = pd.DataFrame({"X": np.arange(200), "Y": np.arange(200)**2})
        with self.assertRaises(FieldError) as size_error:
            check_hierarchical_options(frame, options)
        self.assertEqual(size_error.exception.field, GAP_REFERENCE)
        with self.assertRaisesRegex(FieldError, "Euclidean and Manhattan"):
            check_hierarchical_options(frame.iloc[:10], {**options, "Distance": "chebyshev"})
        check_hierarchical_options(frame.iloc[:10], options)

    def test_component_reference_reports_population_sd_and_cancels_between_cuts(self):
        from itertools import islice
        from threading import Event
        from unittest.mock import patch
        from analisi.hierarchical_gap import COMPONENT_REFERENCE, GAP_REFERENCE, GAP_SD, _component_wcss
        from analisi.kmeans_reference import uniform_draws
        from analisi.monte_carlo import MonteCarloCancelled

        frame = pd.DataFrame({"X": [0., 1., 4., 7., 9.]})
        options = {"Variables": ["X"], "Gap data": True, "Gap reference datasets": 5, "Gap seed": 9,
                   GAP_REFERENCE: COMPONENT_REFERENCE}
        logs = []
        for seed in range(9, 14):
            values = 9 * np.asarray(list(islice(uniform_draws(seed), len(frame))))
            logs.append(np.log(np.square(values - values.mean()).sum()))
        report = hierarchical_result(frame, options).tables["Gap data"]
        self.assertAlmostEqual(report["Mean log W reference"].iat[0], np.mean(logs))
        self.assertAlmostEqual(report[GAP_SD].iat[0], np.std(logs, ddof=0))

        from analisi.hartigan_wong import fit_hartigan_wong
        cancel = Event()

        def stop_after_first(*args, **kwargs):
            fit = fit_hartigan_wong(*args, **kwargs)
            cancel.set()
            return fit

        job = (np.array([0.]), np.array([9.]), frame.shape, np.eye(1), "euclidean", 9, np.arange(1, 5))
        with patch("analisi.hierarchical_gap.fit_hartigan_wong", side_effect=stop_after_first) as fit:
            with self.assertRaises(MonteCarloCancelled):
                _component_wcss(job, cancel)
        self.assertEqual(fit.call_count, 1)

    def test_gap_validation_and_cancellation_during_reference_fits(self):
        from unittest.mock import patch
        from threading import Event
        from analisi.field_error import FieldError
        from analisi.hierarchical_gap import _reference_wcss
        from analisi.monte_carlo import MonteCarloCancelled

        options = {**self.options, "Gap data": True, "Gap reference datasets": 5}
        for field, value in (("Gap reference datasets", 4), ("Gap seed", -1)):
            with self.subTest(field=field), self.assertRaises(FieldError) as failure:
                hierarchical_result(self.frame, {**options, field: value})
            self.assertEqual(failure.exception.field, field)
        cancel = Event()

        def run_one(job, flag):
            result = _reference_wcss(job, flag)
            cancel.set()
            return result

        with (patch("analisi.parallel.process_count", return_value=1),
              patch("analisi.hierarchical_gap._reference_wcss", side_effect=run_one)):
            with self.assertRaises(MonteCarloCancelled):
                hierarchical_result(self.frame, options, cancel=cancel)

    def test_merge_order_numbers_tied_cut_branches_in_tables_and_linked_graphs(self):
        from analisi.analysis_chain import result_frame
        from analisi.hierarchical_style import describe_hierarchical_artists
        from analisi.hierarchical_workbench import GROUP_NUMBERING, MERGE_ORDER
        from analisi.workbench import analyse

        points = pd.DataFrame({"X": [0., 0., 1., 1., 10., 10.], "Y": [0., 1., 0., 1., 10., 11.]})
        options = {"Variables": ["X", "Y"], "Linkage": "single", "Row cut": "Count", "Clusters": 3}
        original = hierarchical_result(points, options)
        result = hierarchical_result(points, {**options, GROUP_NUMBERING: MERGE_ORDER})
        expected = [3, 3, 3, 3, 1, 2]
        self.assertEqual(original.tables["Assignments"]["Cluster"].tolist(), [1, 1, 1, 1, 2, 3])
        self.assertEqual(result.tables["Assignments"]["Cluster"].tolist(), expected)
        np.testing.assert_array_equal(result.tables["Merges"]["Distance"], original.tables["Merges"]["Distance"])
        tree = describe_hierarchical_artists(result.figure)["row"]
        self.assertEqual(list(tree["cluster_ids"]), expected)
        graph = analyse("Hierarchy graph", result_frame(result, "Merges"),
                        {"Graph output": "Clustered data plot"})
        axis, = graph.figure.axes
        self.assertEqual([group.get_label() for group in axis.collections], ["Cluster 1", "Cluster 2", "Cluster 3"])
        for index, group in enumerate(axis.collections, 1):
            np.testing.assert_array_equal(group.get_offsets(), points[np.asarray(expected) == index])

    def test_height_cut_can_include_first_merge_below_all_distances(self):
        from analisi.hierarchical_linkage import HEIGHT_CUT_RULE, MERGE_SEQUENCE_CUT, MERGE_SEQUENCE_FIRST
        from analisi.hierarchical_workbench import GROUP_NUMBERING, MERGE_ORDER

        frame = pd.DataFrame({"X": [0., 0., 1., 1., 10., 10.], "Y": [0., 1., 0., 1., 10., 11.]})
        options = {"Variables": ["X", "Y"], "Linkage": "complete", "Row cut": "Cut height",
                   "Row cut height": .5, GROUP_NUMBERING: MERGE_ORDER}
        previous = hierarchical_result(frame, {**options, HEIGHT_CUT_RULE: MERGE_SEQUENCE_CUT})
        self.assertEqual(previous.tables["Assignments"]["Cluster"].nunique(), 6)
        result = hierarchical_result(frame, {**options, HEIGHT_CUT_RULE: MERGE_SEQUENCE_FIRST})
        self.assertEqual(result.tables["Assignments"]["Cluster"].tolist(), [5, 5, 1, 2, 3, 4])
        at_threshold = hierarchical_result(frame, {**options, "Row cut height": 1., HEIGHT_CUT_RULE: MERGE_SEQUENCE_FIRST})
        self.assertEqual(at_threshold.tables["Assignments"]["Cluster"].tolist(), [1, 1, 2, 2, 3, 3])

    def test_clustered_data_plots_original_coordinates_for_both_directions(self):
        frame = self.frame.rename(columns={"A": "Dose $"}).assign(C=[100., 110., 130., 600.])
        options = {**self.options, "Variables": ["Dose $", "B", "C"], "Direction": "Rows and columns",
                   "Scale columns": "Standardize", "Scale rows": "Center",
                   "Scaled data": True, "Graph output": "Clustered data plot"}
        result = hierarchical_result(frame, options)
        for key, axis, labels in zip(("Row", "Column"), result.figure.axes,
                                     [("Dose $", "B"), ("one", "two")], strict=True):
            raw = result.tables[f"{key} Assignments"]
            self.assertEqual((axis.get_xlabel(), axis.get_ylabel()), labels)
            self.assertFalse(axis.xaxis.label.get_parse_math())
            for group, collection in enumerate(axis.collections, 1):
                expected = raw.loc[raw["Cluster"] == group].iloc[:, :2].to_numpy()
                np.testing.assert_array_equal(collection.get_offsets(), expected)
                self.assertEqual(collection.get_label(), f"Cluster {group}")

    def test_clustered_data_link_uses_existing_cut_and_skips_an_uncut_direction(self):
        from unittest.mock import patch
        from analisi.analysis_chain import result_frame
        from analisi.field_error import FieldError
        from analisi.workbench import analyse

        options = {**self.options, "Direction": "Rows and columns", "Row cut": "No cut",
                   "Column cut": "Cut height", "Column cut height": 2.}
        source = hierarchical_result(self.frame, options)
        merges = result_frame(source, "Row Merges")
        plot = {"Graph output": "Clustered data plot"}
        with patch("analisi.hierarchical_workbench.hierarchical", side_effect=AssertionError("unexpected fit")):
            linked = analyse("Hierarchy graph", merges, plot)
            with self.assertRaises(FieldError) as error:
                analyse("Hierarchy graph", merges, {**plot, "Hierarchy axis": "Rows"})
        self.assertEqual(error.exception.field, "Hierarchy axis")
        axis, = linked.figure.axes
        self.assertIn("columns", axis.get_title())
        expected = source.tables["Column Assignments"]
        groups = list(axis.collections)
        self.assertEqual(len(groups), expected["Cluster"].nunique())
        for group, collection in enumerate(groups, 1):
            values = expected.loc[expected["Cluster"] == group].iloc[:, :2].to_numpy()
            np.testing.assert_array_equal(collection.get_offsets(), values)

    def test_clustered_data_single_measure_and_uncut_validation(self):
        from analisi.field_error import FieldError

        points = pd.DataFrame({"Reading": [0., 1., 9., 10.]})
        options = {"Variables": ["Reading"], "Scale columns": "Standardize",
                   "Row cut": "Count", "Clusters": 2, "Graph output": "Clustered data plot"}
        axis, = hierarchical_result(points, options).figure.axes
        self.assertEqual((axis.get_xlabel(), axis.get_ylabel()), ("Cluster", "Reading"))
        np.testing.assert_array_equal(axis.collections[0].get_offsets(), [[1., 0.], [1., 1.]])
        np.testing.assert_array_equal(axis.collections[1].get_offsets(), [[2., 9.], [2., 10.]])
        with self.assertRaises(FieldError) as error:
            hierarchical_result(points, {**options, "Row cut": "No cut"})
        self.assertEqual(error.exception.field, "Graph output")
        with self.assertRaises(FieldError) as error:
            hierarchical_result(points, {**options, "Row cut": "No cut", "Graph output": "Dendrogram",
                                         "Add linked hierarchy graphs": ["Clustered data plot"]})
        self.assertEqual(error.exception.field, "Add linked hierarchy graphs")

    def test_clustered_data_with_many_groups_keeps_color_scale_vectorial(self):
        from io import StringIO

        points = pd.DataFrame({"X": np.arange(30.), "Y": np.arange(30.) ** 2})
        options = {"Variables": list(points), "Clusters": 24, "Graph output": "Clustered data plot"}
        figure = hierarchical_result(points, options).figure
        plot, color_scale = figure.axes
        self.assertEqual(len(plot.collections[0].get_offsets()), len(points))
        self.assertEqual(color_scale.get_ylabel(), "Cluster")
        svg = StringIO()
        figure.savefig(svg, format="svg")
        self.assertNotIn("<image", svg.getvalue())

    def test_finite_elbow_data_near_largest_float(self):
        data = pd.DataFrame({"X": [0., 1.4e154]})
        result = hierarchical_result(data, {"Variables": ["X"], "Distance": "cityblock", "Elbow data": True})
        self.assertAlmostEqual(result.tables["Elbow data"]["WCSS"].iloc[0] / 1e307, 9.8)

    def test_generated_heatmap_and_dendrogram_labels_follow_language(self):
        from analisi.i18n import active_language, set_language

        self.addCleanup(set_language, active_language())
        options = {**self.options, "Direction": "Rows and columns"}
        for language, title, color, tree, distance in (
            ("en", "Hierarchical clustering · Heat map", "Value", "Dendrogram of rows", "Merge distance"),
            ("it", "Raggruppamento gerarchico · Mappa di calore", "Valore", "Dendrogramma delle righe",
             "Distanza di fusione"),
        ):
            with self.subTest(language=language):
                set_language(language)
                heat = hierarchical_result(self.frame, {**options, "Graph output": "Heat map"}).figure
                self.assertEqual(heat.texts[0].get_text(), title)
                self.assertEqual(heat.axes[-1].get_ylabel(), color)
                dendrogram = hierarchical_result(self.frame, options).figure
                self.assertEqual(dendrogram.axes[0].get_title(), tree)
                self.assertEqual(dendrogram.axes[0].get_ylabel(), distance)

    def test_cluster_count_plots_localize_generated_captions(self):
        from analisi.i18n import active_language, set_language

        self.addCleanup(set_language, active_language())
        set_language("it")
        options = {**self.options, "Direction": "Rows and columns"}
        for output, caption, metric in (
            ("Elbow plot", "Grafico a gomito", "WCSS"),
            ("Silhouette plot", "Grafico della silhouette", "Silhouette media"),
        ):
            with self.subTest(output=output):
                result = hierarchical_result(self.frame, {**options, "Graph output": output})
                row_axis, column_axis = result.figure.axes
                self.assertEqual(row_axis.get_title(), f"{caption} (righe)")
                self.assertEqual(column_axis.get_title(), f"{caption} (colonne)")
                self.assertEqual(row_axis.get_xlabel(), "Numero di gruppi")
                self.assertEqual(column_axis.get_ylabel(), metric)
                for axis in (row_axis, column_axis):
                    ticks = axis.get_xticks()
                    np.testing.assert_array_equal(ticks, np.rint(ticks))

    def test_dual_heatmap_axes_align_and_values_follow_both_leaf_orders(self):
        options = {**self.options, "Direction": "Rows and columns", "Graph output": "Heat map",
                   "Column clusters": 2, "Scale columns": "Center", "Scaled data": True}
        result = hierarchical_result(self.frame, options)
        self.assertIn("Row Assignments", result.tables)
        self.assertIn("Column Merges", result.tables)
        heat, left, top, color = result.figure.axes
        self.assertEqual(heat.get_ylim(), left.get_ylim())
        self.assertEqual(heat.get_xlim(), top.get_xlim())
        self.assertEqual(color.get_ylabel(), "Value")
        variables = self.options["Variables"]
        row = hierarchical(self.frame, variables, 2, column_scale="center")
        column = hierarchical(self.frame, variables, 2, column_scale="center", axis="columns")
        rows = _coordinates(row.tree, row.labels)[0]
        cols = _coordinates(column.tree, column.labels)[0]
        expected = result.tables["Scaled data"].to_numpy()[np.ix_(rows, cols)]
        np.testing.assert_allclose(heat.images[0].get_array(), expected)
        self.assertEqual([tick.get_text() for tick in heat.get_xticklabels()],
                         [variables[i] for i in cols])

    def test_heat_map_references_match_every_drawn_cell_with_missing_data(self):
        from analisi.cluster_points import PLOT_CELLS
        from analisi.hierarchical_workbench import SCALE_AVAILABLE
        from analisi.worksheet_column_identity import COLUMN_IDS
        from analisi.worksheet_row_identity import ROW_SPANS, current_spans

        self.frame.loc[1, "A"] = np.nan
        self.frame.attrs.update({"dataset_uid": "sheet", ROW_SPANS: current_spans(self.frame),
                                 COLUMN_IDS: {name: f"col-{name}" for name in self.frame}})
        options = {**self.options, "Graph output": "Heat map", "Scale columns": "None", "Leaf ordering": "Optimal"}
        cases = {
            "Rows": ({1, 3, 4}, {"A", "B", "C"}),
            "Columns": ({1, 2, 3, 4}, {"B", "C"}),
            "Rows and columns": ({1, 3, 4}, {"B", "C"}),
        }
        for enabled in (False, True):
            for direction, (rows, columns) in cases.items():
                with self.subTest(available_scaling=enabled, direction=direction):
                    result = hierarchical_result(self.frame, {**options, SCALE_AVAILABLE: enabled,
                                                              "Direction": direction})
                    axis = result.figure.axes[0]
                    source = getattr(axis, PLOT_CELLS)
                    names = [name for name, _ in source.columns.names_and_ids]
                    self.assertEqual(set(source.rows.positions), rows if enabled else {1, 3, 4})
                    self.assertEqual(set(names), columns if enabled else {"A", "B", "C"})
                    np.testing.assert_array_equal(axis.images[0].get_array(),
                                                  self.frame.iloc[source.rows.positions - 1][names].to_numpy())
                    self.assertEqual(source.columns.names_and_ids, tuple((name, f"col-{name}") for name in names))

    def test_distance_and_cophenetic_diagnostics_match_fixed_coordinates(self):
        frame = pd.DataFrame({"ID": ["dup", "dup", "far"], "X": [0., 2., 10.]})
        result = hierarchical_result(frame, {"Variables": ["X"], "Observation labels": "ID",
                                     "Clusters": 2, "Distance matrix": True, "Cophenetic distances": True,
                                     "Cophenetic correlation": True, "Matrix format": "Lower triangle"})
        d, c = result.tables["Distance matrix"], result.tables["Cophenetic distances"]
        self.assertEqual(len(set(d.columns)), 3)
        self.assertTrue(np.isnan(d.iat[0, 1]))
        np.testing.assert_allclose([d.iat[1, 0], d.iat[2, 0], d.iat[2, 1]], [2, 10, 8])
        np.testing.assert_allclose([c.iat[1, 0], c.iat[2, 0], c.iat[2, 1]], [2, 9, 9])
        self.assertAlmostEqual(result.tables["Cophenetic correlation"].iat[0, 0],
                               np.corrcoef([2, 10, 8], [2, 9, 9])[0, 1])

    def test_distance_heat_maps_follow_the_same_order_on_both_axes(self):
        from unittest.mock import patch
        from analisi.analysis_chain import result_frame
        from analisi.cluster_points import PLOT_CELLS, SourceRows
        from analisi.workbench import analyse
        from analisi.worksheet_column_identity import COLUMN_IDS
        from analisi.worksheet_row_identity import ROW_SPANS, current_spans

        frame = pd.DataFrame({"ID": ["a", "b", "c"], "X": [0., 10., 2.], "Y": [0., 6., 1.]})
        frame.attrs.update({"dataset_uid": "sheet", ROW_SPANS: current_spans(frame),
                            COLUMN_IDS: {"X": "col-X", "Y": "col-Y"}})
        options = {"Variables": ["X", "Y"], "Direction": "Rows and columns", "Observation labels": "ID",
                   "Distance": "cityblock", "Column clusters": 2, "Leaf ordering": "Optimal",
                   "Distance matrix": True, "Matrix format": "Lower triangle"}
        for axis, labels, distances in (
            ("Row", ["a", "b", "c"], [[0., 16., 3.], [16., 0., 13.], [3., 13., 0.]]),
            ("Column", ["X", "Y"], [[0., 5.], [5., 0.]]),
        ):
            with self.subTest(axis=axis):
                settings = {"Graph output": f"{axis} distance heat map"}
                primary = hierarchical_result(frame, {**options, **settings})
                context = result_frame(primary, "Row Merges")
                with patch("analisi.hierarchical_workbench.hierarchical", side_effect=AssertionError("unexpected fit")):
                    linked = analyse("Hierarchy graph", context, settings)
                self.assertTrue(np.isnan(primary.tables[f"{axis} Distance matrix"].iat[0, 1]))
                for figure in (primary.figure, linked.figure):
                    heat, left, top, color = figure.axes
                    self.assertEqual(heat.get_ylim(), left.get_ylim())
                    self.assertEqual(heat.get_xlim(), top.get_xlim())
                    self.assertEqual(color.get_ylabel(), "Distance")
                    displayed = [tick.get_text() for tick in heat.get_xticklabels()]
                    self.assertCountEqual(displayed, labels)
                    self.assertEqual(displayed, [tick.get_text() for tick in heat.get_yticklabels()])
                    order = [labels.index(label) for label in displayed]
                    expected = np.asarray(distances)[np.ix_(order, order)]
                    np.testing.assert_array_equal(heat.images[0].get_array(), expected)
                    source = getattr(heat, PLOT_CELLS).observations
                    if axis == "Row":
                        self.assertIsInstance(source, SourceRows)
                        np.testing.assert_array_equal(source.positions, np.asarray(order) + 1)
                    else:
                        self.assertEqual(source.names_and_ids, tuple((name, f"col-{name}") for name in displayed))

    def test_no_cut_uses_one_branch_color(self):
        result = hierarchical_result(self.frame, {**self.options, "Row cut": "No cut"})
        self.assertNotIn("Assignments", result.tables)
        self.assertEqual(len(set(map(tuple, result.figure.axes[0].collections[0].get_colors()))), 1)

    def test_blank_observation_label_uses_original_worksheet_row(self):
        frame = pd.DataFrame({"Name": ["Omitted", None, "Sample 3"], "X": [np.nan, 0., 2.]})
        result = hierarchical_result(frame, {"Variables": ["X"], "Observation labels": "Name", "Clusters": 2})
        names = {tick.get_text() for tick in result.figure.axes[0].get_xticklabels()}
        self.assertEqual(names, {"Row 2", "Sample 3"})

    def test_literal_labels_render_in_tree_and_heat_map(self):
        frame = self.frame.rename(columns={"A": r"Label $\bad$"})
        options = {**self.options, "Variables": [r"Label $\bad$", "B", "C"],
                   "Direction": "Rows and columns"}
        frame.loc[0, "Label"] = r"Sample $\bad$"
        for output in ("Dendrogram", "Heat map"):
            with self.subTest(output=output):
                result = hierarchical_result(frame, {**options, "Graph output": output})
                FigureCanvasAgg(result.figure).draw()

    def test_cophenetic_correlation_is_invariant_to_large_distance_scale(self):
        frame = pd.DataFrame({"X": [0., 2e200, 10e200]})
        result = hierarchical_result(frame, {"Variables": ["X"], "Clusters": 2, "Distance": "cityblock",
                                     "Cophenetic correlation": True})
        self.assertAlmostEqual(result.tables["Cophenetic correlation"].iat[0, 0],
                               np.corrcoef([2, 10, 8], [2, 9, 9])[0, 1])

    def test_deep_chain_can_be_rendered_without_recursion(self):
        n = 1800
        tree = np.column_stack((np.r_[0, np.arange(n, 2 * n - 2)], np.arange(1, n),
                                np.arange(1, n), np.arange(2, n + 1)))
        order, paths, colors = _coordinates(tree, None)
        np.testing.assert_equal(order, np.arange(n))
        self.assertEqual(paths.shape, (n - 1, 4, 2))
        self.assertFalse(colors.any())

    def test_clustered_data_contour_styles_are_independent_by_direction_and_separate_from_dendrogram(self):
        from unittest.mock import patch
        from analisi.analysis_chain import result_frame
        from analisi.ellipse_workbench import DATA_ELLIPSE, GROUP_STYLES
        from analisi.hierarchical_workbench import (
            ALL_TREES, CLUSTERED_DATA_PLOT, PROJECTION_FIELDS, hierarchy_graph, hierarchy_projection_choices,
        )

        frame = pd.DataFrame({
            "ID": [f"r{i}" for i in range(1, 9)],
            "M1": [0., 0., 2., 2., 20., 20., 22., 22.],
            "M2": [0., 2., 0., 2., 20., 22., 20., 22.],
            "M3": [2., 0., 1., 1., 22., 20., 21., 21.],
            "M4": [2., 2., 1., 0., 22., 22., 21., 20.],
            "M5": [60., 60., 62., 62., 85., 85., 87., 87.],
            "M6": [60., 62., 60., 62., 85., 87., 85., 87.],
            "M7": [62., 60., 61., 61., 87., 85., 86., 86.],
            "M8": [62., 62., 61., 60., 87., 87., 86., 85.],
        })
        fit = hierarchical_result(frame, {
            "Variables": [f"M{i}" for i in range(1, 9)],
            "Observation labels": "ID",
            "Direction": "Rows and columns",
            "Scale columns": "None",
            "Scale rows": "None",
            "Distance": "euclidean",
            "Linkage": "average",
            "Row cut": "Count",
            "Clusters": 2,
            "Column cut": "Count",
            "Column clusters": 2,
        })
        source = result_frame(fit, "Row Merges")
        choices = hierarchy_projection_choices(source)
        row_x, row_y = PROJECTION_FIELDS["Row"]
        col_x, col_y = PROJECTION_FIELDS["Column"]
        row_coords = {label: token for token, label in choices[row_x]}
        col_coords = {label: token for token, label in choices[col_x]}
        styles = {
            "row": {"int:2": {"Border width": 3.25}},
            "column": {"int:2": {"Border width": 1.75}},
        }
        base = {
            "Graph output": CLUSTERED_DATA_PLOT,
            "Ellipse": DATA_ELLIPSE,
            row_x: row_coords["M1"], row_y: row_coords["M2"],
            col_x: col_coords["r1"], col_y: col_coords["r2"],
        }
        with patch("analisi.hierarchical_workbench.hierarchical", side_effect=AssertionError("unexpected fit")):
            rows_only = hierarchy_graph(source, {**base, "Hierarchy axis": "Rows", GROUP_STYLES: styles})
            cols_only = hierarchy_graph(source, {**base, "Hierarchy axis": "Columns", GROUP_STYLES: styles})
            both = hierarchy_graph(source, {**base, "Hierarchy axis": ALL_TREES, GROUP_STYLES: styles})
            cleared = hierarchy_graph(source, {**base, "Hierarchy axis": ALL_TREES})
            dendro = hierarchy_graph(source, {"Graph output": "Dendrogram", GROUP_STYLES: styles})

        self.assertEqual([line.get_linewidth() for line in rows_only.figure.axes[0].lines], [1.5, 3.25])
        self.assertEqual([line.get_linewidth() for line in cols_only.figure.axes[0].lines], [1.5, 1.75])
        row_ax, col_ax = both.figure.axes
        self.assertEqual([line.get_linewidth() for line in row_ax.lines], [1.5, 3.25])
        self.assertEqual([line.get_linewidth() for line in col_ax.lines], [1.5, 1.75])
        # Removing the overrides restores global border width cleanly.
        self.assertEqual([line.get_linewidth() for line in cleared.figure.axes[0].lines], [1.5, 1.5])
        self.assertEqual([line.get_linewidth() for line in cleared.figure.axes[1].lines], [1.5, 1.5])
        # Dendrogram branches remain on dendrogram settings, unaffected by contour group styles.
        for axis in dendro.figure.axes:
            np.testing.assert_allclose(axis.collections[0].get_linewidths(), [1.4])


if __name__ == "__main__":
    unittest.main()
