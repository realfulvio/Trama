"""Principal coordinates and PERMDISP on the real Qt window:
``python -m trama_qt.pcoa_smoke FOLDER [--dark] [--size 1024x768]``, or from the portable
``Trama.exe --smoke FOLDER --only qt-pcoa [--theme dark] [--size 1024x768]``.

Conventions of ``python -m trama_qt --smoke``: the real screen, preferences in a temporary folder, synthetic data
only, English then Italian. In each language the window gets the delivered worksheets (euclidea, bray, rango-uno,
bray-negativo, bray-zeri, singolo, piatto) and two more: equal distances to the centroid inside every group (residuo)
and two rows with the same identifier (doppi). It opens the command from the Analyze menu, has the test without a group
refused in the dialog before any distance is computed, records both pages, checks Tab, F1 and Enter, then runs the
five delivered cases with seed 147 and 999 permutations. The result sheets of the window go through the delivered
verifier (``--vista finestra``); in the first language the sheets of the first case are also exported as CSV and
read back.

Then: the same seed reproduces p, another seed reuses the coordinates (zero decompositions); every shown digit of F
and p; both linked graphs, a point selected and its worksheet row opened, also after the worksheet is reordered and
with duplicate identifiers; the axes, centroids and segments changed from the graph with zero decompositions and zero
permutations; the single-axis graph; the graphs exported as PNG, SVG and PDF; the refusals (negative and all-zero
rows for Bray–Curtis, a group with one case) and the ordination of that sheet without the test; rank zero; residual
variance zero; a value excluded and the exclusion undone and redone; the project saved and reopened with identical
sheets, recipes and graph options; 50,000 rows × 8 variables in 5 groups with 999 permutations.

Writes into FOLDER: ``<lang>-*.png``; in the first language also the exported CSV, PNG, SVG and PDF files,
``risultato-finestra.tsv`` and ``pcoa-permdisp.alab``; ``report.txt`` and ``status.txt``. Exit code 0 on PASS.
"""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import traceback
from unittest import mock

import numpy as np
import pandas as pd
from PySide6 import __version__ as PYSIDE_VERSION
from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtWidgets import QDialog, QFileDialog

from analisi import pcoa as engine
from analisi import pcoa_plot as plot

from .smoke import LANGUAGES, Smoke

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tests" / "data" / "pcoa"
DELIVERED = ("euclidea", "bray", "rango-uno", "bray-negativo", "bray-zeri", "singolo", "piatto")
SEED = 147
BIG_ROWS = 50_000
BIG_VARIABLES = 8


def _module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _choose(box, value):
    index = box.findData(value)
    if index < 0:
        raise ValueError(f"{box.objectName()}: no item {value!r}")
    box.setCurrentIndex(index)


def fill(dialog, options):
    """A recipe through the widgets of the editor."""
    editor = dialog.pcoa
    if engine.VARIABLES in options:
        editor.variables.set_values(list(options[engine.VARIABLES]))
    for name, box in editor.columns.items():
        if name in options:
            _choose(box, options[name] or "")
    if engine.DISTANCE in options:
        _choose(editor.distance, options[engine.DISTANCE])
    for name, box in editor.checks.items():
        if name in options:
            box.setChecked(bool(options[name]))
    for name, box in editor.combos.items():
        if name in options:
            _choose(box, options[name])
    if engine.PAIRS in options:
        _choose(editor.pairs, options[engine.PAIRS])
    if options.get(engine.REFERENCE):
        _choose(editor.reference, options[engine.REFERENCE])
    for name, (_caption, edit) in editor.typed.items():
        if name in options:
            edit.setText(str(options[name]))


def fill_graph(dialog, options):
    editor = dialog.pcoa
    for name, box in editor.boxes.items():
        if name in options and box.isEnabled():
            _choose(box, options[name])
    for name, box in editor.flags.items():
        if name in options:
            box.setChecked(bool(options[name]))


def extra_frames():
    """residuo: every distance to the centroid equals the others of its group; doppi: two rows named r01."""
    residuo = pd.DataFrame({"ID": [f"q{row}" for row in range(1, 7)], "Gruppo": list("AABBCC"),
                            "X": [0., 2., 10., 14., 20., 20.], "Y": [0., 0., 0., 0., 5., 11.], "Z": [1.] * 6})
    doppi = pd.read_csv(DATA / "dati" / "euclidea.csv")
    doppi.loc[1, "ID"] = "r01"
    return {"residuo": residuo, "doppi": doppi}


def big_frame(rows=BIG_ROWS, variables=BIG_VARIABLES, groups=5):
    rng = np.random.default_rng(20261209)
    labels = np.array([f"G{index + 1}" for index in range(groups)])[np.arange(rows) % groups]
    shift = (np.arange(rows) % groups)[:, None] * .25
    spread = 1 + (np.arange(rows) % groups)[:, None] * .1
    values = rng.normal(0, 1, size=(rows, variables)) * spread + shift
    frame = pd.DataFrame(values.round(6), columns=[f"V{index + 1}" for index in range(variables)])
    frame.insert(0, "Gruppo", labels)
    frame.insert(0, "ID", [f"n{row:05d}" for row in range(1, rows + 1)])
    return frame


