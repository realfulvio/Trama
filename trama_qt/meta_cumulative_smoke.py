"""Cumulative meta-analysis on the real Qt window:
``python -m trama_qt.meta_cumulative_smoke FOLDER [--dark] [--size 1024x768]``, or from the portable
``Trama.exe --smoke FOLDER --only qt-meta-cumulative [--theme dark] [--size 1024x768]``.

Conventions of ``python -m trama_qt --smoke``: the real screen, preferences in a temporary folder, synthetic data only,
English then Italian. In each language the window gets the delivered case (``studi``: physical order different from
the year, two studies called "Studio $", two studies of 2022 and a blank estimate), the unequal-variance sheets of the
metafor check, a sheet with a blank year (``errore``) and 200 synthetic studies (``grande``). It opens Meta-analysis
of effect estimates from the Analyze menu, records every page, checks Tab, F1 and Enter, then:

* runs the delivered case with the cumulative mode and the linked graph; the request is dropped from the recipe once
  the graph exists, the two graphs (forest plot and cumulative) open side by side in the navigator;
* runs the two delivered recipes; in the first language the Cumulative sheet is exported as CSV and read back into
  ``risultato-finestra.json``, which the delivered verifier checks; the last step equals the Pooled sheet;
* refuses a blank year of a study used in the dialog, before any worker starts, with the source row;
* shows the page disabled with its explanation when a subgroup column is chosen;
* gives each graph its own title (no new calculation), edits and undoes a cell (one calculation, both graphs follow);
* exports the cumulative graph as PNG, SVG and PDF, puts both graphs in one layout exported as PDF and SVG, saves and
  reopens the project with identical sheets, both graphs and their titles.

Writes into FOLDER: ``<lang>-*.png``, CSV exports, ``risultato-finestra.json``, ``cumulativa.png/.svg/.pdf``,
``layout.pdf/.svg``, ``meta-cumulativa.alab``, ``report.txt`` and ``status.txt``. Exit code 0 on PASS, 1 on FAIL.
"""
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import traceback
from unittest import mock

os.environ.setdefault("MPLBACKEND", "QtAgg")  # before pyplot can be imported anywhere

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from PySide6 import __version__ as PYSIDE_VERSION  # noqa: E402
from PySide6.QtCore import QRect, Qt, QTimer  # noqa: E402
from PySide6.QtWidgets import QCheckBox, QDialog, QFileDialog, QLineEdit  # noqa: E402

from analisi import meta_analysis as ma  # noqa: E402
from analisi import meta_cumulative as mc  # noqa: E402
from analisi import meta_cumulative_plot as plot  # noqa: E402
from analisi import meta_subgroups as ms  # noqa: E402

from .smoke import LANGUAGES, Smoke  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tests" / "data" / "meta_cumulative"
BIG = 200


def _module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ADAPTER = _module("meta_cumulative_adapter_smoke", ROOT / "tests" / "meta_cumulative_adapter.py")


def unequal(name):
    data = pd.read_csv(DATA / "dati" / "varianze-diverse.csv", dtype={"studio": str})
    return data[data["dataset"] == name].reset_index(drop=True).drop(columns="dataset")


def big_frame():
    rng = np.random.default_rng(20261213)
    se = rng.uniform(.05, .6, BIG)
    return pd.DataFrame({"studio": [f"s{row:03d}" for row in range(1, BIG + 1)],
                         "anno": rng.integers(1990, 2026, BIG),
                         "y": .3 + rng.normal(0, np.sqrt(se ** 2 + .04)), "se": se})


def sheets():
    blank = ADAPTER.frame()
    blank["Anno"] = blank["Anno"].astype(float)
    blank.loc[2, "Anno"] = np.nan  # row 3 (Terzo) is used and has no year
    return {"studi": ADAPTER.frame(), "eterogeneo": unequal("eterogeneo"), "rapporti": unequal("rapporti"),
            "errore": blank, "grande": big_frame()}


def _choose(box, value):
    position = box.findData(value)
    if position < 0:
        raise AssertionError(f"{box.objectName()}: {value!r} is not offered")
    box.setCurrentIndex(position)


