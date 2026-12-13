"""What the Qt gallery lists: graphs and layouts of a project, their state, and the literal search.

Nothing here draws or calculates. It only reads the confirmed results of ``Project`` (and never changes
them), so scanning a project for the gallery cannot start a calculation or mark the project as modified.
"""
from dataclasses import dataclass
import unicodedata

from analisi.workbench import GRAPH_METHODS
from analisi.paired_graphs import paired_plot_options
from analisi.rank_graphs import rank_plot_options

from .project import run_view

GRAPH, LAYOUT = "graph", "layout"
READY, PENDING, STALE, ERROR = "ready", "pending", "stale", "error"
KINDS = (None, GRAPH, LAYOUT)  # The views of the gallery: all, graphs, layouts.


@dataclass(frozen=True, eq=False)
class Entry:
    """One card. ``ref`` is the reference the workbench navigates with, e.g. ``("graph", 0)``."""
    ref: tuple
    name: str
    kind: str
    state: str
    detail: str = ""
    ordinal: int = 0  # Position among the sheets that share the name; 0 when the name is unique.
    total: int = 1
    panels: int = 0
    folded: str = ""
    refs: tuple = ()  # Confirmed objects a preview depends on; compared by identity to notice a recalculation.
    sig: tuple = ()  # Style and layout settings a preview depends on.

    @property
    def previewable(self):
        return self.state in (READY, STALE)


def fold(text):
    """Text for comparing: accents removed, case folded, white space collapsed. ``$`` and other characters
    stay literal."""
    text = unicodedata.normalize("NFKD", str(text))
    text = "".join(char for char in text if not unicodedata.combining(char))
    return " ".join(text.casefold().split())


def graph_runs(project):
    """``(index, run)`` of every graph sheet, as the navigator lists them."""
    return [(index, run) for index, run in enumerate(project.runs)
            if not project.sheet_state(("graph", index)).get("hidden")
            and (run_view(run.method) == "graph" or run.method in GRAPH_METHODS
            or (run.result is None and paired_plot_options(run.method, run.options))
            or (run.result is None and rank_plot_options(run.method, run.options))
            or (run.result is not None and run.result.figure is not None and run_view(run.method) == "result"))]


def layout_refs(project):
    """References of every layout sheet: the project's layouts, then layouts imported with their drawing."""
    return ([("layout", index) for index in range(len(project.layouts))]
            + [("saved-layout", index) for index, run in enumerate(project.runs)
               if run_view(run.method) == "saved-layout"
               and not project.sheet_state(("saved-layout", index)).get("hidden")])


def _state(runs, expected):
    errors = [run.calculation_error for run in runs if run.calculation_error]
    if len(runs) < expected or any(run.result is None or run.result.figure is None for run in runs):
        return (ERROR, errors[0]) if errors else (PENDING, "")
    if errors:
        return STALE, errors[0]
    return READY, ""


def describe(project, ref):
    """The card of one sheet, or None when the reference no longer names a graph or a layout."""
    kind, key = ref
    try:
        if kind == "graph" or kind == "saved-layout":
            run = project.runs[key]
            runs, name, expected, extra = [run], project.sheet_title(ref), 1, ()
        elif kind == "layout":
            layout = project.layouts[key]
            runs, name, expected = project.layout_runs(layout), layout.name, len(layout.panels)
            extra = (layout.columns, tuple(layout.panels), layout.paper, layout.background,
                     layout.panel_size, layout.axis_alignment, layout.arrangement, layout.graph_links)
        else:
            return None
    except (IndexError, TypeError):
        return None
    required = sum(panel is not None for panel in layout.panels) if kind == "layout" else expected
    state, detail = _state(runs, required)
    figures = tuple(run.result.figure if run.result is not None else None for run in runs)
    if kind == "layout" and layout.graph_links:
        views = tuple(project.linked_graph_views.get(link) for _, link in layout.graph_links)
        figures += tuple(view.figure if view is not None else None for view in views)
        if problems := project.layout_link_issues(layout):
            if state == READY:
                state, detail = STALE, problems[0]
    return Entry(tuple(ref), name, GRAPH if kind == "graph" else LAYOUT, state, detail,
                 panels=expected if kind == "layout" else 0, folded=fold(name),
                 refs=tuple(run.result for run in runs) + figures,
                 sig=tuple(repr(run.style) for run in runs) + extra)


def catalog(project):
    """Every graph, then every layout, in the order of the navigator."""
    refs = sorted((("graph", index) for index, _ in graph_runs(project)), key=project.sheet_position)
    refs.extend(sorted(layout_refs(project), key=project.sheet_position))
    entries = [entry for entry in (describe(project, ref) for ref in refs) if entry is not None]
    totals, seen = {}, {}
    for entry in entries:
        totals[entry.name] = totals.get(entry.name, 0) + 1
    result = []
    for entry in entries:
        seen[entry.name] = seen.get(entry.name, 0) + 1
        if totals[entry.name] > 1:
            entry = _numbered(entry, seen[entry.name], totals[entry.name])
        result.append(entry)
    return result


def _numbered(entry, ordinal, total):
    values = {name: getattr(entry, name) for name in entry.__dataclass_fields__}
    values.update(ordinal=ordinal, total=total)
    return Entry(**values)


def visible(entries, kind=None, text=""):
    """The entries of a view that contain the search text. The match is literal, never a pattern."""
    query = fold(text)
    return [entry for entry in entries
            if (kind is None or entry.kind == kind) and (not query or query in entry.folded)]
