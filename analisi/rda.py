"""Regularized discriminant analysis: a model between the quadratic (``a = 0, b = 0``) and the linear one (``a = 1,
b = 0``), with an optional choice of ``a`` and ``b`` on the folds held by a worksheet column.

Model. With the sample mean ``mu_g`` and covariance ``S_g`` of a class (divisor ``n_g - 1``), in worksheet units::

    Sp = sum_g (n_g - 1) S_g / (N - G)      M_g = (1 - a) S_g + a Sp      C_g = (1 - b) M_g + b tr(M_g) / p I
    score_g(x) = log(prior_g) - [log det C_g + (x - mu_g)' C_g^-1 (x - mu_g)] / 2

Rows, classes, folds, priors and new cases are those of ``lda``, without its rank requirements: a class needs two rows.

Numbers. No covariance is inverted and no matrix is subtracted from another. The centred rows of a class, divided by
``sqrt(n_g - 1)``, are reduced once by QR to a triangle ``A_g`` with ``A_g'A_g = S_g``; the same from the stacked
triangles gives ``Sp``. ``C_g`` is factored by QR of ``[sqrt((1-b)(1-a)) A_g; sqrt((1-b)a) Ap; sqrt(b tr(M_g)/p) I]``, its
columns scaled to unit length for the factorization only. Scores come from triangular solves, probabilities and
log-loss from the differences of the scores (``log1p`` of the other classes' sum), without clipping. With ``a = 1`` the
classes share one factor and the common quadratic term cancels exactly, as in ``lda``.

Refusals. ``C_g`` is taken as positive definite when the smallest singular value of its scaled factor is above 1e-7
(more when the values are so large that their own rounding is coarser), the limit of ``lda``. Nothing is added to a
matrix that fails: the class, and the fold if there is one, are named.

Automatic choice. Every pair of ``SHARES x SPHERES`` is estimated on every training fold; the loss is the mean over the
rows, and the first pair within 1e-12 of the lowest wins. A pair that fails in one fold is excluded with the reason.
The new cases are read only after the choice.

Reuse. ``STATS`` counts the work: ``samples`` training samples summarized (means and triangles), ``factors`` candidate
models factored on one of them, ``candidates`` pairs scored on the folds. Priors reuse samples and factors; the new
cases, the language, the theme and the exports reuse everything.
"""
from collections import OrderedDict
from dataclasses import dataclass
import hashlib
import threading

import numpy as np
import pandas as pd
from scipy.linalg import solve_triangular

from . import lda
from . import ridge_regression as ridge
from .data import decimal_comma
from .field_error import FieldError
from .rda_text import EN
from .reporting import Result

METHOD = "Regularized discriminant analysis"
SHARE, SPHERE, AUTOMATIC = "Covariance sharing a", "Spherical shrinkage b", "Automatic selection"
DEFAULTS = {**lda.DEFAULTS, SHARE: 0.5, SPHERE: 0.1, AUTOMATIC: False}
OPTIONS = {**lda.OPTIONS, SHARE: 0.5, SPHERE: 0.1, AUTOMATIC: False}
SHARES, SPHERES = (0.0, 0.5, 1.0), (0.0, 0.1, 0.5, 1.0)
GRID = tuple((a, b) for a in SHARES for b in SPHERES)

COVARIANCE, CANDIDATES = "Effective covariance matrices", "Candidate parameters"
LOSS = LOSS_ITEM = "Out-of-fold log-loss"
CHOICE_LOSS_ITEM = "Out-of-fold log-loss used for the choice"
CHOICE_ITEM, SHARE_ITEM, SPHERE_ITEM = "Parameter choice", SHARE, SPHERE
COMPARED_ITEM, FAILED_ITEM = "Candidates compared", "Candidates not estimable"
CHOSEN, VALID, FAILED = "Selected", "Valid", "Not estimable"
FIXED, LOWEST, NO_CHOICE = "Fixed", "Lowest out-of-fold log-loss", "None can be estimated"

