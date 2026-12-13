"""Format Graph on Qt: title, labels, fonts, axes, series and reference lines.

The dialog edits the same style dictionary as the classic one (``analisi.graph_dialog``) and validates
it with the engine, legend formatting, axis guides, bands and breaks included. Annotations and shapes have
their own dialogs, as do dendrograms and clustered heat maps. Q–Q panel settings are preserved.
"""
from copy import deepcopy

import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.colors import is_color_like, to_hex
from matplotlib.figure import Figure
from PySide6.QtCore import QLocale, QSignalBlocker, Qt, QTimer
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox,
                               QDoubleSpinBox, QFormLayout, QFrame, QGridLayout, QGroupBox, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QScrollArea,
                               QSpinBox, QTabWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from analisi.axis_breaks import (AXIS_BREAKS, P_HORIZONTAL, P_RIGHT as P_BREAKS_RIGHT, P_STACKED, SUPPORT_ATTR,
                                 axis_breaks_panel_problem, axis_breaks_problem, axis_breaks_reason)
from analisi.plot_insets import INSET_SUPPORT_ATTR, PLOT_INSETS, insets_problem, insets_reason
from analisi.axis_guides import AXIS_BANDS, AXIS_GUIDES
from analisi.category_graphs import (AS_GRAPH, BAR_BASELINE, BAR_BLOCK_PLACEMENTS, BAR_DIRECTION, BAR_DIRECTIONS,
                                     BAR_SPACING_DEFAULTS, BAR_SPACING_MAXIMUMS, BOTH_INTERVALS,
                                     GROUPED_BAR_SPACING, GROUPED_SERIES_COMPATIBLE_STYLES, GROUPED_SERIES_ORDER, HORIZONTAL_BARS,
                                     INTERVAL_DIRECTIONS, LEFT_SIDE, RIGHT_AXIS_FIELDS, RIGHT_SIDE,
                                     RIGHT_TICK_FIELDS, SHOW_RIGHT_TITLE, SHOW_UNUSED_LEFT_AXIS,
                                     SERIES_BOUNDARY_SPACING, SERIES_DIVIDERS, SERIES_SIDE, SERIES_SIDES, VERTICAL_BARS,
                                     LOWER_INTERVAL, RELATIVE_PLACEMENTS, SERIES_DRAW_STYLES, SERIES_INTERVAL_DIRECTION,
                                     SERIES_PLACEMENT, SERIES_STYLE, STACK_BY_AXIS, STACK_PREVIOUS, UPPER_INTERVAL,
                                     STACKED_PLACEMENTS, BARS as GROUPED_BARS, RAW as GROUPED_RAW,
                                     LINE_SYMBOLS as GROUPED_LINE_SYMBOLS, SYMBOLS as GROUPED_SYMBOLS,
                                     category_graph, grouped_right_series, grouped_series_names, grouped_series_summaries,
                                     prune_series_styles, series_boundary_spacing, series_interval_directions,
                                     series_placements, transpose_grouped_bar_style)
from analisi.field_error import FieldError
from analisi.graph_annotations import ANNOTATIONS
from analisi.grouped_series_catalog import translate_grouped_error
from analisi.grouped_summaries import GROUPED_SUMMARIES, SERIES_SUMMARY
from analisi.legacy_restore import SAVED_XY
from analisi.legacy_xy_intervals import BOTH, DIRECTIONS, ERROR_APPEARANCE, LOWER, MEASURES, UPPER
from analisi.linked_tables import TABLES
from analisi.graph_legend import LEGEND_OPTIONS_KEY
from analisi.graph_shapes import SHAPES
from analisi.observation_labels import (DEFAULT_LIMIT, LABELS, MAX_LIMIT, ROW_TITLE, _text_mask, label_statuses,
                                        translate_label_error, validate_labels)
from analisi.point_style import POINTS
from analisi.bubble_style import describe_bubble_artists
from analisi.hierarchical_style import describe_hierarchical_artists
from analisi.linked_axes import LINKED_AXES, P_RIGHT, linked_axes_reasons
from analisi.i18n import active_language, tr, translate_message
from analisi.grouped_bar_style import BAR_APPEARANCE, CAP_PRESETS, DEFAULT_CAP_LENGTHS
from analisi.presentation import (FONT_FAMILIES, GROUPED_PREFIX, INTERVAL_STYLE_FIELDS, LEGEND_LOCATIONS, LINE_STYLES, MARKERS, SCALES,
                                  GraphSeries, active_series_fields, apply_style, axis_has_numeric_ticks,
                                  confidence_ellipses_hidden, graph_series, validate_graph_style, zero_baseline_axes)
from analisi.probability_scale import FRACTION_SCALE, PERCENT_SCALE, PROBABILITY_SCALES
from analisi.qq_panels import PANEL_KEY
from analisi.series_layers import XY_SERIES_ORDER
from analisi.worksheet_row_identity import row_tokens
from analisi.workbench import analyse
from analisi.xy_error_bands import (INTERVAL_STYLE, clean_band_options, has_y_intervals,
                                     validate_band_confirmation)
from analisi.xy_series import (BAR_WIDTH, BARS, DRAW_STYLES, RECIPE_KEYS, SCALES as XY_SCALES, SERIES_SOURCES,
                               SIDES, STEP, _is_compatible_column, assign_colors, new_series_id, parse_bar_width,
                               prune_options, resolve_xy_entries, series_entries_from_options, xy_series)

from .graph_axis_click import right_y_axes
from .strings import qt
from .theme import fit_dialog, keep_on_screen
from .xy_error_bands import XYBandControls, series_default_color, translate_band_error

# Captions are catalog keys shared with the classic dialog (analisi/graph_dialog.py, which needs Tk).
AXIS_FIELDS = {"min": "graph.axis.min", "max": "graph.axis.max", "step": "graph.axis.step",
               "start": "graph.axis.start", "minor": "graph.axis.minor", "decimals": "graph.axis.decimals"}
FONT_FIELDS = {"title_size": "graph.field.font_title", "label_size": "graph.field.font_labels",
               "tick_size": "graph.field.font_ticks", "legend_size": "graph.field.font_legend"}
SERIES_LABELS = {key: "graph.series." + key
                 for key in ("label", "color", "line_style", "width", "marker", "marker_size", "marker_color",
                             "interval_color", "interval_width", "interval_caps")}
SERIES_COLOR_FIELDS = {"color", "marker_color", "interval_color"}
SERIES_NUMBER_FIELDS = {"width", "marker_size", "interval_width", "interval_caps"}
DEFAULT = "Analysis default"
SCALE_LABELS = {"linear": "graph.choice.linear", "log": "graph.choice.log",
                FRACTION_SCALE: "graph.choice.probability", PERCENT_SCALE: "graph.choice.probability_percent"}
RIGHT_SCALE_LABELS = {"Linear": "graph.choice.linear", "Log": "graph.choice.log"}
RIGHT_NUMBER_FIELDS = {"min": "Right minimum", "max": "Right maximum", **RIGHT_TICK_FIELDS}
RIGHT_CONTROLS = {
    "Right title": "title", "Right scale": "scale", **{name: key for key, name in RIGHT_NUMBER_FIELDS.items()},
    SHOW_RIGHT_TITLE: "show_title", SHOW_UNUSED_LEFT_AXIS: "unused_left",
}
LEGEND_LABELS = {location: "graph.legend." + location.replace(" ", "_") for location in LEGEND_LOCATIONS}
FRAME_LABELS = {"open": "graph.frame.open", "box": "graph.frame.box"}
LINE_LABELS = {style: "graph.line." + style.replace("-", "_") for style in LINE_STYLES}
MARKER_LABELS = {"Circle": "graph.marker.circle", "Square": "graph.marker.square",
                 "Diamond": "graph.marker.diamond", "Triangle up": "graph.marker.triangle_up",
                 "Triangle down": "graph.marker.triangle_down", "Plus": "graph.marker.plus",
                 "Cross": "graph.marker.cross", "Star": "graph.marker.star", "No symbol": "graph.marker.none"}
DRAW_LABELS = {"Points": "graph.draw.points", "Line": "graph.draw.line", "Line and points": "graph.draw.line_points",
               STEP: "graph.draw.step", BARS: "graph.draw.bars"}
GROUPED_DRAW_LABELS = {
    AS_GRAPH: "grouped.draw.as_graph",
    GROUPED_BARS: "grouped.draw.bars",
    GROUPED_SYMBOLS: "grouped.draw.symbols",
    GROUPED_LINE_SYMBOLS: "grouped.draw.line_symbols",
}
GROUPED_PLACEMENT_LABELS = {
    AS_GRAPH: "grouped.draw.as_graph",
    **{mode: f"grouped.placement.{key}"
       for mode, key in zip(RELATIVE_PLACEMENTS,
                            ("beside", "overlay", "stack", "gap", "block", "overlay_shorter", "stack_by_axis"), strict=True)},
}
GROUPED_INTERVAL_LABELS = {
    AS_GRAPH: "grouped.draw.as_graph",
    BOTH_INTERVALS: "grouped.interval.both",
    UPPER_INTERVAL: "grouped.interval.upper",
    LOWER_INTERVAL: "grouped.interval.lower",
}
GROUPED_SUMMARY_LABELS = {
    AS_GRAPH: "grouped.draw.as_graph",
    "Mean": "grouped.summary.mean",
    "Mean and SD": "grouped.summary.sd",
    "Mean and SEM": "grouped.summary.sem",
    "Mean and 95% CI": "grouped.summary.mean_ci",
    "Mean and range": "grouped.summary.mean_range",
    "Median": "grouped.summary.median",
    "Median and range": "grouped.summary.median_range",
    "Median and interquartile range": "grouped.summary.quartiles",
    "Median and interquartile range (n + 1)": "grouped.summary.weibull_quartiles",
    "Median and 95% CI": "grouped.summary.median_ci",
    "Geometric mean": "grouped.summary.geometric",
    "Geometric mean and geometric SD": "grouped.summary.geometric_sd",
    "Geometric mean and 95% CI": "grouped.summary.geometric_ci",
}
SIDE_LABELS = {"Left": "graph.side.left", "Right": "graph.side.right"}
DEFAULT_LABELS = {DEFAULT: "graph.choice.analysis_default"}
SERIES_KINDS = {"line": ("Line", "graph.kind.line"), "errorbar": ("Error bars", "graph.kind.errorbar"),
                "scatter": ("Scatter", "graph.kind.scatter"), "bar": ("Bar", "graph.kind.bar")}


def series_name(series):
    """The selector text of a plot element: the kind is translated, the legend label stays literal."""
    english, key = SERIES_KINDS.get(series.kind, (None, None))
    parts = series.key.split(":", 2)
    caption = tr(key) if key else english
    if key is None or caption == english or len(parts) != 3:
        return series.name
    _, number, label = parts
    return f"{caption} · {label} ({number})" if label else f"{caption} {number}"


def choice_text(labels, value):
    key = labels.get(value)
    return tr(key) if key else value


# Kept as they are: edited by their own dialogs (annotations, shapes) or not editable on Qt yet.
KEPT = ("groups", ANNOTATIONS, SHAPES, PANEL_KEY, "hierarchical", "bubble", POINTS, LABELS, TABLES, XY_SERIES_ORDER)
GROUPED_ROW_LABEL_STYLES = frozenset({GROUPED_BARS, GROUPED_SYMBOLS, GROUPED_LINE_SYMBOLS})
ERROR_DIRECTION_LABELS = {UPPER: "grouped.interval.upper", LOWER: "grouped.interval.lower",
                          BOTH: "grouped.interval.both"}
ERROR_MEASURE_LABELS = {"sd": "grouped.summary.sd", "sem": "grouped.summary.sem",
                        "ci95": "grouped.summary.mean_ci", "range": "grouped.summary.mean_range"}
INHERIT_ERROR_DIRECTION = "inherit"


class Choice(QComboBox):
    """A combobox that shows translated captions and returns the canonical value."""

    def __init__(self, values, labels, value=None):
        super().__init__()
        self.set_values(values, labels)
        self.set(value)

    def set_values(self, values, labels):
        current = self.value() if self.count() else None
        self.blockSignals(True)
        self.clear()
        for value in values:
            self.addItem(choice_text(labels, value), value)
        self.blockSignals(False)
        if current is not None:
            self.set(current)

    def set(self, value):
        index = self.findData(value)
        self.setCurrentIndex(index if index >= 0 else 0)

    def value(self):
        return self.currentData()


def _color_button(field):
    button = QPushButton(tr("graph.field.pick"))

    def pick():
        try:
            initial = QColor(to_hex(field.text().strip() or "#2866ae", keep_alpha=False))
        except ValueError:
            initial = QColor("#2866ae")
        color = QColorDialog.getColor(initial, field.window())
        if color.isValid():
            field.setText(color.name())

    button.clicked.connect(pick)
    return button


def _xy_series_id(series):
    if series.key.startswith("xy:1:"):
        return series.key[len("xy:1:"):]
    return series.name


