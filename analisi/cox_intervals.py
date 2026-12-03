"""Cox regression on counting-process data: intervals (start, stop] with delayed entry and time-varying covariates.

Each worksheet row is one interval of one subject. The covariates are constant inside the interval and may change from
one interval of a subject to the next; only the last interval of a subject may end with the event. At an event time
``t`` of a stratum the risk set holds the intervals with ``start < t <= stop`` of that stratum, so a subject that
enters at ``t`` is not at risk at ``t`` and, at a boundary shared by two intervals of the same subject, the interval
that ends there is the one at risk. This is the convention of ``survival::Surv(start, stop, event)``.

The partial likelihood, its score and its information use the Breslow or Efron treatment of tied event times of
``cox_newton``. The risk sets are never materialised: the event times inside each interval form a contiguous range
``[lo, hi)`` of the sorted event times of its stratum, so every risk-set sum is a difference of two progressive sums
over the sorted endpoints and the second moments are ``X' diag(w (A(hi) - A(lo))) X`` with ``A`` the running sum of
the per-time weights. One Newton step is a few passes over the rows and one p x p product; nothing of size
events x intervals is formed.

The robust variance is the sandwich ``D' D`` of the dfbeta residuals ``D = U V`` summed over the subjects (``U``:
score residuals of the rows with the same tie treatment, ``V``: the model-based covariance). It is the variance of
``coxph(..., cluster = ID)``; it never changes the estimate or the log likelihood, and when it is chosen the tests and
the intervals use it.

The baseline cumulative hazard is reported at the reference of the coefficient sheet: numeric predictors at zero and
categorical predictors at their reference level, without centring (``basehaz(fit, centered = FALSE)``). With Efron
ties its increments are ``sum_r 1 / (S0 - r/d D0)``, the Efron estimator of R's ``survfit`` for an Efron fit.
"""
from dataclasses import dataclass, field
import numbers

import numpy as np
import pandas as pd
from pandas.api.types import is_bool_dtype, is_complex_dtype, is_numeric_dtype
from scipy import stats

from . import cox_newton, cox_strata, models
from .cox_fit_diagnostics import COX_SNELL, SCALED
from .cox_outputs import AUTOMATIC, DIAGNOSTICS, GRAPH, PREDICT, SCHOENFELD, _missing, code_statuses
from .cox_intervals_catalog import EN
from .cox_ph_test import PH_TEST
from .monte_carlo import MonteCarloCancelled
from .processing import OPTIONAL, FieldError
from .reporting import Result

METHOD = "Cox regression"
FORMAT = "Time format"
SINGLE, INTERVALS = "Single time", "Intervals (start, stop]"
FORMATS = (SINGLE, INTERVALS)
SUBJECT, START = "Subject ID", "Start"
VARIANCE = "Standard errors"
MODEL_SE, ROBUST_SE = "Model-based", "Robust (subject clusters)"
VARIANCES = (MODEL_SE, ROBUST_SE)
TIME, EVENT, TIES = "Time", "Event", "Ties"
# The fields of the Data page, in this order before Time; Standard errors follows Ties on the Options page.
DATA_OPTIONS = {FORMAT: FORMATS, SUBJECT: OPTIONAL, START: OPTIONAL}
DATA_FIELDS = tuple(DATA_OPTIONS)
VARIANCE_OPTIONS = {VARIANCE: VARIANCES}
# Outputs built only on single follow-up times, in the order they are refused.
UNSUPPORTED = (PREDICT, DIAGNOSTICS, SCHOENFELD, SCALED, COX_SNELL, PH_TEST)

COEFFICIENTS, MODEL, REFERENCES = "Coefficients", "Model", "Reference levels"
RISK_SHEET, EXCLUDED_SHEET, NOTES_SHEET, STRATA_SHEET = "Risk sets", "Excluded subjects", "Interval notes", "Strata"
SHEETS = (RISK_SHEET, EXCLUDED_SHEET, NOTES_SHEET, STRATA_SHEET, MODEL)
RISK_COLUMNS = ("Time", "At risk", "Events", "Baseline hazard increment", "Baseline cumulative hazard")
EXCLUDED_COLUMNS = ("Subject", "Source rows", "Column", "Problem")
EMPTY_CELL, EXCLUDED_CELL, NOT_A_NUMBER = "Empty cell", "Excluded cell", "Not a number"
MODEL_ROWS = ("Subjects", "Intervals", "Events", "Excluded subjects", "Excluded rows", "Strata with events",
              "Log likelihood (null model)", "Log likelihood", "Likelihood ratio χ²", "Likelihood ratio df",
              "Likelihood ratio p", "Iterations")