STATS = {"samples": 0, "factors": 0, "candidates": 0}
BLOCK_ROWS = 8192          # rows scored between two checks of the cancel flag
_SAMPLES, _MODELS, _CHOICES = OrderedDict(), OrderedDict(), OrderedDict()
_LIMITS = ((_SAMPLES, 64), (_MODELS, 256), (_CHOICES, 32))
_LOCK = threading.Lock()


def clear_cache():
    with _LOCK:
        for cache, _ in _LIMITS:
            cache.clear()


def _cached(cache, key, counter, compute):
    with _LOCK:
        if key in cache:
            cache.move_to_end(key)
            return cache[key]
    found = compute()
    with _LOCK:
        STATS[counter] += 1
        cache[key] = found
        limit, = (limit for store, limit in _LIMITS if store is cache)
        while len(cache) > limit:
            cache.popitem(last=False)
    return found


def message(key, **values):
    return EN["rda.error." + key].format(**values)


def _note(key, **values):
    return EN["rda.note." + key].format(**values)


def _fail(field, key, **values):
    raise FieldError(field, message(key, **values))


# ----- recipe --------------------------------------------------------------------------------------------------------

def parameter(value):
    """``a`` or ``b`` as a float from 0 to 1, or None. Text accepts the decimal comma."""
    if isinstance(value, (bool, np.bool_)):
        return None
    if isinstance(value, str):
        try:
            value = float(decimal_comma(value.strip()))
        except (TypeError, ValueError, OverflowError):
            return None
    number = ridge._finite(value)
    return number + 0.0 if number is not None and 0 <= number <= 1 else None  # + 0.0: no negative zero


def read_parameters(options):
    """(automatic, a, b) of a recipe whose other fields have been read; ``a`` and ``b`` are None when automatic."""
    automatic = options.get(AUTOMATIC, DEFAULTS[AUTOMATIC])
    if automatic not in (None, False, True):
        _fail(AUTOMATIC, "automatic_flag", value=str(automatic))
    if automatic:
        if not options.get(lda.VALIDATE):
            _fail(AUTOMATIC, "automatic_folds")
        return True, None, None
    found = []
    for field, name in ((SHARE, "a"), (SPHERE, "b")):
        value = options.get(field, DEFAULTS[field])
        found.append(parameter(value))
        if found[-1] is None:
            _fail(field, "parameter", name=name, value=value if isinstance(value, str) else ridge._shown(value))
    return False, *found


# ----- one training sample -------------------------------------------------------------------------------------------

class Refused(Exception):
    """Why a class has no usable covariance: a key of ``rda.error.`` and its values, still without class and fold."""

    def __init__(self, key, label=None, **values):
        super().__init__(key)
        self.key, self.label, self.values = key, label, values

    def text(self, fold=None):
        problem = message(self.key, **self.values)
        if self.label is None:
            return problem if fold is None else message("fold_only", fold=fold, problem=problem)
        if fold is None:
            return message("class", label=self.label, problem=problem)
        return message("fold", fold=fold, label=self.label, problem=problem)


@dataclass(frozen=True)
class Sample:
    """Means and covariances of a set of rows, in the units ``z = x / 2^power - centre``. It holds no row."""
    key: tuple
    sizes: np.ndarray
    power: np.ndarray        # one exponent per predictor
    centre: np.ndarray
    means: np.ndarray        # G x p, from the centre
    largest: np.ndarray      # G x p, largest |x| / 2^power of the class: the scale of its rounding
    triangles: tuple         # A_g, with A_g'A_g the covariance of class g
    pooled: np.ndarray       # the same for the pooled covariance
    covariances: np.ndarray  # G x p x p, from the cross products
    common: np.ndarray       # p x p, pooled


def _triangle(rows, cancel):
    found = None
    for start in range(0, len(rows), lda.BLOCK_ROWS):
        lda._cancelled(cancel)
        block = rows[start:start + lda.BLOCK_ROWS]
        found = np.linalg.qr(block if found is None else np.vstack([found, block]), mode="r")
    return found


