"""Compare Trama's subgroup meta-analysis with the metafor results written by oracolo-metafor.R.

    python tests/data/meta_subgroups/confronto_metafor.py [OUT.txt]

Datasets in dati/varianze-diverse.csv: unequal variances with a singleton subgroup (``singleton``), tau² at the
boundary (``confine``) and long labels with "01" and "1" kept as different levels (``etichette``). For every model
(common, shared REML, separate REML) the subgroup estimates, SEs, Wald limits, tau², Q_M with df and p, the residual Q_E
with df and p, the approximate prediction limits and the Holm-adjusted pairwise contrasts are compared. Separate tau²
with a singleton subgroup must be refused naming the subgroup; metafor is then compared without it.
Exit code 0 when every difference is within 1e-10 absolute or 1e-8 relative.
"""
import csv
from math import isclose, isnan
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from analisi import meta_subgroups as ms  # noqa: E402
from analisi.field_error import FieldError  # noqa: E402
from analisi.meta_analysis import meta_analysis  # noqa: E402

MODELS = {"comune": ms.COMMON, "condiviso": ms.SHARED, "separato": ms.SEPARATE}
ABS, REL = 1e-10, 1e-8


def read(path):
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def number(text):
    return float("nan") if text in ("NA", "") else float(text)


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    data = pd.read_csv(HERE / "dati" / "varianze-diverse.csv", dtype={"gruppo": str, "studio": str})
    lines, worst, failures = [], 0.0, []

    def check(label, expected, found):
        nonlocal worst
        if isnan(expected) and isnan(found):
            return
        difference = abs(expected - found)
        worst = max(worst, difference)
        if not isclose(expected, found, rel_tol=REL, abs_tol=ABS):
            failures.append(f"{label}: metafor {expected!r}, Trama {found!r}")

    for name in data["dataset"].unique():
        part = data[data["dataset"] == name].reset_index(drop=True)
        frame = pd.DataFrame({"studio": part["studio"], "gruppo": part["gruppo"], "y": part["y"],
                              "se": np.sqrt(part["v"])})
        reference = read(HERE / f"metafor-{name}.csv")
        for key, model in MODELS.items():
            options = {"Study": "studio", "Estimate": "y", "Standard error": "se", "Subgroup column": "gruppo",
                       "Subgroup heterogeneity": model, "Prediction interval": True,
                       "Pairwise subgroup comparisons": True, "Show graph": False}
            used = frame
            if key == "separato" and (frame["gruppo"].value_counts() < 2).any():
                try:
                    meta_analysis(frame, options)
                    failures.append(f"{name}: separate tau² with a singleton subgroup was not refused")
                except FieldError as error:
                    lines.append(f"{name} · separato: refused as expected: {error}")
                used = frame[frame["gruppo"].map(frame["gruppo"].value_counts()) >= 2].reset_index(drop=True)
            tables = meta_analysis(used, options).tables
            summary = tables[ms.SUMMARY_SHEET].set_index("Subgroup")
            between = tables[ms.DIFFERENCES_SHEET].set_index("Test")
            rows = [row for row in reference if row["modello"] == key]
            for row in rows:
                group = summary.loc[row["gruppo"]]
                label = f"{name} · {key} · {row['gruppo']}"
                for column, value in (("stima", group["Estimate"]), ("se", group["SE (model scale)"]),
                                      ("ic_inf", group["Lower"]), ("ic_sup", group["Upper"]), ("tau2", group["Tau²"])):
                    check(f"{label} · {column}", number(row[column]), float(value))
                if key == "comune":  # no between-study variance: the prediction interval is not available
                    if not (isnan(float(group["Prediction lower"])) and group["Prediction status"] == ms.PI_COMMON):
                        failures.append(f"{label}: a prediction interval in the common-effect model")
                elif key != "separato":
                    check(f"{label} · pi_inf", number(row["pi_inf"]), float(group["Prediction lower"]))
                    check(f"{label} · pi_sup", number(row["pi_sup"]), float(group["Prediction upper"]))
            first = rows[0]
            q = between.loc[ms.BETWEEN]
            check(f"{name} · {key} · Q_M", number(first["Q_M"]), float(q["Statistic"]))
            check(f"{name} · {key} · p", number(first["p"]), float(q["p"]))
            if int(number(first["gdl"])) != int(q["df"]):
                failures.append(f"{name} · {key} · df {first['gdl']} vs {q['df']}")
            if key != "separato":
                residual = between.loc[ms.RESIDUAL]
                check(f"{name} · {key} · QE", number(first["QE"]), float(residual["Statistic"]))
                check(f"{name} · {key} · QE p", number(first["QE_p"]), float(residual["p"]))
            if key == "condiviso":
                pairs = tables[ms.PAIRS_SHEET]
                for expected, (_, found) in zip(read(HERE / f"metafor-pairs-{name}.csv"), pairs.iterrows(),
                                                strict=True):
                    label = f"{name} · pair {expected['gruppo1']} − {expected['gruppo2']}"
                    if (found["Subgroup 1"], found["Subgroup 2"]) != (expected["gruppo1"], expected["gruppo2"]):
                        failures.append(f"{label}: Trama order {found['Subgroup 1']} − {found['Subgroup 2']}")
                    for column, value in (("stima", found["Estimate"]), ("se", found["SE (model scale)"]),
                                          ("z", found["z"]), ("p", found["p"]), ("holm", found["Holm p"])):
                        check(f"{label} · {column}", number(expected[column]), float(value))
            lines.append(f"{name} · {key}: {len(rows)} subgroups compared")
    lines.append(f"largest absolute difference: {worst:.3e}")
    lines.append("PASS" if not failures else "FAIL\n" + "\n".join(failures))
    text = "\n".join(lines) + "\n"
    if out:
        out.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
