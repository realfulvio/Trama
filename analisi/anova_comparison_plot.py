"""A native graph of the differences and intervals of a linked ANOVA result."""

import numpy as np
import pandas as pd

from .reporting import Result, _plot
from .anova_terms import COMPARISON_STRATA

METHOD = "ANOVA comparison intervals"
SOURCE_TABLE = "Multiple comparisons"
FAMILIES = "Comparison plot families"
STRATA = "Comparison plot strata"
FIELDS = ("Comparison", "Family", "Difference", "CI low", "CI high")
MAX_INTERVALS = 200


def comparison_plot(frame, options):
    if not set(FIELDS).issubset(frame.columns) or frame.empty:
        raise ValueError("The source analysis does not provide comparison intervals.")
    strata = options.get(STRATA)
    if selection := strata or options.get(FAMILIES):
        if (not isinstance(selection, (list, tuple)) or len(selection) > MAX_INTERVALS
                or any(not isinstance(name, str) for name in selection) or len(set(selection)) != len(selection)):
            raise ValueError("The source analysis does not provide comparison intervals.")
        labels = np.asarray(frame.attrs.get(COMPARISON_STRATA, ())) if strata else frame["Family"]
        if len(labels) != len(frame):
            raise ValueError("The source analysis does not provide comparison intervals.")
        groups = [frame.loc[labels == name] for name in selection]
        if any(group.empty for group in groups):
            raise ValueError("The source analysis does not provide comparison intervals.")
        frame = pd.concat(groups)
    if len(frame) > MAX_INTERVALS:
        raise ValueError("Plot up to 200 comparison intervals at once.")
    table = frame.loc[:, list(FIELDS)].copy()
    difference, low, high = table.loc[:, ["Difference", "CI low", "CI high"]].to_numpy(dtype=float).T
    valid = np.isfinite(difference) & np.isfinite(low) & np.isfinite(high) & (low <= difference) & (difference <= high)
    if not valid.all():
        raise ValueError("The source comparison intervals are undefined or invalid.")

    labels = []
    for label, family in zip(table["Comparison"], table["Family"], strict=True):
        text = str(label)
        labels.append(text if family == "All" else f"{family} · {text.removeprefix(family + ' | ')}")
    figure, axes = _plot("Comparison intervals", "Mean difference", "")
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
