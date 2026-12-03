"""Paired comparison of two time-dependent AUCs: the packet cases, the oracle, the shared cohort and censoring curve,
symmetry and identity, the single-score ROC unchanged, refusals, the bootstrap load, cancellation, cache and graphs."""
import json
from pathlib import Path
import runpy
import subprocess
import sys
import threading
import unittest
from unittest import mock

import numpy as np
import pandas as pd

from analisi import time_roc as troc
from analisi import time_roc_compare as cmp
from analisi import time_roc_compare_plot as plot
from analisi.field_error import FieldError

DATA = Path(__file__).resolve().parent / "data" / "time_roc_compare"
HORIZONS = [0, 3.5, 5, 8, 9]


def packet():
    """The worksheet of the packet with A excluded on R15 and C = A with R14 blank (the identity case)."""
    frame = pd.read_csv(DATA / "dati.csv")
    frame.loc[frame["ID"] == "R15", "A"] = np.nan
    frame["C"] = frame["A"]
    frame.loc[frame["ID"] == "R14", "C"] = np.nan
    return frame


def recipe(a="A", b="B", lower_b=False, bootstrap=True, **extra):
    return {troc.TIME: "Tempo", troc.STATUS: "Stato", troc.EVENT: "evento", troc.CENSOR: "censura", troc.ID: "ID",
            cmp.SCORE_A: a, cmp.SCORE_B: b, cmp.DIRECTION_A: troc.HIGHER,
            cmp.DIRECTION_B: troc.LOWER if lower_b else troc.HIGHER, troc.HORIZONS: HORIZONS,
            troc.BOOTSTRAP: bootstrap, troc.REPLICATES: 199, troc.SEED: 20261203, troc.LEVEL: 95.0, **extra}


CASES = {"forward": {}, "reverse": {"a": "B", "b": "A"}, "b_lower": {"lower_b": True}, "identical": {"b": "C"}}


def number(value):
    return None if value != value else float(value)


def candidate(results):
    out = {}
    for name, result in results.items():
        used = result.tables[cmp.DATA_USED]
        out.setdefault("included_ids", used.loc[used["Used"] == troc.YES, "Subject ID"].tolist())
        out[name] = [{"horizon": float(row["Time"]), "cases": int(row["Cases"]), "controls": int(row["Controls"]),
                      "censored": int(row["Censored by time"]), "auc_a": number(row["AUC A"]),
                      "auc_b": number(row["AUC B"]), "difference": number(row[cmp.DIFFERENCE]),
                      "valid_replicates": int(row["Valid replicates"]), "lower": number(row["Difference CI lower"]),
                      "upper": number(row["Difference CI upper"])}
                     for _, row in result.tables[cmp.SUMMARY].iterrows()]
    return {key: out[key] for key in ("included_ids", *CASES)}


class PacketTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cmp._CACHE.clear()
        cls.results = {name: cmp.compare(packet(), recipe(**kwargs)) for name, kwargs in CASES.items()}

    def test_four_cases_pass_the_packet_verifier(self):
        check = runpy.run_path(str(DATA / "verifica.py"), run_name="verifier")["check"]
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
        check(expected, candidate(self.results))

    def test_oracle_reproduces_the_expected_file(self):
        output = subprocess.run([sys.executable, "-I", str(DATA / "oracolo.py")], capture_output=True, text=True,
                                check=True).stdout
        self.assertEqual(json.loads(output), json.loads((DATA / "atteso.json").read_text(encoding="utf-8")))

    def test_swap_changes_the_sign_and_identity_gives_zero(self):
        forward = self.results["forward"].tables[cmp.SUMMARY]
        reverse = self.results["reverse"].tables[cmp.SUMMARY]
        np.testing.assert_array_equal(reverse[cmp.DIFFERENCE].to_numpy(), -forward[cmp.DIFFERENCE].to_numpy())
        np.testing.assert_array_equal(reverse["AUC A"].to_numpy(), forward["AUC B"].to_numpy())
        same = self.results["identical"].tables[cmp.SUMMARY]
        ok = same["Status"] == troc.OK
        self.assertTrue((same.loc[ok, cmp.DIFFERENCE] == 0).all())
        published = same["Interval"] == troc.OK
        self.assertTrue(published.any())
        self.assertTrue((same.loc[published, ["Difference CI lower", "Difference CI upper"]] == 0).all().all())

    def test_not_estimable_rows_are_kept_with_reason_and_blank_cells(self):
        summary = self.results["forward"].tables[cmp.SUMMARY]
        self.assertEqual(summary["Time"].tolist(), HORIZONS)
        self.assertEqual(summary["Status"].iloc[0], troc.NO_CASES)
        self.assertEqual(summary["Status"].iloc[4], troc.NO_CONTROLS)
        self.assertEqual(summary["Interval"].iloc[0], cmp.NOT_ESTIMABLE)
        self.assertEqual(summary["Interval"].iloc[3], troc.FEW_VALID)  # 133 of 199 valid at 8
        for column in ("AUC A", "AUC B", cmp.DIFFERENCE, "Difference CI lower", "Difference CI upper"):
            self.assertTrue(np.isnan(summary[column].iloc[0]), column)
        self.assertEqual(list(summary.columns[:3]), ["Time", "Status", "Interval"])  # outcome near the left edge

    def test_data_used_names_the_missing_score(self):
        used = self.results["forward"].tables[cmp.DATA_USED].set_index("Subject ID")
        self.assertEqual(used.loc["R13", "Reason"], cmp.BLANK_A)
        self.assertEqual(used.loc["R14", "Reason"], cmp.BLANK_B)
        self.assertEqual(used.loc["R15", "Reason"], cmp.BLANK_A)
        frame = packet()
        frame.loc[0, ["A", "B"]] = np.nan
        both = cmp.compare(frame, recipe(bootstrap=False)).tables[cmp.DATA_USED]
        self.assertEqual(both["Reason"].iloc[0], cmp.BLANK_BOTH)
        identity = self.results["identical"].tables[cmp.DATA_USED]
        self.assertEqual(identity["Used"].tolist(), self.results["forward"].tables[cmp.DATA_USED]["Used"].tolist())

    def test_coordinates_are_long_with_markers_in_the_units_of_each_score(self):
        coordinates = self.results["b_lower"].tables[cmp.COORDINATES]
        self.assertEqual(list(coordinates.columns), cmp.COORDINATE_COLUMNS)
        self.assertEqual(set(coordinates["Score"]), {"A", "B"})
        b = coordinates[(coordinates["Score"] == "B") & (coordinates["Time"] == 5.0)]
        cutoffs = b["Cutoff"].dropna().to_numpy()
        self.assertTrue(np.all(np.diff(cutoffs) > 0))  # Lower: the riskiest (smallest) B comes first
        self.assertTrue(set(cutoffs) <= set(packet()["B"].dropna()))
        self.assertEqual((b["FPR"].iloc[-1], b["TPR"].iloc[-1]), (1.0, 1.0))

    def test_settings_keep_names_directions_and_parameters(self):
        settings = self.results["b_lower"].tables[cmp.SETTINGS_SHEET]["Value"]
        self.assertEqual((settings["Score A column"], settings["Score B column"]), ("A", "B"))
        self.assertEqual(settings["Direction B"], troc.DIRECTION_TEXT[troc.LOWER])
        self.assertEqual((settings["Replicates"], settings["Seed"]), (199, "20261203"))


class SingleScoreAgreementTests(unittest.TestCase):
    def test_each_auc_and_curve_is_the_single_score_roc_on_the_common_cohort(self):
        frame = packet()
        result = cmp.compare(frame, recipe(lower_b=True, bootstrap=False))
        common = frame.copy()
        common.loc[common[["A", "B"]].isna().any(axis=1), ["A", "B"]] = np.nan
        for marker, column, direction in (("A", "A", troc.HIGHER), ("B", "B", troc.LOWER)):
            single, _, _ = troc.run(common, {troc.TIME: "Tempo", troc.STATUS: "Stato", troc.EVENT: "evento",
                                             troc.CENSOR: "censura", troc.SCORE: column, troc.DIRECTION: direction,
                                             troc.ID: "ID", troc.HORIZONS: HORIZONS})
            summary = result.tables[cmp.SUMMARY]
            np.testing.assert_array_equal(summary[f"AUC {marker}"].to_numpy(), single[troc.SUMMARY]["AUC"].to_numpy())
            for name in ("G(t)", "Case weight sum", "Control weight sum", "Cases", "Controls"):
                np.testing.assert_array_equal(summary[name].to_numpy(), single[troc.SUMMARY][name].to_numpy())
            mine = result.tables[cmp.COORDINATES]
            mine = mine[mine["Score"] == marker].drop(columns="Score").reset_index(drop=True)
            pd.testing.assert_frame_equal(mine, single[troc.COORDINATES], check_exact=True)

    def test_one_censoring_curve_per_replicate(self):
        cmp._CACHE.clear()
        with mock.patch.object(troc, "censoring_curve", wraps=troc.censoring_curve) as curve:
            cmp.compare(packet(), recipe())
        self.assertEqual(curve.call_count, 1 + 199)

    def test_the_bootstrap_draws_are_those_of_the_single_score_roc(self):
        """Same seed and cohort: the AUC limits of A alone come from the same resamples."""
        cmp._CACHE.clear()
        troc._CACHE.clear()
        draws = []
        real = np.random.Generator

        class Spy:
            def __init__(self, bits):
                self.generator = real(bits)

            def integers(self, *args, **kwargs):
                values = self.generator.integers(*args, **kwargs)
                draws.append(values.copy())
                return values

        with mock.patch("numpy.random.Generator", Spy):
            cmp.compare(packet(), recipe(b="C"))
            pair = draws[:]
            draws.clear()
            common = packet()
            common.loc[common[["A", "B"]].isna().any(axis=1), "A"] = np.nan
            troc.run(common, {troc.TIME: "Tempo", troc.STATUS: "Stato", troc.EVENT: "evento",
                              troc.CENSOR: "censura", troc.SCORE: "A", troc.ID: "ID", troc.HORIZONS: HORIZONS,
                              troc.BOOTSTRAP: True, troc.REPLICATES: 199, troc.SEED: 20261203})
        self.assertEqual(len(pair), 199)
        for left, right in zip(pair, draws):
            np.testing.assert_array_equal(left, right)


