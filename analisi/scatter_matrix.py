"""Scatter matrix figure builder, options, deterministic sampling, and panel zoom data."""
from __future__ import annotations

import math

from matplotlib.collections import PolyCollection
from matplotlib.figure import Figure
from matplotlib.ticker import AutoLocator
import numpy as np

from .field_error import FieldError
from .i18n import active_language

GRAPH_FIELD = "Graph"
GRAPH_HEATMAP = "R² heat map"
GRAPH_SCATTER = "Scatter matrix"
GRAPH_NONE = "None"
GRAPHS = (GRAPH_HEATMAP, GRAPH_SCATTER, GRAPH_NONE)

SCATTER_MAX_VARIABLES = 8
MAX_SCATTER_POINTS = 2500
MAX_ZOOM_POINTS = 10000

LABEL_KEYS = {
    GRAPH_FIELD: "scatter_matrix.field.graph",
}
CHOICE_KEYS = {
    GRAPH_HEATMAP: "scatter_matrix.choice.heatmap",
    GRAPH_SCATTER: "scatter_matrix.choice.scatter",
    GRAPH_NONE: "scatter_matrix.choice.none",
}

EN = {
    "scatter_matrix.field.graph": "Graph",
    "scatter_matrix.choice.heatmap": "R² heat map",
    "scatter_matrix.choice.scatter": "Scatter matrix",
    "scatter_matrix.choice.none": "None",
    "scatter_matrix.error.variables_limit": (
        "Scatter matrix supports 2 to {limit} variables (currently {count}). "
        "Select at most {limit} variables or switch the Graph option to R² heat map."
    ),
    "scatter_matrix.error.graph": "Choose a valid Graph display option.",
}

IT = {
    "scatter_matrix.field.graph": "Grafico",
    "scatter_matrix.choice.heatmap": "Mappa di calore di R²",
    "scatter_matrix.choice.scatter": "Matrice di dispersione",
    "scatter_matrix.choice.none": "Nessuno",
    "scatter_matrix.error.variables_limit": (
        "La matrice di dispersione supporta da 2 a {limit} variabili (attualmente {count}). "
        "Seleziona al massimo {limit} variabili oppure imposta il grafico su Mappa di calore di R²."
    ),
    "scatter_matrix.error.graph": "Scegli un'opzione valida per il grafico.",
}

_UI_TEXT = {
    "no_pairs": ("No valid pairs", "Nessuna coppia valida"),
    "too_few_pairs": ("N < 3", "N < 3"),
    "zero_variance": ("Zero variance\n(not estimable)", "Varianza nulla\n(non stimabile)"),
    "constant": ("Constant", "Costante"),
    "count_axis": ("Count", "Frequenza"),
    "sampled_note": (
        "Showing up to {cap:,} deterministically sampled points per scatter panel; N and coefficients use all observations.",
        "Mostrati fino a {cap:,} punti campionati in modo deterministico per pannello; N e coefficienti usano tutte le osservazioni.",
    ),
    "zoom_action": ("Zoom panel…", "Ingrandisci pannello…"),
    "zoom_pair_label": ("Variable pair", "Coppia di variabili"),
    "zoom_title": ("Scatter panel · {y} vs {x}", "Pannello dispersione · {y} su {x}"),
    "zoom_prev": ("Previous", "Precedente"),
    "zoom_next": ("Next", "Successivo"),
    "zoom_close": ("Close", "Chiudi"),
    "zoom_stats_ok": (
        "{policy} · {metric} = {coef} · N = {n:,}",
        "{policy} · {metric} = {coef} · N = {n:,}",
    ),
    "zoom_stats_na": (
        "{policy} · {metric} = — ({reason}) · N = {n:,}",
        "{policy} · {metric} = — ({reason}) · N = {n:,}",
    ),
    "zoom_sampled": (
        "Plotted {plotted:,} of {n:,} points (N and {metric} computed on all {n:,}).",
        "Tracciati {plotted:,} punti su {n:,} (N e {metric} calcolati su tutti i {n:,}).",
    ),
    "policy.pairwise": ("Pairwise complete", "A coppie complete"),
    "policy.listwise": ("Listwise complete", "Solo casi completi"),
}

