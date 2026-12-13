"""Edit → Find in Project… (Classica Qt): engine, scopes, navigation, staleness, filters, precision."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pandas as pd
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from analisi.cell_search import SearchOptions
from analisi.data import Dataset
from analisi.i18n import set_language
from analisi.info import InfoSheet
from analisi.project_search import (
    INFO_FIELD,
    INFO_NOTE,
    KIND_DATA,
    KIND_INFO,
    KIND_RESULT,
    DataSheetTarget,
    InfoSheetTarget,
    ProjectScan,
    resolve_data_position,
)
from analisi.row_filter import FilterCondition, MODE_ALL, RowFilter, TEXT_CONTAINS
from analisi.worksheet_column_identity import current_ids
from analisi.worksheet_number_format import Renderer
from analisi.worksheet_row_identity import after_permutation
from trama_qt import theme
from trama_qt.classic_bar import MENUS
from trama_qt.project import Project, Run
from trama_qt.window import MainWindow


MISURE_ROWS = [
    ["Dose Ω", 1.25, "Base"],
    ["Controllo", 3.125, "Esclusa"],
    ["Dose β", 4.5, "Dose Ω intermedia"],
    ["dose ω", 6.1, "Controllo"],
]
CONTROLLI_ROWS = [
    ["Dose Ω", 2.25],
    ["Dose β", 4.0],
]


def _misure_frame():
    return pd.DataFrame(MISURE_ROWS, columns=["Condizione", "Misura", "Descrizione"]).astype(
        {"Condizione": "string", "Descrizione": "string"}
    )


def _controlli_frame():
    return pd.DataFrame(CONTROLLI_ROWS, columns=["Condizione", "Misura"]).astype({"Condizione": "string"})


class ProjectSearchEngineTests(unittest.TestCase):
    def test_literal_unicode_order_and_info_dedup_by_uid(self):
        ds1 = Dataset(_misure_frame(), table_format="multivariable")
        ds2 = Dataset(_controlli_frame(), table_format="multivariable")
        info = InfoSheet(
            "Esperimento",
            fields=(("Protocollo", "Dose Ω"), ("Lotto", "A$1")),
            notes="Si confronta Dose Ω\nSeconda Dose Ω qui",
        )
        note_a = InfoSheet("Nota comune", notes="Valore Dose Ω A", table="Misure", floating=True, use_constants=False)
        note_b = InfoSheet("Nota comune", notes="Valore Dose Ω B", table="Misure", floating=True, use_constants=False)
        targets = [
            DataSheetTarget(ds1.uid, "Misure", ds1.frame(), ds1.raw, ds1.formulas, Renderer({}), frozenset(), None, 1),
            DataSheetTarget(ds2.uid, "Controlli", ds2.frame(), ds2.raw, ds2.formulas, Renderer({}), frozenset(), None, 1),
            InfoSheetTarget(info.uid, info.title, info.fields, info.notes, False, "", (id(info.fields), id(info.notes)), 1),
            # Duplicate the exact same uid (must be deduplicated) and add two distinct uids with the same title.
            InfoSheetTarget(note_a.uid, note_a.title, (), note_a.notes, True, "Misure", (id(note_a.fields), id(note_a.notes)), 1),
            InfoSheetTarget(note_a.uid, note_a.title, (), note_a.notes, True, "Misure", (id(note_a.fields), id(note_a.notes)), 1),
            InfoSheetTarget(note_b.uid, note_b.title, (), note_b.notes, True, "Misure", (id(note_b.fields), id(note_b.notes)), 1),
        ]
        scan = ProjectScan(targets, SearchOptions("Dose Ω"), chunk=2)
        matches = scan.run()
        self.assertEqual(scan.total_matches, 9)
        self.assertEqual(
            [(m.kind, m.sheet_title, m.row_index, m.col_index, m.position) for m in matches[:4]],
            [
                (KIND_DATA, "Misure", 0, 0, 0),
                (KIND_DATA, "Misure", 2, 2, 0),
                (KIND_DATA, "Misure", 3, 0, 0),
                (KIND_DATA, "Controlli", 0, 0, 0),
            ],
        )
        info_matches = [m for m in matches if m.kind == KIND_INFO]
        self.assertEqual(len(info_matches), 5)
        self.assertEqual(info_matches[0].info_kind, INFO_FIELD)
        self.assertEqual(info_matches[0].field_name, "Protocollo")
        self.assertEqual(info_matches[1].info_kind, INFO_NOTE)
        self.assertEqual(info_matches[2].info_kind, INFO_NOTE)
        self.assertLess(info_matches[1].position, info_matches[2].position)
        floating_uids = [m.sheet_uid for m in info_matches if m.floating]
        self.assertEqual(floating_uids, [note_a.uid, note_b.uid])

    def test_limit_caps_matches_but_counts_exact_total_and_supports_cancel(self):
        frame = pd.DataFrame({"Testo": [f"Dose Ω {i}" for i in range(40)]}).astype({"Testo": "string"})
        ds = Dataset(frame, table_format="multivariable")
        target = DataSheetTarget(ds.uid, "Big", ds.frame(), ds.raw, ds.formulas, Renderer({}), frozenset(), None, 1)
        scan = ProjectScan([target], SearchOptions("Dose Ω"), limit=7, chunk=5)
        matches = scan.run()
        self.assertEqual(len(matches), 7)
        self.assertEqual(scan.total_matches, 40)
        self.assertTrue(scan.truncated)
        self.assertEqual([m.row_index for m in matches], list(range(7)))

        # Cancel mid-scan
        scan2 = ProjectScan([target], SearchOptions("Dose Ω"), limit=50, chunk=5)
        scan2.step()
        scan2.cancel()
        self.assertTrue(scan2.cancelled)
        self.assertEqual(len(scan2.matches), 5)
        self.assertLess(scan2.total_matches, 40)

    def test_numeric_display_and_full_precision_plain_text(self):
        frame = pd.DataFrame({"Valore": [1.234567890123, 2.5]})
        ds = Dataset(frame, table_format="multivariable")
        renderer = Renderer({0: {"mode": "fixed", "digits": 2}})
        target = DataSheetTarget(ds.uid, "Num", ds.frame(), ds.raw, ds.formulas, renderer, frozenset(), None, 1)
        for query in ("1.23", "1.234567890123"):
            scan = ProjectScan([target], SearchOptions(query, whole_cell=True))
            matches = scan.run()
            self.assertEqual(len(matches), 1, query)
            self.assertEqual(matches[0].preview.replace(",", "."), "1.23")
            self.assertEqual(matches[0].plain_text, "1.234567890123")

    def test_resolve_data_position_follows_row_identity_after_reorder(self):
        ds = Dataset(_misure_frame(), table_format="multivariable")
        target = DataSheetTarget(ds.uid, "Misure", ds.frame(), ds.raw, ds.formulas, Renderer({}), frozenset(), None, 1)
        first = ProjectScan([target], SearchOptions("Dose Ω", whole_cell=True, case_sensitive=True)).run()[0]
        self.assertEqual(resolve_data_position(ds, first), (0, 0))
        # Reverse rows preserving row identities
        order = [3, 2, 1, 0]
        spans = after_permutation(ds.raw, order)
        reordered = ds.raw.iloc[order].reset_index(drop=True)
        reordered.attrs["point_row_spans"] = spans
        ds.raw = reordered
        self.assertEqual(resolve_data_position(ds, first), (3, 0))


class QtProjectSearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["trama-qt-project-search"])

    def setUp(self):
        set_language("en")
        theme.apply(self.app, dark=False)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.window = MainWindow()
        self.addCleanup(self._cleanup)
        self.errors = []
        self.window.error = lambda err: self.errors.append(str(err))
        self.window.resize(1024, 768)
        self.window.show()
        self._build_oracle_project()
        self.app.processEvents()

    def _cleanup(self):
        set_language("en")
        theme.apply(self.app, dark=False)
        if self.window.project_search is not None:
            self.window.project_search.close()
        if self.window.cell_search is not None:
            self.window.cell_search.close()
        for session in self.window.sessions.items:
            session.project.dirty = False
        self.window.close()
        self.app.processEvents()

    def _wait(self):
        for _ in range(300):
            self.app.processEvents()
            if self.window.job is None:
                return
            QTest.qWait(20)

    def _build_oracle_project(self):
        project = self.window.project
        project.add_tables({
            "Misure": _misure_frame(),
            "Controlli": _controlli_frame(),
        })
        info = InfoSheet(
            "Esperimento",
            fields=(("Protocollo", "Dose Ω"),),
            notes="Si confronta Dose Ω",
        )
        project.update_info_sheets({info.uid: info})
        project.dirty = False
        self.window.show_sheet("data", "Misure")

    def _open_panel(self, query="", *, data=True, results=True, info=True, case=False, whole=False):
        self.window.open_project_search()
        panel = self.window.project_search
        panel.scope_data.setChecked(data)
        panel.scope_results.setChecked(results)
        panel.scope_info.setChecked(info)
        panel.case.setChecked(case)
        panel.whole.setChecked(whole)
        panel.query.setText(query)
        return panel

    def test_menu_shortcut_no_conflict_and_command_palette(self):
        edit = dict(MENUS)["Edit"]
        self.assertIn("find_project", edit)
        self.assertIn("find_cells", edit)
        self.assertIn("replace_cells", edit)
        actions = self.window.actions
        self.assertEqual(actions["find_project"].shortcut().toString(), "Ctrl+Alt+F")
        self.assertEqual(actions["find_sheet"].shortcut().toString(), "Ctrl+F")
        self.assertEqual(actions["replace_cells"].shortcut().toString(), "Ctrl+H")
        self.assertEqual(actions["format_graph"].shortcut().toString(), "Ctrl+Shift+F")
        self.assertTrue(actions["find_project"].isEnabled())

        from trama_qt.command_search import CommandSearchDialog

        dialog = CommandSearchDialog(self.window)
        self.addCleanup(dialog.deleteLater)
        dialog.query.setText("Find in Project")
        captions = [dialog.results.topLevelItem(i).text(0) for i in range(dialog.results.topLevelItemCount())]
        self.assertTrue(any("Find in Project" in caption for caption in captions), captions)

    def test_oracle_case_navigation_and_zero_recalculations(self):
        panel = self._open_panel("Dose Ω", data=True, results=False, info=True, case=False, whole=False)
        with patch.object(self.window, "refresh_runs") as refresh_mock, \
                patch("trama_qt.project.compute") as compute_mock:
            panel.start_search()
            panel.run_scan_now()
            matches = panel.model.matches()
            self.assertEqual(len(matches), 6)
            opened = 0
            for match in matches:
                self.assertTrue(panel.open_match(match))
                opened += 1
                if match.kind == KIND_DATA:
                    self.assertEqual(self.window.selected, ("data", match.sheet_title))
                    cur = self.window.sheet.currentIndex()
                    self.assertEqual((cur.row(), cur.column()), (match.row_index, match.col_index))
                elif match.kind == KIND_INFO and match.info_kind == INFO_FIELD:
                    self.assertEqual(self.window.selected, ("info", match.sheet_uid))
                    self.assertEqual(self.window.info_editor.table.currentRow(), match.row_index)
                    self.assertEqual(self.window.info_editor.table.currentColumn(), match.col_index)
                elif match.kind == KIND_INFO and match.info_kind == INFO_NOTE:
                    self.assertEqual(self.window.selected, ("info", match.sheet_uid))
                    self.assertEqual(self.window.info_editor.notes.textCursor().selectedText(), "Dose Ω")
            self.assertEqual(opened, 6)
            self.assertEqual(refresh_mock.call_count, 0)
            self.assertEqual(compute_mock.call_count, 0)
        self.assertFalse(self.window.project.dirty)

    def test_real_result_search_opens_correct_tab_and_never_recalculates(self):
        from analisi.workbench import analyse

        project = self.window.project
        # 1) Categorical frequency distribution via Pareto plot on Misure.Condizione (2 tabs: Pareto categories + Settings)
        pareto_opts = {"Category": "Condizione"}
        pareto_run = Run("Pareto plot", "Misure", pareto_opts)
        pareto_res = analyse("Pareto plot", project.tables["Misure"].frame(), pareto_opts)
        project.add_result(pareto_run, pareto_res)
        # 2) Also add a pending (uncomputed) result to verify pending-skipped count without calculating it.
        pending_run = Run("Descriptive statistics", "Misure", {"Variables": ["Misura"]})
        project.runs.append(pending_run)
        project.dirty = False
        self.window.refresh()

        panel = self._open_panel("Dose Ω", data=False, results=True, info=False)
        with patch.object(self.window, "refresh_runs") as refresh_mock, \
                patch("trama_qt.project.compute") as compute_mock, \
                patch("analisi.workbench.analyse") as analyse_mock:
            panel.start_search()
            panel.run_scan_now()
            matches = panel.model.matches()
            # Matches: Pareto categories -> Dose Ω (row 0), dose ω (row 3); Settings -> Threshold category = dose ω
            self.assertGreaterEqual(len(matches), 3)
            self.assertIn("1 pending result", panel.notice.text())
            self.assertIsNone(pending_run.result)
            # Open the Settings tab match (tab index 1) first to prove non-default tab switching works
            settings_match = next(m for m in matches if m.table_key == "Settings")
            self.assertTrue(panel.open_match(settings_match))
            self.assertEqual(self.window.selected[0], "result")
            self.assertEqual(self.window.result_tabs.currentIndex(), 1)
            cur = self.window.result_tabs.currentWidget().currentIndex()
            self.assertEqual((cur.row(), cur.column()), (settings_match.row_index, settings_match.col_index))
            # Open the Pareto categories tab match (tab index 0)
            cat_match = next(m for m in matches if m.table_key == "Pareto categories")
            self.assertTrue(panel.open_match(cat_match))
            self.assertEqual(self.window.result_tabs.currentIndex(), 0)
            # Repeat search — still 0 fits/recalculations!
            panel.start_search()
            panel.run_scan_now()
            self.assertEqual(refresh_mock.call_count, 0)
            self.assertEqual(compute_mock.call_count, 0)
            self.assertEqual(analyse_mock.call_count, 0)
        self.assertFalse(self.window.project.dirty)

    def test_whole_cell_numeric_display_and_full_precision_copy(self):
        project = self.window.project
        project.tables["Misure"].raw.iat[0, 1] = 1.234567890123
        project.set_table_number_format("Misure", ["Misura"], {"mode": "fixed", "digits": 2})
        project.dirty = False
        self.window.reshow()

        # Whole cell search for Dose Ω excludes "Dose Ω intermedia" and "Si confronta Dose Ω"
        panel = self._open_panel("Dose Ω", whole=True)
        panel.start_search()
        panel.run_scan_now()
        self.assertEqual(len(panel.model.matches()), 4)

        # Numeric search by displayed rounded value "1.23" finds cell B1 and copies full precision
        panel = self._open_panel("1.23", whole=True, data=True, results=False, info=False)
        panel.start_search()
        panel.run_scan_now()
        matches = panel.model.matches()
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0].preview.replace(",", "."), "1.23")
        self.assertEqual(matches[0].plain_text, "1.234567890123")
        panel.results_view.selectRow(0)
        self.assertTrue(panel.copy_selected())
        self.assertEqual(QGuiApplication.clipboard().text(), "1.234567890123")
        self.assertTrue(panel.open_match(matches[0]))
        self.window.sheet.copy()
        from analisi.grid_data import clipboard_decimal_mark
        expected_clip = "1.234567890123".replace(".", clipboard_decimal_mark())
        self.assertEqual(QGuiApplication.clipboard().text().strip(), expected_clip)

    def test_row_filter_temporary_navigation_and_excluded_status(self):
        project = self.window.project
        ds = project.tables["Misure"]
        # Exclude cell (0, 0) "Dose Ω"
        project.toggle_exclusion("Misure", [(0, 0)])
        project.dirty = False
        self.window.reshow()
        # Apply view-only row filter keeping only rows containing "Controllo" in Condizione (hides row 0, 2, 3)
        col_id = current_ids(ds.raw, ds.formulas)["Condizione"]
        spec = RowFilter(mode=MODE_ALL, conditions=(FilterCondition(col_id, "Condizione", TEXT_CONTAINS, ("Controllo",)),))
        self.window.row_filter.apply_filter(spec)
        self.assertTrue(self.window.sheet.isRowHidden(0))
        self.assertTrue(self.window.sheet.isRowHidden(3))

        panel = self._open_panel("Dose Ω", data=True, results=False, info=False)
        panel.start_search()
        panel.run_scan_now()
        matches = panel.model.matches()
        self.assertEqual(len(matches), 4)
        # First match: Misure row 0 is BOTH excluded and filtered!
        first = matches[0]
        self.assertTrue(first.excluded)
        self.assertTrue(first.filtered)
        status_text = panel.model.data(panel.model.index(0, 3))
        self.assertIn("Excluded", status_text)
        self.assertIn("Filtered", status_text)

        # Opening the filtered row reveals it temporarily WITHOUT changing the saved filter or dirty flag
        self.assertTrue(panel.open_match(first))
        self.assertFalse(self.window.sheet.isRowHidden(0))
        self.assertEqual(self.window.sheet.currentIndex().row(), 0)
        self.assertEqual(self.window.row_filter.get_filter(project, ds), spec)
        self.assertFalse(project.dirty)

        # Opening another filtered row re-hides row 0 and reveals row 3
        third = matches[2]  # row 3 of Misure
        self.assertTrue(panel.open_match(third))
        self.assertTrue(self.window.sheet.isRowHidden(0))
        self.assertFalse(self.window.sheet.isRowHidden(3))
        self.assertEqual(self.window.row_filter.get_filter(project, ds), spec)

        # Refreshing the active filter restores row 3 hidden again
        self.window.row_filter.refresh_active_view()
        self.assertTrue(self.window.sheet.isRowHidden(3))

    def test_stale_invalidation_row_deleted_reordered_and_no_wrong_sheet_selection(self):
        panel = self._open_panel("Dose Ω", data=True, results=False, info=False)
        panel.start_search()
        panel.run_scan_now()
        stale_match = panel.model.matches()[0]  # Misure row 0
        self.assertEqual(stale_match.sheet_title, "Misure")

        # Switch active sheet to Controlli and select cell (1, 1)
        self.window.show_sheet("data", "Controlli")
        self.window.sheet.setCurrentIndex(self.window.sheet.model().index(1, 1))
        self.assertEqual(self.window.selected, ("data", "Controlli"))

        # Delete row 0 of Misure while panel is open
        self.window.project.delete_rows("Misure", [0])
        self.window.refresh()

        # Attempting to open stale match MUST NOT change sheet or select another cell, and MUST refresh search
        self.assertFalse(panel.open_match(stale_match))
        panel.run_scan_now()
        self.assertEqual(self.window.selected, ("data", "Controlli"))
        self.assertEqual((self.window.sheet.currentIndex().row(), self.window.sheet.currentIndex().column()), (1, 1))
        self.assertTrue(panel.notice.isVisible())
        self.assertEqual(len(panel.model.matches()), 3)  # Row 0 of Misure is gone

        # Now reorder rows in Misure (reverse) while panel is open on refreshed matches
        before_reorder = panel.model.matches()[0]  # Misure row 1 ("Dose Ω intermedia")
        self.window.project.reverse_rows("Misure")
        self.window.refresh()
        self.assertFalse(panel.open_match(before_reorder))
        panel.run_scan_now()
        self.assertEqual(self.window.selected, ("data", "Controlli"))
        self.assertEqual((self.window.sheet.currentIndex().row(), self.window.sheet.currentIndex().column()), (1, 1))
        # After refresh, opening the updated match succeeds on the new row index
        refreshed = panel.model.matches()[0]
        self.assertTrue(panel.open_match(refreshed))
        self.assertEqual(self.window.selected, ("data", "Misure"))

    def test_project_tabs_isolation_and_switch_invalidation(self):
        panel = self._open_panel("Dose Ω")
        panel.start_search()
        panel.run_scan_now()
        self.assertEqual(len(panel.model.matches()), 6)
        tab1_match = panel.model.matches()[0]

        # Open a second project tab with different content
        self.window.new_project()
        self.window.project.add_tables({
            "Altro": pd.DataFrame({"X": ["Solo tab 2"]}).astype({"X": "string"}),
        })
        self.window.show_sheet("data", "Altro")
        self.assertEqual(panel.model.rowCount(), 0)
        self.assertTrue(panel.notice.isVisible())
        self.assertFalse(panel.open_match(tab1_match))
        self.assertEqual(self.window.selected, ("data", "Altro"))

        # Search in tab 2 finds nothing for "Dose Ω" and finds "Solo tab 2"
        panel.start_search()
        panel.run_scan_now()
        self.assertEqual(panel.model.rowCount(), 0)
        panel.query.setText("Solo tab 2")
        panel.start_search()
        panel.run_scan_now()
        self.assertEqual(panel.model.rowCount(), 1)

    def test_floating_notes_duplicate_names_dedup_by_uid(self):
        project = self.window.project
        note1 = InfoSheet("Nota gemella", notes="Prima Dose Ω", table="Misure", floating=True, use_constants=False)
        note2 = InfoSheet("Nota gemella", notes="Seconda Dose Ω", table="Misure", floating=True, use_constants=False)
        project.update_info_sheets({**project.info_sheets, note1.uid: note1, note2.uid: note2})
        project.dirty = False
        self.window.refresh()

        panel = self._open_panel("Dose Ω", data=False, results=False, info=True)
        panel.start_search()
        panel.run_scan_now()
        floating = [m for m in panel.model.matches() if m.floating]
        self.assertEqual(len(floating), 2)
        self.assertEqual([m.sheet_uid for m in floating], [note1.uid, note2.uid])
        for match in floating:
            self.assertTrue(panel.open_match(match))
            self.assertEqual(self.window.selected, ("info", match.sheet_uid))
            self.assertEqual(self.window.info_editor.notes.textCursor().selectedText(), "Dose Ω")

    def test_keyboard_enter_esc_no_matches_italian_dark_and_reopen_0152(self):
        # Enter in query starts search; Enter in results opens position; Esc closes panel
        panel = self._open_panel("Dose Ω")
        panel.query.setFocus()
        QTest.keyClick(panel.query, Qt.Key.Key_Return)
        panel.run_scan_now()
        self.assertEqual(panel.model.rowCount(), 6)
        panel.results_view.setFocus()
        panel.results_view.selectRow(3)  # Controlli row 0
        QTest.keyClick(panel.results_view, Qt.Key.Key_Return)
        self.assertEqual(self.window.selected, ("data", "Controlli"))

        # No matches & Italian & Dark theme & 1024x768 fit
        set_language("it")
        theme.apply(self.app, dark=True)
        panel.retranslate()
        self.assertEqual(panel.windowTitle(), "Trova nel progetto")
        self.assertLessEqual(panel.width(), 1024)
        self.assertLessEqual(panel.height(), 768)
        panel.query.setText("testo_inesistente_xyz")
        panel.start_search()
        panel.run_scan_now()
        self.assertEqual(panel.model.rowCount(), 0)
        self.assertIn("Nessuna corrispondenza", panel.summary.text())
        self.assertFalse(panel.open_button.isEnabled())

        # Esc closes panel
        QTest.keyClick(panel, Qt.Key.Key_Escape)
        self.assertFalse(panel.isVisible())

        # Save & reopen .alab (and also verify opening a 0.152-format .alab)
        saved = Path(self.tmp.name) / "ricerca.alab"
        self.window.project.save(saved)
        reopened = Project()
        reopened.load(saved)
        self.assertEqual(list(reopened.tables), ["Misure", "Controlli"])
        self.assertEqual(len(reopened.info_sheets), 1)

        legacy_path = Path(self.tmp.name) / "legacy_0152.alab"
        legacy_doc = {
            "version": 2,
            "tables": [{
                "title": "Misure",
                "columns": ["Condizione", "Misura", "Descrizione"],
                "kinds": ["text", "numeric", "text"],
                "rows": MISURE_ROWS,
                "formulas": [],
                "analyses": [],
                "excluded": [],
                "table_format": "multivariable",
                "graph_styles": {},
            }],
            "layouts": [],
        }
        legacy_path.write_text(json.dumps(legacy_doc), encoding="utf-8")
        self.window.open_path(legacy_path)
        self._wait()
        panel2 = self._open_panel("Dose Ω")
        panel2.start_search()
        panel2.run_scan_now()
        self.assertEqual(panel2.model.rowCount(), 3)

    def test_recalculation_rename_cancel_and_empty_scope_handling(self):
        from analisi.workbench import analyse

        project = self.window.project
        pareto_opts = {"Category": "Condizione"}
        pareto_run = Run("Pareto plot", "Misure", pareto_opts)
        pareto_res = analyse("Pareto plot", project.tables["Misure"].frame(), pareto_opts)
        project.add_result(pareto_run, pareto_res)
        project.dirty = False
        self.window.refresh()

        # Recalculating result (new result object, even with dirty=False) invalidates result match
        panel = self._open_panel("Dose Ω", data=False, results=True, info=False)
        panel.start_search()
        panel.run_scan_now()
        old_res_match = panel.model.matches()[0]
        self.window.show_sheet("data", "Controlli")
        self.window.sheet.setCurrentIndex(self.window.sheet.model().index(1, 1))
        pareto_run.result = analyse("Pareto plot", project.tables["Misure"].frame(), pareto_opts)
        self.assertFalse(panel.open_match(old_res_match))
        panel.run_scan_now()
        self.assertEqual(self.window.selected, ("data", "Controlli"))
        self.assertEqual((self.window.sheet.currentIndex().row(), self.window.sheet.currentIndex().column()), (1, 1))

        # Renaming a sheet invalidates data matches without selecting another sheet
        panel = self._open_panel("Dose Ω", data=True, results=False, info=False)
        panel.start_search()
        panel.run_scan_now()
        old_data_match = panel.model.matches()[0]
        project.rename_sheet(("data", "Misure"), "MisureRinominate")
        self.window.refresh()
        self.assertFalse(panel.open_match(old_data_match))
        panel.run_scan_now()
        self.assertEqual(self.window.selected, ("data", "Controlli"))
        self.assertEqual(panel.model.matches()[0].sheet_title, "MisureRinominate")

        # Empty scope shows notice
        panel = self._open_panel("Dose Ω", data=False, results=False, info=False)
        panel.start_search()
        self.assertTrue(panel.notice.isVisible())
        self.assertEqual(panel.model.rowCount(), 0)

        # Cancel notice when a scan is stopped mid-way
        panel = self._open_panel("Dose Ω", data=True, results=False, info=False)
        with patch("trama_qt.project_search.SLICE_SECONDS", -1.0):
            panel.start_search()
            if panel.scan is not None:
                panel.cancel_search()
                self.assertIn("incomplete", panel.notice.text().lower())

        # F1 opens ShortcutsDialog listing Find in Project with Ctrl+Alt+F
        from trama_qt.shortcuts_dialog import ShortcutsDialog

        seen_shortcuts = []

        def inspect_shortcuts(dialog):
            for i in range(dialog.tree.topLevelItemCount()):
                group = dialog.tree.topLevelItem(i)
                for j in range(group.childCount()):
                    child = group.child(j)
                    seen_shortcuts.append((child.text(0), child.text(1)))
            return 0

        QApplication.setActiveWindow(panel)
        panel.query.setFocus()
        self.app.processEvents()
        with patch.object(ShortcutsDialog, "exec", inspect_shortcuts):
            QTest.keyClick(panel.query, Qt.Key.Key_F1)
        self.assertTrue(
            any("Find in Project" in label and "Ctrl+Alt+F" in keys for label, keys in seen_shortcuts),
            seen_shortcuts,
        )


if __name__ == "__main__":
    unittest.main()
