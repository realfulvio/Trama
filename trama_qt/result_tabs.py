"""Use a result list when the output tabs do not fit on the sheet."""

from PySide6.QtWidgets import QComboBox, QTabWidget, QVBoxLayout, QWidget
import numpy as np
import pandas as pd

from analisi.category_graphs import GROUPED_GRAPH
from analisi import anova_diagnostics
from analisi import auc_series, auc_uncertainty, meta_cumulative_labels, meta_subgroups_labels, ordinal_brant_labels
from analisi.meta_analysis import META_ANALYSIS
from analisi.ordinal_logit import ORDINAL_LOGIT
from analisi.distribution_graphs import BOX_VIOLIN
from analisi.grouped_summaries import GEOMETRIC_SD, MEDIAN_CI, WEIBULL_IQR
from analisi.anova_terms import OMITTED_LOWER_TERMS, RANGE_TESTED, SHEET as MODEL_TERMS_SHEET
from analisi.hierarchical_gap import GAP_DATA
from analisi.hierarchical_workbench import SILHOUETTE_DATA
from analisi.i18n import active_language, tr, ui
from analisi.parameter_intervals import BREAKPOINT_SET, STATUS as PARAMETER_CI_STATUS
from analisi import cochran_q, cochran_q_labels, ecdf_graph
from analisi import jonckheere_terpstra, jonckheere_terpstra_labels
from analisi import page_ordered, page_ordered_labels
from analisi import nominal_paired, nominal_paired_labels
from analisi import skillings_mack, skillings_mack_labels
from analisi import quade, quade_labels
from analisi import van_elteren, van_elteren_labels
from analisi import anderson_darling, anderson_darling_labels, ansari_bradley, ansari_bradley_labels, lepage, lepage_labels
from analisi import cramer_von_mises, cramer_von_mises_labels
from analisi import rosner_esd, rosner_esd_labels
from analisi import missing_patterns, missing_patterns_labels
from analisi import parallel_coordinates
from analisi import fine_gray, fine_gray_labels, fleiss_kappa, fleiss_kappa_labels
from analisi import time_roc, time_roc_compare, time_roc_compare_labels, time_roc_labels
from analisi import krippendorff_alpha, krippendorff_alpha_labels
from analisi import lin_ccc, lin_ccc_labels
from analisi import factor_analysis, factor_analysis_labels
from analisi import cox_intervals, cox_intervals_labels
from analisi import cox_validation, cox_validation_labels
from analisi import multinomial_validation_labels
from analisi import mixed_covariance_labels, rm_sphericity
from analisi import (kmeans_options, kmeans_reports, meta_regression, meta_regression_labels, multinomial_logit,
                     multinomial_logit_labels)
from analisi import kmeans_new_observations, kmeans_new_observations_labels
from analisi import firth_logit, firth_logit_labels
from analisi import quantile_regression, quantile_regression_labels
from analisi import hurdle_count, hurdle_count_labels
from analisi import canonical_correlation, canonical_correlation_labels
from analisi import pls_regression, pls_regression_labels
from analisi import ridge_regression, ridge_regression_labels
from analisi import ridge_logit, ridge_logit_labels
from analisi import elastic_net, elastic_net_labels
from analisi import enet_logit, enet_logit_labels
from analisi import huber_regression, huber_regression_labels
from analisi import theil_sen, theil_sen_labels
from analisi import lda, lda_labels, qda, qda_labels, rda, rda_labels
from analisi import distance_correlation, distance_correlation_labels
from analisi import permanova, permanova_labels
from analisi import sign_test, sign_test_labels
from analisi import pitman_morgan, pitman_morgan_labels
from analisi import friedman_pairs_labels
from analisi import hodges_lehmann, hodges_lehmann_labels
from analisi import wilcoxon_walsh, wilcoxon_walsh_labels
from analisi import mann_kendall, mann_kendall_labels
from analisi import cmh_strata, cmh_strata_labels
from analisi import control_chart, control_chart_labels
from analisi import gage_rr, gage_rr_labels
from analisi import process_capability, process_capability_labels
from analisi import pcoa, pcoa_labels
from analisi import kmedoids, kmedoids_labels
from analisi import pivot_table, pivot_table_labels
from analisi import permanova_factorial, permanova_factorial_labels
from analisi import anova_hc3, anova_hc3_labels
from analisi import manova, manova_labels
from analisi import ols_compare, pca_supplementary, pca_supplementary_labels
from analisi import alluvial_plot, alluvial_plot_labels
from analisi import set_intersections, set_intersections_labels
from analisi import calendar_heatmap, calendar_heatmap_labels
from analisi import marginal_scatter, marginal_scatter_labels
from analisi import replicate_traces, replicate_traces_labels
from analisi import mosaic_plot, mosaic_plot_labels
from analisi import ridgeline_plot, ridgeline_plot_labels
from analisi import waterfall_plot, waterfall_plot_labels
from analisi import dumbbell_plot, dumbbell_plot_labels
from analisi import ternary_plot, ternary_plot_labels
from analisi.ols_diagnostics import HEADER_KEYS, LACK_OF_FIT_SHEET
from analisi.paired_graphs import PAIRED_DIFFERENCES
from analisi.xy_series import SHEET as XY_VALUES, SOURCE_ROW, X_DISTANCE, XY_METHOD, Y_COLUMN

