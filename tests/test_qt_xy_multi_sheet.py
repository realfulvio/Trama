"""Qt GUI tests for AGY-02: Format Graph Series and sources, preview, Add/Replace/Remove/Reorder, Undo/Redo."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np
import pandas as pd
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QPushButton

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from analisi.i18n import active_language, set_language
from analisi.presentation import graph_series
from analisi.xy_series import BARS, SERIES_SOURCES, STEP, XY_METHOD
from trama_qt.graph_format import GraphFormatDialog
from trama_qt.window import MainWindow


class QtXYMultiSheetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.window = MainWindow()
        self.addCleanup(self.window.close)
        self.addCleanup(setattr, self.window.project, "dirty", False)
        self.window.resize(1100, 760)
        self.window.show()
        self.app.processEvents()

    def _wait(self):
        while self.window.busy():
            self.app.processEvents()
        self.app.processEvents()

    def _seed_casi(self):
        a = self.folder / "foglio-a.csv"
        b = self.folder / "foglio-b.csv"
        pd.DataFrame({"Tempo": [0, 2, 4, 6], "Risposta": [2, 6, 10, 14]}).to_csv(a, index=False)
        pd.DataFrame({"Tempo": [1, 3, 5, 8, 9], "Risposta": [20, "", 28, 33, 37]}).to_csv(b, index=False)
        self.window.project.add_tables({"Prima": pd.read_csv(a), "Seconda": pd.read_csv(b)})
        run = self.window.project.candidate("Prima", XY_METHOD, {"X": "Tempo", "Y columns": ["Risposta"]})
        self.window.calculate_candidate(run, self.window.project.tables["Prima"].frame(mask_excluded=True), None)
        self._wait()
        return self.window.project.runs[0]

    def test_format_graph_series_and_sources_add_reorder_visibility_preview_undo_redo(self):
        self.addCleanup(set_language, active_language())
        set_language("it")
        run = self._seed_casi()
        before_figure_y = graph_series(run.result.figure.axes[0])[0].artist.get_ydata().copy()

        style, xy = self.window.project.format_inputs(run)
        dialog = GraphFormatDialog(self.window, run.result.figure.axes[0], style, xy=xy)
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        dialog.tabs.setCurrentIndex(2)
        self.app.processEvents()

        # Dialog fits desktop 1024x768 constraint and exposes "Serie e sorgenti".
        self.assertLessEqual(dialog.width(), 1024)
        self.assertLessEqual(dialog.height(), 768)
        self.assertTrue(hasattr(dialog, "xy_sources_table"))
        self.assertEqual(dialog.xy_sources_table.rowCount(), 1)
        self.assertIn("Serie e sorgenti", dialog.xy_sources_group.title())

        # Preview Cancel keeps original graph completely unchanged.
        dialog.add_xy_series_entry("Seconda", "Tempo", "Risposta")
        self.assertEqual(dialog.xy_sources_table.rowCount(), 2)
        self.assertEqual(dialog.selector.count(), 2)
        self.assertIn("Prima", dialog.selector.itemText(0))
        self.assertIn("Seconda", dialog.selector.itemText(1))
        self.assertTrue(dialog.preview())
        self.assertEqual(len(graph_series(run.result.figure.axes[0])), 1)
        dialog.reject()
        self.assertEqual(len(graph_series(run.result.figure.axes[0])), 1)

        # Reopen, Add Seconda:Risposta, Reorder up (Seconda first), style Points & Step, Apply -> 1 Undo step.
        style, xy = self.window.project.format_inputs(run)
        dialog = GraphFormatDialog(self.window, run.result.figure.axes[0], style, xy=xy)
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        dialog.tabs.setCurrentIndex(2)
        dialog.add_xy_series_entry("Seconda", "Tempo", "Risposta")
        dialog.xy_sources_table.selectRow(1)
        dialog.xy_move_up_button.click()
        self.assertIn("Seconda", dialog.selector.itemText(0))
        dialog.selector.setCurrentIndex(0)
        dialog.draw.set("Line and points")
        dialog.selector.setCurrentIndex(1)
        dialog.draw.set(STEP)
        dialog.accept()
        self.assertIsNotNone(dialog.result, dialog.banner.text())

        self.window.project.apply_format(run, dialog.result, xy_update=dialog.xy_update, xy_result=dialog.xy_result)
        self.window.show_sheet("graph", 0)
        self._wait()

        drawn = graph_series(run.result.figure.axes[0])
        self.assertEqual(len(drawn), 2)
        self.assertIn("Seconda", drawn[0].name)
        self.assertEqual(drawn[1].artist.get_drawstyle(), "steps-post")

        # Single Undo reverts multi-sheet change atomically; single Redo restores it.
        self.window.undo()
        self.assertEqual(len(graph_series(run.result.figure.axes[0])), 1)
        np.testing.assert_allclose(graph_series(run.result.figure.axes[0])[0].artist.get_ydata(), before_figure_y)
        self.window.undo(redo=True)
        self.assertEqual(len(graph_series(run.result.figure.axes[0])), 2)

    def test_replace_repairs_broken_source_and_visibility_toggles_lines(self):
        run = self._seed_casi()
        style, xy = self.window.project.format_inputs(run)
        dialog = GraphFormatDialog(self.window, run.result.figure.axes[0], style, xy=xy)
        dialog.add_xy_series_entry("Seconda", "Tempo", "Risposta")
        dialog.selector.setCurrentIndex(1)
        dialog.draw.set("Line")
        dialog.accept()
        self.window.project.apply_format(run, dialog.result, xy_update=dialog.xy_update, xy_result=dialog.xy_result)
        dialog.deleteLater()

        # Toggle visibility OFF on Line series inside Serie e sorgenti -> hidden in plot & legend!
        style, xy = self.window.project.format_inputs(run)
        dialog = GraphFormatDialog(self.window, run.result.figure.axes[0], style, xy=xy)
        dialog.set_xy_series_visible(1, False)
        dialog.accept()
        self.window.project.apply_format(run, dialog.result, xy_update=dialog.xy_update, xy_result=dialog.xy_result)
        dialog.deleteLater()
        self.assertFalse(graph_series(run.result.figure.axes[0])[1].artist.get_visible())

        # Create sheet Terza, delete Seconda -> Seconda appears broken by name, Replace repairs it onto Terza!
        self.window.project.add_tables({"Terza": pd.DataFrame({"T": [2., 4.], "R": [50., 60.]})})
        stale = self.window.project.delete_sheet(("data", "Seconda"))
        self.window.refresh_runs(stale)
        self._wait()

        style, xy = self.window.project.format_inputs(run)
        dialog = GraphFormatDialog(self.window, run.result.figure.axes[0], style, xy=xy)
        self.addCleanup(dialog.deleteLater)
        self.assertEqual(dialog.xy_sources_table.rowCount(), 2)
        dialog.replace_xy_series_entry(1, "Terza", "T", "R")
        dialog.set_xy_series_visible(1, True)
        dialog.accept()
        self.assertIsNotNone(dialog.result, dialog.banner.text())
        self.window.project.apply_format(run, dialog.result, xy_update=dialog.xy_update, xy_result=dialog.xy_result)

        drawn = graph_series(run.result.figure.axes[0])
        self.assertEqual(len(drawn), 2)
        self.assertTrue(drawn[1].artist.get_visible())
        np.testing.assert_allclose(drawn[1].artist.get_ydata(), [50.0, 60.0])


if __name__ == "__main__":
    unittest.main()
