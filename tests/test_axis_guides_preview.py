"""Isolated preview of axis guides and bands: transforms, capture, gestures and painting."""
from copy import deepcopy
import gc
import math
import os
from pathlib import Path
import unittest
from unittest.mock import patch
import uuid

import numpy as np
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from analisi.axis_guides import AXIS_BANDS, AXIS_GUIDES, new_guide_id
from analisi.category_graphs import category_graph
from analisi.presentation import apply_style
from analisi.probability_scale import FRACTION_SCALE
from analisi.xy_series import xy_series
from trama_qt.axis_guides_preview import (
    AxisGuidesPreview,
    GraphSnapshot,
    MAX_LINE_POINTS,
    PreviewTransform,
    capture_graph_snapshot,
    format_number,
    render_base_image,
)

try:
    from PySide6.QtCore import QEvent, QPointF, QRectF, Qt
    from PySide6.QtWidgets import QApplication
except ImportError:
    QApplication = None


def _guide(value=2.5, axis="y", **overrides):
    record = {
        "id": str(uuid.uuid4()), "axis": axis, "value": value, "tick": True, "line": True,
        "label": "Soglia", "color": "#657486", "width": 1.0, "style": "--", "visible": True,
    }
    record.update(overrides)
    return record


def _band(lower=2.0, upper=4.0, axis="x", **overrides):
    record = {
        "id": str(uuid.uuid4()), "axis": axis, "lower": lower, "upper": upper,
        "color": "#489acc", "alpha": 0.15, "hatch": "/", "visible": True,
    }
    record.update(overrides)
    return record


