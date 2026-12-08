"""Transform X and convert selected Y values or row means."""
from hashlib import blake2b

import numpy as np
import pandas as pd

from .data import MAX_CELLS, _worksheet_roles, formula
from .field_error import FieldError
from .grid_headings import xy_source_roles
from .processing import OPTIONAL_MULTIPLE, TEXT, _column, _number
from .reporting import Result, _report
from .worksheet_series import row_means, series_columns, series_labels
from . import xy_formula, xy_summary

METHOD = "Transform XY values"
TRANSFORMED = "Transformed data"
X_OPERATION, Y_OPERATION = "X transformation", "Y transformation"
X_PARAMETER, Y_PARAMETER = "X coefficient", "Y coefficient"
X_FORMULA, Y_FORMULA = "X formula", "Y formula"
CUSTOM = "Custom formula"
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
OPERATIONS = (UNCHANGED, *_EXPRESSIONS, ROUND_UP_TIES, GAUSSIAN_NOISE, *PAIR_OPERATIONS, CUSTOM)
OPTIONS = {
    "X": None, X_OPERATION: OPERATIONS, X_FORMULA: TEXT, X_PARAMETER: 1.0,
    Y_OPERATION: OPERATIONS, Y_FORMULA: TEXT, Y_PARAMETER: 1.0, SEPARATE_COEFFICIENTS: False,
    Y_COLUMNS: OPTIONAL_MULTIPLE, REPLICATES: (INDIVIDUAL, MEANS),
    Y_COEFFICIENTS: COEFFICIENT_TABLE, SEED: 1,
    xy_summary.UNCERTAINTY: xy_summary.POLICIES, xy_summary.CONFIDENCE: 95.0,
}


def _parameter(operation, parameter, value, custom=None):
    if operation not in PARAMETERIZED and not (custom and "K" in custom.references):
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


def _other_axis(axis):
    return "Y" if axis == "X" else "X"


def _evaluate(operation, axis, values, other, coefficient, seed, name, custom):
    present = values.notna()
    if operation in PAIR_OPERATIONS:
        x, y = (values, other) if axis == "X" else (other, values)
        converted = _combine(operation, x, y)
        present &= other.notna()
    elif custom:
        x, y = (values, other) if axis == "X" else (other, values)
        converted = custom.evaluate(x, y, coefficient)
        if _other_axis(axis) in custom.references:
            present &= other.notna()
    elif operation == ROUND_UP_TIES:
        converted = _round_up_ties(values, coefficient)
    elif operation == GAUSSIAN_NOISE:
        converted = _noise(values, coefficient, seed, axis, name)
    else:
        expression = _EXPRESSIONS[operation].format(value='COL("Value")', k=repr(coefficient))
        converted = formula(pd.DataFrame({"Value": values}), expression)
    return converted.where(present), present


def _scale(operation, axis, values, other, coefficient, custom):
    if custom:
        x, y = (values, other) if axis == "X" else (other, values)
        return custom.scales(x, y, coefficient)
    if operation in {"Add a constant", "Subtract a constant", "X + Y"}:
        return 1.
    if operation == "Constant minus value":
        return -1.
    if operation == "Multiply by":
        return coefficient
    if operation == "Divide by":
        return 1. / coefficient
    if operation == GAUSSIAN_NOISE and coefficient == 0:
        return 1.
    if operation in {"X − Y", "Y − X"}:
        return 1. if operation.startswith(axis) else -1.
    if operation == "X × Y":
        return other
    if operation in {"X / Y", "Y / X"} and operation.startswith(axis):
        with np.errstate(all="ignore"):
            return 1. / other
    return None


