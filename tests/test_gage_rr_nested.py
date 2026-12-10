"""Nested Gage R&R study: the delivered oracle and verifier, exact sums of squares, truncated components, a zero
total variance, the confirmation of part codes that recur under several operators (refused, given, not needed), part
codes kept by type, the balance checks with the operator or part named, replicate checks, the crossed default left
untouched, Italian words, and the components and nested measurements graphs.
"""
from fractions import Fraction
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd

from analisi import gage_rr as grr
from analisi import gage_rr_labels as labels
from analisi import gage_rr_plot as plot
from analisi.field_error import FieldError
from analisi.i18n import set_language
from analisi.workbench import GRAPH_METHODS, analyse

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "gage_rr_nested"
sys.path.insert(0, str(ROOT))
import gage_rr_nested_adapter as adapter  # noqa: E402

RECIPE = adapter.RECIPE


def study(frame, **options):
    return analyse(grr.METHOD, frame, {**RECIPE, **options})


def refused(frame, **options):
    try:
        grr.check(frame, {**RECIPE, **options})
    except FieldError as error:
        return error
    raise AssertionError("not refused")


def nested_frame(operators=("A", "B", "C"), parts=3, trials=2, seed=1):
    rng = np.random.default_rng(seed)
    rows = []
    for operator in operators:
        for part in range(1, parts + 1):
            for trial in range(1, trials + 1):
                rows.append((f"{operator}/{part}/{trial}", operator, f"P{part}", trial,
                             float(np.round(10 + rng.normal(), 3))))
    return pd.DataFrame(rows, columns=["ID", "Operatore", "Pezzo", "Replica", "Misura"])