NOTE_TOPICS = ("Ties", "Standard errors", "Risk set", "Baseline hazard", "Gaps", "Not available")

MAX_ITERATIONS = 100


class CoxIntervalsCancelled(MonteCarloCancelled):
    """The interval fit was cancelled before a result was published."""


class StructureError(FieldError):
    """Intervals that cannot describe one follow-up: the fit is blocked and the subject is named."""

    def __init__(self, field_name, message, subject=None, rows=(), kind=""):
        super().__init__(field_name, message)
        self.subject, self.rows, self.kind = subject, tuple(rows), kind


def is_counting(options):
    return isinstance(options, dict) and options.get(FORMAT) == INTERVALS


def _check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise CoxIntervalsCancelled(EN["coxint.error.cancelled"])


# ----- options -------------------------------------------------------------------------------------------------------

def check_options(options, frame=None):
    """Refuse, on its own control, what the interval format does not build; check the column roles when given data."""
    ties = options.get(TIES, "Efron")
    if ties not in ("Efron", "Breslow"):
        raise FieldError(TIES, EN["coxint.error.ties"])
    if options.get(VARIANCE, MODEL_SE) not in VARIANCES:
        raise FieldError(VARIANCE, EN["coxint.error.variance"])
    for name in UNSUPPORTED:
        if options.get(name):
            raise FieldError(name, EN["coxint.error.output"].format(output=name))
    if (options.get(GRAPH) or AUTOMATIC) != AUTOMATIC:
        raise FieldError(GRAPH, EN["coxint.error.graph"].format(field=GRAPH))
    if frame is not None:
        roles(options, frame)


def check_single(options):
    """Robust standard errors need subjects: the single-time format refuses them on their control."""
    if options.get(VARIANCE, MODEL_SE) != MODEL_SE:
        raise FieldError(VARIANCE, EN["coxint.error.single_robust"])


def roles(options, frame):
    """(subject, start, stop, event, predictors, categories, stratum) after the role checks."""
    subject, start = options.get(SUBJECT), options.get(START)
    stop, event = options.get(TIME), options.get(EVENT)
    if not subject:
        raise FieldError(SUBJECT, EN["coxint.error.subject"])
    if not start:
        raise FieldError(START, EN["coxint.error.start"])
    for name, column in ((SUBJECT, subject), (START, start), (TIME, stop), (EVENT, event)):
        if column not in frame:
            raise FieldError(name, EN["coxint.error.missing"].format(field=name))
    seen = {}
    for name, column in ((SUBJECT, subject), (START, start), (TIME, stop), (EVENT, event)):
        if column in seen:
            raise FieldError(name, EN["coxint.error.same"].format(field=name, other=seen[column]))
        seen[column] = name
    predictors = list(options.get("Predictors") or [])
    categories = list(options.get("Categorical predictors") or [])
    if not predictors or not set(categories).issubset(predictors):
        raise FieldError("Predictors", EN["coxint.error.predictors"])
    for column in predictors:
        if column not in frame:
            raise FieldError("Predictors", EN["coxint.error.predictor_missing"].format(column=column))
        if column in seen:
            raise FieldError("Predictors", EN["coxint.error.predictor_role"].format(field=seen[column]))
    stratum = cox_strata.column_of(options)
    if stratum is not None:
        if stratum not in frame:
            raise FieldError(cox_strata.STRATA, EN["coxint.error.missing"].format(field=cox_strata.STRATA))
        if stratum in seen:
            raise FieldError(cox_strata.STRATA, EN["coxint.error.strata_role"].format(field=seen[stratum]))
        if stratum in predictors:
            raise FieldError(cox_strata.STRATA, "The Strata column cannot also be a predictor. Strata give a "
                                                "baseline hazard to each level and no coefficient.")
    return subject, start, stop, event, predictors, categories, stratum


# ----- reading and validating the intervals --------------------------------------------------------------------------

def _label(value):
    """The text of a subject or stratum cell: a whole number without its decimal point."""
    if isinstance(value, (float, np.floating)) and float(value).is_integer():
        return str(int(value))
    return str(value).strip() if isinstance(value, str) else str(value)