def _interval_domain(operation, coefficient, low, high):
    same_side = (low > 0) | (high < 0)
    if operation in {"Reciprocal", "Constant divided by value", "X / Y"}:
        return same_side
    if operation in {"Square", "Absolute value"}:
        return (low >= 0) | (high <= 0)
    if operation == "Raise to a power":
        if coefficient < 0:
            return same_side
        if coefficient.is_integer() and coefficient % 2 == 0 and coefficient > 0:
            return (low >= 0) | (high <= 0)
    if operation in {"Sine (radians)", "Cosine (radians)", "Tangent (radians)"}:
        boundary = 0 if operation == "Cosine (radians)" else np.pi / 2
        first = np.floor((low - boundary) / np.pi)
        last = np.floor((np.nextafter(high, -np.inf) - boundary) / np.pi)
        return (low == high) | (first == last)
    return True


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
    roles = xy_source_roles(frame, frame.attrs.get("table_format") or "") or _worksheet_roles(frame) or {"x": [x], "y": []}
    source_columns = {label: name for name, (label, _) in output.items()}
    averaged = list(source_columns)
    keep = set(result) - {x, *averaged}
    unselected = [[name for name in group if name in keep] for group in roles["y"]]
    x_roles = roles["x"] if roles["x"][:1] == [x] else [x]
    result.attrs["worksheet_roles"] = {"x": x_roles, "y": [[name] for name in averaged] + list(filter(None, unselected))}
    result.attrs["table_format"] = "xy"
    if (row_title := frame.attrs.get("row_title_column")) in keep:
        result.attrs["row_title_column"] = row_title
    return result, source_columns


def _x_by_series(frame, x, selected, operation, parameter, seed, custom, summaries, x_error):
    groups = series_columns(frame, selected, recognize_replicates=True)
    source_x = _column(frame, x, "X")
    blocks, undefined = [], 0
    for group in groups:
        values = np.column_stack([_column(frame, name, Y_COLUMNS).to_numpy() for name in group])
        center = pd.Series(row_means(values)[0], index=frame.index)
        converted, present = _evaluate(operation, "X", source_x, center, parameter, seed, x, custom)
        undefined += int((present & converted.isna()).sum())
        block = frame.copy()
        block.attrs = {}
        block[x] = converted
        if x_error:
            _update_x_error(block, x_error, converted, _scale(operation, "X", source_x, center, parameter, custom))
        hidden = [name for name in selected if name not in group]
        block[hidden + [companion for name in hidden for companion in summaries.get(name, {}).values()]] = np.nan
        blocks.append(block)
    result = pd.concat(blocks, ignore_index=True)
    result.attrs["worksheet_roles"] = {
        "x": [x, x_error] if x_error else [x],
        "y": [[name for column in group for name in (column, *summaries.get(column, {}).values())] for group in groups],
    }
    if summaries:
        result.attrs["table_format"] = "xy with precomputed error"
    else:
        result.attrs["table_format"] = "xy with replicates" if any(len(group) > 1 for group in groups) else "xy"
    if (row_title := frame.attrs.get("row_title_column")) in result:
        result.attrs["row_title_column"] = row_title
    return result, undefined


def _update_x_error(result, name, converted, slope):
    values = pd.to_numeric(result[name], errors="coerce")
    if slope is None:
        result[name] = np.nan
    else:
        with np.errstate(all="ignore"):
            distances = values * np.abs(slope)
            valid = (values >= 0) & np.isfinite(distances) & np.isfinite(converted - distances)
            result[name] = distances.where(valid & np.isfinite(converted + distances))


