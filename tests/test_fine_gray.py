"""Fine–Gray regression: R survival::finegray + coxph oracles, conventions, refusals, cache and cancellation."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

import numpy as np
import pandas as pd

from analisi import competing_risks_workbench as crw
from analisi import fine_gray as fg
from analisi.field_error import FieldError
from analisi.workbench import analyse

DATA = Path(__file__).resolve().parent / "data" / "fine_gray"
PROFILES = [{"Label": "A0", "Values": {"x": 0, "gruppo": "A"}}, {"Label": "B1", "Values": {"x": 1, "gruppo": "B"}}]


def dati():
    return pd.read_csv(DATA / "dati.csv")


def recipe(cause="ricaduta", **extra):
    return {fg.TIME: "tempo", fg.STATUS: "stato", fg.CENSOR: "censura", fg.EVENTS: ["ricaduta", "altra"],
            fg.CAUSE: cause, fg.PREDICTORS: ["x", "gruppo"], fg.CATEGORICAL: ["gruppo"],
            fg.BASE_LEVELS: {"gruppo": "A"}, fg.TIMES: [3, 8, 14], fg.PROFILES: PROFILES, fg.SHOW_GRAPH: False,
            **extra}


def candidate(tables):
    c, p = tables[fg.COEFFICIENTS], tables[fg.PREDICTED]
    out = {"beta_x": c.loc["x", "Coefficient"], "beta_B": c.loc["gruppo [B]", "Coefficient"],
           "se_x": c.loc["x", "Robust SE"], "se_B": c.loc["gruppo [B]", "Robust SE"],
           "shr_x": c.loc["x", "sHR"], "shr_B": c.loc["gruppo [B]", "sHR"]}
    for t in (3, 8, 14):
        for profile in ("A0", "B1"):
            out[f"cif_{profile}_t{t}"] = p[(p.Profile == profile) & (p.Time == t)]["Cumulative incidence"].iloc[0]
    return {name: float(value) for name, value in out.items()}


class ReferenceTests(unittest.TestCase):
    def test_packet_oracle_through_its_verifier(self):
        result = {cause: candidate(fg.fine_gray(dati(), recipe(cause)).tables) for cause in ("ricaduta", "altra")}
        expected = json.loads((DATA / "attesi.json").read_text(encoding="utf-8"))
        for cause, values in expected.items():
            for name, value in values.items():
                self.assertAlmostEqual(result[cause][name], value, delta=1e-9 * max(1, abs(value)), msg=(cause, name))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "candidato.json"
            path.write_text(json.dumps(result), encoding="utf-8")
            run = subprocess.run([sys.executable, str(DATA / "verifica.py"), str(path)], cwd=DATA,
                                 capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("PASS export", run.stdout)

    def test_independent_r_datasets(self):
        """Three causes with numeric codes, a text factor, ties or distinct times; and no competing events vs coxph."""
        reference = pd.read_csv(DATA / "r-indipendente.csv")
        names = {"z1": "z1", "z2": "z2", "sedeCentro": "sede [Centro]", "sedeSud": "sede [Sud]"}
        cases = (("pari-causa1", "indipendente.csv", "1"), ("pari-causa3", "indipendente.csv", "3"),
                 ("distinti-causa2", "indipendente-distinti.csv", "2"), ("senza-competitivi-cox", None, "1"))
        for case, path, cause in cases:
            with self.subTest(case=case):
                frame = pd.read_csv(DATA / (path or "indipendente.csv"))
                events = ["1", "2", "3"]
                if path is None:  # every competing event censored: Fine–Gray is the Breslow Cox fit, robust SE
                    frame.loc[frame.esito.isin([2, 3]), "esito"] = 0
                    events = ["1"]
                options = {fg.TIME: "tempo", fg.STATUS: "esito", fg.CENSOR: "0", fg.EVENTS: events, fg.CAUSE: cause,
                           fg.PREDICTORS: ["z1", "z2", "sede"], fg.BASE_LEVELS: {"sede": "Nord"},
                           fg.TIMES: [1, 5, 10, 20], fg.SHOW_GRAPH: False,
                           fg.PROFILES: [{"Label": "P", "Values": {"z1": 1, "z2": 2, "sede": "Sud"}}]}
                tables = fg.fine_gray(frame, options).tables
                coefficients, model = tables[fg.COEFFICIENTS], tables[fg.MODEL]["Value"]
                baseline, predicted = tables[fg.BASELINE], tables[fg.PREDICTED]
                got = {"loglik": model["Log pseudo-likelihood"]}
                for short, term in names.items():
                    got["beta_" + short] = coefficients.loc[term, "Coefficient"]
                    got["se_" + short] = coefficients.loc[term, "Robust SE"]
                for t in (1, 5, 10, 20):
                    hazard = baseline[baseline.Time <= t]["Baseline cumulative subdistribution hazard"]
                    got[f"H0_t{t}"] = hazard.iloc[-1] if len(hazard) else 0.0
                    got[f"cif_P_t{t}"] = predicted[predicted.Time == t]["Cumulative incidence"].iloc[0]
                rows = reference[reference.caso == case]
                self.assertGreater(len(rows), 8)
                for _, row in rows.iterrows():
                    self.assertAlmostEqual(got[row.metrica], row.valore, delta=1e-7 * max(1, abs(row.valore)),
                                           msg=row.metrica)


class ConventionTests(unittest.TestCase):
    def test_reference_level_flips_the_sign_and_keeps_predictions(self):
        a = fg.fine_gray(dati(), recipe()).tables
        b = fg.fine_gray(dati(), recipe(**{fg.BASE_LEVELS: {"gruppo": "B"}})).tables
        self.assertAlmostEqual(b[fg.COEFFICIENTS].loc["gruppo [A]", "Coefficient"],
                               -a[fg.COEFFICIENTS].loc["gruppo [B]", "Coefficient"], delta=1e-10)
        self.assertAlmostEqual(b[fg.COEFFICIENTS].loc["gruppo [A]", "Robust SE"],
                               a[fg.COEFFICIENTS].loc["gruppo [B]", "Robust SE"], delta=1e-10)
        np.testing.assert_allclose(b[fg.PREDICTED]["Cumulative incidence"], a[fg.PREDICTED]["Cumulative incidence"],
                                   rtol=1e-10)
        self.assertEqual(b[fg.REFERENCES].loc["gruppo", "Reference level"], "B")
        self.assertEqual(b[fg.REFERENCES].loc["gruppo", "Levels"], "B; A")

    def test_numeric_codes_row_order_and_saved_level_order(self):
        text = fg.fine_gray(dati(), recipe()).tables
        coded = dati().assign(stato=lambda f: f.stato.map({"censura": 0, "ricaduta": 1, "altra": 2}))
        numeric = fg.fine_gray(coded.sample(frac=1, random_state=3),
                               recipe(**{fg.CENSOR: "0", fg.EVENTS: ["1", "2"], fg.CAUSE: "1"})).tables
        for name in (fg.COEFFICIENTS, fg.PREDICTED):
            pd.testing.assert_frame_equal(numeric[name], text[name], rtol=1e-11)
        three = dati().assign(gruppo=lambda f: np.where(f.id % 3 == 0, "C", f.gruppo))
        ordered = fg.fine_gray(three, recipe(**{fg.LEVEL_ORDER: {"gruppo": ["A", "C", "B"]}, fg.PROFILES: []}))
        self.assertEqual(list(ordered.tables[fg.COEFFICIENTS].index), ["x", "gruppo [C]", "gruppo [B]"])

    def test_excluded_cell_is_an_omitted_row(self):
        frame = dati()
        frame.loc[4, "x"] = np.nan
        tables = fg.fine_gray(frame, recipe()).tables
        model = tables[fg.MODEL]["Value"]
        self.assertEqual((model["Subjects used"], model["Rows omitted (incomplete)"]), (119, 1))
        dropped = fg.fine_gray(dati().drop(index=4).reset_index(drop=True), recipe()).tables
        pd.testing.assert_frame_equal(tables[fg.COEFFICIENTS], dropped[fg.COEFFICIENTS], rtol=1e-12)

    def test_missing_scalars_and_blank_strings_use_the_same_complete_cases(self):
        expected = fg.fine_gray(dati().drop(index=4), recipe()).tables
        for column, dtype, missing in (("gruppo", object, pd.NA), ("gruppo", "string", " "),
                                       ("x", object, pd.NA), ("tempo", object, ""), ("stato", "string", " ")):
            with self.subTest(column=column, dtype=dtype, missing=missing):
                frame = dati()
                frame[column] = frame[column].astype(dtype)
                frame.loc[4, column] = missing
                actual = fg.fine_gray(frame, recipe()).tables
                self.assertEqual(actual[fg.MODEL].at["Rows omitted (incomplete)", "Value"], 1)
                pd.testing.assert_frame_equal(actual[fg.COEFFICIENTS], expected[fg.COEFFICIENTS])

    def test_counts_beyond_follow_up_and_bounded_monotone_curves(self):
        tables = fg.fine_gray(dati(), recipe(**{fg.TIMES: [0, 21, 21.5, 100]})).tables
        model = tables[fg.MODEL]["Value"]
        self.assertEqual([model[name] for name in ("Subjects used", "Events of interest", "Competing events",
                                                   "Censored")], [120, 61, 36, 23])
        predicted = tables[fg.PREDICTED]
        self.assertEqual(predicted.Status.tolist(), [fg.OK, fg.OK, fg.BEYOND, fg.BEYOND] * 2)
        self.assertTrue(predicted["Cumulative incidence"].iloc[[2, 3, 6, 7]].isna().all())
        self.assertEqual(predicted["Cumulative incidence"].iloc[0], 0.0)
        baseline = tables[fg.BASELINE]["Baseline cumulative incidence"]
        self.assertTrue((baseline.diff().dropna() >= 0).all() and baseline.between(0, 1).all())
        steep = fg.fine_gray(dati(), recipe(**{fg.PROFILES: [{"Label": "far", "Values": {"x": 40}}]})).tables
        self.assertTrue(steep[fg.PREDICTED]["Cumulative incidence"].between(0, 1).all())

    def test_default_profile_is_the_baseline_and_the_graph_is_a_step(self):
        result = fg.fine_gray(dati(), recipe(**{fg.PROFILES: [], fg.SHOW_GRAPH: True}))
        self.assertEqual(list(result.tables[fg.PROFILE_SHEET].index), [fg.BASELINE_LABEL])
        baseline = result.tables[fg.BASELINE]
        predicted = result.tables[fg.PREDICTED]
        at = lambda t: baseline[baseline.Time <= t]["Baseline cumulative incidence"].iloc[-1]  # noqa: E731
        self.assertEqual(predicted["Cumulative incidence"].tolist(), [at(3), at(8), at(14)])
        line = result.figure.axes[0].lines[0]
        self.assertEqual(line.get_drawstyle(), "steps-post")
        self.assertEqual(line.get_gid(), "fine-gray-curve-1")
        self.assertTrue(np.all((line.get_ydata() >= 0) & (line.get_ydata() <= 1)))

    def test_settings_state_the_variance_convention(self):
        settings = fg.fine_gray(dati(), recipe()).tables[fg.SETTINGS_SHEET]["Value"]
        self.assertIn("cluster = subject", settings["Variance"])
        self.assertIn("G(t−)/G(T−)", settings["Estimation"])
        self.assertEqual(settings["Ties"], "Breslow")
        self.assertIn("not a cause-specific hazard ratio", settings["Model"])


class RefusalTests(unittest.TestCase):
    def refused(self, frame, field=None, **extra):
        with self.assertRaises(ValueError) as caught:
            fg.fine_gray(frame, recipe(**extra))
        if field is not None:
            self.assertIsInstance(caught.exception, FieldError)
            self.assertEqual(caught.exception.field, field)
        return str(caught.exception)

    def test_no_events_of_interest(self):
        frame = dati().replace({"stato": {"ricaduta": "altra"}})
        self.assertIn("cause of interest ricaduta", self.refused(frame, fg.CAUSE))

    def test_duplicated_and_constant_predictors(self):
        self.assertIn('"x2" is a linear combination', self.refused(dati().assign(x2=lambda f: 2 * f.x - 1),
                                                                  **{fg.PREDICTORS: ["x", "x2", "gruppo"]}))
        self.assertIn('"k" is constant', self.refused(dati().assign(k=1.0), **{fg.PREDICTORS: ["x", "k"]}))
        self.assertIn('single level', self.refused(dati().assign(gruppo="A"), fg.PREDICTORS, **{fg.PROFILES: []}))

    def test_separation_and_non_convergence(self):
        frame = dati().assign(sep=lambda f: (f.stato == "ricaduta").astype(float))
        self.assertIn('"sep" diverges', self.refused(frame, **{fg.PREDICTORS: ["sep", "x"], fg.PROFILES: []}))
        with mock.patch.object(fg, "MAX_ITERATIONS", 1):
            fg._CACHE.clear()
            self.assertIn("did not converge", self.refused(dati()))
        fg._CACHE.clear()

    def test_codes_levels_profiles_and_times(self):
        self.assertIn("neither the censor code", self.refused(dati(), fg.STATUS, **{fg.EVENTS: ["ricaduta"],
                                                                                 fg.CAUSE: "ricaduta"}))
        self.refused(dati(), fg.CAUSE, **{fg.CAUSE: "morte"})
        self.refused(dati(), fg.BASE_LEVELS, **{fg.BASE_LEVELS: {"gruppo": "Z"}})
        self.assertIn("C is not a level", self.refused(dati(), fg.PROFILES,
                                                       **{fg.PROFILES: [{"Label": "c", "Values": {"gruppo": "C"}}]}))
        self.refused(dati(), fg.PROFILES, **{fg.PROFILES: [{"Label": "n", "Values": {"x": "abc"}}]})
        self.refused(dati(), fg.TIMES, **{fg.TIMES: [-1]})
        self.refused(dati(), fg.PREDICTORS, **{fg.PREDICTORS: []})
        self.refused(dati(), fg.PREDICTORS, **{fg.PREDICTORS: ["tempo"]})
        text = dati().assign(x=lambda f: f.x.astype(object))
        text.loc[3, "x"] = "n.d."
        self.assertIn("holds text", self.refused(text, fg.PREDICTORS))


class CacheAndCancelTests(unittest.TestCase):
    def test_profiles_times_and_graph_reuse_the_fit(self):
        fg._CACHE.clear()
        before = fg.STATS["fits"]
        first = fg.fine_gray(dati(), recipe())
        fg.fine_gray(dati(), recipe(**{fg.TIMES: [1], fg.SHOW_GRAPH: True,
                                       fg.PROFILES: [{"Label": "z", "Values": {"x": -1}}]}))
        self.assertEqual(fg.STATS["fits"], before + 1)
        again = fg.fine_gray(dati(), recipe())
        pd.testing.assert_frame_equal(again.tables[fg.COEFFICIENTS], first.tables[fg.COEFFICIENTS], check_exact=True)
        fg.fine_gray(dati(), recipe("altra"))
        self.assertEqual(fg.STATS["fits"], before + 2)

    def test_cancel_and_dispatch(self):
        fg._CACHE.clear()
        event = threading.Event()
        event.set()
        with self.assertRaises(fg.FineGrayCancelled):
            fg.fine_gray(dati(), recipe(), cancel=event)
        result = analyse(fg.METHOD, dati(), recipe(**{fg.SHOW_GRAPH: True}))
        self.assertIsNotNone(result.figure)

    def test_competing_risks_analysis_is_unchanged(self):
        """The new command reads codes through the competing-risks reader and changes nothing in that analysis."""
        options = {crw.TIME: "tempo", crw.STATUS: "stato", crw.GROUP: "gruppo", crw.CENSOR: "censura",
                   crw.EVENTS: ["ricaduta", "altra"], crw.TIMES: [3, 8, 14], crw.GRAY: crw.GRAY_PAIRWISE}
        tables = crw.competing_risks(dati(), options).tables
        self.assertEqual(list(tables), [crw.CURVES_SHEET, crw.TIMES_SHEET, crw.GRAY_SHEET, crw.PAIRWISE_SHEET,
                                        crw.SETTINGS_SHEET])
        self.assertIn("Fine–Gray regression", tables[crw.SETTINGS_SHEET].set_index("Setting")["Value"]["Not included"])


if __name__ == "__main__":
    unittest.main()
