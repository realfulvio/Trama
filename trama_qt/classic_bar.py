"""The Classica menu and compact two-row toolbar, backed by the window's Qt actions."""

from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QMenu, QSizePolicy, QToolButton, QVBoxLayout, QWidget

from analisi.i18n import tr, ui
from analisi.sheet_metadata import HIGHLIGHTS

from . import theme
from .characters import CHARACTER_COMMANDS
from .overflow_icons import apply_group_menu_icon, configure_overflow_button
from .strings import qt
from .text_format import ICONS as TEXT_ICONS, MENU as TEXT_MENU, ToolbarTextControls
from .toolbar_icons import ICONS as TOOLBAR_ART


FILLED_SELECTION_COMMANDS = {
    "select_filled_down": ("Ctrl+Shift+Down", 1, 0),
    "select_filled_up": ("Ctrl+Shift+Up", -1, 0),
    "select_filled_right": ("Ctrl+Shift+Right", 0, 1),
    "select_filled_left": ("Ctrl+Shift+Left", 0, -1),
}
SELECTION_COMMANDS = {
    "select_sheet_cells": "Ctrl+A",
    "select_data_column": "Ctrl+Space",
    "select_data_row": "Shift+Space",
    **{key: shortcut for key, (shortcut, _, _) in FILLED_SELECTION_COMMANDS.items()},
}
SECTION_COMMANDS = {
    "data": ("bar.data_tables", "section_data", "D"),
    "info": ("bar.info_sheets", "section_info", "N"),
    "result": ("bar.results", "section_result", "R"),
    "graph": ("nav.graphs", "section_graph", "G"),
    "layout": ("bar.layouts", "section_layout", "L"),
}
SECTION_ACTIONS = tuple(f"section_{kind}" for kind in SECTION_COMMANDS)
ZOOM_PRESETS = (10, 50, 75, 100, 150, 200, 400, 600, 800, 1000)
ZOOM_COMMANDS = ("fit_layout_page", "fit_graph", "sheet_zoom_in", "sheet_zoom_out",
                 *("sheet_zoom_reset" if level == 100 else f"zoom_{level}" for level in ZOOM_PRESETS))
HIGHLIGHT_COMMANDS = {f"sheet_highlight_{color or 'none'}": color for color in (*HIGHLIGHTS, None)}
NOTE_PAPERS = ("yellow", "red", "blue", "green", "purple", "orange", "steel")
NEW_NOTE_COMMANDS = {f"new_note_{color}": color for color in NOTE_PAPERS}
FAMILY_HIGHLIGHT_COMMANDS = {f"family_highlight_{color or 'none'}": color for color in (*HIGHLIGHTS, None)}
RESULT_TABLE_COMMANDS = tuple(f"result_table_{number}" for number in range(1, 10))
SHEET_STEPS = ("previous_in_section", "next_in_section")
RESULT_STEPS = ("next_result_tab", "previous_result_tab")


@dataclass(frozen=True)
class Submenu:
    label: str
    keys: tuple[str, ...]


# Each section moves as a unit, including its submenus and their existing actions.
CHANGE_SECTIONS = {
    "data": ("format_data_table", Submenu("qt.menu_fill", ("cell_background", "clear_cell_background")),
             "decimal_format", "number_format", "column_width", "conditional_formatting",
             "edit_column_titles", "edit_subcolumn_titles", "variable_properties", "category_order"),
    "result": ("change",),
    "graph": ("change_graph_type", "format_graph",
              Submenu("qt.menu_axes", ("format_axis_x", "format_axis_y", "format_axis_right")),
              Submenu("qt.menu_series", ("format_grouped_bar", "bubble_style", "format_confidence_overlays", "|",
                                         "series_drawing_order", "reverse_series_drawing_order", "|",
                                         "format_legend", "reverse_legend")),
              Submenu("qt.menu_plot", ("plot_insets", "edit_plot_insets", "plot_margins")),
              "graph_style_presets", "batch_figure_styles"),
    "layout": (Submenu("qt.menu_layout", ("edit_layout", "replace_layout_graph", "edit_layout_text",
                                          "layout_clear_background")),),
    "selection": ("edit_selected_table", "layout_position"),
    "format": (Submenu("qt.menu_zoom", ("sheet_zoom_in", "sheet_zoom_out")), Submenu("qt.menu_text", TEXT_MENU)),
    "info": ("info_properties", "note_font", "note_layout"),
}


