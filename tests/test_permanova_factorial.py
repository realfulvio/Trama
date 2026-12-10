"""Factorial PERMANOVA engine: the delivered values, an independent least-squares Freedman–Lane reference on unbalanced
data, the four constructed cases of the delivery (responses on different scales, a level removed by exclusions, only
single-row blocks, permutations beyond the budget), refusals of designs that are not estimable, residual zero, Monte
Carlo reproducibility, cancel, the one-factor PERMANOVA unchanged and the Italian view of the tables.
"""
from itertools import permutations, product
import json
from pathlib import Path
import sys
import threading
import unittest

import numpy as np
import pandas as pd

from analisi import permanova_factorial as pf
from analisi import permanova_factorial_labels as labels
from analisi.field_error import FieldError
from analisi.i18n import set_language

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import permanova_factorial_adapter as adapter  # noqa: E402


def _lstsq_reference(frame, options):
    """Every comparison by independent regressions (numpy lstsq on dummy designs) and every within-block permutation
    of the reduced residuals: (ss_term, ss_residual, pseudo-F, extreme) per comparison key."""
    plan = pf.check_options(frame, options)
    y = plan.values
    n = plan.n
    one = np.ones((n, 1))
    a = np.eye(plan.a)[plan.a_codes][:, 1:]
    b = np.eye(plan.b)[plan.b_codes][:, 1:]
    ab = np.hstack([a[:, [i]] * b[:, [j]] for i in range(a.shape[1]) for j in range(b.shape[1])])
    designs = {"1": one, "A": np.hstack([one, a]), "B": np.hstack([one, b]), "A + B": np.hstack([one, a, b]),
               "A + B + A×B": np.hstack([one, a, b, ab])}

    def fit(x, response):
        coefficients, *_ = np.linalg.lstsq(x, response, rcond=None)
        return response - x @ coefficients

    blocks = [np.flatnonzero(plan.blocks == k) for k in range(len(plan.block_sizes))]
    orders = []
    for choice in product(*(permutations(rows) for rows in blocks)):
        order = np.arange(n)
        for rows, chosen in zip(blocks, choice):
            order[rows] = chosen
        orders.append(order)
    out = {}
    for test in plan.comparisons:
        full, reduced = designs[test.full], designs[test.reduced]
        df_term = np.linalg.matrix_rank(full) - np.linalg.matrix_rank(reduced)
        df_res = n - np.linalg.matrix_rank(full)
        errors = fit(reduced, y)
        fitted = y - errors

        def statistic(response):
            ss_res = np.square(fit(full, response)).sum()
            ss_term = np.square(fit(reduced, response)).sum() - ss_res
            return ss_term, ss_res, (ss_term / df_term) / (ss_res / df_res)

        term, residual, observed = statistic(y)
        extreme = sum(statistic(fitted + errors[order])[2] >= observed - 1e-10 * max(1, observed) for order in orders)
        out[test.key] = (term, residual, observed, int(extreme), len(orders))
    return out


def unbalanced():
    rng = np.random.default_rng(14)
    a = ["p", "p", "q", "q", "r", "r", "p", "q", "r", "p", "q", "r"]
    b = ["u", "v", "u", "v", "u", "v", "v", "u", "v", "u", "v", "u"]
    block = ["k1"] * 4 + ["k2"] * 4 + ["k3"] * 4
    values = rng.normal(size=(12, 3)) * [1.0, 10.0, .1]
    values[:, 0] += np.array([x == "q" for x in a]) * 1.5
    return pd.DataFrame({"ID": [f"u{i}" for i in range(12)], "A": a, "B": b, "Blocco": block,
                         "R1": values[:, 0], "R2": values[:, 1], "R3": values[:, 2]})


def options_for(frame, model, **extra):
    options = {pf.RESPONSES: [c for c in frame.columns if c.startswith("R")], pf.FACTOR_A: "A", pf.FACTOR_B: "B",
               pf.BLOCK: "Blocco", pf.MODEL: model, pf.P_VALUE: pf.EXACT}
    options.update(extra)
    return options


