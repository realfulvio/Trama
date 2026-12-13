"""Modeless notes attached to the worksheet that owns them."""
from collections import Counter
from dataclasses import replace

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtGui import QColor, QTextCursor
from PySide6.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QInputDialog, QLabel, QMenu, QMessageBox,
                               QPushButton, QTextEdit, QToolButton, QVBoxLayout, QWidget)

from analisi.info import InfoSheet, NoteAppearance
from analisi.i18n import ui
from analisi.worksheet_appearance import contrast_ratio, text_on_background
from . import theme
from .classic_bar import NOTE_PAPERS, note_swatch
from .info_editor import InfoEditor
from .strings import qt


_NOTE_PALETTE = {"yellow": ("hint_bg", "hint_edge"), "orange": ("warning_bg", "toolbar_coral"),
                 "red": ("toolbar_softcoral", "swatch_red"), "purple": ("toolbar_softpurple", "swatch_purple"),
                 "green": ("toolbar_softmint", "toolbar_mint"),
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
        self.color_button = QToolButton()
        self.color_button.setObjectName("worksheetNoteColor")
        self.color_button.setAccessibleName(qt("qt.note_paper"))
        self.color_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        colors = QMenu(self.color_button)
        colors.aboutToShow.connect(lambda: self._populate_colors(colors))
        self.color_button.setMenu(colors)
        controls.addWidget(self.color_button)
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
                if item.floats_on(self.sheet_key):
                    self.select.addItem(item.title, item.uid)
            if uid:
                self.select.setCurrentIndex(self.select.findData(uid))
        self._select()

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
            self.editor.noteMenuRequested.connect(self._extend_menu)
            self.stack.addWidget(self.editor)
        self._presentation()

    def _populate_colors(self, menu):
        menu.clear()
        appearance = self._appearance()
        current = appearance.color if appearance else None
        for color in (*NOTE_PAPERS, None):
            if color is None:
                menu.addSeparator()
            label = self._paper_label(color)
            action = menu.addAction(label)
            action.setObjectName("paper_" + (color or "default"))
            action.setCheckable(True)
            action.setChecked(color == current)
            if color and color != current:
                action.setIcon(note_swatch(color))
                action.setIconVisibleInMenu(True)
            action.triggered.connect(lambda _checked=False, value=color: self.set_paper(value))

    @staticmethod
    def _paper_label(color):
        if color is None:
            return qt("qt.note_paper_default")
        return qt("qt.sheet_highlight_" + ("gray" if color == "steel" else color))

    def _extend_menu(self, menu):
        menu.addSeparator()
        menu.addAction(qt("qt.sheet_note_collapse"), self.toggle_collapsed).setObjectName("collapseNote")
        menu.addAction(qt("qt.sheet_note_delete"), self.remove_note).setObjectName("deleteNote")
        colors = menu.addMenu(qt("qt.note_paper"))
        colors.menuAction().setObjectName("notePaperColors")
        self._populate_colors(colors)

    def set_paper(self, color):
        if self.editor is None:
            return
        self.flush()
        appearance = self._appearance() or NoteAppearance()
        if appearance.color != color and self.editor.commit(note_appearance=replace(appearance, color=color)):
            self._note_color()

    def _appearance(self):
        return self.editor.sheet.note_appearance if self.editor is not None else None

    def _note_color(self):
        appearance = self._appearance()
        color = appearance.color if appearance else None
        self.color_button.setEnabled(self.editor is not None)
        self.color_button.setIcon(note_swatch(color) if color else theme.classic_icon("swatch"))
        self.color_button.setToolTip(f'{qt("qt.note_paper")} · {self._paper_label(color)}')
        if appearance is None or appearance.color is None:
            self.select.setStyleSheet("")
            if self.editor is not None:
                self.editor.notes.setStyleSheet("")
                self.editor.notes.setExtraSelections([])
            return
        background, edge = _NOTE_PALETTE[appearance.color]
        self.select.setStyleSheet(f"QComboBox {{ border-left: 4px solid {theme.T[edge]}; }}")
        notes = self.editor.notes
        runs = notes.colored_ranges()
        lengths = Counter()
        for start, stop, ink in runs:
            lengths[ink] += stop - start

        # Prefer the themed paper when the same number of characters is readable.
        opposite = theme.LIGHT if theme.STATE["dark"] else theme.DARK
        papers = [(palette[token], palette["text"]) for token in (background, "panel")
                  for palette in (theme.T, opposite)]

        def unreadable(candidate):
            return sum(length for ink, length in lengths.items() if contrast_ratio(ink, candidate[0]) < 4.5)

        paper, automatic_ink = min(papers, key=unreadable)
        css = f"QTextEdit {{ background-color: {paper}; color: {automatic_ink}; }}"
        if notes.styleSheet() != css:
            notes.setStyleSheet(css)

        # Mixed light and dark inks can require different papers. These ranges
        # affect only painting, leaving the document, clipboard and undo stack intact.
        selections = []
        for start, stop, ink in runs:
            if contrast_ratio(ink, paper) < 4.5:
                selection = QTextEdit.ExtraSelection()
                selection.cursor = QTextCursor(notes.document())
                selection.cursor.setPosition(start)
                selection.cursor.setPosition(stop, QTextCursor.MoveMode.KeepAnchor)
                selection.format.setBackground(QColor(text_on_background(ink)))
                selections.append(selection)
        notes.setExtraSelections(selections)

    def _presentation(self):
        appearance = self._appearance()
        was_collapsed = self.details.isHidden()
        collapsed = appearance is not None and appearance.collapsed
        self.details.setVisible(not collapsed)
        self.collapse.setVisible(self.editor is not None)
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
        if self.editor is None:
            return
        self.flush()
        appearance = self._appearance() or NoteAppearance()
        if self.editor.commit(note_appearance=replace(appearance, collapsed=not appearance.collapsed)):
            self._presentation()

    def flush(self):
        if self.editor is not None and self.editor.sheet.uid in self.project.info_sheets:
            self.editor.flush()

    def show_shortcuts(self):
        self.window.show_shortcuts()

    def change(self, sheet):
        if self.project is not self.window.project or sheet.uid not in self.project.info_sheets:
            return False
        if not self.window.change_info(sheet):
            return False
        if self.editor is not None and (sheet.note_colors != self.editor.sheet.note_colors
                or sheet.notes != self.editor.sheet.notes and self.editor.notes.extraSelections()):
            self._note_color()
        return True

    def add_note(self, *, color=None):
        self.flush()
        title = qt("qt.sheet_note_default", number=self.select.count() + 1)
        try:
            note = InfoSheet(title, table=self.table, floating=True, use_constants=False,
                             note_appearance=NoteAppearance(color=color) if color else None,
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
                stale = self.project.delete_sheet(("info", uid))
            except ValueError as error:
                self.window.error(error)
                return
            self.window.sessions.active.remap_sheet(("info", uid))
            self.window.refresh()
            self.rebuild()
            self.window.refresh_runs([run for run in stale if run.result is not None])

    def closeEvent(self, event):
        self.flush()
        super().closeEvent(event)
