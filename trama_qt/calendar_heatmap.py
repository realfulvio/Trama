"""Calendar heat map in Classic Qt: dialog notes, day reading with pointer and keyboard, rows of a day."""
from __future__ import annotations

import math
from weakref import WeakKeyDictionary

from matplotlib.colors import to_rgba
from matplotlib.patches import Rectangle
from PySide6.QtCore import QItemSelection, QItemSelectionModel, QItemSelectionRange, QPoint, Qt, QTimer
from PySide6.QtWidgets import QAbstractItemView, QFormLayout, QHBoxLayout, QLabel, QPushButton, QToolTip, QWidget

from analisi import calendar_heatmap as engine
from analisi.calendar_heatmap import (ATTR_DATA, DAYS_SHEET, ERROR_PREFIX, METHOD, cell_of, check_options,
                                      day_record, format_accessible_summary, format_day_text,
                                      frame_snapshot_signature, normalize_options, ordinal_at)
from analisi.i18n import tr, translate_message, ui
from analisi.worksheet_row_identity import current_spans, rows_of, token_at

from . import theme


def _saving(artist) -> bool:
    figure = artist.get_figure(root=True)
    canvas = figure.canvas if figure is not None else None
    return bool(canvas is not None and canvas.is_saving())


class _DayHighlight(Rectangle):
    """The outline of the selected day. Drawn on screen only: exports, layouts and the project never see it."""

    def draw(self, renderer):
        if _saving(self):
            return
        super().draw(renderer)


class CalendarHeatmapBinding:
    """Notes and error routing for the Calendar heat map fields of AnalysisDialog."""

    def __init__(self, dialog, pages: dict, saved: dict):
        self.dialog = dialog
        for field in (engine.DATES, engine.SUMMARY, engine.PALETTE):
            if field in dialog.rows:
                dialog.rows[field][2].setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        for field in (engine.DATES, engine.VALUES, engine.ROW_ID, engine.FIRST_DAY, engine.LAST_DAY,
                      engine.SUMMARY, engine.PALETTE, engine.UNITS):
            control = dialog.controls.get(field)
            widget = control[1] if control else None
            signal = getattr(widget, "currentIndexChanged", None) or getattr(widget, "textEdited", None)
            if signal is not None:
                signal.connect(lambda *_a, name=field: dialog.clear_field_error(name))
        for field in (engine.FIRST_DAY, engine.LAST_DAY):
            control = dialog.controls.get(field)
            if control:
                control[1].setPlaceholderText(tr("calendar_heatmap.placeholder.day"))
        data_note = QLabel(tr("calendar_heatmap.note.data"))
        data_note.setObjectName("infoBanner")
        data_note.setWordWrap(True)
        pages["variables"].addRow(data_note)
        options_note = QLabel(tr("calendar_heatmap.note.options"))
        options_note.setObjectName("infoBanner")
        options_note.setWordWrap(True)
        pages["options"].addRow(options_note)

    def canonical(self, options: dict) -> dict:
        return normalize_options(options)

    def check(self, options: dict) -> None:
        check_options(self.dialog.data, options)

    def message(self, error) -> str:
        return translate_message(str(error), ERROR_PREFIX, convert={"field": ui})


def attach(dialog, pages: dict, saved: dict):
    return CalendarHeatmapBinding(dialog, pages, saved) if dialog.method == METHOD else None


def hit_day(meta: dict, figure, event) -> int | None:
    """The ordinal of the day under the pointer, or None (padding, other axes, outside the range)."""
    axes = event.inaxes
    year = getattr(axes, "_tramastat_calendar_year", None)
    if year is None or event.xdata is None or event.ydata is None:
        return None
    column, row = math.floor(float(event.xdata)), math.floor(float(event.ydata))
    ordinal = ordinal_at(year, column, row)
    if ordinal is None or not meta["first"] <= ordinal <= meta["last"]:
        return None
    return ordinal


