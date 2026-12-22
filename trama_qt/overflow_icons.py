"""Semantic vector icons and local styling for the Classica toolbar overflow menu."""

from PySide6.QtCore import Qt

from . import theme


OVERFLOW_BUTTON_ICON = "overflow_more"

# Language- and state-independent icons for every base toolbar group in GROUPS.
BASE_GROUP_ICONS = {
    "File": "open",
    "Sheet": "insert_cells",
    "Undo": "undo",
    "Clipboard": "paste",
    "Analysis": "group_analysis",
    "Change": "change",
    "Data": "formula",
    "Import": "import",
    "Draw": "shapes",
    "Write": "draw",
    "Text": "group_text",
    "Export": "export",
    "Print": "print",
    "Send": "group_send",
    "Help": "about",
}

# Context-specific icons for every replacement slot in CONTEXT_GROUPS.
CONTEXT_GROUP_ICONS = {
    ("graph", "Change"): "format_graph",
    ("graph", "Data"): "group_axes",
    ("graph", "Import"): "fit_graph",
    ("graph", "Text"): "arrange_shapes",
    ("layout", "Change"): "edit_layout",
    ("layout", "Data"): "layout_align_edges",
    ("layout", "Import"): "layout_rulers",
    ("layout", "Text"): "layout_front",
    ("info", "Change"): "note_layout",
    ("result", "Data"): "analyze_result",
}

# Displaced base groups appended at the bottom of More/Altro when a context replaces their slots.
DISPLACED_GROUP_ICONS = {
    "Change": "format_data_table",
    "Data": "formula",
    "Import": "import",
    "Text": "group_text",
}

# Scoped exclusively to the overflow menu so global menu styles and colors stay untouched.
OVERFLOW_MENU_STYLE = (
    "QMenu#overflowMenu::item { padding: 4px 24px 4px 22px; }"
    "QMenu#overflowMenu::icon { left: 7px; }"
)


def group_icon_key(name, context=None, *, displaced=False):
    """Return the toolbar_icons key representing a toolbar group by semantic role."""
    if displaced:
        return DISPLACED_GROUP_ICONS.get(name, BASE_GROUP_ICONS[name])
    if context is not None and (context, name) in CONTEXT_GROUP_ICONS:
        return CONTEXT_GROUP_ICONS[(context, name)]
    return BASE_GROUP_ICONS[name]


def group_icon(name, context=None, *, displaced=False):
    """Return the theme-aware vector icon for a toolbar group in More/Altro."""
    return theme.classic_icon(group_icon_key(name, context, displaced=displaced), toolbar=True)


def overflow_button_icon():
    """Return the original vector pictogram for the More/Altro button (without duplicating its arrow)."""
    return theme.classic_icon(OVERFLOW_BUTTON_ICON, toolbar=True)


def apply_group_menu_icon(menu, name, context=None, *, displaced=False):
    """Attach the group's semantic icon to its submenu entry without touching shared leaf QActions."""
    menu.setIcon(group_icon(name, context, displaced=displaced))
    menu.menuAction().setIconVisibleInMenu(True)


def configure_overflow_button(button, menu):
    """Configure the More/Altro button with its icon alongside the label and scoped overflow menu margins."""
    button.setIcon(overflow_button_icon())
    button.setIconSize(theme.icon_size(16))
    button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    button.setMinimumHeight(24)
    if tip := button.toolTip():
        button.setAccessibleDescription(tip)
    menu.setObjectName("overflowMenu")
    menu.setStyleSheet(OVERFLOW_MENU_STYLE)