def custom_formulas(options):
    return {axis: xy_formula.parse(options.get(field), axis, field)
            for axis, operation, field in (("X", X_OPERATION, X_FORMULA), ("Y", Y_OPERATION, Y_FORMULA))
            if options.get(operation) == CUSTOM}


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
    custom = custom_formulas(options)
    x_pairs = x_operation in PAIR_OPERATIONS or ("X" in custom and "Y" in custom["X"].references)
    if (x_pairs or y_operation != UNCHANGED) and (not ys or any(name not in frame for name in ys)):
        raise FieldError(Y_COLUMNS, "Choose the Y columns to transform.")
    if x_operation == y_operation == UNCHANGED:
        raise FieldError(X_OPERATION, "Choose an XY transformation.")
    x_parameter = _parameter(x_operation, X_PARAMETER, options.get(X_PARAMETER, 1.0), custom.get("X"))
    y_parameters = {}
    y_formula = custom.get("Y")
    if y_operation in PARAMETERIZED or (y_formula and "K" in y_formula.references):
        if options.get(SEPARATE_COEFFICIENTS, False):
            coefficients = options.get(Y_COEFFICIENTS)
            if not isinstance(coefficients, dict) or coefficients.keys() != set(ys):
                raise FieldError(Y_COEFFICIENTS, "Enter a coefficient for each selected Y series.")
            y_parameters = {name: _parameter(y_operation, Y_COEFFICIENTS, coefficients[name], y_formula) for name in ys}
            groups = series_columns(frame, ys, recognize_replicates=True)
            if any(len({y_parameters[name] for name in group}) != 1 for group in groups):
                raise FieldError(Y_COEFFICIENTS, "Use the same coefficient for all replicates of a Y series.")
        else:
            coefficient = _parameter(y_operation, Y_PARAMETER, options.get(Y_PARAMETER, 1.0), y_formula)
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
    policy = options.get(xy_summary.UNCERTAINTY)
    if policy is not None and policy not in xy_summary.POLICIES:
        raise FieldError(xy_summary.UNCERTAINTY, "Choose how to handle the Y uncertainty.")
    summaries = xy_summary.summary_groups(frame) if policy or x_pairs else {}
    selected_summaries = {name: summaries[name] for name in ys if name in summaries}
    companions = {name for fields in summaries.values() for name in fields.values()}
    if companions.intersection((x, *ys)):
        raise FieldError(Y_COLUMNS, "Select the center of each summary series instead of its error columns.")
    confidence = 95.
    interval_groups = []
    if policy == xy_summary.LIMITS and y_operation != UNCHANGED:
        interval_groups = [fields for fields in selected_summaries.values() if fields.keys() - {"N"}]
        if any(xy_summary.estimates_confidence_limits(fields) for fields in interval_groups):
            confidence = _number(options.get(xy_summary.CONFIDENCE, 95.), xy_summary.CONFIDENCE)
            if not 0 < confidence < 100:
                raise FieldError(xy_summary.CONFIDENCE, "Enter a confidence level between 0 and 100.")
    if x_pairs or interval_groups:
        group_count = len(series_columns(frame, ys, recognize_replicates=True))
        width = len(frame.columns)
        if mode == MEANS:
            raw_replicates = [name for name in ys if name not in selected_summaries]
            width += len(series_columns(frame, raw_replicates, recognize_replicates=True)) - len(raw_replicates)
        width += sum(len(fields.keys() - {"N"}) == 1 for fields in interval_groups)
        if (group_count if x_pairs else 1) * len(frame) * width > MAX_CELLS:
            raise FieldError(Y_COLUMNS, "The transformed worksheet would contain too many cells.")
    return x_parameter, y_parameters, seed, custom, x_pairs, selected_summaries, confidence