class CalendarSelectionController:
    """The day selected on each calendar of a session, kept by its date so a recalculation can restore it."""

    def __init__(self, host=None):
        self.host = host
        self._selected: WeakKeyDictionary = WeakKeyDictionary()

    def _store(self, project) -> dict:
        store = self._selected.get(project)
        if store is None:
            store = self._selected[project] = {}
        return store

    @staticmethod
    def metadata(run):
        result = getattr(run, "result", None)
        return getattr(getattr(result, "figure", None), ATTR_DATA, None) if result is not None else None

    def selected_day(self, project, run) -> int | None:
        if project is None or run is None:
            return None
        ordinal = self._selected.get(project, {}).get(run.uid)
        meta = self.metadata(run)
        if ordinal is None or meta is None:
            return None
        if meta["first"] <= ordinal <= meta["last"]:
            return ordinal
        return None

    def set_selected_day(self, project, run, ordinal: int | None) -> None:
        if project is None or run is None:
            return
        store = self._store(project)
        if ordinal is None:
            store.pop(run.uid, None)
        else:
            store[run.uid] = int(ordinal)

    @staticmethod
    def source(project, run):
        if project is None or run is None or getattr(run, "source", None) is not None:
            return None, None
        title = getattr(run, "title", None)
        if title and title in project.tables:
            return title, project.tables[title]
        return None, None

    def show_rows(self, window, run, ordinal: int | None) -> tuple[bool, str]:
        """Select in the source worksheet the rows that make the day: one row, or every row of that day."""
        def done(ok, message):
            window.status(message)
            return ok, message

        meta = self.metadata(run)
        if ordinal is None or meta is None:
            return done(False, tr("calendar_heatmap.select.no_selection"))
        project = getattr(window, "project", None)
        title, dataset = self.source(project, run)
        if dataset is None:
            return done(False, tr("calendar_heatmap.select.sheet_missing"))
        if getattr(run, "calculation_error", None) or (project is not None and project.frozen(run)):
            return done(False, tr("calendar_heatmap.select.stale"))
        record = day_record(meta, ordinal)
        if record is None or record["count"] == 0:
            return done(False, tr("calendar_heatmap.select.no_rows", date=engine.iso(ordinal)))
        live = dataset.frame(mask_excluded=True)
        columns = [meta["dates"], meta["values_column"], *([meta["row_id_col"]] if meta["row_id_col"] else [])]
        if any(name not in live.columns for name in columns) or frame_snapshot_signature(
                live, meta["dates"], meta["values_column"], meta["row_id_col"]) != meta["snapshot_sig"]:
            return done(False, tr("calendar_heatmap.select.stale"))
        positions = meta["positions"][record["start"]:record["start"] + record["count"]]
        spans, live_spans = meta.get("source_spans"), current_spans(dataset.raw)
        if spans is not None and live_spans is not None:
            tokens = [token_at(spans, int(p) + 1) for p in positions.tolist()]
            rows = sorted({int(r) for r in rows_of(live_spans, [t for t in tokens if t]) if r is not None})
        else:
            rows = sorted({int(p) for p in positions.tolist() if 0 <= int(p) < len(dataset.raw)})
        if not rows:
            return done(False, tr("calendar_heatmap.select.rows_missing", sheet=title))
        hidden = 0
        row_filter = getattr(window, "row_filter", None)
        if row_filter is not None and project is not None:
            mask = row_filter.active_mask(project, dataset)
            if mask is not None:
                visible = [r for r in rows if r < len(mask) and bool(mask[r])]
                hidden, rows = len(rows) - len(visible), visible
        if not rows:
            return done(False, tr("calendar_heatmap.select.rows_hidden", sheet=title))
        if getattr(window, "selected", None) != ("data", title) or getattr(window, "sheet", None) is None:
            window.show_sheet("data", title)
        sheet = getattr(window, "sheet", None)
        if sheet is None:
            return done(False, tr("calendar_heatmap.select.sheet_missing"))
        model = sheet.model()
        width = max(1, model.columnCount())
        names = [str(c) for c in model.frame.columns]
        target = next((names.index(c) for c in columns if c in names and not sheet.isColumnHidden(names.index(c))),
                      0)
        selection = QItemSelection()
        start = previous = rows[0]
        for row in rows[1:]:
            if row != previous + 1:
                selection.append(QItemSelectionRange(model.index(start, 0), model.index(previous, width - 1)))
                start = row
            previous = row
        selection.append(QItemSelectionRange(model.index(start, 0), model.index(previous, width - 1)))
        selector = sheet.selectionModel()
        selector.select(selection, QItemSelectionModel.SelectionFlag.ClearAndSelect)
        current = model.index(rows[0], target)
        selector.setCurrentIndex(current, QItemSelectionModel.SelectionFlag.NoUpdate)
        sheet.scrollTo(current, QAbstractItemView.ScrollHint.PositionAtCenter)
        window.cell_changed(sheet.currentIndex())
        sheet.setFocus()
        date = record["date"]
        if hidden:
            return done(True, tr("calendar_heatmap.select.done_hidden", date=date, count=len(rows), sheet=title,
                                 hidden=hidden))
        if len(rows) == 1:
            return done(True, tr("calendar_heatmap.select.done_one", date=date, row=rows[0] + 1, sheet=title))
        return done(True, tr("calendar_heatmap.select.done", date=date, count=len(rows), sheet=title))


