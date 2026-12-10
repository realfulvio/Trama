"""Engine tests for XY traces per replicate: the package case, an R reference, identities, axes and options."""
from __future__ import annotations

import csv
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from analisi import replicate_traces as rt  # noqa: E402
from analisi.field_error import FieldError  # noqa: E402
from analisi.worksheet_column_identity import COLUMN_IDS  # noqa: E402

DATA = Path(__file__).resolve().parent / "data" / "replicate_traces"


def worksheet(path, exclusions=None, *, ids=None):
    """A native XY replicates frame read from ``path`` the way Dataset.frame(mask_excluded=True) gives it:
    excluded cells are missing. Columns "<series> <n>" become "<series> [n]"."""
    with open(path, encoding="utf-8") as handle:
        rows = list(csv.reader(handle))
    header, body = rows[0], rows[1:]
    data = {"Row title": pd.Series([row[0] for row in body], dtype="string")}
    names = {}
    for index, column in enumerate(header[1:], 1):
        name = "X" if column == "X" else "{} [{}]".format(*column.rsplit(" ", 1))
        names[column] = name
        data[name] = pd.Series([float(row[index]) if row[index] else None for row in body], dtype="Float64")
    frame = pd.DataFrame(data)
    for row, column in exclusions or ():
        frame.loc[row, names[column]] = pd.NA
    frame.attrs["table_format"] = "XY with replicates"
    if ids is not None:
        frame.attrs[COLUMN_IDS] = ids
    return frame


def read_exclusions(path):
    with open(path, encoding="utf-8") as handle:
        return [(int(record["riga"]) - 1, record["colonna"]) for record in csv.DictReader(handle)]


def package_frame():
    exclusions = json.loads((DATA / "esclusioni.json").read_text(encoding="utf-8"))
    with open(DATA / "serie.csv", encoding="utf-8") as handle:
        titles = [row[0] for row in list(csv.reader(handle))[1:]]
    return worksheet(DATA / "serie.csv", [(titles.index(row), column) for row, columns in exclusions.items()
                                          for column in columns])


def trajectories(table):
    out, order = [], []
    for record in table.to_dict("records"):
        key = (record[rt.SERIES], int(record[rt.REPLICATE]))
        if key not in order:
            order.append(key)
            out.append({"series": key[0], "replicate": key[1], "runs": []})
        runs = out[order.index(key)]["runs"]
        while len(runs) < int(record[rt.SEGMENT]):
            runs.append([])
        x, y = float(record[rt.X]), float(record["Y"])
        runs[-1].append([record[rt.ROW_TITLE], int(x) if x.is_integer() else x, int(y) if y.is_integer() else y])
    return {"trajectories": out}


def oracle(path):
    table = pd.read_csv(path, dtype={"Series": str, "RowTitle": str, "X": str, "Y": str})
    return [(row.Series, int(row.Replicate), int(row.Row), row.RowTitle, float(row.X), float(row.Y), int(row.Segment))
            for row in table.itertuples()]


def engine_rows(result):
    table = result.tables[rt.SHEET]
    return [(row[rt.SERIES], int(row[rt.REPLICATE]), int(row[rt.ROW]), row[rt.ROW_TITLE], float(row[rt.X]),
             float(row["Y"]), int(row[rt.SEGMENT])) for row in table.to_dict("records")]


