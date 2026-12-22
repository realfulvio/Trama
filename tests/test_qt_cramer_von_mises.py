"""Two-sample Cramér–von Mises in the offscreen Qt window.

Catalog place, bilingual dialog, the four packaged cases through the real window and the verifier,
step graph, full digits, Italian words, edit with undo and redo, save and reopen, 1024×768 and 1600×1000,
light and dark, Tab, Enter, Esc and F1.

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

os.environ.setdefault("XDG_CONFIG_HOME", tempfile.mkdtemp(prefix="trama-cvm-config-"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QDialog
except ImportError:
    QApplication = None

import pandas as pd

from analisi.cramer_von_mises import (
    EXACT, FIRST, INPUT, JUMPS, METHOD, P_METHOD, SECOND, SHOW_GRAPH, SUMMARY,
)
from analisi.i18n import set_language

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "cramer_von_mises"
from tests.data.cramer_von_mises import estrattore  # noqa: E402


def _app():
    app = QApplication.instance() or QApplication(["trama-cvm-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


def _frame(name):
    return pd.read_csv(DATA / f"{name}.csv")


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class CramerDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def tearDown(self):
        set_language("en")
        from trama_qt import theme
        theme.apply(self.app)

    def dialog(self, data=None, current=None):
        from trama_qt.analysis_dialog import AnalysisDialog
        dialog = AnalysisDialog(None, _frame("separati") if data is None else data,
                                current=current or (METHOD, {}))
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        return dialog

    def listed(self, dialog, query):
        dialog.query.setText(query)
        return [dialog.methods.topLevelItem(group).child(row).data(0, Qt.ItemDataRole.UserRole)
                for group in range(dialog.methods.topLevelItemCount())
                for row in range(dialog.methods.topLevelItem(group).childCount())]

    def test_place_captions_visibility_and_keyboard(self):
        dialog = self.dialog()
        everything = self.listed(dialog, "")
        self.assertEqual(everything.index(METHOD), everything.index("Anderson–Darling k-sample test") + 1)
        self.assertEqual(self.listed(dialog, "Cramér"), [METHOD])
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())], ["Data", "Inference"])
        editor = dialog.cramer_von_mises
        self.assertFalse(editor.columns[FIRST].isHidden())
        self.assertTrue(editor.columns["Response"].isHidden())
        editor.format.setCurrentIndex(editor.format.findData("Response and a group"))
        self.app.processEvents()
        self.assertTrue(editor.columns[FIRST].isHidden())
        self.assertFalse(editor.columns["Response"].isHidden())
        editor.format.setFocus()
        QTest.keyClick(editor.format, Qt.Key.Key_Tab)
        self.app.processEvents()
        self.assertIsNot(self.app.focusWidget(), editor.format)
        dialog.hide()
        from PySide6.QtWidgets import QWidget
        from trama_qt.analysis_dialog import AnalysisDialog
        host = QWidget()
        host.opened = False
        host.show_shortcuts = lambda: setattr(host, "opened", True)
        self.addCleanup(host.deleteLater)
        host.resize(900, 700)
        host.show()
        bound = AnalysisDialog(host, _frame("separati"), current=(METHOD, {}))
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
        self.assertEqual(italian.heading.text(), "Cramér–von Mises per due campioni")
        self.assertEqual([italian.tabs.tabText(i) for i in range(italian.tabs.count())], ["Dati", "Inferenza"])
        self.assertEqual(self.listed(italian, "von Mises"), [METHOD])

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
                self.assertGreaterEqual(dialog.height(), 700)

    def test_enter_accepts_a_valid_recipe(self):
        dialog = self.dialog()
        dialog.cramer_von_mises.method.setCurrentIndex(dialog.cramer_von_mises.method.findData(EXACT))
        dialog.run_button.setFocus()
        QTest.keyClick(dialog.run_button, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertIsNotNone(dialog.result, getattr(dialog.banner, "text", lambda: "")())
        self.assertEqual(dialog.result[0], METHOD)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class CramerWindowTests(unittest.TestCase):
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
        self.window.project.add_tables({name: _frame(name) for name in estrattore.NAMES})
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

    def analyse(self, sheet, show_graph=True):
        from trama_qt.analysis_dialog import AnalysisDialog

        def exec_(dialog):
            editor = dialog.cramer_von_mises
            editor.format.setCurrentIndex(editor.format.findData("Two sample columns"))
            editor.columns[FIRST].setCurrentIndex(editor.columns[FIRST].findData("A"))
            editor.columns[SECOND].setCurrentIndex(editor.columns[SECOND].findData("B"))
            editor.method.setCurrentIndex(editor.method.findData(EXACT))
            editor.graph.setChecked(show_graph)
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        self.window.open_sheet(("data", sheet))
        with mock.patch.object(AnalysisDialog, "exec", exec_):
            self.window.analyze(method=METHOD)
        self.wait()
        self.assertFalse(self.errors, self.errors)
        run = self.window.project.runs[-1]
        self.assertIsNone(run.calculation_error)
        self.assertEqual(run.method, METHOD)
        return run

    def test_window_cases_graph_undo_and_reopen(self):
        from trama_qt.window import MainWindow
        found = {}
        graphs = {}
        for name in estrattore.NAMES:
            run = self.analyse(name, show_graph=True)
            found[name] = estrattore.pack(run.result.tables[SUMMARY])
            graphs[name] = run.result.figure
        path = self.folder / "finestra.json"
        path.write_text(json.dumps(found, indent=2) + "\n", encoding="utf-8")
        import subprocess
        result = subprocess.run([sys.executable, str(DATA / "verifica.py"), str(path)],
                                capture_output=True, text=True, cwd=DATA)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        lines = [line for line in graphs["separati"].axes[0].lines if str(line.get_gid()).startswith("cvm-ecdf")]
        self.assertEqual(len(lines), 2)
        self.assertTrue(all(line.get_drawstyle() == "steps-post" for line in lines))
        self.assertIsNotNone(graphs["separati"].axes[0].findobj(lambda artist: artist.get_gid() == "cvm-jump"))

        set_language("it")
        window = self.window
        run = window.project.runs[0]
        index = 0
        window.show_sheet("result", index)
        self.app.processEvents()
        tables = run.result.tables
        window.result_tabs.setCurrentIndex(list(tables).index(SUMMARY))
        model = window.result_tabs.currentWidget().model()
        labels = [model.display_text(row, 0) for row in range(model.rowCount())]
        self.assertIn("Metodo effettivo", labels)
        self.assertEqual(model.display_text(labels.index("Metodo effettivo"), 1), "Esatto")
        t_row = labels.index("T")
        shown = model.display_text(t_row, 1).replace(",", ".")
        self.assertIn("0.6875", shown)
        window.result_tabs.setCurrentIndex(list(tables).index(JUMPS))
        self.app.processEvents()

        def statistic():
            return float(window.project.runs[index].result.tables[SUMMARY]["Value"]["T"])

        self.assertAlmostEqual(statistic(), 0.6875)
        window.open_sheet(("data", "separati"))
        # 9 crosses into the other sample, so the order — and T — actually changes. A shift that keeps every A below every B does not.
        self.assertTrue(window.edit_cell("separati", 0, 0, "9"))
        self.wait()
        self.assertNotAlmostEqual(statistic(), 0.6875)
        window.undo()
        self.wait()
        self.assertAlmostEqual(statistic(), 0.6875)
        window.undo(redo=True)
        self.wait()
        self.assertNotAlmostEqual(statistic(), 0.6875)
        window.undo()
        self.wait()
        self.assertAlmostEqual(statistic(), 0.6875)

        project = self.folder / "cvm.alab"
        window.project.save(project)
        other = self.make_window(MainWindow)
        other.error = lambda error: self.errors.append(str(error))
        other.open_path(project)
        self.wait(other)
        other.open_sheet(("result", 0))
        self.wait(other)
        for name, table in window.project.runs[index].result.tables.items():
            pd.testing.assert_frame_equal(other.project.runs[0].result.tables[name], table, obj=name)
        self.assertEqual(other.project.runs[0].options[INPUT], "Two sample columns")
        self.assertEqual(other.project.runs[0].options[P_METHOD], EXACT)
        self.assertEqual(other.project.runs[0].options[FIRST], "A")
        self.assertEqual(other.project.runs[0].options[SECOND], "B")
        self.assertEqual(self.errors, [])
        shots = os.environ.get("TRAMA_CVM_SHOTS")
        if shots:
            folder = Path(shots)
            folder.mkdir(parents=True, exist_ok=True)
            other.grab().save(str(folder / "finestra-risultato.png"))


if __name__ == "__main__":
    unittest.main()
