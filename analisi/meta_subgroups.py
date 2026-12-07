"""Subgroup meta-analysis: one categorical factor, three heterogeneity models and a linked forest plot.

An optional mode of Meta-analysis of effect estimates. It is active only when the recipe names a ``Subgroup column``;
without it ``meta_analysis`` runs exactly as before (same sheets, graph and numbers). The study input is the one of
the base analysis: one row per independent effect, ``Estimate`` and ``Standard error``, ``Measure`` Difference or
Ratio. With a ratio the model runs on y = ln(ratio) with the SE of the logarithm; estimates and limits are
exponentiated once when they are written, SEs stay on the model scale.

With vᵢ = SEᵢ², g(i) the subgroup of study i, τ²_g the between-study variance used for subgroup g and
wᵢ = 1/(vᵢ + τ²_g(i)):

* μ_g = Σ_{i∈g} wᵢyᵢ / W_g with W_g = Σ_{i∈g} wᵢ, conditional variance 1/W_g, Wald interval with the normal
  quantile of the chosen level.
* **Common effect**: τ²_g = 0 for every subgroup.
* **Shared tau² (REML)**: one τ² ≥ 0 for the design with a separate mean per subgroup (cell means, no intercept).
  It minimises  C(τ²) = Σ log(vᵢ+τ²) + Σ_g log W_g + Σ wᵢ(yᵢ − μ_g(i))²,  whose derivative is
  Σ wᵢ − Σ_g (Σ_{i∈g} wᵢ²)/W_g − Σ wᵢ²(yᵢ − μ_g(i))². Every evaluation works on per-subgroup sums (``bincount``), never
  on a dense design matrix. Needs N − G ≥ 1; a subgroup with one study is allowed.
* **Separate tau² per subgroup (REML)**: the same criterion with G = 1 inside every subgroup, so each subgroup has
  its own τ²_g. A subgroup with a single study cannot estimate it and is refused by name.
* The optimum is located as in Meta-regression (REML): the score on a geometric grid, every sign change from negative
  to positive refined with Brent's method, the smallest criterion among those roots and τ² = 0. τ² = 0 is a valid
  solution (``Boundary at zero``).

Differences between subgroups: the Wald omnibus Q_M = Σ W_g(μ_g − μ_w)² with μ_w = Σ W_gμ_g / Σ W_g and G − 1 df
(``Wald plug-in`` when the τ²_g are estimated separately). It is kept apart from the residual heterogeneity
Q_E = Σᵢ (yᵢ − μ̂_g(i))²/vᵢ with fixed weights 1/vᵢ and N − G df. Optional pairwise contrasts μ_a − μ_b with
SE √(1/W_a + 1/W_b), pointwise Wald intervals and Holm-adjusted p over the family of all G(G − 1)/2 pairs. An optional
approximate prediction interval per subgroup with m_g ≥ 3 studies uses μ_g ± t(m_g − 2)·√(τ²_g + 1/W_g).

Levels are the literal worksheet text (integral numbers lose their trailing .0, so 1.0 and "1" are the same level but
"01" is not). Their order is the saved ``Subgroup order``; a level that is no longer present is dropped and a new
level goes to the end in order of first appearance. Both changes are reported, never merged.

Rows with a blank, excluded or invalid estimate, SE or subgroup are not used and keep their source row and the cause
in the omitted-rows sheet. The arithmetic runs on values scaled by a power of two (``meta_analysis._Scaled``).
"""
from collections import OrderedDict
from hashlib import sha256
from itertools import combinations
from math import fsum
import json

from matplotlib.patches import Polygon
from matplotlib.transforms import ScaledTranslation
from matplotlib.ticker import FuncFormatter, LogLocator, NullLocator
import numpy as np
import pandas as pd
from scipy import optimize, stats

from . import meta_analysis as ma
from .category_graphs import COLORS
from .cochran_q import holm
from .field_error import FieldError
from .i18n import tr
from .reporting import Result, _plot

# ----- recipe fields (canonical English; written only when a subgroup column is chosen) ------------------------------
SUBGROUP = "Subgroup column"
HETEROGENEITY = "Subgroup heterogeneity"
ORDER = "Subgroup order"
PAIRWISE = "Pairwise subgroup comparisons"
STUDY_ORDER = "Study order in graph"
STUDIES_SHOWN = "Studies in graph"
PER_GROUP = "Studies per subgroup in graph"

COMMON, SHARED, SEPARATE = MODELS = ("Common effect (tau² = 0)", "Shared tau² (REML)",
                                     "Separate tau² per subgroup (REML)")
SHEET_ORDER, ASCENDING, DESCENDING, BY_WEIGHT = STUDY_ORDERS = (
    "Sheet order", "Estimate (ascending)", "Estimate (descending)", "Weight (descending)")
ALL_STUDIES, LARGEST, SUMMARIES = SHOWN = ("All studies", "Largest weights per subgroup", "Subgroup summaries only")
DEFAULTS = {HETEROGENEITY: SHARED, ORDER: [], PAIRWISE: False, STUDY_ORDER: SHEET_ORDER, STUDIES_SHOWN: ALL_STUDIES,
            PER_GROUP: 20}
FIELDS = (SUBGROUP, HETEROGENEITY, ORDER, PAIRWISE, STUDY_ORDER, STUDIES_SHOWN, PER_GROUP)
# Changing only these redraws the forest plot from the cached fit.
PRESENTATION = (STUDY_ORDER, STUDIES_SHOWN, PER_GROUP, ma.SHOW_GRAPH)