def summarize(x, codes, count, key=(), cancel=None):
    """The moments of every class with at least two rows each (no cache)."""
    p = x.shape[1]
    power = np.frexp(np.abs(x).max(axis=0))[1]
    centre = np.ldexp(x, -power).mean(axis=0)
    sizes = np.bincount(codes, minlength=count)
    means, largest, covariances = np.zeros((count, p)), np.empty((count, p)), np.empty((count, p, p))
    triangles = []
    for g in range(count):
        lda._cancelled(cancel)
        z = np.ldexp(x[codes == g], -power)
        largest[g] = np.abs(z).max(axis=0)
        z -= centre
        constant = z.min(axis=0) == z.max(axis=0)
        first = z[0].copy()
        for _ in range(2):  # the second pass takes back the rounding of the first
            step = z.mean(axis=0)
            z -= step
            means[g] += step
        z[:, constant], means[g, constant] = 0.0, first[constant]
        covariances[g] = z.T @ z / (sizes[g] - 1)
        z /= np.sqrt(sizes[g] - 1)
        triangles.append(_triangle(z, cancel))
    freedom = sizes - 1
    share = freedom / freedom.sum()
    pooled = np.linalg.qr(np.vstack([np.sqrt(part) * triangle for part, triangle in zip(share, triangles)]), mode="r")
    return Sample(key, sizes, power, centre, means, largest, tuple(triangles), pooled, covariances,
                  np.tensordot(share, covariances, axes=1))


def _sample(x, codes, count, cancel):
    digest = hashlib.sha256()
    digest.update(np.ascontiguousarray(x))
    digest.update(np.ascontiguousarray(codes))
    key = (digest.digest(), x.shape, count)
    return _cached(_SAMPLES, key, "samples", lambda: summarize(x, codes, count, key, cancel))


# ----- one model -----------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Factor:
    """``C = T'T`` of one class, with ``T = triangle * scale * 2^power`` column by column, in worksheet units."""
    power: np.ndarray
    scale: np.ndarray
    triangle: np.ndarray
    half_logdet: float
    matrix: np.ndarray       # C itself, from the cross products: what the table shows

    def whiten(self, z, power):
        """Rows in units of ``2^power`` to units where C is the identity."""
        return solve_triangular(self.triangle, (np.ldexp(z, power - self.power) / self.scale).T, trans="T",
                                check_finite=False).T


def _factor(sample, g, a, b, names):
    """The factor of ``C_g``; raises ``Refused`` when it is not positive definite in double precision."""
    p, power = len(names), sample.power
    parts = [(weight, matrix, triangle) for weight, matrix, triangle in
             ((1 - a, sample.covariances[g], sample.triangles[g]), (a, sample.common, sample.pooled)) if weight > 0]
    mixed = sum(weight * matrix for weight, matrix, _ in parts)
    with np.errstate(over="ignore", under="ignore", invalid="ignore"):
        matrix = (1 - b) * np.ldexp(np.ldexp(mixed, power[:, None]), power)
        ridge_term = b * float(np.ldexp(mixed.diagonal(), 2 * power).sum() / p)
        matrix[np.diag_indices(p)] += ridge_term
    largest = sample.largest[g] if a == 0 else sample.largest.max(axis=0)
    spread = np.sqrt(mixed.diagonal())
    if not (spread > lda.ROUNDING * largest).any():
        lonely = a == 0 and (np.sqrt(sample.common.diagonal()) > lda.ROUNDING * sample.largest.max(axis=0)).any()
        raise Refused("null_class" if lonely else "null")
    # A predictor with no variance of its own is usable only through the spherical term.
    if b == 0:
        for name, size, scale in zip(names, spread, lda.ROUNDING * largest):
            if not size > scale:
                raise Refused("constant", name=name)
    if not (np.isfinite(matrix).all() and (matrix.diagonal() > 0).all()):
        raise Refused("extreme")
    side = np.sqrt(ridge_term)
    units = np.frexp(np.sqrt(matrix.diagonal()))[1]
    stack = [np.ldexp(np.sqrt((1 - b) * weight) * triangle, power - units) for weight, _, triangle in parts if b < 1]
    if side > 0:
        stack.append(np.diag(np.ldexp(side, -units)))
    rows = np.vstack(stack)
    if len(rows) < p:
        rows = np.vstack([rows, np.zeros((p - len(rows), p))])
    scale = np.linalg.norm(rows, axis=0)
    triangle = np.linalg.qr(rows / scale, mode="r")
    tolerance = max(lda.RANK_TOLERANCE, lda.ROUNDING * float((np.ldexp(largest, power - units) / scale).sum()))
    found = lda._dependence(triangle, names, tolerance)
    if found is not None:
        raise Refused("collinear", name=found[0], others=", ".join(found[1]))
    half = float(np.sum(np.log(np.abs(triangle.diagonal())) + np.log(scale) + units * np.log(2.0)))
    return Factor(units, scale, triangle, half, matrix)


