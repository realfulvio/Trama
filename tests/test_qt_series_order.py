"""Visual series drawing-order dialog: samples, drag blocks, preview and safe apply."""
from copy import deepcopy
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.colors import to_rgb

try:
    from PySide6.QtCore import QEvent, QMimeData, QPoint, QPointF, Qt
    from PySide6.QtGui import QDragEnterEvent, QDragMoveEvent, QDropEvent
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QWidget
except ImportError:
    QApplication = None

from analisi.axis_breaks import AXIS_BREAKS, segment_axes
from analisi.category_graphs import (
    BARS, GROUPED_SERIES_ORDER, INTERLEAVED, SERIES_PLACEMENT, STACKED, STACK_PREVIOUS, category_graph,
    grouped_graph_metadata,
)
from analisi.graph_legend import LEGEND_OPTIONS_KEY
from analisi.i18n import active_language, set_language
from analisi.point_style import GID_PREFIX, POINTS, point_map, source_record
from analisi.presentation import Layout, apply_style as presentation_apply_style, graph_series
from analisi.series_layers import XY_SERIES_ORDER, xy_layer_groups
from analisi.xy_series import X_ERROR_ARTISTS, XY_METHOD, xy_series

from trama_qt import theme
from trama_qt.project import Project, compute
from trama_qt.series_order import MIME_TYPE, SeriesOrderDialog, SeriesOrderEntry
from trama_qt.strings import qt


SERIE = pd.DataFrame({
    "X": [1, 2, 3, 4, 5],
    "A": [4, 3, 2, 3, 4], "B": [2, 3, 2, 2, 2], "C": [3, 3, 2, 3, 1],
    "D": [1, 3, 2, 4, 5], "E": [3, 1, 2, 2, 4], "F": [4, 4, 2, 2, 3],
})
BARRE = pd.DataFrame({"Visita": ["T0", "T1", "T2"], "A": [2, 5, 2], "B": [4, 6, 4], "C": [6, 2, 3]})


def xy_result(frame=None, options=None):
    settings = options or {"X": "X", "Y columns": list("ABCDEF")}
    result = xy_series(SERIE if frame is None else frame, settings)
    return SimpleNamespace(figure=result.figure, options=settings, result=result)


def grouped_result(layout=INTERLEAVED, **options):
    settings = {"Variables": list("ABC"), "Row titles": "Visita", "Graph style": BARS,
                "Placement of groups": layout, **options}
    result = category_graph(BARRE, settings, grouped=True)
    return SimpleNamespace(figure=result.figure, options=settings, result=result)


def actual_xy_order(figure):
    """Read the real drawing order from the live artist z-orders, not from the stored style."""
    series = graph_series(figure.axes[0])
    ranked = []
    for index, item in enumerate(series):
        artist = item.artist
        patches = getattr(artist, "patches", None)
        zorder = patches[0].get_zorder() if patches else artist.get_zorder()
        ranked.append((float(zorder), index, item.name))
    return [name for _zorder, _index, name in sorted(ranked)]


def figure_state(figure):
    axes_state = []
    for axes in figure.axes:
        legend = axes.get_legend()
        axes_state.append({
            "xlim": axes.get_xlim(), "ylim": axes.get_ylim(), "title": axes.get_title(),
            "series": [(item.key, item.kind, item.name,
                        (getattr(item.artist, "get_zorder", lambda: None)() if not hasattr(item.artist, "patches")
                         else [patch.get_zorder() for patch in item.artist.patches]))
                       for item in graph_series(axes)],
            "legend": ([text.get_text() for text in legend.get_texts()] if legend is not None else None),
            "legend_title": legend.get_title().get_text() if legend is not None else None,
        })
    figure.set_canvas(FigureCanvasAgg(figure))
    figure.canvas.draw()
    data, size = figure.canvas.print_to_buffer()
    return {"axes": axes_state, "size": size, "render": bytes(data)}


def image_bytes(image):
    return bytes(image.constBits())


class FakeParent(QWidget):
    def __init__(self):
        super().__init__()
        self.shortcut_calls = 0

    def show_shortcuts(self):
        self.shortcut_calls += 1