MIN_LEVELS, MAX_LEVELS = 2, 32
MAX_STUDIES = 100_000
MAX_DRAWN = 1_000  # "All studies" draws at most this many; above it the selection must be explicit
MAX_PER_GROUP = 1_000
GRID_POINTS = 80

# ----- sheets --------------------------------------------------------------------------------------------------------
STUDIES_SHEET, OMITTED_SHEET, SUMMARY_SHEET, MODEL_SHEET, DIFFERENCES_SHEET, PAIRS_SHEET = SHEETS = (
    "Subgroup studies", "Subgroup omitted rows", "Subgroups", "Subgroup heterogeneity", "Subgroup differences",
    "Subgroup pairs")
STUDY_COLUMNS = ["Subgroup", "Study", "Source row", "Estimate", "Standard error", "Lower", "Upper",
                 "Weight in subgroup (%)"]
OMITTED_COLUMNS = ["Source row", "Study", "Subgroup", "Cause"]
SUMMARY_COLUMNS = ["Subgroup", "Studies", "Estimate", "SE (model scale)", "Lower", "Upper", "Tau²", "Tau² status",
                   "Q (tau² = 0)", "Q df", "Q p", "I² (%)", "Prediction lower", "Prediction upper",
                   "Prediction status"]
MODEL_COLUMNS = ["Studies", "Subgroups", "Omitted rows", "Measure", "Model scale", "Heterogeneity model",
                 "Inference", "Confidence level (%)", "Tau²", "Tau² status", "Residual df", "Level changes"]
DIFFERENCE_COLUMNS = ["Test", "Statistic", "df", "p", "Weights", "Inference"]
PAIR_COLUMNS = ["Subgroup 1", "Subgroup 2", "Contrast", "Estimate", "SE (model scale)", "Lower", "Upper", "z", "p",
                "Holm p", "Comparisons"]

# Fixed words written in the sheets (translated in the view by meta_subgroups_labels).
INTERIOR, BOUNDARY, FIXED_ZERO = "Interior optimum", "Boundary at zero", "Fixed at zero (common effect)"
WALD, PLUG_IN, COCHRAN = "Wald", "Wald plug-in", "Cochran χ² (fixed weights)"
LOG_SCALE = "ln(ratio)"
BETWEEN, RESIDUAL = "Between subgroups (Q_M)", "Residual heterogeneity (Q_E)"
MODEL_WEIGHTS, FIXED_WEIGHTS = "1/(v + τ²) of the model", "1/v (tau² = 0)"
DIFFERENCE_CONTRAST, RATIO_CONTRAST = "Difference (1 − 2)", "Ratio of ratios (1 / 2)"
NO_CHANGES = "None"
PI_NOT_REQUESTED = ma.PI_NOT_REQUESTED
PI_COMMON = "Not available: the common-effect model has no between-study variance."
PI_FEW = "Not available: needs at least 3 studies in the subgroup (t with m − 2 df)."
PI_DONE = "Approximate: μ ± t(m − 2)·√(τ² + SE²)."
CAUSES = ("Estimate: blank", "Estimate: excluded", "Estimate: not a number", "Estimate: not finite",
          "Estimate: ratio not positive", "Standard error: blank", "Standard error: excluded",
          "Standard error: not a number", "Standard error: not finite", "Standard error: not positive",
          "Subgroup: blank", "Subgroup: excluded")

# Vector ids kept in SVG exports.
GID_DIAMOND, GID_PREDICTION = "meta-subgroup-diamond-{number}", "meta-subgroup-prediction-{number}"
GID_INTERVALS, GID_POINTS = "meta-subgroup-intervals-{number}", "meta-subgroup-points-{number}"
GID_REFERENCE = ma.REFERENCE_GID
MAX_SQUARE_AREA = ma.MAX_SQUARE_AREA
PREDICTION_COLOR, POOLED_COLOR, HEADER_COLOR = "#b64e69", "#1f2933", "#1f2933"

# Interface captions (the Qt page and the result view); recipes keep the English names above.
LABEL_KEYS = {SUBGROUP: "metasub.field.subgroup", HETEROGENEITY: "metasub.field.model", ORDER: "metasub.field.order",
              PAIRWISE: "metasub.field.pairwise", STUDY_ORDER: "metasub.field.study_order",
              STUDIES_SHOWN: "metasub.field.shown", PER_GROUP: "metasub.field.per_group"}
CHOICE_KEYS = {COMMON: "metasub.choice.common", SHARED: "metasub.choice.shared", SEPARATE: "metasub.choice.separate",
               SHEET_ORDER: "metasub.choice.sheet", ASCENDING: "metasub.choice.ascending",
               DESCENDING: "metasub.choice.descending", BY_WEIGHT: "metasub.choice.weight",
               ALL_STUDIES: "metasub.choice.all", LARGEST: "metasub.choice.largest",
               SUMMARIES: "metasub.choice.summaries"}
ERROR_PREFIX = "metasub.error."
OPTION_NAMES = FIELDS

_EPS = np.finfo(float).eps
_TINY = np.finfo(float).tiny
_CACHE = OrderedDict()
_CACHE_SIZE = 8
STATS = {"fits": 0}  # number of model fits (tests check that presentation changes do not refit)


def active(options):
    """Subgroup mode is on when the recipe names a subgroup column."""
    if not isinstance(options, dict):
        return False
    value = options.get(SUBGROUP)
    return isinstance(value, str) and bool(value.strip())


def clear_cache():
    _CACHE.clear()


# ----- options -------------------------------------------------------------------------------------------------------

