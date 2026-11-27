"""Offscreen Qt tests for precise panel snapping in Classica Qt layout view."""
from dataclasses import replace
import json
from pathlib import Path
import re
import tempfile
import time
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

try:
    from PySide6.QtCore import QEvent, QPoint, Qt
    from PySide6.QtGui import QFocusEvent
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
except ImportError:  # PySide6 missing, or libEGL/libGL missing on a headless machine.
    QApplication = None

import pandas as pd

from analisi.figure_export import MM
from analisi.i18n import active_language, set_language
from analisi.layout_arrangement import PanelArrangement
from analisi.layout_panels import panel_rectangle
from analisi.presentation import Layout


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


def _screen_point(controller, x_in, y_in):
    canvas = controller.canvas
    return QPoint(round(x_in / controller.page[0] * canvas.width()),
                  round(y_in / controller.page[1] * canvas.height()))


def _panel_center(controller, index):
    left, top, right, bottom = panel_rectangle(controller.panels[index])
    return _screen_point(controller, (left + right) / 2, (top + bottom) / 2)


def _strip_svg_metadata(svg_text):
    from analisi.layout_svg import SVG
    root = ET.fromstring(svg_text)
    for parent in root.iter():
        for child in list(parent):
            if child.tag == SVG + "metadata":
                parent.remove(child)
    text = ET.tostring(root, encoding="unicode")
    seen = {}

    def canonical(match):
        token = match.group(0)
        return seen.setdefault(token, f"{token[0]}id{len(seen)}")

    return re.sub(r"\b[mcp][0-9a-f]{10}\b", canonical, text)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class QtLayoutSnapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        from trama_qt.window import MainWindow

        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.prefs_path = self.folder / "preferences.json"
        self._prefs_patch = patch("trama_qt.window.config_path", return_value=self.prefs_path)
        self._prefs_patch.start()
        self.addCleanup(self._prefs_patch.stop)
        self.addCleanup(set_language, active_language())
        set_language("it")
        self.window = MainWindow()
        self.window.project.dirty = False
        self.window.resize(1280, 800)
        self.window._ask = lambda *args, error=None, **kwargs: self.fail(f"calculation failed: {error}")
        self.window.error = lambda error: self.fail(f"error shown: {error}")
        self.window.show()
        self.addCleanup(self._close)
        self.app.processEvents()

    def _close(self):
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

    def _make_three_panel_layout(self):
        window = self.window
        table = pd.DataFrame({
            "Tempo": [1.0, 2.0, 3.0, 4.0, 5.0],
            "Controllo": [2.0, 4.0, 3.0, 5.0, 4.5],
            "Trattato": [5.0, 7.0, 6.0, 8.0, 7.5],
        })
        window.project.add_tables({"Dati": table})
        window.show_sheet("data", "Dati")
        from trama_qt.project import compute
        runs = []
        specs = (
            ("Column graph", {"Variables": ["Controllo", "Trattato"]}),
            ("XY series", {"X": "Tempo", "Y columns": ["Controllo", "Trattato"]}),
            ("Box / violin plot", {"Input": "Separate columns", "Variables": ["Controllo", "Trattato"]}),
        )
        for method, options in specs:
            run = window.project.candidate("Dati", method, options)
            res = compute(run, table)
            window.project.add_result(run, res)
            runs.append(run)
        layout = Layout(
            "Tavola 3 pannelli",
            2,
            [runs[0].reference, runs[1].reference, runs[2].reference],
            paper="A4 landscape",
            arrangement=PanelArrangement(locked=(2,), scales=((0, 0.55), (1, 0.55), (2, 0.55))),
        )
        key = window.project.put_layout(layout)
        window.project.dirty = False
        window.open_sheet(("layout", key))
        self.app.processEvents()
        return key, runs

    def test_view_menu_defaults_independent_toggles_languages_and_persistence(self):
        from trama_qt.classic_bar import MENUS
        from trama_qt.window import MainWindow

        self.assertIn("layout_snap_grid", dict(MENUS)["View"])
        self.assertIn("layout_snap_objects", dict(MENUS)["View"])
        snap_grid = self.window.actions["layout_snap_grid"]
        snap_objects = self.window.actions["layout_snap_objects"]
        self.assertTrue(snap_grid.isCheckable())
        self.assertTrue(snap_objects.isCheckable())
        self.assertFalse(snap_grid.isChecked())
        self.assertFalse(snap_objects.isChecked())
        self.assertFalse(snap_grid.isEnabled())
        self.assertFalse(snap_objects.isEnabled())
        self.assertEqual(snap_grid.text(), "Aggancia alla griglia (5 mm)")
        self.assertEqual(snap_objects.text(), "Aggancia a pannelli e pagina")
        self.assertIn("5 mm", snap_grid.toolTip())

        key, _ = self._make_three_panel_layout()
        self.assertTrue(snap_grid.isEnabled())
        self.assertTrue(snap_objects.isEnabled())
        snap_grid.trigger()
        self.assertTrue(snap_grid.isChecked())
        self.assertFalse(snap_objects.isChecked())
        self.assertFalse(self.window.project.dirty)

        # Persists as view preferences without altering project or ALAB format.
        saved = json.loads(self.prefs_path.read_text(encoding="utf-8"))
        self.assertEqual(saved["layout_snap_grid"], True)
        self.assertEqual(saved["layout_snap_objects"], False)

        # English labels in a fresh MainWindow that reloads saved view preferences.
        set_language("en")
        other = MainWindow()
        self.addCleanup(other.close)
        self.addCleanup(other.deleteLater)
        self.assertEqual(other.actions["layout_snap_grid"].text(), "Snap to grid (5 mm)")
        self.assertEqual(other.actions["layout_snap_objects"].text(), "Snap to panels and page")
        self.assertIn("5 mm", other.actions["layout_snap_grid"].toolTip())
        self.assertTrue(other.actions["layout_snap_grid"].isChecked())
        self.assertFalse(other.actions["layout_snap_objects"].isChecked())
        self.window.open_sheet(("data", "Dati"))
        self.assertFalse(snap_grid.isEnabled())
        self.window.open_sheet(("layout", key))
        self.assertTrue(snap_grid.isEnabled())

    def test_visible_grid_matches_five_mm_snap_points_at_100_and_200_zoom(self):
        from trama_qt.layout_view import _marks
        from trama_qt.window import ZOOM_LEVELS

        self._make_three_panel_layout()
        view = self.window.page.layout_view
        self.window.actions["layout_page_grid"].trigger()
        self.window.actions["layout_snap_grid"].trigger()
        self.app.processEvents()

        for zoom in (100, 200):
            self.window._set_status_zoom(ZOOM_LEVELS.index(zoom))
            self.app.processEvents()
            page = view.page_rect(view.overlay)
            visible = view.visible_page(view.overlay)
            self.assertTrue(view.overlay.snap_grid)
            marks = list(_marks(page.x(), view.pixels_per_mm, visible.left(), visible.right(), minor=5))
            self.assertTrue(marks)
            for idx, (px, mm, _) in enumerate(marks):
                self.assertEqual(mm % 5, 0)
                if idx > 0:
                    self.assertEqual(mm - marks[idx - 1][1], 5)
                self.assertAlmostEqual(px, page.x() + mm * view.pixels_per_mm, places=6)

    def test_drag_preview_guides_release_esc_undo_redo_group_locked_and_reopen(self):
        key, _ = self._make_three_panel_layout()
        window = self.window
        controller = window.page.layout_selection
        view = window.page.layout_view

        # 1. Grid snap on single panel: preview matches release and records 1 Undo step.
        window.actions["layout_snap_grid"].trigger()
        self.app.processEvents()
        p0_before = panel_rectangle(controller.panels[0])
        # Move panel 0 left/top by ~ +10.4 mm, +15.3 mm -> should snap to nearest 5 mm multiple!
        px_per_in = controller.canvas.width() / controller.page[0]
        start = _panel_center(controller, 0)
        dx_mm, dy_mm = 10.4, 15.3
        end = QPoint(round(start.x() + dx_mm / MM * px_per_in), round(start.y() + dy_mm / MM * px_per_in))

        QTest.mousePress(controller.canvas, Qt.MouseButton.LeftButton, pos=start)
        QTest.mouseMove(controller.canvas, end)
        self.app.processEvents()
        self.assertIsNotNone(view.overlay.snap_guides)
        guide_x, guide_y = view.overlay.snap_guides
        self.assertIsNotNone(guide_x)
        self.assertIsNotNone(guide_y)
        # Check preview rectangle matches snapped position before release.
        preview_rect = controller.indicators[0]
        preview_left_in = preview_rect.get_x() * controller.page[0]
        preview_top_in = (1 - (preview_rect.get_y() + preview_rect.get_height())) * controller.page[1]

        QTest.mouseRelease(controller.canvas, Qt.MouseButton.LeftButton, pos=end)
        self.app.processEvents()
        self.assertIsNone(view.overlay.snap_guides)
        p0_after = panel_rectangle(window.page.layout_selection.panels[0])
        self.assertAlmostEqual(p0_after[0], preview_left_in, places=6)
        self.assertAlmostEqual(p0_after[1], preview_top_in, places=6)
        self.assertNotAlmostEqual(p0_after[0], p0_before[0], places=4)
        self.assertTrue(window.actions["undo"].isEnabled())

        # Undo restores exact initial position in 1 step; Redo reapplies.
        window.actions["undo"].trigger()
        self.app.processEvents()
        p0_undone = panel_rectangle(window.page.layout_selection.panels[0])
        for a, b in zip(p0_undone, p0_before, strict=True):
            self.assertAlmostEqual(a, b, places=8)
        self.assertFalse(window.actions["undo"].isEnabled())
        window.actions["redo"].trigger()
        self.app.processEvents()
        p0_redone = panel_rectangle(window.page.layout_selection.panels[0])
        for a, b in zip(p0_redone, p0_after, strict=True):
            self.assertAlmostEqual(a, b, places=8)

        # 2. Esc during drag cancels without applying shift or changing undo state; new drag works.
        controller = window.page.layout_selection
        start2 = _panel_center(controller, 0)
        end2 = QPoint(start2.x() + 45, start2.y() + 25)
        QTest.mousePress(controller.canvas, Qt.MouseButton.LeftButton, pos=start2)
        QTest.mouseMove(controller.canvas, end2)
        self.app.processEvents()
        self.assertTrue(controller.dragged)
        QTest.keyClick(controller.canvas, Qt.Key.Key_Escape)
        QTest.mouseRelease(controller.canvas, Qt.MouseButton.LeftButton, pos=end2)
        self.app.processEvents()
        self.assertIsNone(window.page.layout_view.overlay.snap_guides)
        self.assertFalse(controller.dragged)
        for a, b in zip(panel_rectangle(window.page.layout_selection.panels[0]), p0_after, strict=True):
            self.assertAlmostEqual(a, b, places=8)

        # FocusOut also cancels drag cleanly.
        QTest.mousePress(controller.canvas, Qt.MouseButton.LeftButton, pos=start2)
        QTest.mouseMove(controller.canvas, end2)
        self.app.processEvents()
        QApplication.sendEvent(controller.canvas, QFocusEvent(QEvent.Type.FocusOut, Qt.FocusReason.ActiveWindowFocusReason))
        QTest.mouseRelease(controller.canvas, Qt.MouseButton.LeftButton, pos=end2)
        self.app.processEvents()
        self.assertIsNone(window.page.layout_view.overlay.snap_guides)

        # 3. Snap to locked panel (panel 2 is locked!) with snap_objects ON and snap_grid OFF.
        window.actions["layout_snap_grid"].trigger()
        window.actions["layout_snap_objects"].trigger()
        self.app.processEvents()
        controller = window.page.layout_selection
        locked_rect = panel_rectangle(controller.panels[2])
        # Locked panel itself cannot be dragged.
        locked_start = _panel_center(controller, 2)
        QTest.mousePress(controller.canvas, Qt.MouseButton.LeftButton, pos=locked_start)
        QTest.mouseMove(controller.canvas, QPoint(locked_start.x() + 30, locked_start.y()))
        QTest.mouseRelease(controller.canvas, Qt.MouseButton.LeftButton, pos=QPoint(locked_start.x() + 30, locked_start.y()))
        self.app.processEvents()
        self.assertEqual(panel_rectangle(window.page.layout_selection.panels[2]), locked_rect)

        # Drag panel 0 away first (> startDragDistance) and then near locked panel 2's left edge.
        controller = window.page.layout_selection
        p0_cur = panel_rectangle(controller.panels[0])
        target_dx_in = locked_rect[0] - p0_cur[0] + 1.5 / px_per_in
        s0 = _panel_center(controller, 0)
        away = QPoint(s0.x() + 40, s0.y() + 25)
        e0 = QPoint(round(s0.x() + target_dx_in * px_per_in), s0.y() + 25)
        QTest.mousePress(controller.canvas, Qt.MouseButton.LeftButton, pos=s0)
        QTest.mouseMove(controller.canvas, away)
        QTest.mouseMove(controller.canvas, e0)
        self.app.processEvents()
        self.assertIsNotNone(window.page.layout_view.overlay.snap_guides)
        self.assertAlmostEqual(window.page.layout_view.overlay.snap_guides[0], locked_rect[0], places=6)
        QTest.mouseRelease(controller.canvas, Qt.MouseButton.LeftButton, pos=e0)
        self.app.processEvents()
        self.assertAlmostEqual(panel_rectangle(window.page.layout_selection.panels[0])[0], locked_rect[0], places=6)

        # 4. Group panels (0, 1) and drag group as a single unit keeping relative distances.
        controller = window.page.layout_selection
        controller.select((0, 1))
        window.actions["layout_group"].trigger()
        self.app.processEvents()
        controller = window.page.layout_selection
        g0_before = panel_rectangle(controller.panels[0])
        g1_before = panel_rectangle(controller.panels[1])
        gs = _panel_center(controller, 1)
        ge = QPoint(gs.x() + 18, gs.y() - 12)
        QTest.mousePress(controller.canvas, Qt.MouseButton.LeftButton, pos=gs)
        QTest.mouseMove(controller.canvas, ge)
        QTest.mouseRelease(controller.canvas, Qt.MouseButton.LeftButton, pos=ge)
        self.app.processEvents()
        g0_after = panel_rectangle(window.page.layout_selection.panels[0])
        g1_after = panel_rectangle(window.page.layout_selection.panels[1])
        self.assertAlmostEqual(g1_after[0] - g0_after[0], g1_before[0] - g0_before[0], places=7)
        self.assertAlmostEqual(g1_after[1] - g0_after[1], g1_before[1] - g0_before[1], places=7)

        # 5. Save and reopen ALAB; verify layout integrity and linked graph recalculation.
        alab_path = self.folder / "three_panels.alab"
        expected_layout = window.project.layouts[key]
        window.project.save(alab_path)
        self.assertEqual(json.loads(alab_path.read_text(encoding="utf-8"))["version"], 8)
        window.close_project()
        window.open_path(alab_path)
        window.open_sheet(("layout", key))
        self.wait()
        self.assertEqual(window.project.layouts[key], expected_layout)
        # Edit source table cell -> linked graph runs stay connected and layout updates cleanly.
        window.show_sheet("data", "Dati")
        self.assertTrue(window.edit_cell("Dati", 0, 1, "10"))
        self.wait()
        window.open_sheet(("layout", key))
        self.app.processEvents()
        self.assertIsNotNone(window.page.layout_selection.panels[0].figure)

    def test_zoom_200_scrolled_and_dark_theme_guide_and_exports_match(self):
        import pypdfium2 as pdfium
        from PIL import Image
        from trama_qt import theme
        from trama_qt.window import ZOOM_LEVELS

        key, _ = self._make_three_panel_layout()
        window = self.window
        layout = window.project.layouts[key]

        # Export baseline with all aids hidden.
        base_png = self.folder / "base.png"
        base_svg = self.folder / "base.svg"
        base_pdf = self.folder / "base.pdf"
        for p in (base_png, base_svg, base_pdf):
            window.project.export_layout(layout, p)

        # Turn on rulers, grid, snap_grid, snap_objects, dark theme, 200% zoom, and scroll.
        self.addCleanup(lambda: theme.set_mode("light", self.app, remember=False))
        theme.set_mode("dark", self.app, remember=False)
        window.actions["layout_rulers"].trigger()
        window.actions["layout_page_grid"].trigger()
        window.actions["layout_snap_grid"].trigger()
        window.actions["layout_snap_objects"].trigger()
        window._set_status_zoom(ZOOM_LEVELS.index(200))
        self.app.processEvents()

        view = window.page.layout_view
        view.view.horizontalScrollBar().setValue(view.view.horizontalScrollBar().maximum() // 3)
        view.view.verticalScrollBar().setValue(view.view.verticalScrollBar().maximum() // 3)
        self.app.processEvents()

        controller = window.page.layout_selection
        locked_rect = panel_rectangle(controller.panels[2])
        p0_cur = panel_rectangle(controller.panels[0])
        px_per_in = controller.canvas.width() / controller.page[0]
        # Drag panel 0 away (> startDragDistance) then left edge within 3 logical pixels of locked panel 2 at 200% zoom.
        start = _panel_center(controller, 0)
        away = QPoint(start.x() + 50, start.y() + 30)
        target_dx_in = locked_rect[0] - p0_cur[0] + 3.0 / px_per_in
        end = QPoint(round(start.x() + target_dx_in * px_per_in), start.y() + 30)
        QTest.mousePress(controller.canvas, Qt.MouseButton.LeftButton, pos=start)
        QTest.mouseMove(controller.canvas, away)
        QTest.mouseMove(controller.canvas, end)
        self.app.processEvents()
        self.assertIsNotNone(view.overlay.snap_guides)
        self.assertAlmostEqual(view.overlay.snap_guides[0], locked_rect[0], places=6)

        # Overlay paints dark-theme snap guide color and never leaks into exported files.
        overlay_img = view.overlay.grab().toImage()
        guide_rgb = tuple(int(theme.DARK["snap_guide"][i:i + 2], 16) for i in (1, 3, 5))
        has_guide_color = any(
            abs(overlay_img.pixelColor(x, y).red() - guide_rgb[0]) < 25
            and abs(overlay_img.pixelColor(x, y).green() - guide_rgb[1]) < 25
            and abs(overlay_img.pixelColor(x, y).blue() - guide_rgb[2]) < 25
            for x in range(0, overlay_img.width(), 2)
            for y in range(0, overlay_img.height(), 2)
        )
        self.assertTrue(has_guide_color)

        aids_png = self.folder / "aids.png"
        aids_svg = self.folder / "aids.svg"
        aids_pdf = self.folder / "aids.pdf"
        for p in (aids_png, aids_svg, aids_pdf):
            window.project.export_layout(layout, p)

        self.assertEqual(aids_png.read_bytes(), base_png.read_bytes())
        self.assertEqual(_strip_svg_metadata(aids_svg.read_text(encoding="utf-8")),
                         _strip_svg_metadata(base_svg.read_text(encoding="utf-8")))
        with pdfium.PdfDocument(str(base_pdf)) as d1, pdfium.PdfDocument(str(aids_pdf)) as d2:
            self.assertEqual(len(d1), len(d2))
            img1 = d1[0].render(scale=2).to_pil().convert("RGB")
            img2 = d2[0].render(scale=2).to_pil().convert("RGB")
            self.assertEqual(img1.tobytes(), img2.tobytes())

        QTest.mouseRelease(controller.canvas, Qt.MouseButton.LeftButton, pos=end)
        self.app.processEvents()
        self.assertAlmostEqual(panel_rectangle(window.page.layout_selection.panels[0])[0], locked_rect[0], places=6)

    def test_multi_selection_keyboard_nudge_resize_dpr_and_graph_insertion_preserved(self):
        key, runs = self._make_three_panel_layout()
        window = self.window
        window.actions["layout_snap_grid"].trigger()
        window.actions["layout_snap_objects"].trigger()
        self.app.processEvents()

        # Multi-selection (panels 0 and 1, not grouped) drags as one unit.
        controller = window.page.layout_selection
        c0 = _panel_center(controller, 0)
        c1 = _panel_center(controller, 1)
        QTest.mouseClick(controller.canvas, Qt.MouseButton.LeftButton, pos=c0)
        QTest.mouseClick(controller.canvas, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ControlModifier, pos=c1)
        self.app.processEvents()
        self.assertEqual(controller.selected, {0, 1})
        r0_before = panel_rectangle(controller.panels[0])
        r1_before = panel_rectangle(controller.panels[1])
        end = QPoint(c0.x() + 14, c0.y() + 10)
        QTest.mousePress(controller.canvas, Qt.MouseButton.LeftButton, pos=c0)
        QTest.mouseMove(controller.canvas, end)
        QTest.mouseRelease(controller.canvas, Qt.MouseButton.LeftButton, pos=end)
        self.app.processEvents()
        r0_after = panel_rectangle(window.page.layout_selection.panels[0])
        r1_after = panel_rectangle(window.page.layout_selection.panels[1])
        self.assertAlmostEqual(r1_after[0] - r0_after[0], r1_before[0] - r0_before[0], places=7)
        self.assertAlmostEqual(r1_after[1] - r0_after[1], r1_before[1] - r0_before[1], places=7)

        # Keyboard arrow nudge moves by exact 1/72 in without snapping back to grid.
        controller = window.page.layout_selection
        controller.select((0,))
        before_key = panel_rectangle(controller.panels[0])
        QTest.keyClick(controller.canvas, Qt.Key.Key_Right)
        self.app.processEvents()
        after_key = panel_rectangle(window.page.layout_selection.panels[0])
        self.assertAlmostEqual(after_key[0] - before_key[0], 1 / 72, places=7)

        # Corner resize still scales proportionally without snapping interference.
        controller = window.page.layout_selection
        left, top, right, bottom = panel_rectangle(controller.panels[0])
        handle = _screen_point(controller, right, bottom)
        drag_to = _screen_point(controller, left + 0.8 * (right - left), top + 0.8 * (bottom - top))
        QTest.mousePress(controller.canvas, Qt.MouseButton.LeftButton, pos=handle)
        QTest.mouseMove(controller.canvas, drag_to)
        QTest.mouseRelease(controller.canvas, Qt.MouseButton.LeftButton, pos=drag_to)
        self.app.processEvents()
        resized = panel_rectangle(window.page.layout_selection.panels[0])
        self.assertLess(resized[2] - resized[0], right - left)

        # Scaled display (devicePixelRatio = 1.5): tolerance converts 6 logical px via real canvas/page ratio.
        controller = window.page.layout_selection
        with patch.object(type(controller.canvas), "device_pixel_ratio", new=1.5, create=True):
            tol = controller._snap_tolerance()
            expected_x = 6 * 1.5 * controller.page[0] / controller.canvas.figure.bbox.width
            self.assertAlmostEqual(tol[0], expected_x, places=9)

        # Graph insertion into an empty layout slot still works alongside snap modes.
        empty_layout = Layout("With empty", 2, [runs[0].reference, None], paper="A4 landscape")
        empty_key = window.project.put_layout(empty_layout)
        window.open_sheet(("layout", empty_key))
        self.app.processEvents()
        window._assign_layout_graph(empty_key, 1, runs[1].reference)
        self.app.processEvents()
        self.assertEqual(window.project.layouts[empty_key].panels[1], runs[1].reference)

        # F1 shortcut dialog and Tab focus stay functional.
        from trama_qt.shortcuts_dialog import ShortcutsDialog
        with patch.object(ShortcutsDialog, "exec", return_value=0) as mocked_exec:
            QTest.keyClick(window, Qt.Key.Key_F1)
            mocked_exec.assert_called_once()
        QTest.keyClick(window.page.layout_selection.canvas, Qt.Key.Key_Tab)


if __name__ == "__main__":
    unittest.main()
