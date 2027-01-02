"""Read the regularized discriminant analysis back from its result tables, or from the CSV files the window exports.

``python tests/rda_adapter.py OUTPUT.json`` runs the delivered cases through the engine, without a window.
``python -m trama_qt.rda_smoke FOLDER`` writes the same document from the exported files. Nothing here reads the
expected values: every number comes from a table of Trama.
"""
import json
import math
from pathlib import Path
import sys

import pandas as pd

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analisi import lda, rda

DATA = Path(__file__).resolve().parent / "data" / "rda"
LEFT_OUT = ("R07", "R10", "R08")
# a, b, priors, collinear files, rows left out
CASES = {"QDA": (0.0, 0.0, lda.EMPIRICAL, False, ()),
         "LDA": (1.0, 0.0, lda.EMPIRICAL, False, ()),
         "mista": (0.5, 0.1, lda.EMPIRICAL, False, ()),
         "uniforme": (0.5, 0.1, lda.UNIFORM, False, ()),
         "singolare": (0.5, 0.5, lda.EMPIRICAL, True, ()),
         "ridotta": (0.5, 0.1, lda.EMPIRICAL, False, LEFT_OUT),
         "ridotta_eq": (0.5, 0.1, lda.UNIFORM, False, LEFT_OUT)}


def read(name):
    from analisi.data import load_tables
    return next(iter(load_tables(DATA / f"{name}.csv").values()))


def sheets(collinear=False):
    """(training sheet, new cases sheet)."""
    suffix = "-collineare" if collinear else ""
    return f"stima{suffix}", f"nuovi{suffix}"


def frames(collinear=False):
    return tuple(read(name) for name in sheets(collinear))


def recipe(a=0.5, b=0.1, priors=lda.EMPIRICAL, collinear=False, automatic=False):
    mapping = {"X": "AltX", "Y": "AltY", **({"Z": "Z"} if collinear else {})}
    return {lda.CLASS: "Classe", lda.PREDICTORS: list(mapping), lda.ROW_LABELS: "ID", lda.PRIORS: priors,
            rda.SHARE: a, rda.SPHERE: b, rda.AUTOMATIC: automatic, lda.VALIDATE: True, lda.FOLD: "Fold",
            lda.SHEET: sheets(collinear)[1], lda.COLUMNS: mapping, lda.SHEET_LABELS: "ID"}


def from_csv(folder):
    """Every exported table, read as text and then, for the numbers, by Python: no digit depends on a CSV reader."""
    tables = {path.stem: pd.read_csv(path, dtype=str, keep_default_na=False) for path in Path(folder).glob("*.csv")}
    for table in tables.values():
        for name in table.columns:
            if name in ("a", "b", rda.LOSS) or name.startswith("P("):
                table[name] = [float(text) if text else math.nan for text in table[name]]
    return tables


def _tables(result):
    return getattr(result, "tables", result)


def _item(tables, name):
    summary = tables[lda.SUMMARY]
    value, = summary.loc[summary["Item"] == name, "Value"]
    return value


def classes(result):
    return _tables(result)[lda.CLASSES]["Class"].tolist()


def _predictions(table, names, accepted):
    """{ID: [class, P(first), ...]} of the rows with a prediction."""
    found = {}
    for _, row in table.iterrows():
        label = str(row["Label"])
        if label in found:
            raise ValueError(f"Duplicate row label {label}")
        values = [float(row[lda.probability_column(name)]) for name in names]
        if row["Status"] == accepted:
            if not all(map(math.isfinite, values)) or abs(sum(values) - 1) > 1e-12:
                raise ValueError(f"{label} has no valid probabilities")
            found[label] = [row["Predicted class"], *values]
        elif not all(map(math.isnan, values)) or not (pd.isna(row["Predicted class"]) or row["Predicted class"] == ""):
            raise ValueError(f"{label} is {row['Status']} and still has a prediction")
        else:
            found[label] = None
    return found


