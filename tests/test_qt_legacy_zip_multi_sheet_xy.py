"""Qt UI tests for imported multi-sheet simple XY graphs (AGY-01)."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PySide6.QtWidgets import QApplication

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from analisi.presentation import graph_series
from analisi.xy_series import XY_METHOD
from trama_qt.graph_format import GraphFormatDialog
from trama_qt.window import MainWindow
from test_legacy_zip_multi_sheet_xy import _finite_points, _write_xy_pzt


class QtLegacyZipMultiSheetXYTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.window = MainWindow()
        self.addCleanup(self.window.close)
        self.addCleanup(lambda: setattr(self.window.project, "dirty", False))
        self.window.resize(1024, 768)
        self.window.show()
        self.app.processEvents()

    def _wait(self):
        while self.window.busy():
            self.app.processEvents()
        self.app.processEvents()

    def test_imported_multi_sheet_xy_opens_editable_and_updates_on_sheet_edit(self):
        pzt = Path(self.tmp.name) / "multi.pzt"
        sheets = [
            {"uid": "S0", "fenID": 0, "title": "Prima", "table_uid": "T0", "x_uid": "X0", "y_uid": "Y0",
             "x_fen": 0, "y_fen": 1, "rows": [(0, 2), (2, 6), (4, 10), (6, 14)]},
            {"uid": "S1", "fenID": 1, "title": "Seconda", "table_uid": "T1", "x_uid": "X1", "y_uid": "Y1",
             "x_fen": 2, "y_fen": 3, "rows": [(1, 20), (3, None), (5, 28), (8, 33), (9, 37)]},
        ]
        order = [
            {"key": 1, "y_uid": "Y1", "marker": 2, "size": 4, "color": "#000000", "extents": (1.0, 9.0, 20.0, 37.0)},
            {"key": 0, "y_uid": "Y0", "marker": 1, "size": 4, "color": "#000000", "extents": (0.0, 6.0, 2.0, 14.0)},
        ]
        _write_xy_pzt(pzt, sheets, order, ansi=True)

        self.window.open_path(pzt)
        self._wait()

        run = next(r for r in self.window.project.runs if r.method == XY_METHOD)
        self.window.open_sheet(("graph", self.window.project.runs.index(run)))
        self._wait()
        self.assertIsNotNone(run.result)
        self.assertEqual(len(graph_series(run.result.figure.axes[0])), 2)

        style, xy = self.window.project.format_inputs(run)
        dialog = GraphFormatDialog(self.window, run.result.figure.axes[0], style, xy=xy)
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        self.assertEqual(dialog.xy_sources_table.rowCount(), 2)
        self.assertIn("Seconda", dialog.xy_sources_table.item(0, 1).text())
        self.assertIn("Prima", dialog.xy_sources_table.item(1, 1).text())
        dialog.reject()

        self.window._apply_edit("Seconda", lambda: self.window.project.edit_cell("Seconda", 0, 1, "41"))
        self._wait()
        self.assertEqual(_finite_points(run.result.figure.axes[0].lines[0]), [[1, 41], [5, 28], [8, 33], [9, 37]])
        self.assertEqual(_finite_points(run.result.figure.axes[0].lines[1]), [[0, 2], [2, 6], [4, 10], [6, 14]])


if __name__ == "__main__":
    unittest.main()