_INK = "#1c3345"
_SUBTLE_INK = "#475966"
_POINT_FILL = "#2866ae"
_POINT_EDGE = "#133b6b"
_HIST_FILL = "#8db6e0"
_HIST_EDGE = "#1c4b7a"
_GRID_COLOR = "#c7d3de"
_UPPER_POS_BG = "#edf4fc"
_UPPER_NEG_BG = "#fcf1ef"
_UPPER_NEUT_BG = "#f4f6f8"
_SPINE_COLOR = "#7f92a1"


def scatter_text(key: str, **values) -> str:
    """Return localized EN/IT text for scatter matrix rendering and detail zoom UI."""
    english, italian = _UI_TEXT[key]
    text = italian if active_language() == "it" else english
    return text.format(**values) if values else text


def selected_graph(options) -> str:
    """Resolve active correlation matrix figure choice with legacy ``R² heat map`` support."""
    if GRAPH_FIELD in options:
        choice = options[GRAPH_FIELD]
        if choice not in GRAPHS:
            raise FieldError(GRAPH_FIELD, scatter_text_error("scatter_matrix.error.graph"))
        return choice
    if options.get("Scatter matrix", False):
        return GRAPH_SCATTER
    return GRAPH_HEATMAP if options.get("R² heat map", True) else GRAPH_NONE


def scatter_text_error(key: str, **values) -> str:
    table = IT if active_language() == "it" else EN
    template = table.get(key, EN.get(key, key))
    return template.format(**values) if values else template


def validate_scatter_variables(names) -> None:
    """Enforce the 2..8 variable bound when Scatter matrix is selected."""
    if len(names) > SCATTER_MAX_VARIABLES:
        raise FieldError(
            "Variables",
            scatter_text_error("scatter_matrix.error.variables_limit", limit=SCATTER_MAX_VARIABLES, count=len(names)),
        )


def variable_limits(matrix: np.ndarray, finite: np.ndarray) -> list[tuple[float, float]]:
    """Compute shared compatible (min, max) limits per variable under the active missingness matrix."""
    limits = []
    for col in range(matrix.shape[1]):
        vals = matrix[finite[:, col], col]
        if not len(vals):
            limits.append((-1.0, 1.0))
            continue
        vmin = float(vals.min())
        vmax = float(vals.max())
        if vmin == vmax:
            pad = max(0.5, abs(vmin) * 0.05)
        else:
            pad = (vmax - vmin) * 0.06
        limits.append((vmin - pad, vmax + pad))
    return limits


def deterministic_sample_indices(x: np.ndarray, y: np.ndarray, max_points: int, seed: int) -> np.ndarray | None:
    """Return deterministic index subset preserving range extremes, or None if no sampling is needed."""
    n = len(x)
    if n <= max_points:
        return None
    extrema = np.unique([np.argmin(x), np.argmax(x), np.argmin(y), np.argmax(y)])
    rng = np.random.default_rng(seed)
    pool = rng.choice(n, size=min(n, max_points + len(extrema)), replace=False)
    ordinary = pool[~np.isin(pool, extrema)]
    remaining = max(0, max_points - len(extrema))
    return np.sort(np.concatenate((extrema, ordinary[:remaining])))


def format_coefficient(value: float, metric: str, decimals: int = 3) -> str:
    """Format signed correlation coefficient (ASCII minus for legibility) or dash if NaN."""
    if not math.isfinite(value):
        return f"{metric} = —"
    val = 0.0 if abs(value) < 0.5 * (10 ** (-decimals)) else float(value)
    if val == 0.0:
        return f"{metric} = {0.0:+.{decimals}f}".replace("+", "")
    return f"{metric} = {val:+.{decimals}f}"


def _metric_symbol(method: str) -> str:
    return "ρ" if method == "Spearman" else "r"


