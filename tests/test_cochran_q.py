"""Cochran's Q for repeated binary measures: the package data and R oracle values, independent checks against SciPy's
tie-corrected Friedman test and statsmodels, edge cases, cell checks, condition order and a 50,000 × 8 timing."""
from pathlib import Path
import time
import tracemalloc
import unittest

import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.contingency_tables import cochrans_q, mcnemar
from statsmodels.stats.multitest import multipletests

from analisi import cochran_q as cq
from analisi.field_error import FieldError
from analisi.i18n import set_language, tr, translate_message
from analisi.workbench import GROUPS, METHODS, analyse

DATA = Path(__file__).resolve().parent / "data" / "cochran_q"
VISITS = ["V1", "V2", "V3", "V4"]


def run(frame, **options):
    return cq.cochran_q(frame, {cq.CONDITIONS: list(frame.columns[1:]), **options})


class PackageDataTests(unittest.TestCase):
    """``risposte.csv``: four visits, twelve complete subjects and S13 without V2 (values written by oracolo.R)."""

    def setUp(self):
        self.result = run(pd.read_csv(DATA / "risposte.csv"), **{cq.SUBJECT: "ID", cq.PAIRWISE: True})

    def test_global_test(self):
        expected = pd.read_csv(DATA / "atteso-globale.csv").iloc[0]
        test = self.result.tables[cq.TEST_SHEET].iloc[0]
        self.assertEqual((test["Subjects"], test["Omitted subjects"], test["Conditions"], test["df"]),
                         (expected["N"], expected["omessi"], 4, expected["gdl"]))
        self.assertAlmostEqual(test["Q"], expected["Q"], delta=1e-10)
        self.assertAlmostEqual(test["p"], expected["p"], delta=1e-10)
        self.assertEqual(test["Q"], 15.0)  # a ratio of exact integers
        self.assertEqual((test["Distribution"], test["Note"]), (cq.CHI_SQUARE, ""))

    def test_conditions(self):
        expected = pd.read_csv(DATA / "atteso-visite.csv")
        shares = self.result.tables[cq.CONDITION_SHEET]
        self.assertEqual(shares["Condition"].tolist(), expected["visita"].tolist())
        self.assertEqual(shares["Successes"].tolist(), expected["successi"].tolist())
        self.assertEqual(shares["N"].tolist(), expected["N"].tolist())
        np.testing.assert_allclose(shares["Proportion"], expected["proporzione"], rtol=0, atol=1e-10)

    def test_pairs(self):
        expected = pd.read_csv(DATA / "atteso-coppie.csv")
        pairs = self.result.tables[cq.PAIRS_SHEET]
        self.assertEqual(list(pairs.columns), cq.PAIR_COLUMNS)
        self.assertEqual(pairs[["First", "Second"]].values.tolist(), expected[["prima", "seconda"]].values.tolist())
        self.assertEqual(pairs["b"].tolist(), expected["b"].tolist())
        self.assertEqual(pairs["c"].tolist(), expected["c"].tolist())
        np.testing.assert_allclose(pairs["p"], expected["p"], rtol=0, atol=1e-10)
        np.testing.assert_allclose(pairs["p (Holm)"], expected["p_holm"], rtol=0, atol=1e-10)

    def test_omitted_subject(self):
        omitted = self.result.tables[cq.OMITTED_SHEET]
        self.assertEqual(omitted.to_dict("records"), [{"Source row": 13, "Subject": "S13", "Blank or excluded": "V2"}])

    def test_edge_cases(self):
        constant = run(pd.read_csv(DATA / "costante.csv"), **{cq.PAIRWISE: True})
        test = constant.tables[cq.TEST_SHEET].iloc[0]
        self.assertTrue(np.isnan(test["Q"]) and np.isnan(test["p"]))
        self.assertEqual(test["Note"], cq.NO_VARIATION)
        self.assertEqual(constant.tables[cq.CONDITION_SHEET]["Successes"].tolist(), [2, 2, 2])  # they still count
        self.assertEqual(constant.tables[cq.PAIRS_SHEET]["p"].tolist(), [1.0, 1.0, 1.0])
        balanced = run(pd.read_csv(DATA / "bilanciato.csv")).tables[cq.TEST_SHEET].iloc[0]
        self.assertEqual((balanced["Q"], balanced["p"], balanced["Note"]), (0.0, 1.0, ""))


