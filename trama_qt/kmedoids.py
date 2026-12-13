"""K-medoids (PAM) in the Classic Qt window: the progress line of the swaps and Show source row from the result tables.

The linked graphs carry a ``cluster_points.ClusterPoints`` on their axes, so a click on a point or a bar, and Show
source row, use the K-means navigation (``cluster_point_navigation``) unchanged. In the result tables a double click on
a row of Medoids, Assignments, Silhouette or Omitted rows, or Show source row, selects its worksheet row by identity:
after the worksheet is sorted (and the analysis has recalculated) it is still the same row, and two rows with equal
values or the same identifier stay apart.
"""
from analisi import kmedoids as engine
from analisi.i18n import active_language, tr

from .cluster_point_navigation import _show_observation_source

def _number(value):
    value = float(value)
    text = str(int(value)) if value.is_integer() and abs(value) < 1e15 else repr(value)
    return text if active_language() == "en" else text.replace(".", ",")


def progress_note(control, options):
    """The worker callback that writes the last BUILD step or SWAP, with its sum and gain, in the status bar."""
    k = options.get(engine.K) if isinstance(options, dict) else None

    def note(phase, step, objective, improvement):
        if phase == engine.BUILD:
            control.describe(tr("kmedoids.progress.build", step=step, k=k, objective=_number(objective)))
        else:
            control.describe(tr("kmedoids.progress.swap", step=step, objective=_number(objective),
                                improvement=_number(improvement)))

    return note


def _table_of(frame):
    """The canonical sheet shown by a result view (identified by its fixed columns)."""
    columns = set(getattr(frame, "columns", ()))
    if "Reason" in columns:
        return engine.OMITTED_SHEET
    if "Medoid source row" in columns:
        return engine.ASSIGNMENTS
    if "Nearest cluster" in columns:
        return engine.SILHOUETTE
    if "Size" in columns and "Source row" in columns:
        return engine.MEDOIDS
    return None


def show_table_row(window, run, table, position):
    """Select the worksheet row of row ``position`` of result sheet ``table``."""
    result = getattr(run, "result", None)
    frame = (result.tables or {}).get(table) if result is not None and table is not None else None
    if frame is None or position is None:
        window.status(tr("kmedoids.select.no_source"))
        return False
    if getattr(run, "calculation_error", None) or window.project.frozen(run):
        window.status(tr("kmedoids.select.stale"))
        return False
    reference = getattr(frame.attrs.get(engine.SOURCE_ATTR), "value", None)
    if reference is None or len(reference.positions) != len(frame) or not 0 <= position < len(frame):
        window.status(tr("kmedoids.select.stale"))
        return False
    _show_observation_source(window, run, reference, position)
    return True


def _view_row(window, run, view):
    model = view.model() if view is not None else None
    frame = getattr(model, "frame", None)
    index = view.currentIndex() if view is not None else None
    table = _table_of(frame)
    if table is None or index is None or not index.isValid():
        window.status(tr("kmedoids.select.no_source"))
        return False
    return show_table_row(window, run, table, index.row())


def attach_result_interactions(window, page, results, run):
    """Double click on a row of Medoids, Assignments, Silhouette or Omitted rows (or Show source row) selects it."""
    page.kmedoids_rows_action.triggered.connect(
        lambda _checked=False: _view_row(window, run, results.tabs.currentWidget()))
    for position in range(results.tabs.count()):
        view = results.tabs.widget(position)
        if view is not None and hasattr(view, "doubleClicked"):
            view.doubleClicked.connect(lambda _index, view=view: _view_row(window, run, view))


__all__ = ["attach_result_interactions", "progress_note", "show_table_row"]
