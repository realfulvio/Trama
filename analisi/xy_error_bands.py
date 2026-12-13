"""Continuous Y-interval bands for native single-panel XY graphs.

Presentation-only representation of already resolved vertical error intervals
(from ``analisi.xy_errors`` or ``analisi.xy_series``). Per-series settings live
in the existing ``style["series"][series_key]`` dictionary and are persisted
only when needed::

    style["series"]["errorbar:1:All"] = {
        "interval_style": "band",          # omitted when "bars" (default)
        "interval_band_color": "#2866ae",  # optional; defaults to series color
        "interval_band_alpha": 0.25,       # optional; defaults to 0.22
    }

Each band series renders as at most one Matplotlib ``PolyCollection`` artist
(one polygon per contiguous run of >= 2 valid in-domain points), so artist count
is O(number of series) even at 50,000+ rows, and SVG/PDF exports stay vector.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite

import numpy as np
from matplotlib.collections import PolyCollection
from matplotlib.colors import is_color_like, to_rgba
from matplotlib.container import BarContainer, ErrorbarContainer
from matplotlib.lines import Line2D
from matplotlib.path import Path as MplPath

from .axis_breaks import AXIS_BREAKS, segment_axes
from .field_error import FieldError
from .graph_legend import is_non_native_figure
from .plot_insets import INSET_AXES_ATTR, PLOT_INSETS
from .qq_panels import panel_axes

INTERVAL_STYLE = "interval_style"
INTERVAL_BAND_COLOR = "interval_band_color"
INTERVAL_BAND_ALPHA = "interval_band_alpha"

BARS_STYLE = "bars"
BAND_STYLE = "band"
INTERVAL_STYLES = (BARS_STYLE, BAND_STYLE)

DEFAULT_BAND_ALPHA = 0.22
MIN_BAND_ALPHA = 0.01
MAX_BAND_ALPHA = 1.0

XY_BAND_FIELDS = frozenset({INTERVAL_STYLE, INTERVAL_BAND_COLOR, INTERVAL_BAND_ALPHA})

XY_Y_INTERVALS_ATTR = "_trama_xy_y_intervals"
BAND_GID_PREFIX = "trama-xy-band:"
BAND_ARTISTS_ATTR = "_trama_xy_band_artists"
BAND_STATUS_ATTR = "_trama_xy_band_status"
BAND_WARNINGS_ATTR = "_trama_xy_band_warnings"

_SUPPORTED_SCALES = ("linear", "log")


@dataclass(frozen=True)
class XYVerticalIntervals:
    """Worksheet-aligned vertical intervals resolved for one XY series artist."""

    x: np.ndarray
    y: np.ndarray
    lower: np.ndarray
    upper: np.ndarray
    valid: np.ndarray
    y_whiskers: tuple = ()
    y_caps: tuple = ()
    x_whiskers: tuple = ()
    x_caps: tuple = ()
    direction: str = "Both"


@dataclass(frozen=True)
class BandStatus:
    """Resolved state of a series's Y-interval band after ``apply_xy_error_bands``."""

    active: bool
    suspended: bool = False
    code: str | None = None
    params: dict | None = None
    segments: int = 0
    log_split: bool = False


def series_y_intervals(target) -> XYVerticalIntervals | None:
    """Return attached ``XYVerticalIntervals`` for a ``GraphSeries`` or artist, else None."""
    artist = getattr(target, "artist", target)
    intervals = getattr(artist, XY_Y_INTERVALS_ATTR, None)
    return intervals if isinstance(intervals, XYVerticalIntervals) else None


def has_y_intervals(target) -> bool:
    return series_y_intervals(target) is not None


def _is_finite_number(value) -> bool:
    return type(value) in (int, float) and isfinite(value)


