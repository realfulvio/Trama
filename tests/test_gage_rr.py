"""Crossed Gage R&R study: the delivered R oracle and verifier, exact sums of squares, the interaction and additive
models, negative components, a zero Gage R&R, the balance checks with the faulty combination named, the replicate
role, specification limits and k, the sheets, the row identities of the means, Italian words, and the two linked
graphs.
"""
import csv
import math
from pathlib import Path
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
from analisi.workbench import GRAPH_METHODS, GROUPS, METHODS, analyse

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "gage_rr"
sys.path.insert(0, str(ROOT))
import gage_rr_adapter as adapter  # noqa: E402

BASE = {grr.VALUES: "Valore", grr.PART: "Pezzo", grr.OPERATOR: "Operatore", grr.ID: "ID"}


def expected():
    with (DATA / "atteso.tsv").open(encoding="utf-8-sig", newline="") as stream:
        return {(row["caso"], row["chiave"]): None if row["valore"] in ("", "NA") else float(row["valore"])
                for row in csv.DictReader(stream, delimiter="\t")}


def study(frame, **options):
    return analyse(grr.METHOD, frame, {**BASE, **options})


def refused(frame, **options):
    try:
        grr.check(frame, {**BASE, **options})
    except FieldError as error:
        return error
    raise AssertionError("not refused")


