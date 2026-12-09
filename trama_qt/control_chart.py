"""Control charts in the Classic Qt window: from a point of a chart, or a row of its tables, to the worksheet rows.

A click on a point of either linked chart selects it (a ring on the chart, its position, label, rows and state in the
banner); a double click, or Show source rows, selects its worksheet rows. The rows are found by their identity, not by
their place: a point keeps the identities of its rows, so after the worksheet is reordered (and the analysis has
recalculated) the selection still names the same rows. In the result tables a double click, or Show source rows, opens
the rows of the current table row (a point, a signal or an omitted row).
"""
import re

import pandas as pd
from PySide6.QtCore import QItemSelection, QItemSelectionModel, QItemSelectionRange, Qt
from PySide6.QtWidgets import QAbstractItemView, QLabel

from analisi import control_chart as engine
from analisi import control_chart_plot as plot
from analisi.control_chart_labels import word
from analisi.i18n import active_language, tr
from analisi.worksheet_row_identity import current_spans, rows_of


def _parent(window, run):
    """(the analysis run, the title of its worksheet) of a chart or of the analysis itself."""
    if run.method == engine.METHOD:
        return run, run.title
    source = getattr(run, "source", None)
    if source is None:
        return None, None
    parent = next((other for other in window.project.runs if other.uid == source.analysis_id), None)
    return parent, (parent.title if parent is not None else None)


def _points(parent):
    result = getattr(parent, "result", None) if parent is not None else None
    return (result.tables or {}).get(engine.POINTS) if result is not None else None


def parse_rows(text):
    """'2, 5–7' → [1, 4, 5, 6] (0-based)."""
    rows = []
    for part in re.split(r",\s*", str(text or "").strip()):
        if not part:
            continue
        first, _dash, last = part.partition("–")
        try:
            start, stop = int(first), int(last or first)
        except ValueError:
            return []
        rows.extend(range(start - 1, stop))
    return rows


def select_rows(window, title, rows, *, position=None):
    """Select exactly ``rows`` (0-based, current positions) of worksheet ``title``; a status line says what was done."""
    project = window.project
    dataset = project.tables.get(title) if project is not None else None
    if dataset is None:
        window.status(tr("spc.select.missing", sheet=title))
        return False
    rows = sorted({row for row in rows if row is not None and 0 <= row < len(dataset.raw)})
    if not rows:
        window.status(tr("spc.select.missing", sheet=title))
        return False
    row_filter = getattr(window, "row_filter", None)
    if row_filter is not None:
        mask = row_filter.active_mask(project, dataset)
        if mask is not None:
            rows = [row for row in rows if row < len(mask) and bool(mask[row])]
            if not rows:
                window.status(tr("spc.select.hidden"))
                return False
    if getattr(window, "selected", None) != ("data", title) or getattr(window, "sheet", None) is None:
        window.show_sheet("data", title)
    sheet = getattr(window, "sheet", None)
    if sheet is None:
        window.status(tr("spc.select.missing", sheet=title))
        return False
    model = sheet.model()
    last = max(0, model.columnCount() - 1)
    selection = QItemSelection()
    start = previous = rows[0]
    for row in rows[1:] + [None]:
        if row is not None and row == previous + 1:
            previous = row
            continue
        selection.append(QItemSelectionRange(model.index(start, 0), model.index(previous, last)))
        if row is not None:
            start = previous = row
    selections = sheet.selectionModel()
    selections.select(selection, QItemSelectionModel.SelectionFlag.ClearAndSelect)
    first = model.index(rows[0], min(1, last))
    selections.setCurrentIndex(first, QItemSelectionModel.SelectionFlag.NoUpdate)
    sheet.scrollTo(first, QAbstractItemView.ScrollHint.PositionAtCenter)
    window.cell_changed(sheet.currentIndex())
    sheet.setFocus()
    window.status(tr("spc.select.done", count=len(rows), position=position if position is not None else "–",
                     sheet=title))
    return True


