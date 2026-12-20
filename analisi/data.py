"""File readers and a restricted evaluator for calculated columns."""
import ast
from collections.abc import Mapping
from copy import copy, deepcopy
import csv
from dataclasses import dataclass, field, replace
from decimal import Context, Decimal, InvalidOperation, ROUND_HALF_UP, localcontext
from functools import lru_cache, reduce
from graphlib import CycleError, TopologicalSorter
from hashlib import file_digest, sha256
from io import StringIO
import json
from math import factorial, isfinite
import operator
import re
from secrets import randbits
import tokenize
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile

import numpy as np
import pandas as pd

from .info import (BASE_NOTE_COLORS, NOTE_PAPER_ACCENTS, InfoSelection, InfoSheet, InfoWidths,
                   MAX_INFO_SHEETS, MAX_NOTE_STYLES, NoteAppearance, NoteLayout, info_contexts, validate_info_sheets)
from .analysis_chain import AnalysisGraph, MAX_ANALYSIS_NODES, ResultSource, valid_analysis_id
from .analysis_labels import validate_labels
from .sheet_metadata import read_sheet_metadata, store_sheet_metadata
from .category_order import CATEGORY_ORDER_VERSION, WORKSHEET_ORDERS, keep_source_columns, validated_orders
from .i18n import tr
from .variable_types import VARIABLE_TYPES, validated_types
from .distribution_formulas import DISTRIBUTION_FUNCTIONS, argument_count_message
from .formula_special import SPECIAL_FORMULA_FUNCTIONS
from .formula_windows import (WINDOW_CLAUSES, WINDOW_FUNCTION, WINDOW_KEYWORDS, _missing, lower_window_clauses,
                              worksheet_statistic)
from .grid_headings import column_label
from .worksheet_appearance import (assign_row_heights, background_records, paint_cells, read_backgrounds,
                                   read_row_heights, row_height_records)
from .conditional_formatting import (CONDITIONAL_FORMATTING, read_rules as read_conditional_rules,
                                     retarget_rule_column, rules_records as conditional_rule_records)
from .result_conditional_formatting import (
    RESULT_CONDITIONAL_FORMATTING,
    read_rules as read_result_conditional_rules,
    rules_records as result_conditional_rule_records,
    validate_rules as validate_result_conditional_rules,
)
from .worksheet_text import TextStyles, read_text_styles
from .worksheet_titles import WorksheetTitles
from .worksheet_row_identity import ROW_SPANS, current_spans, saved_spans
from .worksheet_column_identity import (COLUMN_IDS, FORMULA as FORMULA_COLUMN_PREFIX,
                                        after_deletion as column_ids_after_deletion,
                                        after_insertion as column_ids_after_insertion, current_ids, kept_ids,
                                        saved_ids, store as store_column_ids)
from .worksheet_number_format import (add_adaptive_formats, assign_formats, read_column_formats,
                                      read_position_formats, store_number_formats)
from .legacy_project_metadata import LEGACY_METADATA_VERSION, saved_analysis, saved_table_format, uses_import_metadata

MAX_ENTRY = 32 * 1024 * 1024
MAX_CELLS = 2_000_000
MAX_COLUMNS = 512
EDITABLE_LEGACY_XY = "Imported editable XY"
EDITABLE_LEGACY_COLUMNS = "Imported editable columns"
EDITABLE_LEGACY_STACKS = "Imported editable PDF stacks"
EDITABLE_LEGACY_EMF = "Imported editable EMF XY"
EDITABLE_LEGACY_FIXED_VALUES = {EDITABLE_LEGACY_COLUMNS, EDITABLE_LEGACY_STACKS, EDITABLE_LEGACY_EMF}


def _member(archive, name):
    info = archive.getinfo(name)
    if info.file_size > MAX_ENTRY:
        raise ValueError(f"Entry exceeds size limit: {name}")
    return archive.read(info).decode("utf-8-sig")


def _headers(names):
    used = set()
    result = []
    for index, name in enumerate(names, 1):
        base = str(name).strip() if name is not None else ""
        base = base or f"Column {index}"
        candidate, repeat = base, 2
        while candidate in used:
            candidate = f"{base} ({repeat})"
            repeat += 1
        used.add(candidate)
        result.append(candidate)
    return result


def decimal_comma(value):
    if isinstance(value, str) and re.fullmatch(r"[+-]?\d*,\d+(?:[eE][+-]?\d+)?", value.strip()):
        return value.replace(",", ".")
    return value


# A leading zero marks an identifier (00123), not a number. Only these prefixes can match.
_PADDED_ID = re.compile(r"[+-]?0[0-9]+")
_PADDED_LINE = re.compile(r"^[+-]?0[0-9]+$", re.MULTILINE)


def _has_padded_id(values):
    """Whether any text is a whole identifier with a leading zero, as ``_PADDED_ID.fullmatch`` decides.
    One search over the joined texts; texts that contain a line break fall back to the cell-by-cell test."""
    texts = [value for value in values if isinstance(value, str)]
    joined = "\n".join(texts)
    if joined.count("\n") == max(len(texts) - 1, 0):
        return _PADDED_LINE.search(joined) is not None
    return any(_PADDED_ID.fullmatch(value) for value in texts)


def _loses_integer(number, converted, text):
    # Scientific notation may be the shortest spelling of a copied float.
    return (abs(converted) >= 2**53 and number == number.to_integral_value()
            and Decimal.from_float(converted) != number
            and not ("e" in text.lower() and Decimal(str(converted)) == number))


def _validate_import_precision(numbers, converted, name):
    """Check only conversions near integer precision limits or possible underflow."""
    floats = converted.to_numpy(dtype=np.float64, na_value=np.nan)
    check = np.abs(floats) >= 2**53
    zero = floats == 0
    if zero.any():
        # Keep common zeros out of the Python/Decimal loop on sparse sheets.
        check |= zero & ~numbers.isin((0, "0", "0.0", "-0", "-0.0")).to_numpy()
    source = numbers.to_numpy()
    for row in np.flatnonzero(check):
        original = source[row]
        if isinstance(original, (float, np.floating)):
            continue
        text = str(original)
        try:
            number = Decimal(text)
        except InvalidOperation:
            raise ValueError(tr("worksheet.import_precision", column=name, row=row + 1)) from None
        value = float(floats[row])
        if (value == 0 and number != 0) or _loses_integer(number, value, text):
            raise ValueError(tr("worksheet.import_precision", column=name, row=row + 1))


def _table(headers, rows, kinds=None, *, max_columns=MAX_COLUMNS, decimal_mark="."):
    if not 1 <= len(headers) <= max_columns or len(headers) * len(rows) > MAX_CELLS:
        raise ValueError("Table has an unsupported size.")
    width = len(headers)
    lengths = set(map(len, rows))
    if any(length > width for length in lengths):
        raise ValueError("Table contains rows wider than the column metadata.")
    if any(length < width for length in lengths):
        rows = [list(row) + [None] * (width - len(row)) if len(row) < width else row for row in rows]
    frame = pd.DataFrame(rows, columns=_headers(headers), dtype=object)
    for index, name in enumerate(frame.columns):
        kind = kinds[index] if kinds else None
        if kind == "mixed":
            continue
        original = frame[name].replace("", np.nan)
        padded_id = kind is None and _has_padded_id(original)
        if padded_id or kind in {"text", "categorical", "label", "date", "datetime"}:
            frame[name] = original.astype("string")
            continue
        numbers = original.map(decimal_comma) if decimal_mark == "," else original
        converted = pd.to_numeric(numbers, errors="coerce", dtype_backend="numpy_nullable")
        if converted.notna().sum() == original.notna().sum():
            if kind is None and pd.api.types.is_float_dtype(converted):
                _validate_import_precision(numbers, converted, name)
            frame[name] = converted
        else:
            frame[name] = original.astype("string")
    return frame


def delimited_reader(handle, suffix, delimiter=None, *, strict=False):
    if delimiter is not None:
        return csv.reader(handle, delimiter=delimiter, strict=strict)
    first = handle.read(8192)
    handle.seek(0)
    try:
        dialect = csv.Sniffer().sniff(first, delimiters=",;\t")
    except csv.Error:
        dialect = "excel-tab" if suffix == ".tsv" else "excel"
    return csv.reader(handle, dialect, strict=strict)


def load_tables(path, *, restore_legacy=False, info_sheets=None, initial_sheet=None, import_warnings=None):
    path = Path(path)
    if path.suffix.lower() in {".prism", ".prismt", ".pzt", ".pzf", ".pzfx", ".xml"}:
        from .legacy_import import load_legacy

        return load_legacy(path, restore=restore_legacy, info_sheets=info_sheets,
                           initial_sheet=initial_sheet, import_warnings=import_warnings)
    if path.stat().st_size > MAX_ENTRY:
        raise ValueError("Input file exceeds 32 MiB.")
    if path.suffix.lower() == ".xlsx":
        with ZipFile(path) as archive:
            if sum(member.file_size for member in archive.infolist()) > 4 * MAX_ENTRY:
                raise ValueError("Workbook exceeds the decompressed size limit.")
        from openpyxl import load_workbook

        tables = {}
        with path.open("rb") as source:
            workbook = load_workbook(source, read_only=True, data_only=True, keep_links=False)
            try:
                for sheet in workbook.worksheets:
                    if (sheet.max_column or 1) * (sheet.max_row or 1) > MAX_CELLS:
                        raise ValueError(f'Worksheet "{sheet.title}" exceeds the table size limit.')
                    rows = sheet.iter_rows(values_only=True)
                    header = next(rows, ())
                    if not header:
                        continue
                    contents = []
                    width = len(header)
                    for row in rows:
                        width = max(width, len(row))
                        if (len(contents) + 1) * width > MAX_CELLS:
                            raise ValueError(f'Worksheet "{sheet.title}" exceeds the table size limit.')
                        contents.append(list(row))
                    tables[sheet.title] = _table(list(header) + [None] * (width - len(header)), contents)
            finally:
                workbook.close()
        return tables
    if path.suffix.lower() not in {".csv", ".tsv", ".txt"}:
        raise ValueError("Choose a CSV, TSV, XLSX or supported legacy project.")
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = delimited_reader(handle, path.suffix.lower())
        header = next(reader, [])
        width = len(header)
        if not 1 <= width <= MAX_COLUMNS:
            raise ValueError("Table has an unsupported size.")
        rows = []
        max_rows = MAX_CELLS // width
        for row in reader:
            if len(rows) >= max_rows:
                raise ValueError("Table has an unsupported size.")
            if len(row) > width:
                raise ValueError("Table contains rows wider than the column metadata.")
            rows.append(row)
        return {path.stem: _table(header, rows,
                                  decimal_mark="," if reader.dialect.delimiter == ";" else ".")}


def _remainder(left, right):
    result = np.remainder(left, right)
    return np.where(np.isfinite(left) & np.isfinite(right), result, np.nan)


BINARY = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
          ast.Div: operator.truediv, ast.Pow: operator.pow, ast.Mod: _remainder}
COMPARE = {ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Is: operator.eq, ast.IsNot: operator.ne, ast.Gt: operator.gt,
           ast.Lt: operator.lt, ast.GtE: operator.ge, ast.LtE: operator.le}
def _conditional(condition, yes, no):
    # Object arrays avoid an allocation proportional to text width times row count.
    if any(np.asarray(value).dtype.kind in {"O", "U", "S", "T"} for value in (yes, no)):
        yes, no = np.asarray(yes, dtype=object), np.asarray(no, dtype=object)
    return np.where(condition, yes, no)


def _numeric_present(values):
    return pd.to_numeric(pd.Series(np.atleast_1d(values)), errors="coerce").dropna().to_numpy(dtype=float)


def _average_if(source, criterion, values):
    source, values = np.asarray(source), np.asarray(values)
    if source.ndim != 1 or source.shape != values.shape or np.ndim(criterion) != 0:
        raise ValueError("AVERAGEIF requires two equal-length columns and one criterion.")
    if source.dtype.kind in {"f", "i", "u"} and isinstance(criterion, str):
        match = re.fullmatch(r"(<=|>=|<>|=|<|>)?\s*([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)", criterion)
        if not match:
            raise ValueError("AVERAGEIF needs a numeric criterion for a numeric column.")
        operators = {"=": np.equal, "<>": np.not_equal, "<": np.less,
                     ">": np.greater, "<=": np.less_equal, ">=": np.greater_equal}
        mask = np.isfinite(source) & operators[match[1] or "="](source, float(match[2]))
    else:
        mask = source == criterion
    filtered = _numeric_present(values[mask])
    return filtered.mean() if len(filtered) else np.nan


def _aggregate(fn, values):
    numbers = _numeric_present(values)
    return fn(numbers) if len(numbers) else np.nan


def _formula_numbers(value):
    array = np.asarray(value)
    if array.ndim and array.dtype.kind in "OSUT":
        array = pd.to_numeric(array, errors="coerce")
    return np.asarray(array, dtype=float)


def _add_present(left, right):
    return np.where(np.isnan(left), right, np.where(np.isnan(right), left, left + right))


def _aggregate_rows(column_operation, row_operation, values):
    if len(values) == 1:
        return _aggregate(column_operation, values[0])
    numbers = map(_formula_numbers, values)
    result = next(numbers)
    result = np.where(np.isfinite(result), result, np.nan)
    for number in numbers:
        result = row_operation(result, np.where(np.isfinite(number), number, np.nan))
    return result


_FACTORIALS = np.array([float(factorial(n)) for n in range(171)])


def _factorial(values):
    numbers = _formula_numbers(values)
    valid = (numbers >= 0) & (numbers <= 170) & (numbers == np.trunc(numbers))
    index = np.where(valid, numbers, 0).astype(np.intp)
    return np.where(valid, _FACTORIALS[index], np.nan)


