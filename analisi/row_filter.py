"""View-level worksheet row filter definitions, column identity tracking, and fast evaluation."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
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
from .worksheet_number_format import format_number

MODE_ALL = "all"
MODE_ANY = "any"
MODES = (MODE_ALL, MODE_ANY)

NUM_EQ = "num_eq"
NUM_GE = "num_ge"
NUM_LE = "num_le"
NUM_BETWEEN = "num_between"
TEXT_EQUALS = "text_equals"
TEXT_CONTAINS = "text_contains"
VALUE_IN = "value_in"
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
    VALUE_IN,
    IS_EMPTY,
    NOT_EMPTY,
)

KEY_EMPTY = "empty"
KEY_TEXT = "text"
KEY_NUMBER = "number"
KEY_BOOL = "bool"
KEY_OTHER = "other"
KEY_KINDS = (KEY_EMPTY, KEY_TEXT, KEY_NUMBER, KEY_BOOL, KEY_OTHER)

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
    "op.value_in": ("One of the values…", "Uno dei valori…"),
    "op.is_empty": ("Is empty", "Vuota"),
    "op.not_empty": ("Is not empty", "Non vuota"),
    "empty_value_label": ("(Empty)", "(Vuote)"),
    "kind_text": ("text", "testo"),
    "kind_number": ("number", "numero"),
    "kind_bool": ("boolean", "booleano"),
    "kind_other": ("other", "altro"),
    "values_choose_btn": ("Choose values…", "Scegli valori…"),
    "values_choose_accessible": ("Selected values", "Valori selezionati"),
    "values_picker_title": ("Choose values — {col}", "Scegli valori — {col}"),
    "values_picker_subtitle": (
        "Column: {col} · {distinct:,} distinct values in {total:,} rows",
        "Colonna: {col} · {distinct:,} valori distinti su {total:,} righe",
    ),
    "values_search_label": ("Search", "Cerca"),
    "values_search_placeholder": ("Search values…", "Cerca valori…"),
    "values_select_results": ("Select results", "Tutti i risultati"),
    "values_deselect_results": ("Deselect results", "Deseleziona risultati"),
    "values_status_all": (
        "Selected: {selected:,} of {total:,}",
        "Selezionati: {selected:,} su {total:,}",
    ),
    "values_status_filtered": (
        "Showing {shown:,} of {total:,} · Selected: {selected:,}",
        "Mostrati {shown:,} su {total:,} · Selezionati: {selected:,}",
    ),
    "values_hidden_one": (
        "1 other selection is hidden by the current search.",
        "1 altra selezione è nascosta dalla ricerca attuale.",
    ),
    "values_hidden_many": (
        "{count:,} other selections are hidden by the current search.",
        "{count:,} altre selezioni sono nascoste dalla ricerca attuale.",
    ),
    "values_no_matches": (
        "No values match the current search.",
        "Nessun valore corrisponde alla ricerca attuale.",
    ),
    "values_no_values": (
        "This column has no selectable values.",
        "Questa colonna non ha valori selezionabili.",
    ),
    "values_formula_error": (
        "This calculated column has a formula error and has no selectable values.",
        "Questa colonna calcolata contiene un errore di formula e non ha valori selezionabili.",
    ),
    "values_missing_tip": (
        "Value no longer present in the column (0 rows). Uncheck to remove it.",
        "Valore non più presente nella colonna (0 righe). Deselezionalo per rimuoverlo.",
    ),
    "values_confirm": ("OK", "OK"),
    "summary.mode_all": ("AND", "E"),
    "summary.mode_any": ("OR", "O"),
    "summary.num_eq": ("{col} = {a}", "{col} = {a}"),
    "summary.num_ge": ("{col} >= {a}", "{col} >= {a}"),
    "summary.num_le": ("{col} <= {a}", "{col} <= {a}"),
    "summary.num_between": ("{col} in [{a}, {b}]", "{col} in [{a}, {b}]"),
    "summary.text_equals": ("{col} == \"{a}\"", "{col} == \"{a}\""),
    "summary.text_contains": ("{col} ~ \"{a}\"", "{col} ~ \"{a}\""),
    "summary.value_in": ("{col} in {{{items}}}", "{col} in {{{items}}}"),
    "summary.value_in_more": ("{col} in {{{items}, +{extra:,}}}", "{col} in {{{items}, +{extra:,}}}"),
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
    "err.values_empty": (
        "Select at least one value from the list.",
        "Seleziona almeno un valore dall'elenco.",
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
class FilterValueKey:
    """Typed immutable key for distinct-value filtering without destructive float coercion.

    ``label`` preserves the first-seen spelling for text/other values so vanished selections
    and filter summaries remain readable, without affecting key equality or hashing.
    """

    kind: str
    value: object
    label: str = field(default="", compare=False, hash=False)


@dataclass(frozen=True)
class DistinctValueEntry:
    """One distinct value in a worksheet column, in first-appearance order."""

    key: FilterValueKey
    raw_value: object
    label: str
    count: int
    formatted_label: str = ""
    full_label: str = ""
    search_text: str = ""
    is_missing: bool = False


@dataclass(frozen=True)
class DistinctValuesIndex:
    """Precomputed distinct-value catalog and search table for one worksheet column."""

    entries: tuple[DistinctValueEntry, ...]
    total_rows: int
    key_to_index: Mapping[FilterValueKey, int]
    search_haystack: tuple[str, ...]
    search_alt: Mapping[int, str] = field(default_factory=dict)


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
    if dec == dec.to_integral_value() and dec.copy_abs() <= 10**308:
        return int(dec)
    return 0.0 if flt == 0.0 else flt


def format_filter_number(value, decimal_mark: str = ".") -> str:
    """Format a filter numeric bound without losing stored precision."""
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    if isinstance(value, Decimal):
        return str(value).replace(".", decimal_mark)
    fval = float(value)
    if math.isinf(fval):
        return "-inf" if fval < 0 else "inf"
    text = "0" if fval == 0 else repr(fval).removesuffix(".0")
    return text.replace(".", decimal_mark) if decimal_mark != "." else text


def _canonical_value_number(value) -> int | float | Decimal:
    """Canonicalize a numeric cell value so 1 and 1.0 coincide without lossy int->float casts."""
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, float, np.integer, np.floating, Decimal)):
        raise ValueError(filter_text("err.number"))
    if isinstance(value, Decimal):
        if value.is_nan():
            raise ValueError(filter_text("err.number"))
        if value.is_infinite():
            return float(value)
        if value == 0:
            return 0
        if value == value.to_integral_value():
            return int(value)
        return value
    if isinstance(value, (int, np.integer)):
        return int(value)
    fval = float(value)
    if math.isnan(fval):
        raise ValueError(filter_text("err.number"))
    if math.isinf(fval):
        return fval
    if fval == 0.0:
        return 0
    if fval.is_integer():
        return int(fval)
    return fval


def validate_value_key(raw) -> FilterValueKey:
    """Validate and canonicalize a ``FilterValueKey`` or ``(kind, value)`` pair."""
    if isinstance(raw, FilterValueKey):
        kind, value, label = raw.kind, raw.value, raw.label
    elif isinstance(raw, tuple) and len(raw) in (2, 3):
        kind = raw[0]
        value = raw[1]
        label = raw[2] if len(raw) == 3 else ""
    else:
        raise ValueError(filter_text("err.values_empty"))
    if kind not in KEY_KINDS:
        raise ValueError(f"Unsupported filter value key kind: {kind!r}")
    if kind == KEY_EMPTY:
        if value is not None:
            raise ValueError("Empty value key must hold None.")
        return FilterValueKey(KEY_EMPTY, None)
    if kind == KEY_TEXT:
        if not isinstance(value, str) or not value or value.isspace() or "\x00" in value:
            raise ValueError(filter_text("err.values_empty"))
        folded = value.lower() if value.isascii() else normalize_filter_text(value)
        display_label = label if isinstance(label, str) and label else value
        return FilterValueKey(KEY_TEXT, folded, label=display_label)
    if kind == KEY_NUMBER:
        canonical = _canonical_value_number(value)
        return FilterValueKey(KEY_NUMBER, canonical)
    if kind == KEY_BOOL:
        if not isinstance(value, (bool, np.bool_)):
            raise ValueError("Boolean value key must hold a bool.")
        return FilterValueKey(KEY_BOOL, bool(value))
    # KEY_OTHER
    if value is None:
        raise ValueError("Other value key cannot be None.")
    try:
        hash(value)
        key_val = value
    except TypeError:
        key_val = str(value)
    display_label = label if isinstance(label, str) and label else str(value)
    return FilterValueKey(KEY_OTHER, key_val, label=display_label)


def value_key_for_cell(value) -> tuple[FilterValueKey, object] | None:
    """Classify one worksheet cell into ``(FilterValueKey, raw_value)``, or ``None`` for formula error."""
    if value is FORMULA_ERROR:
        return None
    if value is None or value is pd.NA or value is pd.NaT:
        return FilterValueKey(KEY_EMPTY, None), None
    if type(value) is str:
        if not value or value.isspace():
            return FilterValueKey(KEY_EMPTY, None), None
        folded = value.lower() if value.isascii() else normalize_filter_text(value)
        return FilterValueKey(KEY_TEXT, folded, label=value), value
    if isinstance(value, (bool, np.bool_)):
        bval = bool(value)
        return FilterValueKey(KEY_BOOL, bval), bval
    if type(value) is int or isinstance(value, (int, np.integer)):
        ival = int(value)
        return FilterValueKey(KEY_NUMBER, ival), ival
    if type(value) is float or isinstance(value, (float, np.floating)):
        fval = float(value)
        if fval != fval:  # NaN
            return FilterValueKey(KEY_EMPTY, None), None
        if math.isinf(fval):
            return FilterValueKey(KEY_NUMBER, fval), fval
        if fval == 0.0:
            return FilterValueKey(KEY_NUMBER, 0), 0
        if fval.is_integer():
            ival = int(fval)
            return FilterValueKey(KEY_NUMBER, ival), ival
        return FilterValueKey(KEY_NUMBER, fval), fval
    if isinstance(value, str):  # str subclass
        raw_str = str(value)
        if not raw_str or raw_str.isspace():
            return FilterValueKey(KEY_EMPTY, None), None
        folded = raw_str.lower() if raw_str.isascii() else normalize_filter_text(raw_str)
        return FilterValueKey(KEY_TEXT, folded, label=raw_str), raw_str
    if isinstance(value, Decimal):
        if value.is_nan():
            return FilterValueKey(KEY_EMPTY, None), None
        canonical = _canonical_value_number(value)
        return FilterValueKey(KEY_NUMBER, canonical), canonical
    try:
        if pd.isna(value):
            return FilterValueKey(KEY_EMPTY, None), None
    except (TypeError, ValueError):
        pass
    try:
        hash(value)
        key_val = value
    except TypeError:
        key_val = str(value)
    text_repr = str(value)
    return FilterValueKey(KEY_OTHER, key_val, label=text_repr), value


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
    elif op == VALUE_IN:
        if not vals:
            raise ValueError(filter_text("err.values_empty"))
        deduped = []
        seen = set()
        for item in vals:
            key = validate_value_key(item)
            if key not in seen:
                seen.add(key)
                deduped.append(key)
        clean_vals = tuple(deduped)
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
        needs_exact = any(isinstance(bound, int) and float(bound) != bound for bound in values)
        if not needs_exact and pd.api.types.is_integer_dtype(dtype) and n:
            extrema = (series.min(skipna=True), series.max(skipna=True))
            needs_exact = any(pd.notna(v) and abs(int(v)) > _EXACT_INT_BOUND for v in extrema)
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
    # Nullable integer arrays with missing cells otherwise convert to float64.
    arr_obj = series.to_numpy(dtype=object, copy=False)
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


def _format_value_key_labels(
    key: FilterValueKey,
    raw_value,
    *,
    number_format=None,
    decimal_mark: str = ".",
    empty_label: str = "(Empty)",
) -> tuple[str, str]:
    """Return ``(formatted_label, full_label)`` for one distinct value key."""
    kind = key.kind
    if kind == KEY_EMPTY:
        return empty_label, empty_label
    if kind == KEY_TEXT:
        text = raw_value if isinstance(raw_value, str) else (key.label or str(key.value))
        return text, text
    if kind == KEY_NUMBER:
        full_label = format_filter_number(key.value, decimal_mark)
        fmt_label = None
        if number_format is not None:
            try:
                fmt_label = format_number(key.value, number_format, decimal_mark=decimal_mark)
            except ValueError:
                fmt_label = None
        return (fmt_label if fmt_label is not None else full_label), full_label
    if kind == KEY_BOOL:
        text = str(bool(key.value))
        return text, text
    text = str(raw_value) if raw_value is not None else (key.label or str(key.value))
    return text, text


def _disambiguate_entries(
    raw_entries: list[tuple[FilterValueKey, object, int, bool]],
    *,
    number_format=None,
    decimal_mark: str = ".",
    empty_label: str,
) -> tuple[tuple[DistinctValueEntry, ...], dict[FilterValueKey, int], tuple[str, ...], dict[int, str]]:
    """Build final display labels, disambiguating formatted collisions and empty-like text."""
    prepared = []
    base_counts: dict[str, int] = {}
    empty_folded = empty_label.lower() if empty_label.isascii() else normalize_filter_text(empty_label)

    for key, raw_value, count, is_missing in raw_entries:
        fmt_label, full_label = _format_value_key_labels(
            key,
            raw_value,
            number_format=number_format,
            decimal_mark=decimal_mark,
            empty_label=empty_label,
        )
        base_counts[fmt_label] = base_counts.get(fmt_label, 0) + 1
        prepared.append((key, raw_value, count, is_missing, fmt_label, full_label))

    # First pass: upgrade colliding formatted numbers to full precision.
    upgraded = []
    final_counts: dict[str, int] = {}
    final_kinds: dict[str, set[str]] = {}
    for key, raw_value, count, is_missing, fmt_label, full_label in prepared:
        label = full_label if (base_counts[fmt_label] > 1 and key.kind == KEY_NUMBER) else fmt_label
        final_counts[label] = final_counts.get(label, 0) + 1
        final_kinds.setdefault(label, set()).add(key.kind)
        upgraded.append((key, raw_value, count, is_missing, fmt_label, full_label, label))

    # Second pass: disambiguate cross-type collisions (e.g. 1 vs "1" vs True) and literal text matching empty label.
    kind_tags = {
        KEY_TEXT: filter_text("kind_text"),
        KEY_NUMBER: filter_text("kind_number"),
        KEY_BOOL: filter_text("kind_bool"),
        KEY_OTHER: filter_text("kind_other"),
    }
    entries: list[DistinctValueEntry] = []
    key_to_index: dict[FilterValueKey, int] = {}
    haystack: list[str] = []
    search_alt: dict[int, str] = {}
    norm = normalize_filter_text

    for idx, (key, raw_value, count, is_missing, fmt_label, full_label, label) in enumerate(upgraded):
        display_label = label
        if (key.kind == KEY_NUMBER and isinstance(key.value, float) and math.isfinite(key.value)
                and final_counts[label] > 1 and len(final_kinds[label]) == 1):
            # A float and a distinct Decimal may share the same short representation.
            display_label = format_filter_number(Decimal.from_float(key.value), decimal_mark)
        elif key.kind == KEY_TEXT:
            folded_label = label.lower() if label.isascii() else norm(label)
            if folded_label == empty_folded:
                display_label = f'"{label}" ({kind_tags[KEY_TEXT]})'
            elif final_counts[label] > 1 and len(final_kinds[label]) > 1:
                display_label = f'"{label}" ({kind_tags[KEY_TEXT]})'
        elif key.kind != KEY_EMPTY and final_counts[label] > 1 and len(final_kinds[label]) > 1:
            display_label = f"{label} ({kind_tags[key.kind]})"

        search_text = display_label.lower() if display_label.isascii() else norm(display_label)
        if key.kind == KEY_NUMBER and decimal_mark != ".":
            dot_text = format_filter_number(key.value, ".")
            alt = dot_text.lower() if dot_text.isascii() else norm(dot_text)
            if alt != search_text:
                search_alt[idx] = alt

        entry = DistinctValueEntry(
            key=key,
            raw_value=raw_value,
            label=display_label,
            count=count,
            formatted_label=fmt_label,
            full_label=full_label,
            search_text=search_text,
            is_missing=is_missing,
        )
        entries.append(entry)
        key_to_index[key] = idx
        haystack.append(search_text)

    return tuple(entries), key_to_index, tuple(haystack), search_alt


def build_distinct_values_index(
    series: pd.Series,
    *,
    number_format=None,
    decimal_mark: str = ".",
    empty_label: str | None = None,
    formula_error: bool = False,
) -> DistinctValuesIndex:
    """Build first-appearance distinct values and counts over all source rows of ``series``."""
    total_rows = len(series)
    if formula_error or total_rows == 0:
        return DistinctValuesIndex(entries=(), total_rows=total_rows, key_to_index={}, search_haystack=())

    resolved_empty = filter_text("empty_value_label") if empty_label is None else empty_label
    dtype = series.dtype
    counts: dict[FilterValueKey, int] = {}
    first_raw: dict[FilterValueKey, object] = {}
    empty_key = FilterValueKey(KEY_EMPTY, None)
    norm = normalize_filter_text

    if pd.api.types.is_bool_dtype(dtype):
        # Categorical booleans can contain NaN, which bool() would turn into True.
        for value in series.to_numpy(dtype=object, na_value=None, copy=False):
            key = empty_key if value is None else FilterValueKey(KEY_BOOL, bool(value))
            counts[key] = counts.get(key, 0) + 1
            first_raw.setdefault(key, key.value)
    elif pd.api.types.is_integer_dtype(dtype):
        array = series.array
        if hasattr(array, "_data") and hasattr(array, "_mask"):
            data_list = array._data.tolist()
            mask_list = array._mask.tolist()
            num_counts: dict[int, int] = {}
            order_keys: list[FilterValueKey] = []
            empty_count = 0
            for val, is_na in zip(data_list, mask_list):
                if is_na:
                    if empty_count == 0:
                        order_keys.append(empty_key)
                    empty_count += 1
                else:
                    ival = int(val)
                    prev = num_counts.get(ival)
                    if prev is None:
                        num_counts[ival] = 1
                        order_keys.append(FilterValueKey(KEY_NUMBER, ival))
                    else:
                        num_counts[ival] = prev + 1
            for k in order_keys:
                if k.kind == KEY_EMPTY:
                    counts[k] = empty_count
                    first_raw[k] = None
                else:
                    counts[k] = num_counts[k.value]
                    first_raw[k] = k.value
        else:
            num_counts = {}
            for val in series.to_numpy(copy=False).tolist():
                ival = int(val)
                prev = num_counts.get(ival)
                if prev is None:
                    num_counts[ival] = 1
                else:
                    num_counts[ival] = prev + 1
            for ival, cnt in num_counts.items():
                k = FilterValueKey(KEY_NUMBER, ival)
                counts[k] = cnt
                first_raw[k] = ival
    elif pd.api.types.is_float_dtype(dtype):
        array = series.array
        if hasattr(array, "_data") and hasattr(array, "_mask"):
            pairs = zip(array._data.tolist(), array._mask.tolist())
        else:
            pairs = ((val, False) for val in series.to_numpy(copy=False).tolist())
        num_counts_f: dict[int | float, int] = {}
        order_keys = []
        empty_count = 0
        for val, is_na in pairs:
            if is_na or val != val:
                if empty_count == 0:
                    order_keys.append(empty_key)
                empty_count += 1
            else:
                if val == 0.0:
                    canon: int | float = 0
                elif math.isfinite(val) and val.is_integer():
                    canon = int(val)
                else:
                    canon = val
                prev = num_counts_f.get(canon)
                if prev is None:
                    num_counts_f[canon] = 1
                    order_keys.append(FilterValueKey(KEY_NUMBER, canon))
                else:
                    num_counts_f[canon] = prev + 1
        for k in order_keys:
            if k.kind == KEY_EMPTY:
                counts[k] = empty_count
                first_raw[k] = None
            else:
                counts[k] = num_counts_f[k.value]
                first_raw[k] = k.value
    elif isinstance(dtype, pd.StringDtype):
        str_counts: dict[str, int] = {}
        str_first: dict[str, str] = {}
        order_str: list[str | None] = []
        empty_count = 0
        for val in series.to_numpy(dtype=object, na_value=None, copy=False).tolist():
            if val is None or not val or val.isspace():
                if empty_count == 0:
                    order_str.append(None)
                empty_count += 1
            else:
                folded = val.lower() if val.isascii() else norm(val)
                prev = str_counts.get(folded)
                if prev is None:
                    str_counts[folded] = 1
                    str_first[folded] = val
                    order_str.append(folded)
                else:
                    str_counts[folded] = prev + 1
        for folded in order_str:
            if folded is None:
                counts[empty_key] = empty_count
                first_raw[empty_key] = None
            else:
                raw_s = str_first[folded]
                k = FilterValueKey(KEY_TEXT, folded, label=raw_s)
                counts[k] = str_counts[folded]
                first_raw[k] = raw_s
    else:
        # Object / mixed / categorical / datetime columns: reuse one key per normalized string.
        text_keys = {}
        for val in series.to_numpy(copy=False):
            if isinstance(val, str):
                text = str(val)
                if not text or text.isspace():
                    counts[empty_key] = counts.get(empty_key, 0) + 1
                    first_raw.setdefault(empty_key, None)
                else:
                    folded = text.lower() if text.isascii() else norm(text)
                    key = text_keys.get(folded)
                    if key is None:
                        key = FilterValueKey(KEY_TEXT, folded, label=text)
                        text_keys[folded] = key
                        first_raw[key] = text
                    counts[key] = counts.get(key, 0) + 1
                continue
            classified = value_key_for_cell(val)
            if classified is None:
                continue
            k, raw_v = classified
            if k in counts:
                counts[k] += 1
            else:
                counts[k] = 1
                first_raw[k] = raw_v

    raw_entries = [(k, first_raw[k], cnt, False) for k, cnt in counts.items()]
    entries, key_to_index, haystack, search_alt = _disambiguate_entries(
        raw_entries,
        number_format=number_format,
        decimal_mark=decimal_mark,
        empty_label=resolved_empty,
    )
    return DistinctValuesIndex(
        entries=entries,
        total_rows=total_rows,
        key_to_index=key_to_index,
        search_haystack=haystack,
        search_alt=search_alt,
    )


def extend_index_with_missing(
    index: DistinctValuesIndex,
    selected_keys: Sequence[FilterValueKey],
    *,
    number_format=None,
    decimal_mark: str = ".",
    empty_label: str | None = None,
) -> DistinctValuesIndex:
    """Append any previously selected keys that vanished from ``index`` with count 0."""
    missing = [k for k in selected_keys if k not in index.key_to_index]
    if not missing:
        return index
    resolved_empty = filter_text("empty_value_label") if empty_label is None else empty_label
    raw_entries = [(e.key, e.raw_value, e.count, e.is_missing) for e in index.entries]
    seen = set(index.key_to_index)
    for key in missing:
        if key in seen:
            continue
        seen.add(key)
        raw_val = None if key.kind == KEY_EMPTY else (key.label or key.value if key.kind in (KEY_TEXT, KEY_OTHER) else key.value)
        raw_entries.append((key, raw_val, 0, True))
    entries, key_to_index, haystack, search_alt = _disambiguate_entries(
        raw_entries,
        number_format=number_format,
        decimal_mark=decimal_mark,
        empty_label=resolved_empty,
    )
    return DistinctValuesIndex(
        entries=entries,
        total_rows=index.total_rows,
        key_to_index=key_to_index,
        search_haystack=haystack,
        search_alt=search_alt,
    )


def search_distinct_values(index: DistinctValuesIndex, query: str) -> list[int]:
    """Return matching entry indices in first-appearance order via literal NFC+casefold substring search."""
    if not query:
        return list(range(len(index.entries)))
    needle = query.lower() if query.isascii() else normalize_filter_text(query)
    haystack = index.search_haystack
    alt = index.search_alt
    if not alt:
        return [idx for idx, text in enumerate(haystack) if needle in text]
    return [
        idx
        for idx, text in enumerate(haystack)
        if needle in text or (idx in alt and needle in alt[idx])
    ]


def _value_in_mask(series: pd.Series, keys: tuple[FilterValueKey, ...]) -> np.ndarray:
    """Evaluate typed ``VALUE_IN`` condition over ``series`` using exact key semantics."""
    n = len(series)
    if n == 0 or not keys:
        return np.zeros(n, dtype=bool)

    match_empty = False
    text_set: set[str] = set()
    num_set: set[int | float | Decimal] = set()
    bool_set: set[bool] = set()
    other_set: set = set()
    for key in keys:
        kind = key.kind
        if kind == KEY_EMPTY:
            match_empty = True
        elif kind == KEY_TEXT:
            text_set.add(key.value)
        elif kind == KEY_NUMBER:
            num_set.add(key.value)
        elif kind == KEY_BOOL:
            bool_set.add(key.value)
        else:
            other_set.add(key.value)

    dtype = series.dtype
    if pd.api.types.is_bool_dtype(dtype):
        out = series.isin(bool_set).to_numpy(dtype=bool, copy=True) if bool_set else np.zeros(n, dtype=bool)
        if match_empty:
            out |= series.isna().to_numpy(dtype=bool)
        return out

    if pd.api.types.is_integer_dtype(dtype):
        if not match_empty and not num_set:
            return np.zeros(n, dtype=bool)
        int_targets = [v for v in num_set if type(v) is int]
        array = series.array
        if hasattr(array, "_data") and hasattr(array, "_mask"):
            na_mask = np.asarray(array._mask, dtype=bool)
            if int_targets:
                info = np.iinfo(array._data.dtype)
                in_range = [v for v in int_targets if info.min <= v <= info.max]
                if in_range:
                    out = (~na_mask) & np.isin(array._data, np.array(in_range, dtype=array._data.dtype))
                else:
                    out = np.zeros(n, dtype=bool)
            else:
                out = np.zeros(n, dtype=bool)
            if match_empty:
                out |= na_mask
            return out
        if not int_targets:
            return np.zeros(n, dtype=bool)
        arr = series.to_numpy(copy=False)
        info = np.iinfo(arr.dtype)
        in_range = [v for v in int_targets if info.min <= v <= info.max]
        if not in_range:
            return np.zeros(n, dtype=bool)
        return np.isin(arr, np.array(in_range, dtype=arr.dtype))

    if pd.api.types.is_float_dtype(dtype):
        if not match_empty and not num_set:
            return np.zeros(n, dtype=bool)
        needs_exact = any(isinstance(v, Decimal) or (type(v) is int and abs(v) > _EXACT_INT_BOUND)
                          for v in num_set)
        array = series.array
        if not needs_exact:
            if hasattr(array, "_data") and hasattr(array, "_mask"):
                data = np.asarray(array._data, dtype=np.float64)
                na_mask = np.asarray(array._mask, dtype=bool) | np.isnan(data)
            else:
                data = series.to_numpy(dtype=np.float64, copy=False)
                na_mask = np.isnan(data)
            if num_set:
                targets = np.fromiter((float(v) for v in num_set), dtype=np.float64, count=len(num_set))
                out = (~na_mask) & np.isin(data, targets)
            else:
                out = np.zeros(n, dtype=bool)
            if match_empty:
                out |= na_mask
            return out
        # Preserve decimal keys and integers beyond 2**53 across changes in column dtype.
        if hasattr(array, "_data") and hasattr(array, "_mask"):
            pairs = zip(array._data.tolist(), array._mask.tolist())
        else:
            pairs = ((val, False) for val in series.to_numpy(copy=False).tolist())
        out = np.zeros(n, dtype=bool)
        for idx, (val, is_na) in enumerate(pairs):
            if is_na or val != val:
                out[idx] = match_empty
            elif val == 0.0:
                out[idx] = 0 in num_set
            elif math.isfinite(val) and val.is_integer():
                out[idx] = int(val) in num_set
            else:
                out[idx] = val in num_set
        return out

    if isinstance(dtype, pd.StringDtype):
        if not match_empty and not text_set:
            return np.zeros(n, dtype=bool)
        norm = normalize_filter_text
        arr_list = series.to_numpy(dtype=object, na_value=None, copy=False).tolist()
        out = np.zeros(n, dtype=bool)
        for idx, val in enumerate(arr_list):
            if val is None or not val or val.isspace():
                out[idx] = match_empty
            elif text_set:
                folded = val.lower() if val.isascii() else norm(val)
                out[idx] = folded in text_set
        return out

    # General object / mixed / categorical / datetime path.
    norm = normalize_filter_text
    arr = series.to_numpy(copy=False)
    out = np.zeros(n, dtype=bool)
    for idx, val in enumerate(arr):
        if type(val) is str:
            if not val or val.isspace():
                out[idx] = match_empty
            elif text_set:
                folded = val.lower() if val.isascii() else norm(val)
                out[idx] = folded in text_set
            continue
        classified = value_key_for_cell(val)
        if classified is None:
            continue
        key, _raw = classified
        kind = key.kind
        if kind == KEY_EMPTY:
            out[idx] = match_empty
        elif kind == KEY_TEXT:
            out[idx] = key.value in text_set
        elif kind == KEY_NUMBER:
            out[idx] = key.value in num_set
        elif kind == KEY_BOOL:
            out[idx] = key.value in bool_set
        else:
            out[idx] = key.value in other_set
    return out


def evaluate_condition(series: pd.Series, condition: FilterCondition) -> np.ndarray:
    """Return a 1D boolean mask matching ``condition`` over ``series``."""
    op = condition.condition
    if op == IS_EMPTY:
        return _is_empty_mask(series)
    if op == NOT_EMPTY:
        return ~_is_empty_mask(series)
    if op == VALUE_IN:
        return _value_in_mask(series, condition.values)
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


def format_value_key_summary(key: FilterValueKey, decimal_mark: str = ".") -> str:
    """Short localized display text for a single ``FilterValueKey`` in banners and summaries."""
    if key.kind == KEY_EMPTY:
        return filter_text("empty_value_label")
    if key.kind == KEY_NUMBER:
        return format_filter_number(key.value, decimal_mark)
    if key.kind == KEY_BOOL:
        return str(bool(key.value))
    return key.label or str(key.value)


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
    if op == VALUE_IN:
        shown = [format_value_key_summary(k, decimal_mark) for k in vals[:3]]
        extra = len(vals) - len(shown)
        items = ", ".join(shown)
        if extra > 0:
            return filter_text("summary.value_in_more", col=condition.column_name, items=items, extra=extra)
        return filter_text("summary.value_in", col=condition.column_name, items=items)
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
