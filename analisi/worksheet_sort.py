"""Pure planning, validation, and stable permutation computation for sorting worksheet rows."""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
import math
from operator import itemgetter
import unicodedata

import numpy as np
import pandas as pd

from .grid_headings import heading_bands
from .i18n import active_language
from .worksheet_column_identity import current_ids
from .worksheet_row_identity import validate_permutation

ASCENDING = "ascending"
DESCENDING = "descending"
DIRECTIONS = (ASCENDING, DESCENDING)
ROW_TITLE_NAMES = frozenset({"row title", "row titles"})
MAX_SORT_LEVELS = 5
PREVIEW_ROW_LIMIT = 10

_MISSING_SENTINEL = type(pd.NA)
_MAX_EXACT_FLOAT_INT = 2**53
_MAX_REMAPPED_RANGES = 512

_TEXT = {
    "title": ("Sort rows", "Ordina righe"),
    "action": ("Sort rows…", "Ordina righe…"),
    "action_by_x": ("Sort by X", "Ordina per X"),
    "action_by_row_title": ("Sort by row title", "Ordina per titolo di riga"),
    "sheet": ("Worksheet", "Foglio"),
    "scope": ("Scope", "Ambito"),
    "scope_value": ("Whole worksheet ({rows:,} rows)", "Foglio intero ({rows:,} righe)"),
    "scope_filtered": (
        "Whole worksheet ({rows:,} rows, including {hidden:,} hidden by filter)",
        "Foglio intero ({rows:,} righe, di cui {hidden:,} nascoste dal filtro)",
    ),
    "key": ("Sort by", "Ordina per"),
    "direction": ("Direction", "Direzione"),
    "ascending": ("Ascending", "Crescente"),
    "descending": ("Descending", "Decrescente"),
    "levels_section": ("Sort levels (1–5)", "Livelli di ordinamento (1–5)"),
    "level_column_a11y": ("Level {level}: column", "Livello {level}: colonna"),
    "level_direction_a11y": ("Level {level}: direction", "Livello {level}: direzione"),
    "add_level": ("Add level", "Aggiungi livello"),
    "remove_level": ("Remove", "Rimuovi"),
    "move_up": ("Up", "Su"),
    "move_down": ("Down", "Giù"),
    "reorder_hint": (
        "Use Up/Down or Alt+Up/Alt+Down to change level priority.",
        "Usa Su/Giù o Alt+Su/Alt+Giù per cambiare la priorità dei livelli.",
    ),
    "preview_title": ("Preview (first rows after sorting)", "Anteprima (prime righe dopo l'ordinamento)"),
    "preview_source_row": ("Source row", "Riga origine"),
    "preview_summary": (
        "First {shown:,} of {total:,} rows · {moved:,} rows will move",
        "Prime {shown:,} di {total:,} righe · {moved:,} righe cambieranno posizione",
    ),
    "preview_summary_one": (
        "First {shown:,} of {total:,} rows · 1 row will move",
        "Prime {shown:,} di {total:,} righe · 1 riga cambierà posizione",
    ),
    "preview_summary_all": (
        "All {total:,} rows · {moved:,} rows will move",
        "Tutte le {total:,} righe · {moved:,} righe cambieranno posizione",
    ),
    "preview_summary_all_one": (
        "All {total:,} rows · 1 row will move",
        "Tutte le {total:,} righe · 1 riga cambierà posizione",
    ),
    "preview_summary_none": (
        "Showing {shown:,} of {total:,} rows · 0 rows will move",
        "Mostrate {shown:,} di {total:,} righe · 0 righe cambieranno posizione",
    ),
    "preview_empty": ("No rows to preview.", "Nessuna riga in anteprima."),
    "preview_invalid": (
        "Fix the sort levels to update the preview.",
        "Correggi i livelli di ordinamento per aggiornare l'anteprima.",
    ),
    "non_sortable_note": (
        "Calculated columns cannot be used as sort keys: {columns}.",
        "Le colonne calcolate non possono essere usate come chiave di ordinamento: {columns}.",
    ),
    "non_sortable_initial": (
        "“{column}” is calculated and cannot be used as a sort key. Non-sortable columns: {columns}.",
        "«{column}» è calcolata e non può essere usata come chiave. Colonne non ordinabili: {columns}.",
    ),
    "missing_note": (
        "Missing values stay last in both directions.",
        "I valori mancanti restano in fondo in entrambe le direzioni.",
    ),
    "identity_note": (
        "Rows are already in this order.",
        "Le righe sono già in questo ordine.",
    ),
    "ok": ("Sort", "Ordina"),
    "cancel": ("Cancel", "Annulla"),
    "done": (
        "Sorted {rows:,} rows by {key} ({direction}).",
        "Ordinate {rows:,} righe per {key} ({direction}).",
    ),
    "done_multi": (
        "Sorted {rows:,} rows by {levels}.",
        "Ordinate {rows:,} righe per {levels}.",
    ),
    "already_sorted": (
        "Rows are already ordered by {key} ({direction}).",
        "Le righe sono già ordinate per {key} ({direction}).",
    ),
    "already_sorted_multi": (
        "Rows are already ordered by {levels}.",
        "Le righe sono già ordinate per {levels}.",
    ),
    "err.locked": (
        "Sheet frozen or read-only. Unfreeze it before sorting rows.",
        "Foglio congelato o di sola lettura. Sbloccalo prima di ordinare le righe.",
    ),
    "err.reorder_unavailable": (
        "Rows in this table format cannot be reordered.",
        "Le righe in questo formato di tabella non possono essere riordinate.",
    ),
    "err.formula_key": (
        "Calculated columns cannot be used as sort keys because their values may depend on row order.",
        "Le colonne calcolate non possono essere usate come chiave di ordinamento perché possono dipendere dall'ordine delle righe.",
    ),
    "err.unknown_key": (
        "Choose an existing source column to sort by.",
        "Scegli una colonna di origine esistente per ordinare.",
    ),
    "err.duplicate_key": (
        "Column “{key}” is selected in more than one level. Choose distinct columns.",
        "La colonna «{key}» è selezionata in più livelli. Scegli colonne distinte.",
    ),
    "err.too_many_levels": (
        "You can specify at most {max_levels} sort levels.",
        "Puoi impostare al massimo {max_levels} livelli di ordinamento.",
    ),
    "err.no_levels": (
        "Choose at least one sort key.",
        "Scegli almeno una chiave di ordinamento.",
    ),
    "err.direction": (
        "Choose Ascending or Descending order.",
        "Scegli l'ordinamento crescente o decrescente.",
    ),
    "err.stale": (
        "The worksheet or project changed while the dialog was open. Reopen Sort rows.",
        "Il foglio o il progetto è cambiato mentre la finestra era aperta. Riapri Ordina righe.",
    ),
    "err.invalid_plan": (
        "The sort plan is invalid or out of date. Reopen Sort rows.",
        "Il piano di ordinamento non è valido o è obsoleto. Riapri Ordina righe.",
    ),
    "err.empty": (
        "This worksheet has no source columns to sort.",
        "Questo foglio non ha colonne di origine da ordinare.",
    ),
}


