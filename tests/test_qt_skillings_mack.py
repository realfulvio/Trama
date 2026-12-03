"""Skillings–Mack in the Qt window, offscreen.

The dialog, both tails from the interface, an edit, undo and redo, exclusion and a reopened project.
"""
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock

import pandas as pd

try:
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QDialog, QWidget
except ImportError:
    QApplication = None

from analisi.i18n import set_language
from analisi.skillings_mack import (
    ASYMPTOTIC, BLOCK, CONDITIONS, EXACT, METHOD, MONTE_CARLO, P_METHOD, PERMUTATIONS, SEED, SUMMARY,
)

CSV = Path(__file__).resolve().parent / "data" / "skillings_mack" / "completo.csv"
LEVELS = ["A", "B", "C"]


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


def fill(dialog, **values):
    from trama_qt.skillings_mack_dialog import ConditionOrder
    for name, value in values.items():
        _kind, control = dialog.controls[name]
        if isinstance(control, ConditionOrder):
            control.set_values(value)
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

    def test_the_command_follows_page_and_proposes_the_sheet_order(self):
        from analisi.page_ordered import METHOD as PAGE
        dialog = self.dialog()
        found = [dialog.methods.topLevelItem(group).child(row).data(0, Qt.ItemDataRole.UserRole)
                 for group in range(dialog.methods.topLevelItemCount())
                 for row in range(dialog.methods.topLevelItem(group).childCount())]
        self.assertEqual(found[found.index(PAGE) + 1], METHOD)
        self.assertEqual(dialog.heading.text(), METHOD)
        self.assertEqual(dialog.controls[BLOCK][1].currentData(), "Blocco")
        self.assertEqual(dialog.controls[CONDITIONS][1].values(), LEVELS)
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())], ["Data", "Test"])
        self.assertIn(PERMUTATIONS, dialog.hidden)
        self.assertIn(SEED, dialog.hidden)
        recipe = dialog.options()
        self.assertEqual(recipe[CONDITIONS], LEVELS)
        self.assertEqual(recipe[BLOCK], "Blocco")
        self.assertNotIn(PERMUTATIONS, recipe)
        set_language("it")
        dialog = self.dialog()
        self.assertEqual(dialog.heading.text(), "Test di Skillings–Mack")
        self.assertEqual(dialog.rows[CONDITIONS][0].text(), "Condizioni")
        self.assertEqual(dialog.rows[BLOCK][0].text(), "Blocco")
        self.assertEqual(dialog.controls[P_METHOD][1].currentText(), "Automatico")
        self.assertEqual(dialog.controls[CONDITIONS][1].up.text(), "Su")

    def test_keyboard_moves_a_condition_and_enter_confirms(self):
        dialog = self.dialog()
        order = dialog.controls[CONDITIONS][1]
        self.assertFalse(any(button.autoDefault() for button in (order.up, order.down, order.reverse)))
        order.list.setCurrentRow(0)
        QTest.keyClick(order.list, Qt.Key.Key_Down, Qt.KeyboardModifier.AltModifier)
        self.assertEqual(order.values(), ["B", "A", "C"])
        fill(dialog, **{BLOCK: "Blocco", CONDITIONS: LEVELS, P_METHOD: ASYMPTOTIC})
        order.list.setFocus()
        QTest.keyClick(order.list, Qt.Key.Key_Return)
        self.assertIsNotNone(dialog.result)
        self.assertEqual(dialog.result[1][CONDITIONS], LEVELS)
        self.assertEqual(dialog.result[1][P_METHOD], ASYMPTOTIC)
        fresh = self.dialog()
        fresh.activateWindow()
        self.app.processEvents()
        QTest.keyClick(fresh.focusWidget() or fresh, Qt.Key.Key_F1)
        self.assertEqual(fresh._parent_probe.shortcuts, ["F1"])
        focused = fresh.controls[P_METHOD][1]
        focused.setFocus()
        QTest.keyClick(focused, Qt.Key.Key_Tab)
        self.assertFalse(focused.hasFocus())
        QTest.keyClick(fresh, Qt.Key.Key_Escape)
        self.assertIsNone(fresh.result)

    def test_numeric_only_worksheet_and_full_seed_can_start_from_qt(self):
        frame = pd.read_csv(CSV).drop(columns="Blocco")
        dialog = self.dialog(frame)
        fill(dialog, **{P_METHOD: MONTE_CARLO})
        dialog.controls[PERMUTATIONS][1].setText("6")
        dialog.controls[SEED][1].setText(str(2 ** 64 - 1))
        dialog.accept()
        self.assertIsNotNone(dialog.result)
        self.assertIsNone(dialog.result[1][BLOCK])
        self.assertEqual(dialog.result[1][CONDITIONS], LEVELS)
        self.assertEqual(dialog.result[1][SEED], 2 ** 64 - 1)

    def test_a_short_order_keeps_the_dialog_open_on_the_field(self):
        dialog = self.dialog()
        fill(dialog, **{CONDITIONS: ["A", "B"]})
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertTrue(dialog.banner.isVisible())
        self.assertEqual(dialog.banner.objectName(), "errorBanner")
        self.assertEqual(dialog.error_field, CONDITIONS)
        fill(dialog, **{CONDITIONS: LEVELS})
        self.assertFalse(dialog.banner.isVisible())
        self.assertIsNone(dialog.error_field)

    def test_monte_carlo_fields_appear_only_for_that_method(self):
        dialog = self.dialog()
        fill(dialog, **{P_METHOD: MONTE_CARLO})
        self.assertNotIn(PERMUTATIONS, dialog.hidden)
        self.assertNotIn(SEED, dialog.hidden)
        recipe = dialog.options()
        self.assertEqual(recipe[PERMUTATIONS], 9999)
        self.assertEqual(recipe[SEED], 0)
        fill(dialog, **{P_METHOD: ASYMPTOTIC})
        self.assertIn(PERMUTATIONS, dialog.hidden)
        self.assertNotIn(SEED, dialog.options())

    def test_a_long_condition_name_stays_intact_and_the_dialog_fits(self):
        from trama_qt import theme
        name = "Campione-" + "lungo" * 12
        frame = pd.DataFrame({"Blocco": ["a", "b", "c", "d"], name: [1, 2, 3, 4],
                              "B": [2, 3, 4, 5], "C": [3, 4, 6, 7]})
        dialog = self.dialog(frame)
        self.assertEqual(dialog.controls[CONDITIONS][1].list.item(0).text(), name)
        self.assertIn(name, dialog.controls[CONDITIONS][1].values())
        try:
            for dark in (False, True):
                theme.apply(self.app, dark=dark)
                for language in ("en", "it"):
                    set_language(language)
                    hint = self.dialog().minimumSizeHint()
                    self.assertLessEqual(hint.width(), 1024, (dark, language, hint.width(), hint.height()))
                    self.assertLessEqual(hint.height(), 768, (dark, language, hint.width(), hint.height()))
        finally:
            theme.apply(self.app)
            set_language("en")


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

    def test_both_tails_edit_exclusion_and_reopen(self):
        from trama_qt.result_tabs import result_labels
        window = self.window
        window.open_path(CSV)
        self.wait()
        title = window.selected[1]
        self.through_dialog(lambda: window.analyze(METHOD), {
            BLOCK: "Blocco", CONDITIONS: LEVELS, P_METHOD: ASYMPTOTIC,
        })
        self.wait()
        run = window.project.runs[-1]
        self.assertIsNone(run.calculation_error, run.calculation_error)
        summary = run.result.tables[SUMMARY].iloc[0]
        self.assertAlmostEqual(float(summary["Q"]), 6.5, places=9)
        self.assertAlmostEqual(float(summary["Asymptotic p"]), 0.03877420783172204, places=12)
        self.assertTrue(pd.isna(summary["Permutation p"]))
        self.assertIsNone(run.result.figure)
        window.show_sheet("result", 0)
        names = list(run.result.tables)
        for index, name in enumerate(names):
            window.result_tabs.setCurrentIndex(index)
            self.app.processEvents()
            caption, _headers = result_labels(METHOD, name, run.result.tables[name])
            self.assertEqual(window.result_tabs.tabText(index), caption)
        self.through_dialog(lambda: window.change_parameters(), {
            BLOCK: "Blocco", CONDITIONS: LEVELS, P_METHOD: EXACT,
        })
        self.wait()
        exact = window.project.runs[0].result.tables[SUMMARY].iloc[0]
        self.assertAlmostEqual(float(exact["Permutation p"]), 0.041666666666666664, places=15)
        self.assertEqual(int(exact["Tail count"]), 54)
        self.assertEqual(int(exact["Assignments"]), 1296)
        window.show_sheet("data", title)
        self.assertTrue(window.edit_cell(title, 0, 1, "9"))
        self.wait()
        edited = float(window.project.runs[0].result.tables[SUMMARY].iloc[0]["Q"])
        self.assertNotAlmostEqual(edited, 6.5, places=6)
        window.undo()
        self.wait()
        self.assertAlmostEqual(float(window.project.runs[0].result.tables[SUMMARY].iloc[0]["Q"]), 6.5, places=9)
        window.undo(redo=True)
        self.wait()
        self.assertAlmostEqual(float(window.project.runs[0].result.tables[SUMMARY].iloc[0]["Q"]), edited, places=9)
        window.undo()
        self.wait()
        affected = window.project.toggle_exclusion(title, [(0, 3)])
        window.refresh_runs(affected)
        self.wait()
        excluded = window.project.runs[0].result.tables[SUMMARY].iloc[0]
        self.assertEqual(int(excluded["Excluded cells"]), 1)
        self.assertEqual(int(excluded["Included blocks"]), 4)
        self.assertNotAlmostEqual(float(excluded["Q"]), 6.5, places=6)
        window.undo()
        self.wait()
        restored = window.project.runs[0].result.tables[SUMMARY].iloc[0]
        self.assertEqual(int(restored["Excluded cells"]), 0)
        self.assertAlmostEqual(float(restored["Q"]), 6.5, places=9)
        project = self.folder / "skillings.alab"
        window.project.save(project)
        raw = project.read_bytes()
        if raw[:1] == b"PK":
            import zipfile
            with zipfile.ZipFile(project) as archive:
                raw = archive.read("project.json")
        stored = json.loads(raw)["tables"][0]["analyses"][0]
        self.assertEqual(stored[0], METHOD)
        self.assertEqual(stored[1][CONDITIONS], LEVELS)
        from trama_qt.window import MainWindow
        other = self.make_window(MainWindow)
        other.error = lambda error: self.errors.append(str(error))
        other.open_path(project)
        self.wait(other)
        other.open_sheet(("result", 0))
        self.wait(other)
        reopened = other.project.runs[0]
        self.assertIsNone(reopened.calculation_error, reopened.calculation_error)
        self.assertEqual(int(reopened.result.tables[SUMMARY].iloc[0]["Assignments"]), 1296)
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
