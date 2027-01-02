"""Pointer drawing on the Qt graph canvas, driven with real mouse and key events (offscreen).

A rectangle already stored in the fixture must survive untouched; new shapes, moves, resizes, the clipboard,
Undo/Redo of one graph, sheet changes, export and reopening all go through the widgets a person would use.
"""
from copy import deepcopy
import json
from pathlib import Path
import re
import shutil
import tempfile
import time
import unittest
from unittest import mock

try:
    from PySide6.QtCore import QEvent, QPoint, Qt
    from PySide6.QtGui import QFocusEvent
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
except ImportError:  # PySide6 missing, or libEGL/libGL missing on a headless machine.
    QApplication = None

import numpy as np

from analisi.graph_shapes import SHAPES
from analisi.i18n import tr
from analisi.shape_clipboard import dump_shape

FIXTURE = Path(__file__).resolve().parent / "data" / "qt_canvas" / "grafico.alab"
HANDLE = (0x17, 0x66, 0x76)  # Selection handle edge colour of the shared controller.


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-canvas-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class QtCanvasTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        from analisi.i18n import set_language
        from trama_qt.window import MainWindow
        set_language("en")
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.path = self.folder / "grafico.alab"
        shutil.copy(FIXTURE, self.path)
        self.window = MainWindow()
        self.errors = []
        self.window.error = lambda error: self.errors.append(str(error))
        self.window.resize(1000, 700)
        self.window.show()
        self.addCleanup(self._close)
        self.window.open_path(self.path)
        self.window.open_sheet(("graph", 0))
        self.wait()
        self.window.project.dirty = False

    def _close(self):
        for session in self.window.sessions:
            session.project.dirty = False
        self.window.close()
        self.window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def wait(self, timeout=60):
        """Until no calculation runs, also after the events a finished one queues (a refresh can follow an edit)."""
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            QTest.qWait(30)
            if self.window.job is None:
                QTest.qWait(30)
                if self.window.job is None:
                    return
        self.fail("calculation still running")

    # -- helpers ---------------------------------------------------------------------------------------
    @property
    def graph(self):
        return self.window.project.runs[0]

    @property
    def canvas(self):
        canvas, = self.window.page.canvases
        return canvas

    @property
    def shapes(self):
        return deepcopy((self.graph.style or {}).get(SHAPES, []))

    def point(self, fraction):
        x, y = self.graph.result.figure.axes[0].transAxes.transform(fraction)
        ratio = self.canvas.device_pixel_ratio
        return QPoint(round(x / ratio), self.canvas.height() - round(y / ratio))

    def tool(self, name):
        self.window.actions[f"draw_{name}"].trigger()
        self.app.processEvents()

    def drag(self, start, end, *, modifier=Qt.KeyboardModifier.NoModifier, steps=40):
        canvas = self.canvas
        QTest.mousePress(canvas, Qt.MouseButton.LeftButton, modifier, self.point(start))
        QTest.mouseMove(canvas, self.point(end), steps)
        QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton, modifier, self.point(end))
        self.app.processEvents()

    def press_move(self, start, end):
        QTest.mousePress(self.canvas, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, self.point(start))
        QTest.mouseMove(self.canvas, self.point(end), 40)
        self.app.processEvents()

    def draw_rectangle(self, start=(.55, .52), end=(.83, .79)):
        self.tool("rectangle")
        self.drag(start, end)
        return self.shapes[-1]

    def click(self, fraction):
        self.drag(fraction, fraction, steps=-1)

    def drawn_ids(self):
        axes = self.graph.result.figure.axes[0]
        return [str(a.get_gid()).removeprefix("tramastat-shape-") for a in getattr(axes, "_tramastat_shapes", ())]

    def svg_ids(self, path):
        return re.findall(r'id="tramastat-shape-([0-9a-f-]+)"', Path(path).read_text(encoding="utf-8"))

    def export_to(self, name):
        path = self.folder / name
        chosen = {"svg": "SVG (*.svg)", "pdf": "PDF (*.pdf)", "png": "PNG (*.png)"}[path.suffix[1:]]
        with mock.patch("trama_qt.window.QFileDialog.getSaveFileName", return_value=(str(path), chosen)):
            self.window.export()
        self.assertEqual(self.errors, [])
        self.assertTrue(path.exists() and path.stat().st_size > 0)
        return path

    # -- creation ------------------------------------------------------------------------------------
    def test_drawing_a_rectangle_adds_one_shape_and_keeps_the_stored_one(self):
        original, = self.shapes
        new = self.draw_rectangle()
        self.assertEqual(self.errors, [])
        self.assertEqual(len(self.shapes), 2)
        self.assertEqual(self.shapes[0], original)
        self.assertNotEqual(new["id"], original["id"])
        self.assertEqual((new["kind"], new["units"]), ("rectangle", "axes"))
        for pair, wanted in zip(new["points"], ((.55, .52), (.83, .79)), strict=True):
            self.assertTrue(np.allclose(pair, wanted, atol=.035), pair)
        self.assertTrue(self.window.project.dirty)
        self.assertEqual(self.window.project.tables["Misure"].graph_styles[0][SHAPES], self.shapes)
        self.window.actions["undo"].trigger()
        self.assertEqual(self.shapes, [original])
        self.assertEqual(self.drawn_ids(), [original["id"]])
        self.assertFalse(self.window.project.runs[1].style)

    def test_every_tool_draws_its_kind(self):
        for name, kind in (("line", "line"), ("arrow", "line"), ("rectangle", "rectangle"), ("ellipse", "ellipse")):
            with self.subTest(tool=name):
                self.tool(name)
                self.drag((.2, .6), (.5, .9))
                self.assertEqual(self.shapes[-1]["kind"], kind)
                if name == "arrow":
                    self.assertEqual(self.shapes[-1]["arrow_heads"], "end")
        self.assertEqual(len(self.shapes), 5)
        self.assertEqual(len(set(s["id"] for s in self.shapes)), 5)

    def test_a_tool_returns_to_select_after_one_shape_but_shift_keeps_it(self):
        self.tool("rectangle")
        self.drag((.5, .5), (.7, .7))
        self.assertTrue(self.window.actions["draw_select"].isChecked())
        self.tool("line")
        self.drag((.5, .5), (.7, .7), modifier=Qt.KeyboardModifier.ShiftModifier)
        self.assertTrue(self.window.actions["draw_line"].isChecked())

    def test_a_click_without_a_drag_and_a_drag_outside_commit_nothing(self):
        before = self.shapes
        self.tool("rectangle")
        self.click((.5, .5))
        self.drag((.5, .5), (1.4, .7))
        self.assertEqual(self.shapes, before)
        self.assertFalse(self.window.project.dirty)
        self.assertFalse(self.window.project.runs[0].shape_history.changes)
        self.assertEqual(self.drawn_ids(), [before[0]["id"]])

    def test_ctrl_makes_a_square_from_the_real_modifier(self):
        self.tool("rectangle")
        self.drag((.5, .3), (.7, .9), modifier=Qt.KeyboardModifier.ControlModifier)
        axes = self.graph.result.figure.axes[0]
        pixels = axes.transAxes.transform(self.shapes[-1]["points"])
        self.assertAlmostEqual(abs(pixels[1, 0] - pixels[0, 0]), abs(pixels[1, 1] - pixels[0, 1]), delta=1.5)

    # -- select, move, resize --------------------------------------------------------------------------
    def test_moving_keeps_identity_unit_and_style(self):
        original, = self.shapes
        self.tool("select")
        self.drag((.27, .23), (.47, .43))
        moved, = self.shapes
        self.assertEqual(moved["id"], original["id"])
        for key in ("kind", "units", "stroke", "width", "fill", "alpha", "layer", "hatch", "hatch_color"):
            self.assertEqual(moved[key], original[key], key)
        self.assertTrue(np.allclose(np.array(moved["points"]) - original["points"], .2, atol=.04))
        self.assertEqual(len(self.window.project.runs[0].shape_history.changes), 1)

    def test_resizing_from_a_corner_moves_only_that_corner(self):
        original, = self.shapes
        self.tool("select")
        self.click((.27, .23))
        self.assertEqual(self.errors, [])
        self.drag((.40, .32), (.55, .50))
        resized, = self.shapes
        self.assertEqual(resized["points"][0], original["points"][0])
        self.assertTrue(np.allclose(resized["points"][1], (.55, .50), atol=.035))
        self.assertEqual(resized["id"], original["id"])

    def test_each_drag_is_one_undo_step_in_order(self):
        original, = self.shapes
        self.tool("select")
        self.drag((.27, .23), (.37, .33))
        first = self.shapes
        self.drag((.37, .33), (.47, .43))
        second = self.shapes
        self.assertNotEqual(first, second)
        self.window.actions["undo"].trigger()
        self.assertEqual(self.shapes, first)
        self.window.actions["undo"].trigger()
        self.assertEqual(self.shapes, [original])
        self.assertFalse(self.window.actions["undo"].isEnabled())
        self.window.actions["redo"].trigger()
        self.window.actions["redo"].trigger()
        self.assertEqual(self.shapes, second)
        self.assertEqual(self.drawn_ids(), [original["id"]])

    def test_nudge_from_the_menu_targets_the_shape_and_respects_cancel(self):
        from PySide6.QtCore import QTimer

        w = self.window
        action = w.actions["nudge"]
        self.assertIn(action, w.command_menus["Arrange"].actions())
        self.assertEqual(action.text(), "Nudge…")
        self.assertTrue(action.isEnabled())
        original = self.shapes
        seen = []

        help_requests = []
        w.show_shortcuts = lambda: help_requests.append(True)

        def respond(key):
            box = self.app.activeModalWidget()
            seen.append(box.text())
            QTest.keyClick(box, Qt.Key.Key_F1)
            QTest.keyClick(box, key)

        QTimer.singleShot(30, lambda: respond(Qt.Key.Key_Escape))
        action.trigger()
        self.assertIsNone(w.drawing.controller.mode)
        for select in (True, False):
            w.navigator.setFocus()
            QTimer.singleShot(30, lambda: respond(Qt.Key.Key_Return))
            action.trigger()
            self.app.processEvents()
            self.assertEqual(w.drawing.controller.mode, "select")
            self.assertIs(w.focusWidget(), self.canvas)
            if select:
                self.click((.27, .23))
            self.assertEqual(w.drawing.controller.selected, original[0]["id"])
        self.assertEqual(len(seen), 3)
        self.assertEqual(len(help_requests), 3)
        self.assertIn("Ctrl", seen[-1])
        self.assertEqual(self.shapes, original)
        self.assertFalse(w.project.dirty)
        QTest.keyClick(w.focusWidget(), Qt.Key.Key_Down)
        self.assertNotEqual(self.shapes, original)
        w.actions["undo"].trigger()
        self.assertEqual(self.shapes, original)

    def test_the_arrow_keys_nudge_one_pixel_and_ctrl_ten_in_one_step_each(self):
        self.tool("select")
        self.click((.27, .23))
        before = self.shapes[0]
        QTest.keyClick(self.canvas, Qt.Key.Key_Right)
        QTest.keyClick(self.canvas, Qt.Key.Key_Right, Qt.KeyboardModifier.ControlModifier)
        axes = self.graph.result.figure.axes[0]
        moved = axes.transAxes.transform(self.shapes[0]["points"]) - axes.transAxes.transform(before["points"])
        self.assertTrue(np.allclose(moved[:, 0], 11 * self.canvas.device_pixel_ratio, atol=.6), moved)
        self.assertEqual(len(self.graph.shape_history.changes), 2)

    def toggle_shape(self, point, modifier=Qt.KeyboardModifier.ControlModifier):
        QTest.mouseClick(self.canvas, Qt.MouseButton.LeftButton, modifier, self.point(point))
        self.app.processEvents()

    def test_graph_arrange_dialog_coordinates_are_lossless_even_with_very_close_endpoints(self):
        from trama_qt.shapes import ShapeEditor, describe_shape

        record = self.shapes[0]
        record.update(points=[[.1234567890123456, .251234567890123], [.1234567890123457, .61]],
                      width=1.23456789012345, alpha=.98765432109876)
        editor = ShapeEditor(self.window, self.graph.result.figure.axes[0], record)
        self.addCleanup(editor.deleteLater)
        self.assertEqual(editor.read_record(), record)
        self.assertIn("0.1234567890123456", describe_shape(record)[-1])
        editor.fields["width"].setText("1,125")
        self.assertEqual(editor.read_record(), dict(record, width=1.125))

    def test_graph_arrange_dialog_keeps_selection_and_returns_focus_after_cancel(self):
        from trama_qt.shape_arrange import ArrangeShapesDialog

        self.draw_rectangle()
        self.toggle_shape((.27, .23))
        original = self.shapes
        captured = []

        def inspect(dialog):
            captured.append(dialog.selection())
            dialog.reject()
            return dialog.result()

        with mock.patch.object(ArrangeShapesDialog, "exec", inspect):
            self.window.actions["arrange_shapes"].trigger()
        self.assertEqual(captured, [[r["id"] for r in original]])
        self.assertEqual(self.shapes, original)
        self.assertEqual(len(self.window.drawing.selection().objects), 2)
        self.assertEqual(len(self.graph.shape_history.changes), 1)

    def test_graph_arrange_dialog_dismissal_releases_widgets_and_stale_changes_are_ignored(self):
        from trama_qt.shapes import ShapeEditor

        self.tool("select")
        self.click((.27, .23))
        key = self.shapes[0]["id"]
        drawing = self.window.drawing

        def apply_after_change(dialog):
            dialog.fields["width"].setText("5")
            drawing.change(key, "lock")
            dialog.accept()
            return ShapeEditor.DialogCode.Accepted

        before = self.shapes[0]
        with mock.patch.object(ShapeEditor, "exec", apply_after_change):
            self.assertFalse(drawing.edit(key))
        self.assertEqual(self.shapes, [dict(before, locked=True)])
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.assertEqual(self.window.findChildren(ShapeEditor), [])

    def test_graph_arrange_dialog_enter_confirms_and_f1_is_scoped(self):
        from PySide6.QtWidgets import QPushButton
        from trama_qt.shape_arrange import ArrangeShapesDialog
        from trama_qt.shapes import ShapeEditor

        w, records = self.window, self.shapes
        axes = self.graph.result.figure.axes[0]
        seen = []
        w.show_shortcuts = lambda: seen.append(True)
        for dialog in (ShapeEditor(w, axes, records[0]),
                       ArrangeShapesDialog(w, axes, records, preview=lambda candidate: None)):
            self.addCleanup(dialog.deleteLater)
            dialog.show()
            dialog.activateWindow()
            QTest.qWait(40)
            focus = dialog.fields["x1"] if isinstance(dialog, ShapeEditor) else dialog.shapes
            focus.setFocus()
            QTest.keyClick(focus, Qt.Key.Key_F1)
            self.assertTrue(seen)
            seen.clear()
            QTest.keyClick(focus, Qt.Key.Key_Tab)
            self.assertFalse(focus.hasFocus())
            self.assertEqual(sum(b.isDefault() for b in dialog.findChildren(QPushButton)), 1)
            self.assertFalse(any(b.autoDefault() and not b.isDefault() for b in dialog.findChildren(QPushButton)))
            focus.setFocus()
            QTest.keyClick(focus, Qt.Key.Key_Return)
            self.assertFalse(dialog.isVisible())
            self.assertIsNotNone(dialog.result if isinstance(dialog, ShapeEditor) else dialog.result_records)

    def test_graph_arrange_dialog_reopening_the_list_and_f1_leaves_no_hidden_windows(self):
        from trama_qt.shapes import GraphShapesDialog, ShapeEditor
        from trama_qt.shortcuts_dialog import ShortcutsDialog

        w = self.window
        seen = []

        def inspect(dialog):
            seen.append(True)
            dialog.show()
            dialog.add()
            dialog.edit()
            self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            seen.append(len(dialog.findChildren(ShapeEditor)))
            dialog.reject()
            return GraphShapesDialog.DialogCode.Rejected

        with mock.patch.object(ShortcutsDialog, "exec", lambda d: d.reject()), \
                mock.patch.object(GraphShapesDialog, "exec", inspect), \
                mock.patch.object(ShapeEditor, "exec", lambda d: d.reject()):
            for _ in range(3):
                w.show_shortcuts()
                w.actions["shapes"].trigger()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.assertEqual(seen, [True, 0] * 3)
        self.assertEqual(w.findChildren(GraphShapesDialog), [])
        self.assertEqual(w.findChildren(ShortcutsDialog), [])

    def test_graph_arrange_dialog_list_does_not_replace_a_change_after_opening(self):
        from trama_qt.shapes import GraphShapesDialog

        before = self.shapes[0]

        def competing_edit(dialog):
            dialog.duplicate()
            self.window.drawing.change(before["id"], "lock")
            dialog.accept()
            return GraphShapesDialog.DialogCode.Accepted

        with mock.patch.object(GraphShapesDialog, "exec", competing_edit):
            self.window.actions["shapes"].trigger()
        self.assertEqual(self.shapes, [dict(before, locked=True)])

    def test_graph_arrange_selection_right_click_keeps_set_and_targets_only_the_hit_elsewhere(self):
        drawing = self.window.drawing
        self.draw_rectangle((.41, .5), (.51, .6))
        self.draw_rectangle((.77, .77), (.91, .88))
        self.toggle_shape((.41, .55))
        captured = []
        drawing.popup = lambda menu, point: captured.append(menu)
        before = self.shapes
        right = Qt.MouseButton.RightButton
        QTest.mouseClick(self.canvas, right, Qt.KeyboardModifier.NoModifier, self.point((.41, .55)))
        menu, = captured
        self.addCleanup(menu.deleteLater)
        self.assertEqual(len(drawing.selection().objects), 2)
        self.assertEqual(self.shapes, before)
        self.assertIn(self.window.actions["layout_group"], menu.actions())
        self.assertIn(self.window.actions["layout_align_edges"], menu.actions())
        self.window.actions["layout_group"].trigger()
        self.assertEqual(self.shapes[1]["group"], self.shapes[2]["group"])
        self.assertEqual(self.shapes[0], before[0])
        QTest.mouseClick(self.canvas, right, Qt.KeyboardModifier.NoModifier, self.point((.27, .23)))
        self.addCleanup(captured[-1].deleteLater)
        self.assertEqual(drawing.selection().ids, (before[0]["id"],))
        self.assertNotIn(self.window.actions["layout_group"], captured[-1].actions())

    def test_graph_arrange_selection_select_all_honours_locks_and_esc_releases_shortcuts(self):
        self.draw_rectangle()
        a = self.window.actions
        a["layout_lock"].trigger()
        self.click((.27, .23))
        before = self.shapes
        QTest.keyClick(self.canvas, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
        selection = self.window.drawing.selection()
        self.assertEqual(len(selection.objects), 2)
        self.assertTrue(selection.locked)
        self.assertFalse(a["layout_group"].isEnabled())
        self.assertFalse(a["shape_cut"].isEnabled())
        self.assertTrue(a["shape_copy"].isEnabled())
        QTest.keyClick(self.canvas, Qt.Key.Key_Delete)
        self.assertEqual(self.shapes, before)
        self.drag((.27, .23), (.31, .29))
        self.assertEqual(self.shapes, before)
        QTest.keyClick(self.canvas, Qt.Key.Key_Escape)
        self.assertFalse(self.window.drawing.selection())
        self.assertEqual(a["new_graph"].shortcut().toString(), "Ctrl+G")

    def test_graph_arrange_selection_rejects_malformed_clipboard_without_deleting_anything(self):
        from analisi.shape_clipboard import MAX_TEXT
        from trama_qt.drawing_selection import dump_selection

        self.draw_rectangle()
        self.toggle_shape((.27, .23))
        original = self.shapes
        text = dump_selection(original)
        prefix, first, second = text.split("\n")
        for bad in (text[:-1], text + "\n", text[:text.rfind("\n")], text + " " * MAX_TEXT,
                    "\n".join([prefix, first, first]), "\n".join([prefix, first, "garbage", second])):
            self.app.clipboard().setText(bad)
            self.assertFalse(self.window.drawing.clipboard_action("paste"))
            self.assertEqual(self.shapes, original)
            self.assertEqual(len(self.graph.shape_history.changes), 1)
            self.assertEqual(self.errors.pop(), tr("shape.clipboard.invalid"))

    def test_graph_arrange_selection_keeps_groups_and_locked_state_on_reopen(self):
        self.draw_rectangle()
        self.toggle_shape((.27, .23))
        w = self.window
        w.actions["layout_group"].trigger()
        w.actions["layout_lock"].trigger()
        expected = self.shapes
        self.assertTrue(all(r["locked"] for r in expected))
        self.assertEqual(len(set(r["group"] for r in expected)), 1)
        self.assertTrue(w.save())
        self.assertTrue(w.close_project())
        w.open_path(self.path)
        w.open_sheet(("graph", 0))
        self.wait()
        self.assertEqual(self.shapes, expected)
        self.assertIsNone(w.drawing.selection())
        self.assertFalse(w.actions["layout_group"].isEnabled())
        self.tool("select")
        self.click((.27, .23))
        self.assertFalse(w.actions["layout_duplicate"].isEnabled())
        w.actions["layout_lock"].trigger()
        self.assertTrue(w.actions["layout_ungroup"].isEnabled())
        self.assertEqual(self.errors, [])

    def test_graph_arrange_refresh_preserves_cut_state_and_blocks_frozen_canvas_keys(self):
        w = self.window
        self.tool("select")
        self.click((.27, .23))
        w.actions["layout_lock"].trigger()
        w.update_actions()
        self.assertFalse(w.actions["shape_cut"].isEnabled())
        w.actions["layout_lock"].trigger()
        self.assertTrue(w.actions["shape_cut"].isEnabled())
        before = self.shapes
        with mock.patch.object(w.project, "frozen", return_value=True):
            QTest.keyClick(self.canvas, Qt.Key.Key_Left)
            self.assertEqual(self.shapes, before)
            QTest.keyClick(self.canvas, Qt.Key.Key_Delete)
            self.assertEqual(self.shapes, before)
            self.assertIsNone(w.drawing.selection())

    def test_graph_arrange_refresh_highlights_each_selected_object_on_screen_only(self):
        from trama_qt import theme

        self.draw_rectangle()
        self.toggle_shape((.27, .23))
        self.canvas.draw()
        rgba = np.asarray(self.canvas.buffer_rgba())
        accent = theme.color("accent_dark").getRgb()[:3]
        axes = self.graph.result.figure.axes[0]
        for record in self.shapes:
            points = axes.transAxes.transform(record["points"])
            x = round(points[:, 0].mean())
            y = rgba.shape[0] - round(points[1, 1])
            patch = rgba[y - 4:y + 5, x - 5:x + 6, :3].astype(int)
            self.assertGreater((np.abs(patch - accent).max(axis=2) < 10).sum(), 3)
        svg = self.export_to("multi-selection.svg")
        self.assertNotIn(theme.color("accent_dark").name(), svg.read_text(encoding="utf-8").lower())
        self.assertEqual(sorted(self.svg_ids(svg)), sorted(r["id"] for r in self.shapes))

    def test_graph_arrange_readability_tab_leaves_read_only_rows_and_coordinates_are_visible(self):
        from trama_qt.shapes import GraphShapesDialog

        record = self.draw_rectangle()
        dialog = GraphShapesDialog(self.window, self.graph.result.figure.axes[0], self.shapes)
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        dialog.activateWindow()
        table = dialog.table
        table.setFocus()
        QTest.qWait(30)
        QTest.keyClick(table, Qt.Key.Key_Tab)
        self.assertIs(dialog.focusWidget(), dialog.buttons["add"])
        QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_Backtab)
        self.assertIs(dialog.focusWidget(), table)
        cell = table.item(1, 3)
        text = cell.text()
        for point in record["points"]:
            for number in point:
                self.assertIn(str(number), text)
        rect = table.visualItemRect(cell)
        metrics = table.fontMetrics()
        self.assertLessEqual(max(map(metrics.horizontalAdvance, text.splitlines())) + 6, rect.width())
        self.assertGreaterEqual(rect.height(), metrics.height() * len(text.splitlines()))
        dialog.close()

    def test_graph_arrange_readability_list_fits_and_editor_does_not_leave_a_large_gap(self):
        from PySide6.QtWidgets import QGroupBox
        from trama_qt.shapes import ShapeEditor
        from trama_qt.shape_arrange import ArrangeShapesDialog

        record = self.draw_rectangle()
        axes = self.graph.result.figure.axes[0]
        editor = ShapeEditor(self.window, axes, record)
        self.addCleanup(editor.deleteLater)
        editor.show()
        self.app.processEvents()
        kind = editor.fields["kind"]
        after = min(box.mapTo(editor, box.rect().topLeft()).y() for box in editor.findChildren(QGroupBox))
        gap = after - kind.mapTo(editor, kind.rect().bottomLeft()).y()
        self.assertLessEqual(gap, 2 * editor.fontMetrics().height())
        editor.close()
        dialog = ArrangeShapesDialog(self.window, axes, self.shapes, preview=lambda candidate: None)
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        QTest.qWait(40)
        view = dialog.shapes
        self.assertEqual(view.horizontalScrollBar().maximum(), 0)
        self.assertGreaterEqual(view.sizeHintForRow(1), view.fontMetrics().height() * 2)
        for point in record["points"]:
            for value in point:
                self.assertIn(str(value), view.item(1).text())
        dialog.close()

    def test_graph_arrange_menu_targets_the_selection_and_restores_global_shortcuts(self):
        w = self.window
        self.tool("select")
        self.click((.27, .23))
        a = w.actions
        for key in ("layout_lock", "layout_duplicate", "layout_front", "layout_back", "layout_position",
                    "layout_center_page"):
            self.assertTrue(a[key].isEnabled(), key)
            self.assertNotIn("panel", a[key].text().lower())
        self.assertFalse(a["layout_group"].isEnabled())
        self.assertTrue(a["new_graph"].shortcut().isEmpty())
        original = self.shapes
        a["layout_lock"].trigger()
        self.assertTrue(self.shapes[0]["locked"])
        self.assertIn("Unlock", a["layout_lock"].text())
        for key in ("layout_duplicate", "layout_back", "layout_position", "layout_center_page", "nudge"):
            self.assertFalse(a[key].isEnabled(), key)
        a["layout_lock"].trigger()
        self.assertEqual(self.shapes, original)
        QTest.keyClick(self.canvas, Qt.Key.Key_D, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(len(self.shapes), 2)
        self.assertNotEqual(self.shapes[0]["id"], self.shapes[1]["id"])
        a["layout_back"].trigger()
        self.assertEqual(self.shapes[0]["layer"], "below")
        a["layout_front"].trigger()
        self.assertTrue(all(r["layer"] == "above" for r in self.shapes))
        self.click((.95, .95))
        self.assertFalse(a["layout_duplicate"].isEnabled())
        self.assertEqual(a["new_graph"].shortcut().toString(), "Ctrl+G")
        self.assertEqual(a["gallery"].shortcut().toString(), "Ctrl+Shift+G")
        self.assertEqual(self.errors, [])

    def test_graph_arrange_ctrl_shift_click_group_and_ungroup_without_opening_a_graph(self):
        w = self.window
        a = w.actions
        self.draw_rectangle()
        original = self.shapes
        self.toggle_shape((.27, .23))
        self.assertTrue(a["layout_group"].isEnabled())
        self.assertFalse(a["layout_distribute"].isEnabled())
        self.toggle_shape((.27, .23), Qt.KeyboardModifier.ShiftModifier)
        self.assertFalse(a["layout_group"].isEnabled())
        self.toggle_shape((.27, .23), Qt.KeyboardModifier.ShiftModifier)
        self.assertTrue(a["layout_group"].isEnabled())
        self.assertEqual(self.shapes, original)
        QTest.keyClick(self.canvas, Qt.Key.Key_G, Qt.KeyboardModifier.ControlModifier)
        grouped = self.shapes
        self.assertEqual(len({r["group"] for r in grouped}), 1)
        self.assertTrue(a["layout_ungroup"].isEnabled())
        self.assertFalse(a["layout_group"].isEnabled())
        self.assertFalse(a["layout_left"].isEnabled())
        QTest.keyClick(self.canvas, Qt.Key.Key_G, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
        self.assertEqual(self.shapes, original)
        self.assertTrue(a["layout_group"].isEnabled())
        self.assertEqual(w.selected, ("graph", 0))
        a["undo"].trigger()
        self.assertEqual(self.shapes, grouped)
        self.assertTrue(a["layout_ungroup"].isEnabled())
        a["redo"].trigger()
        self.assertEqual(self.shapes, original)
        QTest.keyClick(self.canvas, Qt.Key.Key_Escape)
        self.assertEqual(a["new_graph"].shortcut().toString(), "Ctrl+G")
        self.assertFalse(a["layout_group"].isEnabled())

    def test_graph_arrange_group_selection_align_distribution_and_history(self):
        self.draw_rectangle((.41, .5), (.51, .6))
        self.draw_rectangle((.77, .77), (.91, .88))
        a = self.window.actions
        self.toggle_shape((.27, .23))
        self.toggle_shape((.41, .55))
        self.assertTrue(a["layout_distribute_x"].isEnabled())
        original = self.shapes
        a["layout_distribute_x"].trigger()
        distributed = self.shapes
        self.assertEqual(distributed[0], original[0])
        self.assertEqual(distributed[2], original[2])
        bounds = [np.asarray(r["points"])[:, 0] for r in distributed]
        self.assertAlmostEqual(bounds[1].min()-bounds[0].max(), bounds[2].min()-bounds[1].max())
        a["layout_bottom"].trigger()
        self.assertTrue(all(abs(min(p[1] for p in r["points"]) - .15) < 1e-10 for r in self.shapes))
        a["undo"].trigger()
        self.assertEqual(self.shapes, distributed)
        a["undo"].trigger()
        self.assertEqual(self.shapes, original)
        self.assertEqual(self.errors, [])

    def test_graph_arrange_multiple_move_and_delete_are_atomic(self):
        self.draw_rectangle()
        self.toggle_shape((.27, .23))
        original = self.shapes
        self.drag((.27, .23), (.31, .26))
        for old, new in zip(original, self.shapes, strict=True):
            np.testing.assert_allclose(np.array(new["points"]) - old["points"], [[.04, .03]]*2, atol=.01)
        self.window.actions["undo"].trigger()
        self.assertEqual(self.shapes, original)
        QTest.keyClick(self.canvas, Qt.Key.Key_Left)
        self.assertTrue(all(r["points"] != s["points"] for r, s in zip(self.shapes, original, strict=True)))
        QTest.keyClick(self.canvas, Qt.Key.Key_Delete)
        self.assertEqual(self.shapes, [])
        self.window.actions["undo"].trigger()
        self.assertEqual(len(self.shapes), 2)
        self.assertEqual(self.errors, [])

    def test_graph_arrange_center_on_page_and_position_use_current_shape_only(self):
        from trama_qt.shapes import ShapeEditor
        w = self.window
        self.tool("select")
        self.click((.27, .23))
        before = self.shapes
        a = w.actions
        self.assertIn(a["layout_position"], w.command_menus["Change"].actions())
        a["layout_center_page"].trigger()
        axes = self.graph.result.figure.axes[0]
        points = axes.transAxes.transform(self.shapes[0]["points"])
        np.testing.assert_allclose(points.mean(axis=0), axes.figure.bbox.get_points().mean(axis=0))
        np.testing.assert_allclose(np.diff(points, axis=0), np.diff(axes.transAxes.transform(before[0]["points"]), axis=0))
        with mock.patch.object(ShapeEditor, "exec", return_value=0) as editor:
            a["layout_position"].trigger()
            editor.assert_called_once()
        a["undo"].trigger()
        self.assertEqual(self.shapes, before)

    def test_graph_arrange_copy_cut_and_paste_keep_separate_objects(self):
        self.draw_rectangle()
        self.toggle_shape((.27, .23))
        original = self.shapes
        self.window.actions["shape_cut"].trigger()
        self.assertFalse(self.shapes)
        self.window.actions["shape_paste"].trigger()
        self.assertEqual(len(self.shapes), 2)
        for old, new in zip(original, self.shapes, strict=True):
            self.assertNotEqual(new["id"], old["id"])
            self.assertEqual(dict(new, id=old["id"]), old)
        self.assertTrue(self.window.actions["layout_group"].isEnabled())
        self.window.actions["undo"].trigger()
        self.assertFalse(self.shapes)
        self.window.actions["undo"].trigger()
        self.assertEqual(self.shapes, original)
        self.assertEqual(self.errors, [])

    def test_graph_arrange_constrained_drag_and_clear_restores_shortcuts(self):
        self.draw_rectangle()
        self.drag((.27, .23), (.31, .29), modifier=Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(self.shapes[0]["points"][0][1], .15)
        self.assertGreater(self.shapes[0]["points"][0][0], .16)
        self.assertFalse(self.window.actions["layout_group"].isEnabled())
        self.toggle_shape((.55, .63))
        self.assertTrue(self.window.actions["layout_group"].isEnabled())
        self.window.open_sheet(("graph", 1))
        self.wait()
        self.assertEqual(self.window.actions["gallery"].shortcut().toString(), "Ctrl+Shift+G")
        for key in ("layout_duplicate", "layout_left", "layout_lock", "layout_group"):
            self.assertFalse(self.window.actions[key].isEnabled())
        self.assertFalse(self.window.drawing.selection())

    def test_graph_arrange_switches_layer_without_splitting_a_group(self):
        a = self.window.actions
        self.draw_rectangle((.41, .5), (.51, .6))
        self.draw_rectangle((.77, .77), (.91, .88))
        self.toggle_shape((.41, .55))
        a["layout_group"].trigger()
        before = self.shapes
        self.assertTrue(a["layout_backward"].isEnabled())
        a["layout_backward"].trigger()
        self.assertEqual(self.shapes, before[1:] + before[:1])
        self.assertFalse(a["layout_backward"].isEnabled())
        a["layout_forward"].trigger()
        self.assertEqual(self.shapes, before)
        self.toggle_shape((.27, .23))
        a["layout_duplicate"].trigger()
        self.assertEqual(len(self.shapes), 6)
        self.assertNotIn("group", self.shapes[3])
        self.assertNotEqual(self.shapes[4]["group"], self.shapes[1]["group"])
        self.assertEqual(self.shapes[4]["group"], self.shapes[5]["group"])
        self.assertTrue(self.window.actions["layout_group"].isEnabled())
        self.assertEqual(self.errors, [])

    def test_delete_removes_the_selection_and_undo_brings_it_back(self):
        original, = self.shapes
        self.tool("select")
        self.click((.27, .23))
        QTest.keyClick(self.canvas, Qt.Key.Key_Delete)
        self.assertEqual(self.shapes, [])
        self.assertNotIn(SHAPES, self.graph.style or {})
        self.window.actions["undo"].trigger()
        self.assertEqual(self.shapes, [original])

    def test_delete_does_nothing_with_no_tool_on(self):
        self.canvas.setFocus()
        QTest.keyClick(self.canvas, Qt.Key.Key_Delete)
        self.assertEqual(len(self.shapes), 1)

    def test_escape_cancels_a_drag_and_a_second_escape_leaves_the_tools(self):
        original, = self.shapes
        self.tool("rectangle")
        self.press_move((.5, .5), (.7, .7))
        self.assertEqual(len(self.drawn_ids()), 2)  # The preview.
        QTest.keyClick(self.canvas, Qt.Key.Key_Escape)
        QTest.mouseRelease(self.canvas, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, self.point((.7, .7)))
        self.assertEqual(self.shapes, [original])
        self.assertEqual(self.drawn_ids(), [original["id"]])
        self.assertTrue(self.window.actions["draw_select"].isChecked())
        QTest.keyClick(self.canvas, Qt.Key.Key_Escape)
        self.assertIsNone(self.window.drawing.controller.mode)
        self.assertFalse(self.window.actions["draw_select"].isChecked())

    def test_losing_focus_during_a_drag_cancels_the_preview(self):
        original, = self.shapes
        self.tool("ellipse")
        self.press_move((.5, .5), (.7, .7))
        self.assertEqual(len(self.drawn_ids()), 2)
        QApplication.sendEvent(self.canvas, QFocusEvent(QEvent.Type.FocusOut, Qt.FocusReason.ActiveWindowFocusReason))
        self.assertEqual(self.drawn_ids(), [original["id"]])
        QTest.mouseRelease(self.canvas, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, self.point((.7, .7)))
        self.assertEqual(self.shapes, [original])

    def test_a_double_click_opens_the_numeric_editor_and_ok_commits_one_step(self):
        from trama_qt.shapes import ShapeEditor
        original, = self.shapes
        self.tool("select")
        opened = []

        def accept(dialog):
            opened.append(dialog.record["id"])
            dialog.result = {**dialog.record, "width": 3.0}
            return ShapeEditor.DialogCode.Accepted

        with mock.patch.object(ShapeEditor, "exec", accept):
            QTest.mouseDClick(self.canvas, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                              self.point((.27, .23)))
            self.app.processEvents()
        self.assertEqual(opened, [original["id"]])
        self.assertEqual(self.shapes[0]["width"], 3.0)
        self.assertEqual(len(self.graph.shape_history.changes), 1)
        self.window.actions["undo"].trigger()
        self.assertEqual(self.shapes, [original])

    def test_group_lock_and_ungroup_through_arrange_and_canvas(self):
        from trama_qt.shape_arrange import ArrangeShapesDialog
        from trama_qt.shapes import GraphShapesDialog, ShapeEditor

        self.draw_rectangle()
        original = self.shapes

        def group(dialog, accept):
            dialog.resize(430, 430)
            dialog.shapes.selectAll()
            dialog.object_buttons["group"].click()
            self.assertEqual(self.shapes, original)  # The dialog has a draft.
            dialog.accept() if accept else dialog.reject()
            return dialog.result()

        for accept in (False, True):
            with mock.patch.object(ArrangeShapesDialog, "exec", lambda dialog: group(dialog, accept)):
                self.window.actions["arrange_shapes"].trigger()
            if not accept:
                self.assertEqual(self.shapes, original)
        grouped = self.shapes
        self.assertEqual(len({record["group"] for record in grouped}), 1)
        self.window.actions["undo"].trigger()
        self.assertEqual(self.shapes, original)
        self.window.actions["redo"].trigger()
        self.assertEqual(self.shapes, grouped)

        self.drag((.27, .23), (.37, .33))
        moved = self.shapes
        for before, after in zip(grouped, moved, strict=True):
            self.assertTrue(np.allclose(np.array(after["points"]) - before["points"], .10, atol=.03))
        self.assertTrue(np.allclose(np.array(moved[1]["points"]) - grouped[1]["points"],
                                    np.array(moved[0]["points"]) - grouped[0]["points"]))
        QTest.keyClick(self.canvas, Qt.Key.Key_Right)
        nudged = self.shapes
        self.assertTrue(all(before["points"] != after["points"] for before, after in zip(moved, nudged, strict=True)))

        drawing = self.window.drawing
        shape_id = grouped[0]["id"]
        menu = drawing.context_menu(shape_id)
        self.addCleanup(menu.deleteLater)
        next(action for action in menu.actions() if action.text() == tr("shape.objects.lock")).trigger()
        locked = self.shapes
        self.assertTrue(all(record["locked"] for record in locked))
        self.assertFalse(self.window.actions["nudge"].isEnabled())
        history_size = len(self.graph.shape_history.changes)

        self.drag((.37, .33), (.47, .43))
        for key in (Qt.Key.Key_Left, Qt.Key.Key_Delete, Qt.Key.Key_Return):
            with mock.patch.object(ShapeEditor, "exec", side_effect=AssertionError("locked editor opened")):
                QTest.keyClick(self.canvas, key)
        original_clipboard = QApplication.clipboard().text()
        QTest.keyClick(self.canvas, Qt.Key.Key_X, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(QApplication.clipboard().text(), original_clipboard)
        self.assertEqual(len(self.graph.shape_history.changes), history_size)
        self.assertEqual(self.shapes, locked)

        manager = GraphShapesDialog(self.window, self.graph.result.figure.axes[0], locked)
        self.addCleanup(manager.deleteLater)
        self.assertFalse(manager.buttons["remove"].isEnabled())
        self.assertFalse(manager.buttons["clear"].isEnabled())
        manager.clear()
        self.assertEqual(manager.records, locked)

        QTest.keyClick(self.canvas, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
        QTest.keyClick(self.canvas, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)
        copies = self.shapes[2:]
        self.assertEqual(len(copies), 2)
        self.assertEqual(copies[0]["group"], copies[1]["group"])
        self.assertNotEqual(copies[0]["group"], shape_id)
        self.assertNotEqual(copies[0]["group"], locked[0]["group"])
        self.assertTrue(all(not record.get("locked") for record in copies))
        self.window.actions["undo"].trigger()
        self.assertEqual(self.shapes, locked)

        saved = self.folder / "locked.alab"
        self.window.project.save(saved)
        self.window.open_path(saved)
        self.window.open_sheet(("graph", 0))
        self.wait()
        self.assertEqual(self.shapes, locked)
        self.assertEqual(set(self.svg_ids(self.export_to("locked.svg"))), {record["id"] for record in locked})

        drawing = self.window.drawing
        self.assertTrue(drawing.change(shape_id, "unlock"))
        context = drawing.context_menu(shape_id)
        self.addCleanup(context.deleteLater)
        next(action for action in context.actions() if action.text() == tr("shape.objects.ungroup")).trigger()
        self.assertTrue(all("group" not in record and "locked" not in record for record in self.shapes))
        self.window.actions["undo"].trigger()
        self.assertEqual(self.shapes, nudged)
        self.window.actions["undo"].trigger()
        self.assertEqual(self.shapes, locked)

    # -- undo is separate from the grid and from other graphs -----------------------------------------
    def test_undo_on_a_graph_leaves_the_worksheet_history_alone(self):
        self.window.open_sheet(("data", "Misure"))
        model = self.window.sheet.model()
        self.assertTrue(model.setData(model.index(0, 1), "4"))
        self.wait()
        position = self.window.project.history.position
        self.assertTrue(self.window.project.history.can_apply())
        self.window.open_sheet(("graph", 0))
        self.wait()
        self.window.project.dirty = False
        self.draw_rectangle()
        self.assertEqual(len(self.shapes), 2)
        self.window.actions["undo"].trigger()
        self.assertEqual(len(self.shapes), 1)
        self.assertEqual(self.window.project.history.position, position)
        self.assertEqual(self.window.project.tables["Misure"].raw.iat[0, 1], 4)
        self.window.open_sheet(("data", "Misure"))
        self.wait()
        self.window.actions["undo"].trigger()
        self.wait()
        self.assertEqual(self.window.project.tables["Misure"].raw.iat[0, 1], 3)
        self.assertEqual(len(self.shapes), 1)

    def test_the_shape_history_is_not_carried_to_another_graph_or_the_grid(self):
        self.draw_rectangle()
        self.assertTrue(self.window.actions["undo"].isEnabled())
        self.window.open_sheet(("graph", 1))
        self.wait()
        self.assertFalse(self.window.actions["undo"].isEnabled())
        self.assertIsNone(self.window.drawing.history_run())
        self.window.open_sheet(("data", "Misure"))
        self.assertFalse(self.window.actions["undo"].isEnabled())
        self.window.open_sheet(("graph", 0))
        self.wait()
        self.assertTrue(self.window.actions["undo"].isEnabled())
        self.assertEqual(len(self.window.project.runs[0].shape_history.changes), 1)

    def test_ctrl_z_and_ctrl_y_keys_on_the_canvas_reach_the_graph_history(self):
        self.draw_rectangle()
        self.window.activateWindow()
        self.canvas.setFocus()
        QTest.keyClick(self.canvas, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(len(self.shapes), 1)
        QTest.keyClick(self.canvas, Qt.Key.Key_Y, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(len(self.shapes), 2)

    def test_a_recalculation_keeps_the_graph_history(self):
        self.draw_rectangle()
        history = self.graph.shape_history
        candidate = self.window.project.candidate("Misure", self.graph.method, dict(self.graph.options), index=0)
        self.window.project.add_result(candidate, self.graph.result, 0)
        self.assertIs(self.window.project.runs[0].shape_history, history)
        self.assertEqual(len(history.changes), 1)

    # -- clipboard -------------------------------------------------------------------------------------
    def test_copy_then_paste_adds_a_new_identity_in_one_step(self):
        original, = self.shapes
        self.tool("select")
        self.click((.27, .23))
        self.window.actions["shape_copy"].trigger()
        self.assertEqual(self.errors, [])
        copied = json.loads(QApplication.clipboard().text())
        self.assertEqual((copied["format"], copied["shape"]["id"]), ("TramaStat/native-drawing", original["id"]))
        self.window.actions["shape_paste"].trigger()
        self.assertEqual(self.errors, [])
        self.assertEqual(len(self.shapes), 2)
        self.assertNotEqual(self.shapes[1]["id"], original["id"])
        self.assertEqual(self.shapes[0], original)
        self.assertEqual(self.window.drawing.controller.selected, self.shapes[1]["id"])
        self.assertEqual(len(self.graph.shape_history.changes), 1)
        self.window.actions["undo"].trigger()
        self.assertEqual(self.shapes, [original])

    def test_cut_removes_and_the_keys_copy_and_paste_work_on_the_canvas(self):
        original, = self.shapes
        self.tool("select")
        self.click((.27, .23))
        QTest.keyClick(self.canvas, Qt.Key.Key_X, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(self.shapes, [])
        QTest.keyClick(self.canvas, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(len(self.shapes), 1)
        self.assertNotEqual(self.shapes[0]["id"], original["id"])
        self.assertEqual({k: v for k, v in self.shapes[0].items() if k != "id"},
                         {k: v for k, v in original.items() if k != "id"})

    def test_classic_toolbar_copies_and_pastes_the_selected_shape(self):
        original, = self.shapes
        self.tool("select")
        self.click((.27, .23))
        buttons = self.window.toolbar.buttons
        self.assertTrue(buttons["copy"].isEnabled())
        self.assertTrue(buttons["paste"].isEnabled())
        buttons["copy"].click()
        buttons["paste"].click()
        self.assertEqual(self.errors, [])
        self.assertEqual(len(self.shapes), 2)
        self.assertEqual(self.shapes[0], original)
        self.assertNotEqual(self.shapes[1]["id"], original["id"])

    def test_an_invalid_clipboard_changes_nothing(self):
        before = self.shapes
        self.tool("select")
        for text in ("", "hello", '{"kind": "rectangle"}', "[1, 2]", '{"version": 99}'):
            self.errors.clear()
            QApplication.clipboard().setText(text)
            self.window.actions["shape_paste"].trigger()
            self.assertEqual(len(self.errors), 1, text)
            self.assertEqual(self.shapes, before)
        self.assertFalse(self.graph.shape_history.changes)
        self.assertEqual(self.drawn_ids(), [before[0]["id"]])

    def test_a_shape_outside_the_axis_domain_is_not_pasted(self):
        self.tool("select")
        self.graph.result.figure.axes[0].set_xscale("log")
        record = {**self.shapes[0], "units": "data", "points": [[-5., 2.], [3., 4.]]}
        QApplication.clipboard().setText(dump_shape(record))
        before = self.shapes
        self.window.actions["shape_paste"].trigger()
        self.assertEqual(self.errors, [tr("shape.error.axis_domain")])
        self.assertEqual(self.shapes, before)
        self.assertFalse(self.graph.shape_history.changes)

    def test_a_shape_outside_the_plot_fractions_is_not_pasted(self):
        self.tool("select")
        text = json.dumps({"format": "TramaStat/native-drawing", "version": 1,
                           "shape": {**self.shapes[0], "points": [[-.5, .2], [.5, .5]]}})
        QApplication.clipboard().setText(text)
        before = self.shapes
        self.window.actions["shape_paste"].trigger()
        self.assertEqual(len(self.errors), 1)
        self.assertEqual(self.shapes, before)

    def test_a_failed_clipboard_write_leaves_the_drawings_intact(self):
        before = self.shapes
        self.tool("select")
        self.click((.27, .23))

        class Broken:
            def setText(self, text):
                pass

            def text(self):
                return "something else"

        with mock.patch("trama_qt.shape_canvas.QApplication.clipboard", return_value=Broken()):
            self.window.actions["shape_cut"].trigger()
        self.assertEqual(len(self.errors), 1)
        self.assertEqual(self.shapes, before)
        self.assertFalse(self.graph.shape_history.changes)

    def test_copy_without_a_selection_says_what_to_do(self):
        self.tool("select")
        self.window.actions["shape_copy"].trigger()
        self.assertEqual(self.errors, [tr("shape.clipboard.select")])

    # -- context menu ----------------------------------------------------------------------------------
    def test_the_context_menu_edits_one_property_and_duplicates(self):
        original, = self.shapes
        self.tool("select")
        drawing = self.window.drawing
        self.assertTrue(drawing.change(original["id"], "width", 4.0))
        self.assertEqual(self.shapes[0]["width"], 4.0)
        self.assertTrue(drawing.change(original["id"], "duplicate"))
        self.assertEqual(len(self.shapes), 2)
        self.assertNotEqual(self.shapes[1]["id"], original["id"])
        self.assertTrue(drawing.change(original["id"], "back"))
        self.assertEqual(self.shapes[0]["layer"], "below")
        self.assertEqual(len(self.graph.shape_history.changes), 3)
        menu = drawing.context_menu(original["id"])
        self.addCleanup(menu.deleteLater)
        titles = [action.text() for action in menu.actions() if action.text()]
        self.assertIn(tr("shape.context.format"), titles)
        self.assertIn(tr("shape.clipboard.copy"), titles)
        self.assertIn(tr("shape.context.remove"), titles)

    def test_a_right_click_selects_without_changing_the_model(self):
        shown = []
        self.window.drawing.popup = lambda menu, position: (shown.append([a.text() for a in menu.actions()]),
                                                           menu.deleteLater())
        before = self.shapes
        QTest.mouseClick(self.canvas, Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier,
                         self.point((.27, .23)))
        self.assertEqual(self.shapes, before)
        self.assertEqual(self.window.drawing.controller.selected, before[0]["id"])
        self.assertEqual(len(shown), 1)
        self.assertFalse(self.graph.shape_history.changes)

    # -- sheets, pages and scopes ---------------------------------------------------------------------
    def test_changing_sheet_during_a_drag_closes_the_preview(self):
        original, = self.shapes
        figure = self.graph.result.figure
        self.tool("rectangle")
        self.press_move((.5, .5), (.7, .7))
        self.assertEqual(len(self.drawn_ids()), 2)
        controller = self.window.drawing.controller
        self.window.open_sheet(("data", "Misure"))
        self.assertIsNone(self.window.drawing.controller)
        self.assertEqual(controller.mode, None)
        self.assertEqual([str(a.get_gid()).removeprefix("tramastat-shape-")
                          for a in figure.axes[0]._tramastat_shapes], [original["id"]])
        self.assertEqual(self.shapes, [original])
        self.assertFalse(self.window.project.dirty)

    def test_leaving_to_the_grid_and_coming_back_starts_with_the_tools_off(self):
        self.tool("select")
        self.window.open_sheet(("data", "Misure"))
        self.window.open_sheet(("graph", 0))
        self.wait()
        self.assertFalse(self.window.actions["draw_select"].isChecked())
        self.assertIsNone(self.window.drawing.controller.mode)
        self.assertTrue(self.window.actions["draw_select"].isEnabled())

    def test_the_tools_are_off_on_data_and_layout_pages(self):
        from analisi.layout_geometry import AUTO_PAPER, WHITE
        from analisi.presentation import Layout
        self.window.open_sheet(("data", "Misure"))
        for name in ("select", "line", "arrow", "rectangle", "ellipse"):
            self.assertFalse(self.window.actions[f"draw_{name}"].isEnabled(), name)
        runs = self.window.project.runs
        key = self.window.project.put_layout(Layout("Figure 1", 2, [runs[0].reference, runs[1].reference],
                                                    AUTO_PAPER, WHITE))
        self.window.open_sheet(("layout", key))
        self.wait()
        self.assertIsNone(self.window.drawing.controller)
        self.assertFalse(self.window.actions["draw_rectangle"].isEnabled())
        self.assertEqual(len(self.window.page.canvases), 1)  # The page still shows its figure.

    def test_an_axis_break_names_the_reason_and_disables_the_tools(self):
        from analisi.axis_breaks import AXIS_BREAKS, segment_axes
        style = deepcopy(self.graph.style)
        style.pop(SHAPES)  # Shapes in plot fractions cannot be combined with axis breaks.
        style[AXIS_BREAKS] = {"axis": "y", "gap": .03, "segments": [
            {"low": 2, "high": 8, "share": 50}, {"low": 10, "high": 14, "share": 50}]}
        self.window.project.apply_format(self.graph, style)
        self.window.show_sheet("graph", 0)
        self.assertTrue(segment_axes(self.graph.result.figure))
        self.assertIsNone(self.window.drawing.controller)
        self.assertFalse(self.window.actions["draw_rectangle"].isEnabled())
        self.assertIn(tr("axis_breaks.canvas_note"), self.window.actions["draw_rectangle"].toolTip())
        self.window.actions["draw_rectangle"].setEnabled(True)  # A forced trigger still refuses, with the reason.
        self.window.drawing.start("rectangle")
        self.assertEqual(self.errors, [tr("axis_breaks.canvas_note")])
        self.assertNotIn(SHAPES, self.graph.style)
        self.assertTrue(self.window.actions["shapes"].isEnabled())  # The numeric editor stays reachable.

    def test_an_imported_graph_is_out_of_scope(self):
        from analisi.legacy_restore import SAVED_XY
        self.graph.method = SAVED_XY
        self.addCleanup(setattr, self.graph, "method", "XY series")
        self.window.update_actions()
        self.assertFalse(self.window.actions["draw_rectangle"].isEnabled())
        self.assertEqual(self.window.drawing.problem(), tr("shape.native"))

    def test_a_saved_graph_with_an_independent_right_axis_accepts_pointer_drawing(self):
        document = json.loads(FIXTURE.read_bytes())
        options = document["tables"][0]["analyses"][0][1]
        options["Y columns"] = ["Risposta", "Controllo"]
        options["Series side"] = {"Controllo": "Right"}
        path = self.folder / "right-axis.alab"
        path.write_text(json.dumps(document), encoding="utf-8")
        self.window.open_path(path)
        self.window.open_sheet(("graph", 0))
        self.wait()
        self.assertEqual(len(self.graph.result.figure.axes), 2)
        self.assertIsNotNone(self.window.drawing.controller)
        before = self.shapes
        self.draw_rectangle()
        self.assertEqual(self.shapes[:-1], before)
        self.assertEqual(self.shapes[-1]["kind"], "rectangle")

    def test_a_separate_plotting_area_disables_pointer_drawing_with_a_reason(self):
        figure = self.graph.result.figure
        figure.add_axes((0.6, 0.6, 0.25, 0.2))
        self.window.drawing.attach(self.window.page, self.canvas, None, self.graph)
        self.assertIsNone(self.window.drawing.controller)
        self.assertIn("single-panel", self.window.drawing.problem())

    def test_a_pending_calculation_blocks_the_tools_and_a_preview_is_closed(self):
        original, = self.shapes
        self.tool("rectangle")
        self.press_move((.5, .5), (.7, .7))
        self.window.recalculate()
        self.assertEqual(self.errors, [])
        self.wait()
        self.assertEqual(self.shapes, [original])
        self.assertEqual(self.drawn_ids(), [original["id"]])
        QTest.mouseRelease(self.canvas, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                           self.point((.7, .7)))
        self.assertEqual(self.shapes, [original])

    def test_the_inspector_draft_blocks_a_new_gesture(self):
        self.window.toggle_inspector()
        self.app.processEvents()
        inspector = self.window.inspector
        self.assertIsNotNone(inspector)
        with mock.patch.object(type(inspector), "has_draft", new_callable=mock.PropertyMock, return_value=True):
            self.assertFalse(self.window.drawing.allowed())

    # -- handles never leave the screen ---------------------------------------------------------------
    def handle_pixels(self):
        self.canvas.draw()
        image = self.canvas.grab().toImage()
        count = 0
        for x in range(image.width()):
            for y in range(image.height()):
                colour = image.pixelColor(x, y)
                if abs(colour.red() - HANDLE[0]) < 8 and abs(colour.green() - HANDLE[1]) < 8 \
                        and abs(colour.blue() - HANDLE[2]) < 8:
                    count += 1
        return count

    def test_the_handles_show_on_screen_but_in_no_export_or_saved_file(self):
        self.draw_rectangle()
        selected = self.window.drawing.controller.selected
        self.assertEqual(selected, self.shapes[-1]["id"])
        self.assertGreater(self.handle_pixels(), 8)  # Two square handles at least.
        svg = self.export_to("canvas.svg")
        self.assertNotIn("#176676", svg.read_text(encoding="utf-8").lower())
        self.assertEqual(sorted(self.svg_ids(svg)), sorted(s["id"] for s in self.shapes))
        png = self.export_to("canvas.png")
        pdf = self.export_to("canvas.pdf")
        from PIL import Image
        with Image.open(png) as image:
            pixels = np.asarray(image.convert("RGB")).astype(int)
        near = (np.abs(pixels - HANDLE).max(axis=2) < 6)
        self.assertEqual(int(near.sum()), 0, "selection handles leaked into the PNG")
        self.assertTrue(pdf.read_bytes().startswith(b"%PDF"))
        self.assertGreater(self.handle_pixels(), 8)  # Exporting leaves the on-screen handles in place.
        self.assertTrue(self.window.save())
        saved = self.path.read_text(encoding="utf-8")
        self.assertNotIn("176676", saved.lower())
        stored = json.loads(saved)["tables"][0]["graph_styles"]["0"]["shapes"]
        self.assertEqual(stored, self.shapes)

    def test_an_export_during_a_drag_leaves_the_preview_out(self):
        original, = self.shapes
        self.tool("rectangle")
        self.press_move((.5, .5), (.7, .7))
        svg = self.export_to("during.svg")
        self.assertEqual(self.svg_ids(svg), [original["id"]])
        self.assertEqual(self.shapes, [original])

    # -- persistence -----------------------------------------------------------------------------------
    def test_save_reopen_and_recalculate_preserve_every_shape_in_order(self):
        self.draw_rectangle()
        self.tool("arrow")
        self.drag((.2, .7), (.6, .9))
        expected = self.shapes
        self.assertEqual(len(expected), 3)
        self.assertTrue(self.window.save())
        self.assertTrue(self.window.close_project())
        self.window.open_path(self.path)
        self.window.open_sheet(("graph", 0))
        self.wait()
        self.assertEqual(self.shapes, expected)
        self.assertEqual(self.drawn_ids(), [s["id"] for s in expected])
        self.window.recalculate()
        self.wait()
        self.assertEqual(self.shapes, expected)
        self.assertEqual(self.drawn_ids(), [s["id"] for s in expected])
        self.assertEqual(self.shapes[0]["hatch"], "diagonal")
        self.assertEqual(self.shapes[0]["alpha"], 0.8)
        self.assertEqual(self.shapes[2]["arrow_heads"], "end")

    def test_the_stored_recipe_is_read_without_migration(self):
        stored = json.loads(FIXTURE.read_text(encoding="utf-8"))["tables"][0]["graph_styles"]["0"]["shapes"]
        self.assertEqual(self.shapes, stored)

    def test_shapes_stay_editable_from_the_numeric_editor_after_drawing(self):
        from trama_qt.shapes import GraphShapesDialog
        new = self.draw_rectangle()
        seen = []

        def capture(dialog):
            seen.append([r["id"] for r in dialog.records])
            dialog.reject()
            return GraphShapesDialog.DialogCode.Rejected

        with mock.patch.object(GraphShapesDialog, "exec", capture):
            self.window.actions["shapes"].trigger()
        self.assertEqual(seen, [[s["id"] for s in self.shapes]])
        self.assertEqual(seen[0][-1], new["id"])

    # -- actions ---------------------------------------------------------------------------------------
    def test_the_tool_actions_are_exclusive_and_toggle_off(self):
        self.tool("line")
        self.assertTrue(self.window.actions["draw_line"].isChecked())
        self.tool("ellipse")
        self.assertTrue(self.window.actions["draw_ellipse"].isChecked())
        self.assertFalse(self.window.actions["draw_line"].isChecked())
        self.assertEqual(self.window.drawing.controller.mode, "ellipse")
        self.window.actions["draw_ellipse"].trigger()
        self.assertIsNone(self.window.drawing.controller.mode)
        self.assertFalse(any(self.window.actions[f"draw_{n}"].isChecked()
                             for n in ("select", "line", "arrow", "rectangle", "ellipse")))

    def test_drawing_and_editing_shapes_have_distinct_entry_points(self):
        canvas = self.window.drawing.toolbar
        commands = self.window.command_menus["Insert"]
        drawing = {self.window.actions[f"draw_{name}"] for name in ("select", "line", "arrow", "rectangle", "ellipse")}
        self.assertTrue(drawing <= set(self.window.actions["draw"].menu().actions()))
        self.assertFalse(drawing.intersection(canvas.actions()))
        self.assertFalse(drawing.intersection(commands.actions()))
        self.assertIn(self.window.actions["shapes"], commands.actions())

    def test_zoom_or_pan_and_the_tools_do_not_run_together(self):
        tools = self.window.drawing.toolbar
        self.tool("select")
        tools.zoom()
        self.assertFalse(self.window.drawing.allowed())
        before = self.shapes
        self.drag((.27, .23), (.47, .43))
        self.assertEqual(self.shapes, before)
        tools.zoom()
        self.assertTrue(self.window.drawing.allowed())

    def test_starting_a_tool_turns_off_an_active_pan(self):
        tools = self.window.drawing.toolbar
        tools.pan()
        self.assertTrue(tools.mode)
        self.tool("select")
        self.assertFalse(tools.mode)
        self.assertTrue(self.window.actions["draw_select"].isChecked())

    # -- high DPI --------------------------------------------------------------------------------------
    def test_arrow_step_tracks_the_current_display_scale_and_undo_restores_the_original(self):
        self.tool("select")
        self.click((.27, .23))
        original = self.shapes
        axes = self.graph.result.figure.axes[0]
        for ratio in (1.5, 2., 1.25, 1.):
            with self.subTest(ratio=ratio):
                self.canvas._set_device_pixel_ratio(ratio)
                self.canvas.draw()
                points = axes.transAxes.transform(original[0]["points"])
                QTest.keyClick(self.canvas, Qt.Key.Key_Left)
                QTest.keyClick(self.canvas, Qt.Key.Key_Up, Qt.KeyboardModifier.ShiftModifier)
                delta = axes.transAxes.transform(self.shapes[0]["points"]) - points
                self.window.actions["undo"].trigger()
                self.window.actions["undo"].trigger()
                self.assertEqual(self.shapes, original)
                np.testing.assert_allclose(delta / ratio, np.tile([-1., 10.], (len(points), 1)), atol=1e-10)

    def test_drawing_works_at_a_device_pixel_ratio_of_two(self):
        self.canvas._set_device_pixel_ratio(2)
        self.canvas.draw()
        self.app.processEvents()
        self.assertEqual(self.canvas.device_pixel_ratio, 2)
        new = self.draw_rectangle()
        for pair, wanted in zip(new["points"], ((.55, .52), (.83, .79)), strict=True):
            self.assertTrue(np.allclose(pair, wanted, atol=.035), pair)
        self.assertTrue(self.window.actions["draw_select"].isChecked())
        original = self.shapes[0]
        self.drag((.27, .23), (.47, .43))
        self.assertTrue(np.allclose(np.array(self.shapes[0]["points"]) - original["points"], .2, atol=.04))


if __name__ == "__main__":
    unittest.main()
