"""Topology mapping, screen-space hit-testing, and screen-only highlighting for native dendrograms.

The module is pure engine code (no Qt dependency). It never refits a tree, never mutates the
original branch ``LineCollection``, and maps each merge segment to its leaves strictly through
the topology recorded by the renderer (``children``, ``leaf_order``, and segment index order).
"""

from __future__ import annotations

from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass

import numpy as np
from matplotlib.collections import LineCollection

from .cluster_points import ClusterCells, DistanceCells, PLOT_CELLS, PLOT_POINTS, SourceColumns, SourceRows
from .hierarchical_style import describe_hierarchical_topology


HIGHLIGHT_GID = "dendrogram-branch-selection"
DEFAULT_TOLERANCE_PX = 8.0
DEFAULT_NEAR_DELTA_PX = 4.5


class ScreenOnlyLineCollection(LineCollection):
    """Temporary branch highlight that never renders in exports, layouts, or figure copies."""

    def draw(self, renderer):
        figure = self.get_figure(root=True)
        canvas = figure.canvas if figure is not None else None
        if canvas is not None and canvas.is_saving():
            return
        super().draw(renderer)

    def __deepcopy__(self, memo):
        copy = ScreenOnlyLineCollection(
            [],
            colors=self.get_colors(),
            linewidths=self.get_linewidths(),
            linestyles=self.get_linestyles(),
            zorder=self.get_zorder(),
            gid=self.get_gid(),
            label="_nolegend_",
        )
        copy.set_in_layout(False)
        copy.set_visible(False)
        memo[id(self)] = copy
        return copy


class SpanLookup:
    """O(log spans) mapping between 1-based worksheet row positions and stable row tokens."""

    def __init__(self, spans):
        self.spans = tuple(spans or ())
        self.ends: list[int] = []
        self.by_origin: dict[str, list[tuple[int, int, int]]] = {}
        offset = 0
        for origin, first, count in self.spans:
            self.ends.append(offset + count)
            self.by_origin.setdefault(origin, []).append((first, first + count, offset))
            offset += count
        self.length = offset
        self._starts_by_origin: dict[str, list[int]] = {}
        for origin, entries in self.by_origin.items():
            entries.sort(key=lambda item: item[0])
            self._starts_by_origin[origin] = [item[0] for item in entries]

    def token_at(self, row_1based: int) -> str | None:
        index = row_1based - 1
        if not (0 <= index < self.length):
            return None
        slot = bisect_right(self.ends, index)
        origin, first, _count = self.spans[slot]
        prev_end = self.ends[slot - 1] if slot else 0
        return f"{origin}:{first + (index - prev_end)}"

    def row_of(self, token: str | None) -> int | None:
        if not isinstance(token, str) or ":" not in token:
            return None
        origin, ordinal_text = token.split(":", 1)
        try:
            ordinal = int(ordinal_text)
        except ValueError:
            return None
        starts = self._starts_by_origin.get(origin)
        if not starts:
            return None
        slot = bisect_right(starts, ordinal) - 1
        if slot < 0:
            return None
        first, end, offset = self.by_origin[origin][slot]
        if first <= ordinal < end:
            return offset + (ordinal - first) + 1
        return None


@dataclass(frozen=True)
class BranchCandidate:
    """One merge node hit by a pointer click in screen coordinates."""

    axis: str  # "row" or "column"
    merge_index: int  # 0 .. n-2, matching LineCollection segment index & children[merge_index]
    node_id: int  # n + merge_index
    height: float
    leaf_count: int
    screen_distance: float


@dataclass(frozen=True)
class BranchMember:
    """One leaf belonging to a merge node, in the chart's visible order."""

    visible_position: int  # 1-based position along the displayed leaf axis
    visible_index: int  # 0-based index into leaf_order / leaf_labels / ordered source
    original_index: int  # 0-based observation index in the fitted tree
    caption: str
    cluster_id: int | None
    source_position: int | None  # 1-based worksheet row at calculation time (SourceRows)
    source_name: str | None  # column name at calculation time (SourceColumns)
    source_token: str | None  # stable row token or column uid
    duplicate_caption: bool


@dataclass(frozen=True)
class BranchInfo:
    """Full structural summary of one selected merge node."""

    axis: str
    merge_index: int
    node_id: int
    height: float
    leaf_count: int
    members: tuple[BranchMember, ...]
    crosses_cut: bool


def _resolve_tree_source(axis_key: str, axes, heatmap_axes) -> SourceRows | SourceColumns | None:
    points = getattr(axes, PLOT_POINTS, None)
    if points is not None and points.source is not None:
        return points.source
    if heatmap_axes is not None:
        cells = getattr(heatmap_axes, PLOT_CELLS, None)
        if isinstance(cells, ClusterCells):
            return cells.rows if axis_key == "row" else cells.columns
        if isinstance(cells, DistanceCells):
            return cells.observations
    return None


