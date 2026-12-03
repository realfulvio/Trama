"""Generalized extreme Studentized deviate (ESD) test of Rosner.

Each selected column is screened on its own. At step i, with m observations still in the column,
the most extreme remaining value (the earlier source row when the absolute deviations tie) has
``R_i = |y − mean| / s``, with the sample standard deviation. The critical value is

``λ_i = (m − 1) t / sqrt(m (m − 2 + t²))``, ``t = t_{m−2}`` upper tail at ``α / (2m)``.

Every requested step is computed, including steps that do not exceed their threshold. The flagged
rows are those up to and including the last step with ``R_i > λ_i``. There is no global p-value.
A column that is too short, asks for too many suspects, or is constant from the start reports its
own status and does not stop the other columns. A zero sample standard deviation later on stops
that column and keeps the steps already computed.

The mean and the standard deviation are taken after subtracting the first eligible value, so a
shift of the column does not decide the extreme. A positive rescaling leaves R and λ unchanged.
Alpha applies separately to each column. The critical-value approximation is more accurate from
N = 25. View-only row filters are not applied: exclusions and missing cells are.
"""

from math import frexp, hypot, isfinite, sqrt

import numpy as np
import pandas as pd
from scipy import stats

from .analysis_chain import ChainCancelled
from .field_error import FieldError
from .reporting import Result
from .rosner_esd_text import text

METHOD = "Generalized ESD test (Rosner)"
COLUMNS = "Columns"
ROW_TITLES = "Row titles"
SUSPECTS = "Maximum suspects"
ALPHA = "Alpha"
OPTIONAL = "Optional"

SUMMARY = "Summary"
STEPS = "Steps"
FLAGGED = "Flagged observations"
SHEETS = (SUMMARY, STEPS, FLAGGED)

COLUMN, N_VALID, DISCARDED = "Column", "N", "Discarded rows"
REQUESTED, STOPPING, FLAGGED_COUNT = "Requested r", "Stopping step", "Flagged"
STATUS, NOTE = "Status", "Note"
STEP, SOURCE_ROW, IDENTITY = "Step", "Source row", "ID"
VALUE, R_STAT, LAMBDA = "Value", "R", "Lambda"
EXCEEDS, IS_FLAGGED = "Exceeds threshold", "Flagged"

STATUS_OK = "ok"
STATUS_CONSTANT = "constant"
STATUS_REMAINDER = "constant_remainder"
STATUS_INSUFFICIENT = "insufficient"
STATUS_R_LIMIT = "r_exceeds_limit"

MIN_N = 15
ACCURATE_FROM = 25
MAX_SUSPECTS = 50
MAX_COLUMNS = 200
DEFAULT_SUSPECTS = 3
DEFAULT_ALPHA = 0.05
_CANCEL_ROWS = 8192

OPTIONS = {COLUMNS: "Multiple", ROW_TITLES: OPTIONAL, SUSPECTS: DEFAULT_SUSPECTS, ALPHA: DEFAULT_ALPHA}
DATA_FIELDS = (COLUMNS, ROW_TITLES)
TEST_FIELDS = (SUSPECTS, ALPHA)
LABEL_KEYS = {
    COLUMNS: "rosner.field.columns",
    ROW_TITLES: "rosner.field.titles",
    SUSPECTS: "rosner.field.suspects",
    ALPHA: "rosner.field.alpha",
}
CHOICE_KEYS = {}
TAB_KEYS = {"Data": "rosner.tab.data", "Test": "rosner.tab.test"}

_STATUS_KEYS = {
    STATUS_OK: "rosner.status.ok",
    STATUS_CONSTANT: "rosner.status.constant",
    STATUS_REMAINDER: "rosner.status.remainder",
    STATUS_INSUFFICIENT: "rosner.status.insufficient",
    STATUS_R_LIMIT: "rosner.status.r_limit",
}


