"""Stratified Cox regression: one coefficient vector, one baseline hazard per stratum.

A stratification column splits the rows into strata. The partial likelihood, its score and its information are
summed over the strata (``cox_newton``), so the risk sets, the tied event times (Breslow and Efron) and the baseline
hazard are those of the stratum; no coefficient is estimated for the strata themselves. Every result is built from
the same complete rows: a row with an empty time, event, predictor or stratum cell is left out of all of them.

This module holds what is specific to the stratification: the field, its role checks, the sorted levels, the sheet
that reports every stratum (also one without events, which has no baseline and adds nothing to the fit), and the
views of a fit that the baseline, the residuals and the proportional hazards test take stratum by stratum.
"""
from types import SimpleNamespace

import numpy as np
import pandas as pd

from .cox_fit_diagnostics import COX_SNELL, SCALED
from .processing import FieldError

STRATA = "Strata"
MAX_STRATA = 100
STRATA_SHEET = "Strata"
STRATUM = "Stratum"
ESTIMATED, NO_EVENTS = "Contributes to the fit", "No events: no baseline hazard, no contribution"


def column_of(options):
    """The stratification column of a recipe, or None (an absent, empty or ``None`` value is no stratification)."""
    value = options.get(STRATA) if isinstance(options, dict) else None
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    return str(value)


def check_roles(options, frame):
    """The column must exist and play no other role; the error names the control to correct."""
    name = column_of(options)
    if name is None:
        return None
    if name not in frame:
        raise FieldError(STRATA, "Choose an existing column for Strata.")
    for field in ("Time", "Event"):
        if options.get(field) == name:
            raise FieldError(STRATA, f"The Strata column cannot also be the {field} column.")
    if name in list(options.get("Predictors") or []):
        raise FieldError(STRATA, "The Strata column cannot also be a predictor. Strata give a baseline hazard to "
                                 "each level and no coefficient.")
    return name


def levels_of(values):
    """The distinct labels in the order a person expects: numeric order when every label is a number."""
    labels = pd.unique(pd.Series(values).astype(str))
    try:
        numbers = [float(label) for label in labels]
    except ValueError:
        return sorted(labels.tolist())
    return [label for _, label in sorted(zip(numbers, labels.tolist()), key=lambda pair: pair[0])]


def labels_of(data, name):
    """One text label per row of the complete data."""
    return data[name].astype(str).to_numpy()


def view(fit, label):
    """The rows of one stratum with what the per-stratum calculations read; ``fit`` stays untouched."""
    rows = fit.strata == label
    return SimpleNamespace(data=fit.data[rows], design=fit.design[rows], time=fit.time[rows], event=fit.event[rows],
                           ties=fit.ties, beta=fit.beta, eta=fit.eta[rows], rows=rows)


def parts(fit):
    """[(label, view)] of the strata that have at least one event, in level order."""
    return [(label, view(fit, label)) for label in fit.levels if (fit.event & (fit.strata == label)).any()]


def sheet(fit):
    """Every stratum with its rows, events and whether it takes part in the estimate."""
    rows = []
    for label in fit.levels:
        mask = fit.strata == label
        events = int(np.count_nonzero(fit.event[mask]))
        rows.append((label, int(mask.sum()), events, ESTIMATED if events else NO_EVENTS))
    return pd.DataFrame(rows, columns=[STRATUM, "N", "Events", "Status"]).set_index(STRATUM)


def check_levels(labels):
    if len(labels) > MAX_STRATA:
        raise FieldError(STRATA, f"The Strata column has {len(labels)} levels; use at most {MAX_STRATA}. A "
                                 "continuous column is not a stratification.")


# Outputs whose per-stratum form has not been checked against an independent calculation; they are refused on the
# control that asks for them rather than pooled across strata without saying so.
UNVERIFIED = (SCALED, COX_SNELL)


def check_outputs(options):
    """Refuse, on its own control, an output that is not built for a stratified fit."""
    for field in UNVERIFIED:
        if options.get(field):
            raise FieldError(field, f"{field} are not available with Strata. Turn off {field} or set Strata to none.")
