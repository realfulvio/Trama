"""Conditional formatting rules for worksheet columns (presentation only).

Rules are compact descriptions stored per worksheet in ``.alab`` files and never materialized across every
cell. Columns are identified by ``analisi.worksheet_column_identity`` tokens (``base:<n>``, ``<hex>:<n>`` or
``formula:<name>``), paired with the last known column name so deleted columns keep showing a missing
reference in the manager without reattaching to a new column of the same name.
"""
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation
import math
import re
from uuid import uuid4

import numpy as np
import pandas as pd

from .worksheet_column_identity import current_ids, valid_reference

CONDITIONAL_FORMATTING = "conditional_formatting"
MAX_CONDITIONAL_RULES = 128
MAX_RULE_NAME = 160
MAX_SEARCH_TEXT = 1000
MAX_COLUMN_REFS = 512

LESS_THAN = "less_than"
GREATER_EQUAL = "greater_equal"
BETWEEN = "between"
IS_EMPTY = "is_empty"
CONTAINS_TEXT = "contains_text"

CONDITIONS = (LESS_THAN, GREATER_EQUAL, BETWEEN, IS_EMPTY, CONTAINS_TEXT)
NUMERIC_CONDITIONS = (LESS_THAN, GREATER_EQUAL, BETWEEN)

# Sentinel denoting a calculated cell whose formula failed to evaluate; distinct from empty cells.
FORMULA_ERROR = object()

_HEX_COLOR = re.compile(r"#[0-9a-fA-F]{6}")
_INVALID_TEXT = re.compile(r"[\x00\ud800-\udfff]")
_DECIMAL_COMMA = re.compile(r"[+-]?\d*,\d+(?:[eE][+-]?\d+)?")
_INT_LITERAL = re.compile(r"[+-]?\d+")
_RULE_KEYS = {"name", "columns", "condition", "values", "background", "enabled"}
_COLUMN_KEYS = {"id", "name"}
_EXACT_INT_BOUND = 1 << 53


@dataclass(frozen=True)
class ColumnRef:
    """Reference to a worksheet column by its persistent identity and last known name."""

    id: str
    name: str


@dataclass(frozen=True)
class ConditionalRule:
    """One conditional formatting rule evaluated in priority order over target worksheet columns."""

    name: str
    columns: tuple[ColumnRef, ...]
    condition: str
    values: tuple
    background: str
    enabled: bool = True


def _valid_text(value, limit, *, allow_newline=False):
    if not isinstance(value, str) or len(value) > limit or _INVALID_TEXT.search(value):
        return False
    return allow_newline or ("\r" not in value and "\n" not in value)


def validate_color(value):
    """Validate and normalize a ``#rrggbb`` hex color."""
    if not isinstance(value, str) or _HEX_COLOR.fullmatch(value) is None:
        raise ValueError("Invalid conditional formatting background color.")
    return value.lower()


def _normalize_number(value):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, float, np.integer, np.floating)):
        raise ValueError("Conditional threshold must be a finite number.")
    if isinstance(value, (int, np.integer)):
        number = int(value)
        if abs(number) > 10**308:
            raise ValueError("Conditional threshold exceeds the finite numeric range.")
        return number
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("Conditional threshold must be a finite number.")
    return 0.0 if number == 0.0 else number


def parse_threshold(text):
    """Parse a user-entered threshold using dot or comma decimal marks, rejecting non-finite values."""
    if not isinstance(text, str):
        raise ValueError("Conditional threshold must be a finite number.")
    cleaned = text.strip()
    if not cleaned or "_" in cleaned or any(ch.isspace() for ch in cleaned):
        raise ValueError("Conditional threshold must be a finite number.")
    if _DECIMAL_COMMA.fullmatch(cleaned):
        normalized = cleaned.replace(",", ".")
    elif "," in cleaned:
        raise ValueError("Conditional threshold must be a finite number.")
    else:
        normalized = cleaned
    try:
        dec = Decimal(normalized)
    except InvalidOperation as error:
        raise ValueError("Conditional threshold must be a finite number.") from error
    if not dec.is_finite():
        raise ValueError("Conditional threshold must be a finite number.")
    if _INT_LITERAL.fullmatch(normalized):
        whole = int(normalized)
        if abs(whole) > 10**308:
            raise ValueError("Conditional threshold exceeds the finite numeric range.")
        return whole
    flt = float(normalized)
    if not math.isfinite(flt) or (flt == 0.0 and dec != 0):
        raise ValueError("Conditional threshold exceeds the finite numeric range.")
    if dec == dec.to_integral_value() and abs(dec) <= _EXACT_INT_BOUND and "." not in normalized:
        return int(dec)
    return 0.0 if flt == 0.0 else flt


