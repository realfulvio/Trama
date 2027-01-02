"""Classica Qt offscreen tests for distinct-values row filtering, UI interactions, and lifecycle."""
from pathlib import Path
import tempfile
import unittest
from unittest import mock

try:
    from PySide6.QtCore import QEvent, Qt, QTimer
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QFileDialog, QMenu, QWidget
except ImportError:  # PySide6 missing in headless environment
    QApplication = None

import numpy as np
import pandas as pd

from analisi.i18n import active_language, set_language
from analisi.row_filter import (
    CONDITIONS,
    KEY_EMPTY,
    KEY_TEXT,
    MODE_ALL,
    MODE_ANY,
    NUM_GE,
    VALUE_IN,
    FilterCondition,
    FilterValueKey,
    RowFilter,
    validate_condition,
)
from analisi.worksheet_column_identity import current_ids
from trama_qt import theme
from trama_qt.filter_values import (
    COL_VALUE,
    COUNT_ROLE,
    DistinctValuesDialog,
    DistinctValuesModel,
    RAW_VALUE_ROLE,
)
from trama_qt.row_filter import FilterRowsDialog


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-filter-values-tests", "-platform", "offscreen"])
    theme.load_fonts()
    theme.apply(app)
    return app


def _campioni_frame():
    return pd.DataFrame({
        "ID": [f"P{i:02d}" for i in range(1, 17)],
        "Centro": [
            "Nord", "Sud", "NORD", "Est", "Sud",
            "Caffè", "Caffe\u0300", "Caffe", None, "Nord",
            "B $", "Sud", "Ovest", "Nörd", "B $", None,
        ],
        "Dose": [1.0, 2.0, 3.0, 1.0, 3.0, 2.0, 4.0, 5.0, 4.0, 5.0, 4.0, 5.0, 2.0, 4.0, 3.0, 2.0],
        "Segnale": [
            1.2345678901234567, 1.24, 2.5, 2.5, 5.0,
            6.0, np.nan, 2.0, 4.0, 10.0,
            11.0, 12.0, 13.0, 14.0, 15.0, 16.0,
        ],
    })


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class QtDistinctValuesFilterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        from trama_qt.window import MainWindow

        self.addCleanup(set_language, active_language())
        self.addCleanup(theme.set_mode, theme.STATE["mode"])
        set_language("it")
        theme.set_mode("light")
        self.window = MainWindow()
        self.window.resize(1024, 768)
        self.window.show()
        self.addCleanup(self._cleanup)
        self.window.project.add_tables({"Campioni": _campioni_frame()})
        self.window.project.tables["Campioni"].set_number_format(["Segnale"], {"mode": "fixed", "digits": 1})
        self.window.project.dirty = False
        self.window.show_sheet("data", "Campioni")
        self.settle()

    def _cleanup(self):
        for session in self.window.sessions:
            session.project.dirty = False
        self.window.close()
        self.window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def settle(self):
        for _ in range(4):
            self.app.processEvents()

    def visible_ids(self) -> list[str]:
        view = self.window.sheet
        model = view.model()
        return [
            str(model.frame.iat[row, 0])
            for row in range(len(model.frame))
            if not view.isRowHidden(row)
        ]

    def test_dialog_exposes_distinct_values_criterion_in_italian_and_english(self):
        ds = self.window.project.tables["Campioni"]
        model = self.window.sheet.model()
        for lang, expected_label in (("it", "Uno dei valori…"), ("en", "One of the values…")):
            set_language(lang)
            dialog = FilterRowsDialog(self.window, "Campioni", ds, model, initial_column=1)
            try:
                labels = [dialog._rows[0].op_combo.itemText(i) for i in range(dialog._rows[0].op_combo.count())]
                self.assertIn(expected_label, labels)
            finally:
                dialog.deleteLater()

    def test_filter_operator_text_fits_with_one_or_two_inputs(self):
        from PySide6.QtWidgets import QStyle, QStyleOptionComboBox

        ds = self.window.project.tables["Campioni"]
        for lang in ("it", "en"):
            set_language(lang)
            dialog = FilterRowsDialog(self.window, "Campioni", ds, self.window.sheet.model(), initial_column=2)
            try:
                dialog.show()
                self.settle()
                combo = dialog._rows[0].op_combo
                for pos in range(combo.count()):
                    combo.setCurrentIndex(pos)
                    self.settle()
                    with self.subTest(lang=lang, label=combo.currentText()):
                        opt = QStyleOptionComboBox()
                        combo.initStyleOption(opt)
                        area = combo.style().subControlRect(
                            QStyle.ComplexControl.CC_ComboBox, opt, QStyle.SubControl.SC_ComboBoxEditField, combo)
                        self.assertGreaterEqual(area.width(), combo.fontMetrics().horizontalAdvance(combo.currentText()))
                        self.assertLessEqual(dialog.width(), 1024)
            finally:
                dialog.reject()
                dialog.deleteLater()

    def test_engine_supports_value_in_condition(self):
        ds = self.window.project.tables["Campioni"]
        ids = current_ids(ds.raw, ds.formulas)
        self.assertIn(VALUE_IN, CONDITIONS)
        cond = FilterCondition(ids["Centro"], "Centro", VALUE_IN, (("text", "nord"),))
        validated = validate_condition(cond)
        self.assertEqual(validated.condition, VALUE_IN)

    def test_full_campioni_workflow_it_en_search_cancel_combine_and_precision_copy(self):
        w = self.window
        # Add an analysis to ensure filter operations never trigger recalculations
        ds = w.project.tables["Campioni"]
        candidate = w.project.candidate("Campioni", "Descriptive statistics", {"Variables": ["Dose"]})
        w.calculate_candidate(candidate, ds.frame().copy(), None)
        while w.job is not None:
            self.app.processEvents()
        w.show_sheet("data", "Campioni")
        w.project.dirty = False
        self.settle()

        for lang in ("it", "en"):
            with self.subTest(lang=lang):
                set_language(lang)
                w.show_sheet("data", "Campioni")
                self.settle()
                empty_label = "(Vuote)" if lang == "it" else "(Empty)"

                with mock.patch("trama_qt.project.analyse", side_effect=AssertionError("no recalculation")):
                    # Step 1: Centro -> full frequencies, search caff, choose accented Caffè only
                    observed_freq = []
                    observed_caff = []

                    def flow_step1():
                        dlg = self.app.activeModalWidget()
                        self.assertIsInstance(dlg, FilterRowsDialog)
                        r0 = dlg._rows[0]
                        r0.column_combo.setCurrentIndex(1)
                        r0.op_combo.setCurrentIndex(r0.op_combo.findData(VALUE_IN))
                        self.assertFalse(dlg.ok_button.isEnabled())

                        def interact_picker1():
                            picker = self.app.activeModalWidget()
                            self.assertIsInstance(picker, DistinctValuesDialog)
                            m = picker.model
                            # No per-row QWidget children in viewport
                            self.assertEqual(picker.values_view.viewport().findChildren(QWidget), [])
                            for row in range(m.rowCount()):
                                idx0 = m.index(row, COL_VALUE)
                                observed_freq.append([m.data(idx0, RAW_VALUE_ROLE), m.data(idx0, COUNT_ROLE)])
                            picker.search_edit.setText("caff")
                            self.settle()
                            for row in range(m.rowCount()):
                                observed_caff.append(m.data(m.index(row, COL_VALUE), Qt.ItemDataRole.DisplayRole))
                            # Search with NFD decomposed form -> only accented Caffè remains
                            picker.search_edit.setText("caffe\u0300")
                            self.settle()
                            self.assertEqual(m.rowCount(), 1)
                            picker.select_visible_btn.click()
                            self.settle()
                            picker.ok_button.click()

                        QTimer.singleShot(0, interact_picker1)
                        r0.values_btn.click()
                        self.settle()
                        self.assertTrue(dlg.ok_button.isEnabled())
                        self.assertIn("(1)", r0.values_btn.text())
                        dlg.ok_button.click()

                    QTimer.singleShot(0, flow_step1)
                    w.actions["filter_rows"].trigger()
                    self.settle()

                    self.assertEqual(
                        observed_freq,
                        [["Nord", 3], ["Sud", 3], ["Est", 1], ["Caffè", 2], ["Caffe", 1], [None, 2], ["B $", 2], ["Ovest", 1], ["Nörd", 1]],
                    )
                    self.assertEqual(observed_caff, ["Caffè", "Caffe"])
                    self.assertEqual(self.visible_ids(), ["P06", "P07"])
                    self.assertFalse(w.project.dirty)

                    # Step 2: Successive searches for Nord, B $, empty -> hidden-selection banner appears
                    def flow_step2():
                        dlg = self.app.activeModalWidget()
                        self.assertIsInstance(dlg, FilterRowsDialog)
                        r0 = dlg._rows[0]

                        def interact_picker2():
                            picker = self.app.activeModalWidget()
                            self.assertIsInstance(picker, DistinctValuesDialog)
                            picker.deselect_visible_btn.click()
                            self.settle()
                            self.assertFalse(picker.ok_button.isEnabled())
                            self.assertTrue(picker.error_banner.isVisible())

                            picker.search_edit.setText("nord")
                            self.settle()
                            picker.select_visible_btn.click()
                            self.settle()

                            picker.search_edit.setText("b $")
                            self.settle()
                            self.assertTrue(picker.hidden_selected_banner.isVisible())
                            self.assertEqual(picker.model.hidden_selected_count, 1)
                            picker.select_visible_btn.click()
                            self.settle()

                            picker.search_edit.setText(empty_label)
                            self.settle()
                            self.assertEqual(picker.model.hidden_selected_count, 2)
                            picker.select_visible_btn.click()
                            self.settle()

                            # Clearing search preserves all 3 choices
                            picker.search_edit.setText("")
                            self.settle()
                            self.assertEqual(picker.model.total_selected_count, 3)
                            self.assertFalse(picker.hidden_selected_banner.isVisible())
                            picker.ok_button.click()

                        QTimer.singleShot(0, interact_picker2)
                        r0.values_btn.click()
                        self.settle()
                        self.assertIn("(3)", r0.values_btn.text())
                        dlg.ok_button.click()

                    QTimer.singleShot(0, flow_step2)
                    w.actions["filter_rows"].trigger()
                    self.settle()
                    self.assertEqual(self.visible_ids(), ["P01", "P03", "P09", "P10", "P11", "P15", "P16"])

                    # Reopen, deselect in draft inside picker, press Esc -> draft discarded; Esc on main dialog -> active unchanged
                    def flow_cancel():
                        dlg = self.app.activeModalWidget()
                        try:
                            self.assertIsInstance(dlg, FilterRowsDialog)
                            r0 = dlg._rows[0]

                            def cancel_picker():
                                picker = self.app.activeModalWidget()
                                try:
                                    self.assertIsInstance(picker, DistinctValuesDialog)
                                    picker.deselect_visible_btn.click()
                                    self.settle()
                                    self.assertEqual(picker.model.total_selected_count, 0)
                                    QTest.keyClick(picker, Qt.Key.Key_Escape)
                                except BaseException:
                                    if picker is not None:
                                        picker.reject()
                                    raise

                            QTimer.singleShot(0, cancel_picker)
                            r0.values_btn.click()
                            self.settle()
                            # Focus returned to originating row button and selection intact (3)
                            self.assertIn("(3)", r0.values_btn.text())
                            self.assertIs(dlg.focusWidget(), r0.values_btn)
                            QTest.keyClick(dlg, Qt.Key.Key_Escape)
                        except BaseException:
                            if dlg is not None:
                                dlg.reject()
                            raise

                    QTimer.singleShot(0, flow_cancel)
                    w.actions["filter_rows"].trigger()
                    self.settle()
                    self.assertEqual(self.visible_ids(), ["P01", "P03", "P09", "P10", "P11", "P15", "P16"])

                    # Add Dose >= 4 with AND, then switch to OR
                    def flow_and():
                        dlg = self.app.activeModalWidget()
                        self.assertIsInstance(dlg, FilterRowsDialog)
                        r1 = dlg.add_condition_row()
                        r1.column_combo.setCurrentIndex(2)  # Dose
                        r1.op_combo.setCurrentIndex(r1.op_combo.findData(NUM_GE))
                        r1.val1_edit.setText("4")
                        self.settle()
                        dlg.ok_button.click()

                    QTimer.singleShot(0, flow_and)
                    w.actions["filter_rows"].trigger()
                    self.settle()
                    self.assertEqual(self.visible_ids(), ["P09", "P10", "P11"])

                    def flow_or():
                        dlg = self.app.activeModalWidget()
                        self.assertIsInstance(dlg, FilterRowsDialog)
                        dlg.mode_any_radio.setChecked(True)
                        self.settle()
                        dlg.ok_button.click()

                    QTimer.singleShot(0, flow_or)
                    w.actions["filter_rows"].trigger()
                    self.settle()
                    self.assertEqual(
                        self.visible_ids(),
                        ["P01", "P03", "P07", "P08", "P09", "P10", "P11", "P12", "P14", "P15", "P16"],
                    )

                    # Step 3: Segnale formatted 1.2 -> disambiguated full values, choose first -> only P01, Copy full precision
                    w.row_filter.clear_filter()
                    self.settle()

                    def flow_segnale():
                        dlg = self.app.activeModalWidget()
                        self.assertIsInstance(dlg, FilterRowsDialog)
                        r0 = dlg._rows[0]
                        r0.column_combo.setCurrentIndex(3)  # Segnale
                        r0.op_combo.setCurrentIndex(r0.op_combo.findData(VALUE_IN))

                        def pick_first_segnale():
                            picker = self.app.activeModalWidget()
                            self.assertIsInstance(picker, DistinctValuesDialog)
                            m = picker.model
                            lbl0 = m.data(m.index(0, COL_VALUE), Qt.ItemDataRole.DisplayRole)
                            lbl1 = m.data(m.index(1, COL_VALUE), Qt.ItemDataRole.DisplayRole)
                            self.assertNotEqual(lbl0, lbl1)
                            self.assertIn("2345678901234567", lbl0)
                            self.assertIn("24", lbl1)
                            # Toggle via Space on focused first row!
                            picker.values_view.setFocus()
                            picker.values_view.setCurrentIndex(m.index(0, COL_VALUE))
                            QTest.keyClick(picker.values_view, Qt.Key.Key_Space)
                            self.settle()
                            self.assertEqual(m.total_selected_count, 1)
                            picker.ok_button.click()

                        QTimer.singleShot(0, pick_first_segnale)
                        r0.values_btn.click()
                        self.settle()
                        dlg.ok_button.click()

                    QTimer.singleShot(0, flow_segnale)
                    w.filter_rows(column=3)
                    self.settle()
                    self.assertEqual(self.visible_ids(), ["P01"])

                    # Copy cell (0, 3) -> full stored precision preserved
                    w.sheet.select_block(0, 3, 0, 3)
                    self.assertTrue(w.sheet.copy())
                    copied = QGuiApplication.clipboard().text().strip().replace(",", ".")
                    self.assertEqual(copied, "1.2345678901234567")

                    # Clear filter -> all 16 rows back, project never modified
                    w.row_filter.clear_filter()
                    self.settle()
                    self.assertEqual(len(self.visible_ids()), 16)
                    self.assertFalse(w.project.dirty)

    def test_keyboard_column_change_no_matches_f1_and_disabled_buttons(self):
        w = self.window
        theme.set_mode("dark")
        self.settle()

        def exercise_controls():
            dlg = self.app.activeModalWidget()
            try:
                self.assertIsInstance(dlg, FilterRowsDialog)
                r0 = dlg._rows[0]
                r0.column_combo.setCurrentIndex(1)  # Centro
                r0.op_combo.setCurrentIndex(r0.op_combo.findData(VALUE_IN))

                def exercise_picker():
                    picker = self.app.activeModalWidget()
                    try:
                        self.assertIsInstance(picker, DistinctValuesDialog)
                        self.assertLessEqual(picker.width(), 1024)
                        self.assertLessEqual(picker.height(), 768)

                        # F1 invokes shortcuts callback
                        with mock.patch.object(w, "show_shortcuts") as help_mock:
                            picker.activateWindow()
                            picker.search_edit.setFocus()
                            self.settle()
                            QTest.keyClick(picker.search_edit, Qt.Key.Key_F1)
                            self.settle()
                            help_mock.assert_called_once()

                        # No matches disables bulk buttons and switches stack to empty message
                        picker.search_edit.setText("non_esiste_xyz")
                        self.settle()
                        self.assertEqual(picker.model.rowCount(), 0)
                        self.assertFalse(picker.select_visible_btn.isEnabled())
                        self.assertFalse(picker.deselect_visible_btn.isEnabled())
                        self.assertEqual(picker._stack.currentIndex(), 1)

                        # Clear search -> Down arrow moves focus from search to list, Space toggles row 0
                        picker.search_edit.setText("")
                        self.settle()
                        self.assertEqual(picker._stack.currentIndex(), 0)
                        picker.search_edit.setFocus()
                        self.settle()
                        QTest.keyClick(picker.search_edit, Qt.Key.Key_Down)
                        self.settle()
                        self.assertIs(picker.focusWidget(), picker.values_view)
                        QTest.keyClick(picker.values_view, Qt.Key.Key_Space)
                        self.settle()
                        self.assertEqual(picker.model.total_selected_count, 1)

                        # Repeated clicks on select_visible -> disables cleanly and moves focus away from disabled button
                        picker.select_visible_btn.setFocus()
                        self.settle()
                        picker.select_visible_btn.click()
                        self.settle()
                        self.assertFalse(picker.select_visible_btn.isEnabled())
                        self.assertIsNot(picker.focusWidget(), picker.select_visible_btn)
                        self.assertTrue(picker.deselect_visible_btn.isEnabled())

                        # Enter confirms when valid
                        picker.ok_button.click()
                    except BaseException:
                        if picker is not None:
                            picker.reject()
                        raise

                QTimer.singleShot(0, exercise_picker)
                r0.values_btn.click()
                self.settle()
                self.assertEqual(len(r0.selected_value_keys()), 9)

                # Switching column clears selected values and disables Apply
                r0.column_combo.setCurrentIndex(2)  # Dose
                self.settle()
                self.assertEqual(r0.op_combo.currentData(), VALUE_IN)
                self.assertEqual(r0.selected_value_keys(), ())
                self.assertFalse(dlg.ok_button.isEnabled())
                dlg.reject()
            except BaseException:
                if dlg is not None:
                    dlg.reject()
                raise

        QTimer.singleShot(0, exercise_controls)
        w.actions["filter_rows"].trigger()
        self.settle()
        self.assertFalse(w.row_filter.has_active_filter())

    def test_edit_vanished_value_new_typed_value_rename_cache_invalidation_and_reopen(self):
        w = self.window
        ds = w.project.tables["Campioni"]
        ids = current_ids(ds.raw, ds.formulas)

        # Select ALL current values of Centro explicitly
        all_keys = tuple(
            e.key for e in w.row_filter._get_or_build_value_index(w.project, ds, ids["Centro"], ds.raw["Centro"]).entries
        )
        builds_initial = w.row_filter.index_builds
        # Second call without edits hits cache (zero extra builds)
        w.row_filter._get_or_build_value_index(w.project, ds, ids["Centro"], ds.raw["Centro"])
        self.assertEqual(w.row_filter.index_builds, builds_initial)

        w.row_filter.apply_filter(RowFilter(MODE_ALL, (FilterCondition(ids["Centro"], "Centro", VALUE_IN, all_keys),)))
        self.settle()
        self.assertEqual(len(self.visible_ids()), 16)

        # Type a brand-new value in row 12 (P13, which was the only "Ovest") -> "NuovoCentro"
        # 1) New value is NOT auto-included -> P13 becomes hidden!
        # 2) Cache is invalidated after edit!
        w.edit_cell("Campioni", 12, 1, "NuovoCentro")
        self.settle()
        self.assertNotIn("P13", self.visible_ids())
        self.assertEqual(len(self.visible_ids()), 15)

        # Reopen picker -> index rebuilt (invalidated), "Ovest" appears with count 0 and is checked, "NuovoCentro" unchecked
        def inspect_vanished_and_fix():
            dlg = self.app.activeModalWidget()
            self.assertIsInstance(dlg, FilterRowsDialog)
            r0 = dlg._rows[0]

            def check_picker():
                picker = self.app.activeModalWidget()
                self.assertIsInstance(picker, DistinctValuesDialog)
                m = picker.model
                by_label = {m.data(m.index(r, COL_VALUE), Qt.ItemDataRole.DisplayRole): r for r in range(m.rowCount())}
                self.assertIn("Ovest", by_label)
                self.assertIn("NuovoCentro", by_label)
                ovest_row = by_label["Ovest"]
                nuovo_row = by_label["NuovoCentro"]
                self.assertEqual(m.data(m.index(ovest_row, COL_VALUE), COUNT_ROLE), 0)
                self.assertEqual(m.data(m.index(ovest_row, COL_VALUE), Qt.ItemDataRole.CheckStateRole), Qt.CheckState.Checked)
                self.assertEqual(m.data(m.index(nuovo_row, COL_VALUE), Qt.ItemDataRole.CheckStateRole), Qt.CheckState.Unchecked)
                # Uncheck vanished Ovest cleanly
                m.toggle_row(ovest_row)
                picker.ok_button.click()

            QTimer.singleShot(0, check_picker)
            r0.values_btn.click()
            self.settle()
            dlg.ok_button.click()

        QTimer.singleShot(0, inspect_vanished_and_fix)
        w.actions["filter_rows"].trigger()
        self.settle()
        self.assertGreater(w.row_filter.index_builds, builds_initial)
        active_keys = w.row_filter.get_filter().conditions[0].values
        self.assertNotIn(FilterValueKey(KEY_TEXT, "ovest"), active_keys)

        # Rename column Centro -> Sede while VALUE_IN filter is active
        w.project.rename_column("Campioni", 1, "Sede")
        w.reshow()
        self.settle()
        self.assertEqual(len(self.visible_ids()), 15)
        self.assertIn("Sede", w.page.filter_banner.summary_label.text())

        # Save, close, and reopen .alab -> session filter cleared
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "campioni.alab"
            w.project.save(path)
            w.close_project()
            self.settle()
            w.open_path(path)
            self.settle()
            w.show_sheet("data", "Campioni")
            self.settle()
            self.assertFalse(w.row_filter.has_active_filter())
            self.assertEqual(len(self.visible_ids()), 16)

    def test_frozen_panes_excluded_cells_and_two_projects_with_homonymous_sheets(self):
        w = self.window
        ds_a = w.project.tables["Campioni"]
        ds_a.excluded.add((0, 1))  # Exclude P01's "Nord"
        panes = w.frozen_panes._panes(w.sheet)
        panes.set(2, 1)
        w.frozen_panes._store((w.project.sheet_key(("data", "Campioni")), None), (2, 1))
        self.settle()

        ids_a = current_ids(ds_a.raw, ds_a.formulas)
        w.row_filter.apply_filter(RowFilter(
            MODE_ALL,
            (FilterCondition(ids_a["Centro"], "Centro", VALUE_IN, (FilterValueKey(KEY_TEXT, "nord", "Nord"),)),),
        ))
        self.settle()
        self.assertEqual(self.visible_ids(), ["P01", "P03", "P10"])
        self.assertIn((0, 1), ds_a.excluded)
        for part in panes.parts.values():
            self.assertFalse(part.isRowHidden(0))
            self.assertTrue(part.isRowHidden(1))

        # Open a second project tab with an identically named "Campioni" sheet
        w.new_project()
        self.settle()
        w.project.add_tables({"Campioni": _campioni_frame()})
        w.project.dirty = False
        w.show_sheet("data", "Campioni")
        self.settle()
        # Project B has no active filter!
        self.assertFalse(w.row_filter.has_active_filter())
        self.assertEqual(len(self.visible_ids()), 16)

        ds_b = w.project.tables["Campioni"]
        ids_b = current_ids(ds_b.raw, ds_b.formulas)
        w.row_filter.apply_filter(RowFilter(
            MODE_ALL,
            (FilterCondition(ids_b["Centro"], "Centro", VALUE_IN, (FilterValueKey(KEY_EMPTY, None),)),),
        ))
        self.settle()
        self.assertEqual(self.visible_ids(), ["P09", "P16"])

        # Switch back to Project A tab -> Project A's filter still active and independent!
        w.switch_project(w.sessions[0])
        self.settle()
        self.assertEqual(self.visible_ids(), ["P01", "P03", "P10"])

    def test_hundred_opens_do_not_leak_menus_models_or_dialogs(self):
        w = self.window
        self.settle()
        menus_before = len(w.findChildren(QMenu))
        models_before = len(w.findChildren(DistinctValuesModel))
        dialogs_before = len(w.findChildren(FilterRowsDialog)) + len(w.findChildren(DistinctValuesDialog))
        builds_before = w.row_filter.index_builds

        for _ in range(100):
            def open_and_cancel():
                dlg = self.app.activeModalWidget()
                if isinstance(dlg, FilterRowsDialog):
                    r0 = dlg._rows[0]
                    r0.column_combo.setCurrentIndex(1)
                    r0.op_combo.setCurrentIndex(r0.op_combo.findData(VALUE_IN))
                    QTimer.singleShot(0, lambda: self.app.activeModalWidget().reject()
                                      if isinstance(self.app.activeModalWidget(), DistinctValuesDialog) else None)
                    r0.values_btn.click()
                    dlg.reject()

            QTimer.singleShot(0, open_and_cancel)
            w.actions["filter_rows"].trigger()

        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()
        self.settle()

        self.assertEqual(len(w.findChildren(QMenu)), menus_before)
        self.assertEqual(len(w.findChildren(DistinctValuesModel)), models_before)
        self.assertEqual(len(w.findChildren(FilterRowsDialog)) + len(w.findChildren(DistinctValuesDialog)), dialogs_before)
        # Index built at most once across all 100 unchanged opens!
        self.assertEqual(w.row_filter.index_builds - builds_before, 1)


if __name__ == "__main__":
    unittest.main()
