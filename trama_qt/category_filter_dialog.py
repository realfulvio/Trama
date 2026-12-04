"""Choose exact category labels for a Select and Transform condition."""

from PySide6.QtCore import QAbstractListModel, QModelIndex, QSortFilterProxyModel, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLineEdit, QListView, QVBoxLayout

from analisi.i18n import ui

from .theme import fit_dialog


class _CategoryModel(QAbstractListModel):
    def __init__(self, labels, selected, parent):
        super().__init__(parent)
        self.labels = tuple(dict.fromkeys((*labels, *selected)))
        self.checked = dict.fromkeys(selected)

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.labels)

    def flags(self, index):
        flags = super().flags(index)
        return flags | Qt.ItemFlag.ItemIsUserCheckable if index.isValid() else flags

    def data(self, index, role):
        if not index.isValid():
            return None
        label = self.labels[index.row()]
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            return label
        if role == Qt.ItemDataRole.CheckStateRole:
            return Qt.CheckState.Checked if label in self.checked else Qt.CheckState.Unchecked
        return None

    def setData(self, index, value, role):
        if not index.isValid() or role != Qt.ItemDataRole.CheckStateRole:
            return False
        label = self.labels[index.row()]
        if Qt.CheckState(value) == Qt.CheckState.Checked:
            self.checked[label] = None
        else:
            self.checked.pop(label, None)
        self.dataChanged.emit(index, index, [Qt.ItemDataRole.CheckStateRole.value])
        return True


class CategoryFilterDialog(QDialog):
    def __init__(self, parent, labels, selected, show_shortcuts=None):
        super().__init__(parent)
        self.setWindowTitle(ui("Select categories"))
        if show_shortcuts is not None:
            shortcut = QShortcut(QKeySequence("F1"), self, activated=show_shortcuts)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)

        self.categories = _CategoryModel(labels, selected, self)
        self.proxy = QSortFilterProxyModel(self)
        self.proxy.setSourceModel(self.categories)
        self.proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.search = QLineEdit()
        self.search.setAccessibleName(ui("Search categories"))
        self.search.setPlaceholderText(ui("Search categories"))
        self.search.textChanged.connect(self.proxy.setFilterFixedString)

        self.list = QListView()
        self.list.setAccessibleName(ui("Categories"))
        self.list.setModel(self.proxy)
        self.list.setUniformItemSizes(True)

        buttons = QDialogButtonBox()
        self.apply_button = buttons.addButton(ui("Apply"), QDialogButtonBox.ButtonRole.AcceptRole)
        self.apply_button.setDefault(True)
        self.apply_button.setEnabled(bool(self.categories.checked))
        buttons.addButton(ui("Cancel"), QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.categories.dataChanged.connect(lambda: self.apply_button.setEnabled(bool(self.categories.checked)))

        body = QVBoxLayout(self)
        body.addWidget(self.search)
        body.addWidget(self.list, 1)
        body.addWidget(buttons)
        fit_dialog(self, 460, 420)
        self.search.setFocus()

    def values(self):
        return list(self.categories.checked)
