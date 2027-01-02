"""The Trama main window on Qt: command bar, navigator, sheets and background calculations."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import asdict, replace
from math import ceil
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from weakref import WeakKeyDictionary

from matplotlib.backend_bases import FigureCanvasBase
from matplotlib.backends.backend_agg import RendererAgg
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from PySide6 import __version__ as PYSIDE_VERSION
from PySide6.QtCore import QEvent, QRectF, QSignalBlocker, QSize, Qt, QTimer
from PySide6.QtGui import (QAction, QActionGroup, QColor, QFont, QFontMetrics, QGuiApplication, QIcon, QKeySequence,
                           QShortcut, QPainter, QPen, QRegion)
from PySide6.QtWidgets import (QAbstractItemDelegate, QAbstractItemView, QApplication, QComboBox, QDialog, QFileDialog, QFrame,
                               QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox,
                               QProgressBar, QPushButton, QScrollArea, QSlider, QSplitter, QTabBar, QToolBar,
                               QToolButton, QTreeWidgetItem, QTreeWidgetItemIterator, QVBoxLayout, QWidget, QWidgetAction)

from analisi import krippendorff_alpha
from analisi import alluvial_plot
from analisi import set_intersections
from analisi import calendar_heatmap
from analisi import marginal_scatter
from analisi import replicate_traces
from analisi import mosaic_plot
from analisi import ridgeline_plot
from analisi import waterfall_plot
from analisi import dumbbell_plot
from analisi import ternary_plot
from analisi import lin_ccc
from analisi import gage_rr_labels
from analisi import factor_analysis
from analisi import cohen_kappa as kappa, fine_gray, fleiss_kappa, cox_exact, cox_intervals, cox_outputs, mcnemar_power, mean_permutation, parallel, power_plan, rmst
from analisi import ancova_profile_plot, anova_comparison_plot, anova_diagnostics, anova_grouped_plot, ols_compare, parallel_coordinates, result_display
from analisi import time_roc, time_roc_auc_plot, time_roc_compare, time_roc_compare_plot
from analisi import cox_validation_plot, multinomial_validation_plot
from analisi import control_chart, control_chart_plot
from analisi import gage_rr, gage_rr_plot
from analisi import process_capability, process_capability_plot
from analisi import pivot_table
from analisi import pls_regression, pls_regression_plot
from analisi import ridge_regression, ridge_regression_plot
from analisi import ridge_logit, ridge_logit_plot
from analisi import elastic_net, elastic_net_plot
from analisi import enet_logit, enet_logit_plot
from analisi import huber_regression, huber_regression_plot
from analisi import theil_sen
from analisi import lda, lda_plot, qda, qda_plot, rda, rda_plot
from analisi import pcoa, pcoa_plot
from analisi import kmedoids, kmedoids_plot
from analisi import meta_cumulative_plot
from analisi import pca_graphs, pca_overlays
from analisi.layout_arrangement import change_objects, layered, positioned, step_layered, translated, with_appearance
from analisi.layout_geometry import PANEL_LIMIT
from analisi.layout_panels import (LayoutPanel, PanelAlignmentError, bounded_translation, center_on_page,
                                   copy_layout_panels, layout_shifts, panel_rectangle, plan_panels,
                                   replacement_geometry, targets_fit)
from analisi.xy_error_bands import xy_band_style_changed
from analisi.xy_errors import XY_ERRORS
from analisi.xy_series import SERIES_SOURCES, XY_METHOD
from analisi._version import RELEASE_CHANNEL, VERSION_LABEL
from analisi.analysis_chain import ChainCancelled
from analisi.ar1 import MixedModelCancelled
from analisi.axis_breaks import AXIS_BREAKS
from analisi.field_error import FieldError
from analisi.jonckheere_terpstra import METHOD as JONCKHEERE_TERPSTRA
from analisi.rosner_esd import METHOD as ROSNER_ESD
from analisi.graph_legend import LEGEND_OPTIONS_KEY, legend_drawing_size, visible_legends
from analisi.grouped_bar_style import BAR_STYLES, apply_bar_styles, bars_at, grouped_bars
from analisi.i18n import (LANGUAGE_NAMES, config_path, load_preferences, save_language, save_preferences, tr,
                          translate_message, ui)
from analisi.kmeans_options import METHODS as KMEANS_METHODS
from analisi.kmeans_options import SELECTION as KMEANS_SELECTION
from analisi.kmeans_reports import (FIT_DIAGNOSTICS_TABLE, FIT_REASON, FIT_SOURCE,
                                    PARTITION_GRAPH as KMEANS_ASSIGNMENT_PLOT, partition_source_table)
from analisi.cluster_points import DistanceCells, PLOT_CELLS, PLOT_POINTS
from analisi.dendrogram_branch import has_explorable_dendrogram
from analisi.hierarchical_workbench import CLUSTERED_DATA_XY, HIERARCHY_GRAPH
from analisi.pca_supplementary import METHOD as PCA
from analisi.category_graphs import (
    GROUPED_GRAPH, GROUPED_SERIES_ORDER, category_graph, grouped_graph_metadata,
)
from analisi.correlation_matrix import CORRELATION_MATRIX
from analisi.anova_covariates import CovariateFitCancelled
from analisi.monte_carlo import MONTE_CARLO, MonteCarloCancelled
from analisi.partial_correlation import METHOD as PARTIAL_CORRELATION, PartialCorrelationCancelled
from analisi.weighted_logrank import WeightedComparisonCancelled
from analisi.plot_function import CURVES as FUNCTION_CURVES, PLOT_FUNCTION
from analisi.transpose_xy import TRANSPOSE_XY
from analisi.select_transform import SELECT_TRANSFORM
from analisi.xy_transform import METHOD as XY_TRANSFORM
from analisi.presentation import apply_style, confidence_ellipses_hidden, graph_series, validate_graph_style
from analisi.plot_insets import PLOT_INSETS, insets_problem, insets_reason, xy_options_insets_problem
from analisi.series_layers import MAX_ORDERED_SERIES, XY_SERIES_ORDER, xy_layer_groups, xy_order_record
from analisi.bubble_style import ATTR as BUBBLE_ARTISTS, describe_bubble_artists
from analisi.legacy_binary_range import BINARY_XY_RANGE
from analisi.legacy_layout_edit import LEGACY_EDITABLE_PANELS, LEGACY_PANEL_EDITS
from analisi.legacy_fit_graph import FIT_GRAPH
from analisi.legacy_mv_scatter import CLUSTERED_SCATTER
from analisi.legacy_restore import (LEGACY_PREVIEW, SAVED_AXES, SAVED_BINARY_GRAPH, SAVED_BINARY_LAYOUT,
                                   SAVED_EDITABLE_GRAPH, SAVED_XY, initial_sheet_reference, layout_panel_sources,
                                   linked_curve_view, paired_graph_index)
from analisi.legacy_zip_layout import (ZIP_LAYOUT, can_duplicate_positioned_panels, connector_bounds,
                                       editable_positioned_slots, imported_graph_panels, imported_paper,
                                       imported_placeholders, positioned_arrangement, positioned_graph_geometry)
from analisi.legacy_zip_column import ZIP_COLUMN
from analisi.legacy_xml_xy import XML_ERROR_BARS
from analisi.legacy_xml_generated import XML_GENERATED_XY
from analisi.legacy_xml_qc import XML_QC
from analisi.legacy_xml_binding_layout import XML_BINDING_XY
from analisi.legacy_zip_xy import ZIP_SPARSE_XY
from analisi.survival_plot import SURVIVAL_GRAPH
from analisi.text_import import TEXT_SUFFIXES
from analisi.ordinal_logit import GRAPH as ORDINAL_GRAPH, ORDINAL_LOGIT
from analisi.multinomial_logit import GRAPH as MULTINOMIAL_GRAPH, METHOD as MULTINOMIAL_LOGIT
from analisi.firth_logit import GRAPH as FIRTH_GRAPH, METHOD as FIRTH_LOGIT
from analisi.quantile_regression import GRAPH as QUANTILE_GRAPH, METHOD as QUANTILE_REGRESSION
from analisi.hurdle_count import GRAPH as HURDLE_GRAPH, METHOD as HURDLE_COUNT
from analisi.canonical_correlation import GRAPH as CANONICAL_GRAPH, METHOD as CANONICAL_CORRELATION
from analisi import distance_correlation
from analisi import permanova
from analisi import permanova_factorial
from analisi import sign_test
from analisi import mann_kendall
from analisi import manova
from analisi.tolerance_intervals import SHOW_GRAPH as TOLERANCE_GRAPH, TOLERANCE
from analisi.weibull_aft import METHOD as WEIBULL_AFT, SHOW_GRAPH as WEIBULL_GRAPH
from analisi.workbench import GRAPH_METHODS
from analisi.sheet_metadata import RUN_KINDS, validate_sheet_title
from analisi.numeric_series import validate_series_target
from analisi.worksheet_appearance import ZOOM_LEVELS, font_preference, save_font_preference, zoom_step
from analisi.worksheet_row_identity import moved_row_bounds
from analisi.worksheet_sort import (ASCENDING, describe_sort_levels, plan_row_sort, remap_selection_after_sort,
                                    remap_selection_ranges_after_sort, row_title_sort_column, sort_text,
                                    sortable_columns, validate_row_sort_plan, x_sort_column)
from analisi.worksheet_text import TextStyles
from analisi.paired_graphs import paired_plot_options
from analisi.rank_graphs import RANK_PLOT, rank_plot_options
from analisi.rank_tests import MANN_WHITNEY, WILCOXON

from .sheet_picker import SheetNameTarget, SheetPicker
from .layout_drop import GraphNavigator, LayoutDrop
from .layout_selection import LayoutSelection
from .layout_view import LayoutView
from . import global_catalog
from . import gui_gc, office, theme
from .analysis_dialog import AnalysisDialog
from .classic_bar import (ClassicToolbar, NEW_NOTE_COMMANDS, RESULT_TABLE_COMMANDS, SECTION_COMMANDS, SELECTION_COMMANDS,
                          FAMILY_HIGHLIGHT_COMMANDS, HIGHLIGHT_COMMANDS, ZOOM_PRESETS, add_highlight_choice, build_menus)
from .flow import FlowLayout
from .gallery import GalleryPage, g as gallery_text
from .graph_axis_click import axis_at, right_y_axes
from .labels import method_label
from .report_dialog import text as report_text
from . import linear_result_labels
from .result_tabs import ResultTabs, result_cells, result_labels
from . import rm_sphericity_dialog
from analisi import missing_patterns
from .models import WorksheetModel, column_label
from .printing import FIGURE_KINDS, PrintCommands
from .recovery import RecoveryDialog, RecoverySettingsDialog, r as recovery_text
from .sheet_commands import RunSheetRename
from .project import (DATA_SUFFIXES, GRAPHING, GRAPH_TYPE_METHODS, LEGACY_GRAPH_METHODS, OPEN_FILTER, PROJECT_SUFFIXES,
                      SAVED_VIEWS, CalculationControl, Project, Run, compute, result_as_table, run_view,
                      stored_legacy_view)
from .sessions import MAX_PROJECT_TABS, Sessions, remember_project, sheet_section
from .templates import sync_actions as sync_template_actions, t as template_text
from analisi.repeat_analysis_text import t as repeat_text
from .linked_table_canvas import LinkedTableCanvas
from .plot_insets import GraphInsets, translate_insets_error
from .shape_canvas import GraphDrawing
from .sheet import FrameView, WorksheetView, select_grid_cells, selection_box, set_table_appearance
from .text_format import TextFormat
from .batch_export import safe_stem
from .batch_export_dialog import text as batch_text
from .status_label import StatusLabel
from .strings import qt
from .excel_workbook import t as excel_text

try:
    from analisi.roc import threshold_text
except Exception:  # pragma: no cover
    threshold_text = None

ANALYSIS_GRAPH_OPTIONS = {
    WEIBULL_AFT: (WEIBULL_GRAPH, False),
    ORDINAL_LOGIT: (ORDINAL_GRAPH, False),
    MULTINOMIAL_LOGIT: (MULTINOMIAL_GRAPH, False),
    FIRTH_LOGIT: (FIRTH_GRAPH, False),
    QUANTILE_REGRESSION: (QUANTILE_GRAPH, False),
    HURDLE_COUNT: (HURDLE_GRAPH, False),
    CANONICAL_CORRELATION: (CANONICAL_GRAPH, False),
    distance_correlation.METHOD: (distance_correlation.SHOW_GRAPH, distance_correlation.DEFAULTS[distance_correlation.SHOW_GRAPH]),
    rmst.METHOD: (rmst.SHOW_GRAPH, rmst.DEFAULTS[rmst.SHOW_GRAPH]),
    kappa.METHOD: (kappa.SHOW_GRAPH, kappa.DEFAULTS[kappa.SHOW_GRAPH]),
    fleiss_kappa.METHOD: (fleiss_kappa.SHOW_GRAPH, fleiss_kappa.DEFAULTS[fleiss_kappa.SHOW_GRAPH]),
    fine_gray.METHOD: (fine_gray.SHOW_GRAPH, fine_gray.DEFAULTS[fine_gray.SHOW_GRAPH]),
    time_roc.METHOD: (time_roc.SHOW_GRAPH, time_roc.DEFAULTS[time_roc.SHOW_GRAPH]),
    time_roc_compare.METHOD: (time_roc.SHOW_GRAPH, time_roc_compare.DEFAULTS[time_roc.SHOW_GRAPH]),
    krippendorff_alpha.METHOD: (krippendorff_alpha.SHOW_GRAPH, krippendorff_alpha.DEFAULTS[krippendorff_alpha.SHOW_GRAPH]),
    lin_ccc.METHOD: (lin_ccc.SHOW_GRAPH, lin_ccc.DEFAULTS[lin_ccc.SHOW_GRAPH]),
    factor_analysis.METHOD: (factor_analysis.SHOW_GRAPH, factor_analysis.DEFAULTS[factor_analysis.SHOW_GRAPH]),
    mean_permutation.METHOD: (mean_permutation.SHOW_GRAPH, mean_permutation.OPTIONS[mean_permutation.SHOW_GRAPH]),
    missing_patterns.METHOD: (missing_patterns.GRAPH, True),
}
SOURCE_XY = {BINARY_XY_RANGE, XML_ERROR_BARS, XML_BINDING_XY, XML_GENERATED_XY, XML_QC, ZIP_SPARSE_XY, ZIP_COLUMN,
             CLUSTERED_SCATTER, FIT_GRAPH, SAVED_AXES, SURVIVAL_GRAPH}


def _saved_recipe(run):
    return (run.method in SAVED_VIEWS
            or run.method in {anova_comparison_plot.METHOD, anova_diagnostics.METHOD, anova_grouped_plot.METHOD,
                              ancova_profile_plot.METHOD, time_roc_auc_plot.METHOD,
                              time_roc_compare_plot.METHOD, *cox_validation_plot.METHODS,
                              *multinomial_validation_plot.METHODS, *control_chart_plot.METHODS,
                              *gage_rr_plot.METHODS, *process_capability_plot.METHODS,
                              pcoa_plot.DISPERSION_METHOD, kmedoids_plot.SILHOUETTE_METHOD,
                              *pls_regression_plot.METHODS, *ridge_regression_plot.METHODS,
                              *ridge_logit_plot.METHODS, *elastic_net_plot.METHODS, *enet_logit_plot.METHODS,
                              *huber_regression_plot.METHODS, *lda_plot.METHODS, *qda_plot.METHODS, *rda_plot.METHODS,
                              *meta_cumulative_plot.METHODS}
            or (run.method == SAVED_XY and not SOURCE_XY.isdisjoint(run.options)))


def _linked_qq(run):
    return (run.method == anova_diagnostics.METHOD and run.source is not None
            and run.options.get(anova_diagnostics.GRAPH) == anova_diagnostics.GRAPH_QQ)


def _confidence_overlay_field(run):
    if run.method == "Scatter / confidence ellipse":
        return "Ellipse"
    if run.method == PCA and (run.options.get(pca_graphs.GRAPH) or pca_graphs.SCORES) in pca_graphs.POINT_VIEWS:
        return pca_overlays.KIND
    if run.method == KMEANS_ASSIGNMENT_PLOT and run.options.get("Y") is not None:
        return "Ellipse"
    if run.method == HIERARCHY_GRAPH and run.result is not None and getattr(run.result.figure, CLUSTERED_DATA_XY, False):
        return "Ellipse"
    return None


def preferred_view(run, result):
    """Graph methods open on their graph; analyses open on their tables (the graph is one click away)."""
    view = run_view(run.method)
    if view == "saved-layout":
        return view
    if run.method in ANALYSIS_GRAPH_OPTIONS:
        return "result"
    if run.method in GRAPH_METHODS or run.method in GRAPHING:
        return "graph"
    if result is not None and result.figure is not None and not result.tables:
        return "graph"
    return view


def _export_text_file(path, write):
    path = Path(path)
    with TemporaryDirectory(prefix=".trama-export-", dir=path.parent) as folder:
        staged = Path(folder) / path.name
        write(staged)
        with staged.open("r+b") as output:
            os.fsync(output.fileno())
        os.replace(staged, path)


def safe_csv(path, frame, index=False):
    """CSV for spreadsheets: text that looks like a formula is quoted, as in the classic export."""
    import pandas as pd

    def plain(value):
        if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
            return "'" + value
        return value

    def cells(column):
        # Object cells stay objects: mapped as a whole, a column of integers with a gap would turn into floats and
        # write 9007199254740992.0 for 9007199254740993, and -7.0 for -7.
        if column.dtype == object:
            return pd.Series([plain(value) for value in column], index=column.index, dtype=object)
        return column.map(plain)

    data = frame.copy()
    for position in range(frame.shape[1]):
        data.isetitem(position, cells(frame.iloc[:, position]))
    data = data.rename(columns=plain)
    if index:
        labels = data.index
        if isinstance(labels, pd.MultiIndex):
            data.index = pd.MultiIndex.from_arrays(
                [[plain(value) for value in labels.get_level_values(level)] for level in range(labels.nlevels)],
                names=[plain(name) for name in labels.names])
        else:
            data.index = pd.Index([plain(str(value) if isinstance(value, tuple) else value) for value in labels],
                                  name=plain(labels.name), tupleize_cols=False)
    _export_text_file(path, lambda staged: data.to_csv(staged, index=index, encoding="utf-8-sig"))


def export_graph(figure, path, settings=None, *, size_inches=None):
    """A graph at its own size, 300 dpi for images unless ``settings`` say otherwise, verified before it
    replaces the file."""
    from analisi.figure_export import MAX_MM, MM, export_figure
    if settings is None:
        suffix = Path(path).suffix.lower()
        fmt = {".svg": "svg", ".pdf": "pdf", ".tif": "tiff", ".tiff": "tiff"}.get(suffix, "png")
        settings = {"format": fmt, "dpi": 300} if fmt in {"png", "tiff"} else {"format": fmt}
        if size_inches is None:
            width, height = figure.get_size_inches()
            longest_mm = max(width, height) * MM
            if longest_mm > MAX_MM:
                # The interactive canvas can grow past the export limit on a wide display.
                scale = MAX_MM / longest_mm
                size_inches = (width * scale, height * scale)
    export_figure(figure, path, settings, size_inches=size_inches)



LAYOUT_EDGES = ("left", "center", "right", "top", "middle", "bottom")
LAYOUT_DISTRIBUTIONS = ("distribute_x", "distribute_y")
LAYOUT_AXIS_ALIGNMENT = ("align_x", "align_y")

_KEEP = object()  # ``_ask``: keep the input of the analysis.


GRAPH_ZOOM_LEVELS = tuple(sorted(set(ZOOM_LEVELS).union(ZOOM_PRESETS)))


class SheetCanvas(FigureCanvasQTAgg):
    """The canvas of a page: it renders only once it has a size.

    A page builds its canvas, toolbar and inspector before Qt lays them out, and some of them ask for a redraw
    while doing so. Rendered at once, the figure was drawn at a size the canvas never has and drawn again when
    the page was shown: two full renders for every sheet opened (0.05 s each for an ordinary graph, more than a
    second for a million points). A request made before the first resize is dropped; that resize asks for the
    one draw, at the real size.
    """

    _laid_out = False
    display_zoom = 100

    def resizeEvent(self, event):
        self._laid_out = True
        if type(self) is SheetCanvas and self.figure is not None:
            # Keep large magnifications scrollable without allocating a full
            # 10x HiDPI raster. Matplotlib uses this ratio for mouse input too.
            area = max(1, event.size().width() * event.size().height())
            self._set_device_pixel_ratio(min(self.devicePixelRatioF(), (16_000_000 / area) ** .5))
            dpi = self.figure._original_dpi * self.device_pixel_ratio * self.display_zoom / 100
            self.figure._set_dpi(dpi, forward=False)
        super().resizeEvent(event)

    def draw_idle(self, *args, **kwargs):
        if self._laid_out:
            super().draw_idle(*args, **kwargs)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.hasFocus():
            painter = QPainter(self)
            painter.setPen(QPen(theme.color("accent_dark"), 2))
            painter.drawRect(self.rect().adjusted(1, 1, -2, -2))
            painter.end()

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.update()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.update()


class PaperCanvas(SheetCanvas):
    """Change preview resolution while keeping the saved paper size."""

    def __init__(self, figure, paper, *, placeholders=()):
        self.paper = tuple(paper)
        self.placeholders = placeholders
        self.placeholder_covers = {}
        self.drop_target = None
        self.selection_rectangles = ()
        self.selection_handles = False
        super().__init__(figure)

    def show_drop_target(self, target):
        if self.drop_target != target:
            self.drop_target = target
            self.update()

    def _page_rect(self, bounds):
        left, top, right, bottom = bounds
        return QRectF(left * self.width(), top * self.height(),
                      (right - left) * self.width(), (bottom - top) * self.height())

    def show_panel_selection(self, rectangles, handles):
        width, height = self.paper
        self.selection_rectangles = tuple(((left / width, top / height, right / width, bottom / height), locked)
                                          for (left, top, right, bottom), locked in rectangles)
        self.selection_handles = handles
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        if not (self.placeholders or self.selection_rectangles or self.drop_target is not None):
            return
        painter = QPainter(self)
        painter.setFont(theme.font())
        caption = qt("qt.imported_empty_panel")
        metrics = painter.fontMetrics()
        for bounds in self.placeholders:
            rect = self._page_rect(bounds)
            painter.save()
            if covers := self.placeholder_covers.get(bounds):
                clip = QRegion(rect.toAlignedRect().adjusted(-1, -1, 1, 1))
                for cover in covers:
                    clip -= QRegion(self._page_rect(cover).toAlignedRect())
                painter.setClipRegion(clip)
            painter.setPen(theme.color("border"))
            painter.setBrush(theme.color("panel2"))
            painter.drawRect(rect)
            if rect.width() >= metrics.horizontalAdvance(caption) + 12 and rect.height() >= metrics.height() + 8:
                painter.setPen(theme.color("text2"))
                painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, caption)
            painter.restore()
        if self.drop_target is not None or self.selection_rectangles:
            pen = QPen(theme.color("accent"))
            pen.setWidth(2)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            if self.drop_target is not None:
                painter.drawRect(self._page_rect(self.drop_target).adjusted(1, 1, -1, -1))
            else:
                for bounds, locked in self.selection_rectangles:
                    rect = self._page_rect(bounds)
                    pen.setStyle(Qt.PenStyle.DashLine if locked else Qt.PenStyle.SolidLine)
                    painter.setPen(pen)
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawRect(rect)
                    if self.selection_handles:
                        painter.setBrush(theme.color("panel"))
                        for corner in (rect.topLeft(), rect.topRight(), rect.bottomLeft(), rect.bottomRight()):
                            painter.drawRect(QRectF(corner.x() - 2.5, corner.y() - 2.5, 5, 5))
        painter.end()

    def resizeEvent(self, event):
        size = event.size()
        if self.figure is None or size.isEmpty():
            return
        width, height = self.paper
        ratio = self.device_pixel_ratio
        # Cover the last pixel even when the physical canvas dimensions round up.
        self.figure.dpi = max((size.width() * ratio + 1) / width, (size.height() * ratio + 1) / height)
        super().resizeEvent(event)
        self.figure.set_size_inches(self.paper, forward=False)


class PaperPreview(QWidget):
    """Fit a page to the viewport without distorting its saved aspect ratio."""

    def __init__(self, canvas, paper):
        super().__init__()
        self.canvas = canvas
        self.canvas.setParent(self)
        self.canvas.setMinimumSize(0, 0)
        self.aspect = paper[0] / paper[1]

    def resizeEvent(self, event):
        super().resizeEvent(event)
        width = min(self.width(), int(self.height() * self.aspect))
        height = int(width / self.aspect)
        self.canvas.setGeometry((self.width() - width) // 2, (self.height() - height) // 2, width, height)


class FigureViewport(QScrollArea):
    """Magnify the displayed page without changing its axes or the size it exports at."""

    def __init__(self, content, canvas, *, bubble_guides=False, fit_legend=False):
        super().__init__()
        self.canvas = canvas
        self.percent = 100
        self._minimum_drawing_size = QSize(0, 0)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setWidget(content)
        self._fit_legend = fit_legend
        if bubble_guides or fit_legend:
            self.setMinimumWidth(148)
            self._guide_renderer = RendererAgg(1, 1, canvas.figure._original_dpi)
            self._minimum_drawing_size = self._guide_drawing_size()
            constraint = canvas.mpl_connect("draw_event", self._refresh_guide_drawing_size)
            # The figure keeps its callbacks when Qt replaces the sheet's canvas.
            self.destroyed.connect(lambda: canvas.mpl_disconnect(constraint))

    def _guide_drawing_size(self):
        if self._fit_legend:
            width, height = legend_drawing_size(self.canvas.figure, self._guide_renderer)
            return QSize(ceil(width), ceil(height))
        return self._bubble_drawing_size()

    def _bubble_drawing_size(self):
        figure = self.canvas.figure
        bounds = [legend.get_window_extent(self._guide_renderer) for legend in visible_legends(figure)]
        if not bounds and getattr(figure.axes[0], "_tramastat_bubble_colorbar", None) is None:
            return QSize(0, 0)
        width = max((box.width for box in bounds), default=0)
        heights = sorted((box.height for box in bounds), reverse=True)
        first, second = (heights + [0, 0])[:2]
        # Leave room for the axes beside the guides. Upper, middle and lower legends
        # share the side gutter, so its midpoint needs clear space on either side.
        return QSize(min(1600, max(540, ceil(width + 370))),
                     min(1200, max(380, ceil(2 * first + second + 44))))

    def _refresh_guide_drawing_size(self, event):
        if event.canvas is not self.canvas:
            return
        minimum = self._guide_drawing_size()
        if minimum != self._minimum_drawing_size:
            self._minimum_drawing_size = minimum
            QTimer.singleShot(0, self, lambda: self.set_percent(self.percent))

    def set_percent(self, value):
        anchors = []
        if self.percent != value and type(self.canvas) is SheetCanvas:
            for bar in (self.horizontalScrollBar(), self.verticalScrollBar()):
                extent = bar.maximum() + bar.pageStep()
                center = (bar.value() + bar.pageStep() / 2) / extent if extent else .5
                anchors.append((bar, center))
        self.percent = value
        self.canvas.display_zoom = value
        scale = value / 100
        available = self.maximumViewportSize()
        if self._fit_legend and value == 100:
            # One required scrollbar should not push the other dimension off screen.
            if available.height() < self._minimum_drawing_size.height():
                available.setWidth(available.width() - self.verticalScrollBar().sizeHint().width())
            if available.width() < self._minimum_drawing_size.width():
                available.setHeight(available.height() - self.horizontalScrollBar().sizeHint().height())
        size = available.expandedTo(self._minimum_drawing_size) * scale
        self.widget().resize(size)
        if anchors:
            # The newly visible scrollbars change the viewport on the next Qt layout pass.
            def restore_center():
                if self.percent == value:
                    for bar, center in anchors:
                        bar.setValue(round(center * (bar.maximum() + bar.pageStep()) - bar.pageStep() / 2))
            QTimer.singleShot(0, self, restore_center)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.set_percent(self.percent)


class ImportedPaperPreview(QScrollArea):
    """Make long imported pages readable, with a choice to see the entire page."""

    def __init__(self, canvas, paper):
        super().__init__()
        self.canvas = canvas
        self.aspect = paper[0] / paper[1]
        self.fit_page = False
        self.percent = 100
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.canvas.setMinimumSize(0, 0)
        self.setWidget(canvas)
        self.canvas.installEventFilter(self)

    def set_percent(self, value):
        self.percent = value
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded if value > 100 else
                                          Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.resize_paper()

    def set_fit_page(self, fit):
        self.fit_page = fit
        self.resize_paper()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.resize_paper()

    def resize_paper(self):
        area = self.maximumViewportSize()
        # Bound the render size even for unusual page proportions.
        height_limit = area.height() if self.fit_page else 3 * area.height()
        width = min(area.width(), int(height_limit * self.aspect))
        if int(width / self.aspect) > area.height():
            width = min(width, area.width() - self.verticalScrollBar().sizeHint().width())
        width = round(width * self.percent / 100)
        self.canvas.resize(max(1, width), max(1, int(width / self.aspect)))

    def eventFilter(self, watched, event):
        if watched is self.canvas and event.type() == QEvent.Type.Wheel and self.verticalScrollBar().isVisible():
            self.wheelEvent(event)
            return event.isAccepted()
        return super().eventFilter(watched, event)


class Job:
    def __init__(self, future, control, done, label, session=None):
        self.future, self.control, self.done, self.label = future, control, done, label
        self.session = session  # The project tab that started it: its results never reach another tab.


class PlotNavigation(NavigationToolbar2QT):
    """Tools for the visible area of the plot. Trama handles styles and exports."""

    toolitems = tuple(item for item in NavigationToolbar2QT.toolitems
                      if item[3] in {"home", "back", "forward", "pan", "zoom"})
    _fit_views = WeakKeyDictionary()

    def __init__(self, canvas, parent):
        super().__init__(canvas, parent)
        self._first_draw = canvas.mpl_connect("draw_event", self._store_first_view)

    def _store_first_view(self, _event):
        self.canvas.mpl_disconnect(self._first_draw)
        self._remember_fit_view()

    def _remember_fit_view(self):
        # The same graph figure can be reopened in a new Qt canvas. Keep its original bounds until its
        # axis settings change, so a zoomed figure still has a full view to return to.
        figure = self.canvas.figure
        keys = ("axis", "xscale", "yscale", AXIS_BREAKS)
        signature = tuple((id(ax), *(getattr(ax, "_tramastat_style", {}).get(key) for key in keys))
                          for ax in figure.axes)
        entry = self._fit_views.get(figure)
        if entry is None or entry[0] != signature:
            self.update()
            self.push_current()
            self._fit_views[figure] = (signature, self._nav_stack())
        elif self._nav_stack() is None:
            self._nav_stack.push(entry[1])
            self.set_history_buttons()

    def home(self, *args):
        self._remember_fit_view()
        super().home(*args)

    def release(self):
        for cid in ("_id_press", "_id_release", "_id_drag", "_first_draw"):
            handle = getattr(self, cid, None)
            if handle is not None:
                self.canvas.mpl_disconnect(handle)
                setattr(self, cid, None)
        if getattr(self.canvas, "toolbar", None) is self:
            self.canvas.toolbar = None

    def configure_fit(self, *, layout, preview):
        if isinstance(preview, ImportedPaperPreview):
            self.fit_action = self.addAction(qt("qt.fit_entire_page"))
            self.fit_action.setCheckable(True)
            self.fit_action.toggled.connect(preview.set_fit_page)
            self.fit_action.triggered.connect(lambda checked: self.home() if checked else None)
        else:
            self.fit_action = self._actions["home"]
            label = qt("qt.fit_entire_page" if layout else "qt.fit_graph")
            self.fit_action.setText(label)
            self.fit_action.setToolTip(label)


class Page(QWidget):
    """A sheet: title, subtitle, a row of actions and the content."""

    def __init__(self, title, subtitle=""):
        super().__init__()
        self.layout_ = QVBoxLayout(self)
        self.layout_.setContentsMargins(10, 8, 10, 8)
        self.layout_.setSpacing(5)
        if title:
            heading = QLabel(title)
            heading.setObjectName("pageTitle")
            heading.setTextFormat(Qt.TextFormat.PlainText)
            heading.setWordWrap(True)
            self.layout_.addWidget(heading)
        if subtitle:
            caption = QLabel(subtitle)
            caption.setObjectName("pageSubtitle")
            caption.setWordWrap(True)
            self.layout_.addWidget(caption)
        actions = QWidget()
        self.actions_row = FlowLayout(actions)  # Wraps on narrow windows instead of clipping the buttons.
        self.layout_.addWidget(actions)
        self.canvases = []
        self.worksheet_preview = None
        self.compact_actions = None
        self._commands_compact = False

    def button(self, text, handler, *, primary=False, icon=None):
        button = QPushButton(text)
        if primary:
            button.setObjectName("primary")
        if icon:
            button.setIcon(theme.icon(icon, "on_accent" if primary else None, 16))
        button.clicked.connect(handler)
        self.actions_row.addWidget(button)
        return button

    def command(self, action, *, row=None):
        button = QToolButton()
        button.setObjectName("pageAction")
        button.setDefaultAction(action)
        button.setAccessibleName(action.text())
        button.setIconSize(theme.icon_size(16))
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        if action.menu() is not None:
            button.setProperty("hasChoices", True)
            button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        (self.actions_row if row is None else row).addWidget(button)
        return button

    def notice(self, text, *, error=False):
        label = QLabel(text)
        label.setObjectName("errorBanner" if error else "notice")
        label.setWordWrap(True)
        self.layout_.addWidget(label)
        return label

    def add(self, widget, stretch=1):
        self.layout_.addWidget(widget, stretch)
        return widget

    def finish_actions(self, *, graph_inspector=None):
        normal = self.actions_row.parentWidget()
        normal.setVisible(self.actions_row.count() > 0)
        if graph_inspector is None:
            return
        buttons = [self.actions_row.itemAt(i).widget() for i in range(self.actions_row.count())]
        if len(buttons) < 3 or not all(isinstance(button, QToolButton) and button.defaultAction() for button in buttons):
            return
        self.compact_actions = QWidget()
        row = QHBoxLayout(self.compact_actions)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(self.actions_row.spacing())
        self.graph_tools = QToolButton()
        self.graph_tools.setObjectName("pageAction")
        self.graph_tools.setText(qt("qt.graph_toolbar"))
        self.graph_tools.setAccessibleName(self.graph_tools.text())
        self.graph_tools.setToolTip(self.graph_tools.text())
        self.graph_tools.setIcon(theme.classic_icon("format_graph", toolbar=True))
        self.graph_tools.setIconSize(theme.icon_size(16))
        self.graph_tools.setProperty("hasChoices", True)
        self.graph_tools.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.graph_tools.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self.graph_tools)
        for button in buttons:
            action = button.defaultAction()
            if action is not graph_inspector:
                menu.addAction(action)
        self.graph_tools.setMenu(menu)
        row.addWidget(self.graph_tools)
        self.command(graph_inspector, row=row)
        row.addStretch(1)
        self.compact_actions.hide()
        self.layout_.insertWidget(self.layout_.indexOf(normal) + 1, self.compact_actions)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.compact_actions is None:
            return
        margins = self.layout_.contentsMargins()
        available = self.width() - margins.left() - margins.right()
        items = [self.actions_row.itemAt(i) for i in range(self.actions_row.count())]
        needed = sum(item.widget().sizeHint().width() for item in items) + self.actions_row.spacing() * (len(items) - 1)
        compact = self.height() < 390 and available < needed
        if compact == self._commands_compact:
            return
        self._commands_compact = compact
        normal = self.actions_row.parentWidget()
        prev = normal if compact else self.compact_actions
        focus = self.focusWidget()
        move_focus = focus is not None and prev.isAncestorOf(focus)
        normal.setVisible(not compact)
        self.compact_actions.setVisible(compact)
        if move_focus:
            target = self.graph_tools if compact else next(
                (item.widget() for item in items if item.widget().isEnabled()), None)
            if target is not None:
                target.setFocus()

    def release(self):
        """Detach matplotlib figures from the canvases that are about to be deleted."""
        if self.worksheet_preview is not None:
            self.worksheet_preview.release()
        if hasattr(self, "xy_explorer"):
            self.xy_explorer.disconnect()
        if hasattr(self, "xy_region_selector"):
            self.xy_region_selector.disconnect()
        if hasattr(self, "xy_source_dock") and self.xy_source_dock is not None:
            self.xy_source_dock.release()
        if hasattr(self, "layout_objects_dock") and self.layout_objects_dock is not None:
            self.layout_objects_dock.release()
        for toolbar in self.findChildren(PlotNavigation):
            toolbar.release()
        for canvas in self.canvases:
            figure = canvas.figure
            if figure.canvas is canvas:
                FigureCanvasBase(figure)
        self.canvases.clear()


class MainWindow(QMainWindow):
    def __init__(self, *, recovery=None):
        super().__init__()
        self._release_gc = gui_gc.attach(self)
        self.recovery = recovery  # Recovery copies (trama_qt/recovery.py); None in tests and smoke runs.
        self.sessions = Sessions(Project())  # One per project tab; ``project`` and ``selected`` are the active one's.
        self.project_number = 1
        self._queued = []  # Files that arrived (drop, command line) while a calculation ran.
        self._deferred = []  # Tab changes that wait for the recalculation a just-typed edit started.
        self._close_pending = False
        self._pending_update = None
        self._xy_region_notice = None
        self.page = None
        self.plot_tools = None
        self.sheet = None
        self.formula_editor = None
        self.formula_dependencies = None
        self.result_tabs = None
        self.cell_search = None  # Edit → Find/Replace in Cells, created on first use.
        self.duplicate_rows = None  # Edit → Find duplicate rows, created on first use.
        self.special_cells = None  # Edit → Go to special cells, created on first use.
        self.project_search = None  # Edit → Find in Project, created on first use.
        self.table_font = font_preference(config_path())
        from .info_defaults import InfoDefaults
        prefs = load_preferences(config_path())
        self.info_defaults = InfoDefaults.load(prefs)
        hidden = prefs.get("hidden_layout_hints")
        self.hidden_layout_hints = {key for key in hidden if isinstance(key, str)} if isinstance(hidden, list) else set()
        self._initial_layout_snap = (
            prefs.get("layout_snap_grid") is True,
            prefs.get("layout_snap_objects") is True,
        )
        self.table_zoom = 100
        self.figure_zoom = 100
        self.layout_zoom = 100
        self.job = None
        self.repeat_dialog = None
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="Trama-Qt")
        from .live_layout import LiveLayoutGraphs
        self.live_layout = LiveLayoutGraphs(self)
        self.timer = QTimer(self)
        self.timer.setInterval(60)
        self.timer.timeout.connect(self._poll)
        self.actions = {}
        self.icons = {}
        self.printing = PrintCommands(self)
        self.inspector = None
        self.gallery = None  # The open gallery of graphs and layouts, in place of the page (trama_qt/gallery.py).
        self.gallery_view = {"kind": None, "text": ""}  # Its filters: a state of the view, never saved.
        self.info_editor = None
        self.worksheet_notes = None
        self.navigator_width = 244
        self.setAcceptDrops(True)
        self.setWindowIcon(QIcon(str(theme.ASSETS / "trama.png")))
        self._build()
        self.show_home()
        theme.SIGNALS.changed.connect(self._theme_changed)
        screen = self.screen().availableGeometry() if self.screen() else None
        if screen is not None:
            self.resize(min(1280, screen.width() - 40), min(820, screen.height() - 60))
        else:
            self.resize(1180, 760)
        if self.recovery is not None:
            self.recovery.attach(self)

    # == the active project tab ===================================================================
    # The window works on the active session; switching tabs swaps these without copying any data.
    @property
    def project(self):
        return self.sessions.active.project

    @project.setter
    def project(self, project):
        self.sessions.active.project = project

    @property
    def selected(self):
        return self.sessions.active.selected

    @selected.setter
    def selected(self, ref):
        self.sessions.active.selected = ref

    @property
    def inspector_wanted(self):
        return self.sessions.active.inspector_wanted

    @inspector_wanted.setter
    def inspector_wanted(self, wanted):
        self.sessions.active.inspector_wanted = wanted

    @property
    def inspector_element(self):
        return self.sessions.active.inspector_element

    @inspector_element.setter
    def inspector_element(self, element):
        self.sessions.active.inspector_element = element

    # == construction =============================================================================
    def _action(self, key, text, handler, *, icon=None, shortcut=None, tip=None):
        action = QAction(text, self)
        if key in theme.TOOLBAR_ART:
            action.setIcon(theme.classic_icon(key, toolbar=True))
        elif icon:
            action.setIcon(theme.icon(icon))
            self.icons[key] = icon
        if shortcut:
            action.setShortcut(QKeySequence(shortcut))
            action.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
        if tip:
            action.setToolTip(tip)
            action.setStatusTip(tip)
        action.triggered.connect(lambda _checked=False: handler())
        self.addAction(action)
        self.actions[key] = action
        return action

    def _build(self):
        a = self._action
        a("new_project", tr("command.new_project"), self.new_project, icon="plus", shortcut="Ctrl+N")
        self.actions["new_project"].setShortcuts([QKeySequence("Ctrl+N"), QKeySequence("Ctrl+Shift+N")])
        a("open", tr("command.open"), self.open_dialog, icon="folder-open", shortcut="Ctrl+O")
        a("close_project", tr("command.close_project"), self.close_project, icon="x", shortcut="Ctrl+W",
          tip=qt("qt.close_project_hint"))
        self.actions["close_project"].setShortcuts([QKeySequence("Ctrl+W"), QKeySequence("Ctrl+F4")])
        a("close_all_projects", qt("qt.close_all_projects"), self.close_all_projects, shortcut="Ctrl+Shift+W")
        a("next_project", qt("qt.next_project"), lambda: self.step_project(1))
        a("previous_project", qt("qt.previous_project"), lambda: self.step_project(-1))
        self.extra_result_actions = []
        self._result_shortcuts_active = None
        for prefix, step in (("next", 1), ("previous", -1)):
            key = prefix + "_result_tab"
            a(key, qt("qt." + key), lambda step=step: self._step_result_tab(step))
        a("restore_alerts", qt("qt.restore_alerts"), self.restore_layout_hints).setEnabled(bool(self.hidden_layout_hints))
        a("import", tr("command.import_into_project"), lambda: self.open_dialog(import_data=True), icon="file-up",
          shortcut="Ctrl+I")
        a("save", tr("command.save_project"), self.save, icon="save", shortcut="Ctrl+S")
        a("save_as", tr("command.save_project_as"), lambda: self.save(as_new=True), shortcut="Ctrl+Shift+S")
        a("save_copy", qt("qt.save_copy"), lambda: self.save(as_copy=True))
        a("recover", recovery_text("recover"), self.recover_projects, icon="history", tip=recovery_text("recover_tip"))
        a("recovery_settings", recovery_text("settings"), self.recovery_settings, icon="save",
          tip=recovery_text("settings_tip"))
        a("save_template", template_text("save_action"), self.save_template, icon="file-down",
          tip=template_text("save_tip"))
        a("new_from_template", template_text("new_action"), self.new_from_template, icon="sparkles",
          tip=template_text("new_tip"))
        for key in ("save_template", "new_from_template"):  # Short ribbon captions; menus and search keep the full text.
            self.actions[key].setIconText(template_text(f"{key}_short"))
        a("export", tr("command.export"), self.export, icon="upload", shortcut="Ctrl+Shift+E")
        a("export_options", tr("command.export_with_options"), self.export_with_options, icon="download")
        a("export_pdf", tr("command.export_multiple_pdf"), self.export_pdf_bundle, icon="file-down")
        a("export_batch", batch_text("command"), self.export_batch, icon="copy")
        a("export_report", report_text("command"), self.export_report, icon="book-open")
        a("print", qt("qt.print_action"), self.printing.print_sheet, shortcut="Ctrl+P")
        a("print_preview", qt("qt.print_preview"), self.printing.preview)
        a("page_setup", qt("qt.page_setup"), self.printing.page_setup)
        for app in ("Word", "PowerPoint"):
            a(f"send_{app.lower()}", qt("qt.office_action", app=app), lambda app=app: self.printing.send(app),
              tip=qt("qt.office_tip" if office.ON_WINDOWS else "qt.office_windows", app=app))
        a("import_excel", excel_text("Import Excel workbook…"), self.import_excel_workbook, icon="table-2")
        from . import source_link as linked_source
        a("refresh_source", linked_source.t("Update from file…"), lambda: linked_source.update_from_file(self),
          icon="git-compare", shortcut="Ctrl+Shift+U",
          tip=linked_source.t("Read the linked file (CSV, TSV or Excel sheet) again and review the changes before "
                              "applying them"))
        a("source_link", linked_source.t("Source link…"), lambda: linked_source.manage(self), icon="sliders-horizontal",
          tip=linked_source.t("Show, change or remove the file this worksheet is linked to"))
        a("source_links", linked_source.t("File links…"), lambda: linked_source.manage_links(self), icon="git-compare",
          shortcut="Ctrl+Alt+U", tip=linked_source.t("Check and update linked worksheets in this project together"))
        a("export_excel", excel_text("Export Excel workbook…"), self.export_excel_workbook, icon="sheet")
        a("language", tr("command.language"), self.choose_language, icon="type")
        a("processes", tr("processes.command"), self.choose_processes, icon="sliders-horizontal")
        a("check_updates", qt("qt.check_updates"), self.check_updates, icon="download")
        a("about", qt("qt.about"), self.about, icon="info")
        a("help_shortcuts", qt("qt.shortcuts"), self.show_shortcuts, shortcut="F1")
        a("focus_next_pane", qt("qt.focus_next_pane"), lambda: self.focus_workspace_pane(1), shortcut="F6")
        a("focus_previous_pane", qt("qt.focus_previous_pane"), lambda: self.focus_workspace_pane(-1),
          shortcut="Shift+F6")
        a("exit", tr("command.exit"), self.close, icon="x", shortcut="Ctrl+Q")
        a("undo", tr("command.undo"), self.undo, icon="undo-2", shortcut="Ctrl+Z")
        a("redo", tr("command.redo"), lambda: self.undo(redo=True), icon="redo-2", shortcut="Ctrl+Y")
        a("cut", tr("command.cut_cells"), lambda: self._workspace_clipboard("cut"), icon="scissors")
        a("copy", tr("command.copy_cells"), lambda: self._workspace_clipboard("copy"), icon="copy")
        a("paste", tr("ribbon.paste"), lambda: self._workspace_clipboard("paste"), icon="clipboard-paste")
        a("paste_special", tr("command.paste_special"), lambda: self._sheet_call("paste", special=True),
          icon="clipboard-paste", shortcut="Ctrl+Shift+V")
        a("paste_transpose", tr("command.paste_transpose"), lambda: self._workspace_clipboard("paste_transpose"),
          icon="arrow-up-down", shortcut="Ctrl+Shift+T")
        a("paste_table", tr("command.paste_as_new_table"), self.paste_table, icon="table-2")
        for key, shortcut in SELECTION_COMMANDS.items():
            action = a(key, qt("qt." + key), lambda key=key: self._select_grid_cells(key),
                       shortcut=shortcut, tip=qt("qt." + key + "_tip"))
            action.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)
        a("clear_cells", tr("command.clear_selected_cells"), self._clear_selected_cells, icon="trash-2")
        a("new_table", tr("command.new_table"), self.choose_table, icon="table", shortcut="Ctrl+T",
          tip=qt("qt.create_sheet_tip"))
        a("category_order", tr("command.category_order"), self.edit_category_order, icon="arrow-up-down")
        a("variable_properties", tr("command.variable_properties"), self.edit_variable_properties,
          icon="sliders-horizontal")
        a("delete_columns", qt("qt.delete_columns"), self.delete_columns, icon="trash-2")
        a("new_info", tr("command.new_info"), self.new_info, icon="info")
        a("info_properties", tr("command.info_properties"), self.info_properties, icon="sliders-horizontal")
        a("note_font", qt("qt.note_font"), lambda: self.info_editor.choose_note_font())
        a("note_layout", qt("qt.note_layout"), lambda: self.info_editor.choose_note_layout())
        from .info_editor import t as info_text

        for key, label, kind, icon in (("family_data", "source_table", "data", "table"),
                                        ("family_info", "linked_info", "info", "info"),
                                        ("family_results", "family_results", "result", "sigma"),
                                        ("family_graphs", "graphs", "graph", "chart-line")):
            a(key, tr(f"command.{label}"), lambda kind=kind: self.browse_family(kind), icon=icon)
        a("family_gallery", qt("qt.family_linked_sheets"), self.browse_family, icon="gallery-thumbnails",
          shortcut="Ctrl+Alt+J", tip=qt("qt.family_linked_sheets_tip"))
        a("duplicate_family", ui("Duplicate family…"), self.duplicate_family, icon="copy")
        a("save_family", ui("Save family as…"), self.save_family_as, icon="save")
        a("family_template", template_text("family_action"), self.save_family_template, icon="file-down",
          tip=template_text("family_tip"))
        a("family_print", qt("qt.family_print"), self.printing.print_family, icon="printer")
        a("family_export_graphs", qt("qt.family_export_graphs"), lambda: self.export_batch(family="graph"),
          icon="file-down")
        a("family_export_layouts", qt("qt.family_export_layouts"), lambda: self.export_batch(family="layout"),
          icon="file-down")
        a("insert_cells", qt("qt.insert_cells"), self.edit_block, shortcut="Alt+Insert", tip=qt("qt.insert_cells_tip"))
        a("delete_cells", qt("qt.delete_cells"), lambda: self.edit_block(deleting=True),
          shortcut="Alt+Delete", tip=qt("qt.delete_cells_tip"))
        a("insert_row", qt("qt.insert_row"), self.insert_row, icon="rows-3")
        a("insert_column", qt("qt.insert_column"), self.insert_column, icon="columns-3")
        a("create_numeric_series", qt("qt.create_numeric_series"), self.create_numeric_series,
          shortcut="Ctrl+Alt+N", icon="hash")
        a("formula", ui("Formula…"), self.edit_formula, icon="sigma")
        a("freeze_formula", tr("worksheet.formula.freeze"), self.freeze_worksheet_formula)
        a("formula_dependencies", qt("qt.formula_dependencies"),
          lambda _checked=False: self.open_formula_dependencies(),
          icon="git-compare", shortcut="Ctrl+Shift+D", tip=qt("qt.formula_dependencies_tip"))
        a("delete_rows", qt("qt.delete_rows"), self.delete_rows, icon="trash-2")
        a("move_rows_up", qt("qt.move_rows_up"), self.move_rows_up, icon="chevron-up", shortcut="Alt+Up")
        a("move_rows_down", qt("qt.move_rows_down"), self.move_rows_down, icon="chevron-down", shortcut="Alt+Down")
        a("move_rows_first", qt("qt.move_rows_first"), lambda: self.move_rows_to_edge(first=True))
        a("move_rows_last", qt("qt.move_rows_last"), lambda: self.move_rows_to_edge(first=False))
        a("sort_rows", qt("qt.sort_rows"), self.sort_rows, icon="arrow-up-down")
        a("sort_by_x", qt("qt.sort_by_x"), self.sort_by_x)
        a("sort_by_row_title", qt("qt.sort_by_row_title"), self.sort_by_row_title)
        a("reverse_rows", qt("qt.reverse_rows"), self.reverse_rows)
        a("reset_row_height", qt("qt.reset_row_height"), self.reset_row_height, shortcut="Alt+0")
        a("exclude", tr("ribbon.exclude"), self.toggle_exclusion, icon="filter", shortcut="Ctrl+E")
        a("analyze", tr("ribbon.analyze"), self.analyze, icon="sigma", shortcut="Ctrl+Shift+A")
        a("select_transform", ui(SELECT_TRANSFORM) + "…",
          lambda: self.analyze(method=SELECT_TRANSFORM, only=SELECT_TRANSFORM), icon="table-2")
        a("xy_transform", ui(XY_TRANSFORM) + "…",
          lambda: self.analyze(method=XY_TRANSFORM, only=XY_TRANSFORM), icon="table-2")
        a("pivot_table", tr("pivot.menu"), lambda: self.analyze(method=pivot_table.METHOD), icon="table-2")
        a("power", tr("command.power"), lambda: self.analyze(method=power_plan.METHOD, only=power_plan.METHOD),
          icon="chart-line")
        a("paired_power", tr("command.paired_power"),
          lambda: self.analyze(method=mcnemar_power.METHOD, only=mcnemar_power.METHOD), icon="chart-line")
        a("simulate", tr("command.simulate"), self.simulate_data, icon="table-2")
        a("monte_carlo", tr("command.monte_carlo"), lambda: self.analyze(method=MONTE_CARLO, only=MONTE_CARLO),
          icon="sigma")
        a("transpose_xy", tr("command.transpose_xy"), lambda: self.analyze(method=TRANSPOSE_XY, only=TRANSPOSE_XY),
          icon="arrow-up-down")
        a("plot_function", tr("command.plot_function"), lambda: self.analyze(method=PLOT_FUNCTION, only=PLOT_FUNCTION),
          icon="chart-line")
        a("load_example", tr("command.load_example"), self.load_example, icon="sparkles")
        a("new_graph", tr("command.new_graph"), self.new_graph, icon="chart-line", shortcut="Ctrl+G")
        a("change", tr("command.change_parameters"), self.change_parameters, icon="sliders-horizontal",
          shortcut="Ctrl+Shift+P")
        a("change_graph_type", qt("qt.change_graph_type"), self.change_graph_type, icon="chart-column")
        a("format_graph", tr("graph.format.title"), self.format_graph, icon="palette", shortcut="Ctrl+Shift+F")
        a("format_confidence_overlays", qt("qt.format_confidence_overlays"), self.format_confidence_overlays,
          icon="shapes", shortcut="Ctrl+Alt+E")
        for axis in ("x", "y", "right"):
            a(f"format_axis_{axis}", qt(f"qt.format_axis_{axis}"), lambda axis=axis: self.format_graph(axis=axis))
        a("format_legend", tr("legend_editor.button"), self.format_legend, icon="rows-3", shortcut="Ctrl+Alt+Shift+L")
        a("format_grouped_bar", tr("grouped_bar.command"), self.format_grouped_bar, icon="palette")
        a("reverse_legend", qt("qt.reverse_legend"), self.reverse_legend, icon="arrow-up-down")
        a("series_drawing_order", qt("qt.series_drawing_order"), self.edit_series_drawing_order,
          icon="rows-3", shortcut="Ctrl+Alt+Y")
        a("reverse_series_drawing_order", qt("qt.reverse_series_drawing_order"), self.reverse_series_drawing_order,
          icon="arrow-up-down")
        a("bubble_style", tr("bubble.style.button"), self.edit_bubble_style, icon="shapes", shortcut="Ctrl+Shift+B")
        from .graph_style_preset_dialog import t as preset_text
        a("graph_style_presets", preset_text("action"), self.graph_style_presets, icon="sparkles")
        from .batch_figure_styles_dialog import t as batch_style_text
        a("batch_figure_styles", batch_style_text("action"), self.batch_figure_styles, icon="sparkles")
        a("inspector", tr("graph.inspector.title"), self.toggle_inspector, icon="paintbrush", shortcut="Ctrl+Shift+I")
        a("inspect_xy_points", qt("qt.xy_points_action"), self.toggle_xy_points, icon="search", shortcut="Ctrl+Alt+I")
        self.actions["inspect_xy_points"].setCheckable(True)
        a("select_xy_region", qt("qt.xy_region_action"), self.toggle_xy_region,
          icon="square", shortcut="Ctrl+Alt+X", tip=qt("qt.xy_region_tip"))
        self.actions["select_xy_region"].setCheckable(True)
        a("xy_source_sheet", qt("qt.xy_source_action"), self.toggle_xy_source_sheet,
          icon="columns-3", shortcut="Ctrl+Alt+S")
        self.actions["xy_source_sheet"].setCheckable(True)
        a("explore_dendrogram_branch", qt("qt.branch_explore_action"), self.explore_dendrogram_branch,
          icon="search", shortcut="Ctrl+Alt+B", tip=qt("qt.branch_explore_tip"))
        a("plot_insets", tr("plot_insets.action"), self.edit_plot_insets, icon="zoom-in",
          shortcut="Ctrl+Alt+Shift+I")
        a("annotations", tr("command.graph_annotations"), self.edit_annotations, icon="type")
        a("shapes", tr("shape.button"), self.edit_shapes, icon="shapes")
        a("linked_table", tr("command.linked_table"), self.edit_linked_tables, icon="table-2")
        a("linked_table_selection", tr("command.linked_table_selection"), self.insert_linked_table_from_selection,
          icon="table-2")
        a("arrange_shapes", tr("command.arrange_shapes"), self.arrange_shapes, icon="shapes")
        for command in LAYOUT_EDGES:
            a(f"layout_{command}", tr(f"arrange.option.{command}"),
              lambda name=command: self.arrange_layout_selection(name))
        for command in (*LAYOUT_DISTRIBUTIONS, *LAYOUT_AXIS_ALIGNMENT, "lock"):
            a(f"layout_{command}", qt(f"qt.layout_{command}"),
              lambda name=command: self.arrange_layout_selection(name))
        a("layout_group", tr("shape.objects.group"), lambda: self.arrange_layout_selection("group"),
          shortcut="Ctrl+G")
        a("layout_ungroup", tr("shape.objects.ungroup"), lambda: self.arrange_layout_selection("ungroup"),
          shortcut="Ctrl+Shift+G")
        a("layout_front", qt("qt.layout_front"), lambda: self.arrange_layout_selection("front"))
        a("layout_forward", qt("qt.layout_forward"), lambda: self.arrange_layout_selection("forward"))
        a("layout_backward", qt("qt.layout_backward"), lambda: self.arrange_layout_selection("backward"))
        a("layout_back", qt("qt.layout_back"), lambda: self.arrange_layout_selection("back"))
        a("layout_center_page", qt("qt.layout_center_page"), self.center_layout_panels,
          tip=qt("qt.layout_center_page_tip"))
        a("layout_duplicate", qt("qt.layout_duplicate"), self.duplicate_layout_panels, shortcut="Ctrl+D",
          tip=qt("qt.layout_duplicate_tip"))
        a("layout_position", qt("qt.layout_position"), lambda: self.edit_layout_geometry())
        a("nudge", qt("qt.nudge"), self.nudge)
        a("layout_equalize", qt("qt.layout_equalize"), lambda: self.edit_layout_geometry(equalize=True))
        for key, commands in (("layout_align_edges", LAYOUT_EDGES), ("layout_distribute", LAYOUT_DISTRIBUTIONS)):
            menu = QMenu(qt(f"qt.{key}"), self)
            for name in commands:
                if name == "top":
                    menu.addSeparator()
                menu.addAction(self.actions[f"layout_{name}"])
            self.actions[key] = menu.menuAction()
        a("pairwise", tr("command.pairwise"), self.pairwise_comparisons, icon="git-compare")
        a("compact_letters", tr("command.compact_letters"), lambda: self.pairwise_comparisons(letters=True),
          icon="type")
        a("new_layout", tr("command.new_layout"), self.new_layout, icon="layout-grid", shortcut="Ctrl+L")
        a("edit_layout", tr("command.edit_layout"), lambda: self.new_layout(edit=True), icon="layout-grid")
        a("place_layout_graph", qt("qt.layout_place_graph"), self.place_layout_graph, icon="chart-line")
        a("replace_layout_graph", qt("qt.layout_replace_graph"), self.replace_layout_graph, icon="chart-line")
        a("edit_layout_text", qt("qt.edit_layout_text"), self.edit_layout_text, icon="type")
        a("insert_layout_text", qt("qt.insert_layout_text"), lambda: self.edit_layout_text(insert=True), icon="type")
        a("remove_layout_text", qt("qt.remove_layout_text"), self.remove_layout_text, icon="trash-2")
        a("layout_clear_background", qt("qt.layout_clear_background"), self.toggle_layout_panel_background,
          tip=qt("qt.layout_clear_background_tip")).setCheckable(True)
        a("layout_go_origin", qt("qt.layout_go_origin"), self.go_to_layout_origin, icon="move-up-right",
          shortcut="Ctrl+Alt+Shift+O")
        a("layout_objects", qt("qt.layout_objects"), self.toggle_layout_objects, icon="rows-3",
          shortcut="Ctrl+Alt+O", tip=qt("qt.layout_objects_tip")).setCheckable(True)
        a("recalculate", qt("qt.recalculate"), self.recalculate, icon="history", shortcut="F9")
        a("use_result", qt("qt.use_as_data"), self.use_result_as_data, icon="table-2")
        a("analysis_graph", qt("qt.show_analysis_graph"), lambda: self.switch_run_view("graph"), icon="chart-line")
        a("analysis_tables", tr("command.analysis_results"), lambda: self.switch_run_view("result"), icon="sigma")
        for index, key in enumerate(RESULT_TABLE_COMMANDS):
            action = a(key, qt("qt.result_table_number", number=index + 1),
                       lambda index=index: self._pick_result_table(index, focus=True), shortcut=f"Ctrl+{index + 1}")
            action.setCheckable(True)
        a("fit_graph", qt("qt.fit_graph"), self.fit_preview, icon="house")
        a("fit_layout_page", qt("qt.fit_entire_page"), self.fit_page, icon="layout-grid")
        a("layout_rulers", qt("qt.layout_rulers"), self.update_layout_view,
          shortcut="Ctrl+Alt+Shift+R").setCheckable(True)
        a("layout_page_grid", qt("qt.layout_page_grid"), self.update_layout_view,
          shortcut="Ctrl+Alt+Shift+G").setCheckable(True)
        a("layout_snap_grid", qt("qt.layout_snap_grid"), self.update_layout_snap,
          tip=qt("qt.layout_snap_grid_tip")).setCheckable(True)
        a("layout_snap_objects", qt("qt.layout_snap_objects"), self.update_layout_snap,
          tip=qt("qt.layout_snap_objects_tip")).setCheckable(True)
        self.actions["layout_snap_grid"].setChecked(self._initial_layout_snap[0])
        self.actions["layout_snap_objects"].setChecked(self._initial_layout_snap[1])
        a("plot_margins", qt("qt.plot_margins"), self.adjust_plot_margins, icon="sliders-horizontal")
        a("analyze_result", tr("chain.analyze_result"), self.analyze_result_table, icon="git-compare")
        a("kmeans_assignment_plot", method_label(KMEANS_ASSIGNMENT_PLOT) + "…",
          self.kmeans_assignment_plot, icon="chart-line")
        a("source_analysis", tr("chain.source_analysis"), self.source_analysis, icon="chevron-up")
        a("change_input", tr("chain.change_input"), self.change_input_result, icon="arrow-up-down")
        a("repeat_analysis", repeat_text("command"), self.repeat_analysis, icon="copy", tip=repeat_text("tip"))
        self.actions["repeat_analysis"].setIconText(repeat_text("short"))
        for action in (
            a("main_toolbar", qt("qt.main_toolbar"), self._sync_workspace_bars),
            a("navigator", qt("qt.navigator_panel"), self._sync_workspace_bars,
              shortcut="Ctrl+F1", tip=tr("command.toggle_navigator")),
            a("bottom_toolbar", qt("qt.bottom_toolbar"), self._sync_workspace_bars),
        ):
            action.setCheckable(True)
            action.setChecked(True)
        a("row_titles", tr("setup.row_titles"), self.toggle_row_titles).setCheckable(True)
        for command, icon in (("duplicate", "copy"), ("rename", "type"), ("delete", "trash-2"),
                              ("move_up", "chevron-up"), ("move_down", "chevron-down"),
                              ("reorder", "arrow-up-down"), ("freeze", "lock")):
            a(f"sheet_{command}", qt(f"qt.sheet_{command}"),
              lambda command=command: self._worksheet_command(self.selected, command), icon=icon)
        for key, color in HIGHLIGHT_COMMANDS.items():
            a(key, qt(f"qt.{key}"), lambda color=color: self._highlight_current_sheet(color))
        for key, color in FAMILY_HIGHLIGHT_COMMANDS.items():
            label = (qt("qt.family_highlight_color", color=qt(f"qt.sheet_highlight_{color}").lower())
                     if color else qt("qt.family_highlight_none"))
            a(key, label, lambda color=color: self._highlight_family(color), tip=qt("qt.family_highlight_tip"))
        a("sheet_notes", qt("qt.sheet_notes"), self.open_worksheet_notes, icon="book-open")
        for key, color in NEW_NOTE_COMMANDS.items():
            a(key, qt(f"qt.{key}"), lambda color=color: self.open_worksheet_notes(new_color=color))
        a("find_sheet", tr("nav.search"), self.focus_sheet_search, icon="search", shortcut="Ctrl+F")
        a("find_cells", qt("qt.find_cells"), lambda: self.open_cell_search(replace=False), icon="search",
          tip=qt("qt.find_cells_tip"))
        a("find_duplicates", qt("qt.find_duplicates"), self.open_duplicate_rows, icon="search",
          tip=qt("qt.find_duplicates_tip"))
        a("go_to_special_cells", qt("qt.go_to_special_cells"), self.open_special_cells, icon="search",
          shortcut="F5", tip=qt("qt.go_to_special_cells_tip"))
        a("replace_cells", qt("qt.replace_cells"), lambda: self.open_cell_search(replace=True), icon="type",
          shortcut="Ctrl+H", tip=qt("qt.replace_cells_tip"))
        a("find_project", qt("qt.find_project"), self.open_project_search, icon="search",
          shortcut="Ctrl+Alt+F", tip=qt("qt.find_project_tip"))
        a("combined_navigator", tr("command.toggle_data_results"), self.toggle_combined_navigator,
          icon="panel-bottom").setCheckable(True)
        for prefix, step, key, icon in (("previous", -1, "PgUp", "arrow-left"), ("next", 1, "PgDown", "arrow-right")):
            name = prefix + "_sheet"
            a(name, tr("command." + name), lambda step=step: self.open_neighbour_sheet(step), icon=icon)
            name = prefix + "_in_section"
            a(name, tr("command." + name), lambda step=step: self.open_neighbour_sheet(step, within=True),
              shortcut="Ctrl+" + key)
        a("back_sheet", tr("command.back_sheet"), lambda: self.step_sheet(-1), shortcut="Alt+Left")
        a("forward_sheet", tr("command.forward_sheet"), lambda: self.step_sheet(1), shortcut="Alt+Right")
        self.section_creation = {}
        for number, (kind, (label, icon, letter)) in enumerate(SECTION_COMMANDS.items(), 1):
            caption = tr(label)
            name = qt("qt.open_named_section", section=caption)
            primary = QKeySequence(f"Ctrl+Alt+{letter}")
            action = a(f"section_{kind}", name, lambda kind=kind: self.open_section(kind))
            action.setShortcuts([primary, QKeySequence(f"Alt+{number}")])
            if kind in {"result", "layout"}:
                create = self.actions["analyze" if kind == "result" else "new_layout"]
                self.section_creation[action] = (kind, create)
                action.installEventFilter(self)
            shortcut = " / ".join(seq.toString(QKeySequence.SequenceFormat.NativeText) for seq in action.shortcuts())
            action.setIconText(caption)
            action.setToolTip(f"{name} ({shortcut})")
            action.setCheckable(True)
            action.setIcon(theme.classic_icon(icon, toolbar=True))
        themes = QActionGroup(self)
        for mode, icon in (("system", "monitor"), ("light", "sun"), ("dark", "moon")):
            action = a(f"theme_{mode}", qt(f"qt.theme_{mode}"), lambda mode=mode: theme.set_mode(mode), icon=icon,
                       tip=qt("qt.theme_hint"))
            action.setCheckable(True)
            action.setChecked(theme.STATE["mode"] == mode)
            themes.addAction(action)
        a("sheet_view", qt("qt.sheet_view"), self.close_gallery).setCheckable(True)
        a("gallery", gallery_text("action"), self.toggle_gallery, icon="gallery-thumbnails", shortcut="Ctrl+Shift+G",
          tip=gallery_text("tip")).setCheckable(True)
        for key in ("sheet_view", "gallery"):
            self.actions[key].triggered.connect(self._sync_view_mode)
        a("table_font", tr("command.table_font"), self.choose_table_font)
        a("info_defaults", qt("qt.info_defaults"), self.choose_info_defaults, icon="info")
        a("cell_background", tr("command.cell_background"), self.change_cell_background)
        a("clear_cell_background", tr("command.clear_cell_background"), lambda: self.change_cell_background(clear=True))
        a("conditional_formatting", tr("command.conditional_formatting"), self.edit_conditional_formatting,
          tip=qt("qt.conditional_formatting_tip"))
        a("format_data_table", qt("qt.format_data_table"), self.format_data_table, icon="table", tip=qt("qt.format_table_tip"))
        a("edit_column_titles", qt("qt.edit_column_titles"), lambda: self.format_data_table(tab=1))
        a("edit_subcolumn_titles", qt("qt.edit_subcolumn_titles"), lambda: self.format_data_table(tab=2))
        a("number_format", tr("command.number_format"), self.change_number_format, icon="hash", tip=qt("qt.number_tip"))
        a("decimal_format", qt("qt.decimal_format"), lambda: self.change_number_format(decimal_only=True),
          shortcut="Ctrl+Alt+D")
        a("column_width", qt("qt.column_width"), self.change_column_width, tip=qt("qt.width_hint"))
        for key, step, shortcut in (("sheet_zoom_in", 1, "Ctrl+="), ("sheet_zoom_out", -1, "Ctrl+-")):
            a(key, tr(f"command.{key}"), lambda step=step: self._step_status_zoom(step), shortcut=shortcut)
        self.zoom_choices = {}
        zoom_levels = QActionGroup(self)
        for percent in ZOOM_PRESETS:
            key = "sheet_zoom_reset" if percent == 100 else f"zoom_{percent}"
            label = qt("qt.zoom_actual") if percent == 100 else f"{percent}%"
            action = a(key, label, lambda value=percent: self._apply_zoom(value),
                       shortcut="Ctrl+0" if percent == 100 else None)
            action.setCheckable(True)
            zoom_levels.addAction(action)
            self.zoom_choices[percent] = action
        a("worksheet_preview", tr("modern.preview"), self.toggle_worksheet_preview).setCheckable(True)
        a("search", qt("qt.search_command"), self.focus_search, shortcut="Ctrl+K")
        for name, method in (("descriptive", "Descriptive statistics"), ("ttest", "t-test"),
                             ("anova", "One-way ANOVA"), ("correlation", "Correlation"),
                             ("correlation_matrix", CORRELATION_MATRIX),
                             ("partial_correlation", PARTIAL_CORRELATION),
                             ("linear", "Linear regression"), ("nonlinear", "Nonlinear regression"),
                             ("survival", "Kaplan–Meier survival"), ("contingency", "Contingency table"),
                             ("stratified_tables", "Stratified 2×2 tables")):
            a(name, method_label(method), lambda method=method: self.analyze(method=method))
        a("multinomial", method_label(MULTINOMIAL_LOGIT) + "…", lambda: self.analyze(method=MULTINOMIAL_LOGIT))
        a("firth_logit", method_label(FIRTH_LOGIT) + "…", lambda: self.analyze(method=FIRTH_LOGIT))
        a("factor_analysis", method_label(factor_analysis.METHOD) + "…",
          lambda: self.analyze(method=factor_analysis.METHOD))
        a("quantile_regression", method_label(QUANTILE_REGRESSION) + "…",
          lambda: self.analyze(method=QUANTILE_REGRESSION))
        a("hurdle_count", method_label(HURDLE_COUNT) + "…", lambda: self.analyze(method=HURDLE_COUNT))
        a("pls_regression", tr("pls.menu"), lambda: self.analyze(method=pls_regression.METHOD))
        a("ridge_regression", tr("ridge.menu"), lambda: self.analyze(method=ridge_regression.METHOD))
        a("ridge_logit", tr("rlogit.menu"), lambda: self.analyze(method=ridge_logit.METHOD))
        a("elastic_net", tr("enet.menu"), lambda: self.analyze(method=elastic_net.METHOD))
        a("enet_logit", tr("elogit.menu"), lambda: self.analyze(method=enet_logit.METHOD))
        a("huber_regression", tr("huber.menu"), lambda: self.analyze(method=huber_regression.METHOD))
        a("theil_sen", tr("theil.menu"), lambda: self.analyze(method=theil_sen.METHOD))
        a("canonical_correlation", method_label(CANONICAL_CORRELATION) + "…",
          lambda: self.analyze(method=CANONICAL_CORRELATION))
        a("distance_correlation", tr("dcor.menu"), lambda: self.analyze(method=distance_correlation.METHOD))
        a("permanova", tr("permanova.menu"), lambda: self.analyze(method=permanova.METHOD))
        a("pcoa", tr("pcoa.menu"), lambda: self.analyze(method=pcoa.METHOD))
        a("kmedoids", tr("kmedoids.menu"), lambda: self.analyze(method=kmedoids.METHOD))
        a("permanova_factorial", tr("pfact.menu"), lambda: self.analyze(method=permanova_factorial.METHOD))
        a("lda", tr("lda.menu"), lambda: self.analyze(method=lda.METHOD))
        a("qda", tr("qda.menu"), lambda: self.analyze(method=qda.METHOD))
        a("rda", tr("rda.menu"), lambda: self.analyze(method=rda.METHOD))
        a("sign_test", tr("sign.menu"), lambda: self.analyze(method=sign_test.METHOD))
        a("mann_kendall", tr("mk.menu"), lambda: self.analyze(method=mann_kendall.METHOD))
        a("control_chart", tr("spc.menu"), lambda: self.analyze(method=control_chart.METHOD), icon="chart-line")
        a("gage_rr", tr("grr.menu"), lambda: self.analyze(method=gage_rr.METHOD), icon="chart-column")
        a("process_capability", tr("pcap.menu"), lambda: self.analyze(method=process_capability.METHOD),
          icon="chart-column")
        a("manova", tr("manova.menu"), lambda: self.analyze(method=manova.METHOD))
        a("missing_patterns", tr("missing_patterns.menu"), lambda: self.analyze(method=missing_patterns.METHOD))
        a("parallel_coordinates", tr("parallel.menu"), lambda: self.analyze(method=parallel_coordinates.METHOD),
          icon="chart-line")
        a("waterfall_plot", method_label(waterfall_plot.METHOD) + "…",
          lambda: self.analyze(method=waterfall_plot.METHOD), icon="chart-column")
        a("dumbbell_plot", tr("dumbbell.menu"),
          lambda: self.analyze(method=dumbbell_plot.METHOD), icon="chart-line")
        a("ternary_plot", tr("ternary.menu"),
          lambda: self.analyze(method=ternary_plot.METHOD), icon="shapes")
        a("alluvial_plot", tr("alluvial.menu"),
          lambda: self.analyze(method=alluvial_plot.METHOD), icon="spline")
        a("set_intersections", tr("set_intersections.menu"),
          lambda: self.analyze(method=set_intersections.METHOD), icon="grid-3x3")
        a("calendar_heatmap", tr("calendar_heatmap.menu"),
          lambda: self.analyze(method=calendar_heatmap.METHOD), icon="calendar-days")
        a("marginal_scatter", tr("marginal_scatter.menu"),
          lambda: self.analyze(method=marginal_scatter.METHOD), icon="chart-column")
        a("replicate_traces", tr("xytraces.menu"),
          lambda: self.analyze(method=replicate_traces.METHOD), icon="chart-line")
        a("ridgeline_plot", tr("ridgeline.menu"),
          lambda: self.analyze(method=ridgeline_plot.METHOD), icon="chart-line")
        self.drawing = GraphDrawing(self)  # Pointer tools of the graph canvas: actions before the ribbon.
        self.drawing.create_actions()
        self.table_move = LinkedTableCanvas(self)
        self.table_move.create_actions()
        self.insets = GraphInsets(self)
        self.insets.create_actions()
        self.text_format = TextFormat(self)  # The Text group: font, size, colour, bold, italic, underline, alignment.
        self.text_format.create_actions()
        from .frozen_panes import PaneCommands
        self.frozen_panes = PaneCommands(self)  # Fixed rows and columns: a view setting of this session only.
        self.frozen_panes.create_actions()
        from .row_filter import RowFilterController
        self.row_filter = RowFilterController(self)
        self.row_filter.create_actions()
        from .result_conditional_formatting import ResultConditionalFormattingController
        self.result_cf = ResultConditionalFormattingController(self)
        from .scatter_matrix_selection import ScatterSelectionController
        self.scatter_selection = ScatterSelectionController(self)
        from .alluvial_plot import AlluvialSelectionController
        self.alluvial_selection = AlluvialSelectionController(self)
        from .set_intersections import SetIntersectionsSelectionController
        self.set_intersections_selection = SetIntersectionsSelectionController(self)
        from .calendar_heatmap import CalendarSelectionController
        self.calendar_selection = CalendarSelectionController(self)
        from .marginal_scatter import MarginalScatterSelectionController
        self.marginal_selection = MarginalScatterSelectionController(self)
        from .dumbbell_plot import DumbbellSelectionController
        self.dumbbell_selection = DumbbellSelectionController(self)
        from .ternary_plot import TernarySelectionController
        self.ternary_selection = TernarySelectionController(self)
        self.command_menus = build_menus(self)
        self.search_dialog = None

        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.toolbar = ClassicToolbar(self.actions, self.text_format)
        root.addWidget(self.toolbar)
        self.project_strip = self._project_strip()
        root.addWidget(self.project_strip)

        body = QSplitter(Qt.Orientation.Horizontal)
        body.setContentsMargins(0, 0, 0, 0)
        body.setHandleWidth(4)
        self.body = body
        nav_card = QFrame()
        nav_card.setObjectName("classicNavigator")
        nav_layout = QVBoxLayout(nav_card)
        nav_layout.setContentsMargins(2, 2, 2, 2)
        nav_layout.setSpacing(2)
        self.sheet_search = QLineEdit(nav_card)
        self.sheet_search.setPlaceholderText(tr("nav.search"))
        self.sheet_search.setAccessibleName(tr("nav.search"))
        self.sheet_search.setClearButtonEnabled(True)
        self.sheet_search.addAction(theme.classic_icon("search"), QLineEdit.ActionPosition.LeadingPosition)
        self.sheet_search.textChanged.connect(self.filter_sheets)
        nav_layout.addWidget(self.sheet_search)
        self.navigator = GraphNavigator(self.layout_drag_graph)
        self.navigator.setObjectName("navigator")
        self.navigator.setHeaderHidden(True)
        self.navigator.setRootIsDecorated(True)
        self.navigator.setIndentation(16)
        self.navigator.setIconSize(theme.icon_size(16))
        self.navigator.itemClicked.connect(self._navigate)
        self.navigator.itemActivated.connect(self._navigate)
        self.navigator.itemExpanded.connect(lambda item: self._remember_folder(item, True))
        self.navigator.itemCollapsed.connect(lambda item: self._remember_folder(item, False))
        self.navigator.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.navigator.customContextMenuRequested.connect(self._navigator_menu)
        nav_layout.addWidget(self.navigator)
        self.nav_card = nav_card
        body.addWidget(nav_card)
        page_card = QFrame()
        page_card.setObjectName("classicSheet")
        self.page_layout = QVBoxLayout(page_card)
        self.page_layout.setContentsMargins(0, 0, 0, 0)
        body.addWidget(page_card)
        body.setStretchFactor(0, 0)
        body.setStretchFactor(1, 1)
        body.setSizes([self.navigator_width, 900])
        root.addWidget(body, 1)
        self.setCentralWidget(central)

        status = self.statusBar()
        status.setSizeGripEnabled(True)
        self.sheet_previous = QToolButton()
        self.sheet_next = QToolButton()
        self.sheet_picker = SheetPicker()
        self.sheet_picker.setAccessibleName(qt("qt.sheet_picker"))
        self.sheet_picker.setMinimumContentsLength(18)
        self.sheet_picker.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.sheet_picker.setMaximumWidth(265)
        self.sheet_picker.activated.connect(self._pick_sheet)
        self.sheet_picker.renameRequested.connect(self._rename_picked_sheet)
        self.gallery_button = QToolButton()
        for button, key in ((QToolButton(), "navigator"), (self.sheet_previous, "previous_sheet"),
                            (self.sheet_next, "next_sheet"), (self.gallery_button, "gallery")):
            button.setProperty("statusTool", True)
            self.actions[key].setIcon(theme.classic_icon(key, toolbar=True))
            button.setDefaultAction(self.actions[key])
            button.setAccessibleName(self.actions[key].text())
            status.addWidget(button)
        status.addWidget(self._status_divider())
        self.section_buttons = {}
        for kind in SECTION_COMMANDS:
            button = self.section_buttons[kind] = QToolButton()
            button.setProperty("statusTool", True)
            action = self.actions[f"section_{kind}"]
            button.setDefaultAction(action)
            button.setAccessibleName(action.text())
            status.addWidget(button)
        status.addWidget(self._status_divider())
        status.addWidget(self.sheet_picker)
        family = self.family_button = QToolButton()
        family.setProperty("statusTool", True)
        family.setObjectName("statusLinkedSheets")
        self.actions["family_gallery"].setIcon(theme.classic_icon("family_gallery", toolbar=True))
        family.setDefaultAction(self.actions["family_gallery"])
        family.setAccessibleName(family.defaultAction().text())
        status.addWidget(family)
        status.addWidget(self._status_divider())
        self.cell_label = StatusLabel("")
        self.cell_label.setAccessibleName(qt("qt.worksheet_position"))
        status.addWidget(self.cell_label, 2)
        self.status_results = QComboBox()
        self.status_results.setAccessibleName(qt("qt.result_table"))
        self.status_results.setMaximumWidth(200)
        self.status_results.setMinimumContentsLength(11)
        self.status_results.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.status_results.activated.connect(self._pick_result_table)
        status.addWidget(self.status_results)
        self.message = StatusLabel(qt("qt.ready"))
        self.message.setObjectName("statusMessage")
        self._message_timer = QTimer(self)
        self._message_timer.setSingleShot(True)
        self._message_timer.timeout.connect(self._message_expired)
        status.addWidget(self.message, 1)
        self.zoom_bar = QWidget()
        zoom_row = QHBoxLayout(self.zoom_bar)
        zoom_row.setContentsMargins(0, 0, 0, 0)
        zoom_row.setSpacing(1)
        for step, symbol in ((-1, "minus"), (1, "plus"), (0, None)):
            button = QToolButton()
            button.setProperty("statusTool", True)
            label = qt({-1: "qt.status_zoom_out", 1: "qt.status_zoom_in", 0: "qt.status_zoom_reset"}[step])
            button.setToolTip(label)
            button.setAccessibleName(label)
            button.clicked.connect(lambda _checked=False, step=step: self._step_status_zoom(step))
            if symbol:
                button.setIcon(theme.classic_icon(f"zoom_{symbol}", toolbar=True))
            else:
                self.zoom_percent = button
                button.setText("100%")
            zoom_row.addWidget(button)
        self.zoom_slider = QSlider(Qt.Orientation.Horizontal)
        self.zoom_slider.setRange(0, len(ZOOM_LEVELS) - 1)
        self.zoom_slider.setValue(ZOOM_LEVELS.index(100))
        self.zoom_slider.setTracking(False)
        self.zoom_slider.setFixedWidth(76)
        self.zoom_slider.setAccessibleName(qt("qt.view_zoom"))
        self.zoom_slider.setToolTip(qt("qt.view_zoom"))
        self.zoom_slider.valueChanged.connect(self._set_status_zoom)
        zoom_row.insertWidget(1, self.zoom_slider)
        status.addPermanentWidget(self.zoom_bar)
        self.progress = QProgressBar()
        self.progress.setFixedWidth(100)
        self.progress.setTextVisible(False)
        self.progress.setVisible(False)
        status.addPermanentWidget(self.progress)
        self.cancel_button = QToolButton()
        self.cancel_button.setText(tr("bar.cancel_calculation"))
        self.cancel_button.clicked.connect(self.cancel_calculation)
        self.cancel_button.setVisible(False)
        self.cancel_button.ensurePolished()
        self.cancel_button.setMinimumWidth(self.cancel_button.minimumSizeHint().width())
        status.addPermanentWidget(self.cancel_button)

    @staticmethod
    def _status_divider():
        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.VLine)
        divider.setObjectName("statusDivider")
        divider.setFixedHeight(16)
        return divider

    def _project_strip(self):
        """One tab per open project, with New beside the last tab; each tab closes its own project."""
        strip = QFrame()
        strip.setObjectName("projectStrip")
        row = QHBoxLayout(strip)
        row.setContentsMargins(4, 0, 4, 0)
        row.setSpacing(2)
        tabs = self.project_tabs = QTabBar()
        tabs.setObjectName("projectTabs")
        tabs.setAccessibleName(qt("qt.projects"))
        tabs.setDrawBase(False)
        tabs.setExpanding(False)
        tabs.setMovable(False)
        tabs.setUsesScrollButtons(True)
        tabs.setElideMode(Qt.TextElideMode.ElideMiddle)
        tabs.addTab("")
        tabs.currentChanged.connect(self._project_tab_changed)
        tabs.tabCloseRequested.connect(self._project_tab_close)  # Also reached by the × of each tab.
        row.addWidget(tabs)
        self.new_tab_button = QToolButton()
        self.new_tab_button.setObjectName("newProjectTab")
        self.new_tab_button.setIcon(theme.icon("plus", theme.T["text2"], 16))
        self.new_tab_button.setToolTip(qt("qt.new_project_hint"))
        self.new_tab_button.setAccessibleName(tr("command.new_project"))
        self.new_tab_button.setAutoRaise(True)
        self.new_tab_button.clicked.connect(self.new_project)
        row.addWidget(self.new_tab_button)
        row.addStretch(1)
        return strip

    def _theme_changed(self):
        """Colours that are not in the style sheet (navigator headings) are redrawn in the new theme."""
        for mode in theme.MODES:
            self.actions[f"theme_{mode}"].setChecked(theme.STATE["mode"] == mode)
        self.refresh()
        if self.formula_editor is not None:
            self._highlight_formula_references()
        self._sync_formula_dependencies()

    # == small helpers ============================================================================
    def error(self, error):
        QMessageBox.warning(self, "Trama", str(error))

    def status(self, text):
        self.message.setVisible(bool(text))
        self.message.setText(str(text))
        self.message.setProperty("fresh", bool(text))
        self.message.style().unpolish(self.message)
        self.message.style().polish(self.message)
        self._message_timer.start(6000)  # A message fades back to "Ready" after six seconds.

    def _message_expired(self):
        if self.job is not None:  # A calculation is still running: its message stays until it ends.
            self._message_timer.start(6000)
            return
        self.message.setText(qt("qt.ready"))
        self.message.setProperty("fresh", False)
        self.message.setVisible(self.selected is None or self.selected[0] not in {"data", "result"})
        self.message.style().unpolish(self.message)
        self.message.style().polish(self.message)

    def busy(self, *, warn=True):
        if self.job is not None and warn:
            self.status(qt("qt.wait"))
        return self.job is not None

    def focus_sheet_search(self):
        if self.gallery is not None:
            self.gallery.focus_search()
            return
        if not self.actions["navigator"].isChecked():
            self.toggle_navigator()
        self.sheet_search.setFocus()
        self.sheet_search.selectAll()

    def open_cell_search(self, *, replace=False):
        """Edit → Find in Cells… / Replace in Cells…: one panel, reused, on the active sheet."""
        from .cell_search import CellSearchPanel

        if self.cell_search is None:
            self.cell_search = CellSearchPanel(self)
        self.cell_search.present(replace=replace)

    def open_duplicate_rows(self):
        """Edit → Find duplicate rows…: one reusable read-only panel per window."""
        if self.busy():
            return
        from .duplicate_rows import DuplicateRowsPanel

        if self.duplicate_rows is None:
            self.duplicate_rows = DuplicateRowsPanel(self)
        self.duplicate_rows.present()

    def open_special_cells(self):
        """Edit → Go to special cells…: one reusable read-only panel per window."""
        if self.busy():
            return
        from .special_cells import SpecialCellsPanel

        if self.special_cells is None:
            self.special_cells = SpecialCellsPanel(self)
        self.special_cells.present()

    def open_project_search(self):
        """Edit → Find in Project…: one reusable read-only panel on the active project tab."""
        from .project_search import ProjectSearchPanel

        if self.project_search is None:
            self.project_search = ProjectSearchPanel(self)
        self.project_search.present()

    def replace_in_cells(self, target, plan):
        """Apply a Replace All preview: one Undo step and one recalculation. True when the cells changed."""
        from .cell_search import search_target

        current = search_target(self)
        if current is None or current.identity != target.identity or current.project is not target.project:
            self.error(qt("qt.find_stale"))
            return False
        title = target.selected[1]
        before = self.project.revision
        self._apply_edit(title, lambda: self.project.replace_cells(title, plan))
        if self.project.revision == before:
            return False
        self.status(qt("qt.replaced", count=len(plan.changes)))
        return True

    def filter_sheets(self, text):
        self.sessions.active.sheet_filter = text
        needle = text.strip().casefold()
        with QSignalBlocker(self.navigator):
            self.search_results.takeChildren()
            if needle:
                for title, ref, icon in self.navigator_entries:
                    if needle in title.casefold():
                        self._entry(self.search_results, title, ref, icon)
            self.search_results.setExpanded(True)
            for index in range(self.navigator.topLevelItemCount()):
                item = self.navigator.topLevelItem(index)
                item.setHidden(bool(needle) and item is not self.search_results)

    def focus_search(self):
        if self.search_dialog is None:
            from .command_search import CommandSearchDialog
            self.search_dialog = CommandSearchDialog(self)
        self.search_dialog.open_search()

    def _sheet_call(self, name, **options):
        if self.sheet is not None:
            getattr(self.sheet, name)(**options)

    def _select_grid_cells(self, command):
        view = self.result_tabs.currentWidget() if self.result_tabs is not None else self.sheet
        if isinstance(view, (WorksheetView, FrameView)):
            select_grid_cells(view, command)

    def _clear_selected_cells(self):
        if self.selected and self.selected[0] == "info" and self.info_editor is not None:
            self.info_editor.clear_selected_constants()
        else:
            self._sheet_call("clear")

    def _workspace_clipboard(self, operation):
        if self.selected and self.selected[0] == "info" and self.info_editor is not None:
            self.info_editor.clipboard_action(operation)
        elif self.selected and self.selected[0] == "graph":
            self.drawing.clipboard_action(operation)
        elif operation == "paste_transpose":
            self._sheet_call("paste", transpose=True)
        elif operation == "copy" and self.result_tabs is not None:
            self.result_tabs.currentWidget().copy()
        else:
            self._sheet_call(operation)

    def toggle_combined_navigator(self):
        self.sessions.active.combined_navigator = self.actions["combined_navigator"].isChecked()
        self.refresh()

    def toggle_navigator(self):
        self.actions["navigator"].trigger()

    def _sync_workspace_bars(self):
        """The window remembers all three choices while the project chooser hides the workspace."""
        workspace = self.selected is not None or self.sessions.active.empty_section is not None
        main, nav, bottom = (self.actions[key] for key in ("main_toolbar", "navigator", "bottom_toolbar"))
        for action in (main, nav, bottom):
            action.setEnabled(workspace)
        self.toolbar.setVisible(workspace and main.isChecked())
        # Progress and Cancel live on the bottom bar, including when a job opens another project.
        self.statusBar().setVisible(self.job is not None or (workspace and bottom.isChecked()))
        show_nav = workspace and nav.isChecked()
        if not show_nav and not self.nav_card.isHidden():
            self.navigator_width = self.body.sizes()[0] or self.navigator_width
            self.nav_card.hide()
        elif show_nav and self.nav_card.isHidden():
            self.nav_card.show()
            self.body.setSizes([self.navigator_width, max(0, self.body.width() - self.navigator_width)])

    def update_title(self):
        title = self.project.title
        if self.selected and self.selected[0] == "data":
            title = f"{self.selected[1]} — {title}"
        marker = "• " if self.project.dirty else ""
        application = "Trama beta" if RELEASE_CHANNEL == "beta" else "Trama"
        self.setWindowTitle(f"{marker}{title} — {application}")
        self._sync_tabs()

    def _sync_tabs(self):
        """The tab strip as the sessions are: one tab each, captions with the dirty marker, the active one current."""
        bar = getattr(self, "project_tabs", None)
        if bar is None:
            return
        bar.blockSignals(True)
        try:
            while bar.count() > len(self.sessions):
                bar.removeTab(bar.count() - 1)
            while bar.count() < len(self.sessions):
                bar.addTab("")
            for index in range(bar.count()):
                if bar.tabButton(index, QTabBar.ButtonPosition.RightSide) is None:
                    bar.setTabButton(index, QTabBar.ButtonPosition.RightSide, self._tab_close_button())
            for index, (caption, tip) in enumerate(self.sessions.labels()):
                if bar.tabText(index) != caption:
                    bar.setTabText(index, caption)
                bar.setTabToolTip(index, tip)
                bar.setTabData(index, self.sessions[index].key)
            bar.setCurrentIndex(self.sessions.index(self.sessions.active))
        finally:
            bar.blockSignals(False)

    def update_actions(self):
        kind = self.selected[0] if self.selected and self.gallery is None else None  # The gallery shows no sheet.
        context = "layout" if kind == "saved-layout" else kind
        self.command_menus["Change"].prioritize(context)
        self.toolbar.set_sheet_context(context)
        on_run = kind in RUN_KINDS
        data = kind == "data"
        locked = bool(kind and self.project.sheet_locked(self.selected))
        editable = data and not locked and not stored_legacy_view(self.project.tables[self.selected[1]])
        idle = self.job is None
        notes_enabled = kind is not None and idle and self.gallery is None
        self.actions["sheet_notes"].setEnabled(notes_enabled)
        self.new_note_menu.setEnabled(notes_enabled)
        for command in NEW_NOTE_COMMANDS:
            self.actions[command].setEnabled(notes_enabled)
        self._sync_sheet_highlights()
        for command in ("duplicate", "rename", "delete", "move_up", "move_down", "reorder", "freeze"):
            action = self.actions[f"sheet_{command}"]
            action.setEnabled(bool(kind and idle and self._worksheet_command_available(self.selected, command)))
            if command == "freeze":
                action.setText(qt("qt.sheet_unfreeze" if locked else "qt.sheet_freeze"))
        if self.formula_editor is not None:
            self.formula_editor.apply_button.setEnabled(idle)
        self.gallery_button.setVisible(self.gallery is None)
        self._sync_view_mode()
        self.sheet_picker.setEnabled(idle and self.sheet_picker.count() > 0)
        self.sheet_menu.setEnabled(idle and kind is not None and self.sheet_picker.count() > 0)
        self._sync_section_commands()
        self.status_results.setVisible(kind == "result" and self.result_tabs is not None and self.gallery is None)
        self._sync_result_table_commands()
        self.cell_label.setVisible(kind == "data" and self.gallery is None and idle)
        self.message.setVisible(bool(self.message.property("fresh")) or kind not in {"data", "result"})
        figure_view = getattr(self.page, "figure_view", None)
        self.zoom_bar.setVisible(idle and self.gallery is None and (kind in {"data", "result"} or figure_view is not None))
        self.zoom_bar.setEnabled(idle)
        for key, step in (("previous", -1), ("next", 1)):
            self.actions[key + "_sheet"].setEnabled(idle and self._sheet_neighbour(step) is not None)
            self.actions[key + "_in_section"].setEnabled(idle and self._sheet_neighbour(step, within=True) is not None)
        self.actions["back_sheet"].setEnabled(idle and self._sheet_history_target(-1) is not None)
        self.actions["forward_sheet"].setEnabled(idle and self._sheet_history_target(1) is not None)
        for key in ("focus_next_pane", "focus_previous_pane"):
            self.actions[key].setEnabled(self.selected is not None or self.gallery is not None)
        self.actions["combined_navigator"].setChecked(self.sessions.active.combined_navigator)
        info = self.info_editor if kind == "info" else None
        self.actions["cut"].setEnabled(idle and (editable or bool(
            info and info.notes_active and info.notes.textCursor().hasSelection())))
        self.actions["clear_cells"].setEnabled(idle and (editable or bool(
            info and not info.notes_active and info.table.selectedRanges())))
        for key in ("paste_special", "paste_transpose", "insert_row",
                    "insert_column", "create_numeric_series", "delete_rows", "delete_columns",
                    "exclude", "formula", "category_order"):
            self.actions[key].setEnabled(editable and idle)
        if info and not info.notes_active and idle:
            selection = info.constant_selection()
            self.actions["cut"].setEnabled(not locked and info.can_cut_constants())
            self.actions["paste_transpose"].setEnabled(selection is not None)
            self.actions["insert_row"].setEnabled(info.can_insert_above())
            self.actions["delete_rows"].setEnabled(selection is not None and selection.top < len(info.sheet.fields))
        worksheet = self.sheet.model() if editable and idle and self.sheet is not None else None
        for key in ("insert_cells", "delete_cells"):
            self.actions[key].setEnabled(bool(worksheet is not None and worksheet.grows_rows()))
        self._update_freeze_formula_action()
        self.actions["format_data_table"].setEnabled(worksheet is not None)
        has_rows = worksheet is not None and any(band == "Row titles" for _, _, band, _ in worksheet.bands)
        self.actions["row_titles"].setEnabled(has_rows)
        self.actions["row_titles"].setChecked(has_rows and worksheet.dataset.worksheet_titles.show_rows)
        self.actions["edit_column_titles"].setEnabled(worksheet is not None and bool(worksheet.title_columns))
        self.actions["edit_subcolumn_titles"].setEnabled(worksheet is not None and bool(worksheet.replicate_columns))
        self._update_row_actions(data, editable, idle)
        self.actions["variable_properties"].setEnabled(
            editable and idle and self.project.tables[self.selected[1]].table_format == "multivariable")
        has_table = (data and self.sheet is not None) or (kind == "result" and self.result_tabs is not None)
        self.cell_selection_menu.menuAction().setEnabled(has_table)
        self.zoom_menu.setEnabled(idle and (has_table or (figure_view is not None and kind is not None)))
        self.actions["sheet_zoom_in"].setText(qt("qt.larger_font" if has_table else "qt.status_zoom_in"))
        self.actions["sheet_zoom_out"].setText(qt("qt.smaller_font" if has_table else "qt.status_zoom_out"))
        self._show_status_zoom(figure_view.percent if figure_view is not None else self.table_zoom)
        for key in SELECTION_COMMANDS:
            self.actions[key].setEnabled(has_table)
        self.frozen_panes.update(has_table)
        self.row_filter.update()
        self.actions["column_width"].setEnabled(has_table and idle)
        for key in ("cell_background", "clear_cell_background", "number_format", "decimal_format"):
            self.actions[key].setEnabled(has_table and idle and not locked)
        self.actions["conditional_formatting"].setEnabled(
            (editable and self.sheet is not None and idle) or self.result_cf.can_open()
        )
        self.actions["formula_dependencies"].setEnabled(data and idle and self.sheet is not None)
        self.text_format.update()
        graph_clipboard = kind == "graph" and self.drawing.problem() is None
        from .cell_search import search_target
        from .duplicate_rows import can_find_duplicates
        from .special_cells import can_go_to_special_cells

        searchable = search_target(self) if has_table else None
        self.actions["find_cells"].setEnabled(searchable is not None)
        self.actions["find_duplicates"].setEnabled(idle and can_find_duplicates(self))
        self.actions["go_to_special_cells"].setEnabled(idle and can_go_to_special_cells(self))
        self.actions["replace_cells"].setEnabled(searchable is not None)  # Results open the panel in search mode.
        self.actions["find_project"].setEnabled(idle)
        if self.cell_search is not None and self.cell_search.isVisible():
            self.cell_search.refresh_target()
        if self.duplicate_rows is not None and self.duplicate_rows.isVisible():
            self.duplicate_rows.sync_context()
        if self.special_cells is not None and self.special_cells.isVisible():
            self.special_cells.sync_context()
        self.actions["copy"].setEnabled(has_table or graph_clipboard or kind == "info")
        self.actions["paste"].setEnabled(((editable or kind == "info") and idle) or graph_clipboard)
        for key in ("duplicate_family", "save_family", "family_data", "family_info", "family_results",
                    "family_graphs", "family_gallery"):
            self.actions[key].setEnabled(kind is not None and idle)
        self.actions["info_properties"].setEnabled(kind == "info" and idle)
        edit_notes = kind == "info" and idle and self.info_editor is not None and not self.info_editor.notes.isReadOnly()
        self.actions["note_font"].setEnabled(edit_notes)
        self.actions["note_layout"].setEnabled(edit_notes)
        changeable = kind in {"result", "graph"} and not locked and not _saved_recipe(self.project.runs[self.selected[1]])
        edit_qq = kind == "graph" and not locked and _linked_qq(self.project.runs[self.selected[1]])
        self.actions["change"].setEnabled((changeable or edit_qq) and idle)
        type_problem = self.project.graph_type_problem(self.project.runs[self.selected[1]]) if kind == "graph" else None
        change_type = self.actions["change_graph_type"]
        change_type.setEnabled(kind == "graph" and idle and type_problem is None)
        change_type.setToolTip(type_problem or change_type.text())
        graph = kind == "graph" and self.project.graph_format_problem(self.project.runs[self.selected[1]]) is None
        self.actions["format_graph"].setEnabled(graph and idle)
        axis_graph = self.project.runs[self.selected[1]] if graph and idle else None
        self.actions["format_confidence_overlays"].setEnabled(
            changeable and axis_graph is not None and _confidence_overlay_field(axis_graph) is not None)
        has_axes = axis_graph is not None and axis_graph.result.figure.axes[0].axison
        self.actions["format_axis_x"].setEnabled(has_axes)
        self.actions["format_axis_y"].setEnabled(has_axes)
        self.actions["format_axis_right"].setEnabled(
            has_axes and axis_graph.method in {XY_METHOD, GROUPED_GRAPH}
            and right_y_axes(axis_graph.result.figure.axes[0]) is not None)
        legends = visible_legends(axis_graph.result.figure) if axis_graph is not None else ()
        self.actions["format_legend"].setEnabled(bool(legends))
        self.actions["format_grouped_bar"].setEnabled(
            axis_graph is not None and axis_graph.method == GROUPED_GRAPH
            and bool(grouped_bars(axis_graph.result.figure))
        )
        self.actions["reverse_legend"].setEnabled(any(len(legend.get_texts()) > 1 for legend in legends))
        groups = ()
        grouped = None
        if axis_graph is not None and axis_graph.method == XY_METHOD:
            figure = axis_graph.result.figure
            groups = xy_layer_groups(figure, graph_series(figure.axes[0]))
        elif axis_graph is not None and axis_graph.method == GROUPED_GRAPH:
            grouped = grouped_graph_metadata(axis_graph.result.figure.axes[0])
        can_order_series = (any(len(group) > 1 for _, group in groups)
                            and sum(len(group) for _, group in groups) <= MAX_ORDERED_SERIES)
        can_order_series |= bool(grouped and len(grouped["series_order"]) > 1)
        self.actions["series_drawing_order"].setEnabled(can_order_series)
        self.actions["reverse_series_drawing_order"].setEnabled(can_order_series)
        bubble_figure = axis_graph.result.figure if axis_graph is not None else None
        self.actions["bubble_style"].setEnabled(bool(describe_bubble_artists(bubble_figure)))
        self.actions["graph_style_presets"].setEnabled(graph and idle)
        from .gallery_catalog import graph_runs
        self.actions["batch_figure_styles"].setEnabled(idle and bool(graph_runs(self.project)))
        self.actions["inspector"].setEnabled(graph and idle)
        explorer = getattr(self.page, "xy_explorer", None)
        self.actions["inspect_xy_points"].setEnabled(graph and idle and explorer is not None)
        self.actions["inspect_xy_points"].setChecked(explorer is not None and not explorer.isHidden())
        region = getattr(self.page, "xy_region_selector", None)
        region_action = self.actions["select_xy_region"]
        region_ready = graph and idle and region is not None
        region_action.setEnabled(region_ready)
        region_action.setChecked(region_ready and region.active)
        region_reason = getattr(self.page, "xy_region_unavailable", None)
        if not region_reason and graph and region is None:
            region_reason = qt("qt.xy_region_unavailable_chart")
        region_action.setToolTip(region_reason if region_reason else qt("qt.xy_region_tip"))
        region_action.setStatusTip(region_reason if region_reason else qt("qt.xy_region_tip"))
        source_dock = getattr(self.page, "xy_source_dock", None)
        source_action = self.actions["xy_source_sheet"]
        source_ready = kind == "graph" and idle and source_dock is not None and source_dock.can_open
        source_action.setEnabled(source_ready)
        source_action.setChecked(source_ready and source_dock.is_open)
        source_action.setToolTip(
            source_dock.unavailable_reason if source_dock is not None and source_dock.unavailable_reason
            else qt("qt.xy_source_action")
        )
        branch_ctrl = getattr(self.page, "dendrogram_branch", None)
        self.actions["explore_dendrogram_branch"].setEnabled(graph and idle and branch_ctrl is not None)
        if branch_ctrl is not None and not branch_ctrl.panel.isHidden():
            branch_ctrl.panel.refresh_source_status()
        inset_figure = axis_graph.result.figure if axis_graph is not None else None
        self.actions["plot_insets"].setEnabled(
            graph and idle and axis_graph is not None and axis_graph.method not in LEGACY_GRAPH_METHODS
            and inset_figure is not None and bool(inset_figure.axes)
            and (insets_problem(inset_figure.axes[0]) is None or bool((axis_graph.style or {}).get(PLOT_INSETS)))
        )
        self.actions["worksheet_preview"].setEnabled(data and idle)
        if data and self.page is not None and self.page.worksheet_preview is not None:
            self.page.worksheet_preview.set_busy()
        self.actions["annotations"].setEnabled(graph and idle and self.project.runs[self.selected[1]].method
                                               not in LEGACY_GRAPH_METHODS)
        self.actions["shapes"].setEnabled(self.actions["annotations"].isEnabled())
        self.actions["linked_table"].setEnabled(idle and (self.actions["annotations"].isEnabled() or kind == "layout"))
        self.actions["arrange_shapes"].setEnabled(idle and self.drawing.can_arrange())
        for key in ("pairwise", "compact_letters"):
            self.actions[key].setEnabled(graph and idle)
        if self.inspector is not None:
            self.inspector.setEnabled(idle)
        self.actions["new_layout"].setEnabled(idle)
        layout_editable = idle and kind == "layout" and not locked
        self.actions["edit_layout"].setEnabled(layout_editable)
        layout = self.project.layouts[self.selected[1]] if layout_editable else None
        unlocked = set(range(len(layout.panels))) - set(layout.arrangement.locked) if layout else set()
        can_place = bool(unlocked and unlocked.intersection(layout.empty_panels))
        can_drag = bool(unlocked and self.project.layout_candidates())
        if idle and kind == "saved-layout" and not locked:
            recovered = self.project.runs[self.selected[1]]
            positioned = recovered.options.get(ZIP_LAYOUT, {})
            candidates = recovered.result is not None and positioned and self.project.imported_layout_candidates()
            can_place = bool(candidates and editable_positioned_slots(positioned, occupied=False))
            can_drag = can_place or bool(candidates and editable_positioned_slots(positioned, occupied=True))
        self.actions["place_layout_graph"].setEnabled(can_place)
        self.navigator.setDragEnabled(can_drag)
        self.update_layout_arrangement_actions()
        self.actions["recalculate"].setEnabled((on_run and not locked or kind == "layout") and idle)
        self.actions["use_result"].setEnabled(kind == "result" and idle)
        run = self.project.runs[self.selected[1]] if kind in {"result", "graph"} else None
        result = run.result if run is not None else None
        self.actions["analysis_graph"].setEnabled(idle and kind == "result" and result is not None
                                                   and result.figure is not None and not self.project.sheet_state(("graph", self.selected[1])).get("hidden"))
        self.actions["analysis_tables"].setEnabled(idle and kind == "graph" and (
            (run_view(run.method) == "result" or XML_GENERATED_XY in run.options)
            and not self.project.sheet_state(("result", self.selected[1])).get("hidden")))
        plot = idle and self.gallery is None and self.plot_tools is not None
        layout_plot = plot and kind in {"layout", "saved-layout"}
        self.actions["fit_graph"].setEnabled(plot and kind == "graph")
        fit_page = self.actions["fit_layout_page"]
        fit_page.setEnabled(layout_plot or (plot and kind == "graph"))
        fit_page.setCheckable(layout_plot and self.plot_tools.fit_action.isCheckable())
        fit_page.setChecked(layout_plot and self.plot_tools.fit_action.isChecked())
        has_layout_view = layout_plot and hasattr(self.page, "layout_view")
        self.actions["layout_rulers"].setEnabled(has_layout_view)
        self.actions["layout_page_grid"].setEnabled(has_layout_view)
        self.actions["layout_snap_grid"].setEnabled(has_layout_view)
        self.actions["layout_snap_objects"].setEnabled(has_layout_view)
        objects_dock = getattr(self.page, "layout_objects_dock", None)
        objects_ready = idle and self.gallery is None and kind in {"layout", "saved-layout"} and objects_dock is not None
        self.actions["layout_objects"].setEnabled(objects_ready)
        self.actions["layout_objects"].setChecked(objects_ready and objects_dock.is_open)
        self.actions["plot_margins"].setEnabled(plot and not locked)
        chained = kind in {"result", "graph"} and self.project.runs[self.selected[1]].source is not None
        self.actions["analyze_result"].setEnabled(kind == "result" and idle)
        self.actions["kmeans_assignment_plot"].setEnabled(
            idle and kind == "result" and result is not None and not run.calculation_error
            and partition_source_table(result) is not None)
        self.actions["source_analysis"].setEnabled(chained)
        self.actions["change_input"].setEnabled(changeable and idle and (kind == "result" or chained))
        self.actions["repeat_analysis"].setEnabled(changeable and idle and self.project.runs[self.selected[1]].slot >= 0)
        has_data = bool(self.project.tables)
        for key in ("analyze", "select_transform", "xy_transform", "pivot_table", "new_graph", "parallel_coordinates", "waterfall_plot", "dumbbell_plot", "ternary_plot", "ridgeline_plot", "alluvial_plot", "set_intersections", "calendar_heatmap", "marginal_scatter", "replicate_traces", "descriptive", "missing_patterns", "ttest", "anova", "correlation", "linear", "nonlinear",
                    "multinomial", "firth_logit", "quantile_regression", "pls_regression", "ridge_regression", "ridge_logit", "elastic_net", "enet_logit", "huber_regression", "theil_sen", "hurdle_count", "survival", "contingency", "correlation_matrix",
                    "factor_analysis", "canonical_correlation", "distance_correlation", "permanova", "pcoa", "kmedoids", "permanova_factorial", "lda", "qda", "rda", "sign_test", "mann_kendall", "control_chart", "gage_rr", "process_capability", "manova",
                    "monte_carlo",
                    "transpose_xy"):
            self.actions[key].setEnabled(has_data and idle)
        for key in ("power", "paired_power", "simulate", "plot_function", "paste_table", "load_example",
                    "new_table", "new_info"):
            self.actions[key].setEnabled(idle)
        for redo, key in ((False, "undo"), (True, "redo")):
            rename = False
            if kind == "info" and self.info_editor is not None:
                available = self.info_editor.history_available(redo)
            else:
                source = self._history_target(redo=redo)
                available = source is not None and self.gallery is None
                if available and source[0] == "project":
                    rename = isinstance(self.project.history.next_change(redo=redo), RunSheetRename)
            action = self.actions[key]
            action.setEnabled(idle and available)
            action.setText(qt("qt.redo_sheet_rename" if redo else "qt.undo_sheet_rename") if rename
                           else tr("command.redo" if redo else "command.undo"))
        for key in ("open", "import", "new_project", "save", "save_as", "close_project", "import_excel"):
            self.actions[key].setEnabled(idle)
        self.actions["save_copy"].setEnabled(idle and bool(self.project.tables or self.project.info_sheets
                                                         or self.project.layouts))
        self.actions["close_all_projects"].setEnabled(idle and (len(self.sessions) > 1 or not self.project.is_empty()))
        linked = editable and self.project.tables[self.selected[1]].source_link is not None
        self.actions["refresh_source"].setEnabled(linked and idle)
        self.actions["source_link"].setEnabled(idle and editable and (
            linked or self.project.tables[self.selected[1]].table_format == "multivariable"))
        has_links = any(dataset.source_link is not None for dataset in self.project.tables.values())
        self.actions["source_links"].setEnabled(idle and has_links)
        self.actions["export_excel"].setEnabled(idle and bool(self.project.tables or self.project.runs))
        for key in ("next_project", "previous_project"):  # Switching waits for the calculation (Cancel stays on).
            self.actions[key].setEnabled(idle and len(self.sessions) > 1)
        self.actions["new_project"].setEnabled(idle and not self.sessions.full())
        self.actions["recover"].setEnabled(idle and self.recovery is not None)
        self.actions["recovery_settings"].setEnabled(self.recovery is not None)
        sync_template_actions(self)
        self.project_tabs.setEnabled(idle)
        self.new_tab_button.setEnabled(idle and not self.sessions.full())
        self.actions["export"].setEnabled(kind is not None)
        self.actions["export_options"].setEnabled(kind in {"graph", "layout", "saved-layout"})
        for key in ("print", "print_preview"):
            self.actions[key].setEnabled(kind is not None and idle)
        for key in ("send_word", "send_powerpoint"):
            self.actions[key].setEnabled(office.ON_WINDOWS and kind in FIGURE_KINDS and idle)
        self.actions["export_pdf"].setEnabled(idle and (bool(self.project.layouts) or any(
            run.result is not None and run.result.figure is not None for run in self.project.runs)))
        self.actions["export_batch"].setEnabled(self.actions["export_pdf"].isEnabled())
        self.actions["export_report"].setEnabled(idle and bool(self.project.runs or self.project.layouts))
        self.drawing.sync()
        self.table_move.sync()
        self.insets.sync()

    # == navigator ================================================================================
    def _navigator_folders(self):
        iterator = QTreeWidgetItemIterator(self.navigator, QTreeWidgetItemIterator.IteratorFlag.HasChildren)
        while (item := iterator.value()) is not None:
            yield item
            iterator += 1

    def _folder_key(self, item):
        path = []
        while item is not None:
            ref = item.data(0, Qt.ItemDataRole.UserRole)
            path.append(self._sheet_identity(tuple(ref)) if ref else item.text(0))
            item = item.parent()
        return tuple(reversed(path))

    def _remember_folder(self, item, expanded):
        if item is not self.search_results:
            collapsed = self.sessions.active.collapsed_folders
            key = self._folder_key(item)
            if expanded:
                collapsed.discard(key)
            else:
                collapsed.add(key)

    def expand_navigator(self, expanded):
        collapsed = self.sessions.active.collapsed_folders
        with QSignalBlocker(self.navigator):
            if expanded:
                collapsed.clear()
                self.navigator.expandAll()
            else:
                for item in self._navigator_folders():
                    self._remember_folder(item, False)
                self.navigator.collapseAll()

    def _section(self, title):
        item = QTreeWidgetItem([title])
        item.setFlags(Qt.ItemFlag.ItemIsEnabled)
        icon = {tr("nav.family"): "link", tr("nav.search_results"): "search"}.get(title, "open")
        item.setIcon(0, theme.classic_icon(icon))
        item.setBackground(0, theme.color("header"))
        item.setForeground(0, theme.color("text2"))
        font = item.font(0)
        font.setBold(True)
        item.setFont(0, font)
        self.navigator.addTopLevelItem(item)
        return item

    def _entry(self, section, text, ref, icon):
        item = QTreeWidgetItem([text])
        item.setData(0, Qt.ItemDataRole.UserRole, ref)
        item.setIcon(0, theme.classic_icon(icon, {"data": "kind_data", "result": "kind_result", "graph": "kind_graph"}.get(ref[0])))
        markers = [text]
        state = self.project.sheet_state(ref)
        if color := state.get("highlight"):
            item.setData(0, GraphNavigator.HighlightRole, color)
            markers.append(qt(f"qt.sheet_highlight_{color}"))
        if self.project.sheet_locked(ref):
            font = item.font(0)
            font.setItalic(True)
            item.setFont(0, font)
            markers.append(qt("qt.sheet_frozen_notice"))
        item.setToolTip(0, "\n".join(markers))
        section.addChild(item)
        current = self.navigator.currentItem()
        if ref == self.selected and (current is None or current.data(0, Qt.ItemDataRole.UserRole) != ref):
            self.navigator.setCurrentItem(item)
        return item

    def _new_sheet_entry(self, parent, label, action):
        item = QTreeWidgetItem(parent, [tr(f"nav.{label}")])
        item.setIcon(0, theme.classic_icon("plus"))
        font = item.font(0)
        font.setItalic(True)
        item.setFont(0, font)
        item.setData(0, Qt.ItemDataRole.UserRole + 1, action)

    def _family_entries(self, parent, entries):
        from analisi.family_workflow import FamilyError, plan_family
        from .family import family_ref

        # Use the same membership for the palette and the tree, before applying search.
        self._family_sheets = []
        self._family_shared_panels = 0
        self._family_colors = set()
        project = self.project
        ref = family_ref(project, self._section_origin())
        if ref is None:
            return
        try:
            plan = plan_family(project.tables, project.layouts, project.info_sheets.values(), ref)
        except FamilyError:
            return
        self._family_shared_panels = plan.shared_panels
        owners, results = {}, {}
        for title, ref, icon in entries:
            kind, key = ref
            if kind == "data":
                belongs = key in plan.tables
            elif kind == "info":
                belongs = key in plan.infos or key in plan.global_infos
            elif kind == "layout":
                belongs = key in plan.layouts
            else:
                belongs = project.runs[key].reference in plan.members
            if belongs:
                self._family_sheets.append(ref)
                self._family_colors.add(project.sheet_state(ref).get("highlight"))
                if kind in {"graph", "result", "saved-layout"}:
                    run = project.runs[key]
                    owner = owners.get(run.title, parent)
                    if run.source is not None:
                        owner = results.get(run.source.analysis_id, owner)
                else:
                    owner = owners.get(project.info_sheets[key].table if kind == "info" else plan.start_table, parent)
                item = self._entry(owner if kind != "data" else parent, title, ref, icon)
                if kind == "data":
                    owners[key] = item
                elif kind == "result":
                    results[run.uid] = item

    def refresh(self):
        """Rebuild the navigator and the window state after any change of the project."""
        project = self.project
        self.navigator.blockSignals(True)
        self.navigator.setCurrentItem(None)
        self.navigator.clearSelection()
        self.navigator.clear()
        family = self._section(tr("nav.family"))
        self.search_results = self._section(tr("nav.search_results"))
        combined = self._section(tr("nav.data_results")) if self.sessions.active.combined_navigator else None
        tables = self._section(tr("nav.data_tables"))
        info = self._section(tr("nav.info"))
        report = self._section(tr("nav.results"))
        graph = self._section(tr("nav.graphs"))
        layout = self._section(tr("nav.layouts"))
        results = [(index, run) for index, run in enumerate(project.runs)
                   if run_view(run.method) == "result" and
                   (run.result is None or run.result.tables or preferred_view(run, run.result) == "result")]
        graphs = [(index, run) for index, run in enumerate(project.runs)
                  if run_view(run.method) == "graph" or (run.method not in ANALYSIS_GRAPH_OPTIONS and run.method in GRAPH_METHODS)
                  or (run.result is None and run.method == power_plan.METHOD and run.options.get(power_plan.SHOW_CURVE))
                  or (run.result is None and run.method == mcnemar_power.METHOD and run.options.get(mcnemar_power.GRAPH))
                  or (run.result is None and run.method == TOLERANCE and run.options.get(TOLERANCE_GRAPH))
                  or (run.result is None and paired_plot_options(run.method, run.options))
                  or (run.result is None and rank_plot_options(run.method, run.options))
                  or (run.result is None and run.method in ANALYSIS_GRAPH_OPTIONS
                      and run.options.get(*ANALYSIS_GRAPH_OPTIONS[run.method]))
                  or (run.result is None and run.method == cox_outputs.METHOD and not cox_exact.is_exact(run.options)
                      and run.options.get(cox_intervals.FORMAT) != cox_intervals.INTERVALS
                      and any(run.options.get(name) for name in cox_outputs.OUTPUT_FIELDS))
                  or (run.result is not None and run.result.figure is not None
                      and run_view(run.method) == "result")]
        layouts = [(index, run) for index, run in enumerate(project.runs) if run_view(run.method) == "saved-layout"]
        entries = [
            (tables, [(title, ("data", title), "data") for title in project.tables]),
            (info, [(sheet.title, ("info", uid), "info") for uid, sheet in project.info_sheets.items()]),
            (report, [(run.name + (" ⚠" if run.calculation_error else ""), ("result", index), "result")
                      for index, run in self._chain_order(results)]),
            (graph, [(run.name + (" ⚠" if run.calculation_error else ""), ("graph", index), "graph")
                     for index, run in graphs]),
            (layout, [(item.name, ("layout", index), "layout") for index, item in enumerate(project.layouts)]
             + [(run.name, ("saved-layout", index), "layout") for index, run in layouts]),
        ]
        entries = [(section, project.ordered_sheets([
            (project.sheet_title(ref) + (" ⚠" if caption.endswith(" ⚠") else ""), ref, icon)
            for caption, ref, icon in group if not project.sheet_state(ref).get("hidden")
        ])) for section, group in entries]
        self.navigator_entries = [entry for _, group in entries for entry in group]
        self.sheet_refs = {self._sheet_identity(ref): ref for _, ref, _ in self.navigator_entries}
        self._family_entries(family, self.navigator_entries)
        if combined is not None:
            owners = {title: self._entry(combined, title, ref, icon) for title, ref, icon in entries[0][1]}
            linked = {}
            for title, ref, icon in entries[2][1]:
                run = project.runs[ref[1]]
                owner = owners.get(run.title, combined)
                if run.source is not None:
                    owner = linked.get(run.source.analysis_id, owner)
                linked[run.uid] = self._entry(owner, title, ref, icon)
            self._new_sheet_entry(combined, "new_data_table", "new_table")
            self._new_sheet_entry(combined, "new_analysis", "analyze")
        for parent, group in entries:
            for title, ref, icon in group:
                self._entry(parent, title, ref, icon)
        for parent, label, action in ((tables, "new_data_table", "new_table"), (info, "new_info_sheet", "new_info"),
                                      (report, "new_analysis", "analyze"), (graph, "new_graph", "new_graph"),
                                      (layout, "new_layout", "new_layout")):
            self._new_sheet_entry(parent, label, action)
        collapsed = self.sessions.active.collapsed_folders
        if collapsed:
            for item in self._navigator_folders():
                item.setExpanded(self._folder_key(item) not in collapsed)
        else:
            self.navigator.expandAll()
        self.navigator.blockSignals(False)
        with QSignalBlocker(self.sheet_search):
            self.sheet_search.setText(self.sessions.active.sheet_filter)
        self.filter_sheets(self.sheet_search.text())
        self._refresh_sheet_picker()
        self.update_title()
        if self.page is not None and self.page.worksheet_preview is not None:
            preview = self.page.worksheet_preview
            enabled = self.actions["worksheet_preview"].isChecked()
            if enabled != preview.enabled:
                preview.set_enabled(enabled)
            else:
                preview.refresh()
        if self.page is not None and getattr(self.page, "xy_source_dock", None) is not None:
            self.page.xy_source_dock.refresh_from_project()
        self.update_actions()
        if self.project_search is not None:
            self.project_search.project_mutated()
        if self.gallery is not None:
            self.gallery.sync()

    def _section_origin(self):
        session = self.sessions.active
        if session.empty_section and session.sheet_position >= 0:
            return self.sheet_refs.get(session.sheet_history[session.sheet_position])
        return self.selected

    def _active_section(self):
        if self.gallery is None:
            return sheet_section(self.selected[0]) if self.selected else self.sessions.active.empty_section
        return None

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Shortcut and watched in self.section_creation:
            section, create = self.section_creation[watched]
            if (not event.isAmbiguous() and event.key() == watched.shortcut() and self.selected
                    and self.gallery is None and self.project.tables
                    and not any(sheet_section(ref[0]) == section for ref in self.sheet_refs.values())):
                if create.isEnabled() and self.settle_graph_draft():
                    create.trigger()
                return True
        return super().eventFilter(watched, event)

    def _sync_section_commands(self):
        sections = {sheet_section(kind) for kind, _ in self.sheet_refs.values()}
        active_section = self._active_section()
        for section in SECTION_COMMANDS:
            action = self.actions[f"section_{section}"]
            accessible = section in sections or (action in self.section_creation and active_section is not None)
            action.setEnabled(self.job is None and accessible)
            action.setChecked(section == active_section)
        self._status_section_labels()

    def _status_section_labels(self):
        self.sheet_picker.setMinimumContentsLength(18 if self.width() >= 980 else 10)
        if hasattr(self, "zoom_slider"):
            self.zoom_slider.setFixedWidth(74 if self.width() >= 980 else 44)
        for button in self.section_buttons.values():
            wide = self.width() >= 980 and button.isChecked()
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon if wide else
                                      Qt.ToolButtonStyle.ToolButtonIconOnly)
        if hasattr(self, "family_button"):
            self.family_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon if self.width() >= 1180
                                                  else Qt.ToolButtonStyle.ToolButtonIconOnly)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "section_buttons"):
            self._status_section_labels()

    def _refresh_sheet_picker(self):
        section = self._active_section()
        selected = -1
        with QSignalBlocker(self.sheet_picker):
            self.sheet_picker.clear()
            for title, ref, icon in self.navigator_entries:
                if section is not None and sheet_section(ref[0]) != section:
                    continue
                if ref == self.selected:
                    selected = self.sheet_picker.count()
                self.sheet_picker.addItem(theme.classic_icon(icon), title, ref)
            self.sheet_picker.setCurrentIndex(selected)
            self.sheet_picker.set_context(self._picker_context() if selected >= 0 else None)
            tip = self.sheet_picker.currentText() or qt("qt.sheet_picker")
            if selected >= 0 and self.gallery is None:
                tip += "\n" + qt("qt.sheet_picker_help")
            self.sheet_picker.setToolTip(tip)
            self.sheet_picker.setAccessibleDescription(tip)

    def _picker_context(self):
        if self.gallery is None and self.selected and self._has_sheet(self.selected):
            return SheetNameTarget(self.sessions.active.key, self._sheet_identity(self.selected),
                                  self.project.sheet_title(self.selected))
        return None

    def _rename_picked_sheet(self, context, title):
        if context == self._picker_context() and self.actions["sheet_rename"].isEnabled():
            self._worksheet_command(self.selected, "rename", title)

    def _pick_sheet(self, index):
        if not 0 <= index < self.sheet_picker.count() or self.busy():
            return
        ref = tuple(self.sheet_picker.itemData(index))
        if ref != self.selected or self.gallery is not None:
            if not self.settle_graph_draft():
                self._refresh_sheet_picker()
                return
            self.open_sheet(ref)

    def populate_window_menu(self):
        """Show the current sheet of every project, including inactive tabs with unsaved edits."""
        menu = self.command_menus["Window"]
        for action in menu.actions():
            if action.objectName() == "projectMenuEntry":
                menu.removeAction(action)
                action.deleteLater()
        if not menu.actions()[-1].isSeparator():
            menu.addSeparator()
        available = self.screen().availableGeometry().width()
        metrics = menu.fontMetrics()
        pairs = zip(self.sessions, self.sessions.labels(), strict=True)
        for index, (session, (caption, tip)) in enumerate(pairs, 1):
            ref = session.selected
            if ref and self._has_sheet(ref, session.project):
                sheet = session.project.sheet_title(ref)
                caption += " · " + sheet
                tip += "\n" + sheet
            caption = " ".join(caption.split())
            label = metrics.elidedText(caption, Qt.TextElideMode.ElideMiddle, min(580, max(100, available - 130)))
            entry = menu.addAction(f"&{index} " + label.replace("&", "&&"))
            entry.setObjectName("projectMenuEntry")
            entry.setData(session.key)
            entry.setToolTip(tip)
            entry.setCheckable(True)
            entry.setChecked(session is self.sessions.active)
            entry.setEnabled(self.job is None)
            entry.triggered.connect(lambda checked=False, key=session.key: self._choose_menu_project(key))

    def _choose_menu_project(self, key):
        session = next((item for item in self.sessions if item.key == key), None)
        if session is not None and self.job is None:
            self.switch_project(session)
        # A draft can cancel the switch. Never leave a tick next to an inactive project.
        for entry in self.command_menus["Window"].actions():
            if entry.objectName() == "projectMenuEntry":
                entry.setChecked(entry.data() == self.sessions.active.key)

    def populate_sheet_menu(self):
        """Use the same visible, ordered section as the bottom picker."""
        menu = self.sheet_menu
        menu.clear()
        menu.addAction(self.actions["previous_in_section"])
        menu.addAction(self.actions["next_in_section"])
        menu.addSeparator()
        session_key = self.sessions.active.key
        for index in range(self.sheet_picker.count()):
            ref = tuple(self.sheet_picker.itemData(index))
            entry = menu.addAction(self.sheet_picker.itemText(index).replace("&", "&&"))
            entry.setCheckable(True)
            entry.setChecked(ref == self.selected)
            identity = self._sheet_identity(ref)
            entry.triggered.connect(lambda checked=False, uid=identity: self._choose_menu_sheet(session_key, uid))

    def _choose_menu_sheet(self, session_key, identity):
        if self.sessions.active.key != session_key or self.gallery is not None:
            return
        ref = self.sheet_refs.get(identity)
        if ref is not None and sheet_section(ref[0]) == self._active_section():
            self._pick_sheet(self.sheet_picker.findData(ref))

    def open_section(self, kind):
        # The checked action represents the displayed sheet, including when a draft blocks navigation.
        self._sync_section_commands()
        if self.busy() or not self.settle_graph_draft():
            return
        ref = self.selected
        if ref and sheet_section(ref[0]) == kind and self.gallery is None:
            return
        group = [item for item in self.sheet_refs.values() if sheet_section(item[0]) == kind]
        if not group:
            if (self.actions[f"section_{kind}"] in self.section_creation and self._active_section() is not None
                    and self.sessions.active.empty_section != kind
                    and self.prepare_project_change(lambda: self.open_section(kind))):
                self._show_unselected(kind)
            return
        remembered = self.sheet_refs.get(self.sessions.active.section_sheets.get(kind))
        target = remembered if remembered in group else group[0]
        if kind == "data" and ref and ref[0] in RUN_KINDS and self.gallery is None:
            source = ("data", self.project.runs[ref[1]].title)
            if source in group:
                target = source
        self.open_sheet(target)

    def _sheet_identity(self, ref):
        return self.project.sheet_identity(ref)

    def _sheet_neighbour(self, step, *, within=False):
        section = self._active_section()
        if section is None:
            return None
        index = self.sheet_picker.currentIndex() + step
        if 0 <= index < self.sheet_picker.count():
            return tuple(self.sheet_picker.itemData(index))
        if within:
            return None
        sections = list(SECTION_COMMANDS)
        position = sections.index(section)
        neighbours = sections[position + 1:] if step > 0 else sections[:position]
        entries = self.navigator_entries if step > 0 else reversed(self.navigator_entries)
        return next((ref for _, ref, _ in entries if sheet_section(ref[0]) in neighbours), None)

    def open_neighbour_sheet(self, step, *, within=False):
        target = self._sheet_neighbour(step, within=within)
        if target is not None and not self.busy() and self.settle_graph_draft():
            self.open_sheet(target)

    def _sheet_history_target(self, step):
        session = self.sessions.active
        position = session.sheet_position + step
        if step < 0 and session.empty_section and self.gallery is None:
            position = session.sheet_position
        while 0 <= position < len(session.sheet_history):
            ref = self.sheet_refs.get(session.sheet_history[position])
            if ref is not None and (ref != self.selected or self.gallery is not None):
                return position, ref
            position += step
        return None

    def step_sheet(self, step):
        if self.busy() or not self.settle_graph_draft():
            return
        target = self._sheet_history_target(step)
        if target is not None:
            position, ref = target
            self.sessions.active.sheet_position = position
            self.open_sheet(ref)

    def _chain_order(self, entries):
        """``entries`` with every source analysis before the analyses that read its results."""
        try:
            order = {uid: position for position, uid in enumerate(self.project.analysis_graph().order)}
        except ValueError:
            return entries
        return sorted(entries, key=lambda entry: order.get(entry[1].uid, len(order)))

    def _navigate(self, item, _column=0):
        ref = item.data(0, Qt.ItemDataRole.UserRole)
        if ref:
            self.open_sheet(tuple(ref))
        elif action := item.data(0, Qt.ItemDataRole.UserRole + 1):
            self.actions[action].trigger()

    def _worksheet_group(self, ref):
        section = sheet_section(ref[0])
        return [other for _, other, _ in self.navigator_entries if sheet_section(other[0]) == section]

    def _worksheet_peer(self, ref):
        other = {"result": "graph", "graph": "result"}.get(ref[0])
        return bool(other and any(item == (other, ref[1]) for _, item, _ in self.navigator_entries))

    def _refresh_run_title(self, identity):
        if self.selected and self._sheet_identity(self.selected) == identity:
            self.page.findChild(QLabel, "pageTitle").setText(self.project.sheet_title(self.selected))
        self.refresh()

    def _worksheet_command_available(self, ref, command):
        if command == "reorder":
            return len(self._worksheet_group(ref)) > 1
        if command in {"move_up", "move_down"}:
            group = self._worksheet_group(ref)
            return ref in group and 0 <= group.index(ref) + (-1 if command == "move_up" else 1) < len(group)
        if command == "freeze":
            if ref[0] == "data":
                return not stored_legacy_view(self.project.tables[ref[1]])
            if ref[0] in RUN_KINDS:
                run = self.project.runs[ref[1]]
                return run.result is not None and not run.calculation_error
            return False
        return True

    def _sync_sheet_highlights(self):
        ref = self.selected if self.gallery is None else None
        enabled = ref is not None and self.job is None
        current = self.project.sheet_state(ref).get("highlight") if ref else None
        self.sheet_highlight_menu.setEnabled(enabled)
        for key, color in HIGHLIGHT_COMMANDS.items():
            self.actions[key].setEnabled(enabled)
            self.actions[key].setChecked(ref is not None and color == current)
        family_enabled = enabled and bool(self._family_sheets)
        self.actions["family_print"].setEnabled(family_enabled)
        self.actions["family_template"].setEnabled(family_enabled)
        self.actions["family_export_graphs"].setEnabled(
            family_enabled and any(kind == "graph" for kind, _ in self._family_sheets))
        self.actions["family_export_layouts"].setEnabled(
            family_enabled and any(kind in {"layout", "saved-layout"} for kind, _ in self._family_sheets))
        self.family_highlight_menu.setEnabled(family_enabled)
        for key, color in FAMILY_HIGHLIGHT_COMMANDS.items():
            self.actions[key].setEnabled(family_enabled)
            self.actions[key].setChecked(family_enabled and self._family_colors == {color})

    def confirmed_family_sheets(self):
        """Finish pending edits before using the family displayed in the navigator."""
        project, origin = self.project, self.selected
        if (not self.prepare_project_change() or self.project is not project or self.selected != origin
                or not origin or self.gallery is not None or not self._family_sheets
                or not all(self._has_sheet(ref) for ref in self._family_sheets)):
            return ()
        return tuple(self._family_sheets)

    def _highlight_family(self, color):
        refs = self.confirmed_family_sheets()
        if not refs:
            self._sync_sheet_highlights()
            return
        for ref in refs:
            self.project.highlight_sheet(ref, color)
        self.refresh()

    def _highlight_current_sheet(self, color):
        self._worksheet_command(self.selected, "highlight", color)
        # A cancelled pending edit must leave the previous check mark in place.
        self._sync_sheet_highlights()

    def _worksheet_command(self, ref, command, argument=None, identity=None):
        if ref is None or self.busy():
            return
        if identity is None:
            identity = self._navigator_identity(ref)

        def target_ready():
            # A modal prompt can process events that replace a sheet or the active project.
            if not self._navigator_identity_current(ref, identity):
                self.status(qt("qt.sheet_unavailable"))
                return False
            return not self.busy()

        if not target_ready() or not self.prepare_project_change() or not target_ready():
            return
        project = self.project
        restore = self._sheet_identity(self.selected) if self.selected is not None else None
        try:
            if command == "duplicate":
                self.open_sheet(project.duplicate_sheet(ref))
                return
            if command == "rename":
                title = argument
                if title is None:
                    title, ok = QInputDialog.getText(self, qt("qt.sheet_rename"), qt("qt.sheet_name"),
                                                     text=project.sheet_title(ref))
                    if not ok or not target_ready():
                        return
                try:
                    title = validate_sheet_title(title)
                except ValueError as error:
                    raise ValueError(qt("qt.sheet_name_invalid")) from error
                renamed = project.rename_sheet(ref, title)
                if renamed != ref:
                    self.sessions.active.remap_sheet(ref, renamed)
                if ref[0] in RUN_KINDS and self.gallery is None:
                    self._refresh_run_title(project.sheet_identity(renamed))
                elif self.selected == ref:
                    self.close_worksheet_notes()
                    self.show_sheet(*renamed)
                else:
                    self.refresh()
                if ref[0] == "data":
                    affected = [run for run in project.xy_source_readers([renamed[1]]) if run.result is not None]
                    if affected:
                        self.refresh_runs(affected)
                return
            if command == "reorder":
                from .sheet_order import SheetOrderDialog

                group = self._worksheet_group(ref)
                if ref not in group or len(group) < 2:
                    return
                dialog = SheetOrderDialog(self, group, ref)
                try:
                    if not dialog.exec() or not target_ready() or self._worksheet_group(ref) != group:
                        return
                    project.reorder_sheets(group, dialog.order())
                finally:
                    dialog.deleteLater()
            elif command in {"move_up", "move_down"}:
                project.move_sheet(ref, self._worksheet_group(ref), -1 if command == "move_up" else 1)
            elif command == "highlight":
                project.highlight_sheet(ref, argument)
            elif command == "freeze":
                locked = project.sheet_locked(ref)
                if ref[0] in RUN_KINDS and not locked and self._worksheet_peer(ref):
                    answer = QMessageBox.question(self, qt("qt.sheet_freeze"), qt("qt.sheet_freeze_linked"))
                    if answer != QMessageBox.StandardButton.Yes or not target_ready():
                        return
                affected = project.set_sheet_frozen(ref, not locked)
                if self.selected == ref or (self.selected and self.selected[0] in RUN_KINDS
                                            and ref[0] in RUN_KINDS and self.selected[1] == ref[1]):
                    self.show_sheet(*self.selected)
                self.refresh_runs(affected)
            elif command == "delete":
                peer = self._worksheet_peer(ref)
                if problem := project.sheet_delete_problem(ref, peer_visible=peer):
                    raise ValueError(problem)
                answer = QMessageBox.question(self, qt("qt.sheet_delete"),
                                               qt("qt.sheet_confirm_delete", name=project.sheet_title(ref)))
                if answer != QMessageBox.StandardButton.Yes or not target_ready():
                    return
                self.close_worksheet_notes()
                if self.selected == ref and ref[0] == "info":
                    self.info_editor = None
                deleted = self._sheet_identity(ref)
                stale = project.delete_sheet(ref, peer_visible=peer)
                session = self.sessions.active
                session.remap_sheet(deleted)
                if (restore and ref[0] == restore[0] == "layout" and restore[1] > ref[1]):
                    restore = "layout", restore[1] - 1
                if restore == deleted:
                    restore = None
                self.selected = None
                self.refresh()
                target = self.sheet_refs.get(restore, next(iter(self.sheet_refs.values()), None))
                seeds = [run for run in stale if run.result is not None]
                if target is None:
                    self.show_home()
                else:
                    self.show_sheet(*target)
                    kind, key = target
                    if kind in RUN_KINDS and project.runs[key].result is None:
                        seeds.append(project.runs[key])
                    elif kind == "layout":
                        seeds.extend(run for run in project.layout_runs(project.layouts[key]) if run.result is None)
                self.refresh_runs(seeds)
                return
            self.refresh()
        except (ValueError, TypeError, OSError, OverflowError) as error:
            self.error(error)

    def _navigator_identity(self, ref):
        """A target identity that survives only while that exact sheet still occupies the node."""
        if ref is None or not self._has_sheet(ref):
            return None
        kind, key = ref
        project = self.project
        if kind == "data":
            sheet = project.tables[key]
        elif kind == "info":
            sheet = project.info_sheets[key]
        elif kind == "layout":
            sheet = project.layouts[key]
        else:
            sheet = project.runs[key]
        # Hold the actual object for sheets with no UID, never a recyclable id().
        return project, kind, getattr(sheet, "uid", None) or sheet

    def _navigator_identity_current(self, ref, identity):
        if identity is None:
            return ref is not None and self._has_sheet(ref)
        current = self._navigator_identity(ref)
        if current is None or current[0] is not identity[0] or current[1] != identity[1]:
            return False
        token = identity[2]
        return current[2] is token or (isinstance(token, str) and current[2] == token)

    NAVIGATOR_CLASSIC_ICONS = {
        "duplicate": "copy", "rename": "textfont", "analyze": "analyze", "new_graph": "graph",
        "info_properties": "params", "edit_layout": "layout", "change": "params",
        "repeat_analysis": "copy", "recalculate": "redo", "change_graph_type": "bars",
        "analyze_result": "analyze", "source_analysis": "link",
        "duplicate_family": "copy", "save_family": "saveas",
    }
    NAVIGATOR_LUCIDE_ICONS = {
        "move_up": "chevron-up", "move_down": "chevron-down", "reorder": "arrow-up-down",
        "delete": "trash-2", "sheet_notes": "book-open", "change_input": "arrow-up-down",
    }

    def _navigator_command_icon(self, command):
        if name := self.NAVIGATOR_LUCIDE_ICONS.get(command):
            return theme.icon(name)
        name = self.NAVIGATOR_CLASSIC_ICONS.get(command)
        return theme.classic_icon(name) if name else QIcon()

    def _navigator_target_action(self, menu, ref):
        """An inert header with the kind icon and the readable start and end of the sheet title."""
        title = self.project.sheet_title(ref)
        icon_name, colour = {
            "data": ("data", "kind_data"), "result": ("result", "kind_result"),
            "graph": ("graph", "kind_graph"), "info": ("info", None),
            "layout": ("layout", None), "saved-layout": ("layout", None),
        }.get(ref[0], ("open", None))
        icon = theme.classic_icon(icon_name, colour)
        widget = QFrame(menu)
        widget.setObjectName("navTargetWidget")
        widget.setAccessibleName(title)
        widget.setToolTip(title)
        row = QHBoxLayout(widget)
        row.setContentsMargins(9, 5, 12, 6)
        row.setSpacing(7)
        icon_label = QLabel(widget)
        icon_label.setObjectName("navTargetIcon")
        icon_label.setPixmap(icon.pixmap(QSize(16, 16)))
        icon_label.setFixedSize(18, 18)
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(icon_label, 0, Qt.AlignmentFlag.AlignVCenter)
        text_label = QLabel(widget)
        text_label.setObjectName("navTargetTitle")
        text_label.setTextFormat(Qt.TextFormat.PlainText)
        text_label.setFont(theme.font(9.5, QFont.Weight.DemiBold))
        text_label.setToolTip(title)
        text_label.setAccessibleName(title)
        text_label.setAccessibleDescription(title)
        text_label.setText(QFontMetrics(text_label.font()).elidedText(
            title, Qt.TextElideMode.ElideMiddle, 340))
        text_label.setMinimumWidth(0)
        row.addWidget(text_label, 0, Qt.AlignmentFlag.AlignVCenter)
        action = QWidgetAction(menu)
        action.setObjectName("navTarget")
        action.setText(title)
        action.setToolTip(title)
        action.setIcon(icon)
        action.setDefaultWidget(widget)
        action.setEnabled(False)
        return action

    def _navigator_command_available(self, ref, command):
        if command == "edit_layout":
            return not self.project.sheet_locked(ref)
        if command == "sheet_notes":
            return self.gallery is None
        return True

    def _navigator_action(self, ref, key, identity=None):
        if not self._navigator_identity_current(ref, identity):
            self.status(qt("qt.sheet_unavailable"))
            return
        if self.busy(warn=False) or not self.prepare_project_change():
            return
        if not self._navigator_identity_current(ref, identity):
            self.status(qt("qt.sheet_unavailable"))
            return
        action = self.actions.get(key)
        if action is None:
            return
        # Sheet commands already address the node. Commands that edit the open page switch to it deliberately.
        if self.selected != ref:
            self.show_sheet(*ref)
        if self.selected != ref or not self._navigator_identity_current(ref, identity):
            return
        if action.isEnabled():
            action.trigger()

    def _navigator_menu(self, position):
        item = self.navigator.itemAt(position)
        raw = item.data(0, Qt.ItemDataRole.UserRole) if item is not None else None
        ref = tuple(raw) if raw else None
        if ref is not None and not self._has_sheet(ref):
            ref = None
        menu = QMenu(self)
        menu.setObjectName("navigatorMenu")
        menu.setToolTipsVisible(True)
        identity = self._navigator_identity(ref) if ref is not None else None
        groups_added = 0

        def append_group(actions):
            nonlocal groups_added
            actions = [action for action in actions if action is not None]
            if not actions:
                return
            if groups_added:
                menu.addSeparator()
            for action in actions:
                menu.addAction(action)
            groups_added += 1

        if ref is not None:
            kind, key = ref
            idle = not self.busy(warn=False)
            menu.addAction(self._navigator_target_action(menu, ref))
            sheet_actions = []
            for command in ("duplicate", "rename"):
                if not self._worksheet_command_available(ref, command):
                    continue
                action = QAction(self._navigator_command_icon(command), qt(f"qt.sheet_{command}"), menu)
                action.setIconVisibleInMenu(True)
                action.setEnabled(idle)
                action.triggered.connect(
                    lambda _checked=False, command=command:
                    self._worksheet_command(ref, command, identity=identity))
                sheet_actions.append(action)
            palette = QMenu(qt("qt.sheet_highlight"), menu)
            palette.setObjectName("navigatorHighlightMenu")
            palette.setEnabled(idle)
            current = self.project.sheet_state(ref).get("highlight")
            for name, color in HIGHLIGHT_COMMANDS.items():
                choice = QAction(qt(f"qt.{name}"), palette)
                choice.triggered.connect(
                    lambda _checked=False, color=color:
                    self._worksheet_command(ref, "highlight", color, identity=identity))
                add_highlight_choice(palette, choice, color)
                choice.setChecked(current == color)
            sheet_actions.append(palette.menuAction())
            for command in ("move_up", "move_down", "reorder", "freeze"):
                if not self._worksheet_command_available(ref, command):
                    continue
                label = "unfreeze" if command == "freeze" and self.project.sheet_locked(ref) else command
                action = QAction(self._navigator_command_icon(command), qt(f"qt.sheet_{label}"), menu)
                action.setIconVisibleInMenu(True)
                action.setEnabled(idle)
                action.triggered.connect(
                    lambda _checked=False, command=command:
                    self._worksheet_command(ref, command, identity=identity))
                sheet_actions.append(action)
            notes = QAction(self._navigator_command_icon("sheet_notes"), self.actions["sheet_notes"].text(), menu)
            notes.setIconVisibleInMenu(True)
            notes.setEnabled(idle)
            notes.triggered.connect(lambda _checked=False: self._navigator_action(ref, "sheet_notes", identity))
            sheet_actions.append(notes)
            append_group(sheet_actions)

            commands = []
            if kind in {"result", "graph"}:
                run = self.project.runs[key]
                if not self.project.frozen(run):
                    if not _saved_recipe(run):
                        commands.extend(("change", "repeat_analysis"))
                    elif kind == "graph" and _linked_qq(run):
                        commands.append("change")
                    commands.append("recalculate")
                    if kind == "graph" and self.project.graph_type_problem(run) is None:
                        commands.append("change_graph_type")
                if kind == "result":
                    commands.extend(("analyze_result", "change_input") if not self.project.frozen(run)
                                    else ("analyze_result",))
                if run.source is not None:
                    commands.append("source_analysis")
            elif kind == "data":
                commands.extend(("analyze", "new_graph"))
            elif kind == "info":
                commands.append("info_properties")
            elif kind == "layout":
                commands.append("edit_layout")
            typed = []
            for command in commands:
                source = self.actions[command]
                action = QAction(self._navigator_command_icon(command), source.text(), menu)
                action.setIconVisibleInMenu(True)
                action.setEnabled(idle and self._navigator_command_available(ref, command))
                action.triggered.connect(
                    lambda _checked=False, command=command:
                    self._navigator_action(ref, command, identity))
                typed.append(action)
            append_group(typed)

            family = []
            for command in ("duplicate_family", "save_family"):
                source = self.actions[command]
                action = QAction(self._navigator_command_icon(command), source.text(), menu)
                action.setIconVisibleInMenu(True)
                action.setEnabled(idle)
                action.triggered.connect(
                    lambda _checked=False, command=command:
                    self._navigator_action(ref, command, identity))
                family.append(action)
            append_group(family)

            delete_action = QAction(self._navigator_command_icon("delete"),
                                    self.actions["sheet_delete"].text(), menu)
            delete_action.setIconVisibleInMenu(True)
            delete_action.setEnabled(idle)
            delete_action.triggered.connect(
                lambda _checked=False: self._worksheet_command(ref, "delete", identity=identity))
            append_group([delete_action])

        general = [self.actions["new_table"]]
        expand = QAction(theme.icon("chevron-down"), tr("nav.expand_all"), menu)
        expand.triggered.connect(lambda _checked=False: self.expand_navigator(True))
        collapse = QAction(theme.icon("chevron-up"), tr("nav.collapse_all"), menu)
        collapse.triggered.connect(lambda _checked=False: self.expand_navigator(False))
        general.extend([expand, collapse])
        append_group(general)
        menu.aboutToHide.connect(menu.deleteLater)
        menu.popup(self.navigator.viewport().mapToGlobal(position))

    # == gallery ==================================================================================
    def _save_hidden_hints(self, keys):
        try:
            save_preferences(config_path(), hidden_layout_hints=sorted(keys))
        except OSError as error:
            self.error(error)
            return False
        self.hidden_layout_hints = keys
        self.actions["restore_alerts"].setEnabled(bool(keys))
        return True

    def layout_hint(self, key, parent):
        """Only layout instructions can be dismissed. Warnings and analysis notes stay visible."""
        strip = QWidget(parent)
        strip.setObjectName("layoutHintStrip")
        row = QHBoxLayout(strip)
        row.setContentsMargins(0, 0, 0, 0)
        label = QLabel(qt(key))
        label.setObjectName("contextHint")
        label.setWordWrap(True)
        row.addWidget(label, 1)
        hide = QToolButton()
        hide.setObjectName("dismissLayoutHint")
        hide.setIcon(theme.icon("x"))
        hide.setAccessibleName(qt("qt.hide_layout_hint"))
        hide.setToolTip(hide.accessibleName())
        row.addWidget(hide)

        def dismiss():
            if self._save_hidden_hints(self.hidden_layout_hints | {key}):
                strip.hide()

        hide.clicked.connect(dismiss)
        if key in self.hidden_layout_hints:
            strip.hide()
        return strip

    def restore_layout_hints(self):
        if self._save_hidden_hints(set()):
            for strip in self.page.findChildren(QWidget, "layoutHintStrip"):
                strip.show()
            self.status(qt("qt.restored_alerts"))

    def _sync_view_mode(self):
        # A cancelled edit can leave the old view in place after QAction toggles.
        self.actions["sheet_view"].setEnabled(self.selected is not None)
        self.actions["sheet_view"].setChecked(self.selected is not None and self.gallery is None)
        self.actions["gallery"].setChecked(self.gallery is not None)

    def toggle_gallery(self):
        """View → Gallery: every graph and layout as cards. Back (Esc) returns to the sheet it came from."""
        if self.gallery is not None:
            self.close_gallery()
        else:
            self.open_gallery()

    def open_gallery(self):
        if self.gallery is not None or not self.settle_graph_draft():
            return
        origin = self.selected
        self.dispose_inspector()
        self.close_worksheet_notes()
        self.flush_info()
        try:
            gallery = GalleryPage(lambda: self.project, lambda: self.job is not None, self.gallery_view, origin)
        except Exception as error:  # noqa: BLE001 - the sheet stays where it was.
            self.error(error)
            return
        gallery.opened.connect(self._gallery_open)
        gallery.closed.connect(self.close_gallery)
        if self.page is not None:
            self.page.hide()  # Kept (not rebuilt) so that a worksheet returns with its selection and scroll.
        self.page_layout.addWidget(gallery)
        self.gallery = gallery
        self._refresh_sheet_picker()
        self.update_actions()
        gallery.focus_first()

    def _drop_gallery(self):
        """Remove the gallery and let go of its previews. The page it covered shows again."""
        gallery, self.gallery = self.gallery, None
        if gallery is None:
            return False
        gallery.dispose()
        self.page_layout.removeWidget(gallery)
        gallery.hide()
        gallery.setParent(None)
        gallery.deleteLater()
        if self.page is not None:
            self.page.show()
        return True

    def _has_sheet(self, ref, project=None):
        kind, key = ref
        if project is None:
            project = self.project
        return ((kind == "data" and key in project.tables) or (kind == "info" and key in project.info_sheets)
                or (kind == "layout" and 0 <= key < len(project.layouts))
                or (kind in {"result", "graph", "saved-layout"} and 0 <= key < len(project.runs)))

    def close_gallery(self):
        """Back to the sheet the gallery was opened from, with the focus on its content."""
        if not self._drop_gallery():
            return
        origin = self.selected
        self._refresh_sheet_picker()
        if origin is not None and origin[0] == "data" and self.sheet is not None and self._has_sheet(origin):
            self.update_actions()
            self.sheet.setFocus()
            return
        if origin is None:
            self.update_actions()
        elif self._has_sheet(origin):
            self.show_sheet(*origin)
            target = self.sheet or self.result_tabs or next(iter(self.page.canvases), None)
            (target or self.navigator).setFocus()
        else:
            self.show_home()

    def _gallery_open(self, ref):
        """Open a card with the standard navigation: the sheet's own calculation, errors and Cancel apply."""
        self._drop_gallery()
        if self._has_sheet(ref):
            self.open_sheet(ref)
        else:
            self.refresh()

    # == pages ====================================================================================
    def _replace_page(self, page):
        self._drop_gallery()
        self.formula_editor = None  # The editor belongs to the old worksheet page.
        if self.page is not None:
            self.page.release()
            self.page_layout.removeWidget(self.page)
            self.page.hide()
            self.page.setParent(None)
            self.page.deleteLater()
        self.page = page
        self.page_layout.addWidget(page)

    def show_home(self):
        self._show_unselected(None)

    def _show_unselected(self, section):
        from .table_setup import TableSetup

        self.close_worksheet_notes()

        self.plot_tools = None
        self.drawing.detach()
        self.table_move.detach()
        self.insets.detach()
        self.dispose_inspector()
        self.flush_info()
        self.info_editor = None
        self.selected = None
        self.sheet = None
        self.result_tabs = None
        self.sessions.active.empty_section = section
        if self.cell_search is not None:
            self.cell_search.sheet_changed()
        if self.duplicate_rows is not None:
            self.duplicate_rows.invalidate()
        if self.special_cells is not None:
            self.special_cells.on_sheet_transition()
        self._sync_formula_dependencies()
        self._sync_workspace_bars()
        page = Page("")
        page.layout_.setContentsMargins(0, 0, 0, 0)
        page.finish_actions()
        if section is None:
            chooser = page.add(TableSetup(page, open_project=self.open_dialog, open_path=self.open_path,
                                          create_info=self.new_info, recover=self.actions["recover"]))
            page.canvases.append(chooser.chart)
            chooser.bind_create(lambda: self.create_worksheet(*chooser.selection()))
        else:
            page.setAccessibleName(tr(SECTION_COMMANDS[section][0]))
            self.cell_label.setText("")
            self.navigator.setFocus()
        self._replace_page(page)
        self.refresh()

    def open_sheet(self, ref):
        if self.sheet is not None and self.selected != ref and self.job is None:
            session = self.sessions.active
            identity = self._sheet_identity(ref)
            self._commit_sheet_edit()
            if self.job is not None:
                def after_edit():
                    target = self.sheet_refs.get(identity)
                    if self.sessions.active is session and target is not None:
                        self.open_sheet(target)
                self._deferred.append(after_edit)
                return
        if self.formula_editor is not None and self.gallery is None and ref == self.selected:
            self.sheet.setFocus()
            return
        kind, key = ref
        self.show_sheet(kind, key)
        if kind in {"result", "graph", "saved-layout"} and self.project.runs[key].result is None and self.job is None:
            self.refresh_runs([self.project.runs[key]])
        elif kind == "layout" and self.job is None:
            runs = [run for run in self.project.layout_runs(self.project.layouts[key]) if run.result is None]
            if runs:
                self.refresh_runs(runs)

    def show_sheet(self, kind, key, *, restoring_session=False):
        sheet_changed = self.selected != (kind, key)
        if sheet_changed and not restoring_session and (old_dock := getattr(self.page, "layout_objects_dock", None)) is not None:
            old_dock.clear_saved_selection()
        explorer = getattr(self.page, "xy_explorer", None)
        keep_xy_explorer = not sheet_changed and not restoring_session and explorer is not None and not explorer.isHidden()
        region = getattr(self.page, "xy_region_selector", None)
        keep_xy_region = not sheet_changed and not restoring_session and region is not None and region.active
        if sheet_changed or restoring_session:
            self._xy_region_notice = None
        if self.worksheet_notes is not None and self.project.sheet_key((kind, key)) != self.worksheet_notes.sheet_key:
            self.close_worksheet_notes()
        self.plot_tools = None
        self.drawing.detach()  # Closes a pointer preview; the new graph page attaches its own canvas.
        self.table_move.detach()
        self.insets.detach()
        self.dispose_inspector()  # Before the new page builds its own panel.
        self.flush_info()
        self.info_editor = None
        self.selected = (kind, key)
        self.sessions.active.empty_section = None
        if self.cell_search is not None:
            self.cell_search.sheet_changed()
        if self.duplicate_rows is not None:
            self.duplicate_rows.invalidate()
        if self.special_cells is not None:
            self.special_cells.on_sheet_transition()
        self.sessions.active.visit(self._sheet_identity(self.selected))
        self.cell_label.setText("")
        self.sheet = None
        self.result_tabs = None
        if kind == "data":
            page = self._data_page(key)
        elif kind == "info":
            page = self._info_page(key)
        elif kind == "layout":
            page = self._layout_page(key)
        else:
            page = self._run_page(kind, key)
        self._replace_page(page)
        if hasattr(page, "layout_objects_dock"):
            page.layout_objects_dock.restore_session(restore_selection=restoring_session)
        if keep_xy_explorer and hasattr(page, "xy_explorer"):
            page.xy_explorer.open_panel(True)
        if keep_xy_region and hasattr(page, "xy_region_selector"):
            page.xy_region_selector.open_panel(True)
            if (self._xy_region_notice is not None and kind == "graph"
                    and 0 <= key < len(self.project.runs)
                    and self.project.runs[key].uid == self._xy_region_notice[0]):
                _, notice_text = self._xy_region_notice
                self._xy_region_notice = None
                page.xy_region_selector._status_override = notice_text
                page.xy_region_selector._sync_ui()
                self.status(notice_text)
        self.page_layout.activate()
        self.body.refresh()
        self._sync_workspace_bars()
        self.refresh()
        self._sync_formula_dependencies()
        if kind in {"data", "graph", "result"} and (sheet_changed or restoring_session):
            self._show_saved_sheet_note()
        if self.sheet is not None:
            self.sheet.setFocus()
            self.cell_changed(self.sheet.currentIndex())
        elif kind == "info" and self.info_editor.sheet.selection is not None:
            self.info_editor.table.setFocus()

    def reshow(self):
        if self.selected is None:
            self._show_unselected(self.sessions.active.empty_section)
        elif self.selected[0] == "data" and self.sheet is not None:
            current = self.sheet.currentIndex()
            self.sheet.model().reload()
            self.sheet.refresh_text(self.project.tables[self.selected[1]].text_styles)
            if current.isValid():
                self.sheet.setCurrentIndex(self.sheet.model().index(current.row(), current.column()))
            self.row_filter.refresh_active_view()
            if self.formula_editor is not None:
                self._highlight_formula_references()
            self.refresh()
            self._sync_formula_dependencies()
        else:
            self.show_sheet(*self.selected)

    def _data_page(self, title):
        from .row_filter import RowFilterBanner
        from .worksheet_preview import WorksheetPreview

        dataset = self.project.tables[title]
        page = Page("")
        page.layout_.setContentsMargins(0, 0, 0, 0)
        page.layout_.setSpacing(0)
        locked = self.project.sheet_locked(("data", title))
        read_only = locked or stored_legacy_view(dataset)
        page.finish_actions()
        if read_only:
            page.notice(qt("qt.sheet_frozen_notice" if locked else "qt.read_only"))
        project = self.project  # Typing reaches this project only, even if it lands after a tab switch.
        model = WorksheetModel(dataset, lambda row, column, text: self.edit_cell(title, row, column, text,
                                                                                 project=project),
                               read_only=read_only)
        self.sheet = WorksheetView(model, self)
        self.text_format.watch(self.sheet)
        if self.table_font != ("", None) or self.table_zoom != 100:
            set_table_appearance(self.sheet, self.table_font, self.table_zoom)
        else:
            self.sheet.apply_row_heights(self.table_zoom)
        page.filter_banner = page.add(RowFilterBanner(self.filter_rows, self.row_filter.clear_filter), 0)
        page.worksheet_split = page.add(QSplitter(Qt.Orientation.Horizontal))
        page.worksheet_split.setChildrenCollapsible(False)
        page.worksheet_preview = WorksheetPreview(self, title, self.sheet)
        page.worksheet_split.addWidget(page.worksheet_preview)
        page.worksheet_split.setStretchFactor(0, 1)
        first = next((c for c in range(model.columnCount()) if not self.sheet.isColumnHidden(c)), 0)
        self.sheet.setCurrentIndex(model.index(0, first))
        self.row_filter.attach(self.sheet, page, ("data", title))
        self.frozen_panes.attach(self.sheet, ("data", title))
        return page

    def _resize_tables(self):
        if self.sheet is not None:
            set_table_appearance(self.sheet, self.table_font, self.table_zoom)
        if self.result_tabs is not None:
            for index in range(self.result_tabs.count()):
                set_table_appearance(self.result_tabs.widget(index), self.table_font, self.table_zoom)
        if self.page is not None and getattr(self.page, "xy_source_dock", None) is not None:
            self.page.xy_source_dock.apply_table_appearance()

    def toggle_row_titles(self):
        action = self.actions["row_titles"]
        if self.sheet is None or self.busy() or not action.isEnabled():
            return
        before = self.sheet.model().dataset.worksheet_titles
        self._apply_worksheet_titles(self.selected[1], before, replace(before, show_rows=action.isChecked()))

    def _apply_worksheet_titles(self, title, before, settings):
        if self.project.set_worksheet_titles(title, settings):
            self.sheet.apply_heading_format()
            self.cell_changed(self.sheet.currentIndex())
            self.update_title()
            self.update_actions()
            affected = self.project.worksheet_title_graphs(title, before, settings)
            if affected:
                self.refresh_runs(affected)

    def format_data_table(self, *, tab=0, column=None):
        if self.sheet is None or self.sheet.model().read_only or self.busy():
            return
        from .worksheet_titles import TableFormatDialog
        title = self.selected[1]
        model = self.sheet.model()
        current = self.sheet.currentIndex()
        row, selected_column = current.row(), current.column()
        name = model.frame.columns[selected_column] if 0 <= selected_column < len(model.frame.columns) else None
        token = model.column_tokens[selected_column] if name is not None else None
        target = selected_column if column is None else column
        dialog = TableFormatDialog(self, model, tab=tab, column=target,
                                   replicate_limits=self.project.worksheet_replicate_limits(title),
                                   x_block=self.project.worksheet_x_error(title),
                                   update_structure=lambda count, error, settings, pending, **options:
                                       self.project.set_worksheet_xy_structure(title, count, settings, x_error=error,
                                                                               new_subtitles=pending, **options))
        try:
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            if dialog.affected_runs is not None:
                self.reshow()
                new_model = self.sheet.model()
                if row >= 0 and token in new_model.column_tokens:
                    self.sheet.setCurrentIndex(new_model.index(row, new_model.column_tokens.index(token)))
                if dialog.affected_runs:
                    self.refresh_runs(dialog.affected_runs)
                else:
                    self.status(qt("qt.edited"))
                return
            self._apply_worksheet_titles(title, dialog.original, dialog.settings())
        finally:
            dialog.deleteLater()

    def choose_table_font(self):
        from .worksheet_appearance import TableFontDialog
        dialog = TableFontDialog(self, self.table_font)
        if dialog.exec() == dialog.DialogCode.Accepted:
            preference = dialog.preference()
            try:
                save_font_preference(config_path(), *preference)
            except OSError as error:
                self.error(error)
                return
            self.table_font = preference
            self._resize_tables()

    def _zoom_levels(self):
        view = getattr(self.page, "figure_view", None)
        return GRAPH_ZOOM_LEVELS if view is not None and type(view.canvas) is SheetCanvas else ZOOM_LEVELS

    def _show_status_zoom(self, value):
        levels = self._zoom_levels()
        enabled = self.zoom_menu.isEnabled()
        with QSignalBlocker(self.zoom_slider):
            self.zoom_slider.setRange(0, len(levels) - 1)
            self.zoom_slider.setValue(levels.index(value))
        self.zoom_percent.setText(f"{value}%")
        self.actions["sheet_zoom_in"].setEnabled(enabled and value < levels[-1])
        self.actions["sheet_zoom_out"].setEnabled(enabled and value > levels[0])
        for percent, action in self.zoom_choices.items():
            action.setEnabled(enabled and percent in levels)
            action.setChecked(percent == value)

    def _step_status_zoom(self, step):
        levels = self._zoom_levels()
        index = max(0, min(len(levels) - 1, self.zoom_slider.value() + step))
        self._apply_zoom(levels[index] if step else 100)

    def _set_status_zoom(self, index):
        self._apply_zoom(self._zoom_levels()[index])

    def _apply_zoom(self, value):
        if self.busy() or self.gallery is not None or value not in self._zoom_levels():
            return
        if (figure := getattr(self.page, "figure_view", None)) is not None:
            if type(figure.canvas) is SheetCanvas:
                self.figure_zoom = value
            else:
                self.layout_zoom = value
            figure.set_percent(value)
        elif self.selected and self.selected[0] in {"data", "result"}:
            self.table_zoom = value
            self._resize_tables()
        self._show_status_zoom(value)

    def _pick_result_table(self, index, *, focus=False):
        if self.result_tabs is not None and 0 <= index < self.result_tabs.count():
            self.result_tabs.setCurrentIndex(index)
            self._sync_result_table_commands()
            if focus:
                self.result_tabs.currentWidget().setFocus()

    def _step_result_tab(self, step):
        tabs = self.result_tabs
        if tabs is not None and tabs.count() > 1 and self.gallery is None and self.job is None:
            self._pick_result_table((tabs.currentIndex() + step) % tabs.count(), focus=True)

    def _route_tab_shortcuts(self, results):
        if self._result_shortcuts_active == results:
            return
        self._result_shortcuts_active = results
        for prefix, sequences in (("next", ["Ctrl+Tab"]), ("previous", ["Ctrl+Shift+Tab", "Ctrl+Shift+Backtab"])):
            shortcuts = [QKeySequence(s) for s in sequences]
            self.actions[prefix + "_project"].setShortcuts([] if results else shortcuts)
            self.actions[prefix + "_result_tab"].setShortcuts(shortcuts if results else [])

    def _sync_result_table_commands(self):
        tabs = self.result_tabs if self.gallery is None else None
        count = tabs.count() if tabs is not None else 0
        current = tabs.currentIndex() if tabs is not None else -1
        enabled = count > 1 and self.job is None
        self._route_tab_shortcuts(count > 1)
        self.result_table_menu.setEnabled(enabled)
        for key in ("next_result_tab", "previous_result_tab"):
            self.actions[key].setEnabled(enabled)
        # Only the first nine entries have number shortcuts. All tables are reachable by name.
        extra = self.extra_result_actions
        needed = max(0, count - len(RESULT_TABLE_COMMANDS))
        while len(extra) > needed:
            old = extra.pop()
            self.result_table_menu.removeAction(old)
            old.deleteLater()
        while len(extra) < needed:
            index = len(RESULT_TABLE_COMMANDS) + len(extra)
            action = QAction(self.result_table_menu)
            action.setCheckable(True)
            action.triggered.connect(lambda checked=False, i=index: self._pick_result_table(i, focus=True))
            self.result_table_menu.insertAction(self.result_table_separator, action)
            extra.append(action)
        actions = [self.actions[key] for key in RESULT_TABLE_COMMANDS] + extra
        for index, action in enumerate(actions):
            available = index < count
            action.setEnabled(available and enabled)
            action.setVisible(available)
            action.setChecked(index == current)
            if available:
                text = qt("qt.result_table_label", number=index + 1, title=tabs.tabText(index).replace("&", "&&"))
            else:
                text = qt("qt.result_table_number", number=index + 1)
            action.setText(text)

    def zoom_table(self, step):
        self.table_zoom = zoom_step(self.table_zoom, step)
        self._show_status_zoom(self.table_zoom)
        self._resize_tables()
        self.status(tr("worksheet.zoom_status", percent=self.table_zoom))

    def _refresh_result_backgrounds(self, run):
        if self.result_tabs is None or run.result is None:
            return
        dataset = self.project.tables[run.title]
        sheets = dataset.result_backgrounds.get(run.slot, {})
        formats = dataset.result_number_formats.get(run.slot, {})
        texts = dataset.result_text_styles.get(run.slot, {})
        for index, name in enumerate(run.result.tables):
            view = self.result_tabs.widget(index)
            view.set_backgrounds(sheets.get(name, {}))
            view.set_number_formats(formats.get(name, {}))
            view.set_text_styles(texts.get(name) or TextStyles())
        self.result_cf.refresh_run_views(run)

    def change_column_width(self, column=None):
        from .column_width import ColumnWidthDialog

        view = self.result_tabs.currentWidget() if self.result_tabs is not None else self.sheet
        if view is None or self.busy() or self.gallery is not None:
            return
        box = selection_box(view)
        if column is not None and (box is None or not box[1] <= column <= box[3]):
            first = last = column
        elif box is not None:
            first, last = box[1], box[3]
        else:
            first = last = view.horizontalHeader().logicalIndexAt(0)
        columns = [i for i in range(max(first, 0), min(last + 1, view.model().columnCount()))
                   if not view.isColumnHidden(i)]
        if not columns:
            return
        dialog = ColumnWidthDialog(self, view, columns)
        try:
            if dialog.exec() == QDialog.DialogCode.Accepted:
                for i in columns:
                    view.setColumnWidth(i, dialog.width_field.value())
        finally:
            dialog.deleteLater()

    def change_number_format(self, *, decimal_only=False):
        """Change → Number format…: what the selected numeric columns show; the stored values do not change."""
        from analisi.worksheet_number_format import format_target, result_columns, worksheet_columns
        from .worksheet_number_format import NumberFormatDialog
        if self.busy() or self.gallery is not None:
            return
        result = self.result_tabs is not None
        view = self.result_tabs.currentWidget() if result else self.sheet
        if view is None or (box := selection_box(view)) is None:
            return
        model = view.model()
        frame = model.frame
        current = view.currentIndex()
        active = (current.row(), current.column()) if current.isValid() else None
        if result:
            run = self.project.runs[self.selected[1]]
            title, name = run.title, tuple(run.result.tables)[self.result_tabs.currentIndex()]
            columns = result_columns(frame, model.index_title, set(model.formatters))
            formats = self.project.tables[title].result_number_formats.get(run.slot, {}).get(name, {})
            value_at = lambda row, position: frame.iat[row, position - 1]
        else:
            title = self.selected[1]
            dataset = self.project.tables[title]
            columns = worksheet_columns(dataset, frame)
            formats = dataset.displayed_number_formats
            value_at = lambda row, position: frame.iat[row, position]
        try:
            target = format_target(columns, box, formats, active=active, value_at=value_at, rows=len(frame))
        except ValueError as error:
            self.error(error)
            return
        dialog = NumberFormatDialog(self, target, decimal_only=decimal_only)
        try:
            if dialog.exec() != dialog.DialogCode.Accepted or dialog.choice is None:
                return
            _, spec = dialog.choice
        finally:
            dialog.deleteLater()
        if result:
            if self.project.set_result_number_format(title, run.slot, name, target.keys, spec):
                self._refresh_result_backgrounds(run)
        else:
            names = [frame.columns[position] for position in target.keys]
            if self.project.set_table_number_format(title, names, spec):
                self.sheet.model().refresh_formats()
        self.update_title()
        self.update_actions()

    def change_cell_background(self, *, clear=False):
        if self.busy() or self.gallery is not None:
            return
        result = self.result_tabs is not None
        view = self.result_tabs.currentWidget() if result else self.sheet
        if view is None or (box := selection_box(view)) is None:
            return
        color = None
        if not clear:
            from PySide6.QtWidgets import QColorDialog
            brush = view.model().data(view.model().index(box[0], box[1]), Qt.ItemDataRole.BackgroundRole)
            chosen = QColorDialog.getColor(brush.color() if brush else QColor("#ffe385"), self,
                                          tr("command.cell_background").rstrip("…"))
            if not chosen.isValid():
                return
            color = chosen.name()
        if result:
            run = self.project.runs[self.selected[1]]
            name = tuple(run.result.tables)[self.result_tabs.currentIndex()]
            model = view.model()
            if self.project.set_result_background(run.title, run.slot, name, box,
                                                  (model.rowCount(), model.columnCount()), color):
                self._refresh_result_backgrounds(run)
        elif self.project.set_table_background(self.selected[1], box, color):
            self.sheet.model().refresh_backgrounds()
        self.update_title()
        self.update_actions()

    def edit_conditional_formatting(self):
        if self.busy() or self.gallery is not None:
            return
        if self.selected and self.selected[0] == "result":
            self.result_cf.edit_current()
            return
        if not self.selected or self.selected[0] != "data" or self.sheet is None:
            return
        title = self.selected[1]
        if self.project.sheet_locked(("data", title)) or stored_legacy_view(self.project.tables[title]):
            return
        self._commit_sheet_edit()
        model = self.sheet.model()
        box = selection_box(self.sheet)
        selected_columns = ()
        active_row = 0
        if box is not None:
            top, left, _bottom, right = box
            active_row = top
            selected_columns = tuple(
                model.column_tokens[column]
                for column in range(left, right + 1)
                if 0 <= column < len(model.column_tokens)
            )
        from .conditional_formatting import ConditionalFormattingDialog

        dialog = ConditionalFormattingDialog(
            self.project,
            title,
            selected_columns=selected_columns,
            active_row=active_row,
            parent=self,
        )
        try:
            if dialog.exec() != QDialog.DialogCode.Accepted or dialog.rules() is None:
                return
            changed = self.project.set_conditional_formats(title, dialog.rules())
        finally:
            dialog.deleteLater()
        if changed:
            self.sheet.model().refresh_backgrounds()
            self.status(qt("qt.conditional_formatting_applied"))
        self.update_title()
        self.update_actions()

    def toggle_worksheet_preview(self):
        if self.page is None or self.page.worksheet_preview is None:
            return
        action = self.actions["worksheet_preview"]
        if not action.isChecked() and not self.settle_graph_draft():
            action.setChecked(True)
            return
        self.page.worksheet_preview.set_enabled(action.isChecked())

    def _info_page(self, uid):
        from .info_editor import InfoEditor
        sheet = self.project.info_sheets[uid]
        page = Page("", tr("interface.linked_to", table=sheet.table) if sheet.table else "")
        page.layout_.setContentsMargins(0, 0, 0, 0)
        page.layout_.setSpacing(0)
        page.setAccessibleName(sheet.title)
        page.finish_actions()
        project = self.project
        self.info_editor = page.add(InfoEditor(
            sheet, lambda revised: self.change_info(revised) if project is self.project else False, self.error))
        self.info_editor.emphasisChanged.connect(self.text_format.update)
        self.info_editor.notes.copyAvailable.connect(self.update_actions)
        self.info_editor.table.itemSelectionChanged.connect(self.update_actions)
        self.info_editor.historyChanged.connect(self.update_actions)
        self.info_editor.notes.undoAvailable.connect(self.update_actions)
        self.info_editor.notes.redoAvailable.connect(self.update_actions)
        return page

    def open_worksheet_notes(self, *, new_color=None):
        if self.selected is None or self.gallery is not None or self.busy():
            return
        dialog = self._worksheet_note_dialog()
        if new_color is not None:
            dialog.add_note(color=new_color)
        dialog.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False)
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    def _show_saved_sheet_note(self):
        if self.worksheet_notes is not None:
            return
        sheet_key = self.project.sheet_key(self.selected)
        note = next((note for note in self.project.info_sheets.values()
                     if note.note_appearance is not None and note.floats_on(sheet_key)), None)
        if note is not None:
            self._worksheet_note_dialog(note.uid).show()

    def _worksheet_note_dialog(self, uid=None):
        from .worksheet_notes import WorksheetNotes

        if self.worksheet_notes is None:
            dialog = self.worksheet_notes = WorksheetNotes(self, self.selected, uid)
            dialog.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, uid is not None)
            dialog.addActions([self.actions[key] for key in ("focus_next_pane", "focus_previous_pane", "help_shortcuts")])
            dialog.finished.connect(lambda _code: self._notes_closed(dialog))
        return self.worksheet_notes

    def _notes_closed(self, dialog):
        if self.worksheet_notes is dialog:
            dialog.flush()
            self.worksheet_notes = None

    def close_worksheet_notes(self):
        if self.worksheet_notes is not None:
            self.worksheet_notes.close()

    def flush_info(self):
        if self.worksheet_notes is not None:
            self.worksheet_notes.flush()
        if getattr(self, "info_editor", None) is not None:
            editor, self.info_editor = self.info_editor, None
            editor.flush()
            # A view selection accompanies the next save without dirtying the project or updating formulas.
            current = self.project.info_sheets.get(editor.sheet.uid)
            if current is editor.sheet:
                selection = editor.constant_selection()
                if current.selection != selection:
                    editor.sheet = replace(current, selection=selection)
                    self.project.info_sheets[current.uid] = editor.sheet
            self.info_editor = editor

    def change_info(self, sheet):
        """Store an edit of the open Info sheet; constants read by formulas recalculate their tables."""
        current = self.project.info_sheets[sheet.uid]
        if self.job is not None and (sheet.table, sheet.fields, sheet.use_constants) != (
                current.table, current.fields, current.use_constants):
            self.error(tr("family.wait").split(".")[0] + ".")
            return False
        title = self.project.info_sheets[sheet.uid].title
        try:
            stale = self.project.change_info(sheet)
        except (ValueError, OverflowError) as error:
            self.error(error)
            return False
        if sheet.title != title:
            self.refresh()
        else:
            self.update_title()
            if self.project_search is not None:
                self.project_search.project_mutated()
        self.refresh_runs([run for run in stale if run.result is not None])
        return True

    def _info_tables(self):
        return [name for name, dataset in self.project.tables.items() if not stored_legacy_view(dataset)]

    def choose_info_defaults(self):
        from .info_defaults import InfoDefaultsDialog
        dialog = InfoDefaultsDialog(self, self.info_defaults)
        try:
            if dialog.exec() == dialog.DialogCode.Accepted:
                save_preferences(config_path(), info_defaults=asdict(dialog.defaults))
                self.info_defaults = dialog.defaults
        except OSError as error:
            self.error(error)
        finally:
            dialog.deleteLater()

    def new_info(self):
        from analisi.info import MAX_INFO_SHEETS
        from .info_editor import InfoDetails
        if self.busy():
            return
        if len(self.project.info_sheets) >= MAX_INFO_SHEETS:
            self.error(ui("A project supports up to 500 Info sheets."))
            return
        self.flush_info()
        active = self.selected[1] if self.selected and self.selected[0] == "data" else None
        source = self.project.info_sheets.get(self.selected[1]) if self.selected and self.selected[0] == "info" else None
        if source is not None and not source.floating:
            active = source.table
        else:
            source = None
        title = qt("qt.info_new_title", number=len(self.project.info_sheets) + 1)
        fresh = self.info_defaults.sheet(title, active)
        dialog = InfoDetails(self, title, active, self._info_tables(), creating=True, source=source,
                             defaults=fresh.fields, existing=self.project.info_sheets.values())
        try:
            if dialog.exec() != InfoDetails.DialogCode.Accepted or dialog.result is None:
                return
            title, table = dialog.result
            original = source if dialog.copy_current() else fresh
            sheet = replace(original, uid=fresh.uid, title=title, table=table,
                            use_constants=dialog.use_constants.isChecked())
        finally:
            dialog.deleteLater()
        try:
            stale = self.project.update_info_sheets({**self.project.info_sheets, sheet.uid: sheet})
        except (ValueError, OverflowError) as error:
            self.error(error)
            return
        self.show_sheet("info", sheet.uid)
        self.refresh_runs([run for run in stale if run.result is not None])

    def info_properties(self):
        from .info_editor import InfoDetails
        if not self.selected or self.selected[0] != "info":
            return
        self.flush_info()
        sheet = self.project.info_sheets[self.selected[1]]
        dialog = InfoDetails(self, sheet.title, sheet.table, self._info_tables(), use_constants=sheet.use_constants)
        if dialog.exec() != InfoDetails.DialogCode.Accepted or dialog.result is None:
            return
        title, table = dialog.result
        if self.info_editor.commit(title=title, table=table, use_constants=dialog.use_constants.isChecked()):
            self.show_sheet("info", sheet.uid)

    def remove_info(self):
        if self.selected and self.selected[0] == "info":
            self._worksheet_command(self.selected, "delete")

    def _canvas(self, page, figure, *, toolbar=True, run=None, paper=None, imported_layout=False, reference=None,
                placeholders=(), saved_layout=False):
        canvas = SheetCanvas(figure) if paper is None else PaperCanvas(figure, paper, placeholders=placeholders)
        if paper is not None or not toolbar:
            canvas.setMinimumSize(200, 160)
        page.canvases.append(canvas)
        if toolbar:
            canvas.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            canvas.setAccessibleName(qt("qt.canvas_layout" if paper is not None else "qt.canvas_graph"))
            if placeholders:
                canvas.setAccessibleDescription(qt("qt.imported_empty_panel"))
            tools = self.plot_tools = PlotNavigation(canvas, page)
            tools.setIconSize(theme.icon_size(18))
            theme.plot_toolbar(tools)
            for nav_key in ("pan", "zoom"):
                nav_action = tools._actions.get(nav_key)
                if nav_action is not None:
                    nav_action.triggered.connect(lambda checked=False: self.exit_xy_region_mode() if checked else None)
        row = QWidget()
        line = QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        preview = canvas
        if paper is not None:
            preview = ImportedPaperPreview(canvas, paper) if imported_layout else PaperPreview(canvas, paper)
        if toolbar:
            if not isinstance(preview, ImportedPaperPreview):
                # Bubble guides need room beside the data even when both side panes are open.
                preview = FigureViewport(
                    preview, canvas, bubble_guides=paper is None and hasattr(figure, BUBBLE_ARTISTS),
                    fit_legend=paper is None and run is not None and bool(figure.axes) and (
                        run.method in {ancova_profile_plot.METHOD, mosaic_plot.METHOD, parallel_coordinates.METHOD, alluvial_plot.METHOD}
                        or bool(getattr(figure.axes[0], "_tramastat_ecdf_bands", ()))
                    ),
                )
            page.figure_view = preview
            preview.set_percent(self.figure_zoom if paper is None else self.layout_zoom)
        if toolbar and paper is not None and not imported_layout and reference and reference[0] == "layout":
            page.layout_view = LayoutView(preview)
            self.update_layout_view(page=page)
            page.layout_objects_split = QSplitter(Qt.Orientation.Horizontal)
            page.layout_objects_split.addWidget(page.layout_view)
            line.addWidget(page.layout_objects_split, 1)
        elif saved_layout and toolbar:
            page.layout_objects_split = QSplitter(Qt.Orientation.Horizontal)
            page.layout_objects_split.addWidget(preview)
            line.addWidget(page.layout_objects_split, 1)
        elif run is not None and run.method in (XY_METHOD, XY_ERRORS, replicate_traces.METHOD) and paper is None:
            page.xy_source_split = QSplitter(Qt.Orientation.Horizontal)
            page.xy_source_split.addWidget(preview)
            line.addWidget(page.xy_source_split, 1)
        else:
            line.addWidget(preview, 1)
        page.add(row, 1)
        if toolbar:
            tools.addSeparator()
            tools.configure_fit(layout=paper is not None and run is None, preview=preview)
            if paper is None:
                tools.fit_action.triggered.connect(lambda: self._apply_zoom(100))
            if tools.fit_action.isCheckable():
                tools.fit_action.toggled.connect(self.actions["fit_layout_page"].setChecked)
            tools.addAction(self.actions["plot_margins"])
            page.add(tools, 0)
        if run is not None:
            self.drawing.attach(page, canvas, tools if toolbar else None, run)
            self.insets.attach(page, canvas, tools if toolbar else None, run)
            if toolbar:
                from .label_drag import LabelDrag

                page.label_drag = LabelDrag(
                    canvas, records=lambda: (run.style or {}).get("observation_labels", []),
                    allowed=lambda: (self._graph_mouse_available(page, run)
                                     and (self.inspector is None or not self.inspector.has_draft)),
                    commit=lambda records: self._move_observation_label(run, records),
                )
                callbacks = canvas.callbacks
                press_cid = canvas.mpl_connect(
                    "button_press_event", lambda event: self._graph_format_click(event, page, run))
                # The figure keeps its callbacks when a new page takes over its canvas.
                canvas.destroyed.connect(lambda: callbacks.disconnect(press_cid))
        if reference is not None:
            self.table_move.attach(page, canvas, tools if toolbar else None, reference, figure)
        if run is not None and self.inspector_wanted and self.project.graph_format_problem(run) is None:
            self._open_inspector(run, canvas, line)
        return canvas  # No draw_idle(): showing the page resizes the canvas, which draws it once (SheetCanvas).

    def _graph_mouse_available(self, page, run):
        return (self.page is page and self.selected and self.selected[0] == "graph"
                and self.project.runs[self.selected[1]] is run and self.gallery is None
                and self.job is None and not self.table_move.active
                and not self.xy_region_active()
                and self.plot_tools is not None and not self.plot_tools.mode
                and not (self.drawing.controller and self.drawing.controller.mode)
                and not (self.insets.controller and self.insets.controller.mode))

    def _move_observation_label(self, run, records):
        from analisi.observation_labels import LABELS, translate_label_error

        try:
            changed = self.project.change_graph_style_option(run, LABELS, records, tr("label.move"))
        except ValueError as error:
            self.error(translate_label_error(error))
            return
        if changed:
            self._after_style_batch((run.uid,), tr("label.move"))

    def _xy_graph_context_actions(self, page):
        actions = []
        if getattr(page, "xy_region_selector", None) is not None and self.actions["select_xy_region"].isEnabled():
            actions.append(self.actions["select_xy_region"])
        if getattr(page, "xy_explorer", None) is not None and self.actions["inspect_xy_points"].isEnabled():
            actions.append(self.actions["inspect_xy_points"])
        return actions

    def _graph_format_click(self, event, page, run):
        def active():
            return self._graph_mouse_available(page, run)

        def can_open_xy_context():
            return (self.page is page and self.selected and self.selected[0] == "graph"
                    and self.project.runs[self.selected[1]] is run and self.gallery is None
                    and self.job is None and not self.table_move.active
                    and self.plot_tools is not None and not self.plot_tools.mode
                    and not (self.drawing.controller and self.drawing.controller.mode)
                    and not (self.insets.controller and self.insets.controller.mode))

        if event.button == 3 and can_open_xy_context() and getattr(page, "xy_region_selector", None) is not None:
            mouse = event.guiEvent
            if mouse is not None and hasattr(mouse, "globalPosition") and not self.actions["bubble_style"].isEnabled():
                position = mouse.globalPosition().toPoint()

                def open_xy_menu():
                    if not can_open_xy_context():
                        return
                    entries = self._xy_graph_context_actions(page)
                    if not entries:
                        return
                    menu = QMenu(page)
                    for act in entries:
                        menu.addAction(act)
                    menu.exec(position)
                    menu.deleteLater()

                QTimer.singleShot(0, page, open_xy_menu)
                return

        if not active():
            return
        from .legend import legend_at

        if event.button == 3 and self.actions["bubble_style"].isEnabled():
            from .bubble_style import categorical_legend_role

            mouse = event.guiEvent
            target = legend_at(event)
            if target and mouse is not None and hasattr(mouse, "globalPosition"):
                role = categorical_legend_role(event.canvas.figure, target[0])
                if role is not None:
                    position = mouse.globalPosition().toPoint()

                    def open_bubble_legend_menu():
                        if not active():
                            return
                        menu = QMenu(page)
                        formatting = menu.addAction(self.actions["format_legend"].text())
                        order = menu.addAction(tr("bubble.style.level_order.context"))
                        choice = menu.exec(position)
                        menu.deleteLater()
                        if active():
                            if choice is formatting:
                                self.format_legend(entry=target[1])
                            elif choice is order:
                                self.reorder_bubble_legend(run, role)

                    QTimer.singleShot(0, page, open_bubble_legend_menu)
            return
        if event.button == 3 and self.actions["format_grouped_bar"].isEnabled():
            mouse = event.guiEvent
            if mouse is not None and hasattr(mouse, "globalPosition") and legend_at(event) is None:
                matches = bars_at(event)
                if matches:
                    position, target = mouse.globalPosition().toPoint(), matches[0].key

                    def open_bar_menu():
                        if active():
                            menu = QMenu(page)
                            command = menu.addAction(self.actions["format_grouped_bar"].text())
                            clicked = menu.exec(position)
                            menu.deleteLater()
                            if clicked is command and active():
                                self.format_grouped_bar(target=target)

                    QTimer.singleShot(0, page, open_bar_menu)
            return
        if not event.dblclick or event.button != 1:
            return

        legend = legend_at(event) if self.actions["format_legend"].isEnabled() else None
        if legend is not None:
            QTimer.singleShot(0, page, lambda: self.format_legend(entry=legend[1]) if active() else None)
            return
        if (getattr(run.result, "figure", None) is not None
                and getattr(run.result.figure, "_trama_scatter_data", None) is not None
                and getattr(event.inaxes, "_trama_scatter_pair", None) is not None):
            return
        axis = axis_at(event, include_right=run.method in {XY_METHOD, GROUPED_GRAPH})
        if axis is None:
            return
        action = self.actions[f"format_axis_{axis}"]

        def open_format():
            if (not getattr(event, "_trama_source_selected", False) and active() and action.isEnabled()
                    and self.settle_graph_draft()):
                action.trigger()

        QTimer.singleShot(0, page, open_format)

    def fit_page(self):
        if self.selected and self.selected[0] == "graph":
            self._apply_zoom(100)
        else:
            self.fit_preview()

    def fit_preview(self):
        if self.plot_tools is not None and self.gallery is None and not self.busy():
            self.plot_tools.fit_action.trigger()

    def update_layout_view(self, *, page=None):
        if (view := getattr(page or self.page, "layout_view", None)) is not None:
            view.set_options(rulers=self.actions["layout_rulers"].isChecked(),
                             grid=self.actions["layout_page_grid"].isChecked(),
                             snap_grid=self.actions["layout_snap_grid"].isChecked())

    def update_layout_snap(self):
        snap_grid = self.actions["layout_snap_grid"].isChecked()
        snap_objects = self.actions["layout_snap_objects"].isChecked()
        try:
            save_preferences(config_path(), layout_snap_grid=snap_grid, layout_snap_objects=snap_objects)
        except OSError:
            pass
        self.update_layout_view()

    def adjust_plot_margins(self):
        if self.plot_tools is not None and self.gallery is None and not self.busy():
            self.plot_tools.configure_subplots()

    def switch_run_view(self, kind):
        if self.selected and self.selected[0] in {"result", "graph"} and not self.busy() and self.settle_graph_draft():
            self.open_sheet((kind, self.selected[1]))

    # == inspector =================================================================================
    def _open_inspector(self, run, canvas, line):
        from analisi.observation_labels import LABELS, has_label_offsets
        from .inspector import GraphInspector

        def closed():
            self.inspector_wanted = False
            self.dispose_inspector()

        project = self.project

        def commit(style):
            previous = run.style or {}
            label_edit = previous.get(LABELS) != style.get(LABELS) and (has_label_offsets(previous) or has_label_offsets(style))
            band_edit = xy_band_style_changed(previous, style) or (run.method == XY_ERRORS and previous != style)
            self.commit_style(run, style, project=project, record_history=run.method == GROUPED_GRAPH or label_edit or band_edit)

        self.inspector = GraphInspector(run, canvas, confirmed=lambda: run.style,
                                        commit=commit,
                                        closed=closed, element=self.inspector_element)
        line.addWidget(self.inspector)

    def dispose_inspector(self):
        inspector, self.inspector = self.inspector, None
        if inspector is not None:
            self.inspector_element = inspector._element_key
            inspector.dispose()
            inspector.hide()
            inspector.setParent(None)
            inspector.deleteLater()
            if self.page is not None:
                for canvas in self.page.canvases:
                    canvas.draw_idle()

    def toggle_inspector(self):
        if self.inspector is not None:
            self.inspector.cancel()
            return
        if self.busy() or not self.selected or self.selected[0] != "graph":
            return
        if self.xy_region_active():
            self.exit_xy_region_mode()
        problem = self.project.graph_format_problem(self.project.runs[self.selected[1]])
        if problem:
            self.error(problem)
            return
        self.inspector_wanted = True
        self.show_sheet(*self.selected)
        if self.inspector is not None:
            self.inspector.selector.setFocus()

    def commit_style(self, run, style, project=None, *, record_history=False):
        project = self.project if project is None else project  # The run's own project, never another tab's.
        project.commit_style(run, style, record_history=record_history)
        if project is self.project:
            self.update_title()
            self.update_actions()
            self.status(qt("qt.style_applied"))
        else:
            self._sync_tabs()

    def arrange_shapes(self):
        if self.drawing.can_arrange() and self.settle_graph_draft():
            self.drawing.arrange()

    def settle_graph_draft(self):
        """Before leaving the drawn style behind: apply or discard an Inspector draft, or stay."""
        label_drag = getattr(self.page, "label_drag", None)
        if label_drag is not None:
            label_drag.cancel()
        self.drawing.cancel()  # A pointer preview is never saved, exported or recalculated.
        self.table_move.cancel()
        self.insets.cancel()
        inspector = self.inspector
        if inspector is None or not inspector.has_draft:
            return True
        answer = QMessageBox.question(
            self, tr("graph.inspector.title"), qt("qt.inspector_draft"),
            QMessageBox.StandardButton.Apply | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel)
        if answer == QMessageBox.StandardButton.Apply:
            return inspector.apply()
        if answer == QMessageBox.StandardButton.Discard:
            inspector.discard()
            return True
        return False

    def _layout_page(self, index):
        layout = self.project.layouts[index]
        count = len(layout.panels)
        page = Page(layout.name, qt("qt.layout_one_panel") if count == 1 else tr("interface.layout_panels", count=count))
        page.command(self.actions["edit_layout"])
        if layout.empty_panels:
            page.command(self.actions["place_layout_graph"])
        if layout.graph_links or any(ref is not None for ref in layout.panels):
            page.command(self.actions["layout_go_origin"])
        page.command(self.actions["layout_objects"])
        page.command(self.actions["linked_table"])
        page.command(self.actions["linked_table_move"])
        page.finish_actions()
        self._stale(page, self.project.layout_runs(layout))
        for problem in self.project.layout_link_issues(layout):
            page.notice(problem)
        figure = self.project.layout_figure(layout, show_empty=True)
        if figure is None:
            page.notice(qt("qt.layout_missing"))
            page.layout_.addStretch(1)
        else:
            self.layout_figure = figure
            canvas = self._canvas(page, figure, paper=figure.get_size_inches(), reference=("layout", index))
            axes = {axis: int(axis.get_gid().rsplit("-", 1)[1]) for axis in figure.axes
                    if (axis.get_gid() or "").startswith(("layout-slot-", "layout-panel-"))}
            project = self.project

            def active():
                return (self.project is project and self.selected == ("layout", index) and self.job is None
                        and self.gallery is None and self.page is page and not self.table_move.active
                        and self.plot_tools is not None and not self.plot_tools.mode
                        and not project.sheet_locked(("layout", index)))

            def snap_options():
                return (self.actions["layout_snap_grid"].isChecked(),
                        self.actions["layout_snap_objects"].isChecked())

            def guide_changed(guides):
                if (view := getattr(page, "layout_view", None)) is not None:
                    view.set_snap_guides(guides)

            page.layout_selection = LayoutSelection(
                canvas, layout, axes, active, self.update_layout_arrangement_actions,
                self.move_layout_selection, self.resize_layout_selection,
                snap_options=snap_options, guide_changed=guide_changed,
            )
            def open_panel(event):
                if not event.dblclick or event.button != 1 or event.inaxes not in axes or not active():
                    return
                slot = axes[event.inaxes]
                page.layout_selection.select((slot,))
                if (layout.arrangement.picture(slot) and layout.graph_link(slot) is None
                        and self.actions["layout_position"].isEnabled()):
                    self.edit_layout_geometry()
                else:
                    self.place_layout_graph(slot)

            canvas.mpl_connect("button_press_event", open_panel)
            slots = {axis: slot for axis, slot in axes.items() if slot not in layout.arrangement.locked}
            if slots:
                def resolve_graph(identifier):
                    if not active() or self.project.layouts[index] is not layout:
                        return None
                    return next((run.reference for run in project.layout_candidates() if run.uid == identifier), None)

                # Hold the filter for the lifetime of the canvas.
                canvas.layout_drop = LayoutDrop(canvas, self.navigator, lambda point: slots.get(canvas.inaxes(point)),
                                                resolve_graph,
                                                lambda slot, graph: self._assign_layout_graph(index, slot, graph))
            if hasattr(page, "layout_objects_split"):
                from .layout_objects import LayoutObjectsDockController

                page.layout_objects_dock = LayoutObjectsDockController(
                    self, page, page.layout_objects_split, layout_index=index
                )
        return page

    def _stale(self, page, runs):
        failures = [run.calculation_error for run in runs if run.calculation_error]
        if failures:
            page.notice(qt("qt.stale", error="; ".join(dict.fromkeys(failures))))

    def _imported_graph_actions(self, page, run):
        if run.method == SAVED_EDITABLE_GRAPH or linked_curve_view(run):
            page.button(ui("Edit graph data"), lambda: self.open_sheet(("data", run.title)),
                        primary=True, icon="table")
        if (related := paired_graph_index(run, self.project.runs)) is not None:
            label = "Open editable graph" if run.method == SAVED_BINARY_GRAPH else "View original"
            page.button(ui(label), lambda: self.open_sheet(("graph", related)), icon="chart-line")

    def _imported_layout_actions(self, page, run, index):
        positioned = run.options.get(ZIP_LAYOUT, {})
        if positioned.get("placeholders"):
            page.command(self.actions["place_layout_graph"])
        if positioned.get("panels"):
            page.command(self.actions["replace_layout_graph"])
        if positioned.get("panels") or positioned.get("placeholders"):
            page.command(self.actions["layout_position"])
            page.command(self.actions["insert_layout_text"])
        if run.result is not None and run.result.figure is not None:
            page.command(self.actions["layout_objects"])
        graphs = self.project.layout_panel_graphs(run)
        panels = run.options.get(LEGACY_EDITABLE_PANELS)
        if self.project.imported_vector_format(run) == "emf":
            if isinstance(panels, list) and panels:
                button = page.button(ui("Edit panel…"), lambda: self.edit_imported_panel(index),
                                     icon="sliders-horizontal")
                button.setObjectName("importedPanelGeometry")
            if graphs or run.options.get(LEGACY_PANEL_EDITS):
                page.button(tr("layout.export_current_emf"), lambda: self.export_current_layout_emf(run), icon="upload")
        entries = layout_panel_sources(run, graphs)
        if not entries:
            return
        choice = QComboBox()
        choice.setAccessibleName(ui("Edit panel data…"))
        choice.setObjectName("importedPanelSource")
        choice.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        choice.setMinimumContentsLength(18)
        for caption, table in entries:
            choice.addItem(caption, table)
        page.actions_row.addWidget(choice)
        page.button(ui("Edit panel data…"), lambda: self.open_sheet(("data", choice.currentData())),
                    primary=True, icon="table")

    def result_table_spec(self, run, title, frame):
        """Share labels, cell values and display options between Qt grids and family printing."""
        formatters = ({"Threshold": threshold_text} if threshold_text and run.method == "ROC curve"
                      and title == "Diagnostic thresholds" else None)
        if run.method == "Multiple regression" and title == "Lack of fit on replicates":
            from analisi.ols_diagnostics import show_component, show_note
            formatters = {"Component": show_component, "Note": show_note}
        if run.method == "Multiple regression" and title in ols_compare.SHEET_KEYS:
            formatters = ols_compare.formatters(title) or formatters
        if run.method == "Kaplan–Meier survival":
            from analisi.weighted_logrank import cell_formatters
            formatters = cell_formatters(title) or formatters
        if run.method in KMEANS_METHODS and title == FIT_DIAGNOSTICS_TABLE:
            formatters = {FIT_REASON: ui, FIT_SOURCE: ui}
        backgrounds = self.project.tables[run.title].result_backgrounds.get(run.slot, {}).get(title, {})
        if run.method == ROSNER_ESD:
            from .rosner_esd_dialog import backgrounds as rosner_backgrounds
            backgrounds = {**rosner_backgrounds(frame), **backgrounds}
        number_formats = self.project.tables[run.title].result_number_formats.get(run.slot, {}).get(title, {})
        text_styles = self.project.tables[run.title].result_text_styles.get(run.slot, {}).get(title)
        conditional_rules = self.project.tables[run.title].result_conditional_formats.get(run.slot, ())
        caption, headers = result_labels(run.method, title, frame)
        return caption, result_cells(run.method, title, frame), dict(
            formatters=formatters, backgrounds=backgrounds, number_formats=number_formats,
            text_styles=text_styles, header_labels=headers,
            cell_labels=linear_result_labels.cell_labels(title) if run.method == "Linear regression" else None,
            result_display=result_display.renderer(run.method, run.options, table=title),
            conditional_rules=conditional_rules, analysis_id=run.uid, table_key=title)

    def _run_page(self, kind, index):
        run = self.project.runs[index]
        result = run.result
        subtitle = ui(run.notes) if run.notes else (tr("command.analysis_results") if kind == "result" else tr("ribbon.graph"))
        if kind == "result" and run.method == KMEANS_SELECTION and run.notes:
            subtitle = qt("qt.kmeans_imported_settings")
            if result is not None:
                source = result.tables["Selection"]["Value"].get("Result source")
                subtitle = qt("qt.kmeans_imported_partitions"
                              if source in ("Saved partitions", "Saved partitions and Gap statistics")
                              else "qt.kmeans_imported_recalculated")
        if kind == "result" and result is not None and run.method == "Repeated measures ANOVA":
            fitted = rm_sphericity_dialog.result_caption(run.options, result.tables)
            if fitted:
                subtitle = f"{subtitle}\n{fitted}" if run.notes else fitted
        page = Page(self.project.sheet_title((kind, index)), subtitle)
        pca_page = kind in {"graph", "result"} and run.method == PCA
        imported_pca_input = (pca_page and run.source is None
                              and self.project.tables[run.title].table_format == "Imported result snapshot")
        if kind == "graph" and (run.method in {SAVED_BINARY_GRAPH, SAVED_EDITABLE_GRAPH} or linked_curve_view(run)
                                or (run.method == SAVED_XY and SAVED_AXES in run.options)):
            self._imported_graph_actions(page, run)
        elif kind == "graph" and run.method == SAVED_XY and not SOURCE_XY.isdisjoint(run.options):
            button = page.button(ui("Edit graph data"), lambda: self.open_sheet(("data", run.title)),
                                 primary=True, icon="table")
            button.setObjectName("importedGraphSource")
        elif kind == "saved-layout":
            self._imported_layout_actions(page, run, index)
        if kind == "graph" and run.method not in LEGACY_GRAPH_METHODS:
            page.command(self.actions["annotations"]).setText(tr("annotation.button"))
            page.command(self.actions["draw"]).setText(tr("shape.button"))
            page.command(self.actions["linked_table"])
            page.command(self.actions["linked_table_move"])
        if kind == "graph":
            if result is not None and result.figure is not None and _confidence_overlay_field(run) is not None:
                page.command(self.actions["format_confidence_overlays"])
            if result is not None and result.figure is not None and describe_bubble_artists(result.figure):
                page.command(self.actions["bubble_style"])
            if result is not None and result.figure is not None and getattr(result.figure, "_trama_scatter_data", None):
                from analisi.scatter_matrix import scatter_text

                page.scatter_zoom_action = QAction(scatter_text("zoom_action"), page)
                page.command(page.scatter_zoom_action)
            if result is not None and result.figure is not None and getattr(result.figure, "_trama_missing_data", None):
                page.missing_detail_action = QAction(tr("missing_patterns.detail.graph_action"), page)
                page.command(page.missing_detail_action)
            if result is not None and result.figure is not None and getattr(result.figure, alluvial_plot.ATTR_DATA, None):
                page.alluvial_show_rows_action = QAction(tr("alluvial.select.show_rows"), page)
                page.command(page.alluvial_show_rows_action)
            if result is not None and result.figure is not None and getattr(result.figure, set_intersections.ATTR_DATA, None):
                page.set_intersections_show_rows_action = QAction(tr("set_intersections.select.show_rows"), page)
                page.command(page.set_intersections_show_rows_action)
            if result is not None and result.figure is not None and getattr(result.figure, calendar_heatmap.ATTR_DATA, None):
                page.calendar_show_rows_action = QAction(tr("calendar_heatmap.select.show_rows"), page)
                page.command(page.calendar_show_rows_action)
            if result is not None and result.figure is not None and getattr(result.figure, marginal_scatter.ATTR_DATA, None):
                page.marginal_show_rows_action = QAction(tr("marginal_scatter.select.show_rows"), page)
                page.command(page.marginal_show_rows_action)
            if result is not None and result.figure is not None and getattr(result.figure, dumbbell_plot.ATTR_DATA, None):
                page.dumbbell_show_row_action = QAction(tr("dumbbell.select.show_row"), page)
                page.command(page.dumbbell_show_row_action)
            if result is not None and result.figure is not None and getattr(result.figure, ternary_plot.ATTR_DATA, None):
                page.ternary_go_action = QAction(tr("ternary.select.go"), page)
                page.command(page.ternary_go_action)
            if result is not None and result.figure is not None and getattr(result.figure, control_chart_plot.ATTR_DATA, None):
                page.control_chart_rows_action = QAction(tr("spc.select.show_rows"), page)
                page.command(page.control_chart_rows_action)
            if (result is not None and result.figure is not None
                    and (getattr(result.figure, gage_rr_plot.ATTR_DATA, None) or {}).get("method")
                    in gage_rr_plot.SELECTABLE):
                page.gage_rr_rows_action = QAction(tr("grr.select.show_rows"), page)
                page.command(page.gage_rr_rows_action)
            if result is not None and result.figure is not None and getattr(result.figure, pcoa_plot.ATTR_DATA, None):
                page.pcoa_rows_action = QAction(tr("pcoa.select.show_rows"), page)
                page.command(page.pcoa_rows_action)
                if run.method == pcoa_plot.ORDINATION_METHOD:
                    page.pcoa_axes_action = QAction(tr("pcoa.select.axes"), page)
                    page.command(page.pcoa_axes_action)
            if result is not None and result.figure is not None and getattr(result.figure, lda_plot.ATTR_DATA, None):
                page.lda_row_action = QAction(tr("lda.select.show_rows"), page)
                page.command(page.lda_row_action)
            if (result is not None and result.figure is not None
                    and any(hasattr(axis, PLOT_POINTS) or hasattr(axis, PLOT_CELLS) for axis in result.figure.axes)):
                page.assignment_row_action = QAction(qt("qt.cluster_show_source"), page)
                if any(isinstance(getattr(axis, PLOT_CELLS, None), DistanceCells) for axis in result.figure.axes):
                    page.assignment_row_action.setMenu(QMenu(page))
                page.command(page.assignment_row_action)
            if result is not None and result.figure is not None and has_explorable_dendrogram(result.figure):
                page.command(self.actions["explore_dendrogram_branch"])
            page.command(self.actions["inspector"])
        elif kind == "result":
            page.command(self.actions["analyze_result"])
            if partition_source_table(result) is not None:
                page.command(self.actions["kmeans_assignment_plot"])
            if run.source is None:
                page.command(self.actions["change_input"])
            if (run.method == missing_patterns.METHOD and result is not None
                    and missing_patterns.PATTERNS_SHEET in result.tables):
                page.missing_detail_action = QAction(tr("missing_patterns.detail.action"), page)
                page.command(page.missing_detail_action)
            if (run.method == alluvial_plot.METHOD and result is not None
                    and alluvial_plot.PATHS_SHEET in result.tables):
                page.alluvial_show_rows_action = QAction(tr("alluvial.select.show_rows"), page)
                page.command(page.alluvial_show_rows_action)
            if (run.method == set_intersections.METHOD and result is not None
                    and set_intersections.INTERSECTIONS_SHEET in result.tables):
                page.set_intersections_show_rows_action = QAction(tr("set_intersections.select.show_rows"), page)
                page.command(page.set_intersections_show_rows_action)
            if (run.method == calendar_heatmap.METHOD and result is not None
                    and calendar_heatmap.DAYS_SHEET in result.tables):
                page.calendar_show_rows_action = QAction(tr("calendar_heatmap.select.show_rows"), page)
                page.command(page.calendar_show_rows_action)
            if (run.method == marginal_scatter.METHOD and result is not None
                    and marginal_scatter.X_BINS_SHEET in result.tables):
                page.marginal_show_rows_action = QAction(tr("marginal_scatter.select.show_rows"), page)
                page.command(page.marginal_show_rows_action)
            if (run.method == dumbbell_plot.METHOD and result is not None
                    and dumbbell_plot.PAIRS_SHEET in result.tables):
                page.dumbbell_show_row_action = QAction(tr("dumbbell.select.show_row"), page)
                page.command(page.dumbbell_show_row_action)
            if (run.method == ternary_plot.METHOD and result is not None
                    and ternary_plot.COORDINATES_SHEET in result.tables):
                page.ternary_go_action = QAction(tr("ternary.select.go"), page)
                page.command(page.ternary_go_action)
            if run.method == ROSNER_ESD and result is not None:
                page.rosner_source_action = QAction(tr("rosner.action.source"), page)
                page.command(page.rosner_source_action)
            if run.method == control_chart.METHOD and result is not None:
                page.control_chart_rows_action = QAction(tr("spc.select.show_rows"), page)
                page.command(page.control_chart_rows_action)
            if run.method == gage_rr.METHOD and result is not None:
                page.gage_rr_rows_action = QAction(tr("grr.select.show_rows"), page)
                page.command(page.gage_rr_rows_action)
            if run.method == process_capability.METHOD and result is not None:
                page.process_capability_rows_action = QAction(tr("pcap.select.show_rows"), page)
                page.command(page.process_capability_rows_action)
            if run.method == pcoa.METHOD and result is not None:
                page.pcoa_rows_action = QAction(tr("pcoa.select.show_rows"), page)
                page.command(page.pcoa_rows_action)
            if run.method in (lda.METHOD, qda.METHOD, rda.METHOD) and result is not None:
                page.lda_row_action = QAction(tr("lda.select.show_rows"), page)
                page.command(page.lda_row_action)
            if run.method == kmedoids.METHOD and result is not None:
                page.kmedoids_rows_action = QAction(tr("kmedoids.select.show_rows"), page)
                page.command(page.kmedoids_rows_action)
            if run.method == pivot_table.METHOD and result is not None:
                page.pivot_rows_action = QAction(tr("pivot.rows.action"), page)
                page.command(page.pivot_rows_action)
        if pca_page and run.source is not None:
            page.command(self.actions["source_analysis"])
        elif imported_pca_input:
            page.command(self.actions["family_data"])
        page.finish_actions(graph_inspector=self.actions["inspector"] if kind == "graph" else None)
        if (kind == "saved-layout" and result is not None
                and editable_positioned_slots(run.options.get(ZIP_LAYOUT), occupied=False)
                and not self.project.sheet_locked((kind, index)) and self.project.imported_layout_candidates()):
            page.add(self.layout_hint("qt.imported_layout_click_hint", page), 0)
        if run.source is not None:
            source = next((other for other in self.project.runs if other.uid == run.source.analysis_id), None)
            name = source.name if source is not None else tr("chain.missing_source")
            table = result_labels(source.method, run.source.table)[0] if source is not None else run.source.table
            caption = QLabel(tr("chain.input_label", analysis=name, table=table))
            caption.setObjectName("muted")
            caption.setWordWrap(True)
            page.add(caption, 0)
        elif imported_pca_input:
            page.notice(qt("qt.pca_imported_input_copy")).setObjectName("contextHint")
        self._stale(page, [run])
        if self.project.frozen(run):
            page.notice(qt("qt.sheet_frozen_notice"))
        if result is None:
            text = qt("qt.running", method=method_label(run.method)) if self.job is not None else qt("qt.not_calculated")
            page.notice(text)
            page.layout_.addStretch(1)
            return page
        if result.style_warning:
            page.notice(result.style_warning)
        for notice in result.notices:
            if run.method == replicate_traces.METHOD:
                from .replicate_traces_dialog import notice as replicate_notice
                page.notice(replicate_notice(notice))
                continue
            page.notice(gage_rr_labels.notice(notice) if run.method == "Measurement system study (Gage R&R)"
                        else ui(notice))
        if kind == "result":
            if run.method == "Repeated measures ANOVA":
                hint = rm_sphericity_dialog.result_hint(result.tables)
                if hint:
                    page.notice(hint).setObjectName("contextHint")
            results = ResultTabs()
            self.result_tabs = results.tabs
            for title, frame in result.tables.items():
                caption, cells, options = self.result_table_spec(run, title, frame)
                view = FrameView(cells, host=self, **options)
                if self.table_font != ("", None) or self.table_zoom != 100:
                    set_table_appearance(view, self.table_font, self.table_zoom)
                self.text_format.watch(view)
                self.frozen_panes.attach(view, (kind, index), table=title)
                results.add_table(view, caption)
            with QSignalBlocker(self.status_results):
                self.status_results.clear()
                self.status_results.addItems([results.tabs.tabText(i) for i in range(results.tabs.count())])
            def result_position():
                if self.result_tabs is results.tabs and results.tabs.currentIndex() >= 0:
                    self.status_results.setCurrentIndex(results.tabs.currentIndex())
                    self.status_results.setToolTip(results.tabs.tabText(results.tabs.currentIndex()))
                    self._sync_result_table_commands()
            results.tabs.currentChanged.connect(result_position)
            result_position()
            if run.method == missing_patterns.METHOD:
                self._attach_missing_patterns_result_interactions(page, results, run)
            if run.method == alluvial_plot.METHOD:
                self._attach_alluvial_plot_result_interactions(page, results, run)
            if run.method == set_intersections.METHOD:
                self._attach_set_intersections_result_interactions(page, results, run)
            if run.method == calendar_heatmap.METHOD:
                from .calendar_heatmap import attach_result_interactions as attach_calendar_results
                attach_calendar_results(self, page, results, run)
            if run.method == marginal_scatter.METHOD:
                from .marginal_scatter import attach_result_interactions as attach_marginal_results
                attach_marginal_results(self, page, results, run)
            if run.method == dumbbell_plot.METHOD:
                from .dumbbell_plot import attach_result_interactions as attach_dumbbell_results
                attach_dumbbell_results(self, page, results, run)
            if run.method == ternary_plot.METHOD:
                from .ternary_plot import attach_result_interactions as attach_ternary_results
                attach_ternary_results(self, page, results, run)
            if run.method == control_chart.METHOD and hasattr(page, "control_chart_rows_action"):
                from .control_chart import attach_result_interactions
                attach_result_interactions(self, page, results, run)
            if run.method == gage_rr.METHOD and hasattr(page, "gage_rr_rows_action"):
                from .gage_rr import attach_result_interactions as attach_gage_results
                attach_gage_results(self, page, results, run)
            if run.method == process_capability.METHOD and hasattr(page, "process_capability_rows_action"):
                from .process_capability import attach_result_interactions as attach_capability_results
                attach_capability_results(self, page, results, run)
            if run.method == pcoa.METHOD and hasattr(page, "pcoa_rows_action"):
                from .pcoa import attach_result_interactions as attach_pcoa_results
                attach_pcoa_results(self, page, results, run)
            if run.method in (lda.METHOD, qda.METHOD, rda.METHOD) and hasattr(page, "lda_row_action"):
                from .lda import attach_result_interactions as attach_lda_results
                attach_lda_results(self, page, results, run)
            if run.method == kmedoids.METHOD and hasattr(page, "kmedoids_rows_action"):
                from .kmedoids import attach_result_interactions as attach_kmedoids_results
                attach_kmedoids_results(self, page, results, run)
            if run.method == pivot_table.METHOD and hasattr(page, "pivot_rows_action"):
                from .pivot_table import attach_result_interactions as attach_pivot_results
                attach_pivot_results(self, page, results, run)
            if run.method == ROSNER_ESD and hasattr(page, "rosner_source_action"):
                from .rosner_esd_dialog import open_source
                page.rosner_source_action.triggered.connect(lambda _checked=False, run=run: open_source(self, run))
                for index in range(results.tabs.count()):
                    view = results.tabs.widget(index)
                    if view is not None and hasattr(view, "doubleClicked"):
                        view.doubleClicked.connect(lambda _index, run=run: open_source(self, run))
            page.add(results, 1)
        elif result.figure is not None:
            try:
                from analisi.pairwise_graph import pairwise_warning
                warning = pairwise_warning(result.figure)
            except Exception:  # pragma: no cover
                warning = None
            if warning:
                page.notice(warning)
            if result.figure.axes and confidence_ellipses_hidden(result.figure.axes[0]):
                page.notice(qt("qt.ellipse_scale_note"))
            paper = imported_paper(run)
            saved_layout = kind == "saved-layout"
            reference = (kind, index) if kind == "graph" and run.method not in LEGACY_GRAPH_METHODS else None
            empty = imported_placeholders(run) if saved_layout else ()
            occupied = imported_graph_panels(run) if saved_layout else ()
            canvas = self._canvas(page, result.figure, run=run if kind == "graph" else None,
                         paper=paper if paper is not None or not saved_layout else result.figure.get_size_inches(),
                         imported_layout=saved_layout and paper is not None, reference=reference,
                         placeholders=empty, saved_layout=saved_layout)
            if kind == "graph" and run.method in (XY_METHOD, XY_ERRORS, replicate_traces.METHOD):
                # The traces per replicate carry the native XY point metadata: the same explorer and source sheet.
                from .xy_point_explorer import PointExplorer, can_explore
                from .xy_region_selection import XYRegionSelector, can_select_region, region_unavailable_reason
                from .xy_source_dock import XYSourceDockController

                if can_explore(result.figure):
                    self.plot_tools.insertAction(self.actions["plot_margins"], self.actions["inspect_xy_points"])
                    page.xy_explorer = page.add(PointExplorer(self, page, canvas, run), 0)
                self.plot_tools.insertAction(self.actions["plot_margins"], self.actions["select_xy_region"])
                if can_select_region(result.figure, method=run.method):
                    page.xy_region_selector = page.add(XYRegionSelector(self, page, canvas, run), 0)
                else:
                    page.xy_region_unavailable = region_unavailable_reason(result.figure, method=run.method)
                if hasattr(page, "xy_source_split"):
                    self.plot_tools.insertAction(self.actions["plot_margins"], self.actions["xy_source_sheet"])
                    banner = page.add(QLabel(), 0)
                    banner.setObjectName("infoBanner")
                    banner.setTextFormat(Qt.TextFormat.PlainText)
                    banner.setWordWrap(True)
                    banner.hide()
                    page.xy_source_banner = banner
                    page.xy_source_dock = XYSourceDockController(
                        self, page, page.xy_source_split, page.figure_view, canvas, run
                    )
            if kind == "graph" and getattr(result.figure, "_trama_scatter_data", None):
                self._attach_scatter_matrix_interactions(page, canvas, run)
            if kind == "graph" and getattr(result.figure, "_trama_missing_data", None):
                self._attach_missing_patterns_graph_interactions(page, canvas, run)
            if kind == "graph" and getattr(result.figure, parallel_coordinates.ATTR_DATA, None):
                self._attach_parallel_coordinates_interactions(page, canvas, run)
            if kind == "graph" and getattr(result.figure, mosaic_plot.ATTR_DATA, None):
                self._attach_mosaic_plot_interactions(page, canvas, run)
            if kind == "graph" and getattr(result.figure, alluvial_plot.ATTR_DATA, None):
                self._attach_alluvial_plot_interactions(page, canvas, run)
            if kind == "graph" and getattr(result.figure, set_intersections.ATTR_DATA, None):
                self._attach_set_intersections_interactions(page, canvas, run)
            if kind == "graph" and getattr(result.figure, calendar_heatmap.ATTR_DATA, None):
                from .calendar_heatmap import attach_graph_interactions as attach_calendar_graph
                attach_calendar_graph(self, page, canvas, run)
            if kind == "graph" and getattr(result.figure, marginal_scatter.ATTR_DATA, None):
                from .marginal_scatter import attach_graph_interactions as attach_marginal_graph
                attach_marginal_graph(self, page, canvas, run)
            if kind == "graph" and getattr(result.figure, dumbbell_plot.ATTR_DATA, None):
                from .dumbbell_plot import attach_graph_interactions as attach_dumbbell_graph
                attach_dumbbell_graph(self, page, canvas, run)
            if kind == "graph" and getattr(result.figure, ternary_plot.ATTR_DATA, None):
                from .ternary_plot import attach_graph_interactions as attach_ternary_graph
                attach_ternary_graph(self, page, canvas, run)
            if kind == "graph" and getattr(result.figure, ridgeline_plot.ATTR_DATA, None):
                self._attach_ridgeline_plot_interactions(page, canvas, run)
            if kind == "graph" and getattr(result.figure, control_chart_plot.ATTR_DATA, None):
                from .control_chart import attach_graph_interactions
                attach_graph_interactions(self, page, canvas, run)
            if kind == "graph" and getattr(result.figure, gage_rr_plot.ATTR_DATA, None):
                from .gage_rr import attach_graph_interactions as attach_gage_graph
                attach_gage_graph(self, page, canvas, run)
            if kind == "graph" and getattr(result.figure, pcoa_plot.ATTR_DATA, None):
                from .pcoa import attach_graph_interactions as attach_pcoa_graph
                attach_pcoa_graph(self, page, canvas, run)
            if kind == "graph" and getattr(result.figure, lda_plot.ATTR_DATA, None):
                from .lda import attach_graph_interactions as attach_lda_graph
                attach_lda_graph(self, page, canvas, run)
            if kind == "graph" and hasattr(page, "assignment_row_action"):
                from .cluster_point_navigation import attach_graph_interactions
                attach_graph_interactions(self, page, canvas, run)
            if kind == "graph" and has_explorable_dendrogram(result.figure):
                from .dendrogram_branch import attach_graph_interactions as attach_dendrogram_branch
                attach_dendrogram_branch(self, page, canvas, run)
            if empty or occupied:
                self._connect_imported_layout_panels(page, canvas, run, index, occupied, empty)
            if saved_layout and hasattr(page, "layout_objects_split"):
                from .layout_objects import LayoutObjectsDockController

                page.layout_objects_dock = LayoutObjectsDockController(
                    self, page, page.layout_objects_split, imported_run=run
                )
        else:
            page.notice(qt("qt.not_calculated"))
            page.layout_.addStretch(1)
        return page

    def xy_region_active(self):
        region = getattr(self.page, "xy_region_selector", None)
        return region is not None and region.active

    def exit_xy_region_mode(self, *, focus_canvas=False):
        region = getattr(self.page, "xy_region_selector", None)
        if region is not None and region.active:
            region.open_panel(False, focus=focus_canvas)
        if "select_xy_region" in self.actions:
            self.actions["select_xy_region"].setChecked(False)

    def toggle_xy_region(self):
        region = getattr(self.page, "xy_region_selector", None)
        action = self.actions["select_xy_region"]
        if region is None:
            reason = getattr(self.page, "xy_region_unavailable", None) or qt("qt.xy_region_unavailable_chart")
            self.status(reason)
            action.setChecked(False)
            return
        if not action.isEnabled():
            action.setChecked(region.active)
            return
        if region.active:
            self.exit_xy_region_mode(focus_canvas=True)
            return
        if not self.settle_graph_draft():
            action.setChecked(False)
            return
        if self.inspector is not None:
            self.inspector_wanted = False
            self.dispose_inspector()
        if self.drawing.controller is not None and self.drawing.controller.mode is not None:
            self.drawing.start(None)
        if self.insets.controller is not None and self.insets.controller.mode is not None:
            self.insets.controller.set_mode(None)
        if self.table_move.active:
            self.table_move.start(False)
        if self.plot_tools is not None and self.plot_tools.mode:
            if self.plot_tools.mode.name == "PAN":
                self.plot_tools.pan()
            else:
                self.plot_tools.zoom()
        explorer = getattr(self.page, "xy_explorer", None)
        if explorer is not None and not explorer.isHidden():
            explorer.open_panel(False)
            self.actions["inspect_xy_points"].setChecked(False)
        region.open_panel(True, focus=True)
        action.setChecked(True)

    def toggle_xy_points(self):
        explorer = getattr(self.page, "xy_explorer", None)
        if explorer is not None and self.actions["inspect_xy_points"].isEnabled():
            opening = explorer.isHidden()
            if opening and self.xy_region_active():
                self.exit_xy_region_mode()
            explorer.open_panel(opening, focus=True)
            self.actions["inspect_xy_points"].setChecked(opening)

    def toggle_xy_source_sheet(self):
        dock = getattr(self.page, "xy_source_dock", None)
        if dock is None:
            return
        if not dock.can_open:
            if dock.unavailable_reason:
                self.status(dock.unavailable_reason)
            self.actions["xy_source_sheet"].setChecked(False)
            return
        if self.actions["xy_source_sheet"].isEnabled():
            dock.open_panel(not dock.is_open, focus=True)

    def explore_dendrogram_branch(self):
        controller = getattr(self.page, "dendrogram_branch", None)
        if controller is not None and self.actions["explore_dendrogram_branch"].isEnabled():
            controller.open_for_current()

    def toggle_layout_objects(self):
        dock = getattr(self.page, "layout_objects_dock", None)
        if dock is not None and self.actions["layout_objects"].isEnabled():
            dock.open_panel(not dock.is_open, focus=True)

    def _attach_scatter_matrix_interactions(self, page, canvas, run):
        from analisi.scatter_matrix import scatter_text
        from analisi.scatter_selection import selection_text
        from .scatter_matrix_zoom import ScatterPanelDialog, scatter_pair_entries

        figure = canvas.figure
        scatter_data = getattr(figure, "_trama_scatter_data", None)
        pairs = scatter_pair_entries(figure)
        if not scatter_data or not pairs:
            return

        banner_widget = QWidget()
        banner_row = QHBoxLayout(banner_widget)
        banner_row.setContentsMargins(0, 0, 0, 0)
        banner_row.setSpacing(6)
        selection_label = QLabel()
        selection_label.setObjectName("infoBanner")
        selection_label.setWordWrap(True)
        selection_label.setTextFormat(Qt.TextFormat.PlainText)
        banner_row.addWidget(selection_label, 1)
        clear_btn = QPushButton(theme.icon("x", None, 16), selection_text("clear_selection"))
        clear_btn.setObjectName("scatterMatrixClearSelection")
        clear_btn.setAutoDefault(False)
        clear_btn.clicked.connect(lambda _checked=False: (
            self.scatter_selection.clear_selection(self.project, run),
            self.scatter_selection.sync_matrix_page(self, page, canvas, run, redraw=True),
        ))
        banner_row.addWidget(clear_btn)
        banner_widget.hide()
        page.add(banner_widget, 0)
        page.scatter_selection_banner = banner_widget
        page.scatter_selection_label = selection_label
        page.scatter_selection_clear_btn = clear_btn
        self.scatter_selection.sync_matrix_page(self, page, canvas, run, redraw=False)

        tools = self.plot_tools
        pair_combo = QComboBox()
        pair_combo.setObjectName("scatterZoomPair")
        pair_combo.setAccessibleName(scatter_text("zoom_pair_label"))
        for r_idx, c_idx, y_name, x_name in pairs:
            pair_combo.addItem(f"{y_name} vs {x_name}", (r_idx, c_idx))
        if tools is not None:
            tools.addSeparator()
            tools.addWidget(pair_combo)
        page.scatter_pair_combo = pair_combo

        def active():
            return (self.page is page and self.selected and self.selected[0] == "graph"
                    and self.project.runs[self.selected[1]] is run and self.gallery is None
                    and self.job is None and not self.table_move.active
                    and (self.plot_tools is None or not self.plot_tools.mode)
                    and not (self.drawing.controller and self.drawing.controller.mode)
                    and not (self.insets.controller and self.insets.controller.mode))

        def open_zoom(row_idx=None, col_idx=None):
            if not active() and row_idx is None:
                return
            if row_idx is None or col_idx is None:
                selected = pair_combo.currentData()
                if not selected:
                    return
                row_idx, col_idx = selected
            else:
                idx = pair_combo.findData((row_idx, col_idx))
                if idx >= 0:
                    pair_combo.setCurrentIndex(idx)
            dialog = ScatterPanelDialog(
                self,
                scatter_data,
                row_idx,
                col_idx,
                shortcuts_callback=self.show_shortcuts,
                selection_controller=self.scatter_selection,
                run=run,
                project=self.project,
            )
            try:
                dialog.exec()
            finally:
                dialog.deleteLater()
            if self.page is page:
                self.scatter_selection.sync_matrix_page(self, page, canvas, run, redraw=True)
                canvas.setFocus()

        if hasattr(page, "scatter_zoom_action"):
            page.scatter_zoom_action.triggered.connect(lambda _checked=False: open_zoom())

        def on_press(event):
            if event.button != 1 or not active():
                return
            pair = getattr(event.inaxes, "_trama_scatter_pair", None)
            if pair is None:
                return
            QTimer.singleShot(0, page, lambda p=pair: open_zoom(*p) if active() else None)

        def on_key(event):
            if event.key in {"enter", "return"} and active():
                QTimer.singleShot(0, page, lambda: open_zoom() if active() else None)

        press_cid = canvas.mpl_connect("button_press_event", on_press)
        key_cid = canvas.mpl_connect("key_press_event", on_key)
        callbacks = canvas.figure._canvas_callbacks
        canvas.destroyed.connect(lambda: callbacks.disconnect(press_cid))
        canvas.destroyed.connect(lambda: callbacks.disconnect(key_cid))

    def _open_missing_pattern_detail(self, run, pattern_index=0):
        from .missing_patterns_dialog import MissingPatternDetailDialog

        result = run.result
        if result is None:
            return
        meta = None
        if missing_patterns.PATTERNS_SHEET in result.tables:
            meta = result.tables[missing_patterns.PATTERNS_SHEET].attrs.get("missing_patterns_meta")
        if meta is None and result.figure is not None:
            meta = getattr(result.figure, "_trama_missing_data", None)
        if not meta:
            return
        dialog = MissingPatternDetailDialog(
            self,
            meta,
            pattern_index=pattern_index,
            project=self.project,
            source_title=run.title,
            row_filter_controller=self.row_filter,
            shortcuts_callback=self.show_shortcuts,
        )
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()

    def _attach_missing_patterns_result_interactions(self, page, results, run):
        result = run.result
        if result is None or missing_patterns.PATTERNS_SHEET not in result.tables:
            return
        meta = result.tables[missing_patterns.PATTERNS_SHEET].attrs.get("missing_patterns_meta")
        if not meta:
            return
        table_keys = list(result.tables)
        try:
            patterns_tab_idx = table_keys.index(missing_patterns.PATTERNS_SHEET)
        except ValueError:
            return
        patterns_view = results.tabs.widget(patterns_tab_idx)

        def selected_pattern_index():
            if patterns_view is not None and results.tabs.currentIndex() == patterns_tab_idx:
                idx = patterns_view.currentIndex()
                if idx.isValid() and 0 <= idx.row() < len(meta["patterns"]):
                    return idx.row()
            return 0

        if hasattr(page, "missing_detail_action"):
            page.missing_detail_action.triggered.connect(
                lambda _checked=False: self._open_missing_pattern_detail(run, selected_pattern_index())
            )
            page.missing_detail_action.setEnabled(bool(meta["patterns"]))

        if patterns_view is not None and hasattr(patterns_view, "doubleClicked"):
            patterns_view.doubleClicked.connect(
                lambda index: self._open_missing_pattern_detail(run, index.row())
                if index.isValid() and 0 <= index.row() < len(meta["patterns"]) else None
            )

    def _attach_missing_patterns_graph_interactions(self, page, canvas, run):
        figure = canvas.figure
        meta = getattr(figure, "_trama_missing_data", None)
        if not meta:
            return
        patterns = meta.get("patterns") or ()
        counts = meta.get("counts")
        tools = self.plot_tools
        pattern_combo = QComboBox()
        pattern_combo.setObjectName("missingPatternSelectCombo")
        pattern_combo.setAccessibleName(tr("missing_patterns.detail.pattern_label"))
        combo_cap = max(int(meta.get("plotted_count") or 0), 250)
        for idx, mask in enumerate(patterns[:combo_cap]):
            cnt = int(counts[idx]) if counts is not None else 0
            pattern_combo.addItem(f"#{idx + 1} · {mask} ({cnt:,})", idx)
        if tools is not None and patterns:
            tools.addSeparator()
            tools.addWidget(pattern_combo)
        page.missing_pattern_combo = pattern_combo

        def active():
            return (self.page is page and self.selected and self.selected[0] == "graph"
                    and self.project.runs[self.selected[1]] is run and self.gallery is None
                    and self.job is None and not self.table_move.active
                    and (self.plot_tools is None or not self.plot_tools.mode)
                    and not (self.drawing.controller and self.drawing.controller.mode)
                    and not (self.insets.controller and self.insets.controller.mode))

        def open_detail(p_idx=None):
            if not patterns:
                return
            if p_idx is None:
                selected = pattern_combo.currentData()
                p_idx = int(selected) if selected is not None else 0
            else:
                combo_pos = pattern_combo.findData(int(p_idx))
                if combo_pos >= 0:
                    pattern_combo.setCurrentIndex(combo_pos)
            self._open_missing_pattern_detail(run, int(p_idx))
            if self.page is page:
                canvas.setFocus()

        if hasattr(page, "missing_detail_action"):
            page.missing_detail_action.triggered.connect(lambda _checked=False: open_detail())
            page.missing_detail_action.setEnabled(bool(patterns))

        plotted = int(meta.get("plotted_count") or 0)

        def on_press(event):
            if event.button != 1 or not active() or event.inaxes is None or event.ydata is None:
                return
            row_idx = int(round(event.ydata))
            if 0 <= row_idx < plotted:
                QTimer.singleShot(0, page, lambda idx=row_idx: open_detail(idx) if active() else None)

        def on_key(event):
            if event.key in {"enter", "return"} and active():
                QTimer.singleShot(0, page, lambda: open_detail() if active() else None)

        press_cid = canvas.mpl_connect("button_press_event", on_press)
        key_cid = canvas.mpl_connect("key_press_event", on_key)
        callbacks = canvas.figure._canvas_callbacks
        canvas.destroyed.connect(lambda: callbacks.disconnect(press_cid))
        canvas.destroyed.connect(lambda: callbacks.disconnect(key_cid))

    def _attach_parallel_coordinates_interactions(self, page, canvas, run):
        from .parallel_coordinates import attach_graph_interactions

        attach_graph_interactions(self, page, canvas, run)

    def _attach_mosaic_plot_interactions(self, page, canvas, run):
        from .mosaic_plot import attach_graph_interactions

        attach_graph_interactions(self, page, canvas, run)

    def _attach_alluvial_plot_interactions(self, page, canvas, run):
        from .alluvial_plot import attach_graph_interactions

        attach_graph_interactions(self, page, canvas, run)

    def _attach_alluvial_plot_result_interactions(self, page, results, run):
        from .alluvial_plot import attach_result_interactions

        attach_result_interactions(self, page, results, run)

    def _attach_set_intersections_interactions(self, page, canvas, run):
        from .set_intersections import attach_graph_interactions

        attach_graph_interactions(self, page, canvas, run)

    def _attach_set_intersections_result_interactions(self, page, results, run):
        from .set_intersections import attach_result_interactions

        attach_result_interactions(self, page, results, run)


    def _attach_ridgeline_plot_interactions(self, page, canvas, run):
        from .ridgeline_plot import attach_graph_interactions

        attach_graph_interactions(self, page, canvas, run)

    def _connect_imported_layout_panels(self, page, canvas, run, index, occupied, empty):
        project, original = self.project, run.options
        sheet_ref = ("saved-layout", index)
        targets = {(filled, i): bounds for filled, boxes in ((True, occupied), (False, empty))
                   for i, bounds in enumerate(boxes)}
        width, height = canvas.paper
        layout = original[ZIP_LAYOUT]
        arrangement = positioned_arrangement(layout)
        units = layout["units_per_inch"]
        page_limits = (width * units, height * units) * 2
        page.positioned_slot_count = len(targets)
        for i, connector in enumerate(layout["connectors"]):
            targets[None, i] = tuple(value / limit for value, limit in zip(
                connector_bounds(connector), page_limits, strict=True))
        for i, text in enumerate(layout.get("texts", ())):
            targets["text", i] = tuple(value / limit for value, limit in zip(
                text["bounds"], page_limits, strict=True))
        keys = tuple(targets)
        indices = {target: i for i, target in enumerate(keys)}
        order = tuple(keys[i] for i in arrangement.paint_order(len(keys)))
        canvas.placeholders = tuple(targets[target] for target in order if target[0] is False)
        graph_bounds = {target: tuple(value / limit for value, limit in zip(record["bounds"], page_limits, strict=True))
                        for target, record in zip(keys[:len(occupied)], layout["panels"], strict=True)}
        canvas.placeholder_covers = {
            targets[target]: tuple(graph_bounds[higher] for higher in order[i + 1:] if higher in graph_bounds)
            for i, target in enumerate(order) if target[0] is False
        }
        assignable = {(filled, i) for filled in (True, False)
                      for i in editable_positioned_slots(layout, occupied=filled)}
        drawings = tuple(positioned_graph_geometry(record, drawing, layout["units_per_inch"])
                         for record, drawing in zip(layout["panels"], canvas.figure.subfigs, strict=True))
        panels = tuple(LayoutPanel(None, ((right - left) * width, (bottom - top) * height),
                                   (left * width, top * height, 1.0),
                                   bounds=drawings[i][1] if i < len(drawings) else None)
                       for i, (left, top, right, bottom) in enumerate(targets.values()))

        def active():
            return (self.project is project and self.selected == sheet_ref and self.page is page
                    and run.options is original and self.job is None and self.gallery is None
                    and self.plot_tools is not None and not self.plot_tools.mode
                    and not project.sheet_locked(sheet_ref))

        def target_at(point, event=None):
            x, y = canvas.figure.transFigure.inverted().transform(point)
            for target in reversed(order):
                if target[0] is None:
                    if event is not None and any(
                        artist.contains(event)[0] for artist in canvas.figure.trama_layout_connectors[target[1]]
                    ):
                        return target
                    continue
                left, top, right, bottom = targets[target]
                if left <= x <= right and top <= 1 - y <= bottom:
                    return target
            return None

        def assignable_at(point, event=None):
            target = target_at(point, event)
            return target if target in assignable else None

        def apply_geometry(changes):
            if not active():
                return
            if not targets_fit(panels, changes, canvas.paper):
                self.status(qt("qt.layout_geometry_outside"))
                selection.indicate()
                return
            rectangles = {keys[i]: panel_rectangle(replace(panels[i], box=box))
                          for i, box in changes.items() if box != panels[i].box}
            try:
                committed = project.position_imported_layout_panels(run, rectangles)
            except (ValueError, RuntimeError, TypeError, OverflowError, OSError) as error:
                selection.indicate()
                self.error(ui(str(error)))
                return
            if not committed:
                selection.indicate()
                return
            self._refresh_imported_layout(selection.selected)

        def apply_shifts(shifts):
            apply_geometry({i: (panels[i].box[0] + dx, panels[i].box[1] + dy, panels[i].box[2])
                            for i, (dx, dy) in shifts.items()})

        def move_panels(shift):
            apply_shifts(dict.fromkeys(selection.selected, shift))

        def open_slot(event):
            if event.button != 1 or not event.dblclick or not active():
                return
            target = target_at((event.x, event.y), event)
            if target is not None and target[0] == "text":
                selection.select((indices[target],))
                QTimer.singleShot(0, page, lambda: self.edit_layout_text(target[1]) if active() else None)
            elif target in assignable:
                filled, slot = target
                QTimer.singleShot(0, page, lambda: self.place_imported_layout_graph(index, slot, occupied=filled)
                                  if active() else None)

        def edit_text_key(event):
            if not active() or self._selected_layout_text(selection) is None:
                return
            action = {"enter": self.edit_layout_text, "return": self.edit_layout_text,
                      "delete": self.remove_layout_text}.get(event.key)
            if action is not None:
                QTimer.singleShot(0, page, lambda: action() if active() else None)

        def resolve_graph(identifier):
            if active():
                return next((graph for graph in project.imported_layout_candidates() if graph.uid == identifier), None)

        def assign(target, graph):
            self._drop_imported_layout_graph(run, target, graph, active)

        selection = LayoutSelection(canvas, None, {}, active, self.update_layout_arrangement_actions,
                                    move_panels, apply_geometry, panels=panels,
                                    panel_at=lambda event: indices.get(target_at((event.x, event.y), event)),
                                    outline_changed=canvas.show_panel_selection, arrangement=arrangement)
        page.positioned_selection = selection
        page.apply_positioned_geometry = apply_geometry
        page.apply_positioned_shifts = apply_shifts
        page.positioned_sizes = {i: size for i, (size, _, _) in enumerate(drawings) if size is not None}
        page.positioned_scales = {i: scale for i, (_, _, scale) in enumerate(drawings) if scale is not None}
        slot_press = canvas.mpl_connect("button_press_event", open_slot)
        text_key = canvas.mpl_connect("key_press_event", edit_text_key)
        callbacks = canvas.figure._canvas_callbacks
        canvas.destroyed.connect(lambda: callbacks.disconnect(slot_press))
        canvas.destroyed.connect(lambda: callbacks.disconnect(text_key))
        canvas.layout_drop = LayoutDrop(canvas, self.navigator, assignable_at, resolve_graph, assign,
                                        hover=lambda target: canvas.show_drop_target(targets.get(target)))

    # == worksheet editing =======================================================================
    def cell_changed(self, current):
        self._update_freeze_formula_action()
        if self.special_cells is not None and self.special_cells.isVisible():
            self.special_cells.sync_context()
        if not current.isValid():
            self.cell_label.setText("")
            return
        model = current.model()
        column, row = current.column(), current.row()
        if isinstance(model, WorksheetModel) and column < len(model.bands):
            start, stop, band, _ = model.bands[column]
            code = model.subcolumn_key(column) if model.is_replicate(column) else model.band_label(column)
            if band.startswith("Group ") and stop == start + 1:
                code = band.removeprefix("Group ")
            names = [model.group_title(column)]
            if model.is_replicate(column) and model.subcolumn_label(column) != model.default_subcolumn_label(column):
                names.append(model.subcolumn_label(column))
        else:
            code = column_label(column)
            names = [model.headerData(column, Qt.Orientation.Horizontal)]
        context = [qt("qt.status_row", row=row + 1), code, *(str(name) for name in names if name and name != code)]
        text = " · ".join(context)
        if self.sheet is not None and model is self.sheet.model():
            box = self.sheet.box()
            if box:
                top, left, bottom, right = box
                if top != bottom or left != right:
                    if self.sheet.verticalHeader().hiddenSectionCount():
                        selected_rows = sum(1 for r in range(top, bottom + 1) if not self.sheet.isRowHidden(r))
                    else:
                        selected_rows = bottom - top + 1
                    text += "   " + qt("qt.selection_size", rows=selected_rows, cols=right - left + 1)
        self.cell_label.setText(text)

    def _active_table(self):
        if not self.selected or self.selected[0] != "data":
            self.error(qt("qt.no_table"))
            return None
        if self.busy():
            if self.sheet is not None:
                self.sheet.model().reload()
            return None
        return self.selected[1]

    def _apply_edit(self, title, change):
        if self.inspector is not None and not self.settle_graph_draft():
            self.sheet.model().reload()
            return
        try:
            affected = change()
        except (ValueError, TypeError, OverflowError) as error:
            if self.sheet is not None:
                self.sheet.model().reload()
            self.error(error)
            return
        if affected is None:
            return
        self.reshow()
        if affected:
            self.refresh_runs(affected, reopen_analysis_field_error=True)
        else:
            self.status(qt("qt.edited"))
        return True

    def edit_cell(self, title, row, column, text, project=None):
        if project is not None and project is not self.project:  # Typed in a tab that is no longer active.
            self.status(qt("qt.edit_elsewhere"))
            return False
        if self._active_table() != title:
            return False
        self._apply_edit(title, lambda: self.project.edit_cell(title, row, column, text))
        return True

    def paste_cells(self, row, column, rows, *, label="Paste", target_rows=None, info=None, paste_excluded=None):
        title = self._active_table()
        if title is None:
            return
        before_revision = self.project.revision
        self._apply_edit(title, lambda: self.project.paste(title, row, column, rows, label, target_rows=target_rows,
                                                          info=info, paste_excluded=paste_excluded))
        if (target_rows is not None and len(target_rows) > 1
                and any(b - a > 1 for a, b in zip(target_rows, target_rows[1:]))
                and self.project.revision != before_revision and self.job is None):
            from analisi.row_filter import filter_text

            self.status(filter_text("status.pasted_visible", count=len(target_rows)))

    def clear_cells(self, box, *, target_rows=None):
        title = self._active_table()
        if title is None:
            return
        model = self.sheet.model()
        top, left, bottom, right = box
        bottom = min(bottom, len(model.frame) - 1)
        if model.dataset.column_order is None:
            right = min(right, model.source_columns - 1)
        if bottom < top or right < left:
            return
        self._apply_edit(title, lambda: self.project.clear(title, (top, left, bottom, right), target_rows=target_rows))

    def edit_block(self, *, deleting=False):
        from .worksheet_block_dialog import WorksheetBlockDialog, selected_block

        title = self._active_table()
        if title is None or self.sheet is None:
            return
        if self.row_filter.has_active_filter():
            self.error(qt("qt.block_filter"))
            return
        try:
            selection = selected_block(self.sheet)
            data = self.project.editable(title)
        except ValueError as error:
            self.error(error)
            return
        dialog = WorksheetBlockDialog(self, data, selection, deleting=deleting)
        try:
            if dialog.exec() != dialog.DialogCode.Accepted:
                return
            before = data.raw
            self._apply_edit(title, lambda: dialog.apply(self.project, title))
            if data.raw is not before and self.selected == ("data", title) and self.sheet is not None:
                top, left, bottom, right = dialog.box
                if dialog.columns.isChecked():
                    left, right = dialog.block.first, dialog.block.stop - 1
                if selection[1]:
                    right = self.sheet.model().columnCount() - 1
                if selection[2]:
                    bottom = self.sheet.model().rowCount() - 1
                self.sheet.select_block(top, left, bottom, right)
                self.update_actions()
        finally:
            dialog.deleteLater()

    def insert_row(self):
        if self.selected and self.selected[0] == "info" and self.info_editor is not None:
            self.info_editor.insert_above()
            return
        title = self._active_table()
        if title is not None:
            row = max(0, self.sheet.currentIndex().row())
            self._apply_edit(title, lambda: self.project.insert_rows(title, row))

    def delete_rows(self):
        if self.selected and self.selected[0] == "info" and self.info_editor is not None:
            self.info_editor.remove_row()
            return
        title = self._active_table()
        if title is None:
            return
        top, _, bottom, _ = self.sheet.box() or (0, 0, -1, 0)
        rows = [row for row in range(top, bottom + 1)
                if row < len(self.sheet.model().frame) and not self.sheet.isRowHidden(row)]
        if rows:
            self._apply_edit(title, lambda: self.project.delete_rows(title, rows))

    def filter_rows(self, column=None):
        self.row_filter.open_dialog(column=column)

    def can_reorder_active_rows(self):
        return bool(self.selected and self.selected[0] == "data" and self.job is None
                    and self.project.can_reorder_rows(self.selected[1]))

    def _update_row_actions(self, data, editable, idle):
        box = self.sheet.box() if data and self.sheet is not None else None
        dataset = self.project.tables[self.selected[1]] if data else None
        data_rows = len(dataset.raw) if dataset is not None else 0
        can_reorder = bool(editable and idle and dataset is not None and self.project.can_reorder_rows(self.selected[1]))
        reorder = bool(can_reorder and box is not None and 0 <= box[0] <= box[2] < data_rows)
        self.actions["move_rows_up"].setEnabled(reorder and box[0] > 0)
        self.actions["move_rows_down"].setEnabled(reorder and box[2] + 1 < data_rows)
        self.actions["move_rows_first"].setEnabled(reorder and box[0] > 0)
        self.actions["move_rows_last"].setEnabled(reorder and box[2] + 1 < data_rows)
        self.actions["sort_rows"].setEnabled(can_reorder and bool(sortable_columns(dataset)))
        self.actions["sort_by_x"].setEnabled(can_reorder and x_sort_column(dataset) is not None)
        self.actions["sort_by_row_title"].setEnabled(can_reorder and row_title_sort_column(dataset) is not None)
        self.actions["reverse_rows"].setEnabled(can_reorder and data_rows > 1)
        has_custom = bool(editable and idle and dataset is not None and box is not None and dataset.row_heights
                          and any(row in dataset.row_heights for row in range(box[0], min(box[2] + 1, data_rows))))
        self.actions["reset_row_height"].setEnabled(has_custom)

    def sort_rows(self, column=None):
        from .sort_rows_dialog import SortRowsDialog

        title = self._active_table()
        if title is None or self.sheet is None or self.busy():
            return
        dataset = self.project.tables[title]
        if not self.project.can_reorder_rows(title):
            self.error(ValueError(qt("qt.rows_reorder_unavailable")))
            return
        if not sortable_columns(dataset):
            self.error(ValueError(sort_text("err.empty")))
            return
        if column is None:
            current = self.sheet.currentIndex()
            column = current.column() if current.isValid() else None
        dialog = SortRowsDialog(self, self.project, title, dataset, initial_column=column,
                                hidden_rows=self.row_filter.hidden_count(),
                                shortcuts_callback=self.show_shortcuts)
        initial_project = dialog.initial_project
        initial_revision = dialog.initial_revision
        initial_raw = dialog.initial_raw
        try:
            if dialog.exec() != QDialog.DialogCode.Accepted or dialog.plan is None:
                return
            plan = dialog.plan
        finally:
            dialog.deleteLater()
        self._apply_row_sort(title, plan=plan, expected_project=initial_project,
                             expected_revision=initial_revision, expected_raw=initial_raw)

    def sort_by_x(self):
        title = self._active_table()
        if title is None or self.sheet is None or self.busy():
            return
        key = x_sort_column(self.project.tables[title])
        if key is None:
            self.error(ValueError(sort_text("err.unknown_key")))
            return
        self._apply_row_sort(title, key=key, direction=ASCENDING)

    def sort_by_row_title(self):
        title = self._active_table()
        if title is None or self.sheet is None or self.busy():
            return
        key = row_title_sort_column(self.project.tables[title])
        if key is None:
            self.error(ValueError(sort_text("err.unknown_key")))
            return
        self._apply_row_sort(title, key=key, direction=ASCENDING)

    def _apply_row_sort(self, title, *, key=None, direction=ASCENDING, plan=None,
                        expected_project=None, expected_revision=None, expected_raw=None):
        if expected_project is not None and self.project is not expected_project:
            self.error(ValueError(sort_text("err.stale")))
            return
        if expected_revision is None and plan is not None and getattr(plan, "source_revision", None) is not None:
            expected_revision = plan.source_revision
        if expected_revision is not None:
            if (self.project.revision != expected_revision or title not in self.project.tables
                    or (expected_raw is not None and self.project.tables[title].raw is not expected_raw)):
                self.error(ValueError(sort_text("err.stale")))
                return
        if self._active_table() != title or self.sheet is None:
            self.error(ValueError(sort_text("err.stale")))
            return
        dataset = self.project.tables[title]
        locked = self.project.sheet_locked(("data", title))
        reorder_allowed = title in self.project.tables and not locked and self.project.can_reorder_rows(title)
        try:
            if plan is None:
                plan = plan_row_sort(dataset, key, direction, locked=locked,
                                     reorder_allowed=reorder_allowed or self.project.can_reorder_rows(title))
            else:
                if locked:
                    raise ValueError(sort_text("err.locked"))
                if not self.project.can_reorder_rows(title):
                    raise ValueError(sort_text("err.reorder_unavailable"))
                plan = validate_row_sort_plan(dataset, plan)
        except ValueError as error:
            self.error(error)
            return
        if not plan.changed:
            if len(plan.levels) > 1:
                self.status(sort_text("already_sorted_multi", levels=describe_sort_levels(plan.levels)))
            else:
                self.status(sort_text("already_sorted", key=plan.key_name, direction=sort_text(plan.direction).lower()))
            return
        if self._apply_row_permutation(
            title, plan.inverse,
            lambda: self.project.sort_rows(
                title, plan.key_name, plan.direction, plan=plan,
                expected_revision=expected_revision, expected_raw=expected_raw,
            ),
        ) and not self.project.table_runs(title):
            if len(plan.levels) > 1:
                self.status(sort_text("done_multi", rows=plan.row_count, levels=describe_sort_levels(plan.levels)))
            else:
                self.status(sort_text("done", rows=plan.row_count, key=plan.key_name,
                                      direction=sort_text(plan.direction).lower()))

    def reverse_rows(self):
        if not self.can_reorder_active_rows() or self.sheet is None:
            return
        title = self.selected[1]
        length = len(self.project.tables[title].raw)
        if length > 1 and self._apply_row_permutation(
            title, range(length - 1, -1, -1), lambda: self.project.reverse_rows(title),
        ) and not self.project.table_runs(title):
            self.status(qt("qt.rows_reversed"))

    def _apply_row_permutation(self, title, inverse, change):
        sel_model = self.sheet.selectionModel()
        ranges = [
            (item.top(), item.left(), item.bottom(), item.right())
            for item in sel_model.selection()
            if not item.isEmpty()
        ] if sel_model is not None else []
        box = self.sheet.box()
        current = self.sheet.currentIndex()
        current_row = current.row() if current.isValid() else None
        current_col = current.column() if current.isValid() else (box[1] if box is not None else 0)
        length = len(inverse)
        before_revision = self.project.revision
        self._apply_edit(title, change)
        if self.project.revision != before_revision and self.selected == ("data", title) and self.sheet is not None:
            if len(ranges) > 1:
                remapped = remap_selection_ranges_after_sort(inverse, length, ranges, current_row, current_col)
                if remapped is not None:
                    mapped_ranges, active_row, active_col = remapped
                    model = self.sheet.model()
                    new_sel = self.sheet.selectionModel()
                    if model is not None and new_sel is not None:
                        from PySide6.QtCore import QItemSelection, QItemSelectionModel

                        selection = QItemSelection()
                        for top, left, bottom, right in mapped_ranges:
                            selection.select(model.index(top, left), model.index(bottom, right))
                        new_sel.select(selection, QItemSelectionModel.SelectionFlag.ClearAndSelect)
                        new_sel.setCurrentIndex(model.index(active_row, active_col),
                                                QItemSelectionModel.SelectionFlag.NoUpdate)
                        self.sheet.scrollTo(model.index(active_row, active_col))
            else:
                restored = remap_selection_after_sort(inverse, length, box, current_row, current_col)
                if restored is not None:
                    top, left, bottom, right, active_row, active_col = restored
                    self.sheet.select_block(top, left, bottom, right, current_row=active_row, current_col=active_col)
                    self.sheet.scrollTo(self.sheet.model().index(active_row, active_col))
            self.update_actions()
            return True
        return False

    def move_rows(self, start, stop, destination):
        title = self._active_table()
        if title is None or self.sheet is None:
            return
        box = self.sheet.box()
        current = self.sheet.currentIndex()
        left = box[1] if box is not None else 0
        right = box[3] if box is not None else max(0, self.sheet.model().columnCount() - 1)
        row_offset = (current.row() - start) if current.isValid() and start <= current.row() < stop else 0
        col_cur = current.column() if current.isValid() else left
        before_revision = self.project.revision
        self._apply_edit(title, lambda: self.project.move_rows(title, start, stop, destination))
        if self.project.revision != before_revision and self.selected == ("data", title) and self.sheet is not None:
            new_start, new_stop = moved_row_bounds(start, stop, destination)
            self.sheet.select_block(new_start, left, new_stop - 1, right,
                                    current_row=new_start + row_offset, current_col=col_cur)
            self.sheet.scrollTo(self.sheet.model().index(new_start + row_offset, col_cur))
            self.update_actions()

    def move_rows_up(self):
        if self.sheet is None or (box := self.sheet.box()) is None:
            return
        top, _, bottom, _ = box
        if top > 0:
            self.move_rows(top, bottom + 1, top - 1)

    def move_rows_down(self):
        if self.sheet is None or (box := self.sheet.box()) is None:
            return
        top, _, bottom, _ = box
        if bottom + 1 < len(self.sheet.model().frame):
            self.move_rows(top, bottom + 1, bottom + 2)

    def move_rows_to_edge(self, *, first):
        if not self.can_reorder_active_rows() or self.sheet is None or (box := self.sheet.box()) is None:
            return
        top, _, bottom, _ = box
        length = len(self.project.tables[self.selected[1]].raw)
        if 0 <= top <= bottom < length:
            self.move_rows(top, bottom + 1, 0 if first else length)

    def set_row_height(self, row, height):
        title = self._active_table()
        if title is None or self.sheet is None:
            return
        try:
            changed = self.project.set_row_heights(title, (row,), height)
        except (ValueError, TypeError, OverflowError) as error:
            self.sheet.apply_row_heights(self.table_zoom)
            self.error(error)
            return
        if changed:
            self.sheet.apply_row_heights(self.table_zoom)
            self.update_title()
            self.update_actions()
            self.status(qt("qt.edited"))

    def reset_row_height(self):
        title = self._active_table()
        if title is None or self.sheet is None or (box := self.sheet.box()) is None:
            return
        data_rows = len(self.sheet.model().frame)
        rows = [row for row in range(box[0], box[2] + 1) if row < data_rows]
        if not rows:
            return
        try:
            changed = self.project.set_row_heights(title, rows, None)
        except (ValueError, TypeError, OverflowError) as error:
            self.error(error)
            return
        if changed:
            self.sheet.apply_row_heights(self.table_zoom)
            self.update_title()
            self.update_actions()
            self.status(qt("qt.edited"))

    def insert_column(self):
        from .worksheet_blocks import column_block

        title = self._active_table()
        if title is None:
            return
        dataset = self.project.tables[title]
        name, ok = QInputDialog.getText(self, qt("qt.insert_column"), qt("qt.column_name"),
                                        text=f"Column {len(dataset.raw.columns) + 1}")
        if ok and name.strip():
            column = self.sheet.currentIndex().column()
            block = column_block(dataset, column, column, after=True)
            if block and block.layout:
                self._apply_edit(title, lambda: self.project.insert_column_block(title, block, name))
                return
            size = len(dataset.raw.columns) if dataset.column_order is None else len(dataset.columns)
            position = column + 1 if 0 <= column < size else size
            self._apply_edit(title, lambda: self.project.insert_column(title, position, name.strip()))

    def create_numeric_series(self, column=None, start_row=None, *, full_column=False):
        from .numeric_series_dialog import NumericSeriesDialog

        title = self._active_table()
        if title is None or self.sheet is None:
            return
        if self.row_filter.has_active_filter():
            self.error(qt("qt.series_filter"))
            return
        dataset = self.project.tables[title]
        if column is None:
            box = self.sheet.box()
            ranges = self.sheet.selectionModel().selection()
            if box and ranges and sum(r.width() * r.height() for r in ranges) != (
                    (box[2] - box[0] + 1) * (box[3] - box[1] + 1)):
                self.error(qt("qt.block_select"))
                return
            if (box is not None and box[0] == 0 and box[2] == self.sheet.model().rowCount() - 1
                    and len(dataset.raw) > 0):
                full_column = True
        else:
            row = 0 if start_row is None else start_row
            box = (row, column, row, column)
        try:
            target = validate_series_target(
                dataset,
                box,
                locked=self.project.sheet_locked(("data", title)),
                read_only=stored_legacy_view(dataset),
                full_column=full_column,
            )
        except ValueError as error:
            self.error(error)
            return
        project = self.project
        revision, before = project.revision, dataset.raw
        dialog = NumericSeriesDialog(self, dataset, target)
        try:
            if dialog.exec() != dialog.DialogCode.Accepted or dialog.plan is None:
                return
            plan = dialog.plan
        finally:
            dialog.deleteLater()

        def apply_series():
            if (self.project is not project or project.revision != revision
                    or project.tables.get(title) is not dataset or dataset.raw is not before
                    or self._active_table() != title or self.row_filter.has_active_filter()):
                self.error(qt("qt.series_stale"))
                return None
            return project.create_numeric_series(title, plan, confirm_replace=True)

        applied = self._apply_edit(title, apply_series)
        if applied and dataset.raw is not before and self.selected == ("data", title) and self.sheet is not None:
            self.sheet.select_block(plan.start_row, plan.column, plan.start_row + plan.count - 1, plan.column)
            self.update_actions()

    def delete_columns(self):
        title = self._active_table()
        if title is None:
            return
        _, left, _, right = self.sheet.box() or (0, 0, 0, -1)
        columns = list(range(left, right + 1))
        if columns:
            self._apply_edit(title, lambda: self.project.delete_columns(title, columns))

    def edit_variable_properties(self, column=None):
        from .variables import VariablesDialog

        if not self.prepare_project_change(self.edit_variable_properties):
            return
        title = self._active_table()
        if title is None or not self.actions["variable_properties"].isEnabled():
            return
        if column is None:
            column = self.sheet.currentIndex().column() if self.sheet is not None else -1
        project = self.project
        dialog = VariablesDialog(self, project.tables[title],
                                 lambda changes: project.change_variables(title, changes), column=column,
                                 editing_formula=self.formula_editor is not None)
        try:
            if dialog.exec() == VariablesDialog.DialogCode.Accepted:
                self._apply_edit(title, lambda: dialog.affected)
            elif (dialog.requested_column is not None and self.project is project
                  and self.selected == ("data", title) and project.tables.get(title) is dialog.dataset
                  and self.actions["variable_properties"].isEnabled()
                  and dialog.dataset.columns == dialog.columns and self.formula_editor is None):
                self.edit_formula_in_column(dialog.requested_column)
        finally:
            dialog.deleteLater()

    def edit_category_order(self):
        from analisi.category_levels import LevelEditDraft
        from .category_order import CategoryOrderDialog

        if not self.prepare_project_change(self.edit_category_order):
            return
        title = self._active_table()
        if title is None:
            return
        dataset = self.project.tables[title]
        index = self.sheet.currentIndex().column() if self.sheet is not None else -1
        if not 0 <= index < len(dataset.columns) or dataset.source_indices[index] is None:
            self.error(tr("worksheet_order.select"))
            return
        column = dataset.columns[index]
        try:
            draft = LevelEditDraft(dataset, column)
        except ValueError as error:
            self.error(error)
            return
        if draft.can_rename and not draft.levels and not draft.saved:
            self.error(tr("category_levels.error.no_levels"))
            return
        if not draft.can_rename and len(draft.levels) < 2 and not draft.saved:
            self.error(tr("worksheet_order.empty"))
            return
        dialog = CategoryOrderDialog(
            self,
            column,
            draft,
            check_recipes=lambda plan: self.project.category_level_blockers(title, plan),
        )
        try:
            if dialog.exec() == CategoryOrderDialog.DialogCode.Accepted:
                plan = dialog.plan if dialog.plan is not None else draft.validate()
                if plan.has_changes:
                    self._apply_edit(title, lambda: self.project.apply_category_levels(title, plan))
        finally:
            dialog.deleteLater()

    def rename_column(self, column):
        title = self._active_table()
        if title is None:
            return
        dataset = self.project.tables[title]
        columns = dataset.columns
        if not 0 <= column < len(columns):
            return
        current = columns[column]
        if current in dataset.formulas:
            self.edit_formula(current)
            return
        name, ok = QInputDialog.getText(self, qt("qt.rename_column"), qt("qt.column_name"),
                                        text=str(current))
        if ok:
            self._apply_edit(title, lambda: self.project.rename_column(title, column, name))

    def edit_formula(self, name=None):
        """Formula…: a new calculated column, or the one selected (or double-clicked) to change."""
        title = self._active_table()
        if title is None or self.sheet is None or self.sheet.model().read_only:
            return
        dataset = self.project.tables[title]
        if name is None and self.sheet is not None:
            current = self.sheet.currentIndex()
            columns = dataset.columns
            if current.isValid() and current.column() < len(columns):
                selected = columns[current.column()]
                if (dataset.can_enter_formula(current.column()) and selected not in dataset.formulas
                        and len(dataset.raw.columns) > 1 and not dataset.column_has_values(current.column())):
                    self.edit_formula_in_column(current.column())
                    return
                if selected in dataset.formulas:
                    name = selected
        self._open_formula_editor(title, dataset, name or "")

    def edit_formula_in_column(self, column):
        title = self._active_table()
        if title is None or self.sheet is None or self.sheet.model().read_only:
            return True
        dataset = self.project.tables[title]
        if (dataset.table_format == "multivariable" and column == len(dataset.columns)
                and self.sheet.model().grows_columns()):
            self._open_formula_editor(title, dataset)
            return True
        if not dataset.can_enter_formula(column):
            return False
        self._open_formula_editor(title, dataset, column=column)
        return True

    def _open_formula_editor(self, title, dataset, name="", *, column=None):
        from .formula import FormulaEditor

        if self.formula_editor is not None:
            self.formula_editor.focus_input()
            return
        panel = self.formula_editor = FormulaEditor(dataset, name, column=column)
        split = self.page.worksheet_split
        compact = split.width() < 560
        split.setOrientation(Qt.Orientation.Vertical if compact else Qt.Orientation.Horizontal)
        split.addWidget(panel)
        split.setStretchFactor(1, 0)
        if compact:
            split.setSizes([max(96, split.height() // 3), split.height() * 2 // 3])
        else:
            split.setSizes([split.width() - 318, 318])
        panel.expression.textChanged.connect(self._highlight_formula_references)
        panel.name.textChanged.connect(self._highlight_formula_references)
        panel.expression.textChanged.connect(self._refresh_formula_dependencies_draft)
        panel.name.textChanged.connect(self._refresh_formula_dependencies_draft)
        panel.dependencies_requested.connect(lambda: self.open_formula_dependencies(column_name=panel.target_name()))
        panel.apply_requested.connect(lambda: self._apply_formula_editor(title, panel))
        panel.cancelled.connect(self._close_formula_editor)
        self._update_freeze_formula_action()
        self._highlight_formula_references()
        self._refresh_formula_dependencies_draft()
        panel.focus_input()

        def reveal_target():
            # The splitter only knows its final viewport after the editor is shown.
            if self.formula_editor is not panel or self.sheet is None:
                return
            target = panel.destination_column()
            if target is not None and target < len(panel.columns):
                row = max(0, self.sheet.currentIndex().row())
                self.sheet.scrollTo(self.sheet.model().index(row, target))

        QTimer.singleShot(0, panel, reveal_target)

    def open_formula_dependencies(self, column=None, *, column_name=None):
        if self.busy():
            return
        if isinstance(column, bool):
            column = None
        from .formula_dependencies import FormulaDependenciesDialog

        if self.formula_dependencies is None:
            self.formula_dependencies = FormulaDependenciesDialog(self)
        self.formula_dependencies.present(column=column, column_name=column_name)

    def _sync_formula_dependencies(self):
        if self.formula_dependencies is not None and self.formula_dependencies.isVisible():
            self.formula_dependencies.sync_from_window()

    def _refresh_formula_dependencies_draft(self):
        if self.formula_dependencies is not None and self.formula_dependencies.isVisible():
            self.formula_dependencies.refresh_draft()

    def _highlight_formula_references(self):
        panel = self.formula_editor
        self.sheet.highlight_formula_columns(panel.highlight_references(), panel.destination_column())

    def _close_formula_editor(self):
        panel, self.formula_editor = self.formula_editor, None
        panel.hide()
        panel.setParent(None)
        panel.deleteLater()
        self.sheet.highlight_formula_columns(())
        self._update_freeze_formula_action()
        self._refresh_formula_dependencies_draft()
        self.sheet.setFocus()

    def _apply_formula_editor(self, title, panel):
        if (self.formula_editor is not panel or self.gallery is not None or self.selected != ("data", title)
                or self.project.tables.get(title) is not panel.dataset or self.busy()):
            return
        values = panel.formula_for_apply()
        if values is None:
            return
        name, expression = values

        def change():
            try:
                affected = self.project.set_formula(title, name, expression, column=panel.column,
                                                    replace_values=panel.replace_values)
            except (ValueError, TypeError, OverflowError) as error:
                panel.show_formula_error(error)
                return None
            self._close_formula_editor()
            return affected

        self._apply_edit(title, change)

    def _update_freeze_formula_action(self):
        self.actions["freeze_formula"].setEnabled(
            self.actions["formula"].isEnabled() and self.sheet is not None
            and self.sheet.can_freeze_formula(self.sheet.currentIndex().column()))

    def freeze_worksheet_formula(self, column=None):
        if self.sheet is None:
            return
        if column is None:
            column = self.sheet.currentIndex().column()
        title = self._active_table()
        if title is None or not self.sheet.can_freeze_formula(column):
            return
        self._apply_edit(title, lambda: self.project.edit(
            title, tr("worksheet.formula.freeze"), lambda table: table.freeze_worksheet_formula(column)))

    def toggle_exclusion(self):
        title = self._active_table()
        if title is None:
            return
        box = self.sheet.box()
        if box is None:
            return
        top, left, bottom, right = box
        hidden_active = bool(self.sheet.verticalHeader().hiddenSectionCount())
        cells = [(row, column) for row in range(top, bottom + 1)
                 if not hidden_active or not self.sheet.isRowHidden(row)
                 for column in range(left, right + 1)]
        if not cells:
            return
        self._apply_edit(title, lambda: self.project.toggle_exclusion(title, cells))

    def _history_target(self, *, redo=False):
        """Return ``('shape', run)`` or ``('project', None)`` for Undo/Redo, or ``None`` if unavailable."""
        from .project import AddTableChange, FormatChange, LayoutChange, StyleBatchChange

        shape_run = self.drawing.history_run()
        proj_change = self.project.history.next_change(redo=redo)
        if not self.project.can_apply_history(proj_change, redo=redo):
            proj_change = None
        if shape_run is not None:
            shape_hist = shape_run.shape_history
            shape_can = shape_hist.can_apply(redo=redo)
            if isinstance(proj_change, (AddTableChange, FormatChange, LayoutChange, RunSheetRename, StyleBatchChange)):
                if not shape_can:
                    return ("project", None)
                seqs = getattr(shape_hist, "_trama_seqs", ())
                idx = shape_hist.position if redo else shape_hist.position - 1
                shape_seq = seqs[idx] if 0 <= idx < len(seqs) else 0
                if (proj_change.seq <= shape_seq) if redo else (proj_change.seq > shape_seq):
                    return ("project", None)
            return ("shape", shape_run) if shape_can else None
        return ("project", None) if proj_change is not None else None

    def undo(self, *, redo=False):
        if self.gallery is not None or self.busy():
            return
        if self.selected and self.selected[0] == "info" and self.info_editor is not None:
            self.info_editor.restore_edit(redo)
            return
        target = self._history_target(redo=redo)
        if target is None:
            return
        source, shape_run = target
        if source == "shape":
            self.drawing.apply_history(shape_run, redo=redo)
            return
        from .project import AddTableChange, FormatChange, LayoutChange, StyleBatchChange
        next_change = self.project.history.next_change(redo=redo)
        if isinstance(next_change, (AddTableChange, FormatChange, LayoutChange, StyleBatchChange)):
            if not self.settle_graph_draft():
                return
        was_moving = self.table_move.active
        selected_table = self.table_move.selected_id
        prev_selected = self.selected
        try:
            title, affected = self.project.undo(redo=redo)
        except (ValueError, TypeError, OverflowError) as error:
            self.error(error)
            return
        if self.project.undo_removed_title is not None:
            removed = self.project.undo_removed_title
            if (self.selected == ("data", removed)
                    or (self.selected and self.selected[0] == "info" and self.selected[1] not in self.project.info_sheets)):
                fallback = None
                session = self.sessions.active
                for pos in range(session.sheet_position - 1, -1, -1):
                    ref = self.sheet_refs.get(session.sheet_history[pos])
                    if ref is not None and ref != ("data", removed):
                        kind_r, key_r = ref
                        if ((kind_r == "data" and key_r in self.project.tables)
                                or (kind_r in RUN_KINDS and 0 <= key_r < len(self.project.runs))
                                or (kind_r == "layout" and 0 <= key_r < len(self.project.layouts))
                                or (kind_r == "info" and key_r in self.project.info_sheets)):
                            fallback = ref
                            break
                if fallback is None and self.project.tables:
                    fallback = ("data", next(iter(self.project.tables)))
                if fallback is not None:
                    self.show_sheet(*fallback)
                else:
                    self._show_unselected()
            else:
                self.refresh()
                self.update_title()
                self.update_actions()
            self.status(tr("command.undo"))
            return
        if self.project.undo_created_title is not None:
            self.show_sheet("data", self.project.undo_created_title)
            self.status(tr("command.redo"))
            return
        if isinstance(next_change, RunSheetRename):
            self._refresh_run_title((next_change.kind, next_change.uid))
            return
        if self.project.undo_layout_index is not None:
            self.open_sheet(("layout", self.project.undo_layout_index))
            if (was_moving and prev_selected == ("layout", self.project.undo_layout_index)
                    and self.table_move.problem() is None):
                self.table_move.start(True, selected=selected_table)
            return
        if self.project.undo_style_uids:
            from .batch_figure_styles_dialog import t as batch_style_text
            if isinstance(next_change, FormatChange):
                status_text = tr("command.redo" if redo else "command.undo")
            else:
                status_text = batch_style_text("redone" if redo else "undone", count=len(self.project.undo_style_uids))
            self._after_style_batch(
                self.project.undo_style_uids,
                status_text,
            )
            if (was_moving and prev_selected is not None and prev_selected[0] == "graph"
                    and self.selected == prev_selected and self.table_move.problem() is None):
                self.table_move.start(True, selected=selected_table)
            if affected:
                self.refresh_runs(affected)
            return
        if title is None:
            return
        if self.project.undo_changed_titles:
            if self.selected and self.selected[0] == "data" and self.selected[1] in self.project.undo_changed_titles:
                self.show_sheet("data", self.selected[1])
            elif self.selected is not None:
                self.reshow()
            else:
                self.show_sheet("data", title)
            if affected:
                self.refresh_runs(affected)
            else:
                self.update_title()
                self.update_actions()
            return
        if not affected and self.selected and self.selected[0] == "result":
            run = self.project.runs[self.selected[1]]
            if run.title == title:
                self._refresh_result_backgrounds(run)
                self.update_title()
                self.update_actions()
                return
        if (not affected and not self.project.undo_changed_data and self.selected == ("data", title)
                and self.sheet is not None):
            # Presentation-only changes keep the selection, current cell and scrolling.
            model = self.sheet.model()
            model.refresh_backgrounds()
            model.refresh_formats()
            self.sheet.apply_heading_format()
            self.cell_changed(self.sheet.currentIndex())
            self.sheet.refresh_text(self.project.tables[title].text_styles)
            self.row_filter.refresh_active_view()
            self.update_title()
            self.update_actions()
            return
        self.show_sheet("data", title)
        if affected:
            self.refresh_runs(affected)

    def choose_table(self, *, sample=False):
        from PySide6.QtWidgets import QDialog
        from .table_setup import TableSetup, TableSetupDialog

        if self.busy():
            return
        setup = self.page.findChild(TableSetup) if self.selected is None and self.gallery is None else None
        if setup is not None:
            if sample:
                setup.sample.setChecked(True)
            setup.types.setFocus()
            return
        chooser = TableSetupDialog(self, sample=sample)
        try:
            if chooser.exec() == QDialog.DialogCode.Accepted:
                self.create_worksheet(*chooser.setup.selection())
        finally:
            chooser.deleteLater()

    def create_worksheet(self, template, sample):
        from analisi.table_templates import table_frame

        if self.busy():
            return
        title = f"{template.name} example" if sample else template.name
        try:
            title, = self.project.add_tables({title: table_frame(template, sample)}, info_defaults=self.info_defaults)
        except ValueError as error:
            self.error(error)
            return
        self.show_sheet("data", title)
        if template.kind.casefold().startswith("xy") and template.columns[0] == "Row title":
            self.sheet.setCurrentIndex(self.sheet.model().index(0, 1))

    def new_table(self):
        if self.busy():
            return
        name = qt("qt.new_table_name", number=len(self.project.tables) + 1)
        try:
            title = self.project.new_table(self.project.unique_title(name), info_defaults=self.info_defaults)
        except ValueError as error:
            self.error(error)
            return
        self.show_sheet("data", title)

    def paste_table(self):
        from analisi.data import _table
        from analisi.grid_data import clipboard_decimal_mark, clipboard_rows

        if self.busy():
            return
        try:
            headers, *rows = clipboard_rows(QGuiApplication.clipboard().text())
            if not rows:
                raise ValueError(qt("qt.paste_table_header"))
            table = _table(headers, rows, decimal_mark=clipboard_decimal_mark())
            title, = self.project.add_tables({qt("qt.pasted_data"): table}, info_defaults=self.info_defaults)
        except ValueError as error:
            self.error(error)
            return
        self.show_sheet("data", title)

    def load_example(self):
        self.choose_table(sample=True)

    # == analyses ================================================================================
    def _analysis_input(self, *, allow_empty=False):
        if not self.project.tables:
            if allow_empty:
                import pandas as pd
                return None, pd.DataFrame({"A": pd.Series(dtype=float)})
            self.error(qt("qt.no_table"))
            return None, None
        origin = self._section_origin()
        if origin and origin[0] in {"result", "graph"}:
            run = self.project.runs[origin[1]]
            title = run.title if run.title in self.project.tables else next(iter(self.project.tables))
        elif origin and origin[0] == "data":
            title = origin[1]
        else:
            title = next(iter(self.project.tables))
        dataset = self.project.tables[title]
        frame = dataset.frame(mask_excluded=True)
        if frame.empty and not allow_empty:
            self.error(qt("qt.empty"))
            return None, None
        return title, frame

    def analyze(self, method=None, only=None):
        if self.busy():
            return
        session, origin = self.sessions.active, self.selected
        self._commit_sheet_edit()
        if self.job is not None:
            def analyze_after_edit():
                if self.sessions.active is session and self.selected == origin:
                    self.analyze(method=method, only=only)

            self._deferred.append(analyze_after_edit)
            return
        title, frame = self._analysis_input(allow_empty=method in {power_plan.METHOD, mcnemar_power.METHOD,
                                                                  PLOT_FUNCTION, missing_patterns.METHOD})
        if frame is None:
            return
        self._ask(title, frame, initial_method=method, only=only)

    def simulate_data(self):
        import pandas as pd

        if not self.busy():
            self._ask(None, pd.DataFrame(), current=("Simulate data", {}), only="Simulate data")

    def new_graph(self):

        x_block = self.project.worksheet_x_error(self.selected[1]) if self.selected and self.selected[0] == "data" else None
        self.analyze(method=XY_METHOD if x_block and x_block[1] else None, only=GRAPHING)

    def _ask(self, title, frame, *, current=None, initial_method=None, only=None, index=None, error=None, error_field=None, source=_KEEP,
             initial_field=None, graph_type=False):
        """Ask for the parameters, then calculate. ``source`` sets the result an analysis reads (a new link, or
        Change input result…); by default a new analysis reads its data table and an edit keeps its input."""
        run = self.project.runs[index] if index is not None else None
        reads = (run.source if run is not None else None) if source is _KEEP else source
        style = run.style if run is not None else None
        graph_type_source = (run.method, run.options) if graph_type else None
        dialog = AnalysisDialog(self, frame, current=current, initial_method=initial_method, only=only,
                                error=error, error_field=error_field,
                                join_sources=self.project.join_sources(title, reads), join_left=title,
                                xy_left_scale=(style or {}).get("yscale", "linear"), graph_type_source=graph_type_source)
        if initial_field and error_field is None:
            dialog.focus_field(initial_field)
        if dialog.exec() != AnalysisDialog.DialogCode.Accepted or dialog.result is None:
            return
        method, options = dialog.result
        if run is not None and (run.style or {}).get(PLOT_INSETS):
            problem = xy_options_insets_problem(method, options)
            if problem and (graph_type or method != run.method or problem != xy_options_insets_problem(run.method, run.options)):
                answer = QMessageBox.warning(
                    self,
                    tr("plot_insets.type_change_title"),
                    tr("plot_insets.type_change_body", reason=translate_insets_error(ValueError(problem))),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                )
                if answer != QMessageBox.StandardButton.Yes:
                    return
        try:
            if title is None:
                if method == power_plan.METHOD:
                    name = tr("power.sheet")
                elif method == mcnemar_power.METHOD:
                    name = tr("mcnemar.power.sheet")
                else:
                    name = method_label(method)
                candidate = Run(method, self.project.unique_title(name), options)
            else:
                candidate = self.project.candidate(title, method, options, index=index, graph_type=graph_type,
                                                   source=None if source is _KEEP else source)
            if index is not None and source is not _KEEP and candidate.source != source:
                candidate.source = source
                self.project.analysis_graph(replacement=(index, candidate))
        except ValueError as error_:
            self.error(error_)
            return
        self.calculate_candidate(candidate, frame, index, only=only, create_table=title is None, graph_type=graph_type)

    def change_graph_type(self):
        if self.busy() or self.gallery is not None or not self.selected or self.selected[0] != "graph":
            return
        index = self.selected[1]
        run = self.project.runs[index]
        problem = self.project.graph_type_problem(run)
        if problem:
            self.error(problem)
            return
        if not self.settle_graph_draft():
            return
        try:
            frame = self.project.input_frame(run)
        except ValueError as error:
            self.error(error)
            return
        linked_observations = run.method == anova_grouped_plot.METHOD
        self._ask(run.title, frame, current=(run.method, run.options),
                  only=run.method if linked_observations else GRAPH_TYPE_METHODS, index=index,
                  initial_field=anova_grouped_plot.STYLE if linked_observations else None, graph_type=True)

    def format_confidence_overlays(self):
        if self.actions["format_confidence_overlays"].isEnabled():
            run = self.project.runs[self.selected[1]]
            self.change_parameters(initial_field=_confidence_overlay_field(run))

    def change_parameters(self, *, initial_field=None):
        if self.busy() or not self.selected or self.selected[0] not in {"result", "graph"}:
            return
        if not self.settle_graph_draft():
            return
        index = self.selected[1]
        run = self.project.runs[index]
        edit_qq = self.selected[0] == "graph" and _linked_qq(run)
        if self.project.frozen(run) or (_saved_recipe(run) and not edit_qq):
            return
        try:
            frame = self.project.input_frame(run)
        except ValueError as error:
            self.error(error)
            return
        if edit_qq:
            initial_field = anova_diagnostics.QQ_SCALE
        only = run.method if initial_field is not None else None
        if initial_field is None and self.selected[0] == "graph":
            initial_field = {PLOT_FUNCTION: FUNCTION_CURVES,
                             global_catalog.METHOD: global_catalog.PARAMETERS}.get(
                                 run.method, ANALYSIS_GRAPH_OPTIONS.get(run.method, (None,))[0])
            if initial_field is None and run.method in (MANN_WHITNEY, WILCOXON):
                active_plots = rank_plot_options(run.method, run.options)
                initial_field = active_plots[0] if active_plots else RANK_PLOT
        self._ask(run.title, frame, current=(run.method, run.options), only=only, index=index,
                  initial_field=initial_field)

    # -- analysis chains ----------------------------------------------------------------------------------
    def kmeans_assignment_plot(self):
        if not self.actions["kmeans_assignment_plot"].isEnabled():
            return
        run = self.project.runs[self.selected[1]]
        from analisi.analysis_chain import ResultSource, result_frame
        table = partition_source_table(run.result)
        try:
            frame = result_frame(run.result, table)
        except ValueError as error:
            self.error(error)
            return
        self._ask(run.title, frame, only=(KMEANS_ASSIGNMENT_PLOT,), source=ResultSource(run.uid, table))

    def analyze_result_table(self):
        """Analyze this result…: a new analysis reading the open result table, recalculated with its source."""
        if self.busy():
            return
        if not self.selected or self.selected[0] != "result" or self.result_tabs is None:
            self.error(tr("chain.select_result"))
            return
        run = self.project.runs[self.selected[1]]
        if run.result is None or run.calculation_error:
            self.error(tr("chain.calculate_source"))
            return
        from analisi.analysis_chain import ResultSource, result_frame
        table = list(run.result.tables)[max(0, self.result_tabs.currentIndex())]
        try:
            frame = result_frame(run.result, table)
        except ValueError as error:
            self.error(error)
            return
        self._ask(run.title, frame, source=ResultSource(run.uid, table))

    def source_analysis(self):
        """Open the analysis (and its result table) that this one reads."""
        if not self.selected or self.selected[0] not in {"result", "graph"}:
            return
        run = self.project.runs[self.selected[1]]
        if run.source is None:
            self.open_sheet(("data", run.title))
            return
        index = next((i for i, parent in enumerate(self.project.runs) if parent.uid == run.source.analysis_id), None)
        if index is None:
            self.error(tr("chain.missing_source"))
            return
        self.open_sheet(("result", index))
        parent = self.project.runs[index]
        if self.result_tabs is not None and parent.result is not None and run.source.table in parent.result.tables:
            self.result_tabs.setCurrentIndex(list(parent.result.tables).index(run.source.table))

    def change_input_result(self):
        """Change input result…: choose another source, then review the parameters for the new input."""
        if self.busy():
            return
        if not self.selected or self.selected[0] not in {"result", "graph"}:
            self.error(tr("chain.select_result"))
            return
        if not self.settle_graph_draft():
            return
        from copy import copy
        from .analysis_source import AnalysisSourceDialog
        index = self.selected[1]
        run = self.project.runs[index]
        if _saved_recipe(run):
            return

        def candidate_with(source):
            candidate = copy(run)
            candidate.source = source
            self.project.analysis_graph(replacement=(index, candidate))
            return candidate

        dialog = AnalysisSourceDialog(self, run, self.project.runs, candidate_with)
        if dialog.exec() != AnalysisSourceDialog.DialogCode.Accepted or dialog.result is None:
            return
        source, = dialog.result
        if source == run.source:
            return
        try:
            frame = self.project.input_frame(candidate_with(source))
        except ValueError as error:
            self.error(error)
            return
        self._ask(run.title, frame, current=(run.method, run.options), only=run.method, index=index, source=source)

    def format_graph(self, *, axis=None):
        if self.busy() or not self.selected or self.selected[0] != "graph":
            return
        if self.inspector is not None:
            self.inspector.discard()  # The dialog edits the confirmed style, as in the classic window.
        run = self.project.runs[self.selected[1]]
        problem = self.project.graph_format_problem(run)
        if problem:
            self.error(problem)
            return
        position = None
        while True:
            position = self._format_graph_once(run, axis if position is None else None, position)
            if position is None:
                break

    def _format_graph_once(self, run, axis, position):
        from .graph_format import GraphFormatDialog
        style, xy = self.project.format_inputs(run)
        try:
            grouped = self.project.grouped_format_inputs(run)
            imported_errors = self.project.imported_error_format_inputs(run)
        except ValueError as error:
            self.error(error)
            return
        dialog = GraphFormatDialog(self, run.result.figure.axes[0], style, xy=xy, grouped=grouped,
                                   imported_errors=imported_errors, initial_axis=axis)
        if position is not None:
            page, series_key = position
            dialog.tabs.setCurrentIndex(page)
            series_index = next((i for i, series in enumerate(dialog.series) if series.key == series_key), -1)
            if series_index >= 0:
                dialog.selector.setCurrentIndex(series_index)
        dependents = []
        try:
            if dialog.exec() != GraphFormatDialog.DialogCode.Accepted or dialog.result is None:
                return
            if dialog.grouped is None or dialog.grouped_update is not None or dialog.result != (run.style or {}):
                dependents = self.project.apply_format(
                    run,
                    dialog.result,
                    xy_update=dialog.xy_update,
                    xy_result=dialog.xy_result,
                    grouped_update=dialog.grouped_update,
                    grouped_result=dialog.grouped_result,
                    imported_error_edit=dialog.imported_error_edit,
                )
        except ValueError as error:
            self.error(error)
            return
        finally:
            dialog.deleteLater()
        self.show_sheet(*self.selected)
        self.update_actions()
        self.status(qt("qt.style_applied"))
        if dependents:
            self.refresh_runs(dependents)
        if dialog.followup == "type":
            self.change_graph_type()
        elif dialog.followup == "apply":
            key = dialog.series[dialog.series_index].key if dialog.series_index >= 0 else None
            return dialog.tabs.currentIndex(), key

    def _change_legend(self, run, options, label):
        from .legend import translate_legend_error

        try:
            changed = self.project.change_graph_style_option(run, LEGEND_OPTIONS_KEY, options, label)
        except ValueError as error:
            self.error(translate_legend_error(error))
            return
        if changed:
            self._after_style_batch((run.uid,), qt("qt.style_applied"))

    def format_legend(self, *, entry=None):
        from .legend import LegendEditor

        if not self.actions["format_legend"].isEnabled() or not self.settle_graph_draft():
            return
        project, reference = self.project, self.selected
        run = project.runs[reference[1]]
        figure = run.result.figure
        previous = deepcopy(run.style or {})
        dialog = LegendEditor(self, figure, previous.get(LEGEND_OPTIONS_KEY), entry=entry)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        options = dialog.result
        dialog.deleteLater()
        if (accepted and options is not None and self.project is project and self.selected == reference
                and reference[1] < len(project.runs) and project.runs[reference[1]] is run
                and run.result is not None and run.result.figure is figure and (run.style or {}) == previous):
            self._change_legend(run, options, tr("legend_editor.dialog_title"))

    def format_grouped_bar(self, *, target=None):
        from .grouped_bar_editor import GroupedBarEditor

        if not self.actions["format_grouped_bar"].isEnabled() or not self.settle_graph_draft():
            return
        project, reference = self.project, self.selected
        run = project.runs[reference[1]]
        figure = run.result.figure
        previous = deepcopy(run.style or {})
        records = previous.get(BAR_STYLES, [])

        def active():
            return (self.project is project and self.selected == reference and reference[1] < len(project.runs)
                    and project.runs[reference[1]] is run and run.result is not None
                    and run.result.figure is figure and (run.style or {}) == previous)

        def preview(values):
            if active():
                apply_bar_styles(figure, values)
                figure.canvas.draw_idle()

        dialog = GroupedBarEditor(self, grouped_bars(figure), records, preview, target=target)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        options = dialog.result
        dialog.deleteLater()
        if not active():
            return
        preview(records)
        if accepted:
            try:
                changed = project.change_graph_style_option(run, BAR_STYLES, options, tr("grouped_bar.title"))
            except ValueError as error:
                self.error(error)
                return
            if changed:
                self._after_style_batch((run.uid,), qt("qt.style_applied"))

    def reverse_legend(self):
        if not self.actions["reverse_legend"].isEnabled() or not self.settle_graph_draft():
            return
        run = self.project.runs[self.selected[1]]
        options = dict((run.style or {}).get(LEGEND_OPTIONS_KEY, {}))
        if not options.pop("reverse", False):
            options["reverse"] = True
        self._change_legend(run, options, qt("qt.reverse_legend"))

    def _apply_series_drawing_order(self, run, series, previous, order, label):
        record = xy_order_record(run.result.figure, series, previous, order) if order else []
        if record == list(previous):
            return
        try:
            changed = self.project.change_graph_style_option(run, XY_SERIES_ORDER, record, label)
        except ValueError as error:
            self.error(qt("qt.series_order_invalid") if str(error) == "Invalid XY series drawing order." else error)
            return
        if changed:
            self._after_style_batch((run.uid,), qt("qt.style_applied"))

    def _apply_grouped_series_order(self, run, metadata, requested):
        default = metadata["worksheet_order"]
        order = requested or default
        if order == metadata["series_order"]:
            return
        options = deepcopy(run.options)
        options.pop(GROUPED_SERIES_ORDER, None)
        if order != default:
            options[GROUPED_SERIES_ORDER] = order
        style = deepcopy(run.style or {})
        try:
            result = category_graph(self.project.input_frame(run), options, grouped=True)
            apply_style(result.figure, style)
            self.project.apply_format(run, style, grouped_update=options, grouped_result=result)
        except ValueError as error:
            from analisi.grouped_series_catalog import translate_grouped_error

            self.error(translate_grouped_error(error))
            return
        self._after_style_batch((run.uid,), qt("qt.style_applied"))

    def edit_series_drawing_order(self):
        from .series_order import SeriesOrderDialog, SeriesOrderEntry

        if not self.actions["series_drawing_order"].isEnabled() or not self.settle_graph_draft():
            return
        project, reference = self.project, self.selected
        run = project.runs[reference[1]]
        figure = run.result.figure
        result = run.result
        axes = figure.axes[0]
        style_before = deepcopy(run.style)
        options_before = deepcopy(run.options)
        grouped = grouped_graph_metadata(axes) if run.method == GROUPED_GRAPH else None
        if grouped is None:
            series = graph_series(axes)
            previous = list((style_before or {}).get(XY_SERIES_ORDER, ()))
            groups, defaults = xy_layer_groups(figure, series, previous), xy_layer_groups(figure, series)
        else:
            previous = deepcopy(options_before)
            groups = [(axes, [SeriesOrderEntry(name, name) for name in grouped["series_order"]])]
            defaults = [(axes, [SeriesOrderEntry(name, name) for name in grouped["worksheet_order"]])]
        dialog = SeriesOrderDialog(self, groups, defaults, axes, grouped=grouped is not None,
                                   preview_options=options_before, preview_style=style_before)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        order = dialog.order
        dialog.deleteLater()
        target_unchanged = (
            self.project is project and self.selected == reference
            and reference[1] < len(project.runs) and project.runs[reference[1]] is run
            and run.result is result and result is not None and run.result.figure is figure
            and run.style == style_before and run.options == options_before
            and run.calculation_error is None
            and (grouped is None or grouped_graph_metadata(figure.axes[0]) is grouped)
        )
        if accepted and order is not None and target_unchanged:
            if grouped is not None:
                requested = order
                visible = [name for name in grouped["series_order"]]
                saved = list((options_before or {}).get(GROUPED_SERIES_ORDER, []))
                if requested and requested != visible and any(name not in set(visible) for name in saved):
                    shown = set(visible)
                    pending = iter(requested)
                    merged = []
                    for name in saved:
                        if name in shown:
                            key = next(pending, None)
                            if key is not None:
                                merged.append(key)
                        else:
                            merged.append(name)
                    merged.extend(pending)
                    requested = merged
                self._apply_grouped_series_order(run, grouped, requested)
            elif list((run.style or {}).get(XY_SERIES_ORDER, ())) == previous:
                self._apply_series_drawing_order(run, series, previous, order, qt("qt.series_drawing_order"))

    def reverse_series_drawing_order(self):
        if not self.actions["reverse_series_drawing_order"].isEnabled() or not self.settle_graph_draft():
            return
        run = self.project.runs[self.selected[1]]
        figure = run.result.figure
        if run.method == GROUPED_GRAPH:
            grouped = grouped_graph_metadata(figure.axes[0])
            self._apply_grouped_series_order(run, grouped, grouped["series_order"][::-1])
            return
        series = graph_series(figure.axes[0])
        previous = list((run.style or {}).get(XY_SERIES_ORDER, ()))
        groups = xy_layer_groups(figure, series, previous)
        order = [item.key for _, group in groups for item in reversed(group)]
        self._apply_series_drawing_order(run, series, previous, order, qt("qt.reverse_series_drawing_order"))

    def reorder_bubble_legend(self, run, role):
        if not self.actions["bubble_style"].isEnabled() or not self.settle_graph_draft():
            return
        from .bubble_style import edit_bubble_level_order

        project, reference = self.project, self.selected
        figure = run.result.figure
        section = deepcopy((run.style or {}).get("bubble") or {})
        order = edit_bubble_level_order(self, describe_bubble_artists(figure), role, section.get("level_orders", {}))
        if (order is None or self.project is not project or self.selected != reference
                or reference[1] >= len(project.runs) or project.runs[reference[1]] is not run
                or run.result is None or run.result.figure is not figure):
            return
        if order:
            section["level_orders"] = order
        else:
            section.pop("level_orders", None)
        try:
            changed = project.change_graph_style_option(run, "bubble", section, tr("bubble.style.level_order.title"))
        except ValueError as error:
            self.error(error)
            return
        if changed:
            self.show_sheet(*reference)
            self.status(qt("qt.style_applied"))

    def edit_bubble_style(self):
        """Preview the encoding and store one undoable change."""
        if not self.actions["bubble_style"].isEnabled() or not self.settle_graph_draft():
            return
        from .bubble_style import BubbleStyleDialog

        project, reference = self.project, self.selected
        run = project.runs[reference[1]]
        figure = run.result.figure
        confirmed = deepcopy(run.style or {})
        dialog = BubbleStyleDialog(self, figure, confirmed.get("bubble"), full_style=confirmed)
        QShortcut(QKeySequence("F1"), dialog, self.show_shortcuts)
        try:
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            section = dialog.result
        finally:
            dialog.deleteLater()
        if (self.project is not project or self.selected != reference or reference[1] >= len(project.runs)
                or project.runs[reference[1]] is not run or run.result is None or run.result.figure is not figure):
            return
        try:
            changed = project.change_graph_style_option(run, "bubble", section, tr("bubble.style.title"))
        except ValueError as error:
            self.error(error)
            return
        if changed:
            self.show_sheet(*reference)
            self.status(qt("qt.style_applied"))

    def edit_plot_insets(self):
        """Format Graph -> Plot Insets...: edit up to 4 zoom insets in one undoable step."""
        from .plot_insets import PlotInsetsDialog

        if not self.actions["plot_insets"].isEnabled() or not self.settle_graph_draft():
            return
        if self.insets.controller is not None and self.insets.controller.mode is not None:
            self.insets.controller.set_mode(None)
        project, reference = self.project, self.selected
        run = project.runs[reference[1]]
        figure = run.result.figure
        primary = figure.axes[0]
        confirmed = deepcopy(run.style or {})

        def active():
            return (self.project is project and self.selected == reference and reference[1] < len(project.runs)
                    and project.runs[reference[1]] is run and run.result is not None
                    and run.result.figure is figure and (run.style or {}) == confirmed)

        def preview(records):
            if not active():
                return
            if records is None:
                apply_style(figure, confirmed)
                figure.canvas.draw_idle()
                return
            candidate = deepcopy(confirmed)
            if records:
                candidate[PLOT_INSETS] = deepcopy(records)
            else:
                candidate.pop(PLOT_INSETS, None)
            try:
                apply_style(figure, candidate)
            except ValueError as error:
                apply_style(figure, confirmed)
                figure.canvas.draw_idle()
                raise ValueError(translate_insets_error(error)) from error
            reason = insets_reason(figure) if records else None
            if reason:
                apply_style(figure, confirmed)
                figure.canvas.draw_idle()
                raise ValueError(translate_insets_error(ValueError(reason)))
            figure.canvas.draw_idle()

        dialog = PlotInsetsDialog(
            self, primary, confirmed.get(PLOT_INSETS) or [],
            preview=preview, busy=self.busy)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        records = dialog.result
        dialog.deleteLater()
        if not active():
            return
        preview(None)
        if not accepted or records is None:
            return
        try:
            changed = project.change_graph_style_option(
                run, PLOT_INSETS, records if records else None, tr("plot_insets.title"))
        except ValueError as error:
            self.error(translate_insets_error(error))
            return
        if changed:
            self._after_style_batch((run.uid,), qt("qt.style_applied"))
            self.insets.sync()

    def graph_style_presets(self):
        """Graph → Figure styles…: preview a saved style on the graph on screen and commit it once."""
        from .graph_style_preset_dialog import GraphStylePresetDialog, message as preset_message, t as preset_text
        from .graph_style_presets import PresetLibrary

        if self.busy() or not self.selected or self.selected[0] != "graph":
            return
        index = self.selected[1]
        run = self.project.runs[index]
        problem = self.project.graph_format_problem(run)
        if problem:
            self.error(problem)
            return
        if not self.settle_graph_draft():
            return
        figure = run.result.figure
        confirmed = deepcopy(run.style or {})
        dialog = GraphStylePresetDialog(self, figure, self._figure_canvas(figure), confirmed, PresetLibrary())
        accepted = dialog.exec() == GraphStylePresetDialog.DialogCode.Accepted and dialog.result is not None
        style = dialog.result
        dialog.deleteLater()
        if not accepted:
            return
        # The dialog was modal, but the graph is read again before anything is stored.
        current = self.project.runs[index] if index < len(self.project.runs) else None
        if (self.selected != ("graph", index) or current is not run or run.result is None
                or run.result.figure is not figure or (run.style or {}) != confirmed):
            self.error(preset_text("changed"))
            return
        try:
            validate_graph_style(figure.axes[0], style)
            apply_style(figure, style)
        except ValueError as error:
            try:
                apply_style(figure, confirmed)
            except ValueError:
                pass
            self.error(preset_message(error))
            return
        self.commit_style(run, style)
        self.show_sheet(*self.selected)
        self.status(preset_text("applied"))

    def _after_style_batch(self, changed_uids, status_text):
        """Refresh the visible sheet, Inspector, gallery or layout after a batch style commit/undo/redo."""
        if self.gallery is not None:
            self.gallery.sync()
        elif self.selected is not None and self.selected[0] in {"result", "graph", "layout", "saved-layout"}:
            self.show_sheet(*self.selected)
        elif (self.selected is not None and self.selected[0] == "data" and self.page is not None
              and self.page.worksheet_preview is not None and self.page.worksheet_preview.enabled):
            self.page.worksheet_preview.refresh()
        self.update_title()
        self.update_actions()
        if status_text:
            self.status(status_text)

    def batch_figure_styles(self):
        """Change → Apply style to multiple graphs…: apply one saved style atomically to chosen graphs."""
        from .batch_figure_styles_dialog import (BatchFigureStylesDialog, batch_message, batch_style_rows,
                                                 format_summary, t as batch_style_text)
        from .graph_style_presets import PresetLibrary

        if self.busy():
            return
        if not self.settle_graph_draft():
            return
        project = self.project
        rows = batch_style_rows(project)
        if not rows:
            self.error(batch_style_text("no_graphs"))
            return
        current_uid = None
        if self.gallery is None and self.selected and self.selected[0] == "graph":
            current_uid = project.runs[self.selected[1]].uid
        expected = {
            row.uid: (row.run, row.run.result,
                      row.run.result.figure if row.run.result is not None else None,
                      deepcopy(row.run.style or {}))
            for row in rows if row.eligible
        }
        dialog = BatchFigureStylesDialog(self, project, rows, PresetLibrary(), current_uid=current_uid)
        accepted = dialog.exec() == BatchFigureStylesDialog.DialogCode.Accepted and dialog.result is not None
        payload = dialog.result
        dialog.deleteLater()
        if not accepted:
            return
        if self.project is not project or self.busy():
            self.error(batch_style_text("changed"))
            return
        selected_uids, preset = payload
        try:
            outcome = project.commit_style_batch(selected_uids, preset, expected=expected)
        except Exception as error:  # noqa: BLE001 - report validation or figure failure without partial writes
            self.error(batch_message(error))
            return
        summary = format_summary(outcome)
        self.last_batch_style_summary = summary
        if outcome.changed_uids:
            self._after_style_batch(outcome.changed_uids, summary)
        else:
            self.status(summary)

    def _figure_canvas(self, figure):
        """The canvas that shows ``figure`` on the active page, if any."""
        for canvas in getattr(self.page, "canvases", ()) or ():
            if canvas.figure is figure:
                return canvas
        return None

    def new_layout(self, *, edit=False):
        if self.busy():
            return
        key = self.selected[1] if edit and self.selected and self.selected[0] == "layout" else None
        if edit and (key is None or self.project.sheet_locked(("layout", key))):
            return
        current = self.project.layouts[key] if key is not None else None
        candidates = self.project.layout_candidates(current)
        from .layout_dialog import LayoutDialog
        dialog = LayoutDialog(
            self, candidates, current,
            table_specs=self.project.layout_table_specs(current) if current is not None else (),
            linked_figures=self.project.linked_graph_views if current is not None and current.graph_links else None,
        )
        try:
            if dialog.exec() != LayoutDialog.DialogCode.Accepted or dialog.result is None or dialog.result == current:
                return
            key = self.project.put_layout(dialog.result, key)
        except ValueError as error:
            self.error(error)
            return
        finally:
            dialog.deleteLater()
        self.open_sheet(("layout", key))

    def layout_drag_graph(self, reference):
        if not (reference and reference[0] == "graph" and 0 <= reference[1] < len(self.project.runs)
                and self.navigator.dragEnabled() and self.selected):
            return None
        run = self.project.runs[reference[1]]
        if self.selected[0] == "saved-layout":
            if any(item is run for item in self.project.imported_layout_candidates()):
                return run.uid
        elif (self._active_layout_selection() is not None and run.result is not None
              and run.result.figure is not None):
            return run.uid
        return None

    def replace_layout_graph(self):
        if not self.actions["replace_layout_graph"].isEnabled():
            return
        if self.selected and self.selected[0] == "saved-layout":
            self.place_imported_layout_graph(self.selected[1], None, occupied=True)
            return
        controller = self._active_layout_selection()
        if controller is not None:
            slot, = controller.selected
            self.place_layout_graph(slot)

    def _layout_origin(self, controller):
        if controller is None or len(controller.selected) != 1:
            return None
        slot, = controller.selected
        if (link := controller.layout.graph_link(slot)) is not None:
            return link, None
        if (reference := controller.layout.panels[slot]) is not None:
            return reference, self.sessions.active
        return None

    def go_to_layout_origin(self):
        if origin := self._layout_origin(self._active_layout_selection()):
            self._open_graph_origin(*origin)

    def _open_graph_origin(self, reference, session):
        from .layout_transfer import graph_origin_index, read_graph_origin

        if not self.prepare_project_change(lambda: self._open_graph_origin(reference, session)):
            return
        path = Path(reference.path) if session is None else None

        def failed(error):
            message = qt("qt.layout_link_missing") if isinstance(error, FileNotFoundError) else str(error)
            self.error(qt("qt.layout_go_origin_failed", error=message))

        if path is not None:
            session = self.sessions.find(path)
        if session is not None:
            if session not in self.sessions.items:
                return
            try:
                index = graph_origin_index(session.project, reference)
            except ValueError as error:
                failed(error)
                return
            if session is not self.sessions.active:
                self._activate(session)
            self.open_sheet(("graph", index))
            return
        if not self.room_for_project():
            self.error(qt("qt.too_many_projects", count=MAX_PROJECT_TABS))
            return

        def opened(future, cancelled):
            if cancelled:
                return
            try:
                source, index = future.result()
            except Exception as error:
                failed(error)
                return
            if source.origin is not None:
                source.dirty = False
            self._put_project(source, reuse=self.project.is_empty())
            remember_project(path)
            self.open_sheet(("graph", index))

        self._start(self.worker.submit(read_graph_origin, reference), CalculationControl(), opened,
                    qt("qt.layout_source_loading"))

    def place_layout_graph(self, panel=None):
        project, reference = self.project, self.selected
        if self.busy() or not reference or project.sheet_locked(reference):
            return
        if reference[0] == "saved-layout":
            self.place_imported_layout_graph(reference[1], panel)
            return
        if reference[0] != "layout":
            return
        key = reference[1]
        layout = project.layouts[key]
        if panel is None and not any(slot not in layout.arrangement.locked for slot in layout.empty_panels):
            return
        if panel is not None and (not 0 <= panel < len(layout.panels) or panel in layout.arrangement.locked):
            return
        candidates = project.layout_candidates()
        current = layout.panels[panel] if panel is not None else None
        if current is not None and all(run.reference != current for run in candidates):
            existing = next((run for run in project.runs if run.reference == current), None)
            if existing is not None:
                candidates.insert(0, existing)
        from .layout_dialog import LayoutGraphDialog
        dialog = LayoutGraphDialog(self, layout, candidates, panel)
        try:
            choice = dialog.exec()
            if choice == LayoutGraphDialog.DialogCode.Rejected:
                return
            if (self.project is not project or self.selected != reference or self.busy()
                    or key >= len(project.layouts) or project.layouts[key] is not layout
                    or project.sheet_locked(reference)):
                return
            if choice == LayoutGraphDialog.EDIT_GEOMETRY:
                self.edit_layout_geometry()
                return
            if choice == LayoutGraphDialog.GO_ORIGIN:
                self._open_graph_origin(*dialog.origin)
                return
            slot, graph = dialog.panels.currentData(), dialog.graphs.currentData()
            if graph == dialog.CURRENT_PICTURE:
                return
            picture = dialog.embed.isEnabled() and dialog.embed.isChecked()
            source, figure = dialog.source_project, dialog.source_figure
            method, prefix = dialog.method.currentData(), dialog.prefix.text()
            source_path = dialog.source_path
        finally:
            dialog.deleteLater()
        if source is not None:
            if figure is None:
                return
            if method in {"picture", "live"}:
                link = None
                if method == "live":
                    from .layout_transfer import make_graph_link

                    try:
                        link = make_graph_link(source, source_path, graph)
                    except ValueError as error:
                        self.error(qt("qt.layout_source_error", error=error))
                        return
                self._assign_layout_graph(key, slot, graph, picture=True, external_figure=figure, link=link)
                return
            from .layout_transfer import prepare_family

            control = CalculationControl()
            destination = (project.tables.copy(), tuple(project.layouts), tuple(project.info_sheets.values()))

            def place(outcome):
                if key < len(project.layouts) and project.layouts[key] is layout and self.selected == reference:
                    bundle, runs, run = outcome
                    self._assign_layout_graph(key, slot, run.reference, external_figure=run.result.figure,
                                              imported=(bundle, runs))

            self._family_job(lambda: prepare_family(source, graph, destination, prefix, control), control,
                             running=tr("family.copying"), cancelled=tr("family.cancelled"), failed="family.failed",
                             finish=place, discard_when_cancelled=True)
            return
        self._assign_layout_graph(key, slot, graph, picture=picture)

    def place_imported_layout_graph(self, index, panel, *, occupied=False):
        from .layout_dialog import LayoutGraphDialog

        project, reference = self.project, self.selected
        if self.busy() or reference != ("saved-layout", index) or project.sheet_locked(reference):
            return
        run = project.runs[index]
        slots = editable_positioned_slots(run.options.get(ZIP_LAYOUT), occupied=occupied)
        candidates = project.imported_layout_candidates()
        if not slots or (panel is not None and panel not in slots) or (not occupied and not candidates):
            return
        original = run.options
        dialog = LayoutGraphDialog(self, None, candidates, panel, imported_slots=slots,
                                   occupied_layout=run if occupied else None)
        try:
            choice = dialog.exec()
            if self.project is not project or self.selected != reference or run.options is not original or self.busy():
                return
            if choice == LayoutGraphDialog.GO_ORIGIN:
                self._open_graph_origin(*dialog.origin)
                return
            if choice != LayoutGraphDialog.DialogCode.Accepted:
                return
            selected = dialog.graphs.currentData()
            if selected == LayoutGraphDialog.CURRENT_IMPORTED or (selected is not None and dialog.source_figure is None):
                return
            graph = dialog.runs.get(selected)
            self._assign_imported_layout_graph(run, dialog.panels.currentData(), graph, dialog.source_figure,
                                               picture=dialog.embed.isChecked(), occupied=occupied)
        finally:
            dialog.deleteLater()

    def _assign_imported_layout_graph(self, run, slot, graph, figure, *, picture, occupied):
        try:
            if self.project.put_imported_layout_panel(run, slot, graph, figure, picture=picture, occupied=occupied):
                self._refresh_imported_layout()
                return True
        except (ValueError, RuntimeError, TypeError, OverflowError, OSError) as error:
            self.error(ui(str(error)))
        return False

    def _selected_layout_text(self, controller):
        if controller is None or controller.locked or len(controller.selected) != 1:
            return None
        layout = self.project.runs[self.selected[1]].options[ZIP_LAYOUT]
        first_text = len(controller.panels) - len(layout.get("texts", ()))
        index, = controller.selected
        return index - first_text if index >= first_text else None

    def edit_layout_text(self, index=None, *, insert=False):
        controller = self._active_positioned_selection()
        if controller is None or (not insert and controller.locked):
            return
        project = self.project
        run = project.runs[self.selected[1]]
        options = run.options
        layout = options[ZIP_LAYOUT]
        if insert:
            if not can_duplicate_positioned_panels(layout, 1):
                return
            record = {"text": "", "font": "Arial", "size": 12}
        else:
            if index is None:
                index = self._selected_layout_text(controller)
            if index is None:
                return
            record = layout["texts"][index]
        from .layout_note_dialog import LayoutNoteDialog

        dialog = LayoutNoteDialog(self, record, insert=insert)
        try:
            while dialog.exec() == QDialog.DialogCode.Accepted:
                if self._active_positioned_selection() is not controller or run.options is not options:
                    return
                value, styles = dialog.text_and_styles()
                font, size = dialog.font_settings()
                typography = dict(note_styles=styles, font=font, size=size, align=dialog.alignment.currentData())
                try:
                    if insert:
                        if project.add_imported_layout_text(run, value, **typography):
                            self._refresh_imported_layout((len(controller.panels),))
                    elif project.edit_imported_layout_text(run, index, value, **typography):
                        self._refresh_imported_layout(controller.selected)
                except (ValueError, TypeError, RuntimeError, OverflowError, OSError) as error:
                    self.error(ui(str(error)))
                    if insert:
                        continue
                return
        finally:
            dialog.deleteLater()

    def remove_layout_text(self):
        controller = self._active_positioned_selection()
        index = self._selected_layout_text(controller)
        if index is None:
            return
        run = self.project.runs[self.selected[1]]
        try:
            if self.project.remove_imported_layout_text(run, index):
                self._refresh_imported_layout()
        except (ValueError, TypeError, RuntimeError, OverflowError, OSError) as error:
            self.error(ui(str(error)))

    def _refresh_imported_layout(self, selection=()):
        view = getattr(self.page, "figure_view", None)
        fit, scroll = (view.fit_page, view.verticalScrollBar().value()) if isinstance(view, ImportedPaperPreview) else (False, 0)
        self.show_sheet(*self.selected)
        if isinstance(getattr(self.page, "figure_view", None), ImportedPaperPreview):
            self.plot_tools.fit_action.setChecked(fit)
            self.page.figure_view.verticalScrollBar().setValue(scroll)
        if selection and (updated := self._active_positioned_selection()) is not None:
            updated.select(selection)
            updated.canvas.setFocus()

    def _drop_imported_layout_graph(self, run, target, graph, active):
        if not active():
            return
        occupied, slot = target
        picture = graph.method != SAVED_XY or ZIP_SPARSE_XY not in graph.options

        def commit(figure):
            if active() and self._assign_imported_layout_graph(run, slot, graph, figure,
                                                               picture=picture, occupied=occupied) and picture:
                self.status(qt("qt.imported_layout_drop_picture"))

        if graph.result is not None:
            commit(graph.result.figure)
            return
        try:
            frame = self.project.input_frame(graph)
        except ValueError as error:
            self.error(ui(str(error)))
            return

        control = CalculationControl()

        def finished(future, cancelled):
            if cancelled or not active():
                return
            try:
                commit(future.result().figure)
            except Exception as error:
                self.error(ui(str(error)))

        self._start(self.worker.submit(compute, graph, frame, control), control, finished, qt("qt.layout_source_loading"))

    def _assign_layout_graph(self, key, slot, graph, *, picture=False, external_figure=None, imported=None, link=None):
        layout = self.project.layouts[key]
        if slot is None or slot in layout.arrangement.locked:
            return
        previous = layout.arrangement.picture(slot)
        if previous is None and not picture and layout.panels[slot] == graph:
            return
        figure = external_figure
        if figure is None and graph is not None:
            run = next((run for run in self.project.layout_candidates() if run.reference == graph), None)
            if run is None:
                return
            figure = run.result.figure
        controller = self._active_layout_selection()
        retained = {index: tuple(size) for index, *size in layout.arrangement.empty_sizes}
        pictures = {index: (w, h, pdf) for index, w, h, pdf in layout.arrangement.pictures if index != slot}
        links = tuple((index, value) for index, value in layout.graph_links if index != slot)
        replacing = graph is not None and (slot not in layout.empty_panels or slot in retained)
        if graph is None:
            if controller is None:
                return
            old = controller.panels[slot]
            retained[slot] = tuple(map(float, old.size))
            if previous is not None and hasattr(old.figure, "_trama_layout_picture_size"):
                retained[slot] += old.figure._trama_layout_picture_size
        else:
            retained.pop(slot, None)
        panels = list(layout.panels)
        panels[slot] = graph
        clear = layout.arrangement.clear_backgrounds
        if figure is None or (picture and link is None) or getattr(figure, "_trama_frozen_pdf", None):
            clear = tuple(index for index in clear if index != slot)
        arrangement = replace(layout.arrangement, empty_sizes=tuple((index, *size) for index, size in retained.items()),
                              pictures=tuple((index, *record) for index, record in pictures.items()),
                              clear_backgrounds=clear)
        candidate = replace(layout, panels=panels, arrangement=arrangement, graph_links=links)
        manual = any(entry[0] == slot for entries in (layout.arrangement.scales, layout.arrangement.offsets,
                                                      layout.arrangement.rotations, layout.arrangement.crops)
                     for entry in entries)
        if picture and (graph is None or controller is None):
            return
        if graph is not None and controller is not None and (replacing or manual or picture or imported is not None):
            if external_figure is None:
                figures = self.project.layout_figures(candidate)
            else:
                figures = self.project.layout_figures(layout)
                if figures is not None:
                    figures = tuple(external_figure if index == slot else value for index, value in enumerate(figures))
            if figures is None:
                return
            resolved_leg, _, reserve = self.project.layout_legend_info(candidate, figures)
            planned = plan_panels(candidate.columns, figures, candidate.paper, panel_size=candidate.panel_size,
                                  axis_alignment=candidate.axis_alignment, arrangement=candidate.arrangement,
                                  legend_reserve=reserve, hidden_legend_slots=resolved_leg.hidden_slots)
            old = controller.panels[slot]
            arrangement = candidate.arrangement
            if replacing:
                try:
                    box, crop = replacement_geometry(old, planned[slot], controller.page)
                except ValueError:
                    self.status(qt("qt.layout_replacement_crop"))
                    return
                arrangement = with_appearance(arrangement, slot, old.angle, old.border, crop)
            else:
                left, top, right, bottom = panel_rectangle(old)
                width, height = planned[slot].oriented_size
                scale = min((right - left) / width, (bottom - top) / height)
                box = (left + (right - left - width * scale) / 2,
                       top + (bottom - top - height * scale) / 2, scale)
            try:
                if picture:
                    from analisi.layout_picture import capture_picture
                    try:
                        with planned[slot].render() as source:
                            pictures[slot] = capture_picture(source)
                    except (ValueError, RuntimeError, OSError):
                        self.status(qt("qt.layout_picture_failed"))
                        return
                    panels = [None if index == slot else ref for index, ref in enumerate(panels)]
                    arrangement = replace(arrangement, pictures=tuple((index, *record) for index, record in pictures.items()))
                    if link is not None:
                        links += ((slot, link),)
                candidate = replace(candidate, panels=panels, graph_links=links,
                                    arrangement=positioned(arrangement, planned, {slot: box}, controller.page))
            except ValueError:
                self.status(qt("qt.layout_geometry_limits"))
                return
        self.project.put_layout(candidate, key, family=imported)
        if link is not None:
            from .live_layout import LinkedGraphView

            self.live_layout.allow(link)
            self.project.set_linked_graph_views({link: LinkedGraphView(figure=external_figure)})
        self.open_sheet(("layout", key))
        refreshed = self._active_layout_selection()
        if refreshed is not None and (replacing or graph is None or picture or imported is not None):
            refreshed.select((slot,))

    def _active_layout_selection(self):
        controller = getattr(self.page, "layout_selection", None)
        return controller if controller is not None and controller.enabled() else None

    def _active_positioned_selection(self):
        controller = getattr(self.page, "positioned_selection", None)
        return controller if controller is not None and controller.enabled() else None

    def _layout_scalable(self, controller):
        if controller.layout is None:
            grouped = {index for members in controller.arrangement.groups for index in members}
            unavailable = grouped.union(controller.arrangement.locked)
            return tuple(index for index in self.page.positioned_sizes if index not in unavailable)
        return tuple(index for index, panel in enumerate(controller.panels)
                     if panel.figure is not None and index not in controller.layout.arrangement.locked)

    def _layout_centerable(self, controller):
        if controller is None:
            return ()
        if controller.layout is not None and controller.selected:
            return () if controller.locked else tuple(controller.selected)
        arrangement = controller.arrangement
        locked = set(arrangement.locked)
        count = self.page.positioned_slot_count if controller.layout is None else len(controller.panels)
        objects = arrangement.objects(range(count))
        return tuple(index for members in objects if locked.isdisjoint(members) for index in members)

    def update_layout_arrangement_actions(self):
        controller = self._active_layout_selection()
        objects = controller.objects if controller else ()
        movable = bool(controller and not controller.locked)
        positioned_selection = self._active_positioned_selection()
        selected_text = self._selected_layout_text(positioned_selection) is not None
        self.actions["edit_layout_text"].setEnabled(selected_text)
        self.actions["remove_layout_text"].setEnabled(selected_text)
        self.actions["insert_layout_text"].setEnabled(
            positioned_selection is not None
            and can_duplicate_positioned_panels(self.project.runs[self.selected[1]].options[ZIP_LAYOUT], 1)
        )
        arrangable = controller or positioned_selection
        selected_objects = arrangable.objects if arrangable is not None else ()
        self.actions["nudge"].setEnabled(bool(selected_objects and not arrangable.locked)
                                         or self.drawing.can_nudge())
        can_align = len(selected_objects) >= 2 and not arrangable.locked
        can_distribute = len(selected_objects) >= 3 and not arrangable.locked
        for key in ("layout_align_edges", *(f"layout_{mode}" for mode in LAYOUT_EDGES)):
            self.actions[key].setEnabled(can_align)
        for key in ("layout_distribute", *(f"layout_{mode}" for mode in LAYOUT_DISTRIBUTIONS)):
            self.actions[key].setEnabled(can_distribute)
        axes = can_align and all(len(obj) == 1 and not arrangable.panels[obj[0]].angle
                                 and (arrangable.panels[obj[0]].figure is not None
                                      or arrangable.panels[obj[0]].bounds is not None)
                                 for obj in selected_objects)
        for mode in LAYOUT_AXIS_ALIGNMENT:
            self.actions[f"layout_{mode}"].setEnabled(axes)
        self.actions["layout_group"].setEnabled(can_align)
        self.actions["layout_front"].setEnabled(bool(selected_objects))
        self.actions["layout_back"].setEnabled(bool(selected_objects))
        arr_count = len(arrangable.panels) if arrangable is not None else 0
        self.actions["layout_forward"].setEnabled(
            arrangable is not None
            and step_layered(arrangable.arrangement, arrangable.selected, arr_count, forward=True) is not None
        )
        self.actions["layout_backward"].setEnabled(
            arrangable is not None
            and step_layered(arrangable.arrangement, arrangable.selected, arr_count, forward=False) is not None
        )
        center = self.actions["layout_center_page"]
        center.setEnabled(bool(self._layout_centerable(arrangable)))
        duplicate = (bool(objects) and len(controller.selected) + len(controller.panels) <= PANEL_LIMIT)
        if positioned_selection is not None:
            layout = self.project.runs[self.selected[1]].options[ZIP_LAYOUT]
            duplicate = can_duplicate_positioned_panels(layout, len(positioned_selection.selected))
        self.actions["layout_duplicate"].setEnabled(duplicate)
        single = movable and len(controller.selected) == 1
        self.actions["layout_position"].setEnabled(single or (
            positioned_selection is not None and not positioned_selection.locked
            and len(positioned_selection.selected) == 1))
        reference = self.selected
        imported = False
        if reference and reference[0] == "saved-layout" and not self.busy() and not self.project.sheet_locked(reference):
            run = self.project.runs[reference[1]]
            imported = run.result is not None and bool(editable_positioned_slots(run.options.get(ZIP_LAYOUT),
                                                                                occupied=True))
        self.actions["replace_layout_graph"].setEnabled(
            imported or (single and next(iter(controller.selected)) not in controller.layout.empty_panels))
        background = self.actions["layout_clear_background"]
        slot = next(iter(controller.selected)) if single else None
        figure = controller.panels[slot].figure if slot is not None else None
        background.setEnabled(figure is not None and not getattr(figure, "_trama_frozen_pdf", None)
                              and not hasattr(figure, "_trama_layout_picture_pdf"))
        background.setChecked(slot is not None and slot in controller.layout.arrangement.clear_backgrounds)
        self.actions["layout_go_origin"].setEnabled(self._layout_origin(controller) is not None)
        equalize = self.actions["layout_equalize"]
        sizes = getattr(self.page, "positioned_sizes", None)
        equalize.setText(qt("qt.layout_equalize_size" if sizes is not None else "qt.layout_equalize"))
        equalize.setEnabled(arrangable is not None and len(self._layout_scalable(arrangable)) >= 2)
        self.actions["layout_ungroup"].setEnabled(bool(arrangable and not arrangable.locked)
                                                 and any(len(obj) > 1 for obj in selected_objects))
        lock = self.actions["layout_lock"]
        lock.setEnabled(bool(selected_objects))
        locked = bool(selected_objects) and arrangable.selected.issubset(arrangable.arrangement.locked)
        lock.setText(qt("qt.layout_unlock" if locked else "qt.layout_lock"))
        # Commands common to panels and drawings keep one QAction, including its shortcuts.
        is_layout = bool(self.selected and self.selected[0] in ("layout", "saved-layout"))
        for key in ("layout_align_x", "layout_align_y", "layout_equalize"):
            self.actions[key].setVisible(is_layout)
        for key in ("align_edges", "distribute", "front", "back", "center_page", "position", "duplicate"):
            action = self.actions[f"layout_{key}"]
            caption = qt(f"qt.layout_{key}" if is_layout else f"qt.object_{key}")
            if action.menu() is not None:
                action.menu().setTitle(caption)
            else:
                action.setText(caption)
        drawing = self.drawing.selection()
        if not is_layout:
            lock.setText(qt("qt.object_unlock" if drawing and drawing.unlock else "qt.object_lock"))
        for command in ("duplicate", "center_page"):
            action = self.actions[f"layout_{command}"]
            tip = qt(f"qt.layout_{command}_tip") if is_layout else action.text()
            if command == "center_page" and positioned_selection:
                tip = qt("qt.positioned_center_page_tip")
            action.setToolTip(tip)
            action.setStatusTip(tip)
        if drawing is not None:
            for command in (*LAYOUT_EDGES, *LAYOUT_DISTRIBUTIONS, "front", "back", "forward", "backward",
                            "lock", "group", "ungroup", "center_page", "duplicate", "position"):
                self.actions[f"layout_{command}"].setEnabled(drawing.enabled(command))
            self.actions["layout_align_edges"].setEnabled(drawing.enabled("left"))
            self.actions["layout_distribute"].setEnabled(drawing.enabled("distribute_x"))
            self.actions["nudge"].setEnabled(not drawing.locked)
        self.drawing.sync_cut()
        # Group shortcuts belong to the selected objects while their canvas is active.
        for key, shortcut in (("new_graph", "Ctrl+G"), ("gallery", "Ctrl+Shift+G")):
            shortcuts = [] if selected_objects or drawing else [QKeySequence(shortcut)]
            if self.actions[key].shortcuts() != shortcuts:
                self.actions[key].setShortcuts(shortcuts)
        if (dock := getattr(self.page, "layout_objects_dock", None)) is not None and not dock._syncing:
            dock.sync_selection_from_controller()

    def _commit_layout_arrangement(self, controller, arrangement):
        if arrangement == controller.layout.arrangement:
            return
        candidate = replace(controller.layout, arrangement=arrangement)
        self._commit_layout_selection(candidate, controller.selected)

    def _commit_layout_selection(self, candidate, selected):
        key = self.selected[1]
        self.project.put_layout(candidate, key)
        self.open_sheet(("layout", key))
        refreshed = self._active_layout_selection()
        if refreshed is not None:
            refreshed.select(selected)
            refreshed.canvas.setFocus()

    def nudge(self):
        """Return the keyboard to the selected objects, without stealing arrows from other views."""
        page = self.page
        layout = self._active_layout_selection() or self._active_positioned_selection()
        if layout is not None:
            if not layout.selected or layout.locked:
                return
            message = qt("qt.nudge_layout")
        elif self.drawing.can_nudge():
            message = qt("qt.nudge_shape")
        else:
            return

        dialog = QMessageBox(self)
        dialog.setOption(QMessageBox.Option.DontUseNativeDialog)
        dialog.setIcon(QMessageBox.Icon.Information)
        dialog.setWindowTitle(qt("qt.nudge_title"))
        dialog.setText(message)
        dialog.setStandardButtons(QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel)
        dialog.setDefaultButton(QMessageBox.StandardButton.Ok)
        dialog.setEscapeButton(QMessageBox.StandardButton.Cancel)
        QShortcut(QKeySequence("F1"), dialog, self.show_shortcuts)
        try:
            answer = dialog.exec()
        finally:
            dialog.deleteLater()
        if answer != QMessageBox.StandardButton.Ok or self.page is not page:
            return
        if layout is not None:
            if layout.enabled() and layout.selected and not layout.locked:
                layout.canvas.setFocus(Qt.FocusReason.OtherFocusReason)
        elif self.drawing.can_nudge() and self.drawing.start("select"):
            self.drawing.canvas.setFocus(Qt.FocusReason.OtherFocusReason)

    def center_layout_panels(self):
        if self.drawing.selection():
            return self.drawing.arrange_selection("center_page")
        positioned_selection = self._active_positioned_selection()
        controller = self._active_layout_selection() or positioned_selection
        indices = self._layout_centerable(controller)
        if indices:
            shifts = center_on_page(controller.panels, indices, controller.page)
            if positioned_selection is not None:
                self.page.apply_positioned_shifts(shifts)
                return
            self._commit_layout_arrangement(controller, translated(controller.layout.arrangement,
                                                                    shifts, controller.page))

    def duplicate_layout_panels(self):
        if self.drawing.selection():
            return self.drawing.arrange_selection("duplicate")
        if not self.actions["layout_duplicate"].isEnabled():
            return
        if (positioned_selection := self._active_positioned_selection()) is not None:
            run = self.project.runs[self.selected[1]]
            try:
                selected = self.project.duplicate_imported_layout_panels(run, positioned_selection.selected)
            except (ValueError, RuntimeError, TypeError, OverflowError, OSError) as error:
                self.error(ui(str(error)))
                return
            if selected:
                self._refresh_imported_layout(selected)
            return
        controller = self._active_layout_selection()
        if controller is None:
            return
        try:
            candidate = copy_layout_panels(controller.layout, controller.panels, controller.selected)
        except ValueError:
            self.status(qt("qt.layout_geometry_limits"))
            return
        self._commit_layout_selection(candidate, range(len(controller.panels), len(candidate.panels)))

    def toggle_layout_panel_background(self):
        controller = self._active_layout_selection()
        if controller is None or not self.actions["layout_clear_background"].isEnabled():
            return
        slot, = controller.selected
        arrangement = controller.layout.arrangement
        cleared = set(arrangement.clear_backgrounds)
        clear = slot not in cleared
        cleared.symmetric_difference_update((slot,))
        if controller.layout.graph_link(slot) is not None:
            # Keep the last drawing usable even when its source is offline on the next launch.
            from analisi.layout_picture import capture_picture

            try:
                picture = capture_picture(controller.panels[slot].figure, clear_background=clear)
            except (ValueError, RuntimeError, OSError):
                self.status(qt("qt.layout_picture_failed"))
                self.update_layout_arrangement_actions()
                return
            arrangement = replace(arrangement, pictures=tuple(
                (slot, *picture) if entry[0] == slot else entry for entry in arrangement.pictures))
        self._commit_layout_arrangement(controller, replace(arrangement, clear_backgrounds=tuple(sorted(cleared))))

    def move_layout_selection(self, shift):
        controller = self._active_layout_selection()
        if controller is not None and controller.selected and not controller.locked:
            shifts = {index: shift for index in controller.selected}
            self._commit_layout_arrangement(controller,
                                            translated(controller.layout.arrangement, shifts, controller.page))

    def _apply_layout_geometry(self, controller, targets, *, appearance=None, picture_size=None):
        sizes = None
        if appearance is not None:
            index, angle, _, crop = appearance
            panel = controller.panels[index]
            sizes = {index: replace(panel, angle=angle, crop=crop, size=picture_size or panel.size).oriented_size}
        if not targets_fit(controller.panels, targets, controller.page, sizes=sizes):
            self.status(qt("qt.layout_geometry_outside"))
            controller.indicate()
            return
        try:
            arrangement = controller.layout.arrangement
            if picture_size is not None:
                arrangement = replace(arrangement, pictures=tuple(
                    (slot, *picture_size, payload) if slot == index else (slot, w, h, payload)
                    for slot, w, h, payload in arrangement.pictures))
            arrangement = positioned(arrangement, controller.panels, targets, controller.page)
            if appearance is not None:
                arrangement = with_appearance(arrangement, *appearance)
            self._commit_layout_arrangement(controller, arrangement)
        except ValueError:
            self.status(qt("qt.layout_geometry_limits"))
            controller.indicate()

    def resize_layout_selection(self, targets):
        controller = self._active_layout_selection()
        if controller is not None and targets.keys() <= controller.selected and not controller.locked:
            self._apply_layout_geometry(controller, targets)

    def edit_layout_geometry(self, *, equalize=False):
        if not equalize and self.drawing.selection():
            return self.drawing.arrange_selection("position")
        name = "layout_equalize" if equalize else "layout_position"
        if not self.actions[name].isEnabled():
            return
        from .layout_geometry_dialog import PanelPositionDialog, PanelScaleDialog
        page = self.page
        positioned_selection = self._active_positioned_selection()
        controller = self._active_layout_selection() or positioned_selection
        if controller is None:
            return
        if equalize:
            sizes = page.positioned_sizes if positioned_selection is not None else None
            scales = page.positioned_scales if positioned_selection is not None else None
            eligible = self._layout_scalable(controller)
            selected = tuple(index for index in eligible if index in controller.selected)
            dialog = PanelScaleDialog(self, controller.panels, eligible, selected, controller.page,
                                      drawing_sizes=sizes, drawing_scales=scales)
        else:
            index, = controller.selected
            picture = (controller.layout.arrangement.picture(index)
                       if positioned_selection is None and controller.layout.graph_link(index) is None else None)
            dialog = PanelPositionDialog(self, controller.panels, index, controller.page, picture=picture)
        try:
            if dialog.exec() != dialog.DialogCode.Accepted or self.page is not page:
                return
            if positioned_selection is not None:
                page.apply_positioned_geometry(dialog.targets)
            elif self._active_layout_selection() is controller:
                self._apply_layout_geometry(controller, dialog.targets, appearance=dialog.appearance,
                                            picture_size=getattr(dialog, "picture_size", None))
        finally:
            dialog.deleteLater()

    def arrange_layout_selection(self, command):
        if self.drawing.selection():
            return self.drawing.arrange_selection(command)
        controller = self._active_layout_selection()
        imported_command = command in (*LAYOUT_EDGES, *LAYOUT_DISTRIBUTIONS, *LAYOUT_AXIS_ALIGNMENT,
                                       "group", "ungroup", "lock", "unlock", "front", "back", "forward", "backward")
        positioned_selection = self._active_positioned_selection() if imported_command else None
        controller = controller or positioned_selection
        action_key = "layout_lock" if command == "unlock" else f"layout_{command}"
        if controller is None or not self.actions[action_key].isEnabled():
            return
        objects = controller.objects
        arrangement = controller.arrangement
        if command == "lock" and controller.selected.issubset(arrangement.locked):
            command = "unlock"
        if positioned_selection is not None and command in {
            "front", "back", "forward", "backward", "group", "ungroup", "lock", "unlock"
        }:
            run = self.project.runs[self.selected[1]]
            try:
                changed = self.project.arrange_imported_layout_panels(run, controller.selected, command)
            except (ValueError, RuntimeError, TypeError, OverflowError, OSError) as error:
                self.error(ui(str(error)))
                return
            if changed:
                self._refresh_imported_layout(controller.selected)
            return
        if command in {"front", "back"}:
            arrangement = layered(arrangement, controller.selected, len(controller.panels), front=command == "front")
        elif command in {"forward", "backward"}:
            updated = step_layered(arrangement, controller.selected, len(controller.panels), forward=command == "forward")
            if updated is None:
                return
            arrangement = updated
        elif command in {"group", "ungroup", "lock", "unlock"}:
            arrangement = change_objects(arrangement, objects, command, len(controller.panels))
        else:
            try:
                shifts = layout_shifts(controller.panels, objects, command)
                for index, shift in shifts.items():
                    allowed = bounded_translation(panel_rectangle(controller.panels[index]), shift, controller.page)
                    if any(abs(a - b) > 1e-8 for a, b in zip(allowed, shift, strict=True)):
                        raise PanelAlignmentError("outside")
            except PanelAlignmentError as error:
                self.status(qt(f"qt.layout_arrange_{error}"))
                return
            if positioned_selection is not None:
                self.page.apply_positioned_shifts(shifts)
                return
            arrangement = translated(arrangement, shifts, controller.page)
        self._commit_layout_arrangement(controller, arrangement)

    def edit_imported_panel(self, index):
        if self.busy():
            return
        from .layout_dialog import ImportedPanelDialog

        run = self.project.runs[index]
        options = dict(run.options)
        edits = options.get(LEGACY_PANEL_EDITS) or {}
        try:
            dialog = ImportedPanelDialog(self, options[LEGACY_PREVIEW], options[LEGACY_EDITABLE_PANELS], edits)
        except (KeyError, TypeError, ValueError):
            self.error(ui("Invalid legacy layout edits."))
            return
        if dialog.exec() != ImportedPanelDialog.DialogCode.Accepted or dialog.result is None or dialog.result == edits:
            return
        if dialog.result:
            options[LEGACY_PANEL_EDITS] = dialog.result
        else:
            options.pop(LEGACY_PANEL_EDITS, None)
        try:
            candidate = self.project.candidate(run.title, run.method, options, index=index)
        except ValueError as error:
            self.error(error)
            return
        self.calculate_candidate(candidate, self.project.tables[run.title].frame(mask_excluded=True), index)

    # -- linked tables -----------------------------------------------------------------------------
    def linked_table_targets(self):
        """Where a table can go: every native graph that can be formatted and every layout, as ``(caption, ref)``."""
        from .gallery_catalog import graph_runs
        targets = []
        for index, run in graph_runs(self.project):
            if (run.method not in LEGACY_GRAPH_METHODS and run.result is not None
                    and self.project.graph_format_problem(run) is None):
                targets.append((tr("linked_table.place.graph", name=self.project.sheet_title(("graph", index))),
                                ("graph", index)))
        for index, layout in enumerate(self.project.layouts):
            targets.append((tr("linked_table.place.layout", name=layout.name), ("layout", index)))
        return targets

    def edit_linked_tables(self, *, preset=None, reference=None):
        """Insert → Linked table…: the tables of the selected graph or layout (or of ``reference``)."""
        from analisi.linked_tables import TABLES
        from .linked_tables import LinkedTablesDialog
        if self.busy():
            return
        reference = reference or self.selected
        if not reference or reference[0] not in {"graph", "layout"}:
            self.error(tr("linked_table.native"))
            return
        kind, key = reference
        if kind == "graph":
            run = self.project.runs[key]
            problem = self.project.graph_format_problem(run)
            if problem or run.method in LEGACY_GRAPH_METHODS:
                self.error(problem or tr("linked_table.native"))
                return
            if not self.settle_graph_draft():
                return
            records, owner = (run.style or {}).get(TABLES, []), self.project.sheet_title(("graph", key))
        else:
            layout = self.project.layouts[key]
            records, owner = layout.tables, layout.name
        original = self.table_move.owner(reference)
        before = deepcopy(list(records))
        dialog = LinkedTablesDialog(self, self.project, records, owner=owner, preset=preset)
        try:
            if dialog.exec() != LinkedTablesDialog.DialogCode.Accepted or dialog.result is None:
                return
            if dialog.result != before and self.table_move.current(reference, original, before):
                self.commit_linked_tables(reference, dialog.result)
        finally:
            dialog.deleteLater()

    def commit_linked_tables(self, reference, records):
        """Store ``records`` as the tables of a graph or layout: one undoable step, then redraw."""
        from dataclasses import replace as replaced
        from analisi.linked_tables import TABLES, sync_tables
        kind, key = reference
        try:
            if kind == "graph":
                run = self.project.runs[key]
                style = deepcopy(run.style or {})
                before = deepcopy(style)
                if records:
                    style[TABLES] = records
                else:
                    style.pop(TABLES, None)
                self.project.apply_format(run, style)
                self.project.history.record_style_batch("Linked tables", {run.uid: before},
                                                        {run.uid: deepcopy(style)})
                live = (self._figure_canvas(run.result.figure)
                        if self.gallery is None and self.selected == reference and run.result is not None else None)
            else:
                self.project.put_layout(replaced(self.project.layouts[key], tables=list(records)), key)
                live = (next(iter(getattr(self.page, "canvases", ()) or ()), None)
                        if self.gallery is None and self.selected == reference else None)
        except ValueError as error:
            self.error(translate_message(error, "linked_table.error."))
            return False
        if live is not None:
            if kind == "layout":
                sync_tables(live.figure, self.project.layout_table_specs(self.project.layouts[key]))
            live.draw_idle()
            self.update_title()
            self.update_actions()
            self.table_move.sync()
            if (dock := getattr(self.page, "layout_objects_dock", None)) is not None:
                dock.refresh()
        else:
            self.show_sheet(kind, key)
        self.status(tr("linked_table.applied"))
        return True

    def insert_linked_table_from_selection(self):
        """Insert → Linked table from selection…: the selected cells of a worksheet or result, placed on a graph
        or layout chosen in the window that opens."""
        from analisi.linked_tables import MAX_TABLES, TABLES
        from .linked_tables import LinkedTableDialog
        if self.busy():
            return
        target = self.text_format.target()
        if target is None:
            self.error(tr("linked_table.no_selection"))
            return
        top, left, bottom, right = target.box
        if self.selected[0] == "data":
            title = self.selected[1]
            dataset = self.project.tables[title]
            choice = {"kind": "sheet", "sheet": title, "label": title, "rows": len(dataset.raw),
                      "columns": len(dataset.columns)}
            box = (top, left, min(bottom, len(dataset.raw) - 1), min(right, len(dataset.columns) - 1))
        else:
            run = self.project.runs[self.selected[1]]
            name = tuple(run.result.tables)[self.result_tabs.currentIndex()]
            if right == 0:
                self.error(tr("linked_table.row_titles"))
                return
            choice = next((entry for entry in self.project.table_source_choices()
                           if entry["kind"] == "result" and entry["analysis"] == run.uid and entry["table"] == name),
                          None)
            if choice is None:
                self.error(tr("linked_table.no_selection"))
                return
            box = (top, max(left, 1) - 1, min(bottom, choice["rows"] - 1), right - 1)
        targets = self.linked_table_targets()
        if not targets:
            self.error(tr("linked_table.no_target"))
            return
        reference = self.selected if self.selected in {ref for _, ref in targets} else None
        owners = {ref: self.table_move.owner(ref) for _, ref in targets}
        dialog = LinkedTableDialog(self, self.project, preset=(choice, box), targets=targets)
        if reference is not None:
            dialog.choose_target(reference)
        try:
            if dialog.exec() != LinkedTableDialog.DialogCode.Accepted or dialog.result is None:
                return
            target, result = dialog.target, dialog.result
        finally:
            dialog.deleteLater()
        if not self.table_move.current(target, owners.get(target)):
            return
        kind, key = target
        current = ((self.project.runs[key].style or {}).get(TABLES, []) if kind == "graph"
                   else self.project.layouts[key].tables)
        if len(current) >= MAX_TABLES:
            self.error(tr("linked_table.limit", count=MAX_TABLES))
            return
        self.commit_linked_tables(target, [*current, result])

    def edit_annotations(self):
        from analisi.graph_annotations import ANNOTATIONS
        from .annotations import GraphAnnotationsDialog
        self._edit_drawings(ANNOTATIONS, GraphAnnotationsDialog, "annotation.native", "annotation.applied")

    def edit_shapes(self):
        from analisi.graph_shapes import SHAPES
        from .shapes import GraphShapesDialog
        self._edit_drawings(SHAPES, GraphShapesDialog, "shape.native", "shape.applied")

    def pairwise_comparisons(self, *, letters=False):
        """Insert → Pairwise Comparisons…: label pairs of a graph with an analysis of the same table."""
        from analisi import pairwise_graph as pg
        from analisi.inference import DUNN_ADJUSTMENT
        from .pairwise import PairwiseDialog

        if self.busy() or not self.selected or self.selected[0] != "graph":
            return
        index = self.selected[1]
        run = self.project.runs[index]
        problem = (pg.graph_problem(run.method, run.options) if run.method not in LEGACY_GRAPH_METHODS
                   else "Pairwise comparisons are available on native box, violin and column graphs.")
        if not problem and (run.result is None or run.result.figure is None or not run.result.figure.axes):
            problem = "Calculate the graph first."
        if problem:
            self.error(ui(problem))
            return
        settings, _ = pg.read_section(run.options)
        sources = []
        for other in self.project.runs:
            if (other is run or other.title != run.title
                    or pg.source_problem(run.method, run.options, other.method, other.options)):
                continue
            detail = (f"Post-hoc: {other.options.get('Post-hoc')}" if other.method == pg.ONE_WAY
                      else f"Dunn: {other.options.get(DUNN_ADJUSTMENT, 'Bonferroni')}" if other.method == pg.KRUSKAL
                      else f"{other.options.get('First')} vs {other.options.get('Second')}")
            sources.append((other.slot, other.method,
                            f"{other.name}  ·  {detail}  ·  {ui('analysis')} {other.slot + 1}"))
        if not sources and pg.SECTION not in run.options:
            self.error(ui("Analyze this table first with a one-way ANOVA with multiple comparisons, a Kruskal–Wallis "
                          "test with Dunn comparisons, or a paired t-test of two graphed columns. FDR is not used."))
            return
        if not self.settle_graph_draft():
            return
        try:
            frame = self.project.input_frame(run)
        except ValueError as error:
            self.error(error)
            return
        endpoint = pg.endpoint_resolver(run.method)

        def load_rows(slot):
            source = next(other for other in self.project.runs if other.title == run.title and other.slot == slot)
            if source.result is None:
                source.result = compute(source, frame)
            return pg.comparison_rows(source.method, source.result.tables, source.options, endpoint)

        dialog = PairwiseDialog(self, sources, settings, pg.graph_anchors(run.result.figure.axes[0]), load_rows,
                                display=pg.LETTERS if letters else None)
        if dialog.exec() != PairwiseDialog.DialogCode.Accepted or dialog.result is None:
            return
        action, record = dialog.result
        options = dict(run.options)
        if action == "remove":
            options.pop(pg.SECTION, None)
        else:
            options[pg.SECTION] = record
        if options == run.options:
            self.status(ui("Pairwise comparisons unchanged."))
            return
        candidate = Run(run.method, run.title, options, slot=run.slot, style=run.style, uid=run.uid,
                        source=run.source, label=run.label)
        self.calculate_candidate(candidate, frame, index)

    def _edit_drawings(self, key, dialog_class, native, applied):
        """Annotations or shapes of the selected native graph: a list dialog, then one style change."""
        from analisi.graph_annotations import ANNOTATIONS
        if self.busy() or not self.selected or self.selected[0] != "graph":
            return
        run = self.project.runs[self.selected[1]]
        problem = self.project.graph_format_problem(run)
        if problem or run.method in LEGACY_GRAPH_METHODS:
            self.error(problem or tr(native))
            return
        if not self.settle_graph_draft():
            return
        style = deepcopy(run.style or {})
        before = deepcopy(style)
        page, figure = self.page, run.result.figure
        dialog = dialog_class(self, figure.axes[0], style.get(key, []))
        try:
            result = dialog.result if dialog.exec() == dialog_class.DialogCode.Accepted else None
        finally:
            dialog.deleteLater()
        if result is None or result == before.get(key, []):
            return
        if (self.page is not page or self.job is not None or not self.selected or self.selected[0] != "graph"
                or self.project.runs[self.selected[1]] is not run or run.result is None
                or run.result.figure is not figure or before != (run.style or {})
                or self.project.graph_format_problem(run)):
            self.status(qt("qt.draw_stale"))
            return
        if result:
            style[key] = result
        else:
            style.pop(key, None)
        try:
            self.project.apply_format(run, style)
        except ValueError as error:
            self.error(error)
            return
        if key == ANNOTATIONS:  # Shapes have their own history; annotations are one Undo step like a cell format.
            self.project.history.record_style_batch("Annotations", {run.uid: before}, {run.uid: deepcopy(style)})
        self.show_sheet(*self.selected)
        self.status(tr(applied))

    def calculate_candidate(self, candidate, frame, index, *, only=None, create_table=False, graph_type=False):
        pairwise = self.project.pairwise_snapshot(candidate)
        layout_data = self.project.layout_panel_data(candidate)
        join_data = self.project.join_data(candidate)  # read here: the worker never looks a sheet up
        xy_sources = (self.project.xy_sources_snapshot(candidate)
                      if candidate.method == XY_METHOD and isinstance(candidate.options, dict)
                      and SERIES_SOURCES in candidate.options else None)
        control = CalculationControl()

        def done(future, cancelled):
            if cancelled:
                self.status(qt("qt.cancelled"))
                return
            try:
                result = future.result()
            except (MonteCarloCancelled, ChainCancelled, WeightedComparisonCancelled, MixedModelCancelled, CovariateFitCancelled, PartialCorrelationCancelled):
                self.status(qt("qt.cancelled"))
                return
            except Exception as error:  # Field and data errors reopen the dialog with the message.
                self.status(qt("qt.failed"))
                if candidate.method == SAVED_BINARY_LAYOUT:
                    self.error(ui(str(error)))
                    return
                field = error.field if isinstance(error, FieldError) else None
                self._ask(None if create_table else candidate.title, frame,
                          current=(candidate.method, candidate.options), only=only,
                          index=index, error=str(error), error_field=field, source=candidate.source, graph_type=graph_type)
                return
            if create_table:
                tables = ({name: result_as_table(table) for name, table in result.tables.items()}
                          if candidate.method == "Simulate data" else {candidate.title: frame})
                try:
                    titles = self.project.add_tables(tables, info_defaults=self.info_defaults)
                except ValueError as error:
                    self.error(error)
                    return
                if candidate.method == "Simulate data":
                    self.show_sheet("data", titles[0])
                    self.status(qt("qt.complete", method=method_label(candidate.method)))
                    return
            try:
                new_index, dependents = self.project.add_result(candidate, result, index, graph_type=graph_type)
            except ValueError as error:
                self.status(qt("qt.failed"))
                self.error(error)
                return
            self.scatter_selection.reconcile_run(self.project, candidate)
            message = qt("qt.complete", method=method_label(candidate.method))
            if result.style_warning:
                message += f" {result.style_warning}"
            keep = index is not None and self.selected is not None and self.selected[0] in {"result", "graph"}
            if keep and self.selected[0] == "graph" and result.figure is None:
                keep = False
            self.show_sheet(self.selected[0] if keep else preferred_view(candidate, result), new_index)
            self.status(message)
            if dependents:
                self.refresh_runs(dependents)

        extra = {} if join_data is None else {"join_data": join_data}
        if xy_sources is not None:
            extra["xy_sources"] = xy_sources
        compute_frame = frame
        if (candidate.method == missing_patterns.METHOD and candidate.source is None
                and candidate.title in self.project.tables):
            mask = self.row_filter.active_mask(self.project, self.project.tables[candidate.title])
            if mask is not None:
                compute_frame = frame.copy(deep=False)
                compute_frame.attrs = {**compute_frame.attrs, "row_filter_mask": mask}
        future = self.worker.submit(compute, candidate, compute_frame, control, layout_data, pairwise, **extra)
        self._start(future, control, done, qt("qt.running", method=method_label(candidate.method)))

    def refresh_runs(self, runs, *, reopen_analysis_field_error=False):
        """Recalculate runs and everything linked to them in the background."""
        if not runs:
            return
        try:
            job = self.project.plan_refresh(runs, row_filter_masks=self.row_filter.active_masks(self.project))
        except ValueError as error:
            self.error(error)
            return
        if not job.selected:
            return
        self.project.mark_pending(job, qt("qt.updating", count=len(job.selected)))

        def done(future, cancelled):
            recovery = None
            try:
                outcomes = future.result()
            except (MonteCarloCancelled, ChainCancelled, WeightedComparisonCancelled, MixedModelCancelled, CovariateFitCancelled, PartialCorrelationCancelled):
                self.project.restore_after_cancel(job, qt("qt.cancelled"))
                self.status(qt("qt.cancelled"))
            except Exception as error:
                self.project.restore_after_cancel(job, str(error))
                self.status(str(error))
            else:
                if cancelled:
                    self.project.restore_after_cancel(job, qt("qt.cancelled"))
                    self.status(qt("qt.cancelled"))
                else:
                    errors = self.project.apply_refresh(job, outcomes)
                    self.scatter_selection.reconcile_project(self.project)
                    self.status(qt("qt.update_failed", count=len(errors), first=translate_message(errors[0], "xy.error.")) if errors
                                else qt("qt.updated", count=len(outcomes)))
                    if reopen_analysis_field_error and errors:
                        for index, run in enumerate(self.project.runs):
                            outcome = outcomes.get(run.uid)
                            # These recipes store explicit level orders. A level that
                            # appears or disappears reopens the dialog on that field when needed.
                            if ((run.method in ANALYSIS_GRAPH_OPTIONS
                                 or run.method in {JONCKHEERE_TERPSTRA, alluvial_plot.METHOD, ridgeline_plot.METHOD})
                                    and run.result is not None and outcome is not None
                                    and isinstance(outcome.error, FieldError)):
                                recovery = index, run, outcome.error
                                break
            if self.selected and self.selected[0] != "data" and self.gallery is None:
                self.show_sheet(*self.selected)
            else:
                self.refresh()
            if recovery is not None:
                index, run, error = recovery
                try:
                    frame = self.project.input_frame(run)
                except ValueError:
                    return  # A linked input that also failed already has its warning.
                self._ask(run.title, frame, current=(run.method, run.options), index=index,
                          error=str(error), error_field=error.field)

        future = self.worker.submit(Project.run_refresh, job)
        self._start(future, job.control, done, qt("qt.updating", count=len(job.selected)))
        if self.selected and self.selected[0] != "data" and self.gallery is None:
            self.show_sheet(*self.selected)

    # == families ================================================================================
    def browse_family(self, kind=None):
        from analisi.family_workflow import FamilyError, plan_family
        from .family import family_error_text

        selected = self._family_start()
        if selected is None:
            return
        project = self.project
        try:
            plan = plan_family(project.tables, project.layouts, tuple(project.info_sheets.values()), selected)
        except FamilyError as error:
            self.error(family_error_text(error))
            return

        if kind == "data" and plan.start_table is not None:
            self.open_sheet(("data", plan.start_table))
            return
        kinds = {"data": tr("nav.data_tables"), "info": tr("nav.info"), "result": tr("nav.results"),
                 "graph": tr("nav.graphs"), "saved-layout": tr("nav.layouts"), "layout": tr("nav.layouts")}
        captions, refs = [], []
        for caption, ref, _ in self.navigator_entries:
            section, key = ref
            if kind is not None and section != kind:
                continue
            if section == "data":
                belongs = key in plan.tables
            elif section == "info":
                belongs = key in plan.infos or key in plan.global_infos
            elif section == "layout":
                belongs = key in plan.layouts
            else:
                run = project.runs[key]
                belongs = run.slot in plan.slots.get(run.title, ())
            if belongs:
                captions.append(f"{kinds[section]} · {caption}" if kind is None else caption)
                refs.append(ref)
        if not refs:
            self.status(qt("qt.family_empty"))
            return
        if len(refs) == 1 and kind is not None:
            self.open_sheet(refs[0])
            return
        from .family import FamilySheetsDialog

        dialog = FamilySheetsDialog(self, captions, refs, current=self.selected)
        try:
            if (dialog.exec() and dialog.selected is not None
                    and self.project is project and self._has_sheet(dialog.selected)):
                self.open_sheet(dialog.selected)
        finally:
            dialog.deleteLater()

    def _family_start(self):
        """The selected sheet as the engine names it, after bringing the stored project up to date."""
        from .family import family_ref
        selected = family_ref(self.project, self.selected)
        if selected is None:
            self.error(tr("family.select"))
            return None
        if self.busy(warn=False):
            self.error(tr("family.wait"))
            return None
        if not self.settle_graph_draft():
            return None
        self.project.sync_links(persist=True)
        return selected

    def _family_job(self, job, control, *, running, cancelled, failed, finish, discard_when_cancelled):
        project = self.project

        def done(future, was_cancelled):
            from analisi.family_workflow import FamilyError
            from .family import family_error_text
            try:
                outcome = future.result()
            except (MonteCarloCancelled, ChainCancelled, WeightedComparisonCancelled, MixedModelCancelled, CovariateFitCancelled, PartialCorrelationCancelled):
                self.status(cancelled)
                return
            except Exception as error:
                message = tr(failed, error=family_error_text(error) if isinstance(error, FamilyError) else error)
                self.status(message)
                self.error(message)
                return
            if (discard_when_cancelled and was_cancelled) or self.project is not project:
                self.status(cancelled)
                return
            try:
                finish(outcome)
            except Exception as error:
                message = tr(failed, error=error)
                self.status(message)
                self.error(message)

        self._start(self.worker.submit(job), control, done, running)

    def duplicate_family(self):
        from analisi.family_workflow import duplicate_family
        from .family import FamilyDialog, family_blank_choices, family_describer, family_error_text
        selected = self._family_start()
        if selected is None:
            return
        describe = family_describer(self.project, selected, export=False)
        kind, key = selected
        if kind == "data":
            initial = base = tr("family.default_name", title=key)
            number = 2
            while initial in self.project.tables:
                initial, number = f"{base} ({number})", number + 1
        else:
            initial = tr("family.default_prefix")
        error, _ = describe(initial, True)
        if error is not None and error.field != "name":
            self.error(family_error_text(error))
            return
        dialog = FamilyDialog(self, "duplicate", kind, describe, initial=initial,
                              blank_choices=family_blank_choices(self.project, selected))
        if dialog.exec() != FamilyDialog.DialogCode.Accepted or dialog.result is None:
            return
        name, include = dialog.result
        blanks = dialog.blanks()
        project, control = self.project, CalculationControl()
        tables, layouts, infos = project.tables, project.layouts, tuple(project.info_sheets.values())

        def finish(bundle):
            focus = project.apply_family(bundle)
            if focus[0] != "data":
                cleared = next((title for title in bundle.plan.tables if blanks.columns(tables[title])), None)
                if cleared is not None:
                    focus = ("data", bundle.table_names[cleared])
            self.open_sheet(focus)
            self.status(tr("family.duplicated", tables=len(bundle.tables), analyses=bundle.analysis_count,
                           layouts=len(bundle.layouts), infos=len(bundle.infos)))

        self._family_job(lambda: duplicate_family(tables, layouts, infos, selected, name=name, include_layouts=include,
                                                  cancel=control.cancel, blanks=blanks),
                         control, running=tr("family.copying"), cancelled=tr("family.cancelled"),
                         failed="family.failed", finish=finish, discard_when_cancelled=True)

    def save_family_as(self):
        from analisi.family_workflow import same_file, save_family
        from .family import FamilyDialog, family_describer, family_error_text
        selected = self._family_start()
        if selected is None:
            return
        describe = family_describer(self.project, selected, export=True)
        error, _ = describe("", True)
        if error is not None:
            self.error(family_error_text(error))
            return
        dialog = FamilyDialog(self, "save", selected[0], describe)
        if dialog.exec() != FamilyDialog.DialogCode.Accepted or dialog.result is None:
            return
        _, include = dialog.result
        path, _ = QFileDialog.getSaveFileName(self, tr("family.save_title"), tr("family.default_file"),
                                              f"{tr('prompt.project_filetype')} (*.alab)")
        if not path:
            return
        path = Path(path)
        if path.suffix.lower() != ".alab":
            self.error(tr("error.alab_name"))
            return
        project, control = self.project, CalculationControl()
        if project.path is not None and same_file(path, project.path):
            self.error(tr("family.error.current-path"))
            return
        if any(other.project.path is not None and same_file(path, other.project.path) for other in self.sessions):
            self.error(qt("qt.save_conflict", name=path.name))  # A project open in another tab.
            return
        tables, layouts, infos = project.tables, project.layouts, tuple(project.info_sheets.values())
        source = project.path

        def finish(bundle):
            self.status(tr("family.saved", name=path.name, tables=len(bundle.tables), analyses=bundle.analysis_count,
                           layouts=len(bundle.layouts), infos=len(bundle.infos)))

        self._family_job(lambda: save_family(path, tables, layouts, infos, selected, include_layouts=include,
                                             source_path=source, cancel=control.cancel),
                         control, running=tr("family.saving"), cancelled=tr("family.save_cancelled"),
                         failed="family.save_failed", finish=finish, discard_when_cancelled=False)

    # == repeat analysis on other sheets (trama_qt/repeat_analysis.py) ===========================
    def repeat_analysis(self):
        from .repeat_analysis import repeat_analysis
        repeat_analysis(self)

    # == analysis templates (trama_qt/templates.py) =============================================
    def save_template(self):
        from .templates import save_template
        save_template(self)

    def save_family_template(self):
        from .templates import save_template
        save_template(self, family=True)

    def new_from_template(self, path=None):
        from .templates import new_from_template
        new_from_template(self, path)

    def recalculate(self):
        if self.busy() or not self.selected or not self.settle_graph_draft():
            return
        kind, key = self.selected
        if kind in {"result", "graph", "saved-layout"}:
            self.refresh_runs([self.project.runs[key]])
        elif kind == "layout":
            if self.project.layouts[key].graph_links:
                self.live_layout.request()
            self.refresh_runs(self.project.layout_runs(self.project.layouts[key]))

    def use_result_as_data(self):
        if self.busy() or not self.selected or self.selected[0] != "result" or self.result_tabs is None:
            return
        run = self.project.runs[self.selected[1]]
        if run.result is None or run.calculation_error:
            self.error(qt("qt.not_calculated"))
            return
        tables = list(run.result.tables)
        if not tables:
            return
        name = tables[max(0, self.result_tabs.currentIndex())]
        try:
            title = self.project.use_result_as_data(run, name, info_defaults=self.info_defaults)
        except ValueError as error:
            self.error(error)
            return
        self.show_sheet("data", title)

    # == background calculation ==================================================================
    def _start(self, future, control, done, label):
        self.drawing.cancel()
        self.job = Job(future, control, done, label, self.sessions.active)
        self._sync_workspace_bars()
        self.status(label)
        self.progress.setRange(0, 0)
        self.progress.setVisible(True)
        self.cancel_button.setVisible(True)
        self.update_actions()
        self.timer.start()

    def _poll(self):
        job = self.job
        if job is None:
            self.timer.stop()
            return
        if not job.future.done():
            finished, total = job.control.progress() if job.control is not None else (0, 0)
            if total:
                self.progress.setRange(0, total)
                self.progress.setValue(finished)
            note = job.control.note() if job.control is not None else ""
            if note and note != getattr(self, "_job_note", ""):  # e.g. the gain of the last K-medoids swap
                self._job_note = note
                self.status(note)
            return
        self._job_note = ""
        self.timer.stop()
        self.job = None
        self.progress.setVisible(False)
        self.cancel_button.setVisible(False)
        self._sync_workspace_bars()
        cancelled = job.control is not None and job.control.cancel.is_set()
        try:
            if job.session is None or job.session is self.sessions.active:
                job.done(job.future, cancelled)
            elif job.session in self.sessions.items:  # Not reachable from the UI (tabs wait): never mix projects.
                self._activate(job.session)
                job.done(job.future, cancelled)
        finally:
            self.update_actions()
            self._after_job()

    def _after_job(self):
        """Run what waited for the calculation: closing the window, then files that arrived meanwhile."""
        if self.job is not None:
            if self._close_pending:
                self.cancel_calculation()
            return
        if self._close_pending:
            self._close_pending = False
            # The close asks about every project again, so what waited from before it (a save, a tab change, an
            # analysis) is dropped: it must not run after some later calculation, against a newer answer.
            self._deferred.clear()
            QTimer.singleShot(0, self._close_after_job)
            return
        deferred, self._deferred = self._deferred, []
        for retry in deferred:
            retry()
        queued, self._queued = self._queued, []
        for path, import_data in queued:
            self.open_path(path, import_data=import_data)  # Queues again by itself if this one starts a job.

    def _close_after_job(self):
        """The window close that waited for a calculation. Cancelled, files that arrived meanwhile open now."""
        if self.close() or self.job is not None or self._close_pending:
            return  # Closed, or storing the last edit started another calculation: that one ends the same way.
        queued, self._queued = self._queued, []
        for path, import_data in queued:
            self.open_path(path, import_data=import_data)

    def cancel_calculation(self):
        if self.job is not None and self.job.control is not None:
            self.job.control.cancel.set()
            self.status(qt("qt.cancelled"))

    # == files ===================================================================================
    def _ask_save(self):
        """Save, Discard or Cancel for the active project."""
        return QMessageBox.question(
            self, qt("qt.unsaved_title"), qt("qt.unsaved", name=self.project.title),
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel)

    def confirm_saved(self):
        """Save, Discard or Cancel for the active project only. True when it may be left behind."""
        self.flush_info()
        if not self.project.dirty:
            return True
        answer = self._ask_save()
        if answer == QMessageBox.StandardButton.Save:
            return self.save()
        return answer == QMessageBox.StandardButton.Discard

    # == project tabs ============================================================================
    def _commit_sheet_edit(self):
        """A cell still being typed is stored in its own project before the tab changes."""
        sheet = self.sheet
        if sheet is None:
            return
        if sheet.state() == QAbstractItemView.State.EditingState:
            editor = sheet.indexWidget(sheet.currentIndex())
            if editor is not None:
                sheet.commitData(editor)
                sheet.closeEditor(editor, QAbstractItemDelegate.EndEditHint.NoHint)
        sheet.model().flush_edits()

    def prepare_project_change(self, retry=None):
        """Before leaving the active tab: settle the Inspector draft, store typed cells and Info notes, and make
        sure no calculation is running. False keeps the active tab as it is. When storing the last edit starts a
        recalculation, ``retry`` runs once it has ended (the edit stays with its own project meanwhile)."""
        if self.busy(warn=False):
            self.status(qt("qt.wait_projects"))
            return False
        if not self.settle_graph_draft():
            return False
        self._commit_sheet_edit()
        self.flush_info()
        if self.busy(warn=False):
            if retry is not None:
                self._deferred.append(retry)
                self.status(qt("qt.switch_later"))
            else:
                self.status(qt("qt.wait_projects"))
            return False
        return True

    def _capture(self):
        """What the active tab shows, kept for when it comes back. Nothing of the project is copied."""
        session = self.sessions.active
        if self.page is not None and (dock := getattr(self.page, "layout_objects_dock", None)) is not None:
            dock.save_session_selection()
        self.dispose_inspector()  # Stores the element the Inspector had selected in this session.
        self.flush_info()
        self.info_editor = None
        view = {"navigator": self.navigator.verticalScrollBar().value()}
        if self.sheet is not None:
            current = self.sheet.currentIndex()
            if current.isValid():
                view["cell"] = (current.row(), current.column())
            view["scroll"] = (self.sheet.horizontalScrollBar().value(), self.sheet.verticalScrollBar().value())
        if self.result_tabs is not None:
            view["result_tab"] = self.result_tabs.currentIndex()
        session.view = view
        session.status = self.message.text()

    def _valid_ref(self, ref):
        if not ref:
            return False
        kind, key = ref
        project = self.project
        if kind == "data":
            return key in project.tables
        if kind == "info":
            return key in project.info_sheets
        count = len(project.layouts) if kind == "layout" else len(project.runs)
        return isinstance(key, int) and 0 <= key < count

    def _install(self):
        """Show the active session as it was left: sheet, cell, scroll, result tab, navigator and status."""
        session = self.sessions.active
        view = dict(session.view)
        ref = session.selected if self._valid_ref(session.selected) else None
        if ref is None:
            self._show_unselected(session.empty_section)
        else:
            # A tab shows what its project holds without starting a calculation.
            self.show_sheet(*ref, restoring_session=True)
        sheet = self.sheet
        if sheet is not None and "cell" in view:
            row, column = view["cell"]
            model = sheet.model()
            if row < model.rowCount() and column < model.columnCount():
                sheet.setCurrentIndex(model.index(row, column))
        if self.result_tabs is not None and 0 <= view.get("result_tab", -1) < self.result_tabs.count():
            self.result_tabs.setCurrentIndex(view["result_tab"])
        self.status(session.status or qt("qt.ready"))
        self._sync_tabs()

        def scroll():  # After the layout has given the views their size.
            if self.sessions.active is not session:
                return
            if sheet is not None and sheet is self.sheet and "scroll" in view:
                sheet.horizontalScrollBar().setValue(view["scroll"][0])
                sheet.verticalScrollBar().setValue(view["scroll"][1])
            if "navigator" in view:
                self.navigator.verticalScrollBar().setValue(view["navigator"])

        QTimer.singleShot(0, self, scroll)

    def _activate(self, session, *, capture=True):
        self.close_worksheet_notes()
        if capture:
            self._capture()
        else:
            self.dispose_inspector()
            self.info_editor = None
        self._drop_gallery()
        self.gallery_view = {"kind": None, "text": ""}
        self.sessions.active = session
        if self.project_search is not None:
            self.project_search.invalidate_for_project_switch()
        if self.duplicate_rows is not None:
            self.duplicate_rows.invalidate()
        if self.special_cells is not None:
            self.special_cells.invalidate()
        self._install()

    def switch_project(self, session):
        """Make ``session`` the active tab. False (and the tab strip unchanged) when the active tab must stay."""
        if session is self.sessions.active:
            return True
        if session not in self.sessions.items or not self.prepare_project_change(lambda: self.switch_project(session)):
            self._sync_tabs()
            return False
        self._activate(session)
        return True

    def _project_tab_changed(self, index):
        if 0 <= index < len(self.sessions) and self.sessions[index] is not self.sessions.active:
            self.switch_project(self.sessions[index])

    def _tab_close_button(self):
        button = QToolButton()
        button.setObjectName("projectTabClose")
        button.setIcon(theme.icon("x", theme.T["text3"], 14))
        button.setIconSize(theme.icon_size(14))
        button.setAutoRaise(True)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.setToolTip(qt("qt.close_project_hint"))
        button.setAccessibleName(tr("command.close_project"))
        button.clicked.connect(lambda _checked=False, owner=button: self._tab_close_clicked(owner))
        return button

    def _tab_close_clicked(self, button):
        for index in range(self.project_tabs.count()):
            if self.project_tabs.tabButton(index, QTabBar.ButtonPosition.RightSide) is button:
                self.project_tabs.tabCloseRequested.emit(index)
                return

    def _project_tab_close(self, index):
        if 0 <= index < len(self.sessions):
            self.close_project(self.sessions[index])

    def step_project(self, offset):
        if len(self.sessions) > 1:
            self.switch_project(self.sessions.step(offset))

    def new_project(self):
        if self.busy():
            return
        if self.sessions.full():
            self.error(qt("qt.too_many_projects", count=MAX_PROJECT_TABS))
            return
        if not self.prepare_project_change(self.new_project):
            return
        self.project_number += 1
        self._activate(self.sessions.add(Project(self.project_number)))

    def close_project(self, session=None):
        """Close one project tab: Save, Discard or Cancel for that project only. The last tab becomes empty."""
        if session is not None and not self.switch_project(session):
            return False
        if not self.prepare_project_change(lambda: self.close_project(session)) or not self.confirm_saved():
            return False
        closing = self.sessions.active
        if self.recovery is not None:  # Saved or discarded: its recovery copies go (Cancel returned above).
            self.recovery.forget(closing.project)
        target = self.sessions.neighbour(closing)
        if target is None:
            self._reset_last_project()
        else:
            self._activate(target, capture=False)
            self.sessions.remove(closing)
            self._sync_tabs()
            self.update_actions()
        self._sync_formula_dependencies()
        return True

    def close_all_projects(self):
        """Close all tabs after every decision and save has succeeded. Leave the start page open."""
        if not self.prepare_project_change(self.close_all_projects) or not self._confirm_project_saves():
            return False
        for session in self.sessions:
            if self.recovery is not None:
                self.recovery.forget(session.project)
            if session is not self.sessions.active:
                self.sessions.remove(session)
        self._reset_last_project()
        return True

    def _reset_last_project(self):
        self.close_worksheet_notes()
        self._drop_gallery()
        self.gallery_view = {"kind": None, "text": ""}
        self.dispose_inspector()
        self.info_editor = None
        session = self.sessions.active
        session.reset(Project(session.project.number))
        if self.project_search is not None:
            self.project_search.invalidate_for_project_switch()
        if self.duplicate_rows is not None:
            self.duplicate_rows.invalidate()
        if self.special_cells is not None:
            self.special_cells.invalidate()
        self._install()

    def confirm_close(self, *, updating=False):
        """Closing the window: a decision for every project with changes before any tab is lost. Cancel (or a
        failed save) keeps the window with all its tabs, on the project asked about."""
        if not self.settle_graph_draft():
            return False
        self._commit_sheet_edit()
        self.flush_info()
        if self.job is not None:  # The last edit started a recalculation: close when it ends.
            if not updating:
                self._close_pending = True
                self.status(qt("qt.closing_after_job"))
            return False
        return self._confirm_project_saves()

    def _confirm_project_saves(self):
        """Ask about all dirty projects before writing any file."""
        active = self.sessions.active
        decisions = []
        for session in [active] + [other for other in self.sessions if other is not active]:
            if not session.project.dirty:
                continue
            if session is not self.sessions.active:
                self._activate(session)
            answer = self._ask_save()
            if answer == QMessageBox.StandardButton.Cancel:  # Nothing has been saved or closed yet.
                return False
            decisions.append((session, answer))
        for session, answer in decisions:
            if answer == QMessageBox.StandardButton.Save:
                if session is not self.sessions.active:
                    self._activate(session)
                if not self.save():  # Failed or cancelled: the window stays, on that project.
                    return False
        return True

    def open_dialog(self, *, import_data=False):
        if self.busy():
            return
        path, _ = QFileDialog.getOpenFileName(self, tr("command.open"), "",
                                              f"{tr('prompt.data_files')} ({OPEN_FILTER});;{tr('prompt.all_files')} (*)")
        if path:
            self.open_path(path, import_data=import_data)

    def open_path(self, path, *, import_data=False):
        """Open a project in its own tab (the empty tab is reused; a project already open is shown), or bring data
        into the active project. Files that arrive during a calculation open when it ends."""
        path = Path(path)
        if self.job is not None:
            self._queued.append((path, import_data))
            self.status(qt("qt.open_later", name=path.name))
            return
        suffix = path.suffix.lower()
        replace = suffix == ".alab" or (suffix in PROJECT_SUFFIXES and not import_data)
        initial_sheet, import_warnings = [], []
        try:
            if replace:
                existing = self.sessions.find(path)
                if existing is not None:
                    if self.switch_project(existing):
                        remember_project(path)
                        self.status(qt("qt.already_open", name=path.name))
                    return
                reuse = self.project.is_empty()
                if not reuse and self.sessions.full():
                    raise ValueError(qt("qt.too_many_projects", count=MAX_PROJECT_TABS))
                if not self.prepare_project_change(lambda: self.open_path(path, import_data=import_data)):
                    return
                number = self.project.number if reuse else self.project_number + 1
                project = Project(number)
                # Read before changing the active tab.
                titles = project.load(path, initial_sheet=initial_sheet, import_warnings=import_warnings)
                if suffix != ".alab":
                    project.origin, project.dirty = path, False
                self._put_project(project, reuse=reuse)
                remember_project(path)
                self.status(tr("status.opened", name=path.name))
            elif import_data and suffix in TEXT_SUFFIXES:  # Import text data: choose rows, columns and format.
                from .text_import import TextImportDialog
                self.flush_info()
                dialog = TextImportDialog(self, path)
                try:
                    if dialog.exec() != TextImportDialog.DialogCode.Accepted or dialog.result is None:
                        return
                finally:
                    dialog.deleteLater()
                sheet = dialog.imported_info
                existing = sheet is not None and sheet.uid in self.project.info_sheets
                incoming = (sheet,) if sheet is not None and not existing else ()
                stale = []
                titles = self.project.add_tables({dialog.table_title: dialog.result}, incoming,
                                                 info_defaults=self.info_defaults, affected_runs=stale)
                if existing:
                    stale = self.project.change_info(sheet)
                self.refresh_runs([run for run in stale if run.result is not None])
                if dialog.link_spec is not None:  # Link to the source file: File → Update from file… reads it again.
                    self.project.attach_source(titles[0], dialog.link_spec)
                self.status(qt("qt.imported", count=len(titles)))
            elif import_data and suffix == ".xlsx":  # One sheet, its header row, and optionally a link to it.
                from .workbook_link import WorkbookImportDialog
                dialog = WorkbookImportDialog(self, path)
                try:
                    accepted = dialog.exec() == WorkbookImportDialog.DialogCode.Accepted
                    sheet, frame, link = dialog.sheet, dialog.result, dialog.link_spec
                finally:
                    dialog.deleteLater()
                if not accepted or frame is None:
                    return
                titles = self.project.add_tables({sheet: frame}, info_defaults=self.info_defaults)
                if link is not None:  # File → Update from file… reads this sheet again.
                    self.project.attach_source(titles[0], link)
                self.status(qt("qt.imported", count=len(titles)))
            else:
                stale = []
                titles = self.project.load(path, import_warnings=import_warnings, info_defaults=self.info_defaults,
                                           affected_runs=stale)
                self.refresh_runs([run for run in stale if run.result is not None])
                self.status(qt("qt.imported", count=len(titles)))
        except Exception as error:  # Nothing changed: no tab was added and the active one is as it was.
            self.error(qt("qt.open_failed", name=path.name, error=error))
            return
        if import_warnings:
            self.status(qt("qt.import_skipped", items=", ".join(dict.fromkeys(import_warnings))))
        if focus := initial_sheet_reference(initial_sheet, self.project.runs,
                                             lambda method: "graph" if method == GROUPED_GRAPH else run_view(method)):
            self.open_sheet(focus)
            return
        sheets = [title for title in titles if not stored_legacy_view(self.project.tables[title])]
        if sheets:
            self.show_sheet("data", sheets[0])
        elif self.project.runs:
            run = self.project.runs[0]
            self.open_sheet((preferred_view(run, run.result), 0))
        elif replace and self.project.info_sheets:
            self.show_sheet("info", next(iter(self.project.info_sheets)))
        elif replace and self.project.layouts:
            self.open_sheet(("layout", 0))
        else:
            self.refresh()

    def _put_project(self, project, *, reuse):
        """Show a project just read in the empty active tab (``reuse``) or in a new tab."""
        if reuse:
            self._drop_gallery()
            self.gallery_view = {"kind": None, "text": ""}
            self.dispose_inspector()
            self.info_editor = None
            if self.recovery is not None:
                self.recovery.forget(self.project)
            project.number = self.project.number
            self.sessions.active.reset(project)
            if self.project_search is not None:
                self.project_search.invalidate_for_project_switch()
            if self.duplicate_rows is not None:
                self.duplicate_rows.invalidate()
            if self.special_cells is not None:
                self.special_cells.invalidate()
        else:
            self.project_number = max(self.project_number + 1, project.number)
            project.number = self.project_number
            self._activate(self.sessions.add(project))

    # == recovery copies ==========================================================================
    def room_for_project(self):
        return self.project.is_empty() or not self.sessions.full()

    def place_project(self, project):
        """Open a project read elsewhere (a recovered copy) in its own tab. False when the active tab must stay."""
        if not self.room_for_project() or not self.prepare_project_change():
            return False
        self._put_project(project, reuse=self.project.is_empty())
        sheets = [title for title in project.tables if not stored_legacy_view(project.tables[title])]
        if sheets:
            self.show_sheet("data", sheets[0])
        elif project.info_sheets:
            self.show_sheet("info", next(iter(project.info_sheets)))
        elif project.layouts:
            self.open_sheet(("layout", 0))
        else:
            self.refresh()
        return True

    def recover_projects(self):
        """File → Recover projects…: choose copies to reopen, leave for later or delete."""
        if self.recovery is None or self.busy():
            return
        self.recovery.hide_notice()
        dialog = RecoveryDialog(self.recovery, self)
        if dialog.exec() == RecoveryDialog.DialogCode.Accepted and dialog.chosen:
            self.recovery.recover(dialog.chosen)

    def recovery_settings(self):
        if self.recovery is not None:
            RecoverySettingsDialog(self.recovery, self).exec()

    def save(self, *, as_new=False, as_copy=False):
        if self.busy() or not self.settle_graph_draft():
            return False
        project = self.project
        self._commit_sheet_edit()
        self.flush_info()
        if self.job is not None:
            # Committing the editor can start a linked calculation. Save this project when it settles.
            def save_after_edit():
                if self.project is project:
                    self.save(as_new=as_new, as_copy=as_copy)

            self._deferred.append(save_after_edit)
            return False
        if not (project.tables or project.info_sheets or project.layouts):
            return False
        path = None if as_new or as_copy else project.path
        if path is None:
            title = tr("command.save_project_as")
            suggested = project.origin.with_suffix(".alab").name if project.origin else project.save_suggestion or ""
            if as_copy:
                title = qt("qt.save_copy")
                suggested = qt("qt.save_copy_name", name=Path(project.title).stem) + ".alab"
            name, _ = QFileDialog.getSaveFileName(self, title, suggested,
                                                  f"{tr('prompt.project_filetype')} (*.alab)")
            if not name:
                return False
            path = Path(name)
            if not path.suffix:
                path = path.with_suffix(".alab")
            if self.sessions.holding(path, besides=self.sessions.active) is not None:
                self.error(qt("qt.save_conflict", name=path.name))  # Never overwrite a project open in another tab.
                return False
        try:
            if as_copy:
                project.save(path, as_copy=True)
            else:
                project.save(path)
        except (ValueError, OSError, TypeError) as error:
            self.error(error)
            return False
        if as_copy:
            self.status(qt("qt.saved_copy", name=path.name))
            return True
        if self.recovery is not None:
            self.recovery.saved(self.project)
        remember_project(path)
        self.status(tr("status.saved", name=path.name))
        self.refresh()
        return True

    def export(self):
        if not self.selected or not self.settle_graph_draft():
            return
        kind, key = self.selected
        try:
            if kind in RUN_KINDS and self.project.runs[key].calculation_error:
                raise ValueError(qt("qt.export_stale_result"))
            if kind == "info":
                sheet = self.project.info_sheets[key]
                path, _ = QFileDialog.getSaveFileName(self, tr("command.export"), f"{sheet.title}.txt", "Text (*.txt)")
                if path:
                    lines = [f"Info sheet · {sheet.title}", "", "Constants"]
                    lines += [f"• {name} = {value}" for name, value in sheet.fields]
                    lines += ["", "Notes", *(f"> {line}" for line in sheet.notes.splitlines())]
                    _export_text_file(path, lambda staged: staged.write_text("\n".join(lines) + "\n", encoding="utf-8"))
            elif kind in {"graph", "layout", "saved-layout"}:
                run = None
                if kind == "layout":
                    layout = self.project.layouts[key]
                    figure, name = self.project.layout_figure(layout), layout.name
                else:
                    run = self.project.runs[key]
                    figure = run.result.figure if run.result is not None else None
                    name = self.project.sheet_title(self.selected)
                vector = self.project.imported_vector_format(run) if run is not None else None
                if figure is None and vector is None:
                    raise ValueError(qt("qt.layout_missing"))
                filters = [("PNG (*.png)", ".png"), ("SVG (*.svg)", ".svg"),
                           ("PDF (*.pdf)", ".pdf"), ("TIFF (*.tif *.tiff)", ".tif")] if figure is not None else []
                native_suffix = f".{vector}" if vector else None
                if native_suffix:
                    label = qt("qt.vector_edited" if run.method == SAVED_EDITABLE_GRAPH else "qt.vector_original")
                    filters = [(f"{vector.upper()} — {label} (*{native_suffix})", native_suffix),
                               *(item for item in filters if item[1] != native_suffix)]
                path, chosen = QFileDialog.getSaveFileName(
                    self, qt("qt.export_graph"), f"{name}{filters[0][1]}",
                    ";;".join(label for label, _ in filters))
                if path:
                    if not Path(path).suffix:
                        path += dict(filters).get(chosen, filters[0][1])
                    if Path(path).suffix.lower() == native_suffix:
                        self.project.export_imported_vector(run, path)
                    elif figure is None:
                        raise ValueError(qt("qt.layout_missing"))
                    elif kind == "layout":
                        self.project.export_layout(layout, path)
                    else:
                        export_graph(figure, path, size_inches=imported_paper(run))
            else:
                if kind == "data":
                    frame, index = self.project.tables[key].frame(mask_excluded=True), False
                    name = key
                else:
                    run = self.project.runs[key]
                    if run.result is None or not run.result.tables:
                        raise ValueError(qt("qt.not_calculated"))
                    tables = list(run.result.tables.items())
                    position = self.result_tabs.currentIndex() if self.result_tabs is not None else 0
                    name, frame = tables[max(0, position)]
                    index = True
                path, _ = QFileDialog.getSaveFileName(self, qt("qt.export_table"), f"{safe_stem(name)}.csv", "CSV (*.csv)")
                if path:
                    if not Path(path).suffix:
                        path += ".csv"
                    safe_csv(path, frame, index=index)
            if path:
                self.status(qt("qt.exported", name=Path(path).name))
        except (OSError, ValueError, TypeError) as error:
            self.error(error)

    def export_current_layout_emf(self, run):
        if not self.settle_graph_draft():
            return
        path, _ = QFileDialog.getSaveFileName(self, tr("layout.export_current_emf"), f"{run.name}.emf", "EMF (*.emf)")
        if not path:
            return
        if not Path(path).suffix:
            path += ".emf"
        try:
            self.project.export_imported_vector(run, path, current_layout=True)
        except (OSError, ValueError, TypeError) as error:
            self.error(error)
            return
        self.status(qt("qt.exported", name=Path(path).name))

    def export_with_options(self):
        """File → Export with options…: size in mm, DPI, transparency and SVG text for a graph or layout."""
        if not self.selected or self.selected[0] not in {"graph", "layout", "saved-layout"}:
            self.error(ui("Select a calculated graph or layout to export with options."))
            return
        if not self.settle_graph_draft():
            return
        from analisi.figure_export import check_destination
        from analisi.layout_geometry import page_size
        from .export_options import FORMAT_NAMES, ExportOptionsDialog
        kind, key = self.selected
        layout = self.project.layouts[key] if kind == "layout" else None
        if layout is not None:
            figure, name = self.project.layout_figure(layout), layout.name
        else:
            run = self.project.runs[key]
            figure = run.result.figure if run.result is not None else None
            name = run.name
            if run.calculation_error:
                self.error(qt("qt.export_stale_result"))
                return
        if figure is None or not figure.axes:
            self.error(ui("Export with options is available for calculated native graphs and layouts. "
                          "Imported graphs and layouts keep their original export."))
            return
        layout_size = (page_size(layout.columns, len(layout.panels), layout.paper,
                                 legend_reserve=self.project.layout_legend_info(layout)[2])
                       if layout is not None else None)
        raster_panels = kind == "saved-layout" and ZIP_LAYOUT not in run.options
        recorded_paper = imported_paper(None if layout is not None else run)
        size = tuple(recorded_paper or figure.get_size_inches())
        dialog = ExportOptionsDialog(self, size, raster_panels=raster_panels,
                                     layout_size=layout_size)
        if dialog.exec() != ExportOptionsDialog.DialogCode.Accepted or dialog.result is None:
            return
        settings = dialog.result
        fmt = settings["format"]
        label = next(text for text, value in FORMAT_NAMES.items() if value == fmt)
        suffix = ".tif" if fmt == "tiff" else f".{fmt}"
        pattern = "*.tif *.tiff" if fmt == "tiff" else f"*{suffix}"
        path, _ = QFileDialog.getSaveFileName(self, tr("command.export_with_options"), f"{name}{suffix}",
                                              f"{label} ({pattern})")
        if not path:
            return
        if not Path(path).suffix:
            path += suffix
        try:
            check_destination(path, fmt)
            if layout is not None:
                self.project.export_layout(layout, path, settings)
            else:
                export_graph(figure, path, settings, size_inches=recorded_paper)
        except (OSError, ValueError, TypeError) as error:
            self.error(error)
            return
        self.status(tr("interface.exported", name=Path(path).name))

    def export_pdf_bundle(self):
        if self.busy() or not self.settle_graph_draft():
            return
        from .pdf_bundle import PdfBundleDialog, bundle_sheets
        graphs = [index for index, run in enumerate(self.project.runs) if preferred_view(run, run.result) == "graph"
                  or (run.result is not None and run.result.figure is not None)]
        entries, notes = bundle_sheets(self.project, graphs, LEGACY_GRAPH_METHODS)
        if not entries:
            self.error(" ".join([tr("pdf.empty"), *notes]))
            return
        dialog = PdfBundleDialog(self, entries, notes)
        if dialog.exec() != PdfBundleDialog.DialogCode.Accepted or dialog.result is None:
            return
        path, _ = QFileDialog.getSaveFileName(self, tr("pdf.title"), f"{self.project.title}.pdf", "PDF (*.pdf)")
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        by_ref = {entry.ref: entry for entry in entries}
        chosen = [by_ref[ref] for ref in dialog.result["refs"]]
        try:
            pages = self.project.export_pdf_pages([entry.ref for entry in chosen], path, dialog.result["settings"],
                                                  [entry.label for entry in chosen])
        except (OSError, ValueError, TypeError) as error:
            self.error(error)
            return
        count = tr("pdf.one_page") if pages == 1 else tr("pdf.many_pages", count=pages)
        self.status(tr("pdf.exported", pages=count, name=Path(path).name))

    def export_batch(self, *, family=None):
        """Write one file per selected figure from the project or the active family."""
        refs = heading = notice = None
        if family is not None:
            refs = [ref for ref in self.confirmed_family_sheets() if sheet_section(ref[0]) == sheet_section(family)]
            if not refs:
                return
            heading = qt(f"qt.family_{family}_list")
            if family == "layout" and self._family_shared_panels:
                notice = qt("qt.family_shared_panels")
        elif self.busy() or not self.settle_graph_draft():
            return
        from .batch_export_dialog import BatchExportDialog, batch_rows
        project = self.project  # The active project: the dialog is modal, so it cannot change while it runs.
        rows = batch_rows(project, LEGACY_GRAPH_METHODS, refs=refs)
        if not any(row.ready for row in rows):
            self.error(" ".join([tr("pdf.empty"), *dict.fromkeys(row.reason for row in rows)]))
            return
        folder = project.path.parent if project.path is not None else ""
        dialog = BatchExportDialog(self, project, rows, folder, heading=heading, notice=notice)
        try:
            dialog.exec()
            if dialog.outcomes is not None:
                counts = dialog.counts()
                self.status(batch_text("status", done=counts["done"], total=len(dialog.outcomes),
                                       folder=dialog.batch.folder.name or str(dialog.batch.folder)))
        finally:
            dialog.deleteLater()

    def export_report(self):
        from .report_dialog import export_report
        export_report(self)

    def import_excel_workbook(self, path=None):
        from .excel_workbook import import_workbook
        import_workbook(self, path)

    def export_excel_workbook(self, path=None):
        from .excel_workbook import export_workbook
        export_workbook(self, path)

    def choose_processes(self):
        if self.busy():
            return
        from .processes import ProcessesDialog

        path = config_path()
        dialog = ProcessesDialog(path, self)
        if dialog.exec() == ProcessesDialog.DialogCode.Accepted:
            parallel.configure(dialog.setting)
            self.status(tr("processes.saved", count=parallel.status()["processes"]))

    def choose_language(self):
        codes = list(LANGUAGE_NAMES)
        names = [LANGUAGE_NAMES[code] for code in codes]
        from analisi.i18n import active_language
        choice, ok = QInputDialog.getItem(self, tr("command.language"), tr("command.language"), names,
                                          codes.index(active_language()), False)
        if ok:
            try:
                save_language(config_path(), codes[names.index(choice)])
            except (OSError, ValueError) as error:
                self.error(error)
                return
            QMessageBox.information(self, tr("command.language"), qt("qt.language_restart"))

    def show_shortcuts(self):
        from .shortcuts_dialog import ShortcutsDialog
        dialog = ShortcutsDialog(self)
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()

    def focus_workspace_pane(self, step):
        """Cycle among the visible working panes without changing the active sheet."""
        body = self.gallery if self.gallery is not None else self.page
        preferred = None
        if self.gallery is not None:
            preferred = self.gallery.search
        elif self.sheet is not None:
            preferred = self.sheet
        elif self.result_tabs is not None:
            preferred = self.result_tabs.currentWidget()
        elif self.info_editor is not None:
            preferred = self.info_editor.notes
        elif self.plot_tools is not None:
            preferred = self.plot_tools.canvas
        notes = self.worksheet_notes
        notes_target = None
        if notes is not None:
            notes_target = notes.editor.notes if notes.editor is not None else notes.select
        inspector = self.inspector

        def focusable(widget):
            return (widget is not None and widget.isVisible() and widget.isEnabled()
                    and bool(widget.focusPolicy() & Qt.FocusPolicy.TabFocus))

        def target(scope, widget):
            if scope is None or not scope.isVisible():
                return None
            if focusable(widget):
                return widget
            return next((child for child in scope.findChildren(QWidget) if focusable(child)), None)

        source_dock = getattr(self.page, "xy_source_dock", None) if self.gallery is None else None
        source_scope = source_dock.pane if (source_dock is not None and source_dock.is_open) else None
        source_target = source_dock.table if source_scope is not None else None
        objects_dock = getattr(self.page, "layout_objects_dock", None) if self.gallery is None else None
        objects_scope = objects_dock.pane if (objects_dock is not None and objects_dock.is_open) else None
        objects_target = objects_dock.tree if objects_scope is not None else None
        panes = [(scope, destination) for scope, widget in (
            (self.nav_card, self.navigator), (body, preferred), (source_scope, source_target),
            (objects_scope, objects_target), (notes, notes_target),
            (inspector, inspector.selector if inspector is not None else None))
                 if (destination := target(scope, widget)) is not None]
        if not panes:
            return
        focused = QApplication.focusWidget()
        origin = next((index for index in reversed(range(len(panes))) if focused is not None
                       and (panes[index][0] is focused or panes[index][0].isAncestorOf(focused))), None)
        index = (origin + step) % len(panes) if origin is not None else (0 if step > 0 else len(panes) - 1)
        destination = panes[index][1]
        window = destination.window()
        if window is not QApplication.activeWindow():
            window.raise_()
            window.activateWindow()
        reason = Qt.FocusReason.TabFocusReason if step > 0 else Qt.FocusReason.BacktabFocusReason
        destination.setFocus(reason)

    def check_updates(self):
        from .updates import UpdatesDialog
        dialog = UpdatesDialog(self)
        while dialog.exec() == QDialog.DialogCode.Accepted:
            self._pending_update = dialog.apply_update
            try:
                if self.close():
                    break
                if self.job is not None:
                    dialog.show_error("qt.update_wait_for_job")
            finally:
                self._pending_update = None
        dialog.deleteLater()

    def about(self):
        QMessageBox.about(self, qt("qt.about"), qt("qt.about_text", version=VERSION_LABEL, qt=PYSIDE_VERSION))

    # == window events ===========================================================================
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        for url in event.mimeData().urls():
            path = url.toLocalFile()
            if path and Path(path).suffix.lower() in PROJECT_SUFFIXES | DATA_SUFFIXES:
                self.open_path(path)
                break

    def closeEvent(self, event):
        if self._pending_update is not None and self.job is not None:
            event.ignore()
            return
        self.drawing.cancel()
        self.table_move.cancel()
        self.insets.cancel()
        if self.job is not None:  # Stop the calculation first; the window closes (asking as usual) when it ends.
            self._close_pending = True
            self.cancel_calculation()
            self.status(qt("qt.closing_after_job"))
            event.ignore()
            return
        if not self.confirm_close(updating=self._pending_update is not None):
            event.ignore()
            return
        if self._pending_update is not None:
            try:
                self._pending_update()
            except OSError:
                QMessageBox.warning(self, qt("qt.check_updates"), qt("qt.update_launch_failed"))
                event.ignore()
                return
        self.timer.stop()
        self.live_layout.timer.stop()
        self.close_worksheet_notes()
        if self.project_search is not None:
            self.project_search.close()
        if self.duplicate_rows is not None:
            self.duplicate_rows.close()
        if self.special_cells is not None:
            self.special_cells.close()
        self._drop_gallery()
        self.worker.shutdown(wait=False, cancel_futures=True)
        if self.recovery is not None:  # Every project was saved or discarded: their copies go.
            self.recovery.shutdown([session.project for session in self.sessions])
        if self._release_gc is not None:
            self._release_gc()
        event.accept()