def _choice(options, name, choices):
    value = options.get(name, DEFAULTS[name])
    if not isinstance(value, str) or value not in choices:
        raise FieldError(name, f"{name}: choose one of the listed options.")
    return value


def _order(options):
    value = options.get(ORDER, [])
    if value is None:
        return []
    if isinstance(value, str) or not isinstance(value, (list, tuple)):
        raise FieldError(ORDER, f"{ORDER}: the saved order must be a list of levels.")
    levels = [str(level) for level in value]
    if len(set(levels)) != len(levels):
        repeated = next(level for level in levels if levels.count(level) > 1)
        raise FieldError(ORDER, f'{ORDER}: "{repeated}" appears twice.')
    return levels


def _per_group(options):
    value = options.get(PER_GROUP, DEFAULTS[PER_GROUP])
    if isinstance(value, str):
        text = value.strip()
        value = int(text) if text.isdigit() else value
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)) \
            or not 1 <= int(value) <= MAX_PER_GROUP:
        raise FieldError(PER_GROUP, f"{PER_GROUP}: enter a whole number from 1 to {MAX_PER_GROUP:,}.")
    return int(value)


def settings(frame, options):
    """The base fields (columns, measure, level, prediction, graph) and the subgroup fields, validated."""
    chosen = ma.settings(frame, options)
    name = options.get(SUBGROUP)
    if not isinstance(name, str) or name not in frame.columns:
        raise FieldError(SUBGROUP, f'Choose an existing column for {SUBGROUP}: "{name}" is not in the worksheet.')
    if isinstance(frame[name], pd.DataFrame):
        raise FieldError(SUBGROUP, f'Worksheet column names must be unique: "{name}" appears more than once.')
    for field, key in ((ma.ESTIMATE, "estimate"), (ma.SE, "se"), (ma.STUDY, "study")):
        if chosen[key] == name:
            raise FieldError(SUBGROUP, f"{SUBGROUP}: choose a column different from {field}.")
    pairwise = options.get(PAIRWISE, DEFAULTS[PAIRWISE])
    if not isinstance(pairwise, (bool, np.bool_)):
        raise FieldError(PAIRWISE, f"{PAIRWISE}: choose on or off.")
    chosen.update({"subgroup": name, "heterogeneity": _choice(options, HETEROGENEITY, MODELS),
                   "order": _order(options), "pairwise": bool(pairwise),
                   "study_order": _choice(options, STUDY_ORDER, STUDY_ORDERS),
                   "shown": _choice(options, STUDIES_SHOWN, SHOWN), "per_group": _per_group(options)})
    return chosen


# ----- reading the worksheet -----------------------------------------------------------------------------------------

def _excluded(frame, column):
    rows = np.zeros(len(frame), dtype=bool)
    for row, name in frame.attrs.get("excluded_cells") or ():
        if name == column and 0 <= int(row) < len(frame):
            rows[int(row)] = True
    return rows


def _values(series, excluded, field):
    """Floats and a cause per cell ("" when usable): blank, excluded, not a number, not finite."""
    count = len(series)
    causes = np.full(count, "", dtype=object)
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
        values = series.to_numpy(dtype=float, na_value=np.nan, copy=True)
        causes[np.isnan(values)] = f"{field}: blank"
        causes[np.isinf(values)] = f"{field}: not finite"
    else:
        values = np.full(count, np.nan)
        for position, raw in enumerate(series.tolist()):
            if ma._blank(raw):
                causes[position] = f"{field}: blank"
                continue
            try:
                value = ma._number(raw, field, position + 1)
            except FieldError as error:
                causes[position] = f"{field}: not finite" if "finite" in str(error) else f"{field}: not a number"
                continue
            values[position] = value
    causes[excluded] = f"{field}: excluded"
    values[causes != ""] = np.nan
    return values, causes


def level_text(raw):
    """The literal level of a subgroup cell; integral numbers lose their trailing .0 (1.0 → "1", "01" stays)."""
    if isinstance(raw, (float, np.floating)) and float(raw).is_integer() and abs(raw) < 1e15:
        return str(int(raw))
    if isinstance(raw, (int, np.integer)) and not isinstance(raw, (bool, np.bool_)):
        return str(int(raw))
    return raw.strip() if isinstance(raw, str) else str(raw)


def read_rows(frame, chosen):
    """Usable studies (sheet order) and the omitted rows with their causes."""
    count = len(frame)
    if count > MAX_STUDIES:
        raise FieldError(ma.ESTIMATE, f"Subgroup meta-analysis reads up to {MAX_STUDIES:,} rows; this worksheet has "
                                      f"{count:,}.")
    ratio = chosen["measure"] == ma.RATIO
    estimate, estimate_cause = _values(frame[chosen["estimate"]], _excluded(frame, chosen["estimate"]), "Estimate")
    error, error_cause = _values(frame[chosen["se"]], _excluded(frame, chosen["se"]), "Standard error")
    with np.errstate(invalid="ignore"):
        error_cause[(error_cause == "") & ~(error > 0)] = "Standard error: not positive"
        if ratio:
            estimate_cause[(estimate_cause == "") & ~(estimate > 0)] = "Estimate: ratio not positive"
    cells = frame[chosen["subgroup"]].tolist()
    excluded = _excluded(frame, chosen["subgroup"])
    group_cause = np.array(["Subgroup: excluded" if excluded[position] else "Subgroup: blank" if ma._blank(raw) else ""
                            for position, raw in enumerate(cells)], dtype=object)
    usable = (estimate_cause == "") & (error_cause == "") & (group_cause == "")
    labels = frame[chosen["study"]].tolist() if chosen["study"] else None

    def label(position):
        return ma._label(labels[position], position + 1) if labels is not None else f"Row {position + 1}"

    keep = np.flatnonzero(usable)
    omitted = []
    for position in np.flatnonzero(~usable):
        causes = [cause for cause in (estimate_cause[position], error_cause[position], group_cause[position]) if cause]
        raw = cells[position]
        omitted.append((int(position) + 1, label(position), "" if ma._blank(raw) else level_text(raw),
                        "; ".join(causes)))
    return {"rows": keep + 1, "labels": [label(position) for position in keep],
            "levels": [level_text(cells[position]) for position in keep], "values": estimate[keep],
            "errors": error[keep], "effects": np.log(estimate[keep]) if ratio else estimate[keep],
            "omitted": omitted}