class IndependentOracleTests(unittest.TestCase):
    def test_random_matrices_against_friedman_and_statsmodels(self):
        generator = np.random.default_rng(20261201)
        for trial in range(40):
            k = int(generator.integers(3, 9))
            n = int(generator.integers(5, 80))
            x = (generator.random((n, k)) < generator.uniform(.2, .8, k)).astype(int)
            frame = pd.DataFrame(x, columns=[f"C{j}" for j in range(k)])
            result = cq.cochran_q(frame, {cq.CONDITIONS: list(frame.columns), cq.PAIRWISE: True})
            test = result.tables[cq.TEST_SHEET].iloc[0]
            reference = cochrans_q(x)
            if not np.isfinite(test["Q"]):
                continue
            self.assertAlmostEqual(test["Q"], reference.statistic, delta=1e-9 * max(1, reference.statistic))
            self.assertAlmostEqual(test["p"], reference.pvalue, delta=1e-12)
            friedman = stats.friedmanchisquare(*x.T)  # tie-corrected: equals Q for 0/1 data
            self.assertAlmostEqual(test["Q"], friedman.statistic, delta=1e-9 * max(1, friedman.statistic))
            pairs = result.tables[cq.PAIRS_SHEET]
            expected = []
            for first, second in zip(pairs["First"], pairs["Second"]):
                a, b = frame[first].to_numpy(), frame[second].to_numpy()
                table = [[np.sum((a == 0) & (b == 0)), np.sum((a == 0) & (b == 1))],
                         [np.sum((a == 1) & (b == 0)), np.sum((a == 1) & (b == 1))]]
                expected.append(mcnemar(table, exact=True).pvalue)
            np.testing.assert_allclose(pairs["p"], expected, rtol=1e-12, atol=1e-15)
            np.testing.assert_allclose(pairs["p (Holm)"], multipletests(expected, method="holm")[1],
                                       rtol=1e-12, atol=1e-15)


class OrderAndCellTests(unittest.TestCase):
    def frame(self):
        return pd.read_csv(DATA / "risposte.csv")

    def test_changing_the_order_keeps_the_p_values(self):
        forward = cq.cochran_q(self.frame(), {cq.CONDITIONS: VISITS, cq.PAIRWISE: True})
        backward = cq.cochran_q(self.frame(), {cq.CONDITIONS: VISITS[::-1], cq.PAIRWISE: True})
        self.assertEqual(backward.tables[cq.CONDITION_SHEET]["Condition"].tolist(), VISITS[::-1])
        self.assertEqual(backward.tables[cq.TEST_SHEET]["Q"][0], forward.tables[cq.TEST_SHEET]["Q"][0])
        self.assertEqual(backward.tables[cq.TEST_SHEET]["p"][0], forward.tables[cq.TEST_SHEET]["p"][0])
        p_forward = {frozenset((row["First"], row["Second"])): (row["p"], row["p (Holm)"], {row["b"], row["c"]})
                     for row in forward.tables[cq.PAIRS_SHEET].to_dict("records")}
        rows = backward.tables[cq.PAIRS_SHEET].to_dict("records")
        self.assertEqual([(row["First"], row["Second"]) for row in rows][:3], [("V4", "V3"), ("V4", "V2"), ("V4", "V1")])
        for row in rows:
            self.assertEqual((row["p"], row["p (Holm)"], {row["b"], row["c"]}),
                             p_forward[frozenset((row["First"], row["Second"]))])
        first = next(row for row in rows if (row["First"], row["Second"]) == ("V4", "V1"))
        self.assertEqual((first["b"], first["c"]), (0, 9))  # b and c swap with the direction

    def test_graph_follows_the_order(self):
        result = cq.cochran_q(self.frame(), {cq.CONDITIONS: ["V3", "V1", "V2"], cq.GRAPH: True})
        axes = result.figure.axes[0]
        self.assertEqual([label.get_text() for label in axes.get_xticklabels()], ["V3", "V1", "V2"])
        bars = [patch for patch in axes.patches if (patch.get_gid() or "").startswith(cq.GID)]
        self.assertEqual([round(bar.get_height(), 12) for bar in bars], [round(8 / 12, 12), round(1 / 12, 12),
                                                                          round(7 / 12, 12)])
        self.assertEqual([text.get_text() for text in axes.texts], ["8/12", "1/12", "7/12"])
        self.assertIsNone(cq.cochran_q(self.frame(), {cq.CONDITIONS: VISITS}).figure)

    def test_blank_excluded_and_text_cells(self):
        frame = pd.DataFrame({"ID": ["a", "b", "c", None, "e"],
                              "T1": ["0", "1", " 1,0 ", "0", None], "T2": [0.0, 1.0, np.nan, 1.0, 0.0],
                              "T3": [1, 0, 1, 1, 1]})
        result = cq.cochran_q(frame, {cq.SUBJECT: "ID", cq.CONDITIONS: ["T1", "T2", "T3"]})
        self.assertEqual(result.tables[cq.TEST_SHEET]["Subjects"][0], 3)
        self.assertEqual(result.tables[cq.OMITTED_SHEET].to_dict("records"),
                         [{"Source row": 3, "Subject": "c", "Blank or excluded": "T2"},
                          {"Source row": 5, "Subject": "e", "Blank or excluded": "T1"}])
        self.assertEqual(result.tables[cq.CONDITION_SHEET]["Successes"].tolist(), [1, 2, 2])

    def assertRefused(self, frame, options, text, field=cq.CONDITIONS):
        with self.assertRaises(FieldError) as caught:
            cq.check_options(frame, options)
        self.assertEqual(caught.exception.field, field)
        self.assertIn(text, str(caught.exception))
        with self.assertRaises(FieldError):
            cq.cochran_q(frame, options)

    def test_refusals(self):
        frame = self.frame()
        self.assertRefused(frame, {cq.CONDITIONS: ["V1", "V2"]}, "For two conditions use Paired proportions")
        self.assertRefused(frame, {cq.CONDITIONS: ["V1"]}, "at least 3 conditions; 1 chosen")
        self.assertRefused(frame, {cq.CONDITIONS: ["V1", "V2", "V1"]}, '"V1" is chosen twice')
        self.assertRefused(frame, {cq.CONDITIONS: ["V1", "V2", "Nope"]}, '"Nope" is not in the worksheet')
        self.assertRefused(frame, {cq.CONDITIONS: ["ID", "V1", "V2"]}, 'column "ID", source row 1 holds "S01"')
        self.assertRefused(frame, {cq.SUBJECT: "V1", cq.CONDITIONS: VISITS}, '"V1" is also one of the conditions',
                           cq.SUBJECT)
        self.assertRefused(frame, {cq.CONDITIONS: VISITS, cq.PAIRWISE: "yes"}, "choose on or off", cq.PAIRWISE)
        changed = frame.assign(V3=frame["V3"].astype(float))
        changed.loc[4, "V3"] = 2.0
        self.assertRefused(changed, {cq.CONDITIONS: VISITS}, 'column "V3", source row 5 holds "2.0", which is neither')
        changed.loc[4, "V3"] = np.inf
        self.assertRefused(changed, {cq.CONDITIONS: VISITS}, 'column "V3", source row 5 holds an infinite value')
        text = frame.assign(V3=frame["V3"].astype(object))
        text.loc[2, "V3"] = "-inf"
        self.assertRefused(text, {cq.CONDITIONS: VISITS}, "source row 3 holds an infinite value")
        text.loc[2, "V3"] = True
        self.assertRefused(text, {cq.CONDITIONS: VISITS}, 'source row 3 holds "True"')
        empty = pd.DataFrame({"A": [np.nan, 1], "B": [0, np.nan], "C": [1, 1]})
        self.assertRefused(empty, {cq.CONDITIONS: ["A", "B", "C"]}, "No subject has a 0 or 1")

    def test_messages_are_translated_with_literal_values(self):
        set_language("it")
        try:
            message = 'Conditions: column "Visita 2", source row 7 holds "2", which is neither 0 nor 1.'
            shown = translate_message(message, cq.ERROR_PREFIX,
                                      convert={"field": lambda name: tr(cq.LABEL_KEYS.get(name, name))})
            self.assertEqual(shown, 'Condizioni (in ordine): colonna "Visita 2", riga di origine 7: contiene "2", '
                                    'che non è né 0 né 1.')
            self.assertEqual(tr("cochran.method"), "Q di Cochran per misure ripetute")
        finally:
            set_language("en")

    def test_catalog_entry_sits_after_paired_proportions(self):
        group = GROUPS["Group Comparison"]
        self.assertEqual(group[group.index("Paired nominal comparisons") + 1], cq.METHOD)
        self.assertLess(group.index("Paired proportions"), group.index(cq.METHOD))
        self.assertIn(cq.METHOD, METHODS)
        result = analyse(cq.METHOD, self.frame(), {cq.CONDITIONS: VISITS, cq.PAIRWISE: True, cq.GRAPH: True})
        self.assertEqual(list(result.tables), [cq.TEST_SHEET, cq.CONDITION_SHEET, cq.OMITTED_SHEET, cq.PAIRS_SHEET])
        self.assertIsNotNone(result.figure)

    def test_defaults_propose_the_subject_and_the_binary_columns(self):
        self.assertEqual(cq.defaults(self.frame()), {cq.SUBJECT: "ID", cq.CONDITIONS: VISITS})
        self.assertEqual(cq.defaults(pd.DataFrame({"x": [1.5, 2], "a": [0, 1], "b": [1, 1]})),
                         {cq.CONDITIONS: ["a", "b"]})