def _present(series):
    """Cells that are not empty: NaN, None, NA and blank text are empty."""
    if is_numeric_dtype(series.dtype) and not is_bool_dtype(series.dtype):
        return series.notna().to_numpy()
    return np.fromiter((not _missing(value) for value in series.to_numpy(dtype=object)), dtype=bool,
                       count=len(series))


def _number(value):
    if isinstance(value, numbers.Real) and not isinstance(value, (bool, np.bool_)):
        return float(value)
    if isinstance(value, str):
        text = value.strip()
        if "," in text and "." not in text:
            text = text.replace(",", ".")
        try:
            return float(text)
        except ValueError:
            return np.nan
    return np.nan


def _numbers(series):
    """(values, present, unreadable): finite floats, non-missing cells, present cells that are not finite numbers."""
    if is_complex_dtype(series.dtype):
        raise ValueError(f'Column "{series.name}" contains complex data.')
    present = _present(series)
    if is_numeric_dtype(series.dtype) and not is_bool_dtype(series.dtype):
        values = series.to_numpy(dtype=float, na_value=np.nan).copy()
    else:
        cells = series.to_numpy(dtype=object)
        values = np.full(len(series), np.nan)
        for position in np.flatnonzero(present):
            values[position] = _number(cells[position])
    bad = present & ~np.isfinite(values)
    values[bad] = np.nan
    return values, present, bad


def _labels(values):
    """One text label per cell (``_label``), computed once per distinct value."""
    codes, uniques = pd.factorize(pd.Series(values, dtype=object), use_na_sentinel=False)
    shown = np.array([_label(value) for value in uniques], dtype=object)
    return shown[codes] if len(codes) else np.zeros(0, dtype=object)


@dataclass
class Intervals:
    """The validated rows that enter the fit, in a canonical order (stratum, subject, start)."""
    source_rows: np.ndarray  # 1-based worksheet rows
    subject: np.ndarray  # subject label per row
    start: np.ndarray
    stop: np.ndarray
    event: np.ndarray  # bool
    stratum: np.ndarray | None  # stratum label per row, None without strata
    data: pd.DataFrame  # the predictor cells of the rows, for the design
    excluded: pd.DataFrame  # one line per (subject, column, problem)
    excluded_rows: int
    gaps: list = field(default_factory=list)  # subjects with a gap between two of their intervals


def _structure(field_name, subject, rows, kind, **values):
    shown = ", ".join(str(row) for row in rows)
    message = EN["coxint.error." + kind].format(subject=subject, rows=shown, **values)
    return StructureError(field_name, message, subject, rows, kind)


