"""Read-only views over the original file and selected delimited records."""
from array import array
import re

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt

from analisi.data import decimal_comma
from analisi.text_import import filtered_field


FIRST_ROWS = 500


class FilteredFields(QAbstractTableModel):
    """Show fields before whole-column type inference, without building a data frame."""

    def __init__(self, parent):
        super().__init__(parent)
        self.rows = self.columns = range(0)
        self.names = ()
        self.source = None

    def reset_fields(self, source=None, options=None, selection=None, names=(), *, show_all=False):
        self.beginResetModel()
        self.selection = selection
        self.source, self.options, self.names = source, options, names
        if selection is None:
            self.rows = self.columns = range(0)
        else:
            self.rows = selection.rows if show_all else selection.rows[:FIRST_ROWS]
            self.columns = selection.columns
            self.missing = options.missing_code.strip()
            self.comma = source.decimal_mark(options) == ","
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.columns)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if role == Qt.ItemDataRole.DisplayRole:
            if orientation == Qt.Orientation.Vertical:
                return section + 1
            if 0 <= section < len(self.names):
                return self.names[section]

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or role != Qt.ItemDataRole.DisplayRole:
            return None
        row = self.rows[index.row()]
        col = self.columns[index.column()]
        value, excluded = filtered_field(self.selection.field(self.source.records, row, col),
                                         self.options, self.missing)
        if self.comma:
            value = decimal_comma(value)
        return "* " + value.strip() if excluded else value


class FileLines(QAbstractTableModel):
    """Index the physical lines lazily. Quoted newlines count in the Info line selectors."""

    def __init__(self, parent, content, heading):
        super().__init__(parent)
        self.content = content
        self.heading = heading
        self.offsets = array("I", [0])
        self.count = 0

    def show_lines(self, show_all):
        limit = len(self.content) if show_all else FIRST_ROWS
        start = self.offsets[-1]
        if start < len(self.content) and len(self.offsets) - 1 < limit:
            for match in re.compile(r"\r\n|[\r\n]").finditer(self.content, start):
                self.offsets.append(match.end())
                if len(self.offsets) - 1 >= limit:
                    break
            else:
                if self.offsets[-1] < len(self.content):
                    self.offsets.append(len(self.content))
        count = min(limit, len(self.offsets) - 1)
        if self.count != count:
            self.beginResetModel()
            self.count = count
            self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else self.count

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else 1

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if role == Qt.ItemDataRole.DisplayRole:
            return section + 1 if orientation == Qt.Orientation.Vertical else self.heading

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or role != Qt.ItemDataRole.DisplayRole:
            return None
        row = index.row()
        return self.content[self.offsets[row]:self.offsets[row + 1]].rstrip("\r\n")
