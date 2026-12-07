"""Transform X and convert selected Y values or row means."""
import numpy as np
import pandas as pd

from .data import MAX_CELLS, _worksheet_roles, formula
from .field_error import FieldError
from .processing import OPTIONAL_MULTIPLE, _column, _number
from .reporting import Result, _report
from .worksheet_series import row_means, series_columns, series_labels

METHOD = "Transform XY values"
TRANSFORMED = "Transformed data"
X_OPERATION, Y_OPERATION = "X transformation", "Y transformation"
X_PARAMETER, Y_PARAMETER = "X coefficient", "Y coefficient"
Y_COLUMNS = "Y columns"
REPLICATES = "Y replicate handling"
INDIVIDUAL = "Individual replicates"
MEANS = "Means of replicates"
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
OPERATIONS = (UNCHANGED, *_EXPRESSIONS, ROUND_UP_TIES, *PAIR_OPERATIONS)
OPTIONS = {
    "X": None, X_OPERATION: OPERATIONS, X_PARAMETER: 1.0,
    Y_OPERATION: OPERATIONS, Y_PARAMETER: 1.0,
    Y_COLUMNS: OPTIONAL_MULTIPLE, REPLICATES: (INDIVIDUAL, MEANS),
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


def _means_table(frame, x, selected):
    groups = series_columns(frame, selected, recognize_replicates=True)
    selected = set(selected)
    remaining = set(frame) - selected
    output = {}
    for label, group in zip(series_labels(groups), groups, strict=True):
        while label in remaining:
            label = f"{label} (mean)"
        remaining.add(label)
        values = np.column_stack([_column(frame, name, Y_COLUMNS).to_numpy() for name in group])
        output[group[0]] = (label, row_means(values)[0])
    columns = {}
    for name in frame:
        if name in output:
            label, mean = output[name]
            columns[label] = mean
        elif name not in selected:
            columns[name] = frame[name]
    result = pd.DataFrame(columns, index=frame.index)
    roles = _worksheet_roles(frame) or {"y": []}
    averaged = [name for name, _ in output.values()]
    keep = set(result) - {x, *averaged}
    unselected = [[name for name in group if name in keep] for group in roles["y"]]
    result.attrs["worksheet_roles"] = {"x": [x], "y": [[name] for name in averaged] + list(filter(None, unselected))}
    result.attrs["table_format"] = "xy"
    if (row_title := frame.attrs.get("row_title_column")) in keep:
        result.attrs["row_title_column"] = row_title
    return result, averaged


def _x_by_series(frame, x, selected, operation):
    groups = series_columns(frame, selected, recognize_replicates=True)
    source_x = _column(frame, x, "X")
    blocks, undefined = [], 0
    for group in groups:
        values = np.column_stack([_column(frame, name, Y_COLUMNS).to_numpy() for name in group])
        center = pd.Series(row_means(values)[0], index=frame.index)
        converted = _combine(operation, source_x, center)
        undefined += int((source_x.notna() & center.notna() & converted.isna()).sum())
        block = frame.copy()
        block.attrs = {}
        block[x] = converted
        block[[name for name in selected if name not in group]] = np.nan
        blocks.append(block)
    result = pd.concat(blocks, ignore_index=True)
    result.attrs["worksheet_roles"] = {"x": [x], "y": groups}
    result.attrs["table_format"] = "xy with replicates" if any(len(group) > 1 for group in groups) else "xy"
    if (row_title := frame.attrs.get("row_title_column")) in result:
        result.attrs["row_title_column"] = row_title
    return result, undefined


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
    x_parameter = _parameter(x_operation, X_OPERATION, X_PARAMETER, options)
    y_parameter = _parameter(y_operation, Y_OPERATION, Y_PARAMETER, options)
    x_pairs = x_operation in PAIR_OPERATIONS
    if (x_pairs or y_operation != UNCHANGED) and (not ys or any(name not in frame for name in ys)):
        raise FieldError(Y_COLUMNS, "Choose the Y columns to transform.")
    if x_operation == y_operation == UNCHANGED:
        raise FieldError(X_OPERATION, "Choose an XY transformation.")
    mode = options.get(REPLICATES, INDIVIDUAL)
    if not isinstance(mode, str) or mode not in OPTIONS[REPLICATES]:
        raise FieldError(REPLICATES, "Choose how to transform the Y replicates.")
    if x_pairs:
        group_count = len(series_columns(frame, ys, recognize_replicates=True))
        width = len(frame.columns) - len(ys) + group_count if mode == MEANS else len(frame.columns)
        if group_count * len(frame) * width > MAX_CELLS:
            raise FieldError(Y_COLUMNS, "The transformed worksheet would contain too many cells.")
    return (("X", [x], X_OPERATION, x_operation, x_parameter),
            (Y_COLUMNS, ys, Y_OPERATION, y_operation, y_parameter))


def analysis(frame, options):
    axes = check_options(frame, options)
    x = options["X"]
    x_paired = options.get(X_OPERATION) in PAIR_OPERATIONS
    average = options.get(REPLICATES) == MEANS and (x_paired or options.get(Y_OPERATION, UNCHANGED) != UNCHANGED)
    y = options.get(Y_COLUMNS, [])
    result, response_columns = _means_table(frame, x, y) if average else (frame.copy(), y)
    notes = {}
    for (field, columns, operation_field, operation, k), axis in zip(axes, ("X", "Y"), strict=True):
        omitted = 0
        if axis == "X" and x_paired:
            result, omitted = _x_by_series(result, x, response_columns, operation)
        elif operation != UNCHANGED:
            template = _EXPRESSIONS.get(operation)
            expression = template.format(value='COL("Value")', k=repr(k)) if template else None
            if axis == "Y":
                columns = response_columns
            source_x = _column(result, x, "X") if operation in PAIR_OPERATIONS else None
            for column in columns:
                values = _column(result, column, field)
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
