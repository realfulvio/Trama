"""Paired nominal comparisons in the Qt window, offscreen.

The dialog, the confirmed category order, validation, a data edit, undo and redo, exclusion,
and a project round trip. Skipped when PySide6 is not available.
"""
from pathlib import Path
import tempfile
import time
import tracemalloc
import unittest
from unittest import mock

import numpy as np
import pandas as pd

try:
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QDialog, QWidget
except ImportError:
    QApplication = None

from analisi.contingency import COUNT_MATRIX, OBSERVATIONS
from analisi.i18n import set_language
from analisi.nominal_paired import (
    AFTER, BEFORE, COUNT_COLUMNS, FORMAT, METHOD, ORDER, ROW_LABELS, TEST_SHEET,
)

CSV = Path(__file__).resolve().parent / "data" / "nominal_paired" / "ciclo-coppie.csv"
LEVELS = ["A", "B", "C"]


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


def fill(dialog, **values):
    from trama_qt.nominal_paired_dialog import CategoryOrder
    for name, value in values.items():
        _kind, control = dialog.controls[name]
        if isinstance(control, CategoryOrder):
            control.set_levels(value)
        elif name == COUNT_COLUMNS:
            wanted = set(value)
            for row in range(control.count()):
                item = control.item(row)
                item.setCheckState(Qt.CheckState.Checked if item.text() in wanted else Qt.CheckState.Unchecked)
        else:
            position = control.findData(value if value is not None else "")
            assert position >= 0, (name, value, [control.itemText(i) for i in range(control.count())])
            control.setCurrentIndex(position)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class DialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def tearDown(self):
        set_language("en")

    def dialog(self, frame=None, current=None):
        from trama_qt.analysis_dialog import AnalysisDialog
        frame = pd.read_csv(CSV) if frame is None else frame
        parent = QWidget()
        parent.shortcuts = []
        parent.show_shortcuts = lambda: parent.shortcuts.append("F1")
        dialog = AnalysisDialog(parent, frame, current=current or (METHOD, {}))
        self.addCleanup(dialog.deleteLater)
        self.addCleanup(parent.deleteLater)
        dialog.show()
        self.app.processEvents()
        dialog._parent_probe = parent
        return dialog

    def test_the_command_follows_paired_proportions_and_proposes_the_sheet_order(self):
        dialog = self.dialog()
        items = []
        for group in range(dialog.methods.topLevelItemCount()):
            parent = dialog.methods.topLevelItem(group)
            for row in range(parent.childCount()):
                items.append(parent.child(row).data(0, Qt.ItemDataRole.UserRole))
        self.assertEqual(items[items.index("Paired proportions") + 1], METHOD)
        self.assertEqual(dialog.heading.text(), METHOD)
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())], ["Data", "Test"])
        self.assertEqual(dialog.controls[ORDER][1].values(), LEVELS)
        self.assertNotIn(BEFORE, dialog.hidden)
        self.assertIn(COUNT_COLUMNS, dialog.hidden)
        recipe = dialog.options()
        self.assertEqual(recipe[ORDER], LEVELS)
        self.assertNotIn(COUNT_COLUMNS, recipe)
        self.assertEqual(recipe[FORMAT], OBSERVATIONS)
        set_language("it")
        dialog = self.dialog()
        self.assertEqual(dialog.heading.text(), "Confronti nominali appaiati")
        self.assertEqual(dialog.rows[ORDER][0].text(), "Ordine delle categorie")
        self.assertEqual(dialog.rows[BEFORE][0].text(), "Prima")
        self.assertEqual(dialog.controls[FORMAT][1].currentText(), "Osservazioni")
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())], ["Dati", "Test"])

    def test_keyboard_moves_a_category_and_enter_confirms(self):
        dialog = self.dialog()
        order = dialog.controls[ORDER][1]
        self.assertFalse(any(button.autoDefault() for button in (order.up, order.down, order.reverse, order.reset)))
        order.list.setCurrentRow(0)
        QTest.keyClick(order.list, Qt.Key.Key_Down, Qt.KeyboardModifier.AltModifier)
        self.assertEqual(order.values(), ["B", "A", "C"])
        order.reverse_order()
        self.assertEqual(order.values(), ["C", "A", "B"])
        order.restore()
        self.assertEqual(order.values(), LEVELS)
        fill(dialog, **{ORDER: ["C", "B", "A"]})
        order.list.setFocus()
        QTest.keyClick(order.list, Qt.Key.Key_Return)
        self.assertIsNotNone(dialog.result)
        self.assertEqual(dialog.result[1][ORDER], ["C", "B", "A"])
        self.assertNotIn(COUNT_COLUMNS, dialog.result[1])
        fresh = self.dialog()
        fresh.activateWindow()
        self.app.processEvents()
        QTest.keyClick(fresh.focusWidget() or fresh, Qt.Key.Key_F1)
        self.assertEqual(fresh._parent_probe.shortcuts, ["F1"])
        focused = fresh.controls[FORMAT][1]
        focused.setFocus()
        QTest.keyClick(focused, Qt.Key.Key_Tab)
        self.assertFalse(focused.hasFocus())
        QTest.keyClick(fresh, Qt.Key.Key_Escape)
        self.assertIsNone(fresh.result)

    def test_a_short_order_keeps_the_dialog_open_on_the_field(self):
        dialog = self.dialog()
        fill(dialog, **{ORDER: ["A", "B"]})
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertTrue(dialog.banner.isVisible())
        self.assertEqual(dialog.error_field, ORDER)
        self.assertIn("order", dialog.banner.text().lower())
        fill(dialog, **{ORDER: LEVELS})
        self.assertFalse(dialog.banner.isVisible())
        self.assertIsNone(dialog.error_field)

    def test_stale_categories_show_the_information_banner(self):
        dialog = self.dialog(current=(METHOD, {
            FORMAT: OBSERVATIONS, BEFORE: "Prima", AFTER: "Dopo", ORDER: ["A", "B", "C", "Extra"],
        }))
        order = dialog.controls[ORDER][1]
        self.assertTrue(order.note.isVisible())
        self.assertEqual(order.note.objectName(), "infoBanner")
        self.assertIn("Extra", order.note.text())
        order.restore()
        self.assertFalse(order.note.isVisible())
        self.assertEqual(order.values(), LEVELS)

    def test_a_long_category_name_stays_intact_and_the_dialog_fits(self):
        from trama_qt import theme
        name = "Campione-" + "lungo" * 16
        frame = pd.DataFrame({"Before": [name, "A", name], "After": ["A", name, "A"]})
        dialog = self.dialog(frame)
        self.assertIn(name, dialog.controls[ORDER][1].values())
        self.assertEqual(dialog.controls[ORDER][1].list.item(0).text(), name)
        try:
            for dark in (False, True):
                theme.apply(self.app, dark=dark)
                for language in ("en", "it"):
                    set_language(language)
                    hint = self.dialog(frame).minimumSizeHint()
                    self.assertLessEqual(hint.width(), 1024, (dark, language, hint.width()))
                    self.assertLessEqual(hint.height(), 768, (dark, language, hint.height()))
        finally:
            theme.apply(self.app)
            set_language("en")

    def test_count_matrix_columns_align_by_header_identity(self):
        frame = pd.read_csv(Path(__file__).resolve().parent / "data" / "nominal_paired" / "disconnesso.csv")
        dialog = self.dialog(frame)
        fill(dialog, **{FORMAT: COUNT_MATRIX, ROW_LABELS: "Prima"})
        dialog.controls[ORDER][1].restore()
        self.assertEqual(dialog.controls[ORDER][1].values(), ["A", "B", "C", "D"])
        dialog.accept()
        self.assertIsNotNone(dialog.result)
        self.assertEqual(dialog.result[1][COUNT_COLUMNS], ["C", "A", "D", "B"])
        self.assertNotIn(BEFORE, dialog.result[1])


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        from trama_qt.window import MainWindow
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.window = self.make_window(MainWindow)
        self.errors = []
        self.window.error = lambda error: self.errors.append(str(error))

    def tearDown(self):
        set_language("en")

    def make_window(self, factory):
        window = factory()
        window.project.dirty = False
        window.show()
        self.app.processEvents()

        def close():
            window.project.dirty = False
            window.close()
            self.app.processEvents()
        self.addCleanup(close)
        return window

    def wait(self, window=None, timeout=60):
        window = window or self.window
        end = time.monotonic() + timeout
        while window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.02)
        self.app.processEvents()
        self.assertIsNone(window.job, "calculation still running")

    def through_dialog(self, command, values):
        from trama_qt.analysis_dialog import AnalysisDialog

        def exec_(dialog):
            if dialog.method != METHOD:
                dialog.method = METHOD
                dialog.configure_fields()
            fill(dialog, **values)
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", exec_):
            command()

    def first_run(self):
        self.window.open_path(CSV)
        self.wait()
        self.title = self.window.selected[1]
        self.through_dialog(lambda: self.window.analyze(METHOD), {
            FORMAT: OBSERVATIONS, BEFORE: "Prima", AFTER: "Dopo", ORDER: LEVELS,
        })
        self.wait()
        run = self.window.project.runs[-1]
        self.assertIsNone(run.calculation_error, run.calculation_error)
        return run

    def test_edit_undo_exclusion_and_reopen(self):
        window = self.window
        run = self.first_run()
        bowker = float(run.result.tables[TEST_SHEET].iloc[1]["Statistic"])
        self.assertEqual(bowker, 24.0)
        self.assertIsNone(run.result.figure)
        names = list(run.result.tables)
        window.show_sheet("result", 0)
        self.app.processEvents()
        from trama_qt.result_tabs import result_labels
        started = time.perf_counter()
        for index, name in enumerate(names):
            window.result_tabs.setCurrentIndex(index)
            self.app.processEvents()
            caption, _headers = result_labels(METHOD, name, run.result.tables[name])
            self.assertEqual(window.result_tabs.tabText(index), caption)
        switch = time.perf_counter() - started
        self.assertLess(switch, 5.0)
        window.show_sheet("data", self.title)
        self.assertTrue(window.edit_cell(self.title, 0, 1, "C"))
        self.wait()
        edited = float(window.project.runs[0].result.tables[TEST_SHEET].iloc[1]["Statistic"])
        self.assertNotEqual(edited, 24.0)
        window.undo()
        self.wait()
        self.assertEqual(float(window.project.runs[0].result.tables[TEST_SHEET].iloc[1]["Statistic"]), 24.0)
        window.undo(redo=True)
        self.wait()
        self.assertEqual(float(window.project.runs[0].result.tables[TEST_SHEET].iloc[1]["Statistic"]), edited)
        window.undo()
        self.wait()
        window.show_sheet("data", self.title)
        view = window.sheet
        index = view.model().index(0, 1)
        view.selectionModel().select(index, view.selectionModel().SelectionFlag.ClearAndSelect)
        view.setCurrentIndex(index)
        window.toggle_exclusion()
        self.wait()
        excluded = window.project.runs[0].result.tables[TEST_SHEET].iloc[0]
        self.assertEqual(int(excluded["Discarded pairs"]), 2)
        self.assertEqual(int(excluded["N"]), 49)
        window.undo()
        self.wait()
        self.assertEqual(int(window.project.runs[0].result.tables[TEST_SHEET].iloc[0]["N"]), 50)
        project = self.folder / "nominal.alab"
        window.project.save(project)
        raw = project.read_bytes()
        if raw[:1] == b"PK":
            import zipfile
            with zipfile.ZipFile(project) as archive:
                raw = archive.read("project.json")
        stored = __import__("json").loads(raw)["tables"][0]["analyses"][0]
        self.assertEqual(stored[0], METHOD)
        self.assertEqual(stored[1][ORDER], LEVELS)
        from trama_qt.window import MainWindow
        other = self.make_window(MainWindow)
        other.error = lambda error: self.errors.append(str(error))
        other.open_path(project)
        self.wait(other)
        other.open_sheet(("result", 0))
        self.wait(other)
        reopened = other.project.runs[0]
        self.assertIsNone(reopened.calculation_error)
        self.assertEqual(float(reopened.result.tables[TEST_SHEET].iloc[1]["Statistic"]), 24.0)
        self.assertEqual(self.errors, [])

    def test_fifty_thousand_pairs_include_validation_and_sheet_switching(self):
        rng = np.random.default_rng(12)
        labels = [f"L{i:02d}" for i in range(12)]
        frame = pd.DataFrame({
            "Before": rng.choice(labels, size=50_000),
            "After": rng.choice(labels, size=50_000),
        })
        path = self.folder / "large.csv"
        frame.to_csv(path, index=False)
        window = self.window
        tracemalloc.start()
        started = time.perf_counter()
        window.open_path(path)
        self.wait()
        self.through_dialog(lambda: window.analyze(METHOD), {
            FORMAT: OBSERVATIONS, BEFORE: "Before", AFTER: "After",
        })
        self.wait()
        run = window.project.runs[-1]
        self.assertIsNone(run.calculation_error, run.calculation_error)
        window.show_sheet("result", 0)
        for index in range(len(run.result.tables)):
            window.result_tabs.setCurrentIndex(index)
            self.app.processEvents()
        elapsed = time.perf_counter() - started
        _current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        self.assertEqual(int(run.result.tables[TEST_SHEET].iloc[0]["N"]), 50_000)
        self.assertEqual(len(run.result.tables["Transition matrix"]), 12)
        self.assertLess(elapsed, 30.0, f"{elapsed:.3f}s peak {peak}")
        print(f"BENCHMARK nominal 50000x12 window {elapsed:.3f}s peak {peak} bytes")