def sort_text(text_key, /, **values):
    english, italian = _TEXT[text_key]
    text = italian if active_language() == "it" else english
    return text.format(**values) if values else text


@dataclass(frozen=True)
class SortKeyOption:
    name: str
    display_column: int
    raw_column: int
    is_row_title: bool
    is_x: bool
    is_numeric: bool
    column_id: str = ""
    visible_label: str = ""


@dataclass(frozen=True)
class SortLevel:
    key_name: str
    raw_column: int
    display_column: int
    direction: str
    column_id: str = ""


@dataclass(frozen=True)
class RowSortPlan:
    key_name: str
    raw_column: int
    display_column: int
    direction: str
    row_count: int
    order: np.ndarray
    inverse: np.ndarray
    changed: bool
    levels: tuple[SortLevel, ...] = ()
    moved_rows: int = 0
    source_revision: int | None = None


def sortable_columns(dataset) -> list[SortKeyOption]:
    """Return selectable source columns in visible grid order, excluding calculated columns."""
    raw = dataset.raw
    columns = tuple(dataset.columns)
    indices = tuple(dataset.source_indices)
    formulas = set(dataset.formulas)
    calculated = {pos for pos, name in enumerate(columns) if name in formulas}
    names = [str(name) for name in columns]
    bands, roles = heading_bands(raw, names, len(raw.columns), dataset.table_format, calculated=calculated)
    dtypes = raw.dtypes
    identities = current_ids(raw, dataset.formulas)
    captions = getattr(getattr(dataset, "worksheet_titles", None), "columns", None) or {}
    options: list[SortKeyOption] = []
    seen_raw: set[int] = set()
    seen_names: set[str] = set()
    for display_col, (name, raw_col) in enumerate(zip(columns, indices)):
        if raw_col is None or name in formulas or raw_col in seen_raw or name in seen_names:
            continue
        seen_raw.add(raw_col)
        seen_names.add(name)
        band = bands[display_col][2] if display_col < len(bands) else ""
        role = roles[display_col] if display_col < len(roles) else ""
        folded = name.casefold()
        is_row_title = band == "Row titles" or folded in ROW_TITLE_NAMES
        is_x = not is_row_title and (band == "X" or role == "X" or folded == "x")
        dtype = dtypes.iloc[raw_col]
        is_numeric = bool(pd.api.types.is_numeric_dtype(dtype) and not pd.api.types.is_bool_dtype(dtype))
        col_id = identities.get(name, "")
        visible = captions.get(col_id) or str(name)
        options.append(SortKeyOption(
            name=name,
            display_column=display_col,
            raw_column=raw_col,
            is_row_title=is_row_title,
            is_x=is_x,
            is_numeric=is_numeric,
            column_id=col_id,
            visible_label=visible,
        ))
    return options