def validate_band_fields(options: dict) -> None:
    """Validate band-related keys inside one ``style['series'][key]`` record."""
    if INTERVAL_STYLE in options:
        style = options[INTERVAL_STYLE]
        if style not in INTERVAL_STYLES:
            raise ValueError("Choose bars or band for interval display.")
    if INTERVAL_BAND_COLOR in options:
        color = options[INTERVAL_BAND_COLOR]
        if not isinstance(color, str) or not color or len(color) > 40 or color.lower() == "none" or not is_color_like(color):
            raise ValueError("Enter a valid color, for example #2866ae.")
        try:
            to_rgba(color)
        except (TypeError, ValueError):
            raise ValueError("Enter a valid color, for example #2866ae.") from None
    if INTERVAL_BAND_ALPHA in options:
        alpha = options[INTERVAL_BAND_ALPHA]
        if not _is_finite_number(alpha) or not (MIN_BAND_ALPHA <= float(alpha) <= MAX_BAND_ALPHA):
            raise ValueError("Enter a band opacity between 0.01 and 1.")


def clean_band_options(options: dict) -> dict:
    """Keep band keys only when needed: drop defaults and drop band sub-options in Bars mode."""
    cleaned = dict(options)
    mode = cleaned.get(INTERVAL_STYLE, BARS_STYLE)
    if mode != BAND_STYLE:
        cleaned.pop(INTERVAL_STYLE, None)
        cleaned.pop(INTERVAL_BAND_COLOR, None)
        cleaned.pop(INTERVAL_BAND_ALPHA, None)
        return cleaned
    cleaned[INTERVAL_STYLE] = BAND_STYLE
    color = cleaned.get(INTERVAL_BAND_COLOR)
    if color is None or (isinstance(color, str) and not color.strip()):
        cleaned.pop(INTERVAL_BAND_COLOR, None)
    elif isinstance(color, str):
        cleaned[INTERVAL_BAND_COLOR] = color.strip()
    alpha = cleaned.get(INTERVAL_BAND_ALPHA)
    if alpha is None or (isinstance(alpha, str) and not alpha.strip()):
        cleaned.pop(INTERVAL_BAND_ALPHA, None)
    elif _is_finite_number(alpha) and abs(float(alpha) - DEFAULT_BAND_ALPHA) < 1e-12:
        cleaned.pop(INTERVAL_BAND_ALPHA, None)
    return cleaned


def xy_band_style_changed(before_style, after_style) -> bool:
    """True when any series's band settings changed between two graph style dicts."""
    before = (before_style or {}).get("series") or {}
    after = (after_style or {}).get("series") or {}
    for key in before.keys() | after.keys():
        b_opt = before.get(key) or {}
        a_opt = after.get(key) or {}
        for field in XY_BAND_FIELDS:
            if b_opt.get(field) != a_opt.get(field):
                return True
    return False


def x_order_problem(intervals: XYVerticalIntervals) -> tuple[str, float] | None:
    """Check strictly increasing X in worksheet order over valid interval rows.

    Returns ``("duplicate_x", x_val)`` or ``("non_increasing_x", x_val)``, else None.
    """
    valid = np.asarray(intervals.valid, dtype=bool)
    x = np.asarray(intervals.x, dtype=float)
    y = np.asarray(intervals.y, dtype=float)
    lo = np.asarray(intervals.lower, dtype=float)
    hi = np.asarray(intervals.upper, dtype=float)
    mask = valid & np.isfinite(x) & np.isfinite(y) & np.isfinite(lo) & np.isfinite(hi)
    xv = x[mask]
    if len(xv) < 2:
        return None
    diffs = np.diff(xv)
    bad = np.flatnonzero(diffs <= 0)
    if not len(bad):
        return None
    idx = int(bad[0])
    if diffs[idx] == 0:
        return ("duplicate_x", float(xv[idx + 1]))
    return ("non_increasing_x", float(xv[idx + 1]))


