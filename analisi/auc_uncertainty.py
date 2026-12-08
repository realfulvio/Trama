"""Trapezoidal signed area with uncertainty for independent means at each X."""

import numpy as np
import pandas as pd
from scipy.special import ndtri

from . import exploration
from .curve_pipeline import numeric_column
from .field_error import FieldError
from .processing import _number
from .reporting import _report
from .worksheet_series import row_means

METHOD = "Area under curve"
INPUT = "AUC input"
SINGLE, REPLICATES, MEAN_SEM, MEAN_SD, WORKSHEET = MODES = (
    "One Y value at each X", "Replicate measurements", "Means with SEM", "Means with SD and N",
    "XY worksheet series",
)
REPLICATE_COLUMNS, SEM, SD, SIZE = "AUC replicate columns", "SEM column", "SD column", "Sample size column"
SERIES_COLUMNS = "AUC worksheet series"
CONFIDENCE = "Confidence level (%)"
UNCERTAINTY = "Area uncertainty"
WEIGHT = "Trapezoid weight"
BLOCK = "Block"
MEAN_RESPONSE = "Mean response"
SOURCE_ROW = "Source row"
NOTE = ("The normal-approximation interval is for net area. Measurements at different X values are assumed independent "
        "and the baseline is treated as fixed.")
ASSUMPTIONS = {"Interval method": "Normal approximation", "Measurements at different X values": "Independent",
               "Baseline for uncertainty": "Fixed"}


def visibility(mode):
    return {"Y": mode not in (REPLICATES, WORKSHEET), REPLICATE_COLUMNS: mode == REPLICATES,
            SERIES_COLUMNS: mode == WORKSHEET, SEM: mode == MEAN_SEM, SD: mode == MEAN_SD,
            SIZE: mode == MEAN_SD, CONFIDENCE: mode != SINGLE}


def _columns(frame, roles):
    seen = set()
    for field, column in roles.items():
        if not isinstance(column, str) or not column or column not in frame:
            raise FieldError(field, "Choose an existing worksheet column.")
        if column in seen:
            raise FieldError(field, "Use a different column for each input role.")
        seen.add(column)


def check_options(frame, options):
    mode = options.get(INPUT, SINGLE)
    if mode not in MODES:
        raise FieldError(INPUT, "Choose an input format from the list.")
    baseline = _number(options.get("Baseline", 0.), "Baseline")
    if mode == SINGLE:
        return mode, baseline, None
    confidence = _number(options.get(CONFIDENCE, 95.), CONFIDENCE)
    if not 0 < confidence < 100:
        raise FieldError(CONFIDENCE, "The confidence level must be greater than 0 and less than 100.")
    x = options.get("X")
    if mode == WORKSHEET:
        _columns(frame, {"X": x})
    elif mode == REPLICATES:
        _columns(frame, {"X": x})
        names = options.get(REPLICATE_COLUMNS)
        if (not isinstance(names, (list, tuple)) or len(names) < 2
                or any(not isinstance(name, str) or name not in frame for name in names)
                or len(set(names)) != len(names) or x in names):
            raise FieldError(REPLICATE_COLUMNS, "Choose at least two distinct replicate columns different from X.")
    else:
        errors = (SEM,) if mode == MEAN_SEM else (SD, SIZE)
        _columns(frame, {field: options.get(field) for field in ("X", "Y", *errors)})
    return mode, baseline, confidence


def _replicate_summary(frame, names):
    values = np.column_stack([numeric_column(frame, name, REPLICATE_COLUMNS) for name in names])
    mean, count = row_means(values)
    present = np.isfinite(values)
    anchor = values[np.arange(len(values)), present.argmax(axis=1)]
    with np.errstate(all="ignore"):
        # Subtract first so close values keep their differences. Scale before squaring.
        delta = values - anchor[:, None]
        overflow = np.isinf(delta).any(axis=1)
        scale = np.max(np.where(np.isfinite(delta), np.abs(delta), 0.), axis=1)
        scale[overflow] = np.max(np.where(present[overflow], np.abs(values[overflow]), 0.), axis=1)
        scale[scale == 0] = 1.
        delta /= scale[:, None]
        delta[overflow] = values[overflow] / scale[overflow, None] - (anchor[overflow] / scale[overflow])[:, None]
        center, _ = row_means(delta)
        deviation = np.sqrt(np.nansum(np.square(delta - center[:, None]), axis=1))
        sem = (deviation / np.sqrt(count * np.maximum(count - 1, 1))) * scale
    return mean, np.where(count >= 2, sem, np.nan), count