def non_sortable_columns(dataset) -> list[str]:
    """Return names of visible columns that cannot be used as sort keys (e.g. calculated columns)."""
    columns = tuple(dataset.columns)
    indices = tuple(dataset.source_indices)
    formulas = set(dataset.formulas)
    result: list[str] = []
    for name, raw_col in zip(columns, indices):
        if raw_col is None or name in formulas:
            result.append(str(name))
    return result


def x_sort_column(dataset) -> str | None:
    """Return the X source column name when applicable, else ``None``."""
    options = sortable_columns(dataset)
    x_opts = [opt for opt in options if opt.is_x]
    if not x_opts:
        return None
    for opt in x_opts:
        if opt.name.casefold() == "x":
            return opt.name
    for opt in x_opts:
        if opt.is_numeric:
            return opt.name
    return x_opts[0].name


def row_title_sort_column(dataset) -> str | None:
    """Return the Row title source column name when applicable, else ``None``."""
    for opt in sortable_columns(dataset):
        if opt.is_row_title:
            return opt.name
    return None


def validate_sort_key(dataset, key, *, options: Sequence[SortKeyOption] | None = None) -> SortKeyOption:
    """Resolve and validate ``key`` (source column name, column identity token, or visible column index)."""
    resolved_options = list(options) if options is not None else sortable_columns(dataset)
    if isinstance(key, int) and not isinstance(key, bool):
        columns = dataset.columns
        indices = dataset.source_indices
        if not (0 <= key < len(columns)):
            raise ValueError(sort_text("err.unknown_key"))
        if columns[key] in dataset.formulas or indices[key] is None:
            raise ValueError(sort_text("err.formula_key"))
        for opt in resolved_options:
            if opt.display_column == key:
                return opt
        raise ValueError(sort_text("err.unknown_key"))
    if isinstance(key, str):
        if key in dataset.formulas:
            raise ValueError(sort_text("err.formula_key"))
        for opt in resolved_options:
            if opt.name == key:
                return opt
        for opt in resolved_options:
            if opt.column_id and opt.column_id == key:
                return opt
    raise ValueError(sort_text("err.unknown_key"))


def validate_sort_levels(dataset, levels, *, options: Sequence[SortKeyOption] | None = None) -> tuple[SortLevel, ...]:
    """Validate 1..MAX_SORT_LEVELS distinct sort levels against ``dataset``."""
    if not isinstance(levels, Sequence) or isinstance(levels, (str, bytes)):
        raise ValueError(sort_text("err.no_levels"))
    if len(levels) == 0:
        raise ValueError(sort_text("err.no_levels"))
    if len(levels) > MAX_SORT_LEVELS:
        raise ValueError(sort_text("err.too_many_levels", max_levels=MAX_SORT_LEVELS))

    resolved_options = list(options) if options is not None else sortable_columns(dataset)
    if not resolved_options:
        raise ValueError(sort_text("err.empty"))

    validated: list[SortLevel] = []
    seen_raw: set[int] = set()
    seen_ids: set[str] = set()
    for item in levels:
        if isinstance(item, SortLevel):
            key = item.key_name
            direction = item.direction
        elif isinstance(item, tuple) and len(item) == 2:
            key, direction = item
        elif isinstance(item, list) and len(item) == 2:
            key, direction = item
        else:
            raise ValueError(sort_text("err.unknown_key"))
        if direction not in DIRECTIONS:
            raise ValueError(sort_text("err.direction"))
        opt = validate_sort_key(dataset, key, options=resolved_options)
        if opt.raw_column in seen_raw or (opt.column_id and opt.column_id in seen_ids):
            raise ValueError(sort_text("err.duplicate_key", key=opt.visible_label or opt.name))
        seen_raw.add(opt.raw_column)
        if opt.column_id:
            seen_ids.add(opt.column_id)
        validated.append(SortLevel(
            key_name=opt.name,
            raw_column=opt.raw_column,
            display_column=opt.display_column,
            direction=direction,
            column_id=opt.column_id,
        ))
    return tuple(validated)