def _clear_highlight(figure) -> None:
    for artist in getattr(figure, "_trama_calendar_highlight", ()):
        try:
            artist.remove()
        except Exception:  # already removed with its axes
            pass
    figure._trama_calendar_highlight = ()


def _highlight(figure, ordinal: int | None) -> None:
    _clear_highlight(figure)
    if ordinal is None:
        return
    year = engine._dt.date.fromordinal(int(ordinal)).year
    axes = next((a for a in figure.axes if getattr(a, "_tramastat_calendar_year", None) == year), None)
    if axes is None:
        return
    column, row = cell_of(year, ordinal)
    accent = theme.T["accent"]
    outline = _DayHighlight((column - 0.06, row - 0.06), 1.12, 1.12, facecolor=to_rgba(accent, 0.18),
                            edgecolor=accent, linewidth=2.4, zorder=6)
    axes.add_patch(outline)
    figure._trama_calendar_highlight = (outline,)


def attach_graph_interactions(window, page, canvas, run) -> None:
    """Pointer and keyboard reading of days, the selected day banner and Show rows in worksheet."""
    figure = canvas.figure
    meta = getattr(figure, ATTR_DATA, None)
    if not meta or not figure.axes:
        return
    overview = format_accessible_summary(meta)
    canvas.setAccessibleName(tr("calendar_heatmap.a11y.name"))
    canvas.setAccessibleDescription(overview)
    canvas.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    page.calendar_last_hover = None

    row = QWidget()
    layout = QHBoxLayout(row)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(6)
    banner = QLabel(tr("calendar_heatmap.select.hint"))
    banner.setObjectName("infoBanner")
    banner.setWordWrap(True)
    banner.setTextFormat(Qt.TextFormat.PlainText)
    banner.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    layout.addWidget(banner, 1)
    button = QPushButton(tr("calendar_heatmap.select.show_rows"))
    button.setObjectName("calendarShowRowsBtn")
    button.setAutoDefault(False)
    layout.addWidget(button)
    page.add(row, 0)
    page.calendar_banner = banner
    page.calendar_show_rows_btn = button

    controller: CalendarSelectionController | None = getattr(window, "calendar_selection", None)

    def active() -> bool:
        return (window.page is page and window.selected is not None and window.selected[0] == "graph"
                and 0 <= window.selected[1] < len(window.project.runs)
                and window.project.runs[window.selected[1]] is run
                and window.gallery is None and window.job is None and not window.table_move.active
                and (window.plot_tools is None or not window.plot_tools.mode)
                and not (window.drawing.controller and window.drawing.controller.mode))

    def current() -> int | None:
        return controller.selected_day(window.project, run) if controller is not None else page.calendar_day

    def select(ordinal: int | None, *, redraw: bool = True) -> None:
        page.calendar_day = ordinal
        if controller is not None:
            controller.set_selected_day(window.project, run, ordinal)
        _highlight(figure, ordinal)
        record = day_record(meta, ordinal) if ordinal is not None else None
        enabled = bool(record and record["count"])
        button.setEnabled(enabled)
        action = getattr(page, "calendar_show_rows_action", None)
        if action is not None:
            action.setEnabled(enabled)
        if record is None:
            banner.setText(tr("calendar_heatmap.select.hint"))
            canvas.setAccessibleDescription(overview)
        else:
            text = format_day_text(meta, record)
            banner.setText(text)
            canvas.setAccessibleDescription(text)
        if redraw:
            canvas.draw_idle()

    page.calendar_day = None
    page.calendar_select = select

    def show_rows() -> None:
        if controller is not None:
            controller.show_rows(window, run, current())

    button.clicked.connect(show_rows)
    action = getattr(page, "calendar_show_rows_action", None)
    if action is not None:
        action.triggered.connect(lambda _checked=False: show_rows())
    page.calendar_show_rows = show_rows
    select(controller.selected_day(window.project, run) if controller is not None else None, redraw=False)

    def on_motion(event) -> None:
        if not active():
            return
        ordinal = hit_day(meta, figure, event)
        if ordinal is None:
            if page.calendar_last_hover is not None:
                page.calendar_last_hover = None
                canvas.setToolTip("")
                QToolTip.hideText()
            return
        tip = format_day_text(meta, day_record(meta, ordinal))
        if page.calendar_last_hover != ordinal:
            page.calendar_last_hover = ordinal
            canvas.setToolTip(tip)
        gui = getattr(event, "guiEvent", None)
        if gui is not None and hasattr(gui, "globalPosition"):
            where = gui.globalPosition().toPoint()
        else:
            ratio = float(getattr(canvas, "device_pixel_ratio", 1.0) or 1.0)
            where = canvas.mapToGlobal(QPoint(int(round((event.x or 0) / ratio)),
                                              int(round(canvas.height() - (event.y or 0) / ratio))))
        QToolTip.showText(where, tip, canvas)

    def on_press(event) -> None:
        if event.button != 1 or not active() or getattr(window, "inspector", None) is not None:
            return
        ordinal = hit_day(meta, figure, event)
        canvas.setFocus()
        if ordinal is not None:
            QTimer.singleShot(0, page, lambda day=ordinal: select(day) if active() else None)
        if ordinal is not None and getattr(event, "dblclick", False):
            QTimer.singleShot(0, page, lambda: show_rows() if active() else None)

    steps = {"up": -1, "down": 1, "left": -7, "right": 7}

    def on_key(event) -> None:
        if not active():
            return
        day = current()
        if event.key in steps:
            if day is None:
                target = meta["first"] if steps[event.key] > 0 else meta["last"]
            else:
                target = min(meta["last"], max(meta["first"], day + steps[event.key]))
            QTimer.singleShot(0, page, lambda d=target: select(d) if active() else None)
        elif event.key == "home":
            QTimer.singleShot(0, page, lambda: select(meta["first"]) if active() else None)
        elif event.key == "end":
            QTimer.singleShot(0, page, lambda: select(meta["last"]) if active() else None)
        elif event.key == "escape" and day is not None:
            QTimer.singleShot(0, page, lambda: select(None) if active() else None)
        elif event.key == "enter" and day is not None:
            QTimer.singleShot(0, page, lambda: show_rows() if active() else None)

    ids = (canvas.mpl_connect("motion_notify_event", on_motion),
           canvas.mpl_connect("button_press_event", on_press),
           canvas.mpl_connect("key_press_event", on_key))
    callbacks = canvas.figure._canvas_callbacks
    for cid in ids:
        canvas.destroyed.connect(lambda _obj=None, cid=cid: callbacks.disconnect(cid))


