"""CSH, ARH1 and UN marginal covariances of the REML mixed model.

The numeric references are ``nlme::gls`` fits written by the package oracle (``oracolo.R`` → ``attesi.csv``) and by
its stricter variant (``oracolo-stretto.R`` → ``attesi-stretto.csv``), which also tries optim and two starting
correlations and keeps the highest restricted likelihood. The independent dense check below builds the N × N
covariance and does not call the Trama fitter.
"""
import csv
import math
import tempfile
import threading
import unittest
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import linalg

from analisi import mixed_marginal as mm
from analisi.ar1 import COVARIANCE, VISIT_ORDER, MixedModelCancelled
from analisi.field_error import FieldError
from analisi.marginal_covariance import (
    ARH1,
    CSH,
    REASON_EVEN_LAGS,
    REASON_VARIANCE,
    UN,
    Patterns,
    _Likelihood,
    fit_marginal,
)
from analisi.mixed import mixed_effects_anova
from analisi.repeated_workbench import check_mixed_options, mixed_analysis, mixed_coverage
from tests.reml_covariance_export import HERE, MODELS, SCENARIOS, VISITS, export, frame, recipe, rows

EXACT = {"N", "Soggetti", "Soggetti parziali", "Rango", "Gdl residui", "Parametri logLik", "N effettivo BIC"}
MATRICES = {"Covarianza visita", "Correlazione visita", "Covarianza medie", "Rho"}
# The original oracle stops nlminb early on the flat UN and ARH1 profiles of the affine data. Each of these keys
# has a lower restricted likelihood in R than in Trama, and R with optim reaches Trama's values (attesi-stretto).
EARLY_STOP = {
    ("affini", "ARH1", "IC inferiore contrasto", "V2", ""),
    ("affini", "UN", "Covarianza visita", "V1", "V2"), ("affini", "UN", "Covarianza visita", "V2", "V1"),
    ("affini", "UN", "Covarianza visita", "V1", "V10"), ("affini", "UN", "Covarianza visita", "V10", "V1"),
    ("affini", "UN", "Covarianza visita", "V1", "V11"), ("affini", "UN", "Covarianza visita", "V11", "V1"),
}


def load(path):
    with open(path, encoding="utf-8-sig", newline="") as stream:
        return {tuple(row[name] for name in ("caso", "modello", "quantita", "riga", "colonna")): float(row["valore"])
                for row in csv.DictReader(stream)}


def mismatches(expected, actual):
    wrong = set()
    for key, wanted in expected.items():
        tolerance = 0 if key[2] in EXACT else 1.5e-5 if key[2] in MATRICES else 6e-6
        if not math.isclose(wanted, actual[key], abs_tol=tolerance, rel_tol=tolerance):
            wrong.add(key)
    return wrong


def table(scenario, structure, data=None, **extra):
    data = frame(scenario) if data is None else data
    return mixed_analysis(data, recipe(structure, **extra)).tables


class OracleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.path = Path(folder.name) / "candidato.csv"
        export(cls.path)
        cls.actual = load(cls.path)

    def test_every_value_matches_the_strict_oracle(self):
        expected = load(HERE / "attesi-stretto.csv")
        self.assertEqual(set(expected), set(self.actual))
        self.assertEqual(len(expected), 1374)
        self.assertEqual(mismatches(expected, self.actual), set())

    def test_the_package_oracle_differs_only_where_r_stopped_early(self):
        expected = load(HERE / "attesi.csv")
        self.assertEqual(set(expected), set(self.actual))
        self.assertEqual(mismatches(expected, self.actual), EARLY_STOP)
        for scenario, model in {(key[0], key[1]) for key in EARLY_STOP}:
            key = (scenario, model, "LogLik REML", "", "")
            self.assertGreaterEqual(self.actual[key], expected[key])

    def test_counts_and_parameters(self):
        for scenario in SCENARIOS:
            for model, parameters in (("CSH", 13), ("ARH1", 13), ("UN", 18)):
                self.assertEqual(self.actual[(scenario, model, "Parametri logLik", "", "")], parameters)
                self.assertEqual(self.actual[(scenario, model, "Rango", "", "")], 8)
        self.assertEqual(self.actual[("parziali", "UN", "N", "", "")], 289)
        self.assertEqual(self.actual[("parziali", "UN", "Soggetti parziali", "", "")], 15)
        self.assertEqual(self.actual[("parziali", "UN", "N effettivo BIC", "", "")], 281)

    def test_negative_arh1_keeps_the_sign_at_odd_distances(self):
        rho = self.actual[("negative", "ARH1", "Rho", "", "")]
        self.assertLess(rho, 0)
        self.assertLess(self.actual[("negative", "ARH1", "Correlazione visita", "V1", "V2")], 0)
        self.assertGreater(self.actual[("negative", "ARH1", "Correlazione visita", "V1", "V10")], 0)
        self.assertLess(self.actual[("negative", "ARH1", "Correlazione visita", "V1", "V11")], 0)