def _extract_segments(branches, expected_count: int) -> np.ndarray | None:
    raw = branches.get_segments()
    if len(raw) != expected_count:
        return None
    if expected_count == 0:
        return np.empty((0, 4, 2), dtype=float)
    try:
        array = np.asarray(raw, dtype=float)
    except (TypeError, ValueError):
        return None
    if array.shape != (expected_count, 4, 2) or not np.isfinite(array).all():
        return None
    return array


class DendrogramTopology:
    """Recorded correspondence between rendered segments, merge ``children``, and visible leaves."""

    def __init__(self, record: dict, source: SourceRows | SourceColumns | None = None):
        self.axis: str = record["axis"]
        self.axes = record["axes"]
        self.branches = record["branches"]
        self.distance_dimension: str = record["distance_dimension"]
        self.margin: bool = bool(record.get("margin", False))
        self.leaf_order: tuple[int, ...] = tuple(int(v) for v in record["leaf_order"])
        self.children: tuple[tuple[int, int], ...] = tuple(
            (int(left), int(right)) for left, right in record["children"]
        )
        self.leaf_labels: tuple[str, ...] = tuple(str(text) for text in record["leaf_labels"])
        cluster_ids = record.get("cluster_ids")
        self.cluster_ids: tuple[int, ...] | None = (
            None if cluster_ids is None else tuple(int(v) for v in cluster_ids)
        )
        self.source = source
        self.leaf_count: int = len(self.leaf_order)
        self.merge_count: int = len(self.children)

        if self.leaf_count < 2 or self.merge_count != self.leaf_count - 1:
            raise ValueError("Dendrogram topology requires at least two leaves and n - 1 merges.")
        if len(self.leaf_labels) != self.leaf_count:
            raise ValueError("Leaf captions do not match leaf count.")

        segments = _extract_segments(self.branches, self.merge_count)
        if segments is None:
            raise ValueError("Rendered branch segments do not match merge topology.")
        self.segments: np.ndarray = segments

        heights = record.get("merge_heights")
        if heights is not None and len(heights) == self.merge_count:
            self.merge_heights: np.ndarray = np.asarray(heights, dtype=float)
        else:
            dist_col = 0 if self.distance_dimension == "x" else 1
            self.merge_heights = np.asarray(self.segments[:, 1, dist_col], dtype=float)

        # Map original leaf index -> visible position (0 .. n-1).
        n = self.leaf_count
        self._leaf_vis = np.empty(n, dtype=int)
        for vis_idx, orig_idx in enumerate(self.leaf_order):
            self._leaf_vis[orig_idx] = vis_idx

        # Single O(n) bottom-up pass (no recursion) for subtree visible ranges and leaf counts.
        min_pos = np.empty(2 * n - 1, dtype=int)
        max_pos = np.empty(2 * n - 1, dtype=int)
        counts = np.ones(2 * n - 1, dtype=int)
        min_pos[:n] = self._leaf_vis
        max_pos[:n] = self._leaf_vis
        for idx, (left, right) in enumerate(self.children):
            node = n + idx
            min_pos[node] = min(min_pos[left], min_pos[right])
            max_pos[node] = max(max_pos[left], max_pos[right])
            counts[node] = counts[left] + counts[right]

        self._node_start = min_pos[n:]
        self._node_end = max_pos[n:] + 1
        self._node_count = counts[n:]
        self._node_contiguous = (self._node_end - self._node_start) == self._node_count

        # Precompute caption duplicate flags and stable source tokens in O(n).
        caption_counts = Counter(self.leaf_labels)
        self._duplicate_caption = tuple(caption_counts[label] > 1 for label in self.leaf_labels)
        self._labels_casefold = tuple(label.casefold() for label in self.leaf_labels)
        self._source_positions: tuple[int | None, ...]
        self._source_names: tuple[str | None, ...]
        self._source_tokens: tuple[str | None, ...]
        if isinstance(source, SourceRows) and len(source.positions) == n:
            lookup = SpanLookup(source.spans)
            positions = tuple(int(pos) for pos in source.positions)
            self._source_positions = positions
            self._source_names = (None,) * n
            self._source_tokens = tuple(lookup.token_at(pos) for pos in positions)
        elif isinstance(source, SourceColumns) and len(source.names_and_ids) == n:
            self._source_positions = (None,) * n
            self._source_names = tuple(str(name) for name, _ in source.names_and_ids)
            self._source_tokens = tuple(str(token) for _, token in source.names_and_ids)
        else:
            self._source_positions = (None,) * n
            self._source_names = (None,) * n
            self._source_tokens = (None,) * n

    @property
    def horizontal(self) -> bool:
        return self.distance_dimension == "x"

    def root_merge_index(self) -> int:
        return self.merge_count - 1

    def is_leaf_axis_reversed(self) -> bool:
        """Whether the leaf axis currently runs opposite to its natural reading order."""
        if self.horizontal:
            y0, y1 = self.axes.get_ylim()
            # Natural horizontal dendrogram order is top-to-bottom (ylim = (n, 0), so y0 > y1).
            return y0 < y1
        x0, x1 = self.axes.get_xlim()
        # Natural vertical dendrogram order is left-to-right (xlim = (0, n), so x0 < x1).
        return x0 > x1

    def leaf_indices(self, merge_index: int, *, respect_axis_flip: bool = True) -> tuple[int, ...]:
        """0-based visible indices of all leaves under ``merge_index`` in visible reading order."""
        if not (0 <= merge_index < self.merge_count):
            raise IndexError(f"Merge index {merge_index} out of range 0..{self.merge_count - 1}.")
        if self._node_contiguous[merge_index]:
            start = int(self._node_start[merge_index])
            end = int(self._node_end[merge_index])
            indices = range(start, end)
            if respect_axis_flip and self.is_leaf_axis_reversed():
                return tuple(reversed(indices))
            return tuple(indices)
        # Fallback if a custom tree is not DFS-contiguous.
        n = self.leaf_count
        found: list[int] = []
        stack = [n + merge_index]
        while stack:
            node = stack.pop()
            if node < n:
                found.append(int(self._leaf_vis[node]))
            else:
                left, right = self.children[node - n]
                stack.extend((right, left))
        found.sort(reverse=bool(respect_axis_flip and self.is_leaf_axis_reversed()))
        return tuple(found)

    def subtree_merge_indices(self, merge_index: int) -> list[int]:
        """All merge indices (0..n-2) in the subtree rooted at ``merge_index``."""
        if not (0 <= merge_index < self.merge_count):
            raise IndexError(f"Merge index {merge_index} out of range 0..{self.merge_count - 1}.")
        n = self.leaf_count
        result: list[int] = []
        stack = [n + merge_index]
        while stack:
            node = stack.pop()
            if node >= n:
                idx = node - n
                result.append(idx)
                left, right = self.children[idx]
                stack.extend((right, left))
        return result

    def subtree_segments(self, merge_index: int) -> np.ndarray:
        """All rendered U-merge segments belonging to the subtree rooted at ``merge_index``."""
        return self.segments[self.subtree_merge_indices(merge_index)]

    def member_at(self, visible_index: int, display_position: int | None = None) -> BranchMember:
        """Construct one ``BranchMember`` for ``visible_index`` in O(1)."""
        orig = self.leaf_order[visible_index]
        cluster = self.cluster_ids[orig] if self.cluster_ids is not None else None
        pos = (visible_index + 1) if display_position is None else display_position
        return BranchMember(
            visible_position=pos,
            visible_index=visible_index,
            original_index=orig,
            caption=self.leaf_labels[visible_index],
            cluster_id=cluster,
            source_position=self._source_positions[visible_index],
            source_name=self._source_names[visible_index],
            source_token=self._source_tokens[visible_index],
            duplicate_caption=self._duplicate_caption[visible_index],
        )

    def branch_info(self, merge_index: int, *, respect_axis_flip: bool = True) -> BranchInfo:
        """Structural details and ordered leaf list for ``merge_index``."""
        vis_indices = self.leaf_indices(merge_index, respect_axis_flip=respect_axis_flip)
        reversed_axis = respect_axis_flip and self.is_leaf_axis_reversed()
        n = self.leaf_count
        members = tuple(
            self.member_at(vis_idx, (n - vis_idx) if reversed_axis else (vis_idx + 1))
            for vis_idx in vis_indices
        )
        groups = {member.cluster_id for member in members if member.cluster_id is not None}
        return BranchInfo(
            axis=self.axis,
            merge_index=merge_index,
            node_id=self.leaf_count + merge_index,
            height=float(self.merge_heights[merge_index]),
            leaf_count=len(members),
            members=members,
            crosses_cut=len(groups) > 1,
        )

    def filter_visible_indices(self, visible_indices: tuple[int, ...], query: str) -> list[int]:
        """Fast case-insensitive filter over captions (and source names/row numbers)."""
        needle = query.strip().casefold()
        if not needle:
            return list(visible_indices)
        labels_cf = self._labels_casefold
        source_names = self._source_names
        source_positions = self._source_positions
        matched: list[int] = []
        for idx in visible_indices:
            if needle in labels_cf[idx]:
                matched.append(idx)
                continue
            name = source_names[idx]
            if name is not None and needle in name.casefold():
                matched.append(idx)
                continue
            pos = source_positions[idx]
            if pos is not None and needle in str(pos):
                matched.append(idx)
        return matched

    def hit_test(
        self,
        x_px: float,
        y_px: float,
        *,
        tolerance_px: float = DEFAULT_TOLERANCE_PX,
        near_delta_px: float = DEFAULT_NEAR_DELTA_PX,
    ) -> list[BranchCandidate]:
        """Return candidate merge nodes within ``tolerance_px`` of screen point ``(x_px, y_px)``.

        Candidates are filtered to those genuinely close to the nearest hit (within
        ``near_delta_px``) and ordered by ``(screen_distance, height, leaf_count, merge_index)``.
        Works for vertical/horizontal orientation, reversed/inverted axes, zoomed views, and
        zero-length branches.
        """
        if not self.axes.get_visible() or not self.branches.get_visible() or self.merge_count == 0:
            return []
        left, bottom, right, top = self.axes.bbox.extents
        if not (
            left - tolerance_px <= x_px <= right + tolerance_px
            and bottom - tolerance_px <= y_px <= top + tolerance_px
        ):
            return []

        pts = self.axes.transData.transform(self.segments.reshape(-1, 2)).reshape(self.merge_count, 4, 2)
        seg_a = pts[:, :3, :]
        seg_b = pts[:, 1:, :]
        ab = seg_b - seg_a
        ap_x = x_px - seg_a[..., 0]
        ap_y = y_px - seg_a[..., 1]
        denom = ab[..., 0] * ab[..., 0] + ab[..., 1] * ab[..., 1]
        dot = ap_x * ab[..., 0] + ap_y * ab[..., 1]
        safe_denom = np.where(denom > 0.0, denom, 1.0)
        t = np.where(denom > 0.0, np.clip(dot / safe_denom, 0.0, 1.0), 0.0)
        closest_x = seg_a[..., 0] + t * ab[..., 0]
        closest_y = seg_a[..., 1] + t * ab[..., 1]

        in_box = (
            (closest_x >= left - 1.0)
            & (closest_x <= right + 1.0)
            & (closest_y >= bottom - 1.0)
            & (closest_y <= top + 1.0)
        )
        dist = np.hypot(closest_x - x_px, closest_y - y_px)
        dist = np.where(in_box, dist, np.inf)
        node_dist = dist.min(axis=1)

        hits = np.flatnonzero(node_dist <= tolerance_px)
        if not len(hits):
            return []
        best = float(node_dist[hits].min())
        cutoff = min(tolerance_px, best + near_delta_px)
        close = [int(i) for i in hits if float(node_dist[i]) <= cutoff + 1e-9]
        close.sort(
            key=lambda i: (
                round(float(node_dist[i]), 4),
                float(self.merge_heights[i]),
                int(self._node_count[i]),
                i,
            )
        )
        return [
            BranchCandidate(
                axis=self.axis,
                merge_index=i,
                node_id=self.leaf_count + i,
                height=float(self.merge_heights[i]),
                leaf_count=int(self._node_count[i]),
                screen_distance=float(node_dist[i]),
            )
            for i in close
        ]


