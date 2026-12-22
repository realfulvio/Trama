"""Find and run the actual actions in the Classica Qt window."""

from shiboken6 import isValid
from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHeaderView, QLabel, QLineEdit,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout)

from .command_index import caption, fold, index_paths, matches, query_terms, search_text
from .shortcuts_dialog import shortcut_text
from .strings import qt
from .theme import fit_dialog


def action_caption(text):
    return caption(text)


def _search_text(text):
    return fold(text)


class CommandSearchDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.setWindowTitle(qt("qt.search"))
        self._source = window
        self.locations = index_paths(window.command_menus.values())
        self._rows = {}

        layout = QVBoxLayout(self)
        self.query = QLineEdit()
        self.query.setAccessibleName(qt("qt.search_command"))
        self.query.setPlaceholderText(qt("qt.search_placeholder"))
        self.query.setClearButtonEnabled(True)
        self.query.installEventFilter(self)
        self.query.textChanged.connect(self._query_changed)
        layout.addWidget(self.query)

        self.results = QTreeWidget()
        self.results.setAccessibleName(qt("qt.search_results"))
        self.results.setHeaderLabels([qt("qt.command"), qt("qt.search_menu"),
                                      qt("qt.shortcut"), qt("qt.search_status")])
        self.results.setRootIsDecorated(False)
        self.results.setIndentation(0)
        self.results.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.results.installEventFilter(self)
        header = self.results.header()
        header.setStretchLastSection(False)
        for column in range(4):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Interactive)
        self.results.itemActivated.connect(lambda *_: self.run_current())
        self.results.currentItemChanged.connect(self._selection_changed)
        layout.addWidget(self.results, 1)

        self.notice = QLabel()
        self.notice.setObjectName("muted")
        self.notice.setWordWrap(True)
        layout.addWidget(self.notice)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setAutoDefault(False)
        self.run_button = buttons.addButton(qt("qt.search_run"), QDialogButtonBox.ButtonRole.ActionRole)
        self.run_button.clicked.connect(self.run_current)
        self.run_button.setDefault(True)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        fit_dialog(self, 700, 450)

        self._refresh_timer = QTimer(self, singleShot=True)
        self._refresh_timer.timeout.connect(self.refresh)
        self._watched = set()

    def _query_changed(self, _text):
        # A caller can supply a query before the dialog is first shown.
        if not self._rows:
            self.refresh(keep_selection=False)
        else:
            self._show_matches()

    def open_search(self):
        fit_dialog(self, 700, 450)
        self.refresh(keep_selection=False)
        self.show()
        self.raise_()
        self.activateWindow()
        self.query.setFocus()
        self.query.selectAll()
        self._fit_columns()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_columns()

    def _refresh_if_visible(self):
        if self.isVisible():
            self._refresh_timer.start(0)

    def _current_key(self):
        selected = self.results.currentItem()
        return selected.data(0, Qt.ItemDataRole.UserRole) if selected is not None else None

    def _current_action(self):
        key = self._current_key()
        if key in self._rows:
            action = self._rows[key][0]
            if self._source.actions.get(key) is action and isValid(action):
                return action
        return None

    def refresh(self, *, keep_selection=True):
        """Rebuild the menu paths, then show the current query. Typing only refilters."""
        previous = None
        if keep_selection and self._rows:
            previous = (self._current_key(), self._current_action())
        actions = {action for action in self._source.actions.values() if isValid(action)}
        for action in self._watched - actions:
            if isValid(action):
                action.changed.disconnect(self._refresh_if_visible)
        for action in actions - self._watched:
            action.changed.connect(self._refresh_if_visible)
        self._watched = actions
        self.locations = index_paths(self._source.command_menus.values())
        self._rows = {}
        for key, action in self._source.actions.items():
            if action not in actions or not action.isVisible():
                continue
            name = caption(action.text())
            if not name:
                continue
            menus = " · ".join(self.locations.get(action, ()))
            shortcut = shortcut_text(key, action)
            self._rows[key] = (action, name, menus, shortcut, fold(name), search_text(name, menus, shortcut))
        self._show_matches(previous, resize=True)

    def _show_matches(self, previous=None, *, resize=False):
        terms = query_terms(self.query.text())
        exact_title = " ".join(fold(self.query.text()).split())
        rows = []
        for key, (action, name, menus, shortcut, normalized, text) in self._rows.items():
            if not matches(terms, text):
                continue
            if self._source.actions.get(key) is not action or not isValid(action) or not action.isVisible():
                continue
            rank = (normalized != exact_title, not action.isEnabled(), normalized, menus)
            rows.append((rank, key, name, menus, shortcut))

        self.results.clear()
        items = []
        selection = None
        for _rank, key, name, menus, shortcut in sorted(rows):
            action = self._rows[key][0]
            state = "" if action.isEnabled() else qt("qt.search_unavailable")
            item = QTreeWidgetItem([name, menus, shortcut, state])
            item.setData(0, Qt.ItemDataRole.UserRole, key)
            items.append(item)
            if previous is not None and key == previous[0] and action is previous[1]:
                selection = item
        self.results.addTopLevelItems(items)
        # A refresh must not silently transfer a selection to an unrelated command.
        self.results.setCurrentItem(selection if previous is not None else self.results.topLevelItem(0))
        if resize:
            self._fit_columns()
        else:
            self._label_truncated()

    def _fit_columns(self):
        viewport = self.results.viewport().width()
        if viewport < 80:
            return
        metrics = self.results.fontMetrics()

        def content(column, floor):
            width = metrics.horizontalAdvance(self.results.headerItem().text(column)) + 28
            for index in range(min(self.results.topLevelItemCount(), 80)):
                width = max(width, metrics.horizontalAdvance(self.results.topLevelItem(index).text(column)) + 28)
            return max(width, floor)

        shortcut = min(max(content(2, 88), 88), max(88, viewport // 3))
        status = min(max(content(3, 72), 72), max(72, viewport // 4))
        name_floor = 180 if viewport >= 360 else max(96, viewport // 3)
        menu = max(64, min(content(1, 96), viewport - name_floor - shortcut - status))
        name = viewport - menu - shortcut - status
        if name < name_floor:
            menu = max(48, viewport - name_floor - shortcut - status)
            name = viewport - menu - shortcut - status
        for column, width in enumerate((max(name, 48), menu, shortcut, status)):
            self.results.setColumnWidth(column, width)
        self._label_truncated()

    def _label_truncated(self):
        metrics = self.results.fontMetrics()
        widths = [self.results.columnWidth(column) for column in range(4)]
        measured = {}
        for index in range(self.results.topLevelItemCount()):
            item = self.results.topLevelItem(index)
            for column, width in enumerate(widths):
                text = item.text(column)
                if not text:
                    continue
                if text not in measured:
                    measured[text] = metrics.horizontalAdvance(text) + 12
                if measured[text] > width:
                    item.setToolTip(column, text)
                elif item.toolTip(column):
                    item.setToolTip(column, "")
        self._selection_changed()

    def _selection_changed(self, *_):
        action = self._current_action()
        enabled = action is not None and action.isEnabled() and action.isVisible()
        self.run_button.setEnabled(enabled)
        if action is None:
            message = qt("qt.search_no_match")
        elif not enabled:
            message = qt("qt.search_not_here")
        else:
            message = ""
        self.notice.setText(message)
        self.notice.setVisible(bool(message))
        item = self.results.currentItem()
        tips = (item.toolTip(column) for column in range(4)) if item is not None else ()
        self.results.setToolTip(" · ".join(filter(None, tips)))

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.KeyPress:
            if watched in (self.query, self.results) and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.run_current()
                return True
            if (watched is self.query and event.key() in (Qt.Key.Key_Down, Qt.Key.Key_Up)
                    and self.results.currentItem() is not None):
                self.results.setFocus(Qt.FocusReason.TabFocusReason)
                return True
        return super().eventFilter(watched, event)

    def run_current(self):
        action = self._current_action()
        if not self.isVisible() or action is None or not action.isEnabled() or not action.isVisible():
            return
        self.accept()
        self.query.clear()
        action.trigger()
