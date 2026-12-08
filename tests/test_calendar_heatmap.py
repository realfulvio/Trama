"""Calendar heat map engine: dates, daily summaries, skipped rows, range limits and the vector figure."""
from __future__ import annotations

import datetime as dt
import io
import json
from pathlib import Path
import sys
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analisi import calendar_heatmap as engine  # noqa: E402
from analisi.data import load_tables  # noqa: E402
from analisi.i18n import set_language, tr  # noqa: E402
from analisi.processing import FieldError  # noqa: E402
from analisi.workbench import GRAPH_METHODS, GROUPS, analyse  # noqa: E402

DATA = Path(__file__).resolve().parent / "data" / "calendar_heatmap"
RECIPE = {engine.DATES: "Data", engine.VALUES: "Valore", engine.ROW_ID: "ID",
          engine.FIRST_DAY: "2023-12-31", engine.LAST_DAY: "2024-03-05"}


def _sheet():
    return load_tables(DATA / "giorni.csv")["giorni"]


class CalendarHeatmapEngineTests(unittest.TestCase):
    def setUp(self):
        engine.clear_cache()
        set_language("en")

    def test_package_data_matches_expected_days_and_skipped_rows(self):
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
        frame = _sheet()
        for summary in engine.SUMMARIES:
            result = analyse(engine.METHOD, frame, {**RECIPE, engine.SUMMARY: summary})
            days = result.tables[engine.DAYS_SHEET].set_index("Date")
            self.assertEqual(len(days), 66)
            for day, (total, mean, count) in expected["giorni"].items():
                self.assertEqual(days.loc[day, "Sum"], total)
                self.assertEqual(days.loc[day, "Mean"], mean)
                self.assertEqual(days.loc[day, "N"], count)
                shown = {"Sum": total, "Mean": mean, "Count": count}[summary]
                self.assertEqual(days.loc[day, "Value"], shown)
            for day in expected["nessun_dato"]:
                self.assertEqual(days.loc[day, "N"], 0)
                self.assertTrue(np.isnan(days.loc[day, "Value"]))
            if summary != "Count":
                self.assertEqual(days.loc["2024-03-01", "Value"], 0)  # zero stays a value, not "no data"
            skipped = result.tables[engine.SKIPPED_SHEET]
            reasons = dict(zip(skipped["Row label"], skipped["Reason"]))
            self.assertEqual(reasons, {"r5": engine.MISSING_VALUE, "r8": engine.INVALID_DATE,
                                       "r9": engine.NON_FINITE})
            self.assertEqual(skipped["Source row"].tolist(), [5, 8, 9])
        # Same data and range: only one aggregation for the three summaries.
        self.assertEqual(engine.STATS["aggregations"], 1)

    def test_leap_day_once_with_both_rows_and_year_panels_split(self):
        result = analyse(engine.METHOD, _sheet(), RECIPE)
        days = result.tables[engine.DAYS_SHEET]
        self.assertEqual(int((days["Date"] == "2024-02-29").sum()), 1)
        meta = getattr(result.figure, engine.ATTR_DATA)
        record = engine.day_record(meta, dt.date(2024, 2, 29).toordinal())
        self.assertEqual(record["count"], 2)
        self.assertEqual(engine.preview_rows(meta, record), ["r1 (#1)", "r2 (#2)"])
        panels = [a for a in result.figure.axes if getattr(a, "_tramastat_calendar_year", None)]
        self.assertEqual([a._tramastat_calendar_year for a in panels], [2023, 2024])
        # 31 Dec 2023 and 1 Jan 2024 share a week but sit in different panels.
        self.assertEqual(engine.cell_of(2023, dt.date(2023, 12, 31).toordinal()), (52, 6))
        self.assertEqual(engine.cell_of(2024, dt.date(2024, 1, 1).toordinal()), (0, 0))
        self.assertIsNone(engine.ordinal_at(2023, 53, 0))  # 1 Jan 2024 is padding in the 2023 panel
        self.assertEqual(engine.ordinal_at(2024, 0, 6), dt.date(2024, 1, 7).toordinal())
        self.assertEqual(engine.ordinal_at(2024, 52, 1), dt.date(2024, 12, 31).toordinal())
        self.assertIsNone(engine.ordinal_at(2024, 52, 2))  # 1 Jan 2025 is padding in the 2024 panel
        self.assertIsNone(engine.ordinal_at(2023, 0, 0))  # 26 Dec 2022 is padding in the 2023 panel

    def test_excluded_cell_changes_the_day_and_is_listed(self):
        frame = _sheet()
        frame.attrs["excluded_cells"] = {(1, "Valore")}
        frame.iat[1, 2] = pd.NA  # the masked worksheet frame of the application
        result = analyse(engine.METHOD, frame, RECIPE)
        days = result.tables[engine.DAYS_SHEET].set_index("Date")
        self.assertEqual(days.loc["2024-02-29", "Sum"], 4)
        self.assertEqual(days.loc["2024-02-29", "N"], 1)
        skipped = result.tables[engine.SKIPPED_SHEET]
        self.assertEqual(skipped.iloc[0]["Reason"], engine.EXCLUDED)
        self.assertEqual(skipped.iloc[0]["Column"], "Valore")

    def test_range_errors_are_reported_before_drawing(self):
        frame = _sheet()
        cases = [
            ({engine.FIRST_DAY: "2024-03-05", engine.LAST_DAY: "2024-03-01"}, engine.LAST_DAY, "empty"),
            ({engine.FIRST_DAY: "2019-01-01", engine.LAST_DAY: "2024-03-05"}, engine.LAST_DAY, "6 calendar years"),
            ({engine.FIRST_DAY: "2024-02-30"}, engine.FIRST_DAY, "YYYY-MM-DD"),
            ({engine.FIRST_DAY: "05/03/2024"}, engine.FIRST_DAY, "YYYY-MM-DD"),
            ({engine.VALUES: "Data"}, engine.VALUES, "different"),
        ]
        for change, field, text in cases:
            with self.subTest(change=change), self.assertRaises(FieldError) as caught:
                engine.check_options(frame, {**RECIPE, **change})
            self.assertEqual(caught.exception.field, field)
            self.assertIn(text, str(caught.exception))
        # Five calendar years are allowed.
        engine.check_options(frame, {**RECIPE, engine.FIRST_DAY: "2020-01-01", engine.LAST_DAY: "2024-12-31"})

    def test_sheet_without_valid_rows(self):
        frame = pd.DataFrame({"D": ["x", "2024-13-01", None], "V": ["1", "2", "3"]})
        with self.assertRaises(FieldError) as caught:
            engine.check_options(frame, {engine.DATES: "D", engine.VALUES: "V"})
        self.assertEqual(caught.exception.field, engine.FIRST_DAY)
        result = analyse(engine.METHOD, frame, {engine.DATES: "D", engine.VALUES: "V",
                                                engine.FIRST_DAY: "2024-01-01", engine.LAST_DAY: "2024-01-31"})
        self.assertEqual(int(result.tables[engine.DAYS_SHEET]["N"].sum()), 0)
        self.assertEqual(result.tables[engine.SKIPPED_SHEET]["Reason"].tolist(),
                         [engine.INVALID_DATE, engine.INVALID_DATE, engine.MISSING_DATE])
        self.assertFalse(any(getattr(a, "_tramastat_calendar_colorbar", False) for a in result.figure.axes))

    def test_native_dates_keep_their_calendar_day_without_time_zone_shift(self):
        stamps = pd.to_datetime(["2024-01-01 23:30", "2024-01-02 00:10", "2024-01-02 00:20"]).tz_localize(
            "Europe/Rome")
        frame = pd.DataFrame({"D": stamps, "V": [-2.0, 1.0, np.inf]})
        result = analyse(engine.METHOD, frame, {engine.DATES: "D", engine.VALUES: "V"})
        days = result.tables[engine.DAYS_SHEET]
        self.assertEqual(days["Date"].tolist(), ["2024-01-01", "2024-01-02"])
        self.assertEqual(days["Value"].tolist(), [-2.0, 1.0])
        settings = result.tables[engine.SETTINGS_SHEET]["Value"]
        self.assertEqual(settings["Color scale"], "Diverging (centred on zero)")
        self.assertEqual((settings["Color minimum"], settings["Color maximum"]), (-2.0, 2.0))
        mixed = pd.DataFrame({"D": pd.Series([dt.date(2024, 5, 1), dt.datetime(2024, 5, 1, 7),
                                              pd.Timestamp("2024-05-02"), "01/05/2024", 20240501], dtype=object),
                              "V": pd.array([1, 2, 3, 4, 5], dtype="Int64")})
        result = analyse(engine.METHOD, mixed, {engine.DATES: "D", engine.VALUES: "V"})
        self.assertEqual(result.tables[engine.DAYS_SHEET]["Sum"].tolist(), [3.0, 3.0])
        self.assertEqual(result.tables[engine.SKIPPED_SHEET]["Reason"].tolist(),
                         [engine.INVALID_DATE, engine.INVALID_DATE])

    def test_exact_sums_and_all_digits(self):
        frame = pd.DataFrame({"D": ["2024-06-01"] * 3 + ["2024-06-02"], "V": [0.1, 0.2, 0.3, 1e16]})
        result = analyse(engine.METHOD, frame, {engine.DATES: "D", engine.VALUES: "V", engine.SUMMARY: "Mean"})
        days = result.tables[engine.DAYS_SHEET]
        self.assertEqual(days["Sum"].iloc[0], 0.6)  # math.fsum: 0.1 + 0.2 + 0.3 is not 0.6000000000000001
        self.assertEqual(days["Mean"].iloc[0], 0.19999999999999998)
        self.assertEqual(engine.number_text(days["Mean"].iloc[0]), "0.19999999999999998")
        self.assertEqual(engine.number_text(1e16), "10000000000000000")

    def test_figure_is_vector_with_text_and_style_changes_reuse_counts(self):
        from analisi.figure_export import export_figure

        result = analyse(engine.METHOD, _sheet(), RECIPE)
        buffer = io.BytesIO()
        import matplotlib
        with matplotlib.rc_context({"svg.fonttype": "none"}):
            result.figure.savefig(buffer, format="svg")
        svg = buffer.getvalue().decode("utf-8")
        self.assertNotIn("<image", svg)
        self.assertIn("Feb", svg)
        self.assertIn("2024", svg)
        self.assertTrue(callable(export_figure))
        before = engine.STATS["aggregations"]
        analyse(engine.METHOD, _sheet(), {**RECIPE, engine.PALETTE: "Magma", engine.UNITS: "mm"})
        self.assertEqual(engine.STATS["aggregations"], before)

    def test_italian_texts_and_registration(self):
        self.assertIn(engine.METHOD, GROUPS["Graphing"])
        self.assertIn(engine.METHOD, GRAPH_METHODS)
        set_language("it")
        try:
            self.assertEqual(tr("calendar_heatmap.menu"), "Mappa di calore a calendario…")
            result = analyse(engine.METHOD, _sheet(), RECIPE)
            meta = getattr(result.figure, engine.ATTR_DATA)
            text = engine.format_day_text(meta, engine.day_record(meta, dt.date(2024, 2, 29).toordinal()))
            self.assertEqual(text, "2024-02-29 (giovedì) · Somma = 3 · N = 2 · righe: r1 (#1), r2 (#2)")
            empty = engine.format_day_text(meta, engine.day_record(meta, dt.date(2024, 3, 2).toordinal()))
            self.assertIn("nessun dato", empty)
        finally:
            set_language("en")

    def test_defaults_pick_dates_values_and_labels(self):
        proposal = engine.defaults(_sheet())
        self.assertEqual((proposal[engine.DATES], proposal[engine.VALUES], proposal[engine.ROW_ID]),
                         ("Data", "Valore", "ID"))
        self.assertEqual((proposal[engine.FIRST_DAY], proposal[engine.LAST_DAY]), ("2023-12-31", "2024-03-05"))


if __name__ == "__main__":
    unittest.main()
