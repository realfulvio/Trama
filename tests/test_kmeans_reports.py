"""The K-means report sheets must agree with the fitted partitions and preserve old recipes."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import numpy as np
import pandas as pd

from analisi import advanced, kmeans_options as k, kmeans_reports as reports
from analisi.analysis_chain import result_frame
from analisi.data import load_tables
from analisi.field_error import FieldError
from analisi.legacy_recipes import restore_recipe
from analisi.legacy_restore import LEGACY_TITLE, SAVED_XY
from analisi.workbench import analyse
from tests.test_legacy_recipes import source, var


class KmeansReportTests(unittest.TestCase):
    def setUp(self):
        self.frame = pd.DataFrame({"x": [0., 2., None, 10., 12.],
                                   "Batch": ["a", "b", "b", "a", "a"]}, index=[7, 9, 13, 18, 24])
        self.fit = {"Variables": ["x"], "Clusters": 2, "Standardize": False, "Seed": 42,
                    k.ALGORITHM: k.HARTIGAN, k.INITIAL_ROWS: "1, 4"}

    def test_linked_fixed_fit_preserves_complete_row_positions_and_count(self):
        from analisi.cluster_points import PLOT_POINTS
        from analisi.worksheet_row_identity import ROW_SPANS
        from trama_qt.frozen_output import capture, restore

        frame = self.frame.assign(signal=[12., 20., 80., 100., 110.], Cluster=9.)
        frame.attrs.update(dataset_uid="observations", **{ROW_SPANS: ()})
        fit = analyse(k.CLUSTERING, frame, {**self.fit, "Variables": ["x", "signal", "Cluster"],
                                           k.ALGORITHM: k.LLOYD})
        self.assertEqual(reports.partition_source_table(fit), "Assignments")
        source = result_frame(fit, "Assignments")
        options = reports.partition_plot_defaults(source)
        self.assertNotIn(reports.PARTITION_COUNT, options)
        with patch("analisi.stats.kmeans", side_effect=AssertionError("unexpected fit")):
            graph = reports.partition_plot(source, options)
        pd.testing.assert_frame_equal(graph.tables["Plot values"],
                                      source[["x", "signal", "Cluster (2)"]])
        points = getattr(graph.figure.axes[0], PLOT_POINTS)
        self.assertEqual(points.source.positions.tolist(), [1, 2, 4, 5])
        self.assertEqual(points.source.dataset_uid, "observations")
        snapshot, _ = capture(fit)
        restored = result_frame(restore(snapshot), "Assignments")
        frozen = reports.partition_plot(restored, options)
        self.assertFalse(hasattr(frozen.figure.axes[0], PLOT_POINTS))
        pd.testing.assert_frame_equal(frozen.tables["Plot values"], graph.tables["Plot values"])

    def test_primary_assignments_never_replace_a_fitted_variable_named_cluster(self):
        frame = pd.DataFrame({"Cluster": [10., 11., None, 90., 91.],
                              "Cluster (2)": [101., 100., 123., 1., 0.]}, index=[7, 9, 13, 18, 24])
        options = {**self.fit, "Variables": list(frame.columns), k.ALGORITHM: k.LLOYD}
        comparison = {**options, "Minimum k": 2, "Maximum k": 2, "Criterion": "Silhouette"}
        for method, recipe in ((k.CLUSTERING, options), (k.SELECTION, comparison)):
            with self.subTest(method=method):
                result = analyse(method, frame, recipe).tables["Assignments"]
                self.assertEqual(list(result.columns), ["Cluster", "Cluster (2)", "Cluster (3)"])
                pd.testing.assert_frame_equal(result[list(frame.columns)], frame.dropna())
                left, right, third, fourth = result["Cluster (3)"]
                self.assertEqual(left, right)
                self.assertEqual(third, fourth)
                self.assertNotEqual(left, third)

    def test_linked_cluster_plot_uses_original_coordinates_and_each_fitted_partition(self):
        frame = self.frame.assign(signal=[12., 20., 80., 100., 110.], **{"Cluster (k=2)": 9})
        opts = {**self.fit, "Variables": ["x", "signal"], "Standardize": True, "Maximum k": 3,
                "Criterion": k.MANUAL_COMPARISON, k.ALGORITHM: k.LLOYD, reports.ASSIGNMENTS: True}
        scan = analyse(k.SELECTION, frame, opts)
        linked = result_frame(scan, reports.ASSIGNMENTS_TABLE)
        self.assertEqual(reports.partition_plot_choices(linked), {
            "Number of clusters": (1, 2, 3), "X": ("x", "signal"), "Y": ("x", "signal"),
        })
        with patch("analisi.workbench.kmeans_scan", side_effect=AssertionError("Unexpected second fit")):
            for count, group in ((2, "Cluster (k=2) (2)"), (3, "Cluster (k=3)")):
                view = analyse(reports.PARTITION_GRAPH, linked, {"Number of clusters": count, "X": "signal", "Y": "x"})
                axes, = view.figure.axes
                self.assertEqual((axes.get_xlabel(), axes.get_ylabel()), ("signal", "x"))
                assignment = scan.tables[reports.ASSIGNMENTS_TABLE]
                for label, series in enumerate(axes.collections, 1):
                    expected = assignment.loc[assignment[group].eq(label), ["signal", "x"]]
                    np.testing.assert_array_equal(series.get_offsets(), expected.to_numpy())
                self.assertEqual(len(axes.collections), count)
                self.assertEqual(sum(len(artist.get_offsets()) for artist in axes.collections), 4)
            with self.assertRaises(FieldError) as caught:
                analyse(reports.PARTITION_GRAPH, linked, {"Number of clusters": 4, "X": "signal", "Y": "x"})
            self.assertEqual(caught.exception.field, "Number of clusters")

    def test_linked_cluster_plot_keeps_all_groups_with_a_compact_color_scale(self):
        from analisi.analysis_chain import RESULT_CONTEXT
        from matplotlib.colors import to_rgba

        frame = pd.DataFrame({"x": range(30), "y": range(30), "Group": range(1, 31)})
        frame.attrs[RESULT_CONTEXT] = reports.AssignmentPlotData(("x", "y"), {30: "Group"}, 30)
        plot = reports.partition_plot(frame, {"Number of clusters": 30, "X": "x", "Y": "y"})
        axes, scale = plot.figure.axes
        np.testing.assert_array_equal(axes.collections[0].get_array(), np.arange(1, 31))
        ticks = scale.get_yticks()
        self.assertEqual((ticks[0], ticks[-1]), (1, 30))
        self.assertLessEqual(len(ticks), 7)
        self.assertTrue(np.all(np.diff(ticks) > 0))
        groups = np.repeat(np.arange(1, 31), 4)
        frame = pd.DataFrame({"x": groups + np.tile([0., 1., 1., 0.], 30),
                              "y": groups + np.tile([0., 0., 1., 1.], 30), "Group": groups})
        frame.attrs[RESULT_CONTEXT] = reports.AssignmentPlotData(("x", "y"), {30: "Group"}, 30)
        plot = reports.partition_plot(frame, {"Number of clusters": 30, "X": "x", "Y": "y", "Ellipse": "Convex hull"})
        axes, scale = plot.figure.axes
        self.assertEqual(len(axes.lines), 30)
        self.assertEqual(plot.tables["Confidence overlays"]["N"].tolist(), [4] * 30)
        expected = axes.collections[0].to_rgba(np.arange(1, 31))
        np.testing.assert_array_equal([to_rgba(line.get_color()) for line in axes.lines], expected)

    def test_linked_cluster_overlays_follow_fitted_groups_and_original_units(self):
        from math import log, sqrt
        from matplotlib.colors import to_rgba
        from analisi.analysis_chain import RESULT_CONTEXT
        from analisi.presentation import apply_style

        frame = pd.DataFrame({"x": [1., 3., 3., 1., 10., 12., 12., 10., 20., 1000.],
                              "y": [2., 2., 4., 4., 21., 21., 23., 23., 25., 1000.],
                              "Group": [1, 1, 1, 1, 2, 2, 2, 2, 3, np.nan]}).iloc[::-1]
        frame.attrs[RESULT_CONTEXT] = reports.AssignmentPlotData(("x", "y"), {3: "Group"}, 3)
        options = {"Number of clusters": 3, "X": "x", "Y": "y", "Ellipse": "Data ellipse", "Level (%)": 90.}
        plot = reports.partition_plot(frame, options)
        summary = plot.tables["Confidence overlays"]
        self.assertEqual(summary["Group"].tolist(), ["1", "2", "3"])
        self.assertEqual(summary["N"].tolist(), [4, 4, 1])
        self.assertIn("Unavailable", summary.loc[2, "Status"])
        axes, = plot.figure.axes
        self.assertEqual(len(axes.lines), 2)
        for line, dots, center in zip(axes.lines, axes.collections[:2], ((2., 3.), (11., 22.)), strict=True):
            np.testing.assert_allclose(np.linalg.norm(line.get_xydata() - center, axis=1), sqrt(-8 / 3 * log(.1)))
            self.assertEqual(to_rgba(line.get_color()), tuple(dots.get_facecolor()[0]))
        apply_style(plot.figure, {"xscale": "log"})
        self.assertTrue(all(not line.get_visible() for line in axes.lines))
        self.assertTrue(all(dots.get_visible() for dots in axes.collections))

        pooled = reports.partition_plot(frame, {**options, "Ellipse grouping": "All XY data"})
        self.assertEqual(pooled.tables["Confidence overlays"]["N"].tolist(), [9])
        with self.assertRaises(FieldError) as caught:
            reports.partition_plot(frame, {**options, "Level (%)": 100.})
        self.assertEqual(caught.exception.field, "Level (%)")

        frame.attrs[RESULT_CONTEXT] = reports.AssignmentPlotData(("x",), {3: "Group"}, 3)
        with self.assertRaises(FieldError) as caught:
            reports.partition_plot(frame, {**options, "Y": None})
        self.assertEqual(caught.exception.field, "Ellipse")

    def test_assignment_overlay_appearance_keeps_geometry_and_fitted_assignments(self):
        from matplotlib.colors import to_rgba
        from analisi.analysis_chain import RESULT_CONTEXT

        frame = pd.DataFrame({"X": [1., 1., 3., 3., 10., 10., 12., 12.],
                              "Y": [2., 4., 2., 4., 21., 23., 21., 23.],
                              "Group": [1] * 4 + [2] * 4})
        frame.attrs[RESULT_CONTEXT] = reports.AssignmentPlotData(("X", "Y"), {2: "Group"}, 2)
        options = {"Number of clusters": 2, "X": "X", "Y": "Y", "Ellipse": "Data ellipse"}
        original = reports.partition_plot(frame, options)
        styled = reports.partition_plot(frame, {
            **options, "Fill": "Single color", "Fill color": "#b14738", "Fill opacity (%)": 24.5,
            "Border": "Single color", "Border color": "#174ba0", "Border opacity (%)": 70.0,
            "Border style": "Dashed", "Border width": 2.5, "Center marker": "Plus", "Center size": 9.0,
        })
        pd.testing.assert_frame_equal(original.tables["Confidence overlays"], styled.tables["Confidence overlays"])
        before, = original.figure.axes
        axes, = styled.figure.axes
        self.assertEqual(len(axes.patches), 2)
        for old, line, patch in zip(before.lines, axes.lines[:2], axes.patches, strict=True):
            np.testing.assert_array_equal(line.get_xydata(), old.get_xydata())
            self.assertEqual(line.get_linewidth(), 2.5)
            self.assertEqual(line.get_alpha(), .7)
            self.assertEqual(line.get_linestyle(), "--")
            self.assertEqual(to_rgba(line.get_color()), to_rgba("#174ba0"))
            self.assertEqual(patch.get_facecolor(), to_rgba("#b14738", .245))
        for marker in axes.lines[2:]:
            self.assertEqual(marker.get_marker(), "+")
            self.assertEqual(marker.get_markersize(), 9.0)
        for old, points in zip(before.collections, axes.collections, strict=True):
            np.testing.assert_array_equal(points.get_offsets(), old.get_offsets())
            np.testing.assert_array_equal(points.get_facecolors(), old.get_facecolors())

    def test_per_group_contour_styles_are_scoped_by_k_and_preserve_geometry_and_svg(self):
        from io import StringIO
        from matplotlib.colors import to_hex, to_rgba
        from analisi.analysis_chain import RESULT_CONTEXT
        from analisi.ellipse_workbench import ALL_POINTS, BY_GROUP, GROUP_STYLES, NONE, SINGLE_COLOR

        frame = pd.DataFrame({
            "X": [0., 0., 2., 2., 12., 12., 14., 14., 34., 34., 36., 36.],
            "Y": [0., 2., 0., 2., 15., 17., 15., 17., 22., 24., 22., 24.],
            "Z": [0., -2., 2., 0., 20., 18., 22., 20., 32., 30., 34., 32.],
        })
        scan = analyse(k.SELECTION, frame, {
            "Variables": ["X", "Y", "Z"], "Minimum k": 2, "Maximum k": 3, "Standardize": False,
            "Criterion": k.MANUAL_COMPARISON, "Seed": 42, k.ALGORITHM: k.HARTIGAN, reports.ASSIGNMENTS: True,
        })
        linked = result_frame(scan, reports.ASSIGNMENTS_TABLE)
        base_k3 = {"Number of clusters": 3, "X": "X", "Y": "Y", "Ellipse": "Data ellipse",
                   "Fill": BY_GROUP, "Border": BY_GROUP}
        override = {
            "Fill color": "#b14738", "Fill opacity (%)": 35.0,
            "Border color": "#174ba0", "Border opacity (%)": 45.0,
            "Border width": 2.5, "Border style": "Dashed",
        }
        styled_k3 = {**base_k3, GROUP_STYLES: {"k=3": {"int:2": override}}}

        with (patch("analisi.workbench.kmeans_scan", side_effect=AssertionError("unexpected scan fit")),
              patch("analisi.stats.kmeans", side_effect=AssertionError("unexpected kmeans fit"))):
            original = reports.partition_plot(linked, base_k3)
            styled = reports.partition_plot(linked, styled_k3)
            k2 = reports.partition_plot(linked, {**styled_k3, "Number of clusters": 2})
            pooled = reports.partition_plot(linked, {**styled_k3, "Ellipse grouping": ALL_POINTS})
            fill_only = reports.partition_plot(linked, {**styled_k3, "Border": SINGLE_COLOR, "Border color": "#222222"})
            hidden_fill = reports.partition_plot(linked, {
                **base_k3, GROUP_STYLES: {"k=3": {"int:2": {"Fill opacity (%)": 0.0}}},
            })
            hidden_border = reports.partition_plot(linked, {
                **base_k3, GROUP_STYLES: {"k=3": {"int:2": {"Border opacity (%)": 0.0}}},
            })

        pd.testing.assert_frame_equal(original.tables["Confidence overlays"], styled.tables["Confidence overlays"])
        pd.testing.assert_frame_equal(original.tables["Plot values"], styled.tables["Plot values"])
        self.assertEqual(styled.tables["Confidence overlays"]["N"].tolist(), [4, 4, 4])

        orig_ax, = original.figure.axes
        ax, = styled.figure.axes
        self.assertEqual(len(ax.lines), 3)
        self.assertEqual(len(ax.patches), 3)
        for index, (old_line, line, fill_patch, dots) in enumerate(
            zip(orig_ax.lines, ax.lines, ax.patches, ax.collections, strict=True), 1
        ):
            np.testing.assert_array_equal(line.get_xydata(), old_line.get_xydata())
            point_hex = to_hex(dots.get_facecolor()[0])
            if index == 2:
                self.assertEqual(to_hex(line.get_color()), "#174ba0")
                self.assertAlmostEqual(line.get_alpha(), 0.45)
                self.assertEqual(line.get_linewidth(), 2.5)
                self.assertEqual(line.get_linestyle(), "--")
                self.assertEqual(to_hex(fill_patch.get_facecolor()[:3]), "#b14738")
                self.assertAlmostEqual(fill_patch.get_facecolor()[3], 0.35)
            else:
                self.assertEqual(to_hex(line.get_color()), point_hex)
                self.assertIsNone(line.get_alpha())
                self.assertEqual(line.get_linewidth(), 1.5)
                self.assertEqual(line.get_linestyle(), "-")
                self.assertEqual(to_hex(fill_patch.get_facecolor()[:3]), point_hex)
                self.assertAlmostEqual(fill_patch.get_facecolor()[3], 0.20)

        # k=2 and pooled contours must inherit the global style, not k=3's override.
        k2_ax, = k2.figure.axes
        self.assertEqual([line.get_linewidth() for line in k2_ax.lines], [1.5, 1.5])
        self.assertEqual([line.get_linestyle() for line in k2_ax.lines], ["-", "-"])
        pooled_ax, = pooled.figure.axes
        self.assertEqual(len(pooled_ax.lines), 1)
        self.assertEqual(pooled_ax.lines[0].get_linewidth(), 1.5)
        self.assertEqual(pooled_ax.lines[0].get_linestyle(), "-")

        # Single-color border stays global while By-group fill keeps the override.
        fill_ax, = fill_only.figure.axes
        self.assertEqual([to_hex(line.get_color()) for line in fill_ax.lines], ["#222222"] * 3)
        self.assertEqual([line.get_linewidth() for line in fill_ax.lines], [1.5] * 3)
        self.assertEqual(to_hex(fill_ax.patches[1].get_facecolor()[:3]), "#b14738")

        # Opacity 0 hides only the selected component.
        self.assertEqual((len(hidden_fill.figure.axes[0].patches), len(hidden_fill.figure.axes[0].lines)), (2, 3))
        self.assertEqual((len(hidden_border.figure.axes[0].patches), len(hidden_border.figure.axes[0].lines)), (3, 2))

        # Vector SVG keeps the styled fill and border attributes.
        svg_buffer = StringIO()
        styled.figure.savefig(svg_buffer, format="svg")
        svg = svg_buffer.getvalue().lower()
        self.assertIn("#b14738", svg)
        self.assertIn("#174ba0", svg)
        self.assertIn("stroke-dasharray", svg)
        self.assertIn("stroke-width: 2.5", svg)

        # Visible override rescues zero global opacity only on the matching k.
        zero_global = {**base_k3, "Fill opacity (%)": 0.0, "Border": NONE,
                       GROUP_STYLES: {"k=3": {"int:2": {"Fill opacity (%)": 35.0}}}}
        only_one = reports.partition_plot(linked, zero_global)
        self.assertEqual(len(only_one.figure.axes[0].patches), 1)
        with self.assertRaises(FieldError) as caught:
            reports.partition_plot(linked, {**zero_global, "Number of clusters": 2})
        self.assertEqual(caught.exception.field, "Fill")

        # Insufficient geometry cluster + repeated column name + 512-entry budget.
        sparse = pd.DataFrame({
            "X": [0., 0., 2., 2., 10., 10., 12., 12., 30.],
            "Y": [0., 2., 0., 2., 10., 12., 10., 12., 30.],
            "Cluster (k=3)": [9] * 9,
            "Cluster (k=3) (2)": [1, 1, 1, 1, 2, 2, 2, 2, 3],
        })
        sparse.attrs[RESULT_CONTEXT] = reports.AssignmentPlotData(("X", "Y"), {3: "Cluster (k=3) (2)"}, 3)
        sparse_plot = reports.partition_plot(sparse, {
            **base_k3, GROUP_STYLES: {"k=3": {"int:2": {"Border width": 3.0}, "int:3": {"Border width": 4.0}}},
        })
        self.assertEqual(sparse_plot.tables["Confidence overlays"]["N"].tolist(), [4, 4, 1])
        self.assertIn("Unavailable", sparse_plot.tables["Confidence overlays"].loc[2, "Status"])
        self.assertEqual([line.get_linewidth() for line in sparse_plot.figure.axes[0].lines], [1.5, 3.0])

        too_many = {"k=2": {f"int:{i}": {"Border width": 2.0} for i in range(1, 258)},
                    "k=3": {f"int:{i}": {"Border width": 2.0} for i in range(1, 257)}}
        with self.assertRaises(FieldError) as caught:
            reports.check_partition_plot(linked, {**base_k3, GROUP_STYLES: too_many})
        self.assertEqual(caught.exception.field, GROUP_STYLES)

    def test_single_fit_reports_hand_calculated_values_and_actual_initial_centers(self):
        options = {**self.fit, **dict.fromkeys(reports.COMMON, True)}
        result = analyse(k.CLUSTERING, self.frame, options)
        self.assertNotIn("Standardized observations", result.tables)
        np.testing.assert_array_equal(result.tables["Assigned distances"]["Distance (k=2)"], 1)
        np.testing.assert_array_equal(result.tables["Cluster details"]["Center"], [1, 11])
        np.testing.assert_array_equal(result.tables["Cluster details"]["N"], [2, 2])
        np.testing.assert_array_equal(result.tables["Cluster details"]["Within SS"], [2, 2])
        np.testing.assert_array_equal(result.tables["Initial centroids"]["Initial center"], [0, 10])
        anova = result.tables["Cluster ANOVA"].iloc[0]
        self.assertEqual([anova[field] for field in ("Between SS", "Within SS", "Total SS", "F")],
                         [100, 4, 104, 50])
        self.assertAlmostEqual(anova["Nominal p"], 1 - 5 / np.sqrt(26), places=14)
        self.assertIn("Descriptive", anova["Interpretation"])
        self.assertAlmostEqual(result.tables["Cluster variation"].loc[2, "Explained variation (%)"], 100 * 100 / 104)

    def test_fit_diagnostics_distinguish_stable_assignments_and_the_iteration_limit(self):
        opts = {**self.fit, k.ALGORITHM: k.FORGY_LLOYD, "Report K-means fit diagnostics": True}
        for limit, reason in ((1, "Iteration limit reached"), (2, "Converged")):
            with self.subTest(limit=limit):
                result = analyse(k.CLUSTERING, self.frame, {**opts, k.LLOYD_ITERATIONS: limit})
                record = result.tables["K-means fit diagnostics"].loc[2]
                self.assertEqual(list(record), [1, reason, "Current fit"])
                self.assertEqual(result.tables["Fit"].at["Within-cluster SS", "Value"], 4.)

    def test_fit_diagnostics_report_the_observed_iteration_count_for_each_algorithm(self):
        for algorithm, passes, reason in ((k.HARTIGAN, 1, "Converged"), (k.MACQUEEN, 1, "Converged"),
                                          (k.LLOYD, 100, "Fixed passes completed")):
            with self.subTest(algorithm=algorithm):
                result = analyse(k.CLUSTERING, self.frame,
                                 {**self.fit, k.ALGORITHM: algorithm, "Report K-means fit diagnostics": True})
                self.assertEqual(list(result.tables["K-means fit diagnostics"].loc[2]),
                                 [passes, reason, "Current fit"])

    # The patched kmeans counts calls in this process: keep the scan in one process.
    @patch.dict("os.environ", {"TRAMA_PROCESSES": "1"})
    def test_opt_in_does_not_change_lloyd_fits_and_scan_reports_reuse_every_fit_once(self):
        options = {**self.fit, "Standardize": True, "Maximum k": 3, "Criterion": "Gap",
                   "Gap simulations": 5, k.ALGORITHM: k.LLOYD}
        old_result = analyse(k.SELECTION, self.frame, options)
        self.assertNotIn("Cluster details", old_result.tables)
        with patch.object(advanced, "kmeans", wraps=advanced.kmeans) as fit:
            result = analyse(k.SELECTION, self.frame, {**options, **dict.fromkeys(reports.SCAN, True)})
        self.assertEqual(fit.call_count, 3 + 5 * 3)
        self.assertEqual(sum(call.kwargs.get("retain_initial", False) for call in fit.call_args_list), 3)
        for name, old in old_result.tables.items():
            pd.testing.assert_frame_equal(result.tables[name], old)
        assignments = result.tables["Assignments by k"]
        self.assertEqual(assignments.index.tolist(), self.frame.index.tolist())
        self.assertEqual(assignments["Batch"].tolist(), self.frame["Batch"].tolist())
        self.assertTrue(assignments.loc[13, ["Cluster (k=1)", "Cluster (k=2)", "Cluster (k=3)"]].isna().all())
        self.assertEqual(result.tables["Cluster details"]["k"].value_counts().sort_index().tolist(), [1, 2, 3])
        self.assertEqual(result.tables["Initial centroids"]["k"].value_counts().sort_index().tolist(), [1, 2, 3])
        gap = result.tables["Gap statistics"]
        np.testing.assert_allclose(gap["Mean log WSS reference"] - gap["Log WSS observed"], gap["Gap"])
        fitting_data = result.tables["Standardized observations"]
        self.assertAlmostEqual(float(fitting_data.x.mean()), 0)
        self.assertAlmostEqual(float(fitting_data.x.std(ddof=1)), 1)
        distances = result.tables["Assigned distances"]
        self.assertEqual(distances.index.tolist(), [7, 9, 18, 24])
        for count in (1, 2, 3):
            self.assertAlmostEqual(float((distances[f"Distance (k={count})"]**2).sum()),
                                   result.tables["Model metrics"].loc[count, "WSS"])

    def test_invalid_boolean_is_report_specific_and_degenerate_flat_report_is_descriptive(self):
        with self.assertRaises(FieldError) as caught:
            analyse(k.CLUSTERING, self.frame, {**self.fit, reports.ANOVA: "true"})
        self.assertEqual(caught.exception.field, reports.ANOVA)
        options = {**self.fit, "Clusters": 1, k.ALGORITHM: k.LLOYD, reports.ANOVA: True}
        result = analyse(k.CLUSTERING, pd.DataFrame({"x": [4., 4., 4.]}), options)
        self.assertTrue(result.tables["Cluster ANOVA"]["Nominal p"].isna().all())
        self.assertTrue(result.tables["Cluster variation"]["Explained variation (%)"].isna().all())

    # The patched kmeans counts calls in this process: keep the scan in one process.
    @patch.dict("os.environ", {"TRAMA_PROCESSES": "1"})
    def test_diagnostic_panels_reuse_consensus_fits_metrics_and_gap_uncertainty(self):
        options = {**self.fit, "Maximum k": 3, "Criterion": "Consensus (17 indices)", "Gap simulations": 5,
                   "Show WSS plot": True, "Show silhouette plot": True, "Show Gap plot": True}
        with patch.object(advanced, "kmeans", wraps=advanced.kmeans) as fit:
            result = analyse(k.SELECTION, self.frame, options)
        self.assertEqual(fit.call_count, 3 + 5 * 3)
        self.assertEqual(len(result.figure.axes), 4)
        self.assertEqual(result.figure.axes[0].get_title(), "K-means consensus votes")
        metrics = result.tables["Cluster metrics"]
        for panel, column in zip(result.figure.axes[1:], ("WSS", "Silhouette", "Gap"), strict=True):
            np.testing.assert_array_equal(panel.lines[0].get_xdata(), metrics.index)
            np.testing.assert_allclose(panel.lines[0].get_ydata(), metrics[column], equal_nan=True)
        intervals = result.figure.axes[3].containers[0].lines[2][0].get_segments()
        for index, segment in zip(metrics.index, intervals, strict=True):
            value, error = metrics.loc[index, ["Gap", "Gap SE"]]
            np.testing.assert_allclose(segment[:, 1], [value - error, value + error])

    def test_gap_plot_adds_references_without_changing_the_silhouette_choice(self):
        options = {**self.fit, "Maximum k": 3, "Criterion": "Silhouette", "Gap simulations": 5}
        old = analyse(k.SELECTION, self.frame, options)
        result = analyse(k.SELECTION, self.frame, {**options, "Show silhouette plot": True, "Show Gap plot": True})
        pd.testing.assert_frame_equal(result.tables["Selection"], old.tables["Selection"])
        pd.testing.assert_frame_equal(result.tables["Model metrics"][old.tables["Model metrics"].columns],
                                      old.tables["Model metrics"])
        self.assertEqual(len(result.figure.axes), 2)
        self.assertIn("Gap", result.tables["Model metrics"])
        self.assertEqual(len(old.figure.axes), 1)

    def test_linked_metric_uses_only_the_current_scan_and_keeps_gap_intervals(self):
        options = {**self.fit, "Maximum k": 3, "Criterion": "Silhouette", "Gap simulations": 5}
        scan = analyse(k.SELECTION, self.frame, {**options, k.GAP_PLOT: True})
        linked = result_frame(scan, "Selection")
        metrics = scan.tables["Model metrics"]
        with patch("analisi.workbench.kmeans_scan", side_effect=AssertionError("Unexpected second fit")):
            for metric in ("WSS", "Silhouette", "Gap"):
                with self.subTest(metric=metric):
                    view = analyse(reports.MODEL_GRAPH, linked, {reports.METRIC: metric})
                    axes, = view.figure.axes
                    pd.testing.assert_series_equal(view.tables["Plot values"][metric], metrics[metric])
                    np.testing.assert_array_equal(axes.lines[0].get_xdata(), metrics.index)
                    self.assertTrue(all(tick == int(tick) for tick in axes.get_xticks()))
                    if metric == "Gap":
                        segments = axes.containers[0].lines[2][0].get_segments()
                        for k_value, segment in zip(metrics.index, segments, strict=True):
                            value, error = metrics.loc[k_value, ["Gap", "Gap SE"]]
                            np.testing.assert_allclose(segment, [[k_value, value - error], [k_value, value + error]])
        no_gap = result_frame(analyse(k.SELECTION, self.frame, options), "Selection")
        for frame in (self.frame, no_gap):
            with self.assertRaises(FieldError) as failure:
                analyse(reports.MODEL_GRAPH, frame, {reports.METRIC: "Gap"})
            self.assertEqual(failure.exception.field, reports.METRIC)

    @patch.dict("os.environ", {"TRAMA_PROCESSES": "1"})
    def test_model_selection_and_wss_use_integer_ticks_for_narrow_ranges(self):
        frame = pd.DataFrame({"x": [0., .2, .4, 2., 2.4, 3., 8., 8.5, 9.]})
        for minimum, maximum in ((2, 4), (3, 3)):
            with self.subTest(minimum=minimum, maximum=maximum):
                options = {"Variables": ["x"], "Standardize": False, "Seed": 42, "Criterion": "Silhouette",
                           "Minimum k": minimum, "Maximum k": maximum, "Show WSS plot": True}
                result = analyse(k.SELECTION, frame, options)
                self.assertEqual(len(result.figure.axes), 2)
                for axes in result.figure.axes:
                    ticks = axes.get_xticks()
                    self.assertIn(3, ticks)
                    np.testing.assert_array_equal(ticks, np.rint(ticks))

    def test_import_only_links_the_graph_matching_the_result_sheet_identity(self):
        parameters = {
            "data": {"variables": [var("signal")]},
            "calc": {"algorithm": "HARTIGAN_WONG", "transform": "STANDARDIZE",
                     "distance": {"type": "EUCLIDIAN"}, "clusterMetrics": True,
                     "clusterCount": {"min": 1, "max": 3}, "maxIterCount": 10, "randomSeed": {"value": 42}},
            "graph": {"elbowPlot": True},
        }
        sheet, recipe, _ = source("K_MEANS_CLUSTERING", "0.0.0", parameters, self.frame, {"signal": ["x"]})
        with TemporaryDirectory() as directory:
            path = Path(directory) / "metrics.prismt"
            with ZipFile(path, "w") as archive:
                def write(name, value):
                    archive.writestr(name, json.dumps(value))

                write("document.json", {"sheets": {"data": ["source"], "analyses": ["fit"],
                                                 "graphs": ["elbow", "unrelated"]}})
                write("data/sheets/source/sheet.json", {"title": "Signal", "table": {
                    "uid": "input", "format": "multivariable", "dataFormat": "y_single", "dataSets": ["signal"]}})
                write("analyses/fit/sheet.json", {**sheet, "title": "Clustering", "resultSheets": [{"uid": "view"}]})
                write("analyses/fit/parameters.json", recipe)
                write("analyses/fit/result_sheets/view.json", {"name": "Elbow plot", "dataSheet": "scores", "graphId": 2})
                write("data/sheets/scores/sheet.json", {"table": {
                    "uid": "scores", "format": "view", "dataFormat": "y_single", "xDataSet": "count",
                    "dataSets": ["wss"]}})
                for uid, title in (("signal", "x"), ("count", "Number of clusters"), ("wss", "WCSS")):
                    write(f"data/sets/{uid}.json", {"title": title})
                archive.writestr("data/tables/input/data.csv", "0\n2\n10\n12\n")
                archive.writestr("data/tables/scores/data.csv", "1,104\n2,4\n3,2\n")
                for uid, graph_id, title in (("elbow", 2, "Linked"), ("unrelated", 3, "Snapshot")):
                    write(f"graphs/{uid}/sheet.json", {"uid": uid, "fenID": graph_id, "title": title,
                                                      "inputDataSets": ["wss"]})
            tables = load_tables(path, restore_legacy=True)
        fitted = tables["Signal"]
        (method, options), (view_method, view_options) = fitted.attrs["legacy_recipes"]
        self.assertEqual((method, view_method), (k.SELECTION, reports.MODEL_GRAPH))
        self.assertEqual((view_options[reports.METRIC], view_options[LEGACY_TITLE]), ("WSS", "Linked"))
        link = fitted.attrs["legacy_analysis_sources"][1]
        self.assertEqual((link.analysis_id, link.table), (fitted.attrs["legacy_analysis_ids"][0], "Selection"))
        archived = tables["Imported result · Clustering · Elbow plot"]
        self.assertEqual(archived["WCSS"].tolist(), [104, 4, 2])
        self.assertNotIn("Imported graph · Linked", tables)
        self.assertEqual(tables["Imported graph · Snapshot"].attrs["legacy_recipes"][0][0], SAVED_XY)

    def test_archive_restores_flags_for_reports_on_editable_recipe(self):
        content = {"data": {"variables": [var("signal")]},
                   "calc": {"algorithm": "HARTIGAN_WONG", "transform": "STANDARDIZE",
                            "distance": {"type": "EUCLIDIAN"}, "clusterMetrics": True,
                            "clusterCount": {"min": 1, "max": 3}, "maxIterCount": 10,
                            "randomSeed": {"value": 42}},
                   "report": {"clusterDetails": True, "transformedData": True, "distances": True,
                              "initialCentroids": True, "anovaTable": False},
                   "graph": {"elbowPlot": True, "silhouettePlot": True, "gapPlot": True}}
        sheet, parameters, frames = source("K_MEANS_CLUSTERING", "0.0.0", content, self.frame,
                                            {"signal": ["x"]})
        _, method, options = restore_recipe(sheet, parameters, frames)
        self.assertEqual(method, k.SELECTION)
        self.assertTrue(all(options.get(flag) for flag in ("Show WSS plot", "Show silhouette plot", "Show Gap plot")))
        self.assertEqual(reports.requested(options, scan=True),
                         set(reports.SCAN) - {reports.ANOVA, reports.FIT_DIAGNOSTICS})
        result = analyse(method, self.frame, options).tables
        self.assertNotIn("Cluster ANOVA", result)
        self.assertEqual(len(result["Assignments by k"]), len(self.frame))
        self.assertEqual(len(result["Assigned distances"]), len(self.frame) - 1)
