"""Pair checklist for the k-sample Anderson–Darling dialog."""
from itertools import combinations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QListWidget, QListWidgetItem


class PairList(QListWidget):
    """Checked pairs. The stored value is a list of [first, second] labels."""

    def __init__(self, saved=None):
        super().__init__()
        self.setSelectionMode(QListWidget.SelectionMode.NoSelection)
        self._saved = [tuple(pair) for pair in (saved or []) if isinstance(pair, (list, tuple)) and len(pair) == 2]
        self._ready = False

    def values(self):
        chosen = []
        for index in range(self.count()):
            item = self.item(index)
            if item.checkState() == Qt.CheckState.Checked:
                chosen.append(list(item.data(Qt.ItemDataRole.UserRole)))
        return chosen

    def sync(self, labels):
        previous = self.values() if self._ready else self._saved
        known = {tuple(pair) for pair in previous}
        check_all = not self._ready and not known
        self.clear()
        for left, right in combinations(labels, 2):
            item = QListWidgetItem(f"{left} — {right}")
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            item.setData(Qt.ItemDataRole.UserRole, (left, right))
            checked = check_all or (left, right) in known or (right, left) in known
            item.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
            self.addItem(item)
        self._ready = True
        self.setMaximumHeight(max(70, min(170, 24 * max(self.count(), 1) + 8)))
