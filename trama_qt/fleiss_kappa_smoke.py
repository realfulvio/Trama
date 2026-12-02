"""Fleiss' kappa on the real Qt window:
``python -m trama_qt.fleiss_kappa_smoke FOLDER [--dark] [--size 1024x768]``, or from the portable
``Trama.exe --smoke FOLDER --only qt-fleiss-kappa [--theme dark] [--size 1024x768]``.

Conventions of ``python -m trama_qt --smoke``: the real screen, preferences in a temporary folder, synthetic data
only, English then Italian. In each language it writes the delivered project ``esempio-iniziale.alab`` (worksheet
``dati``: four raters, six complete subjects and S07 without V2; worksheet ``conteggi``: the same subjects as counts)
into FOLDER, opens it, picks the analysis in the catalog of Analyze, has two rater columns refused in the dialog
before any worker starts, shows the counts format and the hint for a column ticked twice under two names, runs the
bootstrap, records the dialog and every result page, checks the sheets against the exact oracle, changes the graph
title (no new bootstrap), hides and shows the graph through Graph settings (no new bootstrap), edits a cell,
excludes a cell, undoes and redoes, repeats the analysis on the counts worksheet, saves and reopens the project.

Writes into FOLDER: ``<lang>-*.png``; in the first language also ``concordanza.png/.svg/.pdf``, ``soggetti.csv``,
``candidato.json`` and ``kappa-fleiss.alab``; ``report.txt`` and ``status.txt``. Exit code 0 on PASS, 1 on FAIL.
"""
from fractions import Fraction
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

from analisi import fleiss_kappa as fk  # noqa: E402

from .smoke import LANGUAGES, Smoke  # noqa: E402

PROJECT = {"version": 2, "tables": [
    {"title": "dati", "columns": ["ID", "V1", "V2", "V3", "V4"], "kinds": ["text"] * 5,
     "rows": [["S01", "A", "A", "A", "A"], ["S02", "A", "A", "B", "B"], ["S03", "B", "B", "B", "C $"],
              ["S04", "C $", "C $", "C $", "C $"], ["S05", "B", "C $", "C $", "B"], ["S06", "A", "B", "C $", "C $"],
              ["S07", "A", None, "B", "C $"]],
     "formulas": [], "analyses": [], "excluded": [], "table_format": "multivariable", "graph_styles": {}},
    {"title": "conteggi", "columns": ["ID", "A", "B", "C $"], "kinds": ["text", "numeric", "numeric", "numeric"],
     "rows": [["S01", 4, 0, 0], ["S02", 2, 2, 0], ["S03", 0, 3, 1], ["S04", 0, 0, 4], ["S05", 0, 2, 2],
              ["S06", 1, 1, 2]],
     "formulas": [], "analyses": [], "excluded": [], "table_format": "multivariable", "graph_styles": {}}],
    "layouts": []}
RATERS = ["V1", "V2", "V3", "V4"]
COUNTS = [[4, 0, 0], [2, 2, 0], [0, 3, 1], [0, 0, 4], [0, 2, 2], [1, 1, 2]]
OBSERVED, EXPECTED = Fraction(5, 9), Fraction(97, 288)
KAPPA = (OBSERVED - EXPECTED) / (1 - EXPECTED)
SEED, RESAMPLES = 2026, 1999


def fill(dialog, values):
    from .cochran_q_dialog import ConditionOrder
    for name, value in values.items():
        _kind, control = dialog.controls[name]
        if isinstance(control, ConditionOrder):
            control.set_values(value)
        elif isinstance(control, QCheckBox):
            control.setChecked(bool(value))
        elif isinstance(control, QLineEdit):
            control.setText(str(value))
        else:
            control.setCurrentIndex(control.findData(value if value is not None else ""))


def candidate(tables):
    """The schema of the delivered ``verifica.py``, read from the sheets Trama produced."""
    summary = tables[fk.SUMMARY].iloc[0]
    subjects = tables[fk.SUBJECT_SHEET]
    categories = tables[fk.CATEGORY_SHEET]["Category"].tolist()
    return {"n": int(summary["Subjects"]), "omitted": int(summary["Discarded subjects"]), "categories": categories,
            "counts": subjects[categories].astype(int).values.tolist(),
            "observed": float(summary["Observed agreement"]), "expected": float(summary["Expected agreement"]),
            "kappa": float(summary["Kappa"]), "subject": subjects["Agreement"].astype(float).tolist()}