def format_threshold(value, decimal_mark="."):
    """Produce editable text that round-trips to the original numeric threshold."""
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    text = "0" if value == 0 else repr(float(value)).removesuffix(".0")
    return text.replace(".", decimal_mark) if decimal_mark != "." else text


def _validate_column_ref(item):
    if isinstance(item, ColumnRef):
        col_id, name = item.id, item.name
    elif isinstance(item, Mapping):
        if item.keys() != _COLUMN_KEYS:
            raise ValueError("Invalid column reference in conditional formatting rule.")
        col_id, name = item["id"], item["name"]
    else:
        raise ValueError("Invalid column reference in conditional formatting rule.")
    if not valid_reference(col_id):
        raise ValueError("Invalid column identity in conditional formatting rule.")
    if not _valid_text(name, 1024) or not name:
        raise ValueError("Invalid column name in conditional formatting rule.")
    return ColumnRef(col_id, name)


def validate_rule(rule):
    """Validate and return a canonical immutable ``ConditionalRule``."""
    if isinstance(rule, ConditionalRule):
        raw = {
            "name": rule.name,
            "columns": rule.columns,
            "condition": rule.condition,
            "values": rule.values,
            "background": rule.background,
            "enabled": rule.enabled,
        }
    elif isinstance(rule, Mapping):
        if rule.keys() - _RULE_KEYS:
            raise ValueError("Unknown field in conditional formatting rule.")
        raw = rule
    else:
        raise ValueError("Invalid conditional formatting rule.")

    for required in ("columns", "condition", "background"):
        if required not in raw:
            raise ValueError(f"Conditional formatting rule is missing {required!r}.")

    name = raw.get("name", "")
    if not _valid_text(name, MAX_RULE_NAME):
        raise ValueError("Invalid conditional formatting rule name.")

    raw_columns = raw["columns"]
    if not isinstance(raw_columns, Sequence) or isinstance(raw_columns, (str, bytes)):
        raise ValueError("Invalid column list in conditional formatting rule.")
    if not 1 <= len(raw_columns) <= MAX_COLUMN_REFS:
        raise ValueError("A conditional formatting rule must target at least one column.")
    columns = tuple(_validate_column_ref(item) for item in raw_columns)
    seen_ids = [col.id for col in columns]
    if len(set(seen_ids)) != len(seen_ids):
        raise ValueError("Duplicate column reference in conditional formatting rule.")

    condition = raw["condition"]
    if not isinstance(condition, str) or condition not in CONDITIONS:
        raise ValueError("Unsupported conditional formatting condition.")

    raw_values = raw.get("values", ())
    if not isinstance(raw_values, Sequence) or isinstance(raw_values, (str, bytes)):
        raise ValueError("Invalid condition arguments in conditional formatting rule.")

    if condition == IS_EMPTY:
        if len(raw_values) != 0:
            raise ValueError("Is empty takes no condition values.")
        values = ()
    elif condition == CONTAINS_TEXT:
        if len(raw_values) != 1:
            raise ValueError("Contains text requires one search string.")
        needle = raw_values[0]
        if not _valid_text(needle, MAX_SEARCH_TEXT, allow_newline=True) or not needle:
            raise ValueError("Contains text requires a non-empty search string.")
        values = (needle,)
    elif condition in (LESS_THAN, GREATER_EQUAL):
        if len(raw_values) != 1:
            raise ValueError("Numeric condition requires one threshold.")
        values = (_normalize_number(raw_values[0]),)
    else:  # BETWEEN
        if len(raw_values) != 2:
            raise ValueError("Between condition requires lower and upper bounds.")
        low = _normalize_number(raw_values[0])
        high = _normalize_number(raw_values[1])
        if _compare_numbers(low, high) > 0:
            raise ValueError("Between lower bound cannot exceed upper bound.")
        values = (low, high)

    background = validate_color(raw["background"])
    enabled = raw.get("enabled", True)
    if type(enabled) is not bool:
        raise ValueError("Conditional formatting enabled flag must be boolean.")

    return ConditionalRule(
        name=name.strip(),
        columns=columns,
        condition=condition,
        values=values,
        background=background,
        enabled=enabled,
    )