def _panel_reason(n: int, coef: float) -> str:
    if n == 0:
        return "no_pairs"
    if not math.isfinite(coef):
        return "too_few_pairs" if n < 3 else "zero_variance"
    return "ok"


def _apply_scatter_style(primary_axes) -> None:
    """Keep scatter matrix multi-panel styling coherent when edited in Inspector/Format Graph."""
    figure = primary_axes.figure
    style = getattr(primary_axes, "_tramastat_style", None) or {}
    meta = getattr(figure, "_trama_scatter_data", None)
    if not meta:
        return

    # Route Inspector title onto figure suptitle instead of squeezing cell (0, 0).
    defaults = getattr(primary_axes, "_tramastat_defaults", None)
    default_title = defaults["texts"][0][1] if defaults and defaults.get("texts") else ""
    custom_title = style.get("title")
    primary_axes.set_title("")
    sup = getattr(figure, "_trama_scatter_suptitle", None)
    if custom_title:
        sup_text = figure.suptitle(custom_title, fontsize=style.get("title_size", 11.5), color=_INK)
        sup_text.set_visible(True)
        sup_text.set_parse_math(False)
        if "font_family" in style:
            sup_text.set_fontfamily(style["font_family"])
        figure._trama_scatter_suptitle = sup_text
    elif sup is not None:
        sup.set_text("")
        sup.set_visible(False)
    if defaults and defaults.get("texts"):
        # Restore cell (0, 0) internal header title inside the top diagonal cell.
        diag_label = getattr(primary_axes, "_trama_diag_label", None)
        if diag_label is not None:
            diag_label.set_visible(True)
    _ = default_title

    accent = style.get("accent")
    show_grid = style.get("grid")
    font_family = style.get("font_family")
    for ax in figure.axes:
        pair = getattr(ax, "_trama_scatter_pair", None)
        role = getattr(ax, "_trama_scatter_role", None)
        if role in ("lower", "diag") and show_grid is not None:
            ax.grid(bool(show_grid), color=_GRID_COLOR, linewidth=0.6, alpha=0.6)
        if role == "lower" and accent:
            for col in ax.collections:
                col.set_facecolor(accent)
        if font_family:
            for txt in (ax.xaxis.label, ax.yaxis.label, *ax.texts, *ax.get_xticklabels(), *ax.get_yticklabels()):
                txt.set_fontfamily(font_family)
        _ = pair


class _PanelLocator(AutoLocator):
    """Allocate tick artists just for the part of the linear scale in view."""

    def __init__(self):
        super().__init__()
        self.set_params(nbins=3)

    def tick_values(self, vmin, vmax):
        ticks = super().tick_values(vmin, vmax)
        low, high = sorted((vmin, vmax))
        tolerance = (high - low) * 1e-10
        return ticks[(ticks >= low - tolerance) & (ticks <= high + tolerance)]