def _round_decimal(value, places):
    if not isfinite(value) or not isfinite(places) or places != np.trunc(places):
        return np.nan
    if places < -308:
        return 0.0
    number = Decimal(str(value))
    if places >= -number.as_tuple().exponent:
        return value
    quantum = Decimal((0, (1,), -int(places)))
    return float(number.quantize(quantum))


_round_rows = np.frompyfunc(_round_decimal, 2, 1)


def _round(values, places=None):
    if places is None:
        return np.round(values)
    with localcontext(Context(prec=340, rounding=ROUND_HALF_UP)):
        return np.asarray(_round_rows(_formula_numbers(values), _formula_numbers(places)), dtype=float)


def _numeric_column(values):
    if np.ndim(values) != 1:
        raise ValueError("Use a column or a row-wise expression for CENTER, STANDARDIZE, ZSCORE or RANK.")
    numbers = pd.to_numeric(pd.Series(values), errors="coerce")
    return numbers.where(np.isfinite(numbers))


def _center_column(values, *, standardize=False):
    numbers = _numeric_column(values).to_numpy(dtype=float, na_value=np.nan)
    observed = numbers[np.isfinite(numbers)]
    if not len(observed):
        return numbers
    _, exponent = np.frexp(np.max(np.abs(observed)))
    # Scaling before the mean avoids overflow and does not round away the first offset.
    centered = np.ldexp(numbers, -exponent) - np.ldexp(observed[0], -exponent)
    centered -= np.nanmean(centered)
    if not standardize:
        return np.ldexp(centered, exponent)
    deviation = np.nanstd(centered, ddof=1) if len(observed) > 1 else 0.0
    return centered / deviation if deviation else np.full_like(centered, np.nan)


COLUMN_FORMULA_FUNCTIONS = {
    "CENTER": (1, _center_column),
    "STANDARDIZE": (1, lambda values: _center_column(values, standardize=True)),
    "ZSCORE": (1, lambda values: _center_column(values, standardize=True)),
    "RANK": (1, lambda values: _numeric_column(values).rank(method="average").to_numpy(dtype=float)),
}


def _blank_cell(value):
    return _missing(value) or (isinstance(value, (float, np.floating)) and not isfinite(value))


_check_blank = np.frompyfunc(_blank_cell, 1, 1)
_RAW_FORMULA_ARGUMENTS = {"ISBLANK", "IS_DEFINED", "CONCATENATE"}


def _is_blank(values):
    return np.asarray(_check_blank(values), dtype=bool)


def _concatenated_cell(value):
    if isinstance(value, str):
        return value
    if _blank_cell(value):
        return ""
    if isinstance(value, (bool, np.bool_)):
        return str(int(value))
    if isinstance(value, (float, np.floating)):
        return str(value).removesuffix(".0")
    return str(value)


_text_cell = np.frompyfunc(_concatenated_cell, 1, 1)


def _concatenate(*values):
    return reduce(np.add, (np.asarray(_text_cell(value), dtype=object) for value in values))


ELEMENTWISE_FORMULA_FUNCTIONS = {
    **SPECIAL_FORMULA_FUNCTIONS,
    **DISTRIBUTION_FUNCTIONS,
    "ISBLANK": (1, _is_blank), "IS_DEFINED": (1, lambda values: np.logical_not(_is_blank(values))),
    "CONCATENATE": (range(2, 129), _concatenate),
    "CEIL": (1, np.ceil), "FLOOR": (1, np.floor), "INT": (1, np.trunc), "SGN": (1, np.sign),
    "ROUND": (range(1, 3), _round), "FACT": (1, _factorial),
    "SQR": (1, np.square),
    "ABS": (1, np.abs), "SQRT": (1, np.sqrt), "EXP": (1, np.exp), "LN": (1, np.log),
    "LOG": (1, np.log10), "LOG10": (1, np.log10), "LOG2": (1, np.log2), "POWER": (2, np.power),
    "LOGIT": (1, lambda p: np.log(p) - np.log1p(-p)),
    "SIN": (1, np.sin), "COS": (1, np.cos), "TAN": (1, np.tan),
    "ARCSIN": (1, np.arcsin), "ARCCOS": (1, np.arccos), "ARCTAN": (1, np.arctan),
    "ARCTAN2": (2, np.arctan2), "RAD": (1, np.deg2rad), "DEG": (1, np.rad2deg),
    "SINH": (1, np.sinh), "COSH": (1, np.cosh), "TANH": (1, np.tanh),
    "ARCSINH": (1, np.arcsinh), "ARCCOSH": (1, np.arccosh), "ARCTANH": (1, np.arctanh),
}

FUNCTIONS = {
    **ELEMENTWISE_FORMULA_FUNCTIONS, **COLUMN_FORMULA_FUNCTIONS,
    "MEAN": (1, lambda v: _aggregate(np.mean, v)),
    "AVERAGE": (1, lambda v: _aggregate(np.mean, v)),
    "SUM": (range(1, 129), lambda *v: _aggregate_rows(np.sum, _add_present, v)),
    "MIN": (range(1, 129), lambda *v: _aggregate_rows(np.min, np.fmin, v)),
    "MAX": (range(1, 129), lambda *v: _aggregate_rows(np.max, np.fmax, v)),
    "MEDIAN": (1, lambda v: _aggregate(np.median, v)),
    "COUNT": (1, lambda v: len(_numeric_present(v))),
    "AVERAGEIF": (3, _average_if), "IF": (3, _conditional),
    "AND": (range(2, 129), lambda *conditions: reduce(np.logical_and, conditions)),
    "OR": (range(2, 129), lambda *conditions: reduce(np.logical_or, conditions)),
    "NOT": (1, np.logical_not),
}


SHEET_LOGIC = {"and", "or", "not"}


def _after_operand(token):
    kind, value = token
    return (kind in {tokenize.NUMBER, tokenize.STRING} or (kind, value) == (tokenize.OP, ")")
            or kind == tokenize.NAME and value not in SHEET_LOGIC and value.upper() not in WINDOW_CLAUSES | {"BY"})


def worksheet_logic_tokens(tokens):
    """Lower logical keywords in operator positions, preserving columns and string literals."""
    insignificant = {tokenize.NL, tokenize.NEWLINE, tokenize.COMMENT, tokenize.ENDMARKER}
    significant = []
    for token in tokens:
        if token.type in insignificant:
            continue
        if token.type == tokenize.OP and token.string == "<>":
            # Some Python versions tokenize this worksheet operator as one token.
            significant.extend(((tokenize.OP, "<"), (tokenize.OP, ">")))
        else:
            significant.append((token.type, token.string))
    result = []
    previous = (None, "")
    for index, (kind, value) in enumerate(significant):
        following = significant[index + 1] if index + 1 < len(significant) else (None, "")
        if kind == tokenize.NAME and value.lower() in SHEET_LOGIC:
            name = value.lower()
            after_operand = _after_operand(previous)
            if name in {"and", "or"} and after_operand:
                value = name
            elif following == (tokenize.OP, "("):
                value = name.upper()
            elif name == "not" and not after_operand and following[0] in {
                    tokenize.NAME, tokenize.NUMBER, tokenize.STRING}:
                value = name
        previous = (kind, value)
        result.append(previous)
    return result


def _formula_operators(tokens):
    result = []
    previous = (None, "")
    for kind, value in worksheet_logic_tokens(tokens):
        if kind == tokenize.OP and value == "^":
            value = "**"
        elif kind == tokenize.NAME and value.upper() == "MOD" and _after_operand(previous):
            kind, value = tokenize.OP, "%"
        elif kind == tokenize.NAME and value == "is":
            raise ValueError("Use = or <> for a worksheet comparison.")
        previous = (kind, value)
        result.append(previous)
    return result


def bind_worksheet_letters(expression, columns):
    """Resolve worksheet letters once, alongside the existing name-based syntax."""
    names = set(columns)
    aliases = {column_label(index): name for index, name in enumerate(columns)}
    source = expression.strip().removeprefix("=").strip()
    try:
        tokens = worksheet_logic_tokens(tokenize.generate_tokens(StringIO(source).readline))
    except (SyntaxError, tokenize.TokenError) as error:
        raise ValueError("Invalid formula syntax.") from error
    result = []
    previous = (None, "")
    for index, (kind, value) in enumerate(tokens):
        following = tokens[index + 1] if index + 1 < len(tokens) else None
        letter = value.upper()
        if (kind == tokenize.NAME and value not in names and letter in aliases
                and following != (tokenize.OP, "(") and value not in SHEET_LOGIC
                and not (letter == "BY" and previous[1].upper() == "ORDER")
                and not (letter == "MOD" and _after_operand(previous))):
            result.extend([(tokenize.NAME, "COL"), (tokenize.OP, "("),
                           (tokenize.STRING, repr(aliases[letter])), (tokenize.OP, ")")])
        else:
            result.append((kind, value))
        previous = (kind, value)
    return "=" + tokenize.untokenize(result).strip() if result != tokens else expression


def _worksheet_comparisons(tokens):
    """Reserve the otherwise unsupported AST identity slots for caseless = and <>."""
    result = []
    for token in tokens:
        if token == (tokenize.OP, "="):
            result.append((tokenize.NAME, "is"))
        elif token == (tokenize.OP, ">") and result and result[-1] == (tokenize.OP, "<"):
            result[-1:] = [(tokenize.NAME, "is"), (tokenize.NAME, "not")]
        else:
            result.append(token)
    return result


RANDOM_FORMULA_CALLS = {"GAUSS", "RND"}
_RANDOM_CALL_TEXT = re.compile(r"\b(?:GAUSS|RND)\s*\(", re.IGNORECASE)
_SEED_PREFIX = re.compile(r"^WITH_SEED\s*\(\s*([0-9]{1,20})\s*,", re.IGNORECASE)


def _formula_tree(expression):
    source = expression.strip().removeprefix("=").strip()
    seed = None
    if match := _SEED_PREFIX.match(source):
        seed = int(match[1])
        if seed >= 2**64 or not source.endswith(")"):
            raise ValueError("Use WITH_SEED with a whole number from 0 through 2^64 − 1 and a formula.")
        source = source[match.end():-1].strip()
    if not source or len(source) > 2048:
        raise ValueError("Enter a formula of up to 2048 characters.")
    try:
        tokens = tokenize.generate_tokens(StringIO(source).readline)
        window = lower_window_clauses(_formula_operators(tokens))
        tree = ast.parse(tokenize.untokenize(_worksheet_comparisons(window)), mode="eval")
    except (SyntaxError, tokenize.TokenError) as error:
        raise ValueError("Invalid formula syntax.") from error
    if sum(1 for _ in ast.walk(tree)) > 128:
        raise ValueError("Formula is too complex.")
    return tree, seed


def formula_column_references(expression, *, worksheet_columns=None):
    """Read worksheet references without evaluating a formula on the table."""
    if worksheet_columns is not None:
        expression = bind_worksheet_letters(expression, worksheet_columns)
    tree, _ = _formula_tree(expression)
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)]
    called_names = {node.func for node in calls}
    references = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name) and node not in called_names}
    for call in calls:
        if (isinstance(call.func, ast.Name) and call.func.id.upper() == "COL" and len(call.args) == 1
                and isinstance(call.args[0], ast.Constant) and isinstance(call.args[0].value, str)):
            references.add(call.args[0].value)
    return references


def rename_formula_columns(expression, names):
    """Rewrite column references while retaining worksheet formula syntax."""
    references = formula_column_references(expression) & names.keys()
    if not references:
        return expression

    class RenameColumns(ast.NodeTransformer):
        def visit_Call(self, node):
            if (isinstance(node.func, ast.Name) and node.func.id.upper() == "COL"
                    and len(node.args) == 1 and isinstance(arg := node.args[0], ast.Constant)
                    and isinstance(arg.value, str) and arg.value in references):
                node.args[0] = ast.Constant(names[arg.value])
            else:
                node.args = [self.visit(arg) for arg in node.args]
            return node

        def visit_Name(self, node):
            if node.id in references:
                return ast.Call(func=ast.Name(id="COL", ctx=ast.Load()), args=[ast.Constant(names[node.id])], keywords=[])
            return node

    source = expression.strip().removeprefix("=").strip()
    tokens = worksheet_logic_tokens(tokenize.generate_tokens(StringIO(source).readline))
    window = any(previous == (tokenize.OP, ")") and value.upper() in WINDOW_CLAUSES
                 for previous, (kind, value) in zip(tokens, tokens[1:]) if kind == tokenize.NAME)
    updated = []
    for index, (kind, value) in enumerate(tokens):
        following = tokens[index + 1] if index + 1 < len(tokens) else None
        if (kind == tokenize.STRING and index >= 2 and tokens[index - 2][0] == tokenize.NAME
                and tokens[index - 2][1].upper() == "COL" and tokens[index - 1] == (tokenize.OP, "(")
                and following == (tokenize.OP, ")")):
            literal = ast.literal_eval(value)
            if isinstance(literal, str) and literal in references:
                value = repr(names[literal])
        elif (kind == tokenize.NAME and value in references and following != (tokenize.OP, "(")
              and not (value.upper() == "MOD" and index and _after_operand(tokens[index - 1]))
              and not (window and value.upper() in WINDOW_KEYWORDS | {"BY"})):
            updated.extend([(tokenize.NAME, "COL"), (tokenize.OP, "("),
                            (tokenize.STRING, repr(names[value])), (tokenize.OP, ")")])
            continue
        updated.append((kind, value))
    renamed = "=" + tokenize.untokenize(updated).strip()
    before, seed = _formula_tree(expression)
    after, updated_seed = _formula_tree(renamed)
    if updated_seed != seed or ast.dump(after) != ast.dump(RenameColumns().visit(before)):
        raise ValueError(tr("variables.error.formula_reference", name=min(references)))
    return renamed