def attach_result_interactions(window, page, results, run) -> None:
    """A row of the Days table selects its day; Show rows and double-click reach the worksheet."""
    meta = CalendarSelectionController.metadata(run)
    if not meta:
        return
    keys = list(run.result.tables)
    if DAYS_SHEET not in keys:
        return
    tab = keys.index(DAYS_SHEET)
    view = results.tabs.widget(tab)
    controller: CalendarSelectionController | None = getattr(window, "calendar_selection", None)
    days = meta["last"] - meta["first"] + 1

    def row_day() -> int | None:
        if view is None or results.tabs.currentIndex() != tab:
            return None
        index = view.currentIndex() if hasattr(view, "currentIndex") else None
        if index is not None and index.isValid() and 0 <= index.row() < days:
            return meta["first"] + index.row()
        return None

    def sync(*_args) -> None:
        day = row_day()
        record = day_record(meta, day) if day is not None else None
        action = getattr(page, "calendar_show_rows_action", None)
        if action is not None:
            action.setEnabled(bool(record and record["count"]))
        if controller is not None and day is not None:
            controller.set_selected_day(window.project, run, day)

    action = getattr(page, "calendar_show_rows_action", None)
    if action is not None and controller is not None:
        action.triggered.connect(lambda _checked=False: controller.show_rows(window, run, row_day()))
    if view is not None and hasattr(view, "selectionModel") and view.selectionModel() is not None:
        view.selectionModel().currentChanged.connect(sync)
    if view is not None and hasattr(view, "doubleClicked") and controller is not None:
        view.doubleClicked.connect(lambda index: controller.show_rows(window, run, meta["first"] + index.row())
                                   if index.isValid() and 0 <= index.row() < days else None)
    results.tabs.currentChanged.connect(sync)
    sync()
    if controller is not None:
        day = controller.selected_day(window.project, run)
        if day is not None and view is not None and hasattr(view, "selectRow"):
            view.selectRow(day - meta["first"])
