"""Interactive text import and Paste Special, run via --smoke FOLDER --only qt-text-info."""
from unittest.mock import patch

from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QFileDialog

from .info_notes_smoke import _dialog
from .project import Project
from .sheet import PasteSpecialDialog
from .shortcuts_dialog import ShortcutsDialog
from .text_import import TextImportDialog


def run(smoke, window):
    folder, language = smoke.folder, smoke.language
    path = folder / f"{language}-input.csv"
    path.write_text("<Info>\nLot,0017\n</Info>\n<Notes>\nRun 1\n</Notes>\n"
                    "<Title>\nSignal\n</Title>\nX;Y;Phase\n0;8;pre\n1;2,5;start\n1;99;skip\n"
                    "2;*4,5;end\n3;8;post\n", encoding="utf-8-sig")

    def confirm(dialog, name):
        combo = dialog.info.modes["Info"]
        combo.setFocus()
        QTest.qWait(120)
        if smoke.app.focusWidget() is not combo:
            raise AssertionError("Missing initial focus")
        QTest.keyClick(combo, Qt.Key.Key_Tab)
        if smoke.app.focusWidget() is combo:
            raise AssertionError("Tab did not advance")
        visited = []

        def close_help():
            help_dialog = smoke.app.activeModalWidget()
            if isinstance(help_dialog, ShortcutsDialog):
                visited.append(True)
                help_dialog.reject()

        QTimer.singleShot(280, dialog, close_help)
        QTest.keyClick(smoke.app.focusWidget(), Qt.Key.Key_F1)
        if not visited:
            raise AssertionError("F1 did not open shortcuts")
        QTest.qWait(120)
        smoke.shot(dialog, name)
        combo.setFocus()
        QTest.keyClick(combo, Qt.Key.Key_Return)

    def import_file(dialog):
        if dialog.table.model().headerData(0, Qt.Horizontal) != "X" or "0017" not in dialog.info.preview.toPlainText():
            raise AssertionError("Import preview contains incorrect data")
        dialog.views.setCurrentWidget(dialog.raw_page)
        raw = dialog.raw_table.model()
        if raw.rowCount() != 15 or raw.index(1, 0).data() != "Lot,0017":
            raise AssertionError("Source preview lost the Info lines")
        dialog.views.setCurrentIndex(0)
        dialog.mark_excluded.setChecked(True)
        dialog.bounds["last_column"].setText("2")
        dialog.tabs.setCurrentIndex(dialog.tabs.count() - 2)
        for kind, value in (("start", "start"), ("end", "end"), ("omit", "skip")):
            rule = dialog.conditions[kind]
            rule.setChecked(True)
            rule.column.setValue(3)
            rule.value.setText(value)
        dialog.refresh_preview()
        model = dialog.table.model()
        if model.rowCount() != 2 or model.columnCount() != 2 or model.index(1, 1).data() != "* 4.5":
            raise AssertionError("Filtered records or leading star lost")
        smoke.shot(dialog, "row-conditions")
        dialog.tabs.setCurrentIndex(1)
        confirm(dialog, "text-info")

    with patch.object(QFileDialog, "getOpenFileName", return_value=(str(path), "")):
        _dialog(smoke, "import", TextImportDialog, import_file)
    project = window.project
    data = project.tables["Signal"]
    sheet, = project.info_sheets.values()
    if (data.info["lot"] != "0017" or data.frame().values.tolist() != [[1, 2.5], [2, 4.5]]
            or data.excluded != {(1, 1)}):
        raise AssertionError("Incorrect imported constants or values")
    window.sheet.setCurrentIndex(window.sheet.model().index(0, 0))

    def paste(dialog):
        for name, line in (("Info", 1), ("Notes", 2)):
            dialog.info.modes[name].setCurrentIndex(2)
            for box in dialog.info.bounds[name]:
                box.setValue(line)
        dialog.info.target.setCurrentIndex(dialog.info.target.findData(sheet.uid))
        dialog.bounds[2].setValue(1)
        dialog.tabs.setCurrentIndex(1)
        dialog.unstack.setChecked(True)
        dialog.mark_excluded.setChecked(True)
        dialog.refresh_preview()
        if "0018" not in dialog.info.preview.toPlainText() or dialog.preview.toPlainText() != "* 11\t12\n21\t22":
            raise AssertionError("Paste preview or row filter mismatch")
        smoke.shot(dialog, "paste-indexed")
        dialog.tabs.setCurrentIndex(dialog.tabs.count() - 1)
        dialog.placement.mode.setCurrentIndex(dialog.placement.mode.findData("transpose"))
        dialog.refresh_preview()
        if dialog.preview.toPlainText() != "* 11\t21\n12\t22":
            raise AssertionError("Transposed group preview mismatch")
        hint = dialog.placement.hint
        # Switching pages and changing the mode together posts a second layout request.
        for _ in range(10):
            QTest.qWait(20)
            if (hint.height() >= hint.heightForWidth(hint.width())
                    and hint.geometry().bottom() < dialog.placement.skip_empty.geometry().top()):
                break
        else:
            raise AssertionError("Truncated or overlapping placement instructions")
        smoke.shot(dialog, "paste-placement")
        dialog.tabs.setCurrentIndex(0)
        confirm(dialog, "paste-info")

    # Supply a fixed payload without replacing the desktop clipboard.
    with patch("trama_qt.sheet.QGuiApplication") as app:
        app.clipboard.return_value.text.return_value = (
            "Lot\t0018\nRun 2\n*11\t7\n999\t7\n12\t8\n999\t8\n21\t7\n999\t7\n22\t8")
        _dialog(smoke, "paste_special", PasteSpecialDialog, paste)
    for step in ("paste", "undo", "redo"):
        if step != "paste":
            window.actions[step].trigger()
        restored = step == "undo"
        expected = [[1, 2.5], [2, 4.5]] if restored else [[11, 21], [12, 22]]
        notes = "Run 1" if restored else "Run 1\nRun 2"
        if data.frame().values.tolist() != expected or project.info_sheets[sheet.uid].notes != notes:
            raise AssertionError(f"Incorrect worksheet or notes after {step}")
        if data.info["lot"] != ("0017" if restored else "0018"):
            raise AssertionError(f"Incorrect constant after {step}")
        if data.excluded != ({(1, 1)} if restored else {(0, 0)}):
            raise AssertionError(f"Incorrect exclusions after {step}")
    saved = folder / f"{language}-text-info.alab"
    project.save(saved)
    reopened = Project(1)
    reopened.load(saved)
    if (reopened.tables["Signal"].frame().values.tolist() != expected
            or reopened.tables["Signal"].excluded != {(0, 0)}
            or reopened.info_sheets[sheet.uid] != project.info_sheets[sheet.uid]):
        raise AssertionError("Data or Info changed after reopening")
    smoke.notes.append(f"[{language}] Import, paste by ranges, transpose groups, Tab, F1, Enter, undo, redo and reopen passed")