@dataclass(frozen=True)
class Model:
    """The factors of every class on one training sample. Priors are not part of it: see ``_classifier``."""
    sample: Sample
    a: float
    b: float
    factors: tuple           # one per class, or the same one repeated when a = 1


def _model(sample, a, b, names, classes, cancel):
    def compute():
        found = []
        for g, label in enumerate(classes):
            lda._cancelled(cancel)
            if a == 1 and found:  # the classes share the covariance
                found.append(found[0])
                continue
            try:
                found.append(_factor(sample, g, a, b, names))
            except Refused as refused:
                refused.label = None if refused.key == "null" else label
                raise
            except np.linalg.LinAlgError:
                raise Refused("extreme", label) from None
        return Model(sample, a, b, tuple(found))
    return _cached(_MODELS, (sample.key, a, b), "factors", compute)


@dataclass(frozen=True)
class Classifier:
    model: Model
    priors: np.ndarray

    def scores(self, x, cancel=None):
        """(log-probabilities, predicted class). A row with a score that cannot be represented is all nan."""
        sample, factors = self.model.sample, self.model.factors
        out, best = np.empty((len(x), len(factors))), np.zeros(len(x), dtype=np.int64)
        constant = np.log(self.priors) - np.array([factor.half_logdet for factor in factors])
        shared = self.model.a == 1
        if shared:
            whitened = factors[0].whiten(sample.means, sample.power)
            origin = self.priors @ whitened
            offsets = whitened - origin
            constant = np.log(self.priors) - (offsets ** 2).sum(axis=1) / 2
        for start in range(0, len(x), BLOCK_ROWS):
            lda._cancelled(cancel)
            rows = slice(start, start + BLOCK_ROWS)
            with np.errstate(over="ignore", under="ignore", invalid="ignore"):
                z = np.ldexp(x[rows], -sample.power) - sample.centre
                if shared:
                    scores = constant + (factors[0].whiten(z, sample.power) - origin) @ offsets.T
                else:
                    scores = np.empty((len(z), len(factors)))
                    for g, factor in enumerate(factors):
                        y = factor.whiten(z - sample.means[g], sample.power)
                        scores[:, g] = constant[g] - np.einsum("ij,ij->i", y, y) / 2
                scores[~np.isfinite(scores).all(axis=1)] = np.nan
                top = scores.argmax(axis=1)
                line = np.arange(len(z))
                scores -= scores[line, top][:, None]
                best[rows] = np.argmax(scores >= -lda.TIE_TOLERANCE, axis=1)
                others = np.exp(scores)
                others[line, top] = 0.0
                out[rows] = scores - np.log1p(others.sum(axis=1))[:, None]
        return out, best

    def classify(self, x, cancel=None):
        """(probabilities, predicted class), what ``lda`` asks of a model for the new cases."""
        found, best = self.scores(x, cancel)
        with np.errstate(under="ignore"):
            return np.exp(found, out=found), best

    @staticmethod
    def project(x):
        return x


def _classifier(model, choice):
    sizes = model.sample.sizes
    return Classifier(model, sizes / sizes.sum() if choice == lda.EMPIRICAL
                      else np.full(len(sizes), 1.0 / len(sizes)))


# ----- folds ---------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Pair:
    a: float
    b: float
    loss: float              # nan when the pair is not estimable in every fold
    reason: str


def _short_fold(prepared):
    """Why the partition leaves a class with too few rows, or None: no pair can be estimated then."""
    folds, count = prepared.folds, len(prepared.classes)
    for index, label in enumerate(folds.labels):
        sizes = np.bincount(prepared.codes[folds.codes != index], minlength=count)
        for name, size in zip(prepared.classes, sizes):
            if size < lda.MIN_CLASS_ROWS:
                return lda.message("fold_class_rows", fold=label, label=name, needed=lda.MIN_CLASS_ROWS,
                                   count=int(size))
    return None


