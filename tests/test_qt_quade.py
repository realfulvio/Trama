"""Quade's test in the Qt window, offscreen."""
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
from analisi.quade import (
    AUTOMATIC, BLOCK, CONDITIONS, EXACT, F_APPROXIMATION, METHOD, MONTE_CARLO, P_METHOD, PERMUTATIONS, SEED, SUMMARY,
)
from analisi.skillings_mack import METHOD as SKILLINGS

CSV = Path(__file__).resolve().parent / "data" / "quade" / "completo.csv"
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
            assert position >= 0, (name, value)
            control.setCurrentIndex(position)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class DialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def tearDown(self):
        set_language("en")

    def dialog(self):
        from trama_qt.analysis_dialog import AnalysisDialog
        frame = pd.read_csv(CSV)
        parent = QWidget()
        parent.shortcuts = []
        parent.show_shortcuts = lambda: parent.shortcuts.append("F1")
        dialog = AnalysisDialog(parent, frame, current=(METHOD, {}))
        self.addCleanup(dialog.deleteLater)
        self.addCleanup(parent.deleteLater)
        dialog.show()
        self.app.processEvents()
        dialog._parent_probe = parent
        return dialog

    def test_the_command_follows_skillings_mack(self):
        dialog = self.dialog()
        found = [dialog.methods.topLevelItem(group).child(row).data(0, Qt.ItemDataRole.UserRole)
                 for group in range(dialog.methods.topLevelItemCount())
                 for row in range(dialog.methods.topLevelItem(group).childCount())]
        self.assertEqual(found[found.index(SKILLINGS) + 1], METHOD)
        self.assertEqual(dialog.controls[BLOCK][1].currentData(), "ID")
        self.assertEqual(dialog.controls[CONDITIONS][1].values(), LEVELS)
        self.assertIn(PERMUTATIONS, dialog.hidden)
        recipe = dialog.options()
        self.assertEqual(recipe[P_METHOD], AUTOMATIC)
        self.assertNotIn(SEED, recipe)
        set_language("it")
        dialog = self.dialog()
        self.assertEqual(dialog.heading.text(), "Test di Quade")
        self.assertEqual(dialog.rows[CONDITIONS][0].text(), "Condizioni")
        self.assertEqual(dialog.controls[P_METHOD][1].currentText(), "Automatico")
        self.assertEqual(dialog.controls[CONDITIONS][1].up.text(), "Su")
        hint = dialog.minimumSizeHint()
        self.assertLessEqual(hint.width(), 1024)
        self.assertLessEqual(hint.height(), 768)

    def test_enter_confirms_and_monte_carlo_fields_appear(self):
        dialog = self.dialog()
        fill(dialog, **{BLOCK: "ID", CONDITIONS: LEVELS, P_METHOD: F_APPROXIMATION})
        order = dialog.controls[CONDITIONS][1]
        order.list.setFocus()
        QTest.keyClick(order.list, Qt.Key.Key_Return)
        self.assertEqual(dialog.result[1][P_METHOD], F_APPROXIMATION)
        fresh = self.dialog()
        fill(fresh, **{P_METHOD: MONTE_CARLO})
        self.assertNotIn(PERMUTATIONS, fresh.hidden)
        self.assertEqual(fresh.options()[PERMUTATIONS], 9999)
        fresh.activateWindow()
        self.app.processEvents()
        QTest.keyClick(fresh.focusWidget() or fresh, Qt.Key.Key_F1)
        self.assertEqual(fresh._parent_probe.shortcuts, ["F1"])


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        from trama_qt.window import MainWindow
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.window = MainWindow()
        self.window.project.dirty = False
        self.window.show()
        self.app.processEvents()
        self.errors = []
        self.window.error = lambda error: self.errors.append(str(error))

        def close():
            self.window.project.dirty = False
            self.window.close()
            self.app.processEvents()
        self.addCleanup(close)

    def tearDown(self):
        set_language("en")

    def wait(self, window=None, timeout=60):
        window = window or self.window
        end = time.monotonic() + timeout
        while window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.02)
        self.app.processEvents()
        self.assertIsNone(window.job)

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
        window = self.window
        window.open_path(CSV)
        self.wait()
        title = window.selected[1]
        self.through_dialog(lambda: window.analyze(METHOD), {
            BLOCK: "ID", CONDITIONS: LEVELS, P_METHOD: F_APPROXIMATION,
        })
        self.wait()
        run = window.project.runs[-1]
        self.assertIsNone(run.calculation_error, run.calculation_error)
        summary = run.result.tables[SUMMARY].iloc[0]
        self.assertAlmostEqual(float(summary["F"]), 2.7142857142857144, places=12)
        self.assertTrue(pd.isna(summary["Permutation p"]))
        self.assertIsNone(run.result.figure)
        window.show_sheet("result", 0)
        self.through_dialog(lambda: window.change_parameters(), {
            BLOCK: "ID", CONDITIONS: LEVELS, P_METHOD: EXACT,
        })
        self.wait()
        exact = window.project.runs[0].result.tables[SUMMARY].iloc[0]
        self.assertAlmostEqual(float(exact["Permutation p"]), 0.1574074074074074, places=12)
        self.assertEqual(int(exact["Tail count"]), 204)
        self.assertEqual(int(exact["Assignments"]), 1296)
        window.show_sheet("data", title)
        self.assertTrue(window.edit_cell(title, 0, 1, "9"))
        self.wait()
        edited = float(window.project.runs[0].result.tables[SUMMARY].iloc[0]["F"])
        self.assertNotAlmostEqual(edited, 2.7142857142857144, places=6)
        window.undo()
        self.wait()
        self.assertAlmostEqual(float(window.project.runs[0].result.tables[SUMMARY].iloc[0]["F"]),
                               2.7142857142857144, places=9)
        affected = window.project.toggle_exclusion(title, [(0, 3)])
        window.refresh_runs(affected)
        self.wait()
        excluded = window.project.runs[0].result.tables[SUMMARY].iloc[0]
        self.assertEqual(int(excluded["Complete blocks"]), 3)
        self.assertEqual(int(excluded["Discarded blocks"]), 1)
        window.undo()
        self.wait()
        project = Path(self.tmp.name) / "quade.alab"
        window.project.save(project)
        raw = project.read_bytes()
        if raw[:1] == b"PK":
            import zipfile
            with zipfile.ZipFile(project) as archive:
                raw = archive.read("project.json")
        stored = json.loads(raw)["tables"][0]["analyses"][0]
        self.assertEqual(stored[1][CONDITIONS], LEVELS)
        self.assertEqual(stored[1][P_METHOD], EXACT)
        from trama_qt.window import MainWindow
        other = MainWindow()
        other.project.dirty = False
        other.show()
        self.app.processEvents()
        self.addCleanup(lambda: (setattr(other.project, "dirty", False), other.close()))
        other.error = lambda error: self.errors.append(str(error))
        other.open_path(project)
        self.wait(other)
        other.open_sheet(("result", 0))
        self.wait(other)
        self.assertEqual(int(other.project.runs[0].result.tables[SUMMARY].iloc[0]["Assignments"]), 1296)
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