def describe_sort_levels(levels: Sequence[SortLevel]) -> str:
    """Format a localized human-readable summary of sort levels for status messages."""
    parts = [f"{level.key_name} ({sort_text(level.direction).lower()})" for level in levels]
    return ", ".join(parts)


def _is_missing_scalar(value) -> bool:
    if value is None or value is _MISSING_SENTINEL or isinstance(value, _MISSING_SENTINEL):
        return True
    if isinstance(value, float):
        return math.isnan(value)
    if isinstance(value, str):
        return value == ""
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def _text_fold(text: str) -> str:
    if text.isascii():
        return text.lower()
    return unicodedata.normalize("NFC", text).casefold()


def _integer_itemsize(dtype) -> int:
    size = getattr(dtype, "itemsize", None)
    if isinstance(size, int) and size > 0:
        return size
    numpy_dtype = getattr(dtype, "numpy_dtype", None)
    size = getattr(numpy_dtype, "itemsize", None)
    return size if isinstance(size, int) else 0


def _numeric_float_order(values: np.ndarray, direction: str) -> np.ndarray:
    missing = np.isnan(values)
    valid_idx = np.flatnonzero(~missing)
    missing_idx = np.flatnonzero(missing)
    if len(valid_idx) <= 1:
        return np.concatenate((valid_idx, missing_idx)).astype(np.intp, copy=False)
    valid_vals = values[valid_idx]
    key_vals = valid_vals if direction == ASCENDING else -valid_vals
    sorted_valid = valid_idx[np.argsort(key_vals, kind="mergesort")]
    return np.concatenate((sorted_valid, missing_idx)).astype(np.intp, copy=False)


