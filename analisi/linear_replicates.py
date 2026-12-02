"""Observations used by simple regression on a replicated XY worksheet."""
import numpy as np
import pandas as pd

from .grid_headings import heading_bands, xy_source_roles
from .processing import FieldError
from .stats import _validated_columns

MODE = "Replicate handling"
INDIVIDUAL = "Fit every replicate"
MEANS = "Fit one mean per worksheet row"
SINGLE = "Fit only the selected Y column"
MODES = (INDIVIDUAL, MEANS, SINGLE)
MEMBER = "Replicate column"
SLOTS = "Possible XY observations"
WIDTH = "Y replicates per X"
MISSING = "Missing observations"


def response_groups(frame):
    """Use only the response bands of a worksheet declared to hold raw replicates."""
    kind = frame.attrs.get("table_format", "")
    if kind.casefold() != "xy with replicates":
        return {}
    names = list(frame.columns)
    bands, _ = heading_bands(frame, names, len(names), kind)
    roles = xy_source_roles(frame, kind)
    titles = {name: band[3] for name, band in zip(names, bands)}
    groups = {}
    for members in roles["y"]:
        if len(members) < 2 or not all(name in titles for name in members):
            continue
        title = titles[members[0]]
        if title in members:
            title = ", ".join(members)
        groups.update(dict.fromkeys(members, (title, members)))
    return groups


def selected_group(frame, options):
    mode = options.get(MODE, SINGLE)
    if mode == SINGLE:
        return None
    group = response_groups(frame).get(options["Y"])
    if mode not in MODES or not group or options["X"] in group[1]:
        raise FieldError(MODE, "Select a replicated Y series and a separate X column.")
    return group


def sample_counts(frame, x, members, mode, n):
    """Count potential observations in the response span of a successful fit."""
    present = frame.loc[:, list(members)].notna().any(axis=1).to_numpy()
    rows = np.flatnonzero(present)
    first = rows[0] if mode == MEANS else 0
    x_count = frame[x].iloc[first:rows[-1] + 1].count()
    width = len(members) if mode == INDIVIDUAL else 1
    slots = int(x_count) * width
    return {SLOTS: slots, WIDTH: width, MISSING: slots - n}


def observations(frame, x, y, members, mode, *, plotting=False):
    """Retain worksheet row identity even when adjacent X values are equal."""
    names = [x, *members]
    if plotting:
        data = frame[names].apply(pd.to_numeric, errors="coerce")
        values = data.to_numpy(dtype=complex, na_value=np.nan)
        values = np.where(np.isfinite(values) & np.isreal(values), values.real, np.nan)
    else:
        values = _validated_columns(frame, names).to_numpy(dtype=float)
    xs, ys = values[:, 0], values[:, 1:]
    if mode == INDIVIDUAL:
        rows, cols = np.nonzero(np.isfinite(xs[:, None]) & np.isfinite(ys))
        index = pd.MultiIndex.from_arrays([frame.index.take(rows), np.asarray(members)[cols], rows],
                                          names=["Source row", MEMBER, "Worksheet position"])
        return pd.DataFrame({x: xs[rows], y: ys[rows, cols]}, index=index)
    counts = np.isfinite(ys).sum(axis=1)
    valid = np.isfinite(xs) & (counts > 0)
    ys = ys[valid]
    # Scale within each row so that a finite mean can survive a sum above float range.
    scale = np.nanmax(np.abs(ys), axis=1)
    scaled = ys / np.where(scale == 0, 1, scale)[:, None]
    means = (np.nansum(scaled, axis=1) / counts[valid]) * scale
    return pd.DataFrame({x: xs[valid], y: means}, index=frame.index[valid])