class ChangeMenu(QMenu):
    """Move the active sheet's controls to the top without rebuilding any submenus."""

    def bind_sections(self):
        actions = iter(self.actions())
        self.sections = {}
        self.separators = []
        for name, items in CHANGE_SECTIONS.items():
            if self.sections:
                self.separators.append(next(actions))
            self.sections[name] = tuple(next(actions) for _ in items)
        self.current = "data"
        self.aboutToShow.connect(self._sync_submenus)

    def _sync_submenus(self):
        for action in self.actions():
            if submenu := action.menu():
                submenu.setEnabled(any(a.isEnabled() and a.isVisible() and not a.isSeparator()
                                       for a in submenu.actions()))

    def prioritize(self, kind):
        if kind not in self.sections:
            kind = "data"
        if self.current == kind:
            return
        self.current = kind
        priority = {"graph": ("graph", "result", "selection", "format"), "info": ("info", "format"),
                    "layout": ("layout", "selection", "format")}.get(kind, (kind,))
        order = [*priority, *(name for name in self.sections if name not in priority)]
        for index, name in enumerate(order):
            if index:
                self.addAction(self.separators[index - 1])
            self.addActions(self.sections[name])


# One level of cascades. The same QActions drive the menus, search, F1 and both bars.
MENU_LAYOUT = (
    ("File", ("new_project", "new_table", "open", "new_from_template", "recover", "close_project", "close_all_projects", "|",
              "save", "save_as", Submenu("qt.menu_save", ("save_copy", "save_template")), "|",
              "page_setup", "print", "print_preview", "|",
              "import", "import_excel", Submenu("qt.menu_sources", ("refresh_source", "source_link", "source_links")), "|",
              "export", "export_options", "export_pdf", "export_batch", "export_report", "export_excel", "|",
              "send_word", "send_powerpoint", "|", "exit")),
    ("Edit", ("undo", "redo", "|", "cut", "copy", "paste", "paste_transpose", "paste_special", "paste_table", "|",
              Submenu("qt.select_cells", ("select_sheet_cells", "select_data_column", "select_data_row", "|",
                                          *FILLED_SELECTION_COMMANDS)),
              "clear_cells", "exclude",
              Submenu("qt.menu_rows", ("move_rows_up", "move_rows_down", "move_rows_first", "move_rows_last", "|",
                                       "sort_rows", "sort_by_x", "sort_by_row_title", "reverse_rows", "|", "reset_row_height")),
              Submenu("qt.menu_delete", ("delete_cells", "delete_rows", "delete_columns", "remove_layout_text")), "|",
              "find_cells", "find_duplicates", "go_to_special_cells", "replace_cells", "find_project", "|",
              "sheet_duplicate", "sheet_delete", Submenu("qt.menu_move_sheet", ("sheet_move_up", "sheet_move_down")),
              "sheet_reorder", "sheet_freeze",
              "sheet_rename", Submenu("qt.sheet_highlight", tuple(HIGHLIGHT_COMMANDS)), "|", "freeze_formula")),
    ("View", (Submenu("qt.zoom", (*ZOOM_COMMANDS[:2], "|", *ZOOM_COMMANDS[2:4], "|", *ZOOM_COMMANDS[4:])),
              "|", "sheet_view", "gallery", "|", "main_toolbar", "navigator", "inspector", "|", "bottom_toolbar", "|",
              "layout_rulers", "layout_page_grid", "row_titles", "|", "restore_alerts", "|",
              Submenu("qt.go_to_section", SECTION_ACTIONS), Submenu("qt.go_to_sheet", SHEET_STEPS),
              Submenu("qt.result_table_menu", (*RESULT_TABLE_COMMANDS, "|", *RESULT_STEPS)), "|",
              "find_sheet", "combined_navigator", "previous_sheet", "next_sheet",
              Submenu("qt.menu_navigation", ("back_sheet", "forward_sheet", "|", "previous_project", "next_project", "|",
                                             "focus_next_pane", "focus_previous_pane")), "|",
              "worksheet_preview",
              Submenu("qt.menu_graph_views", ("analysis_graph", "analysis_tables", "|", "inspect_xy_points",
                                              "select_xy_region", "xy_source_sheet", "explore_dendrogram_branch")),
              Submenu("qt.menu_layout_views", ("layout_go_origin", "layout_objects", "|",
                                               "layout_snap_grid", "layout_snap_objects")),
              Submenu("qt.menu_panes", ("freeze_panes", "unfreeze_panes")), "filter_rows", "clear_row_filter", "|",
              Submenu("qt.menu_theme", ("theme_system", "theme_light", "theme_dark")))),
    ("Insert", ("new_table", "new_info", "analyze", "new_graph", "new_layout", "|",
                "sheet_duplicate", "duplicate_family", "|",
                Submenu("qt.menu_cells", ("insert_cells", "insert_row", "insert_column")),
                "create_numeric_series", "formula", "formula_dependencies", "|",
                Submenu("qt.menu_graphs", ("parallel_coordinates", "waterfall_plot", "dumbbell_plot", "ternary_plot", "ridgeline_plot",
                                           "alluvial_plot", "set_intersections", "calendar_heatmap", "marginal_scatter", "replicate_traces")),
                "place_layout_graph", "insert_layout_text", "pairwise", "compact_letters", "annotations", "shapes", "|",
                "linked_table", "linked_table_selection", "linked_table_move", "|",
                Submenu("qt.character_menu", CHARACTER_COMMANDS), "note_link",
                Submenu("qt.new_note_menu", tuple(NEW_NOTE_COMMANDS)), "sheet_notes")),
    ("Analyze", ("analyze", "change", "recalculate", "|",
                 Submenu("qt.menu_processing", ("select_transform", "xy_transform", "pivot_table")),
                 Submenu("qt.menu_summary", ("descriptive", "missing_patterns", "|", "control_chart", "gage_rr", "process_capability")),
                 Submenu("qt.menu_comparisons", ("ttest", "sign_test", "mann_kendall", "anova", "manova")),
                 Submenu("qt.menu_correlations", ("correlation", "correlation_matrix", "partial_correlation",
                                                  "canonical_correlation", "distance_correlation")),
                 Submenu("qt.menu_multivariate", ("factor_analysis", "permanova", "pcoa", "permanova_factorial",
                                                 "kmedoids", "kmeans_assignment_plot", "lda", "qda", "rda")),
                 Submenu("qt.menu_regression", ("linear", "quantile_regression", "pls_regression",
                                               "ridge_regression", "ridge_logit", "elastic_net", "enet_logit", "huber_regression",
                                               "theil_sen", "nonlinear", "|",
                                               "multinomial", "firth_logit", "hurdle_count")),
                 "survival", Submenu("qt.menu_contingency", ("contingency", "stratified_tables")), "|",
                 "analyze_result", "source_analysis", "change_input", "repeat_analysis", "use_result", "|", "load_example")),
    ("Change", tuple(item for block in CHANGE_SECTIONS.values() for item in (*block, "|"))[:-1]),
    ("Arrange", ("layout_align_edges", "layout_distribute", "layout_align_x", "layout_align_y",
                 "layout_center_page", "layout_equalize", "|",
                 "layout_front", "layout_back", "|",
                 "layout_group", "layout_ungroup", "|", "layout_lock", "layout_duplicate",
                 "layout_position", "|", "nudge", "|", "layout_forward", "layout_backward",
                 "arrange_shapes", "linked_table_move", "new_layout", "edit_layout")),
    ("Family", ("family_gallery", "duplicate_family", Submenu("qt.family_highlight", tuple(FAMILY_HIGHLIGHT_COMMANDS)), "|", "save_family", "family_template",
                "family_print", "family_export_graphs", "family_export_layouts", "|",
                "family_data", "family_info", "family_results", "family_graphs")),
    ("Window", ("previous_project", "next_project", "|", "close_project", "close_all_projects")),
    ("Tools", ("power", "paired_power", "simulate", "monte_carlo", "transpose_xy", "plot_function", "|", "search")),
    ("Settings", ("language", "table_font", "info_defaults", "processes", "recovery_settings")),
    ("Help", ("help_shortcuts", "search", "|", "check_updates", "about")),
)

