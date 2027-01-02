"""The analysis dialog, built from the field specification of ``analisi.workbench.METHODS``.

Each analysis declares its fields as column roles, choices, flags, numbers or text. The Qt dialog
renders every declared field directly: Variables holds the column roles, Options the rest. The few
compound editors of the classic dialog (pair lists, profiles, term pickers…) keep the value of the
analysis being edited, or the engine default for a new one.
"""
from copy import deepcopy
from re import findall
from unicodedata import combining, normalize

import numpy as np
from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QFrame, QGroupBox, QHBoxLayout,
                               QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit,
                               QScrollArea, QSizePolicy, QSpacerItem, QSpinBox, QSplitter, QTableWidget, QTableWidgetItem, QTabWidget, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget, QHeaderView, QAbstractItemView)

from analisi.rm_sphericity import MATCHING, SUMMARY as REPEATED_SUMMARY
from analisi.anova_marginal_means import CONFIDENCE as MEANS_CONFIDENCE
from analisi.anova_marginal_means import FACTOR_LIST as MEANS_FACTOR_LIST, FACTORS as MEANS_FACTORS
from analisi.anova_marginal_means import OVERALL as MEANS_OVERALL, PANEL as MEANS_PANEL
from analisi.anova_planned_contrasts import ALPHA as CONTRAST_ALPHA, CONTRAST_LIST, CORRECTION as CONTRAST_CORRECTION
from analisi.anova_planned_contrasts import FACTOR_LIST as CONTRAST_FACTOR_LIST
from analisi.anova_covariates import PANEL as COVARIATE_PANEL
from analisi import linear_departure, linear_replicates
from analisi import ancova_conditional, anova_diagnostics
from analisi import anova_grouped_plot as anova_grouped
from analisi.anova_terms import TERM_LIST
from analisi import auc_series, auc_uncertainty, curve_pipeline, curve_pipeline_dialog
from analisi import ellipse_workbench, pca_graphs, pca_overlays
from analisi import lognormal_tests, regression_range, result_display, ttest_options
from analisi import linear_diagnostics as linear_fit
from analisi.custom_fit import CUSTOM_EQUATION, DEFAULT_EQUATION, EQUATION_TEXT, EXAMPLE_PARAMETERS
from analisi.data import decimal_comma
from analisi.variable_types import VARIABLE_TYPES, inferred_type
from analisi import (
    cluster_silhouette,
    cohen_kappa as kappa,
    cox_exact,
    cox_intervals,
    cox_intervals_catalog,
    cox_intervals_labels,
    cox_strata,
    cox_outputs,
    interaction_plot_catalog,
    mosaic_plot_catalog,
    alluvial_plot_catalog,
    set_intersections_catalog,
    calendar_heatmap_catalog,
    marginal_scatter_catalog,
    raincloud_plot_catalog,
    ridgeline_plot as ridgeline_engine,
    waterfall_plot_catalog,
)
from analisi import cohen_kappa_options as kappa_text, cohen_kappa_workbench as kappa_form
from analisi import extract_rearrange as extraction
from analisi.deming import PAIRED as DEMING_PAIRED
from analisi.deming import check_dialog as check_deming, format_error as deming_error, prune_paired as prune_deming
from analisi.passing_bablok import METHOD as PASSING_BABLOK
from analisi.passing_bablok import check_dialog as check_passing, format_error as passing_error
from analisi.cluster_consensus import KL_SCALING
from analisi.field_error import FieldError
from analisi.parameter_intervals import REPORT_LOG_IC50, has_ic50
from analisi.replicate_fit import MERGE_REPLICATES, replicate_groups
from analisi.hierarchical_gap import GAP_DATA, GAP_OPTIONS, GAP_PLOT
from analisi.hierarchical_linkage import HEIGHT_CUT_RULE
from analisi.hierarchical_workbench import (ALL_TREES, CLUSTERED_DATA_PLOT, DIRECTIONS as HIERARCHY_DIRECTIONS, DISTANCE_MAPS, HIERARCHICAL_TABS,
                                           GROUP_NUMBERING, HIERARCHY_GRAPH, LINKED_GRAPHS as HIERARCHY_LINKED,
                                           LINKED_GRAPH_TYPES, MERGE_ORDER, NUMBERED_ROWS, PROJECTION_FIELDS,
                                           SCALE_AVAILABLE, TREE_AXIS, check_hierarchical_options, check_hierarchy_view,
                                           hierarchy_projection_choices, hierarchy_scatter_has_xy,
                                           saved_hierarchical_options)
from analisi import brunner_munzel, jonckheere_terpstra as jonckheere, kmeans_options, kmeans_reports, mean_permutation, mood_median, yuen
from analisi import page_ordered as page_engine
from analisi import mean_permutation_options as permutation_text
from analisi import nonlinear_calibration as calibration
from analisi import ordinal_logit as ordinal
from analisi import paired_proportions as paired
from analisi import nominal_paired as nominal
from analisi import skillings_mack as skillings
from analisi import quade
from analisi import variance_assumptions
from analisi import contingency as trend_table
from analisi import van_elteren
from analisi import anderson_darling, ansari_bradley, lepage
from analisi import rosner_esd as rosner
from analisi import cochran_q as cochran
from .anderson_darling_dialog import PairList
from .hierarchy_cuts import AxisCut
from .cluster_choices import KMEANS_ROWS, HIERARCHY_ROWS, SCALE_DETAILS, ClusterChoices
from .kmeans_plot_choice import PlotExample
from .kmeans_seed import SeedEditor
from . import analysis_defaults, kmeans_preferences
from . import cochran_q_dialog
from . import cox_intervals_dialog
from . import jonckheere_terpstra_dialog as jt_dialog
from . import page_ordered_dialog as page_dialog
from . import nominal_paired_dialog as nominal_dialog
from . import skillings_mack_dialog as skillings_dialog
from . import quade_dialog
from . import rosner_esd_dialog as rosner_dialog
from analisi import missing_patterns
from . import missing_patterns_dialog
from analisi import parallel_coordinates
from . import parallel_coordinates as parallel_binding
from analisi import alluvial_plot
from . import alluvial_plot as alluvial_binding
from analisi import set_intersections
from . import set_intersections as set_intersections_binding
from analisi import calendar_heatmap
from . import calendar_heatmap as calendar_binding
from analisi import marginal_scatter
from . import marginal_scatter as marginal_scatter_binding
from analisi import fleiss_kappa as fleiss
from . import fleiss_kappa_dialog
from analisi import krippendorff_alpha as kripp
from . import krippendorff_alpha_dialog
from analisi import lin_ccc
from . import lin_ccc_dialog
from analisi import factor_analysis as efa
from . import factor_analysis_dialog
from analisi.paired_graphs import TTEST_PLOTS
from analisi import hodges_lehmann, rank_graphs, rank_tests, wilcoxon_walsh
from analisi.variance_ratio import SHOW as TTEST_VARIANCE
from analisi import mcnemar_power, monte_carlo, plot_function, power_plan, rmst, transpose_xy
from analisi import rmst_dialog, rmst_workbench as rmst_form
from analisi import tolerance_intervals as tolerance
from analisi import weibull_aft as weibull
from analisi import weibull_aft_workbench as weibull_form
from analisi.grid_headings import xy_source_roles
from analisi import bubble as bubble_engine
from analisi import bubble_style as bubble_style_engine
from analisi.i18n import active_language, config_path, load_preferences, save_preferences, tr, translate_message, ui
from analisi import partial_correlation
from analisi.correlation_matrix import CORRELATION_MATRIX
from analisi.scatter_matrix import GRAPH_FIELD, GRAPH_HEATMAP, GRAPH_NONE, GRAPH_SCATTER, validate_scatter_variables
from analisi.select_transform import SELECT_TRANSFORM, check_options as check_select_transform
from analisi import xy_summary, xy_transform
from .xy_coefficients import SeriesCoefficients
from analisi.category_graphs import (BAR_BLOCK_PLACEMENTS, BAR_DIRECTION, BARS as GROUPED_BARS, GROUPED_GRAPH,
                                     GROUPED_SERIES_COMPATIBLE_STYLES,
                                     INTERVAL_DIRECTION, POINTS as GROUPED_POINTS, RANGE as GROUPED_RANGE,
                                     SERIES_BOUNDARY_SPACING, SERIES_PLACEMENT, SERIES_STYLE,
                                     STACKED_PLACEMENTS, SUMMARIES, has_series_style_overrides)
from analisi.grouped_series_catalog import translate_grouped_error
from analisi.xy_series import X_DISTANCE, XY_METHOD, check_xy_options, retain_recipe_options
from analisi import weighted_logrank
from analisi.survival_input import (PAIRWISE_CORRECTION, PAIRWISE_FIELDS, PAIRWISE_SCOPE, PAIRWISE_PAIR_LIST,
                                     pairwise_corrections, pairwise_scope)
from analisi.summary_twoway import METHOD as SUMMARY_TWOWAY
from analisi import summary_twoway
from analisi.ar1 import VISIT_ORDER, format_error as mixed_error
from analisi.repeated_workbench import check_mixed_options
from analisi.workbench import (CLASSIC_RESPONSES, GROUP_CHOICE, GROUPS, METHODS, MULTIPLE, OPTIONAL,
                               OPTIONAL_MULTIPLE, TEXT, check_survival_options, classic_roles)
from analisi.stats import GEOMETRIC_REPORT, SUMMARY_FORMAT, summary_confidence, summary_fields

from . import (ancova_panels, anova_covariates, anova_model, ellipse_groups, global_catalog, global_fit, logistic_validation, marginal_means,
                planned_contrasts)
from . import coefficient_links, ols_compare_panel
from analisi import ols_compare
from . import kmeans_stability as stability_options
from . import bland_altman_repeated as repeated_agreement
from . import rm_sphericity_dialog as sphericity_options
from . import icc as icc_binding
from . import ecdf_graph as ecdf_binding
from . import interaction_plot as interaction_binding
from . import precision_recall as precision_options
from . import raincloud_plot as raincloud_binding
from . import ridgeline_plot as ridgeline_binding
from . import pareto_plot as pareto_binding
from . import mosaic_plot as mosaic_binding
from . import waterfall_plot as waterfall_binding
from . import reshape_long_wide as reshape_editor
from . import pivot_table as pivot_editor
from . import select_transform as select_editor
from . import standard_curve as calibration_options
from . import distance_correlation_dialog
from . import permanova_dialog
from . import sign_test_dialog
from . import cramer_von_mises_dialog
from . import pitman_morgan_dialog
from . import mann_kendall_dialog
from . import cmh_strata_dialog
from . import control_chart_dialog
from . import gage_rr_dialog
from . import process_capability_dialog
from . import replicate_traces_dialog
from . import dumbbell_plot as dumbbell_dialog
from . import ternary_plot as ternary_dialog
from . import manova_dialog
from . import pcoa_dialog
from . import kmedoids_dialog
from . import permanova_factorial_dialog
from . import pls_dialog
from . import ridge_dialog
from . import ridge_logit_dialog
from . import elastic_net_dialog
from . import enet_logit_dialog
from . import huber_dialog
from . import theil_sen_dialog
from . import lda_dialog, qda_dialog, rda_dialog
from . import (canonical_dialog, fine_gray_dialog, firth_dialog, hurdle_dialog, meta_regression_dialog,
               multinomial_dialog, quantile_dialog,
               time_roc_compare_dialog, time_roc_dialog)
from analisi import meta_regression as metareg
from . import kmeans_new_observations_dialog, meta_subgroups_dialog, pca_supplementary_dialog
from . import meta_cumulative_dialog
from . import cox_validation_dialog
from . import worksheet_join as join_editor
from . import kappa_options, ordinal_options, permutation_options, rmst_options, survival_pairs, weibull_options
from .function_curves import FunctionCurves
from .transpose_sets import TransposeSets
from .labels import choice_label, field_label, method_label
from .mixed_covariance import VisitOrder, attach as attach_mixed_covariance
from .predictor_profiles import Profiles
from .strings import qt
from .theme import fit_dialog

try:  # Optional helpers: the dialog still works if a later refactor moves them.
    from analisi.hierarchical_workbench import hierarchy_view_available
except Exception:  # pragma: no cover
    def hierarchy_view_available(_frame):
        return True

try:
    from analisi.custom_fit import PARAMETER_LIST
except Exception:  # pragma: no cover
    PARAMETER_LIST = "Parameter list"

CATEGORY_ROLES = {"Group", "Rows", "Columns", "Subject", "Row label", "Row factor variable",
                  "Column factor variable", "Row (treatment) variable", "Column (outcome) variable",
                  "X categories", "Y categories", "X factor", "Series factor"}
VARIABLE_KINDS = (None, OPTIONAL, MULTIPLE, OPTIONAL_MULTIPLE)
PLANNED_PANEL_FIELDS = {CONTRAST_CORRECTION, CONTRAST_ALPHA}
MEANS_PANEL_FIELDS = {MEANS_FACTORS, MEANS_OVERALL, MEANS_CONFIDENCE, ancova_conditional.VALUES}
ANCOVA_PANELS = (ancova_conditional.SLOPE_PANEL, ancova_conditional.PROFILE_PANEL)
ANCOVA_PANEL_FIELDS = {*ancova_conditional.SLOPE_KEYS[1:], *ancova_conditional.PROFILE_KEYS[1:]}


def _text_defaults(method):
    """Defaults the classic dialog types into text fields (status codes, colours)."""
    defaults = {}
    try:
        if method == "Kaplan–Meier survival":
            from analisi.survival_input import STATUS_DEFAULTS
            defaults.update(STATUS_DEFAULTS)
        elif method == "Cox regression":
            from analisi.cox_outputs import STATUS_DEFAULTS
            defaults.update(STATUS_DEFAULTS)
        elif method == "Prune rows":
            defaults["X threshold"] = "0"
        else:
            from analisi.competing_risks_workbench import COMPETING_RISKS, DEFAULTS
            if method == COMPETING_RISKS:
                defaults.update(DEFAULTS)
            from analisi.heatmap import GRADIENT_COLORS, HEAT_MAP
            if method == HEAT_MAP:
                defaults.update(GRADIENT_COLORS)
                from analisi.heatmap_cell_labels import CELL_LABEL_COLOR, DEFAULT_LABEL_COLOR
                defaults[CELL_LABEL_COLOR] = DEFAULT_LABEL_COLOR
            if method == bubble_engine.BUBBLE:
                defaults[bubble_engine.FIXED_COLOR] = bubble_engine.DEFAULT_FIXED_COLOR
                defaults[bubble_engine.MISSING_COLOR] = bubble_engine.DEFAULT_MISSING_COLOR
    except Exception:  # pragma: no cover - defaults are a convenience only
        pass
    return defaults


class ParameterTable(QTableWidget):
    """Name, start, lower, upper and fixed of each parameter of a user-defined equation."""

    HEADERS = ("name", "start", "lower", "upper", "fixed")

    def __init__(self, records, parent=None):
        super().__init__(0, len(self.HEADERS), parent)
        self.setHorizontalHeaderLabels([field_label(name.capitalize()) for name in self.HEADERS])
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.verticalHeader().setVisible(False)
        self.setMinimumHeight(150)
        for record in records or ():
            self.add(record)
        self.add({})
        self.itemChanged.connect(self._grow)

    def add(self, record):
        row = self.rowCount()
        self.insertRow(row)
        for column, key in enumerate(self.HEADERS[:4]):
            value = record.get(key)
            self.setItem(row, column, QTableWidgetItem("" if value is None else str(value)))
        fixed = QTableWidgetItem()
        fixed.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
        fixed.setCheckState(Qt.CheckState.Checked if record.get("fixed") else Qt.CheckState.Unchecked)
        self.setItem(row, 4, fixed)

    def _grow(self, item):
        if item.row() == self.rowCount() - 1 and item.column() == 0 and item.text().strip():
            self.blockSignals(True)
            self.add({})
            self.blockSignals(False)

    def values(self):
        def number(text):
            text = (text or "").strip()
            if not text:
                return None
            try:
                return float(decimal_comma(text))
            except ValueError:
                raise FieldError("Parameters", f"{text} is not a number.") from None

        records = []
        for row in range(self.rowCount()):
            name = (self.item(row, 0).text() if self.item(row, 0) else "").strip()
            if not name:
                continue
            start = number(self.item(row, 1).text() if self.item(row, 1) else "")
            records.append({"name": name, "start": 1.0 if start is None else start,
                            "lower": number(self.item(row, 2).text() if self.item(row, 2) else ""),
                            "upper": number(self.item(row, 3).text() if self.item(row, 3) else ""),
                            "fixed": self.item(row, 4).checkState() == Qt.CheckState.Checked})
        return records


class _AcceptOnReturn(QListWidget):
    """A check list that leaves Return and Enter for the dialog's default button."""

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            event.ignore()
            return
        super().keyPressEvent(event)


