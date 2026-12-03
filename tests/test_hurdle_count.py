"""Hurdle count regression (``analisi.hurdle_count``): oracle, refusals, numerics, predictions and model reuse.

The delivered data and attesi are in ``tests/data/hurdle_count`` (R 4.6.2 ``glm`` + ``optim`` on the truncated
likelihood, checked with ``pscl`` 1.5.9); ``pscl-se.tsv`` holds the standard errors of ``pscl::hurdle``
(``oracolo-se.R``).
"""
import json
import unittest

import numpy as np
import pandas as pd
from scipy import stats

from analisi import hurdle_count as hc
from analisi.hurdle_count_catalog import EN, IT
from analisi.workbench import analyse
from tests import hurdle_adapter as adapter

DATA = adapter.DATA


def recipe(**changes):
    options = adapter.recipe(sheet=None)
    options.update(changes)
    return options


def underdispersed():
    """Positive counts alternating 1 and 2: less spread than any zero-truncated Poisson, so NB2 runs to α → 0."""
    data = adapter.read("conteggi")
    positive = np.flatnonzero(data["Y"].to_numpy() > 0)
    data.loc[positive, "Y"] = 1 + np.arange(len(positive)) % 2
    return data


def code(frame, **changes):
    try:
        hc.hurdle_count(frame, recipe(**changes))
    except hc.HurdleError as error:
        return hc.error_code(error)
    raise AssertionError("not refused")


class OracleTests(unittest.TestCase):
    def test_delivered_verifier_passes(self):
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
        tolerance = json.loads((DATA / "tolleranze.json").read_text(encoding="utf-8"))
        spec = __import__("importlib.util").util.spec_from_file_location("hurdle_verifica", DATA / "verifica.py")
        verifier = __import__("importlib.util").util.module_from_spec(spec)
        spec.loader.exec_module(verifier)
        verifier.compare(expected, adapter.run(), "$", tolerance["assoluta"], tolerance["relativa"])

    def test_estimates_and_standard_errors_match_pscl(self):
        reference = pd.read_csv(DATA / "pscl-se.tsv", sep="\t")
        names = {"(Intercept)": hc.INTERCEPT, "AreaSud": "Area [Sud]", "Z": "Z", "X": "X"}
        data = adapter.read("conteggi")
        for model, distribution in (("poisson", hc.POISSON), ("negbin", hc.NEGBIN)):
            result = hc.hurdle_count(data, recipe(**{hc.DISTRIBUTION: distribution}))
            for part, title in (("zero", hc.ZERO_TABLE), ("count", hc.COUNT_TABLE)):
                table = result.tables[title].set_index("Term")
                rows = reference[(reference.model == model) & (reference.part == part)]
                for _, row in rows.iterrows():
                    if row.term == "Log(theta)":
                        dispersion = result.tables[hc.DISPERSION].iloc[0]
                        self.assertAlmostEqual(-dispersion["Estimate"], row.estimate, delta=2e-6)
                        self.assertAlmostEqual(dispersion["SE"], row.se, delta=2e-6)
                        continue
                    term = names[row.term]
                    self.assertAlmostEqual(table.loc[term, "Estimate"], row.estimate, delta=2e-6, msg=(model, term))
                    self.assertAlmostEqual(table.loc[term, "SE"], row.se, delta=2e-6, msg=(model, term))

    def test_wald_columns_and_ratios(self):
        result = hc.hurdle_count(adapter.read("conteggi"), recipe(**{hc.LEVEL: 90.0}))
        table = result.tables[hc.COUNT_TABLE]
        quantile = stats.norm.ppf(0.95)
        np.testing.assert_allclose(table["CI lower"], table["Estimate"] - quantile * table["SE"])
        np.testing.assert_allclose(table["Rate ratio upper"], np.exp(table["CI upper"]))
        np.testing.assert_allclose(table["p"], 2 * stats.norm.sf(np.abs(table["Estimate"] / table["SE"])))
        self.assertIn("Odds ratio", result.tables[hc.ZERO_TABLE])
        self.assertNotIn(hc.DISPERSION, result.tables)