class _ScatterMatrixFigure(Figure):
    """Fit the regular grid from its labelled perimeter, including after a Qt resize."""

    def draw(self, renderer):
        # Text measurement shares Matplotlib's font caches with other figures.
        with self._render_lock:
            grid = getattr(self, "_scatter_axes", None)
            axes = self.axes
            geometry = (type(renderer), self.dpi, *self.bbox.bounds)
            if (grid is not None and axes and axes[0] is grid[0, 0]
                    and self.get_layout_engine() is None
                    and (self.stale or geometry != getattr(self, "_last_geometry", None))
                    and all(ax.get_in_layout() and ax.get_axes_locator() is None for ax in axes)):
                # A cropped export or layout can temporarily fix its own positions.
                self._fit_perimeter(renderer, grid)
                self._last_geometry = geometry
            super().draw(renderer)

    def _fit_perimeter(self, renderer, grid):
        width, height = self.bbox.size
        pad = renderer.points_to_pixels(4)
        title = self._suptitle
        note = self._supxlabel
        top = self.bbox.y1 - title.get_window_extent(renderer).y0 if title and title.get_visible() else 0
        bottom = 0.0
        if note and note.get_visible():
            text_width, _, _ = renderer.get_text_width_height_descent(
                note.get_text(), note.get_fontproperties(), ismath=False)
            wrap = text_width > width
            if note.get_wrap() != wrap:
                note.set_wrap(wrap)
            bottom = note.get_window_extent(renderer).y1 - self.bbox.y0
        # The interior has neither axis labels nor tick labels. Only the left
        # column and bottom row can extend beyond the rectangular grid.
        left = right = below = offset_height = 0.0
        for ax in grid[1:, 0]:
            box = ax.yaxis.get_tightbbox(renderer, for_layout_only=True)
            if box is not None:
                left = max(left, ax.bbox.x0 - box.x0)
            offset = ax.yaxis.get_offset_text()
            if offset.get_visible() and offset.get_text():
                offset_height = max(offset_height, offset.get_window_extent(renderer).y1 - ax.bbox.y1)
        for ax in grid[-1]:
            box = ax.xaxis.get_tightbbox(renderer, for_layout_only=True)
            if box is not None:
                below = max(below, ax.bbox.y0 - box.y0)
                if ax is grid[-1, -1]:
                    right = max(right, box.x1 - ax.bbox.x1)
        bottom += below + 3 * pad
        top += 2 * pad
        usable = height - bottom - top
        if width <= left + right + 4 * pad or usable <= pad:
            return

        # A scientific offset sits above the axes in its row. GridSpec
        # expresses the gutter as a fraction of the height of one cell.
        rows = len(grid)
        gap = min(offset_height + pad / 2, usable / (2 * rows))
        hspace = max(0.14, rows * gap / (usable - (rows - 1) * gap))
        self.subplots_adjust(left=(left + pad) / width, right=1 - (right + pad) / width,
                             bottom=bottom / height, top=1 - top / height, wspace=0.14, hspace=hspace)


