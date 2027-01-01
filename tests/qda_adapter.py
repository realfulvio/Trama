"""Read the same canonical numbers from result tables or files exported by the Qt window."""
import json
from pathlib import Path
import math
import pandas as pd

from analisi import lda, qda

DATA = Path(__file__).resolve().parent / "data" / "qda"
CASES = {"osservate": lda.EMPIRICAL, "uniformi": lda.UNIFORM}


def read(name):
    from analisi.data import load_tables
    return next(iter(load_tables(DATA / f"{name}.csv").values()))


def frames():
    return read("stima"), read("nuovi")


def recipe(priors=lda.EMPIRICAL):
    return {lda.CLASS: "Classe", lda.PREDICTORS: ["X", "Y"], lda.ROW_LABELS: "ID", lda.PRIORS: priors,
            lda.VALIDATE: True, lda.FOLD: "Fold", lda.SHEET: "nuovi", lda.SHEET_LABELS: "ID",
            lda.COLUMNS: {"X": "AltX", "Y": "AltY"}}


def from_csv(folder):
    return {title: pd.read_csv(Path(folder) / f"{title}.csv", float_precision="round_trip")
            for title in [lda.CLASSES, lda.MEANS, qda.COVARIANCE, lda.CROSS, lda.EXTERNAL, lda.CROSS_MATRIX]}


def case(result):
    t = getattr(result, "tables", result)
    names = t[lda.CLASSES]["Class"].tolist()
    cov = t[qda.COVARIANCE]
    if t[lda.MEANS]["Predictor"].tolist() != ["X", "Y"] or t[lda.CROSS_MATRIX]["Observed class"].tolist() != names:
        raise ValueError("Unexpected predictor or class order")

    def predictions(title):
        rows = {}
        for _, row in t[title].iterrows():
            values = [row["Predicted class"], *(row[lda.probability_column(name)] for name in names)]
            if row["Label"] in rows:
                raise ValueError("Duplicate label")
            rows[row["Label"]] = [None if pd.isna(v) or v == "" else v for v in values]
        return rows

    return {"classi": names, "priori": t[lda.CLASSES]["Prior"].tolist(),
            "medie": [t[lda.MEANS][lda.mean_column(name)].tolist() for name in names],
            "covarianze": [cov.loc[cov["Class"] == name, ["Cov(X)", "Cov(Y)"]].values.tolist() for name in names],
            "esterno": predictions(lda.EXTERNAL), "validazione": predictions(lda.CROSS),
            "matrice": t[lda.CROSS_MATRIX][[lda.predicted_column(name) for name in names]].values.tolist()}


def compare(expected, actual, path="$"):
    if isinstance(expected, dict) and isinstance(actual, dict) and expected.keys() == actual.keys():
        for key in expected:
            compare(expected[key], actual[key], f"{path}.{key}")
    elif isinstance(expected, list) and isinstance(actual, list) and len(expected) == len(actual):
        for i, value in enumerate(expected):
            compare(value, actual[i], f"{path}[{i}]")
    elif isinstance(expected, float) and isinstance(actual, float) and math.isclose(expected, actual, abs_tol=1e-10,
                                                                                  rel_tol=1e-10):
        return
    elif type(expected) != type(actual) or expected != actual:
        raise ValueError(f"{path}: {actual!r} != {expected!r}")


if __name__ == "__main__":
    from analisi.workbench import analyse
    frame, sheet = frames()
    print(json.dumps({key: case(analyse(qda.METHOD, frame, recipe(value), join_data=sheet))
                      for key, value in CASES.items()}, allow_nan=False, ensure_ascii=False))
