"""Statistics and row-bound directions used by imported XY replicate graphs."""

from struct import unpack_from

from matplotlib.colors import is_color_like
import numpy as np
from scipy.special import stdtrit

from .legacy_binary_editable import _require
from .worksheet_row_identity import rows_of, valid_token

MEASURES = {1: "sd", 2: "sem", 3: "ci95", 4: "range"}
UPPER, LOWER, BOTH = 0, 1, 2
DIRECTIONS = (UPPER, LOWER, BOTH)
MAX_POINTS = 50_000
ERROR_APPEARANCE = "error_appearance"


def errorbar_appearance(series, color):
    """Translate saved appearance overrides into Matplotlib error-bar options."""
    appearance = series.get(ERROR_APPEARANCE, {})
    _require(isinstance(appearance, dict) and appearance.keys() <= {"color", "width", "caps"})
    color = appearance.get("color", color)
    width = appearance.get("width")
    caps = appearance.get("caps", 0)
    _require(isinstance(color, str) and is_color_like(color))
    _require(width is None or (type(width) in (int, float) and .1 <= width <= 72))
    _require(type(caps) in (int, float) and 0 <= caps <= 72)
    return {"ecolor": color, "elinewidth": width, "capthick": width, "capsize": caps}


def hide_empty_caps(container, below, above):
    """Keep caps at visible endpoints, including for one-sided per-point overrides."""
    for cap, lengths in zip(container.lines[1], (below, above)):
        visible = lengths > 0
        cap.set_data(cap.get_xdata()[visible], cap.get_ydata()[visible])


def summarize_replicates(values, measure):
    _require(measure in MEASURES.values())
    values = np.where(np.isfinite(values), values, np.nan)
    counts = np.isfinite(values).sum(axis=1)
    center = np.full(len(values), np.nan)
    lower = np.full(len(values), np.nan)
    upper = lower.copy() if measure == "range" else lower
    present, complete = counts > 0, counts > 1
    replicates = values[complete]
    with np.errstate(over="ignore", invalid="ignore"):
        center[present] = np.nanmean(values[present], axis=1)
        if measure == "range":
            lower[complete] = np.maximum(center[complete] - np.nanmin(replicates, axis=1), 0)
            upper[complete] = np.maximum(np.nanmax(replicates, axis=1) - center[complete], 0)
        else:
            distance = np.nanstd(replicates, axis=1, ddof=1)
            if measure in ("sem", "ci95"):
                distance /= np.sqrt(counts[complete])
            if measure == "ci95":
                distance *= stdtrit(counts[complete] - 1, .975)
            lower[complete] = distance
    return center, lower, upper, counts


def read_point_directions(payload, dataset, rows, *, binary=False):
    _, count, stride = unpack_from("<3I", payload)
    expected_stride = 253 if binary else 249
    flags = (0, 1, 0x41) if binary else (0, 0x41)
    _require(stride == expected_stride and count == rows and len(payload) == 12 + count * stride)
    seen, changes = set(), []
    for offset in range(12, len(payload), stride):
        uid, row = unpack_from("<2I", payload, offset + 4)
        flag = payload[offset]
        _require(uid == dataset and row < count and row not in seen and flag in flags)
        seen.add(row)
        if flag == 0x41:
            direction = payload[offset + 77]
            _require(direction in DIRECTIONS)
            changes.append([f"base:{row + 1}", direction])
    return changes


def directional_errors(lower, upper, default, changes, spans):
    _require(isinstance(changes, list) and len(changes) <= MAX_POINTS and default in DIRECTIONS)
    direction = np.full(len(lower), default, dtype=np.int8)
    overrides = {}
    for reference, side in changes:
        _require(side in DIRECTIONS)
        if type(reference) is int:
            # Direct callers may still supply an older positional recipe.
            _require(0 <= reference < MAX_POINTS)
            if reference < len(direction):
                direction[reference] = side
        else:
            _require(valid_token(reference))
            overrides[reference] = side
    for row, side in zip(rows_of(spans, overrides), overrides.values(), strict=True):
        if row is not None:
            direction[row] = side
    return np.where(direction != UPPER, lower, 0), np.where(direction != LOWER, upper, 0)