from . import linear_result_labels
from .strings import qt

MIXED_METHOD = "Mixed-effects model (REML)"


_TAB_KEYS = {
    ecdf_graph.METHOD: {
        ecdf_graph.POINTS_SHEET: "qt.ecdf_points",
        ecdf_graph.BANDS_SHEET: "qt.ecdf_bands",
        ecdf_graph.SUMMARY_SHEET: "qt.ecdf_summary",
        "Settings": "qt.result_settings",
    },
    BOX_VIOLIN: {
        "Group summary": "qt.result_group_summary",
        "Plotted observations": "qt.result_plotted",
        "Violin density": "qt.result_violin_density",
        "Settings": "qt.result_settings",
    },
    "Descriptive statistics": {"Summary": "qt.result_summary"},
    "Linear regression": {
        "Regression": "qt.result_regression",
        "Residuals": "qt.result_residuals",
        "Curve coordinates": "qt.result_curve_coordinates",
        "Pointwise confidence band": "qt.result_confidence_band",
        "Pointwise prediction band": "qt.result_prediction_band",
        "Linear estimates": "qt.result_linear_estimates",
    },
}
_HIERARCHY_TITLES = {
    "Scaled data": "qt.hierarchy.scaled", "Assignments": "qt.hierarchy.assignments", "Merges": "qt.hierarchy.merges",
    "Distance matrix": "qt.hierarchy.distance", "Merge map": "qt.hierarchy.merge_map",
    "Cophenetic distances": "qt.hierarchy.cophenetic_distances", "Cophenetic correlation": "qt.hierarchy.cophenetic_correlation",
    "Elbow data": "qt.hierarchy.elbow", SILHOUETTE_DATA: "qt.hierarchy.silhouette", GAP_DATA: "qt.hierarchy.gap",
    "leaf order": "qt.hierarchy.leaf_order", "Leaf order costs": "qt.hierarchy.leaf_costs",
}
_HIERARCHY_AXES = {"Row": "qt.hierarchy.rows", "Column": "qt.hierarchy.columns"}
_DISTRIBUTION_HEADERS = {
    "Row": "qt.result_row", "Group": "qt.result_group", "Value": "qt.result_value",
    "Median": "qt.result_median", "Minimum": "qt.result_minimum", "Maximum": "qt.result_maximum",
    "Mean": "qt.result_mean", "Bandwidth": "qt.result_bandwidth", "Note": "qt.result_note",
    "Lower whisker": "qt.result_lower_whisker", "Upper whisker": "qt.result_upper_whisker",
    "Outside whiskers": "qt.result_outside_whiskers", "Role": "qt.result_role", "Density": "qt.result_density",
    "Half-width": "qt.result_half_width",
}
_ECDF_HEADERS = {
    "Group": "qt.result_group", "Count": "qt.ecdf_count", "Cumulative count": "qt.ecdf_cumulative",
    "Probability": "qt.ecdf_probability", ecdf_graph.BAND_LOWER_COL: "qt.ecdf_lower",
    ecdf_graph.BAND_UPPER_COL: "qt.ecdf_upper", ecdf_graph.EPSILON_COL: "qt.ecdf_epsilon",
    "Excluded": "qt.ecdf_excluded", "Distinct values": "qt.ecdf_distinct", "Minimum": "qt.result_minimum",
    "Maximum": "qt.result_maximum", "Note": "qt.result_note", "Value": "qt.result_value",
}
_GROUPED_INTERVAL_LABELS = {
    "Range": "grouped.summary.extremes",
    GEOMETRIC_SD: "grouped.summary.geometric_spread",
    MEDIAN_CI: "grouped.summary.median_interval",
    WEIBULL_IQR: "grouped.summary.quartile_interval",
}


