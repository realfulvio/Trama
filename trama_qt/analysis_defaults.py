"""Worksheet-independent defaults for new Classica Qt analyses."""

from sys import float_info

from analisi import anova_diagnostics as diagnostics, hierarchical_workbench as hierarchy, result_display
from analisi.field_error import FieldError
from analisi.hierarchical_gap import GAP_OPTIONS, check_gap_settings


HIERARCHICAL = "Hierarchical clustering"
ANOVA = "Multifactor ANOVA"
HIERARCHY_FIT = "hierarchical_fit_defaults"
HIERARCHY_OUTPUT = "hierarchical_output_defaults"
HIERARCHY_GRAPHS = "hierarchical_graph_defaults"
ANOVA_DIAGNOSTICS = "anova_diagnostic_defaults"

HIERARCHY_TABS = {
    HIERARCHY_FIT: ("options", "qt.hierarchy.fit_defaults"),
    HIERARCHY_OUTPUT: ("Output", "qt.hierarchy.output_defaults"),
    HIERARCHY_GRAPHS: ("Graph", "qt.hierarchy.graph_defaults"),
}
_FIELDS = {
    HIERARCHY_FIT: ("Direction", "Scale columns", "Scale rows", "Distance", "Linkage", hierarchy.LEAF_ORDERING,
                    *hierarchy.HIERARCHICAL_TABS["Clusters"]),
    HIERARCHY_OUTPUT: (*hierarchy.HIERARCHICAL_TABS["Output"], result_display.DIGITS),
    HIERARCHY_GRAPHS: (*hierarchy.HIERARCHICAL_TABS["Graph"], hierarchy.LINKED_GRAPHS),
    ANOVA_DIAGNOSTICS: (*diagnostics.OPTIONS, diagnostics.LINKED_PLOTS, diagnostics.QQ_SCALE),
}
_MINIMUM_ONE = {"Clusters", "Column clusters", "First label"}
_RANGES = {"Row cut height": (0, float_info.max), "Column cut height": (0, float_info.max),
           "Branch opacity (%)": (0, 100), "Label angle": (-90, 90)}


def _hierarchy_value(field, value):
    spec = hierarchy.HIERARCHICAL_OPTIONS[field]
    if isinstance(spec, tuple):
        return value in spec
    if type(spec) is bool:
        return type(value) is bool
    if type(spec) is int:
        return type(value) is int and value >= (1 if field in _MINIMUM_ONE else 0)
    if type(value) not in (int, float):
        return False
    if field == "Branch width":
        return 0 < value <= 12
    low, high = _RANGES[field]
    return low <= value <= high


def snapshot(section, values):
    """Use the same validation for values read from preferences and confirmed in the dialog."""
    if not isinstance(values, dict):
        return {}
    selected = {field: values[field] for field in _FIELDS[section] if field in values}
    if section == ANOVA_DIAGNOSTICS:
        try:
            diagnostics.validate(selected)
        except FieldError:
            return {}
        return selected
    special = (*GAP_OPTIONS, result_display.DIGITS, hierarchy.LINKED_GRAPHS)
    options = {field: value for field, value in selected.items()
               if field not in special and _hierarchy_value(field, value)}
    try:
        gap = {field: selected[field] for field in GAP_OPTIONS if field in selected}
        check_gap_settings(gap)
        options.update(gap)
    except FieldError:
        pass
    if result_display.DIGITS in selected:
        try:
            options.update(result_display.canonical({result_display.DIGITS: selected[result_display.DIGITS]}))
        except FieldError:
            pass
    if hierarchy.LINKED_GRAPHS in selected:
        try:
            requested = {**options, hierarchy.LINKED_GRAPHS: selected[hierarchy.LINKED_GRAPHS]}
            options[hierarchy.LINKED_GRAPHS] = hierarchy.requested_graphs(requested)
        except FieldError:
            pass
    return options


def new_analysis(method, preferences):
    if method == ANOVA:
        return snapshot(ANOVA_DIAGNOSTICS, preferences.get(ANOVA_DIAGNOSTICS))
    options = {}
    for section in HIERARCHY_TABS:
        options.update(snapshot(section, preferences.get(section)))
    axes = hierarchy.DIRECTIONS[options.get("Direction", "Rows")]
    graph = options.get("Graph output")
    has_cut = any(options.get(f"{axis} cut", "No cut") != "No cut" for axis in axes)
    if ((graph in hierarchy.DISTANCE_MAPS and hierarchy.DISTANCE_MAPS[graph] not in axes)
            or (graph == hierarchy.CLUSTERED_DATA_PLOT and not has_cut)):
        options.pop("Graph output")
    return options