def read_intervals(frame, options, cancel=None):
    """Validate the rows; exclude a subject with an empty, excluded or unreadable cell, block a bad structure.

    Every check is a pass over arrays: the rows are grouped by subject once, sorted by (subject, start, stop), and
    overlaps, gaps and an event before the last interval are read from neighbouring rows of that order.
    """
    subject_name, start_name, stop_name, event_name, predictors, categories, stratum_name = roles(options, frame)
    source = frame.reset_index(drop=True)
    n = len(source)
    excluded_cells = {}
    for row, column in source.attrs.get("excluded_cells") or ():
        if 0 <= int(row) < n:
            excluded_cells.setdefault(str(column), np.zeros(n, dtype=bool))[int(row)] = True
    nothing = np.zeros(n, dtype=bool)

    def excluded(column):
        return excluded_cells.get(column, nothing)

    excluded_event = excluded(event_name)
    status_source = source.assign(**{event_name: source[event_name].mask(excluded_event)}) if excluded_event.any() else source
    statuses = code_statuses(status_source, event_name, options).to_numpy(dtype=float)
    start, start_present, start_bad = _numbers(source[start_name])
    stop, stop_present, stop_bad = _numbers(source[stop_name])
    excluded_id = excluded(subject_name)
    id_present = _present(source[subject_name]) & ~excluded_id
    event_present = np.isfinite(statuses)
    # (column, present, unreadable) of every cell that can exclude its subject, in the order they are reported.
    cells = [(start_name, start_present, nothing), (stop_name, stop_present, nothing),
             (event_name, event_present, nothing)]
    covariates = {}
    for name in predictors:
        if name in categories:
            present = _present(source[name])
            covariates[name] = source[name].to_numpy(dtype=object)
            cells.append((name, present, nothing))
        else:
            values, present, bad = _numbers(source[name])
            covariates[name] = values
            cells.append((name, present, bad))
    if stratum_name:
        strata_present = _present(source[stratum_name])
        cells.append((stratum_name, strata_present, nothing))
    used = id_present | excluded_id
    for column, present, _ in cells:
        used |= present | excluded(column)
    rows = np.flatnonzero(used)  # an entirely blank row is not an interval
    _check_cancel(cancel)

    missing_id = rows[~id_present[rows]]
    if len(missing_id):
        row = int(missing_id[0])
        state = "excluded" if excluded_id[row] else "empty"
        raise StructureError(SUBJECT, EN["coxint.error.no_subject"].format(row=row + 1, state=state), None,
                             (row + 1,), "missing_subject")
    labels = np.empty(n, dtype=object)
    labels[rows] = _labels(source[subject_name].to_numpy(dtype=object)[rows])
    codes = np.full(n, -1)
    codes[rows], names = pd.factorize(pd.Series(labels[rows], dtype=object))
    names = np.asarray(names, dtype=object)

    def first(mask, kind, field_name, **values):
        """Block on the earliest row of ``mask`` (rows are positions in the worksheet)."""
        found = np.flatnonzero(mask)
        if len(found):
            row = int(found[0])
            extra = {key: value(row) for key, value in values.items()}
            raise _structure(field_name, names[codes[row]], (row + 1,), kind, **extra)

    in_use = np.zeros(n, dtype=bool)
    in_use[rows] = True
    for column, bad, field_name in ((start_name, start_bad, START), (stop_name, stop_bad, TIME)):
        cells_ = source[column]
        first(in_use & bad & ~excluded(column), "invalid_bound", field_name,
              value=lambda row, c=cells_: repr(c.iat[row]), column=lambda row, c=column: c)
    bounded = in_use & np.isfinite(start) & np.isfinite(stop) & ~excluded(start_name) & ~excluded(stop_name)
    first(bounded & (start < 0), "negative_start", START)
    first(bounded & ~(start < stop), "empty_interval", START)
    _check_cancel(cancel)
    ordered = np.flatnonzero(bounded)
    ordered = ordered[np.lexsort((stop[ordered], start[ordered], codes[ordered]))]
    same = codes[ordered[1:]] == codes[ordered[:-1]]
    before, after = ordered[:-1], ordered[1:]
    overlap = same & (start[after] < stop[before])
    if overlap.any():
        pairs = np.sort(np.column_stack((before[overlap], after[overlap])), axis=1)
        pair = pairs[np.argmin(pairs[:, 0])]
        raise _structure(SUBJECT, names[codes[pair[0]]], tuple(int(row) + 1 for row in pair), "overlap")
    gap_codes = set(codes[before[same & (start[after] > stop[before])]].tolist())
    last = np.ones(len(ordered), dtype=bool)
    last[:-1] = ~same
    is_event = event_present & (np.nan_to_num(statuses) == 1)
    early = ordered[~last & is_event[ordered]]
    if len(early):
        row = int(early.min())
        raise _structure(EVENT, names[codes[row]], (row + 1,), "event_not_last")
    strata_labels = None
    if stratum_name:
        strata_labels = np.empty(n, dtype=object)
        strata_labels[rows] = _labels(source[stratum_name].to_numpy(dtype=object)[rows])
        labelled = rows[(strata_present & ~excluded(stratum_name))[rows]]
        pairs = pd.DataFrame({"subject": codes[labelled], "stratum": strata_labels[labelled]})
        counts = pairs.groupby("subject", sort=False)["stratum"].nunique()
        changing = counts.index[counts.to_numpy() > 1]
        if len(changing):
            members = labelled[np.isin(codes[labelled], changing)]
            subject = codes[int(members.min())]
            changed = [int(row) + 1 for row in labelled if codes[row] == subject]
            raise _structure(cox_strata.STRATA, names[subject], changed, "stratum_changes")
    _check_cancel(cancel)

    problem_rows, records = np.zeros(n, dtype=bool), []
    for column, present, bad in cells:
        kinds = ((EXCLUDED_CELL, excluded(column)), (EMPTY_CELL, ~present & ~excluded(column)),
                 (NOT_A_NUMBER, bad & ~excluded(column)))
        for kind, mask in kinds:
            mask = mask & in_use
            if mask.any():
                problem_rows |= mask
                found = pd.DataFrame({"subject": codes[mask], "row": np.flatnonzero(mask) + 1})
                for subject, group in found.groupby("subject", sort=False):
                    records.append((names[subject], ", ".join(str(row) for row in group["row"]), column, kind))
    dropped = np.unique(codes[problem_rows])
    excluded_sheet = pd.DataFrame(records, columns=list(EXCLUDED_COLUMNS))
    if len(excluded_sheet):
        order = sorted(range(len(records)), key=lambda index: (records[index][0], index))
        excluded_sheet = excluded_sheet.iloc[order].reset_index(drop=True)
    keep = in_use & ~np.isin(codes, dropped)
    excluded_rows = int((in_use & np.isin(codes, dropped)).sum())
    chosen = np.flatnonzero(keep)
    subject_names = labels[chosen].astype(str)
    subject_codes = np.unique(subject_names, return_inverse=True)[1]
    strata = strata_labels[chosen] if stratum_name else None
    strata_codes = (np.unique(strata.astype(str), return_inverse=True)[1] if strata is not None
                    else np.zeros(len(chosen), dtype=int))
    order = np.lexsort((start[chosen], subject_codes, strata_codes))
    chosen = chosen[order]
    data = pd.DataFrame({name: (pd.Series(covariates[name][chosen], dtype=object).astype(str).to_numpy()
                                if name in categories else covariates[name][chosen])
                         for name in predictors}, index=pd.RangeIndex(len(chosen)))
    dropped_names = set(names[dropped].tolist())
    gaps = sorted(str(names[code]) for code in gap_codes if names[code] not in dropped_names)
    return Intervals(chosen + 1, labels[chosen], start[chosen], stop[chosen], statuses[chosen] == 1,
                     strata_labels[chosen] if stratum_name else None, data, excluded_sheet, excluded_rows, gaps)


