"""Typed, exact, incremental duplicate-row detection and TSV export for worksheets.

Keys are ordered tuples of 1..5 distinct worksheet columns identified by persistent column identity.
Values are compared by actual typed content (never formatted display labels):
- Equal numbers match (including 0, 0.0, and -0.0; exact integer/float equality without rounding).
- Text is compared literally without stripping whitespace or normalizing accents; optional Unicode
  ``casefold()`` handles case-insensitive matching (e.g. ``Straße`` == ``STRASSE``).
- Booleans, dates/datetimes, timedeltas, text, numbers, and missing positions never collide.
- Valid calculated formula columns participate with their computed values.
- An excluded cell or formula error in any key column makes that row non-comparable (discarded);
  exclusions in non-key columns are ignored.
- Rows completely missing all key values are skipped and counted as discarded.
- Partially empty keys are discarded by default, or matched with a distinct missing sentinel when
  ``include_partial_empty`` is enabled (never colliding with ``"NA"``, ``""``, or ``0``).
- With ``visible_only=True``, view-filtered hidden rows are excluded before counting discarded rows
  and duplicate groups.
"""
from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
import csv
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
import io
import math
from typing import Any

import numpy as np
import pandas as pd

from .conditional_formatting import FORMULA_ERROR
from .data import formula, formula_calculation_order, formula_column_references
from .grid_headings import column_label
from .i18n import active_language
from .worksheet_column_identity import current_ids

MAX_KEY_COLUMNS = 5
DEFAULT_CHUNK = 4096

_TAG_MISSING = 0
_TAG_BOOL = 1
_TAG_NUMBER = 2
_TAG_STR = 3
_TAG_DATETIME = 4
_TAG_DATE = 5
_TAG_TIMEDELTA = 6
_TAG_OTHER = 7

_MISSING_KEY = (_TAG_MISSING,)
_INVALID_CELL = object()