def _compute_order_for_indices(series: pd.Series, direction: str = ASCENDING,
                               indices: np.ndarray | None = None) -> np.ndarray:
    """Compute a stable permutation of positions ``0..len-1`` for ``series`` (optionally reindexed by ``indices``)."""
    if direction not in DIRECTIONS:
        raise ValueError(sort_text("err.direction"))
    length = len(series) if indices is None else len(indices)
    if length <= 1:
        return np.arange(length, dtype=np.intp)

    dtype = series.dtype
    reverse = direction == DESCENDING
    if pd.api.types.is_numeric_dtype(dtype) and not pd.api.types.is_bool_dtype(dtype):
        if pd.api.types.is_integer_dtype(dtype) and _integer_itemsize(dtype) >= 8:
            # Guard 64-bit integer precision (both numpy int64/uint64 and pandas Int64/UInt64) outside 2**53.
            non_na = series.dropna()
            if not non_na.empty:
                lo = int(non_na.min())
                hi = int(non_na.max())
                if lo < -_MAX_EXACT_FLOAT_INT or hi > _MAX_EXACT_FLOAT_INT:
                    raw_list = series.tolist()
                    seq = raw_list if indices is None else [raw_list[i] for i in indices]
                    items = []
                    missing = []
                    for idx, val in enumerate(seq):
                        if _is_missing_scalar(val):
                            missing.append(idx)
                        else:
                            items.append((idx, int(val)))
                    items.sort(key=itemgetter(1), reverse=reverse)
                    return np.asarray([idx for idx, _ in items] + missing, dtype=np.intp)
        values = series.to_numpy(dtype=np.float64, na_value=np.nan)
        if indices is not None:
            values = values[indices]
        return _numeric_float_order(values, direction)

    raw_list = series.tolist()
    raw_values = raw_list if indices is None else [raw_list[i] for i in indices]

    # Check whether an object/categorical column stores purely numeric scalars (+ missing).
    if dtype == object or isinstance(dtype, pd.CategoricalDtype):
        all_numeric = True
        needs_exact_int = False
        for val in raw_values:
            if type(val) is str:
                if val:
                    all_numeric = False
                    break
                continue
            if _is_missing_scalar(val):
                continue
            if isinstance(val, bool) or not isinstance(val, (int, float, np.number)):
                all_numeric = False
                break
            if isinstance(val, (int, np.integer)) and (int(val) < -_MAX_EXACT_FLOAT_INT or int(val) > _MAX_EXACT_FLOAT_INT):
                needs_exact_int = True
        if all_numeric:
            if needs_exact_int:
                items = []
                missing = []
                for idx, val in enumerate(raw_values):
                    if _is_missing_scalar(val):
                        missing.append(idx)
                    elif isinstance(val, (int, np.integer)):
                        items.append((idx, int(val)))
                    else:
                        items.append((idx, float(val)))
                items.sort(key=itemgetter(1), reverse=reverse)
                return np.asarray([idx for idx, _ in items] + missing, dtype=np.intp)
            float_vals = np.array(
                [np.nan if _is_missing_scalar(v) else float(v) for v in raw_values],
                dtype=np.float64,
            )
            return _numeric_float_order(float_vals, direction)

    # Pure string (+ missing) fast path: fold unique strings once, assign integer ranks, stable C mergesort.
    folded_per_row: list[str | None] = [None] * length
    missing_idx_list: list[int] = []
    valid_idx_list: list[int] = []
    fold_cache: dict[str, str] = {}
    has_mixed_non_str = False
    for idx, val in enumerate(raw_values):
        if type(val) is str:
            if val:
                folded = fold_cache.get(val)
                if folded is None:
                    folded = val.lower() if val.isascii() else unicodedata.normalize("NFC", val).casefold()
                    fold_cache[val] = folded
                folded_per_row[idx] = folded
                valid_idx_list.append(idx)
            else:
                missing_idx_list.append(idx)
        elif _is_missing_scalar(val):
            missing_idx_list.append(idx)
        elif isinstance(val, str):
            if val:
                folded = fold_cache.get(val)
                if folded is None:
                    folded = val.lower() if val.isascii() else unicodedata.normalize("NFC", val).casefold()
                    fold_cache[val] = folded
                folded_per_row[idx] = folded
                valid_idx_list.append(idx)
            else:
                missing_idx_list.append(idx)
        else:
            has_mixed_non_str = True
            break

    if has_mixed_non_str:
        # Compare heterogeneous non-missing scalars safely by category then normalized value.
        safe_items = []
        missing = []
        for idx, val in enumerate(raw_values):
            if _is_missing_scalar(val):
                missing.append(idx)
            elif isinstance(val, (int, np.integer)) and not isinstance(val, bool):
                safe_items.append((idx, (0, int(val))))
            elif isinstance(val, (float, np.floating)):
                safe_items.append((idx, (0, float(val))))
            else:
                safe_items.append((idx, (1, _text_fold(str(val)))))
        safe_items.sort(key=itemgetter(1), reverse=reverse)
        return np.asarray([idx for idx, _ in safe_items] + missing, dtype=np.intp)

    if len(valid_idx_list) <= 1:
        return np.asarray(valid_idx_list + missing_idx_list, dtype=np.intp)

    unique_folded = sorted(set(fold_cache.values()))
    if reverse:
        rank_of = {text: -rank for rank, text in enumerate(unique_folded)}
    else:
        rank_of = {text: rank for rank, text in enumerate(unique_folded)}
    valid_arr = np.asarray(valid_idx_list, dtype=np.intp)
    ranks = np.fromiter((rank_of[folded_per_row[i]] for i in valid_idx_list), dtype=np.intp, count=len(valid_idx_list))
    sorted_valid = valid_arr[np.argsort(ranks, kind="mergesort")]
    if not missing_idx_list:
        return sorted_valid
    return np.concatenate((sorted_valid, np.asarray(missing_idx_list, dtype=np.intp))).astype(np.intp, copy=False)


def compute_sort_order(series: pd.Series, direction: str = ASCENDING) -> np.ndarray:
    """Compute a stable row-index permutation placing missing values last in both directions."""
    return _compute_order_for_indices(series, direction, None)


