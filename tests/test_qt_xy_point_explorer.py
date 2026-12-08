"""Classic Qt checks for the native XY point explorer."""

from io import BytesIO, StringIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from matplotlib.backend_bases import MouseEvent
import pandas as pd
from PySide6.QtCore import QEvent, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from analisi.worksheet_column_identity import current_ids
from analisi.xy_series import SERIES_SOURCES, XY_METHOD
from trama_qt import theme
from trama_qt.project import compute
from trama_qt.window import MainWindow


DATA = """ID,X,S1,S2
A,1,10,102
B,2,12.1234567890123,120
C,2,14,
D,3,,130
E,4,17,140
F,-1,5,95
"""


class XYPointExplorerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["xy-point-explorer", "-platform", "offscreen"])
        theme.apply(cls.app)

    def setUp(self):
        self.window = MainWindow()
        self.window.resize(1024, 768)
        self.window.show()
        self.project = self.window.project
        self.title, = self.project.add_tables({"Sorgente": pd.read_csv(StringIO(DATA))})
        self.options = {"X": "X", "Y columns": ["S1", "S2"], "Series side": {"S2": "Right"}}
        self.addCleanup(self.close_window)

    def close_window(self):
        for session in self.window.sessions:
            session.project.dirty = False
        self.window.close()
        self.window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def graph(self, options=None):
        run = self.project.candidate(self.title, XY_METHOD, options or self.options)
        self.project.add_result(run, self.calculate(run))
        self.window.show_sheet("graph", self.project.runs.index(run))
        self.app.processEvents()
        action = self.window.actions["inspect_xy_points"]
        self.assertTrue(action.isEnabled())
        self.assertIn(action, self.window.plot_tools.actions())
        action.trigger()
        self.app.processEvents()
        panel = self.window.page.xy_explorer
        self.assertFalse(panel.isHidden())
        return run, panel

    def calculate(self, run):
        return compute(run, self.project.input_frame(run), xy_sources=self.project.xy_sources_snapshot(run))

    def point(self, panel, x, y, side=0, click=False):
        canvas = panel.canvas
        px, py = canvas.figure.axes[side].transData.transform((x, y))
        name = "button_press_event" if click else "motion_notify_event"
        event = MouseEvent(name, canvas, px, py, button=1 if click else None)
        canvas.callbacks.process(name, event)

    def values(self, panel):
        return [panel.model.values(i) for i in range(panel.model.rowCount())]

    def test_exact_x_two_axes_duplicates_copy_and_open_source(self):
        _, panel = self.graph()
        before = self.project.dirty
        with patch("trama_qt.project.compute") as calculation:
            self.point(panel, 2, 120, side=1)
            self.assertEqual(self.values(panel), [
                ("S1", self.title, 2, "Y", 2., 12.1234567890123),
                ("S1", self.title, 3, "Y", 2., 14.),
                ("S2", self.title, 2, "Y2", 2., 120.),
            ])
            self.point(panel, 2, 120, side=1, click=True)
            self.point(panel, 4, 17)
            self.assertEqual(panel.x, 2.)
            panel.copy.click()
            self.assertIn("12.1234567890123", self.app.clipboard().text())
            panel.table.setCurrentIndex(panel.model.index(1, 0))
            self.assertTrue(panel.go.isEnabled(), panel.go.toolTip())
            panel.go.click()
        self.assertEqual(self.window.selected, ("data", self.title))
        cell = self.window.sheet.currentIndex()
        self.assertEqual((cell.row(), cell.column()), (2, 2))
        self.assertEqual(self.project.dirty, before)
        calculation.assert_not_called()

    def test_hidden_excluded_and_log_scale(self):
        run, panel = self.graph()
        self.point(panel, 3, 130, side=1)
        self.assertEqual(self.values(panel), [("S2", self.title, 4, "Y2", 3., 130.)])
        panel.series[1].artist.set_visible(False)
        panel.canvas.draw()
        self.point(panel, 2, 14)
        self.assertEqual([row[0] for row in self.values(panel)], ["S1", "S1"])
        self.project.tables[self.title].excluded.add((3, 3))
        run.result = self.calculate(run)
        self.window.reshow()
        panel = self.window.page.xy_explorer
        self.assertEqual(panel.model.rowCount(), 0)
        self.assertFalse(panel.isHidden())
        self.assertNotIn(3., panel.series[1].x)
        panel.canvas.figure.axes[0].set_xscale("log")
        panel.canvas.draw()
        panel.step(1)
        self.assertEqual(panel.x, 1.)

    def test_overlap_keyboard_scope_and_session_only(self):
        self.project.tables[self.title].raw.at[2, "S1"] = 12.1234567890123
        run, panel = self.graph()
        self.point(panel, 2, 12.1234567890123, click=True)
        self.assertEqual([row[2] for row in self.values(panel)], [2, 3, 2])
        self.assertTrue(panel.locked)
        panel.next.setFocus()
        QTest.keyClick(panel.next, Qt.Key.Key_Space)
        self.assertEqual(panel.x, 3.)
        QTest.keyClick(panel.next, Qt.Key.Key_Escape)
        self.assertFalse(panel.locked)
        self.assertIsNone(panel.x)

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "xy.alab"
            self.project.save(path)
            self.window.close_project()
            self.window.open_path(path)
            self.app.processEvents()
            project = self.window.project
            index = next(i for i, item in enumerate(project.runs) if item.method == XY_METHOD)
            reopened = project.runs[index]
            reopened.result = compute(reopened, project.input_frame(reopened), xy_sources=project.xy_sources_snapshot(reopened))
            self.window.show_sheet("graph", index)
            self.assertTrue(self.window.page.xy_explorer.isHidden())
            self.assertEqual(reopened.options, run.options)

    def test_linked_sheet_after_move_uses_stored_row_and_column(self):
        other, = self.project.add_tables({"Seconda": pd.DataFrame({"X": [1., 2., 3.], "S1": [30., 31., 32.]})})
        entries = []
        for i, title in enumerate((self.title, other)):
            dataset = self.project.tables[title]
            ids = current_ids(dataset.raw)
            entries.append({"id": f"s_{i}", "sheet_id": dataset.uid, "sheet_name": title,
                            "x_id": ids["X"], "x_name": "X", "y_id": ids["S1"], "y_name": "S1"})
        _, panel = self.graph({"X": "X", "Y columns": ["S1"], SERIES_SOURCES: entries})
        self.point(panel, 2, 31, click=True)
        self.assertEqual([row[1] for row in self.values(panel)], [self.title, self.title, other])
        panel.table.setCurrentIndex(panel.model.index(2, 0))
        self.assertTrue(panel.go.isEnabled(), panel.go.toolTip())
        # Keep the displayed graph snapshot and change the worksheet's row order.
        self.project.move_rows(other, 1, 2, 0)
        panel.go.click()
        self.assertEqual(self.window.selected, ("data", other))
        cell = self.window.sheet.currentIndex()
        self.assertEqual((cell.row(), cell.column()), (0, 1))

    def test_screen_cursor_does_not_change_figure_exports(self):
        run, panel = self.graph()
        reference = BytesIO()
        run.result.figure.savefig(reference, format="png")
        self.point(panel, 4, 17, click=True)
        self.assertFalse(panel.line.isHidden())
        selected = BytesIO()
        run.result.figure.savefig(selected, format="png")
        self.assertEqual(reference.getvalue(), selected.getvalue())
        with tempfile.TemporaryDirectory() as directory:
            for ext in ("svg", "pdf"):
                path = Path(directory) / f"xy.{ext}"
                run.result.figure.savefig(path)
                self.assertGreater(path.stat().st_size, 1000)

    def test_integer_precision_in_table_and_clipboard(self):
        large = 2**53 + 1
        self.project.tables[self.title].raw["S1"] = [large + 20*i for i in range(6)]
        _, panel = self.graph()
        panel.step(1)
        row = next(i for i, values in enumerate(self.values(panel)) if values[0] == "S1")
        self.assertEqual(panel.model.index(row, 5).data(), str(large + 100))
        panel.copy.click()
        self.assertIn(str(large + 100), self.app.clipboard().text())