_TEXT: dict[str, tuple[str, str]] = {
    "title": ("Find duplicate rows", "Trova righe duplicate"),
    "sheet_label": ("Worksheet:", "Foglio:"),
    "active_keys_label": ("Active keys:", "Chiavi attive:"),
    "active_keys_none": ("None", "Nessuna"),
    "keys_section": ("Key columns (1–5)", "Colonne chiave (1–5)"),
    "key_col_a11y": ("Key {level}: column", "Chiave {level}: colonna"),
    "add_key": ("Add key", "Aggiungi chiave"),
    "remove_key": ("Remove", "Rimuovi"),
    "move_up": ("Up", "Su"),
    "move_down": ("Down", "Giù"),
    "opt_ignore_case": ("Ignore case", "Ignora maiuscole e minuscole"),
    "opt_include_partial": ("Include partially empty keys", "Includi chiavi parzialmente vuote"),
    "opt_visible_only": ("Visible rows only", "Solo righe visibili"),
    "opt_subsequent_only": ("Subsequent only", "Solo successive"),
    "btn_find": ("Find", "Trova"),
    "btn_previous": ("Previous", "Precedente"),
    "btn_previous_tip": ("Go to the previous duplicate occurrence (Shift+F3)", "Vai all'occorrenza duplicata precedente (Shift+F3)"),
    "btn_next": ("Next", "Successiva"),
    "btn_next_tip": ("Go to the next duplicate occurrence (F3)", "Vai all'occorrenza duplicata successiva (F3)"),
    "btn_stop": ("Stop", "Ferma"),
    "btn_copy": ("Copy list", "Copia elenco"),
    "btn_confirm": ("Keep destination", "Conferma"),
    "btn_cancel": ("Cancel", "Annulla"),
    "col_group": ("Group", "Gruppo"),
    "col_row": ("Row", "Riga"),
    "col_occurrence": ("Occurrence", "Occorrenza"),
    "col_first_row": ("First row", "Prima riga"),
    "col_group_size": ("Group size", "Dimensione gruppo"),
    "role_first": ("First", "Prima"),
    "role_subsequent": ("Subsequent", "Successiva"),
    "role_first_pos": ("First (1/{size})", "Prima (1/{size})"),
    "role_subsequent_pos": ("Subsequent ({pos}/{size})", "Successiva ({pos}/{size})"),
    "role_hidden_suffix": (" · Hidden", " · Nascosta"),
    "missing_display": ("(empty)", "(vuota)"),
    "unavailable_prefix": ("[Unavailable] {label}", "[Non disponibile] {label}"),
    "frozen_notice": (
        "This worksheet is frozen: duplicate inspection and navigation are read-only.",
        "Questo foglio è congelato: ricerca e navigazione dei duplicati sono in sola lettura.",
    ),
    "filter_scope_all": (
        "Row filter active ({hidden:,} of {total:,} rows hidden): all rows are compared; hidden matches are marked and skipped when navigating.",
        "Filtro righe attivo ({hidden:,} righe nascoste su {total:,}): tutte le righe partecipano al confronto; le righe nascoste sono indicate e saltate durante lo spostamento.",
    ),
    "filter_scope_visible": (
        "Row filter active ({visible:,} of {total:,} rows visible, {hidden:,} hidden): only visible rows are compared.",
        "Filtro righe attivo ({visible:,} righe visibili su {total:,}, {hidden:,} nascoste): il confronto usa solo le righe visibili.",
    ),
    "summary_template": (
        "Groups: {groups:,} · Involved rows: {involved:,} · Subsequent: {subsequent:,} · Discarded: {discarded:,} · Hidden: {hidden:,}",
        "Gruppi: {groups:,} · Righe coinvolte: {involved:,} · Oltre la prima: {subsequent:,} · Scartate: {discarded:,} · Nascoste: {hidden:,}",
    ),
    "summary_idle": (
        "Choose 1 to 5 key columns and start Find.",
        "Scegli da 1 a 5 colonne chiave e avvia Trova.",
    ),
    "status_scanning": ("Scanning… {percent}%", "Scansione… {percent}%"),
    "status_stopped": ("Scan stopped.", "Scansione interrotta."),
    "status_none": ("No duplicate rows found.", "Nessuna riga duplicata trovata."),
    "status_ready": (
        "Found {groups:,} duplicate groups ({involved:,} rows).",
        "Trovati {groups:,} gruppi duplicati ({involved:,} righe).",
    ),
    "status_position": (
        "Occurrence {index:,} of {total:,} · cell {cell} (Group {group:,}, {role})",
        "Occorrenza {index:,} di {total:,} · cella {cell} (Gruppo {group:,}, {role})",
    ),
    "status_wrapped_end": (
        "Continued from the first occurrence.",
        "Ripreso dalla prima occorrenza.",
    ),
    "status_wrapped_start": (
        "Continued from the last occurrence.",
        "Ripreso dall'ultima occorrenza.",
    ),
    "status_none_visible": (
        "No matching row is visible under the active worksheet filter.",
        "Nessuna riga corrispondente è visibile con il filtro attivo del foglio.",
    ),
    "status_row_hidden": (
        "Row {row:,} is hidden by the active worksheet filter. The filter was not changed.",
        "La riga {row:,} è nascosta dal filtro attivo del foglio. Il filtro non è stato rimosso.",
    ),
    "status_copied": (
        "Copied {count:,} rows to the clipboard (TSV).",
        "Copiate {count:,} righe negli appunti (TSV).",
    ),
    "status_copy_empty": (
        "No rows to copy.",
        "Nessuna riga da copiare.",
    ),
    "status_stale": (
        "The worksheet, filter, or project changed: results were cleared. Run Find again.",
        "Il foglio, il filtro o il progetto è cambiato: indice invalidato. Riesegui Trova.",
    ),
    "status_no_sheet": (
        "Open a data worksheet with usable rows to find duplicates.",
        "Apri un foglio dati con righe utilizzabili per cercare duplicati.",
    ),
    "err.no_keys": (
        "Choose at least one key column.",
        "Scegli almeno una colonna chiave.",
    ),
    "err.too_many_keys": (
        "You can select at most {max_keys} key columns.",
        "Puoi selezionare al massimo {max_keys} colonne chiave.",
    ),
    "err.duplicate_key": (
        "Column “{column}” is selected more than once. Choose distinct columns.",
        "La colonna «{column}» è selezionata più volte. Scegli colonne distinte.",
    ),
    "err.column_unavailable": (
        "Column no longer available in this worksheet: {columns}.",
        "Colonna non più disponibile in questo foglio: {columns}.",
    ),
    "err.no_rows": (
        "This worksheet has no usable rows.",
        "Questo foglio non ha righe utilizzabili.",
    ),
}


def dup_text(key: str, /, **values: Any) -> str:
    """Return localized string for the duplicate-rows feature in the active UI language."""
    english, italian = _TEXT[key]
    text = italian if active_language() == "it" else english
    return text.format(**values) if values else text


