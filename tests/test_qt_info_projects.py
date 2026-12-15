"""Regression and integrity tests for Info-heavy Classic Qt projects (0.152)."""
from dataclasses import replace
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import numpy as np
import pandas as pd

try:
    from PySide6.QtWidgets import QApplication, QMessageBox
except ImportError:
    QApplication = None

from analisi import data as data_mod
from analisi.family_workflow import duplicate_family
from analisi.info import InfoSheet, MAX_INFO_SHEETS, NOTE_BOLD, NOTE_ITALIC, NoteAppearance, info_contexts, table_info_context
from analisi.presentation import Layout
from trama_qt.info_defaults import InfoDefaults
from trama_qt.project import Project


class DanglingInfoUidCleanupTests(unittest.TestCase):
    def test_remove_layout_family_clears_info_sheet_metadata(self):
        project = Project()
        project.add_tables(
            {"T1": pd.DataFrame({"X": [1.0, 2.0, 3.0], "Y": [2.0, 4.0, 6.0]})},
            info_defaults=InfoDefaults(True, False, (("Scale", "2"),)),
        )
        run = project.candidate("T1", "Summary statistics", {})
        project.add_result(run, None)
        project.put_layout(Layout("L1", 1, [run.reference]))
        bundle = duplicate_family(
            project.tables,
            project.layouts,
            tuple(project.info_sheets.values()),
            ("data", "T1"),
            name="T2",
            include_layouts=False,
        )
        before = project.layouts[0]
        after = replace(before, panels=[run.reference])
        prepared = [r for title, ds in bundle.tables.items() for r in project.runs_for(title, ds)]
        project.apply_family(bundle, prepared=prepared)
        project.history.record_layout(0, before, after, family=(bundle, tuple(prepared)))
        project.layouts[0] = after

        copied_uid = bundle.infos[0].uid
        project.highlight_sheet(("info", copied_uid), "yellow")
        self.assertIn(f"info:{copied_uid}", project.sheet_metadata.get("sheets", {}))

        project.undo()

        self.assertNotIn(copied_uid, project.info_sheets)
        self.assertNotIn(f"info:{copied_uid}", project.sheet_metadata.get("sheets", {}))

    @unittest.skipIf(QApplication is None, "PySide6 unavailable")
    def test_worksheet_notes_remove_note_clears_metadata_and_session_history(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        app = QApplication.instance() or QApplication([])
        from trama_qt.window import MainWindow

        window = MainWindow()
        try:
            window.project.add_tables({"T1": pd.DataFrame({"X": [1.0, 2.0]})})
            note = InfoSheet(
                "Float Note",
                notes="Note body",
                table="T1",
                floating=True,
                use_constants=False,
                note_appearance=NoteAppearance(color="blue"),
            )
            window.project.update_info_sheets({note.uid: note})
            window.project.highlight_sheet(("info", note.uid), "red")
            window.show_sheet("info", note.uid)
            window.show_sheet("data", "T1")
            window.open_worksheet_notes()
            app.processEvents()
            with mock.patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
                window.worksheet_notes.remove_note()
            app.processEvents()

            self.assertNotIn(note.uid, window.project.info_sheets)
            self.assertNotIn(f"info:{note.uid}", window.project.sheet_metadata.get("sheets", {}))
            self.assertNotIn(("info", note.uid), window.sessions.active.sheet_history)
            self.assertNotIn(("info", note.uid), window.sessions.active.section_sheets.values())
        finally:
            for session in window.sessions:
                session.project.dirty = False
            window.close()
            app.processEvents()


class DeleteFloatingNoteDetachmentTests(unittest.TestCase):
    def test_delete_info_sheet_detaches_styled_floating_note(self):
        project = Project()
        project.add_tables({"T1": pd.DataFrame({"X": [1.0, 2.0, 3.0]})})
        owner = InfoSheet("Owner Info", table="T1")
        note = InfoSheet(
            "Styled Note",
            notes="Keep this text",
            floating=True,
            use_constants=False,
            worksheet=f"info:{owner.uid}",
            note_appearance=NoteAppearance(size=(500, 320), color="purple", collapsed=True),
        )
        project.update_info_sheets({owner.uid: owner, note.uid: note})

        project.delete_sheet(("info", owner.uid))

        self.assertNotIn(owner.uid, project.info_sheets)
        detached = project.info_sheets[note.uid]
        self.assertIsNone(detached.worksheet)
        self.assertFalse(detached.floating)
        self.assertIsNone(detached.note_appearance)
        self.assertEqual(detached.notes, "Keep this text")

    def test_delete_layout_detaches_styled_floating_note_and_shifts_later_layouts(self):
        project = Project()
        project.add_tables({"T1": pd.DataFrame({"X": [1.0, 2.0, 3.0]})})
        project.put_layout(Layout("L0", 1, [None]))
        project.put_layout(Layout("L1", 1, [None]))
        note_l0 = InfoSheet(
            "Note L0",
            notes="On L0",
            floating=True,
            use_constants=False,
            worksheet="layout:0",
            note_appearance=NoteAppearance(color="red", collapsed=False),
        )
        note_l1 = InfoSheet(
            "Note L1",
            notes="On L1",
            floating=True,
            use_constants=False,
            worksheet="layout:1",
            note_appearance=NoteAppearance(color="blue", collapsed=True),
        )
        project.update_info_sheets({note_l0.uid: note_l0, note_l1.uid: note_l1})

        project.delete_sheet(("layout", 0))

        detached = project.info_sheets[note_l0.uid]
        self.assertIsNone(detached.worksheet)
        self.assertFalse(detached.floating)
        self.assertIsNone(detached.note_appearance)
        shifted = project.info_sheets[note_l1.uid]
        self.assertEqual(shifted.worksheet, "layout:0")
        self.assertTrue(shifted.floating)
        self.assertEqual(shifted.note_appearance, note_l1.note_appearance)

    def test_delete_run_detaches_floating_note_attached_to_peer_view(self):
        project = Project()
        project.add_tables({"T1": pd.DataFrame({"X": [1.0, 2.0, 3.0], "Y": [2.0, 4.0, 6.0]})})
        run = project.candidate("T1", "Summary statistics", {})
        idx, _ = project.add_result(run, None)
        note = InfoSheet(
            "Peer Note",
            notes="Attached to hidden peer",
            floating=True,
            use_constants=False,
            worksheet=f"result:{run.uid}",
            note_appearance=NoteAppearance(color="green", collapsed=True),
        )
        project.update_info_sheets({note.uid: note})

        project.delete_sheet(("graph", idx), peer_visible=False)

        detached = project.info_sheets[note.uid]
        self.assertIsNone(detached.worksheet)
        self.assertFalse(detached.floating)
        self.assertIsNone(detached.note_appearance)
        self.assertNotIn(run.uid, str(detached))


class LocalInfoUpdateIsolationTests(unittest.TestCase):
    def test_table_info_context_matches_info_contexts_across_scopes(self):
        global_a = InfoSheet("Global A", fields=(("Scale", "2"), ("Shared", "10"), ("Dup", "1")))
        global_b = InfoSheet("Global B", fields=(("Dup", "2"),))
        local_a = InfoSheet("Local A", fields=(("Scale", "5"),), table="Alfa")
        local_b = InfoSheet("Local B", fields=(("Scale", "7"), ("LocalOnly", "9")), table="Beta")
        note_only = InfoSheet("Note", fields=(("Scale", "99"),), table="Alfa", floating=True, use_constants=False)
        sheets = (global_a, global_b, local_a, local_b, note_only)
        all_contexts = info_contexts(sheets)
        for table in ("Alfa", "Beta", "Gamma"):
            expected = all_contexts.get(table, all_contexts[None])
            actual = table_info_context(sheets, table)
            self.assertEqual(dict(actual), dict(expected))

    @unittest.skipIf(QApplication is None, "PySide6 unavailable")
    def test_homonymous_constants_local_edit_undo_redo_rename_reopen_and_cosmetic_notes(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        app = QApplication.instance() or QApplication([])
        from trama_qt.window import MainWindow

        with tempfile.TemporaryDirectory() as folder:
            window = MainWindow()
            try:
                defaults = InfoDefaults(True, False, (("Scale", "2,5"), ("Batch", "009")))
                x_vals = [-0.0, 0.125, float("nan"), 1.2345678901234567, -13.0]
                window.project.add_tables(
                    {
                        "Alfa Ω": pd.DataFrame({"X": x_vals}),
                        "Beta": pd.DataFrame({"X": [1.0, 2.0, 3.0, 4.0, 5.0]}),
                        "Gamma": pd.DataFrame({"Z": [10.0, 20.0, 30.0, 40.0, 50.0]}),
                    },
                    info_defaults=defaults,
                )
                window.project.tables["Alfa Ω"].set_formula("Y", '=X * INFO("Scale")')
                window.project.tables["Beta"].set_formula("Y", '=X * INFO("Scale")')
                window.project.tables["Gamma"].set_formula("W", "=Z * 2")
                window.refresh()

                info_alfa = next(s for s in window.project.info_sheets.values() if s.table == "Alfa Ω")
                beta_info_before = window.project.tables["Beta"].info
                gamma_info_before = window.project.tables["Gamma"].info

                window.show_sheet("info", info_alfa.uid)
                app.processEvents()

                # Change constant in Alfa Ω only: Beta and Gamma contexts stay untouched
                self.assertTrue(window.info_editor.commit(fields=(("Scale", "4.0"), ("Batch", "009"))))
                app.processEvents()
                self.assertIs(window.project.tables["Beta"].info, beta_info_before)
                self.assertIs(window.project.tables["Gamma"].info, gamma_info_before)
                np.testing.assert_array_equal(
                    window.project.tables["Alfa Ω"].frame()["Y"].to_numpy(dtype=float),
                    np.array(x_vals, dtype=float) * 4.0,
                )
                np.testing.assert_array_equal(
                    window.project.tables["Beta"].frame()["Y"].to_numpy(dtype=float),
                    np.array([1.0, 2.0, 3.0, 4.0, 5.0]) * 2.5,
                )

                # Undo and Redo via MainWindow
                window.undo()
                app.processEvents()
                np.testing.assert_array_equal(
                    window.project.tables["Alfa Ω"].frame()["Y"].to_numpy(dtype=float),
                    np.array(x_vals, dtype=float) * 2.5,
                )
                window.undo(redo=True)
                app.processEvents()
                np.testing.assert_array_equal(
                    window.project.tables["Alfa Ω"].frame()["Y"].to_numpy(dtype=float),
                    np.array(x_vals, dtype=float) * 4.0,
                )

                # Cosmetic note changes must not re-evaluate any formulas
                note = InfoSheet(
                    "Nota Ω",
                    notes="Prima",
                    table="Alfa Ω",
                    floating=True,
                    use_constants=False,
                    note_appearance=NoteAppearance(size=(420, 300), color="purple", collapsed=False),
                )
                window.project.update_info_sheets({**window.project.info_sheets, note.uid: note})
                with mock.patch.object(data_mod, "formula", wraps=data_mod.formula) as spy:
                    self.assertTrue(
                        window.change_info(
                            replace(
                                note,
                                notes="Dopo",
                                note_appearance=NoteAppearance(size=(500, 350), color="red", collapsed=True),
                            )
                        )
                    )
                    app.processEvents()
                    self.assertEqual(spy.call_count, 0)

                # Rename table and reopen
                window._worksheet_command(("data", "Alfa Ω"), "rename", "Alfa Rinominata Ω")
                app.processEvents()
                self.assertEqual(window.project.info_sheets[info_alfa.uid].table, "Alfa Rinominata Ω")
                path = Path(folder) / "progetto caffè.alab"
                window.project.save(path)

                reopened = Project()
                reopened.load(path)
                alfa_frame = reopened.tables["Alfa Rinominata Ω"].frame()
                np.testing.assert_array_equal(
                    alfa_frame["Y"].to_numpy(dtype=float),
                    np.array(x_vals, dtype=float) * 4.0,
                )
                self.assertTrue(np.signbit(alfa_frame["X"].iloc[0]))
                np.testing.assert_array_equal(
                    reopened.tables["Beta"].frame()["Y"].to_numpy(dtype=float),
                    np.array([1.0, 2.0, 3.0, 4.0, 5.0]) * 2.5,
                )
                np.testing.assert_array_equal(
                    reopened.tables["Gamma"].frame()["W"].to_numpy(dtype=float),
                    np.array([20.0, 40.0, 60.0, 80.0, 100.0]),
                )
            finally:
                for session in window.sessions:
                    session.project.dirty = False
                window.close()
                app.processEvents()


class InfoLimitAndWorkspacePersistenceTests(unittest.TestCase):
    SAMPLE_V2 = Path(__file__).resolve().parent / "data" / "info_projects" / "sample_info_v2.alab"

    def test_limit_500_overflow_leaves_project_state_unchanged(self):
        defaults = InfoDefaults(True, False, (("Scale", "2,5"), ("Batch", "009")))
        project = Project()
        names = [f"T{i}" for i in range(MAX_INFO_SHEETS // 2)]
        project.add_tables({name: pd.DataFrame({"X": [float(i), -0.0]}) for i, name in enumerate(names)},
                           info_defaults=defaults)
        notes = [InfoSheet(f"N{i}", table=name, floating=True, use_constants=False)
                 for i, name in enumerate(names)]
        project.update_info_sheets({**project.info_sheets, **{s.uid: s for s in notes}})
        project.dirty = False

        rev_before = project.revision
        dirty_before = project.dirty
        names_before = list(project.tables)
        table_uids_before = {k: v.uid for k, v in project.tables.items()}
        infos_before = dict(project.info_sheets)
        history_before = (list(project.history.changes), project.history.position)
        t0_before = project.tables["T0"].raw.copy(deep=True)

        with self.assertRaises(ValueError):
            project.add_tables({"Overflow": pd.DataFrame({"X": [99.0]})}, info_defaults=defaults)

        self.assertEqual(list(project.tables), names_before)
        self.assertEqual({k: v.uid for k, v in project.tables.items()}, table_uids_before)
        self.assertEqual(project.info_sheets, infos_before)
        self.assertEqual((list(project.history.changes), project.history.position), history_before)
        self.assertEqual(project.dirty, dirty_before)
        self.assertEqual(project.revision, rev_before)
        pd.testing.assert_frame_equal(project.tables["T0"].raw, t0_before)

    def test_sample_v2_unicode_links_formatted_and_collapsed_note_roundtrip(self):
        self.assertTrue(self.SAMPLE_V2.is_file())
        raw_doc = json.loads(self.SAMPLE_V2.read_text(encoding="utf-8"))
        self.assertEqual(raw_doc["version"], 2)

        project = Project()
        project.load(self.SAMPLE_V2)
        self.assertEqual(list(project.tables), ["Alfa Ω", "Beta", "Gamma"])
        info_a = project.info_sheets["11111111111111111111111111111111"]
        note_b = project.info_sheets["33333333333333333333333333333333"]
        self.assertEqual(info_a.note_links, ((12, 36, "https://example.org/alfa"),))
        self.assertEqual(info_a.note_styles, ((0, 11, NOTE_BOLD),))
        self.assertEqual(info_a.note_alignments, ((1, 2, "center"),))
        self.assertTrue(note_b.floating and note_b.note_appearance.collapsed)
        self.assertEqual(note_b.note_appearance.color, "purple")

        with tempfile.TemporaryDirectory() as folder:
            saved = Path(folder) / "roundtrip Ω.alab"
            project.save(saved)
            self.assertEqual(json.loads(saved.read_text(encoding="utf-8"))["version"], 2)
            reopened = Project()
            reopened.load(saved)
            self.assertEqual(reopened.info_sheets, project.info_sheets)
            alfa = reopened.tables["Alfa Ω"].frame()
            self.assertTrue(np.signbit(alfa["X"].iloc[0]))
            self.assertTrue(pd.isna(alfa["X"].iloc[2]))
            self.assertEqual(float(alfa["X"].iloc[3]).hex(), float(1.2345678901234567).hex())
            self.assertEqual(float(alfa["Y"].iloc[3]).hex(), float(1.2345678901234567 * 2.5).hex())

    def test_workspace_fast_loader_and_saver_preserve_all_column_types_and_validation(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "types.alab"
            p = Project()
            df = pd.DataFrame({
                "F": pd.array([-0.0, 1.5, pd.NA, float("inf"), float("-inf")], dtype="Float64"),
                "I": pd.array([1, 2, pd.NA, -7, 42], dtype="Int64"),
                "S": pd.array(["alfa", "", pd.NA, "Ω", "beta"], dtype="string"),
                "M": pd.Series([2**53 + 1, "txt", None, True, -0.0], dtype=object),
            })
            p.add_tables({"Mixed": df})
            p.save(path)
            raw_bytes = path.read_bytes()
            self.assertEqual(raw_bytes, data_mod.project_bytes(p.tables, layouts=p.layouts,
                                                               info_sheets=tuple(p.info_sheets.values()),
                                                               sheet_metadata=p.sheet_metadata))

            reopened = Project()
            reopened.load(path)
            got = reopened.tables["Mixed"].raw
            self.assertEqual(str(got["F"].dtype), "Float64")
            self.assertEqual(str(got["I"].dtype), "Int64")
            self.assertEqual(str(got["S"].dtype), "string")
            self.assertEqual(str(got["M"].dtype), "object")
            self.assertTrue(np.signbit(got["F"].iloc[0]))
            self.assertTrue(np.isposinf(got["F"].iloc[3]))
            self.assertTrue(np.isneginf(got["F"].iloc[4]))
            self.assertEqual(got["M"].iloc[0], 2**53 + 1)
            self.assertTrue(np.signbit(got["M"].iloc[4]))

            # Invalid dict marker in a saved table must still be rejected
            bad = json.loads(raw_bytes.decode("utf-8"))
            bad["tables"][0]["rows"][0][3] = {"bogus": 1}
            bad_path = Path(folder) / "bad_marker.alab"
            bad_path.write_text(json.dumps(bad), encoding="utf-8")
            with self.assertRaises(ValueError):
                Project().load(bad_path)

    @unittest.skipIf(QApplication is None, "PySide6 unavailable")
    def test_window_simulated_write_error_and_truncated_load_keep_project_recoverable(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        app = QApplication.instance() or QApplication([])
        from trama_qt.window import MainWindow

        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            good = folder / "buono Ω.alab"
            truncated = folder / "troncato.alab"
            window = MainWindow()
            try:
                window.project.add_tables(
                    {"Dati Ω": pd.DataFrame({"X": [-0.0, 1.5, float("nan")]})},
                    info_defaults=InfoDefaults(True, False, (("Scale", "2,5"),)),
                )
                window.project.tables["Dati Ω"].set_formula("Y", '=X * INFO("Scale")')
                window.project.save(good)
                good_bytes = good.read_bytes()

                sheet = next(iter(window.project.info_sheets.values()))
                window.change_info(replace(sheet, fields=(("Scale", "4.0"),)))
                self.assertTrue(window.project.dirty)

                with mock.patch.object(QMessageBox, "warning") as warn, \
                        mock.patch("os.replace", side_effect=OSError("Simulated disk full")):
                    self.assertFalse(window.save())
                    self.assertTrue(warn.called)

                self.assertEqual(good.read_bytes(), good_bytes)
                self.assertEqual([p.name for p in folder.iterdir()], [good.name])
                self.assertTrue(window.project.dirty)
                self.assertEqual(window.project.info_sheets[sheet.uid].fields, (("Scale", "4.0"),))

                # Good file on disk is still readable
                disk_check = Project()
                disk_check.load(good)
                self.assertEqual(disk_check.info_sheets[sheet.uid].fields, (("Scale", "2,5"),))

                # Current project remains recoverable and saveable
                self.assertTrue(window.save())
                self.assertFalse(window.project.dirty)

                # Truncated file load from window must fail cleanly without disturbing active project
                truncated.write_bytes(good_bytes[:len(good_bytes) // 2])
                tabs_before = len(window.sessions)
                active_before = window.project
                with mock.patch.object(QMessageBox, "warning") as warn:
                    window.open_path(truncated)
                    app.processEvents()
                    self.assertTrue(warn.called)
                self.assertEqual(len(window.sessions), tabs_before)
                self.assertIs(window.project, active_before)
                self.assertIn("Dati Ω", window.project.tables)
            finally:
                for session in window.sessions:
                    session.project.dirty = False
                window.close()
                app.processEvents()


@unittest.skipIf(QApplication is None, "PySide6 unavailable")
class ImportedFloatingNoteTests(unittest.TestCase):
    def test_pzf_note_alignment_is_displayed_and_survives_reopening(self):
        from tests.test_legacy_binary import aligned_worksheet_note, dataset, document, sheet
        from trama_qt.info_editor import read_note_alignments
        from trama_qt.window import MainWindow

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        app = QApplication.instance() or QApplication([])
        window = MainWindow()
        try:
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                source = root / "notes.pzf"
                source.write_bytes(document([3], sheet(
                    3, b"Experiment", links=[(0, 1, 1)],
                    datasets=[dataset(1, 3, 8, b"Response", [(1, 3)])],
                    notes=[aligned_worksheet_note(0)],
                )))
                destination = root / "notes.alab"
                expected = ((0, 2, "right"), (4, 5, "center"))
                for path in (source, destination):
                    window.open_path(path)
                    window.show_sheet("data", "Experiment")
                    window.open_worksheet_notes()
                    app.processEvents()
                    editor = window.worksheet_notes.editor.notes
                    self.assertEqual(editor.toPlainText(), "First\nNext\nLeft\n\nLast")
                    self.assertEqual(read_note_alignments(editor), expected)
                    window.close_worksheet_notes()
                    if path == source:
                        window.project.save(destination)
        finally:
            for session in window.sessions:
                session.project.dirty = False
            window.close()
            app.processEvents()


class WorkspaceTypeParityTests(unittest.TestCase):
    def _loaded(self, kind, cells):
        frame = pd.DataFrame({"S": cells}, dtype=object)
        document = data_mod.project_document({"Source": data_mod.Dataset(frame)})
        table, = document["tables"]
        table["kinds"] = [kind]
        table["rows"] = [[value] for value in cells]
        payload = json.dumps(document).encode()
        tables, _layouts = data_mod.load_workspace(None, payload=payload)
        return tables["Source"].raw["S"]

    def test_numeric_column_with_json_integer_and_float_preserves_large_integer(self):
        big = 2 ** 53 + 1
        for cells in ([big, 1.0], [big, 1.0, None], [big, 0.125], [big, -0.0], [big, -0.5, None]):
            with self.subTest(cells=cells):
                series = self._loaded("numeric", cells)
                self.assertEqual(int(series.iloc[0]), big)
                self.assertEqual(float(series.iloc[1]).hex(), cells[1].hex())
                if cells[-1] is None:
                    self.assertTrue(pd.isna(series.iloc[2]))
                data = data_mod.Dataset(series.to_frame())
                again, _ = data_mod.load_workspace(None, payload=data_mod.project_bytes({"Source": data}))
                reread = again["Source"].raw["S"]
                self.assertEqual(int(reread.iloc[0]), big)
                self.assertEqual(float(reread.iloc[1]).hex(), cells[1].hex())

    def test_numeric_column_spanning_signed_and_unsigned_ranges_keeps_every_digit(self):
        big = 2 ** 64 - 1
        unsigned = self._loaded("numeric", [big, 0, None])
        self.assertEqual(int(unsigned.iloc[0]), big)
        self.assertTrue(pd.api.types.is_unsigned_integer_dtype(unsigned))
        for cells in ([big, -1, None], [-1, big, None], [2 ** 63 + 1, -(2 ** 63), None]):
            with self.subTest(cells=cells):
                series = self._loaded("numeric", cells)
                self.assertEqual([int(v) for v in series.iloc[:2]], cells[:2])
                self.assertTrue(pd.isna(series.iloc[2]))
                payload = data_mod.project_bytes({"Source": data_mod.Dataset(series.to_frame())})
                reopened, _ = data_mod.load_workspace(None, payload=payload)
                self.assertEqual(reopened["Source"].raw["S"].tolist(), cells)

    def test_mixed_column_with_only_strings_preserves_empty_cells_and_none(self):
        series = self._loaded("mixed", [None, "", "0015"])
        self.assertEqual(series.dtype, object)
        self.assertIsNone(series.iloc[0])
        self.assertEqual(series.iloc[1], "")
        self.assertEqual(series.iloc[2], "0015")


if __name__ == "__main__":
    unittest.main()