def case(result):
    """One fixed case of the contract. E08 becomes null only after its stated reason has been checked."""
    tables = _tables(result)
    names = classes(tables)
    for title in (lda.APPARENT_MATRIX, lda.CROSS_MATRIX):
        if tables[title]["Observed class"].tolist() != names:
            raise ValueError("Unexpected class order")
    external = _predictions(tables[lda.EXTERNAL], names, lda.CLASSIFIED)
    for _, row in tables[lda.EXTERNAL].iterrows():
        if external[str(row["Label"])] is None and not (row["Status"] == lda.INCOMPLETE and "AltX" in row["Reason"]):
            raise ValueError(f"{row['Label']}: unexpected outcome {row['Status']} ({row['Reason']})")
    used = {title: {label: values for label, values in _predictions(tables[title], names, lda.USED).items() if values}
            for title in (lda.APPARENT, lda.CROSS)}
    return {"logloss_cv": float(_item(tables, rda.LOSS_ITEM)), "esterno": external,
            "cv": used[lda.CROSS], "fit": used[lda.APPARENT]}


def grid(result):
    """(the candidates in order, the chosen one) of an automatic selection."""
    table = _tables(result)[rda.CANDIDATES]
    rows = [{"a": float(row["a"]), "b": float(row["b"]), "logloss_cv": float(row[rda.LOSS])}
            for _, row in table.iterrows()]
    chosen = [row for row, status in zip(rows, table["Status"]) if status == rda.CHOSEN]
    if len(chosen) != 1:
        raise ValueError(f"{len(chosen)} candidates are marked as chosen")
    if [float(_item(_tables(result), name)) for name in (rda.SHARE_ITEM, rda.SPHERE_ITEM)] != [chosen[0]["a"],
                                                                                            chosen[0]["b"]]:
        raise ValueError("The summary and the candidates disagree")
    return rows, chosen[0]


def document(cases, automatic):
    """The whole contract from ``{name: result or tables}`` and the automatic selection."""
    candidates, chosen = grid(automatic)
    return {"classi": classes(automatic), "casi": {name: case(cases[name]) for name in CASES},
            "griglia": candidates, "scelta": chosen}


def without_rows(frame, labels):
    """The same sheet with X excluded in the rows carrying those labels, as the window hands it over."""
    frame = frame.copy()
    frame.attrs["excluded_cells"] = {(row, "X") for row, label in enumerate(frame["ID"]) if str(label) in labels}
    return frame


def run_engine():
    from analisi.workbench import analyse
    found = {}
    for name, (a, b, priors, collinear, left_out) in CASES.items():
        frame, sheet = frames(collinear)
        found[name] = analyse(rda.METHOD, without_rows(frame, left_out) if left_out else frame,
                              recipe(a, b, priors, collinear), join_data=sheet)
    frame, sheet = frames()
    return document(found, analyse(rda.METHOD, frame, recipe(automatic=True), join_data=sheet))


def compare(expected, actual, tolerance=1e-10, path="$"):
    """The rule of the delivered verifier: same structure, decimals within ``tolerance``, the rest identical."""
    if isinstance(expected, dict):
        if not isinstance(actual, dict) or set(expected) != set(actual):
            raise ValueError(f"{path}: different keys")
        for key, value in expected.items():
            compare(value, actual[key], tolerance, f"{path}.{key}")
    elif isinstance(expected, list):
        if not isinstance(actual, list) or len(expected) != len(actual):
            raise ValueError(f"{path}: different length")
        for index, value in enumerate(expected):
            compare(value, actual[index], tolerance, f"{path}[{index}]")
    elif isinstance(expected, float):
        if type(actual) not in (int, float) or not abs(actual - expected) <= tolerance:
            raise ValueError(f"{path}: {actual!r} instead of {expected!r}")
    elif type(expected) is not type(actual) or expected != actual:
        raise ValueError(f"{path}: {actual!r} instead of {expected!r}")


if __name__ == "__main__":
    text = json.dumps(run_engine(), allow_nan=False, ensure_ascii=False, indent=2)
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(text, encoding="utf-8")
    else:
        print(text)