@dataclass(frozen=True)
class KeyColumnOption:
    """Metadata for one selectable worksheet column, anchored by persistent column identity."""

    column_id: str
    name: str
    display_column: int
    visible_label: str
    disambiguated_label: str
    is_calculated: bool = False
    is_numeric: bool = False
    has_error: bool = False


@dataclass(frozen=True)
class DuplicateOptions:
    """Immutable configuration for a duplicate-row scan."""

    column_ids: tuple[str, ...]
    ignore_case: bool = False
    include_partial_empty: bool = False
    visible_only: bool = False


@dataclass(frozen=True)
class DuplicateGroup:
    """One group of duplicate rows ordered by ascending worksheet row index (0-based)."""

    group_index: int  # 1-based group ordinal
    rows: tuple[int, ...]  # 0-based worksheet row indices in ascending sheet order

    @property
    def first_row(self) -> int:
        return self.rows[0]

    @property
    def size(self) -> int:
        return len(self.rows)

    @property
    def rows_1based(self) -> tuple[int, ...]:
        return tuple(r + 1 for r in self.rows)


@dataclass(frozen=True)
class DuplicateOccurrence:
    """One row entry inside a duplicate group."""

    group_index: int  # 1-based group ordinal
    row: int  # 0-based worksheet row index
    first_row: int  # 0-based worksheet row index of the group's first occurrence
    occurrence_in_group: int  # 1-based position within the group
    group_size: int
    is_first: bool
    is_hidden: bool = False


@dataclass(frozen=True)
class DuplicateResult:
    """Complete immutable output of a duplicate-row scan."""

    options: DuplicateOptions
    key_columns: tuple[KeyColumnOption, ...]
    groups: tuple[DuplicateGroup, ...]
    occurrences: tuple[DuplicateOccurrence, ...]
    subsequent_occurrences: tuple[DuplicateOccurrence, ...]
    discarded_rows: tuple[int, ...]
    hidden_rows: tuple[int, ...]
    total_rows: int
    comparable_rows: int
    _key_snapshots: tuple[tuple[Any, ...], ...] = ()

    @property
    def group_count(self) -> int:
        return len(self.groups)

    @property
    def involved_count(self) -> int:
        return len(self.occurrences)

    @property
    def subsequent_count(self) -> int:
        return len(self.subsequent_occurrences)

    @property
    def hidden_match_count(self) -> int:
        return sum(1 for occ in self.occurrences if occ.is_hidden)

    def raw_key_value(self, row: int, key_position: int) -> Any:
        if 0 <= key_position < len(self._key_snapshots):
            col = self._key_snapshots[key_position]
            if 0 <= row < len(col):
                return col[row]
        return None

    def stored_key_text(self, row: int, key_position: int) -> str:
        return stored_value_text(self.raw_key_value(row, key_position))


def _is_missing_scalar(value: Any) -> bool:
    if value is None or value is pd.NA or value is pd.NaT:
        return True
    if isinstance(value, str):
        return value == ""
    if isinstance(value, (float, np.floating)):
        return math.isnan(float(value))
    if isinstance(value, np.timedelta64):
        return bool(np.isnat(value))
    if isinstance(value, (bool, np.bool_, int, np.integer)):
        return False
    if isinstance(value, Decimal):
        return value.is_nan()
    try:
        na = pd.isna(value)
        return bool(na) if isinstance(na, (bool, np.bool_)) else False
    except (TypeError, ValueError):
        return False


def stored_value_text(value: Any) -> str:
    """Format a stored cell value at full precision without rounding or stripping spaces."""
    if value is _INVALID_CELL or value is FORMULA_ERROR:
        return ""
    if _is_missing_scalar(value):
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, (bool, np.bool_)):
        return "True" if bool(value) else "False"
    if isinstance(value, np.timedelta64):
        return str(value)
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    if isinstance(value, (float, np.floating)):
        number = float(value)
        if math.isnan(number):
            return ""
        text = str(number)
        if text == "-0.0":
            return "-0"
        return text.removesuffix(".0")
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, (pd.Timedelta, timedelta)):
        return str(value)
    return str(value)