class ReplicateTracesTest(unittest.TestCase):
    def tearDown(self):
        plt.close("all")

    def test_package_case_matches_expected_trajectories(self):
        frame = package_frame()
        result = rt.replicate_traces(frame, rt.defaults(frame))
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
        self.assertEqual(trajectories(result.tables[rt.SHEET]), expected)
        artists = rt.trace_artists(result.figure)
        self.assertEqual([artist.get_label() for artist in artists],
                         ["Controllo · Y1", "Controllo · Y2", "Trattamento · Y1", "Trattamento · Y2"])
        # One vertex per worksheet row: NaN where the line breaks, so a point maps back to its row.
        self.assertTrue(all(len(artist.get_xdata()) == len(frame) for artist in artists))
        self.assertEqual([rt.drawn_runs(artist) for artist in artists],
                         [[[0, 1], [3], [5]], [[0, 1, 2, 3], [5]], [[0], [2, 3], [5]], [[0, 1], [3], [5]]])
        self.assertEqual(list(result.tables[rt.SHEET].index[:3]), [1, 2, 3])
        self.assertEqual(result.tables[rt.SHEET].index.name, rt.POINT)
        self.assertEqual(result.notices, ())

    def test_matches_r_reference(self):
        cases = (("serie.csv", "serie_esclusioni.csv", "oracolo_serie.csv"),
                 ("casuale.csv", "casuale_esclusioni.csv", "oracolo_casuale.csv"))
        for data, skipped, reference in cases:
            with self.subTest(data=data):
                frame = worksheet(DATA / data, read_exclusions(DATA / skipped))
                result = rt.replicate_traces(frame, rt.defaults(frame))
                ours, theirs = engine_rows(result), oracle(DATA / reference)
                self.assertEqual(len(ours), len(theirs))
                for mine, other in zip(ours, theirs):
                    self.assertEqual(mine[:4] + mine[6:], other[:4] + other[6:])
                    self.assertEqual(mine[4:6], other[4:6])  # same doubles, every digit

    @unittest.skipUnless(shutil.which("Rscript"), "R is not installed")
    def test_r_reference_files_are_current(self):
        with tempfile.TemporaryDirectory() as folder:
            for data, skipped, reference in (("serie.csv", "serie_esclusioni.csv", "oracolo_serie.csv"),
                                             ("casuale.csv", "casuale_esclusioni.csv", "oracolo_casuale.csv")):
                fresh = Path(folder) / reference
                subprocess.run(["Rscript", str(DATA / "oracolo.R"), str(DATA / data), str(DATA / skipped),
                                str(fresh)], check=True, capture_output=True)
                self.assertEqual(oracle(fresh), oracle(DATA / reference))

    def test_sheet_order_duplicate_x_and_negative_values_are_kept(self):
        frame = worksheet(DATA / "serie.csv")
        frame["X"] = pd.array([3, 3, -1, 3, 0.5, -2], dtype="Float64")
        frame["Controllo [1]"] = pd.array([-5, -6, -7, -8, -9, -10], dtype="Float64")
        result = rt.replicate_traces(frame, rt.defaults(frame))
        artist = rt.trace_artists(result.figure)[0]
        self.assertEqual(list(artist.get_xdata()), [3, 3, -1, 3, 0.5, -2])
        self.assertEqual(rt.drawn_runs(artist), [[0, 1, 2, 3, 4, 5]])

    def test_missing_x_breaks_every_trace_and_missing_y_only_its_own(self):
        frame = worksheet(DATA / "serie.csv")
        result = rt.replicate_traces(frame, rt.defaults(frame))
        runs = [rt.drawn_runs(artist) for artist in rt.trace_artists(result.figure)]
        self.assertTrue(all(4 not in row for trace in runs for row in trace))  # R5 has no X
        self.assertEqual(runs[3], [[0, 1, 2, 3], [5]])  # Trattamento 2 is complete apart from R5

    def test_log_axis_breaks_on_values_not_above_zero(self):
        frame = worksheet(DATA / "serie.csv")
        frame.loc[2, "Controllo [2]"] = -1
        result = rt.replicate_traces(frame, rt.defaults(frame), y_scale="log")
        artist = rt.trace_artists(result.figure)[1]
        self.assertEqual(rt.drawn_runs(artist), [[0, 1], [3], [5]])
        self.assertEqual(result.figure.axes[0].get_yscale(), "log")
        self.assertIn(rt.NOTICE_TEXT["log"], result.notices)
        result = rt.replicate_traces(frame, rt.defaults(frame), x_scale="log")
        # X = 0 at R1 cannot be drawn on a log X axis: no trace keeps R1.
        self.assertTrue(all(0 not in trace[0] for trace in
                            (rt.drawn_runs(artist) for artist in rt.trace_artists(result.figure))))
        self.assertIn(rt.NOTICE_TEXT["log"], result.notices)

    def test_lines_mode_marks_only_isolated_points(self):
        frame = package_frame()
        options = rt.defaults(frame) | {rt.DRAW: rt.LINES}
        artists = rt.trace_artists(rt.replicate_traces(frame, options).figure)
        self.assertEqual([artist.get_markevery() for artist in artists], [[3, 5], [5], [0, 5], [3, 5]])
        default = rt.trace_artists(rt.replicate_traces(frame, rt.defaults(frame)).figure)
        self.assertTrue(all(artist.get_markevery() is None for artist in default))
        np.testing.assert_array_equal(rt.isolated([True, False, True, True, False, True]),
                                      [True, False, False, False, False, True])

    def test_hidden_entries_stay_in_the_sheet(self):
        frame = package_frame()
        options = rt.defaults(frame)
        options[rt.HIDDEN] = [options[rt.REPLICATES][3]["id"]]
        result = rt.replicate_traces(frame, options)
        artists = rt.trace_artists(result.figure)
        self.assertEqual([artist.get_visible() for artist in artists], [True, True, True, False])
        self.assertEqual([text.get_text() for text in result.figure.axes[0].get_legend().get_texts()],
                         ["Controllo · Y1", "Controllo · Y2", "Trattamento · Y1"])
        table = result.tables[rt.SHEET]
        self.assertEqual(int((~table[rt.SHOWN]).sum()), 4)

    def test_identity_follows_rename_and_reports_a_removed_subcolumn(self):
        ids = {"Row title": "base:1", "X": "base:2", "Controllo [1]": "base:3", "Controllo [2]": "base:4",
               "Trattamento [1]": "base:5", "Trattamento [2]": "base:6"}
        frame = worksheet(DATA / "serie.csv", ids=ids)
        options = rt.defaults(frame)
        self.assertEqual([entry["id"] for entry in options[rt.REPLICATES]], ["base:3", "base:4", "base:5", "base:6"])
        # Renamed (same identity): still drawn, with its new name.
        renamed = frame.rename(columns={"Trattamento [2]": "Cura [2]", "Trattamento [1]": "Cura [1]"})
        renamed.attrs = dict(frame.attrs, **{COLUMN_IDS: {("Cura" + name[11:] if name.startswith("Trattamento")
                                                           else name): token for name, token in ids.items()}})
        result = rt.replicate_traces(renamed, options)
        self.assertEqual([artist.get_label() for artist in rt.trace_artists(result.figure)][2:],
                         ["Cura · Y1", "Cura · Y2"])
        self.assertEqual(result.notices, ())
        # Removed, then a new column with the same name: it is another column, the old one stays missing.
        removed = frame.drop(columns="Controllo [2]")
        removed.attrs = dict(frame.attrs, **{COLUMN_IDS: {k: v for k, v in ids.items() if k != "Controllo [2]"}})
        result = rt.replicate_traces(removed, options)
        self.assertEqual(len(rt.trace_artists(result.figure)), 3)
        self.assertEqual(result.notices, (rt.NOTICE_TEXT["missing"].format(name="Controllo [2]"),))
        replaced = frame.copy()
        replaced.attrs = dict(frame.attrs, **{COLUMN_IDS: dict(ids, **{"Controllo [2]": "0123456789abcdef0123456789abcdef:1"})})
        result = rt.replicate_traces(replaced, options)
        self.assertEqual(len(rt.trace_artists(result.figure)), 3)
        self.assertIn(rt.NOTICE_TEXT["missing"].format(name="Controllo [2]"), result.notices)

    def test_no_valid_replicate(self):
        frame = worksheet(DATA / "serie.csv")
        for column in ("Controllo [1]", "Controllo [2]"):
            frame[column] = pd.array([None] * len(frame), dtype="Float64")
        options = rt.defaults(frame)
        options[rt.REPLICATES] = options[rt.REPLICATES][:2]
        result = rt.replicate_traces(frame, options)
        self.assertIn(rt.NOTICE_TEXT["empty"], result.notices)
        self.assertEqual(len(result.tables[rt.SHEET]), 0)
        with self.assertRaises(FieldError):
            rt.replicate_traces(frame, options | {rt.REPLICATES: options[rt.REPLICATES][:1]})
        gone = dict(options, **{rt.REPLICATES: [{"id": "base:99", "name": "A"}, {"id": "base:98", "name": "B"}]})
        with self.assertRaises(FieldError):
            rt.replicate_traces(frame, gone)

    def test_availability_summary_single_and_not_xy(self):
        self.assertIsNone(rt.availability(package_frame()))
        summary = pd.DataFrame({"X": [1.0], "A [Mean]": [2.0], "A [SD]": [0.1], "A [N]": [3]})
        summary.attrs["table_format"] = "XY with precomputed error"
        self.assertEqual(rt.availability(summary), "summary")
        single = pd.DataFrame({"X": [1.0], "A [1]": [2.0]})
        single.attrs["table_format"] = "XY with replicates"
        self.assertEqual(rt.availability(single), "single")
        plain = pd.DataFrame({"A": [1.0], "B": [2.0]})
        self.assertEqual(rt.availability(plain), "not_xy")
        with self.assertRaises(FieldError):
            rt.plan(summary, {rt.X: "X", rt.REPLICATES: [{"id": "base:1", "name": "A"},
                                                          {"id": "base:2", "name": "B"}]})

    def test_duplicate_titles_stay_labels(self):
        frame = package_frame()
        frame.attrs[rt.SUBTITLES] = {"shared": True, "common": {"1": "Misura", "2": "Misura"}, "individual": {}}
        result = rt.replicate_traces(frame, rt.defaults(frame))
        self.assertEqual([artist.get_label() for artist in rt.trace_artists(result.figure)],
                         ["Controllo · Misura (Y1)", "Controllo · Misura (Y2)", "Trattamento · Misura (Y1)",
                          "Trattamento · Misura (Y2)"])
        self.assertEqual(trajectories(result.tables[rt.SHEET]),
                         json.loads((DATA / "atteso.json").read_text(encoding="utf-8")))

    def test_plain_float_columns_and_infinite_values(self):
        frame = pd.DataFrame({"X": [0.0, 1.0, 2.0, 3.0], "A [1]": [1.0, np.inf, 3.0, 4.0],
                              "A [2]": [2.0, 4.0, np.nan, 5.0]})
        frame.attrs["table_format"] = "XY with replicates"
        result = rt.replicate_traces(frame, rt.defaults(frame))
        self.assertEqual([rt.drawn_runs(artist) for artist in rt.trace_artists(result.figure)],
                         [[[0], [2, 3]], [[0, 1], [3]]])
        self.assertEqual(frame["A [1]"].tolist()[1], np.inf)  # the worksheet frame is not changed

    def test_sheet_keeps_worksheet_values_exactly(self):
        frame = package_frame()
        frame["Controllo [1]"] = pd.array([0.1 + 0.2, 1 / 3, None, 2e-300, None, 123456789.123456789],
                                          dtype="Float64")
        table = rt.replicate_traces(frame, rt.defaults(frame)).tables[rt.SHEET]
        values = table.loc[(table[rt.SERIES] == "Controllo") & (table[rt.REPLICATE] == 1), "Y"].tolist()
        self.assertEqual(values, [0.1 + 0.2, 1 / 3, 2e-300, 123456789.123456789])
        self.assertEqual(str(table["Y"].dtype), "Float64")


if __name__ == "__main__":
    unittest.main()