class AffineAndOrderTests(unittest.TestCase):
    def test_affine_responses_transform_estimates_errors_and_covariance(self):
        for structure in MODELS.values():
            base, affine = table("parziali", structure), table("affini", structure)
            one, other = base["Model"].iloc[0], affine["Model"].iloc[0]
            np.testing.assert_allclose(affine["Fixed estimates"]["Estimate"],
                                       1000 + 3.25 * base["Fixed estimates"]["Estimate"], rtol=1e-10)
            np.testing.assert_allclose(affine["Fixed estimates"]["SE"], 3.25 * base["Fixed estimates"]["SE"],
                                       rtol=1e-7)
            np.testing.assert_allclose(affine["Visit covariance"], 3.25 ** 2 * base["Visit covariance"], rtol=1e-6)
            np.testing.assert_allclose(affine["Fixed-effect covariance"],
                                       3.25 ** 2 * base["Fixed-effect covariance"], rtol=1e-6, atol=1e-12)
            np.testing.assert_allclose(affine["Visit correlation"], base["Visit correlation"], atol=1e-7)
            shift = -(one["Residual df"]) * np.log(3.25)
            self.assertAlmostEqual(other["Restricted log-likelihood"], one["Restricted log-likelihood"] + shift,
                                   delta=1e-7)
            self.assertEqual(other["Parameters (logLik)"], one["Parameters (logLik)"])

    def test_sorted_rows_give_the_shuffled_result(self):
        shuffled = frame("parziali")
        order = shuffled.assign(_v=shuffled["Visita"].map({v: i for i, v in enumerate(VISITS)}))
        ordered = order.sort_values(["Soggetto", "_v"]).drop(columns="_v").reset_index(drop=True)
        for structure in MODELS.values():
            a, b = table("parziali", structure), table("parziali", structure, data=ordered)
            for name in ("Visit covariance", "Fixed-effect covariance", "Fixed estimates", "Estimated marginal means",
                         "Fixed effects"):
                pd.testing.assert_frame_equal(a[name], b[name], rtol=1e-7, atol=1e-10, obj=f"{structure} {name}")
            self.assertEqual(a["Fixed estimates"]["Visita"].tolist()[::2], VISITS)

    def test_wide_table_gives_the_long_result(self):
        long = frame("parziali")
        wide = long.pivot(index=["Soggetto", "Gruppo"], columns="Visita", values="Risposta").reset_index()
        wide.columns.name = None
        options = {"Input format": "Wide repeated measures", "Subject": "Soggetto", "Between factors": ["Gruppo"],
                   "Measurement columns": VISITS, COVARIANCE: UN, VISIT_ORDER: VISITS}
        wide_tables = mixed_analysis(wide, options).tables
        long_tables = table("parziali", UN)
        np.testing.assert_allclose(wide_tables["Visit covariance"].to_numpy(),
                                   long_tables["Visit covariance"].to_numpy(), rtol=1e-6)
        self.assertEqual(wide_tables["Model"]["Observations used"].iloc[0], 289)

    def test_arh1_depends_on_the_confirmed_order_and_csh_does_not(self):
        moved = ["V11", "V1", "V2", "V10"]
        arh1 = table("parziali", ARH1)["Model"].iloc[0]
        arh1_moved = table("parziali", ARH1, **{VISIT_ORDER: moved})["Model"].iloc[0]
        self.assertGreater(abs(arh1["Restricted log-likelihood"] - arh1_moved["Restricted log-likelihood"]), 1)
        csh = table("parziali", CSH)["Model"].iloc[0]
        csh_moved = table("parziali", CSH, **{VISIT_ORDER: moved})
        self.assertAlmostEqual(csh["Restricted log-likelihood"],
                               csh_moved["Model"].iloc[0]["Restricted log-likelihood"], delta=1e-7)
        self.assertEqual(list(csh_moved["Visit correlation"].index), moved)
        with self.assertRaises(FieldError) as raised:
            check_mixed_options(frame("parziali"), recipe(ARH1, **{VISIT_ORDER: []}))
        self.assertEqual(raised.exception.field, VISIT_ORDER)


