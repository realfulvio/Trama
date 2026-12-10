"""Gage R&R study in the Classic Qt window: graph options, and from a combination to its worksheet rows.

The nested measurements graph of a nested study behaves as the interaction graph (Part order box, a point selects a
part of an operator, its rows by identity); a row of its Design sheet is an operator and opens the rows of its parts.

Components graph: a Metric box above the graph (variance share, % study variation, % tolerance; the last is off when
the study has no specification limits). Interaction graph: a Part order box (worksheet order, ascending or descending
part mean). Changing either recalculates that graph only, from the sheet it reads; the study is not repeated. As for
any change of a graph's recipe, the previous choice comes back from the same box, not from Undo.

A click on a point of the interaction graph selects its combination (a ring on the graph, part, operator, mean, n and
rows in the banner); a double click, or Show source rows, selects its worksheet rows by identity, not by place: after
the worksheet is reordered (and the study recalculated) the selection still names the same rows. In the result tables
a double click, or Show source rows, opens the rows of the current row of Means, Omitted rows or Design.
"""
import re

import pandas as pd
from PySide6.QtCore import QItemSelection, QItemSelectionModel, QItemSelectionRange, Qt
from PySide6.QtWidgets import QAbstractItemView, QComboBox, QHBoxLayout, QLabel, QWidget

from analisi import gage_rr as engine
from analisi import gage_rr_plot as plot
from analisi.i18n import tr
from analisi.worksheet_row_identity import current_spans, rows_of


def _parent(window, run):
    """(the study run, the title of its worksheet) of a graph or of the study itself."""
    if run.method == engine.METHOD:
        return run, run.title
    source = getattr(run, "source", None)
    if source is None:
        return None, None
    parent = next((other for other in window.project.runs if other.uid == source.analysis_id), None)
    return parent, (parent.title if parent is not None else None)


def _means(parent):
    result = getattr(parent, "result", None) if parent is not None else None
    return (result.tables or {}).get(engine.MEANS) if result is not None else None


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


def select_rows(window, title, rows, *, done=None):
    """Select exactly ``rows`` (0-based, current positions) of worksheet ``title``; a status line says what was done."""
    project = window.project
    dataset = project.tables.get(title) if project is not None else None
    if dataset is None:
        window.status(tr("grr.select.missing", sheet=title))
        return False
    rows = sorted({row for row in rows if row is not None and 0 <= row < len(dataset.raw)})
    if not rows:
        window.status(tr("grr.select.missing", sheet=title))
        return False
    row_filter = getattr(window, "row_filter", None)
    if row_filter is not None:
        mask = row_filter.active_mask(project, dataset)
        if mask is not None:
            rows = [row for row in rows if row < len(mask) and bool(mask[row])]
            if not rows:
                window.status(tr("grr.select.hidden"))
                return False
    if getattr(window, "selected", None) != ("data", title) or getattr(window, "sheet", None) is None:
        window.show_sheet("data", title)
    sheet = getattr(window, "sheet", None)
    if sheet is None:
        window.status(tr("grr.select.missing", sheet=title))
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
    if done is None:
        window.status(tr("grr.select.rows_done", sheet=title, count=len(rows)))
    else:
        window.status(tr("grr.select.done", part=done[0], operator=done[1], sheet=title, count=len(rows)))
    return True


def show_combination_rows(window, run, index):
    """Select the worksheet rows of combination ``index`` (a row of the Means sheet) by their identity."""
    if index is None:
        window.status(tr("grr.select.none"))
        return False
    parent, title = _parent(window, run)
    means = _means(parent)
    if (parent is None or means is None or getattr(parent, "calculation_error", None)
            or window.project.frozen(parent)):
        window.status(tr("grr.select.stale"))
        return False
    identities = means.attrs.get(engine.ROWS_ATTR)
    if identities is None or not 0 <= index < len(identities) or index >= len(means):
        window.status(tr("grr.select.stale"))
        return False
    dataset = window.project.tables.get(title)
    spans = current_spans(dataset.raw) if dataset is not None else None
    if spans is None:
        rows = parse_rows(means["Source rows"].iloc[index])
    else:
        rows = [row for row in rows_of(spans, identities[index]) if row is not None]
    record = means.iloc[index]
    return select_rows(window, title, rows, done=(record["Part"], record["Operator"]))


def apply_graph_option(window, run, name, value):
    """Recalculate graph ``run`` with ``name`` = ``value`` (from the sheet it reads: the study is not repeated)."""
    if window.busy() or (run.options or {}).get(name, plot.DEFAULTS[name]) == value:
        return False
    index = next((position for position, item in enumerate(window.project.runs) if item.uid == run.uid), None)
    if index is None:
        return False
    try:
        frame = window.project.input_frame(run)
        candidate = window.project.candidate(run.title, run.method, {**(run.options or {}), name: value}, index=index)
    except ValueError as error:
        window.error(error)
        return False
    window.calculate_candidate(candidate, frame, index)
    return True


def _option_bar(name, keys, current, disabled=()):
    bar = QWidget()
    layout = QHBoxLayout(bar)
    layout.setContentsMargins(0, 0, 0, 0)
    caption = QLabel(tr("grr.graph.metric" if name == plot.METRIC else "grr.graph.order"))
    box = QComboBox()
    box.setObjectName("grrMetric" if name == plot.METRIC else "grrPartOrder")
    box.setAccessibleName(caption.text())
    box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
    for value, key in keys.items():
        box.addItem(tr(key), value)
        if value in disabled:
            box.model().item(box.count() - 1).setEnabled(False)
    box.setCurrentIndex(max(0, box.findData(current)))
    caption.setBuddy(box)
    layout.addWidget(caption)
    layout.addWidget(box)
    layout.addStretch(1)
    return bar, box


