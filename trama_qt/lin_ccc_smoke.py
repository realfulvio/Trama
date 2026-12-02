"""Lin's concordance correlation coefficient on the real Qt window:
``python -m trama_qt.lin_ccc_smoke FOLDER [--dark] [--size 1024x768]``, or from the portable
``Trama.exe --smoke FOLDER --only qt-lin-ccc [--theme dark] [--size 1024x768]``.

Conventions of ``python -m trama_qt --smoke``: the real screen, preferences in a temporary folder, synthetic data
only, English then Italian. In each language it writes the delivered project ``esempio-iniziale.alab`` (worksheet
``dati``: X and six comparison columns, s06 without X) into FOLDER, opens it, picks the analysis in the catalog of
Analyze, has X = Y refused in the dialog before any worker starts, runs X against Y with the bootstrap, records the
dialog and every result page, checks the sheets against the exact values, runs the other five comparisons with the
Fisher z interval, changes the graph title (no new bootstrap), hides and shows the graph through Graph settings (no
new bootstrap), edits a cell, excludes a cell, undoes and redoes, saves and reopens the project in a new window.

Writes into FOLDER: ``<lang>-*.png``; in the first language also ``coppie.png/.svg/.pdf``, ``coppie.csv``,
``candidato.json`` and ``concordanza-lin.alab``; ``report.txt`` and ``status.txt``. Exit code 0 on PASS, 1 on FAIL.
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

from analisi import lin_ccc as lc  # noqa: E402

from .smoke import LANGUAGES, Smoke  # noqa: E402

COMPARISONS = ("Y", "affine", "opposta", "identica", "costante", "incompleta")
PROJECT = {"version": 2, "tables": [
    {"title": "dati", "columns": ["id", "X", *COMPARISONS],
     "kinds": ["text"] + ["numeric"] * 7,
     "rows": [["s01", 0.0, 1.0, 1.0, 6.0, 0.0, 4.0, 1.0], ["s02", 1.0, 1.5, 3.0, 5.0, 1.0, 4.0, None],
              ["s03", 2.0, 1.75, 5.0, 4.0, 2.0, 4.0, 2.0], ["s04", 4.0, 5.0, 9.0, 2.0, 4.0, 4.0, 4.0],
              ["s05", 6.0, 5.25, 13.0, 0.0, 6.0, 4.0, 6.0], ["s06", None, 99.0, 99.0, 99.0, 99.0, 4.0, 99.0]],
     "formulas": [], "analyses": [], "excluded": [], "table_format": "multivariable", "graph_styles": {}}],
    "layouts": []}
# atteso.json of the delivered package as correctly rounded exact values: the oracle's floating point differs in the
# last digit for r and Cb of Y and for the CCC of "opposta" (all within the 1e-10 of verifica.py).
EXPECTED = {
    "Y": dict(N=5, CCC=0.9289684990735022, r=0.9515603127202037, Cb=0.9762581379816916, bias=0.3),
    "affine": dict(N=5, CCC=0.5132743362831859, r=1.0, Cb=0.5132743362831859, bias=3.6),
    "opposta": dict(N=5, CCC=-0.9354838709677419, r=-1.0, Cb=0.9354838709677419, bias=0.8),
    "identica": dict(N=5, CCC=1.0, r=1.0, Cb=1.0, bias=0.0),
    "costante": dict(N=5, CCC=0.0, r=None, Cb=0.0, bias=1.4),
    "incompleta": dict(N=4, CCC=0.9714285714285714, r=0.9897782665572894, Cb=0.9814608021324381, bias=0.25),
}
SEED, RESAMPLES = 2026, 1999


def fill(dialog, values):
    for name, value in values.items():
        _kind, control = dialog.controls[name]
        if isinstance(control, QCheckBox):
            control.setChecked(bool(value))
        elif isinstance(control, QLineEdit):
            control.setText(str(value))
        else:
            control.setCurrentIndex(control.findData(value if value is not None else ""))


def _value(value):
    return None if pd.isna(value) else float(value)


def candidate(runs):
    """The schema of the delivered ``verifica.py``, read from the sheets Trama produced for each comparison."""
    out = {}
    for name, tables in runs.items():
        summary, methods = tables[lc.SUMMARY].iloc[0], tables[lc.METHODS_SHEET]
        out[name] = {"N": int(summary["Pairs"]), "CCC": _value(summary["CCC"]), "r": _value(summary["Pearson r"]),
                     "Cb": _value(summary["Bias correction factor Cb"]),
                     "bias": float(summary["Mean difference (Y − X)"]),
                     "mediaX": float(methods["Mean"].iloc[0]), "mediaY": float(methods["Mean"].iloc[1]),
                     "SDx": float(methods["SD (divisor N)"].iloc[0]), "SDy": float(methods["SD (divisor N)"].iloc[1])}
    return out


def matches(tables, name):
    """True when the summary of ``name`` equals the exact expected values (bias within one rounding)."""
    summary = tables[lc.SUMMARY].iloc[0]
    expected = EXPECTED[name]
    got = {"N": int(summary["Pairs"]), "CCC": _value(summary["CCC"]), "r": _value(summary["Pearson r"]),
           "Cb": _value(summary["Bias correction factor Cb"])}
    same = all(got[key] == expected[key] for key in got)
    return same and abs(float(summary["Mean difference (Y − X)"]) - expected["bias"]) < 1e-15, got


class LinSmoke(Smoke):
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
        dialog.query.setText(method_label(lc.METHOD))
        items = [dialog.methods.topLevelItem(group).child(row)
                 for group in range(dialog.methods.topLevelItemCount())
                 for row in range(dialog.methods.topLevelItem(group).childCount())]
        dialog._picked(next(item for item in items if item.data(0, Qt.ItemDataRole.UserRole) == lc.METHOD))

    def first_dialog(self, dialog):
        from PySide6.QtTest import QTest
        self.pick(dialog)
        proposal = dialog.options()
        self.expect(proposal[lc.X] == "X" and proposal[lc.Y] == "Y" and proposal[lc.ID] == "id"
                    and proposal[lc.INTERVAL] == lc.NO_INTERVAL, f"the dialog proposed {proposal}")
        self.shot(dialog, "dialog-methods")
        fill(dialog, {lc.Y: "X"})
        with mock.patch.object(lc, "estimate", side_effect=AssertionError("a calculation in the dialog")):
            dialog.accept()
        self.expect(dialog.result is None and self.window.job is None and dialog.error_field == lc.Y,
                    "X = Y reached the worker")
        self.shot(dialog, "dialog-same-column")
        self.note(f"refused in the dialog: {dialog.banner.text()}")
        fill(dialog, {lc.Y: "Y"})
        self.expect(not dialog.banner.isVisible(), "the banner stayed after the correction")
        focus = dialog.focusWidget()
        QTest.keyClick(dialog, Qt.Key.Key_Tab)
        self.expect(dialog.focusWidget() is not focus, "Tab did not move the focus")
        dialog.tabs.setCurrentIndex(1)
        fill(dialog, {lc.INTERVAL: lc.BOOTSTRAP, lc.SEED: SEED, lc.RESAMPLES: RESAMPLES})
        self.expect(not ({lc.LEVEL, lc.RESAMPLES, lc.SEED} & dialog.hidden), "the bootstrap fields are hidden")
        self.shot(dialog, "dialog-interval")
        dialog.tabs.setCurrentIndex(0)
        QTest.keyClick(dialog.controls[lc.Y][1], Qt.Key.Key_Return)  # Return confirms (default button)
        self.expect(dialog.result is not None, f"Return did not confirm: {dialog.banner.text()!r}")
        return True

    def comparison(self, name, interval=lc.FISHER):
        window = self.window
        window.open_sheet(("data", "dati"))

        def script(dialog):
            self.pick(dialog)
            fill(dialog, {lc.X: "X", lc.Y: name, lc.ID: "id"})
            dialog.tabs.setCurrentIndex(1)
            fill(dialog, {lc.INTERVAL: interval})
            dialog.accept()
            return True

        self.ask(window.actions["analyze"].trigger, script)
        self.wait()
        run = window.project.runs[-1]
        self.expect(run.calculation_error is None, f"{name} not calculated: {run.calculation_error}")
        same, got = matches(run.result.tables, name)
        self.expect(same, f"{name}: {got} instead of {EXPECTED[name]}")
        return run

    def graph_only(self, index):
        """A new title and hiding/showing the graph redraw it without drawing the resamples again."""
        window = self.window
        run = window.project.runs[index]
        before = run.result.tables[lc.SUMMARY].copy()
        with mock.patch.object(lc, "_draw", side_effect=AssertionError("a new bootstrap")) as draw:
            window.open_sheet(("graph", index))
            window.project.apply_format(run, {**(run.style or {}), "title": "Concordanza $x$"})
            window.show_sheet("graph", index)
            self.app.processEvents()
            self.expect(run.result.figure.axes[0].get_title() == "Concordanza $x$", "title not applied")
            self.shot(window, "graph-title")

            def toggle(show):
                def script(dialog):
                    fill(dialog, {lc.SHOW_GRAPH: show})
                    dialog.accept()
                    return True
                return script

            for show in (False, True):
                window.open_sheet(("result", index))
                self.ask(window.change_parameters, toggle(show))
                self.wait()
            self.expect(not draw.called, "a graph-only change drew the resamples again")
        run = window.project.runs[index]
        pd.testing.assert_frame_equal(run.result.tables[lc.SUMMARY], before, check_exact=True)
        self.note("graph title, Hide graph and Show graph: no new bootstrap, interval unchanged")

    def recalculate(self, index):
        window = self.window
        window.open_sheet(("data", "dati"))
        window.edit_cell("dati", 5, 1, "7")  # s06, X: the pair becomes complete
        self.wait()
        summary = window.project.runs[index].result.tables[lc.SUMMARY].iloc[0]
        self.expect(summary["Pairs"] == 6 and summary["Omitted rows"] == 0,
                    f"completing s06 did not add the pair: {summary.to_dict()}")
        window.open_sheet(("data", "dati"))
        window.sheet.setCurrentIndex(window.sheet.model().index(1, 2))  # s02, Y
        window.toggle_exclusion()
        self.wait()
        omitted = window.project.runs[index].result.tables.get(lc.OMITTED_SHEET)
        self.expect(omitted is not None and omitted["Source row"].tolist() == [2]
                    and omitted["Reason"].tolist() == ["Y excluded"], "an excluded Y did not omit s02")
        window.undo()
        self.wait()
        self.expect(window.project.runs[index].result.tables[lc.SUMMARY]["Pairs"].tolist() == [6],
                    "undo did not restore s02")
        window.undo(redo=True)
        self.wait()
        self.expect(window.project.runs[index].result.tables[lc.SUMMARY]["Pairs"].tolist() == [5],
                    "redo did not exclude s02 again")
        window.undo()
        self.wait()
        window.undo()
        self.wait()
        same, got = matches(window.project.runs[index].result.tables, "Y")
        self.expect(same, f"after undo the project is not as loaded: {got}")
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
            same, got = matches(tables, "Y")
            self.expect(same, f"X–Y: {got}")
            summary = tables[lc.SUMMARY].iloc[0]
            self.expect(summary["CI lower"] < summary["CCC"] < summary["CI upper"]
                        and summary["Valid resamples"] + summary["Non-estimable resamples"] == RESAMPLES,
                        f"bootstrap row {summary.to_dict()}")
            self.expect(list(tables) == [lc.SUMMARY, lc.METHODS_SHEET, lc.PAIRS_SHEET, lc.OMITTED_SHEET,
                                         lc.SETTINGS_SHEET], f"sheets {list(tables)}")
            self.expect(tables[lc.OMITTED_SHEET]["Source row"].tolist() == [6]
                        and tables[lc.OMITTED_SHEET]["Row identifier"].tolist() == ["s06"], "s06 not omitted")
            self.note(f"CCC {float(summary['CCC'])!r}, CI [{float(summary['CI lower'])!r}, "
                      f"{float(summary['CI upper'])!r}], "
                      f"valid {summary['Valid resamples']:.0f}, non-estimable {summary['Non-estimable resamples']:.0f}")
            window.open_sheet(("result", index))
            for position, name in enumerate(tables):
                window.result_tabs.setCurrentIndex(position)
                self.shot(window, f"page-{position + 1}")
                if name == lc.SUMMARY:
                    model = window.result_tabs.currentWidget().model()
                    column = list(tables[name].columns).index("CCC") + 1
                    self.expect(model.display_text(0, column) == repr(float(summary["CCC"])),
                                f"the CCC cell shows {model.display_text(0, column)!r}")
                if first and name == lc.PAIRS_SHEET:
                    self.save_as(window.export, self.folder / "coppie.csv")
                    exported = pd.read_csv(self.folder / "coppie.csv")
                    self.expect(exported["Y"].tolist() == tables[name]["Y"].tolist(), "the CSV lost digits")
            window.open_sheet(("graph", index))
            figure = window.project.runs[index].result.figure
            self.expect(figure is not None, "no graph")
            axes = figure.axes[0]
            self.expect(axes.get_xlim() == axes.get_ylim(), "the axes do not share their limits")
            self.shot(window, "graph")
            if first:
                for suffix in ("png", "svg", "pdf"):
                    self.save_as(window.export, self.folder / f"coppie.{suffix}")
                svg = (self.folder / "coppie.svg").read_text(encoding="utf-8")
                self.expect("<path" in svg and "<image" not in svg, "the SVG is not fully vector")
            self.graph_only(index)
            runs = {"Y": window.project.runs[index].result.tables}
            for name in COMPARISONS[1:]:
                runs[name] = self.comparison(name).result.tables
            if first:
                (self.folder / "candidato.json").write_text(json.dumps(candidate(runs), indent=1), encoding="utf-8")
                self.reference = [{name: frame.copy() for name, frame in run_.result.tables.items()}
                                  for run_ in window.project.runs]
            self.recalculate(index)
            if first:
                self.saved = self.folder / "concordanza-lin.alab"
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
            self.note(f"reopened in {time.perf_counter() - started:.2f} s")
            for position, reference in enumerate(self.reference):
                other.open_sheet(("result", position))  # a reopened project calculates each result on first view
                self.wait(other)
                reopened = other.project.runs[position]
                for name, frame in reference.items():
                    try:
                        pd.testing.assert_frame_equal(reopened.result.tables[name], frame, obj=name, check_exact=True)
                    except AssertionError as error:
                        self.problem(f"reopened run {position + 1} {name} differs: {error}")
            other.open_sheet(("graph", 0))
            self.wait(other)
            self.shot(other, "reopened-graph")
            other.open_sheet(("result", 0))
            other.result_tabs.setCurrentIndex(0)
            self.shot(other, "reopened-summary")
            self.note("saved project reopened in a new window with identical sheets (six comparisons)")
        finally:
            other.project.dirty = False
            other.close()
            other.deleteLater()
            self.app.processEvents()

    def report(self):
        screen = self.app.primaryScreen()
        geometry = screen.availableGeometry() if screen else QRect()
        lines = [f"Trama Qt · Lin's CCC smoke · PySide6 {PYSIDE_VERSION} · platform "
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
    smoke = LinSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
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
        print("Usage: python -m trama_qt.lin_ccc_smoke FOLDER [--dark] [--size 1024x768]")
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
    print(f"Lin's CCC smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