# ----- the likelihood ------------------------------------------------------------------------------------------------

class _Stratum:
    """The intervals of one stratum and the event-time structure shared by every Newton step."""

    def __init__(self, start, stop, event, x, ties):
        self.x = np.asarray(x, dtype=float)
        self.efron = ties == "efron"
        self.times = np.unique(stop[event])  # ascending distinct event times
        k = len(self.times)
        self.n_times = k
        # Event times inside (start, stop]: the contiguous range [lo, hi) of the sorted event times.
        self.lo = np.searchsorted(self.times, start, side="right")
        self.hi = np.searchsorted(self.times, stop, side="right")
        self.event_rows = np.flatnonzero(event)
        self.event_time = self.hi[self.event_rows] - 1  # an event row ends exactly at its event time
        self.deaths = np.bincount(self.event_time, minlength=k)
        self.pair_time = np.repeat(np.arange(k), self.deaths)
        first = np.cumsum(self.deaths) - self.deaths
        self.pair_fraction = ((np.arange(len(self.pair_time)) - first[self.pair_time]) / self.deaths[self.pair_time]
                              if self.efron else np.zeros(len(self.pair_time)))
        self.x_events = self.x[self.event_rows].sum(axis=0)
        self.p = self.x.shape[1]
        # At-risk counts by the same scan: +1 entering at lo, -1 leaving at hi.
        self.at_risk = self._range_sum(np.ones(len(stop)))

    def _range_sum(self, values):
        """For each event time k, the sum of ``values`` over the rows with lo <= k < hi (columns kept)."""
        k = self.n_times
        if values.ndim == 1:
            change = np.bincount(self.lo, weights=values, minlength=k + 1) - np.bincount(self.hi, weights=values,
                                                                                            minlength=k + 1)
            return np.cumsum(change)[:k]
        out = np.empty((k, values.shape[1]))
        for column in range(values.shape[1]):
            out[:, column] = self._range_sum(values[:, column])
        return out

    def sums(self, eta, shift):
        """S0, S1, D0, D1 and the weights at the shifted linear predictor."""
        w = np.exp(eta - shift)
        s0 = self._range_sum(w)
        s1 = self._range_sum(w[:, None] * self.x)
        d0 = np.bincount(self.event_time, weights=w[self.event_rows], minlength=self.n_times)
        d1 = np.zeros((self.n_times, self.p))
        np.add.at(d1, self.event_time, w[self.event_rows, None] * self.x[self.event_rows])
        return w, s0, s1, d0, d1

    def evaluate(self, beta, shift, derivatives=True):
        x, k, f = self.x, self.pair_time, self.pair_fraction
        eta = x @ beta
        w, s0, s1, d0, d1 = self.sums(eta, shift)
        den = s0[k] - f * d0[k]
        llf = float(eta[self.event_rows].sum() - np.log(den).sum() - len(k) * shift)
        if not derivatives:
            return llf, None, None
        inv = 1 / den
        a = np.bincount(k, weights=inv, minlength=self.n_times)
        b = np.bincount(k, weights=f * inv, minlength=self.n_times)
        c = np.bincount(k, weights=inv ** 2, minlength=self.n_times)
        e = np.bincount(k, weights=f * inv ** 2, minlength=self.n_times)
        g = np.bincount(k, weights=f * f * inv ** 2, minlength=self.n_times)
        score = self.x_events - (a @ s1 - b @ d1)
        running = np.concatenate(([0.], np.cumsum(a)))
        exposure = running[self.hi] - running[self.lo]  # sum of a_k over the event times inside the interval
        second = (x * (w * exposure)[:, None]).T @ x
        event_weight = np.zeros(len(w))
        event_weight[self.event_rows] = w[self.event_rows] * b[self.event_time]
        second -= (x * event_weight[:, None]).T @ x
        mixed = (s1 * e[:, None]).T @ d1
        outer = (s1 * c[:, None]).T @ s1 - mixed - mixed.T + (d1 * g[:, None]).T @ d1
        return llf, score, second - outer

    def score_residuals(self, beta, shift):
        """Per-row contributions to the score at ``beta`` (rows of this stratum), Breslow or Efron."""
        x, k, f = self.x, self.pair_time, self.pair_fraction
        eta = x @ beta
        w, s0, s1, d0, d1 = self.sums(eta, shift)
        den = s0[k] - f * d0[k]
        mean = (s1[k] - f[:, None] * d1[k]) / den[:, None]
        inv = 1 / den
        hazard = np.bincount(k, weights=inv, minlength=self.n_times)
        weighted = np.zeros((self.n_times, self.p))
        np.add.at(weighted, k, mean * inv[:, None])
        hazard_f = np.bincount(k, weights=f * inv, minlength=self.n_times)
        weighted_f = np.zeros((self.n_times, self.p))
        np.add.at(weighted_f, k, mean * (f * inv)[:, None])
        death_mean = np.zeros((self.n_times, self.p))
        np.add.at(death_mean, k, mean)
        death_mean /= self.deaths[:, None]
        h = np.concatenate(([0.], np.cumsum(hazard)))
        m = np.vstack((np.zeros((1, self.p)), np.cumsum(weighted, axis=0)))
        residual = -w[:, None] * (x * (h[self.hi] - h[self.lo])[:, None] - (m[self.hi] - m[self.lo]))
        rows, times = self.event_rows, self.event_time
        residual[rows] += x[rows] - death_mean[times]
        residual[rows] += w[rows, None] * (x[rows] * hazard_f[times, None] - weighted_f[times])
        return residual

    def baseline(self, eta, shift):
        """Increments of the baseline cumulative hazard at eta (already on the scale of the reference)."""
        k, f = self.pair_time, self.pair_fraction
        _, s0, _, d0, _ = self.sums(eta, shift)
        den = s0[k] - f * d0[k]
        with np.errstate(over="ignore", divide="ignore"):
            return np.bincount(k, weights=np.exp(-np.log(den) - shift), minlength=self.n_times)