class AnalysisDialog(QDialog):
    def __init__(self, parent, frame, *, current=None, initial_method=None, only=None, error=None, error_field=None,
                 join_sources=None, join_left=None, xy_left_scale="linear", graph_type_source=None):
        super().__init__(parent)
        if (show_shortcuts := getattr(parent, "show_shortcuts", None)) is not None:
            QShortcut(QKeySequence("F1"), self, activated=show_shortcuts)
        # Join worksheets by key: the other data sheets with their columns, and the title of the left one.
        self.join_sources, self.join_left = join_sources, join_left
        self.join = None
        self.multinomial = None
        self.firth = None
        self.quantile = None
        self.hurdle = None
        self.canonical = None
        self.pls = None
        self.ridge = None
        self.ridge_logit = None
        self.elastic_net = None
        self.enet_logit = None
        self.huber = None
        self.theil_sen = None
        self.lda = None
        self.distance_correlation = None
        self.permanova = None
        self.sign_test = None
        self.cramer_von_mises = None
        self.pitman_morgan = None
        self.mann_kendall = None
        self.cmh_strata = None
        self.control_chart = None
        self.gage_rr = None
        self.process_capability = None
        self.replicate_traces = None
        self.dumbbell = None
        self.ternary = None
        self.manova = None
        self.pcoa = None
        self.kmedoids = None
        self.permanova_factorial = None
        self.fine_gray = None
        self.cox_intervals_note = None
        self.time_roc = None
        self.pca_supplementary = None
        self.meta_subgroups = None
        self.meta_cumulative = None
        self.kmeans_new = None
        self.cox_validation = None
        self.graph_type_source = graph_type_source
        self.setWindowTitle(qt("qt.graph_type_title" if graph_type_source else "qt.analysis_title"))
        self.data = frame
        self.xy_left_scale = xy_left_scale
        self.current = current
        self.only = {only} if isinstance(only, str) else set(only) if only else None
        self.result = None
        self.controls = {}
        self.rows = {}
        self.hidden = set()  # fields the current choices hide: left out of options()
        self.anova = None  # Multifactor ANOVA bindings (trama_qt.anova_model)
        self.stability = None  # K-means stability bindings (trama_qt.kmeans_stability)
        self.repeated = None  # Bland–Altman for repeated pairs (trama_qt.bland_altman_repeated)
        self.sphericity = None  # Repeated measures ANOVA sphericity correction (trama_qt.rm_sphericity_dialog)
        self.icc = None  # Intraclass correlation (trama_qt.icc)
        self.ecdf = None  # Empirical cumulative distribution (trama_qt.ecdf_graph)
        self.interaction = None  # Two-factor interaction plot (trama_qt.interaction_plot)
        self.precision = None  # Precision–recall curve (trama_qt.precision_recall)
        self.raincloud = None  # Raincloud plot (trama_qt.raincloud_plot)
        self.ridgeline = None  # Ridgeline plot (trama_qt.ridgeline_plot)
        self.pareto = None  # Pareto plot (trama_qt.pareto_plot)
        self.mosaic = None  # Mosaic plot (trama_qt.mosaic_plot)
        self.alluvial = None  # Alluvial plot (trama_qt.alluvial_plot)
        self.set_intersections = None  # Set intersections (trama_qt.set_intersections)
        self.calendar = None  # Calendar heat map (trama_qt.calendar_heatmap)
        self.marginal_scatter = None  # Scatter plot with marginal histograms (trama_qt.marginal_scatter)
        self.parallel = None  # Parallel coordinates (trama_qt.parallel_coordinates)
        self.waterfall = None  # Individual response waterfall (trama_qt.waterfall_plot)
        self.calibration = None  # Standard-curve calibration (trama_qt.standard_curve)
        self.reshape = None  # Reshape long and wide editor (trama_qt.reshape_long_wide)
        self.pivot = None  # Pivot table editor (trama_qt.pivot_table)
        selected = current[0] if current else initial_method
        internal = {anova_grouped.METHOD, anova_diagnostics.METHOD}
        self.method = selected if selected in METHODS or selected in internal else None
        if self.method is None:
            self.method = self._first_method()
        if self.only == {kmeans_reports.PARTITION_GRAPH}:
            fit_dialog(self, 620, 340)
        elif self.only == {xy_transform.METHOD}:
            fit_dialog(self, 690, 480)
        elif self.only == {anova_diagnostics.METHOD}:
            fit_dialog(self, 560, 320)
        else:
            fit_dialog(self, 940, 640)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 14, 14, 12)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        outer.addWidget(splitter, 1)

        picker = QWidget()
        picker_layout = QVBoxLayout(picker)
        picker_layout.setContentsMargins(0, 0, 8, 0)
        find_method = qt("qt.find_graph_type" if graph_type_source else "qt.find_analysis")
        self.query = QLineEdit()
        self.query.setAccessibleName(find_method)
        self.query.setPlaceholderText(find_method)
        self.query.setClearButtonEnabled(True)
        self.query.textChanged.connect(self.fill_methods)
        picker_layout.addWidget(self.query)
        self.methods = QTreeWidget()
        self.methods.setHeaderHidden(True)
        self.methods.setRootIsDecorated(False)
        self.methods.setIndentation(10)
        self.methods.currentItemChanged.connect(self._picked)
        picker_layout.addWidget(self.methods, 1)
        splitter.addWidget(picker)

        workspace = QWidget()
        work_layout = QVBoxLayout(workspace)
        work_layout.setContentsMargins(8, 0, 0, 0)
        self.heading = QLabel()
        self.heading.setObjectName("pageTitle")
        self.heading.setWordWrap(True)
        work_layout.addWidget(self.heading)
        self.banner = QLabel()
        self.banner.setObjectName("errorBanner")
        self.banner.setWordWrap(True)
        self.error_field = error_field
        self.banner.setVisible(bool(error))
        if error:
            self.banner.setText(self._message(error, error_field))
        work_layout.addWidget(self.banner)
        self.tabs = QTabWidget()
        work_layout.addWidget(self.tabs, 1)
        splitter.addWidget(workspace)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([280, 640])

        buttons = QDialogButtonBox()
        run_label = qt("qt.apply_graph_type" if graph_type_source else "qt.run")
        if self.method == anova_diagnostics.METHOD:
            run_label = ui("Apply")
        self.run_button = buttons.addButton(run_label, QDialogButtonBox.ButtonRole.AcceptRole)
        self.run_button.setDefault(True)
        buttons.addButton(qt("qt.cancel"), QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)

        self.fill_methods()
        self.configure_fields()
        if error and self.stability is not None:  # engine errors reopen here; word them in the active language
            self.banner.setText(self.stability.message(error))
        if error and self.repeated is not None:  # engine errors reopen here; word them in the active language
            self.banner.setText(self.repeated.message(error))
        if error and self.sphericity is not None:  # engine errors reopen here; word them in the active language
            self.banner.setText(self.sphericity.message(error, error_field))
        if error and self.icc is not None:  # engine errors reopen here; word them in the active language
            self.banner.setText(self.icc.message(error))
        if error and self.ecdf is not None:
            self.banner.setText(self.ecdf.message(error))
        if error and self.interaction is not None:
            self.banner.setText(self.interaction.message(error))
        if error and self.precision is not None:
            self.banner.setText(self.precision.message(error))
        if error and self.raincloud is not None:
            self.banner.setText(self.raincloud.message(error))
        if error and self.pareto is not None:
            self.banner.setText(self.pareto.message(error))
        if error and self.mosaic is not None:
            self.banner.setText(self.mosaic.message(error))
        if error and self.alluvial is not None:
            self.banner.setText(self.alluvial.message(error))
        if error and self.set_intersections is not None:
            self.banner.setText(self.set_intersections.message(error))
        if error and self.calendar is not None:
            self.banner.setText(self.calendar.message(error))
        if error and self.marginal_scatter is not None:
            self.banner.setText(self.marginal_scatter.message(error))
        if error and self.parallel is not None:
            self.banner.setText(self.parallel.message(error))
        if error and self.waterfall is not None:
            self.banner.setText(self.waterfall.message(error))
        if error and self.calibration is not None:
            self.banner.setText(self.calibration.message(error))
        if error and self.method == "Friedman":
            self.banner.setText(self._message(error, error_field))
        if error_field:
            if self.anova is not None and error:  # engine errors reopen here; word them in the active language
                self.banner.setText(self.anova.message(FieldError(error_field, str(error))))
            self.focus_field(error_field, error)
        if self.only and len(self.only) == 1:
            splitter.widget(0).setVisible(False)

    # -- method list -----------------------------------------------------------------------------
    def _offered(self, name):
        if self.only and name not in self.only:
            return False
        if name == kmeans_reports.MODEL_GRAPH:
            return name == self.method or kmeans_reports.model_plot_available(self.data)
        if name == kmeans_reports.PARTITION_GRAPH:
            return name == self.method or kmeans_reports.partition_plot_available(self.data)
        if name == pcoa_dialog.plot.ORDINATION_METHOD:
            return name == self.method or pcoa_dialog.graph_available(self.data)
        if name == kmedoids_dialog.plot.ASSIGNMENT_METHOD:
            return name == self.method or kmedoids_dialog.graph_available(self.data)
        return name != HIERARCHY_GRAPH or name == self.method or hierarchy_view_available(self.data)

    def _first_method(self):
        for methods in GROUPS.values():
            for name in methods:
                if name in METHODS and self._offered(name):
                    return name
        return next(iter(METHODS))

    def fill_methods(self):
        search = self.query.text().strip().casefold()
        self.methods.blockSignals(True)
        self.methods.clear()
        selected = None
        for group, methods in GROUPS.items():
            matches = [name for name in methods if name in METHODS and self._offered(name)
                       and any(search in caption.casefold()
                               for caption in (name, group, method_label(name), method_label(group)))]
            if not matches:
                continue
            folder = QTreeWidgetItem([method_label(group)])
            folder.setFlags(Qt.ItemFlag.ItemIsEnabled)
            font = folder.font(0)
            font.setBold(True)
            folder.setFont(0, font)
            self.methods.addTopLevelItem(folder)
            for name in matches:
                item = QTreeWidgetItem([method_label(name)])
                item.setData(0, Qt.ItemDataRole.UserRole, name)
                folder.addChild(item)
                if name == self.method:
                    selected = item
            folder.setExpanded(True)
        if selected is not None:
            self.methods.setCurrentItem(selected)
            self.methods.scrollToItem(selected)
        self.methods.blockSignals(False)

    def _picked(self, item, _previous=None):
        name = item.data(0, Qt.ItemDataRole.UserRole) if item is not None else None
        if name in METHODS and name != self.method:
            self.method = name
            self.banner.setVisible(False)
            self.error_field = None
            self.configure_fields()

    # -- fields ----------------------------------------------------------------------------------
    def _add_deming_paired(self, form, saved):
        """The paired comparison is a Qt option. The classic dialog does not grow a control for it."""
        caption = QLabel(field_label(DEMING_PAIRED))
        caption.setWordWrap(True)
        caption.setMinimumWidth(150)
        caption.setMaximumWidth(230)
        box = QCheckBox()
        box.setObjectName("deming-paired")
        box.setChecked(bool(saved.get(DEMING_PAIRED, False)))
        note = QLabel(tr("deming.note.paired"))
        note.setObjectName("deming-paired-note")
        note.setWordWrap(True)
        form.insertRow(0, note)
        form.insertRow(0, caption, box)
        self.deming_paired_note = note
        self.controls[DEMING_PAIRED] = (False, box)
        self.rows[DEMING_PAIRED] = (caption, box, form)

    def _hodges_group_names(self):
        """First and second Mann–Whitney groups in order of appearance, or empty names."""
        response = self.controls.get("Response", (None, None))[1]
        group = self.controls.get("Group", (None, None))[1]
        if response is None or group is None:
            return "", ""
        response_name, group_name = response.currentData(), group.currentData()
        if not response_name or not group_name or response_name == group_name:
            return "", ""
        if response_name not in self.data.columns or group_name not in self.data.columns:
            return "", ""
        try:
            from analisi.stats import complete
            data = complete(self.data, [response_name], [group_name])
        except (ValueError, KeyError, TypeError):
            return "", ""
        labels = list(dict.fromkeys(data[group_name].tolist()))
        if len(labels) != 2:
            return "", ""
        return str(labels[0]), str(labels[1])

    def _saved(self):
        if not self.current or self.current[0] != self.method:
            if self.graph_type_source is None:
                return {}
            source_method, options = self.graph_type_source
            source_fields = METHODS[source_method]
            return {field: options[field] for field, kind in METHODS[self.method].items()
                    if kind in VARIABLE_KINDS and field in options and field in source_fields
                    and source_fields[field] == kind}
        saved = dict(self.current[1])
        if self.method == CORRELATION_MATRIX and GRAPH_FIELD not in saved and "R² heat map" in saved:
            saved[GRAPH_FIELD] = GRAPH_HEATMAP if saved["R² heat map"] else GRAPH_NONE
        if self.method == anova_grouped.METHOD:
            return anova_grouped.plot_options(saved)
        if self.method in kmeans_options.METHODS:
            saved = kmeans_options.saved_scaling(saved)
        if self.method == "Hierarchical clustering":
            saved = saved_hierarchical_options(saved)
        if self.method in CLASSIC_RESPONSES:
            saved = {**saved, **classic_roles(self.method, saved)}
        return saved

    def _add_default_checkbox(self, section, label, form):
        box = QCheckBox(qt(label))
        box.setObjectName(section)
        form.addRow(box)
        self.remember_defaults[section] = box
        self.rows[section] = box, box, form
        box.toggled.connect(lambda _checked: self.clear_field_error(section))

    def configure_fields(self):
        heading = (tr(anova_diagnostics.GRAPH_CHOICE_KEYS[anova_diagnostics.GRAPH_QQ])
                   if self.method == anova_diagnostics.METHOD else method_label(self.method))
        self.heading.setText(heading)
        self.tabs.clear()
        self.controls.clear()
        self.rows.clear()
        self.hidden.clear()
        self.remember_defaults = {}
        self.ellipse_groups = None
        self.anova = None
        self.stability = None
        self.repeated = None
        self.sphericity = None
        self.icc = None
        self.ecdf = None
        self.interaction = None
        self.precision = None
        self.raincloud = None
        self.ridgeline = None
        self.pareto = None
        self.mosaic = None
        self.alluvial = None
        self.set_intersections = None
        self.calendar = None
        self.marginal_scatter = None
        self.parallel = None
        self.waterfall = None
        self.calibration = None
        self.reshape = None
        self.pivot = None
        self.join = None
        self.multinomial = None
        self.firth = None
        self.quantile = None
        self.hurdle = None
        self.canonical = None
        self.pls = None
        self.ridge = None
        self.ridge_logit = None
        self.elastic_net = None
        self.enet_logit = None
        self.huber = None
        self.theil_sen = None
        self.lda = None
        self.distance_correlation = None
        self.permanova = None
        self.sign_test = None
        self.cramer_von_mises = None
        self.pitman_morgan = None
        self.mann_kendall = None
        self.cmh_strata = None
        self.control_chart = None
        self.gage_rr = None
        self.process_capability = None
        self.replicate_traces = None
        self.dumbbell = None
        self.ternary = None
        self.manova = None
        self.pcoa = None
        self.kmedoids = None
        self.permanova_factorial = None
        self.fine_gray = None
        self.cox_intervals_note = None
        self.time_roc = None
        self.pca_supplementary = None
        self.meta_subgroups = None
        self.meta_cumulative = None
        self.kmeans_new = None
        self.cox_validation = None
        self._rank_legacy_start = False
        pages, scrolls = {}, {}
        power_method = self.method == power_plan.METHOD
        paired_power = self.method == mcnemar_power.METHOD
        cox_method = self.method == cox_outputs.METHOD
        weibull_method = self.method == weibull.METHOD
        ordinal_method = self.method == ordinal.ORDINAL_LOGIT
        rmst_method = self.method == rmst.METHOD
        kappa_method = self.method == kappa.METHOD
        permutation_method = self.method == mean_permutation.METHOD
        yuen_method = self.method == yuen.METHOD
        brunner_method = self.method == brunner_munzel.METHOD
        mood_method = self.method == mood_median.METHOD
        jt_method = self.method == jonckheere.METHOD
        page_method = self.method == page_engine.METHOD
        nominal_method = self.method == nominal.METHOD
        skillings_method = self.method == skillings.METHOD
        quade_method = self.method == quade.METHOD
        ve_method = self.method == van_elteren.METHOD
        lepage_method = self.method == lepage.METHOD
        ansari_method = self.method == ansari_bradley.METHOD
        ad_method = self.method == anderson_darling.METHOD
        rosner_method = self.method == rosner.METHOD
        anova_method = self.method == "One-way ANOVA"
        trend_method = self.method == "Contingency table"
        metareg_method = self.method == metareg.METHOD
        cochran_method = self.method == cochran.METHOD
        missing_patterns_method = self.method == missing_patterns.METHOD
        alluvial_method = self.method == alluvial_plot.METHOD
        set_intersections_method = self.method == set_intersections.METHOD
        calendar_method = self.method == calendar_heatmap.METHOD
        marginal_method = self.method == marginal_scatter.METHOD
        parallel_method = self.method == parallel_coordinates.METHOD
        ridgeline_method = self.method == ridgeline_engine.METHOD
        fleiss_method = self.method == fleiss.METHOD
        kripp_method = self.method == kripp.METHOD
        lin_method = self.method == lin_ccc.METHOD
        efa_method = self.method == efa.METHOD
        page_specs = (("variables", ui("Design")), ("options", ui("Effect")), ("curve", ui("Curve"))) if (
            power_method or paired_power) else (
            ("variables", qt("qt.variables")), *global_fit.pages(self.method),
            *global_catalog.pages(self.method), *select_editor.pages(self.method),
            ("options", qt("qt.options")))
        survival_method = self.method == "Kaplan–Meier survival"
        lognormal_method = self.method == lognormal_tests.LOGNORMAL
        if survival_method:
            page_specs += (("survival-pairs", ui("Pairwise tests")),)
        hierarchy_method = self.method == "Hierarchical clustering"
        if hierarchy_method:
            page_specs = (("variables", ui("Data")), ("options", qt("qt.options")),
                          ("Output", ui("Output")), ("Graph", tr("nav.graphs")))
        kmeans_method = self.method in kmeans_options.METHODS
        if kmeans_method:
            page_specs = (("variables", ui("Data")), ("options", qt("qt.options")), ("Output", ui("Output")))
            if self.method == kmeans_options.SELECTION:
                page_specs += (("Graph", tr("nav.graphs")),)
            else:
                page_specs += ((kmeans_new_observations_dialog.PAGE, tr("kmeans.new.tab")),)
        if self.method in regression_range.METHODS:
            page_specs += (("range", ui(regression_range.TAB_TITLE)),)
        cox_fields = (cox_outputs.DIAGNOSTICS, cox_outputs.SCHOENFELD, *cox_outputs.FIT_DIAGNOSTICS,
                      cox_outputs.PH_TEST, cox_outputs.PH_TRANSFORM, cox_outputs.GRAPH, cox_outputs.GRAPH_TERM,
                      cox_outputs.X_AXIS)
        if cox_method:
            page_specs += (("diagnostics", ui("Diagnostics")), (cox_validation_dialog.PAGE, tr("coxval.field.tab")))
        if weibull_method:
            page_specs = tuple((key, tr(weibull_form.TAB_KEYS[name])) for key, name in (
                ("variables", "Data"), ("options", "Model"), ("predicted", "Predicted survival")))
        if ordinal_method:
            page_specs += (("profiles", tr("ord.tab.profiles")),)
        if rmst_method:
            page_specs = (("variables", tr(rmst_form.TAB_KEYS["Data"])),
                          ("options", tr(rmst_form.TAB_KEYS["Options"])))
        if kappa_method:
            page_specs = (("variables", tr(kappa_form.TAB_KEYS["Ratings"])),
                          ("options", tr(kappa_form.TAB_KEYS["Interval and graph"])))
        if fleiss_method:
            page_specs = (("variables", tr(fleiss.TAB_KEYS["Ratings"])),
                          ("options", tr(fleiss.TAB_KEYS["Interval and graph"])))
        if kripp_method:
            page_specs = (("variables", tr(kripp.TAB_KEYS["Ratings"])),
                          ("options", tr(kripp.TAB_KEYS["Interval and graph"])))
        if lin_method:
            page_specs = (("variables", tr(lin_ccc.TAB_KEYS["Methods"])),
                          ("options", tr(lin_ccc.TAB_KEYS["Interval and graph"])))
        if efa_method:
            page_specs = (("variables", tr(efa.TAB_KEYS["Variables"])), ("options", tr(efa.TAB_KEYS["Model"])),
                          (factor_analysis_dialog.PAGE, tr(efa.TAB_KEYS["Parallel analysis"])))
        if permutation_method:
            page_specs = (("variables", tr(mean_permutation.TAB_KEYS["Data"])),
                          ("options", tr(mean_permutation.TAB_KEYS["Test"])))
        if yuen_method:
            page_specs = (("variables", tr(yuen.TAB_KEYS["Data"])),
                          ("options", tr(yuen.TAB_KEYS["Test"])))
        if brunner_method:
            page_specs = (("variables", tr(brunner_munzel.TAB_KEYS["Data"])),
                          ("options", tr(brunner_munzel.TAB_KEYS["Test"])))
        if mood_method:
            page_specs = (("variables", tr(mood_median.TAB_KEYS["Data"])),
                          ("options", tr(mood_median.TAB_KEYS["Test"])))
        if jt_method:
            page_specs = (("variables", tr(jonckheere.TAB_KEYS["Data"])),
                          ("options", tr(jonckheere.TAB_KEYS["Test"])))
        if page_method:
            page_specs = (("variables", tr(page_engine.TAB_KEYS["Data"])),
                          ("options", tr(page_engine.TAB_KEYS["Test"])))
        if nominal_method:
            page_specs = (("variables", tr(nominal.TAB_KEYS["Data"])),
                          ("options", tr(nominal.TAB_KEYS["Test"])))
        if skillings_method:
            page_specs = (("variables", tr(skillings.TAB_KEYS["Data"])),
                          ("options", tr(skillings.TAB_KEYS["Test"])))
        if quade_method:
            page_specs = (("variables", tr(quade.TAB_KEYS["Data"])),
                          ("options", tr(quade.TAB_KEYS["Test"])))
        if ve_method:
            page_specs = (("variables", tr(van_elteren.TAB_KEYS["Data"])),
                          ("options", tr(van_elteren.TAB_KEYS["Test"])))
        if lepage_method:
            page_specs = (("variables", tr(lepage.TAB_KEYS["Data"])),
                          ("options", tr(lepage.TAB_KEYS["Test"])))
        if ansari_method:
            page_specs = (("variables", tr(ansari_bradley.TAB_KEYS["Data"])),
                          ("options", tr(ansari_bradley.TAB_KEYS["Options"])))
        if ad_method:
            page_specs = (("variables", tr(anderson_darling.TAB_KEYS["Data"])),
                          ("options", tr(anderson_darling.TAB_KEYS["Inference"])),
                          ("pairs", tr(anderson_darling.TAB_KEYS["Comparisons"])),
                          ("graph", tr(anderson_darling.TAB_KEYS["Graph"])))
        if rosner_method:
            page_specs = (("variables", tr(rosner.TAB_KEYS["Data"])),
                          ("options", tr(rosner.TAB_KEYS["Test"])))
        if self.method == "Multiple regression":
            page_specs = (*page_specs, ("lack-of-fit", tr("mlr.lof.tab")), ("compare", tr("mlr.cmp.tab")))
        if anova_method:
            page_specs = (*page_specs, ("diagnostics", tr("variance.assumptions.tab")))
        if self.method == anova_model.METHOD:
            page_specs = (*page_specs, ("diagnostics", tr("anova.diag.tab")), ("ancova", tr("ancova_ext.page")))
        if metareg_method:
            page_specs = tuple((key, tr(metareg.TAB_KEYS[name])) for key, name in (
                ("variables", "Data"), ("options", "Model"), ("profile", "Profile")))
        page_specs = (*page_specs, *meta_subgroups_dialog.page_specs(self.method),
                      *meta_cumulative_dialog.page_specs(self.method))
        partition_graph = self.method == kmeans_reports.PARTITION_GRAPH
        partition_axes = kmeans_reports.partition_plot_choices(self.data) if partition_graph else {}
        self.follow_partition_count = partition_graph and kmeans_reports.partition_plot_follows_count(self.data)
        partition_overlays = partition_graph and len(partition_axes["X"]) > 1
        hierarchy_overlays = self.method == HIERARCHY_GRAPH and hierarchy_scatter_has_xy(self.data)
        projections = hierarchy_projection_choices(self.data) if self.method == HIERARCHY_GRAPH else {}
        self.hierarchy_projection_fields = tuple(projections)
        if projections:
            page_specs += (("projection", ui("Coordinates")),)
        overlay_tabs = {}
        pca_method = self.method == pca_supplementary_dialog.engine.METHOD
        if pca_method:
            overlay_tabs = {
                "PCA overlays": (*pca_overlays.OPTIONS, "Center marker", "Center size"),
                "Fill and border": ellipse_workbench.ELLIPSE_TABS["Fill and border"],
            }
            page_specs += (("PCA overlays", tr("pca.overlays.tab")), ("Fill and border", ui("Fill and border")),
                           ("supplementary", tr("pca.supp.tab")))
        elif self.method == ellipse_groups.METHOD:
            overlay_tabs = ellipse_workbench.ELLIPSE_TABS
            page_specs += tuple((tab, ui(tab)) for tab in overlay_tabs)
        elif partition_overlays or hierarchy_overlays:
            overlay_tabs = {
                "Ellipse": (*ellipse_workbench.CLUSTER_OVERLAY_OPTIONS, "Center marker", "Center size"),
                "Fill and border": ellipse_workbench.ELLIPSE_TABS["Fill and border"],
            }
            page_specs += tuple((tab, ui(tab)) for tab in overlay_tabs)
        if self.method == multinomial_dialog.engine.METHOD:
            page_specs = (("variables", tr("mnl.tab.data")), ("options", tr("mnl.tab.model")),
                          ("prediction", tr("mnl.tab.prediction")), ("graph", tr("mnl.tab.graph")),
                          ("validation", tr("mnlval.field.tab")))
        if self.method == firth_dialog.engine.METHOD:
            page_specs = (("variables", tr("firth.tab.data")), ("options", tr("firth.tab.model")),
                          ("prediction", tr("firth.tab.prediction")), ("graph", tr("firth.tab.graph")))
        if self.method == quantile_dialog.engine.METHOD:
            page_specs = (("variables", tr("qr.tab.data")), ("options", tr("qr.tab.model")),
                          ("bootstrap", tr("qr.tab.bootstrap")), ("prediction", tr("qr.tab.prediction")),
                          ("graph", tr("qr.tab.graph")))
        if self.method == hurdle_dialog.engine.METHOD:
            page_specs = hurdle_dialog.page_specs()
        if self.method == canonical_dialog.engine.METHOD:
            page_specs = canonical_dialog.page_specs()
        if self.method == pls_dialog.engine.METHOD:
            page_specs = pls_dialog.page_specs()
        if self.method == ridge_dialog.engine.METHOD:
            page_specs = ridge_dialog.page_specs()
        if self.method == ridge_logit_dialog.engine.METHOD:
            page_specs = ridge_logit_dialog.page_specs()
        if self.method == elastic_net_dialog.engine.METHOD:
            page_specs = elastic_net_dialog.page_specs()
        if self.method == enet_logit_dialog.engine.METHOD:
            page_specs = enet_logit_dialog.page_specs()
        if self.method == huber_dialog.engine.METHOD:
            page_specs = huber_dialog.page_specs()
        if self.method == theil_sen_dialog.engine.METHOD:
            page_specs = theil_sen_dialog.page_specs()
        if self.method in (lda_dialog.engine.METHOD, qda_dialog.engine.METHOD, rda_dialog.engine.METHOD):
            page_specs = lda_dialog.page_specs()
        if self.method == distance_correlation_dialog.engine.METHOD:
            page_specs = distance_correlation_dialog.page_specs()
        if self.method == permanova_dialog.engine.METHOD:
            page_specs = permanova_dialog.page_specs()
        if self.method == sign_test_dialog.engine.METHOD:
            page_specs = sign_test_dialog.page_specs()
        if self.method == cramer_von_mises_dialog.engine.METHOD:
            page_specs = cramer_von_mises_dialog.page_specs()
        if self.method == pitman_morgan_dialog.engine.METHOD:
            page_specs = pitman_morgan_dialog.page_specs()
        if self.method == mann_kendall_dialog.engine.METHOD:
            page_specs = mann_kendall_dialog.page_specs()
        if self.method == cmh_strata_dialog.engine.METHOD:
            page_specs = cmh_strata_dialog.page_specs()
        if self.method == control_chart_dialog.engine.METHOD:
            page_specs = control_chart_dialog.page_specs()
        if self.method == gage_rr_dialog.engine.METHOD:
            page_specs = gage_rr_dialog.page_specs()
        if self.method == process_capability_dialog.engine.METHOD:
            page_specs = process_capability_dialog.page_specs()
        if self.method == replicate_traces_dialog.engine.METHOD:
            page_specs = replicate_traces_dialog.page_specs()
        if self.method == dumbbell_dialog.engine.METHOD:
            page_specs = dumbbell_dialog.page_specs()
        if self.method == ternary_dialog.engine.METHOD:
            page_specs = ternary_dialog.page_specs()
        if self.method == pivot_editor.METHOD:
            page_specs = pivot_editor.page_specs()
        if self.method == manova_dialog.engine.METHOD:
            page_specs = manova_dialog.page_specs()
        if self.method in pcoa_dialog.METHODS:
            page_specs = pcoa_dialog.page_specs(self.method)
        if self.method in kmedoids_dialog.METHODS:
            page_specs = kmedoids_dialog.page_specs(self.method)
        if self.method == permanova_factorial_dialog.engine.METHOD:
            page_specs = permanova_factorial_dialog.page_specs()
        if self.method == fine_gray_dialog.engine.METHOD:
            page_specs = (("variables", tr("fg.tab.data")), ("options", tr("fg.tab.model")),
                          ("prediction", tr("fg.tab.prediction")))
        if self.method in (time_roc_dialog.engine.METHOD, time_roc_compare_dialog.engine.METHOD):
            page_specs = (("variables", tr("troc.tab.data")), ("options", tr("troc.tab.horizons")),
                          ("bootstrap", tr("troc.tab.bootstrap")))
        for key, name in page_specs:
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            body = QWidget()
            form = QFormLayout(body)
            form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
            form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
            form.setContentsMargins(12, 12, 12, 12)
            form.setVerticalSpacing(8)
            scroll.setWidget(body)
            pages[key], scrolls[key] = form, scroll
            self.tabs.addTab(scroll, name)
        variables, options = pages["variables"], pages["options"]
        saved = self._saved()
        if (self.method in (analysis_defaults.HIERARCHICAL, analysis_defaults.ANOVA)
                and (not self.current or self.current[0] != self.method)):
            saved.update(analysis_defaults.new_analysis(self.method, load_preferences(config_path())))
        if partition_graph:
            saved = {**kmeans_reports.partition_plot_defaults(self.data), **saved}
            self.tabs.removeTab(self.tabs.indexOf(scrolls["options"]))
            hint = QLabel(ui("Points use the original scale of the selected variables."))
            hint.setObjectName("infoBanner")
            hint.setWordWrap(True)
            variables.addRow(hint)
        if kmeans_method:
            prefix = "kmeans_selection" if self.method == kmeans_options.SELECTION else "kmeans_clustering"
            self.kmeans_output_key = prefix + "_output"
            self.kmeans_fit_key = prefix + "_options"
            if not self.current or self.current[0] != self.method:
                preferences = load_preferences(config_path())
                saved.update(kmeans_preferences.reusable(preferences.get(self.kmeans_fit_key), METHODS[self.method]))
                defaults = preferences.get(self.kmeans_output_key)
                if isinstance(defaults, dict):
                    saved.update({key: value for key, value in defaults.items()
                                  if key in kmeans_reports.SCAN and type(value) is bool})
                    try:
                        saved.update(result_display.canonical({result_display.DIGITS: defaults.get(result_display.DIGITS, 0)}))
                    except FieldError:
                        pass  # Keep the normal precision if a saved preference is unreadable.
        if survival_method:
            saved = {**saved, PAIRWISE_SCOPE: pairwise_scope(saved)}
        if kappa_method:
            saved = {**kappa_text.defaults(self.data), **saved}
        paired_method = self.method == paired.PAIRED_PROPORTIONS
        tolerance_method = self.method == tolerance.TOLERANCE
        if paired_method:
            saved = {**paired.DEFAULT_CODES, **paired.defaults(self.data), **saved}
            self.tabs.setTabText(self.tabs.indexOf(scrolls["variables"]), tr("paired.tab.data"))
            self.tabs.setTabText(self.tabs.indexOf(scrolls["options"]), tr("paired.tab.test"))
        if tolerance_method:
            self.tabs.setTabText(self.tabs.indexOf(scrolls["variables"]), tr(tolerance.TAB_KEYS["Data"]))
            self.tabs.setTabText(self.tabs.indexOf(scrolls["options"]), tr(tolerance.TAB_KEYS["Interval"]))
        labels = paired.LABEL_KEYS if paired_method else tolerance.LABEL_KEYS if tolerance_method else {}
        captions = paired.CHOICE_KEYS if paired_method else tolerance.CHOICE_KEYS if tolerance_method else {}
        if hierarchy_method:
            if not self.current or self.current[0] != self.method:
                saved = {"Linkage": "complete", "Row cut": "No cut", "Column cut": "No cut",
                         NUMBERED_ROWS: True, SCALE_AVAILABLE: True, GROUP_NUMBERING: MERGE_ORDER, **saved}
            elif saved.get(SCALE_AVAILABLE):
                saved.setdefault("Row cut", "No cut")
                saved.setdefault("Column cut", "No cut")
        if weibull_method:
            labels, captions = weibull_form.LABEL_KEYS, weibull_form.CHOICE_KEYS
        if rmst_method:
            labels = rmst_form.LABEL_KEYS
        if kappa_method:
            labels, captions = kappa_form.LABEL_KEYS, kappa_form.CHOICE_KEYS
        if permutation_method:
            labels, captions = mean_permutation.LABEL_KEYS, mean_permutation.CHOICE_KEYS
        if yuen_method:
            labels, captions = yuen.LABEL_KEYS, yuen.CHOICE_KEYS
        if brunner_method:
            labels, captions = brunner_munzel.LABEL_KEYS, brunner_munzel.CHOICE_KEYS
        if mood_method:
            labels, captions = mood_median.LABEL_KEYS, mood_median.CHOICE_KEYS
        if jt_method:
            labels, captions = jonckheere.LABEL_KEYS, jonckheere.CHOICE_KEYS
            saved = {**jonckheere.defaults(self.data), **saved}
        if page_method:
            labels, captions = page_engine.LABEL_KEYS, page_engine.CHOICE_KEYS
            saved = {**page_engine.defaults(self.data), **saved}
        if nominal_method:
            labels, captions = nominal.LABEL_KEYS, nominal.CHOICE_KEYS
            saved = {**nominal.defaults(self.data), **saved}
        if skillings_method:
            labels, captions = skillings.LABEL_KEYS, skillings.CHOICE_KEYS
            saved = {**skillings.defaults(self.data), **saved}
        if quade_method:
            labels, captions = quade.LABEL_KEYS, quade.CHOICE_KEYS
            saved = {**quade.defaults(self.data), **saved}
        if ve_method:
            labels, captions = van_elteren.LABEL_KEYS, van_elteren.CHOICE_KEYS
        if lepage_method:
            labels, captions = lepage.LABEL_KEYS, lepage.CHOICE_KEYS
        if ansari_method:
            labels, captions = ansari_bradley.LABEL_KEYS, ansari_bradley.CHOICE_KEYS
        if ad_method:
            labels, captions = anderson_darling.LABEL_KEYS, anderson_darling.CHOICE_KEYS
        if rosner_method:
            labels, captions = rosner.LABEL_KEYS, rosner.CHOICE_KEYS
            saved = {**rosner.defaults(self.data), **saved}
        if trend_method:
            labels, captions = trend_table.LABEL_KEYS, trend_table.CHOICE_KEYS
        if metareg_method:
            labels, captions = metareg.LABEL_KEYS, metareg.CHOICE_KEYS
        if cochran_method:
            labels, captions = cochran.LABEL_KEYS, cochran.CHOICE_KEYS
            saved = {**cochran.defaults(self.data), **saved}  # a saved recipe keeps its own columns
            for page, title in (("variables", "Data"), ("options", "Test and graph")):
                self.tabs.setTabText(self.tabs.indexOf(scrolls[page]), tr(cochran.TAB_KEYS[title]))
        if missing_patterns_method:
            labels, captions = missing_patterns.LABEL_KEYS, missing_patterns.CHOICE_KEYS
            if missing_patterns.VARIABLES not in saved:
                saved = {**missing_patterns.defaults(self.data), **saved}
            for page, title in (("variables", "Data"), ("options", "Options")):
                self.tabs.setTabText(self.tabs.indexOf(scrolls[page]), tr(missing_patterns.TAB_KEYS[title]))
        if parallel_method:
            labels, captions = parallel_coordinates.LABEL_KEYS, parallel_coordinates.CHOICE_KEYS
            if parallel_coordinates.VARIABLES not in saved:
                saved = {**parallel_coordinates.defaults(self.data), **saved}
            for page, title in (("variables", "Data"), ("options", "Options")):
                self.tabs.setTabText(self.tabs.indexOf(scrolls[page]), tr(parallel_coordinates.TAB_KEYS[title]))
        if alluvial_method:
            labels, captions = alluvial_plot.LABEL_KEYS, alluvial_plot_catalog.CHOICE_KEYS
            if alluvial_plot.STAGES not in saved:
                saved = {**alluvial_plot.defaults(self.data), **saved}
            for page, title in (("variables", "Data"), ("options", "Options")):
                self.tabs.setTabText(self.tabs.indexOf(scrolls[page]), tr(alluvial_plot.TAB_KEYS[title]))
        if set_intersections_method:
            labels, captions = set_intersections.LABEL_KEYS, set_intersections_catalog.CHOICE_KEYS
            if set_intersections.SETS not in saved:
                saved = {**set_intersections.defaults(self.data), **saved}
            for page, title in (("variables", "Data"), ("options", "Options")):
                self.tabs.setTabText(self.tabs.indexOf(scrolls[page]), tr(set_intersections.TAB_KEYS[title]))
        if calendar_method:
            labels, captions = calendar_heatmap.LABEL_KEYS, calendar_heatmap_catalog.CHOICE_KEYS
            if not saved.get(calendar_heatmap.DATES):
                saved = {**calendar_heatmap.defaults(self.data), **{k: v for k, v in saved.items() if v not in ("", None)}}
            for page, title in (("variables", "Data"), ("options", "Options")):
                self.tabs.setTabText(self.tabs.indexOf(scrolls[page]), tr(calendar_heatmap.TAB_KEYS[title]))
        if marginal_method:
            labels, captions = marginal_scatter.LABEL_KEYS, marginal_scatter_catalog.CHOICE_KEYS
            if not saved.get(marginal_scatter.X) or not saved.get(marginal_scatter.Y):
                saved = {**marginal_scatter.defaults(self.data), **{k: v for k, v in saved.items() if v not in ("", None)}}
            for page, title in (("variables", "Data"), ("options", "Options")):
                self.tabs.setTabText(self.tabs.indexOf(scrolls[page]), tr(marginal_scatter.TAB_KEYS[title]))
        if ridgeline_method:
            labels, captions = ridgeline_engine.LABEL_KEYS, ridgeline_engine.CHOICE_KEYS
            if not saved:
                saved = {**ridgeline_engine.defaults(self.data), **saved}
        if fleiss_method:
            labels, captions = fleiss.LABEL_KEYS, fleiss.CHOICE_KEYS
            if fleiss.RATERS not in saved and fleiss.CATEGORIES not in saved:
                saved = {**fleiss.defaults(self.data), **saved}  # a new analysis proposes its columns
        if kripp_method:
            labels, captions = kripp.LABEL_KEYS, kripp.CHOICE_KEYS
            if kripp.RATERS not in saved:
                saved = {**kripp.defaults(self.data), **saved}  # a new analysis proposes its columns
        if lin_method:
            labels, captions = lin_ccc.LABEL_KEYS, lin_ccc.CHOICE_KEYS
            if lin_ccc.X not in saved and lin_ccc.Y not in saved:
                saved = {**lin_ccc.defaults(self.data), **saved}  # a new analysis proposes its columns
        if efa_method:
            labels, captions = efa.LABEL_KEYS, efa.CHOICE_KEYS
            if efa.VARIABLES not in saved:
                saved = {**efa.defaults(self.data), **saved}  # a new analysis proposes its columns
        if self.method == "t-test":
            labels, captions = ttest_options.LABEL_KEYS, ttest_options.CHOICE_KEYS
        if cox_method:
            labels, captions = cox_intervals_catalog.LABEL_KEYS, cox_intervals_catalog.CHOICE_KEYS
        rank_method = self.method in (rank_tests.MANN_WHITNEY, rank_tests.WILCOXON)
        rank_legacy = (rank_method and self.current is not None and self.current[0] == self.method
                       and rank_tests.is_legacy(saved))
        self._rank_legacy_start = rank_legacy
        if rank_method:
            labels = {**rank_tests.LABEL_KEYS, **rank_graphs.LABEL_KEYS}
            captions = {**rank_tests.CHOICE_KEYS, **rank_graphs.CHOICE_KEYS}
        if lognormal_method:
            labels, captions = lognormal_tests.LABEL_KEYS, lognormal_tests.CHOICE_KEYS
            for page, title in (("variables", "Data"), ("options", "Test and graph")):
                self.tabs.setTabText(self.tabs.indexOf(scrolls[page]), tr(lognormal_tests.TAB_KEYS[title]))
        if self.method == interaction_binding.METHOD:
            captions = interaction_plot_catalog.CHOICE_KEYS
            if interaction_binding.ERROR_BARS not in saved:
                saved = {**saved, interaction_binding.ERROR_BARS: interaction_binding.DEFAULT_ERROR_BARS}
        if self.method == raincloud_binding.METHOD:
            captions = raincloud_plot_catalog.CHOICE_KEYS
        if self.method == waterfall_binding.METHOD:
            captions = waterfall_plot_catalog.CHOICE_KEYS
        if self.method == mosaic_binding.METHOD:
            captions = mosaic_plot_catalog.CHOICE_KEYS
        if self.method == XY_METHOD and not saved and self.graph_type_source is None:
            roles = xy_source_roles(self.data, self.data.attrs.get("table_format", ""))
            if roles and len(roles["x"]) == 2:
                x, error = roles["x"]
                numeric_names = set(self.data.select_dtypes(include="number").columns)
                response_names = [name for group in roles["y"] for name in group if name in numeric_names]
                if self.data.attrs.get("table_format", "").casefold() == "xy with precomputed error":
                    response_names = [name for name in response_names if name.endswith(" [Mean]")]
                saved = {"X": x, X_DISTANCE: error, "Y columns": response_names}
        if self.method == CUSTOM_EQUATION and not saved:
            saved = {"Equation": DEFAULT_EQUATION, "Parameters": [dict(record) for record in EXAMPLE_PARAMETERS]}
        elif self.method == global_fit.GLOBAL_CUSTOM_EQUATION and not saved:
            saved = global_fit.default_recipe()
        elif self.method == cluster_silhouette.METHOD and not saved:
            saved = cluster_silhouette.default_options(self.data)
        elif self.method == plot_function.PLOT_FUNCTION and not saved:
            saved = {plot_function.CURVES: plot_function.EXAMPLE_CURVES[:1]}
        elif self.method == transpose_xy.TRANSPOSE_XY and not saved:
            x = transpose_xy.proposed_x(self.data) or next(iter(self.data.select_dtypes(include="number").columns), None)
            saved = {transpose_xy.X: x, transpose_xy.Y_SETS: transpose_xy.propose_sets(self.data, x)}
        text_defaults = _text_defaults(self.method)
        if weibull_method:
            text_defaults = weibull_form.DEFAULTS
        if rmst_method:
            text_defaults = rmst_form.DEFAULTS
        power_forms = {}
        if power_method:
            text_defaults = power_plan.TEXT_DEFAULTS
            for name, form in (("Design", variables), ("Effect", options), ("Curve", pages["curve"])):
                power_forms.update(dict.fromkeys(power_plan.TABS[name], form))
        if paired_power:
            for name, form in (("Design", variables), ("Effect", options), ("Curve", pages["curve"])):
                power_forms.update(dict.fromkeys(mcnemar_power.TABS[name], form))
        hierarchy_forms = {field: options if tab == "Clusters" else pages[tab] for tab, names in HIERARCHICAL_TABS.items()
                           for field in names} if hierarchy_method else {}
        overlay_forms = {field: pages[tab] for tab, names in overlay_tabs.items() for field in names}
        if projections:
            overlay_forms.update(dict.fromkeys(projections, pages["projection"]))
        columns = [str(name) for name in self.data.columns]
        numeric = [str(name) for name in self.data.select_dtypes(include="number").columns]
        categorical = [name for name in columns if name not in numeric] or columns
        numeric_position = category_position = 0
        if self.method == anova_grouped.METHOD:
            fields = anova_grouped.PLOT_FIELDS
        elif self.method == anova_diagnostics.METHOD:
            fields = {anova_diagnostics.QQ_SCALE: anova_diagnostics.QQ_SCALES, anova_diagnostics.QQ_LINE: True}
        elif self.method == "Linear regression":
            groups = linear_replicates.response_groups(self.data)
            mode = linear_replicates.MODE
            replicate_fields = {mode: linear_replicates.MODES} if groups or mode in saved else {}
            if self.current and self.current[0] == self.method:
                saved.setdefault(mode, linear_replicates.SINGLE)
            fields = {"X": None, "Y": None, **replicate_fields, linear_departure.OPTION: False,
                      **linear_fit.CONSTRAINT_OPTIONS, **METHODS[self.method]}
        else:
            fields = {} if self.method in {reshape_editor.METHOD, pivot_editor.METHOD, SELECT_TRANSFORM, join_editor.wj.METHOD,
                                           multinomial_dialog.engine.METHOD, firth_dialog.engine.METHOD,
                                           quantile_dialog.engine.METHOD, hurdle_dialog.engine.METHOD,
                                           canonical_dialog.engine.METHOD, pls_dialog.engine.METHOD,
                                           ridge_dialog.engine.METHOD, ridge_logit_dialog.engine.METHOD,
                                           elastic_net_dialog.engine.METHOD, enet_logit_dialog.engine.METHOD,
                                           huber_dialog.engine.METHOD, theil_sen_dialog.engine.METHOD,
                                           lda_dialog.engine.METHOD, qda_dialog.engine.METHOD,
                                           rda_dialog.engine.METHOD,
                                           distance_correlation_dialog.engine.METHOD,
                                           permanova_dialog.engine.METHOD,
                                           sign_test_dialog.engine.METHOD,
                                           cramer_von_mises_dialog.engine.METHOD,
                                           pitman_morgan_dialog.engine.METHOD,
                                           mann_kendall_dialog.engine.METHOD,
                                           cmh_strata_dialog.engine.METHOD,
                                           control_chart_dialog.engine.METHOD,
                                           gage_rr_dialog.engine.METHOD,
                                           process_capability_dialog.engine.METHOD,
                                           replicate_traces_dialog.engine.METHOD,
                                           dumbbell_dialog.engine.METHOD,
                                           ternary_dialog.engine.METHOD,
                                           manova_dialog.engine.METHOD,
                                           *pcoa_dialog.METHODS, *kmedoids_dialog.METHODS,
                                           permanova_factorial_dialog.engine.METHOD,
                                           fine_gray_dialog.engine.METHOD,
                                           time_roc_dialog.engine.METHOD,
                                           time_roc_compare_dialog.engine.METHOD} else METHODS[self.method]
        if self.method == curve_pipeline.CURVE_METHOD:
            series_field = curve_pipeline.Y_COLUMNS
            fields = {"Method": fields["Method"], "X": fields["X"], "Y": fields["Y"],
                      series_field: OPTIONAL_MULTIPLE, **fields}
            if series_field not in saved and saved.get("Y") is not None:
                saved = {**saved, series_field: [saved["Y"]]}
        area_method = self.method == auc_uncertainty.METHOD
        if area_method:
            area_series = auc_series.offered_series(self.data)
            area_roles = auc_series.worksheet_roles(self.data)
            if not saved and area_roles and area_roles["x"]:
                saved = {"X": area_roles["x"][0]}
                if area_series:
                    saved["Y"] = next(iter(area_series))
            fields = {auc_uncertainty.INPUT: auc_uncertainty.MODES,
                      "X": fields["X"], "Y": fields["Y"],
                      auc_uncertainty.SERIES_COLUMNS: OPTIONAL_MULTIPLE,
                      auc_uncertainty.REPLICATE_COLUMNS: OPTIONAL_MULTIPLE,
                      auc_uncertainty.SEM: OPTIONAL, auc_uncertainty.SD: OPTIONAL,
                      auc_uncertainty.SIZE: OPTIONAL, **fields, auc_uncertainty.CONFIDENCE: 95.}
        if hierarchy_method:
            fields = {"Variables": fields["Variables"], "Direction": fields["Direction"],
                      "Observation labels": fields["Observation labels"], "Scale columns": fields["Scale columns"],
                      "Scale rows": fields["Scale rows"], "Distance": fields["Distance"],
                      "Linkage": fields["Linkage"], **fields}
        if self.method == "Repeated measures ANOVA":
            fields = {**fields, REPEATED_SUMMARY: False}
        if self.method == "t-test":
            fields = {**fields, **dict.fromkeys(TTEST_PLOTS, False)}
        elif self.method == rank_tests.MANN_WHITNEY:
            fields = {**fields, rank_graphs.RANK_PLOT: False}
        elif self.method == rank_tests.WILCOXON:
            fields = {**fields, **dict.fromkeys(rank_graphs.RANK_PLOTS, False)}
        display_fields = result_display.fields(self.method)
        if display_fields:
            fields = {**fields, **display_fields}
        if self.method == anova_model.METHOD:
            fields = {**fields, anova_diagnostics.QQ_SCALE: anova_diagnostics.QQ_SCALES}
        if kmeans_method:
            fit_order = (*kmeans_preferences.FIT_FIELDS, kmeans_options.INITIAL_ROWS, "Seed")
            fields = {**{key: fields[key] for key in fit_order if key in fields}, **fields}
        if self.method == kmeans_options.SELECTION:
            self._configure_kmeans_plots(pages["Graph"], saved)
        if partition_graph:
            fields = {**partition_axes, **ellipse_workbench.CLUSTER_OVERLAY_OPTIONS} if partition_overlays else partition_axes
        if self.method == HIERARCHY_GRAPH and not hierarchy_overlays:
            fields = {key: kind for key, kind in fields.items() if key not in ellipse_workbench.CLUSTER_OVERLAY_OPTIONS}
        if partition_overlays or hierarchy_overlays:
            fields = {**fields, **ellipse_workbench.CLUSTER_APPEARANCE_OPTIONS}
        if pca_method:
            fields = {**fields, **pca_overlays.APPEARANCE_OPTIONS}
        fields = {**fields, **dict.fromkeys(projections, ())}
        for label, kind in fields.items():
            if hierarchy_method and label in ("Row cut", "Column cut"):
                axis = label.split()[0]
                form = hierarchy_forms[label]
                if axis == "Row":
                    heading = QLabel(qt("qt.hierarchy.define_clusters"))
                    heading.setObjectName("sectionTitle")
                    form.addRow(heading)
                panel = AxisCut(axis, fields, saved)
                form.addRow(panel)
                self.controls[label] = kind, panel
                self.rows[label] = panel.toggle, panel, form
                for field, editor in ((panel.count_name, panel.count.lineEdit()), (panel.height_name, panel.height)):
                    self.controls[field] = fields[field], editor
                    self.rows[field] = editor, editor, form
                continue
            if hierarchy_method and label in ("Clusters", "Column clusters", "Row cut height", "Column cut height"):
                continue  # Both numeric editors are beside their method in the axis panel.
            if self.method == kmeans_options.SELECTION and label in kmeans_options.PLOTS:
                continue
            if parallel_method and kind == parallel_coordinates.INVERTED_AXES:
                continue  # AxisOrderTable holds both variable order and per-axis invert flags.
            if kind == CONTRAST_FACTOR_LIST or (kind != CONTRAST_LIST and label in PLANNED_PANEL_FIELDS
                                                and CONTRAST_LIST in METHODS[self.method].values()):
                continue  # the Planned contrasts… editor holds these fields
            if kind == MEANS_FACTOR_LIST or label in MEANS_PANEL_FIELDS:
                continue  # the estimated-marginal-means panel holds these fields
            if label in ANCOVA_PANEL_FIELDS and self.method == "Multifactor ANOVA":
                continue  # the simple-slopes and prediction-profile panels hold these fields
            variable = (kind in VARIABLE_KINDS or label == "Input format") and label not in {
                "Comparison factor", "Condition on factors"}
            if partition_graph:
                variable = True
            if self.method == xy_transform.METHOD:
                variable = True
            if ((self.method == curve_pipeline.CURVE_METHOD and label == "Method")
                    or (self.method == auc_uncertainty.METHOD and label == auc_uncertainty.INPUT)):
                variable = True
            if self.method == extraction.EXTRACT_REARRANGE and label == extraction.OUTPUT:
                variable = True
            if self.method == precision_options.METHOD and label in precision_options.CODE_FIELDS:
                variable = True  # the labels of the outcome sit beside the Outcome column
            if paired_method:
                variable = label in paired.DATA_FIELDS
            if rmst_method:
                variable = label in rmst_form.DATA_FIELDS
            if kappa_method:
                variable = label in kappa_form.RATING_FIELDS
            if permutation_method:
                variable = label in mean_permutation.DATA_FIELDS
            if yuen_method:
                variable = label in yuen.DATA_FIELDS
            if brunner_method:
                variable = label in brunner_munzel.DATA_FIELDS
            if mood_method:
                variable = label in mood_median.DATA_FIELDS
            if jt_method:
                variable = label in jonckheere.DATA_FIELDS
            if page_method:
                variable = label in page_engine.DATA_FIELDS
            if nominal_method:
                variable = label in nominal.DATA_FIELDS
            if skillings_method:
                variable = label in skillings.DATA_FIELDS
            if quade_method:
                variable = label in quade.DATA_FIELDS
            if ve_method:
                variable = label in van_elteren.DATA_FIELDS
            if lepage_method:
                variable = label in lepage.DATA_FIELDS
            if ansari_method:
                variable = label in ansari_bradley.DATA_FIELDS
            if rosner_method:
                variable = label in rosner.DATA_FIELDS
            if metareg_method:
                variable = label in metareg.DATA_FIELDS
            if cochran_method:
                variable = label in cochran.DATA_FIELDS
            if missing_patterns_method:
                variable = label in missing_patterns.DATA_FIELDS
            if parallel_method:
                variable = label in parallel_coordinates.DATA_FIELDS
            if alluvial_method:
                variable = label in alluvial_plot.DATA_FIELDS
            if set_intersections_method:
                variable = label in set_intersections.DATA_FIELDS
            if calendar_method:
                variable = label in calendar_heatmap.DATA_FIELDS
            if marginal_method:
                variable = label in marginal_scatter.DATA_FIELDS
            if ridgeline_method:
                variable = label in ridgeline_engine.DATA_FIELDS
            if fleiss_method:
                variable = label in fleiss.DATA_FIELDS
            if kripp_method:
                variable = label in kripp.DATA_FIELDS
            if lin_method:
                variable = label in lin_ccc.DATA_FIELDS
            if efa_method:
                variable = label in efa.DATA_FIELDS
            if self.method == "t-test" and label in ("Design", ttest_options.INPUT):
                variable = True
            if cox_method and label in cox_intervals.DATA_FIELDS:
                variable = True
            if self.method == ecdf_binding.METHOD and label == ecdf_binding.INPUT:
                variable = True
            if self.method == waterfall_binding.METHOD and label == waterfall_binding.VALUE_MODE:
                variable = True
            if self.method == bubble_engine.BUBBLE and label in (
                bubble_engine.SIZE_MODE, bubble_engine.FILL_MODE, bubble_engine.SHAPE_MODE,
            ):
                variable = True
            form = (overlay_forms.get(label) or power_forms.get(label) or pages.get(global_fit.page_of(self.method, label))
                    or (variables if variable else options))
            if ad_method:
                if label in anderson_darling.DATA_FIELDS:
                    form = pages["variables"]
                elif label in anderson_darling.INFERENCE_FIELDS:
                    form = pages["options"]
                elif label in anderson_darling.PAIR_FIELDS:
                    form = pages["pairs"]
                else:
                    form = pages["graph"]
            if anova_method and label in variance_assumptions._FIELDS:
                form = pages["diagnostics"]
            if self.method == anova_model.METHOD and label in (*anova_diagnostics.OPTIONS, anova_diagnostics.QQ_SCALE):
                form = pages["diagnostics"]
            if self.method == "Multiple regression" and label == "Replicate lack-of-fit test":
                form = pages["lack-of-fit"]
            if self.method == "Multiple regression" and label in ols_compare.KEYS:
                form = pages["compare"]
            if kind in ANCOVA_PANELS:
                form = pages["ancova"]
            if metareg_method and label in metareg.PROFILE_FIELDS:
                form = pages["profile"]
            if hierarchy_method and label == "Direction":
                form = variables
            if label in hierarchy_forms:
                form = hierarchy_forms[label]
            if label == result_display.DIGITS and hierarchy_method:
                form = pages["Output"]
            if kmeans_method and label in (result_display.DIGITS, *kmeans_reports.SCAN):
                form = pages["Output"]
            if lognormal_method:
                form = variables if label in lognormal_tests.DATA_FIELDS else options
            if survival_method and label in (*PAIRWISE_FIELDS, *weighted_logrank.FIELDS):
                form = pages["survival-pairs"]
            if self.method in regression_range.METHODS and label in (*regression_range.FIELDS, regression_range.SHOW_OUTSIDE):
                form = pages["range"]
            if self.method == transpose_xy.TRANSPOSE_XY and label == transpose_xy.Y_SETS:
                form = variables
            if cox_method and label in cox_fields:
                form = pages["diagnostics"]
            if weibull_method:
                form = (variables if label in weibull_form.DATA_FIELDS else pages["predicted"]
                        if label in weibull_form.PREDICT_FIELDS else options)
            if ordinal_method:
                if label == ordinal.ORDER:
                    form = variables
                elif label in ordinal.PROFILE_FIELDS:
                    form = pages["profiles"]
            if efa_method and label in efa.PARALLEL_FIELDS:
                form = pages[factor_analysis_dialog.PAGE]
            caption_label = ("Report scaled observations"
                             if self.method in kmeans_options.METHODS and label == kmeans_reports.SCALED else label)
            if hierarchy_method:
                caption_label = {"Direction": "Clustering direction", "Observation labels": "Row labels"}.get(label, label)
            caption = QLabel(tr(labels[label]) if label in labels else field_label(caption_label))
            caption.setWordWrap(True)
            caption.setMinimumWidth(150)
            caption.setMaximumWidth(230)
            widget = None
            bare = False
            selection_criterion = self.method == kmeans_options.SELECTION and label == "Criterion"
            if selection_criterion:
                self.recommend_kmeans = QCheckBox(qt("qt.kmeans_recommend_count"))
                self.recommend_kmeans.setChecked(saved.get(label) != kmeans_options.MANUAL_COMPARISON)
                form.addRow(self.recommend_kmeans)
            if label in projections:
                widget = QComboBox()
                widget.addItem(ui("Automatic coordinate"), None)
                value = saved.get(label)
                for identity, caption_text in projections[label]:
                    widget.addItem(caption_text, identity)
                if value is not None and widget.findData(value) < 0:
                    widget.addItem(ui("Unavailable coordinate"), value)
                widget.setCurrentIndex(widget.findData(value))
                caption.setBuddy(widget)
            elif label in partition_axes:
                widget = QComboBox()
                fixed_count = label == kmeans_reports.PARTITION_COUNT and self.follow_partition_count
                value = kind[0] if fixed_count else saved.get(label)
                widget.setEnabled(not fixed_count)
                for choice in kind:
                    widget.addItem(tr("kmeans.assignment.group") if choice is None else str(choice), choice)
                if label in saved and value not in kind:
                    widget.addItem(str(value), value)
                widget.setCurrentIndex(widget.findData(value))
                caption.setBuddy(widget)
            elif kind == cochran.ORDERED_COLUMNS:
                widget = cochran_q_dialog.ConditionOrder(columns, saved.get(label, ()))
            elif kind == jonckheere.COLUMN_LIST:
                import pandas as pd
                offered = [name for name in numeric if name in self.data.columns
                           and not pd.api.types.is_bool_dtype(self.data[name])]
                widget = jt_dialog.ColumnOrder(offered, saved.get(label, ()))
            elif kind == "ad-pairs":
                widget = PairList(saved.get(label))
            elif kind in ("trend-event", "group-level"):
                widget = QComboBox()
            elif kind == jonckheere.ORDER_LIST:
                widget = jt_dialog.LevelOrder(saved.get(label, ()))
            elif kind == page_engine.COLUMN_LIST:
                import pandas as pd
                offered = [name for name in numeric if name in self.data.columns
                           and not pd.api.types.is_bool_dtype(self.data[name])]
                widget = page_dialog.ConditionOrder(offered, saved.get(label, ()))
            elif kind == nominal.ORDER_LIST:
                widget = nominal_dialog.CategoryOrder(saved.get(label, ()))
            elif kind in (skillings.COLUMN_LIST, quade.COLUMN_LIST):
                import pandas as pd
                offered = [name for name in numeric if name in self.data.columns
                           and not pd.api.types.is_bool_dtype(self.data[name])]
                widget = skillings_dialog.ConditionOrder(offered, saved.get(label, ()))
            elif kind == missing_patterns.ORDERED_COLUMNS:
                widget = missing_patterns_dialog.OrderedColumnPicker(columns, saved.get(label, ()))
            elif kind == parallel_coordinates.ORDERED_COLUMNS:
                widget = parallel_binding.AxisOrderTable(columns, self.data, saved)
            elif kind == alluvial_plot.STAGE_COLUMNS:
                widget = alluvial_binding.StageOrderEditor(columns, saved.get(label, ()))
            elif kind == alluvial_plot.STAGE_ORDERS:
                widget = alluvial_binding.LevelOrdersEditor(
                    self.data,
                    list(saved.get(alluvial_plot.STAGES) or ()),
                    saved.get(label),
                )
            elif kind == set_intersections.SET_COLUMNS:
                widget = set_intersections_binding.SetOrderEditor(columns, saved.get(label, ()))
            elif kind == ridgeline_engine.ORDER_LIST:
                widget = ridgeline_binding.GroupOrderWidget(saved.get(label, ()))
            elif kind == ridgeline_engine.COLUMN_LIST:
                widget = ridgeline_binding.WideColumnOrderWidget(self.data, saved.get(label))
            elif kind == xy_transform.COEFFICIENT_TABLE:
                widget = SeriesCoefficients(saved.get(label))
            elif kind in (MULTIPLE, OPTIONAL_MULTIPLE):
                area_list = area_method and label == auc_uncertainty.SERIES_COLUMNS
                direct_return = self.method in {partial_correlation.METHOD, xy_transform.METHOD, curve_pipeline.CURVE_METHOD}
                widget = _AcceptOnReturn() if direct_return or area_list else QListWidget()
                widget.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
                default_columns = (numeric if label in {"Variables", "Count columns"} and not tolerance_method
                                   and self.method != partial_correlation.METHOD else ())
                defaults = saved.get(label, default_columns)
                selected = [str(name) for name in (defaults or ())]
                choices = numeric if ((hierarchy_method and label == "Variables")
                                      or (rosner_method and label == rosner.COLUMNS)
                                      or self.method == xy_transform.METHOD) else columns
                if self.method == xy_transform.METHOD:
                    selectable = set(xy_summary.selectable_y(self.data))
                    roles = xy_source_roles(self.data, self.data.attrs.get("table_format") or "")
                    horizontal_errors = set(roles["x"][1:]) if roles else set()
                    choices = [name for name in numeric if name in selectable and name not in horizontal_errors]
                if area_list:
                    choices = list(area_series)
                offered = list(dict.fromkeys([*selected, *choices])) if label in saved else choices
                checked = set(selected)
                for name in offered:
                    candidate = area_series.get(name) if area_list else None
                    item = QListWidgetItem(candidate.label if candidate is not None else name)
                    if area_list:
                        item.setData(Qt.ItemDataRole.UserRole, name)
                        if candidate is not None:
                            item.setToolTip("\n".join(candidate.columns))
                    item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
                    item.setCheckState(Qt.CheckState.Checked if name in checked
                                       else Qt.CheckState.Unchecked)
                    widget.addItem(item)
                widget.setMaximumHeight(max(70, min(170, 24 * len(offered) + 8)))
            elif type(kind) is bool:
                widget = QCheckBox()
                if kmeans_method and label in kmeans_reports.SCAN:
                    widget.setText(caption.text())
                    bare = True
                widget.setChecked(bool(saved.get(label, kind)))
            elif power_method and label == power_plan.GROUP_MEANS:
                widget = QPlainTextEdit(str(saved.get(label, text_defaults[label])))
                widget.setTabChangesFocus(True)
                widget.setFixedHeight(7 * widget.fontMetrics().lineSpacing())
            elif kind == metareg.MULTILINE:
                widget = meta_regression_dialog.MultilineText(saved.get(label, ""))
            elif cox_method and label == cox_outputs.GRAPH_TERM:
                widget = QComboBox()
            elif cox_method and label == cox_outputs.PROFILES:
                widget = Profiles(self.data, saved.get(label), limit=cox_outputs.MAX_PROFILES,
                                  label_key=cox_outputs.LABEL)
            elif ((weibull_method and label == weibull.PROFILES)
                  or (ordinal_method and label == ordinal.PROFILES)):
                limit = ordinal.MAX_PROFILES if ordinal_method else weibull.MAX_PROFILES
                widget = Profiles(self.data, saved.get(label), limit=limit)
            elif ordinal_method and label == ordinal.ORDER:
                widget = ordinal_options.OrderEditor(saved.get(label))
            elif weibull_method and label == weibull.TIMES:
                widget = weibull_options.Times(saved.get(label))
            elif kappa_method and label == kappa.ORDER:
                widget = kappa_options.CategoryOrder(saved.get(label))
            elif kind == kripp.ORDER_LIST:
                widget = krippendorff_alpha_dialog.CategoryOrder(saved.get(label))
            elif rmst_method and label == rmst.REFERENCE:
                widget = QComboBox()
                reference = saved.get(label)
                if reference is not None and reference != "":
                    text = rmst.group_text(reference)
                    widget.addItem(text, text)
            elif paired_power and type(kind) in (int, float):
                value = saved.get(label, kind)
                text = mcnemar_power.canonical(value) if type(value) in (int, float) else "" if value is None else str(value)
                widget = QLineEdit(text)
            elif self.method == "Mixed-effects model (REML)" and label == VISIT_ORDER:
                widget = VisitOrder(saved.get(label))
            elif ((self.method == bubble_engine.BUBBLE and label in (bubble_engine.FIXED_COLOR, bubble_engine.MISSING_COLOR))
                  or (marginal_method and label in (marginal_scatter.POINT_COLOR, marginal_scatter.BAR_COLOR))
                  or ((partition_overlays or hierarchy_overlays or pca_method)
                      and label in ("Fill color", "Border color"))):
                from .bubble_style import ColorField
                default_color = (
                    marginal_scatter.DEFAULT_POINT_COLOR if label == marginal_scatter.POINT_COLOR
                    else marginal_scatter.DEFAULT_BAR_COLOR if label == marginal_scatter.BAR_COLOR
                    else text_defaults.get(label, "")
                )
                widget = ColorField(saved.get(label, default_color))
            elif marginal_method and label in (marginal_scatter.BINS_X, marginal_scatter.BINS_Y):
                widget = QSpinBox()
                widget.setRange(marginal_scatter.MIN_BINS, marginal_scatter.MAX_BINS)
                raw_bins = saved.get(label, marginal_scatter.DEFAULT_BINS)
                try:
                    val_bins = int(raw_bins)
                except (TypeError, ValueError):
                    val_bins = marginal_scatter.DEFAULT_BINS
                widget.setValue(max(marginal_scatter.MIN_BINS, min(marginal_scatter.MAX_BINS, val_bins)))
                caption.setBuddy(widget)
            elif self.method == bubble_engine.BUBBLE and label in (bubble_engine.FIXED_SHAPE, bubble_engine.MISSING_SHAPE):
                from .bubble_style import MarkerCombo
                default_shape = (bubble_engine.DEFAULT_FIXED_SHAPE if label == bubble_engine.FIXED_SHAPE
                                 else bubble_engine.DEFAULT_MISSING_SHAPE)
                widget = MarkerCombo(bubble_engine.SHAPE_CHOICES, saved.get(label, default_shape))
            elif self.method == bubble_engine.BUBBLE and label == bubble_engine.PALETTE:
                from .bubble_style import PaletteCombo
                widget = PaletteCombo(saved.get(label, "Viridis"), reverse=bool(saved.get(bubble_engine.REVERSE_PALETTE, False)))
            elif self.method == bubble_engine.BUBBLE and label == bubble_engine.CATEGORY_COLORS:
                from .bubble_style import MappingFieldWidget
                widget = MappingFieldWidget("bubble.style.colors_button")
            elif self.method == bubble_engine.BUBBLE and label == bubble_engine.SHAPE_MAP:
                from .bubble_style import MappingFieldWidget
                widget = MappingFieldWidget("bubble.style.symbols_button")
            elif kmeans_method and label in KMEANS_ROWS:
                widget = ClusterChoices(kind, saved.get(label) or kind[0], caption.text(),
                                        rows=KMEANS_ROWS[label], details=SCALE_DETAILS if label == kmeans_options.SCALE else None)
                caption.setBuddy(widget)
            elif hierarchy_method and label in HIERARCHY_ROWS:
                widget = ClusterChoices(kind, saved.get(label) or kind[0], caption.text(),
                                        rows=HIERARCHY_ROWS[label],
                                        label_prefix=f"qt.hierarchy.{label.lower()}." if label != "Direction" else None)
                caption.setBuddy(widget)
            elif kmeans_method and label == "Seed":
                editing = self.current is not None and self.current[0] == self.method
                widget = SeedEditor(saved, editing=editing)
            elif type(kind) in (int, float) or kind == TEXT:
                default = text_defaults.get(label, "") if kind == TEXT else kind
                optional = pca_method and label in pca_overlays.OPTIONAL_NUMBERS
                if optional:
                    default = ""
                value = saved.get(label, default)
                text = "" if value is None else str(value)
                if rmst_method and label in rmst_form.NUMBER_FIELDS and type(value) in (int, float):
                    text = rmst_dialog.shown_number(value)
                if yuen_method and label in yuen.NUMBER_FIELDS and type(value) in (int, float) and not isinstance(value, bool):
                    text = yuen.shown_number(value)
                if (brunner_method and label in brunner_munzel.NUMBER_FIELDS
                        and type(value) in (int, float) and not isinstance(value, bool)):
                    text = brunner_munzel.shown_number(value)
                widget = QLineEdit(text)
                if optional:
                    widget.setPlaceholderText(ui(pca_overlays.AUTOMATIC))
                    widget.setToolTip(ui("Empty fields inherit the graph style."))
            elif kind == plot_function.CURVE_LIST:
                model = self.controls[plot_function.MODEL][1]
                widget = FunctionCurves(model.currentData(), saved.get(label, ()))
                model.currentIndexChanged.connect(lambda _index, editor=widget: editor.set_model(model.currentData()))
            elif kind == transpose_xy.SETS_LIST:
                widget = TransposeSets(self.data, self.controls[transpose_xy.X][1], saved.get(label, ()))
            elif kind == ols_compare.INTERACTION_LIST:  # Compare tab: pairs among the second model's predictors
                widget = ols_compare_panel.InteractionList(self.controls[ols_compare.SECOND_PREDICTORS][1],
                                                           saved.get(label, ()))
            elif kind == TERM_LIST:  # Multifactor ANOVA model terms; bound below by anova_model.attach
                widget = anova_model.TermEditor(
                    saved.get(label), allow_nonhierarchical=saved.get(anova_model.ALLOW_NONHIERARCHICAL) is True)
            elif kind == CONTRAST_LIST:  # Multifactor ANOVA planned contrasts; bound by anova_model.attach
                widget = planned_contrasts.ContrastPanel(saved)
            elif kind == MEANS_PANEL:  # Estimated marginal means; the panel writes the four recipe keys
                widget = marginal_means.MeansPanel(saved)
                bare = True
            elif kind == COVARIATE_PANEL:  # Covariates and their terms; the panel writes the recipe keys
                widget = anova_covariates.CovariatePanel(self.data, saved)
            elif kind == ancova_conditional.SLOPE_PANEL:  # Simple slopes; the panel writes its recipe keys
                widget = ancova_panels.SlopesPanel(saved)
                bare = True
            elif kind == ancova_conditional.PROFILE_PANEL:  # Prediction profile; the panel writes its recipe keys
                widget = ancova_panels.ProfilePanel(saved)
                bare = True
            elif kind == EQUATION_TEXT:
                widget = QPlainTextEdit(str(saved.get(label, DEFAULT_EQUATION)))
                widget.setMinimumHeight(90)
            elif kind == PAIRWISE_PAIR_LIST:
                widget = survival_pairs.PairEditor(saved.get(label, ()))
            elif kind == PARAMETER_LIST:
                # 0.117: the table of Fit custom equation also edits the links between coefficients.
                widget = coefficient_links.SingleParameterEditor(saved.get(label, ()))
                widget.changed.connect(lambda: self.clear_field_error("Parameters"))
            elif kind in (global_fit.PARAMETER_LIST, global_fit.SERIES_LIST):
                # Global coefficient list / Global series constraints (Global fit custom equation).
                widget = global_fit.build_editor(kind, label, saved, self)
            elif isinstance(kind, tuple) or kind in (None, OPTIONAL, GROUP_CHOICE):
                widget = QComboBox()
                widget.setMinimumContentsLength(18)
                if isinstance(kind, tuple):
                    choices = (pairwise_corrections(saved) if survival_method and label == PAIRWISE_CORRECTION
                               else [rank_graphs.LEGACY_P_METHOD, *kind] if rank_legacy and label == rank_tests.P_VALUE
                               else list(kind))
                    if selection_criterion:
                        choices.remove(kmeans_options.MANUAL_COMPARISON)
                    for choice in choices:
                        choice_caption = str(choice)
                        if self.method == kmeans_options.SELECTION and label == "Criterion" and choice == "Gap":
                            choice_caption = "Gap statistic"
                        text = tr(captions[choice]) if choice in captions else choice_label(choice_caption)
                        widget.addItem(text, choice)
                    default = choices[0] if choices else ""
                elif kind == GROUP_CHOICE:
                    widget.setEditable(not lognormal_method)
                    widget.addItem("", "")
                    default = ""
                else:
                    if kind == OPTIONAL:
                        automatic = (ui("Worksheet row numbers") if hierarchy_method and label == "Observation labels"
                                     and saved.get(NUMBERED_ROWS) else qt("qt.none"))
                        widget.addItem(automatic, "")
                    for name in numeric if self.method == xy_transform.METHOD and label == "X" else columns:
                        widget.addItem(name, name)
                    if kind is None and (label in CATEGORY_ROLES or
                                         (ordinal_method and label == ordinal.RESPONSE)) and categorical:
                        default = categorical[category_position % len(categorical)]
                        category_position += 1
                    elif self.method == SUMMARY_TWOWAY and label == summary_twoway.ROW_LABELS and categorical:
                        default = "Row title" if "Row title" in categorical else categorical[0]
                    elif self.method in ("t-test", yuen.METHOD) and label in (ttest_options.FIRST, ttest_options.SECOND) and numeric:
                        default = numeric[min(int(label == ttest_options.SECOND), len(numeric) - 1)]
                    elif kind is None and numeric:
                        default = numeric[numeric_position % len(numeric)]
                        numeric_position += 1
                    else:
                        default = "" if kind == OPTIONAL else (columns[0] if columns else "")
                value = saved.get(label) or default
                if selection_criterion and value == kmeans_options.MANUAL_COMPARISON:
                    value = default
                position = widget.findData(value)
                if position < 0 and value not in (None, ""):
                    widget.addItem(str(value), value)
                    position = widget.count() - 1
                widget.setCurrentIndex(max(position, 0))
                if kind == GROUP_CHOICE and value and widget.isEditable():
                    widget.setEditText(str(value))
            if widget is None:
                # A compound editor of the classic dialog: keep the saved value or the default.
                note = QLabel(qt("qt.saved_setting") if label in saved else qt("qt.default_setting"))
                note.setObjectName("muted")
                note.setWordWrap(True)
                form.addRow(caption, note)
                if label in saved:
                    self.controls[label] = ("kept", deepcopy(saved[label]))
                continue
            full_width = (kind in (TERM_LIST, CONTRAST_LIST, global_fit.PARAMETER_LIST, global_fit.SERIES_LIST)
                          or isinstance(widget, (meta_regression_dialog.MultilineText, Profiles, ordinal_options.OrderEditor, kappa_options.CategoryOrder,
                                                 cochran_q_dialog.ConditionOrder, jt_dialog.ColumnOrder, jt_dialog.LevelOrder,
                                                 page_dialog.ConditionOrder,
                                                 nominal_dialog.CategoryOrder,
                                                 skillings_dialog.ConditionOrder,
                                                 krippendorff_alpha_dialog.CategoryOrder,
                                                 missing_patterns_dialog.OrderedColumnPicker,
                                                 parallel_binding.AxisOrderTable,
                                                 alluvial_binding.StageOrderEditor,
                                                 alluvial_binding.LevelOrdersEditor,
                                                 set_intersections_binding.SetOrderEditor,
                                                 FunctionCurves, TransposeSets, ols_compare_panel.InteractionList,
                                                 coefficient_links.SingleParameterEditor)))
            if self.method == kmeans_options.SELECTION and label in ("Minimum k", "Maximum k"):
                caption.setBuddy(widget)
                widget.setAccessibleName(caption.text())
                widget.setMaximumWidth(72)
                if label == "Minimum k":
                    count_range = QHBoxLayout()
                    count_range.setSpacing(12)
                    form.addRow(caption, count_range)
                else:
                    caption.setMinimumWidth(0)
                    caption.setWordWrap(False)
                    count_range.addWidget(caption)
                count_range.addWidget(widget)
                if label == "Maximum k":
                    count_range.addStretch()
            elif bare:
                form.addRow(widget)  # the panel carries its own caption, so the form label is not repeated
            elif full_width:
                form.addRow(caption)
                form.addRow(widget)
            else:
                form.addRow(caption, widget)
            self.controls[label] = (kind, widget)
            self.rows[label] = (widget if bare else caption, widget, form)
            if label in overlay_forms:
                if isinstance(widget, QComboBox):
                    changed = widget.currentIndexChanged
                elif isinstance(widget, QLineEdit):
                    changed = widget.textChanged
                else:
                    changed = widget.changed
                changed.connect(lambda _value=None, field=label: self.clear_field_error(field))
            if hierarchy_method and label == "Scale rows":
                hint = QLabel(qt("qt.hierarchy.scaling_order"))
                hint.setObjectName("contextHint")
                hint.setWordWrap(True)
                form.addRow(hint)
                for field in ("Scale columns", "Scale rows"):
                    self.controls[field][1].setAccessibleDescription(hint.text())
        if kmeans_method:
            self.remember_kmeans_fit = QCheckBox(qt("qt.kmeans_fit_defaults"))
            options.addItem(QSpacerItem(0, 0, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding))
            options.addRow(self.remember_kmeans_fit)
            output = pages["Output"]
            output.addItem(QSpacerItem(0, 0, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding))
            self.remember_kmeans_output = QCheckBox(qt("qt.kmeans_output_defaults"))
            output.addRow(self.remember_kmeans_output)
        if self.method == "Friedman":
            self._configure_friedman_pairs()
        if self.method == "Linear regression":
            def label_departure():
                individual = (mode in self.controls and mode not in self.hidden
                              and self.controls[mode][1].currentData() == linear_replicates.INDIVIDUAL)
                caption = linear_departure.REPLICATE_CAPTION if individual else linear_departure.RUNS_CAPTION
                self.rows[linear_departure.OPTION][0].setText(ui(caption))

            if linear_replicates.MODE in self.controls:
                self.controls[mode][1].currentIndexChanged.connect(label_departure)
                response = self.controls["Y"][1]

                def show_replicates():
                    self._set_field_visibility({mode: response.currentData() in groups})
                    label_departure()

                response.currentIndexChanged.connect(show_replicates)
                if saved.get(mode, linear_replicates.SINGLE) == linear_replicates.SINGLE or response.currentData() in groups:
                    show_replicates()
            label_departure()
            fixed = self.controls[linear_fit.FIX_POINT][1]

            def show_point(enabled):
                self._set_field_visibility({linear_fit.POINT_X: enabled, linear_fit.POINT_Y: enabled})

            fixed.toggled.connect(show_point)
            show_point(fixed.isChecked())
        if self.method == partial_correlation.METHOD:
            self._configure_partial(variables)
        if self.method == "Deming regression":
            self._add_deming_paired(options, saved)
        variable_lists = [(self.rows[label][0], widget) for label, (kind, widget) in self.controls.items()
                          if kind in (MULTIPLE, OPTIONAL_MULTIPLE) and self.rows[label][2] is variables]
        column_search = None
        if self.method == anova_model.METHOD:
            stored_types = self.data.attrs.get(VARIABLE_TYPES, {})
            filter_numeric = {
                name for name, series in self.data.items()
                if (stored_types.get(name) or inferred_type(series)) == "numeric"
            }
            column_search = self._add_column_search(variables, variable_lists, numeric_columns=filter_numeric,
                                                    response=self.controls["Response"][1])
        elif any(widget.count() > 8 for _, widget in variable_lists):
            column_search = self._add_column_search(variables, variable_lists)
        if hierarchy_method:
            plot = self.controls["Graph output"][1]
            report_gap = self.controls[GAP_DATA][1]
            self._configure_hierarchy_variables()
            variables.addItem(QSpacerItem(0, 0, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding))
            self._configure_linked_hierarchy_graphs(saved)

            def sync_gap():
                graph_gap = plot.currentData() == GAP_PLOT
                linked_gap = self.hierarchy_graphs[GAP_PLOT]
                self._set_field_visibility({
                    GAP_DATA: not graph_gap,
                    **dict.fromkeys(GAP_OPTIONS, graph_gap or report_gap.isChecked()
                                    or (linked_gap.isEnabled() and linked_gap.isChecked())),
                })

            plot.currentIndexChanged.connect(sync_gap)
            report_gap.toggled.connect(sync_gap)
            self.hierarchy_graphs[GAP_PLOT].toggled.connect(sync_gap)
            sync_gap()
            direction = self.controls["Direction"][1]
            row_cut = self.controls["Row cut"][1]
            column_cut = self.controls["Column cut"][1]

            rule = self.controls[HEIGHT_CUT_RULE][1]
            rule.setToolTip(tr("hierarchy.cut_rule.help"))
            rule.setAccessibleDescription(rule.toolTip())

            def sync_cluster_cuts():
                rows = direction.currentData() != "Columns"
                columns = direction.currentData() != "Rows"
                row_height = rows and row_cut.currentData() == "Cut height"
                column_height = columns and column_cut.currentData() == "Cut height"
                row_cut.setEnabled(rows)
                column_cut.setEnabled(columns)
                for field in ("Row cut", "Column cut", "Clusters", "Column clusters",
                              "Row cut height", "Column cut height"):
                    if self.controls[field][1].isEnabled():
                        self.hidden.discard(field)
                    else:
                        self.hidden.add(field)
                self._set_field_visibility({HEIGHT_CUT_RULE: row_height or column_height})

            for control in (direction, row_cut, column_cut):
                control.currentIndexChanged.connect(sync_cluster_cuts)
            sync_cluster_cuts()
            for section, (page, label) in analysis_defaults.HIERARCHY_TABS.items():
                self._add_default_checkbox(section, label, pages[page])
        if survival_method:
            survival_pairs.attach(self)
        if self.method == GROUPED_GRAPH:
            self._configure_grouped_interval_direction()
        if self.method == anova_grouped.METHOD:
            self._configure_anova_grouped_plot()
        if self.method == SUMMARY_TWOWAY:
            source = self.controls[summary_twoway.INPUT][1]
            saved_input = self.current and self.current[0] == self.method and summary_twoway.INPUT in self.current[1]

            def sync_summary_twoway(_index=None):
                self._set_field_visibility(summary_twoway.visibility(source.currentData()))

            source.currentIndexChanged.connect(sync_summary_twoway)
            if not saved_input:
                preferred = (summary_twoway.SUBCOLUMNS if summary_twoway.looks_like_subcolumns(self.data)
                             else summary_twoway.ROWS)
                position = source.findData(preferred)
                if position >= 0 and position != source.currentIndex():
                    source.setCurrentIndex(position)
            sync_summary_twoway()
        if self.method == "Descriptive statistics":
            report = self.controls[SUMMARY_FORMAT][1]
            report.currentIndexChanged.connect(lambda _: self._set_field_visibility(summary_fields(report.currentData())))
            self._set_field_visibility(summary_fields(report.currentData()))
        if self.method == curve_pipeline.CURVE_METHOD:
            self._configure_curve_fields(options)
            for form in (variables, options):
                form.addItem(QSpacerItem(0, 0, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding))
        if area_method:
            self._configure_auc_fields(variables, area_series, column_search)
            for form in (variables, options):
                form.addItem(QSpacerItem(0, 0, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding))
        if self.method == plot_function.PLOT_FUNCTION:
            source = self.controls[plot_function.X_SOURCE][1]
            source.currentIndexChanged.connect(lambda _: self._set_field_visibility(
                plot_function.visibility(source.currentData())))
            self._set_field_visibility(plot_function.visibility(source.currentData()))
        if self.method == monte_carlo.MONTE_CARLO:
            study = self.controls[monte_carlo.STUDY][1]
            source = self.controls[monte_carlo.X_SOURCE][1]

            def sync_study():
                self._set_field_visibility(monte_carlo.visibility(study.currentData(), source.currentData()))

            study.currentIndexChanged.connect(sync_study)
            source.currentIndexChanged.connect(sync_study)
            sync_study()
        if self.method == ellipse_groups.METHOD:
            self.ellipse_groups = ellipse_groups.GroupEditor(self, saved)
            key = ellipse_groups.GROUP_STYLES
            caption = QLabel(ui(key))
            form = pages["Fill and border"]
            form.addRow(caption, self.ellipse_groups)
            self.rows[key] = (caption, self.ellipse_groups, form)
            for name in ellipse_groups.CHOICES:
                self.controls[name][1].currentIndexChanged.connect(self.ellipse_groups.sync)
            self.ellipse_groups.sync()
        if partition_overlays or hierarchy_overlays:
            self.ellipse_groups = ellipse_groups.ClusterGroupEditor(self, saved)
            key = ellipse_groups.GROUP_STYLES
            caption = QLabel(ui(key))
            form = pages["Fill and border"]
            form.addRow(caption, self.ellipse_groups)
            self.rows[key] = (caption, self.ellipse_groups, form)

            def sync_cluster_overlays():
                visible = partition_overlays or (
                    self.controls["Graph output"][1].currentData() == CLUSTERED_DATA_PLOT
                    and hierarchy_scatter_has_xy(self.data, self.controls[TREE_AXIS][1].currentData()))
                self._sync_cluster_overlay_rows(visible)
                self.tabs.setTabVisible(self.tabs.indexOf(scrolls["Ellipse"]), visible)
                self.tabs.setTabVisible(self.tabs.indexOf(scrolls["Fill and border"]),
                                        visible and "Fill" not in self.hidden)

            overlay_fields = ("Ellipse", "Ellipse grouping", "Center marker", "Fill", "Border")
            if partition_overlays and kmeans_reports.PARTITION_COUNT in self.controls:
                overlay_fields += (kmeans_reports.PARTITION_COUNT,)
            if hierarchy_overlays:
                overlay_fields += ("Graph output", TREE_AXIS)
            for name in overlay_fields:
                self.controls[name][1].currentIndexChanged.connect(sync_cluster_overlays)
            sync_cluster_overlays()
        if pca_method:
            def sync_pca_overlays():
                view = self.controls[pca_graphs.GRAPH][1].currentData()
                kind = self.controls[pca_overlays.KIND][1].currentData()
                point_view = view in pca_graphs.POINT_VIEWS
                settings = {name: self.controls[name][1].currentData() for name in ("Center marker", "Fill", "Border")}
                if settings["Fill"] == pca_overlays.AUTOMATIC:
                    settings["Fill"] = ellipse_workbench.NONE
                appearance = ellipse_workbench.ellipse_visibility({**settings, "Ellipse": kind})
                self._set_field_visibility({
                    **pca_overlays.active_fields(point_view, kind),
                    **{name: point_view and appearance[name] for name in pca_overlays.APPEARANCE_OPTIONS},
                })
                self.tabs.setTabVisible(self.tabs.indexOf(scrolls["PCA overlays"]), point_view)
                self.tabs.setTabVisible(self.tabs.indexOf(scrolls["Fill and border"]), "Fill" not in self.hidden)

            for name in (pca_graphs.GRAPH, pca_overlays.KIND, "Center marker", "Fill", "Border"):
                self.controls[name][1].currentIndexChanged.connect(sync_pca_overlays)
            sync_pca_overlays()
        self.anova = anova_model.attach(self, saved)
        if self.anova is not None:
            self._add_default_checkbox(analysis_defaults.ANOVA_DIAGNOSTICS, "qt.anova.diagnostic_defaults",
                                       pages["diagnostics"])
        global_fit.attach(self)
        global_catalog.attach(self, pages, saved)
        if self.method == bubble_engine.BUBBLE:
            from .bubble_style import attach_analysis_dialog as attach_bubble_dialog
            attach_bubble_dialog(self, saved)
        if self.method == "t-test":
            design = self.controls["Design"][1]
            layout = self.controls[ttest_options.INPUT][1]

            def show_ttest_fields():
                mode = design.currentData()
                self._set_field_visibility({**ttest_options.visibility(mode, layout.currentData()),
                                            **dict.fromkeys(TTEST_PLOTS, mode == "Paired"),
                                            TTEST_VARIANCE: mode in ("Welch", "Student")})

            design.currentIndexChanged.connect(show_ttest_fields)
            layout.currentIndexChanged.connect(show_ttest_fields)
            show_ttest_fields()
        if self.method == HIERARCHY_GRAPH:
            graph = self.controls["Graph output"][1]
            axis = self.controls[TREE_AXIS][1]

            def sync_hierarchy_plot():
                display = graph.currentData()
                self._set_field_visibility({TREE_AXIS: display not in ("Heat map", *DISTANCE_MAPS)})
                if projections:
                    visible_projections = {
                        field: display == CLUSTERED_DATA_PLOT and axis.currentData() in (ALL_TREES, key + "s")
                        for key, fields in PROJECTION_FIELDS.items() for field in fields if field in projections
                    }
                    self._set_field_visibility(visible_projections)
                    self.tabs.setTabVisible(self.tabs.indexOf(scrolls["projection"]), any(visible_projections.values()))
            graph.currentIndexChanged.connect(sync_hierarchy_plot)
            axis.currentIndexChanged.connect(sync_hierarchy_plot)
            sync_hierarchy_plot()
        if result_display.P_STYLE in display_fields:
            p_style = self.controls[result_display.P_STYLE][1]

            def show_p_decimals():
                self._set_field_visibility({result_display.P_DECIMALS: p_style.currentData() == result_display.DECIMALS})

            p_style.currentIndexChanged.connect(show_p_decimals)
            show_p_decimals()
        if rank_method:
            p_combo = self.controls[rank_tests.P_VALUE][1]
            alternative_box = self.controls[rank_tests.ALTERNATIVE][1]
            continuity_box = self.controls[rank_tests.CONTINUITY][1]
            zero_box = self.controls[rank_tests.ZERO_DIFFERENCES][1] if self.method == rank_tests.WILCOXON else None
            legacy_banner = None
            if rank_legacy:
                legacy_banner = QLabel(tr("rank.hint.legacy"))
                legacy_banner.setObjectName("infoBanner")
                legacy_banner.setWordWrap(True)
                options.insertRow(0, legacy_banner)

            def sync_rank_fields():
                p_choice = p_combo.currentData()
                keeping_legacy = p_choice == rank_graphs.LEGACY_P_METHOD
                alternative_box.setEnabled(not keeping_legacy)
                continuity_box.setEnabled(not keeping_legacy and p_choice != rank_tests.EXACT)
                if zero_box is not None:
                    zero_box.setEnabled(not keeping_legacy)
                if legacy_banner is not None:
                    legacy_banner.setVisible(keeping_legacy)

            p_combo.currentIndexChanged.connect(sync_rank_fields)
            sync_rank_fields()
            if self.method == rank_tests.MANN_WHITNEY and hodges_lehmann.ESTIMATE in self.controls:
                estimate_box = self.controls[hodges_lehmann.ESTIMATE][1]
                level_box = self.controls[hodges_lehmann.LEVEL][1]
                if hodges_lehmann.LEVEL not in saved:
                    level_box.setCurrentIndex(max(level_box.findData(hodges_lehmann.DEFAULT_LEVEL), 0))
                hl_note = QLabel()
                hl_note.setObjectName("infoBanner")
                hl_note.setWordWrap(True)
                options.addRow(hl_note)
                self.hodges_note = hl_note

                def sync_hodges_fields():
                    enabled = estimate_box.isChecked()
                    level_box.setEnabled(enabled)
                    first, second = self._hodges_group_names()
                    if first and second:
                        hl_note.setText(tr("hl.note.dialog", first=first, second=second))
                    else:
                        hl_note.setText(tr("hl.note.dialog_pending"))
                    hl_note.setVisible(enabled)

                estimate_box.toggled.connect(sync_hodges_fields)
                for field in ("Response", "Group"):
                    combo = self.controls[field][1]
                    combo.currentIndexChanged.connect(sync_hodges_fields)
                sync_hodges_fields()
            if self.method == rank_tests.WILCOXON and wilcoxon_walsh.ESTIMATE in self.controls:
                estimate_box = self.controls[wilcoxon_walsh.ESTIMATE][1]
                level_box = self.controls[wilcoxon_walsh.LEVEL][1]
                if wilcoxon_walsh.LEVEL not in saved:
                    level_box.setCurrentIndex(max(level_box.findData(wilcoxon_walsh.DEFAULT_LEVEL), 0))
                walsh_note = QLabel(tr("walsh.note.dialog"))
                walsh_note.setObjectName("infoBanner")
                walsh_note.setWordWrap(True)
                options.addRow(walsh_note)
                self.walsh_note = walsh_note

                def sync_walsh_fields():
                    enabled = estimate_box.isChecked()
                    level_box.setEnabled(enabled)
                    walsh_note.setVisible(enabled)

                estimate_box.toggled.connect(sync_walsh_fields)
                sync_walsh_fields()
        if lepage_method:
            note = QLabel(tr("lepage.note.dialog"))
            note.setObjectName("infoBanner")
            note.setWordWrap(True)
            options.addRow(note)
            sample_format = self.controls[lepage.INPUT][1]
            method_box = self.controls[lepage.P_METHOD][1]
            group = self.controls[lepage.GROUP][1]
            first = self.controls[lepage.FIRST_GROUP][1]

            def show_lepage(*_args):
                self._set_field_visibility(lepage.visibility(sample_format.currentData(), method_box.currentData()))
                selected = first.currentData()
                levels = lepage.group_levels(self.data, group.currentData())
                first.blockSignals(True)
                first.clear()
                for level in levels:
                    first.addItem(str(level), level)
                if selected:
                    position = first.findData(selected)
                    if position < 0:
                        first.addItem(str(selected), selected)
                        position = first.count() - 1
                    if first.count():
                        first.setCurrentIndex(max(position, 0))
                first.blockSignals(False)
                if self.error_field in self.hidden:
                    self.clear_field_error(self.error_field)

            sample_format.currentIndexChanged.connect(show_lepage)
            method_box.currentIndexChanged.connect(show_lepage)
            group.currentIndexChanged.connect(show_lepage)
            show_lepage()
        if ansari_method:
            note = QLabel(tr("ansari.note.dialog"))
            note.setObjectName("infoBanner")
            note.setWordWrap(True)
            options.addRow(note)
            cost = QLabel(tr("ansari.note.cost_unknown"))
            cost.setWordWrap(True)
            options.addRow(cost)
            sample_format = self.controls[ansari_bradley.INPUT][1]
            method_box = self.controls[ansari_bradley.P_METHOD][1]
            group = self.controls[ansari_bradley.GROUP][1]
            first = self.controls[ansari_bradley.FIRST_GROUP][1]

            def show_ansari(*_args):
                self._set_field_visibility(ansari_bradley.visibility(sample_format.currentData()))
                monte_carlo = method_box.currentData() == ansari_bradley.MONTE_CARLO
                for name in (ansari_bradley.PERMUTATIONS, ansari_bradley.SEED):
                    caption, control, form = self.rows[name]
                    form.setRowVisible(control, monte_carlo)
                    self.hidden.discard(name)
                selected = first.currentData()
                levels = ansari_bradley.group_levels(self.data, group.currentData())
                first.blockSignals(True)
                first.clear()
                for level in levels:
                    first.addItem(str(level), level)
                if selected:
                    position = first.findData(selected)
                    if position < 0:
                        first.addItem(str(selected), selected)
                        position = first.count() - 1
                    if first.count():
                        first.setCurrentIndex(max(position, 0))
                first.blockSignals(False)
                picked = {}
                for name in ansari_bradley.OPTIONS:
                    control = self.controls[name][1]
                    if hasattr(control, "currentData"):
                        picked[name] = control.currentData()
                    elif hasattr(control, "text"):
                        picked[name] = control.text()
                estimate = ansari_bradley.preview_assignments(self.data, picked)
                if estimate is None:
                    cost.setText(tr("ansari.note.cost_unknown"))
                elif estimate == "over":
                    cost.setText(tr("ansari.note.cost_over"))
                else:
                    cost.setText(tr("ansari.note.cost", count=f"{estimate:,}"))
                if self.error_field in self.hidden:
                    self.clear_field_error(self.error_field)

            sample_format.currentIndexChanged.connect(show_ansari)
            method_box.currentIndexChanged.connect(show_ansari)
            group.currentIndexChanged.connect(show_ansari)
            for name in (ansari_bradley.FIRST, ansari_bradley.SECOND, ansari_bradley.RESPONSE):
                self.controls[name][1].currentIndexChanged.connect(show_ansari)
            show_ansari()
        if ad_method:
            note = QLabel(tr("adk.note.dialog"))
            note.setObjectName("infoBanner")
            note.setWordWrap(True)
            pages["options"].addRow(note)
            cost = QLabel(tr("adk.note.cost_unknown"))
            cost.setWordWrap(True)
            pages["options"].addRow(cost)
            sample_format = self.controls[anderson_darling.INPUT][1]
            method_box = self.controls[anderson_darling.P_METHOD][1]
            group = self.controls[anderson_darling.GROUP][1]
            response = self.controls[anderson_darling.RESPONSE][1]
            variables = self.controls[anderson_darling.VARIABLES][1]
            order = self.controls[anderson_darling.ORDER][1]
            pairs = self.controls[anderson_darling.PAIRS][1]
            selected = self.controls[anderson_darling.SELECTED][1]
            graph = self.controls[anderson_darling.SHOW_GRAPH][1]
            band = self.controls[anderson_darling.BAND][1]

            def show_ad(*_args):
                picked = {}
                for name in anderson_darling.OPTIONS:
                    control = self.controls[name][1]
                    if isinstance(control, QListWidget) and not isinstance(control, PairList):
                        picked[name] = [control.item(i).text() for i in range(control.count())
                                        if control.item(i).checkState() == Qt.CheckState.Checked]
                    elif isinstance(control, PairList):
                        picked[name] = control.values()
                    elif hasattr(control, "values"):
                        picked[name] = control.values()
                    elif hasattr(control, "isChecked"):
                        picked[name] = control.isChecked()
                    elif hasattr(control, "currentData"):
                        picked[name] = control.currentData()
                self._set_field_visibility(anderson_darling.visibility(
                    picked.get(anderson_darling.INPUT), method_box.currentData(),
                    pairs.isChecked(), graph.isChecked(), band.isChecked()))
                for name in (anderson_darling.PERMUTATIONS, anderson_darling.SEED, anderson_darling.SELECTED):
                    caption, control, form = self.rows[name]
                    visible = name != anderson_darling.SELECTED or pairs.isChecked()
                    if name == anderson_darling.PERMUTATIONS:
                        visible = method_box.currentData() != anderson_darling.EXACT
                    form.setRowVisible(control, visible)
                    self.hidden.discard(name)
                labels = anderson_darling.group_labels(self.data, picked)
                order.sync(labels)
                selected.sync(labels)
                estimate = anderson_darling.preview_assignments(self.data, picked)
                if estimate is None:
                    cost.setText(tr("adk.note.cost_unknown"))
                elif estimate == "over":
                    cost.setText(tr("adk.note.cost_over"))
                else:
                    cost.setText(tr("adk.note.cost", count=f"{estimate:,}"))
                if self.error_field in self.hidden:
                    self.clear_field_error(self.error_field)

            sample_format.currentIndexChanged.connect(show_ad)
            method_box.currentIndexChanged.connect(show_ad)
            group.currentIndexChanged.connect(show_ad)
            response.currentIndexChanged.connect(show_ad)
            variables.itemChanged.connect(show_ad)
            pairs.toggled.connect(show_ad)
            graph.toggled.connect(show_ad)
            band.toggled.connect(show_ad)
            show_ad()
        if yuen_method:
            note = QLabel(tr("yuen.note"))
            note.setWordWrap(True)
            options.addRow(note)
            sample_format = self.controls[yuen.INPUT][1]

            def show_yuen_fields():
                self._set_field_visibility(yuen.visibility(sample_format.currentData()))
                if self.error_field in self.hidden:
                    self.clear_field_error(self.error_field)

            sample_format.currentIndexChanged.connect(show_yuen_fields)
            show_yuen_fields()
        if brunner_method:
            note = QLabel(tr("bm.note"))
            note.setWordWrap(True)
            options.addRow(note)
        if lognormal_method:
            for name in (lognormal_tests.DESIGN, lognormal_tests.INPUT, *lognormal_tests.GROUP_FIELDS):
                self.controls[name][1].currentIndexChanged.connect(self._show_lognormal_fields)
            self._show_lognormal_fields()
        if mood_method:
            note = QLabel(tr("mood.note"))
            note.setWordWrap(True)
            options.addRow(note)
            variables_box = self.controls[mood_median.VARIABLES][1]
            yates_box = self.controls[mood_median.YATES][1]

            def sync_yates():
                checked = sum(
                    1 for index in range(variables_box.count())
                    if variables_box.item(index).checkState() == Qt.CheckState.Checked
                )
                yates_box.setEnabled(checked == 2)
                if checked != 2:
                    yates_box.setChecked(False)

            variables_box.itemChanged.connect(lambda _item: sync_yates())
            sync_yates()
        if self.method == "Nonlinear regression":
            model = self.controls["Model"][1]

            def show_log_ic50():
                self._set_field_visibility({REPORT_LOG_IC50: has_ic50(model.currentData())})

            model.currentIndexChanged.connect(show_log_ic50)
            show_log_ic50()
        if self.method in kmeans_options.METHODS:
            self.controls[kmeans_options.DISTANCE][1].setToolTip(ui(kmeans_options.DISTANCE_HELP))
            algorithm = self.controls[kmeans_options.ALGORITHM][1]
            algorithm.currentIndexChanged.connect(self._sync_kmeans_options)
            self.controls[kmeans_options.SCALE][1].currentIndexChanged.connect(self._sync_kmeans_options)
            if self.method == kmeans_options.SELECTION:
                self.recommend_kmeans.toggled.connect(self._sync_kmeans_options)
                self.controls[kmeans_options.GAP_PLOT][1].toggled.connect(self._sync_kmeans_options)
            self._sync_kmeans_options()
        self.stability = stability_options.attach(self)
        self.repeated = repeated_agreement.attach(self)
        self.sphericity = sphericity_options.attach(self)
        self.icc = icc_binding.attach(self, saved)
        self.ecdf = ecdf_binding.attach(self, saved)
        self.interaction = interaction_binding.attach(self, saved)
        self.precision = precision_options.attach(self)
        self.raincloud = raincloud_binding.attach(self, saved)
        self.ridgeline = ridgeline_binding.attach(self, saved)
        self.pareto = pareto_binding.attach(self, saved)
        self.mosaic = mosaic_binding.attach(self, saved)
        self.waterfall = waterfall_binding.attach(self, saved)
        self.alluvial = alluvial_binding.attach(self, pages, saved)
        self.set_intersections = set_intersections_binding.attach(self, pages, saved)
        self.calendar = calendar_binding.attach(self, pages, saved)
        self.marginal_scatter = marginal_scatter_binding.attach(self, pages, saved)
        self.calibration = calibration_options.attach(self)
        self.reshape = reshape_editor.attach(self, pages, saved)
        self.pivot = pivot_editor.attach(self, pages, saved)
        select_editor.attach(self, pages, saved)
        if self.method == xy_transform.METHOD:
            variables.setFormAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
            self.tabs.setTabText(self.tabs.indexOf(scrolls["variables"]), ui("Transformation"))
            x_choice, y_choice = (self.controls[field][1] for field in
                                  (xy_transform.X_OPERATION, xy_transform.Y_OPERATION))
            x_parameter, y_parameter = (self.controls[field][1] for field in
                                        (xy_transform.X_PARAMETER, xy_transform.Y_PARAMETER))
            separate = self.controls[xy_transform.SEPARATE_COEFFICIENTS][1]
            coefficients = self.controls[xy_transform.Y_COEFFICIENTS][1]
            responses = self.controls[xy_transform.Y_COLUMNS][1]
            x_formula, y_formula = (self.controls[field][1] for field in (xy_transform.X_FORMULA, xy_transform.Y_FORMULA))
            summary_policy = self.controls[xy_summary.UNCERTAINTY][1]
            summaries = xy_summary.summary_groups(self.data)
            for formula_editor, example in ((x_formula, "=LOG10(X)"), (y_formula, "=K*Y+X")):
                formula_editor.setPlaceholderText(example)
                formula_editor.setToolTip(ui("Use X, Y and K in the formula. Y formulas use the transformed X values."))
            summary_policy.setToolTip(ui("Exact scaling keeps SD or SEM for affine formulas. "
                                         "Mapping interval limits requires a monotone formula between the limits."))

            def sync_xy_transform():
                operation = y_choice.currentData()
                x_operation = x_choice.currentData()
                x_variables = findall(r"\b[XYK]\b", x_formula.text()) if x_operation == xy_transform.CUSTOM else ()
                y_variables = findall(r"\b[XYK]\b", y_formula.text()) if operation == xy_transform.CUSTOM else ()
                paired_x = x_operation in xy_transform.PAIR_OPERATIONS or "Y" in x_variables
                y_fields = paired_x or operation != xy_transform.UNCHANGED
                y_parameterized = operation in xy_transform.PARAMETERIZED or "K" in y_variables
                by_series = y_parameterized and separate.isChecked()
                selected = [responses.item(index).text() for index in range(responses.count())
                            if responses.item(index).checkState() == Qt.CheckState.Checked]
                chosen_summaries = [summaries[name] for name in selected if name in summaries]
                show_uncertainty = operation != xy_transform.UNCHANGED and any(
                    fields.keys() - {"N"} for fields in chosen_summaries)
                show_confidence = (show_uncertainty and summary_policy.currentData() == xy_summary.LIMITS
                                   and any(xy_summary.estimates_confidence_limits(fields) for fields in chosen_summaries))
                x_choice.setToolTip(ui("Operations with Y use a separate X block for each selected series.")
                                    if paired_x else "")
                y_choice.setToolTip(ui("Operations with X use the transformed X values.")
                                    if operation in xy_transform.PAIR_OPERATIONS or operation == xy_transform.CUSTOM else "")
                for choice, editor, field in ((x_operation, x_parameter, xy_transform.X_PARAMETER),
                                              (operation, y_parameter, xy_transform.Y_PARAMETER)):
                    label = ui("Noise standard deviation") if choice == xy_transform.GAUSSIAN_NOISE else ui(field)
                    self.rows[field][0].setText(label)
                    editor.setAccessibleName(label)
                coefficients.horizontalHeaderItem(1).setText(ui("Noise standard deviation")
                    if operation == xy_transform.GAUSSIAN_NOISE else ui(xy_transform.Y_PARAMETER))
                if by_series:
                    coefficients.sync(self.data, selected, y_parameter.text())
                self._set_field_visibility({
                    xy_transform.X_FORMULA: x_operation == xy_transform.CUSTOM,
                    xy_transform.Y_FORMULA: operation == xy_transform.CUSTOM,
                    xy_transform.X_PARAMETER: x_operation in xy_transform.PARAMETERIZED or "K" in x_variables,
                    xy_transform.Y_PARAMETER: y_parameterized and not by_series,
                    xy_transform.SEPARATE_COEFFICIENTS: y_parameterized,
                    xy_transform.Y_COLUMNS: y_fields,
                    xy_transform.REPLICATES: y_fields,
                    xy_transform.Y_COEFFICIENTS: by_series,
                    xy_transform.SEED: xy_transform.GAUSSIAN_NOISE in (x_operation, operation),
                    xy_summary.UNCERTAINTY: show_uncertainty,
                    xy_summary.CONFIDENCE: show_confidence,
                })

            x_choice.currentIndexChanged.connect(sync_xy_transform)
            y_choice.currentIndexChanged.connect(sync_xy_transform)
            separate.toggled.connect(sync_xy_transform)
            responses.itemChanged.connect(sync_xy_transform)
            summary_policy.currentIndexChanged.connect(sync_xy_transform)
            for name in (xy_transform.X_FORMULA, xy_transform.Y_FORMULA, xy_summary.CONFIDENCE):
                editor = self.controls[name][1]
                editor.textChanged.connect(lambda _text, field=name: self.clear_field_error(field))
                if name != xy_summary.CONFIDENCE:
                    editor.textChanged.connect(sync_xy_transform)
            sync_xy_transform()
        if self.method == extraction.EXTRACT_REARRANGE:
            output = self.controls[extraction.OUTPUT][1]
            output.currentIndexChanged.connect(self._sync_extraction_fields)
            for name, (kind, widget) in self.controls.items():
                changed = widget.toggled if type(kind) is bool else widget.currentIndexChanged
                changed.connect(lambda _value, field=name: self.clear_field_error(field))
            self._sync_extraction_fields()
        self.join = join_editor.attach(self, pages, saved)
        self.multinomial = multinomial_dialog.attach(self, pages, saved)
        self.firth = firth_dialog.attach(self, pages, saved)
        self.quantile = quantile_dialog.attach(self, pages, saved)
        self.hurdle = hurdle_dialog.attach(self, pages, saved)
        self.canonical = canonical_dialog.attach(self, pages, saved)
        self.pls = pls_dialog.attach(self, pages, saved)
        self.ridge = ridge_dialog.attach(self, pages, saved)
        self.ridge_logit = ridge_logit_dialog.attach(self, pages, saved)
        self.elastic_net = elastic_net_dialog.attach(self, pages, saved)
        self.enet_logit = enet_logit_dialog.attach(self, pages, saved)
        self.huber = huber_dialog.attach(self, pages, saved)
        self.theil_sen = theil_sen_dialog.attach(self, pages, saved)
        self.lda = (qda_dialog.QuadraticEditor(self, pages, saved) if self.method == qda_dialog.engine.METHOD
                    else rda_dialog.RegularizedEditor(self, pages, saved) if self.method == rda_dialog.engine.METHOD
                    else lda_dialog.attach(self, pages, saved))
        self.distance_correlation = distance_correlation_dialog.attach(self, pages, saved)
        self.permanova = permanova_dialog.attach(self, pages, saved)
        self.sign_test = sign_test_dialog.attach(self, pages, saved)
        self.cramer_von_mises = cramer_von_mises_dialog.attach(self, pages, saved)
        self.pitman_morgan = pitman_morgan_dialog.attach(self, pages, saved)
        self.mann_kendall = mann_kendall_dialog.attach(self, pages, saved)
        self.cmh_strata = cmh_strata_dialog.attach(self, pages, saved)
        self.control_chart = control_chart_dialog.attach(self, pages, saved)
        self.process_capability = process_capability_dialog.attach(self, pages, saved)
        self.gage_rr = gage_rr_dialog.attach(self, pages, saved)
        self.replicate_traces = replicate_traces_dialog.attach(self, pages, saved)
        self.dumbbell = dumbbell_dialog.attach(self, pages, saved)
        self.ternary = ternary_dialog.attach(self, pages, saved)
        self.manova = manova_dialog.attach(self, pages, saved)
        self.pcoa = pcoa_dialog.attach(self, pages, saved)
        self.kmedoids = kmedoids_dialog.attach(self, pages, saved)
        self.permanova_factorial = permanova_factorial_dialog.attach(self, pages, saved)
        self.fine_gray = fine_gray_dialog.attach(self, pages, saved)
        self.time_roc = (time_roc_dialog.attach(self, pages, saved)
                         or time_roc_compare_dialog.attach(self, pages, saved))
        self.pca_supplementary = pca_supplementary_dialog.attach(self, pages, saved)
        self.meta_subgroups = meta_subgroups_dialog.attach(self, pages, saved)
        self.meta_cumulative = meta_cumulative_dialog.attach(self, pages, saved)
        self.kmeans_new = kmeans_new_observations_dialog.attach(self, pages, saved)
        self.cox_validation = cox_validation_dialog.attach(self, pages, saved)
        if power_method:
            self._configure_power_fields(pages)
        if paired_power:
            self._configure_paired_power(pages)
        if cox_method:
            self._configure_cox_fields(pages["diagnostics"], saved.get(cox_outputs.GRAPH_TERM))
            self.cox_intervals_note = cox_intervals_dialog.attach(self, pages)
        if weibull_method:
            weibull_options.attach(self, pages)
        if metareg_method:
            meta_regression_dialog.attach(self, pages)
        if ordinal_method:
            ordinal_options.attach(self, pages["profiles"])
        if rmst_method:
            rmst_options.attach(self, pages)
        if kappa_method:
            kappa_options.attach(self, pages)
        if permutation_method:
            permutation_options.attach(self, pages)
        if cochran_method:
            cochran_q_dialog.attach(self, pages)
        if jt_method:
            jt_dialog.attach(self, pages)
        if page_method:
            page_dialog.attach(self, pages)
        if nominal_method:
            nominal_dialog.attach(self, pages)
        if skillings_method:
            skillings_dialog.attach(self, pages)
        if quade_method:
            quade_dialog.attach(self, pages)
        if ve_method:
            note = QLabel(tr("ve.note.dialog"))
            note.setObjectName("infoBanner")
            note.setWordWrap(True)
            pages["options"].addRow(note)
            group = self.controls[van_elteren.GROUP][1]
            first = self.controls[van_elteren.FIRST][1]

            def sync_first(*_args):
                selected = first.currentData()
                levels = van_elteren.group_levels(self.data, group.currentData())
                first.blockSignals(True)
                first.clear()
                for level in levels:
                    first.addItem(str(level), level)
                if selected:
                    position = first.findData(selected)
                    if position < 0:
                        first.addItem(str(selected), selected)
                        position = first.count() - 1
                    first.setCurrentIndex(max(position, 0))
                first.blockSignals(False)

            group.currentIndexChanged.connect(sync_first)
            sync_first()
        if rosner_method:
            rosner_dialog.attach(self, pages)
        if anova_method:
            self._variance_scroll = scrolls["diagnostics"]
            self._configure_variance_checks(pages["diagnostics"])
        if trend_method:
            note = QLabel(tr("trend.note.dialog"))
            note.setObjectName("infoBanner")
            note.setWordWrap(True)
            pages["options"].addRow(note)
            test = self.controls["Test"][1]
            order = self.controls[trend_table.LEVEL_ORDER][1]
            event = self.controls[trend_table.EVENT][1]
            names = (trend_table.TREND_METHOD, trend_table.TREND_ALTERNATIVE,
                     trend_table.EVENT, trend_table.LEVEL_ORDER)

            def sync_trend(*_args):
                active = test.currentData() == trend_table.TREND
                self._set_field_visibility({name: active for name in names})
                picked = {}
                for name in ("Input format", "Rows", "Columns", "Count columns", "Row titles", "Blank cells"):
                    control = self.controls.get(name, (None, None))[1]
                    if control is None:
                        continue
                    if isinstance(control, QListWidget):
                        picked[name] = [control.item(i).text() for i in range(control.count())
                                        if control.item(i).checkState() == Qt.CheckState.Checked]
                    elif hasattr(control, "currentData"):
                        picked[name] = control.currentData()
                    elif hasattr(control, "values"):
                        picked[name] = control.values()
                rows, columns = trend_table.trend_proposal(self.data, picked) if active else ([], [])
                if active:
                    order.sync(rows)
                    selected = event.currentData()
                    event.blockSignals(True)
                    event.clear()
                    for name in columns:
                        event.addItem(str(name), name)
                    if selected:
                        position = event.findData(selected)
                        if position < 0:
                            event.addItem(str(selected), selected)
                            position = event.count() - 1
                        if event.count():
                            event.setCurrentIndex(max(position, 0))
                    event.blockSignals(False)
                if self.error_field in self.hidden:
                    self.clear_field_error(self.error_field)

            for name in ("Test", "Input format", "Rows", "Columns", "Count columns", "Row titles"):
                control = self.controls[name][1]
                signal = getattr(control, "currentIndexChanged", None) or getattr(control, "changed", None)
                if signal is not None:
                    signal.connect(sync_trend)
                if hasattr(control, "itemChanged"):
                    control.itemChanged.connect(sync_trend)
            sync_trend()
        if missing_patterns_method:
            missing_patterns_dialog.attach(self, pages)
        self.parallel = parallel_binding.attach(self, pages, saved)
        if fleiss_method:
            fleiss_kappa_dialog.attach(self, pages)
        if kripp_method:
            krippendorff_alpha_dialog.attach(self, pages)
        if lin_method:
            lin_ccc_dialog.attach(self, pages)
        if efa_method:
            factor_analysis_dialog.attach(self, pages)
        if paired_method:
            note = QLabel()
            note.setWordWrap(True)
            variables.addRow(note)

            def sync_format():
                input_format = self.controls[paired.FORMAT][1].currentData()
                self._set_field_visibility(paired.visibility(input_format))
                note.setText(tr("paired.note.matrix" if input_format == paired.COUNT_MATRIX
                                else "paired.note.observations"))
                if self.error_field in self.hidden:
                    self.clear_field_error(self.error_field)

            self.controls[paired.FORMAT][1].currentIndexChanged.connect(sync_format)
            sync_format()
        if self.method == cluster_silhouette.METHOD:
            note = QLabel(tr("silhouette.note"))
            note.setWordWrap(True)
            options.addRow(note)
        if tolerance_method:
            note = QLabel(tr(tolerance.HINT_KEY))
            note.setWordWrap(True)
            note.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
            options.addRow(note)
        if self.method == "Multiple regression":
            self._configure_lack_of_fit(pages["lack-of-fit"], scrolls["lack-of-fit"])
            ols_compare_panel.configure(self, pages["compare"], scrolls["compare"])
        attach_mixed_covariance(self)
        if options.rowCount() == 0:
            self.tabs.removeTab(self.tabs.indexOf(scrolls["options"]))
        if self.method == anova_diagnostics.METHOD:
            self.tabs.removeTab(self.tabs.indexOf(scrolls["variables"]))

    def _add_column_search(self, form, lists, *, numeric_columns=None, response=None):
        search = QLineEdit()
        search.setObjectName("analysisColumnSearch")
        prompt = qt("qt.anova.find_variables" if response is not None else "qt.find_columns")
        search.setPlaceholderText(prompt)
        search.setAccessibleName(prompt)
        search.setClearButtonEnabled(True)
        types = None
        if numeric_columns is None:
            form.insertRow(0, search)
        else:
            types = QComboBox()
            types.setObjectName("anovaColumnTypeFilter")
            types.setAccessibleName(qt("qt.anova.column_type_filter"))
            types.setToolTip(qt("qt.anova.column_type_filter_hint"))
            for key in ("all", "numeric", "other"):
                types.addItem(qt(f"qt.anova.column_type_filter.{key}"), key)
            bar = QWidget()
            layout = QHBoxLayout(bar)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.addWidget(search, 1)
            layout.addWidget(types)
            form.insertRow(0, bar)
        outside = QLabel()
        outside.setObjectName("muted")
        outside.setTextFormat(Qt.TextFormat.PlainText)
        outside.setWordWrap(True)
        outside.hide()
        form.insertRow(1, outside)
        if response is not None:
            bar.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            outside.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
            form.addItem(QSpacerItem(0, 0, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding))
            QWidget.setTabOrder(search, types)
            QWidget.setTabOrder(types, response)
            if lists:
                QWidget.setTabOrder(response, lists[0][1])
        limits = {widget: widget.maximumHeight() for _, widget in lists}
        response_choices = ([(response.itemText(index), response.itemData(index)) for index in range(response.count())]
                            if response is not None else [])
        displayed_choices = response_choices

        def folded(text):
            return "".join(char for char in normalize("NFKD", text.casefold()) if not combining(char))

        def filter_columns():
            nonlocal displayed_choices
            needle = folded(search.text().strip())
            kind = types.currentData() if types is not None else "all"

            def matches(name):
                matches_kind = kind == "all" or (name in numeric_columns) == (kind == "numeric")
                return matches_kind and needle in folded(name)

            shown = 0
            kept = []
            for caption, widget in lists:
                visible = checked_outside = 0
                for index in range(widget.count()):
                    item = widget.item(index)
                    matched = matches(item.text())
                    item.setHidden(not matched)
                    if matched:
                        visible += 1
                    elif item.checkState() == Qt.CheckState.Checked:
                        checked_outside += 1
                widget.setMaximumHeight(min(limits[widget], max(70, 24 * visible + 8)))
                shown += visible
                if checked_outside:
                    kept.append(f"{caption.text()} ({checked_outside})")
            if response is not None:
                current = response.currentData()
                visible_choices = []
                for caption, name in response_choices:
                    if matches(name):
                        visible_choices.append((caption, name))
                        shown += 1
                    elif name == current:
                        visible_choices.append((caption, name))
                        kept.append(f'{self.rows["Response"][0].text()} (1)')
                if visible_choices != displayed_choices:
                    with QSignalBlocker(response):
                        response.clear()
                        for caption, name in visible_choices:
                            response.addItem(caption, name)
                        response.setCurrentIndex(response.findData(current))
                    displayed_choices = visible_choices
            notices = [qt("qt.filtered_selection", fields=" · ".join(kept))] if kept else []
            if types is not None and not shown and (needle or kind != "all"):
                notices.append(qt("qt.anova.column_type_filter.empty"))
            outside.setText("\n".join(notices))
            outside.setVisible(bool(notices))

        def focus_first_match():
            for _, widget in lists:
                if widget.isVisible():
                    for index in range(widget.count()):
                        if not widget.item(index).isHidden():
                            widget.setCurrentRow(index)
                            widget.setFocus()
                            return

        search.textChanged.connect(filter_columns)
        if types is not None:
            types.currentIndexChanged.connect(filter_columns)
        if response is not None:
            response.currentIndexChanged.connect(
                lambda: filter_columns() if search.text() or types.currentData() != "all" else None)
        if lists and (types is not None or self.method == "Hierarchical clustering"):
            lists[0][1].itemChanged.connect(
                lambda: filter_columns() if search.text() or (types is not None and types.currentData() != "all") else None)
        for key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            shortcut = QShortcut(QKeySequence(key), search)
            shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
            shortcut.activated.connect(focus_first_match)
        return search

    def _configure_kmeans_plots(self, form, saved):
        choices = saved
        if not self.current or self.current[0] != self.method:
            defaults = load_preferences(config_path()).get("kmeans_evaluation_plots")
            if isinstance(defaults, list):
                choices = {field: field in defaults for field in kmeans_options.PLOTS}
        group = QGroupBox(qt("qt.kmeans_plot_group"))
        row = QHBoxLayout(group)
        labels = {kmeans_options.WSS_PLOT: "qt.kmeans_elbow_plot",
                  kmeans_options.SILHOUETTE_PLOT: "qt.kmeans_silhouette_plot",
                  kmeans_options.GAP_PLOT: "qt.kmeans_gap_plot"}
        for field, label in labels.items():
            box = QCheckBox(qt(label))
            box.setChecked(bool(choices.get(field, False)))
            box.setToolTip(field_label(field))
            card = QVBoxLayout()
            card.addWidget(box, alignment=Qt.AlignmentFlag.AlignLeft)
            card.addWidget(PlotExample(field, box))
            row.addLayout(card, 1)
            self.controls[field] = (False, box)
            self.rows[field] = (box, box, form)
        form.addRow(group)
        self.add_kmeans_assignment_plot = QCheckBox(qt("qt.kmeans_add_assignment_plot"))
        self.add_kmeans_assignment_plot.setToolTip(qt("qt.kmeans_add_assignment_plot_hint"))
        form.addRow(self.add_kmeans_assignment_plot)
        form.addItem(QSpacerItem(0, 0, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding))
        self.remember_kmeans_plots = QCheckBox(qt("qt.kmeans_plot_defaults"))
        form.addRow(self.remember_kmeans_plots)

    def _sync_kmeans_options(self):
        algorithm = self.controls[kmeans_options.ALGORITHM][1].currentData()
        fields = {field: key == algorithm for key, field in kmeans_options.ITERATION_FIELDS.items()}
        fields[kmeans_options.INITIALIZATION] = algorithm in kmeans_options.ITERATION_FIELDS
        start = self.controls[kmeans_options.INITIALIZATION][1]
        best_of_ten = start.findData(kmeans_options.BEST_OF_TEN)
        start.model().item(best_of_ten).setEnabled(algorithm == kmeans_options.HARTIGAN)
        if algorithm in (kmeans_options.MACQUEEN, kmeans_options.FORGY_LLOYD) and start.currentIndex() == best_of_ten:
            start.setCurrentIndex(start.findData(kmeans_options.KMEANS_PLUS_PLUS))
        scale = self.controls[kmeans_options.SCALE][1].currentData()
        fields[kmeans_reports.SCALED] = scale != kmeans_options.UNSCALED
        if self.method == kmeans_options.CLUSTERING:
            fields[kmeans_options.INITIAL_ROWS] = algorithm in kmeans_options.ITERATION_FIELDS
        else:
            manual = not self.recommend_kmeans.isChecked()
            self.controls["Criterion"][1].setEnabled(not manual)
            self.rows["Criterion"][0].setEnabled(not manual)
            gap = self.controls[kmeans_options.GAP_PLOT][1].isChecked()
            fields.update(dict.fromkeys(("Gap simulations", kmeans_options.GAP_REFERENCE, kmeans_reports.GAP),
                                        not manual or gap))
            fields[KL_SCALING] = not manual
        self._set_field_visibility(fields)

    def _configure_curve_fields(self, form):
        notes = []
        for key in curve_pipeline_dialog.NOTE_KEYS:
            note = QLabel(tr(key))
            note.setWordWrap(True)
            note.setObjectName("muted")
            form.addRow(note)
            notes.append(note)

        choices = [self.controls[name][1] for name in ("Method", curve_pipeline.OPERATION, curve_pipeline.SMOOTHING)]

        def sync():
            method, operation, smoothing = (choice.currentData() for choice in choices)
            pipeline = method == curve_pipeline.PIPELINE
            self._set_field_visibility({"Y": not pipeline, curve_pipeline.Y_COLUMNS: pipeline,
                                        **curve_pipeline.visibility(method, operation, smoothing)})
            visible = curve_pipeline_dialog.notes_visibility(method, smoothing, curve_pipeline.PIPELINE,
                                                            curve_pipeline.SAVITZKY_GOLAY)
            for note, shown in zip(notes, visible):
                form.setRowVisible(note, shown)
            if self.error_field in self.hidden:
                self.clear_field_error(self.error_field)

        columns = self.controls[curve_pipeline.Y_COLUMNS][1]
        x, y = (self.controls[name][1] for name in ("X", "Y"))
        if not any(columns.item(i).checkState() == Qt.CheckState.Checked for i in range(columns.count())):
            for i in range(columns.count()):
                item = columns.item(i)
                if item.text() == y.currentData():
                    item.setCheckState(Qt.CheckState.Checked)
                    break

        def sync_columns():
            for i in range(columns.count()):
                item = columns.item(i)
                flags = item.flags()
                if item.text() == x.currentData():
                    item.setCheckState(Qt.CheckState.Unchecked)
                    flags &= ~Qt.ItemFlag.ItemIsEnabled
                else:
                    flags |= Qt.ItemFlag.ItemIsEnabled
                item.setFlags(flags)

        x.currentIndexChanged.connect(sync_columns)
        sync_columns()
        for choice in choices:
            choice.currentIndexChanged.connect(sync)
        sync()

    def _configure_auc_fields(self, variables, choices, search):
        source = self.controls[auc_uncertainty.INPUT][1]
        x = self.controls["X"][1]
        series_list = self.controls[auc_uncertainty.SERIES_COLUMNS][1]
        note = QLabel()
        note.setWordWrap(True)
        note.setObjectName("infoBanner")
        variables.addRow(note)

        def sync():
            mode = source.currentData()
            mixed = mode == auc_uncertainty.WORKSHEET
            visibility = auc_uncertainty.visibility(mode)
            if mixed:
                checked = [series_list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(series_list.count())
                           if series_list.item(i).checkState() == Qt.CheckState.Checked]
                visibility[auc_uncertainty.CONFIDENCE] = any(
                    choices[key].has_uncertainty for key in checked if key in choices)
            self._set_field_visibility(visibility)
            if search is not None:
                searchable = any(visibility[field] and self.controls[field][1].count() > 8
                                 for field in (auc_uncertainty.REPLICATE_COLUMNS, auc_uncertainty.SERIES_COLUMNS))
                if not searchable:
                    search.clear()
                variables.setRowVisible(search, searchable)
            summary = ui(auc_series.NOTE) if mixed else ""
            if visibility[auc_uncertainty.CONFIDENCE]:
                summary = " ".join(filter(None, (summary, ui(auc_uncertainty.NOTE))))
            note.setText(summary)
            variables.setRowVisible(note, mode != auc_uncertainty.SINGLE)
            if self.error_field in self.hidden:
                self.clear_field_error(self.error_field)

        def filter_series():
            with QSignalBlocker(series_list):
                for i in range(series_list.count()):
                    item = series_list.item(i)
                    candidate = choices.get(item.data(Qt.ItemDataRole.UserRole))
                    uses_x = candidate is not None and x.currentData() in candidate.columns
                    flags = item.flags()
                    if uses_x:
                        item.setCheckState(Qt.CheckState.Unchecked)
                    item.setFlags(flags & ~Qt.ItemFlag.ItemIsEnabled if uses_x else flags | Qt.ItemFlag.ItemIsEnabled)
            sync()

        source.currentIndexChanged.connect(sync)
        x.currentIndexChanged.connect(filter_series)
        series_list.itemChanged.connect(sync)
        filter_series()

    def _configure_power_fields(self, pages):
        notes = {}
        for page, key in (("variables", "design"), ("options", "effect"), ("curve", "curve")):
            note = QLabel(tr(f"power.note.{key}"))
            note.setWordWrap(True)
            pages[page].addRow(note)
            notes[key] = note

        choices = (power_plan.GOAL, power_plan.DESIGN, power_plan.EFFECT_INPUT, power_plan.PAIRED_SD_INPUT)

        def sync():
            current = {name: self.controls[name][1].currentData() for name in choices}
            self._set_field_visibility(power_plan.visibility(current))
            pages["variables"].setRowVisible(notes["design"], current[power_plan.DESIGN] == "Independent t")
            pages["options"].setRowVisible(notes["effect"], current[power_plan.EFFECT_INPUT] == power_plan.MEANS)
            if self.error_field in self.hidden:
                self.clear_field_error(self.error_field)

        for name in choices:
            self.controls[name][1].currentIndexChanged.connect(sync)
        sync()

    def _configure_paired_power(self, pages):
        notes = []
        for page, key in (("variables", "design"), ("options", "effect_empty"), ("curve", "curve")):
            note = QLabel(tr(f"mcnemar.power.note.{key}"))
            note.setWordWrap(True)
            note.setObjectName("muted")
            pages[page].addRow(note)
            notes.append(note)
        effect = notes[1]
        goal = self.controls[mcnemar_power.GOAL][1]
        first = self.controls[mcnemar_power.P01][1]
        second = self.controls[mcnemar_power.P10][1]

        def show(value):
            text = f"{value:.6g}"
            return text.replace(".", ",") if active_language() == "it" else text

        def sync(_value=None):
            self._set_field_visibility(mcnemar_power.visibility({mcnemar_power.GOAL: goal.currentData()}))
            preview = mcnemar_power.effect_preview(first.text(), second.text())
            if preview is None:
                effect.setText(tr("mcnemar.power.note.effect_empty"))
            else:
                difference, discordance = preview
                effect.setText(tr("mcnemar.power.note.effect", difference=show(difference),
                                  discordance=show(discordance)))
            if self.error_field in self.hidden:
                self.clear_field_error(self.error_field)

        goal.currentIndexChanged.connect(sync)
        first.textChanged.connect(sync)
        second.textChanged.connect(sync)
        sync()

    def _configure_cox_fields(self, form, saved_term):
        cox = cox_outputs
        graph = self.controls[cox.GRAPH][1]
        term = self.controls[cox.GRAPH_TERM][1]
        predictors = self.controls["Predictors"][1]
        categories = self.controls["Categorical predictors"][1]
        ties = self.controls[cox_exact.TIES][1]
        strata = self.controls[cox_strata.STRATA][1]
        profiles = self.controls[cox.PROFILES][1]
        note = QLabel(tr("cox.exact.unavailable"))
        note.setWordWrap(True)
        form.addRow(note)
        strata_note = QLabel(tr("cox.strata.limits"))
        strata_note.setObjectName("infoBanner")
        strata_note.setWordWrap(True)
        form.addRow(strata_note)

        def picked(box):
            return [box.item(i).text() for i in range(box.count())
                    if box.item(i).checkState() == Qt.CheckState.Checked]

        def update_terms(selected):
            terms = cox.model_terms(self.data, picked(predictors), picked(categories))
            if selected and selected not in terms:
                terms.append(selected)
            term.clear()
            for name in terms:
                term.addItem(name, name)
            term.setCurrentIndex(max(0, term.findData(selected)))

        def update_profiles(*_args):
            """Profiles are rows of predictor values; a stratified fit adds the stratum column as a field."""
            stratum = [strata.currentData()] if strata.currentData() else []
            profiles.change_predictors([*picked(predictors), *stratum], [*picked(categories), *stratum])

        def sync():
            checks = [self.controls[name][1].isChecked() for name in cox.OUTPUT_FIELDS]
            fields = cox.cox_visibility(checks[0], graph.currentData(), *checks[1:])
            self._set_field_visibility({name: fields[name] for name in (cox.GRAPH_TERM, cox.X_AXIS)}
                                       | {cox.PH_TRANSFORM: self.controls[cox.PH_TEST][1].isChecked()})
            form.setRowVisible(note, ties.currentData() == cox_exact.EXACT)
            form.setRowVisible(strata_note, bool(strata.currentData()))
            if self.error_field in self.hidden:
                self.clear_field_error(self.error_field)

        for box in (predictors, categories):
            box.itemChanged.connect(lambda _item: update_terms(term.currentData()))
            box.itemChanged.connect(update_profiles)
        strata.currentIndexChanged.connect(update_profiles)
        for name in (*cox.OUTPUT_FIELDS, cox.PH_TEST):
            self.controls[name][1].toggled.connect(sync)
        graph.currentIndexChanged.connect(sync)
        ties.currentIndexChanged.connect(sync)
        strata.currentIndexChanged.connect(sync)
        update_terms(saved_term)
        update_profiles()
        sync()

    def _sync_extraction_fields(self):
        output = self.controls[extraction.OUTPUT][1].currentData()
        active = extraction.EXTRACT_FIELDS.get(output, ())
        fields = {field: field in active for choices in extraction.EXTRACT_FIELDS.values() for field in choices}
        fields[extraction.COMPLETE] = output in extraction.EXTRACT_FIELDS and output != "Contingency"
        self._set_field_visibility(fields)
        if self.error_field in self.hidden:
            self.clear_field_error(self.error_field)

    def _show_lognormal_fields(self):
        names = (lognormal_tests.DESIGN, lognormal_tests.INPUT, *lognormal_tests.GROUP_FIELDS)
        options = {name: self.controls[name][1].currentData() for name in names}
        visibility = lognormal_tests.visibility(options[lognormal_tests.DESIGN], options[lognormal_tests.INPUT])
        self._set_field_visibility(visibility)
        if visibility[lognormal_tests.FIRST_GROUP]:
            control = self.controls[lognormal_tests.FIRST_GROUP][1]
            selected = control.currentText()
            labels = list(lognormal_tests.group_choices(self.data, options))
            if selected and selected not in labels:
                labels.append(selected)
            control.clear()
            control.addItems(labels)
            if selected:
                control.setCurrentText(selected)

    def _configure_variance_checks(self, form):
        """Show the variance checks only for ordinary ANOVA, and alpha only when one is selected.

        Hiding the tab does not drop the flags from the recipe: Welch remembers them and ignores them.
        """
        method = self.controls["Method"][1]
        boxes = [self.controls[name][1] for name in (
            variance_assumptions.BROWN, variance_assumptions.BARTLETT, variance_assumptions.FLIGNER)]
        _caption, alpha, alpha_form = self.rows[variance_assumptions.ALPHA]
        note = QLabel(tr("variance.assumptions.note"))
        note.setObjectName("infoBanner")
        note.setWordWrap(True)
        form.insertRow(0, note)

        def sync(*_args):
            ordinary = method.currentData() == "Ordinary"
            index = self.tabs.indexOf(self._variance_scroll)
            if index >= 0:
                if not ordinary and self.tabs.currentWidget() is self._variance_scroll:
                    self.tabs.setCurrentIndex(0)
                self.tabs.setTabVisible(index, ordinary)
            alpha_form.setRowVisible(alpha, ordinary and any(box.isChecked() for box in boxes))

        method.currentIndexChanged.connect(sync)
        for box in boxes:
            box.toggled.connect(sync)
        sync()

    def _configure_lack_of_fit(self, form, scroll):
        """The replicate lack-of-fit test sits on Diagnostics and predictions and needs an unweighted linear fit."""
        from analisi import mlr_weighting
        from analisi.ols_diagnostics import REPLICATE_LACK_OF_FIT

        note = QLabel(tr("mlr.lof.weights"))
        note.setObjectName("infoBanner")
        note.setWordWrap(True)
        form.addRow(note)
        self._lof_note = note
        self._lof_scroll = scroll
        family = self.controls["Family"][1]
        weighting = self.controls[mlr_weighting.GAUSSIAN_WEIGHTING][1]

        def sync(*_args):
            linear = family.currentData() == "Linear"
            weighted = linear and weighting.currentData() not in (None, "", mlr_weighting.UNWEIGHTED)
            self._set_field_visibility({REPLICATE_LACK_OF_FIT: linear})
            index = self.tabs.indexOf(scroll)
            if index >= 0:
                if not linear and self.tabs.currentWidget() is scroll:
                    self.tabs.setCurrentIndex(0)
                self.tabs.setTabVisible(index, linear)
            self.controls[REPLICATE_LACK_OF_FIT][1].setEnabled(linear and not weighted)
            form.setRowVisible(note, weighted)
            if self.error_field in self.hidden:
                self.clear_field_error(self.error_field)

        family.currentIndexChanged.connect(sync)
        weighting.currentIndexChanged.connect(sync)
        sync()

    def _configure_hierarchy_variables(self):
        _, variables, form = self.rows["Variables"]
        master = QCheckBox(ui("All variables"))
        master.setObjectName("hierarchyAllVariables")
        master.setEnabled(variables.count() > 0)
        row, _ = form.getWidgetPosition(variables)
        form.insertRow(row, "", master)

        def reflect_selection():
            count = sum(variables.item(i).checkState() == Qt.CheckState.Checked for i in range(variables.count()))
            if not count:
                master.setCheckState(Qt.CheckState.Unchecked)
            elif count == variables.count():
                master.setCheckState(Qt.CheckState.Checked)
            else:
                master.setCheckState(Qt.CheckState.PartiallyChecked)

        def select_all(checked):
            state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
            with QSignalBlocker(variables):
                for i in range(variables.count()):
                    variables.item(i).setCheckState(state)
            # Refresh the master checkbox and any active search once for the whole list.
            variables.itemChanged.emit(variables.item(0))

        variables.itemChanged.connect(reflect_selection)
        master.clicked.connect(select_all)
        reflect_selection()

    def _configure_linked_hierarchy_graphs(self, saved):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.hierarchy_graphs = {}
        selected = saved.get(HIERARCHY_LINKED) or ()
        for graph in LINKED_GRAPH_TYPES:
            box = QCheckBox(choice_label(graph))
            box.setChecked(graph in selected)
            self.hierarchy_graphs[graph] = box
            layout.addWidget(box)
        caption = QLabel(qt("qt.hierarchy.linked_graphs"))
        caption.setWordWrap(True)
        caption.setBuddy(panel)
        _, primary, form = self.rows["Graph output"]
        row, _role = form.getWidgetPosition(primary)
        form.insertRow(row + 1, caption, panel)
        self.rows[HIERARCHY_LINKED] = caption, panel, form
        direction = self.controls["Direction"][1]
        cuts = {axis: self.controls[f"{axis} cut"][1] for axis in ("Row", "Column")}

        def sync():
            axes = HIERARCHY_DIRECTIONS.get(direction.currentData(), ())
            has_cut = any(cuts[axis].currentData() != "No cut" for axis in axes)
            for graph, box in self.hierarchy_graphs.items():
                axis = DISTANCE_MAPS.get(graph)
                box.setEnabled(graph != primary.currentData() and (axis is None or axis in axes)
                               and (graph != CLUSTERED_DATA_PLOT or has_cut))
            panel.setFocusProxy(next(box for box in self.hierarchy_graphs.values() if box.isEnabled()))

        primary.currentIndexChanged.connect(sync)
        direction.currentIndexChanged.connect(sync)
        for cut in cuts.values():
            cut.currentIndexChanged.connect(sync)
        sync()

    def _configure_anova_grouped_plot(self):
        style = self.controls[anova_grouped.STYLE][1]
        interval = self.controls[anova_grouped.INTERVAL][1]

        def sync():
            centers = style.currentData() != GROUPED_POINTS
            errors = centers and interval.currentData() != "None"
            self._set_field_visibility({
                BAR_DIRECTION: style.currentData() == GROUPED_BARS,
                anova_grouped.INTERVAL: centers,
                INTERVAL_DIRECTION: errors,
                anova_grouped.OVERLAY: centers,
                anova_grouped.CONFIDENCE: errors and interval.currentData() == "Confidence interval",
            })

        style.currentIndexChanged.connect(sync)
        interval.currentIndexChanged.connect(sync)
        sync()

    def _sync_cluster_overlay_rows(self, visible):
        settings = {name: self.controls[name][1].currentData() for name in ("Ellipse", "Center marker", "Fill", "Border")}
        toggles = ellipse_workbench.ellipse_visibility(settings)
        dependent = ("Ellipse grouping", "Level (%)", *ellipse_workbench.CLUSTER_APPEARANCE_OPTIONS)
        fields = {"Ellipse": visible, **{name: visible and toggles[name] for name in dependent}}
        if self.ellipse_groups is not None and ellipse_groups.GROUP_STYLES in self.rows:
            fields[ellipse_groups.GROUP_STYLES] = self.ellipse_groups.is_available(visible)
        self._set_field_visibility(fields)

    def _retain_overlay_options(self, options, fields, *, optional=()):
        saved = self._saved()
        for name, kind in fields.items():
            if name not in options:
                if name in saved and (name in self.hidden or name not in self.controls):
                    options[name] = deepcopy(saved[name])
                continue
            default = kind[0] if isinstance(kind, tuple) else "" if kind == TEXT else kind
            if name not in optional and name not in saved and options[name] == default:
                options.pop(name)

    def _configure_friedman_pairs(self):
        """Show the paired-rank method only while a comparison family is active, and Holm in place of Dunn's adjustment."""
        from analisi import friedman_pairs as pairs
        from analisi.inference import DUNN, DUNN_ADJUSTMENT
        note = QLabel(tr("frp.note.dialog"))
        note.setObjectName("contextHint")
        note.setWordWrap(True)
        self.friedman_pair_note = note
        if pairs.COMPARISON_METHOD in self.rows:
            self.rows[pairs.COMPARISON_METHOD][2].addRow(note)
        family = self.controls[DUNN][1]
        method = self.controls[pairs.COMPARISON_METHOD][1]

        def refresh(*_args):
            active = family.currentData() not in (None, "None")
            paired = method.currentData() == pairs.PAIRED
            self._set_field_visibility({
                pairs.COMPARISON_METHOD: active,
                pairs.P_CALCULATION: active and paired,
                pairs.REPLICATIONS: active and paired,
                pairs.SEED: active and paired,
                DUNN_ADJUSTMENT: active and not paired,
            })
            note.setVisible(active and paired)

        family.currentIndexChanged.connect(refresh)
        method.currentIndexChanged.connect(refresh)
        refresh()

    def _set_field_visibility(self, fields):
        for name, visible in fields.items():
            caption, control, form = self.rows[name]
            form.setRowVisible(control, visible)
            if caption is not control and form.getWidgetPosition(caption)[0] not in (-1, form.getWidgetPosition(control)[0]):
                form.setRowVisible(caption, visible)  # a full-width field has its caption on the row above
            if visible:
                self.hidden.discard(name)
            else:
                self.hidden.add(name)

    def _configure_grouped_interval_direction(self):
        source, graph_style, placement, interval, summary_error = [
            self.controls[name][1] for name in ("Input", "Graph style", "Placement of groups", "Interval",
                                                "Summary error")
        ]

        def sync():
            active_interval = summary_error if source.currentData() == SUMMARIES else interval
            can_draw = placement.currentData() not in STACKED_PLACEMENTS and graph_style.currentData() != GROUPED_RANGE
            self._set_field_visibility({INTERVAL_DIRECTION: can_draw and active_interval.currentData() != "None"})

        for control in (source, graph_style, placement, interval, summary_error):
            control.currentIndexChanged.connect(sync)
        sync()

    def focus_field(self, name, error=None):
        if self.reshape is not None:
            return self.reshape.focus(name, error)
        if self.pivot is not None:
            return self.pivot.focus(name, error)
        if self.join is not None:
            return self.join.focus(name, error)
        if self.multinomial is not None:
            return self.multinomial.focus(name, error)
        if self.firth is not None:
            return self.firth.focus(name, error)
        if self.quantile is not None:
            return self.quantile.focus(name, error)
        if self.hurdle is not None:
            return self.hurdle.focus(name, error)
        if self.canonical is not None:
            return self.canonical.focus(name, error)
        if self.pls is not None:
            return self.pls.focus(name, error)
        if self.ridge is not None:
            return self.ridge.focus(name, error)
        if self.ridge_logit is not None:
            return self.ridge_logit.focus(name, error)
        if self.elastic_net is not None:
            return self.elastic_net.focus(name, error)
        if self.enet_logit is not None:
            return self.enet_logit.focus(name, error)
        if self.huber is not None:
            return self.huber.focus(name, error)
        if self.theil_sen is not None:
            return self.theil_sen.focus(name, error)
        if self.lda is not None:
            return self.lda.focus(name, error)
        if self.distance_correlation is not None:
            return self.distance_correlation.focus(name, error)
        if self.permanova is not None:
            return self.permanova.focus(name, error)
        if self.sign_test is not None:
            return self.sign_test.focus(name, error)
        if self.cramer_von_mises is not None:
            return self.cramer_von_mises.focus(name, error)
        if self.pitman_morgan is not None:
            return self.pitman_morgan.focus(name, error)
        if self.mann_kendall is not None:
            return self.mann_kendall.focus(name, error)
        if self.cmh_strata is not None:
            return self.cmh_strata.focus(name, error)
        if self.control_chart is not None:
            return self.control_chart.focus(name, error)
        if self.gage_rr is not None:
            return self.gage_rr.focus(name, error)
        if self.process_capability is not None:
            return self.process_capability.focus(name, error)
        if self.replicate_traces is not None:
            return self.replicate_traces.focus(name, error)
        if self.dumbbell is not None:
            return self.dumbbell.focus(name, error)
        if self.ternary is not None:
            return self.ternary.focus(name, error)
        if self.manova is not None:
            return self.manova.focus(name, error)
        if self.pcoa is not None:
            return self.pcoa.focus(name, error)
        if self.kmedoids is not None:
            return self.kmedoids.focus(name, error)
        if self.permanova_factorial is not None:
            return self.permanova_factorial.focus(name, error)
        if self.fine_gray is not None:
            return self.fine_gray.focus(name, error)
        if self.time_roc is not None:
            return self.time_roc.focus(name, error)
        if self.pca_supplementary is not None and self.pca_supplementary.focus(name, error):
            return True
        if self.meta_subgroups is not None and self.meta_subgroups.focus(name, error):
            return True
        if self.meta_cumulative is not None and self.meta_cumulative.focus(name, error):
            return True
        if self.kmeans_new is not None and self.kmeans_new.focus(name, error):
            return True
        if self.cox_validation is not None and self.cox_validation.focus(name, error):
            return True
        if self.method == curve_pipeline.CURVE_METHOD and name == "Y" and name in self.hidden:
            name = curve_pipeline.Y_COLUMNS
        row = self.rows.get(name)
        if row is None:
            return False
        caption, widget, form = row
        for index in range(self.tabs.count()):
            scroll = self.tabs.widget(index)
            if scroll.widget().layout() is form:
                self.tabs.setCurrentIndex(index)
                scroll.ensureWidgetVisible(widget)
                break
        # A compound editor puts the cursor on the cell the error is about.
        # ``field`` is optional: the marginal-means panel uses it, the other editors do not.
        handler = getattr(widget, "focus_problem", None)
        handled = False
        if handler is not None:
            try:
                handled = handler(error, field=name)
            except TypeError:
                handled = handler(error)
        if not handled:
            widget.setFocus()
        return True

    # -- values ----------------------------------------------------------------------------------
    def options(self):
        if self.reshape is not None:
            return self.reshape.options()
        if self.pivot is not None:
            return self.pivot.options()
        if self.join is not None:
            return self.join.options()
        if self.multinomial is not None:
            return self.multinomial.options()
        if self.firth is not None:
            return self.firth.options()
        if self.quantile is not None:
            return self.quantile.options()
        if self.hurdle is not None:
            return self.hurdle.options()
        if self.canonical is not None:
            return self.canonical.options()
        if self.pls is not None:
            return self.pls.options()
        if self.ridge is not None:
            return self.ridge.options()
        if self.ridge_logit is not None:
            return self.ridge_logit.options()
        if self.elastic_net is not None:
            return self.elastic_net.options()
        if self.enet_logit is not None:
            return self.enet_logit.options()
        if self.huber is not None:
            return self.huber.options()
        if self.theil_sen is not None:
            return self.theil_sen.options()
        if self.lda is not None:
            return self.lda.options()
        if self.distance_correlation is not None:
            return self.distance_correlation.options()
        if self.permanova is not None:
            return self.permanova.options()
        if self.sign_test is not None:
            return self.sign_test.options()
        if self.cramer_von_mises is not None:
            return self.cramer_von_mises.options()
        if self.pitman_morgan is not None:
            return self.pitman_morgan.options()
        if self.mann_kendall is not None:
            return self.mann_kendall.options()
        if self.cmh_strata is not None:
            return self.cmh_strata.options()
        if self.control_chart is not None:
            return self.control_chart.options()
        if self.gage_rr is not None:
            return self.gage_rr.options()
        if self.process_capability is not None:
            return self.process_capability.options()
        if self.replicate_traces is not None:
            return self.replicate_traces.options()
        if self.dumbbell is not None:
            return self.dumbbell.options()
        if self.ternary is not None:
            return self.ternary.options()
        if self.manova is not None:
            return self.manova.options()
        if self.pcoa is not None:
            return self.pcoa.options()
        if self.kmedoids is not None:
            return self.kmedoids.options()
        if self.permanova_factorial is not None:
            return self.permanova_factorial.options()
        if self.fine_gray is not None:
            return self.fine_gray.options()
        if self.time_roc is not None:
            return self.time_roc.options()
        options = {}
        partition_graph = self.method == kmeans_reports.PARTITION_GRAPH
        pca_method = self.method == pca_supplementary_dialog.engine.METHOD
        for name, (kind, control) in self.controls.items():
            if partition_graph and name in kmeans_reports.PARTITION_AXES:
                if name != kmeans_reports.PARTITION_COUNT or not self.follow_partition_count:
                    options[name] = control.currentData()
                continue
            if name in self.hierarchy_projection_fields:
                if name not in self.hidden and control.currentData() is not None:
                    options[name] = control.currentData()
                continue
            if self.method == kappa.METHOD and name in kappa_form.TYPED_FIELDS:
                options[name] = kappa_text.read_typed(control.text())
                continue
            if self.method == fleiss.METHOD and name in fleiss_kappa_dialog.KEEP_HIDDEN:
                options[name] = fleiss_kappa_dialog.read_option(name, control)
                continue
            if self.method == kripp.METHOD and name in krippendorff_alpha_dialog.KEEP_HIDDEN:
                value = krippendorff_alpha_dialog.read_option(name, control)
                if value is not krippendorff_alpha_dialog.OMIT:
                    options[name] = value
                continue
            if self.method == lin_ccc.METHOD and name in lin_ccc_dialog.KEEP_HIDDEN:
                options[name] = lin_ccc_dialog.read_option(name, control)
                continue
            if self.method == efa.METHOD and name in factor_analysis_dialog.KEEP_HIDDEN:
                options[name] = factor_analysis_dialog.read_option(name, control)
                continue
            if name in self.hidden:
                continue
            if (self.method == auc_uncertainty.METHOD and name == auc_uncertainty.INPUT
                    and control.currentData() == auc_uncertainty.SINGLE):
                continue
            if name == linear_replicates.MODE and control.currentData() == linear_replicates.SINGLE:
                continue
            if self.method == "Linear regression" and name in (linear_fit.FIX_POINT, linear_departure.OPTION) and not control.isChecked():
                continue
            if name in (MATCHING, REPEATED_SUMMARY) and (not control.isEnabled() or not control.isChecked()):
                continue
            if name in (REPORT_LOG_IC50, *TTEST_PLOTS, *rank_graphs.RANK_PLOTS) and not control.isChecked():
                continue
            if name == hodges_lehmann.ESTIMATE and not control.isChecked():
                continue
            if (name == hodges_lehmann.LEVEL and hodges_lehmann.ESTIMATE in self.controls
                    and not self.controls[hodges_lehmann.ESTIMATE][1].isChecked()):
                continue
            if name == wilcoxon_walsh.ESTIMATE and not control.isChecked():
                continue
            if (name == wilcoxon_walsh.LEVEL and wilcoxon_walsh.ESTIMATE in self.controls
                    and not self.controls[wilcoxon_walsh.ESTIMATE][1].isChecked()):
                continue
            if self.method == "Nonlinear regression" and name == MERGE_REPLICATES and not control.isChecked():
                continue
            if kind == "kept":
                options[name] = deepcopy(control)
            elif kind in (MULTIPLE, OPTIONAL_MULTIPLE):
                series = self.method == auc_uncertainty.METHOD and name == auc_uncertainty.SERIES_COLUMNS
                value = [control.item(i).data(Qt.ItemDataRole.UserRole) if series else control.item(i).text()
                         for i in range(control.count())
                         if control.item(i).checkState() == Qt.CheckState.Checked]
                if kind == MULTIPLE and not value:
                    raise FieldError(name, qt("qt.select_columns", name=field_label(name)))
                # Keep the XY tab of the surviving series when an existing multi-series recipe is narrowed.
                if (self.method == curve_pipeline.CURVE_METHOD and name == curve_pipeline.Y_COLUMNS
                        and len(value) == 1 and name not in self._saved()):
                    options["Y"] = value[0]
                else:
                    options[name] = value
            elif type(kind) is bool:
                options[name] = control.isChecked()
            elif self.method == power_plan.METHOD and name in power_plan.NUMBER_FIELDS:
                options[name] = control.toPlainText() if name == power_plan.GROUP_MEANS else control.text()
            elif self.method == mcnemar_power.METHOD and name in mcnemar_power.NUMBER_FIELDS:
                options[name] = control.text()
            elif self.method == rmst.METHOD and name in rmst_form.NUMBER_FIELDS:
                options[name] = rmst_dialog.read_number(control.text())
            elif self.method == rmst.METHOD and name == rmst.REFERENCE:
                options[name] = control.currentData()
            elif self.method == cox_outputs.METHOD and name == cox_outputs.GRAPH_TERM:
                options[name] = control.currentData() or ""
            elif isinstance(control, (Profiles, ordinal_options.OrderEditor, weibull_options.Times, kappa_options.CategoryOrder,
                                      meta_regression_dialog.MultilineText, cochran_q_dialog.ConditionOrder,
                                      missing_patterns_dialog.OrderedColumnPicker,
                                      parallel_binding.AxisOrderTable, alluvial_binding.StageOrderEditor,
                                      alluvial_binding.LevelOrdersEditor, set_intersections_binding.SetOrderEditor,
                                      ridgeline_binding.GroupOrderWidget, ridgeline_binding.WideColumnOrderWidget,
                                      jt_dialog.ColumnOrder, jt_dialog.LevelOrder,
                                      page_dialog.ConditionOrder, nominal_dialog.CategoryOrder,
                                      skillings_dialog.ConditionOrder, PairList, SeriesCoefficients)):
                options[name] = control.values()
            elif isinstance(control, SeedEditor):
                options.update(control.values())
            elif isinstance(control, QSpinBox):
                options[name] = int(control.value())
            elif type(kind) in (int, float):
                text = control.text().strip()
                if pca_method and not text and name in pca_overlays.OPTIONAL_NUMBERS:
                    continue
                try:
                    value = type(kind)(decimal_comma(text) if type(kind) is float else text)
                except ValueError:
                    raise FieldError(name, qt("qt.whole_number" if type(kind) is int else "qt.number",
                                              name=field_label(name))) from None
                if type(kind) is float and not np.isfinite(value):
                    raise FieldError(name, qt("qt.number", name=field_label(name)))
                options[name] = value
            elif isinstance(control, VisitOrder):
                options[name] = control.values()
            elif kind == TEXT:
                options[name] = control.text()
            elif self.method == bubble_engine.BUBBLE and name in (bubble_engine.CATEGORY_COLORS, bubble_engine.SHAPE_MAP):
                options[name] = control.mapping()
            elif self.method == bubble_engine.BUBBLE and name in (
                bubble_engine.FIXED_SHAPE, bubble_engine.MISSING_SHAPE, bubble_engine.PALETTE,
            ):
                options[name] = control.value()
            elif kind in (TERM_LIST, select_editor.EDITOR, plot_function.CURVE_LIST, transpose_xy.SETS_LIST,
                          PAIRWISE_PAIR_LIST, ols_compare.INTERACTION_LIST):
                options[name] = control.values()
            elif kind == CONTRAST_LIST:
                options.update(control.values())  # the four planned-contrast keys, or none
            elif kind == MEANS_PANEL:
                options.update(control.values())  # the four marginal-mean keys, or none while the option is off
            elif kind == COVARIATE_PANEL:
                options.update(control.values())  # covariate names, references and terms, or nothing
            elif kind in ANCOVA_PANELS:
                options.update(control.values())  # the keys of the panel, or none while its switch is off
            elif kind == EQUATION_TEXT:
                options[name] = control.toPlainText().strip()
            elif kind == PARAMETER_LIST:
                options[name] = control.values()
            elif kind == global_catalog.TABLE:
                options.update(control.values())
            elif kind in (global_fit.PARAMETER_LIST, global_fit.SERIES_LIST):
                value = control.values()
                if value or self.method != global_catalog.METHOD:
                    options[name] = value
            elif kind == GROUP_CHOICE:
                value = control.currentText()
                options[name] = value if self.method in ("Kaplan–Meier survival", lognormal_tests.LOGNORMAL) else value.strip()
            else:
                value = control.currentData()
                if value is None:
                    value = control.currentText()
                if kind == OPTIONAL:
                    value = value or None
                elif kind is None and not value:
                    raise FieldError(name, qt("qt.choose_column", name=field_label(name)))
                options[name] = value
        if self.method == kmeans_options.SELECTION:
            if not self.recommend_kmeans.isChecked():
                options["Criterion"] = kmeans_options.MANUAL_COMPARISON
            saved = self._saved()
            for name in ("Gap simulations", kmeans_options.GAP_REFERENCE, kmeans_reports.GAP, KL_SCALING):
                if name in self.hidden and name in saved:
                    options[name] = saved[name]
        if self.method == ellipse_groups.METHOD:
            saved = self._saved()
            for name in self.hidden:
                if name in self.controls and name in saved:
                    options[name] = deepcopy(saved[name])
            if self.ellipse_groups.styles:
                options[ellipse_groups.GROUP_STYLES] = deepcopy(self.ellipse_groups.styles)
        if partition_graph or self.method == HIERARCHY_GRAPH:
            if options.get("Ellipse") == ellipse_workbench.NONE:
                options.pop("Ellipse")
            self._retain_overlay_options(options, ellipse_workbench.CLUSTER_APPEARANCE_OPTIONS)
            if self.ellipse_groups is not None:
                if self.ellipse_groups.styles:
                    options[ellipse_groups.GROUP_STYLES] = deepcopy(self.ellipse_groups.styles)
            elif ellipse_groups.GROUP_STYLES in self._saved():
                options[ellipse_groups.GROUP_STYLES] = deepcopy(self._saved()[ellipse_groups.GROUP_STYLES])
        if pca_method:
            saved = self._saved()
            for name in pca_overlays.OPTIONS.keys() & self.hidden:
                if name in saved:
                    options[name] = deepcopy(saved[name])
            self._retain_overlay_options(options, pca_overlays.APPEARANCE_OPTIONS, optional=pca_overlays.OPTIONAL_NUMBERS)
        if self.icc is not None:
            options = self.icc.ordered(options)  # raters in the order they were ticked
        if self.ecdf is not None:
            options = self.ecdf.ordered(options)  # series in the order they were ticked
        if self.pareto is not None:
            options = self.pareto.canonical(options)
        if self.mosaic is not None:
            options = self.mosaic.canonical(options)
        if self.alluvial is not None:
            options = self.alluvial.canonical(options)
        if self.set_intersections is not None:
            options = self.set_intersections.canonical(options)
        if self.calendar is not None:
            options = self.calendar.canonical(options)
        if self.marginal_scatter is not None:
            options = self.marginal_scatter.canonical(options)
        if self.parallel is not None:
            options = self.parallel.ordered(options)
        if self.waterfall is not None:
            options = self.waterfall.canonical(options)
        if self.ridgeline is not None:
            options = self.ridgeline.canonical(options)
        if self.method == CORRELATION_MATRIX and options.get(GRAPH_FIELD) == GRAPH_SCATTER:
            validate_scatter_variables(options.get("Variables", ()))
        display_fields = result_display.fields(self.method)
        if display_fields:
            display_options = {name: options.pop(name) for name in display_fields if name in options}
            options.update(result_display.canonical(display_options))
        if self.method in (rank_tests.MANN_WHITNEY, rank_tests.WILCOXON):
            if options.get(rank_tests.P_VALUE) == rank_graphs.LEGACY_P_METHOD:
                for key in (rank_tests.P_VALUE, rank_tests.ALTERNATIVE, rank_tests.CONTINUITY,
                            rank_tests.ZERO_DIFFERENCES):
                    options.pop(key, None)
        if self.method == "Kaplan–Meier survival":
            options = weighted_logrank.canonical(options)
        if self.method == kmeans_options.SELECTION and self.add_kmeans_assignment_plot.isChecked():
            options[kmeans_reports.ASSIGNMENTS] = True
            options[kmeans_reports.ADD_PARTITION_GRAPH] = True
        if self.method == "Hierarchical clustering":
            linked = [name for name, box in self.hierarchy_graphs.items() if box.isEnabled() and box.isChecked()]
            if linked:
                options[HIERARCHY_LINKED] = linked
            saved = self._saved()
            for key in (SCALE_AVAILABLE, NUMBERED_ROWS):
                if not self.current or self.current[0] != self.method:
                    options[key] = True
                elif key in saved:
                    options[key] = saved[key]
            for key in GAP_OPTIONS:
                if key in saved:
                    options.setdefault(key, saved[key])
        if self.pca_supplementary is not None:
            options.update(self.pca_supplementary.options())
        if self.meta_subgroups is not None:
            options.update(self.meta_subgroups.options())
        if self.meta_cumulative is not None:
            options.update(self.meta_cumulative.options())
        if self.kmeans_new is not None:
            options.update(self.kmeans_new.options())
        if self.cox_validation is not None:
            options.update(self.cox_validation.options())
        if self.method == anova_diagnostics.METHOD:
            return {**self._saved(), **options}
        return self.anova.canonical(options) if self.anova is not None else options

    def _configure_partial(self, form):
        note = QLabel(tr("partial.note"))
        note.setObjectName("infoBanner")
        note.setWordWrap(True)
        form.addRow(note)
        self.partial_note = note
        variables = self.controls[partial_correlation.VARIABLES][1]
        covariates = self.controls[partial_correlation.COVARIATES][1]

        def release(source, other):
            chosen = {source.item(row).text() for row in range(source.count())
                      if source.item(row).checkState() == Qt.CheckState.Checked}
            other.blockSignals(True)
            for row in range(other.count()):
                item = other.item(row)
                if item.text() in chosen and item.checkState() == Qt.CheckState.Checked:
                    item.setCheckState(Qt.CheckState.Unchecked)
            other.blockSignals(False)

        variables.itemChanged.connect(lambda _item: release(variables, covariates))
        covariates.itemChanged.connect(lambda _item: release(covariates, variables))

    def accept(self):
        try:
            options = global_fit.confirm(self, self.options())
            if self.method == "Linear regression":
                linear_replicates.selected_group(self.data, options)
            if self.method == global_catalog.METHOD:
                global_catalog.check_global_weighting(self.data, options)
            if self.method == CUSTOM_EQUATION:
                coefficient_links.check_single(options)
            if self.method == "Kaplan–Meier survival":
                check_survival_options(self.data, options)
            if self.method == "t-test":
                ttest_options.preserve_direction(options, self.data)
            if self.method in (rank_tests.MANN_WHITNEY, rank_tests.WILCOXON):
                rank_graphs.rank_plot_options(self.method, options)
                if not rank_tests.is_legacy(options):
                    rank_tests.check_options(self.method, options)
                if self.method == rank_tests.MANN_WHITNEY:
                    hodges_lehmann.check_options(options)
                if self.method == rank_tests.WILCOXON:
                    wilcoxon_walsh.check_options(options)
            if self.method == lognormal_tests.LOGNORMAL:
                lognormal_tests.check_grouped(self.data, options)
            if self.method in regression_range.METHODS:
                ranges = regression_range.normalize(options)
                fit_data = regression_range.fitting_rows(self.data, options.get("X"), ranges)
            if self.method == "Nonlinear regression" and options.get(MERGE_REPLICATES):
                replicate_groups(fit_data, options)
            if self.anova is not None:
                self.anova.check(options)  # the engine's cheap checks; the fit stays on the worker
            if self.method == anova_grouped.METHOD:
                anova_grouped.check_plot_options(options)
            if self.method == partial_correlation.METHOD:
                partial_correlation.check_options(self.data, options)
            if self.stability is not None:
                self.stability.check(options)  # the engine's checks and budgets; the fits stay on the worker
            if self.repeated is not None:
                self.repeated.check(options)  # recipe and worksheet checks; the bootstrap stays on the worker
            if self.sphericity is not None:
                self.sphericity.check(options)  # the design check of the corrections; the fit stays on the worker
            if self.icc is not None:
                self.icc.check(options)  # recipe and worksheet checks; the bootstrap stays on the worker
            if self.ecdf is not None:
                self.ecdf.check(options)  # recipe and worksheet checks before the worker starts
            if self.interaction is not None:
                self.interaction.check(options)
            if self.precision is not None:
                self.precision.check(options)  # recipe and worksheet checks; the bootstrap stays on the worker
            if self.raincloud is not None:
                self.raincloud.check(options)
            if self.pareto is not None:
                self.pareto.check(options)
            if self.mosaic is not None:
                self.mosaic.check(options)
            if self.alluvial is not None:
                self.alluvial.check(options)
            if self.set_intersections is not None:
                self.set_intersections.check(options)
            if self.calendar is not None:
                self.calendar.check(options)
            if self.marginal_scatter is not None:
                self.marginal_scatter.check(options)
            if self.parallel is not None:
                self.parallel.check(options)
            if self.waterfall is not None:
                self.waterfall.check(options)
            if self.ridgeline is not None:
                self.ridgeline.check(options)
            if self.method == mean_permutation.METHOD:
                mean_permutation.check_options(self.data, options)
            if self.method == yuen.METHOD:
                if options.get(yuen.INPUT) == yuen.GROUPED and yuen.GROUP_ORDER in self._saved():
                    options[yuen.GROUP_ORDER] = self._saved()[yuen.GROUP_ORDER]
                yuen.check_options(self.data, options)
            if self.method == brunner_munzel.METHOD:
                brunner_munzel.check_options(self.data, options)
            if self.method == mood_median.METHOD:
                mood_median.check_options(self.data, options)
            if self.method == jonckheere.METHOD:
                jonckheere.check_options(self.data, options)
            if self.method == page_engine.METHOD:
                page_engine.check_options(self.data, options)
            if self.method == nominal.METHOD:
                nominal.check_options(self.data, options)
            if self.method == skillings.METHOD:
                skillings.check_options(self.data, options)
            if self.method == quade.METHOD:
                quade.check_options(self.data, options)
            if self.method == van_elteren.METHOD:
                van_elteren.check_options(self.data, options)
            if self.method == lepage.METHOD:
                lepage.check_options(self.data, options)
            if self.method == ansari_bradley.METHOD:
                ansari_bradley.check_options(self.data, options)
            if self.method == anderson_darling.METHOD:
                anderson_darling.check_options(self.data, options)
            if self.method == rosner.METHOD:
                rosner.check_options(self.data, options)
            if self.method == "Interpolate a standard curve":
                calibration.check_calibration_options(self.data, options)
            if self.method == auc_uncertainty.METHOD:
                if options.get(auc_uncertainty.INPUT) == auc_uncertainty.WORKSHEET:
                    auc_series.check_options(self.data, options)
                else:
                    auc_uncertainty.check_options(self.data, options)
            if self.method == XY_METHOD:
                converted = self.graph_type_source is not None and self.graph_type_source[0] != self.method
                check_xy_options(self.data, retain_recipe_options(options, self._saved()),
                                 "linear" if converted else self.xy_left_scale)
            if self.method == SELECT_TRANSFORM:
                check_select_transform(self.data, options)
            if self.method == xy_transform.METHOD:
                xy_transform.check_options(self.data, options)
            if self.method == curve_pipeline.CURVE_METHOD and options.get("Method") == curve_pipeline.PIPELINE:
                curve_pipeline.check_options(self.data, options)
            if self.method == extraction.EXTRACT_REARRANGE:
                extraction.check_options(self.data, options)
            if self.method == "Hierarchical clustering":
                check_hierarchical_options(self.data, options)
            if self.method == HIERARCHY_GRAPH:
                check_hierarchy_view(self.data, options)
            if self.method in kmeans_options.METHODS:
                if self.remember_kmeans_fit.isChecked():
                    fit_settings = {key: value for key, value in options.items() if key not in self.hidden}
                    kmeans_preferences.check_counts(fit_settings)
                kmeans_options.scale(options)
                kmeans_options.fit_options(self.method, self.data, options)
            if self.method == kmeans_reports.MODEL_GRAPH:
                kmeans_reports.check_model_plot(self.data, options)
            if self.method == kmeans_reports.PARTITION_GRAPH:
                kmeans_reports.check_partition_plot(self.data, options)
            logistic_validation.check(self, options)  # Validate binary logistic model: no fit before the worker
            if self.reshape is not None:
                self.reshape.check(options)  # keys and levels only; the matrix is built on the worker
            if self.pivot is not None:
                self.pivot.check(options)  # keys, levels and sizes only; the statistics run on the worker
            if self.join is not None:
                self.join.check(options)
            if self.multinomial is not None:
                self.multinomial.check(options)
            if self.firth is not None:
                self.firth.check(options)
            if self.quantile is not None:
                self.quantile.check(options)
            if self.hurdle is not None:
                self.hurdle.check(options)
            if self.canonical is not None:
                self.canonical.check(options)
            if self.pls is not None:
                self.pls.check(options)
            if self.ridge is not None:
                self.ridge.check(options)
            if self.ridge_logit is not None:
                self.ridge_logit.check(options)
            if self.elastic_net is not None:
                self.elastic_net.check(options)
            if self.enet_logit is not None:
                self.enet_logit.check(options)
            if self.huber is not None:
                self.huber.check(options)
            if self.theil_sen is not None:
                self.theil_sen.check(options)
            if self.lda is not None:
                self.lda.check(options)
            if self.distance_correlation is not None:
                self.distance_correlation.check(options)
            if self.permanova is not None:
                self.permanova.check(options)
            if self.sign_test is not None:
                self.sign_test.check(options)
            if self.cramer_von_mises is not None:
                self.cramer_von_mises.check(options)
            if self.pitman_morgan is not None:
                self.pitman_morgan.check(options)
            if self.mann_kendall is not None:
                self.mann_kendall.check(options)
            if self.cmh_strata is not None:
                self.cmh_strata.check(options)
            if self.control_chart is not None:
                self.control_chart.check(options)
            if self.gage_rr is not None:
                self.gage_rr.check(options)
            if self.process_capability is not None:
                self.process_capability.check(options)
            if self.replicate_traces is not None:
                self.replicate_traces.check(options)
            if self.dumbbell is not None:
                self.dumbbell.check(options)
            if self.ternary is not None:
                self.ternary.check(options)
            if self.manova is not None:
                self.manova.check(options)
            if self.pcoa is not None:
                self.pcoa.check(options)
            if self.kmedoids is not None:
                self.kmedoids.check(options)
            if self.permanova_factorial is not None:
                self.permanova_factorial.check(options)
            if self.fine_gray is not None:
                self.fine_gray.check(options)
            if self.time_roc is not None:
                self.time_roc.check(options)
            if self.pca_supplementary is not None:
                self.pca_supplementary.check(options)
                view = options.get(pca_graphs.GRAPH, pca_graphs.SCORES)
                appearance = self._saved().get(pca_overlays.SAVED_APPEARANCE)
                pca_overlays.configuration({**options, pca_overlays.SAVED_APPEARANCE: appearance},
                                           view in pca_graphs.POINT_VIEWS, options.get(pca_graphs.COLOR_GROUPS))
            if self.meta_subgroups is not None:
                self.meta_subgroups.check(options)
            if self.meta_cumulative is not None:
                self.meta_cumulative.check(options)
            if self.kmeans_new is not None:
                self.kmeans_new.check(options)
            if self.cox_validation is not None:
                self.cox_validation.check(options)
            if self.method == cluster_silhouette.METHOD:
                cluster_silhouette.check_options(self.data, options)
            if self.method == bubble_engine.BUBBLE:
                bubble_engine.check_options(self.data, options)
            if self.method == plot_function.PLOT_FUNCTION:
                model = plot_function.check_model(options)
                plot_function.check_curves(model, options.get(plot_function.CURVES))
            if self.method == power_plan.METHOD:
                options = power_plan.normalized_options(options, power_plan.check_options(options))
            if self.method == mcnemar_power.METHOD:
                options = mcnemar_power.normalized_options(options)
            if self.method == cox_outputs.METHOD:
                if cox_intervals.is_counting(options):  # outputs, ties and column roles; the fit runs on the worker
                    cox_intervals.check_options(options, self.data)
                elif cox_exact.is_exact(options):
                    cox_exact.check_outputs(options)
                else:
                    cox_outputs.graph_view(options)
                    if cox_strata.column_of(options):  # roles and unverified outputs; the fit runs on the worker
                        cox_strata.check_roles(options, self.data)
                        cox_strata.check_outputs(options)
            if self.method == "Descriptive statistics" and options.get(SUMMARY_FORMAT) == GEOMETRIC_REPORT:
                summary_confidence(options)
            if self.method == tolerance.TOLERANCE:
                tolerance.check_options(self.data, options)
            if self.method == metareg.METHOD:
                metareg.check_options(self.data, options)
            if self.method == weibull.METHOD:
                weibull.Settings(options)  # Worksheet validation and the fit run on the worker.
            if self.method == ordinal.ORDINAL_LOGIT:
                ordinal.check_dialog_options(self.data, options, self.controls[ordinal.ORDER][1].state.observed)
            if self.method == rmst.METHOD:
                rmst.check_options(self.data, options)
            if self.method == kappa.METHOD:
                kappa.check_options(self.data, options)
            if self.method == cochran.METHOD:
                cochran.check_options(self.data, options)
            if self.method == fleiss.METHOD:
                fleiss.check_options(self.data, options)
            if self.method == kripp.METHOD:
                kripp.check_options(self.data, options)
            if self.method == lin_ccc.METHOD:
                lin_ccc.check_options(self.data, options)
            if self.method == efa.METHOD:
                efa.check_options(self.data, options)
            if self.method == SUMMARY_TWOWAY:
                summary_twoway.check_options(self.data, options)
            if self.method == "Deming regression":
                prune_deming(options, self._saved())
                check_deming(self.data, options)
            if self.method == PASSING_BABLOK:
                check_passing(options)
            if self.method == "Mixed-effects model (REML)":
                check_mixed_options(self.data, options)
            if self.method == "Multiple regression" and options.get("Family") == "Linear":
                ols_compare.check_dialog(self.data, options)  # the second model's fields; no fit before the worker
        except FieldError as error:
            self.show_error(self.anova.message(error) if self.anova is not None else error, error.field)
            return
        except (ValueError, OverflowError) as error:
            self.show_error(error)
            return
        if (self.method in (rank_tests.MANN_WHITNEY, rank_tests.WILCOXON) and self._rank_legacy_start
                and not rank_tests.is_legacy(options)):
            answer = QMessageBox.question(
                self,
                tr("rank.legacy.migrate_title"),
                tr("rank.legacy.migrate_body"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        if self.method == GROUPED_GRAPH:
            saved = self._saved()
            saved_placements = saved.get(SERIES_PLACEMENT)
            saved_boundary = saved.get(SERIES_BOUNDARY_SPACING)
            if has_series_style_overrides(saved) or saved_placements or saved_boundary:
                placement = options.get("Placement of groups")
                graph_style = options.get("Graph style", GROUPED_BARS)
                incompatible = (
                    placement in STACKED_PLACEMENTS
                    or graph_style not in GROUPED_SERIES_COMPATIBLE_STYLES
                )
                bar_only = (
                    not incompatible and graph_style != GROUPED_BARS and (
                        (isinstance(saved_placements, dict) and not BAR_BLOCK_PLACEMENTS.isdisjoint(saved_placements.values()))
                        or bool(saved_boundary)
                    )
                )
                if incompatible or bar_only:
                    prefix = "grouped.placement" if (saved_placements or saved_boundary) else "grouped.confirm"
                    message = "grouped.placement.reset_bars_body" if bar_only else f"{prefix}.reset_body"
                    answer = QMessageBox.question(
                        self,
                        tr(f"{prefix}.reset_title"),
                        tr(message),
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                        QMessageBox.StandardButton.No,
                    )
                    if answer != QMessageBox.StandardButton.Yes:
                        target_field = "Placement of groups" if placement in STACKED_PLACEMENTS else "Graph style"
                        self.focus_field(target_field)
                        return
                if incompatible:
                    options[SERIES_STYLE] = {}
                    options[SERIES_PLACEMENT] = {}
                    options[SERIES_BOUNDARY_SPACING] = {}
                else:
                    if SERIES_STYLE in saved:
                        options[SERIES_STYLE] = deepcopy(saved[SERIES_STYLE])
                    if saved_placements:
                        options[SERIES_PLACEMENT] = {
                            name: mode for name, mode in saved_placements.items() if mode not in BAR_BLOCK_PLACEMENTS
                        } if bar_only else deepcopy(saved_placements)
                    if saved_boundary:
                        options[SERIES_BOUNDARY_SPACING] = {} if bar_only else deepcopy(saved_boundary)
        if self.method in kmeans_options.METHODS:
            changes = {}
            if self.remember_kmeans_fit.isChecked():
                changes[self.kmeans_fit_key] = kmeans_preferences.reusable(fit_settings, METHODS[self.method])
            if self.remember_kmeans_output.isChecked():
                changes[self.kmeans_output_key] = {field: options[field] for field in
                                                   (*kmeans_reports.SCAN, result_display.DIGITS) if field in options}
            if self.method == kmeans_options.SELECTION and self.remember_kmeans_plots.isChecked():
                changes["kmeans_evaluation_plots"] = [field for field in kmeans_options.PLOTS if options[field]]
            if changes:
                try:
                    save_preferences(config_path(), **changes)
                except OSError as error:
                    self.show_error(qt("qt.kmeans_save_error", error=str(error)))
                    if self.remember_kmeans_fit.isChecked():
                        self.focus_field("Seed")
                        self.remember_kmeans_fit.setFocus()
                    elif self.remember_kmeans_output.isChecked():
                        self.focus_field(kmeans_reports.DETAILS)
                        self.remember_kmeans_output.setFocus()
                    else:
                        self.focus_field(kmeans_options.WSS_PLOT)
                        self.remember_kmeans_plots.setFocus()
                    return
        defaults = {section: analysis_defaults.snapshot(section, options)
                    for section, box in self.remember_defaults.items() if box.isChecked()}
        if defaults:
            try:
                save_preferences(config_path(), **defaults)
            except OSError as error:
                self.show_error(qt("qt.analysis.defaults_error", error=str(error)), next(iter(defaults)))
                return
        self.result = (self.method, options)
        super().accept()

    def _message(self, error, field=None):
        if self.method in {GROUPED_GRAPH, anova_grouped.METHOD}:
            translated = translate_grouped_error(error)
            return translated if translated != str(error) else ui(str(error))
        if self.method == "Mixed-effects model (REML)":
            return mixed_error(error)
        if self.method == SUMMARY_TWOWAY:
            return summary_twoway.format_error(error)
        if self.method == "Deming regression":
            return deming_error(error)
        if self.method == PASSING_BABLOK:
            return passing_error(error)
        if self.method == "Kaplan–Meier survival":
            text = str(error)
            translated = translate_message(text, "weight.error.", convert={"field": field_label})
            return ui(text) if translated == text else translated
        if self.method == "t-test":
            return translate_message(str(error), "ttest.error.")
        if self.method == lognormal_tests.LOGNORMAL:
            return lognormal_tests.format_error(error)
        if self.method == curve_pipeline.CURVE_METHOD:
            return curve_pipeline_dialog.describe_error(error, field)
        if self.method == auc_uncertainty.METHOD:
            message = ui(str(error))
            return message if message != str(error) else curve_pipeline_dialog.translate_error(error)
        if self.method in regression_range.METHODS and field in regression_range.FIELDS:
            return ui(str(error))
        if self.method in (global_fit.GLOBAL_CUSTOM_EQUATION, global_catalog.METHOD):
            return global_fit.describe_error(error, field)
        if self.method == CUSTOM_EQUATION:
            return coefficient_links.describe_error(error, global_fit.translate_error)
        if self.method in (*kmeans_options.METHODS, kmeans_reports.MODEL_GRAPH, kmeans_reports.PARTITION_GRAPH):
            return ui(str(error))
        if self.stability is not None:  # K-means stability: engine messages in the active language
            return self.stability.message(error)
        if logistic_validation.applies(self):
            return logistic_validation.message(error)
        if self.repeated is not None:  # Bland–Altman for repeated pairs: engine messages in the active language
            return self.repeated.message(error)
        if self.sphericity is not None:  # Repeated measures ANOVA: engine messages in the active language
            return self.sphericity.message(error, field)
        if self.icc is not None:  # Intraclass correlation: engine messages in the active language
            return self.icc.message(error)
        if self.ecdf is not None:
            return self.ecdf.message(error)
        if self.interaction is not None:
            return self.interaction.message(error)
        if self.precision is not None:  # Precision–recall curve: engine messages in the active language
            return self.precision.message(error)
        if self.raincloud is not None:
            return self.raincloud.message(error)
        if self.pareto is not None:
            return self.pareto.message(error)
        if self.mosaic is not None:
            return self.mosaic.message(error)
        if self.alluvial is not None:
            return self.alluvial.message(error)
        if self.set_intersections is not None:
            return self.set_intersections.message(error)
        if self.calendar is not None:
            return self.calendar.message(error)
        if self.marginal_scatter is not None:
            return self.marginal_scatter.message(error)
        if self.parallel is not None:
            return self.parallel.message(error)
        if self.waterfall is not None:
            return self.waterfall.message(error)
        if self.ridgeline is not None:
            return self.ridgeline.message(error)
        if self.method == calibration_options.METHOD:
            return calibration_options.translate_error(error)
        if self.method == reshape_editor.METHOD:
            return reshape_editor.message(error)
        if self.method == pivot_editor.METHOD:
            return pivot_editor.message(error)
        if self.method == SELECT_TRANSFORM:
            return select_editor.message(error)
        if self.method == xy_transform.METHOD:
            message = ui(str(error))
            if field in {xy_transform.X_FORMULA, xy_transform.Y_FORMULA}:
                return translate_message(message, "worksheet.formula.error.")
            return translate_message(message, "reference.error.")
        if self.method in ("Hierarchical clustering", HIERARCHY_GRAPH):
            return ui(str(error))
        if self.method == extraction.EXTRACT_REARRANGE:
            if str(error) == f"Choose a column for {field}.":
                return qt("qt.choose_column", name=field_label(field))
            return ui(str(error))
        if self.method == bubble_engine.BUBBLE:
            from analisi.bubble_catalog import translate_bubble_error
            if str(error).startswith("Choose a column for "):
                return qt("qt.choose_column", name=field_label(field))
            return translate_bubble_error(error)
        if self.method == join_editor.wj.METHOD:
            return join_editor.message(error)
        if self.method == multinomial_dialog.engine.METHOD:
            return multinomial_dialog.message(error, field)
        if self.method == firth_dialog.engine.METHOD:
            return firth_dialog.message(error, field)
        if self.method == quantile_dialog.engine.METHOD:
            return quantile_dialog.message(error, field)
        if self.method == hurdle_dialog.engine.METHOD:
            return hurdle_dialog.message(error, field)
        if self.method == canonical_dialog.engine.METHOD:
            return canonical_dialog.message(error, field)
        if self.method == pls_dialog.engine.METHOD:
            return pls_dialog.message(error, field)
        if self.method == ridge_dialog.engine.METHOD:
            return ridge_dialog.message(error, field)
        if self.method == ridge_logit_dialog.engine.METHOD:
            return ridge_logit_dialog.message(error, field)
        if self.method == elastic_net_dialog.engine.METHOD:
            return elastic_net_dialog.message(error, field)
        if self.method == enet_logit_dialog.engine.METHOD:
            return enet_logit_dialog.message(error, field)
        if self.method == huber_dialog.engine.METHOD:
            return huber_dialog.message(error, field)
        if self.method == theil_sen_dialog.engine.METHOD:
            return theil_sen_dialog.message(error, field)
        if self.method == qda_dialog.engine.METHOD:
            return qda_dialog.message(error, field)
        if self.method == rda_dialog.engine.METHOD:
            return rda_dialog.message(error, field)
        if self.method == lda_dialog.engine.METHOD:
            return lda_dialog.message(error, field)
        if self.method == distance_correlation_dialog.engine.METHOD:
            return distance_correlation_dialog.message(error, field)
        if self.method == permanova_dialog.engine.METHOD:
            return permanova_dialog.message(error, field)
        if self.method == sign_test_dialog.engine.METHOD:
            return sign_test_dialog.message(error, field)
        if self.method == cramer_von_mises_dialog.engine.METHOD:
            return cramer_von_mises_dialog.message(error, field)
        if self.method == pitman_morgan_dialog.engine.METHOD:
            return pitman_morgan_dialog.message(error, field)
        if self.method == mann_kendall_dialog.engine.METHOD:
            return mann_kendall_dialog.message(error, field)
        if self.method == cmh_strata_dialog.engine.METHOD:
            return cmh_strata_dialog.message(error, field)
        if self.method == control_chart_dialog.engine.METHOD:
            return control_chart_dialog.message(error, field)
        if self.method == gage_rr_dialog.engine.METHOD:
            return gage_rr_dialog.message(error, field)
        if self.method == process_capability_dialog.engine.METHOD:
            return process_capability_dialog.message(error, field)
        if self.method == replicate_traces_dialog.engine.METHOD:
            return replicate_traces_dialog.message(error, field)
        if self.method == dumbbell_dialog.engine.METHOD:
            return dumbbell_dialog.message(error, field)
        if self.method == ternary_dialog.engine.METHOD:
            return ternary_dialog.message(error, field)
        if self.method == manova_dialog.engine.METHOD:
            return manova_dialog.message(error, field)
        if self.method in pcoa_dialog.METHODS:
            return pcoa_dialog.message(error, field)
        if self.method in kmedoids_dialog.METHODS:
            return kmedoids_dialog.message(error, field)
        if self.method == permanova_factorial_dialog.engine.METHOD:
            return permanova_factorial_dialog.message(error, field)
        if self.method == fine_gray_dialog.engine.METHOD:
            return fine_gray_dialog.message(error, field)
        if self.method == time_roc_dialog.engine.METHOD:
            return time_roc_dialog.message(error, field)
        if self.method == time_roc_compare_dialog.engine.METHOD:
            return time_roc_compare_dialog.message(error, field)
        if self.method == metareg.METHOD:
            return meta_regression_dialog.message(error)
        if self.meta_cumulative is not None and (self.meta_cumulative.owns(field or getattr(error, "field", None))
                                                 or meta_cumulative_dialog.engine.active(self.meta_cumulative.options())):
            return meta_cumulative_dialog.message(error, field)
        if self.meta_subgroups is not None and (self.meta_subgroups.owns(field or getattr(error, "field", None))
                                                or meta_subgroups_dialog.engine.active(self.meta_subgroups.options())):
            return meta_subgroups_dialog.message(error, field)
        if self.pca_supplementary is not None and (field or getattr(error, "field", None)) in \
                pca_supplementary_dialog.engine.OPTION_NAMES:
            return self.pca_supplementary.message(error, field)
        if self.kmeans_new is not None and (field or getattr(error, "field", None)) in \
                kmeans_new_observations_dialog.engine.OPTION_NAMES:
            return self.kmeans_new.message(error, field)
        if self.cox_validation is not None and (field or getattr(error, "field", None)) in \
                cox_validation_dialog.engine.OPTION_NAMES:
            return cox_validation_dialog.message(error, field)
        if self.method == cluster_silhouette.METHOD:
            return translate_message(str(error), "silhouette.error.", convert={"field": field_label})
        if self.method == cochran.METHOD:
            return cochran_q_dialog.message(error)
        if self.method == missing_patterns.METHOD:
            return missing_patterns_dialog.message(error)
        if self.method == fleiss.METHOD:
            return fleiss_kappa_dialog.message(error)
        if self.method == kripp.METHOD:
            return krippendorff_alpha_dialog.message(error)
        if self.method == lin_ccc.METHOD:
            return lin_ccc_dialog.message(error)
        if self.method == efa.METHOD:
            return factor_analysis_dialog.message(error)
        if self.method == paired.PAIRED_PROPORTIONS:
            return translate_message(error, paired.ERROR_PREFIX,
                                     convert={"field": lambda name: tr(paired.LABEL_KEYS.get(name, name))})
        if self.method == power_plan.METHOD:
            thousands = lambda value: value.replace(",", ".")
            return translate_message(error, "power.error.", convert={
                "field": field_label, "low": thousands, "high": thousands, "limit": thousands, "count": thousands})
        if self.method == mcnemar_power.METHOD:
            return translate_message(str(error), mcnemar_power.ERROR_PREFIX, convert={"field": field_label})
        if self.method == cox_outputs.METHOD:
            return cox_outputs.cox_message(cox_exact.translate_error(cox_intervals_labels.message(error)))
        if self.method == tolerance.TOLERANCE:
            return translate_message(error, tolerance.ERROR_PREFIX,
                                     convert={"field": lambda name: tr(tolerance.LABEL_KEYS.get(name, name))})
        if self.method == weibull.METHOD:
            return weibull_options.message(error)
        if self.method == ordinal.ORDINAL_LOGIT:
            return ordinal_options.describe_error(error, field)
        if self.method == rmst.METHOD:
            return rmst_dialog.describe_error(error, field)
        if self.method == kappa.METHOD:
            return kappa_text.describe_error(error, field)
        if self.method == mean_permutation.METHOD:
            return permutation_text.describe_error(error, field)
        if self.method == yuen.METHOD:
            return yuen.describe_error(error, field)
        if self.method == brunner_munzel.METHOD:
            return brunner_munzel.describe_error(error, field)
        if self.method == mood_median.METHOD:
            return mood_median.describe_error(error, field)
        if self.method == jonckheere.METHOD:
            return jt_dialog.message(error)
        if self.method == page_engine.METHOD:
            return page_dialog.message(error)
        if self.method == nominal.METHOD:
            return nominal_dialog.message(error)
        if self.method == skillings.METHOD:
            return skillings_dialog.message(error)
        if self.method == quade.METHOD:
            return quade_dialog.message(error)
        if self.method == van_elteren.METHOD:
            return van_elteren.describe_error(error)
        if self.method == lepage.METHOD:
            return lepage.describe_error(error)
        if self.method == ansari_bradley.METHOD:
            return ansari_bradley.describe_error(error)
        if self.method == anderson_darling.METHOD:
            return anderson_darling.describe_error(error)
        if self.method == rosner.METHOD:
            return rosner_dialog.message(error)
        if self.method == XY_METHOD:
            return translate_message(error, "xy.error.")
        if self.method == "Multiple regression":
            return translate_message(str(error), "mlr.error.", convert={"name": field_label, "field": field_label})
        if self.method == partial_correlation.METHOD:
            return translate_message(error, "partial.error.", convert={"field": field_label})
        if self.method == "Friedman":
            from analisi.friedman_pairs import message as friedman_pair_message
            return friedman_pair_message(error)
        return str(error)

    def show_error(self, error, field=None):
        self.error_field = field
        self.banner.setText(self._message(error, field))
        self.banner.setVisible(True)
        if field:
            self.focus_field(field, error)

    def clear_field_error(self, field):
        if self.error_field == field:
            self.banner.hide()
            self.error_field = None


def choose(parent, frame, **options):
    """Show the dialog; return (method, options) or None."""
    dialog = AnalysisDialog(parent, frame, **options)
    return dialog.result if dialog.exec() == QDialog.DialogCode.Accepted else None


__all__ = ["AnalysisDialog", "choose", "tr"]