def fill(dialog, options):
    """A recipe through the widgets: base fields by their controls, cumulative fields by the Cumulative page."""
    for name, value in options.items():
        if name in mc.FIELDS or name in ms.FIELDS:
            continue
        _kind, control = dialog.controls[name]
        if isinstance(control, QCheckBox):
            control.setChecked(bool(value))
        elif isinstance(control, QLineEdit):
            control.setText(str(value))
        else:
            _choose(control, value if value is not None else "")
    if ms.SUBGROUP in options:
        _choose(dialog.meta_subgroups.column, options[ms.SUBGROUP] or "")
    editor = dialog.meta_cumulative
    if mc.CUMULATIVE in options:
        editor.on.setChecked(options[mc.CUMULATIVE] is True)
    if mc.ORDER_COLUMN in options:
        _choose(editor.column, options[mc.ORDER_COLUMN] or "")
    if mc.DIRECTION in options:
        _choose(editor.direction, options[mc.DIRECTION])
    if mc.GRAPH in options:
        editor.graph.setChecked(options[mc.GRAPH] is True)


def _identity(run):
    return run.title, run.method, json.dumps(run.options, sort_keys=True, default=str)


def recipe(sheet, **extra):
    """Delivered recipes on ``studi`` (``comune``/``pm_rapporti``) and Paule–Mandel on the other sheets."""
    if sheet in ("studi", "errore"):
        options = {**ADAPTER.CASES[extra.pop("case", "comune")], **ADAPTER.ORDER}
    else:
        options = {ma.STUDY: "studio", ma.ESTIMATE: "y", ma.SE: "se",
                   ma.MEASURE: ma.RATIO if sheet == "rapporti" else ma.DIFFERENCE, ma.MODEL: ma.RANDOM,
                   ma.INTERVAL: ma.NORMAL, mc.CUMULATIVE: True, mc.ORDER_COLUMN: "anno"}
    return {**options, ma.PREDICTION: False, ma.LEAVE_ONE_OUT: False, ma.SHOW_GRAPH: True, mc.GRAPH: True, **extra}


