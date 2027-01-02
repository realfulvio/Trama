"""Project state and calculations for the Qt window, without any Qt.

The classic window keeps the same logic inside ``tramastat.App``; this module reuses the engine
functions (``analyse``, ``load_workspace``, ``save_project``, the analysis-chain graph) directly so
that the Qt interface never imports Tk.
"""
from collections import ChainMap
from copy import copy, deepcopy
from dataclasses import dataclass, field, replace
from hashlib import sha256
import errno
import json
import os
from pathlib import Path
import threading
from uuid import uuid4

import numpy as np
import pandas as pd

from analisi import ancova_conditional, ancova_profile_plot, anova_comparison_plot, anova_diagnostics, anova_grouped_plot
from analisi import time_roc, time_roc_auc_plot, time_roc_compare, time_roc_compare_plot
from analisi import cox_validation, cox_validation_plot
from analisi import multinomial_validation, multinomial_validation_plot
from analisi import factor_analysis
from analisi import control_chart, control_chart_plot
from analisi import replicate_traces
from analisi import gage_rr, gage_rr_plot
from analisi import process_capability, process_capability_plot
from analisi import pls_regression, pls_regression_plot
from analisi import ridge_regression, ridge_regression_plot
from analisi import ridge_logit, ridge_logit_plot
from analisi import elastic_net, elastic_net_plot
from analisi import enet_logit, enet_logit_plot
from analisi import huber_regression, huber_regression_plot
from analisi import lda, lda_plot, qda, qda_plot, rda, rda_plot
from analisi import pcoa, pcoa_plot
from analisi import kmedoids, kmedoids_plot
from analisi import meta_cumulative, meta_cumulative_plot
from analisi import hierarchical_workbench as hierarchy
from analisi.layout_panels import EMPTY_PANEL
from analisi.analysis_chain import (MAX_ANALYSIS_NODES, AnalysisGraph, ChainCancelled, ResultSource,
                                    evaluate_graph, result_frame)
from analisi.axis_breaks import AXIS_BREAKS, axis_breaks_reason
from analisi.plot_insets import PLOT_INSETS, insets_reason
from analisi.linked_axes import linked_axes_status
from analisi.observation_labels import LABELS, label_status_line
from analisi.point_style import POINTS, point_styles_status
from analisi.grouped_bar_style import BAR_STYLES, unavailable_bar_styles
from analisi.data import (EDITABLE_LEGACY_COLUMNS, EDITABLE_LEGACY_EMF, EDITABLE_LEGACY_FIXED_VALUES,
                          EDITABLE_LEGACY_XY, MAX_CELLS, MAX_COLUMNS, MAX_ENTRY, Dataset, info_references,
                          load_tables, load_workspace, project_document, read_workspace_bytes, rename_formula_columns,
                          save_project)
from analisi.ecdf_graph import METHOD as ECDF_GRAPH, style_after_parameter_change as ecdf_style
from analisi.frequency import FREQUENCY, style_after_parameter_change as frequency_style
from analisi.interaction_plot import METHOD as INTERACTION_PLOT, style_after_parameter_change as interaction_style
from analisi.parallel_coordinates import (
    METHOD as PARALLEL_COORDINATES,
    style_after_parameter_change as parallel_style,
)
from analisi.raincloud_plot import METHOD as RAINCLOUD_PLOT, style_after_parameter_change as raincloud_style
from analisi.alluvial_plot import METHOD as ALLUVIAL_PLOT, style_after_parameter_change as alluvial_style
from analisi.set_intersections import METHOD as SET_INTERSECTIONS, style_after_parameter_change as set_intersections_style
from analisi.calendar_heatmap import METHOD as CALENDAR_HEAT_MAP, style_after_parameter_change as calendar_style
from analisi.marginal_scatter import METHOD as MARGINAL_SCATTER, style_after_parameter_change as marginal_scatter_style
from analisi.ridgeline_plot import METHOD as RIDGELINE_PLOT, style_after_parameter_change as ridgeline_style
from analisi.mosaic_plot import METHOD as MOSAIC_PLOT, style_after_parameter_change as mosaic_style
from analisi.waterfall_plot import METHOD as WATERFALL_PLOT, style_after_parameter_change as waterfall_style
from analisi.dumbbell_plot import METHOD as DUMBBELL_PLOT, style_after_parameter_change as dumbbell_style
from analisi.ternary_plot import METHOD as TERNARY_PLOT, style_after_parameter_change as ternary_style
from analisi.graph_annotations import ANNOTATIONS
from analisi.graph_shapes import SHAPES
from analisi import linked_tables
from analisi.linked_tables import TABLES, FrameSource, Problem, TableSpec
from analisi.worksheet_number_format import Renderer, automatic_text
from analisi.cell_search import apply_replace, stale_cells
from analisi.grid_headings import new_variable_name, xy_replicate_groups, xy_source_roles
from analisi.grid_data import clear_block, edit_cell_value, grow_rows, paste_block
from analisi.category_levels import (LevelEditError, apply_level_plan, can_rename_levels, find_blocking_recipes,
                                     format_recipe_blockers)
from analisi.category_order import WORKSHEET_ORDERS, keep_source_columns
from analisi.variable_types import TYPES, VARIABLE_TYPES, convert_type
from analisi.numeric_series import NumericSeriesPlan, apply_numeric_series, plan_numeric_series, series_text
from analisi import rm_sphericity
from analisi.i18n import tr, translate_message, ui
from analisi.info import MAX_INFO_SHEETS, InfoSheet, info_contexts, table_info_context, validate_info_sheets
from analisi.legacy_notes import VIEW_NOTES, WORKSHEET_NOTES
from analisi.repeated_input import SAVED_REPLICATE_DISPLAY
from analisi.plot_function import OBSERVATION_COLUMNS, PLOT_FUNCTION
from analisi.pca_graphs import SAVED_DIRECTIONS as PCA_SAVED_DIRECTIONS, SAVED_VIEWPORT as PCA_SAVED_VIEWPORT
from analisi.pca_overlays import SAVED_APPEARANCE as PCA_OVERLAY_APPEARANCE
from analisi.pca_parallel_archive import ARCHIVE as PCA_PARALLEL_ARCHIVE
from analisi.monte_carlo import MONTE_CARLO as MONTE_CARLO_METHOD, MonteCarloCancelled, monte_carlo
from analisi.kmeans_archive import ARCHIVE as KMEANS_ARCHIVE
from analisi import kmeans_options, kmeans_reports
from analisi.kmeans_stability import METHOD as KMEANS_STABILITY, analysis as kmeans_stability
from analisi import logistic_validation
from analisi.pairwise_graph import (SECTION as PAIRWISE_SECTION, attach as attach_pairwise,
                                    comparison_rows as pairwise_rows, endpoint_resolver as pairwise_endpoint,
                                    graph_problem as pairwise_graph_problem, read_section as read_pairwise,
                                    source_problem as pairwise_source_problem, sync_letters_table)
from analisi.parallel_analyses import precompute as precompute_analyses
from analisi.presentation import Layout, apply_style, compose_layout, validate_graph_style
from analisi.legacy_emf_edit import LIMIT_SOURCE
from analisi.stats import FIXED_COEFFICIENTS, STARTING_COEFFICIENTS, STARTING_COEFFICIENTS_BY_SERIES
from analisi.legacy_fit_graph import FIT_GRAPH_SPEC, FIT_INTERVAL_BAND
from analisi.nonlinear_calibration import PADE_DRAWING
from analisi.legacy_xml_qc import QC_REFERENCE
from analisi.legacy_layout_edit import LEGACY_EDITABLE_PANELS, LEGACY_PANEL_DATA, LEGACY_PANEL_EDITS
from analisi.legacy_project_metadata import XML_ERROR_BARS
from analisi.legacy_restore import (LEGACY_GRAPH_LINK,
                                   LEGACY_GRAPH_STYLE, LEGACY_LAYOUT_GRID, LEGACY_NOTES, LEGACY_PREVIEW, LEGACY_TITLE,
                                   SAVED_BINARY_GRAPH, SAVED_BINARY_LAYOUT, SAVED_BINARY_RESULT,
                                   SAVED_EDITABLE_GRAPH, SAVED_XY, linked_curve_view, linked_panel_readers, panel_source_style,
                                   resolve_layout_panel_graphs)
from analisi.legacy_xml_binding import SCATCHARD
from analisi.layout_arrangement import change_objects, layered, step_layered
from analisi.legacy_zip_layout import (ZIP_LAYOUT, append_centered_layout_text, can_duplicate_positioned_panels,
                                       duplicate_positioned_panels, fit_edited_layout_text, fitted_panel,
                                       position_panels, positioned_arrangement, positioned_object_count,
                                       positioned_objects, set_layout_note_text, set_positioned_arrangement)
from analisi.legacy_zip_xy import ZIP_SPARSE_XY
from analisi.shape_interaction import ShapeHistory
from analisi.select_transform import SELECT_TRANSFORM, seeded_transform_options
from analisi.survival_plot import style_after_parameter_change as survival_style
from analisi.survival_plot import SURVIVAL_GRAPH
from analisi.workbench import GROUPS, analyse
from analisi.worksheet_join_app import WorksheetJoinSources, side_titles, stored_legacy_view
from analisi.worksheet_history import WorksheetChange, WorksheetHistory, WorksheetState
from analisi.conditional_formatting import sync_rule_names, validate_rules as validate_conditional_rules
from analisi.result_conditional_formatting import bind_analysis_id as bind_result_rule_analysis
from analisi.result_conditional_formatting import validate_rules as validate_result_conditional_rules
from analisi.worksheet_column_identity import (COLUMN_IDS, after_deletion as column_ids_after_deletion,
                                               after_insertion as column_ids_after_insertion,
                                               after_rename as column_ids_after_rename,
                                               current_ids, store as store_column_ids)
from analisi.xy_error_bands import xy_band_style_changed
from analisi.xy_errors import XY_ERRORS
from analisi.xy_series import (SERIES_SOURCES, XY_METHOD, XY_WARNINGS_ATTR, assign_colors, retain_recipe_options,
                               style_after_parameter_change as xy_style, xy_series, xy_source_references)
from analisi.worksheet_row_identity import (ROW_SPANS, after_deletion, after_insertion, after_move, after_permutation,
                                           current_spans, move_row_index, row_move_slices, row_tokens,
                                           validate_permutation)
from analisi import source_link
from analisi.worksheet_sort import ASCENDING, plan_row_sort, sort_text, validate_row_sort_plan
from .labels import method_label
from .sheet_commands import RunSheetRename, SheetCommands
from analisi.category_graphs import (AS_GRAPH, BAR_BASELINE, BAR_BLOCK_PLACEMENTS, BAR_DIRECTION,
                                     BARS as GROUPED_BARS, GROUPED_GRAPH,
                                     GROUPED_SERIES_COMPATIBLE_STYLES, HORIZONTAL_BARS, RIGHT_AXIS_FIELDS, RIGHT_SIDE,
                                     GROUPED_BAR_SPACING, GROUPED_SERIES_ORDER, SERIES_BOUNDARY_SPACING,
                                     SERIES_INTERVAL_DIRECTION,
                                     RAW as GROUPED_RAW, SERIES_PLACEMENT, SERIES_SIDE, SERIES_STYLE, STACKED_PLACEMENTS,
                                     grouped_series_summaries, series_boundary_spacing, series_interval_directions,
                                     grouped_right_series, grouped_series_names, grouped_series_order, grouped_style_after_parameter_change,
                                     prune_series_styles, series_placements, transpose_grouped_bar_style)
from analisi.grouped_summaries import SERIES_SUMMARY
from .graph_style_presets import TRANSFERABLE, plan_preset_batch
from .xy_error_bands import xy_bands_warning
from .recovery_store import file_stamp, original_state, source_stamp
from .sessions import canonical
from .strings import qt

PROJECT_SUFFIXES = {".alab", ".prism", ".prismt", ".pzf", ".pzt", ".pzfx", ".xml"}
DATA_SUFFIXES = {".csv", ".tsv", ".txt", ".xlsx"}
OPEN_FILTER = "*.alab *.csv *.tsv *.txt *.xlsx *.prism *.prismt *.pzt *.pzfx *.pzf *.xml"
LEGACY_GRAPH_METHODS = {SAVED_XY, SAVED_BINARY_GRAPH, SAVED_EDITABLE_GRAPH}
SAVED_VIEWS = {SAVED_BINARY_GRAPH, SAVED_BINARY_RESULT, SAVED_BINARY_LAYOUT, SAVED_EDITABLE_GRAPH, SCATCHARD}
HIERARCHY_GRAPH = "Hierarchy graph"
MAX_TABLES = 256
GRAPHING = (*GROUPS["Graphing"], PLOT_FUNCTION)
GRAPH_TYPE_METHODS = (*GRAPHING, "Histogram", FREQUENCY)


def _project_target(path):
    """The project file owns its relative sources, even when opened via a shortcut."""
    path = Path(path)
    return path.resolve() if path.is_symlink() else path.absolute()


def _check_writable_project(target):
    # Atomic replacement only requires write access to the parent on POSIX.
    try:
        mode = target.stat().st_mode
    except FileNotFoundError:
        return
    if not (mode & 0o222) or not os.access(target, os.W_OK):
        raise PermissionError(qt("qt.project_read_only", name=target.name))


def _same_info_context(first, second):
    if first is second:
        return True
    if isinstance(first, ChainMap) and isinstance(second, ChainMap) and first.maps == second.maps:
        return True
    return first == second


def run_view(method):
    """Which sheet shows a run first: its results, its graph or a saved layout."""
    if method == SAVED_BINARY_LAYOUT:
        return "saved-layout"
    if method in LEGACY_GRAPH_METHODS or method in {
            HIERARCHY_GRAPH, anova_comparison_plot.METHOD, anova_diagnostics.METHOD, anova_grouped_plot.METHOD,
            ancova_profile_plot.METHOD, time_roc_auc_plot.METHOD, time_roc_compare_plot.METHOD,
            *cox_validation_plot.METHODS, *multinomial_validation_plot.METHODS, *control_chart_plot.METHODS,
            *gage_rr_plot.METHODS, *process_capability_plot.METHODS, *pcoa_plot.METHODS,
            *pls_regression_plot.METHODS, *kmedoids_plot.METHODS,
            *ridge_regression_plot.METHODS, *ridge_logit_plot.METHODS, *elastic_net_plot.METHODS, *enet_logit_plot.METHODS,
            *huber_regression_plot.METHODS, *lda_plot.METHODS, *qda_plot.METHODS, *rda_plot.METHODS,
            *meta_cumulative_plot.METHODS}:
        return "graph"
    return "result"


@dataclass
class Run:
    method: str
    title: str
    options: dict
    result: object = None
    slot: int = -1
    style: dict | None = None
    calculation_error: str | None = field(default=None, repr=False, compare=False)
    uid: str = field(default_factory=lambda: str(uuid4()), repr=False)
    source: ResultSource | None = None
    label: str | None = None
    # Undo/Redo of the drawings of this graph only: never shared with the worksheet or another graph.
    shape_history: ShapeHistory = field(default_factory=ShapeHistory, repr=False, compare=False)

    @property
    def reference(self):
        return self.title, self.slot

    @property
    def name(self):
        source_title = self.source.table if self.source is not None else self.title
        if self.method == kmeans_reports.PARTITION_GRAPH and self.source is not None:
            source_title = ui(source_title)
        if name := self.label or self.options.get(LEGACY_TITLE):
            return name
        if self.method == rm_sphericity.METHOD:
            choice = self.options.get(rm_sphericity.ROUTE_FIELD)
            if choice in (rm_sphericity.AUTO, rm_sphericity.REML):
                tables = self.result.tables if self.result is not None else {}
                if choice == rm_sphericity.REML or "Model" in tables:
                    label = tr("rm.title.mixed")
                elif "ANOVA" in tables:
                    label = tr("rm.title.anova")
                else:
                    label = tr("rm.title.pending")
                return f"{label} · {source_title}"
        if self.method == anova_diagnostics.METHOD:
            kind = self.options.get(anova_diagnostics.GRAPH)
            if caption := anova_diagnostics.GRAPH_CHOICE_KEYS.get(kind):
                return f"{tr(caption)} · {self.title}"
        if self.method == anova_grouped_plot.METHOD:
            return f"{qt('qt.anova.grouped_title')} · {self.title}"
        if self.method == anova_comparison_plot.METHOD:
            return f"{tr('anova.intervals.title')} · {self.title}"
        if self.method == ancova_profile_plot.METHOD:
            return f"{tr('ancova_ext.profile.title')} · {self.title}"
        if self.method == time_roc_auc_plot.METHOD:
            return f"{tr('troc.graph.auc_title')} · {self.title}"
        if self.method == time_roc_compare_plot.METHOD:
            return f"{tr('trocc.graph.auc_title')} · {self.title}"
        if self.method == cox_validation_plot.CALIBRATION_METHOD:
            return f"{tr('coxval.sheet.Calibration')} · {self.title}"
        if self.method == cox_validation_plot.BRIER_METHOD:
            return f"{tr('coxval.graph.brier_title')} · {self.title}"
        if self.method == multinomial_validation_plot.METHOD:
            return f"{tr('mnlval.graph.title')} · {self.title}"
        if self.method in control_chart_plot.METHODS:
            meta = getattr(getattr(self.result, "figure", None), control_chart_plot.ATTR_DATA, None)
            return f"{control_chart_plot.sheet_name(self.method, meta)} · {self.title}"
        if self.method in gage_rr_plot.METHODS:
            return f"{gage_rr_plot.sheet_name(self.method)} · {self.title}"
        if self.method in process_capability_plot.METHODS:
            return f"{process_capability_plot.sheet_name(self.method)} · {self.title}"
        if self.method in pls_regression_plot.METHODS:
            return f"{pls_regression_plot.sheet_name(self.method)} · {self.title}"
        if self.method in ridge_regression_plot.METHODS:
            return f"{ridge_regression_plot.sheet_name(self.method)} · {self.title}"
        if self.method in ridge_logit_plot.METHODS:
            return f"{ridge_logit_plot.sheet_name(self.method)} · {self.title}"
        if self.method in elastic_net_plot.METHODS:
            return f"{elastic_net_plot.sheet_name(self.method)} · {self.title}"
        if self.method in enet_logit_plot.METHODS:
            return f"{enet_logit_plot.sheet_name(self.method)} · {self.title}"
        if self.method in huber_regression_plot.METHODS:
            return f"{huber_regression_plot.sheet_name(self.method)} · {self.title}"
        if self.method in rda_plot.METHODS:
            return f"{rda_plot.sheet_name()} · {self.title}"
        if self.method in qda_plot.METHODS:
            return f"{qda_plot.sheet_name()} · {self.title}"
        if self.method in lda_plot.METHODS:
            return f"{lda_plot.sheet_name(self.method)} · {self.title}"
        if self.method in pcoa_plot.METHODS:
            return f"{pcoa_plot.sheet_name(self.method)} · {self.title}"
        if self.method in kmedoids_plot.METHODS:
            return f"{kmedoids_plot.sheet_name(self.method)} · {self.title}"
        if self.method == meta_cumulative_plot.METHOD:
            return f"{tr('metacum.graph.title')} · {self.title}"
        if self.method == HIERARCHY_GRAPH:
            output = self.options.get("Graph output", "Dendrogram")
            if output in hierarchy.HIERARCHY_GRAPH_OPTIONS["Graph output"]:
                return f"{ui(output)} · {self.title}"
        return qt("qt.analysis_sheet_title", method=method_label(self.method), source=source_title)

    @property
    def notes(self):
        return self.options.get(LEGACY_NOTES)


class CalculationControl:
    """Progress and cancellation shared by the worker and the window. The worker never touches Qt."""

    def __init__(self):
        self.cancel = threading.Event()
        self._lock = threading.Lock()
        self._done = self._total = 0
        self._note = ""

    def report(self, done, total):
        with self._lock:
            self._done, self._total = max(self._done, done), total

    def describe(self, text):
        """A line the window shows in the status bar while the calculation runs (e.g. the gain of the last step)."""
        with self._lock:
            self._note = str(text)

    def note(self):
        with self._lock:
            return self._note

    def progress(self):
        with self._lock:
            return self._done, self._total


def breaks_warning(figure, style):
    reason = axis_breaks_reason(figure) if figure is not None and (style or {}).get(AXIS_BREAKS) else None
    if not reason:
        return None
    return tr("axis_breaks.status.ignored", reason=translate_message(reason, "axis_breaks.error."))


def insets_warning(figure, style):
    reason = insets_reason(figure) if figure is not None and (style or {}).get(PLOT_INSETS) else None
    if not reason:
        return None
    return tr("plot_insets.status.suspended", reason=translate_message(reason, "plot_insets.error."))


def _xy_source_warnings(figure):
    if figure is None or not getattr(figure, "axes", ()):
        return ()
    raw = getattr(figure.axes[0], XY_WARNINGS_ATTR, ())
    return tuple(translate_message(item["message"], "xy.error.") for item in raw if item.get("message"))


def graph_warning(figure, style):
    """The notes about saved style sections that the graph cannot draw right now (breaks, linked axes)."""
    notes = [note for note in (_xy_source_warnings(figure), breaks_warning(figure, style), insets_warning(figure, style),
                               xy_bands_warning(figure, style),
                               linked_axes_status(figure, style),
                               point_styles_status(figure, (style or {}).get(POINTS)),
                               label_status_line(figure, (style or {}).get(LABELS))) if note]
    flattened = []
    for item in notes:
        if isinstance(item, tuple):
            flattened.extend(item)
        else:
            flattened.append(item)
    if count := unavailable_bar_styles(figure, (style or {}).get(BAR_STYLES)):
        flattened.append(tr("grouped_bar.suspended", count=count))
    return " ".join(flattened) or None


def _attach_pairwise(result, frame, pairwise, method):
    if "message" in pairwise:
        attach_pairwise(result.figure, (), None, message=pairwise["message"])
        return
    tables = pairwise["tables"]
    if tables is None:
        try:
            tables = analyse(pairwise["method"], frame, pairwise["options"]).tables
        except Exception as error:
            attach_pairwise(result.figure, (), None, message=f"The comparison source could not be calculated. {error}")
            return
    rows = pairwise_rows(pairwise["method"], tables, pairwise["options"], pairwise_endpoint(method))
    message = None if rows else "The comparison source has no valid P values for this graph."
    attach_pairwise(result.figure, rows, pairwise["settings"], message=message)


def replicate_scales(style):
    """The axis scales an XY traces per replicate graph is drawn with."""
    style = style or {}
    return {"x_scale": style.get("xscale", "linear"), "y_scale": style.get("yscale", "linear")}


def compute(run, frame, control=None, layout_data=None, pairwise=None, *, result=None, join_data=None, xy_sources=None):
    """Calculate a run and apply its style and comparisons on the window's worker thread.

    ``join_data`` is the right worksheet of a join, read on the window thread by ``Project.join_data``: a frame,
    or the FieldError that explains why it cannot be read (the run then fails with that message)."""
    if isinstance(join_data, Exception):
        raise join_data
    if result is None:
        if run.method == MONTE_CARLO_METHOD and control is not None:
            result = monte_carlo(frame, run.options, progress=control.report, cancel=control.cancel)
        elif run.method == KMEANS_STABILITY and control is not None:  # one progress step per K-means fit
            result = kmeans_stability(frame, run.options, cancel=control.cancel, progress=control.report)
        elif run.method == logistic_validation.METHOD and control is not None:
            result = logistic_validation.analysis(frame, run.options, cancel=control.cancel, progress=control.report)
        elif run.method == time_roc.METHOD and control is not None:  # one progress step per bootstrap replicate
            result = time_roc.time_roc(frame, run.options, cancel=control.cancel, progress=control.report)
        elif run.method == time_roc_compare.METHOD and control is not None:  # one step per bootstrap replicate
            result = time_roc_compare.compare(frame, run.options, cancel=control.cancel, progress=control.report)
        elif control is not None and run.method == "Ansari–Bradley test":
            from analisi.ansari_bradley import ansari_bradley
            result = ansari_bradley(frame, run.options, cancel=control.cancel, progress=control.report)
        elif control is not None and run.method == "Anderson–Darling k-sample test":
            from analisi.anderson_darling import anderson_darling
            result = anderson_darling(frame, run.options, cancel=control.cancel, progress=control.report)
        elif control is not None and run.method == "Two-sample Cramér–von Mises test":
            from analisi.cramer_von_mises import cramer_von_mises
            result = cramer_von_mises(frame, run.options, cancel=control.cancel, progress=control.report)
        elif control is not None and run.method == "Pitman–Morgan paired variances":
            from analisi.pitman_morgan import pitman_morgan
            result = pitman_morgan(frame, run.options, cancel=control.cancel, progress=control.report)
        elif run.method == cox_validation.METHOD and cox_validation.requested(run.options) and control is not None:
            # one progress step per bootstrap replicate; the validation worksheet is join_data
            result = cox_validation.analysis(frame, run.options, join_data, cancel=control.cancel,
                                             progress=control.report)
        elif (run.method == multinomial_validation.METHOD and multinomial_validation.requested(run.options)
              and control is not None):  # one progress step per fold; the other worksheets are join_data
            result = multinomial_validation.analysis(frame, run.options, join_data, cancel=control.cancel,
                                                     progress=control.report)
        elif (run.method == factor_analysis.METHOD and factor_analysis.parallel_requested(run.options)
              and control is not None):  # one progress step per simulation of the parallel analysis
            result = factor_analysis.factor_analysis(frame, run.options, cancel=control.cancel,
                                                     progress=control.report)
        elif run.method == pcoa.METHOD and control is not None:  # distances, decomposition and permutations
            result = pcoa.pcoa(frame, run.options, cancel=control.cancel, progress=control.report)
        elif run.method == kmedoids.METHOD and control is not None:  # distances, BUILD, every SWAP and its gain
            from .kmedoids import progress_note
            result = kmedoids.kmedoids(frame, run.options, cancel=control.cancel, progress=control.report,
                                       note=progress_note(control, run.options))
        elif run.method == XY_METHOD:
            result = xy_series(frame, run.options, left_scale=(run.style or {}).get("yscale", "linear"),
                               sources=xy_sources)
        elif run.method == replicate_traces.METHOD:
            # The axis scales decide where a trace breaks (a value that is not above 0 on a log axis).
            result = replicate_traces.replicate_traces(frame, run.options, **replicate_scales(run.style))
        else:
            result = analyse(run.method, frame, run.options, layout_data=layout_data,
                             cancel=control.cancel if control is not None else None, join_data=join_data)
    if result.figure is not None and run.style:
        try:
            apply_style(result.figure, run.style)
        except ValueError as error:
            result.style_warning = str(error)
        else:
            result.style_warning = graph_warning(result.figure, run.style)
    elif result.figure is not None:
        result.style_warning = graph_warning(result.figure, run.style)
    if pairwise is None or result.figure is None or not result.figure.axes:
        sync_letters_table(result)
    else:
        try:
            _attach_pairwise(result, frame, pairwise, run.method)
        finally:
            sync_letters_table(result)
    from analisi.bubble_style import sync_bubble_tables
    sync_bubble_tables(result)
    return result