class OracleTests(unittest.TestCase):
    def test_every_delivered_value_matches_the_r_oracle(self):
        found = {(case, key): value for case, key, value in
                 adapter.candidate({case: adapter.engine_tables(case) for case in adapter.CASES})}
        reference = expected()
        self.assertEqual(len(reference), 350)
        for key, value in reference.items():
            with self.subTest(key=key):
                self.assertIn(key, found)
                if value is None:
                    self.assertIsNone(found[key])
                else:
                    self.assertTrue(math.isclose(found[key], value, rel_tol=1e-8, abs_tol=1e-10),
                                    (found[key], value))

    def test_the_delivered_verifier_passes_on_the_adapter_output(self):
        import subprocess
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "out.tsv"
            adapter.write(adapter.candidate({case: adapter.engine_tables(case) for case in adapter.CASES}), path)
            result = subprocess.run([sys.executable, "-I", str(DATA / "verifica.py"), str(path)],
                                    capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS: 350", result.stdout)


class ArithmeticTests(unittest.TestCase):
    def test_sums_of_squares_are_exact_and_add_up(self):
        anova = adapter.engine_tables("incrociato")[grr.ANOVA].set_index("Source")
        self.assertEqual(anova["SS"].tolist(), [288.0, 48.0, 8.0, 12.0, 356.0])
        parts = anova.loc[[grr.SOURCE_PART, grr.SOURCE_OPERATOR, grr.SOURCE_INTERACTION, grr.REPEATABILITY], "SS"]
        self.assertEqual(float(parts.sum()), anova.loc[grr.TOTAL, "SS"])
        self.assertEqual(anova.loc[grr.TOTAL, "DF"], 11)

    def test_a_large_offset_does_not_change_the_sums_of_squares(self):
        frame = adapter.frame("incrociato")
        shifted = frame.assign(Valore=frame["Valore"] + 1e12)
        first = study(frame).tables[grr.ANOVA]
        second = study(shifted).tables[grr.ANOVA]
        pd.testing.assert_series_equal(first["SS"], second["SS"], check_exact=True)

    def test_row_order_does_not_change_the_result(self):
        frame = adapter.frame("incrociato")
        shuffled = frame.sample(frac=1, random_state=4).reset_index(drop=True)
        first = study(frame).tables[grr.COMPONENTS]
        second = study(shuffled).tables[grr.COMPONENTS]
        pd.testing.assert_frame_equal(first, second, check_exact=True)

    def test_additive_model_pools_the_interaction_into_the_error(self):
        tables = study(adapter.frame("incrociato"), **{grr.MODEL: grr.ADDITIVE}).tables
        anova = tables[grr.ANOVA].set_index("Source")
        self.assertNotIn(grr.SOURCE_INTERACTION, anova.index)
        self.assertIn(grr.POOLED, anova.index)
        self.assertEqual(anova.loc[grr.POOLED, "DF"], 8)
        components = tables[grr.COMPONENTS].set_index("Source")
        self.assertNotIn(grr.SOURCE_INTERACTION, components.index)

    def test_negative_component_reported_as_zero_with_its_raw_value_and_a_notice(self):
        name, options = adapter.CASES["componenti_negative"]
        result = analyse(grr.METHOD, adapter.frame(name), dict(options))
        components = result.tables[grr.COMPONENTS].set_index("Source")
        negative = components[components["Raw estimate"].astype(float) < 0]
        self.assertTrue(len(negative))
        self.assertTrue((negative["Variance"].astype(float) == 0).all())
        self.assertTrue(result.notices)

    def test_zero_gage_rr_leaves_ndc_not_estimable(self):
        name, options = adapter.CASES["errore_nullo"]
        summary = analyse(grr.METHOD, adapter.frame(name), dict(options)).tables[grr.SUMMARY]["Value"]
        self.assertEqual(summary["Gage R&R variance"], 0)
        self.assertIsInstance(summary["Number of distinct categories"], str)

    def test_tolerance_needs_both_limits_and_k_scales_the_study_variation(self):
        frame = adapter.frame("incrociato")
        without = study(frame).tables[grr.COMPONENTS]
        self.assertTrue(without[grr.TOLERANCE_PERCENT].isna().all())
        six = study(frame, **{grr.LSL: 80.0, grr.USL: 120.0}).tables[grr.COMPONENTS].set_index("Source")
        five = study(frame, **{grr.K: 5.15, grr.LSL: 80.0, grr.USL: 120.0}).tables[grr.COMPONENTS].set_index("Source")
        self.assertAlmostEqual(six.loc[grr.GRR, "Study variation"], 6 * six.loc[grr.GRR, "SD"], places=12)
        self.assertAlmostEqual(five.loc[grr.GRR, "Study variation"], 5.15 * five.loc[grr.GRR, "SD"], places=12)
        self.assertAlmostEqual(six.loc[grr.GRR, grr.TOLERANCE_PERCENT],
                               100 * 6 * six.loc[grr.GRR, "SD"] / 40, places=10)
        self.assertEqual(six.loc[grr.GRR, grr.STUDY_PERCENT], five.loc[grr.GRR, grr.STUDY_PERCENT])

    def test_numbers_accept_a_decimal_comma_and_the_unicode_minus(self):
        self.assertEqual(grr.number("5,15"), 5.15)
        self.assertEqual(grr.number("−2,5"), -2.5)
        self.assertEqual(grr.number(" 6 "), 6.0)
        self.assertIsNone(grr.number(""))
        self.assertEqual(grr.number("abc"), "abc")


class DesignTests(unittest.TestCase):
    def test_unbalanced_and_missing_measurement_name_p3_o2(self):
        for name in ("sbilanciato", "misura-mancante"):
            with self.subTest(name=name):
                error = refused(adapter.frame(name))
                self.assertEqual(error.field, grr.VALUES)
                self.assertIn("P3 / O2: 1", str(error))
                self.assertIn("11", str(error))
                design, problem = grr.preview(adapter.frame(name), BASE)
                self.assertEqual(design.defects, {(2, 1)})
                self.assertIsNotNone(problem)

    def test_repeated_replicate_is_refused_only_with_the_replicate_role(self):
        frame = adapter.frame("replica-doppia")
        self.assertEqual(study(frame).tables[grr.SUMMARY]["Value"]["Measurements per combination"], 2)
        error = refused(frame, **{grr.REPLICATE: "Replica"})
        self.assertEqual(error.field, grr.REPLICATE)
        self.assertIn("P3 / O2", str(error))
        self.assertIn("11–12", str(error))

    def test_a_missing_combination_is_named(self):
        frame = adapter.frame("incrociato")
        frame = frame[~((frame["Pezzo"] == "P3") & (frame["Operatore"] == "O2"))]
        error = refused(frame)
        self.assertIn("P3 / O2", str(error))
        self.assertIn("no valid measurement", str(error))

    def test_the_same_replicate_excluded_everywhere_stays_balanced(self):
        rows = [{"ID": f"{p}-{o}-{r}", "Pezzo": f"P{p}", "Operatore": f"O{o}", "Replica": r,
                 "Valore": 10.0 * p + o + r / 10} for p in range(1, 4) for o in range(1, 3) for r in range(1, 4)]
        frame = pd.DataFrame(rows)
        frame.attrs["excluded_cells"] = [(row, "Valore") for row in np.flatnonzero(frame["Replica"] == 3)]
        tables = study(frame, **{grr.REPLICATE: "Replica"}).tables
        self.assertEqual(tables[grr.SUMMARY]["Value"]["Measurements per combination"], 2)
        self.assertEqual(len(tables[grr.OMITTED]), 6)
        frame.attrs["excluded_cells"] = [(0, "Valore")]
        self.assertIn("P1 / O1", str(refused(frame, **{grr.REPLICATE: "Replica"})))

    def test_one_measurement_per_combination_and_too_few_levels(self):
        frame = adapter.frame("incrociato")
        single = frame[frame["Replica"] == 1]
        self.assertEqual(refused(single).field, grr.VALUES)
        one_operator = frame[frame["Operatore"] == "O1"]
        self.assertEqual(refused(one_operator).field, grr.OPERATOR)

    def test_recipe_refusals(self):
        frame = adapter.frame("incrociato")
        self.assertEqual(refused(frame, **{grr.K: 0.0}).field, grr.K)
        self.assertEqual(refused(frame, **{grr.K: "x"}).field, grr.K)
        self.assertIn(refused(frame, **{grr.LSL: 80.0}).field, (grr.LSL, grr.USL))
        self.assertIn(refused(frame, **{grr.LSL: 120.0, grr.USL: 80.0}).field, (grr.LSL, grr.USL))
        self.assertEqual(refused(frame, **{grr.OPERATOR: "Pezzo"}).field, grr.OPERATOR)
        self.assertEqual(refused(frame, **{grr.PART: "gone"}).field, grr.PART)
        self.assertEqual(refused(frame, **{grr.MODEL: "other"}).field, grr.MODEL)

    def test_blank_and_non_numeric_measurements_are_omitted_with_their_reason(self):
        frame = adapter.frame("incrociato")
        extra = pd.DataFrame({"ID": ["x1", "x2"], "Pezzo": ["P1", "P2"], "Operatore": ["O1", "O1"],
                              "Replica": [3, 3], "Valore": [np.nan, np.nan]})
        tables = study(pd.concat([frame, extra], ignore_index=True)).tables
        omitted = tables[grr.OMITTED]
        self.assertEqual(omitted["Row"].tolist(), [13, 14])
        self.assertEqual(tables[grr.SUMMARY]["Value"]["Omitted rows"], 2)


class SheetTests(unittest.TestCase):
    def tearDown(self):
        set_language("en")

    def test_sheets_catalog_and_means_identities(self):
        self.assertIn(grr.METHOD, METHODS)
        group = next(methods for methods in GROUPS.values() if grr.METHOD in methods)
        self.assertEqual(group.index(grr.METHOD), group.index("Shewhart control charts") + 1)
        self.assertTrue(set(plot.METHODS) <= set(GRAPH_METHODS))
        tables = adapter.engine_tables("incrociato")
        self.assertEqual(list(tables), list(grr.SHEETS))
        means = tables[grr.MEANS]
        self.assertEqual(len(means), 6)
        self.assertEqual(means["Source rows"].iloc[2], "5–6")
        self.assertEqual(len(means.attrs[grr.ROWS_ATTR]), 6)

    def test_italian_labels_and_words(self):
        set_language("it")
        tables = adapter.engine_tables("incrociato")
        caption, headers = labels.labels(grr.COMPONENTS, tables[grr.COMPONENTS])
        self.assertEqual(caption, "Componenti della varianza")
        self.assertEqual(headers.get("Variance"), "Varianza")
        shown = labels.cells(grr.COMPONENTS, tables[grr.COMPONENTS])
        self.assertIn("Ripetibilità", shown["Source"].tolist())
        error = refused(adapter.frame("sbilanciato"))
        from analisi.gage_rr_text import ERROR_PREFIX
        from analisi.i18n import translate_message
        self.assertIn("Il disegno non è bilanciato", translate_message(error, ERROR_PREFIX))


class GraphTests(unittest.TestCase):
    def test_components_graph_metrics_and_tolerance(self):
        tables = adapter.engine_tables("incrociato")
        figure = plot.graph(plot.COMPONENTS_METHOD, tables[grr.COMPONENTS], {plot.METRIC: plot.TOLERANCE_PERCENT}).figure
        meta = getattr(figure, plot.ATTR_DATA)
        self.assertTrue(meta["tolerance"])
        texts = [text.get_text().strip() for text in figure.axes[0].texts]
        value = tables[grr.COMPONENTS].set_index("Source").loc[grr.GRR, grr.TOLERANCE_PERCENT]
        self.assertIn(plot.number_text(value), texts)  # every digit on the bar
        additive = adapter.engine_tables("senza_interazione")
        meta = getattr(plot.graph(plot.COMPONENTS_METHOD, additive[grr.COMPONENTS]).figure, plot.ATTR_DATA)
        self.assertFalse(meta["tolerance"])

    def test_interaction_graph_order_and_nearest_point(self):
        means = adapter.engine_tables("incrociato")[grr.MEANS]
        figure = plot.graph(plot.INTERACTION_METHOD, means, {plot.PART_ORDER: plot.ORDERS[2]}).figure
        meta = getattr(figure, plot.ATTR_DATA)
        self.assertEqual(meta["parts"], ["P3", "P2", "P1"])
        self.assertEqual(len(figure.axes[0].lines), 2)
        figure.canvas.draw()
        axes = figure.axes[0]
        index = next(i for i, (p, o) in enumerate(zip(meta["part"], meta["operator"])) if (p, o) == ("P2", "O1"))
        pixel = axes.transData.transform((meta["x"][index], meta["y"][index]))
        self.assertEqual(plot.nearest(meta, axes, tuple(pixel)), index)
        plot.highlight(figure, index)
        self.assertEqual(meta["selected"], index)


if __name__ == "__main__":
    unittest.main()