def validate_rules(rules):
    """Validate a sequence of rules into a canonical tuple."""
    if not isinstance(rules, Sequence) or isinstance(rules, (str, bytes)):
        raise ValueError("Invalid conditional formatting rules.")
    if len(rules) > MAX_CONDITIONAL_RULES:
        raise ValueError(f"A worksheet supports up to {MAX_CONDITIONAL_RULES} conditional formatting rules.")
    return tuple(validate_rule(rule) for rule in rules)


def read_rules(records):
    """Read and validate conditional formatting rules from ``.alab`` JSON."""
    if not isinstance(records, list):
        raise ValueError("Invalid saved conditional formatting rules.")
    return validate_rules(records)


def sync_rule_names(rules, raw, formulas=()):
    """Update cached column names for columns still present in ``raw`` / ``formulas``, preserving order."""
    if not rules:
        return rules
    by_id = {token: name for name, token in current_ids(raw, formulas).items()}
    changed = False
    updated = []
    for rule in rules:
        new_cols = []
        rule_changed = False
        for col in rule.columns:
            live_name = by_id.get(col.id)
            if live_name is not None and live_name != col.name:
                new_cols.append(ColumnRef(col.id, live_name))
                rule_changed = True
            else:
                new_cols.append(col)
        if rule_changed:
            changed = True
            updated.append(ConditionalRule(
                name=rule.name,
                columns=tuple(new_cols),
                condition=rule.condition,
                values=rule.values,
                background=rule.background,
                enabled=rule.enabled,
            ))
        else:
            updated.append(rule)
    return tuple(updated) if changed else rules


def retarget_rule_column(rules, previous, current=None):
    """Follow a conversion of the same column, or preserve an old derived reference as missing."""
    changed = False
    updated = []
    for rule in rules:
        if any(col.id == previous for col in rule.columns):
            if current is None:
                current = f"{uuid4().hex}:1"
            columns = tuple(replace(col, id=current) if col.id == previous else col for col in rule.columns)
            rule = replace(rule, columns=columns)
            changed = True
        updated.append(rule)
    return tuple(updated) if changed else rules


def rules_records(rules, raw=None, formulas=()):
    """Serialize validated rules into JSON-compatible records for ``.alab``."""
    validated = validate_rules(rules)
    if raw is not None:
        validated = sync_rule_names(validated, raw, formulas)
    records = []
    for rule in validated:
        record = {
            "name": rule.name,
            "columns": [{"id": col.id, "name": col.name} for col in rule.columns],
            "condition": rule.condition,
            "values": list(rule.values),
            "background": rule.background,
        }
        if not rule.enabled:
            record["enabled"] = False
        records.append(record)
    return records


def missing_columns(rule, id_to_name):
    """Return any ``ColumnRef`` in ``rule`` whose identity is no longer in ``id_to_name``."""
    return tuple(col for col in rule.columns if col.id not in id_to_name)


def resolved_column_names(rule, id_to_name):
    """Return ``[(ColumnRef, displayed_name, is_missing), ...]`` for ``rule``."""
    return [
        (col, id_to_name[col.id], False) if col.id in id_to_name else (col, col.name, True)
        for col in rule.columns
    ]


# -- Exact comparison and cell matching -----------------------------------------------------------
def _as_decimal(value):
    if isinstance(value, (int, np.integer)):
        return Decimal(int(value))
    return Decimal.from_float(float(value))


def _compare_numbers(left, right):
    """Compare two finite ``int | float`` values accurately without losing integer precision beyond 2**53."""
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
    dl, dr = _as_decimal(left), _as_decimal(right)
    return -1 if dl < dr else (1 if dl > dr else 0)


