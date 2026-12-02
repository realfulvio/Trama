"""Joint missing-data pattern analysis, pairwise co-absence matrix, and pattern graph.

Read-only diagnostic analysis over an ordered subset of two or more worksheet columns (numeric,
categorical, boolean, or mixed). Zero, False, and non-blank text (including literal ``$``) are
observed values. Excluded worksheet cells count as missing (``1``) in pattern masks, per-variable
totals, and the symmetric pairwise co-absence matrix, while remaining distinguishable from empty
cells in the summary and source-row detail view.

Rows hidden by an active worksheet row filter (``frame.attrs["row_filter_mask"]``) stay outside the
denominator; rows that are entirely missing across the selected columns remain inside the
denominator as long as they belong to the active worksheet rows.
"""
from __future__ import annotations

import math

from matplotlib.colors import ListedColormap
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator
import numpy as np
import pandas as pd

from .field_error import FieldError
from .i18n import tr
from .reporting import Result
from .row_filter import _is_empty_mask
from .worksheet_row_identity import current_spans

METHOD = "Missing data patterns"
VARIABLES = "Variables"
ROW_ID = "Row ID"
MAX_PLOTTED = "Max plotted patterns"
GRAPH = "Graph"

OPTIONAL = "Optional"
ORDERED_COLUMNS = "Ordered missingness columns"

MIN_VARIABLES = 2
MAX_VARIABLES = 200
DEFAULT_MAX_PLOTTED = 25
MIN_PLOTTED = 1
MAX_PLOTTED_LIMIT = 500
_ID_SNAPSHOT_LIMIT = 10_000

OPTIONS = {
    VARIABLES: ORDERED_COLUMNS,
    ROW_ID: OPTIONAL,
    MAX_PLOTTED: DEFAULT_MAX_PLOTTED,
    GRAPH: True,
}
DATA_FIELDS = (VARIABLES, ROW_ID)
OPTION_FIELDS = (MAX_PLOTTED, GRAPH)

SUMMARY_SHEET = "Summary"
VARIABLES_SHEET = "By variable"
PATTERNS_SHEET = "Patterns"
COABSENCE_SHEET = "Co-absence matrix"
SHEETS = (SUMMARY_SHEET, VARIABLES_SHEET, PATTERNS_SHEET, COABSENCE_SHEET)

TAB_KEYS = {
    "Data": "missing_patterns.tab.data",
    "Options": "missing_patterns.tab.options",
}
LABEL_KEYS = {
    VARIABLES: "missing_patterns.field.variables",
    ROW_ID: "missing_patterns.field.row_id",
    MAX_PLOTTED: "missing_patterns.field.max_plotted",
    GRAPH: "missing_patterns.field.graph",
}
CHOICE_KEYS = {}
ERROR_PREFIX = "missing_patterns.error."

# High-contrast, colorblind-safe palette (Okabe-Ito inspired) with crisp grid lines.
_PRESENT_FILL = "#e8f1fa"
_MISSING_FILL = "#c94a29"
_PRESENT_MARK = "#245c8a"
_MISSING_MARK = "#ffffff"
_BAR_FILL = "#2b6cb0"
_BAR_EDGE = "#1a365d"
_INK = "#1c3345"
_MUTED_INK = "#475966"
_GRID_COLOR = "#ffffff"
_SPINE_COLOR = "#8aa0b2"


def defaults(frame: pd.DataFrame) -> dict:
    """Propose sensible defaults for a new dialog without overriding saved recipes."""
    columns = [str(name) for name in frame.columns]
    proposal: dict = {MAX_PLOTTED: DEFAULT_MAX_PLOTTED, GRAPH: True}
    if len(columns) >= 3:
        first = columns[0]
        series = frame[first]
        if not isinstance(series, pd.DataFrame) and not pd.api.types.is_numeric_dtype(series):
            empty = _column_empty_mask(series)
            if not empty.any():
                values = series.astype(str)
                if values.nunique(dropna=False) == len(frame):
                    proposal[ROW_ID] = first
                    proposal[VARIABLES] = columns[1:]
                    return proposal
    proposal[ROW_ID] = None
    proposal[VARIABLES] = columns
    return proposal