def _summary(frame, options, mode):
    if mode == REPLICATES:
        return _replicate_summary(frame, options[REPLICATE_COLUMNS])
    center = numeric_column(frame, options["Y"], "Y")
    if mode == SINGLE:
        return center, np.full(len(frame), np.nan), np.full(len(frame), np.nan)
    if mode == MEAN_SEM:
        sem = numeric_column(frame, options[SEM], SEM)
        size = np.full(len(frame), np.nan)
        if options.get(SIZE):
            size = numeric_column(frame, options[SIZE], SIZE)
            valid = (size >= 1) & (size <= 2**53) & (size == np.trunc(size))
            size = np.where(valid, size, np.nan)
        return center, np.where(sem >= 0, sem, np.nan), size
    sd = numeric_column(frame, options[SD], SD)
    size = numeric_column(frame, options[SIZE], SIZE)
    valid = (size >= 2) & (size <= 2**53) & (size == np.trunc(size))
    with np.errstate(all="ignore"):
        sem = np.where(valid & (sd >= 0), sd / np.sqrt(size), np.nan)
    return center, sem, np.where(valid, size, np.nan)


def _net_interval(net, weights, sem, confidence):
    contributing = weights > 0
    missing = int(np.count_nonzero(contributing & ~np.isfinite(sem)))
    se = lower = upper = np.nan
    if missing == 0:
        with np.errstate(all="ignore"):
            se = np.hypot.reduce(weights[contributing] * sem[contributing])
            half_width = -ndtri((100 - confidence) / 200) * se
            lower, upper = net - half_width, net + half_width
        if not np.isfinite(se):
            se = np.nan
        if not np.isfinite([lower, upper]).all():
            lower = upper = np.nan
    return _report({"Net area": net, "Net area standard error": se, CONFIDENCE: confidence,
                    "Net area lower limit": lower, "Net area upper limit": upper,
                    "Area observations without SEM": missing, **ASSUMPTIONS})


def ordered_x(frame, column):
    x = numeric_column(frame, column, "X")
    index = np.flatnonzero(np.isfinite(x))
    index = index[np.argsort(x[index], kind="stable")]
    x = x[index]
    if (x[1:] == x[:-1]).any():
        raise FieldError("X", "Choose distinct X values for the area calculation.")
    return x, index


def estimate(frame, options, *, order=None):
    """Report signed area and its uncertainty; a blank mean separates adjacent blocks."""
    mode, baseline, confidence = check_options(frame, options)
    summary = _summary(frame, options, mode)
    if order is None:
        order = ordered_x(frame, options["X"])
    x, index = order
    center, sem, size = (values[index] for values in summary)
    valid = np.isfinite(center)
    adjacent, = np.nonzero(valid[:-1] & valid[1:])
    if not len(adjacent):
        field = REPLICATE_COLUMNS if mode == REPLICATES else "Y"
        raise FieldError(field, "Area needs at least two consecutive observations with valid X and Y.")
    following = adjacent + 1
    with np.errstate(all="ignore"):
        differences = x[following] - x[adjacent]
        # Reuse the same sign-crossing rule as ordinary AUC.
        relative = center - baseline
        above, below = exploration.trapezoidal_areas(differences, relative[adjacent], relative[following])
        positive, negative = above.sum(), below.sum()
        net = positive - negative
    half_steps = differences / 2
    if not np.isfinite([positive, negative, net]).all() or (half_steps == 0).any():
        raise FieldError("X", "The area exceeds the numeric range. Rescale X or Y.")
    weights = np.zeros(len(x))
    weights[adjacent] += half_steps
    weights[following] += half_steps
    blocks = np.cumsum(valid & ~np.r_[False, valid[:-1]])
    points = pd.DataFrame({"X": x[valid], MEAN_RESPONSE: center[valid], "SEM": sem[valid], "N": size[valid],
                           WEIGHT: weights[valid], BLOCK: blocks[valid], SOURCE_ROW: index[valid] + 1})
    totals = {"Baseline": baseline, "Area above baseline": positive, "Area below baseline": negative,
              "Net area": net, "X min": x[adjacent[0]], "X max": x[following[-1]], "N": int(np.count_nonzero(weights))}
    interval = _net_interval(net, weights, sem, confidence) if confidence is not None else None
    return totals, interval, points
