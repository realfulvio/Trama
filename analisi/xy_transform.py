"""Transform X and convert selected Y values or row means."""
from hashlib import blake2b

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
SEPARATE_COEFFICIENTS = "Separate Y coefficients"
Y_COEFFICIENTS = "Y coefficients by series"
COEFFICIENT_TABLE = "xy_coefficient_table"
SEED = "Random seed"
REPLICATES = "Y replicate handling"
INDIVIDUAL = "Individual replicates"
MEANS = "Means of replicates"
UNCHANGED = "No change"
ROUND_DECIMAL = "Round to decimal places"
ROUND_UP_TIES = "Round halves toward positive infinity"
GAUSSIAN_NOISE = "Add Gaussian noise"
RANK = "Rank (average ties)"
ZSCORE = "Standardize (z-score)"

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
    "Negative log10": "-LOG10({value})",
    "Log2": "LOG2({value})",
    "Natural log": "LN({value})",
    "Power of 10": "10 ^ {value}",
    "Power of 2": "2 ^ {value}",
    "Exponential": "EXP({value})",
    "Logit": "LOGIT({value})",
    "Probit (offset 5)": "NORMINV({value}, 5, 1)",
    "Reciprocal": "1 / {value}",
    "Square root": "SQRT({value})",
    "Absolute value": "ABS({value})",
    "Sine (radians)": "SIN({value})",
    "Cosine (radians)": "COS({value})",
    "Tangent (radians)": "TAN({value})",
    "Arcsine (radians)": "ARCSIN({value})",
    RANK: "RANK({value})",
    ZSCORE: "ZSCORE({value})",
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
PARAMETERIZED = frozenset(name for name, expr in _EXPRESSIONS.items() if "{k}" in expr) | {ROUND_UP_TIES, GAUSSIAN_NOISE}
OPERATIONS = (UNCHANGED, *_EXPRESSIONS, ROUND_UP_TIES, GAUSSIAN_NOISE, *PAIR_OPERATIONS)
OPTIONS = {
    "X": None, X_OPERATION: OPERATIONS, X_PARAMETER: 1.0,
    Y_OPERATION: OPERATIONS, Y_PARAMETER: 1.0, SEPARATE_COEFFICIENTS: False,
    Y_COLUMNS: OPTIONAL_MULTIPLE, REPLICATES: (INDIVIDUAL, MEANS),
    Y_COEFFICIENTS: COEFFICIENT_TABLE, SEED: 1,
}


def _parameter(operation, parameter, value):
    if operation not in PARAMETERIZED:
        return None
    k = _number(value, parameter)
    if operation == "Divide by" and k == 0:
        raise FieldError(parameter, "Division by zero is undefined.")
    if operation in (ROUND_DECIMAL, ROUND_UP_TIES) and not k.is_integer():
        raise FieldError(parameter, "Enter a whole number of decimal places.")
    if operation == ROUND_UP_TIES and not -308 <= k <= 308:
        raise FieldError(parameter, "Enter a number of decimal places from −308 to 308.")
    if operation == GAUSSIAN_NOISE and k < 0:
        raise FieldError(parameter, "Enter a nonnegative standard deviation for the noise.")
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


