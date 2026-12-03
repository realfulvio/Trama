"""Krippendorff's alpha on the real Qt window:
``python -m trama_qt.krippendorff_alpha_smoke FOLDER [--dark] [--size 1024x768]``, or from the portable
``Trama.exe --smoke FOLDER --only qt-krippendorff-alpha [--theme dark] [--size 1024x768]``.

Conventions of ``python -m trama_qt --smoke``: the real screen, preferences in a temporary folder, synthetic data
only, English then Italian. In each language it writes the delivered project ``esempio-iniziale.alab`` (worksheet
``dati``: four raters, partial subjects, S6 with one rating and S7 with none) into FOLDER, opens it, picks the
analysis in the catalog of Analyze, has one rater column refused in the dialog before any worker starts, chooses the
ordinal metric, reverses the category order, runs the bootstrap, records the dialog and every result page, checks
the sheets against the exact values, runs the nominal and interval metrics, changes the graph title (no new
bootstrap), hides and shows the graph through Graph settings (no new bootstrap), edits a cell, excludes a cell,
undoes and redoes, saves and reopens the project. On the worksheet ``rapporto-circolare`` (the fixture of the ratio
and circular metrics) it runs the Ratio metric (Period hidden and disabled) and the Circular metric (Period shown;
U = 0 refused in the dialog, then 360 with the bootstrap) and checks both against the expected values.

Writes into FOLDER: ``<lang>-*.png``; in the first language also ``coincidenze.png/.svg/.pdf``,
``coincidenze.csv``, ``candidato.json``, ``candidato-rapporto-circolare.json`` and ``alfa-krippendorff.alab``; ``report.txt`` and ``status.txt``. Exit
code 0 on PASS, 1 on FAIL.
"""
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import traceback
from unittest import mock

os.environ.setdefault("MPLBACKEND", "QtAgg")  # before pyplot can be imported anywhere

import pandas as pd  # noqa: E402
from PySide6 import __version__ as PYSIDE_VERSION  # noqa: E402
from PySide6.QtCore import QRect, Qt  # noqa: E402
from PySide6.QtWidgets import QCheckBox, QDialog, QFileDialog, QLineEdit  # noqa: E402

from analisi import krippendorff_alpha as ka  # noqa: E402

from .smoke import LANGUAGES, Smoke  # noqa: E402

PROJECT = {"version": 2, "tables": [
    {"title": "dati", "columns": ["id", "V1", "V2", "V3", "V4"],
     "kinds": ["text", "numeric", "numeric", "numeric", "numeric"],
     "rows": [["S1", 1.0, 1.0, 1.0, 2.0], ["S2", 1.0, None, 2.0, None], ["S3", 4.0, 4.0, None, 2.0],
              ["S4", 2.0, 4.0, 2.0, 2.0], ["S5", None, 2.0, None, 2.0], ["S6", 4.0, None, None, None],
              ["S7", None, None, None, None], ["S8", 1.0, 4.0, 4.0, 4.0]],
     "formulas": [], "analyses": [], "excluded": [], "table_format": "multivariable", "graph_styles": {}},
    {"title": "rapporto-circolare", "columns": ["id", "R1", "R2", "R3", "C1", "C2", "C3"],
     "kinds": ["text"] + ["numeric"] * 6,
     "rows": [["a", 0.0, 0.0, 1.0, 359.0, 1.0, 360.0], ["b", 1.0, 2.0, None, 90.0, 95.0, None],
              ["c", 4.0, 8.0, 4.0, 180.0, -180.0, 175.0], ["d", 9.0, None, None, 13.0, None, None],
              ["e", 2.0, 2.0, 2.0, 270.0, 265.0, 275.0], ["f", None, None, None, None, None, None],
              ["g", 0.0, 3.0, None, 720.0, 90.0, None]],
     "formulas": [], "analyses": [], "excluded": [], "table_format": "multivariable", "graph_styles": {}}],
    "layouts": []}