class _Problem:
    """The partial likelihood summed over the strata with events, in the form ``cox_newton.solve`` iterates."""

    def __init__(self, intervals, x, ties, cancel=None):
        self.cancel = cancel
        self.p = x.shape[1]
        labels = intervals.stratum if intervals.stratum is not None else np.zeros(len(x), dtype=object)
        self.parts = []
        for label in dict.fromkeys(labels.tolist()):
            rows = np.flatnonzero(labels == label)
            if intervals.event[rows].any():
                self.parts.append((label, rows, _Stratum(intervals.start[rows], intervals.stop[rows],
                                                         intervals.event[rows], x[rows], ties)))
        self.x = x

    def shift(self, beta):
        return float((self.x @ beta).max())

    def evaluate(self, beta, derivatives=True):
        _check_cancel(self.cancel)
        shift = self.shift(beta)
        llf, score, information = 0., np.zeros(self.p), np.zeros((self.p, self.p))
        for _, _, part in self.parts:
            values = part.evaluate(beta, shift, derivatives)
            llf += values[0]
            if derivatives:
                score += values[1]
                information += values[2]
        if not derivatives:
            return llf, None, None
        return llf, score, (information + information.T) / 2

    def score_residuals(self, beta):
        shift = self.shift(beta)
        out = np.zeros_like(self.x)
        for _, rows, part in self.parts:
            out[rows] = part.score_residuals(beta, shift)
        return out