def _column_empty_mask(series: pd.Series) -> np.ndarray:
    """Vectorized missing-cell mask matching Trama's worksheet semantics.

    Zero, False, and any non-blank string (including ``$``) are observed (False).
    Empty strings / whitespace-only strings, None, NaN, pd.NA, pd.NaT, and non-finite floats are missing (True).
    """
    dtype = series.dtype
    if isinstance(dtype, pd.CategoricalDtype):
        na_mask = series.isna().to_numpy(dtype=bool, na_value=True)
        if len(series) == 0:
            return na_mask
        # Check whether any category itself is blank text
        blank_cats = [
            cat for cat in series.cat.categories
            if isinstance(cat, str) and not cat.strip()
        ]
        if blank_cats:
            return na_mask | series.isin(blank_cats).to_numpy(dtype=bool, na_value=False)
        return na_mask
    if isinstance(dtype, pd.StringDtype):
        na_mask = series.isna().to_numpy(dtype=bool, na_value=True)
        blank_mask = series.str.strip().eq("").to_numpy(dtype=bool, na_value=False)
        return na_mask | blank_mask
    if pd.api.types.is_float_dtype(dtype):
        arr = series.to_numpy(dtype=float, na_value=np.nan)
        return ~np.isfinite(arr)
    return _is_empty_mask(series)


def _validate_options(frame: pd.DataFrame, options: dict) -> tuple[list[str], str | None, int, bool]:
    raw_vars = options.get(VARIABLES)
    if raw_vars is None:
        raw_vars = []
    if isinstance(raw_vars, str):
        raw_vars = [raw_vars]
    if not isinstance(raw_vars, (list, tuple)):
        raise FieldError(VARIABLES, "Choose distinct existing columns.")
    variables = list(raw_vars)
    seen: set[str] = set()
    for name in variables:
        if not isinstance(name, str) or name not in frame.columns:
            raise FieldError(VARIABLES, f'Column "{name}" is not in the worksheet.')
        if isinstance(frame[name], pd.DataFrame):
            raise FieldError(VARIABLES, f'Worksheet column names must be unique: "{name}" appears more than once.')
        if name in seen:
            raise FieldError(VARIABLES, f'Column "{name}" is selected more than once.')
        seen.add(name)
    if len(variables) < MIN_VARIABLES:
        raise FieldError(VARIABLES, "Choose at least two columns.")
    if len(variables) > MAX_VARIABLES:
        raise FieldError(VARIABLES, f"Choose at most {MAX_VARIABLES} columns.")

    row_id = options.get(ROW_ID)
    if row_id == "":
        row_id = None
    if row_id is not None:
        if not isinstance(row_id, str) or row_id not in frame.columns:
            raise FieldError(ROW_ID, f'Row identifier "{row_id}" is not in the worksheet.')
        if isinstance(frame[row_id], pd.DataFrame):
            raise FieldError(ROW_ID, f'Worksheet column names must be unique: "{row_id}" appears more than once.')

    raw_limit = options.get(MAX_PLOTTED, DEFAULT_MAX_PLOTTED)
    if isinstance(raw_limit, (bool, np.bool_)) or not isinstance(raw_limit, (int, np.integer)):
        raise FieldError(
            MAX_PLOTTED,
            f"Maximum patterns in graph must be an integer between {MIN_PLOTTED} and {MAX_PLOTTED_LIMIT}.",
        )
    max_plotted = int(raw_limit)
    if not (MIN_PLOTTED <= max_plotted <= MAX_PLOTTED_LIMIT):
        raise FieldError(
            MAX_PLOTTED,
            f"Maximum patterns in graph must be an integer between {MIN_PLOTTED} and {MAX_PLOTTED_LIMIT}.",
        )

    raw_graph = options.get(GRAPH, True)
    if not isinstance(raw_graph, (bool, np.bool_)):
        raise FieldError(GRAPH, "Graph option must be on or off.")
    show_graph = bool(raw_graph)

    return variables, row_id, max_plotted, show_graph


def _format_bitmasks_uint64(codes: np.ndarray, k: int) -> list[str]:
    """Format uint64 bit-packed codes into fixed-width ``k``-bit ``'0'``/``'1'`` strings."""
    return [f"{int(code):0{k}b}" for code in codes]


