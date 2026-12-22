"""Faithful samples and the isolated overlap preview for the series drawing-order dialog.

The preview is built from data already drawn on the live figure and never recalculates or mutates it.
"""
from copy import deepcopy
from dataclasses import dataclass, field
import math
import warnings

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.colors import to_rgba
from matplotlib.figure import Figure
from matplotlib.legend import Legend
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Rectangle
from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QSizePolicy, QWidget

from analisi.category_graphs import (
    BAR_DIRECTION, BARS, GROUPED_BAR_SPACING, GROUPED_SERIES_ORDER, INTERLEAVED, PERCENT_STACKED,
    SERIES_BOUNDARY_SPACING, SERIES_PLACEMENT, STACKED, STACKED_PLACEMENTS, SUPERIMPOSED, HORIZONTAL_BARS,
)
from analisi.graph_legend import collect_legend_entries
from analisi.point_style import GID_PREFIX, POINTS
from analisi.series_layers import X_ERROR_ARTISTS
from analisi.presentation import graph_series

from . import theme
from .legend_preview import (
    _handle_boxes, describe_handle, figure_background, neutral_sample, render_handle_sample,
    render_handle_samples,
)

PREVIEW_W = 360.0
PREVIEW_H = 240.0
PREVIEW_DPI = 110.0
SAMPLE_DPI = 144.0
MAX_PREVIEW_POINTS = 6000
MAX_SERIES_POINTS = 500
MAX_PREVIEW_BARS = 900

# Note keys (translated by the dialog from trama_qt.strings).
NOTE_BROKEN_AXES = "qt.series_order_preview_limit_breaks"
NOTE_ERROR_BARS = "qt.series_order_preview_limit_errors"
NOTE_POINTS = "qt.series_order_preview_limit_points"
NOTE_SCALE = "qt.series_order_preview_limit_scale"
NOTE_SAMPLED = "qt.series_order_preview_limit_sampled"
NOTE_GENERIC = "qt.series_order_preview_limit_generic"
NOTE_MISSING = "qt.series_order_preview_limit_missing"
NOTE_GROUPED_CUSTOM = "qt.series_order_preview_limit_grouped_custom"
NOTE_GROUPED_STYLE = "qt.series_order_preview_limit_grouped_style"
NOTE_GROUPED_OVERLAY = "qt.series_order_preview_limit_grouped_overlay"
NOTE_GROUPED_EMPTY = "qt.series_order_preview_limit_grouped_empty"
NOTE_GROUPED_SINGLE = "qt.series_order_preview_limit_grouped_single"


def _rgba(value, fallback=(0.1, 0.1, 0.1, 1.0)):
    try:
        rgba = to_rgba(value)
    except (TypeError, ValueError, OverflowError):
        rgba = fallback
    if len(rgba) != 4 or not all(math.isfinite(float(part)) for part in rgba):
        rgba = fallback
    return tuple(float(part) for part in rgba)


def _figure_paper(figure):
    return tuple(figure_background(figure).getRgbF())


def _axis_ink(axes):
    """Use the live labels/spines colour so the preview keeps its readable figure colours."""
    for artist in (axes.xaxis.label, axes.yaxis.label, axes.title):
        try:
            if artist.get_text().strip():
                return _rgba(artist.get_color(), (0.1, 0.1, 0.1, 1.0))
        except (AttributeError, TypeError, ValueError):
            pass
    for label in list(axes.get_xticklabels()) + list(axes.get_yticklabels()):
        try:
            if label.get_text().strip():
                return _rgba(label.get_color(), (0.1, 0.1, 0.1, 1.0))
        except (AttributeError, TypeError, ValueError):
            pass
    for spine in axes.spines.values():
        try:
            return _rgba(spine.get_edgecolor(), (0.1, 0.1, 0.1, 1.0))
        except (AttributeError, TypeError, ValueError):
            pass
    return tuple(theme.color("text").getRgbF())


def _line_style(artist):
    return {
        "color": artist.get_color(), "linestyle": artist.get_linestyle(), "linewidth": float(artist.get_linewidth()),
        "marker": artist.get_marker(), "markersize": float(artist.get_markersize()),
        "markerfacecolor": artist.get_markerfacecolor(), "markeredgecolor": artist.get_markeredgecolor(),
        "markeredgewidth": float(artist.get_markeredgewidth()), "alpha": artist.get_alpha(),
        "visible": bool(artist.get_visible()), "drawstyle": artist.get_drawstyle(),
    }


def _patch_style(patch):
    return {
        "facecolor": _rgba(patch.get_facecolor(), (0.5, 0.5, 0.5, 1.0)), "edgecolor": _rgba(patch.get_edgecolor()),
        "linewidth": float(patch.get_linewidth()), "hatch": patch.get_hatch(), "alpha": patch.get_alpha(),
        "visible": bool(patch.get_visible()),
    }


def _fallback_proxy(artist):
    if isinstance(artist, Patch):
        return Rectangle((0, 0), 1, 1, facecolor=artist.get_facecolor(), edgecolor=artist.get_edgecolor(),
                         linewidth=artist.get_linewidth(), hatch=artist.get_hatch(), alpha=artist.get_alpha(),
                         label=artist.get_label())
    if isinstance(artist, Line2D):
        return Line2D([], [], color=artist.get_color(), linestyle=artist.get_linestyle(),
                      linewidth=artist.get_linewidth(), marker=artist.get_marker(),
                      markersize=artist.get_markersize(), markerfacecolor=artist.get_markerfacecolor(),
                      markeredgecolor=artist.get_markeredgecolor(), markeredgewidth=artist.get_markeredgewidth(),
                      alpha=artist.get_alpha(), label=artist.get_label())
    patches = getattr(artist, "patches", None)
    if patches:
        return _fallback_proxy(patches[0])
    return None


