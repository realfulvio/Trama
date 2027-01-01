"""Quadratic discriminant analysis with class-specific QR factors and out-of-fold predictions."""
from collections import OrderedDict
from dataclasses import dataclass
import hashlib
import threading

import numpy as np
import pandas as pd

from . import lda
from .field_error import FieldError
from .qda_text import EN
from .reporting import Result

METHOD = "Quadratic discriminant analysis"
OPTIONS = dict(lda.OPTIONS)
COVARIANCE = "Class covariance matrices"
POINTS = "Decision region points"
GRID_SIDE = 161
STATS = {"fits": 0}
_CACHE = OrderedDict()
_LOCK = threading.Lock()


def clear_cache():
    with _LOCK:
        _CACHE.clear()


def _refuse(label, fold, problem):
    key = "qda.error.class" if fold is None else "qda.error.fold"
    raise FieldError(lda.PREDICTORS if fold is None else lda.FOLD,
                     EN[key].format(label=label, fold=fold, problem=problem))


@dataclass(frozen=True)
class Model:
    factors: tuple
    priors: np.ndarray
    offsets: np.ndarray

    @staticmethod
    def project(x):
        """Keep worksheet coordinates, including for classified external rows."""
        return x

    def classify(self, x, cancel=None):
        out = np.empty((len(x), len(self.factors)))
        predicted = np.empty(len(x), dtype=np.int64)
        for start in range(0, len(x), 8192):
            rows = slice(start, start + 8192)
            scores = out[rows]
            with np.errstate(over="ignore", invalid="ignore", under="ignore"):
                for g, factor in enumerate(self.factors):
                    lda._cancelled(cancel)
                    z = factor.whiten(x[rows]) - factor.whitened[0]
                    scores[:, g] = self.offsets[g] - 0.5 * np.einsum("ij,ij->i", z, z)
                # Refuse the entire row when even one class has an unrepresentable score.
                scores[~np.isfinite(scores).all(axis=1)] = np.nan
                scores -= scores.max(axis=1, keepdims=True)
                predicted[rows] = np.argmax(scores >= -lda.TIE_TOLERANCE, axis=1)
                np.exp(scores, out=scores)
                scores /= scores.sum(axis=1, keepdims=True)
        return out, predicted


def _fit(x, codes, prepared, fold, cancel):
    """Reuse complete models only. The cache keeps no rows, labels for cases or external data."""
    lda._cancelled(cancel)
    recipe, classes = prepared.recipe, prepared.classes
    sizes = np.bincount(codes, minlength=len(classes))
    p = len(recipe.predictors)
    for label, size in zip(classes, sizes):
        if size <= p:
            if fold is not None:
                lda._fail(lda.FOLD, "fold_class_rows", fold=fold, label=label, count=int(size), needed=p + 1)
            lda._fail(lda.CLASS, "class_rows", label=label, count=int(size), needed=p + 1)
    digest = hashlib.sha256()
    digest.update(np.ascontiguousarray(x))
    digest.update(np.ascontiguousarray(codes))
    key = (digest.digest(), x.shape, tuple(classes), tuple(recipe.predictors), recipe.priors)
    with _LOCK:
        if key in _CACHE:
            _CACHE.move_to_end(key)
            return _CACHE[key]
    factors, half_logdet = [], []
    for g, label in enumerate(classes):
        lda._cancelled(cancel)
        subset = x[codes == g]
        try:
            # One group per factorization gives exactly n_g - 1 degrees of freedom.
            fit = lda.estimate(subset, np.zeros(len(subset), dtype=np.int64), 1, recipe.predictors, cancel)
        except lda.Refused as error:
            _refuse(label, fold, lda.message(error.key, **error.values))
        except np.linalg.LinAlgError:
            _refuse(label, fold, lda.message("extreme"))
        cov = fit.covariance()
        if not (np.isfinite(cov).all() and (cov.diagonal() > 0).all() and np.isfinite(fit.class_means()).all()):
            _refuse(label, fold, lda.message("extreme"))
        # The determinant includes the changes of units made before the QR decomposition.
        half_logdet.append(np.sum(np.log(np.abs(fit.triangle.diagonal())) + np.log(fit.scale)
                                  + fit.power * np.log(2.0)))
        factors.append(fit)
    priors = sizes / len(x) if recipe.priors == lda.EMPIRICAL else np.full(len(classes), 1.0 / len(classes))
    model = Model(tuple(factors), priors, np.log(priors) - half_logdet)
    lda._cancelled(cancel)
    with _LOCK:
        STATS["fits"] += 1
        _CACHE[key] = model
        if len(_CACHE) > 24:
            _CACHE.popitem(last=False)
    return model


def full_model(prepared, cancel=None):
    return _fit(prepared.x, prepared.codes, prepared, None, cancel)


def _classify(model, x, cancel, fold=None):
    prob, best = model.classify(x, cancel)
    if not np.isfinite(prob).all():
        if fold is not None:
            raise FieldError(lda.FOLD, EN["qda.error.scores"].format(fold=fold))
        lda._fail(lda.PREDICTORS, "extreme")
    return prob, best


