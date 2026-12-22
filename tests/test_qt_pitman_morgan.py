"""Pitman–Morgan in the offscreen Qt window.

Catalog place after the sign test, bilingual dialog, the packaged cases through the real window and the
verifier, the S–D line, Italian words, edit with undo and redo, save and reopen, both themes, 1024×768 and
1600×1000, Tab, Enter, Esc and F1.

The platform is offscreen. Native Windows 96 and 144 DPI are not claimed here.
"""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("XDG_CONFIG_HOME", tempfile.mkdtemp(prefix="trama-pm-config-"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QDialog
except ImportError:
    QApplication = None

import pandas as pd

from analisi.i18n import set_language
from analisi.pitman_morgan import METHOD, SHOW_GRAPH, SUMMARY, X, Y

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "pitman_morgan"
from tests.data.pitman_morgan import estrattore  # noqa: E402


def _app():
    app = QApplication.instance() or QApplication(["trama-pm-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


def _frame(name):
    return pd.read_csv(DATA / f"{name}.csv")


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class PitmanDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def tearDown(self):
        set_language("en")
        from trama_qt import theme
        theme.apply(self.app)

    def dialog(self, current=None):
        from trama_qt.analysis_dialog import AnalysisDialog
        dialog = AnalysisDialog(None, _frame("coppie"), current=current or (METHOD, {}))
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        return dialog

    def listed(self, dialog, query):
        dialog.query.setText(query)
        return [dialog.methods.topLevelItem(group).child(row).data(0, Qt.ItemDataRole.UserRole)
                for group in range(dialog.methods.topLevelItemCount())
                for row in range(dialog.methods.topLevelItem(group).childCount())]

    def test_place_captions_and_keyboard(self):
        dialog = self.dialog()
        everything = self.listed(dialog, "")
        self.assertEqual(everything.index(METHOD), everything.index("Exact sign test") + 1)
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())], ["Data", "Test"])
        editor = dialog.pitman_morgan
        editor.columns[X].setFocus()
        QTest.keyClick(editor.columns[X], Qt.Key.Key_Tab)
        self.app.processEvents()
        self.assertIsNot(self.app.focusWidget(), editor.columns[X])
        dialog.hide()
        from PySide6.QtWidgets import QWidget
        from trama_qt.analysis_dialog import AnalysisDialog
        host = QWidget()
        host.opened = False
        host.show_shortcuts = lambda: setattr(host, "opened", True)
        self.addCleanup(host.deleteLater)
        host.resize(900, 700)
        host.show()
        bound = AnalysisDialog(host, _frame("coppie"), current=(METHOD, {}))
        self.addCleanup(bound.deleteLater)
        bound.show()
        bound.activateWindow()
        bound.setFocus()
        self.app.processEvents()
        QTest.keyClick(bound, Qt.Key.Key_F1)
        self.app.processEvents()
        self.assertTrue(host.opened, "F1 did not open shortcuts")
        bound.close()
        dialog.show()
        QTest.keyClick(dialog, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertIsNone(dialog.result)
        set_language("it")
        italian = self.dialog()
        self.assertEqual(italian.heading.text(), "Varianze appaiate di Pitman–Morgan")
        self.assertEqual([italian.tabs.tabText(i) for i in range(italian.tabs.count())], ["Dati", "Test"])
        self.assertEqual(italian.pitman_morgan.alternative.currentText(), "Bilaterale")

    def test_fits_both_themes_and_both_sizes(self):
        from trama_qt import theme
        for dark in (False, True):
            theme.apply(self.app, dark=dark)
            for language in ("en", "it"):
                set_language(language)
                dialog = self.dialog()
                hint = dialog.minimumSizeHint()
                self.assertLessEqual(hint.width(), 1024, (dark, language, hint))
                self.assertLessEqual(hint.height(), 768, (dark, language, hint))
                dialog.resize(1600, 1000)
                self.app.processEvents()
                self.assertGreaterEqual(dialog.width(), 1024)

    def test_enter_accepts_a_valid_recipe(self):
        dialog = self.dialog()
        dialog.run_button.setFocus()
        QTest.keyClick(dialog.run_button, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertIsNotNone(dialog.result, dialog.banner.text())
        self.assertEqual(dialog.result[0], METHOD)
        self.assertEqual(dialog.result[1][X], "X")
        self.assertEqual(dialog.result[1][Y], "Y")


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class PitmanWindowTests(unittest.TestCase):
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
        self.window.project.add_tables({name: _frame(name) for name in ("coppie", "pari", "singolare", "costante")})
        self.window.project.dirty = False

    def tearDown(self):
        set_language("en")

    def make_window(self, factory):
        window = factory()
        window.project.dirty = False
        window.show()
        window.resize(1600, 1000)
        self.app.processEvents()

        def close():
            window.project.dirty = False
            window.close()
            self.app.processEvents()
        self.addCleanup(close)
        return window

    def wait(self, window=None, timeout=120):
        window = window or self.window
        end = time.monotonic() + timeout
        while window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.02)
        self.app.processEvents()
        self.assertIsNone(window.job, "calculation still running")

    def analyse(self, sheet, swap=False):
        from trama_qt.analysis_dialog import AnalysisDialog

        def exec_(dialog):
            editor = dialog.pitman_morgan
            editor.columns[X].setCurrentIndex(editor.columns[X].findData("Y" if swap else "X"))
            editor.columns[Y].setCurrentIndex(editor.columns[Y].findData("X" if swap else "Y"))
            editor.alternative.setCurrentIndex(editor.alternative.findData("Two-sided"))
            editor.graph.setChecked(True)
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        self.window.open_sheet(("data", sheet))
        with mock.patch.object(AnalysisDialog, "exec", exec_):
            self.window.analyze(method=METHOD)
        self.wait()
        self.assertFalse(self.errors, self.errors)
        run = self.window.project.runs[-1]
        self.assertIsNone(run.calculation_error)
        return run

    def test_window_cases_line_undo_and_reopen(self):
        from trama_qt.window import MainWindow
        found = {}
        for name, swap in estrattore.CASES:
            sheet = "coppie" if name == "scambio" else name
            run = self.analyse(sheet, swap=swap)
            found[name] = estrattore.pack(run.result.tables[SUMMARY])
        path = self.folder / "finestra.json"
        path.write_text(json.dumps(found, indent=2) + "\n", encoding="utf-8")
        import subprocess
        result = subprocess.run([sys.executable, str(DATA / "verifica.py"), str(path)],
                                capture_output=True, text=True, cwd=DATA)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        figure = self.window.project.runs[0].result.figure
        self.assertTrue(any(artist.get_gid() == "pm-line" for artist in figure.axes[0].lines))

        set_language("it")
        window = self.window
        window.show_sheet("result", 0)
        self.app.processEvents()
        tables = window.project.runs[0].result.tables
        window.result_tabs.setCurrentIndex(list(tables).index(SUMMARY))
        model = window.result_tabs.currentWidget().model()
        labels = [model.display_text(row, 0) for row in range(model.rowCount())]
        self.assertIn("p bilaterale", labels)
        shown = model.display_text(labels.index("t"), 1).replace(",", ".")
        self.assertIn("2.070994803", shown)

        def statistic():
            return float(window.project.runs[0].result.tables[SUMMARY]["Value"]["t"])

        self.assertAlmostEqual(statistic(), 2.070994803, delta=1e-9)
        window.open_sheet(("data", "coppie"))
        self.assertTrue(window.edit_cell("coppie", 0, 0, "40"))
        self.wait()
        self.assertNotAlmostEqual(statistic(), 2.070994803, delta=1e-6)
        window.undo()
        self.wait()
        self.assertAlmostEqual(statistic(), 2.070994803, delta=1e-9)
        window.undo(redo=True)
        self.wait()
        self.assertNotAlmostEqual(statistic(), 2.070994803, delta=1e-6)
        window.undo()
        self.wait()

        project = self.folder / "pitman.alab"
        window.project.save(project)
        other = self.make_window(MainWindow)
        other.error = lambda error: self.errors.append(str(error))
        other.open_path(project)
        self.wait(other)
        other.open_sheet(("result", 0))
        self.wait(other)
        for name, table in window.project.runs[0].result.tables.items():
            pd.testing.assert_frame_equal(other.project.runs[0].result.tables[name], table, obj=name)
        self.assertEqual(other.project.runs[0].options[X], "X")
        self.assertEqual(other.project.runs[0].options[Y], "Y")
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
