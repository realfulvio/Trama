"""The Qt window end to end, offscreen: open, edit, analyse, graph, save, reopen, export.

Skipped when PySide6 (or the Qt platform libraries) are not installed.
"""
from base64 import b64encode
from math import ceil
from pathlib import Path
from struct import pack
import os
import tempfile
import time
import unittest

try:
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtWidgets import QApplication, QMessageBox
except ImportError:  # PySide6 missing, or libEGL/libGL missing on a headless machine.
    QApplication = None

import pandas as pd

from analisi.i18n import tr

ROOT = Path(__file__).resolve().parent.parent


def _vector_record(data, fmt="emf"):
    return {"format": fmt, "data": b64encode(data).decode("ascii")}


def _emf_drawing(records, count=1):
    header = pack("<II8i4sIII", 1, 108, 0, 0, 120, 80,
                  0, 0, 5080, 3387, b" EMF", 0x10000, 128 + len(records), count + 2)
    return header.ljust(108, b"\0") + records + pack("<5I", 14, 20, 0, 0, 20)


def _emf_layout(first=(10, 10, 100, 60), second=(120, 80, 100, 60)):
    inner = _emf_drawing(pack("<II4i", 43, 24, 4, 6, 12, 18))
    image_size = len(inner) + 28
    obj = pack("<HH6I", 0x4008, 0x0501, image_size, image_size - 12,
               0xDBC01001, 2, 4, len(inner)) + inner
    draw = pack("<HH4I4f", 0x401A, 0x4001, 44, 32, 0xFFFFFFFF, 2, 0, 0, 120, 80)
    commands = obj + draw + pack("<4h", *first) + draw + pack("<4h", *second)
    return _emf_drawing(pack("<III4s", 70, 16 + len(commands), 4 + len(commands), b"EMF+") + commands)


def _app():
    platform = os.environ.get("QT_QPA_PLATFORM") or "offscreen"
    if os.name == "nt" and platform.partition(":")[0] == "offscreen":
        # The offscreen plugin cannot discover the installed Windows typefaces.
        os.environ.setdefault("QT_QPA_FONTDIR", str(Path(os.environ["SystemRoot"]) / "Fonts"))
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", platform])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class QtShellTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def test_reapplying_current_theme_avoids_restyling_every_widget(self):
        from PySide6.QtTest import QSignalSpy
        from unittest.mock import patch
        from trama_qt import theme

        previous = theme.STATE["dark"]
        self.addCleanup(theme.apply, self.app, dark=previous)
        theme.apply(self.app, dark=False)
        light_sheet = self.app.styleSheet()
        changed = QSignalSpy(theme.SIGNALS.changed)
        with patch.object(self.app, "setStyleSheet", wraps=self.app.setStyleSheet) as install:
            theme.apply(self.app, dark=False)
            install.assert_not_called()
            self.assertEqual(changed.count(), 1)
            theme.apply(self.app, dark=True)
            self.assertEqual(install.call_count, 1)
            self.assertNotEqual(self.app.styleSheet(), light_sheet)
            theme.apply(self.app, dark=True)
            self.assertEqual(install.call_count, 1)
            theme.apply(self.app, dark=False)
            self.assertEqual(install.call_count, 2)
            self.assertEqual(self.app.styleSheet(), light_sheet)

    def setUp(self):
        from PySide6.QtTest import QTest
        from trama_qt.window import MainWindow
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.window = MainWindow()
        self.window.project.dirty = False
        # A failed calculation reopens the dialog; in a test it must fail instead of waiting for a click.
        self.window._ask = lambda *args, error=None, **kwargs: self.fail(f"calculation failed: {error}")
        self.window.error = lambda error: self.fail(f"error shown: {error}")
        self.window.show()
        self.addCleanup(self._close)
        # Native platforms deliver focus asynchronously. Shortcuts must target this project.
        self.window.activateWindow()
        self.assertTrue(QTest.qWaitForWindowActive(self.window))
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

    def test_imported_layout_draws_empty_panel_only_on_the_canvas(self):
        from analisi.legacy_restore import SAVED_BINARY_LAYOUT
        from test_legacy_zip_sparse_xy import _write
        from trama_qt import theme
        from trama_qt.strings import qt

        source = self.folder / "reserved.pzt"
        _write(source, layout_link=8, extended_page=True, empty_slot=1,
               media=[{"@class": "MediaObject", "uid": "empty", "fenID": 1, "representations": []}])
        window = self.window
        window.open_path(source)
        self.wait()
        index, = [number for number, run in enumerate(window.project.runs) if run.method == SAVED_BINARY_LAYOUT]
        window.open_sheet(("saved-layout", index))
        self.wait()
        window.page.figure_view.set_fit_page(True)
        self.app.processEvents()
        canvas, = window.page.canvases
        self.assertEqual(canvas.accessibleDescription(), qt("qt.imported_empty_panel"))
        left, top, _, _ = canvas.placeholders[0]
        image = canvas.grab().toImage()
        x = int(image.width() * left) + 8
        y = int(image.height() * top) + 8
        self.assertEqual(image.pixelColor(x, y), theme.color("panel2"))
        self.assertEqual(len(canvas.figure.axes), 1)
        self.assertEqual(len(canvas.figure.artists), 1)  # The connector is part of the page.

    def test_restore_suppressed_layout_tips_keeps_project_and_other_preferences(self):
        from unittest.mock import patch
        from PySide6.QtWidgets import QToolButton
        from analisi.i18n import load_preferences, save_preferences
        from trama_qt.window import MainWindow

        w = self.window
        prefs = self.folder / "settings.json"
        save_preferences(prefs, unrelated=123)
        key = "qt.imported_layout_click_hint"
        revision = w.project.revision
        with patch("trama_qt.window.config_path", return_value=prefs):
            tip = w.layout_hint(key, w.page)
            dismiss = tip.findChild(QToolButton)
            self.assertTrue(dismiss.toolTip())
            restore = w.actions["restore_alerts"]
            self.assertFalse(restore.isEnabled())
            dismiss.click()
            self.assertTrue(tip.isHidden())
            self.assertTrue(restore.isEnabled())
            self.assertEqual(load_preferences(prefs)["hidden_layout_hints"], [key])
            other = MainWindow()
            try:
                self.assertIn(key, other.hidden_layout_hints)
                self.assertTrue(other.actions["restore_alerts"].isEnabled())
            finally:
                other.close()
                other.deleteLater()
            restore.trigger()
            self.assertFalse(tip.isHidden())
            self.assertFalse(restore.isEnabled())
            self.assertEqual(load_preferences(prefs)["unrelated"], 123)
            self.assertEqual(load_preferences(prefs)["hidden_layout_hints"], [])
            self.assertEqual(w.project.revision, revision)
            with patch("trama_qt.window.save_preferences", side_effect=OSError("read only")), patch.object(w, "error") as error:
                dismiss.click()
                error.assert_called_once()
            self.assertFalse(tip.isHidden())
            self.assertFalse(restore.isEnabled())

    def test_imported_layout_placement_dialog_shows_context_and_fills_the_clicked_panel(self):
        from unittest.mock import patch
        from PySide6.QtCore import QPoint
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QLabel
        from analisi.legacy_restore import SAVED_BINARY_LAYOUT
        from test_legacy_zip_sparse_xy import _write
        from trama_qt.layout_dialog import LayoutGraphDialog
        from trama_qt.strings import qt

        source = self.folder / "choose-panel.pzt"
        _write(source, layout_link=8, extended_page=True, empty_slot=1,
               media=[{"@class": "MediaObject", "uid": "empty", "fenID": 1, "representations": []}])
        window = self.window
        window.open_path(source)
        self.wait()
        index, = [number for number, run in enumerate(window.project.runs) if run.method == SAVED_BINARY_LAYOUT]
        window.open_sheet(("saved-layout", index))
        self.wait()
        self.assertTrue(window.actions["place_layout_graph"].isEnabled())
        self.assertEqual(window.page.findChild(QLabel, "contextHint").text(), qt("qt.imported_layout_click_hint"))
        window.page.figure_view.set_fit_page(True)
        self.app.processEvents()
        canvas, = window.page.canvases
        left, top, right, bottom = canvas.placeholders[0]
        calls = []

        def choose(dialog):
            calls.append(dialog.panels.currentData())
            self.assertEqual(dialog.panels.currentData(), 0)
            self.assertEqual(dialog.findChild(QLabel, "contextHint").text(), qt("qt.imported_layout_fit_hint"))
            self.assertEqual(dialog.mode_note.property("mode"), "live")
            self.assertFalse(dialog.graphs.itemIcon(0).isNull())
            end = time.monotonic() + 3
            while dialog.pending is not None and time.monotonic() < end:
                QTest.qWait(20)
            self.assertIsNotNone(dialog.source_figure)
            dialog.show()
            dialog.resize(740, 550)
            QTest.qWait(100)
            large = dialog.preview.pixmap().deviceIndependentSize()
            self.assertGreater(large.height(), 240)
            dialog.resize(510, 365)
            QTest.qWait(100)
            compact = dialog.preview.pixmap().deviceIndependentSize()
            self.assertLess(compact.height(), large.height())
            self.assertLessEqual(compact.height(), dialog.preview.contentsRect().height())
            self.assertAlmostEqual(compact.width() / compact.height(), large.width() / large.height(), places=1)
            self.assertTrue(dialog.ok_button.isVisible())
            self.assertTrue(dialog.rect().contains(dialog.ok_button.mapTo(dialog, dialog.ok_button.rect().bottomRight())))
            dialog.embed.setChecked(True)
            self.assertEqual(dialog.mode_note.property("mode"), "picture")
            dialog.embed.setChecked(False)
            dialog.hide()
            return dialog.DialogCode.Accepted

        at = QPoint(round((left + right) * canvas.width() / 2), round((top + bottom) * canvas.height() / 2))
        with patch.object(LayoutGraphDialog, "exec", choose):
            QTest.mouseDClick(canvas, Qt.MouseButton.LeftButton, pos=at)
            self.app.processEvents()
        self.assertEqual(calls, [0])
        self.assertEqual(window.selected, ("saved-layout", index))
        self.assertTrue(window.plot_tools.fit_action.isChecked())
        self.assertFalse(window.actions["place_layout_graph"].isEnabled())
        self.assertIsNone(window.page.findChild(QLabel, "contextHint"))
        self.assertEqual(len(window.page.canvases[0].figure.axes), 2)
        window.undo()
        self.assertEqual(len(window.page.canvases[0].figure.axes), 1)
        self.assertTrue(window.actions["place_layout_graph"].isEnabled())

    def test_imported_layout_replaces_and_clears_the_current_panel(self):
        from unittest.mock import patch
        from PySide6.QtCore import QPoint
        from PySide6.QtTest import QTest
        from analisi.legacy_restore import SAVED_BINARY_LAYOUT
        from analisi.legacy_zip_layout import ZIP_LAYOUT, imported_graph_panels
        from test_legacy_zip_sparse_xy import _write
        from trama_qt.layout_dialog import LayoutGraphDialog
        from trama_qt.strings import qt

        source = self.folder / "occupied.pzt"
        _write(source, layout_link=9, second_source=True)
        window = self.window
        window.open_path(source)
        self.wait()
        index, = [i for i, run in enumerate(window.project.runs) if run.method == SAVED_BINARY_LAYOUT]
        run = window.project.runs[index]
        window.open_sheet(("saved-layout", index))
        self.wait()
        window.page.figure_view.set_fit_page(True)
        self.app.processEvents()
        canvas, = window.page.canvases
        box = run.options[ZIP_LAYOUT]["panels"][1]["bounds"].copy()
        left, top, right, bottom = imported_graph_panels(run)[1]
        at = QPoint(round((left + right) * canvas.width() / 2), round((top + bottom) * canvas.height() / 2))
        chart = next(graph for graph in window.project.imported_layout_candidates() if graph.title == "Signals")

        def ready(dialog):
            end = time.monotonic() + 3
            while dialog.pending is not None and time.monotonic() < end:
                QTest.qWait(20)
            self.assertIsNotNone(dialog.source_figure)

        def replace_panel(dialog):
            self.assertEqual(dialog.panels.currentData(), 1)
            self.assertEqual(dialog.graphs.currentData(), LayoutGraphDialog.CURRENT_IMPORTED)
            ready(dialog)
            self.assertTrue(dialog.origin_button.isEnabled())
            dialog.graphs.setCurrentIndex(next(i for i in range(dialog.graphs.count())
                                               if dialog.graphs.itemData(i) == chart.reference))
            ready(dialog)
            return dialog.DialogCode.Accepted

        with patch.object(LayoutGraphDialog, "exec", replace_panel):
            QTest.mouseDClick(canvas, Qt.MouseButton.LeftButton, pos=at)
            self.app.processEvents()
        self.assertEqual(window.project.layout_panel_graphs(run)["2"], chart)
        self.assertEqual(run.options[ZIP_LAYOUT]["panels"][1]["slot_bounds"], box)

        def clear_panel(dialog):
            dialog.panels.setCurrentIndex(dialog.panels.findData(1))
            dialog.graphs.setCurrentIndex(dialog.graphs.findData(None))
            self.assertEqual(dialog.preview.text(), qt("qt.layout_clear_preview"))
            self.assertTrue(dialog.ok_button.isEnabled())
            self.assertIsNone(dialog.pending)
            return dialog.DialogCode.Accepted

        with patch.object(LayoutGraphDialog, "exec", clear_panel):
            window.actions["replace_layout_graph"].trigger()
        self.assertEqual(run.options[ZIP_LAYOUT]["placeholders"], [{"bounds": box}])
        self.assertEqual(len(run.result.figure.axes), 1)
        self.assertTrue(window.actions["place_layout_graph"].isEnabled())
        window.undo()
        self.assertEqual(len(run.result.figure.axes), 2)
        self.assertFalse(window.actions["place_layout_graph"].isEnabled())

    def test_imported_layout_accepts_graph_drops_only_on_live_panels(self):
        from PySide6.QtCore import QEvent, QMimeData, QPointF, Qt
        from PySide6.QtGui import QDragLeaveEvent, QDropEvent
        from analisi.legacy_restore import SAVED_BINARY_LAYOUT
        from analisi.legacy_zip_layout import ZIP_LAYOUT, imported_graph_panels, imported_placeholders
        from test_legacy_zip_sparse_xy import _write
        from trama_qt.layout_drop import GRAPH_MIME
        from trama_qt.strings import qt

        source = self.folder / "drop-panels.pzt"
        _write(source, layout_link=8, second_source=True, empty_slot=1,
               media=[{"@class": "MediaObject", "uid": "empty", "fenID": 1, "representations": []}])
        window = self.window
        window.open_path(source)
        self.wait()
        project = window.project
        index, = [i for i, run in enumerate(project.runs) if run.method == SAVED_BINARY_LAYOUT]
        run = project.runs[index]
        graph_index, = [i for i, graph in enumerate(project.runs) if graph.title == "Independent signals"]
        graph = project.runs[graph_index]
        graph.result = None
        window.open_sheet(("saved-layout", index))
        self.wait()
        self.assertTrue(window.navigator.dragEnabled())
        self.assertEqual(window.layout_drag_graph(("graph", graph_index)), graph.uid)
        nav = window.navigator
        mime = QMimeData()
        mime.setData(GRAPH_MIME, graph.uid.encode("ascii"))

        class Drop(QDropEvent):
            def source(self):
                return nav

        class Move(Drop):
            def type(self):
                return QEvent.Type.DragMove

        def prepare(cls, point):
            return cls(point, Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)

        def activate_drop(point):
            canvas, = window.page.canvases
            event = prepare(Drop, point)
            self.assertTrue(canvas.layout_drop.eventFilter(canvas, event))
            self.assertTrue(event.isAccepted())
            pending, nav.pending_drop = nav.pending_drop, None
            self.assertIsNotNone(pending)
            self.assertIsNone(canvas.drop_target)
            pending()
            self.wait()

        def center(bounds, canvas):
            left, top, right, bottom = bounds
            return QPointF((left + right) * canvas.width() / 2, (top + bottom) * canvas.height() / 2)

        canvas, = window.page.canvases
        empty, = imported_placeholders(run)
        target = center(empty, canvas)
        move = prepare(Move, target)
        self.assertTrue(canvas.layout_drop.eventFilter(canvas, move))
        self.assertEqual(canvas.drop_target, empty)
        canvas.layout_drop.eventFilter(canvas, QDragLeaveEvent())
        self.assertIsNone(canvas.drop_target)
        outside = prepare(Drop, QPointF(canvas.width() * .96, canvas.height() * .94))
        self.assertTrue(canvas.layout_drop.eventFilter(canvas, outside))
        self.assertFalse(outside.isAccepted())
        self.assertIsNone(nav.pending_drop)
        self.assertFalse(canvas.layout_drop.eventFilter(canvas, prepare(QDropEvent, target)))

        activate_drop(target)
        self.assertEqual(project.layout_panel_graphs(run), {"2": graph})
        self.assertEqual(len(run.options[ZIP_LAYOUT]["panels"]), 2)
        self.assertEqual(run.result.figure.axes[1].lines[0].get_ydata().tolist(), [2, 6])
        canvas, = window.page.canvases
        activate_drop(center(imported_graph_panels(run)[0], canvas))
        self.assertEqual(project.layout_panel_graphs(run), {"1": graph, "2": graph})
        self.assertEqual(len(run.result.figure.axes), 2)
        generation = run.options
        canvas, = window.page.canvases
        activate_drop(center(imported_graph_panels(run)[0], canvas))
        self.assertIs(run.options, generation)
        window.undo()
        self.assertEqual(project.layout_panel_graphs(run), {"2": graph})
        window.undo(redo=True)
        self.assertEqual(project.layout_panel_graphs(run), {"1": graph, "2": graph})

        window.open_sheet(("data", graph.title))
        picture = self.run_method("XY series", {"X": "Time", "Y columns": ["A"]})
        window.open_sheet(("saved-layout", index))
        self.wait()
        mime.setData(GRAPH_MIME, picture.uid.encode("ascii"))
        canvas, = window.page.canvases
        activate_drop(center(imported_graph_panels(run)[0], canvas))
        self.assertEqual(project.layout_panel_graphs(run), {"2": graph})
        self.assertIn("picture", run.options[ZIP_LAYOUT]["panels"][0])
        self.assertEqual(window.message.text(), qt("qt.imported_layout_drop_picture"))
        self.assertEqual(len(run.result.figure.axes[0].images), 1)

    def test_positioned_layout_moves_and_scales_panels_without_breaking_links(self):
        from copy import deepcopy
        from unittest.mock import patch

        from PySide6.QtCore import QPoint
        from PySide6.QtTest import QTest
        from analisi.legacy_restore import SAVED_BINARY_LAYOUT
        from analisi.legacy_zip_layout import ZIP_LAYOUT
        from test_legacy_zip_sparse_xy import _write
        from trama_qt.layout_geometry_dialog import PanelPositionDialog
        from trama_qt.project import Project

        source = self.folder / "move-and-scale.pzt"
        _write(source, layout_link=8, second_source=True, empty_slot=1,
               media=[{"@class": "MediaObject", "uid": "empty", "fenID": 1, "representations": []}])
        window = self.window
        window.open_path(source)
        self.wait()
        project = window.project
        index, = [i for i, run in enumerate(project.runs) if run.method == SAVED_BINARY_LAYOUT]
        run = project.runs[index]
        graph_index, = [i for i, item in enumerate(project.runs) if item.title == "Independent signals"]
        graph = project.runs[graph_index]
        window.open_sheet(("graph", graph_index))
        self.wait()
        self.assertTrue(project.put_imported_layout_panel(run, 0, graph, graph.result.figure, occupied=True))
        window.open_sheet(("saved-layout", index))
        self.wait()
        window.plot_tools.fit_action.setChecked(True)
        self.app.processEvents()
        before = deepcopy(run.options[ZIP_LAYOUT])
        units = before["units_per_inch"]
        width, height = (value * units for value in before["paper"])

        def point(x, y):
            canvas, = window.page.canvases
            return QPoint(round(x / width * canvas.width()), round(y / height * canvas.height()))

        def drag(start, end):
            canvas, = window.page.canvases
            QTest.mousePress(canvas, Qt.MouseButton.LeftButton, pos=start)
            QTest.mouseMove(canvas, end)
            self.assertTrue(canvas.selection_rectangles)
            QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton, pos=end)
            self.app.processEvents()

        panel = before["panels"][0]
        left, top, right, bottom = panel["slot_bounds"]
        start = point((left + right) / 2, (top + bottom) / 2)
        drag(start, start + QPoint(16, 12))
        moved = deepcopy(run.options[ZIP_LAYOUT])
        moved_panel = moved["panels"][0]
        dx, dy = moved_panel["slot_bounds"][0] - left, moved_panel["slot_bounds"][1] - top
        self.assertGreater(dx, 0)
        self.assertGreater(dy, 0)
        for original, actual, shift in zip(panel["bounds"], moved_panel["bounds"], (dx, dy, dx, dy), strict=True):
            self.assertAlmostEqual(original + shift, actual, places=7)
        self.assertEqual(project.layout_panel_graphs(run), {"1": graph})
        self.assertEqual(moved["placeholders"], before["placeholders"])
        self.assertEqual(moved["connectors"], before["connectors"])
        self.assertTrue(window.plot_tools.fit_action.isChecked())
        self.assertTrue(window.actions["nudge"].isEnabled())
        self.assertTrue(window.actions["layout_position"].isEnabled())
        self.assertFalse(window.page.positioned_selection.indicators)
        window.undo()
        self.assertEqual(run.options[ZIP_LAYOUT], before)
        window.undo(redo=True)
        self.assertEqual(run.options[ZIP_LAYOUT], moved)
        window.plot_tools.fit_action.setChecked(True)
        self.app.processEvents()

        canvas, = window.page.canvases
        left, top, right, bottom = moved["placeholders"][0]["bounds"]
        QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, pos=point((left + right) / 2, (top + bottom) / 2))
        corner = point(right, bottom)
        drag(corner, corner - QPoint(30, 20))
        scaled = deepcopy(run.options[ZIP_LAYOUT])
        new_left, new_top, new_right, new_bottom = scaled["placeholders"][0]["bounds"]
        self.assertAlmostEqual(new_left, left, places=7)
        self.assertAlmostEqual(new_top, top, places=7)
        self.assertLess(new_right, right)
        self.assertAlmostEqual((new_right - left) / (right - left), (new_bottom - top) / (bottom - top))
        self.assertEqual(scaled["panels"], moved["panels"])

        def edit(dialog):
            dialog.fields[0].setValue(dialog.page[0] * 2.54)
            dialog.accept()
            self.assertIsNone(dialog.targets)
            self.assertTrue(dialog.problem.text())
            dialog.fields[0].setValue((left / units + .25) * 2.54)
            dialog.accept()
            return dialog.result()

        with patch.object(PanelPositionDialog, "exec", edit):
            window.actions["layout_position"].trigger()
        exact = deepcopy(run.options[ZIP_LAYOUT])
        self.assertAlmostEqual(exact["placeholders"][0]["bounds"][0], left + units * .25, delta=units * .0002)
        canvas, = window.page.canvases
        QTest.keyClick(canvas, Qt.Key.Key_Down)
        nudged = run.options[ZIP_LAYOUT]
        self.assertAlmostEqual(nudged["placeholders"][0]["bounds"][1], exact["placeholders"][0]["bounds"][1] + units / 72)
        with self.assertRaises(ValueError):
            project.position_imported_layout_panels(run, {(False, -1): (0, 0, 1, 1)})
        self.assertIs(run.options[ZIP_LAYOUT], nudged)

        saved = self.folder / "positioned.alab"
        project.save(saved)
        reopened = Project()
        reopened.load(saved)
        layout, = [item for item in reopened.runs if item.method == SAVED_BINARY_LAYOUT]
        self.assertEqual(layout.options[ZIP_LAYOUT], nudged)
        self.assertEqual(reopened.layout_panel_graphs(layout)["1"].title, graph.title)

    def test_positioned_layout_equalizes_drawn_sizes_and_aligns_axes(self):
        from copy import deepcopy
        from unittest.mock import patch

        from PySide6.QtCore import QPoint
        from PySide6.QtTest import QTest
        from analisi.legacy_restore import SAVED_BINARY_LAYOUT
        from analisi.legacy_zip_layout import ZIP_LAYOUT
        from test_legacy_zip_sparse_xy import _write
        from trama_qt.layout_geometry_dialog import PanelScaleDialog
        from trama_qt.project import Project
        from trama_qt.strings import qt

        source = self.folder / "arrange-imported.pzt"
        _write(source, layout_link=8, second_source=True, empty_slot=1, arrow_direction=1,
               media=[{"@class": "MediaObject", "uid": "empty", "fenID": 1, "representations": []}])
        window = self.window
        window.open_path(source)
        self.wait()
        project = window.project
        index, = [i for i, run in enumerate(project.runs) if run.method == SAVED_BINARY_LAYOUT]
        run = project.runs[index]
        ref = "saved-layout", index
        window.open_sheet(ref)
        self.wait()
        self.assertFalse(window.actions["layout_equalize"].isEnabled())
        graph_index, = [i for i, item in enumerate(project.runs) if item.title == "Independent signals"]
        graph = project.runs[graph_index]
        window.open_sheet(("graph", graph_index))
        self.wait()
        self.assertTrue(project.put_imported_layout_panel(run, 0, graph, graph.result.figure))
        window.open_sheet(ref)
        self.wait()
        before = deepcopy(run.options[ZIP_LAYOUT])
        self.assertTrue(before["connectors"])
        self.assertNotEqual(before["panels"][1]["slot_bounds"], before["panels"][1]["bounds"])
        self.assertTrue(window.actions["layout_equalize"].isEnabled())
        self.assertEqual(window.actions["layout_equalize"].text(), qt("qt.layout_equalize_size"))

        def sizes(layout):
            return [(panel["bounds"][2] - panel["bounds"][0], panel["bounds"][3] - panel["bounds"][1])
                    for panel in layout["panels"]]

        original_sizes = sizes(before)

        def equalize(dialog):
            self.assertEqual(dialog.windowTitle(), qt("qt.layout_equalize_size_title"))
            dialog.mode.setCurrentIndex(dialog.mode.findData("custom"))
            dialog.amount.setValue(dialog.page[0] * 2.54)
            dialog.accept()
            self.assertIsNone(dialog.targets)
            self.assertEqual(dialog.problem.text(), qt("qt.layout_geometry_outside"))
            dialog.mode.setCurrentIndex(dialog.mode.findData("min"))
            dialog.accept()
            return dialog.result()

        with patch.object(PanelScaleDialog, "exec", equalize):
            window.actions["layout_equalize"].trigger()
        after = deepcopy(run.options[ZIP_LAYOUT])
        for (width, height), (old_width, old_height) in zip(sizes(after), original_sizes, strict=True):
            self.assertAlmostEqual(width, min(w for w, _ in original_sizes), places=7)
            self.assertAlmostEqual(width / height, old_width / old_height, places=8)
        self.assertEqual(after["panels"][1], before["panels"][1])
        self.assertEqual(after["connectors"], before["connectors"])
        window.undo()
        self.assertEqual(run.options[ZIP_LAYOUT], before)
        window.undo(redo=True)
        self.assertEqual(run.options[ZIP_LAYOUT], after)

        window.plot_tools.fit_action.setChecked(True)
        self.app.processEvents()
        canvas, = window.page.canvases
        for i, modifier in enumerate((Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.ControlModifier)):
            left, top, right, bottom = window.page.positioned_selection._boundary((i,))
            point = QPoint(round((left + right) * canvas.width() / (2 * canvas.paper[0])),
                           round((top + bottom) * canvas.height() / (2 * canvas.paper[1])))
            QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, modifier, point)
        self.assertEqual(window.page.positioned_selection.selected, {0, 1})

        def align(axis_name, coordinate):
            action = window.actions[f"layout_align_{axis_name}"]
            self.assertTrue(action.isEnabled())
            action.trigger()
            self.app.processEvents()
            anchors = [axis.transAxes.transform((0, 0))[coordinate] for axis in run.result.figure.axes]
            self.assertAlmostEqual(*anchors, places=6)

        align("y", 0)
        aligned_y = deepcopy(run.options[ZIP_LAYOUT])
        align("x", 1)
        aligned_both = deepcopy(run.options[ZIP_LAYOUT])
        self.assertNotEqual(aligned_both, aligned_y)
        self.assertEqual(project.layout_panel_graphs(run), {"2": graph})
        self.assertEqual(aligned_both["connectors"], before["connectors"])
        window.undo()
        self.assertEqual(run.options[ZIP_LAYOUT], aligned_y)
        window.undo(redo=True)
        self.assertEqual(run.options[ZIP_LAYOUT], aligned_both)

        saved = self.folder / "arranged.alab"
        project.save(saved)
        reopened = Project()
        reopened.load(saved)
        layout, = [item for item in reopened.runs if item.method == SAVED_BINARY_LAYOUT]
        self.assertEqual(layout.options[ZIP_LAYOUT], aligned_both)
        self.assertEqual(reopened.layout_panel_graphs(layout)["2"].title, graph.title)

    def test_positioned_layout_scales_relative_to_saved_graph_size(self):
        from unittest.mock import patch

        from analisi.legacy_restore import SAVED_BINARY_LAYOUT
        from analisi.legacy_zip_layout import ZIP_LAYOUT
        from test_legacy_zip_sparse_xy import _write
        from trama_qt.layout_geometry_dialog import PanelScaleDialog

        source = self.folder / "source-scale.pzt"
        _write(source, layout_link=9, second_source=True, saved_presentation=True,
               panel_bounds=((300, 400, 3096, 3256), (700, 3600, 2098, 5028)))
        window = self.window
        window.open_path(source)
        self.wait()
        index, = [i for i, run in enumerate(window.project.runs) if run.method == SAVED_BINARY_LAYOUT]
        window.open_sheet(("saved-layout", index))
        self.wait()
        run = window.project.runs[index]
        self.assertEqual(window.page.positioned_scales, {0: 2., 1: 1.})

        def apply_scale(dialog):
            self.assertEqual(dialog.dimension.currentData(), 2)
            self.assertEqual(dialog.amount.value(), 100.)
            dialog.mode.setCurrentIndex(dialog.mode.findData("custom"))
            dialog.amount.setValue(125.)
            dialog.accept()
            return dialog.result()

        with patch.object(PanelScaleDialog, "exec", apply_scale):
            window.actions["layout_equalize"].trigger()
        self.assertEqual(window.page.positioned_scales, {0: 1.25, 1: 1.25})
        self.assertEqual([item["bounds"] for item in run.options[ZIP_LAYOUT]["panels"]],
                         [[300, 400, 2047.5, 2185.], [700, 3600, 2447.5, 5385.]])

    def test_positioned_layout_imports_group_and_lock_and_moves_as_one_object(self):
        from copy import deepcopy

        from PySide6.QtCore import QPoint
        from PySide6.QtTest import QTest
        from analisi.legacy_restore import SAVED_BINARY_LAYOUT
        from analisi.legacy_zip_layout import ZIP_LAYOUT
        from test_legacy_zip_sparse_xy import _write
        from trama_qt.project import Project
        from trama_qt.strings import qt

        source = self.folder / "grouped-and-locked.pzt"
        _write(source, layout_link=9, second_source=True, grouped=True, locked_panels=(0, 1))
        window = self.window
        window.open_path(source)
        self.wait()
        project = window.project
        index, = [i for i, run in enumerate(project.runs) if run.method == SAVED_BINARY_LAYOUT]
        run = project.runs[index]
        window.open_sheet(("saved-layout", index))
        self.wait()
        before = deepcopy(run.options[ZIP_LAYOUT])
        self.assertEqual(before["arrangement"], {"groups": [[0, 1]], "locked": [0, 1]})
        connections = project.layout_panel_graphs(run)
        self.assertTrue(connections)

        def click_panel(index, modifier=Qt.KeyboardModifier.NoModifier):
            window.plot_tools.fit_action.setChecked(True)
            self.app.processEvents()
            controller = window.page.positioned_selection
            canvas = controller.canvas
            left, top, right, bottom = controller._boundary((index,))
            point = QPoint(round((left + right) * canvas.width() / (2 * canvas.paper[0])),
                           round((top + bottom) * canvas.height() / (2 * canvas.paper[1])))
            QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, modifier, point)
            return canvas, point

        canvas, point = click_panel(0)
        self.assertEqual(window.page.positioned_selection.selected, {0, 1})
        self.assertEqual(len(canvas.selection_rectangles), 1)
        self.assertFalse(canvas.selection_handles)
        self.assertEqual(window.actions["layout_lock"].text(), qt("qt.layout_unlock"))
        self.assertFalse(window.actions["replace_layout_graph"].isEnabled())
        self.assertFalse(window.actions["layout_ungroup"].isEnabled())
        QTest.keyClick(canvas, Qt.Key.Key_Right)
        QTest.mousePress(canvas, Qt.MouseButton.LeftButton, pos=point)
        QTest.mouseMove(canvas, point + QPoint(20, 10))
        QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton, pos=point + QPoint(20, 10))
        self.assertEqual(run.options[ZIP_LAYOUT], before)
        self.assertFalse(project.put_imported_layout_panel(run, 0, None, None, occupied=True))
        self.assertFalse(project.position_imported_layout_panels(run, {(True, 0): (1, 1, 4, 2)}))

        window.actions["layout_lock"].trigger()
        self.assertEqual(run.options[ZIP_LAYOUT]["arrangement"], {"groups": [[0, 1]]})
        self.assertFalse(project.position_imported_layout_panels(run, {(True, 0): (1, 1, 4, 2)}))
        self.assertTrue(window.page.positioned_selection.canvas.selection_handles)
        QTest.keyClick(window.page.positioned_selection.canvas, Qt.Key.Key_Right)
        moved = deepcopy(run.options[ZIP_LAYOUT])
        for original, current in zip(before["panels"], moved["panels"], strict=True):
            for coordinate, (old, new) in enumerate(zip(original["bounds"], current["bounds"], strict=True)):
                self.assertAlmostEqual(new - old, 0 if coordinate % 2 else before["units_per_inch"] / 72)
        window.undo()
        self.assertEqual(run.options[ZIP_LAYOUT]["panels"], before["panels"])
        window.undo(redo=True)
        self.assertEqual(run.options[ZIP_LAYOUT], moved)
        click_panel(1)
        window.actions["layout_ungroup"].trigger()
        self.assertNotIn("arrangement", run.options[ZIP_LAYOUT])
        click_panel(0)
        self.assertEqual(window.page.positioned_selection.selected, {0})
        canvas, _ = click_panel(1, Qt.KeyboardModifier.ControlModifier)
        QTest.keyClick(canvas, Qt.Key.Key_G, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(run.options[ZIP_LAYOUT], moved)
        self.assertEqual(project.layout_panel_graphs(run), connections)

        saved = self.folder / "arranged.alab"
        project.save(saved)
        reopened = Project()
        reopened.load(saved)
        layout, = [item for item in reopened.runs if item.method == SAVED_BINARY_LAYOUT]
        self.assertEqual(layout.options[ZIP_LAYOUT], moved)

    def test_imported_layout_center_duplicate_and_stacking_in_preview_and_svg(self):
        from copy import deepcopy
        from io import BytesIO
        from xml.etree import ElementTree as ET

        from PySide6.QtCore import QPoint
        from PySide6.QtTest import QTest

        from analisi.legacy_layout_edit import LEGACY_PANEL_DATA
        from analisi.legacy_restore import SAVED_BINARY_LAYOUT
        from analisi.legacy_zip_layout import ZIP_LAYOUT
        from test_legacy_zip_sparse_xy import _write
        from trama_qt.project import Project

        source = self.folder / "stack.pzt"
        _write(source, layout_link=9, second_source=True, extended_page=True, arrow_direction=1,
               panel_bounds=((324, 324, 4155, 2638), (962, 4044, 4793, 6358)))
        window = self.window
        window.open_path(source)
        self.wait()
        project = window.project
        index, = [i for i, run in enumerate(project.runs) if run.method == SAVED_BINARY_LAYOUT]
        run = project.runs[index]
        window.open_sheet(("saved-layout", index))
        self.wait()
        window.plot_tools.fit_action.setChecked(True)
        self.app.processEvents()
        initial = deepcopy(run.options)

        def click_at_panel_center(panel):
            controller = window.page.positioned_selection
            canvas = controller.canvas
            left, top, right, bottom = controller._boundary((panel,))
            point = QPoint(round((left + right) * canvas.width() / (2 * canvas.paper[0])),
                           round((top + bottom) * canvas.height() / (2 * canvas.paper[1])))
            QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, pos=point)
            self.app.processEvents()
            return controller.selected

        def exported_order(figure):
            for number, panel in enumerate(figure.subfigs):
                panel.set_gid(f"panel-{number}")
            figure.artists[0].set_gid("connector")
            stream = BytesIO()
            figure.savefig(stream, format="svg")
            names = {"connector", *(f"panel-{number}" for number in range(3))}
            return [node.get("id") for node in ET.fromstring(stream.getvalue()).iter()
                    if node.get("id") in names]

        self.assertEqual(click_at_panel_center(0), {0})
        self.assertTrue(window.actions["layout_center_page"].isEnabled())
        window.actions["layout_center_page"].trigger()
        centered = deepcopy(run.options)
        old_page, page = initial[ZIP_LAYOUT], centered[ZIP_LAYOUT]
        width, height = (size * page["units_per_inch"] for size in page["paper"])
        before = [panel["bounds"] for panel in old_page["panels"]]
        after = [panel["bounds"] for panel in page["panels"]]
        self.assertAlmostEqual(after[0][0] + after[1][2], width)
        self.assertAlmostEqual(after[0][1] + after[1][3], height)
        for old, new in zip(before, after, strict=True):
            self.assertAlmostEqual(new[0] - old[0], -80.5)
            self.assertAlmostEqual(new[1] - old[1], 166)
        self.assertEqual(page["connectors"], old_page["connectors"])
        QTest.keyClick(window.page.positioned_selection.canvas, Qt.Key.Key_D, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(window.page.positioned_selection.selected, {2})
        duplicated = deepcopy(run.options)
        copied = duplicated[ZIP_LAYOUT]
        self.assertEqual(copied["panels"][:2], page["panels"])
        self.assertEqual(copied["panels"][2]["bounds"], [value + 50 for value in after[0]])
        self.assertEqual(duplicated[LEGACY_PANEL_DATA]["3"], initial[LEGACY_PANEL_DATA]["1"])
        self.assertEqual(exported_order(run.result.figure), ["panel-0", "panel-1", "connector", "panel-2"])
        self.assertEqual(click_at_panel_center(0), {2})
        window.actions["layout_back"].trigger()
        self.assertEqual(exported_order(run.result.figure), ["panel-2", "panel-0", "panel-1", "connector"])
        window.actions["layout_front"].trigger()
        self.assertEqual(run.options, duplicated)
        window.actions["layout_back"].trigger()
        self.assertEqual(click_at_panel_center(2), {0})
        window.undo()
        self.assertEqual(run.options, duplicated)
        window.undo(redo=True)
        self.assertEqual(run.options[ZIP_LAYOUT]["arrangement"]["layers"], [2, 0, 1, 3])
        saved = self.folder / "stacked-layout.alab"
        project.save(saved)
        reopened = Project()
        reopened.load(saved)
        restored, = [item for item in reopened.runs if item.method == SAVED_BINARY_LAYOUT]
        self.assertEqual(restored.options, run.options)
        self.assertEqual(reopened.layout_panel_graphs(restored)["3"], reopened.layout_panel_graphs(restored)["1"])

    def test_grouping_imported_nonadjacent_panels_keeps_the_unselected_foreground(self):
        from copy import deepcopy
        from io import BytesIO
        from xml.etree import ElementTree as ET

        from PySide6.QtCore import QPoint
        from PySide6.QtTest import QTest

        from analisi.legacy_restore import SAVED_BINARY_LAYOUT
        from analisi.legacy_zip_layout import ZIP_LAYOUT
        from test_legacy_zip_sparse_xy import _write
        from trama_qt.project import Project

        source = self.folder / "group-stacking.pzt"
        _write(source, layout_link=9, second_source=True, extended_page=True, arrow_direction=1,
               panel_bounds=((400, 600, 3000, 2400), (800, 2000, 3400, 3800), (1200, 3400, 3800, 5200)))
        window = self.window
        window.open_path(source)
        self.wait()
        project = window.project
        index, = [i for i, run in enumerate(project.runs) if run.method == SAVED_BINARY_LAYOUT]
        run = project.runs[index]
        window.open_sheet(("saved-layout", index))
        self.wait()
        window.plot_tools.fit_action.setChecked(True)
        self.app.processEvents()
        initial = deepcopy(run.options)
        links = project.layout_panel_graphs(run)

        def click(x, y, modifier=Qt.KeyboardModifier.NoModifier):
            controller = window.page.positioned_selection
            canvas = controller.canvas
            point = QPoint(round(x * canvas.width() / (600 * canvas.paper[0])),
                           round(y * canvas.height() / (600 * canvas.paper[1])))
            QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, modifier, point)
            self.app.processEvents()
            return controller.selected

        def action(key, modifiers=Qt.KeyboardModifier.ControlModifier):
            QTest.keyClick(window.page.positioned_selection.canvas, key, modifiers)
            self.app.processEvents()

        self.assertEqual(click(1400, 2335), {1})  # Panels 0 and 1 overlap here.
        self.assertEqual(click(1400, 900), {0})
        self.assertEqual(click(2400, 4700, Qt.KeyboardModifier.ControlModifier), {0, 2})
        action(Qt.Key.Key_G)
        grouped = deepcopy(run.options[ZIP_LAYOUT])
        self.assertEqual(grouped["arrangement"], {"groups": [[0, 2]], "layers": [1, 0, 2, 3]})
        self.assertEqual(grouped["panels"], initial[ZIP_LAYOUT]["panels"])
        self.assertEqual(grouped["connectors"], initial[ZIP_LAYOUT]["connectors"])
        self.assertEqual(click(1400, 2335), {0, 2})
        self.assertEqual(click(2400, 3550), {0, 2})  # The original foreground within the group is retained.

        figure = run.result.figure
        for number, panel in enumerate(figure.subfigs):
            panel.set_gid(f"panel-{number}")
        figure.artists[0].set_gid("connector")
        stream = BytesIO()
        figure.savefig(stream, format="svg")
        tags = {"connector", *(f"panel-{number}" for number in range(3))}
        self.assertEqual([node.get("id") for node in ET.fromstring(stream.getvalue()).iter()
                          if node.get("id") in tags], ["panel-1", "panel-0", "panel-2", "connector"])

        window.undo()
        self.assertEqual(run.options, initial)
        window.undo(redo=True)
        self.assertEqual(run.options[ZIP_LAYOUT], grouped)
        self.assertEqual(click(1400, 900), {0, 2})
        self.assertEqual(click(1000, 2700, Qt.KeyboardModifier.ControlModifier), {0, 1, 2})
        action(Qt.Key.Key_G)
        self.assertEqual(run.options[ZIP_LAYOUT]["arrangement"],
                         {"groups": [[0, 1, 2]], "layers": [1, 0, 2, 3]})
        action(Qt.Key.Key_G, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
        self.assertEqual(run.options[ZIP_LAYOUT]["arrangement"], {"layers": [1, 0, 2, 3]})
        self.assertEqual(project.layout_panel_graphs(run), links)
        saved = self.folder / "stacked-groups.alab"
        project.save(saved)
        reopened = Project()
        reopened.load(saved)
        restored, = [item for item in reopened.runs if item.method == SAVED_BINARY_LAYOUT]
        self.assertEqual(restored.options, run.options)

    def test_imported_graph_and_connector_move_copy_and_lock_together(self):
        from copy import deepcopy
        from io import BytesIO

        from PySide6.QtCore import QPoint
        from PySide6.QtTest import QTest

        from analisi.legacy_restore import SAVED_BINARY_LAYOUT
        from analisi.legacy_zip_layout import ZIP_LAYOUT
        from test_legacy_zip_sparse_xy import _write
        from trama_qt.project import Project, compute

        source = self.folder / "graph-and-arrow.pzt"
        _write(source, layout_link=9, second_source=True, extended_page=True, arrow_direction=2,
               panel_bounds=((324, 324, 4155, 2637), (962, 4044, 4793, 6357)),
               grouped_connector=((1108, 3742), (3397, 3163)))
        window = self.window
        window.open_path(source)
        self.wait()
        project = window.project
        index, = [i for i, run in enumerate(project.runs) if run.method == SAVED_BINARY_LAYOUT]
        run = project.runs[index]
        window.open_sheet(("saved-layout", index))
        self.wait()
        window.plot_tools.fit_action.setChecked(True)
        self.app.processEvents()
        initial = deepcopy(run.options)
        layout = initial[ZIP_LAYOUT]
        self.assertEqual(layout["arrangement"], {"groups": [[1, 2]]})
        self.assertEqual(layout["connectors"][0]["arrow_ends"], [0])

        def point(x, y):
            canvas = window.page.positioned_selection.canvas
            return canvas, QPoint(round(x * canvas.width() / (600 * canvas.paper[0])),
                                  round(y * canvas.height() / (600 * canvas.paper[1])))

        canvas, p = point(2253, 3452)
        QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, pos=p)
        self.assertEqual(window.page.positioned_selection.selected, {1, 2})
        QTest.mousePress(canvas, Qt.MouseButton.LeftButton, pos=p)
        QTest.mouseMove(canvas, p + QPoint(16, 11), delay=25)
        QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton, pos=p + QPoint(16, 11))
        self.app.processEvents()

        moved = deepcopy(run.options)
        scene = moved[ZIP_LAYOUT]
        self.assertEqual(scene["panels"][0], layout["panels"][0])
        before, after = layout["panels"][1]["bounds"], scene["panels"][1]["bounds"]
        dx, dy = after[0] - before[0], after[1] - before[1]
        self.assertGreater(dx, 0)
        self.assertGreater(dy, 0)
        old_arrow, arrow = layout["connectors"][0], scene["connectors"][0]
        for (x, y), (x1, y1) in zip(old_arrow["ends"], arrow["ends"], strict=True):
            self.assertAlmostEqual(x1 - x, dx)
            self.assertAlmostEqual(y1 - y, dy)
        self.assertEqual(arrow["thickness"], old_arrow["thickness"])
        self.assertEqual(arrow["arrow_ends"], old_arrow["arrow_ends"])
        self.assertFalse(project.position_imported_layout_panels(run, {(None, 0): (1, 4, 2, 5)}))

        window.actions["layout_lock"].trigger()
        self.assertEqual(run.options[ZIP_LAYOUT]["arrangement"]["locked"], [1, 2])
        QTest.keyClick(window.page.positioned_selection.canvas, Qt.Key.Key_Right)
        self.assertEqual(run.options[ZIP_LAYOUT]["connectors"], scene["connectors"])
        window.actions["layout_lock"].trigger()
        self.assertEqual(run.options, moved)
        window.actions["layout_duplicate"].trigger()
        copy = run.options[ZIP_LAYOUT]
        self.assertEqual(window.page.positioned_selection.selected, {2, 4})
        self.assertEqual(copy["arrangement"]["groups"], [[1, 3], [2, 4]])
        self.assertEqual(copy["connectors"][1], {**arrow, "ends": [[x + 50, y + 50] for x, y in arrow["ends"]]})
        self.assertIs(project.layout_panel_graphs(run)["2"], project.layout_panel_graphs(run)["3"])

        saved = self.folder / "group-with-arrow.alab"
        project.save(saved)
        reopened = Project()
        reopened.load(saved)
        restored, = [item for item in reopened.runs if item.method == SAVED_BINARY_LAYOUT]
        self.assertEqual(restored.options, run.options)
        result = compute(restored, reopened.input_frame(restored), layout_data=reopened.layout_panel_data(restored))
        self.assertEqual(len(result.figure.trama_layout_connectors), 2)
        svg = BytesIO()
        result.figure.savefig(svg, format="svg")
        self.assertEqual(svg.getvalue().count(b"stroke: #236789"), 2)
        window.undo()
        self.assertEqual(run.options, moved)

    def test_imported_layout_note_can_be_added_removed_and_reopened(self):
        from copy import deepcopy
        from io import BytesIO

        from PySide6.QtCore import QTimer
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QDialogButtonBox

        from analisi.legacy_restore import SAVED_BINARY_LAYOUT
        from analisi.legacy_zip_layout import ZIP_LAYOUT
        from test_legacy_zip_sparse_xy import _layout_text, _write
        from trama_qt.project import Project, compute

        source = self.folder / "annotation-layout.pzt"
        _write(source, layout_link=9, layout_text=_layout_text("Original note"))
        window = self.window
        window.open_path(source)
        self.wait()
        index, = (i for i, run in enumerate(window.project.runs) if run.method == SAVED_BINARY_LAYOUT)
        window.open_sheet(("saved-layout", index))
        self.wait()
        run = window.project.runs[index]
        action = window.actions["insert_layout_text"]
        self.assertIn(action, window.command_menus["Insert"].actions())
        self.assertTrue(action.isEnabled())
        window.page.positioned_selection.select((0,))
        window.actions["layout_front"].trigger()
        before = deepcopy(run.options)

        QTimer.singleShot(0, lambda: self.app.activeModalWidget().reject())
        action.trigger()
        self.assertEqual(run.options, before)

        checked = []

        def enter_note():
            dialog = self.app.activeModalWidget()
            try:
                ok = dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok)
                checked.append(not ok.isEnabled())
                QTest.keyClicks(dialog.editor, "New layout note")
                QTest.keyClick(dialog.editor, Qt.Key.Key_Tab)
                checked.append(dialog.focusWidget() is ok)
                QTest.keyClick(ok, Qt.Key.Key_Return)
            finally:
                if dialog.isVisible():
                    dialog.reject()

        QTimer.singleShot(0, enter_note)
        action.trigger()
        self.assertEqual(checked, [True, True])
        added = deepcopy(run.options)
        layout = added[ZIP_LAYOUT]
        old, note = layout["texts"]
        self.assertEqual(old, before[ZIP_LAYOUT]["texts"][0])
        self.assertEqual(note["text"], "New layout note")
        self.assertAlmostEqual((note["bounds"][0] + note["bounds"][2]) / 2, 2550)
        self.assertAlmostEqual((note["bounds"][1] + note["bounds"][3]) / 2, 3300)
        self.assertEqual(layout["arrangement"]["layers"], [1, 2, 3, 0, 4])
        self.assertEqual(window.page.positioned_selection.selected, {4})
        window.undo()
        self.assertEqual(run.options, before)
        window.undo(redo=True)
        self.assertEqual(run.options, added)

        window.page.positioned_selection.select((4,))
        window.actions["layout_lock"].trigger()
        self.assertFalse(window.actions["remove_layout_text"].isEnabled())
        window.actions["layout_lock"].trigger()
        QTest.keyClick(window.page.positioned_selection.canvas, Qt.Key.Key_Delete)
        self.app.processEvents()
        self.assertEqual(run.options, before)
        window.undo()
        self.assertEqual(run.options, added)

        saved = self.folder / "annotation-layout.alab"
        window.project.save(saved)
        reopened = Project()
        reopened.load(saved)
        restored, = (item for item in reopened.runs if item.method == SAVED_BINARY_LAYOUT)
        self.assertEqual(restored.options, added)
        figure = compute(restored, reopened.input_frame(restored), layout_data=reopened.layout_panel_data(restored)).figure
        svg = BytesIO()
        figure.savefig(svg, format="svg")
        self.assertIn(b"New layout note", svg.getvalue())

    def test_imported_layout_text_can_be_edited_and_grouped_without_losing_its_style(self):
        from copy import deepcopy

        from PySide6.QtCore import QPoint, QTimer
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QDialogButtonBox, QTextEdit

        from analisi.legacy_restore import SAVED_BINARY_LAYOUT
        from analisi.legacy_zip_layout import ZIP_LAYOUT
        from test_legacy_zip_sparse_xy import _layout_text, _write
        from trama_qt.project import Project, compute

        source = self.folder / "labelled-layout.pzt"
        _write(source, layout_link=9, layout_text=_layout_text("Study note", emphasis=3))
        window = self.window
        window.open_path(source)
        self.wait()
        project = window.project
        index, = [i for i, run in enumerate(project.runs) if run.method == SAVED_BINARY_LAYOUT]
        window.open_sheet(("saved-layout", index))
        self.wait()
        window.plot_tools.fit_action.setChecked(True)
        self.app.processEvents()
        run = project.runs[index]
        start = deepcopy(run.options[ZIP_LAYOUT])
        action = window.actions["edit_layout_text"]
        from trama_qt.classic_bar import command_submenu
        self.assertIn(action, command_submenu(window, "Change", "qt.menu_layout").actions())
        self.assertFalse(action.isEnabled())
        canvas = window.page.positioned_selection.canvas
        point = QPoint(round(1800 * canvas.width() / 5100), round(1970 * canvas.height() / 6600))
        QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, pos=point)
        self.assertEqual(window.page.positioned_selection.selected, {3})
        self.assertTrue(action.isEnabled())
        focus_moved = []

        def edit_note():
            dialog = self.app.activeModalWidget()
            try:
                editor = dialog.findChild(QTextEdit)
                cursor = editor.textCursor()
                cursor.insertText("Revised µmol $")
                QTest.keyClick(editor, Qt.Key.Key_Tab)
                confirm = dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok)
                focus_moved.append(dialog.focusWidget() is confirm)
                if focus_moved[-1]:
                    QTest.keyClick(confirm, Qt.Key.Key_Return)
            finally:
                if dialog.isVisible():
                    dialog.reject()

        QTimer.singleShot(0, edit_note)
        action.trigger()
        self.assertEqual(focus_moved, [True])
        edited = deepcopy(run.options[ZIP_LAYOUT])
        text, = edited["texts"]
        self.assertEqual(text["bounds"][:2], start["texts"][0]["bounds"][:2])
        self.assertEqual((text["text"], text["size"], text["bold"], text["italic"]), ("Revised µmol $", 20, True, True))
        window.undo()
        self.assertEqual(run.options[ZIP_LAYOUT], start)
        window.undo(redo=True)
        self.assertEqual(run.options[ZIP_LAYOUT], edited)

        window.page.positioned_selection.select((0, 3))
        window.actions["layout_group"].trigger()
        before_move = deepcopy(run.options[ZIP_LAYOUT])
        QTest.keyClick(window.page.positioned_selection.canvas, Qt.Key.Key_Right)
        after_move = deepcopy(run.options[ZIP_LAYOUT])
        self.assertEqual(after_move["arrangement"]["groups"], [[0, 3]])
        shift = after_move["panels"][0]["bounds"][0] - before_move["panels"][0]["bounds"][0]
        self.assertGreater(shift, 0)
        self.assertAlmostEqual(after_move["texts"][0]["bounds"][0] - before_move["texts"][0]["bounds"][0], shift)
        self.assertEqual(after_move["texts"][0]["size"], text["size"])

        window.actions["layout_lock"].trigger()
        self.assertFalse(project.edit_imported_layout_text(run, 0, "Locked"))
        window.actions["layout_lock"].trigger()
        window.actions["layout_duplicate"].trigger()
        layout = run.options[ZIP_LAYOUT]
        self.assertEqual([record["text"] for record in layout["texts"]], ["Revised µmol $"] * 2)
        self.assertEqual(layout["arrangement"]["groups"], [[0, 4], [2, 5]])
        saved = self.folder / "labelled-layout.alab"
        project.save(saved)
        reopened = Project()
        reopened.load(saved)
        restored, = [item for item in reopened.runs if item.method == SAVED_BINARY_LAYOUT]
        result = compute(restored, reopened.input_frame(restored), layout_data=reopened.layout_panel_data(restored))
        self.assertEqual([artist.get_text() for artist in result.figure.trama_layout_texts], ["Revised µmol $"] * 2)
        self.assertEqual(restored.options, run.options)

    def test_imported_layout_note_edits_preserve_mixed_emphasis(self):
        from PySide6.QtCore import QTimer
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QPushButton

        from analisi.legacy_restore import SAVED_BINARY_LAYOUT
        from analisi.legacy_zip_layout import ZIP_LAYOUT
        from test_legacy_zip_sparse_xy import _layout_text, _write
        from trama_qt.project import Project

        source = self.folder / "mixed-emphasis.pzt"
        note = _layout_text("Dose was doubled", style_changes=((9, 3),), size=28, font_id=1)
        _write(source, layout_link=9, layout_text=note, layout_fonts=("Arial", "Calibri"))
        window = self.window
        window.open_path(source)
        self.wait()
        index, = (i for i, run in enumerate(window.project.runs) if run.method == SAVED_BINARY_LAYOUT)
        window.open_sheet(("saved-layout", index))
        self.wait()
        selection = window.page.positioned_selection
        selection.select((3,))
        run = window.project.runs[index]
        before = run.options[ZIP_LAYOUT]["texts"][0]
        chosen = []

        def edit_note():
            dialog = self.app.activeModalWidget()
            try:
                self.assertEqual(dialog.font_settings(), ("Calibri", 28))
                self.assertEqual(dialog.alignment.currentData(), "left")
                dialog.alignment.setCurrentIndex(dialog.alignment.findData("right"))
                self.assertEqual(dialog.editor.document().defaultTextOption().alignment(),
                                 Qt.AlignmentFlag.AlignRight)
                family = next(dialog.family.itemText(i) for i in range(dialog.family.count())
                              if dialog.family.itemText(i) != "Calibri")
                dialog.family.setCurrentText(family)
                dialog.size.setValue(31.5)
                chosen.append(family)
                QTest.keyClick(dialog.editor, Qt.Key.Key_End)
                for _ in range(7):
                    QTest.keyClick(dialog.editor, Qt.Key.Key_Left, Qt.KeyboardModifier.ShiftModifier)
                QTest.keyClicks(dialog.editor, "halved")
                for _ in range(6):
                    QTest.keyClick(dialog.editor, Qt.Key.Key_Left, Qt.KeyboardModifier.ShiftModifier)
                dialog.findChild(QPushButton, "layoutNoteEmphasisUnderline").click()
                dialog.accept()
            finally:
                if dialog.isVisible():
                    dialog.reject()

        QTimer.singleShot(0, edit_note)
        window.actions["edit_layout_text"].trigger()
        after = run.options[ZIP_LAYOUT]["texts"][0]
        self.assertEqual(after["text"], "Dose was halved")
        self.assertEqual(after["note_styles"], [[0, 9, 1], [9, 15, 7]])
        self.assertEqual((after["font"], after["size"]), (chosen[0], 31.5))
        self.assertEqual(after["align"], "right")
        left, top, right, _ = after["bounds"]
        self.assertEqual(top, before["bounds"][1])
        self.assertAlmostEqual(right, max(before["bounds"][2], right - left))
        window.undo()
        self.assertEqual(run.options[ZIP_LAYOUT]["texts"][0], before)
        window.undo(redo=True)
        saved = self.folder / "mixed-emphasis.alab"
        window.project.save(saved)
        reopened = Project()
        reopened.load(saved)
        restored, = (item for item in reopened.runs if item.method == SAVED_BINARY_LAYOUT)
        self.assertEqual(restored.options[ZIP_LAYOUT]["texts"][0], after)

    def test_layout_note_keeps_unedited_point_size_after_rounding_the_control(self):
        from trama_qt.layout_note_dialog import LayoutNoteDialog

        size = 28.12345
        dialog = LayoutNoteDialog(self.window, {"text": "Resized note", "size": size})
        self.addCleanup(dialog.deleteLater)
        self.assertEqual(dialog.size.value(), 28.123)
        self.assertEqual(dialog.font_settings(), ("Arial", size))

    def test_imported_layout_duplicate_mixed_group_preserves_slots_and_overlap(self):
        from analisi.legacy_restore import SAVED_BINARY_LAYOUT
        from analisi.legacy_zip_layout import ZIP_LAYOUT
        from test_legacy_zip_sparse_xy import _write

        source = self.folder / "copy-group.pzt"
        _write(source, layout_link=8, extended_page=True, empty_slot=1, grouped=True, locked_panels=(0, 1),
               panel_bounds=((324, 324, 4155, 2638), (324, 324, 4155, 2638)),
               media=[{"@class": "MediaObject", "uid": "empty", "fenID": 1, "representations": []}])
        window = self.window
        window.open_path(source)
        self.wait()
        project = window.project
        index, = [i for i, run in enumerate(project.runs) if run.method == SAVED_BINARY_LAYOUT]
        run = project.runs[index]
        window.open_sheet(("saved-layout", index))
        self.wait()
        window.page.positioned_selection.select((0,))
        self.assertFalse(window.actions["layout_center_page"].isEnabled())
        window.actions["layout_duplicate"].trigger()
        layout = run.options[ZIP_LAYOUT]
        self.assertEqual(window.page.positioned_selection.selected, {1, 3})
        self.assertEqual(layout["arrangement"], {"groups": [[0, 2], [1, 3]], "locked": [0, 2],
                                                 "layers": [0, 2, 4, 1, 3]})
        self.assertEqual(layout["panels"][1]["bounds"], layout["placeholders"][1]["bounds"])
        self.assertEqual(layout["panels"][1]["bounds"], [value + 50 for value in layout["panels"][0]["bounds"]])
        self.assertTrue(project.put_imported_layout_panel(run, 1, None, None, occupied=True))
        self.assertEqual(run.options[ZIP_LAYOUT]["arrangement"]["layers"], [0, 1, 4, 3, 2])
        graph = next(item for item in project.imported_layout_candidates() if item.title == "Signals")
        window.open_sheet(("graph", project.runs.index(graph)))
        self.wait()
        self.assertTrue(project.put_imported_layout_panel(run, 2, graph, graph.result.figure))
        self.assertEqual(run.options[ZIP_LAYOUT]["arrangement"], layout["arrangement"])

    def test_positioned_groups_follow_slots_when_a_graph_is_cleared_and_refilled(self):
        from analisi.legacy_restore import SAVED_BINARY_LAYOUT
        from analisi.legacy_zip_layout import ZIP_LAYOUT
        from test_legacy_zip_sparse_xy import _write

        source = self.folder / "arrange-and-refill.pzt"
        _write(source, layout_link=9, second_source=True, grouped=True)
        window = self.window
        window.open_path(source)
        self.wait()
        project = window.project
        index, = [i for i, run in enumerate(project.runs) if run.method == SAVED_BINARY_LAYOUT]
        run = project.runs[index]
        window.open_sheet(("saved-layout", index))
        self.wait()
        original = run.options[ZIP_LAYOUT]["panels"][0]["bounds"].copy()
        run.options[ZIP_LAYOUT]["placeholders"] = [{"bounds": [400, 4600, 4000, 5600]}]
        graph_index, = [i for i, item in enumerate(project.runs) if item.title == "Signals" and item is not run]
        graph = project.runs[graph_index]
        window.open_sheet(("graph", graph_index))
        self.wait()
        self.assertTrue(project.put_imported_layout_panel(run, 0, None, None, occupied=True))
        cleared = run.options[ZIP_LAYOUT]
        self.assertEqual(cleared["placeholders"][1]["bounds"], original)
        self.assertEqual(cleared["arrangement"], {"groups": [[0, 2]]})
        self.assertTrue(project.put_imported_layout_panel(run, 1, graph, graph.result.figure))
        refilled = run.options[ZIP_LAYOUT]
        self.assertEqual(refilled["arrangement"], {"groups": [[0, 1]]})
        self.assertEqual(refilled["panels"][1]["slot_bounds"], original)
        self.assertEqual(project.layout_panel_graphs(run)["2"], graph)

    def test_grouped_zip_import_keeps_the_graph_link_and_editable_interval(self):
        from analisi.category_graphs import BOTH_INTERVALS, INTERVAL_DIRECTION, SERIES_PLACEMENT, STACK_PREVIOUS, UPPER_INTERVAL
        from test_legacy_zip_grouped import write_fixture
        from trama_qt.analysis_dialog import AnalysisDialog

        source = self.folder / "grouped.pzt"
        write_fixture(source)
        self.window.open_path(source)
        self.wait()
        self.assertEqual(self.window.selected, ("graph", 0))
        run, = self.window.project.runs
        self.assertEqual(run.options[SERIES_PLACEMENT], {"B": STACK_PREVIOUS, "D": STACK_PREVIOUS})
        frame = self.window.project.input_frame(run)
        dialog = AnalysisDialog(self.window, frame, current=(run.method, run.options), only=run.method)
        self.addCleanup(dialog.deleteLater)
        self.assertTrue(dialog.focus_field(INTERVAL_DIRECTION))
        control = dialog.controls[INTERVAL_DIRECTION][1]
        self.assertEqual(control.currentData(), UPPER_INTERVAL)
        self.assertNotIn(INTERVAL_DIRECTION, dialog.hidden)
        control.setCurrentIndex(control.findData(BOTH_INTERVALS))
        self.assertEqual(dialog.options()[INTERVAL_DIRECTION], BOTH_INTERVALS)
        interval = dialog.controls["Interval"][1]
        interval.setCurrentIndex(interval.findData("None"))
        self.assertIn(INTERVAL_DIRECTION, dialog.hidden)
        dialog.reject()
        self.assertEqual(run.options[INTERVAL_DIRECTION], UPPER_INTERVAL)
        self.window.open_sheet(("data", run.title))
        self.assertTrue(self.window.edit_cell(run.title, 0, 2, "9"))
        self.wait()
        self.window.open_sheet(("graph", 0))
        self.wait()
        handles = run.result.figure.axes[0]._tramastat_grouped["handles"]
        self.assertEqual(handles["B"].patches[0].get_y(), 5.)

    def test_grouped_binary_import_connects_the_original_worksheet_to_its_graph(self):
        from test_legacy_binary_grouped import write_binary_fixture

        source = self.folder / "older.pzf"
        write_binary_fixture(source)
        self.window.open_path(source)
        self.assertEqual(self.window.selected, ("data", "Visits"))
        self.assertTrue(self.window.edit_cell("Visits", 0, 2, "9"))
        self.wait()
        self.window.open_sheet(("graph", 0))
        self.wait()
        run, = self.window.project.runs
        bars = run.result.figure.axes[0]._tramastat_grouped["handles"]
        self.assertEqual(bars["B"].patches[0].get_y(), 5.)

    def test_recent_grouped_binary_import_recalculates_its_graph_and_keeps_its_note(self):
        from unittest.mock import patch

        from analisi.category_graphs import AS_GRAPH, BOTH_INTERVALS, LOWER_INTERVAL
        from test_legacy_binary_grouped import write_binary_fixture
        from trama_qt.graph_format import GraphFormatDialog

        source = self.folder / "current.pzf"
        write_binary_fixture(source, recent_binary=True, directions=(1, 2, 0, 2))
        self.window.open_path(source)
        self.assertEqual(self.window.selected, ("data", "Visits"))
        self.assertTrue(self.window.edit_cell("Visits", 0, 2, "9"))
        self.wait()
        self.window.open_sheet(("graph", 0))
        self.wait()
        run, = self.window.project.runs
        bars = run.result.figure.axes[0]._tramastat_grouped["handles"]
        self.assertEqual(bars["B"].patches[0].get_y(), 5.)
        for name, bounds in (("A", [1., 5.]), ("B", [9., 11.]), ("C", [3., 4.])):
            self.assertEqual(bars[name]._tramastat_grouped_series["errorbar"].lines[2][0]
                             .get_segments()[0][:, 1].tolist(), bounds)
        self.assertEqual(self.window.worksheet_notes.editor.notes.toPlainText(), "Check the stacked intervals.")
        self.window.close_worksheet_notes()

        expected = {"A": LOWER_INTERVAL, "B": BOTH_INTERVALS, "C": AS_GRAPH}
        choices = {}

        def check_format(dialog):
            for name in expected:
                index = dialog.selector.findText(name)
                self.assertGreaterEqual(index, 0)
                dialog.selector.setCurrentIndex(index)
                choices[name] = dialog.grouped_interval.value()
            return GraphFormatDialog.DialogCode.Rejected

        with patch.object(GraphFormatDialog, "exec", check_format):
            self.window.format_graph()
        self.assertEqual(choices, expected)

    def test_grouped_drawing_order_reverses_without_reversing_the_legend_and_reopens(self):
        from unittest.mock import patch
        from analisi.category_graphs import GROUPED_SERIES_ORDER, SERIES_PLACEMENT, STACK_PREVIOUS, grouped_graph_metadata
        from test_legacy_zip_grouped import write_fixture
        from trama_qt.series_order import SeriesOrderDialog

        source = self.folder / "grouped.pzt"
        write_fixture(source)
        self.window.open_path(source)
        self.wait()
        run, = self.window.project.runs
        expected = {"B": STACK_PREVIOUS, "D": STACK_PREVIOUS}

        def move(dialog):
            self.assertEqual([dialog.list.item(i).text() for i in range(dialog.list.count())], list("ABCD"))
            dialog.list.setCurrentRow(3)
            dialog.move(-1)
            dialog.accept()
            return dialog.DialogCode.Accepted

        order = self.window.actions["series_drawing_order"]
        self.assertTrue(order.isEnabled())
        with patch.object(SeriesOrderDialog, "exec", move):
            order.trigger()
        self.assertEqual(run.options[GROUPED_SERIES_ORDER], list("ABDC"))
        self.window.actions["reverse_series_drawing_order"].trigger()
        self.assertEqual(run.options[GROUPED_SERIES_ORDER], list("CDBA"))
        self.window.actions["undo"].trigger()
        self.assertEqual(run.options[GROUPED_SERIES_ORDER], list("ABDC"))
        self.window.actions["redo"].trigger()
        self.assertEqual(run.options[GROUPED_SERIES_ORDER], list("CDBA"))
        self.assertEqual(run.options[SERIES_PLACEMENT], expected)
        saved = self.folder / "order.alab"
        self.window.project.save(saved)
        self.window.open_path(saved)
        self.window.open_sheet(("graph", 0))
        self.wait()
        restored, = self.window.project.runs
        axes, = restored.result.figure.axes
        self.assertEqual(grouped_graph_metadata(axes)["series_order"], list("CDBA"))
        self.assertEqual([label.get_text() for label in axes.get_legend().get_texts()], list("ABCD"))

    def test_curve_pipeline_shows_only_applicable_fields_and_saves_canonical_values(self):
        from PySide6.QtWidgets import QLabel
        from analisi import curve_pipeline as cp
        from analisi.curve_pipeline_dialog import NOTE_KEYS
        from analisi.i18n import active_language, set_language
        from trama_qt.analysis_dialog import AnalysisDialog

        self.addCleanup(set_language, active_language())
        set_language("it")
        frame = pd.DataFrame({"X": [0, 1, 2, 3, 4], "Y": [1, 2, 3, 4, 5]})
        dialog = AnalysisDialog(self.window, frame, only=cp.CURVE_METHOD)
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()

        def choose(field, value):
            widget = dialog.controls[field][1]
            widget.setCurrentIndex(widget.findData(value))

        def shown_notes():
            return [note.text() for note in dialog.findChildren(QLabel)
                    if not note.isHidden() and note.text() in {tr(key) for key in NOTE_KEYS}]

        choose("X", "X")
        choose("Y", "Y")
        dialog.controls["LOWESS fraction"][1].setText("0,6")
        self.assertEqual(dialog.options(), {"X": "X", "Y": "Y", "Method": "LOWESS", "LOWESS fraction": 0.6})
        self.assertEqual(shown_notes(), [])

        choose("Method", cp.PIPELINE)
        self.assertEqual(shown_notes(), [tr(NOTE_KEYS[0])])
        choose(cp.OPERATION, cp.CUMULATIVE)
        choose(cp.SMOOTHING, cp.SAVITZKY_GOLAY)
        dialog.controls[cp.BASELINE][1].setText("1,25")
        self.assertEqual(shown_notes(), [tr(key) for key in NOTE_KEYS])
        self.assertEqual(set(dialog.options()), {"X", "Y", "Method", *cp.PIPELINE_FIELDS})
        choose("Method", "LOWESS")
        self.assertEqual(dialog.options()["LOWESS fraction"], 0.6)
        choose("Method", cp.PIPELINE)
        dialog.run_button.click()
        self.assertIsNotNone(dialog.result, dialog.banner.text())
        method, options = dialog.result
        self.assertEqual(method, cp.CURVE_METHOD)
        self.assertEqual(options[cp.BASELINE], 1.25)
        self.assertEqual(options[cp.SMOOTHING], cp.SAVITZKY_GOLAY)

    def test_analysis_column_search_finds_literal_names_and_preserves_checked_factors(self):
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QLabel, QLineEdit
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.strings import qt

        data = {"Response": [1., 2., 4., 8.], "Group": ["A", "B"] * 2,
                "Dòse [$]": ["Low", "Low", "High", "High"]}
        data.update({f"Batch {i}": ["M", "N"] * 2 for i in range(12)})
        dialog = AnalysisDialog(self.window, pd.DataFrame(data), only="Multifactor ANOVA",
                                current=("Multifactor ANOVA", {"Response": "Response", "Factors": ["Group", "Dòse [$]"]}))
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        dialog.activateWindow()
        self.assertTrue(QTest.qWaitForWindowActive(dialog))
        search = dialog.findChild(QLineEdit, "analysisColumnSearch")
        self.assertIsNotNone(search)
        self.assertTrue(search.isClearButtonEnabled())
        before = dialog.options()
        factors = dialog.controls["Factors"][1]
        height = factors.maximumHeight()
        search.setText("dose [$]")
        visible = [factors.item(i).text() for i in range(factors.count()) if not factors.item(i).isHidden()]
        self.assertEqual(visible, ["Dòse [$]"])
        self.assertLess(factors.maximumHeight(), height)
        factor_caption = dialog.rows["Factors"][0].text()
        response_caption = dialog.rows["Response"][0].text()
        hidden = qt("qt.filtered_selection", fields=f"{factor_caption} (1) · {response_caption} (1)")
        self.assertIn(hidden, [label.text() for label in dialog.findChildren(QLabel) if label.isVisible()])
        self.assertEqual(dialog.options(), before)
        search.setFocus()
        self.app.processEvents()
        self.assertTrue(search.hasFocus())
        QTest.keyClick(search, Qt.Key.Key_Return)
        self.assertIs(dialog.focusWidget(), factors)
        self.assertTrue(dialog.isVisible())
        self.assertEqual(factors.currentItem().text(), "Dòse [$]")
        search.clear()
        self.assertTrue(all(not factors.item(i).isHidden() for i in range(factors.count())))
        self.assertEqual(factors.maximumHeight(), height)

    def test_paired_proportions_accepts_both_input_formats_and_reopens_the_recipe(self):
        from unittest.mock import patch
        from analisi import paired_proportions as paired
        from analisi.i18n import active_language, set_language
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.window import MainWindow

        self.addCleanup(set_language, active_language())
        set_language("it")
        self.window._ask = MainWindow._ask.__get__(self.window)
        counts = [[2, 5], [1, 3]]
        observations = [(before, after) for before in range(2) for after in range(2)
                        for _ in range(counts[before][after])]
        titles = self.window.project.add_tables({
            "Observations": pd.DataFrame(observations, columns=["Before", "After"]),
            "Matrix": pd.DataFrame({"Negative": [2, 1], "Positive": [5, 3]}),
        })

        def accept(dialog):
            dialog.show()
            self.app.processEvents()
            field = dialog.controls[paired.FORMAT][1]
            is_matrix = self.window.selected == ("data", titles[1])
            if is_matrix:
                field.setCurrentIndex(field.findData(paired.COUNT_MATRIX))
                self.assertEqual(field.currentText(), "Matrice dei conteggi")
                self.assertTrue(set(paired.OBSERVATION_FIELDS).isdisjoint(dialog.options()))
            else:
                self.assertEqual(field.currentText(), "Osservazioni")
                self.assertTrue(set(paired.MATRIX_FIELDS).isdisjoint(dialog.options()))
                if dialog.error_field is None:
                    self.assertEqual(dialog.options()[paired.POSITIVE], "1")
                    dialog.controls[paired.POSITIVE][1].setText("0")
                else:
                    self.assertEqual(dialog.error_field, paired.POSITIVE)
                    self.assertIs(dialog.focusWidget(), dialog.controls[paired.POSITIVE][1])
                    self.assertIn("Valore positivo", dialog.banner.text())
                    self.assertEqual(dialog.options()[paired.POSITIVE], "0")
                    dialog.controls[paired.POSITIVE][1].setText("1")
            dialog.controls[paired.GRAPH][1].setChecked(True)
            dialog.run_button.click()
            self.assertIsNotNone(dialog.result, dialog.banner.text())
            return dialog.DialogCode.Accepted

        with patch.object(AnalysisDialog, "exec", accept):
            for title in titles:
                self.window.show_sheet("data", title)
                self.window.analyze(method=paired.PAIRED_PROPORTIONS)
                self.wait()

        recipes = [run.options for run in self.window.project.runs]
        self.assertEqual([recipe[paired.FORMAT] for recipe in recipes], [paired.OBSERVATIONS, paired.COUNT_MATRIX])
        for run in self.window.project.runs:
            self.assertEqual(run.result.tables[paired.REPORT_SHEET].at["p", "Value"], 0.21875)
            self.assertEqual(run.result.tables[paired.COUNTS_SHEET].values.tolist(), counts)
            self.assertIsNotNone(run.result.figure)
        path = self.folder / "paired.alab"
        self.window.project.save(path)
        set_language("en")
        self.window.open_path(path)
        for index, run in enumerate(self.window.project.runs):
            self.window.open_sheet(("result", index))
            self.wait()
            self.assertEqual(run.options, recipes[index])
            self.assertEqual(run.result.tables[paired.REPORT_SHEET].at["p", "Value"], 0.21875)

    def test_power_planning_from_an_empty_project(self):
        from unittest.mock import patch
        from PySide6.QtWidgets import QFileDialog
        from analisi import power_plan as power
        from analisi.i18n import active_language, set_language
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.window import MainWindow

        self.addCleanup(set_language, active_language())
        set_language("it")
        self.window._ask = MainWindow._ask.__get__(self.window)
        action = self.window.actions["power"]
        self.assertTrue(action.isEnabled())

        with patch.object(AnalysisDialog, "exec", return_value=AnalysisDialog.DialogCode.Rejected):
            action.trigger()
        self.assertFalse(self.window.project.tables)
        self.assertFalse(self.window.project.dirty)

        def plan(dialog):
            dialog.show()
            self.app.processEvents()
            self.assertEqual([dialog.tabs.tabText(i) for i in range(3)], ["Disegno", "Effetto", "Curva"])
            for key, value in ((power.DESIGN, "Independent t"), (power.EFFECT_INPUT, power.MEANS)):
                box = dialog.controls[key][1]
                box.setCurrentIndex(box.findData(value))
            for key, text in ((power.MEAN_A, "5"), (power.MEAN_B, "7"), (power.COMMON_SD, "4,0"),
                              (power.TARGET, "0,8"), (power.SIZE, "unused"), (power.ALLOCATION, "2/3")):
                dialog.controls[key][1].setText(text)
            dialog.run_button.click()
            self.assertIsNone(dialog.result)
            self.assertEqual(dialog.error_field, power.ALLOCATION)
            self.assertIs(dialog.focusWidget(), dialog.controls[power.ALLOCATION][1])
            self.assertIn("Allocazione A:B", dialog.banner.text())
            dialog.controls[power.ALLOCATION][1].setText("4:6")
            dialog.controls[power.SHOW_CURVE][1].setChecked(True)
            dialog.run_button.click()
            self.assertIsNotNone(dialog.result, dialog.banner.text())
            return AnalysisDialog.DialogCode.Accepted

        with patch.object(AnalysisDialog, "exec", plan):
            action.trigger()
            self.wait()
        self.assertEqual(len(self.window.project.tables), 1)
        run, = self.window.project.runs
        self.assertEqual(run.options[power.ALLOCATION], "2:3")
        self.assertEqual(run.options[power.TARGET], .8)
        self.assertNotIn(power.SIZE, run.options)
        expected = (54, 81, 135, .8066126132756494)  # Frozen independent oracle for the 2:3 design.
        report = run.result.tables[power.METHOD]["Value"]
        for label, value in zip(("N A", "N B", "Total N", "Power"), expected):
            self.assertAlmostEqual(report[label], value, places=10)
        self.assertIn(power.CURVE_SHEET, run.result.tables)
        recipe = run.options.copy()
        path = self.folder / "power.alab"
        self.window.project.save(path)
        set_language("en")
        self.reopen(path)
        run, = self.window.project.runs
        self.assertEqual(run.options, recipe)
        matches = self.window.navigator.findItems(run.name, Qt.MatchFlag.MatchExactly | Qt.MatchFlag.MatchRecursive)
        self.assertIn(("graph", 0), [item.data(0, Qt.ItemDataRole.UserRole) for item in matches])
        self.window.open_sheet(("graph", 0))
        self.wait()
        self.assertEqual(run.result.tables[power.METHOD]["Value"].tolist(), report.tolist())
        svg = self.folder / "power.svg"
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(svg), "SVG (*.svg)")):
            self.window.export()
        self.assertIn("<svg", svg.read_text(encoding="utf-8"))

    def test_power_planning_accepts_multiline_means(self):
        from analisi import power_plan as power
        from trama_qt.analysis_dialog import AnalysisDialog

        dialog = AnalysisDialog(self.window, pd.DataFrame(), current=(power.METHOD, {}), only=power.METHOD)
        self.addCleanup(dialog.deleteLater)
        for key, value in ((power.DESIGN, "One-way ANOVA"), (power.EFFECT_INPUT, power.MEANS)):
            box = dialog.controls[key][1]
            box.setCurrentIndex(box.findData(value))
        dialog.controls[power.GROUP_MEANS][1].setPlainText("12\n13,5\n15\n16")
        dialog.controls[power.COMMON_SD][1].setText("5")
        dialog.controls[power.TARGET][1].setText("0,85")
        dialog.accept()
        self.assertIsNotNone(dialog.result, dialog.banner.text())
        self.assertEqual(dialog.result[1][power.GROUP_MEANS], "12; 13.5; 15; 16")
        self.assertNotIn(power.GROUPS, dialog.result[1])

    def test_cox_diagnostics_produce_the_chosen_graph_and_preserve_the_exact_ties_boundary(self):
        import json
        from unittest.mock import patch
        from analisi import cox_exact, cox_fit_diagnostics as dx, cox_outputs as cox
        from analisi.i18n import active_language, set_language
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.window import MainWindow

        self.addCleanup(set_language, active_language())
        set_language("it")
        self.window._ask = MainWindow._ask.__get__(self.window)
        source = ROOT / "tests" / "data" / "cox-fit-diagnostics"
        self.window.open_path(source / "followup.csv")

        def accept(dialog):
            dialog.show()
            self.app.processEvents()

            def choose(name, value):
                box = dialog.controls[name][1]
                position = box.findData(value)
                self.assertGreaterEqual(position, 0, (name, value))
                box.setCurrentIndex(position)

            for name, roles in (("Predictors", ("Dose", "Arm")), ("Categorical predictors", ("Arm",))):
                box = dialog.controls[name][1]
                for index in range(box.count()):
                    item = box.item(index)
                    item.setCheckState(Qt.CheckState.Checked if item.text() in roles else Qt.CheckState.Unchecked)
            choose(cox.GRAPH, dx.SCALED_GRAPH)
            dialog.run_button.click()
            self.assertIsNone(dialog.result)
            self.assertEqual(dialog.error_field, cox.GRAPH)
            self.assertEqual(dialog.tabs.tabText(dialog.tabs.currentIndex()), "Diagnostica")
            self.assertIn("residui di schoenfeld", dialog.banner.text().lower())
            dialog.controls[dx.SCALED][1].setChecked(True)
            dialog.controls[dx.COX_SNELL][1].setChecked(True)
            choose(cox_exact.TIES, cox_exact.EXACT)
            dialog.run_button.click()
            self.assertEqual(dialog.error_field, dx.SCALED)
            self.assertIs(dialog.focusWidget(), dialog.controls[dx.SCALED][1])
            choose(cox_exact.TIES, "Efron")
            choose(cox.GRAPH_TERM, "Arm [B]")
            choose(dx.X_AXIS, dx.SOURCE_ROW)
            dialog.run_button.click()
            self.assertIsNotNone(dialog.result, dialog.banner.text())
            return AnalysisDialog.DialogCode.Accepted

        with patch.object(AnalysisDialog, "exec", accept):
            self.window.analyze(method=cox.METHOD)
            self.wait()
        run, = self.window.project.runs
        frozen = json.loads((source / "expected.json").read_text(encoding="utf-8"))["Efron"]
        for sheet, key in ((dx.SCALED_SHEET, "scaled"), (dx.SNELL_SHEET, "snell"), (dx.SNELL_HAZARD_SHEET, "hazard")):
            table = run.result.tables[sheet]
            pd.testing.assert_frame_equal(table, pd.DataFrame(frozen[key]).astype(table.dtypes.to_dict()),
                                          rtol=2e-8, atol=5e-11)
        axes, = run.result.figure.axes
        self.assertEqual(axes.get_xlabel(), dx.SOURCE_ROW)
        self.assertTrue(axes.get_title().endswith(": Arm [B]"))
        path = self.folder / "cox.alab"
        self.window.project.save(path)
        set_language("en")
        self.window.open_path(path)
        restored, = self.window.project.runs
        self.assertEqual(restored.options, run.options)
        self.window.open_sheet(("graph", 0))
        self.wait()
        pd.testing.assert_frame_equal(restored.result.tables[dx.SCALED_SHEET], run.result.tables[dx.SCALED_SHEET],
                                      check_exact=True)

    def test_tolerance_interval_workflow_matches_the_reference_and_round_trips(self):
        import json
        from unittest.mock import patch
        from PySide6.QtWidgets import QFileDialog
        from analisi import tolerance_intervals as tolerance
        from analisi.i18n import active_language, set_language
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.window import MainWindow

        self.addCleanup(set_language, active_language())
        set_language("it")
        self.window._ask = MainWindow._ask.__get__(self.window)
        source = ROOT / "tests" / "data" / "tolerance_093"
        expected = json.loads((source / "expected.json").read_text(encoding="utf-8"))
        self.window.open_path(source / "measurements.csv")

        def setup_normal(dialog):
            dialog.show()
            self.app.processEvents()
            self.assertEqual([dialog.tabs.tabText(i) for i in range(2)], ["Dati", "Intervallo"])
            variables = dialog.controls[tolerance.VARIABLES][1]
            self.assertTrue(all(variables.item(i).checkState() == Qt.CheckState.Unchecked
                                for i in range(variables.count())))
            dialog.run_button.click()
            self.assertEqual(dialog.error_field, tolerance.VARIABLES)
            signal, = variables.findItems("Signal", Qt.MatchFlag.MatchExactly)
            signal.setCheckState(Qt.CheckState.Checked)
            grouping = dialog.controls[tolerance.GROUP][1]
            grouping.setCurrentIndex(grouping.findData("Group"))
            coverage = dialog.controls[tolerance.COVERAGE][1]
            coverage.setText("100")
            dialog.run_button.click()
            self.assertIsNone(dialog.result)
            self.assertEqual(dialog.error_field, tolerance.COVERAGE)
            self.assertIs(dialog.focusWidget(), coverage)
            self.assertIn("Copertura della popolazione", dialog.banner.text())
            coverage.setText("90,0")
            dialog.controls[tolerance.SHOW_GRAPH][1].setChecked(True)
            dialog.run_button.click()
            self.assertIsNotNone(dialog.result, dialog.banner.text())
            return AnalysisDialog.DialogCode.Accepted

        with patch.object(AnalysisDialog, "exec", setup_normal):
            self.window.analyze(method=tolerance.TOLERANCE)
            self.wait()
        run, = self.window.project.runs
        normal = run.result.tables[tolerance.TOLERANCE].set_index("Group")
        for lot in ("Lot A", "Lot B"):
            self.assertAlmostEqual(normal.loc[lot, "Lower"], expected[lot]["normal"]["two_lower"], places=9)
            self.assertAlmostEqual(normal.loc[lot, "Upper"], expected[lot]["normal"]["two_upper"], places=9)
        self.assertEqual(run.options[tolerance.COVERAGE], 90.0)

        def setup_rank(dialog):
            self.assertEqual(dialog.options(), run.options)
            distribution = dialog.controls[tolerance.DISTRIBUTION][1]
            distribution.setCurrentIndex(distribution.findData(tolerance.DISTRIBUTION_FREE))
            self.assertEqual(distribution.currentText(), "Senza distribuzione")
            sides = dialog.controls[tolerance.SIDES][1]
            sides.setCurrentIndex(sides.findData(tolerance.LOWER))
            dialog.accept()
            self.assertIsNotNone(dialog.result, dialog.banner.text())
            return AnalysisDialog.DialogCode.Accepted

        with patch.object(AnalysisDialog, "exec", setup_rank):
            self.window.change_parameters()
            self.wait()
        changed, = self.window.project.runs
        self.assertEqual(changed.uid, run.uid)
        self.assertEqual(changed.options[tolerance.DISTRIBUTION], tolerance.DISTRIBUTION_FREE)
        ranks = changed.result.tables[tolerance.TOLERANCE].set_index("Group")
        self.assertEqual(ranks.loc["Lot A", "Lower rank"], expected["Lot A"]["rank"]["Lower"]["interval"]["Lower rank"])
        self.assertAlmostEqual(ranks.loc["Lot A", "Lower"], expected["Lot A"]["rank"]["Lower"]["interval"]["Lower"])
        self.assertEqual(ranks.loc["Lot B", "Status"], tolerance.INSUFFICIENT)
        self.assertTrue(pd.isna(ranks.loc["Lot B", "Lower"]))
        self.assertAlmostEqual(ranks.loc["Lot B", "Maximum confidence (%)"], expected["Lot B"]["rank"]["Lower"]["max"])

        path = self.folder / "tolerance.alab"
        self.window.project.save(path)
        set_language("en")
        self.reopen(path)
        restored, = self.window.project.runs
        self.assertEqual(restored.options, changed.options)
        matches = self.window.navigator.findItems(restored.name, Qt.MatchFlag.MatchExactly | Qt.MatchFlag.MatchRecursive)
        self.assertIn(("graph", 0), [item.data(0, Qt.ItemDataRole.UserRole) for item in matches])
        self.window.open_sheet(("graph", 0))
        self.wait()
        pd.testing.assert_frame_equal(restored.result.tables[tolerance.TOLERANCE].set_index("Group"), ranks,
                                      check_exact=True)
        svg = self.folder / "tolerance.svg"
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(svg), "SVG (*.svg)")):
            self.window.export()
        self.assertIn(tolerance.GID_LIMIT, svg.read_text(encoding="utf-8"))

        self.window.show_sheet("data", restored.title)
        model = self.window.sheet.model()
        signal_column = self.window.project.tables[restored.title].raw.columns.get_loc("Signal")
        self.assertTrue(model.setData(model.index(0, signal_column), "1000"))
        self.app.processEvents()
        self.wait()
        updated = restored.result.tables[tolerance.TOLERANCE].set_index("Group")
        self.assertEqual(updated.loc["Lot A", "Lower"], 3.0)
        self.assertEqual(updated.loc["Lot B", "Status"], tolerance.INSUFFICIENT)

    def test_weibull_profiles_times_and_recovery_keep_the_confirmed_recipe(self):
        import json
        from unittest.mock import patch
        from analisi import weibull_aft as aft
        from analisi.i18n import active_language, set_language
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.window import MainWindow

        self.addCleanup(set_language, active_language())
        set_language("it")
        self.window._ask = MainWindow._ask.__get__(self.window)
        source = ROOT / "tests" / "data" / "weibull_aft"
        expected = json.loads((source / "expected.json").read_text(encoding="utf-8"))["fixed"]
        self.window.open_path(source / "follow-up.csv")

        def plan(dialog):
            dialog.show()
            self.app.processEvents()

            def control(name):
                return dialog.controls[name][1]

            self.assertEqual([dialog.tabs.tabText(i) for i in range(3)],
                             ["Dati", "Modello", "Sopravvivenza prevista"])
            event = control(aft.EVENT)
            event.setCurrentIndex(event.findData("Status"))
            control("Event value").setText("event")
            control("Censor value").setText("censored")
            predictor, = control(aft.PREDICTORS).findItems("Treatment", Qt.MatchFlag.MatchExactly)
            predictor.setCheckState(Qt.CheckState.Checked)
            self.assertIn(aft.SHAPE, dialog.hidden)
            mode = control(aft.SHAPE_MODE)
            mode.setCurrentIndex(mode.findData(aft.FIXED))
            control(aft.SHAPE).setText("1,5")
            dialog.focus_field(aft.PROFILES)
            editor = control(aft.PROFILES)
            self.assertEqual(editor.fields, ("Treatment",))
            for index, label in enumerate(("Control $", "Treatment $")):
                editor.add.click()
                editor.table.setCurrentCell(index, 1)
                editor.table.item(index, 0).setText(label)
                editor.table.item(index, 1).setText(str(index))
            control(aft.SHOW_GRAPH).setChecked(True)
            control(aft.TIMES).setPlainText("0\n4\n3")
            dialog.run_button.click()
            self.assertIsNone(dialog.result)
            self.assertEqual(dialog.error_field, aft.TIMES)
            self.assertIs(dialog.focusWidget(), control(aft.TIMES))
            control(aft.TIMES).setPlainText("0\n2\n4\n8")
            dialog.run_button.click()
            self.assertIsNotNone(dialog.result, dialog.banner.text())
            return AnalysisDialog.DialogCode.Accepted

        with patch.object(AnalysisDialog, "exec", plan):
            self.window.analyze(method=aft.METHOD)
            self.wait()
        run, = self.window.project.runs
        self.assertEqual(self.window.selected, ("result", 0))
        self.assertEqual(run.options[aft.TIMES], [0.0, 2.0, 4.0, 8.0])
        curves = run.result.tables[aft.CURVES_SHEET]
        self.assertEqual(curves["Profile"].drop_duplicates().tolist(), ["Control $", "Treatment $"])
        for got, wanted in zip(curves["Survival"], sum(expected["survival"], [])):
            self.assertAlmostEqual(got, wanted, places=10)
        self.assertAlmostEqual(run.result.tables[aft.COEFFICIENTS_SHEET].at["Treatment", "Time ratio"], 2.0)

        self.window.open_sheet(("graph", 0))

        def cancel_graph_settings(dialog):
            self.assertEqual(dialog.tabs.tabText(dialog.tabs.currentIndex()), "Sopravvivenza prevista")
            self.assertEqual(dialog.options(), run.options)
            return AnalysisDialog.DialogCode.Rejected

        with patch.object(AnalysisDialog, "exec", cancel_graph_settings):
            self.window.change_parameters()
        self.assertIs(self.window.project.runs[0], run)
        path = self.folder / "weibull.alab"
        self.window.project.save(path)
        self.window.open_path(path)
        restored, = self.window.project.runs
        self.window.open_sheet(("graph", 0))
        self.wait()
        self.assertEqual(restored.options, run.options)
        pd.testing.assert_frame_equal(restored.result.tables[aft.CURVES_SHEET], curves, check_exact=True)

        recovered = []

        def retain_result(dialog):
            self.assertEqual(dialog.error_field, aft.TIME)
            self.assertIn("riga", dialog.banner.text().lower())
            self.assertIsNotNone(restored.calculation_error)
            recovered.append(dialog.error_field)
            return AnalysisDialog.DialogCode.Rejected

        def set_time(value):
            self.window.show_sheet("data", restored.title)
            model = self.window.sheet.model()
            self.assertTrue(model.setData(model.index(0, 0), value))
            self.app.processEvents()
            self.wait()

        with patch.object(AnalysisDialog, "exec", retain_result):
            set_time("0")
        self.assertEqual(recovered, [aft.TIME])
        pd.testing.assert_frame_equal(restored.result.tables[aft.CURVES_SHEET], curves, check_exact=True)
        set_time("1.1")
        self.assertIsNone(restored.calculation_error)
        pd.testing.assert_frame_equal(restored.result.tables[aft.CURVES_SHEET], curves, check_exact=True)

    def test_weibull_profile_editor_keeps_numeric_looking_category_labels_literal(self):
        from trama_qt.weibull_options import Profiles

        records = [{"Name": "First arm", "Values": {"Arm": "01"}}]
        editor = Profiles(pd.DataFrame({"Arm": ["01", "1"]}), records)
        self.addCleanup(editor.deleteLater)
        editor.change_predictors(["Arm"], ["Arm"])
        self.assertEqual(editor.values(), records)
        choice = editor.table.cellWidget(0, 1)
        self.assertEqual(choice.currentText(), "01")
        self.assertGreaterEqual(choice.findText("1"), 0)

    def test_ordinal_order_profiles_and_recovery_use_literal_categories(self):
        import json
        from unittest.mock import patch
        from analisi import ordinal_logit as ordinal
        from analisi.i18n import active_language, set_language
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.window import MainWindow

        self.addCleanup(set_language, active_language())
        set_language("it")
        self.window._ask = MainWindow._ask.__get__(self.window)
        source = ROOT / "tests" / "data" / "ordinal_logit"
        expected = json.loads((source / "expected.json").read_text(encoding="utf-8"))
        self.window.open_path(source / "stages.csv")

        def configure(dialog):
            dialog.show()
            self.app.processEvents()
            controls = {name: widget for name, (_, widget) in dialog.controls.items()}
            response = controls[ordinal.RESPONSE]
            response.setCurrentIndex(response.findData("Stage"))
            predictor, = controls[ordinal.PREDICTORS].findItems("Treatment", Qt.MatchFlag.MatchExactly)
            predictor.setCheckState(Qt.CheckState.Checked)
            order = controls[ordinal.ORDER]
            self.assertEqual(order.values(), ["High", "Low", "Medium"])
            order.list.setCurrentRow(0)
            order.down.click()
            order.down.click()
            self.assertEqual(order.values(), ["Low", "Medium", "High"])

            controls[ordinal.GRAPH].setChecked(True)
            dialog.run_button.click()
            profiles = controls[ordinal.PROFILES]
            self.assertIsNone(dialog.result)
            self.assertEqual(dialog.error_field, ordinal.PROFILES)
            self.assertIs(dialog.focusWidget(), profiles.table)
            self.assertEqual(dialog.tabs.tabText(dialog.tabs.currentIndex()), "Profili")
            self.assertIn("almeno un profilo", dialog.banner.text())
            for index, name in enumerate(("Controllo $", "Trattato $")):
                profiles.add.click()
                profiles.table.setCurrentCell(index, 1)
                profiles.table.item(index, 0).setText(name)
                profiles.table.item(index, 1).setText(f"{index},0")
            dialog.run_button.click()
            self.assertIsNotNone(dialog.result, dialog.banner.text())
            return AnalysisDialog.DialogCode.Accepted

        with patch.object(AnalysisDialog, "exec", configure):
            self.window.analyze(method=ordinal.ORDINAL_LOGIT)
            self.wait()
        run, = self.window.project.runs
        self.assertEqual(self.window.selected, ("result", 0))
        tables = run.result.tables
        probabilities = tables["Profile probabilities"]
        self.assertAlmostEqual(tables["Coefficients"].at["Treatment", "Estimate"], expected["coeff"], places=5)
        for got, wanted in zip(tables["Thresholds"]["Estimate"], expected["thresholds"]):
            self.assertAlmostEqual(got, wanted, places=5)
        self.assertEqual(probabilities["Profile"].tolist(), ["Controllo $", "Trattato $"])
        for index, wanted in enumerate(expected["probabilities"]):
            got = probabilities.loc[index, ["P(Low)", "P(Medium)", "P(High)"]]
            for actual, value in zip(got, wanted):
                self.assertAlmostEqual(actual, value, places=5)
        self.assertTrue(any(artist.get_gid() == "ordinal-logit-profile-1-category-1"
                            for artist in run.result.figure.axes[0].patches))

        path = self.folder / "ordinal.alab"
        self.window.project.save(path)
        set_language("en")
        self.window.open_path(path)
        self.window.open_sheet(("graph", 0))
        self.wait()
        restored, = self.window.project.runs
        self.assertEqual(restored.options, run.options)
        pd.testing.assert_frame_equal(restored.result.tables["Profile probabilities"], probabilities, check_exact=True)

        recovered = []

        def cancel_order_change(dialog):
            dialog.show()
            self.app.processEvents()
            order = dialog.controls[ordinal.ORDER][1]
            self.assertEqual(dialog.error_field, ordinal.ORDER)
            self.assertIs(dialog.focusWidget(), order.list)
            self.assertEqual(order.values(), ["Low", "Medium", "High"])
            self.assertIn("Critical", order.note.text())
            recovered.append(dialog.error_field)
            return AnalysisDialog.DialogCode.Rejected

        def set_stage(value):
            self.window.show_sheet("data", restored.title)
            model = self.window.sheet.model()
            self.assertTrue(model.setData(model.index(0, 0), value))
            self.app.processEvents()
            self.wait()

        with patch.object(AnalysisDialog, "exec", cancel_order_change):
            set_stage("Critical")
        self.assertEqual(recovered, [ordinal.ORDER])
        pd.testing.assert_frame_equal(restored.result.tables["Profile probabilities"], probabilities, check_exact=True)
        set_stage("Low")
        self.assertIsNone(restored.calculation_error)
        pd.testing.assert_frame_equal(restored.result.tables["Profile probabilities"], probabilities, check_exact=True)

    def test_rmst_validates_followup_preserves_result_and_reopens_graph(self):
        import json
        from unittest.mock import patch
        from PySide6.QtWidgets import QFileDialog, QLabel
        from analisi import rmst
        from analisi.i18n import active_language, set_language
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.window import MainWindow

        self.addCleanup(set_language, active_language())
        set_language("it")
        self.window._ask = MainWindow._ask.__get__(self.window)
        source = ROOT / "tests" / "data" / "rmst" / "fixtures"
        expected = json.loads((source / "expected.json").read_text(encoding="utf-8"))
        self.window.open_path(source / "cohorts.csv")

        def configure(dialog):
            dialog.show()
            self.app.processEvents()
            controls = {name: widget for name, (_, widget) in dialog.controls.items()}
            self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                             ["Dati", "Codici e stima"])
            self.assertIn(rmst.REFERENCE, dialog.hidden)
            group = controls[rmst.GROUP]
            group.setCurrentIndex(group.findData("Group"))
            self.assertNotIn(rmst.REFERENCE, dialog.hidden)
            reference = controls[rmst.REFERENCE]
            self.assertEqual([reference.itemData(i) for i in range(reference.count())], ["Reference", "Series $B"])
            self.assertIn("Orizzonte massimo utilizzabile: 8.", [label.text() for label in dialog.findChildren(QLabel)])
            self.assertEqual(controls[rmst.EVENT_CODE].text(), "1")
            self.assertEqual(controls[rmst.CENSOR_CODE].text(), "0")
            horizon = controls[rmst.HORIZON]
            horizon.setText("8,5")
            dialog.run_button.click()
            self.assertIsNone(dialog.result)
            self.assertEqual(dialog.error_field, rmst.HORIZON)
            self.assertIs(dialog.focusWidget(), horizon)
            self.assertIn("8,5", dialog.banner.text())
            self.assertIn("Reference", dialog.banner.text())
            horizon.setText("6,5")
            dialog.run_button.click()
            self.assertIsNotNone(dialog.result, dialog.banner.text())
            return AnalysisDialog.DialogCode.Accepted

        with patch.object(AnalysisDialog, "exec", configure):
            self.window.analyze(method=rmst.METHOD)
            self.wait()
        run, = self.window.project.runs
        self.assertEqual(self.window.selected, ("result", 0))
        self.assertEqual(run.options[rmst.HORIZON], 6.5)
        self.assertEqual(run.options[rmst.REFERENCE], "Reference")
        estimates = run.result.tables[rmst.RMST_SHEET]
        self.assertEqual(estimates["Group"].tolist(), ["Reference", "Series $B"])
        for label, wanted in expected["arms"].items():
            actual = estimates.set_index("Group").loc[label]
            for metric in ("RMST", "SE", "CI lower", "CI upper"):
                self.assertAlmostEqual(actual[metric], wanted[metric], places=12)
        contrasts = run.result.tables[rmst.COMPARISON_SHEET].set_index("Contrast")
        for contrast, wanted in expected["contrasts"].items():
            for metric in ("Estimate", "p"):
                self.assertAlmostEqual(contrasts.loc[contrast, metric], wanted[metric], places=12)

        path = self.folder / "rmst.alab"
        self.window.project.save(path)
        self.window.open_path(path)
        self.window.open_sheet(("graph", 0))
        self.wait()
        restored, = self.window.project.runs
        self.assertEqual(restored.options, run.options)
        self.assertEqual(self.window.selected, ("graph", 0))
        svg = self.folder / "rmst.svg"
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(svg), "SVG (*.svg)")):
            self.window.export()
        exported = svg.read_text(encoding="utf-8")
        for gid in ("rmst-curve-0", "rmst-curve-1", "rmst-area-0", "rmst-area-1", "rmst-horizon"):
            self.assertIn(f'id="{gid}"', exported)

        def graph_settings(dialog):
            self.assertEqual(dialog.tabs.tabText(dialog.tabs.currentIndex()), "Codici e stima")
            self.assertEqual(dialog.controls[rmst.HORIZON][1].text(), "6,5")
            return AnalysisDialog.DialogCode.Rejected

        with patch.object(AnalysisDialog, "exec", graph_settings):
            self.window.change_parameters()

        recovered = []

        def cancel_recovery(dialog):
            dialog.show()
            self.app.processEvents()
            self.assertEqual(dialog.error_field, rmst.HORIZON)
            self.assertIs(dialog.focusWidget(), dialog.controls[rmst.HORIZON][1])
            self.assertIn("Orizzonte massimo utilizzabile: 6.", [label.text() for label in dialog.findChildren(QLabel)])
            self.assertEqual(dialog.options()[rmst.HORIZON], 6.5)
            recovered.append(dialog.error_field)
            return AnalysisDialog.DialogCode.Rejected

        self.window.show_sheet("data", restored.title)
        model = self.window.sheet.model()
        with patch.object(AnalysisDialog, "exec", cancel_recovery):
            self.assertTrue(model.setData(model.index(10, 0), "5"))
            self.app.processEvents()
            self.wait()
        self.assertEqual(recovered, [rmst.HORIZON])
        self.assertIsNotNone(restored.calculation_error)
        pd.testing.assert_frame_equal(restored.result.tables[rmst.RMST_SHEET], estimates, check_exact=True)

        def correct_horizon(dialog):
            dialog.controls[rmst.HORIZON][1].setText("5,5")
            dialog.run_button.click()
            self.assertIsNotNone(dialog.result, dialog.banner.text())
            return AnalysisDialog.DialogCode.Accepted

        self.window.open_sheet(("result", 0))
        with patch.object(AnalysisDialog, "exec", correct_horizon):
            self.window.change_parameters()
            self.wait()
        corrected, = self.window.project.runs
        self.assertIsNone(corrected.calculation_error)
        self.assertEqual(corrected.options[rmst.HORIZON], 5.5)
        self.assertEqual(corrected.result.tables[rmst.RMST_SHEET]["Horizon"].tolist(), [5.5, 5.5])

    def test_rmst_one_cohort_preserves_disabled_graph_and_omits_reference(self):
        from unittest.mock import patch
        from PySide6.QtWidgets import QTreeWidgetItemIterator
        from analisi import rmst
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.window import MainWindow

        self.window._ask = MainWindow._ask.__get__(self.window)
        self.window.open_path(ROOT / "tests" / "data" / "rmst" / "fixtures" / "cohorts.csv")

        def one_cohort(dialog):
            dialog.controls[rmst.HORIZON][1].setText("5")
            dialog.controls[rmst.SHOW_GRAPH][1].setChecked(False)
            dialog.run_button.click()
            self.assertIsNotNone(dialog.result, dialog.banner.text())
            return AnalysisDialog.DialogCode.Accepted

        with patch.object(AnalysisDialog, "exec", one_cohort):
            self.window.analyze(method=rmst.METHOD)
            self.wait()
        run, = self.window.project.runs
        self.assertNotIn(rmst.REFERENCE, run.options)
        self.assertNotIn(rmst.COMPARISON_SHEET, run.result.tables)
        self.assertIsNone(run.result.figure)
        project = self.folder / "one-cohort.alab"
        self.window.project.save(project)
        self.window.open_path(project)
        items = QTreeWidgetItemIterator(self.window.navigator)
        refs = []
        while item := items.value():
            refs.append(item.data(0, Qt.ItemDataRole.UserRole))
            items += 1
        self.assertIn(("result", 0), refs)
        self.assertNotIn(("graph", 0), refs)

    def test_kappa_preserves_order_and_bootstrap_fields_and_round_trips(self):
        import json
        from threading import Event
        from unittest.mock import patch
        from PySide6.QtWidgets import QFileDialog
        from analisi import cohen_kappa as kappa
        from analisi.i18n import active_language, set_language
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.window import MainWindow

        self.addCleanup(set_language, active_language())
        set_language("it")
        self.window._ask = MainWindow._ask.__get__(self.window)
        source = ROOT / "tests" / "data" / "cohen_kappa"
        golden = json.loads((source / "expected.json").read_text(encoding="utf-8"))
        self.window.open_path(source / "ratings.csv")

        def configure(dialog):
            dialog.show()
            self.app.processEvents()
            controls = {name: widget for name, (_, widget) in dialog.controls.items()}
            self.assertEqual(controls[kappa.FIRST].currentData(), "Rater A")
            self.assertEqual(controls[kappa.SECOND].currentData(), "Rater B")
            self.assertEqual([dialog.tabs.tabText(i) for i in range(2)], ["Valutazioni", "Intervallo e grafico"])

            weighting = controls[kappa.WEIGHTING]
            weighting.setCurrentIndex(weighting.findData(kappa.QUADRATIC))
            self.assertEqual(weighting.currentText(), "Quadratico")
            order = controls[kappa.ORDER]
            dialog.run_button.click()
            self.assertEqual(dialog.error_field, kappa.ORDER)
            self.assertIs(dialog.focusWidget(), order.list)
            order.buttons["propose"].click()
            self.assertEqual(order.values(), ["Mild", "Moderate $", "Severe"])
            order.buttons["down"].click()
            self.assertEqual(order.values(), ["Moderate $", "Mild", "Severe"])
            order.buttons["restore"].click()
            self.assertEqual(order.values(), [])
            order.buttons["propose"].click()

            interval = controls[kappa.INTERVAL]
            interval.setCurrentIndex(interval.findData(kappa.BOOTSTRAP))
            controls[kappa.RESAMPLES].setText("198")
            controls[kappa.LEVEL].setText("95,0")
            controls[kappa.SEED].setText(str(2 ** 64 - 1))
            dialog.run_button.click()
            self.assertEqual(dialog.error_field, kappa.RESAMPLES)
            self.assertIs(dialog.focusWidget(), controls[kappa.RESAMPLES])
            interval.setCurrentIndex(interval.findData(kappa.NO_INTERVAL))
            self.assertIn(kappa.RESAMPLES, dialog.hidden)
            self.assertEqual(dialog.options()[kappa.RESAMPLES], 198)
            self.assertEqual(dialog.options()[kappa.SEED], 2 ** 64 - 1)
            interval.setCurrentIndex(interval.findData(kappa.BOOTSTRAP))
            self.assertEqual(controls[kappa.RESAMPLES].text(), "198")
            controls[kappa.RESAMPLES].setText("199")
            controls[kappa.SEED].setText("2701")
            dialog.run_button.click()
            self.assertIsNotNone(dialog.result, dialog.banner.text())
            return AnalysisDialog.DialogCode.Accepted

        with patch.object(AnalysisDialog, "exec", configure):
            self.window.analyze(method=kappa.METHOD)
            self.wait()
        run, = self.window.project.runs
        self.assertEqual(self.window.selected, ("result", 0))
        agreement = run.result.tables[kappa.AGREEMENT]
        row = agreement.iloc[0]
        self.assertAlmostEqual(row["Kappa"], golden["scores"]["Quadratic"])
        self.assertEqual(row["Complete pairs"], 30)
        self.assertEqual(row["Incomplete pairs"], 2)
        for key, want in golden["bootstrap"].items():
            self.assertAlmostEqual(row[key], want, places=14)

        path = self.folder / "kappa.alab"
        self.window.project.save(path)
        set_language("en")
        self.window.open_path(path)
        self.window.open_sheet(("graph", 0))
        self.wait()
        restored, = self.window.project.runs
        self.assertEqual(restored.options, run.options)
        pd.testing.assert_frame_equal(restored.result.tables[kappa.AGREEMENT], agreement, check_exact=True)
        svg = self.folder / "kappa.svg"
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(svg), "SVG (*.svg)")):
            self.window.export()
        exported = svg.read_text(encoding="utf-8")
        self.assertIn('id="kappa-counts"', exported)
        self.assertIn('id="kappa-diagonal-1"', exported)
        self.assertNotIn("<image", exported)

        entered_bootstrap = Event()
        bootstrap = kappa.bootstrap

        def wait_for_cancel(counts, weights, resamples, seed, cancel):
            entered_bootstrap.set()
            self.assertTrue(cancel.wait(8))
            return bootstrap(counts, weights, resamples, seed, cancel)

        with patch.object(kappa, "bootstrap", wait_for_cancel):
            self.window.recalculate()
            self.assertTrue(entered_bootstrap.wait(8))
            self.assertTrue(self.window.cancel_button.isVisible())
            self.window.cancel_button.click()
            self.wait()
        pd.testing.assert_frame_equal(restored.result.tables[kappa.AGREEMENT], agreement, check_exact=True)

        recovered = []

        def cancel_recovery(dialog):
            dialog.show()
            self.app.processEvents()
            order = dialog.controls[kappa.ORDER][1]
            self.assertEqual(dialog.error_field, kappa.ORDER)
            self.assertIs(dialog.focusWidget(), order.list)
            self.assertEqual(order.values(), ["Mild", "Moderate $", "Severe"])
            self.assertIn("Another category", order.note.text())
            recovered.append(dialog.error_field)
            return AnalysisDialog.DialogCode.Rejected

        self.window.show_sheet("data", restored.title)
        model = self.window.sheet.model()
        with patch.object(AnalysisDialog, "exec", cancel_recovery):
            self.assertTrue(model.setData(model.index(0, 0), "Another category"))
            self.app.processEvents()
            self.wait()
        self.assertEqual(recovered, [kappa.ORDER])
        self.assertIsNotNone(restored.calculation_error)
        pd.testing.assert_frame_equal(restored.result.tables[kappa.AGREEMENT], agreement, check_exact=True)

    def test_mean_permutation_previews_exact_and_preserves_unsigned_seed(self):
        from unittest.mock import patch
        from PySide6.QtWidgets import QFileDialog, QLabel
        from analisi import mean_permutation as mp
        from analisi.i18n import active_language, set_language
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.window import MainWindow

        self.addCleanup(set_language, active_language())
        set_language("it")
        self.window._ask = MainWindow._ask.__get__(self.window)
        self.window.open_path(ROOT / "tests" / "data" / "mean_permutation" / "independent.csv")

        def exact(dialog):
            dialog.show()
            self.app.processEvents()
            self.assertEqual([dialog.tabs.tabText(index) for index in range(2)], ["Dati", "Test"])
            controls = {field: widget for field, (_, widget) in dialog.controls.items()}
            self.assertEqual(controls[mp.FIRST].currentData(), "First")
            self.assertEqual(controls[mp.SECOND].currentData(), "Second")
            self.assertTrue(any("126" in label.text() for label in dialog.findChildren(QLabel)))
            controls[mp.SEED].setText("invalid")
            mode = controls[mp.MODE]
            mode.setCurrentIndex(mode.findData(mp.EXACT))
            self.assertEqual(mode.currentText(), "Esatto")
            self.assertIn(mp.SEED, dialog.hidden)
            self.assertIn(mp.RESAMPLES, dialog.hidden)
            self.assertNotIn(mp.SEED, dialog.options())
            controls[mp.KEEP_DRAWS].setChecked(True)
            dialog.run_button.click()
            self.assertIsNotNone(dialog.result, dialog.banner.text())
            return AnalysisDialog.DialogCode.Accepted

        with patch.object(AnalysisDialog, "exec", exact):
            self.window.analyze(method=mp.METHOD)
            self.wait()
        run, = self.window.project.runs
        self.assertEqual(self.window.selected, ("result", 0))
        row = run.result.tables[mp.RESULTS_SHEET].iloc[0]
        self.assertEqual(row["Mode used"], mp.EXACT)
        self.assertEqual(row["Mean difference"], 1.75)
        self.assertEqual((row["Tail count"], row["Draws"]), (57, 126))
        self.assertAlmostEqual(row["p"], 57 / 126, places=14)
        self.assertEqual(len(run.result.tables[mp.DRAWS_SHEET]), 126)
        self.window.open_sheet(("graph", 0))
        self.wait()
        svg = self.folder / "permutation.svg"
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(svg), "SVG (*.svg)")):
            self.window.export()
        self.assertIn('id="permutation-observed"', svg.read_text(encoding="utf-8"))

        def monte_carlo(dialog):
            dialog.show()
            self.app.processEvents()
            controls = {field: widget for field, (_, widget) in dialog.controls.items()}
            mode = controls[mp.MODE]
            mode.setCurrentIndex(mode.findData(mp.MONTE_CARLO))
            self.assertNotIn(mp.RESAMPLES, dialog.hidden)
            controls[mp.RESAMPLES].setText("199")
            seed = controls[mp.SEED]
            seed.setText(str(2 ** 64))
            dialog.run_button.click()
            self.assertEqual(dialog.error_field, mp.SEED)
            self.assertIs(dialog.focusWidget(), seed)
            self.assertIsNone(dialog.result)
            seed.setText(str(2 ** 64 - 1))
            dialog.run_button.click()
            self.assertIsNotNone(dialog.result, dialog.banner.text())
            return AnalysisDialog.DialogCode.Accepted

        with patch.object(AnalysisDialog, "exec", monte_carlo):
            self.window.change_parameters()
            self.wait()
        sampled, = self.window.project.runs
        self.assertEqual(sampled.uid, run.uid)
        self.assertEqual(sampled.options[mp.SEED], 2 ** 64 - 1)
        sampled_results = sampled.result.tables[mp.RESULTS_SHEET]
        sampled_row = sampled_results.iloc[0]
        self.assertEqual(sampled_row["Mode used"], mp.MONTE_CARLO)
        self.assertEqual(sampled_row["Draws"], 199)
        self.assertAlmostEqual(sampled_row["p"], (sampled_row["Tail count"] + 1) / 200)
        project = self.folder / "permutation.alab"
        self.window.project.save(project)
        set_language("en")
        self.window.open_path(project)
        self.window.open_sheet(("graph", 0))
        self.wait()
        restored, = self.window.project.runs
        self.assertEqual(restored.options, sampled.options)
        pd.testing.assert_frame_equal(restored.result.tables[mp.RESULTS_SHEET], sampled_results, check_exact=True)
        pd.testing.assert_frame_equal(restored.result.tables[mp.DRAWS_SHEET],
                                      sampled.result.tables[mp.DRAWS_SHEET], check_exact=True)

    def test_change_category_order_in_the_classic_menu(self):
        from unittest.mock import patch

        from analisi.category_order import WORKSHEET_ORDERS
        from trama_qt.category_order import CategoryOrderDialog
        from trama_qt.classic_bar import MENUS

        window = self.window
        title, = window.project.add_tables({"Samples": pd.DataFrame({"Group": ["A", "B", "A"]})})
        window.open_sheet(("data", title))
        window.sheet.setCurrentIndex(window.sheet.model().index(0, 0))
        data = window.project.tables[title]
        self.assertIn("category_order", dict(MENUS)["Change"])
        action = window.actions["category_order"]
        self.assertTrue(action.isEnabled())

        def move(dialog, result):
            dialog.down.click()
            self.assertEqual(dialog.levels.item(0).text(), "B")
            return result

        accepted, rejected = CategoryOrderDialog.DialogCode.Accepted, CategoryOrderDialog.DialogCode.Rejected
        with patch.object(CategoryOrderDialog, "exec", lambda dialog: move(dialog, rejected)):
            action.trigger()
        self.assertNotIn(WORKSHEET_ORDERS, data.raw.attrs)
        with patch.object(CategoryOrderDialog, "exec", lambda dialog: move(dialog, accepted)):
            action.trigger()
        self.assertEqual(data.raw.attrs[WORKSHEET_ORDERS]["Group"], ["str:B", "str:A"])
        window.actions["undo"].trigger()
        self.assertNotIn(WORKSHEET_ORDERS, data.raw.attrs)

    def test_paper_preview_scales_the_text_with_the_page(self):
        from matplotlib.figure import Figure
        from trama_qt.window import Page

        paper = (8.5, 11.0)
        figure = Figure(figsize=paper)
        title = figure.add_subplot().set_title("Saved page title", fontsize=24)
        page = Page("Layout")
        self.addCleanup(page.close)
        canvas = self.window._canvas(page, figure, toolbar=False, paper=paper)
        page.show()
        ratios = []
        widths = []
        for height in (620, 340):
            page.resize(740, height)
            self.app.processEvents()
            canvas.draw()
            self.assertEqual(tuple(figure.get_size_inches()), paper)
            height_pixels, width_pixels, _channels = canvas.buffer_rgba().shape
            self.assertGreaterEqual(width_pixels, ceil(canvas.width() * canvas.device_pixel_ratio))
            self.assertGreaterEqual(height_pixels, ceil(canvas.height() * canvas.device_pixel_ratio))
            widths.append(canvas.width())
            ratios.append(title.get_window_extent(canvas.get_renderer()).height / figure.bbox.height)
        self.assertLess(widths[1], widths[0] * 0.65)
        self.assertAlmostEqual(ratios[0], ratios[1], delta=0.005)

    def test_imported_page_is_readable_and_can_show_the_entire_paper(self):
        from matplotlib.figure import Figure
        from PySide6.QtCore import QPoint, QPointF, Qt
        from PySide6.QtGui import QWheelEvent
        from PySide6.QtWidgets import QScrollArea
        from trama_qt.strings import qt
        from trama_qt.window import Page

        paper = (8.5, 11.0)
        figure = Figure(figsize=paper)
        figure.add_subplot().plot([0, 1], [1, 2])
        page = Page("Imported layout")
        self.addCleanup(page.close)
        canvas = self.window._canvas(page, figure, paper=paper, imported_layout=True)
        page.resize(750, 430)
        page.show()
        self.app.processEvents()

        preview = page.findChild(QScrollArea)
        scroll = preview.verticalScrollBar()
        width_at_open = canvas.width()
        self.assertGreaterEqual(width_at_open, preview.viewport().width() - 2)
        self.assertGreater(scroll.maximum(), 0)
        self.assertAlmostEqual(canvas.width() / canvas.height(), paper[0] / paper[1], delta=0.01)
        wheel = QWheelEvent(QPointF(25, 30), QPointF(25, 30), QPoint(), QPoint(0, -120),
                            Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
        self.app.sendEvent(canvas, wheel)
        self.assertGreater(scroll.value(), 0)

        fit = next(action for action in self.window.plot_tools.actions() if action.text() == qt("qt.fit_entire_page"))
        fit.trigger()
        self.app.processEvents()
        self.assertEqual(scroll.maximum(), 0)
        self.assertLess(canvas.width(), width_at_open)
        self.assertLessEqual(canvas.height(), preview.viewport().height())
        self.assertEqual(tuple(figure.get_size_inches()), paper)
        fit.trigger()
        self.app.processEvents()
        self.assertEqual(canvas.width(), width_at_open)
        self.assertGreater(scroll.maximum(), 0)
        self.assertEqual(tuple(figure.get_size_inches()), paper)

    def run_method(self, method, options):
        title = self.window.selected[1] if self.window.selected[0] == "data" else self.window.project.runs[
            self.window.selected[1]].title
        frame = self.window.project.tables[title].frame(mask_excluded=True)
        from trama_qt.analysis_dialog import AnalysisDialog
        dialog = AnalysisDialog(self.window, frame, current=(method, {}))
        for name, value in options.items():  # Tick the columns a user would tick.
            kind, control = dialog.controls[name]
            if isinstance(value, list) and hasattr(control, "item"):
                for row in range(control.count()):
                    item = control.item(row)
                    item.setCheckState(Qt.CheckState.Checked if item.text() in value else Qt.CheckState.Unchecked)
        values = dialog.options()  # The dialog defaults, as a user pressing Run would send them.
        dialog.deleteLater()
        values.update(options)
        candidate = self.window.project.candidate(title, method, values)
        self.window.calculate_candidate(candidate, frame, None)
        self.wait()
        return self.window.project.runs[-1]

    def reopen(self, path):
        """Read a saved project back from disk. Opening a file that is already open only shows its tab, so the
        project closes first (it was just saved) and opens again in the tab left empty."""
        self.assertTrue(self.window.close_project())
        self.assertTrue(self.window.project.is_empty())
        self.window.open_path(path)
        self.app.processEvents()
        self.assertEqual(Path(self.window.project.path), Path(path))

    def open_example(self):
        path = self.folder / "groups.csv"
        pd.DataFrame({"Control": [4.1, 5.0, 4.7, 5.3, 4.9], "Treated": [5.9, 6.3, 6.1, 5.7, 6.6]}).to_csv(
            path, index=False)
        self.window.open_path(path)
        self.app.processEvents()
        self.assertEqual(self.window.selected, ("data", "groups"))

    def test_generated_run_titles_follow_language_after_reopening(self):
        import json
        from PySide6.QtWidgets import QLabel
        from analisi.i18n import active_language, set_language

        self.addCleanup(set_language, active_language())
        window = self.window
        path = self.folder / "titles.alab"
        fixture = json.loads((ROOT / "docs/examples/Profilo-dati-mancanti.alab").read_text(encoding="utf-8"))
        fixture["tables"][0]["title"] = "Samples of {A}"
        path.write_text(json.dumps(fixture), encoding="utf-8")

        def check_page(kind, expected):
            window.open_sheet((kind, 0))
            self.wait()
            self.assertEqual(window.page.findChild(QLabel, "pageTitle").text(), expected)
            self.assertEqual(window.navigator.currentItem().text(0), expected)

        set_language("it")
        window.open_path(path)
        localized = "Profilo dei dati mancanti · Samples of {A}"
        check_page("result", localized)
        check_page("graph", localized)
        self.assertFalse(window.project.dirty)
        custom = "Missing data patterns of Studio 1"
        window.project.rename_sheet(("graph", 0), custom)
        self.assertTrue(window.save())
        set_language("en")
        self.reopen(path)
        check_page("result", "Missing data patterns of Samples of {A}")
        check_page("graph", custom)
        set_language("it")
        self.reopen(path)
        check_page("graph", custom)
        check_page("result", localized)

    def test_edit_analyse_graph_save_reopen_export(self):
        window = self.window
        self.open_example()
        model = window.sheet.model()
        self.assertTrue(model.setData(model.index(0, 0), "4.4"))
        self.app.processEvents()
        self.assertEqual(window.project.tables["groups"].raw.iat[0, 0], 4.4)
        window.undo()
        self.assertEqual(window.project.tables["groups"].raw.iat[0, 0], 4.1)
        window.undo(redo=True)
        self.assertEqual(window.project.tables["groups"].raw.iat[0, 0], 4.4)

        run = self.run_method("Descriptive statistics", {"Variables": ["Control", "Treated"]})
        self.assertIsNotNone(run.result)
        self.assertEqual(window.selected[0], "result")
        self.assertIsNotNone(window.result_tabs)
        self.assertGreater(window.result_tabs.count(), 0)

        # Editing the source recalculates the linked result.
        window.show_sheet("data", "groups")
        model = window.sheet.model()
        model.setData(model.index(1, 0), "9")
        self.app.processEvents()
        self.wait()
        self.assertIsNone(window.project.runs[0].calculation_error)

        window.show_sheet("data", "groups")
        graph = self.run_method("Column graph", {"Variables": ["Control", "Treated"]})
        self.assertIsNotNone(graph.result.figure)
        self.assertEqual(window.selected[0], "graph")
        self.assertTrue(window.page.canvases)

        saved = self.folder / "project.alab"
        window.project.save(saved)
        window.refresh()
        self.assertFalse(window.project.dirty)
        self.reopen(saved)
        self.app.processEvents()
        self.assertIn("groups", window.project.tables)
        self.assertEqual(window.project.tables["groups"].raw.iat[1, 0], 9.0)
        self.assertGreaterEqual(len(window.project.runs), 1)
        # Opened results are recalculated on first view.
        window.open_sheet(("result", 0))
        self.wait()
        self.assertIsNotNone(window.project.runs[0].result)

        from trama_qt.window import export_graph, safe_csv
        table = next(iter(window.project.runs[0].result.tables.values()))
        safe_csv(self.folder / "table.csv", table, index=True)
        self.assertTrue((self.folder / "table.csv").stat().st_size > 0)
        if graph is not None:
            index = next(i for i, r in enumerate(window.project.runs) if r.method == "Column graph")
            window.open_sheet(("graph", index))
            self.wait()
            figure = window.project.runs[index].result.figure
            canvas = figure.canvas
            export_graph(figure, self.folder / "graph.svg")
            self.assertIs(figure.canvas, canvas)
            self.assertTrue((self.folder / "graph.svg").read_text(encoding="utf-8").lstrip().startswith("<?xml"))

    def test_quick_export_fits_a_wide_canvas_to_the_size_limit(self):
        from xml.etree import ElementTree

        from matplotlib.figure import Figure
        from trama_qt.window import export_graph

        figure = Figure(figsize=(22.88, 10.86))
        figure.add_subplot().plot([1, 2], [3, 5])
        canvas = figure.canvas
        destination = self.folder / "wide.svg"

        export_graph(figure, destination)

        attributes = ElementTree.parse(destination).getroot().attrib
        width, height = (float(attributes[axis].removesuffix("pt")) for axis in ("width", "height"))
        self.assertAlmostEqual(width * 25.4 / 72, 500.0, places=5)
        self.assertAlmostEqual(width / height, 22.88 / 10.86, places=6)
        self.assertEqual(tuple(figure.get_size_inches()), (22.88, 10.86))
        self.assertIs(figure.canvas, canvas)

    def format_with(self, run, change):
        from trama_qt.graph_format import GraphFormatDialog
        style, xy = self.window.project.format_inputs(run)
        dialog = GraphFormatDialog(self.window, run.result.figure.axes[0], style, xy=xy)
        change(dialog)
        dialog.accept()
        self.assertIsNotNone(dialog.result, dialog.banner.text())
        self.window.project.apply_format(run, dialog.result, xy_update=dialog.xy_update, xy_result=dialog.xy_result)
        dialog.deleteLater()
        return dialog.result

    def test_format_graph_round_trip(self):
        window = self.window
        self.open_example()
        graph = self.run_method("Column graph", {"Variables": ["Control", "Treated"]})
        self.assertTrue(window.actions["format_graph"].isEnabled())

        def change(dialog):
            dialog.texts["title"].setText("Formatted")
            dialog.fonts["title_size"].setText("15")
            dialog.axis_fields["y"]["min"].setText("0")
            dialog.axis_fields["y"]["max"].setText("10")
            dialog.references.setPlainText("Y, 5, limit")

        style = self.format_with(graph, change)
        self.assertEqual(style["title"], "Formatted")
        axes = graph.result.figure.axes[0]
        self.assertEqual(axes.get_title(), "Formatted")
        self.assertEqual(axes.get_ylim(), (0.0, 10.0))
        self.assertTrue(window.project.dirty)

        # A bad value stays in the dialog with a message instead of reaching the graph.
        from trama_qt.graph_format import GraphFormatDialog
        current, xy = window.project.format_inputs(graph)
        dialog = GraphFormatDialog(window, axes, current, xy=xy)
        dialog.axis_fields["y"]["min"].setText("abc")
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertTrue(dialog.banner.text())
        dialog.deleteLater()

        saved = self.folder / "styled.alab"
        window.project.save(saved)
        self.reopen(saved)
        index = next(i for i, r in enumerate(window.project.runs) if r.method == "Column graph")
        window.open_sheet(("graph", index))
        self.wait()
        reopened = window.project.runs[index]
        self.assertEqual(reopened.style["title"], "Formatted")
        self.assertEqual(reopened.result.figure.axes[0].get_title(), "Formatted")

    def test_inspector_preview_apply_and_cancel(self):
        window = self.window
        self.open_example()
        graph = self.run_method("Column graph", {"Variables": ["Control", "Treated"]})
        window.toggle_inspector()
        inspector = window.inspector
        self.assertIs(graph.result.figure.canvas, inspector.canvas)
        self.assertIsNotNone(inspector)
        axes = graph.result.figure.axes[0]
        inspector.widgets["title"].setText("Anteprima")
        inspector._now("title")
        self.assertEqual(axes.get_title(), "Anteprima")  # Previewed on the live figure...
        self.assertNotEqual((graph.style or {}).get("title"), "Anteprima")  # ...not yet confirmed.
        inspector.widgets["ymin"].setText("1")
        inspector._now("yrange")
        self.assertIn("yrange", inspector.errors)  # Both limits are needed.
        inspector.widgets["ymax"].setText("9")
        inspector._now("yrange")
        self.assertNotIn("yrange", inspector.errors)
        self.assertEqual(axes.get_ylim(), (1.0, 9.0))
        self.assertTrue(inspector.apply())
        self.assertEqual(graph.style["title"], "Anteprima")
        self.assertEqual(window.project.tables["groups"].graph_styles[graph.slot]["title"], "Anteprima")

        inspector.widgets["title"].setText("Bozza")
        inspector._now("title")
        self.assertTrue(inspector.has_draft)
        inspector.cancel()  # Closing restores the confirmed style.
        self.assertIsNone(window.inspector)
        self.assertEqual(axes.get_title(), "Anteprima")

        # Leaving the graph with a draft also restores the confirmed style; the panel comes back on the graph.
        window.toggle_inspector()
        window.inspector.widgets["title"].setText("Bozza")
        window.inspector._now("title")
        window.show_sheet("data", "groups")
        self.assertEqual(axes.get_title(), "Anteprima")
        window.inspector_wanted = True
        window.show_sheet("graph", window.project.runs.index(graph))
        self.assertIsNotNone(window.inspector)

    def test_worksheet_preview_keeps_the_grid_and_commits_only_on_apply(self):
        window = self.window
        self.open_example()
        graph = self.run_method("Column graph", {"Variables": ["Control", "Treated"]})
        figure = graph.result.figure
        title = figure.axes[0].get_title()
        window.open_sheet(("data", graph.title))
        canvas = figure.canvas
        sheet = window.sheet
        workspace = window.page.worksheet_preview
        action = window.actions["worksheet_preview"]
        self.assertIn(action, window.command_menus["View"].actions())
        self.assertIsNone(workspace.canvas)

        workspace.preview_box.click()
        self.app.processEvents()
        self.assertTrue(action.isChecked())
        self.assertTrue(workspace.heading.isVisible())
        self.assertEqual(workspace.title_label.text(), graph.title)
        self.assertTrue(workspace.link_buttons["graph"].menu().actions())
        self.assertLess(workspace.format_box.mapTo(workspace, workspace.format_box.rect().topLeft()).y(),
                        workspace.grid.mapTo(workspace, workspace.grid.rect().topLeft()).y())
        self.assertIs(window.sheet, sheet)
        self.assertIs(figure.canvas, canvas)
        self.assertIsNot(workspace.canvas.figure, figure)
        workspace.format_box.click()
        inspector = window.inspector
        inspector.widgets["title"].setText("Confirmed on Apply")
        inspector._now("title")
        self.assertEqual(workspace.canvas.figure.axes[0].get_title(), "Confirmed on Apply")
        self.assertEqual(figure.axes[0].get_title(), title)
        self.assertTrue(inspector.apply())
        self.assertEqual(figure.axes[0].get_title(), "Confirmed on Apply")
        self.assertEqual(window.project.tables[graph.title].graph_styles[graph.slot]["title"], "Confirmed on Apply")

        inspector.widgets["title"].setText("Discard this")
        inspector._now("title")
        inspector.cancel()
        self.assertFalse(workspace.format_box.isChecked())
        self.assertEqual(workspace.canvas.figure.axes[0].get_title(), "Confirmed on Apply")

        self.assertTrue(window.edit_cell(graph.title, 0, 0, "20"))
        self.wait()
        self.assertIs(window.sheet, sheet)
        self.assertIsNot(graph.result.figure, figure)
        self.assertIs(workspace.result, graph.result)
        self.assertEqual(workspace.canvas.figure.axes[0].get_title(), "Confirmed on Apply")
        workspace.link_buttons["graph"].menu().actions()[0].trigger()
        self.assertEqual(window.selected, ("graph", window.project.runs.index(graph)))
        self.assertIsNone(workspace.canvas)

    def test_worksheet_preview_never_starts_an_uncalculated_graph(self):
        window = self.window
        self.open_example()
        graph = self.run_method("Column graph", {"Variables": ["Control", "Treated"]})
        graph.result = None
        window.open_sheet(("data", graph.title))
        window.actions["worksheet_preview"].trigger()
        workspace = window.page.worksheet_preview
        self.assertIsNone(window.job)
        self.assertIsNone(graph.result)
        self.assertIsNone(workspace.canvas)
        self.assertTrue(workspace.calculate.isEnabled())
        workspace.calculate.click()
        self.wait()
        self.assertEqual(window.selected, ("data", graph.title))
        self.assertIs(workspace.result, graph.result)
        self.assertIsNotNone(workspace.canvas)

    def test_annotations(self):
        from trama_qt.annotations import AnnotationEditor, GraphAnnotationsDialog
        window = self.window
        self.open_example()
        graph = self.run_method("Column graph", {"Variables": ["Control", "Treated"]})
        axes = graph.result.figure.axes[0]
        editor = AnnotationEditor(window, axes)
        editor.accept()
        self.assertIsNone(editor.result)  # Empty text.
        editor.text.setPlainText("p < 0,05")
        editor.arrow.setChecked(True)
        editor.target[0].setText("0,5")
        editor.accept()
        self.assertEqual(editor.result["target"], [0.5, 0.5])
        dialog = GraphAnnotationsDialog(window, axes, [])
        dialog.records.append(editor.result)
        dialog.fill(0)
        dialog.accept()
        style = dict(graph.style or {}, annotations=dialog.result)
        window.project.apply_format(graph, style)
        self.assertIn("p < 0,05", [text.get_text() for text in axes.texts])
        saved = self.folder / "notes.alab"
        window.project.save(saved)
        self.reopen(saved)
        index = next(i for i, r in enumerate(window.project.runs) if r.method == "Column graph")
        window.open_sheet(("graph", index))
        self.wait()
        self.assertEqual(window.project.runs[index].style["annotations"][0]["text"], "p < 0,05")

    def test_axis_guides_and_bands(self):
        from analisi.axis_guides import AXIS_BANDS, AXIS_GUIDES
        from trama_qt.axis_guides import AxisBandsDialog, AxisGuidesDialog, BandEditor, GuideEditor
        from trama_qt.graph_format import GraphFormatDialog
        window = self.window
        self.open_example()
        graph = self.run_method("Column graph", {"Variables": ["Control", "Treated"]})
        axes = graph.result.figure.axes[0]
        guide = GuideEditor(window, axes)
        self.assertEqual(guide.fields["axis"].value(), "y")  # X is categorical.
        guide.fields["value"].setText("abc")
        guide.accept()
        self.assertIsNone(guide.result)
        self.assertTrue(guide.problem.text())
        guide.fields["value"].setText("2,5")
        guide.fields["label"].setText("soglia")
        guide.accept()
        self.assertEqual(guide.result["value"], 2.5)
        band = BandEditor(window, axes)
        band.fields["lower"].setText("4")
        band.fields["upper"].setText("1")
        band.accept()
        self.assertIsNone(band.result)  # Lower above upper.
        band.fields["upper"].setText("6")
        band.accept()
        self.assertEqual((band.result["lower"], band.result["upper"]), (4.0, 6.0))

        current, xy = window.project.format_inputs(graph)
        dialog = GraphFormatDialog(window, axes, current, xy=xy)
        guides = AxisGuidesDialog(dialog, axes, [], {"y": "linear"})
        guides.records.append(guide.result)
        guides.fill(0)
        guides.duplicate()
        self.assertEqual(len(guides.records), 2)
        guides.remove()
        guides.accept()
        bands = AxisBandsDialog(dialog, axes, [band.result])
        bands.accept()
        dialog.guide_records[AXIS_GUIDES], dialog.guide_records[AXIS_BANDS] = guides.result, bands.result
        dialog.accept()
        self.assertIsNotNone(dialog.result, dialog.banner.text())
        window.project.apply_format(graph, dialog.result)
        saved = self.folder / "guides.alab"
        window.project.save(saved)
        self.reopen(saved)
        index = next(i for i, r in enumerate(window.project.runs) if r.method == "Column graph")
        window.open_sheet(("graph", index))
        self.wait()
        style = window.project.runs[index].style
        self.assertEqual(style[AXIS_GUIDES][0]["label"], "soglia")
        self.assertEqual(style[AXIS_BANDS][0]["upper"], 6.0)

    def test_shapes(self):
        from analisi.graph_shapes import SHAPES
        from trama_qt.shapes import GraphShapesDialog, ShapeEditor
        window = self.window
        self.open_example()
        graph = self.run_method("Column graph", {"Variables": ["Control", "Treated"]})
        self.assertTrue(window.actions["shapes"].isEnabled())
        axes = graph.result.figure.axes[0]
        editor = ShapeEditor(window, axes)
        self.assertFalse(editor.fields["fill"].isEnabled())  # A line has no interior.
        editor.fields["x2"].setText("0,2")
        editor.fields["y2"].setText("0,3")
        editor.accept()
        self.assertIsNone(editor.result)  # Zero-length line.
        self.assertTrue(editor.problem.text())
        editor.fields["kind"].set("rectangle")
        self.assertTrue(editor.fields["fill"].isEnabled())
        editor.fields["x2"].setText("0,6")
        editor.fields["y2"].setText("0,8")
        editor.fields["fill"].setText("#ffeeaa")
        editor.fields["hatch"].set("diagonal")
        editor.accept()
        rectangle = editor.result
        self.assertEqual(rectangle["points"], [[0.2, 0.3], [0.6, 0.8]])
        dialog = GraphShapesDialog(window, axes, [rectangle])
        dialog.duplicate()
        dialog.move(-1)
        self.assertEqual(len(dialog.records), 2)
        dialog.remove()
        dialog.accept()
        window.project.apply_format(graph, dict(graph.style or {}, shapes=dialog.result))
        saved = self.folder / "shapes.alab"
        window.project.save(saved)
        self.reopen(saved)
        index = next(i for i, r in enumerate(window.project.runs) if r.method == "Column graph")
        window.open_sheet(("graph", index))
        self.wait()
        self.assertEqual(window.project.runs[index].style[SHAPES][0]["hatch"], "diagonal")

    def test_pairwise_comparisons_and_letters(self):
        from unittest import mock
        from analisi import pairwise_graph as pg
        from trama_qt.pairwise import PairwiseDialog
        window = self.window
        self.open_example()
        self.run_method("Paired t-test (columns)", {"First": "Control", "Second": "Treated"})
        window.open_sheet(("data", "groups"))
        self.run_method("Column graph", {"Variables": ["Control", "Treated"]})
        index = len(window.project.runs) - 1
        window.open_sheet(("graph", index))
        self.wait()
        self.assertTrue(window.actions["pairwise"].isEnabled())
        seen = {}

        def run_dialog(dialog):
            seen["rows"] = len(dialog.rows)
            dialog.cutoff.setText("2")
            dialog.filter.set(pg.AT_OR_BELOW)
            dialog.accept()
            seen["problem"] = dialog.problem.text()
            dialog.cutoff.setText("0,05")
            dialog.filter.set(pg.NO_FILTER)
            dialog.label.set(pg.P_VALUE)
            dialog.accept()
            return PairwiseDialog.DialogCode.Accepted

        with mock.patch.object(PairwiseDialog, "exec", run_dialog):
            window.pairwise_comparisons()
            self.wait()
        self.assertEqual(seen["rows"], 1)
        self.assertTrue(seen["problem"])  # Cutoff above 1.
        run = window.project.runs[index]
        self.assertEqual(run.options[pg.SECTION]["Label"], pg.P_VALUE)
        self.assertTrue(pg.drawn_brackets(run.result.figure))

        def letters(dialog):
            self.assertEqual(dialog.display.value(), pg.LETTERS)
            dialog.accept()
            return PairwiseDialog.DialogCode.Accepted

        window.open_sheet(("graph", index))
        with mock.patch.object(PairwiseDialog, "exec", letters):
            window.pairwise_comparisons(letters=True)
            self.wait()
        run = window.project.runs[index]
        self.assertEqual(run.options[pg.SECTION]["Display"], pg.LETTERS)
        self.assertTrue(pg.drawn_letters(run.result.figure))

    def test_duplicate_and_save_family(self):
        from unittest import mock
        from trama_qt.family import FamilyDialog
        window = self.window
        self.open_example()
        graph = self.run_method("Column graph", {"Variables": ["Control", "Treated"]})
        window.open_sheet(("data", "groups"))
        self.assertTrue(window.actions["duplicate_family"].isEnabled())
        seen = {}

        def duplicate(dialog):
            seen["preview"] = dialog.preview.toPlainText()
            dialog.name.setText("groups")
            dialog.accept()
            seen["problem"] = dialog.problem.text()  # The name is taken.
            dialog.name.setText("Repeat")
            dialog.accept()
            return FamilyDialog.DialogCode.Accepted

        with mock.patch.object(FamilyDialog, "exec", duplicate):
            window.duplicate_family()
            self.wait()
        self.assertIn("Column graph", seen["preview"])
        self.assertTrue(seen["problem"])
        self.assertIn("Repeat", window.project.tables)
        self.assertEqual([run.method for run in window.project.runs if run.title == "Repeat"], ["Column graph"])
        self.assertEqual(window.selected, ("data", "Repeat"))
        self.assertTrue(window.project.dirty)

        target = self.folder / "family.alab"
        window.open_sheet(("graph", window.project.runs.index(graph)))
        self.wait()
        with mock.patch.object(FamilyDialog, "exec", lambda dialog: dialog.accept() or FamilyDialog.DialogCode.Accepted), \
                mock.patch("trama_qt.window.QFileDialog.getSaveFileName", return_value=(str(target), "")):
            window.save_family_as()
            self.wait()
        self.assertTrue(target.exists())
        from analisi.data import load_workspace
        tables, _, _ = load_workspace(target, include_info=True)
        self.assertEqual(list(tables), ["groups"])

    def test_duplicate_graph_with_empty_responses_opens_its_data_for_reuse(self):
        from unittest.mock import patch
        from trama_qt.family import FamilyDialog

        window = self.window
        self.open_example()
        graph = self.run_method("Column graph", {"Variables": ["Control", "Treated"]})
        window.open_sheet(("graph", window.project.runs.index(graph)))
        source = window.project.tables["groups"]

        def duplicate(dialog):
            dialog.name.setText("Repeat ")
            self.assertFalse(any(option.isChecked() for option in dialog.blank_options.values()))
            dialog.blank_options["values"].setChecked(True)
            dialog.blank_options["graph_titles"].setChecked(True)
            dialog.accept()
            return FamilyDialog.DialogCode.Accepted

        with patch.object(FamilyDialog, "exec", duplicate):
            window.actions["duplicate_family"].trigger()
            self.wait()
        copied = window.project.tables["Repeat groups"]
        self.assertEqual(window.selected, ("data", "Repeat groups"))
        self.assertTrue(copied.raw.isna().all().all())
        self.assertTrue(source.raw.notna().any().any())
        self.assertEqual(copied.analyses, source.analyses)
        self.assertEqual(copied.graph_styles[0]["title"], "")

    def test_variable_properties_validates_edits_and_survives_undo_and_save(self):
        from unittest.mock import patch
        import pandas as pd
        from analisi.data import load_workspace, save_project
        from analisi.variable_types import VARIABLE_TYPES
        from trama_qt.variables import VariablesDialog

        window = self.window
        frame = pd.DataFrame({"ID": ["001", "002"], "Measurement": ["1,25", "2,50"], "Group": ["A", "B"]})
        window.project.add_tables({"Variables": frame})
        window.open_sheet(("data", "Variables"))
        self.assertIn(window.actions["variable_properties"], window.command_menus["Change"].actions())

        def apply(dialog):
            dialog.table.item(0, 0).setText("Group")
            dialog.accept()
            self.assertTrue(dialog.problem.text())
            self.assertFalse(window.project.tables["Variables"].raw.attrs.get(VARIABLE_TYPES))
            dialog.table.item(0, 0).setText("Code")
            dialog.types[1].setCurrentIndex(dialog.types[1].findData("numeric"))
            dialog.types[2].setCurrentIndex(dialog.types[2].findData("categorical"))
            dialog.accept()
            return VariablesDialog.DialogCode.Accepted

        with patch.object(VariablesDialog, "exec", apply):
            window.actions["variable_properties"].trigger()
        dataset = window.project.tables["Variables"]
        self.assertEqual(list(dataset.raw["Measurement"]), [1.25, 2.50])
        self.assertEqual(list(dataset.raw["Code"]), ["001", "002"])
        self.assertEqual(dataset.raw.attrs[VARIABLE_TYPES], {"Measurement": "numeric", "Group": "categorical"})
        window.actions["undo"].trigger()
        self.assertEqual(list(dataset.raw), ["ID", "Measurement", "Group"])
        self.assertNotIn(VARIABLE_TYPES, dataset.raw.attrs)
        window.actions["redo"].trigger()
        path = self.folder / "variables.alab"
        save_project(path, window.project.tables)
        tables, _ = load_workspace(path)
        self.assertEqual(tables["Variables"].raw.attrs[VARIABLE_TYPES], dataset.raw.attrs[VARIABLE_TYPES])

    def test_explicit_numeric_type_survives_empty_paste_after_renaming_a_formula_input(self):
        import pandas as pd
        from analisi.data import Dataset
        from trama_qt.project import Project

        project = Project()
        dataset = Dataset(pd.DataFrame({"Input": pd.Series([pd.NA], dtype="Float64")}),
                          formulas={"Output": '=COL("Input") * 2'})
        project.tables["Typed"] = dataset
        project.change_variables("Typed", {"Input": ("Renamed", "numeric")})
        with self.assertRaisesRegex(ValueError, "Renamed"):
            project.paste("Typed", 0, 0, [["abc"]])
        self.assertTrue(dataset.raw["Renamed"].isna().all())
        project.paste("Typed", 0, 0, [["2,5"]])
        self.assertEqual(dataset.frame()["Output"].iloc[0], 5)

    def test_grid_column_rename_keeps_chained_formulas_and_text_criteria(self):
        from pandas.testing import assert_frame_equal

        from analisi.data import Dataset
        from trama_qt.project import Project

        project = Project()
        data = pd.DataFrame({"Amount": [1.0, 3.0, 4.0], "Treatment": ["Amount", "Amount", "Other"]})
        formulas = {
            "Twice": "=Amount * 2",
            "Mean": "=AVERAGEIF(Treatment, 'Amount', COL ('Amount'))",
            "Adjusted": "=COL ('Twice') - Mean",
            "Filtered": '=MEAN(Amount) OVER Treatment WHERE Treatment = "Amount"',
        }
        dataset = Dataset(data, formulas=formulas, table_format="multivariable")
        project.tables["Typed"] = dataset
        expected = dataset.frame().rename(columns={"Amount": "Dose $"})

        project.rename_column("Typed", 0, "Dose $")
        assert_frame_equal(dataset.frame(), expected)
        project.undo()
        self.assertEqual(dataset.formulas, formulas)
        project.undo(redo=True)
        assert_frame_equal(dataset.frame(), expected)
        path = self.folder / "renamed-formula-source.alab"
        project.save(path)
        restored = Project()
        restored.load(path)
        self.assertEqual(restored.tables["Typed"].formulas, dataset.formulas)
        assert_frame_equal(restored.tables["Typed"].frame(), expected, check_dtype=False)

    def test_edit_menu_copies_the_visible_result_table(self):
        window = self.window
        self.open_example()
        self.run_method("Descriptive statistics", {"Variables": ["Control", "Treated"]})
        view = window.result_tabs.currentWidget()
        view.setCurrentIndex(view.model().index(0, 0))
        action = window.actions["copy"]
        self.assertTrue(action.isEnabled())
        self.assertIn(action, window.command_menus["Edit"].actions())
        action.trigger()
        self.assertTrue(self.app.clipboard().text())

    def test_open_info_only_project_shows_the_first_sheet(self):
        from analisi.data import save_project
        from analisi.info import InfoSheet

        first = InfoSheet("Study", (("Run", "005"),), "First note")
        second = InfoSheet("Protocol", notes="Second note")
        path = self.folder / "info.alab"
        save_project(path, {}, info_sheets=[first, second])

        self.window.open_path(path)
        self.assertEqual(self.window.selected, ("info", first.uid))
        self.assertEqual(self.window.info_editor.sheet, first)
        self.assertFalse(self.window.project.dirty)

    def test_legacy_info_recovers_fields_when_its_note_cannot_be_read(self):
        import json
        from zipfile import ZipFile

        path = self.folder / "info.pzf"
        with ZipFile(path, "w") as archive:
            archive.writestr("document.json", json.dumps({"sheets": {"info": ["study"]}}))
            archive.writestr("info/study/sheet.json", json.dumps({
                "@class": "InfoSheet", "uid": "study", "title": "Study",
                "constants": [{"name": "Run", "value": {"string": "005"}}],
                "notesText": {"string": None},
            }))
        original = path.read_bytes()
        self.window.open_path(path)
        sheet = self.window.info_editor.sheet
        self.assertEqual(sheet.fields, (("Run", "005"),))
        self.assertEqual(sheet.notes, "")
        self.assertIn(tr("import.skipped_info_note", name="Study"), self.window.message.text())

        saved = self.folder / "converted.alab"
        self.window.project.save(saved)
        self.reopen(saved)
        self.assertEqual(self.window.info_editor.sheet, sheet)
        self.assertEqual(path.read_bytes(), original)

    def test_legacy_info_archive_emphasis_survives_the_editor_and_save(self):
        import json
        from zipfile import ZipFile
        from analisi.info import NOTE_ITALIC, NOTE_UNDERLINE

        source = self.folder / "styled-notes.pzf"
        with ZipFile(source, "w") as archive:
            archive.writestr("document.json", json.dumps({"sheets": {"info": ["study"]}}))
            archive.writestr("info/study/sheet.json", json.dumps({
                "@class": "InfoSheet", "uid": "study", "title": "Study",
                "notesText": {"string": "🧪\rµL", "version": 1, "formatting": [
                    {"range": "0", "attributes": {"italic": True}},
                    {"range": "2~3", "attributes": {"underline": True}},
                ]},
            }))
        original = source.read_bytes()
        expected = ("🧪\nµL", ((0, 1, NOTE_ITALIC), (2, 4, NOTE_UNDERLINE)))
        self.window.open_path(source)
        editor = self.window.info_editor
        self.assertEqual(editor.read_notes(), expected)
        editor.flush()
        self.assertEqual((editor.sheet.notes, editor.sheet.note_styles), expected)
        uid = editor.sheet.uid
        saved = self.folder / "styled-notes.alab"
        self.window.project.save(saved)
        self.reopen(saved)
        self.assertEqual(self.window.info_editor.sheet.uid, uid)
        self.assertEqual(self.window.info_editor.read_notes(), expected)
        self.assertEqual(source.read_bytes(), original)

    def test_info_selection_import_save_and_copy_immediately_after_reopen(self):
        import json
        from unittest.mock import patch
        from zipfile import ZipFile
        from PySide6.QtTest import QTest
        from analisi.info import InfoSelection

        source = self.folder / "selection.pzf"
        with ZipFile(source, "w") as archive:
            archive.writestr("document.json", json.dumps({"sheets": {"info": ["study"]}}))
            archive.writestr("info/study/sheet.json", json.dumps({
                "@class": "InfoSheet", "uid": "study", "title": "Study",
                "constants": [{"name": "First", "value": "007"}, {"name": "Site", "value": "Nord"}],
                "selectedCellsRange": {"startCell": {"row": 0, "column": 0},
                                       "endCell": {"row": 1, "column": 1}}}))

        window = self.window
        window.show()
        window.activateWindow()
        window.open_path(source)
        self.app.processEvents()

        def copied():
            focus = self.app.focusWidget()
            self.assertIs(focus, window.info_editor.table)
            self.app.clipboard().setText("sentinel")
            QTest.keyClick(focus, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
            return self.app.clipboard().text().splitlines()

        self.assertEqual(copied(), ["First\t007", "Site\tNord"])
        table = window.info_editor.table
        QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton,
                         pos=table.visualItemRect(table.item(0, 1)).center())
        QTest.keyClick(table, Qt.Key.Key_Down, Qt.KeyboardModifier.ShiftModifier)
        self.assertEqual(copied(), ["007", "Nord"])
        saved = self.folder / "selection.alab"
        with patch("trama_qt.window.QFileDialog.getSaveFileName", return_value=(str(saved), "")):
            self.assertTrue(window.save(as_new=True))
        self.reopen(saved)
        self.assertEqual(copied(), ["007", "Nord"])
        self.assertEqual(window.info_editor.sheet.selection, InfoSelection(0, 1, 1, 1))
        table = window.info_editor.table
        QTest.keyClick(table, Qt.Key.Key_Down, Qt.KeyboardModifier.ShiftModifier)
        self.assertEqual(window.info_editor.constant_selection(), InfoSelection(0, 1, 2, 1))
        copied()
        self.assertEqual(self.app.clipboard().text(), "007\r\nNord\r\n")
        QTest.keyClick(table, Qt.Key.Key_Up, Qt.KeyboardModifier.ShiftModifier)
        self.assertEqual(copied(), ["007", "Nord"])
        QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton,
                         pos=table.visualItemRect(table.item(0, 0)).center())
        self.assertEqual(copied(), ["First"])
        window.flush_info()
        self.assertFalse(window.project.dirty)
        self.assertTrue(window.save())
        self.reopen(saved)
        self.assertEqual(copied(), ["First"])

    def test_info_widths_survive_drag_resize_and_reopen(self):
        import json
        from zipfile import ZipFile
        from PySide6.QtCore import QPoint
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QSplitter

        source = self.folder / "column-widths.pzf"
        with ZipFile(source, "w") as archive:
            archive.writestr("document.json", json.dumps({"sheets": {"info": ["study"]}}))
            archive.writestr("info/study/sheet.json", json.dumps({
                "@class": "InfoSheet", "uid": "study", "title": "Study",
                "uiState": {"constantPanelProportion": 0.6, "columnNamesWidth": 0.3, "columnValuesWidth": 0.7},
            }))
        self.window.resize(1400, 800)
        self.window.show()
        self.window.open_path(source)
        QApplication.processEvents()
        editor = self.window.info_editor
        table = editor.table

        def assert_geometry(editor, panel, name, value):
            sizes = editor.findChild(QSplitter).sizes()
            self.assertAlmostEqual(sizes[0] / sum(sizes), panel, delta=0.005)
            area = editor.table.viewport().width()
            for col, fraction in enumerate((name, value)):
                self.assertAlmostEqual(editor.table.columnWidth(col), area * fraction, delta=1)

        def drag(widget, start, dx):
            QTest.mousePress(widget, Qt.MouseButton.LeftButton, pos=start)
            QTest.mouseMove(widget, start + QPoint(dx, 0))
            QTest.mouseRelease(widget, Qt.MouseButton.LeftButton, pos=start + QPoint(dx, 0))
            QApplication.processEvents()

        assert_geometry(editor, 0.6, 0.3, 0.7)
        header = table.horizontalHeader()
        first, second = table.columnWidth(0), table.columnWidth(1)
        drag(header.viewport(), QPoint(first - 1, header.height() // 2), 50)
        self.assertEqual((table.columnWidth(0), table.columnWidth(1)), (first + 50, second))
        self.assertGreater(table.horizontalScrollBar().maximum(), 0)
        handle = editor.split.handle(1)
        drag(handle, handle.rect().center(), -50)
        widths = editor.sheet.widths
        self.assertLess(widths.panel, 0.59)
        self.assertGreater(widths.name, 0.3)
        self.assertEqual(widths.value, 0.7)
        self.window.resize(1300, 750)
        QApplication.processEvents()
        self.assertEqual(editor.sheet.widths, widths)
        assert_geometry(editor, widths.panel, widths.name, widths.value)
        saved = self.folder / "widths.alab"
        self.window.project.save(saved)
        self.reopen(saved)
        QApplication.processEvents()
        editor = self.window.info_editor
        self.assertEqual(editor.sheet.widths, widths)
        assert_geometry(editor, widths.panel, widths.name, widths.value)

    def test_info_clear_cells_and_cut_note_selection(self):
        from analisi.info import InfoSheet
        from PySide6.QtTest import QTest

        self.open_example()
        sheet = InfoSheet("Study", (("Run", "001"), ("Dose", "2,5"), ("Site", "Nord")), notes="Nord Été")
        window = self.window
        window.project.update_info_sheets({sheet.uid: sheet})
        window.open_sheet(("info", sheet.uid))
        editor = window.info_editor
        table = editor.table
        window.show()
        window.activateWindow()
        table.setFocus()
        self.app.processEvents()
        table.setCurrentCell(1, 0)
        QTest.keyClick(table, Qt.Key.Key_Right, Qt.KeyboardModifier.ShiftModifier)
        QTest.keyClick(table, Qt.Key.Key_Down, Qt.KeyboardModifier.ShiftModifier)
        self.app.clipboard().setText("sentinel")
        self.assertTrue(window.actions["cut"].isEnabled())
        QTest.keyClick(table, Qt.Key.Key_X, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(self.app.clipboard().text().replace("\r\n", "\n"), "Dose\t2,5\nSite\tNord")
        self.assertEqual(editor.sheet.fields, (("Run", "001"), ("", ""), ("", "")))
        window.actions["undo"].trigger()
        self.assertEqual(editor.sheet.fields, sheet.fields)
        table.setCurrentCell(1, 0)
        QTest.keyClick(table, Qt.Key.Key_Right, Qt.KeyboardModifier.ShiftModifier)
        QTest.keyClick(table, Qt.Key.Key_Down, Qt.KeyboardModifier.ShiftModifier)
        self.app.clipboard().setText("sentinel")
        self.assertTrue(window.actions["clear_cells"].isEnabled())
        QTest.keyClick(table, Qt.Key.Key_Delete)
        self.assertEqual(editor.sheet.fields, (("Run", "001"), ("", ""), ("", "")))
        self.assertEqual(table.rowCount(), 4)
        self.assertEqual(self.app.clipboard().text(), "sentinel")
        window.actions["undo"].trigger()
        self.assertEqual(editor.sheet.fields, sheet.fields)
        table.setCurrentCell(2, 1)
        window.actions["clear_cells"].trigger()
        self.assertEqual(editor.sheet.fields[-1], ("Site", ""))
        editor.notes.setFocus()
        self.app.processEvents()
        cursor = editor.notes.textCursor()
        cursor.setPosition(5)
        cursor.setPosition(8, cursor.MoveMode.KeepAnchor)
        editor.notes.setTextCursor(cursor)
        self.assertTrue(window.actions["cut"].isEnabled())
        self.assertFalse(window.actions["clear_cells"].isEnabled())
        window.actions["cut"].trigger()
        self.assertEqual(self.app.clipboard().text(), "Été")
        self.assertEqual(editor.notes.toPlainText(), "Nord ")
        window.actions["undo"].trigger()
        self.assertEqual(editor.notes.toPlainText(), "Nord Été")
        self.assertEqual(editor.sheet.fields[-1], ("Site", ""))

    def test_info_sheet_editing(self):
        from unittest import mock
        from analisi.info import NOTE_BOLD
        from trama_qt.info_editor import InfoDetails
        window = self.window
        self.open_example()

        def details(dialog):
            dialog.title.setText("Esperimento")
            dialog.scope.setCurrentIndex(1)  # The groups table.
            dialog.accept()
            return InfoDetails.DialogCode.Accepted

        with mock.patch.object(InfoDetails, "exec", details):
            window.new_info()
        self.assertEqual(window.selected[0], "info")
        uid = window.selected[1]
        editor = window.info_editor
        editor.add_row()
        row = len(editor.sheet.fields) - 1
        editor.table.item(row, 0).setText("Dose")
        editor.table.item(row, 1).setText("10")
        self.assertEqual(window.project.tables["groups"].info.get("dose"), "10")
        editor.notes.setPlainText("Nota importante")
        cursor = editor.notes.textCursor()
        cursor.setPosition(5)
        cursor.setPosition(15, cursor.MoveMode.KeepAnchor)
        editor.notes.setTextCursor(cursor)
        editor.toggle_style(NOTE_BOLD)
        window.open_sheet(("data", "groups"))  # Leaving the sheet stores the notes.
        sheet = window.project.info_sheets[uid]
        self.assertEqual((sheet.notes, sheet.note_styles), ("Nota importante", ((5, 15, NOTE_BOLD),)))
        saved = self.folder / "info.alab"
        window.project.save(saved)
        self.reopen(saved)
        sheet = next(iter(window.project.info_sheets.values()))
        self.assertEqual((sheet.title, sheet.table), ("Esperimento", "groups"))
        self.assertIn(("Dose", "10"), sheet.fields)
        self.assertEqual(sheet.note_styles, ((5, 15, NOTE_BOLD),))
        window.open_sheet(("info", sheet.uid))
        with mock.patch("trama_qt.window.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes):
            window.remove_info()
        self.assertFalse(window.project.info_sheets)

    def test_info_multiline_styles_survive_navigation_and_can_be_toggled(self):
        from PySide6.QtGui import QTextCursor
        from analisi.info import InfoSheet, NOTE_BOLD, NOTE_ITALIC, NOTE_UNDERLINE

        self.open_example()
        window = self.window
        text = "\nA🧪\n\nB\n"
        styles = ((0, 1, NOTE_ITALIC), (3, 5, NOTE_UNDERLINE), (6, 7, NOTE_ITALIC))
        sheet = InfoSheet("Multiline notes", notes=text, note_styles=styles)
        window.project.update_info_sheets({sheet.uid: sheet})
        saved = self.folder / "multiline-notes.alab"
        window.project.save(saved)
        self.reopen(saved)
        window.open_sheet(("info", sheet.uid))
        reopened_notes = window.info_editor.read_notes()
        window.open_sheet(("data", "groups"))
        self.assertEqual(reopened_notes, (text, styles))
        self.assertFalse(window.project.dirty)

        window.open_sheet(("info", sheet.uid))
        editor = window.info_editor
        cursor = editor.notes.textCursor()
        cursor.select(QTextCursor.SelectionType.Document)
        editor.notes.setTextCursor(cursor)
        editor.toggle_style(NOTE_BOLD)
        expected = ((0, 1, NOTE_BOLD | NOTE_ITALIC), (1, 3, NOTE_BOLD),
                    (3, 5, NOTE_BOLD | NOTE_UNDERLINE), (5, 6, NOTE_BOLD),
                    (6, 7, NOTE_BOLD | NOTE_ITALIC))
        self.assertEqual(editor.read_notes(), (text, expected))
        editor.toggle_style(NOTE_BOLD)
        window.open_sheet(("data", "groups"))
        window.project.save(saved)
        self.reopen(saved)
        self.assertEqual(window.project.info_sheets[sheet.uid], sheet)

    def test_info_typing_emphasis_shortcuts_ribbon_and_reopen(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        from analisi.info import InfoSheet, NOTE_BOLD, NOTE_ITALIC, NOTE_UNDERLINE

        self.open_example()
        window = self.window
        sheet = InfoSheet("Study")
        window.project.update_info_sheets({sheet.uid: sheet})
        window.open_sheet(("info", sheet.uid))
        editor = window.info_editor
        window.show()
        window.activateWindow()
        editor.notes.setFocus()
        QApplication.processEvents()
        bold = window.actions["text_bold"]
        italic = window.actions["text_italic"]
        self.assertTrue(bold.isEnabled())
        self.assertTrue(window.actions["text_font"].isEnabled())
        QTest.keyClicks(editor.notes, "a")
        QTest.keyClick(editor.notes, Qt.Key.Key_B, Qt.KeyboardModifier.ControlModifier)
        self.assertTrue(bold.isChecked())
        QTest.keyClicks(editor.notes, "b")
        QTest.keyClick(editor.notes, Qt.Key.Key_I, Qt.KeyboardModifier.ControlModifier)
        self.assertTrue(italic.isChecked())
        QTest.keyClicks(editor.notes, "c")
        bold.trigger()
        QTest.keyClicks(editor.notes, "d")
        italic.trigger()
        QTest.keyClick(editor.notes, Qt.Key.Key_U, Qt.KeyboardModifier.ControlModifier)
        QTest.keyClicks(editor.notes, "e")
        window.actions["text_underline"].trigger()
        QTest.keyClicks(editor.notes, "f")
        expected = ((1, 2, NOTE_BOLD), (2, 3, NOTE_BOLD | NOTE_ITALIC),
                    (3, 4, NOTE_ITALIC), (4, 5, NOTE_UNDERLINE))
        self.assertEqual(editor.read_notes(), ("abcdef", expected))
        editor.notes.selectAll()
        self.assertEqual(bold.property("textState"), "mixed")
        editor.table.setFocus()
        QApplication.processEvents()
        self.assertFalse(bold.isEnabled())
        window.open_sheet(("data", "groups"))
        saved = self.folder / "typing.alab"
        window.project.save(saved)
        self.reopen(saved)
        self.assertEqual(window.project.info_sheets[sheet.uid].note_styles, expected)

    def test_info_import_keeps_pending_typing_and_undo_after_rejection(self):
        from unittest.mock import patch
        from analisi.info import InfoSheet, NOTE_BOLD

        self.open_example()
        sheet = InfoSheet("Study", notes="AB", note_styles=((0, 1, NOTE_BOLD),))
        self.window.project.update_info_sheets({sheet.uid: sheet})
        self.window.open_sheet(("info", sheet.uid))
        editor = self.window.info_editor
        errors = []
        editor.error = errors.append
        cursor = editor.notes.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        cursor.insertText("🧪")
        path = self.folder / "append.txt"
        with patch("analisi.info.MAX_INFO_NOTES", 8), patch(
                "trama_qt.info_editor.QFileDialog.getOpenFileName", return_value=(str(path), "")):
            for invalid in (b"1234", b"a\x00b"):
                path.write_bytes(invalid)
                editor.import_notes()
                self.assertEqual(editor.read_notes(), ("AB🧪", sheet.note_styles))
                self.assertTrue(editor.notes.document().isUndoAvailable())
            self.assertEqual(len(errors), 2)
            path.write_bytes(b"\xef\xbb\xbfX\r\nY")
            editor.import_notes()
        self.assertEqual(editor.sheet.notes, "AB🧪\n\nX\nY")
        self.assertEqual(editor.sheet.note_styles, sheet.note_styles)
        self.window.actions["undo"].trigger()
        self.assertEqual(editor.sheet.notes, "AB🧪")
        self.assertEqual(editor.read_notes(), ("AB🧪", sheet.note_styles))

    def test_info_undo_keeps_note_edits_separate_from_worksheet_history(self):
        from PySide6.QtGui import QTextCursor
        from analisi.info import InfoSheet, NOTE_UNDERLINE

        self.open_example()
        window = self.window
        window.edit_cell("groups", 0, 0, "8")
        sheet = InfoSheet("Study", notes="Dose 🧪\nReadout")
        window.project.update_info_sheets({sheet.uid: sheet})
        window.open_sheet(("info", sheet.uid))
        editor = window.info_editor
        self.assertFalse(window.actions["undo"].isEnabled())
        cursor = editor.notes.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText("!")
        cursor.select(QTextCursor.SelectionType.Document)
        editor.notes.setTextCursor(cursor)
        editor.toggle_style(NOTE_UNDERLINE)
        styled = (sheet.notes + "!", ((0, len(sheet.notes) + 1, NOTE_UNDERLINE),))
        self.assertEqual(editor.read_notes(), styled)
        for action, expected in (("undo", (sheet.notes + "!", ())), ("undo", (sheet.notes, ())),
                                 ("redo", (sheet.notes + "!", ())), ("redo", styled)):
            self.assertTrue(window.actions[action].isEnabled())
            window.actions[action].trigger()
            self.assertEqual(editor.read_notes(), expected)
            self.assertEqual(window.selected, ("info", sheet.uid))
            self.assertEqual(window.project.tables["groups"].raw.iat[0, 0], 8)
        window.open_sheet(("data", "groups"))
        window.undo()
        self.assertEqual(window.project.tables["groups"].raw.iat[0, 0], 4.1)
        self.assertEqual(window.project.info_sheets[sheet.uid].note_styles, styled[1])

    def test_format_xy_graph_recipe(self):
        window = self.window
        self.open_example()
        graph = self.run_method("XY series", {"X": "Control", "Y columns": ["Treated"]})

        def change(dialog):
            dialog.selector.setCurrentIndex(0)
            dialog.draw.set("Line and points")
            dialog.right["title"].setText("Right")

        self.format_with(graph, change)
        self.assertEqual(graph.options["Series style"], {"Treated": "Line and points"})
        self.assertEqual(window.project.tables["groups"].analyses[graph.slot][1]["Series style"],
                         {"Treated": "Line and points"})

    def test_xy_mixed_graph_editors_preserve_geometry_and_recipe(self):
        from unittest.mock import patch
        from matplotlib.container import BarContainer
        from PySide6.QtWidgets import QFileDialog
        from analisi.i18n import active_language, set_language
        from analisi.presentation import xy_artists, xy_gid
        from analisi.xy_series import BAR_WIDTH, BARS, STEP, XY_METHOD
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.graph_format import GraphFormatDialog
        from trama_qt.window import MainWindow

        self.addCleanup(set_language, active_language())
        set_language("it")
        self.window._ask = MainWindow._ask.__get__(self.window)
        source = self.folder / "Measurements.csv"
        pd.DataFrame({"X": [1, 2, 3, 4], "Repeated X": [1, 1, 3, 4],
                      "Left $": [2, 3, None, -1], "Right": [5, 7, 6, 4],
                      "Trend": [3, 4, None, 2]}).to_csv(source, index=False)
        self.window.open_path(source)

        def choose_data(dialog):
            controls = {name: widget for name, (_, widget) in dialog.controls.items()}
            x = controls["X"]
            x.setCurrentIndex(x.findData("X"))
            ys = controls["Y columns"]
            for i in range(ys.count()):
                item = ys.item(i)
                item.setCheckState(Qt.CheckState.Checked if item.text() in ("Left $", "Right", "Trend")
                                   else Qt.CheckState.Unchecked)
            dialog.run_button.click()
            self.assertIsNotNone(dialog.result, dialog.banner.text())
            return AnalysisDialog.DialogCode.Accepted

        with patch.object(AnalysisDialog, "exec", choose_data):
            self.window.analyze(method=XY_METHOD)
            self.wait()
        run, = self.window.project.runs
        self.assertEqual(self.window.selected, ("graph", 0))

        def format_mixed(dialog):
            dialog.show()
            dialog.tabs.setCurrentIndex(2)
            self.app.processEvents()
            self.assertTrue(dialog.bar_width.isHidden())
            dialog.series_fields["marker_color"].setText("#222222")
            dialog.draw.set(BARS)
            self.assertEqual(dialog.draw.currentText(), "Barre")
            self.assertFalse(dialog.bar_width.isHidden())
            self.assertTrue(dialog.series_fields["visible"].isEnabled())
            self.assertFalse(dialog.series_fields["marker_color"].isEnabled())
            dialog.series_fields["visible"].setChecked(False)
            dialog.selector.setCurrentIndex(1)
            dialog.draw.set(BARS)
            dialog.side.set("Right")
            dialog.selector.setCurrentIndex(2)
            dialog.draw.set(STEP)
            self.assertEqual(dialog.draw.currentText(), "Gradini")
            self.assertTrue(dialog.series_fields["width"].isEnabled())
            self.assertFalse(dialog.series_fields["marker"].isEnabled())
            dialog.bar_width.setText("0")
            dialog.accept()
            self.assertIsNone(dialog.result)
            self.assertIs(dialog.focusWidget(), dialog.bar_width)
            self.assertIn("larghezza", dialog.banner.text().lower())
            dialog.bar_width.setText("1,2")

            dialog.right["scale"].set("Log")
            dialog.accept()
            self.assertIsNone(dialog.result)
            self.assertIs(dialog.focusWidget(), dialog.right["scale"])
            dialog.right["scale"].set("Linear")
            dialog.scales["y"].set("log")
            dialog.accept()
            self.assertIsNone(dialog.result)
            self.assertIs(dialog.focusWidget(), dialog.scales["y"])
            dialog.scales["y"].set("linear")
            dialog.scales["x"].set("log")
            dialog.accept()
            self.assertIsNone(dialog.result)
            self.assertIs(dialog.focusWidget(), dialog.scales["x"])
            dialog.scales["x"].set("linear")
            dialog.accept()
            self.assertIsNotNone(dialog.result, dialog.banner.text())
            return GraphFormatDialog.DialogCode.Accepted

        with patch.object(GraphFormatDialog, "exec", format_mixed):
            self.window.format_graph()
        self.assertEqual(run.options[BAR_WIDTH], 1.2)
        self.assertEqual(run.options["Series style"], {"Left $": BARS, "Right": BARS, "Trend": STEP})
        self.assertEqual(run.style["series"]["xy:1:Left $"]["marker_color"], "#222222")

        def artists(current):
            return {xy_gid(artist): artist for artist in xy_artists(current.result.figure.axes[0])}

        drawn = artists(run)
        left, right = drawn["xy:1:Left $"], drawn["xy:1:Right"]
        self.assertIsInstance(left, BarContainer)
        self.assertEqual(drawn["xy:1:Trend"].get_drawstyle(), "steps-post")
        self.assertFalse(any(rect.get_visible() for rect in left.patches))
        self.assertEqual(len(left.patches), 3)
        for bar, center in ((left.patches[0], .7), (right.patches[0], 1.3)):
            self.assertAlmostEqual(bar.get_width(), .6)
            self.assertAlmostEqual(bar.get_x() + bar.get_width() / 2, center)
        self.assertIs(right.patches[0].axes, run.result.figure.axes[1])

        self.window.toggle_inspector()
        inspector = self.window.inspector
        self.assertIsNotNone(inspector)
        inspector.selector.setCurrentIndex(0)
        self.assertTrue(inspector.fields["visible"].isEnabled())
        self.assertFalse(inspector.fields["marker"].isEnabled())
        inspector.fields["visible"].setChecked(True)
        self.assertTrue(all(rect.get_visible() for rect in left.patches))
        inspector.discard()
        self.assertFalse(any(rect.get_visible() for rect in left.patches))
        inspector.fields["visible"].setChecked(True)
        self.assertTrue(inspector.apply())
        self.assertTrue(all(rect.get_visible() for rect in left.patches))

        def change_columns(dialog):
            dialog.show()
            self.app.processEvents()
            x = dialog.controls["X"][1]
            x.setCurrentIndex(x.findData("Repeated X"))
            dialog.run_button.click()
            self.assertIsNone(dialog.result)
            self.assertEqual(dialog.error_field, "Y columns")
            self.assertIs(dialog.focusWidget(), dialog.controls["Y columns"][1])
            self.assertIn("ripete X", dialog.banner.text())
            x.setCurrentIndex(x.findData("X"))
            dialog.run_button.click()
            self.assertIsNotNone(dialog.result, dialog.banner.text())
            return AnalysisDialog.DialogCode.Accepted

        with patch.object(AnalysisDialog, "exec", change_columns):
            self.window.change_parameters()
            self.wait()
        updated, = self.window.project.runs
        self.assertEqual(updated.options[BAR_WIDTH], 1.2)
        self.assertEqual(updated.options["Series style"], run.options["Series style"])

        path = self.folder / "mixed.alab"
        self.window.project.save(path)
        set_language("en")
        self.window.open_path(path)
        self.window.open_sheet(("graph", 0))
        self.wait()
        restored, = self.window.project.runs
        self.assertEqual(restored.options, updated.options)
        self.assertEqual(artists(restored)["xy:1:Trend"].get_drawstyle(), "steps-post")
        svg = self.folder / "mixed.svg"
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(svg), "SVG (*.svg)")):
            self.window.export()
        text = svg.read_text(encoding="utf-8")
        self.assertIn('id="xybar:Right:0"', text)
        self.assertNotIn("<image", text)

    def test_xy_drawing_order_is_saved_and_undoable_without_reordering_the_legend(self):
        from json import loads
        from unittest.mock import patch
        from analisi.data import XY_SERIES_ORDER_VERSION
        from analisi.presentation import graph_series
        from analisi.series_layers import XY_SERIES_ORDER
        from trama_qt.series_order import SeriesOrderDialog

        window = self.window
        path = self.folder / "layers.csv"
        pd.DataFrame({"X": [1, 2, 3], "A": [2, 4, 6], "B": [2, 4, 6], "C": [2, 4, 6]}).to_csv(path, index=False)
        window.open_path(path)
        run = self.run_method("XY series", {"X": "X", "Y columns": ["A", "B", "C"]})
        options = dict(run.options)
        axes = run.result.figure.axes[0]
        a, b, c = graph_series(axes)

        def reorder(dialog):
            dialog.list.setCurrentRow(0)
            dialog.front.click()
            dialog.front.click()
            dialog.accept()
            return dialog.DialogCode.Accepted

        with patch.object(SeriesOrderDialog, "exec", reorder):
            window.actions["series_drawing_order"].trigger()
        self.assertEqual(run.style[XY_SERIES_ORDER], [b.key, c.key, a.key])
        self.assertLess(b.artist.get_zorder(), c.artist.get_zorder())
        self.assertLess(c.artist.get_zorder(), a.artist.get_zorder())
        self.assertEqual([text.get_text() for text in axes.get_legend().get_texts()], ["A", "B", "C"])
        self.assertEqual(run.options, options)
        window.actions["undo"].trigger()
        self.assertEqual([item.artist.get_zorder() for item in (a, b, c)], [2, 2, 2])
        window.actions["redo"].trigger()
        self.assertGreater(a.artist.get_zorder(), c.artist.get_zorder())
        saved = self.folder / "drawing-order.alab"
        window.project.save(saved)
        self.assertEqual(loads(saved.read_text())["version"], XY_SERIES_ORDER_VERSION)
        self.reopen(saved)
        window.open_sheet(("graph", 0))
        self.wait()
        restored, = window.project.runs
        self.assertEqual(restored.style[XY_SERIES_ORDER], [b.key, c.key, a.key])
        a, b, c = graph_series(restored.result.figure.axes[0])
        self.assertGreater(a.artist.get_zorder(), c.artist.get_zorder())

    def test_direct_legend_editor_follows_entry_identity_and_keeps_style_history(self):
        from PySide6.QtCore import QPoint
        from PySide6.QtTest import QTest
        from unittest.mock import patch
        from analisi.graph_legend import LEGEND_OPTIONS_KEY, collect_legend_entries
        from trama_qt.legend import LegendEditor

        window = self.window
        path = self.folder / "legends.csv"
        pd.DataFrame({"X": [1, 2, 4], "First": [2, 4, 6], "Second": [8, 6, 4]}).to_csv(path, index=False)
        window.open_path(path)
        self.assertFalse(window.actions["format_legend"].isEnabled())
        run = self.run_method("XY series", {"X": "X", "Y columns": ["First", "Second"]})
        figure = run.result.figure
        original_options = dict(run.options)
        first, second = collect_legend_entries(figure)
        def texts():
            return [label.get_text() for label in figure.axes[0].get_legend().get_texts()]

        self.assertEqual(texts(), ["First", "Second"])
        window.actions["reverse_legend"].trigger()
        self.assertEqual(texts(), ["Second", "First"])
        self.app.processEvents()
        canvas = window.plot_tools.canvas
        canvas.draw()
        label = figure.axes[0].get_legend().get_texts()[0]
        box = label.get_window_extent(canvas.renderer)
        ratio = canvas.device_pixel_ratio
        point = QPoint(round((box.x0 + box.x1) / (2 * ratio)),
                       round(canvas.height() - (box.y0 + box.y1) / (2 * ratio)))
        opened = []

        def edit(dialog):
            dialog.show()
            self.app.processEvents()
            self.assertIs(dialog.focusWidget(), dialog.labels[second.key])
            self.assertEqual(dialog.labels[first.key].text(), "")
            dialog.labels[second.key].setText("Second $ renamed")
            dialog.accept()
            self.assertIsNotNone(dialog.result, dialog.problem.text())
            opened.append(True)
            return LegendEditor.DialogCode.Accepted

        with patch.object(LegendEditor, "exec", edit):
            QTest.mouseDClick(canvas, Qt.MouseButton.LeftButton, pos=point)
            self.app.processEvents()
        self.assertEqual(opened, [True])
        self.assertEqual(texts(), ["Second $ renamed", "First"])
        self.assertEqual(run.style[LEGEND_OPTIONS_KEY], {"reverse": True, "labels": {second.key: "Second $ renamed"}})
        self.assertEqual(run.options, original_options)
        window.actions["undo"].trigger()
        self.assertEqual(texts(), ["Second", "First"])
        window.actions["undo"].trigger()
        self.assertEqual(texts(), ["First", "Second"])
        window.actions["redo"].trigger()
        window.actions["redo"].trigger()
        self.assertEqual(texts(), ["Second $ renamed", "First"])

    def test_double_click_formats_visible_axes_and_keeps_navigation_modes(self):
        from PySide6.QtCore import QPoint
        from PySide6.QtTest import QTest
        from analisi.axis_breaks import AXIS_BREAKS, segment_axes

        window = self.window
        path = self.folder / "axis.csv"
        pd.DataFrame({"X": [1, 2, 4, 8], "Left": [2, 3, 5, 6], "Right": [100, 200, 400, 800]}).to_csv(
            path, index=False)
        window.open_path(path)
        graph = self.run_method("XY series", {"X": "X", "Y columns": ["Left", "Right"]})
        self.format_with(graph, lambda dialog: dialog.xy_side.update(Right="Right"))
        window.show_sheet(*window.selected)
        self.app.processEvents()
        calls = []
        window.format_graph = lambda *, axis: calls.append(axis)
        canvas = window.plot_tools.canvas
        canvas.draw()
        primary, right = canvas.figure.axes

        def click(box, *, single=False):
            ratio = canvas.device_pixel_ratio
            x = (box.x0 + box.x1) / 2 / ratio
            y = canvas.height() - (box.y0 + box.y1) / 2 / ratio
            handler = QTest.mouseClick if single else QTest.mouseDClick
            handler(canvas, Qt.MouseButton.LeftButton, pos=QPoint(round(x), round(y)))
            self.app.processEvents()

        x_title = primary.xaxis.label.get_window_extent(canvas.renderer)
        click(x_title, single=True)
        click(primary.bbox)
        self.assertEqual(calls, [])
        click(x_title)
        click(primary.yaxis.label.get_window_extent(canvas.renderer))
        click(right.yaxis.label.get_window_extent(canvas.renderer))
        self.assertEqual(calls, ["x", "y", "right"])
        window.plot_tools.pan()
        click(x_title)
        window.plot_tools.pan()
        self.assertEqual(len(calls), 3)

        graph = self.run_method("XY series", {"X": "X", "Y columns": ["Left"]})
        record = {"axis": "x", "gap": .04, "segments": [{"low": 0, "high": 4, "share": 50},
                                                         {"low": 5, "high": 9, "share": 50}]}
        self.format_with(graph, lambda dialog: setattr(dialog, "axis_breaks", record))
        window.show_sheet(*window.selected)
        self.app.processEvents()
        canvas = window.plot_tools.canvas
        canvas.draw()
        _, second = segment_axes(canvas.figure)
        self.assertFalse(window.actions["format_axis_right"].isEnabled())
        click(second.spines["bottom"].get_window_extent(canvas.renderer))
        self.assertEqual(calls, ["x", "y", "right", "x"])
        self.assertEqual(graph.style[AXIS_BREAKS]["axis"], "x")

    def test_axis_breaks_on_xy_graph(self):
        from analisi.axis_breaks import AXIS_BREAKS, segment_axes
        from trama_qt.axis_breaks import AxisBreaksDialog
        window = self.window
        self.open_example()
        graph = self.run_method("XY series", {"X": "Control", "Y columns": ["Treated"]})
        axes = graph.result.figure.axes[0]
        dialog = AxisBreaksDialog(window, axes, {})
        self.assertFalse(dialog.gap.isEnabled())
        dialog.axis.set("y")
        dialog.count.set("2")
        for (row, name), text in {(0, "low"): "5,5", (0, "high"): "6", (0, "share"): "50",
                                  (1, "low"): "6,2", (1, "high"): "6,8", (1, "share"): "40"}.items():
            dialog.cells[(row, name)].setText(text)
        dialog.accept()
        self.assertIsNone(dialog.result)  # Shares add up to 90.
        self.assertTrue(dialog.problem.text())
        dialog.cells[(1, "share")].setText("50")
        dialog.cells[(0, "major_step")].setText("0,2")
        dialog.cells[(0, "major_origin")].setText("5,6")
        minor = dialog.cells[(0, "minor_ticks")]
        minor.setText("1,5")
        dialog.show()
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertIs(dialog.focusWidget(), minor)
        minor.setText("1")
        dialog.accept()
        record = dialog.result
        self.assertEqual(record["axis"], "y")

        record["segments"][0]["tick_labels"] = [[5.6, "Blank"]]
        reopened_editor = AxisBreaksDialog(window, axes, record)
        self.assertEqual(reopened_editor.read_record(), record)
        reopened_editor.reject()

        def change(format_dialog):
            self.assertIsNotNone(format_dialog.breaks_summary)
            format_dialog.axis_breaks = record
            format_dialog._break_states()
            self.assertFalse(format_dialog.axis_fields["y"]["min"].isEnabled())

        style = self.format_with(graph, change)
        self.assertEqual(style[AXIS_BREAKS]["segments"][1]["low"], 6.2)
        saved = self.folder / "breaks.alab"
        window.project.save(saved)
        self.reopen(saved)
        index = next(i for i, r in enumerate(window.project.runs) if r.method == "XY series")
        window.open_sheet(("graph", index))
        self.wait()
        restored = window.project.runs[index]
        self.assertEqual(restored.style[AXIS_BREAKS], record)
        first, _ = segment_axes(restored.result.figure)
        self.assertEqual(first.get_yticks().round(4).tolist(), [5.6, 5.8, 6.0])
        self.assertEqual(first.yaxis.get_minorticklocs().round(4).tolist(), [5.5, 5.7, 5.9])

    def test_legend_formatting(self):
        from analisi.graph_legend import LEGEND_OPTIONS_KEY
        from trama_qt.legend import LegendEditor
        window = self.window
        self.open_example()
        graph = self.run_method("XY series", {"X": "Control", "Y columns": ["Treated"]})
        figure = graph.result.figure
        editor = LegendEditor(window, figure, {})
        self.assertFalse(editor.non_native)
        editor.title.setText("Gruppi")
        editor.columns.setText("abc")
        editor.accept()
        self.assertIsNone(editor.result)
        self.assertTrue(editor.problem.text())
        editor.columns.setText("1")
        editor.frame.set("hidden")
        editor.accept()
        options = editor.result
        self.assertEqual(options["title"], "Gruppi")
        self.assertIs(options["frame"], False)

        def change(dialog):
            dialog.legend_options = options

        style = self.format_with(graph, change)
        self.assertEqual(style[LEGEND_OPTIONS_KEY]["title"], "Gruppi")
        legend = graph.result.figure.axes[0].get_legend() or graph.result.figure.legends[0]
        self.assertEqual(legend.get_title().get_text(), "Gruppi")

    def test_export_with_options(self):
        from unittest import mock
        from PIL import Image
        from trama_qt import export_options
        from trama_qt.export_options import ExportOptionsDialog
        self.addCleanup(lambda: (export_options.SESSION.clear(),
                                 export_options.SESSION.update(preset="Screen", **export_options.fe.PRESETS["Screen"])))
        window = self.window
        self.open_example()
        graph = self.run_method("Column graph", {"Variables": ["Control", "Treated"]})
        window.open_sheet(("graph", window.project.runs.index(graph)))
        self.wait()
        self.assertTrue(window.actions["export_options"].isEnabled())
        seen = {}

        def png(dialog):
            dialog.format.setCurrentText("PNG")
            dialog.width.setText("abc")
            dialog.accept()
            seen["problem"] = dialog.summary.text()
            dialog.width.setText("85")
            dialog.dpi.setText("200")
            seen["preset"] = dialog.preset.currentData()
            seen["summary"] = dialog.summary.text()
            dialog.accept()
            return ExportOptionsDialog.DialogCode.Accepted

        target = self.folder / "graph"
        with mock.patch.object(ExportOptionsDialog, "exec", png), \
                mock.patch("trama_qt.window.QFileDialog.getSaveFileName", return_value=(str(target), "")):
            window.export_with_options()
        self.assertTrue(seen["problem"])
        self.assertEqual(seen["preset"], "Custom")
        self.assertIn("669", seen["summary"])
        with Image.open(self.folder / "graph.png") as image:
            self.assertEqual(image.size[0], 669)
        self.assertEqual(export_options.SESSION["width_mm"], 85)

        # The next dialog starts from the session's choices; SVG text as paths.
        def svg(dialog):
            seen["width"] = dialog.width.text()
            dialog.format.setCurrentText("SVG")
            dialog.svg_text.setCurrentIndex(1)
            dialog.accept()
            return ExportOptionsDialog.DialogCode.Accepted

        with mock.patch.object(ExportOptionsDialog, "exec", svg), \
                mock.patch("trama_qt.window.QFileDialog.getSaveFileName",
                           return_value=(str(self.folder / "graph.svg"), "")):
            window.export_with_options()
        self.assertEqual(seen["width"], "85")
        text = (self.folder / "graph.svg").read_text(encoding="utf-8")
        self.assertIn("<path", text)
        self.assertNotIn("<text", text)
        self.assertEqual(export_options.SESSION["svg_text"], "paths")  # The next dialog starts from Paths.
        dialog = ExportOptionsDialog(window, (4, 3))
        self.assertEqual(dialog.svg_text.currentData(), "paths")
        dialog.deleteLater()

        # A layout: vector PDF at a chosen width.
        window.show_sheet("data", "groups")
        self.run_method("Box / violin plot", {"Variables": ["Control", "Treated"]})
        from analisi.layout_geometry import AUTO_PAPER, WHITE
        from analisi.presentation import Layout
        key = window.project.put_layout(Layout("Figura", 2, [run.reference for run in window.project.runs],
                                               AUTO_PAPER, WHITE))
        window.open_sheet(("layout", key))
        self.wait()

        def pdf(dialog):
            seen["layout_note"] = dialog.note.text()
            dialog.format.setCurrentText("PDF")
            dialog.width.setText("180")
            dialog.accept()
            return ExportOptionsDialog.DialogCode.Accepted

        with mock.patch.object(ExportOptionsDialog, "exec", pdf), \
                mock.patch("trama_qt.window.QFileDialog.getSaveFileName",
                           return_value=(str(self.folder / "layout.pdf"), "")):
            window.export_with_options()
        import pypdfium2 as pdfium
        page = pdfium.PdfDocument(str(self.folder / "layout.pdf"))[0]
        self.assertAlmostEqual(page.get_width() / 72 * 25.4, 180, delta=0.5)

    def test_imported_pca_opens_its_actual_source_from_the_graph_page(self):
        from PySide6.QtWidgets import QLabel, QToolButton
        from analisi.kmeans_reports import ASSIGNMENTS_TABLE
        from analisi.legacy_pca_smoke import write_project
        from analisi.pca_supplementary import METHOD
        from trama_qt.result_tabs import result_labels
        from trama_qt.strings import qt

        window = self.window
        for reordered in (False, True):
            with self.subTest(reordered=reordered):
                path = self.folder / f"pca-{reordered}.prismt"
                write_project(path, clustered=True, reorder_rows=reordered)
                window.open_path(path)
                self.wait()
                index, = [i for i, run in enumerate(window.project.runs) if run.method == METHOD]
                run = window.project.runs[index]
                window.open_sheet(("graph", index))
                self.wait()

                key = "family_data" if reordered else "source_analysis"
                button, = [widget for widget in window.page.findChildren(QToolButton)
                           if widget.defaultAction() is window.actions[key]]
                notices = [label.text() for label in window.page.findChildren(QLabel)]
                self.assertEqual(qt("qt.pca_imported_input_copy") in notices, reordered)
                button.click()
                if reordered:
                    self.assertIsNone(run.source)
                    self.assertEqual(window.selected, ("data", run.title))
                else:
                    parent_index, = [i for i, parent in enumerate(window.project.runs)
                                     if parent.uid == run.source.analysis_id]
                    self.assertEqual(window.selected, ("result", parent_index))
                    tabs = window.result_tabs
                    parent = window.project.runs[parent_index]
                    self.assertEqual(tabs.tabText(tabs.currentIndex()), result_labels(parent.method, ASSIGNMENTS_TABLE)[0])

    def test_kmeans_selection_creates_one_linked_assignment_plot_on_confirmation(self):
        from analisi.analysis_chain import ResultSource
        from analisi import kmeans_options as km, kmeans_reports as reports
        from trama_qt.analysis_dialog import AnalysisDialog
        from unittest.mock import patch

        window = self.window
        path = self.folder / "auto-assignments.csv"
        pd.DataFrame({"X": [1., 2., 4., 7., 8., 20.], "Y": [2., 3., 1., 2., 3., 5.]}).to_csv(path, index=False)
        window.open_path(path)
        self.wait()
        title = window.selected[1]
        frame = window.project.tables[title].frame(mask_excluded=True)
        setup = {"Variables": ["X", "Y"], "Maximum k": 3, "Seed": 7, "Criterion": "Silhouette"}
        dialog = AnalysisDialog(window, frame, current=(km.SELECTION, setup), only=km.SELECTION)
        self.addCleanup(dialog.deleteLater)
        dialog.add_kmeans_assignment_plot.setChecked(True)
        dialog.accept()
        self.assertIsNotNone(dialog.result)
        method, options = dialog.result

        window.calculate_candidate(window.project.candidate(title, method, options), frame, None)
        self.wait()
        source, view = window.project.runs
        self.assertEqual(view.source, ResultSource(source.uid, reports.ASSIGNMENTS_TABLE))
        self.assertNotIn(reports.ADD_PARTITION_GRAPH, source.options)
        self.assertTrue(source.options[reports.ASSIGNMENTS])
        self.assertEqual(view.options, source.result.table_contexts[reports.ASSIGNMENTS_TABLE].default_options())
        view_uid = view.uid
        window.calculate_candidate(window.project.candidate(title, method, options, index=0), frame, 0)
        self.wait()
        self.assertEqual([run.uid for run in window.project.runs], [source.uid, view_uid])

        project_path = self.folder / "auto-assignments.alab"
        window.project.path = project_path
        self.assertTrue(window.save())
        self.reopen(project_path)
        window.open_sheet(("result", 0))
        self.wait()
        with patch("analisi.workbench.kmeans_scan", side_effect=AssertionError("Unexpected second fit")):
            window.open_sheet(("graph", 1))
            self.wait()
        opened = window.project.runs[1]
        self.assertEqual(opened.uid, view_uid)
        self.assertEqual(opened.source, view.source)
        self.assertEqual(len(opened.result.tables["Plot values"]), len(frame))

    def test_kmeans_assignment_plot_selects_source_rows_without_guessing_overlaps(self):
        from io import BytesIO
        from PySide6.QtCore import QPoint
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QLabel
        from analisi import kmeans_options as km, kmeans_reports as reports
        from analisi.row_filter import FilterCondition, MODE_ALL, NUM_GE, RowFilter
        from analisi.worksheet_column_identity import current_ids
        from trama_qt.strings import qt

        window = self.window
        path = self.folder / "observations.csv"
        path.write_text("ID,X,Y,Time\nmissing,,0,0\nfirst,1,2,1\nsecond,1,2,16\n"
                        "third,4,8,2\nfourth,5,9,10\nfifth,6,9,16\n", encoding="utf-8")
        window.open_path(path)
        self.wait()
        title = window.selected[1]
        frame = window.project.tables[title].frame(mask_excluded=True)
        options = {"Variables": ["X", "Y", "Time"], "Maximum k": 2, "Seed": 7,
                   "Criterion": "Silhouette", reports.ADD_PARTITION_GRAPH: True, reports.ASSIGNMENTS: True}
        window.calculate_candidate(window.project.candidate(title, km.SELECTION, options), frame, None)
        self.wait()

        def click_graph(x, y, *, double=False):
            canvas = window.project.runs[1].result.figure.canvas
            canvas.draw()
            px, py = canvas.figure.axes[0].transData.transform((x, y))
            ratio = canvas.device_pixel_ratio
            coords = QPoint(round(px / ratio), canvas.height() - round(py / ratio))
            click = QTest.mouseDClick if double else QTest.mouseClick
            click(canvas, Qt.MouseButton.LeftButton, pos=coords)
            self.app.processEvents()

        window.open_sheet(("graph", 1))
        self.wait()
        action = window.page.assignment_row_action
        self.assertFalse(action.isEnabled())
        click_graph(1, 2, double=True)
        self.assertEqual(window.selected, ("graph", 1))
        choices = window.page.assignment_row_choices
        self.assertFalse(choices.isHidden())
        self.assertEqual(choices.count(), 2)
        self.assertFalse(any(label.isVisible() and label.text() == choices.placeholderText()
                             for label in window.page.findChildren(QLabel)))
        self.assertFalse(action.isEnabled())
        choices.setCurrentIndex(1)
        self.assertTrue(action.isEnabled())
        self.assertTrue(any(line.get_gid() == "cluster-source-selection" and line.get_visible()
                            for line in window.project.runs[1].result.figure.axes[0].lines))
        svg = BytesIO()
        window.project.runs[1].result.figure.savefig(svg, format="svg")
        self.assertNotIn(b"cluster-source-selection", svg.getvalue())
        action.trigger()
        self.assertEqual(window.selected, ("data", title))
        self.assertEqual(window.sheet.currentIndex().row(), 2)

        window.move_rows(2, 3, 0)
        self.wait()
        window.open_sheet(("graph", 1))
        self.wait()
        click_graph(1, 2)
        choices = window.page.assignment_row_choices
        choices.setCurrentIndex(0)
        window.page.assignment_row_action.trigger()
        self.assertEqual(window.selected, ("data", title))
        row = window.sheet.currentIndex().row()
        self.assertEqual(window.project.tables[title].raw.iloc[row]["ID"], "second")
        self.assertEqual(window.message.text(), qt("qt.kmeans_source_row_opened", row=1, sheet=title))

        source = window.project.tables[title]
        column_id = current_ids(source.raw, source.formulas)["X"]
        window.row_filter.apply_filter(RowFilter(MODE_ALL, (FilterCondition(column_id, "X", NUM_GE, (2.,)),)))
        window.open_sheet(("graph", 1))
        self.wait()
        click_graph(1, 2)
        window.page.assignment_row_choices.setCurrentIndex(0)
        window.page.assignment_row_action.trigger()
        self.assertEqual(window.selected, ("graph", 1))
        self.assertEqual(window.message.text(), qt("qt.kmeans_source_row_filtered"))

        project_path = self.folder / "observations.alab"
        window.project.path = project_path
        self.assertTrue(window.save())
        self.reopen(project_path)
        window.open_sheet(("graph", 1))
        self.wait()
        click_graph(4, 8, double=True)
        self.assertEqual(window.selected, ("data", title))
        row = window.sheet.currentIndex().row()
        self.assertEqual(window.project.tables[title].raw.iloc[row]["ID"], "third")

    def test_hierarchy_scatter_contours_open_and_keep_the_existing_cut(self):
        from unittest.mock import patch
        from PySide6.QtCore import QTimer
        from PySide6.QtTest import QTest
        from analisi.hierarchical_workbench import CLUSTERED_DATA_PLOT, HIERARCHY_GRAPH, LINKED_GRAPHS
        from analisi.i18n import ui
        from trama_qt.analysis_dialog import AnalysisDialog

        window = self.window
        path = self.folder / "clouds.csv"
        path.write_text("X,Y\n1,2\n1,4\n3,2\n3,4\n20,21\n20,23\n22,21\n22,23\n", encoding="utf-8")
        window.open_path(path)
        self.wait()
        title = window.selected[1]
        options = {"Variables": ["X", "Y"], "Clusters": 2, LINKED_GRAPHS: [CLUSTERED_DATA_PLOT]}
        parent = window.project.candidate(title, "Hierarchical clustering", options)
        window.calculate_candidate(parent, window.project.input_frame(parent), None)
        self.wait()
        parent = window.project.runs[0]
        graph_index, = (i for i, run in enumerate(window.project.runs) if run.method == HIERARCHY_GRAPH)
        window.open_sheet(("graph", graph_index))
        self.wait()
        before = window.project.runs[graph_index]
        self.assertNotIn("Ellipse", before.options)
        ask = type(window)._ask.__get__(window)
        window._ask = lambda *args, error=None, **kw: self.fail(str(error)) if error else ask(*args, **kw)
        command = window.actions["format_confidence_overlays"]
        self.assertTrue(command.isEnabled())
        errors = []

        def edit():
            dialog = self.app.activeModalWidget()
            try:
                self.assertIsInstance(dialog, AnalysisDialog)
                self.assertEqual(dialog.tabs.tabText(dialog.tabs.currentIndex()), ui("Ellipse"))
                selector = dialog.controls["Ellipse"][1]
                selector.setCurrentIndex(selector.findData("Data ellipse"))
                level = dialog.controls["Level (%)"][1]
                dialog.activateWindow()
                self.app.processEvents()
                dialog.focus_field("Level (%)")
                QTest.keyClick(level, Qt.Key.Key_Tab)
                self.assertIsNot(dialog.focusWidget(), level)
                level.setText("100")
                dialog.accept()
                self.assertIsNone(dialog.result)
                self.assertEqual(dialog.error_field, "Level (%)")
                level.setText("90,5")
                QTest.keyClick(level, Qt.Key.Key_Return)
                self.assertEqual(dialog.result[1]["Level (%)"], 90.5)
            except Exception as error:
                errors.append(error)
                if isinstance(dialog, AnalysisDialog):
                    dialog.reject()

        with patch("analisi.hierarchical_workbench.hierarchical", side_effect=AssertionError("unexpected fit")):
            QTimer.singleShot(0, edit)
            command.trigger()
            if errors:
                raise errors[0]
            self.wait()
        updated = window.project.runs[graph_index]
        self.assertIs(window.project.runs[0], parent)
        self.assertEqual(updated.source, before.source)
        self.assertEqual(updated.result.tables["Confidence overlays"]["N"].tolist(), [4, 4])
        saved = self.folder / "hierarchy-contours.alab"
        window.project.path = saved
        self.assertTrue(window.save())
        self.reopen(saved)
        window.open_sheet(("graph", graph_index))
        self.wait()
        self.assertTrue(command.isEnabled())
        reopened = window.project.runs[graph_index]
        self.assertEqual(reopened.options["Level (%)"], 90.5)
        pd.testing.assert_frame_equal(reopened.result.tables["Confidence overlays"],
                                      updated.result.tables["Confidence overlays"])

    def test_hierarchy_clustered_plot_selects_source_rows_and_columns(self):
        from PySide6.QtCore import QPoint
        from PySide6.QtTest import QTest
        from analisi.hierarchical_workbench import (
            CLUSTERED_DATA_PLOT, HIERARCHY_GRAPH, LINKED_GRAPHS, SCALE_AVAILABLE,
        )

        window = self.window
        path = self.folder / "hierarchy.csv"
        path.write_text("ID,A,B,C,D\nmissing,,0,0,0\nfirst,1,2,1,2\nsecond,1,2,4,5\n"
                        "third,4,8,2,6\nfourth,6,9,44,26\n", encoding="utf-8")
        window.open_path(path)
        self.wait()
        title = window.selected[1]
        options = {"Variables": ["A", "B", "C", "D"], "Direction": "Rows and columns",
                   "Clusters": 2, "Column clusters": 2, SCALE_AVAILABLE: True,
                   "Scale columns": "None", LINKED_GRAPHS: [CLUSTERED_DATA_PLOT]}
        frame = window.project.tables[title].frame(mask_excluded=True)
        window.calculate_candidate(window.project.candidate(title, "Hierarchical clustering", options), frame, None)
        self.wait()
        parent = window.project.runs[0]
        graph_index, = (i for i, run in enumerate(window.project.runs) if run.method == HIERARCHY_GRAPH)

        def click_graph(index, axis, x, y, *, double=False):
            window.open_sheet(("graph", index))
            self.wait()
            canvas = window.project.runs[index].result.figure.canvas
            canvas.draw()
            px, py = canvas.figure.axes[axis].transData.transform((x, y))
            ratio = canvas.device_pixel_ratio
            coordinates = QPoint(round(px / ratio), canvas.height() - round(py / ratio))
            click = QTest.mouseDClick if double else QTest.mouseClick
            click(canvas, Qt.MouseButton.LeftButton, pos=coordinates)
            self.app.processEvents()

        click_graph(graph_index, 0, 1, 2, double=True)
        self.assertEqual(window.selected, ("graph", graph_index))
        choices = window.page.assignment_row_choices
        self.assertEqual(choices.count(), 2)
        self.assertFalse(window.page.assignment_row_action.isEnabled())
        choices.setCurrentIndex(1)
        window.page.assignment_row_action.trigger()
        self.assertEqual(window.selected, ("data", title))
        self.assertEqual(window.sheet.currentIndex().row(), 2)  # the incomplete first row was not fitted

        click_graph(graph_index, 1, 0, 1, double=True)
        self.assertEqual(window.selected, ("data", title))
        column = window.sheet.currentIndex().column()
        self.assertEqual(window.project.tables[title].raw.columns[column], "C")
        self.assertEqual({index.row() for index in window.sheet.selectionModel().selectedIndexes()}, set(range(5)))

        window.move_rows(2, 3, 0)
        self.wait()
        click_graph(graph_index, 0, 1, 2)
        window.page.assignment_row_choices.setCurrentIndex(0)
        window.page.assignment_row_action.trigger()
        self.assertEqual(window.selected, ("data", title))
        self.assertEqual(window.sheet.currentIndex().row(), 0)
        self.assertEqual(window.project.tables[title].raw.iloc[0]["ID"], "second")

        parent_index = next(i for i, run in enumerate(window.project.runs) if run.uid == parent.uid)
        primary_options = {**options, "Graph output": CLUSTERED_DATA_PLOT, LINKED_GRAPHS: []}
        frame = window.project.tables[title].frame(mask_excluded=True)
        window.calculate_candidate(window.project.candidate(title, "Hierarchical clustering", primary_options,
                                                             index=parent_index), frame, parent_index)
        self.wait()
        click_graph(parent_index, 0, 4, 8, double=True)
        self.assertEqual(window.selected, ("data", title))
        self.assertEqual(window.project.tables[title].raw.iloc[window.sheet.currentIndex().row()]["ID"], "third")

        window._apply_edit(title, lambda: window.project.insert_column(title, column, "Inserted"))
        self.wait()
        project_path = self.folder / "hierarchy.alab"
        window.project.path = project_path
        self.assertTrue(window.save())
        self.reopen(project_path)
        click_graph(parent_index, 1, 4, 0, double=True)
        self.assertEqual(window.selected, ("data", title))
        column = window.sheet.currentIndex().column()
        self.assertEqual(window.project.tables[title].raw.columns[column], "C")
        self.assertEqual(window.project.tables[title].raw.columns[column - 1], "Inserted")

    def test_dendrogram_navigates_leaves_in_the_displayed_order(self):
        from PySide6.QtCore import QPoint
        from PySide6.QtTest import QTest
        from analisi.analysis_chain import ResultSource
        from analisi.hierarchical_workbench import HIERARCHY_GRAPH, SCALE_AVAILABLE
        from analisi.leaf_order import FIELD, OPTIMAL

        window = self.window
        axis_formats = []
        window.format_graph = lambda **kwargs: axis_formats.append(kwargs)
        path = self.folder / "leaves.csv"
        path.write_text("ID,A,B,C,D\nmissing,,0,0,0\npair,1,2,1,2\npair,8,2,4,5\n"
                        "third,4,8,2,6\nfourth,6,9,44,26\nfifth,2,4,0,8\n", encoding="utf-8")
        window.open_path(path)
        self.wait()
        title = window.selected[1]
        options = {"Variables": ["A", "B", "C", "D"], "Direction": "Rows and columns", FIELD: OPTIMAL,
                   "Row cut": "No cut", "Column cut": "No cut", SCALE_AVAILABLE: True,
                   "Scale columns": "None", "Graph output": "Dendrogram", "Observation labels": "ID"}
        frame = window.project.tables[title].frame(mask_excluded=True)
        window.calculate_candidate(window.project.candidate(title, "Hierarchical clustering", options), frame, None)
        self.wait()
        run = window.project.runs[0]
        row_order = run.result.tables["Row leaf order"]
        row_leaf = next(i for i, index in enumerate(row_order["Input index"]) if int(index) != i + 1)

        def open_graph(index):
            window.open_sheet(("graph", index))
            self.wait()
            canvas = window.project.runs[index].result.figure.canvas
            canvas.draw()
            return canvas

        def double_click(canvas, pixels):
            x, y = pixels
            ratio = canvas.device_pixel_ratio
            QTest.mouseDClick(canvas, Qt.MouseButton.LeftButton,
                              pos=QPoint(round(x / ratio), canvas.height() - round(y / ratio)))
            self.app.processEvents()

        canvas = open_graph(0)
        row_axis = canvas.figure.axes[0]
        distance_caption = row_axis.yaxis.label.get_window_extent(canvas.get_renderer())
        double_click(canvas, distance_caption.get_points().mean(axis=0))
        self.assertEqual(window.selected, ("graph", 0))
        self.assertEqual(axis_formats, [{"axis": "y"}])
        axis_formats.clear()
        x, y = row_axis.transData.transform((row_leaf + .5, 0))
        double_click(canvas, (x, y + 2))
        self.assertEqual(window.selected, ("data", title))
        self.assertEqual(window.sheet.currentIndex().row(), int(row_order.iloc[row_leaf]["Input index"]))
        self.assertEqual(window.project.tables[title].raw.iloc[window.sheet.currentIndex().row()]["ID"],
                         row_order.iloc[row_leaf]["Label"])

        graph_options = {"Graph output": "Dendrogram", "Dendrogram orientation": "Horizontal",
                         "Label type": "Numbers", "Label angle": 20.0}
        child = window.project.candidate(title, HIERARCHY_GRAPH, graph_options,
                                         source=ResultSource(run.uid, "Row Merges"))
        window.calculate_candidate(child, window.project.input_frame(child), None)
        self.wait()
        canvas = open_graph(1)
        columns = canvas.figure.axes[1]
        label = columns.get_yticklabels()[0]
        bounds = label.get_window_extent(canvas.get_renderer())
        self.assertFalse(columns.bbox.contains(*bounds.get_points().mean(axis=0)))
        column_name = run.result.tables["Column leaf order"].iloc[0]["Label"]
        double_click(canvas, bounds.get_points().mean(axis=0))
        self.assertEqual(window.selected, ("data", title))
        column = window.sheet.currentIndex().column()
        self.assertEqual(window.project.tables[title].raw.columns[column], column_name)

        project_path = self.folder / "leaves.alab"
        window.project.path = project_path
        self.assertTrue(window.save())
        self.reopen(project_path)
        canvas = open_graph(1)
        labels = canvas.figure.axes[1].get_yticklabels()
        double_click(canvas, labels[0].get_window_extent(canvas.get_renderer()).get_points().mean(axis=0))
        self.assertEqual(window.selected, ("data", title))
        self.assertEqual(window.project.tables[title].raw.columns[window.sheet.currentIndex().column()], column_name)
        self.assertEqual(axis_formats, [])

    def test_clustered_heat_map_opens_the_original_cell_after_reopening(self):
        from PySide6.QtCore import QPoint
        from PySide6.QtTest import QTest
        from analisi.hierarchical_workbench import LINKED_GRAPHS, SCALE_AVAILABLE
        from analisi.leaf_order import FIELD, OPTIMAL
        from analisi.row_filter import FilterCondition, MODE_ALL, NUM_GE, RowFilter
        from analisi.worksheet_column_identity import current_ids
        from trama_qt.strings import qt

        window = self.window
        path = self.folder / "heat.csv"
        path.write_text("ID,A,B,C,D\nmissing,,0,0,0\npair,1,2,1,2\npair,8,2,4,5\n"
                        "third,4,8,2,6\nfourth,6,9,44,26\nfifth,2,4,0,8\n", encoding="utf-8")
        window.open_path(path)
        self.wait()
        title = window.selected[1]
        options = {"Variables": ["A", "B", "C", "D"], "Direction": "Rows and columns", FIELD: OPTIMAL,
                   "Row cut": "No cut", "Column cut": "No cut", SCALE_AVAILABLE: True,
                   "Scale columns": "Center", "Observation labels": "ID", LINKED_GRAPHS: ["Heat map"]}
        frame = window.project.tables[title].frame(mask_excluded=True)
        window.calculate_candidate(window.project.candidate(title, "Hierarchical clustering", options), frame, None)
        self.wait()
        result = window.project.runs[0].result
        rows = result.tables["Row leaf order"]
        row_leaf = next(i for i, index in enumerate(rows["Input index"]) if int(index) != i + 1)
        # Input index is relative to the complete block and the first worksheet row was excluded.
        worksheet_row = int(rows.iloc[row_leaf]["Input index"])
        columns = result.tables["Column leaf order"]
        column_leaf = next(i for i, name in enumerate(columns["Label"]) if name != ("B", "C", "D")[i])
        column_name = columns.iloc[column_leaf]["Label"]
        worksheet_column = window.project.tables[title].raw.columns.get_loc(column_name)

        def click_heat_map(click):
            window.open_sheet(("graph", 1))
            self.wait()
            canvas = window.project.runs[1].result.figure.canvas
            canvas.draw()
            heat = canvas.figure.axes[0]
            self.assertEqual(heat.images[0].get_array().shape, (5, 3))
            xpos, ypos = heat.transData.transform((column_leaf + .5, row_leaf + .5))
            ratio = canvas.device_pixel_ratio
            click(canvas, Qt.MouseButton.LeftButton,
                  pos=QPoint(round(xpos / ratio), canvas.height() - round(ypos / ratio)))
            self.app.processEvents()

        click_heat_map(QTest.mouseClick)
        action = window.page.assignment_row_action
        self.assertTrue(action.isEnabled())
        self.assertEqual(action.text(), qt("qt.cluster_show_source_cell"))
        action.trigger()
        self.assertEqual(window.selected, ("data", title))
        self.assertEqual(window.sheet.box(), (worksheet_row, worksheet_column, worksheet_row, worksheet_column))

        project_path = self.folder / "heat.alab"
        window.project.path = project_path
        self.assertTrue(window.save())
        self.reopen(project_path)
        click_heat_map(QTest.mouseDClick)
        self.assertEqual(window.selected, ("data", title))
        self.assertEqual(window.sheet.box(), (worksheet_row, worksheet_column, worksheet_row, worksheet_column))

        dataset = window.project.tables[title]
        column_id = current_ids(dataset.raw, dataset.formulas)[column_name]
        window.row_filter.apply_filter(RowFilter(MODE_ALL, (FilterCondition(column_id, column_name, NUM_GE, (100.,)),)))
        click_heat_map(QTest.mouseDClick)
        self.assertEqual(window.selected, ("graph", 1))
        self.assertEqual(window.message.text(), qt("qt.kmeans_source_row_filtered"))

    def test_graph_command_edits_confidence_overlays_and_keeps_the_recipe(self):
        from PySide6.QtCore import QPoint, QTimer
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QToolButton
        from analisi import pca_graphs, pca_overlays
        from analisi.i18n import tr, ui
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.classic_bar import MENUS
        from trama_qt.window import MainWindow

        window = self.window

        def ask(*args, error=None, **kwargs):
            self.assertIsNone(error)
            return MainWindow._ask(window, *args, **kwargs)

        window._ask = ask
        path = self.folder / "clouds.csv"
        path.write_text("X,Y,Group\n1,2,A\n1,4,A\n3,2,A\n3,4,A\n"
                        "4,1,B\n5,3,B\n7,1,B\n7,3,B\n", encoding="utf-8")
        window.open_path(path)
        self.wait()
        title = window.selected[1]
        command = window.actions["format_confidence_overlays"]
        self.assertIn("format_confidence_overlays", dict(MENUS)["Change"])
        self.assertFalse(command.isEnabled())
        frame = window.project.tables[title].frame(mask_excluded=True)

        def result(method, options):
            window.calculate_candidate(window.project.candidate(title, method, options), frame, None)
            self.wait()
            index = len(window.project.runs) - 1
            window.open_sheet(("graph", index))
            self.wait()
            return index

        def edit_overlay(field, level_field, before, replacement, *, add=False, cancel=False):
            failures = []

            def edit():
                dialog = self.app.activeModalWidget()
                try:
                    self.assertIsInstance(dialog, AnalysisDialog)
                    field_widget = dialog.controls[field][1]
                    page = dialog.tabs.currentWidget()
                    self.assertTrue(page.isAncestorOf(field_widget))
                    self.assertEqual(dialog.tabs.tabText(dialog.tabs.currentIndex()),
                                     ui("Ellipse") if field == "Ellipse" else tr("pca.overlays.tab"))
                    self.assertTrue(page.viewport().rect().contains(field_widget.mapTo(page.viewport(), QPoint())))
                    if add:
                        field_widget.setCurrentIndex(field_widget.findData("Data ellipse"))
                    level = dialog.controls[level_field][1]
                    self.assertEqual(float(level.text().replace(",", ".")), before)
                    dialog.activateWindow()
                    self.app.processEvents()
                    dialog.focus_field(level_field)
                    QTest.keyClick(level, Qt.Key.Key_Tab)
                    self.assertTrue(dialog.isAncestorOf(dialog.focusWidget()))
                    self.assertIsNot(dialog.focusWidget(), level)
                    self.assertTrue(dialog.run_button.isDefault())
                    dialog.focus_field(level_field)
                    level.setText(str(replacement))
                    if cancel:
                        dialog.reject()
                    else:
                        QTest.keyClick(level, Qt.Key.Key_Return)
                        self.assertEqual(dialog.result[1][level_field], replacement)
                except Exception as error:
                    failures.append(error)
                    if isinstance(dialog, AnalysisDialog):
                        dialog.reject()

            self.assertTrue(command.isEnabled())
            self.assertTrue(any(button.defaultAction() is command for button in window.page.findChildren(QToolButton)))
            QTimer.singleShot(0, edit)
            command.trigger()
            if failures:
                raise failures[0]
            self.wait()

        scatter = result("Scatter / confidence ellipse", {"X": "X", "Y": "Y", "Group": "Group",
                                                           "Ellipse": "None", "Level (%)": 95.0})
        edit_overlay("Ellipse", "Level (%)", 95, 90, add=True)
        run = window.project.runs[scatter]
        self.assertEqual(run.result.tables["Confidence overlays"]["Level (%)"].tolist(), [90, 90])
        edit_overlay("Ellipse", "Level (%)", 90, 80, cancel=True)
        self.assertIs(window.project.runs[scatter], run)

        pca_settings = {"Variables": ["X", "Y"], "Standardize": True}
        pca = result("Principal component analysis", {**pca_settings, pca_graphs.GRAPH: pca_graphs.SCORES,
                                                       pca_overlays.KIND: "Data ellipse", pca_overlays.LEVEL: 95.0})
        edit_overlay(pca_overlays.KIND, pca_overlays.LEVEL, 95, 92)
        self.assertEqual(window.project.runs[pca].result.tables["Confidence overlays"]["Level (%)"].tolist(), [92])
        biplot = result("Principal component analysis", {**pca_settings, pca_graphs.GRAPH: pca_graphs.BIPLOT,
                                                          pca_overlays.KIND: "Data ellipse", pca_overlays.LEVEL: 95.0})
        edit_overlay(pca_overlays.KIND, pca_overlays.LEVEL, 95, 88)
        result("Principal component analysis", {**pca_settings, pca_graphs.GRAPH: pca_graphs.SCREE})
        self.assertFalse(command.isEnabled())

        saved = self.folder / "overlays.alab"
        window.project.path = saved
        self.assertTrue(window.save())
        self.reopen(saved)
        self.assertEqual(window.project.runs[scatter].options["Level (%)"], 90)
        self.assertEqual(window.project.runs[pca].options[pca_overlays.LEVEL], 92)
        self.assertEqual(window.project.runs[biplot].options[pca_overlays.LEVEL], 88)

    def test_distance_heat_maps_open_each_observation_in_the_pair(self):
        from PySide6.QtCore import QPoint
        from PySide6.QtTest import QTest
        from analisi.hierarchical_workbench import LINKED_GRAPHS, SCALE_AVAILABLE
        from analisi.leaf_order import FIELD, OPTIMAL
        from analisi.row_filter import FilterCondition, MODE_ALL, NUM_GE, RowFilter
        from analisi.worksheet_column_identity import current_ids
        from trama_qt.strings import qt

        window = self.window
        path = self.folder / "pair.csv"
        path.write_text("ID,A,B&C,C,D,E\nabsent,,0,0,,8\nrepeat,1,2,1,2,2\nrepeat,8,2,4,5,20\n"
                        "third,4,8,2,6,20\nfourth,6,9,44,26,10\nfifth,2,4,0,8,0\n", encoding="utf-8")
        window.open_path(path)
        self.wait()
        title = window.selected[1]
        options = {"Variables": ["A", "B&C", "C", "D", "E"], "Direction": "Rows and columns", FIELD: OPTIMAL,
                   "Row cut": "No cut", "Column cut": "No cut", SCALE_AVAILABLE: True,
                   "Scale columns": "None", "Observation labels": "ID",
                   "Graph output": "Row distance heat map", LINKED_GRAPHS: ["Column distance heat map"]}
        frame = window.project.tables[title].frame(mask_excluded=True)
        window.calculate_candidate(window.project.candidate(title, "Hierarchical clustering", options), frame, None)
        self.wait()
        result = window.project.runs[0].result
        order = result.tables["Row leaf order"]["Input index"].tolist()
        row_leaf = next(i for i, index in enumerate(order) if int(index) != i + 1)
        other_leaf = next(i for i, index in enumerate(order) if abs(int(index) - int(order[row_leaf])) > 1)
        row_indices = [int(order[i]) for i in (row_leaf, other_leaf)]
        column_order = result.tables["Column leaf order"]["Label"].tolist()
        first_column, second_column = (column_order.index(name) for name in ("B&C", "E"))

        def click_tile(index, y, x, click):
            window.open_sheet(("graph", index))
            self.wait()
            canvas = window.project.runs[index].result.figure.canvas
            canvas.draw()
            xpos, ypos = canvas.figure.axes[0].transData.transform((x + .5, y + .5))
            ratio = canvas.device_pixel_ratio
            click(canvas, Qt.MouseButton.LeftButton,
                  pos=QPoint(round(xpos / ratio), canvas.height() - round(ypos / ratio)))
            self.app.processEvents()
            if window.selected[0] == "graph":
                return window.page.assignment_row_action.menu()

        menu = click_tile(0, row_leaf, other_leaf, QTest.mouseDClick)
        self.assertTrue(menu.isVisible())
        canvas = window.project.runs[0].result.figure.canvas
        distance = canvas.figure.axes[0].images[0].get_array()[row_leaf, other_leaf]
        self.assertIn(str(distance), canvas.accessibleDescription())
        self.assertEqual([action.text() for action in menu.actions()],
                         [qt("qt.cluster_source_row_name", row=row + 1) for row in row_indices])
        menu.setActiveAction(menu.actions()[1])
        QTest.keyClick(menu, Qt.Key.Key_Return)
        self.assertEqual(window.selected, ("data", title))
        self.assertEqual(window.sheet.box()[:3:2], (row_indices[1], row_indices[1]))
        menu = click_tile(0, row_leaf, other_leaf, QTest.mouseClick)
        menu.actions()[0].trigger()
        self.assertEqual(window.sheet.box()[:3:2], (row_indices[0], row_indices[0]))

        click_tile(0, row_leaf, row_leaf, QTest.mouseDClick)
        self.assertEqual(window.selected, ("data", title))
        self.assertEqual(window.sheet.currentIndex().row(), row_indices[0])

        project_path = self.folder / "pair.alab"
        window.project.path = project_path
        self.assertTrue(window.save())
        self.reopen(project_path)
        for choice, name in enumerate(("B&C", "E")):
            menu = click_tile(1, first_column, second_column, QTest.mouseClick)
            self.assertEqual([action.text() for action in menu.actions()],
                             [qt("qt.cluster_source_column_name", column=item) for item in ("B&&C", "E")])
            menu.actions()[choice].trigger()
            self.assertEqual(window.selected, ("data", title))
            column = window.project.tables[title].raw.columns.get_loc(name)
            self.assertEqual(window.sheet.box()[1::2], (column, column))

        dataset = window.project.tables[title]
        column_id = current_ids(dataset.raw, dataset.formulas)["E"]
        window.row_filter.apply_filter(RowFilter(MODE_ALL, (FilterCondition(column_id, "E", NUM_GE, (100.,)),)))
        menu = click_tile(0, row_leaf, other_leaf, QTest.mouseClick)
        menu.actions()[0].trigger()
        self.assertEqual(window.selected, ("graph", 0))
        self.assertEqual(window.message.text(), qt("qt.kmeans_source_row_filtered"))

    def test_fixed_kmeans_link_tracks_the_fitted_count_after_parent_recalculation(self):
        from unittest.mock import patch
        from analisi import kmeans_options as k, kmeans_reports as reports
        from analisi.analysis_chain import ResultSource
        from analisi.cluster_points import PLOT_POINTS
        from trama_qt.analysis_dialog import AnalysisDialog

        window = self.window
        path = self.folder / "clouds.csv"
        path.write_text("ID,X,Y\nmissing,,100\nfirst,1,3\nsecond,2,4\nthird,9,10\nfourth,10,9\n"
                        "fifth,20,23\nsixth,21,24\n", encoding="utf-8")
        window.open_path(path)
        self.wait()
        parent = self.run_method(k.CLUSTERING, {"Variables": ["X", "Y"], "Clusters": 2})
        window.open_sheet(("result", 0))
        self.wait()
        command = window.actions["kmeans_assignment_plot"]
        self.assertTrue(command.isEnabled())
        ask = type(window)._ask.__get__(window)
        window._ask = lambda *args, error=None, **kw: self.fail(str(error)) if error else ask(*args, **kw)

        def confirm(dialog):
            count = dialog.controls[reports.PARTITION_COUNT][1]
            self.assertEqual(count.currentData(), 2)
            self.assertFalse(count.isEnabled())
            dialog.accept()
            self.assertIsNotNone(dialog.result)
            return AnalysisDialog.DialogCode.Accepted

        with patch.object(AnalysisDialog, "exec", confirm), \
                patch("analisi.stats.kmeans", side_effect=AssertionError("unexpected fit")):
            command.trigger()
            self.wait()
        linked = window.project.runs[1]
        self.assertEqual(linked.source, ResultSource(parent.uid, "Assignments"))
        self.assertNotIn(reports.PARTITION_COUNT, linked.options)
        self.assertEqual(linked.result.tables["Plot values"]["Cluster"].nunique(), 2)

        updated = window.project.candidate(parent.title, k.CLUSTERING, {**parent.options, "Clusters": 3}, index=0)
        window.calculate_candidate(updated, window.project.input_frame(updated), 0)
        self.wait()
        linked = window.project.runs[1]
        self.assertEqual(linked.result.tables["Plot values"]["Cluster"].nunique(), 3)
        saved = self.folder / "fixed-kmeans.alab"
        window.project.path = saved
        self.assertTrue(window.save())
        self.reopen(saved)
        window.open_sheet(("graph", 1))
        self.wait()
        graph = window.project.runs[1].result
        self.assertEqual(graph.tables["Plot values"]["Cluster"].nunique(), 3)
        self.assertEqual(getattr(graph.figure.axes[0], PLOT_POINTS).source.positions.tolist(), [2, 3, 4, 5, 6, 7])

    def test_kmeans_assignment_plot_is_linked_and_reopens_with_its_count(self):
        from unittest.mock import patch
        from analisi.analysis_chain import ResultSource
        from analisi import kmeans_options as k, kmeans_reports as reports
        from trama_qt.analysis_dialog import AnalysisDialog

        window = self.window
        path = self.folder / "signals.csv"
        pd.DataFrame({"Temperature": [10, 11, 12, 30, 50, 60],
                      "Measure": [3, 5, 6, 12, 70, 71], "Batch": list("aaabbb")}).to_csv(path, index=False)
        window.open_path(path)
        self.wait()
        command = window.actions["kmeans_assignment_plot"]
        self.assertFalse(command.isEnabled())
        parent = self.run_method(k.SELECTION, {"Variables": ["Temperature", "Measure"], "Maximum k": 3,
                                               "Criterion": "Silhouette", reports.ASSIGNMENTS: True})
        window.open_sheet(("result", 0))
        self.wait()
        self.assertTrue(command.isEnabled())
        ask = type(window)._ask.__get__(window)
        window._ask = lambda *args, error=None, **kwargs: (self.fail(f"calculation failed: {error}") if error
                                                          else ask(*args, **kwargs))

        def choose(dialog):
            self.assertEqual(dialog.method, reports.PARTITION_GRAPH)
            options = dialog.controls["Y"][1]
            self.assertEqual([options.itemData(i) for i in range(options.count())], ["Temperature", "Measure"])
            choices = dialog.controls[reports.PARTITION_COUNT][1]
            self.assertEqual([choices.itemData(i) for i in range(choices.count())], [1, 2, 3])
            choices.setCurrentIndex(choices.findData(3))
            dialog.accept()
            self.assertIsNotNone(dialog.result)
            return AnalysisDialog.DialogCode.Accepted

        with patch.object(AnalysisDialog, "exec", choose), \
                patch("analisi.workbench.kmeans_scan", side_effect=AssertionError("Unexpected second fit")):
            command.trigger()
            self.wait()
        view = window.project.runs[1]
        self.assertEqual(view.source, ResultSource(parent.uid, reports.ASSIGNMENTS_TABLE))
        self.assertEqual(window.selected, ("graph", 1))
        expected = view.result.tables["Plot values"].copy()
        self.assertEqual(len(view.result.figure.axes[0].collections), 3)
        project_path = self.folder / "assignments.alab"
        window.project.path = project_path
        self.assertTrue(window.save())
        self.reopen(project_path)
        window.open_sheet(("graph", 1))
        self.wait()
        restored = window.project.runs[1]
        self.assertEqual(restored.source, view.source)
        self.assertEqual(restored.options[reports.PARTITION_COUNT], 3)
        pd.testing.assert_frame_equal(restored.result.tables["Plot values"], expected)

    def test_kmeans_assignment_contours_edit_the_link_without_refitting(self):
        from unittest.mock import patch
        from PySide6.QtCore import QTimer
        from PySide6.QtTest import QTest
        from analisi import kmeans_options as k, kmeans_reports as reports
        from analisi.analysis_chain import ResultSource, result_frame
        from analisi.i18n import ui
        from trama_qt.analysis_dialog import AnalysisDialog

        window = self.window
        path = self.folder / "clouds.csv"
        path.write_text("X,Y\n1,2\n1,4\n3,2\n3,4\n20,21\n20,23\n22,21\n22,23\n", encoding="utf-8")
        window.open_path(path)
        self.wait()
        parent = self.run_method(k.SELECTION, {"Variables": ["X", "Y"], "Minimum k": 2, "Maximum k": 2,
                                               "Criterion": k.MANUAL_COMPARISON, reports.ASSIGNMENTS: True})
        frame = result_frame(parent.result, reports.ASSIGNMENTS_TABLE)
        candidate = window.project.candidate(parent.title, reports.PARTITION_GRAPH, reports.partition_plot_defaults(frame),
                                             source=ResultSource(parent.uid, reports.ASSIGNMENTS_TABLE))
        window.calculate_candidate(candidate, window.project.input_frame(candidate), None)
        self.wait()
        window.open_sheet(("graph", 1))
        self.wait()
        before = window.project.runs[1]
        self.assertNotIn("Ellipse", before.options)
        actual = before.result.tables["Plot values"].copy()

        ask = type(window)._ask.__get__(window)
        window._ask = lambda *args, error=None, **kw: self.fail(str(error)) if error else ask(*args, **kw)
        command = window.actions["format_confidence_overlays"]
        self.assertTrue(command.isEnabled())
        errors = []

        def edit():
            dialog = self.app.activeModalWidget()
            try:
                self.assertIsInstance(dialog, AnalysisDialog)
                self.assertEqual(dialog.tabs.tabText(dialog.tabs.currentIndex()), ui("Ellipse"))
                selector = dialog.controls["Ellipse"][1]
                selector.setCurrentIndex(selector.findData("Data ellipse"))
                level = dialog.controls["Level (%)"][1]
                dialog.activateWindow()
                self.app.processEvents()
                dialog.focus_field("Level (%)")
                QTest.keyClick(level, Qt.Key.Key_Tab)
                self.assertIsNot(dialog.focusWidget(), level)
                self.assertTrue(dialog.run_button.isDefault())
                level.setText("100")
                dialog.accept()
                self.assertIsNone(dialog.result)
                self.assertEqual(dialog.error_field, "Level (%)")
                level.setText("90,5")
                QTest.keyClick(level, Qt.Key.Key_Return)
                self.assertEqual(dialog.result[1]["Level (%)"], 90.5)
            except Exception as error:
                errors.append(error)
                if isinstance(dialog, AnalysisDialog):
                    dialog.reject()

        with patch("analisi.workbench.kmeans_scan", side_effect=AssertionError("Unexpected second fit")):
            QTimer.singleShot(0, edit)
            command.trigger()
            if errors:
                raise errors[0]
            self.wait()
        after = window.project.runs[1]
        self.assertIs(window.project.runs[0], parent)
        self.assertEqual(after.source, before.source)
        pd.testing.assert_frame_equal(after.result.tables["Plot values"], actual)
        self.assertEqual(after.result.tables["Confidence overlays"]["N"].tolist(), [4, 4])
        self.assertEqual(sum(line.get_visible() for line in after.result.figure.axes[0].lines), 2)

        saved = self.folder / "cluster-ellipses.alab"
        window.project.path = saved
        self.assertTrue(window.save())
        self.reopen(saved)
        window.open_sheet(("graph", 1))
        self.wait()
        restored = window.project.runs[1]
        self.assertEqual(restored.source, before.source)
        self.assertEqual(restored.options["Level (%)"], 90.5)
        pd.testing.assert_frame_equal(restored.result.tables["Confidence overlays"],
                                      after.result.tables["Confidence overlays"])
        window.open_sheet(("data", parent.title))
        self.assertTrue(window.edit_cell(parent.title, 0, 0, "0.5"))
        self.wait()
        window.open_sheet(("graph", 1))
        self.wait()
        revised = window.project.runs[1].result.tables["Confidence overlays"]
        self.assertAlmostEqual(revised["Center X"].min(), 1.875)
        self.assertEqual(revised["Level (%)"].tolist(), [90.5, 90.5])

    def test_analysis_chains(self):
        from unittest import mock
        from analisi.analysis_chain import ResultSource
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.analysis_source import AnalysisSourceDialog
        window = self.window
        ask = type(window)._ask.__get__(window)  # The dialog opens; a failed calculation still fails the test.
        window._ask = lambda *args, error=None, **kwargs: (self.fail(f"calculation failed: {error}") if error
                                                          else ask(*args, **kwargs))
        path = self.folder / "chain.csv"
        pd.DataFrame({"X": [0.0, 1.0, 2.0, 3.0], "Y": [1.0, 3.0, 5.0, 7.0]}).to_csv(path, index=False)
        window.open_path(path)
        self.app.processEvents()
        self.run_method("Transform", {"Variables": ["X", "Y"], "Operation": "Absolute value"})
        window.open_sheet(("result", 0))
        self.assertTrue(window.actions["analyze_result"].isEnabled())
        self.assertFalse(window.actions["source_analysis"].isEnabled())

        def pick(method, values):
            def run(dialog):
                if dialog.method != method:
                    dialog.method = method
                    dialog.configure_fields()
                for name, value in values.items():
                    kind, control = dialog.controls[name]
                    if isinstance(value, list):
                        for row in range(control.count()):
                            item = control.item(row)
                            item.setCheckState(Qt.CheckState.Checked if item.text() in value
                                               else Qt.CheckState.Unchecked)
                    else:
                        position = control.findData(value)
                        control.setCurrentIndex(position if position >= 0 else control.findText(value))
                dialog.accept()
                return AnalysisDialog.DialogCode.Accepted if dialog.result else AnalysisDialog.DialogCode.Rejected
            return mock.patch.object(AnalysisDialog, "exec", run)

        with pick("Normalize", {"Variables": ["X", "Y"], "Method": "Subtract first value"}):
            window.analyze_result_table()
            self.wait()
        runs = window.project.runs
        self.assertEqual(len(runs), 2)
        self.assertEqual(runs[1].source, ResultSource(runs[0].uid, "Transformed"))
        window.open_sheet(("result", 1))
        self.assertTrue(window.actions["source_analysis"].isEnabled())
        with pick("Linear regression", {"X": "X", "Y": "Y"}):
            window.analyze_result_table()
            self.wait()
        self.assertEqual(runs[2].source, ResultSource(runs[1].uid, "Normalized"))
        self.assertAlmostEqual(runs[2].result.tables["Regression"].loc["Slope", "Value"], 2.0)

        # The navigator nests each linked result under its source.
        def item_for(ref):
            found = []

            def walk(item):
                if item.data(0, Qt.ItemDataRole.UserRole) == ref:
                    found.append(item)
                for child in range(item.childCount()):
                    walk(item.child(child))
            for top in range(window.navigator.topLevelItemCount()):
                walk(window.navigator.topLevelItem(top))
            return found[0]
        self.assertEqual(item_for(("result", 1)).parent().data(0, Qt.ItemDataRole.UserRole), ("result", 0))

        window.open_sheet(("result", 2))
        window.source_analysis()
        self.assertEqual(window.selected, ("result", 1))
        self.assertEqual(window.result_tabs.tabText(window.result_tabs.currentIndex()), "Normalized")

        # Change input result: a cycle is refused in the dialog; the Transform table is accepted.
        window.open_sheet(("result", 0))
        seen = {}

        def cycle(dialog):
            dialog.source.setCurrentIndex(next(i for i, other in enumerate(dialog.parents)
                                               if other is not None and other.uid == runs[2].uid))
            dialog.accept()
            seen["cycle"] = dialog.problem.text()
            return AnalysisSourceDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisSourceDialog, "exec", cycle):
            window.change_input_result()
        self.assertIn(tr("chain.error.cycle"), seen["cycle"])
        self.assertIsNone(runs[0].source)

        def transform(dialog):
            dialog.source.setCurrentIndex(next(i for i, other in enumerate(dialog.parents)
                                               if other is not None and other.uid == runs[0].uid))
            dialog.accept()
            return AnalysisSourceDialog.DialogCode.Accepted

        window.open_sheet(("result", 2))
        with mock.patch.object(AnalysisSourceDialog, "exec", transform), pick("Linear regression", {}):
            window.change_input_result()
            self.wait()
        runs = window.project.runs
        self.assertEqual(runs[2].source, ResultSource(runs[0].uid, "Transformed"))
        self.assertAlmostEqual(runs[2].result.tables["Regression"].loc["Slope", "Value"], 2.0)

        saved = self.folder / "chain.alab"
        window.project.save(saved)
        self.reopen(saved)
        runs = window.project.runs
        self.assertEqual(runs[1].source, ResultSource(runs[0].uid, "Transformed"))
        self.assertEqual(runs[2].source, ResultSource(runs[0].uid, "Transformed"))

    def test_text_import_wizard(self):
        from unittest import mock
        from trama_qt.text_import import TextImportDialog
        window = self.window
        path = self.folder / "misure.txt"
        path.write_text("ID;Dose;Risposta;Note\n1;0,5;10,2;a\n2;1,0;-99;b\n3;1,5;12,9*;c\n4;2,0;14,1;d\n"
                        "5;2,5;15,0;e\n", encoding="utf-8")
        seen = {}

        def choose(dialog):
            seen["first"] = dialog.summary.text()
            dialog.bounds["first_column"].setText("x")
            dialog.refresh_preview()
            seen["problem"] = dialog.summary.text()
            dialog.accept()
            seen["refused"] = dialog.result is None
            dialog.bounds["first_column"].setText("2")
            dialog.bounds["last_column"].setText("3")
            dialog.bounds["last_row"].setText("4")
            dialog.missing.setText("-99")
            dialog.mark_excluded.setChecked(True)
            dialog.refresh_preview()
            model = dialog.table.model()
            seen["preview"] = [model.headerData(column, Qt.Horizontal) for column in range(model.columnCount())]
            seen["marked"] = model.index(2, 1).data()
            dialog.accept()
            return TextImportDialog.DialogCode.Accepted

        with mock.patch.object(TextImportDialog, "exec", choose):
            window.open_path(path, import_data=True)
        self.assertIn("5", seen["first"])
        self.assertTrue(seen["problem"])
        self.assertTrue(seen["refused"])
        self.assertEqual(seen["preview"], ["Dose", "Risposta"])
        self.assertEqual(seen["marked"], "* 12.9")
        self.assertEqual(window.selected, ("data", "misure"))
        dataset = window.project.tables["misure"]
        frame = dataset.frame()
        self.assertEqual(list(frame.columns), ["Dose", "Risposta"])
        self.assertEqual(len(frame), 4)
        self.assertAlmostEqual(frame["Dose"].iloc[1], 1.0)
        self.assertTrue(pd.isna(frame["Risposta"].iloc[1]))
        self.assertTrue(pd.isna(dataset.frame(mask_excluded=True)["Risposta"].iloc[2]))

        # Cancel adds nothing.
        with mock.patch.object(TextImportDialog, "exec", lambda dialog: TextImportDialog.DialogCode.Rejected):
            window.open_path(path, import_data=True)
        self.assertEqual(list(window.project.tables), ["misure"])

    def test_recovered_theoretical_graph_exposes_saved_equations(self):
        from analisi.legacy_restore import SAVED_XY
        from analisi.legacy_xml_generated import XML_GENERATED_XY

        frame = pd.DataFrame({"X": [0, 1], "Y1": [2, 4]})
        frame.attrs["legacy_recipes"] = [(SAVED_XY, {XML_GENERATED_XY: {
            "aspect": 1, "title": "Recovered graph", "x": "X", "series": [{"column": "Y1", "color": "#366999"}],
            "axes": [{"bounds": bound, "label": name, "ticks": bound, "minor": [], "grid": False}
                     for name, bound in (("X", [0, 1]), ("Y", [0, 5]))],
            "notes": [], "arrows": [],
            "equations": [{"column": "Y1", "equation": "Y=S*(1+X)", "parameters": {"S": 2}}],
        }})]
        self.window.project.add_tables({"Graph values": frame})
        self.window.refresh()
        self.window.open_sheet(("graph", 0))
        self.wait()
        results = self.window.actions["analysis_tables"]
        self.assertTrue(results.isEnabled())
        results.trigger()
        self.assertEqual(self.window.selected, ("result", 0))
        tabs = self.window.result_tabs
        self.assertEqual([tabs.tabText(index) for index in range(tabs.count())],
                         ["Saved XY coordinates", "Saved equations"])
        self.assertEqual(self.window.project.runs[0].result.tables["Saved equations"]["Parameters"].tolist(),
                         ["S=2"])

    def test_imported_graph_and_layout_link_to_editable_data(self):
        from unittest.mock import patch

        from PySide6.QtWidgets import QComboBox, QPushButton
        from analisi.data import Dataset, save_project
        from analisi.i18n import ui
        from analisi.legacy_layout_edit import LEGACY_EDITABLE_PANELS, LEGACY_PANEL_DATA
        from analisi.legacy_restore import (
            BINARY_GRAPH_COLLECTION, BINARY_LAYOUT_COLLECTION, LEGACY_GRAPH_LINK, LEGACY_GRAPH_STYLE,
            SAVED_BINARY_GRAPH, SAVED_BINARY_LAYOUT, SAVED_EDITABLE_GRAPH,
        )
        from analisi.workbench import Result

        path = self.folder / "legacy.alab"
        save_project(path, {
            "Original": Dataset(pd.DataFrame({"Drawing": [1]}), table_format=BINARY_GRAPH_COLLECTION,
                                analyses=[(SAVED_BINARY_GRAPH, {LEGACY_GRAPH_LINK: "graph-a"}),
                                          (SAVED_BINARY_GRAPH, {LEGACY_GRAPH_LINK: "unmatched"})]),
            "Coordinates": Dataset(pd.DataFrame({"Y": [6.], "Lower error": [1.]}), analyses=[
                (SAVED_EDITABLE_GRAPH, {LEGACY_GRAPH_LINK: "graph-a", LEGACY_GRAPH_STYLE: {}})]),
            "Page": Dataset(pd.DataFrame({"Drawing": [1]}), table_format=BINARY_LAYOUT_COLLECTION, analyses=[
                (SAVED_BINARY_LAYOUT, {LEGACY_PANEL_DATA: {"1": "graph-a", "2": "unmatched"},
                                       LEGACY_EDITABLE_PANELS: [{"id": "1", "title": "Panel A"}]})]),
        })
        window = self.window
        panel_errors = []

        def render(run, frame, control=None, layout_data=None, pairwise=None):
            if run.method == SAVED_BINARY_LAYOUT:
                panel_errors.append(layout_data["1"][0]["Lower error"].iat[0])
            return Result({})

        def click(caption):
            button = next(button for button in window.page.findChildren(QPushButton) if button.text() == ui(caption))
            button.click()
            self.wait()

        with patch("trama_qt.project.compute", side_effect=render):
            window.open_path(path)
            window.open_sheet(("graph", 0))
            self.wait()
            click("Open editable graph")
            self.assertEqual(window.selected, ("graph", 2))
            self.assertFalse(window.actions["change"].isEnabled())
            click("View original")
            self.assertEqual(window.selected, ("graph", 0))
            click("Open editable graph")
            click("Edit graph data")
            self.assertEqual(window.selected, ("data", "Coordinates"))
            window.open_sheet(("graph", 1))
            self.wait()
            self.assertNotIn(ui("Open editable graph"), [item.text() for item in window.page.findChildren(QPushButton)])
            window.open_sheet(("saved-layout", 3))
            self.wait()
            choice = window.page.findChild(QComboBox)
            self.assertEqual((choice.count(), choice.currentText()), (1, "1 · Panel A"))
            click("Edit panel data…")
            self.assertEqual(window.selected, ("data", "Coordinates"))
            self.assertTrue(window.edit_cell("Coordinates", 0, 1, "2.5"))
            self.wait()
            window.undo()
            self.wait()
        self.assertEqual(panel_errors, [1., 2.5, 1.])

    def test_export_imported_original_vectors_without_rendering(self):
        from io import BytesIO
        from unittest.mock import patch

        from matplotlib.figure import Figure
        from PySide6.QtWidgets import QFileDialog
        from analisi.legacy_restore import LEGACY_PREVIEW, SAVED_BINARY_GRAPH
        from trama_qt.project import Run

        original_emf = _emf_drawing(pack("<II4i", 43, 24, 4, 6, 12, 18))
        pdf = BytesIO()
        figure = Figure(figsize=(2, 1))
        figure.add_subplot().plot([0, 1], [0, 1])
        figure.savefig(pdf, format="pdf")
        window = self.window
        window.selected = ("graph", 0)
        for fmt, data in (("emf", original_emf), ("pdf", pdf.getvalue())):
            with self.subTest(fmt=fmt):
                run = Run(SAVED_BINARY_GRAPH, "Drawing", {LEGACY_PREVIEW: _vector_record(data, fmt)})
                window.project.runs = [run]
                target = self.folder / "Original"
                with patch.object(QFileDialog, "getSaveFileName", return_value=(str(target), "")) as dialog:
                    window.export()
                self.assertTrue(dialog.call_args.args[3].startswith(f"{fmt.upper()} "))
                self.assertEqual(target.with_suffix(f".{fmt}").read_bytes(), data)

    def test_export_edited_imported_xy_keeps_vector_error_bars(self):
        from unittest.mock import patch

        from PySide6.QtWidgets import QFileDialog
        from analisi.data import Dataset, EDITABLE_LEGACY_EMF
        from analisi.legacy_emf_edit import POINTS
        from analisi.legacy_restore import LEGACY_GRAPH_STYLE, LEGACY_PREVIEW, SAVED_EDITABLE_GRAPH
        from trama_qt.project import Run

        def line(x, y, xx, yy):
            return pack("<II2iII2i", 27, 16, x, y, 54, 16, xx, yy)

        marker = pack("<II4i", 42, 24, 35, 35, 45, 45)
        unchanged = line(30, 20, 50, 20) + line(10, 15, 90, 15)
        original = _emf_drawing(marker + line(40, 20, 40, 50) + line(30, 50, 50, 50) + unchanged, 9)
        edited = _emf_drawing(marker + line(40, 20, 40, 60) + line(30, 60, 50, 60) + unchanged, 9)
        axes = {"bounds": [0., 10.], "unit": .1, "scale": "linear"}
        style = {"kind": POINTS, "chart": [0, 0, 100, 100], "axes": [axes, axes],
                 "source": [[4., 6., 2., 1.]]}
        run = Run(SAVED_EDITABLE_GRAPH, "XY", {LEGACY_GRAPH_STYLE: style, LEGACY_PREVIEW: _vector_record(original)})
        frame = pd.DataFrame({"X": [4.], "Y": [6.], "Upper error": [2.], "Lower error": [2.], "Series": ["A"]})
        window = self.window
        window.project.tables["XY"] = Dataset(frame, table_format=EDITABLE_LEGACY_EMF)
        window.project.runs = [run]
        window.selected = ("graph", 0)
        target = self.folder / "Adjusted.emf"
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(target), "")):
            window.export()
        self.assertEqual(target.read_bytes(), edited)
        self.assertEqual(run.options[LEGACY_PREVIEW], _vector_record(original))

    def test_export_imported_layout_preserves_original_and_current_emf(self):
        from unittest.mock import patch

        from PySide6.QtWidgets import QFileDialog, QPushButton
        from analisi.legacy_layout_edit import LEGACY_EDITABLE_PANELS, LEGACY_PANEL_EDITS
        from analisi.legacy_restore import LEGACY_PREVIEW, SAVED_BINARY_LAYOUT
        from analisi.workbench import Result
        from trama_qt.project import Run

        original = _emf_layout()
        edited = _emf_layout(first=(14, 18, 76, 42))
        run = Run(SAVED_BINARY_LAYOUT, "Page", {
            LEGACY_PREVIEW: _vector_record(original),
            LEGACY_EDITABLE_PANELS: [{"id": "1", "bounds": [10, 10, 110, 70]},
                                    {"id": "2", "bounds": [120, 80, 220, 140]}],
            LEGACY_PANEL_EDITS: {"1": [14, 18, 90, 60]},
        }, result=Result({}))
        window = self.window
        window.project.runs = [run]
        window.show_sheet("saved-layout", 0)
        button = next((button for button in window.page.findChildren(QPushButton)
                       if button.text() == tr("layout.export_current_emf")), None)
        self.assertIsNotNone(button, "The layout must offer its current drawing separately")
        current = self.folder / "Current"
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(current), "")):
            button.click()
        self.assertEqual(current.with_suffix(".emf").read_bytes(), edited)
        archive = self.folder / "Original.emf"
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(archive), "")):
            window.export()
        self.assertEqual(archive.read_bytes(), original)

    def test_edit_imported_panel_geometry_and_reopen(self):
        from unittest.mock import patch

        from PIL import Image
        from PySide6.QtWidgets import QDialog, QPushButton
        from analisi.data import Dataset, save_project
        from analisi.legacy_binary_graphs import validate_binary_graph
        from analisi.legacy_layout_edit import LEGACY_EDITABLE_PANELS, LEGACY_PANEL_EDITS
        from analisi.legacy_restore import BINARY_LAYOUT_COLLECTION, LEGACY_PREVIEW, SAVED_BINARY_LAYOUT

        original = _emf_layout()
        earlier = [120, 81, 219, 139]
        expected_prior = _emf_layout(second=(120, 81, 99, 58))
        expected_edited = _emf_layout((14, 18, 76, 42), (120, 81, 99, 58))
        edits = {"2": earlier}
        options = {LEGACY_PREVIEW: _vector_record(original), LEGACY_PANEL_EDITS: edits,
                   LEGACY_EDITABLE_PANELS: [{"id": "1", "title": "First", "bounds": [10, 10, 110, 70]},
                                           {"id": "2", "title": "Second", "bounds": [120, 80, 220, 140]}]}
        seed = self.folder / "original.alab"
        save_project(seed, {"Page": Dataset(pd.DataFrame({"Drawing": [1]}), table_format=BINARY_LAYOUT_COLLECTION,
                                           analyses=[(SAVED_BINARY_LAYOUT, options)])})
        rendered = []

        def render(preview, *, layout=False, crop=True):
            rendered.append(validate_binary_graph(preview, layout=layout))
            return Image.new("RGB", (20, 16))

        window = self.window

        def edit(action):
            button = window.page.findChild(QPushButton, "importedPanelGeometry")
            self.assertIsNotNone(button, "Editable saved layouts need a position and size command")
            with patch.object(QDialog, "exec", action):
                button.click()
            self.wait()

        def cancel(dialog):
            dialog.fields[0].setText("12")
            dialog.reject()
            return QDialog.DialogCode.Rejected

        def move(dialog):
            dialog.selector.setCurrentIndex(1)
            self.assertEqual([field.text() for field in dialog.fields], ["120", "81", "99", "58"])
            dialog.selector.setCurrentIndex(0)
            dialog.fields[2].setText("zero")
            dialog.accept()
            self.assertTrue(dialog.problem.text())
            self.assertIsNone(dialog.result)
            dialog.fields[2].setText("0")
            dialog.accept()
            self.assertTrue(dialog.problem.text())
            self.assertIsNone(dialog.result)
            for field, value in zip(dialog.fields, (14, 18, 76, 42), strict=True):
                field.setText(str(value))
            dialog.accept()
            self.assertEqual(dialog.result, {"1": [14, 18, 90, 60], "2": earlier})
            return QDialog.DialogCode.Accepted

        def restore(dialog):
            self.assertEqual([field.text() for field in dialog.fields], ["14", "18", "76", "42"])
            dialog.restore.click()
            dialog.accept()
            return QDialog.DialogCode.Accepted

        with patch("analisi.legacy_binary_graphs.render_binary_graph", side_effect=render):
            window.open_path(seed)
            window.open_sheet(("saved-layout", 0))
            self.wait()
            before = window.project.runs[0]
            self.assertEqual(rendered[-1], expected_prior)
            edit(cancel)
            self.assertIs(window.project.runs[0], before)
            self.assertFalse(window.project.dirty)
            edit(move)
            run = window.project.runs[0]
            self.assertEqual(window.selected, ("saved-layout", 0))
            self.assertEqual(run.uid, before.uid)
            self.assertEqual(rendered[-1], expected_edited)
            self.assertTrue(window.project.dirty)
            self.assertEqual(run.options[LEGACY_PREVIEW], options[LEGACY_PREVIEW])
            saved = self.folder / "edited.alab"
            window.project.save(saved)
            window.open_path(saved)
            window.open_sheet(("saved-layout", 0))
            self.wait()
            self.assertEqual(rendered[-1], expected_edited)
            edit(restore)
            self.assertEqual(window.project.runs[0].options[LEGACY_PANEL_EDITS], edits)
            self.assertEqual(rendered[-1], expected_prior)

    def test_layout_compose_edit_reopen(self):
        from trama_qt.layout_dialog import LayoutDialog
        window = self.window
        self.open_example()
        self.run_method("Column graph", {"Variables": ["Control", "Treated"]})
        window.show_sheet("data", "groups")
        self.run_method("Box / violin plot", {"Variables": ["Control", "Treated"]})
        candidates = window.project.layout_candidates()
        self.assertEqual(len(candidates), 2)
        dialog = LayoutDialog(window, candidates)
        dialog.accept()
        self.assertIsNone(dialog.result)  # No panels yet.
        self.assertTrue(dialog.problem.text())
        dialog.available.selectAll()
        dialog.add_selected()
        dialog.panels.setCurrentRow(1)
        dialog.move_selected(-1)
        dialog.name.setText("Figura 1")
        dialog.accept()
        layout = dialog.result
        self.assertEqual(layout.panels, [candidates[1].reference, candidates[0].reference])
        key = window.project.put_layout(layout)
        window.open_sheet(("layout", key))
        self.wait()
        self.assertEqual(window.selected, ("layout", key))
        self.assertTrue(window.page.canvases)
        self.assertTrue(window.actions["edit_layout"].isEnabled())

        saved = self.folder / "layout.alab"
        window.project.save(saved)
        self.reopen(saved)
        self.assertEqual([item.name for item in window.project.layouts], ["Figura 1"])
        window.open_sheet(("layout", 0))
        self.wait()
        self.assertIsNotNone(window.project.layout_figure(window.project.layouts[0]))

        # Layout export (vector PDF/SVG, raster PNG) and the multi-page PDF of graphs and layouts.
        layout = window.project.layouts[0]
        for name in ("layout.pdf", "layout.svg", "layout.png"):
            window.project.export_layout(layout, self.folder / name)
            self.assertGreater((self.folder / name).stat().st_size, 1000, name)
        from trama_qt.pdf_bundle import PdfBundleDialog, bundle_sheets
        for index in range(len(window.project.runs)):
            window.open_sheet(("graph", index))
            self.wait()
        entries, notes = bundle_sheets(window.project, range(len(window.project.runs)), ())
        self.assertEqual([entry.kind for entry in entries], ["Graph", "Graph", "Layout"])
        dialog = PdfBundleDialog(window, entries, notes)
        dialog.width.setText("abc")
        dialog.accept()
        self.assertIsNone(dialog.result)
        dialog.width.setText("120")
        dialog.list.item(0).setSelected(False)
        dialog.accept()
        self.assertEqual(dialog.result["refs"], [entries[1].ref, entries[2].ref])
        pages = window.project.export_pdf_pages(dialog.result["refs"], self.folder / "bundle.pdf",
                                                dialog.result["settings"], ["a", "b"])
        self.assertEqual(pages, 2)
        import pypdfium2 as pdfium
        self.assertEqual(len(pdfium.PdfDocument(str(self.folder / "bundle.pdf"))), 2)

    def test_empty_layout_panels_can_be_saved_filled_and_exported(self):
        import json
        import xml.etree.ElementTree as ET
        from unittest.mock import patch

        from matplotlib.backend_bases import MouseEvent
        from PySide6.QtWidgets import QFileDialog

        from analisi.analysis_templates import read_template, write_template
        from analisi.data import load_workspace
        from analisi.family_workflow import save_family
        from analisi.layout_panels import panel_rectangle
        from analisi.layout_svg import SVG
        from trama_qt.gallery_catalog import READY, describe
        from trama_qt.layout_dialog import LayoutDialog, LayoutGraphDialog

        window = self.window

        def create(dialog):
            self.assertEqual(dialog.order, [None])
            dialog.add_empty()
            dialog.add_empty()
            dialog.accept()
            return dialog.DialogCode.Accepted

        self.assertTrue(window.actions["new_layout"].isEnabled())
        with patch.object(LayoutDialog, "exec", create):
            window.actions["new_layout"].trigger()
        ref = ("layout", 0)
        self.assertEqual(window.selected, ref)
        self.assertEqual(window.project.layouts[0].panels, [None, None, None])
        self.assertTrue(window.actions["place_layout_graph"].isEnabled())
        self.assertFalse(window.navigator.dragEnabled())

        saved = self.folder / "empty-layout.alab"
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(saved), "")):
            self.assertTrue(window.save())
        self.assertEqual(json.loads(saved.read_text())["layouts"][0]["panels"], [None, None, None])
        self.reopen(saved)
        self.assertEqual(window.selected, ref)
        self.assertEqual(window.project.layouts[0].panels, [None, None, None])

        self.open_example()
        graph = self.run_method("Column graph", {"Variables": ["Control", "Treated"]})
        window.open_sheet(ref)
        self.wait()
        self.assertTrue(window.actions["place_layout_graph"].isEnabled())
        selection = window.page.layout_selection
        selection.select({1})
        x, y, scale = selection.panels[1].box
        window.resize_layout_selection({1: (x, y, .65 * scale)})
        expected = panel_rectangle(window.page.layout_selection.panels[1])

        def choose(dialog):
            self.assertEqual(dialog.panels.count(), 1)
            self.assertEqual(dialog.panels.currentData(), 1)
            self.assertEqual(dialog.graphs.currentData(), graph.reference)
            return dialog.DialogCode.Accepted

        canvas = window.page.canvases[0]
        axis = next(axis for axis in canvas.figure.axes if axis.get_gid() == "layout-slot-1")
        x, y = axis.transAxes.transform((.5, .5))
        with patch.object(LayoutGraphDialog, "exec", choose):
            MouseEvent("button_press_event", canvas, x, y, button=1, dblclick=True)._process()
        layout = window.project.layouts[0]
        self.assertEqual(layout.panels, [None, graph.reference, None])
        actual = panel_rectangle(window.page.layout_selection.panels[1])
        self.assertGreaterEqual(actual[0] + 1e-8, expected[0])
        self.assertGreaterEqual(actual[1] + 1e-8, expected[1])
        self.assertLessEqual(actual[2], expected[2] + 1e-8)
        self.assertLessEqual(actual[3], expected[3] + 1e-8)
        self.assertEqual(describe(window.project, ref).state, READY)
        self.assertEqual([axis.get_gid() for axis in window.project.layout_figure(layout).axes], [None])
        window.undo()
        self.assertEqual(window.project.layouts[0].panels, [None, None, None])
        window.undo(redo=True)
        self.assertEqual(window.project.layouts[0].panels, layout.panels)
        for extension in ("svg", "pdf", "png"):
            target = self.folder / f"sparse.{extension}"
            window.project.export_layout(layout, target)
            self.assertGreater(target.stat().st_size, 1000)
        root = ET.parse(self.folder / "sparse.svg")
        self.assertIsNone(root.find(f".//{SVG}g[@id='panel1']"))
        self.assertIsNotNone(root.find(f".//{SVG}g[@id='panel2']"))
        self.assertIsNone(root.find(f".//{SVG}g[@id='panel3']"))

        project = window.project
        project.rename_sheet(("data", graph.title), "Renamed")
        layout = project.layouts[0]
        self.assertEqual(layout.panels, [None, ("Renamed", graph.slot), None])
        family = self.folder / "empty-panel-family.alab"
        save_family(family, project.tables, project.layouts, (), ref)
        _tables, saved_layouts = load_workspace(family)
        self.assertEqual(saved_layouts[0].panels, layout.panels)
        template = self.folder / "empty-panel.tramatpl"
        write_template(template, project.tables, layouts=project.layouts)
        slots = read_template(template).layouts[0].panels
        self.assertEqual((slots[0], slots[2]), (None, None))
        self.assertTrue(slots[1])

    def test_selected_layout_panels_move_group_align_and_survive_round_trip(self):
        import re
        import xml.etree.ElementTree as ET
        from PySide6.QtCore import QPoint
        from PySide6.QtTest import QTest

        from analisi.layout_panels import _axis_anchor, panel_rectangle
        from analisi.layout_svg import SVG
        from analisi.presentation import Layout

        self.open_example()
        window = self.window
        first = self.run_method("Column graph", {"Variables": ["Control", "Treated"]})
        window.show_sheet("data", "groups")
        second = self.run_method("Box / violin plot", {"Variables": ["Control", "Treated"]})
        second.result.figure.set_size_inches(4, 6, forward=False)
        original = Layout("Arranged", 2, [first.reference, second.reference, first.reference])
        ref = ("layout", window.project.put_layout(original))
        window.open_sheet(ref)
        self.wait()

        def select(index, modifiers=Qt.KeyboardModifier.NoModifier):
            controller = window.page.layout_selection
            canvas = controller.canvas
            axis = next(axis for axis, key in controller.axes.items() if key == index)
            x, y = axis.transAxes.transform((.5, .5))
            point = QPoint(round(x / canvas.device_pixel_ratio), round(canvas.height() - y / canvas.device_pixel_ratio))
            QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, modifiers, point)
            self.app.processEvents()

        select(0)
        self.assertFalse(window.actions["layout_align_x"].isEnabled())
        select(1, Qt.KeyboardModifier.ControlModifier)
        controller = window.page.layout_selection
        self.assertEqual(controller.selected, {0, 1})
        original_boxes = [panel_rectangle(panel) for panel in controller.panels]
        baseline = max(_axis_anchor(panel, "x") for panel in controller.panels[:2])
        self.assertTrue(window.actions["layout_align_x"].isEnabled())
        self.assertFalse(window.actions["layout_distribute_x"].isEnabled())
        self.assertTrue(window.actions["new_graph"].shortcut().isEmpty())
        window.actions["layout_align_x"].trigger()
        self.app.processEvents()
        controller = window.page.layout_selection
        for panel in controller.panels[:2]:
            self.assertAlmostEqual(_axis_anchor(panel, "x"), baseline, places=8)
        self.assertEqual(panel_rectangle(controller.panels[2]), original_boxes[2])

        QTest.keyClick(controller.canvas, Qt.Key.Key_G, Qt.KeyboardModifier.ControlModifier)
        aligned = window.project.layouts[0].arrangement
        self.assertEqual(aligned.groups, ((0, 1),))
        select(1)
        controller = window.page.layout_selection
        self.assertEqual(controller.selected, {0, 1})
        QTest.keyClick(controller.canvas, Qt.Key.Key_Down)
        moved = window.project.layouts[0].arrangement
        self.assertNotEqual(aligned.offsets, moved.offsets)
        window.actions["layout_lock"].trigger()
        locked = window.project.layouts[0].arrangement
        self.assertEqual(locked.locked, (0, 1))
        QTest.keyClick(window.page.layout_selection.canvas, Qt.Key.Key_Down)
        self.assertEqual(window.project.layouts[0].arrangement, locked)
        window.undo()
        self.assertEqual(window.project.layouts[0].arrangement, moved)

        layout = window.project.layouts[0]
        self.assertEqual(layout.panels, original.panels)
        positions = [panel.box for panel in window.project.layout_pdf_page(layout).placements]
        target = self.folder / "arranged.svg"
        window.project.export_layout(layout, target)
        svg = ET.parse(target)
        for index, (x, y, _scale) in enumerate(positions, 1):
            panel = svg.find(f".//{SVG}g[@id='panel{index}']")
            x_pt, y_pt = map(float, re.match(r"translate\(([^ ]+) ([^)]+)", panel.get("transform")).groups())
            self.assertAlmostEqual(x_pt, x * 72, places=3)
            self.assertAlmostEqual(y_pt, y * 72, places=3)
        path = self.folder / "arranged.alab"
        window.project.save(path)
        self.reopen(path)
        window.open_sheet(ref)
        self.wait()
        self.assertEqual(window.project.layouts[0].arrangement, moved)
        select(0)
        QTest.keyClick(window.page.layout_selection.canvas, Qt.Key.Key_G,
                       Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
        self.assertEqual(window.project.layouts[0].arrangement.groups, ())
        window.show_sheet("data", "groups")
        self.assertEqual(window.actions["new_graph"].shortcut().toString(), "Ctrl+G")

    def test_layout_corner_resize_and_stacking_keep_positions_through_exports(self):
        import json
        import xml.etree.ElementTree as ET
        from unittest.mock import patch

        from PySide6.QtCore import QPoint
        from PySide6.QtTest import QTest

        from analisi.layout_panels import panel_rectangle
        from analisi.layout_svg import SVG
        from analisi.presentation import Layout
        from trama_qt.layout_geometry_dialog import PanelPositionDialog, PanelScaleDialog

        self.open_example()
        window = self.window
        first = self.run_method("XY series", {"X": "Control", "Y columns": ["Treated"]})
        window.show_sheet("data", "groups")
        other = self.run_method("XY series", {"X": "Treated", "Y columns": ["Control"]})
        layout = Layout("Stacked", 2, [first.reference, other.reference])
        ref = ("layout", window.project.put_layout(layout))
        window.open_sheet(ref)
        self.wait()

        def screen(left, top):
            controller = window.page.layout_selection
            canvas = controller.canvas
            return QPoint(round(left / controller.page[0] * canvas.width()),
                          round(top / controller.page[1] * canvas.height()))

        def point_for(index):
            left, top, right, bottom = panel_rectangle(window.page.layout_selection.panels[index])
            return screen((left + right) / 2, (top + bottom) / 2)

        def click(point):
            QTest.mouseClick(window.page.layout_selection.canvas, Qt.MouseButton.LeftButton, pos=point)
            self.app.processEvents()

        click(point_for(0))
        boxes = tuple(panel.box for panel in window.page.layout_selection.panels)

        def position(dialog):
            dialog.fields[0].setValue(boxes[1][0] * 2.54)
            dialog.fields[1].setValue(boxes[1][1] * 2.54)
            dialog.accept()
            return dialog.DialogCode.Accepted if dialog.targets else dialog.DialogCode.Rejected

        with patch.object(PanelPositionDialog, "exec", position):
            window.actions["layout_position"].trigger()
        self.app.processEvents()
        current = window.page.layout_selection
        click(point_for(1))
        self.assertEqual(current.selected, {1})
        window.actions["layout_back"].trigger()
        self.app.processEvents()
        click(point_for(1))
        current = window.page.layout_selection
        self.assertEqual(current.selected, {0})
        self.assertEqual(current.layout.arrangement.layers, (1, 0))

        initial = panel_rectangle(current.panels[0])
        left, top, right, bottom = initial
        handle = screen(right, bottom)
        end = screen(left + .7 * (right - left), top + .7 * (bottom - top))
        QTest.mousePress(current.canvas, Qt.MouseButton.LeftButton, pos=handle)
        QTest.mouseMove(current.canvas, end, delay=35)
        QTest.mouseRelease(current.canvas, Qt.MouseButton.LeftButton, pos=end)
        self.app.processEvents()
        smaller = window.page.layout_selection
        resized = panel_rectangle(smaller.panels[0])
        self.assertEqual(resized[:2], initial[:2])
        self.assertLess(resized[2] - left, .8 * (right - left))
        self.assertAlmostEqual((resized[2] - left) / (right - left),
                               (resized[3] - top) / (bottom - top), places=8)

        def equalize(dialog):
            dialog.accept()
            return dialog.DialogCode.Accepted if dialog.targets else dialog.DialogCode.Rejected

        with patch.object(PanelScaleDialog, "exec", equalize):
            window.actions["layout_equalize"].trigger()
        self.app.processEvents()
        current = window.page.layout_selection
        self.assertAlmostEqual(current.panels[0].box[2], current.panels[1].box[2], places=9)
        self.assertEqual(current.layout.panels, layout.panels)
        saved = self.folder / "stacked.alab"
        window.project.save(saved)
        self.assertEqual(json.loads(saved.read_text())["version"], 8)
        self.reopen(saved)
        window.open_sheet(ref)
        self.wait()
        self.assertEqual(window.project.layouts[0].arrangement, current.layout.arrangement)
        for extension in ("svg", "pdf", "png"):
            target = self.folder / f"stacked.{extension}"
            window.project.export_layout(window.project.layouts[0], target)
            self.assertGreater(target.stat().st_size, 1000)
        svg = ET.parse(self.folder / "stacked.svg")
        ids = [node.get("id") for node in svg.getroot() if node.tag == SVG + "g"]
        self.assertLess(ids.index("panel2"), ids.index("panel1"))

    def test_layout_double_click_changes_rotation_and_border_as_one_edit(self):
        import json
        from unittest.mock import patch

        from PySide6.QtCore import QPoint
        from PySide6.QtTest import QTest

        from analisi.layout_panels import panel_rectangle
        from analisi.presentation import Layout
        from trama_qt.layout_dialog import LayoutGraphDialog
        from trama_qt.layout_geometry_dialog import PanelPositionDialog

        self.open_example()
        window = self.window
        run = self.run_method("XY series", {"X": "Control", "Y columns": ["Treated"]})
        key = window.project.put_layout(Layout("Turned panel", 1, [run.reference]))
        ref = ("layout", key)
        window.open_sheet(ref)
        self.wait()
        controller = window.page.layout_selection
        canvas = controller.canvas
        left, top, right, bottom = panel_rectangle(controller.panels[0])
        x = round((left + right) / 2 / controller.page[0] * canvas.width())
        y = round((top + bottom) / 2 / controller.page[1] * canvas.height())

        def change(dialog):
            dialog.rotation.setCurrentIndex(dialog.rotation.findData(90))
            dialog.fields[2].setValue(dialog.fields[2].value() / 2)
            dialog.border_on.setChecked(True)
            dialog.border_color.setText("unrecognized")
            dialog.accept()
            self.assertIsNone(dialog.targets)
            self.assertFalse(dialog.problem.isHidden())
            dialog.border_color.setText("#128020")
            dialog.border_width.setValue(2.5)
            dialog.border_style.setCurrentIndex(dialog.border_style.findData("dashed"))
            dialog.accept()
            self.assertIsNotNone(dialog.targets)
            return dialog.DialogCode.Accepted

        with (patch.object(PanelPositionDialog, "exec", change),
              patch.object(LayoutGraphDialog, "exec", return_value=LayoutGraphDialog.EDIT_GEOMETRY)):
            QTest.mouseDClick(canvas, Qt.MouseButton.LeftButton, pos=QPoint(x, y))
        self.app.processEvents()
        arrangement = window.project.layouts[key].arrangement
        self.assertEqual(arrangement.rotations, ((0, 90),))
        self.assertEqual(arrangement.borders, ((0, 2.5, "#128020", "dashed"),))
        placed = window.page.layout_selection.panels[0]
        self.assertGreater(placed.box[0], left)
        self.assertLess(placed.box[1], top)
        self.assertGreaterEqual(placed.box[1], 0.)
        window.undo()
        self.assertFalse(window.project.layouts[key].arrangement.record())
        window.undo(redo=True)
        self.assertEqual(window.project.layouts[key].arrangement, arrangement)
        path = self.folder / "rotated.alab"
        window.project.save(path)
        self.assertEqual(json.loads(path.read_text())["version"], 9)
        self.reopen(path)
        window.open_sheet(ref)
        self.wait()
        self.assertEqual(window.project.layouts[key].arrangement, arrangement)

    def test_layout_crop_tab_trims_or_pads_and_survives_reopen(self):
        import json
        from unittest.mock import patch

        from PySide6.QtCore import QPoint
        from PySide6.QtTest import QTest

        from analisi.layout_panels import panel_rectangle
        from analisi.presentation import Layout
        from trama_qt.layout_dialog import LayoutGraphDialog
        from trama_qt.layout_geometry_dialog import PanelPositionDialog

        self.open_example()
        window = self.window
        run = self.run_method("XY series", {"X": "Control", "Y columns": ["Treated"]})
        key = window.project.put_layout(Layout("Cropped panel", 1, [run.reference]))
        ref = ("layout", key)
        window.open_sheet(ref)
        self.wait()
        selection = window.page.layout_selection
        source = selection.panels[0]
        left, top, right, bottom = panel_rectangle(source)
        canvas = selection.canvas
        x = round((left + right) / 2 / selection.page[0] * canvas.width())
        y = round((top + bottom) / 2 / selection.page[1] * canvas.height())

        def change(dialog):
            dialog.tabs.setCurrentIndex(1)
            cm_w = (right - left) * 2.54
            dialog.crop_fields[0].setValue(cm_w)
            dialog.accept()
            self.assertIsNone(dialog.targets)
            self.assertFalse(dialog.problem.isHidden())
            for field, value in zip(dialog.crop_fields, (1., .6, -1., 0.), strict=True):
                field.setValue(value)
            dialog.accept()
            self.assertIsNotNone(dialog.targets)
            return dialog.DialogCode.Accepted

        with (patch.object(PanelPositionDialog, "exec", change),
              patch.object(LayoutGraphDialog, "exec", return_value=LayoutGraphDialog.EDIT_GEOMETRY)):
            QTest.mouseDClick(canvas, Qt.MouseButton.LeftButton, pos=QPoint(x, y))
        self.app.processEvents()
        current = window.page.layout_selection.panels[0]
        current_left, current_top, current_right, current_bottom = panel_rectangle(current)
        self.assertEqual((current_left, current_top), (left, top))
        self.assertAlmostEqual(current_right, right)
        self.assertAlmostEqual((bottom - current_bottom) * 2.54, .6)
        arrangement = window.project.layouts[key].arrangement
        self.assertTrue(arrangement.crops)
        window.undo()
        self.assertFalse(window.project.layouts[key].arrangement.crops)
        window.undo(redo=True)
        self.assertEqual(window.project.layouts[key].arrangement, arrangement)
        path = self.folder / "cropped.alab"
        window.project.save(path)
        self.assertEqual(json.loads(path.read_text())["version"], 10)
        self.reopen(path)
        window.open_sheet(ref)
        self.wait()
        self.assertEqual(window.project.layouts[key].arrangement, arrangement)

    def test_layout_replace_graph_keeps_panel_style_and_round_trips(self):
        from unittest.mock import patch

        from PySide6.QtCore import QPoint
        from PySide6.QtTest import QTest

        from analisi import ttest_options as tt
        from analisi.layout_arrangement import PanelArrangement
        from analisi.layout_panels import panel_rectangle
        from analisi.paired_graphs import TTEST_DIFFERENCES, TTEST_ESTIMATION
        from analisi.presentation import Layout
        from trama_qt.layout_dialog import LayoutGraphDialog

        window = self.window
        frame = pd.DataFrame({"Subject": list("abcde"), "Control": [4., 7., 6., 8., 5.],
                              "Treated": [9., 7., 5., 3., 6.]})
        name, = window.project.add_tables({"groups": frame})
        window.show_sheet("data", name)
        first = self.run_method("XY series", {"X": "Control", "Y columns": ["Treated"]})
        window.show_sheet("data", "groups")
        other = self.run_method("t-test", {tt.INPUT: tt.COLUMNS, tt.FIRST: "Control", tt.SECOND: "Treated",
                                          "Design": "Paired", "Subject": "Subject",
                                          TTEST_ESTIMATION: True, TTEST_DIFFERENCES: True})
        arrangement = PanelArrangement(scales=((0, .55),), rotations=((0, 90),),
                                       crops=((0, .06, 0., -.03, 0.),),
                                       borders=((0, 2., "#1a7536", "dashed"),), layers=(1, 0))
        initial = Layout("Replace graph", 2, [first.reference, first.reference], arrangement=arrangement)
        ref = ("layout", window.project.put_layout(initial))
        window.open_sheet(ref)
        self.wait()
        selection = window.page.layout_selection
        source = selection.panels[0]
        self.assertTrue(window.navigator.dragEnabled())
        self.assertFalse(window.actions["place_layout_graph"].isEnabled())
        self.assertEqual(window.layout_drag_graph(("graph", 1)), other.uid)
        left, top, right, bottom = panel_rectangle(source)
        canvas = selection.canvas
        x = round((left + right) / 2 / selection.page[0] * canvas.width())
        y = round((top + bottom) / 2 / selection.page[1] * canvas.height())

        def choose(dialog):
            self.assertEqual(dialog.graphs.currentData(), first.reference)
            self.assertIsNotNone(dialog.preview.pixmap())
            self.assertTrue(dialog.geometry_button.isEnabled())
            choice = next(i for i in range(dialog.graphs.count()) if dialog.graphs.itemData(i) == other.reference)
            dialog.graphs.setCurrentIndex(choice)
            self.assertFalse(dialog.geometry_button.isEnabled())
            return dialog.DialogCode.Accepted

        with patch.object(LayoutGraphDialog, "exec", choose):
            QTest.mouseDClick(canvas, Qt.MouseButton.LeftButton, pos=QPoint(x, y))
        current = window.project.layouts[0]
        self.assertEqual(current.panels, [other.reference, first.reference])
        panel = window.page.layout_selection.panels[0]
        self.assertIs(panel.figure, other.result.figure)
        self.assertNotEqual(tuple(panel.size), tuple(source.size))
        for actual, old in zip(panel.box, source.box, strict=True):
            self.assertAlmostEqual(actual, old)
        self.assertEqual(panel.border, source.border)
        self.assertEqual(panel.angle, source.angle)
        self.assertEqual(current.arrangement.layers, arrangement.layers)
        for old, old_size, new, new_size in zip(source.crop, source.size * 2, panel.crop, panel.size * 2, strict=True):
            self.assertAlmostEqual(old * old_size * source.box[2], new * new_size * panel.box[2])

        window.undo()
        self.assertEqual(window.project.layouts[0], initial)
        window.undo(redo=True)
        self.assertEqual(window.project.layouts[0], current)
        path = self.folder / "reassigned.alab"
        window.project.save(path)
        self.reopen(path)
        window.open_sheet(ref)
        self.wait()
        self.assertEqual(window.project.layouts[0], current)
        selection = window.page.layout_selection
        reopened = selection.panels[0]
        self.assertEqual(tuple(reopened.size), tuple(panel.size))
        self.assertEqual(reopened.crop, panel.crop)
        selection.select((0,))
        window.arrange_layout_selection("lock")
        window._assign_layout_graph(0, 0, first.reference)
        self.assertEqual(window.project.layouts[0].panels, current.panels)
        self.assertFalse(window.actions["replace_layout_graph"].isEnabled())

    def test_layout_insert_graph_from_file_as_picture_or_editable_copy(self):
        from unittest.mock import patch

        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QFileDialog

        from analisi.presentation import Layout
        from trama_qt.layout_dialog import LayoutGraphDialog
        from trama_qt.project import Project

        path = self.folder / "other-project.alab"
        source = Project()
        source.add_tables({"Measurements": pd.DataFrame({"X": [1., 2., 3.], "Y": [3., 5., 7.]})})
        source.tables["Measurements"].analyses.append(("Linear regression", {"X": "X", "Y": "Y"}))
        source.save(path)
        original = path.read_bytes()
        window, project = self.window, self.window.project
        initial = Layout("Plate", 1, [None])
        key = project.put_layout(initial)
        window.open_sheet(("layout", key))
        self.wait()
        self.assertTrue(window.actions["place_layout_graph"].isEnabled())

        def choose(dialog):
            dialog.show()
            self.assertFalse(dialog.ok_button.isEnabled())
            dialog._browse()
            end = time.monotonic() + 10
            while not dialog.ok_button.isEnabled() and dialog.pending is not None and time.monotonic() < end:
                QTest.qWait(20)
            self.assertTrue(dialog.ok_button.isEnabled(), dialog.preview.text())
            self.assertIsNotNone(dialog.preview.pixmap())
            if editable:
                dialog.method.setCurrentIndex(dialog.method.findData("family"))
                self.assertTrue(dialog.prefix.isVisible())
                dialog.prefix.setText("Copy ")
            dialog.accept()
            return dialog.DialogCode.Accepted

        for editable in (False, True):
            with self.subTest(editable=editable), patch.object(QFileDialog, "getOpenFileName", return_value=(str(path), "")), \
                    patch.object(LayoutGraphDialog, "exec", choose):
                window.place_layout_graph()
                self.wait()
                received = project.layouts[key]
                if editable:
                    self.assertEqual(tuple(project.tables), ("Copy Measurements",))
                    self.assertEqual(received.panels, [("Copy Measurements", 0)])
                    self.assertIsNotNone(project.runs[0].result.figure)
                else:
                    self.assertEqual(len(project.tables), 0)
                    self.assertIsNotNone(received.arrangement.picture(0))
                self.assertEqual(len(window.sessions), 1)
                self.assertEqual(path.read_bytes(), original)
                window.undo()
                self.assertEqual(project.layouts[key], initial)
                self.assertEqual(len(project.tables), 0)
                self.assertEqual(len(project.runs), 0)
                window.undo(redo=True)
                self.assertEqual(project.layouts[key], received)
                if editable:
                    project.save(self.folder / "received.alab")
                    self.reopen(self.folder / "received.alab")
                    window.open_sheet(("layout", key))
                    self.wait()
                    self.assertEqual(window.project.layouts[key].panels, [("Copy Measurements", 0)])
                    self.assertIsNotNone(window.page.layout_selection.panels[0].figure)
                else:
                    window.undo()

    def test_layout_link_follows_edits_and_keeps_saved_art_when_source_moves(self):
        import json
        from unittest.mock import patch

        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QFileDialog

        from analisi.presentation import Layout
        from trama_qt.layout_dialog import LayoutGraphDialog
        from trama_qt.project import Project

        path, target = self.folder / "source.alab", self.folder / "plate.alab"
        source = Project()
        source.add_tables({"Measurements": pd.DataFrame({"X": [1., 2., 3.], "Y": [3., 5., 7.]})})
        source.tables["Measurements"].analyses.append(("Linear regression", {"X": "X", "Y": "Y"}))
        source.save(path)
        source.load(path)
        window, project = self.window, self.window.project
        base = Layout("Linked plate", 1, [None])
        ref = ("layout", project.put_layout(base))
        window.open_sheet(ref)

        def wait_until(predicate):
            end = time.monotonic() + 8
            while not predicate() and time.monotonic() < end:
                QTest.qWait(20)
            self.assertTrue(predicate())

        def choose(dialog):
            dialog.show()
            dialog._browse()
            wait_until(dialog.ok_button.isEnabled)
            dialog.method.setCurrentIndex(dialog.method.findData("live"))
            self.assertEqual(dialog.method.currentData(), "live")
            dialog.accept()
            return dialog.DialogCode.Accepted

        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(path), "")), \
                patch.object(LayoutGraphDialog, "exec", choose):
            window.place_layout_graph()
        linked = project.layouts[0]
        link = linked.graph_link(0)
        self.assertEqual(link.path, str(path))
        self.assertFalse(project.tables)
        self.assertFalse(project.runs)
        window.undo()
        self.assertEqual(project.layouts[0], base)
        window.undo(redo=True)
        self.assertEqual(project.layouts[0], linked)
        wait_until(lambda: project.linked_graph_views[link].stamp is not None)
        initial = project.layout_figures(linked)[0].axes[0].get_ylim()

        # A saved change on disk, then a different unsaved change in another tab.
        source.edit_cell("Measurements", 2, 1, "25")
        source.save(path)
        wait_until(lambda: project.layout_figures(linked)[0].axes[0].get_ylim()[1] > initial[1] + 10)
        disk_range = project.layout_figures(linked)[0].axes[0].get_ylim()[1]
        session = window.sessions.add(source)
        source.edit_cell("Measurements", 2, 1, "60")
        wait_until(lambda: project.layout_figures(linked)[0].axes[0].get_ylim()[1] > disk_range + 20)
        window.sessions.remove(session)
        wait_until(lambda: project.layout_figures(linked)[0].axes[0].get_ylim()[1] == disk_range)
        project.save(target)
        self.assertEqual(json.loads(target.read_text(encoding="utf-8"))["version"], 13)
        saved_picture = project._layouts_for_save()[0].arrangement.picture(0)

        moved = self.folder / "moved.alab"
        path.rename(moved)
        wait_until(lambda: project.linked_graph_views[link].error != "")
        self.assertIsNotNone(project.layout_figures(linked)[0])
        with self.assertRaises(ValueError):
            project.layout_panel_figures(linked)
        reopened = Project()
        reopened.load(target)
        self.assertEqual(reopened.layouts[0].graph_link(0), link)
        self.assertEqual(reopened.layouts[0].arrangement.picture(0), saved_picture)
        self.assertIsNotNone(reopened.layout_figures(reopened.layouts[0])[0])

        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(moved), "")), \
                patch.object(LayoutGraphDialog, "exec", choose):
            window.place_layout_graph(0)
        rebound = project.layouts[0].graph_link(0)
        self.assertEqual(rebound.path, str(moved))
        wait_until(lambda: project.linked_graph_views[rebound].stamp is not None)
        self.assertFalse(project.layout_link_issues(project.layouts[0]))

    def test_go_to_layout_origin_opens_the_exact_graph_and_keeps_layout(self):
        from unittest.mock import patch

        from matplotlib.figure import Figure
        from analisi.layout_arrangement import PanelArrangement
        from analisi.layout_picture import capture_picture
        from analisi.presentation import Layout
        from trama_qt.layout_dialog import LayoutGraphDialog
        from trama_qt.layout_transfer import make_graph_link
        from trama_qt.project import Project
        from trama_qt.strings import qt

        path = self.folder / "origin.alab"
        source = Project()
        source.add_tables({title: pd.DataFrame({"X": [1., 2., 3.], "Y": [3., 5., 7.]})
                           for title in ("First", "Selected")})
        for dataset in source.tables.values():
            dataset.analyses.append(("Linear regression", {"X": "X", "Y": "Y"}))
        source.save(path)
        source.load(path)
        original_bytes = path.read_bytes()
        link = make_graph_link(source, path, ("Selected", 0))
        picture = capture_picture(Figure())
        layout = Layout("Plate", 1, [None], arrangement=PanelArrangement(pictures=((0, *picture),)),
                        graph_links=((0, link),))
        window = self.window
        destination = window.sessions.active
        key = window.project.put_layout(layout)
        ref = ("layout", key)
        window.open_sheet(ref)
        command = window.actions["layout_go_origin"]
        self.assertFalse(command.isEnabled())
        window.page.layout_selection.select((0,))
        self.assertTrue(command.isEnabled())
        command.trigger()
        self.wait()
        active = window.sessions.active
        self.assertIsNot(active, destination)
        self.assertEqual(window.selected, ("graph", 1))
        self.assertEqual(window.project.runs[1].title, "Selected")

        self.assertTrue(window.switch_project(destination))
        self.assertEqual(window.selected, ref)
        self.assertEqual(window.project.layouts[key], layout)

        def follow(dialog):
            self.assertEqual(dialog.sources.currentText(), path.name)
            self.assertTrue(dialog.origin_button.isEnabled())
            self.assertTrue(dialog.ok_button.isDefault())
            dialog.origin_button.click()
            return dialog.result()

        with patch.object(LayoutGraphDialog, "exec", follow):
            window.place_layout_graph(0)
        self.assertIs(window.sessions.active, active)
        self.assertEqual(window.selected, ("graph", 1))
        self.assertEqual(len(window.sessions), 2)
        self.assertEqual(path.read_bytes(), original_bytes)

        window.switch_project(destination)
        window.sessions.remove(active)
        path.rename(self.folder / "moved.alab")
        window.page.layout_selection.select((0,))
        errors = []
        with patch.object(window, "error", side_effect=errors.append):
            command.trigger()
            self.wait()
        self.assertIn(qt("qt.layout_link_missing"), errors[0])
        self.assertIs(window.sessions.active, destination)
        self.assertEqual(window.selected, ref)
        self.assertEqual(window.project.layouts[key], layout)
        self.assertEqual(len(window.sessions), 1)

    def test_layout_view_rulers_grid_and_temporary_guides_follow_zoom_without_exporting(self):
        from PySide6.QtTest import QTest
        from analisi.figure_export import MM
        from analisi.presentation import Layout
        from trama_qt.layout_view import _marks

        window = self.window
        self.open_example()
        graph = self.run_method("Column graph", {"Variables": ["Control", "Treated"]})
        layout = Layout("Plate", 1, [graph.reference], "A4 portrait")
        key = window.project.put_layout(layout)
        project = window.project
        project.dirty = False
        self.assertFalse(window.actions["layout_rulers"].isEnabled())
        self.assertFalse(window.actions["layout_page_grid"].isEnabled())
        window.open_sheet(("layout", key))
        aids = window.page.layout_view
        self.assertTrue(window.actions["layout_rulers"].isEnabled())
        self.assertFalse(aids.top.isVisible())
        self.assertFalse(aids.overlay.isVisible())
        baseline = self.folder / "before.png"
        project.export_layout(layout, baseline)

        window.actions["layout_rulers"].trigger()
        window.actions["layout_page_grid"].trigger()
        self.app.processEvents()
        self.assertTrue(all(widget.isVisible() for widget in (aids.top, aids.left, aids.corner, aids.overlay)))
        self.assertTrue(aids.overlay.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents))
        self.assertAlmostEqual(aids.page_rect(aids.overlay).width(), aids.pixels_per_mm * 210, delta=3)
        at_fit = aids.pixels_per_mm

        aids.view.set_percent(200)
        self.app.processEvents()
        self.assertGreater(aids.pixels_per_mm, 1.8 * at_fit)
        self.assertAlmostEqual(aids.page_rect(aids.overlay).height(), aids.pixels_per_mm * 297, delta=3)
        vertical = aids.view.verticalScrollBar()
        self.assertGreater(vertical.maximum(), 0)
        original_page = aids.page_rect(aids.overlay)
        old_scroll = vertical.value()
        target_scroll = vertical.maximum() if old_scroll < vertical.maximum() else 0
        vertical.setValue(target_scroll)
        self.app.processEvents()
        scrolled = aids.page_rect(aids.overlay)
        self.assertAlmostEqual(scrolled.y() - original_page.y(), old_scroll - target_scroll)
        top, bottom = aids.visible_page(aids.overlay).top(), aids.visible_page(aids.overlay).bottom()
        for pixel, mm, _ in _marks(scrolled.y(), aids.pixels_per_mm, top, bottom):
            self.assertAlmostEqual(pixel, scrolled.y() + mm * aids.canvas.figure.dpi / aids.canvas.device_pixel_ratio / MM)

        before_artists = tuple(aids.canvas.figure.artists)
        window.actions["layout_page_grid"].trigger()
        self.assertFalse(aids.overlay.isVisible())
        point = aids.visible_page(aids.overlay).center().toPoint()
        target = aids.top.mapFromGlobal(aids.overlay.mapToGlobal(point))
        QTest.mousePress(aids.top, Qt.MouseButton.LeftButton, pos=aids.top.rect().center())
        QTest.mouseMove(aids.top, target)
        self.assertTrue(aids.overlay.isVisible())
        self.assertEqual(aids.overlay.guide, ("horizontal", aids.overlay.mapToGlobal(point)))
        self.assertEqual(tuple(aids.canvas.figure.artists), before_artists)
        saved = self.folder / "with-aids.png"
        project.export_layout(layout, saved)
        self.assertEqual(saved.read_bytes(), baseline.read_bytes())
        QTest.mouseRelease(aids.top, Qt.MouseButton.LeftButton, pos=target)
        self.assertIsNone(aids.overlay.guide)
        self.assertFalse(aids.overlay.isVisible())
        window.actions["layout_page_grid"].trigger()
        self.assertFalse(project.dirty)
        self.assertEqual(project.layouts[key], layout)

        window.open_sheet(("data", graph.title))
        self.assertFalse(window.actions["layout_page_grid"].isEnabled())
        window.open_sheet(("layout", key))
        self.app.processEvents()
        self.assertTrue(window.page.layout_view.top.isVisible())
        self.assertTrue(window.page.layout_view.overlay.lines)

    def test_layout_duplicate_and_center_use_the_selection_and_preserve_project_history(self):
        from PySide6.QtTest import QTest
        from analisi.layout_arrangement import PanelArrangement
        from analisi.layout_panels import enclosing_rectangle
        from analisi.presentation import Layout
        from trama_qt.project import Project

        window = self.window
        self.open_example()
        graph = self.run_method("Column graph", {"Variables": ["Control", "Treated"]})
        layout = Layout("Plate", 2, [graph.reference, None], "A4 landscape",
                        arrangement=PanelArrangement(locked=(1,), scales=((0, .6),)))
        key = window.project.put_layout(layout)
        ref = ("layout", key)
        window.open_sheet(ref)
        duplicate = window.actions["layout_duplicate"]
        center = window.actions["layout_center_page"]
        self.assertFalse(duplicate.isEnabled())
        self.assertTrue(center.isEnabled())

        controller = window.page.layout_selection
        locked = enclosing_rectangle(controller.panels, (1,))
        center.trigger()
        controller = window.page.layout_selection
        left, top, right, bottom = enclosing_rectangle(controller.panels, (0,))
        self.assertAlmostEqual(left + right, controller.page[0])
        self.assertAlmostEqual(top + bottom, controller.page[1])
        self.assertEqual(enclosing_rectangle(controller.panels, (1,)), locked)
        centered = window.project.layouts[key]

        controller.select((1,))
        self.assertFalse(center.isEnabled())
        controller.select((0,))
        controller.canvas.setFocus()
        QTest.keyClick(controller.canvas, Qt.Key.Key_D, Qt.KeyboardModifier.ControlModifier)
        after = window.project.layouts[key]
        self.assertEqual(after.panels, [graph.reference, None, graph.reference])
        self.assertEqual(window.page.layout_selection.selected, {2})
        self.assertEqual(len(window.project.runs), 1)
        window.undo()
        self.assertEqual(window.project.layouts[key], centered)
        window.undo()
        self.assertEqual(window.project.layouts[key], layout)
        window.undo(redo=True)
        window.undo(redo=True)
        self.assertEqual(window.project.layouts[key], after)
        path = self.folder / "duplicated-layout.alab"
        window.project.save(path)
        restored = Project()
        restored.load(path)
        self.assertEqual(restored.layouts[key], after)

    def test_layout_panel_background_menu_persists_and_undoes_without_changing_source(self):
        import json
        from unittest.mock import patch

        from analisi.layout_arrangement import PanelArrangement
        from analisi.layout_picture import capture_picture
        from analisi.presentation import Layout
        from trama_qt.layout_dialog import LayoutGraphDialog
        from trama_qt.project import Project

        window = self.window
        self.open_example()
        graph = self.run_method("Column graph", {"Variables": ["Control", "Treated"]})
        picture = capture_picture(graph.result.figure)
        patches = [graph.result.figure.patch, *(axis.patch for axis in graph.result.figure.axes)]
        backgrounds = [(patch.get_visible(), patch.get_facecolor()) for patch in patches]
        layout = Layout("Plate", 2, [graph.reference, None],
                        arrangement=PanelArrangement(pictures=((1, *picture),)))
        key = window.project.put_layout(layout)
        window.open_sheet(("layout", key))

        action = window.actions["layout_clear_background"]
        self.assertFalse(action.isEnabled())
        window.page.layout_selection.select((1,))
        self.assertFalse(action.isEnabled())
        window.page.layout_selection.select((0,))
        self.assertTrue(action.isEnabled())
        action.trigger()
        self.assertTrue(action.isChecked())
        self.assertEqual(window.project.layouts[key].arrangement.clear_backgrounds, (0,))
        self.assertEqual([(patch.get_visible(), patch.get_facecolor()) for patch in patches], backgrounds)
        window.undo()
        self.assertFalse(window.project.layouts[key].arrangement.clear_backgrounds)
        window.undo(redo=True)
        self.assertEqual(window.project.layouts[key].arrangement.clear_backgrounds, (0,))
        output = self.folder / "clear-background.alab"
        window.project.save(output)
        record = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(record["version"], 14)
        restored = Project()
        restored.load(output)
        self.assertEqual(restored.layouts[key].arrangement.clear_backgrounds, (0,))
        with patch.object(LayoutGraphDialog, "exec", return_value=LayoutGraphDialog.DialogCode.Accepted):
            window.place_layout_graph(0)
        self.assertEqual(window.project.layouts[key].arrangement.clear_backgrounds, (0,))
        window._assign_layout_graph(key, 0, None)
        self.assertFalse(window.project.layouts[key].arrangement.clear_backgrounds)
        self.assertEqual(window.project.layouts[key].empty_panels, (0,))
        self.assertEqual(window.project.layouts[key].arrangement.picture(1), picture)

    def test_linked_panel_remembers_opaque_and_transparent_drawings_offline(self):
        from matplotlib.figure import Figure
        from analisi.layout_arrangement import PanelArrangement
        from analisi.layout_graph_link import LayoutGraphLink
        from analisi.layout_picture import capture_picture
        from analisi.presentation import Layout
        from trama_qt.live_layout import LinkedGraphView
        from trama_qt.project import Project

        figure = Figure(facecolor="#704020")
        picture = capture_picture(figure)
        link = LayoutGraphLink(str(self.folder / "outside.alab"), "Data", 0, "Linear regression")
        layout = Layout("Plate", 2, [None, None],
                        arrangement=PanelArrangement(pictures=((0, *picture), (1, *picture))),
                        graph_links=((0, link), (1, link)))
        window = self.window
        key = window.project.put_layout(layout)
        window.project.set_linked_graph_views({link: LinkedGraphView(figure=figure)})
        window.open_sheet(("layout", key))
        window.page.layout_selection.select((1,))
        window.actions["layout_clear_background"].trigger()
        updated = window.project.layouts[key]
        self.assertEqual(updated.arrangement.clear_backgrounds, (1,))
        self.assertEqual(updated.arrangement.picture(0), picture)
        self.assertNotEqual(updated.arrangement.picture(1), picture)
        self.assertEqual([link for _, link in updated.graph_links], [link] * 2)

        path = self.folder / "transparency-link.alab"
        window.project.save(path)
        restored = Project()
        restored.load(path)
        opaque, clear = restored.layout_figures(restored.layouts[key])
        self.assertEqual(tuple(opaque.axes[0].images[0].get_array()[0, 0]), (112, 64, 32))
        self.assertEqual(clear.axes[0].images[0].get_array()[0, 0, 3], 0)
        self.assertTrue(figure.patch.get_visible())

    def test_layout_clear_graph_retains_placeholder_until_refilled(self):
        from dataclasses import replace
        import json
        import xml.etree.ElementTree as ET
        from unittest.mock import patch

        from analisi.data import load_workspace
        from analisi.layout_arrangement import PanelArrangement
        from analisi.layout_panels import panel_rectangle
        from analisi.layout_svg import SVG
        from analisi.presentation import Layout
        from trama_qt.layout_dialog import LayoutGraphDialog
        from trama_qt.strings import qt

        window = self.window
        self.open_example()
        graph = self.run_method("Column graph", {"Variables": ["Control", "Treated"]})
        arrangement = PanelArrangement(offsets=((0, .04, .02),), scales=((0, .7),), rotations=((0, 90),),
                                       crops=((0, .08, 0., -.03, 0.),), borders=((0, 2, "#126736", "dashed"),),
                                       groups=((0, 1),), layers=(1, 0))
        initial = Layout("Clear a graph", 2, [graph.reference, graph.reference], arrangement=arrangement)
        key = window.project.put_layout(initial)
        ref = ("layout", key)
        window.open_sheet(ref)
        self.wait()
        before = window.page.layout_selection.panels[0]

        def choose(dialog):
            self.assertEqual(dialog.graphs.currentData(), graph.reference)
            self.assertEqual(dialog.graphs.itemText(0), qt("qt.layout_no_assigned_graph"))
            dialog.graphs.setCurrentIndex(0)
            self.assertEqual(dialog.preview.text(), qt("qt.layout_clear_preview"))
            return dialog.DialogCode.Accepted

        with patch.object(LayoutGraphDialog, "exec", choose):
            window.place_layout_graph(0)
        cleared = window.project.layouts[key]
        self.assertEqual(cleared.panels, [None, graph.reference])
        self.assertEqual(replace(cleared.arrangement, empty_sizes=()), arrangement)
        self.assertIsNotNone(graph.result.figure)
        selection = window.page.layout_selection
        self.assertIsNone(selection.panels[0].figure)
        self.assertEqual(panel_rectangle(selection.panels[0]), panel_rectangle(before))
        self.assertEqual(selection.selected, {0, 1})
        self.assertTrue(window.actions["place_layout_graph"].isEnabled())

        window.undo()
        self.assertEqual(window.project.layouts[key], initial)
        window.undo(redo=True)
        self.assertEqual(window.project.layouts[key], cleared)
        path = self.folder / "empty-size.alab"
        window.project.save(path)
        native = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(native["version"], 11)
        native["version"] = 10
        old = self.folder / "invalid-empty-size.alab"
        old.write_text(json.dumps(native), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "require project format version 11"):
            load_workspace(old)
        self.reopen(path)
        window.open_sheet(ref)
        self.wait()
        self.assertEqual(window.project.layouts[key], cleared)
        self.assertEqual(panel_rectangle(window.page.layout_selection.panels[0]), panel_rectangle(before))
        svg = self.folder / "empty-size.svg"
        window.project.export_layout(cleared, svg)
        drawing = ET.parse(svg)
        self.assertIsNone(drawing.find(f".//{SVG}g[@id='panel1']"))
        self.assertIsNotNone(drawing.find(f".//{SVG}g[@id='panel2']"))

        window._assign_layout_graph(key, 0, graph.reference)
        self.assertEqual(window.project.layouts[key].panels, initial.panels)
        self.assertFalse(window.project.layouts[key].arrangement.empty_sizes)
        filled = window.page.layout_selection.panels[0]
        self.assertAlmostEqual(filled.box[0], before.box[0])
        self.assertAlmostEqual(filled.box[1], before.box[1])
        for old_crop, old_size, new_crop, new_size in zip(before.crop, before.size * 2, filled.crop, filled.size * 2,
                                                           strict=True):
            self.assertAlmostEqual(old_crop * old_size * before.box[2], new_crop * new_size * filled.box[2])

    def test_layout_picture_has_no_graph_dependency_after_save(self):
        import json
        import xml.etree.ElementTree as ET
        from unittest.mock import patch

        from pypdfium2 import PdfDocument

        from analisi.data import load_workspace
        from analisi.layout_panels import panel_rectangle
        from analisi.layout_svg import SVG
        from analisi.presentation import Layout
        from trama_qt.layout_dialog import LayoutGraphDialog
        from trama_qt.layout_geometry_dialog import PanelPositionDialog

        window = self.window
        self.open_example()
        graph = self.run_method("XY series", {"X": "Control", "Y columns": ["Treated"]})
        graph.result.figure.axes[0].set_title("Original picture content")
        ref = ("layout", window.project.put_layout(Layout("Picture and source", 2, [graph.reference] * 2)))
        window.open_sheet(ref)
        self.wait()
        window.page.layout_selection.select((0,))
        bounds = panel_rectangle(window.page.layout_selection.panels[0])

        def capture(dialog):
            self.assertEqual(dialog.graphs.currentData(), graph.reference)
            self.assertTrue(dialog.embed.isEnabled())
            dialog.embed.setChecked(True)
            return dialog.DialogCode.Accepted

        with patch.object(LayoutGraphDialog, "exec", capture):
            window.actions["replace_layout_graph"].trigger()
        candidate = window.project.layouts[0]
        self.assertEqual(candidate.panels, [None, graph.reference])
        self.assertFalse(candidate.empty_panels)
        self.assertEqual(window.project.layout_runs(candidate), [graph])
        for actual, expected in zip(panel_rectangle(window.page.layout_selection.panels[0]), bounds, strict=True):
            self.assertAlmostEqual(actual, expected, places=6)
        before = candidate.arrangement.picture(0)
        window.undo()
        self.assertEqual(window.project.layouts[0].panels, [graph.reference, graph.reference])
        window.undo(redo=True)
        self.assertEqual(window.project.layouts[0], candidate)

        def resize(dialog):
            self.assertTrue(dialog.proportions.isChecked())
            dialog.proportions.setChecked(False)
            dialog.dimensions[1].setValue(dialog.dimensions[1].value() * .75)
            dialog.rotation.setValue(20)
            dialog.accept()
            self.assertIsNotNone(dialog.targets)
            return dialog.DialogCode.Accepted

        window.page.layout_selection.select((0,))
        with patch.object(PanelPositionDialog, "exec", resize):
            window.actions["layout_position"].trigger()
        resized = window.project.layouts[0]
        self.assertEqual(resized.arrangement.rotations, ((0, 20),))
        after = resized.arrangement.picture(0)
        self.assertEqual(after[2], before[2])
        self.assertAlmostEqual(after[0], before[0])
        self.assertAlmostEqual(after[1], .75 * before[1], places=2)
        graph.result.figure.axes[0].set_title("Only the live graph changes")
        for suffix in ("pdf", "svg", "png", "tiff"):
            target = self.folder / f"picture.{suffix}"
            window.project.export_layout(resized, target)
            self.assertGreater(target.stat().st_size, 1000)
        svg = ET.parse(self.folder / "picture.svg")
        self.assertIsNotNone(svg.find(f".//{SVG}g[@id='panel1']//{SVG}image"))
        with PdfDocument(self.folder / "picture.pdf") as document:
            page = document[0]
            try:
                text_page = page.get_textpage()
                try:
                    self.assertIn("Only the live graph changes", text_page.get_text_range())
                    self.assertIn("Original picture content", text_page.get_text_range())
                finally:
                    text_page.close()
            finally:
                page.close()
        path = self.folder / "picture.alab"
        window.project.save(path)
        record = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(record["version"], 12)
        record["version"] = 11
        old = self.folder / "invalid-picture.alab"
        old.write_text(json.dumps(record), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "require project format version 12"):
            load_workspace(old)
        self.reopen(path)
        window.open_sheet(ref)
        self.wait()
        self.assertEqual(window.project.layouts[0], resized)
        self.assertIsNot(window.page.layout_selection.panels[0].figure, window.project.runs[0].result.figure)
        boxes = tuple(map(panel_rectangle, window.page.layout_selection.panels))

        def clear_picture(dialog):
            self.assertEqual(dialog.graphs.currentData(), LayoutGraphDialog.CURRENT_PICTURE)
            dialog.graphs.setCurrentIndex(0)
            return dialog.DialogCode.Accepted

        with patch.object(LayoutGraphDialog, "exec", clear_picture):
            window.place_layout_graph(0)
        cleared = window.project.layouts[0]
        self.assertEqual(cleared.empty_panels, (0,))
        self.assertIsNone(cleared.arrangement.picture(0))
        self.assertEqual(tuple(map(panel_rectangle, window.page.layout_selection.panels)), boxes)
        window.undo()
        self.assertEqual(window.project.layouts[0], resized)

    def test_layout_panel_arrangement_undo_and_exports(self):
        from unittest.mock import patch
        from analisi.presentation import Layout
        from trama_qt.gallery_catalog import describe
        from trama_qt.gallery_thumbs import render
        from trama_qt.layout_dialog import LayoutDialog

        window = self.window
        self.open_example()
        first = self.run_method("Column graph", {"Variables": ["Control", "Treated"]})
        window.show_sheet("data", "groups")
        second = self.run_method("Box / violin plot", {"Variables": ["Control", "Treated"]})
        second.result.figure.set_size_inches(4, 6, forward=False)
        original = Layout("Panel layout", 2, [first.reference, second.reference, second.reference, first.reference])
        ref = ("layout", window.project.put_layout(original))
        window.open_sheet(ref)
        self.wait()
        before = describe(window.project, ref).sig

        def edit(dialog):
            dialog.resize(480, 490)
            dialog.show()
            self.app.processEvents()
            for field, mode in ((dialog.panel_size, "both"), (dialog.axis_alignment, "both")):
                self.assertTrue(field.isVisible())
                self.assertLessEqual(field.mapTo(dialog, field.rect().bottomRight()).x(), dialog.width())
                field.setCurrentIndex(field.findData(mode))
            dialog.accept()
            self.assertIsNotNone(dialog.result)
            return LayoutDialog.DialogCode.Accepted

        with patch.object(LayoutDialog, "exec", edit):
            window.actions["edit_layout"].trigger()
        layout = window.project.layouts[0]
        self.assertEqual((layout.panel_size, layout.axis_alignment), ("both", "both"))
        entry = describe(window.project, ref)
        self.assertNotEqual(entry.sig, before)
        thumbnail = render(entry, window.project, (160, 120))
        while True:
            try:
                next(thumbnail)
            except StopIteration as finished:
                self.assertFalse(finished.value.isNull())
                break

        figure = window.layout_figure
        self.assertEqual(len(figure.axes), 4)
        self.assertEqual(len({tuple(round(value, 8) for value in axis.get_position().size) for axis in figure.axes}), 1)
        window.actions["undo"].trigger()
        self.assertEqual(window.project.layouts[0], original)
        window.actions["redo"].trigger()
        self.assertEqual(window.project.layouts[0], layout)

        path = self.folder / "arranged.alab"
        window.project.save(path)
        self.reopen(path)
        window.open_sheet(ref)
        self.wait()
        self.assertEqual(window.project.layouts[0], layout)
        for kind in ("svg", "pdf", "png", "tiff"):
            target = self.folder / f"arranged.{kind}"
            window.project.export_layout(layout, target)
            self.assertGreater(target.stat().st_size, 1000)
        self.assertNotIn("<image", (self.folder / "arranged.svg").read_text(encoding="utf-8"))

    def test_edit_menu_keeps_values_only_for_the_active_calculated_column(self):
        from PySide6.QtCore import QItemSelectionModel

        window = self.window
        title = window.project.add_tables({"Study": pd.DataFrame({
            "Dose": [2, 4], "Result": [None, None], "Next": [None, None],
        })})[0]
        dataset = window.project.tables[title]
        dataset.set_worksheet_formula(1, "=Dose * 2")
        dataset.set_worksheet_formula(2, "=Result + 1")
        window.open_sheet(("data", title))
        action = window.actions["freeze_formula"]
        self.assertIn(action, window.command_menus["Edit"].actions())
        sheet = window.sheet
        sheet.setCurrentIndex(sheet.model().index(0, 0))
        self.assertFalse(action.isEnabled())
        sheet.selectionModel().setCurrentIndex(sheet.model().index(0, 1), QItemSelectionModel.SelectionFlag.NoUpdate)
        self.assertTrue(action.isEnabled())
        window.edit_formula()
        self.assertFalse(action.isEnabled())
        window._close_formula_editor()
        self.assertTrue(action.isEnabled())
        action.trigger()
        self.assertEqual(dataset.raw["Result"].tolist(), [4, 8])
        self.assertEqual(list(dataset.formulas), ["Next"])
        self.assertEqual(dataset.frame()["Next"].tolist(), [5, 9])
        self.assertFalse(action.isEnabled())
        window.undo()
        self.assertIn("Result", dataset.formulas)
        window.undo(redo=True)
        self.assertEqual(dataset.raw["Result"].tolist(), [4, 8])
        window.actions["sheet_freeze"].trigger()
        window.sheet.setCurrentIndex(window.sheet.model().index(0, 2))
        self.assertFalse(action.isEnabled())

    def test_keep_calculated_values_targets_the_clicked_heading_and_supports_undo(self):
        from PySide6.QtCore import QPoint, QTimer
        from PySide6.QtWidgets import QMenu
        from analisi.i18n import tr

        window = self.window
        title = window.project.add_tables({"Study": pd.DataFrame({"Dose": [2, 4], "Result": [None, None]})})[0]
        dataset = window.project.tables[title]
        dataset.set_worksheet_formula(1, "=Dose * 2")
        window.open_sheet(("data", title))
        view = window.sheet
        view.setCurrentIndex(view.model().index(0, 0))
        heading = view.horizontalHeader()
        popup = []

        def close_menu():
            menu = next((child for child in view.findChildren(QMenu) if child.isVisible()), None)
            if menu is not None:
                popup.extend(menu.actions())
                menu.close()

        timer = QTimer(heading)
        timer.setSingleShot(True)
        timer.timeout.connect(close_menu)
        timer.start(10)
        heading.customContextMenuRequested.emit(QPoint(heading.sectionViewportPosition(1) + 10, 4))
        timer.stop()
        freeze = next((action for action in popup if action.text() == tr("worksheet.formula.freeze")), None)
        self.assertIsNotNone(freeze)
        freeze.trigger()
        self.assertEqual(dataset.formulas, {})
        self.assertEqual(dataset.raw["Result"].tolist(), [4, 8])
        window.undo()
        self.assertIn("Result", dataset.formulas)
        self.assertNotIn("Result", dataset.raw)
        window.undo(redo=True)
        self.assertEqual(dataset.raw["Result"].tolist(), [4, 8])

    def test_insert_delete_rename_and_exclude(self):
        window = self.window
        self.open_example()
        window.sheet.setCurrentIndex(window.sheet.model().index(0, 0))
        window.insert_row()
        self.assertEqual(len(window.project.tables["groups"].raw), 6)
        window.sheet.setCurrentIndex(window.sheet.model().index(0, 0))
        window.delete_rows()
        self.assertEqual(len(window.project.tables["groups"].raw), 5)
        window.sheet.setCurrentIndex(window.sheet.model().index(2, 1))
        window.toggle_exclusion()
        self.assertIn((2, 1), window.project.tables["groups"].excluded)
        window.project.rename_column("groups", 1, "Drug")
        self.assertEqual(list(window.project.tables["groups"].raw.columns), ["Control", "Drug"])

    def test_formula_colours_match_inputs_in_expression_headers_and_frozen_cells(self):
        from trama_qt import theme
        from trama_qt.frozen_panes import FrozenPanes
        from PySide6.QtTest import QTest

        window = self.window
        window.resize(1440, 900)
        title, = window.project.add_tables({"Study": pd.DataFrame({
            "Unit": ["a", "b"], "East": [2, 4], "North": [6, 8], "🧪 value": [1, 3]})})
        window.open_sheet(("data", title))
        grid = window.sheet
        grid.setCurrentIndex(grid.model().index(0, 4))
        QTest.keyClick(grid, Qt.Key.Key_Equal)
        panel = window.formula_editor
        self.assertIsNotNone(panel)
        text = "=COL('🧪 value') + c + (\n b + c)"
        panel.expression.setPlainText(text)
        self.app.processEvents()
        self.assertEqual(grid.formula_columns, (3, 2, 1))
        self.assertEqual(grid.formula_target, 4)
        selections = panel.expression.extraSelections()
        self.assertEqual([s.cursor.selectedText() for s in selections], ["'🧪 value'", "c", "b", "c"])
        self.assertEqual([s.format.foreground().color() for s in selections],
                         [theme.formula_reference_color(i) for i in (0, 1, 2, 1)])
        self.assertEqual(panel.expression.toPlainText(), text)
        self.assertFalse(window.project.tables[title].formulas)
        FrozenPanes(grid).set(1, 2)
        self.app.processEvents()
        frozen = grid.frozen_panes.pane_for(grid.model().index(0, 1))
        self.assertIsNotNone(frozen)
        self.assertEqual(frozen.formula_columns, grid.formula_columns)
        self.assertEqual(frozen.formula_target, grid.formula_target)
        for view, column, slot in ((grid, 2, 1), (frozen, 1, 2)):
            viewport = view.viewport()
            image = viewport.grab().toImage()
            left = round((view.columnViewportPosition(column) + 1) * image.devicePixelRatio())
            pixels = {image.pixelColor(left, y).name() for y in range(min(viewport.height(), 18))}
            ink = theme.formula_reference_color(slot).name()
            self.assertIn(ink, pixels)
            heading = view.horizontalHeader()
            header_image = heading.viewport().grab().toImage()
            middle = heading.sectionViewportPosition(column) + heading.sectionSize(column) // 2
            x = round(middle * header_image.devicePixelRatio())
            self.assertEqual(header_image.pixelColor(x, header_image.height() - 2).name(), ink)
        panel.expression.setPlainText("=b +")
        self.assertEqual(grid.formula_columns, (1,))
        panel.expression.setPlainText("""=IF(Unit = "b", b, b)""")
        self.assertEqual([s.cursor.selectedText() for s in panel.expression.extraSelections()], ["Unit", "b", "b"])
        panel.expression.setPlainText("""=IF(Unit = "b", COL('East'), INFO('East'))""")
        self.assertEqual([s.cursor.selectedText() for s in panel.expression.extraSelections()], ["Unit", "'East'"])
        panel.expression.setPlainText("=b + 'North")
        self.assertEqual([s.cursor.selectedText() for s in panel.expression.extraSelections()], ["b"])
        panel.cancel_button.click()
        self.assertEqual(grid.formula_columns, ())
        self.assertIsNone(grid.formula_target)
        self.assertIsNone(frozen.formula_target)

    def test_formula_columns_and_cell_editing(self):
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication as _App
        window = self.window
        self.open_example()
        self.assertTrue(window.actions["formula"].isEnabled())

        window.actions["formula"].trigger()
        panel = window.formula_editor
        self.assertTrue(window.sheet.isVisible())
        self.assertTrue(panel.isVisible())
        panel.name.setText("Double")
        panel.expression.setPlainText("=Control *")
        panel.apply_button.click()
        self.assertTrue(panel.problem.text())
        self.assertIs(window.formula_editor, panel)
        panel.expression.setPlainText("=Control * 2")
        self.assertEqual(window.sheet.formula_columns, (0,))
        panel.apply_button.click()
        self.assertIsNone(window.formula_editor)
        self.assertEqual(window.sheet.formula_columns, ())
        dataset = window.project.tables["groups"]
        self.assertEqual(dataset.formulas, {"Double": "=Control * 2"})
        self.assertAlmostEqual(dataset.frame()["Double"].iloc[0], 8.2)

        # A double click on the calculated column's header opens its formula to change.
        window.rename_column(2)
        panel = window.formula_editor
        self.assertEqual((panel.name.text(), panel.expression.toPlainText()), ("Double", "=Control * 2"))
        panel.expression.setPlainText("=Control * 3")
        panel.apply_button.click()
        self.assertAlmostEqual(window.project.tables["groups"].frame()["Double"].iloc[0], 12.3)
        window.undo()
        self.assertEqual(window.project.tables["groups"].formulas["Double"], "=Control * 2")

        # F2, a value and Enter write the cell and move down one row.
        sheet = window.sheet
        sheet.setFocus()
        sheet.setCurrentIndex(sheet.model().index(0, 0))
        QTest.keyClick(sheet, Qt.Key.Key_F2)
        editor = _App.focusWidget()
        editor.setText("9")
        QTest.keyClick(editor, Qt.Key.Key_Return)
        self.app.processEvents()
        self.wait()
        self.assertAlmostEqual(window.project.tables["groups"].raw.iloc[0, 0], 9.0)
        self.assertEqual(window.sheet.currentIndex().row(), 1)

    def test_formula_confirmation_evaluates_once_before_refresh_and_keeps_bad_draft(self):
        from unittest.mock import patch
        from analisi import data

        window = self.window
        self.open_example()
        dataset = window.project.tables["groups"]
        window.edit_formula("Derived")
        panel = window.formula_editor
        panel.expression.setPlainText('=COL("Missing") * 2')
        panel.apply_button.click()
        self.assertIs(window.formula_editor, panel)
        self.assertTrue(panel.problem.text())
        self.assertNotIn("Derived", dataset.formulas)

        panel.expression.setPlainText("=Control * 2")
        with patch.object(data, "formula", wraps=data.formula) as evaluate, patch.object(window, "reshow"):
            panel.apply_button.click()
        self.assertEqual(evaluate.call_count, 1)
        self.assertIsNone(window.formula_editor)
        self.assertAlmostEqual(dataset.frame()["Derived"].iloc[0], 8.2)
        window.undo()
        self.assertNotIn("Derived", dataset.formulas)
        window.undo(redo=True)
        self.assertEqual(dataset.formulas["Derived"], "=Control * 2")

    def test_formula_action_and_equals_commit_letters_in_the_selected_variable(self):
        from PySide6.QtTest import QTest

        window = self.window
        title, = window.project.add_tables({"Study": pd.DataFrame({
            "Denominator": [4., 5.], "Numerator": [12., 20.], "Ratio": [None, None]})})
        window.open_sheet(("data", title))
        data = window.project.tables[title]
        window.sheet.setCurrentIndex(window.sheet.model().index(0, 2))
        window.actions["formula"].trigger()
        panel = window.formula_editor
        self.assertEqual(panel.column, 2)
        self.app.processEvents()
        panel.expression.setPlainText("=B /")
        QTest.keyClick(panel.expression, Qt.Key.Key_Return)
        self.assertIs(window.formula_editor, panel)
        self.assertTrue(panel.problem.isVisible())
        self.assertFalse(data.formulas)
        panel.expression.setPlainText("=(B")
        panel.expression.moveCursor(panel.expression.textCursor().MoveOperation.End)
        QTest.keyClick(panel.expression, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
        QTest.keyClicks(panel.expression, "/ A)")
        self.assertIn("\n", panel.expression.toPlainText())
        QTest.keyClick(panel.expression, Qt.Key.Key_Enter, Qt.KeyboardModifier.KeypadModifier)
        self.assertIsNone(window.formula_editor)
        self.assertEqual(data.frame()["Ratio"].tolist(), [3., 4.])

        # Editing the same formula through the heading uses the same letter binding.
        window.rename_column(2)
        panel = window.formula_editor
        panel.expression.setPlainText("=A + B")
        self.assertEqual(window.sheet.formula_columns, (0, 1))
        QTest.keyClick(panel.expression, Qt.Key.Key_Return)
        self.assertEqual(data.frame()["Ratio"].tolist(), [16., 25.])
        window.undo()
        self.assertEqual(data.frame()["Ratio"].tolist(), [3., 4.])

    def test_formula_enter_on_manual_values_requires_a_separate_button_confirmation(self):
        from PySide6.QtTest import QTest

        window = self.window
        title, = window.project.add_tables({"Study": pd.DataFrame({"Mass": [2., 4.], "Output": [9., 7.]})})
        window.open_sheet(("data", title))
        window.activateWindow()
        self.app.processEvents()
        window.sheet.setCurrentIndex(window.sheet.model().index(0, 1))
        QTest.keyClick(window.sheet, Qt.Key.Key_Equal)
        panel = window.formula_editor
        panel.expression.setPlainText("=A * 3")
        QTest.keyClick(panel.expression, Qt.Key.Key_Return)
        self.assertIs(window.formula_editor, panel)
        self.assertIs(self.app.focusWidget(), panel.apply_button)
        data = window.project.tables[title]
        self.assertEqual(data.raw["Output"].tolist(), [9., 7.])
        QTest.keyClick(panel.apply_button, Qt.Key.Key_Return)
        self.assertIsNone(window.formula_editor)
        self.assertEqual(data.frame()["Output"].tolist(), [6., 12.])
        window.undo()
        self.assertEqual(data.raw["Output"].tolist(), [9., 7.])

    def test_new_formula_can_be_entered_without_naming_or_overwriting_a_variable(self):
        from PySide6.QtTest import QTest

        window = self.window
        title, = window.project.add_tables({"Study": pd.DataFrame({
            "Column 4": [3., 1.], "East": [0., 1.], "North": [0., 2.]})})
        window.open_sheet(("data", title))
        window.activateWindow()
        self.app.processEvents()
        data = window.project.tables[title]
        window.sheet.setCurrentIndex(window.sheet.model().index(0, 3))
        QTest.keyClick(window.sheet, Qt.Key.Key_Equal)
        panel = window.formula_editor
        self.assertIs(panel.focusWidget(), panel.expression)
        self.assertEqual(panel.name.text(), "")
        default = panel.name.placeholderText()
        self.assertNotIn(default, data.columns)
        self.assertTrue(default.startswith("Column 4"))
        QTest.keyClicks(panel.expression, "d+b")
        QTest.keyClick(panel.expression, Qt.Key.Key_Return)
        self.assertIs(window.formula_editor, panel)
        self.assertTrue(panel.problem.isVisible())
        self.assertFalse(data.formulas)
        panel.expression.selectAll()
        QTest.keyClicks(panel.expression, "b+c")
        QTest.keyClick(panel.expression, Qt.Key.Key_Return)
        self.assertIsNone(window.formula_editor)
        self.assertEqual(data.frame()[default].tolist(), [0., 3.])
        self.assertEqual(data.raw["Column 4"].tolist(), [3., 1.])
        window.undo()
        self.assertNotIn(default, data.columns)
        window.undo(redo=True)
        path = self.folder / "automatic-formula.alab"
        window.project.save(path)
        self.reopen(path)
        self.assertEqual(window.project.tables[title].frame()[default].tolist(), [0., 3.])

    def test_equals_in_the_append_column_opens_a_named_formula_without_writing_a_cell(self):
        from PySide6.QtTest import QTest

        window = self.window
        title, = window.project.add_tables({"Study": pd.DataFrame({"Dose": [3., 4.], "A": [2., 5.]})})
        window.open_sheet(("data", title))
        data = window.project.tables[title]
        window.sheet.setCurrentIndex(window.sheet.model().index(0, 2))
        QTest.keyClick(window.sheet, Qt.Key.Key_Equal)
        panel = window.formula_editor
        self.assertIsNotNone(panel)
        self.assertEqual(data.columns, ("Dose", "A"))
        panel.name.setText("Squared")
        QTest.keyClick(panel.name, Qt.Key.Key_Return)
        self.assertIs(panel.focusWidget(), panel.expression)
        panel.expression.setPlainText("=A * B")
        self.assertEqual(window.sheet.formula_columns, (1,))  # A is a name, B is its worksheet letter.
        QTest.keyClick(panel.expression, Qt.Key.Key_Return)
        self.assertEqual(data.frame()["Squared"].tolist(), [4., 25.])
        window.undo()
        self.assertEqual(data.columns, ("Dose", "A"))

    def test_append_variables_after_calculated_columns_by_typing_and_pasting(self):
        from PySide6.QtTest import QTest
        from analisi.worksheet_column_identity import current_ids
        from trama_qt.project import Project

        window = self.window
        title, = window.project.add_tables({"Study": pd.DataFrame({"Reading": [2, 4], "Column 3": [10, 20]})})
        window.open_sheet(("data", title))
        data = window.project.tables[title]
        sheet = window.sheet

        def type_at_end(text):
            index = sheet.model().index(0, len(data.columns))
            self.assertTrue(index.isValid())
            sheet.setCurrentIndex(index)
            sheet.setFocus()
            QTest.keyClick(sheet, Qt.Key.Key_F2)
            editor = self.app.focusWidget()
            self.assertEqual(editor.objectName(), "worksheetEditor")
            editor.setText(text)
            QTest.keyClick(editor, Qt.Key.Key_Return)
            deadline = time.monotonic() + 2
            while len(data.columns) <= index.column() and time.monotonic() < deadline:
                QTest.qWait(10)
            self.assertLess(index.column(), len(data.columns))

        type_at_end("9007199254740993")
        self.assertEqual(data.raw["Column 3 (new)"].iloc[0], 2**53 + 1)
        type_at_end("=A * 3")
        self.assertEqual(data.frame()["Column 4"].tolist(), [6, 12])
        identity = current_ids(data.raw, data.formulas)
        window.paste_cells(0, 4, [["001", "=A"], ["002", "note"]])
        self.assertEqual(data.columns, ("Reading", "Column 3", "Column 3 (new)", "Column 4", "Column 5", "Column 6"))
        self.assertEqual(data.raw["Column 5"].tolist(), ["001", "002"])
        self.assertEqual(data.raw["Column 6"].tolist(), ["=A", "note"])
        self.assertEqual(data.source_indices, (0, 1, 2, None, 3, 4))
        ids = current_ids(data.raw, data.formulas)
        self.assertEqual({name: ids[name] for name in identity}, identity)
        window.undo()
        self.assertEqual(data.columns, tuple(identity))
        window.undo(redo=True)
        self.assertEqual(current_ids(data.raw, data.formulas), ids)
        path = self.folder / "Appended.alab"
        window.project.save(path)
        reopened = Project()
        reopened.load(path)
        self.assertEqual(reopened.tables[title].columns, data.columns)
        self.assertEqual(reopened.tables[title].frame()["Column 4"].tolist(), [6, 12])

    def test_invalid_append_preserves_worksheet_order_values_and_history(self):
        from unittest.mock import patch

        project = self.window.project
        title, = project.add_tables({"Study": pd.DataFrame({"Reading": [2., 4.]})})
        project.set_formula(title, "Derived", "=Reading + 1")
        data = project.tables[title]
        before = data.frame()
        revision = project.revision
        with self.assertRaises(ValueError):
            project.edit_cell(title, 0, 2, "=Missing + 1")
        with self.assertRaises(ValueError):
            project.paste(title, 0, 2, [["a", "b"], ["c"]])
        with patch("trama_qt.project.MAX_CELLS", 4), self.assertRaisesRegex(ValueError, "size limit"):
            project.paste(title, 0, 2, [["x"]])
        self.assertEqual(project.revision, revision)
        self.assertIsNone(data.column_order)
        pd.testing.assert_frame_equal(data.frame(), before)

    def test_formula_typed_into_empty_variable_stays_in_its_column(self):
        window = self.window
        frame = pd.DataFrame({"Input": [2., 4.], "Output": [None, None], "Other": [1., 3.]})
        window.project.add_tables({"Study": frame})
        window.open_sheet(("data", "Study"))
        dataset = window.project.tables["Study"]
        window.edit_cell("Study", 0, 1, "=A * 2 + C")
        self.wait()
        self.assertIn("Output", dataset.formulas)
        self.assertEqual(list(dataset.frame()), ["Input", "Output", "Other"])
        self.assertEqual(dataset.frame()["Output"].tolist(), [5., 11.])
        window.edit_cell("Study", 0, 2, "10")
        self.wait()
        self.assertEqual(dataset.frame()["Output"].tolist(), [14., 11.])
        window.undo()
        window.undo()
        self.assertFalse(dataset.formulas)
        self.assertTrue(dataset.raw["Output"].isna().all())
        window.undo(redo=True)
        self.assertEqual(dataset.frame()["Output"].tolist(), [5., 11.])

    def test_formula_help_keeps_all_wrapped_lines_after_validation_and_resize(self):
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QLabel
        from analisi.i18n import active_language, set_language

        self.addCleanup(set_language, active_language())
        set_language("it")
        frame = pd.DataFrame({"Dose": [2., 4.], "Signal": [8., 20.], "Ratio": [None, None]})
        frame.attrs["table_format"] = "multivariable"
        window = self.window
        title, = window.project.add_tables({"Observations": frame})
        window.open_sheet(("data", title))
        window.edit_formula_in_column(2)
        panel = window.formula_editor
        panel.resize(320, 390)
        QTest.qWait(20)
        for width in (320, 450, 300):
            panel.resize(width, 510)
            panel.expression.setPlainText("=1 +")
            panel.apply_button.click()
            self.assertTrue(panel.problem.text())
            self.assertIs(window.formula_editor, panel)
            self.app.processEvents()
            panel.expression.setPlainText("=B/A")
            QTest.qWait(20)
            labels = [label for label in panel.scroll.widget().findChildren(QLabel)
                      if label.wordWrap() and label.isVisible() and label.text()]
            self.assertGreaterEqual(len(labels), 3)
            for label in labels:
                with self.subTest(width=width, label=label.text()[:35]):
                    self.assertGreaterEqual(label.height(), label.heightForWidth(label.width()))

    def test_formula_reference_inserts_a_search_result_without_closing_the_editor(self):
        from PySide6.QtTest import QTest
        from analisi.data import Dataset
        from trama_qt.formula import FormulaEditor

        name = "Dòse [μM] 'étape' \"A\""
        dataset = Dataset(pd.DataFrame({"Observed": [2., 4.], name: [8., 10.],
                                        "Derived dose": [None, None]}))
        dialog = FormulaEditor(dataset, column=2)
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        dialog.column_list.search.setText("dose [μm]")
        self.assertEqual(dialog.column_list.results.count(), 1)
        dialog.expression.setPlainText("=2 * placeholder")
        cursor = dialog.expression.textCursor()
        cursor.setPosition(5)
        cursor.setPosition(len("=2 * placeholder"), cursor.MoveMode.KeepAnchor)
        dialog.expression.setTextCursor(cursor)
        QTest.keyClick(dialog.column_list.search, Qt.Key.Key_Return)
        self.assertTrue(dialog.isVisible())
        self.assertTrue(dialog.expression.toPlainText().startswith("=2 * COL("))
        validated = dialog.formula_input()
        self.assertIsNotNone(validated)
        self.assertFalse(dataset.formulas)
        dataset.set_worksheet_formula(2, validated[1])
        self.assertEqual(dataset.frame()["Derived dose"].tolist(), [16., 20.])

    def test_formula_errors_stay_next_to_the_expression(self):
        window = self.window
        title, = window.project.add_tables({"Observations": pd.DataFrame({"Observed": [0., 1.]})})
        window.open_sheet(("data", title))
        window.edit_formula("Density")
        dialog = window.formula_editor
        self.app.processEvents()
        dialog.expression.setPlainText("=1 +")
        dialog.apply_button.click()
        self.assertIs(window.formula_editor, dialog)
        self.app.processEvents()
        self.assertTrue(dialog.problem.isVisible())
        self.assertLess(dialog.expression.y(), dialog.problem.y())
        self.assertLess(dialog.problem.y(), dialog.column_list.y())
        self.assertIs(dialog.focusWidget(), dialog.expression)
        dialog.expression.setPlainText("=2")
        self.assertFalse(dialog.problem.isVisible())

    def test_formula_reference_search_accepts_clear_and_arrow_navigation(self):
        from PySide6.QtTest import QTest
        from analisi.data import Dataset
        from trama_qt.formula import FormulaEditor

        dataset = Dataset(pd.DataFrame({"Dose low": [0., 1.], "Dose high": [3., 4.]}))
        dialog = FormulaEditor(dataset, "Density")
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        dialog.column_list.search.setText("dose")
        self.assertTrue(dialog.column_list.search.isClearButtonEnabled())
        self.assertEqual(dialog.column_list.results.count(), 2)
        QTest.keyClick(dialog.column_list.search, Qt.Key.Key_Down)
        self.assertEqual(dialog.column_list.results.currentRow(), 1)
        QTest.keyClick(dialog.column_list.search, Qt.Key.Key_Return)
        self.assertIn("Dose high", dialog.expression.toPlainText())
        self.assertTrue(dialog.isVisible())

    def test_formula_searches_keep_the_column_selection_while_inserting_a_function(self):
        from PySide6.QtTest import QTest
        from analisi.data import Dataset
        from trama_qt.formula import FormulaEditor

        dataset = Dataset(pd.DataFrame({"Reading one": [0.], "Reading two": [-7.]}))
        panel = FormulaEditor(dataset, "Magnitude")
        self.addCleanup(panel.deleteLater)
        panel.resize(310, 430)
        panel.show()
        self.app.processEvents()
        columns, functions = panel.column_list, panel.function_list
        self.assertTrue(columns.search.isVisible() and functions.search.isVisible())
        self.assertLess(columns.y(), functions.y())
        columns.search.setText("Reading")
        QTest.keyClick(columns.search, Qt.Key.Key_Down)
        self.assertEqual(columns.results.currentRow(), 1)
        functions.search.setText("abs")
        panel.expression.setPlainText("=")
        panel.expression.moveCursor(panel.expression.textCursor().MoveOperation.End)
        QTest.keyClick(functions.search, Qt.Key.Key_Return)
        self.assertEqual(panel.expression.toPlainText(), "=ABS()")
        self.assertEqual(columns.search.text(), "Reading")
        self.assertEqual(columns.results.currentRow(), 1)
        columns.insert_button.click()
        self.assertIs(panel.focusWidget(), panel.expression)
        dataset.set_formula(*panel.formula_input())
        self.assertEqual(dataset.frame()["Magnitude"].iloc[0], 7.)
        panel.name.setText("Reading one")
        self.assertEqual([entry.name for entry in columns.matches], ["Reading two"])
        self.assertEqual(functions.search.text(), "abs")
        self.assertEqual(functions.matches[0].name, "ABS")
        functions.search.setText("unavailable function")
        self.assertFalse(functions.insert_button.isEnabled())
        self.assertTrue(columns.insert_button.isEnabled())

    def test_formula_function_reference_uses_engine_signature_and_leaves_caret_inside(self):
        from PySide6.QtTest import QTest
        from analisi.data import Dataset
        from trama_qt.formula import FormulaEditor

        dataset = Dataset(pd.DataFrame({"Observed": [0., 1.]}))
        dialog = FormulaEditor(dataset, "Density")
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        dialog.function_list.search.setText("_WINDOW_STATISTIC")
        self.assertFalse(dialog.function_list.insert_button.isEnabled())
        dialog.function_list.search.setText("normpdf")
        self.assertEqual(dialog.function_list.detail.text().split(" · ")[0], "NORMPDF(x, mean, sd)")
        dialog.expression.setPlainText("=")
        dialog.expression.moveCursor(dialog.expression.textCursor().MoveOperation.End)
        QTest.keyClick(dialog.function_list.results, Qt.Key.Key_Return)
        self.assertEqual(dialog.expression.toPlainText(), "=NORMPDF()")
        self.assertEqual(dialog.expression.textCursor().position(), len("=NORMPDF("))
        dialog.column_list.search.setText("A")
        dialog.column_list.insert_button.click()
        dataset.set_formula(*dialog.formula_input())
        self.assertAlmostEqual(dataset.frame()["Density"].iloc[0], 0.3989422804014327)

    def test_formula_help_shows_spreadsheet_and_r_syntax_for_the_selected_function(self):
        from analisi.data import Dataset
        from analisi.i18n import active_language, set_language
        from trama_qt.formula import FormulaEditor

        self.addCleanup(set_language, active_language())
        panel = FormulaEditor(Dataset(pd.DataFrame({"Reading": [0.5]})), "Angle")
        self.addCleanup(panel.deleteLater)
        picker = panel.function_list
        for language, label in (("en", "Excel (English)"), ("it", "Excel (inglese)")):
            set_language(language)
            for name, excel, r in (("COS", "COS(x)", "cos(x)"),
                                   ("ARCCOS", "ACOS(x)", "acos(x)"),
                                   ("ARCTAN2", "ATAN2(x, y)", "atan2(y, x)"),
                                   ("RAD", "RADIANS(degrees)", "degrees * pi / 180")):
                with self.subTest(language=language, name=name):
                    picker.search.setText(name)
                    detail = picker.detail.text().splitlines()
                    self.assertIn(f"{label} · {excel}", detail)
                    self.assertIn(f"R · {r}", detail)
            picker.search.setText("WITH_SEED")
            self.assertNotIn("Excel", picker.detail.text())
            self.assertNotIn("R ·", picker.detail.text())
        self.assertEqual(panel.expression.toPlainText(), "")

    def test_formula_function_help_prioritizes_an_exact_name_and_matches_engine_examples(self):
        from analisi.data import Dataset
        from analisi.formula_reference import function_references
        from analisi.i18n import active_language, set_language
        from trama_qt.formula import FormulaEditor
        from trama_qt.formula_help import FUNCTION_EXAMPLES

        self.addCleanup(set_language, active_language())
        set_language("it")
        dataset = Dataset(pd.DataFrame({"Dose": [2., 4., 6.], "Note": ["A", None, "B"]}),
                          info={"baseline": "10"})
        dataset.set_formula("Example", "=0")
        panel = FormulaEditor(dataset, "Example")
        self.addCleanup(panel.deleteLater)
        full_list_height = panel.function_list.results.height()
        panel.function_list.search.setText("cos")
        self.assertEqual(panel.function_list.matches[0].name, "COS")
        self.assertTrue(panel.function_list.detail.text().startswith("COS(x)"))
        self.assertIn("radianti", panel.function_list.detail.text())
        panel.function_list.search.setText("stdevif")
        self.assertLess(panel.function_list.results.height(), full_list_height)
        self.assertEqual({entry.name for entry in function_references()}, FUNCTION_EXAMPLES.keys())
        for name, (english, italian, formula, result) in FUNCTION_EXAMPLES.items():
            with self.subTest(name=name):
                panel.function_list.search.setText(name.lower())
                self.assertEqual(panel.function_list.matches[0].name, name)
                for language, explanation, example in (("en", english, "Example"), ("it", italian, "Esempio")):
                    set_language(language)
                    panel.function_list.show_reference(panel.function_list.results.currentRow())
                    self.assertIn(explanation, panel.function_list.detail.text())
                    self.assertIn(f"{example} · {formula} → {result}", panel.function_list.detail.text())
                panel.expression.setPlainText(formula)
                self.assertEqual(panel.formula_input(), ("Example", formula))
                dataset.set_formula("Example", formula)
                value = dataset.frame()["Example"].iloc[0]
                try:
                    numeric = float(result)
                except ValueError:
                    self.assertEqual(str(value), result)
                else:
                    self.assertAlmostEqual(value, numeric, places=8)
        panel.function_list.search.setText("stdevif")
        self.assertIn("Prima riga dell’esempio · Dose contiene 2, 4 e 6", panel.function_list.detail.text())
        panel.function_list.search.setText("info")
        self.assertIn("Baseline vale 10 nel foglio Info", panel.function_list.detail.text())

    def test_equals_shortcut_confirms_replacement_and_keeps_errors_in_the_panel(self):
        from PySide6.QtTest import QTest

        window = self.window
        window.project.add_tables({"Study": pd.DataFrame({"Dose": [2., 4.], "Response": [9., 7.]})})
        window.open_sheet(("data", "Study"))
        window.sheet.setCurrentIndex(window.sheet.model().index(0, 1))
        window.activateWindow()
        self.app.processEvents()
        window.sheet.setFocus()
        dataset = window.project.tables["Study"]
        QTest.keyClick(window.sheet, Qt.Key.Key_Equal)
        panel = window.formula_editor
        self.assertEqual(panel.column, 1)
        self.assertTrue(panel.replace_values)
        panel.expression.setPlainText("=A * 3")
        self.assertEqual(window.sheet.formula_columns, (0,))
        panel.cancel_button.click()
        self.assertIsNone(window.formula_editor)
        self.assertEqual(window.sheet.formula_columns, ())
        self.assertEqual(dataset.raw["Response"].tolist(), [9., 7.])
        self.assertFalse(dataset.formulas)

        QTest.keyClick(window.sheet, Qt.Key.Key_Equal)
        panel = window.formula_editor
        panel.expression.setPlainText("=A * 3")
        self.app.processEvents()
        self.assertIs(self.app.focusWidget(), panel.expression)
        QTest.keyClick(panel.expression, Qt.Key.Key_Escape)
        self.assertIsNone(window.formula_editor)
        self.assertFalse(dataset.formulas)

        QTest.keyClick(window.sheet, Qt.Key.Key_Equal)
        panel = window.formula_editor
        panel.expression.setPlainText("=B + 1")
        panel.apply_button.click()
        self.assertIn("cannot depend on itself", panel.problem.text())
        self.assertIs(window.formula_editor, panel)
        self.assertEqual(dataset.raw["Response"].tolist(), [9., 7.])
        panel.expression.setPlainText("=A * 2")
        panel.apply_button.click()
        self.assertIsNone(window.formula_editor)
        self.assertEqual(dataset.frame()["Response"].tolist(), [4., 8.])
        window.undo()
        self.assertEqual(dataset.raw["Response"].tolist(), [9., 7.])

    def test_formula_panel_cannot_apply_to_a_renamed_column_or_another_sheet(self):
        window = self.window
        window.project.add_tables({"Study": pd.DataFrame({"Dose": [2.], "Response": [None]}),
                                   "Other": pd.DataFrame({"Dose": [4.], "Response": [None]})})
        window.open_sheet(("data", "Study"))
        dataset = window.project.tables["Study"]
        window.edit_formula_in_column(1)
        panel = window.formula_editor
        panel.expression.setPlainText("=A * 3")
        window.open_sheet(("data", "Study"))
        self.assertIs(window.formula_editor, panel)
        window._apply_edit("Study", lambda: window.project.rename_column("Study", 0, "Mass"))
        self.assertEqual(window.sheet.formula_columns, ())
        panel.apply_button.click()
        self.assertTrue(panel.problem.text())
        self.assertFalse(dataset.formulas)
        window.open_sheet(("data", "Other"))
        self.assertIsNone(window.formula_editor)
        panel.apply_requested.emit()
        self.assertFalse(window.project.tables["Other"].formulas)

    def test_interleaved_formula_has_read_only_cells_and_keeps_source_actions_aligned(self):
        from analisi.grid_data import clipboard_rows

        window = self.window
        frame = pd.DataFrame({"Mass": [1., 3.], "Double": [2., 6.], "Dose": [9., 5.]})
        frame.attrs["legacy_formulas"] = {"Double": "Mass * 2"}
        window.project.add_tables({"Study": frame})
        window.open_sheet(("data", "Study"))
        dataset = window.project.tables["Study"]
        model = window.sheet.model()
        self.assertIn("ƒx   Double", model.headerData(1, Qt.Orientation.Horizontal))
        self.assertFalse(model.flags(model.index(0, 1)) & Qt.ItemFlag.ItemIsEditable)
        self.assertTrue(model.flags(model.index(0, 2)) & Qt.ItemFlag.ItemIsEditable)
        self.assertFalse(model.setData(model.index(0, 1), "16"))
        model.setData(model.index(0, 2), "16")
        self.wait()
        self.assertEqual(dataset.frame().iloc[0].tolist(), [1., 2., 16.])

        window.sheet.setCurrentIndex(window.sheet.model().index(0, 2))
        window.toggle_exclusion()
        self.assertEqual(dataset.excluded, {(0, 1)})
        self.assertTrue(window.sheet.copy())
        self.assertEqual(clipboard_rows(self.app.clipboard().text()), [[""]])
        window.clear_cells((0, 2, 0, 2))
        self.assertTrue(pd.isna(dataset.raw.iat[0, 1]))
        self.assertFalse(dataset.excluded)
        window.undo()
        self.assertEqual(dataset.worksheet_excluded, {(0, 2)})

        window.project.insert_column("Study", 2, "Inserted")
        self.assertEqual(dataset.columns, ("Mass", "Double", "Inserted", "Dose"))
        self.assertEqual(dataset.worksheet_excluded, {(0, 3)})
        window.project.rename_column("Study", 2, "New name")
        self.assertEqual(dataset.columns, ("Mass", "Double", "New name", "Dose"))
        window.project.delete_columns("Study", [1, 2])
        self.assertEqual(dataset.columns, ("Mass", "Double", "Dose"))
        window.undo()
        self.assertEqual(dataset.columns, ("Mass", "Double", "New name", "Dose"))
        window.undo(redo=True)
        self.assertEqual(dataset.columns, ("Mass", "Double", "Dose"))

    def test_desktop_smoke(self):
        """python -m trama_qt --smoke, in English on the test screen: every dialog fits and nothing is clipped."""
        from trama_qt.smoke import run
        folder = self.folder / "smoke"
        status = run(folder, languages=("en",))
        self.assertEqual(status, "PASS", (folder / "report.txt").read_text(encoding="utf-8"))
        self.assertGreater(len(list(folder.glob("en-*.png"))), 25)

    def test_desktop_smoke_honors_the_requested_window_size(self):
        from unittest.mock import patch
        from trama_qt.smoke import SCENARIOS, run

        measured = []
        folder = self.folder / "small-smoke"
        requested = (720, 560)
        with patch.dict(SCENARIOS, {"geometry-check": lambda smoke, window: measured.append((window.width(), window.height()))}):
            self.assertEqual(run(folder, languages=("en",), scenario="geometry-check", size=requested), "PASS")
        self.assertEqual(measured, [requested])
        report = (folder / "report.txt").read_text(encoding="utf-8")
        self.assertIn("Requested 720×560, actual window 720×560", report)

    def test_desktop_smoke_flag_selects_the_theme(self):
        from unittest.mock import patch
        from trama_qt import theme
        from trama_qt.app import main
        from trama_qt.smoke import SCENARIOS

        measured = []
        folder = self.folder / "dark-smoke"
        previous = theme.STATE["mode"]
        self.addCleanup(theme.set_mode, previous, self.app, remember=False)
        with patch.dict(os.environ, {"TRAMA_THEME": "light"}), patch.dict(
                SCENARIOS, {"theme-check": lambda smoke, window: measured.append(theme.STATE["dark"])}):
            self.assertEqual(main(["trama", "--smoke", str(folder), "--only", "theme-check", "--theme", "dark"]), 0)
        self.assertEqual(measured, [True, True])

    def test_every_dialog_builds_and_reads_its_defaults(self):
        from analisi.workbench import METHODS
        from trama_qt.analysis_dialog import AnalysisDialog
        frame = pd.DataFrame({"X": [1.0, 2, 3, 4, 5, 6], "Y": [2.0, 4, 5, 4, 6, 8],
                              "Group": ["a", "a", "b", "b", "c", "c"], "Time": [1.0, 2, 3, 4, 5, 6],
                              "Event": [1, 0, 1, 1, 0, 1]})
        failures = []
        for method in METHODS:
            try:
                dialog = AnalysisDialog(None, frame, current=(method, {}))
                self.assertEqual(dialog.method, method)
                try:
                    dialog.options()
                except ValueError:
                    pass  # A missing required column is reported to the user, not a crash.
                dialog.deleteLater()
            except Exception as error:  # noqa: BLE001
                failures.append(f"{method}: {type(error).__name__}: {error}")
        self.app.processEvents()
        self.assertEqual(failures, [])

    def test_nonlinear_log_ic50_follows_the_model_and_the_saved_choice(self):
        from analisi.parameter_intervals import REPORT_LOG_IC50
        from trama_qt.analysis_dialog import AnalysisDialog

        model_name = "Normalized inhibition (variable slope)"
        recipe = {"X": "X", "Y columns": ["Y"], "Model": model_name, REPORT_LOG_IC50: True}
        frame = pd.DataFrame({"X": [1., 2., 4.], "Y": [90., 70., 30.]})
        dialog = AnalysisDialog(self.window, frame, current=("Nonlinear regression", recipe))
        self.addCleanup(dialog.deleteLater)
        model = dialog.controls["Model"][1]
        report = dialog.controls[REPORT_LOG_IC50][1]

        self.assertIs(dialog.options()[REPORT_LOG_IC50], True)
        model.setCurrentIndex(model.findData("Straight line"))
        self.assertIn(REPORT_LOG_IC50, dialog.hidden)
        self.assertNotIn(REPORT_LOG_IC50, dialog.options())
        model.setCurrentIndex(model.findData(model_name))
        self.assertNotIn(REPORT_LOG_IC50, dialog.hidden)
        report.setChecked(False)
        self.assertNotIn(REPORT_LOG_IC50, dialog.options())

    def test_standard_curve_dialog_keeps_only_the_selected_direction_fields(self):
        from analisi import nonlinear_calibration as cal
        from trama_qt.analysis_dialog import AnalysisDialog

        method = "Interpolate a standard curve"
        frame = pd.DataFrame({"X": range(-5, 3), "Y": range(8), "Input X": range(8), "Input Y": range(8)})
        recipe = {"X": "X", "Y": "Y", "Curve": "Nonlinear", "Model": cal.CONCENTRATION_5PL,
                  cal.DIRECTION: "Y from X", cal.UNKNOWN_X: "Input X", cal.UNKNOWN_RESPONSES: "Input Y",
                  cal.UNCERTAINTY: "Prediction"}
        dialog = AnalysisDialog(self.window, frame, current=(method, recipe), only=method)
        self.addCleanup(dialog.deleteLater)
        self.assertNotIn(cal.UNKNOWN_RESPONSES, dialog.options())
        self.assertIn(cal.LEVEL, dialog.options())
        dialog.accept()
        self.assertEqual(dialog.error_field, "Model")  # Concentration X cannot contain negative standards.
        self.assertIsNone(dialog.result)
        direction = dialog.controls[cal.DIRECTION][1]
        direction.setCurrentIndex(direction.findData("X from Y"))
        model = dialog.controls["Model"][1]
        model.setCurrentIndex(model.findData(cal.LOG10_5PL))
        self.assertNotIn(cal.LEVEL, dialog.hidden)
        dialog.accept()
        name, result = dialog.result
        self.assertEqual(name, method)
        self.assertEqual(result["Model"], cal.LOG10_5PL)
        self.assertEqual(result[cal.UNKNOWN_RESPONSES], "Input Y")
        self.assertEqual(result[cal.UNCERTAINTY], "Prediction")
        self.assertEqual(result[cal.LEVEL], 95)
        self.assertIsNone(result[cal.COUNT])
        self.assertNotIn(cal.UNKNOWN_X, result)

    def test_file_menu_uses_only_the_qt_interface(self):
        self.assertNotIn("classic", self.window.actions)

    def test_home_creates_typed_worksheets_and_the_picker_follows_selection(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QPushButton
        from trama_qt.table_setup import TableSetup

        window = self.window
        setup = window.page.findChild(TableSetup)
        self.assertIsNotNone(setup)
        self.assertEqual(setup.types.count(), 8)
        setup.encoding.setCurrentIndex(1)
        setup.series.setValue(3)
        setup.replicates.setValue(4)
        template, sample = setup.selection()
        self.assertFalse(sample)
        self.assertEqual(len(template.columns), 14)
        create = next(button for button in setup.findChildren(QPushButton) if button.text() == tr("setup.create_blank"))
        window.activateWindow()
        setup.row_titles.setFocus()
        self.app.processEvents()
        QTest.keyClick(setup.row_titles, Qt.Key.Key_Tab)
        self.assertIs(self.app.focusWidget(), create)
        QTest.keyClick(create, Qt.Key.Key_Return)
        first = window.selected
        self.assertEqual(window.project.tables[first[1]].table_format, "XY with replicates")
        self.assertEqual(window.sheet.currentIndex().column(), 1)

        window.show_home()
        setup = window.page.findChild(TableSetup)
        setup.types.setCurrentRow(7)
        setup.sample.setChecked(True)
        window.create_worksheet(*setup.selection())
        second = window.selected
        self.assertEqual(window.project.tables[second[1]].table_format, "nested")
        self.assertEqual(tuple(window.sheet_picker.currentData()), second)
        window.sheet_previous.click()
        self.assertEqual(window.selected, first)
        window.sheet_next.click()
        self.assertEqual(window.selected, second)

    def test_home_options_and_examples_match_the_table_being_created(self):
        from analisi.table_templates import GROUPED_FORMATS, TEMPLATES, XY_FORMATS
        from trama_qt.table_setup import TableSetup

        setup = self.window.page.findChild(TableSetup)
        for index, template in enumerate(TEMPLATES):
            with self.subTest(kind=template.kind):
                setup.types.setCurrentRow(index)
                setup.empty.setChecked(True)
                self.assertFalse(setup.selection()[1])
                self.assertIsNone(setup.preview.item(0, 0))
                self.assertTrue(setup.replicates.isHidden())
                setup.sample.setChecked(True)
                self.assertEqual(setup.selection(), (template, True))
                self.assertIsNotNone(setup.preview.item(0, 0))
                self.assertTrue(setup.encoding.isHidden())
                self.assertEqual(setup.create_label, tr("setup.create_example"))
        setup.types.setCurrentRow(0)
        setup.examples.setCurrentIndex(2)
        self.assertEqual(setup.selection(), (list(XY_FORMATS.values())[2], True))
        setup.empty.setChecked(True)
        setup.encoding.setCurrentIndex(1)
        self.assertFalse(setup.replicates.isHidden())
        setup.types.setCurrentRow(2)
        setup.sample.setChecked(True)
        self.assertEqual(setup.examples.count(), len(GROUPED_FORMATS))

    def test_home_preserves_wide_preview_headings_without_losing_sample_rows(self):
        from trama_qt.table_setup import TableSetup

        self.window.resize(1024, 720)
        setup = self.window.page.findChild(TableSetup)
        setup.sample.setChecked(True)
        setup.examples.setCurrentIndex(2)
        self.app.processEvents()
        preview = setup.preview
        header = preview.horizontalHeader()
        self.assertEqual(preview.columnCount(), 7)
        self.assertGreater(preview.horizontalScrollBar().maximum(), 0)
        for column in range(preview.columnCount()):
            self.assertGreaterEqual(header.sectionSize(column), header.sectionSizeHint(column))
        self.assertEqual(preview.verticalScrollBar().maximum(), 0)

    def test_home_recent_projects_open_from_the_cards_and_the_more_menu(self):
        from unittest.mock import patch
        from PySide6.QtWidgets import QPushButton
        from trama_qt.project import Project
        from trama_qt.sessions import recent_projects, remember_project
        from trama_qt.table_setup import TableSetup

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            paths = tuple(root / name for name in ("Recent & test.alab", "Other.alab", "Oldest.alab"))
            project = Project()
            project.add_tables({"Measurements": pd.DataFrame({"X": [1., 2.], "Y": [3., 4.]})})
            for path in paths:
                project.save(path)
            window = self.window
            with patch("trama_qt.sessions.config_path", return_value=root / "prefs.json"):
                for path in reversed(paths[1:]):
                    remember_project(path)
                window.open_path(paths[0])
                self.assertEqual(recent_projects(), paths)
                self.assertEqual(window.selected, ("data", "Measurements"))
                self.assertTrue(window.close_project())
                setup = window.page.findChild(TableSetup)
                cards = setup.findChildren(QPushButton, "setupRecent")
                self.assertEqual([card.toolTip() for card in cards], [str(path) for path in paths[:2]])
                cards[0].click()
                self.assertEqual(window.project.path, paths[0])
                self.assertTrue(window.close_project())
                setup = window.page.findChild(TableSetup)
                more = next(button for button in setup.findChildren(QPushButton)
                            if button.text() == tr("setup.more_projects"))
                actions = more.menu().actions()
                self.assertEqual(len(actions), 1)
                self.assertEqual(actions[0].toolTip(), str(paths[2]))
                actions[0].trigger()
                self.assertEqual(window.selected, ("data", "Measurements"))
                self.assertEqual(recent_projects(), (paths[2], *paths[:2]))

    def test_classic_toolbar_icons_follow_the_theme_and_scale(self):
        from PySide6.QtCore import QSize
        from PySide6.QtGui import QIcon
        from trama_qt import theme

        mode = theme.STATE["mode"]
        self.addCleanup(theme.set_mode, mode, self.app, remember=False)
        buttons = self.window.toolbar.buttons
        open_icon = buttons["open"].icon()
        linear_icon = buttons["linear"].icon()
        icon_size = QSize(16, 16)
        self.assertEqual(buttons["open"].iconSize(), icon_size)
        self.assertEqual(buttons["linear"].iconSize(), icon_size)
        self.assertEqual(buttons["undo"].iconSize(), icon_size)

        def colours(icon, state):
            pixmap = icon.pixmap(icon_size, 1.5, state)
            self.assertEqual(pixmap.size(), QSize(24, 24))
            self.assertEqual(pixmap.devicePixelRatio(), 1.5)
            image = pixmap.toImage()
            return {image.pixelColor(x, y).name() for y in range(image.height()) for x in range(image.width())
                    if image.pixelColor(x, y).alpha() == 255}

        for palette, folder_fill, fit_stroke in (("light", "#f8de9f", "#2863a9"),
                                                 ("dark", "#5c4626", "#8dbeff")):
            with self.subTest(palette=palette):
                theme.set_mode(palette, self.app, remember=False)
                self.assertIn(folder_fill, colours(open_icon, QIcon.Mode.Normal))
                self.assertNotIn(folder_fill, colours(open_icon, QIcon.Mode.Disabled))
                self.assertIn(fit_stroke, colours(linear_icon, QIcon.Mode.Normal))
                self.assertNotIn(fit_stroke, colours(linear_icon, QIcon.Mode.Disabled))

    def test_classic_toolbar_keeps_commands_reachable_without_overlap(self):
        from PySide6.QtCore import QPoint

        window = self.window
        self.open_example()
        bar = window.toolbar
        controls = {**bar.buttons, **bar.fields}
        previous = {
            "new_table", "open", "save", "save_as", "insert_row", "insert_column", "new_info", "exclude",
            "formula", "undo", "redo", "cut", "copy", "paste_special", "paste_table", "paste", "linear",
            "nonlinear", "descriptive", "correlation_matrix", "analyze", "change", "format_graph", "text_font",
            "text_size", "text_bold", "text_italic", "text_underline", "text_color", "text_align_left",
            "text_align_center", "text_align_right", "text_restore", "export", "export_options", "import",
            "new_layout", "pairwise", "new_graph",
        }
        self.assertFalse(previous - controls.keys())
        self.assertIn(window.actions["formula"], window.command_menus["Insert"].actions())
        for key, button in bar.buttons.items():
            self.assertIs(button.defaultAction(), window.actions[key])
            self.assertFalse(button.icon().isNull(), key)
            self.assertTrue(button.toolTip(), key)
            self.assertTrue(button.accessibleName(), key)
        for width in (1920, 1680, 1366, 1024, 800, 643, 560, 1920):
            with self.subTest(width=width):
                window.resize(width, 720)
                # Windows clamps top-level windows to the monitor. Exercise the
                # requested toolbar width even on a 1024 px or high-DPI desktop.
                bar.setFixedWidth(width)
                self.app.processEvents()
                self.assertEqual(bar.width(), width)
                visible = {key: control for key, control in controls.items() if control.isVisible()}
                self.assertIn("analyze", visible)
                self.assertEqual(bar.overflow.isVisible(), len(visible) != len(controls))
                if width == 1920:
                    self.assertFalse(bar.overflow.isVisible())
                if width == 643:
                    self.assertTrue(bar.overflow.isVisible())
                listed = [action for group in bar.overflow.menu().actions() for action in group.menu().actions()]
                self.assertCountEqual([window.actions[key] for key in visible] + listed,
                                      [window.actions[key] for key in controls])
                bounds = []
                for item in [*visible.values(), *([bar.overflow] if bar.overflow.isVisible() else [])]:
                    rect = item.rect().translated(item.mapTo(bar, QPoint()))
                    self.assertTrue(bar.rect().contains(rect), (item.accessibleName(), rect))
                    self.assertFalse(any(rect.intersects(other) for other in bounds), item.accessibleName())
                    bounds.append(rect)

    def test_result_selector_preserves_the_active_table_as_the_window_resizes(self):
        from analisi.reporting import Result
        from trama_qt.project import Run
        from trama_qt.result_tabs import ResultTabs

        self.open_example()
        window = self.window
        tables = {name: pd.DataFrame({"n": [index]}) for index, name in enumerate(
            ("Summary", "Group comparisons", "Residuals", "Model coefficients", "Notes"))}
        run = Run("Descriptive statistics", "groups", {}, Result(tables))
        window.project.runs.append(run)
        window.open_sheet(("result", 0))
        navigation = window.page.findChild(ResultTabs)
        tabs = window.result_tabs
        window.resize(1280, 740)
        self.app.processEvents()
        self.assertTrue(tabs.tabBar().isVisible())
        self.assertFalse(navigation.choice.isVisible())
        tabs.setCurrentIndex(2)
        window.resize(630, 460)
        self.app.processEvents()
        self.assertFalse(tabs.tabBar().isVisible())
        self.assertTrue(navigation.choice.isVisible())
        self.assertEqual(navigation.choice.currentText(), "Residuals")
        self.assertEqual([navigation.choice.itemText(index) for index in range(tabs.count())], list(tables))
        navigation.choice.setCurrentIndex(4)
        self.assertIs(tabs.currentWidget().model().frame, tables["Notes"])
        window.resize(1280, 740)
        self.app.processEvents()
        self.assertTrue(tabs.tabBar().isVisible())
        self.assertFalse(navigation.choice.isVisible())
        self.assertEqual(tabs.currentIndex(), 4)
        self.assertIsNone(window.job)

    def test_classic_graph_controls_and_canvas_navigation(self):
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QToolButton
        from analisi.i18n import tr

        window = self.window
        title, = window.project.add_tables({"Dose": pd.DataFrame({"Dose": [1., 2., 3.], "Response": [2., 5., 6.]})})
        window.open_sheet(("data", title))
        run = self.run_method("Linear regression", {"X": "Dose", "Y": "Response"})
        index = window.project.runs.index(run)
        window.open_sheet(("graph", index))
        self.app.processEvents()
        commands = {button.defaultAction() for button in window.page.actions_row.parentWidget().findChildren(QToolButton)}
        self.assertEqual(commands, {window.actions[name]
                                    for name in ("annotations", "draw", "linked_table", "linked_table_move",
                                                 "inspector")})
        self.assertEqual(set(window.plot_tools._actions), {"home", "back", "forward", "pan", "zoom"})
        self.assertGreater(window.plot_tools.y(), window.page.canvases[0].parentWidget().y())
        self.assertTrue(window.actions["plot_margins"].isEnabled())
        self.assertNotIn(window.actions["export"], window.plot_tools.actions())
        self.assertIs(window.toolbar.buttons["export"].defaultAction(), window.actions["export"])
        for key in ("format_graph", "inspector", "export", "analysis_tables", "change", "recalculate"):
            self.assertTrue(window.actions[key].isEnabled(), key)
        window.actions["search"].trigger()
        dialog = window.search_dialog
        dialog.query.setText(tr("command.analysis_results"))
        QTest.keyClick(dialog.query, Qt.Key.Key_Return)
        self.assertEqual(window.selected, ("result", index))
        window.actions["analysis_graph"].trigger()
        self.assertEqual(window.selected, ("graph", index))

    def test_search_distinguishes_graph_and_family_results_in_both_languages(self):
        from PySide6.QtTest import QTest
        from analisi.i18n import active_language, set_language
        from trama_qt.window import MainWindow
        from unittest.mock import patch

        self.addCleanup(set_language, active_language())
        for language in ("en", "it"):
            with self.subTest(language=language):
                set_language(language)
                window = MainWindow()
                try:
                    actions = window.actions
                    labels = [action.text().replace("&", "").strip().casefold()
                              for action in actions.values() if action.text()]
                    self.assertCountEqual(labels, set(labels))
                    with patch.object(window, "browse_family") as family, patch.object(window, "switch_run_view") as view:
                        for key, target in (("analysis_tables", view), ("family_results", family)):
                            action = actions[key]
                            action.setEnabled(True)
                            actions["search"].trigger()
                            dialog = window.search_dialog
                            dialog.query.setText(action.text())
                            self.assertEqual(dialog.results.currentItem().data(0, Qt.ItemDataRole.UserRole), key)
                            QTest.keyClick(dialog.query, Qt.Key.Key_Return)
                            target.assert_called_once_with("result")
                        self.assertEqual(view.call_count, 1)
                finally:
                    window.close()
                    window.deleteLater()

    def test_classic_menus_preserve_the_desktop_commands(self):
        from analisi.i18n import ui
        from trama_qt.strings import qt

        window = self.window
        window.resize(760, 650)
        window.new_table()
        self.assertEqual([action.text() for action in window.menuBar().actions()][:-2],
                         [ui(key) for key in ("File", "Edit", "View", "Insert", "Analyze",
                                              "Change", "Arrange", "Family")]
                         + [qt("qt.window_menu"), ui("Tools")])
        self.assertEqual(window.menuBar().actions()[-2].text(), tr("theme.settings"))
        self.assertEqual(window.menuBar().actions()[-1].text(), qt("qt.toolbar_help"))
        from trama_qt.classic_bar import command_submenu
        self.assertIn(window.actions["correlation_matrix"],
                      command_submenu(window, "Analyze", "qt.menu_correlations").actions())
        for menu, names in {
            "File": ("exit", "open", "save", "export_batch", "export_report", "new_from_template", "import_excel"),
            "Edit": ("paste_special", "paste_transpose", "paste_table", "clear_cells", "sheet_delete"),
            "Insert": ("new_table", "new_info", "annotations", "shapes"),
            "Analyze": ("load_example", "source_analysis", "recalculate"),
            "Change": ("info_properties", "format_graph", "graph_style_presets"),
            "Arrange": ("arrange_shapes", "edit_layout"),
            "Family": ("family_data", "family_info", "family_results", "family_graphs", "family_gallery"),
            "Window": ("previous_project", "next_project", "close_project", "close_all_projects"),
            "Tools": ("power", "simulate", "monte_carlo", "transpose_xy", "plot_function"),
            "View": ("combined_navigator", "previous_sheet", "next_sheet"),
        }.items():
            with self.subTest(menu=menu):
                self.assertTrue(set(window.actions[name] for name in names).issubset(window.command_menus[menu].actions()))

    def test_classic_home_data_info_and_layout_keep_their_controls(self):
        from PySide6.QtWidgets import QPushButton, QToolButton
        from analisi.info import InfoSheet
        from analisi.presentation import Layout
        from trama_qt.table_setup import TableSetup

        window = self.window
        self.assertFalse(window.toolbar.isVisible())
        self.assertFalse(window.nav_card.isVisible())
        self.assertIn(tr("setup.create_blank"), {button.text() for button in window.page.findChildren(QPushButton)})
        chooser = window.page.findChild(TableSetup)
        window.actions["load_example"].trigger()
        self.assertTrue(chooser.selection()[1])
        window.create_worksheet(*chooser.selection())
        self.app.processEvents()
        _, title = window.selected
        self.assertTrue(window.toolbar.isVisible())
        self.assertTrue(window.nav_card.isVisible())
        self.assertFalse(any(button.isVisible() for button in window.page.findChildren(QPushButton)))
        self.assertTrue(window.page.worksheet_preview.preview_box.isVisible())

        sheet = InfoSheet.new("Measurements", title)
        window.project.update_info_sheets({sheet.uid: sheet})
        window.open_sheet(("info", sheet.uid))
        props = window.actions["info_properties"]
        self.assertTrue(props.isEnabled())
        self.assertIn(props, window.command_menus["Change"].actions())
        self.assertTrue(window.actions["sheet_delete"].isEnabled())
        self.assertFalse(window.actions["sheet_move_up"].isEnabled())
        self.assertFalse(window.actions["sheet_move_down"].isEnabled())

        window.open_sheet(("data", title))
        run = self.run_method("XY series", {"X": "X", "Y columns": ["Control"]})
        window.project.layouts.append(Layout("Figure with panel", 1, [run.reference]))
        window.open_sheet(("layout", 0))
        commands = {button.defaultAction() for button in window.page.actions_row.parentWidget().findChildren(QToolButton)}
        self.assertIn(window.actions["edit_layout"], commands)
        for key in ("edit_layout", "export", "recalculate"):
            self.assertTrue(window.actions[key].isEnabled(), key)

    def test_classic_shortcuts_for_exclusion_export_and_sheet_history(self):
        from unittest.mock import patch
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QFileDialog

        window = self.window
        self.open_example()
        first = window.selected
        dataset = window.project.tables[first[1]]
        window.activateWindow()
        window.sheet.setFocus()
        window.sheet.setCurrentIndex(window.sheet.model().index(0, 0))
        self.app.processEvents()

        destination = self.folder / "shortcut.csv"
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(destination), "")) as chooser:
            QTest.keyClick(window.sheet, Qt.Key.Key_E, Qt.KeyboardModifier.ControlModifier)
            self.assertEqual(dataset.excluded, {(0, 0)})
            chooser.assert_not_called()
            QTest.keyClick(window.sheet, Qt.Key.Key_E, Qt.KeyboardModifier.ControlModifier)
            self.assertFalse(dataset.excluded)
            QTest.keyClick(window.sheet, Qt.Key.Key_E,
                           Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
            chooser.assert_called_once()
        pd.testing.assert_frame_equal(pd.read_csv(destination), dataset.raw, check_dtype=False)

        title, = window.project.add_tables({"Second sheet": pd.DataFrame({"Response": [1.]})})
        second = ("data", title)
        window.open_sheet(second)
        self.app.processEvents()
        QTest.keyClick(window.sheet, Qt.Key.Key_PageUp, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(window.selected, first)
        QTest.keyClick(window.sheet, Qt.Key.Key_PageDown, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(window.selected, second)

    def test_clipboard_ribbon_commands_change_the_real_worksheet(self):
        from unittest.mock import patch
        from PySide6.QtGui import QGuiApplication
        from trama_qt.sheet import PasteSpecialDialog

        window = self.window
        clipboard = QGuiApplication.clipboard()
        clipboard.setText("Header A\tHeader B\n1\t2\n3\t4")
        window.actions["paste_table"].trigger()
        dataset = window.project.tables[window.selected[1]]
        self.assertEqual(list(dataset.raw.columns), ["Header A", "Header B"])
        self.assertEqual(dataset.raw.values.tolist(), [[1, 2], [3, 4]])

        window.sheet.setCurrentIndex(window.sheet.model().index(0, 0))
        clipboard.setText("11\t12\n13\t14")
        window.actions["paste_transpose"].trigger()
        self.assertEqual(dataset.raw.values.tolist(), [[11, 13], [12, 14]])
        self.assertTrue(window.actions["undo"].isEnabled())
        window.actions["undo"].trigger()
        self.assertEqual(dataset.raw.values.tolist(), [[1, 2], [3, 4]])

        def choose_rows(dialog):
            dialog.bounds[2].setValue(1)
            dialog.accept()
            return PasteSpecialDialog.DialogCode.Accepted

        window.sheet.setCurrentIndex(window.sheet.model().index(0, 0))
        clipboard.setText("21\t22\n23\t24\n25\t26")
        with patch.object(PasteSpecialDialog, "exec", choose_rows):
            window.actions["paste_special"].trigger()
        self.assertEqual(dataset.raw.values.tolist(), [[21, 22], [25, 26]])
        window.actions["clear_cells"].trigger()
        self.assertTrue(pd.isna(dataset.raw.iat[0, 0]))

    def test_worksheet_cut_keeps_data_if_the_clipboard_write_fails(self):
        from unittest.mock import Mock, patch
        from PySide6.QtGui import QGuiApplication
        from trama_qt.strings import qt

        window = self.window
        title, = window.project.add_tables({"Samples": pd.DataFrame({"Reading": [47, 53]})})
        window.open_sheet(("data", title))
        window.sheet.setCurrentIndex(window.sheet.model().index(0, 0))
        before = window.project.tables[title].raw.copy()
        clipboard = Mock()
        clipboard.text.return_value = "Unrelated clipboard text"
        with patch("trama_qt.sheet.QGuiApplication.clipboard", return_value=clipboard), patch.object(window, "error") as error:
            window.toolbar.buttons["cut"].click()
        pd.testing.assert_frame_equal(window.project.tables[title].raw, before)
        self.assertFalse(window.project.history.can_apply())
        error.assert_called_once_with(qt("qt.cell_clipboard_failed"))

        window.toolbar.buttons["cut"].click()
        self.assertEqual(QGuiApplication.clipboard().text().strip(), "47")
        self.assertTrue(pd.isna(window.project.tables[title].raw.iat[0, 0]))
        window.actions["undo"].trigger()
        pd.testing.assert_frame_equal(window.project.tables[title].raw, before)

    def test_windows_worksheet_cut_retries_a_busy_clipboard(self):
        from unittest.mock import Mock, patch
        from PySide6.QtGui import QGuiApplication
        from trama_qt.strings import qt

        window = self.window
        title, = window.project.add_tables({"Samples": pd.DataFrame({"Reading": [47, 53]})})
        window.open_sheet(("data", title))
        window.sheet.setCurrentIndex(window.sheet.model().index(0, 0))
        dataset = window.project.tables[title]
        before = dataset.raw.copy()
        clipboard = Mock()
        clipboard.ownsClipboard.side_effect = [False, False, False, True]

        def verify_before_clearing():
            pd.testing.assert_frame_equal(dataset.raw, before)
            return clipboard.setText.call_args.args[0]

        clipboard.text.side_effect = verify_before_clearing
        with (patch.object(QGuiApplication, "platformName", return_value="windows"),
              patch.object(QGuiApplication, "clipboard", return_value=clipboard),
              patch.object(window, "error") as error):
            window.toolbar.buttons["cut"].click()
            error.assert_called_once_with(qt("qt.cell_clipboard_failed"))
            pd.testing.assert_frame_equal(dataset.raw, before)
            self.assertFalse(window.project.history.can_apply())
            clipboard.text.assert_not_called()
            error.reset_mock()

            window.toolbar.buttons["cut"].click()
            error.assert_not_called()
            self.assertTrue(pd.isna(dataset.raw.iat[0, 0]))

        self.assertEqual(clipboard.setText.call_count, 4)
        clipboard.text.assert_called_once()
        window.actions["undo"].trigger()
        pd.testing.assert_frame_equal(dataset.raw, before)

    def test_tools_run_standalone_simulation_and_plot_from_empty_project(self):
        from unittest.mock import patch
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.window import MainWindow

        window = self.window
        window._ask = MainWindow._ask.__get__(window)
        empty = window.sessions.active

        def accept(dialog):
            self.assertFalse(dialog.banner.text(), dialog.banner.text())
            dialog.accept()
            self.assertIsNotNone(dialog.result, dialog.banner.text())
            return AnalysisDialog.DialogCode.Accepted

        with patch.object(AnalysisDialog, "exec", accept):
            window.actions["simulate"].trigger()
            self.wait()
            self.assertEqual(window.selected[0], "data")
            self.assertFalse(window.project.tables[window.selected[1]].raw.empty)
            self.assertFalse(window.project.runs)
            window.new_project()
            self.assertIsNot(window.sessions.active, empty)
            self.assertFalse(window.project.tables)
            window.actions["plot_function"].trigger()
            self.wait()
            self.assertEqual(window.selected[0], "graph")
            self.assertIsNotNone(window.project.runs[0].result.figure)

    def test_tools_transpose_y_sets_and_configure_monte_carlo(self):
        from unittest.mock import patch
        from analisi import monte_carlo, transpose_xy
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.window import MainWindow

        window = self.window
        window._ask = MainWindow._ask.__get__(window)
        title, = window.project.add_tables({"Series": pd.DataFrame({"X": [2., 3.], "Y": [5., 7.]})})
        window.show_sheet("data", title)

        def accept(dialog):
            self.assertFalse(dialog.banner.text(), dialog.banner.text())
            if dialog.method == transpose_xy.TRANSPOSE_XY:
                editor = dialog.controls[transpose_xy.Y_SETS][1]
                self.assertEqual(editor.values(), [{"name": "Y", "mode": "Single", "columns": ["Y"]}])
                editor.table.item(0, 0).setText("Reversed")
            else:
                self.assertEqual(dialog.method, monte_carlo.MONTE_CARLO)
                self.assertIn(monte_carlo.X_COLUMN, dialog.hidden)
                dialog.controls[monte_carlo.REPLICATES][1].setText("20")
            dialog.accept()
            self.assertIsNotNone(dialog.result, dialog.banner.text())
            return AnalysisDialog.DialogCode.Accepted

        with patch.object(AnalysisDialog, "exec", accept):
            window.actions["transpose_xy"].trigger()
            self.wait()
            table = window.project.runs[-1].result.tables[transpose_xy.TABLE]
            self.assertEqual(table["X"].tolist(), [5., 7.])
            self.assertEqual(table["Reversed"].tolist(), [2., 3.])
            window.actions["monte_carlo"].trigger()
            self.wait()
            run = window.project.runs[-1]
            self.assertEqual(run.method, monte_carlo.MONTE_CARLO)
            self.assertEqual(len(run.result.tables[monte_carlo.REPLICATE_SHEET]), 20)

    def test_family_navigation_and_combined_tree_keep_real_sheet_links(self):
        from unittest.mock import patch
        from PySide6.QtCore import Qt
        from trama_qt.family import FamilySheetsDialog

        window = self.window
        self.open_example()
        run = self.run_method("Descriptive statistics", {"Variables": ["Control"]})
        result = ("result", window.project.runs.index(run))
        data = ("data", "groups")
        window.open_sheet(data)
        self.assertTrue(window.actions["combined_navigator"].isChecked())
        window.actions["combined_navigator"].trigger()
        self.assertFalse(window.actions["combined_navigator"].isChecked())
        window.actions["combined_navigator"].trigger()
        self.assertTrue(window.actions["combined_navigator"].isChecked())
        item = window.navigator.currentItem()
        self.assertIn(result, [tuple(item.child(i).data(0, Qt.ItemDataRole.UserRole))
                               for i in range(item.childCount())])
        window.actions["family_results"].trigger()
        self.assertEqual(window.selected, result)
        window.actions["family_data"].trigger()
        self.assertEqual(window.selected, data)

        def choose(dialog):
            refs = [tuple(dialog.entries.item(i).data(Qt.ItemDataRole.UserRole)) for i in range(dialog.entries.count())]
            self.assertIn(data, refs)
            dialog.entries.setCurrentRow(refs.index(result))
            dialog.accept()
            return FamilySheetsDialog.DialogCode.Accepted

        with patch.object(FamilySheetsDialog, "exec", choose):
            window.actions["family_gallery"].trigger()
        self.assertEqual(window.selected, result)

    def test_arrange_shapes_previews_and_commits_with_one_undo_step(self):
        from copy import deepcopy
        from unittest.mock import patch
        from uuid import uuid4
        from analisi.graph_shapes import SHAPES
        from trama_qt.shape_arrange import ArrangeShapesDialog
        from trama_qt.shapes import DEFAULT_SHAPE

        window = self.window
        self.open_example()
        run = self.run_method("Column graph", {"Variables": ["Control", "Treated"]})
        window.open_sheet(("graph", window.project.runs.index(run)))
        shapes = [{**DEFAULT_SHAPE, "id": str(uuid4()), "points": [[left, .2], [left + .1, .4]]}
                  for left in (.1, .4)]
        window.commit_style(run, {**(run.style or {}), SHAPES: shapes})
        window.update_actions()
        self.assertTrue(window.actions["arrange_shapes"].isEnabled())
        original = deepcopy(run.style[SHAPES])

        def choose(dialog, accept):
            dialog.shapes.selectAll()
            field = dialog.modes["horizontal"]
            field.setCurrentIndex(field.findData("left"))
            dialog.preview_selection()
            self.assertEqual(run.style[SHAPES], original)
            if accept:
                dialog.accept()
            else:
                dialog.reject()
            return dialog.result()

        with patch.object(ArrangeShapesDialog, "exec", lambda dialog: choose(dialog, False)):
            window.actions["arrange_shapes"].trigger()
        self.assertEqual(run.style[SHAPES], original)
        with patch.object(ArrangeShapesDialog, "exec", lambda dialog: choose(dialog, True)):
            window.actions["arrange_shapes"].trigger()
        self.assertAlmostEqual(run.style[SHAPES][1]["points"][0][0], .1)
        window.actions["undo"].trigger()
        self.assertEqual(run.style[SHAPES], original)

    # -- look and feel -----------------------------------------------------------------------------
    def test_theme_defaults_to_light_and_respects_a_saved_choice(self):
        from unittest.mock import MagicMock, patch
        from trama_qt import theme

        settings = MagicMock()
        settings.value.side_effect = lambda key, default: default
        with patch.dict("os.environ", {"TRAMA_THEME": ""}), patch.object(theme, "QSettings", return_value=settings):
            self.assertEqual(theme.saved_mode(), "light")
            settings.value.side_effect = None
            for value, expected in (("system", "system"), ("dark", "dark"), ("invalid", "light")):
                settings.value.return_value = value
                self.assertEqual(theme.saved_mode(), expected)
            with patch.dict("os.environ", {"TRAMA_THEME": "dark"}):
                self.assertEqual(theme.saved_mode(), "dark")

    def test_theme_switch_keeps_the_existing_qt_style(self):
        from unittest.mock import patch
        from trama_qt import theme

        self.addCleanup(lambda: theme.apply(self.app))
        with patch.object(self.app, "setStyle", wraps=self.app.setStyle) as set_style:
            theme.apply(self.app, dark=True)
            theme.apply(self.app, dark=False)
            set_style.assert_not_called()

    def test_light_dark_and_system_themes(self):
        from trama_qt import theme
        window = self.window
        self.addCleanup(lambda: (theme.STATE.update(mode="system"), theme.apply(self.app)))
        theme.set_mode("dark", self.app, remember=False)
        self.app.processEvents()
        self.assertTrue(theme.STATE["dark"])
        self.assertEqual(theme.T["bg"], theme.DARK["bg"])
        self.assertIn(theme.DARK["bg"], self.app.styleSheet())
        self.assertTrue(window.actions["theme_dark"].isChecked())
        self.assertFalse(window.actions["theme_light"].isChecked())
        heading = window.navigator.topLevelItem(0)
        self.assertEqual(heading.foreground(0).color().name().upper(), theme.DARK["text2"].upper())
        theme.set_mode("light", self.app, remember=False)
        self.assertEqual(theme.T["bg"], theme.LIGHT["bg"])
        self.assertTrue(window.actions["theme_light"].isChecked())
        theme.STATE["mode"] = "system"  # The offscreen platform reports no dark scheme.
        theme.apply(self.app)
        self.assertEqual(theme.STATE["dark"], theme.system_dark(self.app))

    def test_icons_are_drawn_from_svg_at_any_scale_and_follow_the_theme(self):
        from PySide6.QtCore import QSize
        from trama_qt import theme
        self.addCleanup(lambda: theme.apply(self.app))
        icon = theme.icon("sigma", "text2")
        for ratio in (1.0, 1.5, 2.0):
            pixmap = icon.pixmap(QSize(18, 18), ratio)
            self.assertEqual(pixmap.width(), round(18 * ratio))
            self.assertEqual(pixmap.devicePixelRatio(), ratio)

        def ink(pixmap):
            image = pixmap.toImage()
            return max(((image.pixelColor(x, y).alpha(), image.pixelColor(x, y).name())
                        for x in range(image.width()) for y in range(image.height())))

        theme.apply(self.app, dark=False)
        light = ink(icon.pixmap(QSize(24, 24), 1.0))
        theme.apply(self.app, dark=True)
        dark = ink(icon.pixmap(QSize(24, 24), 1.0))
        self.assertGreater(light[0], 200)
        self.assertNotEqual(light[1], dark[1])

    def test_classic_modal_dialog_leaves_the_background_clear(self):
        from PySide6.QtWidgets import QDialog
        from trama_qt.theme import GlassVeil

        dialog = QDialog(self.window)
        dialog.setModal(True)
        dialog.show()
        self.app.processEvents()
        self.assertFalse(self.window.findChildren(GlassVeil))
        dialog.close()

    def test_navigator_keeps_folded_folders_per_project(self):
        from PySide6.QtCore import QPoint
        from PySide6.QtWidgets import QMenu

        self.open_example()
        window = self.window
        self.run_method("Descriptive statistics", {"Variables": ["Control"]})
        first = window.sessions.active
        window.project.dirty = False

        def combined():
            return next(window.navigator.topLevelItem(index) for index in range(window.navigator.topLevelItemCount())
                        if window.navigator.topLevelItem(index).text(0) == tr("nav.data_results"))

        branch = combined().child(0)
        self.assertGreater(branch.childCount(), 0)
        branch.setExpanded(False)
        window.refresh()
        self.assertTrue(combined().isExpanded())
        self.assertFalse(combined().child(0).isExpanded())

        def action(key):
            window._navigator_menu(QPoint(-1, -1))
            menu = self.app.activePopupWidget()
            self.assertIsInstance(menu, QMenu)
            next(item for item in menu.actions() if item.text() == tr(key)).trigger()
            menu.close()

        action("nav.collapse_all")
        window.refresh()
        self.assertFalse(combined().isExpanded())
        window.new_project()
        title, = window.project.add_tables({"Other": pd.DataFrame({"Reading": [1., 2.]})})
        window.open_sheet(("data", title))
        self.assertTrue(combined().isExpanded())
        window.switch_project(first)
        self.assertFalse(combined().isExpanded())
        self.assertFalse(window.project.dirty)
        action("nav.expand_all")
        window.refresh()
        self.assertTrue(combined().isExpanded())
        self.assertTrue(combined().child(0).isExpanded())
        self.assertFalse(window.project.dirty)

    def test_classic_navigator_toggles_and_restores_its_width(self):
        window = self.window
        self.open_example()
        self.app.processEvents()
        width = window.body.sizes()[0]
        self.assertGreater(width, 0)
        window.toggle_navigator()
        self.assertFalse(window.nav_card.isVisible())
        window.toggle_navigator()
        self.app.processEvents()
        self.assertTrue(window.nav_card.isVisible())
        self.assertEqual(window.body.sizes()[0], width)

    def test_worksheet_uses_tabular_figures(self):
        from PySide6.QtGui import QFont
        self.window.new_table()
        self.app.processEvents()
        font = self.window.sheet.font()
        if hasattr(font, "featureValue"):
            self.assertEqual(font.featureValue(QFont.Tag("tnum")), 1)

    def test_grouped_series_drawing_preview_apply_undo_redo_and_reopen(self):
        from unittest.mock import patch
        import numpy as np
        from PySide6.QtGui import QKeySequence
        from PySide6.QtWidgets import QDialog, QDialogButtonBox
        from analisi.category_graphs import (
            AS_GRAPH, BARS, GROUPED_GRAPH, INTERLEAVED, LINE_SYMBOLS, SERIES_STYLE, SYMBOLS,
        )
        from analisi.i18n import active_language, set_language
        from analisi.presentation import Layout, graph_series
        from trama_qt import theme
        from trama_qt.graph_format import GraphFormatDialog

        self.addCleanup(set_language, active_language())
        set_language("it")
        window = self.window
        window.resize(1024, 768)
        self.app.processEvents()

        visite_path = ROOT / "tests" / "data" / "grouped_series_styles" / "visite.csv"
        atteso_path = ROOT / "tests" / "data" / "grouped_series_styles" / "atteso.csv"
        atteso = pd.read_csv(atteso_path)
        window.open_path(visite_path)
        self.app.processEvents()
        cols = ["Controllo [1]", "Controllo [2]", "Trattamento [1]", "Trattamento [2]"]
        run = self.run_method(GROUPED_GRAPH, {
            "Variables": cols, "Row titles": "Visita",
            "Graph style": BARS, "Placement of groups": INTERLEAVED, "Interval": "SEM",
        })
        idx = window.project.runs.index(run)
        window.open_sheet(("graph", idx))
        self.app.processEvents()
        before_data = run.result.tables["Graph data"].copy()

        # Verify Italian labels, Preview, Cancel rollback
        style, xy = window.project.format_inputs(run)
        grouped = window.project.grouped_format_inputs(run)
        dlg = GraphFormatDialog(window, run.result.figure.axes[0], style, xy=xy, grouped=grouped)
        self.addCleanup(dlg.deleteLater)
        dlg.tabs.setCurrentIndex(2)
        dlg.show()
        self.app.processEvents()
        # The wide preview requests 1040 pixels and reserves 32 for desktop margins.
        self.assertLessEqual(dlg.width(), min(1040, dlg.screen().availableGeometry().width() - 32))
        self.assertLessEqual(dlg.height(), 768)
        self.assertEqual([dlg.grouped_draw.itemText(i) for i in range(dlg.grouped_draw.count())], [
            "Come il grafico", "Barre", "Centro e intervallo", "Linea e simboli",
        ])
        dlg.selector.setCurrentIndex(1)  # Trattamento
        self.assertEqual(dlg.grouped_draw.value(), AS_GRAPH)
        dlg.grouped_draw.set(LINE_SYMBOLS)
        self.assertTrue(dlg.series_fields["line_style"].isEnabled())
        self.assertTrue(dlg.series_fields["marker"].isEnabled())
        dlg.series_fields["color"].setText("#cc3311")
        self.assertTrue(dlg.preview())
        self.assertIsNotNone(dlg.preview_canvas)
        self.assertEqual(len(graph_series(dlg.preview_canvas.figure.axes[0])), 2)
        self.assertEqual(graph_series(dlg.preview_canvas.figure.axes[0])[1].kind, "line")
        dlg.reject()  # Cancel preserves original Bars figure
        self.assertEqual([s.kind for s in graph_series(run.result.figure.axes[0])], ["bar", "bar"])
        self.assertNotIn(SERIES_STYLE, run.options)

        # Reopen Format Graph via real MainWindow.format_graph() & Apply
        def drive_apply(dialog):
            dialog.tabs.setCurrentIndex(2)
            dialog.selector.setCurrentIndex(1)
            dialog.grouped_draw.set(LINE_SYMBOLS)
            dialog.series_fields["color"].setText("#cc3311")
            dialog.accept()
            return QDialog.DialogCode.Accepted

        with patch.object(GraphFormatDialog, "exec", drive_apply):
            window.format_graph()
        self.app.processEvents()

        ax = run.result.figure.axes[0]
        self.assertEqual(run.options[SERIES_STYLE], {"Trattamento": LINE_SYMBOLS})
        self.assertEqual(run.style["series"]["grouped:1:Trattamento"]["color"], "#cc3311")
        self.assertEqual([t.get_text() for t in ax.get_legend().get_texts()], ["Controllo", "Trattamento"])
        gs = graph_series(ax)
        self.assertEqual([(s.key, s.kind) for s in gs], [
            ("grouped:1:Controllo", "bar"),
            ("grouped:1:Trattamento", "line"),
        ])
        self.assertEqual(len(gs[0].artist.patches), 4)
        np.testing.assert_allclose(gs[1].artist.get_ydata(), [4.0, 8.0, np.nan, 10.0], equal_nan=True)
        # Graph data table remains identical to atteso.csv
        for frame in (before_data, run.result.tables["Graph data"]):
            self.assertEqual(frame["Row"].tolist(), atteso["Row"].tolist())
            np.testing.assert_allclose(frame["Mean"].to_numpy(), atteso["Mean"].to_numpy(), equal_nan=True)
            np.testing.assert_allclose(frame["Lower"].to_numpy(), atteso["Lower"].to_numpy(), equal_nan=True)
            np.testing.assert_allclose(frame["Upper"].to_numpy(), atteso["Upper"].to_numpy(), equal_nan=True)

        # Undo & Redo (Ctrl+Z / Ctrl+Y)
        window.undo()
        self.app.processEvents()
        self.assertNotIn(SERIES_STYLE, run.options)
        self.assertEqual([s.kind for s in graph_series(run.result.figure.axes[0])], ["bar", "bar"])
        window.undo(redo=True)
        self.app.processEvents()
        self.assertEqual(run.options[SERIES_STYLE], {"Trattamento": LINE_SYMBOLS})
        self.assertEqual(run.style["series"]["grouped:1:Trattamento"]["color"], "#cc3311")
        self.assertEqual([s.kind for s in graph_series(run.result.figure.axes[0])], ["bar", "line"])

        # Add Layout, export SVG/PDF vector, save & reopen .alab + shipped example .alab
        layout = Layout("Layout visite", 1, [(run.title, idx)])
        window.project.put_layout(layout)
        saved = self.folder / "visite_mixed.alab"
        window.project.save(saved)
        from json import loads
        from analisi.data import GROUPED_SERIES_STYLE_VERSION
        self.assertEqual(loads(saved.read_text(encoding="utf-8"))["version"], GROUPED_SERIES_STYLE_VERSION)
        graph_svg = self.folder / "graph.svg"
        layout_svg = self.folder / "layout.svg"
        layout_pdf = self.folder / "layout.pdf"
        from analisi.figure_export import export_figure
        export_figure(run.result.figure, graph_svg, {"format": "svg", "svg_text": "text"})
        window.project.export_layout(layout, layout_svg, {"format": "svg", "svg_text": "text"})
        window.project.export_layout(layout, layout_pdf, {"format": "pdf"})
        for svg in (graph_svg, layout_svg):
            txt = svg.read_text(encoding="utf-8")
            self.assertIn("Controllo", txt)
            self.assertIn("Trattamento", txt)
            self.assertNotIn("<image", txt)
        self.assertGreater(layout_pdf.stat().st_size, 2000)

        self.reopen(saved)
        r_idx = next(i for i, r in enumerate(window.project.runs) if r.method == GROUPED_GRAPH)
        window.open_sheet(("graph", r_idx))
        self.wait()
        reopened_run = window.project.runs[r_idx]
        self.assertEqual(reopened_run.options[SERIES_STYLE], {"Trattamento": LINE_SYMBOLS})
        self.assertEqual(reopened_run.style["series"]["grouped:1:Trattamento"]["color"], "#cc3311")
        self.assertEqual([s.kind for s in graph_series(reopened_run.result.figure.axes[0])], ["bar", "line"])

        # Shipped docs example .alab reopens cleanly
        example_alab = ROOT / "docs" / "examples" / "Grafico-raggruppato-stili-serie.alab"
        self.reopen(example_alab)
        ex_idx = next(i for i, r in enumerate(window.project.runs) if r.method == GROUPED_GRAPH)
        window.open_sheet(("graph", ex_idx))
        self.wait()
        self.assertEqual(window.project.runs[ex_idx].options[SERIES_STYLE], {"Trattamento": LINE_SYMBOLS})

    def test_grouped_placement_is_undoable_and_rejects_non_bar_stacks(self):
        from json import loads

        from analisi.category_graphs import GROUPED_GRAPH, LINE_SYMBOLS, SERIES_PLACEMENT, STACK_PREVIOUS
        from analisi.data import GROUPED_SERIES_PLACEMENT_VERSION
        from trama_qt.graph_format import GraphFormatDialog

        source = self.folder / "placement.csv"
        source.write_text("A,B,C\n2,3,7\n-2,-6,4\n5,,8\n", encoding="utf-8")
        window = self.window
        window.open_path(source)
        run = self.run_method(GROUPED_GRAPH, {"Variables": ["A", "B", "C"]})
        window.open_sheet(("graph", 0))
        project = window.project
        style, _ = project.format_inputs(run)
        dialog = GraphFormatDialog(window, run.result.figure.axes[0], style,
                                   grouped=project.grouped_format_inputs(run))
        self.addCleanup(dialog.deleteLater)
        self.assertFalse(dialog.grouped_place.isEnabled())
        dialog.selector.setCurrentIndex(1)
        self.assertTrue(dialog.grouped_place.isEnabled())
        dialog.grouped_draw.set(LINE_SYMBOLS)
        dialog.grouped_place.set(STACK_PREVIOUS)
        self.assertFalse(dialog.preview())
        self.assertIsNone(dialog.grouped_update)
        self.assertNotIn(SERIES_PLACEMENT, run.options)
        dialog.grouped_draw.set("As graph")
        dialog.accept()
        self.assertEqual(dialog.grouped_update[SERIES_PLACEMENT], {"B": STACK_PREVIOUS})
        project.apply_format(run, dialog.result, grouped_update=dialog.grouped_update,
                             grouped_result=dialog.grouped_result)
        window.undo()
        self.assertNotIn(SERIES_PLACEMENT, run.options)
        window.undo(redo=True)
        self.assertEqual(run.options[SERIES_PLACEMENT], {"B": STACK_PREVIOUS})

        path = self.folder / "placement.alab"
        project.save(path)
        self.assertEqual(loads(path.read_text(encoding="utf-8"))["version"], GROUPED_SERIES_PLACEMENT_VERSION)
        self.reopen(path)
        self.assertEqual(window.project.runs[0].options[SERIES_PLACEMENT], {"B": STACK_PREVIOUS})

    def test_grouped_series_stacked_unavailable_and_reset_confirm(self):
        from unittest.mock import patch
        from analisi.category_graphs import GROUPED_GRAPH, INTERLEAVED, LINE_SYMBOLS, PERCENT_STACKED, POINTS, RANGE, SERIES_STYLE, STACKED
        from analisi.i18n import active_language, set_language
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.graph_format import GraphFormatDialog

        self.addCleanup(set_language, active_language())
        window = self.window
        window.open_path(ROOT / "tests" / "data" / "grouped_series_styles" / "visite.csv")
        self.app.processEvents()
        cols = ["Controllo [1]", "Controllo [2]", "Trattamento [1]", "Trattamento [2]"]

        # Stacked and 100% stacked disable Drawing with inline explanation in both IT and EN
        for lang, expected_word in (("en", "Stacked"), ("it", "Impilati")):
            set_language(lang)
            run_s = self.run_method(GROUPED_GRAPH, {
                "Variables": cols, "Row titles": "Visita", "Interval": "None", "Placement of groups": STACKED,
            })
            st, xy = window.project.format_inputs(run_s)
            dlg_s = GraphFormatDialog(window, run_s.result.figure.axes[0], st, xy=xy,
                                      grouped=window.project.grouped_format_inputs(run_s))
            self.addCleanup(dlg_s.deleteLater)
            self.assertFalse(dlg_s.grouped_draw.isEnabled())
            self.assertFalse(dlg_s.grouped_note.isHidden())
            self.assertEqual(dlg_s.grouped_note.objectName(), "infoBanner")
            self.assertIn(expected_word, dlg_s.grouped_note.text())

        set_language("en")
        run_100 = self.run_method(GROUPED_GRAPH, {
            "Variables": cols, "Row titles": "Visita", "Interval": "None", "Placement of groups": PERCENT_STACKED,
        })
        dlg_100 = GraphFormatDialog(window, run_100.result.figure.axes[0], {},
                                    grouped=window.project.grouped_format_inputs(run_100))
        self.addCleanup(dlg_100.deleteLater)
        self.assertFalse(dlg_100.grouped_draw.isEnabled())

        # Individual points & Floating range keep current behavior and show disabled explanation
        for style in (POINTS, RANGE):
            run_i = self.run_method(GROUPED_GRAPH, {
                "Variables": cols, "Row titles": "Visita", "Graph style": style, "Placement of groups": INTERLEAVED,
            })
            dlg_i = GraphFormatDialog(window, run_i.result.figure.axes[0], {},
                                      grouped=window.project.grouped_format_inputs(run_i))
            self.addCleanup(dlg_i.deleteLater)
            self.assertFalse(dlg_i.grouped_draw.isEnabled())
            self.assertFalse(dlg_i.grouped_note.isHidden())

        # AnalysisDialog confirmation when switching from overrides to Stacked
        run_mix = self.run_method(GROUPED_GRAPH, {
            "Variables": cols, "Row titles": "Visita", "Interval": "SEM",
            "Placement of groups": INTERLEAVED,
        })
        dlg_mix = GraphFormatDialog(window, run_mix.result.figure.axes[0], window.project.format_inputs(run_mix)[0],
                                    grouped=window.project.grouped_format_inputs(run_mix))
        self.addCleanup(dlg_mix.deleteLater)
        dlg_mix.selector.setCurrentIndex(1)
        dlg_mix.grouped_draw.set(LINE_SYMBOLS)
        dlg_mix.accept()
        window.project.apply_format(run_mix, dlg_mix.result,
                                    grouped_update=dlg_mix.grouped_update, grouped_result=dlg_mix.grouped_result)
        adlg = AnalysisDialog(window, window.project.tables[run_mix.title].frame(), current=(GROUPED_GRAPH, run_mix.options))
        self.addCleanup(adlg.deleteLater)
        adlg.controls["Placement of groups"][1].setCurrentIndex(adlg.controls["Placement of groups"][1].findData(STACKED))
        adlg.controls["Interval"][1].setCurrentIndex(adlg.controls["Interval"][1].findData("None"))
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No) as q_no:
            adlg.accept()
            self.assertTrue(q_no.called)
            self.assertIsNone(adlg.result)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes) as q_yes:
            adlg.accept()
            self.assertTrue(q_yes.called)
            self.assertIsNotNone(adlg.result)
            self.assertEqual(adlg.result[1][SERIES_STYLE], {})

        # A committed recipe change must not let old Drawing history restore Interleaved.
        index = window.project.runs.index(run_mix)
        frame = window.project.input_frame(run_mix)
        candidate = window.project.candidate(run_mix.title, GROUPED_GRAPH, adlg.result[1], index=index)
        window.calculate_candidate(candidate, frame, index)
        self.wait()
        window.open_sheet(("graph", index))
        window.undo()
        self.assertEqual(candidate.options["Placement of groups"], STACKED)
        self.assertNotIn(SERIES_STYLE, candidate.options)

    def test_grouped_series_dollar_titles_summaries_and_reordered_columns(self):
        from analisi.category_graphs import GROUPED_GRAPH, INTERLEAVED, LINE_SYMBOLS, SERIES_STYLE
        from analisi.presentation import graph_series
        from trama_qt.graph_format import GraphFormatDialog

        window = self.window
        sum_df = pd.DataFrame({
            "Visita": ["$V1", "V$2", "$100 V3", "V4$"],
            "Controllo [Mean]": [2.0, 3.0, 4.0, 5.0],
            "Controllo [SEM]": [1.0, 1.0, 1.0, 1.0],
            "Controllo [N]": [2, 2, 2, 2],
            "Trattamento [Mean]": [4.0, 8.0, float("nan"), 10.0],
            "Trattamento [SEM]": [1.0, 1.0, float("nan"), 1.0],
            "Trattamento [N]": [2, 2, 0, 2],
        })
        title, = window.project.add_tables({"SumVisite": sum_df})
        window.open_sheet(("data", title))
        self.app.processEvents()
        vars_sum = [c for c in sum_df.columns if c != "Visita"]
        run = self.run_method(GROUPED_GRAPH, {
            "Input": "Precomputed summaries",
            "Variables": vars_sum, "Row titles": "Visita", "Summary error": "SEM",
            "Placement of groups": INTERLEAVED,
        })
        style, xy = window.project.format_inputs(run)
        dlg = GraphFormatDialog(window, run.result.figure.axes[0], style, xy=xy,
                                grouped=window.project.grouped_format_inputs(run))
        self.addCleanup(dlg.deleteLater)
        dlg.texts["title"].setText("Cost $50")
        dlg.selector.setCurrentIndex(1)
        dlg.grouped_draw.set(LINE_SYMBOLS)
        dlg.series_fields["color"].setText("#cc3311")
        dlg.series_fields["label"].setText("Tratt $B")
        dlg.accept()
        window.project.apply_format(run, dlg.result, grouped_update=dlg.grouped_update, grouped_result=dlg.grouped_result)
        ax = run.result.figure.axes[0]
        self.assertEqual([t.get_text() for t in ax.get_xticklabels()], ["$V1", "V$2", "$100 V3", "V4$"])
        self.assertEqual([t.get_text() for t in ax.get_legend().get_texts()], ["Controllo", "Tratt $B"])
        self.assertEqual(run.options[SERIES_STYLE], {"Trattamento": LINE_SYMBOLS})

        # Reordering selected variables keeps Trattamento drawing override and formatting
        reordered = [
            "Trattamento [Mean]", "Trattamento [SEM]", "Trattamento [N]",
            "Controllo [Mean]", "Controllo [SEM]", "Controllo [N]",
        ]
        cand = window.project.candidate(title, GROUPED_GRAPH, {**run.options, "Variables": reordered},
                                        index=window.project.runs.index(run))
        self.assertEqual(cand.options[SERIES_STYLE], {"Trattamento": LINE_SYMBOLS})
        self.assertEqual(cand.style["series"]["grouped:1:Trattamento"]["color"], "#cc3311")

        # Inspector color edit on Trattamento supports Undo and Redo cleanly too
        window.open_sheet(("graph", window.project.runs.index(run)))
        self.app.processEvents()
        window.toggle_inspector()
        self.app.processEvents()
        inspector = window.inspector
        self.assertIsNotNone(inspector)
        inspector.selector.setCurrentIndex(1)
        inspector.fields["color"].setText("#1166aa")
        inspector._now("element:color")
        self.assertTrue(inspector.apply())
        self.assertEqual(run.style["series"]["grouped:1:Trattamento"]["color"], "#1166aa")
        window.undo()
        self.app.processEvents()
        self.assertEqual(run.style["series"]["grouped:1:Trattamento"]["color"], "#cc3311")
        window.undo(redo=True)
        self.app.processEvents()
        self.assertEqual(run.style["series"]["grouped:1:Trattamento"]["color"], "#1166aa")

        # Keyboard & dark theme check: Tab reaches controls, non-primary buttons have no autoDefault, dark stylesheet loads
        dlg_kb = GraphFormatDialog(window, run.result.figure.axes[0], window.project.format_inputs(run)[0],
                                   grouped=window.project.grouped_format_inputs(run))
        self.addCleanup(dlg_kb.deleteLater)
        dlg_kb.tabs.setCurrentIndex(2)
        dlg_kb.show()
        self.app.processEvents()
        self.assertFalse(dlg_kb.preview_button.autoDefault())
        self.assertFalse(dlg_kb.preview_button.isDefault())
        self.assertLessEqual(dlg_kb.width(), min(1040, dlg_kb.screen().availableGeometry().width() - 32))
        self.assertLessEqual(dlg_kb.height(), 768)
        self.assertTrue(dlg_kb.grouped_draw.focusPolicy() != Qt.FocusPolicy.NoFocus)


if __name__ == "__main__":
    unittest.main()