# Keep the flat registry for shortcut listings and analysis registration checks.
def _commands(items):
    for item in items:
        if isinstance(item, Submenu):
            yield from (key for key in item.keys if key != "|")
        else:
            yield item


MENUS = tuple((name, tuple(_commands(items))) for name, items in MENU_LAYOUT)


# In reading order. Compact groups show icons before moving into More.
GROUPS = (
    ("File", ("new_table", "open"), ("save", "save_as")),
    ("Sheet", ("insert_row", "insert_column", "new_info"), ("insert_cells", "delete_cells", "exclude")),
    ("Undo", ("undo",), ("redo",)),
    ("Clipboard", ("cut", "copy", "paste"), ("paste_special", "paste_table")),
    ("Analysis", ("analyze", "linear", "nonlinear"), ("descriptive", "correlation_matrix", "new_graph", "new_layout", "pairwise")),
    ("Change", ("format_data_table", "change", "cell_background"), ("format_graph", "number_format", "column_width")),
    ("Data", ("formula", "sort_rows"), ("create_numeric_series", "variable_properties")),
    ("Import", ("import",), ("import_excel",)),
    ("Draw", ("shapes",), ("annotations",)),
    ("Write", ("sheet_notes", "insert_layout_text"), ("linked_table", "linked_table_move")),
    ("Text", ("text_size", "text_font", "text_color"),
     ("text_grow", "text_shrink", "text_bold", "text_italic", "text_underline",
      "text_superscript", "text_subscript", "text_align_left", "text_align_center", "text_align_right", "text_restore")),
    ("Export", ("export",), ("export_options",)),
    ("Print", ("print",), ("print_preview",)),
    ("Send", ("send_word",), ("send_powerpoint",)),
    ("Help", ("about",), ("search",)),
)
# Replace whole slots, preserving their width priority. Displaced actions stay in More.
CONTEXT_GROUPS = {
    "graph": {
        "Change": (None, ("change_graph_type", "change", "graph_style_presets"),
                   ("format_graph", "format_legend", "text_graph")),
        "Data": ("qt.menu_axes", ("format_axis_x", "format_axis_y"), ("format_axis_right", "plot_margins")),
        "Import": ("qt.toolbar_fit", ("fit_graph",), ("fit_layout_page",)),
        "Text": ("qt.toolbar_objects", ("draw_select", "draw_line", "draw_arrow", "draw_rectangle", "draw_ellipse"),
                 ("arrange_shapes", "series_drawing_order", "reverse_series_drawing_order", "reverse_legend", "plot_insets")),
    },
    "layout": {
        "Change": (None, ("edit_layout", "layout_position", "layout_objects"),
                   ("place_layout_graph", "replace_layout_graph", "layout_go_origin")),
        "Data": ("qt.toolbar_arrange", ("layout_align_edges", "layout_distribute", "layout_equalize"),
                 ("layout_group", "layout_ungroup", "layout_lock")),
        "Import": ("qt.toolbar_view", ("layout_rulers",), ("layout_page_grid",)),
        "Text": ("qt.toolbar_order", ("layout_front", "layout_forward", "layout_backward", "layout_back"),
                 ("layout_align_x", "layout_align_y", "layout_center_page", "layout_duplicate")),
    },
    "info": {
        "Change": (None, ("info_properties", "note_font"), ("note_link", "note_layout")),
    },
    "result": {
        "Data": ("qt.toolbar_results", ("analysis_graph", "analyze_result"), ("recalculate", "use_result")),
    },
}
OVERFLOW_ORDER = ("Help", "Send", "Print", "Write", "Draw", "Export", "Import", "Data", "Change",
                  "Sheet", "Text", "Undo", "Clipboard", "File", "Analysis")
