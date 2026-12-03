"""Soluzione razionale esatta per i piccoli casi a rango pieno del pacchetto."""
import csv
import json
from fractions import Fraction
from itertools import combinations
from pathlib import Path

HERE = Path(__file__).resolve().parent


def read(name):
    with (HERE / f"{name}.csv").open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def solve_square(rows, target):
    size = len(rows)
    matrix = [list(row) + [value] for row, value in zip(rows, target)]
    for column in range(size):
        pivot = next((index for index in range(column, size) if matrix[index][column]), None)
        if pivot is None:
            return None
        matrix[column], matrix[pivot] = matrix[pivot], matrix[column]
        value = matrix[column][column]
        matrix[column] = [item / value for item in matrix[column]]
        for index in range(size):
            if index != column:
                multiple = matrix[index][column]
                matrix[index] = [item - multiple * reference
                                 for item, reference in zip(matrix[index], matrix[column])]
    return tuple(row[-1] for row in matrix)


def dot(a, b):
    return sum(left * right for left, right in zip(a, b))


def design(row, model):
    if model == "sola_intercetta":
        return (Fraction(1),)
    if model == "collineare":
        return (Fraction(1), Fraction(row["X1"]), Fraction(row["X2"]))
    result = (Fraction(1), Fraction(row["X"]))
    if model == "categorica":
        result += (Fraction(row["Dose $"] == "B"),)
    return result


def fit(rows, model, levels):
    x = [design(row, model) for row in rows]
    y = [Fraction(row["Y"]) for row in rows]
    size = len(x[0])
    vertices = set()
    for indices in combinations(range(len(x)), size):
        vertex = solve_square([x[index] for index in indices], [y[index] for index in indices])
        if vertex is not None:
            vertices.add(vertex)
    if not vertices:
        return None

    fits = []
    for tau in map(Fraction, levels):
        losses = {}
        for vertex in vertices:
            residuals = [target - dot(row, vertex) for row, target in zip(x, y)]
            losses[vertex] = sum(max(tau * residual, (tau - 1) * residual) for residual in residuals)
        optimum = min(losses.values())
        best = [vertex for vertex, loss in losses.items() if loss == optimum]
        if len(best) != 1:
            raise RuntimeError(f"Fixture non univoca: {model} tau={tau}, soluzioni {best}")
        fits.append((tau, best[0], optimum))
    return fits


def report(rows, fits):
    return {
        "n": len(rows),
        "quantiles": [
            {"tau": float(tau), "beta": list(map(float, beta)), "loss": float(loss)}
            for tau, beta, loss in fits
        ],
    }


def predict(rows, fits):
    result = {}
    for row in rows:
        status = "ok"
        values = [None] * len(fits)
        crossing = False
        if not row["X"] or not row["Dose $"]:
            status = "missing"
        elif row["Dose $"] not in ("A", "B"):
            status = "unseen_level"
        else:
            x = design(row, "categorica")
            exact = [dot(x, beta) for _, beta, _ in fits]
            crossing = any(right < left for left, right in zip(exact, exact[1:]))
            values = list(map(float, exact))
        result[row["ID"]] = {"status": status, "values": values, "crossing": crossing}
    return result


def reference():
    numeric = read("numerica")
    category = read("categorica")
    categorical_fits = fit(category, "categorica", ("0.35", "0.65"))
    category_report = report(category, categorical_fits)
    category_report["predictions"] = predict(read("previsioni"), categorical_fits)
    assert fit(read("collineare"), "collineare", ("0.5",)) is None
    return {
        "numerica": report(numeric, fit(numeric, "numerica", ("0.2", "0.5", "0.8"))),
        "categorica": category_report,
        "sola_intercetta": report(numeric, fit(numeric, "sola_intercetta", ("0.5",))),
        "collineare": {"status": "rank_deficient"},
    }


if __name__ == "__main__":
    print(json.dumps(reference(), ensure_ascii=False, indent=2))