def compute_multi_sort_order(raw: pd.DataFrame, levels: Sequence[SortLevel]) -> np.ndarray:
    """Compose stable single-key sorts from the last level back to the primary level."""
    length = len(raw)
    if length <= 1 or not levels:
        return np.arange(length, dtype=np.intp)
    order = _compute_order_for_indices(raw.iloc[:, levels[-1].raw_column], levels[-1].direction, None)
    for level in reversed(levels[:-1]):
        step = _compute_order_for_indices(raw.iloc[:, level.raw_column], level.direction, order)
        order = order[step]
    return order


def _normalize_plan_levels(key, direction: str, keys) -> Sequence:
    if keys is not None:
        return keys
    if isinstance(key, Sequence) and not isinstance(key, (str, bytes)):
        return key
    if key is None:
        return ()
    return ((key, direction),)


def _validate_order_and_inverse(order, inverse, length: int) -> tuple[np.ndarray, np.ndarray, int]:
    order_arr = validate_permutation(order, length)
    inv_arr = validate_permutation(inverse, length)
    identity = np.arange(length, dtype=np.intp)
    if length and not np.array_equal(inv_arr[order_arr], identity):
        raise ValueError(sort_text("err.invalid_plan"))
    moved_rows = int(np.count_nonzero(order_arr != identity))
    return order_arr, inv_arr, moved_rows


def plan_row_sort(dataset, key=None, direction: str = ASCENDING, *, keys=None, locked: bool = False,
                  reorder_allowed: bool = True, source_revision: int | None = None) -> RowSortPlan:
    """Validate worksheet state and 1..5 sort levels, then compute the stable permutation and its inverse."""
    if locked:
        raise ValueError(sort_text("err.locked"))
    if not reorder_allowed:
        raise ValueError(sort_text("err.reorder_unavailable"))
    raw_levels = _normalize_plan_levels(key, direction, keys)
    levels = validate_sort_levels(dataset, raw_levels)
    length = len(dataset.raw)
    order = validate_permutation(compute_multi_sort_order(dataset.raw, levels), length)
    inverse = np.empty(length, dtype=np.intp)
    if length:
        inverse[order] = np.arange(length, dtype=np.intp)
    order, inverse, moved_rows = _validate_order_and_inverse(order, inverse, length)
    primary = levels[0]
    return RowSortPlan(
        key_name=primary.key_name,
        raw_column=primary.raw_column,
        display_column=primary.display_column,
        direction=primary.direction,
        row_count=length,
        order=order,
        inverse=inverse,
        changed=moved_rows > 0,
        levels=levels,
        moved_rows=moved_rows,
        source_revision=source_revision,
    )


def validate_row_sort_plan(dataset, plan: RowSortPlan) -> RowSortPlan:
    """Revalidate every level, permutation, and inverse of ``plan`` against ``dataset``."""
    if not isinstance(plan, RowSortPlan):
        raise ValueError(sort_text("err.invalid_plan"))
    length = len(dataset.raw)
    if plan.row_count != length:
        raise ValueError(sort_text("err.stale"))
    raw_levels = plan.levels if plan.levels else ((plan.key_name, plan.direction),)
    validated_levels = validate_sort_levels(dataset, raw_levels)
    if plan.levels:
        for given, current in zip(plan.levels, validated_levels):
            if given.raw_column != current.raw_column:
                raise ValueError(sort_text("err.stale"))
            if given.column_id and current.column_id and given.column_id != current.column_id:
                raise ValueError(sort_text("err.stale"))
    primary = validated_levels[0]
    if plan.key_name != primary.key_name or plan.direction != primary.direction:
        raise ValueError(sort_text("err.invalid_plan"))
    order_arr, inv_arr, moved_rows = _validate_order_and_inverse(plan.order, plan.inverse, length)
    changed = moved_rows > 0
    if (
        plan.order is order_arr
        and plan.inverse is inv_arr
        and plan.changed == changed
        and plan.levels == validated_levels
        and plan.moved_rows == moved_rows
        and plan.raw_column == primary.raw_column
        and plan.display_column == primary.display_column
    ):
        return plan
    return RowSortPlan(
        key_name=primary.key_name,
        raw_column=primary.raw_column,
        display_column=primary.display_column,
        direction=primary.direction,
        row_count=length,
        order=order_arr,
        inverse=inv_arr,
        changed=changed,
        levels=validated_levels,
        moved_rows=moved_rows,
        source_revision=plan.source_revision,
    )


