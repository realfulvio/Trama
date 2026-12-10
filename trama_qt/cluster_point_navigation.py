"""Navigate from a clustering plot to the source worksheet."""

import numpy as np
from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import QAbstractItemView, QComboBox, QLabel

from analisi.cluster_points import DistanceCells, PLOT_CELLS, PLOT_POINTS, SourceRows
from analisi.reporting import ScreenOnlyLine
from analisi.worksheet_column_identity import current_ids
from analisi.worksheet_number_format import edit_text
from analisi.worksheet_row_identity import current_spans, row_of, token_at
from . import theme
from .legend import legend_at
from .strings import qt


def _leaf_labels_at(axis, points, x, y):
    dimension = points.leaf_dimension
    if dimension is None or not axis.get_visible() or not axis.axison:
        return []
    horizontal = dimension == "x"
    low, high = sorted(axis.get_xlim() if horizontal else axis.get_ylim())
    labels = axis.get_xticklabels() if horizontal else axis.get_yticklabels()
    indices = set()
    for label in labels:
        position = label.get_position()[0 if horizontal else 1]
        index = round(position - .5)
        if (0 <= index < len(points.coordinates) and low <= position <= high and label.get_visible()
                and label.get_text() and label.get_window_extent().contains(x, y)):
            indices.add(index)
    return sorted(indices)


def _can_pick(window, page, event):
    return (event.button == 1 and window.page is page and window.job is None
            and not window.table_move.active and not (window.plot_tools and window.plot_tools.mode)
            and not (window.drawing.controller and window.drawing.controller.mode)
            and not (window.insets.controller and window.insets.controller.mode))


def _worksheet(window, parent, dataset_uid):
    run = next((item for item in window.project.runs if item.uid == parent.uid), None)
    dataset = window.project.tables.get(run.title) if run is not None else None
    if (dataset is None or dataset.uid != dataset_uid or run.calculation_error
            or window.project.frozen(run)):
        return None, None
    return run.title, dataset


def _worksheet_row(dataset, references, index):
    spans = current_spans(dataset.raw)
    token = token_at(references.spans, int(references.positions[index]))
    return row_of(spans, token) if spans is not None and token is not None else None


def _worksheet_column(dataset, references, index):
    _, token = references.names_and_ids[index]
    columns = current_ids(dataset.raw, dataset.formulas)
    return next((name for name, identity in columns.items() if identity == token), None)


def _focus_source(window, sheet, message):
    sheet.scrollTo(sheet.currentIndex(), QAbstractItemView.ScrollHint.PositionAtCenter)
    window.cell_changed(sheet.currentIndex())
    sheet.setFocus()
    window.status(message)


def _show_observation_source(window, parent, references, index):
    title, dataset = _worksheet(window, parent, references.dataset_uid)
    if dataset is None:
        window.status(qt("qt.cluster_source_unavailable"))
        return
    mask = window.row_filter.active_mask(window.project, dataset)
    if isinstance(references, SourceRows):
        row = _worksheet_row(dataset, references, index)
        if row is None:
            window.status(qt("qt.cluster_source_unavailable"))
            return
        if mask is not None and (row > len(mask) or not mask[row - 1]):
            window.status(qt("qt.kmeans_source_row_filtered"))
            return
        window.show_sheet("data", title)
        sheet = window.sheet
        sheet.select_block(row - 1, 0, row - 1, sheet.model().columnCount() - 1)
        message = qt("qt.kmeans_source_row_opened", row=row, sheet=title)
    else:
        name = _worksheet_column(dataset, references, index)
        if name is None or name not in dataset.columns or not len(dataset.raw):
            window.status(qt("qt.cluster_source_unavailable"))
            return
        window.show_sheet("data", title)
        sheet = window.sheet
        column = sheet.model().frame.columns.get_loc(name)
        visible = np.flatnonzero(mask) if mask is not None else ()
        current = int(visible[0]) if len(visible) else 0
        sheet.select_block(0, column, len(dataset.raw) - 1, column, current_row=current)
        message = qt("qt.cluster_source_column_opened", column=name, sheet=title)
    _focus_source(window, sheet, message)


def _observation_name(source, index):
    if isinstance(source, SourceRows):
        return qt("qt.cluster_source_row_name", row=int(source.positions[index]))
    return qt("qt.cluster_source_column_name", column=source.names_and_ids[index][0])


