"""Run the extended ANCOVA recipe on the synthetic cases and compare every table with the base-R oracle.

``python tests/ancova_extended_reference.py`` prints one line per table and exits non-zero on a mismatch.
The expected tables are in ``tests/data/ancova-extended/attesi`` and ``Rscript oracolo.R`` (run from
that folder) checks them against an independent ``lm`` fit. Columns and keys are matched by name, never by
position, so the labels on screen, the decimals shown and the order of the rows play no part.
Tolerance: 1e-8 absolute and 1e-7 relative.
"""
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from analisi.workbench import analyse  # noqa: E402

DATA = Path(__file__).resolve().parent / "data" / "ancova-extended"
ABSOLUTE, RELATIVE = 1e-8, 1e-7
CELLS = ("A0/B0", "A0/B1", "A1/B0", "A1/B1")


def term(covariates, factors=()):
    return {"Covariates": list(covariates), "Factors": list(factors)}


TERMS = [term(["X"], ["A"]), term(["X"], ["B"]), term(["X"], ["A", "B"]),
         term(["Z"], ["A"]), term(["Z"], ["B"]), term(["Z"], ["A", "B"]), term(["X", "Z"])]


def worksheet(case):
    """The case with the excluded cell of ``Usa`` left empty, as the application does for an excluded cell."""
    data = pd.read_csv(DATA / "casi" / f"{case}.csv")
    data.loc[data["Usa"] != 1, "Y"] = np.nan
    return data


def recipe(**extra):
    options = {"Response": "Y", "Factors": ["A", "B"], "Interaction order": 2, "Covariates": ["X", "Z"],
               "Covariate references": {"X": 0, "Z": 0}, "Covariate terms": TERMS,
               "Simple slopes": True, "Simple slope covariate": "X", "Simple slope factors": ["A", "B"],
               "Simple slope held values": {"Z": [-0.5, 0.5]}, "Simple slope comparison": "All pairs",
               "Simple slope comparison factor": "A",
               "Prediction profile": True, "Profile covariate": "X", "Profile group factors": ["A", "B"],
               "Profile held values": {"Z": [-0.5, 0.5]}, "Profile grid points": 3,
               "Profile X minimum": -1, "Profile X maximum": 1,
               "Estimated marginal means": True, "Marginal mean factors": ["A"],
               "Marginal mean covariate values": {"X": [0], "Z": [-0.5, 0.5]}}
    options.update(extra)
    return options


def compare(label, got, want, keys, report):
    """Match rows of ``got`` and ``want`` on ``keys`` and compare every other expected column."""
    want = want.copy()
    got = got.reset_index(drop=True).copy()
    def text(column):
        if pd.api.types.is_numeric_dtype(column):
            return column.map(lambda v: format(float(v), ".10g"))
        return column.astype(str)

    for key in keys:
        got[key], want[key] = text(got[key]), text(want[key])
    got = got.set_index(keys)
    want = want.set_index(keys)
    failures = []
    if set(got.index) != set(want.index) or len(got) != len(want):
        failures.append(f"{label}: keys differ: {sorted(set(want.index) ^ set(got.index))[:4]}")
    for column in want.columns:
        for key in want.index:
            if key not in got.index or column not in got.columns:
                continue
            a, b = float(got.loc[key, column]), float(want.loc[key, column])
            if not np.isclose(a, b, rtol=RELATIVE, atol=ABSOLUTE):
                failures.append(f"{label}: {key} {column}: got {a!r} expected {b!r}")
    report.append((label, failures))