def compute_band_segments(
    intervals: XYVerticalIntervals,
    *,
    x_log: bool = False,
    y_log: bool = False,
) -> tuple[list[tuple[np.ndarray, np.ndarray, np.ndarray]], bool]:
    """Compute contiguous runs of >= 2 valid in-domain points for band rendering.

    Never clamps non-positive values on logarithmic axes; out-of-domain points
    split the band cleanly.
    """
    x = np.asarray(intervals.x, dtype=float)
    y = np.asarray(intervals.y, dtype=float)
    lo = np.asarray(intervals.lower, dtype=float)
    hi = np.asarray(intervals.upper, dtype=float)
    ok = (
        np.asarray(intervals.valid, dtype=bool)
        & np.isfinite(x)
        & np.isfinite(y)
        & np.isfinite(lo)
        & np.isfinite(hi)
        & (hi >= lo)
    )
    log_split = False
    if x_log:
        bad_x = ok & ~(x > 0)
        if bad_x.any():
            log_split = True
            ok = ok & (x > 0)
    if y_log:
        in_y = (y > 0) & (lo > 0) & (hi > 0)
        bad_y = ok & ~in_y
        if bad_y.any():
            log_split = True
            ok = ok & in_y
    if ok.sum() < 2:
        return [], log_split
    padded = np.empty(len(ok) + 2, dtype=np.int8)
    padded[0] = 0
    padded[-1] = 0
    padded[1:-1] = ok
    changes = np.diff(padded)
    starts = np.flatnonzero(changes == 1)
    stops = np.flatnonzero(changes == -1)
    segments = [
        (x[start:stop], lo[start:stop], hi[start:stop])
        for start, stop in zip(starts, stops, strict=True)
        if stop - start >= 2
    ]
    return segments, log_split


def _has_secondary_y_axes(axes) -> bool:
    figure = getattr(axes, "figure", None)
    if figure is None:
        return False
    for other in figure.axes:
        if other is axes:
            continue
        if getattr(other, INSET_AXES_ATTR, False):
            continue
        if getattr(other, "_tramastat_linked_axis", False):
            continue
        if getattr(other, "_tramastat_break_panel", False):
            continue
        # A twinx axes shares x with primary and sits on the same bbox.
        if other.get_shared_x_axes().joined(axes, other):
            return True
    return False


def _artist_axes(artist):
    if isinstance(artist, ErrorbarContainer):
        center = artist.lines[0]
        if center is not None and center.axes is not None:
            return center.axes
        for group in (artist.lines[1], artist.lines[2]):
            if group:
                return group[0].axes
        return None
    if isinstance(artist, BarContainer):
        return artist.patches[0].axes if artist.patches else None
    return getattr(artist, "axes", None)


def _artist_line(artist):
    if isinstance(artist, ErrorbarContainer):
        return artist.lines[0]
    if isinstance(artist, Line2D):
        return artist
    return None


def graph_incompatibility(axes, style=None, *, scales=None) -> str | None:
    """Return a reason code when the graph configuration cannot show Y error bands, else None."""
    from .presentation import axis_has_numeric_ticks

    figure = getattr(axes, "figure", None)
    if figure is None or getattr(axes, "_tramastat_non_native", False) or is_non_native_figure(figure):
        return "non_native"
    if len(panel_axes(figure)) > 1:
        return "multi_panel"
    style = style or {}
    breaks = style.get(AXIS_BREAKS)
    if (isinstance(breaks, dict) and breaks.get("axis")) or len(segment_axes(figure)) > 1:
        return "axis_breaks"
    if style.get(PLOT_INSETS):
        return "plot_insets"
    if _has_secondary_y_axes(axes):
        return "secondary_y"
    if not axis_has_numeric_ticks(axes, "x"):
        return "non_numeric_x"
    xscale = (scales or {}).get("x") or style.get("xscale") or axes.get_xscale()
    yscale = (scales or {}).get("y") or style.get("yscale") or axes.get_yscale()
    if xscale not in _SUPPORTED_SCALES or yscale not in _SUPPORTED_SCALES:
        return "scale"
    return None