def _attach_cells(window, page, canvas, axis, cells, parent):
    action = page.assignment_row_action
    distance = isinstance(cells, DistanceCells)
    menu = action.menu()
    if distance:
        action.setText(qt("qt.cluster_show_pair_source"))
        hint = qt("qt.cluster_distance_hint")
    else:
        action.setText(qt("qt.cluster_show_source_cell"))
        hint = qt("qt.cluster_cell_hint")
    banner = page.add(QLabel(hint), 0)
    banner.setObjectName("infoBanner")
    banner.setTextFormat(Qt.TextFormat.PlainText)
    banner.setWordWrap(True)
    canvas.setAccessibleDescription(hint)
    selected = None
    raster = axis.images[0]
    row_count, column_count = raster.get_array().shape

    for artist in list(axis.lines):
        if artist.get_gid() == "cluster-cell-selection":
            artist.remove()
    # Contrasting outlines stay legible on both light and dark tiles.
    outlines = []
    for token, width in (("panel", 3.5), ("text", 1.5)):
        line = ScreenOnlyLine([], [], color=theme.color(token).name(), linewidth=width,
                              zorder=10, gid="cluster-cell-selection", label="_nolegend_")
        axis.add_line(line)
        line.set_in_layout(False)
        outlines.append(line)

    def show_source(_checked=False):
        if selected is None or window.page is not page or window.job is not None:
            return
        title, dataset = _worksheet(window, parent, cells.rows.dataset_uid)
        if dataset is None:
            window.status(qt("qt.cluster_source_unavailable"))
            return
        row_index, column_index = selected
        row = _worksheet_row(dataset, cells.rows, row_index)
        name = _worksheet_column(dataset, cells.columns, column_index)
        if row is None or name not in dataset.columns:
            window.status(qt("qt.cluster_source_unavailable"))
            return
        mask = window.row_filter.active_mask(window.project, dataset)
        if mask is not None and (row > len(mask) or not mask[row - 1]):
            window.status(qt("qt.kmeans_source_row_filtered"))
            return
        window.show_sheet("data", title)
        sheet = window.sheet
        column = sheet.model().frame.columns.get_loc(name)
        sheet.select_block(row - 1, column, row - 1, column)
        _focus_source(window, sheet, qt("qt.cluster_source_cell_opened", row=row, column=name, sheet=title))

    def show_observation(index):
        if window.page is page and window.job is None:
            _show_observation_source(window, parent, cells.observations, index)

    def distance_label(row, column):
        source = cells.observations
        menu.clear()
        names = {index: _observation_name(source, index) for index in (row, column)}
        for index, name in names.items():
            command = menu.addAction(name.replace("&", "&&"))
            command.triggered.connect(lambda _checked=False, target=index: show_observation(target))
        value = edit_text(raster.get_array()[row, column])
        return qt("qt.cluster_distance_selection", first=names[row], second=names[column], distance=value)

    def on_press(event):
        nonlocal selected
        if not _can_pick(window, page, event) or event.inaxes is not axis or legend_at(event) is not None:
            return
        x, y = event.xdata, event.ydata
        if x is None or y is None or not (0 <= x < column_count and 0 <= y < row_count):
            return
        event._trama_source_selected = True
        row, column = selected = int(y), int(x)
        if distance:
            label = distance_label(row, column)
        else:
            label = qt("qt.cluster_source_cell_label", row=int(cells.rows.positions[row]),
                       column=cells.columns.names_and_ids[column][0])
        banner.setText(label)
        canvas.setAccessibleDescription(label)
        for line in outlines:
            line.set_data([column, column + 1, column + 1, column, column],
                          [row, row, row + 1, row + 1, row])
        action.setEnabled(True)
        canvas.draw_idle()
        if event.dblclick:
            if not distance:
                show_source()
            elif row == column:
                show_observation(row)
            elif event.guiEvent is not None:
                menu.popup(event.guiEvent.globalPosition().toPoint())

    if not distance:
        action.triggered.connect(show_source)
    connection = canvas.mpl_connect("button_press_event", on_press)
    canvas.destroyed.connect(lambda: canvas.mpl_disconnect(connection))


