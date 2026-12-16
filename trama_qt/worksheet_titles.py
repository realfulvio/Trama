"""Edit the headings of an existing data table without changing recipe column keys."""
import csv
from dataclasses import replace
from io import StringIO

from PySide6.QtCore import QAbstractTableModel, QItemSelection, QItemSelectionModel, QModelIndex, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QDialog, QDialogButtonBox, QFormLayout,
                               QHeaderView, QHBoxLayout, QLabel, QSpinBox, QTableView, QTableWidget, QTableWidgetItem,
                               QTabWidget, QToolButton, QVBoxLayout, QWidget)

from analisi.data import MAX_COLUMNS
from analisi.grid_data import clipboard_rows
from analisi.i18n import tr, ui
from analisi.worksheet_number_format import display_decimal_mark, edit_text
from .strings import qt
from .theme import classic_icon, fit_dialog


class TitleList(QAbstractTableModel):
    def __init__(self, rows, parent):
        super().__init__(parent)
        self.rows = rows

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else 1

    def headerData(self, section, orientation, role):
        if role == Qt.ItemDataRole.DisplayRole:
            return qt("qt.heading_title") if orientation == Qt.Orientation.Horizontal else self.rows[section][0]
        return None

    def data(self, index, role):
        if index.isValid() and role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole):
            return self.rows[index.row()][1]
        return None

    def flags(self, index):
        return super().flags(index) | Qt.ItemFlag.ItemIsEditable if index.isValid() else Qt.ItemFlag.NoItemFlags

    def setData(self, index, value, role=Qt.ItemDataRole.EditRole):
        if not index.isValid() or role != Qt.ItemDataRole.EditRole or len(str(value)) > 512:
            return False
        self.rows[index.row()][1] = str(value)
        self.dataChanged.emit(index, index, [role, Qt.ItemDataRole.DisplayRole])
        return True


class TitleGrid(QTableView):
    """Edit a one-dimensional draft. Only the enclosing dialog commits it to the project."""

    def __init__(self, layout):
        super().__init__()
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ContiguousSelection)
        self.setAlternatingRowColors(True)
        self.setAccessibleName(qt("qt.heading_title"))
        bar = QHBoxLayout()
        self.tools = {}
        for key, shortcut in (("cut", "Ctrl+X"), ("copy", "Ctrl+C"), ("paste", "Ctrl+V")):
            button = QToolButton()
            label = qt(f"qt.title_{key}")
            button.setText(label)
            button.setAccessibleName(label)
            button.setToolTip(f"{label} ({shortcut})")
            button.setIcon(classic_icon(key, toolbar=True))
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            button.clicked.connect(lambda checked=False, op=key: self.transfer(op))
            self.tools[key] = button
            bar.addWidget(button)
        bar.addStretch()
        layout.addLayout(bar)
        self.warning = QLabel()
        self.warning.setWordWrap(True)
        self.warning.setObjectName("infoBanner")
        self.warning.hide()
        layout.addWidget(self.warning)
        layout.addWidget(self)
        hint = QLabel(qt("qt.title_hint"))
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        layout.addWidget(hint)

    def keyPressEvent(self, event):
        for shortcut, op in ((QKeySequence.StandardKey.Cut, "cut"), (QKeySequence.StandardKey.Copy, "copy"),
                             (QKeySequence.StandardKey.Paste, "paste"), (QKeySequence.StandardKey.Delete, "clear")):
            if event.matches(shortcut):
                self.transfer(op)
                event.accept()
                return
        super().keyPressEvent(event)

    def select_title(self, row):
        # QTableView.selectRow interprets Shift held on the source worksheet as
        # extending an existing selection, even before this grid has an anchor.
        index = self.model().index(row, 0)
        self.selectionModel().setCurrentIndex(index, QItemSelectionModel.SelectionFlag.ClearAndSelect)
        self.scrollTo(index)

    def transfer(self, op):
        model = self.model()
        rows = sorted(index.row() for index in self.selectedIndexes())
        if not rows and self.currentIndex().isValid():
            rows = [self.currentIndex().row()]
        self.warning.hide()
        if not rows:
            self.warning.setText(qt("qt.title_invalid"))
            self.warning.show()
            return
        if op in ("copy", "cut"):
            output = StringIO(newline="")
            csv.writer(output, dialect="excel-tab").writerows([model.rows[row][1]] for row in rows)
            text = output.getvalue().removesuffix("\r\n")
            clipboard = QApplication.clipboard()
            clipboard.setText(text)
            if clipboard.text().replace("\r\n", "\n") != text.replace("\r\n", "\n"):
                self.warning.setText(qt("qt.title_copy_failed"))
                self.warning.show()
                return
            if op == "copy":
                return
        start = rows[0]
        if op == "paste":
            try:
                block = clipboard_rows(QApplication.clipboard().text(), max_rows=MAX_COLUMNS)
                if len(block) > 1 and len(block[0]) > 1:
                    raise ValueError
            except ValueError:
                self.warning.setText(qt("qt.title_invalid"))
                self.warning.show()
                return
            values = block[0] if len(block) == 1 else [row[0] for row in block]
            available = model.rowCount() - start
            if len(values) > available or any(len(value) > 512 for value in values):
                self.warning.setText(qt("qt.title_overflow", count=len(values), available=available)
                                     if len(values) > available else qt("qt.title_too_long"))
                self.warning.show()
                return
        else:
            values = [""] * len(rows)
        for pos, value in enumerate(values, start):
            model.setData(model.index(pos, 0), value)
        first = model.index(start, 0)
        self.setCurrentIndex(first)
        self.selectionModel().select(QItemSelection(first, model.index(start + len(values) - 1, 0)),
                                     QItemSelectionModel.SelectionFlag.ClearAndSelect)
        self.setFocus()