GROUP_LABELS = {"Data": "qt.toolbar_data", "Draw": "qt.toolbar_draw", "Write": "qt.toolbar_write",
                "Send": "qt.toolbar_send", "Help": "qt.toolbar_help", "Print": "qt.print_title"}

SPLIT_BUTTONS = {
    "new_table": ("createSheet", ("new_table", "new_info", "analyze", "new_graph", "new_layout", "|",
                                  "sheet_duplicate", "duplicate_family")),
    "save": ("saveProject", ("save", "save_as", "save_copy", "save_template")),
    "paste": ("pasteData", ("paste", "paste_transpose", "paste_special", "paste_table")),
    "number_format": ("numberFormat", ("decimal_format", "number_format")),
    "sort_rows": ("sortRows", ("sort_by_x", "sort_by_row_title", "reverse_rows", "|", "sort_rows")),
}

SHORT = {
    "format_data_table": "qt.toolbar_table", "cell_background": "qt.toolbar_fill",
    "number_format": "qt.toolbar_numbers", "column_width": "qt.toolbar_width",
    "sort_rows": "qt.toolbar_sort", "create_numeric_series": "qt.toolbar_series",
    "insert_layout_text": "qt.toolbar_text",
    "change": "qt.toolbar_parameters", "format_graph": "qt.toolbar_format",
    "change_graph_type": "qt.toolbar_type", "graph_style_presets": "qt.toolbar_styles",
    "format_legend": "qt.toolbar_legend", "text_graph": "qt.toolbar_text",
    "fit_graph": "qt.toolbar_graph", "fit_layout_page": "qt.toolbar_page",
    "formula": "qt.toolbar_formula", "variable_properties": "qt.toolbar_properties",
    "import": "qt.toolbar_import_data", "import_excel": "qt.toolbar_excel",
    "shapes": "qt.toolbar_shapes", "annotations": "qt.toolbar_annotate",
    "sheet_notes": "qt.toolbar_note", "linked_table": "qt.toolbar_linked_table",
    "linked_table_move": "qt.toolbar_linked_table_move",
    "export": "qt.toolbar_export_figure", "export_options": "qt.toolbar_export_options",
    "print": "qt.print_title", "print_preview": "qt.toolbar_preview",
    "send_word": "qt.toolbar_word", "send_powerpoint": "qt.toolbar_powerpoint",
    "about": "qt.toolbar_about", "search": "qt.toolbar_search",
}