def show_point_rows(window, run, index):
    """Select the worksheet rows of point ``index`` (0-based position) by their identity."""
    if index is None:
        window.status(tr("spc.select.none"))
        return False
    parent, title = _parent(window, run)
    points = _points(parent)
    if (parent is None or points is None or getattr(parent, "calculation_error", None)
            or window.project.frozen(parent)):
        window.status(tr("spc.select.stale"))
        return False
    identities = points.attrs.get(engine.ROWS_ATTR)
    if identities is None or not 0 <= index < len(identities):
        window.status(tr("spc.select.stale"))
        return False
    dataset = window.project.tables.get(title)
    spans = current_spans(dataset.raw) if dataset is not None else None
    if spans is None:
        rows = parse_rows(points["Source rows"].iloc[index])
    else:
        rows = [row for row in rows_of(spans, identities[index]) if row is not None]
    return select_rows(window, title, rows, position=index + 1)


def attach_graph_interactions(window, page, canvas, run):
    """Click selects a point (ring + banner); double click or Show source rows selects its worksheet rows."""
    figure = canvas.figure
    meta = getattr(figure, plot.ATTR_DATA, None)
    if not meta or not figure.axes:
        return
    axes = figure.axes[0]
    banner = QLabel(tr("spc.select.hint"))
    banner.setObjectName("infoBanner")
    banner.setWordWrap(True)
    banner.setTextFormat(Qt.TextFormat.PlainText)
    page.add(banner, 0)
    page.control_chart_banner = banner
    page.control_chart_selected = None

    def describe(index):
        status = meta["status"][index]
        signal = meta["signal"][index]
        text = signal or status
        if active_language() != "en":
            text = word(text)
        return tr("spc.select.point", position=index + 1, point=meta["points"][index], rows=meta["rows"][index],
                  status=text)

    def select(index, redraw=True):
        page.control_chart_selected = index
        plot.highlight(figure, index)
        banner.setText(describe(index) if index is not None else tr("spc.select.hint"))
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
        index = plot.nearest(meta, event.xdata, event.ydata, axes, (event.x, event.y))
        select(index)
        if index is not None and getattr(event, "dblclick", False):
            show_point_rows(window, run, index)

    page.control_chart_select = select
    if meta.get("selected") is not None:  # the page is rebuilt: keep the point selected before
        select(meta["selected"], redraw=False)
    page.control_chart_show_rows = lambda: show_point_rows(window, run, page.control_chart_selected)
    action = getattr(page, "control_chart_rows_action", None)
    if action is not None:
        action.triggered.connect(lambda _checked=False: page.control_chart_show_rows())
    callbacks = canvas.mpl_connect("button_press_event", on_press)
    canvas.destroyed.connect(lambda *_args: canvas.mpl_disconnect(callbacks))


def _table_rows(window, run, view):
    """The rows named by the current row of a result table, by identity when the table names a point."""
    model = view.model() if view is not None else None
    frame = getattr(model, "frame", None)
    index = view.currentIndex() if view is not None else None
    if frame is None or index is None or not index.isValid() or index.row() >= len(frame):
        window.status(tr("spc.select.no_source"))
        return False
    record = frame.iloc[index.row()]
    position = record.get("Position") if "Position" in frame.columns else None
    position = None if position is None or pd.isna(position) else int(position)
    by_point = "Kind" not in frame.columns or record.get("Kind") in (engine.SUBGROUP_KIND, word(engine.SUBGROUP_KIND))
    if position is not None and by_point:
        return show_point_rows(window, run, position - 1)
    rows = parse_rows(record.get("Source rows")) if "Source rows" in frame.columns else []
    if not rows:
        window.status(tr("spc.select.no_source"))
        return False
    return select_rows(window, run.title, rows, position=position)


def attach_result_interactions(window, page, results, run):
    """Double click on a row of Points, Signals or Omitted rows (or Show source rows) selects its worksheet rows."""
    def current_view():
        return results.tabs.currentWidget()

    page.control_chart_rows_action.triggered.connect(lambda _checked=False: _table_rows(window, run, current_view()))
    for position in range(results.tabs.count()):
        view = results.tabs.widget(position)
        if view is not None and hasattr(view, "doubleClicked"):
            view.doubleClicked.connect(lambda _index, view=view: _table_rows(window, run, view))


__all__ = ["attach_graph_interactions", "attach_result_interactions", "parse_rows", "select_rows",
           "show_point_rows"]
