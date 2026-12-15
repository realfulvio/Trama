"""Plot insets editor dialog and interactive canvas mode for Classica Qt."""
from copy import deepcopy
from math import hypot, isfinite
import time

import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QColorDialog, QDialog, QDialogButtonBox, QFormLayout,
                               QFrame, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QPushButton, QScrollArea, QVBoxLayout, QWidget)

from analisi.data import decimal_comma
from analisi.i18n import tr, translate_message
from analisi.plot_insets import (DEFAULT_FRAME_WIDTH, DEFAULT_SOURCE_ALPHA, MAX_INSETS, MIN_BOX_SIZE, PLOT_INSETS,
                                 PlotInsetError, apply_plot_insets, inset_metadata, inset_options, insets_problem,
                                 insets_reason, new_inset_id, normalise_plot_insets, suggest_inset_box,
                                 suggest_inset_limits)
from analisi.shape_interaction import event_key

from . import theme
from .strings import qt
from .theme import fit_dialog

_ARROWS = {
    Qt.Key.Key_Left: (-1.0, 0.0),
    Qt.Key.Key_Right: (1.0, 0.0),
    Qt.Key.Key_Up: (0.0, 1.0),
    Qt.Key.Key_Down: (0.0, -1.0),
}
_DRAG_INTERVAL_S = 0.016


def translate_insets_error(error):
    text = str(error)
    translated = translate_message(text, "plot_insets.error.")
    return translated if translated != text else translate_message(text)


def insets_summary(records):
    count = len(records or ())
    if count == 0:
        return tr("plot_insets.summary_none")
    if count == 1:
        return tr("plot_insets.summary_one")
    return tr("plot_insets.summary_many", count=count)


def _format_num(value):
    return f"{float(value):g}"


def _parse_num(text, field_label):
    cleaned = text.strip()
    if not cleaned or "_" in cleaned:
        raise ValueError(tr("plot_insets.error.number", field=field_label))
    try:
        value = float(decimal_comma(cleaned))
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError(tr("plot_insets.error.number", field=field_label)) from error
    if not isfinite(value):
        raise ValueError(tr("plot_insets.error.number", field=field_label))
    return value


def _color_picker_button(field):
    button = QPushButton(tr("graph.field.pick"))
    button.setAutoDefault(False)

    def pick():
        current = field.text().strip() or "#216a94"
        initial = QColor(current)
        if not initial.isValid():
            initial = QColor("#216a94")
        chosen = QColorDialog.getColor(initial, field.window())
        if chosen.isValid():
            field.setText(chosen.name())

    button.clicked.connect(pick)
    return button


class _CanvasKeys(QObject):
    """Canvas editing keys while inset edit mode is active."""

    def __init__(self, controller):
        super().__init__(controller.canvas)
        self.controller = controller

    def eventFilter(self, _watched, event):
        kind = event.type()
        if kind in (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress):
            name = self.controller.key_name(event)
            if name is None:
                return False
            if kind == QEvent.Type.ShortcutOverride:
                event.accept()
                return True
            return self.controller.key(name)
        if kind == QEvent.Type.FocusOut and self.controller.gesture is not None:
            self.controller.cancel()
        return False