class DiagnosticTests(unittest.TestCase):
    def test_un_names_the_pairs_without_information(self):
        data = pd.read_csv(HERE / "visite-coppie-separate.csv")
        tables = table("coppie", UN, data=data)
        status = tables["Model"]["Status"].iloc[0]
        self.assertIn("V1–V10, V1–V11, V2–V10, V2–V11", status)
        self.assertEqual(tables["Visit pairs"]["Subjects with both"].tolist(), [33, 0, 0, 0, 0, 35])
        self.assertTrue(tables["Visit covariance"].isna().all().all())
        self.assertEqual(tables["Model"]["Observations used"].iloc[0], 144)
        comparison = tables["Covariance comparison"]
        self.assertEqual(comparison.loc[CSH, "Status"], "Converged")
        self.assertIn("V1–V10", comparison.loc[UN, "Status"])
        coverage = mixed_coverage(data, recipe(UN))
        self.assertEqual(coverage["pairs"], [("V1", "V10"), ("V1", "V11"), ("V2", "V10"), ("V2", "V11")])

    def test_duplicates_name_the_subject_field_with_the_count(self):
        data = pd.read_csv(HERE / "visite-duplicate.csv")
        for check in (lambda: check_mixed_options(data, recipe(UN)), lambda: mixed_analysis(data, recipe(CSH))):
            with self.assertRaises(FieldError) as raised:
                check()
            self.assertEqual(raised.exception.field, "Subject")
            self.assertIn("measurements: 1,", str(raised.exception))
        self.assertEqual(mixed_coverage(data, recipe(UN))["duplicates"][0], 1)

    def test_no_variability_reports_the_reason_and_keeps_the_counts(self):
        data = frame("parziali").assign(Risposta=lambda f: np.where(f["Risposta"].notna(), 2.5, np.nan))
        tables = table("costante", UN, data=data)
        self.assertEqual(tables["Model"]["Status"].iloc[0], REASON_VARIANCE)
        self.assertEqual(tables["Model"]["Observations used"].iloc[0], 289)
        self.assertTrue(tables["Fixed estimates"]["Estimate"].isna().all())
        figure = mixed_analysis(data, recipe(UN, Graph=mm.CORRELATION_GRAPH)).figure
        self.assertTrue(any(text.get_gid() == "fit-status" for text in figure.axes[0].texts))

    def test_even_distances_cannot_sign_arh1(self):
        rng = np.random.default_rng(3)
        rows = []
        for subject in range(60):
            pair = (0, 2) if subject % 2 else (1, 3)  # every pair two positions apart
            for time in pair:
                rows.append((subject, time, time + rng.normal()))
        subjects, times, y = (np.array(column) for column in zip(*rows))
        fit = fit_marginal(ARH1, y.astype(float), times, subjects, times, 4, VISITS)
        self.assertEqual(fit.reason, REASON_EVEN_LAGS)
        self.assertIsNone(fit_marginal(CSH, y.astype(float), times, subjects, times, 4, VISITS).reason)

    def test_a_visit_without_observations_is_named(self):
        y, cells, subjects, times = _arrays(frame("parziali"))
        keep = times != 1
        fit = fit_marginal(UN, y[keep], cells[keep], subjects[keep], times[keep], 8, VISITS)
        self.assertEqual(fit.reason, "Visit V2 has no observation, so its variance is not estimable.")

    def test_correlation_at_the_limit_is_not_estimable(self):
        rng = np.random.default_rng(5)
        subjects = np.repeat(np.arange(40), 3)
        times = np.tile(np.arange(3), 40)
        level = np.repeat(rng.normal(size=40), 3)
        y = np.array([1, 2, 3])[times] + np.array([1.0, 2.0, 0.5])[times] * level
        for structure in (CSH, ARH1, UN):
            fit = fit_marginal(structure, y, times, subjects, times, 3, ["T1", "T2", "T3"])
            self.assertIsNotNone(fit.reason, structure)
            self.assertIsNone(fit.sigma)

    def test_cancel_stops_between_evaluations(self):
        flag = threading.Event()
        flag.set()
        with self.assertRaises(MixedModelCancelled):
            mixed_effects_anova(frame("parziali"), "Risposta", ["Visita", "Gruppo"], "Soggetto", within="Visita",
                                covariance=UN, visit_order=VISITS, cancel=flag)
        calls = []

        class Later:
            def is_set(self):
                calls.append(1)
                return len(calls) > 40

        y, cells, subjects, times = _arrays(frame("parziali"))
        with self.assertRaises(MixedModelCancelled):
            fit_marginal(UN, y, cells, subjects, times, 8, VISITS, cancel=Later())

    def test_one_within_factor_is_required(self):
        data = frame("parziali").assign(Lato=lambda f: np.where(f.index % 2, "S", "D"))
        with self.assertRaises(FieldError) as raised:
            check_mixed_options(data, {**recipe(UN), "Within factors": ["Visita", "Lato"]})
        self.assertEqual(raised.exception.field, COVARIANCE)
        self.assertIn("exactly one within-subject factor", str(raised.exception))


