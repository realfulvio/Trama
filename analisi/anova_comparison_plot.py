"""A native graph of the differences and intervals of a linked ANOVA result."""

import numpy as np
import pandas as pd

from .reporting import Result, _plot
from .anova_terms import COMPARISON_STRATA
from .field_error import FieldError
from .i18n import tr

METHOD = "ANOVA comparison intervals"
SOURCE_TABLE = "Multiple comparisons"
FAMILIES = "Comparison plot families"
STRATA = "Comparison plot strata"
LINKED_PLOT = "Add linked comparison interval graph"
FIELDS = ("Comparison", "Family", "Difference", "CI low", "CI high")
MAX_INTERVALS = 200


def _check_source(frame, required):
    if frame is None or not set(required).issubset(frame.columns) or frame.empty:
        raise ValueError(tr("anova.intervals.missing"))


def _interval_values(frame):
    if len(frame) > MAX_INTERVALS:
        raise ValueError(tr("anova.intervals.limit", count=MAX_INTERVALS))
    difference, low, high = frame.loc[:, ["Difference", "CI low", "CI high"]].to_numpy(dtype=float).T
    valid = np.isfinite(difference) & np.isfinite(low) & np.isfinite(high) & (low <= difference) & (difference <= high)
    if not valid.all():
        raise ValueError(tr("anova.intervals.invalid"))
    return difference, low, high


def check_linked_request(frame, options):
    if options.get(LINKED_PLOT) is not True:
        return
    try:
        # The result uses Comparison as its index until the linked input is materialized.
        _check_source(frame, FIELDS[1:])
        _interval_values(frame)
    except ValueError as error:
        raise FieldError(LINKED_PLOT, str(error)) from None


def comparison_plot(frame, options):
    _check_source(frame, FIELDS)
    strata = options.get(STRATA)
    if selection := strata or options.get(FAMILIES):
        if (not isinstance(selection, (list, tuple)) or len(selection) > MAX_INTERVALS
                or any(not isinstance(name, str) for name in selection) or len(set(selection)) != len(selection)):
            raise ValueError(tr("anova.intervals.missing"))
        labels = np.asarray(frame.attrs.get(COMPARISON_STRATA, ())) if strata else frame["Family"]
        if len(labels) != len(frame):
            raise ValueError(tr("anova.intervals.missing"))
        groups = [frame.loc[labels == name] for name in selection]
        if any(group.empty for group in groups):
            raise ValueError(tr("anova.intervals.missing"))
        frame = pd.concat(groups)
    difference, low, high = _interval_values(frame)
    table = frame.loc[:, list(FIELDS)].copy()

    labels = []
    for label, family in zip(table["Comparison"], table["Family"], strict=True):
        text = str(label)
        labels.append(text if family == "All" else f"{family} · {text.removeprefix(family + ' | ')}")
    figure, axes = _plot(tr("anova.intervals.title"), tr("anova.intervals.difference"), "")
    rows = np.arange(len(table))
    axes.axvline(0, color="#8998a2", linestyle="--", linewidth=1)
    axes.errorbar(difference, rows, xerr=[difference - low, high - difference], fmt="o", capsize=3)
    axes.set_yticks(rows, labels)
    for label in axes.get_yticklabels():
        label.set_parse_math(False)
    axes.invert_yaxis()
    axes._tramastat_numeric_axes = ("x",)
    axes._tramastat_categorical_axes = ("y",)
    return Result({"Comparison intervals": table}, figure)