def attach_graph_interactions(window, page, canvas, run):
    action = page.assignment_row_action
    action.setEnabled(False)
    parent = run if run.method == "Hierarchical clustering" else next(
        (item for item in window.project.runs if run.source and item.uid == run.source.analysis_id), None)
    if parent is None or parent.source is not None:
        action.setVisible(False)
        return

    for axis in canvas.figure.axes:
        if (cells := getattr(axis, PLOT_CELLS, None)) is not None:
            _attach_cells(window, page, canvas, axis, cells, parent)
            return
    panels = {axis: getattr(axis, PLOT_POINTS) for axis in canvas.figure.axes if hasattr(axis, PLOT_POINTS)}
    row_panels = {isinstance(points.source, SourceRows) for points in panels.values()}
    if row_panels == {True}:
        hint, caption = qt("qt.kmeans_source_row_hint"), qt("qt.kmeans_show_source_row")
    elif row_panels == {False}:
        hint, caption = qt("qt.cluster_source_column_hint"), qt("qt.cluster_show_source_column")
    else:
        hint, caption = qt("qt.cluster_source_hint"), qt("qt.cluster_show_source")
    if any(points.leaf_dimension is not None for points in panels.values()):
        hint = qt("qt.cluster_leaf_hint")
    action.setText(caption)
    prompt = qt("qt.kmeans_source_row_choice")
    banner = page.add(QLabel(hint), 0)
    banner.setObjectName("infoBanner")
    banner.setTextFormat(Qt.TextFormat.PlainText)
    banner.setWordWrap(True)
    choices = page.add(QComboBox(), 0)
    choices.setPlaceholderText(prompt)
    choices.setAccessibleName(prompt)
    choices.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    choices.hide()
    page.assignment_row_choices = choices

    # Keep one screen-only marker on each figure when its page is rebuilt.
    rings = {}
    for axis in panels:
        for artist in list(axis.lines):
            if artist.get_gid() == "cluster-source-selection":
                artist.remove()
        ring = ScreenOnlyLine([], [], linestyle="none", marker="o", markersize=13,
                              markerfacecolor="none", markeredgecolor=theme.color("hint_edge").name(),
                              markeredgewidth=2, zorder=10, gid="cluster-source-selection", label="_nolegend_",
                              clip_on=panels[axis].leaf_dimension is None)
        axis.add_line(ring)
        ring.set_in_layout(False)
        ring.set_visible(False)
        rings[axis] = ring
    nearby = []
    active_axis = None
    selected = None

    def label(index):
        points = panels[active_axis]
        group = int(points.groups[index]) if points.groups is not None else None
        if isinstance(points.source, SourceRows):
            key = "qt.kmeans_source_row_label" if group is not None else "qt.cluster_leaf_row"
            return qt(key, row=int(points.source.positions[index]), group=group)
        name, _ = points.source.names_and_ids[index]
        key = "qt.cluster_source_column_label" if group is not None else "qt.cluster_leaf_column"
        return qt(key, column=name, group=group)

    def select(index):
        nonlocal selected
        selected = index
        action.setEnabled(index is not None)
        if index is None:
            action.setText(caption)
        elif isinstance(panels[active_axis].source, SourceRows):
            action.setText(qt("qt.kmeans_show_source_row"))
        else:
            action.setText(qt("qt.cluster_show_source_column"))
        text = label(index) if index is not None else (prompt if nearby else hint)
        banner.setText(text)
        banner.setVisible(len(nearby) <= 1)
        canvas.setAccessibleDescription(text)
        for axis, ring in rings.items():
            active = axis is active_axis and index is not None
            if active:
                x, y = panels[axis].coordinates[index]
                ring.set_data([x], [y])
            ring.set_visible(active)
        canvas.draw_idle()

    def show_source(_checked=False):
        if selected is None or window.page is not page or window.job is not None:
            return
        _show_observation_source(window, parent, panels[active_axis].source, selected)

    def on_press(event):
        nonlocal active_axis
        if not _can_pick(window, page, event):
            return
        axis = event.inaxes
        if axis in panels:
            points = panels[axis]
            x, y = axis.transData.transform(points.coordinates).T
            left, bottom, right, top = axis.bbox.extents
            within = (x >= left) & (x <= right) & (y >= bottom) & (y <= top)
            radius = 8 * canvas.device_pixel_ratio
            hits = np.flatnonzero(within & (np.hypot(x - event.x, y - event.y) <= radius)).tolist()
        else:
            for axis, points in panels.items():
                hits = _leaf_labels_at(axis, points, event.x, event.y)
                if hits:
                    break
            else:
                return
        if hits and legend_at(event) is not None:
            return
        active_axis = axis
        nearby[:] = hits
        if hits and points.leaf_dimension is not None:
            event._trama_source_selected = True
        overlap = len(nearby) > 1
        with QSignalBlocker(choices):
            choices.clear()
            if overlap:
                choices.addItems([label(index) for index in nearby])
                choices.setCurrentIndex(-1)
            choices.setVisible(overlap)
        select(nearby[0] if len(nearby) == 1 else None)
        if selected is not None and event.dblclick:
            show_source()

    action.triggered.connect(show_source)
    choices.currentIndexChanged.connect(lambda index: select(nearby[index] if index >= 0 else None))
    connection = canvas.mpl_connect("button_press_event", on_press)
    canvas.destroyed.connect(lambda: canvas.mpl_disconnect(connection))
