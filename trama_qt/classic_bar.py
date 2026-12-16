"""The Classica menu and compact two-row toolbar, backed by the window's Qt actions."""

from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QMenu, QSizePolicy, QToolButton, QVBoxLayout, QWidget

from analisi.i18n import tr, ui
from analisi.sheet_metadata import HIGHLIGHTS

from . import theme
from .characters import CHARACTER_COMMANDS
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
    "data": ("bar.data_tables", "data", "D"),
    "info": ("bar.info_sheets", "info", "N"),
    "result": ("bar.results", "result", "R"),
    "graph": ("nav.graphs", "graph", "G"),
    "layout": ("bar.layouts", "layout", "L"),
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


MENUS = (
    ("File", ("new_project", "new_table", "open", "import", "import_excel", "refresh_source", "source_link",
              "source_links", "recover", "|",
              "save", "save_as", "save_copy", "save_template", "new_from_template", "|", "export", "export_options",
              "export_pdf", "export_batch", "export_report", "export_excel", "send_word", "send_powerpoint", "|",
              "print", "print_preview", "page_setup", "|", "close_project", "close_all_projects", "exit")),
    ("Edit", ("undo", "redo", "|", "cut", "copy", "paste", "paste_transpose", "paste_special", "paste_table",
              "|", *SELECTION_COMMANDS, "|", "clear_cells", "delete_cells", "|", "find_cells", "replace_cells", "find_project", "|",
              "exclude", "move_rows_up", "move_rows_down", "move_rows_first", "move_rows_last",
              "sort_rows", "sort_by_x", "sort_by_row_title", "reverse_rows", "reset_row_height",
              "delete_rows", "delete_columns", "remove_layout_text", "|",
              "sheet_duplicate", "sheet_delete", "sheet_move_up", "sheet_move_down", "sheet_reorder", "sheet_freeze",
              "sheet_rename", *HIGHLIGHT_COMMANDS, "|", "freeze_formula")),
    ("View", (*ZOOM_COMMANDS, "|", "sheet_view", "gallery", "|",
              "main_toolbar", "navigator", "inspector", "|", "bottom_toolbar", "|",
              "layout_rulers", "layout_page_grid", "row_titles", "|",
              "restore_alerts", "|", *SECTION_ACTIONS, *SHEET_STEPS, *RESULT_TABLE_COMMANDS, *RESULT_STEPS, "|",
              "find_sheet", "combined_navigator", "previous_sheet", "next_sheet",
              "back_sheet", "forward_sheet", "previous_project", "next_project",
              "focus_next_pane", "focus_previous_pane", "|",
              "worksheet_preview", "analysis_graph", "analysis_tables", "layout_go_origin",
              "inspect_xy_points", "select_xy_region", "xy_source_sheet", "explore_dendrogram_branch", "layout_objects", "|",
              "layout_snap_grid", "layout_snap_objects", "|",
              "freeze_panes", "unfreeze_panes", "|",
              "filter_rows", "clear_row_filter", "|",
              "theme_system", "theme_light", "theme_dark")),
    ("Insert", ("new_table", "new_info", "analyze", "new_graph", "new_layout", "|",
                "sheet_duplicate", "duplicate_family", "|",
                "insert_cells", "insert_row", "insert_column",
                "create_numeric_series", "formula", "formula_dependencies", "|",
                "parallel_coordinates", "waterfall_plot", "dumbbell_plot", "ridgeline_plot",
                "alluvial_plot", "set_intersections", "calendar_heatmap", "replicate_traces",
                "place_layout_graph",
                "insert_layout_text", "pairwise", "compact_letters",
                "annotations", "shapes", "|",
                "linked_table", "linked_table_selection", "linked_table_move", "|",
                *CHARACTER_COMMANDS, "note_link", *NEW_NOTE_COMMANDS, "sheet_notes")),
    ("Analyze", ("analyze", "change", "recalculate", "analyze_result", "kmeans_assignment_plot", "source_analysis", "change_input",
                 "repeat_analysis", "use_result", "|", "select_transform", "xy_transform", "pivot_table", "descriptive", "missing_patterns", "control_chart", "gage_rr", "ttest", "sign_test", "mann_kendall", "anova", "manova", "correlation", "correlation_matrix",
                 "partial_correlation", "canonical_correlation", "distance_correlation", "factor_analysis", "permanova", "pcoa", "permanova_factorial", "kmedoids",
                 "linear", "quantile_regression", "pls_regression", "ridge_regression", "ridge_logit", "elastic_net", "nonlinear", "multinomial", "firth_logit", "hurdle_count", "survival", "contingency", "stratified_tables", "load_example")),
    ("Change", ("format_data_table", "cell_background", "clear_cell_background", "decimal_format", "number_format", "column_width",
                "conditional_formatting", "edit_column_titles", "edit_subcolumn_titles", "|",
                "sheet_zoom_in", "sheet_zoom_out", "|",
                "change", "change_graph_type", "format_graph",
                "format_axis_x", "format_axis_y", "format_axis_right", "format_grouped_bar", "bubble_style",
                "format_confidence_overlays",
                "series_drawing_order", "reverse_series_drawing_order", "format_legend", "reverse_legend",
                "plot_insets", "edit_plot_insets",
                "graph_style_presets", "batch_figure_styles",
                "plot_margins", "edit_layout", "replace_layout_graph", "edit_layout_text", "layout_clear_background",
                "variable_properties", "category_order", "|",
                *TEXT_MENU, "|",
                "info_properties", "note_font", "note_layout")),
    ("Arrange", ("layout_align_edges", "layout_distribute", "layout_align_x", "layout_align_y", "layout_center_page", "layout_equalize", "|",
                 "layout_front", "layout_forward", "layout_backward", "layout_back", "layout_group", "layout_ungroup", "layout_lock", "layout_duplicate", "layout_position", "|",
                 "arrange_shapes", "linked_table_move", "new_layout", "edit_layout")),
    ("Family", ("family_gallery", "duplicate_family", *FAMILY_HIGHLIGHT_COMMANDS, "|", "save_family", "family_template",
                "family_print", "family_export_graphs", "family_export_layouts", "|",
                "family_data", "family_info", "family_results", "family_graphs")),
    ("Tools", ("power", "paired_power", "simulate", "monte_carlo", "transpose_xy", "plot_function", "|", "search")),
    ("Settings", ("language", "table_font", "info_defaults", "processes", "recovery_settings")),
    ("Help", ("help_shortcuts", "search", "|", "check_updates", "about")),
)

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
OVERFLOW_ORDER = ("Help", "Send", "Print", "Write", "Draw", "Export", "Import", "Data", "Change",
                  "Sheet", "Text", "Undo", "Clipboard", "File", "Analysis")
