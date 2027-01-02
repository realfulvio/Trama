"""Theil–Sen regression in the Classic Qt window."""
import os
import tempfile
import unittest

os.environ.setdefault("MPLBACKEND", "Agg")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pandas as pd
from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from analisi.i18n import set_language, tr
from analisi.theil_sen import GRAPH, ID, INTERCEPT, JOINT, LEVEL, METHOD, SEPARATE, SHEET, STATS, X, Y, clear_cache
from trama_qt import theme
from trama_qt.analysis_dialog import AnalysisDialog
from trama_qt.classic_bar import MENUS
from trama_qt.window import MainWindow


DATA = pd.DataFrame({
    "ID": [f"R{i:02d}" for i in range(1, 10)],
    "X": [0, 1, 2, 3, 4, 5, 6, 7, 8],
    "Y": [1, 2, 6, 6, 10, 11, 14, 1000, 18],
})


def choose(box, value):
    position = box.findData(value)
    assert position >= 0, (value, [box.itemData(i) for i in range(box.count())])
    box.setCurrentIndex(position)


class QtTheilSen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        theme.load_fonts()
        theme.apply(cls.app)

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["HOME"] = self._tmp.name
        os.environ["XDG_CONFIG_HOME"] = self._tmp.name
        os.environ["APPDATA"] = self._tmp.name
        set_language("en")
        clear_cache()
        STATS["fits"] = 0
        STATS["slope_builds"] = 0
        self.window = MainWindow()
        self.window.project.add_tables({"anomalia": DATA.copy()})
        self.window.project.dirty = False
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        set_language("en")
        self.window.project.dirty = False
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()
        self._tmp.cleanup()

    def wait(self):
        for _ in range(400):
            if self.window.job is None:
                break
            self.app.processEvents()
            QTest.qWait(20)
        self.app.processEvents()
        self.assertIsNone(self.window.job)

    def dialog(self, saved=None):
        current = (METHOD, saved) if saved else None
        dialog = AnalysisDialog(self.window, self.window.project.tables["anomalia"].frame(mask_excluded=True),
                                current=current, initial_method=METHOD)
        self.addCleanup(dialog.close)
        return dialog

    def fill(self, dialog, method=SEPARATE, level="95", graph=True):
        editor = dialog.theil_sen
        choose(editor.x, "X")
        choose(editor.y, "Y")
        choose(editor.identifier, "ID")
        choose(editor.intercept, method)
        editor.level.setText(level)
        editor.graph.setChecked(graph)
        return editor

    def run_recipe(self, method=SEPARATE, level="95"):
        def accept(dialog):
            self.fill(dialog, method, level)
            dialog.accept()
            return AnalysisDialog.DialogCode.Accepted if dialog.result else AnalysisDialog.DialogCode.Rejected

        from unittest import mock
        self.window.show_sheet("data", "anomalia")
        self.app.processEvents()
        with mock.patch.object(AnalysisDialog, "exec", accept):
            self.window.analyze(method=METHOD)
        self.wait()
        return self.window.project.runs[-1]

    def test_analyze_menu_offers_theil_sen(self):
        labels = [action.text() for action in self.window.actions.values()]
        self.assertTrue(any("Theil–Sen" in text for text in labels))
        self.assertIn("theil_sen", str(dict(MENUS)["Analyze"]))
        self.assertEqual(self.window.actions["theil_sen"].text(), tr("theil.menu"))

    def test_dialog_defaults_summary_and_italian_comma(self):
        set_language("it")
        dialog = self.dialog()
        editor = dialog.theil_sen
        self.assertEqual(editor.intercept.currentData(), SEPARATE)
        self.assertEqual(editor.level.text(), "95")
        self.assertTrue(editor.graph.isChecked())
        self.assertIn("coppie utilizzabili", editor.summary.text())
        editor.level.setText("95,5")
        options = editor.options()
        editor.check(options)
        self.assertEqual(options[LEVEL], "95,5")
        dialog.show()
        dialog.resize(1024, 768)
        self.app.processEvents()
        self.assertLessEqual(dialog.width(), 1024)

    def test_a_missing_column_explains_how_to_restore_the_link(self):
        dialog = self.dialog({X: "gone", Y: "Y", ID: "ID", INTERCEPT: SEPARATE, LEVEL: 95.0, GRAPH: True})
        with self.assertRaises(Exception) as caught:
            dialog.theil_sen.check(dialog.theil_sen.options())
        self.assertIn("restore the link", str(caught.exception))
        self.assertTrue(dialog.theil_sen.focus(X))

    def test_results_graph_and_reused_slopes_after_an_intercept_change(self):
        run = self.run_recipe()
        self.assertIsNone(run.calculation_error)
        estimate = dict(zip(run.result.tables[SHEET]["Item"], run.result.tables[SHEET]["Value"]))
        self.assertEqual(float(estimate["Slope"]), 2.267857142857143)
        self.assertIsNotNone(run.result.figure)
        self.assertEqual(len(run.result.figure.axes[0].collections), 1)
        builds = STATS["slope_builds"]
        index = self.window.project.runs.index(run)
        self.window.open_sheet(("result", index))

        def joint(dialog):
            self.fill(dialog, JOINT)
            dialog.accept()
            return AnalysisDialog.DialogCode.Accepted if dialog.result else AnalysisDialog.DialogCode.Rejected

        from unittest import mock
        with mock.patch.object(AnalysisDialog, "exec", joint):
            self.window.change_parameters()
        self.wait()
        changed = self.window.project.runs[index]
        again = dict(zip(changed.result.tables[SHEET]["Item"], changed.result.tables[SHEET]["Value"]))
        self.assertEqual(again["Intercept method"], JOINT)
        self.assertEqual(STATS["slope_builds"], builds)

    def test_edit_undo_redo_and_reopen(self):
        run = self.run_recipe()
        first = float(dict(zip(run.result.tables[SHEET]["Item"], run.result.tables[SHEET]["Value"]))["Slope"])
        self.window.show_sheet("data", "anomalia")
        model = self.window.sheet.model()
        column = list(self.window.project.tables["anomalia"].raw.columns).index("Y")
        self.assertTrue(model.setData(model.index(4, column), "40"))
        self.app.processEvents()
        self.wait()
        edited_table = self.window.project.runs[0].result.tables["Diagnostics"]
        self.assertEqual(float(edited_table.loc[edited_table["Row"] == 5, "Y"].iloc[0]), 40.0)
        edited = float(dict(zip(self.window.project.runs[0].result.tables[SHEET]["Item"],
                                self.window.project.runs[0].result.tables[SHEET]["Value"]))["Slope"])
        self.assertNotEqual(edited, first)
        self.window.undo()
        self.wait()
        restored = float(dict(zip(self.window.project.runs[0].result.tables[SHEET]["Item"],
                                  self.window.project.runs[0].result.tables[SHEET]["Value"]))["Slope"])
        self.assertEqual(restored, first)
        self.window.undo(redo=True)
        self.wait()
        path = os.path.join(self._tmp.name, "theil.alab")
        self.window.project.save(path)
        self.window.project.dirty = False
        self.window.close_project()
        self.window.open_path(path)
        self.wait()
        reopened = self.window.project.runs[0]
        self.assertEqual(reopened.method, METHOD)
        self.assertEqual(reopened.options[X], "X")
        self.window.open_sheet(("result", 0))
        self.wait()
        reopened = self.window.project.runs[0]
        self.assertIsNotNone(reopened.result)
        self.assertIsNotNone(reopened.result.figure)

    def test_keyboard_escape_and_shortcuts(self):
        dialog = self.dialog()
        dialog.show()
        self.fill(dialog)
        dialog.activateWindow()
        self.assertTrue(QTest.qWaitForWindowActive(dialog))
        dialog.theil_sen.x.setFocus()
        self.assertIs(dialog.focusWidget(), dialog.theil_sen.x)
        QTest.keyClick(dialog.theil_sen.x, Qt.Key.Key_Tab)
        self.app.processEvents()
        self.assertIsNot(dialog.focusWidget(), dialog.theil_sen.x)
        from trama_qt.shortcuts_dialog import ShortcutsDialog

        seen = []

        def close_shortcuts():
            shown = QApplication.activeModalWidget()
            if isinstance(shown, ShortcutsDialog):
                seen.append(shown.isVisible())
                shown.reject()

        timer = QTimer(dialog)
        timer.timeout.connect(close_shortcuts)
        timer.start(25)
        try:
            QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_F1)
            QTest.qWait(100)
        finally:
            timer.stop()
        self.assertEqual(seen, [True])
        QTest.keyClick(dialog, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertFalse(dialog.isVisible())

    def test_cancel_leaves_no_partial_result(self):
        big = pd.DataFrame({"X": np.arange(1800.0), "Y": np.arange(1800.0) * 1.3})
        self.window.project.add_tables({"banco": big})
        self.window.show_sheet("data", "banco")
        self.app.processEvents()

        def accept(dialog):
            choose(dialog.theil_sen.x, "X")
            choose(dialog.theil_sen.y, "Y")
            dialog.accept()
            return AnalysisDialog.DialogCode.Accepted if dialog.result else AnalysisDialog.DialogCode.Rejected

        from unittest import mock
        with mock.patch.object(AnalysisDialog, "exec", accept):
            self.window.analyze(method=METHOD)
        for _ in range(50):
            if self.window.job is not None:
                break
            self.app.processEvents()
            QTest.qWait(10)
        self.window.cancel_calculation()
        self.wait()
        self.assertFalse(any(run.method == METHOD and run.title == "banco" and run.result is not None
                             for run in self.window.project.runs))


if __name__ == "__main__":
    unittest.main()
