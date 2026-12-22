"""Keyboard shortcuts of the window, listed from the real actions (F1)."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QKeySequence
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QHeaderView, QLabel, QLineEdit, QTreeWidget, QTreeWidgetItem, QVBoxLayout

from analisi.i18n import tr, ui

from .classic_bar import MENUS
from .command_index import caption, index_paths, matches, query_terms, search_text
from .strings import qt
from .theme import fit_dialog

# Cut, Copy and Paste are handled by the table itself, so their actions carry no shortcut of their own.
STANDARD = {"cut": QKeySequence.StandardKey.Cut, "copy": QKeySequence.StandardKey.Copy,
            "paste": QKeySequence.StandardKey.Paste}


def shortcut_text(key, action):
    sequences = action.shortcuts()
    if not sequences and key in STANDARD:
        sequences = [QKeySequence(STANDARD[key])]
    return " / ".join(seq.toString(QKeySequence.SequenceFormat.NativeText) for seq in sequences)


class ShortcutsDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.setWindowTitle(qt("qt.shortcuts"))
        layout = QVBoxLayout(self)
        self.filter = QLineEdit()
        self.filter.setAccessibleName(qt("qt.shortcuts_filter"))
        self.filter.setPlaceholderText(qt("qt.shortcuts_filter"))
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(self._apply_filter)
        layout.addWidget(self.filter)
        self.tree = QTreeWidget()
        self.tree.setColumnCount(2)
        self.tree.setHeaderLabels([qt("qt.command"), qt("qt.shortcut")])
        self.tree.setRootIsDecorated(False)
        self.tree.setIndentation(0)
        self.tree.setAlternatingRowColors(False)
        self.tree.setTextElideMode(Qt.TextElideMode.ElideRight)
        header = self.tree.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        layout.addWidget(self.tree, 1)
        hint = QLabel(qt("qt.shortcuts_hint"))
        hint.setObjectName("muted")
        layout.addWidget(hint)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        paths = index_paths(window.command_menus.values())
        seen = set()
        for name, keys in MENUS:
            rows = []
            for key in keys:
                action = window.actions.get(key) if key != "|" else None
                if action is None or not action.isVisible():
                    continue
                shortcut = shortcut_text(key, action)
                if not shortcut or key in seen:
                    continue
                seen.add(key)
                title = caption(action.text())
                rows.append((title, shortcut, " · ".join(paths.get(action, ()))))
            if not rows:
                continue
            group = tr("theme.settings") if name == "Settings" else qt("qt.toolbar_help") if name == "Help" else ui(name)
            head = QTreeWidgetItem([group])
            head.setFlags(Qt.ItemFlag.ItemIsEnabled)
            font = QFont(head.font(0))
            font.setBold(True)
            head.setFont(0, font)
            for column in (0, 1):
                head.setBackground(column, self.palette().alternateBase())
            self.tree.addTopLevelItem(head)
            for text, shortcut, path in rows:
                row = QTreeWidgetItem(head, [text, shortcut])
                row.setTextAlignment(1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                row.setData(0, Qt.ItemDataRole.UserRole, search_text(group, path, text, shortcut))
            head.setExpanded(True)
        fit_dialog(self, 480, 560)
        self._fit_columns()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_columns()

    def showEvent(self, event):
        super().showEvent(event)
        self._fit_columns()

    def _fit_columns(self):
        viewport = self.tree.viewport().width()
        if viewport < 80:
            return
        metrics = self.tree.fontMetrics()
        shortcut = metrics.horizontalAdvance(self.tree.headerItem().text(1)) + 28
        for index in range(self.tree.topLevelItemCount()):
            head = self.tree.topLevelItem(index)
            for child in range(head.childCount()):
                shortcut = max(shortcut, metrics.horizontalAdvance(head.child(child).text(1)) + 28)
        shortcut = min(max(shortcut, 96), max(96, viewport // 2))
        name = max(120 if viewport >= 280 else viewport // 2, viewport - shortcut)
        if name + shortcut > viewport:
            shortcut = max(72, viewport - name)
        self.tree.setColumnWidth(0, name)
        self.tree.setColumnWidth(1, max(72, viewport - name))
        self._label_truncated()

    def _label_truncated(self):
        metrics = self.tree.fontMetrics()
        for index in range(self.tree.topLevelItemCount()):
            head = self.tree.topLevelItem(index)
            for child in range(head.childCount()):
                row = head.child(child)
                text = row.text(0)
                wide = metrics.horizontalAdvance(text) + 12 > self.tree.columnWidth(0)
                row.setToolTip(0, text if wide else "")
                keys = row.text(1)
                wide_keys = metrics.horizontalAdvance(keys) + 12 > self.tree.columnWidth(1)
                row.setToolTip(1, keys if wide_keys else "")

    def _apply_filter(self, text):
        terms = query_terms(text)
        for i in range(self.tree.topLevelItemCount()):
            head = self.tree.topLevelItem(i)
            shown = 0
            for j in range(head.childCount()):
                row = head.child(j)
                visible = matches(terms, row.data(0, Qt.ItemDataRole.UserRole))
                row.setHidden(not visible)
                shown += visible
            head.setHidden(not shown)
