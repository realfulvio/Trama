"""Info constants must retain the owning data sheet when opening an archive."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

import pandas as pd

from analisi.i18n import tr
from analisi.info import InfoSheet
from trama_qt.project import Project


def write_archive(path, *, link="b", target_uid="b", target_format="column"):
    with ZipFile(path, "w") as archive:
        def put(name, data):
            archive.writestr(name, json.dumps(data))

        put("document.json", {
            "sheets": {"data": ["a", "b"], "info": ["common", "local"]},
            "uiSettings": {"viewMode": "sheet", "currentSheetType": "Info",
                           "currentSheets": {"info": "local"}},
        })
        for key in ("a", "b"):
            table = {"uid": "table-" + key, "format": "column" if key == "a" else target_format,
                     "dataFormat": "y_single", "dataSets": [key]}
            put(f"data/sheets/{key}/sheet.json", {
                "uid": key if key == "a" else target_uid, "title": "Signal", "table": table,
            })
            put(f"data/sets/{key}.json", {"title": "Result"})
            archive.writestr(f"data/tables/table-{key}/data.csv", "1\n2\n3")
        put("info/common/sheet.json", {
            "@class": "InfoSheet", "uid": "common", "title": "Common",
            "constants": [{"name": "Scale", "value": "2"}],
        })
        put("info/local/sheet.json", {
            "@class": "InfoSheet", "uid": "local", "title": "Study",
            "linkedDataSheetID": link, "notesText": "Keep these notes",
            "constants": [{"name": "Scale", "value": "5"}, {"name": "Site", "value": "001"}],
        })


class ImportedInfoLinkTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.source = Path(tmp.name) / "scope.pzf"
        self.saved = self.source.with_suffix(".alab")

    def test_imported_global_is_available_on_existing_tables_before_reopen(self):
        write_archive(self.source)
        p = Project()
        p.add_tables({"Existing": pd.DataFrame({"X": [1, 2]})})
        p.load(self.source)
        self.assertEqual(dict(p.tables["Existing"].info), {"scale": "2"})
        p.set_formula("Existing", "Y", '=X * INFO("Scale")')
        p.save(self.saved)
        reopened = Project()
        reopened.load(self.saved)
        for project in (p, reopened):
            self.assertEqual(list(project.tables["Existing"].frame()["Y"]), [2, 4])
            self.assertEqual(project.tables["Signal (2)"].info["scale"], "5")

    def test_import_cannot_make_a_working_formula_ambiguous(self):
        write_archive(self.source)
        p = Project()
        note = InfoSheet("Factor", fields=(("SCALE", "3"),))
        p.add_tables({"Existing": pd.DataFrame({"X": [1, 2]})}, [note])
        p.set_formula("Existing", "Y", '=X * INFO("Scale")')
        p.save(self.saved)
        before = p.snapshot().to_bytes()
        with self.assertRaisesRegex(ValueError, "scale.*Existing"):
            p.load(self.source)
        self.assertEqual(p.snapshot().to_bytes(), before)
        self.assertFalse(p.dirty)
        self.assertEqual(list(p.tables["Existing"].frame()["Y"]), [3, 6])

    def test_import_that_restores_a_missing_constant_reports_only_affected_runs(self):
        from analisi.reporting import Result

        write_archive(self.source)
        p = Project()
        note = InfoSheet("Factor", fields=(("Scale", "3"),))
        p.add_tables({title: pd.DataFrame({"X": [1, 2]}) for title in ("Existing", "Other")}, [note])
        p.set_formula("Existing", "Y", '=X * INFO("Scale")')
        for title in p.tables:
            p.add_result(p.candidate(title, "Linear regression", {}), Result({}))
        p.update_info_sheets({})
        affected = []
        p.load(self.source, affected_runs=affected)
        self.assertEqual([run.title for run in affected], ["Existing"])
        self.assertEqual(list(p.tables["Existing"].frame()["Y"]), [2, 4])

    def test_import_keeps_local_overrides_and_frozen_constants(self):
        write_archive(self.source)
        p = Project()
        p.add_tables({title: pd.DataFrame({"X": [1, 2]}) for title in ("Local", "Frozen")}, [
            InfoSheet("Factor", fields=(("Scale", "3"),)),
            InfoSheet("Local factor", fields=(("Scale", "7"),), table="Local"),
        ])
        for title in p.tables:
            p.set_formula(title, "Y", '=X * INFO("Scale")')
        p.set_sheet_frozen(("data", "Frozen"), True)
        p.load(self.source)
        p.save(self.saved)
        reopened = Project()
        reopened.load(self.saved)
        for project in (p, reopened):
            self.assertEqual(list(project.tables["Local"].frame()["Y"]), [7, 14])
            self.assertEqual(list(project.tables["Frozen"].frame()["Y"]), [3, 6])

    def test_owner_resolved_by_sheet_id_even_with_duplicate_titles(self):
        write_archive(self.source)
        original = self.source.read_bytes()
        opened, warnings = [], []
        project = Project()
        project.load(self.source, initial_sheet=opened, import_warnings=warnings)
        common, local = project.info_sheets.values()
        self.assertIsNone(common.table)
        self.assertEqual(local.table, "Signal (2)")
        self.assertEqual(opened, [("info", local.uid)])
        self.assertEqual(warnings, [])
        project.save(self.saved)
        reopened = Project()
        reopened.load(self.saved)
        for p in (project, reopened):
            self.assertEqual(p.info_sheets[local.uid], local)
            self.assertEqual(dict(p.tables["Signal"].info), {"scale": "2"})
            self.assertEqual(dict(p.tables["Signal (2)"].info), {"scale": "5", "site": "001"})
        self.assertEqual(self.source.read_bytes(), original)

    def test_import_into_occupied_project_remaps_link_twice(self):
        write_archive(self.source)
        project = Project()
        project.add_tables({"Signal": pd.DataFrame({"Observed": [4]})})
        project.load(self.source)
        local = next(sheet for sheet in project.info_sheets.values() if sheet.title == "Study")
        self.assertEqual(local.table, "Signal (2) (2)")
        self.assertEqual(project.tables[local.table].info["site"], "001")
        for name in ("Signal", "Signal (2)"):
            self.assertNotIn("site", project.tables[name].info)

    def test_unresolved_owner_preserves_notes_but_never_exposes_local_constants(self):
        for case in ({"link": "missing"}, {"link": ["b"]}, {"target_uid": "different"},
                     {"target_format": "unsupported"}, {"link": "table-b"}):
            with self.subTest(case=case):
                write_archive(self.source, **case)
                project, warnings = Project(), []
                project.load(self.source, import_warnings=warnings)
                self.assertIn(tr("import.skipped_info_link", name="Study"), warnings)
                project.save(self.saved)
                reopened = Project()
                reopened.load(self.saved)
                for p in (project, reopened):
                    _, local = p.info_sheets.values()
                    self.assertIsNone(local.table)
                    self.assertFalse(local.use_constants)
                    self.assertEqual(local.notes, "Keep these notes")
                    self.assertEqual(local.fields[-1], ("Site", "001"))
                    for dataset in p.tables.values():
                        self.assertEqual(dict(dataset.info), {"scale": "2"})