def result_as_table(frame):
    """A result table as an editable worksheet: index levels become ordinary columns."""
    if not isinstance(frame.index, pd.RangeIndex):
        labels = frame.index
        columns = set(frame.columns)
        names = []
        for level, title in enumerate(labels.names, 1):
            column = title or ("Label" if labels.nlevels == 1 else f"Level {level}")
            while column in columns:
                column += " (index)"
            columns.add(column)
            names.append(column)
        if isinstance(labels, pd.MultiIndex):
            frame = frame.reset_index(names=names)
        else:
            frame = frame.set_axis(pd.Index([str(value) if isinstance(value, tuple) else value for value in labels],
                                            name=names[0], tupleize_cols=False)).reset_index()
    result = frame.rename(columns=str)
    result.attrs.pop(VARIABLE_TYPES, None)
    return result


@dataclass
class RefreshJob:
    """Immutable inputs of a background recalculation of linked analyses."""
    graph: AnalysisGraph
    selected: list
    roots: dict
    cached: dict
    clones: dict
    pairwise: dict
    layout_data: dict
    control: CalculationControl
    join_data: dict = field(default_factory=dict)  # uid -> right worksheet frame (or its FieldError) of a join
    xy_sources: dict = field(default_factory=dict)  # uid -> multi-sheet XY snapshot dict