_PARALLEL_HEADERS = {
    "Source row": "parallel.col.source_row",
    "ID": "parallel.col.id",
    "Group": "parallel.col.group",
    "Axis order": "parallel.col.axis_order",
    "Variable": "parallel.col.variable",
    "Original value": "parallel.col.original_value",
    "Normalized position": "parallel.col.normalized",
    "Plotted Y": "parallel.col.plotted_y",
    "Inverted": "parallel.col.inverted",
    "Plotted": "parallel.col.plotted",
    "Finite values": "parallel.col.n_finite",
    "Minimum": "parallel.col.minimum",
    "Maximum": "parallel.col.maximum",
    "Constant": "parallel.col.constant",
    "Scale lower": "parallel.col.scale_lower",
    "Scale upper": "parallel.col.scale_upper",
    "Valid values": "parallel.col.valid_values",
    "Reason": "parallel.col.reason",
    "Excluded cells": "parallel.col.excluded_cells",
}
_ANOVA_DIAGNOSTIC_SHEETS = {
    anova_diagnostics.SHEET: "anova.diag.field.diagnostics",
    anova_diagnostics.SUMMARY: "anova.diag.sheet.summary",
    anova_diagnostics.ASSUMPTION_SHEET: "anova.diag.sheet.assumptions",
    anova_diagnostics.QQ_SHEET: "anova.diag.sheet.qq",
}
_PARALLEL_SHEETS = {
    parallel_coordinates.DATA_SHEET: "parallel.sheet.data",
    parallel_coordinates.LIMITS_SHEET: "parallel.sheet.limits",
    parallel_coordinates.SKIPPED_SHEET: "parallel.sheet.skipped",
    parallel_coordinates.SETTINGS_SHEET: "parallel.sheet.settings",
}