def is_empty_value(value):
    """True for missing values, empty text and whitespace-only strings; False for formula errors."""
    if value is FORMULA_ERROR:
        return False
    if value is None or value is pd.NA or value is pd.NaT:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, (float, np.floating)):
        return math.isnan(float(value))
    if isinstance(value, (int, np.integer, bool, np.bool_)):
        return False
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def numeric_value(value):
    """Return finite ``int | float`` for a numeric cell, or ``None`` for missing, bool, text, error, inf."""
    if value is FORMULA_ERROR or isinstance(value, (bool, np.bool_)):
        return None
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        number = float(value)
        return number if math.isfinite(number) else None
    return None


def _text_representation(value):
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


def _compile_matcher(rule):
    condition = rule.condition
    values = rule.values
    if condition == IS_EMPTY:
        return is_empty_value
    if condition == CONTAINS_TEXT:
        needle = values[0].casefold()

        def match_contains(value):
            text = _text_representation(value)
            return text is not None and needle in text.casefold()

        return match_contains
    if condition == LESS_THAN:
        bound = values[0]
        if isinstance(bound, float) or -_EXACT_INT_BOUND <= bound <= _EXACT_INT_BOUND:
            fbound = float(bound)
            exact_int = isinstance(bound, int)

            def match_lt(value):
                number = numeric_value(value)
                if number is None:
                    return False
                if isinstance(number, float):
                    return number < fbound
                if exact_int:
                    return number < bound
                if -_EXACT_INT_BOUND <= number <= _EXACT_INT_BOUND:
                    return float(number) < fbound
                return _compare_numbers(number, bound) < 0

            return match_lt

        def match_lt_wide(value):
            number = numeric_value(value)
            return number is not None and _compare_numbers(number, bound) < 0

        return match_lt_wide

    if condition == GREATER_EQUAL:
        bound = values[0]
        if isinstance(bound, float) or -_EXACT_INT_BOUND <= bound <= _EXACT_INT_BOUND:
            fbound = float(bound)
            exact_int = isinstance(bound, int)

            def match_ge(value):
                number = numeric_value(value)
                if number is None:
                    return False
                if isinstance(number, float):
                    return number >= fbound
                if exact_int:
                    return number >= bound
                if -_EXACT_INT_BOUND <= number <= _EXACT_INT_BOUND:
                    return float(number) >= fbound
                return _compare_numbers(number, bound) >= 0

            return match_ge

        def match_ge_wide(value):
            number = numeric_value(value)
            return number is not None and _compare_numbers(number, bound) >= 0

        return match_ge_wide

    # BETWEEN (inclusive)
    low, high = values
    if ((isinstance(low, float) or -_EXACT_INT_BOUND <= low <= _EXACT_INT_BOUND)
            and (isinstance(high, float) or -_EXACT_INT_BOUND <= high <= _EXACT_INT_BOUND)):
        flow, fhigh = float(low), float(high)
        exact_low, exact_high = isinstance(low, int), isinstance(high, int)

        def match_between(value):
            number = numeric_value(value)
            if number is None:
                return False
            if isinstance(number, float):
                return flow <= number <= fhigh
            if exact_low and exact_high:
                return low <= number <= high
            if -_EXACT_INT_BOUND <= number <= _EXACT_INT_BOUND:
                return flow <= float(number) <= fhigh
            return _compare_numbers(number, low) >= 0 and _compare_numbers(number, high) <= 0

        return match_between

    def match_between_wide(value):
        number = numeric_value(value)
        return number is not None and _compare_numbers(number, low) >= 0 and _compare_numbers(number, high) <= 0

    return match_between_wide


def rule_matches(rule, value):
    """Evaluate a single ``ConditionalRule`` on ``value`` (independent of enabled/column bindings)."""
    return _compile_matcher(rule)(value)


def compile_column_rules(rules, column_tokens):
    """Compile active rules into per-column tuples ``((matcher, background), ...)`` indexed by position."""
    if not rules:
        return ((),) * len(column_tokens)
    by_token = {}
    for rule in rules:
        if not rule.enabled:
            continue
        matcher = _compile_matcher(rule)
        entry = (matcher, rule.background)
        for col in rule.columns:
            by_token.setdefault(col.id, []).append(entry)
    return tuple(tuple(by_token.get(token, ())) for token in column_tokens)


def match_compiled(compiled_for_column, value):
    """Return the winning background hex color for ``value``, or ``None`` if no active rule matches."""
    for matcher, background in compiled_for_column:
        if matcher(value):
            return background
    return None
