"""Table views: the editable worksheet and the read-only result tables."""
import numpy as np
from PySide6.QtCore import QEvent, QItemSelection, QItemSelectionModel, QModelIndex, QRect, Qt
from PySide6.QtGui import QAction, QColor, QFont, QFontMetrics, QGuiApplication, QKeySequence, QPainter, QPen
from PySide6.QtWidgets import (QAbstractItemDelegate, QAbstractItemView, QApplication, QDialog, QDialogButtonBox,
                               QFormLayout, QHeaderView, QLabel, QLineEdit, QMenu, QSpinBox, QStyledItemDelegate,
                               QTableView, QToolButton, QVBoxLayout)

from analisi.grid_data import clipboard_decimal_mark, clipboard_rows, copy_block
from analisi.grid_headings import NATIVE_XY_FORMATS
from analisi.i18n import tr, ui
from analisi.worksheet_appearance import MAX_ROW_HEIGHT, MIN_ROW_HEIGHT

from . import theme
from .cell_clipboard import write_cell_text
from .classic_bar import FILLED_SELECTION_COMMANDS, SELECTION_COMMANDS
from .grid_context_menu import DELETE_KEY, add_command, run_menu, start_block
from .models import FrameModel, display, last_filled
from .strings import qt
from .text_format import GRID_MENU


def add_text_menu(menu, host):
    """The Text commands as a submenu of a grid's selection menu."""
    submenu = menu.addMenu(tr("command.text_menu"))
    for key in GRID_MENU:
        if key == "|":
            submenu.addSeparator()
        else:
            submenu.addAction(host.actions[key])


def _setup(view):
    view.setFont(theme.table_font())  # Tabular figures: the digits of a column line up.
    view.setAlternatingRowColors(False)
    view.setWordWrap(False)
    view.setCornerButtonEnabled(True)
    view.verticalHeader().setDefaultSectionSize(26)
    view.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
    view.horizontalHeader().setDefaultSectionSize(112)
    view.horizontalHeader().setMinimumSectionSize(40)
    view.horizontalHeader().setHighlightSections(False)
    view.verticalHeader().setHighlightSections(False)


def _styled_height(view):
    """Row height the biggest explicit text size asks for (0 when no text style sets a size)."""
    model = view.model()
    styles = getattr(model, "text_styles", None)
    largest = styles.largest_size(0) if styles else 0
    if not largest:
        return 0
    font = QFont(view.font())
    font.setPointSizeF(largest * model.text_scale)
    return QFontMetrics(font).height() + 4


def fit_rows(view):
    """Uniform row height: the table font, or the largest text size a style asks for if that is taller."""
    height = view.fontMetrics().height() + 4
    if isinstance(view, FrameView):
        height = max(height, round(26 * view.model().text_scale))
    view.verticalHeader().setDefaultSectionSize(max(height, _styled_height(view)))


def set_table_appearance(view, preference, zoom):
    family, size = preference
    base = size if size is not None else 9.5
    font = theme.table_font(base * zoom / 100)
    if family:
        font.setFamily(family)
    previous = view.font().pointSizeF()
    ratio = font.pointSizeF() / previous if previous > 0 else 1
    view.setFont(font)
    heading = view.horizontalHeader()
    heading.setFont(font)
    view.verticalHeader().setFont(font)
    view.model().refresh_text(scale=zoom / 100)  # An explicit text size follows the table zoom.
    if isinstance(view, WorksheetView):
        widths = [view.columnWidth(column) for column in range(heading.count())]
        heading.setDefaultSectionSize(round(112 * font.pointSizeF() / 9.5))
        for column, width in enumerate(widths):
            view.setColumnWidth(column, round(width * ratio))
        view.apply_row_heights(zoom)
        heading.updateGeometry()
        heading.viewport().update()
    else:
        fit_rows(view)
        view._fit_columns()
    if view.currentIndex().isValid():
        view.scrollTo(view.currentIndex())


def selection_box(view):
    """The rectangle around the selected cells as (top, left, bottom, right), or the current cell."""
    # The selection ranges, not every selected index: a whole 50 000 × 20 sheet stays instant.
    ranges = [item for item in view.selectionModel().selection() if not item.isEmpty()] \
        if view.selectionModel() else []
    if not ranges:
        current = view.currentIndex()
        if not current.isValid():
            return None
        return current.row(), current.column(), current.row(), current.column()
    return (min(item.top() for item in ranges), min(item.left() for item in ranges),
            max(item.bottom() for item in ranges), max(item.right() for item in ranges))


def select_grid_cells(view, command, section=None):
    model = view.model()
    current = view.currentIndex()
    if command == "select_sheet_cells":
        view.selectAll()
    elif current.isValid() and command == "select_data_row":
        view.selectRow(current.row())
    elif command == "select_data_column":
        column = current.column() if section is None else section
        if not 0 <= column < model.columnCount() or not model.rowCount():
            return
        if isinstance(view, WorksheetView) and column < len(model.bands):
            first, end = model.bands[column][:2]
            view.select_block(0, first, model.rowCount() - 1, end - 1,
                              current_row=max(0, current.row()), current_col=column)
        else:
            view.selectColumn(column)
    elif current.isValid() and command in FILLED_SELECTION_COMMANDS:
        _, row_step, column_step = FILLED_SELECTION_COMMANDS[command]
        extend_filled_selection(view, current, row_step, column_step)


def extend_filled_selection(view, current, row_step, column_step):
    """Extend from the selected edge along the active row or column, up to the first gap."""
    if view.state() == QAbstractItemView.State.EditingState:
        return
    model = view.model()
    frame = model.frame
    row, column = current.row(), current.column()
    top, left, bottom, right = selection_box(view)
    row_labels = isinstance(model, FrameModel)
    first_data_column = int(row_labels)
    if not (row < len(frame) and column < len(frame.columns) + first_data_column):
        return
    if row_step:
        start = bottom if row_step > 0 else top
        values = (frame.index.to_numpy(copy=False) if column < first_data_column
                  else frame.iloc[:, column - first_data_column].to_numpy(copy=False))
        if view.verticalHeader().hiddenSectionCount():
            visible = [index for index in range(len(values)) if not view.isRowHidden(index)]
            if start not in visible:
                return
            end = visible[last_filled(values[visible], visible.index(start), row_step)]
        else:
            end = last_filled(values, start, row_step)
        if end == start:
            return
        top, bottom = min(top, end), max(bottom, end)
        target = model.index(end, column)
    else:
        start = right if column_step > 0 else left
        values = frame.iloc[row].to_numpy(dtype=object, copy=False)
        if row_labels:
            indexed = np.empty(len(values) + 1, dtype=object)
            indexed[0], indexed[1:] = frame.index[row], values
            values = indexed
        if not 0 <= start < len(values):
            return
        if view.horizontalHeader().hiddenSectionCount():
            visible = [index for index in range(len(values)) if not view.isColumnHidden(index)]
            if start not in visible:
                return
            end = visible[last_filled(values[visible], visible.index(start), column_step)]
        else:
            end = last_filled(values, start, column_step)
        if end == start:
            return
        left, right = min(left, end), max(right, end)
        target = model.index(row, end)
    selection = QItemSelection(model.index(top, left), model.index(bottom, right))
    view.selectionModel().select(selection, QItemSelectionModel.SelectionFlag.ClearAndSelect)
    view.scrollTo(target)