def resolve_order(found, saved):
    """The level order: saved levels still present, then new levels in order of first appearance.

    Returns (order, added, removed); nothing is merged or renamed.
    """
    present = list(dict.fromkeys(found))
    kept = [level for level in saved if level in present]
    added = [level for level in present if level not in kept] if saved else []
    order = kept + [level for level in present if level not in kept]
    removed = [level for level in saved if level not in present]
    return order, added, removed


def change_text(added, removed):
    parts = []
    if added:
        parts.append("added at the end: " + ", ".join(added))
    if removed:
        parts.append("no longer present: " + ", ".join(removed))
    return "; ".join(parts) if parts else NO_CHANGES


def plan(frame, options):
    """Settings, studies and the level order; every check that needs no fit (the dialog runs it before OK)."""
    chosen = settings(frame, options)
    rows = read_rows(frame, chosen)
    count = len(rows["levels"])
    if count < ma.MIN_STUDIES:
        raise FieldError(ma.ESTIMATE, f"Subgroup meta-analysis needs at least 2 studies with an estimate, a standard "
                                      f"error and a subgroup; {count} found.")
    order, added, removed = resolve_order(rows["levels"], chosen["order"])
    if len(order) < MIN_LEVELS:
        raise FieldError(SUBGROUP, f"{SUBGROUP}: the studies used belong to {len(order)} subgroup; compare at least "
                                   f"{MIN_LEVELS}.")
    if len(order) > MAX_LEVELS:
        raise FieldError(SUBGROUP, f"{SUBGROUP}: the studies used belong to {len(order)} subgroups; the limit is "
                                   f"{MAX_LEVELS}.")
    index = {level: number for number, level in enumerate(order)}
    codes = np.array([index[level] for level in rows["levels"]], dtype=np.intp)
    sizes = np.bincount(codes, minlength=len(order))
    model = chosen["heterogeneity"]
    if model == SEPARATE and (sizes < 2).any():
        single = [order[number] for number in np.flatnonzero(sizes < 2)]
        raise FieldError(HETEROGENEITY, f"{HETEROGENEITY}: separate tau² needs at least 2 studies in every subgroup; "
                                        f"a single study in: {', '.join(single)}. Choose shared tau² or a common "
                                        "effect.")
    if model == SHARED and count - len(order) < 1:
        raise FieldError(HETEROGENEITY, f"{HETEROGENEITY}: shared tau² needs more studies than subgroups "
                                        f"(N − G > 0); there are {count} studies in {len(order)} subgroups.")
    if chosen["graph"] and chosen["shown"] == ALL_STUDIES and count > MAX_DRAWN:
        raise FieldError(STUDIES_SHOWN, f"{STUDIES_SHOWN}: the graph draws up to {MAX_DRAWN:,} studies one by one and "
                                        f"{count:,} are estimated. Choose the largest weights per subgroup or "
                                        "subgroup summaries only; every study stays in the sheets.")
    return {"chosen": chosen, "rows": rows, "order": order, "added": added, "removed": removed, "codes": codes,
            "sizes": sizes}


def check_options(frame, options):
    """Every check before the worker starts (the dialog calls it; the fit itself runs on the worker)."""
    return plan(frame, options)


def singletons(frame, options):
    """Subgroups with exactly one usable study, or None when the recipe cannot be read yet (dialog hints)."""
    try:
        chosen = settings(frame, options)
        rows = read_rows(frame, chosen)
    except FieldError:
        return None
    order, _added, _removed = resolve_order(rows["levels"], chosen["order"])
    counts = {level: 0 for level in order}
    for level in rows["levels"]:
        counts[level] += 1
    return [level for level, number in counts.items() if number == 1]


def levels_found(frame, options):
    """Levels of the usable rows in order of first appearance, or None when the recipe cannot be read yet."""
    try:
        chosen = settings(frame, options)
        return list(dict.fromkeys(read_rows(frame, chosen)["levels"]))
    except FieldError:
        return None


# ----- REML on per-subgroup sums -------------------------------------------------------------------------------------

class _Grouped:
    """Weighted cell means at one τ² (scaled units); ``codes`` give the subgroup of every study."""

    def __init__(self, y, v, codes, groups, tau):
        weight = 1.0 / (v + tau)
        self.total = np.bincount(codes, weights=weight, minlength=groups)
        self.mean = np.bincount(codes, weights=weight * y, minlength=groups) / self.total
        self.residual = y - self.mean[codes]
        self.weight = weight
        self.codes = codes
        self.groups = groups
        self.tau = tau
        self.qe = float(fsum(weight * self.residual ** 2))

    def criterion(self, v):
        return float(fsum(np.log(v + self.tau))) + float(fsum(np.log(self.total))) + self.qe

    def score(self):
        """dC/dτ² = Σ w − Σ_g Σ_{i∈g} w²/W_g − Σ w²r²  (the leverage of study i is wᵢ/W_g)."""
        squares = np.bincount(self.codes, weights=self.weight ** 2, minlength=self.groups)
        return float(fsum(self.weight) - fsum(squares / self.total) - fsum((self.weight * self.residual) ** 2))


