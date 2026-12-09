"""Bridge between the MANOVA and the delivered verifier (tests/data/manova/verifica.py).

The verifier reads one CSV with the headers ``Case,Term,Statistic,Df,Value,F,NumDf,DenDf,P``, one row per case, term
and statistic, with the identifiers of ``atteso.csv`` and the decimal point. This module normalizes the "MANOVA
tests" sheet (as the engine writes it, or as Trama exports it in English or Italian) into that CSV without
recalculating anything: it renames the headers and copies the cells. The only convention it adds is the sign of Df:
the R reference of the factorial case comes from ``anova(reduced, full)``, which prints the difference of the
residual degrees of freedom (−q), while ``summary.manova`` of the one-factor case prints q.
"""
import csv
from pathlib import Path

import pandas as pd

from analisi import manova as mv
from analisi.manova_text import HEADERS

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "manova"
COLUMNS = ("Case", "Term", "Statistic", "Df", "Value", "F", "NumDf", "DenDf", "P")
SHEET_TO_VERIFIER = {"Term": "Term", "Df": "Df", "Statistic": "Statistic", "Value": "Value", "Approx. F": "F",
                     "Num df": "NumDf", "Den df": "DenDf", "p": "P"}
ITALIAN = {italian: english for english, (_en, italian) in HEADERS.items()}

ONE_FACTOR = {mv.RESPONSES: ["R1", "R2", "R3"], mv.FACTOR_A: "Gruppo", mv.FACTOR_B: None, mv.COVARIATES: [],
              mv.ID: "id", mv.STATISTIC: mv.ALL}
FACTORIAL = {**ONE_FACTOR, mv.FACTOR_B: "Regime", mv.INTERACTION: True, mv.COVARIATES: ["Dose"]}
CASES = {"un-fattore": ("fattoriale", ONE_FACTOR), "due-fattori-dose": ("fattoriale", FACTORIAL)}
# Further R references (oracolo_casi.R -> atteso_casi.csv, Df = q): the sheet and the recipe of each case.
EXTRA = {
    "senza-covariate": ("fattoriale", {**FACTORIAL, mv.COVARIATES: []}),
    "additivo": ("fattoriale", {**FACTORIAL, mv.INTERACTION: False}),
    "ordine-invertito": ("fattoriale", {**FACTORIAL, mv.RESPONSES: ["R3", "R2", "R1"]}),
    "unita-riscalate": ("riscalato", {**FACTORIAL, mv.COVARIATES: ["Dose"]}),
    "un-fattore-dose": ("fattoriale", {**ONE_FACTOR, mv.COVARIATES: ["Dose"]}),
}


def frame(name):
    """A delivered worksheet as Trama imports it: blank cells missing, numbers as float, text as text."""
    if name == "riscalato":
        data = frame("fattoriale")
        return data.assign(R1=data["R1"] * 1e6, R2=data["R2"] * 1e-6, Dose=data["Dose"] * 1000)
    return pd.read_csv(DATA / "dati" / f"{name}.csv", na_values=[""], keep_default_na=False)


def recipe(case, statistic=mv.ALL):
    _sheet, options = {**CASES, **EXTRA}[case]
    return {**options, mv.STATISTIC: statistic}


def _english(header):
    header = str(header)
    return ITALIAN.get(header, header)


def _number(text):
    text = str(text).strip()
    if text.count(",") == 1 and "." not in text:
        text = text.replace(",", ".")
    return text


def rows(case, tests):
    """Verifier rows of one case from a tests sheet (a frame with English or Italian headers, cells as written)."""
    tests = tests.rename(columns=_english)
    out = []
    for _index, record in tests.iterrows():
        row = {"Case": case}
        for sheet_name, name in SHEET_TO_VERIFIER.items():
            value = record[sheet_name]
            row[name] = value if name in ("Term", "Statistic") else _number(value)
        if case not in ("un-fattore",) and case in CASES:
            row["Df"] = _negative(row["Df"])
        out.append(row)
    return out


def _negative(text):
    text = str(text)
    return text[1:] if text.startswith("-") else "-" + text


def write(path, found):
    """``found``: {case: tests sheet}. Writes the verifier CSV and returns its path."""
    path = Path(path)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=COLUMNS)
        writer.writeheader()
        for case, tests in found.items():
            for row in rows(case, tests.astype(object).map(_text)):
                writer.writerow(row)
    return path


def _text(value):
    """A cell as an export writes it: every digit (repr) for floats, the text otherwise."""
    if isinstance(value, float):
        return repr(value)
    return str(value)


def engine_tests(case):
    sheet, _options = {**CASES, **EXTRA}[case]
    return mv.run(frame(sheet), recipe(case))[0][mv.TESTS]


__all__ = ["CASES", "EXTRA", "engine_tests", "frame", "recipe", "rows", "write"]
