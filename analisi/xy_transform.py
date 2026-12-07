"""Transform X and the selected Y subcolumns from the source values."""
import numpy as np
import pandas as pd

from .data import formula
from .field_error import FieldError
from .processing import OPTIONAL_MULTIPLE, _column, _number
from .reporting import Result, _report

METHOD = "Transform XY values"
TRANSFORMED = "Transformed data"
X_OPERATION, Y_OPERATION = "X transformation", "Y transformation"
X_PARAMETER, Y_PARAMETER = "X coefficient", "Y coefficient"
Y_COLUMNS = "Y columns"
UNCHANGED = "No change"
ROUND_DECIMAL = "Round to decimal places"
ROUND_UP_TIES = "Round halves toward positive infinity"

_EXPRESSIONS = {
    "Add a constant": "{value} + ({k})",
    "Subtract a constant": "{value} - ({k})",
    "Multiply by": "{value} * ({k})",
    "Divide by": "{value} / ({k})",
    "Constant minus value": "({k}) - {value}",
    "Constant divided by value": "({k}) / {value}",
    "Square": "{value} ^ 2",
    "Raise to a power": "{value} ^ ({k})",
    "Log10": "LOG10({value})",
    "Natural log": "LN({value})",
    "Reciprocal": "1 / {value}",
    "Square root": "SQRT({value})",
    ROUND_DECIMAL: "ROUND({value}, {k})",
}
PAIR_OPERATIONS = {
    "X + Y": (np.add, False),
    "X − Y": (np.subtract, False),
    "Y − X": (np.subtract, True),
    "X × Y": (np.multiply, False),
    "X / Y": (np.divide, False),
    "Y / X": (np.divide, True),
}
PARAMETERIZED = frozenset(name for name, expr in _EXPRESSIONS.items() if "{k}" in expr) | {ROUND_UP_TIES}
OPERATIONS = (UNCHANGED, *_EXPRESSIONS, ROUND_UP_TIES)
OPTIONS = {
    "X": None, X_OPERATION: OPERATIONS, X_PARAMETER: 1.0,
    Y_OPERATION: (*OPERATIONS, *PAIR_OPERATIONS), Y_PARAMETER: 1.0, Y_COLUMNS: OPTIONAL_MULTIPLE,
}


def _parameter(operation, field, parameter, options):
    if operation == UNCHANGED:
        return None
    if not isinstance(operation, str) or operation not in OPTIONS[field]:
        raise FieldError(field, "Choose an XY transformation.")
    k = _number(options.get(parameter, 1.0), parameter) if operation in PARAMETERIZED else 1.0
    if operation == "Divide by" and k == 0:
        raise FieldError(parameter, "Division by zero is undefined.")
    if operation in (ROUND_DECIMAL, ROUND_UP_TIES) and not k.is_integer():
        raise FieldError(parameter, "Enter a whole number of decimal places.")
    if operation == ROUND_UP_TIES and not -308 <= k <= 308:
        raise FieldError(parameter, "Enter a number of decimal places from −308 to 308.")
    return k


def _round_up_ties(values, places):
    """Round the binary scaled value to the next integer on a half step."""
    numbers = values.to_numpy()
    scale = 10.0 ** places
    with np.errstate(over="ignore", under="ignore", invalid="ignore"):
        scaled = numbers * scale
        # Beyond the fractional range of binary64, scaling cannot reveal a half step.
        rounded = np.where(np.abs(scaled) < 2**52, np.floor(scaled + .5) / scale, numbers)
    return pd.Series(rounded, index=values.index).replace([np.inf, -np.inf], np.nan)


def _combine(operation, x, y):
    calculate, y_first = PAIR_OPERATIONS[operation]
    left, right = (y, x) if y_first else (x, y)
    with np.errstate(divide="ignore", invalid="ignore", over="ignore", under="ignore"):
        return calculate(left, right).replace([np.inf, -np.inf], np.nan)


def check_options(frame, options):
    x = options.get("X")
    ys = options.get(Y_COLUMNS, [])
    if not isinstance(x, str) or x not in frame:
        raise FieldError("X", "Choose a column for X.")
    if not isinstance(ys, (list, tuple)) or any(not isinstance(name, str) for name in ys):
        raise FieldError(Y_COLUMNS, "Choose the Y columns to transform.")
    x_operation = options.get(X_OPERATION, UNCHANGED)
    y_operation = options.get(Y_OPERATION, UNCHANGED)
    if len(set(ys)) != len(ys) or x in ys:
        raise FieldError(Y_COLUMNS, "Choose distinct Y columns different from X.")
    if y_operation != UNCHANGED and (not ys or any(name not in frame for name in ys)):
        raise FieldError(Y_COLUMNS, "Choose the Y columns to transform.")
    if x_operation == y_operation == UNCHANGED:
        raise FieldError(X_OPERATION, "Choose an XY transformation.")
    return (("X", [x], X_OPERATION, x_operation, _parameter(x_operation, X_OPERATION, X_PARAMETER, options)),
            (Y_COLUMNS, ys, Y_OPERATION, y_operation, _parameter(y_operation, Y_OPERATION, Y_PARAMETER, options)))


def analysis(frame, options):
    axes = check_options(frame, options)
    result = frame.copy()
    notes = {}
    source_x = _column(frame, options["X"], "X") if options.get(Y_OPERATION) in PAIR_OPERATIONS else None
    for (field, columns, operation_field, operation, k), axis in zip(axes, ("X", "Y"), strict=True):
        omitted = 0
        if operation != UNCHANGED:
            template = _EXPRESSIONS.get(operation)
            expression = template.format(value='COL("Value")', k=repr(k)) if template else None
            for column in columns:
                values = _column(frame, column, field)
                present = values.notna()
                if operation in PAIR_OPERATIONS:
                    converted = _combine(operation, source_x, values)
                    present &= source_x.notna()
                elif expression is None:
                    converted = _round_up_ties(values, k)
                else:
                    converted = formula(pd.DataFrame({"Value": values}), expression).where(present)
                omitted += int((present & converted.isna()).sum())
                result[column] = converted
        notes[operation_field] = operation
        notes[f"Undefined transformed {axis} values"] = omitted
    return Result({TRANSFORMED: result, "Notes": _report(notes)})