class DeliveredTests(unittest.TestCase):
    def test_atteso_and_vegan(self):
        result = adapter.engine_result()
        expected = json.loads((adapter.DATA / "atteso.json").read_text(encoding="utf-8"))
        self.assertEqual(result["rango-ridotto"], expected["rango-ridotto"])
        for model in ("additivo", "interazione"):
            self.assertEqual(set(result[model]), set(expected[model]))
            for key, values in expected[model].items():
                if key == "n":
                    self.assertEqual(result[model]["n"], values)
                    continue
                for name, value in values.items():
                    found = result[model][key][name]
                    if isinstance(value, int):
                        self.assertEqual(found, value, (model, key, name))
                    else:
                        self.assertAlmostEqual(found, value, delta=1e-10 * max(1, abs(value)), msg=(model, key, name))
        worst, tails = adapter.compare_vegan(result)
        self.assertLessEqual(worst, 1e-10)
        self.assertEqual(tails, [])

    def test_sheets_and_formulas(self):
        sheets, plan, outcomes = pf.run(adapter.frame(), adapter.recipe("interazione"))
        self.assertEqual(list(sheets), [pf.MODEL_SHEET, pf.TERMS_SHEET, pf.DESIGN_SHEET, pf.SETTINGS_SHEET])
        model = sheets[pf.MODEL_SHEET]
        self.assertEqual(model["Model"].tolist(), ["A + B + A × B"])
        self.assertEqual((model["Full model"].iloc[0], model["Reduced model"].iloc[0]), ("A + B + A × B", "1"))
        terms = sheets[pf.TERMS_SHEET]
        self.assertEqual(terms["Term"].tolist(), ["A × B"])  # no main effects in the model with interaction
        self.assertEqual(terms["Reduced model"].tolist(), ["A + B"])
        design = sheets[pf.DESIGN_SHEET]
        cells = design[design["Section"] == pf.CELL]
        self.assertEqual(cells["N"].tolist(), [2.0, 2.0, 3.0, 2.0])
        blocks = design[design["Section"] == pf.BLOCK_ROW]
        self.assertEqual(blocks["Block"].tolist(), ["Blk I", "Blk II", "Blk III"])
        self.assertEqual(blocks["Row permutations"].tolist(), [6.0, 6.0, 6.0])
        settings = sheets[pf.SETTINGS_SHEET]["Value"]
        self.assertIn("Freedman–Lane", settings["Permutation method"])
        self.assertIn("not a partial R²", settings["R²"])
        additive, _plan, _outcomes = pf.run(adapter.frame(), adapter.recipe("additivo"))
        self.assertEqual(additive[pf.TERMS_SHEET]["Term"].tolist(), ["A", "B"])
        self.assertEqual(additive[pf.TERMS_SHEET]["Reduced model"].tolist(), ["B", "A"])
        total = additive[pf.MODEL_SHEET]["SS total"].iloc[0]
        self.assertGreater(abs(additive[pf.TERMS_SHEET]["SS term"].sum() + 40.18181818181818 - total), 1)

    def test_numeric_levels_keep_their_type(self):
        data = adapter.frame().assign(A=lambda d: d["A"].map({"L": 1, "H": 2}))
        sheets, _plan, _outcomes = pf.run(data, adapter.recipe("additivo"))
        cells = sheets[pf.DESIGN_SHEET]
        self.assertEqual(cells["Factor A level"].tolist()[:4], [1, 1, 2, 2])
        self.assertTrue(all(isinstance(v, int) for v in cells["Factor A level"].tolist()[:4]))