def _cross(prepared, cancel):
    folds, x, codes = prepared.folds, prepared.x, prepared.codes
    count = len(prepared.classes)
    prob, best = np.empty((len(x), count)), np.empty(len(x), dtype=np.int64)
    for i, label in enumerate(folds.labels):
        lda._cancelled(cancel)
        test = folds.codes == i
        model = _fit(x[~test], codes[~test], prepared, label, cancel)
        prob[test], best[test] = _classify(model, x[test], cancel, label)
    return lda._classification(codes, count, prob, best)


@dataclass(frozen=True, eq=False)
class Regions:
    names: tuple
    x: np.ndarray
    y: np.ndarray
    codes: np.ndarray


def decision_grid(model, points, names, cancel=None):
    """Classify a bounded grid in the same units as the points, on the computation worker."""
    lda._cancelled(cancel)
    axes = []
    for name in ("X", "Y"):
        low, high = float(points[name].min()), float(points[name].max())
        margin = (high - low) * 0.08
        axes.append(np.linspace(low - margin, high + margin, GRID_SIDE))
    x, y = axes
    grid = np.column_stack([np.tile(x, len(y)), np.repeat(y, len(x))])
    _, best = _classify(model, grid, cancel)
    return Regions(tuple(names), x, y, best.reshape(len(y), len(x)))


def _parameters(prepared, model):
    names, classes = prepared.recipe.predictors, prepared.classes
    sizes = np.bincount(prepared.codes)
    means = {"Predictor": names}
    cov = []
    for label, fit in zip(classes, model.factors):
        means[lda.mean_column(label)] = fit.class_means()[0]
        matrix = fit.covariance()
        cov.append(pd.DataFrame({"Class": label, "Predictor": names,
                                 **{lda.covariance_column(name): matrix[:, i] for i, name in enumerate(names)}}))
    return {lda.CLASSES: lda._index(pd.DataFrame({"Class": classes, "Rows used": sizes,
                                                 "Prior": model.priors, "Degrees of freedom": sizes - 1})),
            lda.MEANS: lda._index(pd.DataFrame(means)), COVARIANCE: lda._index(pd.concat(cov, ignore_index=True))}


def quadratic_discriminant(frame, options, *, join_data=None, cancel=None):
    lda._cancelled(cancel)
    prepared = lda.prepare(frame, options, cancel, separate_covariances=True)
    recipe, request = prepared.recipe, prepared.recipe.new
    problem = None
    if request is not None:
        if join_data is None or isinstance(join_data, lda.MissingSheet):
            problem, join_data = join_data or lda.missing_sheet(request["sheet"]), None
        elif isinstance(join_data, Exception):
            raise join_data
    model = full_model(prepared, cancel)
    apparent = lda._classification(prepared.codes, len(prepared.classes), *_classify(model, prepared.x, cancel))
    cross = _cross(prepared, cancel) if prepared.folds is not None else None
    external = new = None
    if request is not None and problem is None:
        external, new = lda._new_cases(prepared, model, join_data, cancel)
    lda._cancelled(cancel)
    tables = {lda.SUMMARY: lda.summary_table(prepared, None, apparent, cross, external, problem is not None),
              **_parameters(prepared, model),
              lda.APPARENT: lda.classification_table(prepared, apparent, frame),
              lda.APPARENT_MATRIX: lda.confusion_table(prepared, apparent)}
    if cross is not None:
        tables[lda.CROSS] = lda.classification_table(prepared, cross, frame, prepared.folds)
        tables[lda.CROSS_MATRIX] = lda.confusion_table(prepared, cross)
    if external is not None:
        tables[lda.EXTERNAL] = external
        tables[lda.MAPPING_TABLE] = lda._index(pd.DataFrame({"Predictor": list(request["columns"]),
                                                             "Column": list(request["columns"].values())}))
    contexts = {}
    notes = [EN["qda.note.model"], lda._text("note.empirical" if recipe.priors == lda.EMPIRICAL else "note.uniform"),
             lda._text("note.apparent"), lda._text("note.folds" if cross is not None else "note.no_folds")]
    if prepared.lost:
        notes.append(lda._text("note.lost", names=lda._quoted(prepared.lost)))
    if request is not None:
        notes.append(lda._text("note.new"))
    if problem is not None:
        notes.append(lda._text("note.missing_sheet", problem=str(problem)))
    if len(recipe.predictors) == 2:
        points = lda.scores_table(prepared, model, apparent, frame, join_data, new,
                                  coordinate_name=lambda i: ("X", "Y")[i-1])
        contexts[POINTS] = decision_grid(model, points, recipe.predictors, cancel)
        tables[POINTS] = points
        notes.append(EN["qda.note.regions"].format(x=recipe.predictors[0], y=recipe.predictors[1]))
    else:
        notes.append(EN["qda.note.no_graph"])
    tables[lda.NOTES] = lda._index(pd.DataFrame({"Note": notes}))
    lda._cancelled(cancel)
    return Result(tables, table_contexts=contexts)