def series_incompatibility(
    axes,
    series,
    style=None,
    *,
    scales=None,
    draw_style=None,
    side=None,
    check_order: bool = True,
) -> tuple[str, dict] | None:
    """Return ``(code, params)`` when ``series`` cannot show a Y error band, else None."""
    from .presentation import xy_draw_kind

    graph_reason = graph_incompatibility(axes, style, scales=scales)
    if graph_reason is not None:
        return (graph_reason, {})
    if side == "Right":
        return ("secondary_y", {})
    artist = series.artist
    host = _artist_axes(artist)
    if host is not None and host is not axes:
        return ("secondary_y", {})
    if series.kind == "xy":
        kind = draw_style if draw_style is not None else xy_draw_kind(artist)
        if kind == "Bars":
            return ("bars_draw", {})
        if kind == "Step":
            return ("step_draw", {})
        if kind == "Points":
            return ("points_draw", {})
    intervals = series_y_intervals(artist)
    if intervals is None:
        return ("no_intervals", {})
    if check_order:
        order_err = x_order_problem(intervals)
        if order_err is not None:
            return (order_err[0], {"series": series.name, "x": order_err[1]})
    return None


def validate_band_confirmation(axes, style, *, scales=None, previous_style=None) -> None:
    """Block dialog/inspector confirmation when a series requesting Band has invalid X order.

    If X has duplicates or inversions on a series configured as ``"band"``, raise
    a ``FieldError`` naming the offending series so the user cannot confirm a
    misleading folded band.
    """
    from .presentation import graph_series

    series_styles = (style or {}).get("series") or {}
    if not series_styles:
        return
    for series in graph_series(axes):
        opts = series_styles.get(series.key)
        if not isinstance(opts, dict) or opts.get(INTERVAL_STYLE) != BAND_STYLE:
            continue
        intervals = series_y_intervals(series)
        if intervals is None:
            continue
        order_err = x_order_problem(intervals)
        if order_err is not None:
            code, x_val = order_err
            error = FieldError(
                INTERVAL_STYLE,
                band_reason_message(code, {"series": series.name, "x": x_val}),
            )
            error.series_key = series.key
            error.code = code
            error.params = {"series": series.name, "x": x_val}
            raise error


def _set_y_bars_visible(intervals: XYVerticalIntervals, visible: bool) -> None:
    for whisker in intervals.y_whiskers:
        whisker.set_visible(visible)
    for cap in intervals.y_caps:
        cap.set_visible(visible)


def clear_xy_error_bands(figure) -> None:
    """Remove drawn band artists and restore original vertical error bar visibility."""
    if figure is None or not figure.axes:
        return
    axes = figure.axes[0]
    for artist in getattr(axes, BAND_ARTISTS_ATTR, ()):
        try:
            artist.remove()
        except ValueError:
            pass
    axes._trama_xy_band_artists = ()
    axes._trama_xy_band_status = {}
    axes._trama_xy_band_warnings = ()
    for container in axes.containers:
        intervals = series_y_intervals(container)
        if intervals is not None:
            _set_y_bars_visible(intervals, True)
    for line in axes.lines:
        intervals = series_y_intervals(line)
        if intervals is not None:
            _set_y_bars_visible(intervals, True)


def _polygon_vertices(xs: np.ndarray, lo: np.ndarray, hi: np.ndarray) -> np.ndarray:
    """Build closed-order polygon vertices ``(2*m, 2)`` in data coordinates without closing duplicate."""
    n = len(xs)
    poly = np.empty((2 * n, 2), dtype=float)
    poly[:n, 0] = xs
    poly[:n, 1] = lo
    poly[n:, 0] = xs[::-1]
    poly[n:, 1] = hi[::-1]
    return poly


