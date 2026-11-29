"""Agglomerative linkage for the standard and linear-distance conventions."""

import numpy as np
from scipy.cluster.hierarchy import linkage
from scipy.spatial.distance import squareform

LINEAR_LINKAGES = ("centroid-linear", "median-linear", "ward-linear")
HEIGHT_CUT_RULE = "Height cut rule"
SUBTREE_CUT, MERGE_SEQUENCE_CUT = "Subtree below threshold", "Merge order, including threshold"
MERGE_SEQUENCE_FIRST = "Merge order, at least one merge"
HEIGHT_CUT_RULES = (SUBTREE_CUT, MERGE_SEQUENCE_CUT, MERGE_SEQUENCE_FIRST)
_RESCAN_ROWS = 32
_NONFINITE = "The linkage method produced non-finite merge distances."


def _updated_distances(method, height, left, right, left_size, right_size, other_sizes):
    if method == "ward-linear":
        total = left_size + right_size + other_sizes
        # Both incident distances are at least the global minimum. Subtract it
        # first to avoid overflowing an intermediate sum for a finite update.
        return height + ((left_size + other_sizes) / total) * (left - height) + (
            (right_size + other_sizes) / total) * (right - height)
    fraction = .5 if method == "median-linear" else left_size / (left_size + right_size)
    return fraction * left + (1 - fraction) * right - fraction * (1 - fraction) * height


def _linear_linkage(distances, method, cancel):
    """Apply Lance–Williams directly to dissimilarities rather than their squares."""
    matrix = squareform(distances)
    size = len(matrix)
    # Keep only the lower triangle. Each remaining pair is considered once,
    # in the order of its later input slot and then its earlier slot.
    for row in range(size):
        matrix[row, row:] = np.inf
    index = np.arange(size)
    neighbor = matrix.argmin(axis=1)
    nearest = matrix[index, neighbor]
    active = np.ones(size, dtype=bool)
    node_ids = index.copy()
    sizes = np.ones(size)
    tree = np.empty((size - 1, 4))
    for step in range(size - 1):
        _check_cancel(cancel)
        right = int(nearest.argmin())
        left = neighbor[right]
        height = nearest[right]
        left_size, right_size = sizes[left], sizes[right]
        first, second = sorted((node_ids[left], node_ids[right]))
        tree[step] = first, second, height, left_size + right_size

        active[left] = False
        others = index[active & (index != right)]
        later_left, earlier_left = np.maximum(others, left), np.minimum(others, left)
        later_right, earlier_right = np.maximum(others, right), np.minimum(others, right)
        with np.errstate(over="ignore", invalid="ignore"):
            updated = _updated_distances(method, height, matrix[later_left, earlier_left],
                                         matrix[later_right, earlier_right], left_size, right_size, sizes[others])
        if not np.isfinite(updated).all():
            raise ValueError(_NONFINITE)
        # Retain the later slot, which represents the last leaf in the joined cluster.
        matrix[later_right, earlier_right] = updated
        matrix[left] = matrix[:, left] = np.inf
        nearest[left] = np.inf

        # A retained slot can only be a candidate in rows after it. Rescan
        # rows that lost their nearest candidate or whose candidate moved farther away.
        candidates = np.where(others > right, updated, np.inf)
        old = neighbor[others]
        previous = nearest[others]
        improved = (candidates < previous) | ((candidates == previous) & (right < old))
        if not active[left + 1:right].any():
            # When the slots were adjacent, an equally good replacement stays
            # first among tied candidates. This also handles long runs of duplicates.
            improved |= (old == left) & (others > right) & (candidates == previous)
        nearest[others[improved]] = candidates[improved]
        neighbor[others[improved]] = right
        lost = ((old == left) | ((old == right) & (candidates > previous))) & ~improved
        rescan = np.r_[others[lost], right]
        for start in range(0, len(rescan), _RESCAN_ROWS):
            rows = rescan[start:start + _RESCAN_ROWS]
            neighbor[rows] = matrix[rows].argmin(axis=1)
            nearest[rows] = matrix[rows, neighbor[rows]]

        sizes[right] = left_size + right_size
        node_ids[right] = size + step
    return tree


def _check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        from .monte_carlo import MonteCarloCancelled

        raise MonteCarloCancelled("Calculation cancelled.")


def fit_linkage(distances, method, *, cancel=None):
    _check_cancel(cancel)
    if method in LINEAR_LINKAGES:
        return _linear_linkage(distances, method, cancel)
    return linkage(distances, method=method)


def source_order_children(tree):
    """Orient children by the last worksheet observation in each branch."""
    children = tree[:, :2].astype(int)
    n = len(children) + 1
    last = list(range(n))
    for index, (left, right) in enumerate(children):
        if last[left] > last[right]:
            children[index] = right, left
            left, right = right, left
        last.append(last[right])
    return children


def number_groups_by_merge(children, labels):
    """Number the cut branches when they first meet another group in the merge sequence."""
    groups = labels.tolist()
    numbers = {}
    for left, right in children:
        first, second = groups[left], groups[right]
        if first == second:
            groups.append(first)
            continue
        for group in (first, second):
            if group and group not in numbers:
                numbers[group] = len(numbers) + 1
        groups.append(0)  # The new branch contains more than one group.
    if not numbers:
        return np.ones(len(labels), dtype=int)
    return np.fromiter((numbers[group] for group in labels), dtype=int, count=len(labels))