@lru_cache(maxsize=32)
def formula_calculation_order(items):
    """Plan once per set of expressions, independent of rows and display order."""
    names = dict(items).keys()
    dependencies = {name: formula_column_references(expression) & names for name, expression in items}
    seen = set()
    for name, inputs in dependencies.items():
        if not inputs <= seen:
            break
        seen.add(name)
    else:
        return tuple(names)
    try:
        # Register the display order first so ties have a reproducible order on disk.
        graph = TopologicalSorter(dict.fromkeys(names, ()))
        for name, inputs in dependencies.items():
            graph.add(name, *inputs)
        return tuple(graph.static_order())
    except CycleError as error:
        raise ValueError("A calculated column cannot depend on itself, directly or indirectly.") from error


def seeded_formula(expression):
    """Give a stored formula an independent seed once, leaving existing seeds intact."""
    if not _RANDOM_CALL_TEXT.search(expression):
        return expression
    tree, seed = _formula_tree(expression)
    if seed is not None or not any(
            isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id.upper() in RANDOM_FORMULA_CALLS for node in ast.walk(tree)):
        return expression
    source = expression.strip().removeprefix("=").strip()
    return f"=WITH_SEED({randbits(64)}, {source})"


def _random_values(name, rng, n, first, second):
    first, second = (_formula_numbers(arg) for arg in (first, second))
    finite = np.isfinite(first) & np.isfinite(second)
    if name == "GAUSS":
        return np.where(finite & (second >= 0), first + second * rng.standard_normal(n), np.nan)
    fraction = rng.random(n)
    # Interpolating between endpoints avoids overflow when upper - lower does not fit in float64.
    values = first * (1 - fraction) + second * fraction
    values = np.where(first == second, first, values)
    return np.where(finite & (second >= first), values, np.nan)


def _casefold_text(value):
    if isinstance(value, str):
        return value.casefold()
    if isinstance(value, np.ndarray) and value.dtype.kind in {"O", "U"}:
        return np.array([item.casefold() if isinstance(item, str) else item for item in value], dtype=object)
    return value


def formula(frame, expression, *, info=None):
    """Evaluate arithmetic, comparisons and whitelisted functions only."""
    tree, seed = _formula_tree(expression)
    rng = None
    def column(name, *, raw=False):
        if name not in frame:
            raise ValueError(f"Unknown column: {name}")
        data = frame[name]
        if raw:
            return data.to_numpy(dtype=object)
        if pd.api.types.is_numeric_dtype(data):
            return data.to_numpy(dtype=float, na_value=np.nan)
        return data.fillna("").astype(str).to_numpy()

    def info_value(name):
        key = name.strip().casefold()
        if info is None or key not in info:
            raise ValueError(f"Unknown Info constant: {name}")
        value = info[key]
        if value is None:
            raise ValueError(f"Ambiguous Info constant: {name}")
        number = decimal_comma(value.strip())
        if re.fullmatch(r"[+-]?(?:(?:0|[1-9]\d*)(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?", number):
            parsed = float(number)
            if isfinite(parsed):
                return parsed
        return value

    def evaluate(node, *, raw=False, filter_text=False):
        nonlocal rng
        if isinstance(node, ast.Constant) and type(node.value) in {int, float, str, bool}:
            return float(node.value) if type(node.value) in {int, float} else node.value
        if isinstance(node, ast.Name):
            return column(node.id, raw=raw)
        if isinstance(node, ast.BoolOp) and type(node.op) in {ast.And, ast.Or}:
            operation = np.logical_and if isinstance(node.op, ast.And) else np.logical_or
            return reduce(operation, (evaluate(value, filter_text=filter_text) for value in node.values))
        if isinstance(node, ast.UnaryOp) and type(node.op) in {ast.UAdd, ast.USub, ast.Not}:
            result = evaluate(node.operand, filter_text=filter_text)
            if isinstance(node.op, ast.Not):
                return np.logical_not(result)
            return -result if isinstance(node.op, ast.USub) else +result
        if isinstance(node, ast.BinOp) and type(node.op) in BINARY:
            lhs = evaluate(node.left, filter_text=filter_text)
            rhs = evaluate(node.right, filter_text=filter_text)
            if isinstance(lhs, str) or isinstance(rhs, str):
                raise ValueError("Arithmetic requires numeric operands.")
            return BINARY[type(node.op)](lhs, rhs)
        if isinstance(node, ast.Compare) and len(node.ops) == 1 and type(node.ops[0]) in COMPARE:
            operation = type(node.ops[0])
            lhs = evaluate(node.left, filter_text=filter_text)
            rhs = evaluate(node.comparators[0], filter_text=filter_text)
            if filter_text or operation in {ast.Is, ast.IsNot}:
                lhs, rhs = _casefold_text(lhs), _casefold_text(rhs)
            return COMPARE[operation](lhs, rhs)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords:
            name = node.func.id.upper()
            if name in RANDOM_FORMULA_CALLS:
                if len(node.args) != 2:
                    raise ValueError(argument_count_message(name, range(2, 3)))
                if rng is None:
                    rng = np.random.Generator(np.random.PCG64(seed))
                return _random_values(name, rng, len(frame),
                                      *(evaluate(arg, filter_text=filter_text) for arg in node.args))
            if name == "CASE_INSENSITIVE" and len(node.args) == 1:
                return evaluate(node.args[0], raw=raw, filter_text=True)
            if name in {"COL", "INFO"} and len(node.args) == 1 and isinstance(node.args[0], ast.Constant):
                value = node.args[0].value
                if isinstance(value, str):
                    return column(value, raw=raw) if name == "COL" else info_value(value)
            if name == WINDOW_FUNCTION and len(node.args) == 7:
                statistic, values, partition, condition, order, ascending, rows = node.args
                if not isinstance(statistic, ast.Constant) or not isinstance(statistic.value, str):
                    raise ValueError("Unknown worksheet statistic.")
                keys = order.elts if isinstance(order, ast.Tuple) else [order]
                directions = ascending.elts if isinstance(ascending, ast.Tuple) else [ascending]
                if len(keys) != len(directions) or not keys or any(
                        not isinstance(direction, ast.Constant) or type(direction.value) is not bool
                        for direction in directions):
                    raise ValueError("Invalid worksheet sort direction.")
                bounds = None
                if not absent(rows):
                    if not isinstance(rows, ast.Tuple) or len(rows.elts) != 2 or any(
                            not isinstance(node, ast.Constant) or (
                                node.value is not None and (type(node.value) is not int or not 0 <= node.value <= 9_999_999))
                            for node in rows.elts):
                        raise ValueError("Invalid worksheet row bounds.")
                    bounds = tuple(node.value for node in rows.elts)
                group = None if absent(partition) else evaluate(partition, raw=True, filter_text=filter_text)
                mask = None if absent(condition) else evaluate(condition, filter_text=True)
                sort_keys = [(evaluate(key, raw=True, filter_text=filter_text), direction.value)
                             for key, direction in zip(keys, directions, strict=True) if not absent(key)]
                return worksheet_statistic(statistic.value, evaluate(values, raw=True, filter_text=filter_text),
                                           group, mask, len(frame),
                                           sort_keys=sort_keys, bounds=bounds)
            if name in FUNCTIONS:
                arity, function = FUNCTIONS[name]
                supported = len(node.args) == arity if isinstance(arity, int) else len(node.args) in arity
                if supported:
                    return function(*(evaluate(arg, raw=name in _RAW_FORMULA_ARGUMENTS, filter_text=filter_text)
                                      for arg in node.args))
                if isinstance(arity, range):
                    raise ValueError(argument_count_message(name, arity))
        raise ValueError("Unsupported expression in calculated column.")

    def absent(node):
        return isinstance(node, ast.Constant) and node.value is None

    try:
        with np.errstate(all="ignore"):
            value = evaluate(tree.body)
            if np.iscomplexobj(value):
                raise ValueError("Complex values are not supported in calculated columns.")
            result = pd.Series(value, index=frame.index)
    except (TypeError, ZeroDivisionError, OverflowError, ArithmeticError) as error:
        raise ValueError("Invalid operation in calculated column.") from error
    if pd.api.types.is_numeric_dtype(result):
        result = result.replace([np.inf, -np.inf], np.nan)
    return result


@lru_cache(maxsize=4096)
def _info_references_cached(expression):
    tree, _ = _formula_tree(expression)
    return frozenset(
        node.args[0].value.strip().casefold()
        for node in ast.walk(tree)
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id.upper() == "INFO" and len(node.args) == 1
            and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str))
    )


def info_references(expression):
    """Return the constant names used by an already validated formula."""
    return set(_info_references_cached(expression))