def note_swatch(color):
    return theme.classic_icon("swatch", "swatch_gray" if color == "steel" else f"swatch_{color}")


def add_highlight_choice(menu, action, color):
    if color is None:
        menu.addSeparator()
    else:
        action.setIcon(theme.classic_icon("swatch", f"swatch_{color}"))
        action.setIconVisibleInMenu(True)
        # An icon would cover the menu's check mark for the active color.
        action.toggled.connect(lambda checked: action.setIconVisibleInMenu(not checked))
    action.setCheckable(True)
    menu.addAction(action)


def _fit_menu_columns(menu, window):
    """Keep a single column and scroll when the menu is taller than the work area."""
    scrolling = "QMenu { menu-scrollable: 1; }"
    if menu.styleSheet() == scrolling:
        menu.setStyleSheet("")
        menu.setMaximumHeight(menu.property("priorMenuHeight"))
    if menu.styleSheet():
        return
    available = window.screen().availableGeometry()
    size = menu.sizeHint()
    # The size hint may already account for wrapping into two or more columns.
    if menu.columnCount() > 1 or size.width() > available.width() or size.height() > available.height():
        menu.setProperty("priorMenuHeight", menu.maximumHeight())
        menu.setStyleSheet(scrolling)
        menu.setMaximumHeight(min(menu.maximumHeight(), available.height()))


def _add_command(window, menu, key):
    if key == "|":
        return menu.addSeparator()
    action = window.actions[key]
    if key in NEW_NOTE_COMMANDS:
        action.setIcon(note_swatch(NEW_NOTE_COMMANDS[key]))
        action.setIconVisibleInMenu(True)
    elif key in FAMILY_HIGHLIGHT_COMMANDS or key in HIGHLIGHT_COMMANDS:
        color = FAMILY_HIGHLIGHT_COMMANDS[key] if key in FAMILY_HIGHLIGHT_COMMANDS else HIGHLIGHT_COMMANDS[key]
        add_highlight_choice(menu, action, color)
        return action
    else:
        action.setIconVisibleInMenu(False)
    menu.addAction(action)
    return action