class InsetCanvasController:
    """Opt-in interactive creation, drag-move, and corner-resize for plot insets on a canvas.

    When ``mode`` is ``None`` (normal mode), pointer and key events are ignored completely so pan,
    zoom, annotations, shapes, linked tables and point picking remain untouched.
    During mouse drag, previews use cached ``copy_from_bbox`` + ``restore_region`` + ``blit``
    throttled to ~60 Hz with zero figure or data reallocations.
    """

    def __init__(
        self,
        canvas,
        primary,
        *,
        records,
        commit,
        status=lambda _msg: None,
        allowed=lambda: True,
        mode_changed=lambda _mode: None,
        select_changed=lambda _ident: None,
        on_create_rect=None,
        allow_delete=True,
    ):
        self.canvas = canvas
        self.primary = primary
        self.figure = primary.figure
        self.records = records
        self.commit = commit
        self.status = status
        self.allowed = allowed
        self.mode_changed = mode_changed
        self.select_changed = select_changed
        self.on_create_rect = on_create_rect
        self.allow_delete = allow_delete
        self.mode = None  # None | "edit" | "create_only"
        self.selected = None
        self.gesture = None
        self._filter = None
        self._closed = False
        self._drag_cache = None
        self._last_preview_t = 0.0
        self._cursor_owned = False
        self.connections = [
            canvas.mpl_connect(name, cb)
            for name, cb in (
                ("button_press_event", self.press),
                ("motion_notify_event", self.motion),
                ("button_release_event", self.release),
                ("draw_event", self.draw_overlay),
            )
        ]

    def _dpr(self):
        return max(1.0, float(getattr(self.canvas, "device_pixel_ratio", 1.0) or 1.0))

    def _bind_keys(self):
        if self._filter is not None:
            return
        self._filter = _CanvasKeys(self)
        self.canvas.installEventFilter(self._filter)
        self.canvas.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.canvas.setFocus(Qt.FocusReason.OtherFocusReason)

    def _unbind_keys(self):
        if self._filter is not None:
            try:
                self.canvas.removeEventFilter(self._filter)
            except RuntimeError:
                pass
            self._filter = None

    def _set_cursor(self, shape):
        if shape is None:
            if self._cursor_owned:
                try:
                    self.canvas.unsetCursor()
                except RuntimeError:
                    pass
                self._cursor_owned = False
            return
        try:
            self.canvas.setCursor(shape)
            self._cursor_owned = True
        except RuntimeError:
            pass

    def set_mode(self, mode):
        if mode not in (None, "edit", "create_only"):
            raise ValueError("Unknown plot inset mode.")
        self.cancel(redraw=False)
        self.mode = mode
        if mode is None:
            self._unbind_keys()
            self._set_cursor(None)
            self.status(tr("plot_insets.canvas.off"))
        else:
            self._bind_keys()
            if mode == "create_only":
                self._set_cursor(Qt.CursorShape.CrossCursor)
                self.status(tr("plot_insets.canvas.creating"))
            else:
                self.status(tr("plot_insets.canvas.help"))
        self.mode_changed(mode)
        self.canvas.draw_idle()

    def close(self):
        if self._closed:
            return
        self._closed = True
        self.cancel(redraw=False)
        self._unbind_keys()
        self._set_cursor(None)
        for cid in self.connections:
            try:
                self.canvas.mpl_disconnect(cid)
            except (AttributeError, ValueError):
                pass
        self.connections = []

    def cancel(self, *, redraw=True):
        self._end_drag_cache()
        if self.gesture is not None:
            self.gesture = None
            if redraw and not self._closed:
                self.canvas.draw_idle()

    def _box_display_rect(self, box):
        """Return ``(x0, y0, x1, y1)`` in Matplotlib display pixels (bottom-left origin)."""
        bbox = self.primary.get_window_extent()
        left, top, width, height = box
        x0 = bbox.x0 + left * bbox.width
        x1 = bbox.x0 + (left + width) * bbox.width
        y1 = bbox.y0 + (1.0 - top) * bbox.height
        y0 = bbox.y0 + (1.0 - top - height) * bbox.height
        return x0, y0, x1, y1

    def _corner_points(self, box):
        x0, y0, x1, y1 = self._box_display_rect(box)
        return {
            "sw": (x0, y0),
            "nw": (x0, y1),
            "se": (x1, y0),
            "ne": (x1, y1),
        }

    def _hit_handle(self, event, record):
        if event.x is None or event.y is None or record is None:
            return None
        tol = 7.0 * self._dpr()
        for name, (hx, hy) in self._corner_points(record["box"]).items():
            if hypot(float(event.x) - hx, float(event.y) - hy) <= tol:
                return name
        return None

    def _hit_box(self, event):
        if event.x is None or event.y is None:
            return None
        px, py = float(event.x), float(event.y)
        for record in reversed(self.records()):
            x0, y0, x1, y1 = self._box_display_rect(record["box"])
            if x0 <= px <= x1 and y0 <= py <= y1:
                return record
        return None

    def _inside_primary(self, event):
        if event.x is None or event.y is None:
            return False
        return bool(self.primary.get_window_extent().contains(event.x, event.y))

    def _begin_drag_cache(self):
        try:
            self.canvas.draw()
            bg = self.canvas.copy_from_bbox(self.figure.bbox)
            self._drag_cache = {"bg": bg, "size": self.canvas.get_width_height()}
            self._last_preview_t = 0.0
        except Exception:
            self._drag_cache = None

    def _end_drag_cache(self):
        self._drag_cache = None

    def _draw_preview_overlay(self, gesture, renderer):
        accent = theme.T.get("accent", "#0A7C76")
        if gesture["kind"] == "create":
            sx, sy = gesture["start_px"]
            cx, cy = gesture["current_px"]
            x0, y0 = min(sx, cx), min(sy, cy)
            w, h = abs(cx - sx), abs(cy - sy)
            patch = Rectangle(
                (x0, y0),
                w,
                h,
                transform=None,
                facecolor=(0.04, 0.49, 0.46, 0.10),
                edgecolor=accent,
                linewidth=1.5 * self._dpr(),
                linestyle="--",
                clip_on=False,
            )
            patch.set_figure(self.figure)
            patch.draw(renderer)
            return
        box = gesture.get("candidate_box")
        if box is None:
            return
        x0, y0, x1, y1 = self._box_display_rect(box)
        patch = Rectangle(
            (x0, y0),
            x1 - x0,
            y1 - y0,
            transform=None,
            facecolor=(0.04, 0.49, 0.46, 0.08),
            edgecolor=accent,
            linewidth=1.8 * self._dpr(),
            linestyle="--",
            clip_on=False,
        )
        patch.set_figure(self.figure)
        patch.draw(renderer)
        self._draw_handles(box, renderer, accent)

    def _draw_handles(self, box, renderer, color):
        r = 3.5 * self._dpr()
        for hx, hy in self._corner_points(box).values():
            handle = Rectangle(
                (hx - r, hy - r),
                2 * r,
                2 * r,
                transform=None,
                facecolor="#FFFFFF",
                edgecolor=color,
                linewidth=1.2 * self._dpr(),
                clip_on=False,
            )
            handle.set_figure(self.figure)
            handle.draw(renderer)

    def _render_drag(self, *, force=False):
        if self.gesture is None:
            return
        now = time.monotonic()
        if not force and (now - self._last_preview_t) < _DRAG_INTERVAL_S:
            return
        self._last_preview_t = now
        cache = self._drag_cache
        if cache is not None and cache["size"] == self.canvas.get_width_height():
            try:
                self.canvas.restore_region(cache["bg"])
                renderer = self.canvas.get_renderer()
                self._draw_preview_overlay(self.gesture, renderer)
                self.canvas.blit(self.figure.bbox)
                return
            except Exception:
                self._end_drag_cache()
        self.canvas.draw_idle()

    def draw_overlay(self, event):
        if self._closed or self.mode != "edit" or event is None:
            return
        renderer = event.renderer
        if renderer is None:
            return
        if self.gesture is not None and self._drag_cache is None:
            self._draw_preview_overlay(self.gesture, renderer)
            return
        if self.selected is None:
            return
        rec = next((r for r in self.records() if r["id"] == self.selected), None)
        if rec is None:
            return
        accent = theme.T.get("accent", "#0A7C76")
        x0, y0, x1, y1 = self._box_display_rect(rec["box"])
        outline = Rectangle(
            (x0, y0),
            x1 - x0,
            y1 - y0,
            transform=None,
            facecolor="none",
            edgecolor=accent,
            linewidth=1.5 * self._dpr(),
            linestyle=":",
            clip_on=False,
        )
        outline.set_figure(self.figure)
        outline.draw(renderer)
        self._draw_handles(rec["box"], renderer, accent)

    def _candidate_box(self, gesture, cur_x, cur_y):
        bbox = self.primary.get_window_extent()
        if bbox.width <= 0 or bbox.height <= 0:
            return list(gesture["start_box"])
        dx = (cur_x - gesture["start_px"][0]) / bbox.width
        dy = -(cur_y - gesture["start_px"][1]) / bbox.height  # top-left origin
        l0, t0, w0, h0 = gesture["start_box"]
        if gesture["kind"] == "move":
            left = max(0.0, min(1.0 - w0, l0 + dx))
            top = max(0.0, min(1.0 - h0, t0 + dy))
            return [round(left, 4), round(top, 4), round(w0, 4), round(h0, 4)]

        corner = gesture["corner"]
        r0 = l0 + w0
        b0 = t0 + h0
        left, top, right, bottom = l0, t0, r0, b0
        if "w" in corner:
            left = max(0.0, min(r0 - MIN_BOX_SIZE, l0 + dx))
        if "e" in corner:
            right = min(1.0, max(l0 + MIN_BOX_SIZE, r0 + dx))
        if "n" in corner:
            top = max(0.0, min(b0 - MIN_BOX_SIZE, t0 + dy))
        if "s" in corner:
            bottom = min(1.0, max(t0 + MIN_BOX_SIZE, b0 + dy))
        return [round(left, 4), round(top, 4), round(right - left, 4), round(bottom - top, 4)]

    def press(self, event):
        if self._closed or self.mode is None or event.button != 1:
            return
        if not self.allowed():
            self.set_mode(None)
            return
        if not self._inside_primary(event):
            return
        self.cancel(redraw=False)
        items = list(self.records())
        if self.mode == "edit":
            sel = next((r for r in items if r["id"] == self.selected), None)
            corner = self._hit_handle(event, sel)
            if corner is not None:
                self.gesture = {
                    "kind": "resize",
                    "id": sel["id"],
                    "corner": corner,
                    "start_px": (float(event.x), float(event.y)),
                    "start_box": list(sel["box"]),
                    "candidate_box": list(sel["box"]),
                    "moved": False,
                }
                return
            hit = self._hit_box(event)
            if hit is not None:
                self.selected = hit["id"]
                self.select_changed(self.selected)
                self.status(tr("plot_insets.canvas.selected", id=hit["id"],
                               left=hit["box"][0], top=hit["box"][1], width=hit["box"][2], height=hit["box"][3]))
                self.gesture = {
                    "kind": "move",
                    "id": hit["id"],
                    "start_px": (float(event.x), float(event.y)),
                    "start_box": list(hit["box"]),
                    "candidate_box": list(hit["box"]),
                    "moved": False,
                }
                self.canvas.draw_idle()
                return
            if len(items) >= MAX_INSETS:
                self.selected = None
                self.select_changed(None)
                self.status(tr("plot_insets.canvas.max_reached"))
                self.canvas.draw_idle()
                return

        self.gesture = {
            "kind": "create",
            "start_px": (float(event.x), float(event.y)),
            "current_px": (float(event.x), float(event.y)),
            "moved": False,
        }

    def motion(self, event):
        if self._closed or self.mode is None:
            return
        if self.gesture is None:
            if not self.allowed():
                self._set_cursor(None)
                return
            if self.mode == "create_only":
                self._set_cursor(Qt.CursorShape.CrossCursor if self._inside_primary(event) else Qt.CursorShape.ArrowCursor)
                return
            items = list(self.records())
            sel = next((r for r in items if r["id"] == self.selected), None)
            if self._hit_handle(event, sel) is not None:
                self._set_cursor(Qt.CursorShape.SizeFDiagCursor)
            elif self._hit_box(event) is not None:
                self._set_cursor(Qt.CursorShape.OpenHandCursor)
            elif self._inside_primary(event) and len(items) < MAX_INSETS:
                self._set_cursor(Qt.CursorShape.CrossCursor)
            else:
                self._set_cursor(Qt.CursorShape.ArrowCursor)
            return

        if event.x is None or event.y is None or not self.allowed():
            self.cancel()
            return
        cx, cy = float(event.x), float(event.y)
        sx, sy = self.gesture["start_px"]
        if not self.gesture["moved"]:
            if hypot(cx - sx, cy - sy) < 3.0 * self._dpr():
                return
            self.gesture["moved"] = True
            self._begin_drag_cache()
        if self.gesture["kind"] == "create":
            bbox = self.primary.get_window_extent()
            cx = max(bbox.x0, min(bbox.x1, cx))
            cy = max(bbox.y0, min(bbox.y1, cy))
            self.gesture["current_px"] = (cx, cy)
            self._render_drag()
            return
        candidate = self._candidate_box(self.gesture, cx, cy)
        self.gesture["candidate_box"] = candidate
        self.status(tr("plot_insets.canvas.selected", id=self.gesture["id"],
                       left=candidate[0], top=candidate[1], width=candidate[2], height=candidate[3]))
        self._render_drag()

    def release(self, event):
        if self._closed or self.gesture is None or event.button != 1:
            return
        gesture = self.gesture
        self.gesture = None
        self._end_drag_cache()
        if not gesture["moved"] or event.x is None or event.y is None or not self.allowed():
            self.canvas.draw_idle()
            return

        if gesture["kind"] == "create":
            bbox = self.primary.get_window_extent()
            sx, sy = gesture["start_px"]
            ex = max(bbox.x0, min(bbox.x1, float(event.x)))
            ey = max(bbox.y0, min(bbox.y1, float(event.y)))
            if hypot(ex - sx, ey - sy) < 6.0 * self._dpr():
                self.canvas.draw_idle()
                return
            inv = self.primary.transData.inverted()
            d0 = inv.transform((sx, sy))
            d1 = inv.transform((ex, ey))
            x0, x1 = sorted((float(d0[0]), float(d1[0])))
            y0, y1 = sorted((float(d0[1]), float(d1[1])))
            if not (isfinite(x0) and isfinite(x1) and isfinite(y0) and isfinite(y1) and x0 < x1 and y0 < y1):
                self.canvas.draw_idle()
                return
            if self.primary.get_xscale() == "log" and x0 <= 0:
                self.status(translate_insets_error(tr("plot_insets.error.p_log_limits", axis="X")))
                self.canvas.draw_idle()
                return
            if self.primary.get_yscale() == "log" and y0 <= 0:
                self.status(translate_insets_error(tr("plot_insets.error.p_log_limits", axis="Y")))
                self.canvas.draw_idle()
                return
            if self.on_create_rect is not None:
                self.on_create_rect([x0, x1], [y0, y1])
                return
            items = deepcopy(list(self.records()))
            if len(items) >= MAX_INSETS:
                self.status(tr("plot_insets.canvas.max_reached"))
                self.canvas.draw_idle()
                return
            ident = new_inset_id([r["id"] for r in items])
            items.append({
                "id": ident,
                "x": [round(x0, 6), round(x1, 6)],
                "y": [round(y0, 6), round(y1, 6)],
                "box": suggest_inset_box(items),
            })
            self.selected = ident
            self.select_changed(ident)
            self.commit(items)
            return

        candidate = self._candidate_box(gesture, float(event.x), float(event.y))
        items = deepcopy(list(self.records()))
        for item in items:
            if item["id"] == gesture["id"]:
                item["box"] = candidate
                break
        self.commit(items)

    def key_name(self, event):
        key, modifiers = event.key(), event.modifiers()
        ctrl = bool(modifiers & Qt.KeyboardModifier.ControlModifier)
        shift = bool(modifiers & Qt.KeyboardModifier.ShiftModifier)
        if modifiers & (Qt.KeyboardModifier.AltModifier | Qt.KeyboardModifier.MetaModifier):
            return None
        if key == Qt.Key.Key_Escape and not (ctrl or shift):
            return "escape"
        if key in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace) and not (ctrl or shift) and self.allow_delete:
            return "delete"
        if key in _ARROWS:
            return "+".join([*(["ctrl"] if ctrl else []), *(["shift"] if shift else []),
                             {Qt.Key.Key_Left: "left", Qt.Key.Key_Right: "right",
                              Qt.Key.Key_Up: "up", Qt.Key.Key_Down: "down"}[key]])
        return None

    def key(self, name):
        if name == "escape":
            if self.gesture is not None:
                self.cancel()
                return True
            if self.mode is not None:
                self.set_mode(None)
                return True
            return False
        if self.mode != "edit" or self.selected is None:
            return False
        items = deepcopy(list(self.records()))
        target = next((r for r in items if r["id"] == self.selected), None)
        if target is None:
            return False
        if name == "delete":
            updated = [r for r in items if r["id"] != self.selected]
            self.selected = updated[0]["id"] if updated else None
            self.select_changed(self.selected)
            self.commit(updated)
            return True
        parts = set(name.split("+"))
        step = 0.05 if "shift" in parts else 0.01
        dx = (-step if "left" in parts else step if "right" in parts else 0.0)
        dy = (-step if "up" in parts else step if "down" in parts else 0.0)
        if not dx and not dy:
            return False
        l0, t0, w0, h0 = target["box"]
        target["box"] = [
            round(max(0.0, min(1.0 - w0, l0 + dx)), 4),
            round(max(0.0, min(1.0 - h0, t0 + dy)), 4),
            w0,
            h0,
        ]
        self.commit(items)
        return True


