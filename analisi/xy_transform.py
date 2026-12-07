"""Apply independent transformations to X and the selected Y subcolumns."""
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
    "Round to decimal places": "ROUND({value}, {k})",
}
PARAMETERIZED = frozenset(name for name, expr in _EXPRESSIONS.items() if "{k}" in expr)
OPERATIONS = (UNCHANGED, *_EXPRESSIONS)
OPTIONS = {
    "X": None, X_OPERATION: OPERATIONS, X_PARAMETER: 1.0,
    Y_OPERATION: OPERATIONS, Y_PARAMETER: 1.0, Y_COLUMNS: OPTIONAL_MULTIPLE,
}


def _expression(operation, field, parameter, options):
    if operation == UNCHANGED:
        return None
    if not isinstance(operation, str) or operation not in _EXPRESSIONS:
        raise FieldError(field, "Choose an XY transformation.")
    k = _number(options.get(parameter, 1.0), parameter) if operation in PARAMETERIZED else 1.0
    if operation == "Divide by" and k == 0:
        raise FieldError(parameter, "Division by zero is undefined.")
    if operation == "Round to decimal places" and not k.is_integer():
        raise FieldError(parameter, "Enter a whole number of decimal places.")
    return _EXPRESSIONS[operation].format(value='COL("Value")', k=repr(k))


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
    return (("X", [x], X_OPERATION, x_operation, _expression(x_operation, X_OPERATION, X_PARAMETER, options)),
            (Y_COLUMNS, ys, Y_OPERATION, y_operation, _expression(y_operation, Y_OPERATION, Y_PARAMETER, options)))


def analysis(frame, options):
    axes = check_options(frame, options)
    result = frame.copy()
    notes = {}
    for (field, columns, operation_field, operation, expression), axis in zip(axes, ("X", "Y"), strict=True):
        omitted = 0
        if expression is not None:
            for column in columns:
                values = _column(frame, column, field)
                converted = formula(pd.DataFrame({"Value": values}), expression).where(values.notna())
                omitted += int((values.notna() & converted.isna()).sum())
                result[column] = converted
        notes[operation_field] = operation
        notes[f"Undefined transformed {axis} values"] = omitted
    return Result({TRANSFORMED: result, "Notes": _report(notes)})