def apply_xy_error_bands(figure, style, *, scales=None) -> dict[str, BandStatus]:
    """Apply Y-interval band representation on ``figure`` according to ``style``.

    Preserves ``axes.dataLim`` (including X errors), keeps artist count O(series),
    hides only vertical Y error bars for active bands, and suspends incompatible
    or non-monotone bands with a recoverable warning instead of raising.
    """
    from .presentation import graph_series

    if figure is None or not figure.axes:
        return {}
    axes = figure.axes[0]
    clear_xy_error_bands(figure)
    style = style or {}
    series_styles = style.get("series") or {}
    if not series_styles:
        return {}

    xscale = (scales or {}).get("x") or style.get("xscale") or axes.get_xscale()
    yscale = (scales or {}).get("y") or style.get("yscale") or axes.get_yscale()
    x_log = str(xscale).casefold() == "log"
    y_log = str(yscale).casefold() == "log"

    created = []
    statuses: dict[str, BandStatus] = {}
    warnings = []

    for series in graph_series(axes):
        opts = series_styles.get(series.key)
        if not isinstance(opts, dict) or opts.get(INTERVAL_STYLE) != BAND_STYLE:
            continue
        intervals = series_y_intervals(series)
        problem = series_incompatibility(axes, series, style, scales={"x": xscale, "y": yscale})
        if problem is not None:
            code, params = problem
            statuses[series.key] = BandStatus(active=False, suspended=True, code=code, params=params)
            warnings.append((series.key, series.name, code, params))
            if intervals is not None:
                _set_y_bars_visible(intervals, True)
            continue

        segments, log_split = compute_band_segments(intervals, x_log=x_log, y_log=y_log)
        _set_y_bars_visible(intervals, False)

        line = _artist_line(series.artist)
        series_visible = bool(line.get_visible()) if line is not None else True
        if INTERVAL_BAND_COLOR in opts:
            band_color = opts[INTERVAL_BAND_COLOR]
        elif line is not None:
            band_color = line.get_color()
        else:
            band_color = "#1f77b4"
        band_alpha = float(opts.get(INTERVAL_BAND_ALPHA, DEFAULT_BAND_ALPHA))
        line_zorder = float(line.get_zorder()) if line is not None else 2.0
        band_zorder = min(1.5, line_zorder - 0.5)

        if segments:
            verts = [_polygon_vertices(xs, lo, hi) for xs, lo, hi in segments]
            band = PolyCollection(
                verts,
                facecolors=[to_rgba(band_color, band_alpha)],
                edgecolors="none",
                linewidths=0.0,
                closed=True,
                zorder=band_zorder,
                label="_nolegend_",
            )
            band.set_gid(f"{BAND_GID_PREFIX}{series.key}")
            band.set_visible(series_visible)
            band.set_picker(None)
            band._trama_xy_band = True
            band._trama_xy_band_series = series.key
            axes.add_collection(band, autolim=False)
            created.append(band)

        statuses[series.key] = BandStatus(
            active=True,
            suspended=False,
            segments=len(segments),
            log_split=log_split,
        )

    axes._trama_xy_band_artists = tuple(created)
    axes._trama_xy_band_status = statuses
    axes._trama_xy_band_warnings = tuple(warnings)
    return statuses


def band_artists(figure, series_key: str | None = None) -> list[PolyCollection]:
    """Return band ``PolyCollection`` artists drawn on ``figure`` (optionally for one series)."""
    if figure is None or not figure.axes:
        return []
    axes = figure.axes[0]
    artists = [
        coll for coll in axes.collections
        if isinstance(coll, PolyCollection) and getattr(coll, "_trama_xy_band", False)
    ]
    if series_key is not None:
        artists = [coll for coll in artists if getattr(coll, "_trama_xy_band_series", None) == series_key]
    return artists