def _arrays(data):
    data = data.dropna()
    times = data["Visita"].map({v: i for i, v in enumerate(VISITS)}).to_numpy()
    cells = (data["Gruppo"] == "B").to_numpy().astype(int) * 4 + times
    return data["Risposta"].to_numpy(), cells, pd.factorize(data["Soggetto"])[0], times


def dense_restricted_loglik(y, cells, subjects, times, n_cells, sigma):
    """−½[(N − p) log 2π + log|V| + log|XᵀV⁻¹X| + rᵀV⁻¹r] with the full N × N covariance."""
    n = len(y)
    x = np.eye(n_cells)[cells]
    v = np.zeros((n, n))
    same = subjects[:, None] == subjects[None, :]
    v[same] = sigma[np.ix_(times, times)][same]
    lower = linalg.cholesky(v, lower=True)
    wy = linalg.solve_triangular(lower, y, lower=True)
    wx = linalg.solve_triangular(lower, x, lower=True)
    q, r = np.linalg.qr(wx)
    beta = linalg.solve_triangular(r, q.T @ wy)
    residual = wy - wx @ beta
    logdet = 2 * np.log(np.diag(lower)).sum() + 2 * np.log(np.abs(np.diag(r))).sum()
    return -0.5 * ((n - n_cells) * np.log(2 * np.pi) + logdet + residual @ residual), beta


