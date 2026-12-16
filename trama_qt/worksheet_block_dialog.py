"""Insert or remove cells, complete rows or complete data sets."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QLineEdit,
                               QRadioButton, QVBoxLayout)

from analisi.grid_headings import new_variable_name, xy_source_roles
from analisi.i18n import tr
from .strings import qt
from .theme import fit_dialog
from .worksheet_blocks import column_block, shiftable


def selected_block(view):
    """Distinguish header selections from cells in the spare row or column."""
    box = view.box()
    if box is None:
        raise ValueError(qt("qt.block_select"))
    top, left, bottom, right = box
    ranges = view.selectionModel().selection()
    if ranges and sum(r.width() * r.height() for r in ranges) != (bottom - top + 1) * (right - left + 1):
        raise ValueError(qt("qt.block_select"))
    model = view.model()
    rows = left == 0 and right == model.columnCount() - 1
    columns = top == 0 and bottom == model.rowCount() - 1
    if rows:
        right = len(model.frame.columns) - 1
    if columns:
        bottom = len(model.frame) - 1
    if not (0 <= top <= bottom < len(model.frame) and 0 <= left <= right < len(model.frame.columns)):
        raise ValueError(qt("qt.block_select"))
    return (top, left, bottom, right), rows, columns


class WorksheetBlockDialog(QDialog):
    def __init__(self, parent, dataset, selection, *, deleting):
        super().__init__(parent)
        self.deleting = deleting
        self.dataset = dataset
        self.box, rows, columns = selection
        top, left, bottom, right = self.box
        self.block = block = column_block(dataset, left, right)
        self.xy = xy_source_roles(dataset.raw, dataset.table_format)
        self.setWindowTitle(qt("qt.delete_cells" if deleting else "qt.insert_cells").rstrip("…"))
        QShortcut(QKeySequence("F1"), self, parent.show_shortcuts)
        layout = QVBoxLayout(self)
        self.model = parent.sheet.model()
        row_range = qt("qt.block_row" if top == bottom else "qt.block_rows", first=top + 1, last=bottom + 1)
        self.selection = QLabel()
        self.selection.setObjectName("sectionTitle")
        self.selection.setTextFormat(Qt.TextFormat.PlainText)
        caption = row_range + "   ·   " + self.column_range(left, right, detail=True)
        self.selection.setText(self.selection.fontMetrics().elidedText(caption, Qt.TextElideMode.ElideRight, 390))
        self.selection.setToolTip(caption)
        layout.addWidget(self.selection)
        self.cells = QRadioButton(qt("qt.shift_up" if deleting else "qt.shift_down"))
        self.rows = QRadioButton(qt("qt.drop_rows" if deleting else "qt.add_rows"))
        if self.xy:
            caption = qt("qt.drop_sets" if deleting else "qt.add_sets")
        else:
            caption = qt("qt.drop_columns" if deleting else "qt.add_columns")
        self.columns = QRadioButton(caption)
        self.cells.setEnabled(shiftable(dataset, self.box))
        if not self.cells.isEnabled():
            self.cells.setToolTip(qt("qt.shift_sources"))
        group_count = len(self.xy["y"] if self.xy else dataset.raw.columns)
        self.columns.setEnabled(bool(block and (not deleting or block.count < group_count)))
        if not self.columns.isEnabled():
            self.columns.setToolTip(qt("qt.block_y_only" if self.xy else "qt.block_source_columns"))
        for button in (self.cells, self.rows, self.columns):
            layout.addWidget(button)

        form = QHBoxLayout()
        self.label = QLabel(qt("qt.block_prefix" if block and block.count > 1 else "qt.block_name"))
        self.name = QLineEdit()
        self.name.setMaxLength(480)
        self.label.setBuddy(self.name)
        if block and not deleting:
            if self.xy:
                index = len(self.xy["y"]) + 1
                while set(block.layout.names(qt("qt.block_default", n=index))).intersection(dataset.columns):
                    index += 1
                self.name.setText(qt("qt.block_default", n=index))
            else:
                self.name.setText(new_variable_name(len(dataset.columns), dataset.columns))
        form.addWidget(self.label)
        form.addWidget(self.name)
        layout.addLayout(form)
        layout.addStretch()
        self.hint = QLabel()
        self.hint.setObjectName("infoBanner")
        self.problem = QLabel()
        self.problem.setObjectName("errorBanner")
        for label in (self.hint, self.problem):
            label.setWordWrap(True)
            layout.addWidget(label)
        self.problem.hide()
        self.name.textChanged.connect(self.problem.hide)
        standard = QDialogButtonBox.StandardButton
        buttons = QDialogButtonBox(standard.Ok | standard.Cancel | standard.Help)
        self.ok = buttons.button(standard.Ok)
        self.ok.setDefault(True)
        buttons.button(standard.Cancel).setText(tr("setup.cancel"))
        buttons.button(standard.Help).setText(qt("qt.toolbar_help"))
        buttons.button(standard.Help).setToolTip(qt("qt.shortcuts") + " (F1)")
        buttons.button(standard.Help).setAutoDefault(False)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        buttons.helpRequested.connect(parent.show_shortcuts)
        layout.addWidget(buttons)
        for button in (self.cells, self.rows, self.columns):
            button.toggled.connect(self.update_hint)
        if rows:
            default = self.rows
        elif columns:
            default = self.columns
        else:
            default = self.cells
        if default.isEnabled():
            default.setChecked(True)
            default.setFocus()
        else:
            # Never turn an unavailable cell or column operation into a deletion of whole rows.
            self.name.hide()
            self.label.hide()
            self.ok.setEnabled(False)
            self.hint.setText(default.toolTip())
        fit_dialog(self, 448, 242)

    def column_range(self, left, right, *, detail=False):
        def heading(index):
            band = self.model.band_label(index)
            if not detail:
                return band
            title = self.model.group_title(index)
            role = self.model.default_subcolumn_label(index) if self.model.roles else ""
            return " · ".join(dict.fromkeys(part for part in (band, title, role) if part))

        first, last = heading(left), heading(right)
        return first if first == last else f"{first} – {last}"

    def update_hint(self, checked):
        if not checked:
            return
        self.ok.setEnabled(True)
        self.problem.hide()
        naming = not self.deleting and self.columns.isChecked()
        self.label.setVisible(naming)
        self.name.setVisible(naming)
        top, _, bottom, _ = self.box
        if self.cells.isChecked():
            text = qt("qt.shift_delete_hint" if self.deleting else "qt.shift_insert_hint")
        elif self.rows.isChecked():
            text = (qt("qt.rows_delete_hint") if self.deleting else
                    qt("qt.rows_insert_hint", row=top + 1, count=bottom - top + 1))
        else:
            first, stop = self.block.first, self.block.stop
            text = (qt("qt.block_delete_hint", columns=self.column_range(first, stop - 1))
                    if self.deleting else qt("qt.block_insert_hint", column=self.model.band_label(first), count=stop - first))
        if self.xy:
            text += " " + qt("qt.block_xy_hint")
        self.hint.setText(text)

    def accept(self):
        if not self.ok.isEnabled():
            return
        if self.columns.isChecked() and not self.deleting:
            try:
                self.block.validate(self.dataset, self.name.text())
            except ValueError as error:
                self.problem.setText(str(error))
                self.problem.show()
                self.name.setFocus()
                self.name.selectAll()
                return
        super().accept()

    def apply(self, project, title):
        top, left, bottom, right = self.box
        if self.cells.isChecked():
            return project.shift_cells(title, self.box, deleting=self.deleting)
        if self.rows.isChecked():
            if self.deleting:
                return project.delete_rows(title, range(top, bottom + 1))
            return project.insert_rows(title, top, bottom - top + 1)
        if self.deleting:
            return project.delete_columns(title, range(self.block.first, self.block.stop))
        return project.insert_column_block(title, self.block, self.name.text())
