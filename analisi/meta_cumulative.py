"""Cumulative meta-analysis: the pooled result after adding one study at a time, in a chosen order.

An optional mode of Meta-analysis of effect estimates. It is active only when the recipe has ``Cumulative analysis``
set to true; without that key ``meta_analysis`` runs exactly as before (same sheets, graph and numbers). The studies,
their labels, source rows and omissions are the ones of the main model (``meta_analysis.read_studies``): a blank or
excluded estimate or SE omits the row from every step.

Order. ``Cumulative order column`` empty means the physical order of the worksheet. A numeric column sorts the studies
by its value, ascending or descending; equal values keep the physical order of the worksheet (a stable sort, also in
descending order). For every study used, the order cell must be a finite number: a blank, excluded or non-numeric
cell is a field error that names the source row. Integers keep their exact value (64-bit identifiers are compared
exactly). View-only filters and sorts of the sheet never reach the engine.

Steps. Step 1 is the first study alone: its estimate and the normal interval at the chosen level (estimate ± z·SE,
also when the random interval is Modified Knapp–Hartung); Q, I² and tau² are not defined and stay empty. From step 2
on, every prefix of the ordered studies is pooled by ``meta_analysis._pool`` with the chosen model and interval
(common effect, or Paule–Mandel with the normal or the Modified Knapp–Hartung interval), on the same scaled values as
the main fit. Q and I² come from tau² = 0, as in the Heterogeneity sheet. For ratios the pooling is on ln(ratio) and
the exponential is applied once, to the estimate and the limits; the SE stays on the analysis scale. ``fsum`` sums are
exactly rounded whatever the order of the studies, so the last step reproduces the main fit digit for digit.

A step that cannot be pooled (Paule–Mandel not converged, a result outside the representable range) keeps its row with
empty values and the reason in Note; the other steps are unchanged. No order is chosen automatically and no test is
made at every step. Cancel is checked between two steps.
"""
from numbers import Integral
import re

import numpy as np
import pandas as pd

from . import meta_analysis as ma
from .field_error import FieldError

# ----- recipe fields (canonical English; written only when the mode is on) ------------------------------------------
CUMULATIVE = "Cumulative analysis"
ORDER_COLUMN = "Cumulative order column"
DIRECTION = "Cumulative order direction"
GRAPH = "Cumulative graph"  # asked by the dialog: the linked graph is added once, then the project drops the key
ASCENDING, DESCENDING = DIRECTIONS = ("Ascending", "Descending")
FIELDS = (CUMULATIVE, ORDER_COLUMN, DIRECTION, GRAPH)
LINKED = (GRAPH,)
OPTION_NAMES = frozenset(FIELDS)

SHEET = "Cumulative"
COLUMNS = ["Step", "Study added", "Source row", "Order", "Studies", "Estimate", "SE (analysis scale)", "Lower",
           "Upper", "Q", "I² (%)", "Tau²", "Note"]
FIRST_NOTE = "One study: its estimate and normal interval; Q, I² and tau² are not defined."
NOT_CALCULATED = "Not calculated: {reason}"
ATTRS = "meta_cumulative"  # frame attrs read by the linked graph: measure, level, model, interval

LABEL_KEYS = {CUMULATIVE: "metacum.field.on", ORDER_COLUMN: "metacum.field.order", DIRECTION: "metacum.field.direction",
              GRAPH: "metacum.field.graph"}
CHOICE_KEYS = {ASCENDING: "metacum.choice.ascending", DESCENDING: "metacum.choice.descending"}
ERROR_PREFIX = "metacum.error."

_INTEGER = re.compile(r"[+-]?\d+")


def active(options):
    """The cumulative mode is on when the recipe says so explicitly."""
    return isinstance(options, dict) and options.get(CUMULATIVE) is True


def linked_requests(options):
    """The linked graph the recipe asks for once (added to the project, then the request is dropped)."""
    return (GRAPH,) if active(options) and options.get(GRAPH) is True else ()


# ----- options -------------------------------------------------------------------------------------------------------

def settings(frame, options):
    """The order column (None for the sheet order) and the direction, validated."""
    for name in (CUMULATIVE, GRAPH):
        if name in options and not isinstance(options[name], (bool, np.bool_)):
            raise FieldError(name, f"{name}: choose on or off.")
    from . import meta_subgroups
    if meta_subgroups.active(options):
        raise FieldError(CUMULATIVE, "Cumulative analysis is not available with a subgroup column: turn one of "
                                     "them off.")
    column = options.get(ORDER_COLUMN)
    if column is None or (isinstance(column, str) and not column.strip()):
        column = None
    elif not isinstance(column, str) or column not in frame.columns:
        raise FieldError(ORDER_COLUMN, f'Choose an existing column for {ORDER_COLUMN}: "{column}" is not in the '
                                       "worksheet.")
    elif isinstance(frame[column], pd.DataFrame):
        raise FieldError(ORDER_COLUMN, f'Worksheet column names must be unique: "{column}" appears more than once.')
    direction = options.get(DIRECTION, ASCENDING)
    if not isinstance(direction, str) or direction not in DIRECTIONS:
        raise FieldError(DIRECTION, f"{DIRECTION}: choose one of the listed options.")
    return {"column": column, "direction": direction}


def _excluded_rows(frame, column):
    rows = set()
    for row, name in frame.attrs.get("excluded_cells") or ():
        if name == column:
            rows.add(int(row) + 1)
    return rows