def _add_submenu(window, parent, group):
    menu = parent.addMenu(qt(group.label))
    menu.setObjectName(group.label)
    for key in group.keys:
        action = _add_command(window, menu, key)
        if key == "|" and group.label == "qt.result_table_menu":
            window.result_table_separator = action
    if group.label == "qt.go_to_sheet":
        window.sheet_menu = menu
        menu.aboutToShow.connect(window.populate_sheet_menu)
    elif group.label == "qt.result_table_menu":
        window.result_table_menu = menu
    elif group.label == "qt.zoom":
        window.zoom_menu = menu
    elif group.label == "qt.character_menu":
        window.character_menu = menu
    elif group.label == "qt.new_note_menu":
        window.new_note_menu = menu
    elif group.label == "qt.family_highlight":
        window.family_highlight_menu = menu
    elif group.label == "qt.sheet_highlight":
        window.sheet_highlight_menu = menu
    elif group.label == "qt.select_cells":
        window.cell_selection_menu = menu
    menu.aboutToShow.connect(lambda: _fit_menu_columns(menu, window))


def command_submenu(window, parent, label):
    """Find a cascade by its language-independent key in the actual menu bar."""
    menu = window.command_menus[parent]
    return next(child for item in menu.actions() if (child := item.menu()) and child.objectName() == label)


def menu_title(name):
    if name == "Window":
        return qt("qt.window_menu")
    if name == "Help":
        return qt("qt.toolbar_help")
    return tr("theme.settings") if name == "Settings" else ui(name)


def build_menus(window):
    bar = window.menuBar()
    bar.setNativeMenuBar(False)
    menus = {}
    for name, items in MENU_LAYOUT:
        title = menu_title(name)
        if name == "Change":
            menu = ChangeMenu(title, bar)
            bar.addMenu(menu)
        else:
            menu = bar.addMenu(title)
        menus[name] = menu
        if name == "Window":
            menu.setToolTipsVisible(True)
            menu.aboutToShow.connect(window.populate_window_menu)
        menu.aboutToShow.connect(lambda menu=menu: _fit_menu_columns(menu, window))
        for item in items:
            if isinstance(item, Submenu):
                _add_submenu(window, menu, item)
            else:
                _add_command(window, menu, item)
    menus["Change"].bind_sections()
    return menus


@dataclass
class ToolbarGroup:
    name: str
    widget: QWidget
    divider: QFrame | None
    menu: QMenu
    grid: QGridLayout
    captioned: tuple[QToolButton, ...]
    buttons: dict[str, QToolButton]

    def hide(self):
        self.widget.hide()
        if self.divider is not None:
            self.divider.hide()


