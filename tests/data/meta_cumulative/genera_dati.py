"""Synthetic studies with unequal standard errors for the metafor check of the cumulative meta-analysis.

    python -I tests/data/meta_cumulative/genera_dati.py   # rewrites dati/varianze-diverse.csv (fixed seed)

Three datasets in one CSV (``dataset`` column): ``eterogeneo`` (14 differences, tau = 0.35, years with ties),
``rapporti`` (11 ratios, the SE is the SE of ln(ratio)) and ``confine`` (9 homogeneous differences: tau² = 0 at the
boundary on several prefixes). Values are written with repr, so R and Python read the same doubles.
"""
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent


def main():
    rng = np.random.default_rng(20261213)
    lines = ["dataset,studio,anno,y,se"]
    for name, count, tau, ratio in (("eterogeneo", 14, .35, False), ("rapporti", 11, .25, True),
                                    ("confine", 9, 0.0, False)):
        se = rng.uniform(.08, .6, count)
        y = .4 + rng.normal(0, tau, count) + rng.normal(0, se) if tau else .4 + rng.normal(0, se * .35)
        years = rng.integers(2001, 2001 + count // 2 + 1, count)  # ties on purpose
        for index in range(count):
            value = float(np.exp(y[index])) if ratio else float(y[index])
            lines.append(f"{name},S{index + 1:02d},{int(years[index])},{value!r},{float(se[index])!r}")
    (HERE / "dati" / "varianze-diverse.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