class RefusalTests(unittest.TestCase):
    def test_delivered_refusals(self):
        self.assertEqual(code(adapter.read("solo-zeri")), ("no_positive", None))
        self.assertEqual(code(adapter.read("separazione")), ("separation", None))
        self.assertEqual(code(adapter.read("positivi-unitari")), ("positive_boundary", None))
        self.assertEqual(code(adapter.read("conteggio-frazionario")), ("noninteger_count", 13))
        for distribution in hc.DISTRIBUTIONS:
            self.assertEqual(code(adapter.read("positivi-unitari"), **{hc.DISTRIBUTION: distribution})[0],
                             "positive_boundary")

    def test_cells_that_cannot_be_used_name_their_source_row(self):
        data = adapter.read("conteggi")
        cases = ((1, "Y", -2, "negative_count"), (7, "E", 0.0, "invalid_exposure"), (9, "E", -1.0, "invalid_exposure"),
                 (4, "Y", "molti", "count_number"), (5, "E", "n/d", "exposure_number"))
        for row, column, value, expected in cases:
            frame = data.copy()
            frame[column] = frame[column].astype(object)
            frame.loc[row, column] = value
            self.assertEqual(code(frame), (expected, row + 1), (column, value))

    def test_no_zero_and_recipe_checks(self):
        data = adapter.read("conteggi")
        self.assertEqual(code(data.assign(Y=data["Y"] + 1))[0], "no_zero")
        self.assertEqual(code(data, **{hc.ZERO_PREDICTORS: []})[0], "predictors_none")
        self.assertEqual(code(data, **{hc.COUNT_PREDICTORS: ["Y"]})[0], "predictor_count")
        self.assertEqual(code(data, **{hc.ZERO_PREDICTORS: ["E"]})[0], "predictor_exposure")
        self.assertEqual(code(data, **{hc.DISTRIBUTION: "Normal"})[0], "distribution")
        self.assertEqual(code(data, **{hc.GRAPH_K: 51})[0], "graph_k")
        self.assertEqual(code(data, **{hc.GRAPH: True})[0], "graph_sheet")

    def test_level_absent_among_positives_and_rank(self):
        data = adapter.read("conteggi")
        data.loc[data["Area"] == "Sud", "Y"] = 0
        self.assertEqual(code(data), ("count_constant", None))
        doubled = adapter.read("conteggi").assign(W=lambda d: 2 * d["Z"] - 1)
        self.assertEqual(code(doubled, **{hc.ZERO_PREDICTORS: ["Z", "W"], hc.ZERO_CATEGORICAL: []})[0], "rank")

    def test_poisson_limit_is_a_state_not_a_fit(self):
        data = underdispersed()
        error = None
        try:
            hc.hurdle_count(data, recipe(**{hc.DISTRIBUTION: hc.NEGBIN}))
        except hc.HurdleError as caught:
            error = caught
        self.assertIsNotNone(error)
        self.assertEqual((error.code, error.field), ("poisson_limit", hc.DISTRIBUTION))
        self.assertIn("Zero-truncated Poisson", str(error))
        hc.hurdle_count(data, recipe())   # the suggested model runs

    def test_error_code_from_the_shown_text(self):
        for key in ("noninteger_count", "separation", "no_positive"):
            text = hc.message(key, row=13, name="Y", value="1.5", term="Z")
            self.assertEqual(hc.error_code(text)[0], key)
            self.assertEqual(hc.error_code(f"Predictors of a positive count: {text}")[0], key)   # dialog banner
        self.assertEqual(hc.error_code(hc.message("noninteger_count", row=13, name="Y", value="1.5")),
                         ("noninteger_count", 13))


