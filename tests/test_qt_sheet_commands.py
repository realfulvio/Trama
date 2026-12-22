"""Navigator commands, persistent frozen output, and worksheet notes."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from matplotlib.figure import Figure
import pandas as pd

from analisi.analysis_chain import ResultSource
from analisi.figure_export import export_figure, export_pdf_bundle
from analisi.info import InfoSheet
from analisi.presentation import Layout
from analisi.reporting import Result
from analisi.worksheet_join import METHOD as JOIN, RIGHT_SHEET
from trama_qt.project import Project

try:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication, QInputDialog, QMenu, QMessageBox
except ImportError:
    QApplication = None


def sample_project():
    project = Project()
    project.add_tables({"Measurements": pd.DataFrame({"X": [1., 2., 3.], "Y": [2., 4., 6.]}),
                        "Other": pd.DataFrame({"X": [1., 2., 3.]})})
    return project


def result_graph():
    figure = Figure(figsize=(4, 3))
    axes = figure.add_subplot()
    axes.plot([1, 2, 3], [2, 4, 6])
    axes.set_title("Snapshot chart")
    table = pd.DataFrame({"Slope": pd.array([2., pd.NA], dtype="Float64")},
                         index=pd.MultiIndex.from_tuples([("A", 1), ("B", 2)], names=["Series", "Fit"]))
    return Result({"Report": table}, figure)


class ProjectSheetOperations(unittest.TestCase):
    def setUp(self):
        self.project = sample_project()
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def test_extra_highlights_roundtrip_without_new_values_in_legacy_state(self):
        import json

        p = self.project
        path = self.folder / "marked.alab"
        ref = ("data", "Measurements")
        key = p.sheet_key(ref)
        p.highlight_sheet(("data", "Other"), "amber")
        p.set_sheet_frozen(ref, True)
        for color in ("yellow", "red", "orange", "gray"):
            p.highlight_sheet(ref, color)
            p.save(path)
            doc = json.loads(path.read_bytes())
            self.assertNotIn("highlight", doc["sheet_metadata"]["sheets"][key])
            self.assertEqual(doc["sheet_highlight_overrides"], {key: color})
            self.assertEqual(p.sheet_state(ref)["highlight"], color)
            restored = Project()
            restored.load(path)
            self.assertEqual(restored.sheet_state(ref)["highlight"], color)
            self.assertTrue(restored.sheet_locked(ref))
            self.assertEqual(restored.sheet_state(("data", "Other"))["highlight"], "amber")
        p.highlight_sheet(ref, None)
        p.save(path)
        self.assertNotIn("sheet_highlight_overrides", json.loads(path.read_bytes()))

    def test_invalid_highlight_overrides_are_rejected(self):
        import json

        p = self.project
        path = self.folder / "broken.alab"
        ref = ("data", "Other")
        p.highlight_sheet(ref, "green")
        p.save(path)
        doc = json.loads(path.read_bytes())
        key = p.sheet_key(ref)
        for extra in ([], {"data:missing": "red"}, {key: "red"}, {key: "unknown"}):
            doc["sheet_highlight_overrides"] = extra
            path.write_text(json.dumps(doc), encoding="utf-8")
            with self.assertRaises(ValueError):
                Project().load(path)

    def test_rename_keeps_join_recipe_layout_and_undo(self):
        p = self.project
        note = InfoSheet("Calibration", table="Measurements", fields=(("Factor", "2"),))
        p.update_info_sheets({note.uid: note})
        p.edit_cell("Measurements", 0, 1, "7")
        run = p.candidate("Measurements", "Linear regression", {})
        p.add_result(run, result_graph())
        join = p.candidate("Other", JOIN, {RIGHT_SHEET: "Measurements"})
        p.add_result(join, None)
        p.put_layout(Layout("Figures", 1, [run.reference]))
        renamed = p.rename_sheet(("data", "Measurements"), "Calibration $ – 1")
        self.assertEqual(p.info_sheets[note.uid].table, renamed[1])
        self.assertEqual(run.reference, (renamed[1], 0))
        self.assertEqual(p.layouts[0].panels, [run.reference])
        self.assertEqual(p.tables["Other"].analyses[0][1][RIGHT_SHEET], renamed[1])
        title, _ = p.undo()
        self.assertEqual(title, renamed[1])
        self.assertEqual(p.tables[renamed[1]].raw.loc[0, "Y"], 2)

    def test_rename_history_tracks_view_identity_after_deletion(self):
        p = self.project
        for _ in range(2):
            run = p.candidate("Measurements", "Linear regression", {})
            p.add_result(run, result_graph())
        p.rename_sheet(("graph", 0), "First")
        p.rename_sheet(("result", 1), "Second result")
        p.rename_sheet(("graph", 1), "Second graph")
        p.delete_sheet(("graph", 0))
        p.delete_sheet(("result", 0), peer_visible=True)
        self.assertEqual(len(p.history.changes), 1)
        p.undo()
        self.assertNotIn("name", p.sheet_state(("graph", 0)))
        self.assertEqual(p.sheet_state(("result", 0))["name"], "Second result")
        p.undo(redo=True)
        self.assertEqual(p.sheet_title(("graph", 0)), "Second graph")
        p.undo()
        p.rename_sheet(("graph", 0), "Replacement")
        self.assertFalse(p.history.can_apply(redo=True))

    def test_duplicate_and_delete_keep_layout_slots_and_single_view(self):
        p = self.project
        first = p.candidate("Measurements", "Linear regression", {})
        original = p.candidate("Measurements", "Linear regression", {})
        p.add_result(first, result_graph())
        p.add_result(original, result_graph())
        p.put_layout(Layout("Figures", 1, [original.reference]))
        with self.assertRaisesRegex(ValueError, "layout"):
            p.delete_sheet(("graph", 1), peer_visible=True)
        _, duplicate = p.duplicate_sheet(("result", 1))
        self.assertNotEqual(p.runs[duplicate].uid, original.uid)
        self.assertTrue(p.sheet_state(("graph", duplicate))["hidden"])
        p.delete_sheet(("graph", 0), peer_visible=True)
        self.assertTrue(p.sheet_state(("graph", 0))["hidden"])
        p.delete_sheet(("result", 0))
        self.assertEqual(original.reference, ("Measurements", 0))
        self.assertEqual(p.layouts[0].panels, [original.reference])
        self.assertEqual(p.runs[1].slot, 1)
        copied = p.duplicate_sheet(("data", "Measurements"))
        self.assertEqual(len(p.tables[copied[1]].analyses), 0)
        pd.testing.assert_frame_equal(p.tables["Measurements"].raw, p.tables[copied[1]].raw)

    def test_info_copy_keeps_constants_inactive_until_enabled(self):
        p = self.project
        original = InfoSheet("Calibration", (("Factor", "2"),), notes="Text", table="Measurements")
        p.update_info_sheets({original.uid: original})
        _, uid = p.duplicate_sheet(("info", original.uid))
        copied = p.info_sheets[uid]
        self.assertEqual(copied.fields, original.fields)
        self.assertEqual(copied.notes, original.notes)
        self.assertFalse(copied.use_constants)
        self.assertEqual(p.tables["Measurements"].info["factor"], "2")

    def test_invalid_info_operand_cannot_replace_a_readable_project_or_recovery_copy(self):
        from dataclasses import replace

        p = self.project
        note = InfoSheet("Calibration", fields=(("Factor", "2"),), table="Measurements")
        p.update_info_sheets({note.uid: note})
        p.set_formula("Measurements", "Adjusted", '=Y * INFO("Factor")')
        path = self.folder / "before.alab"
        other = self.folder / "copy.alab"
        p.save(path)
        original = path.read_bytes()
        stamp = p.source_stamp
        p.change_info(replace(note, fields=(("Factor", "unknown"),)))
        with self.assertRaisesRegex(ValueError, "Measurements"):
            p.save(path)
        self.assertTrue(p.dirty)
        self.assertEqual(p.source_stamp, stamp)
        self.assertEqual(path.read_bytes(), original)
        with self.assertRaisesRegex(ValueError, "Measurements"):
            p.save(other, as_copy=True)
        self.assertFalse(other.exists())
        with self.assertRaisesRegex(ValueError, "Measurements"):
            p.snapshot().to_bytes()
        reopened = Project()
        reopened.load(path)
        self.assertEqual(list(reopened.tables["Measurements"].frame()["Adjusted"]), [4, 8, 12])
        p.change_info(replace(note, fields=(("Factor", "3"),)))
        p.save(path)
        reopened.load(path)
        self.assertEqual(list(reopened.tables["Measurements"].frame()["Adjusted"]), [6, 12, 18])

    def test_text_info_is_preserved_when_used_as_text(self):
        p = self.project
        note = InfoSheet("Site", fields=(("Code", "001"),))
        p.update_info_sheets({note.uid: note})
        p.set_formula("Measurements", "Site", '=INFO("Code")')
        path = self.folder / "codes.alab"
        p.save(path)
        reopened = Project()
        reopened.load(path)
        self.assertEqual(list(reopened.tables["Measurements"].frame()["Site"]), ["001"] * 3)

    def test_frozen_formula_keeps_the_info_value_across_save(self):
        from dataclasses import replace

        p = self.project
        note = InfoSheet("Calibration", fields=(("Factor", "2"),), table="Measurements")
        p.update_info_sheets({note.uid: note})
        p.set_formula("Measurements", "Adjusted", '=Y * INFO("Factor")')
        target = ("data", "Measurements")
        p.set_sheet_frozen(target, True)
        p.change_info(replace(note, fields=(("Factor", "3"),)))
        path = self.folder / "frozen-formula.alab"
        p.save(path)
        reopened = Project()
        reopened.load(path)
        self.assertEqual(list(reopened.tables["Measurements"].frame()["Adjusted"]), [4, 8, 12])
        reopened.set_sheet_frozen(target, False)
        self.assertEqual(list(reopened.tables["Measurements"].frame()["Adjusted"]), [6, 12, 18])

    def test_frozen_formula_survives_removal_of_its_info_sheet(self):
        from dataclasses import replace

        p = self.project
        note = InfoSheet("Calibration", fields=(("Factor", "2"),), table="Measurements")
        p.update_info_sheets({note.uid: note})
        p.set_formula("Measurements", "Adjusted", '=Y * INFO("Factor")')
        target = ("data", "Measurements")
        p.set_sheet_frozen(target, True)
        p.delete_sheet(("info", note.uid))
        path = self.folder / "frozen-without-source.alab"
        p.save(path)
        reopened = Project()
        reopened.load(path)
        self.assertTrue(reopened.sheet_locked(target))
        self.assertEqual(list(reopened.tables["Measurements"].frame()["Adjusted"]), [4, 8, 12])
        with self.assertRaises(ValueError):
            reopened.set_sheet_frozen(target, False)
        self.assertTrue(reopened.sheet_locked(target))
        reopened.update_info_sheets({note.uid: replace(note, fields=(("Factor", "3"),))})
        reopened.set_sheet_frozen(target, False)
        self.assertEqual(list(reopened.tables["Measurements"].frame()["Adjusted"]), [6, 12, 18])

    def test_incomplete_frozen_context_cannot_fall_back_to_live_info_when_saved(self):
        p = self.project
        note = InfoSheet("Calibration", fields=(("Factor", "2"),), table="Measurements")
        p.update_info_sheets({note.uid: note})
        p.set_formula("Measurements", "Adjusted", '=Y * INFO("Factor")')
        p.set_sheet_frozen(("data", "Measurements"), True)
        p.sheet_metadata["sheets"]["data:Measurements"]["info"] = {}
        path = self.folder / "incomplete.alab"
        with self.assertRaisesRegex(ValueError, "factor"):
            p.save(path)
        self.assertFalse(path.exists())

    def test_note_attachments_follow_their_graph_and_layout_on_family_copy(self):
        from analisi.family_workflow import duplicate_family

        p = self.project
        graph = p.candidate("Measurements", "Linear regression", {})
        p.add_result(graph, result_graph())
        p.put_layout(Layout("Figures", 1, [graph.reference], panel_size="both"))
        notes = [
            InfoSheet("Graph remark", notes="First", floating=True, use_constants=False,
                      worksheet=p.sheet_key(("graph", 0))),
            InfoSheet("Layout remark", notes="Second", floating=True, use_constants=False,
                      worksheet=p.sheet_key(("layout", 0))),
        ]
        p.update_info_sheets({note.uid: note for note in notes})
        p.sync_links(persist=True)
        bundle = duplicate_family(p.tables, p.layouts, p.info_sheets.values(), ("graph", graph.reference),
                                  name="Measurements copy")
        self.assertEqual({note.notes for note in bundle.infos}, {"First", "Second"})
        copied = p.apply_family(bundle)
        graph_note = next(note for note in p.info_sheets.values() if note.notes == "First" and note.uid != notes[0].uid)
        self.assertEqual(graph_note.worksheet, p.sheet_key(copied))
        self.assertEqual(p.layouts[-1].panel_size, "both")
        layout_note = next(note for note in p.info_sheets.values() if note.notes == "Second" and note.uid != notes[1].uid)
        self.assertEqual(layout_note.worksheet, p.sheet_key(("layout", 1)))

    def test_persistent_name_highlight_order_lock_and_cached_output(self):
        p = self.project
        first = p.candidate("Measurements", "Linear regression", {})
        result = result_graph()
        p.add_result(first, result)
        child = p.candidate("Measurements", "Linear regression", {}, source=ResultSource(first.uid, "Report"))
        p.add_result(child, None)
        p.rename_sheet(("result", 0), "Calibrated result $")
        p.rename_sheet(("graph", 0), "Calibrated chart")
        p.highlight_sheet(("graph", 0), "green")
        p.move_sheet(("data", "Other"), [("data", "Measurements"), ("data", "Other")], -1)
        p.set_sheet_frozen(("data", "Other"), True)
        p.set_sheet_frozen(("result", 0), True)
        with self.assertRaisesRegex(ValueError, "frozen"):
            p.edit_cell("Other", 0, 0, "7")
        self.assertFalse(p.plan_refresh([first]).selected)
        self.assertEqual(p.plan_refresh([child]).selected, [child.uid])
        p.edit_cell("Measurements", 0, 1, "7")
        for path in (self.folder / "project.alab", self.folder / "recovery.alab"):
            if path.stem == "project":
                p.save(path)
            else:
                path.write_bytes(p.snapshot().to_bytes())
            reopened = Project()
            reopened.load(path)
            self.assertEqual(reopened.sheet_title(("graph", 0)), "Calibrated chart")
            self.assertEqual(reopened.sheet_title(("result", 0)), "Calibrated result $")
            self.assertEqual(reopened.sheet_state(("graph", 0))["highlight"], "green")
            self.assertEqual(reopened.sheet_state(("data", "Other"))["position"], 0)
            self.assertTrue(reopened.sheet_locked(("data", "Other")))
            self.assertTrue(reopened.sheet_locked(("graph", 0)))
            source = reopened.runs[0]
            pd.testing.assert_frame_equal(source.result.tables["Report"], result.tables["Report"])
            self.assertIsNotNone(source.result.figure._trama_frozen_pdf)
            path = self.folder / "export.pdf"
            export_figure(source.result.figure, path, {"format": "pdf", "width_mm": 80})
            export_pdf_bundle([source.result.figure, source.result.figure], path, {"width_mm": 80})
            import pypdfium2 as pdfium
            with pdfium.PdfDocument(path) as exported:
                self.assertEqual(len(exported), 2)
                page = exported[0]
                try:
                    self.assertIn("Snapshot chart", page.get_textpage().get_text_range())
                finally:
                    page.close()
            affected = reopened.set_sheet_frozen(("result", 0), False)
            self.assertEqual(affected, [source])
            self.assertEqual(reopened.plan_refresh(affected).selected, [source.uid, reopened.runs[1].uid])


@unittest.skipIf(QApplication is None, "PySide6 required")
class NavigatorSheetActions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from trama_qt.window import MainWindow

        self.window = MainWindow()
        self.addCleanup(self.close_window)
        self.window.project.add_tables({title: data.raw for title, data in sample_project().tables.items()})
        self.window.show_sheet("data", "Measurements")
        self.window.show()
        self.window.error = lambda error: self.fail(str(error))
        self.app.processEvents()

    def close_window(self):
        self.window.project.dirty = False
        self.window.close()
        self.app.processEvents()

    def test_save_reports_invalid_info_operand_in_both_languages(self):
        from dataclasses import replace
        from analisi.i18n import active_language, set_language

        self.addCleanup(set_language, active_language())
        w = self.window
        p = w.project
        note = InfoSheet("Calibration", fields=(("Factor", "2"),), table="Measurements")
        p.update_info_sheets({note.uid: note})
        p.set_formula("Measurements", "Adjusted", '=Y * INFO("Factor")')
        with TemporaryDirectory() as folder:
            path = Path(folder) / "keep.alab"
            p.save(path)
            original = path.read_bytes()
            p.change_info(replace(note, fields=(("Factor", "unknown"),)))
            for language, marker in (("en", "Check"), ("it", "Controlla")):
                set_language(language)
                with self.subTest(language=language), patch.object(w, "error") as warning:
                    self.assertFalse(w.save())
                    warning.assert_called_once()
                    message = str(warning.call_args.args[0])
                    for part in (marker, "Measurements", "factor"):
                        self.assertIn(part, message)
                    self.assertEqual(path.read_bytes(), original)

    def test_gallery_matches_manual_graph_order_in_the_navigator(self):
        from trama_qt.gallery_catalog import catalog

        w = self.window
        p = w.project
        for _ in range(2):
            p.add_result(p.candidate("Measurements", "Linear regression", {}), result_graph())
        w.show_sheet("graph", 1)
        w.actions["sheet_move_up"].trigger()
        self.assertEqual(w._worksheet_group(w.selected), [("graph", 1), ("graph", 0)])
        self.assertEqual([entry.ref for entry in catalog(p)], w._worksheet_group(w.selected))

    def test_reorder_sheets_draft_moves_selected_sheet_only_on_acceptance(self):
        from PySide6.QtTest import QTest
        from trama_qt.sheet_order import SheetOrderDialog

        w = self.window
        p = w.project
        p.add_tables({"Aardvark": pd.DataFrame({"X": [42]})})
        w.show_sheet("data", "Other")
        selected = w.selected
        original = w._worksheet_group(selected)
        p.dirty = False
        action = w.actions["sheet_reorder"]
        self.assertIn(action, w.command_menus["Edit"].actions())
        self.assertTrue(action.isEnabled())

        def cancel(dialog):
            dialog.show()
            self.app.processEvents()
            self.assertEqual(dialog.order(), original)
            self.assertEqual(dialog.current_ref(), selected)
            dialog.to_top.click()
            self.assertEqual(dialog.order()[0], selected)
            self.assertFalse(dialog.up.isEnabled())
            dialog.to_bottom.click()
            self.assertEqual(dialog.order()[-1], selected)
            dialog.alphabetical.click()
            self.assertEqual(dialog.order(), sorted(original))
            dialog.reset.click()
            self.assertEqual(dialog.order(), original)
            self.assertEqual(w._worksheet_group(selected), original)
            dialog.reject()
            return dialog.result()

        with patch.object(SheetOrderDialog, "exec", cancel):
            action.trigger()
        self.assertFalse(p.dirty)
        self.assertEqual(w._worksheet_group(selected), original)

        def apply(dialog):
            from PySide6.QtWidgets import QDialogButtonBox

            dialog.show()
            dialog.activateWindow()
            self.assertTrue(QTest.qWaitForWindowActive(dialog))
            buttons = dialog.findChild(QDialogButtonBox)
            buttons.button(QDialogButtonBox.StandardButton.Help).setFocus()
            dialog.sheets.setFocus()
            QTest.keyClick(dialog.sheets, Qt.Key.Key_Up, Qt.KeyboardModifier.AltModifier)
            self.assertEqual(dialog.order()[0], selected)
            self.assertTrue(buttons.button(QDialogButtonBox.StandardButton.Ok).isDefault())
            QTest.keyClick(dialog.sheets, Qt.Key.Key_Return)
            return dialog.result()

        with patch.object(SheetOrderDialog, "exec", apply):
            action.trigger()
        self.assertTrue(p.dirty)
        self.assertEqual(w.selected, selected)
        expected = [original[1], original[0], original[2]]
        self.assertEqual(w._worksheet_group(selected), expected)
        self.assertEqual(list(p.tables), [ref[1] for ref in original])
        with TemporaryDirectory() as folder:
            path = Path(folder) / "order.alab"
            p.save(path)
            restored = Project()
            restored.load(path)
            items = restored.ordered_sheets([(ref[1], ref, "data") for ref in original])
            self.assertEqual([ref for _, ref, _ in items], expected)

    def test_reorder_same_name_graphs_by_drag_keeps_preview_and_identity(self):
        from PySide6.QtCore import QModelIndex
        from PySide6.QtTest import QSignalSpy
        from trama_qt.sheet_order import SheetOrderDialog

        w = self.window
        p = w.project
        for _ in range(2):
            p.add_result(p.candidate("Measurements", "Linear regression", {}), result_graph())
        refs = [("graph", 0), ("graph", 1)]
        for ref in refs:
            p.rename_sheet(ref, "Series")
        before = [run.result for run in p.runs]
        p.dirty = False
        dialog = SheetOrderDialog(w, refs, refs[0])
        self.addCleanup(dialog.reject)
        spy = QSignalSpy(dialog.thumbs.ready)
        dialog.show()
        self.assertTrue(spy.wait(3000))
        self.assertFalse(dialog.image.pixmap().isNull())
        model = dialog.sheets.model()
        self.assertTrue(model.moveRow(QModelIndex(), 0, QModelIndex(), 2))
        self.assertEqual(dialog.order(), refs[::-1])
        self.assertEqual(dialog.current_ref(), refs[0])
        self.assertFalse(dialog.down.isEnabled())
        dialog.alphabetical.click()
        self.assertEqual(dialog.order(), refs[::-1])
        self.assertFalse(p.dirty)
        for index, result in enumerate(before):
            self.assertIs(p.runs[index].result, result)

    def test_edit_menu_last_command_remains_reachable_on_small_screens(self):
        from PySide6.QtCore import QPoint

        w = self.window
        menu = w.command_menus["Edit"]
        menu.popup(w.mapToGlobal(QPoint(10, 10)))
        try:
            action = w.actions["freeze_formula"]
            menu.setActiveAction(action)
            self.app.processEvents()
            self.assertTrue(menu.rect().contains(menu.actionGeometry(action)))
        finally:
            menu.close()

    def test_edit_highlights_follow_the_sheet_and_cancelled_edits(self):
        w = self.window
        menu = w.sheet_highlight_menu
        self.assertIn(menu.menuAction(), w.command_menus["Edit"].actions())
        keys = ("yellow", "red", "blue", "green", "purple", "orange", "gray", "amber", "none")
        actions = [w.actions["sheet_highlight_" + name] for name in keys]
        self.assertEqual([a for a in menu.actions() if not a.isSeparator()], actions)
        self.assertTrue(menu.actions()[-2].isSeparator())
        ref = w.selected
        for name, action in zip(keys[:-1], actions):
            action.trigger()
            self.assertEqual(w.project.sheet_state(ref)["highlight"], name)
            self.assertEqual([a for a in actions if a.isChecked()], [action])
        w.show_sheet("data", "Other")
        self.assertTrue(actions[-1].isChecked())
        with patch.object(w, "prepare_project_change", return_value=False):
            actions[0].trigger()
        self.assertEqual([a for a in actions if a.isChecked()], actions[-1:])
        w.show_sheet(*ref)
        self.assertTrue(actions[-2].isChecked())
        actions[-1].trigger()
        self.assertNotIn("highlight", w.project.sheet_state(ref))
        self.assertTrue(actions[-1].isChecked())
        w.open_gallery()
        self.assertFalse(menu.isEnabled())
        self.assertFalse(any(action.isEnabled() for action in actions))
        w.close_gallery()
        self.assertTrue(menu.isEnabled())

    def test_family_palette_uses_the_linked_sheets_even_when_search_hides_them(self):
        w = self.window
        p = w.project
        note = InfoSheet("Calibration", table="Measurements")
        p.update_info_sheets({note.uid: note})
        for title in ("Measurements", "Other"):
            p.add_result(p.candidate(title, "Linear regression", {}), result_graph())
        p.put_layout(Layout("Shared", 2, [run.reference for run in p.runs]))
        w.show_sheet("data", "Measurements")
        refs = [("data", "Measurements"), ("info", note.uid), ("result", 0), ("graph", 0), ("layout", 0)]
        p.highlight_sheet(("graph", 1), "green")
        w.sheet_search.setText("Measurements")
        w.refresh()
        menu = w.family_highlight_menu
        self.assertIn(menu.menuAction(), w.command_menus["Family"].actions())
        for choice, single in zip(menu.actions(), w.sheet_highlight_menu.actions(), strict=True):
            self.assertEqual(choice.isSeparator(), single.isSeparator())
            if not choice.isSeparator():
                self.assertNotEqual(choice.text(), single.text())
        self.assertTrue(w.actions["family_highlight_none"].isChecked())
        w.actions["sheet_highlight_red"].trigger()
        self.assertFalse(any(a.isChecked() for a in menu.actions()))
        before = p.runs[0].result
        w.actions["family_highlight_orange"].trigger()
        self.assertEqual(w.selected, refs[0])
        self.assertIs(p.runs[0].result, before)
        self.assertTrue(w.actions["family_highlight_orange"].isChecked())
        self.assertTrue(w.actions["sheet_highlight_orange"].isChecked())
        for ref in refs:
            self.assertEqual(p.sheet_state(ref).get("highlight"), "orange", ref)
        self.assertNotIn("highlight", p.sheet_state(("data", "Other")))
        self.assertNotIn("highlight", p.sheet_state(("result", 1)))
        self.assertEqual(p.sheet_state(("graph", 1))["highlight"], "green")
        with TemporaryDirectory() as folder:
            path = Path(folder) / "family.alab"
            p.save(path)
            saved = Project()
            saved.load(path)
            for ref in refs:
                self.assertEqual(saved.sheet_state(ref).get("highlight"), "orange", ref)
        w.actions["family_highlight_none"].trigger()
        for ref in refs:
            self.assertNotIn("highlight", p.sheet_state(ref))
        self.assertEqual(p.sheet_state(("graph", 1))["highlight"], "green")

    def test_family_colors_cancel_and_disable_without_a_family(self):
        w = self.window
        action = w.actions["family_highlight_blue"]
        with patch.object(w, "prepare_project_change", return_value=False):
            action.trigger()
        self.assertFalse(action.isChecked())
        self.assertTrue(w.actions["family_highlight_none"].isChecked())
        self.assertNotIn("highlight", w.project.sheet_state(w.selected))
        w.open_gallery()
        self.assertFalse(action.isEnabled())
        self.assertFalse(w.family_highlight_menu.isEnabled())
        w.close_gallery()
        self.assertTrue(action.isEnabled())
        note = InfoSheet("Shared")
        w.project.update_info_sheets({note.uid: note})
        w.show_sheet("info", note.uid)
        self.assertFalse(action.isEnabled())
        self.assertTrue(w.actions["sheet_highlight_blue"].isEnabled())

    def test_context_palette_marks_only_the_clicked_sheet(self):
        w = self.window
        other = next(item for item in w.navigator.findItems("Other", Qt.MatchFlag.MatchRecursive)
                     if item.data(0, Qt.ItemDataRole.UserRole))
        w._navigator_menu(w.navigator.visualItemRect(other).center())
        popup = self.app.activePopupWidget()
        self.addCleanup(popup.close)
        palette = next(a.menu() for a in popup.actions() if a.text() == w.sheet_highlight_menu.title())
        self.assertEqual([a.text() for a in palette.actions()],
                         [a.text() for a in w.sheet_highlight_menu.actions()])
        palette.actions()[0].trigger()
        self.assertEqual(w.project.sheet_state(("data", "Other"))["highlight"], "yellow")
        self.assertEqual(w.selected, ("data", "Measurements"))
        self.assertTrue(w.actions["sheet_highlight_none"].isChecked())

    def test_highlight_visible_in_navigator_even_on_selected_sheet(self):
        from trama_qt import theme

        w = self.window
        w.actions["sheet_highlight_red"].trigger()
        self.app.processEvents()
        nav = w.navigator
        rect = nav.visualItemRect(nav.currentItem())
        self.assertTrue(rect.isValid())
        pixmap = nav.viewport().grab()
        image = pixmap.toImage()
        y = int(rect.center().y() * pixmap.devicePixelRatio())
        self.assertTrue(any(image.pixelColor(x, y) == theme.color("swatch_red") for x in range(image.width())))

    def test_picker_lists_peers_and_section_buttons_restore_selection(self):
        w = self.window
        p = w.project
        for source in ("Measurements", "Other"):
            run = p.candidate(source, "Linear regression", {})
            p.add_result(run, result_graph())
        info = InfoSheet("Study")
        p.update_info_sheets({info.uid: info})

        def entries():
            return [tuple(w.sheet_picker.itemData(i)) for i in range(w.sheet_picker.count())]

        w.show_sheet("data", "Other")
        self.assertEqual(entries(), [("data", "Measurements"), ("data", "Other")])
        w.show_sheet("graph", 1)
        self.assertEqual(entries(), [("graph", 0), ("graph", 1)])
        w.open_section("info")
        self.assertEqual(entries(), [("info", info.uid)])
        w.open_section("graph")
        self.assertEqual(w.selected, ("graph", 1))
        w.open_section("graph")
        self.assertEqual(w.selected, ("graph", 1))
        w.open_section("data")
        self.assertEqual(w.selected, ("data", "Other"))
        w.show_sheet("graph", 0)
        w.open_section("data")
        self.assertEqual(w.selected, ("data", "Measurements"))
        w.show_sheet("result", 1)
        self.assertEqual(entries(), [("result", 0), ("result", 1)])
        w.open_section("info")
        w.open_section("result")
        self.assertEqual(w.selected, ("result", 1))

    def test_section_bookmarks_follow_rename_delete_and_tab_reset(self):
        from trama_qt.sessions import Sessions

        tabs = Sessions(self.window.project)
        session = tabs.active
        for ref in (("layout", 2), ("data", "First"), ("layout", 0), ("layout", 2)):
            session.visit(ref)
        session.remap_sheet(("layout", 0))
        session.remap_sheet(("data", "First"), ("data", "Revised"))
        self.assertEqual(session.sheet_history, [("layout", 1), ("data", "Revised"), ("layout", 1)])
        self.assertEqual(session.sheet_position, 2)
        self.assertEqual(session.section_sheets, {"data": ("data", "Revised"), "layout": ("layout", 1)})
        other = tabs.add(Project())
        self.assertEqual(other.section_sheets, {})
        session.remap_sheet(("layout", 1))
        self.assertEqual(session.section_sheets, {"data": ("data", "Revised")})
        session.reset(Project())
        self.assertEqual(session.section_sheets, {})

    def test_view_menu_scrolls_when_the_taskbar_covers_the_last_commands(self):
        from PySide6.QtCore import QRect
        from unittest.mock import Mock
        from trama_qt.classic_bar import _fit_menu_columns
        menu = self.window.command_menus["View"]
        menu.setStyleSheet("")
        size = menu.sizeHint()
        window = Mock()
        screen = window.screen.return_value
        screen.availableGeometry.return_value = QRect(0, 0, size.width() + 40, size.height() - 44)
        _fit_menu_columns(menu, window)
        self.assertIn("menu-scrollable: 1", menu.styleSheet())
        self.assertLessEqual(menu.maximumHeight(), size.height() - 44)
        screen.availableGeometry.return_value = QRect(0, 0, size.width() + 40, size.height() + 40)
        _fit_menu_columns(menu, window)
        self.assertEqual(menu.styleSheet(), "")
        self.assertGreaterEqual(menu.maximumHeight(), size.height())

    def test_view_bars_are_independent_across_tabs_and_sheets(self):
        w = self.window
        session = w.sessions.active
        w.project.add_result(w.project.candidate("Measurements", "Linear regression", {}), result_graph())
        revision = w.project.revision
        keys = ("main_toolbar", "navigator", "bottom_toolbar")
        for key in keys:
            self.assertIn(key, w.actions)
        main, nav, bottom = commands = [w.actions[key] for key in keys]
        actions = w.command_menus["View"].actions()
        self.assertEqual([actions[i] for i in (5, 6, 9)], commands)
        self.assertTrue(all(action.isChecked() for action in commands))
        main.trigger()
        self.assertFalse(w.toolbar.isVisible())
        self.assertTrue(w.nav_card.isVisible())
        self.assertTrue(w.statusBar().isVisible())
        bottom.trigger()
        nav.trigger()
        for kind in ("result", "graph"):
            w.show_sheet(kind, 0)
            self.assertFalse(any(action.isChecked() for action in commands))
            self.assertFalse(any(panel.isVisible() for panel in (w.toolbar, w.nav_card, w.statusBar())))
        w.open_section("layout")
        self.assertFalse(w.statusBar().isVisible())
        w.actions["find_sheet"].trigger()
        self.assertTrue(nav.isChecked())
        self.assertTrue(w.nav_card.isVisible())
        self.assertFalse(w.toolbar.isVisible())
        other = w.sessions.add(Project())
        w.switch_project(other)
        self.assertFalse(any(panel.isVisible() for panel in (w.toolbar, w.nav_card, w.statusBar())))
        self.assertFalse(any(action.isEnabled() for action in commands))
        w.switch_project(session)
        self.assertTrue(w.nav_card.isVisible())
        self.assertFalse(w.statusBar().isVisible())
        w.show_sheet("data", "Measurements")
        self.assertFalse(w.toolbar.isVisible())
        main.trigger()
        bottom.trigger()
        self.assertTrue(all(panel.isVisible() for panel in (w.toolbar, w.nav_card, w.statusBar())))
        self.assertEqual(revision, w.project.revision)

    def test_navigator_button_keeps_its_side_panel_icon_after_toggle(self):
        from PySide6.QtWidgets import QToolButton
        from trama_qt import theme

        w = self.window
        nav = w.actions["navigator"]
        button, = [b for b in w.statusBar().findChildren(QToolButton) if b.defaultAction() is nav]
        expected = theme.classic_icon("navigator", toolbar=True).pixmap(16, 16).toImage()
        for checked in (False, True):
            button.click()
            self.assertEqual(button.isChecked(), checked)
            self.assertEqual(button.icon().pixmap(16, 16).toImage(), expected)

    def test_hidden_bottom_bar_keeps_cancel_available(self):
        from concurrent.futures import Future

        w = self.window
        self.assertIn("bottom_toolbar", w.actions)
        bottom = w.actions["bottom_toolbar"]
        bottom.trigger()
        future = Future()
        w._start(future, None, lambda *_: None, "Working")
        try:
            self.assertTrue(w.cancel_button.isVisible())
            self.assertTrue(w.progress.isVisible())
            self.assertFalse(bottom.isChecked())
        finally:
            future.set_result(None)
            w._poll()
        self.assertFalse(w.statusBar().isVisible())
        self.assertFalse(bottom.isChecked())

    def test_empty_section_button_keeps_workspace_and_restores_across_tabs(self):
        from PySide6.QtTest import QTest

        w = self.window
        w.show_sheet("data", "Other")
        session = w.sessions.active
        revision = w.project.revision
        for kind in ("result", "layout"):
            QTest.mouseClick(w.section_buttons[kind], Qt.MouseButton.LeftButton)
            self.assertTrue(w.section_buttons[kind].isChecked())
            self.assertIsNone(self.app.activeModalWidget())
            self.assertIsNone(w.selected)
            self.assertEqual(w.sheet_picker.count(), 0)
            self.assertFalse(w.sheet_picker.isEnabled())
            self.assertFalse(w.actions["sheet_rename"].isEnabled())
            self.assertEqual(w._analysis_input()[0], "Other")
            self.assertTrue(w.nav_card.isVisible())
            self.assertTrue(w.toolbar.isVisible())
            self.assertTrue(w.statusBar().isVisible())
        self.assertEqual(w.project.revision, revision)
        other = w.sessions.add(Project())
        w.switch_project(other)
        self.assertFalse(w.statusBar().isVisible())
        w.switch_project(session)
        self.assertTrue(w.section_buttons["layout"].isChecked())
        w.open_section("data")
        self.assertEqual(w.selected, ("data", "Other"))

    def test_empty_results_has_neighbour_sheets_and_gallery_has_its_own_scope(self):
        w = self.window
        info = InfoSheet("Study")
        w.project.update_info_sheets({info.uid: info})
        w.show_sheet("data", "Measurements")
        w.open_section("result")
        self.assertTrue(w.actions["previous_sheet"].isEnabled())
        self.assertFalse(w.actions["next_sheet"].isEnabled())
        w.actions["previous_sheet"].trigger()
        self.assertEqual(w.selected, ("info", info.uid))
        w.open_section("result")
        w.open_gallery()
        self.assertEqual(w.sheet_picker.count(), 3)
        w.close_gallery()
        self.assertEqual(w.sheet_picker.count(), 0)
        self.assertTrue(w.section_buttons["result"].isChecked())

    def test_status_arrows_section_keys_and_visit_history_take_distinct_routes(self):
        from PySide6.QtTest import QTest

        w = self.window
        info = InfoSheet("Study")
        w.project.update_info_sheets({info.uid: info})
        w.show_sheet("info", info.uid)
        w.show_sheet("data", "Measurements")
        w.activateWindow()
        self.assertTrue(QTest.qWaitForWindowActive(w))
        self.assertFalse(w.sheet_previous.isEnabled())
        self.assertTrue(w.actions["back_sheet"].isEnabled())
        QTest.keyClick(w.sheet, Qt.Key.Key_PageDown, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(w.selected, ("data", "Other"))
        self.assertFalse(w.actions["next_in_section"].isEnabled())
        self.assertTrue(w.sheet_next.isEnabled())
        QTest.keyClick(w.sheet, Qt.Key.Key_PageDown, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(w.selected, ("data", "Other"))
        w.sheet_next.click()
        self.assertEqual(w.selected, ("info", info.uid))
        self.assertFalse(w.sheet_next.isEnabled())
        self.assertFalse(w.actions["previous_in_section"].isEnabled())
        w.open_sheet(("data", "Measurements"))
        QTest.keyClick(w.sheet, Qt.Key.Key_Left, Qt.KeyboardModifier.AltModifier)
        self.assertEqual(w.selected, ("info", info.uid))
        self.assertTrue(w.actions["forward_sheet"].isEnabled())
        w.sheet_previous.click()
        self.assertEqual(w.selected, ("data", "Other"))
        self.assertFalse(w.actions["forward_sheet"].isEnabled())

    def test_section_paging_commits_the_editor_before_recalculating_and_leaving(self):
        from PySide6.QtTest import QTest
        from analisi.workbench import analyse

        w = self.window
        title = "Measurements"
        options = {"X": "X", "Y": "Y"}
        run = w.project.candidate(title, "Linear regression", options)
        index, _ = w.project.add_result(run, analyse(run.method, w.project.tables[title].raw, options))
        w.show_sheet("data", title)
        w.activateWindow()
        self.assertTrue(QTest.qWaitForWindowActive(w))
        cell = w.sheet.model().index(0, 1)
        w.sheet.setCurrentIndex(cell)
        w.sheet.edit(cell)
        editor = w.sheet.indexWidget(cell)
        editor.selectAll()
        QTest.keyClicks(editor, "10")
        QTest.keyClick(editor, Qt.Key.Key_PageDown, Qt.KeyboardModifier.ControlModifier)
        for _ in range(500):
            if w.job is None and w.selected == ("data", "Other"):
                break
            QTest.qWait(20)
        self.assertEqual(w.selected, ("data", "Other"))
        self.assertEqual(float(w.project.tables[title].raw.iat[0, 1]), 10)
        result = w.project.runs[index].result
        self.assertAlmostEqual(float(result.tables["Regression"].at["Slope", "Value"]), -2.)

    def test_empty_section_letter_shortcuts_offer_creation_and_escape_keeps_sheet(self):
        from PySide6.QtCore import QTimer
        from PySide6.QtTest import QTest

        w = self.window
        for letter, expected in ((Qt.Key.Key_R, "AnalysisDialog"), (Qt.Key.Key_L, "LayoutDialog")):
            seen = []

            def close_dialog():
                dialog = self.app.activeModalWidget()
                if dialog is not None:
                    seen.append(type(dialog).__name__)
                    QTest.keyClick(dialog, Qt.Key.Key_Escape)

            w.activateWindow()
            self.assertTrue(QTest.qWaitForWindowActive(w))
            w.sheet.setFocus()
            timer = QTimer(w)
            timer.setSingleShot(True)
            timer.timeout.connect(close_dialog)
            timer.start(150)
            QTest.keyClick(w.sheet, letter, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier)
            timer.stop()
            self.assertEqual(seen, [expected])
            self.assertEqual(w.selected, ("data", "Measurements"))

    def test_picker_title_commits_and_arrow_keeps_navigation(self):
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QStyle, QStyleOptionComboBox

        w = self.window
        picker = w.sheet_picker
        QTest.mouseClick(picker, Qt.MouseButton.LeftButton, pos=picker.rect().center())
        self.assertTrue(picker.editor.isVisible())
        picker.editor.selectAll()
        QTest.keyClicks(picker.editor, "Run seven")
        w.refresh()
        self.assertEqual(picker.editor.text(), "Run seven")
        QTest.keyClick(picker.editor, Qt.Key.Key_Return)
        self.assertEqual(w.selected, ("data", "Run seven"))
        self.assertEqual(w.navigator.currentItem().text(0), "Run seven")
        self.assertFalse(picker.editor.isVisible())

        option = QStyleOptionComboBox()
        picker.initStyleOption(option)
        arrow = picker.style().subControlRect(QStyle.ComplexControl.CC_ComboBox, option,
                                               QStyle.SubControl.SC_ComboBoxArrow, picker)
        QTest.mouseClick(picker, Qt.MouseButton.LeftButton, pos=arrow.center())
        self.assertTrue(picker.view().isVisible())
        self.assertFalse(picker.editor.isVisible())
        QTest.keyClick(picker.view(), Qt.Key.Key_End)
        QTest.keyClick(picker.view(), Qt.Key.Key_Return)
        self.assertEqual(w.selected, ("data", "Other"))

    def test_picker_hides_the_original_caption_while_editing(self):
        from PySide6.QtTest import QTest
        from trama_qt import theme

        self.addCleanup(self.app.setStyleSheet, self.app.styleSheet())
        theme.apply(self.app)
        w = self.window
        picker = w.sheet_picker
        picker.setFixedSize(190, 32)
        snapshots = []
        for name in ("Other", "Measurements"):
            w.show_sheet("data", name)
            QTest.qWait(120)
            QTest.mouseClick(picker, Qt.MouseButton.LeftButton, pos=picker.rect().center())
            picker.editor.clear()
            field = picker.editor.geometry().adjusted(10, 2, -2, -2)
            self.assertGreater(field.width(), 30)
            snapshots.append(picker.grab(field).toImage())
            picker.editor.setText(name)
            QTest.keyClick(picker.editor, Qt.Key.Key_Return)
        self.assertEqual(*snapshots)

    def test_picker_leaving_the_name_updates_only_the_graph_with_one_undo(self):
        from PySide6.QtTest import QTest

        w = self.window
        p = w.project
        run = p.candidate("Measurements", "Linear regression", {})
        p.add_result(run, result_graph())
        w.show_sheet("graph", 0)
        ref = ("graph", 0)
        generated = p.sheet_title(ref)
        picker = w.sheet_picker
        w.activateWindow()
        self.assertTrue(QTest.qWaitForWindowActive(w))
        QTest.mouseClick(picker, Qt.MouseButton.LeftButton, pos=picker.rect().center())
        picker.editor.selectAll()
        QTest.keyClicks(picker.editor, "Edited graph")
        self.assertTrue(picker.editor.hasFocus())
        w.navigator.setFocus()
        self.app.processEvents()
        self.assertEqual(p.sheet_title(ref), "Edited graph")
        self.assertEqual(p.sheet_title(("result", 0)), generated)
        w.actions["undo"].trigger()
        self.assertEqual(p.sheet_title(ref), generated)
        w.actions["redo"].trigger()
        self.assertEqual(picker.currentText(), "Edited graph")

    def test_picker_rejects_duplicate_and_never_renames_a_different_sheet(self):
        from PySide6.QtTest import QTest

        w = self.window
        picker = w.sheet_picker
        QTest.mouseClick(picker, Qt.MouseButton.LeftButton, pos=picker.rect().center())
        picker.editor.setText("Other")
        with patch.object(w, "error") as warning:
            QTest.keyClick(picker.editor, Qt.Key.Key_Return)
            warning.assert_called_once()
        self.assertEqual(picker.currentText(), "Measurements")
        QTest.mouseClick(picker, Qt.MouseButton.LeftButton, pos=picker.rect().center())
        picker.editor.setText("Unconfirmed")
        w.show_sheet("data", "Other")
        self.app.processEvents()
        self.assertEqual(set(w.project.tables), {"Measurements", "Other"})
        self.assertEqual(picker.currentText(), "Other")
        self.assertFalse(picker.editor.isVisible())

    def test_undo_redo_run_sheet_names_from_the_navigator(self):
        from PySide6.QtWidgets import QLabel
        from trama_qt.strings import qt

        w = self.window
        p = w.project
        run = p.candidate("Measurements", "Linear regression", {})
        result = result_graph()
        p.add_result(run, result)
        for kind in ("result", "graph"):
            ref = kind, 0
            w.show_sheet(*ref)
            page = w.page
            generated = p.sheet_title(ref)
            name = f"Custom <{kind}> 7"
            with patch.object(QInputDialog, "getText", return_value=(name, True)):
                w.actions["sheet_rename"].trigger()
            for action, expected in (("undo", generated), ("redo", name)):
                command = w.actions[action]
                self.assertTrue(command.isEnabled())
                self.assertEqual(command.text(), qt(f"qt.{action}_sheet_rename"))
                command.trigger()
                self.assertEqual(w.selected, ref)
                self.assertEqual(w.page.findChild(QLabel, "pageTitle").text(), expected)
                self.assertEqual(w.navigator.currentItem().text(0), expected)
                self.assertIs(w.page, page)
                self.assertIs(run.result, result)
            self.assertEqual(p.sheet_title(("result", 0)), "Custom <result> 7")

    def test_context_targets_clicked_sheet_before_switching(self):
        w = self.window
        other = next(item for item in w.navigator.findItems("Other", Qt.MatchFlag.MatchRecursive)
                     if item.data(0, Qt.ItemDataRole.UserRole))
        w._navigator_menu(w.navigator.visualItemRect(other).center())
        menu = self.app.activePopupWidget()
        self.assertIsInstance(menu, QMenu)
        self.assertEqual(w.selected, ("data", "Measurements"))
        action = next(action for action in menu.actions() if action.text() == w.actions["sheet_rename"].text())
        with patch.object(QInputDialog, "getText", return_value=("Renamed", True)):
            action.trigger()
        self.assertIn("Renamed", w.project.tables)
        self.assertEqual(w.selected, ("data", "Measurements"))
        menu.close()

    def test_imported_graph_note_is_editable_from_the_sheet_action(self):
        from test_legacy_zip_sparse_xy import _write

        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "notes.pzt"
            _write(path, graph_notes=True)
            w = self.window
            w.project.load(path)
            w.show_sheet("graph", 0)
            w.actions["sheet_notes"].trigger()
            notes = w.worksheet_notes
            self.assertEqual(notes.editor.notes.toPlainText(), "Check α\nLimits")
            notes.editor.notes.setPlainText("Rechecked at visit 3")
            w.show_sheet("data", "Signals")
            self.assertIsNone(w.worksheet_notes)
            native = Path(scratch) / "edited.alab"
            w.project.save(native)
            reopened = Project()
            reopened.load(native)
            note, = [item for item in reopened.info_sheets.values() if item.floating]
            self.assertEqual(note.notes, "Rechecked at visit 3")
            self.assertEqual(note.worksheet, reopened.sheet_key(("graph", 0)))

    def test_imported_analysis_opens_with_its_note_on_the_results_sheet(self):
        from test_legacy_anova_diagnostics import write_project
        from analisi.legacy_restore import initial_sheet_reference
        from trama_qt.project import run_view

        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "analysis.pzt"
            write_project(path, {"normalityTests": True}, {"qqPlot": True}, presentation=True)
            w = self.window
            opening = []
            w.project.load(path, initial_sheet=opening)
            ref = initial_sheet_reference(opening, w.project.runs, run_view)
            self.assertEqual(ref, ("result", 0))
            w.show_sheet(*ref)
            notes = w.worksheet_notes
            self.assertIsNotNone(notes)
            self.assertTrue(notes.details.isHidden())
            notes.collapse.click()
            self.assertTrue(notes.editor.notes.tabChangesFocus())
            notes.editor.notes.setPlainText("Verify residuals after editing the table.")
            w.show_sheet("graph", 1)
            self.assertIsNone(w.worksheet_notes)
            note, = w.project.info_sheets.values()
            self.assertEqual(note.worksheet, w.project.sheet_key(ref))
            self.assertEqual(note.notes, "Verify residuals after editing the table.")

    def test_pzf_notes_open_on_their_graph_and_survive_a_round_trip(self):
        from test_legacy_binary_graphs import write_notes_project

        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "notes.pzf"
            write_notes_project(path)
            w = self.window
            w.project.load(path)
            w.project.load(path)
            ref = ("graph", 0)
            w.show_sheet(*ref)
            notes = w.worksheet_notes
            self.assertIsNotNone(notes)
            self.assertEqual(notes.select.count(), 2)
            self.assertTrue(notes.details.isHidden())
            notes.collapse.click()
            self.assertEqual(notes.editor.notes.toPlainText(), "Read café\nLimits")
            notes.editor.notes.setPlainText("Confirm the plotted endpoints.")
            w.show_sheet("graph", 1)
            self.assertIsNot(w.worksheet_notes, notes)
            self.assertEqual(w.worksheet_notes.editor.notes.toPlainText(), "Read café\nLimits")
            w.close_worksheet_notes()
            native = Path(scratch) / "notes.alab"
            w.project.save(native)
            reopened = Project()
            reopened.load(native)
            first, alternative = [n for n in reopened.info_sheets.values()
                                  if n.floats_on(reopened.sheet_key(ref))]
            self.assertEqual(first.notes, "Confirm the plotted endpoints.")
            self.assertEqual(alternative.notes, "Another note.")
            self.assertFalse(first.note_appearance.collapsed)

    def test_graph_note_restores_its_color_window_and_collapsed_state(self):
        from test_legacy_zip_sparse_xy import _write
        from trama_qt import theme

        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "notes.pzt"
            _write(path, graph_notes=True, note_appearance={
                "isAuto": False, "isCollapsed": True, "color": "blue",
                "position": "600;400", "positionCollapsed": "150;90",
                "size": {"width": 900, "height": 450},
                "screenWidth": {"width": 1500, "height": 900}, "screenDPI": 144,
            })
            w = self.window
            w.project.load(path)
            w.show_sheet("data", "Signals")
            self.assertIsNone(w.worksheet_notes)
            w.show_sheet("graph", 0)
            notes = w.worksheet_notes
            self.app.processEvents()
            self.assertTrue(notes.isVisible())
            self.assertFalse(notes.details.isVisible())
            self.assertIn(theme.T["toolbar_blue"], notes.select.styleSheet())
            self.assertLess(notes.height(), 150)
            self.assertEqual(notes.editor.sheet.note_appearance.collapsed_position, (0.1, 0.1))
            self.assertIn(w.actions["help_shortcuts"], notes.actions())
            notes.collapse.click()
            self.app.processEvents()
            self.assertTrue(notes.details.isVisible())
            self.assertTrue(notes.editor.notes.tabChangesFocus())
            self.assertGreaterEqual(notes.height(), 300)
            self.assertIn(theme.T["toolbar_softblue"], notes.editor.notes.styleSheet())
            self.assertEqual(notes.editor.notes.toPlainText(), "Check α\nLimits")
            self.assertEqual(notes.editor.sheet.note_appearance.size, (600, 300))
            self.assertTrue(notes.screen().availableGeometry().contains(notes.frameGeometry()))
            notes.close()
            w.show_sheet("graph", 0)
            self.assertIsNone(w.worksheet_notes)
            native = Path(scratch) / "edited.alab"
            w.project.save(native)
            reopened = Project()
            reopened.load(native)
            note, = [item for item in reopened.info_sheets.values() if item.floating]
            self.assertFalse(note.note_appearance.collapsed)
            self.assertEqual(note.note_appearance.position, (0.4, 400 / 900))

    def test_freeze_changes_model_editability_and_note_is_floating(self):
        w = self.window
        w.actions["sheet_freeze"].trigger()
        self.assertTrue(w.sheet.model().read_only)
        self.assertFalse(w.actions["insert_column"].isEnabled())
        w.actions["sheet_freeze"].trigger()
        self.assertFalse(w.sheet.model().read_only)
        w.actions["sheet_notes"].trigger()
        self.app.processEvents()
        notes = w.worksheet_notes
        self.assertTrue(notes.isVisible())
        self.assertTrue(w.sheet.isVisible())
        notes.add_note()
        notes.editor.notes.setPlainText("Stored when leaving the sheet")
        w.show_sheet("data", "Other")
        self.assertIsNone(w.worksheet_notes)
        note, = w.project.info_sheets.values()
        self.assertTrue(note.floating)
        self.assertEqual(note.table, "Measurements")
        self.assertEqual(note.notes, "Stored when leaving the sheet")

    def test_recent_pzf_grouped_sheet_remains_editable_with_its_note(self):
        from test_legacy_binary import modern_grouped_project

        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "replicates.pzf"
            path.write_bytes(modern_grouped_project())
            w = self.window
            w.project.load(path)
            name = "Replicate worksheet"
            w.show_sheet("data", name)
            model = w.sheet.model()
            self.assertEqual(model.dataset.table_format, "grouped")
            self.assertEqual(model.data(model.index(0, 0)), "Session A")
            self.assertEqual(model.data(model.index(0, 3)), "")
            self.assertEqual(w.worksheet_notes.editor.notes.toPlainText(), "Check the replicate boundaries.")
            w.close_worksheet_notes()
            self.assertTrue(model.setData(model.index(0, 3), "0.875"))
            model.flush_edits()
            native = Path(scratch) / "replicates.alab"
            w.project.save(native)
            reopened = Project()
            reopened.load(native)
            self.assertEqual(reopened.tables[name].raw["Control [3]"].tolist(), [0.875, 4])
            note, = [item for item in reopened.info_sheets.values() if item.floats_on("data:" + name)]
            self.assertEqual(note.notes, "Check the replicate boundaries.")

    def test_pzf_worksheet_note_opens_on_its_owner_and_survives_an_edit(self):
        from test_legacy_binary import notes_project

        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "notes.pzf"
            path.write_bytes(notes_project())
            w = self.window
            w.project.load(path)
            w.show_sheet("data", "Experiment")
            notes = w.worksheet_notes
            self.assertIsNotNone(notes)
            self.assertEqual(notes.select.count(), 2)
            self.assertTrue(notes.details.isHidden())
            notes.collapse.click()
            self.assertEqual(notes.editor.notes.toPlainText(), "Read café\nLimits")
            notes.editor.notes.setPlainText("Verify first worksheet.")
            w.show_sheet("data", "Experiment (2)")
            self.assertIsNot(w.worksheet_notes, notes)
            self.assertEqual(w.worksheet_notes.editor.notes.toPlainText(), "Older worksheet note.")
            w.close_worksheet_notes()
            native = Path(scratch) / "edited.alab"
            w.project.save(native)
            reopened = Project()
            reopened.load(native)
            first, alternative = [n for n in reopened.info_sheets.values() if n.floats_on("data:Experiment")]
            self.assertEqual(first.notes, "Verify first worksheet.")
            self.assertEqual(alternative.notes, "Check the ranges.")
            self.assertFalse(first.note_appearance.collapsed)

    def test_imported_data_notes_keep_individual_appearances_and_follow_their_sheet(self):
        from test_legacy_import import write_notes_archive
        from trama_qt import theme

        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "notes.pzt"
            write_notes_archive(path)
            w = self.window
            w.project.load(path)
            w.project.load(path)
            w.show_sheet("data", "Experiment")
            notes = w.worksheet_notes
            self.assertIsNotNone(notes)
            self.app.processEvents()
            self.assertEqual(notes.select.count(), 2)
            self.assertTrue(notes.details.isHidden())
            self.assertEqual(notes.editor.notes.toPlainText(), "Read α")
            self.assertIn(theme.T["toolbar_blue"], notes.select.styleSheet())
            notes.select.setCurrentIndex(1)
            self.app.processEvents()
            self.assertTrue(notes.details.isVisible())
            self.assertIn(theme.T["warning_bg"], notes.editor.notes.styleSheet())
            notes.editor.notes.setPlainText("Review before export.")

            w.show_sheet("data", "Experiment (2)")
            self.assertIsNot(w.worksheet_notes, notes)
            self.assertEqual(w.worksheet_notes.select.count(), 2)
            w.worksheet_notes.select.setCurrentIndex(1)
            self.assertEqual(w.worksheet_notes.editor.notes.toPlainText(), "Unstyled warning")
            w.show_sheet("data", "Other")
            self.assertIsNone(w.worksheet_notes)

            native = Path(scratch) / "edited.alab"
            w.project.save(native)
            reopened = Project()
            reopened.load(native)
            first, second = [n for n in reopened.info_sheets.values() if n.floats_on("data:Experiment")]
            self.assertEqual((first.notes, second.notes), ("Read α", "Review before export."))
            self.assertTrue(first.note_appearance.collapsed)
            self.assertFalse(second.note_appearance.collapsed)

    def _type_first_response(self, value):
        from PySide6.QtTest import QTest

        sheet = self.window.sheet
        index = sheet.model().index(0, 1)
        sheet.setCurrentIndex(index)
        sheet.edit(index)
        editor = sheet.indexWidget(index)
        editor.selectAll()
        QTest.keyClicks(editor, value)

    def test_analysis_reads_value_still_in_cell_editor(self):
        w = self.window
        self._type_first_response("10")
        with patch.object(w, "_ask") as ask:
            w.analyze()
        ask.assert_called_once()
        title, frame = ask.call_args.args
        self.assertEqual(title, "Measurements")
        self.assertEqual(frame.iat[0, 1], 10)

    def test_analysis_waits_for_linked_result_after_cell_edit(self):
        from PySide6.QtTest import QTest
        from analisi.workbench import analyse

        w = self.window
        title, method = "Measurements", "Linear regression"
        run = w.project.candidate(title, method, {"X": "X", "Y": "Y"})
        w.project.add_result(run, analyse(method, w.project.tables[title].raw, run.options))
        self._type_first_response("10")
        observed = []

        def capture(title, frame, *, initial_method, only):
            slope = w.project.runs[0].result.tables["Regression"].at["Slope", "Value"]
            observed.append((title, frame.iat[0, 1], slope, w.job is None, initial_method, only))

        with patch.object(w, "_ask", side_effect=capture):
            w.analyze(method=method, only=method)
            for _ in range(500):
                if observed:
                    break
                QTest.qWait(20)
        self.assertEqual(observed, [(title, 10, -2, True, method, method)])

    def test_delete_uses_confirmation_and_keeps_other_tab_open(self):
        w = self.window
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
            w._worksheet_command(("data", "Other"), "delete")
        self.assertIn("Other", w.project.tables)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            w._worksheet_command(("data", "Other"), "delete")
        self.assertNotIn("Other", w.project.tables)
        self.assertEqual(w.selected, ("data", "Measurements"))


if __name__ == "__main__":
    unittest.main()
