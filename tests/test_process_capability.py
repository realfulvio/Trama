"""Process capability engine: the delivered cases through the verifier, exact sums with a 10¹² offset, subgroups by key
anywhere in the worksheet, every reason a row is left out, the checks of the recipe, one-sided and degenerate indices,
counts on and beyond the limits, the statistics cache, the catalog entry, the Italian view, the linked histogram and an
independent check with R when it is installed.
"""
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd

from analisi import process_capability as pc
from analisi import process_capability_plot as plot
from analisi.field_error import FieldError
from analisi.i18n import set_language
from analisi.workbench import GRAPH_METHODS, GROUPS, METHODS, analyse

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "process_capability"
sys.path.insert(0, str(ROOT))
import process_capability_adapter as adapter  # noqa: E402


def recipe(**changes):
    out = {pc.VALUES: "Misura", pc.SUBGROUP: "Lotto", pc.ID: "ID", pc.LSL: 8.0, pc.USL: 14.0}
    out.update(changes)
    return {key: value for key, value in out.items() if value is not None}


def summary(tables):
    return dict(zip(tables[pc.SUMMARY].index, tables[pc.SUMMARY]["Value"]))


def index(tables, name):
    table = tables[pc.INDICES].set_index("Index")
    value = table.loc[name, "Value"]
    return None if math.isnan(value) else float(value)