def _validate(prepared, a, b, cancel, keep=True):
    """Every used row scored by the model of the other folds: (mean log-loss, classification or None). Raises a
    ``FieldError`` on the fold column when one fold cannot be estimated."""
    folds, x, codes = prepared.folds, prepared.x, prepared.codes
    names, classes = prepared.recipe.predictors, prepared.classes
    losses, best = np.empty(len(x)), np.empty(len(x), dtype=np.int64)
    table = np.empty((len(x), len(classes))) if keep else None
    for index, label in enumerate(folds.labels):
        lda._cancelled(cancel)
        test = folds.codes == index
        sample = _sample(x[~test], codes[~test], len(classes), cancel)
        try:
            model = _model(sample, a, b, names, classes, cancel)
        except Refused as refused:
            raise FieldError(lda.FOLD, refused.text(label)) from None
        found, best[test] = _classifier(model, prepared.recipe.priors).scores(x[test], cancel)
        losses[test] = -found[np.arange(len(found)), codes[test]]
        if not np.isfinite(losses[test]).all():
            _fail(lda.FOLD, "scores", fold=label)
        if keep:
            with np.errstate(under="ignore"):
                table[test] = np.exp(found)
    return float(losses.mean()), lda._classification(codes, len(classes), table, best) if keep else None


def _compare(prepared, cancel):
    """The twelve pairs on the same folds and the same rows (cached)."""
    folds, recipe = prepared.folds, prepared.recipe
    digest = hashlib.sha256()
    for part in (prepared.x, prepared.codes, folds.codes):
        digest.update(np.ascontiguousarray(part))
    key = (digest.digest(), prepared.x.shape, tuple(prepared.classes), tuple(folds.labels), tuple(recipe.predictors),
           recipe.priors)
    with _LOCK:
        if key in _CHOICES:
            _CHOICES.move_to_end(key)
            return _CHOICES[key]
    short, pairs = _short_fold(prepared), []
    for a, b in GRID:
        lda._cancelled(cancel)
        loss, reason = np.nan, short
        if short is None:
            try:
                loss, reason = _validate(prepared, a, b, cancel, keep=False)[0], ""
            except FieldError as error:
                reason = str(error)
            with _LOCK:
                STATS["candidates"] += 1
        pairs.append(Pair(a, b, loss, reason))
    with _LOCK:
        _CHOICES[key] = tuple(pairs)
        while len(_CHOICES) > 32:
            _CHOICES.popitem(last=False)
    return tuple(pairs)


def choose(pairs):
    """The position of the first pair within 1e-12 of the lowest loss, or None when none is estimable."""
    losses = np.array([pair.loss for pair in pairs])
    if np.isnan(losses).all():
        return None
    return int(np.argmax(losses <= np.nanmin(losses) + lda.TIE_TOLERANCE))


# ----- tables --------------------------------------------------------------------------------------------------------

def _pairs_table(pairs, chosen):
    return lda._index(pd.DataFrame({
        "Candidate": np.arange(1, len(pairs) + 1), "a": [pair.a for pair in pairs], "b": [pair.b for pair in pairs],
        LOSS: [pair.loss for pair in pairs],
        "Status": [FAILED if pair.reason else CHOSEN if index == chosen else VALID for index, pair in enumerate(pairs)],
        "Reason": [pair.reason for pair in pairs]}))


def _model_tables(prepared, classifier):
    names, classes, model = prepared.recipe.predictors, prepared.classes, classifier.model
    sample = model.sample
    with np.errstate(over="ignore", under="ignore"):
        means = np.ldexp(sample.centre + sample.means, sample.power)
    matrices = np.concatenate([factor.matrix for factor in model.factors])
    return {
        lda.CLASSES: lda._index(pd.DataFrame({"Class": classes, "Rows used": sample.sizes, "Prior": classifier.priors,
                                              "Degrees of freedom": sample.sizes - 1})),
        lda.MEANS: lda._index(pd.DataFrame({"Predictor": names, **{lda.mean_column(label): means[index]
                                                                  for index, label in enumerate(classes)}})),
        COVARIANCE: lda._index(pd.DataFrame({
            "Class": np.repeat(np.array(classes, dtype=object), len(names)), "Predictor": names * len(classes),
            **{lda.covariance_column(name): matrices[:, index] for index, name in enumerate(names)}})),
    }