def canonical_key_value(value: Any, *, ignore_case: bool = False) -> Any:
    """Convert one cell value to a typed, exact, hashable key component.

    Returns ``_MISSING_KEY`` for missing values, ``_INVALID_CELL`` for formula errors,
    or a ``(tag, canonical)`` tuple that guarantees zero cross-type collisions and exact equality.
    """
    if value is FORMULA_ERROR or isinstance(value, BaseException):
        return _INVALID_CELL
    if value is None or value is pd.NA or value is pd.NaT:
        return _MISSING_KEY
    if isinstance(value, str):
        if value == "":
            return _MISSING_KEY
        return (_TAG_STR, value.casefold() if ignore_case else value)
    if isinstance(value, (bool, np.bool_)):
        return (_TAG_BOOL, bool(value))
    # NumPy durations are also np.integer. Preserve their unit and avoid a
    # nanosecond conversion, which overflows for long durations.
    if isinstance(value, (pd.Timedelta, timedelta, np.timedelta64)):
        return _MISSING_KEY if pd.isna(value) else (_TAG_TIMEDELTA, pd.Timedelta(value))
    if isinstance(value, (int, np.integer)):
        return (_TAG_NUMBER, int(value))
    if isinstance(value, (float, np.floating)):
        number = float(value)
        if math.isnan(number):
            return _MISSING_KEY
        if math.isinf(number):
            return (_TAG_NUMBER, number)
        if number == 0.0:
            return (_TAG_NUMBER, 0)
        if number.is_integer():
            return (_TAG_NUMBER, int(number))
        return (_TAG_NUMBER, number)
    if isinstance(value, Decimal):
        # Decimal already hashes by numeric value. normalize() would round to
        # the active context and silently group distinct high-precision keys.
        return _MISSING_KEY if value.is_nan() else (_TAG_NUMBER, value)
    if isinstance(value, (pd.Timestamp, datetime, np.datetime64)):
        if pd.isna(value):
            return _MISSING_KEY
        ts = pd.Timestamp(value)
        if ts.tzinfo is not None:
            return (_TAG_DATETIME, True, ts.tz_convert("UTC"))
        return (_TAG_DATETIME, False, ts)
    if isinstance(value, date):
        return (_TAG_DATE, value.year, value.month, value.day)
    try:
        na = pd.isna(value)
        if isinstance(na, (bool, np.bool_)) and bool(na):
            return _MISSING_KEY
    except (TypeError, ValueError):
        pass
    try:
        hash(value)
        return (_TAG_OTHER, type(value).__qualname__, value)
    except TypeError:
        return (_TAG_OTHER, type(value).__qualname__, repr(value))


def duplicate_source_frame(
    dataset,
) -> tuple[pd.DataFrame, list[str], dict[int, str], frozenset[tuple[int, int]]]:
    """Return worksheet frame (source + calculated values), column tokens, formula errors, and excluded cells."""
    identities = current_ids(dataset.raw, dataset.formulas)
    excluded = frozenset(dataset.worksheet_excluded)
    if not dataset.formulas and dataset.column_order is None:
        frame = dataset.raw
        tokens = [identities[name] for name in frame.columns]
        return frame, tokens, {}, excluded
    try:
        frame = dataset.frame(mask_excluded=False)
        if dataset.raw.attrs.get("xy_axis", {}).get("mode") in ("dates", "elapsed"):
            x_col = dataset.raw.attrs["worksheet_roles"]["x"][0]
            frame[x_col] = dataset.raw[x_col]
        tokens = [identities[name] for name in frame.columns]
        return frame, tokens, {}, excluded
    except Exception:
        computed = dataset.raw.copy()
        masked_columns = {column for _, column in dataset.excluded} if dataset.formulas else set()
        for column in masked_columns:
            if 0 <= column < len(computed.columns):
                original = computed.iloc[:, column]
                if pd.api.types.is_integer_dtype(original) or pd.api.types.is_bool_dtype(original):
                    computed.isetitem(column, original.convert_dtypes())
        if masked_columns:
            for row, column in dataset.excluded:
                if 0 <= row < len(computed) and 0 <= column < len(computed.columns):
                    computed.iat[row, column] = pd.NA
        try:
            order = formula_calculation_order(tuple(dataset.formulas.items()))
        except Exception:
            order = tuple(dataset.formulas)
        failed: dict[str, str] = {}
        for name in order:
            expr = dataset.formulas[name]
            refs = formula_column_references(expr, worksheet_columns=dataset.columns)
            dep_error = next((failed[ref] for ref in refs if ref in failed), None)
            if dep_error is not None:
                failed[name] = dep_error
                computed[name] = np.nan
                continue
            try:
                computed[name] = formula(computed, expr, info=dataset.info)
            except Exception as exc:
                failed[name] = str(exc) or name
                computed[name] = np.nan
        columns_data = {}
        for name in dataset.columns:
            if name in dataset.raw.columns:
                columns_data[name] = dataset.raw[name]
            elif name in computed.columns:
                columns_data[name] = computed[name]
            else:
                columns_data[name] = pd.Series(np.nan, index=dataset.raw.index)
        frame = pd.DataFrame(columns_data, index=dataset.raw.index)
        tokens = [identities[name] for name in frame.columns]
        errors = {index: failed[name] for index, name in enumerate(frame.columns) if name in failed}
        return frame, tokens, errors, excluded