class TimeRocAgreementTests(unittest.TestCase):
    def test_point_estimates_match_timeroc_on_distinct_times(self):
        """r-timeROC-confronto.csv: timeROC 0.4.1, marginal weights, horizons strictly between observed times."""
        frame = pd.read_csv(DATA / "coorte.csv")
        reference = pd.read_csv(DATA / "r-timeROC-confronto.csv")
        for direction in (troc.HIGHER, troc.LOWER):
            options = {troc.TIME: "Tempo", troc.STATUS: "Evento", troc.EVENT: "1", troc.CENSOR: "0",
                       cmp.SCORE_A: "A", cmp.SCORE_B: "B", cmp.DIRECTION_B: direction,
                       troc.HORIZONS: [1.05, 2.55, 5.05, 8.05]}
            summary = cmp.compare(frame, options).tables[cmp.SUMMARY]
            expected = reference[reference["direction_b"] == direction]
            for mine, theirs in (("AUC A", "auc_a"), ("AUC B", "auc_b"), (cmp.DIFFERENCE, "difference")):
                np.testing.assert_allclose(summary[mine].to_numpy(), expected[theirs].to_numpy(), rtol=0,
                                           atol=1e-12, err_msg=f"{direction} {mine}")


class RefusalTests(unittest.TestCase):
    def refused(self, options, field, frame=None):
        with self.assertRaises(FieldError) as raised:
            cmp.check_options(packet() if frame is None else frame, options)
        self.assertEqual(raised.exception.field, field, str(raised.exception))
        return str(raised.exception)

    def test_recipe(self):
        self.refused(recipe(b="A"), cmp.SCORE_B)
        self.refused(recipe(a="Tempo"), cmp.SCORE_A)
        self.refused(recipe(b=""), cmp.SCORE_B)
        self.refused(recipe(b="Z"), cmp.SCORE_B)
        self.refused({**recipe(), troc.ID: "B"}, troc.ID)
        self.refused({**recipe(), cmp.DIRECTION_B: "Up"}, cmp.DIRECTION_B)
        self.refused({**recipe(), troc.HORIZONS: []}, troc.HORIZONS)
        self.refused({**recipe(), troc.REPLICATES: 10}, troc.REPLICATES)
        self.refused({**recipe(), troc.CENSOR: "zero"}, troc.STATUS)

    def test_worksheet(self):
        frame = packet().astype({"B": object})
        frame.loc[2, "B"] = "alto"
        self.assertIn('"B"', self.refused(recipe(), cmp.SCORE_B, frame))
        frame = packet()
        frame.loc[1, "ID"] = "R01"
        self.refused(recipe(), troc.ID, frame)
        frame = packet()
        frame["B"] = np.nan
        self.refused(recipe(), troc.TIME, frame)

    def test_the_bootstrap_load_counts_both_scores(self):
        n, horizons = 50_000, 8
        frame = pd.DataFrame({"Tempo": np.arange(1, n + 1, dtype=float), "Stato": np.tile(["evento", "censura"], n // 2),
                              "A": np.arange(n, dtype=float), "B": np.arange(n, dtype=float)[::-1], "ID": np.arange(n)})
        options = {**recipe(), troc.HORIZONS: list(range(1, horizons + 1)), troc.REPLICATES: 501}
        allowed = troc.BUDGET // (n * horizons)  # 1000 for one score
        self.assertGreater(501, allowed // 2)
        text = self.refused(options, troc.REPLICATES, frame)
        self.assertIn("× 2 scores", text)
        cmp.check_options(frame, {**options, troc.REPLICATES: 500})
        troc.check_options(frame.rename(columns={"A": "Score"}), {troc.TIME: "Tempo", troc.STATUS: "Stato",
                                                                   troc.EVENT: "evento", troc.CENSOR: "censura",
                                                                   troc.SCORE: "Score", troc.BOOTSTRAP: True,
                                                                   troc.REPLICATES: 1000,
                                                                   troc.HORIZONS: options[troc.HORIZONS]})


class WorkerTests(unittest.TestCase):
    def test_cancel_and_progress(self):
        cmp._CACHE.clear()
        stop = threading.Event()
        seen = []

        def progress(done, total):
            seen.append(done)
            if done >= 20:
                stop.set()

        with self.assertRaises(troc.TimeRocCancelled):
            cmp.compare(packet(), recipe(**{troc.REPLICATES: 5000}), cancel=stop, progress=progress)
        self.assertTrue(seen)
        self.assertEqual(len(cmp._CACHE), 0)  # nothing half-done is cached

    def test_graph_options_reuse_the_estimate(self):
        cmp._CACHE.clear()
        cmp.compare(packet(), recipe())
        with mock.patch.object(troc, "_horizons", side_effect=AssertionError("a new estimate")):
            hidden = cmp.compare(packet(), {**recipe(), troc.SHOW_GRAPH: False, cmp.LINKED_AUC: True})
        self.assertIsNone(hidden.figure)


class GraphTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cmp._CACHE.clear()
        cls.result = cmp.compare(packet(), recipe())

    def test_difference_graph_breaks_where_not_estimable(self):
        axes = self.result.figure.axes[0]
        line = next(item for item in axes.lines if item.get_gid() == plot.GID_DIFFERENCE)
        y = np.asarray(line.get_ydata(), dtype=float)
        summary = self.result.tables[cmp.SUMMARY]
        np.testing.assert_array_equal(y, summary[cmp.DIFFERENCE].to_numpy())
        self.assertTrue(np.isnan(y[0]) and np.isnan(y[-1]))
        zero = next(item for item in axes.lines if item.get_gid() == plot.GID_ZERO)
        self.assertEqual(list(zero.get_ydata()), [0.0, 0.0])
        intervals = next(item for item in axes.collections if item.get_gid() == plot.GID_INTERVALS)
        self.assertEqual(len(intervals.get_segments()), 2)  # 3.5 and 5 only; 8 has too few valid replicates
        self.assertIn("B (B) − A (A)", [text.get_text() for text in axes.get_legend().get_texts()])

    def test_linked_graph_reads_the_summary_only(self):
        summary = self.result.tables[cmp.SUMMARY]
        with mock.patch.object(troc, "_horizons", side_effect=AssertionError("an estimate")):
            figure = plot.auc_graph(summary, {}).figure
        lines = {item.get_gid(): item for item in figure.axes[0].lines}
        np.testing.assert_array_equal(np.asarray(lines[plot.GID_A].get_ydata(), float), summary["AUC A"].to_numpy())
        np.testing.assert_array_equal(np.asarray(lines[plot.GID_B].get_ydata(), float), summary["AUC B"].to_numpy())
        with self.assertRaises(FieldError):
            plot.auc_graph(summary.drop(columns="AUC B"), {})

    def test_workbench_dispatch(self):
        from analisi.workbench import GROUPS, analyse
        self.assertIn(cmp.METHOD, GROUPS["Survival Analysis"])
        position = GROUPS["Survival Analysis"].index(troc.METHOD)
        self.assertEqual(GROUPS["Survival Analysis"][position + 1], cmp.METHOD)
        result = analyse(cmp.METHOD, packet(), recipe(bootstrap=False))
        self.assertEqual(list(result.tables), list(cmp.SHEETS))
        graph = analyse(plot.METHOD, result.tables[cmp.SUMMARY], {})
        self.assertIsNotNone(graph.figure)


if __name__ == "__main__":
    unittest.main()
