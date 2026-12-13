"""Acceptance adapter of Principal coordinates and PERMDISP: the delivered verifier's TSV, read from real result sheets.

``python tests/pcoa_adapter.py OUT.tsv`` reads the delivered CSV files as worksheets, runs the five recipes through the
engine with the delivered 39 permutations of the residuals (1-based in the CSV, converted once to 0-based here) and
writes the long TSV the verifier reads:

    python tests/data/pcoa/verifica.py OUT.tsv

``candidate(case, sheets, examples=None)`` turns the result sheets of one run into the keys of ``atteso.tsv``: the Qt
tests and the smoke call it on the sheets of the window (``--vista finestra`` leaves out what depends on the 39
delivered permutations). Distances between rows come from the coordinates of every positive axis, so the comparison
does not depend on the signs of the axes. ``quota`` is a fraction although the sheet shows percentages.
"""
import csv
import math
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analisi import pcoa  # noqa: E402

DATA = ROOT / "tests" / "data" / "pcoa"
VARIABLES = ["X", "Y", "Z"]
CASES = {
    "euclidea": ("euclidea", {pcoa.DISTANCE: pcoa.EUCLIDEAN}),
    "euclidea_standardizzata": ("euclidea", {pcoa.DISTANCE: pcoa.STANDARDIZED}),
    "euclidea_corretta_n": ("euclidea", {pcoa.DISTANCE: pcoa.EUCLIDEAN, pcoa.BIAS: True}),
    "bray_lingoes": ("bray", {pcoa.DISTANCE: pcoa.BRAY}),
    "rango_uno": ("rango-uno", {pcoa.DISTANCE: pcoa.EUCLIDEAN}),
}


def _distances(sheets):
    frame = sheets[pcoa.DISTANCES_SHEET]
    return {str(name): float(value) for name, value in zip(frame["Row identifier"], frame[pcoa.MEDIAN_DISTANCE_COLUMN])}


def median_contract(plain, bias, blocked, lingoes):
    """The neutral JSON ``verifica.py`` compares with ``atteso.json``."""
    table = plain[pcoa.TABLE]
    summary = blocked[pcoa.SUMMARY].iloc[0]
    lingoes_table = lingoes[pcoa.TABLE]
    return {
        "euclidean": {
            "distances": _distances(plain),
            "ss_between": float(table["Sum of squares"].iloc[0]),
            "ss_within": float(table["Sum of squares"].iloc[1]),
            "f": float(table["F"].iloc[0]),
            "omitted_ids": [str(name) for name in plain[pcoa.OMITTED_SHEET]["Row identifier"]],
            "bias_corrected_distances": _distances(bias),
            "blocked_exact": {"total": int(summary["Permutations"]),
                              "extreme": int(summary["Extreme permutations"]), "p": float(summary["p"])},
        },
        "lingoes": {
            "distances": _distances(lingoes),
            "ss_between": float(lingoes_table["Sum of squares"].iloc[0]),
            "ss_within": float(lingoes_table["Sum of squares"].iloc[1]),
            "f": float(lingoes_table["F"].iloc[0]),
            "lingoes_constant": float(lingoes[pcoa.SUMMARY]["Lingoes constant"].iloc[0]),
            "positive_axes": int(lingoes[pcoa.SUMMARY]["Positive axes"].iloc[0]),
        },
    }


def frame(name):
    """A delivered CSV as a worksheet: blanks as missing."""
    return pd.read_csv(DATA / "dati" / f"{name}.csv")


def recipe(case, *, seed=147, permutations=999):
    _file, options = CASES[case]
    return {pcoa.VARIABLES: VARIABLES, pcoa.GROUP: "Gruppo", pcoa.ID: "ID", pcoa.TEST: True,
            pcoa.PERMUTATIONS: permutations, pcoa.SEED: seed, **options}


def index_matrix(name):
    """The delivered permutations, 0-based."""
    return pd.read_csv(DATA / "dati" / f"permutazioni-{name}.csv").to_numpy(dtype=np.intp) - 1


def _value(value):
    if value is None:
        return None
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(value) else value


def _text(value):
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def candidate(case, sheets, examples=None):
    """{(case, key): value} from the sheets of one run (``examples``: the F* of the delivered permutations)."""
    out = {}
    put = lambda key, value: out.__setitem__((case, key), _value(value))  # noqa: E731
    summary = sheets[pcoa.SUMMARY].iloc[0]
    put("n", summary["N"])
    put("omesse", summary["Omitted rows"])
    put("assi", summary["Positive axes"])
    put("autovalore_minimo_originale", summary["Minimum eigenvalue (original)"])
    lingoes = summary["Lingoes constant"]
    put("lingoes", 0.0 if _value(lingoes) is None else lingoes)
    eigen = sheets[pcoa.EIGEN]
    for axis, value, share in zip(eigen["Axis"], eigen["Eigenvalue"], eigen["Inertia (%)"]):
        put(f"autovalore.{int(axis)}", value)
        put(f"quota.{int(axis)}", float(share) / 100.0)
    coordinates = sheets[pcoa.COORDINATES]
    names = [_text(value) for value in coordinates["Row identifier"]]
    axes = [name for name in coordinates.columns if str(name).startswith("Axis ")]
    points = coordinates[axes].to_numpy(dtype=float) if axes else np.zeros((len(coordinates), 0))
    for i in range(len(points)):
        for j in range(i + 1, len(points)):
            put(f"distanza.{names[i]}.{names[j]}", float(np.sqrt(((points[i] - points[j]) ** 2).sum())))
    if pcoa.DISTANCES_SHEET in sheets:
        distances = sheets[pcoa.DISTANCES_SHEET]
        for name, value in zip(distances["Row identifier"], distances[pcoa.DISTANCE_COLUMN]):
            put(f"centro.{_text(name)}", value)
        groups = sheets[pcoa.GROUPS_SHEET]
        for group, n, mean, sd in zip(groups["Group"], groups["N"], groups["Mean distance"], groups["SD of distances"]):
            put(f"gruppo.n.{group}", n)
            put(f"gruppo.media.{group}", mean)
            put(f"gruppo.sd.{group}", sd)
        table = sheets[pcoa.TABLE].set_index("Source")
        put("ss_groups", table.loc[pcoa.SOURCE_GROUPS, "Sum of squares"])
        put("ss_error", table.loc[pcoa.SOURCE_RESIDUAL, "Sum of squares"])
        put("df_groups", table.loc[pcoa.SOURCE_GROUPS, "Df"])
        put("df_error", table.loc[pcoa.SOURCE_RESIDUAL, "Df"])
        put("F", table.loc[pcoa.SOURCE_GROUPS, "F"])
        put("permutazioni", summary["Permutations"])
        put("estreme", summary["Extreme permutations"])
        put("p_permutato", summary["p"])
    for index, value in enumerate(examples or (), start=1):
        put(f"F_perm.{index}", value)
    return out


def engine_candidate():
    """Every case through the engine with the delivered permutations."""
    out = {}
    for case, (name, _options) in CASES.items():
        sheets, outcome = pcoa.run(frame(name), recipe(case), index_matrix=index_matrix(name), keep=True)
        out.update(candidate(case, sheets, outcome.test.examples if outcome.test is not None else None))
    return out


def write(values, path):
    with Path(path).open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(["caso", "chiave", "valore"])
        for (case, key), value in values.items():
            writer.writerow([case, key, "NA" if value is None else repr(float(value))])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        raise SystemExit("usage: python tests/pcoa_adapter.py OUT.tsv")
    write(engine_candidate(), argv[0])
    print(f"Wrote {argv[0]}")


if __name__ == "__main__":
    main()