# ----- fit and sheets ------------------------------------------------------------------------------------------------

@dataclass
class IntervalFit:
    intervals: Intervals
    design: pd.DataFrame
    references: dict
    beta: np.ndarray
    cov: np.ndarray  # model-based
    robust: np.ndarray | None
    llf: float
    llf0: float
    iterations: int
    ties: str
    problem: _Problem


def fit_intervals(frame, options, cancel=None):
    """Read, validate and fit once; raises FieldError, StructureError, ValueError or CoxIntervalsCancelled."""
    check_options(options)
    ties = str(options.get(TIES, "Efron")).lower()
    intervals = read_intervals(frame, options, cancel)
    _, _, _, _, predictors, categories, _ = roles(options, frame)
    if len(intervals.event) == 0:
        raise ValueError(EN["coxint.error.all_excluded"])
    if intervals.event.sum() < 2:
        raise ValueError(EN["coxint.error.events"])
    if intervals.stratum is not None:
        cox_strata.check_levels(cox_strata.levels_of(intervals.stratum))
    design, references = models._design(intervals.data, predictors, categories, intercept=False)
    x = design.to_numpy(dtype=float)
    centred = x - x.mean(axis=0)  # a common translation cancels from every risk-set term
    problem = _Problem(intervals, centred, ties, cancel)
    try:
        llf0 = problem.evaluate(np.zeros(x.shape[1]), derivatives=False)[0]
        model = cox_newton.solve(problem, MAX_ITERATIONS)
    except (cox_newton.CoxConvergenceError, np.linalg.LinAlgError) as error:
        raise ValueError("The Cox regression did not converge.") from error
    except FloatingPointError as error:  # pragma: no cover - numpy errors are warnings by default
        raise ValueError("The Cox regression is not finite for these data.") from error
    _check_cancel(cancel)
    beta, cov = np.asarray(model.params, dtype=float), np.asarray(model.cov, dtype=float)
    if not (np.isfinite(beta).all() and np.isfinite(cov).all() and np.isfinite(model.llf)):
        raise ValueError("Could not estimate all model coefficients reliably.")
    robust = None
    if options.get(VARIANCE, MODEL_SE) == ROBUST_SE:
        residuals = problem.score_residuals(beta) @ cov
        codes = pd.factorize(pd.Series(intervals.subject))[0]
        clusters = np.zeros((codes.max() + 1, len(beta)))
        np.add.at(clusters, codes, residuals)
        robust = clusters.T @ clusters
        if not np.isfinite(robust).all() or (np.diag(robust) <= 0).any():
            raise ValueError(EN["coxint.error.robust"])
    _check_cancel(cancel)
    return IntervalFit(intervals, design, references, beta, cov, robust, model.llf, llf0, model.iterations, ties,
                       problem)


def coefficient_sheet(fit):
    model_se = np.sqrt(np.diag(fit.cov))
    se = np.sqrt(np.diag(fit.robust)) if fit.robust is not None else model_se
    q = stats.norm.isf(0.025)
    low, high = fit.beta - q * se, fit.beta + q * se
    sheet = pd.DataFrame({"Estimate": fit.beta, "SE": se}, index=fit.design.columns)
    if fit.robust is not None:
        sheet["Model SE"] = model_se
    sheet["CI 95% low"], sheet["CI 95% high"] = low, high
    sheet["p"] = 2 * stats.norm.sf(np.abs(fit.beta / se))
    with np.errstate(over="ignore"):
        limits = np.exp(np.column_stack((fit.beta, low, high)))
    if not (np.isfinite(sheet.to_numpy()).all() and np.isfinite(limits).all()):
        raise ValueError("Exponentiated estimates are outside the supported range.")
    sheet[["Exp(estimate)", "Exp CI 95% low", "Exp CI 95% high"]] = limits
    return sheet