def describe_error(error):
    """Dialog banner in the active language, naming the field to correct."""
    from .i18n import tr, translate_message

    field = getattr(error, "field", None)
    shown = translate_message(str(error), "rosner.error.")
    key = LABEL_KEYS.get(field)
    label = tr(key) if key else ""
    if field and label and label.lower() not in shown.lower() and str(field).lower() not in shown.lower():
        shown = f"{label}: {shown}"
    return shown


def defaults(frame):
    """Numeric columns in sheet order, and an id or row-title column when the sheet has one."""
    if not isinstance(frame, pd.DataFrame):
        return {COLUMNS: [], ROW_TITLES: "", SUSPECTS: DEFAULT_SUSPECTS, ALPHA: DEFAULT_ALPHA}
    numeric = [str(name) for name in frame.columns
               if pd.api.types.is_numeric_dtype(frame[name]) and not pd.api.types.is_bool_dtype(frame[name])]
    return {
        COLUMNS: numeric[:MAX_COLUMNS],
        ROW_TITLES: _guess_titles(frame, numeric),
        SUSPECTS: DEFAULT_SUSPECTS,
        ALPHA: DEFAULT_ALPHA,
    }


def check_options(frame, options):
    """Validate the recipe. A column that cannot be screened is not a field error."""
    return _recipe(frame, options)


def rosner_esd(frame, options, cancel=None):
    """Summary, every computed step, and the observations flagged at the end. No figure."""
    _check_cancel(cancel)
    recipe = _recipe(frame, options)
    _check_cancel(cancel)
    summaries, steps, flagged = [], [], []
    for name in recipe["columns"]:
        _check_cancel(cancel)
        summary, column_steps = _screen(frame, name, recipe, cancel)
        summaries.append(summary)
        steps.extend(column_steps)
        flagged.extend(step for step in column_steps if step[IS_FLAGGED])
    return Result({
        SUMMARY: _summary_frame(summaries),
        STEPS: _step_frame(steps),
        FLAGGED: _step_frame(flagged),
    })


def _recipe(frame, options):
    if not isinstance(options, dict):
        raise FieldError(COLUMNS, text("rosner.error.columns"))
    if not isinstance(frame, pd.DataFrame):
        raise FieldError(COLUMNS, text("rosner.error.columns"))
    if frame.columns.duplicated().any():
        raise FieldError(COLUMNS, text("rosner.error.duplicate_sheet",
                                       name=str(frame.columns[frame.columns.duplicated()][0])))
    raw = options.get(COLUMNS, [])
    if isinstance(raw, str) or not isinstance(raw, (list, tuple)) or not raw:
        raise FieldError(COLUMNS, text("rosner.error.columns"))
    columns = [str(name) for name in raw]
    if len(columns) > MAX_COLUMNS:
        raise FieldError(COLUMNS, text("rosner.error.count", limit=MAX_COLUMNS))
    seen = set()
    for name in columns:
        if name in seen:
            raise FieldError(COLUMNS, text("rosner.error.duplicate", name=name))
        seen.add(name)
        if name not in frame.columns:
            raise FieldError(COLUMNS, text("rosner.error.missing", name=name))
        if pd.api.types.is_bool_dtype(frame[name].dtype):
            raise FieldError(COLUMNS, text("rosner.error.boolean", name=name))
    titles = options.get(ROW_TITLES, None)
    if titles is None:
        titles = _guess_titles(frame, columns)
    titles = "" if titles is None else str(titles)
    if titles and (titles not in frame.columns or titles in seen):
        raise FieldError(ROW_TITLES, text("rosner.error.titles"))
    return {
        "columns": columns,
        "titles": titles,
        "suspects": _suspects(options.get(SUSPECTS, DEFAULT_SUSPECTS)),
        "alpha": _alpha(options.get(ALPHA, DEFAULT_ALPHA)),
        "ids": _identities(frame, titles),
    }