def _format_bitmasks_bytes(packed_rows: np.ndarray, k: int) -> list[str]:
    """Unpack big-endian ``np.packbits`` rows into fixed-width ``k``-bit strings."""
    if len(packed_rows) == 0:
        return []
    bits = np.unpackbits(packed_rows, axis=1)[:, :k]
    chars = np.where(bits, ord("1"), ord("0")).astype(np.uint8)
    return [row.tobytes().decode("ascii") for row in chars]


def _build_pattern_figure(
    variables: list[str],
    patterns: list[str],
    counts: np.ndarray,
    percents: np.ndarray,
    n_included: int,
    max_plotted: int,
    *,
    meta: dict,
) -> Figure:
    """Build an accessible, O(1)-artist pattern matrix + frequency bar chart.

    Never creates one Matplotlib artist per source row or per source cell: draws at most
    ``max_plotted`` distinct pattern rows using a single ``imshow`` plus two vectorized
    marker scatter layers and one ``barh`` container.
    """
    k = len(variables)
    total_patterns = len(patterns)
    plotted = min(total_patterns, max_plotted)
    omitted = total_patterns - plotted

    fig_w = max(7.0, min(14.0, 2.8 + 0.55 * k + 3.0))
    fig_h = max(4.6, min(11.5, 2.5 + 0.38 * max(plotted, 1)))
    figure = Figure(figsize=(fig_w, fig_h), dpi=100)
    figure.patch.set_facecolor("#ffffff")

    title_text = tr("missing_patterns.graph.title")

    if n_included == 0 or plotted == 0:
        ax = figure.add_subplot(111)
        ax.set_axis_off()
        ax.text(
            0.5,
            0.55,
            title_text,
            ha="center",
            va="center",
            fontsize=12,
            fontweight="bold",
            color=_INK,
            parse_math=False,
        )
        ax.text(
            0.5,
            0.40,
            tr("missing_patterns.graph.empty"),
            ha="center",
            va="center",
            fontsize=10,
            color=_MUTED_INK,
            parse_math=False,
        )
        figure._trama_missing_data = meta
        return figure

    # Build plotted binary matrix (plotted x k), uint8: 0 = present, 1 = missing
    top_patterns = patterns[:plotted]
    top_counts = counts[:plotted]
    top_percents = percents[:plotted]

    grid = np.frombuffer("".join(top_patterns).encode("ascii"), dtype=np.uint8).reshape(plotted, k) - ord("0")

    gs = figure.add_gridspec(1, 2, width_ratios=[max(2.2, 0.52 * k), 2.1], wspace=0.08)
    ax_mat = figure.add_subplot(gs[0, 0])
    ax_bar = figure.add_subplot(gs[0, 1], sharey=ax_mat)

    cmap = ListedColormap([_PRESENT_FILL, _MISSING_FILL])
    ax_mat.imshow(grid, cmap=cmap, vmin=0, vmax=1, aspect="auto", interpolation="nearest")

    # Accessible second visual encoding: distinct marker symbols for present (o) vs missing (x)
    ys_m, xs_m = np.nonzero(grid == 1)
    ys_p, xs_p = np.nonzero(grid == 0)
    marker_size = max(14.0, min(46.0, 260.0 / max(plotted, k)))
    if len(xs_p):
        ax_mat.scatter(
            xs_p, ys_p,
            marker="o", s=marker_size * 0.65,
            facecolors="none", edgecolors=_PRESENT_MARK, linewidths=1.1,
            zorder=3,
        )
    if len(xs_m):
        ax_mat.scatter(
            xs_m, ys_m,
            marker="x", s=marker_size * 0.9,
            c=_MISSING_MARK, linewidths=1.4,
            zorder=3,
        )

    # Crisp cell separators using minor grid lines (zero per-cell patch objects!)
    ax_mat.set_xticks(np.arange(k))
    ax_mat.set_xticklabels(
        variables,
        rotation=35 if k > 6 or any(len(v) > 8 for v in variables) else 0,
        ha="right" if k > 6 or any(len(v) > 8 for v in variables) else "center",
        fontsize=9,
        color=_INK,
        parse_math=False,
    )
    ax_mat.xaxis.tick_bottom()
    ax_mat.set_xticks(np.arange(-0.5, k, 1), minor=True)
    ax_mat.set_yticks(np.arange(plotted))
    row_labels = [
        mask if len(mask) <= 16 else f"#{idx + 1} ({mask[:12]}…)"
        for idx, mask in enumerate(top_patterns)
    ]
    ax_mat.set_yticklabels(row_labels, fontsize=8.5, family="monospace", color=_INK, parse_math=False)
    ax_mat.set_yticks(np.arange(-0.5, plotted, 1), minor=True)
    ax_mat.grid(which="minor", color=_GRID_COLOR, linestyle="-", linewidth=1.2)
    ax_mat.tick_params(which="minor", bottom=False, left=False, top=False)
    ax_mat.tick_params(which="major", length=0, pad=4)
    ax_mat.set_xlim(-0.5, k - 0.5)
    ax_mat.set_ylim(plotted - 0.5, -0.5)
    ax_mat.set_ylabel(tr("missing_patterns.graph.pattern_axis"), fontsize=9, color=_INK, parse_math=False)
    for spine in ax_mat.spines.values():
        spine.set_color(_SPINE_COLOR)
        spine.set_linewidth(0.8)

    # Right horizontal count bars
    y_pos = np.arange(plotted)
    ax_bar.barh(y_pos, top_counts, height=0.68, color=_BAR_FILL, edgecolor=_BAR_EDGE, linewidth=0.6)
    max_count = int(top_counts.max()) if len(top_counts) else 1
    ax_bar.set_xlim(0, max_count * 1.48 if max_count > 0 else 1.0)
    ax_bar.xaxis.set_major_locator(MaxNLocator(integer=True, nbins=5))
    ax_bar.tick_params(axis="y", left=False, labelleft=False)
    ax_bar.tick_params(axis="x", labelsize=8.5, colors=_INK)
    ax_bar.set_xlabel(tr("missing_patterns.graph.count_axis"), fontsize=9, color=_INK, parse_math=False)
    ax_bar.spines["top"].set_visible(False)
    ax_bar.spines["right"].set_visible(False)
    ax_bar.spines["left"].set_color(_SPINE_COLOR)
    ax_bar.spines["bottom"].set_color(_SPINE_COLOR)
    ax_bar.grid(axis="x", linestyle=":", linewidth=0.6, color="#d0dbe4")
    ax_bar.set_axisbelow(True)

    pad = max_count * 0.025
    for idx, (cnt, pct) in enumerate(zip(top_counts, top_percents)):
        label = f"{int(cnt):,} ({pct:.1f}%)" if math.isfinite(float(pct)) else f"{int(cnt):,}"
        ax_bar.text(
            int(cnt) + pad, idx, label,
            va="center", ha="left", fontsize=8, color=_INK, parse_math=False,
        )

    # Legend with both color fill and accessible symbol
    legend_handles = [
        Line2D(
            [0], [0], marker="o", linestyle="None", markersize=7,
            markerfacecolor=_PRESENT_FILL, markeredgecolor=_PRESENT_MARK, markeredgewidth=1.2,
            label=tr("missing_patterns.graph.legend_present"),
        ),
        Line2D(
            [0], [0], marker="s", linestyle="None", markersize=8,
            markerfacecolor=_MISSING_FILL, markeredgecolor=_MISSING_FILL,
            label=tr("missing_patterns.graph.legend_missing"),
        ),
    ]
    subtitle = tr(
        "missing_patterns.graph.subtitle",
        n=n_included,
        shown=plotted,
        total=total_patterns,
    )
    if omitted > 0:
        subtitle += "\n" + tr(
            "missing_patterns.graph.omitted",
            omitted=omitted,
            limit=max_plotted,
        )
    elif total_patterns == 1 and top_patterns[0] == "0" * k:
        subtitle += " · " + tr("missing_patterns.graph.no_missing_note")
    elif total_patterns == 1 and top_patterns[0] == "1" * k:
        subtitle += " · " + tr("missing_patterns.graph.all_missing_note")

    figure.suptitle(title_text, fontsize=11.5, fontweight="bold", color=_INK, y=0.975, parse_math=False)
    figure.text(0.5, 0.905 if omitted == 0 else 0.895, subtitle, ha="center", va="top",
                fontsize=8.5, color=_MUTED_INK, parse_math=False)
    figure.legend(
        handles=legend_handles,
        loc="upper center",
        ncol=2,
        frameon=False,
        fontsize=8.5,
        bbox_to_anchor=(0.5, 0.845 if omitted == 0 else 0.805),
    )
    top_margin = 0.74 if omitted > 0 else 0.78
    bottom_margin = 0.22 if (k > 6 or any(len(v) > 8 for v in variables)) else 0.14
    figure.subplots_adjust(left=0.16, right=0.96, top=top_margin, bottom=bottom_margin)
    figure._trama_missing_data = meta
    return figure