def remap_selection_after_sort(inverse: np.ndarray, length: int, box, current_row: int | None,
                               current_col: int | None):
    """Return ``(top, left, bottom, right, active_row, active_col)`` following the moved rows.

    If a multi-row contiguous selection scatters across non-adjacent rows, avoid stretching
    selection over unrelated rows by focusing only on the moved active cell's row/columns.
    """
    if length <= 0:
        return None
    active_row = int(inverse[current_row]) if current_row is not None and 0 <= current_row < length else None
    active_col = current_col if current_col is not None and current_col >= 0 else 0
    if box is None:
        if active_row is None:
            return None
        return (active_row, active_col, active_row, active_col, active_row, active_col)
    top, left, bottom, right = box
    if top >= length:
        if active_row is None:
            return None
        return (active_row, active_col, active_row, active_col, active_row, active_col)
    clamped_bottom = min(bottom, length - 1)
    mapped = sorted(int(inverse[row]) for row in range(max(0, top), clamped_bottom + 1))
    if not mapped:
        return None
    is_contiguous = (mapped[-1] - mapped[0] + 1) == len(mapped)
    if is_contiguous:
        target_row = active_row if active_row is not None and mapped[0] <= active_row <= mapped[-1] else mapped[0]
        return (mapped[0], left, mapped[-1], right, target_row, active_col)
    focus_row = active_row if active_row is not None else mapped[0]
    focus_col = max(left, min(right, active_col))
    return (focus_row, left, focus_row, right, focus_row, focus_col)


def remap_selection_ranges_after_sort(inverse: np.ndarray, length: int, ranges,
                                      current_row: int | None, current_col: int | None):
    """Remap one or more selection ranges ``[(top, left, bottom, right), ...]`` without grabbing unrelated rows.

    Returns ``(mapped_ranges, active_row, active_col)`` or ``None``.
    """
    if length <= 0:
        return None
    clean = [
        (max(0, int(top)), int(left), min(int(bottom), length - 1), int(right))
        for top, left, bottom, right in (ranges or ())
        if int(top) < length and int(bottom) >= 0 and int(left) <= int(right)
    ]
    if not clean:
        single = remap_selection_after_sort(inverse, length, None, current_row, current_col)
        if single is None:
            return None
        top, left, bottom, right, active_row, active_col = single
        return ([(top, left, bottom, right)], active_row, active_col)
    if len(clean) == 1:
        single = remap_selection_after_sort(inverse, length, clean[0], current_row, current_col)
        if single is None:
            return None
        top, left, bottom, right, active_row, active_col = single
        return ([(top, left, bottom, right)], active_row, active_col)

    active_row = int(inverse[current_row]) if current_row is not None and 0 <= current_row < length else None
    active_col = current_col if current_col is not None and current_col >= 0 else clean[0][1]

    by_cols: dict[tuple[int, int], set[int]] = {}
    total_selected_rows = 0
    for top, left, bottom, right in clean:
        span = bottom - top + 1
        total_selected_rows += span
        if total_selected_rows > _MAX_REMAPPED_RANGES * 4:
            focus_row = active_row if active_row is not None else int(inverse[clean[0][0]])
            return ([(focus_row, active_col, focus_row, active_col)], focus_row, active_col)
        target = by_cols.setdefault((left, right), set())
        for row in range(top, bottom + 1):
            target.add(int(inverse[row]))

    coalesced: list[tuple[int, int, int, int]] = []
    for (left, right), rows in sorted(by_cols.items()):
        ordered = sorted(rows)
        if not ordered:
            continue
        start = prev = ordered[0]
        for r in ordered[1:]:
            if r == prev + 1:
                prev = r
            else:
                coalesced.append((start, left, prev, right))
                start = prev = r
        coalesced.append((start, left, prev, right))
        if len(coalesced) > _MAX_REMAPPED_RANGES:
            focus_row = active_row if active_row is not None else coalesced[0][0]
            return ([(focus_row, active_col, focus_row, active_col)], focus_row, active_col)

    coalesced.sort()
    focus_row = active_row if active_row is not None else coalesced[0][0]
    return (coalesced, focus_row, active_col)