def _screen(frame, name, recipe, cancel):
    values, discarded = _eligible(frame, name, recipe["ids"], cancel)
    suspects = recipe["suspects"]
    count = len(values)
    base = {COLUMN: name, N_VALID: count, DISCARDED: discarded, REQUESTED: suspects}
    if count < MIN_N:
        return {**base, STOPPING: None, FLAGGED_COUNT: 0, STATUS: STATUS_INSUFFICIENT, NOTE: ""}, []
    limit = min(MAX_SUSPECTS, count // 4)
    if suspects > limit:
        return {**base, STOPPING: None, FLAGGED_COUNT: 0, STATUS: STATUS_R_LIMIT, NOTE: ""}, []
    observed = [item[2] for item in values]
    if all(isinstance(value, int) for value in observed):
        # Subtract the integer offset before converting, so a sheet with small
        # differences between large integers keeps those differences.
        center = observed[0]
        observed = [value - center for value in observed]
    numbers = np.asarray(observed, dtype=np.float64)
    if np.all(numbers == numbers[0]):
        return {**base, STOPPING: None, FLAGGED_COUNT: 0, STATUS: STATUS_CONSTANT, NOTE: ""}, []
    alpha = recipe["alpha"]
    alive = np.arange(count)
    computed = []
    status = STATUS_OK
    for step in range(1, suspects + 1):
        _check_cancel(cancel)
        part = numbers[alive]
        # Scaling by a power of two preserves representable differences while
        # keeping the squared deviations finite. Recompute the scale after
        # removing a suspect so small residual values remain distinguishable.
        _, exponent = frexp(float(np.max(np.abs(part))))
        delta = np.ldexp(part, -exponent)
        delta -= delta[0]
        delta -= delta.mean()
        sse = float(np.dot(delta, delta))
        if sse == 0.0:
            status = STATUS_REMAINDER
            break
        sd = sqrt(sse / (len(part) - 1))
        deviation = np.abs(delta)
        chosen = int(np.argmax(deviation))
        remaining = int(len(part))
        critical_t = float(stats.t.isf(alpha / (2 * remaining), remaining - 2))
        limit = (remaining - 1) / sqrt(remaining)
        lam = limit * (critical_t / hypot(sqrt(remaining - 2), critical_t) if isfinite(critical_t) else 1.0)
        statistic = float(deviation[chosen] / sd)
        source, identity, original = values[int(alive[chosen])]
        computed.append({
            COLUMN: name, STEP: step, N_VALID: remaining, SOURCE_ROW: source, IDENTITY: identity,
            VALUE: original, R_STAT: statistic, LAMBDA: lam, EXCEEDS: statistic > lam,
        })
        alive = np.delete(alive, chosen)
    last = max((step[STEP] for step in computed if step[EXCEEDS]), default=0)
    for step in computed:
        step[IS_FLAGGED] = step[STEP] <= last
    note = text("rosner.note.small_n") if count < ACCURATE_FROM else ""
    return {**base, STOPPING: last or None, FLAGGED_COUNT: last, STATUS: status, NOTE: note}, computed


def _eligible(frame, name, identities, cancel):
    """Finite unexcluded values in source order, and how many sheet rows were set aside."""
    series = frame[name]
    excluded = _excluded(frame, name)
    numeric = pd.to_numeric(series, errors="coerce").to_numpy(dtype=float, na_value=np.nan)
    raw = series.to_numpy(copy=False)
    kept = []
    for row, (original, value) in enumerate(zip(raw, numeric, strict=True)):
        if row % _CANCEL_ROWS == 0:
            _check_cancel(cancel)
        if (row, name) in excluded:
            continue
        if isinstance(original, (bool, np.bool_)):
            raise FieldError(COLUMNS, text("rosner.error.boolean", name=name))
        if isfinite(value):
            kept.append((row + 1, identities[row], _original_number(original, value)))
            continue
        token = _token(original)
        if token is not None:
            raise FieldError(COLUMNS, text("rosner.error.text", name=name, row=row + 1, token=token))
    return kept, len(frame.index) - len(kept)


def _original_number(original, value):
    if isinstance(original, (int, np.integer)) and not isinstance(original, (bool, np.bool_)):
        return int(original)
    if isinstance(original, (float, np.floating)) and isfinite(float(original)):
        return float(original)
    return float(value)


def _token(original):
    if isinstance(original, (bool, np.bool_)):
        return None
    if original is None or original is pd.NA:
        return None
    try:
        if pd.isna(original):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(original, str):
        token = original.strip()
        return token or None
    return str(original)


def _summary_frame(rows):
    def whole(value):
        return pd.NA if value is None else int(value)

    return pd.DataFrame({
        COLUMN: [row[COLUMN] for row in rows],
        N_VALID: pd.array([row[N_VALID] for row in rows], dtype="Int64"),
        DISCARDED: pd.array([row[DISCARDED] for row in rows], dtype="Int64"),
        REQUESTED: pd.array([row[REQUESTED] for row in rows], dtype="Int64"),
        STOPPING: pd.array([whole(row[STOPPING]) for row in rows], dtype="Int64"),
        FLAGGED_COUNT: pd.array([row[FLAGGED_COUNT] for row in rows], dtype="Int64"),
        STATUS: [row[STATUS] for row in rows],
        NOTE: [row[NOTE] for row in rows],
    })


def _step_frame(rows):
    columns = [COLUMN, STEP, N_VALID, SOURCE_ROW, IDENTITY, VALUE, R_STAT, LAMBDA, EXCEEDS, IS_FLAGGED]
    frame = pd.DataFrame(rows, columns=columns)
    for name in (STEP, N_VALID, SOURCE_ROW):
        frame[name] = frame[name].astype("Int64")
    return frame


def _identities(frame, titles):
    if not titles:
        return [str(row + 1) for row in range(len(frame.index))]
    return [_label(value, row) for row, value in enumerate(frame[titles].to_numpy(copy=False))]


def _label(value, row):
    if isinstance(value, (bool, np.bool_)):
        return str(bool(value))
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    if isinstance(value, (float, np.floating)):
        if not isfinite(float(value)):
            return str(row + 1)
        number = float(value)
        return str(int(number)) if number.is_integer() else str(number)
    if value is None or value is pd.NA:
        return str(row + 1)
    try:
        if pd.isna(value):
            return str(row + 1)
    except (TypeError, ValueError):
        pass
    text_value = str(value).strip()
    return text_value or str(row + 1)


def _guess_titles(frame, columns):
    from .observation_labels import row_title_name

    blocked = set(columns)
    named = row_title_name(frame)
    if named and named not in blocked:
        return str(named)
    for name in frame.columns:
        if str(name).casefold() == "id" and name not in blocked:
            return str(name)
    return ""


def _excluded(frame, name):
    found = frame.attrs.get("excluded_cells") or ()
    return {(int(row), str(column)) for row, column in found if str(column) == name}


def _alpha(value):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, float, np.integer, np.floating)):
        raise FieldError(ALPHA, text("rosner.error.alpha"))
    number = float(value)
    if not isfinite(number) or not 0 < number < 1:
        raise FieldError(ALPHA, text("rosner.error.alpha"))
    return number


def _suspects(value):
    token = value
    if isinstance(value, (bool, np.bool_)):
        value = None
    elif isinstance(value, (float, np.floating)) and isfinite(float(value)) and float(value).is_integer():
        value = int(value)
    elif isinstance(value, np.integer):
        value = int(value)
    if isinstance(value, str):
        token = value.strip() or value
    if not isinstance(value, int) or value < 1:
        raise FieldError(SUSPECTS, text("rosner.error.suspects", token=token))
    return value


def _check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise ChainCancelled()