@dataclass
class Dataset:
    raw: pd.DataFrame
    formulas: dict[str, str] = field(default_factory=dict)
    analyses: list[tuple[str, dict]] = field(default_factory=list)
    excluded: set[tuple[int, int]] = field(default_factory=set)
    table_format: str = "multivariable"
    graph_styles: dict[int, dict] = field(default_factory=dict)
    info: Mapping[str, str | None] = field(default_factory=dict)
    analysis_ids: dict[int, str] = field(default_factory=dict)
    analysis_sources: dict[int, ResultSource] = field(default_factory=dict)
    # Literal sheet names per analysis slot. Display only: they never reach the statistical engine.
    analysis_labels: dict[int, str] = field(default_factory=dict)
    column_order: tuple[str, ...] | None = None

    cell_backgrounds: dict[tuple[int, str], str] = field(default_factory=dict)
    result_backgrounds: dict[int, dict[str, dict[tuple[int, int], str]]] = field(default_factory=dict)
    # Display-only number formats: per column name on the data, per analysis slot, result sheet and column
    # position on the results. Replaced, never mutated, so undo snapshots and recovery copies can share them.
    number_formats: dict[str, dict] = field(default_factory=dict)
    result_number_formats: dict[int, dict[str, dict[int, dict]]] = field(default_factory=dict)
    row_heights: dict[int, int] = field(default_factory=dict)
    # Display-only text styles (font, size, color, bold, italic, underline, alignment) as row runs per column:
    # by column name on the data, by position per analysis slot and result sheet on the results. Immutable
    # stores, replaced on every change, so undo snapshots and recovery copies can share them.
    text_styles: TextStyles = field(default_factory=TextStyles)
    result_text_styles: dict[int, dict[str, TextStyles]] = field(default_factory=dict)
    # The CSV or TSV file the worksheet was imported from and can be updated from (``analisi.source_link``), or
    # None. Immutable, replaced by a change, so Undo restores it with the data.
    source_link: object = None
    worksheet_titles: WorksheetTitles = field(default_factory=WorksheetTitles)
    conditional_formats: tuple = ()
    result_conditional_formats: dict[int, tuple] = field(default_factory=dict)
    uid: str | None = field(default=None, repr=False, compare=False)

    @property
    def displayed_backgrounds(self):
        positions = {name: index for index, name in enumerate(self.columns)}
        return {(row, positions[name]): color for (row, name), color in self.cell_backgrounds.items()}

    def set_background(self, box, color):
        columns = self.columns
        self.cell_backgrounds = paint_cells(self.cell_backgrounds, box, (len(self.raw), len(columns)), color, columns)

    def set_row_heights(self, rows, height):
        self.row_heights = assign_row_heights(self.row_heights, rows, height, len(self.raw))

    @property
    def displayed_number_formats(self):
        """Worksheet position → format, for the grids."""
        if not self.number_formats:
            return {}
        positions = {name: index for index, name in enumerate(self.columns)}
        return {positions[name]: spec for name, spec in self.number_formats.items() if name in positions}

    def set_number_format(self, names, spec):
        """Show the named columns with ``spec``; ``None`` or Automatic restores the usual display."""
        columns = set(self.columns)
        if any(name not in columns for name in names):
            raise ValueError("A number format references an unknown column.")
        self.number_formats = assign_formats(self.number_formats, names, spec)

    def set_result_number_format(self, slot, name, positions, spec):
        sheets = self.result_number_formats.get(slot, {})
        current = sheets.get(name, {})
        changed = assign_formats(current, positions, spec)
        if changed is current:
            return
        sheets = {**sheets, name: changed} if changed else {key: value for key, value in sheets.items() if key != name}
        self.result_number_formats = ({**self.result_number_formats, slot: sheets} if sheets else
                                      {key: value for key, value in self.result_number_formats.items()
                                       if key != slot})

    def set_text_style(self, box, changes):
        """Change the text of the cells in ``box`` (top, left, bottom, right) of the data table.

        ``changes`` maps attributes to values, or to ``None`` to inherit them again. Only the rows and columns
        that exist take a style; nothing recalculates."""
        top, left, bottom, right = box
        columns = self.columns
        keys = list(columns[max(0, left):max(0, right + 1)])
        self.text_styles = self.text_styles.apply(keys, max(0, top), min(len(self.raw), bottom + 1), changes)

    def clear_text_style(self, box):
        top, left, bottom, right = box
        columns = self.columns
        keys = list(columns[max(0, left):max(0, right + 1)])
        self.text_styles = self.text_styles.clear(keys, max(0, top), min(len(self.raw), bottom + 1))

    def set_result_text_style(self, slot, name, box, shape, changes):
        """The same on a result sheet of analysis ``slot``; ``changes=None`` restores the text."""
        sheets = self.result_text_styles.get(slot, {})
        current = sheets.get(name, TextStyles())
        top, left, bottom, right = box
        rows, columns = shape
        keys = list(range(max(0, left), min(columns, right + 1)))
        top, stop = max(0, top), min(rows, bottom + 1)
        changed = current.clear(keys, top, stop) if changes is None else current.apply(keys, top, stop, changes)
        if changed is current:
            return
        sheets = {**sheets, name: changed} if changed else {key: value for key, value in sheets.items() if key != name}
        self.result_text_styles = ({**self.result_text_styles, slot: sheets} if sheets else
                                   {key: value for key, value in self.result_text_styles.items() if key != slot})

    def set_result_background(self, slot, name, box, shape, color):
        sheets = self.result_backgrounds.get(slot, {})
        current = sheets.get(name, {})
        changed = paint_cells(current, box, shape, color)
        if changed is current:
            return
        sheets = {**sheets, name: changed} if changed else {key: value for key, value in sheets.items() if key != name}
        self.result_backgrounds = ({**self.result_backgrounds, slot: sheets} if sheets else
                                   {key: value for key, value in self.result_backgrounds.items() if key != slot})

    def set_result_conditional_formats(self, slot, rules, *, analysis_id=""):
        validated = validate_result_conditional_rules(rules, default_analysis_id=analysis_id)
        if validated == self.result_conditional_formats.get(slot, ()):
            return
        self.result_conditional_formats = (
            {**self.result_conditional_formats, slot: validated}
            if validated
            else {key: value for key, value in self.result_conditional_formats.items() if key != slot}
        )

    @property
    def columns(self):
        return self.column_order if self.column_order is not None else (*self.raw.columns, *self.formulas)

    @property
    def source_indices(self):
        """For each worksheet column, its raw index or None for a formula."""
        if self.column_order is None:
            return (*range(len(self.raw.columns)), *(None for _ in self.formulas))
        indices = {name: index for index, name in enumerate(self.raw.columns)}
        return tuple(indices.get(name) for name in self.column_order)

    def source_span(self, left, stop):
        indices = self.source_indices[left:stop]
        if indices and len(indices) == stop - left and None not in indices:
            return indices[0], indices[-1] + 1
        return None

    @property
    def worksheet_excluded(self):
        if not self.excluded or self.column_order is None:
            return self.excluded
        indices = {source: column for column, source in enumerate(self.source_indices)}
        return {(row, indices[source]) for row, source in self.excluded}

    @property
    def locked_columns(self):
        if self.raw.attrs.get("xy_axis", {}).get("mode") == "series":
            return (self.raw.columns.get_loc(self.raw.attrs["worksheet_roles"]["x"][0]),)
        if self.table_format == EDITABLE_LEGACY_STACKS:
            return (0,)
        if self.table_format == EDITABLE_LEGACY_COLUMNS:
            return tuple(index for index, name in enumerate(self.raw.columns) if name == "Group")
        if self.table_format == EDITABLE_LEGACY_EMF:
            return tuple(index for index, name in enumerate(self.raw.columns) if name == "Series")
        return (2, 3) if self.table_format == EDITABLE_LEGACY_XY else ()

    def __post_init__(self):
        if self.uid is None:
            self.uid = uuid4().hex
        elif not isinstance(self.uid, str) or not self.uid or len(self.uid) > 64:
            raise ValueError("Invalid worksheet identity.")
        self.excluded.update(tuple(value) for value in self.raw.attrs.get("excluded", []))
        self.table_format = saved_table_format(self.raw.attrs.get("table_format", self.table_format))
        if not self.analyses:
            self.analyses = list(self.raw.attrs.get("legacy_recipes", []))
            if self.analyses and not self.graph_styles:
                self.graph_styles = deepcopy(self.raw.attrs.get("legacy_graph_styles", {}))
            if self.analyses and not self.analysis_ids and not self.analysis_sources:
                self.analysis_ids = dict(self.raw.attrs.get("legacy_analysis_ids", {}))
                self.analysis_sources = dict(self.raw.attrs.get("legacy_analysis_sources", {}))
        imported = self.raw.attrs.get("legacy_formulas", {})
        imported = {name: recipe for name, recipe in imported.items() if name in self.raw}
        if imported and not self.formulas:
            imported_order = tuple(self.raw.columns)
            kept = [column for column, name in enumerate(self.raw) if name not in imported]
            indices = {original: new for new, original in enumerate(kept)}
            self.excluded = {(row, indices[col]) for row, col in self.excluded if col in indices}
            self.raw = self.raw.iloc[:, kept].copy()
            keep_source_columns(self.raw)
            self.raw.attrs.pop("legacy_formulas")
            self.raw.attrs.pop("excluded", None)
            self.formulas = imported
            if imported_order != (*self.raw.columns, *self.formulas):
                self.column_order = imported_order

    def frame(self, mask_excluded=False):
        computed = self.raw.copy()
        axis = self.raw.attrs.get("xy_axis")
        x_name = x_values = None
        if axis and axis["mode"] != "series":
            from .xy_axis import coordinates
            x_name = self.raw.attrs["worksheet_roles"]["x"][0]
            x_values = coordinates(self.raw[x_name], axis)
            computed[x_name] = x_values
        computed.attrs["table_format"] = self.table_format
        computed.attrs["dataset_uid"] = self.uid
        computed.attrs[ROW_SPANS] = current_spans(self.raw)
        computed.attrs[COLUMN_IDS] = current_ids(self.raw, self.formulas)
        # Group positions once. Per-cell assignment repeatedly enters pandas'
        # scalar setter on sheets with thousands of exclusions.
        masked_columns = {}
        if mask_excluded or self.formulas:
            for row, column in self.excluded:
                masked_columns.setdefault(column, []).append(row)
        for column, rows in masked_columns.items():
            original = computed.iloc[:, column]
            if pd.api.types.is_integer_dtype(original) or pd.api.types.is_bool_dtype(original):
                computed.isetitem(column, original.convert_dtypes())
            computed.iloc[rows, column] = pd.NA
        # Positional row and column name, captured before formulas or a column reorder move the cells.
        # A masked frame can then tell an excluded cell from a cell that was already missing.
        excluded_cells = None
        if mask_excluded:
            names = [str(column) for column in computed.columns]
            excluded_cells = {(int(row), names[column]) for row, column in self.excluded if 0 <= column < len(names)}
        order = formula_calculation_order(tuple(self.formulas.items()))
        for name in order:
            computed[name] = formula(computed, self.formulas[name], info=self.info)
        if not mask_excluded:
            for column in masked_columns:
                original = x_values if x_name is not None and self.raw.columns[column] == x_name else self.raw.iloc[:, column]
                computed.isetitem(column, original)
        if self.column_order is not None or order != tuple(self.formulas):
            computed = computed.loc[:, list(self.columns)]
        if self.worksheet_titles.columns:
            ids = computed.attrs[COLUMN_IDS]
            labels = self.worksheet_titles.columns
            computed.attrs["worksheet_series_labels"] = {
                name: labels[ids[name]] + (suffix.group() if (suffix := re.search(r" \[.*?\](?: \(\d+\))?$", name)) else "")
                for name in computed if ids[name] in labels
            }
        titles = self.worksheet_titles
        if titles.common or titles.individual:
            # Titles written for replicate subcolumns: labels for graphs that name single subcolumns.
            computed.attrs["worksheet_subtitles"] = {"shared": titles.shared, "common": dict(titles.common),
                                                     "individual": dict(titles.individual)}
        if excluded_cells is not None:
            computed.attrs["excluded_cells"] = excluded_cells
        return computed

    def set_formula(self, name, expression):
        if not name.strip() or name in self.raw:
            raise ValueError("Choose a new column name.")
        candidate = copy(self)
        candidate.formulas = {**self.formulas, name: seeded_formula(expression)}
        if self.column_order is not None and name not in self.formulas:
            candidate.column_order = (*self.column_order, name)
        candidate.frame()
        if name not in self.formulas:
            # A stale name-based reference must remain missing when a formula is newly created.
            self.conditional_formats = retarget_rule_column(self.conditional_formats, FORMULA_COLUMN_PREFIX + name)
        self.formulas, self.column_order = candidate.formulas, candidate.column_order

    def can_enter_formula(self, column):
        return self.table_format == "multivariable" and 0 <= column < len(self.columns)

    def column_has_values(self, column):
        source = self.source_indices[column]
        return source is not None and self.raw.iloc[:, source].notna().any()

    def set_worksheet_formula(self, column, expression, *, replace_values=False):
        """Create or edit a calculated variable at the selected worksheet position."""
        if not self.can_enter_formula(column):
            raise ValueError("Select a variable in a multiple-variables table.")
        order = self.columns
        name, source = order[column], self.source_indices[column]
        expression = bind_worksheet_letters(expression, order)
        if source is None:
            self.set_formula(name, expression)
            return
        if len(self.raw.columns) == 1:
            raise ValueError("Keep at least one source column in a worksheet with formulas.")
        if not replace_values and self.column_has_values(column):
            raise ValueError("Confirm replacement of the existing values before creating a formula.")

        candidate = copy(self)
        candidate.raw = self.raw.drop(columns=name)
        keep_source_columns(candidate.raw)
        store_column_ids(candidate.raw, column_ids_after_deletion(self.raw, [name]))
        if "worksheet_roles" in candidate.raw.attrs:
            roles = candidate.raw.attrs["worksheet_roles"]
            groups = [[member for member in group if member != name] for group in roles["y"]]
            candidate.raw.attrs["worksheet_roles"] = {
                "x": [member for member in roles["x"] if member != name],
                "y": [group for group in groups if group],
            }
        candidate.excluded = {(row, index - (index > source)) for row, index in self.excluded if index != source}
        candidate.column_order = None
        candidate.set_formula(name, expression)
        candidate.formulas = {column_name: candidate.formulas[column_name] for column_name in order
                              if column_name in candidate.formulas}
        candidate.column_order = order if order != candidate.columns else None

        if candidate.conditional_formats:
            candidate.conditional_formats = retarget_rule_column(
                candidate.conditional_formats, current_ids(self.raw)[name], FORMULA_COLUMN_PREFIX + name)
        self.raw, self.excluded = candidate.raw, candidate.excluded
        self.formulas, self.column_order = candidate.formulas, candidate.column_order
        self.conditional_formats = candidate.conditional_formats

    def can_freeze_worksheet_formula(self, column):
        return self.can_enter_formula(column) and self.columns[column] in self.formulas

    def freeze_worksheet_formula(self, column):
        """Replace a calculated column with its current values at the same position."""
        if not self.can_freeze_worksheet_formula(column):
            raise ValueError("Select a calculated column.")
        order = self.columns
        name = order[column]
        width = len(self.raw.columns) + 1
        if width > MAX_CELLS or len(self.raw) * width > MAX_CELLS:
            raise ValueError("A project table exceeds the size limit.")

        values = self.frame()[name]
        position = sum(index is not None for index in self.source_indices[:column])
        raw = self.raw.copy()
        raw.insert(position, name, values)
        ids = column_ids_after_insertion(self.raw, name)
        store_column_ids(raw, ids)
        formulas = {key: expression for key, expression in self.formulas.items() if key != name}
        excluded = {(row, index + (index >= position)) for row, index in self.excluded}
        self.raw, self.formulas, self.excluded = raw, formulas, excluded
        self.column_order = order if order != (*raw.columns, *formulas) else None
        self.conditional_formats = retarget_rule_column(self.conditional_formats, FORMULA_COLUMN_PREFIX + name, ids[name])


def _validated_column_order(order, source_columns, formulas):
    if (not isinstance(order, list) or not all(isinstance(name, str) for name in order)
            or [name for name in order if name not in formulas] != list(source_columns)
            or [name for name in order if name in formulas] != list(formulas)):
        raise ValueError("Invalid saved worksheet column order.")
    return tuple(order)


def _encode_cell(value):
    if pd.isna(value):
        return None
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and np.isinf(value):
        return {"$number": "Infinity" if value > 0 else "-Infinity"}
    return value


def _encoded_column(series):
    """``_encode_cell`` of every cell of ``series``, in order. Columns of numbers or truth values (NumPy or
    nullable) and of strings are converted whole, any other column cell by cell: the values are the same."""
    dtype, array = series.dtype, series.array
    if isinstance(dtype, np.dtype) and dtype.kind in "iufb":
        values = series.to_numpy()
    elif isinstance(array, (pd.arrays.IntegerArray, pd.arrays.FloatingArray, pd.arrays.BooleanArray)):
        # The placeholder under a missing cell is never written.
        values = array.to_numpy(dtype=dtype.numpy_dtype, na_value=np.nan if dtype.kind == "f" else 0)
    elif isinstance(dtype, pd.StringDtype):
        values = array.to_numpy(dtype=object)
    else:
        return [_encode_cell(value) for value in series]
    cells = values.tolist()
    missing = series.isna().to_numpy(dtype=bool)
    if values.dtype.kind == "f":
        missing = missing | np.isnan(values)
        for index in np.flatnonzero(np.isinf(values)):
            cells[index] = {"$number": "Infinity" if values[index] > 0 else "-Infinity"}
    for index in np.flatnonzero(missing):
        cells[index] = None
    return cells


def _encoded_rows(raw):
    """Transpose the encoded columns without access to the frame's private storage."""
    if raw.empty:
        return [[] for _ in range(len(raw))]
    columns = (_encoded_column(series) for _, series in raw.items())
    return list(map(list, zip(*columns)))


def _decode_number_marker(value):
    if value == {"$number": "Infinity"}:
        return float("inf")
    if value == {"$number": "-Infinity"}:
        return float("-inf")
    raise ValueError("Invalid numeric marker in project table.")


# What an object column may hold besides text to be saved as "mixed": numbers and truth values only.
_STORED_VALUES = frozenset({"integer", "floating", "mixed-integer-float", "boolean"})