@unittest.skipIf(QApplication is None, "PySide6 required")
class SeriesOrderDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["trama-qt-series-order"])
        theme.load_fonts()
        theme.apply(cls.app, dark=False)

    def setUp(self):
        self._language = active_language()
        set_language("it")
        self.addCleanup(set_language, self._language)
        self._dark = theme.STATE["dark"]
        self.addCleanup(theme.apply, self.app, dark=self._dark)
        theme.set_mode("light", self.app, remember=False)
        self.folder = tempfile.TemporaryDirectory(prefix="trama-order-test-")
        self.addCleanup(self.folder.cleanup)

    # -- helpers ----------------------------------------------------------------------------------
    def open_dialog(self, figure, *, grouped=False, items=None, defaults=None, options=None, style=None,
                    parent=None, primary=None):
        axes = figure.axes[0] if primary is None else primary
        if grouped:
            metadata = grouped_graph_metadata(axes) or {}
            names = list(metadata.get("series_order") or [item.name for item in (items or [])])
            items = items if items is not None else [SeriesOrderEntry(name, name) for name in names]
            defaults = defaults if defaults is not None else [(axes, list(items))]
            groups = [(axes, list(items))]
        else:
            series = graph_series(axes)
            previous = list((style or {}).get(XY_SERIES_ORDER, ()))
            groups = [(axes, [item for item in group]) for axes, group in xy_layer_groups(figure, series, previous)]
            defaults = [(axes, [item for item in group]) for axes, group in xy_layer_groups(figure, series)]
            if items is not None:
                groups = [(axes, list(items))]
                defaults = [(axes, list(items))]
        dialog = SeriesOrderDialog(parent, groups, defaults, axes, grouped=grouped,
                                   preview_options=options, preview_style=style)
        self.addCleanup(self._cleanup_dialog, dialog)
        dialog.show()
        self.app.processEvents()
        return dialog

    def _cleanup_dialog(self, dialog):
        try:
            dialog.reject()
            dialog.deleteLater()
            self.app.processEvents()
        except RuntimeError:
            pass

    def row_center(self, dialog, row):
        rect = dialog.list.visualItemRect(dialog.list.item(row))
        return dialog.list.viewport().mapToGlobal(rect.center())

    def synthetic_drag(self, dialog, keys, point, *, enter=True, move=True, drop=False, mime=None):
        mime = mime or dialog.drag_mime(keys)
        if enter:
            event = QDragEnterEvent(point, Qt.DropAction.MoveAction, mime, Qt.MouseButton.LeftButton,
                                    Qt.KeyboardModifier.NoModifier)
            dialog.list.dragEnterEvent(event)
            self.assertTrue(event.isAccepted())
        if move:
            event = QDragMoveEvent(point, Qt.DropAction.MoveAction, mime, Qt.MouseButton.LeftButton,
                                   Qt.KeyboardModifier.NoModifier)
            dialog.list.dragMoveEvent(event)
            self.assertTrue(event.isAccepted())
        if drop:
            event = QDropEvent(QPointF(point), Qt.DropAction.MoveAction, mime, Qt.MouseButton.LeftButton,
                               Qt.KeyboardModifier.NoModifier, QEvent.Type.Drop)
            dialog.list.dropEvent(event)
            return event
        return None

    # -- tests ------------------------------------------------------------------------------------
    def test_initial_focus_samples_badges_and_accessibility(self):
        result = xy_result()
        dialog = self.open_dialog(result.figure, options=result.options)
        self.assertIs(dialog.focusWidget(), dialog.list)
        self.assertEqual(dialog.list.currentRow(), 0)
        self.assertEqual([dialog.list.item(i).text() for i in range(dialog.list.count())], list("ABCDEF"))
        self.assertEqual(len(dialog.sample_images), 6)
        self.assertTrue(all(not image.isNull() for image in dialog.sample_images.values()))
        self.assertNotEqual(image_bytes(dialog.sample_images["xy:1:A"]),
                            image_bytes(dialog.sample_images["xy:1:B"]))
        self.assertIn("#1f77b4", dialog.sample_descriptions["xy:1:A"])
        self.assertIn(":o:", dialog.sample_descriptions["xy:1:A"])
        accessible = [dialog.list.item(i).data(Qt.ItemDataRole.AccessibleTextRole) for i in range(6)]
        self.assertEqual(len(set(accessible)), 6)
        self.assertTrue(accessible[0].startswith("A, "))
        self.assertIn(qt("qt.series_order_axis"), accessible[0])
        self.assertIn(qt("qt.series_order_background"), accessible[0])
        self.assertIn(qt("qt.series_order_foreground"), accessible[-1])
        self.assertIn(qt("qt.series_order_level", number=3), accessible[2])
        self.assertEqual(dialog.row_meta("xy:1:A", 0), (qt("qt.series_order_axis"), qt("qt.series_order_background")))
        self.assertEqual(dialog.row_meta("xy:1:C", 2), (qt("qt.series_order_axis"), qt("qt.series_order_level", number=3)))
        self.assertEqual(dialog.row_meta("xy:1:F", 5), (qt("qt.series_order_axis"), qt("qt.series_order_foreground")))
        self.assertIn("A", dialog.list.item(0).toolTip())
        self.assertIn(qt("qt.series_order_sample_tooltip", name="A"), dialog.list.item(0).toolTip())
        self.assertEqual(len(dialog.preview.images), 1)
        self.assertTrue(dialog.preview_state["exact"])

    def test_duplicate_long_and_literal_names_remain_distinguishable(self):
        result = xy_result()
        long_name = "Stesso $x$ " + "è" * 120
        items = [SeriesOrderEntry("xy:1:A", "Stesso"), SeriesOrderEntry("xy:1:B", "Stesso")]
        dialog = self.open_dialog(result.figure, items=items, options=result.options)
        self.assertEqual([dialog.list.item(i).text() for i in range(2)], ["Stesso", "Stesso"])
        first = dialog.list.item(0).data(Qt.ItemDataRole.AccessibleTextRole)
        second = dialog.list.item(1).data(Qt.ItemDataRole.AccessibleTextRole)
        self.assertNotEqual(first, second)
        self.assertIn(qt("qt.series_order_background"), first)
        self.assertIn(qt("qt.series_order_foreground"), second)
        self.assertNotEqual(image_bytes(dialog.sample_images["xy:1:A"]),
                            image_bytes(dialog.sample_images["xy:1:B"]))
        dialog.reject()
        items = [SeriesOrderEntry("xy:1:A", long_name), SeriesOrderEntry("xy:1:B", "Stesso")]
        dialog = self.open_dialog(result.figure, items=items, options=result.options)
        accessible = dialog.list.item(0).data(Qt.ItemDataRole.AccessibleTextRole)
        self.assertTrue(accessible.startswith(long_name + ", "))
        self.assertIn("$x$", accessible)
        self.assertIn(long_name, dialog.list.item(0).toolTip())
        self.assertIn("Stesso", dialog.list.item(1).text())
        dialog.reject()

    def test_mouse_selection_keyboard_moves_buttons_tab_enter_escape_and_close(self):
        result = xy_result()
        before = figure_state(result.figure)
        parent = FakeParent()
        dialog = self.open_dialog(result.figure, options=result.options, parent=parent)
        dialog.activateWindow()
        self.app.processEvents()
        listbox = dialog.list
        # Ctrl+click selects non-adjacent rows; Shift+click extends.
        QTest.mouseClick(listbox.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         listbox.visualItemRect(listbox.item(1)).center())
        QTest.mouseClick(listbox.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ControlModifier,
                         listbox.visualItemRect(listbox.item(3)).center())
        self.app.processEvents()
        self.assertEqual(listbox.selected_keys(), ["xy:1:B", "xy:1:D"])
        QTest.keyClick(listbox, Qt.Key.Key_Down, Qt.KeyboardModifier.AltModifier)
        self.app.processEvents()
        self.assertEqual([listbox.item(i).text() for i in range(6)], list("ACBEDF"))
        self.assertEqual(listbox.selected_keys(), ["xy:1:B", "xy:1:D"])
        QTest.keyClick(listbox, Qt.Key.Key_Up, Qt.KeyboardModifier.AltModifier)
        self.app.processEvents()
        self.assertEqual([listbox.item(i).text() for i in range(6)], list("ABCDEF"))
        QTest.keyClick(listbox, Qt.Key.Key_End, Qt.KeyboardModifier.AltModifier)
        self.app.processEvents()
        self.assertEqual([listbox.item(i).text() for i in range(6)], list("ACEFBD"))
        QTest.keyClick(listbox, Qt.Key.Key_Home, Qt.KeyboardModifier.AltModifier)
        self.app.processEvents()
        self.assertEqual([listbox.item(i).text() for i in range(6)], list("BDACEF"))
        # Contiguous block moves without inversion.
        dialog.reset()
        self.app.processEvents()
        listbox.setCurrentRow(2)
        listbox.item(3).setSelected(True)
        QTest.keyClick(listbox, Qt.Key.Key_Down, Qt.KeyboardModifier.AltModifier)
        self.app.processEvents()
        self.assertEqual([listbox.item(i).text() for i in range(6)], list("ABECDF"))
        self.assertEqual(listbox.selected_keys(), ["xy:1:C", "xy:1:D"])
        # Buttons: first row has Tab -> Move forward; top/bottom compact the selection.
        dialog.reset()
        self.app.processEvents()
        listbox.setFocus()
        self.assertTrue(dialog.front.isEnabled())
        self.assertFalse(dialog.back.isEnabled())
        self.assertFalse(dialog.top.isEnabled())
        self.assertTrue(dialog.bottom.isEnabled())
        QTest.keyClick(listbox, Qt.Key.Key_Tab)
        self.app.processEvents()
        self.assertIs(dialog.focusWidget(), dialog.front)
        dialog.front.click()
        self.app.processEvents()
        self.assertEqual([listbox.item(i).text() for i in range(6)], list("BACDEF"))
        listbox.setCurrentRow(2)
        dialog.top.click()
        self.app.processEvents()
        self.assertEqual([listbox.item(i).text() for i in range(6)], list("CBADEF"))
        dialog.bottom.click()
        self.app.processEvents()
        self.assertEqual([listbox.item(i).text() for i in range(6)], list("BADEFC"))
        # F1 uses the parent's real shortcut hook; Esc rejects and the figure is untouched.
        QTest.keyClick(listbox, Qt.Key.Key_F1)
        self.app.processEvents()
        self.assertEqual(parent.shortcut_calls, 1)
        QTest.keyClick(listbox, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertIsNone(dialog.order)
        self.assertFalse(dialog.isVisible())
        self.assertEqual(figure_state(result.figure), before)
        # Enter confirms through the default Apply button, after a keyboard move.
        dialog = self.open_dialog(result.figure, options=result.options)
        dialog.activateWindow()
        listbox = dialog.list
        listbox.setCurrentRow(1)
        listbox.item(3).setSelected(True)
        QTest.keyClick(listbox, Qt.Key.Key_End, Qt.KeyboardModifier.AltModifier)
        self.app.processEvents()
        QTest.keyClick(listbox, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertIsNotNone(dialog.order)
        self.assertFalse(dialog.isVisible())
        self.assertEqual(dialog.order, ["xy:1:A", "xy:1:C", "xy:1:E", "xy:1:F", "xy:1:B", "xy:1:D"])
        self.assertEqual(figure_state(result.figure), before)
        # The X button rejects without applying.
        dialog = self.open_dialog(result.figure, options=result.options)
        dialog.list.setCurrentRow(1)
        dialog.front.click()
        dialog.close()
        self.app.processEvents()
        self.assertIsNone(dialog.order)
        self.assertEqual(figure_state(result.figure), before)

    def test_drag_block_indicator_drop_outside_cancel_and_preview_front(self):
        result = xy_result()
        before = figure_state(result.figure)
        dialog = self.open_dialog(result.figure, options=result.options)
        dialog.list.setCurrentRow(1)
        dialog.list.item(3).setSelected(True)
        self.app.processEvents()
        initial_front = dialog.preview_state["groups"][0]["front_key"]
        initial_pixel = dialog.preview_state["groups"][0]["overlap_pixel"]
        self.assertEqual(initial_front, "xy:1:F")
        image = dialog.preview.images[0][1]
        self.assertEqual(tuple(image.pixelColor(*initial_pixel).getRgb()[:3]), tuple(round(v * 255) for v in to_rgb("#8c564b")))
        # A real drag event sequence moves B and D after F; the indicator is shown at the gap.
        dialog.list.verticalScrollBar().setValue(dialog.list.verticalScrollBar().maximum())
        self.app.processEvents()
        pos = QPoint(80, dialog.list.viewport().height() - 2)
        self.assertGreater(pos.y(), dialog.list.visualItemRect(dialog.list.item(5)).center().y())
        self.synthetic_drag(dialog, ["xy:1:B", "xy:1:D"], pos)
        self.assertIsNotNone(dialog.list.drop_indicator_y)
        self.assertEqual(dialog.list.drop_gap, 4)
        self.assertTrue(dialog.list.is_dragging())
        self.assertEqual([dialog.list.item(i).text() for i in range(6)], list("ABCDEF"))
        self.assertEqual(figure_state(result.figure), before)
        drop_mime = dialog.drag_mime(["xy:1:B", "xy:1:D"])
        event = QDropEvent(QPointF(pos), Qt.DropAction.MoveAction, drop_mime,
                           Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QEvent.Type.Drop)
        dialog.list.dropEvent(event)
        self.app.processEvents()
        self.assertTrue(event.isAccepted())
        self.assertEqual([dialog.list.item(i).text() for i in range(6)], list("ACEFBD"))
        self.assertEqual(dialog.list.selected_keys(), ["xy:1:B", "xy:1:D"])
        self.assertEqual(dialog.list.currentRow(), 4)
        self.assertIsNone(dialog.list.drop_indicator_y)
        self.assertFalse(dialog.list.is_dragging())
        self.assertEqual(figure_state(result.figure), before)
        self.assertEqual(dialog.preview_order_by_axis[0], ["xy:1:A", "xy:1:C", "xy:1:E", "xy:1:F", "xy:1:B", "xy:1:D"])
        self.assertEqual(dialog.preview_state["groups"][0]["front_key"], "xy:1:F")  # still the previous valid preview
        QTest.qWait(dialog.PREVIEW_DELAY_MS + 120)
        self.app.processEvents()
        self.assertEqual(dialog.preview_state["groups"][0]["front_key"], "xy:1:D")
        pixel = dialog.preview_state["groups"][0]["overlap_pixel"]
        image = dialog.preview.images[0][1]
        self.assertEqual(image.pixelColor(*pixel).getRgb()[:3], (214, 39, 40))
        # Drop on the same gap, on an invalid MIME or outside the list changes nothing.
        dialog.reset()
        dialog.flush_preview()
        self.app.processEvents()
        before_order = [dialog.list.item(i).text() for i in range(6)]
        same_mime = dialog.drag_mime(["xy:1:A"])
        same = QDropEvent(QPointF(QPoint(80, 3)), Qt.DropAction.MoveAction, same_mime,
                          Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QEvent.Type.Drop)
        dialog.list.dropEvent(same)
        self.assertFalse(same.isAccepted())
        self.assertEqual([dialog.list.item(i).text() for i in range(6)], before_order)
        outside_mime = dialog.drag_mime(["xy:1:A"])
        outside = QDropEvent(QPointF(QPoint(-10, -10)), Qt.DropAction.MoveAction, outside_mime,
                             Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QEvent.Type.Drop)
        dialog.list.dropEvent(outside)
        self.assertFalse(outside.isAccepted())
        self.assertEqual([dialog.list.item(i).text() for i in range(6)], before_order)
        invalid = QMimeData()
        invalid.setText("A")
        bad = QDropEvent(QPointF(QPoint(80, 200)), Qt.DropAction.MoveAction, invalid,
                         Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QEvent.Type.Drop)
        dialog.list.dropEvent(bad)
        self.assertFalse(bad.isAccepted())
        self.assertEqual([dialog.list.item(i).text() for i in range(6)], before_order)
        # A MIME from another dialog (or another axis) is inert.
        other = self.open_dialog(result.figure, options=result.options)
        other.list.setCurrentRow(0)
        cross = other.drag_mime(["xy:1:A"])
        enter = QDragEnterEvent(QPoint(50, 80), Qt.DropAction.MoveAction, cross, Qt.MouseButton.LeftButton,
                                Qt.KeyboardModifier.NoModifier)
        other.list.dragEnterEvent(enter)
        self.assertTrue(enter.isAccepted())  # same dialog token/group, valid for its own list
        second = self.open_dialog(result.figure, options=result.options)
        enter = QDragEnterEvent(QPoint(50, 80), Qt.DropAction.MoveAction, cross, Qt.MouseButton.LeftButton,
                                Qt.KeyboardModifier.NoModifier)
        second.list.dragEnterEvent(enter)
        self.assertFalse(enter.isAccepted())
        self.assertEqual([second.list.item(i).text() for i in range(6)], before_order)
        # Esc / cancel during a drag abandons it without any order change.
        dialog.list.setCurrentRow(1)
        dialog.list.item(3).setSelected(True)
        self.synthetic_drag(dialog, ["xy:1:B", "xy:1:D"], QPoint(80, 200))
        self.assertIsNotNone(dialog.list.drop_indicator_y)
        QTest.keyClick(dialog.list, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertIsNone(dialog.list.drop_indicator_y)
        self.assertFalse(dialog.list.is_dragging())
        abandoned_mime = dialog.drag_mime(["xy:1:B", "xy:1:D"])
        abandoned = QDropEvent(QPointF(QPoint(80, 200)), Qt.DropAction.MoveAction, abandoned_mime,
                               Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QEvent.Type.Drop)
        dialog.list.dropEvent(abandoned)
        self.assertFalse(abandoned.isAccepted())
        self.assertEqual([dialog.list.item(i).text() for i in range(6)], before_order)
        # A new drag after the cancellation starts cleanly and still leaves the live figure untouched.
        dialog.list.verticalScrollBar().setValue(dialog.list.verticalScrollBar().maximum())
        self.app.processEvents()
        end_pos = QPoint(80, dialog.list.viewport().height() - 2)
        self.synthetic_drag(dialog, ["xy:1:B", "xy:1:D"], end_pos)
        resumed_mime = dialog.drag_mime(["xy:1:B", "xy:1:D"])
        resumed = QDropEvent(QPointF(end_pos), Qt.DropAction.MoveAction, resumed_mime, Qt.MouseButton.LeftButton,
                             Qt.KeyboardModifier.NoModifier, QEvent.Type.Drop)
        dialog.list.dropEvent(resumed)
        self.assertTrue(resumed.isAccepted())
        self.assertEqual([dialog.list.item(i).text() for i in range(6)], list("ACEFBD"))
        self.assertEqual(dialog.list.selected_keys(), ["xy:1:B", "xy:1:D"])
        self.assertEqual(figure_state(result.figure), before)

    def test_drag_start_payload_and_autoscroll_beyond_visible_rows(self):
        # The mouse move starts a real QDrag payload with the selected block; a fake drag also lets us
        # inspect it without needing a desktop drag loop.
        result = xy_result()
        dialog = self.open_dialog(result.figure, options=result.options)
        dialog.activateWindow()
        listbox = dialog.list
        response = {"payload": None}

        class FakeDrag:
            def __init__(self, parent):
                self.mime = None

            def setMimeData(self, mime):
                self.mime = mime

            def setPixmap(self, pixmap):
                self.pixmap = pixmap

            def setHotSpot(self, point):
                self.hotspot = point

            def exec(self, *args):
                import json
                response["payload"] = json.loads(bytes(self.mime.data(MIME_TYPE)).decode("utf-8"))
                return Qt.DropAction.IgnoreAction

        listbox.setCurrentRow(1)
        listbox.item(3).setSelected(True)
        start = listbox.visualItemRect(listbox.item(1)).center()
        with patch("trama_qt.series_order.QDrag", FakeDrag):
            QTest.mousePress(listbox.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
            self.app.processEvents()
            QTest.mouseMove(listbox.viewport(), start + QPoint(0, 20))
            self.app.processEvents()
            QTest.mouseRelease(listbox.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                               start + QPoint(0, 20))
        self.app.processEvents()
        self.assertEqual(response["payload"]["keys"], ["xy:1:B", "xy:1:D"])
        self.assertEqual(response["payload"]["group"], dialog.group_token(0))
        self.assertEqual(len(response["payload"]["dialog"]), 32)
        self.assertFalse(listbox.is_dragging())
        self.assertEqual([listbox.item(i).text() for i in range(6)], list("ABCDEF"))
        # A long list scrolled outside the initial viewport can be reached by autoscroll and dropped at the end.
        frame = pd.DataFrame({"X": [0, 1, 2], **{f"S{i:03}": [i, i + 1, i + 2] for i in range(1, 26)}})
        long_options = {"X": "X", "Y columns": [f"S{i:03}" for i in range(1, 26)]}
        long_result = SimpleNamespace(figure=xy_series(frame, long_options).figure, options=long_options)
        big = self.open_dialog(long_result.figure, options=long_result.options)
        big.show()
        self.app.processEvents()
        big.list.verticalScrollBar().setValue(0)
        big.list.setCurrentRow(0)
        first_key = big.list.item(0).data(Qt.ItemDataRole.UserRole)
        bottom = QPoint(120, big.list.viewport().height() - 8)
        self.synthetic_drag(big, [first_key], bottom)
        self.assertGreater(big.list.verticalScrollBar().maximum(), 0)
        big.list._last_drag_pos = bottom
        for _ in range(80):
            big.list._autoscroll_step()
        self.assertGreater(big.list.verticalScrollBar().value(), 0)
        big.list.verticalScrollBar().setValue(big.list.verticalScrollBar().maximum())
        big.list._update_drop_preview(bottom)
        end_mime = big.drag_mime([first_key])
        event = QDropEvent(QPointF(bottom), Qt.DropAction.MoveAction, end_mime,
                           Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QEvent.Type.Drop)
        big.list.dropEvent(event)
        self.app.processEvents()
        self.assertTrue(event.isAccepted())
        self.assertEqual(big.list.item(big.list.count() - 1).data(Qt.ItemDataRole.UserRole), first_key)
        self.assertEqual(big.list.selected_keys(), [first_key])

    def test_preview_debounce_obsolete_updates_and_dual_axis_independence(self):
        result = xy_result(options={"X": "X", "Y columns": list("ABCDEF"), "Series side": {"E": "Right", "F": "Right"}})
        figure = result.figure
        before = figure_state(figure)
        dialog = self.open_dialog(figure, options=result.options, primary=figure.axes[0])
        self.assertEqual(len(dialog.preview.images), 2)
        self.assertEqual([group["caption_key"] for group in dialog.preview_state["groups"]], ["left", "right"])
        self.assertEqual([group["keys"] for group in dialog.preview_state["groups"]],
                         [["xy:1:A", "xy:1:B", "xy:1:C", "xy:1:D"], ["xy:1:E", "xy:1:F"]])
        left_before = image_bytes(dialog.preview.images[0][1])
        right_before = image_bytes(dialog.preview.images[1][1])
        renders = dialog.preview_render_count
        dialog.list.setCurrentRow(0)
        dialog.front.click()
        dialog.front.click()
        self.app.processEvents()
        self.assertEqual(dialog.preview_order_by_axis[0], ["xy:1:B", "xy:1:C", "xy:1:A", "xy:1:D"])
        self.assertEqual(dialog.preview_render_count, renders)  # debounced, not rendered on each click
        QTest.qWait(20)
        dialog.front.click()  # obsolete timer must be restarted and coalesced
        self.assertEqual(dialog.preview_order_by_axis[0], ["xy:1:B", "xy:1:C", "xy:1:D", "xy:1:A"])
        QTest.qWait(dialog.PREVIEW_DELAY_MS + 100)
        self.app.processEvents()
        self.assertEqual(dialog.preview_render_count, renders + 1)
        self.assertEqual(dialog.preview_state["groups"][0]["keys"], ["xy:1:B", "xy:1:C", "xy:1:D", "xy:1:A"])
        self.assertEqual(dialog.preview_state["groups"][1]["keys"], ["xy:1:E", "xy:1:F"])
        left_after = image_bytes(dialog.preview.images[0][1])
        right_after = image_bytes(dialog.preview.images[1][1])
        self.assertNotEqual(left_after, left_before)
        self.assertEqual(right_after, right_before)  # the right axis is untouched by left-axis edits
        # Switch to the right axis; its order changes independently, then switch back twice.
        dialog.axis.setCurrentIndex(1)
        self.app.processEvents()
        self.assertEqual([dialog.list.item(i).text() for i in range(2)], ["E", "F"])
        dialog.list.setCurrentRow(1)
        dialog.back.click()
        self.app.processEvents()
        self.assertEqual([dialog.list.item(i).text() for i in range(2)], ["F", "E"])
        dialog.axis.setCurrentIndex(0)
        self.assertEqual([dialog.list.item(i).text() for i in range(4)], ["B", "C", "D", "A"])
        dialog.axis.setCurrentIndex(1)
        self.assertEqual([dialog.list.item(i).text() for i in range(2)], ["F", "E"])
        # Cross-axis drop token is rejected even within the same dialog.
        cross_mime = QMimeData()
        import json
        cross_mime.setData(MIME_TYPE, json.dumps({"dialog": dialog.dialog_token, "group": dialog.group_token(0),
                                                   "keys": ["xy:1:B"]}).encode("utf-8"))
        enter = QDragEnterEvent(QPoint(60, 120), Qt.DropAction.MoveAction, cross_mime,
                                Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        dialog.list.dragEnterEvent(enter)
        self.assertFalse(enter.isAccepted())
        self.assertFalse(dialog.drop_selected_at(0, source_keys=["xy:1:B"], source_group=dialog.group_token(0)))
        self.assertEqual([dialog.list.item(i).text() for i in range(2)], ["F", "E"])
        dialog.flush_preview()
        self.assertEqual(dialog.preview_state["groups"][0]["keys"], ["xy:1:B", "xy:1:C", "xy:1:D", "xy:1:A"])
        self.assertEqual(dialog.preview_state["groups"][1]["keys"], ["xy:1:F", "xy:1:E"])
        self.assertEqual(figure_state(figure), before)
        dialog.accept()
        self.assertEqual(dialog.order, ["xy:1:B", "xy:1:C", "xy:1:D", "xy:1:A", "xy:1:F", "xy:1:E"])
        # Restore acts on the draft of every axis, without confirming or touching the live figure.
        reset_dialog = self.open_dialog(figure, options=result.options, primary=figure.axes[0])
        reset_dialog.list.setCurrentRow(0)
        reset_dialog.front.click()
        reset_dialog.front.click()
        reset_dialog.axis.setCurrentIndex(1)
        reset_dialog.list.setCurrentRow(1)
        reset_dialog.back.click()
        self.app.processEvents()
        self.assertEqual(reset_dialog.preview_order_by_axis[0], ["xy:1:B", "xy:1:C", "xy:1:A", "xy:1:D"])
        self.assertEqual(reset_dialog.preview_order_by_axis[1], ["xy:1:F", "xy:1:E"])
        reset_dialog.reset()
        self.app.processEvents()
        reset_dialog.flush_preview()
        self.assertTrue(reset_dialog.use_default)
        reset_dialog.axis.setCurrentIndex(0)
        self.app.processEvents()
        self.assertEqual([reset_dialog.list.item(i).text() for i in range(4)], ["A", "B", "C", "D"])
        reset_dialog.axis.setCurrentIndex(1)
        self.app.processEvents()
        self.assertEqual([reset_dialog.list.item(i).text() for i in range(2)], ["E", "F"])
        self.assertEqual(reset_dialog.preview_order_by_axis[0], ["xy:1:A", "xy:1:B", "xy:1:C", "xy:1:D"])
        self.assertEqual(reset_dialog.preview_order_by_axis[1], ["xy:1:E", "xy:1:F"])
        reset_dialog.reject()
        self.assertEqual(figure_state(figure), before)

    def test_grouped_interleaved_and_stacked_previews_match_final_geometry(self):
        for layout, key_order in ((INTERLEAVED, ["C", "A", "B"]), (STACKED, ["C", "A", "B"])):
            with self.subTest(layout=layout):
                result = grouped_result(layout)
                dialog = self.open_dialog(result.figure, grouped=True, options=result.options)
                self.assertTrue(dialog.preview_state["groups"][0]["exact"])
                self.assertEqual(dialog.preview_state["groups"][0]["layout"], layout)
                self.assertEqual([dialog.list.item(i).data(Qt.ItemDataRole.AccessibleTextRole).split(", ")[2]
                                  for i in range(3)][0].split(" · ")[0],
                                 qt("qt.series_order_stack", number=1) if layout == STACKED
                                 else qt("qt.series_order_slot", number=1))
                before = figure_state(result.figure)
                dialog.list.setCurrentRow(2)
                dialog.top.click()
                self.app.processEvents()
                self.assertEqual([dialog.list.item(i).text() for i in range(3)], ["C", "A", "B"])
                dialog.flush_preview()
                self.assertEqual(figure_state(result.figure), before)
                preview_bars = dialog.preview_state["groups"][0]["bars"]
                final = grouped_result(layout, **{GROUPED_SERIES_ORDER: key_order}).figure
                axes, = final.axes
                meta = grouped_graph_metadata(axes)
                self.assertEqual(meta["series_order"], key_order)
                self.assertEqual([label.get_text() for label in axes.get_legend().get_texts()], ["A", "B", "C"])
                for name in key_order:
                    patches = meta["handles"][name].patches
                    expected = sorted((round(float(p.get_y()), 9), round(float(p.get_height()), 9),
                                       round(float(p.get_x()), 9), round(float(p.get_width()), 9))
                                      for p in patches)
                    preview = sorted((round(rect["bottom"], 9), round(rect["height"], 9),
                                      round(rect["x"], 9), round(rect["width"], 9))
                                     for rect in preview_bars[name])
                    self.assertEqual(preview, expected)
                self.assertNotEqual(dialog.preview.images[0][1].isNull(), True)
                dialog.reject()

    def test_special_rendering_notes_absent_series_and_fallback_samples(self):
        # Error bars and broken axes explain the declared schematic instead of pretending to draw them.
        frame = pd.DataFrame({"X": [1, 2, 3], "DX": [.1, .2, .1], "A": [2, 4, 6], "B": [2, 4, 6], "C": [2, 4, 6]})
        error_options = {"X": "X", "Y columns": list("ABC"), "X error distance": "DX"}
        result = SimpleNamespace(figure=xy_series(frame, error_options).figure, options=error_options)
        dialog = self.open_dialog(result.figure, options=result.options)
        self.assertIn("qt.series_order_preview_limit_errors", dialog.preview_state["notes"])
        self.assertIn(qt("qt.series_order_preview_limit_errors"), dialog.preview_note.text())
        self.assertTrue(dialog.preview_note.isVisible())
        self.assertFalse(dialog.preview_state["exact"])
        self.assertFalse(dialog.preview.images[0][1].isNull())
        dialog.reject()
        break_options = {"X": "X", "Y columns": list("ABC")}
        result = SimpleNamespace(figure=xy_series(frame, break_options).figure, options=break_options)
        presentation_apply_style(result.figure, {AXIS_BREAKS: {
            "axis": "x", "gap": .04, "segments": [{"low": 0, "high": 2, "share": 50}, {"low": 3, "high": 5, "share": 50}]}})
        dialog = self.open_dialog(result.figure, options=result.options)
        self.assertIn("qt.series_order_preview_limit_breaks", dialog.preview_state["notes"])
        self.assertFalse(dialog.preview_state["exact"])
        dialog.reject()
        # A custom grouped placement is a declared schematic too.
        result = grouped_result(INTERLEAVED, **{SERIES_PLACEMENT: {"C": STACK_PREVIOUS}})
        dialog = self.open_dialog(result.figure, grouped=True, options=result.options)
        self.assertIn("qt.series_order_preview_limit_grouped_custom", dialog.preview_state["notes"])
        self.assertFalse(dialog.preview_state["exact"])
        self.assertFalse(dialog.preview.images[0][1].isNull())
        dialog.reject()
        # Without a legend the samples still come from the real artists' styles.
        result = xy_result()
        legend = result.figure.axes[0].get_legend()
        if legend is not None:
            legend.remove()
        dialog = self.open_dialog(result.figure, options=result.options)
        self.assertEqual(len(dialog.sample_images), 6)
        self.assertTrue(all(not image.isNull() for image in dialog.sample_images.values()))
        self.assertEqual(dialog.unsupported_samples, set())
        self.assertEqual(dialog.preview_state["notes"], [])
        dialog.reject()
        # Real point overlays are declared; a saved series order without overlays must not claim points.
        result = xy_result()
        series = next(item for item in graph_series(result.figure.axes[0]) if item.name == "B")
        source = source_record(point_map(series.artist), 0)
        presentation_apply_style(result.figure, {POINTS: [{"series": series.key, "source": source,
                                                           "color": "#ff0000"}]})
        dialog = self.open_dialog(result.figure, options=result.options)
        self.assertIn("qt.series_order_preview_limit_points", dialog.preview_state["notes"])
        self.assertFalse(dialog.preview_state["exact"])
        dialog.reject()
        # A series without a real handle keeps an explicit neutral sample and an accessible explanation.
        items = [SeriesOrderEntry("xy:1:Missing", "Mancante"), SeriesOrderEntry("xy:1:A", "A")]
        dialog = self.open_dialog(result.figure, items=items, options=result.options)
        self.assertEqual(dialog.unsupported_samples, {"xy:1:Missing"})
        self.assertFalse(dialog.sample_images["xy:1:Missing"].isNull())
        self.assertTrue(dialog.sample_hint.isVisible())
        self.assertIn(qt("qt.series_order_sample_unsupported"), dialog.list.item(0).toolTip())
        self.assertIn("qt.series_order_preview_limit_missing", dialog.preview_state["notes"])
        self.assertFalse(dialog.preview_state["exact"])
        dialog.reject()

    def test_grouped_stacked_window_apply_and_reopen(self):
        from trama_qt.window import MainWindow
        window = MainWindow()
        self.addCleanup(self.close_window, window)
        window.show()
        self.app.processEvents()
        project = window.project
        project.add_tables({"Barre": BARRE})
        run = project.candidate("Barre", "Grouped graph", {
            "Variables": list("ABC"), "Row titles": "Visita", "Graph style": BARS,
            "Placement of groups": STACKED})
        project.add_result(run, compute(run, project.input_frame(run)))
        window.show_sheet("graph", 0)
        self.app.processEvents()
        history = len(project.history.changes)

        def apply_top(dialog):
            dialog.show()
            self.app.processEvents()
            self.assertEqual(dialog.preview_state["groups"][0]["layout"], STACKED)
            self.assertTrue(dialog.preview_state["groups"][0]["exact"])
            self.assertIn(qt("qt.series_order_stack", number=1),
                          dialog.list.item(0).data(Qt.ItemDataRole.AccessibleTextRole))
            dialog.list.setCurrentRow(2)
            dialog.top.click()
            self.app.processEvents()
            dialog.accept()
            return SeriesOrderDialog.DialogCode.Accepted

        with patch.object(SeriesOrderDialog, "exec", apply_top):
            window.actions["series_drawing_order"].trigger()
        self.app.processEvents()
        meta = grouped_graph_metadata(run.result.figure.axes[0])
        self.assertEqual(meta["series_order"], ["C", "A", "B"])
        self.assertEqual([text.get_text() for text in run.result.figure.axes[0].get_legend().get_texts()], ["A", "B", "C"])
        self.assertEqual([(round(float(handle.patches[0].get_y()), 6), round(float(handle.patches[0].get_height()), 6))
                          for handle in (meta["handles"][name] for name in ("C", "A", "B"))],
                         [(0.0, 6.0), (6.0, 2.0), (8.0, 4.0)])
        self.assertEqual(len(project.history.changes), history + 1)
        saved = Path(self.folder.name) / "stacked.alab"
        project.save(saved)
        window.close_project()
        window.open_path(saved)
        self.app.processEvents()
        reopened = next(r for r in window.project.runs if r.method == "Grouped graph")
        window.open_sheet(("graph", window.project.runs.index(reopened)))
        deadline = time.monotonic() + 30
        while (window.job is not None or reopened.result is None) and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.02)
        self.app.processEvents()
        restored = grouped_graph_metadata(reopened.result.figure.axes[0])
        self.assertEqual(restored["series_order"], ["C", "A", "B"])
        self.assertEqual([(round(float(handle.patches[0].get_y()), 6), round(float(handle.patches[0].get_height()), 6))
                          for handle in (restored["handles"][name] for name in ("C", "A", "B"))],
                         [(0.0, 6.0), (6.0, 2.0), (8.0, 4.0)])
        self.assertEqual([text.get_text() for text in reopened.result.figure.axes[0].get_legend().get_texts()],
                         ["A", "B", "C"])

    def test_legend_content_and_point_links_survive_order_apply(self):
        from trama_qt.window import MainWindow
        window = MainWindow()
        self.addCleanup(self.close_window, window)
        window.show()
        self.app.processEvents()
        project = window.project
        project.add_tables({"Serie": SERIE})
        run = project.candidate("Serie", XY_METHOD, {"X": "X", "Y columns": list("ABCDEF")})
        project.add_result(run, compute(run, project.input_frame(run)))
        window.show_sheet("graph", 0)
        self.app.processEvents()
        figure = run.result.figure
        b = next(series for series in graph_series(figure.axes[0]) if series.name == "B")
        source = source_record(point_map(b.artist), 0)
        self.assertTrue(project.change_graph_style_option(run, POINTS, [
            {"series": "xy:1:B", "source": source, "color": "#ff0000"}], "test points"))
        self.assertTrue(project.change_graph_style_option(run, LEGEND_OPTIONS_KEY, {
            "title": "Studio", "labels": {"xy:1:B": "Beta"}, "reverse": True}, "test legend"))
        legend = figure.axes[0].get_legend()
        legend_texts = [text.get_text() for text in legend.get_texts()]
        self.assertEqual(legend_texts, ["F", "E", "D", "C", "Beta", "A"])
        self.assertEqual(legend.get_title().get_text(), "Studio")
        points_before = deepcopy(run.style[POINTS])
        source_before = source_record(point_map(b.artist), 0)
        history = len(project.history.changes)

        def apply_order(dialog):
            dialog.show()
            self.app.processEvents()
            dialog.list.setCurrentRow(0)
            dialog.front.click()
            dialog.front.click()
            self.app.processEvents()
            dialog.accept()
            return SeriesOrderDialog.DialogCode.Accepted

        with patch.object(SeriesOrderDialog, "exec", apply_order):
            window.actions["series_drawing_order"].trigger()
        self.app.processEvents()
        self.assertEqual(run.style[XY_SERIES_ORDER], ["xy:1:B", "xy:1:C", "xy:1:A", "xy:1:D", "xy:1:E", "xy:1:F"])
        legend = figure.axes[0].get_legend()
        self.assertEqual([text.get_text() for text in legend.get_texts()], legend_texts)
        self.assertEqual(legend.get_title().get_text(), "Studio")
        self.assertEqual(run.style[POINTS], points_before)
        overlays = [line for line in figure.axes[0].lines if str(line.get_gid() or "").startswith(GID_PREFIX)]
        self.assertEqual(len(overlays), 1)
        self.assertEqual(str(overlays[0].get_gid()), "trama-point-style:xy:1:B:1")
        current_b = next(series for series in graph_series(figure.axes[0]) if series.name == "B")
        self.assertEqual(source_record(point_map(current_b.artist), 0), source_before)
        self.assertLess(current_b.artist.get_zorder(), overlays[0].get_zorder())
        self.assertEqual(len(project.history.changes), history + 1)

    def test_broken_axes_error_bars_and_special_styles_apply(self):
        from trama_qt.window import MainWindow
        window = MainWindow()
        self.addCleanup(self.close_window, window)
        window.show()
        self.app.processEvents()
        project = window.project
        lines = pd.DataFrame({"X": [1, 2, 3, 4, 5], "A": [1, 2, 3, 4, 5], "B": [2, 3, 4, 5, 6],
                              "C": [3, 4, 5, 6, 7]})
        errors = pd.DataFrame({"X": [1, 2, 4], "DX": [.2, .2, .1], "A": [2, 3, 4], "B": [2, 3, 4], "C": [2, 3, 4]})
        project.add_tables({"Linee": lines, "Errori": errors})
        line_run = project.candidate("Linee", XY_METHOD, {"X": "X", "Y columns": ["A", "B", "C"]})
        project.add_result(line_run, compute(line_run, project.input_frame(line_run)))
        error_options = {"X": "X", "Y columns": ["A", "B", "C"], "X error distance": "DX",
                         "Series style": {"B": "Bars", "C": "Bars"}}
        error_run = project.candidate("Errori", XY_METHOD, error_options)
        project.add_result(error_run, compute(error_run, project.input_frame(error_run)))
        breaks = {"axis": "x", "gap": .04, "segments": [{"low": 0, "high": 2, "share": 50},
                                                        {"low": 3, "high": 6, "share": 50}]}
        self.assertTrue(project.change_graph_style_option(line_run, AXIS_BREAKS, breaks, "test breaks"))
        self.assertEqual(len(segment_axes(line_run.result.figure)), 2)
        self.assertFalse(segment_axes(error_run.result.figure))
        notes = {}

        def apply_line(dialog):
            dialog.show()
            self.app.processEvents()
            notes["line"] = list(dialog.preview_state["notes"])
            dialog.list.setCurrentRow(2)
            dialog.top.click()
            self.app.processEvents()
            dialog.accept()
            return SeriesOrderDialog.DialogCode.Accepted

        window.show_sheet("graph", project.runs.index(line_run))
        self.app.processEvents()
        window.update_actions()
        with patch.object(SeriesOrderDialog, "exec", apply_line):
            window.actions["series_drawing_order"].trigger()
        self.app.processEvents()
        self.assertIn("qt.series_order_preview_limit_breaks", notes["line"])
        self.assertEqual(line_run.style[XY_SERIES_ORDER], ["xy:1:C", "xy:1:A", "xy:1:B"])
        self.assertEqual(line_run.style[AXIS_BREAKS], breaks)
        panels = segment_axes(line_run.result.figure)
        self.assertEqual(len(panels), 2)
        names = []
        for panel in panels:
            clones = [line for line in panel.lines if ":xy:1:" in str(line.get_gid() or "")]
            names.append([str(line.get_gid()).rsplit(":", 1)[-1] for line in sorted(clones, key=lambda line: line.get_zorder())])
        self.assertIn(["C", "A", "B"], names)
        self.assertEqual([text.get_text() for text in line_run.result.figure.axes[0].get_legend().get_texts()],
                         ["A", "B", "C"])

        error_order = []

        def apply_errors(dialog):
            dialog.show()
            self.app.processEvents()
            notes["error"] = list(dialog.preview_state["notes"])
            initial_items = [dialog.list.item(i).text() for i in range(dialog.list.count())]
            notes["error_initial"] = initial_items
            dialog.list.setCurrentRow(initial_items.index("C"))
            dialog.top.click()
            self.app.processEvents()
            error_order.extend(dialog.list.item(i).text() for i in range(dialog.list.count()))
            dialog.accept()
            return SeriesOrderDialog.DialogCode.Accepted

        window.show_sheet("graph", project.runs.index(error_run))
        self.app.processEvents()
        window.update_actions()
        with patch.object(SeriesOrderDialog, "exec", apply_errors):
            window.actions["series_drawing_order"].trigger()
        self.app.processEvents()
        self.assertIn("qt.series_order_preview_limit_errors", notes["error"])
        self.assertEqual(notes["error_initial"], ["B", "C", "A"])  # the real initial draw order of bars and line
        self.assertEqual(error_order, ["C", "B", "A"])
        self.assertEqual(error_run.style[XY_SERIES_ORDER], ["xy:1:C", "xy:1:B", "xy:1:A"])
        self.assertEqual(error_run.options["Series style"], {"B": "Bars", "C": "Bars"})
        self.assertEqual(error_run.options["X error distance"], "DX")
        for series in graph_series(error_run.result.figure.axes[0]):
            if series.name in {"B", "C"}:
                for error in getattr(series.artist, X_ERROR_ARTISTS):
                    self.assertEqual(error.get_zorder(), series.artist.patches[0].get_zorder())
        self.assertEqual([text.get_text() for text in error_run.result.figure.axes[0].get_legend().get_texts()],
                         ["A", "B", "C"])
        window.actions["undo"].trigger()
        self.app.processEvents()
        self.assertNotIn(XY_SERIES_ORDER, error_run.style or {})
        window.actions["redo"].trigger()
        self.app.processEvents()
        self.assertEqual(error_run.style[XY_SERIES_ORDER], ["xy:1:C", "xy:1:B", "xy:1:A"])

    def test_literal_dollar_series_names_and_legend_stay_literal(self):
        from trama_qt.window import MainWindow
        frame = pd.DataFrame({"X": [1, 2, 3], "R&D $5": [2, 3, 4], "Caffè": [4, 3, 2], "Dose alta": [1, 2, 3]})
        window = MainWindow()
        self.addCleanup(self.close_window, window)
        window.show()
        self.app.processEvents()
        project = window.project
        project.add_tables({"Dati": frame})
        run = project.candidate("Dati", XY_METHOD, {"X": "X", "Y columns": ["R&D $5", "Caffè", "Dose alta"]})
        project.add_result(run, compute(run, project.input_frame(run)))
        window.show_sheet("graph", 0)
        self.app.processEvents()
        window.update_actions()
        seen = {}

        def drive(dialog):
            dialog.show()
            self.app.processEvents()
            seen["items"] = [dialog.list.item(i).text() for i in range(dialog.list.count())]
            seen["accessible"] = [dialog.list.item(i).data(Qt.ItemDataRole.AccessibleTextRole) for i in range(dialog.list.count())]
            dialog.list.setCurrentRow(0)
            dialog.bottom.click()
            self.app.processEvents()
            dialog.accept()
            return SeriesOrderDialog.DialogCode.Accepted

        with patch.object(SeriesOrderDialog, "exec", drive):
            window.actions["series_drawing_order"].trigger()
        self.app.processEvents()
        self.assertEqual(seen["items"], ["R&D $5", "Caffè", "Dose alta"])
        self.assertTrue(seen["accessible"][0].startswith("R&D $5, "))
        legend = run.result.figure.axes[0].get_legend()
        self.assertEqual([text.get_text() for text in legend.get_texts()], ["R&D $5", "Caffè", "Dose alta"])
        self.assertIn("R&D $5", legend.get_texts()[0].get_text())
        self.assertEqual(run.style[XY_SERIES_ORDER], ["xy:1:Caffè", "xy:1:Dose alta", "xy:1:R&D $5"])

    def test_absent_xy_key_is_retained_and_preview_explains_it(self):
        from trama_qt.window import MainWindow
        window = MainWindow()
        self.addCleanup(self.close_window, window)
        window.show()
        self.app.processEvents()
        project = window.project
        project.add_tables({"Serie": SERIE})
        run = project.candidate("Serie", XY_METHOD, {"X": "X", "Y columns": list("ABCDEF")})
        project.add_result(run, compute(run, project.input_frame(run)))
        window.show_sheet("graph", 0)
        window.show()
        self.app.processEvents()
        previous = ["xy:1:B", "xy:1:Missing", "xy:1:A", "xy:1:C", "xy:1:D", "xy:1:E", "xy:1:F"]
        project.change_graph_style_option(run, XY_SERIES_ORDER, previous, "test presence")
        project.dirty = False
        history = len(project.history.changes)
        seen = {}

        def drive(dialog):
            dialog.show()
            self.app.processEvents()
            seen["notes"] = list(dialog.preview_state["notes"])
            seen["items"] = [dialog.list.item(i).text() for i in range(dialog.list.count())]
            # Move A before B; the stored missing key keeps its previous relative place.
            dialog.list.setCurrentRow(1)
            dialog.back.click()
            self.app.processEvents()
            dialog.accept()
            return SeriesOrderDialog.DialogCode.Accepted

        with patch.object(SeriesOrderDialog, "exec", drive):
            window.actions["series_drawing_order"].trigger()
        self.app.processEvents()
        self.assertIn("qt.series_order_preview_limit_missing", seen["notes"])
        self.assertNotIn("qt.series_order_preview_limit_points", seen["notes"])
        self.assertEqual(run.style[XY_SERIES_ORDER], ["xy:1:A", "xy:1:Missing", "xy:1:B", "xy:1:C", "xy:1:D", "xy:1:E", "xy:1:F"])
        self.assertEqual(len(project.history.changes), history + 1)
        self.assertEqual([text.get_text() for text in run.result.figure.axes[0].get_legend().get_texts()], list("ABCDEF"))

    def test_window_xy_apply_undo_redo_reopen_and_layout_exports(self):
        from trama_qt.window import MainWindow
        window = MainWindow()
        self.addCleanup(self.close_window, window)
        window.show()
        self.app.processEvents()
        project = window.project
        project.add_tables({"Serie": SERIE})
        run = project.candidate("Serie", XY_METHOD, {"X": "X", "Y columns": list("ABCDEF")})
        project.add_result(run, compute(run, project.input_frame(run)))
        window.show_sheet("graph", 0)
        self.app.processEvents()
        project.dirty = False
        history = len(project.history.changes)
        counts = {"applications": 0, "refresh": 0, "plan": 0}
        original_change = project.change_graph_style_option
        original_refresh = window.refresh_runs
        original_plan = project.plan_refresh

        def change(*args, **kwargs):
            counts["applications"] += 1
            return original_change(*args, **kwargs)

        def refresh(*args, **kwargs):
            counts["refresh"] += 1
            return original_refresh(*args, **kwargs)

        def plan(*args, **kwargs):
            counts["plan"] += 1
            return original_plan(*args, **kwargs)

        project.change_graph_style_option = change
        window.refresh_runs = refresh
        project.plan_refresh = plan
        seen = {}

        def drive(dialog):
            dialog.show()
            self.app.processEvents()
            seen["initial"] = [dialog.list.item(i).text() for i in range(dialog.list.count())]
            dialog.list.setCurrentRow(1)
            dialog.list.item(3).setSelected(True)
            dialog.move_to_edge(1)
            self.app.processEvents()
            dialog.flush_preview()
            seen["preview"] = list(dialog.preview_state["orders"]["0"])
            seen["front"] = dialog.preview_state["groups"][0]["front_key"]
            seen["prima_applica"] = actual_xy_order(run.result.figure)
            dialog.accept()
            return SeriesOrderDialog.DialogCode.Accepted

        with patch.object(SeriesOrderDialog, "exec", drive):
            window.actions["series_drawing_order"].trigger()
        self.app.processEvents()
        self.assertEqual(seen["initial"], list("ABCDEF"))
        self.assertEqual(seen["prima_applica"], list("ABCDEF"))
        self.assertEqual(seen["preview"], ["xy:1:A", "xy:1:C", "xy:1:E", "xy:1:F", "xy:1:B", "xy:1:D"])
        self.assertEqual(seen["front"], "xy:1:D")
        self.assertEqual(counts, {"applications": 1, "refresh": 0, "plan": 0})
        self.assertEqual(actual_xy_order(run.result.figure), list("ACEFBD"))
        self.assertEqual(run.style[XY_SERIES_ORDER],
                         ["xy:1:A", "xy:1:C", "xy:1:E", "xy:1:F", "xy:1:B", "xy:1:D"])
        self.assertEqual([text.get_text() for text in run.result.figure.axes[0].get_legend().get_texts()], list("ABCDEF"))
        self.assertEqual(len(project.history.changes), history + 1)
        self.assertTrue(project.dirty)
        window.actions["undo"].trigger()
        self.app.processEvents()
        self.assertEqual(actual_xy_order(run.result.figure), list("ABCDEF"))
        window.actions["redo"].trigger()
        self.app.processEvents()
        self.assertEqual(actual_xy_order(run.result.figure), list("ACEFBD"))
        # A linked layout, reopened project and PNG/PDF/SVG exports keep the drawing order and legend.
        layout_key = project.put_layout(Layout("Ordine serie", 1, [run.reference]))
        saved = Path(self.folder.name) / "order.alab"
        project.save(saved)
        window.close_project()
        window.open_path(saved)
        self.app.processEvents()
        window.open_sheet(("graph", 0))
        deadline = time.monotonic() + 30
        while (window.job is not None or window.project.runs[0].result is None) and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.02)
        self.app.processEvents()
        restored = window.project.runs[0]
        self.assertEqual(actual_xy_order(restored.result.figure), list("ACEFBD"))
        self.assertEqual([text.get_text() for text in restored.result.figure.axes[0].get_legend().get_texts()],
                         list("ABCDEF"))
        layout = window.project.layouts[layout_key]
        self.assertEqual(layout.panels, [restored.reference])
        for suffix, settings in ((".png", {"format": "png", "dpi": 96}), (".pdf", {"format": "pdf"}),
                                 (".svg", {"format": "svg"})):
            target = Path(self.folder.name) / f"layout-order{suffix}"
            window.project.export_layout(layout, target, settings)
            self.assertTrue(target.is_file() and target.stat().st_size > 0, suffix)
            if suffix == ".png":
                from PIL import Image
                with Image.open(target) as image:
                    self.assertGreater(image.width, 50)
                    self.assertGreater(image.height, 50)
            elif suffix == ".pdf":
                self.assertTrue(target.read_bytes().startswith(b"%PDF"))
            else:
                svg = target.read_text(encoding="utf-8")
                keys = ["xy:1:A", "xy:1:C", "xy:1:E", "xy:1:F", "xy:1:B", "xy:1:D"]
                positions = [svg.find(key + '"') for key in keys]
                self.assertTrue(all(position >= 0 for position in positions), positions)
                self.assertEqual(positions, sorted(positions))
                self.assertIn("A", svg)
                self.assertIn("F", svg)

    def close_window(self, window):
        for session in window.sessions:
            session.project.dirty = False
        window.close()
        window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def test_target_changes_and_unchanged_order_are_not_applied(self):
        from trama_qt.window import MainWindow

        def make_window():
            window = MainWindow()
            self.addCleanup(self.close_window, window)
            window.show()
            self.app.processEvents()
            project = window.project
            project.add_tables({"Serie": SERIE})
            run = project.candidate("Serie", XY_METHOD, {"X": "X", "Y columns": list("ABCDEF")})
            project.add_result(run, compute(run, project.input_frame(run)))
            window.show_sheet("graph", 0)
            self.app.processEvents()
            project.dirty = False
            return window, project, run

        # Unchanged order is a no-op: no style history entry and no application call.
        window, project, run = make_window()
        counts = {"change": 0}
        original = project.change_graph_style_option

        def change(*args, **kwargs):
            counts["change"] += 1
            return original(*args, **kwargs)

        project.change_graph_style_option = change
        history = len(project.history.changes)

        def accept_same(dialog):
            dialog.show()
            self.app.processEvents()
            dialog.accept()
            return SeriesOrderDialog.DialogCode.Accepted

        with patch.object(SeriesOrderDialog, "exec", accept_same):
            window.actions["series_drawing_order"].trigger()
        self.assertEqual(counts["change"], 0)
        self.assertEqual(len(project.history.changes), history)
        self.assertFalse(project.dirty)
        self.assertEqual(run.style, None)

        # Mutating the target style, recipe, sheet or result while the dialog is open discards confirmation.
        for mutation, label in (
            (lambda: setattr(run, "style", {"legend_options": {"title": "Cambiato"}}), "style"),
            (lambda: run.options.__setitem__("X", "A"), "recipe"),
            (lambda: window.show_sheet("data", "Serie"), "sheet"),
            (lambda: setattr(run, "result", compute(run, project.input_frame(run))), "figure"),
            (lambda: setattr(window, "project", Project()), "project"),
        ):
            window, project, run = make_window()
            history = len(project.history.changes)

            def mutate_accept(dialog):
                dialog.show()
                self.app.processEvents()
                dialog.list.setCurrentRow(1)
                dialog.list.item(3).setSelected(True)
                dialog.move_to_edge(1)
                self.app.processEvents()
                mutation()
                dialog.accept()
                return SeriesOrderDialog.DialogCode.Accepted

            with patch.object(SeriesOrderDialog, "exec", mutate_accept):
                window.actions["series_drawing_order"].trigger()
            self.app.processEvents()
            self.assertEqual(len(project.history.changes), history, label)
            self.assertNotIn(XY_SERIES_ORDER, run.style or {}, label)
            if label == "style":
                self.assertEqual(run.style, {"legend_options": {"title": "Cambiato"}})
            if label == "recipe":
                self.assertEqual(run.options["X"], "A")
            if label == "project":
                window.project = project

    def test_grouped_window_apply_reset_cancel_reopen_and_absent_order(self):
        from trama_qt.window import MainWindow
        window = MainWindow()
        self.addCleanup(self.close_window, window)
        window.show()
        self.app.processEvents()
        project = window.project
        project.add_tables({"Barre": BARRE})
        run = project.candidate("Barre", "Grouped graph", {
            "Variables": list("ABC"), "Row titles": "Visita", "Graph style": BARS,
            "Placement of groups": INTERLEAVED})
        project.add_result(run, compute(run, project.input_frame(run)))
        window.show_sheet("graph", 0)
        self.app.processEvents()
        project.dirty = False
        history = len(project.history.changes)

        def apply_top(dialog):
            dialog.show()
            self.app.processEvents()
            dialog.list.setCurrentRow(2)
            dialog.top.click()
            self.app.processEvents()
            dialog.accept()
            return SeriesOrderDialog.DialogCode.Accepted

        with patch.object(SeriesOrderDialog, "exec", apply_top):
            window.actions["series_drawing_order"].trigger()
        self.app.processEvents()
        meta = grouped_graph_metadata(run.result.figure.axes[0])
        self.assertEqual(meta["series_order"], ["C", "A", "B"])
        self.assertEqual(run.options[GROUPED_SERIES_ORDER], ["C", "A", "B"])
        self.assertEqual([text.get_text() for text in run.result.figure.axes[0].get_legend().get_texts()], ["A", "B", "C"])
        self.assertEqual(len(project.history.changes), history + 1)
        # T0 positions/heights from the actual artists.
        t0 = sorted((float(handle.patches[0].get_x()), name, float(handle.patches[0].get_height()))
                    for name, handle in meta["handles"].items())
        self.assertEqual([(name, round(height)) for _x, name, height in t0], [("C", 6), ("A", 2), ("B", 4)])
        # Reset followed by cancel changes nothing.
        history = len(project.history.changes)
        project.dirty = False
        style_before = deepcopy(run.options)

        def reset_cancel(dialog):
            dialog.show()
            self.app.processEvents()
            dialog.reset()
            self.app.processEvents()
            self.assertEqual([dialog.list.item(i).text() for i in range(3)], ["A", "B", "C"])
            dialog.reject()
            return SeriesOrderDialog.DialogCode.Rejected

        with patch.object(SeriesOrderDialog, "exec", reset_cancel):
            window.actions["series_drawing_order"].trigger()
        self.assertEqual(run.options, style_before)
        self.assertEqual(len(project.history.changes), history)
        self.assertFalse(project.dirty)
        self.assertEqual(grouped_graph_metadata(run.result.figure.axes[0])["series_order"], ["C", "A", "B"])
        # Reset followed by Apply removes the custom order as one undoable change.
        def reset_accept(dialog):
            dialog.show()
            self.app.processEvents()
            dialog.reset()
            self.app.processEvents()
            dialog.accept()
            return SeriesOrderDialog.DialogCode.Accepted

        with patch.object(SeriesOrderDialog, "exec", reset_accept):
            window.actions["series_drawing_order"].trigger()
        self.app.processEvents()
        self.assertNotIn(GROUPED_SERIES_ORDER, run.options)
        self.assertEqual(grouped_graph_metadata(run.result.figure.axes[0])["series_order"], ["A", "B", "C"])
        self.assertEqual(len(project.history.changes), history + 1)
        window.actions["undo"].trigger()
        self.app.processEvents()
        self.assertEqual(run.options[GROUPED_SERIES_ORDER], ["C", "A", "B"])
        window.actions["redo"].trigger()
        self.app.processEvents()
        self.assertNotIn(GROUPED_SERIES_ORDER, run.options)
        # An absent saved name survives a new visible order and is resolved away by the engine.
        window.actions["undo"].trigger()
        self.app.processEvents()
        options = deepcopy(run.options)
        options[GROUPED_SERIES_ORDER] = ["C", "Temporanea", "A", "B"]
        result = category_graph(project.input_frame(run), options, grouped=True)
        project.apply_format(run, deepcopy(run.style or {}), grouped_update=options, grouped_result=result)
        project.dirty = False
        history = len(project.history.changes)
        self.assertEqual(grouped_graph_metadata(run.result.figure.axes[0])["series_order"], ["C", "A", "B"])

        def move_bottom(dialog):
            dialog.show()
            self.app.processEvents()
            dialog.list.setCurrentRow(0)
            dialog.bottom.click()
            self.app.processEvents()
            dialog.accept()
            return SeriesOrderDialog.DialogCode.Accepted

        with patch.object(SeriesOrderDialog, "exec", move_bottom):
            window.actions["series_drawing_order"].trigger()
        self.app.processEvents()
        self.assertEqual(grouped_graph_metadata(run.result.figure.axes[0])["series_order"], ["A", "B", "C"])
        self.assertIn("Temporanea", run.options[GROUPED_SERIES_ORDER])
        self.assertEqual(run.options[GROUPED_SERIES_ORDER], ["A", "Temporanea", "B", "C"])
        self.assertEqual(len(project.history.changes), history + 1)

    def test_committed_synthetic_example_reopens_with_every_variant(self):
        from trama_qt.window import MainWindow
        path = Path(__file__).resolve().parents[1] / "docs" / "examples" / "Ordine-serie.alab"
        self.assertTrue(path.is_file())
        window = MainWindow()
        self.addCleanup(self.close_window, window)
        window.show()
        self.app.processEvents()
        window.open_path(path)
        self.app.processEvents()
        deadline = time.monotonic() + 40
        while (window.job is not None or not window.project.runs) and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.02)
        project = window.project
        self.assertEqual(len(project.tables), 6)
        self.assertEqual(len(project.runs), 8)
        self.assertEqual([layout.name for layout in project.layouts], ["Ordine delle serie - esempio"])
        runs = project.runs
        self.assertIsNotNone(next(r for r in runs if (r.style or {}).get(AXIS_BREAKS)))
        self.assertIsNotNone(next(r for r in runs if "X error distance" in (r.options or {})))
        self.assertTrue(any("Assente" in " ".join((r.style or {}).get(XY_SERIES_ORDER, ())) for r in runs))
        self.assertTrue(any(any("$" in name for name in (r.options or {}).get("Y columns", [])) for r in runs))
        grouped = [r for r in runs if r.method == "Grouped graph"]
        self.assertEqual({r.options["Placement of groups"] for r in grouped}, {"Interleaved", "Stacked"})
        dual = next(r for r in runs if (r.options or {}).get("Series side"))
        window.open_sheet(("graph", runs.index(dual)))
        self.app.processEvents()
        while (window.job is not None or dual.result is None) and time.monotonic() < deadline + 20:
            self.app.processEvents()
            time.sleep(0.02)
        self.assertEqual(len(dual.result.figure.axes), 2)
        self.assertEqual(len(graph_series(dual.result.figure.axes[0])), 6)

    def test_responsive_layout_theme_translation_cancel_and_many_series(self):
        result = xy_result()
        dialog = self.open_dialog(result.figure, options=result.options)
        dialog.resize(1024, 700)
        self.app.processEvents()
        self.assertTrue(dialog._wide_layout)
        self.assertGreater(dialog.preview_group.x(), dialog.fields_scroll.x())
        dialog.resize(760, 680)
        self.app.processEvents()
        self.assertFalse(dialog._wide_layout)
        self.assertGreater(dialog.preview_group.y(), dialog.fields_scroll.y())
        self.assertTrue(dialog.cancel_button.isVisible())
        self.assertTrue(dialog.apply_button.isVisible())
        # Dark theme keeps samples and preview valid.
        theme.set_mode("dark", self.app, remember=False)
        self.app.processEvents()
        self.assertTrue(all(not image.isNull() for image in dialog.sample_images.values()))
        self.assertFalse(dialog.preview.images[0][1].isNull())
        dialog.reject()
        theme.set_mode("light", self.app, remember=False)
        # Cancel is translated through the application's real Qt translators.
        previous = active_language()
        self.addCleanup(set_language, previous)
        for language, expected in (("it", "Annulla"), ("en", "Cancel")):
            set_language(language)
            theme.install_qt_translations(self.app, language)
            dialog = self.open_dialog(result.figure, options=result.options)
            self.assertEqual(dialog.cancel_button.text(), expected)
            self.assertEqual(dialog.apply_button.text(), qt("qt.series_order_apply"))
            dialog.reject()
        set_language("it")
        theme.install_qt_translations(self.app, "it")
        # 120 series keep every row accessible and still open with the 120 samples and a preview.
        frame = pd.DataFrame({"X": np.arange(5), **{f"Serie {i:03}": np.sin(np.arange(5) + i) for i in range(1, 121)}})
        names = [f"Serie {i:03}" for i in range(1, 121)]
        big_options = {"X": "X", "Y columns": names}
        big = SimpleNamespace(figure=xy_series(frame, big_options).figure, options=big_options)
        dialog = self.open_dialog(big.figure, options=big.options)
        self.assertEqual(dialog.list.count(), 120)
        self.assertEqual(len(dialog.sample_images), 120)
        self.assertTrue(all(not image.isNull() for image in dialog.sample_images.values()))
        self.assertTrue(all(dialog.list.item(i).data(Qt.ItemDataRole.AccessibleTextRole).startswith(names[i] + ", ")
                            for i in range(120)))
        self.assertEqual(dialog.list.item(0).data(Qt.ItemDataRole.AccessibleTextRole).count("Sfondo"), 1)
        self.assertIn("Primo piano", dialog.list.item(119).data(Qt.ItemDataRole.AccessibleTextRole))
        self.assertIsNotNone(dialog.preview_state)
        self.assertEqual(len(dialog.preview_state["groups"][0]["keys"]), 120)
        dialog.reject()


if __name__ == "__main__":
    unittest.main()