class GraphInsets:
    """MainWindow adapter for interactive plot inset editing on the graph page."""

    def __init__(self, window):
        self.window = window
        self.controller = None
        self.run = self.canvas = self.toolbar = None
        self.action = None

    def create_actions(self):
        w = self.window
        self.action = w._action(
            "edit_plot_insets",
            tr("plot_insets.edit_action"),
            self.toggle,
            icon="zoom-in",
            tip=tr("plot_insets.edit_tip"),
        )
        self.action.setCheckable(True)

    def toggle(self):
        checked = bool(self.action and self.action.isChecked())
        if self.controller is None:
            if self.action is not None:
                self.action.setChecked(False)
            return
        if checked:
            w = self.window
            if w.plot_tools is not None and w.plot_tools.mode:
                for tool_name in ("pan", "zoom"):
                    act = w.plot_tools._actions.get(tool_name)
                    if act is not None and act.isChecked():
                        act.trigger()
            if w.drawing.controller is not None and w.drawing.controller.mode is not None:
                w.drawing.start(None)
            if w.table_move.active:
                w.table_move.start(False)
            if w.xy_region_active():
                w.exit_xy_region_mode()
            self.controller.set_mode("edit")
        else:
            self.controller.set_mode(None)

    def allowed(self):
        w, tools = self.window, self.toolbar
        return (
            w.gallery is None
            and w.job is None
            and self.controller is not None
            and not w.xy_region_active()
            and not (tools is not None and tools.mode)
            and not (w.drawing.controller is not None and w.drawing.controller.mode)
            and not w.table_move.active
            and not (w.inspector is not None and w.inspector.has_draft)
        )

    def attach(self, page, canvas, tools, run):
        self.detach()
        self.run, self.canvas, self.toolbar = run, canvas, tools
        figure = run.result.figure if run.result is not None else None
        primary = figure.axes[0] if figure is not None and figure.axes else None
        if primary is not None and insets_problem(primary) is None:
            self.controller = InsetCanvasController(
                canvas,
                primary,
                records=lambda: deepcopy((run.style or {}).get(PLOT_INSETS, [])),
                commit=lambda records: self._commit(run, records),
                status=self.window.status,
                allowed=self.allowed,
                mode_changed=lambda _mode: self.sync(),
            )
            if tools is not None and self.action is not None:
                tools.addAction(self.action)
        self.sync()

    def detach(self):
        ctrl, self.controller = self.controller, None
        if ctrl is not None:
            ctrl.close()
        self.run = self.canvas = self.toolbar = None
        self.sync()

    def cancel(self):
        if self.controller is not None:
            self.controller.cancel()

    def _commit(self, run, records):
        w = self.window
        try:
            changed = w.project.change_graph_style_option(
                run, PLOT_INSETS, records if records else None, tr("plot_insets.title")
            )
        except ValueError as error:
            w.error(translate_insets_error(error))
            return
        if changed:
            if w.inspector is not None and w.inspector.figure is run.result.figure:
                w.inspector.discard()
            w.update_title()
            w.update_actions()
            if self.canvas is not None:
                self.canvas.draw_idle()
            w.status(tr("plot_insets.title"))

    def sync(self):
        if self.action is None:
            return
        enabled = self.controller is not None and self.window.gallery is None and self.window.job is None
        self.action.setEnabled(enabled)
        active = self.controller is not None and self.controller.mode is not None
        if self.action.isChecked() != active:
            self.action.blockSignals(True)
            self.action.setChecked(active)
            self.action.blockSignals(False)