def available_key_columns(
    dataset,
    *,
    frame: pd.DataFrame | None = None,
    column_tokens: Sequence[str] | None = None,
    formula_errors: Mapping[int, str] | None = None,
) -> list[KeyColumnOption]:
    """List selectable worksheet columns in visible order with persistent IDs and disambiguated titles."""
    if frame is None or column_tokens is None or formula_errors is None:
        src_frame, src_tokens, src_errors, _ = duplicate_source_frame(dataset)
        frame = src_frame if frame is None else frame
        column_tokens = src_tokens if column_tokens is None else column_tokens
        formula_errors = src_errors if formula_errors is None else formula_errors

    formulas = set(dataset.formulas)
    captions = getattr(getattr(dataset, "worksheet_titles", None), "columns", None) or {}
    visible_names: list[str] = []
    raw_entries: list[tuple[str, str, int, str, bool, bool, bool]] = []
    for display_col, name in enumerate(frame.columns):
        str_name = str(name)
        col_id = column_tokens[display_col] if display_col < len(column_tokens) else ""
        is_calc = str_name in formulas
        visible = str(captions.get(col_id) or str_name)
        if is_calc and not visible.startswith("ƒx"):
            visible_display = f"ƒx {visible}"
        else:
            visible_display = visible
        series = frame.iloc[:, display_col]
        is_num = bool(pd.api.types.is_numeric_dtype(series.dtype) and not pd.api.types.is_bool_dtype(series.dtype))
        has_err = display_col in formula_errors
        visible_names.append(visible_display)
        raw_entries.append((col_id, str_name, display_col, visible_display, is_calc, is_num, has_err))

    counts: dict[str, int] = {}
    for label in visible_names:
        counts[label] = counts.get(label, 0) + 1

    options: list[KeyColumnOption] = []
    for col_id, str_name, display_col, visible_display, is_calc, is_num, has_err in raw_entries:
        if counts[visible_display] > 1:
            letter = column_label(display_col)
            if str_name != visible_display and not is_calc:
                disambiguated = f"{visible_display} ({letter} · {str_name})"
            else:
                disambiguated = f"{visible_display} ({letter})"
        else:
            disambiguated = visible_display
        options.append(
            KeyColumnOption(
                column_id=col_id,
                name=str_name,
                display_column=display_col,
                visible_label=visible_display,
                disambiguated_label=disambiguated,
                is_calculated=is_calc,
                is_numeric=is_num,
                has_error=has_err,
            )
        )
    return options


def validate_duplicate_options(
    options: DuplicateOptions,
    columns: Sequence[KeyColumnOption],
    *,
    unavailable_labels: Mapping[str, str] = (),
) -> tuple[KeyColumnOption, ...]:
    """Validate 1..5 distinct available key columns and return resolved ``KeyColumnOption`` tuple."""
    ids = tuple(options.column_ids)
    if not ids:
        raise ValueError(dup_text("err.no_keys"))
    if len(ids) > MAX_KEY_COLUMNS:
        raise ValueError(dup_text("err.too_many_keys", max_keys=MAX_KEY_COLUMNS))

    by_id = {opt.column_id: opt for opt in columns}
    missing = [unavailable_labels.get(cid, cid) for cid in ids if cid not in by_id]
    if missing:
        raise ValueError(dup_text("err.column_unavailable", columns=", ".join(missing)))

    seen: set[str] = set()
    resolved: list[KeyColumnOption] = []
    for cid in ids:
        opt = by_id[cid]
        if cid in seen:
            raise ValueError(dup_text("err.duplicate_key", column=opt.disambiguated_label))
        seen.add(cid)
        resolved.append(opt)
    return tuple(resolved)