class FrozenPaneHooks:
    """Fixed rows and columns (trama_qt/frozen_panes.py): a free view behaves as a plain table."""

    frozen_panes = None

    def _frozen(self):
        panes = self.frozen_panes
        return panes if panes is not None and panes.active() else None

    def scrollTo(self, index, hint=QAbstractItemView.ScrollHint.EnsureVisible):
        panes = self._frozen()
        if panes is None or not panes.scroll_to(index, hint):
            super().scrollTo(index, hint)

    def visualRect(self, index):
        panes = self._frozen()
        return super().visualRect(index) if panes is None else panes.visual_rect(index)

    def indexAt(self, point):
        panes = self._frozen()
        return super().indexAt(point) if panes is None else panes.index_at(point)

    def updateGeometries(self):
        super().updateGeometries()
        panes = self._frozen()
        if panes is not None:  # The scroll ranges start after the fixed part.
            panes.after_geometries()

    def edit(self, index, trigger=QAbstractItemView.EditTrigger.AllEditTriggers, event=None):
        panes = self._frozen()
        pane = panes.pane_for(index) if panes is not None else None
        if pane is not None:  # A fixed cell is edited where it is drawn.
            return pane.edit(index, trigger, event)
        return super().edit(index, trigger, event)


def paint_formula_columns(painter, view, header=None):
    """Match the expression's reference colours, even on fixed rows and columns."""
    area = header.viewport().rect() if header is not None else view.viewport().rect()

    def bounds(column):
        if header is not None:
            return QRect(header.sectionViewportPosition(column), 0, header.sectionSize(column), area.height())
        return QRect(view.columnViewportPosition(column), 0, view.columnWidth(column), area.height())

    target = view.formula_target
    if target is not None and target < view.model().columnCount() and not view.isColumnHidden(target):
        tint = theme.color("accent")
        tint.setAlpha(38)
        painter.fillRect(bounds(target), tint)
    for slot, column in enumerate(view.formula_columns):
        if view.isColumnHidden(column):
            continue
        rect = bounds(column)
        if not area.intersects(rect):
            continue
        ink = theme.formula_reference_color(slot)
        tint = QColor(ink)
        tint.setAlpha(30)
        painter.fillRect(rect, tint)
        painter.setPen(QPen(ink, 2, Qt.PenStyle.DashLine))
        left, right = rect.left() + 1, rect.right() - 1
        painter.drawLine(left, rect.top(), left, rect.bottom())
        painter.drawLine(right, rect.top(), right, rect.bottom())
        if header is not None:
            painter.fillRect(rect.left(), rect.bottom() - 2, rect.width(), 3, ink)


class WorksheetHeading(QHeaderView):
    """Draw the shared table, series and replicate headings over the worksheet columns."""

    def __init__(self, view):
        super().__init__(Qt.Orientation.Horizontal, view)
        self.view = view
        self.setSectionsClickable(True)
        self._group_pressed = False
        self.sectionClicked.connect(self._select_heading)
        self.setDefaultAlignment(Qt.AlignmentFlag.AlignCenter)

    def mousePressEvent(self, event):
        self._group_pressed = (event.button() == Qt.MouseButton.LeftButton
                               and event.modifiers() == Qt.KeyboardModifier.NoModifier
                               and event.position().y() < self._line_height())
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        column = self.logicalIndexAt(event.position().toPoint())
        model = self.model()
        if (event.button() == Qt.MouseButton.LeftButton and 0 <= column < len(model.bands)
                and model.bands[column][2].startswith("Group ") and not model.read_only):
            near_edge = self.sectionViewportPosition(column) + self.sectionSize(column) - event.position().x()
            if 4 < near_edge < self.sectionSize(column) - 4:
                tab = 2 if model.is_replicate(column) and event.position().y() >= 2 * self._line_height() else 1
                self.view.host.format_data_table(tab=tab, column=column)
                event.accept()
                return
        super().mouseDoubleClickEvent(event)

    def _select_heading(self, column):
        model = self.model()
        if self._group_pressed and 0 <= column < len(model.bands):
            first, end = model.bands[column][:2]
            if end - first > 1:
                select_grid_cells(self.view, "select_data_column", column)

    def sizeHint(self):
        hint = super().sizeHint()
        model = self.model()
        hint.setHeight(self._line_height() * (3 if model is not None and model.roles else 2))
        return hint

    def _line_height(self):
        return self.fontMetrics().height() + 5

    def paintEvent(self, event):
        model = self.model()
        if model is None:
            super().paintEvent(event)
            return
        painter = QPainter(self.viewport())
        painter.fillRect(event.rect(), theme.color("header"))
        start = self.logicalIndexAt(max(0, event.rect().left()))
        if start < 0:
            return
        height = self._line_height()
        medium = self.font()
        bold = QFont(medium)
        bold.setBold(True)
        selected = self.view.selectionModel().selection()
        series = ("#0c9c92", "#e8795d", "#6757a3", "#c99a1c", "#3f7fb5", "#8a8f98")

        def draw(rect, label, active=False, *, title=False, stripe=None):
            painter.fillRect(rect, theme.color("tint" if active else "panel" if title else "header"))
            painter.setPen(theme.color("border"))
            painter.drawRect(rect.adjusted(0, 0, -1, -1))
            if stripe is not None:
                painter.fillRect(rect.x() + 1, rect.y(), rect.width() - 1, 3, QColor(stripe))
            painter.setPen(theme.color("text"))
            painter.setFont(bold if active or (not title and rect.y() == 0) else medium)
            clip = rect.adjusted(4, 0, -4, 0)
            text = painter.fontMetrics().elidedText(label, Qt.TextElideMode.ElideRight, max(0, clip.width()))
            painter.drawText(clip, Qt.AlignmentFlag.AlignCenter, text)

        def includes(first, last):
            return any(first <= cells.right() and cells.left() <= last for cells in selected)

        column = start
        while column < self.count() and self.sectionViewportPosition(column) <= event.rect().right():
            if column >= len(model.bands):
                if model.dataset.table_format == "multivariable" and model.grows_columns():
                    left = self.sectionViewportPosition(column)
                    width = self.sectionSize(column)
                    letter = model.headerData(column, Qt.Orientation.Horizontal)
                    draw(QRect(left, 0, width, height), letter, includes(column, column))
                    draw(QRect(left, height, width, height), "", title=True)
                break
            first, stop, band, title = model.bands[column]
            left = self.sectionViewportPosition(first)
            width = self.sectionViewportPosition(stop - 1) + self.sectionSize(stop - 1) - left
            active = includes(first, stop - 1)
            stripe = series[(ord(band[-1]) - ord("A")) % len(series)] if band.startswith("Group ") else None
            draw(QRect(left, 0, width, height), model.band_label(first), active, stripe=stripe)
            draw(QRect(left, height, width, height), model.group_title(first), active, title=True)
            if model.roles:
                for subcolumn in range(max(first, start), stop):
                    left = self.sectionViewportPosition(subcolumn)
                    if left > event.rect().right():
                        break
                    active = includes(subcolumn, subcolumn)
                    rect = QRect(left, 2 * height, self.sectionSize(subcolumn), height)
                    draw(rect, model.subcolumn_label(subcolumn), active)
                    if active:
                        painter.fillRect(rect.x() + 1, rect.bottom() - 1, rect.width() - 1, 2, theme.color("accent"))
            column = stop
        paint_formula_columns(painter, self.view, self)


