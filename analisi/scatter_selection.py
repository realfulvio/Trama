"""Session-only rectangular XY area selection and highlight overlays for Correlation matrix scatter matrices."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import math

from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
import numpy as np

from .i18n import active_language
from .scatter_matrix import deterministic_sample_indices
from .worksheet_row_identity import current_spans, rows_of, token_at

MAX_PANEL_HIGHLIGHTS = 1000
SELECTION_GID_PREFIX = "scatter-selection:"

# High-contrast fill + dark ring so selected points remain unmistakable beyond hue alone
# on white Matplotlib paper and across light/dark UI themes.
HIGHLIGHT_FILL = "#f28e2b"
HIGHLIGHT_EDGE = "#1a2931"

_TEXT = {
    "select_area": ("Select area", "Seleziona area"),
    "select_area_tip": (
        "Drag on the plot area to select observations inside an XY rectangle",
        "Trascina sull'area del grafico per selezionare le osservazioni in un rettangolo XY",
    ),
    "clear_selection": ("Clear selection", "Azzera selezione"),
    "go_to_sheet": ("Go to sheet", "Vai al foglio"),
    "apply_bounds": ("Apply", "Applica"),
    "bounds_section": ("Area bounds (original units)", "Limiti area (unità originali)"),
    "bounds_xmin": ("{var} min", "{var} min"),
    "bounds_xmax": ("{var} max", "{var} max"),
    "bounds_ymin": ("{var} min", "{var} min"),
    "bounds_ymax": ("{var} max", "{var} max"),
    "bounds_min_label": ("Min", "Min"),
    "bounds_max_label": ("Max", "Max"),
    "err_invalid_number": (
        "Enter a finite number for {field} (previous selection kept).",
        "Inserisci un numero finito per {field} (selezione precedente mantenuta).",
    ),
    "err_inverted_bounds": (
        "Minimum limit cannot exceed maximum limit for {axis} (previous selection kept).",
        "Il limite minimo non può superare il massimo per {axis} (selezione precedente mantenuta).",
    ),
    "selection_none": ("No area selected.", "Nessuna area selezionata."),
    "selection_count_one": ("1 selected observation", "1 osservazione selezionata"),
    "selection_count_many": ("{count:,} selected observations", "{count:,} osservazioni selezionate"),
    "selection_panel_visible": (
        " · {visible:,} visible in this pair",
        " · {visible:,} visibili in questa coppia",
    ),
    "selection_origin": (
        "Source: {y} vs {x} [{xmin}, {xmax}] × [{ymin}, {ymax}]",
        "Origine: {y} su {x} [{xmin}, {xmax}] × [{ymin}, {ymax}]",
    ),
    "selection_cap_note": (
        "Showing {cap:,} deterministic highlights on plot; list and count are complete.",
        "Disegnate {cap:,} evidenze deterministiche sul grafico; elenco e conteggio restano completi.",
    ),
    "matrix_banner_summary": (
        "Area selection ({y} vs {x}: [{xmin}, {xmax}] × [{ymin}, {ymax}]): {count_text}.",
        "Selezione per area ({y} su {x}: [{xmin}, {xmax}] × [{ymin}, {ymax}]): {count_text}.",
    ),
    "matrix_banner_cap": (
        " Highlighting up to {cap:,} observations per scatter panel.",
        " Evidenziate fino a {cap:,} osservazioni per pannello di dispersione.",
    ),
    "selection_cleared_recalc": (
        "Area selection cleared after recalculation: data, exclusions, row order, or pairs changed.",
        "Selezione per area azzerata dopo il ricalcolo: dati, esclusioni, ordine righe o coppie modificati.",
    ),
    "col_row": ("Row", "Riga"),
    "row_removed": ("Removed", "Rimossa"),
    "nav_no_selection": (
        "Select an observation in the list first.",
        "Seleziona prima un'osservazione nell'elenco.",
    ),
    "nav_sheet_missing": (
        "The source worksheet is no longer available.",
        "Il foglio dati sorgente non è più disponibile.",
    ),
    "nav_row_missing": (
        "Source row {row} is no longer present in “{sheet}”.",
        "La riga sorgente {row} non è più presente in «{sheet}».",
    ),
    "nav_row_hidden": (
        "Row {row} is hidden by the active view filter in “{sheet}”. Clear or adjust the filter to view it.",
        "La riga {row} è nascosta dal filtro di vista attivo in «{sheet}». Rimuovi o modifica il filtro per raggiungerla.",
    ),
    "nav_done": (
        "Selected row {row} in “{sheet}”.",
        "Riga {row} selezionata in «{sheet}».",
    ),
    "mode_hint": (
        "Area selection mode active: drag a rectangle on the plot (Esc clears selection; second Esc exits mode).",
        "Modalità selezione area attiva: trascina un rettangolo sul grafico (Esc azzera la selezione; secondo Esc esce).",
    ),
}


def selection_text(key: str, **values) -> str:
    """Return localized EN/IT text for scatter matrix area selection."""
    english, italian = _TEXT[key]
    template = italian if active_language() == "it" else english
    return template.format(**values) if values else template


def _snapshot_digest(scatter_data: dict) -> tuple:
    matrix = np.ascontiguousarray(scatter_data["matrix"], dtype=np.float64)
    finite = np.ascontiguousarray(scatter_data["finite"], dtype=bool)
    pos = scatter_data.get("source_positions")
    if pos is None:
        pos_arr = np.arange(len(matrix), dtype=np.int32)
    else:
        pos_arr = np.ascontiguousarray(pos, dtype=np.int32)
    hasher = hashlib.blake2b(digest_size=16)
    hasher.update(matrix.tobytes())
    hasher.update(finite.tobytes())
    hasher.update(pos_arr.tobytes())
    return (
        tuple(scatter_data["names"]),
        str(scatter_data.get("missing", "")),
        scatter_data.get("source_dataset_uid"),
        scatter_data.get("source_spans"),
        int(scatter_data.get("source_length", len(matrix))),
        matrix.shape,
        hasher.digest(),
    )


def should_clear_after_recalc(old_sig: tuple | None, new_scatter_data: dict | None) -> bool:
    """Return True if a recalculated figure altered identity, eligibility, values, or pairs."""
    if old_sig is None:
        return False
    if not new_scatter_data:
        return True
    return old_sig != _snapshot_digest(new_scatter_data)


@dataclass(frozen=True)
class ScatterSelectionState:
    """Immutable snapshot of a session-only XY rectangular selection on a scatter matrix."""

    origin_pair: tuple[int, int]
    origin_names: tuple[str, str]
    bounds: tuple[float, float, float, float]
    matrix_indices: np.ndarray
    source_positions: np.ndarray
    source_spans: tuple | None
    source_dataset_uid: str | None
    source_length: int
    scatter_data_id: int
    snapshot_sig: tuple

    @property
    def count(self) -> int:
        return int(len(self.matrix_indices))


def compute_area_selection(
    scatter_data: dict,
    row_idx: int,
    col_idx: int,
    xmin: float,
    xmax: float,
    ymin: float,
    ymax: float,
) -> ScatterSelectionState:
    """Evaluate inclusive XY bounds on all eligible observations of panel ``(row_idx, col_idx)``."""
    x0, x1 = float(xmin), float(xmax)
    y0, y1 = float(ymin), float(ymax)
    if not (math.isfinite(x0) and math.isfinite(x1) and math.isfinite(y0) and math.isfinite(y1)):
        raise ValueError("Bounds must be finite numbers.")
    if x0 > x1 or y0 > y1:
        raise ValueError("Lower bound cannot exceed upper bound.")

    matrix = scatter_data["matrix"]
    finite = scatter_data["finite"]
    names = scatter_data["names"]
    raw_positions = scatter_data.get("source_positions")
    if raw_positions is None:
        raw_positions = np.arange(len(matrix), dtype=np.int32)

    x_vals = matrix[:, col_idx]
    y_vals = matrix[:, row_idx]
    eligible = finite[:, col_idx] & finite[:, row_idx]
    inside = eligible & (x_vals >= x0) & (x_vals <= x1) & (y_vals >= y0) & (y_vals <= y1)
    matrix_indices = np.flatnonzero(inside).astype(np.int32)
    source_positions = np.asarray(raw_positions[matrix_indices], dtype=np.int32)
    if len(source_positions) > 1 and np.any(source_positions[1:] < source_positions[:-1]):
        order = np.argsort(source_positions, kind="stable")
        matrix_indices = matrix_indices[order]
        source_positions = source_positions[order]

    return ScatterSelectionState(
        origin_pair=(int(row_idx), int(col_idx)),
        origin_names=(str(names[col_idx]), str(names[row_idx])),
        bounds=(x0, x1, y0, y1),
        matrix_indices=matrix_indices,
        source_positions=source_positions,
        source_spans=scatter_data.get("source_spans"),
        source_dataset_uid=scatter_data.get("source_dataset_uid"),
        source_length=int(scatter_data.get("source_length", len(matrix))),
        scatter_data_id=id(scatter_data),
        snapshot_sig=_snapshot_digest(scatter_data),
    )


def panel_selection_points(
    scatter_data: dict,
    selection: ScatterSelectionState | None,
    row_idx: int,
    col_idx: int,
    *,
    max_points: int = MAX_PANEL_HIGHLIGHTS,
    seed: int = 404600,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, int, bool]:
    """Project ``selection`` onto panel ``(row_idx, col_idx)``.

    Returns ``(x_draw, y_draw, eligible_matrix_indices, total_in_panel, truncated)``.
    """
    if selection is None or selection.count == 0:
        empty = np.zeros(0, dtype=np.float64)
        empty_idx = np.zeros(0, dtype=np.int32)
        return empty, empty, empty_idx, 0, False

    matrix = scatter_data["matrix"]
    finite = scatter_data["finite"]
    sel_idx = selection.matrix_indices
    panel_ok = finite[sel_idx, col_idx] & finite[sel_idx, row_idx]
    eligible_idx = sel_idx[panel_ok]
    total = int(len(eligible_idx))
    if total == 0:
        empty = np.zeros(0, dtype=np.float64)
        return empty, empty, eligible_idx, 0, False

    x_sel = matrix[eligible_idx, col_idx]
    y_sel = matrix[eligible_idx, row_idx]
    if total <= max_points:
        return x_sel, y_sel, eligible_idx, total, False

    k = len(scatter_data["names"])
    sample = deterministic_sample_indices(x_sel, y_sel, max_points, seed + int(row_idx) * k + int(col_idx))
    if sample is None:
        return x_sel, y_sel, eligible_idx, total, False
    return x_sel[sample], y_sel[sample], eligible_idx, total, True


def token_for_source_position(spans: tuple | None, source_pos: int) -> str | None:
    """Return stable row token for 0-based ``source_pos`` using ``spans``."""
    if not spans or source_pos < 0:
        return None
    return token_at(spans, int(source_pos) + 1)


def resolve_live_source_row(dataset, selection: ScatterSelectionState, sel_pos: int) -> int | None:
    """Resolve current 0-based worksheet row index for item ``sel_pos`` in ``selection``."""
    if dataset is None or not (0 <= sel_pos < selection.count):
        return None
    src_pos = int(selection.source_positions[sel_pos])
    spans = selection.source_spans
    live_spans = current_spans(dataset.raw)
    if spans is not None and live_spans is not None:
        if spans == live_spans:
            return src_pos if 0 <= src_pos < len(dataset.raw) else None
        tok = token_for_source_position(spans, src_pos)
        if tok is None:
            return None
        resolved = rows_of(live_spans, (tok,))[0]
        return None if resolved is None else int(resolved)
    return src_pos if 0 <= src_pos < len(dataset.raw) else None


# ---------------------------------------------------------------------------
# Transient screen-only Matplotlib artists (never rendered in savefig/exports)
# ---------------------------------------------------------------------------

def _is_saving_canvas(artist) -> bool:
    figure = artist.get_figure(root=True)
    canvas = figure.canvas if figure is not None else None
    return bool(canvas is not None and canvas.is_saving())


class _TransientHighlightLine(Line2D):
    """Screen-only point highlight artist; skipped during ``savefig`` exports/layouts."""

    def draw(self, renderer):
        if _is_saving_canvas(self):
            return
        super().draw(renderer)


class _TransientSelectionRect(Rectangle):
    """Screen-only XY selection rectangle; skipped during ``savefig`` exports/layouts."""

    def draw(self, renderer):
        if _is_saving_canvas(self):
            return
        super().draw(renderer)


def clear_axes_selection_overlay(axes) -> None:
    """Remove any transient selection overlay artists from ``axes``."""
    for artist in list(axes.lines) + list(axes.patches):
        if str(artist.get_gid() or "").startswith(SELECTION_GID_PREFIX):
            try:
                artist.remove()
            except (ValueError, NotImplementedError):
                pass
    for attr in ("_trama_selection_points", "_trama_selection_box", "_trama_selection_guides"):
        if hasattr(axes, attr):
            setattr(axes, attr, None)


def clear_figure_selection_overlays(figure) -> None:
    """Remove all transient selection overlay artists from every axes of ``figure``."""
    if figure is None:
        return
    for ax in figure.axes:
        clear_axes_selection_overlay(ax)


def _highlight_marker_size(base_count: int, *, detail: bool) -> float:
    if detail:
        return 7.5 if base_count <= 100 else (6.2 if base_count <= 1000 else 5.2)
    return 6.6 if base_count <= 60 else (5.6 if base_count <= 400 else 4.6)


def _draw_highlight_points(axes, x_draw: np.ndarray, y_draw: np.ndarray, *, base_count: int, detail: bool) -> None:
    if len(x_draw) == 0:
        return
    msize = _highlight_marker_size(base_count, detail=detail)
    line = _TransientHighlightLine(
        x_draw,
        y_draw,
        linestyle="none",
        marker="o",
        markersize=msize,
        markerfacecolor=HIGHLIGHT_FILL,
        markeredgecolor=HIGHLIGHT_EDGE,
        markeredgewidth=1.45 if detail else 1.2,
        alpha=0.98,
        zorder=7.0,
        gid=f"{SELECTION_GID_PREFIX}points",
        label="_nolegend_",
    )
    line.set_transform(axes.transData)
    line.set_clip_on(True)
    line.set_clip_path(axes.patch)
    line.set_in_layout(False)
    axes.add_artist(line)
    axes._trama_selection_points = line


def _draw_selection_box(
    axes,
    bounds: tuple[float, float, float, float],
    *,
    edge_color: str,
    fill_color: str,
    dashed: bool = False,
) -> None:
    xmin, xmax, ymin, ymax = bounds
    width = xmax - xmin
    height = ymax - ymin
    linestyle = "--" if dashed else "-"
    rect = _TransientSelectionRect(
        (xmin, ymin),
        width,
        height,
        facecolor=fill_color,
        edgecolor=edge_color,
        linewidth=1.8,
        linestyle=linestyle,
        alpha=0.18,
        zorder=6.2,
        gid=f"{SELECTION_GID_PREFIX}box-fill",
        label="_nolegend_",
    )
    rect.set_clip_on(True)
    rect.set_clip_path(axes.patch)
    rect.set_in_layout(False)
    axes.add_patch(rect)

    border = _TransientSelectionRect(
        (xmin, ymin),
        width,
        height,
        facecolor="none",
        edgecolor=edge_color,
        linewidth=1.8,
        linestyle=linestyle,
        alpha=0.96,
        zorder=6.4,
        gid=f"{SELECTION_GID_PREFIX}box-edge",
        label="_nolegend_",
    )
    border.set_clip_on(True)
    border.set_clip_path(axes.patch)
    border.set_in_layout(False)
    axes.add_patch(border)
    axes._trama_selection_box = (rect, border)

    guides = []
    if width == 0.0 and height == 0.0:
        guide = _TransientHighlightLine(
            [xmin],
            [ymin],
            linestyle="none",
            marker="+",
            markersize=14.0,
            markeredgecolor=edge_color,
            markeredgewidth=2.0,
            color=edge_color,
            zorder=6.6,
            gid=f"{SELECTION_GID_PREFIX}point-cross",
            label="_nolegend_",
        )
        guide.set_transform(axes.transData)
        guide.set_clip_on(True)
        guide.set_clip_path(axes.patch)
        guide.set_in_layout(False)
        axes.add_artist(guide)
        guides.append(guide)
    elif width == 0.0:
        guide = _TransientHighlightLine(
            [xmin, xmin],
            [ymin, ymax],
            linestyle=linestyle,
            linewidth=2.0,
            color=edge_color,
            zorder=6.6,
            gid=f"{SELECTION_GID_PREFIX}vline",
            label="_nolegend_",
        )
        guide.set_transform(axes.transData)
        guide.set_clip_on(True)
        guide.set_clip_path(axes.patch)
        guide.set_in_layout(False)
        axes.add_artist(guide)
        guides.append(guide)
    elif height == 0.0:
        guide = _TransientHighlightLine(
            [xmin, xmax],
            [ymin, ymin],
            linestyle=linestyle,
            linewidth=2.0,
            color=edge_color,
            zorder=6.6,
            gid=f"{SELECTION_GID_PREFIX}hline",
            label="_nolegend_",
        )
        guide.set_transform(axes.transData)
        guide.set_clip_on(True)
        guide.set_clip_path(axes.patch)
        guide.set_in_layout(False)
        axes.add_artist(guide)
        guides.append(guide)
    axes._trama_selection_guides = guides


def apply_matrix_selection_overlay(
    figure,
    selection: ScatterSelectionState | None,
    *,
    max_points: int = MAX_PANEL_HIGHLIGHTS,
) -> dict:
    """Update transient selection highlights across all lower-triangle scatter panels.

    Diagonal histograms and upper-triangle statistic cells are left completely untouched.
    """
    clear_figure_selection_overlays(figure)
    scatter_data = getattr(figure, "_trama_scatter_data", None)
    if not scatter_data or selection is None or selection.count == 0:
        return {"any_truncated": False, "panels": {}}

    panel_counts: dict[tuple[int, int], int] = {}
    any_truncated = False
    base_count = len(scatter_data["matrix"])
    for ax in figure.axes:
        if getattr(ax, "_trama_scatter_role", None) != "lower":
            continue
        pair = getattr(ax, "_trama_scatter_pair", None)
        if not pair:
            continue
        row_idx, col_idx = pair
        x_draw, y_draw, _eligible, total, truncated = panel_selection_points(
            scatter_data, selection, row_idx, col_idx, max_points=max_points, seed=404600
        )
        panel_counts[(row_idx, col_idx)] = total
        if truncated:
            any_truncated = True
        _draw_highlight_points(ax, x_draw, y_draw, base_count=base_count, detail=False)
    return {"any_truncated": any_truncated, "panels": panel_counts}


def apply_detail_selection_overlay(
    figure,
    scatter_data: dict,
    selection: ScatterSelectionState | None,
    row_idx: int,
    col_idx: int,
    *,
    accent_edge: str = "#0a7c76",
    accent_fill: str = "#0a7c76",
    preview_bounds: tuple[float, float, float, float] | None = None,
    max_points: int = MAX_PANEL_HIGHLIGHTS,
) -> tuple[int, bool]:
    """Draw active selection highlights (and origin rectangle or drag preview) on the detail figure."""
    if not figure or not figure.axes:
        return 0, False
    axes = figure.axes[0]
    clear_axes_selection_overlay(axes)

    total = 0
    truncated = False
    n_pair = int(scatter_data["counts"][row_idx, col_idx])
    if selection is not None and selection.count > 0:
        x_draw, y_draw, _eligible, total, truncated = panel_selection_points(
            scatter_data, selection, row_idx, col_idx, max_points=max_points, seed=505600
        )
        _draw_highlight_points(axes, x_draw, y_draw, base_count=max(n_pair, 1), detail=True)

    if preview_bounds is not None:
        _draw_selection_box(axes, preview_bounds, edge_color=accent_edge, fill_color=accent_fill, dashed=True)
    elif selection is not None and selection.origin_pair == (int(row_idx), int(col_idx)):
        _draw_selection_box(axes, selection.bounds, edge_color=accent_edge, fill_color=accent_fill, dashed=False)
    return total, truncated
