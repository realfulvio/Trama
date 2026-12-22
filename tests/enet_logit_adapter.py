"""Acceptance adapter of the binary elastic net logistic regression: the delivered verifier's JSON, read from result
tables.

``python tests/enet_logit_adapter.py FOLDER`` imports the delivered CSV files with the application's own reader
(``analisi.data.load_tables``), runs the five cases of ``tests/data/enet_logit/INIZIA-QUI.md`` through
``analisi.workbench.analyse`` (the calculation the application's worker runs) and writes ``FOLDER/motore.json``. Then

    python tests/data/enet_logit/verifica.py FOLDER/motore.json

``case(tables, grid)`` turns the result tables of one case into the JSON structure; the Qt tests and the smoke call it on
the tables the window shows and on the elements of its linked graph. It only renames and reorders: every number is the
double of the result table (no rounding, nothing recomputed). The log-losses are listed in the order of the recipe's grid
(the comparison sheet lists λ ascending); the probabilities are keyed by the row label of the prediction sheet, null when
the row has no probability. Keys are those of ``atteso.json``; they do not depend on the language of the window (the
tables are the canonical English frames).
"""
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analisi import enet_logit as engine  # noqa: E402

DATA = ROOT / "tests" / "data" / "enet_logit"
GRID = [0.125, 0.5, 2.0, 8.0, 32.0]
EXTERNAL, UPDATED = "esterno", "aggiornato"
CASES = ("fisso", "cv", "forte", "modifica", "ridge")


def read(name):
    from analisi.data import load_tables
    tables = load_tables(DATA / "dati" / f"{name}.csv")
    return next(iter(tables.values()))


def recipe(case, sheet=EXTERNAL):
    """The recipe of one case of the package (the same for the engine, the dialog and the smoke)."""
    options = {engine.RESPONSE: "Y", engine.EVENT: "1", engine.PREDICTORS: ["X", "Z"], engine.ROW_LABELS: "ID"}
    if case == "fisso":
        options.update({engine.ALPHA: 0.5, engine.CHOICE: engine.FIXED, engine.LAMBDA: 2.0})
    elif case == "forte":
        options.update({engine.ALPHA: 0.75, engine.CHOICE: engine.FIXED, engine.LAMBDA: 32.0})
    elif case == "ridge":
        options.update({engine.ALPHA: 0.0, engine.CHOICE: engine.FIXED, engine.LAMBDA: 2.0})
    else:  # cv, modifica
        options.update({engine.ALPHA: 0.5, engine.CHOICE: engine.CROSS_VALIDATION, engine.LAMBDAS: list(GRID),
                        engine.ASSIGNMENT: engine.COLUMN, engine.FOLD_COLUMN: "Fold"})
    if sheet:
        options.update({engine.SHEET: sheet, engine.COLUMNS: {"X": "X", "Z": "Z"}, engine.SHEET_LABELS: "ID"})
    return options


def _tables(result):
    return result.tables if hasattr(result, "tables") else result


def _number(value):
    value = float(value)
    return None if math.isnan(value) else value


def case(result, grid=GRID):
    """The structure of one case of atteso.json from its result tables."""
    tables = _tables(result)
    summary = tables[engine.SUMMARY]
    chosen = float(summary.loc[summary["Item"] == "Lambda", "Value"].iloc[0])
    coefficients = tables[engine.COEFFICIENTS]
    losses = []
    if engine.COMPARISON in tables:
        comparison = tables[engine.COMPARISON]
        by_lambda = {float(value): float(loss) for value, loss in zip(comparison["λ"], comparison["Mean log-loss"])}
        losses = [by_lambda[float(value)] for value in grid]
    external = tables[engine.EXTERNAL]
    identity = external["Label"] if "Label" in external.columns else external["Source row"].astype(str)
    return {"lambda_scelto": chosen, "logloss_cv": losses,
            "coefficienti": [float(value) for value in coefficients["Coefficient"]],
            "probabilita": {str(name): _number(value) for name, value in zip(identity, external["P(event)"])}}


def _shown(model, row, column):
    """A number as the window shows it (Italian decimal comma accepted); None for an empty cell."""
    text = model.display_text(row, column).strip().replace(",", ".")
    return float(text) if text else None


def from_window(window, index, graph=None, grid=GRID):
    """The structure of one case read from what the window shows: the result sheets of run ``index`` (the text of
    their cells, every digit on screen) and, for a cross-validated case, the log-loss line and the chosen λ of the
    linked graph ``graph`` (the run index of the graph sheet). Nothing is taken from the engine's frames but the
    position of a row or a column."""
    run = window.project.runs[index]
    tables = run.result.tables
    window.open_sheet(("result", index))

    def page(title):
        window.result_tabs.setCurrentIndex(list(tables).index(title))
        return window.result_tabs.currentWidget().model(), tables[title]

    model, frame = page(engine.SUMMARY)
    chosen = _shown(model, int((frame["Item"] == "Lambda").to_numpy().nonzero()[0][0]),
                    list(frame.columns).index("Value") + 1)
    model, frame = page(engine.COEFFICIENTS)
    column = list(frame.columns).index("Coefficient") + 1
    coefficients = [_shown(model, row, column) for row in range(len(frame))]
    model, frame = page(engine.EXTERNAL)
    label = list(frame.columns).index("Label") + 1
    probability = list(frame.columns).index("P(event)") + 1
    probabilities = {model.display_text(row, label): _shown(model, row, probability) for row in range(len(frame))}
    losses = []
    if graph is not None:
        from analisi import enet_logit_plot as plot
        window.open_sheet(("graph", graph))
        figure = window.project.runs[graph].result.figure
        line = next(item for item in figure.axes[0].lines if item.get_gid() == plot.GID_LINE)
        by_lambda = {float(x): float(y) for x, y in zip(line.get_xdata(), line.get_ydata())}
        losses = [by_lambda[float(value)] for value in grid]
        marked = getattr(figure, plot.ATTR_DATA)["chosen"]
        if marked != chosen:
            raise AssertionError(f"graph marks λ = {marked}, the summary says {chosen}")
    return {"lambda_scelto": chosen, "logloss_cv": losses, "coefficienti": coefficients,
            "probabilita": probabilities}


def run():
    from analisi.workbench import analyse
    data, external, updated = read("stima"), read(EXTERNAL), read(UPDATED)
    out = {}
    for name in ("fisso", "cv", "forte", "modifica", "ridge"):
        sheet = updated if name == "modifica" else external
        out[name] = case(analyse(engine.METHOD, data, recipe(name), join_data=sheet))
    return out


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")
    target.mkdir(parents=True, exist_ok=True)
    path = target / "motore.json"
    path.write_text(json.dumps(run(), ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    print(path)
