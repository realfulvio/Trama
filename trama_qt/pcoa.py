"""Principal coordinates and PERMDISP in the Classic Qt window: from a point of a linked graph, or a row of the result
tables, to its worksheet row.

A click on a point of the ordination or of the dispersion graph selects it (a ring on the graph; its row, identifier,
group and values in the banner); a double click, or Show source rows, selects its worksheet row. The row is found by its
identity, not by its place or its label: after the worksheet is reordered (and the analysis has recalculated) the
selection still names the same row, and two rows with the same identifier stay apart. On the ordination graph Axes and
segments… opens the options of the graph (Change), which redraw it from the sheet without a new ordination. In the result
tables a double click, or Show source rows, opens the row of the current table row (coordinates, distances, omitted).
"""
import pandas as pd
from PySide6.QtCore import QItemSelectionModel, Qt
from PySide6.QtWidgets import QAbstractItemView, QLabel

from analisi import pcoa as engine
from analisi import pcoa_plot as plot
from analisi.i18n import tr
from analisi.worksheet_row_identity import current_spans, rows_of


def _parent(window, run):
    """(the analysis run, the title of its worksheet) of a graph or of the analysis itself."""
    if run.method == engine.METHOD:
        return run, run.title
    source = getattr(run, "source", None)
    if source is None:
        return None, None
    parent = next((other for other in window.project.runs if other.uid == source.analysis_id), None)
    return parent, (parent.title if parent is not None else None)


def select_row(window, title, row):
    """Select worksheet row ``row`` (0-based, current position) of ``title``; a status line says what was done."""
    project = window.project
    dataset = project.tables.get(title) if project is not None else None
    if dataset is None or row is None or not 0 <= row < len(dataset.raw):
        window.status(tr("pcoa.select.missing", sheet=title))
        return False
    row_filter = getattr(window, "row_filter", None)
    if row_filter is not None:
        mask = row_filter.active_mask(project, dataset)
        if mask is not None and not (row < len(mask) and bool(mask[row])):
            window.status(tr("pcoa.select.hidden"))
            return False
    if getattr(window, "selected", None) != ("data", title) or getattr(window, "sheet", None) is None:
        window.show_sheet("data", title)
    sheet = getattr(window, "sheet", None)
    if sheet is None:
        window.status(tr("pcoa.select.missing", sheet=title))
        return False
    model = sheet.model()
    selections = sheet.selectionModel()
    first = model.index(row, min(1, max(0, model.columnCount() - 1)))
    selections.select(first, QItemSelectionModel.SelectionFlag.ClearAndSelect
                      | QItemSelectionModel.SelectionFlag.Rows)
    selections.setCurrentIndex(first, QItemSelectionModel.SelectionFlag.NoUpdate)
    sheet.scrollTo(first, QAbstractItemView.ScrollHint.PositionAtCenter)
    window.cell_changed(sheet.currentIndex())
    sheet.setFocus()
    window.status(tr("pcoa.select.done", sheet=title))
    return True


def _current_row(window, title, token, source_row):
    """The current position of a row by its identity (its saved source row when the sheet has no identities)."""
    dataset = window.project.tables.get(title)
    spans = current_spans(dataset.raw) if dataset is not None else None
    if token is not None and spans is not None:
        return rows_of(spans, [token])[0]
    return None if source_row is None else int(source_row) - 1


def show_sheet_row(window, run, table, position):
    """Select the worksheet row of row ``position`` of result sheet ``table`` (coordinates or distances)."""
    if position is None:
        window.status(tr("pcoa.select.none"))
        return False
    parent, title = _parent(window, run)
    result = getattr(parent, "result", None) if parent is not None else None
    frame = (result.tables or {}).get(table) if result is not None else None
    if (parent is None or frame is None or getattr(parent, "calculation_error", None)
            or window.project.frozen(parent)):
        window.status(tr("pcoa.select.stale"))
        return False
    tokens = frame.attrs.get(engine.ROWS_ATTR)
    if not 0 <= position < len(frame) or tokens is None or len(tokens) != len(frame):
        window.status(tr("pcoa.select.stale"))
        return False
    return select_row(window, title, _current_row(window, title, tokens[position],
                                                  frame["Source row"].iloc[position]))