def _summary(prepared, pairs, chosen, fitted, loss, external, unavailable):
    """``fitted`` is (a, b, apparent, cross) or None when there is no model."""
    recipe, listed = prepared.recipe, prepared.listed
    count = {word: int(((prepared.status == word) & listed).sum())
             for word in (lda.INCOMPLETE, lda.INVALID, lda.EXCLUDED)}
    rows = [("Class column", recipe.target), ("Predictors", ", ".join(recipe.predictors)),
            ("Classes", len(prepared.classes))]
    if prepared.lost:
        rows.append(("Classes without usable rows", ", ".join(prepared.lost)))
    rows += [("Prior probabilities", recipe.priors), ("Rows used", len(prepared.x)),
             ("Rows discarded", sum(count.values())), ("Rows incomplete", count[lda.INCOMPLETE]),
             ("Rows with invalid values", count[lda.INVALID]), ("Rows excluded", count[lda.EXCLUDED]),
             (CHOICE_ITEM, FIXED if pairs is None else NO_CHOICE if chosen is None else LOWEST)]
    if pairs is not None:
        rows += [(COMPARED_ITEM, len(pairs)), (FAILED_ITEM, sum(bool(pair.reason) for pair in pairs))]
    parameters = fitted[:2] if fitted else (pairs[chosen].a, pairs[chosen].b) if chosen is not None else ()
    rows += list(zip((SHARE_ITEM, SPHERE_ITEM), parameters))
    if fitted:
        rows += [("Apparent accuracy", fitted[2].accuracy), ("Apparent mean recall", fitted[2].mean_recall)]
    rows.append(("Fold column", lda.NOT_ASKED if recipe.fold is None else recipe.fold))
    if recipe.fold is not None:
        rows.append(("Folds", len(prepared.folds.labels)))
    if loss is not None:
        rows.append((LOSS_ITEM if pairs is None else CHOICE_LOSS_ITEM, loss))
    if fitted and fitted[3] is not None:
        rows += [("Out-of-fold accuracy", fitted[3].accuracy), ("Out-of-fold mean recall", fitted[3].mean_recall)]
    rows.append(("New cases sheet", lda.NOT_ASKED if recipe.new is None else lda.UNAVAILABLE if unavailable
                 else recipe.new["sheet"]))
    if external is not None:
        rows += [("New cases listed", len(external)),
                 ("New cases classified", int((external["Status"] == lda.CLASSIFIED).sum()))]
    return lda._index(pd.DataFrame({"Item": [item for item, _ in rows],
                                    "Value": pd.Series([value for _, value in rows], dtype=object)}))


def _notes(prepared, pairs, chosen, fitted, refusal, problem):
    recipe = prepared.recipe
    notes = [_note("model"), _note("units")]
    if prepared.lost:
        notes.append(lda._text("note.lost", names=lda._quoted(prepared.lost)))
    notes.append(lda._text("note.empirical" if recipe.priors == lda.EMPIRICAL else "note.uniform"))
    if fitted:
        notes.append(lda._text("note.apparent"))
    if recipe.fold is None:
        notes.append(lda._text("note.no_folds"))
    else:
        notes += [lda._text("note.folds"), _note("loss")]
    if pairs is not None:
        if chosen is None:
            notes.append(_note("no_choice"))
        elif refusal is not None:
            notes.append(_note("no_refit", problem=refusal))
        else:
            notes += [_note("choice"), _note("optimistic")]
    if recipe.new is not None and fitted:
        notes.append(lda._text("note.new"))
    if problem is not None and fitted:
        notes.append(lda._text("note.missing_sheet", problem=str(problem)))
    return lda._index(pd.DataFrame({"Note": notes}))


# ----- the analysis --------------------------------------------------------------------------------------------------

