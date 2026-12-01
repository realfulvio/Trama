"""References that the worksheet formula editor can insert."""
import ast
import tokenize
from dataclasses import dataclass
from inspect import signature
from io import StringIO
from unicodedata import combining, normalize

from pandas.api.types import is_bool_dtype, is_numeric_dtype

from .data import FUNCTIONS, RANDOM_FORMULA_CALLS, _after_operand, formula_column_references
from .distribution_formulas import DISTRIBUTION_FUNCTIONS
from .formula_windows import CONDITIONAL_CALLS, WINDOW_CALLS, WINDOW_CLAUSES, WINDOW_KEYWORDS
from .grid_headings import column_label
from .i18n import tr


@dataclass(frozen=True)
class FormulaReference:
    name: str
    text: str
    detail: str
    letter: str = ""
    open_arguments: bool = False

    @property
    def label(self):
        return f"{self.letter} · {self.name}" if self.letter else self.name


def variable_references(dataset):
    results = []
    for index, name in enumerate(dataset.columns):
        if name in dataset.formulas:
            kind = "calculated"
        else:
            dtype = dataset.raw[name].dtype
            kind = "logical" if is_bool_dtype(dtype) else "numeric" if is_numeric_dtype(dtype) else "text"
        results.append(FormulaReference(name, f"COL({name!r})", tr(f"worksheet.formula.kind.{kind}"),
                                        column_label(index)))
    return results


def draft_reference_spans(expression, columns, *, worksheet_columns=None):
    """Locate column operands for display, including completed tokens in an unfinished draft.

    The expression is never evaluated. Positions are tokenizer (line, character) pairs.
    """
    if not expression.strip() or len(expression) > 2048:
        return []
    positions = {name: index for index, name in enumerate(columns)}
    aliases = {column_label(i): name for i, name in enumerate(worksheet_columns or ())}
    try:
        referenced = formula_column_references(expression, worksheet_columns=worksheet_columns)
    except ValueError:
        referenced = positions.keys()  # The user may still be entering an operator or a closing parenthesis.
    tokens = []
    try:
        for token in tokenize.generate_tokens(StringIO(expression).readline):
            if token.type == tokenize.ERRORTOKEN and token.string in {"'", '"'}:
                break  # An unfinished quoted label is not a sequence of column letters.
            if token.type in (tokenize.NAME, tokenize.STRING, tokenize.NUMBER, tokenize.OP):
                tokens.append(token)
    except (SyntaxError, tokenize.TokenError):
        pass  # The tokenizer yields complete operands before the unfinished part.
    window = any(prev.string == ")" and tok.type == tokenize.NAME and tok.string.upper() in WINDOW_CLAUSES
                 for prev, tok in zip(tokens, tokens[1:]))
    spans = []
    for i, token in enumerate(tokens):
        after = tokens[i + 1].string if i + 1 < len(tokens) else ""
        if token.type == tokenize.NAME and after != "(":
            name = token.string
            previous = (tokens[i - 1].type, tokens[i - 1].string) if i else (None, "")
            if (name.lower() in {"mod", "and", "or"} and _after_operand(previous)
                    or name.lower() == "not" and not _after_operand(previous) and i + 1 < len(tokens)
                    and tokens[i + 1].type in (tokenize.NAME, tokenize.NUMBER, tokenize.STRING)
                    or window and name.upper() in WINDOW_KEYWORDS | {"BY"}):
                continue
            if name not in positions:
                name = aliases.get(name.upper())
        elif (token.type == tokenize.STRING and i >= 2 and after == ")"
              and tokens[i - 1].string == "(" and tokens[i - 2].string.upper() == "COL"):
            try:
                name = ast.literal_eval(token.string)
            except (ValueError, SyntaxError):
                continue
        else:
            continue
        if name in positions and name in referenced:
            spans.append((token.start, token.end, positions[name]))
    return spans


_ARGUMENTS = {
    "ARCTAN2": "y, x", "POWER": "x, exponent", "ROUND": "x, digits",
    "IF": "condition, if_true, if_false", "AVERAGEIF": "column, criterion, values",
    "AND": "condition1, condition2, …", "OR": "condition1, condition2, …", "NOT": "condition",
    "SUM": "value1, value2, …", "MIN": "value1, value2, …", "MAX": "value1, value2, …",
    "CONCATENATE": "text1, text2, …", "COL": "name", "INFO": "name",
    "RND": "lower, upper", "GAUSS": "mean, sd", "BETA": "a, b", "IBETA": "a, b, x",
    "CASE_INSENSITIVE": "expression", "WITH_SEED": "seed, expression",
    "DEG": "radians", "RAD": "degrees", "FACT": "n", "LOGIT": "p",
    **dict.fromkeys(("AVERAGE", "CENTER", "COUNT", "COUNTA", "MEAN", "MEDIAN", "RANK",
                     "STANDARDIZE", "STDEV", "STDERR", "ZSCORE"), "column"),
    "IGAMMA": "shape, x", "IGAMMAC": "shape, x", "HYPGEOMETRICM": "a, b, x",
    "HYPGEOMETRICU": "a, b, x", "HYPGEOMETRICF": "a, b, c, x",
    **dict.fromkeys(("BESSELJ", "BESSELY", "BESSELI", "BESSELK"), "order, x"),
    **dict.fromkeys(CONDITIONAL_CALLS, "value, condition"),
}


def function_references():
    arities = (dict.fromkeys(WINDOW_CALLS | {"COL", "INFO", "CASE_INSENSITIVE"}, 1)
               | dict.fromkeys(RANDOM_FORMULA_CALLS | CONDITIONAL_CALLS.keys() | {"WITH_SEED"}, 2)
               | {name: arity for name, (arity, _) in FUNCTIONS.items()})
    results = []
    for name in sorted(arities):
        arity = arities[name]
        if name in DISTRIBUTION_FUNCTIONS:
            arguments = ", ".join(signature(DISTRIBUTION_FUNCTIONS[name][1]).parameters)
        else:
            arguments = _ARGUMENTS.get(name, "x")
        detail = f"{name}({arguments})"
        if isinstance(arity, range) and len(arity) > 1:
            detail += " · " + tr("worksheet.formula.arity", minimum=arity.start, maximum=arity.stop - 1)
        if name in WINDOW_CALLS or name in CONDITIONAL_CALLS:
            detail += "\n" + tr("worksheet.formula.window_hint")
        results.append(FormulaReference(name, f"{name}()", detail, open_arguments=True))
    return results


def _fold(text):
    return "".join(char for char in normalize("NFKD", text.casefold()) if not combining(char))


def matching_references(entries, query, *, exclude=None):
    """Search literal column names and letters, showing an exact letter first."""
    needle = _fold(query.strip())
    matched = [entry for entry in entries if entry.name != exclude
               and (needle in _fold(entry.name) or (entry.letter and needle in entry.letter.casefold()))]
    if needle:
        matched.sort(key=lambda entry: entry.letter.casefold() != needle)
    return matched