class ReferenceTests(unittest.TestCase):
    def test_unbalanced_against_independent_least_squares(self):
        data = unbalanced()
        for model in pf.MODELS:
            options = options_for(data, model)
            reference = _lstsq_reference(data, options)
            _sheets, _plan, outcomes = pf.run(data, options)
            for outcome in outcomes:
                term, residual, f, extreme, total = reference[outcome.comparison.key]
                self.assertAlmostEqual(outcome.ss_term, term, delta=1e-9 * max(1, term))
                self.assertAlmostEqual(outcome.ss_residual, residual, delta=1e-9 * max(1, residual))
                self.assertAlmostEqual(outcome.pseudo_f, f, delta=1e-9 * max(1, f))
                self.assertEqual((outcome.extreme, outcome.permutations), (extreme, total), (model, outcome))
                self.assertEqual(outcome.p, extreme / total)

    def test_monte_carlo_reproducible_and_formula(self):
        data = adapter.frame()
        options = {**adapter.recipe("additivo"), pf.BLOCK: None, pf.P_VALUE: pf.MONTE_CARLO, pf.PERMUTATIONS: 999,
                   pf.SEED: 2 ** 64 - 1}
        first = pf.run(data, options)[2]
        second = pf.run(data, options)[2]
        for one, two in zip(first, second):
            self.assertEqual((one.extreme, one.p), (two.extreme, two.p))
            self.assertEqual(one.p, (one.extreme + 1) / 1000)
            self.assertEqual(one.seed, 2 ** 64 - 1)
        sheets = pf.run(data, options)[0]
        self.assertEqual(sheets[pf.MODEL_SHEET]["Seed"].iloc[0], str(2 ** 64 - 1))
        self.assertEqual(sheets[pf.SETTINGS_SHEET]["Value"]["Seed"], str(2 ** 64 - 1))
        automatic = pf.run(data, {**options, pf.P_VALUE: pf.AUTOMATIC})[0][pf.MODEL_SHEET]
        self.assertEqual(automatic["p method"].iloc[0], pf.AUTO_MC)  # 9! > 100,000 without the blocks

    def test_monte_carlo_permutes_within_blocks(self):
        data = unbalanced()
        plan = pf.check_options(data, options_for(data, pf.ADDITIVE, **{pf.P_VALUE: pf.MONTE_CARLO,
                                                                       pf.PERMUTATIONS: 99, pf.SEED: 5}))
        seen = []

        class Spy:
            def batch(self):
                return 50

            def __call__(self, orders):
                seen.append(orders.copy())
                return np.zeros(len(orders))

        pf.permutation_test(plan, Spy(), 1.0)
        orders = np.vstack(seen[1:])
        self.assertEqual(len(orders), 99)
        for order in orders:
            self.assertTrue(np.array_equal(plan.blocks[order], plan.blocks))
            self.assertEqual(sorted(order), list(range(plan.n)))