def reml(y, v, codes, groups, cancel=None):
    """τ² (scaled units) minimising the REML criterion of the cell-means design, its status and the evidence."""
    zero = _Grouped(y, v, codes, groups, 0.0)
    c_zero, g_zero = zero.criterion(v), zero.score()
    spread = float(np.var(y)) if len(y) > 1 else 0.0
    base = float(np.median(v))
    high = 1e3 * max(spread, base)
    grid = np.concatenate(([0.0], np.geomspace(1e-8 * base, high, GRID_POINTS - 1)))
    scores = np.empty(len(grid))
    scores[0] = g_zero
    for index in range(1, len(grid)):
        ma.check_cancel(cancel)
        scores[index] = _Grouped(y, v, codes, groups, grid[index]).score()
    expansions = 0
    while scores[-1] < 0 and expansions < 8:  # still decreasing at the end: widen the search
        high *= 100.0
        grid = np.append(grid, high)
        scores = np.append(scores, _Grouped(y, v, codes, groups, high).score())
        expansions += 1
    if scores[-1] < 0:
        raise FieldError(HETEROGENEITY, f"{HETEROGENEITY}: the REML estimate of tau² did not converge (the criterion "
                                        "keeps decreasing).")
    candidates, iterations = [], 0
    for index in range(len(grid) - 1):
        if scores[index] < 0 <= scores[index + 1]:
            ma.check_cancel(cancel)
            if scores[index + 1] == 0:
                root = float(grid[index + 1])
            else:
                root, report = optimize.brentq(lambda tau: _Grouped(y, v, codes, groups, tau).score(),
                                               grid[index], grid[index + 1],
                                               xtol=max(grid[index + 1] * 2.0 ** -60, _TINY), rtol=4 * _EPS,
                                               maxiter=500, full_output=True, disp=False)
                if not report.converged:
                    raise FieldError(HETEROGENEITY, f"{HETEROGENEITY}: the REML estimate of tau² did not converge.")
                iterations += int(report.iterations)
            candidates.append(float(root))
    best_tau, best_value = 0.0, c_zero
    for tau in candidates:
        value = _Grouped(y, v, codes, groups, tau).criterion(v)
        if value < best_value:
            best_tau, best_value = tau, value
    return best_tau, (INTERIOR if best_tau > 0 else BOUNDARY), {"iterations": iterations, "grid": len(grid)}


# ----- fit -----------------------------------------------------------------------------------------------------------

def _key(prepared):
    chosen, rows = prepared["chosen"], prepared["rows"]
    digest = sha256()
    for array in (rows["effects"], rows["errors"], rows["rows"], prepared["codes"]):
        digest.update(np.ascontiguousarray(array).tobytes())
    digest.update(json.dumps([rows["labels"], prepared["order"], prepared["added"], prepared["removed"],
                              rows["omitted"], chosen["measure"], chosen["heterogeneity"], chosen["level"],
                              chosen["prediction"], chosen["pairwise"]], default=str).encode("utf-8"))
    return digest.hexdigest()


def _back(value, ratio):
    return ma._back(value, ratio)


def _range_error():
    return FieldError(ma.ESTIMATE, "Estimate: the subgroup result is outside the representable range.")