@dataclass
class CapturedSeries:
    key: str
    name: str
    kind: str = "missing"           # line | bars | grouped_bars | missing | other
    line: dict | None = None
    rects: list = field(default_factory=list)
    rows: dict = field(default_factory=dict)      # grouped: row index -> patch record
    fallback_proxy: object | None = None
    color: object | None = None
    errorbars: bool = False
    overlays: bool = False


@dataclass
class AxisPreview:
    index: int
    axes: object | None
    caption_key: str
    mode: str
    xlim: tuple
    ylim: tuple
    xscale: str = "linear"
    yscale: str = "linear"
    paper: tuple = (1.0, 1.0, 1.0, 1.0)
    ink: tuple = (0.1, 0.1, 0.1, 1.0)
    series: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    exact: bool = True
    sampled: bool = False
    overlap_points: list = field(default_factory=list)
    # grouped geometry
    layout: str = ""
    by_row: bool = False
    row_labels: list = field(default_factory=list)
    tick_positions: list = field(default_factory=list)
    percent: bool = False
    horizontal: bool = False
    def series_by_key(self):
        return {item.key: item for item in self.series}


@dataclass
class PreviewModel:
    figure: object | None
    grouped: bool
    groups: list
    notes: list = field(default_factory=list)
    options: dict = field(default_factory=dict)
    style: dict = field(default_factory=dict)

    def series_for(self, key):
        for group in self.groups:
            for item in group.series:
                if item.key == key:
                    return item
        return None


def _item_key(item):
    return getattr(item, "key", getattr(item, "name", str(item)))


def _item_name(item):
    return getattr(item, "name", getattr(item, "label", _item_key(item)))


def _series_lookup(figure):
    mapping = {}
    for axes in getattr(figure, "axes", ()):
        try:
            for series in graph_series(axes):
                mapping.setdefault(series.key, series)
        except Exception:  # noqa: BLE001 - previews must not break unusual figures.
            continue
    return mapping


def _caption_key(groups, index, primary):
    if len(groups) <= 1:
        return ""
    axes = groups[index][0]
    return "left" if axes is primary else "right"


def _downsample(x, y):
    if len(x) <= MAX_SERIES_POINTS:
        return np.asarray(x, dtype=float), np.asarray(y, dtype=float), False
    picks = np.unique(np.linspace(0, len(x) - 1, MAX_SERIES_POINTS).round().astype(int))
    return np.asarray(x, dtype=float)[picks], np.asarray(y, dtype=float)[picks], True