class ConstructedCases(unittest.TestCase):
    def test_responses_on_different_scales(self):
        data = adapter.frame()
        scaled = data.assign(Y2=data["Y2"] * 1000.0 + 7)
        plain = pf.run(data, adapter.recipe("additivo"))[2]
        raw = pf.run(scaled, adapter.recipe("additivo"))[2]
        self.assertNotAlmostEqual(plain[1].pseudo_f, raw[1].pseudo_f, places=3)  # Y2 now dominates
        z = {**adapter.recipe("additivo"), pf.DISTANCE: pf.STANDARDIZED}
        for one, two in zip(pf.run(data, z)[2], pf.run(scaled, z)[2]):
            self.assertAlmostEqual(one.pseudo_f, two.pseudo_f, delta=1e-9 * one.pseudo_f)
            self.assertEqual(one.extreme, two.extreme)
        constant = data.assign(Y2=3.0)
        with self.assertRaises(FieldError) as raised:
            pf.check_options(constant, z)
        self.assertEqual(raised.exception.field, pf.RESPONSES)
        self.assertIsNotNone(pf.check_options(constant, adapter.recipe("additivo")))  # usable on the original scale

    def test_level_removed_by_exclusions(self):
        data = adapter.frame()
        extra = pd.DataFrame({"ID": ["U10", "U11"], "A": ["L", "H"], "B": ["E", "E"], "Blocco": ["Blk I", "Blk II"],
                              "Y1": [50.0, 60.0], "Y2": [1.0, 2.0]})
        bigger = pd.concat([data, extra], ignore_index=True)
        bigger.attrs["excluded_cells"] = [(9, "Y1"), (10, "B")]
        sheets, plan, outcomes = pf.run(bigger, adapter.recipe("interazione"))
        self.assertEqual((plan.n, plan.b, plan.b_levels), (9, 2, ["C", "D"]))
        omitted = sheets[pf.OMITTED_SHEET]
        self.assertEqual(omitted["Source row"].tolist(), [10, 11])
        self.assertEqual(omitted["Reason"].tolist(), ["Y1: excluded", "B: excluded"])
        self.assertEqual(omitted["Row identifier"].tolist(), ["U10", "U11"])
        reference = pf.run(data, adapter.recipe("interazione"))[2]
        for one, two in zip(outcomes, reference):
            self.assertEqual((one.ss_term, one.pseudo_f, one.extreme), (two.ss_term, two.pseudo_f, two.extreme))

    def test_single_row_blocks(self):
        data = adapter.frame()
        sheets, plan, outcomes = pf.run(data, {**adapter.recipe("additivo"), pf.BLOCK: "ID"})
        self.assertEqual(plan.permutations, 1)
        for outcome in outcomes:
            self.assertEqual(outcome.status, pf.SINGLE)
            self.assertIsNone(outcome.p)
            self.assertIsNotNone(outcome.pseudo_f)
        model = sheets[pf.MODEL_SHEET]
        self.assertTrue(np.isnan(model["p"].iloc[0]))
        self.assertEqual(model["p method"].iloc[0], pf.NOT_COMPUTED)

    def test_permutations_beyond_the_budget(self):
        data = adapter.frame()
        with self.assertRaises(FieldError) as raised:
            pf.check_options(data, {**adapter.recipe("additivo"), pf.BLOCK: None})  # 9! = 362,880 exact
        self.assertEqual(raised.exception.field, pf.P_VALUE)
        self.assertIn("362,880 permutations", str(raised.exception))
        rng = np.random.default_rng(1)
        n = 200_000
        big = pd.DataFrame({"A": np.tile(["a", "b", "c", "d"], n // 4), "B": np.resize(["x", "y", "z"], n),
                            **{f"R{k}": rng.normal(size=n) for k in range(6)}})
        options = {pf.RESPONSES: [f"R{k}" for k in range(6)], pf.FACTOR_A: "A", pf.FACTOR_B: "B",
                   pf.MODEL: pf.ADDITIVE, pf.P_VALUE: pf.MONTE_CARLO, pf.PERMUTATIONS: 100_000}
        with self.assertRaises(FieldError) as raised:
            pf.check_options(big, options)
        self.assertEqual(raised.exception.field, pf.PERMUTATIONS)
        self.assertIn("Choose at most", str(raised.exception))


class RefusalTests(unittest.TestCase):
    def test_empty_cell_with_interaction(self):
        data = adapter.frame().iloc[[0, 1, 2, 3, 4, 6, 7]]  # H × D gone
        with self.assertRaises(pf.DesignError) as raised:
            pf.check_options(data, {**adapter.recipe("interazione"), pf.BLOCK: None, pf.P_VALUE: pf.AUTOMATIC})
        self.assertEqual((raised.exception.field, raised.exception.reason), (pf.MODEL, pf.RANK_DEFICIENT))
        self.assertIn("H × D", str(raised.exception))
        self.assertEqual(adapter.refusal(str(raised.exception)), pf.RANK_DEFICIENT)
        plan = pf.check_options(data, {**adapter.recipe("additivo"), pf.BLOCK: None, pf.P_VALUE: pf.AUTOMATIC})
        self.assertEqual(plan.cells.tolist(), [[2, 2], [3, 0]])

    def test_confounded_and_no_residual(self):
        with self.assertRaises(pf.DesignError) as raised:
            pf.check_options(adapter.frame("rango-ridotto"), adapter.recipe("interazione"))
        self.assertEqual((raised.exception.field, raised.exception.reason), (pf.FACTOR_B, pf.RANK_DEFICIENT))
        one_per_cell = adapter.frame().iloc[[0, 1, 2, 5]]
        with self.assertRaises(pf.DesignError) as raised:
            pf.check_options(one_per_cell, {**adapter.recipe("interazione"), pf.BLOCK: None})
        self.assertEqual(raised.exception.reason, pf.NO_RESIDUAL)

    def test_recipe_refusals(self):
        data = adapter.frame()
        for change, field in (({pf.FACTOR_B: "A"}, pf.FACTOR_B), ({pf.FACTOR_A: "Y1"}, pf.FACTOR_A),
                              ({pf.BLOCK: "B"}, pf.BLOCK), ({pf.RESPONSES: ["Y1"]}, pf.RESPONSES),
                              ({pf.MODEL: "A × B"}, pf.MODEL), ({pf.FACTOR_A: None}, pf.FACTOR_A)):
            with self.assertRaises(FieldError) as raised:
                pf.check_options(data, {**adapter.recipe("additivo"), **change})
            self.assertEqual(raised.exception.field, field, change)
        same = data.assign(Y1=1.0, Y2=2.0)
        with self.assertRaises(pf.DesignError) as raised:
            pf.check_options(same, adapter.recipe("additivo"))
        self.assertEqual(raised.exception.reason, pf.TOTAL_ZERO)

    def test_residual_zero(self):
        data = adapter.frame()
        exact = data.assign(Y1=data["A"].map({"L": 1.0, "H": 5.0}) + data["B"].map({"C": 0.0, "D": 2.0}),
                            Y2=data["A"].map({"L": 0.0, "H": 1.0}))
        sheets, _plan, outcomes = pf.run(exact, adapter.recipe("additivo"))
        self.assertTrue(all(o.status == pf.RESIDUAL_ZERO and o.p is None and o.pseudo_f is None for o in outcomes))
        self.assertTrue(np.isnan(sheets[pf.TERMS_SHEET]["Pseudo-F"]).all())


class CancelAndOldPermanova(unittest.TestCase):
    def test_cancel_publishes_nothing(self):
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(pf.FactorialPermanovaCancelled):
            pf.run(adapter.frame(), adapter.recipe("interazione"), cancel=cancel)

    def test_one_factor_permanova_unchanged(self):
        import permanova_adapter as old
        from analisi.workbench import analyse
        reference = old.expected()
        for name in old.CASES:
            found = old.case(analyse("PERMANOVA", old.frame(old.CASES[name][0]), old.recipe(name)).tables)
            for key in (name, name + "@atteso"):
                if key in reference:
                    self.assertLessEqual(max(old.differences(found, reference[key]).values()), old.TOLERANCE)


class ItalianViewTests(unittest.TestCase):
    def tearDown(self):
        set_language("en")

    def test_italian_titles_headers_and_words(self):
        sheets, _plan, _outcomes = pf.run(adapter.frame(), {**adapter.recipe("additivo"), pf.BLOCK: "ID"})
        set_language("it")
        caption, names = labels.labels(pf.TERMS_SHEET, sheets[pf.TERMS_SHEET])
        self.assertEqual(caption, "PERMANOVA fattoriale: test dei termini")
        self.assertEqual(names[pf.R2], "R² (SS termine / SS totale)")
        shown = labels.cells(pf.MODEL_SHEET, sheets[pf.MODEL_SHEET])
        self.assertEqual(shown["p method"].iloc[0], "Non calcolato")
        self.assertTrue(shown["Status"].iloc[0].startswith("p non calcolato"))
        self.assertEqual(shown["Model"].iloc[0], "A + B")  # worksheet names stay literal
        design = labels.cells(pf.DESIGN_SHEET, sheets[pf.DESIGN_SHEET])
        self.assertIn("Cella", design["Section"].tolist())
        settings = labels.cells(pf.SETTINGS_SHEET, sheets[pf.SETTINGS_SHEET])
        self.assertIn("Metodo di permutazione", settings.index)
        self.assertTrue(settings["Value"]["Metodo di permutazione"].startswith("Freedman–Lane: i residui"))
        untranslated = [name for name in settings.index if name == sheets[pf.SETTINGS_SHEET].index[0]]
        self.assertEqual(untranslated, [])


if __name__ == "__main__":
    unittest.main()
