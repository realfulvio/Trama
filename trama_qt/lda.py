"""Linear discriminant analysis in the Classic Qt window: from a point of the linked graph, or a row of the result
tables, to its worksheet row.

The scores hold two sources: the used rows belong to the worksheet of the model, the new cases to the second worksheet
of the recipe. The column ``Set`` of the scores, and the table for the other sheets, says which one, so row 3 of one is
never opened in the other. A click on a point rings it and describes it in the banner; a double click, or Show source
row, selects its row, found by identity as in the principal coordinates (``pcoa``). Nothing here fits or recalculates.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel

from analisi import lda as engine
from analisi import lda_plot as plot, qda, qda_plot, rda
from analisi.i18n import tr
from analisi.pcoa_plot import nearest

from .pcoa import _current_row, _parent, select_row

OWN_TABLES = (engine.APPARENT, engine.CROSS)  # rows of the worksheet of the model


def _source_sheet(parent, table, kind=None):
    """The title of the worksheet that holds a row of ``table`` (``kind`` is its Set, in the scores), or None."""
    if table == engine.EXTERNAL or kind == engine.NEW:
        return engine.sheet_title(parent.options)
    if (table in OWN_TABLES or kind == engine.TRAINING) and parent.source is None:
        return parent.title  # an analysis of a result table has no worksheet row to open
    return None


def show_source_row(window, run, table, position):
    """Select the worksheet row of row ``position`` of result sheet ``table`` of the analysis (or of its graph)."""
    if position is None:
        window.status(tr("lda.select.none"))
        return False
    parent, _ = _parent_analysis(window, run)
    result = getattr(parent, "result", None) if parent is not None else None
    if result is None or getattr(parent, "calculation_error", None) or window.project.frozen(parent):
        window.status(tr("lda.select.stale"))
        return False
    frame = (result.tables or {}).get(table)
    if frame is None or "Source row" not in frame.columns:
        window.status(tr("lda.select.no_source"))
        return False
    if not 0 <= position < len(frame):
        window.status(tr("lda.select.stale"))
        return False
    title = _source_sheet(parent, table, frame["Set"].iloc[position] if "Set" in frame.columns else None)
    if title is None:
        window.status(tr("lda.select.no_source"))
        return False
    return select_row(window, title, _current_row(window, title, frame["Row identity"].iloc[position] or None,
                                                  frame["Source row"].iloc[position]))


def _parent_analysis(window, run):
    return (run, run.title) if run.method in (engine.METHOD, qda.METHOD, rda.METHOD) else _parent(window, run)


def _describe(meta, index, parent):
    training = bool(meta["training"][index])
    sheet = _source_sheet(parent, engine.SCORES, engine.TRAINING if training else engine.NEW) if parent else None
    x_name, y_name = meta.get("axes", (engine.axis_name(1), engine.axis_name(2)))
    values = f"{x_name} = {float(meta['x'][index])!r}"
    if meta["plane"]:
        values += f", {y_name} = {float(meta['y'][index])!r}"
    return tr("lda.select.training" if training else "lda.select.new", row=int(meta["rows"][index]),
              sheet=sheet or "–", name=meta["names"][index] or "–", observed=meta["observed"][index],
              predicted=meta["predicted"][index], values=values)


def attach_graph_interactions(window, page, canvas, run):
    """Click selects a point (ring + banner); double click or Show source row selects its worksheet row."""
    figure = canvas.figure
    meta = getattr(figure, plot.ATTR_DATA, None)
    if not meta or not figure.axes:
        return
    axes, (parent, _) = figure.axes[0], _parent_analysis(window, run)
    source_table = qda.POINTS if run.method == qda_plot.METHOD else engine.SCORES
    banner = QLabel(tr("lda.select.hint"))
    banner.setObjectName("infoBanner")
    banner.setWordWrap(True)
    banner.setTextFormat(Qt.TextFormat.PlainText)
    page.add(banner, 0)
    page.lda_banner = banner
    page.lda_selected = None

    def select(index, redraw=True):
        page.lda_selected = index
        plot.highlight(figure, index)
        banner.setText(_describe(meta, index, parent) if index is not None else tr("lda.select.hint"))
        canvas.setAccessibleDescription(banner.text())
        if redraw:
            canvas.draw_idle()

    def active():
        return (window.page is page and window.job is None and not window.table_move.active
                and (window.plot_tools is None or not window.plot_tools.mode)
                and not (window.drawing.controller and window.drawing.controller.mode))

    def on_press(event):
        if not active() or event.inaxes is not axes or event.button != 1:
            return
        index = nearest(meta, axes, (event.x, event.y))
        select(index)
        if index is not None and getattr(event, "dblclick", False):
            show_source_row(window, run, source_table, index)

    page.lda_select = select
    if meta.get("selected") is not None:  # the page is rebuilt: keep the point selected before
        select(meta["selected"], redraw=False)
    page.lda_show_row = lambda: show_source_row(window, run, source_table, page.lda_selected)
    action = getattr(page, "lda_row_action", None)
    if action is not None:
        action.triggered.connect(lambda _checked=False: page.lda_show_row())
    callbacks = canvas.mpl_connect("button_press_event", on_press)
    canvas.destroyed.connect(lambda *_args: canvas.mpl_disconnect(callbacks))


def attach_result_interactions(window, page, results, run):
    """Double click on a row of a table with one row per observation (or Show source row) selects its row."""
    titles = list(run.result.tables)

    def open_row(position):
        view = results.tabs.widget(position)
        index = view.currentIndex() if view is not None else None
        return show_source_row(window, run, titles[position], index.row() if index is not None and index.isValid()
                               else None)

    page.lda_row_action.triggered.connect(lambda _checked=False: open_row(results.tabs.currentIndex()))
    for position in range(results.tabs.count()):
        view = results.tabs.widget(position)
        if view is not None and hasattr(view, "doubleClicked"):
            view.doubleClicked.connect(lambda _index, position=position: open_row(position))


__all__ = ["attach_graph_interactions", "attach_result_interactions", "show_source_row"]