class NumericTests(unittest.TestCase):
    def test_masses_sum_to_one_and_tail_is_not_a_difference(self):
        data, scenarios = adapter.read("conteggi"), adapter.read("scenari")
        for distribution in hc.DISTRIBUTIONS:
            options = adapter.recipe(distribution, k=50)
            table = analyse(hc.METHOD, data, options, join_data=scenarios).tables[hc.NEW_PREDICTIONS]
            masses = table[hc.mass_columns(50)].to_numpy(dtype=float)[:3]
            np.testing.assert_allclose(masses.sum(axis=1), 1.0, rtol=0, atol=1e-13)
            self.assertTrue((masses[:, -1] > 0).all())   # a numeric tail, not 1 − a rounded sum
            self.assertTrue((masses[:, -1] < 1e-6).all())

    def test_exposure_rescaling_moves_only_the_intercept(self):
        data = adapter.read("conteggi")
        base = hc.hurdle_count(data, recipe()).tables[hc.COUNT_TABLE]
        for factor in (1e-6, 1e6):
            scaled = hc.hurdle_count(data.assign(E=data["E"] * factor), recipe()).tables[hc.COUNT_TABLE]
            self.assertAlmostEqual(scaled["Estimate"].iloc[0], base["Estimate"].iloc[0] - np.log(factor), places=7)
            np.testing.assert_allclose(scaled["Estimate"].iloc[1:], base["Estimate"].iloc[1:], atol=1e-8)
            np.testing.assert_allclose(scaled["SE"], base["SE"], rtol=1e-6)

    def test_exposures_far_apart_fit_both_models(self):
        rng = np.random.default_rng(3)
        n = 600
        exposure = 10.0 ** rng.uniform(-5, 5, n)
        x = rng.normal(size=n)
        mu = exposure * np.exp(-0.2 + 0.4 * x) * 1e-3 + 0.5
        y = np.where(rng.random(n) < 0.6, 1 + rng.poisson(mu), 0)
        frame = pd.DataFrame({"Y": y, "X": x, "E": exposure, "Z": rng.normal(size=n), "Area": "Nord"})
        options = recipe(**{hc.ZERO_PREDICTORS: ["Z"], hc.COUNT_PREDICTORS: ["X"], hc.ZERO_CATEGORICAL: [],
                            hc.COUNT_CATEGORICAL: [], hc.BASE_LEVELS: None})
        result = hc.hurdle_count(frame, options)
        self.assertTrue(np.isfinite(result.tables[hc.COUNT_TABLE]["SE"]).all())

    def test_intercept_only_parts(self):
        data = adapter.read("conteggi")
        result = hc.hurdle_count(data, recipe(**{hc.ZERO_INTERCEPT_ONLY: True, hc.COUNT_INTERCEPT_ONLY: True,
                                                 hc.EXPOSURE: None, hc.BASE_LEVELS: None}))
        zero = result.tables[hc.ZERO_TABLE]
        complete = data.dropna(subset=["Y"])   # no predictor: only the count chooses the rows
        share = (complete["Y"] > 0).mean()
        self.assertAlmostEqual(zero["Estimate"].iloc[0], np.log(share / (1 - share)), places=10)
        self.assertEqual(list(result.tables[hc.COUNT_TABLE]["Term"]), [hc.INTERCEPT])
        calibration = result.tables[hc.CALIBRATION].set_index("Quantity")
        self.assertAlmostEqual(calibration.loc["Zeros", "Observed"], calibration.loc["Zeros", "Expected"], places=8)
        self.assertAlmostEqual(calibration.loc["Total count", "Observed"],
                               calibration.loc["Total count", "Expected"], places=6)

    def test_aic_bic_and_summary(self):
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))["nb2"]
        summary = hc.hurdle_count(adapter.read("conteggi"),
                                  recipe(**{hc.DISTRIBUTION: hc.NEGBIN})).tables[hc.SUMMARY].iloc[0]
        self.assertEqual((summary["N"], summary["N positive"], summary["Parameters"]), (480, 270, 7))
        self.assertEqual((summary["Rows incomplete"], summary["Rows excluded"]), (2, 0))
        self.assertAlmostEqual(summary["BIC"], expected["bic"], places=6)


class ReuseTests(unittest.TestCase):
    def setUp(self):
        hc._CACHE.clear()
        self.data, self.scenarios = adapter.read("conteggi"), adapter.read("scenari")

    def counts(self):
        return hc.STATS["zero_fits"], hc.STATS["count_fits"]

    def test_graph_row_k_and_prediction_sheet_reuse_both_blocks(self):
        analyse(hc.METHOD, self.data, adapter.recipe(), join_data=self.scenarios)
        before = self.counts()
        analyse(hc.METHOD, self.data, adapter.recipe(graph_row=3, k=9), join_data=self.scenarios)
        changed = self.scenarios.assign(s_esposizione=[1, 2, 3, 4, 5, 6])
        result = analyse(hc.METHOD, self.data, adapter.recipe(), join_data=changed)
        self.assertEqual(self.counts(), before)
        self.assertEqual(result.tables[hc.NEW_PREDICTIONS]["Status"].iloc[4], hc.OK)

    def test_distribution_change_estimates_only_the_count_part(self):
        hc.hurdle_count(self.data, recipe())
        before = self.counts()
        hc.hurdle_count(self.data, recipe(**{hc.DISTRIBUTION: hc.NEGBIN}))
        self.assertEqual(self.counts(), (before[0], before[1] + 1))