def _project_column_kind(column, *, stored=False):
    """``numeric``, ``mixed`` or ``text``. With ``stored`` it is the kind a .alab project records: an object column
    of numbers or truth values is then ``mixed`` as well. Since 0.97 Trama reads ``mixed`` cells back as the JSON
    values they are, so 2**53 + 1 stays an exact integer and -0.0 keeps its sign; as ``text`` they came back as
    strings. Files written as ``text`` by earlier versions still open as text."""
    if pd.api.types.is_numeric_dtype(column):
        return "numeric"
    inferred = pd.api.types.infer_dtype(column.to_numpy(dtype=object), skipna=True)
    if inferred in {"mixed", "mixed-integer"} or (stored and column.dtype == object and inferred in _STORED_VALUES):
        return "mixed"
    return "text"


def _worksheet_roles(frame):
    if "worksheet_roles" in frame.attrs:
        return frame.attrs["worksheet_roles"]
    if "legacy_x" not in frame.attrs:
        return None
    columns = frame.attrs.get("legacy_columns", {})
    x = [name for name in columns.get(frame.attrs["legacy_x"], ()) if name in frame]
    groups = [[name for name in columns.get(uid, ()) if name in frame] for uid in frame.attrs.get("legacy_y", ())]
    return {"x": x, "y": [group for group in groups if group]}


def _validated_worksheet_roles(roles, columns):
    if (not isinstance(roles, dict) or set(roles) != {"x", "y"}
            or not isinstance(roles["x"], list) or not isinstance(roles["y"], list)
            or any(not isinstance(group, list) or not group for group in roles["y"])):
        raise ValueError("Invalid saved worksheet roles.")
    names = [*roles["x"], *(name for group in roles["y"] for name in group)]
    if (any(not isinstance(name, str) or name not in columns for name in names)
            or len(set(names)) != len(names)):
        raise ValueError("Invalid saved worksheet column references.")
    return roles


class ProjectTables(dict):
    """Keep Info sheets attached for callers using the original table-only API."""

    def __init__(self, info_sheets):
        super().__init__()
        self.info_sheets = tuple(info_sheets)
        self.sheet_metadata = {}


def validate_analysis_links(tables):
    """Validate the entire saved dependency graph before applying or writing it."""
    nodes, dependencies = [], {}
    linked = any(dataset.analysis_sources for dataset in tables.values())
    if linked:
        from .pairwise_graph import read_section
    total = 0
    for data in tables.values():
        total += len(data.analyses)
        for mapping in (data.analysis_ids, data.analysis_sources):
            if not isinstance(mapping, dict) or any(type(slot) is not int or
                    not 0 <= slot < len(data.analyses) for slot in mapping):
                raise ValueError("Invalid saved analysis identity or source slot.")
        if set(data.analysis_sources) - set(data.analysis_ids):
            raise ValueError("A linked analysis is missing its persistent identity.")
        for slot, identifier in data.analysis_ids.items():
            valid_analysis_id(identifier)
            nodes.append((identifier, data.analysis_sources.get(slot)))
            if linked:
                settings, _ = read_section(data.analyses[slot][1])
                if settings and settings['slot'] < len(data.analyses):
                    if settings['slot'] not in data.analysis_ids:
                        raise ValueError('A linked comparison source is missing its persistent identity.')
                    dependencies[identifier] = [data.analysis_ids[settings['slot']]]
    if total > MAX_ANALYSIS_NODES:
        raise ValueError("The project exceeds the analysis node budget.")
    return AnalysisGraph(nodes, dependencies=dependencies)


def _analysis_slots(value, count):
    if not isinstance(value, dict):
        raise ValueError("Invalid saved analysis metadata.")
    result = {}
    for slot, record in value.items():
        if (not isinstance(slot, str) or not slot.isdecimal() or str(int(slot)) != slot
                or not 0 <= int(slot) < count):
            raise ValueError("Invalid saved analysis metadata slot.")
        result[int(slot)] = record
    return result


LAYOUT_PLACEHOLDER_VERSION = 6
LAYOUT_ARRANGEMENT_VERSION = 7
LAYOUT_SCALE_VERSION = 8
LAYOUT_APPEARANCE_VERSION = 9
LAYOUT_CROP_VERSION = 10
LAYOUT_EMPTY_SIZE_VERSION = 11
LAYOUT_PICTURE_VERSION = 12
LAYOUT_GRAPH_LINK_VERSION = 13
LAYOUT_PANEL_BACKGROUND_VERSION = 14
XY_SERIES_ORDER_VERSION = 15
GROUPED_SERIES_STYLE_VERSION = 16
GROUPED_SERIES_PLACEMENT_VERSION = 17
GROUPED_INTERVAL_DIRECTION_VERSION = 18
GROUPED_SERIES_ORDER_VERSION = 19
GROUPED_BAR_SPACING_VERSION = 20
GROUPED_SERIES_INTERVAL_VERSION = 21
GROUPED_BAR_DIRECTION_VERSION = 22
GROUPED_INTERVAL_APPEARANCE_VERSION = 23
GROUPED_BAR_BASELINE_VERSION = 24
GROUPED_RIGHT_AXIS_VERSION = 25
GROUPED_RIGHT_LOG_AXIS_VERSION = 26
GROUPED_SINGLE_BAR_VERSION = 27
BAR_APPEARANCE_VERSION = 28
BUBBLE_ENCODING_VERSION = 29
XY_MULTI_SHEET_VERSION = 30
LAYOUT_COMMON_LEGEND_VERSION = 31
GROUPED_SERIES_SUMMARY_VERSION = 32
GROUPED_BAR_BLOCK_VERSION = 33
GROUPED_AXIS_STACK_VERSION = 34
REPEATED_METHOD_VERSION = 35
REPEATED_MATCHING_VERSION = 36
REPEATED_SUMMARY_VERSION = 37
BAR_PATTERN_VERSION = 38
INTERVAL_VISIBILITY_VERSION = 39
LEGEND_ENTRY_VISIBILITY_VERSION = 40
GROUPED_LEGEND_ORDER_VERSION = 41
KMEANS_NEW_OBSERVATIONS_VERSION = 42
DASHED_INTERVAL_VERSION = 43
GROUPED_ROW_TITLE_LABELS_VERSION = 44
GROUPED_SERIES_DIVIDER_VERSION = 45
BUBBLE_LEVEL_ORDER_VERSION = 46
OBSERVATION_LABEL_POSITION_VERSION = 47
PERMDISP_COMPARISONS_VERSION = 48
CLUSTER_BRANCH_STYLES_VERSION = 49
MEDIAN_AND_HC3_VERSION = 50
XY_SERIES_ORDER = "xy_series_order"


def has_multi_sheet_xy(tables):
    """True when any table stores a multi-sheet or per-series XY recipe using persistent sheet identities."""
    return any(
        method == "XY series" and isinstance(options, dict) and "Series sources" in options
        for table in tables.values()
        for method, options in table.analyses
    )


def _worksheet_constants(metadata, contexts, title):
    """Validate writes against the same frozen or live constants used on reopen."""
    state = metadata.get("sheets", {}).get(f"data:{title}", {})
    return state.get("info", contexts.get(title, contexts[None]))