def _capture_xy_group(index, axes, items, series_lookup, figure, style):
    notes = []
    captured = []
    errorbars = False
    overlay_prefix = GID_PREFIX
    overlay_ids = {str(line.get_gid() or "") for line in axes.lines}
    overlays = bool((style or {}).get(POINTS)) or any(gid.startswith(overlay_prefix) for gid in overlay_ids)
    sampled = False
    total_points = 0
    for item in items:
        key, name = _item_key(item), _item_name(item)
        series = series_lookup.get(key) or (item if hasattr(item, "artist") else None)
        artist = getattr(series, "artist", None)
        if artist is None:
            captured.append(CapturedSeries(key=key, name=name, kind="missing"))
            continue
        if isinstance(artist, Line2D):
            try:
                raw_x = np.asarray(artist.get_xdata(), dtype=float)
                raw_y = np.asarray(artist.get_ydata(), dtype=float)
            except (TypeError, ValueError, OverflowError):
                notes.append(NOTE_GENERIC)
                captured.append(CapturedSeries(key=key, name=name, kind="other",
                                               fallback_proxy=_fallback_proxy(artist)))
                continue
            x, y, cut = _downsample(raw_x, raw_y)
            sampled = sampled or cut
            total_points += len(x)
            has_errors = bool(getattr(artist, X_ERROR_ARTISTS, ()))
            errorbars = errorbars or has_errors
            has_overlay = any(gid.startswith(f"{overlay_prefix}{key}:") for gid in overlay_ids)
            overlays = overlays or has_overlay
            captured.append(CapturedSeries(
                key=key, name=name, kind="line", line={"x": x, "y": y, "style": _line_style(artist)},
                fallback_proxy=_fallback_proxy(artist), color=artist.get_color(), errorbars=has_errors,
                overlays=has_overlay,
            ))
        elif hasattr(artist, "patches"):
            rects = []
            has_errors = bool(getattr(artist, X_ERROR_ARTISTS, ()))
            errorbars = errorbars or has_errors
            for patch in list(artist.patches)[:MAX_PREVIEW_BARS]:
                rects.append({
                    "x": float(patch.get_x()), "y": float(patch.get_y()), "width": float(patch.get_width()),
                    "height": float(patch.get_height()), "style": _patch_style(patch),
                })
            if len(artist.patches) > MAX_PREVIEW_BARS:
                notes.append(NOTE_GENERIC)
            has_overlay = any(gid.startswith(f"{overlay_prefix}{key}:") for gid in overlay_ids)
            overlays = overlays or has_overlay
            captured.append(CapturedSeries(
                key=key, name=name, kind="bars", rects=rects, fallback_proxy=_fallback_proxy(artist),
                color=(rects[0]["style"]["facecolor"] if rects else None), errorbars=has_errors,
                overlays=has_overlay,
            ))
        else:
            notes.append(NOTE_GENERIC)
            captured.append(CapturedSeries(key=key, name=name, kind="other",
                                           fallback_proxy=_fallback_proxy(artist)))
    if sampled:
        notes.append(NOTE_SAMPLED)
    if errorbars:
        notes.append(NOTE_ERROR_BARS)
    if overlays:
        notes.append(NOTE_POINTS)
    scale_notes = []
    xscale, yscale = axes.get_xscale(), axes.get_yscale()
    for scale in (xscale, yscale):
        if scale not in {"linear", "log"}:
            scale_notes.append(NOTE_SCALE)
            break
    notes.extend(dict.fromkeys(scale_notes))
    from analisi.axis_breaks import segment_axes
    if segment_axes(figure):
        notes.append(NOTE_BROKEN_AXES)
    if any(item.kind == "missing" for item in captured):
        notes.append(NOTE_MISSING)
    previous_order = (style or {}).get("xy_series_order", ())
    visible_keys = {_item_key(item) for item in items}
    if any(key not in visible_keys for key in previous_order):
        notes.append(NOTE_MISSING)
    overlap = []
    lines = [item for item in captured if item.kind == "line" and not item.errorbars and not item.overlays]
    if len(lines) == len(captured) and len(lines) > 1 and not sampled and total_points <= MAX_PREVIEW_POINTS:
        try:
            sets = [set(zip(np.round(item.line["x"], 6), np.round(item.line["y"], 6))) for item in lines]
            common = set.intersection(*sets) if sets else set()
            overlap = sorted(common)[:4]
        except (TypeError, ValueError):
            overlap = []
    return AxisPreview(
        index=index, axes=axes, caption_key=_caption_key([(axes, items)], 0, axes), mode="xy",
        xlim=tuple(float(v) for v in axes.get_xlim()), ylim=tuple(float(v) for v in axes.get_ylim()),
        xscale=xscale if xscale in {"linear", "log"} else "linear",
        yscale=yscale if yscale in {"linear", "log"} else "linear",
        paper=_figure_paper(figure), ink=_axis_ink(axes), series=captured,
        notes=list(dict.fromkeys(notes)), exact=not any(note in notes for note in (
            NOTE_GENERIC, NOTE_MISSING, NOTE_BROKEN_AXES, NOTE_ERROR_BARS, NOTE_POINTS, NOTE_SCALE)),
        sampled=sampled, overlap_points=overlap,
    )


def _nearest_row(value, positions):
    if not positions:
        return 0
    return int(np.argmin([abs(value - float(position)) for position in positions]))