def _extract_column_values(series: pd.Series) -> tuple[Any, ...]:
    """Snapshot column values into an immutable Python tuple preserving exact scalar types."""
    array = series.array
    dtype = series.dtype
    if pd.api.types.is_bool_dtype(dtype):
        if hasattr(array, "_data") and hasattr(array, "_mask"):
            data, mask = array._data, array._mask
            return tuple(None if m else bool(v) for v, m in zip(data, mask))
        return tuple(bool(v) if not pd.isna(v) else None for v in series.to_numpy(dtype=object, copy=False))
    if isinstance(dtype, pd.StringDtype):
        return tuple(None if v is pd.NA or v is None else str(v) for v in series.to_numpy(dtype=object, na_value=None))
    if pd.api.types.is_integer_dtype(dtype) and not isinstance(dtype, pd.CategoricalDtype):
        if hasattr(array, "_data") and hasattr(array, "_mask"):
            data, mask = array._data, array._mask
            return tuple(None if m else int(v) for v, m in zip(data, mask))
        return tuple(int(v) for v in series.to_numpy(copy=False))
    if pd.api.types.is_float_dtype(dtype):
        if hasattr(array, "_data") and hasattr(array, "_mask"):
            data, mask = array._data, array._mask
            return tuple(None if m else float(v) for v, m in zip(data, mask))
        return tuple(float(v) for v in series.to_numpy(copy=False))
    return tuple(series.to_numpy(dtype=object, copy=False))


def _column_canonicalizer(series: pd.Series, *, ignore_case: bool):
    """Pick a fast per-value canonicalizer matching ``canonical_key_value`` semantics."""
    dtype = series.dtype
    if isinstance(dtype, pd.StringDtype):
        if ignore_case:
            return lambda v: _MISSING_KEY if (v is None or v == "") else (_TAG_STR, v.casefold())
        return lambda v: _MISSING_KEY if (v is None or v == "") else (_TAG_STR, v)
    if pd.api.types.is_integer_dtype(dtype) and not pd.api.types.is_bool_dtype(dtype):
        return lambda v: _MISSING_KEY if v is None else (_TAG_NUMBER, v)
    if pd.api.types.is_float_dtype(dtype):
        def _canon_float(v):
            if v is None or math.isnan(v):
                return _MISSING_KEY
            if math.isinf(v):
                return (_TAG_NUMBER, v)
            if v == 0.0:
                return (_TAG_NUMBER, 0)
            if v.is_integer():
                return (_TAG_NUMBER, int(v))
            return (_TAG_NUMBER, v)
        return _canon_float
    if pd.api.types.is_bool_dtype(dtype):
        return lambda v: _MISSING_KEY if v is None else (_TAG_BOOL, v)
    return lambda v: canonical_key_value(v, ignore_case=ignore_case)


