"""Resolve selected worksheet columns into ordered series."""
import numpy as np

from .category_graphs import _title
from .data import _worksheet_roles


def series_columns(frame, names, *, recognize_replicates):
    roles = _worksheet_roles(frame)
    if roles:
        chosen = set(names)
        groups = [[name for name in group if name in chosen] for group in roles["y"]]
        used = {name for group in groups for name in group}
        return [group for group in groups if group] + [[name] for name in names if name not in used]
    if not recognize_replicates:
        return [[name] for name in names]
    groups = {}
    for name in names:
        groups.setdefault(_title(name), []).append(name)
    return list(groups.values())


def series_labels(groups):
    labels = []
    for group in groups:
        candidate = _title(group[0]) if len(group) > 1 else group[0]
        if candidate in labels:
            candidate = group[0]
        while candidate in labels:
            candidate += " (series)"
        labels.append(candidate)
    return labels


def row_means(block):
    """Row means of the finite cells and their counts; scaled only when the plain mean overflows."""
    present = np.isfinite(block)
    count = present.sum(axis=1)
    with np.errstate(all="ignore"):
        total = np.where(present, block, 0.0).sum(axis=1)
        mean = np.where(count > 0, total / np.maximum(count, 1), np.nan)
        broken = (count > 0) & ~np.isfinite(mean)
        if broken.any():
            scale = np.abs(np.where(present[broken], block[broken], 0.0)).max(axis=1)
            scale = np.where(scale == 0, 1.0, scale)
            scaled = np.where(present[broken], block[broken] / scale[:, None], 0.0).sum(axis=1)
            mean[broken] = scaled / count[broken] * scale
    return mean, count
