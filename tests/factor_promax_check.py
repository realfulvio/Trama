"""Acceptance check of Promax and parallel analysis in Exploratory factor analysis against R.

``python tests/factor_promax_check.py`` runs ``fattori-correlati.csv`` (X1–X6, identifier ID, k = 2, Promax 4) through
``analisi.workbench.analyse``; ``python tests/factor_promax_check.py CANDIDATE.json`` checks a candidate written by
the window smoke (sheets of the window or exported CSV files). It prints PASS or FAIL with the differences and exits
with 0 or 1.

References (``tests/data/factor_promax``): ``riferimento-r.json`` from ``Rscript riferimento.R`` (factanal with
rotation "none" and stats::promax for every power 2–6 on the same initial loadings) and ``nulle-r.json`` from
``Rscript nulle.R`` (eigen(cor()) and quantile(type = 7) of the null matrices exported by Trama in ``nulle/``).

Tolerances of the delivery: 1e-4 on what depends on the fit (after aligning the factors by permutation and sign,
since R orders the unrotated factors by their sums of squares and Trama by the Varimax solution) and 1e-8 on the
rotation computed from the same initial matrix; the eigenvalues and thresholds of the same null matrices agree within
1e-12.
"""
from itertools import permutations, product
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analisi import factor_analysis as efa  # noqa: E402

DATA = ROOT / "tests" / "data" / "factor_promax"
FIT_TOLERANCE, ROTATION_TOLERANCE, NULL_TOLERANCE = 1e-4, 1e-8, 1e-12
VARIABLES = [f"X{number}" for number in range(1, 7)]
NULL_SEED, NULL_ROWS, NULL_VARIABLES = 20261208, 40, 5


def read():
    return pd.read_csv(DATA / "fattori-correlati.csv")


def recipe(**values):
    return {efa.VARIABLES: list(VARIABLES), efa.ID: "ID", efa.FACTORS: 2, efa.ROTATION: efa.PROMAX, efa.POWER: 4,
            efa.SCORES: True, efa.SHOW_GRAPH: True, **values}


def reference():
    return json.loads((DATA / "riferimento-r.json").read_text(encoding="utf-8"))


def _matrix(frame, columns):
    return [[float(value) for value in row] for row in frame[columns].to_numpy(dtype=float)]


def candidate(tables):
    """The values the check reads, from the sheets of one Promax run (window sheets or exported CSV files)."""
    factors = [name for name in tables[efa.LOADINGS].columns if str(name).startswith("Factor ")]
    loadings = tables[efa.LOADINGS]
    omitted = tables.get(efa.OMITTED_SHEET)
    return {"used": int(tables[efa.FIT]["Rows used"].iloc[0]),
            "omitted": [] if omitted is None else [str(value) for value in omitted["Row identifier"]],
            "pattern": _matrix(loadings, factors), "uniqueness": [float(v) for v in loadings["Uniqueness"]],
            "communality": [float(v) for v in loadings["Communality"]],
            "structure": _matrix(tables[efa.STRUCTURE], factors), "phi": _matrix(tables[efa.PHI], factors),
            "reproduced": [[float(v) for v in row] for row in tables[efa.REPRODUCED].to_numpy(dtype=float)]}


def align(found, expected):
    """(order, signs) of the columns of ``found`` that best match ``expected`` (largest difference smallest)."""
    k = found.shape[1]
    best = None
    for order in permutations(range(k)):
        for signs in product((1.0, -1.0), repeat=k):
            difference = float(np.max(np.abs(found[:, order] * np.array(signs) - expected)))
            if best is None or difference < best[0]:
                best = (difference, list(order), np.array(signs))
    return best[1], best[2]


def _compare(name, found, expected, tolerance, errors):
    found, expected = np.asarray(found, dtype=float), np.asarray(expected, dtype=float)
    if found.shape != expected.shape:
        errors.append(f"{name}: shape {found.shape} instead of {expected.shape}")
        return 0.0
    difference = float(np.max(np.abs(found - expected))) if found.size else 0.0
    if not difference <= tolerance:
        errors.append(f"{name}: largest difference {difference:.3g} > {tolerance:g}")
    return difference