def _describe(meta, index):
    group = meta["groups"][index] if meta.get("groups") is not None else "–"
    name = meta["names"][index] or "–"
    if meta["kind"] == plot.ORDINATION_METHOD:
        horizontal, vertical = meta["axes_shown"]
        values = f"{tr('pcoa.graph.axis_plain', axis=horizontal)} = {repr(float(meta['x'][index]))}"
        if vertical != plot.OFF:
            values += f", {tr('pcoa.graph.axis_plain', axis=vertical)} = {repr(float(meta['y'][index]))}"
    else:
        values = f"{tr('pcoa.graph.distance')} = {repr(float(meta['y'][index]))}"
    return tr("pcoa.select.point", row=int(meta["rows"][index]), name=name, group=group, values=values)


def attach_graph_interactions(window, page, canvas, run):
    """Click selects a point (ring + banner); double click or Show source rows selects its worksheet row."""
    figure = canvas.figure
    meta = getattr(figure, plot.ATTR_DATA, None)
    if not meta or not figure.axes:
        return
    axes = figure.axes[0]
    table = plot.SOURCES[meta["kind"]]
    banner = QLabel(tr("pcoa.select.hint"))
    banner.setObjectName("infoBanner")
    banner.setWordWrap(True)
    banner.setTextFormat(Qt.TextFormat.PlainText)
    page.add(banner, 0)
    page.pcoa_banner = banner
    page.pcoa_selected = None

    def select(index, redraw=True):
        page.pcoa_selected = index
        plot.highlight(figure, index)
        banner.setText(_describe(meta, index) if index is not None else tr("pcoa.select.hint"))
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
        index = plot.nearest(meta, axes, (event.x, event.y))
        select(index)
        if index is not None and getattr(event, "dblclick", False):
            show_sheet_row(window, run, table, index)

    page.pcoa_select = select
    if meta.get("selected") is not None:  # the page is rebuilt: keep the point selected before
        select(meta["selected"], redraw=False)
    page.pcoa_show_rows = lambda: show_sheet_row(window, run, table, page.pcoa_selected)
    action = getattr(page, "pcoa_rows_action", None)
    if action is not None:
        action.triggered.connect(lambda _checked=False: page.pcoa_show_rows())
    axes_action = getattr(page, "pcoa_axes_action", None)
    if axes_action is not None:
        axes_action.triggered.connect(lambda _checked=False: window.change_parameters())
    callbacks = canvas.mpl_connect("button_press_event", on_press)
    canvas.destroyed.connect(lambda *_args: canvas.mpl_disconnect(callbacks))


def _table_row(window, run, results, view):
    """The worksheet row named by the current row of a result table."""
    model = view.model() if view is not None else None
    frame = getattr(model, "frame", None)
    index = view.currentIndex() if view is not None else None
    if frame is None or index is None or not index.isValid() or index.row() >= len(frame):
        window.status(tr("pcoa.select.no_source"))
        return False
    title = None
    if engine.DISTANCE_COLUMN in frame.columns:
        title = engine.DISTANCES_SHEET
    elif "Reason" not in frame.columns and engine.axis_name(1) in frame.columns:
        title = engine.COORDINATES
    if title is not None:
        return show_sheet_row(window, run, title, index.row())
    if "Source row" not in frame.columns:
        window.status(tr("pcoa.select.no_source"))
        return False
    value = frame["Source row"].iloc[index.row()]
    if value is None or pd.isna(value):
        window.status(tr("pcoa.select.no_source"))
        return False
    return select_row(window, run.title, int(value) - 1)


def attach_result_interactions(window, page, results, run):
    """Double click on a row of Coordinates, Distances or Omitted rows (or Show source rows) selects its row."""
    def current_view():
        return results.tabs.currentWidget()

    page.pcoa_rows_action.triggered.connect(
        lambda _checked=False: _table_row(window, run, results, current_view()))
    for position in range(results.tabs.count()):
        view = results.tabs.widget(position)
        if view is not None and hasattr(view, "doubleClicked"):
            view.doubleClicked.connect(lambda _index, view=view: _table_row(window, run, results, view))


__all__ = ["attach_graph_interactions", "attach_result_interactions", "select_row", "show_sheet_row"]