def _grouped_capture(index, axes, items, figure, options, style):
    options = options or {}
    metadata = getattr(axes, "_tramastat_grouped", None) or getattr(axes, "_tramastat_grouped_context", None) or {}
    handles = metadata.get("handles") or {}
    layout = metadata.get("layout") or ""
    worksheet = metadata.get("worksheet_order") or []
    global_style = metadata.get("global_style") or ""
    series_styles = metadata.get("series_styles") or {}
    tick_positions = [float(value) for value in axes.get_xticks()]
    tick_labels = [label.get_text() for label in axes.get_xticklabels()]
    if not tick_labels or not any(label.strip() for label in tick_labels):
        tick_labels = [str(value) for value in worksheet] or [name for name in (_item_name(item) for item in items)]
        tick_positions = [float(value) for value in range(len(tick_labels))]
    row_count = len(tick_labels)
    by_row = layout in STACKED_PLACEMENTS or row_count > 1
    horizontal = bool(options.get(BAR_DIRECTION) == HORIZONTAL_BARS or getattr(axes, "_tramastat_horizontal_bars", False))
    custom = (bool(options.get(SERIES_PLACEMENT)) or bool(options.get(GROUPED_BAR_SPACING))
              or bool(options.get(SERIES_BOUNDARY_SPACING)) or horizontal
              or layout not in {INTERLEAVED, STACKED, PERCENT_STACKED, SUPERIMPOSED})
    notes = []
    exact = True
    if custom:
        notes.append(NOTE_GROUPED_CUSTOM)
        exact = False
    if by_row is False:
        notes.append(NOTE_GROUPED_SINGLE)
        exact = False
    if global_style and global_style != BARS:
        notes.append(NOTE_GROUPED_STYLE)
        exact = False
    captured = []
    any_patches = False
    overlay = False
    for item in items:
        key, name = _item_key(item), _item_name(item)
        handle = handles.get(name) or handles.get(key)
        patches = list(getattr(handle, "patches", ()) or ())
        meta = getattr(handle, "_tramastat_grouped_series", None) or {}
        overlay = overlay or bool(meta.get("errorbar") is not None or meta.get("points") is not None)
        rows = {}
        rects = []
        if patches:
            any_patches = True
            for patch in patches:
                style_record = _patch_style(patch)
                center = float(patch.get_x()) + float(patch.get_width()) / 2.0
                row = _nearest_row(center, tick_positions) if by_row else 0
                record = {
                    "row": row, "x": float(patch.get_x()), "x_center": center,
                    "y": float(patch.get_y()), "width": float(patch.get_width()),
                    "height": float(patch.get_height()), "style": style_record,
                }
                rows[row] = record
                rects.append(record)
        elif handle is not None:
            notes.append(NOTE_GROUPED_STYLE)
            exact = False
        else:
            notes.append(NOTE_MISSING)
            exact = False
        fallback = _fallback_proxy(handle) if handle is not None else None
        color = None
        if patches:
            color = rows[next(iter(rows))]["style"]["facecolor"] if rows else None
        elif fallback is not None:
            color = getattr(fallback, "get_facecolor", lambda: None)() or getattr(fallback, "get_color", lambda: None)()
        series_style = series_styles.get(name, global_style)
        if series_style and series_style != BARS:
            notes.append(NOTE_GROUPED_STYLE)
            exact = False
        captured.append(CapturedSeries(
            key=key, name=name, kind="grouped_bars" if patches else ("other" if handle is not None else "missing"),
            rects=rects, rows=rows, fallback_proxy=fallback, color=color, overlays=bool(meta.get("points")),
        ))
    if overlay:
        notes.append(NOTE_GROUPED_OVERLAY)
        exact = False
    if not any_patches:
        notes.append(NOTE_GROUPED_EMPTY)
        exact = False
    if any(item.kind == "missing" for item in captured):
        notes.append(NOTE_MISSING)
    visible_names = {_item_name(item) for item in items} | {_item_key(item) for item in items}
    previous_names = options.get(GROUPED_SERIES_ORDER, ()) or ()
    if isinstance(previous_names, (list, tuple)) and any(name not in visible_names for name in previous_names):
        notes.append(NOTE_MISSING)
    notes = list(dict.fromkeys(notes))
    from analisi.axis_breaks import segment_axes
    if segment_axes(figure):
        notes.append(NOTE_BROKEN_AXES)
        exact = False
    return AxisPreview(
        index=index, axes=axes, caption_key=_caption_key([(axes, items)], 0, axes), mode="grouped",
        xlim=tuple(float(v) for v in axes.get_xlim()), ylim=tuple(float(v) for v in axes.get_ylim()),
        paper=_figure_paper(figure), ink=_axis_ink(axes), series=captured, notes=notes, exact=exact,
        layout=layout, by_row=by_row, row_labels=tick_labels, tick_positions=tick_positions,
        percent=layout == PERCENT_STACKED, horizontal=horizontal,
    )


def capture_preview_model(figure, groups, *, grouped=False, primary=None, options=None, style=None):
    groups = [(axes, list(items)) for axes, items in groups]
    if figure is None and groups:
        figure = getattr(groups[0][0], "figure", None)
    if figure is None or not groups:
        return PreviewModel(figure=figure, grouped=grouped, groups=[], options=deepcopy(options or {}),
                            style=deepcopy(style or {}))
    lookup = {} if grouped else _series_lookup(figure)
    axes_models = []
    for index, (axes, items) in enumerate(groups):
        if grouped:
            model = _grouped_capture(index, axes, items, figure, options, style)
        else:
            model = _capture_xy_group(index, axes, items, lookup, figure, style)
        model.caption_key = _caption_key(groups, index, primary)
        axes_models.append(model)
    notes = []
    for model in axes_models:
        for note in model.notes:
            if note not in notes:
                notes.append(note)
    return PreviewModel(figure=figure, grouped=grouped, groups=axes_models, notes=notes,
                        options=deepcopy(options or {}), style=deepcopy(style or {}))


def _image_from_figure(figure):
    figure.canvas.draw()
    renderer = figure.canvas.get_renderer()
    width, height = renderer.width, renderer.height
    data = bytes(figure.canvas.buffer_rgba())
    return QImage(data, width, height, width * 4, QImage.Format.Format_RGBA8888).copy()


def _new_figure(dpr):
    dpi = PREVIEW_DPI * dpr
    figure = Figure(figsize=(PREVIEW_W / PREVIEW_DPI, PREVIEW_H / PREVIEW_DPI), dpi=dpi)
    FigureCanvasAgg(figure)
    return figure


def _style_axes(axes, model):
    paper = model.paper
    ink = model.ink
    axes.set_facecolor(paper)
    for name, spine in axes.spines.items():
        spine.set_color((*ink[:3], 0.35 if name in {"top", "right"} else 0.55))
        spine.set_linewidth(0.8)
    axes.tick_params(colors=ink, labelsize=7, length=2, width=0.6, pad=1.5)


def _draw_line(axes, item, zorder):
    style = item.line["style"]
    if not style.get("visible", True):
        return
    x, y = item.line["x"], item.line["y"]
    if not len(x):
        return
    linestyle = style.get("linestyle")
    marker = style.get("marker")
    kwargs = dict(
        color=style.get("color"), linewidth=style.get("linewidth", 1.5), alpha=style.get("alpha"),
        marker=marker, markersize=style.get("markersize", 6.0), markerfacecolor=style.get("markerfacecolor"),
        markeredgecolor=style.get("markeredgecolor"), markeredgewidth=style.get("markeredgewidth", 1.0),
        zorder=zorder, clip_on=True,
    )
    if not marker or str(marker) in {"None", "none", ""}:
        kwargs["marker"] = "None"
    if linestyle is None or str(linestyle) in {"None", "none", ""}:
        kwargs["linestyle"] = "None"
    else:
        kwargs["linestyle"] = linestyle
    axes.plot(x, y, **kwargs)


