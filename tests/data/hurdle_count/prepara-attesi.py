"""Read the independent R output and attach the expected validation outcomes."""

import csv
import json
from collections import defaultdict
from math import isclose
from pathlib import Path

ROOT = Path(__file__).resolve().parent

INVALID_PREDICTIONS = {
    "livello-nuovo": "unknown_level",
    "esposizione-nulla": "invalid_exposure",
    "z-manca": "missing_predictor",
}


def main():
    by_family = defaultdict(lambda: defaultdict(dict))
    with (ROOT / "riferimento-r.tsv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            by_family[row["model"]][row["section"]][row["key"]] = float(row["value"])
    results = {}
    for family, sections in by_family.items():
        summary = sections["model"]
        for key in ("n", "n_positive"):
            summary[key] = int(summary[key])
        if family == "poisson":
            summary["alpha"] = None
        predictions = []
        for label in ("piano-a", "piano-b", "piano-c"):
            row = sections[label]
            mass = [row[f"p{k}"] for k in range(6)]
            assert isclose(sum(mass) + row["tail"], 1.0, abs_tol=1e-12)
            assert isclose(row["p_positive"] * row["mean_positive"], row["mean"], abs_tol=1e-12)
            predictions.append({
                "id": label, "status": "ok",
                "p_positive": row["p_positive"], "mean_positive": row["mean_positive"],
                "mean": row["mean"], "mass": mass, "tail": row["tail"],
            })
        for label, status in INVALID_PREDICTIONS.items():
            predictions.append({
                "id": label, "status": status, "p_positive": None, "mean_positive": None,
                "mean": None, "mass": None, "tail": None,
            })
        results[family] = {
            "status": "ok", **summary, "positive_beta": sections["positive_beta"],
            "count_beta": sections["count_beta"], "predictions": predictions,
        }
    results.update({
        "solo-zeri": {"error": "no_positive"},
        "separazione": {"error": "separation"},
        "positivi-unitari": {"error": "positive_boundary"},
        "conteggio-frazionario": {"error": "noninteger_count", "source_row": 13},
    })
    output = json.dumps(results, ensure_ascii=False, indent=2, allow_nan=False)
    (ROOT / "atteso.json").write_text(output + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
