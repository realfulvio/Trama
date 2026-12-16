"""Classica Qt note layout, including the project and document boundaries."""
from dataclasses import replace
import json
import unittest
from unittest.mock import patch

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QTextEdit

from analisi.info import InfoSheet, NOTE_BOLD
from tests import test_qt_shell as shell


class NoteLayoutTests(unittest.TestCase):
    setUpClass = classmethod(shell.QtShellTests.setUpClass.__func__)
    setUp = shell.QtShellTests.setUp
    _close = shell.QtShellTests._close
    reopen = shell.QtShellTests.reopen

    def note(self):
        w = self.window
        sheet = InfoSheet("Study", (("Title", "A"),), notes="Dose\t25 mg\nControl\n\nFinal",
                          note_styles=((0, 4, NOTE_BOLD),), note_alignments=((1, 2, "center"),),
                          note_links=((0, 4, "https://example.test/"),))
        w.project.update_info_sheets({sheet.uid: sheet})
        w.open_sheet(("info", sheet.uid))
        w.activateWindow()
        w.info_editor.notes.setFocus()
        self.app.processEvents()
        return w.info_editor

    def test_import_note_layout_and_reopen(self):
        from zipfile import ZipFile
        from analisi.info import NoteLayout

        source = self.folder / "study.pzf"
        layout = {"indentLeft": 50, "indentRight": 29, "indentFirstLine": 9,
                  "linesSpacing": 1.5, "tabSpacing": 0.4000000059604645}
        note = {"string": "Test\r\nA\tB", "formatting": [
            {"range": "0~3", "attributes": dict(layout, fontWeight="bold")},
            {"range": "4~8", "attributes": layout},
        ]}
        with ZipFile(source, "w") as archive:
            archive.writestr("document.json", json.dumps({"sheets": {"info": ["study"]}}))
            archive.writestr("info/study/sheet.json", json.dumps({
                "@class": "InfoSheet", "uid": "study", "title": "Study", "notesText": note,
            }))
        saved = self.folder / "study.alab"
        original = source.read_bytes()
        expected = NoteLayout(left=.5, right=.29, first=-.41, spacing=1.5, tab=layout["tabSpacing"])
        w = self.window
        w.open_path(source)
        self.app.processEvents()
        for stage in ("import", "reopen"):
            with self.subTest(stage=stage):
                if stage == "reopen":
                    w.project.save(saved)
                    self.reopen(saved)
                sheet, = w.project.info_sheets.values()
                w.open_sheet(("info", sheet.uid))
                self.assertEqual(sheet.note_layout, expected)
                self.assertEqual(sheet.notes, "Test\nA\tB")
                self.assertEqual(sheet.note_styles, ((0, 4, NOTE_BOLD),))
                editor = w.info_editor.notes
                dpi = editor.logicalDpiX()
                self.assertAlmostEqual(editor.tabStopDistance(), layout["tabSpacing"] * dpi)
                for index in (0, 1):
                    block = editor.document().findBlockByNumber(index).blockFormat()
                    self.assertAlmostEqual(block.leftMargin(), .5 * dpi)
                    self.assertAlmostEqual(block.rightMargin(), .29 * dpi)
                    self.assertAlmostEqual(block.leftMargin() + block.textIndent(), .09 * dpi)
                    self.assertEqual(block.lineHeight(), 150)
        self.assertEqual(source.read_bytes(), original)

    def test_archive_layout_only_uses_common_supported_measurements(self):
        from analisi.info import NoteLayout
        from analisi.legacy_notes import archive_note

        def read(a, b):
            return archive_note({"string": "A\rB", "formatting": [
                {"range": "0~1", "attributes": a}, {"range": "2", "attributes": b},
            ]})

        attrs = {"indentLeft": 50, "indentRight": 29, "tabSpacing": .25, "linesSpacing": 1.5}
        self.assertEqual(read(attrs, attrs).layout,
                         NoteLayout(left=.5, first=-.5, right=.29, tab=.25, spacing=1.5))
        self.assertEqual(read(dict(attrs, indentFirstLine=9), attrs).layout,
                         NoteLayout(left=.5, right=.29, tab=.25, spacing=1.5))
        self.assertEqual(read(attrs, {}).layout, NoteLayout())
        self.assertEqual(archive_note({"string": "AB", "formatting": [
            {"range": "1", "attributes": attrs}]}).layout, NoteLayout())
        for bad in ({"indentLeft": True}, {"indentFirstLine": 10**400}, {"indentLeft": []},
                    {"tabSpacing": float("inf")}, {"indentRight": -1}, {"linesSpacing": .2},
                    {"indentLeft": 390, "indentRight": 220}):
            with self.subTest(attributes=bad):
                note = read(dict(bad, fontWeight="bold"), bad)
                self.assertEqual(note.layout, NoteLayout())
                self.assertEqual(note.text, "A\nB")
                self.assertEqual(note.styles, ((0, 2, NOTE_BOLD),))

    def test_dialog_keeps_unedited_archive_measurements(self):
        from analisi.info import NoteLayout
        from trama_qt.note_layout import NoteLayoutDialog

        original = NoteLayout(left=.25, tab=.4000000059604645, spacing=1.125)
        dialog = NoteLayoutDialog(self.window, original)
        self.addCleanup(dialog.deleteLater)
        self.assertEqual(dialog.value, original)
        dialog.right.setValue(.5)
        self.assertEqual(dialog.value, replace(original, right=.5))
        dialog.tab.setValue(.75)
        self.assertEqual(dialog.value, replace(original, right=.5, tab=.75))
        dialog.buttons.button(QDialogButtonBox.StandardButton.RestoreDefaults).click()
        self.assertEqual(dialog.value, NoteLayout())

    def test_import_mixed_paragraphs_and_keep_them_editable_after_reopen(self):
        from zipfile import ZipFile
        from analisi.info import NoteLayout
        from trama_qt.note_layout import NoteLayoutDialog

        source = self.folder / "paragraphs.pzf"
        first = {"indentLeft": 50, "indentRight": 29, "indentFirstLine": 9,
                 "linesSpacing": 1.5, "tabSpacing": .4}
        second = {"indentLeft": 25, "indentRight": 15, "indentFirstLine": 6,
                  "linesSpacing": 2, "tabSpacing": .3, "horizontalAlignment": "right"}
        note = {"string": "A\tB\r\nC\tD\rE", "formatting": [
            {"range": "0", "attributes": dict(first, fontWeight="bold")},
            {"range": "1~4", "attributes": first}, {"range": "5~9", "attributes": second},
        ]}
        with ZipFile(source, "w") as archive:
            archive.writestr("document.json", json.dumps({"sheets": {"info": ["study"]}}))
            archive.writestr("info/study/sheet.json", json.dumps({
                "@class": "InfoSheet", "uid": "study", "title": "Study", "notesText": note,
            }))
        w = self.window
        w.open_path(source)
        self.app.processEvents()
        one = NoteLayout(left=.5, right=.29, first=-.41, spacing=1.5, tab=.4)
        two = NoteLayout(left=.25, right=.15, first=-.19, spacing=2, tab=.3)
        expected = ((0, 1, one), (1, 3, two))
        uid, = w.project.info_sheets
        w.open_sheet(("info", uid))
        self.assertEqual(w.info_editor.sheet.note_paragraphs, expected)
        saved = self.folder / "mixed.alab"
        w.project.save(saved)
        self.reopen(saved)
        w.open_sheet(("info", uid))
        info = w.info_editor
        self.assertEqual(info.sheet.note_paragraphs, expected)
        self.assertEqual(info.sheet.notes, "A\tB\nC\tD\nE")
        self.assertEqual(info.sheet.note_styles, ((0, 1, NOTE_BOLD),))
        self.assertEqual(info.sheet.note_alignments, ((1, 3, "right"),))
        text = info.notes
        dpi = text.logicalDpiX()
        for i, layout in enumerate((one, two, two)):
            block = text.document().findBlockByNumber(i).blockFormat()
            self.assertAlmostEqual(block.leftMargin(), dpi * layout.left)
            self.assertAlmostEqual(block.textIndent(), dpi * layout.first)
            self.assertAlmostEqual(block.tabPositions()[0].position, dpi * layout.tab)
            self.assertEqual(block.lineHeight(), layout.spacing * 100)
        text.setFocus()
        text.setTextCursor(text.document().find("C"))

        def confirm(dialog):
            self.assertEqual(dialog.value, two)
            self.assertTrue(dialog.local.isChecked())
            dialog.spacing.setValue(1.75)
            dialog.accept()
            return dialog.result()

        with patch.object(NoteLayoutDialog, "exec", confirm):
            info.choose_note_layout()
        changed = ((0, 1, one), (1, 2, replace(two, spacing=1.75)), (2, 3, two))
        self.assertEqual(info.sheet.note_paragraphs, changed)
        text.undo()
        info.flush()
        self.assertEqual(info.sheet.note_paragraphs, expected)
        text.redo()
        info.flush()
        self.assertEqual(info.sheet.note_paragraphs, changed)

        def whole(dialog):
            self.assertEqual(dialog.value, replace(two, spacing=1.75))
            dialog.local.setChecked(False)
            dialog.accept()
            return dialog.result()

        text.setTextCursor(text.document().find("C"))
        with patch.object(NoteLayoutDialog, "exec", whole):
            info.choose_note_layout()
        self.assertEqual(info.sheet.note_paragraphs, ())
        self.assertEqual(info.sheet.note_layout, replace(two, spacing=1.75))
        self.assertFalse(text.document().firstBlock().blockFormat().tabPositions())
        text.undo()
        info.flush()
        self.assertEqual(info.sheet.note_paragraphs, changed)

    def test_malformed_paragraph_runs_do_not_change_old_projects(self):
        from analisi.data import load_workspace
        note = self.note().sheet
        path = self.folder / "previous.alab"
        self.window.project.save(path)
        doc = json.loads(path.read_text(encoding="utf-8"))
        self.assertNotIn("info_note_paragraphs", doc)
        for value in (None, {}, [[0, 5, {}]], [[0, 2, {}], [1, 3, {}]], [[0, 1, {"tab": True}]],
                      [[False, 1, {}]], [[0, 2, {"wrap": False}]], [[1, 2, {"spacing": .8}]]):
            doc["info_note_paragraphs"] = {note.uid: value}
            path.write_text(json.dumps(doc), encoding="utf-8")
            with self.subTest(value=value), self.assertRaises(ValueError):
                load_workspace(path)

    def test_preview_fits_double_spacing_and_mnemonics_are_distinct(self):
        from PySide6.QtGui import QKeySequence
        from PySide6.QtWidgets import QCheckBox, QLabel
        from analisi.i18n import active_language, set_language
        from analisi.info import NoteLayout
        from trama_qt.note_layout import NoteLayoutDialog

        self.addCleanup(set_language, active_language())
        for lang in ("it", "en"):
            with self.subTest(lang=lang):
                set_language(lang)
                dialog = NoteLayoutDialog(self.window, NoteLayout(left=.25, right=.15, first=-.19,
                                                                  tab=.29, spacing=2), multiple=True, local=True)
                self.addCleanup(dialog.deleteLater)
                dialog.show()
                self.app.processEvents()
                keys = [QKeySequence.mnemonic(widget.text()).toString()
                        for kind in (QLabel, QCheckBox) for widget in dialog.findChildren(kind)
                        if widget.isVisible() and "&" in widget.text()]
                self.assertEqual(len(keys), len(set(keys)), keys)
                self.assertEqual(dialog.preview.verticalScrollBar().maximum(), 0)
                screen = dialog.screen().availableGeometry()
                self.assertLessEqual(dialog.frameGeometry().width(), screen.width())
                self.assertLessEqual(dialog.frameGeometry().height(), screen.height())
                dialog.reject()

    def test_local_format_respects_selection_boundary_and_empty_paragraph(self):
        from PySide6.QtGui import QTextCursor
        from analisi.info import NoteLayout
        from trama_qt.note_layout import NoteLayoutDialog

        info = self.note()
        text = info.notes
        cursor = text.textCursor()
        cursor.setPosition(0)
        cursor.setPosition(text.document().findBlockByNumber(2).position(), QTextCursor.MoveMode.KeepAnchor)
        text.setTextCursor(cursor)

        def confirm(dialog):
            dialog.local.setChecked(True)
            self.assertFalse(dialog.wrap.isEnabled())
            dialog.spacing.setValue(2)
            dialog.accept()
            return dialog.result()

        with patch.object(NoteLayoutDialog, "exec", confirm):
            info.choose_note_layout()
        self.assertEqual(info.sheet.note_paragraphs, ((0, 2, NoteLayout(spacing=2)),))
        self.assertEqual(info.sheet.note_alignments, ((1, 2, "center"),))
        self.assertEqual(text.textCursor().selectedText(), cursor.selectedText())
        text.setTextCursor(QTextCursor(text.document().findBlockByNumber(2)))
        with patch.object(NoteLayoutDialog, "exec", confirm):
            info.choose_note_layout()
        text.insertPlainText("Recorded")
        info.flush()
        self.assertEqual(info.sheet.note_paragraphs, ((0, 3, NoteLayout(spacing=2)),))
        self.assertEqual(info.sheet.notes.split("\n")[2], "Recorded")

    def test_change_layout_undo_save_and_reopen(self):
        w = self.window
        editor = self.note()
        self.assertTrue("note_layout" in w.actions)
        from analisi.info import NoteLayout
        from trama_qt.note_layout import NoteLayoutDialog
        self.assertIn(w.actions["note_layout"], w.command_menus["Change"].actions())
        self.assertIn(w.actions["note_font"], w.command_menus["Change"].actions())
        expected = NoteLayout(left=.25, right=.125, first=-.125, tab=.5, spacing=1.5, wrap=False)
        before = editor.sheet
        text = editor.notes
        text.setTextCursor(text.document().find("25 mg"))
        with patch.object(NoteLayoutDialog, "exec", return_value=QDialog.DialogCode.Rejected):
            w.actions["note_layout"].trigger()
        self.assertFalse(text.document().isUndoAvailable())

        def confirm(dialog):
            for key in ("left", "right", "first", "tab", "spacing"):
                getattr(dialog, key).setValue(getattr(expected, key))
            dialog.wrap.setChecked(False)
            dialog.accept()
            return dialog.result()

        with patch.object(NoteLayoutDialog, "exec", confirm):
            w.actions["note_layout"].trigger()
        after = replace(before, note_layout=expected)
        self.assertEqual(editor.sheet, after)
        self.assertEqual(text.textCursor().selectedText(), "25 mg")
        self.assertEqual(text.lineWrapMode(), QTextEdit.LineWrapMode.NoWrap)
        self.assertEqual(text.tabStopDistance(), .5 * text.logicalDpiX())
        block = text.document().findBlockByNumber(1).blockFormat()
        self.assertEqual(block.leftMargin(), .25 * text.logicalDpiX())
        self.assertEqual(block.textIndent(), -.125 * text.logicalDpiX())
        self.assertEqual(block.lineHeight(), 150)
        self.assertEqual(block.alignment(), Qt.AlignmentFlag.AlignHCenter)
        w.actions["undo"].trigger()
        self.assertEqual(editor.sheet, before)
        self.assertEqual(text.lineWrapMode(), QTextEdit.LineWrapMode.WidgetWidth)
        w.actions["redo"].trigger()
        self.assertEqual(editor.sheet, after)
        dest = self.folder / "notes.alab"
        w.project.save(dest)
        self.reopen(dest)
        w.open_sheet(("info", before.uid))
        text = w.info_editor.notes
        self.assertFalse(text.document().isUndoAvailable())
        self.assertEqual(w.info_editor.sheet, after)
        self.assertEqual(text.lineWrapMode(), QTextEdit.LineWrapMode.NoWrap)
        self.assertEqual(text.document().lastBlock().blockFormat().lineHeight(), 150)
        self.assertEqual(text.toPlainText(), before.notes)

    def test_optional_extension_rejects_bad_values_and_unknown_ids(self):
        from analisi.data import load_workspace
        from analisi.info import NoteLayout
        note = self.note().sheet
        path = self.folder / "before.alab"
        self.window.project.save(path)
        obj = json.loads(path.read_text(encoding="utf-8"))
        self.assertNotIn("info_note_layouts", obj)
        self.assertEqual(load_workspace(path, include_info=True)[2][0].note_layout, NoteLayout())
        for value in ({"left": True}, {"first": -.25}, {"tab": .01}, {"spacing": .5},
                      {"right": float("inf")}, {"first": float("nan")}, {"wrap": "0"},
                      {"left": 3, "right": 3}, {"unknown": 2}, 12, None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                obj["info_note_layouts"] = {note.uid: value}
                path.write_text(json.dumps(obj), encoding="utf-8")
                load_workspace(path)
        for invalid in ([], {"a" * 32: {}}):
            with self.assertRaises(ValueError):
                obj["info_note_layouts"] = invalid
                path.write_text(json.dumps(obj), encoding="utf-8")
                load_workspace(path)

    def test_invalid_layout_disables_confirmation_and_reset_reverts_preview(self):
        from analisi.info import NoteLayout
        from trama_qt.note_layout import NoteLayoutDialog
        dialog = NoteLayoutDialog(self.window, NoteLayout(left=.25, right=.25, wrap=False))
        self.addCleanup(dialog.deleteLater)
        button = QDialogButtonBox.StandardButton
        ok = dialog.buttons.button(button.Ok)
        self.assertTrue(ok.isDefault())
        self.assertEqual(dialog.preview.lineWrapMode(), QTextEdit.LineWrapMode.NoWrap)
        dialog.first.setValue(-.5)
        self.assertFalse(ok.isEnabled())
        dialog.accept()
        self.assertEqual(dialog.result(), QDialog.DialogCode.Rejected)
        dialog.left.setValue(.5)
        self.assertTrue(ok.isEnabled())
        dialog.tab.setValue(.01)
        self.assertFalse(ok.isEnabled())
        dialog.buttons.button(button.RestoreDefaults).click()
        self.assertTrue(ok.isEnabled())
        self.assertEqual(dialog.value, NoteLayout())
        self.assertEqual(dialog.preview.lineWrapMode(), QTextEdit.LineWrapMode.WidgetWidth)

    def test_replace_entire_text_and_undo_preserve_layout(self):
        from analisi.info import NoteLayout
        from trama_qt.note_layout import apply_layout
        editor = self.note()
        style = NoteLayout(left=.25, right=.25, tab=.75, wrap=False)
        before = editor.sheet
        apply_layout(editor.notes, style)
        editor.flush()
        editor.notes.selectAll()
        editor.notes.insertPlainText("New\nLine")
        editor.flush()
        self.assertEqual(editor.sheet.note_layout, style)
        self.assertEqual(editor.notes.document().lastBlock().blockFormat().leftMargin(), .25 * editor.notes.logicalDpiX())
        editor.restore_edit(False)
        self.assertEqual(editor.sheet, replace(before, note_layout=style))
        editor.restore_edit(False)
        self.assertEqual(editor.sheet, before)

    def test_blank_floating_note_keeps_its_layout_when_typing(self):
        import pandas as pd
        from analisi.info import NoteLayout
        from trama_qt.note_layout import NoteLayoutDialog
        from PySide6.QtWidgets import QMenu
        w = self.window
        w.project.add_tables({"A": pd.DataFrame({"n": [2]})})
        w.open_sheet(("data", "A"))
        self.assertFalse(w.actions["note_layout"].isEnabled())
        w.open_worksheet_notes()
        window = w.worksheet_notes
        window.add_note()
        editor = window.editor
        uid = editor.sheet.uid
        expected = NoteLayout(left=.25, spacing=1.5)

        def adjust(dialog):
            dialog.left.setValue(.25)
            dialog.spacing.setValue(1.5)
            dialog.accept()
            return dialog.result()

        class PickLayout(QMenu):
            def exec(menu, *_):
                next(action for action in menu.actions() if action.objectName() == "note_layout").trigger()

        with patch.object(NoteLayoutDialog, "exec", adjust), \
                patch.object(editor.notes, "createStandardContextMenu", side_effect=PickLayout):
            editor._notes_menu_at(editor.notes.cursorRect().center())
        self.assertEqual(w.project.info_sheets[uid].note_layout, expected)
        editor.notes.insertPlainText("First\nSecond")
        window.flush()
        self.assertEqual(w.project.info_sheets[uid].note_layout, expected)
        self.assertEqual(editor.notes.document().lastBlock().blockFormat().lineHeight(), 150)
        window.close()

    def test_printed_note_heading_follows_interface_language(self):
        from analisi.i18n import active_language, set_language
        from trama_qt.printing import info_sheet
        self.addCleanup(set_language, active_language())
        sheet = InfoSheet("Study", (), notes="A")
        for language, heading in (("it", "Note"), ("en", "Notes")):
            with self.subTest(language=language):
                set_language(language)
                self.assertIn(f"<h2>{heading}</h2>", next(info_sheet(sheet).html_chunks(600)))

    def test_printed_indents_and_tab_stops_shift_notes_only(self):
        from contextlib import closing
        import pypdfium2 as pdfium
        from PySide6.QtPrintSupport import QPrinter
        from analisi.info import NoteLayout
        from trama_qt.printing import info_sheet, print_pages
        from tests.test_qt_info_note_typography import _printed_word_indices
        record = InfoSheet("Study", (("Field", "Title"),), notes="Alpha\tBeta\n\nGamma\nDelta",
                           note_typography=((0, 5, None, 10.5),))

        def positions(label, style, paragraphs=()):
            path = self.folder / (label + ".pdf")
            printer = QPrinter(QPrinter.PrinterMode.HighResolution)
            printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
            printer.setOutputFileName(str(path))
            print_pages(printer, info_sheet(replace(record, note_layout=style, note_paragraphs=paragraphs)))
            with pdfium.PdfDocument(path) as pdf, closing(pdf[0]) as page, closing(page.get_textpage()) as text:
                return {word: text.get_charbox(_printed_word_indices(text, word)[0])
                        for word in ("Field", "Alpha", "Beta", "Gamma", "Delta")}

        normal = positions("normal", NoteLayout())
        spaced = positions("spaced", NoteLayout(left=.25, first=.125, tab=1, spacing=2, wrap=False))
        self.assertAlmostEqual(spaced["Field"][0], normal["Field"][0], delta=.15)
        for word in ("Alpha", "Gamma", "Delta"):
            self.assertAlmostEqual(spaced[word][0] - normal[word][0], 27, delta=.3)
        self.assertGreater(spaced["Beta"][0] - spaced["Alpha"][0], 45)
        self.assertGreater(spaced["Gamma"][1] - spaced["Delta"][1],
                           1.6 * (normal["Gamma"][1] - normal["Delta"][1]))
        mixed = positions("mixed", NoteLayout(), ((0, 1, NoteLayout(left=.25, first=.125, tab=1)),
                                                 (2, 3, NoteLayout(left=.75))))
        for word in ("Field", "Delta"):
            self.assertAlmostEqual(mixed[word][0], normal[word][0], delta=.15)
        for word in ("Alpha", "Beta"):
            self.assertAlmostEqual(mixed[word][0], spaced[word][0], delta=.3)
        self.assertAlmostEqual(mixed["Gamma"][0] - normal["Gamma"][0], 54, delta=.3)
