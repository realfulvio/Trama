"""Generalized ESD in the Qt window, offscreen."""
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
    from PySide6.QtWidgets import QApplication, QDialog, QLineEdit, QListWidget, QWidget
except ImportError:
    QApplication = None

from analisi.i18n import set_language
from analisi.outlier_screening import OUTLIERS
from analisi.rosner_esd import ALPHA, COLUMNS, METHOD, ROW_TITLES, SUSPECTS, SUMMARY

CSV = Path(__file__).resolve().parent / "data" / "rosner_esd" / "mascheramento.csv"


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


def fill(dialog, **values):
    for name, value in values.items():
        _kind, control = dialog.controls[name]
        if isinstance(control, QListWidget):
            wanted = set(value)
            for index in range(control.count()):
                item = control.item(index)
                item.setCheckState(Qt.CheckState.Checked if item.text() in wanted else Qt.CheckState.Unchecked)
        elif isinstance(control, QLineEdit):
            control.setText(str(value))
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

    def dialog(self, current=None):
        from trama_qt.analysis_dialog import AnalysisDialog
        frame = pd.read_csv(CSV)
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

    def test_the_command_follows_outlier_screening(self):
        dialog = self.dialog()
        found = [dialog.methods.topLevelItem(group).child(row).data(0, Qt.ItemDataRole.UserRole)
                 for group in range(dialog.methods.topLevelItemCount())
                 for row in range(dialog.methods.topLevelItem(group).childCount())]
        self.assertEqual(found[found.index(OUTLIERS) + 1], METHOD)
        self.assertEqual(dialog.heading.text(), METHOD)
        checked = [dialog.controls[COLUMNS][1].item(i).text()
                   for i in range(dialog.controls[COLUMNS][1].count())
                   if dialog.controls[COLUMNS][1].item(i).checkState() == Qt.CheckState.Checked]
        self.assertEqual(checked, ["Misura", "Controllo"])
        self.assertEqual(dialog.controls[ROW_TITLES][1].currentData(), "id")
        self.assertEqual(dialog.controls[SUSPECTS][1].text(), "3")
        recipe = dialog.options()
        self.assertEqual(recipe[COLUMNS], ["Misura", "Controllo"])
        self.assertEqual(recipe[SUSPECTS], 3)
        self.assertEqual(recipe[ALPHA], 0.05)
        set_language("it")
        dialog = self.dialog()
        self.assertEqual(dialog.heading.text(), "Test ESD generalizzato di Rosner")
        self.assertEqual(dialog.rows[COLUMNS][0].text(), "Colonne")
        self.assertEqual(dialog.rows[SUSPECTS][0].text(), "Sospetti massimi")
        self.assertIn("N = 25", dialog.findChild(type(dialog.banner), "infoBanner").text())

    def test_a_bad_r_keeps_the_dialog_open_and_enter_confirms(self):
        dialog = self.dialog()
        fill(dialog, **{COLUMNS: ["Misura"], ROW_TITLES: "id", SUSPECTS: "0", ALPHA: "0.05"})
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertTrue(dialog.banner.isVisible())
        self.assertEqual(dialog.banner.objectName(), "errorBanner")
        self.assertEqual(dialog.error_field, SUSPECTS)
        fill(dialog, **{SUSPECTS: "4"})
        dialog.accept()
        self.assertEqual(dialog.result[1][SUSPECTS], 4)
        self.assertEqual(dialog.result[1][COLUMNS], ["Misura"])
        fresh = self.dialog()
        fresh.activateWindow()
        self.app.processEvents()
        QTest.keyClick(fresh.focusWidget() or fresh, Qt.Key.Key_F1)
        self.assertEqual(fresh._parent_probe.shortcuts, ["F1"])
        hint = fresh.minimumSizeHint()
        self.assertLessEqual(hint.width(), 1024)
        self.assertLessEqual(hint.height(), 768)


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

    def test_masking_edit_exclusion_navigation_and_reopen(self):
        window = self.window
        window.open_path(CSV)
        self.wait()
        title = window.selected[1]
        self.through_dialog(lambda: window.analyze(METHOD), {
            COLUMNS: ["Misura", "Controllo"], ROW_TITLES: "id", SUSPECTS: "4", ALPHA: "0.05",
        })
        self.wait()
        run = window.project.runs[-1]
        self.assertIsNone(run.calculation_error, run.calculation_error)
        summary = run.result.tables[SUMMARY].set_index("Column")
        self.assertEqual(int(summary.loc["Misura", "Flagged"]), 3)
        self.assertEqual(int(summary.loc["Controllo", "Flagged"]), 0)
        self.assertEqual(list(run.result.tables), ["Summary", "Steps", "Flagged observations"])
        self.assertIsNone(run.result.figure)
        window.show_sheet("result", 0)
        window.result_tabs.setCurrentIndex(1)
        self.app.processEvents()
        view = window.result_tabs.currentWidget()
        view.setCurrentIndex(view.model().index(0, 1))
        window.page.rosner_source_action.trigger()
        self.app.processEvents()
        self.assertEqual(window.selected, ("data", title))
        self.assertEqual(window.sheet.currentIndex().row(), 29)
        window.show_sheet("data", title)
        self.assertTrue(window.edit_cell(title, 29, 1, "0"))
        self.wait()
        edited = int(window.project.runs[0].result.tables[SUMMARY].set_index("Column").loc["Misura", "Flagged"])
        self.assertNotEqual(edited, 3)
        window.undo()
        self.wait()
        restored = int(window.project.runs[0].result.tables[SUMMARY].set_index("Column").loc["Misura", "Flagged"])
        self.assertEqual(restored, 3)
        affected = window.project.toggle_exclusion(title, [(29, 1)])
        window.refresh_runs(affected)
        self.wait()
        excluded = window.project.runs[0].result.tables[SUMMARY].set_index("Column").loc["Misura"]
        self.assertEqual(int(excluded["Discarded rows"]), 1)
        self.assertEqual(int(excluded["N"]), 29)
        window.undo()
        self.wait()
        project = Path(self.tmp.name) / "rosner.alab"
        window.project.save(project)
        raw = project.read_bytes()
        if raw[:1] == b"PK":
            import zipfile
            with zipfile.ZipFile(project) as archive:
                raw = archive.read("project.json")
        stored = json.loads(raw)["tables"][0]["analyses"][0]
        self.assertEqual(stored[0], METHOD)
        self.assertEqual(stored[1][COLUMNS], ["Misura", "Controllo"])
        self.assertEqual(stored[1][SUSPECTS], 4)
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
        reopened = other.project.runs[0]
        self.assertIsNone(reopened.calculation_error, reopened.calculation_error)
        self.assertEqual(int(reopened.result.tables[SUMMARY].set_index("Column").loc["Misura", "Flagged"]), 3)
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