def _copy_preview_figure(source_figure):
    """Build a lightweight preview Figure mirroring primary scale, limits and data artists."""
    preview = Figure(figsize=(4.6, 3.3), dpi=90, layout="constrained")
    src = source_figure.axes[0]
    ax = preview.add_subplot(111)
    ax._trama_insets_support = True
    ax._tramastat_numeric_axes = ("x", "y")
    ax.set_facecolor(src.get_facecolor())
    preview.set_facecolor(source_figure.get_facecolor())
    for name in ("left", "bottom", "right", "top"):
        s_spine = src.spines[name]
        ax.spines[name].set_visible(s_spine.get_visible())
        ax.spines[name].set_edgecolor(s_spine.get_edgecolor())
        ax.spines[name].set_linewidth(s_spine.get_linewidth())
    ax.set_xscale(src.get_xscale(), nonpositive="mask") if src.get_xscale() == "log" else ax.set_xscale(src.get_xscale())
    ax.set_yscale(src.get_yscale(), nonpositive="mask") if src.get_yscale() == "log" else ax.set_yscale(src.get_yscale())
    ax.set_xlim(src.get_xlim())
    ax.set_ylim(src.get_ylim())
    ax.set_title(src.get_title(), fontsize=9, color=src.title.get_color(), parse_math=False)
    ax.set_xlabel(src.get_xlabel(), fontsize=8, color=src.xaxis.label.get_color(), parse_math=False)
    ax.set_ylabel(src.get_ylabel(), fontsize=8, color=src.yaxis.label.get_color(), parse_math=False)
    ax.tick_params(axis="both", labelsize=7, colors=src.spines["left"].get_edgecolor())
    for line in src.lines:
        gid = str(line.get_gid() or "")
        if gid.startswith(("tramastat-shape-", "trama-axis-guide:", "trama-axis-band:", "trama-axis-break:",
                           "trama-point-indicator", "trama-inset")):
            continue
        x = np.asarray(line.get_xdata(orig=False), dtype=float)
        y = np.asarray(line.get_ydata(orig=False), dtype=float)
        if len(x) > 4000:
            step = max(1, len(x) // 4000)
            x, y = x[::step], y[::step]
        clone = Line2D(x, y)
        clone.update_from(line)
        clone.set_transform(ax.transData)
        ax.add_artist(clone)
    for col in src.collections:
        gid = str(col.get_gid() or "")
        if gid.startswith(("trama-inset", "trama-axis-")):
            continue
        if hasattr(col, "get_segments"):
            from matplotlib.collections import LineCollection
            lc = LineCollection(col.get_segments()[:2000])
            lc.update_from(col)
            lc.set_transform(ax.transData)
            ax.add_collection(lc, autolim=False)
    return preview


class PlotInsetsDialog(QDialog):
    """Modal editor for up to 4 plot insets with keyboard controls and live preview.

    ``result`` is the validated ``list[dict]`` after Apply (``[]`` when cleared), or ``None``
    when cancelled.
    """

    def __init__(self, parent, axes, records, *, preview=None, scales=None, busy=None):
        super().__init__(parent)
        owner = parent
        while owner is not None:
            if (show_shortcuts := getattr(owner, "show_shortcuts", None)) is not None:
                QShortcut(QKeySequence("F1"), self, activated=show_shortcuts)
                break
            owner = owner.parentWidget()
        self.setWindowTitle(tr("plot_insets.title"))
        self.axes = axes
        self.initial = deepcopy(list(records or []))
        self.draft = deepcopy(self.initial)
        self.scales = scales or {
            "x": axes.get_xscale(),
            "y": axes.get_yscale(),
        }
        self._live_preview = preview
        self._busy_check = busy
        self._previewed = False
        self._loading = False
        self.result = None

        self._build()
        self._refresh_list(select=0 if self.draft else -1)
        self._refresh_scope_banner()
        self._update_preview_canvas()
        fit_dialog(self, 960, 640)

    def _build(self):
        outer = QVBoxLayout(self)
        self.scope_banner = QLabel()
        self.scope_banner.setObjectName("infoBanner")
        self.scope_banner.setWordWrap(True)
        self.scope_banner.hide()
        outer.addWidget(self.scope_banner)

        self.error_banner = QLabel()
        self.error_banner.setObjectName("errorBanner")
        self.error_banner.setWordWrap(True)
        self.error_banner.hide()
        outer.addWidget(self.error_banner)

        columns = QHBoxLayout()
        outer.addLayout(columns, 1)

        # Left column: list + keyboard-editable fields
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 6, 0)

        list_group = QGroupBox(tr("plot_insets.list"))
        list_vbox = QVBoxLayout(list_group)
        self.list = QListWidget()
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list.setMinimumHeight(88)
        self.list.setMaximumHeight(120)
        self.list.currentRowChanged.connect(self._row_changed)
        list_vbox.addWidget(self.list)

        row_btns = QHBoxLayout()
        self.add_btn = QPushButton(tr("plot_insets.btn.add"))
        self.dup_btn = QPushButton(tr("plot_insets.btn.duplicate"))
        self.rem_btn = QPushButton(tr("plot_insets.btn.remove"))
        self.up_btn = QPushButton(tr("plot_insets.btn.up"))
        self.down_btn = QPushButton(tr("plot_insets.btn.down"))
        for btn, handler in (
            (self.add_btn, self._add_inset),
            (self.dup_btn, self._duplicate_inset),
            (self.rem_btn, self._remove_inset),
            (self.up_btn, lambda: self._move_inset(-1)),
            (self.down_btn, lambda: self._move_inset(1)),
        ):
            btn.setAutoDefault(False)
            btn.clicked.connect(handler)
            row_btns.addWidget(btn)
        list_vbox.addLayout(row_btns)
        left_layout.addWidget(list_group)

        # Source limits group
        src_group = QGroupBox(tr("plot_insets.group.source"))
        src_grid = QGridLayout(src_group)
        self.fields = {}
        for idx, (key, caption) in enumerate((
            ("xmin", "plot_insets.field.xmin"),
            ("xmax", "plot_insets.field.xmax"),
            ("ymin", "plot_insets.field.ymin"),
            ("ymax", "plot_insets.field.ymax"),
        )):
            r, c = divmod(idx, 2)
            field = self.fields[key] = QLineEdit()
            field.setAccessibleName(tr(caption))
            field.editingFinished.connect(self._commit_fields_to_draft)
            src_grid.addWidget(QLabel(tr(caption)), r, c * 2)
            src_grid.addWidget(field, r, c * 2 + 1)
        self.select_btn = QPushButton(tr("plot_insets.btn.select_on_graph"))
        self.select_btn.setCheckable(True)
        self.select_btn.setAutoDefault(False)
        self.select_btn.toggled.connect(self._toggle_select_mode)
        src_grid.addWidget(self.select_btn, 2, 0, 1, 4)
        left_layout.addWidget(src_group)

        # Box geometry group
        box_group = QGroupBox(tr("plot_insets.group.box"))
        box_grid = QGridLayout(box_group)
        for idx, (key, caption) in enumerate((
            ("left", "plot_insets.field.left"),
            ("top", "plot_insets.field.top"),
            ("width", "plot_insets.field.width"),
            ("height", "plot_insets.field.height"),
        )):
            r, c = divmod(idx, 2)
            field = self.fields[key] = QLineEdit()
            field.setAccessibleName(tr(caption))
            field.editingFinished.connect(self._commit_fields_to_draft)
            box_grid.addWidget(QLabel(tr(caption)), r, c * 2)
            box_grid.addWidget(field, r, c * 2 + 1)
        left_layout.addWidget(box_group)

        # Appearance & options group
        app_group = QGroupBox(tr("plot_insets.group.appearance"))
        app_form = QFormLayout(app_group)
        self.checks = {}
        for key, caption in (
            ("highlight_source", "plot_insets.field.highlight_source"),
            ("connectors", "plot_insets.field.connectors"),
            ("legend_visible", "plot_insets.field.legend_visible"),
            ("show_ticks", "plot_insets.field.show_ticks"),
        ):
            chk = self.checks[key] = QCheckBox(tr(caption))
            chk.toggled.connect(self._commit_fields_to_draft)
            app_form.addRow(chk)

        for key, caption in (
            ("frame_color", "plot_insets.field.frame_color"),
            ("source_color", "plot_insets.field.source_color"),
        ):
            field = self.fields[key] = QLineEdit()
            field.setAccessibleName(tr(caption))
            field.editingFinished.connect(self._commit_fields_to_draft)
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.addWidget(field, 1)
            pick = _color_picker_button(field)
            pick.clicked.connect(self._commit_fields_to_draft)
            row.addWidget(pick)
            app_form.addRow(tr(caption), row)

        for key, caption in (
            ("frame_width", "plot_insets.field.frame_width"),
            ("source_alpha", "plot_insets.field.source_alpha"),
        ):
            field = self.fields[key] = QLineEdit()
            field.setAccessibleName(tr(caption))
            field.editingFinished.connect(self._commit_fields_to_draft)
            app_form.addRow(tr(caption), field)

        left_layout.addWidget(app_group)
        left_layout.addStretch(1)
        scroll.setWidget(left_panel)
        scroll.setMinimumWidth(425)
        columns.addWidget(scroll, 5)

        # Right column: live interactive preview
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)
        self.preview_figure = _copy_preview_figure(self.axes.figure)
        self.preview_canvas = FigureCanvasQTAgg(self.preview_figure)
        self.preview_canvas.setMinimumSize(320, 260)
        right_layout.addWidget(self.preview_canvas, 1)
        self.preview_hint = QLabel(tr("plot_insets.hint.preview"))
        self.preview_hint.setObjectName("muted")
        self.preview_hint.setWordWrap(True)
        right_layout.addWidget(self.preview_hint)
        columns.addWidget(right_panel, 6)

        self.canvas_controller = InsetCanvasController(
            self.preview_canvas,
            self.preview_figure.axes[0],
            records=lambda: self.draft,
            commit=self._canvas_committed,
            select_changed=self._canvas_selected,
            on_create_rect=self._canvas_rect_selected,
            allow_delete=False,
        )
        self.canvas_controller.set_mode("edit")

        # Dialog button box
        buttons = QDialogButtonBox()
        self.reset_button = buttons.addButton(tr("plot_insets.btn.reset"), QDialogButtonBox.ButtonRole.ResetRole)
        self.reset_button.setAutoDefault(False)
        self.reset_button.clicked.connect(self._clear_all)
        self.preview_button = buttons.addButton(tr("plot_insets.btn.preview"), QDialogButtonBox.ButtonRole.ActionRole)
        self.preview_button.setAutoDefault(False)
        self.preview_button.setVisible(self._live_preview is not None)
        self.preview_button.clicked.connect(self.preview_live)
        self.apply_button = buttons.addButton(tr("plot_insets.btn.apply"), QDialogButtonBox.ButtonRole.AcceptRole)
        self.cancel_button = buttons.addButton(tr("plot_insets.btn.cancel"), QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)

        for btn in self.findChildren(QPushButton):
            btn.setAutoDefault(False)
        self.apply_button.setAutoDefault(True)
        self.apply_button.setDefault(True)

    def _current_row(self):
        return self.list.currentRow()

    def _refresh_list(self, *, select=None):
        self._loading = True
        try:
            self.list.clear()
            for idx, item in enumerate(self.draft, start=1):
                entry = QListWidgetItem(tr("plot_insets.item", index=idx, id=item["id"]))
                entry.setData(Qt.ItemDataRole.UserRole, item["id"])
                self.list.addItem(entry)
            if select is not None and 0 <= select < len(self.draft):
                self.list.setCurrentRow(select)
            elif self.draft:
                self.list.setCurrentRow(0)
        finally:
            self._loading = False
        self._load_selected_fields()
        self._update_buttons()

    def _update_buttons(self):
        count = len(self.draft)
        row = self._current_row()
        has_sel = 0 <= row < count
        self.add_btn.setEnabled(count < MAX_INSETS)
        self.dup_btn.setEnabled(has_sel and count < MAX_INSETS)
        self.rem_btn.setEnabled(has_sel)
        self.up_btn.setEnabled(has_sel and row > 0)
        self.down_btn.setEnabled(has_sel and row < count - 1)
        for field in self.fields.values():
            field.setEnabled(has_sel)
        for chk in self.checks.values():
            chk.setEnabled(has_sel)
        self.select_btn.setEnabled(has_sel or count < MAX_INSETS)
        self.reset_button.setEnabled(count > 0)
        self.canvas_controller.selected = self.draft[row]["id"] if has_sel else None

    def _load_selected_fields(self):
        self._loading = True
        try:
            row = self._current_row()
            if not 0 <= row < len(self.draft):
                for field in self.fields.values():
                    field.setText("")
                self.checks["highlight_source"].setChecked(True)
                self.checks["connectors"].setChecked(True)
                self.checks["legend_visible"].setChecked(False)
                self.checks["show_ticks"].setChecked(True)
                return
            opt = inset_options(self.draft[row])
            self.fields["xmin"].setText(_format_num(opt["x"][0]))
            self.fields["xmax"].setText(_format_num(opt["x"][1]))
            self.fields["ymin"].setText(_format_num(opt["y"][0]))
            self.fields["ymax"].setText(_format_num(opt["y"][1]))
            self.fields["left"].setText(_format_num(opt["box"][0]))
            self.fields["top"].setText(_format_num(opt["box"][1]))
            self.fields["width"].setText(_format_num(opt["box"][2]))
            self.fields["height"].setText(_format_num(opt["box"][3]))
            self.fields["frame_color"].setText(opt["frame_color"] or "")
            self.fields["source_color"].setText(opt["source_color"] or "")
            self.fields["frame_width"].setText(_format_num(opt["frame_width"]))
            self.fields["source_alpha"].setText(_format_num(opt["source_alpha"]))
            self.checks["highlight_source"].setChecked(opt["highlight_source"])
            self.checks["connectors"].setChecked(opt["connectors"])
            self.checks["legend_visible"].setChecked(opt["legend_visible"])
            self.checks["show_ticks"].setChecked(opt["show_ticks"])
        finally:
            self._loading = False

    def _row_changed(self, row):
        if self._loading:
            return
        self._load_selected_fields()
        self._update_buttons()
        self.preview_canvas.draw_idle()

    def _read_selected_fields(self, ident):
        xmin = _parse_num(self.fields["xmin"].text(), tr("plot_insets.field.xmin"))
        xmax = _parse_num(self.fields["xmax"].text(), tr("plot_insets.field.xmax"))
        ymin = _parse_num(self.fields["ymin"].text(), tr("plot_insets.field.ymin"))
        ymax = _parse_num(self.fields["ymax"].text(), tr("plot_insets.field.ymax"))
        left = _parse_num(self.fields["left"].text(), tr("plot_insets.field.left"))
        top = _parse_num(self.fields["top"].text(), tr("plot_insets.field.top"))
        width = _parse_num(self.fields["width"].text(), tr("plot_insets.field.width"))
        height = _parse_num(self.fields["height"].text(), tr("plot_insets.field.height"))
        fw_txt = self.fields["frame_width"].text().strip()
        fw = DEFAULT_FRAME_WIDTH if not fw_txt else _parse_num(fw_txt, tr("plot_insets.field.frame_width"))
        sa_txt = self.fields["source_alpha"].text().strip()
        sa = DEFAULT_SOURCE_ALPHA if not sa_txt else _parse_num(sa_txt, tr("plot_insets.field.source_alpha"))
        item = {
            "id": ident,
            "x": [xmin, xmax],
            "y": [ymin, ymax],
            "box": [left, top, width, height],
            "highlight_source": self.checks["highlight_source"].isChecked(),
            "connectors": self.checks["connectors"].isChecked(),
            "legend_visible": self.checks["legend_visible"].isChecked(),
            "show_ticks": self.checks["show_ticks"].isChecked(),
            "frame_width": fw,
            "source_alpha": sa,
        }
        fc = self.fields["frame_color"].text().strip()
        if fc:
            item["frame_color"] = fc
        sc = self.fields["source_color"].text().strip()
        if sc:
            item["source_color"] = sc
        return item

    def _commit_fields_to_draft(self, *, strict=False):
        if self._loading:
            return True
        row = self._current_row()
        if not 0 <= row < len(self.draft):
            return True
        try:
            candidate_item = self._read_selected_fields(self.draft[row]["id"])
            candidate = deepcopy(self.draft)
            candidate[row] = candidate_item
            canonical = normalise_plot_insets(candidate, xscale=self.scales["x"], yscale=self.scales["y"])
        except ValueError as error:
            self._show_error(error)
            return False
        self.error_banner.hide()
        self.draft = canonical
        self._refresh_scope_banner()
        self._update_preview_canvas()
        return True

    def _add_inset(self):
        if len(self.draft) >= MAX_INSETS:
            return
        if not self._commit_fields_to_draft():
            return
        xs, ys = suggest_inset_limits(self.axes)
        new_item = {
            "id": new_inset_id([r["id"] for r in self.draft]),
            "x": xs,
            "y": ys,
            "box": suggest_inset_box(self.draft),
        }
        candidate = [*self.draft, new_item]
        try:
            self.draft = normalise_plot_insets(candidate, xscale=self.scales["x"], yscale=self.scales["y"])
        except ValueError as error:
            self._show_error(error)
            return
        self.error_banner.hide()
        self._refresh_list(select=len(self.draft) - 1)
        self._refresh_scope_banner()
        self._update_preview_canvas()

    def _duplicate_inset(self):
        row = self._current_row()
        if not 0 <= row < len(self.draft) or len(self.draft) >= MAX_INSETS:
            return
        if not self._commit_fields_to_draft():
            return
        src = deepcopy(self.draft[row])
        src["id"] = new_inset_id([r["id"] for r in self.draft])
        src["box"] = suggest_inset_box(self.draft)
        self.draft = [*self.draft, src]
        self._refresh_list(select=len(self.draft) - 1)
        self._update_preview_canvas()

    def _remove_inset(self):
        row = self._current_row()
        if not 0 <= row < len(self.draft):
            return
        self.draft.pop(row)
        self.error_banner.hide()
        self._refresh_list(select=min(row, len(self.draft) - 1))
        self._refresh_scope_banner()
        self._update_preview_canvas()

    def _move_inset(self, step):
        row = self._current_row()
        target = row + step
        if not (0 <= row < len(self.draft) and 0 <= target < len(self.draft)):
            return
        if not self._commit_fields_to_draft():
            return
        self.draft[row], self.draft[target] = self.draft[target], self.draft[row]
        self._refresh_list(select=target)
        self._update_preview_canvas()

    def _clear_all(self):
        self.draft = []
        self.error_banner.hide()
        self._refresh_list(select=-1)
        self._refresh_scope_banner()
        self._update_preview_canvas()

    def _toggle_select_mode(self, checked):
        self.canvas_controller.set_mode("create_only" if checked else "edit")

    def _canvas_selected(self, ident):
        if ident is None:
            return
        idx = next((i for i, item in enumerate(self.draft) if item["id"] == ident), -1)
        if idx >= 0 and idx != self._current_row():
            self.list.setCurrentRow(idx)

    def _canvas_committed(self, records):
        try:
            canonical = normalise_plot_insets(records, xscale=self.scales["x"], yscale=self.scales["y"])
        except ValueError as error:
            self._show_error(error)
            return
        self.error_banner.hide()
        self.draft = canonical
        row = self._current_row()
        self._refresh_list(select=min(row, len(self.draft) - 1) if self.draft else -1)
        self._refresh_scope_banner()
        self._update_preview_canvas()

    def _canvas_rect_selected(self, x_pair, y_pair):
        row = self._current_row()
        candidate = deepcopy(self.draft)
        if 0 <= row < len(candidate):
            candidate[row]["x"] = [round(x_pair[0], 6), round(x_pair[1], 6)]
            candidate[row]["y"] = [round(y_pair[0], 6), round(y_pair[1], 6)]
            target_row = row
        elif len(candidate) < MAX_INSETS:
            ident = new_inset_id([r["id"] for r in candidate])
            candidate.append({
                "id": ident,
                "x": [round(x_pair[0], 6), round(x_pair[1], 6)],
                "y": [round(y_pair[0], 6), round(y_pair[1], 6)],
                "box": suggest_inset_box(candidate),
            })
            target_row = len(candidate) - 1
        else:
            self._show_error(tr("plot_insets.canvas.max_reached"))
            return
        try:
            self.draft = normalise_plot_insets(candidate, xscale=self.scales["x"], yscale=self.scales["y"])
        except ValueError as error:
            self._show_error(error)
            return
        self.error_banner.hide()
        if self.select_btn.isChecked():
            self.select_btn.setChecked(False)
        self._refresh_list(select=target_row)
        self._refresh_scope_banner()
        self._update_preview_canvas()

    def _refresh_scope_banner(self):
        reason = insets_problem(self.axes, self.draft or None, scales=self.scales)
        if reason:
            self.scope_banner.setText(translate_insets_error(reason))
            self.scope_banner.show()
        else:
            self.scope_banner.hide()

    def _update_preview_canvas(self):
        apply_plot_insets(self.preview_figure, self.draft)
        self.preview_canvas.draw_idle()

    def _show_error(self, error):
        self.error_banner.setText(translate_insets_error(error))
        self.error_banner.show()
        if isinstance(error, PlotInsetError):
            key = {
                "x.min": "xmin", "x.max": "xmax",
                "y.min": "ymin", "y.max": "ymax",
                "box.left": "left", "box.top": "top",
                "box.width": "width", "box.height": "height",
                "frame_color": "frame_color", "frame_width": "frame_width",
                "source_color": "source_color", "source_alpha": "source_alpha",
            }.get(error.name)
            if key and key in self.fields:
                self.fields[key].setFocus()
                self.fields[key].selectAll()

    def preview_live(self):
        if self._busy_check is not None and self._busy_check():
            return False
        if not self._commit_fields_to_draft():
            return False
        if self._live_preview is None:
            return True
        try:
            self._live_preview(deepcopy(self.draft))
        except ValueError as error:
            self._show_error(error)
            return False
        self._previewed = True
        self.error_banner.hide()
        return True

    def _restore_live(self):
        if self._previewed and self._live_preview is not None:
            try:
                self._live_preview(None)
            except Exception:
                pass
            self._previewed = False

    def accept(self):
        if self._busy_check is not None and self._busy_check():
            return
        if not self._commit_fields_to_draft():
            return
        try:
            canonical = normalise_plot_insets(self.draft, xscale=self.scales["x"], yscale=self.scales["y"])
        except ValueError as error:
            self._show_error(error)
            return
        if self._live_preview is not None:
            try:
                self._live_preview(deepcopy(canonical))
            except ValueError as error:
                self._show_error(error)
                return
            self._previewed = True
        self.canvas_controller.close()
        self.result = canonical
        super().accept()

    def reject(self):
        self.canvas_controller.close()
        self._restore_live()
        super().reject()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape and self.select_btn.isChecked():
            self.select_btn.setChecked(False)
            event.accept()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event):
        self.canvas_controller.close()
        self._restore_live()
        super().closeEvent(event)
