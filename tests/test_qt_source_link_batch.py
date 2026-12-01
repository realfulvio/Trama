"""Offscreen Qt UI tests for File → File links… and synchronized batch update."""
from dataclasses import replace
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest import mock

from openpyxl import Workbook, load_workbook
import pandas as pd

try:
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
except ImportError:
    QApplication = None

TESTS = Path(__file__).resolve().parent
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from test_source_link_batch import _make_joined_project, _sha256_and_mtime, _write_aggiornato_sources


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-batch-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class BatchSourceLinkWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        from analisi.i18n import active_language, set_language
        from trama_qt.window import MainWindow
        previous = active_language()
        set_language("en")
        self.addCleanup(set_language, previous)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.window = MainWindow()
        self.window.project.dirty = False
        self.window._ask = lambda *args, error=None, **kwargs: self.fail(f"unexpected analysis prompt: {error}")
        self.errors = []
        self.window.error = lambda error: self.errors.append(str(error))
        self.messages = []
        orig_status = self.window.status
        self.window.status = lambda text, *args, **kwargs: (self.messages.append(text), orig_status(text, *args, **kwargs))[1]
        self.window.show()
        self.addCleanup(self._close)
        self.app.processEvents()

    def _close(self):
        for session in self.window.sessions:
            session.project.dirty = False
        self.window.close()
        self.window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def _install_project(self, project):
        self.window.sessions.active.project = project
        self.window.sessions.active.view = {}
        self.window.open_sheet(("data", next(iter(project.tables))))
        self.app.processEvents()

    def wait_job(self, timeout=60):
        end = time.monotonic() + timeout
        while self.window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.01)
        self.app.processEvents()
        self.assertIsNone(self.window.job, "background worker did not finish")

    def wait_until(self, predicate, timeout=30):
        end = time.monotonic() + timeout
        while not predicate() and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.01)
        self.app.processEvents()
        self.assertTrue(predicate(), "condition timed out")

    def drive(self, cls, configure):
        raised = []

        def run(dialog):
            try:
                dialog.show()
                self.app.processEvents()
                ok = configure(dialog)
                if dialog.result() == 0 and dialog.isVisible():
                    if ok:
                        dialog.accept()
                    else:
                        dialog.reject()
                return dialog.result()
            except BaseException as error:
                raised.append(error)
                dialog.reject()
                raise

        patch = mock.patch.object(cls, "exec", run)

        class _Guard:
            def __enter__(self):
                return patch.__enter__()

            def __exit__(self, *args):
                try:
                    return patch.__exit__(*args)
                finally:
                    if raised and args[0] is None:
                        raise raised[0]

        return _Guard()

    def test_open_from_any_sheet_and_go_to_sheet(self):
        project, csv_path, wb_path, _, _, _, _ = _make_joined_project(self.folder)
        self._install_project(project)
        self.assertTrue(self.window.actions["source_links"].isEnabled())

        # Result sheet and unlinked data sheet keep File links… enabled while Update from file… disables.
        self.window.open_sheet(("result", 1))
        self.app.processEvents()
        self.assertFalse(self.window.actions["refresh_source"].isEnabled())
        self.assertTrue(self.window.actions["source_links"].isEnabled())

        self.window.open_sheet(("data", "Appunti"))
        self.app.processEvents()
        self.assertFalse(self.window.actions["refresh_source"].isEnabled())
        self.assertTrue(self.window.actions["source_links"].isEnabled())

        from trama_qt.source_link_batch import FileLinksDialog

        def pick_taratura(dialog):
            self.assertEqual(dialog.titles, ["Misure", "Taratura", "Controlli"])
            dialog.table.selectRow(1)
            dialog.table.setCurrentCell(1, 0)
            self.app.processEvents()
            dialog.go_button.click()
            return True

        with self.drive(FileLinksDialog, pick_taratura):
            self.window.actions["source_links"].trigger()
        self.assertEqual(self.window._active_table(), "Taratura")
        self.assertEqual(self.errors, [])

    def test_main_case_e2e_check_conflict_preservation_undo_redo_and_save_reopen(self):
        from analisi import source_link as engine
        from analisi.source_link import FILE, PROJECT
        from analisi.worksheet_join import JOINED
        from trama_qt.source_link import UpdatePreviewDialog
        from trama_qt.source_link_batch import BatchUpdatePreviewDialog, FileLinksDialog

        project, csv_path, wb_path, join_run, fit_run, chained_run, unrelated = _make_joined_project(self.folder)
        self._install_project(project)
        _write_aggiornato_sources(csv_path, wb_path)
        csv_stamp = _sha256_and_mtime(csv_path)
        wb_stamp = _sha256_and_mtime(wb_path)

        reads_check = []
        orig_read = engine.read_file

        def spy_read(path, *args, **kwargs):
            reads_check.append(Path(path).name)
            return orig_read(path, *args, **kwargs)

        def drive_links(dialog):
            dialog.check_button.click()
            self.wait_until(lambda: dialog._check_future is None)
            self.assertEqual(len(reads_check), 2)
            self.assertIn("1 conflicts", dialog.table.item(0, 5).text())
            self.assertIn("1 conflicts", dialog.table.item(1, 5).text())
            dialog.update_button.click()
            return True

        def drive_batch(batch):
            self.assertFalse(batch.apply_button.isEnabled())
            self.assertEqual(batch.blocked.objectName(), "infoBanner")

            with self.drive(UpdatePreviewDialog, lambda dlg: (dlg.conflicts.all_project.click(), True)[1]):
                batch.table.selectRow(0)
                batch.table.setCurrentCell(0, 0)
                batch.details_button.click()
            self.assertEqual(batch.table.item(0, 3).text(), "Ready")
            self.assertFalse(batch.apply_button.isEnabled())

            # Reopen Details to verify preserved choice, change and Cancel to verify discard.
            def inspect_and_cancel(dlg):
                self.assertEqual(list(dlg.decisions().values()), [PROJECT])
                dlg.conflicts.all_file.click()
                return False

            with self.drive(UpdatePreviewDialog, inspect_and_cancel):
                batch.details_button.click()
            self.assertEqual(list(batch.entries[0].decisions.values()), [PROJECT])

            with self.drive(UpdatePreviewDialog, lambda dlg: (dlg.conflicts.all_file.click(), True)[1]):
                batch.table.selectRow(1)
                batch.table.setCurrentCell(1, 0)
                batch.details_button.click()
            self.assertTrue(batch.apply_button.isEnabled())
            return True

        import trama_qt.project as qt_project
        unrelated_result_before = unrelated.result
        computed_runs = []
        orig_compute = qt_project.compute

        def spy_compute(run, *args, **kwargs):
            computed_runs.append(run.uid)
            return orig_compute(run, *args, **kwargs)

        with mock.patch.object(engine, "read_file", side_effect=spy_read):
            with mock.patch.object(qt_project, "compute", side_effect=spy_compute):
                with self.drive(FileLinksDialog, drive_links):
                    with self.drive(BatchUpdatePreviewDialog, drive_batch):
                        self.window.actions["source_links"].trigger()
                        self.wait_job()
                self.wait_job()

        self.assertEqual(len(reads_check), 4)
        self.assertEqual(self.errors, [])
        self.assertEqual(sorted(computed_runs), sorted([join_run.uid, fit_run.uid, chained_run.uid]))
        self.assertEqual(len(computed_runs), 3)
        self.assertNotIn(unrelated.uid, computed_runs)
        self.assertEqual(_sha256_and_mtime(csv_path), csv_stamp)
        self.assertEqual(_sha256_and_mtime(wb_path), wb_stamp)

        joined_df = join_run.result.tables[JOINED]
        self.assertEqual(list(joined_df["ID"]), ["C", "B", "A", "E"])
        self.assertEqual([int(x) for x in joined_df["Fattore"]], [5, 7, 2, 6])
        slope = float(fit_run.result.tables["Regression"].loc["Slope"].iloc[0])
        intercept = float(fit_run.result.tables["Regression"].loc["Intercept"].iloc[0])
        self.assertAlmostEqual(slope, float(Fraction(68, 35)), places=12)
        self.assertAlmostEqual(intercept, float(Fraction(58, 35)), places=12)
        self.assertEqual(len(project.history.changes), 1)
        self.assertIs(unrelated.result, unrelated_result_before)
        self.assertAlmostEqual(float(unrelated.result.tables["Regression"].loc["Slope"].iloc[0]), 10.0, places=12)

        out = self.folder / "aggiornato.alab"
        project.save(out)
        reopened = type(project)()
        reopened.load(out)
        self.assertEqual(list(reopened.tables["Misure"].raw["ID"]), ["C", "B", "A", "E"])

        # Single Undo from a result sheet restores all 3 sheets + analyses in one step.
        self.window.open_sheet(("result", project.runs.index(fit_run)))
        self.app.processEvents()
        self.window.undo()
        self.wait_job()
        self.assertEqual(list(project.tables["Misure"].raw["ID"]), ["A", "B", "C", "D"])
        self.assertEqual(list(project.tables["Controlli"].raw["ID"]), ["Q1", "Q2", "Q3"])
        self.assertAlmostEqual(float(fit_run.result.tables["Regression"].loc["Slope"].iloc[0]), 1.9, places=12)

        # Single Redo restores all 3 cleanly.
        self.window.undo(redo=True)
        self.wait_job()
        self.assertAlmostEqual(float(fit_run.result.tables["Regression"].loc["Slope"].iloc[0]),
                               float(Fraction(68, 35)), places=12)

        # Idempotent re-apply against unchanged sources leaves history & dirty clean.
        project.dirty = False
        with self.drive(FileLinksDialog, lambda d: (d.update_button.click(), True)[1]):
            with self.drive(BatchUpdatePreviewDialog, lambda b: b.apply_button.isEnabled()):
                self.window.actions["source_links"].trigger()
                self.wait_job()
            self.wait_job()
        self.assertFalse(project.dirty)
        self.assertEqual(len(project.history.changes), 1)

    def test_duplicate_key_withdraw_subset_and_renamed_excel_sheet(self):
        from trama_qt.source_link import UpdatePreviewDialog
        from trama_qt.source_link_batch import BatchUpdatePreviewDialog, FileLinksDialog

        project, csv_path, wb_path, _, _, _, _ = _make_joined_project(self.folder)
        self._install_project(project)
        _write_aggiornato_sources(csv_path, wb_path)

        csv_path.write_text("ID,Dose,Segnale\nC,3,8\nB,2,9\nA,1,3\nQ3,5,11\nQ3,6,12\n", encoding="utf-8")
        wb = load_workbook(wb_path)
        wb["Controlli"].title = "Controlli nuovi"
        wb.save(wb_path)

        def drive_batch(batch):
            self.assertFalse(batch.apply_button.isEnabled())
            self.assertEqual(batch.blocked.objectName(), "errorBanner")
            self.assertIn("Missing sheet: Controlli", batch.table.item(2, 3).text())

            batch.table.item(0, 0).setCheckState(Qt.CheckState.Unchecked)
            self.app.processEvents()
            self.assertEqual(batch.table.item(0, 3).text(), "Withdrawn")

            batch.table.selectRow(2)
            batch.table.setCurrentCell(2, 0)
            call_count = 0

            def two_step_exec(dlg):
                nonlocal call_count
                call_count += 1
                dlg.show()
                self.app.processEvents()
                if call_count == 1:
                    idx = dlg.sheet_choice.findData("Controlli nuovi")
                    self.assertGreaterEqual(idx, 0)
                    dlg.sheet_choice.setCurrentIndex(idx)
                    dlg.read_sheet.click()
                    return dlg.DialogCode.Rejected
                self.assertEqual(dlg.plan.options.sheet, "Controlli nuovi")
                dlg.accept()
                return dlg.DialogCode.Accepted

            with mock.patch.object(UpdatePreviewDialog, "exec", two_step_exec):
                batch.details_button.click()
                self.wait_until(lambda: batch._reread_future is None and call_count == 2)

            with self.drive(UpdatePreviewDialog, lambda d: (d.conflicts.all_file.click(), True)[1]):
                batch.table.selectRow(1)
                batch.table.setCurrentCell(1, 0)
                batch.details_button.click()

            self.assertTrue(batch.apply_button.isEnabled())
            return True

        with self.drive(FileLinksDialog, lambda d: (d.update_button.click(), True)[1]):
            with self.drive(BatchUpdatePreviewDialog, drive_batch):
                self.window.actions["source_links"].trigger()
                self.wait_job()
            self.wait_job()

        self.assertEqual(list(project.tables["Misure"].raw["ID"]), ["A", "B", "C", "D"])
        self.assertEqual(project.tables["Controlli"].source_link.sheet, "Controlli nuovi")
        self.assertEqual(list(project.tables["Controlli"].raw["ID"]), ["Q3", "Q1", "Q2", "Q4"])

    def test_stale_file_after_preview_and_reread_and_worker_cancel(self):
        from analisi import source_link as engine
        from trama_qt.source_link import UpdatePreviewDialog
        from trama_qt.source_link_batch import BatchUpdatePreviewDialog, FileLinksDialog

        project, csv_path, wb_path, _, _, _, _ = _make_joined_project(self.folder)
        self._install_project(project)
        _write_aggiornato_sources(csv_path, wb_path)

        # Subcase A: worker cancel during Check leaves no partial check cache.
        orig_read = engine.read_file

        def slow_read(path, *args, cancel=None, **kwargs):
            out = orig_read(path, *args, cancel=cancel, **kwargs)
            time.sleep(0.05)
            return out

        with mock.patch.object(engine, "read_file", side_effect=slow_read):
            def cancel_in_check(dialog):
                dialog.check_button.click()
                self.app.processEvents()
                dialog._cancel_check()
                self.wait_until(lambda: dialog._check_future is None)
                self.assertEqual(project.source_link_checks, {})
                return False

            with self.drive(FileLinksDialog, cancel_in_check):
                self.window.actions["source_links"].trigger()

        # Subcase B: worker cancel during start_batch_plan leaves project untouched.
        with mock.patch.object(engine, "read_file", side_effect=slow_read):
            with self.drive(FileLinksDialog, lambda d: (d.update_button.click(), True)[1]):
                self.window.actions["source_links"].trigger()
                self.assertIsNotNone(self.window.job)
                self.window.cancel_calculation()
                self.wait_job()
        self.assertEqual(list(project.tables["Misure"].raw["ID"]), ["A", "B", "C", "D"])

        # Subcase C: workbook changes on disk after preview -> Apply blocks -> Re-read refreshes.
        def drive_batch(batch):
            with self.drive(UpdatePreviewDialog, lambda d: (d.conflicts.all_project.click(), True)[1]):
                batch.table.selectRow(0)
                batch.details_button.click()
            with self.drive(UpdatePreviewDialog, lambda d: (d.conflicts.all_file.click(), True)[1]):
                batch.table.selectRow(1)
                batch.details_button.click()
            self.assertTrue(batch.apply_button.isEnabled())

            wb = load_workbook(wb_path)
            wb["Controlli"].append(["Q5", 50])
            wb.save(wb_path)

            batch.accept()
            self.assertTrue(batch.isVisible())
            self.assertFalse(batch.apply_button.isEnabled())
            self.assertEqual(batch.table.item(1, 3).text(), "Expired")
            self.assertEqual(batch.table.item(2, 3).text(), "Expired")
            self.assertEqual(batch.table.item(0, 3).text(), "Ready")
            self.assertEqual(batch.blocked.objectName(), "errorBanner")

            batch.reread_button.click()
            self.wait_until(lambda: batch._reread_future is None)
            self.assertEqual(batch.table.item(0, 3).text(), "Ready")
            with self.drive(UpdatePreviewDialog, lambda d: (d.conflicts.all_file.click(), True)[1]):
                batch.table.selectRow(1)
                batch.details_button.click()
            self.assertTrue(batch.apply_button.isEnabled())
            return True

        with self.drive(FileLinksDialog, lambda d: (d.update_button.click(), True)[1]):
            with self.drive(BatchUpdatePreviewDialog, drive_batch):
                self.window.actions["source_links"].trigger()
                self.wait_job()
            self.wait_job()

        self.assertIn("Q5", list(project.tables["Controlli"].raw["ID"]))

    def test_reread_cancel_and_frozen_worksheet_withdraw(self):
        from analisi import source_link as engine
        from trama_qt.source_link import UpdatePreviewDialog
        from trama_qt.source_link_batch import BatchUpdatePreviewDialog, FileLinksDialog

        project, csv_path, wb_path, _, _, _, _ = _make_joined_project(self.folder)
        project.set_sheet_frozen(("data", "Controlli"), True)
        self._install_project(project)
        _write_aggiornato_sources(csv_path, wb_path)

        orig_read = engine.read_file

        def slow_read(path, *args, cancel=None, **kwargs):
            out = orig_read(path, *args, cancel=cancel, **kwargs)
            time.sleep(0.05)
            return out

        def drive_batch(batch):
            self.assertEqual(batch.table.item(2, 3).text(), "Sheet frozen")
            self.assertFalse(batch.apply_button.isEnabled())

            # Test Re-read cancel leaves existing preview intact.
            with mock.patch.object(engine, "read_file", side_effect=slow_read):
                batch.reread_button.click()
                self.app.processEvents()
                batch._cancel_reread()
                self.wait_until(lambda: batch._reread_future is None)
            self.assertIn("Re-read cancelled", batch.blocked.text())

            # Withdraw frozen Controlli and apply Misure + Taratura.
            batch.table.item(2, 0).setCheckState(Qt.CheckState.Unchecked)
            with self.drive(UpdatePreviewDialog, lambda d: (d.conflicts.all_project.click(), True)[1]):
                batch.table.selectRow(0)
                batch.details_button.click()
            with self.drive(UpdatePreviewDialog, lambda d: (d.conflicts.all_file.click(), True)[1]):
                batch.table.selectRow(1)
                batch.details_button.click()
            self.assertTrue(batch.apply_button.isEnabled())
            return True

        with self.drive(FileLinksDialog, lambda d: (d.update_button.click(), True)[1]):
            with self.drive(BatchUpdatePreviewDialog, drive_batch):
                self.window.actions["source_links"].trigger()
                self.wait_job()
            self.wait_job()

        self.assertEqual(list(project.tables["Misure"].raw["ID"]), ["C", "B", "A", "E"])
        self.assertEqual(list(project.tables["Controlli"].raw["ID"]), ["Q1", "Q2", "Q3"])

    def test_project_switch_during_preview_blocks_apply_and_changes_nothing(self):
        from trama_qt.source_link import UpdatePreviewDialog
        from trama_qt.source_link_batch import BatchUpdatePreviewDialog, FileLinksDialog

        project, csv_path, wb_path, _, _, _, _ = _make_joined_project(self.folder)
        self._install_project(project)
        _write_aggiornato_sources(csv_path, wb_path)

        other_session = self.window.sessions.add(type(project)())

        def drive_links(dialog):
            dialog.table.item(1, 0).setCheckState(Qt.CheckState.Unchecked)
            dialog.table.item(2, 0).setCheckState(Qt.CheckState.Unchecked)
            dialog.update_button.click()
            return True

        def drive_batch(batch):
            with self.drive(UpdatePreviewDialog, lambda d: (d.conflicts.all_project.click(), True)[1]):
                batch.table.selectRow(0)
                batch.details_button.click()
            self.window.sessions.active = other_session
            batch.accept()
            self.assertFalse(batch.apply_button.isEnabled())
            self.assertEqual(batch.blocked.objectName(), "errorBanner")
            return False

        with self.drive(FileLinksDialog, drive_links):
            with self.drive(BatchUpdatePreviewDialog, drive_batch):
                self.window.actions["source_links"].trigger()
                self.wait_job()

        self.assertEqual(list(project.tables["Misure"].raw["ID"]), ["A", "B", "C", "D"])

    def test_offline_missing_files_uncached_formula_locate_and_relative_checkbox(self):
        from trama_qt.source_link import UpdatePreviewDialog
        from trama_qt.source_link_batch import BatchUpdatePreviewDialog, FileLinksDialog

        project, csv_path, wb_path, _, _, _, _ = _make_joined_project(self.folder)
        self._install_project(project)
        _write_aggiornato_sources(csv_path, wb_path)

        # Put Misure CSV next to project so it triggers found_elsewhere, and put uncached formula in moved workbook.
        rel_csv = self.folder / "rel_misure.csv"
        rel_csv.write_text(csv_path.read_text(encoding="utf-8"), encoding="utf-8")
        link_m = project.tables["Misure"].source_link
        project.tables["Misure"].source_link = replace(
            link_m, path=str(self.folder / "non_esiste" / "rel_misure.csv"), relative="rel_misure.csv"
        )

        wb = load_workbook(wb_path)
        wb["Controlli"]["B2"] = "=6*6"
        sub = self.folder / "spostati"
        sub.mkdir()
        moved_wb = sub / "visite.xlsx"
        wb.save(moved_wb)
        wb_path.unlink()

        def drive_links(dialog):
            self.assertIn("not found", dialog.table.item(1, 5).text())
            self.assertIn("next to project", dialog.table.item(0, 5).text())
            dialog.check_button.click()
            self.wait_until(lambda: dialog._check_future is None)
            self.assertEqual(dialog.table.item(1, 5).text(), "Missing file")
            self.assertEqual(dialog.table.item(2, 5).text(), "Missing file")
            dialog.update_button.click()
            return True

        def drive_batch(batch):
            self.assertEqual(batch.table.item(1, 3).text(), "Missing file")
            batch.table.selectRow(1)
            with mock.patch("trama_qt.source_link_batch.choose_file", return_value=moved_wb):
                batch.locate_button.click()
            self.wait_until(lambda: batch._reread_future is None)
            batch.table.selectRow(2)
            with mock.patch("trama_qt.source_link_batch.choose_file", return_value=moved_wb):
                batch.locate_button.click()
            self.wait_until(lambda: batch._reread_future is None)
            self.assertEqual(batch.table.item(2, 3).text(), "Blocked")
            self.assertEqual(batch.blocked.objectName(), "errorBanner")

            batch.table.item(2, 0).setCheckState(Qt.CheckState.Unchecked)
            with self.drive(UpdatePreviewDialog, lambda d: (d.conflicts.all_project.click(), True)[1]):
                batch.table.selectRow(0)
                batch.details_button.click()
            with self.drive(UpdatePreviewDialog, lambda d: (d.conflicts.all_file.click(), True)[1]):
                batch.table.selectRow(1)
                batch.details_button.click()
            self.assertFalse(batch.apply_button.isEnabled())
            batch.confirm_relative.setChecked(True)
            self.assertTrue(batch.apply_button.isEnabled())
            return True

        with self.drive(FileLinksDialog, drive_links):
            with self.drive(BatchUpdatePreviewDialog, drive_batch):
                self.window.actions["source_links"].trigger()
                self.wait_job()
            self.wait_job()

        self.assertEqual(list(project.tables["Misure"].raw["ID"]), ["C", "B", "A", "E"])
        self.assertEqual(list(project.tables["Taratura"].raw["ID"]), ["A", "B", "C", "E"])
        self.assertEqual(list(project.tables["Controlli"].raw["ID"]), ["Q1", "Q2", "Q3"])

    def test_italian_localization_keyboard_and_large_conflict_panel_virtualization(self):
        from analisi import source_link as engine
        from analisi.i18n import set_language
        from analisi.text_import import ImportOptions, TextImport
        from trama_qt.source_link import ConflictPanel
        from trama_qt.source_link_batch import FileLinksDialog

        set_language("it")
        project, _, _, _, _, _, _ = _make_joined_project(self.folder)
        self._install_project(project)

        dialog = FileLinksDialog(self.window, project, active_title="Misure")
        dialog.show()
        self.app.processEvents()
        self.assertEqual(dialog.windowTitle(), "Collegamenti ai file")
        self.assertEqual(dialog.go_button.text(), "&Vai al foglio")
        self.assertEqual(dialog.check_button.text(), "&Verifica")
        self.assertEqual(dialog.update_button.text(), "&Aggiorna…")
        self.assertEqual(dialog.close_button.text(), "Chiudi")
        self.assertTrue(dialog.update_button.isDefault())
        self.assertFalse(dialog.go_button.autoDefault())
        self.assertFalse(dialog.check_button.autoDefault())
        self.assertFalse(dialog.close_button.autoDefault())
        QTest.keyClick(dialog, Qt.Key.Key_Escape)
        self.app.processEvents()
        dialog.deleteLater()

        # Virtualized ConflictPanel handles 12,000 conflicts quickly without eagerly building QTableWidgetItems.
        n = 12000
        ids = [f"K{i:05d}" for i in range(n)]
        init_csv = "\n".join(f"{ids[i]},{i}" for i in range(n))
        text_init = f"ID,v\n{init_csv}\n"
        parsed = TextImport.parse(text_init, ".csv", "Comma")
        opt = ImportOptions()
        raw_big = parsed.table(opt)

        big_csv = self.folder / "big_conflicts.csv"
        big_csv.write_text("ID,v\n" + "\n".join(f"{ids[i]},{i + 1}" for i in range(n)) + "\n", encoding="utf-8")
        big_link = engine.new_link(
            engine.LinkSpec(
                big_csv, len(text_init.encode()), sha256(text_init.encode()).hexdigest(), ",", opt,
                engine.column_sources(parsed, opt, parsed.plan(opt).columns), "ID",
            ),
            raw_big,
        )
        raw_local = raw_big.copy()
        raw_local.attrs = dict(raw_big.attrs)
        raw_local["v"] = pd.Series([i + 100000 for i in range(n)], dtype="Int64")
        plan = engine.plan_update(big_link, raw_local, frozenset(), big_csv)
        self.assertEqual(plan.conflicts, n)

        t0 = time.perf_counter()
        panel = ConflictPanel(None, plan)
        panel.show()
        self.app.processEvents()
        elapsed = time.perf_counter() - t0
        self.assertLess(elapsed, 2.0)
        self.assertEqual(panel.table.rowCount(), n)
        self.assertIn("K11999", panel.table.item(n - 1, 0).text())
        panel.deleteLater()


if __name__ == "__main__":
    unittest.main()