def _noise(values, sd, seed, axis, name):
    if sd == 0:
        return values
    # Give each original column its own stream, independent of the order of selection.
    digest = blake2b(f"{axis}:{name}".encode("utf-8"), digest_size=16).digest()
    rng = np.random.default_rng(np.random.SeedSequence([seed, int.from_bytes(digest, "little")]))
    with np.errstate(over="ignore", invalid="ignore"):
        converted = values + rng.standard_normal(len(values)) * sd
    return converted.replace([np.inf, -np.inf], np.nan)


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
    source_columns = {label: name for name, (label, _) in output.items()}
    averaged = list(source_columns)
    keep = set(result) - {x, *averaged}
    unselected = [[name for name in group if name in keep] for group in roles["y"]]
    result.attrs["worksheet_roles"] = {"x": [x], "y": [[name] for name in averaged] + list(filter(None, unselected))}
    result.attrs["table_format"] = "xy"
    if (row_title := frame.attrs.get("row_title_column")) in keep:
        result.attrs["row_title_column"] = row_title
    return result, source_columns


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
    for field, operation in ((X_OPERATION, x_operation), (Y_OPERATION, y_operation)):
        if not isinstance(operation, str) or operation not in OPERATIONS:
            raise FieldError(field, "Choose an XY transformation.")
    x_pairs = x_operation in PAIR_OPERATIONS
    if (x_pairs or y_operation != UNCHANGED) and (not ys or any(name not in frame for name in ys)):
        raise FieldError(Y_COLUMNS, "Choose the Y columns to transform.")
    if x_operation == y_operation == UNCHANGED:
        raise FieldError(X_OPERATION, "Choose an XY transformation.")
    x_parameter = _parameter(x_operation, X_PARAMETER, options.get(X_PARAMETER, 1.0))
    y_parameters = {}
    if y_operation in PARAMETERIZED:
        if options.get(SEPARATE_COEFFICIENTS, False):
            coefficients = options.get(Y_COEFFICIENTS)
            if not isinstance(coefficients, dict) or coefficients.keys() != set(ys):
                raise FieldError(Y_COEFFICIENTS, "Enter a coefficient for each selected Y series.")
            y_parameters = {name: _parameter(y_operation, Y_COEFFICIENTS, coefficients[name]) for name in ys}
            groups = series_columns(frame, ys, recognize_replicates=True)
            if any(len({y_parameters[name] for name in group}) != 1 for group in groups):
                raise FieldError(Y_COEFFICIENTS, "Use the same coefficient for all replicates of a Y series.")
        else:
            coefficient = _parameter(y_operation, Y_PARAMETER, options.get(Y_PARAMETER, 1.0))
            y_parameters = dict.fromkeys(ys, coefficient)
    seed = None
    if GAUSSIAN_NOISE in (x_operation, y_operation):
        seed = _number(options.get(SEED, OPTIONS[SEED]), SEED)
        if not seed.is_integer() or not 0 <= seed < 2**32:
            raise FieldError(SEED, "Enter a random seed from 0 to 4294967295.")
        seed = int(seed)
    mode = options.get(REPLICATES, INDIVIDUAL)
    if not isinstance(mode, str) or mode not in OPTIONS[REPLICATES]:
        raise FieldError(REPLICATES, "Choose how to transform the Y replicates.")
    if x_pairs:
        group_count = len(series_columns(frame, ys, recognize_replicates=True))
        width = len(frame.columns) - len(ys) + group_count if mode == MEANS else len(frame.columns)
        if group_count * len(frame) * width > MAX_CELLS:
            raise FieldError(Y_COLUMNS, "The transformed worksheet would contain too many cells.")
    return x_parameter, y_parameters, seed


def analysis(frame, options):
    x_parameter, y_parameters, seed = check_options(frame, options)
    x = options["X"]
    x_operation = options.get(X_OPERATION, UNCHANGED)
    y_operation = options.get(Y_OPERATION, UNCHANGED)
    x_paired = x_operation in PAIR_OPERATIONS
    average = options.get(REPLICATES) == MEANS and (x_paired or y_operation != UNCHANGED)
    y = options.get(Y_COLUMNS, [])
    result, response_columns = _means_table(frame, x, y) if average else (frame.copy(), {name: name for name in y})
    axes = (
        ("X", "X", {x: x}, X_OPERATION, x_operation, {x: x_parameter}),
        ("Y", Y_COLUMNS, response_columns, Y_OPERATION, y_operation, y_parameters),
    )
    notes = {}
    for axis, field, columns, operation_field, operation, coefficients in axes:
        omitted = 0
        if axis == "X" and x_paired:
            result, omitted = _x_by_series(result, x, response_columns, operation)
        elif operation != UNCHANGED:
            template = _EXPRESSIONS.get(operation)
            source_x = _column(result, x, "X") if operation in PAIR_OPERATIONS else None
            for column, original in columns.items():
                values = _column(result, column, field)
                present = values.notna()
                k = coefficients.get(original)
                if operation in PAIR_OPERATIONS:
                    converted = _combine(operation, source_x, values)
                    present &= source_x.notna()
                elif operation == ROUND_UP_TIES:
                    converted = _round_up_ties(values, k)
                elif operation == GAUSSIAN_NOISE:
                    converted = _noise(values, k, seed, axis, original)
                else:
                    expression = template.format(value='COL("Value")', k=repr(k))
                    converted = formula(pd.DataFrame({"Value": values}), expression).where(present)
                omitted += int((present & converted.isna()).sum())
                result[column] = converted
        notes[operation_field] = operation
        notes[f"Undefined transformed {axis} values"] = omitted
    if seed is not None:
        notes[SEED] = seed
    return Result({TRANSFORMED: result, "Notes": _report(notes)})