class PasteSpecialDialog(QDialog):
    """Filter tabular clipboard rows before pasting at the selected cell."""

    def __init__(self, parent, text, address):
        from PySide6.QtCore import QTimer
        from PySide6.QtGui import QShortcut
        from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QPlainTextEdit, QTabWidget, QWidget
        from .text_import import UnstackBox, add_conditions, filter_hint, filter_page, t, watch_conditions
        from .text_info import InfoImport
        from .text_placement import PlacementPane

        super().__init__(parent)
        self.rows = self.result_rows = self.imported_info = None
        self.result_excluded = None
        self.result_target = None
        self._selection = None
        self.setWindowTitle(ui("Paste Special"))
        body = theme.scroll_body(self)
        self.address = address
        self.heading = heading = QLabel(tr("interface.paste_into", address=address))
        heading.setTextFormat(Qt.TextFormat.PlainText)
        body.addWidget(heading)
        panels = QHBoxLayout()
        body.addLayout(panels)
        self.info = InfoImport(parent.host, text, table=parent.host.selected[1])
        self.tabs = QTabWidget()
        self.tabs.addTab(filter_page(self.info), qt("qt.text_info"))
        columns = QWidget()
        settings = QVBoxLayout(columns)
        self.unstack = UnstackBox()
        settings.addWidget(self.unstack)
        settings.addWidget(filter_hint("qt.indexed_hint"))
        column_range = QWidget()
        column_form = QFormLayout(column_range)
        column_form.setContentsMargins(0, 0, 0, 0)
        self.column_bounds = []
        for caption, minimum in (("First", 1), ("Last", 1), ("Skip after each", 0)):
            field = QSpinBox()
            field.setMinimum(minimum)
            self.column_bounds.append(field)
            column_form.addRow(t(caption), field)
        settings.addWidget(column_range)
        self.unstack.toggled.connect(column_range.setDisabled)
        values = QFormLayout()
        self.missing = QLineEdit()
        values.addRow(t("Missing code"), self.missing)
        self.mark_excluded = QCheckBox(t("Exclude with *"))
        values.addRow(self.mark_excluded)
        settings.addLayout(values)
        settings.addWidget(filter_hint("qt.indexed_paste"))
        settings.addStretch()
        self.tabs.addTab(filter_page(columns), t("Columns"))
        self.conditions = add_conditions(self.tabs, clipboard=True)
        self.placement = PlacementPane(parent)
        self.tabs.addTab(filter_page(self.placement), qt("qt.placement"))
        panels.addWidget(self.tabs, 1)
        right = QVBoxLayout()
        panels.addLayout(right, 1)
        self.count = QLabel()
        right.addWidget(self.count)
        form = QFormLayout()
        self.bounds = []
        for name, minimum in (("First row", 1), ("Last row", 1), ("Rows to skip", 0)):
            field = QSpinBox()
            field.setMinimum(minimum)
            self.bounds.append(field)
            form.addRow(ui(name), field)
        right.addLayout(form)
        right.addWidget(self.info.preview)
        self.shape = QLabel()
        self.shape.setWordWrap(True)
        right.addWidget(self.shape)
        right.addWidget(QLabel(qt("qt.paste_rows_preview")))
        self.preview = QPlainTextEdit()
        self.preview.setAccessibleName(qt("qt.text_data"))
        self.preview.setReadOnly(True)
        self.preview.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        right.addWidget(self.preview, 1)
        self.problem = QLabel()
        self.problem.setTextFormat(Qt.TextFormat.PlainText)
        self.problem.setObjectName("errorBanner")
        self.problem.setWordWrap(True)
        self.layout().addWidget(self.problem)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        paste = buttons.button(QDialogButtonBox.StandardButton.Ok)
        paste.setText(ui("Paste"))
        paste.setDefault(True)
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("setup.cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.layout().addWidget(buttons)
        QShortcut(QKeySequence("F1"), self, parent.host.show_shortcuts)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(160)
        self.timer.timeout.connect(self.refresh_preview)
        self.info.changed.connect(self.timer.start)
        self.unstack.watch(self.timer)
        watch_conditions(self.conditions, self.timer)
        self.placement.watch(self.timer)
        self.mark_excluded.toggled.connect(lambda: self.timer.start())
        self.missing.textChanged.connect(lambda: self.timer.start())
        for field in self.bounds + self.column_bounds:
            field.valueChanged.connect(lambda: self.timer.start())
        self.refresh_preview()
        theme.fit_dialog(self, 820, 640)

    def _read(self):
        selection = self.info.selection()
        if selection == self._selection:
            return
        previous_size = len(self.rows) if self.rows is not None else None
        previous_width = len(self.rows[0]) if self.rows else None
        self._selection = self.rows = self.imported_info = None
        text = self.info.text
        active = any(selection[:-1])
        self.info.preview.clear()
        self.info.preview.setVisible(active)
        if active:
            text, _, self.imported_info = self.info.read(self.info.table)
        self.rows = clipboard_rows(text)
        self.count.setText(tr("interface.clipboard_size", rows=len(self.rows), columns=len(self.rows[0])))
        for field in self.bounds:
            field.setMaximum(len(self.rows))
        if previous_size != len(self.rows):
            self.bounds[1].setValue(len(self.rows))
        for field in self.column_bounds:
            field.setMaximum(len(self.rows[0]))
        if previous_width != len(self.rows[0]):
            self.column_bounds[1].setValue(len(self.rows[0]))
        self._selection = selection

    def refresh_preview(self, *, full=False):
        from analisi.text_import import ImportOptions, TextImport
        from .text_import import translate_error

        try:
            self._read()
            target = self.placement.target()
            address = self.address if target is None else qt("qt.arrange_position", row=target[0] + 1,
                                                             column=target[1] + 1)
            self.heading.setText(tr("interface.paste_into", address=address))
            source = TextImport(self.rows, len(self.rows[0]), "\t")
            for box in self.conditions.values():
                box.column.bind(source, ())
            first, last, skip = (field.value() for field in self.bounds)
            left, right, step = (field.value() for field in self.column_bounds)
            mark = self.mark_excluded.isChecked()
            options = ImportOptions(
                header=False, first_row=first, last_row=last, skip_rows=skip,
                first_column=left, last_column=right, skip_columns=step, decimal="Comma",
                missing_code=self.missing.text(), mark_excluded=mark, leading_star=mark,
                row_conditions=tuple(box.rule() for box in self.conditions.values() if box.isChecked()),
                unstack=self.unstack.columns(source, ()), placement=self.placement.options())
            selection = source.plan(options)
            rows, excluded = source.fields(options, selection, limit=None if full else (12, 5))
        except ValueError as error:
            self.problem.setText(translate_error(str(error)))
            self.problem.show()
            self.preview.clear()
            self.shape.clear()
            if self.rows is None:
                self.count.clear()
            return None
        finally:
            self.timer.stop()
        self.problem.hide()
        width = len(selection.columns)
        summary = qt("qt.paste_shape", rows=len(selection.rows), cols=width)
        if options.unstack and (options.placement is None or options.placement.mode == "keep"):
            summary += " · " + qt("qt.indexed_span", first=selection.first_group,
                                  last=selection.first_group + width - 1)
        self.shape.setText(summary)
        preview = [row[:5] for row in rows[:12]]
        for row, col in excluded:
            if row >= 12:
                break
            if col < 5:
                preview[row][col] = "* " + preview[row][col]
        self.preview.setPlainText("\n".join("\t".join(row) for row in preview))
        if full:
            self.result_target = target
            self.result_excluded = excluded if mark else None
        return rows

    def accept(self):
        self.result_rows = self.refresh_preview(full=True)
        if self.result_rows is not None:
            super().accept()


class WorksheetRowHeader(QHeaderView):
    """Vertical numbered header supporting boundary height drag, contiguous block drag-reorder and menu."""

    GRIP_MARGIN = 4

    def __init__(self, view):
        super().__init__(Qt.Orientation.Vertical, view)
        self.view = view
        self.setSectionsClickable(True)
        self.setMouseTracking(True)
        self.setMinimumWidth(36)
        self.setDefaultAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
        self._mode = None
        self._press_pos = None
        self._resize_row = None
        self._resize_start_height = 0
        self._move_range = None
        self._move_anchor_row = None
        self._drop_row = None

    def paintSection(self, painter, rect, row):
        selection = self.view.selectionModel()
        if selection is None or not selection.rowIntersectsSelection(row, QModelIndex()):
            super().paintSection(painter, rect, row)
            return
        painter.save()
        painter.fillRect(rect, theme.color("tint"))
        painter.fillRect(rect.right() - 1, rect.top(), 2, rect.height(), theme.color("accent"))
        painter.setPen(theme.color("border"))
        painter.drawLine(rect.bottomLeft(), rect.bottomRight())
        font = self.font()
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(theme.color("text"))
        caption = self.model().headerData(row, Qt.Orientation.Vertical, Qt.ItemDataRole.DisplayRole)
        painter.drawText(rect.adjusted(1, 0, -2, 0), Qt.AlignmentFlag.AlignCenter, str(caption))
        painter.restore()

    def _data_rows(self):
        model = self.view.model()
        return len(model.frame) if model is not None else 0

    def _can_edit(self):
        model = self.view.model()
        return model is not None and not model.read_only

    def _can_reorder(self):
        return self._can_edit() and self.view.host.can_reorder_active_rows()

    def _resize_hit(self, y):
        data_rows = self._data_rows()
        if data_rows <= 0:
            return None
        row_at = self.logicalIndexAt(y)
        if 0 <= row_at < data_rows:
            prev = row_at - 1
            while prev >= 0 and self.isSectionHidden(prev):
                prev -= 1
            candidates = (prev, row_at) if prev >= 0 else (row_at,)
        else:
            last = data_rows - 1
            while last >= 0 and self.isSectionHidden(last):
                last -= 1
            candidates = (last,) if last >= 0 else ()
        for row in candidates:
            if 0 <= row < data_rows and not self.isSectionHidden(row):
                bottom = self.sectionViewportPosition(row) + self.sectionSize(row)
                if abs(y - bottom) <= self.GRIP_MARGIN:
                    return row
        return None

    def _insertion_row(self, y):
        data_rows = self._data_rows()
        if data_rows <= 0:
            return 0
        if y <= self.sectionViewportPosition(0):
            return 0
        row = self.logicalIndexAt(max(0, y))
        if row < 0 or row >= data_rows:
            return data_rows
        top = self.sectionViewportPosition(row)
        return row if y < top + self.sectionSize(row) / 2 else min(data_rows, row + 1)

    def drop_line_y(self, drop_row):
        data_rows = self._data_rows()
        if data_rows <= 0:
            return None
        if drop_row < data_rows:
            y = self.sectionViewportPosition(drop_row)
        else:
            last = data_rows - 1
            y = self.sectionViewportPosition(last) + self.sectionSize(last)
        return max(1, min(self.viewport().height() - 2, y))

    def _clear_drag(self):
        self._mode = None
        self._press_pos = None
        self._resize_row = None
        self._resize_start_height = 0
        self._move_range = None
        self._move_anchor_row = None
        self._drop_row = None
        self.unsetCursor()
        self.viewport().update()
        self.view.viewport().update()

    def cancel_drag(self):
        if self._mode is None:
            return False
        if self._mode == "resize" and self._resize_row is not None:
            self.resizeSection(self._resize_row, self._resize_start_height)
        self._clear_drag()
        return True

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            y = int(event.position().y())
            if self._can_edit():
                hit = self._resize_hit(y)
                if hit is not None:
                    self._mode = "resize"
                    self._press_pos = event.position().toPoint()
                    self._resize_row = hit
                    self._resize_start_height = self.sectionSize(hit)
                    self.setCursor(Qt.CursorShape.SplitVCursor)
                    event.accept()
                    return
            row = self.logicalIndexAt(y)
            data_rows = self._data_rows()
            if (0 <= row < data_rows and self._can_reorder()
                    and not (event.modifiers() & (Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.ControlModifier))):
                selection = self.view.selectionModel()
                box = self.view.box()
                if (box is not None and box[0] <= row <= box[2] < data_rows
                        and selection is not None and selection.isRowSelected(row, QModelIndex())):
                    self._move_range = (box[0], box[2] + 1)
                else:
                    self.view.selectRow(row)
                    self.view.setCurrentIndex(self.view.model().index(row, 0))
                    self._move_range = (row, row + 1)
                self._mode = "pending_move"
                self._press_pos = event.position().toPoint()
                self._move_anchor_row = row
                self._drop_row = None
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        y = int(event.position().y())
        if self._mode == "resize":
            zoom = getattr(self.view.host, "table_zoom", 100)
            min_px = max(MIN_ROW_HEIGHT, round(MIN_ROW_HEIGHT * zoom / 100))
            max_px = max(min_px, round(MAX_ROW_HEIGHT * zoom / 100))
            delta = y - self._press_pos.y()
            self.resizeSection(self._resize_row, max(min_px, min(max_px, self._resize_start_height + delta)))
            event.accept()
            return
        if self._mode == "pending_move":
            if (event.position().toPoint() - self._press_pos).manhattanLength() >= QApplication.startDragDistance():
                self._mode = "move"
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
                self._drop_row = self._insertion_row(y)
                self.viewport().update()
                self.view.viewport().update()
            event.accept()
            return
        if self._mode == "move":
            bar = self.view.verticalScrollBar()
            if y < 16:
                bar.setValue(bar.value() - 1)
            elif y > self.viewport().height() - 16:
                bar.setValue(bar.value() + 1)
            self._drop_row = self._insertion_row(y)
            self.viewport().update()
            self.view.viewport().update()
            event.accept()
            return
        if self._can_edit() and self._resize_hit(y) is not None:
            self.setCursor(Qt.CursorShape.SplitVCursor)
        else:
            self.unsetCursor()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._mode is not None:
            mode = self._mode
            if mode == "resize":
                row, start_px = self._resize_row, self._resize_start_height
                final_px = self.sectionSize(row)
                self._clear_drag()
                if final_px != start_px:
                    zoom = getattr(self.view.host, "table_zoom", 100)
                    base_h = max(MIN_ROW_HEIGHT, min(MAX_ROW_HEIGHT, round(final_px * 100 / zoom)))
                    self.view.host.set_row_height(row, base_h)
                event.accept()
                return
            if mode == "pending_move":
                anchor = self._move_anchor_row
                self._clear_drag()
                if anchor is not None and anchor < self._data_rows():
                    self.view.selectRow(anchor)
                    self.view.setCurrentIndex(self.view.model().index(anchor, 0))
                event.accept()
                return
            if mode == "move":
                start, stop = self._move_range
                drop = self._drop_row
                self._clear_drag()
                if drop is not None and not (start <= drop <= stop):
                    self.view.host.move_rows(start, stop, drop)
                event.accept()
                return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape and self.cancel_drag():
            event.accept()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self._mode == "move" and self._drop_row is not None:
            y = self.drop_line_y(self._drop_row)
            if y is not None:
                painter = QPainter(self.viewport())
                painter.setPen(QPen(theme.color("accent_dark"), 3))
                painter.drawLine(0, y, self.viewport().width(), y)

    def _menu(self, position):
        row = self.logicalIndexAt(position)
        data_rows = self._data_rows()
        if not 0 <= row < data_rows:
            return
        model = self.view.model()
        selection = self.view.selectionModel()
        if selection is not None and not selection.isRowSelected(row, QModelIndex()):
            self.view.selectRow(row)
            self.view.setCurrentIndex(model.index(row, 0))
        self.view.host.update_actions()
        menu = QMenu(self)
        menu.addAction(self.view.host.actions["move_rows_up"])
        menu.addAction(self.view.host.actions["move_rows_down"])
        menu.addAction(self.view.host.actions["move_rows_first"])
        menu.addAction(self.view.host.actions["move_rows_last"])
        menu.addAction(self.view.host.actions["reset_row_height"])
        start_block(menu)
        menu.addAction(self.view.host.actions["insert_row"])
        menu.addAction(self.view.host.actions["delete_rows"])
        run_menu(menu, self.viewport().mapToGlobal(position))


class WorksheetEditorDelegate(QStyledItemDelegate):
    """Keep the editor readable even in a manually shortened row."""

    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        col = index.column()
        bands = index.model().bands
        if col and col < len(bands) and col == bands[col][0] and bands[col][2].startswith("Group "):
            painter.save()
            painter.setPen(theme.color("field_hover"))
            painter.drawLine(option.rect.topLeft(), option.rect.bottomLeft())
            painter.restore()

    def createEditor(self, parent, option, index):
        editor = super().createEditor(parent, option, index)
        if isinstance(editor, QLineEdit):
            editor.setObjectName("worksheetEditor")
            editor.setFont(index.data(Qt.ItemDataRole.FontRole) or option.font)
        return editor

    def eventFilter(self, editor, event):
        if event.type() == QEvent.Type.KeyPress and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            # Qt queues the commit. Shift or Ctrl may already be released when closeEditor runs.
            editor.setProperty("worksheetEnterModifiers", event.modifiers().value)
        return super().eventFilter(editor, event)

    def updateEditorGeometry(self, editor, option, index):
        super().updateEditorGeometry(editor, option, index)
        if not isinstance(editor, QLineEdit):
            return
        rect = editor.geometry()
        available = editor.parentWidget().rect()
        height = min(available.height(), max(rect.height(), editor.sizeHint().height()))
        if height > rect.height():
            top = max(available.top(), min(rect.center().y() - height // 2, available.bottom() - height + 1))
            editor.setGeometry(rect.x(), top, rect.width(), height)


class WorksheetView(FrozenPaneHooks, QTableView):
    """The data grid: typing, F2 and double click edit; Ctrl+C/X/V and Delete work on the selection."""

    def __init__(self, model, host, parent=None):
        super().__init__(parent)
        self.host = host
        self.formula_columns = ()
        self.formula_target = None
        self._custom_height_rows = set()
        self._hidden_mask = None
        self._temporarily_revealed_row = None
        self._row_filter_generation = 0
        heading = WorksheetHeading(self)
        self.setHorizontalHeader(heading)
        self.setVerticalHeader(WorksheetRowHeader(self))
        self.setModel(model)
        _setup(self)
        self.setObjectName("classicWorksheet")
        self.addActions([host.actions[key] for key in SELECTION_COMMANDS])
        self.setItemDelegate(WorksheetEditorDelegate(self))
        fit_rows(self)
        self.format_corner = QToolButton(self)
        self.format_corner.setObjectName("worksheetFormatCorner")
        action = host.actions["format_data_table"]
        self.format_corner.setToolTip(action.toolTip())
        self.format_corner.clicked.connect(action.trigger)
        self.format_corner.setEnabled(action.isEnabled())
        action.enabledChanged.connect(self.format_corner.setEnabled)
        kind = model.dataset.table_format
        if "xy" in kind.casefold():
            self.format_corner.setText("XY")
            self.format_corner.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        else:
            self.format_corner.setIcon(theme.classic_icon("data"))
        self.format_corner.setAccessibleName(qt("qt.format_data_table"))
        self._title_settings = None
        self._title_columns = ()
        self._hidden_row_titles = set()
        model.modelReset.connect(self.apply_heading_format)
        self.apply_heading_format()
        self.selectionModel().selectionChanged.connect(self._selection_changed)
        model.headerDataChanged.connect(lambda *_: heading.updateGeometry())
        self.setSelectionMode(QAbstractItemView.SelectionMode.ContiguousSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.AnyKeyPressed
                             | QAbstractItemView.EditTrigger.DoubleClicked
                             | QAbstractItemView.EditTrigger.EditKeyPressed)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._context_menu)
        self.horizontalHeader().sectionDoubleClicked.connect(self.host.rename_column)
        heading.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        heading.customContextMenuRequested.connect(self._heading_menu)
        self.selectionModel().currentChanged.connect(lambda current, _: self.host.cell_changed(current))
        for sequence, handler in ((QKeySequence.StandardKey.Copy, self.copy),
                                  (QKeySequence.StandardKey.Cut, self.cut),
                                  (QKeySequence.StandardKey.Paste, self.paste)):
            action = QAction(self)
            action.setShortcut(sequence)
            action.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)
            action.triggered.connect(handler)
            self.addAction(action)

    def updateGeometries(self):
        super().updateGeometries()
        if hasattr(self, "format_corner"):
            header, rows = self.horizontalHeader(), self.verticalHeader()
            height = max(1, header.height() - header._line_height())
            self.format_corner.setGeometry(rows.x(), header.y(), rows.width(), height)
            self.format_corner.raise_()

    def _selection_changed(self, *_):
        self.host.cell_changed(self.currentIndex())
        self.verticalHeader().viewport().update()
        self.horizontalHeader().viewport().update()
        self.host.update_actions()

    def apply_row_heights(self, zoom=100):
        header = self.verticalHeader()
        model = self.model()
        if model is None:
            return
        fit_rows(self)
        default_height = header.defaultSectionSize()
        data_rows = len(model.frame)
        wanted = {row: max(MIN_ROW_HEIGHT, round(height * zoom / 100))
                  for row, height in model.dataset.row_heights.items() if 0 <= row < data_rows}
        for row in self._custom_height_rows - wanted.keys():
            if row < model.rowCount():
                header.resizeSection(row, default_height)
        for row, height in wanted.items():
            header.resizeSection(row, height)
        self._custom_height_rows = set(wanted)

    def select_block(self, top, left, bottom, right, *, current_row=None, current_col=None):
        model = self.model()
        selection = self.selectionModel()
        if model is None or selection is None:
            return
        top = max(0, min(top, model.rowCount() - 1))
        bottom = max(top, min(bottom, model.rowCount() - 1))
        left = max(0, min(left, model.columnCount() - 1))
        right = max(left, min(right, model.columnCount() - 1))
        row_cur = top if current_row is None else max(top, min(bottom, current_row))
        col_cur = left if current_col is None else max(left, min(right, current_col))
        selection.select(QItemSelection(model.index(top, left), model.index(bottom, right)),
                         QItemSelectionModel.SelectionFlag.ClearAndSelect)
        selection.setCurrentIndex(model.index(row_cur, col_cur), QItemSelectionModel.SelectionFlag.NoUpdate)

    def box(self):
        return selection_box(self)

    def set_row_filter_mask(self, visible_mask, data_rows):
        """Show/hide only physical data rows ``0..data_rows-1`` using minimal Qt header updates."""
        total_model_rows = self.model().rowCount()
        new_hidden = None if visible_mask is None else np.asarray(~np.asarray(visible_mask, dtype=bool), dtype=bool)
        if new_hidden is not None and len(new_hidden) != data_rows:
            new_hidden = new_hidden[:data_rows]
        prev = self._hidden_mask
        revealed = self._temporarily_revealed_row
        self._temporarily_revealed_row = None
        vh = self.verticalHeader()
        self.setUpdatesEnabled(False)
        vh.blockSignals(True)
        try:
            if new_hidden is None:
                if prev is not None:
                    for row in np.flatnonzero(prev[:total_model_rows]):
                        self.setRowHidden(int(row), False)
                elif vh.hiddenSectionCount():
                    for row in range(total_model_rows):
                        if self.isRowHidden(row):
                            self.setRowHidden(row, False)
                self._hidden_mask = None
            elif prev is None:
                for row in np.flatnonzero(new_hidden):
                    self.setRowHidden(int(row), True)
                self._hidden_mask = new_hidden.copy()
            else:
                common = min(len(prev), data_rows)
                diff = prev[:common] ^ new_hidden[:common]
                for row in np.flatnonzero(diff):
                    idx = int(row)
                    self.setRowHidden(idx, bool(new_hidden[idx]))
                if len(prev) > data_rows:
                    for row in np.flatnonzero(prev[data_rows:total_model_rows]):
                        self.setRowHidden(int(row) + data_rows, False)
                elif len(prev) < data_rows:
                    for row in np.flatnonzero(new_hidden[common:data_rows]):
                        self.setRowHidden(int(row) + common, True)
                self._hidden_mask = new_hidden.copy()
            if revealed is not None and 0 <= revealed < total_model_rows:
                should_hide = bool(new_hidden[revealed]) if (new_hidden is not None and revealed < len(new_hidden)) else False
                self.setRowHidden(revealed, should_hide)
        finally:
            vh.blockSignals(False)
            self.setUpdatesEnabled(True)
        self._row_filter_generation += 1
        vh.updateGeometry()
        self.updateGeometries()
        if self.frozen_panes is not None:
            self.frozen_panes.sync_hidden_rows()

    def restore_temporary_row(self):
        """Re-hide any row temporarily revealed for navigation, keeping the active row filter intact."""
        prev = self._temporarily_revealed_row
        if prev is None:
            return
        self._temporarily_revealed_row = None
        model = self.model()
        if model is None or not (0 <= prev < model.rowCount()):
            return
        should_hide = bool(self._hidden_mask[prev]) if (self._hidden_mask is not None and prev < len(self._hidden_mask)) else False
        if self.isRowHidden(prev) != should_hide:
            self.setRowHidden(prev, should_hide)
            self.verticalHeader().updateGeometry()
            self.updateGeometries()
            if self.frozen_panes is not None:
                self.frozen_panes.sync_hidden_rows()

    def reveal_row_temporarily(self, row: int) -> bool:
        """Temporarily show one filter-hidden row for navigation without altering the saved view filter."""
        model = self.model()
        if model is None or not (0 <= row < model.rowCount()):
            return False
        if self._temporarily_revealed_row is not None and self._temporarily_revealed_row != row:
            self.restore_temporary_row()
        if not self.isRowHidden(row):
            return self._temporarily_revealed_row == row
        self.setRowHidden(row, False)
        self._temporarily_revealed_row = row
        self.verticalHeader().updateGeometry()
        self.updateGeometries()
        if self.frozen_panes is not None:
            self.frozen_panes.sync_hidden_rows()
        return True

    def visible_rows_in_range(self, top, bottom):
        if self._hidden_mask is None and not self.verticalHeader().hiddenSectionCount():
            return None
        return [row for row in range(top, bottom + 1) if not self.isRowHidden(row)]

    def nearest_visible_row(self, row, *, data_rows=None):
        model = self.model()
        if model is None:
            return None
        total = model.rowCount()
        limit = total if data_rows is None else min(total, max(0, data_rows))
        if limit > 0:
            start = max(0, min(row, limit - 1))
            for cand in range(start, limit):
                if not self.isRowHidden(cand):
                    return cand
            for cand in range(start - 1, -1, -1):
                if not self.isRowHidden(cand):
                    return cand
        for cand in range(limit, total):
            if not self.isRowHidden(cand):
                return cand
        return None

    def visible_destination_rows(self, start_row, count):
        if count <= 0:
            return []
        model = self.model()
        total = model.rowCount()
        rows = []
        cursor = max(0, start_row)
        while cursor < total and len(rows) < count:
            if not self.isRowHidden(cursor):
                rows.append(cursor)
            cursor += 1
        while len(rows) < count:
            rows.append(cursor)
            cursor += 1
        return rows

    def apply_heading_format(self):
        model = self.model()
        settings = model.dataset.worksheet_titles
        structure = tuple(model.column_tokens)
        changed = settings != self._title_settings or structure != self._title_columns
        heading = self.horizontalHeader()
        hidden = {column for column, (_, _, band, _) in enumerate(model.bands)
                  if band == "Row titles" and not settings.show_rows}
        for column in self._hidden_row_titles - hidden:
            if column < model.columnCount():
                self.setColumnHidden(column, False)
        for column in hidden:
            self.setColumnHidden(column, True)
        self._hidden_row_titles = hidden
        self._title_columns = structure
        # A short replicate heading can be far narrower than a date or a stored number.
        # Bound the work to roughly the first screen, even for very long worksheets.
        sample = range(min(32, len(model.frame))) if model.dataset.table_format.casefold() in NATIVE_XY_FORMATS else ()
        cells = self.fontMetrics()
        for column, (first, stop, band, _) in enumerate(model.bands):
            if changed and settings.automatic_widths and not self.isColumnHidden(column):
                span = stop - first
                minimum = 76 if band == "Row titles" else 73 if span > 1 else 92 if model.roles else 105
                font = heading.font()
                font.setBold(True)
                metrics = QFontMetrics(font)
                title_width = max(metrics.horizontalAdvance(text) for text in
                                  (model.band_label(first), model.group_title(first))) + 16
                sub_width = metrics.horizontalAdvance(model.subcolumn_label(column)) + 16
                value_width = max((cells.horizontalAdvance(model.index(r, column).data()[:64])
                                   for r in sample), default=0) + 16
                self.setColumnWidth(column, max(minimum, min(248, max(title_width // span, sub_width, value_width))))
        current = self.currentIndex()
        if current.isValid() and self.isColumnHidden(current.column()):
            visible = next((c for c in range(model.columnCount()) if not self.isColumnHidden(c)), None)
            if visible is not None:
                self.setCurrentIndex(model.index(current.row(), visible))
        self._title_settings = settings
        heading.viewport().update()

    def refresh_text(self, text_styles=None):
        """Draw the text styles again (undo, redo, a new format); selection and scrolling stay."""
        self.model().refresh_text(text_styles)
        self.apply_row_heights(round(self.model().text_scale * 100))

    def highlight_formula_columns(self, columns, target=None):
        if (self.formula_columns, self.formula_target) == (columns, target):
            return
        self.formula_columns, self.formula_target = columns, target
        panes = getattr(self, "frozen_panes", None)
        views = [self, *panes.parts.values()] if panes is not None else [self]
        for view in views:
            view.horizontalHeader().viewport().update()
            view.viewport().update()

    def paintEvent(self, event):
        super().paintEvent(event)
        model = self.model()
        if model is None or not model.columnCount():
            return
        painter = QPainter(self.viewport())
        last = model.columnCount() - 1
        edge = max(0, self.columnViewportPosition(last) + self.columnWidth(last))
        if edge < self.viewport().width():
            blank = self.viewport().rect().adjusted(edge, 0, 0, 0)
            painter.fillRect(blank, theme.color("panel"))
            painter.setPen(theme.color("grid"))
            for x in range(edge, blank.right() + 1, 96):
                painter.drawLine(x, blank.top(), x, blank.bottom())
            start = self.rowAt(0)
            for row in range(max(0, start), model.rowCount()):
                y = self.rowViewportPosition(row) + self.rowHeight(row) - 1
                if y > blank.bottom():
                    break
                painter.drawLine(edge, y, blank.right(), y)
        paint_formula_columns(painter, self)
        selection = self.selectionModel()
        painter.setPen(QPen(theme.color("accent_dark"), 2))
        for cells in selection.selection():
            rect = self.visualRect(cells.topLeft()).united(self.visualRect(cells.bottomRight()))
            painter.drawRect(rect.adjusted(1, 1, -1, -1))
        current = self.currentIndex()
        if current.isValid():
            rect = self.visualRect(current).adjusted(1, 1, -1, -1)
            painter.setPen(QPen(theme.color("text"), 2))
            painter.drawRect(rect)
        header = self.verticalHeader()
        if isinstance(header, WorksheetRowHeader) and header._mode == "move" and header._drop_row is not None:
            y = header.drop_line_y(header._drop_row)
            if y is not None:
                painter.setPen(QPen(theme.color("accent_dark"), 3))
                painter.drawLine(0, y, self.viewport().width(), y)

    def keyPressEvent(self, event):
        header = self.verticalHeader()
        if event.key() == Qt.Key.Key_Escape and isinstance(header, WorksheetRowHeader) and header.cancel_drag():
            event.accept()
            return
        if (event.text() == "=" and self.state() != QAbstractItemView.State.EditingState
                and not (event.modifiers() & (Qt.KeyboardModifier.ControlModifier
                                              | Qt.KeyboardModifier.AltModifier | Qt.KeyboardModifier.MetaModifier))
                and self.currentIndex().isValid() and not self.model().read_only
                and self.host.edit_formula_in_column(self.currentIndex().column())):
            return
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace) and self.state() != QAbstractItemView.State.EditingState:
            self.clear()
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.state() != QAbstractItemView.State.EditingState:
            self._advance_enter(event.modifiers())
            event.accept()
            return
        super().keyPressEvent(event)

    def _advance_enter(self, modifiers):
        current = self.currentIndex()
        if not current.isValid():
            return
        model = self.model()
        row, column = current.row(), current.column()
        first, end = (model.bands[column][:2] if column < len(model.bands) else (column, column + 1))
        step = -1 if modifiers & Qt.KeyboardModifier.ShiftModifier else 1
        if modifiers & Qt.KeyboardModifier.ControlModifier:
            row += step
        elif first <= column + step < end:
            column += step
        else:
            row += step
            column = first if step > 0 else end - 1
        while 0 <= row < model.rowCount() and self.isRowHidden(row):
            row += step
        while 0 <= column < model.columnCount() and self.isColumnHidden(column):
            column += step
        target = model.index(row, column)
        if target.isValid() and not self.isRowHidden(row) and not self.isColumnHidden(column):
            self.setCurrentIndex(target)

    def closeEditor(self, editor, hint):
        if hint == QAbstractItemDelegate.EndEditHint.SubmitModelCache:
            modifiers = Qt.KeyboardModifier(editor.property("worksheetEnterModifiers") or 0)
            super().closeEditor(editor, QAbstractItemDelegate.EndEditHint.NoHint)
            self._advance_enter(modifiers)
            return
        super().closeEditor(editor, hint)

    def copy(self):
        box = self.box()
        model = self.model()
        if box is None:
            return False
        top, left, bottom, right = box
        right = min(right, len(model.frame.columns) - 1)
        if right < left:
            return False
        visible_rows = self.visible_rows_in_range(top, bottom)
        if visible_rows is not None and not visible_rows:
            return False
        try:
            text = copy_block(model.frame, (top, left, bottom, right), model.excluded,
                              decimal_mark=clipboard_decimal_mark(), visible_rows=visible_rows)
        except ValueError as error:
            self.host.error(error)
            return False
        if write_cell_text(text):
            return True
        self.host.error(qt("qt.cell_clipboard_failed"))
        return False

    def cut(self):
        if self.copy():
            self.clear()

    def paste(self, *, transpose=False, special=False):
        text = QGuiApplication.clipboard().text()
        current = self.currentIndex()
        destination = None
        if not text or not current.isValid():
            return
        try:
            if special:
                from analisi.data import MAX_ENTRY
                if len(text) > MAX_ENTRY:
                    raise ValueError("The clipboard block exceeds the size limit.")
                header = self.model().headerData(current.column(), Qt.Orientation.Horizontal)
                address = " · ".join(str(header).splitlines())
                dialog = PasteSpecialDialog(self, text, f"{address} · {current.row() + 1}")
                try:
                    if dialog.exec() != QDialog.DialogCode.Accepted:
                        return
                    rows, info = dialog.result_rows, dialog.imported_info
                    excluded = dialog.result_excluded
                    destination = dialog.result_target
                finally:
                    dialog.deleteLater()
            else:
                rows = clipboard_rows(text, transpose=transpose)
        except ValueError as error:
            self.host.error(error)
            return
        hidden_active = bool(self.verticalHeader().hiddenSectionCount())
        start_row, start_col = destination or (current.row(), current.column())
        if hidden_active and destination is None:
            box = self.box()
            if box is not None and (box[0] != box[2] or box[1] != box[3]):
                sel_visible = self.visible_rows_in_range(box[0], box[2]) or []
                if len(sel_visible) >= 1 and len(rows) > 1:
                    start_row, start_col = sel_visible[0], box[1]
            if self.isRowHidden(start_row):
                nearest = self.nearest_visible_row(start_row, data_rows=len(self.model().frame))
                if nearest is None:
                    return
                start_row = nearest
        label = "Paste special" if special else "Paste transpose" if transpose else "Paste"
        target_rows = self.visible_destination_rows(start_row, len(rows)) if hidden_active else None
        kwargs = {"info": info} if special and info is not None else {}
        if special and excluded is not None:
            kwargs["paste_excluded"] = excluded
        self.host.paste_cells(start_row, start_col, rows, label=label, target_rows=target_rows, **kwargs)

    def clear(self):
        box = self.box()
        if box is None:
            return
        target_rows = None
        if self.verticalHeader().hiddenSectionCount():
            data_bottom = min(box[2], len(self.model().frame) - 1)
            target_rows = [row for row in range(box[0], data_bottom + 1) if not self.isRowHidden(row)]
            if not target_rows:
                return
        self.host.clear_cells(box, target_rows=target_rows)

    def _editing(self):
        """The bar's rule for editing commands: a worksheet that is not frozen and no calculation running."""
        model = self.model()
        return model is not None and not model.read_only and getattr(self.host, "job", None) is None

    def _can_rename_column(self, column):
        indices = self.model().dataset.source_indices
        return self._editing() and 0 <= column < len(indices) and indices[column] is not None

    def can_freeze_formula(self, column):
        model = self.model()
        return (model is not None and not model.read_only and column in model.calculated
                and self.host.formula_editor is None and model.dataset.can_freeze_worksheet_formula(column))

    def _add_freeze_action(self, menu, column):
        if self.can_freeze_formula(column):
            add_command(menu, tr("worksheet.formula.freeze"), lambda: self.host.freeze_worksheet_formula(column),
                        enabled=self._editing())

    def _can_series_column(self, column):
        model = self.model()
        if model is None or model.read_only or column < 0:
            return False
        if column == len(model.frame.columns):
            return model.grows_columns()
        if column > len(model.frame.columns):
            return False
        return column not in model.calculated and column not in model.locked and model.numeric[column]

    def _can_sort_column(self, column):
        model = self.model()
        if model is None or model.read_only or column < 0 or column >= len(model.frame.columns):
            return False
        if column in model.calculated:
            return False
        indices = model.dataset.source_indices
        if column >= len(indices) or indices[column] is None:
            return False
        return self.host.can_reorder_active_rows()

    def _heading_menu(self, position, heading=None):
        heading = heading or self.horizontalHeader()
        self.host.update_actions()  # The menu reads the same states as the bar.
        bar = self.host.actions
        menu = QMenu(self)
        column = heading.logicalIndexAt(position)
        model = self.model()
        indices = model.dataset.source_indices
        data_column = 0 <= column < len(model.frame.columns)
        # Column: its width, its name, its properties.
        if 0 <= column < model.columnCount():
            add_command(menu, qt("qt.column_width"), lambda: self.host.change_column_width(column=column),
                        enabled=bar["column_width"].isEnabled())
        if not model.read_only and 0 <= column < len(indices) and indices[column] is not None:
            add_command(menu, qt("qt.rename_column"), lambda: self.host.rename_column(column),
                        enabled=self._can_rename_column(column))
            if bar["variable_properties"].isEnabled():
                add_command(menu, tr("command.variable_properties"),
                            lambda: self.host.edit_variable_properties(column))
        # Data of the whole column. No key is written: the keys of these commands act on the selection.
        start_block(menu)
        if self._can_series_column(column):
            add_command(menu, qt("qt.create_numeric_series"),
                        lambda: self.host.create_numeric_series(column=column, start_row=0, full_column=True),
                        enabled=bar["create_numeric_series"].isEnabled())
        if self._can_sort_column(column):
            add_command(menu, qt("qt.sort_rows"), lambda: self.host.sort_rows(column=column),
                        enabled=bar["sort_rows"].isEnabled())
        if data_column and getattr(self.host, "row_filter", None) is not None:
            add_command(menu, qt("qt.filter_rows"), lambda: self.host.filter_rows(column=column),
                        enabled=bar["filter_rows"].isEnabled())
            if self.host.row_filter.has_active_filter():
                menu.addAction(bar["clear_row_filter"])
        self._add_freeze_action(menu, column)
        if data_column:
            add_command(menu, qt("qt.formula_dependencies"),
                        lambda: self.host.open_formula_dependencies(column=column),
                        enabled=bar["formula_dependencies"].isEnabled())
        run_menu(menu, heading.viewport().mapToGlobal(position))

    def _context_menu(self, position):
        index = self.indexAt(position)
        if index.isValid() and not self.selectionModel().isSelected(index):
            self.setCurrentIndex(index)
        self.host.update_actions()  # The menu reads the same states as the bar.
        bar = self.host.actions
        menu = QMenu(self)
        # Clipboard. The keys written are those the grid itself answers to; icons in the colour of the text.
        for label, handler, key, keys, icon in (
                (tr("command.cut_cells"), self.cut, "cut", QKeySequence.StandardKey.Cut, "scissors"),
                (tr("command.copy_cells"), self.copy, "copy", QKeySequence.StandardKey.Copy, "copy"),
                (tr("ribbon.paste"), self.paste, "paste", QKeySequence.StandardKey.Paste, "clipboard-paste"),
                (ui("Paste Special…"), lambda: self.paste(special=True), "paste_special",
                 bar["paste_special"].shortcut(), None),
                (ui("Paste Transpose"), lambda: self.paste(transpose=True), "paste_transpose",
                 bar["paste_transpose"].shortcut(), None),
                (tr("command.clear_selected_cells"), self.clear, "clear_cells", DELETE_KEY, None)):
            add_command(menu, label, handler, enabled=bar[key].isEnabled(), keys=keys,
                        icon=theme.icon(icon) if icon else None)
        # Structure: cells, rows, columns.
        start_block(menu)
        for key in ("insert_cells", "delete_cells", "insert_row", "delete_rows", "insert_column", "delete_columns"):
            menu.addAction(bar[key])
        current_column = self.currentIndex().column()
        add_command(menu, qt("qt.rename_column"), lambda: self.host.rename_column(current_column),
                    enabled=self._can_rename_column(current_column))
        # Data.
        start_block(menu)
        column = index.column() if index.isValid() else current_column
        if self._can_series_column(column):
            menu.addAction(bar["create_numeric_series"])
        self._add_freeze_action(menu, index.column() if index.isValid() else self.columnAt(position.x()))
        add_command(menu, tr("command.toggle_exclusion"), self.host.toggle_exclusion,
                    enabled=bar["exclude"].isEnabled(), keys=bar["exclude"].shortcut())
        # Format.
        start_block(menu)
        for key in ("cell_background", "clear_cell_background", "conditional_formatting", "number_format"):
            menu.addAction(bar[key])
        add_text_menu(menu, self.host)
        run_menu(menu, self.viewport().mapToGlobal(position))


class FrameView(FrozenPaneHooks, QTableView):
    """A result table with copy (tab-separated, decimal point as in the classic grid)."""

    def __init__(self, frame, formatters=None, parent=None, *, backgrounds=None, number_formats=None,
                 text_styles=None, host=None, header_labels=None, result_display=None, cell_labels=None,
                 conditional_rules=(), analysis_id="", table_key=""):
        super().__init__(parent)
        self.host = host
        self.context_actions = None  # callable(current index) -> actions placed first in the cell menu
        self.setModel(FrameModel(frame, formatters, self, backgrounds=backgrounds, number_formats=number_formats,
                                 text_styles=text_styles, header_labels=header_labels, result_display=result_display,
                                 cell_labels=cell_labels, conditional_rules=conditional_rules,
                                 analysis_id=analysis_id, table_key=table_key))
        _setup(self)
        from .result_conditional_formatting import ResultCellDelegate

        self.setItemDelegate(ResultCellDelegate(self))
        self.setSelectionMode(QAbstractItemView.SelectionMode.ContiguousSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.verticalHeader().setVisible(False)
        if self.model().text_styles:
            fit_rows(self)
        self._fit_columns()
        action = QAction(self)
        action.setShortcut(QKeySequence.StandardKey.Copy)
        action.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)
        action.triggered.connect(self.copy)
        self.addAction(action)
        if host is not None:
            self.addActions([host.actions[key] for key in SELECTION_COMMANDS])
            self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            self.customContextMenuRequested.connect(self._context_menu)

    def _context_menu(self, position):
        index = self.indexAt(position)
        if index.isValid() and not self.selectionModel().isSelected(index):
            self.setCurrentIndex(index)  # As in the worksheet: the clicked cell, unless it is in the selection.
        self.host.update_actions()
        menu = QMenu(self)
        extra = list(self.context_actions(self.currentIndex())) if self.context_actions is not None else []
        for action in extra:  # commands of one analysis on the current cell (e.g. Show source rows…)
            menu.addAction(action)
        start_block(menu)
        add_command(menu, tr("command.copy_cells"), self.copy, keys=QKeySequence.StandardKey.Copy,
                    icon=theme.icon("copy"), enabled=selection_box(self) is not None)  # Also while calculating.
        start_block(menu)
        for key in ("cell_background", "clear_cell_background", "conditional_formatting", "number_format"):
            menu.addAction(self.host.actions[key])
        add_text_menu(menu, self.host)
        run_menu(menu, self.viewport().mapToGlobal(position))

    def set_backgrounds(self, backgrounds):
        model = self.model()
        model.backgrounds = backgrounds
        if model.rowCount():
            model.dataChanged.emit(model.index(0, 0), model.index(model.rowCount() - 1, model.columnCount() - 1))

    def set_conditional_rules(self, rules, *, analysis_id="", table_key=""):
        self.model().set_conditional_rules(rules, analysis_id=analysis_id, table_key=table_key)

    def set_text_styles(self, text_styles):
        """Display only; the row height follows the largest size, the columns are fitted to the new fonts."""
        model = self.model()
        if text_styles == model.text_styles:
            return
        model.refresh_text(text_styles)
        fit_rows(self)
        self._fit_columns()

    def set_number_formats(self, number_formats):
        """Display only; the columns are fitted again to the new texts, the selection and scrolling stay."""
        model = self.model()
        if model.formats.formats == dict(number_formats or {}):
            return
        model.set_number_formats(number_formats)
        self._fit_columns()

    def _fit_columns(self):
        model = self.model()
        metrics = self.fontMetrics()
        scale = self.font().pointSizeF() / 9.5
        for column in range(model.columnCount()):
            title = str(model.headerData(column, Qt.Orientation.Horizontal) or "")
            widths = [metrics.horizontalAdvance(title)]
            for row in range(min(model.rowCount(), 100)):
                index = model.index(row, column)
                text = model.data(index) or ""
                font = model.data(index, Qt.ItemDataRole.FontRole)
                cell = QFontMetrics(font.resolve(self.font())) if font is not None else metrics
                widths.append(cell.horizontalAdvance(text))
            width = max(widths or [40]) + 24
            self.setColumnWidth(column, max(round(70 * scale), min(round(360 * scale), width)))

    def copy(self):
        box = selection_box(self)
        if box is None:
            return
        top, left, bottom, right = box
        model = self.model()
        lines = []
        if top == 0 and bottom == model.rowCount() - 1:
            lines.append("\t".join(model.plain_header(column) for column in range(left, right + 1)))
        for row in range(top, bottom + 1):
            # The stored numbers, not the number format on screen.
            lines.append("\t".join(model.plain_text(row, column) or "" for column in range(left, right + 1)))
        QGuiApplication.clipboard().setText("\n".join(lines) + "\n")


__all__ = ["WorksheetView", "FrameView", "display", "selection_box"]
