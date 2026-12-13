"""Classica Qt tests and regressions for exploring dendrogram branches."""

from __future__ import annotations

from copy import deepcopy
from io import BytesIO
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

import numpy as np

from analisi.i18n import active_language, set_language

try:
    from PySide6.QtCore import QEvent, QPoint, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QToolButton
except ImportError:
    QApplication = None


def _rows_csv() -> str:
    return (
        "ID,Etichetta,X\n"
        "r1,Duplicata,0\n"
        "r2,Duplicata,1\n"
        "r3,P3,7\n"
        "r4,P4,9\n"
        "r5,P5,16\n"
        "r6,P6,19\n"
    )


def _columns_csv() -> str:
    return (
        "ID,Misura 1,Misura 2,Lontana 1,Lontana 2\n"
        "r1,1,1.25,10,11\n"
        "r2,2,2.25,20,21\n"
        "r3,3,3.25,30,31\n"
        "r4,4,4.25,40,41\n"
        "r5,5,5.25,50,51\n"
        "r6,6,6.25,60,61\n"
    )


@unittest.skipIf(QApplication is None, "PySide6 unavailable")
class QtDendrogramBranchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from trama_qt import theme

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])
        theme.apply(cls.app)

    def setUp(self):
        from trama_qt.window import MainWindow

        self._lang = active_language()
        set_language("it")
        self.addCleanup(set_language, self._lang)
        self._tmp = TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.folder = Path(self._tmp.name)
        self.window = MainWindow()
        self.window.project.dirty = False
        self.window._ask = lambda *args, error=None, **kwargs: self.fail(f"calculation failed: {error}")
        self.window.error = lambda error: self.fail(f"error shown: {error}")
        self.window.resize(1200, 820)
        self.window.show()
        self.app.processEvents()
        self.addCleanup(self._close_window)

    def _close_window(self):
        for session in self.window.sessions:
            session.project.dirty = False
        self.window.close()
        self.window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def wait(self, timeout=60):
        end = time.monotonic() + timeout
        while self.window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.02)
        self.app.processEvents()
        self.assertIsNone(self.window.job, "calculation still running")

    def _click_pixels(self, canvas, px, py, *, double=False):
        ratio = canvas.device_pixel_ratio
        pos = QPoint(round(px / ratio), canvas.height() - round(py / ratio))
        click = QTest.mouseDClick if double else QTest.mouseClick
        click(canvas, Qt.MouseButton.LeftButton, pos=pos)
        self.app.processEvents()

    def _click_data(self, canvas, axes, x_data, y_data, *, double=False):
        canvas.draw()
        px, py = axes.transData.transform((x_data, y_data))
        self._click_pixels(canvas, px, py, double=double)

    def _run_hierarchy(self, title: str, options: dict) -> int:
        frame = self.window.project.tables[title].frame(mask_excluded=True)
        self.window.calculate_candidate(
            self.window.project.candidate(title, "Hierarchical clustering", options),
            frame,
            None,
        )
        self.wait()
        return len(self.window.project.runs) - 1

    def test_menu_shortcut_and_rows_workflow_duplicates_reorder_export_and_states(self):
        from analisi.dendrogram_branch import HIGHLIGHT_GID
        from analisi.figure_export import export_figure
        from analisi.hierarchical_style import snapshot_hierarchical_style
        from analisi.hierarchical_workbench import SCALE_AVAILABLE
        from analisi.leaf_order import FIELD as LEAF_ORDERING, OPTIMAL
        from analisi.row_filter import FilterCondition, MODE_ALL, NUM_GE, RowFilter
        from analisi.worksheet_column_identity import current_ids
        from trama_qt.classic_bar import MENUS
        from trama_qt.strings import qt

        window = self.window
        self.assertIn("explore_dendrogram_branch", dict(MENUS)["View"])
        action = window.actions["explore_dendrogram_branch"]
        self.assertFalse(action.isEnabled())
        self.assertEqual(action.shortcut().toString(), "Ctrl+Alt+B")

        csv_path = self.folder / "foglie-righe.csv"
        csv_path.write_text(_rows_csv(), encoding="utf-8")
        window.open_path(csv_path)
        self.wait()
        title = window.selected[1]

        options = {
            "Variables": ["X"],
            "Direction": "Rows",
            "Scale columns": "None",
            "Scale rows": "None",
            "Distance": "euclidean",
            "Linkage": "single",
            "Row cut": "Count",
            "Clusters": 3,
            "Graph output": "Dendrogram",
            "Dendrogram orientation": "Vertical",
            "Observation labels": "Etichetta",
            SCALE_AVAILABLE: True,
        }
        run_idx = self._run_hierarchy(title, options)
        run = window.project.runs[run_idx]
        recipe_before = deepcopy(run.options)
        raw_before = window.project.tables[title].raw.copy(deep=True)

        window.open_sheet(("graph", run_idx))
        self.wait()
        self.assertTrue(action.isEnabled())
        self.assertTrue(any(btn.defaultAction() is action for btn in window.page.findChildren(QToolButton)))
        canvas = run.result.figure.canvas
        ctrl = window.page.dendrogram_branch
        panel = ctrl.panel
        topo = ctrl.topologies["row"]
        dirty_before = window.project.dirty

        # Select merge at distance 1 (r1 + r2) without triggering any refit.
        seg0 = topo.segments[0]
        cross_x = 0.25 * seg0[1, 0] + 0.75 * seg0[2, 0]
        cross_y = seg0[1, 1]
        with patch("analisi.hierarchical_workbench.hierarchical", side_effect=AssertionError("unexpected refit")):
            self._click_data(canvas, topo.axes, cross_x, cross_y, double=False)
            self.assertTrue(ctrl.has_active_highlight())
            self.assertTrue(panel.isHidden())
            self.assertFalse(ctrl.banner.isHidden())

            # Open via contextual command Esplora ramo…
            action.trigger()
            self.app.processEvents()
            self.assertFalse(panel.isHidden())
            self.assertEqual(panel.current_axis, "row")
            self.assertAlmostEqual(panel.current_height, 1.0, places=9)
            self.assertEqual(panel.current_leaf_count, 2)
            self.assertEqual(panel.model.rowCount(), 2)
            self.assertEqual(
                [panel.model.data(panel.model.index(r, 1)) for r in range(2)],
                ["Duplicata", "Duplicata"],
            )
            self.assertEqual(
                [panel.model.data(panel.model.index(r, 2)) for r in range(2)],
                [qt("qt.branch_origin_row", row=1), qt("qt.branch_origin_row", row=2)],
            )

            # Export SVG & PNG while the panel is open -> zero highlight artists in export!
            svg_path = self.folder / "open-panel.svg"
            png_path = self.folder / "open-panel.png"
            export_figure(run.result.figure, svg_path, {"format": "svg", "svg_text": "text"})
            export_figure(run.result.figure, png_path, {"format": "png", "dpi": 96})
            self.assertNotIn(HIGHLIGHT_GID, svg_path.read_text(encoding="utf-8"))
            self.assertEqual(snapshot_hierarchical_style(run.result.figure), {})

            # Search keeps duplicate captions distinguishable and preserves selection.
            panel.table.selectRow(1)
            panel.table.setCurrentIndex(panel.model.index(1, 0))
            panel.search_input.setText("Duplicata")
            self.app.processEvents()
            self.assertEqual(panel.model.rowCount(), 2)
            self.assertEqual(panel.table.currentIndex().row(), 1)
            self.assertEqual(panel.selected_member().source_position, 2)

            # Show source navigates to row 2 (r2).
            self.assertTrue(panel.show_origin())
            self.assertEqual(window.selected, ("data", title))
            self.assertEqual(window.sheet.currentIndex().row(), 1)
            self.assertEqual(window.project.tables[title].raw.iloc[1]["ID"], "r2")

            # Verify sheet values, recipes, cut, and dirty flag unchanged.
            self.assertTrue(window.project.tables[title].raw.equals(raw_before))
            self.assertEqual(run.options, recipe_before)
            self.assertEqual(window.project.dirty, dirty_before)

        # Reopen graph, test Cancel/Close clears temporary selection, and leaf navigation still works.
        window.open_sheet(("graph", run_idx))
        self.wait()
        ctrl = window.page.dendrogram_branch
        panel = ctrl.panel
        topo = ctrl.topologies["row"]
        self._click_data(run.result.figure.canvas, topo.axes, cross_x, cross_y, double=True)
        self.assertFalse(panel.isHidden())
        self.assertTrue(ctrl.has_active_highlight())
        panel.close_button.click()
        self.app.processEvents()
        self.assertTrue(panel.isHidden())
        self.assertFalse(ctrl.has_active_highlight())

        # Leaf double-click still navigates directly to worksheet.
        canvas = run.result.figure.canvas
        canvas.draw()
        lx, ly = topo.axes.transData.transform((0.5, 0.0))
        self._click_pixels(canvas, lx, ly + 2, double=True)
        self.assertEqual(window.selected, ("data", title))
        self.assertEqual(window.sheet.currentIndex().row(), int(topo.leaf_order[0]))

        # Filtered source state explained via #infoBanner and button disabled.
        dataset = window.project.tables[title]
        x_id = current_ids(dataset.raw, dataset.formulas)["X"]
        window.row_filter.apply_filter(RowFilter(MODE_ALL, (FilterCondition(x_id, "X", NUM_GE, (5.0,)),)))
        window.open_sheet(("graph", run_idx))
        self.wait()
        ctrl = window.page.dendrogram_branch
        panel = ctrl.panel
        topo = ctrl.topologies["row"]
        self._click_data(run.result.figure.canvas, topo.axes, cross_x, cross_y, double=True)
        self.assertFalse(panel.show_origin_button.isEnabled())
        self.assertFalse(panel.status_banner.isHidden())
        self.assertIn("filtro", panel.status_banner.text().lower())
        self.assertFalse(panel.show_origin())
        window.show_sheet("data", title)
        window.row_filter.clear_filter()
        window.open_sheet(("graph", run_idx))
        self.wait()
        ctrl = window.page.dendrogram_branch
        panel = ctrl.panel
        topo = ctrl.topologies["row"]
        self._click_data(run.result.figure.canvas, topo.axes, cross_x, cross_y, double=True)
        self.assertTrue(panel.show_origin_button.isEnabled())
        self.assertTrue(panel.status_banner.isHidden())

        # Move r2 to row 1, recalculate, reopen equivalent node -> r2 reports current position 1!
        window.show_sheet("data", title)
        window.move_rows(1, 2, 0)
        self.wait()
        self.assertEqual(window.project.tables[title].raw.iloc[0]["ID"], "r2")
        window.open_sheet(("graph", run_idx))
        self.wait()
        ctrl = window.page.dendrogram_branch
        panel = ctrl.panel
        topo = ctrl.topologies["row"]
        merge_1 = int(np.argmin(np.abs(topo.merge_heights - 1.0)))
        seg = topo.segments[merge_1]
        self._click_data(run.result.figure.canvas, topo.axes, 0.25 * seg[1, 0] + 0.75 * seg[2, 0], seg[1, 1], double=True)
        self.assertAlmostEqual(panel.current_height, 1.0, places=9)
        r2_rows = [
            r for r in range(panel.model.rowCount())
            if window.project.tables[title].raw.iloc[panel.model.resolution_at_row(r).current_row - 1]["ID"] == "r2"
        ]
        self.assertEqual(len(r2_rows), 1)
        self.assertEqual(panel.model.resolution_at_row(r2_rows[0]).current_row, 1)

        # Delete a row while the panel is open -> panel detects deleted state and disables Mostra origine!
        r2_panel_row = r2_rows[0]
        panel.table.selectRow(r2_panel_row)
        panel.table.setCurrentIndex(panel.model.index(r2_panel_row, 0))
        window.project.delete_rows(title, [0])
        self.assertFalse(panel.show_origin())
        self.assertFalse(panel.show_origin_button.isEnabled())
        self.assertFalse(panel.status_banner.isHidden())
        self.assertEqual(panel.selected_resolution().state, "deleted")

        # Horizontal + optimal ordering + no cut keeps the exact same merge members.
        window.undo()
        self.wait()
        horiz_idx = self._run_hierarchy(
            title,
            {
                **options,
                "Dendrogram orientation": "Horizontal",
                LEAF_ORDERING: OPTIMAL,
                "Row cut": "No cut",
            },
        )
        window.open_sheet(("graph", horiz_idx))
        self.wait()
        h_ctrl = window.page.dendrogram_branch
        h_topo = h_ctrl.topologies["row"]
        m_idx = int(np.argmin(np.abs(h_topo.merge_heights - 1.0)))
        h_seg = h_topo.segments[m_idx]
        self._click_data(
            window.project.runs[horiz_idx].result.figure.canvas,
            h_topo.axes,
            h_seg[1, 0],
            0.25 * h_seg[1, 1] + 0.75 * h_seg[2, 1],
            double=True,
        )
        self.assertFalse(h_ctrl.panel.isHidden())
        self.assertEqual(h_ctrl.panel.current_leaf_count, 2)
        self.assertAlmostEqual(h_ctrl.panel.current_height, 1.0, places=9)

    def test_columns_linked_dendrogram_reorder_reopen_and_ambiguity(self):
        from analisi.analysis_chain import ResultSource
        from analisi.hierarchical_workbench import HIERARCHY_GRAPH, SCALE_AVAILABLE

        window = self.window
        csv_path = self.folder / "foglie-colonne.csv"
        csv_path.write_text(_columns_csv(), encoding="utf-8")
        window.open_path(csv_path)
        self.wait()
        title = window.selected[1]

        options = {
            "Variables": ["Misura 1", "Misura 2", "Lontana 1", "Lontana 2"],
            "Direction": "Columns",
            "Scale columns": "None",
            "Scale rows": "None",
            "Distance": "euclidean",
            "Linkage": "single",
            "Column cut": "Count",
            "Column clusters": 2,
            "Graph output": "Dendrogram",
            SCALE_AVAILABLE: True,
        }
        parent_idx = self._run_hierarchy(title, options)
        parent_run = window.project.runs[parent_idx]
        child = window.project.candidate(
            title,
            HIERARCHY_GRAPH,
            {"Graph output": "Dendrogram", "Dendrogram orientation": "Horizontal"},
            source=ResultSource(parent_run.uid, "Merges"),
        )
        window.calculate_candidate(child, window.project.input_frame(child), None)
        self.wait()
        linked_idx = len(window.project.runs) - 1

        # Reorder/insert a column before Misura 1 and verify linked dendrogram navigates by identity!
        window._apply_edit(title, lambda: window.project.insert_column(title, 1, "Nuova"))
        self.wait()

        # Save .alab and reopen to confirm topology reconstruction from current chart.
        saved = self.folder / "columns-branch.alab"
        window.project.path = saved
        self.assertTrue(window.save())
        window.open_path(saved)
        self.wait()

        window.open_sheet(("graph", linked_idx))
        self.wait()
        run = window.project.runs[linked_idx]
        ctrl = window.page.dendrogram_branch
        topo = ctrl.topologies["column"]
        seg0 = topo.segments[0]
        self._click_data(run.result.figure.canvas, topo.axes, seg0[1, 0], 0.25 * seg0[1, 1] + 0.75 * seg0[2, 1], double=True)
        panel = ctrl.panel
        self.assertFalse(panel.isHidden())
        self.assertEqual(panel.current_axis, "column")
        self.assertEqual([m.source_name for m in panel.visible_members()], ["Misura 1", "Misura 2"])
        self.assertTrue(panel.show_origin())
        self.assertEqual(window.selected, ("data", title))
        col_idx = window.sheet.currentIndex().column()
        self.assertEqual(window.project.tables[title].raw.columns[col_idx], "Misura 1")
        self.assertEqual(window.project.tables[title].raw.columns[col_idx - 1], "Nuova")

        # Click right on the T-junction -> nearby candidates shown with distance, height, and leaf count.
        window.open_sheet(("graph", linked_idx))
        self.wait()
        ctrl = window.page.dendrogram_branch
        topo = ctrl.topologies["column"]
        seg0 = topo.segments[0]
        mid_y = 0.5 * (seg0[1, 1] + seg0[2, 1])
        self._click_data(run.result.figure.canvas, topo.axes, seg0[1, 0], mid_y, double=False)
        self.assertFalse(ctrl.choices.isHidden())
        self.assertGreaterEqual(ctrl.choices.count(), 2)
        first_item = ctrl.choices.itemText(0)
        self.assertIn("px", first_item)
        self.assertIn("foglie", first_item)
        ctrl.choices.setCurrentIndex(1)
        self.app.processEvents()
        self.assertTrue(ctrl.has_active_highlight())

        # Double-click the junction -> panel opens with candidate combo visible.
        self._click_data(run.result.figure.canvas, topo.axes, seg0[1, 0], mid_y, double=True)
        self.assertFalse(ctrl.panel.isHidden())
        self.assertFalse(ctrl.panel.candidate_row.isHidden())
        self.assertGreaterEqual(ctrl.panel.candidate_combo.count(), 2)

    def test_zero_length_branch_narrow_view_and_keyboard_scroll(self):
        from analisi.hierarchical_workbench import SCALE_AVAILABLE

        window = self.window
        window.resize(740, 620)
        self.app.processEvents()
        csv_path = self.folder / "zero.csv"
        lines = ["ID,X", "z1,0", "z2,0"] + [f"p{i},{i * 3}" for i in range(3, 25)]
        csv_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        window.open_path(csv_path)
        self.wait()
        title = window.selected[1]
        run_idx = self._run_hierarchy(
            title,
            {
                "Variables": ["X"],
                "Direction": "Rows",
                "Scale columns": "None",
                "Scale rows": "None",
                "Distance": "euclidean",
                "Linkage": "single",
                "Row cut": "No cut",
                "Graph output": "Dendrogram",
                "Observation labels": "ID",
                SCALE_AVAILABLE: True,
            },
        )
        window.open_sheet(("graph", run_idx))
        self.wait()
        ctrl = window.page.dendrogram_branch
        topo = ctrl.topologies["row"]
        self.assertEqual(topo.merge_heights[0], 0.0)
        # A calculation can briefly take focus while the graph is being created.
        window.activateWindow()
        self.assertTrue(QTest.qWaitForWindowActive(window))
        ctrl.panel.open_branch(topo, topo.root_merge_index(), focus=True)
        self.app.processEvents()
        panel = ctrl.panel
        self.assertFalse(panel.isHidden())
        self.assertEqual(panel.model.rowCount(), 24)

        # Scroll and verify selection & keyboard navigation are preserved.
        panel.table.setFocus()
        panel.table.selectRow(12)
        panel.table.setCurrentIndex(panel.model.index(12, 0))
        panel.table.scrollTo(panel.model.index(20, 0))
        self.app.processEvents()
        self.assertEqual(panel.table.currentIndex().row(), 12)
        QTest.keyClick(panel.table, Qt.Key.Key_Down)
        self.app.processEvents()
        self.assertEqual(panel.table.currentIndex().row(), 13)

        # Escape closes panel and clears temporary highlight.
        QTest.keyClick(panel.table, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertTrue(panel.isHidden())
        self.assertFalse(ctrl.has_active_highlight())

        window.actions["explore_dendrogram_branch"].trigger()
        self.app.processEvents()
        self.assertTrue(panel.search_input.hasFocus())
        panel.copy_button.setFocus()
        self.app.processEvents()
        self.assertTrue(panel.copy_button.hasFocus())
        QTest.keyClick(panel.copy_button, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertTrue(panel.isHidden())
        self.assertFalse(ctrl.has_active_highlight())

    def test_linked_layout_frozen_source_non_dendrogram_and_branch_formatting(self):
        from analisi.dendrogram_branch import HIGHLIGHT_GID
        from analisi.hierarchical_style import snapshot_hierarchical_style
        from analisi.hierarchical_workbench import SCALE_AVAILABLE
        from analisi.layout_svg import export_layout_svg
        from analisi.presentation import compose_layout
        from trama_qt.hierarchical_style import HierarchicalStyleDialog

        window = self.window
        csv_path = self.folder / "foglie-righe.csv"
        csv_path.write_text(_rows_csv(), encoding="utf-8")
        window.open_path(csv_path)
        self.wait()
        title = window.selected[1]
        run_idx = self._run_hierarchy(
            title,
            {
                "Variables": ["X"],
                "Direction": "Rows",
                "Scale columns": "None",
                "Scale rows": "None",
                "Distance": "euclidean",
                "Linkage": "single",
                "Row cut": "Count",
                "Clusters": 2,
                "Graph output": "Dendrogram",
                SCALE_AVAILABLE: True,
            },
        )
        run = window.project.runs[run_idx]
        window.open_sheet(("graph", run_idx))
        self.wait()
        ctrl = window.page.dendrogram_branch
        topo = ctrl.topologies["row"]
        ctrl.panel.open_branch(topo, 0, focus=True)
        self.app.processEvents()
        self.assertTrue(ctrl.has_active_highlight())

        # Linked layout SVG and composed layout figure exclude the temporary highlight.
        layout_svg = self.folder / "layout-open.svg"
        export_layout_svg("Layout", 1, [run.result.figure], layout_svg, {"format": "svg", "svg_text": "text"})
        self.assertNotIn(HIGHLIGHT_GID, layout_svg.read_text(encoding="utf-8"))
        composed = compose_layout("Layout", 1, [run.result.figure])
        composed_svg = BytesIO()
        composed.savefig(composed_svg, format="svg")
        self.assertNotIn(HIGHLIGHT_GID.encode("ascii"), composed_svg.getvalue())

        # Existing branch formatting dialog still opens and previews cleanly.
        dialog = HierarchicalStyleDialog(window, run.result.figure, {})
        self.addCleanup(dialog.deleteLater)
        dialog.fields["row.width"][2].setText("2.5")
        dialog.preview()
        self.assertEqual(snapshot_hierarchical_style(run.result.figure)["row"]["width"], 2.5)
        dialog.reject()
        self.assertEqual(snapshot_hierarchical_style(run.result.figure), {})

        # Frozen run explains frozen state and disables Mostra origine.
        window.project.set_sheet_frozen(("graph", run_idx), True)
        ctrl.panel.refresh_source_status()
        self.assertEqual(ctrl.panel.selected_resolution().state, "frozen")
        self.assertFalse(ctrl.panel.show_origin_button.isEnabled())
        self.assertFalse(ctrl.panel.status_banner.isHidden())

        # Non-dendrogram graph (Elbow plot) disables explore_dendrogram_branch.
        elbow_idx = self._run_hierarchy(
            title,
            {
                "Variables": ["X"],
                "Direction": "Rows",
                "Scale columns": "None",
                "Scale rows": "None",
                "Distance": "euclidean",
                "Linkage": "single",
                "Row cut": "Count",
                "Clusters": 2,
                "Graph output": "Elbow plot",
                SCALE_AVAILABLE: True,
            },
        )
        window.open_sheet(("graph", elbow_idx))
        self.wait()
        self.assertFalse(window.actions["explore_dendrogram_branch"].isEnabled())
        self.assertFalse(hasattr(window.page, "dendrogram_branch"))


if __name__ == "__main__":
    unittest.main()