def _order_value(raw, row, excluded):
    """An exact number for sorting: an int stays an int, anything else a finite float."""
    if row in excluded:
        raise FieldError(ORDER_COLUMN, f"{ORDER_COLUMN}: source row {row} is excluded.")
    if ma._blank(raw):
        raise FieldError(ORDER_COLUMN, f"{ORDER_COLUMN}: source row {row} is blank.")
    if isinstance(raw, (bool, np.bool_)):
        raise FieldError(ORDER_COLUMN, f"{ORDER_COLUMN}: source row {row} is not a number ({ma._shown(raw)}).")
    if isinstance(raw, Integral):
        return int(raw)
    if isinstance(raw, str) and _INTEGER.fullmatch(raw.strip()):
        return int(raw.strip())
    value = ma._number(raw, ORDER_COLUMN, row)
    if isinstance(value, float) and np.isnan(value):  # cannot happen after _blank, kept for safety
        raise FieldError(ORDER_COLUMN, f"{ORDER_COLUMN}: source row {row} is blank.")
    return value


def order(frame, chosen, studies):
    """Positions of ``studies`` in cumulative order and the order value of every study (None for the sheet order)."""
    if chosen["column"] is None:
        return list(range(len(studies))), [None] * len(studies)
    cells = frame[chosen["column"]]
    excluded = _excluded_rows(frame, chosen["column"])
    values = [_order_value(cells.iloc[study[1] - 1], study[1], excluded) for study in studies]
    # Python's sort is stable also with reverse=True: equal values keep the physical order of the sheet.
    positions = sorted(range(len(studies)), key=values.__getitem__, reverse=chosen["direction"] == DESCENDING)
    return positions, values


def check_options(frame, options, studies):
    """Fields and order cells, without pooling (the dialog keeps itself open on these errors)."""
    chosen = settings(frame, options)
    order(frame, chosen, studies)
    return chosen


# ----- steps ---------------------------------------------------------------------------------------------------------

def _order_column(values):
    """The order values with their exact digits: whole numbers stay integers (64-bit when they fit), decimals are
    doubles, and a mix keeps doubles only when every integer is exactly a double (else the exact Python numbers)."""
    if all(value is None for value in values):
        return pd.Series([np.nan] * len(values), dtype=float)
    if all(isinstance(value, int) for value in values):
        if all(-2 ** 63 <= value < 2 ** 63 for value in values):
            return pd.Series(values, dtype="int64")
        return pd.Series(values, dtype=object)
    if all(not isinstance(value, int) or float(value) == value for value in values):
        return pd.Series([float(value) for value in values], dtype=float)
    return pd.Series(values, dtype=object)


def table(frame, options, base, studies, ratio, scaled, effects, errors, cancel=None):
    """The Cumulative sheet. ``base`` is the validated main recipe (``meta_analysis.settings``)."""
    chosen = settings(frame, options)
    positions, values = order(frame, chosen, studies)
    level = base["level"]
    z = ma._quantile(level)
    rows = []
    for step, position in enumerate(positions, start=1):
        ma.check_cancel(cancel)
        label, row, estimate, se = studies[position]
        record = {"Step": step, "Study added": label, "Source row": row, "Order": values[position], "Studies": step,
                  "Estimate": np.nan, "SE (analysis scale)": np.nan, "Lower": np.nan, "Upper": np.nan, "Q": np.nan,
                  "I² (%)": np.nan, "Tau²": np.nan, "Note": ""}
        if step == 1:
            with np.errstate(over="ignore", under="ignore"):
                limits = [ma._back(effects[position] - z * errors[position], ratio),
                          ma._back(effects[position] + z * errors[position], ratio)]
            record.update({"Estimate": estimate, "SE (analysis scale)": se, "Lower": limits[0], "Upper": limits[1],
                           "Note": FIRST_NOTE})
            rows.append(record)
            continue
        try:
            fit = ma._pool(scaled, np.asarray(positions[:step]), base["model"], base["interval"], level, False)
            ma._published(fit)
            back = [ma._back(fit[key], ratio) for key in ("estimate", "lower", "upper")]
            if ratio and any(not 0 < value < np.inf for value in back):
                raise FieldError(ma.ESTIMATE, "Estimate: the pooled result is outside the representable range.")
        except FieldError as error:
            record["Note"] = NOT_CALCULATED.format(reason=error)
        else:
            q0 = fit["q0"]
            record.update({"Estimate": back[0], "SE (analysis scale)": fit["se"], "Lower": back[1],
                           "Upper": back[2], "Q": q0,
                           "I² (%)": 100.0 * max(0.0, 1.0 - (step - 1) / q0) if q0 > 0 else 0.0,
                           "Tau²": fit["tau2"]})
        rows.append(record)
    sheet = pd.DataFrame(rows, columns=COLUMNS)
    sheet["Order"] = _order_column([values[position] for position in positions])
    sheet.attrs[ATTRS] = {"measure": base["measure"], "level": level, "model": base["model"],
                          "interval": base["interval"], "order": chosen["column"] or "",
                          "direction": chosen["direction"]}
    return sheet


__all__ = ["ASCENDING", "ATTRS", "CHOICE_KEYS", "COLUMNS", "CUMULATIVE", "DESCENDING", "DIRECTION", "DIRECTIONS",
           "ERROR_PREFIX", "FIELDS", "FIRST_NOTE", "GRAPH", "LABEL_KEYS", "LINKED", "NOT_CALCULATED", "OPTION_NAMES",
           "ORDER_COLUMN", "SHEET", "active", "check_options", "linked_requests", "order", "settings", "table"]