class _SeriesSourceDialog(QDialog):
    """Picker for a worksheet and its X/Y numeric columns when adding or replacing an XY series."""

    def __init__(self, parent, sheets, *, title, initial=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.sheets = sheets
        self.result = None

        outer = QVBoxLayout(self)
        self.banner = QLabel()
        self.banner.setObjectName("errorBanner")
        self.banner.setWordWrap(True)
        self.banner.setVisible(False)
        outer.addWidget(self.banner)

        form = QFormLayout()
        self.sheet = QComboBox()
        for name in sheets:
            self.sheet.addItem(name, name)
        self.x = QComboBox()
        self.y = QComboBox()
        form.addRow(tr("graph.series.source_sheet"), self.sheet)
        form.addRow(tr("graph.series.source_x"), self.x)
        form.addRow(tr("graph.series.source_y"), self.y)
        outer.addLayout(form)

        buttons = QDialogButtonBox()
        ok = buttons.addButton(tr("graph.format.apply"), QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton(tr("graph.format.cancel"), QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)
        for btn in self.findChildren(QPushButton):
            btn.setAutoDefault(False)
        ok.setAutoDefault(True)
        ok.setDefault(True)

        self.sheet.currentIndexChanged.connect(self._populate_columns)
        if initial and initial.get("sheet_name") in sheets:
            self.sheet.setCurrentIndex(list(sheets).index(initial["sheet_name"]))
        self._populate_columns(initial=initial)
        QWidget.setTabOrder(self.sheet, self.x)
        QWidget.setTabOrder(self.x, self.y)
        if hasattr(parent, "parent") and hasattr(parent.parent(), "show_shortcuts"):
            QShortcut(QKeySequence("F1"), self, parent.parent().show_shortcuts)
        fit_dialog(self, 440, 210)

    def _populate_columns(self, *_args, initial=None):
        sheet_name = self.sheet.currentData()
        record = self.sheets.get(sheet_name)
        columns = list(record["frame"].columns) if record else []
        for box in (self.x, self.y):
            box.clear()
            for col in columns:
                box.addItem(str(col), str(col))
        if initial:
            if initial.get("x_name") in columns:
                self.x.setCurrentIndex(columns.index(initial["x_name"]))
            if initial.get("y_name") in columns:
                self.y.setCurrentIndex(columns.index(initial["y_name"]))
        elif len(columns) > 1:
            self.y.setCurrentIndex(1)

    def accept(self):
        sheet_name = self.sheet.currentData()
        record = self.sheets.get(sheet_name)
        x_name = self.x.currentData()
        y_name = self.y.currentData()
        if not record or not x_name or not y_name or x_name == y_name:
            self.banner.setText(tr("graph.series.bad_source"))
            self.banner.setVisible(True)
            return
        frame = record["frame"]
        var_types = record.get("var_types", {})
        if not (_is_compatible_column(frame, x_name, var_types) and _is_compatible_column(frame, y_name, var_types)):
            self.banner.setText(tr("graph.series.bad_source"))
            self.banner.setVisible(True)
            return
        col_ids = record.get("col_ids", {})
        self.result = {
            "sheet_id": record.get("uid"),
            "sheet_name": sheet_name,
            "x_id": col_ids.get(x_name),
            "x_name": x_name,
            "y_id": col_ids.get(y_name),
            "y_name": y_name,
        }
        super().accept()


class GraphFormatDialog(QDialog):
    """Returns ``result`` (the new style); for XY / Grouped also ``*_update`` and ``*_result``."""

    def __init__(self, parent, axes, style, *, xy=None, grouped=None, imported_errors=None, initial_axis=None):
        super().__init__(parent)
        self.setWindowTitle(tr("graph.format.title"))
        self.axes, self.style, self.xy, self.grouped = axes, deepcopy(style), xy, grouped
        self.result = self.xy_update = self.xy_result = None
        self.grouped_update = self.grouped_result = None
        self.imported_errors = imported_errors
        self.imported_error_edit = None
        self.series = graph_series(axes)
        self.series_values = deepcopy(style.get("series", {}))
        options = (xy or {}).get("options") or {}
        self.xy_style = dict(options.get("Series style") or {})
        self.xy_side = dict(options.get("Series side") or {})
        self.xy_color = dict(options.get("Series color") or {})
        self.xy_entries = self._initial_xy_entries() if self.xy is not None else []
        self.xy_sources_group = self.xy_sources_table = self.xy_warnings_banner = None
        self.xy_add_button = self.xy_replace_button = self.xy_remove_button = None
        self.xy_move_up_button = self.xy_move_down_button = None
        self._xy_table_sync = False
        grouped_meta = getattr(axes, "_tramastat_grouped", None) or getattr(axes, "_tramastat_grouped_context", None)
        grouped_options = (grouped or {}).get("options") or {}
        self.grouped_meta = grouped_meta
        self.grouped_order = list((grouped_meta or {}).get("series_order", ()))
        self._grouped_present = self.grouped is not None or grouped_meta is not None
        self._grouped_layout = grouped_options.get("Placement of groups") or (grouped_meta or {}).get("layout")
        self._grouped_global_style = (
            grouped_options.get("Graph style")
            or (grouped_meta or {}).get("global_style")
            or (GROUPED_BARS if self._grouped_present else None)
        )
        self._grouped_stacked = self._grouped_layout in STACKED_PLACEMENTS
        self._grouped_incompatible_style = (
            self._grouped_present
            and not self._grouped_stacked
            and self._grouped_global_style not in GROUPED_SERIES_COMPATIBLE_STYLES
        )
        self._grouped_editable = (
            self.grouped is not None
            and not self._grouped_stacked
            and not self._grouped_incompatible_style
        )
        self.grouped_cap_presets = grouped_options.get(CAP_PRESETS)
        self.grouped_style_map = dict(grouped_options.get(SERIES_STYLE) or {})
        self.grouped_placement_map = dict(grouped_options.get(SERIES_PLACEMENT) or {})
        self.grouped_boundary_spacing = dict(series_boundary_spacing(grouped_options))
        self.grouped_dividers = deepcopy(style.get(SERIES_DIVIDERS) or {})
        self.grouped_data_sets = None
        self.grouped_interval_map = dict(grouped_options.get(SERIES_INTERVAL_DIRECTION) or {})
        self.grouped_summary_map = dict(grouped_series_summaries(grouped_options))
        self._grouped_raw = grouped_options.get("Input", GROUPED_RAW) == GROUPED_RAW
        self.grouped_right_names = grouped_right_series(grouped_options)
        self._grouped_right_supported = self._grouped_editable and grouped_options.get(BAR_DIRECTION) != HORIZONTAL_BARS
        self._grouped_has_intervals = any(
            grouped_options.get(key) not in (None, "None") for key in ("Interval", "Summary error")
        )
        self.series_index = -1
        self.axis_breaks = deepcopy(style.get(AXIS_BREAKS) or {})
        self.linked_axes = deepcopy(style.get(LINKED_AXES) or {})
        self.plot_insets = deepcopy(style.get(PLOT_INSETS) or [])
        self._breaks_previewed = False
        self._insets_previewed = False

        outer = QVBoxLayout(self)
        self.banner = QLabel()
        self.banner.setObjectName("errorBanner")
        self.banner.setWordWrap(True)
        self.banner.setVisible(False)
        outer.addWidget(self.banner)
        self.tabs = QTabWidget()
        outer.addWidget(self.tabs, 1)
        self.grouped_sections = False
        self.grouped_labels = None
        self.annotation_records = deepcopy(style.get(ANNOTATIONS, []))
        self.grouped_label_drafts = {}
        self.grouped_label_non_grouped = []
        self._grouped_preview_omitted = {}
        for record in deepcopy(style.get(LABELS, [])):
            if str(record.get("series", "")).startswith(GROUPED_PREFIX):
                self.grouped_label_drafts[record["series"]] = {
                    "enabled": record.get("show", True),
                    "color": str(record.get("color", "")),
                    "limit": str(record["limit"]) if "limit" in record else "",
                    "base": record,
                }
            else:
                self.grouped_label_non_grouped.append(record)
        self.scope_indexes = ()
        self.copy_bar_action = None
        self.global_bar_button = None
        self._appearance()
        self._axes()
        self._series()
        self._references()
        self.spacing_controls = {}
        self.spacing_enabled = None
        self.bar_direction = None
        self.bar_baseline = None
        if self.grouped is not None and self._grouped_global_style == GROUPED_BARS:
            self._bar_arrangement(grouped_options)
        self.settings_page, self.axes_page, self.appearance_page, self.references_page = (
            self.tabs.widget(i) for i in range(4))
        self.tabs.currentChanged.connect(lambda _=0: self._insets_states())
        if self.imported_errors is not None:
            self._imported_error_bars()
        if self.grouped is not None:
            from .grouped_appearance_panel import arrange_grouped_appearance
            arrange_grouped_appearance(self)
        if self.preview_canvas is not None and self.grouped is not None:
            self._update_grouped_preview()
        elif self.preview_canvas is not None and self.xy is not None:
            self._update_xy_preview()
        buttons = QDialogButtonBox()
        buttons.addButton(tr("graph.format.reset"), QDialogButtonBox.ButtonRole.ResetRole).clicked.connect(self.reset)
        if self.grouped is not None or self.xy is not None or self.imported_errors is not None:
            self.preview_button = buttons.addButton(tr("graph.format.preview"), QDialogButtonBox.ButtonRole.ActionRole)
            self.preview_button.setObjectName("formatPreviewButton")
            self.preview_button.setToolTip(tr("graph.format.preview_hint"))
            self.preview_button.clicked.connect(self._preview_button_clicked)
        self.followup = None
        if self.grouped is not None and hasattr(parent, "change_graph_type"):
            change = buttons.addButton(qt("qt.change_graph_type"), QDialogButtonBox.ButtonRole.ActionRole)
            change.setEnabled(parent.actions["change_graph_type"].isEnabled())
            change.clicked.connect(lambda: self._confirm_for("type"))
            help_button = buttons.addButton(tr("grouped_bar.help"), QDialogButtonBox.ButtonRole.HelpRole)
            help_button.clicked.connect(parent.show_shortcuts)
            apply = buttons.addButton(tr("graph.format.apply"), QDialogButtonBox.ButtonRole.ApplyRole)
            apply.clicked.connect(lambda: self._confirm_for("apply"))
            apply_button = buttons.addButton(tr("grouped_bar.ok"), QDialogButtonBox.ButtonRole.AcceptRole)
        else:
            apply_button = buttons.addButton(tr("graph.format.apply"), QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton(tr("graph.format.cancel"), QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        screen_width = self.screen().availableGeometry().width()
        if self.grouped is not None and buttons.sizeHint().width() > screen_width - 54:
            tools = QDialogButtonBox()
            for button in buttons.buttons():
                role = buttons.buttonRole(button)
                if role in (buttons.ButtonRole.ActionRole, buttons.ButtonRole.ResetRole, buttons.ButtonRole.HelpRole):
                    buttons.removeButton(button)
                    tools.addButton(button, role)
            outer.addWidget(tools)
            self.preview_canvas.setMinimumWidth(min(300, screen_width // 3))
            QTimer.singleShot(0, self, lambda: keep_on_screen(self))
        outer.addWidget(buttons)
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)
        apply_button.setAutoDefault(True)
        apply_button.setDefault(True)
        if self.grouped is not None:
            fit_dialog(self, 1040, 690)
        elif self.imported_errors is not None:
            fit_dialog(self, 620, 670)
        else:
            default_height = 640 if getattr(self, "xy_band_controls", None) is not None else 560
            fit_dialog(self, 940 if self.xy is not None else 620, 600 if self.xy is not None else default_height)
        if hasattr(parent, "show_shortcuts"):
            QShortcut(QKeySequence("F1"), self, parent.show_shortcuts)
        if initial_axis == "right" and self.right is not None:
            field = self.right["min"]
            self._focus(1, field)
            # Scroll after the dialog has laid out the axes page at its on-screen size.
            QTimer.singleShot(0, self, lambda: self.axes_page.ensureWidgetVisible(field))
        elif initial_axis and self.axis_breaks.get("axis") == initial_axis and self.breaks_button is not None:
            self._focus(1, self.breaks_button)
            QTimer.singleShot(0, self, lambda: self.axes_page.ensureWidgetVisible(self.breaks_button))
        elif initial_axis in self.axis_fields:
            field = self.axis_fields[initial_axis]["min"]
            if field.isEnabled():
                self._focus(1, field)
            else:
                self._focus(0, self.texts[f"{initial_axis}label"])

    # -- tabs ----------------------------------------------------------------------------------------
    def _tab(self, title):
        page = QWidget()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(page)
        self.tabs.addTab(scroll, title)
        return page

    def _imported_error_bars(self):
        page = self._tab(qt("qt.imported_xy_error_bars"))
        self.imported_error_tab_index = self.tabs.count() - 1
        layout = QVBoxLayout(page)
        form = QFormLayout()
        layout.addLayout(form)
        series = self.imported_errors["options"][self.imported_errors["style_key"]]["series"]
        self.imported_error_directions = [item["default"] for item in series]
        self.imported_error_measures = [item.get("measure", "sd") for item in series]
        self.imported_error_changes = [dict(item["changes"]) for item in series]
        self.imported_error_appearances = [dict(item.get(ERROR_APPEARANCE, {})) for item in series]
        self.imported_error_colors = [
            item["whisker_color"] if "whisker_color" in item else item["colors"][2] for item in series
        ]
        frame = self.imported_errors["frame"]
        self.imported_error_row_tokens = row_tokens(frame, range(len(frame)))
        self.imported_error_series = QComboBox()
        self.imported_error_series.setObjectName("importedErrorSeries")
        self.imported_error_series.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.imported_error_series.setMinimumContentsLength(12)
        labels = [str(item["label"]) for item in series]
        for index, (item, name) in enumerate(zip(series, labels, strict=True), 1):
            dataset = item.get("dataset", index)
            self.imported_error_series.addItem(name if labels.count(name) == 1 else f"{name} · {dataset}")
        self.imported_error_direction = Choice(DIRECTIONS, ERROR_DIRECTION_LABELS)
        self.imported_error_direction.setObjectName("importedErrorDirection")
        measure_label = qt("qt.imported_xy_error_measure")
        self.imported_error_measure = Choice(MEASURES.values(), ERROR_MEASURE_LABELS)
        self.imported_error_measure.setObjectName("importedErrorMeasure")
        self.imported_error_measure.setAccessibleName(measure_label)
        form.addRow(qt("qt.imported_xy_error_series"), self.imported_error_series)
        form.addRow(measure_label, self.imported_error_measure)
        form.addRow(qt("qt.imported_xy_error_direction"), self.imported_error_direction)
        self._imported_error_appearance_controls(form)
        self.imported_error_row = QSpinBox()
        self.imported_error_row.setObjectName("importedErrorRow")
        self.imported_error_row.setRange(1, max(1, len(self.imported_error_row_tokens)))
        self.imported_error_row.setKeyboardTracking(False)
        self.imported_error_point_direction = Choice((INHERIT_ERROR_DIRECTION, *DIRECTIONS), ERROR_DIRECTION_LABELS)
        self.imported_error_point_direction.setObjectName("importedErrorPointDirection")
        self.imported_error_point_direction.setItemText(0, qt("qt.imported_xy_error_inherit"))
        self.imported_error_row.setEnabled(bool(self.imported_error_row_tokens))
        self.imported_error_point_direction.setEnabled(self.imported_error_row.isEnabled())
        row_label = qt("qt.imported_xy_error_row")
        point_label = qt("qt.imported_xy_error_point_direction")
        self.imported_error_row.setAccessibleName(row_label)
        self.imported_error_point_direction.setAccessibleName(point_label)
        form.addRow(row_label, self.imported_error_row)
        form.addRow(point_label, self.imported_error_point_direction)
        note = QLabel(qt("qt.imported_xy_error_overrides"))
        note.setObjectName("infoBanner")
        note.setWordWrap(True)
        layout.addWidget(note)
        self.imported_error_preview = FigureCanvasQTAgg(Figure(figsize=(4.4, 3.0), dpi=76))
        self.imported_error_preview.setObjectName("importedErrorPreview")
        self.imported_error_preview.setMinimumSize(240, 200)
        layout.addWidget(self.imported_error_preview, 1)
        self._select_imported_error_series(0)
        self.imported_error_series.currentIndexChanged.connect(self._select_imported_error_series)
        self.imported_error_direction.currentIndexChanged.connect(self._set_imported_error_series_settings)
        self.imported_error_measure.currentIndexChanged.connect(self._set_imported_error_series_settings)
        self.imported_error_row.valueChanged.connect(self._select_imported_error_row)
        self.imported_error_point_direction.currentIndexChanged.connect(self._set_imported_error_point_direction)
        self.tabs.currentChanged.connect(self._preview_imported_error_tab)

    def _imported_error_appearance_controls(self, form):
        from .bubble_style import ColorField

        self.imported_error_color = ColorField("")
        label = qt("qt.imported_xy_error_color")
        self.imported_error_color.edit.setAccessibleName(label)
        self.imported_error_color.edit.setToolTip(qt("qt.imported_xy_error_color_hint"))
        form.addRow(label, self.imported_error_color)
        self.imported_error_width = QDoubleSpinBox()
        self.imported_error_caps = QDoubleSpinBox()
        size = QHBoxLayout()
        for field, caption, empty in (
                (self.imported_error_width, "qt.imported_xy_error_width", "qt.imported_xy_error_auto"),
                (self.imported_error_caps, "qt.imported_xy_error_caps", "qt.imported_xy_error_no_caps")):
            label = qt(caption)
            field.setAccessibleName(label)
            field.setDecimals(1)
            field.setRange(0, 72)
            field.setSingleStep(.5)
            field.setKeyboardTracking(False)
            field.setSpecialValueText(qt(empty))
            text = QLabel(label)
            text.setBuddy(field)
            size.addWidget(text)
            size.addWidget(field)
            field.valueChanged.connect(self._preview_imported_error_appearance)
        form.addRow(size)
        self.imported_error_color.changed.connect(self._store_imported_error_appearance)
        self.imported_error_color.edit.editingFinished.connect(self.preview)
        self.imported_error_color.pick.clicked.connect(self.preview)

    def _select_imported_error_series(self, index):
        with QSignalBlocker(self.imported_error_direction), QSignalBlocker(self.imported_error_measure):
            self.imported_error_direction.set(self.imported_error_directions[index])
            self.imported_error_measure.set(self.imported_error_measures[index])
        appearance = self.imported_error_appearances[index]
        with (QSignalBlocker(self.imported_error_color), QSignalBlocker(self.imported_error_width),
              QSignalBlocker(self.imported_error_caps)):
            self.imported_error_color.edit.setPlaceholderText(self.imported_error_colors[index])
            self.imported_error_color.setText(appearance.get("color", ""))
            self.imported_error_width.setValue(appearance.get("width", 0))
            self.imported_error_caps.setValue(appearance.get("caps", 0))
        if self.imported_error_row_tokens:
            self._select_imported_error_row(self.imported_error_row.value())

    def _store_imported_error_appearance(self):
        series = self.imported_error_series.currentIndex()
        fields = {"color": self.imported_error_color.text(), "width": self.imported_error_width.value(),
                  "caps": self.imported_error_caps.value()}
        self.imported_error_appearances[series] = {key: value for key, value in fields.items() if value}

    def _preview_imported_error_appearance(self):
        self._store_imported_error_appearance()
        self.preview()

    def _select_imported_error_row(self, row):
        changes = self.imported_error_changes[self.imported_error_series.currentIndex()]
        token = self.imported_error_row_tokens[row - 1]
        direction = changes.get(token, changes.get(row - 1, INHERIT_ERROR_DIRECTION))
        self.imported_error_point_direction.blockSignals(True)
        self.imported_error_point_direction.set(direction)
        self.imported_error_point_direction.blockSignals(False)

    def _set_imported_error_series_settings(self, _index):
        series = self.imported_error_series.currentIndex()
        self.imported_error_directions[series] = self.imported_error_direction.value()
        self.imported_error_measures[series] = self.imported_error_measure.value()
        self.preview()

    def _set_imported_error_point_direction(self, _index):
        row = self.imported_error_row.value()
        changes = self.imported_error_changes[self.imported_error_series.currentIndex()]
        token = self.imported_error_row_tokens[row - 1]
        direction = self.imported_error_point_direction.value()
        changes.pop(row - 1, None)
        if direction == INHERIT_ERROR_DIRECTION:
            changes.pop(token, None)
        else:
            changes[token] = direction
        self.preview()

    def _preview_imported_error_tab(self, index):
        if index == self.imported_error_tab_index:
            self.preview()

    def _preview_button_clicked(self):
        if self.imported_errors is not None and self.tabs.currentIndex() != self.imported_error_tab_index:
            self.tabs.setCurrentIndex(self.imported_error_tab_index)
        else:
            self.preview()

    def _imported_error_options(self):
        options = deepcopy(self.imported_errors["options"])
        for item, direction, measure, changes, appearance in zip(
                options[self.imported_errors["style_key"]]["series"],
                self.imported_error_directions, self.imported_error_measures,
                self.imported_error_changes, self.imported_error_appearances, strict=True):
            item["default"] = direction
            if "measure" in item or measure != "sd":
                item["measure"] = measure
            item["changes"] = [[row, side] for row, side in changes.items()]
            if appearance:
                if "color" in appearance and not is_color_like(appearance["color"]):
                    raise ValueError(qt("qt.imported_xy_error_color_invalid", series=item["label"]))
                item[ERROR_APPEARANCE] = appearance
            else:
                item.pop(ERROR_APPEARANCE, None)
        return options

    def _imported_error_result(self, options, style):
        result = analyse(SAVED_XY, self.imported_errors["frame"], options)
        apply_style(result.figure, style)
        return result

    def _appearance(self):
        page = self._tab(tr("graph.format.appearance"))
        form = QFormLayout(page)
        self.texts = {}
        for key, caption, value in (("title", "graph.field.title", self.axes.get_title()),
                                    ("xlabel", "graph.field.xlabel", self.axes.get_xlabel()),
                                    ("ylabel", "graph.field.ylabel", self.axes.get_ylabel())):
            self.texts[key] = QLineEdit(str(self.style.get(key, value)))
            self.texts[key].setAccessibleName(tr(caption))
            form.addRow(tr(caption), self.texts[key])
        self.choices = {}
        for key, caption, values, labels in (
                ("font_family", "graph.field.font_family", FONT_FAMILIES, {}),
                ("legend", "graph.field.legend_position", LEGEND_LOCATIONS, LEGEND_LABELS),
                ("frame", "graph.field.frame", ("open", "box"), FRAME_LABELS)):
            self.choices[key] = Choice((DEFAULT, *values), {**DEFAULT_LABELS, **labels}, self.style.get(key, DEFAULT))
            form.addRow(tr(caption), self.choices[key])
        grids = QHBoxLayout()
        self.grid = QCheckBox(tr("graph.field.major_grid"))
        self.grid.setChecked(bool(self.style.get("grid", any(
            line.get_visible() for line in self.axes.get_xgridlines() + self.axes.get_ygridlines()))))
        self.grid_minor = QCheckBox(tr("graph.field.minor_grid"))
        self.grid_minor.setChecked(bool(self.style.get("grid_minor", False)))
        grids.addWidget(self.grid)
        grids.addWidget(self.grid_minor)
        grids.addStretch(1)
        form.addRow("", grids)
        fonts = QGroupBox(tr("graph.field.font_sizes"))
        grid = QGridLayout(fonts)
        self.fonts = {}
        for column, (key, caption) in enumerate(FONT_FIELDS.items()):
            grid.addWidget(QLabel(tr(caption)), 0, column)
            field = self.fonts[key] = QLineEdit("" if key not in self.style else str(self.style[key]))
            field.setMaximumWidth(90)
            grid.addWidget(field, 1, column)
        hint = QLabel(tr("graph.field.font_hint"))
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        grid.addWidget(hint, 2, 0, 1, len(FONT_FIELDS))
        form.addRow(fonts)
        self.accent = None
        if "accent" in self.style:
            self.accent = QLineEdit(to_hex(self.style["accent"], keep_alpha=True))
            row = QHBoxLayout()
            row.addWidget(self.accent, 1)
            row.addWidget(_color_button(self.accent))
            form.addRow(tr("graph.field.accent"), row)
        self.legend_options = deepcopy(self.style.get(LEGEND_OPTIONS_KEY) or {})
        row = QHBoxLayout()
        button = QPushButton(tr("legend_editor.button"))
        button.clicked.connect(self.edit_legend)
        row.addWidget(button)
        self.legend_summary = QLabel()
        self.legend_summary.setObjectName("muted")
        row.addWidget(self.legend_summary, 1)
        form.addRow("", row)
        self._legend_summary()
        if describe_hierarchical_artists(self.axes.figure):
            button = QPushButton(tr("hierarchy.style.button"))
            button.clicked.connect(self.edit_hierarchical)
            form.addRow("", button)
        if describe_bubble_artists(self.axes.figure):
            button = QPushButton(tr("bubble.style.button"))
            button.clicked.connect(self.edit_bubble)
            form.addRow("", button)

    def _legend_summary(self):
        from .legend import legend_summary

        self.legend_summary.setText(legend_summary(self.legend_options))

    def edit_legend(self):
        from .legend import LegendEditor

        dialog = LegendEditor(self, self.axes.figure, self.legend_options)
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.result is not None:
            self.legend_options = dialog.result
            self._legend_summary()
            if self.grouped_labels is not None:
                self.grouped_labels.refresh()
                self._update_grouped_preview()

    def edit_hierarchical(self):
        from .hierarchical_style import HierarchicalStyleDialog

        dialog = HierarchicalStyleDialog(self, self.axes.figure, self.style.get("hierarchical"))
        if dialog.exec() == QDialog.DialogCode.Accepted:
            if dialog.result:
                self.style["hierarchical"] = dialog.result
            else:
                self.style.pop("hierarchical", None)

    def edit_bubble(self):
        from .bubble_style import BubbleStyleDialog

        figure = self.axes.figure
        confirmed = deepcopy(getattr(self.axes, "_tramastat_style", {}))
        dialog = BubbleStyleDialog(self, figure, self.style.get("bubble"), full_style=self.style)
        try:
            if dialog.exec() == QDialog.DialogCode.Accepted:
                if dialog.result:
                    self.style["bubble"] = dialog.result
                else:
                    self.style.pop("bubble", None)
        finally:
            dialog.deleteLater()
            apply_style(figure, confirmed)
            figure.canvas.draw_idle()

    def _axes(self):
        page = self._tab(tr("graph.format.axes"))
        layout = QVBoxLayout(page)
        blocks = QHBoxLayout()
        layout.addLayout(blocks)
        self.scales, self.axis_fields, self.numeric, self.scale_enabled = {}, {}, {}, {}
        for dimension in ("x", "y"):
            axis = getattr(self.axes, dimension + "axis")
            options = self.style.get("axis", {}).get(dimension, {})
            box = QGroupBox(tr("graph.axis.block", axis=dimension.upper()))
            form = QFormLayout(box)
            form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
            zero = dimension in zero_baseline_axes(self.axes)
            scale = Choice(("linear",) if zero else SCALES, SCALE_LABELS,
                           self.style.get(dimension + "scale", axis.get_scale()))
            scale.setObjectName(f"format{dimension.upper()}Scale")
            scale.setAccessibleName(f"{box.title()}: {tr('graph.axis.scale')}")
            self.scales[dimension] = scale
            numeric = self.numeric[dimension] = axis_has_numeric_ticks(self.axes, dimension)
            self.scale_enabled[dimension] = numeric and not (zero and scale.value() == "linear")
            form.addRow(tr("graph.axis.scale"), scale)
            fields = self.axis_fields[dimension] = {}
            for key, caption in AXIS_FIELDS.items():
                fields[key] = QLineEdit("" if key not in options else str(options[key]))
                fields[key].setAccessibleName(f"{box.title()}: {tr(caption)}")
                form.addRow(tr(caption), fields[key])
            if not numeric:
                note = QLabel(tr("graph.axis.categorical"))
                note.setObjectName("muted")
                note.setWordWrap(True)
                form.addRow(note)
            scale.currentIndexChanged.connect(lambda _=0: self._break_states())
            self._axis_states(dimension)
            blocks.addWidget(box)
        hint = QLabel(tr("graph.axis.hint"))
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.ellipse_scale_note = QLabel(qt("qt.ellipse_scale_note"))
        self.ellipse_scale_note.setObjectName("infoBanner")
        self.ellipse_scale_note.setWordWrap(True)
        layout.addWidget(self.ellipse_scale_note)
        for choice in self.scales.values():
            choice.currentIndexChanged.connect(self._ellipse_scale_state)
        self._ellipse_scale_state()
        self.right = self.right_box = None
        if self.xy is not None or self._grouped_right_supported:
            options = (self.xy or self.grouped).get("options") or {}
            twin = right_y_axes(self.axes)
            box = self.right_box = QGroupBox(tr("graph.axis.right"))
            form = QFormLayout(box)
            form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
            self.right = {
                "title": QLineEdit(options.get("Right title") or (twin.get_ylabel() if self.xy is not None and twin else "")),
                "scale": Choice(XY_SCALES, RIGHT_SCALE_LABELS, options.get("Right scale") or "Linear"),
            }
            if self.xy is None and twin is not None:
                self.right["title"].setPlaceholderText(twin.get_ylabel())
            captions = {"title": "graph.axis.right_title", "scale": "graph.axis.scale"}
            for key, field in RIGHT_NUMBER_FIELDS.items():
                if self.xy is not None and key in RIGHT_TICK_FIELDS:
                    continue
                value = options.get(field)
                self.right[key] = QLineEdit("" if value in (None, "") else str(value))
                captions[key] = AXIS_FIELDS[key]
            for key, caption in captions.items():
                control = self.right[key]
                control.setObjectName(f"formatRight{key.capitalize()}")
                control.setAccessibleName(f"{box.title()}: {tr(caption)}")
                form.addRow(tr(caption), control)
                if self.xy is None:
                    signal = control.currentIndexChanged if key == "scale" else control.editingFinished
                    signal.connect(self._update_grouped_preview)
            if self.xy is None:
                for key, field, default, caption in (
                    ("show_title", SHOW_RIGHT_TITLE, True, "graph.axis.right_show_title"),
                    ("unused_left", SHOW_UNUSED_LEFT_AXIS, False, "graph.axis.right_unused_left"),
                ):
                    control = QCheckBox(tr(caption))
                    control.setObjectName("formatRightShowTitle" if key == "show_title" else "formatRightUnusedLeft")
                    control.setChecked(options.get(field, default))
                    control.toggled.connect(self._update_grouped_preview)
                    self.right[key] = control
                    form.addRow(control)
                self.right["show_title"].toggled.connect(self.right["title"].setEnabled)
                self.right["title"].setEnabled(self.right["show_title"].isChecked())
                self.right["scale"].currentIndexChanged.connect(self._right_tick_states)
                self._right_tick_states()
            box.setEnabled(self.xy is not None or bool(self.grouped_right_names))
            layout.addWidget(box)
        self.breaks_summary = None
        self.breaks_button = None
        if getattr(self.axes, SUPPORT_ATTR, False):
            box = QGroupBox(tr("axis_breaks.title"))
            grid = QGridLayout(box)
            self.breaks_button = QPushButton(tr("axis_breaks.button"))
            self.breaks_button.clicked.connect(self.edit_breaks)
            grid.addWidget(self.breaks_button, 0, 0)
            self.breaks_summary = QLabel()
            grid.addWidget(self.breaks_summary, 0, 1)
            self.breaks_note = QLabel()
            self.breaks_note.setObjectName("muted")
            self.breaks_note.setWordWrap(True)
            grid.addWidget(self.breaks_note, 1, 0, 1, 2)
            grid.setColumnStretch(1, 1)
            layout.addWidget(box)
        self._linked_box(layout)
        self._insets_box(layout)
        self._break_states()
        layout.addStretch(1)

    def _linked_box(self, layout):
        box = QGroupBox(tr("linked_axes.title"))
        grid = QGridLayout(box)
        self.linked_button = QPushButton(tr("linked_axes.button"))
        self.linked_button.clicked.connect(self.edit_linked)
        grid.addWidget(self.linked_button, 0, 0)
        self.linked_summary = QLabel()
        grid.addWidget(self.linked_summary, 0, 1)
        self.linked_note = QLabel()
        self.linked_note.setObjectName("muted")
        self.linked_note.setWordWrap(True)
        grid.addWidget(self.linked_note, 1, 0, 1, 2)
        grid.setColumnStretch(1, 1)
        layout.addWidget(box)
        for choice in self.scales.values():
            choice.currentIndexChanged.connect(lambda _=0: self._linked_states())
        self._linked_states()

    def _ellipse_scale_state(self):
        self.ellipse_scale_note.setVisible(confidence_ellipses_hidden(self.axes, self._scale_values()))

    def _scale_values(self):
        return {dimension: choice.value() for dimension, choice in self.scales.items()}

    def _linked_conflicts(self):
        """The axes that cannot take a linked axis with the scales, breaks and series sides chosen in this dialog."""
        from .linked_axes import available_conflicts

        right = None
        if self.xy is not None:
            self._store_series()
            ids = [entry["id"] for entry in self.xy_entries]
            right = any(self.xy_side.get(sid) == "Right" for sid in ids)
        elif self._grouped_right_supported:
            right = bool(self.grouped_right_names)
        return available_conflicts(self.axes, scales=self._scale_values(), breaks=bool(self.axis_breaks),
                                   right=right)

    def _linked_states(self):
        from .linked_axes import conflict_note, linked_summary

        conflicts = self._linked_conflicts()
        self.linked_summary.setText(linked_summary(self.linked_axes))
        self.linked_note.setText(conflict_note(conflicts))
        self.linked_button.setEnabled(len(conflicts) < 2 or bool(self.linked_axes))

    def edit_linked(self):
        from .linked_axes import LinkedAxesDialog

        dialog = LinkedAxesDialog(self, self.axes, self.linked_axes, conflicts=self._linked_conflicts(),
                                  scales=self._scale_values())
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.result is not None:
            self.linked_axes = dialog.result
            self._linked_states()

    def _check_linked(self, style, figure=None):
        """Linked axes chosen here must show on the graph; saved ones that cannot show stay, with the note."""
        record, saved = style.get(LINKED_AXES) or {}, self.style.get(LINKED_AXES) or {}
        changed = [dimension for dimension, item in record.items() if item != saved.get(dimension)]
        if not changed:
            return
        if figure is not None:
            reasons = linked_axes_reasons(figure)
        else:
            reasons = {dimension: message for dimension, message in self._linked_conflicts().items()}
        for dimension in changed:
            if dimension in reasons:
                self.tabs.setCurrentWidget(self.axes_page)
                raise ValueError(reasons[dimension])

    def _grouped_break_blocker(self):
        if self.grouped is None:
            return None
        direction = (self.bar_direction.value() if getattr(self, "bar_direction", None) is not None
                     else self.grouped["options"].get(BAR_DIRECTION, VERTICAL_BARS))
        if direction == HORIZONTAL_BARS:
            return P_HORIZONTAL
        if self._grouped_stacked or not {STACK_PREVIOUS, STACK_BY_AXIS}.isdisjoint(self.grouped_placement_map.values()):
            return P_STACKED
        if self.grouped_right_names and self._grouped_right_supported:
            return P_BREAKS_RIGHT
        return None

    def _break_reason(self):
        axis = self.axis_breaks.get("axis")
        panel_blocker = axis_breaks_panel_problem(self.axes)
        if self.xy is not None and hasattr(self, "xy_side"):
            self._store_series()
            if any(self.xy_side.get(entry["id"]) == "Right" for entry in self.xy_entries):
                panel_blocker = P_BREAKS_RIGHT
        elif (grouped_blocker := self._grouped_break_blocker()) is not None:
            panel_blocker = grouped_blocker
        scales = self._scale_values()
        reason = panel_blocker or (axis_breaks_problem(self.axes, self.axis_breaks, scales=scales) if axis else None)
        if reason is None and axis:
            reason = axis_breaks_reason(self.axes.figure)
        return panel_blocker, reason

    def _break_states(self):
        """The limits and the scale of an axis with breaks come from its segments, so those fields rest."""
        panel_blocker, reason = self._break_reason()
        for dimension in self.scales:
            self._axis_states(dimension, panel_blocker=panel_blocker, reason=reason)
        if self.breaks_summary is not None:
            from .axis_breaks import breaks_summary, translate_breaks_error

            axis = self.axis_breaks.get("axis")
            self.breaks_summary.setText(breaks_summary(self.axis_breaks))
            self.breaks_button.setEnabled(not panel_blocker or bool(axis))
            if reason:
                message = translate_breaks_error(ValueError(reason))
                note = tr("axis_breaks.status.ignored", reason=message) if axis else message
                banner = "infoBanner"
            else:
                note = tr("axis_breaks.axis_note", axis=axis.upper()) if axis else ""
                banner = "muted"
            self.breaks_note.setText(note)
            self.breaks_note.setVisible(bool(note))
            if self.breaks_note.objectName() != banner:
                self.breaks_note.setObjectName(banner)
                self.breaks_note.style().unpolish(self.breaks_note)
                self.breaks_note.style().polish(self.breaks_note)
        self._insets_states()

    def _insets_box(self, layout):
        self.insets_summary = None
        self.insets_button = None
        self.insets_note = None
        if not getattr(self.axes, INSET_SUPPORT_ATTR, False) and not self.plot_insets:
            return
        box = QGroupBox(tr("plot_insets.title"))
        grid = QGridLayout(box)
        self.insets_button = QPushButton(tr("plot_insets.button"))
        self.insets_button.setAutoDefault(False)
        self.insets_button.clicked.connect(self.edit_insets)
        grid.addWidget(self.insets_button, 0, 0)
        self.insets_summary = QLabel()
        grid.addWidget(self.insets_summary, 0, 1)
        self.insets_note = QLabel()
        self.insets_note.setObjectName("muted")
        self.insets_note.setWordWrap(True)
        grid.addWidget(self.insets_note, 1, 0, 1, 2)
        grid.setColumnStretch(1, 1)
        layout.addWidget(box)
        for choice in self.scales.values():
            choice.currentIndexChanged.connect(lambda _=0: self._insets_states())
        self._insets_states()

    def _insets_reason(self):
        right = None
        if self.xy is not None and hasattr(self, "xy_side"):
            self._store_series()
            right = any(self.xy_side.get(entry["id"]) == "Right" for entry in self.xy_entries)
        elif self.grouped is not None and self._grouped_right_supported:
            right = bool(self.grouped_right_names)
        scales = self._scale_values()
        has_breaks = bool((self.axis_breaks or {}).get("axis"))
        reason = insets_problem(self.axes, self.plot_insets, scales=scales, breaks=has_breaks, right=right)
        if reason is None and self.plot_insets and not right and not has_breaks:
            reason = insets_reason(self.axes.figure)
        return reason

    def _insets_states(self):
        if self.insets_summary is None:
            return
        from .plot_insets import insets_summary, translate_insets_error

        reason = self._insets_reason()
        self.insets_summary.setText(insets_summary(self.plot_insets))
        self.insets_button.setEnabled(reason is None or bool(self.plot_insets))
        if reason:
            message = translate_insets_error(ValueError(reason))
            note = tr("plot_insets.status.suspended", reason=message) if self.plot_insets else message
            banner = "infoBanner"
        else:
            note = ""
            banner = "muted"
        self.insets_note.setText(note)
        self.insets_note.setVisible(bool(note))
        if self.insets_note.objectName() != banner:
            self.insets_note.setObjectName(banner)
            self.insets_note.style().unpolish(self.insets_note)
            self.insets_note.style().polish(self.insets_note)
        if hasattr(self, "xy_band_controls"):
            self._refresh_xy_band_state()

    def _preview_plot_insets(self, records, *, prior):
        figure = self.axes.figure
        canvas = getattr(figure, "canvas", None)
        if records is None:
            apply_style(figure, prior)
            if canvas is not None:
                canvas.draw_idle()
            return
        candidate = deepcopy(self.style)
        for dimension, scale in self._scale_values().items():
            candidate[dimension + "scale"] = scale
        if records:
            candidate[PLOT_INSETS] = deepcopy(records)
        else:
            candidate.pop(PLOT_INSETS, None)
        apply_style(figure, candidate)
        reason = insets_reason(figure) if records else None
        if reason:
            apply_style(figure, prior)
            if canvas is not None:
                canvas.draw_idle()
            raise ValueError(reason)
        self._insets_previewed = True
        if canvas is not None:
            canvas.draw_idle()

    def edit_insets(self):
        from .plot_insets import PlotInsetsDialog

        prior = deepcopy(self.style)
        if self.plot_insets:
            prior[PLOT_INSETS] = deepcopy(self.plot_insets)
        else:
            prior.pop(PLOT_INSETS, None)
        dialog = PlotInsetsDialog(
            self, self.axes, self.plot_insets,
            scales=self._scale_values(),
            preview=lambda records, prior=prior: self._preview_plot_insets(records, prior=prior))
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.result is not None:
            self.plot_insets = dialog.result
            self._insets_states()

    def _check_insets(self, style, figure=None):
        """Plot insets added or modified here must be valid on the confirmed graph."""
        if not style.get(PLOT_INSETS) or style.get(PLOT_INSETS) == self.style.get(PLOT_INSETS):
            return
        reason = self._insets_reason()
        if not reason and figure is not None:
            reason = insets_reason(figure)
        if reason:
            from .plot_insets import translate_insets_error

            self._focus(1, self.insets_button or self.axes_page)
            raise ValueError(translate_insets_error(ValueError(reason)))

    def _preview_axis_breaks(self, record, *, prior):
        figure = self.axes.figure
        canvas = getattr(figure, "canvas", None)
        if record is None:
            apply_style(figure, prior)
            if canvas is not None:
                canvas.draw_idle()
            return
        if record:
            scales = self._scale_values()
            problem = self._grouped_break_blocker() or axis_breaks_problem(self.axes, record, scales=scales)
            if not problem and self.xy is not None:
                self._store_series()
                if any(self.xy_side.get(entry["id"]) == "Right" for entry in self.xy_entries):
                    problem = P_BREAKS_RIGHT
            if problem:
                raise ValueError(problem)
        candidate = deepcopy(self.style)
        for dimension, scale in self._scale_values().items():
            candidate[dimension + "scale"] = scale
        if record:
            candidate[AXIS_BREAKS] = deepcopy(record)
        else:
            candidate.pop(AXIS_BREAKS, None)
        apply_style(figure, candidate)
        reason = axis_breaks_reason(figure) if record else None
        if reason:
            apply_style(figure, prior)
            if canvas is not None:
                canvas.draw_idle()
            raise ValueError(reason)
        self._breaks_previewed = True
        if canvas is not None:
            canvas.draw_idle()

    def edit_breaks(self):
        from .axis_breaks import AxisBreaksDialog

        prior = deepcopy(self.style)
        for dimension, scale in self._scale_values().items():
            prior[dimension + "scale"] = scale
        if self.axis_breaks:
            prior[AXIS_BREAKS] = deepcopy(self.axis_breaks)
        else:
            prior.pop(AXIS_BREAKS, None)
        dialog = AxisBreaksDialog(
            self, self.axes, self.axis_breaks,
            preview=lambda record, prior=prior: self._preview_axis_breaks(record, prior=prior))
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.result is not None:
            self.axis_breaks = dialog.result
            self._break_states()
            self._linked_states()
            self._insets_states()

    def _axis_states(self, dimension, *, panel_blocker=None, reason=None):
        mode = self.scales[dimension].value()
        has_breaks = self.axis_breaks.get("axis") == dimension
        scale_broken = has_breaks and mode == "linear" and not panel_blocker
        fields_broken = has_breaks and not reason
        self.scales[dimension].setEnabled(self.scale_enabled[dimension] and not scale_broken)
        for key, field in self.axis_fields[dimension].items():
            disabled = (not self.numeric[dimension] or (mode == "log" and key in {"step", "start"})
                        or (mode in PROBABILITY_SCALES and key not in {"min", "max"})
                        or (fields_broken and key in {"min", "max", "step", "start"}))
            field.setEnabled(not disabled)

    def _initial_xy_entries(self):
        options = self.xy["options"]
        sources = self.xy.get("sources")
        owner = self.xy.get("owner") or ""
        sheets = (sources or {}).get("sheets", {})
        owner_rec = sheets.get(owner)
        owner_uid = owner_rec["uid"] if owner_rec else None
        col_ids = owner_rec["col_ids"] if owner_rec else None
        entries = series_entries_from_options(options, owner_title=owner, owner_uid=owner_uid, col_ids=col_ids)
        return [dict(entry) for entry in entries]

    def _available_xy_sheets(self):
        sources = (self.xy or {}).get("sources") or {}
        if "sheets" in sources and sources["sheets"]:
            return sources["sheets"]
        frame = self.xy["frame"]
        name = self.xy.get("owner") or ""
        return {name: {"uid": None, "frame": frame, "col_ids": {}, "var_types": {}, "titles": {}}}

    def _xy_resolve_now(self):
        temp = {
            **self.xy["options"],
            SERIES_SOURCES: [dict(entry) for entry in self.xy_entries],
        }
        return resolve_xy_entries(self.xy["frame"], temp, sources=self.xy.get("sources"))

    def _build_xy_sources_group(self):
        box = self.xy_sources_group = QGroupBox(tr("graph.series.sources_group"))
        box.setObjectName("xySeriesSources")
        layout = QVBoxLayout(box)

        self.xy_warnings_banner = QLabel()
        self.xy_warnings_banner.setObjectName("infoBanner")
        self.xy_warnings_banner.setWordWrap(True)
        self.xy_warnings_banner.setVisible(False)
        layout.addWidget(self.xy_warnings_banner)

        table = self.xy_sources_table = QTableWidget(0, 6)
        table.setObjectName("xySourcesTable")
        table.setHorizontalHeaderLabels([
            tr("graph.series.col_order"),
            tr("graph.series.col_name"),
            tr("graph.series.col_sheet"),
            tr("graph.series.col_x"),
            tr("graph.series.col_y"),
            tr("graph.series.col_visible"),
        ])
        table.verticalHeader().setVisible(False)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setMinimumHeight(135)
        table.setMaximumHeight(195)
        header = table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        table.currentCellChanged.connect(self._on_xy_row_selected)
        table.cellChanged.connect(self._on_xy_cell_changed)
        layout.addWidget(table)

        bar = QHBoxLayout()
        self.xy_add_button = QPushButton(tr("graph.series.add"))
        self.xy_replace_button = QPushButton(tr("graph.series.replace"))
        self.xy_remove_button = QPushButton(tr("graph.series.remove"))
        self.xy_move_up_button = QPushButton(tr("graph.series.move_up"))
        self.xy_move_down_button = QPushButton(tr("graph.series.move_down"))
        for btn, slot in (
            (self.xy_add_button, self._on_xy_add),
            (self.xy_replace_button, self._on_xy_replace),
            (self.xy_remove_button, self._on_xy_remove),
            (self.xy_move_up_button, self._on_xy_move_up),
            (self.xy_move_down_button, self._on_xy_move_down),
        ):
            btn.setAutoDefault(False)
            btn.clicked.connect(slot)
            bar.addWidget(btn)
        layout.addLayout(bar)

        hint = QLabel(tr("graph.series.sources_hint"))
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        return box

    def _rebuild_xy_series_list(self, selected_row=None):
        resolved = self._xy_resolve_now()
        self.series_index = -1
        existing_by_key = {item.key: item for item in self.series if item.kind == "xy"}
        rebuilt = []
        for item in resolved:
            key = "xy:1:" + item.series_id
            prev = existing_by_key.get(key)
            rebuilt.append(GraphSeries(key, item.display_name, "xy", prev.artist if prev is not None else None))
        rebuilt.extend(item for item in self.series if item.kind != "xy")
        self.series = rebuilt
        self.selector.blockSignals(True)
        self.selector.clear()
        for item in self.series:
            self.selector.addItem(item.name if item.key.startswith(GROUPED_PREFIX) else series_name(item))
        self.selector.setEnabled(bool(self.series))
        if self.series:
            idx = 0 if selected_row is None else max(0, min(selected_row, len(self.series) - 1))
            self.selector.setCurrentIndex(idx)
        self.selector.blockSignals(False)
        self._sync_xy_sources_ui(resolved=resolved, selected_row=selected_row)
        self._select_series()

    def _sync_xy_sources_ui(self, *, resolved=None, selected_row=None):
        if self.xy_sources_table is None:
            return
        resolved = self._xy_resolve_now() if resolved is None else resolved
        table = self.xy_sources_table
        if selected_row is None:
            selected_row = table.currentRow()
        if selected_row < 0 and resolved:
            selected_row = 0
        self._xy_table_sync = True
        try:
            table.setRowCount(len(resolved))
            issues = []
            for row, item in enumerate(resolved):
                entry = self.xy_entries[row]
                status_suffix = ""
                if not item.ok:
                    tag = tr("graph.series.source_missing" if item.status in {"missing_sheet", "missing_column"}
                             else "graph.series.source_incompatible")
                    status_suffix = f" [{tag}]"
                    issues.append(translate_message(item.message, "xy.error."))
                order_item = QTableWidgetItem(str(row + 1))
                name_item = QTableWidgetItem(item.display_name + status_suffix)
                sheet_item = QTableWidgetItem(item.sheet_title)
                x_item = QTableWidgetItem(item.x_name)
                y_item = QTableWidgetItem(item.y_name)
                for cell in (order_item, name_item, sheet_item, x_item, y_item):
                    cell.setFlags(Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled)
                table.setItem(row, 0, order_item)
                table.setItem(row, 1, name_item)
                table.setItem(row, 2, sheet_item)
                table.setItem(row, 3, x_item)
                table.setItem(row, 4, y_item)

                sid = item.series_id
                draw = self.xy_style.get(sid, "Points")
                style_hidden = (draw in {STEP, BARS}
                                and self.series_values.get("xy:1:" + sid, {}).get("visible") is False)
                shown = entry.get("visible", True) and not style_hidden
                vis_item = QTableWidgetItem()
                vis_item.setFlags(Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled
                                  | Qt.ItemFlag.ItemIsUserCheckable)
                vis_item.setCheckState(Qt.CheckState.Checked if shown else Qt.CheckState.Unchecked)
                table.setItem(row, 5, vis_item)
            if 0 <= selected_row < len(resolved):
                table.selectRow(selected_row)
            if issues:
                self.xy_warnings_banner.setText(
                    tr("graph.series.warnings_banner", details=" ".join(issues))
                )
                self.xy_warnings_banner.setVisible(True)
            else:
                self.xy_warnings_banner.clear()
                self.xy_warnings_banner.setVisible(False)
        finally:
            self._xy_table_sync = False
        self._update_xy_button_states()

    def _update_xy_button_states(self):
        if self.xy_sources_table is None:
            return
        row = self.xy_sources_table.currentRow()
        count = len(self.xy_entries)
        valid = 0 <= row < count
        self.xy_replace_button.setEnabled(valid)
        self.xy_remove_button.setEnabled(valid and count > 1)
        self.xy_move_up_button.setEnabled(valid and row > 0)
        self.xy_move_down_button.setEnabled(valid and row < count - 1)

    def _on_xy_row_selected(self, row, *_):
        if self._xy_table_sync:
            return
        self._update_xy_button_states()
        if 0 <= row < self.selector.count() and self.selector.currentIndex() != row:
            self.selector.setCurrentIndex(row)

    def _on_xy_cell_changed(self, row, column):
        if self._xy_table_sync or column != 5 or not 0 <= row < len(self.xy_entries):
            return
        item = self.xy_sources_table.item(row, column)
        if item is None:
            return
        self.set_xy_series_visible(row, item.checkState() == Qt.CheckState.Checked)

    def add_xy_series_entry(self, sheet_title, x_name, y_name, *, sheet_id=None, x_id=None, y_id=None):
        """Append a series from any sheet cleanly, update UI controls, and refresh preview."""
        self._store_series()
        sheets = self._available_xy_sheets()
        record = sheets.get(sheet_title)
        if record is None:
            raise ValueError(tr("graph.series.bad_source"))
        col_ids = record.get("col_ids", {})
        sid = new_series_id([entry["id"] for entry in self.xy_entries])
        entry = {
            "id": sid,
            "sheet_id": sheet_id if sheet_id is not None else record.get("uid"),
            "sheet_name": sheet_title,
            "x_id": x_id if x_id is not None else col_ids.get(x_name),
            "x_name": x_name,
            "y_id": y_id if y_id is not None else col_ids.get(y_name),
            "y_name": y_name,
        }
        self.xy_entries.append(entry)
        self.xy_style.setdefault(sid, "Points")
        self.xy_side.setdefault(sid, "Left")
        all_ids = [item["id"] for item in self.xy_entries]
        self.xy_color = assign_colors(all_ids, self.xy_color)
        new_row = len(self.xy_entries) - 1
        self._rebuild_xy_series_list(selected_row=new_row)
        self._break_states()
        self._linked_states()
        self._update_xy_preview()
        return sid

    def replace_xy_series_entry(self, row, sheet_title, x_name, y_name, *, sheet_id=None, x_id=None, y_id=None):
        """Replace a series's sheet/X/Y source in place while preserving its identity, style, and position."""
        if not 0 <= row < len(self.xy_entries):
            raise IndexError("Series row out of range.")
        self._store_series()
        sheets = self._available_xy_sheets()
        record = sheets.get(sheet_title)
        if record is None:
            raise ValueError(tr("graph.series.bad_source"))
        col_ids = record.get("col_ids", {})
        current = dict(self.xy_entries[row])
        current.update({
            "sheet_id": sheet_id if sheet_id is not None else record.get("uid"),
            "sheet_name": sheet_title,
            "x_id": x_id if x_id is not None else col_ids.get(x_name),
            "x_name": x_name,
            "y_id": y_id if y_id is not None else col_ids.get(y_name),
            "y_name": y_name,
        })
        self.xy_entries[row] = current
        self._rebuild_xy_series_list(selected_row=row)
        self._break_states()
        self._linked_states()
        self._update_xy_preview()

    def remove_xy_series_entry(self, row):
        if len(self.xy_entries) <= 1:
            raise ValueError(tr("graph.series.need_one"))
        self._store_series()
        removed = self.xy_entries.pop(row)
        sid = removed["id"]
        self.xy_style.pop(sid, None)
        self.xy_side.pop(sid, None)
        self.xy_color.pop(sid, None)
        self.series_values.pop("xy:1:" + sid, None)
        next_row = min(row, len(self.xy_entries) - 1)
        self._rebuild_xy_series_list(selected_row=next_row)
        self._break_states()
        self._linked_states()
        self._update_xy_preview()

    def move_xy_series_entry(self, row, step):
        target = row + step
        if not (0 <= row < len(self.xy_entries) and 0 <= target < len(self.xy_entries)):
            return
        self._store_series()
        self.xy_entries[row], self.xy_entries[target] = self.xy_entries[target], self.xy_entries[row]
        self._rebuild_xy_series_list(selected_row=target)
        self._update_xy_preview()

    def set_xy_series_visible(self, row, visible):
        if not 0 <= row < len(self.xy_entries):
            return
        self._store_series()
        entry = self.xy_entries[row]
        sid = entry["id"]
        if visible:
            entry.pop("visible", None)
        else:
            entry["visible"] = False
        draw = self.xy_style.get(sid, "Points")
        key = "xy:1:" + sid
        if draw in {STEP, BARS}:
            if visible:
                if key in self.series_values:
                    self.series_values[key].pop("visible", None)
                    if not self.series_values[key]:
                        self.series_values.pop(key)
            else:
                self.series_values.setdefault(key, {})["visible"] = False
        if self.series_index == row and "visible" in self.series_fields:
            box = self.series_fields["visible"]
            box.blockSignals(True)
            box.setChecked(visible)
            box.blockSignals(False)
        self._sync_xy_sources_ui(selected_row=row)
        self._update_xy_preview()

    def _on_xy_add(self):
        sheets = self._available_xy_sheets()
        initial = None
        if 0 <= self.xy_sources_table.currentRow() < len(self.xy_entries):
            initial = self.xy_entries[self.xy_sources_table.currentRow()]
        dialog = _SeriesSourceDialog(self, sheets, title=tr("graph.series.add_title"), initial=initial)
        try:
            if dialog.exec() == QDialog.DialogCode.Accepted and dialog.result is not None:
                res = dialog.result
                self.add_xy_series_entry(res["sheet_name"], res["x_name"], res["y_name"],
                                         sheet_id=res["sheet_id"], x_id=res["x_id"], y_id=res["y_id"])
        finally:
            dialog.deleteLater()

    def _on_xy_replace(self):
        row = self.xy_sources_table.currentRow()
        if not 0 <= row < len(self.xy_entries):
            return
        sheets = self._available_xy_sheets()
        dialog = _SeriesSourceDialog(self, sheets, title=tr("graph.series.replace_title"),
                                     initial=self.xy_entries[row])
        try:
            if dialog.exec() == QDialog.DialogCode.Accepted and dialog.result is not None:
                res = dialog.result
                self.replace_xy_series_entry(row, res["sheet_name"], res["x_name"], res["y_name"],
                                             sheet_id=res["sheet_id"], x_id=res["x_id"], y_id=res["y_id"])
        finally:
            dialog.deleteLater()

    def _on_xy_remove(self):
        row = self.xy_sources_table.currentRow()
        if 0 <= row < len(self.xy_entries):
            try:
                self.remove_xy_series_entry(row)
            except ValueError as error:
                self.show_error(error)

    def _on_xy_move_up(self):
        self.move_xy_series_entry(self.xy_sources_table.currentRow(), -1)

    def _on_xy_move_down(self):
        self.move_xy_series_entry(self.xy_sources_table.currentRow(), 1)

    def _series(self):
        title = tr("graph.format.series")
        self.series_scroll = None
        can_style_bars = any(BAR_APPEARANCE in series.fields for series in self.series)
        if self.grouped is not None or self.xy is not None or can_style_bars:
            page = QWidget()
            self.tabs.addTab(page, title)
            columns = QHBoxLayout(page)
            self.series_scroll = QScrollArea()
            self.series_scroll.setFrameShape(QFrame.Shape.NoFrame)
            self.series_scroll.setWidgetResizable(True)
            left_host = QWidget()
            left_box = QVBoxLayout(left_host)
            left_box.setContentsMargins(0, 0, 0, 0)
            if self.xy is not None:
                left_box.addWidget(self._build_xy_sources_group())
            form = QFormLayout()
            left_box.addLayout(form)
            left_box.addStretch(1)
            self.series_scroll.setWidget(left_host)
            columns.addWidget(self.series_scroll, 1)
        else:
            columns = None
            form = QFormLayout(self._tab(title))
        self.series_form = form
        if self.grouped is not None:
            from .grouped_format_scope import ScopeSelector
            self.selector = ScopeSelector()
        else:
            self.selector = QComboBox()
        self.selector.addItems([
            series.name if series.key.startswith(GROUPED_PREFIX) else series_name(series) for series in self.series
        ])
        self.selector.setEnabled(bool(self.series))
        form.addRow(tr("graph.series.element"), self.selector)
        self.series_fields = {}
        self.series_rows = {}
        for key, caption in SERIES_LABELS.items():
            if key in INTERVAL_STYLE_FIELDS and not self._grouped_present:
                continue
            if key == "line_style":
                field = Choice((DEFAULT, *LINE_STYLES), {**DEFAULT_LABELS, **LINE_LABELS})
            elif key == "marker":
                field = Choice((DEFAULT, *MARKERS), {**DEFAULT_LABELS, **MARKER_LABELS})
            else:
                field = QLineEdit()
            self.series_fields[key] = field
            if key in INTERVAL_STYLE_FIELDS:
                field.setAccessibleName(tr(caption))
                field.setToolTip(tr("grouped.interval." + key.removeprefix("interval_") + "_hint"))
                field.editingFinished.connect(self._update_grouped_preview)
            if key in SERIES_COLOR_FIELDS:
                row = QHBoxLayout()
                row.addWidget(field, 1)
                button = _color_button(field)
                field.button = button
                row.addWidget(button)
                form.addRow(tr(caption), row)
                self.series_rows[key] = row
            else:
                form.addRow(tr(caption), field)
                self.series_rows[key] = field
        if self._grouped_present:
            from .grouped_interval_caps import IntervalCapChoice
            cap_choice = IntervalCapChoice(self.series_fields["interval_caps"], self._update_grouped_preview,
                                           self._store_cap_style)
            self.series_fields["interval_dashed"] = self.series_rows["interval_dashed"] = cap_choice
            form.addRow(cap_choice.accessibleName(), cap_choice)
        self.draw = self.side = self.bar_width = None
        self.grouped_draw = self.grouped_place = self.grouped_note = self.preview_canvas = None
        self.grouped_interval = self.grouped_summary = None
        self.grouped_side = None
        self.grouped_row_labels = self.grouped_row_label_color = self.grouped_row_label_limit = None
        self.grouped_row_label_color_row = self.grouped_row_label_note = None
        if self.xy is not None or self._grouped_present or any("visible" in series.fields for series in self.series):
            visible_box = QCheckBox(tr("graph.series.visible"))
            visible_box.setObjectName("seriesVisible")
            self.series_fields["visible"] = visible_box
            form.addRow(visible_box)
        if self.xy is not None:
            self.draw = Choice(DRAW_STYLES, DRAW_LABELS)
            self.side = Choice(SIDES, SIDE_LABELS)
            self.draw.currentIndexChanged.connect(self._on_xy_control_changed)
            self.side.currentIndexChanged.connect(self._on_xy_side_changed)
            form.addRow(tr("graph.series.draw_style"), self.draw)
            form.addRow(tr("graph.series.side"), self.side)
            saved_width = self.xy["options"].get(BAR_WIDTH)
            text = "" if saved_width in (None, "") else str(saved_width)
            if active_language() == "it":
                text = text.replace(".", ",")
            self.bar_width = QLineEdit(text)
            self.bar_width.setPlaceholderText(tr("graph.series.bar_width_hint"))
            self.bar_width.editingFinished.connect(self._update_xy_preview)
            form.addRow(tr("graph.series.bar_width"), self.bar_width)
        if self._grouped_present:
            self.grouped_draw = Choice(SERIES_DRAW_STYLES, GROUPED_DRAW_LABELS)
            self.grouped_draw.setObjectName("groupedSeriesDrawing")
            self.grouped_draw.currentIndexChanged.connect(self._on_grouped_draw_changed)
            form.insertRow(1, tr("grouped.series.drawing"), self.grouped_draw)
            row = 2
            if self.grouped is not None:
                modes = [mode for mode in RELATIVE_PLACEMENTS
                         if self._grouped_global_style == GROUPED_BARS or mode not in BAR_BLOCK_PLACEMENTS]
                self.grouped_place = Choice((AS_GRAPH, *modes), GROUPED_PLACEMENT_LABELS)
                self.grouped_place.setObjectName("groupedSeriesPlacement")
                self.grouped_place.setAccessibleName(tr("grouped.series.placement"))
                self.grouped_place.currentIndexChanged.connect(self._change_grouped_placement)
                form.insertRow(row, tr("grouped.series.placement"), self.grouped_place)
                row += 1
                if self._grouped_editable and self._grouped_raw:
                    self.grouped_summary = Choice((AS_GRAPH, *GROUPED_SUMMARIES), GROUPED_SUMMARY_LABELS)
                    self.grouped_summary.setObjectName("groupedSeriesSummary")
                    caption = tr("grouped.summary.label")
                    self.grouped_summary.setAccessibleName(caption)
                    self.grouped_summary.setToolTip(tr("grouped.summary.hint"))
                    self.grouped_summary.currentIndexChanged.connect(self._change_grouped_summary)
                    form.insertRow(row, caption, self.grouped_summary)
                    row += 1
                self.grouped_interval = Choice((AS_GRAPH, *INTERVAL_DIRECTIONS), GROUPED_INTERVAL_LABELS)
                self.grouped_interval.setObjectName("groupedSeriesIntervalDirection")
                caption = tr("grouped.series.interval_direction")
                self.grouped_interval.setAccessibleName(caption)
                self.grouped_interval.currentIndexChanged.connect(self._change_grouped_interval)
                form.insertRow(row, caption, self.grouped_interval)
                row += 1
                QWidget.setTabOrder(self.selector, self.grouped_draw)
                QWidget.setTabOrder(self.grouped_draw, self.grouped_place)
                if self.grouped_summary is not None:
                    QWidget.setTabOrder(self.grouped_place, self.grouped_summary)
                    QWidget.setTabOrder(self.grouped_summary, self.grouped_interval)
                else:
                    QWidget.setTabOrder(self.grouped_place, self.grouped_interval)
                QWidget.setTabOrder(self.grouped_interval, self.series_fields["label"])
            if self._grouped_right_supported:
                self.grouped_side = Choice(SERIES_SIDES, SIDE_LABELS)
                self.grouped_side.setObjectName("groupedSeriesValueAxis")
                caption = tr("grouped.series.axis")
                self.grouped_side.setAccessibleName(caption)
                self.grouped_side.setToolTip(tr("grouped.series.axis_hint"))
                self.grouped_side.currentIndexChanged.connect(self._change_grouped_side)
                form.insertRow(row, caption, self.grouped_side)
                row += 1
                QWidget.setTabOrder(self.grouped_interval, self.grouped_side)
                QWidget.setTabOrder(self.grouped_side, self.series_fields["label"])
            self.grouped_note = QLabel()
            self.grouped_note.setObjectName("infoBanner")
            self.grouped_note.setWordWrap(True)
            self.grouped_note.setVisible(False)
            form.insertRow(row, self.grouped_note)
            self.grouped_row_labels = QCheckBox(tr("grouped.labels.row_title"))
            self.grouped_row_labels.setObjectName("groupedRowTitleLabels")
            self.grouped_row_labels.toggled.connect(self._on_grouped_row_labels_changed)
            form.addRow(self.grouped_row_labels)
            self.grouped_row_label_color = QLineEdit()
            self.grouped_row_label_color.setObjectName("groupedRowLabelColor")
            self.grouped_row_label_color.setPlaceholderText(tr("grouped.labels.color_auto"))
            self.grouped_row_label_color.editingFinished.connect(self._on_grouped_row_labels_changed)
            color_row = QHBoxLayout()
            color_row.setContentsMargins(0, 0, 0, 0)
            color_row.addWidget(self.grouped_row_label_color, 1)
            color_btn = _color_button(self.grouped_row_label_color)
            color_btn.setAutoDefault(False)
            color_btn.clicked.connect(self._on_grouped_row_labels_changed)
            self.grouped_row_label_color.button = color_btn
            color_row.addWidget(color_btn)
            self.grouped_row_label_color_row = color_row
            form.addRow(tr("grouped.labels.color"), color_row)
            self.grouped_row_label_limit = QLineEdit()
            self.grouped_row_label_limit.setObjectName("groupedRowLabelLimit")
            self.grouped_row_label_limit.setPlaceholderText(str(DEFAULT_LIMIT))
            self.grouped_row_label_limit.setAccessibleName(tr("grouped.labels.limit"))
            self.grouped_row_label_limit.editingFinished.connect(self._on_grouped_row_labels_changed)
            form.addRow(tr("grouped.labels.limit"), self.grouped_row_label_limit)
            self.grouped_row_label_note = QLabel()
            self.grouped_row_label_note.setObjectName("infoBanner")
            self.grouped_row_label_note.setWordWrap(True)
            self.grouped_row_label_note.setVisible(False)
            form.addRow(self.grouped_row_label_note)
        self.series_hint = QLabel(tr("graph.series.hint" if self.series else "graph.series.none"))
        self.series_hint.setObjectName("muted")
        self.series_hint.setWordWrap(True)
        form.addRow(self.series_hint)
        self.series_bar_fields = self.series_bar_group = None
        if can_style_bars:
            from .grouped_bar_editor import BarAppearanceFields

            self.series_bar_group = QGroupBox(tr("grouped_bar.appearance"))
            self.series_bar_group.setObjectName("barSeriesAppearance")
            appearance = QVBoxLayout(self.series_bar_group)
            self.series_bar_fields = BarAppearanceFields()
            appearance.addWidget(self.series_bar_fields)
            form.addRow(self.series_bar_group)
        self.xy_band_controls = None
        has_xy_bands = (
            not self._grouped_present
            and (any(has_y_intervals(s) for s in self.series)
                 or any(isinstance(opts, dict) and INTERVAL_STYLE in opts for opts in self.series_values.values()))
        )
        if has_xy_bands:
            self.xy_band_controls = XYBandControls(self._on_xy_band_changed)
            form.addRow(self.xy_band_controls)
            if "color" in self.series_fields:
                self.series_fields["color"].textChanged.connect(lambda _=None: self._refresh_xy_band_state())
            for scale_box in self.scales.values():
                scale_box.currentIndexChanged.connect(lambda _=0: self._refresh_xy_band_state())
        if self.grouped is not None or self.xy is not None:
            self.preview_group = QGroupBox(tr("graph.format.preview"))
            self.series_columns = columns
            preview_layout = QVBoxLayout(self.preview_group)
            self.preview_canvas = FigureCanvasQTAgg(Figure(figsize=(4.4, 3.0), dpi=76))
            self.preview_canvas.setObjectName("xyPreviewCanvas" if self.xy is not None else "groupedPreviewCanvas")
            self.preview_canvas.setMinimumSize(300, 220)
            preview_layout.addWidget(self.preview_canvas, 1)
            columns.addWidget(self.preview_group, 1)
        if self.xy is not None:
            self._rebuild_xy_series_list(selected_row=0 if self.xy_entries else None)
        self.selector.currentIndexChanged.connect(self._select_series)
        self._select_series()
        self._break_states()

    def _bar_arrangement(self, options):
        page = self._tab(tr("grouped.spacing.tab"))
        self.spacing_tab = self.tabs.count() - 1
        columns = QHBoxLayout(page)
        panel = QVBoxLayout()
        columns.addLayout(panel)
        direction = QFormLayout()
        panel.addLayout(direction)
        self.bar_direction = Choice(
            BAR_DIRECTIONS, {VERTICAL_BARS: "grouped.bars.vertical", HORIZONTAL_BARS: "grouped.bars.horizontal"},
            options.get(BAR_DIRECTION, VERTICAL_BARS),
        )
        caption = tr("grouped.bars.direction")
        self.bar_direction.setAccessibleName(caption)
        self.bar_direction.setToolTip(tr("grouped.bars.direction_hint"))
        self.bar_direction.currentIndexChanged.connect(self._on_bar_direction_changed)
        direction.addRow(caption, self.bar_direction)
        baseline = options.get(BAR_BASELINE)
        text = str(baseline) if baseline else ""
        if active_language() == "it":
            text = text.replace(".", ",")
        self.bar_baseline = QLineEdit(text)
        baseline_label = tr("grouped.bars.baseline")
        self.bar_baseline.setAccessibleName(baseline_label)
        self.bar_baseline.setPlaceholderText(tr("grouped.bars.baseline_default"))
        self.bar_baseline.setEnabled(not self._grouped_stacked)
        self.bar_baseline.setToolTip(tr(
            "grouped.bars.baseline_graph" if self._grouped_stacked else "grouped.bars.baseline_hint"
        ))
        self.bar_baseline.editingFinished.connect(self._update_grouped_preview)
        direction.addRow(baseline_label, self.bar_baseline)
        values = options.get(GROUPED_BAR_SPACING)
        settings = QGroupBox(tr("grouped.spacing.custom"))
        settings.setObjectName("groupedBarSpacing")
        settings.setCheckable(True)
        settings.setChecked(values is not None)
        self.spacing_enabled = settings
        panel.addWidget(settings)
        panel.addStretch(1)
        form = QFormLayout(settings)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        hint = QLabel(tr("grouped.spacing.hint"))
        hint.setWordWrap(True)
        form.addRow(hint)
        redraw = QTimer(self)
        redraw.setInterval(120)
        redraw.setSingleShot(True)
        redraw.timeout.connect(self._update_grouped_preview)
        for key, default in BAR_SPACING_DEFAULTS.items():
            caption = tr(f"grouped.spacing.{key}")
            field = self.spacing_controls[key] = QDoubleSpinBox()
            field.setAccessibleName(caption)
            field.setLocale(QLocale(active_language()))
            field.setDecimals(2)
            field.setRange(0., BAR_SPACING_MAXIMUMS[key])
            field.setSuffix(" %")
            field.setKeyboardTracking(False)
            field.setValue(default if values is None else values[key])
            field.valueChanged.connect(lambda _: redraw.start())
            form.addRow(caption, field)
        settings.toggled.connect(self._update_grouped_preview)

        self.spacing_columns = columns

    def _effective_grouped_draw(self, series):
        if series is None or not series.key.startswith(GROUPED_PREFIX):
            return self._grouped_global_style
        if self.grouped_draw is not None and 0 <= self.series_index < len(self.series) and self.series[self.series_index] is series:
            chosen = self.grouped_draw.value() or AS_GRAPH
        else:
            chosen = self.grouped_style_map.get(series.name, AS_GRAPH)
        return self._grouped_global_style if chosen == AS_GRAPH else chosen

    def _grouped_targets(self):
        return [self.series[i] for i in self.scope_indexes or (self.series_index,)
                if 0 <= i < len(self.series) and self.series[i].key.startswith(GROUPED_PREFIX)]

    def _set_grouped_option(self, mapping, value, targets):
        for target in targets:
            if value == AS_GRAPH:
                mapping.pop(target.name, None)
            else:
                mapping[target.name] = value

    def _on_grouped_draw_changed(self, *_):
        if not 0 <= self.series_index < len(self.series):
            return
        series = self.series[self.series_index]
        if self._grouped_editable and series.key.startswith(GROUPED_PREFIX):
            chosen = self.grouped_draw.value() or AS_GRAPH
            self._set_grouped_option(self.grouped_style_map, chosen, self._grouped_targets())
            marker_field = self.series_fields.get("marker")
            if marker_field is not None:
                eff = self._effective_grouped_draw(series)
                markers = [label for label, code in MARKERS.items()
                           if code != "none" or eff == GROUPED_LINE_SYMBOLS]
                current_marker = marker_field.value()
                marker_field.set_values((DEFAULT, *markers), {**DEFAULT_LABELS, **MARKER_LABELS})
                marker_field.set(current_marker if current_marker in (DEFAULT, *markers) else DEFAULT)
        self._series_states()
        self._update_grouped_preview()

    def _on_bar_direction_changed(self, *_):
        if hasattr(self, "breaks_summary"):
            self._break_states()
        if hasattr(self, "linked_summary"):
            self._linked_states()
        self._update_grouped_preview()

    def _change_grouped_placement(self):
        if not self.grouped_place.isEnabled() or self.series_index <= 0:
            return
        targets = [s for s in self._grouped_targets() if s is not self.series[0]]
        self._set_grouped_option(self.grouped_placement_map, self.grouped_place.value(), targets)
        self._series_states()
        if hasattr(self, "breaks_summary"):
            self._break_states()
        self._update_grouped_preview()

    def _change_grouped_interval(self):
        if not self.grouped_interval.isEnabled() or self.series_index < 0:
            return
        targets = [s for s in self._grouped_targets() if self._grouped_series_has_interval(s.name)]
        self._set_grouped_option(self.grouped_interval_map, self.grouped_interval.value(), targets)
        self._update_grouped_preview()

    def _grouped_series_has_interval(self, series_name):
        chosen = self.grouped_summary_map.get(series_name)
        return GROUPED_SUMMARIES[chosen][1] != "None" if chosen else self._grouped_has_intervals

    def _set_grouped_interval_state(self, series_name):
        has_interval = self._grouped_series_has_interval(series_name)
        can_edit = self._grouped_editable and series_name is not None
        self.grouped_interval.setEnabled(can_edit and has_interval)
        hint = "grouped.series.interval_inactive"
        if has_interval:
            hint = "grouped.series.interval_hint"
        elif series_name in self.grouped_summary_map:
            hint = "grouped.summary.choose_interval"
        self.grouped_interval.setToolTip(tr(hint))

    def _change_grouped_summary(self):
        if not self.grouped_summary.isEnabled() or self.series_index < 0:
            return
        targets = self._grouped_targets()
        self._set_grouped_option(self.grouped_summary_map, self.grouped_summary.value(), targets)
        self._set_grouped_interval_state(self.series[self.series_index].name)
        self._series_states()
        self._update_grouped_preview()

    def _change_grouped_side(self):
        if not self.grouped_side.isEnabled() or self.series_index < 0:
            return
        names = {series.name for series in self._grouped_targets()}
        if self.grouped_side.value() == RIGHT_SIDE:
            self.grouped_right_names.update(names)
        else:
            self.grouped_right_names.difference_update(names)
        self.right_box.setEnabled(bool(self.grouped_right_names))
        if hasattr(self, "breaks_summary"):
            self._break_states()
        if hasattr(self, "linked_summary"):
            self._linked_states()
        self._update_grouped_preview()

    def _on_xy_control_changed(self, *_):
        if 0 <= self.series_index < len(self.series):
            series = self.series[self.series_index]
            if self.draw is not None and series.kind == "xy":
                self.xy_style[_xy_series_id(series)] = self.draw.value() or "Points"
        self._series_states()
        self._update_xy_preview()

    def _on_xy_side_changed(self, *_):
        if 0 <= self.series_index < len(self.series):
            series = self.series[self.series_index]
            if self.side is not None and series.kind == "xy":
                self.xy_side[_xy_series_id(series)] = self.side.value() or "Left"
        self._break_states()
        self._linked_states()
        self._refresh_xy_band_state()
        self._update_xy_preview()

    def _on_xy_band_changed(self, *_):
        self._store_series()
        self._refresh_xy_band_state()
        if self.xy is not None:
            self._update_xy_preview()

    def _refresh_xy_band_state(self):
        if self.xy_band_controls is None:
            return
        series = self.series[self.series_index] if 0 <= self.series_index < len(self.series) else None
        draw = self.draw.value() if (self.draw is not None and series and series.kind == "xy") else None
        side = self.side.value() if (self.side is not None and series and series.kind == "xy") else None
        scales = {dim: box.value() for dim, box in self.scales.items()}
        draft_style = {}
        if self.axis_breaks:
            draft_style[AXIS_BREAKS] = self.axis_breaks
        if self.plot_insets:
            draft_style[PLOT_INSETS] = self.plot_insets
        color_text = self.series_fields["color"].text().strip() if "color" in self.series_fields else ""
        opts = {"color": color_text} if color_text else {}
        self.xy_band_controls.refresh_state(
            self.axes,
            series,
            draft_style,
            scales=scales,
            draw_style=draw,
            side=side,
            default_color=series_default_color(series, opts) if series is not None else None,
        )

    def _has_bars(self):
        styles = dict(self.xy_style)
        if self.draw is not None and 0 <= self.series_index < len(self.series):
            series = self.series[self.series_index]
            if series.kind == "xy":
                styles[_xy_series_id(series)] = self.draw.value()
        return any(styles.get(entry["id"]) == BARS for entry in self.xy_entries)

    def set_series_scope(self, indexes):
        self._store_series()
        indexes = tuple(indexes)
        self.scope_indexes = ()
        if indexes:
            self.selector.setCurrentIndex(indexes[0])
            # Normalize loaded controls before comparing subsequent edits.
            self._store_series()
        self.scope_indexes = indexes if len(indexes) > 1 else ()
        self.selector.show_scope(len(self.scope_indexes))

    def _cap_lengths(self, series):
        presets = self.grouped_cap_presets
        pair = presets.get(series.name) if series and isinstance(presets, dict) else None
        if (isinstance(pair, (list, tuple)) and len(pair) == 2
                and all(type(value) in (float, int) for value in pair) and 0 < pair[0] < pair[1] <= 72):
            return (0, *pair)
        return DEFAULT_CAP_LENGTHS

    def _store_cap_style(self, keep_length):
        fields = {"interval_dashed"} if keep_length else {"interval_dashed", "interval_caps"}
        self._store_series(forced=fields)

    def _active_fields(self, series, draw):
        active = active_series_fields(self.axes, series, draw) if series else set()
        if series and series.key.startswith(GROUPED_PREFIX) and self._grouped_editable:
            if self._grouped_series_has_interval(series.name):
                active |= INTERVAL_STYLE_FIELDS
            else:
                active -= INTERVAL_STYLE_FIELDS
        return active

    def _share_series_edits(self, before, after, forced):
        changed = {key for key in before.keys() | after.keys() if before.get(key) != after.get(key)}
        changed.update(forced)
        old_bar = before.get(BAR_APPEARANCE, {})
        new_bar = after.get(BAR_APPEARANCE, {})
        bar_keys = {key for key in old_bar.keys() | new_bar.keys() if old_bar.get(key) != new_bar.get(key)}
        if not changed:
            return
        for index in self.scope_indexes:
            if index == self.series_index:
                continue
            peer = self.series[index]
            active = self._active_fields(peer, self._effective_grouped_draw(peer))
            values = dict(self.series_values.get(peer.key, {}))
            for key in changed & active:
                if key == BAR_APPEARANCE:
                    bar = dict(values.get(key, {}))
                    for part in bar_keys:
                        if part in new_bar:
                            bar[part] = new_bar[part]
                        else:
                            bar.pop(part, None)
                    if bar:
                        values[key] = bar
                    else:
                        values.pop(key, None)
                elif key == "interval_caps" and key in forced:
                    preset = self.series_fields["interval_dashed"].currentIndex() % 3
                    values[key] = str(self._cap_lengths(peer)[preset])
                elif key in after:
                    values[key] = after[key]
                else:
                    values.pop(key, None)
            if values:
                self.series_values[peer.key] = values
            else:
                self.series_values.pop(peer.key, None)

    def _store_series(self, *, forced=()):
        if not 0 <= self.series_index < len(self.series):
            return
        series = self.series[self.series_index]
        options = dict(self.series_values.get(series.key, {}))
        for key in series.fields:
            field = self.series_fields.get(key)
            if field is None:
                continue
            options.pop(key, None)
            if key in {"visible", "interval_visible", "legend_entry_visible"}:
                if not field.isChecked():
                    options[key] = False
            elif key == "interval_dashed":
                if field.dashed:
                    options[key] = True
            elif isinstance(field, Choice):
                value = field.value()
                if value != DEFAULT:
                    options[key] = MARKERS[value] if key == "marker" else value
            else:
                value = field.text().strip()
                if value:
                    options[key] = value
        if self.series_bar_fields is not None and BAR_APPEARANCE in series.fields:
            bar_draft = self.series_bar_fields.draft()
            if bar_draft:
                options[BAR_APPEARANCE] = bar_draft
            else:
                options.pop(BAR_APPEARANCE, None)
        if self.xy_band_controls is not None and not series.key.startswith(GROUPED_PREFIX):
            options = self.xy_band_controls.apply_to(options)
        if self.scope_indexes:
            self._share_series_edits(self.series_values.get(series.key, {}), options, forced)
        if options:
            self.series_values[series.key] = options
        else:
            self.series_values.pop(series.key, None)
        if self.draw is not None and series.kind == "xy":
            sid = _xy_series_id(series)
            self.xy_style[sid] = self.draw.value() or "Points"
            self.xy_side[sid] = self.side.value() or "Left"
        if self.grouped_draw is not None and self._grouped_editable and series.key.startswith(GROUPED_PREFIX):
            chosen = self.grouped_draw.value() or AS_GRAPH
            if chosen == AS_GRAPH:
                self.grouped_style_map.pop(series.name, None)
            else:
                self.grouped_style_map[series.name] = chosen
        if self.grouped_row_labels is not None and series.key.startswith(GROUPED_PREFIX):
            prev = self.grouped_label_drafts.get(series.key, {})
            enabled = self.grouped_row_labels.isChecked()
            color = self.grouped_row_label_color.text().strip()
            limit = self.grouped_row_label_limit.text().strip()
            if self.scope_indexes:
                edits = {"enabled": enabled, "color": color, "limit": limit}
                defaults = {"enabled": False, "color": "", "limit": ""}
                delta = {key: value for key, value in edits.items() if prev.get(key, defaults[key]) != value}
                if delta:
                    for peer in self._grouped_targets():
                        if peer is not series and not self._grouped_series_label_issue(peer):
                            self.grouped_label_drafts.setdefault(peer.key, {}).update(delta)
            if enabled or color or limit or "base" in prev:
                self.grouped_label_drafts[series.key] = {
                    "enabled": enabled,
                    "color": color,
                    "limit": limit,
                    **({"base": prev["base"]} if "base" in prev else {}),
                }
            else:
                self.grouped_label_drafts.pop(series.key, None)

    def _grouped_series_label_issue(self, series):
        if not self._grouped_present:
            return "unavailable_style"
        if self._grouped_global_style not in GROUPED_ROW_LABEL_STYLES:
            return "unavailable_style"
        if series is None or not series.key.startswith(GROUPED_PREFIX):
            return "no_series"
        eff = self._grouped_global_style if self._grouped_stacked else self._effective_grouped_draw(series)
        if eff not in GROUPED_ROW_LABEL_STYLES:
            return "unavailable_style"
        preview_axes = (self.preview_canvas.figure.axes[0]
                        if self.preview_canvas is not None and self.preview_canvas.figure.axes else None)
        label_data = getattr(preview_axes, "_tramastat_grouped_label_data", None) or getattr(
            self.axes, "_tramastat_grouped_label_data", None
        )
        if label_data is not None:
            frame = label_data.get("frame")
            col = label_data.get("row_title_column")
            all_rows = label_data.get("rows")
            if not col or frame is None or col not in frame.columns:
                return "no_title"
            if all_rows is not None:
                arr = np.asarray(all_rows, dtype=np.int64)
                valid = arr[(arr >= 1) & (arr <= len(frame))]
                if not len(valid) or not _text_mask(frame[col].iloc[valid - 1]).any():
                    return "no_usable_titles"
        return None

    def _focus_grouped_label_control(self, key, widget):
        index = next((i for i, item in enumerate(self.series) if item.key == key), -1)
        if index >= 0 and self.selector.currentIndex() != index:
            self.selector.setCurrentIndex(index)
        self._focus(2, widget)

    def _update_grouped_label_note(self, series=None):
        if self.grouped_row_label_note is None:
            return
        if series is None:
            series = self.series[self.series_index] if 0 <= self.series_index < len(self.series) else None
        issue = self._grouped_series_label_issue(series)
        if issue is not None:
            self.grouped_row_label_note.setText(tr(f"grouped.labels.{issue}"))
            self.grouped_row_label_note.setVisible(True)
            return
        omitted = (self._grouped_preview_omitted.get(series.key)
                   if series is not None and self.grouped_row_labels.isChecked() else None)
        if omitted is not None and omitted.omitted > 0:
            self.grouped_row_label_note.setText(
                tr("grouped.labels.preview_omitted", shown=omitted.shown, omitted=omitted.omitted, limit=omitted.limit)
            )
            self.grouped_row_label_note.setVisible(True)
            return
        self.grouped_row_label_note.clear()
        self.grouped_row_label_note.setVisible(False)

    def _on_grouped_row_labels_changed(self, *_):
        self._store_series()
        self._series_states()
        self._update_grouped_preview()

    def _select_series(self, *_):
        self._store_series()
        if self.scope_indexes:
            self.scope_indexes = ()
            self.selector.show_scope(0)
        self.series_index = self.selector.currentIndex()
        series = self.series[self.series_index] if 0 <= self.series_index < len(self.series) else None
        if self.xy_sources_table is not None and 0 <= self.series_index < self.xy_sources_table.rowCount():
            self._xy_table_sync = True
            try:
                self.xy_sources_table.selectRow(self.series_index)
            finally:
                self._xy_table_sync = False
            self._update_xy_button_states()
        options = self.series_values.get(series.key, {}) if series else {}
        if self._grouped_present:
            self.series_fields["interval_dashed"].lengths = self._cap_lengths(series)
        for key, field in self.series_fields.items():
            value = options.get(key, "")
            if key in {"visible", "interval_visible", "legend_entry_visible"}:
                field.setChecked(options.get(key, True))
            elif key == "marker":
                allow_none = bool(
                    series and (
                        series.kind in {"line", "errorbar", "xy"}
                        or (series.key.startswith(GROUPED_PREFIX)
                            and self._effective_grouped_draw(series) == GROUPED_LINE_SYMBOLS)
                    )
                )
                markers = [label for label, code in MARKERS.items() if code != "none" or allow_none]
                field.set_values((DEFAULT, *markers), {**DEFAULT_LABELS, **MARKER_LABELS})
                field.set(next((label for label in markers if MARKERS[label] == value), DEFAULT))
            elif key == "interval_dashed":
                field.dashed = bool(value)
                field.refresh()
            elif key == "line_style":
                field.set(value or DEFAULT)
            else:
                field.setText(str(value))
        if self.series_bar_fields is not None:
            self.series_bar_fields.set_appearance(options.get(BAR_APPEARANCE, {}))
        if self.xy_band_controls is not None and series is not None:
            self.xy_band_controls.load(options, series_default_color(series, options))
        if self.draw is not None:
            active = series is not None and series.kind == "xy"
            self.draw.setEnabled(active)
            self.side.setEnabled(active)
            if active:
                sid = _xy_series_id(series)
                self.draw.set(self.xy_style.get(sid, "Points"))
                self.side.set(self.xy_side.get(sid, "Left"))
        if self.grouped_draw is not None:
            is_grouped = series is not None and series.key.startswith(GROUPED_PREFIX)
            can_edit = self._grouped_editable and is_grouped
            self.grouped_draw.blockSignals(True)
            self.grouped_draw.setEnabled(can_edit)
            self.grouped_draw.set(self.grouped_style_map.get(series.name, AS_GRAPH) if is_grouped else AS_GRAPH)
            self.grouped_draw.blockSignals(False)
            if self.grouped_place is not None:
                self.grouped_place.blockSignals(True)
                self.grouped_place.setEnabled(can_edit and self.series_index > 0)
                self.grouped_place.set(self.grouped_placement_map.get(series.name, AS_GRAPH) if is_grouped else AS_GRAPH)
                self.grouped_place.setToolTip(
                    tr("grouped.placement.previous", name=self.series[self.series_index - 1].name)
                    if is_grouped and self.series_index > 0 else tr("grouped.placement.first")
                )
                self.grouped_place.blockSignals(False)
            if self.grouped_interval is not None:
                self.grouped_interval.blockSignals(True)
                self._set_grouped_interval_state(series.name if is_grouped else None)
                chosen = self.grouped_interval_map.get(series.name, AS_GRAPH) if is_grouped else AS_GRAPH
                self.grouped_interval.set(chosen)
                self.grouped_interval.blockSignals(False)
            if self.grouped_summary is not None:
                self.grouped_summary.blockSignals(True)
                self.grouped_summary.setEnabled(can_edit)
                self.grouped_summary.set(self.grouped_summary_map.get(series.name, AS_GRAPH) if is_grouped else AS_GRAPH)
                self.grouped_summary.blockSignals(False)
            if self.grouped_side is not None:
                self.grouped_side.blockSignals(True)
                self.grouped_side.setEnabled(can_edit)
                choice = RIGHT_SIDE if is_grouped and series.name in self.grouped_right_names else LEFT_SIDE
                self.grouped_side.set(choice)
                self.grouped_side.blockSignals(False)
        if self.grouped_row_labels is not None:
            draft = self.grouped_label_drafts.get(series.key, {}) if (series and series.key.startswith(GROUPED_PREFIX)) else {}
            for w in (self.grouped_row_labels, self.grouped_row_label_color, self.grouped_row_label_limit):
                w.blockSignals(True)
            self.grouped_row_labels.setChecked(bool(draft.get("enabled", False)))
            self.grouped_row_label_color.setText(str(draft.get("color", "")))
            self.grouped_row_label_limit.setText(str(draft.get("limit", "")))
            for w in (self.grouped_row_labels, self.grouped_row_label_color, self.grouped_row_label_limit):
                w.blockSignals(False)
        self._series_states()

    def _series_states(self, *_):
        series = self.series[self.series_index] if 0 <= self.series_index < len(self.series) else None
        if self.draw is not None and series and series.kind == "xy":
            draw = self.draw.value()
        elif self.grouped_draw is not None and series and series.key.startswith(GROUPED_PREFIX):
            draw = self.grouped_draw.value()
        else:
            draw = None
        active = self._active_fields(series, draw)
        if self.series_bar_group is not None:
            self.series_bar_group.setVisible(BAR_APPEARANCE in active)
            if not self.grouped_sections:
                for key, row in self.series_rows.items():
                    self.series_form.setRowVisible(row, key in active or BAR_APPEARANCE not in active)
        for box, form, section in getattr(self, "stroke_sections", ()):
            applicable = ("marker" in active if section == "symbols" else bool({"line_style", "width", "color"} & active))
            box.setEnabled(applicable)
            for row in range(form.rowCount()):
                form.setRowVisible(row, applicable)
        if self.copy_bar_action is not None:
            self.copy_bar_action.setEnabled(BAR_APPEARANCE in active)
        if self.bar_width is not None:
            self.series_form.setRowVisible(self.bar_width, self._has_bars())
        for key, field in self.series_fields.items():
            field.setEnabled(bool(series and key in active))
            if hasattr(field, "button"):
                field.button.setEnabled(bool(series and key in active))
        if self.grouped_row_labels is not None:
            issue = self._grouped_series_label_issue(series)
            checked = self.grouped_row_labels.isChecked()
            can_toggle = series is not None and (issue is None or checked)
            can_edit_opts = series is not None and issue is None and checked
            self.grouped_row_labels.setEnabled(can_toggle)
            self.grouped_row_label_color.setEnabled(can_edit_opts)
            self.grouped_row_label_color.button.setEnabled(can_edit_opts)
            self.grouped_row_label_limit.setEnabled(can_edit_opts)
            self._update_grouped_label_note(series)
        if self.grouped_note is not None:
            if self._grouped_stacked:
                self.grouped_note.setText(tr("grouped.series.unavailable_stacked"))
                self.grouped_note.setVisible(True)
            elif self._grouped_incompatible_style:
                self.grouped_note.setText(tr("grouped.series.unavailable_style"))
                self.grouped_note.setVisible(True)
            elif STACK_BY_AXIS in self.grouped_placement_map.values():
                self.grouped_note.setText(tr("grouped.placement.axis_stack_note"))
                self.grouped_note.setVisible(True)
            elif STACK_PREVIOUS in self.grouped_placement_map.values():
                self.grouped_note.setText(tr("grouped.placement.stacks_note"))
                self.grouped_note.setVisible(True)
            else:
                self.grouped_note.clear()
                self.grouped_note.setVisible(False)
        if not self.series:
            hint = tr("graph.series.none")
        elif self._grouped_editable and series and series.key.startswith(GROUPED_PREFIX):
            hint = tr("grouped.series.hint_available")
        elif series and series.kind == "xy" and active != series.fields:
            hint = tr("graph.series.inactive_hint")
        else:
            hint = tr("graph.series.hint")
        self.series_hint.setText(hint)
        self._refresh_xy_band_state()

    def _references(self):
        page = self._tab(tr("graph.format.references"))
        layout = QVBoxLayout(page)
        hint = QLabel(tr("graph.references.hint"))
        hint.setWordWrap(True)
        layout.addWidget(hint)
        lines = []
        for line in self.style.get("reference_lines", []):
            label = ", " + line["label"] if line.get("label") else ""
            lines.append(f"{line['axis'].upper()}, {line['value']}{label}")
        self.references = QPlainTextEdit("\n".join(lines))
        layout.addWidget(self.references, 1)
        extra = QGridLayout()
        self.guide_records = {AXIS_GUIDES: deepcopy(self.style.get(AXIS_GUIDES, [])),
                              AXIS_BANDS: deepcopy(self.style.get(AXIS_BANDS, []))}
        self.guide_summaries = {}
        for row, (key, caption) in enumerate(((AXIS_GUIDES, "graph.guides.button"),
                                              (AXIS_BANDS, "graph.bands.button"))):
            button = QPushButton(tr(caption))
            button.clicked.connect(lambda _=False, key=key: self.edit_guides(key))
            extra.addWidget(button, row, 0)
            self.guide_summaries[key] = QLabel()
            self.guide_summaries[key].setObjectName("muted")
            extra.addWidget(self.guide_summaries[key], row, 1)
        extra.setColumnStretch(1, 1)
        layout.addLayout(extra)
        self._guide_summaries()

    def _guide_summaries(self):
        for key, label in self.guide_summaries.items():
            items = self.guide_records[key]
            label.setText(tr("graph.guides.summary_count", count=len(items)) if items
                          else tr("graph.guides.summary_none"))

    def edit_guides(self, key):
        from .axis_guides import AxisBandsDialog, AxisGuidesDialog

        overrides = {dimension: choice.value() for dimension, choice in self.scales.items()}
        dialog = (AxisGuidesDialog if key == AXIS_GUIDES else AxisBandsDialog)(
            self, self.axes, self.guide_records[key], overrides)
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.result is not None:
            self.guide_records[key] = dialog.result
            self._guide_summaries()

    # -- reading ------------------------------------------------------------------------------------
    def _focus(self, tab, widget=None):
        pages = (self.settings_page, self.axes_page, self.appearance_page, self.references_page)
        page = tab if isinstance(tab, QWidget) else (pages[tab] if tab < len(pages) else self.tabs.widget(tab))
        self.tabs.setCurrentWidget(page)
        if widget is not None:
            scroll = self.series_scroll if page is self.appearance_page and self.series_scroll is not None else page
            if hasattr(scroll, "ensureWidgetVisible") and scroll.isAncestorOf(widget):
                scroll.ensureWidgetVisible(widget)
            widget.setFocus()
            if isinstance(widget, QLineEdit):
                widget.selectAll()

    def read_style(self):
        style = {key: field.text() for key, field in self.texts.items()}
        for dimension, scale in self.scales.items():
            style[dimension + "scale"] = scale.value()
        if self.accent is not None and self.accent.text().strip():
            style["accent"] = self.accent.text().strip()
        if self.annotation_records:
            style[ANNOTATIONS] = deepcopy(self.annotation_records)
        for key in KEPT:
            if key in (ANNOTATIONS, LABELS):
                continue
            if self.style.get(key):
                style[key] = deepcopy(self.style[key])
        if self.axis_breaks:
            style[AXIS_BREAKS] = deepcopy(self.axis_breaks)
        if self.linked_axes:
            style[LINKED_AXES] = deepcopy(self.linked_axes)
        if self.plot_insets:
            style[PLOT_INSETS] = deepcopy(self.plot_insets)
        if self.legend_options:
            style[LEGEND_OPTIONS_KEY] = deepcopy(self.legend_options)
        for key, records in self.guide_records.items():
            style.pop(key, None)
            if records:
                style[key] = deepcopy(records)
        style["grid"] = self.grid.isChecked()
        style["grid_minor"] = self.grid_minor.isChecked()
        for key, choice in self.choices.items():
            if choice.value() != DEFAULT:
                style[key] = choice.value()
        for key, field in self.fonts.items():
            text = field.text().strip()
            if text:
                try:
                    style[key] = float(text.replace(",", "."))
                except ValueError:
                    self._focus(0, field)
                    raise ValueError(tr("graph.field.font_hint")) from None
        axes = {}
        for dimension, fields in self.axis_fields.items():
            settings = {}
            for key, field in fields.items():
                text = field.text().strip()
                if not text or not field.isEnabled():
                    continue
                try:
                    settings[key] = int(text) if key in {"minor", "decimals"} else float(text.replace(",", "."))
                except ValueError:
                    self._focus(1, field)
                    raise ValueError(f"{tr(AXIS_FIELDS[key])} ({dimension.upper()}): {text}") from None
            if settings:
                axes[dimension] = settings
        if axes:
            style["axis"] = axes
        self._store_series()
        if self.series_values:
            parsed = {}
            for key, options in self.series_values.items():
                values = {}
                for name, value in options.items():
                    if name in SERIES_NUMBER_FIELDS:
                        try:
                            value = float(str(value).replace(",", "."))
                        except ValueError:
                            self._focus(2, self.series_fields[name])
                            raise ValueError(f"{tr(SERIES_LABELS[name])}: {value}") from None
                    elif name == BAR_APPEARANCE:
                        from .grouped_bar_editor import validate_appearance

                        value = validate_appearance(value)
                    values[name] = value
                values = clean_band_options(values)
                if "interval_band_color" in values and not is_color_like(values["interval_band_color"]):
                    index = next((i for i, item in enumerate(self.series) if item.key == key), -1)
                    if index >= 0 and self.selector.currentIndex() != index:
                        self.selector.setCurrentIndex(index)
                    if self.xy_band_controls is not None:
                        self._focus(2, self.xy_band_controls.color.edit)
                    raise ValueError(qt("qt.xy_band_color_invalid"))
                if values:
                    parsed[key] = values
            if parsed:
                style["series"] = parsed
        if self.grouped_labels is not None:
            self.grouped_labels.apply(style)
        label_records = [deepcopy(rec) for rec in self.grouped_label_non_grouped]
        label_order = [series.key for series in self.series if series.key.startswith(GROUPED_PREFIX)]
        for key in (*label_order, *(k for k in self.grouped_label_drafts if k not in label_order)):
            draft = self.grouped_label_drafts.get(key)
            if not draft or not draft.get("enabled"):
                continue
            rec = deepcopy(draft.get("base") or {})
            rec["series"] = key
            rec["from"] = {"kind": ROW_TITLE}
            rec.pop("show", None)
            color = str(draft.get("color", "")).strip()
            if color:
                if len(color) > 40 or not is_color_like(color):
                    self._focus_grouped_label_control(key, self.grouped_row_label_color)
                    raise ValueError("Enter a valid label color, for example #2866ae.")
                rec["color"] = color
            else:
                rec.pop("color", None)
            limit_text = str(draft.get("limit", "")).strip()
            if limit_text:
                try:
                    limit_val = int(limit_text)
                except ValueError:
                    self._focus_grouped_label_control(key, self.grouped_row_label_limit)
                    raise ValueError(f"Enter a limit of 1 to {MAX_LIMIT} labels.") from None
                if not (1 <= limit_val <= MAX_LIMIT):
                    self._focus_grouped_label_control(key, self.grouped_row_label_limit)
                    raise ValueError(f"Enter a limit of 1 to {MAX_LIMIT} labels.")
                rec["limit"] = limit_val
            else:
                rec.pop("limit", None)
            label_records.append(rec)
        if label_records:
            style[LABELS] = validate_labels(label_records)
        if self.grouped_data_sets is not None:
            if dividers := self.grouped_data_sets.read_dividers():
                style[SERIES_DIVIDERS] = dividers
        references = []
        for line in self.references.toPlainText().splitlines():
            if not line.strip():
                continue
            cells = [cell.strip() for cell in line.split(",", 2)]
            try:
                if len(cells) < 2:
                    raise ValueError
                references.append({"axis": cells[0].lower(), "value": float(cells[1]),
                                   "label": cells[2] if len(cells) == 3 else ""})
            except ValueError:
                self._focus(3, self.references)
                raise ValueError(tr("graph.references.error")) from None
        if references:
            style["reference_lines"] = references
        return style

    def _xy_options(self, style):
        options = dict(self.xy["options"])
        entries = [dict(entry) for entry in self.xy_entries]
        owner = self.xy.get("owner") or ""
        sheets = (self.xy.get("sources") or {}).get("sheets", {})
        owner_rec = sheets.get(owner)
        owner_uid = owner_rec["uid"] if owner_rec else None
        ids = [entry["id"] for entry in entries]
        x_names = {entry["x_name"] for entry in entries}
        y_names = [entry["y_name"] for entry in entries]
        single_sheet_compact = (
            bool(entries)
            and len(x_names) == 1
            and len(set(y_names)) == len(y_names)
            and all(
                ((entry.get("sheet_id") == owner_uid)
                 or (entry.get("sheet_id") is None and entry.get("sheet_name") in ("", owner)))
                and entry.get("visible", True) is True
                and entry["id"] == entry["y_name"]
                and entry["y_name"] in self.xy["frame"].columns
                for entry in entries
            )
            and entries[0]["x_name"] in self.xy["frame"].columns
        )
        if single_sheet_compact:
            options.pop(SERIES_SOURCES, None)
            options["X"] = entries[0]["x_name"]
            options["Y columns"] = y_names
        else:
            options[SERIES_SOURCES] = entries
            first_x = next((e["x_name"] for e in entries if e["x_name"] in self.xy["frame"].columns),
                           options.get("X"))
            if first_x:
                options["X"] = first_x
            primary_ys = [e["y_name"] for e in entries
                          if ((e.get("sheet_id") == owner_uid)
                              or (e.get("sheet_id") is None and e.get("sheet_name") in ("", owner)))
                          and e["y_name"] in self.xy["frame"].columns]
            if primary_ys:
                options["Y columns"] = primary_ys
        options["Series style"] = {sid: self.xy_style.get(sid, "Points") for sid in ids}
        options["Series side"] = {sid: self.xy_side.get(sid, "Left") for sid in ids}
        if self.xy_color:
            options["Series color"] = {sid: self.xy_color[sid] for sid in ids if sid in self.xy_color}
        if self._has_bars():
            width = parse_bar_width(self.bar_width.text())
            if width is None:
                options.pop(BAR_WIDTH, None)
            else:
                options[BAR_WIDTH] = width
        self._right_options(options)
        y_axis = style.get("axis", {}).get("y", {})
        if "min" in y_axis and "max" in y_axis:
            options["Y minimum"], options["Y maximum"] = y_axis["min"], y_axis["max"]
        else:
            options.pop("Y minimum", None)
            options.pop("Y maximum", None)
        return options

    def _right_tick_states(self):
        linear = self.right["scale"].value() == "Linear"
        for key in RIGHT_TICK_FIELDS:
            self.right[key].setEnabled(linear)

    def _right_options(self, options):
        title = self.right["title"].text().strip()
        if title:
            options["Right title"] = title
        else:
            options.pop("Right title", None)
        scale = self.right["scale"].value() or "Linear"
        if self.xy is not None or scale != "Linear":
            options["Right scale"] = scale
        else:
            options.pop("Right scale", None)
        for key, field in RIGHT_NUMBER_FIELDS.items():
            text = self.right[key].text().strip() if key in self.right else ""
            if text and (key not in RIGHT_TICK_FIELDS or scale == "Linear"):
                try:
                    options[field] = float(text.replace(",", "."))
                except ValueError:
                    self._focus(1, self.right[key])
                    raise ValueError(f'{tr(AXIS_FIELDS[key])}: {text}') from None
            else:
                options.pop(field, None)
        if self.xy is None:
            if not self.right["show_title"].isChecked():
                options[SHOW_RIGHT_TITLE] = False
            if self.right["unused_left"].isChecked():
                options[SHOW_UNUSED_LEFT_AXIS] = True

    def _xy_result_for(self, style, options):
        options = prune_options(options)
        ids = ([entry["id"] for entry in options[SERIES_SOURCES]] if SERIES_SOURCES in options
               else list(options["Y columns"]))
        options["Series color"] = assign_colors(ids, options.get("Series color"))
        result = xy_series(self.xy["frame"], options, left_scale=style.get("yscale", "linear"),
                           sources=self.xy.get("sources"))
        apply_style(result.figure, style)
        return options, result

    def _prepare_xy(self, style, options):
        self.xy_update, self.xy_result = self._xy_result_for(style, options)

    def _grouped_options(self):
        options = dict(self.grouped["options"])
        if self.grouped_order and self.grouped_order != self.grouped_meta["series_order"]:
            if self.grouped_order == self.grouped_meta["worksheet_order"]:
                options.pop(GROUPED_SERIES_ORDER, None)
            else:
                options[GROUPED_SERIES_ORDER] = list(self.grouped_order)
        styles = {name: val for name, val in self.grouped_style_map.items() if val and val != AS_GRAPH}
        if styles:
            options[SERIES_STYLE] = styles
        else:
            options.pop(SERIES_STYLE, None)
        names = grouped_series_names(self.grouped["frame"], options)
        options.pop(SERIES_SUMMARY, None)
        if summaries := {name: self.grouped_summary_map[name] for name in names if name in self.grouped_summary_map}:
            options[SERIES_SUMMARY] = summaries
        options.pop(SERIES_PLACEMENT, None)
        placements = series_placements({SERIES_PLACEMENT: self.grouped_placement_map})
        if placements := {name: placements[name] for name in names if name in placements}:
            options[SERIES_PLACEMENT] = placements
        if self.grouped_data_sets is not None:
            self.grouped_data_sets.store_boundary()
        options.pop(SERIES_BOUNDARY_SPACING, None)
        boundary = series_boundary_spacing({SERIES_BOUNDARY_SPACING: self.grouped_boundary_spacing})
        if boundary := {name: boundary[name] for name in names if name in boundary}:
            options[SERIES_BOUNDARY_SPACING] = boundary
        options.pop(SERIES_INTERVAL_DIRECTION, None)
        directions = series_interval_directions({SERIES_INTERVAL_DIRECTION: self.grouped_interval_map})
        if directions := {name: directions[name] for name in names if name in directions}:
            options[SERIES_INTERVAL_DIRECTION] = directions
        options.pop(GROUPED_BAR_SPACING, None)
        if self.spacing_enabled is not None and self.spacing_enabled.isChecked():
            options[GROUPED_BAR_SPACING] = {key: field.value() for key, field in self.spacing_controls.items()}
        options.pop(BAR_DIRECTION, None)
        if self.bar_direction is not None and self.bar_direction.value() == HORIZONTAL_BARS:
            options[BAR_DIRECTION] = HORIZONTAL_BARS
        options.pop(BAR_BASELINE, None)
        if self.bar_baseline is not None and self.bar_baseline.isEnabled() and self.bar_baseline.text().strip():
            try:
                baseline = float(self.bar_baseline.text().strip().replace(",", "."))
            except ValueError:
                raise FieldError(BAR_BASELINE, "Enter a finite starting value for the bars.") from None
            if baseline:
                options[BAR_BASELINE] = baseline
        options.pop(SERIES_SIDE, None)
        for key in RIGHT_AXIS_FIELDS:
            options.pop(key, None)
        if self.grouped_side is not None and (sides := {name: RIGHT_SIDE for name in names if name in self.grouped_right_names}):
            options[SERIES_SIDE] = sides
            self._right_options(options)
        return prune_series_styles(options, names)

    def _grouped_style(self, style, options):
        if "y" in (style.get(LINKED_AXES) or {}) and grouped_right_series(options):
            raise FieldError(SERIES_SIDE, P_RIGHT)
        for key, default in (("xlabel", self.axes.get_xlabel()), ("ylabel", self.axes.get_ylabel())):
            if key not in self.style and style.get(key) == default:
                style.pop(key)
        previous = self.grouped["options"].get(BAR_DIRECTION, VERTICAL_BARS)
        if options.get(BAR_DIRECTION, VERTICAL_BARS) != previous:
            return transpose_grouped_bar_style(style)
        return style

    def _grouped_changed(self, options):
        old = {k: v for k, v in (self.grouped["options"].get(SERIES_STYLE) or {}).items() if v and v != AS_GRAPH}
        new = {k: v for k, v in (options.get(SERIES_STYLE) or {}).items() if v and v != AS_GRAPH}
        previous = self.grouped["options"]
        return old != new or any(previous.get(key, {}) != options.get(key, {})
                                 for key in (GROUPED_SERIES_ORDER, SERIES_PLACEMENT, GROUPED_BAR_SPACING,
                                             SERIES_BOUNDARY_SPACING, SERIES_INTERVAL_DIRECTION, SERIES_SUMMARY,
                                             BAR_DIRECTION, BAR_BASELINE, SERIES_SIDE, *RIGHT_AXIS_FIELDS))

    def _prepare_grouped(self, style, options):
        result = category_graph(self.grouped["frame"], options, grouped=True)
        apply_style(result.figure, style)
        self.grouped_update, self.grouped_result = options, result

    def _render_grouped_preview(self, style, options):
        if self.preview_canvas is None:
            return
        result = category_graph(self.grouped["frame"], options, grouped=True)
        apply_style(result.figure, style)
        self._grouped_preview_omitted = {
            rec["series"]: status
            for rec, status in zip(style.get(LABELS, ()), label_statuses(result.figure), strict=False)
            if status.omitted > 0
        }
        canvas = self.preview_canvas
        dpi = canvas.figure._original_dpi
        result.figure._original_dpi = dpi
        result.figure.set_dpi(dpi * canvas.device_pixel_ratio)
        result.figure.set_size_inches(canvas.width() / dpi, canvas.height() / dpi, forward=False)
        result.figure.set_canvas(canvas)
        canvas.figure = result.figure
        canvas.draw_idle()
        self._update_grouped_label_note()

    def _update_grouped_preview(self):
        if self.preview_canvas is None or self.grouped is None or not hasattr(self, "references"):
            return
        try:
            options = self._grouped_options()
            self._render_grouped_preview(self._grouped_style(self.read_style(), options), options)
        except (ValueError, FieldError):
            pass

    def _render_xy_preview(self, style, options):
        if self.preview_canvas is None:
            return
        _opts, result = self._xy_result_for(style, options)
        self._show_preview_figure(self.preview_canvas, result.figure)

    @staticmethod
    def _show_preview_figure(canvas, figure):
        dpi = canvas.figure._original_dpi
        figure._original_dpi = dpi
        figure.set_dpi(dpi * canvas.device_pixel_ratio)
        figure.set_size_inches(canvas.width() / dpi, canvas.height() / dpi, forward=False)
        figure.set_canvas(canvas)
        canvas.figure = figure
        canvas.draw_idle()

    def _update_xy_preview(self):
        if self.preview_canvas is None or self.xy is None or not hasattr(self, "references"):
            return
        try:
            style = self.read_style()
            self._render_xy_preview(style, self._xy_options(style))
        except (ValueError, FieldError):
            pass

    def preview(self):
        """Validate current edits and refresh the embedded preview canvas without committing."""
        try:
            if self.xy is not None:
                style = self.read_style()
                if "ylabel" not in self.style and style.get("ylabel") == self.axes.get_ylabel():
                    style.pop("ylabel")
                self._render_xy_preview(style, self._xy_options(style))
            elif self.imported_errors is not None:
                result = self._imported_error_result(self._imported_error_options(), self.read_style())
                self._show_preview_figure(self.imported_error_preview, result.figure)
            else:
                options = self._grouped_options()
                self._render_grouped_preview(self._grouped_style(self.read_style(), options), options)
        except ValueError as error:
            self.show_error(error)
            return False
        self.banner.setVisible(False)
        return True

    def _focus_xy_error(self, error):
        field = getattr(error, "field", None)
        if field == BAR_WIDTH:
            self._focus(2, self.bar_width)
        elif field in ("X scale", "Y scale"):
            self._focus(1, self.scales[field[0].lower()])
        elif field == "Y minimum":
            self._focus(1, self.axis_fields["y"]["min"])
        elif field in RIGHT_CONTROLS and RIGHT_CONTROLS[field] in self.right:
            self._focus(1, self.right[RIGHT_CONTROLS[field]])
        elif field == "Y columns" and getattr(error, "column", None):
            for index, series in enumerate(self.series):
                if series.kind == "xy" and (_xy_series_id(series) == error.column or series.name == error.column):
                    self.selector.setCurrentIndex(index)
                    break
            self._focus(2, self.draw)

    def show_error(self, error):
        if isinstance(error, FieldError) and getattr(error, "series_key", None) and self.xy_band_controls is not None:
            for index, series in enumerate(self.series):
                if series.key == error.series_key:
                    self.selector.setCurrentIndex(index)
                    break
            self._focus(2, self.xy_band_controls.mode)
        elif isinstance(error, FieldError) and self.xy is not None:
            self._focus_xy_error(error)
        elif isinstance(error, FieldError) and self.grouped_draw is not None:
            if error.field == GROUPED_BAR_SPACING and self.spacing_enabled is not None:
                self._focus(self.spacing_tab, self.spacing_enabled)
            elif error.field == SERIES_BOUNDARY_SPACING and self.grouped_data_sets is not None:
                self._focus(self.grouped_data_sets, self.grouped_data_sets.spacing_percent)
            elif (isinstance(error.field, tuple) and len(error.field) == 3
                  and error.field[0] == SERIES_DIVIDERS and self.grouped_data_sets is not None):
                _, name, field_key = error.field
                widget = {
                    "color": self.grouped_data_sets.divider_color,
                    "width": self.grouped_data_sets.divider_width,
                    "line_style": self.grouped_data_sets.divider_style,
                }.get(field_key, self.grouped_data_sets.divider_enabled)
                self.grouped_data_sets._focus_series_field(name, widget)
            elif error.field == BAR_DIRECTION and self.bar_direction is not None:
                self._focus(self.spacing_tab, self.bar_direction)
            elif error.field == BAR_BASELINE and self.bar_baseline is not None:
                self._focus(self.spacing_tab, self.bar_baseline)
            elif error.field == SERIES_PLACEMENT and self.grouped_place is not None:
                self._focus(2, self.grouped_place if self.grouped_place.isEnabled() else self.selector)
            elif error.field == SERIES_INTERVAL_DIRECTION and self.grouped_interval is not None:
                self._focus(2, self.grouped_interval if self.grouped_interval.isEnabled() else self.selector)
            elif error.field == SERIES_SUMMARY and self.grouped_summary is not None:
                self._focus(2, self.grouped_summary if self.grouped_summary.isEnabled() else self.selector)
            elif error.field == SERIES_SIDE and self.grouped_side is not None:
                self._focus(2, self.grouped_side)
            elif error.field in RIGHT_AXIS_FIELDS and self.right is not None:
                self._focus(1, self.right[RIGHT_CONTROLS[error.field]])
            elif error.field in (SERIES_STYLE, "Placement of groups", "Graph style"):
                self._focus(2, self.grouped_draw)
        if not isinstance(error, str):
            from .axis_breaks import translate_breaks_error
            from .axis_guides import translate_guide_error
            from .linked_axes import translate_linked_error

            from .legend import translate_legend_error

            for translate in (translate_band_error, translate_message, lambda value: translate_message(value, "xy.error."),
                              translate_grouped_error, translate_label_error, translate_legend_error,
                              translate_guide_error, translate_breaks_error, translate_linked_error):
                text = translate(error)
                if text != str(error):
                    break
            error = text
        self.banner.setText(error)
        self.banner.setVisible(True)

    def _confirm_for(self, action):
        self.followup = action
        self.accept()
        if self.result is None:
            self.followup = None

    def accept(self):
        try:
            style = self.read_style()
            if self.grouped is not None:
                raw_style = style
                options = self._grouped_options()
                style = self._grouped_style(style, options)
                if self._grouped_changed(options):
                    self._prepare_grouped(style, options)
                    if style.get(AXIS_BREAKS) and raw_style.get(AXIS_BREAKS) != self.style.get(AXIS_BREAKS):
                        reason = axis_breaks_reason(self.grouped_result.figure)
                        if reason:
                            from .axis_breaks import translate_breaks_error

                            self.tabs.setCurrentWidget(self.axes_page)
                            raise ValueError(translate_breaks_error(ValueError(reason)))
                    self._check_linked(style, self.grouped_result.figure)
                else:
                    self.grouped_update = self.grouped_result = None
                    validate_graph_style(self.axes, style)
                    self._check_linked(style)
            elif self.xy is None:
                validate_graph_style(self.axes, style)
                validate_band_confirmation(
                    self.axes,
                    style,
                    scales={dim: style.get(dim + "scale", "linear") for dim in ("x", "y")},
                    previous_style=self.style,
                )
                if style.get(AXIS_BREAKS) and style[AXIS_BREAKS] != self.style.get(AXIS_BREAKS):
                    scales = {dimension: style.get(dimension + "scale", "linear") for dimension in ("x", "y")}
                    reason = (axis_breaks_problem(self.axes, style[AXIS_BREAKS], scales=scales)
                              or axis_breaks_reason(self.axes.figure))
                    if reason:
                        from .axis_breaks import translate_breaks_error

                        self._focus(1, self.breaks_button)
                        raise ValueError(translate_breaks_error(ValueError(reason)))
                self._check_linked(style)
                self._check_insets(style)
                if self.imported_errors is not None:
                    options = self._imported_error_options()
                    if options != self.imported_errors["options"]:
                        self.imported_error_edit = options, self._imported_error_result(options, style)
            else:
                if "ylabel" not in self.style and style["ylabel"] == self.axes.get_ylabel():
                    style.pop("ylabel")
                validate_band_confirmation(
                    self.axes,
                    style,
                    scales={dim: style.get(dim + "scale", "linear") for dim in ("x", "y")},
                    previous_style=self.style,
                )
                self._prepare_xy(style, self._xy_options(style))
                # Breaks chosen here must show on the graph; saved ones that cannot show stay, with the note.
                if style.get(AXIS_BREAKS) and style[AXIS_BREAKS] != self.style.get(AXIS_BREAKS):
                    reason = axis_breaks_reason(self.xy_result.figure)
                    if reason:
                        from .axis_breaks import translate_breaks_error

                        self._focus(1, self.breaks_button)
                        raise ValueError(translate_breaks_error(ValueError(reason)))
                self._check_linked(style, self.xy_result.figure)
                self._check_insets(style, self.xy_result.figure)
        except ValueError as error:
            self.show_error(error)
            return
        self.result = style
        super().accept()

    def reject(self):
        if self._breaks_previewed or self._insets_previewed:
            try:
                apply_style(self.axes.figure, self.style)
            except ValueError:
                pass
            canvas = getattr(self.axes.figure, "canvas", None)
            if canvas is not None:
                canvas.draw_idle()
        super().reject()

    def reset(self):
        """Back to the analysis defaults; drawings, annotations and panel settings stay."""
        style = {key: deepcopy(self.style[key])
                 for key in (ANNOTATIONS, SHAPES, PANEL_KEY, "hierarchical", "bubble", POINTS, LABELS, TABLES)
                 if self.style.get(key)}
        if self.grouped is not None and LABELS in style:
            kept_labels = [rec for rec in style[LABELS]
                           if not str(rec.get("series", "")).startswith(GROUPED_PREFIX)]
            if kept_labels:
                style[LABELS] = kept_labels
            else:
                style.pop(LABELS, None)
        if self.grouped is not None:
            options = dict(self.grouped["options"])
            reset_drawing = options.pop(SERIES_STYLE, None)
            reset_placement = options.pop(SERIES_PLACEMENT, None)
            reset_spacing = options.pop(GROUPED_BAR_SPACING, None)
            reset_boundary = options.pop(SERIES_BOUNDARY_SPACING, None)
            reset_intervals = options.pop(SERIES_INTERVAL_DIRECTION, None)
            reset_direction = options.pop(BAR_DIRECTION, None) == HORIZONTAL_BARS
            reset_baseline = options.pop(BAR_BASELINE, None)
            reset_right = options.pop(SERIES_SIDE, None)
            for key in RIGHT_AXIS_FIELDS:
                options.pop(key, None)
            if reset_direction:
                style = transpose_grouped_bar_style(style)
            if any((reset_drawing, reset_placement, reset_spacing, reset_boundary, reset_intervals,
                    reset_direction, reset_baseline, reset_right)):
                try:
                    self._prepare_grouped(style, options)
                except ValueError as error:
                    self.show_error(error)
                    return
        elif self.xy is not None:
            options = {key: value for key, value in self.xy["options"].items() if key not in RECIPE_KEYS}
            try:
                self._prepare_xy(style, options)
            except ValueError as error:
                self.show_error(error)
                return
        self.result = style
        super().accept()


__all__ = ["GraphFormatDialog"]
