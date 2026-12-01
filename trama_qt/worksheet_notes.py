"""Modeless notes attached to the worksheet that owns them."""
from dataclasses import replace

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QInputDialog, QLabel, QMessageBox,
                               QPushButton, QVBoxLayout, QWidget)

from analisi.info import InfoSheet
from analisi.i18n import ui
from . import theme
from .info_editor import InfoEditor
from .strings import qt


_NOTE_PALETTE = {"yellow": ("hint_bg", "hint_edge"), "orange": ("warning_bg", "toolbar_coral"),
                 "blue": ("toolbar_softblue", "toolbar_blue"), "steel": ("panel2", "icon_ink")}


class WorksheetNotes(QDialog):
    def __init__(self, window, ref, uid=None):
        super().__init__(window, Qt.WindowType.Tool)
        self.setObjectName("worksheetNotes")
        self.setWindowTitle(qt("qt.sheet_notes_title", name=window.project.sheet_title(ref)))
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.resize(420, 350)
        self.window, self.project = window, window.project
        self.sheet_key = self.project.sheet_key(ref)
        self.table = ref[1] if ref[0] == "data" else None
        self.editor = None
        outer = QVBoxLayout(self)
        outer.setSizeConstraint(QVBoxLayout.SizeConstraint.SetMinimumSize)
        controls = QHBoxLayout()
        self.select = QComboBox()
        self.select.setAccessibleName(qt("qt.sheet_notes"))
        controls.addWidget(self.select, 1)
        add = QPushButton(qt("qt.sheet_note_new"))
        add.setObjectName("addWorksheetNote")
        add.setAutoDefault(False)
        add.clicked.connect(self.add_note)
        controls.addWidget(add)
        self.collapse = QPushButton()
        self.collapse.setObjectName("collapseWorksheetNote")
        self.collapse.setAutoDefault(False)
        self.collapse.clicked.connect(self.toggle_collapsed)
        controls.addWidget(self.collapse)
        outer.addLayout(controls)
        self.details = QWidget()
        details = QVBoxLayout(self.details)
        details.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.details, 1)
        self.empty = QLabel(qt("qt.sheet_note_empty"))
        self.empty.setWordWrap(True)
        details.addWidget(self.empty)
        self.stack = QVBoxLayout()
        details.addLayout(self.stack, 1)
        tools = QHBoxLayout()
        self.rename = QPushButton(qt("qt.sheet_note_rename"))
        self.rename.clicked.connect(self.rename_note)
        self.remove = QPushButton(qt("qt.sheet_note_delete"))
        self.remove.clicked.connect(self.remove_note)
        close = QPushButton(ui("Close"))
        close.clicked.connect(self.close)
        for button in (self.rename, self.remove, close):
            button.setAutoDefault(False)
            tools.addWidget(button)
        details.addLayout(tools)
        self.select.currentIndexChanged.connect(self._select)
        theme.SIGNALS.changed.connect(self._note_color)
        self.rebuild(uid)

    def rebuild(self, uid=None):
        with QSignalBlocker(self.select):
            self.select.clear()
            for item in self.project.info_sheets.values():
                if self.applies(item):
                    self.select.addItem(item.title, item.uid)
            if uid:
                self.select.setCurrentIndex(self.select.findData(uid))
        self._select()

    def applies(self, note):
        if not note.floating:
            return False
        return note.worksheet == self.sheet_key if self.table is None else note.table == self.table

    def _select(self, _index=None):
        if self.editor is not None:
            self.flush()
            previous, self.editor = self.editor, None
            self.stack.removeWidget(previous)
            previous.deleteLater()
        uid = self.select.currentData()
        self.empty.setVisible(uid is None)
        self.rename.setEnabled(uid is not None)
        self.remove.setEnabled(uid is not None)
        if uid is not None:
            self.editor = InfoEditor(self.project.info_sheets[uid], self.change, self.window.error, notes_only=True)
            self.stack.addWidget(self.editor)
        self._presentation()

    def _appearance(self):
        return self.editor.sheet.note_appearance if self.editor is not None else None

    def _note_color(self):
        appearance = self._appearance()
        if appearance is not None and appearance.color is not None:
            background, edge = _NOTE_PALETTE[appearance.color]
            self.select.setStyleSheet(f"QComboBox {{ border-left: 4px solid {theme.T[edge]}; }}")
            self.editor.notes.setStyleSheet(f"QTextEdit {{ background-color: {theme.T[background]}; }}")
        else:
            self.select.setStyleSheet("")

    def _presentation(self):
        appearance = self._appearance()
        was_collapsed = self.details.isHidden()
        collapsed = appearance is not None and appearance.collapsed
        self.details.setVisible(not collapsed)
        self.collapse.setVisible(appearance is not None)
        self.collapse.setText(qt("qt.sheet_note_expand" if collapsed else "qt.sheet_note_collapse"))
        self._note_color()
        if appearance is None and not was_collapsed:
            return
        width, height = appearance.size if appearance and appearance.size else (420, 350)
        self.layout().activate()
        if collapsed:
            height = self.minimumSizeHint().height()
        theme.fit_dialog(self, width, height)
        if appearance is None or self.screen() is None:
            return
        point = (appearance.collapsed_position or appearance.position) if collapsed else appearance.position
        if point is None:
            return
        bounds = self.screen().availableGeometry()
        x, y = point
        # Fit the whole window, including native decorations, on the current desktop.
        width = max(self.width(), self.frameGeometry().width()) + 8
        height = max(self.height(), self.frameGeometry().height()) + 30
        self.move(bounds.x() + max(0, min(round(x * bounds.width()), bounds.width() - width)),
                  bounds.y() + max(0, min(round(y * bounds.height()), bounds.height() - height)))

    def toggle_collapsed(self):
        appearance = self._appearance()
        if appearance is not None and self.editor.commit(note_appearance=replace(appearance, collapsed=not appearance.collapsed)):
            self._presentation()

    def flush(self):
        if self.editor is not None and self.editor.sheet.uid in self.project.info_sheets:
            self.editor.flush()

    def change(self, sheet):
        if self.project is not self.window.project or sheet.uid not in self.project.info_sheets:
            return False
        return self.window.change_info(sheet)

    def add_note(self):
        self.flush()
        title = qt("qt.sheet_note_default", number=self.select.count() + 1)
        try:
            note = InfoSheet(title, table=self.table, floating=True, use_constants=False,
                             worksheet=self.sheet_key if self.table is None else None)
            self.project.update_info_sheets({**self.project.info_sheets, note.uid: note})
        except ValueError as error:
            self.window.error(error)
            return
        self.window.refresh()
        self.rebuild(note.uid)
        self.editor.notes.setFocus()

    def rename_note(self):
        self.flush()
        uid = self.select.currentData()
        note = self.project.info_sheets[uid]
        title, ok = QInputDialog.getText(self, qt("qt.sheet_note_rename"), qt("qt.sheet_name"), text=note.title)
        if ok:
            try:
                renamed = replace(note, title=title.strip())
            except ValueError as error:
                self.window.error(error)
                return
            if self.change(renamed):
                self.rebuild(uid)

    def remove_note(self):
        self.flush()
        uid = self.select.currentData()
        note = self.project.info_sheets[uid]
        answer = QMessageBox.question(self, qt("qt.sheet_note_delete"),
                                      qt("qt.sheet_note_confirm_delete", name=note.title))
        if answer == QMessageBox.StandardButton.Yes:
            try:
                self.project.update_info_sheets({key: value for key, value in self.project.info_sheets.items()
                                                 if key != uid})
            except ValueError as error:
                self.window.error(error)
                return
            self.window.refresh()
            self.rebuild()

    def closeEvent(self, event):
        self.flush()
        super().closeEvent(event)
