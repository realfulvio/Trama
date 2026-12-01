"""View-level worksheet row filter definitions, column identity tracking, and fast evaluation."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation
import math
import re
import unicodedata

import numpy as np
import pandas as pd

from .conditional_formatting import FORMULA_ERROR
from .data import formula, formula_calculation_order, formula_column_references
from .i18n import active_language
from .worksheet_column_identity import current_ids

MODE_ALL = "all"
MODE_ANY = "any"
MODES = (MODE_ALL, MODE_ANY)

NUM_EQ = "num_eq"
NUM_GE = "num_ge"
NUM_LE = "num_le"
NUM_BETWEEN = "num_between"
TEXT_EQUALS = "text_equals"
TEXT_CONTAINS = "text_contains"
IS_EMPTY = "is_empty"
NOT_EMPTY = "not_empty"

NUMERIC_CONDITIONS = (NUM_EQ, NUM_GE, NUM_LE, NUM_BETWEEN)
TEXT_CONDITIONS = (TEXT_EQUALS, TEXT_CONTAINS)
EMPTY_CONDITIONS = (IS_EMPTY, NOT_EMPTY)
CONDITIONS = (
    NUM_EQ,
    NUM_GE,
    NUM_LE,
    NUM_BETWEEN,
    TEXT_EQUALS,
    TEXT_CONTAINS,
    IS_EMPTY,
    NOT_EMPTY,
)

_EXACT_INT_BOUND = 1 << 53
_DECIMAL_COMMA = re.compile(r"[+-]?(?:\d+,\d*|\d*,\d+)(?:[eE][+-]?\d+)?")
_INT_LITERAL = re.compile(r"[+-]?\d+")
_MAX_CONDITIONS = 64
_MAX_TEXT = 1000

_TEXT = {
    "action": ("Filter rows…", "Filtra righe…"),
    "action_tip": (
        "Show only worksheet rows matching filter conditions in this view",
        "Mostra in questa vista solo le righe che soddisfano i criteri del filtro",
    ),
    "clear_action": ("Clear row filter", "Rimuovi filtro"),
    "clear_action_tip": (
        "Show all rows of this worksheet again",
        "Mostra nuovamente tutte le righe del foglio",
    ),
    "title": ("Filter rows", "Filtra righe"),
    "sheet": ("Worksheet", "Foglio"),
    "view_note": (
        "View-only filter for this session: data, Undo, saved project, CSV export, and analyses stay complete.",
        "Filtro solo di vista per questa sessione: dati, Annulla, progetto salvato, esportazione CSV e analisi restano completi.",
    ),
    "mode_label": ("Match", "Combina criteri"),
    "mode_all": ("All conditions (AND)", "Tutte le condizioni (E)"),
    "mode_any": ("At least one condition (OR)", "Almeno una condizione (O)"),
    "column": ("Column", "Colonna"),
    "condition": ("Criterion", "Criterio"),
    "value": ("Value", "Valore"),
    "and_between": ("to", "e"),
    "num_placeholder": ("e.g. 7,5 or 7.5", "es. 7,5 o 7.5"),
    "text_placeholder": ("Text…", "Testo…"),
    "add_condition": ("Add condition", "Aggiungi condizione"),
    "remove_condition": ("Remove", "Rimuovi"),
    "apply": ("Apply", "Applica"),
    "clear_btn": ("Clear filter", "Rimuovi filtro"),
    "cancel": ("Cancel", "Annulla"),
    "preview_match": ("Matches {visible:,} of {total:,} rows.", "Corrispondono {visible:,} su {total:,} righe."),
    "banner_active": (
        "Row filter active: {visible:,} / {total:,} rows visible",
        "Filtro righe attivo: {visible:,} / {total:,} righe visibili",
    ),
    "banner_empty": (
        "No matching rows: 0 / {total:,} rows visible",
        "Nessuna riga corrispondente: 0 / {total:,} righe visibili",
    ),
    "banner_edit": ("Edit filter…", "Modifica filtro…"),
    "banner_clear": ("Clear filter", "Rimuovi filtro"),
    "op.num_eq": ("Equals (=)", "Uguale a (=)"),
    "op.num_ge": ("Greater or equal (>=)", "Maggiore o uguale (>=)"),
    "op.num_le": ("Less or equal (<=)", "Minore o uguale (<=)"),
    "op.num_between": ("Between [a, b]", "Nell'intervallo [a, b]"),
    "op.text_equals": ("Text equals", "Testo uguale a"),
    "op.text_contains": ("Text contains", "Testo contiene"),
    "op.is_empty": ("Is empty", "Vuota"),
    "op.not_empty": ("Is not empty", "Non vuota"),
    "summary.mode_all": ("AND", "E"),
    "summary.mode_any": ("OR", "O"),
    "summary.num_eq": ("{col} = {a}", "{col} = {a}"),
    "summary.num_ge": ("{col} >= {a}", "{col} >= {a}"),
    "summary.num_le": ("{col} <= {a}", "{col} <= {a}"),
    "summary.num_between": ("{col} in [{a}, {b}]", "{col} in [{a}, {b}]"),
    "summary.text_equals": ("{col} == \"{a}\"", "{col} == \"{a}\""),
    "summary.text_contains": ("{col} ~ \"{a}\"", "{col} ~ \"{a}\""),
    "summary.is_empty": ("{col} empty", "{col} vuota"),
    "summary.not_empty": ("{col} non-empty", "{col} non vuota"),
    "status.applied": (
        "Row filter applied: {visible:,} of {total:,} rows visible.",
        "Filtro righe applicato: {visible:,} su {total:,} righe visibili.",
    ),
    "status.cleared": (
        "Row filter cleared: all {total:,} rows visible.",
        "Filtro righe rimosso: tutte le {total:,} righe visibili.",
    ),
    "status.already_clear": (
        "No row filter is active.",
        "Nessun filtro righe attivo.",
    ),
    "status.column_deleted": (
        "Row filter updated after column deletion ({columns}).",
        "Filtro righe aggiornato dopo l'eliminazione della colonna ({columns}).",
    ),
    "status.pasted_visible": (
        "Pasted into {count:,} visible rows (hidden rows unchanged).",
        "Incollato solo nelle {count:,} righe visibili (righe nascoste invariate).",
    ),
    "sort_hidden_warning": (
        "Row filter active ({hidden:,} rows hidden): sorting applies to all {total:,} rows of the worksheet, including hidden rows.",
        "Filtro righe attivo ({hidden:,} righe nascoste): l'operazione coinvolge tutte le {total:,} righe del foglio, comprese quelle nascoste.",
    ),
    "err.no_columns": (
        "This worksheet has no columns to filter.",
        "Questo foglio non ha colonne su cui applicare un filtro.",
    ),
    "err.no_conditions": (
        "Add at least one filter condition.",
        "Aggiungi almeno una condizione di filtro.",
    ),
    "err.number": (
        "Enter a valid finite number (e.g. 7,5 or 7.5).",
        "Inserisci un numero finito valido (es. 7,5 o 7.5).",
    ),
    "err.bounds": (
        "In interval [a, b], the lower bound cannot exceed the upper bound.",
        "Nell'intervallo [a, b], l'estremo inferiore non può superare quello superiore.",
    ),
    "err.text_empty": (
        "Enter text to match, or choose \"Is empty\" for blank cells.",
        "Inserisci il testo da cercare oppure scegli «Vuota» per le celle vuote.",
    ),
    "err.column_missing": (
        "The selected column is no longer available in this worksheet.",
        "La colonna selezionata non è più disponibile in questo foglio.",
    ),
}


def filter_text(key, **values):
    """Return localized UI/error string for row filtering in the active language."""
    english, italian = _TEXT[key]
    text = italian if active_language() == "it" else english
    return text.format(**values) if values else text


@dataclass(frozen=True)
class FilterCondition:
    """Single column filter criterion anchored to a persistent worksheet column identity."""

    column_id: str
    column_name: str
    condition: str
    values: tuple = ()


@dataclass(frozen=True)
class RowFilter:
    """View-level combination of one or more row filter conditions."""

    mode: str
    conditions: tuple[FilterCondition, ...]


def normalize_filter_text(text: str) -> str:
    """Normalize text with Unicode NFC + casefold for accent-aware case-insensitive matching."""
    return unicodedata.normalize("NFC", text).casefold()


def parse_filter_number(text: str) -> int | float:
    """Parse a user-entered finite number supporting dot or comma decimal marks without rounding."""
    if not isinstance(text, str):
        raise ValueError(filter_text("err.number"))
    cleaned = text.strip()
    if not cleaned or "_" in cleaned or any(ch.isspace() for ch in cleaned):
        raise ValueError(filter_text("err.number"))
    if _DECIMAL_COMMA.fullmatch(cleaned):
        normalized = cleaned.replace(",", ".")
    elif "," in cleaned:
        raise ValueError(filter_text("err.number"))
    else:
        normalized = cleaned
    try:
        dec = Decimal(normalized)
    except InvalidOperation as error:
        raise ValueError(filter_text("err.number")) from error
    if not dec.is_finite():
        raise ValueError(filter_text("err.number"))
    if _INT_LITERAL.fullmatch(normalized):
        whole = int(normalized)
        if abs(whole) > 10**308:
            raise ValueError(filter_text("err.number"))
        return whole
    flt = float(normalized)
    if not math.isfinite(flt) or (flt == 0.0 and dec != 0):
        raise ValueError(filter_text("err.number"))
    if dec == dec.to_integral_value() and abs(dec) <= _EXACT_INT_BOUND and "." not in normalized:
        return int(dec)
    return 0.0 if flt == 0.0 else flt


def format_filter_number(value, decimal_mark: str = ".") -> str:
    """Format a filter numeric bound without losing stored precision."""
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    text = "0" if value == 0 else repr(float(value)).removesuffix(".0")
    return text.replace(".", decimal_mark) if decimal_mark != "." else text


def _compare_numbers(left, right) -> int:
    if type(left) is type(right):
        return -1 if left < right else (1 if left > right else 0)
    if isinstance(left, int) and isinstance(right, float):
        if -_EXACT_INT_BOUND <= left <= _EXACT_INT_BOUND:
            fl = float(left)
            return -1 if fl < right else (1 if fl > right else 0)
        dl, dr = Decimal(left), Decimal.from_float(right)
        return -1 if dl < dr else (1 if dl > dr else 0)
    if isinstance(left, float) and isinstance(right, int):
        if -_EXACT_INT_BOUND <= right <= _EXACT_INT_BOUND:
            fr = float(right)
            return -1 if left < fr else (1 if left > fr else 0)
        dl, dr = Decimal.from_float(left), Decimal(right)
        return -1 if dl < dr else (1 if dl > dr else 0)
    dl = Decimal(int(left)) if isinstance(left, (int, np.integer)) else Decimal.from_float(float(left))
    dr = Decimal(int(right)) if isinstance(right, (int, np.integer)) else Decimal.from_float(float(right))
    return -1 if dl < dr else (1 if dl > dr else 0)


def _normalize_number(value) -> int | float:
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, float, np.integer, np.floating)):
        raise ValueError(filter_text("err.number"))
    if isinstance(value, (int, np.integer)):
        number = int(value)
        if abs(number) > 10**308:
            raise ValueError(filter_text("err.number"))
        return number
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(filter_text("err.number"))
    return 0.0 if number == 0.0 else number


def validate_condition(condition: FilterCondition) -> FilterCondition:
    """Validate and return canonical immutable ``FilterCondition``."""
    if not isinstance(condition, FilterCondition):
        raise ValueError("Invalid filter condition.")
    if not condition.column_id or not condition.column_name:
        raise ValueError(filter_text("err.column_missing"))
    op = condition.condition
    if op not in CONDITIONS:
        raise ValueError(f"Unsupported filter condition: {op!r}")
    vals = tuple(condition.values)
    if op in (NUM_EQ, NUM_GE, NUM_LE):
        if len(vals) != 1:
            raise ValueError(filter_text("err.number"))
        clean_vals = (_normalize_number(vals[0]),)
    elif op == NUM_BETWEEN:
        if len(vals) != 2:
            raise ValueError(filter_text("err.number"))
        low = _normalize_number(vals[0])
        high = _normalize_number(vals[1])
        if _compare_numbers(low, high) > 0:
            raise ValueError(filter_text("err.bounds"))
        clean_vals = (low, high)
    elif op in TEXT_CONDITIONS:
        if len(vals) != 1 or not isinstance(vals[0], str) or not vals[0]:
            raise ValueError(filter_text("err.text_empty"))
        if len(vals[0]) > _MAX_TEXT or "\x00" in vals[0]:
            raise ValueError(filter_text("err.text_empty"))
        clean_vals = (vals[0],)
    else:
        if vals:
            raise ValueError("Empty condition takes no value.")
        clean_vals = ()
    return FilterCondition(
        column_id=condition.column_id,
        column_name=condition.column_name,
        condition=op,
        values=clean_vals,
    )


def validate_row_filter(spec: RowFilter) -> RowFilter:
    """Validate and return canonical immutable ``RowFilter``."""
    if not isinstance(spec, RowFilter):
        raise ValueError("Invalid row filter.")
    if spec.mode not in MODES:
        raise ValueError(f"Unsupported filter combination mode: {spec.mode!r}")
    if not spec.conditions:
        raise ValueError(filter_text("err.no_conditions"))
    if len(spec.conditions) > _MAX_CONDITIONS:
        raise ValueError("Too many filter conditions.")
    return RowFilter(mode=spec.mode, conditions=tuple(validate_condition(c) for c in spec.conditions))


def filter_source_frame(dataset) -> tuple[pd.DataFrame, list[str], dict[int, str]]:
    """Return unmasked worksheet frame, per-column physical identities, and formula errors.

    Excluded cells keep their underlying values so row filtering inspects excluded cells without altering them.
    """
    identities = current_ids(dataset.raw, dataset.formulas)
    if not dataset.formulas and dataset.column_order is None:
        frame = dataset.raw
        tokens = [identities[name] for name in frame.columns]
        return frame, tokens, {}
    try:
        frame = dataset.frame(mask_excluded=False)
        tokens = [identities[name] for name in frame.columns]
        return frame, tokens, {}
    except Exception:
        computed = dataset.raw.copy()
        masked_columns = {column for _, column in dataset.excluded} if dataset.formulas else set()
        for column in masked_columns:
            if 0 <= column < len(computed.columns):
                original = computed.iloc[:, column]
                if pd.api.types.is_integer_dtype(original):
                    computed.isetitem(column, original.convert_dtypes())
        if masked_columns:
            for row, column in dataset.excluded:
                if 0 <= row < len(computed) and 0 <= column < len(computed.columns):
                    computed.iat[row, column] = pd.NA
        try:
            order = formula_calculation_order(tuple(dataset.formulas.items()))
        except Exception:
            order = tuple(dataset.formulas)
        failed = {}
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
        for column in masked_columns:
            if 0 <= column < len(dataset.raw.columns):
                computed.isetitem(column, dataset.raw.iloc[:, column])
        columns_data = {}
        for name in dataset.columns:
            if name in computed.columns:
                columns_data[name] = computed[name]
            else:
                columns_data[name] = pd.Series(np.nan, index=dataset.raw.index)
        frame = pd.DataFrame(columns_data, index=dataset.raw.index)
        tokens = [identities[name] for name in frame.columns]
        errors = {index: failed[name] for index, name in enumerate(frame.columns) if name in failed}
        return frame, tokens, errors


def sync_filter_columns(spec: RowFilter | None, raw: pd.DataFrame, formulas: Mapping | Sequence = ()) -> tuple[RowFilter | None, tuple[str, ...]]:
    """Sync condition column names by physical column identity and drop deleted columns."""
    if spec is None:
        return None, ()
    identities = current_ids(raw, formulas)
    by_id = {token: str(name) for name, token in identities.items()}
    kept = []
    dropped = []
    changed = False
    for cond in spec.conditions:
        live_name = by_id.get(cond.column_id)
        if live_name is None:
            dropped.append(cond.column_name)
            changed = True
            continue
        if live_name != cond.column_name:
            kept.append(replace(cond, column_name=live_name))
            changed = True
        else:
            kept.append(cond)
    if not kept:
        return None, tuple(dropped)
    if not changed:
        return spec, ()
    return RowFilter(mode=spec.mode, conditions=tuple(kept)), tuple(dropped)


def _is_empty_mask(series: pd.Series) -> np.ndarray:
    dtype = series.dtype
    if pd.api.types.is_bool_dtype(dtype):
        return pd.isna(series).to_numpy(dtype=bool, na_value=True)
    if pd.api.types.is_numeric_dtype(dtype) and not isinstance(dtype, pd.CategoricalDtype) and dtype != object:
        return pd.isna(series).to_numpy(dtype=bool, na_value=True)
    if isinstance(dtype, pd.StringDtype):
        return (series.str.strip() == "").fillna(True).to_numpy(dtype=bool, na_value=True)
    arr = series.to_numpy(copy=False)
    out = np.zeros(len(arr), dtype=bool)
    for idx, value in enumerate(arr):
        if value is FORMULA_ERROR:
            out[idx] = False
        elif value is None or value is pd.NA or value is pd.NaT:
            out[idx] = True
        elif isinstance(value, str):
            out[idx] = not value.strip()
        elif isinstance(value, (float, np.floating)):
            out[idx] = math.isnan(float(value))
        elif isinstance(value, (int, np.integer, bool, np.bool_)):
            out[idx] = False
        else:
            try:
                out[idx] = bool(pd.isna(value))
            except (TypeError, ValueError):
                out[idx] = False
    return out


def _numeric_mask(series: pd.Series, op: str, values: tuple) -> np.ndarray:
    n = len(series)
    dtype = series.dtype
    if pd.api.types.is_bool_dtype(dtype):
        return np.zeros(n, dtype=bool)
    if pd.api.types.is_integer_dtype(dtype) or pd.api.types.is_float_dtype(dtype):
        needs_exact = False
        if pd.api.types.is_integer_dtype(dtype):
            for bound in values:
                if isinstance(bound, int) and abs(bound) > _EXACT_INT_BOUND:
                    needs_exact = True
                    break
            if not needs_exact and n > 0:
                min_v, max_v = series.min(skipna=True), series.max(skipna=True)
                if (min_v is not pd.NA and not pd.isna(min_v) and abs(int(min_v)) > _EXACT_INT_BOUND) or (
                    max_v is not pd.NA and not pd.isna(max_v) and abs(int(max_v)) > _EXACT_INT_BOUND
                ):
                    needs_exact = True
        if not needs_exact:
            arr = series.to_numpy(dtype=np.float64, na_value=np.nan)
            valid = np.isfinite(arr)
            if op == NUM_EQ:
                return valid & (arr == float(values[0]))
            if op == NUM_GE:
                return valid & (arr >= float(values[0]))
            if op == NUM_LE:
                return valid & (arr <= float(values[0]))
            return valid & (arr >= float(values[0])) & (arr <= float(values[1]))
    arr_obj = series.to_numpy(copy=False)
    out = np.zeros(n, dtype=bool)
    a = values[0]
    b = values[1] if op == NUM_BETWEEN else None
    for idx, value in enumerate(arr_obj):
        if value is FORMULA_ERROR or isinstance(value, (bool, np.bool_)):
            continue
        if isinstance(value, (int, np.integer)):
            num = int(value)
        elif isinstance(value, (float, np.floating)):
            fval = float(value)
            if not math.isfinite(fval):
                continue
            num = fval
        else:
            continue
        if op == NUM_EQ:
            out[idx] = _compare_numbers(num, a) == 0
        elif op == NUM_GE:
            out[idx] = _compare_numbers(num, a) >= 0
        elif op == NUM_LE:
            out[idx] = _compare_numbers(num, a) <= 0
        else:
            out[idx] = _compare_numbers(num, a) >= 0 and _compare_numbers(num, b) <= 0
    return out


def _cell_text(value) -> str | None:
    if value is FORMULA_ERROR or value is None or value is pd.NA or value is pd.NaT:
        return None
    if isinstance(value, str):
        return value
    if isinstance(value, (float, np.floating)):
        number = float(value)
        return None if math.isnan(number) else f"{number:.10g}"
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    return str(value)


def _text_mask(series: pd.Series, op: str, query: str) -> np.ndarray:
    n = len(series)
    needle = normalize_filter_text(query)
    arr = series.to_numpy(copy=False)
    out = np.zeros(n, dtype=bool)
    equals = op == TEXT_EQUALS
    norm = normalize_filter_text
    if equals:
        for idx, value in enumerate(arr):
            if isinstance(value, str):
                text = value
            else:
                text = _cell_text(value)
                if text is None:
                    continue
            folded = text.lower() if text.isascii() else norm(text)
            out[idx] = folded == needle
    else:
        for idx, value in enumerate(arr):
            if isinstance(value, str):
                text = value
            else:
                text = _cell_text(value)
                if text is None:
                    continue
            folded = text.lower() if text.isascii() else norm(text)
            out[idx] = needle in folded
    return out


def evaluate_condition(series: pd.Series, condition: FilterCondition) -> np.ndarray:
    """Return a 1D boolean mask matching ``condition`` over ``series``."""
    op = condition.condition
    if op == IS_EMPTY:
        return _is_empty_mask(series)
    if op == NOT_EMPTY:
        return ~_is_empty_mask(series)
    if op in NUMERIC_CONDITIONS:
        return _numeric_mask(series, op, condition.values)
    return _text_mask(series, op, condition.values[0])


def evaluate_row_filter(
    spec: RowFilter,
    frame: pd.DataFrame,
    column_tokens: Sequence[str],
    *,
    formula_errors: Mapping[int, str] = (),
) -> np.ndarray:
    """Evaluate validated ``spec`` over unmasked ``frame``; True keeps row visible."""
    n = len(frame)
    token_to_col = {token: idx for idx, token in enumerate(column_tokens)}
    combined = None
    for cond in spec.conditions:
        col_idx = token_to_col.get(cond.column_id)
        if col_idx is None or col_idx in formula_errors:
            mask = np.zeros(n, dtype=bool)
        else:
            mask = evaluate_condition(frame.iloc[:, col_idx], cond)
        if combined is None:
            combined = mask.copy()
        elif spec.mode == MODE_ALL:
            combined &= mask
        else:
            combined |= mask
    return np.ones(n, dtype=bool) if combined is None else combined


def describe_condition(condition: FilterCondition, decimal_mark: str = ".") -> str:
    """Return concise localized summary of one filter condition."""
    op = condition.condition
    vals = condition.values
    if op in NUMERIC_CONDITIONS:
        a = format_filter_number(vals[0], decimal_mark)
        b = format_filter_number(vals[1], decimal_mark) if len(vals) > 1 else ""
        return filter_text(f"summary.{op}", col=condition.column_name, a=a, b=b)
    if op in TEXT_CONDITIONS:
        return filter_text(f"summary.{op}", col=condition.column_name, a=vals[0])
    return filter_text(f"summary.{op}", col=condition.column_name)


def describe_row_filter(spec: RowFilter, decimal_mark: str = ".", *, max_parts: int = 3) -> str:
    """Return compact human-readable description of a row filter for status/banner UI."""
    joiner = f" {filter_text('summary.mode_' + spec.mode)} "
    parts = [describe_condition(c, decimal_mark) for c in spec.conditions[:max_parts]]
    summary = joiner.join(parts)
    extra = len(spec.conditions) - max_parts
    if extra > 0:
        summary += f" (+{extra})"
    return summary
