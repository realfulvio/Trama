"""Canonical conditional formatting rules and evaluation engine for analysis result tables."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
import math
import re
from uuid import uuid4

from .conditional_formatting import (
    BETWEEN,
    CONTAINS_TEXT,
    FORMULA_ERROR,
    GREATER_EQUAL,
    IS_EMPTY,
    LESS_THAN,
    _compare_numbers,
    format_threshold,
    is_empty_value,
    numeric_value,
    parse_threshold,
)

RESULT_CONDITIONAL_FORMATTING = "result_conditional_formatting"
INDEX_COLUMN = "__trama_row_index__"

LESS_EQUAL = "less_equal"
GREATER_THAN = "greater_than"
NUM_EQUAL = "num_equal"
TEXT_EQUALS = "text_equals"

NUMERIC_CONDITIONS = (
    LESS_THAN,
    LESS_EQUAL,
    GREATER_THAN,
    GREATER_EQUAL,
    BETWEEN,
    NUM_EQUAL,
)
SINGLE_NUMERIC_CONDITIONS = (
    LESS_THAN,
    LESS_EQUAL,
    GREATER_THAN,
    GREATER_EQUAL,
    NUM_EQUAL,
)
TEXT_CONDITIONS = (
    TEXT_EQUALS,
    CONTAINS_TEXT,
)
CONDITIONS = (
    LESS_THAN,
    LESS_EQUAL,
    GREATER_THAN,
    GREATER_EQUAL,
    BETWEEN,
    NUM_EQUAL,
    TEXT_EQUALS,
    CONTAINS_TEXT,
    IS_EMPTY,
)

MAX_RULES_PER_RESULT = 256
MAX_RULE_NAME = 128
MAX_TEXT_LENGTH = 512
_EXACT_INT_BOUND = 1 << 53
_COLOR_RE = re.compile(r"#[0-9a-fA-F]{6}")
_ALLOWED_KEYS = frozenset({
    "rule_id",
    "name",
    "analysis_id",
    "table_key",
    "columns",
    "condition",
    "values",
    "background",
    "text_color",
    "bold",
    "enabled",
})


@dataclass(frozen=True)
class CompiledResultStyle:
    """Resolved cell-level visual style emitted by the first matching result rule."""

    background: str | None = None
    text_color: str | None = None
    bold: bool = False
    rule_id: str = ""
    rule_name: str = ""


@dataclass(frozen=True)
class ResultConditionalRule:
    """One canonical conditional formatting rule scoped to a specific analysis result."""

    name: str
    table_key: str
    columns: tuple[str, ...]
    condition: str
    values: tuple[int | float | str, ...] = ()
    background: str | None = None
    text_color: str | None = None
    bold: bool = False
    enabled: bool = True
    analysis_id: str = ""
    rule_id: str = ""


def _valid_hex_color(value, *, label="color"):
    if value is None:
        return None
    if not isinstance(value, str) or not _COLOR_RE.fullmatch(value.strip()):
        raise ValueError(f"Invalid {label}: expected #RRGGBB hex color.")
    return value.strip().lower()


def _valid_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("Conditional rule threshold must be a finite int or float.")
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("Conditional rule threshold must be finite.")
    return value


def _normalized_values(condition, values):
    if isinstance(values, (str, bytes)) or not isinstance(values, Sequence):
        raise ValueError("Conditional rule values must be a sequence.")
    items = tuple(values)
    if condition == IS_EMPTY:
        if items:
            raise ValueError("Is-empty conditional rules take no values.")
        return ()
    if condition in SINGLE_NUMERIC_CONDITIONS:
        if len(items) != 1:
            raise ValueError(f"Condition {condition!r} requires exactly one numeric threshold.")
        return (_valid_number(items[0]),)
    if condition == BETWEEN:
        if len(items) != 2:
            raise ValueError("Between condition requires low and high bounds.")
        low, high = _valid_number(items[0]), _valid_number(items[1])
        if _compare_numbers(low, high) > 0:
            raise ValueError("Lower bound must be less than or equal to upper bound.")
        return (low, high)
    if condition in TEXT_CONDITIONS:
        if len(items) != 1 or not isinstance(items[0], str) or not items[0].strip():
            raise ValueError(f"Condition {condition!r} requires a non-empty text value.")
        if len(items[0]) > MAX_TEXT_LENGTH:
            raise ValueError("Conditional rule text value exceeds length limit.")
        return (items[0],)
    raise ValueError(f"Unsupported result conditional formatting condition: {condition!r}")


def _normalized_columns(columns):
    if isinstance(columns, (str, bytes)) or not isinstance(columns, Sequence):
        raise ValueError("Rule columns must be a sequence of canonical column keys.")
    keys = []
    seen = set()
    for raw in columns:
        if not isinstance(raw, str) or not raw:
            raise ValueError("Each column key must be a non-empty string.")
        if raw in seen:
            raise ValueError(f"Duplicate column key in conditional rule: {raw!r}")
        seen.add(raw)
        keys.append(raw)
    if not keys:
        raise ValueError("Conditional rule must target at least one column.")
    return tuple(keys)


def validate_rule(entry, *, default_analysis_id="", ensure_id=True):
    """Validate and normalize one result conditional formatting rule."""
    if isinstance(entry, ResultConditionalRule):
        raw = {
            "rule_id": entry.rule_id,
            "name": entry.name,
            "analysis_id": entry.analysis_id,
            "table_key": entry.table_key,
            "columns": entry.columns,
            "condition": entry.condition,
            "values": entry.values,
            "background": entry.background,
            "text_color": entry.text_color,
            "bold": entry.bold,
            "enabled": entry.enabled,
        }
    elif isinstance(entry, Mapping):
        unknown = set(entry) - _ALLOWED_KEYS
        if unknown:
            raise ValueError(f"Unknown result conditional rule fields: {sorted(unknown)}")
        raw = entry
    else:
        raise ValueError("Result conditional rule must be a mapping or ResultConditionalRule.")

    name = raw.get("name")
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > MAX_RULE_NAME:
        raise ValueError("Conditional rule must have a non-empty name.")
    table_key = raw.get("table_key")
    if not isinstance(table_key, str) or not table_key:
        raise ValueError("Conditional rule must specify a canonical table_key.")

    columns = _normalized_columns(raw.get("columns", ()))
    condition = raw.get("condition")
    if condition not in CONDITIONS:
        raise ValueError(f"Unsupported condition: {condition!r}")
    values = _normalized_values(condition, raw.get("values", ()))

    background = _valid_hex_color(raw.get("background"), label="background")
    text_color = _valid_hex_color(raw.get("text_color"), label="text_color")
    bold = raw.get("bold", False)
    if type(bold) is not bool:
        raise ValueError("Conditional rule bold flag must be a bool.")
    if background is None and text_color is None and not bold:
        raise ValueError("Conditional rule must define background, text_color, or bold.")

    enabled = raw.get("enabled", True)
    if type(enabled) is not bool:
        raise ValueError("Conditional rule enabled flag must be a bool.")

    analysis_id = raw.get("analysis_id", default_analysis_id)
    if analysis_id is None:
        analysis_id = default_analysis_id
    if not isinstance(analysis_id, str):
        raise ValueError("analysis_id must be a string.")
    if not analysis_id and default_analysis_id:
        analysis_id = default_analysis_id

    rule_id = raw.get("rule_id", "")
    if rule_id is None:
        rule_id = ""
    if not isinstance(rule_id, str):
        raise ValueError("rule_id must be a string.")
    if ensure_id and not rule_id.strip():
        rule_id = str(uuid4())

    return ResultConditionalRule(
        name=name.strip(),
        table_key=table_key,
        columns=columns,
        condition=condition,
        values=values,
        background=background,
        text_color=text_color,
        bold=bold,
        enabled=enabled,
        analysis_id=analysis_id,
        rule_id=rule_id.strip(),
    )


def validate_rules(rules, *, default_analysis_id="", ensure_id=True):
    if isinstance(rules, (str, bytes)) or not isinstance(rules, Sequence):
        raise ValueError("Result conditional rules must be a sequence.")
    if len(rules) > MAX_RULES_PER_RESULT:
        raise ValueError(f"A result supports at most {MAX_RULES_PER_RESULT} conditional rules.")
    return tuple(validate_rule(rule, default_analysis_id=default_analysis_id, ensure_id=ensure_id) for rule in rules)


def rule_record(rule):
    validated = validate_rule(rule, ensure_id=False)
    record = {
        "name": validated.name,
        "table_key": validated.table_key,
        "columns": list(validated.columns),
        "condition": validated.condition,
        "values": [None if isinstance(v, float) and not math.isfinite(v) else v for v in validated.values],
        "enabled": validated.enabled,
    }
    if validated.rule_id:
        record["rule_id"] = validated.rule_id
    if validated.analysis_id:
        record["analysis_id"] = validated.analysis_id
    if validated.background is not None:
        record["background"] = validated.background
    if validated.text_color is not None:
        record["text_color"] = validated.text_color
    if validated.bold:
        record["bold"] = True
    return record


def rules_records(rules):
    return [rule_record(rule) for rule in rules]


def read_rules(payload, *, default_analysis_id=""):
    if payload is None:
        return ()
    if not isinstance(payload, list):
        raise ValueError("Saved result conditional rules must be a JSON list.")
    return validate_rules(payload, default_analysis_id=default_analysis_id, ensure_id=True)


def bind_analysis_id(rules, analysis_id):
    """Return rules ensuring every rule is scoped to ``analysis_id``."""
    return tuple(
        replace(rule, analysis_id=analysis_id) if rule.analysis_id != analysis_id else rule
        for rule in rules
    )


def _compile_matcher(rule):
    condition = rule.condition
    values = rule.values
    if condition == IS_EMPTY:
        return is_empty_value
    if condition == TEXT_EQUALS:
        target = values[0].casefold()

        def match_text_equals(value):
            return isinstance(value, str) and value.casefold() == target

        return match_text_equals
    if condition == CONTAINS_TEXT:
        needle = values[0].casefold()

        def match_contains(value):
            return isinstance(value, str) and needle in value.casefold()

        return match_contains

    if condition == BETWEEN:
        low, high = values
        both_float_safe = (
            (isinstance(low, float) or -_EXACT_INT_BOUND <= low <= _EXACT_INT_BOUND)
            and (isinstance(high, float) or -_EXACT_INT_BOUND <= high <= _EXACT_INT_BOUND)
        )
        if both_float_safe:
            flow, fhigh = float(low), float(high)
            exact_low_int = isinstance(low, int)
            exact_high_int = isinstance(high, int)

            def match_between(value):
                number = numeric_value(value)
                if number is None:
                    return False
                if isinstance(number, float):
                    return flow <= number <= fhigh
                if exact_low_int and exact_high_int:
                    return low <= number <= high
                if -_EXACT_INT_BOUND <= number <= _EXACT_INT_BOUND:
                    fnum = float(number)
                    return flow <= fnum <= fhigh
                return _compare_numbers(number, low) >= 0 and _compare_numbers(number, high) <= 0

            return match_between

        def match_between_exact(value):
            number = numeric_value(value)
            return number is not None and _compare_numbers(number, low) >= 0 and _compare_numbers(number, high) <= 0

        return match_between_exact

    bound = values[0]
    float_safe = isinstance(bound, float) or -_EXACT_INT_BOUND <= bound <= _EXACT_INT_BOUND
    fbound = float(bound) if float_safe else None
    exact_int = isinstance(bound, int)

    if condition == LESS_THAN:
        def match_lt(value):
            number = numeric_value(value)
            if number is None:
                return False
            if fbound is not None:
                if isinstance(number, float):
                    return number < fbound
                if exact_int:
                    return number < bound
                if -_EXACT_INT_BOUND <= number <= _EXACT_INT_BOUND:
                    return float(number) < fbound
            return _compare_numbers(number, bound) < 0

        return match_lt

    if condition == LESS_EQUAL:
        def match_le(value):
            number = numeric_value(value)
            if number is None:
                return False
            if fbound is not None:
                if isinstance(number, float):
                    return number <= fbound
                if exact_int:
                    return number <= bound
                if -_EXACT_INT_BOUND <= number <= _EXACT_INT_BOUND:
                    return float(number) <= fbound
            return _compare_numbers(number, bound) <= 0

        return match_le

    if condition == GREATER_THAN:
        def match_gt(value):
            number = numeric_value(value)
            if number is None:
                return False
            if fbound is not None:
                if isinstance(number, float):
                    return number > fbound
                if exact_int:
                    return number > bound
                if -_EXACT_INT_BOUND <= number <= _EXACT_INT_BOUND:
                    return float(number) > fbound
            return _compare_numbers(number, bound) > 0

        return match_gt

    if condition == GREATER_EQUAL:
        def match_ge(value):
            number = numeric_value(value)
            if number is None:
                return False
            if fbound is not None:
                if isinstance(number, float):
                    return number >= fbound
                if exact_int:
                    return number >= bound
                if -_EXACT_INT_BOUND <= number <= _EXACT_INT_BOUND:
                    return float(number) >= fbound
            return _compare_numbers(number, bound) >= 0

        return match_ge

    if condition == NUM_EQUAL:
        def match_eq(value):
            number = numeric_value(value)
            if number is None:
                return False
            if fbound is not None:
                if isinstance(number, float):
                    return number == fbound
                if exact_int:
                    return number == bound
                if -_EXACT_INT_BOUND <= number <= _EXACT_INT_BOUND:
                    return float(number) == fbound
            return _compare_numbers(number, bound) == 0

        return match_eq

    raise ValueError(f"Unsupported condition: {condition!r}")


def rule_matches(rule, value):
    """Evaluate a single rule against a native cell value."""
    return _compile_matcher(rule)(value)


def compile_table_rules(rules, analysis_id, table_key, column_keys):
    """Precompile active rules per table column index in visible priority order.

    Returns ``()`` when no enabled rule applies to ``(analysis_id, table_key)``, avoiding any
    per-cell evaluation overhead on unformatted result tables.
    """
    if not rules:
        return ()
    by_col = [[] for _ in column_keys]
    key_indices = {}
    for idx, key in enumerate(column_keys):
        key_indices.setdefault(key, []).append(idx)

    any_matched = False
    for rule in rules:
        if not rule.enabled:
            continue
        if rule.analysis_id and analysis_id and rule.analysis_id != analysis_id:
            continue
        if rule.table_key != table_key:
            continue
        targets = {idx for col_key in rule.columns for idx in key_indices.get(col_key, ())}
        if not targets:
            continue
        matcher = _compile_matcher(rule)
        style = CompiledResultStyle(
            background=rule.background,
            text_color=rule.text_color,
            bold=rule.bold,
            rule_id=rule.rule_id,
            rule_name=rule.name,
        )
        pair = (matcher, style)
        for idx in targets:
            by_col[idx].append(pair)
        any_matched = True

    if not any_matched:
        return ()
    return tuple(tuple(bucket) for bucket in by_col)


def match_compiled(column_rules, value):
    """Return ``CompiledResultStyle`` of the first matching rule for ``value``, or ``None``."""
    if not column_rules or value is FORMULA_ERROR:
        return None
    for matcher, style in column_rules:
        if matcher(value):
            return style
    return None


def rule_status(rule, table_columns: Mapping[str, Sequence[str]]):
    """Diagnose whether ``rule`` applies to the currently calculated ``table_columns`` map.

    Returns ``(state, missing_columns)`` where ``state`` is one of:
    - ``"active"`` / ``"disabled"``
    - ``"missing_table"`` / ``"disabled_missing_table"``
    - ``"missing_columns"`` / ``"disabled_missing_columns"``
    """
    if rule.table_key not in table_columns:
        return ("missing_table" if rule.enabled else "disabled_missing_table"), list(rule.columns)
    present = set(table_columns[rule.table_key])
    missing = [col for col in rule.columns if col not in present]
    if missing:
        return ("missing_columns" if rule.enabled else "disabled_missing_columns"), missing
    return ("active" if rule.enabled else "disabled"), []


__all__ = [
    "BETWEEN",
    "CONDITIONS",
    "CONTAINS_TEXT",
    "CompiledResultStyle",
    "FORMULA_ERROR",
    "GREATER_EQUAL",
    "GREATER_THAN",
    "INDEX_COLUMN",
    "IS_EMPTY",
    "LESS_EQUAL",
    "LESS_THAN",
    "MAX_RULES_PER_RESULT",
    "NUMERIC_CONDITIONS",
    "NUM_EQUAL",
    "RESULT_CONDITIONAL_FORMATTING",
    "ResultConditionalRule",
    "SINGLE_NUMERIC_CONDITIONS",
    "TEXT_CONDITIONS",
    "TEXT_EQUALS",
    "bind_analysis_id",
    "compile_table_rules",
    "format_threshold",
    "is_empty_value",
    "match_compiled",
    "numeric_value",
    "parse_threshold",
    "read_rules",
    "rule_matches",
    "rule_record",
    "rule_status",
    "rules_records",
    "validate_rule",
    "validate_rules",
]