class ClassicToolbar(QFrame):
    def __init__(self, actions, text_format, parent=None):
        super().__init__(parent)
        self.setObjectName("classicToolbar")
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.actions = actions
        self._context = None
        self._overflow_menus = ()
        self._alternates = {kind: {} for kind in CONTEXT_GROUPS}
        self._displaced = {kind: [] for kind in CONTEXT_GROUPS}
        self.text_controls = text_format.toolbar_controls = ToolbarTextControls(text_format)
        self.fields = {"text_font": self.text_controls.font, "text_size": self.text_controls.size}
        layout = QHBoxLayout(self)
        layout.setContentsMargins(5, 2, 5, 2)
        layout.setSpacing(1)
        self._base = []
        for title, first, second in GROUPS:
            group = self._add_group(title, first, second)
            self._base.append(group)
            for kind, slots in CONTEXT_GROUPS.items():
                if title not in slots:
                    continue
                label, top, bottom = slots[title]
                alternate = self._add_group(title, top, bottom, label, context=kind)
                alternate.hide()
                self._alternates[kind][title] = alternate
                other = QMenu(qt("qt.toolbar_table") if title == "Change" else group.menu.title(), self)
                apply_group_menu_icon(other, title, kind, displaced=True)
                for key in first + second:
                    if key not in alternate.buttons:
                        other.addAction(actions[key])
                self._displaced[kind].append(other)
        self.groups = self._base
        self._base_buttons = {key: button for group in self._base for key, button in group.buttons.items()}
        self.buttons = self._base_buttons
        self.overflow = QToolButton()
        self.overflow.setObjectName("moreCommands")
        self.overflow.setText(tr("theme.more"))
        self.overflow.setToolTip(qt("qt.toolbar_more_tip"))
        self.overflow.setAccessibleName(tr("theme.more"))
        self.overflow.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        overflow_menu = QMenu(self.overflow)
        configure_overflow_button(self.overflow, overflow_menu)
        self.overflow.setMenu(overflow_menu)
        layout.addWidget(self.overflow, alignment=Qt.AlignmentFlag.AlignVCenter)
        self.overflow.hide()
        layout.addStretch()

    def sizeHint(self):
        # Keep both rows stable when the taller font controls move into More.
        hint = super().sizeHint()
        margins = self.layout().contentsMargins()
        height = max((g.widget.sizeHint().height() for g in self._base), default=0)
        hint.setHeight(max(hint.height(), height + margins.top() + margins.bottom()))
        return hint

    def _close_overflow_menu(self):
        menu = self.overflow.menu()
        if menu is None:
            return
        for action in menu.actions():
            submenu = action.menu()
            if submenu is not None and submenu.isVisible():
                submenu.close()
        if menu.isVisible():
            menu.close()

    def set_sheet_context(self, kind):
        kind = kind if kind in self._alternates else None
        if self._context == kind:
            return
        self._close_overflow_menu()
        self._context = kind
        replacements = self._alternates.get(kind, {})
        groups = [replacements.get(group.name, group) for group in self._base]
        for old, new in zip(self.groups, groups):
            if old is not new:
                old.hide()
        self.groups = groups
        self.buttons = self._base_buttons.copy()
        for group in replacements.values():
            self.buttons.update(group.buttons)
        self._fit()

    def _add_group(self, title, first, second, caption=None, *, context=None):
        divider = None
        if self._base:
            divider = QFrame()
            divider.setFrameShape(QFrame.Shape.VLine)
            divider.setObjectName("classicDivider")
            self.layout().addWidget(divider)
        group = QWidget()
        group.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
        column = QVBoxLayout(group)
        column.setContentsMargins(1, 0, 1, 0)
        column.setSpacing(1)
        caption = caption or GROUP_LABELS.get(title)
        label = QLabel(qt(caption) if caption else ui(title))
        label.setObjectName("classicGroup")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        column.addWidget(label)
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(1)
        grid.setVerticalSpacing(1)
        column.addLayout(grid)
        buttons = {key: self._button(key) for key in first + second if key not in self.fields}
        if title == "Analysis":
            # The wide Analyze button spans the first three icons on the second row.
            span = len(second) - len(first) + 1
            grid.addWidget(buttons[first[0]], 0, 0, 1, span)
            for position, key in enumerate(first[1:], span):
                grid.addWidget(buttons[key], 0, position, Qt.AlignmentFlag.AlignCenter)
            for position, key in enumerate(second):
                grid.addWidget(buttons[key], 1, position, Qt.AlignmentFlag.AlignCenter)
        elif "text_font" in first:
            top = QHBoxLayout()
            top.setSpacing(2)
            for key in first:
                top.addWidget(self.fields[key] if key in self.fields else buttons[key])
            grid.addLayout(top, 0, 0, 1, len(second))
            for position, key in enumerate(second):
                grid.addWidget(buttons[key], 1, position, Qt.AlignmentFlag.AlignCenter)
        else:
            for line, keys in enumerate((first, second)):
                for position, key in enumerate(keys):
                    grid.addWidget(buttons[key], line, position, Qt.AlignmentFlag.AlignCenter)
        menu = QMenu(label.text(), self)
        apply_group_menu_icon(menu, title, context)
        for key in first + second:
            menu.addAction(self.actions[key])
        captioned = tuple(buttons[key] for key in first + second if key in SHORT)
        self.layout().addWidget(group)
        return ToolbarGroup(title, group, divider, menu, grid, captioned, buttons)

    @staticmethod
    def _sync_tooltip(button, action):
        name = action.text().replace("&&", "\0").replace("&", "").replace("\0", "&")
        tip = action.toolTip() or name
        shortcut = action.shortcut().toString(QKeySequence.SequenceFormat.NativeText)
        if shortcut and shortcut not in tip:
            tip = f"{tip} ({shortcut})"
        button.setToolTip(tip)
        button.setAccessibleName(name)
        button.setAccessibleDescription(tip)

    def _button(self, key):
        action = self.actions[key]
        if key in SHORT:
            action.setIconText(qt(SHORT[key]))
        if key in TOOLBAR_ART:
            action.setIcon(theme.classic_icon(key, toolbar=True))
        elif key == "analyze":
            action.setIcon(theme.classic_icon("analyze", "on_accent"))
        elif key in TEXT_ICONS:
            action.setIcon(theme.classic_icon(TEXT_ICONS[key]))
        button = QToolButton(self)
        button.setDefaultAction(action)
        button.setIconSize(theme.icon_size(16))
        button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        button.setMinimumHeight(24)
        if key == "analyze":
            button.setObjectName("primary")
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        if key in SPLIT_BUTTONS:
            # The main half always triggers the existing action, without opening the menu.
            name, items = SPLIT_BUTTONS[key]
            button.setObjectName(name)
            button.setProperty("splitButton", True)
            menu = QMenu(button)
            for item in items:
                if item == "|":
                    menu.addSeparator()
                else:
                    menu.addAction(self.actions[item])
            button.setMenu(menu)
            button.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        elif action.menu() is not None:
            button.setProperty("hasChoices", True)
            button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self._sync_tooltip(button, action)
        action.changed.connect(lambda: self._sync_tooltip(button, action))
        return button

    @staticmethod
    def _group_width(group, captions):
        style = (Qt.ToolButtonStyle.ToolButtonTextBesideIcon if captions
                 else Qt.ToolButtonStyle.ToolButtonIconOnly)
        for button in group.captioned:
            button.setToolButtonStyle(style)
            group.grid.setAlignment(button, Qt.AlignmentFlag.AlignLeft if captions else Qt.AlignmentFlag.AlignCenter)
        group.grid.invalidate()
        layout = group.widget.layout()
        layout.invalidate()
        return layout.sizeHint().width()

    def _measure_groups(self, names):
        # Fit all icons first. Spend spare width on complete pairs of captions, never a partial label.
        widths = {g.name: self._group_width(g, False) for g in self.groups}
        spare = self.width() - self._content_width(names, widths)
        # Label the narrow, two-button groups first, then the wider grids.
        for group in sorted(self.groups, key=lambda g: len(g.captioned)):
            if spare <= 0:
                break
            if not group.captioned:
                continue
            expanded = self._group_width(group, True)
            extra = expanded - widths[group.name]
            if extra <= spare:
                spare -= extra
                widths[group.name] = expanded
            else:
                self._group_width(group, False)
        return widths

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if event.oldSize().width() != event.size().width():
            self._close_overflow_menu()
            self._fit()

    def showEvent(self, event):
        super().showEvent(event)
        self._fit()

    def _fit(self):
        names = {group.name for group in self.groups}
        widths = self._measure_groups(names)
        for name in OVERFLOW_ORDER:
            if self._content_width(names, widths) <= self.width():
                break
            names.remove(name)

        menu = self.overflow.menu()
        target_menus = []
        first = True
        for group in self.groups:
            visible = group.name in names
            group.widget.setFixedWidth(widths[group.name])
            group.widget.setVisible(visible)
            if group.divider is not None:
                group.divider.setVisible(visible and not first)
            if visible:
                first = False
            else:
                target_menus.append(group.menu)
        target_menus.extend(self._displaced.get(self._context, ()))
        target = tuple(target_menus)
        if target != self._overflow_menus:
            self._close_overflow_menu()
            menu.clear()
            for submenu in target:
                menu.addMenu(submenu)
            self._overflow_menus = target
        self.overflow.setVisible(bool(target))
        self.layout().invalidate()
        self.layout().activate()

    def _content_width(self, names, widths):
        layout = self.layout()
        margins = layout.contentsMargins()
        groups = [group for group in self.groups if group.name in names]
        width = margins.left() + margins.right()
        for index, group in enumerate(groups):
            width += widths[group.name] + layout.spacing()
            if index:
                width += group.divider.sizeHint().width() + layout.spacing()
        if self._context or len(groups) < len(self.groups):
            width += self.overflow.sizeHint().width() + layout.spacing()
        return width