class DuplicateScan:
    """Chunked, cancellable duplicate-row scan over a worksheet snapshot."""

    def __init__(
        self,
        frame: pd.DataFrame,
        column_tokens: Sequence[str],
        options: DuplicateOptions,
        *,
        key_options: Sequence[KeyColumnOption] | None = None,
        excluded_cells: Collection[tuple[int, int]] = (),
        formula_errors: Mapping[int, str] = (),
        hidden_mask: Sequence[bool] | np.ndarray | None = None,
        chunk: int = DEFAULT_CHUNK,
    ):
        self.options = options
        self.total_rows = len(frame)
        self.chunk = max(1, int(chunk))

        if key_options is None:
            built_options = []
            for pos, (name, token) in enumerate(zip(frame.columns, column_tokens)):
                series = frame.iloc[:, pos]
                is_num = bool(
                    pd.api.types.is_numeric_dtype(series.dtype) and not pd.api.types.is_bool_dtype(series.dtype)
                )
                built_options.append(
                    KeyColumnOption(
                        column_id=token,
                        name=str(name),
                        display_column=pos,
                        visible_label=str(name),
                        disambiguated_label=str(name),
                        is_calculated=False,
                        is_numeric=is_num,
                        has_error=pos in formula_errors,
                    )
                )
            key_options = built_options

        self.key_columns = validate_duplicate_options(options, key_options)
        self._key_count = len(self.key_columns)

        # Snapshot key columns once so the scan never touches mutable DataFrames during steps.
        self._snapshots: tuple[tuple[Any, ...], ...] = tuple(
            _extract_column_values(frame.iloc[:, opt.display_column]) for opt in self.key_columns
        )
        self._canonicalizers = tuple(
            _column_canonicalizer(frame.iloc[:, opt.display_column], ignore_case=options.ignore_case)
            for opt in self.key_columns
        )
        self._col_has_error: tuple[bool, ...] = tuple(
            opt.display_column in formula_errors for opt in self.key_columns
        )
        self._any_col_error = any(self._col_has_error)

        # Only exclusions in key columns discard rows; exclusions in other columns are ignored.
        key_col_map = {opt.display_column: idx for idx, opt in enumerate(self.key_columns)}
        excl_rows: set[int] = set()
        for row_idx, col_idx in excluded_cells:
            if col_idx in key_col_map and 0 <= row_idx < self.total_rows:
                excl_rows.add(int(row_idx))
        self._excluded_rows = frozenset(excl_rows)

        if hidden_mask is not None:
            mask_arr = np.asarray(hidden_mask, dtype=bool)
            if len(mask_arr) >= self.total_rows:
                self._hidden_flags: tuple[bool, ...] | None = tuple(bool(x) for x in mask_arr[: self.total_rows])
            else:
                padded = [bool(x) for x in mask_arr] + [False] * (self.total_rows - len(mask_arr))
                self._hidden_flags = tuple(padded)
        else:
            self._hidden_flags = None

        self._buckets: dict[tuple[Any, ...], list[int]] = {}
        self._discarded: list[int] = []
        self._hidden: list[int] = []
        self._comparable_count = 0
        self.position = 0
        self.done = self.total_rows == 0
        self.result: DuplicateResult | None = None
        if self.done:
            self._finalize()

    @property
    def progress(self) -> float:
        if self.done or self.total_rows <= 0:
            return 1.0
        return min(1.0, self.position / self.total_rows)

    def step(self) -> bool:
        """Process one chunk of rows; return True once the complete ``result`` is ready."""
        if self.done:
            return True
        start = self.position
        stop = min(self.total_rows, start + self.chunk)

        hidden_flags = self._hidden_flags
        visible_only = self.options.visible_only
        include_partial = self.options.include_partial_empty
        excluded_rows = self._excluded_rows
        any_col_error = self._any_col_error
        snapshots = self._snapshots
        canon_fns = self._canonicalizers
        key_count = self._key_count
        buckets = self._buckets
        discarded = self._discarded
        hidden_out = self._hidden
        missing_key = _MISSING_KEY
        invalid_cell = _INVALID_CELL

        if any_col_error:
            for row in range(start, stop):
                if hidden_flags is not None and hidden_flags[row]:
                    hidden_out.append(row)
                    if visible_only:
                        continue
                discarded.append(row)
        elif key_count == 1:
            col0 = snapshots[0]
            fn0 = canon_fns[0]
            for row in range(start, stop):
                if hidden_flags is not None and hidden_flags[row]:
                    hidden_out.append(row)
                    if visible_only:
                        continue
                if row in excluded_rows:
                    discarded.append(row)
                    continue
                part0 = fn0(col0[row])
                if part0 is invalid_cell or part0 is missing_key:
                    discarded.append(row)
                    continue
                self._comparable_count += 1
                key = (part0,)
                group = buckets.get(key)
                if group is None:
                    buckets[key] = [row]
                else:
                    group.append(row)
        elif key_count == 2:
            col0, col1 = snapshots[0], snapshots[1]
            fn0, fn1 = canon_fns[0], canon_fns[1]
            for row in range(start, stop):
                if hidden_flags is not None and hidden_flags[row]:
                    hidden_out.append(row)
                    if visible_only:
                        continue
                if row in excluded_rows:
                    discarded.append(row)
                    continue
                p0 = fn0(col0[row])
                if p0 is invalid_cell:
                    discarded.append(row)
                    continue
                p1 = fn1(col1[row])
                if p1 is invalid_cell:
                    discarded.append(row)
                    continue
                m0 = p0 is missing_key
                m1 = p1 is missing_key
                if m0 and m1:
                    discarded.append(row)
                    continue
                if (m0 or m1) and not include_partial:
                    discarded.append(row)
                    continue
                self._comparable_count += 1
                key = (p0, p1)
                group = buckets.get(key)
                if group is None:
                    buckets[key] = [row]
                else:
                    group.append(row)
        else:
            for row in range(start, stop):
                if hidden_flags is not None and hidden_flags[row]:
                    hidden_out.append(row)
                    if visible_only:
                        continue
                if row in excluded_rows:
                    discarded.append(row)
                    continue
                parts = []
                missing_count = 0
                invalid = False
                for k in range(key_count):
                    part = canon_fns[k](snapshots[k][row])
                    if part is invalid_cell:
                        invalid = True
                        break
                    if part is missing_key:
                        missing_count += 1
                    parts.append(part)
                if invalid or missing_count == key_count or (missing_count > 0 and not include_partial):
                    discarded.append(row)
                    continue
                self._comparable_count += 1
                key = tuple(parts)
                group = buckets.get(key)
                if group is None:
                    buckets[key] = [row]
                else:
                    group.append(row)

        self.position = stop
        if stop >= self.total_rows:
            self.done = True
            self._finalize()
        return self.done

    def _finalize(self) -> None:
        hidden_set = frozenset(self._hidden) if self._hidden else frozenset()
        groups: list[DuplicateGroup] = []
        occurrences: list[DuplicateOccurrence] = []
        subsequent: list[DuplicateOccurrence] = []

        # Python dict preserves insertion order; scanning rows 0..N-1 orders groups by first row
        # and rows inside each group in ascending worksheet order.
        group_ordinal = 0
        for rows in self._buckets.values():
            if len(rows) < 2:
                continue
            group_ordinal += 1
            row_tuple = tuple(rows)
            first = row_tuple[0]
            size = len(row_tuple)
            groups.append(DuplicateGroup(group_index=group_ordinal, rows=row_tuple))
            for pos, row_idx in enumerate(row_tuple, start=1):
                occ = DuplicateOccurrence(
                    group_index=group_ordinal,
                    row=row_idx,
                    first_row=first,
                    occurrence_in_group=pos,
                    group_size=size,
                    is_first=(pos == 1),
                    is_hidden=(row_idx in hidden_set),
                )
                occurrences.append(occ)
                if pos > 1:
                    subsequent.append(occ)

        self.result = DuplicateResult(
            options=self.options,
            key_columns=self.key_columns,
            groups=tuple(groups),
            occurrences=tuple(occurrences),
            subsequent_occurrences=tuple(subsequent),
            discarded_rows=tuple(self._discarded),
            hidden_rows=tuple(self._hidden),
            total_rows=self.total_rows,
            comparable_rows=self._comparable_count,
            _key_snapshots=self._snapshots,
        )
        # Release temporary working dict once immutable result is built.
        self._buckets = {}

    def run(self) -> DuplicateResult:
        while not self.step():
            pass
        assert self.result is not None
        return self.result


