"""Cochran's Q for repeated measures on the real Qt window:
``python -m trama_qt.cochran_q_smoke FOLDER [--dark] [--size 1024x768]``, or from the portable
``Trama.exe --smoke FOLDER --only qt-cochran-q [--theme dark] [--size 1024x768]``.

Conventions of ``python -m trama_qt --smoke`` (``trama_qt/smoke.py``): the real screen, preferences in a temporary
folder, synthetic data only, English then Italian. In each language it writes the package's ``risposte.csv`` (four
visits, twelve complete subjects and one without V2) into FOLDER, opens it, picks the analysis in the catalog of
Analyze, has two conditions refused in the dialog before any worker starts, runs the test with the pairwise
comparisons and the graph, records the dialog and every result page, moves V4 to the front with Alt+Up through
Change parameters, presses Cancel in the dialog once, edits a cell, excludes a cell, undoes and redoes, then saves
the project and reopens it in a new window.

Writes into FOLDER: ``<lang>-*.png``; in the first language also ``proporzioni.png/.svg/.pdf``, ``coppie.csv`` and
``cochran-q.alab``; ``report.txt`` and ``status.txt``. Exit code 0 on PASS, 1 on FAIL.
"""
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
from PySide6.QtWidgets import QCheckBox, QDialog, QFileDialog  # noqa: E402

from analisi import cochran_q as cq  # noqa: E402

from .smoke import LANGUAGES, Smoke  # noqa: E402

DATA = """ID,V1,V2,V3,V4
S01,0,0,0,1
S02,0,0,1,1
S03,0,1,1,1
S04,1,1,1,1
S05,0,0,0,0
S06,0,0,1,1
S07,0,1,0,1
S08,0,1,0,1
S09,0,0,1,1
S10,0,1,1,0
S11,0,1,1,1
S12,0,1,1,1
S13,1,,0,0
"""
VISITS = ["V1", "V2", "V3", "V4"]
EXPECTED_Q, EXPECTED_P = 15.0, 0.00181664896657232
EXPECTED_HOLM = [0.125, 0.078125, 0.0234375, 1.0, 1.0, 1.0]


def fill(dialog, values):
    from .cochran_q_dialog import ConditionOrder
    for name, value in values.items():
        _kind, control = dialog.controls[name]
        if isinstance(control, ConditionOrder):
            control.set_values(value)
        elif isinstance(control, QCheckBox):
            control.setChecked(bool(value))
        else:
            control.setCurrentIndex(control.findData(value if value is not None else ""))