class PcoaSmoke(Smoke):
    def __init__(self, folder, dark=False, size=None):
        super().__init__(folder)
        self.dark = dark
        self.size = size
        self.saved = None
        self.reference = None
        self.adapter = _module("pcoa_adapter_smoke", ROOT / "tests" / "pcoa_adapter.py")
        self.verifier = _module("pcoa_verifier_smoke", DATA / "verifica.py")

    def note(self, text):
        self.notes.append(f"[{self.language}] {text}")

    def expect(self, condition, text):
        if not condition:
            self.problem(text)
        return bool(condition)

    def wait(self, window=None, timeout=600):
        window = window or self.window
        end = time.monotonic() + timeout
        while window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(.01)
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

    def index_of(self, run):
        return next(position for position, item in enumerate(self.window.project.runs) if item is run)

    def current(self, run):
        return next(item for item in self.window.project.runs if item.uid == run.uid)

    def graphs_of(self, run):
        """The linked graphs of an analysis: ordination first, then dispersion (None when absent)."""
        found = {child.method: child for child in self.window.project.runs
                 if getattr(child, "source", None) is not None and child.source.analysis_id == run.uid}
        return [found.get(method) for method in plot.METHODS]

    def selected_rows(self):
        return sorted({index.row() for index in self.window.sheet.selectionModel().selectedRows()})

    # -- the dialog ----------------------------------------------------------------------------------------------
    def first_dialog(self, dialog):
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication
        from .shortcuts_dialog import ShortcutsDialog
        editor = dialog.pcoa
        proposal = dialog.options()
        self.expect(proposal.get(engine.VARIABLES) == ["X", "Y", "Z"] and proposal.get(engine.GROUP) == "Gruppo"
                    and proposal.get(engine.ID) == "ID" and proposal[engine.DISTANCE] == engine.EUCLIDEAN
                    and proposal[engine.TEST] is False and proposal[engine.PERMUTATIONS] == 999
                    and proposal[engine.CENTER] == engine.CENTROID,
                    f"the dialog proposed {proposal}")
        self.expect(not editor.typed[engine.SEED][1].isEnabled(), "the seed is editable with the test off")
        self.shot(dialog, "dialog-data")
        fill(dialog, {engine.GROUP: "", engine.TEST: True})
        with mock.patch.object(engine, "calculate", side_effect=AssertionError("calculated in the dialog")):
            dialog.accept()
        self.expect(dialog.result is None and self.window.job is None and dialog.error_field == engine.GROUP,
                    f"the test without a group reached the worker ({dialog.error_field})")
        self.shot(dialog, "dialog-no-group")
        self.note(f"refused in the dialog: {dialog.banner.text()}")
        fill(dialog, {engine.GROUP: "Gruppo"})
        dialog.tabs.setCurrentIndex(1)
        fill(dialog, {engine.DISTANCE: engine.BRAY})
        self.expect(f"{engine.BRAY_ROWS:,}".replace(",", "") in editor.distance_note.text().replace(",", "")
                    .replace(".", "").replace(" ", "").replace(" ", ""),
                    f"the Bray–Curtis note does not state the row limit: {editor.distance_note.text()!r}")
        self.shot(dialog, "dialog-bray")
        fill(dialog, {engine.DISTANCE: engine.EUCLIDEAN, engine.SEED: SEED})
        self.expect(editor.typed[engine.SEED][1].isEnabled() and editor.checks[engine.BIAS].isEnabled()
                    and editor.combos[engine.CENTER].isEnabled(),
                    "the test fields stay disabled with the test on")
        self.shot(dialog, "dialog-options")
        fill(dialog, {engine.CENTER: engine.MEDIAN})
        self.shot(dialog, "dialog-median")
        fill(dialog, {engine.CENTER: engine.CENTROID})
        dialog.tabs.setCurrentIndex(0)
        editor.columns[engine.ID].setFocus()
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
        dialog.tabs.setCurrentIndex(1)
        seed = editor.typed[engine.SEED][1]
        seed.setFocus()
        QTest.keyClick(seed, Qt.Key.Key_Return)
        self.expect(dialog.result is not None, f"Enter did not run the analysis: {dialog.banner.text()!r}")
        return dialog.result is not None

    def analyse(self, sheet, options, refused=None):
        window = self.window
        window.open_sheet(("data", sheet))
        outcome = {}

        def script(dialog):
            fill(dialog, options)
            dialog.accept()
            outcome["field"], outcome["text"] = dialog.error_field, dialog.banner.text()
            if refused is not None:
                self.shot(dialog, f"dialog-refused-{sheet}")
            return refused is None

        before = len(window.project.runs)
        self.ask(window.actions["pcoa"].trigger, script)
        self.wait()
        if refused is not None:
            self.expect(outcome.get("field") == refused and len(window.project.runs) == before,
                        f"{sheet}: not refused on {refused}: {outcome}")
            self.note(f"{sheet} refused in the dialog: {outcome.get('text')}")
            return None
        run = next(item for item in reversed(window.project.runs) if item.method == engine.METHOD)
        self.expect(run.calculation_error is None and run.result is not None,
                    f"{sheet} not calculated: {run.calculation_error}")
        return run

    def recipe(self, case, **changes):
        options = {**self.adapter.recipe(case, seed=SEED, permutations=999), **changes}
        options.setdefault(engine.BIAS, False)
        return options

    def spatial_medians(self):
        case = DATA / "mediana"
        window = self.window
        window.project.add_tables({name: pd.read_csv(case / f"{name}.csv") for name in ("mediana", "lingoes")})
        options = {engine.VARIABLES: ["X", "Y"], engine.GROUP: "Gruppo", engine.ID: "ID",
                   engine.DISTANCE: engine.EUCLIDEAN, engine.CENTER: engine.MEDIAN, engine.TEST: True,
                   engine.BIAS: False, engine.PERMUTATIONS: 99, engine.SEED: 1}
        plain = self.analyse("mediana", options)
        corrected = self.analyse("mediana", {**options, engine.BIAS: True})
        exact = self.analyse("mediana", {**options, engine.BLOCK: "Blocco", engine.SCHEME: engine.CONDITIONAL,
                                         engine.P_METHOD: engine.EXACT})
        bray = self.analyse("lingoes", {**options, engine.VARIABLES: ["X", "Y", "Z"], engine.DISTANCE: engine.BRAY})
        runs = (plain, corrected, exact, bray)
        for run in runs:
            self.expect(run.options.get(engine.CENTER) == engine.MEDIAN, "The selected centre was lost")
        payload = self.adapter.median_contract(*(run.result.tables for run in runs))
        target = self.folder / f"median-{self.language}.json"
        target.write_text(json.dumps(payload, allow_nan=False, indent=2), encoding="utf-8")
        verifier = _module("median_verifier", case / "verifica.py")
        verifier.compare(json.loads((case / "atteso.json").read_text(encoding="utf-8")), payload, "window",
                         **json.loads((case / "tolleranze.json").read_text(encoding="utf-8")))
        self.note(f"Spatial median verified: {payload['euclidean']['blocked_exact']}, "
                  f"Lingoes F={payload['lingoes']['f']}")
        window.open_sheet(("result", self.index_of(bray)))
        window.result_tabs.setCurrentIndex(list(bray.result.tables).index(engine.CENTERS_SHEET))
        self.shot(window, "median-coordinates")
        graph = self.graphs_of(bray)[0]
        window.open_sheet(("graph", self.index_of(graph)))
        self.wait()
        self.shot(window, "median-projection")
        figure = self.current(graph).result.figure
        figure.canvas.draw()
        label = figure.axes[0].yaxis.label
        bounds = label.get_window_extent(figure.canvas.get_renderer())
        self.expect(figure.bbox.contains(*bounds.p0) and figure.bbox.contains(*bounds.p1),
                    f"Inertia label outside the graph: {bounds.extents} in {figure.bbox.extents}")

    def blocked_comparisons(self):
        case = DATA / "blocchi"
        expected = json.loads((case / "atteso.json").read_text(encoding="utf-8"))
        window = self.window
        window.project.add_tables({"blocchi": pd.read_csv(case / "dati" / "blocchi.csv")})
        run = self.analyse("blocchi", {engine.VARIABLES: ["X", "Y"], engine.GROUP: "Gruppo",
                                       engine.BLOCK: "Blocco", engine.DISTANCE: engine.EUCLIDEAN,
                                       engine.TEST: True, engine.BIAS: False, engine.SCHEME: engine.CONDITIONAL,
                                       engine.P_METHOD: engine.EXACT, engine.PAIRS: engine.PAIRS_ALL})
        assert run.options[engine.BLOCK] == "Blocco" and run.options[engine.P_METHOD] == engine.EXACT
        tables = run.result.tables
        summary = tables[engine.SUMMARY].iloc[0]
        omnibus = expected["omnibus"]
        np.testing.assert_allclose([summary["F"], summary["p"]], [omnibus["f"], omnibus["p"]],
                                   rtol=1e-10, atol=1e-12)
        assert summary["Extreme permutations"] == omnibus["extreme"]
        assert summary["Permutations"] == omnibus["assignments"]
        pairs = tables[engine.PAIRS_SHEET]
        assert list(zip(pairs["Group A"], pairs["Group B"], strict=True)) == [
            (row["a"], row["b"]) for row in expected["pairs"]]
        np.testing.assert_allclose(pairs[["p", "Holm p"]].to_numpy(dtype=float),
                                   [[row["p"], row["p_holm"]] for row in expected["pairs"]], rtol=1e-10, atol=1e-12)
        window.open_sheet(("result", self.index_of(run)))
        window.result_tabs.setCurrentIndex(list(tables).index(engine.PAIRS_SHEET))
        self.shot(window, "blocked-pairwise")
        self.note(f"conditional PERMDISP: {omnibus['extreme']}/{omnibus['assignments']} and three Holm comparisons")

    # -- results ---------------------------------------------------------------------------------------------------
    def exported(self, run, sheet, stem):
        window = self.window
        window.open_sheet(("result", self.index_of(run)))
        window.result_tabs.setCurrentIndex(list(run.result.tables).index(sheet))
        path = self.folder / f"{stem}.csv"
        self.save_as(window.export, path)
        return pd.read_csv(path, dtype=object, keep_default_na=False)

    def verify(self, runs, first):
        """The window sheets of the five cases through the delivered verifier (window view)."""
        found = {}
        for case, run in runs.items():
            found.update(self.adapter.candidate(case, run.result.tables))
        path = self.folder / ("risultato-finestra.tsv" if first else f"{self.language}-risultato-finestra.tsv")
        self.adapter.write(found, path)
        printed = io.StringIO()
        try:
            with contextlib.redirect_stdout(printed), mock.patch.object(sys, "argv",
                                                                        ["verifica.py", str(path), "--vista",
                                                                         "finestra"]):
                self.verifier.main()
        except SystemExit as error:
            self.problem(f"verifier on the window sheets: {error}")
        else:
            self.note(f"verifier on the window sheets: {printed.getvalue().strip()}")
        if first:
            run = runs["euclidea"]
            names = [name for name in engine.SHEETS if name in run.result.tables]
            stems = {name: f"euclidea-{position + 1}" for position, name in enumerate(names)}
            exported = {name: self.exported(run, name, stems[name]) for name in names}
            again = self.adapter.candidate("euclidea", exported)
            shown = self.adapter.candidate("euclidea", run.result.tables)
            differing = [key for key, value in shown.items()
                         if (value is None) != (again.get(key) is None)
                         or (value is not None and not np.isclose(value, again[key], rtol=1e-15, atol=0))]
            self.expect(not differing, f"exported CSV differs from the window: {differing[:5]}")
            self.note(f"{len(names)} sheets of euclidea exported as CSV: {len(shown)} values identical")

    def digits(self, run):
        """F, p and the sums of squares are shown with every stored digit."""
        window = self.window
        window.open_sheet(("result", self.index_of(run)))
        tables = run.result.tables
        window.result_tabs.setCurrentIndex(list(tables).index(engine.TABLE))
        model = window.result_tabs.currentWidget().model()
        frame = tables[engine.TABLE]
        checked = 0
        for row in range(len(frame)):
            for name in ("Sum of squares", "Mean square", "F", "p"):
                value = frame[name].iloc[row]
                if value is None or not np.isfinite(float(value)):
                    continue
                value = float(value)
                shown = model.display_text(row, list(frame.columns).index(name) + 1).replace(",", ".")
                checked += 1
                self.expect(shown in (repr(value), str(int(value)) if value.is_integer() else ""),
                            f"{name} row {row + 1} shown as {shown!r}, stored {value!r}")
        return checked

    # -- graphs ----------------------------------------------------------------------------------------------------
    def change_graph(self, graph, options):
        window = self.window
        window.open_sheet(("graph", self.index_of(graph)))
        self.wait()
        self.ask(window.change_parameters, lambda dialog: (fill_graph(dialog, options), dialog.accept(),
                                                           dialog.result is not None)[-1])
        self.wait()
        return self.current(graph)

    def graphs(self, run, first):
        """Both linked graphs: a point selected and its row opened; axes, centroids and segments as presentation."""
        window = self.window
        ordination, dispersion = self.graphs_of(run)
        self.expect(ordination is not None and dispersion is not None, "the two linked graphs are missing")
        for graph, name in ((ordination, "ordination"), (dispersion, "dispersion")):
            window.open_sheet(("graph", self.index_of(graph)))
            self.wait()
            graph = self.current(graph)
            self.expect(graph.result is not None and graph.result.figure is not None, f"{name}: no figure")
            self.shot(window, f"graph-{name}")
            if first:
                for suffix in ("png", "svg", "pdf"):
                    self.save_as(window.export, self.folder / f"{name}.{suffix}")
                svg = (self.folder / f"{name}.svg").read_text(encoding="utf-8")
                self.expect(plot.GID_SELECTED not in svg, f"{name}.svg: the selection ring is exported")
                self.expect(f"{plot.GID_POINTS}-1" in svg, f"{name}.svg: no point group")
                self.expect((self.folder / f"{name}.pdf").read_bytes().startswith(b"%PDF"), f"{name}.pdf is no PDF")
            meta = getattr(graph.result.figure, plot.ATTR_DATA)
            target = [str(value) for value in meta["names"]].index("r05")
            page = window.page
            page.pcoa_select(target)
            self.expect("r05" in page.pcoa_banner.text(), f"{name}: the banner does not name r05")
            if name == "ordination":
                self.shot(window, "graph-selected")
            page.pcoa_show_rows()
            self.app.processEvents()
            rows = self.selected_rows()
            self.expect(rows == [4], f"{name}: r05 selected rows {rows}")
        self.shot(window, "graph-rows")
        if first:
            from analisi.presentation import Layout
            layout = Layout("PCoA", 1, [self.current(ordination).reference, self.current(dispersion).reference])
            window.project.layouts.append(layout)
            for suffix in ("png", "svg", "pdf"):
                window.project.export_layout(layout, self.folder / f"layout.{suffix}")
            layout_svg = (self.folder / "layout.svg").read_text(encoding="utf-8")
            self.expect((self.folder / "layout.pdf").read_bytes().startswith(b"%PDF")
                        and f"{plot.GID_CENTROIDS}-1" in layout_svg and f"{plot.GID_MEAN}-1" in layout_svg,
                        "the layout export lost the centroids or the means")
            self.expect(plot.GID_SELECTED not in layout_svg, "the selection ring is in the layout export")
            window.project.layouts.remove(layout)
            self.note("both graphs and a layout of the two exported as PNG, SVG and PDF, without the selection ring")
        # Presentation only: zero decompositions and zero permutations.
        before = dict(engine.COUNTERS)
        started = time.perf_counter()
        changed = self.change_graph(ordination, {plot.X_AXIS: 2, plot.Y_AXIS: 3, plot.CENTROIDS: False,
                                                 plot.SEGMENTS: True})
        elapsed = time.perf_counter() - started
        window.open_sheet(("graph", self.index_of(changed)))
        self.wait()
        changed = self.current(changed)
        axes = changed.result.figure.axes[0]
        self.expect(changed.options.get(plot.X_AXIS) == 2 and changed.options.get(plot.Y_AXIS) == 3
                    and changed.options.get(plot.SEGMENTS) is True and changed.options.get(plot.CENTROIDS) is False,
                    f"graph options not kept: {changed.options}")
        gids = {str(artist.get_gid()) for artist in axes.get_children()}
        self.expect(any(gid.startswith(plot.GID_SEGMENTS) for gid in gids) and not any(gid.startswith(plot.GID_CENTROIDS) for gid in gids),
                    f"segments/centroids not drawn as asked: {sorted(gid for gid in gids if gid != 'None')}")
        self.expect("3" in axes.get_ylabel() and "2" in axes.get_xlabel(), "the axis titles did not follow the axes")
        self.expect(engine.COUNTERS == before, f"changing the graph recalculated: {before} → {engine.COUNTERS}")
        self.shot(window, "graph-axes-2-3")
        self.note(f"axes 2–3, segments on, centroids off in {elapsed:.2f} s: decompositions and permutations "
                  f"unchanged ({engine.COUNTERS})")
        restored = self.change_graph(changed, {plot.X_AXIS: 1, plot.Y_AXIS: 2, plot.CENTROIDS: True,
                                               plot.SEGMENTS: False})
        self.expect(engine.COUNTERS == before, "restoring the graph recalculated")
        # Colour of a group and legend title: figure style only.
        from analisi.graph_legend import LEGEND_OPTIONS_KEY
        restored = self.current(restored)
        window.project.apply_format(restored, {**(restored.style or {}), "series": {"line:1:A": {"color": "#aa3377"}}})
        window.project.change_graph_style_option(self.current(restored), LEGEND_OPTIONS_KEY, {"title": "Gruppi"},
                                                 "Legend")
        window.show_sheet("graph", self.index_of(self.current(restored)))
        self.wait()
        styled = self.current(restored)
        line = next((artist for artist in styled.result.figure.axes[0].lines
                     if artist.get_gid() == f"{plot.GID_POINTS}-1"), None)
        from matplotlib.colors import to_hex
        self.expect(line is not None and to_hex(line.get_color()) == "#aa3377",
                    f"the group colour was not applied: {None if line is None else to_hex(line.get_color())}")
        styled.result.figure.canvas.draw()
        centroid = next((artist for artist in styled.result.figure.axes[0].lines
                         if artist.get_gid() == f"{plot.GID_CENTROIDS}-1"), None)
        legend = styled.result.figure.legends[0] if styled.result.figure.legends else None
        handle = legend.legend_handles[0] if legend is not None and legend.legend_handles else None
        self.expect(centroid is not None and to_hex(centroid.get_markerfacecolor()) == "#aa3377",
                    "the centroid of A does not follow the colour of its group")
        self.expect(handle is not None and to_hex(handle.get_color()) == "#aa3377"
                    and legend.get_title().get_text() == "Gruppi",
                    "the legend does not show the new colour or title")
        self.expect(engine.COUNTERS == before, f"colour or legend recalculated: {before} → {engine.COUNTERS}")
        self.shot(window, "graph-colour-legend")
        self.note("group colour and legend title changed from the graph style: decompositions and permutations "
                  "unchanged")
        return styled

    def single_axis(self, run):
        window = self.window
        ordination, _dispersion = self.graphs_of(run)
        window.open_sheet(("graph", self.index_of(ordination)))
        self.wait()
        ordination = self.current(ordination)
        meta = getattr(ordination.result.figure, plot.ATTR_DATA)
        self.expect(meta["axes_shown"][1] is None or meta["axes_shown"][1] == plot.OFF,
                    f"single axis: vertical axis {meta['axes_shown']}")
        self.shot(window, "graph-single-axis")
        seen = {}

        def script(dialog):
            box = dialog.pcoa.boxes[plot.Y_AXIS]
            seen["enabled"], seen["data"] = box.isEnabled(), box.currentData()
            self.shot(dialog, "dialog-graph-single-axis")
            return False

        self.ask(window.change_parameters, script)
        self.expect(seen == {"enabled": False, "data": plot.OFF}, f"single axis: the vertical selector is {seen}")

    # -- worksheet -------------------------------------------------------------------------------------------------
    def reorder(self, run):
        """After the worksheet is reordered, a point still opens its own row (identity, not place)."""
        window = self.window
        window.open_sheet(("data", "euclidea"))
        window.sheet.select_block(7, 0, 7, 4, current_row=7, current_col=0)
        window.move_rows(7, 8, 0)  # r08 to the top
        self.wait()
        frame = window.project.tables["euclidea"].raw
        self.expect(frame["ID"].iloc[0] == "r08", "the row did not move")
        ordination, _dispersion = self.graphs_of(run)
        for label in ("r08", "r01"):
            window.open_sheet(("graph", self.index_of(ordination)))
            self.wait()
            graph = self.current(ordination)
            meta = getattr(graph.result.figure, plot.ATTR_DATA)
            window.page.pcoa_select([str(value) for value in meta["names"]].index(label))
            window.page.pcoa_show_rows()
            self.app.processEvents()
            rows = self.selected_rows()
            self.expect(len(rows) == 1 and window.project.tables["euclidea"].raw["ID"].iloc[rows[0]] == label,
                        f"after the reorder {label} selected rows {rows}")
        self.shot(window, "reordered-rows")
        window.undo()
        self.wait()
        self.expect(window.project.tables["euclidea"].raw["ID"].iloc[0] == "r01", "undo did not restore the order")
        self.note("after a reorder the points open their own rows; undo restored the order")

    def duplicates(self):
        run = self.analyse("doppi", {engine.VARIABLES: ["X", "Y", "Z"], engine.GROUP: "Gruppo", engine.ID: "ID",
                                     engine.TEST: False, engine.DISTANCE: engine.EUCLIDEAN})
        window = self.window
        ordination, dispersion = self.graphs_of(run)
        self.expect(dispersion is None, "a dispersion graph without the test")
        rows = []
        window.open_sheet(("graph", self.index_of(ordination)))
        self.wait()
        meta = getattr(self.current(ordination).result.figure, plot.ATTR_DATA)
        for index in [position for position, name in enumerate(meta["names"]) if str(name) == "r01"]:
            window.open_sheet(("graph", self.index_of(ordination)))
            window.page.pcoa_select(index)
            window.page.pcoa_show_rows()
            self.app.processEvents()
            rows.append(tuple(self.selected_rows()))
        self.expect(rows == [(0,), (1,)], f"the two r01 opened rows {rows}")
        self.note("two rows named r01: each point opens its own worksheet row")

    def edits(self, run):
        """A value excluded recalculates once with one more omitted row; undo and redo."""
        window = self.window
        summary = lambda: self.current(run).result.tables[engine.SUMMARY].iloc[0]  # noqa: E731
        before = summary()
        window.open_sheet(("data", "euclidea"))
        window.sheet.setCurrentIndex(window.sheet.model().index(0, 2))
        analyses = sum(1 for item in window.project.runs if item.method == engine.METHOD and item.title == run.title)
        with mock.patch.object(engine, "calculate", wraps=engine.calculate) as traced:
            window.toggle_exclusion()
            self.wait()
            self.expect(traced.call_count == analyses,
                        f"an exclusion calculated {traced.call_count} times for {analyses} analyses of the sheet")
        after = summary()
        self.expect(int(after["N"]) == int(before["N"]) - 1 and int(after["Omitted rows"]) == 2,
                    f"after excluding r01/X: N {after['N']}, omitted {after['Omitted rows']}")
        omitted = self.current(run).result.tables[engine.OMITTED_SHEET]
        self.expect("r01" in omitted["Row identifier"].astype(str).tolist(), "r01 is not among the omitted rows")
        window.undo()
        self.wait()
        self.expect(float(summary()["F"]) == float(before["F"]), "undo did not restore F")
        window.undo(redo=True)
        self.wait()
        self.expect(int(summary()["N"]) == int(before["N"]) - 1, "redo did not exclude again")
        window.undo()
        self.wait()
        self.expect(float(summary()["p"]) == float(before["p"]), "undo did not restore p")
        self.note(f"a value excluded: each of the {analyses} analyses of the sheet recalculated once, r01 among the "
                  f"omitted rows; undo, redo, undo")

    def edges(self):
        euclid = {engine.VARIABLES: ["X", "Y", "Z"], engine.GROUP: "Gruppo", engine.ID: "ID",
                  engine.PERMUTATIONS: 999, engine.SEED: SEED, engine.BIAS: False}
        self.analyse("bray-negativo", {**euclid, engine.DISTANCE: engine.BRAY, engine.TEST: True},
                     refused=engine.DISTANCE)
        self.analyse("bray-zeri", {**euclid, engine.DISTANCE: engine.BRAY, engine.TEST: True},
                     refused=engine.DISTANCE)
        self.analyse("singolo", {**euclid, engine.DISTANCE: engine.EUCLIDEAN, engine.TEST: True},
                     refused=engine.GROUP)
        alone = self.analyse("singolo", {**euclid, engine.DISTANCE: engine.EUCLIDEAN, engine.TEST: False})
        if alone is not None:
            ordination, dispersion = self.graphs_of(alone)
            self.expect(ordination is not None and dispersion is None, "singolo: graphs without the test")
            self.expect(engine.DISTANCES_SHEET not in alone.result.tables
                        or alone.result.tables[engine.DISTANCES_SHEET].empty,
                        "singolo: distances to the centroids without the test")
        flat = self.analyse("piatto", {**euclid, engine.DISTANCE: engine.EUCLIDEAN, engine.TEST: True})
        window = self.window
        if flat is not None:
            status = str(flat.result.tables[engine.SUMMARY]["Status"].iloc[0])
            self.expect(status == engine.RANK_ZERO, f"piatto: status {status!r}")
            ordination, _dispersion = self.graphs_of(flat)
            window.open_sheet(("graph", self.index_of(ordination)))
            self.wait()
            ordination = self.current(ordination)
            self.expect(ordination.result is None or ordination.result.figure is None
                        or ordination.calculation_error is not None, "piatto: an ordination graph was drawn")
            self.shot(window, "edge-rank-zero")
            window.open_sheet(("result", self.index_of(flat)))
            self.shot(window, "edge-rank-zero-summary")
        residual = self.analyse("residuo", {**euclid, engine.DISTANCE: engine.EUCLIDEAN, engine.TEST: True})
        if residual is not None:
            summary = residual.result.tables[engine.SUMMARY].iloc[0]
            self.expect(pd.isna(summary["F"]) and pd.isna(summary["p"])
                        and str(summary["Status"]) == engine.RESIDUAL_ZERO,
                        f"residuo: F {summary['F']}, p {summary['p']}, status {summary['Status']!r}")
            self.expect(engine.RESIDUAL_ZERO in (residual.result.notices or ()), "residuo: no notice")
            window.open_sheet(("result", self.index_of(residual)))
            window.result_tabs.setCurrentIndex(list(residual.result.tables).index(engine.TABLE))
            self.shot(window, "edge-residual-zero")
        self.note("Bray–Curtis negative values and two all-zero rows refused in the dialog; a group with one case "
                  "refused for the test and ordinated without it; rank zero diagnosed with no graph; residual "
                  "variance zero leaves F and p blank with its reason")

    def reproduce(self, run):
        """The same seed gives the same p; another seed reuses the coordinates."""
        before = dict(engine.COUNTERS)
        again = self.analyse("euclidea", dict(run.options))
        self.expect(float(again.result.tables[engine.SUMMARY]["p"].iloc[0])
                    == float(run.result.tables[engine.SUMMARY]["p"].iloc[0]), "the same seed gave another p")
        middle = dict(engine.COUNTERS)
        other = self.analyse("euclidea", {**run.options, engine.SEED: SEED + 1})
        after = dict(engine.COUNTERS)
        self.expect(after["decompositions"] == middle["decompositions"],
                    f"another seed decomposed again: {middle} → {after}")
        self.expect(after["permutations"] - middle["permutations"] == 999,
                    f"another seed ran {after['permutations'] - middle['permutations']} permutations")
        self.note(f"seed {SEED} twice: same p = {float(again.result.tables[engine.SUMMARY]['p'].iloc[0])!r}; seed "
                  f"{SEED + 1}: p = {float(other.result.tables[engine.SUMMARY]['p'].iloc[0])!r}; "
                  f"{after['decompositions'] - before['decompositions']} decompositions for both")

    def big(self):
        window = self.window
        window.project.add_tables({"grande": big_frame()})  # after the save: the project file stays small
        options = {engine.VARIABLES: [f"V{index + 1}" for index in range(BIG_VARIABLES)], engine.GROUP: "Gruppo",
                   engine.ID: "ID", engine.DISTANCE: engine.EUCLIDEAN, engine.TEST: True, engine.PERMUTATIONS: 999,
                   engine.SEED: SEED, engine.BIAS: False}
        started = time.perf_counter()
        run = self.analyse("grande", options)
        total = time.perf_counter() - started
        times = []
        for graph in self.graphs_of(run):
            started = time.perf_counter()
            window.open_sheet(("graph", self.index_of(graph)))
            self.wait()
            self.app.processEvents()
            times.append(time.perf_counter() - started)
        self.shot(window, "big-dispersion")
        summary = run.result.tables[engine.SUMMARY].iloc[0]
        self.note(f"{BIG_ROWS:,} rows × {BIG_VARIABLES} variables, 5 groups, 999 permutations: dialog + calculation "
                  f"{total:.2f} s (F = {float(summary['F'])!r}, p = {float(summary['p'])!r}), ordination graph {times[0]:.2f} s, "
                  f"dispersion graph {times[1]:.2f} s")

    def cancel_blocked(self):
        from PySide6.QtTest import QTest

        window = self.window
        frame = big_frame(rows=20000, variables=4)
        frame["Blocco"] = [f"B{row // 20}" for row in range(len(frame))]
        sheet = "annullamento_blocchi"
        window.project.add_tables({sheet: frame})
        window.open_sheet(("data", sheet))
        options = {engine.VARIABLES: ["V1", "V2", "V3", "V4"], engine.GROUP: "Gruppo", engine.BLOCK: "Blocco",
                   engine.DISTANCE: engine.EUCLIDEAN, engine.TEST: True, engine.BIAS: False,
                   engine.SCHEME: engine.CONDITIONAL, engine.P_METHOD: engine.MONTE_CARLO,
                   engine.PERMUTATIONS: 9999, engine.SEED: SEED, engine.PAIRS: engine.PAIRS_NONE}
        confirmed = [(run.uid, run.result) for run in window.project.runs]

        def script(dialog):
            fill(dialog, options)
            dialog.accept()
            return dialog.result is not None

        self.ask(window.actions["pcoa"].trigger, script)
        job = window.job
        assert job is not None and job.control is not None, "conditional test did not start"
        deadline = time.monotonic() + 20
        while not job.future.done() and job.control.progress()[0] <= 1000:
            assert time.monotonic() < deadline, "conditional permutations did not report progress"
            self.app.processEvents()
            time.sleep(.015)
        stage, total = job.control.progress()
        assert 1000 < stage < total and not job.future.done(), (stage, total)
        assert window.cancel_button.isVisible() and window.cancel_button.isEnabled(), "Cancel is unavailable"
        self.shot(window, "blocked-running")
        clicked = time.perf_counter()
        QTest.mouseClick(window.cancel_button, Qt.MouseButton.LeftButton)
        assert job.control.cancel.is_set(), "Cancel did not reach the running job"
        self.wait(timeout=15)
        assert window.job is None and not window.cancel_button.isVisible()
        assert [(run.uid, id(run.result)) for run in window.project.runs] == [
            (uid, id(result)) for uid, result in confirmed], "cancellation changed confirmed project results"
        assert not window.project.tables[sheet].analyses, "cancellation saved a recipe"
        self.note(f"conditional PERMDISP cancelled during permutations: {time.perf_counter() - clicked:.3f} s, "
                  "no result published")

    # -- languages -------------------------------------------------------------------------------------------------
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
            window.project.add_tables({**{name: self.adapter.frame(name) for name in DELIVERED}, **extra_frames()})
            window.project.dirty = False
            window.open_sheet(("data", "euclidea"))
            self.ask(window.actions["pcoa"].trigger, self.first_dialog)
            self.wait()
            euclid = next(item for item in reversed(window.project.runs) if item.method == engine.METHOD)
            self.expect(euclid.calculation_error is None and euclid.options.get(engine.SEED) == SEED,
                        f"not calculated: {euclid.calculation_error}")
            runs = {"euclidea": euclid}
            for case in ("euclidea_standardizzata", "euclidea_corretta_n", "bray_lingoes", "rango_uno"):
                sheet = self.adapter.CASES[case][0]
                runs[case] = self.analyse(sheet, self.recipe(case))
            self.verify(runs, first)
            shown = sum(self.digits(run) for run in runs.values())
            self.note(f"{shown} values of the PERMDISP tables shown with every stored digit")
            tables = euclid.result.tables
            without_pairs = [name for name in engine.SHEETS
                             if name not in (engine.PAIRS_SHEET, engine.CENTERS_SHEET)]
            self.expect(list(tables) == without_pairs, f"sheets {list(tables)}")
            window.open_sheet(("result", self.index_of(euclid)))
            for position, _name in enumerate(tables):
                window.result_tabs.setCurrentIndex(position)
                self.shot(window, f"euclidea-page-{position + 1}")
            window.open_sheet(("result", self.index_of(runs["bray_lingoes"])))
            self.shot(window, "bray-summary")
            self.graphs(euclid, first)
            self.single_axis(runs["rango_uno"])
            self.blocked_comparisons()
            self.spatial_medians()
            if first:
                ordination = self.graphs_of(euclid)[0]
                self.change_graph(ordination, {plot.X_AXIS: 1, plot.Y_AXIS: 3, plot.SEGMENTS: True})
                self.reference = {self._identity(run): {name: frame.copy() for name, frame in run.result.tables.items()}
                                  for run in window.project.runs if run.method == engine.METHOD}
                self.graph_options = [dict(run.options) for run in window.project.runs
                                      if run.method == plot.ORDINATION_METHOD]
                self.saved = self.folder / "pcoa-permdisp.alab"
                window.project.save(self.saved)
                self.reopen()
                self.change_graph(self.graphs_of(euclid)[0], {plot.X_AXIS: 1, plot.Y_AXIS: 2, plot.SEGMENTS: False})
            self.reorder(euclid)
            self.duplicates()
            self.edits(euclid)
            self.edges()
            self.reproduce(euclid)  # last: two more analyses of euclidea
            self.big()
            self.cancel_blocked()
        except Exception:  # noqa: BLE001 - the report must say what broke, then the next language runs.
            self.problem("stopped:\n" + traceback.format_exc())
        finally:
            window.project.dirty = False
            window.close()
            window.deleteLater()
            self.app.processEvents()

    @staticmethod
    def _identity(run):
        return run.title, json.dumps(run.options, sort_keys=True, default=str)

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
            self.expect(len(other.project.runs) == len(self.window.project.runs),
                        f"reopened {len(other.project.runs)} sheets of {len(self.window.project.runs)}")
            found = 0
            graphs = []
            for position, reopened in enumerate(other.project.runs):
                other.open_sheet(("graph" if reopened.method in plot.METHODS else "result", position))
                self.wait(other)
                reopened = other.project.runs[position]
                if reopened.method == plot.ORDINATION_METHOD:
                    graphs.append(dict(reopened.options))
                reference = self.reference.get(self._identity(reopened))
                if reference is None:
                    continue
                found += 1
                for name, frame in reference.items():
                    try:
                        pd.testing.assert_frame_equal(reopened.result.tables[name], frame, obj=name, check_exact=True)
                    except AssertionError as error:
                        self.problem(f"reopened run {position + 1} {name} differs: {error}")
            self.expect(found == len(self.reference), f"{found} analyses reopened with the same recipe")
            self.expect(graphs == self.graph_options, f"graph options {graphs} after reopening, saved {self.graph_options}")
            self.note(f"reopened and recalculated in {time.perf_counter() - started:.2f} s: identical sheets (also p "
                      f"with seed {SEED} and 999 permutations), recipes and graph options (axes 1–3, segments)")
            graph = next(position for position, run in enumerate(other.project.runs)
                         if run.method == plot.ORDINATION_METHOD)
            other.open_sheet(("graph", graph))
            self.wait(other)
            self.shot(other, "reopened-graph")
        finally:
            other.project.dirty = False
            other.close()
            other.deleteLater()
            self.app.processEvents()

    def report(self):
        screen = self.app.primaryScreen()
        geometry = screen.availableGeometry() if screen else QRect()
        lines = [f"Trama Qt · PCoA and PERMDISP smoke · PySide6 {PYSIDE_VERSION} · platform "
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
    smoke = PcoaSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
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
        print("Usage: python -m trama_qt.pcoa_smoke FOLDER [--dark] [--size 1024x768]")
        return 2
    dark = "--dark" in argv
    with tempfile.TemporaryDirectory() as config, \
            mock.patch.dict(os.environ, {"APPDATA": config, "XDG_CONFIG_HOME": config}):
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtWidgets import QApplication
        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
        app = QApplication.instance() or QApplication([sys.argv[0]])
        app.setApplicationName("Trama")
        from . import theme
        theme.load_fonts()
        theme.apply(app, dark=dark)
        status = run(folders[0], dark=dark, size=size)
    print(f"PCoA and PERMDISP smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