def _draw_rect(axes, x, y, width, height, style, zorder):
    if not style.get("visible", True):
        return
    patch = Rectangle((x, y), width, height, facecolor=style["facecolor"], edgecolor=style["edgecolor"],
                      linewidth=style["linewidth"], hatch=style["hatch"], zorder=zorder, clip_on=True)
    if style.get("alpha") is not None:
        patch.set_alpha(style["alpha"])
    axes.add_patch(patch)


def _render_xy(axes, model, order_by_key, dpr):
    bars = {}
    for zorder, key in enumerate(order_by_key, 1):
        item = order_by_key.get(key)
        if item is None:
            continue
        if item.kind == "line":
            _draw_line(axes, item, 10 + zorder)
        elif item.kind == "bars":
            for rect in item.rects:
                _draw_rect(axes, rect["x"], rect["y"], rect["width"], rect["height"], rect["style"], 10 + zorder)
        elif item.kind == "other" and item.fallback_proxy is not None:
            style = _line_style(item.fallback_proxy) if isinstance(item.fallback_proxy, Line2D) else None
            if style:
                _draw_line(axes, CapturedSeries(key=key, name=item.name, kind="line",
                                                line={"x": np.array([0.0, 1.0]), "y": np.array([0.0, 0.0]),
                                                      "style": style}), 10 + zorder)
    return bars


def _grouped_exact_geometry(model, order_items, order_by_key):
    """Recreate standard slots or stacks from captured bars; returns key -> list of rectangle records."""
    n = len(order_by_key)
    geometry = {}
    if model.by_row and model.layout == INTERLEAVED:
        span = 0.76 / n
        width = 0.88 * span
        centers = model.tick_positions or [float(index) for index in range(len(model.row_labels))]
        for position, key in enumerate(order_by_key):
            item = order_by_key[key]
            offset = (position - (n - 1) / 2.0) * span
            out = []
            for row, record in sorted(item.rows.items()):
                if row >= len(centers):
                    continue
                center = centers[row] + offset
                out.append({"row": row, "x": center - width / 2.0, "bottom": record["y"], "width": width,
                            "height": record["height"], "style": record["style"]})
            geometry[key] = out
        return geometry
    if model.by_row and (model.layout in STACKED_PLACEMENTS or model.percent):
        centers = model.tick_positions or [float(index) for index in range(len(model.row_labels))]
        positive = {row: 0.0 for row in range(len(centers))}
        negative = {row: 0.0 for row in range(len(centers))}
        for key in order_by_key:
            item = order_by_key[key]
            out = []
            for row, record in sorted(item.rows.items()):
                if row >= len(centers):
                    continue
                height = record["height"]
                bottom = positive[row] if height >= 0 else negative[row]
                if height >= 0:
                    positive[row] += height
                else:
                    negative[row] += height
                width = record["width"]
                out.append({"row": row, "x": centers[row] - width / 2.0, "bottom": bottom, "width": width,
                            "height": height, "style": record["style"]})
            geometry[key] = out
        return geometry
    if model.by_row and model.layout == SUPERIMPOSED:
        centers = model.tick_positions or [float(index) for index in range(len(model.row_labels))]
        for key in order_by_key:
            item = order_by_key[key]
            out = []
            for row, record in sorted(item.rows.items()):
                if row >= len(centers):
                    continue
                width = record["width"]
                out.append({"row": row, "x": centers[row] - width / 2.0, "bottom": record["y"], "width": width,
                            "height": record["height"], "style": record["style"]})
            geometry[key] = out
        return geometry
    return None


def _render_grouped(axes, model, order_by_key, dpr):
    geometry = None
    if model.exact and model.by_row and all(item.kind == "grouped_bars" for item in order_by_key.values()):
        geometry = _grouped_exact_geometry(model, None, order_by_key)
    if geometry is None:
        # Declared schematic: still draw the real captured bars in the requested order, using simple slots
        # or piles, so the relative overlap is visible without pretending to be the exact final layout.
        n = max(1, len(order_by_key))
        centers = model.tick_positions or [float(index) for index in range(max(1, len(model.row_labels)))]
        if not centers:
            centers = [0.0]
        if model.layout in STACKED_PLACEMENTS or model.percent:
            positive = {row: 0.0 for row in range(len(centers))}
            negative = {row: 0.0 for row in range(len(centers))}
            geometry = {}
            for key in order_by_key:
                item = order_by_key[key]
                out = []
                for row, record in sorted(item.rows.items()):
                    if row >= len(centers):
                        continue
                    height = record["height"]
                    bottom = positive[row] if height >= 0 else negative[row]
                    if height >= 0:
                        positive[row] += height
                    else:
                        negative[row] += height
                    width = record["width"]
                    out.append({"row": row, "x": centers[row] - width / 2.0, "bottom": bottom,
                                "width": width, "height": height, "style": record["style"]})
                geometry[key] = out
        else:
            span = 0.76 / n
            width = 0.88 * span
            geometry = {}
            for position, key in enumerate(order_by_key):
                item = order_by_key[key]
                offset = (position - (n - 1) / 2.0) * span
                out = []
                for row, record in sorted(item.rows.items()):
                    if row >= len(centers):
                        continue
                    out.append({"row": row, "x": centers[row] + offset - width / 2.0, "bottom": record["y"],
                                "width": width, "height": record["height"], "style": record["style"]})
                geometry[key] = out
        # If no captured bars exist at all, draw one coloured band per series in draft order.
        if not any(geometry.values()):
            n = max(1, len(order_by_key))
            for position, key in enumerate(order_by_key):
                item = order_by_key[key]
                color = _rgba(item.color, (0.4, 0.4, 0.4, 1.0))
                y = (position + 0.15) / n
                height = max(0.05, 0.5 / n)
                geometry[key] = [{"row": 0, "x": 0.0, "bottom": y, "width": 1.0, "height": height,
                                  "style": {"visible": True, "facecolor": color, "edgecolor": color,
                                            "linewidth": 0.5, "hatch": None, "alpha": 0.7}}]
    for position, key in enumerate(order_by_key):
        for rect in geometry.get(key, ()):
            _draw_rect(axes, rect["x"], rect["bottom"], rect["width"], rect["height"], rect["style"], 10 + position)
    if model.row_labels and model.by_row:
        labels = model.row_labels
        centers = model.tick_positions or [float(index) for index in range(len(labels))]
        axes.set_xticks(centers)
        axes.set_xticklabels(labels, color=model.ink, fontsize=7, rotation=35 if len(labels) > 4 else 0,
                             ha="right" if len(labels) > 4 else "center")
    else:
        axes.set_xticks([])
    axes.set_yticks([])
    return geometry