@dataclass(frozen=True)
class Snapshot:
    """A detached copy of what a project has confirmed, taken on the GUI thread and serialised elsewhere."""
    tables: dict
    layouts: list
    info_sheets: tuple
    sheet_metadata: dict = field(default_factory=dict)

    def to_bytes(self, batch=256):
        """The .alab bytes, identical to what Save writes. Safe on any thread: nothing here is shared with the
        project. The rows are encoded ``batch`` rows at a time: ``json.dumps`` holds the interpreter lock for the
        whole call, so one call on a 10,000 × 30 table would freeze the window for about a tenth of a second."""
        document = project_document(self.tables, layouts=self.layouts, info_sheets=self.info_sheets,
                                    sheet_metadata=self.sheet_metadata)
        marker = uuid4().hex
        rows = {}
        for index, record in enumerate(document["tables"]):
            placeholder = f"\x00{marker}:{index}\x00"
            rows[json.dumps(placeholder, ensure_ascii=False)] = record["rows"]
            record["rows"] = placeholder
        text = json.dumps(document, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        for placeholder, table in rows.items():
            pieces = [json.dumps(table[start:start + batch], ensure_ascii=False, allow_nan=False,
                                 separators=(",", ":"))[1:-1] for start in range(0, len(table), batch)]
            text = text.replace(placeholder, "[" + ",".join(pieces) + "]", 1)
        data = text.encode("utf-8")
        if len(data) > MAX_ENTRY:
            raise ValueError("The project exceeds the 32 MiB limit.")
        return data


@dataclass(frozen=True, eq=False)
class InfoPasteChange(WorksheetChange):
    """Only the linked Info sheet involved in the paste belongs to this undo step."""
    original: InfoSheet | None
    imported: InfoSheet


@dataclass(frozen=True, eq=False)
class WorksheetBatchChange:
    """One undoable edit across several worksheets (e.g. File → File links…)."""
    label: str
    changes: tuple
    seq: int = 0


@dataclass(frozen=True, eq=False)
class SourceUpdateSpec:
    """One worksheet update to prepare and commit inside ``Project.update_from_sources``."""
    title: str
    plan: object
    choice: object = None
    decisions: object = None
    replace_rows: bool = False
    expected_state: object = None


@dataclass(frozen=True, eq=False)
class PreparedSourceUpdate:
    """Validated data and metadata ready to apply atomically to one worksheet."""
    title: str
    dataset: object
    before: WorksheetState
    after: WorksheetState
    data_changed: bool
    changed: bool


@dataclass(frozen=True, eq=False)
class StyleBatchChange:
    """One undoable multi-graph figure style step capturing only the affected runs' styles."""
    label: str
    before: dict
    after: dict
    seq: int = 0


@dataclass(frozen=True, eq=False)
class FormatChange:
    """One undoable graph format step capturing options (if recalculated) and style."""
    uid: str
    label: str
    before_options: dict | None
    after_options: dict | None
    before_style: dict | None
    after_style: dict | None
    seq: int = 0


@dataclass(frozen=True)
class LayoutChange:
    index: int
    before: Layout
    after: Layout
    seq: int


@dataclass(frozen=True)
class LayoutFamilyChange(LayoutChange):
    bundle: object
    runs: tuple


@dataclass(frozen=True, eq=False)
class AddTableChange:
    """One undoable worksheet creation step (for example from XY region selection)."""
    title: str
    dataset: object
    info_sheets: tuple
    label: str
    seq: int = 0


@dataclass(frozen=True)
class BatchStyleOutcome:
    """Outcome of applying a figure style preset to a selection of graphs."""
    preset_name: str
    selected_uids: tuple
    changed_uids: tuple
    unchanged_uids: tuple


class ProjectHistory(WorksheetHistory):
    """Project undo/redo for worksheet edits, figure style batches and layout edits."""

    def __init__(self, *, memory_budget=96 * 1024 * 1024):
        self._seq = 0
        super().__init__(memory_budget=memory_budget)

    def clear(self):
        super().clear()
        self._seq = 0

    def next_seq(self):
        self._seq += 1
        return self._seq

    def next_change(self, *, redo=False):
        if not self.can_apply(redo=redo):
            return None
        return self.changes[self.position if redo else self.position - 1]

    def record_style_batch(self, label, before, after):
        if not before or before == after:
            return False
        del self.changes[self.position:]
        self.changes.append(StyleBatchChange(label, deepcopy(before), deepcopy(after), self.next_seq()))
        self._trim()
        self.position = len(self.changes)
        return True

    def record_rename(self, kind, uid, before, after):
        del self.changes[self.position:]
        self.changes.append(RunSheetRename(kind, uid, before, after, self.next_seq()))
        self._trim()
        self.position = len(self.changes)

    def record_format(self, uid, label, before_options, after_options, before_style, after_style):
        if (before_options == after_options) and ((before_style or None) == (after_style or None)):
            return False
        del self.changes[self.position:]
        self.changes.append(FormatChange(
            uid, label, deepcopy(before_options), deepcopy(after_options),
            deepcopy(before_style), deepcopy(after_style), self.next_seq(),
        ))
        self._trim()
        self.position = len(self.changes)
        return True

    def forget_formats(self, uid):
        """Format snapshots contain options for one graph recipe."""
        kept = []
        position = self.position
        for index, change in enumerate(self.changes):
            if isinstance(change, FormatChange) and change.uid == uid:
                position -= index < self.position
            else:
                kept.append(change)
        self.changes[:] = kept
        self.position = position

    def record_layout(self, index, before, after, *, family=None):
        del self.changes[self.position:]
        args = index, deepcopy(before), deepcopy(after), self.next_seq()
        self.changes.append(LayoutChange(*args) if family is None else LayoutFamilyChange(*args, *family))
        self._trim()
        self.position = len(self.changes)

    def record_info_paste(self, change):
        del self.changes[self.position:]
        self.changes.append(change)
        self._trim()
        self.position = len(self.changes)

    def record_batch(self, label, changes):
        changes = tuple(change for change in changes if change.before.changed(change.after))
        if not changes:
            return False
        del self.changes[self.position:]
        self.changes.append(WorksheetBatchChange(label, changes, self.next_seq()))
        self._trim()
        self.position = len(self.changes)
        return True

    def record_add_table(self, title, dataset, info_sheets, label):
        del self.changes[self.position:]
        self.changes.append(AddTableChange(title, dataset, tuple(info_sheets), label, self.next_seq()))
        self._trim()
        self.position = len(self.changes)
        return True

    def _trim(self):
        while True:
            states = []
            for change in self.changes:
                if isinstance(change, WorksheetChange):
                    states.extend((change.before, change.after))
                elif isinstance(change, WorksheetBatchChange):
                    for item in change.changes:
                        states.extend((item.before, item.after))
            sizes = {}
            exclusions = {}
            backgrounds = {}
            for state in states:
                key = id(state.raw)
                if key not in sizes:
                    sizes[key] = self.frame_sizes.get(key)
                    if sizes[key] is None:
                        sizes[key] = int(state.raw.memory_usage(deep=True).sum())
                exclusions[id(state.excluded)] = len(state.excluded) * 72
                if state.cell_backgrounds:
                    backgrounds[id(state.cell_backgrounds)] = len(state.cell_backgrounds) * 112
                if state.conditional_formats:
                    backgrounds[id(state.conditional_formats)] = len(state.conditional_formats) * 256
                if state.row_heights:
                    backgrounds[id(state.row_heights)] = len(state.row_heights) * 64
                for sheets in (state.result_backgrounds or {}).values():
                    for cells in sheets.values():
                        backgrounds[id(cells)] = len(cells) * 112
                if state.number_formats:
                    backgrounds[id(state.number_formats)] = len(state.number_formats) * 160
                for sheets in (state.result_number_formats or {}).values():
                    for formats in sheets.values():
                        backgrounds[id(formats)] = len(formats) * 160
                if state.text_styles:
                    backgrounds[id(state.text_styles)] = state.text_styles.run_count() * 200
                if state.source_link is not None:  # 16 bytes per confirmed file row.
                    backgrounds[id(state.source_link)] = len(state.source_link.digests) + 1024
                for sheets in (state.result_text_styles or {}).values():
                    for styles in sheets.values():
                        backgrounds[id(styles)] = styles.run_count() * 200
                for rules in (state.result_conditional_formats or {}).values():
                    backgrounds[id(rules)] = len(rules) * 256
            style_bytes = sum(len(repr(change.before)) + len(repr(change.after))
                              for change in self.changes if isinstance(change, StyleBatchChange))
            for change in self.changes:
                if isinstance(change, InfoPasteChange):
                    for sheet in (change.original, change.imported):
                        if sheet:
                            sizes[id(sheet)] = 4 * (len(sheet.notes) + sum(len(k) + len(v) for k, v in sheet.fields))
                if isinstance(change, LayoutFamilyChange):
                    for dataset in change.bundle.tables.values():
                        key = id(dataset.raw)
                        if key not in sizes:
                            size = self.frame_sizes.get(key)
                            sizes[key] = size if size is not None else int(dataset.raw.memory_usage(deep=True).sum())
                elif isinstance(change, AddTableChange):
                    key = id(change.dataset.raw)
                    if key not in sizes:
                        size = self.frame_sizes.get(key)
                        sizes[key] = size if size is not None else int(change.dataset.raw.memory_usage(deep=True).sum())
            self.frame_sizes = sizes
            total_bytes = sum(sizes.values()) + sum(exclusions.values()) + sum(backgrounds.values()) + style_bytes
            if len(self.changes) == 1 or (len(self.changes) <= 24 and total_bytes <= self.memory_budget):
                return
            del self.changes[0]


class TableLookup:
    """Reads the sheets and results that linked tables point at, on the window thread.

    It never calculates: a result that is not there yet, or whose last calculation failed, is reported as such.
    The frame of a sheet is read once per lookup, so redrawing every table after an edit costs one pass."""

    def __init__(self, project):
        self.project = project
        self._sheets = {}

    def sheet(self, title):
        if title in self._sheets:
            return self._sheets[title]
        dataset = self.project.tables.get(title)
        if dataset is None:
            found = Problem("missing", tr("linked_table.detail.sheet", name=title))
        else:
            try:
                # Without formulas or a column order the stored frame is what the grid shows: no copy of a big sheet.
                frame = dataset.raw if not dataset.formulas and dataset.column_order is None else dataset.frame()
            except (ValueError, TypeError, ZeroDivisionError) as error:
                found = Problem("error", str(error))
            else:
                formats = Renderer(dataset.displayed_number_formats)

                def text(row, column, frame=frame, formats=formats):
                    value = frame.iat[row, column]
                    shown = formats.text(column, value)
                    return automatic_text(value) if shown is None else shown

                found = FrameSource(frame, text, spans=current_spans(dataset.raw))
        self._sheets[title] = found
        return found

    def result(self, analysis, table):
        run = next((other for other in self.project.runs if other.uid == analysis), None)
        if run is None:
            return Problem("missing", tr("linked_table.detail.analysis"))
        if run.calculation_error:
            return Problem("error", run.calculation_error)
        if run.result is None:
            return Problem("pending", tr("linked_table.detail.pending"))
        frame = run.result.tables.get(table)
        if frame is None:
            return Problem("missing", tr("linked_table.detail.result_table", name=table))
        formats = Renderer(self.project.tables[run.title].result_number_formats.get(run.slot, {}).get(table, {}))

        def label(position, frame=frame):
            value = frame.index[position]
            return " · ".join(automatic_text(part) for part in value) if isinstance(value, tuple) \
                else automatic_text(value)

        def text(row, column, frame=frame, formats=formats):
            value = frame.iat[row, column]
            shown = formats.text(column + 1, value)  # Position 0 of a result grid is the row-title column.
            return automatic_text(value) if shown is None else shown

        return FrameSource(frame, text, row_label=label, labelled=not isinstance(frame.index, pd.RangeIndex))


class Project(WorksheetJoinSources, SheetCommands):
    def __init__(self, number=1):
        self.number = number
        self.tables = {}
        self.runs = []
        self.layouts = []
        self.linked_graph_views = {}
        self.info_sheets = {}
        self.sheet_metadata = {}
        self.path = None
        self.origin = None
        self.revision = 0  # Grows at every change (each ``dirty = True``): recovery copies follow it.
        self.dirty = False
        self.history = ProjectHistory()
        self.undo_changed_data = True  # Set by ``undo``: False after undoing colours or number formats only.
        self.undo_changed_titles = ()  # Set by ``undo``: titles touched by a multi-worksheet batch undo/redo.
        self.undo_style_uids = ()  # Set by ``undo``: affected run UIDs after undoing/redoing a style batch.
        self.undo_layout_index = None
        self.undo_created_title = None
        self.undo_removed_title = None
        self.source_link_checks = {}  # Session-only last check status per linked worksheet title.
        # Recovery copies (trama_qt/recovery.py): one key for the life of this project, a sequence of generations,
        # the original the copy refers to and the state that original had when it was opened or saved.
        self.recovery_key = uuid4().hex
        self.recovery_generation = 0
        self.recovered_from = None  # The original of a recovered copy (str), which stays on disk untouched.
        self.recovered_title = None
        self.recovery_base_title = None  # The title the copy was taken under (without "recovered").
        self.save_suggestion = None  # Where Save as proposes to put a recovered copy.
        self.source_stamp = None

    @property
    def dirty(self):
        return self._dirty

    @dirty.setter
    def dirty(self, value):
        self._dirty = bool(value)
        if value:
            self.revision += 1

    # -- identity -------------------------------------------------------------------------------
    @property
    def title(self):
        path = self.path or self.origin
        if path:
            return path.name
        return self.recovered_title or tr("project.untitled", number=self.number)

    @property
    def recovery_source(self):
        """The original this project stands for, as a string: the saved file, the imported file, or for a
        recovered copy the original it came from."""
        path = self.path or self.origin
        return str(path) if path is not None else self.recovered_from

    def is_empty(self):
        return not self.tables and not self.info_sheets and not self.layouts and not self.dirty and self.path is None

    def unique_title(self, title, *, occupied=None):
        occupied = self.tables if occupied is None else occupied
        proposed, number = title, 2
        while proposed in occupied:
            proposed = f"{title} ({number})"
            number += 1
        return proposed

    @staticmethod
    def runs_for(title, dataset):
        """The Run of every stored analysis of a table, with the identity, source and name it was saved with."""
        return [Run(method, title, options, slot=index, style=dataset.graph_styles.get(index),
                    uid=dataset.analysis_ids.get(index, str(uuid4())), source=dataset.analysis_sources.get(index),
                    label=dataset.analysis_labels.get(index))
                for index, (method, options) in enumerate(dataset.analyses)]

    # -- files ----------------------------------------------------------------------------------
    def load(self, path, *, initial_sheet=None, import_warnings=None, link_folder=None, info_defaults=None,
             affected_runs=None):
        """Open a project or import a data file into this project. Returns the titles added."""
        path = Path(path)
        if path.suffix.lower() == ".alab":
            metadata = source_stamp(path)
            payload = read_workspace_bytes(path)
            if metadata is None or len(payload) != metadata[0]:
                raise ValueError(qt("qt.project_changed_on_open", name=path.name))
            stamp = [*metadata, sha256(payload).hexdigest()]
            loaded, layouts, info_sheets = load_workspace(path, include_info=True, payload=payload)
            if original_state(path, stamp) != "unchanged":
                raise ValueError(qt("qt.project_changed_on_open", name=path.name))
            folder = _project_target(path).parent if link_folder is None else Path(link_folder).absolute()
            for dataset in loaded.values():
                if dataset.source_link is not None and dataset.source_link.relative:
                    dataset.source_link = replace(dataset.source_link, relative_folder=folder)
            from .frozen_output import restore
            runs = [run for name, table in loaded.items() for run in self.runs_for(name, table)]
            frozen = loaded.sheet_metadata.get("frozen_runs", {})
            for run in runs:
                if run.uid in frozen:
                    run.result = restore(frozen[run.uid])
            self.tables, self.layouts, self.runs = loaded, layouts, runs
            self.linked_graph_views.clear()
            self.sheet_metadata = loaded.sheet_metadata
            self.info_sheets = {sheet.uid: sheet for sheet in info_sheets}
            self.path = path
            self.history.clear()
            self.source_link_checks.clear()
            self.dirty = False
            self.source_stamp = stamp
            return list(loaded)
        info_sheets = []
        tables = load_tables(path, restore_legacy=True, info_sheets=info_sheets,
                             initial_sheet=initial_sheet, import_warnings=import_warnings)
        if path.suffix.lower() in PROJECT_SUFFIXES and not self.tables:
            self.origin = path
            self.source_stamp = source_stamp(path)
        # A saved project already owns its sheets and formula scopes.
        return self.add_tables(tables, info_sheets, affected_runs=affected_runs,
                               info_defaults=info_defaults if path.suffix.lower() in DATA_SUFFIXES else None)

    @staticmethod
    def _bind_imported_xy_sources(datasets, names):
        """Bind imported multi-sheet XY entries to the project's live table and column identities."""
        col_ids_by_title = {}
        for dataset in datasets.values():
            for slot, (method, options) in enumerate(dataset.analyses):
                if method != XY_METHOD or not isinstance(options, dict) or SERIES_SOURCES not in options:
                    continue
                rebound_entries = []
                changed = False
                for entry in options[SERIES_SOURCES]:
                    target_title = names.get(entry.get("sheet_name"), entry.get("sheet_name"))
                    if target_title in datasets:
                        target_ds = datasets[target_title]
                        if target_title not in col_ids_by_title:
                            if COLUMN_IDS not in target_ds.raw.attrs:
                                store_column_ids(target_ds.raw, current_ids(target_ds.raw))
                            col_ids_by_title[target_title] = current_ids(target_ds.raw, target_ds.formulas)
                        col_ids = col_ids_by_title[target_title]
                        rebound = {
                            **entry,
                            "sheet_id": target_ds.uid,
                            "sheet_name": target_title,
                            "x_id": col_ids.get(entry.get("x_name"), entry.get("x_id")),
                            "y_id": col_ids.get(entry.get("y_name"), entry.get("y_id")),
                        }
                        changed = changed or rebound != entry
                        rebound_entries.append(rebound)
                    else:
                        rebound_entries.append(entry)
                if changed:
                    dataset.analyses[slot] = (method, {**options, SERIES_SOURCES: rebound_entries})

    def add_tables(self, tables, info_sheets=(), *, info_defaults=None, affected_runs=None):
        if not tables and not info_sheets:
            raise ValueError("No data tables were found.")
        if len(self.tables) + len(tables) > MAX_TABLES:
            raise ValueError("A project supports up to 256 data tables.")
        occupied, names = set(self.tables), {}
        for name in tables:
            title = self.unique_title(name, occupied=occupied)
            names[name] = title
            occupied.add(title)
        incoming = [replace(sheet, table=names[sheet.table]) if sheet.table in names else sheet
                    for sheet in info_sheets]
        if info_defaults is not None and info_defaults.automatic:
            linked = {sheet.table for sheet in incoming if not sheet.floating}
            new_links = [title for title in names.values() if title not in linked]
            if len(self.info_sheets) + len(incoming) + len(new_links) > MAX_INFO_SHEETS:
                raise ValueError(qt("qt.info_defaults_capacity", count=MAX_INFO_SHEETS))
            incoming.extend(info_defaults.linked_sheet(title) for title in new_links)
        for name, frame in tables.items():
            title = names[name]
            for number, note in enumerate(frame.attrs.get(WORKSHEET_NOTES, ()), 1):
                note_title = tr("worksheet.imported_note", name=title[:122], number=number)
                incoming.append(InfoSheet(note_title, notes=note.text, table=title, note_styles=note.styles,
                                          floating=True, note_appearance=note.appearance, note_layout=note.layout,
                                          note_paragraphs=note.paragraphs, note_scripts=note.scripts,
                                          note_typography=note.typography, note_colors=note.colors,
                                          note_links=note.links, note_alignments=note.alignments))
        validate_info_sheets((*self.info_sheets.values(), *incoming), occupied)
        sheets = {**self.info_sheets, **{sheet.uid: sheet for sheet in incoming}}
        contexts = info_contexts(sheets.values())
        changes, stale = {}, []
        if any(s.table is None and s.use_constants and s.fields for s in incoming):
            changes, stale = self._info_changes(contexts, importing=True)
        datasets, imported_runs = {}, []
        for name, frame in tables.items():
            title = names[name]
            source = frame.reset_index(drop=True)
            source.attrs.pop(WORKSHEET_NOTES, None)
            source.attrs.pop(VIEW_NOTES, None)
            source.attrs.pop(ROW_SPANS, None)
            datasets[title] = Dataset(source, info=contexts.get(title, contexts[None]))
        self._bind_imported_xy_sources(datasets, names)
        for name, frame in tables.items():
            title = names[name]
            runs = self.runs_for(title, datasets[title])
            imported_runs.extend(runs)
            for (kind, slot), notes in frame.attrs.get(VIEW_NOTES, {}).items():
                if kind == "data":
                    label, table, worksheet = title, title, None
                else:
                    run = runs[slot]
                    label, table, worksheet = run.name, None, f"{kind}:{run.uid}"
                label = " ".join(label.splitlines())[:122]
                for number, imported in enumerate(notes, 1):
                    if len(sheets) >= MAX_INFO_SHEETS:
                        break
                    note = InfoSheet(tr("worksheet.imported_note", name=label, number=number), notes=imported.text,
                                     note_styles=imported.styles, note_layout=imported.layout,
                                     note_paragraphs=imported.paragraphs, note_scripts=imported.scripts,
                                     floating=True, use_constants=False,
                                     table=table, worksheet=worksheet, note_appearance=imported.appearance,
                                     note_typography=imported.typography, note_colors=imported.colors,
                                     note_links=imported.links, note_alignments=imported.alignments)
                    sheets[note.uid] = note
        self.info_sheets = sheets
        for title, context in changes.items():
            self.tables[title].info = context
        if affected_runs is not None and stale:
            affected_runs.extend(self.readers(stale))
        self.tables.update(datasets)
        self.runs.extend(imported_runs)
        self._add_imported_layouts(imported_runs)
        self.dirty = True
        return list(datasets)

    def add_undoable_table(self, name, frame, *, label=None, info_defaults=None):
        """Create one worksheet using the standard rules and record a single Undo/Redo step."""
        before_info = set(self.info_sheets)
        title, = self.add_tables({name: frame}, info_defaults=info_defaults)
        added_info = tuple(sheet for uid, sheet in self.info_sheets.items() if uid not in before_info)
        self.history.record_add_table(
            title,
            self.tables[title],
            added_info,
            label or qt("qt.xy_region_create_history"),
        )
        return title

    def _add_imported_layouts(self, runs):
        """Create editable pages only when every panel has a unique native graph in this import."""
        graphs = {}
        for run in runs:
            if linked_curve_view(run) and isinstance(link := run.options.get(LEGACY_GRAPH_LINK), str):
                graphs[link] = None if link in graphs else run.reference
        names = {layout.name for layout in self.layouts}
        for run in runs:
            if len(self.layouts) >= 128:
                break
            grid = run.options.get(LEGACY_LAYOUT_GRID) if run.method == SAVED_BINARY_LAYOUT else None
            if not isinstance(grid, dict):
                continue
            columns, links = grid.get("columns"), grid.get("links")
            if (type(columns) is not int or not 1 <= columns <= 4 or not isinstance(links, list)
                    or not 1 <= len(links) <= 12 or len(links) % columns
                    or any(not isinstance(link, str) or graphs.get(link) is None for link in links)):
                continue
            base = f"{run.name[:130]} · {tr('layout.imported_editable')}"
            name, number = base, 2
            while name in names:
                name, number = f"{base} ({number})", number + 1
            self.layouts.append(Layout(name, columns, [graphs[link] for link in links]))
            names.add(name)

    def _info_changes(self, scoped, *, importing=False):
        """Plan affected worksheets before committing any imported data or notes."""
        global_context = scoped[None]
        sheet_records = self.sheet_metadata.get("sheets")
        contexts, stale = {}, []
        for title, dataset in self.tables.items():
            if sheet_records and sheet_records.get(f"data:{title}", {}).get("locked"):
                continue
            context = scoped.get(title, global_context)
            if _same_info_context(context, dataset.info):
                continue
            contexts[title] = context
            if dataset.formulas:
                names = {name for expression in dataset.formulas.values() for name in info_references(expression)}
                if importing:
                    for name in sorted(names):
                        if dataset.info.get(name) is not None and context.get(name) is None:
                            raise ValueError(qt("qt.import_info_conflict", field=name, sheet=title))
                missing = object()
                if any(context.get(name, missing) != dataset.info.get(name, missing) for name in names):
                    stale.append(title)
        return contexts, stale

    def update_info_sheets(self, sheets):
        """Replace the Info sheets and return runs whose formulas read a changed constant."""
        validate_info_sheets(tuple(sheets.values()), self.tables)
        contexts, stale = self._info_changes(info_contexts(sheets.values()))
        self.info_sheets = sheets
        for title, context in contexts.items():
            self.tables[title].info = context
        self.dirty = True
        return self.readers(stale) if stale else []

    def _change_local_info(self, sheet):
        title = sheet.table
        sheets = {**self.info_sheets, sheet.uid: sheet}
        if len(sheets) > MAX_INFO_SHEETS:
            raise ValueError("Invalid Info sheet count or duplicate identifier.")
        sheet_records = self.sheet_metadata.get("sheets")
        if sheet_records and sheet_records.get(f"data:{title}", {}).get("locked"):
            self.info_sheets = sheets
            self.dirty = True
            return []
        dataset = self.tables[title]
        context = table_info_context(sheets.values(), title)
        stale = False
        if not _same_info_context(context, dataset.info):
            if dataset.formulas:
                names = {name for expression in dataset.formulas.values() for name in info_references(expression)}
                missing = object()
                stale = any(context.get(name, missing) != dataset.info.get(name, missing) for name in names)
            dataset.info = context
        self.info_sheets = sheets
        self.dirty = True
        return self.readers([title]) if stale else []

    def change_info(self, sheet):
        """Store an edited Info sheet. Returns the runs to recalculate."""
        current = self.info_sheets[sheet.uid]
        if (sheet.table, sheet.fields, sheet.use_constants) != (current.table, current.fields, current.use_constants):
            if sheet.table is not None and sheet.table == current.table and sheet.table in self.tables:
                return self._change_local_info(sheet)
            return self.update_info_sheets({**self.info_sheets, sheet.uid: sheet})
        self.info_sheets[sheet.uid] = sheet
        self.dirty = True
        return []

    def move_info(self, uid, step):
        sheets = list(self.info_sheets.items())
        row = list(self.info_sheets).index(uid)
        if 0 <= row + step < len(sheets):
            sheets[row], sheets[row + step] = sheets[row + step], sheets[row]
            self.info_sheets = dict(sheets)
            self.dirty = True

    def apply_family(self, bundle, *, prepared=None):
        """Add a finished family copy, all or nothing. Returns the navigator reference of the copied focus."""
        for title in bundle.tables:
            if title in self.tables:
                raise ValueError(f'A data table named "{title}" already exists.')
        if any(sheet.uid in self.info_sheets for sheet in bundle.infos):
            raise ValueError("An Info sheet of the copied family already exists.")
        runs_before, layouts_before = len(self.runs), len(self.layouts)
        infos_before, dirty_before = self.info_sheets, self.dirty
        try:
            self.tables.update(bundle.tables)
            if prepared is None:
                for title, dataset in bundle.tables.items():
                    self.runs.extend(self.runs_for(title, dataset))
            else:
                self.runs.extend(prepared)
            self.layouts.extend(bundle.layouts)
            if bundle.infos:
                additions = {}
                for sheet in bundle.infos:
                    if sheet.worksheet and sheet.worksheet.startswith("layout:"):
                        _, index = sheet.worksheet.split(":", 1)
                        sheet = replace(sheet, worksheet=f"layout:{layouts_before + int(index)}")
                    additions[sheet.uid] = sheet
                self.update_info_sheets(self.info_sheets | additions)
            self.dirty = True
        except Exception:
            for title in bundle.tables:
                self.tables.pop(title, None)
            del self.runs[runs_before:]
            del self.layouts[layouts_before:]
            self.info_sheets, self.dirty = infos_before, dirty_before
            raise
        kind, key = bundle.focus
        if kind in {"result", "graph", "saved-layout"}:
            index = next((i for i, run in enumerate(self.runs) if run.reference == key), None)
            if index is not None:
                return kind, index
        elif kind == "layout":
            return kind, layouts_before + key
        elif kind in {"info", "data"} and (kind == "data" or key in self.info_sheets):
            return kind, key
        return "data", next(iter(bundle.tables))

    def new_table(self, name, rows=20, columns=3, *, info_defaults=None):
        frame = pd.DataFrame({f"Column {index + 1}": pd.Series([pd.NA] * rows, dtype="Float64")
                              for index in range(columns)})
        return self.add_tables({name: frame}, info_defaults=info_defaults)[0]

    def save(self, path, *, as_copy=False):
        path = Path(path)
        if path.suffix.lower() != ".alab":
            raise ValueError(tr("error.alab_name"))
        if as_copy and any(source is not None and canonical(path) == canonical(source)
                           for source in (self.path, self.origin)):
            raise ValueError(qt("qt.save_copy_same_file"))
        target = _project_target(path)
        _check_writable_project(target)
        if self.path is not None and self.source_stamp is not None and canonical(path) == canonical(self.path):
            stamp = self.source_stamp

            def check_original():
                if original_state(path, stamp) not in {"unchanged", "missing"}:
                    raise OSError(qt("qt.project_changed_on_save", name=path.name))

            if original_state(path, stamp[:2]) not in {"unchanged", "missing"}:
                raise OSError(qt("qt.project_changed_on_save", name=path.name))
            check_file = check_original
        else:
            # Another file (Save as, Save a copy): the user agreed to replace it as it is now, so a version another
            # program writes, or a file it creates, while this project is serialised is never replaced.
            try:
                found = file_stamp(path)
            except OSError as error:
                raise OSError(qt("qt.project_changed_on_save", name=path.name)) from error

            def check_destination():
                if found is None:
                    changed = path.exists() or path.is_symlink()
                else:
                    changed = original_state(path, found) != "unchanged"
                if changed:
                    raise OSError(qt("qt.project_changed_on_save", name=path.name))

            check_file = check_destination

        def before_replace():
            # A removed or redirected link must not make the destination look
            # missing while we are still about to overwrite its old target.
            if _project_target(path) != target:
                raise OSError(qt("qt.project_changed_on_save", name=path.name))
            check_file()
            _check_writable_project(target)

        if as_copy:
            # Saving is synchronous. Share the data and detach the maps that link persistence edits.
            tables = {
                name: replace(table, analysis_ids=dict(table.analysis_ids),
                              analysis_sources=dict(table.analysis_sources), analysis_labels=dict(table.analysis_labels))
                for name, table in self.tables.items()
            }
            _persist_links(self.runs, tables, pinned=self._pinned_runs())
        else:
            self.sync_links(persist=True)
            tables = dict(self.tables)
        for title, dataset in tables.items():
            if dataset.source_link is not None:
                tables[title] = replace(dataset, source_link=dataset.source_link.with_relative(target.parent))
        try:
            stamp = save_project(target, tables, layouts=self._layouts_for_save(),
                                 info_sheets=tuple(self.info_sheets.values()), sheet_metadata=self.sheet_metadata,
                                 before_replace=before_replace, record_source=not as_copy)
        except OSError as error:
            if error.errno not in (errno.EACCES, errno.EPERM, errno.EROFS):
                raise
            raise PermissionError(qt("qt.project_folder_write", name=target.name,
                                     folder=target.parent.name or str(target.parent))) from error
        if as_copy:
            return
        for title, dataset in tables.items():
            if dataset.source_link is not None:
                self.tables[title].source_link = dataset.source_link
        self.path = path
        self.dirty = False
        self.recovered_from = self.recovered_title = self.recovery_base_title = self.save_suggestion = None
        self.source_stamp = stamp

    def snapshot(self):
        """What a recovery copy holds, detached from the live project: data, formulas, exclusions, Info, recipes,
        confirmed styles, layouts and analysis links. Results are left out (they are recalculated as after an
        ordinary open), and so are drafts still open in the Inspector or in a dialog, which the project does not
        hold yet. Neither ``path`` nor ``dirty`` change. Cheap: frames are copied, nothing is serialised here."""
        tables = {}
        for title, dataset in self.tables.items():
            twin = copy(dataset)
            twin.raw = dataset.raw.copy(deep=True)
            twin.formulas = dict(dataset.formulas)
            twin.analyses = deepcopy(dataset.analyses)
            twin.excluded = set(dataset.excluded)
            twin.graph_styles = deepcopy(dataset.graph_styles)
            twin.info = dict(dataset.info)
            twin.analysis_ids = dict(dataset.analysis_ids)
            twin.analysis_sources = dict(dataset.analysis_sources)
            twin.analysis_labels = dict(dataset.analysis_labels)
            twin.row_heights = dict(dataset.row_heights)
            twin.conditional_formats = dataset.conditional_formats
            twin.result_conditional_formats = dict(dataset.result_conditional_formats)
            if twin.source_link is not None and self.recovery_source:
                twin.source_link = twin.source_link.with_relative(Path(self.recovery_source).absolute().parent)
            tables[title] = twin
        _persist_links(self.runs, tables, pinned=self._pinned_runs())
        return Snapshot(tables, deepcopy(self.layouts), deepcopy(tuple(self.info_sheets.values())),
                        deepcopy(self.sheet_metadata))

    # -- analysis links -------------------------------------------------------------------------
    def chain_ids(self):
        linked = {run.uid for run in self.runs if run.source is not None}
        parents = {run.source.analysis_id for run in self.runs if run.source is not None}
        return linked | parents

    def sync_links(self, *, persist=False):
        if persist:
            _persist_links(self.runs, self.tables, pinned=self._pinned_runs())

    def _pinned_runs(self):
        # View settings are addressed by run identity, including in projects with no linked analysis recipes.
        selected = {key.split(":", 1)[1] for key in self.sheet_metadata.get("sheets", {})
                    if key.split(":", 1)[0] in {"graph", "result", "saved-layout"}}
        for sheet in self.info_sheets.values():
            if sheet.worksheet:
                kind, identifier = sheet.worksheet.split(":", 1)
                if kind in {"graph", "result", "saved-layout"}:
                    selected.add(identifier)
        # A linked table reads a result by the identity of its analysis: that identity has to be saved with it.
        return selected | self.sheet_metadata.get("frozen_runs", {}).keys() | self.table_analyses()

    def analysis_graph(self, *, replacement=None, additional=None):
        runs = list(self.runs)
        if replacement is not None:
            runs[replacement[0]] = replacement[1]
        if additional is not None:
            runs.append(additional)
        references = {run.reference: run.uid for run in runs}
        dependencies = {}
        for run in runs:
            settings, _ = read_pairwise(run.options)
            reference = (run.title, settings["slot"]) if settings else None
            if reference in references:
                dependencies[run.uid] = [references[reference]]
        return AnalysisGraph([(run.uid, run.source) for run in runs], dependencies=dependencies)

    def input_frame(self, run):
        if run.source is None:
            return self.tables[run.title].frame(mask_excluded=True)
        parent = next((other for other in self.runs if other.uid == run.source.analysis_id), None)
        if parent is None:
            raise ValueError(tr("chain.missing_source"))
        if parent.calculation_error or parent.result is None:
            raise ValueError(tr("chain.calculate_source"))
        return result_frame(parent.result, run.source.table)

    def pairwise_snapshot(self, run):
        """Resolve the comparison source of a graph on the window thread: the worker gets a consistent copy."""
        settings, problem = read_pairwise(run.options)
        if settings is None:
            return None if problem is None else {"message": problem}
        problem = pairwise_graph_problem(run.method, run.options)
        if problem:
            return {"message": problem}
        recipes = self.tables[run.title].analyses if run.title in self.tables else []
        slot = settings["slot"]
        if slot == run.slot or slot >= len(recipes):
            return {"message": "The comparison source is no longer in this table. "
                               "Open Pairwise Comparisons to choose another source."}
        method, options = recipes[slot]
        if method != settings["method"]:
            return {"message": f"The comparison source is now {method}. Open Pairwise Comparisons to choose a source."}
        problem = pairwise_source_problem(run.method, run.options, method, options)
        if problem:
            return {"message": f"{problem} The graph is shown without comparisons."}
        source = next((other for other in self.runs if other.title == run.title and other.slot == slot), None)
        if source is not None and source.source != run.source:
            return {"message": "The comparison source analyzes a different input table. "
                               "Choose an analysis of this graph's input, or remove the comparisons."}
        tables = source.result.tables if source is not None and source.result is not None else None
        return {"settings": settings, "method": method, "options": deepcopy(options), "tables": tables,
                "key": (run.title, slot)}

    def layout_panel_graphs(self, run):
        return resolve_layout_panel_graphs(run, self.runs, self.tables)

    def layout_panel_data(self, run):
        """Data of the editable graphs a saved layout draws again."""
        if not isinstance(run.options.get(LEGACY_PANEL_DATA), dict):
            return None
        return {panel: (self.tables[graph.title].frame(mask_excluded=True),
                        panel_source_style(graph.method, graph.options))
                for panel, graph in self.layout_panel_graphs(run).items()}

    def layout_figure(self, layout, *, show_empty=False):
        figures = self.layout_figures(layout)
        if figures is None:
            return None
        def label(letter):
            return qt("qt.layout_empty_preview", letter=letter)

        return compose_layout(layout.name, layout.columns, figures, paper=layout.paper, background=layout.background,
                              panel_size=layout.panel_size, axis_alignment=layout.axis_alignment,
                              tables=self.layout_table_specs(layout), empty_label=label if show_empty else None,
                              arrangement=layout.arrangement, legend=layout.legend,
                              panel_refs=self.layout_panel_refs(layout))

    # -- linked tables ----------------------------------------------------------------------------
    def table_analyses(self):
        """The identities of the analyses whose results a linked table of this project reads."""
        found = set()
        for run in self.runs:
            found |= linked_tables.source_analyses((run.style or {}).get(TABLES, ()))
        for layout in self.layouts:
            found |= linked_tables.source_analyses(layout.tables)
        return found

    def table_specs(self, records, lookup=None):
        """The linked tables ``records`` with the values they show now (or why they cannot show any)."""
        lookup = lookup or TableLookup(self)
        return tuple(TableSpec(record, linked_tables.resolve(record, lookup)) for record in records)

    def layout_table_specs(self, layout):
        return self.table_specs(layout.tables) if layout.tables else ()

    def sync_run_tables(self, run, lookup=None):
        """Make the figure of ``run`` show the linked tables of its style. True when the figure changed."""
        figure = None if run.result is None else run.result.figure
        if figure is None or self.frozen(run):
            return False
        records = (run.style or {}).get(TABLES, ())
        if not records and not getattr(figure, "_tramastat_tables_signature", ""):
            return False
        return linked_tables.sync_tables(figure, self.table_specs(records, lookup))

    def update_linked_tables(self):
        """Redraw the tables of every graph whose values or look changed; returns those runs.

        Called after every change that can alter what a table reads: a worksheet edit, an Undo, a recalculation,
        a deleted or renamed sheet. A project without linked tables does nothing."""
        if not any((run.style or {}).get(TABLES) or getattr(getattr(run.result, "figure", None),
                                                           "_tramastat_tables_signature", "")
                   for run in self.runs):
            return []
        lookup = TableLookup(self)
        return [run for run in self.runs if self.sync_run_tables(run, lookup)]

    def linked_table_report(self):
        """``(owner, record, resolved)`` of every linked table of the project: the owner is ``("graph", run)`` or
        ``("layout", index)``. A reading aid for the window and for tests; nothing is calculated."""
        lookup, report = TableLookup(self), []
        for run in self.runs:
            for record in (run.style or {}).get(TABLES, ()):
                report.append((("graph", run), record, linked_tables.resolve(record, lookup)))
        for index, layout in enumerate(self.layouts):
            for record in layout.tables:
                report.append((("layout", index), record, linked_tables.resolve(record, lookup)))
        return report

    def table_source_choices(self):
        """Everything a linked table can read: every worksheet and every result table that exists now."""
        choices = [{"kind": "sheet", "sheet": title, "label": title, "rows": len(dataset.raw),
                    "columns": len(dataset.columns)} for title, dataset in self.tables.items()]
        for run in self.runs:
            if run.result is None or run.calculation_error:
                continue
            for name, frame in run.result.tables.items():
                if len(frame) and len(frame.columns):
                    choices.append({"kind": "result", "analysis": run.uid, "table": name,
                                    "label": f"{run.name} · {name}", "rows": len(frame), "columns": len(frame.columns)})
        return choices

    def table_source_preview(self, choice, rows=200, columns=40):
        """``(row labels, column labels, cells)`` of the top left corner of a source, for the range picker."""
        found = self._lookup_choice(TableLookup(self), choice)
        frame = found.frame
        top = min(len(frame), rows)
        left = min(len(frame.columns), columns)
        row_labels = [str(row + 1) if choice["kind"] == "sheet" or not found.labelled else found.row_label(row)
                      for row in range(top)]
        return (row_labels, [str(name) for name in frame.columns[:left]],
                [[found.text(row, column) for column in range(left)] for row in range(top)])

    @staticmethod
    def _lookup_choice(lookup, choice):
        found = (lookup.sheet(choice["sheet"]) if choice["kind"] == "sheet"
                 else lookup.result(choice["analysis"], choice["table"]))
        if isinstance(found, Problem):
            raise ValueError(found.detail or found.state)
        return found

    def table_record(self, choice, box, *, mode="linked", position=(.05, .05), size=linked_tables.DEFAULT_SIZE,
                     headers=None, orientation="normal", grid=True, font=None, record_id=None):
        """A linked table record for the rectangle ``box`` = (top, left, bottom, right), 0-based positions in the
        data rows and columns of the source ``choice`` (see ``table_source_choices``).

        The size of the range is checked before any cell is read. A linked record holds only the reference
        (worksheet row identities; analysis identity, result table and row and column keys); a copy holds the text
        the cells show now. Raises ``ValueError`` for an empty or too large range or a source that cannot be read."""
        top, left, bottom, right = box
        linked_tables.check_size(bottom - top + 1, right - left + 1)
        lookup = TableLookup(self)
        found = self._lookup_choice(lookup, choice)
        frame = found.frame
        if top < 0 or left < 0 or bottom >= len(frame) or right >= len(frame.columns):
            raise ValueError(tr("linked_table.error.outside"))
        names = [str(name) for name in frame.columns]
        columns = names[left:right + 1]
        if any(names.count(name) != 1 for name in columns):
            raise ValueError(tr("linked_table.error.repeated_columns"))
        rows = list(range(top, bottom + 1))
        if choice["kind"] == "sheet":
            source = {"kind": "sheet", "sheet": choice["sheet"], "rows": linked_tables.row_tokens(
                self.tables[choice["sheet"]].raw, rows), "columns": columns}
            origin = choice["label"]
        else:
            labels = [found.row_label(row) for row in range(len(frame))] if found.labelled else []
            keyed = found.labelled and all(labels.count(labels[row]) == 1 for row in rows)
            source = {"kind": "result", "analysis": choice["analysis"], "table": choice["table"],
                      "rows": [labels[row] for row in rows] if keyed else rows,
                      "by": "keys" if keyed else "position", "columns": columns}
            if not keyed:
                source["rows_total"] = len(frame)
            origin = choice["label"]
        first = (source["rows"][0] if choice["kind"] == "result" and keyed else str(top + 1))
        origin = f"{origin}: {first}{'…' if len(rows) > 1 else ''} / {columns[0]}{'…' if len(columns) > 1 else ''}"
        record = {"id": record_id or linked_tables.new_id(), "mode": "linked", "source": source,
                  "position": list(position), "size": float(size), "orientation": orientation, "grid": grid,
                  "headers": headers or ("both" if len(rows) * len(columns) > 1 else "none"),
                  "origin": origin[:200]}
        if font:
            record["font"] = font
        if mode == "copy":
            resolved = linked_tables.resolve(record, lookup)
            if not resolved.ok:
                raise ValueError(resolved.detail or resolved.state)
            record.pop("source")
            record["mode"] = "copy"
            record["values"] = {"rows": list(resolved.row_labels), "columns": list(resolved.column_labels),
                                "cells": [list(line) for line in resolved.cells]}
        return linked_tables.validate_table(record)

    def layout_runs(self, layout):
        by_reference = {run.reference: run for run in self.runs}
        return [by_reference[reference] for reference in layout.panels if reference in by_reference]

    # -- joins ----------------------------------------------------------------------------------------
    def _xy_run_uses_any(self, run, titles):
        if run.method != XY_METHOD or run.source is not None or not isinstance(run.options, dict):
            return False
        ids, names = xy_source_references(run.options)
        target_uids = {getattr(self.tables[t], "uid", None) for t in titles if t in self.tables} - {None}
        return bool(ids & target_uids or names & titles)

    def xy_source_readers(self, titles):
        """XY runs that read any of ``titles`` via multi-sheet ``Series sources``."""
        titles = set(titles)
        return [run for run in self.runs if self._xy_run_uses_any(run, titles)]

    def xy_sources_snapshot(self, run, *, include_all_sheets=False, frame_cache=None):
        """Read referenced (or all) worksheet snapshots for ``run`` on the main thread."""
        if run.method != XY_METHOD:
            return None
        has_sources = isinstance(run.options, dict) and SERIES_SOURCES in run.options
        if not include_all_sheets and not has_sources:
            return None
        cache = {} if frame_cache is None else frame_cache
        if include_all_sheets:
            target_titles = list(self.tables)
        else:
            by_uid = {getattr(ds, "uid", None): title for title, ds in self.tables.items() if getattr(ds, "uid", None)}
            ids, names = xy_source_references(run.options)
            target_titles = []
            if run.title in self.tables:
                target_titles.append(run.title)
            for sid in ids:
                if (title := by_uid.get(sid)) and title not in target_titles:
                    target_titles.append(title)
            for name in names:
                if name in self.tables and name not in target_titles:
                    target_titles.append(name)
        sheets = {}
        for title in target_titles:
            ds = self.tables.get(title)
            if ds is None:
                continue
            if title not in cache:
                cache[title] = ds.frame(mask_excluded=True)
            sheets[title] = {
                "uid": getattr(ds, "uid", None),
                "frame": cache[title],
                "col_ids": current_ids(ds.raw, ds.formulas),
                "var_types": ds.raw.attrs.get(VARIABLE_TYPES, {}),
                "titles": cache[title].attrs.get("worksheet_series_labels", {}),
            }
        return {"owner_title": run.title, "sheets": sheets}

    def readers(self, titles, *, include_xy_sources=True):
        """The runs that read the worksheets ``titles``: their analyses, the joins that read them on the right, the
        multinomial models that predict on them, and multi-sheet XY graphs referencing them."""
        titles = set(titles)
        found = [run for run in self.runs if run.title in titles and run.source is None
                 or not titles.isdisjoint(side_titles(run.method, run.options))]
        if include_xy_sources:
            seen = {id(run) for run in found}
            for run in self.xy_source_readers(titles):
                if id(run) not in seen:
                    found.append(run)
                    seen.add(id(run))
        return found

    # -- recalculation --------------------------------------------------------------------------
    def plan_refresh(self, seeds, *, row_filter_masks=None):
        """Everything a worker needs to recalculate ``seeds`` and every analysis that reads them."""
        from analisi.missing_patterns import METHOD as MISSING_PATTERNS
        graph = self.analysis_graph()
        live = {run.uid: run for run in self.runs}
        unavailable = {run.uid for run in self.runs if run.result is None or run.calculation_error}
        selected = graph.affected([run.uid for run in seeds], unavailable=unavailable,
                                  blocked=self.sheet_metadata.get("frozen_runs", {}))
        cached = {run.uid: run.result for run in self.runs
                  if run.result is not None and not run.calculation_error and run.uid not in selected}
        frames, roots, clones, pairwise, layout_data, joins, xy_sources = {}, {}, {}, {}, {}, {}, {}
        for identifier in selected:
            run = live[identifier]
            clone = clones[identifier] = copy(run)
            clone.options, clone.style = deepcopy(run.options), deepcopy(run.style)
            pairwise[identifier] = self.pairwise_snapshot(run)
            layout_data[identifier] = self.layout_panel_data(run)
            if (side := self.join_data(run)) is not None:
                joins[identifier] = side
            if run.source is None:
                if run.title not in frames:
                    frames[run.title] = self.tables[run.title].frame(mask_excluded=True)
                root_frame = frames[run.title]
                if (run.method == MISSING_PATTERNS and row_filter_masks
                        and run.title in row_filter_masks):
                    root_frame = root_frame.copy(deep=False)
                    root_frame.attrs = {**root_frame.attrs, "row_filter_mask": row_filter_masks[run.title]}
                roots[identifier] = root_frame
            if run.method == XY_METHOD and isinstance(run.options, dict) and SERIES_SOURCES in run.options:
                xy_sources[identifier] = self.xy_sources_snapshot(run, frame_cache=frames)
        return RefreshJob(graph, selected, roots, cached, clones, pairwise, layout_data, CalculationControl(),
                          joins, xy_sources)

    @staticmethod
    def run_refresh(job):
        """Worker side: calculate without touching runs or confirmed results."""
        references = {clone.reference: identifier for identifier, clone in job.clones.items()}
        fresh = dict(job.cached)
        job.control.report(0, len(job.selected))
        # The engine calculation of the root runs needs only their worksheet (a join, which also reads its
        # right worksheet, stays here). Comparisons and downstream tables are applied in dependency order.
        prepared = precompute_analyses(
            [(identifier, job.clones[identifier].method, frame, job.clones[identifier].options)
             for identifier, frame in job.roots.items()
             if job.layout_data[identifier] is None and identifier not in job.join_data],
            cancel=job.control.cancel,
        )

        def calculate(identifier, frame):
            outcome = prepared.get(identifier)
            if outcome is not None and outcome.error is not None:
                raise outcome.error
            snapshot = job.pairwise[identifier]
            if snapshot and (source := references.get(snapshot.get("key"))) in fresh:
                snapshot = {**snapshot, "tables": fresh[source].tables}
            options = {"control": job.control, "layout_data": job.layout_data[identifier], "pairwise": snapshot}
            if identifier in job.join_data:
                options["join_data"] = job.join_data[identifier]
            if identifier in job.xy_sources:
                options["xy_sources"] = job.xy_sources[identifier]
            if outcome is not None:
                options["result"] = outcome.value
            return compute(job.clones[identifier], frame.copy(deep=True), **options)

        return evaluate_graph(job.graph, job.selected, job.roots, job.cached, calculate, cancel=job.control.cancel,
                              progress=job.control.report, on_result=lambda key, value: fresh.__setitem__(key, value))

    def apply_refresh(self, job, outcomes):
        """Publish finished outcomes. A failed recalculation keeps the previous result, marked as not current."""
        live = {run.uid: run for run in self.runs}
        errors = []
        for identifier, outcome in outcomes.items():
            run = live.get(identifier)
            if run is None:
                continue
            if outcome.error is None:
                run.result, run.calculation_error = outcome.result, None
            else:
                message = str(outcome.error)
                run.calculation_error = message
                errors.append(message)
        self.update_linked_tables()
        return errors

    def mark_pending(self, job, message):
        live = {run.uid: run for run in self.runs}
        for identifier in job.selected:
            if identifier in live and live[identifier].result is not None:
                live[identifier].calculation_error = message

    def restore_after_cancel(self, job, message):
        live = {run.uid: run for run in self.runs}
        for identifier in job.selected:
            if identifier in live:
                live[identifier].calculation_error = message if live[identifier].result is not None else None

    # -- analyses -------------------------------------------------------------------------------
    def graph_type_problem(self, run):
        """Only native graphs with an editable recipe can be converted in place."""
        if self.frozen(run):
            return qt("qt.sheet_frozen_notice")
        dataset = self.tables.get(run.title)
        if (dataset is None or stored_legacy_view(dataset) or run.method in LEGACY_GRAPH_METHODS
                or LEGACY_GRAPH_LINK in run.options or LEGACY_PREVIEW in run.options):
            return qt("qt.graph_type_read_only")
        if run.method not in (*GRAPH_TYPE_METHODS, anova_grouped_plot.METHOD) or run.slot < 0:
            return qt("qt.graph_type_requires_graph_recipe")
        return None

    def candidate(self, title, method, options, *, index=None, source=None, graph_type=False):
        """The Run a dialog asks for: a new analysis, or the edit of ``runs[index]`` keeping its identity."""
        if method == SELECT_TRANSFORM:
            options = seeded_transform_options(options)
        if index is None:
            dataset = self.tables[title]
            if source is None and len(dataset.analyses) - len(dataset.analysis_sources) >= 256:
                raise ValueError("A table supports up to 256 analyses.")
            if len(self.runs) >= MAX_ANALYSIS_NODES:
                raise ValueError(tr("chain.node_budget"))
            return Run(method, title, options, source=source)
        run = self.runs[index]
        if self.frozen(run):
            raise ValueError(qt("qt.sheet_frozen_notice"))
        options = dict(options)
        converted = graph_type and method != run.method
        if graph_type:
            problem = self.graph_type_problem(run)
            if problem:
                raise ValueError(problem)
            if method not in GRAPH_TYPE_METHODS and not (method == run.method == anova_grouped_plot.METHOD):
                raise ValueError(qt("qt.graph_type_requires_graph_recipe"))
        if method == run.method:
            for key in (LEGACY_TITLE, LEGACY_NOTES, LEGACY_GRAPH_LINK, PAIRWISE_SECTION, SAVED_REPLICATE_DISPLAY,
                        PCA_OVERLAY_APPEARANCE, PCA_SAVED_DIRECTIONS, PCA_SAVED_VIEWPORT, PCA_PARALLEL_ARCHIVE,
                        KMEANS_ARCHIVE, FIT_GRAPH_SPEC, FIT_INTERVAL_BAND, PADE_DRAWING, SURVIVAL_GRAPH, QC_REFERENCE,
                        OBSERVATION_COLUMNS, hierarchy.SCALE_AVAILABLE, hierarchy.NUMBERED_ROWS):
                if key in run.options:
                    options[key] = run.options[key]
            if anova_grouped_plot.PRIMARY in run.options:
                options.setdefault(anova_grouped_plot.PRIMARY, run.options[anova_grouped_plot.PRIMARY])
            if method == anova_grouped_plot.METHOD:
                for key in (anova_grouped_plot.SERIES, anova_grouped_plot.RESPONSE_LABEL):
                    if key in run.options:
                        options.setdefault(key, run.options[key])
            if options.get("Model") == run.options.get("Model"):
                for key in (FIXED_COEFFICIENTS, STARTING_COEFFICIENTS, STARTING_COEFFICIENTS_BY_SERIES):
                    if key in run.options and key not in options:
                        options[key] = run.options[key]
            if options.get("Group") == run.options.get("Group") and "Group order" in run.options and "Group order" not in options:
                options["Group order"] = run.options["Group order"]
            if method == XY_METHOD:
                options = retain_recipe_options(options, run.options)
                options["Series color"] = assign_colors(options.get("Y columns") or [], options.get("Series color"))
        if method != run.method and not converted and any(run.reference in layout.panels for layout in self.layouts):
            raise ValueError("Change parameters for this method or create a new analysis for the layout.")
        style = run.style
        if method == run.method == anova_grouped_plot.METHOD:
            if ((run.options.get(BAR_DIRECTION) == HORIZONTAL_BARS)
                    != (options.get(BAR_DIRECTION) == HORIZONTAL_BARS)):
                style = transpose_grouped_bar_style(style)
        if converted:
            for key in (LEGACY_TITLE, LEGACY_NOTES, PAIRWISE_SECTION):
                if key in run.options:
                    options[key] = deepcopy(run.options[key])
            # Only keep drawings in plot fractions. Data coordinates and axis formatting belong to the old type.
            previous_style = style or {}
            style = {key: deepcopy(previous_style[key]) for key in (*TRANSFERABLE, "title") if key in previous_style}
            for key in (ANNOTATIONS, SHAPES):
                records = [record for record in previous_style.get(key, ()) if record["units"] == "axes"]
                if records:
                    style[key] = deepcopy(records)
            if previous_style.get(TABLES):  # Placed on the figure and read by the analysis identity, which stays.
                style[TABLES] = deepcopy(previous_style[TABLES])
            if previous_style.get(PLOT_INSETS):
                style[PLOT_INSETS] = deepcopy(previous_style[PLOT_INSETS])
            style = style or None
        elif method == run.method == FREQUENCY:
            style = frequency_style(style, run.options, options)
        elif method == run.method == ECDF_GRAPH:
            style = ecdf_style(style, run.options, options)
        elif method == run.method == INTERACTION_PLOT:
            style = interaction_style(style, run.options, options)
        elif method == run.method == PARALLEL_COORDINATES:
            style = parallel_style(style, run.options, options)
        elif method == run.method == RAINCLOUD_PLOT:
            style = raincloud_style(style, run.options, options)
        elif method == run.method == RIDGELINE_PLOT:
            style = ridgeline_style(style, run.options, options)
        elif method == run.method == WATERFALL_PLOT:
            style = waterfall_style(style, run.options, options)
        elif method == run.method == DUMBBELL_PLOT:
            style = dumbbell_style(style, run.options, options)
        elif method == run.method == TERNARY_PLOT:
            style = ternary_style(style, run.options, options)
        elif method == run.method == MOSAIC_PLOT:
            style = mosaic_style(style, run.options, options)
        elif method == run.method == ALLUVIAL_PLOT:
            style = alluvial_style(style, run.options, options)
        elif method == run.method == SET_INTERSECTIONS:
            style = set_intersections_style(style, run.options, options)
        elif method == run.method == CALENDAR_HEAT_MAP:
            style = calendar_style(style, run.options, options)
        elif method == run.method == MARGINAL_SCATTER:
            style = marginal_scatter_style(style, run.options, options)
        elif method == run.method == "Kaplan–Meier survival":
            style = survival_style(style, run.options, options)
        elif method == run.method == GROUPED_GRAPH:
            raw = self.input_frame(run)
            placement = options.get("Placement of groups")
            graph_style = options.get("Graph style", GROUPED_BARS)
            if (SERIES_STYLE not in options and SERIES_STYLE in run.options
                    and placement not in STACKED_PLACEMENTS
                    and graph_style in GROUPED_SERIES_COMPATIBLE_STYLES):
                options[SERIES_STYLE] = deepcopy(run.options[SERIES_STYLE])
            names = grouped_series_names(raw, options)
            saved_order = options.pop(GROUPED_SERIES_ORDER, run.options.get(GROUPED_SERIES_ORDER, []))
            order = grouped_series_order({GROUPED_SERIES_ORDER: saved_order}, names)
            if order != names:
                options[GROUPED_SERIES_ORDER] = order
            spacing = options.pop(GROUPED_BAR_SPACING, run.options.get(GROUPED_BAR_SPACING))
            if graph_style == GROUPED_BARS and spacing is not None:
                options[GROUPED_BAR_SPACING] = deepcopy(spacing)
            direction = options.pop(BAR_DIRECTION, run.options.get(BAR_DIRECTION))
            if graph_style == GROUPED_BARS and direction == HORIZONTAL_BARS:
                options[BAR_DIRECTION] = direction
            baseline = options.pop(BAR_BASELINE, run.options.get(BAR_BASELINE))
            if graph_style == GROUPED_BARS and placement not in STACKED_PLACEMENTS and baseline:
                options[BAR_BASELINE] = baseline
            if ((run.options.get(BAR_DIRECTION) == HORIZONTAL_BARS)
                    != (options.get(BAR_DIRECTION) == HORIZONTAL_BARS)):
                style = transpose_grouped_bar_style(style)
            sides = options.pop(SERIES_SIDE, run.options.get(SERIES_SIDE, {}))
            right = {key: options.pop(key, run.options.get(key)) for key in RIGHT_AXIS_FIELDS}
            summary_overrides = options.pop(SERIES_SUMMARY, run.options.get(SERIES_SUMMARY, {}))
            options = prune_series_styles(options, names)
            if placement in STACKED_PLACEMENTS or graph_style != GROUPED_BARS:
                options.pop(SERIES_BOUNDARY_SPACING, None)
            else:
                record = options.pop(SERIES_BOUNDARY_SPACING, run.options.get(SERIES_BOUNDARY_SPACING, {}))
                boundary = series_boundary_spacing({SERIES_BOUNDARY_SPACING: record})
                if boundary := {name: boundary[name] for name in names if name in boundary}:
                    options[SERIES_BOUNDARY_SPACING] = boundary
            if placement in STACKED_PLACEMENTS or graph_style not in GROUPED_SERIES_COMPATIBLE_STYLES:
                options.pop(SERIES_STYLE, None)
                options.pop(SERIES_PLACEMENT, None)
                options.pop(SERIES_INTERVAL_DIRECTION, None)
            else:
                record = options.pop(SERIES_PLACEMENT, run.options.get(SERIES_PLACEMENT, {}))
                placements = series_placements({SERIES_PLACEMENT: record})
                if placements := {name: placements[name] for name in names if name in placements
                                  and (graph_style == GROUPED_BARS or placements[name] not in BAR_BLOCK_PLACEMENTS)}:
                    options[SERIES_PLACEMENT] = placements
                record = options.pop(SERIES_INTERVAL_DIRECTION, run.options.get(SERIES_INTERVAL_DIRECTION, {}))
                directions = series_interval_directions({SERIES_INTERVAL_DIRECTION: record})
                if directions := {name: directions[name] for name in names if name in directions}:
                    options[SERIES_INTERVAL_DIRECTION] = directions
                if options.get("Input", GROUPED_RAW) == GROUPED_RAW:
                    summaries = grouped_series_summaries({SERIES_SUMMARY: summary_overrides})
                    if summaries := {name: summaries[name] for name in names if name in summaries}:
                        options[SERIES_SUMMARY] = summaries
                right_names = grouped_right_series({SERIES_SIDE: sides})
                if direction != HORIZONTAL_BARS and (assigned := {name: RIGHT_SIDE for name in names if name in right_names}):
                    options[SERIES_SIDE] = assigned
                    options.update({key: value for key, value in right.items() if value is not None})
            style = grouped_style_after_parameter_change(style, options, raw)
        elif method == XY_METHOD:
            style = xy_style(style, options)
        candidate = Run(method, run.title, options, slot=run.slot, style=style, uid=run.uid, source=run.source,
                        label=run.label)
        if candidate.source is not None or self.chain_ids():
            self.analysis_graph(replacement=(index, candidate))
        return candidate

    def add_result(self, run, result, index=None, *, graph_type=False):
        """Confirm a calculated candidate. Returns its index and the analyses that read it."""
        previous = self.runs[index] if index is not None else None
        children = (self._anova_linked_plots(run) + self._time_roc_linked_plot(run)
                    + self._cox_validation_linked_plots(run) + self._multinomial_validation_linked_plots(run)
                    + self._control_chart_linked_plots(run) + self._gage_rr_linked_plots(run)
                    + self._pls_linked_plots(run) + self._ridge_linked_plot(run) + self._ridge_logit_linked_plot(run)
                    + self._elastic_net_linked_plots(run) + self._enet_logit_linked_plot(run)
                    + self._huber_linked_plot(run) + self._lda_linked_plot(run)
                    + self._process_capability_linked_plot(run)
                    + self._pcoa_linked_plots(run) + self._kmedoids_linked_plots(run, result)
                    + self._meta_cumulative_linked_plot(run)
                    + self._kmeans_linked_assignment_plot(run, result))
        hierarchy_source = None
        if run.method == "Hierarchical clustering":
            hierarchy_source = next((table for table in hierarchy.MERGE_TABLES if table in result.table_contexts), None)
            children.extend(self._hierarchy_linked_plots(run, hierarchy_source))
        primary = run.options.get(anova_grouped_plot.PRIMARY)
        regrouped = (run.method == "Multifactor ANOVA" and primary
                     and (previous is None or previous.options.get(anova_grouped_plot.PRIMARY) != primary))
        observed_graphs = []
        if regrouped:
            source = ResultSource(run.uid, anova_grouped_plot.TABLE)
            observed_graphs = [child for child in self.runs
                               if child.method == anova_grouped_plot.METHOD and child.source == source]
            if not observed_graphs:
                children.append(Run(anova_grouped_plot.METHOD, run.title, {}, source=source))
        if len(self.runs) + (index is None) + len(children) > MAX_ANALYSIS_NODES:
            raise ValueError(tr("chain.node_budget"))
        converted = graph_type and previous is not None and run.method != previous.method
        if converted:
            self._check_graph_type_result(previous, result)
        requests = {anova_diagnostics.LINKED_PLOTS, anova_comparison_plot.LINKED_PLOT, ancova_conditional.LINKED_PROFILE}
        if run.method == "Multifactor ANOVA" and not requests.isdisjoint(run.options):
            run.options = {key: value for key, value in run.options.items() if key not in requests}
        if run.method in (time_roc.METHOD, time_roc_compare.METHOD) and time_roc.LINKED_AUC in run.options:  # once
            run.options = {key: value for key, value in run.options.items() if key != time_roc.LINKED_AUC}
        if run.method == "Hierarchical clustering" and hierarchy.LINKED_GRAPHS in run.options:
            run.options = {key: value for key, value in run.options.items() if key != hierarchy.LINKED_GRAPHS}
        if run.method == cox_validation.METHOD and not set(cox_validation.LINKED).isdisjoint(run.options):  # once
            run.options = {key: value for key, value in run.options.items() if key not in cox_validation.LINKED}
        if (run.method == multinomial_validation.METHOD
                and not set(multinomial_validation.LINKED).isdisjoint(run.options)):  # once
            run.options = {key: value for key, value in run.options.items()
                           if key not in multinomial_validation.LINKED}
        if run.method == kmeans_options.SELECTION and kmeans_reports.ADD_PARTITION_GRAPH in run.options:
            run.options = {key: value for key, value in run.options.items()
                           if key != kmeans_reports.ADD_PARTITION_GRAPH}
        if run.method == control_chart.METHOD and control_chart.LINKED in run.options:  # once
            run.options = {key: value for key, value in run.options.items() if key != control_chart.LINKED}
        if run.method == gage_rr.METHOD and gage_rr.LINKED in run.options:  # once
            run.options = {key: value for key, value in run.options.items() if key != gage_rr.LINKED}
        if run.method == process_capability.METHOD and process_capability.LINKED in run.options:  # once
            run.options = {key: value for key, value in run.options.items() if key != process_capability.LINKED}
        if run.method == pls_regression.METHOD and pls_regression.LINKED in run.options:  # once
            run.options = {key: value for key, value in run.options.items() if key != pls_regression.LINKED}
        if run.method == ridge_regression.METHOD and ridge_regression.LINKED in run.options:  # once
            run.options = {key: value for key, value in run.options.items() if key != ridge_regression.LINKED}
        if run.method == ridge_logit.METHOD and ridge_logit.LINKED in run.options:  # once
            run.options = {key: value for key, value in run.options.items() if key != ridge_logit.LINKED}
        if run.method == elastic_net.METHOD and elastic_net.LINKED in run.options:  # once
            run.options = {key: value for key, value in run.options.items() if key != elastic_net.LINKED}
        if run.method == enet_logit.METHOD and enet_logit.LINKED in run.options:  # once
            run.options = {key: value for key, value in run.options.items() if key != enet_logit.LINKED}
        if run.method == huber_regression.METHOD and huber_regression.LINKED in run.options:  # once
            run.options = {key: value for key, value in run.options.items() if key != huber_regression.LINKED}
        if run.method in (lda.METHOD, qda.METHOD, rda.METHOD) and lda.LINKED in run.options:  # once
            run.options = {key: value for key, value in run.options.items() if key != lda.LINKED}
        if run.method == pcoa.METHOD and pcoa.LINKED in run.options:  # once
            run.options = {key: value for key, value in run.options.items() if key != pcoa.LINKED}
        if run.method == kmedoids.METHOD and not set(kmedoids.LINKED).isdisjoint(run.options):  # once
            run.options = {key: value for key, value in run.options.items() if key not in kmedoids.LINKED}
        if run.method == meta_cumulative_plot.META_ANALYSIS and meta_cumulative.GRAPH in run.options:  # once
            run.options = {key: value for key, value in run.options.items() if key != meta_cumulative.GRAPH}
        run.result, run.calculation_error = result, None
        dataset = self.tables[run.title]
        recipes = dataset.analyses
        dependents = []
        if index is None:
            run.slot = len(recipes)
            self.runs.append(run)
            recipes.append((run.method, run.options))
            index = len(self.runs) - 1
        else:
            if previous.uid == run.uid and not converted:
                run.shape_history = previous.shape_history  # Same graph, same drawings: keep its Undo steps.
            if previous.method == GROUPED_GRAPH and (converted or run.options != previous.options):
                self.history.forget_formats(previous.uid)
            elif converted or previous.source != run.source:
                self.history.forget_formats(previous.uid)
            self.runs[index] = run
            recipes[run.slot] = run.method, run.options
            if converted:
                dataset.analysis_ids[run.slot] = run.uid
                if run.style is None:
                    dataset.graph_styles.pop(run.slot, None)
                else:
                    dataset.graph_styles[run.slot] = run.style
            dependents = [other for other in self.runs if other is not run and (
                (other.source is not None and other.source.analysis_id == previous.uid)
                or (read_pairwise(other.options)[0] or {}).get("slot") == run.slot and other.title == run.title)]
            if (not converted and previous.uid == run.uid and previous.source == run.source
                    and not dependents and not children
                    and run.method in {kmeans_reports.PARTITION_GRAPH, HIERARCHY_GRAPH, DUMBBELL_PLOT, TERNARY_PLOT}):
                self.history.record_format(
                    run.uid,
                    "Paired dot plot" if run.method == DUMBBELL_PLOT
                    else ("Ternary plot" if run.method == TERNARY_PLOT else "Ellipses and hulls"),
                    previous.options, run.options,
                    previous.style, run.style,
                )
        for child in observed_graphs:
            if anova_grouped_plot.SERIES in child.options:
                child.options = {key: value for key, value in child.options.items() if key != anova_grouped_plot.SERIES}
                recipes[child.slot] = child.method, child.options
        if hierarchy_source is not None:
            for child in dependents:
                if (child.method == HIERARCHY_GRAPH and child.source is not None
                        and child.source.table in hierarchy.MERGE_TABLES
                        and child.source.table not in result.table_contexts):
                    child.source = ResultSource(run.uid, hierarchy_source)
        for child in children:
            child.slot = len(recipes)
            recipes.append((child.method, child.options))
            self.runs.append(child)
        dependents.extend(children)
        self.dirty = True
        self.sync_links(persist=True)
        self.update_linked_tables()
        return index, dependents

    def _anova_linked_plots(self, run):
        if run.method != "Multifactor ANOVA":
            return []
        requested = anova_diagnostics.requested_linked_plots(run.options)
        comparisons = run.options.get(anova_comparison_plot.LINKED_PLOT) is True
        profile = (run.options.get(ancova_conditional.LINKED_PROFILE) is True
                   and run.options.get(ancova_conditional.PROFILE) is True)
        if not requested and not comparisons and not profile:
            return []
        source = ResultSource(run.uid, anova_diagnostics.SHEET)
        existing = {child.options.get(anova_diagnostics.GRAPH) for child in self.runs
                    if child.method == anova_diagnostics.METHOD and child.source == source}
        children = []
        for graph in requested:
            if graph in existing:
                continue
            options = {anova_diagnostics.GRAPH: graph}
            if graph == anova_diagnostics.GRAPH_QQ:
                options.update({field: run.options[field] for field in (anova_diagnostics.QQ_SCALE, anova_diagnostics.QQ_LINE)
                                if field in run.options})
            children.append(Run(anova_diagnostics.METHOD, run.title, options, source=source))
        if comparisons:
            source = ResultSource(run.uid, anova_comparison_plot.SOURCE_TABLE)
            if not any(child.method == anova_comparison_plot.METHOD and child.source == source for child in self.runs):
                children.append(Run(anova_comparison_plot.METHOD, run.title, {}, source=source))
        if profile:
            source = ResultSource(run.uid, ancova_profile_plot.SOURCE_TABLE)
            if not any(child.method == ancova_profile_plot.METHOD and child.source == source for child in self.runs):
                children.append(Run(ancova_profile_plot.METHOD, run.title, {}, source=source))
        return children

    def _time_roc_linked_plot(self, run):
        """The AUC-over-time graph that reads the AUC summary, added once when the recipe asks for it."""
        plots = {time_roc.METHOD: time_roc_auc_plot, time_roc_compare.METHOD: time_roc_compare_plot}
        plot = plots.get(run.method)
        if plot is None or run.options.get(time_roc.LINKED_AUC) is not True:
            return []
        source = ResultSource(run.uid, plot.SOURCE_TABLE)
        if any(child.method == plot.METHOD and child.source == source for child in self.runs):
            return []
        return [Run(plot.METHOD, run.title, {}, source=source)]

    def _cox_validation_linked_plots(self, run):
        """The calibration and Brier graphs that read the validation sheets, added once each when asked for."""
        children = []
        for request in cox_validation.linked_requests(run.options):
            method = (cox_validation_plot.CALIBRATION_METHOD if request == cox_validation.CALIBRATION_GRAPH
                      else cox_validation_plot.BRIER_METHOD)
            source = ResultSource(run.uid, cox_validation_plot.SOURCE_TABLES[method])
            if not any(child.method == method and child.source == source for child in self.runs):
                children.append(Run(method, run.title, {}, source=source))
        return children

    def _multinomial_validation_linked_plots(self, run):
        """The calibration graph that reads the validation sheet of a multinomial model, added once when asked for."""
        if not multinomial_validation.linked_requests(run.options):
            return []
        method = multinomial_validation_plot.METHOD
        source = ResultSource(run.uid, multinomial_validation_plot.SOURCE_TABLE)
        if any(child.method == method and child.source == source for child in self.runs):
            return []
        return [Run(method, run.title, {}, source=source)]

    def _gage_rr_linked_plots(self, run):
        """The two graphs of the study's design that read its sheets (components and interaction, or components and
        nested measurements), added once each when the study asks."""
        if run.method != gage_rr.METHOD or not gage_rr.linked_requests(run.options):
            return []
        out = []
        nested = run.options.get(gage_rr.DESIGN_TYPE) == gage_rr.NESTED
        for method in gage_rr_plot.NESTED_METHODS if nested else gage_rr_plot.CROSSED_METHODS:
            source = ResultSource(run.uid, gage_rr_plot.SOURCE_TABLES[method])
            if not any(child.method == method and child.source == source for child in self.runs):
                out.append(Run(method, run.title, {}, source=source))
        return out

    def _pls_linked_plots(self, run):
        """The observed/predicted graph and, with cross-validation, the RMSECV graph, each added once when asked."""
        if run.method != pls_regression.METHOD or not pls_regression.linked_requests(run.options):
            return []
        methods = [pls_regression_plot.OBSERVED_METHOD]
        if run.options.get(pls_regression.CHOICE, pls_regression.DEFAULTS[pls_regression.CHOICE]) \
                == pls_regression.CROSS_VALIDATION:
            methods.append(pls_regression_plot.RMSECV_METHOD)
        out = []
        for method in methods:
            source = ResultSource(run.uid, pls_regression_plot.SOURCE_TABLES[method])
            if not any(child.method == method and child.source == source for child in self.runs):
                out.append(Run(method, run.title, {}, source=source))
        return out

    def _elastic_net_linked_plots(self, run):
        """The coefficient path and the cross-validation graph of a cross-validated elastic net, each added once when
        asked; a fixed λ has neither."""
        if (run.method != elastic_net.METHOD or not elastic_net.linked_requests(run.options)
                or run.options.get(elastic_net.CHOICE, elastic_net.DEFAULTS[elastic_net.CHOICE])
                != elastic_net.CROSS_VALIDATION):
            return []
        out = []
        for method in elastic_net_plot.METHODS:
            source = ResultSource(run.uid, elastic_net_plot.SOURCE_TABLES[method])
            if not any(child.method == method and child.source == source for child in self.runs):
                out.append(Run(method, run.title, {}, source=source))
        return out

    def _enet_logit_linked_plot(self, run):
        """The log-loss–λ graph of a cross-validated elastic net logistic regression, added once when asked."""
        if (run.method != enet_logit.METHOD or not enet_logit.linked_requests(run.options)
                or run.options.get(enet_logit.CHOICE, enet_logit.DEFAULTS[enet_logit.CHOICE])
                != enet_logit.CROSS_VALIDATION):
            return []
        source = ResultSource(run.uid, enet_logit_plot.SOURCE_TABLES[enet_logit_plot.METHOD])
        if any(child.method == enet_logit_plot.METHOD and child.source == source for child in self.runs):
            return []
        return [Run(enet_logit_plot.METHOD, run.title, {}, source=source)]

    def _huber_linked_plot(self, run):
        """The graph of the weights of a Huber robust regression, added once when asked."""
        if run.method != huber_regression.METHOD or not huber_regression.linked_requests(run.options):
            return []
        source = ResultSource(run.uid, huber_regression_plot.SOURCE_TABLES[huber_regression_plot.METHOD])
        if any(child.method == huber_regression_plot.METHOD and child.source == source for child in self.runs):
            return []
        return [Run(huber_regression_plot.METHOD, run.title, {}, source=source)]

    def _lda_linked_plot(self, run):
        """Add the requested score, region or loss graph once per discriminant analysis."""
        if run.method not in (lda.METHOD, qda.METHOD, rda.METHOD) or not lda.linked_requests(run.options):
            return []
        if run.method == rda.METHOD and not rda.linked_requests(run.options):
            return []
        if run.method == qda.METHOD and len(run.options.get(lda.PREDICTORS, [])) != 2:
            return []
        plot = {qda.METHOD: qda_plot, rda.METHOD: rda_plot}.get(run.method, lda_plot)
        source = ResultSource(run.uid, plot.SOURCE_TABLES[plot.METHOD])
        if any(child.method == plot.METHOD and child.source == source for child in self.runs):
            return []
        return [Run(plot.METHOD, run.title, {}, source=source)]

    def _ridge_logit_linked_plot(self, run):
        """The log-loss–λ graph of a cross-validated binary ridge logistic regression, added once when asked."""
        if (run.method != ridge_logit.METHOD or not ridge_logit.linked_requests(run.options)
                or run.options.get(ridge_logit.CHOICE, ridge_logit.DEFAULTS[ridge_logit.CHOICE])
                != ridge_logit.CROSS_VALIDATION):
            return []
        source = ResultSource(run.uid, ridge_logit_plot.SOURCE_TABLES[ridge_logit_plot.METHOD])
        if any(child.method == ridge_logit_plot.METHOD and child.source == source for child in self.runs):
            return []
        return [Run(ridge_logit_plot.METHOD, run.title, {}, source=source)]

    def _ridge_linked_plot(self, run):
        """The RMSE–λ graph of a cross-validated ridge regression, added once when asked."""
        if (run.method != ridge_regression.METHOD or not ridge_regression.linked_requests(run.options)
                or run.options.get(ridge_regression.CHOICE, ridge_regression.DEFAULTS[ridge_regression.CHOICE])
                != ridge_regression.CROSS_VALIDATION):
            return []
        source = ResultSource(run.uid, ridge_regression_plot.SOURCE_TABLES[ridge_regression_plot.METHOD])
        if any(child.method == ridge_regression_plot.METHOD and child.source == source for child in self.runs):
            return []
        return [Run(ridge_regression_plot.METHOD, run.title, {}, source=source)]

    def _process_capability_linked_plot(self, run):
        """The histogram that reads the histogram sheet, added once when the analysis asks (its Histogram box)."""
        if run.method != process_capability.METHOD or not process_capability.linked_requests(run.options):
            return []
        method = process_capability_plot.METHOD
        source = ResultSource(run.uid, process_capability_plot.SOURCE_TABLE)
        if any(child.method == method and child.source == source for child in self.runs):
            return []
        return [Run(method, run.title, {}, source=source)]

    def _control_chart_linked_plots(self, run):
        """The values and dispersion charts that read the points sheet, added once each when a new analysis asks."""
        if run.method != control_chart.METHOD or not control_chart.linked_requests(run.options):
            return []
        source = ResultSource(run.uid, control_chart_plot.SOURCE_TABLE)
        return [Run(method, run.title, {}, source=source) for method in control_chart_plot.METHODS
                if not any(child.method == method and child.source == source for child in self.runs)]

    def _kmeans_linked_assignment_plot(self, run, result):
        if run.method != kmeans_options.SELECTION or run.options.get(kmeans_reports.ADD_PARTITION_GRAPH) is not True:
            return []
        source = ResultSource(run.uid, kmeans_reports.ASSIGNMENTS_TABLE)
        if any(child.method == kmeans_reports.PARTITION_GRAPH and child.source == source for child in self.runs):
            return []
        assignments = result.table_contexts.get(source.table)
        if not isinstance(assignments, kmeans_reports.AssignmentPlotData):
            return []
        return [Run(kmeans_reports.PARTITION_GRAPH, run.title, assignments.default_options(), source=source)]

    def _pcoa_linked_plots(self, run):
        """The ordination graph, and with the dispersion test the distances graph, added once each when asked."""
        if run.method != pcoa.METHOD or not pcoa.linked_requests(run.options):
            return []
        methods = [pcoa_plot.ORDINATION_METHOD] + ([pcoa_plot.DISPERSION_METHOD] if run.options.get(pcoa.TEST) else [])
        plots = []
        for method in methods:
            source = ResultSource(run.uid, pcoa_plot.SOURCES[method])
            if not any(child.method == method and child.source == source for child in self.runs):
                plots.append(Run(method, run.title, dict(pcoa_plot.GRAPH_OPTIONS[method]), source=source))
        return plots

    def _meta_cumulative_linked_plot(self, run):
        """The cumulative forest plot that reads the Cumulative sheet, added once when the recipe asks for it."""
        if run.method != meta_cumulative_plot.META_ANALYSIS or not meta_cumulative.linked_requests(run.options):
            return []
        source = ResultSource(run.uid, meta_cumulative_plot.SOURCE_TABLE)
        if any(child.method == meta_cumulative_plot.METHOD and child.source == source for child in self.runs):
            return []
        return [Run(meta_cumulative_plot.METHOD, run.title, {}, source=source)]

    def _kmedoids_linked_plots(self, run, result):
        """The assignment and the silhouette graphs asked by the dialog, added once each (only those missing)."""
        if run.method != kmedoids.METHOD:
            return []
        plots = []
        for method, asked in zip(kmedoids_plot.METHODS, kmedoids.linked_requests(run.options)):
            source = ResultSource(run.uid, kmedoids_plot.SOURCES[method])
            if not asked or any(child.method == method and child.source == source for child in self.runs):
                continue
            options = dict(kmedoids_plot.GRAPH_OPTIONS[method])
            if method == kmedoids_plot.ASSIGNMENT_METHOD:
                frame = result.tables.get(source.table) if result is not None else None
                options.update(kmedoids_plot.graph_defaults(frame))
                names = kmedoids_plot.variables(frame)
                for key, name in ((kmedoids_plot.X, kmedoids.GRAPH_X), (kmedoids_plot.Y, kmedoids.GRAPH_Y)):
                    if run.options.get(name) in names:
                        options[key] = run.options[name]
                if options.get(kmedoids_plot.X) == options.get(kmedoids_plot.Y):
                    options.update(kmedoids_plot.graph_defaults(frame))
            plots.append(Run(method, run.title, options, source=source))
        return plots

    def _hierarchy_linked_plots(self, run, table):
        requested = hierarchy.requested_graphs(run.options)
        if table is None or not requested:
            return []
        source = ResultSource(run.uid, table)
        existing = {child.options.get("Graph output") for child in self.runs if child.method == HIERARCHY_GRAPH
                    and child.source is not None and child.source.analysis_id == run.uid
                    and child.options.get(hierarchy.TREE_AXIS, hierarchy.ALL_TREES) == hierarchy.ALL_TREES}
        style = {name: run.options[name] for name in hierarchy.HIERARCHICAL_TABS["Graph"]
                 if name != "Graph output" and name in run.options}
        return [Run(HIERARCHY_GRAPH, run.title, {**style, "Graph output": graph}, source=source)
                for graph in requested if graph not in existing]

    def _check_graph_type_result(self, previous, result):
        """Keep the original graph until the new figure and any linked result tables are usable."""
        if result.figure is None:
            raise ValueError(qt("qt.graph_type_missing_figure"))
        tables = {run.source.table for run in self.runs
                  if run.source is not None and run.source.analysis_id == previous.uid}
        for table in sorted(tables):
            message = qt("qt.graph_type_linked_result", name=table)
            try:
                columns = result_frame(result, table).columns
                before = result_frame(previous.result, table).columns if previous.result is not None else ()
            except ValueError as error:
                raise ValueError(message) from error
            if not set(before).issubset(columns):
                raise ValueError(message)

    # -- layouts --------------------------------------------------------------------------------------
    def layout_candidates(self, current=None):
        return [run for index, run in enumerate(self.runs)
                if (not self.sheet_state(("graph", index)).get("hidden")
                    and run.result is not None and run.result.figure is not None)
                or (current is not None and run.reference in current.panels)]

    def imported_layout_candidates(self):
        return [run for index, run in enumerate(self.runs)
                if run_view(run.method) != "saved-layout" and run.slot >= 0
                and not self.sheet_state(("graph", index)).get("hidden") and not run.calculation_error
                and (ZIP_SPARSE_XY in run.options or (run.result is not None and run.result.figure is not None))]

    def put_imported_layout_panel(self, run, slot, graph, figure, *, picture=False, occupied=False):
        """Assign or clear a positioned panel, recording one undo step after a successful render."""
        index = next((i for i, item in enumerate(self.runs) if item is run), None)
        if index is None or self.sheet_locked(("saved-layout", index)) or run.method != SAVED_BINARY_LAYOUT:
            return False
        options = deepcopy(run.options)
        if ZIP_LAYOUT not in options:
            return False
        layout = options[ZIP_LAYOUT]
        panels, empty = layout["panels"], layout.setdefault("placeholders", [])
        slots = panels if occupied else empty
        if type(slot) is not int or not 0 <= slot < len(slots):
            return False
        arrangement = positioned_arrangement(layout)
        panel_count = len(panels)
        panel_index = slot if occupied else panel_count + slot
        members, = arrangement.objects((panel_index,))
        if not set(members).isdisjoint(arrangement.locked):
            return False
        order = list(range(positioned_object_count(layout)))
        if graph is None:
            if not occupied:
                return False
        elif figure is None or not any(item is graph for item in self.imported_layout_candidates()):
            return False
        bounds = slots[slot].get("slot_bounds", slots[slot]["bounds"])
        key = str(slot + 1 if occupied else len(panels) + 1)
        graph_link = None
        data = self.layout_panel_data(run) or {}
        links = options.get(LEGACY_PANEL_DATA, {})
        if occupied:
            companions = [panel for i, panel in enumerate(panels)
                          if i != slot and panel.get("binding_panel") == key]
            if companions:
                if key not in data or key not in links:
                    raise ValueError(ui("The binding observations worksheet is missing."))
                alias = "binding:" + links[key]
                links[alias], data[alias] = links[key], data[key]
                for companion in companions:
                    companion["binding_panel"] = alias
            links.pop(key, None)
            data.pop(key, None)
        if graph is None:
            panels.pop(slot)
            empty.append({"bounds": bounds})
            order.insert(len(panels) + len(empty) - 1, order.pop(panel_index))
            moved = {str(i + 1): str(i) for i in range(slot + 1, len(panels) + 1)}
            links = {moved.get(k, k): value for k, value in links.items()}
            data = {moved.get(k, k): value for k, value in data.items()}
            for panel in panels:
                binding = panel.get("binding_panel")
                if binding in moved:
                    panel["binding_panel"] = moved[binding]
        else:
            title, size = graph.name[:160], figure.get_size_inches()
            if picture:
                from analisi.layout_picture import capture_picture

                panel = fitted_panel(bounds, title, size, picture=capture_picture(figure))
            else:
                style = graph.options.get(ZIP_SPARSE_XY)
                if graph.method != SAVED_XY or not isinstance(style, dict):
                    raise ValueError(qt("qt.imported_layout_picture_only"))
                graph_link = graph.options.get(LEGACY_GRAPH_LINK) or uuid4().hex
                if any(item is not graph and item.options.get(LEGACY_GRAPH_LINK) == graph_link for item in self.runs):
                    raise ValueError(qt("qt.imported_layout_graph_ambiguous"))
                panel = fitted_panel(bounds, title, size, style=deepcopy(style))
                links[key], data[key] = graph_link, (self.input_frame(graph), style)
            panel["slot_bounds"] = bounds
            if occupied:
                panels[slot] = panel
            else:
                empty.pop(slot)
                panels.append(panel)
                order.insert(panel_count, order.pop(panel_index))
        set_positioned_arrangement(layout, arrangement.remap(order))
        needed = {panel.get("binding_panel") for panel in panels}
        for key in tuple(links):
            if key.startswith("binding:") and key not in needed:
                del links[key]
                data.pop(key, None)
        if links:
            options[LEGACY_PANEL_DATA] = links
        else:
            options.pop(LEGACY_PANEL_DATA, None)
        if options == run.options:
            return False
        candidate = replace(run, options=options)
        result = compute(candidate, self.input_frame(candidate), layout_data=data)
        self.history.record_format(run.uid, "Place graph on layout", run.options, options, run.style, run.style)
        if graph_link is not None:
            graph.options = {**graph.options, LEGACY_GRAPH_LINK: graph_link}
            self.tables[graph.title].analyses[graph.slot] = (graph.method, graph.options)
        self._set_positioned_layout(run, options, result)
        return True

    def _set_positioned_layout(self, run, options, result):
        run.options, run.result, run.calculation_error = options, result, None
        self.tables[run.title].analyses[run.slot] = (run.method, options)
        self.dirty = True

    def position_imported_layout_panels(self, run, rectangles):
        """Store page rectangles in inches, leaving the graph and worksheet references intact."""
        index = next((i for i, item in enumerate(self.runs) if item is run), None)
        if (index is None or run.method != SAVED_BINARY_LAYOUT or ZIP_LAYOUT not in run.options
                or self.sheet_locked(("saved-layout", index)) or not rectangles):
            return False
        options = deepcopy(run.options)
        layout = options[ZIP_LAYOUT]
        units = layout["units_per_inch"]
        bounds = {target: [round(float(coordinate * units), 9) for coordinate in rect]
                  for target, rect in rectangles.items()}
        position_panels(layout, bounds)
        arrangement = positioned_arrangement(layout)
        touched = {index for index, key in enumerate(positioned_objects(layout)) if key in rectangles}
        if not touched.isdisjoint(arrangement.locked) or any(
            not touched.issuperset(group) for group in arrangement.objects(touched)
        ):
            return False
        if options == run.options:
            return False
        candidate = replace(run, options=options)
        result = compute(candidate, self.input_frame(candidate), layout_data=self.layout_panel_data(run))
        self.history.record_format(run.uid, "Change panel size and position", run.options, options, run.style, run.style)
        self._set_positioned_layout(run, options, result)
        return True

    def add_imported_layout_text(self, run, value, *, note_styles, font, size, align):
        index = next((i for i, item in enumerate(self.runs) if item is run), None)
        if (index is None or run.method != SAVED_BINARY_LAYOUT or ZIP_LAYOUT not in run.options
                or self.sheet_locked(("saved-layout", index))):
            return False
        options = deepcopy(run.options)
        layout = options[ZIP_LAYOUT]
        if not can_duplicate_positioned_panels(layout, 1):
            return False
        note = {"font": font, "size": size, "color": "#000000"}
        if align != "left":
            note["align"] = align
        set_layout_note_text(note, value, note_styles)
        if not append_centered_layout_text(layout, note):
            raise ValueError(qt("qt.layout_note_too_large"))
        self._commit_layout_note_change(run, options, "Insert layout note")
        return True

    def remove_imported_layout_text(self, run, text_index):
        index = next((i for i, item in enumerate(self.runs) if item is run), None)
        if (index is None or run.method != SAVED_BINARY_LAYOUT or ZIP_LAYOUT not in run.options
                or self.sheet_locked(("saved-layout", index))):
            return False
        options = deepcopy(run.options)
        layout = options[ZIP_LAYOUT]
        texts = layout.get("texts", [])
        if type(text_index) is not int or not 0 <= text_index < len(texts):
            return False
        count = positioned_object_count(layout)
        scene_index = count - len(texts) + text_index
        arrangement = positioned_arrangement(layout)
        if scene_index in arrangement.locked or any(scene_index in group for group in arrangement.groups):
            return False
        texts.pop(text_index)
        if not texts:
            layout.pop("texts", None)
        set_positioned_arrangement(layout, arrangement.remap([i for i in range(count) if i != scene_index]))
        self._commit_layout_note_change(run, options, "Remove layout note")
        return True

    def _commit_layout_note_change(self, run, options, label):
        candidate = replace(run, options=options)
        result = compute(candidate, self.input_frame(candidate), layout_data=self.layout_panel_data(run))
        self.history.record_format(run.uid, label, run.options, options, run.style, run.style)
        self._set_positioned_layout(run, options, result)

    def edit_imported_layout_text(self, run, text_index, value, *, note_styles=None, font=None, size=None,
                                  align=None):
        index = next((i for i, item in enumerate(self.runs) if item is run), None)
        if (index is None or run.method != SAVED_BINARY_LAYOUT or ZIP_LAYOUT not in run.options
                or self.sheet_locked(("saved-layout", index))):
            return False
        options = deepcopy(run.options)
        layout = options[ZIP_LAYOUT]
        texts = layout.get("texts", [])
        if type(text_index) is not int or not 0 <= text_index < len(texts):
            return False
        arrangement = positioned_arrangement(layout)
        scene_index = positioned_object_count(layout) - len(texts) + text_index
        members, = arrangement.objects((scene_index,))
        if not set(members).isdisjoint(arrangement.locked):
            return False
        note = texts[text_index]
        if note_styles is not None:
            set_layout_note_text(note, value, note_styles)
        elif "note_styles" not in note:
            note["text"] = value
        if font is not None and font != note.get("font", "Arial"):
            note["font"] = font
        if size is not None:
            note["size"] = size
        if align == "left":
            note.pop("align", None)
        elif align is not None:
            note["align"] = align
        if options == run.options:
            return False
        candidate = replace(run, options=options)
        result = compute(candidate, self.input_frame(candidate), layout_data=self.layout_panel_data(run))
        moved = fit_edited_layout_text(layout, text_index, result.figure)
        if moved is None:
            raise ValueError(qt("qt.layout_note_too_large"))
        if moved:
            result = compute(candidate, self.input_frame(candidate), layout_data=self.layout_panel_data(run))
        self.history.record_format(run.uid, "Edit layout text", run.options, options, run.style, run.style)
        self._set_positioned_layout(run, options, result)
        return True

    def arrange_imported_layout_panels(self, run, selected, command):
        stacking = command in {"front", "back", "forward", "backward"}
        index = next((i for i, item in enumerate(self.runs) if item is run), None)
        if (index is None or run.method != SAVED_BINARY_LAYOUT or ZIP_LAYOUT not in run.options
                or self.sheet_locked(("saved-layout", index)) or not selected
                or (not stacking and command not in {"group", "ungroup", "lock", "unlock"})):
            return False
        options = deepcopy(run.options)
        layout = options[ZIP_LAYOUT]
        count = positioned_object_count(layout)
        if any(type(i) is not int or not 0 <= i < count for i in selected):
            return False
        arrangement = positioned_arrangement(layout)
        objects = arrangement.objects(selected)
        if command in {"group", "ungroup"} and any(
            not set(member).isdisjoint(arrangement.locked) for member in objects
        ):
            return False
        if command == "group" and len(objects) < 2:
            return False
        if command in {"front", "back"}:
            picked = (index for members in objects for index in members)
            updated = layered(arrangement, picked, count, front=command == "front")
        elif command in {"forward", "backward"}:
            picked = (index for members in objects for index in members)
            updated = step_layered(arrangement, picked, count, forward=command == "forward")
            if updated is None:
                return False
        else:
            updated = change_objects(arrangement, objects, command, count)
        if updated == arrangement:
            return False
        set_positioned_arrangement(layout, updated)
        result = run.result
        if updated.layers != arrangement.layers:
            candidate = replace(run, options=options)
            result = compute(candidate, self.input_frame(candidate), layout_data=self.layout_panel_data(run))
        self.history.record_format(run.uid, "Arrange layout panels", run.options, options, run.style, run.style)
        self._set_positioned_layout(run, options, result)
        return True

    def duplicate_imported_layout_panels(self, run, selected):
        index = next((i for i, item in enumerate(self.runs) if item is run), None)
        if (index is None or run.method != SAVED_BINARY_LAYOUT or ZIP_LAYOUT not in run.options
                or self.sheet_locked(("saved-layout", index)) or not selected):
            return ()
        options = deepcopy(run.options)
        layout = options[ZIP_LAYOUT]
        filled_count = len(layout["panels"])
        copies = duplicate_positioned_panels(layout, selected)
        links = options.get(LEGACY_PANEL_DATA, {})
        for original, copy in copies.items():
            key = str(original + 1)
            if original < filled_count and key in links:
                links[str(copy + 1)] = links[key]
        candidate = replace(run, options=options)
        result = compute(candidate, self.input_frame(candidate), layout_data=self.layout_panel_data(candidate))
        self.history.record_format(run.uid, "Duplicate layout panels", run.options, options, run.style, run.style)
        self._set_positioned_layout(run, options, result)
        return tuple(copies.values())

    def put_layout(self, layout, key=None, *, family=None):
        if key is None:
            if len(self.layouts) >= 128:
                raise ValueError(ui("A project supports up to 128 layouts."))
            self.layouts.append(layout)
            key = len(self.layouts) - 1
        else:
            current = self.layouts[key]
            if current == layout:
                return key
            if family is not None:
                bundle, runs = family
                self.apply_family(bundle, prepared=runs)
            self.history.record_layout(key, current, layout, family=family)
            self.layouts[key] = layout
        self.dirty = True
        return key

    # -- export ---------------------------------------------------------------------------------------
    def imported_vector_format(self, run):
        """The available vector export format for a recovered drawing."""
        preview = run.options.get(LEGACY_PREVIEW)
        fmt = preview.get("format") if isinstance(preview, dict) else None
        if run.method in {SAVED_BINARY_GRAPH, SAVED_BINARY_LAYOUT} and fmt in ("emf", "pdf"):
            return fmt
        dataset = self.tables.get(run.title)
        style = run.options.get(LEGACY_GRAPH_STYLE)
        if (run.method == SAVED_EDITABLE_GRAPH and fmt == "emf" and dataset is not None
                and isinstance(style, dict)
                and (dataset.table_format in {EDITABLE_LEGACY_EMF, EDITABLE_LEGACY_COLUMNS} or LIMIT_SOURCE in style)):
            return fmt
        return None

    def export_imported_vector(self, run, path, *, current_layout=False):
        from analisi.legacy_binary_graphs import export_binary_graph
        from analisi.legacy_layout_edit import edit_panel_artwork, export_edited_layout

        options = run.options
        preview = options[LEGACY_PREVIEW]
        if current_layout:
            export_edited_layout(path, preview, options.get(LEGACY_EDITABLE_PANELS),
                                 options.get(LEGACY_PANEL_EDITS), self.layout_panel_data(run))
            return
        if run.method == SAVED_EDITABLE_GRAPH:
            frame = self.tables[run.title].frame(mask_excluded=True)
            preview = edit_panel_artwork(frame, options[LEGACY_GRAPH_STYLE], preview)
        export_binary_graph(path, preview, layout=run.method == SAVED_BINARY_LAYOUT)

    def set_linked_graph_views(self, views):
        used = {link for layout in self.layouts for _, link in layout.graph_links}
        changed = False
        for link, view in views.items():
            if link in used and view != self.linked_graph_views.get(link):
                self.linked_graph_views.pop(link, None)
                self.linked_graph_views[link] = view
                changed = True
        while len(self.linked_graph_views) > 24:
            self.linked_graph_views.pop(next(iter(self.linked_graph_views)))
        return changed

    def _layouts_for_save(self):
        from analisi.layout_picture import capture_picture

        pictures = {}
        layouts = []
        for layout in self.layouts:
            if not layout.graph_links:
                layouts.append(layout)
                continue
            links = dict(layout.graph_links)
            records = []
            for slot, *picture in layout.arrangement.pictures:
                link = links.get(slot)
                view = self.linked_graph_views.get(link)
                if view is not None and view.figure is not None:
                    clear = slot in layout.arrangement.clear_backgrounds
                    key = (link, clear)
                    if key not in pictures:
                        pictures[key] = capture_picture(view.figure, clear_background=clear)
                    picture = pictures[key]
                records.append((slot, *picture))
            layouts.append(replace(layout, arrangement=replace(layout.arrangement, pictures=tuple(records))))
        return layouts

    def layout_link_issues(self, layout):
        problems = []
        for slot, link in layout.graph_links:
            view = self.linked_graph_views.get(link)
            message = view.error if view is not None else qt("qt.layout_link_checking")
            if message:
                problems.append(qt("qt.layout_link_status", panel=chr(ord("A") + slot),
                                   file=Path(link.path).name, error=message))
        return problems

    @staticmethod
    def layout_panel_refs(layout):
        return tuple(layout.graph_link(i) if ref is None else ref for i, ref in enumerate(layout.panels))

    def layout_legend_info(self, layout, figures=None):
        from analisi.layout_legend import legend_reserve_inches, measure_common_legend, resolve_common_legend

        if layout.legend is None:
            resolved = resolve_common_legend(None, (), ())
            return resolved, measure_common_legend(resolved), (0.0, 0.0)
        figs = self.layout_figures(layout) if figures is None else figures
        if figs is None:
            resolved = resolve_common_legend(layout.legend, self.layout_panel_refs(layout), ())
            return resolved, measure_common_legend(resolved), (0.0, 0.0)
        resolved = resolve_common_legend(layout.legend, self.layout_panel_refs(layout), figs)
        plan = measure_common_legend(resolved)
        return resolved, plan, legend_reserve_inches(resolved, plan)

    def layout_figures(self, layout):
        """One figure per panel, including empty slots. None for the page means a graph is still missing."""
        by_reference = {run.reference: run for run in self.runs}
        links = dict(layout.graph_links)
        figures = []
        for index, reference in enumerate(layout.panels):
            if reference is None:
                view = self.linked_graph_views.get(links.get(index))
                if view is not None and view.figure is not None:
                    figures.append(view.figure)
                elif (picture := layout.arrangement.picture(index)) is None:
                    figures.append(EMPTY_PANEL)
                else:
                    from analisi.layout_picture import picture_figure
                    figures.append(picture_figure(picture, transparent=index in layout.arrangement.clear_backgrounds))
            else:
                run = by_reference.get(reference)
                if run is None or run.result is None or run.result.figure is None:
                    return None
                figures.append(run.result.figure)
        return tuple(figures)

    def layout_panel_figures(self, layout):
        figures = self.layout_figures(layout)
        if figures is None:
            raise ValueError(ui("Recalculate the layout panels before exporting the layout."))
        if any(run.calculation_error for run in self.layout_runs(layout)):
            raise ValueError(tr("reference.stale_export"))
        if problems := self.layout_link_issues(layout):
            raise ValueError(problems[0])
        return figures

    def layout_pdf_page(self, layout):
        from analisi.layout_pdf import PdfLayoutPage
        return PdfLayoutPage(layout.name, layout.columns, self.layout_panel_figures(layout), layout.paper,
                             layout.background, layout.panel_size, layout.axis_alignment,
                             self.layout_table_specs(layout), layout.arrangement,
                             legend=layout.legend, panel_refs=self.layout_panel_refs(layout))

    def export_layout(self, layout, path, settings=None):
        """PDF and SVG keep the panels vector; PNG and TIFF render the page (300 dpi unless ``settings`` say).

        ``settings`` come from Export with options; without them the format follows the file suffix.
        """
        from analisi.figure_export import export_figure, export_pdf_bundle
        from analisi.layout_geometry import WHITE
        if settings is None:
            suffix = Path(path).suffix.lower()
            fmt = {".pdf": "pdf", ".svg": "svg", ".tif": "tiff", ".tiff": "tiff"}.get(suffix, "png")
            settings = {"format": fmt} if fmt in {"pdf", "svg"} else {"format": fmt, "dpi": 300}
        fmt = settings["format"]
        if fmt == "pdf":
            export_pdf_bundle([self.layout_pdf_page(layout)], path, settings)
        elif fmt == "svg":
            from analisi.layout_svg import export_layout_svg
            export_layout_svg(layout.name, layout.columns, self.layout_panel_figures(layout), path, settings,
                              paper=layout.paper, background=layout.background, panel_size=layout.panel_size,
                              axis_alignment=layout.axis_alignment, tables=self.layout_table_specs(layout),
                              arrangement=layout.arrangement, legend=layout.legend,
                              panel_refs=self.layout_panel_refs(layout))
        else:
            background = WHITE if settings.get("transparent") else layout.background
            figure = compose_layout(layout.name, layout.columns, self.layout_panel_figures(layout),
                                    paper=layout.paper, background=background, panel_size=layout.panel_size,
                                    axis_alignment=layout.axis_alignment, tables=self.layout_table_specs(layout),
                                    arrangement=layout.arrangement, legend=layout.legend,
                                    panel_refs=self.layout_panel_refs(layout))
            export_figure(figure, path, settings)

    def export_pdf_pages(self, refs, path, settings, names):
        from analisi.figure_export import export_pdf_bundle
        pages = [self.runs[key].result.figure if kind == "graph" else self.layout_pdf_page(self.layouts[key])
                 for kind, key in refs]
        export_pdf_bundle(pages, path, settings, names)
        return len(pages)

    # -- graph format -----------------------------------------------------------------------------
    def graph_format_problem(self, run):
        """Why this graph cannot be formatted, or None (as in the classic window)."""
        if self.frozen(run):
            return qt("qt.sheet_frozen_notice")
        if run.method == SAVED_BINARY_GRAPH:
            return ui("Use Open editable graph when available, or export the original drawing in its saved "
                      "vector format.")
        if run.method == SAVED_EDITABLE_GRAPH and (
                self.tables[run.title].table_format in EDITABLE_LEGACY_FIXED_VALUES or LEGACY_PREVIEW in run.options):
            return ui("Use Edit graph data to change values in the recovered drawing.")
        if run.result is None or run.result.figure is None or not run.result.figure.axes:
            return ui("Calculate the graph first.")
        return None

    def format_inputs(self, run):
        """The style the dialog starts from and, for a native XY graph, its data and recipe."""
        style = deepcopy(run.style or {})
        xy = None
        if run.method == XY_METHOD:
            axis = dict(style.get("axis") or {})
            y_axis = dict(axis.get("y") or {})
            if "Y minimum" in run.options and "min" not in y_axis:
                y_axis["min"], y_axis["max"] = run.options["Y minimum"], run.options["Y maximum"]
                axis["y"] = y_axis
                style["axis"] = axis
            xy = {
                "frame": self.tables[run.title].frame(mask_excluded=True),
                "options": dict(run.options),
                "owner": run.title,
                "sources": self.xy_sources_snapshot(run, include_all_sheets=True),
            }
        return style, xy

    def grouped_format_inputs(self, run):
        """Grouped worksheet data and recipe when formatting a grouped graph, else None."""
        if run.method != GROUPED_GRAPH:
            return None
        return {"frame": self.input_frame(run), "options": deepcopy(run.options)}

    @staticmethod
    def _imported_error_style_key(run):
        if run.method != SAVED_XY:
            return None
        if XML_ERROR_BARS in run.options:
            return XML_ERROR_BARS
        zip_style = run.options.get(ZIP_SPARSE_XY)
        if isinstance(zip_style, dict) and zip_style.get("replicate_intervals") is True:
            return ZIP_SPARSE_XY
        return None

    def imported_error_format_inputs(self, run):
        key = self._imported_error_style_key(run)
        if key is not None:
            return {"frame": self.input_frame(run), "options": deepcopy(run.options), "style_key": key}
        return None

    def _imported_error_layouts(self, graph):
        link = graph.options.get(LEGACY_GRAPH_LINK)
        if self._imported_error_style_key(graph) != ZIP_SPARSE_XY or not isinstance(link, str):
            return []
        layouts = []
        for run in self.runs:
            panels = run.options.get(LEGACY_PANEL_DATA)
            if (run.method == SAVED_BINARY_LAYOUT and isinstance(panels, dict) and link in panels.values()
                    and any(source is graph for source in self.layout_panel_graphs(run).values())):
                layouts.append(run)
        return layouts

    def record_shapes(self, run, style):
        """One step of the graph's drawing history when ``style`` changes its shapes."""
        before_pos = run.shape_history.position
        before_len = len(run.shape_history.changes)
        run.shape_history.record((run.style or {}).get(SHAPES, []), (style or {}).get(SHAPES, []))
        if run.shape_history.position != before_pos or len(run.shape_history.changes) != before_len:
            seqs = getattr(run.shape_history, "_trama_seqs", None)
            if seqs is None:
                seqs = run.shape_history._trama_seqs = [0] * max(0, len(run.shape_history.changes) - 1)
            del seqs[before_pos:]
            seqs.append(self.history.next_seq())
            if len(seqs) > len(run.shape_history.changes):
                del seqs[:-len(run.shape_history.changes)]

    def commit_style(self, run, style, *, record_shapes=True, record_history=False):
        """Store a style already drawn on the figure (the Inspector and the canvas tools preview it first)."""
        before_style = deepcopy(run.style)
        bubble_changed = (before_style or {}).get("bubble") != (style or {}).get("bubble")
        insets_changed = (before_style or {}).get(PLOT_INSETS) != (style or {}).get(PLOT_INSETS)
        band_changed = xy_band_style_changed(before_style, style)
        if record_shapes and not (record_history or bubble_changed or insets_changed or band_changed):
            self.record_shapes(run, style)
        run.style = style
        run.result.style_warning = graph_warning(run.result.figure, style)
        self.tables[run.title].graph_styles[run.slot] = style
        sync_letters_table(run.result)
        from analisi.bubble_style import sync_bubble_tables
        sync_bubble_tables(run.result)
        if record_history or band_changed:
            self.history.record_format(run.uid, "Format graph", None, None, before_style, style)
        elif bubble_changed:
            self.history.record_style_batch(tr("bubble.style.title"), {run.uid: before_style}, {run.uid: style})
            self.update_linked_tables()
            self.sync_links(persist=True)
        elif insets_changed:
            self.history.record_style_batch(tr("plot_insets.title"), {run.uid: before_style}, {run.uid: deepcopy(style)})
        self.dirty = True

    def _restyle(self, run, style):
        """Draw ``run``'s graph with ``style``. XY traces per replicate are drawn again when an axis scale changes:
        a log axis moves the breaks, the segments of the Replicate values sheet and the points that can be found."""
        if run.method == replicate_traces.METHOD and run.result is not None and run.result.figure is not None \
                and replicate_traces.scales_differ(run.result.figure, **replicate_scales(style)):
            candidate = copy(run)
            candidate.style = style
            run.result = compute(candidate, self.input_frame(run))
        else:
            apply_style(run.result.figure, style)

    def _apply_style_updates(self, targets, styles_by_uid):
        """Validate every target figure first, then redraw all of them with full rollback on error."""
        for uid, run in targets:
            problem = self.graph_format_problem(run)
            if problem:
                raise ValueError(problem)
            candidate = {} if styles_by_uid[uid] is None else styles_by_uid[uid]
            validate_graph_style(run.result.figure.axes[0], candidate)
        applied = []
        try:
            for uid, run in targets:
                previous = deepcopy(run.style)
                target = styles_by_uid[uid]
                applied.append((run, previous))
                self._restyle(run, deepcopy(target or {}))
        except Exception:
            for prev_run, prev_style in reversed(applied):
                try:
                    self._restyle(prev_run, deepcopy(prev_style or {}))
                except Exception:
                    pass
            raise
        for uid, run in targets:
            target = deepcopy(styles_by_uid[uid])
            run.style = target
            run.result.style_warning = graph_warning(run.result.figure, target)
            if target is None:
                self.tables[run.title].graph_styles.pop(run.slot, None)
            else:
                self.tables[run.title].graph_styles[run.slot] = target
            sync_letters_table(run.result)
            from analisi.bubble_style import sync_bubble_tables
            sync_bubble_tables(run.result)
        self.update_linked_tables()
        self.sync_links(persist=True)

    def commit_style_batch(self, selected_uids, preset, *, expected=None, label="Apply figure style to graphs"):
        """Apply ``preset`` atomically to ``selected_uids`` as one undoable project transaction.

        Zero effective changes leave the project clean with no new history entry. If any target
        changed, fails validation or fails while drawing, all confirmed styles stay untouched.
        """
        by_uid = {run.uid: run for run in self.runs}
        ids = list(selected_uids)
        styles_by_id = {}
        seen = set()
        for uid in ids:
            if uid in seen:
                raise ValueError("A graph was selected more than once.")
            seen.add(uid)
            run = by_uid.get(uid)
            if run is None:
                raise ValueError("One or more graphs changed while the dialog was open. Nothing was applied."
                                 if expected is not None else "A selected graph is no longer available.")
            if expected is not None:
                snapshot = expected.get(uid)
                if snapshot is None:
                    raise ValueError("One or more graphs changed while the dialog was open. Nothing was applied.")
                exp_run, exp_result, exp_figure, exp_style = snapshot
                cur_figure = run.result.figure if run.result is not None else None
                if (run is not exp_run or run.result is not exp_result or cur_figure is not exp_figure
                        or (run.style or {}) != exp_style or run.calculation_error):
                    raise ValueError("One or more graphs changed while the dialog was open. Nothing was applied.")
            if run.calculation_error:
                raise ValueError("Recalculate the graph first.")
            problem = self.graph_format_problem(run)
            if problem:
                raise ValueError(problem)
            styles_by_id[uid] = run.style
        planned = plan_preset_batch(styles_by_id, ids, preset)
        changed_uids = tuple(planned.keys())
        unchanged_uids = tuple(uid for uid in ids if uid not in planned)
        if not changed_uids:
            return BatchStyleOutcome(preset["name"], tuple(ids), (), unchanged_uids)
        targets = [(uid, by_uid[uid]) for uid in changed_uids]
        before = {uid: deepcopy(run.style) for uid, run in targets}
        after = {uid: deepcopy(planned[uid]) for uid, _ in targets}
        self._apply_style_updates(targets, after)
        self.history.record_style_batch(label, before, after)
        self.dirty = True
        return BatchStyleOutcome(preset["name"], tuple(ids), changed_uids, unchanged_uids)

    def _pin_xy_source_ids(self, options):
        if not isinstance(options, dict) or SERIES_SOURCES not in options:
            return
        ids, names = xy_source_references(options)
        by_uid = {getattr(ds, "uid", None): ds for ds in self.tables.values() if getattr(ds, "uid", None)}
        targets = [by_uid[sid] for sid in ids if sid in by_uid]
        targets.extend(self.tables[name] for name in names if name in self.tables)
        for ds in targets:
            if COLUMN_IDS not in ds.raw.attrs:
                store_column_ids(ds.raw, current_ids(ds.raw))

    def apply_format(self, run, style, *, xy_update=None, xy_result=None,
                     grouped_update=None, grouped_result=None, imported_error_edit=None):
        before_options, before_style = deepcopy(run.options), deepcopy(run.style)
        grouped = run.method == GROUPED_GRAPH
        grouped_changed = grouped and grouped_update is not None
        xy_changed = run.method == XY_METHOD and xy_update is not None and xy_update != before_options
        imported_error_changed = (imported_error_edit is not None and self._imported_error_style_key(run) is not None
                                  and imported_error_edit[0] != before_options)
        xy_recipe_changed = xy_changed or imported_error_changed
        bubble_changed = (before_style or {}).get("bubble") != (style or {}).get("bubble")
        if run.method == XY_METHOD and xy_update is not None:
            self._pin_xy_source_ids(xy_update)
            run.options = xy_update
            run.result = xy_result
            self.tables[run.title].analyses[run.slot] = (run.method, run.options)
        elif grouped_changed:
            pairwise = self.pairwise_snapshot(run)
            if pairwise is not None:
                _attach_pairwise(grouped_result, self.input_frame(run), pairwise, run.method)
            run.options = grouped_update
            run.result = grouped_result
            self.tables[run.title].analyses[run.slot] = (run.method, run.options)
        elif imported_error_changed:
            run.options, run.result = imported_error_edit
            self.tables[run.title].analyses[run.slot] = (run.method, run.options)
        else:
            self._restyle(run, style)
        if not (grouped or bubble_changed or imported_error_changed):
            self.record_shapes(run, style)
        run.style = style
        run.result.style_warning = graph_warning(run.result.figure, style)
        self.tables[run.title].graph_styles[run.slot] = style
        sync_letters_table(run.result)
        from analisi.bubble_style import sync_bubble_tables
        sync_bubble_tables(run.result)
        self.sync_run_tables(run)
        self.update_linked_tables()
        self.sync_links(persist=True)
        if grouped:
            self.history.record_format(
                run.uid, "Format graph",
                before_options if grouped_changed else None,
                run.options if grouped_changed else None,
                before_style, style,
            )
        elif (run.method == XY_METHOD and xy_update is not None) or imported_error_changed:
            if xy_recipe_changed or (before_style or {}) != (style or {}):
                self.history.record_format(
                    run.uid, "Format graph",
                    before_options if xy_recipe_changed else None,
                    run.options if xy_recipe_changed else None,
                    before_style, style,
                )
        elif bubble_changed:
            self.history.record_style_batch(tr("bubble.style.title"), {run.uid: before_style}, {run.uid: style})
        elif (before_style or {}).get("hierarchical") != (style or {}).get("hierarchical"):
            self.history.record_style_batch(tr("hierarchy.style.title"), {run.uid: before_style}, {run.uid: deepcopy(style)})
        elif (before_style or {}).get(PLOT_INSETS) != (style or {}).get(PLOT_INSETS):
            self.history.record_style_batch(tr("plot_insets.title"), {run.uid: before_style}, {run.uid: deepcopy(style)})
        elif xy_band_style_changed(before_style, style) or (run.method == XY_ERRORS and (before_style or {}) != (style or {})):
            self.history.record_format(run.uid, "Format graph", None, None, before_style, style)
        self.dirty = True
        return self._imported_error_layouts(run) if imported_error_changed else []

    def change_graph_style_option(self, run, key, value, label):
        """Store a single drawing-style edit in the figure-style history."""
        style = deepcopy(run.style or {})
        if value:
            style[key] = value
        else:
            style.pop(key, None)
        if style == (run.style or {}):
            return False
        before = {run.uid: deepcopy(run.style)}
        after = {run.uid: style}
        self._apply_style_updates([(run.uid, run)], after)
        self.history.record_style_batch(label, before, deepcopy(after))
        self.dirty = True
        return True

    def use_result_as_data(self, run, table, *, info_defaults=None):
        frame = run.result.tables[table]
        if frame.empty or frame.columns.empty:
            raise ValueError("The result does not contain a data table.")
        editable = result_as_table(frame)
        if run.method == SAVED_BINARY_RESULT:
            editable.attrs.clear()
        return self.add_tables({table: editable}, info_defaults=info_defaults)[0]

    # -- worksheet edits ------------------------------------------------------------------------
    def editable(self, title):
        dataset = self.tables[title]
        if self.sheet_locked(("data", title)):
            raise ValueError(qt("qt.sheet_frozen_notice"))
        if stored_legacy_view(dataset):
            raise ValueError("Select a source table or use Result as Data to create an editable table.")
        return dataset

    def can_reorder_rows(self, title):
        return (title in self.tables and not self.sheet_locked(("data", title))
                and reorder_rows_allowed(self.tables[title]))

    def edit(self, title, label, change, *, check_formulas=True, paste_info=None):
        """Apply an undoable edit and return the analyses to recalculate.

        Formula setters already validate the whole candidate worksheet.
        """
        dataset = self.editable(title)
        candidate = copy(dataset)
        if paste_info is not None:
            original = self.info_sheets.get(paste_info.uid)
            if original and (original.floating or original.table != title):
                raise ValueError(qt("qt.paste_info_changed"))
            sheets, candidate.info = self._paste_context(title, paste_info.uid, paste_info)
        change(candidate)
        if (len(candidate.raw.columns) > len(dataset.raw.columns)
                and candidate.raw.attrs.get(COLUMN_IDS) == dataset.raw.attrs.get(COLUMN_IDS)):
            # Pasting a block or filling a numeric series can also create source columns.
            names = candidate.raw.columns.difference(dataset.raw.columns, sort=False)
            store_column_ids(candidate.raw, column_ids_after_insertion(dataset.raw, *names))
        added_rows = len(candidate.raw) - len(dataset.raw)
        if added_rows > 0 and candidate.raw.attrs.get(ROW_SPANS) == dataset.raw.attrs.get(ROW_SPANS):
            candidate.raw.attrs[ROW_SPANS] = after_insertion(dataset.raw, len(dataset.raw), added_rows)
        if candidate.raw is not dataset.raw and (axis := candidate.raw.attrs.get("xy_axis")):
            from analisi.xy_axis import coordinates, series_values
            x_names = candidate.raw.attrs["worksheet_roles"]["x"]
            if not x_names:
                candidate.raw.attrs.pop("xy_axis")
            elif axis["mode"] == "series" and (added_rows or
                                               candidate.raw.attrs.get(ROW_SPANS) != dataset.raw.attrs.get(ROW_SPANS)):
                # Generated coordinates follow positions, even after inserting or sorting rows.
                candidate.raw[x_names[0]] = pd.Series(series_values(axis, len(candidate.raw)),
                                                      index=candidate.raw.index, dtype="Float64")
            elif axis["mode"] != "series" and not candidate.formulas:
                coordinates(candidate.raw[x_names[0]], axis)
        if check_formulas and candidate.formulas:
            candidate.frame()  # A formula that no longer evaluates rejects the edit.
        before = WorksheetState.capture(dataset)
        dataset.raw, dataset.formulas, dataset.excluded = candidate.raw, candidate.formulas, candidate.excluded
        dataset.table_format = candidate.table_format
        dataset.column_order = candidate.column_order
        dataset.cell_backgrounds = candidate.cell_backgrounds
        dataset.number_formats = candidate.number_formats
        dataset.row_heights = candidate.row_heights
        dataset.text_styles = candidate.text_styles
        dataset.source_link = candidate.source_link
        dataset.worksheet_titles = candidate.worksheet_titles
        dataset.conditional_formats = candidate.conditional_formats
        after = WorksheetState.capture(dataset)
        if paste_info is not None:
            self.info_sheets, dataset.info = sheets, candidate.info
            self.history.record_info_paste(InfoPasteChange(title, label, before, after, original, paste_info))
        elif not self.history.record(title, label, before, after):
            return None
        self.source_link_checks.pop(title, None)
        self.dirty = True
        self.update_linked_tables()
        return self.table_runs(title)

    def set_row_heights(self, title, rows, height):
        """Presentation-only: change or reset row heights with undo and zero recalculations."""
        if self.sheet_locked(("data", title)):
            raise ValueError(qt("qt.sheet_frozen_notice"))
        dataset = self.tables[title]
        if stored_legacy_view(dataset):
            raise ValueError("Select a source table or use Result as Data to create an editable table.")
        rows = tuple(dict.fromkeys(rows))
        if not rows or any(type(row) is not int or not 0 <= row < len(dataset.raw) for row in rows):
            raise ValueError(qt("qt.rows_virtual_or_invalid"))
        before = WorksheetState.capture(dataset)
        dataset.set_row_heights(rows, height)
        return self._record_background(title, dataset, before, "Row height")

    def set_table_background(self, title, box, color):
        if self.sheet_locked(("data", title)):
            raise ValueError(qt("qt.sheet_frozen_notice"))
        dataset = self.tables[title]
        before = WorksheetState.capture(dataset)
        dataset.set_background(box, color)
        return self._record_background(title, dataset, before)

    def set_result_background(self, title, slot, name, box, shape, color):
        dataset = self.tables[title]
        before = WorksheetState.capture(dataset)
        dataset.set_result_background(slot, name, box, shape, color)
        return self._record_background(title, dataset, before)

    def set_table_text_style(self, title, box, changes):
        """Text of the cells in ``box``: display only, so no analysis is recalculated. One undoable step.

        ``changes=None`` restores the text of the cells (their font, size, colour, style and alignment) and
        leaves backgrounds and number formats alone. False when nothing changed."""
        if self.sheet_locked(("data", title)):
            raise ValueError(qt("qt.sheet_frozen_notice"))
        dataset = self.tables[title]
        before = WorksheetState.capture(dataset)
        if changes is None:
            dataset.clear_text_style(box)
        else:
            dataset.set_text_style(box, changes)
        return self._record_background(title, dataset, before, "Text format")

    def set_result_text_style(self, title, slot, name, box, shape, changes):
        dataset = self.tables[title]
        before = WorksheetState.capture(dataset)
        dataset.set_result_text_style(slot, name, box, shape, changes)
        return self._record_background(title, dataset, before, "Text format")

    def _record_background(self, title, dataset, before, label="Cell background"):
        if self.history.record(title, label, before, WorksheetState.capture(dataset)):
            self.source_link_checks.pop(title, None)
            self.dirty = True
            return True
        return False

    def worksheet_title_graphs(self, title, before, after):
        methods = set()
        if before.columns != after.columns:
            methods.update((XY_METHOD, replicate_traces.METHOD))
        old_subtitles = before.common if before.shared else before.individual
        new_subtitles = after.common if after.shared else after.individual
        if before.shared != after.shared or old_subtitles != new_subtitles:
            methods.add(replicate_traces.METHOD)
        return [run for run in self.table_runs(title) if run.method in methods and run.source is None]

    def set_worksheet_titles(self, title, settings):
        dataset = self.editable(title)
        before = WorksheetState.capture(dataset)
        dataset.worksheet_titles = settings
        return self._record_background(title, dataset, before, qt("qt.format_data_table"))

    def set_conditional_formats(self, title, rules):
        dataset = self.editable(title)
        validated = sync_rule_names(validate_conditional_rules(rules), dataset.raw, dataset.formulas)
        before = WorksheetState.capture(dataset)
        if validated == dataset.conditional_formats:
            return False
        dataset.conditional_formats = validated
        return self._record_background(title, dataset, before, qt("qt.conditional_formatting_history"))

    def set_result_conditional_formats(self, title, slot, rules, *, analysis_id="", history_label=None):
        dataset = self.tables[title]
        run = next((item for item in self.runs if item.title == title and item.slot == slot), None)
        if run is not None and self.frozen(run):
            raise ValueError(qt("qt.sheet_frozen_notice"))
        resolved_id = analysis_id or (run.uid if run is not None else dataset.analysis_ids.get(slot, ""))
        validated = bind_result_rule_analysis(
            validate_result_conditional_rules(rules, default_analysis_id=resolved_id),
            resolved_id,
        )
        before = WorksheetState.capture(dataset)
        if validated == dataset.result_conditional_formats.get(slot, ()):
            return False
        if resolved_id:
            dataset.analysis_ids[slot] = resolved_id
        dataset.set_result_conditional_formats(slot, validated, analysis_id=resolved_id)
        return self._record_background(
            title,
            dataset,
            before,
            history_label or qt("qt.conditional_formatting_history"),
        )

    def worksheet_replicate_limits(self, title):
        dataset = self.tables[title]
        groups = xy_replicate_groups(dataset.raw, dataset.table_format)
        if not groups or dataset.source_link is not None:
            return None
        current = len(groups[0][1])
        fixed = len(dataset.columns) - len(groups) * current
        max_width = min(MAX_COLUMNS, MAX_CELLS // max(1, len(dataset.raw)))
        return current, max(current, min(256, (max_width - fixed) // len(groups)))

    def worksheet_x_error(self, title):
        """Return the editable X block, or None if the worksheet has no explicit X column."""
        dataset = self.tables[title]
        if dataset.source_link is not None or any(key.startswith("legacy_") for key in dataset.raw.attrs):
            return None
        roles = xy_source_roles(dataset.raw, dataset.table_format)
        if roles and len(roles["x"]) in (1, 2):
            x = roles["x"][0]
            error = roles["x"][1] if len(roles["x"]) == 2 else None
            if x in dataset.raw and (error is None or
                                    (error in dataset.raw and
                                     dataset.columns.index(error) == dataset.columns.index(x) + 1)):
                return x, error
        return None

    def set_worksheet_xy_structure(self, title, count, settings, *, x_error=None, new_subtitles=None,
                                   y_layout=None, axis=None, confirm=False):
        """Update an XY worksheet's structure as one undoable edit."""
        dataset = self.editable(title)
        raw = dataset.raw
        removed = []
        additions = {}
        replacements, rename = {}, {}
        x_block = self.worksheet_x_error(title)
        if y_layout is not None or axis is not None:
            if x_block is None:
                raise ValueError(qt("qt.x_error_unavailable"))
            if y_layout is not None:
                from .xy_structure import convert_y
                replacements, rename, removed, additions = convert_y(dataset, y_layout)
        if count is not None:
            limits = self.worksheet_replicate_limits(title)
            if limits is None or type(count) is not int or not 2 <= count <= limits[1] or count == limits[0]:
                raise ValueError(qt("qt.replicate_count_unavailable"))
            for group, members in xy_replicate_groups(raw, dataset.table_format):
                removed.extend(members[count:])
                if count > len(members):
                    additions[members[-1]] = [f"{group} [{index}]" for index in range(len(members) + 1, count + 1)]
        if x_error is not None:
            if x_block is None or bool(x_block[1]) == x_error:
                raise ValueError(qt("qt.x_error_unavailable"))
            x, existing = x_block
            if x_error:
                additions[x] = [f"{x} [Error]"]
            else:
                removed.append(existing)
        for name in removed:
            if raw[name].notna().any():
                key = "qt.xy_field_data" if y_layout else "qt.replicate_not_empty"
                if x_block and name == x_block[1]:
                    key = "qt.x_error_not_empty"
                raise ValueError(qt(key, column=name))
        self._check_column_rename(title, removed)
        if rename:
            self._check_column_rename(title, rename, converting_y=True)

        added = [name for names in additions.values() for name in names]
        width = len(dataset.columns) + len(added) - len(removed)
        if width > MAX_COLUMNS or width * len(raw) > MAX_CELLS:
            raise ValueError(qt("qt.table_structure_limit"))
        created = [*added, *rename.values()]
        if len(set(created)) != len(created) or set(created) & set(dataset.columns):
            raise ValueError(qt("qt.table_column_collision"))
        dropped = set(removed)

        def ordered(names):
            return [column for name in names if name not in dropped
                    for column in replacements.get(name, (name, *additions.get(name, ())))]

        def change(candidate):
            raw_order = ordered(raw.columns)
            frame = raw.rename(columns=rename).reindex(columns=raw_order)
            frame.attrs = dict(raw.attrs)
            for name in added:
                frame[name] = pd.Series(pd.NA, index=frame.index, dtype="Float64")
            keep_source_columns(frame, rename)
            ids = column_ids_after_insertion(raw, *added)
            store_column_ids(frame, {rename.get(name, name): token for name, token in ids.items()})
            roles = (xy_source_roles(raw, dataset.table_format) if x_error is not None or y_layout or axis
                     else raw.attrs.get("worksheet_roles"))
            if roles is not None:
                frame.attrs["worksheet_roles"] = {"x": ordered(roles["x"]), "y": [ordered(group) for group in roles["y"]]}
            if y_layout is not None:
                candidate.table_format = frame.attrs["table_format"] = y_layout.kind
            if axis is not None:
                from .xy_structure import change_axis
                change_axis(frame, x_block[0], axis, confirm)
            indices = {name: column for column, name in enumerate(raw_order)}
            indices.update({old: indices[new] for old, new in rename.items()})
            candidate.excluded = {(row, indices[raw.columns[column]]) for row, column in dataset.excluded
                                  if raw.columns[column] not in dropped}
            candidate.raw = frame
            if dataset.column_order is not None:
                candidate.column_order = tuple(ordered(dataset.column_order))
            candidate.cell_backgrounds = {(r, rename.get(c, c)): color for (r, c), color in dataset.cell_backgrounds.items()
                                          if c not in dropped}
            candidate.number_formats = {rename.get(name, name): spec for name, spec in dataset.number_formats.items()
                                        if name not in dropped}
            candidate.text_styles = dataset.text_styles.drop(removed)
            if rename:
                candidate.text_styles = candidate.text_styles.rename_many(rename)
                candidate.formulas = {key: rename_formula_columns(expr, rename) for key, expr in dataset.formulas.items()}
                candidate.conditional_formats = sync_rule_names(dataset.conditional_formats, frame, candidate.formulas)
            dropped_ids = {ids[name] for name in removed}
            captions = {token: text for token, text in settings.columns.items() if token not in dropped_ids}
            for previous, names in additions.items():
                if ids[previous] in captions:
                    for name in names:
                        captions[ids[name]] = captions[ids[previous]]
            individual = {token: text for token, text in settings.individual.items() if token not in dropped_ids}
            if new_subtitles:
                for previous, names in additions.items():
                    for offset, name in enumerate(names):
                        if text := new_subtitles.get((previous, offset)):
                            individual[ids[name]] = text
            candidate.worksheet_titles = replace(settings, columns=captions, individual=individual)

        affected = self.edit(title, qt("qt.format_data_table"), change)
        if rename:
            self._sync_xy_column_rename(title, rename, converting_y=True)
        return affected

    def set_table_number_format(self, title, names, spec):
        """Display-only: no analysis is recalculated. One undoable step; False when nothing changed."""
        if self.sheet_locked(("data", title)):
            raise ValueError(qt("qt.sheet_frozen_notice"))
        dataset = self.tables[title]
        before = WorksheetState.capture(dataset)
        dataset.set_number_format(names, spec)
        changed = self._record_background(title, dataset, before, "Number format")
        self.update_linked_tables()  # A table linked to these cells shows them as the grid does.
        return changed

    def set_result_number_format(self, title, slot, name, positions, spec):
        dataset = self.tables[title]
        before = WorksheetState.capture(dataset)
        dataset.set_result_number_format(slot, name, positions, spec)
        changed = self._record_background(title, dataset, before, "Number format")
        self.update_linked_tables()
        return changed

    def table_runs(self, title):
        affected = self.readers([title])
        if any(isinstance(run.options.get(LEGACY_GRAPH_LINK), str) for run in affected):
            affected.extend(linked_panel_readers(title, self.runs, self.tables))
        return affected

    def table_runs_many(self, titles):
        """Deduplicated downstream runs reading any worksheet in ``titles``."""
        titles = [title for title in dict.fromkeys(titles) if title in self.tables]
        if not titles:
            return []
        affected = self.readers(titles)
        seen = {id(run) for run in affected}
        if any(isinstance(run.options.get(LEGACY_GRAPH_LINK), str) for run in affected):
            for title in titles:
                for run in linked_panel_readers(title, self.runs, self.tables):
                    if id(run) not in seen:
                        affected.append(run)
                        seen.add(id(run))
        return affected

    @staticmethod
    def _append_variables(dataset, row, column, height, width):
        """Materialize the spare multivariable column on the copy owned by the edit transaction."""
        if dataset.table_format != "multivariable" or column != len(dataset.raw.columns) + len(dataset.formulas):
            return
        total = column + width
        if total > MAX_COLUMNS or max(len(dataset.raw), row + height) * total > MAX_CELLS:
            raise ValueError("The paste would exceed the table size limit.")
        columns = dataset.columns
        used = set(columns)
        names = []
        for position in range(column, total):
            name = new_variable_name(position, used)
            used.add(name)
            names.append(name)
        raw = dataset.raw
        blank = pd.DataFrame(index=raw.index, columns=names, dtype="Int64")
        dataset.raw = pd.concat([raw, blank], axis=1)
        dataset.raw.attrs = dict(raw.attrs)
        if dataset.formulas or dataset.column_order is not None:
            dataset.column_order = (*columns, *names)

    def _paste_context(self, title, uid, sheet):
        if self.sheet_locked(("info", uid)):
            raise ValueError(qt("qt.sheet_frozen_notice"))
        sheets = self.info_sheets.copy()
        if sheet is None:
            sheets.pop(uid)
        else:
            if sheet.floating or sheet.table != title:
                raise ValueError(qt("qt.paste_info_changed"))
            sheets[uid] = sheet
        if len(sheets) > MAX_INFO_SHEETS:
            raise ValueError(qt("qt.info_defaults_capacity", count=MAX_INFO_SHEETS))
        contexts = info_contexts(sheets.values())
        return sheets, contexts.get(title, contexts[None])

    def paste(self, title, top, left, rows, label="Paste", *, target_rows=None, info=None, paste_excluded=None):
        def change(dataset):
            if rows and rows[0]:
                self._append_variables(dataset, top, left, len(rows), len(rows[0]))
            paste_block(dataset, top, left, rows, target_rows=target_rows, defer_validation=True)
            if paste_excluded is not None:
                targets = range(top, top + len(rows)) if target_rows is None else target_rows
                columns = dataset.source_indices[left:left + len(rows[0])]
                # The candidate is a shallow copy. Never mutate the set used by undo.
                marked = {(targets[r], columns[c]) for r, c in paste_excluded}
                if dataset.excluded:
                    touched_rows = targets if isinstance(targets, range) else set(targets)
                    touched_columns = set(columns)
                    marked.update((r, c) for r, c in dataset.excluded
                                  if r not in touched_rows or c not in touched_columns)
                dataset.excluded = marked
        return self.edit(title, label, change, paste_info=info)

    def edit_cell(self, title, row, column, text):
        def change(dataset):
            self._append_variables(dataset, row, column, 1, 1)
            edit_cell_value(dataset, row, column, text, defer_validation=True)
        return self.edit(title, "Edit cell", change)

    def clear(self, title, selection, *, target_rows=None):
        def change(dataset):
            clear_block(dataset, selection, target_rows=target_rows, defer_validation=True)
        return self.edit(title, "Clear cells", change)

    def replace_cells(self, title, plan):
        """Apply a «Replace all» preview as one undoable step, only if the sheet is still as it was shown."""
        if plan.title != title or title not in self.tables or plan.revision != self.revision:
            raise ValueError(qt("qt.find_stale"))
        if plan.too_long:
            raise ValueError(qt("qt.replace_too_long", cell=plan.too_long))
        if plan.problem:
            raise ValueError(plan.problem)
        dataset = self.editable(title)
        if stale_cells(dataset, plan.changes):
            raise ValueError(qt("qt.find_stale"))
        return self.edit(title, "Replace", lambda candidate: apply_replace(candidate, plan.changes))

    def create_numeric_series(self, title, plan_or_start_row, column=None, *, mode=None,
                              start_text=None, count=None, step_text=None, confirm_replace=False):
        dataset = self.editable(title)
        if isinstance(plan_or_start_row, NumericSeriesPlan):
            plan = plan_or_start_row
        else:
            plan = plan_numeric_series(
                dataset,
                plan_or_start_row,
                column,
                mode=mode,
                start_text=start_text,
                count=count,
                step_text=step_text,
                locked=self.sheet_locked(("data", title)),
                read_only=stored_legacy_view(dataset),
            )
        if plan.occupied_count > 0 and not confirm_replace:
            raise ValueError(series_text("err.confirm_required"))

        def fill(candidate):
            if plan.is_virtual_column:
                from .worksheet_blocks import insert_groups, spare_series_block
                block = spare_series_block(candidate, plan.column, max(len(candidate.raw), plan.start_row + plan.count))
                if block:
                    existing = set(candidate.columns)
                    name = new_variable_name(plan.column, existing)
                    while existing.intersection(block.layout.names(name)):
                        existing.add(name)
                        name = new_variable_name(plan.column, existing)
                    insert_groups(candidate, block, name)
                    return apply_numeric_series(candidate, replace(plan, is_virtual_column=False))
            return apply_numeric_series(candidate, plan)

        return self.edit(title, "Create numeric series", fill)

    def shift_cells(self, title, box, *, deleting):
        from .worksheet_blocks import shift_block
        if not self.can_reorder_rows(title):
            raise ValueError(qt("qt.rows_reorder_unavailable"))
        label = qt("qt.delete_cells" if deleting else "qt.insert_cells")
        return self.edit(title, label, lambda data: shift_block(data, box, deleting))

    def insert_rows(self, title, position, count=1):
        from .worksheet_blocks import check_size

        def change(dataset):
            raw = dataset.raw
            check_size(len(raw) + count, len(dataset.columns))
            at = max(0, min(position, len(raw)))
            grown = grow_rows(raw, len(raw) + count)
            order = [*range(at), *range(len(raw), len(raw) + count), *range(at, len(raw))]
            frame = grown.iloc[order].reset_index(drop=True)
            frame.attrs = dict(raw.attrs)
            if count > 0:
                frame.attrs[ROW_SPANS] = after_insertion(raw, at, count)
            _remap_row_metadata(dataset, lambda row: row + count if row >= at else row)
            dataset.text_styles = dataset.text_styles.insert_rows(at, count)
            dataset.raw = frame
        return self.edit(title, "Insert rows", change)

    def delete_rows(self, title, rows):
        rows = sorted(set(rows))

        def change(dataset):
            raw = dataset.raw
            removed = set(rows)
            keep = [index for index in range(len(raw)) if index not in removed]
            frame = raw.iloc[keep].reset_index(drop=True)
            frame.attrs = dict(raw.attrs)
            if len(frame) != len(raw):
                frame.attrs[ROW_SPANS] = after_deletion(raw, rows)
            mapping = {old: new for new, old in enumerate(keep)}
            _remap_row_metadata(dataset, mapping.get)
            dataset.text_styles = dataset.text_styles.delete_rows(row for row in rows if 0 <= row < len(raw))
            dataset.raw = frame
        return self.edit(title, "Delete rows", change)

    def move_rows(self, title, start, stop, destination):
        dataset = self.editable(title)
        if not reorder_rows_allowed(dataset):
            raise ValueError(qt("qt.rows_reorder_unavailable"))
        length = len(dataset.raw)
        if (type(start) is not int or type(stop) is not int or type(destination) is not int
                or not (0 <= start < stop <= length) or not (0 <= destination <= length)):
            raise ValueError(qt("qt.rows_virtual_or_invalid"))
        if start <= destination <= stop:
            return None

        def change(candidate):
            raw = candidate.raw
            order = np.concatenate([np.arange(first, last)
                                    for first, last in row_move_slices(length, start, stop, destination)])
            frame = raw.iloc[order].reset_index(drop=True)
            frame.attrs = dict(raw.attrs)
            frame.attrs[ROW_SPANS] = after_move(raw, start, stop, destination)
            _remap_row_metadata(candidate, lambda row: move_row_index(row, start, stop, destination))
            candidate.text_styles = candidate.text_styles.move_rows(length, start, stop, destination)
            candidate.raw = frame

        return self.edit(title, "Move rows", change)

    def sort_rows(self, title, key=None, direction=ASCENDING, *, keys=None, plan=None,
                  expected_revision=None, expected_raw=None):
        """Sort all rows of worksheet ``title`` atomically by 1..5 non-calculated source columns."""
        if expected_revision is None and plan is not None and getattr(plan, "source_revision", None) is not None:
            expected_revision = plan.source_revision
        if expected_revision is not None and self.revision != expected_revision:
            raise ValueError(sort_text("err.stale"))
        if title not in self.tables:
            raise ValueError(sort_text("err.stale"))
        dataset = self.editable(title)
        if expected_raw is not None and dataset.raw is not expected_raw:
            raise ValueError(sort_text("err.stale"))
        if not reorder_rows_allowed(dataset):
            raise ValueError(qt("qt.rows_reorder_unavailable"))
        if plan is None:
            resolved = plan_row_sort(dataset, key, direction, keys=keys, locked=False, reorder_allowed=True)
        else:
            resolved = validate_row_sort_plan(dataset, plan)
        if not resolved.changed:
            return None
        return self._permute_rows(title, resolved.order, resolved.inverse, "Sort rows")

    def reverse_rows(self, title):
        dataset = self.editable(title)
        if not reorder_rows_allowed(dataset):
            raise ValueError(qt("qt.rows_reorder_unavailable"))
        length = len(dataset.raw)
        if length < 2:
            return None
        order = np.arange(length - 1, -1, -1, dtype=np.intp)
        return self._permute_rows(title, order, order, "Reverse rows")

    def _permute_rows(self, title, order, inverse, label):
        def change(candidate):
            raw = candidate.raw
            length = len(raw)
            inv_list = inverse.tolist()
            frame = raw.iloc[order].reset_index(drop=True)
            frame.attrs = dict(raw.attrs)
            frame.attrs[ROW_SPANS] = after_permutation(raw, order)
            _remap_row_metadata(candidate, lambda row: inv_list[row] if 0 <= row < length else None)
            candidate.text_styles = candidate.text_styles.reorder_rows(length, order, inverse=inverse)
            candidate.raw = frame

        return self.edit(title, label, change)

    def insert_column(self, title, position, name):
        from .worksheet_blocks import ColumnBlock
        dataset = self.editable(title)
        at = max(0, min(position, len(dataset.columns)))
        return self.insert_column_block(title, ColumnBlock(at, at, 1), name)

    def insert_column_block(self, title, block, name):
        from .worksheet_blocks import insert_groups
        return self.edit(title, "Insert column", lambda data: insert_groups(data, block, name))

    def delete_columns(self, title, columns):
        columns = sorted(set(columns))

        def change(dataset):
            raw = dataset.raw
            indices = dataset.source_indices
            sources = {indices[index] for index in columns if 0 <= index < len(indices)} - {None}
            if not sources:
                raise ValueError(tr_formula_only())
            if dataset.formulas and len(sources) == len(raw.columns):
                raise ValueError("Keep at least one source column in a worksheet with formulas.")
            names = raw.columns[sorted(sources)]
            frame = raw.drop(columns=names)
            frame.attrs = dict(raw.attrs)
            keep_source_columns(frame)
            store_column_ids(frame, column_ids_after_deletion(raw, names))
            if roles := raw.attrs.get("worksheet_roles"):
                x_members = [name for name in roles["x"] if name in frame]
                if xy_source_roles(raw, dataset.table_format) and len(roles["x"]) == 2:
                    if roles["x"][0] in names and roles["x"][1] in frame:
                        raise ValueError(qt("qt.x_error_requires_x"))
                    self._check_column_rename(title, [name for name in roles["x"] if name in names])
                y_groups = [[name for name in group if name in frame] for group in roles["y"]]
                frame.attrs["worksheet_roles"] = {"x": x_members, "y": [group for group in y_groups if group]}
            keep = [index for index in range(len(raw.columns)) if index not in sources]
            mapping = {old: new for new, old in enumerate(keep)}
            dataset.excluded = {(row, mapping[column]) for row, column in dataset.excluded if column in mapping}
            if dataset.column_order is not None:
                dataset.column_order = tuple(name for name in dataset.column_order if name not in names)
            dataset.raw = frame
            if dataset.cell_backgrounds:
                dataset.cell_backgrounds = {cell: color for cell, color in dataset.cell_backgrounds.items()
                                            if cell[1] not in names}
            if any(name in dataset.number_formats for name in names):
                dataset.number_formats = {name: spec for name, spec in dataset.number_formats.items()
                                          if name not in names}
            dataset.text_styles = dataset.text_styles.drop(names)
        return self.edit(title, "Delete columns", change)

    def _check_column_rename(self, title, names, *, converting_y=False):
        def uses_name(value, name):
            if isinstance(value, str):
                return value == name
            if isinstance(value, dict):
                return name in value or any(uses_name(item, name) for item in value.values())
            if isinstance(value, (tuple, list)):
                return any(uses_name(item, name) for item in value)
            return False

        readers = self.readers([title])
        for name in names:
            for run in readers:
                options = run.options
                if run.method == XY_METHOD and isinstance(options, dict) and SERIES_SOURCES in options:
                    options = {k: v for k, v in options.items() if k not in {SERIES_SOURCES, "X", "Y columns"}}
                if converting_y and run.method == XY_METHOD and run.title == title and run.source is None:
                    options = {k: v for k, v in options.items()
                               if k not in {"Y columns", "Series style", "Series side", "Series color"}}
                if uses_name(options, name):
                    raise ValueError(tr("variables.error.reference", name=name))

    def _sync_xy_column_rename(self, title, rename, *, converting_y=False):
        if not rename or title not in self.tables:
            return
        ds = self.tables[title]
        uid = getattr(ds, "uid", None)
        col_ids = current_ids(ds.raw, ds.formulas)
        renamed_ids = {col_ids[new]: new for old, new in rename.items() if new in col_ids}
        for run in self.runs:
            if run.method != XY_METHOD or not isinstance(run.options, dict):
                continue
            if converting_y and run.title == title and run.source is None:
                # Local XY recipes name their series by column. Multi-sheet recipes key styles by stable ID.
                options = run.options.copy()
                if "Y columns" in options:
                    options["Y columns"] = [rename.get(name, name) for name in options["Y columns"]]
                if SERIES_SOURCES not in options:
                    for key in ("Series style", "Series side", "Series color"):
                        if isinstance(options.get(key), dict):
                            options[key] = {rename.get(k, k): v for k, v in options[key].items()}
                run.options = options
                if run.slot >= 0:
                    ds.analyses[run.slot] = run.method, options
            if SERIES_SOURCES not in run.options:
                continue
            changed = False
            entries = []
            for entry in run.options[SERIES_SOURCES]:
                sid = entry.get("sheet_id")
                matches_sheet = (uid and sid == uid) or (sid is None and entry.get("sheet_name") == title)
                if not matches_sheet:
                    entries.append(entry)
                    continue
                updated = dict(entry)
                for id_key, name_key in (("x_id", "x_name"), ("y_id", "y_name")):
                    tok = updated.get(id_key)
                    if tok in renamed_ids and updated.get(name_key) != renamed_ids[tok]:
                        updated[name_key] = renamed_ids[tok]
                        changed = True
                entries.append(updated)
            if changed:
                run.options = {**run.options, SERIES_SOURCES: entries}
                if run.slot >= 0:
                    self.tables[run.title].analyses[run.slot] = run.method, run.options

    def rename_column(self, title, column, name):
        renamed = []

        def change(dataset):
            raw = dataset.raw
            name_ = name.strip()
            indices = dataset.source_indices
            if not 0 <= column < len(indices) or (source := indices[column]) is None:
                raise ValueError(tr_formula_only())
            previous = raw.columns[source]
            if not name_ or (name_ != previous and (name_ in raw.columns or name_ in dataset.formulas)):
                raise ValueError("Choose a new column name.")
            if name_ == previous:
                return
            rename = {previous: name_}
            renamed.append(rename)
            formulas = {key: rename_formula_columns(expr, rename) for key, expr in dataset.formulas.items()}
            if formulas != dataset.formulas:
                self._check_column_rename(title, rename)
                dataset.formulas = formulas
            frame = raw.rename(columns=rename)
            frame.attrs = dict(raw.attrs)
            keep_source_columns(frame, rename)
            store_column_ids(frame, column_ids_after_rename(raw, rename))
            if roles := xy_source_roles(raw, dataset.table_format):
                is_x_pair = len(roles["x"]) == 2 and previous in roles["x"]
                if is_x_pair:
                    self._check_column_rename(title, rename)
                if is_x_pair or "worksheet_roles" in raw.attrs:
                    frame.attrs["worksheet_roles"] = {"x": [rename.get(key, key) for key in roles["x"]],
                                                       "y": [[rename.get(key, key) for key in group] for group in roles["y"]]}
            if dataset.column_order is not None:
                order = dataset.column_order
                dataset.column_order = (*order[:column], name_, *order[column + 1:])
            dataset.raw = frame
            if previous != name_ and dataset.cell_backgrounds:
                dataset.cell_backgrounds = {(row, name_ if key == previous else key): color
                                            for (row, key), color in dataset.cell_backgrounds.items()}
            if previous != name_ and previous in dataset.number_formats:
                dataset.number_formats = {name_ if key == previous else key: spec
                                          for key, spec in dataset.number_formats.items()}
            dataset.text_styles = dataset.text_styles.rename(previous, name_)
            if previous != name_ and dataset.conditional_formats:
                dataset.conditional_formats = sync_rule_names(dataset.conditional_formats, frame, dataset.formulas)
        affected = self.edit(title, "Rename column", change)
        if affected is not None and renamed:
            self._sync_xy_column_rename(title, renamed[0])
        return affected

    def change_variables(self, title, changes):
        """Apply source names and explicit variable types as a single worksheet edit."""
        dataset = self.editable(title)
        if dataset.table_format != "multivariable":
            raise ValueError(tr("variables.error.worksheet"))
        raw = dataset.raw
        current = raw.attrs.get(VARIABLE_TYPES, {})
        changes = {name: (label if label == name else label.strip(), kind)
                   for name, (label, kind) in changes.items()}
        if any(name not in raw or kind not in (*TYPES, "auto") for name, (_, kind) in changes.items()):
            raise ValueError(tr("variables.error.worksheet"))
        names = {name: changes.get(name, (name, None))[0] for name in raw}
        if (any(not label or len(label) > 160 for name, label in names.items() if label != name)
                or len(set(names.values()) | dataset.formulas.keys()) != len(names) + len(dataset.formulas)):
            raise ValueError(tr("variables.error.names"))
        rename = {name: label for name, label in names.items() if label != name}
        kinds = {name: kind for name, (_, kind) in changes.items() if kind != current.get(name, "auto")}
        if not (rename or kinds):
            return None

        if rename:
            self._check_column_rename(title, rename)

        def change(candidate):
            frame = raw.rename(columns=rename)
            keep_source_columns(frame, rename)
            if rename:
                store_column_ids(frame, column_ids_after_rename(raw, rename))
            if rename and (roles := raw.attrs.get("worksheet_roles")) is not None:
                frame.attrs["worksheet_roles"] = {"x": [names[name] for name in roles["x"]],
                                                   "y": [[names[name] for name in group] for group in roles["y"]]}
            types = dict(frame.attrs.get(VARIABLE_TYPES, {}))
            orders = dict(frame.attrs.get(WORKSHEET_ORDERS, {}))
            for source, kind in kinds.items():
                name = names[source]
                frame[name] = convert_type(raw[source], kind)
                if kind == "auto":
                    types.pop(name, None)
                else:
                    types[name] = kind
                if frame[name].dtype != raw[source].dtype:
                    orders.pop(name, None)
            for key, values in ((VARIABLE_TYPES, types), (WORKSHEET_ORDERS, orders)):
                if values:
                    frame.attrs[key] = values
                else:
                    frame.attrs.pop(key, None)
            candidate.raw = frame
            if rename and candidate.formulas:
                candidate.formulas = {key: rename_formula_columns(expr, rename)
                                      for key, expr in candidate.formulas.items()}
            if candidate.column_order is not None:
                candidate.column_order = tuple(names.get(name, name) for name in candidate.column_order)
            candidate.cell_backgrounds = {(row, names.get(name, name)): color
                                          for (row, name), color in candidate.cell_backgrounds.items()}
            candidate.number_formats = {names.get(name, name): spec for name, spec in candidate.number_formats.items()}
            candidate.text_styles = candidate.text_styles.rename_many(names)
            if candidate.conditional_formats:
                candidate.conditional_formats = sync_rule_names(
                    candidate.conditional_formats, frame, candidate.formulas,
                )

        affected = self.edit(title, tr("variables.title"), change)
        if affected is not None and rename:
            self._sync_xy_column_rename(title, rename)
        return affected

    def category_level_blockers(self, title, plan):
        """Return any recipes reading ``(title, plan.column)`` blocked by removed levels."""
        return find_blocking_recipes(self, title, plan)

    def apply_category_levels(self, title, plan):
        """Apply validated level renames/merges and category order in one undoable edit."""
        dataset = self.editable(title)
        if plan.value_map and not can_rename_levels(dataset, plan.column):
            raise LevelEditError(tr("category_levels.error.ineligible"), code="ineligible")
        blockers = self.category_level_blockers(title, plan)
        if blockers:
            token = blockers[0].source_tokens[0] if blockers[0].source_tokens else None
            raise LevelEditError(format_recipe_blockers(blockers), token=token, code="recipe_blocked")
        if not plan.has_changes:
            return None
        label = tr("category_levels.history_label") if plan.value_map else tr("command.category_order").removesuffix("…")
        return self.edit(title, label, lambda candidate: apply_level_plan(candidate, plan))

    def set_formula(self, title, name, expression, *, column=None, replace_values=False):
        """Add a calculated column, or change the expression of an existing one."""
        def change(dataset):
            if column is None:
                dataset.set_formula(name.strip(), expression)
            else:
                dataset.set_worksheet_formula(column, expression, replace_values=replace_values)

        return self.edit(title, "Edit formula", change, check_formulas=False)

    def toggle_exclusion(self, title, cells):
        def change(dataset):
            current = set(dataset.excluded)
            indices = dataset.source_indices
            cells_ = {(row, indices[column]) for row, column in cells
                      if 0 <= row < len(dataset.raw) and 0 <= column < len(indices) and indices[column] is not None}
            if cells_ and cells_ <= current:
                current -= cells_
            else:
                current |= cells_
            dataset.excluded = current
        return self.edit(title, "Exclude cells", change)

    # -- worksheets linked to a CSV or TSV file (analisi.source_link) ------------------------------------------
    def attach_source(self, title, spec):
        """Link a worksheet just imported from ``spec.path`` (part of the import: not a separate Undo step)."""
        dataset = self.tables[title]
        dataset.source_link = source_link.new_link(spec, dataset.raw, dataset.excluded)
        self.dirty = True

    def source_sheet(self, title):
        """``(raw, excluded)`` of a worksheet, to compare with its file away from the window thread."""
        dataset = self.editable(title)
        return dataset.raw, frozenset(dataset.excluded)

    def _prepare_source_update(self, title, plan, *, choice=None, decisions=None, replace_rows=False,
                               expected_state=None):
        """Validate and materialize all data and metadata for one linked worksheet update without mutating."""
        dataset = self.editable(title)
        if dataset.raw is not plan.raw or (plan.relink is None and dataset.source_link is not plan.link):
            raise ValueError("The worksheet changed after the file was read. Update again.")
        before = WorksheetState.capture(dataset)
        if expected_state is not None and before.changed(expected_state):
            raise ValueError("The worksheet changed after the file was read. Update again.")
        arrangement = source_link.arrange(plan, choice=choice, decisions=decisions, replace_rows=replace_rows)
        length = len(dataset.raw)
        if not arrangement.changes_data(length) and not plan.new_columns:
            link = source_link.confirmed_link(plan, arrangement, _with_spans(dataset.raw))
            if source_link.same_link(link, dataset.source_link):
                return PreparedSourceUpdate(title, dataset, before, before, False, False)
            candidate = copy(dataset)
            candidate.source_link = link
            return PreparedSourceUpdate(title, dataset, before, WorksheetState.capture(candidate), False, True)
        new_raw = source_link.build_frame(plan, arrangement)
        mapping = arrangement.mapping()
        link = source_link.confirmed_link(plan, arrangement, new_raw)
        candidate = copy(dataset)
        _remap_row_metadata(candidate, mapping.get)
        if plan.options.mark_excluded:  # The exclusion mark of the file decides for the cells it sends.
            imported = {position for position, name in enumerate(new_raw.columns) if name in plan.names}
            taken = set(np.flatnonzero(arrangement.take >= 0).tolist())
            candidate.excluded = ({(row, column) for row, column in candidate.excluded
                                   if not (row in taken and column in imported)}
                                  | source_link.file_exclusions(plan, arrangement, new_raw.columns))
        candidate.text_styles = source_link.reindex_styles(candidate.text_styles, arrangement, length)
        candidate.raw = new_raw
        candidate.source_link = link
        if plan.new_columns and candidate.column_order is not None:
            candidate.column_order = (*candidate.column_order, *plan.new_columns)
        if candidate.formulas:
            candidate.frame()  # A formula that no longer evaluates rejects the whole update before commit.
        return PreparedSourceUpdate(title, dataset, before, WorksheetState.capture(candidate), True, True)

    @staticmethod
    def _apply_worksheet_state(dataset, state):
        dataset.raw, dataset.formulas, dataset.excluded = state.raw, state.formulas, state.excluded
        dataset.column_order = state.column_order
        dataset.cell_backgrounds = state.cell_backgrounds if state.cell_backgrounds is not None else {}
        dataset.number_formats = state.number_formats if state.number_formats is not None else {}
        dataset.row_heights = state.row_heights if state.row_heights is not None else {}
        dataset.text_styles = state.text_styles if state.text_styles is not None else TextStyles()
        dataset.source_link = state.source_link
        if state.worksheet_titles is not None:
            dataset.worksheet_titles = state.worksheet_titles
        dataset.conditional_formats = state.conditional_formats if state.conditional_formats is not None else ()

    def update_from_source(self, title, plan, *, choice=None, decisions=None, replace_rows=False):
        """Apply a plan of ``analisi.source_link.plan_update``: one Undo step and one recalculation of the analyses
        that read the worksheet. Conflicts are decided all at once (``choice``) or row by row (``decisions``, by
        conflict identity); the engine checks them before anything changes. Raises ValueError, changing nothing,
        when the worksheet changed after the plan or a decision is missing or foreign to the plan."""
        prepared = self._prepare_source_update(title, plan, choice=choice, decisions=decisions,
                                               replace_rows=replace_rows)
        if not prepared.changed:
            return None
        self._apply_worksheet_state(prepared.dataset, prepared.after)
        self.history.record(title, "Update from file", prepared.before, prepared.after)
        self.dirty = True
        if prepared.data_changed:
            self.update_linked_tables()
            return self.table_runs(title)
        return []

    def update_from_sources(self, updates, *, label="Update linked files"):
        """Prepare and apply several linked worksheet updates atomically in one Undo/Redo step.

        All data, links, identities, exclusions and formulas are prepared and validated before any worksheet
        is touched. Returns ``None`` when every update is idempotent on already-confirmed sources, ``[]`` when
        only link metadata changed, or the deduplicated downstream runs to recalculate once."""
        specs = [item if isinstance(item, SourceUpdateSpec) else SourceUpdateSpec(*item) for item in updates]
        if not specs:
            return None
        seen = set()
        for spec in specs:
            if spec.title in seen:
                raise ValueError("A worksheet appears more than once in the update.")
            seen.add(spec.title)
        prepared = [
            self._prepare_source_update(
                spec.title, spec.plan, choice=spec.choice, decisions=spec.decisions,
                replace_rows=spec.replace_rows, expected_state=spec.expected_state,
            )
            for spec in specs
        ]
        active = [item for item in prepared if item.changed]
        if not active:
            return None
        for item in active:
            self._apply_worksheet_state(item.dataset, item.after)
            self.source_link_checks.pop(item.title, None)
        if len(active) == 1:
            only = active[0]
            self.history.record(only.title, label, only.before, only.after)
        else:
            self.history.record_batch(
                label, [WorksheetChange(item.title, label, item.before, item.after) for item in active]
            )
        self.dirty = True
        data_titles = [item.title for item in active if item.data_changed]
        if data_titles:
            self.update_linked_tables()
            return self.table_runs_many(data_titles)
        return []

    def unlink_source(self, title):
        """Remove the link and keep the cells and the results. One Undo step, no recalculation."""
        dataset = self.editable(title)
        if dataset.source_link is None:
            return False
        before = WorksheetState.capture(dataset)
        dataset.source_link = None
        return self._record_background(title, dataset, before, "Unlink source file")

    def source_references(self, title, rows):
        """What disappears with the worksheet ``rows`` (0-based): excluded cells, backgrounds, styled text, row
        heights, styled or labelled points of graphs and values of the columns added in the project."""
        dataset = self.tables[title]
        rows = set(rows)
        if not rows:
            return {}
        imported = set(dataset.source_link.imported_names(dataset.raw)) if dataset.source_link else set()
        project_columns = [position for position, name in enumerate(dataset.raw.columns) if name not in imported]
        counts = {
            "excluded": sum(1 for row, _ in dataset.excluded if row in rows),
            "backgrounds": sum(1 for row, _ in dataset.cell_backgrounds if row in rows),
            "heights": sum(1 for row in dataset.row_heights if row in rows),
            "text": _styled_rows(dataset.text_styles, rows, len(dataset.raw)),
            "values": int(dataset.raw.iloc[sorted(rows), project_columns].notna().to_numpy().sum())
            if project_columns else 0,
        }
        tokens = set(row_tokens(dataset.raw, sorted(rows)))
        points = 0
        for run in self.runs:
            if run.title == title:
                points += _count_tokens(run.style or dataset.graph_styles.get(run.slot) or {}, tokens)
        counts["points"] = points
        return {name: count for name, count in counts.items() if count}

    def _remove_layout_family(self, change):
        bundle, runs = change.bundle, change.runs
        titles = bundle.tables.keys()
        uids = {run.uid for run in runs}
        refs = {run.reference for run in runs}
        info_ids = {sheet.uid for sheet in bundle.infos}
        owners = {f"{kind}:{uid}" for kind in ("graph", "result", "saved-layout") for uid in uids}
        owners.update(f"info:{uid}" for uid in info_ids)

        def reads_copy(records):
            return bool(uids.intersection(linked_tables.source_analyses(records))) or any(
                record.get("source", {}).get("kind") == "sheet"
                and record["source"]["sheet"] in titles for record in records)

        # Existing navigator references are indices. Removing a suffix leaves all other references valid.
        if (len(runs) > len(self.runs)
                or any(old is not current for old, current in zip(runs, self.runs[-len(runs):], strict=True))
                or any(self.tables.get(title) is not dataset for title, dataset in bundle.tables.items())
                or any(self.info_sheets.get(sheet.uid) != sheet for sheet in bundle.infos)
                or any(sheet.uid not in info_ids and (sheet.table in titles or sheet.worksheet in owners)
                       for sheet in self.info_sheets.values())
                or any(run.title in titles or run.source and run.source.analysis_id in uids
                       or not set(titles).isdisjoint(side_titles(run.method, run.options))
                       or reads_copy((run.style or {}).get(TABLES, ())) for run in self.runs[:-len(runs)])
                or any(refs.intersection(layout.panels) or reads_copy(layout.tables)
                       for index, layout in enumerate(self.layouts) if index != change.index)):
            raise ValueError(tr("layout.undo_unavailable"))
        for title in titles:
            del self.tables[title]
        del self.runs[-len(runs):]
        if info_ids:
            self.update_info_sheets({uid: sheet for uid, sheet in self.info_sheets.items() if uid not in info_ids})
        records = self.sheet_metadata.get("sheets", {})
        for title in titles:
            records.pop(f"data:{title}", None)
        for uid in info_ids:
            records.pop(f"info:{uid}", None)
        for uid in uids:
            for kind in ("graph", "result", "saved-layout"):
                records.pop(f"{kind}:{uid}", None)
            self.sheet_metadata.get("frozen_runs", {}).pop(uid, None)

    def _table_referenced(self, title, ignored_info_uids=()):
        ignored = set(ignored_info_uids)
        if any(sheet.uid not in ignored and sheet.table == title for sheet in self.info_sheets.values()):
            return True
        if any(run.title == title or title in side_titles(run.method, run.options)
               or any(record.get("source", {}).get("kind") == "sheet"
                      and record["source"].get("sheet") == title
                      for record in (run.style or {}).get(TABLES, ()))
               for run in self.runs):
            return True
        if any(record.get("source", {}).get("kind") == "sheet"
               and record["source"].get("sheet") == title
               for layout in self.layouts for record in layout.tables):
            return True
        return False

    def can_apply_history(self, change, *, redo=False):
        if isinstance(change, AddTableChange):
            info_ids = {sheet.uid for sheet in change.info_sheets}
            if redo:
                return (change.title not in self.tables
                        and len(self.tables) < MAX_TABLES
                        and len(self.info_sheets) + len(change.info_sheets) <= MAX_INFO_SHEETS
                        and info_ids.isdisjoint(self.info_sheets))
            return (self.tables.get(change.title) is change.dataset
                    and not self.sheet_locked(("data", change.title))
                    and not self._table_referenced(change.title, ignored_info_uids=info_ids))
        if isinstance(change, WorksheetChange):
            return change.title in self.tables and not self.sheet_locked(("data", change.title))
        if isinstance(change, WorksheetBatchChange):
            return all(item.title in self.tables and not self.sheet_locked(("data", item.title))
                       for item in change.changes)
        if isinstance(change, StyleBatchChange):
            return self.sheet_metadata.get("frozen_runs", {}).keys().isdisjoint(change.before)
        if isinstance(change, LayoutFamilyChange):
            return not self.sheet_locked(("layout", change.index))
        if isinstance(change, FormatChange):
            if change.uid in self.sheet_metadata.get("frozen_runs", {}):
                return False
            return any(run.uid == change.uid and (
                       run.method in (GROUPED_GRAPH, XY_METHOD, XY_ERRORS, kmeans_reports.PARTITION_GRAPH, HIERARCHY_GRAPH, DUMBBELL_PLOT, TERNARY_PLOT)
                       or run.method == SAVED_BINARY_LAYOUT and ZIP_LAYOUT in run.options
                       or self._imported_error_style_key(run) is not None) for run in self.runs)
        return isinstance(change, (RunSheetRename, LayoutChange))

    def undo(self, *, redo=False):
        self.undo_changed_titles = ()
        self.undo_style_uids = ()
        self.undo_layout_index = None
        self.undo_created_title = None
        self.undo_removed_title = None
        change = self.history.next_change(redo=redo)
        if change is None or not self.can_apply_history(change, redo=redo):
            return None, None
        if isinstance(change, AddTableChange):
            info_ids = {sheet.uid for sheet in change.info_sheets}
            if redo:
                if change.title in self.tables or len(self.tables) >= MAX_TABLES:
                    raise ValueError("The worksheet can no longer be recreated.")
                if change.info_sheets:
                    sheets = {**self.info_sheets, **{sheet.uid: sheet for sheet in change.info_sheets}}
                    validate_info_sheets(tuple(sheets.values()), set(self.tables) | {change.title})
                    self.info_sheets = sheets
                self.tables[change.title] = change.dataset
                self.history.position += 1
                self.dirty = True
                self.undo_changed_data = False
                self.undo_created_title = change.title
                return None, []
            if (self.tables.get(change.title) is not change.dataset
                    or self._table_referenced(change.title, ignored_info_uids=info_ids)):
                raise ValueError("The created worksheet is now in use and cannot be undone.")
            del self.tables[change.title]
            if info_ids:
                self.info_sheets = {uid: sheet for uid, sheet in self.info_sheets.items() if uid not in info_ids}
            records = self.sheet_metadata.get("sheets", {})
            records.pop(f"data:{change.title}", None)
            for uid in info_ids:
                records.pop(f"info:{uid}", None)
            self.history.position -= 1
            self.dirty = True
            self.undo_changed_data = False
            self.undo_removed_title = change.title
            return None, []
        if isinstance(change, RunSheetRename):
            index = next(i for i, run in enumerate(self.runs) if run.uid == change.uid)
            self.set_sheet_state((change.kind, index), name=change.after if redo else change.before)
            self.history.position += 1 if redo else -1
            self.undo_changed_data = False
            return None, []
        if isinstance(change, WorksheetBatchChange):
            if any(item.title not in self.tables for item in change.changes):
                raise ValueError("The edited worksheet is no longer in this project.")
            for item in change.changes:
                dataset = self.tables[item.title]
                state = item.after if redo else item.before
                state.restore(dataset)
                if dataset.source_link is not None and self.path is not None:
                    dataset.source_link = dataset.source_link.with_relative(_project_target(self.path).parent)
                self.source_link_checks.pop(item.title, None)
            self.history.position += 1 if redo else -1
            self.dirty = True
            self.undo_changed_titles = tuple(item.title for item in change.changes)
            data_titles = [item.title for item in change.changes if item.before.data_changed(item.after)]
            self.undo_changed_data = bool(data_titles)
            self.update_linked_tables()
            if data_titles:
                return data_titles[0], self.table_runs_many(data_titles)
            title_graphs = []
            seen = set()
            for item in change.changes:
                for run in self.worksheet_title_graphs(item.title, item.before.worksheet_titles,
                                                       item.after.worksheet_titles):
                    if id(run) not in seen:
                        title_graphs.append(run)
                        seen.add(id(run))
            return change.changes[0].title, title_graphs
        if isinstance(change, LayoutChange):
            expected, target = (change.before, change.after) if redo else (change.after, change.before)
            if change.index >= len(self.layouts) or self.layouts[change.index] != expected:
                raise ValueError(tr("layout.undo_unavailable"))
            if isinstance(change, LayoutFamilyChange):
                if redo:
                    self.apply_family(change.bundle, prepared=change.runs)
                else:
                    self._remove_layout_family(change)
            self.layouts[change.index] = deepcopy(target)
            self.history.position += 1 if redo else -1
            self.dirty = True
            self.undo_layout_index = change.index
            return None, []
        if isinstance(change, FormatChange):
            run = next((item for item in self.runs if item.uid == change.uid), None)
            if run is None:
                raise ValueError("The formatted graph is no longer in this project.")
            target_options = deepcopy(change.after_options if redo else change.before_options)
            target_style = deepcopy(change.after_style if redo else change.before_style)
            if run.method == SAVED_BINARY_LAYOUT:
                candidate = replace(run, options=target_options)
                result = compute(candidate, self.input_frame(candidate), layout_data=self.layout_panel_data(candidate))
                self._set_positioned_layout(run, target_options, result)
                self.history.position += 1 if redo else -1
                self.undo_changed_data = False
                self.undo_style_uids = (run.uid,)
                return None, []
            options_changed = target_options is not None and target_options != run.options
            if options_changed:
                temp = Run(run.method, run.title, target_options, slot=run.slot, style=target_style,
                           uid=run.uid, source=run.source, label=run.label)
                fresh = compute(temp, self.input_frame(temp), pairwise=self.pairwise_snapshot(temp),
                                xy_sources=self.xy_sources_snapshot(temp)
                                if temp.method == XY_METHOD and isinstance(target_options, dict)
                                and SERIES_SOURCES in target_options else None)
                run.options = target_options
                run.result = fresh
                self.tables[run.title].analyses[run.slot] = (run.method, run.options)
            else:
                self._restyle(run, deepcopy(target_style or {}))
            run.style = target_style
            run.result.style_warning = graph_warning(run.result.figure, target_style)
            if target_style is None:
                self.tables[run.title].graph_styles.pop(run.slot, None)
            else:
                self.tables[run.title].graph_styles[run.slot] = deepcopy(target_style)
            sync_letters_table(run.result)
            self.sync_run_tables(run)
            self.update_linked_tables()
            self.sync_links(persist=True)
            self.history.position += 1 if redo else -1
            self.dirty = True
            self.undo_changed_data = False
            self.undo_style_uids = (run.uid,)
            return None, self._imported_error_layouts(run) if options_changed else []
        if isinstance(change, StyleBatchChange):
            by_uid = {run.uid: run for run in self.runs}
            target_styles = change.after if redo else change.before
            targets = []
            for uid in target_styles:
                run = by_uid.get(uid)
                if run is None:
                    raise ValueError("A styled graph is no longer in this project.")
                targets.append((uid, run))
            self._apply_style_updates(targets, target_styles)
            self.history.position += 1 if redo else -1
            self.dirty = True
            self.undo_changed_data = False
            self.undo_style_uids = tuple(target_styles.keys())
            return None, []
        if isinstance(change, InfoPasteChange):
            expected, target = ((change.original, change.imported) if redo else (change.imported, change.original))
            uid = change.imported.uid
            current = self.info_sheets.get(uid)
            # Opening the Info sheet can change its selection, which is not an edit.
            if current and expected:
                expected = replace(expected, selection=current.selection)
                if target:
                    target = replace(target, selection=current.selection)
            if current != expected:
                raise ValueError(qt("qt.paste_info_changed"))
            sheets, context = self._paste_context(change.title, uid, target)
            dataset = self.tables[change.title]
            old_context, dataset.info = dataset.info, context
            try:
                self.history.apply(self.tables, redo=redo)
            except Exception:
                dataset.info = old_context
                raise
            self.info_sheets = sheets
        else:
            change = self.history.apply(self.tables, redo=redo)
        if change is None:
            return None, None
        dataset = self.tables[change.title]
        if dataset.source_link is not None and self.path is not None:
            dataset.source_link = dataset.source_link.with_relative(_project_target(self.path).parent)
        self.source_link_checks.pop(change.title, None)
        self.dirty = True
        # False for colours and number formats: the window can refresh the open grid in place.
        self.undo_changed_data = change.before.data_changed(change.after)
        if change.before.table_format != change.after.table_format:
            previous = change.before if redo else change.after
            now = {token: name for name, token in current_ids(dataset.raw).items()}
            rename = {name: now[token] for name, token in current_ids(previous.raw).items()
                      if token in now and name != now[token]}
            self._sync_xy_column_rename(change.title, rename, converting_y=True)
        self.update_linked_tables()  # Number formats are undone too, and a linked table shows them.
        if self.undo_changed_data:
            return change.title, self.table_runs(change.title)
        graphs = self.worksheet_title_graphs(change.title, change.before.worksheet_titles,
                                             change.after.worksheet_titles)
        return change.title, graphs


def _with_spans(raw):
    """``raw`` with its row identities written down (a link always names them)."""
    if ROW_SPANS in raw.attrs:
        return raw
    copy_ = raw.copy(deep=False)
    copy_.attrs = dict(raw.attrs)
    copy_.attrs[ROW_SPANS] = current_spans(raw)
    return copy_


def _styled_rows(styles, rows, length):
    if not styles:
        return 0
    mask = np.zeros(length, dtype=bool)
    for column in styles.runs.values():
        for start, stop, _ in column:
            mask[max(0, start):min(length, stop)] = True
    return int(mask[sorted(rows)].sum())


def _count_tokens(value, tokens):
    """How many records of a graph style point at one of the worksheet row ``tokens`` (styled or labelled points)."""
    if isinstance(value, dict):
        own = 1 if value.get("row_token") in tokens else 0
        return own + sum(_count_tokens(item, tokens) for key, item in value.items() if key != "row_token")
    if isinstance(value, (list, tuple)):
        return sum(_count_tokens(item, tokens) for item in value)
    return 0


def reorder_rows_allowed(dataset):
    return not (stored_legacy_view(dataset)
                or dataset.table_format == EDITABLE_LEGACY_XY
                or dataset.table_format in EDITABLE_LEGACY_FIXED_VALUES)


def _remap_row_metadata(dataset, remap):
    if dataset.excluded:
        dataset.excluded = {(new_row, col) for row, col in dataset.excluded
                            if (new_row := remap(row)) is not None}
    if dataset.cell_backgrounds:
        dataset.cell_backgrounds = {(new_row, name): color
                                    for (row, name), color in dataset.cell_backgrounds.items()
                                    if (new_row := remap(row)) is not None}
    if dataset.row_heights:
        dataset.row_heights = {new_row: height for row, height in dataset.row_heights.items()
                               if (new_row := remap(row)) is not None}


def _persist_links(runs, tables, *, pinned=()):
    """Write the identity, source and name of every analysis into the tables that store its recipe: on the live
    project before Save, on a detached copy for a recovery copy."""
    linked = {run.uid for run in runs if run.source is not None}
    for run in runs:
        if run.slot < 0:
            continue
        dataset = tables[run.title]
        if linked or run.uid in pinned or run.slot in dataset.analysis_ids or run.slot in dataset.result_conditional_formats:
            dataset.analysis_ids[run.slot] = run.uid
        if run.source is not None:
            dataset.analysis_sources[run.slot] = run.source
        else:
            dataset.analysis_sources.pop(run.slot, None)
        if run.label is not None:
            dataset.analysis_labels[run.slot] = run.label
        else:
            dataset.analysis_labels.pop(run.slot, None)


def tr_formula_only():
    return "Calculated columns are changed with Formula."