def missing_data_patterns(frame: pd.DataFrame, options: dict) -> Result:
    """Compute joint missing-data patterns, per-variable summaries, co-absence matrix, and linked graph."""
    variables, row_id, max_plotted, show_graph = _validate_options(frame, options)
    k = len(variables)
    n_total = len(frame)

    # Row filter mask (optional, passed by Classica Qt when a worksheet row filter is active)
    raw_filter_mask = frame.attrs.get("row_filter_mask")
    row_filter_active = False
    if raw_filter_mask is not None:
        mask_arr = np.asarray(raw_filter_mask, dtype=bool)
        if mask_arr.ndim == 1 and len(mask_arr) == n_total:
            included_positions = np.flatnonzero(mask_arr).astype(np.int32)
            row_filter_active = True
        else:
            included_positions = np.arange(n_total, dtype=np.int32)
    else:
        included_positions = np.arange(n_total, dtype=np.int32)

    n_included = int(len(included_positions))
    n_filtered_out = n_total - n_included

    # Excluded cells captured by Dataset.frame(mask_excluded=True)
    raw_excluded = frame.attrs.get("excluded_cells") or ()
    var_to_idx = {name: idx for idx, name in enumerate(variables)}

    # Build binary missing matrix M (n_included x k) and excluded matrix E (n_included x k)
    M = np.zeros((n_included, k), dtype=np.uint8)
    E = np.zeros((n_included, k), dtype=np.uint8)

    if n_included > 0:
        pos_to_inc = None
        if raw_excluded:
            pos_to_inc = np.full(n_total, -1, dtype=np.int32)
            pos_to_inc[included_positions] = np.arange(n_included, dtype=np.int32)

        for col_idx, name in enumerate(variables):
            full_empty = _column_empty_mask(frame[name])
            M[:, col_idx] = full_empty[included_positions].astype(np.uint8)

        excluded_by_pos: dict[int, list[int]] = {}
        if raw_excluded and pos_to_inc is not None:
            for r_pos, c_name in raw_excluded:
                col_idx = var_to_idx.get(c_name)
                if col_idx is not None and 0 <= r_pos < n_total:
                    inc_idx = int(pos_to_inc[r_pos])
                    if inc_idx >= 0:
                        E[inc_idx, col_idx] = 1
                        M[inc_idx, col_idx] = 1
                        excluded_by_pos.setdefault(int(r_pos), []).append(col_idx)
        excluded_sparse = {pos: tuple(sorted(set(cols))) for pos, cols in excluded_by_pos.items()}
    else:
        excluded_sparse = {}

    # Empty vs Excluded per cell (an excluded cell is counted as Excluded, not Empty, so Empty + Excluded == Missing)
    empty_only = M & (1 - E)

    # Per-variable counts
    missing_per_var = M.sum(axis=0, dtype=np.int64)
    excluded_per_var = E.sum(axis=0, dtype=np.int64)
    empty_per_var = empty_only.sum(axis=0, dtype=np.int64)
    present_per_var = n_included - missing_per_var

    # Symmetric k x k co-absence matrix (diagonal == missing_per_var)
    if n_included > 0:
        m_f = M.astype(np.float64)
        coabsence = np.rint(m_f.T @ m_f).astype(np.int64)
    else:
        coabsence = np.zeros((k, k), dtype=np.int64)

    # Row-level summary counts
    if n_included > 0:
        row_missing_counts = M.sum(axis=1, dtype=np.int32)
        n_complete = int(np.count_nonzero(row_missing_counts == 0))
        n_all_missing = int(np.count_nonzero(row_missing_counts == k))
        n_partial = n_included - n_complete - n_all_missing
        row_has_excluded = E.any(axis=1)
    else:
        n_complete = n_partial = n_all_missing = 0
        row_has_excluded = np.zeros(0, dtype=bool)

    # Group patterns vectorized: sort by frequency desc, then mask lexicographically asc
    if n_included > 0:
        if k <= 63:
            weights = np.uint64(1) << np.arange(k - 1, -1, -1, dtype=np.uint64)
            codes = (M.astype(np.uint64) * weights).sum(axis=1, dtype=np.uint64)
            uniq_codes, inv, counts_raw = np.unique(codes, return_inverse=True, return_counts=True)
            # uniq_codes is already ascending == lexicographical ascending of bitmasks!
            order = np.lexsort((np.arange(len(uniq_codes), dtype=np.int64), -counts_raw))
            sorted_counts = counts_raw[order].astype(np.int64)
            pattern_masks = _format_bitmasks_uint64(uniq_codes[order], k)
        else:
            packed = np.packbits(M, axis=1)
            nbytes = packed.shape[1]
            packed_contig = np.ascontiguousarray(packed)
            view = packed_contig.view(np.dtype((np.void, nbytes))).ravel()
            uniq_view, inv, counts_raw = np.unique(view, return_inverse=True, return_counts=True)
            # Bytewise big-endian order == lexicographical ascending of bitmasks!
            order = np.lexsort((np.arange(len(uniq_view), dtype=np.int64), -counts_raw))
            sorted_counts = counts_raw[order].astype(np.int64)
            uniq_bytes = uniq_view[order].view(np.uint8).reshape(len(order), nbytes)
            pattern_masks = _format_bitmasks_bytes(uniq_bytes, k)

        # Map original unique group index -> sorted rank 0..P-1
        rank_of_uniq = np.empty(len(order), dtype=np.int32)
        rank_of_uniq[order] = np.arange(len(order), dtype=np.int32)
        row_pattern_ranks = rank_of_uniq[inv]

        # CSR index of included rows grouped by pattern rank (preserving worksheet row order inside each pattern)
        row_order = np.argsort(row_pattern_ranks, kind="mergesort").astype(np.int32)
        pattern_offsets = np.zeros(len(sorted_counts) + 1, dtype=np.int64)
        np.cumsum(sorted_counts, out=pattern_offsets[1:])

        # Count rows with excluded cells per pattern
        excl_per_pattern = np.bincount(
            row_pattern_ranks,
            weights=row_has_excluded.astype(np.int64),
            minlength=len(sorted_counts),
        ).astype(np.int64)
    else:
        pattern_masks = []
        sorted_counts = np.zeros(0, dtype=np.int64)
        row_order = np.zeros(0, dtype=np.int32)
        pattern_offsets = np.zeros(1, dtype=np.int64)
        excl_per_pattern = np.zeros(0, dtype=np.int64)

    n_patterns = len(pattern_masks)
    plotted_count = min(n_patterns, max_plotted) if show_graph else 0
    omitted_count = max(0, n_patterns - plotted_count) if show_graph else 0

    if n_included > 0:
        pattern_percents = (sorted_counts.astype(np.float64) * 100.0) / float(n_included)
        cum_counts = np.cumsum(sorted_counts, dtype=np.int64)
        pattern_cum_percents = (cum_counts.astype(np.float64) * 100.0) / float(n_included)
    else:
        pattern_percents = np.zeros(0, dtype=np.float64)
        pattern_cum_percents = np.zeros(0, dtype=np.float64)

    # Sheet 1: Summary
    total_cells = n_included * k
    total_missing_cells = int(missing_per_var.sum())
    total_empty_cells = int(empty_per_var.sum())
    total_excluded_cells = int(excluded_per_var.sum())

    def _pct(num: int, den: int) -> float:
        return (100.0 * num / den) if den > 0 else np.nan

    summary_rows = [
        ("Included rows (N)", n_included, _pct(n_included, n_included)),
        ("Complete rows", n_complete, _pct(n_complete, n_included)),
        ("Partial rows", n_partial, _pct(n_partial, n_included)),
        ("All-missing rows", n_all_missing, _pct(n_all_missing, n_included)),
        ("Filtered-out rows", n_filtered_out, _pct(n_filtered_out, n_total) if n_filtered_out else np.nan),
        ("Analyzed variables", k, np.nan),
        ("Distinct patterns", n_patterns, np.nan),
        ("Missing cells (total)", total_missing_cells, _pct(total_missing_cells, total_cells)),
        ("Empty cells", total_empty_cells, _pct(total_empty_cells, total_cells)),
        ("Excluded cells", total_excluded_cells, _pct(total_excluded_cells, total_cells)),
        ("Plotted patterns", plotted_count, np.nan),
        ("Patterns omitted from graph", omitted_count, np.nan),
    ]
    summary_df = pd.DataFrame(summary_rows, columns=["Metric", "Count", "Percent (%)"])

    # Sheet 2: By variable
    if n_included > 0:
        var_missing_pct = (missing_per_var.astype(np.float64) * 100.0) / float(n_included)
        var_present_pct = (present_per_var.astype(np.float64) * 100.0) / float(n_included)
    else:
        var_missing_pct = np.full(k, np.nan, dtype=np.float64)
        var_present_pct = np.full(k, np.nan, dtype=np.float64)

    variables_df = pd.DataFrame({
        "Variable": variables,
        "Present N": present_per_var.astype(np.int64),
        "Missing N": missing_per_var.astype(np.int64),
        "Empty N": empty_per_var.astype(np.int64),
        "Excluded N": excluded_per_var.astype(np.int64),
        "Missing (%)": var_missing_pct,
        "Present (%)": var_present_pct,
    })

    # Sheet 3: Patterns (ALL patterns, never truncated)
    missing_vars_per_pattern = [mask.count("1") for mask in pattern_masks]
    in_graph_flags = [
        "Yes" if (show_graph and idx < plotted_count) else "No"
        for idx in range(n_patterns)
    ]
    patterns_df = pd.DataFrame({
        "Pattern": pd.Series(pattern_masks, dtype=object),
        "Missing variables": np.asarray(missing_vars_per_pattern, dtype=np.int64),
        "Frequency": sorted_counts.astype(np.int64),
        "Percent (%)": pattern_percents,
        "Cumulative (%)": pattern_cum_percents,
        "Rows with excluded": excl_per_pattern.astype(np.int64),
        "In graph": pd.Series(in_graph_flags, dtype=object),
    })

    # Sheet 4: Symmetric Co-absence matrix (index & columns = variables in chosen order)
    coabsence_df = pd.DataFrame(coabsence, index=variables, columns=variables)
    coabsence_df.index.name = "Variable"

    # Compact, pickleable metadata for source-row detail inspection (no per-cell objects!)
    row_id_snapshot = None
    if row_id is not None and 0 < n_included <= _ID_SNAPSHOT_LIMIT:
        id_col = frame[row_id]
        row_id_snapshot = tuple(
            "" if pd.isna(val) else str(val)
            for val in id_col.iloc[included_positions].tolist()
        )

    meta = {
        "variables": tuple(variables),
        "row_id_column": row_id,
        "n_total_source": n_total,
        "n_included": n_included,
        "n_filtered_out": n_filtered_out,
        "row_filter_active": row_filter_active,
        "source_row_spans": current_spans(frame),
        "source_dataset_uid": frame.attrs.get("dataset_uid"),
        "included_source_positions": included_positions,
        "row_order": row_order,
        "pattern_offsets": pattern_offsets,
        "patterns": tuple(pattern_masks),
        "counts": sorted_counts,
        "percents": pattern_percents,
        "excl_per_pattern": excl_per_pattern,
        "excluded_by_pos": excluded_sparse,
        "row_id_snapshot": row_id_snapshot,
        "max_plotted": max_plotted,
        "plotted_count": plotted_count,
        "omitted_count": omitted_count,
    }
    patterns_df.attrs["missing_patterns_meta"] = meta

    figure = (
        _build_pattern_figure(
            variables,
            pattern_masks,
            sorted_counts,
            pattern_percents,
            n_included,
            max_plotted,
            meta=meta,
        )
        if show_graph
        else None
    )

    notices: list[str] = []
    if row_filter_active:
        if n_included == 0:
            notices.append(tr("missing_patterns.notice.empty_after_filter", total=n_total))
        else:
            notices.append(
                tr(
                    "missing_patterns.notice.filtered",
                    included=n_included,
                    total=n_total,
                    filtered=n_filtered_out,
                )
            )
    if show_graph and omitted_count > 0:
        notices.append(
            tr(
                "missing_patterns.notice.omitted",
                shown=plotted_count,
                total=n_patterns,
                omitted=omitted_count,
                limit=max_plotted,
            )
        )

    tables = {
        SUMMARY_SHEET: summary_df,
        VARIABLES_SHEET: variables_df,
        PATTERNS_SHEET: patterns_df,
        COABSENCE_SHEET: coabsence_df,
    }
    return Result(tables, figure, notices=notices)