def result_labels(method, title, frame=None):
    """Localize the view while keeping the result keys and frame columns for linked recipes."""
    sheet, _, group = title.partition(": ")
    if method in {"Nonlinear regression", "Global nonlinear regression"} and sheet == BREAKPOINT_SET:
        caption = f"{ui(sheet)}: {group}" if group and group != "All" else ui(sheet)
        return caption, {name: ui(name) for name in frame.columns} if frame is not None else {}
    if method == auc_uncertainty.METHOD and frame is not None and auc_series.SERIES in frame:
        return ui(title), {name: ui(name) for name in frame.columns}
    if method == auc_uncertainty.METHOD and title in (auc_uncertainty.METHOD, auc_uncertainty.UNCERTAINTY):
        return ui(title), {"Value": ui("Value")}
    if (method == auc_uncertainty.METHOD and title == "Data" and frame is not None
            and auc_uncertainty.WEIGHT in frame):
        return ui(title), {name: ui(name) for name in frame.columns}
    if method == GROUPED_GRAPH and title == "Graph data" and frame is not None and "Center" in frame:
        return tr("grouped.summary.data"), {
            "Row": qt("qt.result_row"), "Group": qt("qt.result_group"),
            "Estimate": ui("Estimate"), "Center": ui("Center"), "Interval": ui("Interval"),
            "Lower": tr("grouped.summary.lower"), "Upper": tr("grouped.summary.upper"),
            "Actual confidence (%)": tr("grouped.summary.coverage"),
        }
    if method == "Repeated measures ANOVA":
        if title == rm_sphericity.SUMMARY_SHEET:
            return ui(title), {name: ui(name) for name in ("Measure", "Value")}
        headers = {}
        if title in ("ANOVA", "Sphericity", "Fixed effects", "Effectiveness of matching"):
            headers = {name: ui(name) for name in ("F df1", "F df2", "Subject R²")}
        return ui(title), headers
    if method == XY_METHOD and title == XY_VALUES:
        return qt("qt.xy_series_values"), {name: ui(name) for name in (SOURCE_ROW, Y_COLUMN, X_DISTANCE)}
    if method == ORDINAL_LOGIT and ordinal_brant_labels.owns(title):
        return ordinal_brant_labels.labels(title, frame)
    if method == META_ANALYSIS and meta_subgroups_labels.owns(title):
        return meta_subgroups_labels.labels(title, frame)
    if method == META_ANALYSIS and meta_cumulative_labels.owns(title):
        return meta_cumulative_labels.labels(title, frame)
    if method == multinomial_logit.METHOD and multinomial_validation_labels.owns(title, frame):
        return multinomial_validation_labels.labels(title, frame)
    if method == multinomial_logit.METHOD:
        return multinomial_logit_labels.labels(title, frame)
    if method == firth_logit.METHOD:
        return firth_logit_labels.labels(title, frame)
    if method == quantile_regression.METHOD:
        return quantile_regression_labels.labels(title, frame)
    if method == hurdle_count.METHOD:
        return hurdle_count_labels.labels(title, frame)
    if method == canonical_correlation.METHOD:
        return canonical_correlation_labels.labels(title, frame)
    if method == pls_regression.METHOD:
        return pls_regression_labels.labels(title, frame)
    if method == ridge_regression.METHOD:
        return ridge_regression_labels.labels(title, frame)
    if method == ridge_logit.METHOD:
        return ridge_logit_labels.labels(title, frame)
    if method == elastic_net.METHOD:
        return elastic_net_labels.labels(title, frame)
    if method == enet_logit.METHOD:
        return enet_logit_labels.labels(title, frame)
    if method == huber_regression.METHOD:
        return huber_regression_labels.labels(title, frame)
    if method == theil_sen.METHOD:
        return theil_sen_labels.labels(title, frame)
    if method == lda.METHOD:
        return lda_labels.labels(title, frame)
    if method == qda.METHOD:
        return qda_labels.labels(title, frame)
    if method == rda.METHOD:
        return rda_labels.labels(title, frame)
    if method == distance_correlation.METHOD:
        return distance_correlation_labels.labels(title, frame)
    if method == permanova.METHOD:
        return permanova_labels.labels(title, frame)
    if method == sign_test.METHOD:
        return sign_test_labels.labels(title, frame)
    if method == pitman_morgan.METHOD:
        return pitman_morgan_labels.labels(title, frame)
    if method == mann_kendall.METHOD:
        return mann_kendall_labels.labels(title, frame)
    if method == "Mann–Whitney" and title == hodges_lehmann.SHEET:
        return hodges_lehmann_labels.labels(title, frame)
    if method == "Wilcoxon signed-rank" and title == wilcoxon_walsh.SHEET:
        return wilcoxon_walsh_labels.labels(title, frame)
    if method == cmh_strata.METHOD:
        return cmh_strata_labels.labels(title, frame)
    if method == "Friedman" and friedman_pairs_labels.owns(title):
        return friedman_pairs_labels.labels(title, frame)
    if method == control_chart.METHOD:
        return control_chart_labels.labels(title, frame)
    if method == gage_rr.METHOD:
        return gage_rr_labels.labels(title, frame)
    if method == process_capability.METHOD:
        return process_capability_labels.labels(title, frame)
    if method == pcoa.METHOD:
        return pcoa_labels.labels(title, frame)
    if method == kmedoids.METHOD:
        return kmedoids_labels.labels(title, frame)
    if method == pivot_table.METHOD:
        return pivot_table_labels.labels(title, frame)
    if method == permanova_factorial.METHOD:
        return permanova_factorial_labels.labels(title, frame)
    if method == manova.METHOD:
        return manova_labels.labels(title, frame)
    if method == meta_regression.METHOD:
        return meta_regression_labels.labels(title, frame)
    if method == cochran_q.METHOD:
        return cochran_q_labels.labels(title, frame)
    if method == jonckheere_terpstra.METHOD:
        return jonckheere_terpstra_labels.labels(title, frame)
    if method == page_ordered.METHOD:
        return page_ordered_labels.labels(title, frame)
    if method == nominal_paired.METHOD:
        return nominal_paired_labels.labels(title, frame)
    if method == skillings_mack.METHOD:
        return skillings_mack_labels.labels(title, frame)
    if method == quade.METHOD:
        return quade_labels.labels(title, frame)
    if method == van_elteren.METHOD:
        return van_elteren_labels.labels(title, frame)
    if method == lepage.METHOD:
        return lepage_labels.labels(title, frame)
    if method == ansari_bradley.METHOD:
        return ansari_bradley_labels.labels(title, frame)
    if method == anderson_darling.METHOD:
        return anderson_darling_labels.labels(title, frame)
    if method == cramer_von_mises.METHOD:
        return cramer_von_mises_labels.labels(title, frame)
    if method == rosner_esd.METHOD:
        return rosner_esd_labels.labels(title, frame)
    if method == missing_patterns.METHOD:
        return missing_patterns_labels.labels(title, frame)
    if method == parallel_coordinates.METHOD:
        sheet_key = _PARALLEL_SHEETS.get(title)
        caption = tr(sheet_key) if sheet_key else str(title)
        headers = {name: tr(key) for name, key in _PARALLEL_HEADERS.items()}
        if title == parallel_coordinates.SETTINGS_SHEET:
            headers.update({"Metric": ui("Metric"), "Value": ui("Value")})
        return caption, headers
    if method == fleiss_kappa.METHOD:
        return fleiss_kappa_labels.labels(title, frame)
    if method == fine_gray.METHOD:
        return fine_gray_labels.labels(title, frame)
    if method == time_roc.METHOD:
        return time_roc_labels.labels(title, frame)
    if method == time_roc_compare.METHOD:
        return time_roc_compare_labels.labels(title, frame)
    if method == krippendorff_alpha.METHOD:
        return krippendorff_alpha_labels.labels(title, frame)
    if method == lin_ccc.METHOD:
        return lin_ccc_labels.labels(title, frame)
    if method == factor_analysis.METHOD:
        return factor_analysis_labels.labels(title, frame)
    if method == cox_validation.METHOD and cox_validation_labels.owns(title, frame):
        return cox_validation_labels.labels(title, frame)
    if method == cox_intervals.METHOD and cox_intervals_labels.owns(title, frame):
        return cox_intervals_labels.labels(title, frame)
    if method == MIXED_METHOD:
        caption, names = mixed_covariance_labels.labels(title, frame)
        if names or caption != str(title):
            return caption, names
    if method == pca_supplementary.METHOD and title in pca_supplementary.SHEETS:
        return pca_supplementary_labels.labels(title, frame)
    if method == kmeans_new_observations.METHOD and title in kmeans_new_observations.SHEETS:
        return kmeans_new_observations_labels.labels(title, frame)
    if method == waterfall_plot.METHOD:
        return waterfall_plot_labels.labels(title, frame)
    if method == dumbbell_plot.METHOD:
        return dumbbell_plot_labels.labels(title, frame)
    if method == ternary_plot.METHOD:
        return ternary_plot_labels.labels(title, frame)
    if method == mosaic_plot.METHOD:
        return mosaic_plot_labels.labels(title, frame)
    if method == alluvial_plot.METHOD:
        return alluvial_plot_labels.labels(title, frame)
    if method == set_intersections.METHOD:
        return set_intersections_labels.labels(title, frame)
    if method == calendar_heatmap.METHOD:
        return calendar_heatmap_labels.labels(title, frame)
    if method == marginal_scatter.METHOD:
        return marginal_scatter_labels.labels(title, frame)
    if method == replicate_traces.METHOD:
        return replicate_traces_labels.labels(title, frame)
    if method == ridgeline_plot.METHOD:
        return ridgeline_plot_labels.labels(title, frame)
    if method == "Multifactor ANOVA" and title in _ANOVA_DIAGNOSTIC_SHEETS:
        return tr(_ANOVA_DIAGNOSTIC_SHEETS[title]), {}
    if method == "Multifactor ANOVA" and title in anova_hc3.SHEETS:
        return anova_hc3_labels.labels(title, frame)
    if method == "Multifactor ANOVA" and title == MODEL_TERMS_SHEET and frame is not None and OMITTED_LOWER_TERMS in frame:
        return ui(title), {OMITTED_LOWER_TERMS: tr("anova.terms.omitted_lower_terms")}
    if method == "Multifactor ANOVA" and title == "Multiple comparisons":
        return str(title), {RANGE_TESTED: ui(RANGE_TESTED), "Discovery": tr("fdr.legend.discovery")}
    if method == "Kaplan–Meier survival":
        from analisi.weighted_logrank import SHEETS, sheet_labels
        if title in SHEETS:
            return sheet_labels(title)
    if method == "Multiple regression" and title == LACK_OF_FIT_SHEET:
        return tr("mlr.lof.sheet"), {name: tr(key) for name, key in HEADER_KEYS.items()}
    if method == "Multiple regression" and title in ols_compare.SHEET_KEYS:
        return ols_compare.sheet_labels(title)
    if method == "t-test" and title == PAIRED_DIFFERENCES:
        return tr("ttest.pairs.table"), {
            "Subject": tr("ttest.pairs.subject"), "Difference": tr("ttest.pairs.difference"),
        }
    if method in kmeans_options.METHODS and title == kmeans_reports.FIT_DIAGNOSTICS_TABLE:
        return ui(title), {name: ui(name) for name in ("Iterations", kmeans_reports.FIT_REASON,
                                                       kmeans_reports.FIT_SOURCE)}
    if method in kmeans_options.METHODS and title == kmeans_reports.INITIAL_CENTROIDS_TABLE:
        return ui(title), {name: ui(name) for name in ("Cluster", "Variable", "Initial center")}
    if method == kmeans_options.SELECTION and title == "Gap statistics":
        return ui(title), {"Log WSS observed": ui("Log observed dispersion"),
                           "Mean log WSS reference": ui("Mean log reference dispersion")}
    if method == kmeans_options.SELECTION and title in {"Selection", kmeans_reports.ASSIGNMENTS_TABLE}:
        return ui(title), {}
    if method == kmeans_reports.PARTITION_GRAPH and title == "Plot values":
        return ui(title), {}
    if title == "Confidence overlays":
        return ui(title), {name: ui(name) for name in frame.columns} if frame is not None else {}
    if method == "Hierarchical clustering" and active_language() == "it":
        axis, _, body = title.partition(" ")
        axis_key = _HIERARCHY_AXES.get(axis)
        if key := _HIERARCHY_TITLES.get(body if axis_key else title):
            caption = qt(key)
            return (qt(axis_key, label=caption) if axis_key else caption), {}
    key = _TAB_KEYS.get(method, {}).get(title)
    if key is None:
        return str(title), {}
    headers = {name: qt(label) for name, label in _DISTRIBUTION_HEADERS.items()} if method == BOX_VIOLIN else {}
    if method == ecdf_graph.METHOD:
        headers = {name: qt(label) for name, label in _ECDF_HEADERS.items()}
    if method == "Linear regression":
        headers = linear_result_labels.headers(title, frame)
    return qt(key), headers