GROUP_LABELS = {"Data": "qt.toolbar_data", "Draw": "qt.toolbar_draw", "Write": "qt.toolbar_write",
                "Send": "qt.toolbar_send", "Help": "qt.toolbar_help", "Print": "qt.print_title"}

SHORT = {
    "change": "qt.toolbar_parameters", "format_graph": "qt.toolbar_format",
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

ICONS = {
    "new_table": "new", "open": "open", "save": "save", "save_as": "saveas",
    "insert_row": "addrow", "insert_column": "addcol", "new_info": "info",
    "exclude": "exclude", "formula": "formula", "undo": "undo", "redo": "redo",
    "cut": "cut", "copy": "copy", "paste_special": "pastespecial", "paste_table": "pastetable", "paste": "paste",
    "linear": "linreg", "nonlinear": "curve", "descriptive": "bars", "correlation_matrix": "heatmap",
    "analyze": "analyze", "change": "params", "format_graph": "format", "import": "import",
    "export": "export", "export_options": "exportopts", "new_layout": "layout",
    "pairwise": "pairwise", "new_graph": "graph", "variable_properties": "data", "shapes": "shapes",
    "annotations": "annotation", "sheet_notes": "annotation", "linked_table": "link", "linked_table_move": "movetable", "print_preview": "result",
    "about": "info", "search": "search",
    **TEXT_ICONS,
}
QT_ICONS = {"print": "printer", "send_word": "file-up", "send_powerpoint": "move-up-right"}
STEPS = {"text_grow": "A+", "text_shrink": "A−"}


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
    """Keep native columns when the full menu fits above the taskbar."""
    scrolling = "QMenu { menu-scrollable: 1; }"
    if menu.styleSheet() == scrolling:
        menu.setStyleSheet("")
        menu.setMaximumHeight(menu.property("priorMenuHeight"))
    if menu.styleSheet():
        return
    available = window.screen().availableGeometry()
    size = menu.sizeHint()
    if size.width() > available.width() or size.height() > available.height():
        menu.setProperty("priorMenuHeight", menu.maximumHeight())
        menu.setStyleSheet(scrolling)
        menu.setMaximumHeight(min(menu.maximumHeight(), available.height()))


def build_menus(window):
    bar = window.menuBar()
    bar.setNativeMenuBar(False)
    menus = {}
    for name, keys in MENUS:
        title = tr("theme.settings") if name == "Settings" else qt("qt.toolbar_help") if name == "Help" else ui(name)
        menu = menus[name] = bar.addMenu(title)
        menu.aboutToShow.connect(lambda menu=menu: _fit_menu_columns(menu, window))
        selection_menu = None
        tables_menu = None
        sections_menu = None
        highlights = None
        new_notes = None
        for key in keys:
            if name == "View" and key in ZOOM_COMMANDS:
                if key == ZOOM_COMMANDS[0]:
                    window.zoom_menu = menu.addMenu(qt("qt.zoom"))
                if key in ("sheet_zoom_in", "zoom_10"):
                    window.zoom_menu.addSeparator()
                window.zoom_menu.addAction(window.actions[key])
            elif key in CHARACTER_COMMANDS:
                if key == CHARACTER_COMMANDS[0]:
                    window.character_menu = menu.addMenu(qt("qt.character_menu"))
                window.character_menu.addAction(window.actions[key])
            elif key in NEW_NOTE_COMMANDS:
                if new_notes is None:
                    new_notes = window.new_note_menu = menu.addMenu(qt("qt.new_note_menu"))
                action = window.actions[key]
                action.setIcon(note_swatch(NEW_NOTE_COMMANDS[key]))
                action.setIconVisibleInMenu(True)
                new_notes.addAction(action)
            elif key in FAMILY_HIGHLIGHT_COMMANDS:
                if highlights is None:
                    highlights = window.family_highlight_menu = menu.addMenu(qt("qt.family_highlight"))
                add_highlight_choice(highlights, window.actions[key], FAMILY_HIGHLIGHT_COMMANDS[key])
            elif key in HIGHLIGHT_COMMANDS:
                if highlights is None:
                    highlights = window.sheet_highlight_menu = menu.addMenu(qt("qt.sheet_highlight"))
                add_highlight_choice(highlights, window.actions[key], HIGHLIGHT_COMMANDS[key])
            elif key in SELECTION_COMMANDS:
                if selection_menu is None:
                    selection_menu = menu.addMenu(qt("qt.select_cells"))
                    window.cell_selection_menu = selection_menu
                if key == "select_filled_down":
                    selection_menu.addSeparator()
                selection_menu.addAction(window.actions[key])
            elif key in SECTION_ACTIONS:
                if sections_menu is None:
                    sections_menu = menu.addMenu(qt("qt.go_to_section"))
                sections_menu.addAction(window.actions[key])
            elif key in SHEET_STEPS:
                if key == SHEET_STEPS[0]:
                    sheets = window.sheet_menu = menu.addMenu(qt("qt.go_to_sheet"))
                    sheets.aboutToShow.connect(window.populate_sheet_menu)
                    sheets.aboutToShow.connect(lambda: _fit_menu_columns(window.sheet_menu, window))
                sheets.addAction(window.actions[key])
            elif key in RESULT_TABLE_COMMANDS:
                if tables_menu is None:
                    tables_menu = window.result_table_menu = menu.addMenu(qt("qt.result_table_menu"))
                    tables_menu.aboutToShow.connect(lambda: _fit_menu_columns(window.result_table_menu, window))
                tables_menu.addAction(window.actions[key])
            elif key in RESULT_STEPS:
                if key == RESULT_STEPS[0]:
                    window.result_table_separator = tables_menu.addSeparator()
                tables_menu.addAction(window.actions[key])
            elif key == "|":
                menu.addSeparator()
            else:
                action = window.actions[key]
                action.setIconVisibleInMenu(False)
                menu.addAction(action)
    return menus


@dataclass
class ToolbarGroup:
    name: str
    widget: QWidget
    divider: QFrame | None
    menu: QMenu
    grid: QGridLayout


class ClassicToolbar(QFrame):
    def __init__(self, actions, text_format, parent=None):
        super().__init__(parent)
        self.setObjectName("classicToolbar")
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.actions = actions
        self.buttons = {}
        self.groups = []
        self.text_controls = text_format.toolbar_controls = ToolbarTextControls(text_format)
        self.fields = {"text_font": self.text_controls.font, "text_size": self.text_controls.size}
        layout = QHBoxLayout(self)
        layout.setContentsMargins(5, 2, 5, 2)
        layout.setSpacing(2)
        for title, first, second in GROUPS:
            self._add_group(title, first, second)
        self.overflow = QToolButton()
        self.overflow.setText(tr("theme.more"))
        self.overflow.setToolTip(qt("qt.toolbar_more_tip"))
        self.overflow.setAccessibleName(tr("theme.more"))
        self.overflow.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.overflow.setMenu(QMenu(self.overflow))
        layout.addWidget(self.overflow, alignment=Qt.AlignmentFlag.AlignVCenter)
        self.overflow.hide()
        layout.addStretch()

    def _add_group(self, title, first, second):
        divider = None
        if self.groups:
            divider = QFrame()
            divider.setFrameShape(QFrame.Shape.VLine)
            divider.setObjectName("classicDivider")
            self.layout().addWidget(divider)
        group = QWidget()
        group.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
        column = QVBoxLayout(group)
        column.setContentsMargins(3, 0, 3, 0)
        column.setSpacing(1)
        label = QLabel(qt(GROUP_LABELS[title]) if title in GROUP_LABELS else ui(title))
        label.setObjectName("classicGroup")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        column.addWidget(label)
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(2)
        grid.setVerticalSpacing(1)
        column.addLayout(grid)
        if title == "Analysis":
            # The wide Analyze button spans the first three icons on the second row.
            span = len(second) - len(first) + 1
            grid.addWidget(self._button(first[0]), 0, 0, 1, span)
            for position, key in enumerate(first[1:], span):
                grid.addWidget(self._button(key), 0, position, Qt.AlignmentFlag.AlignCenter)
            for position, key in enumerate(second):
                grid.addWidget(self._button(key), 1, position, Qt.AlignmentFlag.AlignCenter)
        elif title == "Text":
            top = QHBoxLayout()
            top.setSpacing(2)
            for key in first:
                top.addWidget(self.fields[key] if key in self.fields else self._button(key))
            grid.addLayout(top, 0, 0, 1, len(second))
            for position, key in enumerate(second):
                grid.addWidget(self._button(key), 1, position, Qt.AlignmentFlag.AlignCenter)
        else:
            for line, keys in enumerate((first, second)):
                for position, key in enumerate(keys):
                    alignment = Qt.AlignmentFlag.AlignLeft if key in SHORT or key == "analyze" else Qt.AlignmentFlag.AlignCenter
                    grid.addWidget(self._button(key), line, position, alignment)
        menu = QMenu(label.text(), self)
        for key in first + second:
            menu.addAction(self.actions[key])
        self.groups.append(ToolbarGroup(title, group, divider, menu, grid))
        self.layout().addWidget(group)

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
        if key in STEPS:
            action.setIconText(STEPS[key])
        elif key in SHORT:
            action.setIconText(qt(SHORT[key]))
        has_toolbar_art = key in TOOLBAR_ART
        if has_toolbar_art:
            action.setIcon(theme.classic_icon(key, toolbar=True))
        elif key in ICONS:
            action.setIcon(theme.classic_icon(ICONS[key], "on_accent" if key == "analyze" else None))
        elif key in QT_ICONS:
            action.setIcon(theme.icon(QT_ICONS[key]))
        button = QToolButton(self)
        button.setDefaultAction(action)
        button.setIconSize(theme.icon_size(16 if has_toolbar_art else 14))
        button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        button.setMinimumHeight(24)
        if key == "analyze":
            button.setObjectName("primary")
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        if key in STEPS:
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        if key == "new_table":
            # Keep the one-click table action and offer related commands on the arrow only.
            button.setObjectName("createSheet")
            menu = QMenu(button)
            for item in ("new_table", "new_info", "analyze", "new_graph", "new_layout", "|",
                         "sheet_duplicate", "duplicate_family"):
                if item == "|":
                    menu.addSeparator()
                else:
                    menu.addAction(self.actions[item])
            button.setMenu(menu)
            button.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        elif key == "number_format":
            button.setObjectName("numberFormat")
            menu = QMenu(button)
            menu.addAction(self.actions["decimal_format"])
            menu.addAction(action)
            button.setMenu(menu)
            button.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        elif key == "sort_rows":
            menu = QMenu(button)
            for command in ("sort_by_x", "sort_by_row_title", "reverse_rows"):
                menu.addAction(self.actions[command])
            menu.addSeparator()
            menu.addAction(action)
            button.setMenu(menu)
            button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self._sync_tooltip(button, action)
        action.changed.connect(lambda: self._sync_tooltip(button, action))
        self.buttons[key] = button
        return button

    def _measure_groups(self, captions):
        # Compact the gaps along with the captions, keeping all button hit areas unchanged.
        self.layout().setSpacing(2 if captions else 1)
        inset = 3 if captions else 1
        style = (Qt.ToolButtonStyle.ToolButtonTextBesideIcon if captions
                 else Qt.ToolButtonStyle.ToolButtonIconOnly)
        for key in SHORT:
            self.buttons[key].setToolButtonStyle(style)
        widths = {}
        for group in self.groups:
            group.grid.setHorizontalSpacing(2 if captions else 1)
            group.grid.invalidate()
            layout = group.widget.layout()
            layout.setContentsMargins(inset, 0, inset, 0)
            layout.invalidate()
            widths[group.name] = layout.sizeHint().width()
        return widths

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if event.oldSize().width() != event.size().width():
            self._fit()

    def showEvent(self, event):
        super().showEvent(event)
        self._fit()

    def _fit(self):
        names = {group.name for group in self.groups}
        widths = self._measure_groups(captions=True)
        if self._content_width(names, widths) > self.width():
            widths = self._measure_groups(captions=False)
        hidden = []
        for name in OVERFLOW_ORDER:
            if self._content_width(names, widths) <= self.width():
                break
            names.remove(name)
            hidden.append(name)
        # Bring groups back in priority order and stop at the first that does not fit, so a smaller
        # low-priority group (Send) never takes the place of a more important one (Export).
        for name in reversed(hidden):
            if self._content_width(names | {name}, widths) > self.width():
                break
            names.add(name)

        menu = self.overflow.menu()
        menu.clear()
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
                menu.addMenu(group.menu)
        self.overflow.setVisible(not menu.isEmpty())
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
        if len(groups) < len(self.groups):
            width += self.overflow.sizeHint().width() + layout.spacing()
        return width