def project_document(tables, *, layouts=(), info_sheets=None, sheet_metadata=None):
    """The JSON document of a .alab project, validated as ``save_project`` writes it. Pure: reads its arguments only,
    so a detached copy of a project can be serialised away from the GUI thread (Qt recovery copies)."""
    from dataclasses import asdict

    from . import kmeans_new_observations, pcoa, rm_sphericity
    from .category_graphs import (BAR_BLOCK_PLACEMENTS, BAR_DIRECTION, GROUPED_GRAPH, HORIZONTAL_BARS,
                                  INTERVAL_DIRECTION, LOWER_INTERVAL, SERIES_DIVIDERS, STACK_BY_AXIS,
                                  UPPER_INTERVAL, grouped_bar_baseline, grouped_bar_spacing, grouped_right_series, grouped_series_order,
                                  grouped_series_summaries, has_series_style_overrides, series_boundary_spacing,
                                  series_interval_directions, series_placements)
    from .presentation import GROUPED_PREFIX, INTERVAL_STYLE_FIELDS
    from .grouped_bar_style import BAR_APPEARANCE, BAR_STYLES, EXTENDED_PATTERNS
    from .bubble import BUBBLE, MULTIVARIATE_OPTIONS
    from .hierarchical_style import has_cluster_branch_styles
    from .observation_labels import has_label_offsets

    if len(tables) > 256:
        raise ValueError("A project supports up to 256 data tables.")
    if len(layouts) > 128:
        raise ValueError("A project supports up to 128 layouts.")
    if info_sheets is None:
        info_sheets = getattr(tables, "info_sheets", ())
    validate_analysis_links(tables)
    for dataset in tables.values():
        validate_labels(dataset.analysis_labels, len(dataset.analyses))
    linked = any(dataset.analysis_sources or len(dataset.analyses) > 256 for dataset in tables.values())
    layout_records = []
    for layout in layouts:
        record = asdict(layout)
        if record.get("panel_size") == "original":
            del record["panel_size"]
        if record.get("axis_alignment") == "none":
            del record["axis_alignment"]
        if not record.get("tables"):
            record.pop("tables", None)
        if not record["graph_links"]:
            del record["graph_links"]
        if record.get("legend") is None:
            record.pop("legend", None)
        if arrangement := layout.arrangement.record():
            record["arrangement"] = arrangement
        else:
            del record["arrangement"]
        layout_records.append(record)
    version = 3 if linked else 2
    if any(None in record["panels"] for record in layout_records):
        version = LAYOUT_PLACEHOLDER_VERSION
    if any("arrangement" in record for record in layout_records):
        version = LAYOUT_ARRANGEMENT_VERSION
    if any({"scales", "layers"}.intersection(record.get("arrangement", ())) for record in layout_records):
        version = LAYOUT_SCALE_VERSION
    if any({"rotations", "borders"}.intersection(record.get("arrangement", ())) for record in layout_records):
        version = LAYOUT_APPEARANCE_VERSION
    if any("crops" in record.get("arrangement", ()) for record in layout_records):
        version = LAYOUT_CROP_VERSION
    if any("empty_sizes" in record.get("arrangement", ()) for record in layout_records):
        version = LAYOUT_EMPTY_SIZE_VERSION
    if any("pictures" in arrangement or any(len(entry) == 5 for entry in arrangement.get("empty_sizes", ()))
           or any(angle not in (-90, 90) for _, angle in arrangement.get("rotations", ()))
           for arrangement in (record.get("arrangement", {}) for record in layout_records)):
        version = LAYOUT_PICTURE_VERSION
    if any("graph_links" in record for record in layout_records):
        version = LAYOUT_GRAPH_LINK_VERSION
    if any("clear_backgrounds" in record.get("arrangement", ()) for record in layout_records):
        version = LAYOUT_PANEL_BACKGROUND_VERSION
    if any(style and XY_SERIES_ORDER in style for table in tables.values() for style in table.graph_styles.values()):
        version = XY_SERIES_ORDER_VERSION
    if (any(method == GROUPED_GRAPH and has_series_style_overrides(options)
            for table in tables.values() for method, options in table.analyses)
            or any(key.startswith(GROUPED_PREFIX) for table in tables.values()
                   for style in table.graph_styles.values() for key in (style or {}).get("series", {}))):
        version = GROUPED_SERIES_STYLE_VERSION
    if any(method == GROUPED_GRAPH and series_placements(options)
           for table in tables.values() for method, options in table.analyses):
        version = GROUPED_SERIES_PLACEMENT_VERSION
    if any(method == GROUPED_GRAPH and options.get(INTERVAL_DIRECTION) == UPPER_INTERVAL
           for table in tables.values() for method, options in table.analyses):
        version = GROUPED_INTERVAL_DIRECTION_VERSION
    if any(method == GROUPED_GRAPH and grouped_series_order(options)
           for table in tables.values() for method, options in table.analyses):
        version = GROUPED_SERIES_ORDER_VERSION
    if any(method == GROUPED_GRAPH and grouped_bar_spacing(options)
           for table in tables.values() for method, options in table.analyses):
        version = GROUPED_BAR_SPACING_VERSION
    if any(method == GROUPED_GRAPH and (options.get(INTERVAL_DIRECTION) == LOWER_INTERVAL or series_interval_directions(options))
           for table in tables.values() for method, options in table.analyses):
        version = GROUPED_SERIES_INTERVAL_VERSION
    if any(method == GROUPED_GRAPH and options.get(BAR_DIRECTION) == HORIZONTAL_BARS
           for table in tables.values() for method, options in table.analyses):
        version = GROUPED_BAR_DIRECTION_VERSION
    if any(INTERVAL_STYLE_FIELDS.intersection(options)
           for table in tables.values() for style in table.graph_styles.values()
           for key, options in (style or {}).get("series", {}).items()
           if key.startswith(GROUPED_PREFIX) and isinstance(options, dict)):
        version = GROUPED_INTERVAL_APPEARANCE_VERSION
    if any(method == GROUPED_GRAPH and grouped_bar_baseline(options)
           for table in tables.values() for method, options in table.analyses):
        version = GROUPED_BAR_BASELINE_VERSION
    if any(method == GROUPED_GRAPH and grouped_right_series(options)
           for table in tables.values() for method, options in table.analyses):
        version = GROUPED_RIGHT_AXIS_VERSION
    if any(method == GROUPED_GRAPH and options.get("Right scale") == "Log" and grouped_right_series(options)
           for table in tables.values() for method, options in table.analyses):
        version = GROUPED_RIGHT_LOG_AXIS_VERSION
    if any((style or {}).get(BAR_STYLES) for table in tables.values() for style in table.graph_styles.values()):
        version = GROUPED_SINGLE_BAR_VERSION
    if any(
        any(BAR_APPEARANCE in options for options in (style or {}).get("series", {}).values())
        or any("pattern_color" in bar["style"] or bar["style"].get("pattern") in {"horizontal", "vertical", "grid"}
               for bar in (style or {}).get(BAR_STYLES, ()))
        for table in tables.values() for style in table.graph_styles.values()
    ):
        version = BAR_APPEARANCE_VERSION
    if (any(method == BUBBLE and not MULTIVARIATE_OPTIONS.isdisjoint(options)
            for table in tables.values() for method, options in table.analyses)
            or any("bubble" in (style or {}) for table in tables.values() for style in table.graph_styles.values())):
        version = BUBBLE_ENCODING_VERSION
    if has_multi_sheet_xy(tables):
        version = XY_MULTI_SHEET_VERSION
    if any("legend" in record for record in layout_records):
        version = LAYOUT_COMMON_LEGEND_VERSION
    if any(method == GROUPED_GRAPH and grouped_series_summaries(options)
           for table in tables.values() for method, options in table.analyses):
        version = GROUPED_SERIES_SUMMARY_VERSION
    if any(method == GROUPED_GRAPH and not BAR_BLOCK_PLACEMENTS.isdisjoint(series_placements(options).values())
           for table in tables.values() for method, options in table.analyses):
        version = GROUPED_BAR_BLOCK_VERSION
    if any(method == GROUPED_GRAPH and STACK_BY_AXIS in series_placements(options).values()
           for table in tables.values() for method, options in table.analyses):
        version = GROUPED_AXIS_STACK_VERSION
    if any(method == rm_sphericity.METHOD
           and options.get(rm_sphericity.ROUTE_FIELD, rm_sphericity.ANOVA) != rm_sphericity.ANOVA
           for table in tables.values() for method, options in table.analyses):
        version = REPEATED_METHOD_VERSION
    if any(method == rm_sphericity.METHOD and options.get(rm_sphericity.MATCHING)
           for table in tables.values() for method, options in table.analyses):
        version = REPEATED_MATCHING_VERSION
    if any(method == rm_sphericity.METHOD and options.get(rm_sphericity.SUMMARY)
           for table in tables.values() for method, options in table.analyses):
        version = REPEATED_SUMMARY_VERSION
    for table in tables.values():
        for style in table.graph_styles.values():
            style = style or {}
            series_patterns = (options.get(BAR_APPEARANCE, {}).get("pattern")
                               for options in style.get("series", {}).values())
            bar_patterns = (bar["style"].get("pattern") for bar in style.get(BAR_STYLES, ()))
            if any(name in EXTENDED_PATTERNS for name in series_patterns) or any(
                    name in EXTENDED_PATTERNS for name in bar_patterns):
                version = BAR_PATTERN_VERSION
    for table in tables.values():
        for style in table.graph_styles.values():
            if "grouped_order" in (style or {}).get("legend_options", {}):
                version = max(version, GROUPED_LEGEND_ORDER_VERSION)
            for options in (style or {}).get("series", {}).values():
                if "interval_dashed" in options:
                    version = max(version, DASHED_INTERVAL_VERSION)
                elif "legend_entry_visible" in options:
                    version = max(version, LEGEND_ENTRY_VISIBILITY_VERSION)
                elif "interval_visible" in options:
                    version = max(version, INTERVAL_VISIBILITY_VERSION)
    if any(method == kmeans_new_observations.METHOD and kmeans_new_observations.requested(options)
           for table in tables.values() for method, options in table.analyses):
        version = max(version, KMEANS_NEW_OBSERVATIONS_VERSION)
    if any(isinstance(record, dict) and str(record.get("series", "")).startswith("grouped:")
           for table in tables.values() for style in table.graph_styles.values()
           for record in (style or {}).get("observation_labels", ())):
        version = max(version, GROUPED_ROW_TITLE_LABELS_VERSION)
    if (any(method == GROUPED_GRAPH and series_boundary_spacing(options)
            for table in tables.values() for method, options in table.analyses)
            or any((style or {}).get(SERIES_DIVIDERS)
                   for table in tables.values() for style in table.graph_styles.values())):
        version = max(version, GROUPED_SERIES_DIVIDER_VERSION)
    if any((style or {}).get("bubble", {}).get("level_orders")
           for table in tables.values() for style in table.graph_styles.values()):
        version = max(version, BUBBLE_LEVEL_ORDER_VERSION)
    if any(has_label_offsets(style) for table in tables.values() for style in table.graph_styles.values()):
        version = max(version, OBSERVATION_LABEL_POSITION_VERSION)
    if any(method == pcoa.METHOD and (options.get(pcoa.SCHEME) == pcoa.CONDITIONAL
                                     or options.get(pcoa.PAIRS) in (pcoa.PAIRS_ALL, pcoa.PAIRS_REFERENCE))
           for table in tables.values() for method, options in table.analyses):
        version = max(version, PERMDISP_COMPARISONS_VERSION)
    # Earlier readers silently substitute the centroid or omit all robust results.
    if any((method == pcoa.METHOD and options.get(pcoa.CENTER) == pcoa.MEDIAN)
           or (method == "Multifactor ANOVA" and options.get("Robust inference") == "HC3")
           for table in tables.values() for method, options in table.analyses):
        version = max(version, MEDIAN_AND_HC3_VERSION)
    if any(has_cluster_branch_styles(style) for table in tables.values() for style in table.graph_styles.values()):
        version = max(version, CLUSTER_BRANCH_STYLES_VERSION)
    data = {"version": version, "tables": [], "layouts": layout_records}
    if sheet_metadata is None:
        sheet_metadata = getattr(tables, "sheet_metadata", None)
    if sheet_metadata:
        store_sheet_metadata(data, sheet_metadata)
    if info_sheets:
        validate_info_sheets(info_sheets, tables)
        records, appearances, widths, selections, typography, note_colors = [], {}, {}, {}, {}, {}
        date_rows, note_links, note_alignments, note_scripts, extra_note_colors = [], {}, {}, {}, {}
        paper_accents = {}
        default_widths = InfoWidths()
        default_layout = NoteLayout()
        note_layouts = {}
        note_paragraphs = {}
        for sheet in info_sheets:
            record = {
                "title": sheet.title,
                "fields": sheet.fields,
                "notes": sheet.notes,
                "table": sheet.table,
                "uid": sheet.uid,
            }
            if sheet.note_styles:
                record["note_styles"] = sheet.note_styles
            if sheet.floating:
                record["floating"] = True
            if not sheet.use_constants:
                record["use_constants"] = False
            if sheet.worksheet is not None:
                record["worksheet"] = sheet.worksheet
            if sheet.has_date_row:
                date_rows.append(sheet.uid)
            if sheet.selection is not None:
                selection = sheet.selection
                selections[sheet.uid] = {
                    "top": selection.top,
                    "left": selection.left,
                    "bottom": selection.bottom,
                    "right": selection.right,
                }
            if sheet.widths != default_widths:
                saved_widths = sheet.widths
                widths[sheet.uid] = {
                    "panel": saved_widths.panel,
                    "name": saved_widths.name,
                    "value": saved_widths.value,
                }
            if sheet.note_appearance is not None:
                app = sheet.note_appearance
                color = app.color
                if color is not None and color not in BASE_NOTE_COLORS:
                    # Older readers also validate the green override. Keep later colors
                    # separate so they can open a neutral note with its geometry intact.
                    palette = paper_accents if color in NOTE_PAPER_ACCENTS else extra_note_colors
                    palette[sheet.uid] = color
                    color = None
                appearances[sheet.uid] = {
                    "position": app.position,
                    "collapsed_position": app.collapsed_position,
                    "size": app.size,
                    "color": color,
                    "collapsed": app.collapsed,
                }
            if sheet.note_typography:
                typography[sheet.uid] = sheet.note_typography
            if sheet.note_colors:
                note_colors[sheet.uid] = sheet.note_colors
            if sheet.note_links:
                note_links[sheet.uid] = sheet.note_links
            if sheet.note_alignments:
                note_alignments[sheet.uid] = sheet.note_alignments
            if sheet.note_scripts:
                note_scripts[sheet.uid] = sheet.note_scripts
            if sheet.note_layout != default_layout:
                note_layouts[sheet.uid] = asdict(sheet.note_layout)
            if sheet.note_paragraphs:
                note_paragraphs[sheet.uid] = [(start, stop, asdict(layout))
                                              for start, stop, layout in sheet.note_paragraphs]
            records.append(record)
        data["info_sheets"] = records
        if date_rows:
            data["info_date_rows"] = date_rows
        if selections:
            data["info_selections"] = selections
        if widths:
            data["info_widths"] = widths
        if typography:
            data["info_note_typography"] = typography
        if note_colors:
            data["info_note_colors"] = note_colors
        if note_links:
            data["info_note_links"] = note_links
        if note_alignments:
            data["info_note_alignments"] = note_alignments
        if note_scripts:
            data["info_note_scripts"] = note_scripts
        if note_layouts:
            data["info_note_layouts"] = note_layouts
        if note_paragraphs:
            data["info_note_paragraphs"] = note_paragraphs
        if extra_note_colors:
            data["note_color_overrides"] = extra_note_colors
        if paper_accents:
            data["note_paper_accents"] = paper_accents
        if appearances:
            data["note_appearances"] = appearances
    contexts = info_contexts(info_sheets)
    for title, dataset in tables.items():
        if uses_import_metadata(dataset.table_format, dataset.analyses):
            data["version"] = max(data["version"], LEGACY_METADATA_VERSION)
        raw = dataset.raw
        if not 1 <= len(raw.columns) <= MAX_CELLS or raw.size > MAX_CELLS:
            raise ValueError("A project table exceeds the size limit.")
        refs = {name for expression in dataset.formulas.values() for name in info_references(expression)}
        if refs:
            constants = _worksheet_constants(data.get("sheet_metadata", {}), contexts, title)
            if missing := sorted(name for name in refs if constants.get(name) is None):
                raise ValueError(tr("error.info_missing", sheet=title, fields=", ".join(missing)))
            # Editing an Info field can turn an operand into text. Reopening evaluates the
            # formulas, so check the same calculation before replacing a readable project.
            candidate = copy(dataset)
            candidate.info = constants
            try:
                candidate.frame()
            except (ValueError, TypeError, ArithmeticError) as error:
                raise ValueError(tr("error.info_formula", sheet=title, fields=", ".join(sorted(refs)))) from error
        order = formula_calculation_order(tuple(dataset.formulas.items())) if dataset.formulas else ()
        kinds = [
            "numeric" if pd.api.types.is_numeric_dtype(dtype) else _project_column_kind(raw.iloc[:, index], stored=True)
            for index, dtype in enumerate(raw.dtypes)
        ]
        record = {
            "title": title,
            "columns": list(raw.columns),
            "kinds": kinds,
            "rows": _encoded_rows(raw),
            "formulas": [(name, dataset.formulas[name]) for name in order],
            "analyses": dataset.analyses,
            "excluded": sorted(dataset.excluded),
            "table_format": dataset.table_format,
            "graph_styles": dataset.graph_styles,
        }
        if titles := dataset.worksheet_titles.record(raw):
            record["worksheet_titles"] = titles
        if dataset.cell_backgrounds:
            record["cell_backgrounds"] = background_records(dataset.cell_backgrounds)
        if dataset.conditional_formats:
            record[CONDITIONAL_FORMATTING] = conditional_rule_records(
                dataset.conditional_formats, raw, dataset.formulas
            )
        if dataset.row_heights:
            record["row_heights"] = row_height_records(dataset.row_heights)
        if dataset.result_backgrounds:
            record["result_backgrounds"] = {
                slot: {name: background_records(colors) for name, colors in sorted(sheets.items())}
                for slot, sheets in sorted(dataset.result_backgrounds.items())
            }
        if dataset.number_formats or dataset.result_number_formats:
            store_number_formats(record, dataset)
        if dataset.text_styles:
            record["text_styles"] = dataset.text_styles.records(dataset.columns)
        if dataset.result_text_styles:
            record["result_text_styles"] = {
                slot: {name: styles.records() for name, styles in sorted(sheets.items())}
                for slot, sheets in sorted(dataset.result_text_styles.items())
            }
        if dataset.result_conditional_formats:
            record[RESULT_CONDITIONAL_FORMATTING] = {
                slot: result_conditional_rule_records(rules)
                for slot, rules in sorted(dataset.result_conditional_formats.items())
                if rules
            }
        if order != tuple(dataset.formulas):
            record["formula_order"] = list(dataset.formulas)
        if dataset.column_order is not None:
            record["column_order"] = list(dataset.column_order)
        if dataset.analysis_ids:
            record["analysis_ids"] = dataset.analysis_ids
        if dataset.analysis_sources:
            record["analysis_sources"] = {slot: asdict(source) for slot, source in dataset.analysis_sources.items()}
        if dataset.analysis_labels:
            record["analysis_labels"] = dict(sorted(dataset.analysis_labels.items()))
        if orders := raw.attrs.get(WORKSHEET_ORDERS):
            record[WORKSHEET_ORDERS] = validated_orders(orders, raw.columns)
            data["version"] = max(data["version"], CATEGORY_ORDER_VERSION)
        if types := raw.attrs.get(VARIABLE_TYPES):
            record[VARIABLE_TYPES] = validated_types(types, raw.columns)
        if ROW_SPANS in raw.attrs:
            record[ROW_SPANS] = saved_spans(raw.attrs[ROW_SPANS], len(raw))
        if ids := kept_ids(raw.attrs.get(COLUMN_IDS) or {}, raw.columns):
            record[COLUMN_IDS] = ids
        if version >= XY_MULTI_SHEET_VERSION:
            if not isinstance(dataset.uid, str) or not dataset.uid or len(dataset.uid) > 64:
                raise ValueError("Invalid worksheet identity.")
            record["uid"] = dataset.uid
        roles = _worksheet_roles(raw)
        if roles is not None:
            record["worksheet_roles"] = _validated_worksheet_roles(roles, raw.columns)
        if "xy_axis" in raw.attrs:
            from .xy_axis import validated_axis
            record["xy_axis"] = validated_axis(raw, dataset.table_format, raw.attrs["xy_axis"])
        if dataset.source_link is not None:
            from .source_link import link_record, record_key
            record[record_key(dataset.source_link)] = link_record(dataset.source_link)
        data["tables"].append(record)
    return data