def result_cells(method, title, frame):
    """Localize visible result values without changing the report keys."""
    sheet = title.partition(": ")[0]
    if method == replicate_traces.METHOD:
        return replicate_traces_labels.cells(title, frame)
    if title == "Confidence overlays":
        return frame.assign(**{name: frame[name].map(ui) for name in ("Overlay", "Status", "Hierarchy axis") if name in frame})
    if method in {"Nonlinear regression", "Global nonlinear regression"} and sheet == BREAKPOINT_SET:
        if "Contains estimate" not in frame:
            return frame.assign(Value=frame["Value"].map(ui)).rename(index=ui)
        statuses = {"Profile root": tr("breakpoint_ci.short_root"), "Data bound": ui("Data bound"),
                    "Parameter bound": ui("Parameter bound")}
        display = frame.assign(**{field: frame[field].map(statuses) for field in ("Lower status", "Upper status")})
        display["Contains estimate"] = frame["Contains estimate"].map(
            {True: tr("breakpoint_ci.yes"), False: tr("breakpoint_ci.no")})
        return display.rename_axis(index=[ui(name) for name in frame.index.names])
    if method == "Nonlinear regression" and sheet == PARAMETER_CI_STATUS:
        fields = ("Lower status", "Upper status", "Lower reason", "Upper reason")
        return frame.assign(**{field: frame[field].map(ui) for field in fields})
    if method == auc_uncertainty.METHOD and auc_series.SERIES in frame:
        fields = (*auc_uncertainty.ASSUMPTIONS, "Peaks", "Side", "Truncated")
        return frame.assign(**{field: frame[field].map(ui) for field in fields if field in frame})
    if method == auc_uncertainty.METHOD and title == auc_uncertainty.UNCERTAINTY:
        display = frame.copy()
        assumptions = list(auc_uncertainty.ASSUMPTIONS)
        display.loc[assumptions, "Value"] = display.loc[assumptions, "Value"].map(ui)
        return display.rename(index=ui)
    if method == auc_uncertainty.METHOD and title == auc_uncertainty.METHOD:
        return frame.rename(index=ui)
    if method == rm_sphericity.METHOD and title == rm_sphericity.SUMMARY_SHEET:
        return frame.rename(index=ui)
    if method == GROUPED_GRAPH and title == "Graph data" and "Center" in frame:
        intervals = {value: tr(_GROUPED_INTERVAL_LABELS[value]) if value in _GROUPED_INTERVAL_LABELS else ui(value)
                     for value in frame["Interval"].unique()}
        return frame.assign(Center=frame["Center"].map(ui), Interval=frame["Interval"].map(intervals))
    if method == ORDINAL_LOGIT and ordinal_brant_labels.owns(title):
        return ordinal_brant_labels.cells(title, frame)
    if method == META_ANALYSIS and meta_subgroups_labels.owns(title):
        return meta_subgroups_labels.cells(title, frame)
    if method == META_ANALYSIS and meta_cumulative_labels.owns(title):
        return meta_cumulative_labels.cells(title, frame)
    if method == multinomial_logit.METHOD and multinomial_validation_labels.owns(title, frame):
        return multinomial_validation_labels.cells(title, frame)
    if method == multinomial_logit.METHOD:
        return multinomial_logit_labels.cells(title, frame)
    if method == firth_logit.METHOD:
        return firth_logit_labels.cells(title, frame)
    if method == quantile_regression.METHOD:
        return quantile_regression_labels.cells(title, frame)
    if method == hurdle_count.METHOD:
        return hurdle_count_labels.cells(title, frame)
    if method == canonical_correlation.METHOD:
        return canonical_correlation_labels.cells(title, frame)
    if method == pls_regression.METHOD:
        return pls_regression_labels.cells(title, frame)
    if method == ridge_regression.METHOD:
        return ridge_regression_labels.cells(title, frame)
    if method == ridge_logit.METHOD:
        return ridge_logit_labels.cells(title, frame)
    if method == elastic_net.METHOD:
        return elastic_net_labels.cells(title, frame)
    if method == enet_logit.METHOD:
        return enet_logit_labels.cells(title, frame)
    if method == huber_regression.METHOD:
        return huber_regression_labels.cells(title, frame)
    if method == theil_sen.METHOD:
        return theil_sen_labels.cells(title, frame)
    if method == lda.METHOD:
        return lda_labels.cells(title, frame)
    if method == qda.METHOD:
        return qda_labels.cells(title, frame)
    if method == rda.METHOD:
        return rda_labels.cells(title, frame)
    if method == distance_correlation.METHOD:
        return distance_correlation_labels.cells(title, frame)
    if method == permanova.METHOD:
        return permanova_labels.cells(title, frame)
    if method == sign_test.METHOD:
        return sign_test_labels.cells(title, frame)
    if method == pitman_morgan.METHOD:
        return pitman_morgan_labels.cells(title, frame)
    if method == mann_kendall.METHOD:
        return mann_kendall_labels.cells(title, frame)
    if method == "Mann–Whitney" and title == hodges_lehmann.SHEET:
        return hodges_lehmann_labels.cells(title, frame)
    if method == "Wilcoxon signed-rank" and title == wilcoxon_walsh.SHEET:
        return wilcoxon_walsh_labels.cells(title, frame)
    if method == cmh_strata.METHOD:
        return cmh_strata_labels.cells(title, frame)
    if method == "Friedman" and friedman_pairs_labels.owns(title):
        return friedman_pairs_labels.cells(title, frame)
    if method == control_chart.METHOD:
        return control_chart_labels.cells(title, frame)
    if method == gage_rr.METHOD:
        return gage_rr_labels.cells(title, frame)
    if method == process_capability.METHOD:
        return process_capability_labels.cells(title, frame)
    if method == pcoa.METHOD:
        return pcoa_labels.cells(title, frame)
    if method == kmedoids.METHOD:
        return kmedoids_labels.cells(title, frame)
    if method == pivot_table.METHOD:
        return pivot_table_labels.cells(title, frame)
    if method == permanova_factorial.METHOD:
        return permanova_factorial_labels.cells(title, frame)
    if method == "Multifactor ANOVA" and title in anova_hc3.SHEETS:
        return anova_hc3_labels.cells(title, frame)
    if method == manova.METHOD:
        return manova_labels.cells(title, frame)
    if method == meta_regression.METHOD:
        return meta_regression_labels.cells(title, frame)
    if method == cochran_q.METHOD:
        return cochran_q_labels.cells(title, frame)
    if method == jonckheere_terpstra.METHOD:
        return jonckheere_terpstra_labels.cells(title, frame)
    if method == page_ordered.METHOD:
        return page_ordered_labels.cells(title, frame)
    if method == nominal_paired.METHOD:
        return nominal_paired_labels.cells(title, frame)
    if method == skillings_mack.METHOD:
        return skillings_mack_labels.cells(title, frame)
    if method == quade.METHOD:
        return quade_labels.cells(title, frame)
    if method == van_elteren.METHOD:
        return van_elteren_labels.cells(title, frame)
    if method == lepage.METHOD:
        return lepage_labels.cells(title, frame)
    if method == ansari_bradley.METHOD:
        return ansari_bradley_labels.cells(title, frame)
    if method == anderson_darling.METHOD:
        return anderson_darling_labels.cells(title, frame)
    if method == cramer_von_mises.METHOD:
        return cramer_von_mises_labels.cells(title, frame)
    if method == rosner_esd.METHOD:
        return rosner_esd_labels.cells(title, frame)
    if method == missing_patterns.METHOD:
        return missing_patterns_labels.cells(title, frame)
    if method == parallel_coordinates.METHOD:
        yes_txt, no_txt = tr("parallel.bool.yes"), tr("parallel.bool.no")
        if title in (parallel_coordinates.DATA_SHEET, parallel_coordinates.LIMITS_SHEET):
            updates = {}
            for col in ("Inverted", "Plotted", "Constant"):
                if col in frame:
                    arr = frame[col].to_numpy(dtype=np.int8, copy=False)
                    updates[col] = pd.Categorical.from_codes(arr, categories=[no_txt, yes_txt])
            return frame.assign(**updates) if updates else frame
        if title == parallel_coordinates.SKIPPED_SHEET and "Reason" in frame:
            reasons = {
                "All selected cells excluded or empty": tr("parallel.reason.all_excluded_or_empty"),
                "Fewer than 2 valid values": tr("parallel.reason.fewer_than_two"),
            }
            return frame.assign(Reason=frame["Reason"].map(lambda v: reasons.get(v, v)))
        if title == parallel_coordinates.SETTINGS_SHEET and "Value" in frame:
            index_map = {
                "Scale": tr("parallel.field.scale"),
                "Variables": tr("parallel.field.variables"),
                "Inverted variables": tr("parallel.field.inverted"),
                "ID column": tr("parallel.field.id"),
                "Group column": tr("parallel.field.group"),
            }
            translated = frame.rename(index=lambda k: index_map.get(k, ui(k)))
            vals = translated["Value"].astype(object).copy()
            for idx_key in translated.index:
                val = vals.loc[idx_key]
                if val == "None":
                    vals.loc[idx_key] = tr("parallel.none")
                elif val == "Yes":
                    vals.loc[idx_key] = yes_txt
                elif val == "No":
                    vals.loc[idx_key] = no_txt
                elif isinstance(val, str) and val in parallel_coordinates.CHOICE_KEYS:
                    vals.loc[idx_key] = tr(parallel_coordinates.CHOICE_KEYS[val])
            translated["Value"] = vals
            return translated
        return frame
    if method == fleiss_kappa.METHOD:
        return fleiss_kappa_labels.cells(title, frame)
    if method == fine_gray.METHOD:
        return fine_gray_labels.cells(title, frame)
    if method == time_roc.METHOD:
        return time_roc_labels.cells(title, frame)
    if method == time_roc_compare.METHOD:
        return time_roc_compare_labels.cells(title, frame)
    if method == krippendorff_alpha.METHOD:
        return krippendorff_alpha_labels.cells(title, frame)
    if method == lin_ccc.METHOD:
        return lin_ccc_labels.cells(title, frame)
    if method == factor_analysis.METHOD:
        return factor_analysis_labels.cells(title, frame)
    if method == cox_validation.METHOD and cox_validation_labels.owns(title, frame):
        return cox_validation_labels.cells(title, frame)
    if method == cox_intervals.METHOD and cox_intervals_labels.owns(title, frame):
        return cox_intervals_labels.cells(title, frame)
    if method == MIXED_METHOD:
        shown = mixed_covariance_labels.cells(title, frame)
        if shown is not frame:
            return shown
    if method == pca_supplementary.METHOD and title in pca_supplementary.SHEETS:
        return pca_supplementary_labels.cells(title, frame)
    if method == kmeans_new_observations.METHOD and title in kmeans_new_observations.SHEETS:
        return kmeans_new_observations_labels.cells(title, frame)
    if method == waterfall_plot.METHOD:
        return waterfall_plot_labels.cells(title, frame)
    if method == dumbbell_plot.METHOD:
        return dumbbell_plot_labels.cells(title, frame)
    if method == ternary_plot.METHOD:
        return ternary_plot_labels.cells(title, frame)
    if method == mosaic_plot.METHOD:
        return mosaic_plot_labels.cells(title, frame)
    if method == alluvial_plot.METHOD:
        return alluvial_plot_labels.cells(title, frame)
    if method == set_intersections.METHOD:
        return set_intersections_labels.cells(title, frame)
    if method == calendar_heatmap.METHOD:
        return calendar_heatmap_labels.cells(title, frame)
    if method == marginal_scatter.METHOD:
        return marginal_scatter_labels.cells(title, frame)
    if method == ridgeline_plot.METHOD:
        return ridgeline_plot_labels.cells(title, frame)
    if method == "Multifactor ANOVA" and title == "Multiple comparisons":
        if RANGE_TESTED in frame:
            states = {True: ui("Range test performed"), False: ui("Range test skipped")}
            return frame.assign(**{RANGE_TESTED: frame[RANGE_TESTED].map(states)})
        if "Discovery" in frame:
            discoveries = {True: tr("fdr.legend.discovery"), False: tr("fdr.legend.not")}
            return frame.assign(Discovery=frame["Discovery"].map(discoveries))
    if (method, title) not in ((kmeans_options.SELECTION, "Selection"), (kmeans_options.CLUSTERING, "Fit")):
        return frame
    fixed_rows = ("Result source", kmeans_reports.INITIAL_CENTROIDS_TABLE, kmeans_options.INITIALIZATION)
    labels = {key: ui(key) for key in fixed_rows if key in frame.index}
    if not labels:
        return frame
    translated = frame.rename(index=labels)
    for key, label in labels.items():
        translated.at[label, "Value"] = ui(frame.at[key, "Value"])
    return translated


class ResultTabs(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.choice = QComboBox()
        self.choice.setAccessibleName(qt("qt.result_table"))
        self.choice.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.choice.setMinimumContentsLength(12)
        self.choice.hide()
        layout.addWidget(self.choice)
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.tabBar().setExpanding(False)
        layout.addWidget(self.tabs, 1)
        self.choice.currentIndexChanged.connect(self.tabs.setCurrentIndex)
        self.tabs.currentChanged.connect(self.choice.setCurrentIndex)

    def add_table(self, view, title):
        self.choice.addItem(title)
        self.tabs.addTab(view, title)

    def showEvent(self, event):
        super().showEvent(event)
        self._fit()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

    def _fit(self):
        bar = self.tabs.tabBar()
        use_list = self.tabs.count() > 1 and bar.sizeHint().width() > self.width()
        bar.setVisible(not use_list)
        self.choice.setVisible(use_list)