def scatter_matrix_figure(
    names: list[str] | tuple[str, ...],
    matrix: np.ndarray,
    finite: np.ndarray,
    counts: np.ndarray,
    coefficients: np.ndarray,
    *,
    method: str,
    missing: str,
    max_points: int = MAX_SCATTER_POINTS,
    source_positions: np.ndarray | None = None,
    source_spans: tuple | None = None,
    source_dataset_uid: str | None = None,
    source_length: int | None = None,
) -> Figure:
    """Render a k × k scatter matrix reusing precomputed correlation results (2 <= k <= 8)."""
    k = len(names)
    side = min(13.5, max(6.8, 1.72 * k + 1.4))
    figure = _ScatterMatrixFigure(figsize=(side, side), dpi=100, facecolor="white", layout="none")
    limits = variable_limits(matrix, finite)
    metric = _metric_symbol(method)
    marker_size = 24 if len(matrix) <= 60 else (16 if len(matrix) <= 400 else 8)
    marker_alpha = 0.85 if len(matrix) <= 200 else 0.55
    tick_size = 8.0 if k <= 5 else 7.0
    label_size = 9.0 if k <= 5 else 8.0
    coef_size = 9.5 if k <= 4 else (8.5 if k <= 6 else 7.5)
    axes_grid = figure.subplots(k, k, squeeze=False)
    figure._scatter_axes = axes_grid
    any_sampled = False
    panels_meta = {}

    for i in range(k):
        for j in range(k):
            ax = axes_grid[i, j]
            ax.set_facecolor("white")
            if k >= 5 and i >= j:
                ax.xaxis.set_major_locator(_PanelLocator())
                if i > j:
                    ax.yaxis.set_major_locator(_PanelLocator())
            if i > j:
                # Lower triangle: scatter plot in original units (X = col j, Y = row i).
                pair_mask = finite[:, j] & finite[:, i]
                x_all = matrix[pair_mask, j]
                y_all = matrix[pair_mask, i]
                n_pair = int(counts[i, j])
                idx = deterministic_sample_indices(x_all, y_all, max_points, 202600 + i * k + j)
                if idx is None:
                    x_plot, y_plot = x_all, y_all
                else:
                    x_plot, y_plot = x_all[idx], y_all[idx]
                    any_sampled = True
                plotted = int(len(x_plot))
                if n_pair == 0:
                    txt = ax.text(
                        0.5, 0.5, f"{scatter_text('no_pairs')}\nN = 0",
                        transform=ax.transAxes, ha="center", va="center",
                        fontsize=tick_size, color=_SUBTLE_INK, parse_math=False,
                    )
                    txt.set_parse_math(False)
                else:
                    ax.scatter(
                        x_plot, y_plot,
                        s=marker_size,
                        facecolor=_POINT_FILL,
                        edgecolor=_POINT_EDGE,
                        linewidth=0.45,
                        alpha=marker_alpha,
                        zorder=3,
                    )
                ax.set_xlim(limits[j])
                ax.set_ylim(limits[i])
                ax.grid(True, color=_GRID_COLOR, linewidth=0.5, alpha=0.45)
                ax.spines[["right", "top"]].set_visible(False)
                ax.spines["left"].set_color(_SPINE_COLOR)
                ax.spines["bottom"].set_color(_SPINE_COLOR)
                ax.tick_params(colors=_INK, labelsize=tick_size)
                if j == 0:
                    ylabel = ax.set_ylabel(names[i], fontsize=label_size, color=_INK)
                    ylabel.set_parse_math(False)
                else:
                    ax.tick_params(labelleft=False)
                if i == k - 1:
                    xlabel = ax.set_xlabel(names[j], fontsize=label_size, color=_INK)
                    xlabel.set_parse_math(False)
                else:
                    ax.tick_params(labelbottom=False)
                ax._trama_scatter_pair = (i, j)
                ax._trama_scatter_role = "lower"
                panels_meta[(i, j)] = {
                    "row": i, "col": j, "n": n_pair, "plotted": plotted,
                    "coef": float(coefficients[i, j]), "reason": _panel_reason(n_pair, float(coefficients[i, j])),
                }
            elif i == j:
                # Diagonal: histogram of finite observations of variable i under active missing policy.
                vals = matrix[finite[:, i], i]
                n_var = int(counts[i, i])
                ax.set_xlim(limits[i])
                ax.spines[["right", "top"]].set_visible(False)
                ax.spines["left"].set_color(_SPINE_COLOR)
                ax.spines["bottom"].set_color(_SPINE_COLOR)
                ax.tick_params(colors=_INK, labelsize=tick_size)
                ax.set_yticks([])
                ax.yaxis.set_visible(False)
                if n_var == 0:
                    t0 = ax.text(
                        0.5, 0.45, f"{scatter_text('no_pairs')}\nN = 0",
                        transform=ax.transAxes, ha="center", va="center",
                        fontsize=tick_size, color=_SUBTLE_INK, parse_math=False,
                    )
                    t0.set_parse_math(False)
                elif vals.min() == vals.max():
                    span = limits[i][1] - limits[i][0]
                    ax.bar([float(vals[0])], [1.0], width=span * 0.18, color=_HIST_FILL, edgecolor=_HIST_EDGE, linewidth=0.8)
                    ax.set_ylim(0, 1.35)
                    tc = ax.text(
                        0.5, 0.72, f"{scatter_text('constant')} · N = {n_var:,}",
                        transform=ax.transAxes, ha="center", va="center",
                        fontsize=max(6.5, tick_size - 0.5), color=_SUBTLE_INK, parse_math=False,
                    )
                    tc.set_parse_math(False)
                else:
                    bins = min(20, max(5, int(math.ceil(math.log2(n_var) + 1))))
                    heights, edges = np.histogram(vals, bins=bins)
                    vertices = np.zeros((bins, 4, 2))
                    vertices[:, :2, 0] = edges[:-1, None]
                    vertices[:, 2:, 0] = edges[1:, None]
                    vertices[:, 1:3, 1] = heights[:, None]
                    # Keep each bin as an outlined vector rectangle in one artist.
                    bars = PolyCollection(vertices, facecolors=_HIST_FILL, edgecolors=_HIST_EDGE, linewidths=0.7)
                    bars.sticky_edges.y.append(0)
                    ax.add_collection(bars)
                    ymax = heights.max()
                    ax.set_ylim(0, ymax * 1.24)
                diag_lbl = ax.text(
                    0.5, 0.94, names[i],
                    transform=ax.transAxes, ha="center", va="top",
                    fontsize=label_size, fontweight="bold", color=_INK, parse_math=False,
                    bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.82, "pad": 1.5},
                )
                diag_lbl.set_parse_math(False)
                ax._trama_diag_label = diag_lbl
                if i == k - 1:
                    xlabel = ax.set_xlabel(names[i], fontsize=label_size, color=_INK)
                    xlabel.set_parse_math(False)
                else:
                    ax.tick_params(labelbottom=False)
                ax._trama_scatter_role = "diag"
            else:
                # Upper triangle: signed correlation coefficient and sample size N.
                n_pair = int(counts[i, j])
                coef = float(coefficients[i, j])
                reason = _panel_reason(n_pair, coef)
                if reason == "ok":
                    bg = _UPPER_POS_BG if coef >= 0 else _UPPER_NEG_BG
                    body = f"{format_coefficient(coef, metric)}\nN = {n_pair:,}"
                else:
                    bg = _UPPER_NEUT_BG
                    body = f"{metric} = —\nN = {n_pair:,}\n{scatter_text(reason)}"
                ax.set_facecolor(bg)
                ax.xaxis.set_visible(False)
                ax.yaxis.set_visible(False)
                ax.set_xticks([])
                ax.set_yticks([])
                for spine in ax.spines.values():
                    spine.set_visible(True)
                    spine.set_color("#d3dce4")
                    spine.set_linewidth(0.8)
                txt = ax.text(
                    0.5, 0.5, body,
                    transform=ax.transAxes, ha="center", va="center",
                    fontsize=coef_size if reason == "ok" else max(7.0, coef_size - 1.0),
                    fontweight="bold" if reason == "ok" else "normal",
                    color=_INK if reason == "ok" else _SUBTLE_INK,
                    parse_math=False,
                )
                txt.set_parse_math(False)
                # Clicking upper cell (i, j) zooms canonical lower pair (j, i): X = var i, Y = var j.
                ax._trama_scatter_pair = (j, i)
                ax._trama_scatter_role = "upper"

            # Interior axes draw their grid and ticks but have no axis title.
            # Give the empty titles an explicit anchor so that Matplotlib does
            # not measure neighbouring tick labels just to position empty text.
            if i < k - 1:
                ax.xaxis.set_label_coords(0.5, 0)
            if j > 0:
                ax.yaxis.set_label_coords(0, 0.5)
            for txt_artist in (ax.title, ax.xaxis.label, ax.yaxis.label):
                txt_artist.set_parse_math(False)
            if i == k - 1:
                for tick in ax.get_xticklabels():
                    tick.set_parse_math(False)
            if j == 0 and i > 0:
                for tick in ax.get_yticklabels():
                    tick.set_parse_math(False)

    if any_sampled:
        footnote = scatter_text("sampled_note", cap=max_points)
        note_artist = figure.supxlabel(footnote, fontsize=8.0, color=_SUBTLE_INK)
        note_artist.set_parse_math(False)

    figure.axes[0]._tramastat_non_native = True
    figure.axes[0]._tramastat_after_style = _apply_scatter_style
    figure._trama_scatter_data = {
        "names": tuple(names),
        "matrix": matrix,
        "finite": finite,
        "counts": counts,
        "coefficients": coefficients,
        "method": method,
        "missing": missing,
        "limits": tuple(limits),
        "max_points": max_points,
        "any_sampled": any_sampled,
        "panels": panels_meta,
        "source_positions": (
            np.arange(len(matrix), dtype=np.int32)
            if source_positions is None
            else np.asarray(source_positions, dtype=np.int32)
        ),
        "source_spans": source_spans,
        "source_dataset_uid": source_dataset_uid,
        "source_length": int(len(matrix) if source_length is None else source_length),
    }
    return figure


