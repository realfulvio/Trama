"""Qt dialogs for guides and bands: interactive preview, numeric fields, transactions and focus."""
from copy import deepcopy
import gc
import os
from pathlib import Path
import tempfile
import time
import unittest
import uuid

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from analisi.axis_guides import (AXIS_BANDS, AXIS_GUIDES, new_guide_id, normalise_bands, normalise_guides)
from analisi.category_graphs import category_graph
from analisi.i18n import active_language, set_language, tr
from analisi.presentation import apply_style
from analisi.probability_scale import FRACTION_SCALE
from analisi.xy_series import xy_series

from trama_qt.axis_guides import (AxisBandsDialog, AxisGuidesDialog, BandEditor, GuideEditor, _num)
from trama_qt.axis_guides_preview import AxisGuidesPreview

try:
    from PySide6.QtCore import QCoreApplication, QEvent, QPoint, QPointF, QRect, QRectF, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QDialog, QLabel, QPushButton, QWidget
except ImportError:
    QApplication = None

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / "docs" / "examples" / "Anteprima-guide-e-fasce.alab"


def _app():
    app = QApplication.instance() or QApplication(["trama-guides-preview-tests", "-platform",
                                                  os.environ.get("QT_QPA_PLATFORM", "offscreen")])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app, dark=False)
    return app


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


def _xy_axes(guides=(), bands=(), *, apply=True):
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
    if apply and (guides or bands):
        style = {}
        if guides:
            style[AXIS_GUIDES] = [deepcopy(record) for record in guides]
        if bands:
            style[AXIS_BANDS] = [deepcopy(record) for record in bands]
        apply_style(fig, style)
    return fig, ax


class _Host(QWidget):
    def __init__(self):
        super().__init__()
        self.shortcut_calls = 0

    def show_shortcuts(self):
        self.shortcut_calls += 1


