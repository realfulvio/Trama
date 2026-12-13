"""Qt offscreen UI & DPI tests for AGY-02 LayoutDialog common legend editor."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QItemSelectionModel, Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialogButtonBox, QPushButton

from analisi.graph_legend import visible_legends
from analisi.i18n import active_language, set_language
from analisi.layout_legend import CommonLegendArtist
from trama_qt.layout_dialog import LayoutDialog
from trama_qt.window import MainWindow
from test_layout_common_legend import _build_three_panel_project


class QtLayoutCommonLegendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = MainWindow()
        self.addCleanup(self.window.close)
        self.addCleanup(lambda: setattr(self.window.project, "dirty", False))
        self.window.resize(1024, 768)
        self.window.show()
        self.app.processEvents()

    def _select_rows(self, table, *rows):
        sel = table.selectionModel()
        sel.clear()
        model = table.model()
        flags = QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows
        for row in rows:
            sel.select(model.index(row, 0), flags)

    def test_en_it_default_off_size_keyboard_tab_enter_and_f1(self):
        prev = active_language()
        self.addCleanup(set_language, prev)
        p = _build_three_panel_project()
        self.window.project = p
        layout = p.layouts[0]
        for lang, expected_title in (("en", "Layout legend"), ("it", "Legenda del layout")):
            set_language(lang)
            dlg = LayoutDialog(self.window, p.layout_candidates(layout), layout)
            self.addCleanup(dlg.deleteLater)
            dlg.show()
            dlg.activateWindow()
            # Offscreen can report an active QWindow before the shortcut target changes.
            self.app.processEvents()
            self.assertTrue(QTest.qWaitForWindowActive(dlg))
            self.assertIs(self.app.activeWindow(), dlg)
            self.assertEqual(dlg.legend_group.title(), expected_title)
            self.assertFalse(dlg.legend_enabled.isChecked())
            self.assertLessEqual(dlg.width(), 1024)
            self.assertLessEqual(dlg.height(), 768)
            for btn in dlg.findChildren(QPushButton):
                if btn.text() != dlg.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok).text():
                    self.assertFalse(btn.autoDefault())
            ok = dlg.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok)
            self.assertTrue(ok.isDefault())
            self.assertTrue(ok.autoDefault())

            called = []
            orig_shortcuts = self.window.show_shortcuts
            self.window.show_shortcuts = lambda *a: called.append(True)
            self.addCleanup(setattr, self.window, "show_shortcuts", orig_shortcuts)
            QTest.keyClick(dlg, Qt.Key.Key_F1)
            self.app.processEvents()
            self.assertEqual(called, [True])

            # Tab navigation & Enter closes dialog when valid
            QTest.keyClick(dlg.name, Qt.Key.Key_Tab)
            self.app.processEvents()
            QTest.keyClick(dlg, Qt.Key.Key_Return)
            self.assertFalse(dlg.isVisible())
            self.assertIsNotNone(dlg.result)
            self.assertIsNone(dlg.result.legend)

    def test_merge_rejects_diff_rename_reorder_remove_space_check_and_undo(self):
        prev = active_language()
        self.addCleanup(set_language, prev)
        set_language("it")
        p = _build_three_panel_project()
        self.window.project = p
        layout = p.layouts[0]
        dlg = LayoutDialog(self.window, p.layout_candidates(layout), layout)
        self.addCleanup(dlg.deleteLater)
        dlg.show()
        self.app.processEvents()

        dlg.legend_enabled.setChecked(True)
        dlg.legend_columns.setValue(2)
        self.app.processEvents()
        self.assertEqual(dlg.legend_entries_table.rowCount(), 6)
        self.assertIsNotNone(dlg.legend_preview.pixmap())

        # Differing colors cannot merge
        self._select_rows(dlg.legend_entries_table, 0, 4)
        dlg.merge_selected_legend_entries()
        self.assertTrue(dlg.problem.isVisible())
        self.assertEqual(dlg.legend_entries_table.rowCount(), 6)

        # Equivalent colors merge & rename
        self._select_rows(dlg.legend_entries_table, 0, 2)
        dlg.merge_selected_legend_entries()
        self.assertFalse(dlg.problem.isVisible())
        self.assertEqual(dlg.legend_entries_table.rowCount(), 5)
        self._select_rows(dlg.legend_entries_table, 0)
        dlg.rename_selected_legend_entry("Control A/B")
        self._select_rows(dlg.legend_entries_table, 1, 2)
        dlg.merge_selected_legend_entries()
        self.assertEqual(dlg.legend_entries_table.rowCount(), 4)
        self._select_rows(dlg.legend_entries_table, 3)
        dlg.rename_selected_legend_entry("Segnale µM · confronto $B$")

        # Narrow 1-column page with 4 wide legend columns warns and blocks OK before confirm
        dlg.columns.setCurrentText("1")
        dlg.legend_columns.setValue(4)
        self.app.processEvents()
        self.assertTrue(dlg.problem.isVisible())
        dlg.accept()
        self.assertIsNone(dlg.result)  # Rejected!

        # Restore 2 columns -> clears banner & accepts cleanly as single Undo step
        dlg.columns.setCurrentText("2")
        dlg.legend_columns.setValue(2)
        self.app.processEvents()
        self.assertFalse(dlg.problem.isVisible())
        dlg.accept()
        self.assertIsNotNone(dlg.result)
        p.put_layout(dlg.result, 0)

        fig = p.layout_figure(p.layouts[0])
        artist = next(a for a in fig.artists if isinstance(a, CommonLegendArtist))
        self.assertEqual(
            [cell.item.label for cell in artist.plan.cells],
            ["Control A/B", "Treatment", "Control", "Segnale µM · confronto $B$"],
        )

        # Undo restores default 3 panel legends cleanly
        self.assertTrue(p.undo())
        self.assertIsNone(p.layouts[0].legend)
        for r in p.runs:
            self.assertEqual(len(visible_legends(r.result.figure)), 1)

    def test_dpi_150_percent_scale_fits_and_keeps_buttons_visible(self):
        code = (
            "import os; os.environ['QT_QPA_PLATFORM']='offscreen'; "
            "from PySide6.QtWidgets import QApplication, QDialogButtonBox; "
            "from trama_qt.layout_dialog import LayoutDialog; "
            "from trama_qt.window import MainWindow; "
            "from test_layout_common_legend import _build_three_panel_project; "
            "app = QApplication([]); win = MainWindow(); p = _build_three_panel_project(); "
            "dlg = LayoutDialog(win, p.layout_candidates(p.layouts[0]), p.layouts[0]); "
            "dlg.show(); dlg.legend_enabled.setChecked(True); app.processEvents(); "
            "box = dlg.findChild(QDialogButtonBox); "
            "assert dlg.width() <= 1024 and dlg.height() <= 768, (dlg.width(), dlg.height()); "
            "assert box.isVisible() and box.geometry().bottom() <= dlg.height(); "
            "dlg.reject(); p.dirty = False; win.close()"
        )
        root = Path(__file__).resolve().parent.parent
        env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "QT_SCALE_FACTOR": "1.5",
               "PYTHONPATH": os.pathsep.join((str(root), str(root / "tests")))}
        res = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)


if __name__ == "__main__":
    unittest.main()