RC_SHEET, R_COLUMNS, C_COLUMNS = "rapporto-circolare", ["R1", "R2", "R3"], ["C1", "C2", "C3"]
RC_EXPECTED = {  # tests/data/krippendorff_alpha/rapporto_circolare/atteso.json (Do, De, alpha; 5 subjects, 13 ratings)
    ka.RATIO: (0.3418803418803419, 0.4743244158972875, 0.279226768806322),
    ka.CIRCULAR: (0.07842068619636308, 0.5389488398138774, 0.8544932646604357)}
RC_NAMES = {ka.RATIO: "rapporto", ka.CIRCULAR: "circolare"}
RATERS = ["V1", "V2", "V3", "V4"]
EXPECTED = {ka.NOMINAL: (0.5263157894736842, 0.6900584795321637, 0.23728813559322035),
            ka.ORDINAL: (38.39473684210526, 55.611111111111114, 0.30958515169041484),
            ka.INTERVAL_METRIC: (2.0, 2.935672514619883, 0.3187250996015936)}
SEED, RESAMPLES = 2026, 1999
NAMES = {ka.NOMINAL: "nominale", ka.ORDINAL: "ordinale", ka.INTERVAL_METRIC: "intervallo"}


def fill(dialog, values):
    from .cochran_q_dialog import ConditionOrder
    from .krippendorff_alpha_dialog import CategoryOrder
    for name, value in values.items():
        _kind, control = dialog.controls[name]
        if isinstance(control, (ConditionOrder, CategoryOrder)):
            control.set_values(value)
        elif isinstance(control, QCheckBox):
            control.setChecked(bool(value))
        elif isinstance(control, QLineEdit):
            control.setText(str(value))
        else:
            control.setCurrentIndex(control.findData(value if value is not None else ""))


def candidate(runs):
    """The schema of the delivered ``verifica.py``, read from the sheets Trama produced for the three metrics.

    ``runs`` maps each metric to its result tables; the coincidences and the levels come from the nominal run (its
    order is the automatic one).
    """
    nominal = runs[ka.NOMINAL]
    summary = nominal[ka.SUMMARY].iloc[0]
    matrix = nominal[ka.COINCIDENCE_SHEET]
    labels = matrix["Category"].tolist()
    measures = {}
    for metric, tables in runs.items():
        row = tables[ka.SUMMARY].iloc[0]
        measures[NAMES[metric]] = {"Do": float(row["Observed disagreement"]), "De": float(row["Expected disagreement"]),
                                   "alpha": float(row["Alpha"])}
    return {"unita": int(summary["Subjects"]), "giudizi": int(summary["Pairable ratings"]),
            "livelli": [int(label) for label in labels],
            "coincidenze": matrix[[str(label) for label in labels]].astype(float).values.tolist(),
            "misure": {name: measures[name] for name in ("nominale", "ordinale", "intervallo")}}


def candidate_ratio_circular(runs):
    """The schema of ``rapporto_circolare/verifica.py``, read from the summary sheets Trama produced."""
    out = {}
    for metric, tables in runs.items():
        row = tables[ka.SUMMARY].iloc[0]
        out[RC_NAMES[metric]] = {"soggetti": int(row["Subjects"]), "giudizi": int(row["Pairable ratings"]),
                                 "Do": float(row["Observed disagreement"]), "De": float(row["Expected disagreement"]),
                                 "alfa": float(row["Alpha"])}
    return {name: out[name] for name in ("rapporto", "circolare") if name in out}