def build_zoom_pair_figure(
    scatter_data: dict, row_idx: int, col_idx: int, *, max_points: int = MAX_ZOOM_POINTS,
    figure: Figure | None = None,
) -> tuple[Figure, dict]:
    """Render an enlarged single-panel scatter figure reusing precomputed ``scatter_data`` (zero recalculation)."""
    names = scatter_data["names"]
    matrix = scatter_data["matrix"]
    finite = scatter_data["finite"]
    counts = scatter_data["counts"]
    coefficients = scatter_data["coefficients"]
    limits = scatter_data["limits"]
    method = scatter_data["method"]

    x_name = names[col_idx]
    y_name = names[row_idx]
    n_pair = int(counts[row_idx, col_idx])
    coef = float(coefficients[row_idx, col_idx])
    metric = _metric_symbol(method)
    reason = _panel_reason(n_pair, coef)

    pair_mask = finite[:, col_idx] & finite[:, row_idx]
    x_all = matrix[pair_mask, col_idx]
    y_all = matrix[pair_mask, row_idx]
    idx = deterministic_sample_indices(x_all, y_all, max_points, 303600 + row_idx * len(names) + col_idx)
    x_plot, y_plot = (x_all, y_all) if idx is None else (x_all[idx], y_all[idx])
    plotted = int(len(x_plot))

    if figure is None:
        figure = Figure(figsize=(6.4, 4.4), dpi=100, facecolor="white", layout="constrained")
    else:
        figure.clear()
    ax = figure.add_subplot()
    ax.set_facecolor("white")
    if n_pair == 0:
        t0 = ax.text(
            0.5, 0.5, f"{scatter_text('no_pairs')}\nN = 0",
            transform=ax.transAxes, ha="center", va="center",
            fontsize=11, color=_SUBTLE_INK, parse_math=False,
        )
        t0.set_parse_math(False)
    else:
        size = 34 if n_pair <= 100 else (20 if n_pair <= 1000 else 11)
        alpha = 0.85 if n_pair <= 400 else 0.55
        ax.scatter(
            x_plot, y_plot,
            s=size, facecolor=_POINT_FILL, edgecolor=_POINT_EDGE, linewidth=0.5, alpha=alpha, zorder=3,
        )
        if reason != "ok":
            tn = ax.text(
                0.03, 0.97, scatter_text(reason).replace("\n", " — "),
                transform=ax.transAxes, ha="left", va="top",
                fontsize=9.5, color=_SUBTLE_INK, parse_math=False,
                bbox={"facecolor": _UPPER_NEUT_BG, "edgecolor": _SPINE_COLOR, "alpha": 0.9, "pad": 4},
            )
            tn.set_parse_math(False)
    ax.set_xlim(limits[col_idx])
    ax.set_ylim(limits[row_idx])
    ax.grid(True, color=_GRID_COLOR, linewidth=0.6, alpha=0.55)
    ax.spines[["right", "top"]].set_visible(False)
    ax.spines["left"].set_color(_SPINE_COLOR)
    ax.spines["bottom"].set_color(_SPINE_COLOR)
    ax.tick_params(colors=_INK, labelsize=9.5)

    title_str = f"{y_name} vs {x_name} · {format_coefficient(coef, metric)} · N = {n_pair:,}"
    title_artist = ax.set_title(title_str, fontsize=10.5, color=_INK, pad=10)
    title_artist.set_parse_math(False)
    xlabel = ax.set_xlabel(x_name, fontsize=10, color=_INK)
    xlabel.set_parse_math(False)
    ylabel = ax.set_ylabel(y_name, fontsize=10, color=_INK)
    ylabel.set_parse_math(False)
    for tick_lbl in (*ax.get_xticklabels(), *ax.get_yticklabels()):
        tick_lbl.set_parse_math(False)

    return figure, {
        "row": row_idx,
        "col": col_idx,
        "x_name": x_name,
        "y_name": y_name,
        "n": n_pair,
        "plotted": plotted,
        "coef": coef,
        "metric": metric,
        "reason": reason,
    }