def fit(prepared, cancel=None):
    """Tables of the subgroup analysis (cached by data and model) and what the forest plot needs."""
    key = _key(prepared)
    if key in _CACHE:
        _CACHE.move_to_end(key)
        return _CACHE[key]
    STATS["fits"] += 1
    chosen, rows = prepared["chosen"], prepared["rows"]
    order, codes, sizes = prepared["order"], prepared["codes"], prepared["sizes"]
    ratio = chosen["measure"] == ma.RATIO
    model, level = chosen["heterogeneity"], chosen["level"]
    groups = len(order)
    count = len(codes)
    scaled = ma._Scaled(rows["effects"], rows["errors"])
    y, v = scaled.effect, scaled.variance
    # τ² per subgroup in scaled units
    status = [FIXED_ZERO] * groups
    if model == COMMON:
        taus = np.zeros(groups)
    elif model == SHARED:
        tau, state, _evidence = reml(y, v, codes, groups, cancel)
        taus, status = np.full(groups, tau), [state] * groups
    else:
        taus = np.zeros(groups)
        for number in range(groups):
            inside = codes == number
            tau, state, _evidence = reml(y[inside], v[inside], np.zeros(int(inside.sum()), dtype=np.intp), 1, cancel)
            taus[number], status[number] = tau, state
    tau_values = np.array([scaled.variance_of(tau) for tau in taus])
    if not np.isfinite(tau_values).all() or ((taus > 0) & (tau_values == 0)).any():
        raise FieldError(ma.SE, "Standard error: the values cannot represent tau² on the analysis scale.")
    weight = 1.0 / (v + taus[codes])
    total = np.bincount(codes, weights=weight, minlength=groups)
    mean = np.bincount(codes, weights=weight * y, minlength=groups) / total
    se = np.sqrt(1.0 / total)
    z = ma._quantile(level)
    # fixed-weight heterogeneity inside each subgroup
    fixed = 1.0 / v
    fixed_total = np.bincount(codes, weights=fixed, minlength=groups)
    fixed_mean = np.bincount(codes, weights=fixed * y, minlength=groups) / fixed_total
    q_group = np.bincount(codes, weights=fixed * (y - fixed_mean[codes]) ** 2, minlength=groups)
    ma.check_cancel(cancel)

    summary = []
    for number, name in enumerate(order):
        m = int(sizes[number])
        estimate = scaled.value(mean[number])
        spread = scaled.spread(se[number])
        lower, upper = scaled.value(mean[number] - z * se[number]), scaled.value(mean[number] + z * se[number])
        q, df = float(q_group[number]), m - 1
        record = {"Subgroup": name, "Studies": m, "Estimate": _back(estimate, ratio), "SE (model scale)": spread,
                  "Lower": _back(lower, ratio), "Upper": _back(upper, ratio), "Tau²": float(tau_values[number]),
                  "Tau² status": status[number], "Q (tau² = 0)": q, "Q df": df,
                  "Q p": float(stats.chi2.sf(q, df)) if df > 0 else np.nan,
                  "I² (%)": (100.0 * max(0.0, 1.0 - df / q) if q > 0 else 0.0) if df > 0 else np.nan,
                  "Prediction lower": np.nan, "Prediction upper": np.nan, "Prediction status": PI_NOT_REQUESTED}
        if chosen["prediction"]:
            if model == COMMON:
                record["Prediction status"] = PI_COMMON
            elif m < 3:
                record["Prediction status"] = PI_FEW
            else:
                width = ma._quantile(level, m - 2) * np.sqrt(taus[number] + se[number] ** 2)
                record["Prediction lower"] = _back(scaled.value(mean[number] - width), ratio)
                record["Prediction upper"] = _back(scaled.value(mean[number] + width), ratio)
                record["Prediction status"] = PI_DONE
        shown = [record[name] for name in ("Estimate", "SE (model scale)", "Lower", "Upper", "Tau²")]
        if record["Prediction status"] == PI_DONE:
            shown += [record["Prediction lower"], record["Prediction upper"]]
        if not np.isfinite(shown).all() or not spread > 0 or (ratio and not all(
                0 < record[name] < np.inf for name in ("Estimate", "Lower", "Upper"))):
            raise _range_error()
        summary.append(record)
    summary = pd.DataFrame(summary, columns=SUMMARY_COLUMNS)

    # between-subgroup Wald test (scale-free: weights and means in scaled units)
    pooled = fsum(total * mean) / fsum(total)
    q_between = float(fsum(total * (mean - pooled) ** 2))
    q_residual = float(fsum(q_group))
    residual_df = count - groups
    inference = PLUG_IN if model == SEPARATE else WALD
    differences = pd.DataFrame([
        {"Test": BETWEEN, "Statistic": q_between, "df": groups - 1,
         "p": float(stats.chi2.sf(q_between, groups - 1)), "Weights": MODEL_WEIGHTS, "Inference": inference},
        {"Test": RESIDUAL, "Statistic": q_residual, "df": residual_df,
         "p": float(stats.chi2.sf(q_residual, residual_df)) if residual_df > 0 else np.nan,
         "Weights": FIXED_WEIGHTS, "Inference": COCHRAN}], columns=DIFFERENCE_COLUMNS)
    if not np.isfinite([q_between, q_residual]).all():
        raise _range_error()

    shared_tau = float(tau_values[0]) if model != SEPARATE else np.nan
    heterogeneity = pd.DataFrame([{
        "Studies": count, "Subgroups": groups, "Omitted rows": len(rows["omitted"]),
        "Measure": chosen["measure"], "Model scale": LOG_SCALE if ratio else ma.DIFFERENCE,
        "Heterogeneity model": model, "Inference": inference, "Confidence level (%)": level,
        "Tau²": shared_tau, "Tau² status": status[0] if model != SEPARATE else "",
        "Residual df": residual_df,
        "Level changes": change_text(prepared["added"], prepared["removed"])}], columns=MODEL_COLUMNS)

    # studies, grouped in the subgroup order, sheet order inside each subgroup
    with np.errstate(over="ignore", under="ignore"):
        study_lower = rows["effects"] - z * rows["errors"]
        study_upper = rows["effects"] + z * rows["errors"]
        if ratio:
            study_lower, study_upper = np.exp(study_lower), np.exp(study_upper)
    bad = ~(np.isfinite(study_lower) & np.isfinite(study_upper))
    if ratio:
        bad |= ~((study_lower > 0) & (study_upper < np.inf))
    if bad.any():
        row = int(rows["rows"][np.flatnonzero(bad)[0]])
        raise FieldError(ma.SE, f"Standard error: source row {row} gives an interval outside the representable range.")
    share = weight / total[codes] * 100.0
    arrangement = np.lexsort((rows["rows"], codes))
    studies = pd.DataFrame({
        "Subgroup": [order[code] for code in codes[arrangement]],
        "Study": [rows["labels"][position] for position in arrangement],
        "Source row": rows["rows"][arrangement].astype(int), "Estimate": rows["values"][arrangement],
        "Standard error": rows["errors"][arrangement], "Lower": study_lower[arrangement],
        "Upper": study_upper[arrangement], "Weight in subgroup (%)": share[arrangement]}, columns=STUDY_COLUMNS)
    omitted = pd.DataFrame([{"Source row": row, "Study": label, "Subgroup": group, "Cause": cause}
                            for row, label, group, cause in rows["omitted"]], columns=OMITTED_COLUMNS)
    if not len(omitted):
        omitted = omitted.astype({"Source row": int})

    tables = {STUDIES_SHEET: studies, OMITTED_SHEET: omitted, SUMMARY_SHEET: summary, MODEL_SHEET: heterogeneity,
              DIFFERENCES_SHEET: differences}
    if chosen["pairwise"]:
        tables[PAIRS_SHEET] = _pairs(order, mean, total, scaled, ratio, z)
    result = {"tables": tables, "codes": codes, "weights": share, "order": order, "sizes": sizes,
              "summary": summary, "ratio": ratio, "model": model, "level": level}
    _CACHE[key] = result
    while len(_CACHE) > _CACHE_SIZE:
        _CACHE.popitem(last=False)
    return result