class KrippendorffSmoke(Smoke):
    def __init__(self, folder, dark=False, size=None):
        super().__init__(folder)
        self.dark = dark
        self.size = size
        self.saved = None
        self.reference = None
        self.project = self.folder / "esempio-iniziale.alab"
        self.project.write_text(json.dumps(PROJECT, ensure_ascii=False), encoding="utf-8")

    def note(self, text):
        self.notes.append(f"[{self.language}] {text}")

    def shot(self, widget, name):
        """Draw the figures first: an idle matplotlib canvas would be grabbed before its first paint."""
        from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
        for canvas in widget.findChildren(FigureCanvasQTAgg):
            if canvas.isVisible():
                canvas.draw()
        end = time.monotonic() + .25
        while time.monotonic() < end:
            self.app.processEvents()
            time.sleep(.01)
        super().shot(widget, name)

    def expect(self, condition, text):
        if not condition:
            self.problem(text)
        return bool(condition)

    def wait(self, window=None, timeout=120):
        window = window or self.window
        end = time.monotonic() + timeout
        while window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(.02)
        self.app.processEvents()
        self.expect(window.job is None, "a calculation is still running")

    def ask(self, command, script):
        from .analysis_dialog import AnalysisDialog
        seen = []

        def exec_(dialog):
            seen.append(dialog)
            dialog.show()
            self.app.processEvents()
            accepted = script(dialog)
            return QDialog.DialogCode.Accepted if accepted and dialog.result else QDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", exec_):
            command()
        self.expect(seen, "the analysis dialog did not open")

    def save_as(self, command, path):
        with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), "")):
            command()
        self.expect(path.exists() and path.stat().st_size > 0, f"{path.name} was not written")

    def pick(self, dialog):
        from .labels import method_label
        dialog.query.setText(method_label(ka.METHOD))
        items = [dialog.methods.topLevelItem(group).child(row)
                 for group in range(dialog.methods.topLevelItemCount())
                 for row in range(dialog.methods.topLevelItem(group).childCount())]
        dialog._picked(next(item for item in items if item.data(0, Qt.ItemDataRole.UserRole) == ka.METHOD))

    def first_dialog(self, dialog):
        from PySide6.QtTest import QTest
        self.pick(dialog)
        proposal = dialog.options()
        self.expect(proposal[ka.SUBJECT] == "id" and proposal[ka.RATERS] == RATERS
                    and proposal[ka.METRIC] == ka.NOMINAL, f"the dialog proposed {proposal}")
        self.shot(dialog, "dialog-ratings")
        fill(dialog, {ka.RATERS: ["V1"]})
        with mock.patch.object(ka, "estimate", side_effect=AssertionError("a calculation in the dialog")):
            dialog.accept()
        self.expect(dialog.result is None and self.window.job is None and dialog.error_field == ka.RATERS,
                    "one rater column reached the worker")
        self.shot(dialog, "dialog-one-rater")
        self.note(f"refused in the dialog: {dialog.banner.text()}")
        fill(dialog, {ka.RATERS: RATERS, ka.METRIC: ka.ORDINAL})
        order = dialog.controls[ka.ORDER][1]
        self.expect(ka.ORDER not in dialog.hidden and order.labels() == ["1", "2", "4"],
                    f"the ordinal order shows {order.labels()}")
        order.list.setFocus()
        order.list.setCurrentRow(0)
        QTest.keyClick(order.list, Qt.Key.Key_Down, Qt.KeyboardModifier.AltModifier)
        self.expect(order.values() == ["2", "1", "4"], f"Alt+Down gave {order.values()}")
        order.automatic()
        order.reverse()
        self.expect(dialog.options()[ka.ORDER] == ["4", "2", "1"], "Reverse did not reverse the order")
        self.shot(dialog, "dialog-ordinal-order")
        focus = dialog.focusWidget()
        QTest.keyClick(dialog, Qt.Key.Key_Tab)
        self.expect(dialog.focusWidget() is not focus, "Tab did not move the focus")
        dialog.tabs.setCurrentIndex(1)
        fill(dialog, {ka.INTERVAL: ka.BOOTSTRAP, ka.SEED: SEED, ka.RESAMPLES: RESAMPLES})
        self.expect(not ({ka.LEVEL, ka.RESAMPLES, ka.SEED} & dialog.hidden), "the bootstrap fields are hidden")
        self.shot(dialog, "dialog-interval")
        dialog.tabs.setCurrentIndex(0)
        dialog.accept()
        self.expect(dialog.result is not None, f"the corrected dialog was refused: {dialog.banner.text()!r}")
        return True

    def check_sheets(self, tables, metric, omitted=2):
        summary = tables[ka.SUMMARY].iloc[0]
        expected = [ka.SUMMARY, ka.COINCIDENCE_SHEET, ka.EXPECTED_SHEET, ka.DISTANCE_SHEET, ka.SUBJECT_SHEET]
        expected += [ka.OMITTED_SHEET] if omitted else []
        self.expect(list(tables) == expected + [ka.SETTINGS_SHEET], f"sheets {list(tables)}")
        do, de, alpha = EXPECTED[metric]
        for name, value in (("Observed disagreement", do), ("Expected disagreement", de), ("Alpha", alpha)):
            self.expect(summary[name] == value, f"{metric} {name} {summary[name]!r} instead of {value!r}")
        self.expect(summary["Metric"] == metric and summary["Subjects"] == 6 and summary["Pairable ratings"] == 19,
                    f"summary {summary.to_dict()}")
        return summary

    def other_metric(self, metric):
        window = self.window
        window.open_sheet(("data", "dati"))

        def script(dialog):
            self.pick(dialog)
            fill(dialog, {ka.RATERS: RATERS, ka.METRIC: metric})
            self.shot(dialog, f"dialog-{NAMES[metric]}")
            dialog.accept()
            return True

        self.ask(window.actions["analyze"].trigger, script)
        self.wait()
        run = window.project.runs[-1]
        self.expect(run.calculation_error is None, f"{metric} not calculated: {run.calculation_error}")
        self.check_sheets(run.result.tables, metric)
        return run

    def check_ratio_circular(self, tables, metric):
        row = tables[ka.SUMMARY].iloc[0]
        for name, value in zip(("Observed disagreement", "Expected disagreement", "Alpha"), RC_EXPECTED[metric]):
            self.expect(abs(row[name] - value) <= 1e-15, f"{metric} {name} {row[name]!r} instead of {value!r}")
        self.expect(row["Subjects"] == 5 and row["Pairable ratings"] == 13, f"{metric} summary {row.to_dict()}")
        self.expect((ka.PERIOD_COLUMN in tables[ka.SUMMARY].columns) == (metric == ka.CIRCULAR),
                    "the Period column does not follow the metric")
        return row

    def ratio_circular(self):
        """Ratio, then Circular with a refused period and the bootstrap, on the fixture worksheet."""
        window = self.window
        runs = {}

        def ratio(dialog):
            self.pick(dialog)
            fill(dialog, {ka.SUBJECT: "id", ka.RATERS: R_COLUMNS, ka.METRIC: ka.RATIO})
            period = dialog.controls[ka.PERIOD][1]
            self.expect(ka.PERIOD in dialog.hidden and not period.isEnabled(), "Period is offered for Ratio")
            self.shot(dialog, "dialog-ratio")
            dialog.accept()
            return True

        def circular(dialog):
            self.pick(dialog)
            fill(dialog, {ka.SUBJECT: "id", ka.RATERS: C_COLUMNS, ka.METRIC: ka.CIRCULAR})
            period = dialog.controls[ka.PERIOD][1]
            self.expect(ka.PERIOD not in dialog.hidden and period.isEnabled() and period.text() == "360",
                        "Period is not offered for Circular")
            fill(dialog, {ka.PERIOD: "0"})
            with mock.patch.object(ka, "estimate", side_effect=AssertionError("a calculation in the dialog")):
                dialog.accept()
            self.expect(dialog.result is None and dialog.error_field == ka.PERIOD, "U = 0 reached the worker")
            self.shot(dialog, "dialog-circular-period-refused")
            self.note(f"refused in the dialog: {dialog.banner.text()}")
            fill(dialog, {ka.PERIOD: "360"})
            self.shot(dialog, "dialog-circular")
            dialog.tabs.setCurrentIndex(1)
            fill(dialog, {ka.INTERVAL: ka.BOOTSTRAP, ka.SEED: SEED, ka.RESAMPLES: RESAMPLES})
            dialog.tabs.setCurrentIndex(0)
            dialog.accept()
            self.expect(dialog.result is not None, f"the circular dialog was refused: {dialog.banner.text()!r}")
            return True

        for metric, script in ((ka.RATIO, ratio), (ka.CIRCULAR, circular)):
            window.open_sheet(("data", RC_SHEET))
            started = time.perf_counter()
            self.ask(window.actions["analyze"].trigger, script)
            self.wait()
            run = window.project.runs[-1]
            index = window.project.runs.index(run)
            self.expect(run.calculation_error is None and run.result is not None,
                        f"{metric} not calculated: {run.calculation_error}")
            row = self.check_ratio_circular(run.result.tables, metric)
            self.note(f"{metric}: alpha {row['Alpha']!r}, Do {row['Observed disagreement']!r}, "
                      f"De {row['Expected disagreement']!r} in {time.perf_counter() - started:.2f} s"
                      + (f", CI [{row['CI lower']!r}, {row['CI upper']!r}], valid {row['Valid resamples']:.0f}"
                         if metric == ka.CIRCULAR else ""))
            window.open_sheet(("result", index))
            names = list(run.result.tables)
            for name in (ka.SUMMARY, ka.DISTANCE_SHEET, ka.SETTINGS_SHEET):
                window.result_tabs.setCurrentIndex(names.index(name))
                self.shot(window, f"{RC_NAMES[metric]}-{names.index(name) + 1}")
            window.open_sheet(("graph", index))
            self.shot(window, f"{RC_NAMES[metric]}-graph")
            runs[metric] = run.result.tables
        return runs

    def graph_only(self, index):
        """A new title and hiding/showing the graph redraw it without drawing the resamples again."""
        window = self.window
        run = window.project.runs[index]
        before = run.result.tables[ka.SUMMARY].copy()
        with mock.patch.object(ka, "_draw", side_effect=AssertionError("a new bootstrap")) as draw:
            window.open_sheet(("graph", index))
            window.project.apply_format(run, {**(run.style or {}), "title": "Coincidenze $x$"})
            window.show_sheet("graph", index)
            self.app.processEvents()
            self.expect(run.result.figure.axes[0].get_title() == "Coincidenze $x$", "title not applied")
            self.shot(window, "graph-title")

            def toggle(show):
                def script(dialog):
                    fill(dialog, {ka.SHOW_GRAPH: show})
                    dialog.accept()
                    return True
                return script

            for show in (False, True):
                window.open_sheet(("result", index))
                self.ask(window.change_parameters, toggle(show))
                self.wait()
            self.expect(not draw.called, "a graph-only change drew the resamples again")
        run = window.project.runs[index]
        pd.testing.assert_frame_equal(run.result.tables[ka.SUMMARY], before, check_exact=True)
        self.note("graph title, Hide graph and Show graph: no new bootstrap, interval unchanged")

    def recalculate(self, index):
        window = self.window
        window.open_sheet(("data", "dati"))
        window.edit_cell("dati", 5, 2, "4")  # S6, V2: now two ratings
        self.wait()
        tables = window.project.runs[index].result.tables
        summary = tables[ka.SUMMARY].iloc[0]
        self.expect(summary["Subjects"] == 7 and summary["Rows with one rating"] == 0,
                    f"completing S6 did not add the subject: {summary.to_dict()}")
        window.open_sheet(("data", "dati"))
        window.sheet.setCurrentIndex(window.sheet.model().index(4, 2))  # S5, V2: S5 keeps one rating
        window.toggle_exclusion()
        self.wait()
        tables = window.project.runs[index].result.tables
        omitted = tables.get(ka.OMITTED_SHEET)
        self.expect(omitted is not None and omitted["Source row"].tolist() == [5, 7]
                    and omitted["Reason"].tolist() == [ka.ONE_RATING, ka.NO_RATINGS],
                    "an excluded rating did not omit S5")
        window.undo()
        self.wait()
        self.expect(window.project.runs[index].result.tables[ka.SUMMARY]["Subjects"].tolist() == [7],
                    "undo did not restore S5")
        window.undo(redo=True)
        self.wait()
        self.expect(window.project.runs[index].result.tables[ka.SUMMARY]["Subjects"].tolist() == [6],
                    "redo did not exclude S5 again")
        window.undo()
        self.wait()
        window.undo()
        self.wait()
        tables = window.project.runs[index].result.tables
        self.check_sheets(tables, window.project.runs[index].options[ka.METRIC])
        self.note("edit, exclusion, undo and redo recalculated the analysis; the project is back as loaded")

    def run_language(self, language):
        from analisi.i18n import set_language
        from . import theme
        from .window import MainWindow
        self.language = language
        set_language(language)
        theme.install_qt_translations(self.app, language)
        first = language == LANGUAGES[0]
        self.window = window = MainWindow()
        window.error = lambda error: self.problem(f"error shown: {error}")
        available = self.screen_rect(window)
        width, height = self.size or (1600, 1000)
        window.resize(min(width, available.width()), min(height, available.height()))
        window.show()
        theme.keep_on_screen(window)
        self.app.processEvents()
        try:
            window.open_path(self.project)
            self.wait()
            window.open_sheet(("data", "dati"))
            started = time.perf_counter()
            self.ask(window.actions["analyze"].trigger, self.first_dialog)
            self.wait()
            run = window.project.runs[-1]
            index = window.project.runs.index(run)
            self.note(f"first calculation with {RESAMPLES} resamples: {time.perf_counter() - started:.2f} s")
            self.expect(run.calculation_error is None and run.result is not None,
                        f"not calculated: {run.calculation_error}")
            tables = run.result.tables
            summary = self.check_sheets(tables, ka.ORDINAL)
            self.expect(tables[ka.COINCIDENCE_SHEET]["Category"].tolist() == ["4", "2", "1"],
                        "the reversed order is not the order of the coincidences")
            self.expect(summary["CI lower"] < summary["Alpha"] < summary["CI upper"]
                        and summary["Valid resamples"] + summary["Non-estimable resamples"] == RESAMPLES,
                        f"bootstrap row {summary.to_dict()}")
            self.note(f"ordinal alpha {summary['Alpha']!r}, CI [{summary['CI lower']!r}, {summary['CI upper']!r}], "
                      f"valid {summary['Valid resamples']:.0f}, non-estimable {summary['Non-estimable resamples']:.0f}")
            window.open_sheet(("result", index))
            for position, name in enumerate(tables):
                window.result_tabs.setCurrentIndex(position)
                self.shot(window, f"page-{position + 1}")
                if first and name == ka.COINCIDENCE_SHEET:
                    self.save_as(window.export, self.folder / "coincidenze.csv")
                    exported = pd.read_csv(self.folder / "coincidenze.csv")
                    self.expect(exported["Total"].tolist() == tables[name]["Total"].tolist(),
                                "the CSV lost digits of the coincidences")
            window.open_sheet(("graph", index))
            self.expect(window.project.runs[index].result.figure is not None, "no graph")
            self.shot(window, "graph")
            if first:
                for suffix in ("png", "svg", "pdf"):
                    self.save_as(window.export, self.folder / f"coincidenze.{suffix}")
                svg = (self.folder / "coincidenze.svg").read_text(encoding="utf-8")
                self.expect("<path" in svg and "<image" not in svg, "the SVG is not fully vector")
            self.graph_only(index)
            runs = {ka.ORDINAL: window.project.runs[index].result.tables}
            for metric in (ka.NOMINAL, ka.INTERVAL_METRIC):
                runs[metric] = self.other_metric(metric).result.tables
            measured = self.ratio_circular()
            if first:
                (self.folder / "candidato.json").write_text(json.dumps(candidate(runs), indent=1), encoding="utf-8")
                (self.folder / "candidato-rapporto-circolare.json").write_text(
                    json.dumps(candidate_ratio_circular(measured), indent=1), encoding="utf-8")
                self.reference = [{name: frame.copy() for name, frame in run_.result.tables.items()}
                                  for run_ in window.project.runs]
            self.recalculate(index)
            if first:
                self.saved = self.folder / "alfa-krippendorff.alab"
                window.project.save(self.saved)
                self.reopen()
        except Exception:  # noqa: BLE001 - the report must say what broke, then the next language runs.
            self.problem("stopped:\n" + traceback.format_exc())
        finally:
            window.project.dirty = False
            window.close()
            window.deleteLater()
            self.app.processEvents()

    def reopen(self):
        from . import theme
        from .window import MainWindow
        other = MainWindow()
        other.error = lambda error: self.problem(f"error shown on reopen: {error}")
        width, height = self.size or (1600, 1000)
        available = self.screen_rect(other)
        other.resize(min(width, available.width()), min(height, available.height()))
        other.show()
        theme.keep_on_screen(other)
        try:
            started = time.perf_counter()
            other.open_path(self.saved)
            self.wait(other)
            other.open_sheet(("graph", 0))
            self.wait(other)
            self.note(f"reopened and recalculated in {time.perf_counter() - started:.2f} s")
            for position, reference in enumerate(self.reference):
                other.open_sheet(("result", position))  # a reopened project calculates each result on first view
                self.wait(other)
                reopened = other.project.runs[position]
                for name, frame in reference.items():
                    try:
                        pd.testing.assert_frame_equal(reopened.result.tables[name], frame, obj=name, check_exact=True)
                    except AssertionError as error:
                        self.problem(f"reopened run {position + 1} {name} differs: {error}")
            self.shot(other, "reopened-graph")
            other.open_sheet(("result", 0))
            other.result_tabs.setCurrentIndex(list(self.reference[0]).index(ka.COINCIDENCE_SHEET))
            self.shot(other, "reopened-coincidences")
            other.result_tabs.setCurrentIndex(list(self.reference[0]).index(ka.OMITTED_SHEET))
            self.shot(other, "reopened-omitted")
            self.note("saved project reopened with identical sheets (five metrics)")
        finally:
            other.project.dirty = False
            other.close()
            other.deleteLater()
            self.app.processEvents()

    def report(self):
        screen = self.app.primaryScreen()
        geometry = screen.availableGeometry() if screen else QRect()
        lines = [f"Trama Qt · Krippendorff's alpha smoke · PySide6 {PYSIDE_VERSION} · platform "
                 f"{self.app.platformName()} · theme {'dark' if self.dark else 'light'} · window "
                 f"{self.size or (1600, 1000)}",
                 f"Screen {screen.name() if screen else '?'}: available {geometry.width()}×{geometry.height()}, "
                 f"device pixel ratio {screen.devicePixelRatio() if screen else '?'}, "
                 f"logical DPI {screen.logicalDotsPerInch() if screen else '?'}",
                 f"Screenshots: {self.shots}", ""]
        lines += self.notes + [""]
        lines += self.problems or ["No problems found."]
        (self.folder / "report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        status = "FAIL" if self.problems else "PASS"
        (self.folder / "status.txt").write_text(status + "\n", encoding="utf-8")
        return status


def _size(text):
    if not text:
        return None
    width, _, height = text.lower().partition("x")
    return int(width), int(height)


def run(folder, languages=LANGUAGES, dark=False, size=None):
    from analisi.i18n import active_language, set_language
    from . import theme
    smoke = KrippendorffSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
    previous = active_language()
    try:
        for language in languages:
            smoke.run_language(language)
    finally:
        set_language(previous)
        theme.install_qt_translations(smoke.app, previous)
    return smoke.report()


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    size = argv[argv.index("--size") + 1] if "--size" in argv and argv.index("--size") + 1 < len(argv) else None
    folders = [argument for argument in argv if not argument.startswith("--") and argument != size]
    if len(folders) != 1:
        print("Usage: python -m trama_qt.krippendorff_alpha_smoke FOLDER [--dark] [--size 1024x768]")
        return 2
    dark = "--dark" in argv
    with tempfile.TemporaryDirectory() as config, \
            mock.patch.dict(os.environ, {"APPDATA": config, "XDG_CONFIG_HOME": config}):
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtWidgets import QApplication
        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
        app = QApplication.instance() or QApplication([sys.argv[0]])
        app.setApplicationName("Trama")
        import matplotlib
        matplotlib.use("QtAgg")
        from . import theme
        theme.load_fonts()
        theme.apply(app, dark=dark)
        status = run(folders[0], dark=dark, size=size)
    print(f"Krippendorff's alpha smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