class MetaCumulativeSmoke(Smoke):
    def __init__(self, folder, dark=False, size=None):
        super().__init__(folder)
        self.dark = dark
        self.size = size
        self.saved = None
        self.reference = None
        self.titles = None
        self.graphs = 0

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

    def wait(self, window=None, timeout=180):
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
        execute = AnalysisDialog.exec

        def exec_(dialog):
            seen.append(dialog)
            errors = []

            def drive():
                try:
                    if script(dialog) and dialog.result:
                        dialog.done(QDialog.DialogCode.Accepted)
                    else:
                        dialog.reject()
                except Exception as error:  # noqa: BLE001 - reported after the modal loop ends
                    errors.append(error)
                    dialog.reject()

            QTimer.singleShot(0, drive)
            outcome = execute(dialog)
            if errors:
                raise errors[0]
            return outcome

        with mock.patch.object(AnalysisDialog, "exec", exec_):
            command()
        self.expect(seen, "the analysis dialog did not open")

    def save_as(self, command, path):
        with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), "")):
            command()
        self.expect(path.exists() and path.stat().st_size > 0, f"{path.name} was not written")

    @staticmethod
    def pick(dialog):
        from .labels import method_label
        dialog.query.setText(method_label(ma.META_ANALYSIS))
        items = [dialog.methods.topLevelItem(group).child(row)
                 for group in range(dialog.methods.topLevelItemCount())
                 for row in range(dialog.methods.topLevelItem(group).childCount())]
        dialog._picked(next(item for item in items if item.data(0, Qt.ItemDataRole.UserRole) == ma.META_ANALYSIS))

    def analyse(self, sheet, options):
        window = self.window
        window.open_sheet(("data", sheet))

        def script(dialog):
            self.pick(dialog)
            fill(dialog, options)
            dialog.accept()
            self.expect(dialog.result is not None, f"{sheet}: the dialog refused {options}: {dialog.banner.text()!r}")
            return True

        self.ask(window.actions["analyze"].trigger, script)
        self.wait()
        run = next(item for item in reversed(window.project.runs) if item.method == ma.META_ANALYSIS)
        self.expect(run.calculation_error is None and run.result is not None,
                    f"{sheet} not calculated: {run.calculation_error}")
        return window.project.runs.index(run)

    def graph_of(self, index):
        run = self.window.project.runs[index]
        return next((position for position, child in enumerate(self.window.project.runs)
                     if child.method == plot.METHOD and child.source is not None
                     and child.source.analysis_id == run.uid), None)

    def open_graph(self, position):
        self.window.open_sheet(("graph", position))
        self.wait()
        return self.window.project.runs[position]

    # -- steps ---------------------------------------------------------------------------------------------------
    def first_dialog(self, dialog):
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication
        from .shortcuts_dialog import ShortcutsDialog
        self.pick(dialog)
        fill(dialog, {key: value for key, value in recipe("studi").items() if key not in mc.FIELDS})
        editor = dialog.meta_cumulative
        self.expect(editor is not None and not editor.options(), "the cumulative page wrote keys while off")
        self.expect(not any(key in dialog.options() for key in mc.FIELDS), "cumulative keys in a recipe while off")
        titles = [dialog.tabs.tabText(index) for index in range(dialog.tabs.count())]
        page = next(index for index in range(dialog.tabs.count())
                    if dialog.tabs.widget(index).widget().layout() is editor.form)
        self.note(f"pages: {titles}")
        self.shot(dialog, "dialog-variables")
        dialog.tabs.setCurrentIndex(1)
        self.shot(dialog, "dialog-options")
        dialog.tabs.setCurrentIndex(page)
        self.shot(dialog, "dialog-cumulative-off")
        fill(dialog, recipe("studi"))
        self.expect(editor.direction.isEnabled(), "direction disabled with an order column")
        self.shot(dialog, "dialog-cumulative")
        _choose(dialog.meta_subgroups.column, "Studio")
        self.app.processEvents()
        self.expect(not editor.on.isEnabled() and editor.subgroups_note.isVisible() and not editor.options(),
                    "the cumulative page stays usable with subgroups")
        self.shot(dialog, "dialog-cumulative-subgroups")
        _choose(dialog.meta_subgroups.column, "")
        self.app.processEvents()
        self.expect(editor.on.isEnabled() and editor.options().get(mc.ORDER_COLUMN) == "Anno",
                    f"the cumulative choices were lost after the subgroup column: {editor.options()}")
        self.expect(dialog.controls[ma.MODEL][1].isEnabled(), "the pooling model was disabled by the cumulative mode")
        editor.on.setFocus()
        focus = dialog.focusWidget()
        QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_Tab)
        self.expect(dialog.focusWidget() is not focus and dialog.focusWidget() is editor.column,
                    f"Tab from the switch went to {dialog.focusWidget()!r}")
        self.expect(dialog.run_button.isDefault(), "Run is not the default button")
        seen = []

        def close_shortcuts():
            shown = QApplication.activeModalWidget()
            seen.append(isinstance(shown, ShortcutsDialog))
            if isinstance(shown, QDialog) and shown is not dialog:
                shown.reject()
        QTimer.singleShot(150, close_shortcuts)
        QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_F1)
        QTest.qWait(250)
        self.expect(seen == [True], "F1 did not open the keyboard shortcuts")
        self.expect(dialog.isVisible(), "F1 closed the dialog")
        editor.column.setFocus()
        QTest.keyClick(editor.column, Qt.Key.Key_Return)
        self.expect(dialog.result is not None, f"Enter did not run the analysis: {dialog.banner.text()!r}")
        return dialog.result is not None

    def delivered(self, first, index):
        window = self.window
        run = window.project.runs[index]
        tables = run.result.tables
        self.expect(list(tables) == [ma.STUDIES_SHEET, ma.POOLED_SHEET, ma.HETEROGENEITY_SHEET, mc.SHEET],
                    f"sheets {list(tables)}")
        self.expect(mc.GRAPH not in run.options, f"the graph request stayed in the recipe: {run.options}")
        graph = self.graph_of(index)
        self.expect(graph is not None, "the linked cumulative graph was not added")
        ratio = self.analyse("studi", recipe("studi", case="pm_rapporti"))
        found = {}
        for case, position in (("comune", index), ("pm_rapporti", ratio)):
            frame = self.exported(position, case) if first else window.project.runs[position].result.tables[mc.SHEET]
            found[case] = ADAPTER.rows(frame)
            self.digits(position)
            result = window.project.runs[position].result.tables
            last, pooled = result[mc.SHEET].iloc[-1], result[ma.POOLED_SHEET].iloc[0]
            self.expect(all(repr(float(last[a])) == repr(float(pooled[b])) for a, b in (
                ("Estimate", "Estimate"), ("SE (analysis scale)", "SE"), ("Lower", "Lower"), ("Upper", "Upper"))),
                f"{case}: the last step differs from the Pooled sheet")
        if first:
            path = self.folder / "risultato-finestra.json"
            path.write_text(json.dumps(found, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            verifier = _module("meta_cumulative_verifica_smoke", DATA / "verifica.py")
            try:
                verifier.compare(json.loads((DATA / "atteso.json").read_text(encoding="utf-8")), found)
                self.note("verifier on the Cumulative sheets exported as CSV from the window: PASS")
            except ValueError as error:
                self.problem(f"verifier on the exported sheets: {error}")
        window.open_sheet(("result", index))
        window.result_tabs.setCurrentIndex(list(tables).index(mc.SHEET))
        self.shot(window, "sheet-cumulative")
        if graph is not None:
            child = self.open_graph(graph)
            axes = child.result.figure.axes[0]
            labels = [text.get_text() for text in axes.get_yticklabels()]
            self.expect(len(labels) == 4 and "Studio $" in labels[0] and "Studio $" in labels[2] and labels[0] != labels[2],
                        f"row labels {labels}")
            self.expect(axes.get_xscale() == "linear", "a difference on a log axis")
            self.shot(window, "graph-cumulative")
        window.open_sheet(("graph", index))
        self.wait()
        self.shot(window, "graph-forest")
        ratio_graph = self.graph_of(ratio)
        if ratio_graph is not None:
            child = self.open_graph(ratio_graph)
            self.expect(child.result.figure.axes[0].get_xscale() == "log", "a ratio without a log axis")
            self.shot(window, "graph-cumulative-ratio")
        return graph, ratio

    def exported(self, index, case):
        window = self.window
        window.open_sheet(("result", index))
        tables = window.project.runs[index].result.tables
        window.result_tabs.setCurrentIndex(list(tables).index(mc.SHEET))
        path = self.folder / f"{case}-cumulativa.csv"
        self.save_as(window.export, path)
        read = pd.read_csv(path, index_col=0, encoding="utf-8-sig")  # the first column is the row index
        if list(read.columns) != mc.COLUMNS:
            self.problem(f"exported columns {list(read.columns)}")
        return read

    def digits(self, index):
        """The shown cells of the Cumulative sheet keep every stored digit."""
        window = self.window
        window.open_sheet(("result", index))
        tables = window.project.runs[index].result.tables
        window.result_tabs.setCurrentIndex(list(tables).index(mc.SHEET))
        model = window.result_tabs.currentWidget().model()
        frame = tables[mc.SHEET]
        for row in range(len(frame)):
            for column, header in enumerate(frame.columns, 1):
                value = frame[header].iloc[row]
                if isinstance(value, str) or not np.isfinite(float(value)):
                    continue
                text = model.display_text(row, column)
                if self.language == "it":  # Italian grouping "." and decimal "," only when a comma is shown
                    shown = text.replace(".", "").replace(",", ".") if "," in text else text
                else:
                    shown = text.replace(",", "")
                self.expect(float(shown) == float(value), f"{header} row {row + 1} shown as {text!r}, stored {value!r}")

    def refused(self):
        window = self.window
        window.open_sheet(("data", "errore"))
        before = len(window.project.runs)

        def script(dialog):
            self.pick(dialog)
            fill(dialog, recipe("errore"))
            with mock.patch.object(mc, "table", side_effect=AssertionError("steps pooled in the dialog")):
                dialog.accept()
            self.expect(dialog.result is None and dialog.error_field == mc.ORDER_COLUMN and window.job is None
                        and dialog.focusWidget() is dialog.meta_cumulative.column,
                        f"a blank year reached the worker or lost the focus: {dialog.banner.text()!r}")
            self.expect("3" in dialog.banner.text(), f"the message does not name row 3: {dialog.banner.text()!r}")
            self.shot(dialog, "dialog-blank-year")
            self.note(f"refused in the dialog: {dialog.banner.text()}")
            return False

        self.ask(window.actions["analyze"].trigger, script)
        self.expect(len(window.project.runs) == before, "a refused recipe added a result")

    def styles_and_recalculation(self, index, graph):
        """A title per graph without a new calculation; an edit and its undo recalculate once, both graphs follow."""
        window = self.window
        project = window.project
        forest, cumulative = project.runs[index], project.runs[graph]
        before = {name: frame.copy() for name, frame in forest.result.tables.items()}
        with mock.patch.object(mc, "table", side_effect=AssertionError("a style change pooled again")):
            self.open_graph(index)
            project.apply_format(forest, {**(forest.style or {}), "title": "Forest $x$"})
            window.show_sheet("graph", index)
            self.open_graph(graph)
            project.apply_format(cumulative, {**(cumulative.style or {}), "title": "Cumulativa $y$"})
            window.show_sheet("graph", graph)
            self.app.processEvents()
        self.titles = {"forest": "Forest $x$", "cumulative": "Cumulativa $y$"}
        forest, cumulative = project.runs[index], project.runs[graph]
        self.expect(forest.result.figure.axes[0].get_title() == "Forest $x$"
                    and cumulative.result.figure.axes[0].get_title() == "Cumulativa $y$",
                    "the two graphs do not keep their own titles")
        for name, frame in before.items():
            pd.testing.assert_frame_equal(project.runs[index].result.tables[name], frame, check_exact=True)
        self.shot(window, "graph-cumulative-title")
        calls = []
        original = mc.table

        def counted(*args, **kwargs):
            calls.append(1)
            return original(*args, **kwargs)

        title = forest.title
        each = sum(1 for other in project.runs if other.title == title and mc.active(other.options))
        with mock.patch.object(mc, "table", counted):
            window.open_sheet(("data", title))
            window.edit_cell(title, 0, 2, "-1")  # row 1 Differenza (columns: Studio, Anno, Differenza, ...)
            self.wait()
            self.expect(len(calls) == each, f"an edit pooled {len(calls)} times for {each} analyses")
            sheet = project.runs[index].result.tables[mc.SHEET]
            self.expect(float(sheet.loc[sheet["Source row"] == 1, "Estimate"].iloc[0]) != 2.3333333333333335,
                        "the edit did not reach the Cumulative sheet")
            child = self.open_graph(graph)
            self.expect(child.result.figure.axes[0].get_title() == "Cumulativa $y$", "the edit lost the graph title")
            window.undo()
            self.wait()
            window.undo(redo=True)
            self.wait()
            window.undo()
            self.wait()
        rows = ADAPTER.rows(project.runs[index].result.tables[mc.SHEET])
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))["comune"]
        self.expect(rows == expected or all(abs(a["stima"] - b["stima"]) < 1e-12 for a, b in zip(rows, expected)),
                    "undo did not bring back the delivered steps")
        self.note(f"own title per graph, no new pooling; edit/undo/redo: {len(calls)} cumulative tables for {each} "
                  "analyses of the sheet, both graphs follow")

    def exports(self, index, graph):
        from analisi.presentation import Layout
        window = self.window
        self.open_graph(graph)
        for suffix in ("png", "svg", "pdf"):
            self.save_as(window.export, self.folder / f"cumulativa.{suffix}")
        svg = (self.folder / "cumulativa.svg").read_text(encoding="utf-8")
        self.expect("<path" in svg and "<image" not in svg and plot.GID_FINAL in svg and plot.GID_REFERENCE in svg,
                    "the SVG is not fully vector or lost the ids")
        self.expect(b"%PDF" in (self.folder / "cumulativa.pdf").read_bytes()[:8], "the PDF export is not a PDF")
        project = window.project
        layout = Layout("Cumulativa", 2, [project.runs[index].reference, project.runs[graph].reference])
        key = project.put_layout(layout)
        window.open_sheet(("layout", key))
        self.shot(window, "layout")
        stored = project.layouts[key] if hasattr(project, "layouts") else layout
        for suffix in ("pdf", "svg"):
            path = self.folder / f"layout.{suffix}"
            project.export_layout(stored, path)
            self.expect(path.exists() and path.stat().st_size > 0, f"layout.{suffix} not written")
        layout_svg = (self.folder / "layout.svg").read_text(encoding="utf-8")
        self.expect(plot.GID_FINAL in layout_svg and ma.DIAMOND_GID in layout_svg,
                    "the layout SVG does not hold both graphs")
        self.note("cumulative graph exported as PNG, SVG (vector, ids kept) and PDF; both graphs in one layout, PDF/SVG")

    def big(self):
        started = time.perf_counter()
        index = self.analyse("grande", recipe("grande"))
        elapsed = time.perf_counter() - started
        run = self.window.project.runs[index]
        self.expect(len(run.result.tables[mc.SHEET]) == BIG, "the 200 steps are not complete")
        graph = self.graph_of(index)
        if graph is not None:
            started = time.perf_counter()
            self.open_graph(graph)
            self.shot(self.window, "graph-200")
            self.note(f"200 studies: dialog and calculation {elapsed:.2f} s, cumulative graph opened in "
                      f"{time.perf_counter() - started:.2f} s")

    def run_language(self, language):
        from analisi.i18n import set_language
        from . import theme
        from .window import MainWindow
        self.language = language
        set_language(language)
        theme.install_qt_translations(self.app, language)
        theme.apply(self.app, dark=self.dark)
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
            window.project.add_tables(sheets())
            window.project.dirty = False
            window.open_sheet(("data", "studi"))
            self.ask(window.actions["analyze"].trigger, self.first_dialog)
            self.wait()
            index = next(position for position, run in enumerate(window.project.runs) if run.method == ma.META_ANALYSIS)
            graph, _ratio = self.delivered(first, index)
            self.refused()
            for sheet in ("eterogeneo", "rapporti"):
                position = self.analyse(sheet, recipe(sheet, **{ma.LEAVE_ONE_OUT: True}))
                tables = window.project.runs[position].result.tables
                self.expect(ma.LOO_SHEET in tables and mc.SHEET in tables, f"{sheet}: sheets {list(tables)}")
            self.big()
            if graph is not None:
                self.styles_and_recalculation(index, graph)
                if first:
                    self.exports(index, graph)
                    self.reference = {_identity(run): {name: frame.copy() for name, frame in run.result.tables.items()}
                                      for run in window.project.runs
                                      if run.result is not None and run.method == ma.META_ANALYSIS}
                    self.saved = self.folder / "meta-cumulativa.alab"
                    self.graphs = sum(1 for run in window.project.runs if run.method == plot.METHOD)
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
            other.open_path(self.saved)
            self.wait(other)
            found = 0
            for position, reopened in enumerate(other.project.runs):
                if reopened.method != ma.META_ANALYSIS:
                    continue
                other.open_sheet(("result", position))  # a reopened project calculates each result on first view
                self.wait(other)
                reopened = other.project.runs[position]
                reference = self.reference.get(_identity(reopened))
                if reference is None:
                    continue
                found += 1
                for name, frame in reference.items():
                    try:
                        pd.testing.assert_frame_equal(reopened.result.tables[name], frame, obj=name, check_exact=True)
                    except AssertionError as error:
                        self.problem(f"reopened run {position + 1} {name} differs: {error}")
            self.expect(found == len(self.reference), f"{found} of {len(self.reference)} analyses reopened")
            graphs = [position for position, run in enumerate(other.project.runs) if run.method == plot.METHOD]
            self.expect(len(graphs) == self.graphs, f"{len(graphs)} of {self.graphs} cumulative graphs reopened")
            titles = []
            for position in graphs:
                other.open_sheet(("graph", position))
                self.wait(other)
                titles.append(other.project.runs[position].result.figure.axes[0].get_title())
            self.expect(self.titles["cumulative"] in titles, f"cumulative titles after reopening: {titles}")
            forest = next(position for position, run in enumerate(other.project.runs) if run.method == ma.META_ANALYSIS)
            other.open_sheet(("graph", forest))
            self.wait(other)
            self.expect(other.project.runs[forest].result.figure.axes[0].get_title() == self.titles["forest"],
                        "the forest plot lost its title")
            other.open_sheet(("graph", graphs[0]))
            self.shot(other, "reopened-graph")
            self.note(f"saved and reopened: identical sheets ({found} analyses), {len(graphs)} cumulative graphs, "
                      "each graph with its title")
        finally:
            other.project.dirty = False
            other.close()
            other.deleteLater()
            self.app.processEvents()

    def report(self):
        screen = self.app.primaryScreen()
        geometry = screen.availableGeometry() if screen else QRect()
        lines = [f"Trama Qt · Cumulative meta-analysis smoke · PySide6 {PYSIDE_VERSION} · platform "
                 f"{self.app.platformName()} · theme {'dark' if self.dark else 'light'} · window "
                 f"{self.size or (1600, 1000)} · QT_SCALE_FACTOR {os.environ.get('QT_SCALE_FACTOR', '(unset)')}",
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
    smoke = MetaCumulativeSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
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
        print("Usage: python -m trama_qt.meta_cumulative_smoke FOLDER [--dark] [--size 1024x768]")
        return 2
    dark = "--dark" in argv
    with tempfile.TemporaryDirectory() as config, \
            mock.patch.dict(os.environ, {"APPDATA": config, "XDG_CONFIG_HOME": config, "HOME": config}):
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
        folder = Path(folders[0])
        folder.mkdir(parents=True, exist_ok=True)
        status = run(folder, dark=dark, size=size)
        print(status)
        return 0 if status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