def _full_model(prepared, a, b, cancel):
    """The model on every used row; raises ``Refused``."""
    sample = _sample(prepared.x, prepared.codes, len(prepared.classes), cancel)
    model = _model(sample, a, b, prepared.recipe.predictors, prepared.classes, cancel)
    with np.errstate(over="ignore"):
        if not np.isfinite(np.ldexp(sample.centre + sample.means, sample.power)).all():
            raise Refused("extreme")
    return _classifier(model, prepared.recipe.priors)


def _apparent(prepared, classifier, cancel):
    found, best = classifier.classify(prepared.x, cancel)
    if not np.isfinite(found).all():
        raise Refused("extreme")
    return lda._classification(prepared.codes, len(prepared.classes), found, best)


def _field(refused):
    return {"null_class": SHARE, "null": lda.PREDICTORS, "extreme": lda.PREDICTORS}.get(refused.key, SPHERE)


def regularized_discriminant(frame, options, *, join_data=None, cancel=None):
    """The analysis. ``join_data`` is the worksheet of the new cases already evaluated by the application, or the
    FieldError that explains why it cannot be read: a missing sheet leaves the model valid, without new cases."""
    lda._cancelled(cancel)
    options = options if isinstance(options, dict) else {}
    lda.read_recipe(frame, options)
    automatic, a, b = read_parameters(options)
    prepared = lda.prepare(frame, options, cancel, pooled_rank=False)
    request, problem = prepared.recipe.new, None
    if request is not None:
        if join_data is None or isinstance(join_data, lda.MissingSheet):
            problem, join_data = join_data or lda.missing_sheet(request["sheet"]), None
        elif isinstance(join_data, Exception):
            raise join_data
    pairs = chosen = loss = fitted = refusal = classifier = cross = external = None
    if automatic:
        pairs = _compare(prepared, cancel)
        chosen = choose(pairs)
        if chosen is not None:
            a, b = pairs[chosen].a, pairs[chosen].b
    elif prepared.folds is not None and (short := _short_fold(prepared)) is not None:
        raise FieldError(lda.FOLD, short)  # a wrong partition costs no estimate
    if not automatic or chosen is not None:
        try:
            classifier = _full_model(prepared, a, b, cancel)
            apparent = _apparent(prepared, classifier, cancel)
        except Refused as refused:
            refusal = refused.text()
            if not automatic:
                raise FieldError(_field(refused), refusal) from None
            classifier, loss = None, pairs[chosen].loss
    if classifier is not None:
        if prepared.folds is not None:
            loss, cross = _validate(prepared, a, b, cancel)
        fitted = (a, b, apparent, cross)
        if request is not None and problem is None:
            lda._cancelled(cancel)
            external, _ = lda._new_cases(prepared, classifier, join_data, cancel)
    lda._cancelled(cancel)
    tables = {lda.SUMMARY: _summary(prepared, pairs, chosen, fitted, loss, external, problem is not None)}
    if pairs is not None:
        tables[CANDIDATES] = _pairs_table(pairs, chosen)
    if classifier is not None:
        tables.update(_model_tables(prepared, classifier))
        tables[lda.APPARENT] = lda.classification_table(prepared, apparent, frame)
        tables[lda.APPARENT_MATRIX] = lda.confusion_table(prepared, apparent)
    if cross is not None:
        tables[lda.CROSS] = lda.classification_table(prepared, cross, frame, prepared.folds)
        tables[lda.CROSS_MATRIX] = lda.confusion_table(prepared, cross)
    if external is not None:
        tables[lda.EXTERNAL] = external
        tables[lda.MAPPING_TABLE] = lda._index(pd.DataFrame({"Predictor": list(request["columns"]),
                                                             "Column": list(request["columns"].values())}))
    tables[lda.NOTES] = _notes(prepared, pairs, chosen, fitted, refusal, problem)
    lda._cancelled(cancel)
    return Result(tables)


def linked_requests(options):
    """Whether the dialog asked for the graph of the losses, which exists only with the automatic choice."""
    return bool(isinstance(options, dict) and options.get(lda.LINKED) is True and options.get(AUTOMATIC) is True
                and options.get(lda.VALIDATE) is True)