def _render_axis(model, order_keys, dpr):
    order_keys = list(order_keys)
    by_key = {item.key: item for item in model.series}
    order_by_key = {key: by_key[key] for key in order_keys if key in by_key}
    figure = _new_figure(dpr)
    figure.patch.set_facecolor(model.paper)
    figure.patch.set_alpha(1.0)
    if model.mode == "grouped":
        axes = figure.add_axes([0.035, 0.18 if model.by_row else 0.03, 0.945, 0.80 if model.by_row else 0.95])
    else:
        axes = figure.add_axes([0.025, 0.025, 0.95, 0.95])
    axes.set_facecolor(model.paper)
    _style_axes(axes, model)
    axes.set_xlim(*model.xlim)
    axes.set_ylim(*model.ylim)
    for dimension, scale in (("x", model.xscale), ("y", model.yscale)):
        if scale != "linear":
            try:
                getattr(axes, f"set_{dimension}scale")(scale)
            except (ValueError, TypeError):
                pass
    bars = None
    if model.mode == "grouped":
        bars = _render_grouped(axes, model, order_by_key, dpr)
        if not model.by_row:
            axes.set_xlim(*model.xlim)
        axes.set_ylim(*model.ylim)
    else:
        _render_xy(axes, model, order_by_key, dpr)
        axes.set_xticks([])
        axes.set_yticks([])
        for name, spine in axes.spines.items():
            spine.set_visible(name in {"left", "bottom"})
    figure.canvas.draw()
    renderer = figure.canvas.get_renderer()
    overlap_pixel = None
    if model.overlap_points:
        x, y = model.overlap_points[0]
        try:
            export = axes.transData.transform((float(x), float(y)))
            px = int(round(float(export[0])))
            py = int(round(float(renderer.height - export[1])))
            if 0 <= px < renderer.width and 0 <= py < renderer.height:
                overlap_pixel = [px, py]
        except (TypeError, ValueError, OverflowError):
            overlap_pixel = None
    image = _image_from_figure(figure)
    state = {
        "keys": order_keys,
        "front_key": order_keys[-1] if order_keys else None,
        "caption_key": model.caption_key,
        "exact": bool(model.exact),
        "notes": list(model.notes),
        "image_size": [image.width(), image.height()],
        "dpr": dpr,
        "overlap_point": list(model.overlap_points[0]) if model.overlap_points else None,
        "overlap_pixel": overlap_pixel,
    }
    if bars is not None:
        state["bars"] = {key: [dict(rect) for rect in rects] for key, rects in bars.items()}
        state["layout"] = model.layout
        state["row_labels"] = list(model.row_labels)
    return image, state


def render_preview(model, order_by_group, *, dpr=1.0):
    """Render one isolated image per Y axis from cached data; returns images and inspection metadata."""
    images = []
    states = []
    notes = list(model.notes)
    for index, group in enumerate(model.groups):
        keys = list(order_by_group[index]) if index < len(order_by_group) else [item.key for item in group.series]
        try:
            image, state = _render_axis(group, keys, dpr)
        except Exception:  # noqa: BLE001 - a broken preview must not block the dialog.
            image = QImage(max(1, round(PREVIEW_W * dpr)), max(1, round(PREVIEW_H * dpr)),
                           QImage.Format.Format_ARGB32_Premultiplied)
            image.fill(QColor(theme.color("panel")))
            image.setDevicePixelRatio(dpr)
            state = {"keys": keys, "front_key": keys[-1] if keys else None,
                     "caption_key": group.caption_key, "exact": False,
                     "notes": [NOTE_GENERIC], "image_size": [image.width(), image.height()], "dpr": dpr,
                     "overlap_point": None, "overlap_pixel": None}
            if NOTE_GENERIC not in notes:
                notes.append(NOTE_GENERIC)
        image.setDevicePixelRatio(dpr)
        state["index"] = index
        images.append((group.caption_key, image))
        states.append(state)
        for note in state["notes"]:
            if note not in notes:
                notes.append(note)
    return images, {
        "groups": states,
        "notes": notes,
        "dpr": dpr,
        "orders": {str(state["index"]): list(state["keys"]) for state in states},
        "exact": all(state["exact"] for state in states) if states else True,
    }


