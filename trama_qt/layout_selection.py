"""Pointer and keyboard selection for the editable layout page."""

from matplotlib.backend_bases import MouseButton
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QApplication

from analisi.layout_arrangement import PanelArrangement
from analisi.layout_panels import (SNAP_TOLERANCE_PX, bounded_translation, enclosing_rectangle, resize_factor,
                                   resized_panels, snap_translation)

from . import theme


class _CanvasFocusFilter(QObject):
    """Cancel an active pointer drag if the canvas loses focus."""

    def __init__(self, controller):
        super().__init__(controller.canvas)
        self.controller = controller

    def eventFilter(self, _watched, event):
        if event.type() == QEvent.Type.FocusOut:
            self.controller.cancel_drag()
        return False


class LayoutSelection:
    """A temporary selection. Translations are committed once, after releasing the pointer."""

    def __init__(self, canvas, layout, axes, enabled, changed, moved, resized,
                 *, snap_options=None, guide_changed=None, panels=None, panel_at=None, outline_changed=None,
                 arrangement=None):
        self.canvas, self.layout, self.axes = canvas, layout, axes
        self.arrangement = layout.arrangement if layout is not None else (arrangement or PanelArrangement())
        self.enabled, self.changed, self.moved, self.resized = enabled, changed, moved, resized
        self.snap_options = snap_options or (lambda: (False, False))
        self.guide_changed = guide_changed or (lambda _guides: None)
        self.panels = canvas.figure.trama_layout_panels if panels is None else panels
        self.panel_at = panel_at if panel_at is not None else lambda event: self.axes.get(event.inaxes)
        self.outline_changed = outline_changed
        self.page = tuple(canvas.figure.get_size_inches())
        self.selected = set()
        self.indicators = []
        self.pending = None
        self.resize_corners = None
        self.dragged = False
        self._drag_bg = None
        self._capturing_bg = False
        self._focus_filter = _CanvasFocusFilter(self)
        canvas.installEventFilter(self._focus_filter)
        canvas.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        for signal, handler in (("button_press_event", self.press), ("motion_notify_event", self.motion),
                                ("button_release_event", self.release), ("key_press_event", self.key),
                                ("draw_event", self._on_draw)):
            canvas.mpl_connect(signal, handler)

    @property
    def objects(self):
        return self.arrangement.objects(self.selected)

    @property
    def locked(self):
        return bool(self.selected.intersection(self.arrangement.locked))

    def select(self, panels):
        self.pending = None
        self.resize_corners = None
        self.dragged = False
        self._drag_bg = None
        self.guide_changed((None, None))
        objects = self.arrangement.objects(panels)
        self.selected = {index for obj in objects for index in obj}
        self.indicate()
        self.changed()

    def _boundary(self, members):
        return enclosing_rectangle(self.panels, members)

    @staticmethod
    def _corners(rect):
        left, top, right, bottom = rect
        return ((left, top), (right, top), (right, bottom), (left, bottom))

    def _resize_hit(self, x, y):
        width, height = self.page
        bbox = self.canvas.figure.bbox
        radius = 6 * self.canvas.device_pixel_ratio
        for members in self.objects:
            corners = self._corners(self._boundary(members))
            for index, (left, top) in enumerate(corners):
                px, py = left * bbox.width / width, (1 - top / height) * bbox.height
                if abs(x - px) <= radius and abs(y - py) <= radius:
                    return members, corners[(index + 2) % 4], (left, top)
        return None

    def _outlined_rectangles(self, shift, scaled):
        dx, dy = shift
        for members in self.objects:
            left, top, right, bottom = self._boundary(members)
            if scaled is not None and members == scaled[0]:
                (anchor_x, anchor_y), factor = scaled[1:]
                left, right = (anchor_x + (value - anchor_x) * factor for value in (left, right))
                top, bottom = (anchor_y + (value - anchor_y) * factor for value in (top, bottom))
            yield (left + dx, top + dy, right + dx, bottom + dy), bool(
                set(members).intersection(self.arrangement.locked))

    def _build_indicators(self, shift=(0., 0.), *, scaled=None, animated=False):
        for artist in self.indicators:
            artist.remove()
        self.indicators.clear()
        width, height = self.page
        for (left, top, right, bottom), locked in self._outlined_rectangles(shift, scaled):
            outline = Rectangle((left / width, 1 - bottom / height),
                                (right - left) / width, (bottom - top) / height,
                                transform=self.canvas.figure.transFigure, fill=False, clip_on=False,
                                edgecolor=theme.T["accent"], linewidth=1.5, linestyle="--" if locked else "-",
                                zorder=10000, animated=animated)
            self.canvas.figure.add_artist(outline)
            self.indicators.append(outline)
            if not self.locked:
                corners = self._corners((left, top, right, bottom))
                xs, ys = zip(*((x / width, 1 - y / height) for x, y in corners), strict=True)
                handles = Line2D(xs, ys, transform=self.canvas.figure.transFigure, linestyle="none", marker="s",
                                 markersize=4, markerfacecolor=theme.T["panel"], markeredgecolor=theme.T["accent"],
                                 clip_on=False, zorder=10001, animated=animated)
                self.canvas.figure.add_artist(handles)
                self.indicators.append(handles)

    def indicate(self, shift=(0., 0.), *, scaled=None):
        self._drag_bg = None
        if self.outline_changed is not None:
            self.outline_changed(tuple(self._outlined_rectangles(shift, scaled)), not self.locked)
            return
        self._build_indicators(shift, scaled=scaled, animated=False)
        self.canvas.draw_idle()

    def _figure_key(self):
        bbox = self.canvas.figure.bbox
        return (tuple(round(float(v), 4) for v in self.canvas.figure.get_size_inches()),
                float(self.canvas.figure.dpi),
                float(getattr(self.canvas, "device_pixel_ratio", 1.0) or 1.0),
                round(float(bbox.width), 2), round(float(bbox.height), 2),
                tuple(sorted(self.selected)))

    def _can_blit(self):
        return all(hasattr(self.canvas, name) for name in ("copy_from_bbox", "restore_region", "blit"))

    def _preview(self, shift=(0., 0.), *, scaled=None):
        if self.outline_changed is not None:
            self.indicate(shift, scaled=scaled)
            return
        if not self._can_blit():
            self._build_indicators(shift, scaled=scaled, animated=False)
            self.canvas.draw_idle()
            return
        key = self._figure_key()
        if self._drag_bg is None or self._drag_bg[0] != key:
            for artist in self.indicators:
                artist.remove()
            self.indicators.clear()
            self._capturing_bg = True
            try:
                self.canvas.draw()
            finally:
                self._capturing_bg = False
            self._drag_bg = (key, self.canvas.copy_from_bbox(self.canvas.figure.bbox))
        self._build_indicators(shift, scaled=scaled, animated=True)
        self.canvas.restore_region(self._drag_bg[1])
        for artist in self.indicators:
            self.canvas.figure.draw_artist(artist)
        self.canvas.blit(self.canvas.figure.bbox)

    def _on_draw(self, event):
        if not self._capturing_bg and self._drag_bg is not None and not event.canvas.is_saving():
            for artist in self.indicators:
                self.canvas.figure.draw_artist(artist)

    def cancel_drag(self):
        if self.pending is None:
            return False
        self.pending = None
        self.resize_corners = None
        self.dragged = False
        self._drag_bg = None
        self.guide_changed((None, None))
        self.indicate()
        return True

    def press(self, event):
        if event.button != MouseButton.LEFT or event.dblclick or not self.enabled():
            return
        index = self.panel_at(event)
        self.pending = None
        self.resize_corners = None
        self.dragged = False
        self._drag_bg = None
        self.guide_changed((None, None))
        self.canvas.setFocus()
        hit = self._resize_hit(event.x, event.y) if not self.locked else None
        if hit is not None:
            members, anchor, corner = hit
            self.resize_corners = anchor, corner
            self.pending = event.x, event.y, members
            return
        if index is None:
            self.select(())
            return
        members, = self.arrangement.objects((index,))
        if event.modifiers.intersection({"ctrl", "shift"}):
            self.select(self.selected.symmetric_difference(members))
            return
        if index not in self.selected:
            self.select(members)
        self.pending = event.x, event.y, members

    def _delta(self, x, y):
        start_x, start_y, _ = self.pending
        dx, dy = x - start_x, y - start_y
        bbox = self.canvas.figure.bbox
        return dx * self.page[0] / bbox.width, -dy * self.page[1] / bbox.height

    def _scaled(self, x, y):
        anchor, corner = self.resize_corners
        dx, dy = self._delta(x, y)
        factor = resize_factor(anchor, corner, (corner[0] + dx, corner[1] + dy), self.page)
        return self.pending[2], anchor, factor

    def shift(self, dx, dy):
        return bounded_translation(enclosing_rectangle(self.panels, self.selected), (dx, dy), self.page)

    def _snap_tolerance(self):
        width, height = self.page
        bbox = self.canvas.figure.bbox
        ratio = float(getattr(self.canvas, "device_pixel_ratio", 1.0) or 1.0)
        if bbox.width > 0 and bbox.height > 0:
            return (SNAP_TOLERANCE_PX * ratio * width / bbox.width,
                    SNAP_TOLERANCE_PX * ratio * height / bbox.height)
        canvas_w, canvas_h = self.canvas.width(), self.canvas.height()
        if canvas_w > 0 and canvas_h > 0:
            return SNAP_TOLERANCE_PX * width / canvas_w, SNAP_TOLERANCE_PX * height / canvas_h
        return 0., 0.

    def _snapped_shift(self, dx, dy):
        snap_grid, snap_objects = self.snap_options()
        if not (snap_grid or snap_objects):
            return self.shift(dx, dy), (None, None)
        return snap_translation(
            self.panels,
            self.selected,
            (dx, dy),
            self.page,
            tolerance=self._snap_tolerance(),
            snap_grid=snap_grid,
            snap_objects=snap_objects,
        )

    def motion(self, event):
        if self.pending is None:
            return
        if self.locked or not self.enabled():
            self.cancel_drag()
            return
        if event.x is None or event.y is None:
            return
        x, y, _ = self.pending
        threshold = QApplication.startDragDistance() * self.canvas.device_pixel_ratio
        if not self.dragged and abs(event.x - x) + abs(event.y - y) < threshold:
            return
        self.dragged = True
        if self.resize_corners is not None:
            self.guide_changed((None, None))
            self._preview(scaled=self._scaled(event.x, event.y))
        else:
            shift, guides = self._snapped_shift(*self._delta(event.x, event.y))
            self.guide_changed(guides)
            self._preview(shift)

    def release(self, event):
        if self.pending is None or event.button != MouseButton.LEFT:
            return
        shift, targets = None, None
        if self.dragged and self.enabled() and not self.locked and event.x is not None and event.y is not None:
            if self.resize_corners is not None:
                members, anchor, factor = self._scaled(event.x, event.y)
                targets = resized_panels(self.panels, members, anchor, factor)
            else:
                shift, _ = self._snapped_shift(*self._delta(event.x, event.y))
        _, _, members = self.pending
        was_dragged = self.dragged
        self.pending = None
        self.resize_corners = None
        self.dragged = False
        self._drag_bg = None
        self.guide_changed((None, None))
        if targets is not None:
            self.resized(targets)
        elif shift is not None and any(shift):
            self.moved(shift)
        elif not was_dragged and self.enabled():
            self.select(members)
        else:
            self.indicate()

    def key(self, event):
        if not self.enabled():
            return
        if event.key == "escape":
            if not self.cancel_drag():
                self.select(())
            return
        values = {"left": (-1, 0), "right": (1, 0), "up": (0, -1), "down": (0, 1)}
        if self.selected and not self.locked and event.key in values:
            dx, dy = values[event.key]
            # One typographic point, independent of the current zoom or device pixel ratio.
            shift = self.shift(dx / 72, dy / 72)
            if any(shift):
                self.moved(shift)