def attach_graph_interactions(window, page, canvas, run):
    figure = canvas.figure
    meta = getattr(figure, plot.ATTR_DATA, None)
    if not meta or not figure.axes:
        return
    if meta["method"] == plot.COMPONENTS_METHOD:
        disabled = () if meta.get("tolerance") else (plot.TOLERANCE_PERCENT,)
        bar, box = _option_bar(plot.METRIC, plot.METRIC_KEYS, meta["metric"], disabled)
        page.add(bar, 0)
        page.gage_rr_metric = box
        box.currentIndexChanged.connect(
            lambda _index: apply_graph_option(window, run, plot.METRIC, box.currentData()))
        return
    axes = figure.axes[0]
    bar, box = _option_bar(plot.PART_ORDER, plot.ORDER_KEYS, meta["order"])
    page.add(bar, 0)
    page.gage_rr_order = box
    box.currentIndexChanged.connect(lambda _index: apply_graph_option(window, run, plot.PART_ORDER, box.currentData()))
    banner = QLabel(tr("grr.select.hint"))
    banner.setObjectName("infoBanner")
    banner.setWordWrap(True)
    banner.setTextFormat(Qt.TextFormat.PlainText)
    page.add(banner, 0)
    page.gage_rr_banner = banner
    page.gage_rr_selected = None

    def describe(index):
        return tr("grr.select.point", part=meta["part"][index], operator=meta["operator"][index],
                  mean=plot.shown_number(meta["y"][index]), count=meta["count"][index], rows=meta["rows"][index])

    def select(index, redraw=True):
        page.gage_rr_selected = index
        plot.highlight(figure, index)
        banner.setText(describe(index) if index is not None else tr("grr.select.hint"))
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
            show_combination_rows(window, run, index)

    page.gage_rr_select = select
    if meta.get("selected") is not None:  # the page is rebuilt: keep the combination selected before
        select(meta["selected"], redraw=False)
    page.gage_rr_show_rows = lambda: show_combination_rows(window, run, page.gage_rr_selected)
    action = getattr(page, "gage_rr_rows_action", None)
    if action is not None:
        action.triggered.connect(lambda _checked=False: page.gage_rr_show_rows())
    callbacks = canvas.mpl_connect("button_press_event", on_press)
    canvas.destroyed.connect(lambda *_args: canvas.mpl_disconnect(callbacks))


def _table_rows(window, run, view, title):
    """The rows named by the current row (or cell) of a result table."""
    model = view.model() if view is not None else None
    frame = getattr(model, "frame", None)
    index = view.currentIndex() if view is not None else None
    if frame is None or index is None or not index.isValid() or index.row() >= len(frame):
        window.status(tr("grr.select.no_source"))
        return False
    if title == engine.MEANS:
        return show_combination_rows(window, run, index.row())
    if title == engine.DESIGN and list(frame.columns) == engine.NESTED_DESIGN_COLUMNS:
        means = _means(run)  # nested: a row is an operator, its rows are those of all its parts
        operator = frame.index[index.row()]
        rows = []
        if means is not None:
            for position in range(len(means)):
                if means["Operator"].iloc[position] == operator:
                    rows.extend(parse_rows(means["Source rows"].iloc[position]))
        return select_rows(window, run.title, rows) if rows else window.status(tr("grr.select.no_source"))
    if title == engine.DESIGN:
        operators = frame.shape[1]
        column = index.column() - 1  # column 0 is the part
        if 0 <= column < operators:
            return show_combination_rows(window, run, index.row() * operators + column)
        rows = []
        means = _means(run)
        for combination in range(index.row() * operators, (index.row() + 1) * operators):
            if means is not None and combination < len(means):
                rows.extend(parse_rows(means["Source rows"].iloc[combination]))
        return select_rows(window, run.title, rows) if rows else window.status(tr("grr.select.no_source"))
    if "Row" in frame.columns:
        value = frame.iloc[index.row()]["Row"]
        if value is not None and not pd.isna(value):
            return select_rows(window, run.title, [int(value) - 1])
    window.status(tr("grr.select.no_source"))
    return False


def attach_result_interactions(window, page, results, run):
    """Double click on a row of Means, Omitted rows or Design (or Show source rows) selects its worksheet rows."""
    titles = list(run.result.tables) if run.result is not None else []

    def current():
        position = results.tabs.currentIndex()
        return results.tabs.currentWidget(), (titles[position] if 0 <= position < len(titles) else None)

    page.gage_rr_rows_action.triggered.connect(lambda _checked=False: _table_rows(window, run, *current()))
    for position in range(results.tabs.count()):
        view = results.tabs.widget(position)
        if view is not None and hasattr(view, "doubleClicked") and position < len(titles):
            view.doubleClicked.connect(lambda _index, view=view, title=titles[position]:
                                       _table_rows(window, run, view, title))


__all__ = ["apply_graph_option", "attach_graph_interactions", "attach_result_interactions", "parse_rows",
           "select_rows", "show_combination_rows"]