def project_bytes(tables, *, layouts=(), info_sheets=None, sheet_metadata=None):
    """The bytes ``save_project`` writes for these tables, without touching the disk."""
    data = json.dumps(project_document(tables, layouts=layouts, info_sheets=info_sheets,
                                          sheet_metadata=sheet_metadata), ensure_ascii=False,
                      allow_nan=False, separators=(",", ":")).encode("utf-8")
    if len(data) > MAX_ENTRY:
        raise ValueError("The project exceeds the 32 MiB limit.")
    return data


def _document_pieces(document, batch=512):
    """The bytes of ``project_bytes`` for ``document``, in UTF-8 pieces that join to exactly those bytes. Each
    piece comes from ``json.dumps`` (the C encoder; ``json.dump`` to a stream runs the Python one, several times
    slower), and the rows of a table are encoded ``batch`` rows at a time, so a save never holds the whole text
    of a large table beside the table. ``document`` is consumed: its rows are taken out."""
    marker = uuid4().hex
    tables = []
    for index, record in enumerate(document["tables"]):
        tables.append(record["rows"])
        record["rows"] = f"\x00{marker}:{index}\x00"
    options = {"ensure_ascii": False, "allow_nan": False, "separators": (",", ":")}
    rest = json.dumps(document, **options)
    pos = 0
    for index, rows in enumerate(tables):
        needle = json.dumps(f"\x00{marker}:{index}\x00", **options)
        found = rest.find(needle, pos)
        yield (rest[pos:found] + "[").encode("utf-8")
        pos = found + len(needle)
        for start in range(0, len(rows), batch):
            yield (("," if start else "") + json.dumps(rows[start:start + batch], **options)[1:-1]).encode("utf-8")
        yield b"]"
    yield rest[pos:].encode("utf-8")


def save_project(path, tables, *, layouts=(), info_sheets=None, sheet_metadata=None, before_replace=None,
                 record_source=False):
    """Write a project atomically, optionally returning the signature of the file committed."""
    import os
    import stat
    from tempfile import NamedTemporaryFile

    path = Path(path)
    data = project_document(tables, layouts=layouts, info_sheets=info_sheets,
                                          sheet_metadata=sheet_metadata)
    tmp = None
    try:
        hasher = sha256() if record_source else None
        with NamedTemporaryFile(mode="wb", dir=path.parent, delete=False) as handle:
            tmp = Path(handle.name)
            size = 0
            for piece in _document_pieces(data):
                size += len(piece)
                if size > MAX_ENTRY:
                    raise ValueError("The project exceeds the 32 MiB limit.")
                if hasher is not None:
                    hasher.update(piece)
                handle.write(piece)
            handle.flush()
            # Atomic replacement otherwise gives a shared project the private
            # mode of NamedTemporaryFile. Never copy set-id bits or follow links.
            if os.name == "posix":
                try:
                    current = path.lstat()
                except FileNotFoundError:
                    pass  # New projects stay private.
                else:
                    if stat.S_ISREG(current.st_mode):
                        os.fchmod(handle.fileno(), current.st_mode & 0o777)
            os.fsync(handle.fileno())
        status = tmp.stat()
        stamp = [status.st_size, status.st_mtime_ns, hasher.hexdigest()] if hasher is not None else None
        if before_replace is not None:
            before_replace()
        os.replace(tmp, path)
        return stamp
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def read_workspace_bytes(path):
    path = Path(path)
    if path.stat().st_size > MAX_ENTRY:
        raise ValueError("Project file exceeds 32 MiB.")
    with path.open("rb") as stream:
        payload = stream.read(MAX_ENTRY + 1)
    if len(payload) > MAX_ENTRY:
        raise ValueError("Project file exceeds 32 MiB.")
    return payload


def _workspace_column(values, kind):
    """Preserve the JSON scalar types of a saved column, including signed zero."""
    types = {type(value) for value in values}
    if list in types:
        raise ValueError("Invalid saved table row.")
    if dict in types:
        values = tuple(_decode_number_marker(v) if isinstance(v, dict) else v for v in values)
        types = {type(value) for value in values}
    if kind == "numeric":
        if types <= {float, type(None)}:
            numbers = np.array(values, dtype=np.float64)
            return pd.arrays.FloatingArray(numbers, np.isnan(numbers))
        if types <= {int, float, type(None)}:
            if float not in types:
                try:
                    numbers = np.array([0 if v is None else v for v in values], dtype=np.int64)
                except OverflowError:
                    # An unsigned column can still use the legacy UInt64 inference.
                    # Mixing a negative with an unsigned-only value, however, makes
                    # that inference fall back to floats and discard integer bits.
                    if any(v is not None and not 0 <= v < 2**64 for v in values):
                        return pd.Series(values, dtype=object)
                else:
                    missing = np.fromiter((v is None for v in values), dtype=bool, count=len(values))
                    return pd.arrays.IntegerArray(numbers, missing)
            elif any(type(v) is int and abs(v) > 2**53 for v in values):
                # Even a nullable float column can round a JSON integer silently.
                # Keep the original cells, as for mixed numeric data on disk.
                return pd.Series(values, dtype=object)
    elif kind in {"text", "categorical", "label", "date", "datetime"} and types <= {str, type(None)}:
        return pd.array([None if v == "" else v for v in values], dtype="string")
    elif kind == "mixed":
        # Explicit dtype prevents string inference from replacing None with NaN.
        return pd.Series(values, dtype=object)
    # Legacy numbers in text form, booleans and non-standard column kinds keep
    # their original inference without changing other columns in the worksheet.
    return _table(["value"], [[v] for v in values], [kind])["value"]


def _workspace_table(headers, rows, kinds):
    """Build a DataFrame from decoded .alab JSON rows without altering text imports."""
    if not isinstance(rows, list) or not all(isinstance(row, list) for row in rows):
        raise ValueError("Invalid saved table row.")
    width = len(headers)
    if not 1 <= width <= MAX_CELLS or width * len(rows) > MAX_CELLS:
        raise ValueError("Table has an unsupported size.")
    if rows and isinstance(kinds, list) and len(kinds) == width and all(len(row) == width for row in rows):
        columns = {name: _workspace_column(values, kind)
                   for name, kind, values in zip(_headers(headers), kinds, zip(*rows))}
        return pd.DataFrame(columns, copy=False)
    for row in rows:
        for column, value in enumerate(row):
            if isinstance(value, dict):
                row[column] = _decode_number_marker(value)
    return _table(headers, rows, kinds, max_columns=MAX_CELLS)


def load_workspace(path, *, include_info=False, payload=None):
    if payload is None:
        payload = read_workspace_bytes(path)
    try:
        obj = json.loads(payload.decode("utf-8-sig"))
    except (ValueError, RecursionError) as error:
        raise ValueError(tr("project.unreadable_syntax")) from error
    try:
        return _decode_workspace(obj, include_info=include_info)
    except (KeyError, TypeError, IndexError, AttributeError, ArithmeticError, RecursionError) as error:
        raise ValueError(tr("project.invalid_structure")) from error