def _pairs(order, mean, total, scaled, ratio, z):
    records = []
    for first, second in combinations(range(len(order)), 2):
        difference = mean[first] - mean[second]
        se = np.sqrt(1.0 / total[first] + 1.0 / total[second])
        statistic = float(difference / se)
        estimate = scaled.spread(difference)
        spread = scaled.spread(se)
        lower, upper = scaled.spread(difference - z * se), scaled.spread(difference + z * se)
        records.append({"Subgroup 1": order[first], "Subgroup 2": order[second],
                        "Contrast": RATIO_CONTRAST if ratio else DIFFERENCE_CONTRAST,
                        "Estimate": _back(estimate, ratio), "SE (model scale)": spread,
                        "Lower": _back(lower, ratio), "Upper": _back(upper, ratio), "z": statistic,
                        "p": float(2.0 * stats.norm.sf(abs(statistic))), "Holm p": np.nan,
                        "Comparisons": len(order) * (len(order) - 1) // 2})
        values = [records[-1][name] for name in ("Estimate", "SE (model scale)", "Lower", "Upper", "z")]
        if not np.isfinite(values).all() or (ratio and not 0 < records[-1]["Lower"] <= records[-1]["Upper"] < np.inf):
            raise _range_error()
    adjusted = holm([record["p"] for record in records])
    for record, p in zip(records, adjusted, strict=True):
        record["Holm p"] = float(p)
    return pd.DataFrame(records, columns=PAIR_COLUMNS)


# ----- analysis ------------------------------------------------------------------------------------------------------

def meta_subgroups(frame, options, *, cancel=None):
    prepared = plan(frame, options)
    fitted = fit(prepared, cancel)
    ma.check_cancel(cancel)
    tables = {name: table.copy() for name, table in fitted["tables"].items()}
    figure = _figure(prepared, fitted) if prepared["chosen"]["graph"] else None
    ma.check_cancel(cancel)
    return Result(tables, figure)


# ----- figure --------------------------------------------------------------------------------------------------------

def _drawn(prepared, fitted):
    """Per subgroup, the table rows of the studies drawn, in the chosen order."""
    chosen = prepared["chosen"]
    studies = fitted["tables"][STUDIES_SHEET]
    subgroup = studies["Subgroup"].to_numpy(object)
    weight = studies["Weight in subgroup (%)"].to_numpy(float)
    estimate = studies["Estimate"].to_numpy(float)
    rows = studies["Source row"].to_numpy(int)
    drawn = []
    for name in fitted["order"]:
        index = np.flatnonzero(subgroup == name)
        if chosen["shown"] == SUMMARIES:
            index = index[:0]
        elif chosen["shown"] == LARGEST:
            ranked = index[np.lexsort((rows[index], -weight[index]))]
            index = np.sort(ranked[: chosen["per_group"]])
        if chosen["study_order"] == ASCENDING:
            index = index[np.lexsort((rows[index], estimate[index]))]
        elif chosen["study_order"] == DESCENDING:
            index = index[np.lexsort((rows[index], -estimate[index]))]
        elif chosen["study_order"] == BY_WEIGHT:
            index = index[np.lexsort((rows[index], -weight[index]))]
        drawn.append(index)
    return drawn


def _count(value):
    """A count with the group separator of the active language (1,000 or 1.000)."""
    text = f"{int(value):,}"
    return text.replace(",", ".") if tr("metasub.graph.thousands") == "." else text


def _figure(prepared, fitted):
    ratio, level = fitted["ratio"], fitted["level"]
    studies = fitted["tables"][STUDIES_SHEET]
    summary = fitted["summary"]
    drawn = _drawn(prepared, fitted)
    estimated = len(studies)
    shown = sum(len(index) for index in drawn)
    lower_all, upper_all = studies["Lower"].to_numpy(float), studies["Upper"].to_numpy(float)
    estimate_all = studies["Estimate"].to_numpy(float)
    weight_all = studies["Weight in subgroup (%)"].to_numpy(float)
    labels_all = studies["Study"].astype(str).to_numpy(object)
    color = COLORS[0]
    reference = 1.0 if ratio else 0.0
    figure, axes = _plot(tr("metasub.graph.title"), tr("metasub.graph.x_ratio" if ratio else "metasub.graph.x_difference"), "")
    ticks, labels, bold = [], [], []
    position = 0.0
    spans = [reference]
    handles = {}
    parts = {"diamonds": [], "predictions": [], "intervals": [], "points": [], "headers": []}
    for number, (name, index) in enumerate(zip(fitted["order"], drawn, strict=True)):
        record = summary.iloc[number]
        k = int(record["Studies"])
        header = (tr("metasub.graph.header", name=name, k=_count(k)) if len(index) == k else
                  tr("metasub.graph.header_drawn", name=name, k=_count(k), drawn=_count(len(index))))
        ticks.append(position)
        labels.append(header)
        bold.append(True)
        parts["headers"].append(position)
        position += 1.0
        if len(index):
            y = position + np.arange(len(index), dtype=float)
            intervals = axes.hlines(y, lower_all[index], upper_all[index], color=color, linewidth=1.5, zorder=2,
                                    label="_study intervals")
            intervals.set_gid(GID_INTERVALS.format(number=number + 1))
            for values in (lower_all[index], upper_all[index]):
                axes.plot(values, y, linestyle="none", marker="|", markersize=9, markeredgewidth=1.4, color=color,
                          zorder=2, label="_caps")
            points = axes.scatter(estimate_all[index], y, s=MAX_SQUARE_AREA * weight_all[index] / 100.0 + 6.0,
                                  marker="s", color=color, edgecolors="white", linewidths=.5, zorder=3,
                                  label=tr("metasub.graph.study"))
            points.set_gid(GID_POINTS.format(number=number + 1))
            handles.setdefault("study", points)
            parts["intervals"].append(intervals)
            parts["points"].append(points)
            ticks.extend(y)
            labels.extend(labels_all[index])
            bold.extend([False] * len(index))
            spans.extend([*lower_all[index], *upper_all[index]])
            position += len(index)
        pooled_y, half = position + .1, .34
        estimate, lower, upper = (float(record[name]) for name in ("Estimate", "Lower", "Upper"))
        diamond = Polygon([(lower, pooled_y), (estimate, pooled_y - half), (upper, pooled_y),
                           (estimate, pooled_y + half)], closed=True, facecolor=POOLED_COLOR, edgecolor=POOLED_COLOR,
                          linewidth=1., zorder=4, label=tr("metasub.graph.diamond", level=f"{level:g}"))
        diamond.set_gid(GID_DIAMOND.format(number=number + 1))
        axes.add_patch(diamond)
        handles.setdefault("diamond", diamond)
        parts["diamonds"].append(diamond)
        ticks.append(pooled_y)
        labels.append(tr("metasub.graph.estimate_row", name=name))
        bold.append(False)
        spans.extend([lower, upper])
        position = pooled_y + 1.0
        if record["Prediction status"] == PI_DONE:
            low, high = float(record["Prediction lower"]), float(record["Prediction upper"])
            line = axes.plot([low, high], [position, position], color=PREDICTION_COLOR, linewidth=2.2,
                             linestyle=(0, (5, 2)), solid_capstyle="butt", zorder=3,
                             label=tr("metasub.graph.prediction", level=f"{level:g}"))[0]
            line.set_gid(GID_PREDICTION.format(number=number + 1))
            handles.setdefault("prediction", line)
            parts["predictions"].append(line)
            ticks.append(position)
            labels.append(tr("metasub.graph.prediction_row", name=name))
            bold.append(False)
            spans.extend([low, high])
            position += 1.0
        position += .6  # gap before the next subgroup
    null = axes.axvline(reference, color="#5f6b76", linestyle="--", linewidth=1.1, zorder=1,
                        label=tr("metasub.graph.null", value=f"{reference:g}"))
    null.set_gid(GID_REFERENCE)
    handles["reference"] = null
    rows_drawn = len(ticks)
    per_row = .36 if rows_drawn <= 40 else max(.16, 14.4 / rows_drawn)
    figure.set_size_inches(8.5, max(3.9, 2.6 + per_row * rows_drawn))
    axes.set_yticks(ticks, labels)
    size = 9 if rows_drawn <= 40 else max(5., 9 - (rows_drawn - 40) / 40)
    for label, heading in zip(axes.get_yticklabels(), bold, strict=True):
        label.set_parse_math(False)
        label.set_fontsize(size)
        if heading:
            label.set_fontweight("bold")
            label.set_color(HEADER_COLOR)
    for text in (axes.title, axes.xaxis.label):
        text.set_parse_math(False)
    axes.set_ylim(position - .4, -.8)
    axes.spines["left"].set_visible(False)
    axes.tick_params(axis="y", length=0)
    low, high = min(spans), max(spans)
    if ratio:
        decades = np.log10(high) - np.log10(low)
        pad = decades * .06 or .3
        axes.set_xscale("log", base=10)
        # 1-2-5 ticks over a few decades; over a wide range one tick per decade (thinned by the locator)
        axes.xaxis.set_major_locator(LogLocator(base=10, subs=(1., 2., 5.)) if decades <= 4
                                     else LogLocator(base=10, numticks=9))
        axes.xaxis.set_minor_locator(NullLocator())
        axes.xaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{value:g}"))
        axes.set_xlim(10 ** (np.log10(low) - pad), 10 ** (np.log10(high) + pad))
    else:
        pad = (high - low) * .06 or max(abs(high), 1.) * .1
        axes.set_xlim(low - pad, high + pad)
    order = [handles[name] for name in ("study", "diamond", "prediction", "reference") if name in handles]
    # below the x axis label, so that the legend never covers a study or a diamond
    below = axes.transAxes + ScaledTranslation(0, -.55, figure.dpi_scale_trans)
    legend = axes.legend(handles=order, loc="upper center", bbox_to_anchor=(.5, 0.), bbox_transform=below,
                         ncols=2, frameon=False, fontsize=8.5, title_fontsize=8.5,
                         title=tr("metasub.graph.drawn", shown=_count(shown), estimated=_count(estimated)))
    for text in (*legend.get_texts(), legend.get_title()):
        text.set_parse_math(False)
    axes._tramastat_meta_subgroups = {**parts, "reference": null, "drawn": shown, "estimated": estimated}
    axes._tramastat_numeric_axes = ("x",)
    axes._tramastat_categorical_axes = ("y",)
    return figure


__all__ = ["meta_subgroups", "check_options", "plan", "fit", "reml", "active", "settings", "read_rows",
           "resolve_order", "singletons", "levels_found", "clear_cache"]