def _render_proxy_samples(proxies, background, dpi):
    """Generic Agg sample renderer for fallback proxies (no legend snapshot available)."""
    rgba = to_rgba(background) if not isinstance(background, QColor) else tuple(background.getRgbF())
    labels = [""] * len(proxies)
    parameters = {
        "ncols": 1, "loc": "center", "frameon": False, "fancybox": False, "shadow": False,
        "borderpad": 0.0, "labelspacing": 0.15, "handlelength": 2.0, "handleheight": 0.7,
        "handletextpad": 0.0, "borderaxespad": 0.0, "columnspacing": 0.0, "markerscale": 1.0,
        "markerfirst": True, "mode": "fixed", "alignment": "center", "title": None,
        "facecolor": rgba, "edgecolor": rgba, "linewidth": 0.0,
    }
    try:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            figure = Figure(figsize=(1, 1), dpi=dpi)
            FigureCanvasAgg(figure)
            figure.patch.set_facecolor(rgba)
            figure.patch.set_alpha(1.0)
            legend = Legend(figure, proxies, labels, **parameters)
            figure.legends.append(legend)
            figure.canvas.draw()
            bbox = legend.get_window_extent(figure.canvas.get_renderer())
            width = max(8.0, bbox.width) + 4.0
            height = max(8.0, bbox.height) + 4.0
            final = Figure(figsize=(width / dpi, height / dpi), dpi=dpi)
            FigureCanvasAgg(final)
            final.patch.set_facecolor(rgba)
            final.patch.set_alpha(1.0)
            legend = Legend(final, proxies, labels, **parameters)
            final.legends.append(legend)
            image = _image_from_figure(final)
            if any("does not support handles" in str(warning.message) for warning in caught):
                return None
            boxes = _handle_boxes(legend, final.canvas.get_renderer())
            if len(boxes) != len(proxies):
                return None
            renderer = final.canvas.get_renderer()
            samples = []
            for box in boxes:
                x0 = max(0, int(box.x0 - 2))
                y0 = max(0, int(renderer.height - box.y1 - 2))
                x1 = min(renderer.width, int(box.x1 + 2 + 0.999))
                y1 = min(renderer.height, int(renderer.height - box.y0 + 2 + 0.999))
                if x1 <= x0 or y1 <= y0:
                    return None
                samples.append(image.copy(x0, y0, x1 - x0, y1 - y0))
            return samples
    except Exception:  # noqa: BLE001
        return None


def _legend_handle_map(figure):
    mapping = {}
    try:
        entries = collect_legend_entries(figure)
    except Exception:  # noqa: BLE001
        return mapping
    labels = [entry.label for entry in entries]
    for entry in entries:
        snapshot = getattr(entry.legend, "_tramastat_legend_snapshot", None)
        if not snapshot:
            continue
        item = next((item for item in snapshot.get("entries", ()) if item["key"] == entry.key), None)
        if item is None:
            continue
        value = (entry.legend, snapshot, item["proxy"])
        for key in (entry.key, entry.caption_key):
            mapping.setdefault(key, value)
        if entry.key.startswith("grouped:1:"):
            mapping.setdefault(entry.key.split(":", 2)[2], value)
        if labels.count(entry.label) == 1:
            mapping.setdefault(entry.label, value)
    return mapping


def render_samples(figure, entries, fallbacks=None, *, dpr=1.0):
    """Render faithful samples from real legend handles (fallback proxies when no legend exists)."""
    fallbacks = fallbacks or {}
    background = figure_background(figure) if figure is not None else theme.color("panel")
    mapping = _legend_handle_map(figure) if figure is not None else {}
    images, descriptions, unsupported = {}, {}, set()
    legend_groups = {}
    fallback_items = []
    pending = []
    for key, name, grouped in entries:
        candidates = []
        if grouped:
            candidates.extend([f"grouped:1:{name}", f"grouped:1:{key}", key, name])
        else:
            candidates.extend([key, name])
        found = next((mapping[candidate] for candidate in candidates if candidate in mapping), None)
        if found is not None:
            legend, snapshot, proxy = found
            legend_groups.setdefault(id(legend), (legend, snapshot, []))[2].append((key, proxy))
        elif key in fallbacks and fallbacks[key] is not None:
            fallback_items.append((key, fallbacks[key]))
        else:
            pending.append((key, name, grouped))
    for legend, snapshot, items in legend_groups.values():
        proxies = [proxy for _, proxy in items]
        batch = render_handle_samples(legend, snapshot, proxies, background, dpi=SAMPLE_DPI * dpr)
        if batch is None or len(batch) != len(items):
            batch = [render_handle_sample(legend, snapshot, proxy, background, dpi=SAMPLE_DPI * dpr)
                     for proxy in proxies]
        for (key, proxy), image in zip(items, batch, strict=True):
            if image is not None:
                image.setDevicePixelRatio(dpr)
                images[key] = image
                descriptions[key] = describe_handle(proxy)
            elif key in fallbacks and fallbacks[key] is not None:
                fallback_items.append((key, fallbacks[key]))
            else:
                pending.append((key, key, False))
    if fallback_items:
        proxies = [proxy for _, proxy in fallback_items]
        batch = _render_proxy_samples(proxies, background, SAMPLE_DPI * dpr)
        if batch is None or len(batch) != len(fallback_items):
            batch = [None] * len(fallback_items)
            for index, proxy in enumerate(proxies):
                single = _render_proxy_samples([proxy], background, SAMPLE_DPI * dpr)
                batch[index] = single[0] if single else None
        for (key, proxy), image in zip(fallback_items, batch, strict=True):
            descriptions[key] = describe_handle(proxy)
            if image is not None:
                image.setDevicePixelRatio(dpr)
                images[key] = image
            else:
                pending.append((key, key, False))
    for key, _name, _grouped in pending:
        if key in images:
            continue
        unsupported.add(key)
        images[key] = neutral_sample(background, dpr)
        descriptions.setdefault(key, "unsupported")
    return {"images": images, "descriptions": descriptions, "unsupported": unsupported, "background": background}