def has_explorable_dendrogram(figure) -> bool:
    """Whether ``figure`` contains at least one native dendrogram with at least one merge."""
    if figure is None:
        return False
    records = describe_hierarchical_topology(figure)
    for record in records.values():
        if len(record["leaf_order"]) >= 2 and len(record["children"]) == len(record["leaf_order"]) - 1:
            return True
    return False


def figure_dendrograms(figure) -> dict[str, DendrogramTopology]:
    """Build ``DendrogramTopology`` instances for every native explorable tree in ``figure``."""
    if figure is None:
        return {}
    records = describe_hierarchical_topology(figure)
    topologies: dict[str, DendrogramTopology] = {}
    for key, record in records.items():
        if len(record["leaf_order"]) < 2:
            continue
        source = _resolve_tree_source(key, record["axes"], record.get("heatmap_axes"))
        try:
            topologies[key] = DendrogramTopology(record, source=source)
        except ValueError:
            continue
    return topologies


def hit_test_figure(
    topologies: dict[str, DendrogramTopology],
    x_px: float,
    y_px: float,
    *,
    tolerance_px: float = DEFAULT_TOLERANCE_PX,
    near_delta_px: float = DEFAULT_NEAR_DELTA_PX,
) -> tuple[DendrogramTopology | None, list[BranchCandidate]]:
    """Hit-test all native dendrograms in a figure and return the closest matching tree and candidates."""
    best_topology: DendrogramTopology | None = None
    best_candidates: list[BranchCandidate] = []
    best_dist = float("inf")
    for topology in topologies.values():
        candidates = topology.hit_test(x_px, y_px, tolerance_px=tolerance_px, near_delta_px=near_delta_px)
        if candidates and candidates[0].screen_distance < best_dist:
            best_dist = candidates[0].screen_distance
            best_topology = topology
            best_candidates = candidates
    return best_topology, best_candidates