class DeliveredCasesTests(unittest.TestCase):
    def setUp(self):
        pc.clear_cache()

    def test_engine_extraction_passes_the_delivered_verifier(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "motore.json"
            found = {name: adapter.case(adapter.engine_tables(name)) for name in adapter.CASES}
            path.write_text(json.dumps(found, allow_nan=False), encoding="utf-8")
            result = subprocess.run([sys.executable, str(DATA / "verifica.py"), str(path)], capture_output=True,
                                    text=True, cwd=DATA)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS 5 casi", result.stdout)
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
        self.assertEqual(list(found), list(expected))
        for name in expected:
            self.assertEqual(list(found[name]), list(expected[name]), name)

    def test_base_case_tables(self):
        tables = analyse(pc.METHOD, adapter.frame("lotti"), recipe()).tables
        self.assertEqual(list(tables), list(pc.SHEETS))
        values = summary(tables)
        self.assertEqual((values["Valid measurements N"], values["Subgroups k"], values["Rows discarded"]), (10, 4, 2))
        self.assertEqual(values["Single-measurement subgroups"], 1)  # L41 alone in its lot
        self.assertEqual(values["Mean"], 11.0)
        self.assertEqual((values["Below LSL (count)"], values["Above USL (count)"]), (1, 1))
        self.assertEqual(values["Outside specification (observed PPM)"], 200000.0)
        self.assertEqual(values["Below LSL (share)"], 0.1)
        subgroups = tables[pc.SUBGROUPS]
        self.assertEqual(subgroups["Subgroup"].tolist(), ["1", "2", "3", "4"])
        self.assertEqual(subgroups["n"].tolist(), [3, 2, 4, 1])
        self.assertEqual(subgroups["df"].tolist(), [2, 1, 3, 0])
        self.assertTrue(math.isnan(subgroups["SD"].iloc[3]))
        self.assertEqual(subgroups["SS within"].tolist(), [8.0, 0.0, 14.75, 0.0])
        discarded = tables[pc.DISCARDED]
        self.assertEqual(discarded["Source row"].tolist(), [11, 12])
        self.assertEqual(discarded["Reason"].tolist(), ["Misura: missing", "Lotto: subgroup missing"])
        outside = tables[pc.OUTSIDE]
        self.assertEqual(outside["Row identifier"].tolist(), ["L34", "L41"])
        self.assertEqual(outside["Side"].tolist(), [pc.ABOVE, pc.BELOW])
        self.assertEqual(outside["Beyond the limit by"].tolist(), [2.0, 1.0])
        self.assertEqual(len(outside.attrs[pc.ROWS_ATTR]), 2)
        histogram = tables[pc.HISTOGRAM_SHEET]
        self.assertEqual(int(histogram["Count"].sum()), 10)
        widths = histogram["Upper edge"] - histogram["Lower edge"]
        self.assertAlmostEqual(float((histogram["Density"] * widths).sum()), 1.0, places=12)

    def test_one_sided_indices_are_named_and_negative_values_kept(self):
        tables = analyse(pc.METHOD, adapter.frame("lotti"), recipe(**{pc.LSL: None, pc.USL: 10.0})).tables
        indices = tables[pc.INDICES].set_index("Index")
        self.assertTrue(math.isnan(indices.loc["Cpl", "Value"]) and math.isnan(indices.loc["Cp", "Value"]))
        self.assertLess(indices.loc["Cpu", "Value"], 0)
        self.assertEqual(indices.loc["Cpk", "Value"], indices.loc["Cpu", "Value"])
        self.assertEqual(indices.loc["Cpk", "Note"], "One-sided: only USL is set (Cpk = Cpu)")
        self.assertEqual(indices.loc["Ppk", "Note"], "One-sided: only USL is set (Ppk = Ppu)")
        self.assertEqual(indices.loc["Cpu", "Note"], pc.NEGATIVE)
        self.assertEqual(indices.loc["Cp", "Note"], pc.NO_BOTH)
        values = summary(tables)
        self.assertIsNone(values["Below LSL (count)"])
        self.assertEqual(values["Lower specification limit (LSL)"], pc.NOT_SET)

    def test_degenerate_dispersions(self):
        zero = analyse(pc.METHOD, adapter.frame("ripetuti"), recipe())
        self.assertEqual(summary(zero.tables)["Within-subgroup SD"], 0.0)
        self.assertIsNone(index(zero.tables, "Cpk"))
        self.assertEqual(zero.tables[pc.INDICES].set_index("Index").loc["Cp", "Note"], pc.ZERO_SD[pc.WITHIN])
        self.assertIn(pc.NOTICE_ZERO_WITHIN, zero.notices)
        single = analyse(pc.METHOD, adapter.frame("singoli"), recipe())
        self.assertIsNone(summary(single.tables)["Within-subgroup SD"])
        self.assertEqual(summary(single.tables)["Within-subgroup degrees of freedom (N − k)"], 0)
        self.assertIn(pc.NOTICE_NO_WITHIN, single.notices)
        self.assertEqual(single.tables[pc.INDICES].set_index("Index").loc["Cp", "Note"], pc.NO_DF)
        constant = pd.DataFrame({"Lotto": [1, 1, 2, 2], "Misura": [5.0] * 4})
        same = analyse(pc.METHOD, constant, recipe(**{pc.ID: None}))
        self.assertEqual(summary(same.tables)["Overall SD"], 0.0)
        self.assertIn(pc.NOTICE_ZERO_OVERALL, same.notices)
        self.assertTrue(np.isnan(same.tables[pc.INDICES]["Value"]).all())
        self.assertEqual(same.tables[pc.HISTOGRAM_SHEET][["Lower edge", "Upper edge"]].values.tolist(), [[4.5, 5.5]])
        self.assertIn(pc.NOTICE_READING, same.notices)


class ReadingTests(unittest.TestCase):
    def setUp(self):
        pc.clear_cache()

    def test_offset_of_ten_to_the_twelve_keeps_every_digit(self):
        base = adapter.frame("lotti")
        shifted = base.assign(Misura=base["Misura"] + 1e12)
        plain = analyse(pc.METHOD, base, recipe()).tables
        moved = analyse(pc.METHOD, shifted, recipe(**{pc.LSL: 1e12 + 8, pc.USL: 1e12 + 14})).tables
        for name in ("Within-subgroup SD", "Overall SD"):
            self.assertEqual(summary(moved)[name], summary(plain)[name], name)
        self.assertEqual(summary(moved)["Mean"], 1e12 + 11)
        for name in ("Cp", "Cpk", "Pp", "Ppk", "Cpl", "Cpu"):
            self.assertEqual(index(moved, name), index(plain, name), name)
        pd.testing.assert_frame_equal(moved[pc.SUBGROUPS].drop(columns="Mean"),
                                      plain[pc.SUBGROUPS].drop(columns="Mean"), check_exact=True)

    def test_subgroups_by_key_anywhere_in_order_of_first_appearance(self):
        frame = pd.DataFrame({"Lotto": ["B", "A", "B", "C", "A", "B", " A "],
                              "Misura": [1.0, 2.0, 3.0, 10.0, 4.0, 5.0, 6.0]})
        tables = analyse(pc.METHOD, frame, recipe(**{pc.ID: None, pc.LSL: 0.0, pc.USL: 20.0})).tables
        groups = tables[pc.SUBGROUPS]
        self.assertEqual(groups["Subgroup"].tolist(), ["B", "A", "C"])  # " A " trimmed is A
        self.assertEqual(groups["n"].tolist(), [3, 3, 1])
        self.assertEqual(groups["Mean"].tolist(), [3.0, 4.0, 10.0])
        ss = (1 - 3) ** 2 + 0 + (5 - 3) ** 2 + (2 - 4) ** 2 + 0 + (6 - 4) ** 2
        self.assertEqual(summary(tables)["Within-subgroup SD"], math.sqrt(ss / (7 - 3)))
        self.assertEqual(summary(tables)["Mean"], 31.0 / 7)

    def test_every_reason_a_row_is_left_out(self):
        frame = pd.DataFrame({"ID": [f"R{i}" for i in range(1, 9)],
                              "Lotto": ["a", "a", "b", None, "b", "c", "c", "a"],
                              "Misura": [1.0, "x", 2.0, 3.0, np.inf, 4.0, None, 5.0]}).astype({"Misura": object})
        frame.attrs["excluded_cells"] = [(5, "Misura"), (7, "Lotto")]
        tables = analyse(pc.METHOD, frame, recipe(**{pc.LSL: 0.0, pc.USL: 10.0})).tables
        discarded = tables[pc.DISCARDED]
        self.assertEqual(discarded["Row identifier"].tolist(), ["R2", "R4", "R5", "R6", "R7", "R8"])
        self.assertEqual(discarded["Reason"].tolist(), ["Misura: not a number", "Lotto: subgroup missing",
                                                        "Misura: not finite", "Misura: excluded", "Misura: missing",
                                                        "Lotto: excluded"])
        self.assertEqual(summary(tables)["Valid measurements N"], 2)
        self.assertEqual(tables[pc.SUBGROUPS]["Subgroup"].tolist(), ["a", "b"])  # c has no valid row

    def test_a_value_on_a_limit_is_within_specification(self):
        frame = pd.DataFrame({"Lotto": [1, 1, 2, 2], "Misura": [8.0, 9.0, 13.0, 14.0]})
        tables = analyse(pc.METHOD, frame, recipe(**{pc.ID: None})).tables
        self.assertEqual((summary(tables)["Below LSL (count)"], summary(tables)["Above USL (count)"]), (0, 0))
        self.assertEqual(len(tables[pc.OUTSIDE]), 0)
        self.assertEqual(tables[pc.OUTSIDE]["Source row"].dtype, np.int64)

    def test_recipe_checks_name_their_field(self):
        data = adapter.frame("lotti")
        cases = [({pc.LSL: None, pc.USL: None}, pc.LSL, "at least one"),
                 ({pc.LSL: 14.0, pc.USL: 14.0}, pc.USL, "below the upper"),
                 ({pc.LSL: "otto"}, pc.LSL, "finite number"),
                 ({pc.USL: float("inf")}, pc.USL, "finite number"),
                 ({pc.VALUES: "Lotto"}, pc.SUBGROUP, "already used"),
                 ({pc.SUBGROUP: None}, pc.SUBGROUP, "Choose the column"),
                 ({pc.ID: "gone"}, pc.ID, "not in the worksheet"),
                 ({pc.UNIT: "x" * 41}, pc.UNIT, "40 characters"),
                 ({pc.HISTOGRAM: "yes"}, pc.HISTOGRAM, "on or off")]
        for change, field, text in cases:
            with self.subTest(change=change):
                with self.assertRaises(FieldError) as raised:
                    pc.check(data, recipe(**change))
                self.assertEqual(raised.exception.field, field)
                self.assertIn(text, str(raised.exception))
        with self.assertRaises(FieldError) as raised:
            pc.check(pd.DataFrame({"Lotto": [1, 2], "Misura": [1.0, None]}), recipe(**{pc.ID: None}))
        self.assertEqual(raised.exception.field, pc.VALUES)
        self.assertIn("at least two", str(raised.exception))
        settings = pc.read_settings(data, recipe(**{pc.LSL: "8,5", pc.USL: " 1 000,25 ", pc.UNIT: " mm "}))
        self.assertEqual((settings.lsl, settings.usl, settings.unit), (8.5, 1000.25, "mm"))

    def test_cache_reuses_statistics_when_only_limits_change(self):
        data = adapter.frame("lotti")
        before = dict(pc.STATS)
        analyse(pc.METHOD, data, recipe())
        analyse(pc.METHOD, data, recipe(**{pc.LSL: 9.0, pc.UNIT: "mm", pc.HISTOGRAM: False}))
        self.assertEqual(pc.STATS["statistics"] - before["statistics"], 1)
        self.assertEqual(pc.STATS["reused"] - before["reused"], 1)
        changed = data.copy()
        changed.loc[8, "Misura"] = 13.0
        analyse(pc.METHOD, changed, recipe())
        self.assertEqual(pc.STATS["statistics"] - before["statistics"], 2)
        excluded = data.copy()
        excluded.attrs["excluded_cells"] = [(0, "Misura")]
        analyse(pc.METHOD, excluded, recipe())
        self.assertEqual(pc.STATS["statistics"] - before["statistics"], 3)
        regrouped = data.copy()
        regrouped.loc[0, "Lotto"] = 2.0
        analyse(pc.METHOD, regrouped, recipe())
        self.assertEqual(pc.STATS["statistics"] - before["statistics"], 4)

    def test_cancel_before_a_result(self):
        import threading
        flag = threading.Event()
        flag.set()
        with self.assertRaises(pc.ProcessCapabilityCancelled):
            pc.process_capability(adapter.frame("lotti"), recipe(), cancel=flag)


class CatalogAndViewTests(unittest.TestCase):
    def tearDown(self):
        set_language("en")

    def test_catalog_entry_next_to_the_control_charts(self):
        group = GROUPS["Data Exploration and Summary"]  # control charts, Gage R&R, process capability
        self.assertEqual(group.index(pc.METHOD), group.index("Shewhart control charts") + 2)
        self.assertIn(pc.METHOD, METHODS)
        self.assertIn(plot.METHOD, GRAPH_METHODS)

    def test_italian_view_translates_words_and_keeps_numbers(self):
        from analisi import process_capability_labels as labels
        set_language("it")
        tables = analyse(pc.METHOD, adapter.frame("lotti"), recipe(**{pc.LSL: None, pc.USL: 10.0})).tables
        caption, names = labels.labels(pc.INDICES, tables[pc.INDICES])
        self.assertEqual(caption, "Indici")
        self.assertEqual(names["Side"], "Lato")
        shown = labels.cells(pc.INDICES, tables[pc.INDICES])
        self.assertEqual(shown["Dispersion"].iloc[0], "Entro i sottogruppi")
        self.assertEqual(shown["Note"].iloc[3], "Unilaterale: solo USL impostato (Cpk = Cpu)")
        pd.testing.assert_series_equal(shown["Value"], tables[pc.INDICES]["Value"])
        values = labels.cells(pc.SUMMARY, tables[pc.SUMMARY])
        self.assertEqual(values.loc["Media", "Value"], 11.0)
        self.assertEqual(values.loc["Limite di specifica inferiore (LSL)", "Value"], "Non impostato")
        reasons = labels.cells(pc.DISCARDED, tables[pc.DISCARDED])["Reason"].tolist()
        self.assertEqual(reasons, ["Misura: vuota", "Lotto: sottogruppo vuoto"])
        self.assertEqual(labels.labels(pc.OUTSIDE)[0], "Fuori specifica")


class HistogramTests(unittest.TestCase):
    def draw(self, data, **changes):
        tables = analyse(pc.METHOD, data, recipe(**changes)).tables
        result = analyse(plot.METHOD, tables[pc.HISTOGRAM_SHEET], {})
        return result.figure

    def gids(self, figure):
        axes = figure.axes[0]
        return {artist.get_gid() for artist in [*axes.lines, *axes.patches, *axes.texts] if artist.get_gid()}

    def test_limits_curves_and_legend_with_every_digit(self):
        figure = self.draw(adapter.frame("lotti"), **{pc.LSL: 8.125})
        gids = self.gids(figure)
        for gid in (plot.GID_WITHIN, plot.GID_OVERALL, plot.GID_LSL, plot.GID_USL, plot.GID_MEAN, "pcap-bars-1"):
            self.assertIn(gid, gids)
        axes = figure.axes[0]
        lines = {line.get_gid(): line for line in axes.lines}
        self.assertEqual(lines[plot.GID_LSL].get_xdata()[0], 8.125)
        self.assertEqual(lines[plot.GID_WITHIN].get_linestyle(), "-")
        self.assertEqual(lines[plot.GID_OVERALL].get_linestyle(), "--")
        labels = [text.get_text() for text in figure.legends[0].get_texts()]
        self.assertIn("LSL = 8.125", labels)
        self.assertIn("Normal, overall SD = 2.6666666666666665", labels)
        self.assertEqual(len(gids), len([*axes.lines, *axes.patches, *axes.texts]) - sum(
            1 for artist in [*axes.lines, *axes.patches, *axes.texts] if not artist.get_gid()))

    def test_far_limit_is_off_scale_and_curves_not_estimable_are_left_out(self):
        figure = self.draw(adapter.frame("singoli"), **{pc.USL: 1000.0})
        meta = getattr(figure, plot.ATTR_DATA)
        self.assertFalse(meta["shown"]["usl"])
        self.assertLess(meta["xlim"][1], 100)
        gids = self.gids(figure)
        self.assertNotIn(plot.GID_WITHIN, gids)  # no within SD with single measurements
        self.assertIn(plot.GID_OVERALL, gids)
        labels = [text.get_text() for text in figure.legends[0].get_texts()]
        self.assertIn("USL = 1000 (off scale)", labels)
        constant = pd.DataFrame({"Lotto": [1, 1, 2, 2], "Misura": [5.0] * 4})
        figure = self.draw(constant, **{pc.ID: None})
        gids = self.gids(figure)
        self.assertFalse({plot.GID_WITHIN, plot.GID_OVERALL} & gids)

    def test_svg_has_unique_ids(self):
        import io
        figure = self.draw(adapter.frame("lotti"))
        buffer = io.StringIO()
        figure.savefig(buffer, format="svg")
        import re
        ids = re.findall(r'id="(pcap-[^"]+)"', buffer.getvalue())
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(ids)


@unittest.skipIf(shutil.which("Rscript") is None, "R is not installed")
class IndependentRCheck(unittest.TestCase):
    def test_lm_residual_sd_and_deviance_match(self):
        script = DATA / "controllo.R"
        for name in ("lotti", "aggiornato", "ripetuti"):
            with self.subTest(name=name):
                result = subprocess.run(["Rscript", "--vanilla", str(script), str(DATA / "dati" / f"{name}.csv")],
                                        capture_output=True, text=True, timeout=120)
                self.assertEqual(result.returncode, 0, result.stderr)
                found = json.loads(result.stdout.strip().splitlines()[-1])
                tables = analyse(pc.METHOD, adapter.frame(name), recipe()).tables
                values = summary(tables)
                self.assertEqual(found["n"], values["Valid measurements N"])
                self.assertEqual(found["df"], values["Within-subgroup degrees of freedom (N − k)"])
                self.assertTrue(math.isclose(found["sigma"], values["Within-subgroup SD"], rel_tol=1e-12,
                                             abs_tol=1e-12))
                self.assertTrue(math.isclose(found["deviance"], float(tables[pc.SUBGROUPS]["SS within"].sum()),
                                             rel_tol=1e-12, abs_tol=1e-12))
                self.assertTrue(math.isclose(found["sd"], values["Overall SD"], rel_tol=1e-12))


if __name__ == "__main__":
    unittest.main()