def analysis(frame, options):
    x_parameter, y_parameters, seed, custom, x_paired, summaries, confidence = check_options(frame, options)
    x = options["X"]
    x_operation = options.get(X_OPERATION, UNCHANGED)
    y_operation = options.get(Y_OPERATION, UNCHANGED)
    average = options.get(REPLICATES) == MEANS and (x_paired or y_operation != UNCHANGED)
    y = options.get(Y_COLUMNS, [])
    # Summary centers already are means. In a mixed selection average only the raw replicates.
    replicates = [name for name in y if name not in summaries]
    if average and replicates:
        result, response_columns = _means_table(frame, x, replicates)
        response_columns.update({name: name for name in summaries})
    else:
        result, response_columns = frame.copy(), {name: name for name in y}
    roles = xy_source_roles(frame, frame.attrs.get("table_format") or "")
    x_error = roles["x"][1] if roles and roles["x"][:1] == [x] and len(roles["x"]) == 2 else None
    if x_error and x_error in y:
        raise FieldError(Y_COLUMNS, "The X error column cannot be used as Y.")
    axes = (
        ("X", "X", {x: x}, X_OPERATION, x_operation, {x: x_parameter}),
        ("Y", Y_COLUMNS, response_columns, Y_OPERATION, y_operation, y_parameters),
    )
    notes, replacements = {}, {}
    omitted_uncertainty = 0
    interval_mode = options.get(xy_summary.UNCERTAINTY) == xy_summary.LIMITS
    original_columns = list(result)
    for axis, field, columns, operation_field, operation, coefficients in axes:
        omitted = 0
        specification = custom.get(axis)
        if axis == "X" and x_paired:
            result, omitted = _x_by_series(result, x, response_columns, operation, x_parameter, seed,
                                           specification, summaries, x_error)
        elif operation != UNCHANGED:
            needs_other = (operation in PAIR_OPERATIONS
                           or (specification and _other_axis(axis) in specification.references))
            other = _column(result, x, "X") if needs_other else pd.Series(np.nan, index=result.index)
            for column, original in columns.items():
                values = _column(result, column, field)
                k = coefficients.get(original)
                converted, present = _evaluate(operation, axis, values, other, k, seed, original, specification)
                omitted += int((present & converted.isna()).sum())
                fields = summaries.get(original) if axis == "Y" else None
                if fields:
                    slope = None if interval_mode else _scale(operation, axis, values, other, k, specification)
                    rowwise = (operation not in {RANK, ZSCORE} and (operation != GAUSSIAN_NOISE or k == 0)
                               and (not specification or specification.rowwise))

                    def transform(end):
                        return _evaluate(operation, axis, end, other, k, seed, original, specification)[0]

                    updates, missing = xy_summary.transformed_uncertainty(
                        result, fields, values, converted, slope, confidence, to_limits=interval_mode,
                        transform=transform if rowwise else None,
                        interval_domain=lambda low, high: _interval_domain(operation, k, low, high),
                    )
                    xy_summary.install_uncertainty(result, column, fields, updates, replacements)
                    omitted_uncertainty += missing
                elif axis == "X" and x_error:
                    _update_x_error(result, x_error, converted, _scale(operation, axis, values, other, k, specification))
                result[column] = converted
        notes[operation_field] = operation
        if specification:
            notes[X_FORMULA if axis == "X" else Y_FORMULA] = specification.expression
        notes[f"Undefined transformed {axis} values"] = omitted
    if replacements:
        order = [new for name in original_columns for new in replacements.get(name, [name])]
        attrs = result.attrs.copy()
        if roles := _worksheet_roles(result):
            attrs["worksheet_roles"] = {
                "x": roles["x"],
                "y": [[new for name in group for new in replacements.get(name, [name])] for group in roles["y"]],
            }
        result = result[order]
        result.attrs = attrs
    if summaries and y_operation != UNCHANGED:
        notes[xy_summary.UNCERTAINTY] = options.get(xy_summary.UNCERTAINTY, xy_summary.EXACT)
        notes["Rows without transformed Y uncertainty"] = omitted_uncertainty
        if interval_mode:
            if any(xy_summary.estimates_confidence_limits(fields) for fields in summaries.values()):
                notes[xy_summary.CONFIDENCE] = confidence
            notes["Interval interpretation"] = "Mapped endpoints retain at least the original coverage for monotone formulas."
        if y_operation in PAIR_OPERATIONS or ("Y" in custom and "X" in custom["Y"].references):
            notes["Y uncertainty assumption"] = "X is held fixed when transforming Y uncertainty."
    if seed is not None:
        notes[SEED] = seed
    return Result({TRANSFORMED: result, "Notes": _report(notes)})