class PredictionTests(unittest.TestCase):
    def test_statuses_labels_and_mapping(self):
        result = analyse(hc.METHOD, adapter.read("conteggi"), adapter.recipe(),
                         join_data=adapter.read("scenari"))
        table = result.tables[hc.NEW_PREDICTIONS]
        self.assertEqual(list(table["Label"]), list(adapter.read("scenari")["id"]))
        self.assertEqual(list(table["Status"]), [hc.OK] * 3 + [hc.UNKNOWN_LEVEL, hc.INVALID_EXPOSURE,
                                                              hc.MISSING_PREDICTOR])
        self.assertTrue(table.loc[4:, "Mean"].isna().all())
        np.testing.assert_allclose(table["Mean"].iloc[:3], table["P(Y > 0)"].iloc[:3] *
                                   table["Conditional mean"].iloc[:3])
        mapping = result.tables[hc.MAPPING]
        self.assertEqual(list(mapping["Variable"]), ["Z", "Area", "X", "E"])
        self.assertEqual(list(mapping["Role"]), ["Zero hurdle", "Both parts", "Count", "Exposure"])

    def test_missing_exposure_and_text_values(self):
        scenarios = adapter.read("scenari").astype(object)
        scenarios.loc[0, "s_esposizione"] = None
        scenarios.loc[1, "s_x"] = "abc"
        scenarios.loc[2, "s_x"] = "0,5"   # decimal comma
        table = analyse(hc.METHOD, adapter.read("conteggi"), adapter.recipe(),
                        join_data=scenarios).tables[hc.NEW_PREDICTIONS]
        self.assertEqual(list(table["Status"].iloc[:3]), [hc.MISSING_EXPOSURE, hc.INVALID_VALUE, hc.OK])

    def test_removed_graph_row_is_reported(self):
        result = analyse(hc.METHOD, adapter.read("conteggi"), adapter.recipe(graph_row=9),
                         join_data=adapter.read("scenari"))
        graph = result.tables[hc.GRAPH_TABLE]
        self.assertEqual(graph["Status"].iloc[0], "Row removed")
        self.assertFalse(result.figure.axes[0].patches)


class CatalogTests(unittest.TestCase):
    def test_every_key_has_both_languages_and_the_same_placeholders(self):
        import re
        self.assertEqual(set(EN), set(IT))
        for key in EN:
            self.assertEqual(sorted(re.findall(r"\{(\w+)\}", EN[key])), sorted(re.findall(r"\{(\w+)\}", IT[key])),
                             key)
            self.assertTrue(IT[key].strip(), key)

    def test_italian_errors_are_translated(self):
        from analisi.hurdle_count_labels import describe_error
        from analisi.i18n import active_language, set_language
        language = active_language()
        try:
            set_language("it")
            error = None
            try:
                hc.hurdle_count(adapter.read("conteggio-frazionario"), recipe())
            except hc.HurdleError as caught:
                error = caught
            self.assertIn("Riga 13", describe_error(error))
            self.assertIn("non è un numero intero", describe_error(error))
            try:
                hc.hurdle_count(adapter.read("conteggi"), recipe(**{hc.ZERO_PREDICTORS: []}))
            except hc.HurdleError as caught:
                error = caught
            shown = describe_error(error)
            self.assertIn("Predittori della probabilità di un conteggio positivo", shown)
            self.assertNotIn("Predictors of a positive count", shown)
            set_language("en")   # the English display names are clearer than the canonical recipe fields
            self.assertIn("Predictors of a positive count", describe_error(error))
        finally:
            set_language(language)


class ExampleProjectTests(unittest.TestCase):
    """docs/examples/Regressione-hurdle.alab reopens and recalculates to the delivered oracle."""

    def test_example_project_reopens_and_passes_the_verifier(self):
        from pathlib import Path
        from analisi.data import load_project
        path = Path(__file__).resolve().parents[1] / "docs" / "examples" / "Regressione-hurdle.alab"
        sheets = dict(load_project(path))
        self.assertEqual(list(sheets)[:2], ["Conteggi", "Scenari"])
        (method, options), = sheets["Conteggi"].analyses
        self.assertEqual((method, options[hc.PREDICT_SHEET]), (hc.METHOD, "Scenari"))
        side = sheets["Scenari"].frame()
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
        tolerance = json.loads((DATA / "tolleranze.json").read_text(encoding="utf-8"))
        spec = __import__("importlib.util").util.spec_from_file_location("hurdle_verifica", DATA / "verifica.py")
        verifier = __import__("importlib.util").util.module_from_spec(spec)
        spec.loader.exec_module(verifier)
        for family, distribution in (("poisson", hc.POISSON), ("nb2", hc.NEGBIN)):
            result = analyse(method, sheets["Conteggi"].frame(), {**options, hc.DISTRIBUTION: distribution},
                             join_data=side)
            verifier.compare(expected[family], adapter.case(result), family, tolerance["assoluta"],
                             tolerance["relativa"])
        for name in ("solo-zeri", "separazione", "positivi-unitari", "conteggio-frazionario"):
            try:
                hc.hurdle_count(sheets[name].frame(), recipe())
            except hc.HurdleError as error:
                verifier.compare(expected[name], adapter.refused(error), name, tolerance["assoluta"],
                                 tolerance["relativa"])
            else:
                self.fail(f"{name} not refused")


if __name__ == "__main__":
    unittest.main()