class TimingTests(unittest.TestCase):
    def test_fifty_thousand_subjects_by_eight_visits(self):
        generator = np.random.default_rng(7)
        x = (generator.random((50_000, 8)) < np.linspace(.3, .6, 8)).astype(float)
        x[generator.random(x.shape) < .001] = np.nan
        frame = pd.DataFrame(x, columns=[f"Visit {j + 1}" for j in range(8)])
        tracemalloc.start()
        started = time.perf_counter()
        result = cq.cochran_q(frame, {cq.CONDITIONS: list(frame.columns), cq.PAIRWISE: True, cq.GRAPH: True})
        elapsed = time.perf_counter() - started
        peak = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        self.assertEqual(len(result.tables[cq.PAIRS_SHEET]), 28)
        complete = ~np.isnan(x).any(axis=1)
        reference = cochrans_q(x[complete].astype(int))
        self.assertAlmostEqual(result.tables[cq.TEST_SHEET]["Q"][0], reference.statistic,
                               delta=1e-9 * reference.statistic)
        self.assertLess(elapsed, 10.0)
        print(f"\n50,000 × 8 with 28 pairs and the graph: {elapsed:.3f} s, peak traced memory {peak / 2**20:.1f} MiB")


if __name__ == "__main__":
    unittest.main()