class FleissSmoke(Smoke):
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
        dialog.query.setText(method_label(fk.METHOD))
        items = [dialog.methods.topLevelItem(group).child(row)
                 for group in range(dialog.methods.topLevelItemCount())
                 for row in range(dialog.methods.topLevelItem(group).childCount())]
        dialog._picked(next(item for item in items if item.data(0, Qt.ItemDataRole.UserRole) == fk.METHOD))

    def first_dialog(self, dialog):
        from PySide6.QtTest import QTest
        self.pick(dialog)
        proposal = dialog.options()
        self.expect(proposal[fk.SUBJECT] == "ID" and proposal[fk.RATERS] == RATERS
                    and proposal[fk.INPUT] == fk.BY_RATER, f"the dialog proposed {proposal}")
        self.shot(dialog, "dialog-ratings")
        fill(dialog, {fk.RATERS: ["V1", "V2"]})
        with mock.patch.object(fk, "estimate", side_effect=AssertionError("a calculation in the dialog")):
            dialog.accept()
        self.expect(dialog.result is None and self.window.job is None and dialog.error_field == fk.RATERS,
                    "two rater columns reached the worker")
        self.shot(dialog, "dialog-two-raters")
        self.note(f"refused in the dialog: {dialog.banner.text()}")
        fill(dialog, {fk.INPUT: fk.BY_COUNT})
        self.expect(fk.RATERS in dialog.hidden and fk.CATEGORIES not in dialog.hidden, "the format did not switch")
        self.shot(dialog, "dialog-counts-format")
        fill(dialog, {fk.INPUT: fk.BY_RATER, fk.RATERS: RATERS})
        self.expect(not dialog.fleiss_hint.isVisible(), "a hint is shown for four different raters")
        focus = dialog.focusWidget()
        QTest.keyClick(dialog, Qt.Key.Key_Tab)
        self.expect(dialog.focusWidget() is not focus, "Tab did not move the focus")
        dialog.tabs.setCurrentIndex(1)
        fill(dialog, {fk.INTERVAL: fk.BOOTSTRAP, fk.SEED: SEED, fk.RESAMPLES: RESAMPLES})
        self.expect(not ({fk.LEVEL, fk.RESAMPLES, fk.SEED} & dialog.hidden), "the bootstrap fields are hidden")
        self.shot(dialog, "dialog-interval")
        dialog.tabs.setCurrentIndex(0)
        dialog.accept()
        self.expect(dialog.result is not None, f"the corrected dialog was refused: {dialog.banner.text()!r}")
        return True

    def check_sheets(self, tables, omitted=1):
        summary = tables[fk.SUMMARY].iloc[0]
        self.expect(list(tables) == ([fk.SUMMARY, fk.CATEGORY_SHEET, fk.SUBJECT_SHEET]
                                     + ([fk.DISCARDED_SHEET] if omitted else []) + [fk.SETTINGS_SHEET]),
                    f"sheets {list(tables)}")
        exact = {"Observed agreement": float(OBSERVED), "Expected agreement": float(EXPECTED), "Kappa": float(KAPPA)}
        for name, value in exact.items():
            self.expect(summary[name] == value, f"{name} {summary[name]!r} instead of {value!r}")
        self.expect(tables[fk.SUBJECT_SHEET][["A", "B", "C $"]].values.tolist() == COUNTS, "subject counts differ")
        return summary

    def graph_only(self, index):
        """A new title and hiding/showing the graph redraw it without drawing the resamples again."""
        window = self.window
        run = window.project.runs[index]
        before = run.result.tables[fk.SUMMARY].copy()
        with mock.patch.object(fk, "_draw", side_effect=AssertionError("a new bootstrap")) as draw:
            window.open_sheet(("graph", index))
            window.project.apply_format(run, {**(run.style or {}), "title": "Concordanza per soggetto $x$"})
            window.show_sheet("graph", index)
            self.app.processEvents()
            self.expect(run.result.figure.axes[0].get_title() == "Concordanza per soggetto $x$", "title not applied")
            self.shot(window, "graph-title")

            def toggle(show):
                def script(dialog):
                    fill(dialog, {fk.SHOW_GRAPH: show})
                    dialog.accept()
                    return True
                return script

            for show in (False, True):
                window.open_sheet(("result", index))
                self.ask(window.change_parameters, toggle(show))
                self.wait()
            self.expect(not draw.called, "a graph-only change drew the resamples again")
        run = window.project.runs[index]
        pd.testing.assert_frame_equal(run.result.tables[fk.SUMMARY], before, check_exact=True)
        self.note("graph title, Hide graph and Show graph: no new bootstrap, interval unchanged")

    def recalculate(self, title, index):
        window = self.window
        window.open_sheet(("data", title))
        window.edit_cell(title, 6, 2, "B")  # S07, V2
        self.wait()
        tables = window.project.runs[index].result.tables
        self.expect(tables[fk.SUMMARY]["Subjects"].tolist() == [7] and fk.DISCARDED_SHEET not in tables,
                    "completing S07 did not add the subject")
        window.open_sheet(("data", title))
        window.sheet.setCurrentIndex(window.sheet.model().index(0, 1))
        window.toggle_exclusion()
        self.wait()
        tables = window.project.runs[index].result.tables
        self.expect(fk.DISCARDED_SHEET in tables and tables[fk.DISCARDED_SHEET]["Source row"].tolist() == [1],
                    "an excluded rating did not discard S01")
        window.undo()
        self.wait()
        self.expect(window.project.runs[index].result.tables[fk.SUMMARY]["Subjects"].tolist() == [7],
                    "undo did not restore S01")
        window.undo(redo=True)
        self.wait()
        self.expect(window.project.runs[index].result.tables[fk.SUMMARY]["Subjects"].tolist() == [6],
                    "redo did not exclude S01 again")
        window.undo()
        self.wait()
        window.undo()
        self.wait()
        tables = window.project.runs[index].result.tables
        self.expect(tables[fk.SUMMARY]["Subjects"].tolist() == [6] and fk.DISCARDED_SHEET in tables,
                    "two undos did not bring back the original worksheet")
        self.check_sheets(tables)
        self.note("edit, exclusion, undo and redo recalculated the analysis; the project is back as loaded")

    def counts_run(self):
        window = self.window
        window.open_sheet(("data", "conteggi"))

        def script(dialog):
            self.pick(dialog)
            proposal = dialog.options()
            self.expect(proposal[fk.INPUT] == fk.BY_COUNT and proposal[fk.CATEGORIES] == ["A", "B", "C $"],
                        f"the counts worksheet proposed {proposal}")
            self.shot(dialog, "dialog-counts")
            dialog.accept()
            return True

        self.ask(window.actions["analyze"].trigger, script)
        self.wait()
        run = window.project.runs[-1]
        self.expect(run.calculation_error is None, f"counts not calculated: {run.calculation_error}")
        self.check_sheets(run.result.tables, omitted=0)
        self.note("counts per category give the same kappa as the ratings")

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
            summary = self.check_sheets(tables)
            self.expect(summary["CI lower"] < summary["Kappa"] < summary["CI upper"]
                        and summary["Valid resamples"] + summary["Non-estimable resamples"] == RESAMPLES,
                        f"bootstrap row {summary.to_dict()}")
            self.note(f"kappa {summary['Kappa']!r}, CI [{summary['CI lower']!r}, {summary['CI upper']!r}], "
                      f"valid {summary['Valid resamples']:.0f}, non-estimable {summary['Non-estimable resamples']:.0f}")
            window.open_sheet(("result", index))
            for position, name in enumerate(tables):
                window.result_tabs.setCurrentIndex(position)
                self.shot(window, f"page-{position + 1}")
                if first and name == fk.SUBJECT_SHEET:
                    self.save_as(window.export, self.folder / "soggetti.csv")
                    exported = pd.read_csv(self.folder / "soggetti.csv")
                    self.expect(exported["Agreement"].tolist() == tables[name]["Agreement"].tolist(),
                                "the CSV lost digits of the agreement")
            window.open_sheet(("graph", index))
            self.expect(window.project.runs[index].result.figure is not None, "no graph")
            self.shot(window, "graph")
            if first:
                for suffix in ("png", "svg", "pdf"):
                    self.save_as(window.export, self.folder / f"concordanza.{suffix}")
                svg = (self.folder / "concordanza.svg").read_text(encoding="utf-8")
                self.expect("<path" in svg and "<image" not in svg, "the SVG is not fully vector")
                (self.folder / "candidato.json").write_text(json.dumps(candidate(tables), indent=1),
                                                            encoding="utf-8")
                self.reference = {name: frame.copy() for name, frame in tables.items()}
            self.graph_only(index)
            self.recalculate("dati", index)
            self.counts_run()
            if first:
                self.saved = self.folder / "kappa-fleiss.alab"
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
        from .window import MainWindow
        other = MainWindow()
        other.error = lambda error: self.problem(f"error shown on reopen: {error}")
        other.show()
        try:
            started = time.perf_counter()
            other.open_path(self.saved)
            self.wait(other)
            other.open_sheet(("graph", 0))
            self.wait(other)
            self.note(f"reopened and recalculated in {time.perf_counter() - started:.2f} s")
            reopened = other.project.runs[0]
            for name, frame in self.reference.items():
                try:
                    pd.testing.assert_frame_equal(reopened.result.tables[name], frame, obj=name, check_exact=True)
                except AssertionError as error:
                    self.problem(f"reopened {name} differs: {error}")
            self.shot(other, "reopened")
            self.note("saved project reopened with identical sheets")
        finally:
            other.project.dirty = False
            other.close()
            other.deleteLater()
            self.app.processEvents()

    def report(self):
        screen = self.app.primaryScreen()
        geometry = screen.availableGeometry() if screen else QRect()
        lines = [f"Trama Qt · Fleiss' kappa smoke · PySide6 {PYSIDE_VERSION} · platform {self.app.platformName()} · "
                 f"theme {'dark' if self.dark else 'light'} · window {self.size or (1600, 1000)}",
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
    smoke = FleissSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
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
        print("Usage: python -m trama_qt.fleiss_kappa_smoke FOLDER [--dark] [--size 1024x768]")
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
    print(f"Fleiss' kappa smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
