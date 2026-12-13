"""Acceptance adapter of the HC3 robust inference: the keys of the delivered ``atteso.json``, from real tables.

``python tests/anova_hc3_adapter.py [OUT.json]`` reads the delivered CSV files as the text import of the application
does, runs the Multifactor ANOVA with ``Robust inference = HC3`` and the planned contrast A0·B0 − A1·B2 through
``analisi.workbench.analyse`` (the calculation the Qt worker runs), and writes the JSON that
``tests/data/anova_hc3/verifica.py`` checks (default ``risultato-motore.json`` in the current folder).

``case(tables)`` turns the result tables of one run into the values of one case: the Qt test and the smoke call it on
the tables of the window or on the CSV files exported from it. The classical N, residual df and residual SS come from
the classical table; F, p and df of the terms from ``HC3 Wald tests``; the contrast from ``HC3 planned contrasts``;
the status from ``Robust inference summary``. For unit leverage the numeric robust sheets must be absent. This is a
test adapter, not an export of the application. Keys are those of ``atteso.json`` and do not depend on the language.
"""
import importlib.util
import json
import math
from pathlib import Path
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analisi import anova_hc3 as hc3  # noqa: E402

DATA = ROOT / "tests" / "data" / "anova_hc3"
METHOD = "Multifactor ANOVA"
CLASSICAL = "ANOVA (type III)"
FILES = {"unbalanced": "sbilanciata", "unit_leverage": "leva-unitaria"}
CONTRAST = "A0 B0 − A1 B2"
STATUSES = {hc3.OK: "ok", hc3.UNIT_LEVERAGE: "unit_leverage", hc3.NON_FINITE: "non_finite",
            hc3.DEGENERATE: "degenerate"}
TERMS = {"A": "A", "B": "B", "A:B": "A:B"}


def frame(name):
    """A delivered CSV as a worksheet: factors as text, the response numeric."""
    return pd.read_csv(DATA / f"{name}.csv", dtype={"A": object, "B": object})


def recipe(alpha=0.05):
    """The recipe of the acceptance cases, as the dialog writes it."""
    return {"Response": "Y", "Factors": ["A", "B"], "Interaction order": 2, hc3.KEY: hc3.HC3,
            "Planned contrast factors": ["A", "B"],
            "Planned contrasts": [{"name": CONTRAST, "weights": [{"levels": ["A0", "B0"], "coefficient": 1.0},
                                                                 {"levels": ["A1", "B2"], "coefficient": -1.0}]}],
            "Planned contrast correction": "Holm", "Planned contrast alpha": alpha}


def _number(value):
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    value = float(value) if not isinstance(value, str) else float(value.replace(",", "."))
    return None if math.isnan(value) else value


def _column(table, name, index=None):
    """A column of a frame read from the window (column) or exported (the index may come back as a column)."""
    if name in table.columns:
        return table[name]
    if index is not None and table.index.name == name:
        return pd.Series(table.index, index=table.index)
    raise KeyError(name)


def _summary(table):
    """``Item`` → ``Value`` of the summary sheet, from the frame of the window or of its CSV."""
    if "Item" in table.columns:
        return dict(zip(table["Item"], table["Value"]))
    return dict(zip(table.index, table["Value"]))


def case(tables):
    """The values of one case from its result tables (frames of the window, or read back from exported CSV)."""
    classical = tables[CLASSICAL]
    terms = classical["Term"] if "Term" in classical.columns else pd.Series(classical.index, index=classical.index)
    residual = [position for position, term in enumerate(terms) if str(term) == "Residual"][0]
    summary = _summary(tables[hc3.SUMMARY_SHEET])
    found = {"n": int(_number(summary["N"])), "df_residual": int(_number(classical["df"].iloc[residual])),
             "residual_ss_classical": _number(classical["SS"].iloc[residual]),
             "hc3_status": STATUSES[summary["Status"]]}
    if summary["Status"] != hc3.OK:
        found["hc3_tests"] = None if hc3.WALD_SHEET not in tables and hc3.CONTRAST_SHEET not in tables else "present"
        rows = tables.get(hc3.LEVERAGE_SHEET)
        found["unit_leverage_rows"] = ([int(_number(value)) for value in rows["Worksheet row"]]
                                       if rows is not None else None)
        return found
    wald = tables[hc3.WALD_SHEET]
    found["hc3_tests"] = {TERMS[str(term)]: {"df": int(_number(wald["Numerator df"].iloc[row])),
                                             "f": _number(wald["F"].iloc[row]), "p": _number(wald["p"].iloc[row])}
                          for row, term in enumerate(wald["Term"])}
    contrasts = tables[hc3.CONTRAST_SHEET]
    row = list(contrasts["Contrast"]).index(CONTRAST)
    found["hc3_contrast_A0B0_minus_A1B2"] = {
        "estimate": _number(contrasts["Estimate"].iloc[row]), "se": _number(contrasts["SE"].iloc[row]),
        "lower": _number(contrasts["Pointwise CI low"].iloc[row]),
        "upper": _number(contrasts["Pointwise CI high"].iloc[row]), "p": _number(contrasts["Pointwise p"].iloc[row])}
    return found


def table_frames(result_tables):
    """The engine's frames with the index as a column, as the exported CSV files read back."""
    return {title: (table.reset_index() if table.index.name else table) for title, table in result_tables.items()}


def engine_result():
    from analisi.workbench import analyse
    return {key: case(table_frames(analyse(METHOD, frame(name), recipe()).tables)) for key, name in FILES.items()}


def check(path):
    """``(passed, output)`` of the delivered ``verifica.py`` on a JSON file."""
    # In a portable build sys.executable is the GUI. Call the bundled verifier directly.
    spec = importlib.util.spec_from_file_location("hc3_verifier", DATA / "verifica.py")
    verifier = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(verifier)
    try:
        limits = json.loads((DATA / "tolleranze.json").read_text(encoding="utf-8"))
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
        verifier.compare(expected, json.loads(Path(path).read_text(encoding="utf-8-sig")), "$", **limits)
    except (OSError, ValueError) as error:
        return False, f"FAIL {error}"
    return True, "PASS"


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    path = Path(argv[0]) if argv else Path("risultato-motore.json")
    result = engine_result()
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
    passed, output = check(path)
    print(output)
    leverage = result["unit_leverage"].get("unit_leverage_rows")
    print(f"unit leverage rows: {leverage}")
    return 0 if passed and leverage == [22] else 1


if __name__ == "__main__":
    sys.exit(main())