class OracleTests(unittest.TestCase):
    def test_every_delivered_value_matches_the_oracle(self):
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
        found = {name: adapter.engine_case(name) for name in adapter.CASES}
        self.assertEqual(set(found), set(expected))

        def compare(left, right, label):
            if isinstance(left, dict):
                self.assertEqual(set(left), set(right), label)
                for key in left:
                    compare(left[key], right[key], f"{label}.{key}")
            elif isinstance(left, float):
                self.assertTrue(math.isclose(left, right, rel_tol=1e-12, abs_tol=1e-12), (label, left, right))
            else:
                self.assertEqual(left, right, label)
        for name in expected:
            compare(expected[name], found[name], name)

    def test_the_delivered_verifier_passes_on_the_adapter_output(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "risultato.json"
            adapter.write({name: adapter.engine_case(name) for name in adapter.CASES}, path)
            result = subprocess.run([sys.executable, "-I", str(DATA / "verifica.py"), str(path)],
                                    capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS: 3 casi", result.stdout)


class ArithmeticTests(unittest.TestCase):
    def test_sums_of_squares_are_exact_and_add_up(self):
        anova = study(adapter.frame("annidato")).tables[grr.ANOVA].set_index("Source")
        self.assertEqual(anova.index.tolist(), [grr.SOURCE_OPERATOR, grr.NESTED_PART, grr.REPEATABILITY, grr.TOTAL])
        self.assertEqual(anova["SS"].tolist(), [1200.0, 128.0, 12.0, 1340.0])
        self.assertEqual(anova["DF"].tolist(), [1, 4, 6, 11])
        self.assertEqual(anova.loc[grr.SOURCE_OPERATOR, "F denominator"], grr.NESTED_PART)
        self.assertEqual(anova.loc[grr.NESTED_PART, "F denominator"], grr.REPEATABILITY)
        self.assertEqual(anova["Model"].unique().tolist(), [grr.NESTED_WORD])

    def test_operator_zero_gives_an_exact_zero_f_and_a_truncated_reproducibility(self):
        result = study(adapter.frame("operatore-zero"))
        anova = result.tables[grr.ANOVA].set_index("Source")
        self.assertEqual(anova.loc[grr.SOURCE_OPERATOR, "SS"], 0.0)  # R gives 4.5e-30 here
        self.assertEqual(anova.loc[grr.SOURCE_OPERATOR, "F"], 0.0)
        self.assertEqual(anova.loc[grr.SOURCE_OPERATOR, "p"], 1.0)
        components = result.tables[grr.COMPONENTS].set_index("Source")
        self.assertEqual(components.loc[grr.REPRODUCIBILITY, "Variance"], 0.0)
        self.assertLess(components.loc[grr.REPRODUCIBILITY, "Raw estimate"], 0)
        self.assertEqual(components.loc[grr.REPRODUCIBILITY, "Note"], grr.TRUNCATED)
        self.assertTrue(result.notices)
        summary = result.tables[grr.SUMMARY]["Value"]
        self.assertEqual(summary["Negative estimates reported as zero"], grr.REPRODUCIBILITY)

    def test_a_large_offset_and_the_row_order_do_not_change_the_result(self):
        frame = adapter.frame("annidato")
        shifted = frame.assign(Misura=frame["Misura"] + 1e12)
        pd.testing.assert_series_equal(study(frame).tables[grr.ANOVA]["SS"], study(shifted).tables[grr.ANOVA]["SS"],
                                       check_exact=True)
        shuffled = frame.sample(frac=1, random_state=3).reset_index(drop=True)
        pd.testing.assert_frame_equal(study(frame).tables[grr.COMPONENTS], study(shuffled).tables[grr.COMPONENTS],
                                      check_exact=True)

    def test_zero_total_variance_leaves_the_shares_and_ndc_blank_with_their_reason(self):
        frame = adapter.frame("annidato").assign(Misura=5.25)
        result = study(frame)
        components = result.tables[grr.COMPONENTS].set_index("Source")
        self.assertTrue((components["Variance"] == 0).all())
        self.assertTrue(components[grr.SHARE].isna().all())
        self.assertTrue(components[grr.STUDY_PERCENT].isna().all())
        self.assertEqual(components.loc[grr.GRR, "Note"], grr.ZERO_TOTAL)
        anova = result.tables[grr.ANOVA].set_index("Source")
        self.assertTrue(np.isnan(anova.loc[grr.SOURCE_OPERATOR, "F"]))
        self.assertEqual(anova.loc[grr.SOURCE_OPERATOR, "Note"], grr.ZERO_DENOMINATOR)
        summary = result.tables[grr.SUMMARY]["Value"]
        self.assertEqual(summary["Number of distinct categories"], grr.NDC_ZERO)
        self.assertEqual(summary["Measurement resolution (smallest step between distinct values)"],
                         "Not estimable: fewer than 2 distinct values")
        self.assertTrue(result.notices)

    def test_summary_reports_design_resolution_and_original_column(self):
        summary = study(adapter.frame("annidato")).tables[grr.SUMMARY]["Value"]
        self.assertEqual(summary[grr.DESIGN_TYPE], grr.NESTED)
        self.assertEqual((summary["Operators"], summary["Parts per operator"], summary["Parts"],
                          summary["Measurements per part"], summary["Measurements"]), (2, 3, 6, 2, 12))
        self.assertEqual(summary["Measurement resolution (smallest step between distinct values)"], 2.0)
        self.assertEqual(summary["Measurement column (original units)"], "Misura")
        self.assertTrue(summary["Part codes"].startswith("Confirmed"))
        frame = adapter.frame("annidato").assign(Misura=[0.1, 0.3] * 6)  # 0.3 − 0.1 computed exactly, rounded once
        summary = study(frame).tables[grr.SUMMARY]["Value"]
        self.assertEqual(summary["Measurement resolution (smallest step between distinct values)"],
                         float(Fraction(0.3) - Fraction(0.1)))


class LocalCodeTests(unittest.TestCase):
    def test_recurring_codes_are_refused_until_the_recipe_confirms_them(self):
        error = refused(adapter.frame("annidato"), **{grr.LOCAL_CODES: False})
        self.assertEqual(error.field, grr.LOCAL_CODES)
        self.assertEqual(error.reason, "shared_codes")
        self.assertIn("P-01: Nora, Hugo", str(error))
        recipe = dict(RECIPE)
        del recipe[grr.LOCAL_CODES]
        with self.assertRaises(FieldError):
            analyse(grr.METHOD, adapter.frame("annidato"), recipe)
        self.assertIsNotNone(study(adapter.frame("annidato")).tables)

    def test_distinct_codes_need_no_confirmation(self):
        frame = adapter.frame("annidato")
        frame["Pezzo"] = frame["Operatore"] + "-" + frame["Pezzo"]
        result = study(frame, **{grr.LOCAL_CODES: False})
        self.assertEqual(result.tables[grr.SUMMARY]["Value"]["Part codes"],
                         "Not needed: each code under one operator")
        self.assertEqual(result.tables[grr.DESIGN]["Codes also under other operators"].tolist(), [0, 0])
        self.assertEqual(result.tables[grr.ANOVA]["SS"].tolist(), [1200.0, 128.0, 12.0, 1340.0])

    def test_a_part_is_the_pair_operator_and_code_with_the_code_kept_by_type(self):
        frame = pd.DataFrame({"Operatore": ["A"] * 4 + ["B"] * 4,
                              "Pezzo": pd.array([1, 1, "1", "1", 2, 2, "2", "2"], dtype=object),
                              "Misura": [1.0, 2.0, 5.0, 6.0, 1.5, 2.5, 7.0, 8.0]})
        options = {grr.VALUES: "Misura", grr.PART: "Pezzo", grr.OPERATOR: "Operatore", grr.DESIGN_TYPE: grr.NESTED}
        design = grr.read_design(frame, grr.read_settings(frame, options))
        self.assertIsNone(design.problem)
        self.assertEqual(design.pairs, [(0, "1 (number)"), (0, "1 (text)"), (1, "2 (number)"), (1, "2 (text)")])
        self.assertFalse(design.shared)


class BalanceTests(unittest.TestCase):
    def test_a_missing_replicate_is_refused_with_its_operator_part_and_rows(self):
        error = refused(adapter.frame("sbilanciato"))
        self.assertEqual(error.field, grr.VALUES)
        self.assertEqual(error.reason, "nested_unbalanced")
        self.assertIn("part P-03 of operator Hugo: 1", str(error))
        self.assertIn("Worksheet rows of Hugo / P-03: 11", str(error))
        design, problem = grr.preview(adapter.frame("sbilanciato"), RECIPE)
        self.assertEqual(design.defects, {5})
        self.assertIs(problem.reason, "nested_unbalanced")

    def test_several_parts_with_different_counts_are_all_listed(self):
        frame = nested_frame(trials=3)
        frame = frame.drop(index=[2, 8, 17]).reset_index(drop=True)  # A/P1, A/P3, B/P3 lose one each
        error = refused(frame, **{grr.LOCAL_CODES: True})
        self.assertIn("A / P1: 2; A / P3: 2; B / P3: 2", str(error))

    def test_an_operator_with_a_wrong_number_of_parts_is_named(self):
        frame = nested_frame()
        frame = frame[~((frame["Operatore"] == "B") & (frame["Pezzo"] == "P3"))].reset_index(drop=True)
        error = refused(frame)
        self.assertEqual(error.field, grr.PART)
        self.assertEqual(error.reason, "nested_parts")
        self.assertIn("Operator B has 2 parts; the other operators have 3", str(error))
        design, _problem = grr.preview(frame, RECIPE)
        self.assertEqual(design.operator_defects, {1})

    def test_a_part_whose_measurements_are_all_omitted_is_named(self):
        frame = nested_frame()
        frame.loc[(frame["Operatore"] == "C") & (frame["Pezzo"] == "P2"), "Misura"] = np.nan
        error = refused(frame)
        self.assertEqual(error.reason, "nested_empty")
        self.assertIn("Part P2 of operator C has no valid measurement", str(error))

    def test_one_part_per_operator_and_one_measurement_per_part_are_refused(self):
        frame = nested_frame(parts=1)
        self.assertEqual(refused(frame).reason, "nested_parts_few")
        frame = nested_frame(trials=1)
        self.assertEqual(refused(frame, **{grr.REPLICATE: None}).reason, "nested_trials")

    def test_replicate_checks_name_the_part_of_the_operator(self):
        frame = nested_frame()
        frame.loc[5, "Replica"] = 1  # A / P3 has replicate 1 twice
        error = refused(frame)
        self.assertEqual(error.field, grr.REPLICATE)
        self.assertIn("part P3 of operator A", str(error))
        frame = nested_frame()
        frame.loc[[0, 1], "Replica"] = [1, 3]
        error = refused(frame)
        self.assertEqual(error.reason, "nested_replicate_sets")

    def test_omitted_rows_keep_their_reason(self):
        frame = nested_frame(trials=3)
        frame.loc[0, "Misura"] = np.nan
        frame.loc[[3, 6, 9, 12, 15], "Misura"] = np.nan  # the design is now unbalanced; the reasons are still listed
        design, _problem = grr.preview(frame, RECIPE)
        self.assertEqual([row for row, _reason in design.omitted], [0, 3, 6, 9, 12, 15])
        self.assertIn("Misura: missing", design.omitted[0][1])


class CrossedDefaultTests(unittest.TestCase):
    def test_a_recipe_without_the_design_key_is_the_crossed_study_as_before(self):
        import gage_rr_adapter as crossed
        name, options = crossed.CASES["incrociato"]
        before = analyse(grr.METHOD, crossed.frame(name), dict(options)).tables
        after = analyse(grr.METHOD, crossed.frame(name), {**options, grr.DESIGN_TYPE: grr.CROSSED,
                                                         grr.LOCAL_CODES: True}).tables
        self.assertEqual(list(before), list(after))
        for sheet in before:
            pd.testing.assert_frame_equal(before[sheet], after[sheet], check_exact=True)
        self.assertEqual(grr.read_settings(crossed.frame(name), dict(options)).design, grr.CROSSED)

    def test_an_unknown_design_is_refused(self):
        error = refused(adapter.frame("annidato"), **{grr.DESIGN_TYPE: "Partly crossed"})
        self.assertEqual(error.field, grr.DESIGN_TYPE)


class LabelTests(unittest.TestCase):
    def tearDown(self):
        set_language("en")

    def test_italian_words_and_headers(self):
        tables = study(adapter.frame("annidato")).tables
        set_language("it")
        caption, names = labels.labels(grr.DESIGN, tables[grr.DESIGN])
        self.assertEqual(caption, "Disegno")
        self.assertEqual(names["Measurements per part"], "Misure per pezzo")
        self.assertEqual(labels.cells(grr.DESIGN, tables[grr.DESIGN]).index.name, "Operatore")
        anova = labels.cells(grr.ANOVA, tables[grr.ANOVA])
        self.assertEqual(anova["Source"].tolist()[:2], ["Operatore", "Pezzo (operatore)"])
        self.assertEqual(anova["Model"].iloc[0], "Annidato")
        summary = labels.cells(grr.SUMMARY, tables[grr.SUMMARY])
        self.assertEqual(summary.loc["Disegno Gage R&R", "Value"], "Annidato")
        self.assertEqual(summary.loc["Colonna della misura (unità originali)", "Value"], "Misura")
        settings = labels.cells(grr.SETTINGS_SHEET, tables[grr.SETTINGS_SHEET])
        self.assertEqual(settings.loc["Codici di pezzo locali a ogni operatore", "Value"], "Sì")


class GraphTests(unittest.TestCase):
    def test_graph_methods_and_the_linked_pair_of_each_design(self):
        self.assertIn(plot.NESTED_METHOD, GRAPH_METHODS)
        self.assertEqual(plot.CROSSED_METHODS, (plot.COMPONENTS_METHOD, plot.INTERACTION_METHOD))
        self.assertEqual(plot.NESTED_METHODS, (plot.COMPONENTS_METHOD, plot.NESTED_METHOD))

    def test_nested_graph_groups_parts_by_operator_and_selects_rows(self):
        tables = study(adapter.frame("annidato")).tables
        means = tables[grr.MEANS]
        figure = analyse(plot.NESTED_METHOD, means, {}).figure
        meta = getattr(figure, plot.ATTR_DATA)
        self.assertEqual(meta["x"].tolist(), [1, 2, 3, 4, 5, 6])
        self.assertEqual(meta["operator"], ["Nora"] * 3 + ["Hugo"] * 3)
        self.assertEqual(len(meta["tokens"]), 6)
        descending = getattr(analyse(plot.NESTED_METHOD, means, {plot.PART_ORDER: plot.DESCENDING}).figure,
                             plot.ATTR_DATA)
        self.assertEqual(descending["x"].tolist(), [3, 2, 1, 6, 5, 4])  # within each operator only
        gids = {artist.get_gid() for artist in figure.axes[0].get_children() if artist.get_gid()}
        self.assertTrue({"grr-range-0", "grr-operator-mean-1", "grr-separator-1", "grr-group-0"} <= gids)
        components = analyse(plot.COMPONENTS_METHOD, tables[grr.COMPONENTS], {}).figure
        self.assertEqual(len([p for p in components.axes[0].patches if (p.get_gid() or "").startswith("grr-bar")]),
                         5)

    def test_each_design_graph_refuses_the_other_design(self):
        import gage_rr_adapter as crossed
        nested_means = study(adapter.frame("annidato")).tables[grr.MEANS]
        with self.assertRaises(FieldError):
            analyse(plot.INTERACTION_METHOD, nested_means, {})
        crossed_means = crossed.engine_tables("incrociato")[grr.MEANS]
        with self.assertRaises(FieldError):
            analyse(plot.NESTED_METHOD, crossed_means, {})


class NoticeTests(unittest.TestCase):
    def tearDown(self):
        set_language("en")

    def test_notices_follow_the_language(self):
        flat = adapter.frame("annidato").copy()
        flat["Misura"] = 100.0
        zero = analyse(grr.METHOD, flat, dict(adapter.RECIPE)).notices
        truncated = analyse(grr.METHOD, adapter.frame("operatore-zero"), dict(adapter.RECIPE)).notices
        self.assertEqual([labels.notice(text) for text in zero + truncated], list(zero + truncated))
        set_language("it")
        self.assertEqual(labels.notice(zero[0]),
                         "Tutte le misure sono uguali: le componenti sono nulle e le quote non sono stimabili.")
        self.assertEqual(labels.notice(truncated[0]),
                         "Stime di varianza negative riportate come zero: Riproducibilità. I valori grezzi restano "
                         "nella tabella Componenti della varianza.")
        self.assertEqual(labels.notice("Something else"), "Something else")


if __name__ == "__main__":
    unittest.main()
