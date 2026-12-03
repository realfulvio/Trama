import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import tkinter as tk
import unittest
from zipfile import ZipFile

import pandas as pd

from analisi.data import Dataset, info_references, load_project, load_tables, load_workspace, save_project
from analisi.i18n import tr
from analisi.info import MAX_INFO_NOTES, NOTE_BOLD, InfoSheet, info_contexts
from analisi.info_widget import InfoEditor
from test_legacy_binary import document, group, record


class InfoSheetTests(unittest.TestCase):
    def test_project_roundtrip_keeps_order_blank_values_scope_and_notes(self):
        sheets = [
            InfoSheet("Study", (("Experiment ID", "007"), ("Dilution", "2,5"), ("Protocol", "")),
                      "Prima riga\nμL e °C\n"),
            InfoSheet("Run A", (("Dilution", "4"),), "Replicates", table="Assay"),
        ]
        tables = {"Assay": Dataset(pd.DataFrame({"X": [2, 3]}), info=info_contexts(sheets)["Assay"])}
        tables["Assay"].set_formula("Adjusted", '=COL("X") * INFO("Dilution")')
        with TemporaryDirectory() as directory:
            path = Path(directory) / "project.alab"
            save_project(path, tables, info_sheets=sheets)
            self.assertEqual(len(load_workspace(path)), 2)
            with self.assertRaisesRegex(ValueError, "Missing or ambiguous Info constant"):
                save_project(path, tables, info_sheets=())
            save_project(path, load_project(path))
            restored, layouts, restored_sheets = load_workspace(path, include_info=True)
        self.assertEqual(restored_sheets, sheets)
        self.assertEqual(layouts, [])
        self.assertEqual(restored["Assay"].frame()["Adjusted"].tolist(), [8.0, 12.0])

    def test_info_only_project_and_invalid_links(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "project.alab"
            sheet = InfoSheet("Study", notes="Project without measurements")
            save_project(path, {}, info_sheets=[sheet])
            self.assertEqual(load_workspace(path, include_info=True), ({}, [], [sheet]))
            with self.assertRaisesRegex(ValueError, "unknown data table"):
                save_project(path, {}, info_sheets=[InfoSheet("Run", table="Missing")])
            self.assertEqual(load_workspace(path, include_info=True)[2], [sheet])

    def test_rich_notes_roundtrip_and_load_plain_v2(self):
        notes = "First 🧪\nSecond µL"
        styles = ((0, 5, 1), (6, 7, 3), (8, 14, 4))
        sheet = InfoSheet("Study", notes=notes, note_styles=styles)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "project.alab"
            save_project(path, {}, info_sheets=[sheet])
            self.assertEqual(load_workspace(path, include_info=True)[2], [sheet])
            original = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(original["version"], 2)
            del original["info_sheets"][0]["note_styles"]
            path.write_text(json.dumps(original), encoding="utf-8")
            [plain] = load_workspace(path, include_info=True)[2]
            self.assertEqual((plain.notes, plain.note_styles), (notes, ()))

    def test_rich_notes_validate_character_ranges_and_styles(self):
        sheet = InfoSheet("Study", notes="😀µ", note_styles=[[0, 1, 3], [1, 2, 3]])
        self.assertEqual(sheet.note_styles, ((0, 2, 3),))
        for styles in (((0, 3, 1),), ((0, 1, 8),), ((0, 0, 2),), ((0, 1, True),),
                       ((0, 2, 1), (1, 2, 2)), ((1, 2, 1), (0, 1, 2)), None):
            with self.subTest(styles=styles), self.assertRaisesRegex(ValueError, "note formatting"):
                InfoSheet("Study", notes="😀µ", note_styles=styles)

    def test_note_editor_styles_selection_and_undo_preserves_unicode(self):
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.addCleanup(root.destroy)
        revised, errors = [], []
        original = InfoSheet("Study", notes="A🧪 B\nµL")
        noop = lambda *_args: None
        editor = InfoEditor(root, original, revised.append, errors.append, noop, noop, noop, None)
        editor.pack(fill="both", expand=True)
        root.update()
        notes = editor.notes
        notes.tag_add("sel", "1.0", "end")
        editor.toggle_note_style(1)
        self.assertEqual(editor.sheet.note_styles, ((0, 7, 1),))
        notes.tag_remove("sel", "1.0", "end")
        notes.tag_add("sel", "2.0", "2.1")
        editor.toggle_note_style(2)
        editor.toggle_note_style(4)
        self.assertEqual(editor.sheet.note_styles, ((0, 5, 1), (5, 6, 7), (6, 7, 1)))
        self.assertEqual(notes.get("1.0", "end-1c"), original.notes)
        notes.delete("2.0", "2.1")
        root.update()
        self.assertEqual((editor.sheet.notes, editor.sheet.note_styles), ("A🧪 B\nL", ((0, 6, 1),)))
        notes.event_generate("<<Undo>>")
        self.assertEqual(editor.sheet.note_styles, ((0, 5, 1), (5, 6, 7), (6, 7, 1)))
        self.assertEqual(editor.sheet.notes, original.notes)
        notes.event_generate("<<Undo>>")
        self.assertEqual(editor.sheet.note_styles, ((0, 5, 1), (5, 6, 3), (6, 7, 1)))
        notes.event_generate("<<Redo>>")
        self.assertEqual(editor.sheet.note_styles, ((0, 5, 1), (5, 6, 7), (6, 7, 1)))
        self.assertEqual(revised[-1], editor.sheet)
        self.assertEqual(errors, [])

    def test_classic_note_import_validates_before_inserting(self):
        from unittest.mock import patch
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.addCleanup(root.destroy)
        errors = []
        noop = lambda *_: None
        editor = InfoEditor(root, InfoSheet("Study", notes="AB"), noop, errors.append, noop, noop, noop, None)
        editor.notes.insert("end-1c", "🧪")
        with TemporaryDirectory() as folder, patch("analisi.info.MAX_INFO_NOTES", 8):
            path = Path(folder) / "append.txt"
            with patch("analisi.info_widget.filedialog.askopenfilename", return_value=str(path)):
                path.write_text("1234", encoding="utf-8")
                editor.import_notes()
                self.assertEqual(editor.notes.get("1.0", "end-1c"), "AB🧪")
                self.assertEqual(len(errors), 1)
                path.write_bytes(b"\xef\xbb\xbfX\r\nY")
                editor.import_notes()
                self.assertEqual(editor.sheet.notes, "AB🧪\n\nX\nY")

    def test_global_numeric_constants_and_ambiguous_names(self):
        sheets = [InfoSheet("Study", (("Scale", "2,5"), ("Code", "007")))]
        dataset = Dataset(pd.DataFrame({"X": [2, 4]}), info=info_contexts(sheets)[None])
        dataset.set_formula("Adjusted", '=X * INFO("scale")')
        dataset.set_formula("Identifier", '=INFO("Code")')
        self.assertEqual(dataset.frame()["Adjusted"].tolist(), [5.0, 10.0])
        self.assertEqual(dataset.frame()["Identifier"].tolist(), ["007", "007"])
        sheets.append(InfoSheet("Another", (("Scale", "9"),)))
        dataset.info = info_contexts(sheets)[None]
        with self.assertRaisesRegex(ValueError, "Ambiguous Info constant"):
            dataset.frame()

    def test_info_references_and_unicode_validation(self):
        self.assertEqual(info_references('=info(" Scale ") + INFO("Offset")'), {"scale", "offset"})
        self.assertEqual(info_references('="INFO(Scale)"'), set())
        with self.assertRaises(ValueError):
            InfoSheet("Study", (("Invalid", "\ud800"),))

    def test_xml_info_only_preserves_sequence_and_multiline_notes(self):
        long_note = "x" * (MAX_INFO_NOTES + 1)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.pzfx"
            path.write_text(
                '<GraphPadPrismFile xmlns="http://graphpad.com/prism/Prism.htm">'
                '<InfoSequence><Ref ID="B"/><Ref ID="A"/></InfoSequence>'
                '<Info ID="A"><Title>Run A</Title><Notes>Readout μM\nSecond line</Notes>'
                '<Constant><Name>Experiment ID</Name><Value>007</Value></Constant></Info>'
                f'<Info ID="B"><Title>Run B</Title><Notes>{long_note}</Notes>'
                '<Constant><Name>Scale</Name><Value>03</Value></Constant></Info></GraphPadPrismFile>',
                encoding="utf-8",
            )
            result, warnings = [], []
            self.assertEqual(load_tables(path, info_sheets=result, import_warnings=warnings), {})
            self.assertEqual([sheet.title for sheet in result], ["Run B", "Run A"])
            self.assertEqual(result[0].fields, (("Scale", "03"),))
            self.assertEqual(result[0].notes, "")
            self.assertEqual(result[1].fields, (("Experiment ID", "007"),))
            self.assertEqual(result[1].notes, "Readout μM\nSecond line")
            self.assertEqual(warnings, [tr("import.skipped_info_note", name="Run B")])

    def test_zip_info_recovers_text_and_supported_emphasis(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.prism"
            with ZipFile(path, "w") as archive:
                archive.writestr("document.json", json.dumps({"sheets": {"info": ["first"]}}))
                archive.writestr("info/first/sheet.json", json.dumps({
                    "@class": "InfoSheet", "uid": "first", "title": "Project info",
                    "notesText": {"string": "Temperature 37 °C",
                                  "formatting": [{"range": "0~10", "attributes": {"fontWeight": "bold"}}]},
                    "constants": [{"name": "Experiment Date", "value": {"string": "1/25/2026", "version": 1}}],
                }))
            result = []
            self.assertEqual(load_tables(path, info_sheets=result), {})
            self.assertEqual(result[0].fields, (("Experiment Date", "1/25/2026"),))
            self.assertEqual(result[0].notes, "Temperature 37 °C")
            self.assertEqual(result[0].note_styles, ((0, 11, NOTE_BOLD),))

    def test_archive_info_recovers_paragraph_alignment_and_preserves_old_readers(self):
        source = "First 🧪\r\nFlow\rRight\rTie"
        with TemporaryDirectory() as directory:
            path = Path(directory) / "aligned-info.pzt"
            with ZipFile(path, "w") as archive:
                archive.writestr("document.json", json.dumps({"sheets": {"info": ["study"]}}))
                archive.writestr("info/study/sheet.json", json.dumps({
                    "@class": "InfoSheet", "uid": "study", "title": "Study", "constants": [],
                    "notesText": {"string": source, "formatting": [
                        {"range": "0~5", "attributes": {"horizontalAlignment": "center", "fontWeight": "bold"}},
                        {"range": "6~8", "attributes": {"horizontalAlignment": "center"}},
                        {"range": "9~13", "attributes": {"horizontalAlignment": "stretch"}},
                        {"range": "14~19", "attributes": {"horizontalAlignment": "right"}},
                        {"range": "20", "attributes": {"horizontalAlignment": "center"}},
                        {"range": "21~22", "attributes": {"horizontalAlignment": "right"}},
                    ]},
                }))
            result = []
            load_tables(path, info_sheets=result)
            sheet, = result
            expected = ((0, 1, "center"), (1, 2, "justify"), (2, 3, "right"))
            self.assertEqual(sheet.note_alignments, expected)
            self.assertEqual(sheet.notes, "First 🧪\nFlow\nRight\nTie")
            self.assertEqual(sheet.note_styles, ((0, 6, NOTE_BOLD),))
            saved = Path(directory) / "aligned-info.alab"
            save_project(saved, {}, info_sheets=result)
            self.assertEqual(load_workspace(saved, include_info=True)[-1], result)
            payload = json.loads(saved.read_text(encoding="utf-8"))
            self.assertNotIn("note_alignments", payload["info_sheets"][0])
            del payload["info_note_alignments"]
            saved.write_text(json.dumps(payload), encoding="utf-8")
            before, = load_workspace(saved, include_info=True)[-1]
            self.assertEqual((before.notes, before.note_styles, before.note_alignments),
                             (sheet.notes, sheet.note_styles, ()))

    def test_archive_experiment_date_is_independent_of_cached_cell_text(self):
        for stored, rows, expected, typed in (
                ("2024-02-29", [("Run", "009"), ("Batch", "003")], (("Run", "2024-02-29"), ("Batch", "003")), True),
                ("2024-02-29", [], (("", "2024-02-29"),), True),
                ("2023-02-29", [("Run", "009")], (("Run", "009"),), False),
                ("20240229", [("Run", "009")], (("Run", "009"),), False),
                (None, [("Run", "009")], (("Run", "009"),), False)):
            with self.subTest(stored=stored, rows=rows), TemporaryDirectory() as directory:
                path = Path(directory) / "study.pzf"
                with ZipFile(path, "w") as archive:
                    archive.writestr("document.json", json.dumps({"sheets": {"info": ["study"]}}))
                    archive.writestr("info/study/sheet.json", json.dumps({
                        "@class": "InfoSheet", "uid": "study", "title": "Run", "experimentDate": stored,
                        "constants": [{"name": k, "value": v} for k, v in rows]}))
                sheets = []
                load_tables(path, info_sheets=sheets)
                self.assertEqual(sheets[0].fields, expected)
                self.assertEqual(sheets[0].has_date_row, typed)
                saved = Path(directory) / "saved.alab"
                save_project(saved, {}, info_sheets=sheets)
                self.assertEqual(load_workspace(saved, include_info=True)[-1], sheets)

    def test_info_selection_header_and_unusable_view_metadata(self):
        from analisi.info import InfoSelection

        start = {"row": -1, "column": 0}
        end = {"row": 1, "column": 1}
        for first, last, expected in ((start, end, InfoSelection(0, 0, 1, 1)),
                                      (end, start, InfoSelection(0, 0, 1, 1)),
                                      (start, {"row": 3, "column": 9}, None),
                                      ({"row": False, "column": 0}, end, None),
                                      (None, end, None)):
            with self.subTest(first=first, last=last), TemporaryDirectory() as directory:
                path = Path(directory) / "view.pzf"
                with ZipFile(path, "w") as archive:
                    archive.writestr("document.json", json.dumps({"sheets": {"info": ["study"]}}))
                    archive.writestr("info/study/sheet.json", json.dumps({
                        "@class": "InfoSheet", "uid": "study", "title": "Study",
                        "constants": [{"name": "Lot", "value": "001"}],
                        "selectedCellsRange": {"startCell": first, "endCell": last}}))
                sheets = []
                load_tables(path, info_sheets=sheets)
                self.assertEqual(sheets[0].fields, (("Lot", "001"),))
                self.assertEqual(sheets[0].selection, expected)

    def test_zip_info_accepts_single_characters_and_counts_unicode_characters(self):
        from analisi.info import NOTE_ITALIC, NOTE_UNDERLINE

        with TemporaryDirectory() as directory:
            path = Path(directory) / "notes.pzf"
            with ZipFile(path, "w") as archive:
                archive.writestr("document.json", json.dumps({"sheets": {"info": ["study"]}}))
                archive.writestr("info/study/sheet.json", json.dumps({
                    "@class": "InfoSheet", "uid": "study", "title": "Study",
                    "notesText": {
                        "string": "Alpha 🧪\rBravó µL\rGamma",
                        "version": 1,
                        "formatting": [
                            {"range": "0~6", "attributes": {"fontWeight": "bold"}},
                            {"range": "7", "attributes": {"tabSpacing": 0.25}},
                            {"range": "8~15", "attributes": {"italic": True}},
                            {"range": "16", "attributes": {}},
                            {"range": "17~21", "attributes": {"underline": True}},
                        ],
                    },
                }))
            sheets, warnings = [], []
            load_tables(path, info_sheets=sheets, import_warnings=warnings)
            self.assertEqual(warnings, [])
            self.assertEqual(sheets[0].notes, "Alpha 🧪\nBravó µL\nGamma")
            self.assertEqual(sheets[0].note_styles, (
                (0, 7, NOTE_BOLD), (8, 16, NOTE_ITALIC), (17, 22, NOTE_UNDERLINE),
            ))

    def test_archive_note_normalizes_lines_and_keeps_valid_styles(self):
        from analisi.info import NOTE_ITALIC, NOTE_UNDERLINE
        from analisi.legacy_notes import archive_note

        attributes = {"fontWeight": "bold", "italic": True, "underline": True}
        note = {"string": "A\r\n🧪\rZ", "formatting": [
            {"range": "0~1", "attributes": {"italic": True}},
            {"range": "3", "attributes": attributes},
            {"range": "5", "attributes": {"underline": True}},
        ]}
        formatted = archive_note(note)
        self.assertEqual((formatted.text, formatted.styles), ("A\n🧪\nZ", (
            (0, 1, NOTE_ITALIC), (2, 3, NOTE_BOLD | NOTE_ITALIC | NOTE_UNDERLINE), (4, 5, NOTE_UNDERLINE),
        )))
        for invalid in ("1", "6", "4~3", "03", "-1", "2~8"):
            note["formatting"][-1]["range"] = invalid
            with self.subTest(range=invalid):
                formatted = archive_note(note)
                self.assertEqual((formatted.text, formatted.styles, formatted.typography), ("A\n🧪\nZ", (), ()))

    def test_archive_note_retains_valid_typefaces_and_ignores_invalid_attributes(self):
        from analisi.info import NOTE_BOLD, NOTE_ITALIC
        from analisi.legacy_notes import archive_note

        note = archive_note({"string": "A🧪\r\nB C", "formatting": [
            {"range": "0~1", "attributes": {"fontFamily": "Georgia", "fontSize": 12.5, "fontWeight": "bold",
                                              "textColor": "#2045BCFF"}},
            {"range": "4", "attributes": {"fontFamily": "", "fontSize": 18.25, "italic": True,
                                           "textColor": "#ff000080"}},
            {"range": "6", "attributes": {"fontFamily": "Arial", "fontSize": -1, "textColor": "#007F35ff"}},
        ]})
        self.assertEqual(note.text, "A🧪\nB C")
        self.assertEqual(note.styles, ((0, 2, NOTE_BOLD), (3, 4, NOTE_ITALIC)))
        self.assertEqual(note.typography, ((0, 2, "Georgia", 12.5), (3, 4, None, 18.25), (5, 6, "Arial", None)))
        self.assertEqual(note.colors, ((0, 2, "#2045bc"), (5, 6, "#007f35")))

    def test_pzf_info_order_and_internal_backing_id_is_not_a_user_link(self):
        def binary_sheet(uid, title, value):
            return group(
                0x38, struct.pack("<H", uid), record(9, title + b"\0"),
                record(0x6D, struct.pack("<ii12x", 17, 1)),
                record(0x6E, b"Project\0"), record(0x6F, value + b"\0"),
            )

        content = bytearray(document([], binary_sheet(2, b"First", b"Temperature"),
                                     binary_sheet(4, b"Second", b"Trait \xb5M")))
        start = 8 + len(record(0x8001, bytes(12))) + struct.calcsize("<HI")
        struct.pack_into("<I", content, start + 56, 2)
        struct.pack_into("<2i", content, start + 8060, 4, 2)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.pzf"
            path.write_bytes(content)
            result = []
            self.assertEqual(load_tables(path, info_sheets=result), {})
            self.assertEqual([sheet.title for sheet in result], ["Second", "First"])
            self.assertEqual(result[0].fields, (("Project", "Trait µM"),))
            self.assertIsNone(result[0].table)

    def test_binary_info_note_recovers_text_and_ignores_unrelated_text_objects(self):
        def note(payload, length):
            header = struct.pack("<5H8x", 0xFFFF, 9, 1, length, 2)
            return group(0x2B, header, record(0x2C, payload), record(0x2D, bytes(32)))

        def info_sheet(uid, title, *notes):
            return group(
                0x38, struct.pack("<H", uid), record(9, title + b"\0"), *notes,
                record(0x6D, struct.pack("<ii12x", -1, 1)),
                record(0x6E, b"Project\0"), record(0x6F, b"Assay\0"),
            )

        payload = b"  Temperature 37 \xb0C\r\r\nVolume\t5 \xb5L\r"
        content = bytearray(document(
            [],
            info_sheet(0, b"Readout", note(payload, len(payload)),
                       group(0x96, b"", note(b"Floating note", 13))),
            info_sheet(1, b"Malformed", note(b"Invalid", 1)),
            info_sheet(2, b"Ambiguous", note(b"First", 5), note(b"Second", 6)),
        ))
        start = 8 + len(record(0x8001, bytes(12))) + struct.calcsize("<HI")
        struct.pack_into("<I", content, start + 56, 3)
        struct.pack_into("<3i", content, start + 8060, 0, 1, 2)
        for suffix in (".pzf", ".pzt"):
            with self.subTest(suffix=suffix), TemporaryDirectory() as directory:
                path = Path(directory) / f"fixture{suffix}"
                path.write_bytes(content)
                result, warnings = [], []
                load_tables(path, info_sheets=result, import_warnings=warnings)
                self.assertEqual([sheet.title for sheet in result], ["Readout", "Malformed", "Ambiguous"])
                self.assertEqual(result[0].notes, "  Temperature 37 °C\n\nVolume\t5 µL\n")
                self.assertEqual(warnings, [tr("import.skipped_info_note", name=title)
                                            for title in ("Malformed", "Ambiguous")])
                for sheet in result[1:]:
                    self.assertEqual(sheet.notes, "")
                    self.assertEqual(sheet.fields, (("Project", "Assay"),))

    def test_binary_info_paragraph_styles_follow_the_text_runs(self):
        payload = b"One\rSame\rLeft\r\rLast"
        character_runs = (struct.pack("<H", 3)
                          + struct.pack("<HIHI", 1, 0, 2, NOTE_BOLD)
                          + struct.pack("<HIHI", 1, 9, 5, 1)
                          + struct.pack("<HIHI", 1, 15, 5, 2))
        paragraph_runs = tuple(record(0x2E, struct.pack("<4H", i, 1, 100, value))
                               for i, value in enumerate((2, 0, 6)))
        for records, expected in ((paragraph_runs, ((0, 2, "right"), (4, 5, "center"))),
                                  ((*paragraph_runs, paragraph_runs[0]), ())):
            with self.subTest(expected=expected), TemporaryDirectory() as directory:
                header = struct.pack("<5H8x", 0xFFFF, 3, 3, len(payload), 0xC000)
                note = group(0x2B, header, record(0x2C, payload), record(0x2D, character_runs), *records)
                sheet = group(0x38, struct.pack("<H", 0), record(9, b"Study\0"), note,
                              record(0x6D, struct.pack("<ii12x", -1, 0)))
                content = bytearray(document([], sheet))
                start = 8 + len(record(0x8001, bytes(12))) + struct.calcsize("<HI")
                struct.pack_into("<I", content, start + 56, 1)
                struct.pack_into("<i", content, start + 8060, 0)
                source = Path(directory) / "aligned.pzf"
                source.write_bytes(content)
                sheets = []
                load_tables(source, info_sheets=sheets)
                imported, = sheets
                self.assertEqual(imported.notes, "One\nSame\nLeft\n\nLast")
                self.assertEqual(imported.note_styles, ((0, len(imported.notes), NOTE_BOLD),))
                self.assertEqual(imported.note_alignments, expected)

    def test_binary_info_note_recovers_emphasis_and_keeps_malformed_styles_as_text(self):
        from analisi.info import NOTE_ITALIC, NOTE_UNDERLINE

        # The style records start at positions 0, 3 and 4 in the stored note.
        payload = b"A\xe9\r\n\xb5"
        header = struct.pack("<5H8x", 0xFFFF, 3, 1, len(payload), 0xC000)
        attrs = struct.Struct("<HI")
        styles = (struct.pack("<H", 3) + attrs.pack(2, 0) + attrs.pack(1, 12)
                  + attrs.pack(2, NOTE_BOLD) + attrs.pack(1, 3) + attrs.pack(2, 0)
                  + attrs.pack(1, 4) + attrs.pack(2, NOTE_ITALIC | NOTE_UNDERLINE))
        misplaced = bytearray(styles)
        struct.pack_into("<I", misplaced, 22, len(payload))
        for records, expected in (
            ((styles,), ((0, 2, NOTE_BOLD), (3, 4, NOTE_ITALIC | NOTE_UNDERLINE))),
            ((styles[:-1],), ()),
            ((bytes(misplaced),), ()),
            ((styles, styles), ()),
        ):
            with self.subTest(expected=expected, records=records), TemporaryDirectory() as directory:
                note = group(0x2B, header, record(0x2C, payload), *(record(0x2D, data) for data in records))
                sheet = group(0x38, struct.pack("<H", 0), record(9, b"Study\0"), note,
                              record(0x6D, struct.pack("<ii12x", -1, 0)))
                content = bytearray(document([], sheet))
                start = 8 + len(record(0x8001, bytes(12))) + struct.calcsize("<HI")
                struct.pack_into("<I", content, start + 56, 1)
                struct.pack_into("<i", content, start + 8060, 0)
                source = Path(directory) / "notes.pzf"
                source.write_bytes(content)
                result, warnings = [], []
                self.assertEqual(load_tables(source, info_sheets=result, import_warnings=warnings), {})
                self.assertEqual(warnings, [])
                imported, = result
                self.assertEqual(imported.notes, "Aé\nµ")
                self.assertEqual(imported.note_styles, expected)
                self.assertEqual(imported.note_typography, ((0, 4, None, 12),) if expected else ())
                saved = Path(directory) / "notes.alab"
                save_project(saved, {}, info_sheets=result)
                _, _, reopened = load_workspace(saved, include_info=True)
                self.assertEqual(reopened, result)