class LargerDesignTests(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(2026)
        q, subjects = 6, 160
        sd = np.array([1.0, 1.4, .8, 2.0, 1.2, .6])
        correlation = np.array([[1, .6, .4, .3, .2, .1], [.6, 1, .5, .35, .25, .2], [.4, .5, 1, .55, .3, .2],
                                [.3, .35, .55, 1, .45, .3], [.2, .25, .3, .45, 1, .5], [.1, .2, .2, .3, .5, 1]])
        self.truth = np.outer(sd, sd) * correlation
        draws = rng.multivariate_normal(np.arange(q, dtype=float), self.truth, size=subjects)
        rows = []
        for subject, values in enumerate(draws):
            group = subject % 2
            for visit, value in enumerate(values):
                if (subject + visit) % 9 == 0:
                    continue  # partial subjects
                rows.append((subject, group, visit, value + .5 * group))
        data = np.array(rows)
        self.subjects = data[:, 0].astype(int)
        self.times = data[:, 2].astype(int)
        self.cells = data[:, 1].astype(int) * q + self.times
        self.y = data[:, 3]
        self.visits = [f"T{index + 1}" for index in range(q)]

    def test_un_with_six_visits_reaches_the_dense_optimum(self):
        fit = fit_marginal(UN, self.y, self.cells, self.subjects, self.times, 12, self.visits)
        self.assertIsNone(fit.reason)
        loglik, beta = dense_restricted_loglik(self.y, self.cells, self.subjects, self.times, 12, fit.sigma)
        self.assertAlmostEqual(fit.loglik, loglik, delta=1e-8)
        np.testing.assert_allclose(fit.beta, beta, rtol=1e-9)
        # No direction of a small symmetric change improves the dense restricted likelihood.
        rng = np.random.default_rng(1)
        for _ in range(6):
            change = rng.normal(size=(6, 6)) * 1e-3
            change = (change + change.T) / 2
            self.assertLessEqual(dense_restricted_loglik(self.y, self.cells, self.subjects, self.times, 12,
                                                         fit.sigma + change)[0], loglik + 1e-9)
        # Sampling error only: the true covariance is recovered to within a few standard errors.
        np.testing.assert_allclose(np.sqrt(np.diag(fit.sigma)), np.sqrt(np.diag(self.truth)), rtol=.2)
        self.assertEqual(fit.parameters, 21)

    def test_csh_and_arh1_on_six_visits_match_the_dense_likelihood(self):
        for structure in (CSH, ARH1):
            fit = fit_marginal(structure, self.y, self.cells, self.subjects, self.times, 12, self.visits)
            self.assertIsNone(fit.reason, structure)
            loglik, _beta = dense_restricted_loglik(self.y, self.cells, self.subjects, self.times, 12, fit.sigma)
            self.assertAlmostEqual(fit.loglik, loglik, delta=1e-8)
            self.assertEqual(fit.parameters, 7)

    def test_un_on_a_long_complete_schedule_matches_the_sample_covariance(self):
        # With one cell mean per visit and complete subjects, REML uses N-1 for the covariance.
        rng = np.random.default_rng(413)
        q, n = 24, 180
        measurements = rng.normal(size=(n, q)) + rng.normal(size=(n, 1)) * .2
        times = np.tile(np.arange(q), n)
        ids = np.repeat(np.arange(n), q)
        fit = fit_marginal(UN, measurements.ravel(), times, ids, times, q, list(range(q)))
        self.assertIsNone(fit.reason)
        self.assertEqual(fit.parameters, 300)
        np.testing.assert_allclose(fit.sigma, np.cov(measurements, rowvar=False), rtol=1e-7, atol=1e-8)
        np.testing.assert_allclose(fit.beta, measurements.mean(axis=0), atol=1e-8)

    def test_subjects_with_the_same_visits_share_one_block(self):
        patterns = Patterns(self.y, self.cells, self.subjects, self.times, 6)
        self.assertLess(len(patterns.groups), 20)
        self.assertEqual(sum(count for _v, _c, count, _t, _x in patterns.groups), 160)
        likelihood = _Likelihood(patterns, 12, None)
        value, gradient = likelihood.evaluate(self.truth)
        step = 1e-6
        change = np.zeros((6, 6))
        change[1, 3] = change[3, 1] = step
        numeric = (likelihood.evaluate(self.truth + change)[0] - likelihood.evaluate(self.truth - change)[0]) / (2 * step)
        self.assertAlmostEqual(numeric, 2 * gradient[1, 3], delta=1e-5 * max(1, abs(numeric)))


class CacheTests(unittest.TestCase):
    def test_graph_change_reuses_the_three_fits(self):
        mm.clear_cache()
        data = frame("parziali")
        before = dict(mm.STATS)
        mixed_analysis(data, recipe(UN))
        middle = dict(mm.STATS)
        result = mixed_analysis(data, recipe(UN, Graph=mm.CORRELATION_GRAPH))
        self.assertEqual(middle["fits"] - before["fits"], 3)
        self.assertEqual(mm.STATS["fits"] - middle["fits"], 0)
        self.assertEqual(mm.STATS["reused"] - middle["reused"], 3)
        image = [artist for artist in result.figure.axes[0].images if artist.get_gid() == "visit-correlation"]
        self.assertEqual(len(image), 1)
        self.assertEqual([label.get_text() for label in result.figure.axes[0].get_xticklabels()], VISITS)


class BaseRecipesTests(unittest.TestCase):
    def test_subject_effects_and_ar1_reports_keep_their_sheets(self):
        data = frame("parziali")
        base = {"Input format": "Long table", "Y": "Risposta", "Subject": "Soggetto", "Within factors": ["Visita"],
                "Between factors": ["Gruppo"]}
        subject = mixed_analysis(data, base).tables
        self.assertEqual(list(subject), ["Model", "Fixed effects", "Variance components", "Fixed estimates",
                                         "Estimated marginal means", "Subjects"])
        ar1 = mixed_analysis(data, {**base, COVARIANCE: "AR(1) for ordered visits", VISIT_ORDER: VISITS}).tables
        self.assertEqual(list(ar1), ["Model", "Fixed effects", "Variance components", "Fixed estimates",
                                     "Estimated marginal means", "Subjects"])
        self.assertNotIn("Restricted log-likelihood", ar1["Model"])


if __name__ == "__main__":
    unittest.main()
