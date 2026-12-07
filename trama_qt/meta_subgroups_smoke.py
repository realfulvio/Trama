"""Subgroup meta-analysis on the real Qt window:
``python -m trama_qt.meta_subgroups_smoke FOLDER [--dark] [--size 1024x768]``, or from the portable
``Trama.exe --smoke FOLDER --only qt-meta-subgroups [--theme dark] [--size 1024x768]``.

Conventions of ``python -m trama_qt --smoke``: the real screen, preferences in a temporary folder, synthetic data only,
English then Italian. In each language the window gets the delivered cases (bilanciato, confine and rapporti, one
worksheet per value of the ``caso`` column), the unequal-variance sheets of the metafor check (singleton, etichette with
long labels, "01" and "1", duplicate study names and rejected rows) and a synthetic sheet of 3,000 studies in 8
subgroups (grande). It opens Meta-analysis of effect estimates from the Analyze menu, records the pages, checks Tab, F1
and Enter, then:

* runs the base analysis without subgroups and compares it with the same recipe computed by the engine before this
  change would (no subgroup keys in the recipe, the same four sheets);
* runs the five delivered cases through the dialog; in the first language the Subgroups and Subgroup differences sheets
  are exported as CSV and read back into ``risultato-finestra.json``, which the delivered verifier checks;
* refuses separate tau² with a singleton subgroup in the dialog (the choice is disabled and named), and "All studies"
  in the graph for 3,000 studies, both before any worker starts;
* changes only graph choices (order, selection, title) and checks that nothing is fitted again;
* edits, excludes, undoes and redoes a cell (one fit each), renames a level and reads the reported level change;
* exports the forest plot as PNG, SVG and PDF (vector paths, no raster image), links it to a layout, duplicates the
  family, saves and reopens the project with identical sheets.

Writes into FOLDER: ``<lang>-*.png``, CSV exports, ``risultato-finestra.json``, ``forest.png/.svg/.pdf``,
``meta-sottogruppi.alab``, ``report.txt`` and ``status.txt``. Exit code 0 on PASS, 1 on FAIL.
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
from analisi import meta_subgroups as ms  # noqa: E402

from .smoke import LANGUAGES, Smoke  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tests" / "data" / "meta_subgroups"
BIG_STUDIES, BIG_GROUPS = 3_000, 8


def _module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ADAPTER = _module("meta_subgroups_adapter_smoke", DATA / "adattatore.py")
BASE = _module("meta_subgroups_base_smoke", DATA / "base_senza_sottogruppi.py")


def unequal(dataset):
    frame = pd.read_csv(DATA / "dati" / "varianze-diverse.csv", dtype={"gruppo": str, "studio": str})
    frame = frame[frame["dataset"] == dataset].reset_index(drop=True)
    return pd.DataFrame({"studio": frame["studio"], "gruppo": frame["gruppo"], "y": frame["y"],
                         "se": np.sqrt(frame["v"])})


def labels_frame():
    """Long labels, "01" and "1" as different levels, a numeric level, duplicate study names and rejected rows."""
    frame = unequal("etichette")
    frame.loc[3, "studio"] = frame.loc[4, "studio"]  # two studies with the same name stay separate
    frame = frame.astype({"gruppo": object, "y": object, "se": object})
    extra = pd.DataFrame({"studio": ["X1", "X2", "X3", "X4", "X5"], "gruppo": [None, "1", "01", "1", 2.0],
                          "y": [0.4, "abc", 0.3, 0.2, 0.5], "se": [0.3, 0.2, -0.1, None, 0.4]})
    return pd.concat([frame, extra], ignore_index=True)


def big_frame():
    rng = np.random.default_rng(20261207)
    group = rng.integers(0, BIG_GROUPS, BIG_STUDIES)
    se = rng.uniform(.05, .6, BIG_STUDIES)
    return pd.DataFrame({"studio": [f"s{row:05d}" for row in range(1, BIG_STUDIES + 1)],
                         "gruppo": [f"G{value + 1}" for value in group],
                         "y": .2 * group + rng.normal(0, np.sqrt(se ** 2 + .04)), "se": se})


def sheets():
    return {"bilanciato": ADAPTER.frame("bilanciato"), "confine": ADAPTER.frame("confine"),
            "rapporti": ADAPTER.frame("bilanciato", ratio=True), "singleton": unequal("singleton"),
            "etichette": labels_frame(), "grande": big_frame()}


def columns_of(sheet):
    if sheet in ("bilanciato", "confine", "rapporti"):
        return {ma.STUDY: "studio", ma.ESTIMATE: "effetto", ma.SE: "se"}, "sottogruppo"
    return {ma.STUDY: "studio", ma.ESTIMATE: "y", ma.SE: "se"}, "gruppo"


def _choose(box, value):
    position = box.findData(value)
    if position < 0:
        raise AssertionError(f"{box.objectName()}: {value!r} is not offered")
    box.setCurrentIndex(position)


def fill(dialog, options):
    """A recipe through the widgets: base fields by their controls, subgroup fields by the Subgroups page."""
    for name, value in options.items():
        if name in ms.FIELDS:
            continue
        _kind, control = dialog.controls[name]
        if isinstance(control, QCheckBox):
            control.setChecked(bool(value))
        elif isinstance(control, QLineEdit):
            control.setText(str(value))
        else:
            _choose(control, value if value is not None else "")
    editor = dialog.meta_subgroups
    if ms.SUBGROUP in options:
        _choose(editor.column, options[ms.SUBGROUP] or "")
    if ms.HETEROGENEITY in options:
        _choose(editor.model, options[ms.HETEROGENEITY])
    if ms.ORDER in options:
        editor.order.set_levels(list(options[ms.ORDER]))
    if ms.PAIRWISE in options:
        editor.pairwise.setChecked(bool(options[ms.PAIRWISE]))
    if ms.STUDY_ORDER in options:
        _choose(editor.study_order, options[ms.STUDY_ORDER])
    if ms.STUDIES_SHOWN in options:
        _choose(editor.shown, options[ms.STUDIES_SHOWN])
    if ms.PER_GROUP in options:
        editor.per_group.setText(str(options[ms.PER_GROUP]))


def _identity(run):
    return run.title, json.dumps(run.options, sort_keys=True, default=str)


class MetaSubgroupsSmoke(Smoke):
    def __init__(self, folder, dark=False, size=None):
        super().__init__(folder)
        self.dark = dark
        self.size = size
        self.saved = None
        self.reference = None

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

    def recipe(self, sheet, **subgroup):
        columns, group = columns_of(sheet)
        options = {**columns, ma.MEASURE: ma.RATIO if sheet == "rapporti" else ma.DIFFERENCE,
                   ma.LEVEL: 95.0, ma.PREDICTION: False, ma.SHOW_GRAPH: True}
        if subgroup.get("off"):
            return {**options, ms.SUBGROUP: None}
        return {**options, ms.SUBGROUP: group, **{getattr(ms, key): value for key, value in subgroup.items()}}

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
        run = window.project.runs[-1]
        self.expect(run.calculation_error is None and run.result is not None,
                    f"{sheet} not calculated: {run.calculation_error}")
        return window.project.runs.index(run)

    def change(self, index, values):
        def script(dialog):
            fill(dialog, values)
            dialog.accept()
            self.expect(dialog.result is not None, f"change refused: {dialog.banner.text()!r}")
            return True
        self.window.open_sheet(("result", index))
        self.wait()
        self.ask(self.window.change_parameters, script)
        self.wait()
        return self.window.project.runs[index]

    # -- steps ---------------------------------------------------------------------------------------------------
    def first_dialog(self, dialog):
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication
        from .shortcuts_dialog import ShortcutsDialog
        self.pick(dialog)
        fill(dialog, self.recipe("bilanciato", off=True))
        self.expect(not dialog.meta_subgroups.options(), "a recipe without subgroups wrote subgroup keys")
        self.shot(dialog, "dialog-variables")
        dialog.tabs.setCurrentIndex(1)
        self.shot(dialog, "dialog-options")
        fill(dialog, self.recipe("bilanciato", HETEROGENEITY=ms.SHARED, PAIRWISE=True))
        editor = dialog.meta_subgroups
        dialog.tabs.setCurrentIndex(2)
        self.expect(editor.order.values() == ["Alpha", "Beta"], f"levels before the calculation: {editor.order.values()}")
        self.expect(not dialog.controls[ma.MODEL][1].isEnabled(), "Pooling model stays enabled with subgroups")
        self.shot(dialog, "dialog-subgroups")
        editor.order.list.setCurrentRow(0)
        QTest.keyClick(editor.order.list, Qt.Key.Key_Down, Qt.KeyboardModifier.AltModifier)
        self.expect(editor.order.values() == ["Beta", "Alpha"], "Alt+Down did not move the level")
        editor.order.reset.click()
        self.expect(editor.order.values() == ["Alpha", "Beta"], "Restore did not bring back the sheet order")
        editor.column.setFocus()
        focus = dialog.focusWidget()
        QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_Tab)
        self.expect(dialog.focusWidget() is not focus, "Tab did not move the focus")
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
        editor.per_group.setFocus()
        QTest.keyClick(editor.per_group, Qt.Key.Key_Return)
        self.expect(dialog.result is not None, f"Enter did not run the analysis: {dialog.banner.text()!r}")
        return dialog.result is not None

    def base_unchanged(self):
        """Without a subgroup column: the base sheets, the recipe without subgroup keys, the base numbers."""
        index = self.analyse("bilanciato", self.recipe("bilanciato", off=True))
        run = self.window.project.runs[index]
        self.expect(not any(key in run.options for key in ms.FIELDS), f"subgroup keys in the base recipe: {run.options}")
        reference = json.loads((DATA / "base-senza-sottogruppi.json").read_text(encoding="utf-8"))["bilanciato"]
        tables = run.result.tables
        self.expect(list(tables) == list(reference), f"base sheets {list(tables)}")
        for name, rows in reference.items():
            found = BASE.records(tables[name])
            self.expect(found == rows, f"base sheet {name} differs from the base engine: {found} vs {rows}")
        self.note("without subgroups: the base sheets and numbers, no subgroup key in the recipe")

    def cases(self, first):
        found, indices = {}, {}
        for case, (sheet, model, ratio) in ADAPTER.CASES.items():
            sheet = "rapporti" if ratio else sheet
            options = self.recipe(sheet, HETEROGENEITY=model)
            if case == "bilanciato_comune":
                index = 0  # the first dialog ran it
            else:
                index = self.analyse(sheet, options)
            indices[case] = index
            tables = self.window.project.runs[index].result.tables
            frames = self.exported(index, case) if first else tables
            found[case] = ADAPTER.case(frames)
            self.digits(index)
        if first:
            path = self.folder / "risultato-finestra.json"
            path.write_text(json.dumps(found, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            verifier = _module("meta_subgroups_verifica_smoke", DATA / "verifica.py")
            try:
                verifier.compare(json.loads((DATA / "atteso.json").read_text(encoding="utf-8")), found)
                self.note("verifier on the CSV exported from the window: PASS")
            except ValueError as error:
                self.problem(f"verifier on the exported tables: {error}")
        return indices

    def exported(self, index, case):
        window = self.window
        window.open_sheet(("result", index))
        tables = window.project.runs[index].result.tables
        frames = {}
        for title, stem in ((ms.SUMMARY_SHEET, "sottogruppi"), (ms.DIFFERENCES_SHEET, "differenze")):
            window.result_tabs.setCurrentIndex(list(tables).index(title))
            path = self.folder / f"{case}-{stem}.csv"
            self.save_as(window.export, path)
            frames[title] = pd.read_csv(path, dtype=object, keep_default_na=False).to_dict("records")
        return frames

    def digits(self, index):
        """The shown cells of the Subgroups sheet keep every stored digit."""
        window = self.window
        window.open_sheet(("result", index))
        tables = window.project.runs[index].result.tables
        window.result_tabs.setCurrentIndex(list(tables).index(ms.SUMMARY_SHEET))
        model = window.result_tabs.currentWidget().model()
        frame = tables[ms.SUMMARY_SHEET]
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

    def singleton(self):
        window = self.window
        window.open_sheet(("data", "singleton"))

        def script(dialog):
            self.pick(dialog)
            fill(dialog, self.recipe("singleton", HETEROGENEITY=ms.SEPARATE))
            editor = dialog.meta_subgroups
            item = editor.model.model().item(editor.model.findData(ms.SEPARATE))
            self.expect(not item.isEnabled() and not editor.singleton_note.isHidden()
                        and "Gamma" in editor.singleton_note.text(),
                        f"separate tau² is offered with a singleton (enabled {item.isEnabled()}, "
                        f"note hidden {editor.singleton_note.isHidden()}, {editor.singleton_note.text()!r})")
            with mock.patch.object(ms, "reml", side_effect=AssertionError("a fit in the dialog")):
                dialog.accept()
            self.expect(dialog.result is None and dialog.error_field == ms.HETEROGENEITY and window.job is None,
                        "separate tau² with a singleton reached the worker")
            self.shot(dialog, "dialog-singleton")
            self.note(f"refused in the dialog: {dialog.banner.text()}")
            fill(dialog, {ms.HETEROGENEITY: ms.SHARED, ms.PAIRWISE: True})
            dialog.accept()
            return True

        self.ask(window.actions["analyze"].trigger, script)
        self.wait()
        run = window.project.runs[-1]
        summary = run.result.tables[ms.SUMMARY_SHEET]
        self.expect(summary["Studies"].tolist() == [4, 3, 1], f"singleton sizes {summary['Studies'].tolist()}")
        self.note("singleton Gamma accepted with shared tau² (N − G = 5)")
        return window.project.runs.index(run)

    def labels(self):
        index = self.analyse("etichette", self.recipe("etichette", HETEROGENEITY=ms.SHARED,
                                                          STUDY_ORDER=ms.DESCENDING))
        tables = self.window.project.runs[index].result.tables
        levels = tables[ms.SUMMARY_SHEET]["Subgroup"].tolist()
        self.expect(levels == ["Gruppo con un'etichetta molto lunga per verificare il grafico", "01", "1", "2"],
                    f"levels {levels}")
        omitted = tables[ms.OMITTED_SHEET]
        self.expect(omitted["Source row"].tolist() == [9, 10, 11, 12], f"omitted rows {omitted['Source row'].tolist()}")
        self.expect(omitted["Cause"].tolist() == ["Subgroup: blank", "Estimate: not a number",
                                                  "Standard error: not positive", "Standard error: blank"],
                    f"causes {omitted['Cause'].tolist()}")
        studies = tables[ms.STUDIES_SHEET]
        self.expect((studies["Study"] == "L5").sum() == 2, "duplicate study names were merged")
        self.window.open_sheet(("result", index))
        self.window.result_tabs.setCurrentIndex(list(tables).index(ms.OMITTED_SHEET))
        self.shot(self.window, "omitted-rows")
        self.window.open_sheet(("graph", index))
        self.shot(self.window, "graph-labels")
        self.note("long labels, '01' ≠ '1', numeric level 2.0 → '2', duplicate names kept, 4 rejected rows with causes")
        return index

    def big(self):
        window = self.window
        window.open_sheet(("data", "grande"))

        def script(dialog):
            self.pick(dialog)
            fill(dialog, self.recipe("grande", HETEROGENEITY=ms.SHARED, STUDIES_SHOWN=ms.ALL_STUDIES))
            with mock.patch.object(ms, "reml", side_effect=AssertionError("a fit in the dialog")):
                dialog.accept()
            self.expect(dialog.result is None and dialog.error_field == ms.STUDIES_SHOWN,
                        f"3,000 studies drawn one by one: {dialog.banner.text()!r}")
            self.shot(dialog, "dialog-too-many-drawn")
            self.note(f"refused in the dialog: {dialog.banner.text()}")
            fill(dialog, {ms.STUDIES_SHOWN: ms.LARGEST, ms.PER_GROUP: 5, ms.STUDY_ORDER: ms.BY_WEIGHT})
            dialog.accept()
            return True

        started = time.perf_counter()
        self.ask(window.actions["analyze"].trigger, script)
        self.wait()
        run = window.project.runs[-1]
        index = window.project.runs.index(run)
        self.expect(len(run.result.tables[ms.STUDIES_SHEET]) == BIG_STUDIES, "the studies sheet is not complete")
        axes = run.result.figure.axes[0]
        drawn = axes._tramastat_meta_subgroups
        self.expect((drawn["drawn"], drawn["estimated"]) == (5 * BIG_GROUPS, BIG_STUDIES), f"drawn {drawn['drawn']}")
        title = axes.get_legend().get_title().get_text()
        self.expect(("40" in title and ("3,000" in title or "3.000" in title)), f"legend title {title!r}")
        window.open_sheet(("graph", index))
        self.shot(window, "graph-largest")
        self.note(f"3,000 studies, 8 subgroups, 5 largest weights drawn per subgroup: {title!r} "
                  f"({time.perf_counter() - started:.2f} s with the dialog)")
        return index

    def graph_only(self, index):
        """Graph choices and a new title redraw the forest plot without a new fit; the sheets stay identical."""
        window = self.window
        run = window.project.runs[index]
        before = {name: frame.copy() for name, frame in run.result.tables.items()}
        fits = ms.STATS["fits"]
        for values in ({ms.STUDY_ORDER: ms.ASCENDING}, {ms.STUDIES_SHOWN: ms.SUMMARIES},
                       {ms.STUDIES_SHOWN: ms.LARGEST, ms.PER_GROUP: 12, ms.STUDY_ORDER: ms.SHEET_ORDER}):
            run = self.change(index, values)
        window.open_sheet(("graph", index))
        window.project.apply_format(run, {**(run.style or {}), "title": "Sottogruppi $\\tau$"})
        window.show_sheet("graph", index)
        self.app.processEvents()
        self.expect(run.result.figure.axes[0].get_title() == "Sottogruppi $\\tau$", "title not applied")
        self.expect(ms.STATS["fits"] == fits, f"graph choices fitted again ({ms.STATS['fits'] - fits} fits)")
        for name, frame in before.items():
            pd.testing.assert_frame_equal(window.project.runs[index].result.tables[name], frame, check_exact=True)
        self.shot(window, "graph-title")
        self.note("study order, summaries only, 12 largest weights per subgroup and a new title: no new fit, identical sheets")

    def recalculate(self, index):
        """An edited or excluded cell recalculates once; a renamed level is reported, never merged."""
        window = self.window
        run = window.project.runs[index]
        title = run.title
        tables = lambda: window.project.runs[index].result.tables  # noqa: E731
        fits = ms.STATS["fits"]
        # every subgroup analysis of the sheet recalculates once (bilanciato: common effect and shared tau²)
        each = sum(1 for other in window.project.runs if other.title == title and ms.active(other.options))
        window.open_sheet(("data", title))
        window.edit_cell(title, 0, 2, "-2")  # S1 effetto (columns: studio, sottogruppo, effetto, se)
        self.wait()
        self.expect(ms.STATS["fits"] == fits + each, f"an edit gave {ms.STATS['fits'] - fits} fits for {each} analyses")
        window.open_sheet(("data", title))
        window.sheet.setCurrentIndex(window.sheet.model().index(1, 2))  # S2 effetto
        window.toggle_exclusion()
        self.wait()
        omitted = tables()[ms.OMITTED_SHEET]
        self.expect(omitted["Source row"].tolist() == [2] and omitted["Cause"].tolist() == ["Estimate: excluded"],
                    f"excluded S2: {omitted.to_dict('records')}")
        self.expect(ms.STATS["fits"] == fits + 2 * each,
                    f"edit + exclusion gave {ms.STATS['fits'] - fits} fits for {each} analyses")
        window.undo()
        self.wait()
        window.undo()
        self.wait()
        found = ADAPTER.case(tables())
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))["bilanciato_comune"]
        self.expect(abs(found["Q_M"] - expected["Q_M"]) < 1e-12, f"after undo Q_M {found['Q_M']!r}")
        window.undo(redo=True)
        self.wait()
        self.expect(float(tables()[ms.STUDIES_SHEET]["Estimate"].iloc[0]) == -2.0, "redo did not restore the edit")
        window.undo()
        self.wait()
        window.open_sheet(("data", title))
        window.edit_cell(title, 5, 1, "Delta")  # S6 moves to a new level
        self.wait()
        summary, model = tables()[ms.SUMMARY_SHEET], tables()[ms.MODEL_SHEET]
        self.expect(summary["Subgroup"].tolist() == ["Alpha", "Beta", "Delta"], f"levels {summary['Subgroup'].tolist()}")
        self.expect(model["Level changes"].iloc[0] == "added at the end: Delta",
                    f"level change {model['Level changes'].iloc[0]!r}")
        window.open_sheet(("result", index))
        window.result_tabs.setCurrentIndex(list(tables()).index(ms.MODEL_SHEET))
        self.shot(window, "level-change")
        window.undo()
        self.wait()
        self.note(f"edit and exclusion: one fit per analysis ({each} on the sheet); undo/redo; a new level 'Delta' goes to the end and is reported")

    def exports(self, index):
        window = self.window
        window.open_sheet(("graph", index))
        for suffix in ("png", "svg", "pdf"):
            self.save_as(window.export, self.folder / f"forest.{suffix}")
        svg = (self.folder / "forest.svg").read_text(encoding="utf-8")
        self.expect("<path" in svg and "<image" not in svg and "meta-subgroup-diamond-1" in svg
                    and "meta-subgroup-diamond-2" in svg, "the SVG is not fully vector or lost the diamond ids")
        self.expect(b"%PDF" in (self.folder / "forest.pdf").read_bytes()[:8], "the PDF export is not a PDF")
        self.note("forest plot exported as PNG, SVG (vector, ids kept) and PDF")

    def layout_and_family(self, index):
        from analisi.presentation import Layout
        from .family import FamilyDialog
        window = self.window
        run = window.project.runs[index]
        key = window.project.put_layout(Layout("Sottogruppi", 1, [run.reference]))
        window.open_sheet(("layout", key))
        self.shot(window, "layout")
        window.open_sheet(("data", run.title))
        original = FamilyDialog.exec

        def execute(dialog):
            dialog.show()
            dialog.name.setText(f"Copia {run.title}")
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.isHidden() else QDialog.DialogCode.Rejected

        FamilyDialog.exec = execute
        try:
            window.actions["duplicate_family"].trigger()
        finally:
            FamilyDialog.exec = original
        self.wait()
        copies = [other for other in window.project.runs if other.title == f"Copia {run.title}"]
        for other in copies:
            window.open_sheet(("result", window.project.runs.index(other)))
            self.wait()
        copies = [other for other in window.project.runs if other.title == f"Copia {run.title}"]
        self.expect(copies and all(other.result is not None for other in copies), "the family copy has no result")
        twin = next((other for other in copies if other.options == run.options), None)
        self.expect(twin is not None, "no family copy with the same subgroup recipe")
        if twin is not None and twin.result is not None:
            pd.testing.assert_frame_equal(twin.result.tables[ms.SUMMARY_SHEET],
                                          run.result.tables[ms.SUMMARY_SHEET], check_exact=True)
        self.note(f"layout linked; family duplicated with {len(copies)} analysis(es) and identical subgroup sheets")

    def run_language(self, language):
        from analisi.i18n import set_language
        from . import theme
        from .window import MainWindow
        self.language = language
        set_language(language)
        theme.install_qt_translations(self.app, language)
        theme.apply(self.app, dark=self.dark)
        first = language == LANGUAGES[0]
        ms.clear_cache()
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
            window.open_sheet(("data", "bilanciato"))
            self.ask(window.actions["analyze"].trigger, self.first_dialog)
            self.wait()
            run = window.project.runs[-1]
            self.expect(run.calculation_error is None and run.result is not None,
                        f"not calculated: {run.calculation_error}")
            self.expect(list(run.result.tables) == [ms.STUDIES_SHEET, ms.OMITTED_SHEET, ms.SUMMARY_SHEET,
                                                    ms.MODEL_SHEET, ms.DIFFERENCES_SHEET, ms.PAIRS_SHEET],
                        f"sheets {list(run.result.tables)}")
            indices = self.cases(first)
            first_index = indices["bilanciato_comune"]
            window.open_sheet(("result", first_index))
            for position, _name in enumerate(run.result.tables):
                window.result_tabs.setCurrentIndex(position)
                self.shot(window, f"page-{position + 1}")
            window.open_sheet(("graph", first_index))
            self.shot(window, "graph")
            self.change(indices["bilanciato_rapporti"], {ma.PREDICTION: True, ms.PAIRWISE: True})
            window.open_sheet(("graph", indices["bilanciato_rapporti"]))
            self.shot(window, "graph-ratio")
            self.base_unchanged()
            self.singleton()
            self.labels()
            big = self.big()
            self.graph_only(big)
            self.recalculate(first_index)
            if first:
                self.exports(first_index)
                self.reference = {_identity(run_): {name: frame.copy() for name, frame in run_.result.tables.items()}
                                  for run_ in window.project.runs if run_.result is not None}
                self.saved = self.folder / "meta-sottogruppi.alab"
                window.project.save(self.saved)
                self.reopen()
            self.layout_and_family(first_index)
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
        ms.clear_cache()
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
            for position, _reopened in enumerate(other.project.runs):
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
            self.note(f"saved and reopened: identical sheets ({found} analyses)")
            other.open_sheet(("graph", 0))
            self.shot(other, "reopened-graph")
        finally:
            other.project.dirty = False
            other.close()
            other.deleteLater()
            self.app.processEvents()

    def report(self):
        screen = self.app.primaryScreen()
        geometry = screen.availableGeometry() if screen else QRect()
        lines = [f"Trama Qt · Subgroup meta-analysis smoke · PySide6 {PYSIDE_VERSION} · platform "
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
    smoke = MetaSubgroupsSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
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
        print("Usage: python -m trama_qt.meta_subgroups_smoke FOLDER [--dark] [--size 1024x768]")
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
        folder = Path(folders[0])
        folder.mkdir(parents=True, exist_ok=True)
        status = run(folder, dark=dark, size=size)
        print(status)
        return 0 if status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