def _xy_figure():
    fig = Figure(figsize=(8, 5))
    FigureCanvasAgg(fig)
    ax = fig.add_subplot()
    ax.plot([1, 2, 3, 4, 5, 6, 7, 8], [1, 3, 2, 4, 3, 5, 4, 6], linestyle="None",
            marker="o", label="A")
    ax.plot([1, 2, 3, 4, 5, 6, 7, 8], [5, 6, 4, 3, 2, 4, 3, 1], linestyle="None",
            marker="o", label="B")
    ax.set_xlim(0.65, 8.35)
    ax.set_ylim(0.75, 6.25)
    ax.set_title("XY series")
    ax.set_xlabel("X")
    ax.set_ylabel("A, B")
    ax.legend(loc="upper left")
    return fig, ax


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class PreviewModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["trama-preview-tests", "-platform", "offscreen"])

    def test_number_format_roundtrips_without_quantisation(self):
        from trama_qt.axis_guides import _float, _num

        for value in (0.0, -0.0, 2.0, 2.5, 1.0000000000000002, 1e-300, 1e-320, 5e-324,
                      1234567890123456.0, 1.2345678901234567):
            text = _num(value)
            self.assertEqual(_num(_float(text, "err")), text)
            self.assertEqual(_float(text, "err"), value)
        self.assertEqual(_num(2.0), "2")
        self.assertEqual(_num(2.5), "2.5")
        self.assertEqual(_num(1.0000000000000002), "1.0000000000000002")
        self.assertEqual(_num(5e-324), "5e-324")
        self.assertEqual(_num(-0.0), "-0")
        self.assertEqual(format_number(2.0), "2")
        for bad in ("", "_1", "1_0", "nan", "inf", "1..2"):
            with self.assertRaises(ValueError):
                _float(bad, "bad")

    def test_transform_linear_inverted_log_and_y_direction(self):
        rect = QRectF(10.0, 20.0, 300.0, 200.0)
        linear = PreviewTransform(rect, (0.0, 10.0), (0.0, 10.0))
        self.assertAlmostEqual(linear.value_to_logical("x", 0.0), 10.0)
        self.assertAlmostEqual(linear.value_to_logical("x", 10.0), 310.0)
        self.assertAlmostEqual(linear.value_to_logical("x", 5.0), 160.0)
        self.assertAlmostEqual(linear.value_to_logical("y", 0.0), 220.0)
        self.assertAlmostEqual(linear.value_to_logical("y", 10.0), 20.0)
        self.assertAlmostEqual(linear.logical_to_value("y", 120.0), 5.0)
        self.assertEqual(linear.data_to_logical(2.5, 7.5), (85.0, 70.0))
        self.assertEqual(linear.logical_to_data(85.0, 70.0), (2.5, 7.5))

        inverted = PreviewTransform(rect, (10.0, 0.0), (0.0, 10.0))
        self.assertAlmostEqual(inverted.logical_to_value("x", rect.left() + rect.width() * 0.25), 7.5)
        self.assertAlmostEqual(inverted.value_to_logical("x", 10.0), 10.0)
        self.assertAlmostEqual(inverted.value_to_logical("x", 0.0), 310.0)
        self.assertAlmostEqual(inverted.value_to_logical("x", 7.5), 85.0)
        inverted_y = PreviewTransform(rect, (0.0, 10.0), (10.0, 0.0))
        self.assertAlmostEqual(inverted_y.value_to_logical("y", 10.0), 220.0)
        self.assertAlmostEqual(inverted_y.value_to_logical("y", 0.0), 20.0)

        logarithmic = PreviewTransform(rect, (1.0, 100.0), (1.0, 1000.0), "log", "log")
        self.assertAlmostEqual(logarithmic.logical_to_value("x", rect.left() + rect.width() * 0.5), 10.0)
        self.assertAlmostEqual(logarithmic.logical_to_value("y", rect.top() + rect.height() * 0.5), 10 ** 1.5)
        self.assertEqual(logarithmic.logical_to_value("x", rect.left()), 1.0)
        self.assertEqual(logarithmic.logical_to_value("x", rect.right()), 100.0)
        for value in (0.37, 2.5, 31.7, 99.9):
            self.assertAlmostEqual(logarithmic.logical_to_value("x", logarithmic.value_to_logical("x", value)), value)
        self.assertFalse(PreviewTransform(rect, (0.0, 10.0), (0.0, 10.0), "log", "linear").supports("x"))
        self.assertFalse(PreviewTransform(rect, (1.0, 100.0), (0.0, 10.0), "linear", "probability").supports("y"))

    def test_band_translation_preserves_width_or_ratio_and_bounds_stay_ordered(self):
        rect = QRectF(0.0, 0.0, 300.0, 200.0)
        linear = PreviewTransform(rect, (0.0, 10.0), (0.0, 10.0))
        start = linear.value_to_logical("x", 3.0)
        end = linear.value_to_logical("x", 4.0)
        lower, upper = linear.translated_band(2.0, 4.0, "x", start, end)
        self.assertAlmostEqual(lower, 3.0)
        self.assertAlmostEqual(upper, 5.0)
        self.assertAlmostEqual(upper - lower, 2.0)
        upper = linear.moved_bound(2.0, 4.0, "upper", "x", start, end)
        self.assertAlmostEqual(upper, 5.0)
        upper = linear.moved_bound(2.0, 4.0, "upper", "x", end, linear.value_to_logical("x", 0.0))
        self.assertLess(2.0, upper)
        self.assertAlmostEqual(upper, math.nextafter(2.0, math.inf))
        lower = linear.moved_bound(2.0, 4.0, "lower", "x", start, linear.value_to_logical("x", 9.0))
        self.assertLess(lower, 4.0)
        self.assertAlmostEqual(lower, math.nextafter(4.0, -math.inf))

        log = PreviewTransform(rect, (1.0, 1000.0), (1.0, 1000.0), "log", "log")
        start = log.value_to_logical("x", 1.0)
        end = log.value_to_logical("x", 10.0)
        lower, upper = log.translated_band(1.0, 10.0, "x", start, end)
        self.assertAlmostEqual(lower, 10.0, places=12)
        self.assertAlmostEqual(upper, 100.0, places=12)
        self.assertAlmostEqual(upper / lower, 10.0, places=12)
        upper_moved = log.moved_bound(1.0, 10.0, "upper", "x", start, end)
        self.assertAlmostEqual(upper_moved, 100.0, places=12)
        clamped_lower = log.moved_bound(1.0, 10.0, "lower", "x", start, end)
        self.assertLess(clamped_lower, 10.0)
        self.assertGreater(clamped_lower, 1.0)
        # Translating a band across the upper view limit keeps its ratio, even outside the visible span.
        lower, upper = log.translated_band(100.0, 1000.0, "x", start, end)
        self.assertAlmostEqual(upper / lower, 10.0, places=12)

    def test_capture_uses_drawn_data_once_and_excludes_existing_guides_and_bands(self):
        fig, ax = _xy_figure()
        guide = _guide(2.5)
        band = _band(2.0, 4.0)
        apply_style(fig, {AXIS_GUIDES: [guide], AXIS_BANDS: [band]})
        before_children = [id(child) for child in ax.get_children()]
        before_lines = [line.get_xdata().copy() for line in ax.lines]
        before_limits = (ax.get_xlim(), ax.get_ylim())
        before_ticks = [label.get_text() for label in ax.get_yticklabels()]
        snapshot = capture_graph_snapshot(ax)
        self.assertTrue(snapshot.available)
        self.assertEqual(len(snapshot.lines), 2)
        self.assertEqual(snapshot.patches, [])
        self.assertEqual(len(snapshot.legend.texts), 2)
        self.assertEqual(snapshot.legend.texts, ["A", "B"])
        self.assertEqual(snapshot.xlim, before_limits[0])
        self.assertEqual(snapshot.ylim, before_limits[1])
        self.assertEqual(len(snapshot.x_ticks), len(snapshot.x_labels))
        self.assertNotIn("Soglia", snapshot.y_labels)
        self.assertIn("2", snapshot.y_labels)
        # Capture leaves the published figure untouched.
        self.assertEqual([id(child) for child in ax.get_children()], before_children)
        self.assertEqual([label.get_text() for label in ax.get_yticklabels()], before_ticks)
        np.testing.assert_allclose(ax.lines[0].get_xdata(), before_lines[0])
        self.assertEqual((ax.get_xlim(), ax.get_ylim()), before_limits)

    def test_capture_breaks_is_a_declared_schematic(self):
        frame = pd.DataFrame({"X": [1, 2, 3, 4, 5, 6, 7, 8],
                              "A": [1, 3, 2, 4, 3, 5, 4, 6], "B": [5, 6, 4, 3, 2, 4, 3, 1]})
        result = xy_series(frame, {"X": "X", "Y columns": ["A", "B"]})
        apply_style(result.figure, {"axis_breaks": {
            "axis": "x", "gap": 0.04,
            "segments": [{"low": 0, "high": 4, "share": 50}, {"low": 5, "high": 9, "share": 50}]}})
        snapshot = capture_graph_snapshot(result.figure.axes[0])
        self.assertTrue(snapshot.available)
        self.assertTrue(snapshot.broken)
        self.assertEqual(snapshot.broken_axis, "x")
        self.assertEqual(snapshot.xlim, (0.0, 9.0))
        self.assertEqual(set(snapshot.editable_axes), {"x", "y"})
        self.assertTrue(any("Broken axes" in note or "Assi spezzati" in note for note in snapshot.notes))
        self.assertEqual(len(snapshot.lines), 2)
        self.assertTrue(all(len(line.x) == 8 for line in snapshot.lines))

    def test_capture_secondary_axis_and_category_and_probability_limits(self):
        frame = pd.DataFrame({"X": [0, 1, 2, 3], "Left": [1, 2, 3, 4], "Right": [100, 200, 300, 400]})
        result = xy_series(frame, {"X": "X", "Y columns": ["Left", "Right"],
                                   "Series side": {"Left": "Left", "Right": "Right"}})
        snapshot = capture_graph_snapshot(result.figure.axes[0])
        self.assertEqual(len(snapshot.secondary), 1)
        self.assertEqual(snapshot.secondary[0].label, "Right")
        self.assertEqual(snapshot.secondary[0].limits, (85.0, 415.0))
        self.assertTrue(any("right Y axis" in note or "asse Y destro" in note for note in snapshot.notes))

        column = category_graph(pd.DataFrame({"Ctrl": [1.0, 2.0, 3.0], "Drug": [2.0, 4.0, 5.0]}),
                                {"Variables": ["Ctrl", "Drug"]})
        column_snapshot = capture_graph_snapshot(column.figure.axes[0])
        self.assertEqual(column_snapshot.editable_axes, ("y",))
        self.assertEqual(len(column_snapshot.scatters), 4)

        fig = Figure()
        FigureCanvasAgg(fig)
        ax = fig.add_subplot()
        ax.plot([0.1, 0.5, 0.9], [0.2, 0.5, 0.8])
        ax.set_yscale(FRACTION_SCALE)
        probability = capture_graph_snapshot(ax)
        self.assertTrue(probability.available)
        self.assertEqual(probability.editable_axes, ("x",))
        self.assertNotIn("y", probability.editable_axes)

        fig2 = Figure()
        FigureCanvasAgg(fig2)
        ax2 = fig2.add_subplot()
        ax2.plot([1, 2], [1, 2])
        ax2._tramastat_non_native = True
        missing = capture_graph_snapshot(ax2)
        self.assertFalse(missing.available)
        self.assertTrue(missing.reason)
        self.assertEqual(missing.editable_axes, ())

    def test_long_series_are_sampled_once_and_declared(self):
        fig = Figure(figsize=(8, 5))
        FigureCanvasAgg(fig)
        ax = fig.add_subplot()
        x = np.linspace(0.0, 100.0, 50000)
        for index in range(3):
            ax.plot(x, np.sin(x / 10.0 + index), label=f"S{index}")
        snapshot = capture_graph_snapshot(ax)
        self.assertEqual(len(snapshot.lines), 3)
        self.assertTrue(all(len(line.x) <= MAX_LINE_POINTS for line in snapshot.lines))
        self.assertEqual(snapshot.sampled_series, 3)
        self.assertTrue(any("3" in note for note in snapshot.notes))
        # Extrema are preserved by the decimation.
        original = np.sin(x / 10.0)
        sampled_y = snapshot.lines[0].y
        self.assertAlmostEqual(float(np.max(sampled_y)), float(np.max(original)), places=6)
        self.assertAlmostEqual(float(np.min(sampled_y)), float(np.min(original)), places=6)

    def test_base_render_is_independent_of_device_pixel_ratio(self):
        fig, ax = _xy_figure()
        apply_style(fig, {AXIS_GUIDES: [_guide(2.5)], AXIS_BANDS: [_band(2.0, 4.0)]})
        snapshot = capture_graph_snapshot(ax)
        base1 = render_base_image(snapshot, 500, 400, 1.0)
        base2 = render_base_image(snapshot, 500, 400, 1.5)
        self.assertIsNotNone(base1)
        self.assertIsNotNone(base2)
        self.assertEqual(base1.image.size().width(), 500)
        self.assertEqual(base2.image.size().width(), 750)
        for base in (base1, base2):
            self.assertGreater(base.rect.width(), 300.0)
            self.assertGreater(base.rect.height(), 200.0)
            self.assertAlmostEqual(base.rect.left(), 64.0, delta=1.0)
            self.assertAlmostEqual(base.rect.top(), 34.0, delta=1.0)
        # Logical geometry and data mapping agree across DPRs.
        for base in (base1, base2):
            transform = PreviewTransform(base.rect, base.xlim, base.ylim, base.xscale, base.yscale)
            self.assertAlmostEqual(transform.logical_to_value("x", base.rect.left() + base.rect.width() * 0.25),
                                   0.65 + 0.25 * (8.35 - 0.65), places=10)
        self.assertAlmostEqual(base1.rect.width(), base2.rect.width(), delta=1.0)
        self.assertAlmostEqual(base1.rect.height(), base2.rect.height(), delta=1.0)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class PreviewWidgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["trama-preview-tests", "-platform", "offscreen"])

    def _preview(self, fig, ax, records, kind="guides", overrides=None, size=(600, 460)):
        preview = AxisGuidesPreview(kind=kind, axes=ax, records=records, overrides=overrides)
        preview.resize(*size)
        preview.show()
        self.app.processEvents()
        self.assertTrue(preview.ensure_ready())
        self.app.processEvents()
        self.addCleanup(preview.shutdown)
        self.addCleanup(preview.hide)
        return preview

    def test_pointer_drag_geometry_no_jump_click_and_esc(self):
        fig, ax = _xy_figure()
        guide = _guide(2.5)
        preview = self._preview(fig, ax, [guide])
        preview.set_selected(0)
        self.app.processEvents()
        rect = preview.transform.rect
        press_x = preview.value_to_logical("x", 3.0)
        press_y = preview.value_to_logical("y", 2.5) + 3.0  # Grab the line a few pixels off-centre: no first-move jump.
        target_y = preview.value_to_logical("y", 4.0)
        target_pointer_y = press_y + (target_y - preview.value_to_logical("y", 2.5))
        self.assertEqual(preview.hit_test(QPointF(press_x, press_y)), (0, "guide"))
        self.assertTrue(preview.gesture_press(QPointF(press_x, press_y)))
        self.assertAlmostEqual(guide["value"], 2.5)
        preview.gesture_move(QPointF(press_x, press_y - 1.0))
        # One logical pixel of pointer travel moves the line by one logical pixel, not to the pointer.
        first_value = guide["value"]
        moved_px = abs(preview.value_to_logical("y", first_value) - preview.value_to_logical("y", 2.5))
        self.assertLessEqual(abs(moved_px - 1.0), 0.05)
        preview.gesture_move(QPointF(press_x, target_pointer_y))
        raw = guide["value"]
        self.assertLessEqual(abs(preview.value_to_logical("y", raw) - target_y), 1.0)
        self.assertIn("Y =", preview.gesture_text)
        self.assertTrue(preview.gesture_release())
        self.assertAlmostEqual(guide["value"], raw)
        self.assertEqual(preview.gesture_text, "")

        # A click without a move leaves the exact digits untouched.
        exact = 1.0000000000000002
        guide["value"] = exact
        preview.refresh_record(0)
        self.app.processEvents()
        preview.set_selected(0)
        y = preview.value_to_logical("y", exact)
        self.assertTrue(preview.gesture_press(QPointF(press_x, y)))
        self.assertFalse(preview.gesture_release())
        self.assertEqual(guide["value"], exact)

        # Esc/cancel restores the exact starting value and keeps the widget alive.
        original = guide["value"]
        self.assertTrue(preview.gesture_press(QPointF(press_x, preview.value_to_logical("y", original))))
        preview.gesture_move(QPointF(press_x, target_y))
        self.assertNotEqual(guide["value"], original)
        self.assertTrue(preview.cancel_gesture())
        self.assertEqual(guide["value"], original)
        self.assertFalse(preview.has_active_gesture())

    def test_inverted_axis_quarter_and_log_translation(self):
        fig = Figure()
        FigureCanvasAgg(fig)
        ax = fig.add_subplot()
        ax.plot([10, 5, 0], [0, 5, 10])
        ax.set_xlim(10, 0)
        ax.set_ylim(0, 10)
        guide = _guide(7.5, axis="x", label="")
        preview = self._preview(fig, ax, [guide])
        rect = preview.transform.rect
        self.assertAlmostEqual(preview.logical_to_value("x", rect.left() + rect.width() * 0.25), 7.5, places=12)
        preview.set_selected(0)
        start = QPointF(preview.value_to_logical("x", 7.5), rect.center().y())
        end = QPointF(preview.value_to_logical("x", 5.0), rect.center().y())
        preview.gesture_press(start)
        preview.gesture_move(end)
        self.assertLessEqual(abs(preview.value_to_logical("x", guide["value"]) - end.x()), 1.0)
        self.assertAlmostEqual(guide["value"], 5.0, delta=0.1)
        preview.gesture_release()

        fig_log = Figure()
        FigureCanvasAgg(fig_log)
        ax_log = fig_log.add_subplot()
        ax_log.plot([1, 10, 100], [1, 2, 3])
        ax_log.set_xscale("log")
        ax_log.set_xlim(1, 100)
        ax_log.set_ylim(0, 4)
        log_guide = _guide(10.0, axis="x", label="")
        log_preview = self._preview(fig_log, ax_log, [log_guide])
        r = log_preview.transform.rect
        self.assertAlmostEqual(log_preview.logical_to_value("x", r.left() + r.width() * 0.5), 10.0, places=12)

        fig_band = Figure()
        FigureCanvasAgg(fig_band)
        ax_band = fig_band.add_subplot()
        ax_band.plot([1, 10, 100, 1000], [1, 2, 3, 4])
        ax_band.set_xscale("log")
        ax_band.set_xlim(1, 1000)
        ax_band.set_ylim(0, 5)
        band = _band(1.0, 10.0, axis="x")
        band_preview = self._preview(fig_band, ax_band, [band], kind="bands")
        start_px = band_preview.value_to_logical("x", 1.0)
        end_px = band_preview.value_to_logical("x", 10.0)
        lower, upper = band_preview.translate_band(1.0, 10.0, "x", start_px, end_px)
        self.assertAlmostEqual(lower, 10.0, places=12)
        self.assertAlmostEqual(upper, 100.0, places=12)
        band_preview.set_selected(0)
        mid = band_preview.band_handle_points(0)["mid"]
        # Real pointer translation: grab the body at the geometric midpoint and move it by one decade.
        body_start = band_preview.value_to_logical("x", math.sqrt(10.0))
        body_end = band_preview.value_to_logical("x", math.sqrt(10.0) * 10.0)
        band_preview.gesture_press(QPointF(body_start, mid.y()))
        band_preview.gesture_move(QPointF(body_end, mid.y()))
        self.assertAlmostEqual(band["upper"] / band["lower"], 10.0, places=12)
        self.assertAlmostEqual(band["lower"], 10.0, delta=1.0)
        self.assertAlmostEqual(band["upper"], 100.0, delta=10.0)
        new_mid = band_preview.value_to_logical("x", math.sqrt(band["lower"] * band["upper"]))
        self.assertLessEqual(abs(new_mid - body_end), 1.0)
        band_preview.gesture_release()

    def test_band_handles_body_clamping_and_no_jump(self):
        fig, ax = _xy_figure()
        band = _band(2.0, 4.0, axis="x")
        preview = self._preview(fig, ax, [band], kind="bands")
        preview.set_selected(0)
        self.app.processEvents()
        handles = preview.band_handle_points(0)
        self.assertEqual(preview.hit_test(handles["upper"]), (0, "upper"))
        # Grab the upper handle and drag it past the lower bound: the other bound is kept and lower < upper.
        preview.gesture_press(handles["upper"])
        preview.gesture_move(QPointF(preview.value_to_logical("x", 0.0), handles["upper"].y()))
        self.assertEqual(band["lower"], 2.0)
        self.assertLess(band["lower"], band["upper"])
        self.assertLess(band["upper"], 2.1)
        preview.gesture_release()
        # Body drag keeps the width and does not jump to the pointer.
        band.update(lower=2.0, upper=5.0)
        preview.refresh_record(0)
        preview.set_selected(0)
        handles = preview.band_handle_points(0)
        mid = handles["mid"]
        press = QPointF(mid.x(), mid.y())
        self.assertEqual(preview.hit_test(press), (0, "body"))
        preview.gesture_press(press)
        preview.gesture_move(QPointF(mid.x() + 1.0, mid.y()))
        self.assertAlmostEqual(band["upper"] - band["lower"], 3.0)
        moved_one = abs(preview.value_to_logical("x", band["lower"]) - preview.value_to_logical("x", 2.0))
        self.assertLessEqual(abs(moved_one - 1.0), 0.05)
        preview.gesture_move(QPointF(preview.value_to_logical("x", 5.0), mid.y()))
        self.assertAlmostEqual(band["upper"] - band["lower"], 3.0)
        preview.gesture_release()

    def test_movement_reuses_cached_base_and_leave_cancels(self):
        fig, ax = _xy_figure()
        guide = _guide(2.5)
        import trama_qt.axis_guides_preview as module

        calls = []
        original = module.render_base_image

        def counting(*args, **kwargs):
            calls.append(1)
            return original(*args, **kwargs)

        preview = self._preview(fig, ax, [guide])
        base = preview.base
        self.assertIsNotNone(base)
        initial_calls = len(calls)
        preview.set_selected(0)
        x = preview.value_to_logical("x", 4.0)
        y = preview.value_to_logical("y", 2.5)
        preview.gesture_press(QPointF(x, y))
        for step in range(1, 12):
            preview.gesture_move(QPointF(x, y - step * 2.0))
            self.app.processEvents()
        preview.gesture_release()
        self.assertEqual(len(calls), initial_calls)
        self.assertIs(preview.base, base)

        original_value = guide["value"]
        preview.gesture_press(QPointF(x, preview.value_to_logical("y", original_value)))
        preview.gesture_move(QPointF(x, preview.value_to_logical("y", 5.0)))
        self.assertNotEqual(guide["value"], original_value)
        preview.leaveEvent(QEvent(QEvent.Type.Leave))
        self.assertEqual(guide["value"], original_value)
        self.assertFalse(preview.has_active_gesture())

    def test_overlapping_selection_prefers_current_and_allows_list_target(self):
        fig, ax = _xy_figure()
        first = _guide(2.5, label="A")
        second = _guide(2.5, label="B")
        preview = self._preview(fig, ax, [first, second])
        x = preview.value_to_logical("x", 4.0)
        y = preview.value_to_logical("y", 2.5)
        preview.set_selected(0)
        self.assertEqual(preview.hit_test(QPointF(x, y)), (0, "guide"))
        preview.set_selected(1)
        self.assertEqual(preview.hit_test(QPointF(x, y)), (1, "guide"))
        # Numeric selection from outside (as the table does) changes the target without a pointer click.
        preview.set_selected(0)
        self.assertEqual(preview.selected, 0)

        band_a = _band(2.0, 5.0, axis="x")
        band_b = _band(2.0, 5.0, axis="x")
        bands = self._preview(fig, ax, [band_a, band_b], kind="bands")
        mid = bands.band_handle_points(0)["mid"]
        bands.set_selected(0)
        self.assertEqual(bands.hit_test(mid), (0, "body"))
        bands.set_selected(1)
        self.assertEqual(bands.hit_test(mid), (1, "body"))
        # Hidden records are neither drawn nor hit-testable, but remain editable from the list.
        band_b["visible"] = False
        bands.refresh_record(1)
        bands.set_selected(0)
        point = mid
        self.assertEqual(bands.hit_test(point), (0, "body"))
        bands.set_selected(1)
        # The hidden selected band is skipped; the visible band underneath is the only hit target.
        self.assertEqual(bands.hit_test(point), (0, "body"))
        self.assertEqual(bands.selected, 1)

    def test_break_schematic_and_secondary_and_category_are_explicit(self):
        frame = pd.DataFrame({"X": [1, 2, 3, 4, 5, 6, 7, 8],
                              "A": [1, 3, 2, 4, 3, 5, 4, 6], "B": [5, 6, 4, 3, 2, 4, 3, 1]})
        result = xy_series(frame, {"X": "X", "Y columns": ["A", "B"]})
        apply_style(result.figure, {"axis_breaks": {
            "axis": "x", "gap": 0.04,
            "segments": [{"low": 0, "high": 4, "share": 50}, {"low": 5, "high": 9, "share": 50}]}})
        breaks = self._preview(result.figure, result.figure.axes[0], [_guide(3.0, axis="x", label="")])
        self.assertTrue(breaks.snapshot.broken)
        self.assertTrue(any("Broken axes" in note or "Assi spezzati" in note for note in breaks.snapshot.notes))
        r = breaks.transform.rect
        self.assertAlmostEqual(breaks.logical_to_value("x", r.left() + r.width() * 0.25), 2.25, places=10)
        # The schematic break preview remains interactive on the full data axis.
        breaks.set_selected(0)
        x = breaks.value_to_logical("x", 3.0)
        breaks.gesture_press(QPointF(x, r.center().y()))
        breaks.gesture_move(QPointF(breaks.value_to_logical("x", 6.0), r.center().y()))
        self.assertAlmostEqual(breaks.selected_record()["value"], 6.0, delta=0.15)
        breaks.gesture_release()

        frame2 = pd.DataFrame({"X": [0, 1, 2, 3], "Left": [1, 2, 3, 4], "Right": [100, 200, 300, 400]})
        twin = xy_series(frame2, {"X": "X", "Y columns": ["Left", "Right"],
                                  "Series side": {"Left": "Left", "Right": "Right"}})
        secondary = self._preview(twin.figure, twin.figure.axes[0], [_guide(2.5)])
        self.assertEqual(len(secondary.snapshot.secondary), 1)
        self.assertTrue(any("right Y axis" in note or "asse Y destro" in note for note in secondary.snapshot.notes))

        column = category_graph(pd.DataFrame({"Ctrl": [1.0, 2.0, 3.0], "Drug": [2.0, 4.0, 5.0]}),
                                {"Variables": ["Ctrl", "Drug"]})
        category = self._preview(column.figure, column.figure.axes[0], [_guide(0.5, axis="x", label="")],
                                 overrides={"x": "linear", "y": "linear"})
        self.assertEqual(category.snapshot.editable_axes, ("y",))
        self.assertIsNone(category.guide_logical_positions(0))
        self.assertIsNone(category.hit_test(QPointF(category.transform.rect.center().x(),
                                                    category.value_to_logical("y", 3.0))))

    def test_zoomed_limits_and_resize_keep_the_same_transform(self):
        fig, ax = _xy_figure()
        ax.set_xlim(2.0, 6.0)
        ax.set_ylim(1.0, 5.0)
        guide = _guide(3.0)
        preview = self._preview(fig, ax, [guide], size=(520, 380))
        self.assertEqual(preview.snapshot.xlim, (2.0, 6.0))
        self.assertEqual(preview.snapshot.ylim, (1.0, 5.0))
        rect = preview.transform.rect
        self.assertAlmostEqual(preview.logical_to_value("x", rect.left() + rect.width() * 0.25), 3.0, places=12)
        base_before = preview.base
        preview.resize(820, 560)
        self.app.processEvents()
        self.assertTrue(preview.ensure_ready())
        self.app.processEvents()
        self.assertIsNot(preview.base, base_before)
        resized = preview.transform.rect
        self.assertAlmostEqual(preview.logical_to_value("x", resized.left() + resized.width() * 0.25), 3.0, places=12)
        self.assertAlmostEqual(preview.logical_to_value("y", resized.top() + resized.height() * 0.5), 3.0, places=12)
        # Dragging still uses the zoomed view after the resize.
        preview.set_selected(0)
        start = QPointF(preview.value_to_logical("x", 4.0), preview.value_to_logical("y", 3.0))
        end = QPointF(start.x(), preview.value_to_logical("y", 4.0))
        preview.gesture_press(start)
        preview.gesture_move(end)
        self.assertAlmostEqual(guide["value"], 4.0, delta=0.05)
        preview.gesture_release()

    def test_hatch_visibility_and_alpha_change_the_rendered_overlay(self):
        fig, ax = _xy_figure()
        band = _band(2.0, 4.0, axis="x")
        preview = self._preview(fig, ax, [band], kind="bands")
        visible = preview.grab().toImage()
        band["visible"] = False
        preview.refresh_record(0)
        self.app.processEvents()
        hidden = preview.grab().toImage()
        self.assertNotEqual(visible, hidden)
        band["visible"] = True
        band["hatch"] = ""
        preview.refresh_record(0)
        self.app.processEvents()
        solid = preview.grab().toImage()
        self.assertNotEqual(visible, solid)


if __name__ == "__main__":
    unittest.main()