def visible_y_bar_artists(figure, series_key: str | None = None) -> int:
    """Count visible vertical Y-error artists (whisker collections and caps) on ``figure``."""
    from .presentation import graph_series

    if figure is None or not figure.axes:
        return 0
    axes = figure.axes[0]
    count = 0
    for series in graph_series(axes):
        if series_key is not None and series.key != series_key:
            continue
        intervals = series_y_intervals(series)
        if intervals is None:
            continue
        count += sum(1 for artist in intervals.y_whiskers if artist.get_visible())
        count += sum(1 for artist in intervals.y_caps if artist.get_visible())
    return count


def extract_band_geometry(figure, series_key: str | None = None) -> list[dict]:
    """Read visible band polygon vertices in data coordinates from ``figure``.

    Excludes duplicate closing vertices and orders segments by ascending X.
    Each segment dict has keys ``x``, ``inferiore`` and ``superiore``.
    """
    segments = []
    for coll in band_artists(figure, series_key=series_key):
        if not coll.get_visible():
            continue
        for path in coll.get_paths():
            verts = np.asarray(path.vertices, dtype=float)
            codes = path.codes
            if codes is not None and len(codes) == len(verts):
                keep = codes != MplPath.CLOSEPOLY
                verts = verts[keep]
            if len(verts) >= 2 and np.allclose(verts[-1], verts[0], atol=0.0, rtol=0.0):
                verts = verts[:-1]
            if len(verts) < 4 or len(verts) % 2 != 0:
                continue
            half = len(verts) // 2
            lower_part = verts[:half]
            upper_part = verts[half:][::-1]
            segments.append({
                "x": [float(v) for v in lower_part[:, 0]],
                "inferiore": [float(v) for v in lower_part[:, 1]],
                "superiore": [float(v) for v in upper_part[:, 1]],
            })
    segments.sort(key=lambda item: item["x"][0] if item["x"] else float("inf"))
    return segments


def band_reason_message(code: str, params: dict | None = None) -> str:
    """Canonical English engine message for a band incompatibility/validation code."""
    params = params or {}
    series = params.get("series", "")
    x_val = params.get("x")
    x_text = f"{x_val:g}" if isinstance(x_val, (int, float)) and isfinite(x_val) else ""
    messages = {
        "duplicate_x": f"Band cannot be used on {series}: X repeats {x_text} in worksheet order.",
        "non_increasing_x": f"Band cannot be used on {series}: X is not strictly increasing at {x_text} in worksheet order.",
        "non_native": "Error bands are available for native XY graphs only, not imported previews.",
        "multi_panel": "Error bands are available for single-panel XY graphs only.",
        "axis_breaks": "Error bands are suspended while axis breaks are active. Remove the breaks to restore them.",
        "plot_insets": "Error bands are suspended while zoom insets are active. Remove the insets to restore them.",
        "secondary_y": "Error bands are available on the primary Y axis only, not with a second Y axis.",
        "non_numeric_x": "Error bands require a numeric X axis.",
        "scale": "Error bands support linear and logarithmic axes only.",
        "bars_draw": "Error bands are not available for bar series. Switch to Line or Line and points to restore them.",
        "step_draw": "Error bands are not available for step series. Switch to Line or Line and points to restore them.",
        "points_draw": "Error bands require a line or line-and-symbols series.",
        "no_intervals": "This series has no vertical Y intervals to draw as a band.",
    }
    return messages.get(code, "Error bands are not available for the current graph configuration.")


def xy_series_has_positive_data(axes, dimension: str) -> bool:
    """True when at least one plotted center point on ``axes`` is strictly positive on ``dimension``."""
    found_intervals = False
    for container in axes.containers:
        intervals = series_y_intervals(container)
        if intervals is None:
            continue
        found_intervals = True
        values = intervals.x if dimension == "x" else intervals.y
        valid = intervals.valid & np.isfinite(values)
        if (values[valid] > 0).any():
            return True
    if not found_intervals:
        return False
    return False


def xy_axes_allow_masked_log(axes, dimension: str) -> bool:
    """True when ``axes`` carries XY vertical intervals with positive center data on ``dimension``."""
    return xy_series_has_positive_data(axes, dimension)