def _decode_workspace(obj, *, include_info):
    from .layout_geometry import AUTO_PAPER, WHITE
    from .hierarchical_style import has_cluster_branch_styles
    from .observation_labels import has_label_offsets
    from .presentation import Layout, validated_style

    if not isinstance(obj, dict) or type(obj.get("version")) is not int or not isinstance(obj.get("tables"), list):
        raise ValueError(tr("project.invalid_structure"))
    version = obj["version"]
    versions = (1, 2, 3, LEGACY_METADATA_VERSION, CATEGORY_ORDER_VERSION,
                LAYOUT_PLACEHOLDER_VERSION, LAYOUT_ARRANGEMENT_VERSION, LAYOUT_SCALE_VERSION,
                LAYOUT_APPEARANCE_VERSION, LAYOUT_CROP_VERSION, LAYOUT_EMPTY_SIZE_VERSION, LAYOUT_PICTURE_VERSION,
                LAYOUT_GRAPH_LINK_VERSION, LAYOUT_PANEL_BACKGROUND_VERSION, XY_SERIES_ORDER_VERSION,
                GROUPED_SERIES_STYLE_VERSION, GROUPED_SERIES_PLACEMENT_VERSION, GROUPED_INTERVAL_DIRECTION_VERSION,
                GROUPED_SERIES_ORDER_VERSION, GROUPED_BAR_SPACING_VERSION, GROUPED_SERIES_INTERVAL_VERSION,
                GROUPED_BAR_DIRECTION_VERSION, GROUPED_INTERVAL_APPEARANCE_VERSION, GROUPED_BAR_BASELINE_VERSION,
                GROUPED_RIGHT_AXIS_VERSION, GROUPED_RIGHT_LOG_AXIS_VERSION, GROUPED_SINGLE_BAR_VERSION,
                BAR_APPEARANCE_VERSION, BUBBLE_ENCODING_VERSION, XY_MULTI_SHEET_VERSION, LAYOUT_COMMON_LEGEND_VERSION,
                GROUPED_SERIES_SUMMARY_VERSION, GROUPED_BAR_BLOCK_VERSION, GROUPED_AXIS_STACK_VERSION, REPEATED_METHOD_VERSION,
                REPEATED_MATCHING_VERSION, REPEATED_SUMMARY_VERSION, BAR_PATTERN_VERSION, INTERVAL_VISIBILITY_VERSION,
                LEGEND_ENTRY_VISIBILITY_VERSION, GROUPED_LEGEND_ORDER_VERSION, KMEANS_NEW_OBSERVATIONS_VERSION,
                DASHED_INTERVAL_VERSION, GROUPED_ROW_TITLE_LABELS_VERSION, GROUPED_SERIES_DIVIDER_VERSION,
                BUBBLE_LEVEL_ORDER_VERSION, OBSERVATION_LABEL_POSITION_VERSION, PERMDISP_COMPARISONS_VERSION,
                CLUSTER_BRANCH_STYLES_VERSION, MEDIAN_AND_HC3_VERSION)
    if version not in versions:
        raise ValueError(tr("project.unsupported_version"))
    if len(obj["tables"]) > 256:
        raise ValueError(tr("project.invalid_structure"))
    stored_info = obj.get("info_sheets", [])
    if (not isinstance(stored_info, list) or len(stored_info) > MAX_INFO_SHEETS
            or any(not isinstance(record, dict) or not isinstance(record.get("uid"), str)
                   for record in stored_info)):
        raise ValueError("Invalid Info sheet list.")
    info_ids = {record["uid"] for record in stored_info}
    date_rows = obj.get("info_date_rows", [])
    if not isinstance(date_rows, list) or any(not isinstance(uid, str) or uid not in info_ids for uid in date_rows):
        raise ValueError("Invalid Info date row list.")
    date_rows = set(date_rows)
    selections = obj.get("info_selections", {})
    if not isinstance(selections, dict) or set(selections) - info_ids:
        raise ValueError("Invalid Info sheet selections.")
    widths = obj.get("info_widths", {})
    if not isinstance(widths, dict) or set(widths) - info_ids:
        raise ValueError("Invalid Info sheet widths.")
    appearances = obj.get("note_appearances", {})
    if not isinstance(appearances, dict) or set(appearances) - info_ids:
        raise ValueError("Invalid floating note appearance list.")
    extra_note_colors = obj.get("note_color_overrides", {})
    if not isinstance(extra_note_colors, dict) or set(extra_note_colors) - appearances.keys():
        raise ValueError("Invalid floating note color list.")
    paper_accents = obj.get("note_paper_accents", {})
    if (not isinstance(paper_accents, dict) or paper_accents.keys() - appearances.keys()
            or paper_accents.keys() & extra_note_colors.keys()
            or any(not isinstance(ink, str) or ink not in NOTE_PAPER_ACCENTS for ink in paper_accents.values())):
        raise ValueError("Invalid floating note paper colors.")
    typography = obj.get("info_note_typography", {})
    if not isinstance(typography, dict) or set(typography) - info_ids:
        raise ValueError("Invalid Info note typography.")
    note_colors = obj.get("info_note_colors", {})
    if not isinstance(note_colors, dict) or set(note_colors) - info_ids:
        raise ValueError("Invalid Info note colors.")
    note_links = obj.get("info_note_links", {})
    if not isinstance(note_links, dict) or set(note_links) - info_ids:
        raise ValueError("Invalid Info note links.")
    note_alignments = obj.get("info_note_alignments", {})
    if not isinstance(note_alignments, dict) or set(note_alignments) - info_ids:
        raise ValueError("Invalid Info note alignments.")
    note_scripts = obj.get("info_note_scripts", {})
    if not isinstance(note_scripts, dict) or set(note_scripts) - info_ids:
        raise ValueError("Invalid Info note scripts.")
    note_layouts = obj.get("info_note_layouts", {})
    if not isinstance(note_layouts, dict) or set(note_layouts) - info_ids:
        raise ValueError("Invalid Info note layouts.")
    note_paragraphs = obj.get("info_note_paragraphs", {})
    if not isinstance(note_paragraphs, dict) or set(note_paragraphs) - info_ids:
        raise ValueError("Invalid Info paragraph measurements.")
    try:
        sheets = []
        default_widths = InfoWidths()
        for record in stored_info:
            uid = record["uid"]
            appearance = NoteAppearance(**appearances[uid]) if uid in appearances else None
            if uid in extra_note_colors:
                appearance = replace(appearance, color=extra_note_colors[uid])
            if uid in paper_accents:
                if appearance.color is not None:
                    raise ValueError("Conflicting floating note paper colors.")
                appearance = replace(appearance, color=paper_accents[uid])
            selection = InfoSelection(**selections[uid]) if uid in selections else None
            sheet_widths = InfoWidths(**widths[uid]) if uid in widths else default_widths
            paragraphs = note_paragraphs.get(uid, [])
            if (not isinstance(paragraphs, list) or len(paragraphs) > MAX_NOTE_STYLES
                    or any(not isinstance(run, list) or len(run) != 3 for run in paragraphs)):
                raise ValueError("Invalid Info paragraph list.")
            sheets.append(InfoSheet(**record, note_appearance=appearance, selection=selection, has_date_row=uid in date_rows,
                                    widths=sheet_widths, note_typography=typography.get(uid, ()),
                                    note_colors=note_colors.get(uid, ()), note_links=note_links.get(uid, ()),
                                    note_alignments=note_alignments.get(uid, ()), note_scripts=note_scripts.get(uid, ()),
                                    note_layout=NoteLayout(**note_layouts.get(uid, {})),
                                    note_paragraphs=tuple((a, b, NoteLayout(**v)) for a, b, v in paragraphs)))
    except TypeError as error:
        raise ValueError("Invalid saved Info sheet.") from error
    contexts = info_contexts(sheets)
    result = ProjectTables(sheets)
    result.sheet_metadata = read_sheet_metadata(obj)
    seen_table_uids = set()
    for table in obj["tables"]:
        rows = table["rows"]
        title = table["title"]
        if "uid" in table:
            if version < XY_MULTI_SHEET_VERSION:
                raise ValueError("Worksheet identities require project format version 30 or later.")
            uid = table["uid"]
            if not isinstance(uid, str) or not uid or len(uid) > 64 or uid in seen_table_uids:
                raise ValueError("Invalid or duplicate worksheet identity.")
            seen_table_uids.add(uid)
        else:
            uid = None
        info = _worksheet_constants(result.sheet_metadata, contexts, title)
        data = Dataset(_workspace_table(table["columns"], rows, table["kinds"]), info=info, uid=uid)
        for row, col in table.get("excluded", []):
            if type(row) is not int or type(col) is not int or not (0 <= row < len(data.raw) and 0 <= col < len(data.raw.columns)):
                raise ValueError("Invalid excluded cell position.")
            data.excluded.add((row, col))
        table_format = table.get("table_format", "multivariable")
        if not isinstance(table_format, str):
            raise ValueError("Invalid saved table format.")
        data.table_format = saved_table_format(table_format)
        if ROW_SPANS in table:
            data.raw.attrs[ROW_SPANS] = saved_spans(table[ROW_SPANS], len(data.raw))
        if COLUMN_IDS in table:
            data.raw.attrs[COLUMN_IDS] = saved_ids(table[COLUMN_IDS], data.raw.columns)
        if VARIABLE_TYPES in table:
            data.raw.attrs[VARIABLE_TYPES] = validated_types(table[VARIABLE_TYPES], data.raw.columns)
        if "worksheet_titles" in table:
            data.worksheet_titles = WorksheetTitles.from_record(table["worksheet_titles"], data.raw)
        if "worksheet_roles" in table:
            data.raw.attrs["worksheet_roles"] = _validated_worksheet_roles(table["worksheet_roles"], data.raw.columns)
        if "xy_axis" in table:
            from .xy_axis import validated_axis
            data.raw.attrs["xy_axis"] = validated_axis(data.raw, data.table_format, table["xy_axis"])
        if WORKSHEET_ORDERS in table:
            if version < CATEGORY_ORDER_VERSION:
                raise ValueError("Worksheet category orders require project format version 5 or later.")
            data.raw.attrs[WORKSHEET_ORDERS] = validated_orders(table[WORKSHEET_ORDERS], data.raw.columns)
        for name, expression in table["formulas"]:
            data.set_formula(name, expression)
        if "formula_order" in table:
            order = table["formula_order"]
            if (not isinstance(order, list) or len(order) != len(data.formulas)
                    or not all(isinstance(name, str) for name in order) or set(order) != data.formulas.keys()):
                raise ValueError("Invalid saved formula column order.")
            data.formulas = {name: data.formulas[name] for name in order}
        if "column_order" in table:
            data.column_order = _validated_column_order(table["column_order"], data.raw.columns, data.formulas)
        if "cell_backgrounds" in table:
            data.cell_backgrounds = read_backgrounds(table["cell_backgrounds"], len(data.raw), set(data.columns))
        if CONDITIONAL_FORMATTING in table:
            data.conditional_formats = read_conditional_rules(table[CONDITIONAL_FORMATTING])
        if "row_heights" in table:
            data.row_heights = read_row_heights(table["row_heights"], len(data.raw))
        if "number_formats" in table:
            data.number_formats = read_column_formats(table["number_formats"], set(data.columns))
        if "adaptive_number_formats" in table:
            add_adaptive_formats(data.number_formats, read_column_formats(table["adaptive_number_formats"], set(data.columns)))
        if "text_styles" in table:
            data.text_styles = read_text_styles(table["text_styles"], len(data.raw), set(data.columns))
        keys = table.keys() & {"source_link", "source_link_workbook", "source_link_stars", "source_link_filtered",
                               "source_link_indexed", "source_link_placed"}
        if keys:
            from .source_link import SOURCE_LINK_WORKBOOK, TEXT, WORKBOOK, read_link_record, record_key
            if len(keys) != 1:
                raise ValueError("Invalid link to a source file.")
            link_key = keys.pop()
            kind = WORKBOOK if link_key == SOURCE_LINK_WORKBOOK else TEXT
            data.source_link = read_link_record(table[link_key], kind=kind)
            if record_key(data.source_link) != link_key:
                raise ValueError("Invalid link to a source file.")
        entries = table.get("analyses", [])
        limit = MAX_ANALYSIS_NODES if version >= 3 else 256
        if len(entries) > limit or any(not isinstance(method, str) or not isinstance(options, dict)
                                    for method, options in entries):
            raise ValueError("Invalid saved analysis settings.")
        data.analyses = [saved_analysis(method, options, row_frame=data.raw) for method, options in entries]
        for method, options in data.analyses:
            if method == "Grouped graph":
                from .category_graphs import SERIES_BOUNDARY_SPACING, series_boundary_spacing

                if SERIES_BOUNDARY_SPACING in options and version < GROUPED_SERIES_DIVIDER_VERSION:
                    raise ValueError("Series boundary spacing requires project format version 45 or later.")
                series_boundary_spacing(options)
            if method == "XY series" and "Series sources" in options:
                if version < XY_MULTI_SHEET_VERSION:
                    raise ValueError("Multi-sheet XY series require project format version 30 or later.")
                from .xy_series import validate_series_sources

                validate_series_sources(options["Series sources"])
        for slot, colored in _analysis_slots(table.get("result_backgrounds", {}), len(entries)).items():
            if not isinstance(colored, dict):
                raise ValueError("Invalid saved result backgrounds.")
            data.result_backgrounds[slot] = {
                name: read_backgrounds(colors, MAX_CELLS, range(MAX_CELLS)) for name, colors in colored.items()
            }
        for key in ("result_number_formats", "adaptive_result_number_formats"):
            for slot, formatted in _analysis_slots(table.get(key, {}), len(entries)).items():
                if not isinstance(formatted, dict):
                    raise ValueError("Invalid saved result number formats.")
                for name, formats in formatted.items():
                    if read := read_position_formats(formats, MAX_CELLS):
                        result_formats = data.result_number_formats.setdefault(slot, {})
                        if key == "result_number_formats":
                            result_formats[name] = read
                        else:
                            add_adaptive_formats(result_formats.setdefault(name, {}), read)
        for slot, styled in _analysis_slots(table.get("result_text_styles", {}), len(entries)).items():
            if not isinstance(styled, dict):
                raise ValueError("Invalid saved result text styles.")
            read = {name: read_text_styles(records, MAX_CELLS, range(MAX_CELLS), integer_keys=True)
                    for name, records in styled.items()}
            if read := {name: styles for name, styles in read.items() if styles}:
                data.result_text_styles[slot] = read
        data.analysis_ids = _analysis_slots(table.get("analysis_ids", {}), len(entries))
        for slot, payload in _analysis_slots(table.get(RESULT_CONDITIONAL_FORMATTING, {}), len(entries)).items():
            rules = read_result_conditional_rules(payload, default_analysis_id=data.analysis_ids.get(slot, ""))
            if rules:
                data.result_conditional_formats[slot] = rules
        sources = _analysis_slots(table.get("analysis_sources", {}), len(entries))
        if sources and version < 3:
            raise ValueError("Linked analyses require project format version 3 or later.")
        data.analysis_labels = validate_labels(_analysis_slots(table.get("analysis_labels", {}), len(entries)),
                                               len(entries)) if "analysis_labels" in table else {}
        try:
            data.analysis_sources = {slot: ResultSource(**source) for slot, source in sources.items()}
        except (TypeError, ValueError) as error:
            raise ValueError("Invalid saved result-input reference.") from error
        for index, style in table.get("graph_styles", {}).items():
            if not index.isdecimal() or not 0 <= int(index) < len(data.analyses):
                raise ValueError("Graph style references an unknown analysis.")
            if version < XY_SERIES_ORDER_VERSION and isinstance(style, dict) and XY_SERIES_ORDER in style:
                raise ValueError("XY series drawing order requires project format version 15 or later.")
            if version < GROUPED_SERIES_DIVIDER_VERSION and isinstance(style, dict) and "series_dividers" in style:
                raise ValueError("Series separator lines require project format version 45 or later.")
            checked_style = validated_style(style)
            if version < BUBBLE_LEVEL_ORDER_VERSION and checked_style.get("bubble", {}).get("level_orders"):
                raise ValueError(tr("project.unsupported_version"))
            if version < OBSERVATION_LABEL_POSITION_VERSION and has_label_offsets(checked_style):
                raise ValueError(tr("project.unsupported_version"))
            if version < CLUSTER_BRANCH_STYLES_VERSION and has_cluster_branch_styles(checked_style):
                raise ValueError(tr("project.unsupported_version"))
            data.graph_styles[int(index)] = checked_style
        if table["title"] in result:
            raise ValueError("Duplicate data table title.")
        result[table["title"]] = data
    validate_analysis_links(result)
    stored_layouts = obj.get("layouts", [])
    if len(stored_layouts) > 128:
        raise ValueError("A project supports up to 128 layouts.")
    layouts = []
    for record in stored_layouts:
        if not isinstance(record["panels"], list) or any(
                ref is not None and not isinstance(ref, list) for ref in record["panels"]):
            raise ValueError("Invalid layout panel reference.")
        panels = [tuple(ref) if ref is not None else None for ref in record["panels"]]
        if None in panels and version < LAYOUT_PLACEHOLDER_VERSION:
            raise ValueError("Empty layout panels require project format version 6.")
        if "arrangement" in record and version < LAYOUT_ARRANGEMENT_VERSION:
            raise ValueError("Panel arrangements require project format version 7.")
        arrangement = record.get("arrangement", {})
        if (version < LAYOUT_SCALE_VERSION and isinstance(arrangement, dict)
                and {"scales", "layers"}.intersection(arrangement)):
            raise ValueError("Panel scale and stacking require project format version 8.")
        if (version < LAYOUT_APPEARANCE_VERSION and isinstance(arrangement, dict)
                and {"rotations", "borders"}.intersection(arrangement)):
            raise ValueError("Panel appearance requires project format version 9.")
        if version < LAYOUT_CROP_VERSION and isinstance(arrangement, dict) and "crops" in arrangement:
            raise ValueError("Panel crop requires project format version 10.")
        if version < LAYOUT_EMPTY_SIZE_VERSION and isinstance(arrangement, dict) and "empty_sizes" in arrangement:
            raise ValueError("Retained empty panel sizes require project format version 11.")
        if version < LAYOUT_PICTURE_VERSION and isinstance(arrangement, dict) and "pictures" in arrangement:
            raise ValueError("Layout pictures require project format version 12.")
        if version < LAYOUT_GRAPH_LINK_VERSION and "graph_links" in record:
            raise ValueError("Linked layout graphs require project format version 13.")
        if (version < LAYOUT_PANEL_BACKGROUND_VERSION and isinstance(arrangement, dict)
                and "clear_backgrounds" in arrangement):
            raise ValueError("Transparent layout panels require project format version 14.")
        if "legend" in record and version < LAYOUT_COMMON_LEGEND_VERSION:
            raise ValueError(tr("layout.legend.version_error"))
        layout = Layout(record["name"], record["columns"], panels,
                        record.get("paper", AUTO_PAPER), record.get("background", WHITE),
                        record.get("panel_size", "original"), record.get("axis_alignment", "none"),
                        record.get("tables", []), arrangement, record.get("graph_links", ()),
                        record.get("legend"))
        if version < LAYOUT_PICTURE_VERSION and any(angle not in (-90, 90) for _, angle in layout.arrangement.rotations):
            raise ValueError("This panel rotation requires project format version 12.")
        if version < LAYOUT_PICTURE_VERSION and any(len(entry) == 5 for entry in layout.arrangement.empty_sizes):
            raise ValueError("Cleared layout pictures require project format version 12.")
        if any(title not in result or index >= len(result[title].analyses) for title, index in (ref for ref in panels if ref is not None)):
            raise ValueError("Layout references an unknown analysis.")
        layouts.append(layout)
    validate_info_sheets(sheets, result)
    return (result, layouts, sheets) if include_info else (result, layouts)


def load_project(path):
    return load_workspace(path)[0]
