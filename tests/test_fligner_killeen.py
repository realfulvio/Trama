"""Fligner–Killeen on the ordinary one-way ANOVA diagnostics tab."""
import json
import subprocess
import unittest
from pathlib import Path

import pandas as pd

from analisi import inference, variance_assumptions
from analisi.additional import extra_analysis
from analisi.workbench import analyse

PACKET = Path("/tmp/grok-129/fligner/Grok-01-Fligner-Killeen")
DATA = Path(__file__).parent / "data" / "fligner_killeen"
METHOD = "One-way ANOVA"


def _frame(name):
    return pd.read_csv(DATA / f"{name}.csv")


def _options(**extra):
    options = {"Response": "Y", "Group": "Group", "Method": "Ordinary", "Post-hoc": "None",
               variance_assumptions.FLIGNER: True}
    options.update(extra)
    return options


def _payload(name, **extra):
    result = analyse(METHOD, _frame(name), _options(**extra))
    sheet = result.tables[variance_assumptions.SHEET]
    row = sheet.loc[sheet["Test"] == variance_assumptions.FLIGNER_NAME].iloc[0]
    groups = result.tables[variance_assumptions.GROUPS]
    reason = str(row["Reason"])
    if "fewer than 2" in reason:
        state = "gruppo_insufficiente"
    elif "no variance" in reason:
        state = "varianza_nulla"
    else:
        state = "ok"
    body = {"stato": state, "n": int(groups["N"].sum()), "gruppi": [str(label) for label in groups["Group"]]}
    if state == "ok":
        body.update({"chi2": float(row["Statistic"]), "df": int(row["df1"]), "p": float(row["p"])})
    else:
        body.update({"chi2": None, "df": None, "p": None})
        assert pd.isna(row["df1"]) and pd.isna(row["df2"]) and pd.isna(row["Statistic"])
    assert pd.isna(row["df2"])
    return body, result


class FlignerKilleenTests(unittest.TestCase):
    def test_oracle_contract(self):
        payload = {name: _payload(name)[0] for name in
                   ("asimmetrico", "gruppo-costante", "pareggi", "singoletto", "tutti-costanti")}
        target = Path("/tmp/fligner-risultato.json")
        target.write_text(json.dumps(payload), encoding="utf-8")
        completed = subprocess.run(["/usr/bin/python3", str(PACKET / "verifica.py"), str(target)],
                                   cwd=PACKET, capture_output=True, text=True)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)

    def test_the_anova_fit_is_unchanged_and_happens_once(self):
        frame = _frame("asimmetrico")
        calls = {"n": 0}
        original = inference.one_way_anova

        def counted(*args, **kwargs):
            calls["n"] += 1
            return original(*args, **kwargs)

        inference.one_way_anova = counted
        try:
            with_check = analyse(METHOD, frame, _options())
            without = analyse(METHOD, frame, _options(**{variance_assumptions.FLIGNER: False}))
        finally:
            inference.one_way_anova = original
        self.assertEqual(calls["n"], 2)
        pd.testing.assert_frame_equal(with_check.tables["ANOVA"], without.tables["ANOVA"])
        self.assertNotIn(variance_assumptions.SHEET, without.tables)
        both = analyse(METHOD, frame, _options(**{variance_assumptions.BROWN: True,
                                                   variance_assumptions.BARTLETT: True}))
        names = both.tables[variance_assumptions.SHEET]["Test"].tolist()
        self.assertEqual(names, [variance_assumptions.BROWN_NAME, variance_assumptions.BARTLETT_NAME,
                                 variance_assumptions.FLIGNER_NAME])

    def test_welch_ignores_the_check(self):
        result = analyse(METHOD, _frame("asimmetrico"),
                         _options(**{"Method": "Welch", "Post-hoc": "Games–Howell"}))
        self.assertNotIn(variance_assumptions.SHEET, result.tables)

    def test_fifty_thousand_rows(self):
        import time
        import tracemalloc
        generator = __import__("numpy").random.default_rng(1)
        groups = __import__("numpy").repeat(__import__("numpy").arange(8), 6250)
        values = generator.normal(size=50_000) * (1 + groups)
        frame = pd.DataFrame({"Y": values, "Group": groups.astype(str)})
        tracemalloc.start()
        started = time.perf_counter()
        variance_assumptions.sheets(frame, "Y", "Group", {variance_assumptions.FLIGNER: True, "Method": "Ordinary"})
        check_seconds = time.perf_counter() - started
        _, check_peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        calls = {"n": 0}
        original = inference.one_way_anova

        def counted(*args, **kwargs):
            calls["n"] += 1
            return original(*args, **kwargs)

        inference.one_way_anova = counted
        tracemalloc.start()
        started = time.perf_counter()
        try:
            extra_analysis(METHOD, frame, _options(**{"Post-hoc": "None"}))
        finally:
            inference.one_way_anova = original
        recipe_seconds = time.perf_counter() - started
        _, recipe_peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        self.assertEqual(calls["n"], 1)
        Path("/tmp/fligner-benchmark.txt").write_text(
            f"check {check_seconds:.3f} s peak {check_peak} bytes\n"
            f"recipe {recipe_seconds:.3f} s peak {recipe_peak} bytes fits {calls['n']}\n",
            encoding="utf-8")
        self.assertLess(check_seconds, 30)
        self.assertLess(recipe_seconds, 60)