def _flush(app):
    app.processEvents()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class AxisGuidesPreviewDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()
        cls._old_language = active_language()

    @classmethod
    def tearDownClass(cls):
        set_language(cls._old_language)
        from trama_qt import theme
        theme.apply(cls.app, dark=False)

    def tearDown(self):
        set_language(self._old_language)
        from trama_qt import theme
        theme.apply(self.app, dark=False)
        _flush(self.app)

    def _dialog(self, kind, axes, records, overrides=None, host=None):
        cls = AxisGuidesDialog if kind == "guides" else AxisBandsDialog
        if host is None:
            host = _Host()
        if not hasattr(self, "_hosts"):
            self._hosts = []
            self.addCleanup(self._close_hosts)
        self._hosts.append(host)
        dialog = cls(host, axes, records, overrides or {"x": "linear", "y": "linear"})
        dialog.show()
        self.app.processEvents()
        dialog.activateWindow()
        self.app.processEvents()
        dialog.preview.ensure_ready()
        self.app.processEvents()
        self.addCleanup(self._close_dialog, dialog)
        return dialog

    def _close_hosts(self):
        for host in getattr(self, "_hosts", []):
            try:
                host.close()
                host.deleteLater()
            except RuntimeError:
                pass
        _flush(self.app)

    def _close_dialog(self, dialog):
        try:
            if dialog.isVisible():
                dialog.reject()
        except RuntimeError:
            pass
        try:
            dialog.deleteLater()
        except RuntimeError:
            pass
        _flush(self.app)

    def _inside(self, child, dialog):
        top_left = child.mapTo(dialog, child.rect().topLeft())
        bottom_right = child.mapTo(dialog, child.rect().bottomRight())
        return QRect(top_left, bottom_right).intersected(dialog.rect()) == QRect(top_left, bottom_right)

    def test_layout_controls_notes_and_resizing(self):
        fig, ax = _xy_axes()
        host = _Host()
        dialog = self._dialog("guides", ax, [_guide()], host=host)
        self.assertIsInstance(dialog.preview, AxisGuidesPreview)
        self.assertIs(dialog.preview_widget, dialog.preview)
        self.assertEqual(dialog.table.rowCount(), 1)
        self.assertEqual(dialog.selected(), 0)
        self.assertEqual(dialog.value_field.text(), "2.5")
        self.assertTrue(dialog.preview.base is not None)
        self.assertTrue(all(button.isVisible() for button in dialog.buttons.values()))
        self.assertTrue(dialog.apply_button.isVisible() and dialog.cancel_button.isVisible())
        self.assertTrue(dialog.value_field.isVisible())
        # A 1024x768-like size uses the side-by-side layout and keeps every control inside the window.
        dialog.resize(992, 720)
        self.app.processEvents()
        self.assertTrue(dialog._wide)
        self.assertGreater(dialog.preview.width(), 420)
        self.assertGreater(dialog.preview.height(), 450)
        self.assertGreater(dialog.table.width(), 300)
        for widget in (dialog.table, dialog.value_field, dialog.preview, dialog.apply_button,
                       dialog.cancel_button, *dialog.buttons.values(), dialog.preview_status):
            self.assertTrue(self._inside(widget, dialog), widget.objectName() or type(widget).__name__)
        # A narrower window stacks the preview below the list and keeps the same controls accessible.
        dialog.resize(760, 700)
        self.app.processEvents()
        self.assertFalse(dialog._wide)
        self.assertGreater(dialog.preview.height(), 220)
        self.assertGreater(dialog.preview.width(), 500)
        for widget in (dialog.table, dialog.value_field, dialog.preview, dialog.apply_button,
                       dialog.cancel_button, *dialog.buttons.values()):
            self.assertTrue(self._inside(widget, dialog), widget.objectName() or type(widget).__name__)
        dialog.resize(992, 720)
        self.app.processEvents()
        self.assertTrue(dialog._wide)

        # Broken axes show the declared schematic limit in an informative banner.
        frame = pd.DataFrame({"X": [1, 2, 3, 4, 5, 6, 7, 8],
                              "A": [1, 3, 2, 4, 3, 5, 4, 6], "B": [5, 6, 4, 3, 2, 4, 3, 1]})
        result = xy_series(frame, {"X": "X", "Y columns": ["A", "B"]})
        apply_style(result.figure, {"axis_breaks": {
            "axis": "x", "gap": 0.04,
            "segments": [{"low": 0, "high": 4, "share": 50}, {"low": 5, "high": 9, "share": 50}]}})
        broken = self._dialog("guides", result.figure.axes[0], [_guide(3.0, axis="x", label="")])
        self.assertTrue(broken.preview_note.isVisible())
        self.assertEqual(broken.preview_note.objectName(), "infoBanner")
        self.assertIn(tr("axis_guides.preview.limit_breaks"), broken.preview_note.text())
        self.assertTrue(broken.preview.base is not None)

    def test_numeric_fields_roundtrip_comma_errors_and_selection(self):
        fig, ax = _xy_axes()
        exact = 1.0000000000000002
        guide = _guide(exact)
        dialog = self._dialog("guides", ax, [guide])
        self.assertEqual(dialog.value_field.text(), "1.0000000000000002")
        self.assertEqual(dialog.table.item(0, 1).text(), "1.0000000000000002")
        self.assertEqual(dialog.preview.selected, 0)
        self.assertIn("1.0000000000000002", dialog.preview.accessibleDescription())
        # Italian comma is accepted and kept while editing.
        dialog.value_field.setText("2,5")
        dialog.value_field.editingFinished.emit()
        self.app.processEvents()
        self.assertEqual(dialog.records[0]["value"], 2.5)
        self.assertEqual(dialog.table.item(0, 1).text(), "2.5")
        self.assertFalse(dialog.problem.isVisible())
        self.assertEqual(dialog.value_field.text(), "2,5")
        # Invalid input leaves the record untouched and blocks Apply.
        dialog.value_field.setText("boh")
        dialog.value_field.editingFinished.emit()
        self.app.processEvents()
        self.assertEqual(dialog.records[0]["value"], 2.5)
        self.assertTrue(dialog.problem.isVisible())
        self.assertEqual(dialog.table.item(0, 1).text(), "2.5")
        dialog.accept()
        self.app.processEvents()
        self.assertTrue(dialog.isVisible())
        self.assertIsNone(dialog.result)
        # Recover and apply the exact round-tripping value.
        dialog.value_field.setText("1.0000000000000002")
        dialog.value_field.editingFinished.emit()
        self.app.processEvents()
        self.assertFalse(dialog.problem.isVisible())
        dialog.accept()
        self.app.processEvents()
        self.assertFalse(dialog.isVisible())
        self.assertEqual(dialog.result[0]["value"], exact)

        # Band bounds, tiny subnormal values and ordering errors.
        band = _band(5e-324, 1e-320, axis="x")
        bands = self._dialog("bands", ax, [band])
        self.assertEqual(bands.lower_field.text(), "5e-324")
        self.assertEqual(bands.upper_field.text(), "1e-320")
        bands.lower_field.setText("1e-320")
        bands.lower_field.editingFinished.emit()
        self.app.processEvents()
        self.assertTrue(bands.problem.isVisible())
        self.assertEqual(bands.records[0]["lower"], 5e-324)
        self.assertEqual(bands.records[0]["upper"], 1e-320)
        bands.upper_field.setText("1,5")
        bands.upper_field.editingFinished.emit()
        self.app.processEvents()
        self.assertEqual(bands.records[0]["upper"], 1.5)
        bands.lower_field.setText("1e-321")
        bands.lower_field.editingFinished.emit()
        self.app.processEvents()
        self.assertFalse(bands.problem.isVisible())
        self.assertEqual(bands.records[0]["lower"], 1e-321)
        self.assertEqual(bands.records[0]["upper"], 1.5)
        self.assertEqual(bands.lower_field.text(), "1e-321")

        # Selection from the preview updates the table and fields; clicking empty space changes nothing.
        first = _guide(2.5)
        second = _guide(5.0, label="B")
        selection = self._dialog("guides", ax, [first, second])
        selection.table.selectRow(0)
        self.app.processEvents()
        point = QPoint(int(round(selection.preview.value_to_logical("x", 4.0))),
                       int(round(selection.preview.value_to_logical("y", 5.0))))
        QTest.mouseClick(selection.preview, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point)
        self.app.processEvents()
        self.assertEqual(selection.selected(), 1)
        self.assertEqual(selection.preview.selected, 1)
        self.assertEqual(selection.value_field.text(), "5")
        old = (selection.selected(), selection.records[1]["value"], selection.value_field.text())
        empty = QPoint(int(selection.preview.transform.rect.left() + 12),
                       int(selection.preview.transform.rect.top() + 12))
        QTest.mouseClick(selection.preview, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, empty)
        self.app.processEvents()
        self.assertEqual((selection.selected(), selection.records[1]["value"], selection.value_field.text()), old)

    def test_real_pointer_drag_tolerance_handles_body_esc_and_click(self):
        fig, ax = _xy_axes(guides=[_guide(2.5)], bands=[_band(2.0, 4.0)])
        guide = _guide(2.5)
        dialog = self._dialog("guides", ax, [guide], host=_Host())
        guide = dialog.records[0]
        dialog.resize(992, 720)
        self.app.processEvents()
        dialog.preview.ensure_ready()
        self.app.processEvents()
        preview = dialog.preview
        rect = preview.transform.rect
        press = QPoint(int(round(preview.value_to_logical("x", 3.0))),
                       int(round(preview.value_to_logical("y", 2.5))))
        target = preview.value_to_logical("y", 4.0)
        QTest.mousePress(preview, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, press)
        self.app.processEvents()
        for step in range(1, 7):
            y = int(round(press.y() + (target - press.y()) * step / 6.0))
            QTest.mouseMove(preview, QPoint(press.x(), y))
            self.app.processEvents()
        QTest.mouseRelease(preview, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                           QPoint(press.x(), int(round(target))))
        self.app.processEvents()
        raw = guide["value"]
        self.assertGreater(raw, 3.5)
        self.assertLessEqual(abs(preview.value_to_logical("y", raw) - target), 1.0)
        self.assertAlmostEqual(float(dialog.value_field.text()), raw)
        dialog.value_field.setText("4")
        dialog.value_field.editingFinished.emit()
        self.app.processEvents()
        self.assertEqual(guide["value"], 4.0)

        # Click without movement leaves the exact stored float and the displayed digits unchanged.
        dialog.value_field.setText("4.000000000000001")
        dialog.value_field.editingFinished.emit()
        self.app.processEvents()
        guide = dialog.records[0]
        exact_before = (guide["value"], dialog.value_field.text())
        self.assertEqual(exact_before, (4.000000000000001, "4.000000000000001"))
        dialog.preview.refresh_record(0)
        self.app.processEvents()
        click = QPoint(int(round(preview.value_to_logical("x", 3.0))),
                       int(round(preview.value_to_logical("y", 4.000000000000001))))
        QTest.mouseClick(preview, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, click)
        self.app.processEvents()
        self.assertEqual((guide["value"], dialog.value_field.text()), exact_before)

        # Esc cancels an in-flight pointer gesture without closing the dialog.
        start = QPoint(int(round(preview.value_to_logical("x", 3.0))),
                       int(round(preview.value_to_logical("y", guide["value"]))))
        QTest.mousePress(preview, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
        self.app.processEvents()
        QTest.mouseMove(preview, QPoint(start.x(), start.y() - 25))
        self.app.processEvents()
        self.assertNotEqual(guide["value"], exact_before[0])
        QTest.keyClick(preview, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertTrue(dialog.isVisible())
        self.assertEqual(guide["value"], exact_before[0])
        self.assertEqual(dialog.value_field.text(), exact_before[1])
        QTest.mouseRelease(preview, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                           QPoint(start.x(), start.y() - 25))
        self.app.processEvents()
        dialog.reject()
        self.app.processEvents()

        band = _band(2.0, 4.0)
        bands = self._dialog("bands", ax, [band], host=_Host())
        band = bands.records[0]
        bands.resize(992, 720)
        self.app.processEvents()
        bands.preview.ensure_ready()
        self.app.processEvents()
        bp = bands.preview
        handles = bp.band_handle_points(0)
        upper_start = QPoint(int(round(handles["upper"].x())), int(round(handles["upper"].y())))
        upper_target = bp.value_to_logical("x", 5.0)
        QTest.mousePress(bp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, upper_start)
        self.app.processEvents()
        for step in range(1, 6):
            x = int(round(upper_start.x() + (upper_target - upper_start.x()) * step / 5.0))
            QTest.mouseMove(bp, QPoint(x, upper_start.y()))
            self.app.processEvents()
        QTest.mouseRelease(bp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                           QPoint(int(round(upper_target)), upper_start.y()))
        self.app.processEvents()
        self.assertEqual(band["lower"], 2.0)
        self.assertLessEqual(abs(bp.value_to_logical("x", band["upper"]) - upper_target), 1.0)
        bands.upper_field.setText("5")
        bands.upper_field.editingFinished.emit()
        self.app.processEvents()
        self.assertEqual(band["upper"], 5.0)
        # Body drag preserves the width and keeps the pointer offset (no jump), within one logical pixel.
        mid = bp.band_handle_points(0)["mid"]
        start = QPoint(int(round(mid.x())), int(round(mid.y())))
        shift = bp.value_to_logical("x", 4.5) - bp.value_to_logical("x", 3.5)
        target_x = start.x() + shift
        QTest.mousePress(bp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
        self.app.processEvents()
        for step in range(1, 6):
            x = int(round(start.x() + shift * step / 5.0))
            QTest.mouseMove(bp, QPoint(x, start.y()))
            self.app.processEvents()
        QTest.mouseRelease(bp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                           QPoint(int(round(target_x)), start.y()))
        self.app.processEvents()
        self.assertAlmostEqual(band["upper"] - band["lower"], 3.0, places=9)
        self.assertLessEqual(abs(bp.value_to_logical("x", band["lower"]) - bp.value_to_logical("x", 3.0)), 1.0)
        self.assertLessEqual(abs(bp.value_to_logical("x", band["upper"]) - bp.value_to_logical("x", 6.0)), 1.0)
        # A pointer leaving the preview interrupts the gesture and restores the starting bounds.
        original = (band["lower"], band["upper"])
        QTest.mousePress(bp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
        self.app.processEvents()
        QTest.mouseMove(bp, QPoint(start.x() + 20, start.y()))
        self.app.processEvents()
        QApplication.sendEvent(bp, QEvent(QEvent.Type.Leave))
        self.app.processEvents()
        self.assertEqual((band["lower"], band["upper"]), original)
        QTest.mouseRelease(bp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                           QPoint(start.x() + 20, start.y()))
        self.app.processEvents()
        # Overshooting one handle clamps it against the other while preserving lower < upper.
        bands.preview.set_selected(0)
        self.app.processEvents()
        lower_before = band["lower"]
        handles = bp.band_handle_points(0)
        h = QPoint(int(round(handles["upper"].x())), int(round(handles["upper"].y())))
        left_of_lower = bp.value_to_logical("x", 0.0)
        QTest.mousePress(bp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, h)
        self.app.processEvents()
        QTest.mouseMove(bp, QPoint(int(round(left_of_lower)), h.y()))
        self.app.processEvents()
        QTest.mouseRelease(bp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                           QPoint(int(round(left_of_lower)), h.y()))
        self.app.processEvents()
        self.assertEqual(band["lower"], lower_before)
        self.assertLess(band["lower"], band["upper"])
        self.assertLess(band["upper"], lower_before + 0.1)
        bands.accept()
        self.app.processEvents()
        self.assertLess(bands.result[0]["lower"], bands.result[0]["upper"])

    def test_keyboard_equivalent_focus_tab_f1_and_enter(self):
        fig, ax = _xy_axes()
        host = _Host()
        dialog = self._dialog("guides", ax, [_guide(2.5)], host=host)
        self.assertTrue(dialog.table.hasFocus())
        sequence = []
        for _ in range(9):
            current = self.app.focusWidget() or dialog.table
            QTest.keyClick(current, Qt.Key.Key_Tab)
            self.app.processEvents()
            focus = self.app.focusWidget()
            sequence.append((focus is dialog.value_field, focus is dialog.preview,
                             [key for key, button in dialog.buttons.items() if focus is button],
                             focus is dialog.apply_button, focus is dialog.cancel_button))
        self.assertEqual(sequence, [
            (True, False, [], False, False),
            (False, True, [], False, False),
            (False, False, ["add"], False, False),
            (False, False, ["edit"], False, False),
            (False, False, ["duplicate"], False, False),
            (False, False, ["remove"], False, False),
            (False, False, [], True, False),
            (False, False, [], False, True),
            (False, False, [], False, False),  # wraps to the table
        ])
        dialog.cancel_button.setFocus()
        self.app.processEvents()
        QTest.keyClick(dialog.cancel_button, Qt.Key.Key_Backtab)
        self.app.processEvents()
        self.assertIs(self.app.focusWidget(), dialog.apply_button)

        dialog.table.setFocus()
        self.app.processEvents()
        QTest.keyClick(dialog.table, Qt.Key.Key_F1)
        self.app.processEvents()
        self.assertEqual(host.shortcut_calls, 1)
        self.assertTrue(dialog.isVisible())

        # Keyboard movement: 1 logical pixel, Shift+Arrow 10, Esc restores and keeps the dialog open.
        dialog.preview.setFocus()
        self.app.processEvents()
        original = dialog.records[0]["value"]
        QTest.keyClick(dialog.preview, Qt.Key.Key_Up)
        self.app.processEvents()
        once = dialog.records[0]["value"]
        self.assertGreater(once, original)
        self.assertAlmostEqual(dialog.value_field.text(), _num(once))
        QTest.keyClick(dialog.preview, Qt.Key.Key_Up, Qt.KeyboardModifier.ShiftModifier)
        self.app.processEvents()
        twice = dialog.records[0]["value"]
        step_one = abs(dialog.preview.value_to_logical("y", once) - dialog.preview.value_to_logical("y", original))
        step_ten = abs(dialog.preview.value_to_logical("y", twice) - dialog.preview.value_to_logical("y", once))
        self.assertLessEqual(abs(step_one - 1.0), 0.05)
        self.assertLessEqual(abs(step_ten - 10.0), 0.2)
        self.assertIn("Y =", dialog.preview_status.text())
        QTest.keyClick(dialog.preview, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertTrue(dialog.isVisible())
        self.assertEqual(dialog.records[0]["value"], original)
        # Finishing with an unrelated non-modifier key commits the keyboard gesture.
        QTest.keyClick(dialog.preview, Qt.Key.Key_Down)
        self.app.processEvents()
        moved = dialog.records[0]["value"]
        QTest.keyClick(dialog.preview, Qt.Key.Key_Tab)
        self.app.processEvents()
        self.assertEqual(dialog.records[0]["value"], moved)
        self.assertIs(self.app.focusWidget(), dialog.buttons["add"])

        # Enter in the position field applies the dialog; Esc without a gesture closes it.
        dialog.value_field.setFocus()
        dialog.value_field.setText("3,5")
        QTest.keyClick(dialog.value_field, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertFalse(dialog.isVisible())
        self.assertEqual(dialog.result[0]["value"], 3.5)

        other = self._dialog("guides", ax, [_guide(2.5)], host=_Host())
        QTest.keyClick(other.table, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertFalse(other.isVisible())
        self.assertIsNone(other.result)

        # F1 also works inside the record editors.
        editor_host = _Host()
        editor = GuideEditor(editor_host, ax, _guide(2.5))
        self.addCleanup(self._close_dialog, editor)
        editor.show()
        editor.activateWindow()
        editor.fields["value"].setFocus()
        self.assertTrue(QTest.qWaitForWindowActive(editor, 3000))
        self.assertIs(self.app.focusWidget(), editor.fields["value"])
        QTest.keyClick(editor.fields["value"], Qt.Key.Key_F1)
        self.app.processEvents()
        self.assertEqual(editor_host.shortcut_calls, 1)
        editor.reject()
        self.app.processEvents()

    def test_add_duplicate_hide_remove_empty_and_limits(self):
        fig, ax = _xy_axes()
        guide = _guide(2.5)
        dialog = self._dialog("guides", ax, [], host=_Host())
        self.assertIsNone(dialog.selected())
        self.assertFalse(dialog.value_field.isEnabled())
        self.assertTrue(dialog.buttons["add"].isEnabled())
        self.assertFalse(dialog.buttons["edit"].isEnabled())
        self.assertFalse(dialog.buttons["duplicate"].isEnabled())
        self.assertFalse(dialog.buttons["remove"].isEnabled())
        self.assertTrue(dialog.preview.base is not None)

        original_editor_exec = GuideEditor.exec

        def add_exec(editor):
            editor.show()
            self.app.processEvents()
            editor.fields["axis"].set("y")
            editor.fields["value"].setText("3,25")
            editor.fields["tick"].setChecked(True)
            editor.accept()
            self.app.processEvents()
            return QDialog.DialogCode.Accepted

        GuideEditor.exec = add_exec
        try:
            dialog.add()
            self.app.processEvents()
        finally:
            GuideEditor.exec = original_editor_exec
        self.assertEqual(len(dialog.records), 1)
        self.assertEqual(dialog.selected(), 0)
        self.assertEqual(dialog.records[0]["value"], 3.25)
        self.assertEqual(dialog.value_field.text(), "3.25")
        self.assertEqual(dialog.preview.selected, 0)
        self.assertTrue(dialog.buttons["remove"].isEnabled())
        point = QPoint(int(round(dialog.preview.value_to_logical("x", 4.0))),
                       int(round(dialog.preview.value_to_logical("y", 3.25))))
        self.assertEqual(dialog.preview.hit_test(point), (0, "guide"))

        dialog.duplicate()
        self.app.processEvents()
        self.assertEqual(len(dialog.records), 2)
        self.assertEqual(dialog.selected(), 1)
        self.assertNotEqual(dialog.records[0]["id"], dialog.records[1]["id"])

        def hide_exec(editor):
            editor.show()
            self.app.processEvents()
            editor.fields["visible"].setChecked(False)
            editor.accept()
            self.app.processEvents()
            return QDialog.DialogCode.Accepted

        GuideEditor.exec = hide_exec
        try:
            dialog.edit()
            self.app.processEvents()
        finally:
            GuideEditor.exec = original_editor_exec
        self.assertFalse(dialog.records[1]["visible"])
        self.assertTrue(dialog.preview_note.isVisible())
        self.assertEqual(dialog.preview_note.objectName(), "infoBanner")
        self.assertIn(tr("axis_guides.preview.hidden"), dialog.preview_note.text())
        self.assertTrue(dialog.value_field.isEnabled())
        self.assertEqual(dialog.value_field.text(), "3.25")
        # The hidden copy exactly overlaps the original, which remains clickable.
        # Showing the help banner can resize the plot and invalidate old pixels.
        def hit_at_guide():
            dialog.preview.ensure_ready()
            return dialog.preview.hit_test((dialog.preview.value_to_logical("x", 4.0),
                                            dialog.preview.value_to_logical("y", 3.25)))

        self.assertEqual(hit_at_guide(), (0, "guide"))
        dialog.remove()
        self.app.processEvents()
        self.assertEqual(len(dialog.records), 1)
        self.assertEqual(dialog.selected(), 0)
        self.assertEqual(hit_at_guide(), (0, "guide"))
        GuideEditor.exec = hide_exec
        try:
            dialog.edit()
            self.app.processEvents()
        finally:
            GuideEditor.exec = original_editor_exec
        self.assertFalse(dialog.records[0]["visible"])
        self.assertIsNone(hit_at_guide())
        dialog.remove()
        self.app.processEvents()
        self.assertEqual(dialog.records, [])
        self.assertIsNone(dialog.selected())
        self.assertFalse(dialog.value_field.isEnabled())
        self.assertTrue(dialog.buttons["add"].isEnabled())
        self.assertFalse(dialog.buttons["remove"].isEnabled())

        # Maximum list lengths disable Add and Duplicate while removal stays available.
        many = []
        for index in range(60):
            record = _guide(0.8 + index * 0.1, tick=False, label="")
            many.append(record)
        full = self._dialog("guides", ax, many, host=_Host())
        self.assertEqual(len(full.records), 60)
        self.assertFalse(full.buttons["add"].isEnabled())
        self.assertFalse(full.buttons["duplicate"].isEnabled())
        self.assertTrue(full.buttons["edit"].isEnabled())
        self.assertTrue(full.buttons["remove"].isEnabled())
        full.table.selectRow(59)
        self.app.processEvents()
        self.assertEqual(full.selected(), 59)
        self.assertEqual(full.value_field.text(), _num(many[59]["value"]))
        self.assertTrue(full.preview.base is not None)

        many_bands = []
        for index in range(12):
            many_bands.append(_band(index * 0.4, index * 0.4 + 0.2, axis="x"))
        full_bands = self._dialog("bands", ax, many_bands, host=_Host())
        self.assertFalse(full_bands.buttons["add"].isEnabled())
        self.assertFalse(full_bands.buttons["duplicate"].isEnabled())
        self.assertTrue(full_bands.buttons["remove"].isEnabled())
        full_bands.table.selectRow(11)
        self.app.processEvents()
        self.assertEqual(full_bands.selected(), 11)
        self.assertEqual(full_bands.lower_field.text(), _num(many_bands[11]["lower"]))
        self.assertEqual(full_bands.upper_field.text(), _num(many_bands[11]["upper"]))

    def test_secondary_breaks_categories_and_unsupported_views(self):
        frame = pd.DataFrame({"X": [0, 1, 2, 3], "Left": [1, 2, 3, 4], "Right": [100, 200, 300, 400]})
        twin = xy_series(frame, {"X": "X", "Y columns": ["Left", "Right"],
                                 "Series side": {"Left": "Left", "Right": "Right"}})
        secondary = self._dialog("guides", twin.figure.axes[0], [_guide(2.5)])
        self.assertTrue(secondary.preview_note.isVisible())
        self.assertEqual(secondary.preview_note.objectName(), "infoBanner")
        self.assertIn(tr("axis_guides.preview.limit_secondary"), secondary.preview_note.text())
        self.assertEqual(len(secondary.preview.snapshot.secondary), 1)
        self.assertTrue(secondary.preview.base is not None)

        column = category_graph(pd.DataFrame({"Ctrl": [1.0, 2.0, 3.0], "Drug": [2.0, 4.0, 5.0]}),
                                {"Variables": ["Ctrl", "Drug"]})
        category = self._dialog("guides", column.figure.axes[0], [_guide(3.0), _guide(0.0, axis="x")],
                                overrides={"x": "linear", "y": "linear"})
        self.assertTrue(category.supported)
        self.assertIsNotNone(category.support_note)
        self.assertEqual(category.support_note.objectName(), "muted")
        self.assertIn(tr("axis_guides.note.unsupported_one", axis="X", other="Y"), category.support_note.text())
        self.assertEqual(category.preview.snapshot.editable_axes, ("y",))
        self.assertIsNone(category.preview.guide_logical_positions(1))
        category.table.selectRow(1)
        self.app.processEvents()
        category.value_field.setText("1")
        category.value_field.editingFinished.emit()
        self.app.processEvents()
        self.assertTrue(category.problem.isVisible())
        self.assertEqual(category.records[1]["value"], 0.0)
        category.table.selectRow(0)
        self.app.processEvents()
        category.value_field.setText("3,5")
        category.value_field.editingFinished.emit()
        self.app.processEvents()
        self.assertFalse(category.problem.isVisible())
        self.assertEqual(category.records[0]["value"], 3.5)

        # Probability Y axis is rejected for guides while the numeric X axis stays usable.
        fig = Figure()
        FigureCanvasAgg(fig)
        pax = fig.add_subplot()
        pax.plot([0.1, 0.5, 0.9], [0.2, 0.5, 0.8])
        pax.set_yscale(FRACTION_SCALE)
        probability = self._dialog("guides", pax, [_guide(0.5, axis="x")], overrides={"x": "linear"})
        self.assertTrue(probability.supported)
        self.assertIn(tr("axis_guides.note.unsupported_one", axis="Y", other="X"), probability.support_note.text())
        self.assertEqual(probability.preview.snapshot.editable_axes, ("x",))

        # A non-native imported view keeps the numeric editor state but explains why no preview exists.
        native = Figure()
        FigureCanvasAgg(native)
        nax = native.add_subplot()
        nax.plot([1, 2], [1, 2])
        nax._tramastat_non_native = True
        unsupported = self._dialog("guides", nax, [], host=_Host())
        self.assertFalse(unsupported.supported)
        self.assertIsNone(unsupported.preview.base)
        self.assertEqual(unsupported.support_note.objectName(), "errorBanner")
        self.assertTrue(unsupported.support_note.isVisible())
        self.assertFalse(unsupported.value_field.isEnabled())
        self.assertFalse(unsupported.buttons["add"].isEnabled())
        self.assertTrue(unsupported.apply_button.isEnabled())  # Apply stays reachable for an empty list.

    def test_cancel_outer_format_and_final_confirm_transaction(self):
        from trama_qt.window import MainWindow
        from trama_qt.graph_format import GraphFormatDialog
        from analisi.axis_guides import AXIS_BANDS, AXIS_GUIDES

        temp_dir = Path(tempfile.mkdtemp(prefix="trama-guide-preview-"))
        window = MainWindow()
        window.show()
        self.app.processEvents()
        window.open_path(str(EXAMPLE))
        self.app.processEvents()
        deadline = time.monotonic() + 30
        while (window.job is not None or not window.project.runs) and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.02)
        self.assertTrue(window.project.runs)
        run = window.project.runs[0]
        window.open_sheet(("graph", 0))
        self.app.processEvents()
        deadline = time.monotonic() + 30
        while (window.job is not None or run.result is None) and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.02)
        self.assertIsNotNone(run.result)
        state = {"mode": "cancel", "cancel_child": True, "draft": {}, "raw": {}, "esc": False,
                 "counts": {"apply": 0, "recalc": 0}, "counting": False}
        original_apply = window.project.apply_format
        original_refresh = window.refresh_runs
        original_plan = window.project.plan_refresh

        def counted_apply(*args, **kwargs):
            if state["counting"]:
                state["counts"]["apply"] += 1
            return original_apply(*args, **kwargs)

        def counted_refresh(*args, **kwargs):
            if state["counting"]:
                state["counts"]["recalc"] += 1
            return original_refresh(*args, **kwargs)

        def counted_plan(*args, **kwargs):
            if state["counting"]:
                state["counts"]["recalc"] += 1
            return original_plan(*args, **kwargs)

        window.project.apply_format = counted_apply
        window.refresh_runs = counted_refresh
        window.project.plan_refresh = counted_plan
        project_history = window.project.history

        def drag(widget, start, end, steps=5):
            QTest.mousePress(widget, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
            self.app.processEvents()
            for step in range(1, steps + 1):
                x = int(round(start.x() + (end.x() - start.x()) * step / steps))
                y = int(round(start.y() + (end.y() - start.y()) * step / steps))
                QTest.mouseMove(widget, QPoint(x, y))
                self.app.processEvents()
            QTest.mouseRelease(widget, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end)
            self.app.processEvents()

        def guides_exec(dialog):
            dialog.show()
            self.app.processEvents()
            dialog.activateWindow()
            self.app.processEvents()
            preview = dialog.preview
            preview.ensure_ready()
            self.app.processEvents()
            if state["mode"] == "cancel" and state["cancel_child"]:
                # X/Cancel in the child dialog discards the local draft.
                dialog.value_field.setText("9")
                dialog.value_field.editingFinished.emit()
                self.app.processEvents()
                dialog.close()  # the window X path of the child dialog
                self.app.processEvents()
                return QDialog.DialogCode.Rejected
            self.assertTrue(dialog.isVisible())
            self.assertEqual(dialog.selected(), 0)
            guide = dialog.records[0]
            # Esc mid-gesture leaves the draft and the dialog untouched.
            point = QPoint(int(round(preview.value_to_logical("x", 3.0))),
                           int(round(preview.value_to_logical("y", guide["value"]))))
            QTest.mousePress(preview, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point)
            self.app.processEvents()
            QTest.mouseMove(preview, QPoint(point.x(), point.y() - 14))
            self.app.processEvents()
            moved = guide["value"]
            QTest.keyClick(preview, Qt.Key.Key_Escape)
            self.app.processEvents()
            state["esc"] = (dialog.isVisible() and moved != guide["value"])
            QTest.mouseRelease(preview, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                               QPoint(point.x(), point.y() - 14))
            self.app.processEvents()
            # Real pointer drag towards 4.0, then refine exactly with the numeric field.
            target = preview.value_to_logical("y", 4.0)
            start = QPoint(int(round(preview.value_to_logical("x", 3.0))),
                           int(round(preview.value_to_logical("y", guide["value"]))))
            drag(preview, start, QPoint(start.x(), int(round(target))))
            state["raw"]["guida"] = {
                "valore": guide["value"],
                "errore_px": abs(preview.value_to_logical("y", guide["value"]) - target),
            }
            dialog.value_field.setText("4")
            dialog.value_field.editingFinished.emit()
            self.app.processEvents()
            state["draft"]["guida"] = guide["value"]
            dialog.accept()
            self.app.processEvents()
            return QDialog.DialogCode.Accepted

        def bands_exec(dialog):
            dialog.show()
            self.app.processEvents()
            dialog.activateWindow()
            self.app.processEvents()
            preview = dialog.preview
            preview.ensure_ready()
            self.app.processEvents()
            band = dialog.records[0]
            handles = preview.band_handle_points(0)
            upper_start = QPoint(int(round(handles["upper"].x())), int(round(handles["upper"].y())))
            upper_target = preview.value_to_logical("x", 5.0)
            drag(preview, upper_start, QPoint(int(round(upper_target)), upper_start.y()))
            state["raw"]["bordo"] = {
                "valore": band["upper"],
                "errore_px": abs(preview.value_to_logical("x", band["upper"]) - upper_target),
            }
            dialog.upper_field.setText("5")
            dialog.upper_field.editingFinished.emit()
            self.app.processEvents()
            state["draft"]["estremo"] = [band["lower"], band["upper"]]
            mid = preview.band_handle_points(0)["mid"]
            start = QPoint(int(round(mid.x())), int(round(mid.y())))
            shift = preview.value_to_logical("x", 4.5) - preview.value_to_logical("x", 3.5)
            drag(preview, start, QPoint(int(round(start.x() + shift)), start.y()))
            raw = [band["lower"], band["upper"]]
            state["raw"]["corpo"] = {
                "valori": raw,
                "errori_px": [abs(preview.value_to_logical("x", value) - preview.value_to_logical("x", target))
                              for value, target in zip(raw, [3.0, 6.0])],
            }
            dialog.lower_field.setText("3")
            dialog.lower_field.editingFinished.emit()
            self.app.processEvents()
            dialog.upper_field.setText("6")
            dialog.upper_field.editingFinished.emit()
            self.app.processEvents()
            state["draft"]["traslata"] = [band["lower"], band["upper"]]
            dialog.accept()
            self.app.processEvents()
            return QDialog.DialogCode.Accepted

        def outer_exec(outer):
            outer.show()
            self.app.processEvents()
            outer.activateWindow()
            self.app.processEvents()
            buttons = outer.references_page.findChildren(QPushButton)
            guides_button = next(button for button in buttons if button.text() == tr("graph.guides.button"))
            bands_button = next(button for button in buttons if button.text() == tr("graph.bands.button"))
            if state["mode"] == "cancel" and state["cancel_child"]:
                guides_button.click()
                self.app.processEvents()
                state["cancel_child"] = False
                self.assertEqual([record["value"] for record in outer.guide_records[AXIS_GUIDES]],
                                 [record["value"] for record in original_style[AXIS_GUIDES]])
            guides_button.click()
            self.app.processEvents()
            bands_button.click()
            self.app.processEvents()
            state["draft"]["guida"] = outer.guide_records[AXIS_GUIDES][0]["value"]
            state["draft"]["estremo"] = state["draft"].get("estremo")
            state["draft"]["traslata"] = [outer.guide_records[AXIS_BANDS][0]["lower"],
                                           outer.guide_records[AXIS_BANDS][0]["upper"]]
            if state["mode"] == "cancel":
                state["prima"] = [original_style[AXIS_GUIDES][0]["value"],
                                  original_style[AXIS_BANDS][0]["lower"],
                                  original_style[AXIS_BANDS][0]["upper"]]
                outer.close()  # the window X path
                self.app.processEvents()
                return QDialog.DialogCode.Rejected
            state["counting"] = True
            outer.accept()
            self.app.processEvents()
            accepted = outer.result is not None
            return QDialog.DialogCode.Accepted if accepted else QDialog.DialogCode.Rejected

        original_exec = (GraphFormatDialog.exec, AxisGuidesDialog.exec, AxisBandsDialog.exec)
        GraphFormatDialog.exec = outer_exec
        AxisGuidesDialog.exec = guides_exec
        AxisBandsDialog.exec = bands_exec
        try:
            original_style = deepcopy(window.project.format_inputs(run)[0])
            history_before = len(project_history.changes)
            # First pass: modify drafts, then close the outer format dialog; project and history stay untouched.
            window.format_graph()
            self.app.processEvents()
            state["counting"] = False
            discarded = window.project.format_inputs(run)[0]
            initial_values = [original_style[AXIS_GUIDES][0]["value"],
                              original_style[AXIS_BANDS][0]["lower"],
                              original_style[AXIS_BANDS][0]["upper"]]
            self.assertEqual([discarded[AXIS_GUIDES][0]["value"], discarded[AXIS_BANDS][0]["lower"],
                              discarded[AXIS_BANDS][0]["upper"]], initial_values)
            self.assertEqual(state["prima"], initial_values)
            self.assertEqual(state["draft"]["guida"], 4.0)
            self.assertEqual(state["draft"]["estremo"], [2.0, 5.0])
            self.assertEqual(state["draft"]["traslata"], [3.0, 6.0])
            self.assertTrue(state["esc"])
            self.assertEqual(len(project_history.changes), history_before)
            self.assertEqual(window.project.format_inputs(run)[0], original_style)

            # Second pass: confirm once; one history operation and no statistical recalculation.
            state["mode"] = "accept"
            state["counts"] = {"apply": 0, "recalc": 0}
            window.format_graph()
            self.app.processEvents()
            state["counting"] = False
            final_style = window.project.format_inputs(run)[0]
            self.assertEqual([final_style[AXIS_GUIDES][0]["value"], final_style[AXIS_BANDS][0]["lower"],
                              final_style[AXIS_BANDS][0]["upper"]], [4.0, 3.0, 6.0])
            self.assertEqual(state["counts"], {"apply": 1, "recalc": 0})
            self.assertEqual(len(project_history.changes), history_before + 1)
            for kind in ("guida", "bordo", "corpo"):
                self.assertLessEqual(max(state["raw"][kind].get("errore_px", 0.0),
                                         max(state["raw"][kind].get("errori_px", [0.0]))), 1.0)
            self.assertLessEqual(state["raw"]["guida"]["errore_px"], 1.0)
            self.assertLessEqual(state["raw"]["bordo"]["errore_px"], 1.0)
            self.assertLessEqual(max(state["raw"]["corpo"]["errori_px"]), 1.0)
            # Everything else in the style (colours, widths, hatch, alpha, labels, grid) is preserved.
            expected = deepcopy(original_style)
            expected[AXIS_GUIDES][0]["value"] = 4.0
            expected[AXIS_BANDS][0]["lower"] = 3.0
            expected[AXIS_BANDS][0]["upper"] = 6.0
            self.assertEqual(final_style, expected)
            self.assertEqual(final_style[AXIS_GUIDES][0]["id"], original_style[AXIS_GUIDES][0]["id"])
            self.assertEqual(final_style[AXIS_BANDS][0]["id"], original_style[AXIS_BANDS][0]["id"])

            window.undo()
            self.app.processEvents()
            undone = window.project.format_inputs(run)[0]
            self.assertEqual([undone[AXIS_GUIDES][0]["value"], undone[AXIS_BANDS][0]["lower"],
                              undone[AXIS_BANDS][0]["upper"]], initial_values)
            window.undo(redo=True)
            self.app.processEvents()
            redone = window.project.format_inputs(run)[0]
            self.assertEqual([redone[AXIS_GUIDES][0]["value"], redone[AXIS_BANDS][0]["lower"],
                              redone[AXIS_BANDS][0]["upper"]], [4.0, 3.0, 6.0])

            # Save and reopen: values and IDs match, and export carries the same artists.
            saved = temp_dir / "Anteprima-guide-e-fasce-mod.alab"
            window.project.save(str(saved))
            self.app.processEvents()
            window.open_path(str(saved))
            self.app.processEvents()
            deadline = time.monotonic() + 30
            while (window.job is not None or not window.project.runs) and time.monotonic() < deadline:
                self.app.processEvents()
                time.sleep(0.02)
            reopened = window.project.runs[0]
            window.open_sheet(("graph", 0))
            self.app.processEvents()
            deadline = time.monotonic() + 30
            while (window.job is not None or reopened.result is None) and time.monotonic() < deadline:
                self.app.processEvents()
                time.sleep(0.02)
            reopened_style = window.project.format_inputs(reopened)[0]
            self.assertEqual(reopened_style[AXIS_GUIDES][0]["id"], final_style[AXIS_GUIDES][0]["id"])
            self.assertEqual(reopened_style[AXIS_BANDS][0]["id"], final_style[AXIS_BANDS][0]["id"])
            self.assertEqual([reopened_style[AXIS_GUIDES][0]["value"], reopened_style[AXIS_BANDS][0]["lower"],
                              reopened_style[AXIS_BANDS][0]["upper"]], [4.0, 3.0, 6.0])
            figure = reopened.result.figure
            gids = [str(artist.get_gid() or "") for artist in figure.axes[0].get_children()]
            self.assertIn("trama-axis-guide:" + final_style[AXIS_GUIDES][0]["id"] + ":line", gids)
            self.assertIn("trama-axis-band:" + final_style[AXIS_BANDS][0]["id"], gids)
            export_dir = temp_dir / "export"
            export_dir.mkdir()
            figure.savefig(export_dir / "graph.png")
            figure.savefig(export_dir / "graph.svg")
            figure.savefig(export_dir / "graph.pdf")
            self.assertGreater((export_dir / "graph.png").stat().st_size, 1000)
            self.assertGreater((export_dir / "graph.pdf").stat().st_size, 1000)
            svg = (export_dir / "graph.svg").read_text(encoding="utf-8")
            self.assertIn(final_style[AXIS_GUIDES][0]["id"], svg)
            self.assertIn(final_style[AXIS_BANDS][0]["id"], svg)
        finally:
            GraphFormatDialog.exec, AxisGuidesDialog.exec, AxisBandsDialog.exec = original_exec
            window.project.apply_format = original_apply
            window.refresh_runs = original_refresh
            window.project.plan_refresh = original_plan
            window.project.dirty = False
            window.close()
            self.app.processEvents()
            _flush(self.app)
        self.assertEqual([widget for widget in self.app.topLevelWidgets()
                          if isinstance(widget, QDialog) and widget.isVisible()], [])

    def test_long_text_and_zoomed_view_keep_controls_accessible(self):
        fig, ax = _xy_axes()
        ax.set_xlim(2.0, 6.0)
        ax.set_ylim(1.0, 5.0)
        ax.set_title("Titolo molto lungo " + "x" * 80)
        ax.set_xlabel("Asse X con etichetta lunga " + "y" * 80)
        ax.set_ylabel("Asse Y con etichetta lunga " + "z" * 80)
        long_label = "Etichetta molto lunga " + "L" * 138
        self.assertEqual(len(long_label), 160)
        record = _guide(3.0, label=long_label)
        dialog = self._dialog("guides", ax, [record], host=_Host())
        dialog.resize(992, 720)
        self.app.processEvents()
        dialog.preview.ensure_ready()
        self.app.processEvents()
        self.assertEqual(dialog.records[0]["label"], long_label)
        self.assertEqual(dialog.value_field.text(), "3")
        self.assertTrue(dialog.preview.base is not None)
        self.assertEqual(dialog.preview.snapshot.xlim, (2.0, 6.0))
        self.assertTrue(self._inside(dialog.value_field, dialog))
        self.assertTrue(self._inside(dialog.table, dialog))
        self.assertTrue(self._inside(dialog.preview, dialog))
        self.assertTrue(self._inside(dialog.apply_button, dialog))
        self.assertTrue(self._inside(dialog.cancel_button, dialog))
        self.assertTrue(all(button.isVisible() for button in dialog.buttons.values()))
        # A long label must not break the preview rendering or the numeric editing path.
        dialog.preview.grab()
        dialog.value_field.setText("3,25")
        dialog.value_field.editingFinished.emit()
        self.app.processEvents()
        self.assertEqual(dialog.records[0]["value"], 3.25)
        self.assertEqual(dialog.table.item(0, 1).text(), "3.25")
        dialog.accept()
        self.app.processEvents()
        self.assertFalse(dialog.isVisible())
        self.assertEqual(dialog.result[0]["label"], long_label)
        self.assertEqual(dialog.result[0]["value"], 3.25)

    def test_italian_and_english_strings_dark_theme_and_accessible_names(self):
        from trama_qt import theme

        fig, ax = _xy_axes()
        host = _Host()
        set_language("en")
        english = self._dialog("guides", ax, [_guide(2.5)], host=host)
        self.assertEqual(english.windowTitle(), tr("axis_guides.guides.title"))
        self.assertEqual(english.value_field.accessibleName(), tr("axis_guides.field.value"))
        self.assertEqual(english.value_field.toolTip(), tr("axis_guides.preview.field_hint"))
        self.assertEqual(english.preview_status.text(), tr("axis_guides.preview.status_hint"))
        self.assertEqual(english.preview.accessibleName(), tr("axis_guides.preview.accessible_name"))
        self.assertEqual(english.preview.toolTip(), tr("axis_guides.preview.hint"))
        self.assertEqual(english.table.horizontalHeaderItem(1).text(), tr("axis_guides.col.value"))
        self.assertIn(tr("axis_guides.btn.add"), [button.text() for button in english.buttons.values()])
        self.assertEqual(english.apply_button.text(), tr("axis_guides.btn.apply"))
        self.assertEqual(english.cancel_button.text(), tr("axis_guides.btn.cancel"))
        english.reject()
        self.app.processEvents()

        set_language("it")
        theme.apply(self.app, dark=True)
        self.app.processEvents()
        italian = self._dialog("guides", ax, [_guide(2.5)], host=host)
        self.assertEqual(italian.windowTitle(), tr("axis_guides.guides.title"))
        self.assertIn("Tacche", italian.windowTitle())
        self.assertEqual(italian.table.horizontalHeaderItem(1).text(), "Valore")
        self.assertEqual(italian.value_field.accessibleName(), "Coordinata")
        self.assertIn("virgola", italian.value_field.toolTip())
        self.assertIn("Trascina", italian.preview_status.text())
        self.assertIn("Anteprima", italian.preview.accessibleName())
        self.assertEqual(italian.buttons["add"].text(), "Aggiungi…")
        self.assertEqual(italian.apply_button.text(), "Applica")
        self.assertEqual(italian.cancel_button.text(), "Annulla")
        italian.resize(1000, 700)
        self.app.processEvents()
        self.assertTrue(italian._wide)
        self.assertGreater(italian.preview.width(), 420)
        self.assertGreater(italian.preview.height(), 450)
        self.assertTrue(self._inside(italian.value_field, italian))
        self.assertTrue(self._inside(italian.apply_button, italian))
        self.assertTrue(self._inside(italian.cancel_button, italian))
        self.assertTrue(all(button.isVisible() for button in italian.buttons.values()))
        palette_window = italian.palette().window().color().name().lower()
        self.assertEqual(palette_window, theme.color("bg").name().lower())
        # The preview repaints with the dark theme without touching the graph colours.
        self.assertTrue(italian.preview.base is not None)
        self.assertTrue(theme.STATE["dark"])
        italian.reject()
        self.app.processEvents()

    def test_100_opens_leave_no_dialogs_previews_or_new_figures(self):
        fig, ax = _xy_axes(guides=[_guide(2.5)])
        host = _Host()
        host.show()
        self.app.processEvents()
        self.addCleanup(host.close)
        # Warm up one cycle so Matplotlib caches are built before counting.
        warm = AxisGuidesDialog(host, ax, [_guide(2.5)], {"x": "linear", "y": "linear"})
        warm.show()
        self.app.processEvents()
        warm.reject()
        warm.deleteLater()
        _flush(self.app)
        gc.collect()
        from matplotlib.figure import Figure
        from PySide6.QtCore import QTimer
        figures_before = sum(isinstance(item, Figure) for item in gc.get_objects())
        timers_before = sum(isinstance(item, QTimer) for item in gc.get_objects())
        previews_before = len([widget for widget in QApplication.allWidgets()
                               if isinstance(widget, AxisGuidesPreview)])
        started = time.perf_counter()
        for _ in range(100):
            dialog = AxisGuidesDialog(host, ax, [_guide(2.5)], {"x": "linear", "y": "linear"})
            dialog.show()
            self.app.processEvents()
            self.assertIsNotNone(dialog.preview.base)
            dialog.reject()
            dialog.deleteLater()
            _flush(self.app)
        elapsed = time.perf_counter() - started
        _flush(self.app)
        gc.collect()
        visible = [widget for widget in QApplication.topLevelWidgets()
                   if isinstance(widget, QDialog) and widget.isVisible()]
        previews_after = len([widget for widget in QApplication.allWidgets()
                              if isinstance(widget, AxisGuidesPreview)])
        figures_after = sum(isinstance(item, Figure) for item in gc.get_objects())
        timers_after = sum(isinstance(item, QTimer) for item in gc.get_objects())
        self.assertEqual(visible, [])
        self.assertEqual(previews_after, previews_before)
        self.assertLessEqual(figures_after, figures_before)
        self.assertLessEqual(timers_after, timers_before + 1)
        self.assertLess(elapsed, 90.0)
        # No stale preview callback survives: emitting the theme signal after the cycles is harmless.
        from trama_qt import theme
        theme.SIGNALS.changed.emit()
        self.app.processEvents()
        self.assertEqual(len([widget for widget in QApplication.allWidgets()
                              if isinstance(widget, AxisGuidesPreview)]), previews_before)


if __name__ == "__main__":
    unittest.main()
