"""Desktop acceptance for Info defaults, copying and floating notes in the portable app."""
from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtTest import QTest

from analisi.table_templates import TEMPLATES
from analisi.text_markup import SUBSCRIPT, SUPERSCRIPT
from .info_defaults import InfoDefaults, InfoDefaultsDialog
from .info_editor import InfoDetails, read_note_scripts
from .project import Project


def _dialog(smoke, command, kind, edit):
    """Exercise a modal command and propagate callback failures outside Qt's event loop."""
    visited, errors = [], []

    def drive():
        dialog = smoke.app.activeModalWidget()
        try:
            if not isinstance(dialog, kind):
                raise AssertionError(f"Expected {kind.__name__}, found {dialog!r}")
            edit(dialog)
            visited.append(True)
            if dialog.isVisible():
                raise AssertionError(f"{command} did not close on Enter")
        except Exception as error:
            errors.append(error)
            if dialog is not None:
                dialog.reject()

    QTimer.singleShot(100, smoke.window, drive)
    smoke.window.actions[command].trigger()
    if errors:
        raise errors[0]
    if not visited:
        raise AssertionError(f"{command} did not open")


def run(smoke, window):
    """Run only as a dedicated scenario, with preferences under the smoke output directory."""
    batch = "Lotto 009" if smoke.language == "it" else "Batch 009"

    def configure(dialog):
        dialog.automatic.setChecked(True)
        dialog.today.setChecked(True)
        for _ in range(dialog.table.rowCount()):
            dialog.remove.click()
        for row, (key, value) in enumerate((("Batch", "009"), ("Scale", "2,5"))):
            dialog.add.click()
            dialog.table.item(row, 0).setText(key)
            dialog.table.item(row, 1).setText(value)
        dialog.up.click()
        smoke.shot(dialog, "info-fields")
        QTest.keyClick(dialog.automatic, Qt.Key.Key_Return)

    def copy_sheet(dialog):
        dialog.mode.setCurrentIndex(1)
        dialog.title.setText(batch)
        smoke.expect(dialog.conflict.isVisible() and not dialog.use_constants.isChecked(),
                     "The copy should warn before exposing duplicate constants")
        smoke.shot(dialog, "info-copy")
        QTest.keyClick(dialog.title, Qt.Key.Key_Return)

    # Ensure a repeated run and each language start from the same fields.
    window.info_defaults = InfoDefaults()
    _dialog(smoke, "info_defaults", InfoDefaultsDialog, configure)
    window.create_worksheet(TEMPLATES[0], True)
    project = window.project
    source, = project.info_sheets.values()
    table = source.table
    smoke.expect(source.fields[1:] == (("Scale", "2,5"), ("Batch", "009")), "Initial fields changed")
    project.tables[table].set_formula("New", '=X * INFO("Scale")')
    window.show_sheet("info", source.uid)
    window.info_editor.notes.setPlainText(batch)
    _dialog(smoke, "new_info", InfoDetails, copy_sheet)
    original, copied = project.info_sheets.values()
    smoke.expect(original.uid != copied.uid and original.fields == copied.fields
                 and original.notes == copied.notes == batch and not copied.use_constants, "Info copy differs")

    window.show_sheet("data", table)
    window.actions["new_note_purple"].trigger()
    notes = window.worksheet_notes
    try:
        notes.activateWindow()
        notes.editor.notes.setFocus()
        QTest.qWait(75)
        QTest.keyClicks(notes.editor.notes, batch)
        text = notes.editor.notes
        keys = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier
        for start, key in ((len(batch) - 2, Qt.Key.Key_Down), (len(batch) - 1, Qt.Key.Key_Up)):
            cursor = text.textCursor()
            cursor.setPosition(start)
            cursor.setPosition(start + 1, QTextCursor.MoveMode.KeepAnchor)
            text.setTextCursor(cursor)
            text.setFocus()
            QTest.keyClick(text, key, keys)
        scripts = ((len(batch) - 2, len(batch) - 1, SUBSCRIPT),
                   (len(batch) - 1, len(batch), SUPERSCRIPT))
        smoke.expect(read_note_scripts(text) == scripts and text.toPlainText() == batch,
                     "Subscript and superscript did not reach the selected characters")
        smoke.shot(notes, "note-scripts")
        notes.flush()
        smoke.shot(notes, "note-purple")
        menu = notes.color_button.menu()
        menu.aboutToShow.emit()
        red = next(a for a in menu.actions() if a.objectName() == "paper_red")
        red.trigger()
        smoke.shot(notes, "note-red")
        QTest.keyClick(notes.collapse, Qt.Key.Key_Space)
        smoke.expect(notes.details.isHidden(), "The note did not collapse")
        smoke.shot(notes, "note-collapsed")
    finally:
        window.close_worksheet_notes()

    path = smoke.folder / f"{smoke.language}-info-notes.alab"
    project.save(path)
    restored = Project()
    restored.load(path)
    smoke.expect(restored.info_sheets == project.info_sheets, "Info fields or note metadata changed on reopen")
    note, = (n for n in restored.info_sheets.values() if n.floating)
    smoke.expect(note.notes == batch and note.table == table and note.note_appearance.color == "red"
                 and note.note_appearance.collapsed and note.note_scripts == scripts, "Wrong floating note after reopen")
    actual = restored.tables[table].frame().iloc[0]["New"]
    smoke.expect(abs(actual - 0.25) < 1e-14, f"Unexpected formula result {actual!r}")
    smoke.notes.append(f"[{smoke.language}] {batch} · {len(restored.info_sheets)} sheets · X × Scale = {actual}")