class CochranSmoke(Smoke):
    def __init__(self, folder, dark=False, size=None):
        super().__init__(folder)
        self.dark = dark
        self.size = size
        self.saved = None
        self.reference = None
        self.csv = self.folder / "risposte.csv"
        self.csv.write_text(DATA, encoding="utf-8")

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

    def wait(self, window=None, timeout=60):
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

    def first_dialog(self, dialog):
        from .labels import method_label
        dialog.query.setText(method_label(cq.METHOD))
        items = [dialog.methods.topLevelItem(group).child(row)
                 for group in range(dialog.methods.topLevelItemCount())
                 for row in range(dialog.methods.topLevelItem(group).childCount())]
        dialog._picked(next(item for item in items if item.data(0, Qt.ItemDataRole.UserRole) == cq.METHOD))
        proposal = dialog.options()
        self.expect(proposal[cq.SUBJECT] == "ID" and proposal[cq.CONDITIONS] == VISITS,
                    f"the dialog proposed {proposal}")
        self.shot(dialog, "dialog-data")
        fill(dialog, {cq.CONDITIONS: ["V1", "V2"]})
        self.expect(dialog.cochran_two.isVisible(), "two conditions did not show the Paired proportions banner")
        with mock.patch.object(cq, "cochran_statistic", side_effect=AssertionError("a test in the dialog")):
            dialog.accept()
        self.expect(dialog.result is None and self.window.job is None, "two conditions reached the worker")
        self.shot(dialog, "dialog-two-conditions")
        self.note(f"refused in the dialog: {dialog.banner.text()}")
        fill(dialog, {cq.CONDITIONS: VISITS, cq.PAIRWISE: True, cq.GRAPH: True})
        dialog.tabs.setCurrentIndex(1)
        self.shot(dialog, "dialog-comparisons")
        dialog.tabs.setCurrentIndex(0)
        dialog.accept()
        self.expect(dialog.result is not None, f"the corrected dialog was refused: {dialog.banner.text()!r}")
        return True

    def reorder(self, index):
        """Change parameters: V4 to the front with Alt+Up three times; Q, p and the pair p values stay."""
        from PySide6.QtTest import QTest
        window = self.window
        before = window.project.runs[index].result.tables

        def script(dialog):
            order = dialog.controls[cq.CONDITIONS][1]
            order.list.setFocus()
            order.list.setCurrentRow(3)
            for _ in range(3):
                QTest.keyClick(order.list, Qt.Key.Key_Up, Qt.KeyboardModifier.AltModifier)
            self.shot(dialog, "dialog-reordered")
            dialog.accept()
            return True

        window.open_sheet(("result", index))
        self.ask(window.change_parameters, script)
        self.wait()
        run = window.project.runs[index]
        self.expect(run.options[cq.CONDITIONS] == ["V4", "V1", "V2", "V3"], f"order {run.options[cq.CONDITIONS]}")
        tables = run.result.tables
        self.expect(tables[cq.CONDITION_SHEET]["Condition"].tolist() == ["V4", "V1", "V2", "V3"],
                    "the conditions sheet was not reordered")
        labels = [label.get_text() for label in run.result.figure.axes[0].get_xticklabels()]
        self.expect(labels == ["V4", "V1", "V2", "V3"], f"bars {labels}")
        same = (tables[cq.TEST_SHEET]["p"][0] == before[cq.TEST_SHEET]["p"][0]
                and {frozenset(pair): p for pair, p in zip(zip(tables[cq.PAIRS_SHEET]["First"],
                                                               tables[cq.PAIRS_SHEET]["Second"]),
                                                           tables[cq.PAIRS_SHEET]["p (Holm)"])}
                == {frozenset(pair): p for pair, p in zip(zip(before[cq.PAIRS_SHEET]["First"],
                                                              before[cq.PAIRS_SHEET]["Second"]),
                                                          before[cq.PAIRS_SHEET]["p (Holm)"])})
        self.expect(same, "reordering changed a p value")
        window.open_sheet(("graph", index))
        self.shot(window, "graph-reordered")
        self.note("Alt+Up moved V4 to the front: sheets and bars reordered, every p unchanged")

    def dismiss(self, index):
        window = self.window
        run = window.project.runs[index]
        options, result = dict(run.options), run.result

        def script(dialog):
            fill(dialog, {cq.PAIRWISE: False, cq.CONDITIONS: ["V1", "V2", "V3"]})
            dialog.reject()
            return False

        window.open_sheet(("result", index))
        self.ask(window.change_parameters, script)
        self.wait()
        run = window.project.runs[index]
        self.expect(window.job is None and run.options == options and run.result is result,
                    "Cancel in the dialog changed the recipe")
        self.note("Change parameters → Cancel kept the confirmed recipe")

    def recalculate(self, title, index):
        window = self.window
        window.open_sheet(("data", title))
        window.edit_cell(title, 12, 2, "1")
        self.wait()
        tables = window.project.runs[index].result.tables
        self.expect(tables[cq.TEST_SHEET]["Subjects"].tolist() == [13] and cq.OMITTED_SHEET not in tables,
                    "completing S13 did not add the subject")
        window.open_sheet(("data", title))
        window.sheet.setCurrentIndex(window.sheet.model().index(0, 1))
        window.toggle_exclusion()
        self.wait()
        tables = window.project.runs[index].result.tables
        self.expect(cq.OMITTED_SHEET in tables and tables[cq.OMITTED_SHEET]["Source row"].tolist() == [1],
                    "an excluded cell did not omit S01")
        window.undo()
        self.wait()
        self.expect(window.project.runs[index].result.tables[cq.TEST_SHEET]["Subjects"].tolist() == [13],
                    "undo did not restore S01")
        window.undo(redo=True)
        self.wait()
        self.expect(window.project.runs[index].result.tables[cq.TEST_SHEET]["Subjects"].tolist() == [12],
                    "redo did not exclude S01 again")
        window.undo()
        self.wait()
        self.note("edit, exclusion, undo and redo recalculated the analysis")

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
            window.open_path(self.csv)
            self.wait()
            title = window.selected[1]
            started = time.perf_counter()
            self.ask(window.actions["analyze"].trigger, self.first_dialog)
            self.wait()
            run = window.project.runs[-1]
            index = window.project.runs.index(run)
            self.note(f"first calculation: {time.perf_counter() - started:.2f} s")
            self.expect(run.calculation_error is None and run.result is not None,
                        f"not calculated: {run.calculation_error}")
            tables = run.result.tables
            self.expect(list(tables) == [cq.TEST_SHEET, cq.CONDITION_SHEET, cq.OMITTED_SHEET, cq.PAIRS_SHEET],
                        f"sheets {list(tables)}")
            test = tables[cq.TEST_SHEET].iloc[0]
            self.expect((test["Subjects"], test["Omitted subjects"], test["Q"]) == (12, 1, EXPECTED_Q)
                        and abs(test["p"] - EXPECTED_P) < 1e-12, f"test row {test.to_dict()}")
            holm = tables[cq.PAIRS_SHEET]["p (Holm)"].tolist()
            self.expect(all(abs(a - b) < 1e-12 for a, b in zip(holm, EXPECTED_HOLM)), f"Holm p {holm}")
            self.note(f"Q {test['Q']!r}, p {test['p']!r}, Holm {holm}")
            window.open_sheet(("result", index))
            for position, name in enumerate(tables):
                window.result_tabs.setCurrentIndex(position)
                self.shot(window, f"page-{position + 1}")
                if first and name == cq.PAIRS_SHEET:
                    self.save_as(window.export, self.folder / "coppie.csv")
            window.open_sheet(("graph", index))
            self.expect(window.project.runs[index].result.figure is not None, "no graph")
            self.shot(window, "graph")
            if first:
                for suffix in ("png", "svg", "pdf"):
                    self.save_as(window.export, self.folder / f"proporzioni.{suffix}")
                svg = (self.folder / "proporzioni.svg").read_text(encoding="utf-8")
                self.expect("<path" in svg and "<image" not in svg, "the SVG is not fully vector")
                self.saved = self.folder / "cochran-q.alab"
                window.project.save(self.saved)
                self.reference = {name: frame.copy() for name, frame in tables.items()}
            self.dismiss(index)
            self.reorder(index)
            self.recalculate(title, index)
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
        if self.saved is None:
            return
        other = MainWindow()
        other.error = lambda error: self.problem(f"error shown on reopen: {error}")
        other.show()
        try:
            other.open_path(self.saved)
            self.wait(other)
            other.open_sheet(("graph", 0))
            self.wait(other)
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
        lines = [f"Trama Qt · Cochran's Q smoke · PySide6 {PYSIDE_VERSION} · platform {self.app.platformName()} · "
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
    smoke = CochranSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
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
        print("Usage: python -m trama_qt.cochran_q_smoke FOLDER [--dark] [--size 1024x768]")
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
    print(f"Cochran's Q smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
