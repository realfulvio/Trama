"""Reorder one navigator section without changing data, run slots or links."""

from PySide6.QtCore import QSignalBlocker, Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QDialogButtonBox, QGroupBox, QHBoxLayout, QLabel,
    QListWidget, QListWidgetItem, QPlainTextEdit, QPushButton, QSizePolicy,
    QStackedWidget, QTableView, QVBoxLayout,
)

from . import theme
from .gallery_catalog import describe, fold
from .gallery_thumbs import ThumbnailService
from .models import FrameModel
from .strings import qt


class SheetOrderDialog(QDialog):
    def __init__(self, parent, group, selected):
        super().__init__(parent)
        self.setWindowTitle(qt("qt.sheet_reorder").rstrip("…"))
        self.project = parent.project
        self.refs = list(group)
        outer = QVBoxLayout(self)
        hint = QLabel(qt("qt.sheet_order_hint"))
        hint.setWordWrap(True)
        outer.addWidget(hint)
        row = QHBoxLayout()
        outer.addLayout(row, 1)
        self.sheets = QListWidget()
        self.sheets.setAccessibleName(qt("qt.sheet_order_all"))
        self.sheets.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.sheets.setDefaultDropAction(Qt.DropAction.MoveAction)
        row.addWidget(self.sheets, 4)
        controls = QVBoxLayout()
        row.addLayout(controls)

        def section(title):
            box = QGroupBox(qt(title))
            controls.addWidget(box)
            return QVBoxLayout(box)

        def button(layout, label, slot):
            control = QPushButton(qt(label))
            control.setAutoDefault(False)
            control.clicked.connect(slot)
            layout.addWidget(control)
            return control

        move = section("qt.sheet_order_move")
        self.to_top = button(move, "qt.series_order_top", lambda: self._move(0))
        self.up = button(move, "qt.series_order_up", lambda: self._move(self.sheets.currentRow() - 1))
        self.down = button(move, "qt.series_order_down", lambda: self._move(self.sheets.currentRow() + 1))
        self.to_bottom = button(move, "qt.series_order_bottom", lambda: self._move(len(self.refs) - 1))
        sort = section("qt.sheet_order_all")
        self.alphabetical = button(sort, "qt.sheet_order_alpha", lambda: self._sort(self.project.sheet_title))
        self.by_type = button(sort, "qt.sheet_order_type", lambda: self._sort(self._kind))
        self.by_type.setEnabled(len({self._kind(ref) for ref in self.refs}) > 1)
        self.reset = button(sort, "qt.sheet_order_reset", lambda: self._populate(self.refs, self.current_ref()))
        controls.addStretch()
        for sequence, control in (("Alt+Up", self.up), ("Alt+Down", self.down),
                                  ("Alt+Home", self.to_top), ("Alt+End", self.to_bottom)):
            QShortcut(QKeySequence(sequence), self, control.click)
            control.setToolTip(sequence)

        box = QGroupBox(qt("qt.toolbar_preview"))
        row.addWidget(box, 5)
        self.preview = QStackedWidget()
        QVBoxLayout(box).addWidget(self.preview)
        self.image = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.image.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.text = QPlainTextEdit(readOnly=True)
        self.table = QTableView()
        self.table.verticalHeader().hide()
        for widget in (self.image, self.text, self.table):
            self.preview.addWidget(widget)
        self.thumbs = ThumbnailService(lambda: self.project, lambda: parent.job is not None, self, limit=4)
        self.thumbs.ready.connect(self._show_thumb)
        self.timer = QTimer(self, singleShot=True, interval=40)
        self.timer.timeout.connect(self._preview)
        self.finished.connect(self.timer.stop)
        self.finished.connect(self.thumbs.stop)

        flags = QDialogButtonBox.StandardButton
        buttons = QDialogButtonBox(flags.Ok | flags.Cancel | flags.Help)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        buttons.helpRequested.connect(parent.show_shortcuts)
        QShortcut(QKeySequence("F1"), self, parent.show_shortcuts)
        # Returning to the list after Tab must leave Enter assigned to OK.
        for role in (flags.Cancel, flags.Help):
            buttons.button(role).setAutoDefault(False)
        buttons.button(flags.Ok).setDefault(True)
        outer.addWidget(buttons)
        self.sheets.currentRowChanged.connect(self._sync)
        self.sheets.model().rowsMoved.connect(self._sync)
        self._populate(self.refs, selected)
        self.sheets.setFocus()
        theme.fit_dialog(self, 880, 476)

    def _kind(self, ref):
        kind, key = ref
        if kind == "data":
            return self.project.tables[key].table_format or ""
        if kind in ("result", "graph"):
            return self.project.runs[key].method
        return kind

    def _populate(self, refs, selected):
        indices = {ref: i for i, ref in enumerate(self.refs)}
        with QSignalBlocker(self.sheets):
            self.sheets.clear()
            for ref in refs:
                kind = ref[0]
                icon = "layout" if kind == "saved-layout" else kind
                token = f"kind_{kind}" if kind in ("data", "graph", "result") else None
                item = QListWidgetItem(theme.classic_icon(icon, token), self.project.sheet_title(ref))
                item.setData(Qt.ItemDataRole.UserRole, indices[ref])
                self.sheets.addItem(item)
            self.sheets.setCurrentRow(refs.index(selected))
        self._sync()

    def _sort(self, key):
        self._populate(sorted(self.order(), key=lambda ref: fold(key(ref))), self.current_ref())

    def _move(self, target):
        row = self.sheets.currentRow()
        if row >= 0 and 0 <= target < len(self.refs):
            with QSignalBlocker(self.sheets):
                self.sheets.insertItem(target, self.sheets.takeItem(row))
                self.sheets.setCurrentRow(target)
            self._sync()

    def _ref(self, row):
        return self.refs[self.sheets.item(row).data(Qt.ItemDataRole.UserRole)]

    def current_ref(self):
        row = self.sheets.currentRow()
        return self._ref(row) if row >= 0 else None

    def order(self):
        return [self._ref(row) for row in range(self.sheets.count())]

    def _sync(self, *_):
        row = self.sheets.currentRow()
        for control in (self.to_top, self.up):
            control.setEnabled(row > 0)
        for control in (self.down, self.to_bottom):
            control.setEnabled(0 <= row < len(self.refs) - 1)
        self.timer.start()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.timer.start()

    def _preview(self):
        ref = self.current_ref()
        if ref is None:
            return
        kind, key = ref
        if kind == "info":
            info = self.project.info_sheets[key]
            self.text.setPlainText("\n".join([f"{k}  {v}" for k, v in info.fields] + [info.notes]))
            self.preview.setCurrentWidget(self.text)
            return
        self.preview.setCurrentWidget(self.image)
        self.image.setText(qt("qt.layout_graph_no_preview"))
        if kind in ("data", "result"):
            if kind == "data":
                frame = self.project.tables[key].raw
            else:
                result = self.project.runs[key].result
                frame = next(iter(result.tables.values()), None) if result is not None else None
            if frame is not None:
                old = self.table.model()
                self.table.setModel(FrameModel(frame.iloc[:20, :10], parent=self.table))
                if old is not None:
                    old.deleteLater()
                self.table.resizeColumnsToContents()
                self.preview.setCurrentWidget(self.table)
            return
        entry = describe(self.project, ref)
        if entry is not None and entry.previewable:
            ratio = self.devicePixelRatioF()
            box = (round(self.image.width() * ratio), round(self.image.height() * ratio))
            self.thumbs.request([entry], box, ratio)
            self._show_thumb(ref)

    def _show_thumb(self, ref):
        if ref == self.current_ref() and (entry := describe(self.project, ref)) is not None:
            thumb = self.thumbs.cache.get(entry)
            if thumb is not None and thumb.pixmap is not None:
                self.image.setPixmap(thumb.pixmap)