class SeriesOrderPreview(QWidget):
    """Draw the isolated axis previews on the theme panel, keeping captions readable."""

    MARGIN = 8
    GAP = 8
    CAPTION = 18
    MIN_PANEL_WIDTH = 240

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("seriesOrderPreviewCanvas")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self._images = []
        self._active = 0
        self._placements = []
        self._content_height = 180
        self._message = ""
        self.setMinimumHeight(self._content_height)

    @property
    def images(self):
        return tuple(self._images)

    def message(self):
        return self._message

    def set_content(self, images, message=""):
        self._images = [(caption, QImage(image)) for caption, image in images
                        if image is not None and not image.isNull()]
        self._message = message
        if self._active >= len(self._images):
            self._active = 0
        self._relayout()

    def set_active(self, index):
        self._active = max(0, min(int(index), len(self._images) - 1)) if self._images else 0
        self.update()

    def active(self):
        return self._active

    def _relayout(self):
        width = max(1.0, float(self.width() - 2 * self.MARGIN))
        placements = []
        if not self._images:
            self._placements = []
            self._content_height = 180
            self.setMinimumHeight(self._content_height)
            self.updateGeometry()
            self.update()
            return
        horizontal = (len(self._images) == 2
                      and width >= 2 * self.MIN_PANEL_WIDTH + self.GAP)
        if horizontal:
            cell = (width - self.GAP) / 2.0
            y = float(self.MARGIN)
            for index, (caption, image) in enumerate(self._images):
                ratio = image.devicePixelRatio() or 1.0
                logical_w, logical_h = image.width() / ratio, image.height() / ratio
                scale = min(1.0, cell / logical_w) if logical_w > 0 else 1.0
                target_w, target_h = max(1.0, logical_w * scale), max(1.0, logical_h * scale)
                x = self.MARGIN + index * (cell + self.GAP) + (cell - target_w) / 2.0
                caption_height = self.CAPTION if caption else 0
                placements.append((caption, image, QRectF(x, y + caption_height, target_w, target_h),
                                   caption_height))
            max_height = max(item[2].bottom() for item in placements) + self.MARGIN
            self._content_height = max(160, int(math.ceil(max_height)))
        else:
            y = float(self.MARGIN)
            for caption, image in self._images:
                ratio = image.devicePixelRatio() or 1.0
                logical_w, logical_h = image.width() / ratio, image.height() / ratio
                caption_height = self.CAPTION if caption else 0
                scale = min(1.0, width / logical_w) if logical_w > 0 else 1.0
                target_w, target_h = max(1.0, logical_w * scale), max(1.0, logical_h * scale)
                x = (self.width() - target_w) / 2.0
                y += caption_height
                placements.append((caption, image, QRectF(x, y, target_w, target_h), caption_height))
                y += target_h + self.GAP
            self._content_height = max(160, int(math.ceil(y + self.MARGIN - self.GAP)))
        self._placements = placements
        self.setMinimumHeight(self._content_height)
        self.updateGeometry()
        self.update()

    def sizeHint(self):
        return QSize(380, self._content_height)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._relayout()

    def paintEvent(self, _event):
        painter = QPainter(self)
        try:
            painter.fillRect(self.rect(), theme.color("panel"))
            if not self._images:
                painter.setPen(theme.color("text2"))
                painter.drawText(self.rect().adjusted(self.MARGIN, self.MARGIN, -self.MARGIN, -self.MARGIN),
                                 int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap),
                                 self._message or "")
                return
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            for index, (caption, image, target, caption_height) in enumerate(self._placements):
                if caption:
                    active = index == self._active
                    painter.setPen(theme.color("text" if active else "text2"))
                    font = painter.font()
                    font.setBold(active)
                    painter.setFont(font)
                    painter.drawText(QRectF(self.MARGIN, target.top() - caption_height,
                                            max(0.0, self.width() - 2 * self.MARGIN), caption_height),
                                     int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), caption)
                painter.drawImage(target, image)
                if len(self._images) > 1 and index == self._active:
                    pen = painter.pen()
                    pen.setColor(theme.color("accent"))
                    pen.setWidthF(2.0)
                    painter.setPen(pen)
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawRoundedRect(target.adjusted(-1.5, -1.5, 1.5, 1.5), 3.0, 3.0)
        finally:
            painter.end()