def find_duplicate_rows(
    dataset,
    options: DuplicateOptions,
    *,
    hidden_mask: Sequence[bool] | np.ndarray | None = None,
    chunk: int = DEFAULT_CHUNK,
) -> DuplicateResult:
    """Synchronous convenience entry point over a ``Dataset``."""
    frame, tokens, errors, excluded = duplicate_source_frame(dataset)
    key_opts = available_key_columns(dataset, frame=frame, column_tokens=tokens, formula_errors=errors)
    scan = DuplicateScan(
        frame,
        tokens,
        options,
        key_options=key_opts,
        excluded_cells=excluded,
        formula_errors=errors,
        hidden_mask=hidden_mask,
        chunk=chunk,
    )
    return scan.run()


def format_duplicates_tsv(result: DuplicateResult, *, subsequent_only: bool = False) -> str:
    """Serialize the requested duplicate occurrence list as RFC-4180-safe TSV with full stored precision."""
    entries = result.subsequent_occurrences if subsequent_only else result.occurrences
    buf = io.StringIO()
    writer = csv.writer(
        buf,
        delimiter="\t",
        quotechar='"',
        doublequote=True,
        lineterminator="\n",
        quoting=csv.QUOTE_MINIMAL,
    )
    headers = [
        dup_text("col_group"),
        dup_text("col_row"),
        dup_text("col_occurrence"),
        dup_text("col_first_row"),
        dup_text("col_group_size"),
        *(opt.disambiguated_label for opt in result.key_columns),
    ]
    writer.writerow(headers)
    role_first = dup_text("role_first")
    role_sub = dup_text("role_subsequent")
    key_count = len(result.key_columns)
    for occ in entries:
        row_idx = occ.row
        writer.writerow([
            occ.group_index,
            row_idx + 1,
            role_first if occ.is_first else role_sub,
            occ.first_row + 1,
            occ.group_size,
            *(result.stored_key_text(row_idx, k) for k in range(key_count)),
        ])
    return buf.getvalue()


__all__ = [
    "DEFAULT_CHUNK",
    "MAX_KEY_COLUMNS",
    "DuplicateGroup",
    "DuplicateOccurrence",
    "DuplicateOptions",
    "DuplicateResult",
    "DuplicateScan",
    "KeyColumnOption",
    "available_key_columns",
    "canonical_key_value",
    "dup_text",
    "duplicate_source_frame",
    "find_duplicate_rows",
    "format_duplicates_tsv",
    "stored_value_text",
    "validate_duplicate_options",
]