def check_fit(found, ref, errors):
    """The Promax run against R: aligned by permutation and sign, tolerance 1e-4. Returns the largest differences."""
    expected = ref["m4"]
    if found["used"] != ref["used"]:
        errors.append(f"rows used {found['used']} instead of {ref['used']}")
    if found["omitted"] != ref["omitted"]:
        errors.append(f"omitted rows {found['omitted']} instead of {ref['omitted']}")
    pattern = np.array(found["pattern"])
    order, signs = align(pattern, np.array(expected["pattern"]))
    phi = np.array(found["phi"])[np.ix_(order, order)] * np.outer(signs, signs)
    shown = {
        "pattern": _compare("pattern", pattern[:, order] * signs, expected["pattern"], FIT_TOLERANCE, errors),
        "structure": _compare("structure", np.array(found["structure"])[:, order] * signs, expected["structure"],
                              FIT_TOLERANCE, errors),
        "phi": _compare("phi", phi, expected["phi"], FIT_TOLERANCE, errors),
        "uniqueness": _compare("uniqueness", found["uniqueness"], ref["uniqueness"], FIT_TOLERANCE, errors),
        "reproduced": _compare("reproduced", found["reproduced"], expected["reproduced"], FIT_TOLERANCE, errors),
        "communality": _compare("communality", found["communality"], 1 - np.array(ref["uniqueness"]), FIT_TOLERANCE,
                                errors)}
    return shown


def check_rotation(ref, errors):
    """Trama's promax on R's initial loadings for every power: pattern, rotation, Φ and structure within 1e-8."""
    initial = np.array(ref["initial"])
    worst = 0.0
    for power in range(efa.POWER_LIMITS[0], efa.POWER_LIMITS[1] + 1):
        expected = ref[f"m{power}"]
        pattern, rotation, *_ = efa.promax(initial, power)
        phi = efa.factor_correlations(rotation)
        for name, found in (("pattern", pattern), ("rotmat", rotation), ("phi", phi), ("structure", pattern @ phi)):
            worst = max(worst, _compare(f"m={power} {name}", found, expected[name], ROTATION_TOLERANCE, errors))
    return worst


def check_nulls(errors):
    """Eigenvalues and type 7 quantiles of the same null matrices against R, within 1e-12."""
    expected = json.loads((DATA / "nulle-r.json").read_text(encoding="utf-8"))
    count = len(expected["files"])
    matrices = [efa.null_matrix(NULL_ROWS, NULL_VARIABLES, NULL_SEED, index) for index in range(count)]
    for index, name in enumerate(expected["files"]):  # the files are the matrices the simulation draws
        stored = np.loadtxt(DATA / "nulle" / name, delimiter=",")
        if not np.array_equal(stored, matrices[index]):
            errors.append(f"{name} is not simulation {index + 1} of seed {NULL_SEED}")
    simulated = efa.null_eigenvalues(NULL_ROWS, NULL_VARIABLES, count, NULL_SEED)
    worst = _compare("null eigenvalues", simulated, expected["eigenvalues"], NULL_TOLERANCE, errors)
    for percentile in (90, 95, 99):
        worst = max(worst, _compare(f"quantile {percentile}", efa.thresholds(simulated, percentile),
                                    expected[f"q{percentile}"], NULL_TOLERANCE, errors))
    return worst


def run():
    from analisi.workbench import analyse
    return candidate(analyse(efa.METHOD, read(), recipe()).tables)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    found = json.loads(Path(argv[0]).read_text(encoding="utf-8")) if argv else run()
    ref, errors = reference(), []
    fit = check_fit(found, ref, errors)
    rotation = check_rotation(ref, errors)
    nulls = check_nulls(errors)
    if errors:
        print("FAIL\n" + "\n".join(errors))
        return 1
    print("PASS: fit e Promax entro 1e-4 (" + ", ".join(f"{name} {value:.2g}" for name, value in fit.items())
          + f"); rotazione dalla stessa matrice iniziale, potenze 2–6, entro 1e-8 ({rotation:.2g}); "
            f"autovalori e quantili delle stesse matrici nulle entro 1e-12 ({nulls:.2g})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