def check_case(case, frame=None, options=None):
    """Compare every table of one case with its oracle. ``frame`` and ``options`` default to the case and the
    recipe of this module; a saved project passes its own worksheet and recipe."""
    report = []
    result = analyse("Multifactor ANOVA", worksheet(case) if frame is None else frame,
                     recipe() if options is None else options)
    tables = result.tables
    expected = lambda name: pd.read_csv(DATA / "attesi" / f"{case}-{name}.tsv", sep="\t")
    anova = tables["ANOVA (type III)"]
    fit = expected("fit")
    residual = anova.loc["Residual"]
    failures = []
    if int(residual["df"]) + int(fit.loc[0, "rank"]) != int(fit.loc[0, "n"]):
        failures.append("n and rank do not add up to the residual df")
    if int(residual["df"]) != int(fit.loc[0, "df"]):
        failures.append(f"residual df {residual['df']} != {fit.loc[0, 'df']}")
    if not np.isclose(float(residual["SS"]), float(fit.loc[0, "SSE"]), rtol=RELATIVE, atol=ABSOLUTE):
        failures.append(f"SSE {residual['SS']!r} != {fit.loc[0, 'SSE']!r}")
    report.append((f"{case} fit", failures))
    # Four one-degree-of-freedom Type III tests of the oracle, by the names of the terms
    wanted = expected("termini")
    labels = ["X × A", "X × B", "X × A × B", "X × Z"]
    rows = pd.DataFrame({"term": labels, "df_num": 1, "df_den": wanted["df_den"].to_numpy(),
                         "F": anova.loc[labels, "F"].to_numpy(), "p": anova.loc[labels, "p"].to_numpy()})
    rows["key"] = labels
    target = wanted.copy()
    target["key"] = labels
    compare(f"{case} termini", rows.drop(columns="term"), target.drop(columns="term"), ["key"], report)
    # Means: oracle uses X = 0 and Z = ±0.5
    sheet = tables["Estimated marginal means"]
    sheet = sheet.rename(columns={"Estimate": "estimate", "CI low": "lower", "CI high": "upper", "t": "t"})
    wanted = expected("medie")
    got = sheet.assign(t=sheet["estimate"] / sheet["SE"])
    got["p"] = 2 * pd.Series(__import__("scipy").stats.t.sf(np.abs(got["t"]), got["df"]))
    got = got.rename(columns={"X": "X"})
    compare(f"{case} medie", got.loc[:, ["A", "Z", "estimate", "SE", "df", "t", "p", "lower", "upper"]],
            wanted, ["A", "Z"], report)
    slopes = tables["Simple slopes"].copy()
    slopes["cell"] = slopes["A"] + "/" + slopes["B"]
    slopes = slopes.rename(columns={"Slope": "estimate", "CI low": "lower", "CI high": "upper"})
    compare(f"{case} pendenze", slopes.loc[:, ["cell", "Z", "estimate", "SE", "df", "t", "p", "lower", "upper"]],
            expected("pendenze"), ["cell", "Z"], report)
    differences = tables["Simple slope comparisons"].rename(columns={
        "Estimate": "estimate", "CI low": "lower", "CI high": "upper", "Holm p": "Holm"})
    compare(f"{case} differenze", differences.loc[:, ["B", "Z", "estimate", "SE", "df", "t", "p", "lower", "upper", "Holm"]],
            expected("differenze"), ["B", "Z"], report)
    profile = tables["Prediction profile"]
    profile = profile[profile["Row type"] == "Profile"].copy()
    profile["cell"] = profile["A"] + "/" + profile["B"]
    profile = profile.rename(columns={"Fit": "fit", "Mean low": "mean_low", "Mean high": "mean_high",
                                      "Prediction low": "prediction_low", "Prediction high": "prediction_high"})
    compare(f"{case} profili", profile.loc[:, ["cell", "Z", "X", "fit", "mean_low", "mean_high", "prediction_low",
                                              "prediction_high"]], expected("profili"), ["cell", "Z", "X"], report)
    return report


def check_singular():
    data = worksheet("singolare")
    try:
        analyse("Multifactor ANOVA", data, recipe())
    except Exception as error:  # noqa: BLE001
        return [("singolare", [] if "repeats" in str(error) or "rank" in str(error) else [f"unexpected: {error}"])]
    return [("singolare", ["no error for the collinear case"])]


def main():
    report = [*check_case("bilanciato"), *check_case("sbilanciato"), *check_singular()]
    bad = 0
    for label, failures in report:
        print(("FAIL " if failures else "ok   ") + label)
        for line in failures:
            print("     " + line)
        bad += bool(failures)
    print("PASS" if not bad else f"{bad} table(s) differ")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