def risk_sheet(fit):
    """Event times of every stratum with the intervals at risk, the events and the baseline at the reference."""
    eta = fit.design.to_numpy(dtype=float) @ fit.beta  # uncentred: the reference is X = 0
    shift = float(eta.max())
    frames = []
    labels = (fit.intervals.stratum if fit.intervals.stratum is not None
              else np.zeros(len(eta), dtype=object))
    order = (cox_strata.levels_of(labels) if fit.intervals.stratum is not None else [0])
    for label in order:
        found = [item for item in fit.problem.parts if item[0] == label]
        if not found:
            continue
        _, rows, part = found[0]
        increment = part.baseline(eta[rows], shift)
        cumulative = np.cumsum(increment)
        if not (np.isfinite(increment).all() and np.isfinite(cumulative).all() and (increment > 0).all()):
            raise ValueError("The baseline hazard is not representable for these data. Center or rescale the "
                             "continuous predictors.")
        frame = pd.DataFrame({"Time": part.times, "At risk": part.at_risk.astype(int),
                              "Events": part.deaths.astype(int), "Baseline hazard increment": increment,
                              "Baseline cumulative hazard": cumulative})
        if fit.intervals.stratum is not None:
            frame.insert(0, cox_strata.STRATUM, label)
        frames.append(frame)
    return pd.concat(frames, ignore_index=True)


def strata_sheet(fit):
    intervals = fit.intervals
    rows = []
    for label in cox_strata.levels_of(intervals.stratum):
        mask = intervals.stratum == label
        events = int(intervals.event[mask].sum())
        rows.append((label, len(set(intervals.subject[mask])), int(mask.sum()), events,
                     cox_strata.ESTIMATED if events else cox_strata.NO_EVENTS))
    return pd.DataFrame(rows, columns=[cox_strata.STRATUM, "Subjects", "Intervals", "Events", "Status"]
                        ).set_index(cox_strata.STRATUM)


def model_sheet(fit):
    intervals = fit.intervals
    chi2 = max(0., 2 * (fit.llf - fit.llf0))
    df = len(fit.beta)
    values = (len(set(intervals.subject)), len(intervals.event), int(intervals.event.sum()),
              int(intervals.excluded["Subject"].nunique()) if len(intervals.excluded) else 0, intervals.excluded_rows,
              len(fit.problem.parts), fit.llf0, fit.llf, chi2, df, float(stats.chi2.sf(chi2, df)), fit.iterations)
    return pd.DataFrame({"Value": values}, index=pd.Index(MODEL_ROWS, name="Measure"), dtype=object)


def reference_text(fit, predictors, categories):
    parts = [f"{name} = 0" for name in predictors if name not in categories]
    parts += [f"{name} = {fit.references[name]}" for name in predictors if name in categories]
    return ", ".join(parts)


def notes_sheet(fit, options):
    predictors = list(options.get("Predictors") or [])
    categories = list(options.get("Categorical predictors") or [])
    gaps = fit.intervals.gaps
    shown = ", ".join(gaps[:20]) + (", …" if len(gaps) > 20 else "")
    notes = {
        "Ties": "Efron" if fit.ties == "efron" else "Breslow",
        "Standard errors": EN["coxint.note.robust" if fit.robust is not None else "coxint.note.model"],
        "Risk set": EN["coxint.note.risk"],
        "Baseline hazard": EN["coxint.note.baseline"].format(reference=reference_text(fit, predictors, categories)),
        "Gaps": (EN["coxint.note.gaps"].format(count=len(gaps), subjects=shown) if gaps
                 else EN["coxint.note.no_gaps"]),
        "Not available": EN["coxint.note.unavailable"],
    }
    return pd.DataFrame({"Note": [notes[topic] for topic in NOTE_TOPICS]}, index=pd.Index(NOTE_TOPICS, name="Topic"))


def cox_intervals_result(frame, options, cancel=None):
    """The interval Cox result: coefficient and model sheets, risk sets and baseline, notes and exclusions."""
    fit = fit_intervals(frame, options, cancel)
    tables = {COEFFICIENTS: coefficient_sheet(fit), MODEL: model_sheet(fit)}
    if fit.references:
        tables[REFERENCES] = pd.DataFrame.from_dict(fit.references, orient="index", columns=["Reference"])
    tables[RISK_SHEET] = risk_sheet(fit)
    if fit.intervals.stratum is not None:
        tables[STRATA_SHEET] = strata_sheet(fit)
    if len(fit.intervals.excluded):
        tables[EXCLUDED_SHEET] = fit.intervals.excluded
    tables[NOTES_SHEET] = notes_sheet(fit, options)
    _check_cancel(cancel)
    return Result(tables)