class TableFormatDialog(QDialog):
    def __init__(self, parent, model, *, tab=0, column=0, update_structure=None, replicate_limits=None, x_block=None):
        super().__init__(parent)
        self.source = model
        self.update_structure = update_structure
        self.x_block = x_block
        self.x_error = None
        self.affected_runs = None
        self.replicate_count = None
        self.initial_count = None
        self.original = model.dataset.worksheet_titles
        self.title_groups = model.title_columns
        self.replicates = model.replicate_columns
        self.common = dict(self.original.common)
        self.individual = dict(self.original.individual)
        # New columns receive permanent IDs only when the project accepts the structural edit.
        self.pending = {}
        self.setWindowTitle(qt("qt.format_data_table").rstrip("…"))
        fit_dialog(self, *((650, 592) if x_block else (600, 480)))
        QShortcut(QKeySequence("F1"), self, parent.show_shortcuts)
        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)
        options = QWidget()
        form = QFormLayout(options)
        kind = model.dataset.table_format
        family = "XY" if kind.casefold().startswith("xy") else ui(kind)
        form.addRow(qt("qt.table_kind"), QLabel(family))
        self.show_rows = self.check("qt.heading_rows", self.original.show_rows)
        self.show_rows.setEnabled(any(band == "Row titles" for _, _, band, _ in model.bands))
        self.show_rows.setChecked(self.show_rows.isEnabled() and self.original.show_rows)
        self.widths = self.check("qt.heading_widths", self.original.automatic_widths)
        form.addRow(self.show_rows, self.widths)
        self.xy = None
        if x_block is not None:
            from .xy_format import XYOptions
            self.x_error = self.check("qt.x_error_column", bool(x_block[1]))
            self.x_error.setToolTip(qt("qt.x_error_column_hint"))
            self.xy = XYOptions(model.dataset, x_block, self.x_error)
            form.addRow(self.xy)
            self.replicate_count = self.xy.count
            if replicate_limits:
                self.initial_count = replicate_limits[0]
        if replicate_limits is not None and self.replicate_count is None:
            self.initial_count, maximum = replicate_limits
            self.replicate_count = QSpinBox()
            self.replicate_count.setRange(2, maximum)
            self.replicate_count.setValue(self.initial_count)
            form.addRow(qt("qt.replicate_count"), self.replicate_count)
            note = QLabel(qt("qt.replicate_count_note"))
            note.setWordWrap(True)
            form.addRow(note)
        self.preview = QTableWidget()
        self.preview.setAccessibleName(tr("setup.preview_title"))
        self.preview.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.preview.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.preview.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        form.addRow(QLabel(tr("setup.preview_title")))
        form.addRow(self.preview)
        self.tabs.addTab(options, qt("qt.table_format_tab"))
        columns = QWidget()
        col_layout = QVBoxLayout(columns)
        self.columns = TitleGrid(col_layout)
        self.columns.setModel(TitleList([[model.band_label(c), model.group_title(c)] for c in self.title_groups],
                                        self.columns))
        if self.title_groups:
            self.columns.select_title(0)
        self.tabs.addTab(columns, qt("qt.column_titles"))
        self.tabs.setTabEnabled(1, bool(self.title_groups))

        subcolumns = QWidget()
        sub_layout = QVBoxLayout(subcolumns)
        self.show_subtitles = self.check("qt.show_subtitles", self.original.show_subtitles)
        self.shared = self.check("qt.shared_subtitles", self.original.shared)
        self.no_subcolumns = QLabel(qt("qt.no_subcolumns"))
        self.no_subcolumns.setWordWrap(True)
        self.no_subcolumns.setObjectName("infoBanner")
        self.no_subcolumns.setVisible(not self.replicates)
        sub_layout.addWidget(self.no_subcolumns)
        editor = QWidget()
        self.subtitle_editor = editor
        fields = QVBoxLayout(editor)
        fields.setContentsMargins(0, 0, 0, 0)
        fields.addWidget(self.show_subtitles)
        fields.addWidget(self.shared)
        self.subcolumns = TitleGrid(fields)
        sub_layout.addWidget(editor)
        editor.setVisible(bool(self.replicates))
        self.tabs.addTab(subcolumns, qt("qt.subcolumn_titles"))
        self.subrows = []
        self.shared_mode = self.shared.isChecked()
        self.populate_subcolumns()
        self.shared.toggled.connect(self.switch_mode)
        self.tabs.currentChanged.connect(self.refresh_preview)
        self.show_rows.toggled.connect(lambda: self.refresh_preview(0))
        self.refresh_preview(0)
        self.tabs.setCurrentIndex(tab if self.tabs.isTabEnabled(tab) else 0)
        if 0 <= column < len(model.bands):
            start = model.bands[column][0]
            if start in self.title_groups:
                self.columns.select_title(self.title_groups.index(start))
            if column in self.replicates:
                key = str(column - start + 1) if self.shared_mode else model.column_tokens[column]
                self.subcolumns.select_title(self.subrows.index(key))
        if self.tabs.currentIndex() == 1 or (self.tabs.currentIndex() == 2 and self.replicates):
            (self.columns if self.tabs.currentIndex() == 1 else self.subcolumns).setFocus()
        self.problem = QLabel()
        self.problem.setObjectName("errorBanner")
        self.problem.setWordWrap(True)
        self.problem.hide()
        layout.addWidget(self.problem)
        if self.xy is not None:
            self.xy.changed.connect(self.xy_changed)
            self.xy.confirm.toggled.connect(self.problem.hide)
        if self.replicate_count is not None:
            self.replicate_count.valueChanged.connect(self.problem.hide)
            self.replicate_count.valueChanged.connect(self.resize_replicates)
        if self.x_error is not None:
            self.x_error.toggled.connect(self.problem.hide)
            self.x_error.toggled.connect(lambda: self.refresh_preview(0))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
                                   | QDialogButtonBox.StandardButton.Help)
        help_button = buttons.button(QDialogButtonBox.StandardButton.Help)
        help_button.setText(qt("qt.toolbar_help"))
        help_button.setAutoDefault(False)
        help_button.setToolTip(qt("qt.shortcuts") + " (F1)")
        buttons.helpRequested.connect(parent.show_shortcuts)
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("setup.cancel"))
        buttons.button(QDialogButtonBox.StandardButton.Ok).setDefault(True)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def accept(self):
        count = self.replicate_count.value() if self.replicate_count is not None else None
        changed_count = count if count != self.initial_count else None
        options = {}
        if self.xy:
            target = self.xy.y_layout()
            if self.xy.axis() != self.xy.initial:
                options.update(axis=self.xy.axis(), confirm=self.xy.confirm.isChecked())
            if target and (target.family != "replicates" or self.xy.original_y.family != "replicates"):
                changed_count = None
                if target != self.xy.original_y:
                    options["y_layout"] = target
        checked = self.x_error.isChecked() if self.x_error is not None else None
        changed_error = checked if self.x_block and checked != bool(self.x_block[1]) else None
        if changed_count is not None or changed_error is not None or options:
            try:
                settings = self.settings()
                self.affected_runs = self.update_structure(changed_count, changed_error, settings, self.pending, **options)
            except ValueError as error:
                self.problem.setText(ui(str(error)))
                self.problem.show()
                self.tabs.setCurrentIndex(0)
                if self.xy and self.xy.confirm.isVisible() and not self.xy.confirm.isChecked():
                    control = self.xy.confirm
                elif "axis" in options:
                    control = self.xy.mode
                elif "y_layout" in options:
                    control = self.xy.y
                else:
                    control = self.x_error if changed_error is not None else self.replicate_count
                control.setFocus()
                return
        super().accept()

    @staticmethod
    def check(key, value):
        box = QCheckBox(qt(key))
        box.setChecked(value)
        return box

    def resize_replicates(self):
        self.store_subcolumns()
        self.populate_subcolumns()
        self.refresh_preview(0)

    def xy_changed(self):
        self.problem.hide()
        if self.xy.original_y:
            enabled = self.xy.y.currentData() == "replicates"
            self.no_subcolumns.setVisible(not enabled)
            self.subtitle_editor.setVisible(enabled)
            self.store_subcolumns()
            self.populate_subcolumns()
        self.refresh_preview(0)

    def replica_key(self, first, stop, position):
        if self.xy and self.xy.original_y and self.xy.original_y.family != "replicates":
            stop = first + 1
        if first + position < stop:
            return self.source.column_tokens[first + position]
        return (self.source.frame.columns[stop - 1], first + position - stop)

    def replica_slots(self):
        """Only resize uniform XY groups. Other bands can also contain non-replicate columns."""
        columns = self.replicates
        if self.xy and self.xy.original_y:
            columns = self.title_groups if self.xy.y.currentData() == "replicates" else ()
        for column in columns:
            first, stop, band, _ = self.source.bands[column]
            if self.replicate_count is None:
                yield self.source.subcolumn_key(column), str(column - first + 1), self.source.column_tokens[column]
            elif column == first:
                for position in range(self.replicate_count.value()):
                    label = f"{band.removeprefix('Group ')}:Y{position + 1}"
                    yield label, str(position + 1), self.replica_key(first, stop, position)

    def populate_subcolumns(self):
        rows = []
        seen = set()
        self.subrows = []
        for label, number, token in self.replica_slots():
            key = number if self.shared_mode else token
            if key in seen:
                continue
            seen.add(key)
            rows.append([label, self.subtitles_for(key).get(key, "")])
            self.subrows.append(key)
        current = self.subcolumns.currentIndex().row()
        previous = self.subcolumns.model()
        self.subcolumns.setModel(TitleList(rows, self.subcolumns))
        self.subcolumns.warning.hide()
        if rows:
            self.subcolumns.select_title(min(max(0, current), len(rows) - 1))
        if previous is not None:
            previous.deleteLater()

    def subtitles_for(self, key):
        if self.shared_mode:
            return self.common
        return self.pending if isinstance(key, tuple) else self.individual

    def store_subcolumns(self):
        for key, (_, value) in zip(self.subrows, self.subcolumns.model().rows, strict=True):
            values = self.subtitles_for(key)
            if value:
                values[key] = value
            else:
                values.pop(key, None)

    def switch_mode(self, shared):
        self.store_subcolumns()
        if not shared and not self.individual and not self.pending and self.subrows:
            seen = set()
            for _, key, token in self.replica_slots():
                if key not in seen and key in self.common:
                    target = self.pending if isinstance(token, tuple) else self.individual
                    target[token] = self.common[key]
                seen.add(key)
        self.shared_mode = shared
        self.populate_subcolumns()

    def refresh_preview(self, tab):
        if tab != 0:
            return
        draft = self.settings()
        model = self.source
        columns = []
        x, error = self.x_block or (None, None)
        with_error = self.x_error is not None and self.x_error.isChecked()
        target = self.xy.y_layout() if self.xy else None
        for column, (first, stop, band, _) in enumerate(model.bands):
            name = model.frame.columns[column]
            if (band == "Row titles" and not draft.show_rows) or name == error and not with_error:
                continue
            if target and band.startswith("Group "):
                if column != first:
                    continue
                previous = self.xy.original_y.fields
                for position, field in enumerate(target.fields):
                    source = (first if not position else
                              first + previous.index(field) if field in previous else None)
                    columns.append((first, source, position + 1 if target.family == "replicates" else field))
            elif self.replicate_count is None or not model.is_replicate(column):
                columns.append((column, column, None))
            elif column == first:
                for index in range(self.replicate_count.value()):
                    source = first + index if first + index < stop else None
                    columns.append((first, source, index + 1))
            if name == x and with_error and error is None:
                columns.append((column, None, None))
            if len(columns) >= 12:
                break
        columns = columns[:12]
        rows = min(4, len(model.frame))
        projected = None
        unit = ""
        if self.xy and (self.xy.axis() != self.xy.initial or self.xy.initial["mode"] != "manual"):
            try:
                projected, unit = self.xy.preview(rows)
            except ValueError:
                projected = ()  # OK validates all rows and reports the exact error.
        self.preview.clearContents()
        self.preview.setColumnCount(len(columns))
        self.preview.setRowCount(rows)
        headings = []
        for i, (column, source, replica) in enumerate(columns):
            first, stop, band, default = model.bands[column]
            title = (tr("setup.row_titles") if band == "Row titles" else
                     draft.columns.get(model.column_tokens[column], default))
            if isinstance(replica, str):
                if replica:
                    from .xy_structure import field_label
                    title += "\n" + field_label(replica)
            elif replica or model.is_replicate(column):
                replica = replica or column - first + 1
                if draft.shared:
                    subtitle = draft.common.get(str(replica), "")
                else:
                    token = self.replica_key(first, stop, replica - 1)
                    subtitle = self.subtitles_for(token).get(token, "")
                key = f"{band.removeprefix('Group ')}:Y{replica}"
                title = f"{title}\n{subtitle if draft.show_subtitles and subtitle else key}"
            if band == "X" and (source is None or model.roles[column] == "Error"):
                title = f"{title}\n{qt('qt.x_error_heading')}"
            elif band == "X" and unit:
                title += "\n" + unit
            headings.append(title)
            if projected is not None and source is not None and model.frame.columns[source] == x:
                for row, value in enumerate(projected):
                    text = edit_text(value).replace(".", display_decimal_mark(), 1)
                    self.preview.setItem(row, i, QTableWidgetItem(text))
            elif source is not None:
                for row in range(rows):
                    value = model.data(model.index(row, source), Qt.ItemDataRole.DisplayRole)
                    self.preview.setItem(row, i, QTableWidgetItem(str(value or "")))
        self.preview.setHorizontalHeaderLabels(headings)
        self.preview.resizeColumnsToContents()

    def settings(self):
        self.store_subcolumns()
        columns = dict(self.original.columns)
        for column, (_, value) in zip(self.title_groups, self.columns.model().rows, strict=True):
            first, stop, _, default = self.source.bands[column]
            if value == self.source.group_title(column):
                continue
            for token in self.source.column_tokens[first:stop]:
                if value == default:
                    columns.pop(token, None)
                else:
                    columns[token] = value
        common = self.common.copy()
        if self.replicate_count is not None:
            common = {key: value for key, value in common.items()
                      if int(key) <= self.replicate_count.value() or key in self.original.common}
        return replace(self.original, columns=columns, common=common, individual=self.individual.copy(),
                       show_rows=self.show_rows.isChecked() if self.show_rows.isEnabled() else self.original.show_rows,
                       automatic_widths=self.widths.isChecked(), show_subtitles=self.show_subtitles.isChecked(),
                       shared=self.shared_mode)
