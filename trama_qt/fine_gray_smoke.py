"""Fine–Gray regression on the real Qt window:
``python -m trama_qt.fine_gray_smoke FOLDER [--dark] [--size 1024x768]``, or from the portable
``Trama.exe --smoke FOLDER --only qt-fine-gray [--theme dark] [--size 1024x768]``.

Conventions of ``python -m trama_qt --smoke``: the real screen, preferences in a temporary folder, synthetic data
only, English then Italian. In each language it writes the delivered project ``esempio-iniziale.alab`` (worksheet
``dati``: 120 subjects, text status censura / ricaduta / altra, ties) into FOLDER, opens it, picks the analysis in the
catalog of Analyze, has a recipe without predictors refused in the dialog before any worker starts, fits the cause
ricaduta with the profiles A0 and B1 at times 3, 8, 14, records the dialog and every result page, checks the sheets
against R (``attesi.json``), fits the cause altra, adds a profile and hides and shows the graph without a new fit,
edits a cell, excludes a cell, undoes and redoes, saves and reopens the project.

Writes into FOLDER: ``<lang>-*.png``; in the first language also ``incidenza.png/.svg/.pdf``, ``coefficienti.csv``,
``candidato.json`` and ``fine-gray.alab``; ``report.txt`` and ``status.txt``. Exit code 0 on PASS, 1 on FAIL.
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
from PySide6.QtWidgets import QDialog, QFileDialog  # noqa: E402

from analisi import fine_gray as fg  # noqa: E402

from .smoke import LANGUAGES, Smoke  # noqa: E402

DATA = Path(__file__).resolve().parent.parent / "tests" / "data" / "fine_gray"
PROFILES = [{"Label": "A0", "Values": {"x": "0", "gruppo": "A"}}, {"Label": "B1", "Values": {"x": "1", "gruppo": "B"}}]
RECIPE = {fg.TIME: "tempo", fg.STATUS: "stato", fg.CENSOR: "censura", fg.EVENTS: ["ricaduta", "altra"],
          fg.PREDICTORS: ["x", "gruppo"], fg.CATEGORICAL: ["gruppo"], fg.BASE_LEVELS: {"gruppo": "A"},
          fg.TIMES: [3.0, 8.0, 14.0], fg.PROFILES: PROFILES}


def fill(dialog, values):
    """Set recipe values through the widgets of the Fine–Gray editor."""
    from .fine_gray_dialog import _codes_text, _number_text
    editor = dialog.fine_gray
    for name, value in values.items():
        if name == fg.TIME:
            editor.time.setCurrentIndex(editor.time.findData(value))
        elif name == fg.STATUS:
            editor.status.setCurrentIndex(editor.status.findData(value))
        elif name == fg.CENSOR:
            editor.censor.setText(str(value))
        elif name == fg.EVENTS:
            editor.events.setText(_codes_text(value))
        elif name == fg.CAUSE:
            editor.cause.setCurrentIndex(editor.cause.findData(value))
        elif name == fg.PREDICTORS:
            table = editor.predictors
            for row, column in enumerate(table.columns):
                if not table.isRowHidden(row):
                    table.item(row, 0).setCheckState(Qt.CheckState.Checked if column in value
                                                     else Qt.CheckState.Unchecked)
        elif name == fg.CATEGORICAL:
            table = editor.predictors
            for row, column in enumerate(table.columns):
                if table.item(row, 1).flags() & Qt.ItemFlag.ItemIsUserCheckable:
                    table.item(row, 1).setCheckState(Qt.CheckState.Checked if column in value
                                                     else Qt.CheckState.Unchecked)
        elif name == fg.BASE_LEVELS:
            for row in range(editor.levels.rowCount()):
                predictor = editor.levels.item(row, 0).text()
                if predictor in value:
                    box = editor.levels.cellWidget(row, 1)
                    box.setCurrentIndex(box.findData(value[predictor]))
        elif name == fg.LEVEL:
            editor.level.setText(str(value))
        elif name == fg.TIMES:
            editor.times.setText(_codes_text(_number_text(float(item)) for item in value))
        elif name == fg.PROFILES:
            editor.profiles._render(value)
        elif name == fg.SHOW_GRAPH:
            editor.graph.setChecked(bool(value))
        else:  # pragma: no cover - a smoke typo
            raise KeyError(name)


def candidate(by_cause):
    """The schema of ``attesi.json``, read from the sheets Trama produced for each cause."""
    out = {}
    for cause, tables in by_cause.items():
        coefficients, predicted = tables[fg.COEFFICIENTS], tables[fg.PREDICTED]
        values = {"beta_x": coefficients.loc["x", "Coefficient"], "beta_B": coefficients.loc["gruppo [B]", "Coefficient"],
                  "se_x": coefficients.loc["x", "Robust SE"], "se_B": coefficients.loc["gruppo [B]", "Robust SE"],
                  "shr_x": coefficients.loc["x", "sHR"], "shr_B": coefficients.loc["gruppo [B]", "sHR"]}
        for time_ in (3, 8, 14):
            for profile in ("A0", "B1"):
                row = predicted[(predicted["Profile"] == profile) & (predicted["Time"] == time_)]
                values[f"cif_{profile}_t{time_}"] = row["Cumulative incidence"].iloc[0]
        out[cause] = {name: float(value) for name, value in values.items()}
    return out


def expected():
    return json.loads((DATA / "attesi.json").read_text(encoding="utf-8"))


class FineGraySmoke(Smoke):
    def __init__(self, folder, dark=False, size=None):
        super().__init__(folder)
        self.dark = dark
        self.size = size
        self.saved = None
        self.reference = None
        self.project = self.folder / "esempio-iniziale.alab"
        self.project.write_bytes((DATA / "esempio-iniziale.alab").read_bytes())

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
        dialog.query.setText(method_label(fg.METHOD))
        items = [dialog.methods.topLevelItem(group).child(row)
                 for group in range(dialog.methods.topLevelItemCount())
                 for row in range(dialog.methods.topLevelItem(group).childCount())]
        dialog._picked(next(item for item in items if item.data(0, Qt.ItemDataRole.UserRole) == fg.METHOD))

    def first_dialog(self, cause):
        def script(dialog):
            from PySide6.QtTest import QTest
            self.pick(dialog)
            proposal = dialog.options()
            self.expect(proposal[fg.TIME] == "tempo" and proposal[fg.STATUS] == "stato"
                        and proposal[fg.CENSOR] == "censura", f"the dialog proposed {proposal}")
            with mock.patch.object(fg, "_estimate", side_effect=AssertionError("a fit in the dialog")):
                dialog.accept()
            self.expect(dialog.result is None and self.window.job is None and dialog.error_field == fg.PREDICTORS,
                        "a recipe without predictors reached the worker")
            self.shot(dialog, "dialog-no-predictors")
            self.note(f"refused in the dialog: {dialog.banner.text()}")
            fill(dialog, {**RECIPE, fg.CAUSE: cause})
            self.expect(not dialog.banner.isVisible(), "the correction did not clear the banner")
            self.shot(dialog, "dialog-data")
            focus = dialog.focusWidget()
            QTest.keyClick(dialog, Qt.Key.Key_Tab)
            self.expect(dialog.focusWidget() is not focus, "Tab did not move the focus")
            dialog.tabs.setCurrentIndex(1)
            self.shot(dialog, "dialog-model")
            dialog.tabs.setCurrentIndex(2)
            self.shot(dialog, "dialog-prediction")
            dialog.tabs.setCurrentIndex(0)
            dialog.accept()
            self.expect(dialog.result is not None, f"the corrected dialog was refused: {dialog.banner.text()!r}")
            return True
        return script

    def check_sheets(self, tables, cause):
        reference = expected()[cause]
        got = candidate({cause: tables})[cause]
        for name, value in reference.items():
            self.expect(abs(got[name] - value) <= 1e-6 * max(1.0, abs(value)),
                        f"{cause} {name}: {got[name]!r} instead of {value!r}")
        self.expect(list(tables) == [fg.COEFFICIENTS, fg.MODEL, fg.REFERENCES, fg.BASELINE, fg.PROFILE_SHEET,
                                     fg.PREDICTED, fg.SETTINGS_SHEET], f"sheets {list(tables)}")

    def without_refit(self, index):
        """A new profile, a graph title, hiding and showing the graph: the fit comes from the cache."""
        window = self.window
        run = window.project.runs[index]
        before = run.result.tables[fg.COEFFICIENTS].copy()
        with mock.patch.object(fg, "_estimate", side_effect=AssertionError("a new fit")) as estimate:
            window.open_sheet(("graph", index))
            window.project.apply_format(run, {**(run.style or {}), "title": "Incidenza $x$"})
            window.show_sheet("graph", index)
            self.app.processEvents()
            self.expect(run.result.figure.axes[0].get_title() == "Incidenza $x$", "title not applied")

            def change(values):
                def script(dialog):
                    fill(dialog, values)
                    dialog.accept()
                    return True
                return script

            window.open_sheet(("result", index))
            more = [*PROFILES, {"Label": "B-1", "Values": {"x": "-1", "gruppo": "B"}}]
            self.ask(window.change_parameters, change({fg.PROFILES: more}))
            self.wait()
            profiles = window.project.runs[index].result.tables[fg.PROFILE_SHEET]
            self.expect(list(profiles.index) == ["A0", "B1", "B-1"], f"profiles {list(profiles.index)}")
            for show in (False, True):
                window.open_sheet(("result", index))
                self.ask(window.change_parameters, change({fg.SHOW_GRAPH: show}))
                self.wait()
            window.open_sheet(("result", index))
            self.ask(window.change_parameters, change({fg.PROFILES: PROFILES}))
            self.wait()
            self.expect(not estimate.called, "a profile or graph change fitted the model again")
        pd.testing.assert_frame_equal(window.project.runs[index].result.tables[fg.COEFFICIENTS], before,
                                      check_exact=True)
        self.note("new profile, graph title, Hide graph and Show graph: no new fit, coefficients unchanged")

    def recalculate(self, title, index):
        window = self.window
        used = lambda: window.project.runs[index].result.tables[fg.MODEL]["Value"]["Subjects used"]  # noqa: E731
        window.open_sheet(("data", title))
        window.sheet.setCurrentIndex(window.sheet.model().index(0, 3))  # the predictor x of the first subject
        window.toggle_exclusion()
        self.wait()
        self.expect(used() == 119, f"an excluded predictor left {used()} subjects")
        window.undo()
        self.wait()
        self.expect(used() == 120, "undo did not restore the subject")
        window.undo(redo=True)
        self.wait()
        self.expect(used() == 119, "redo did not exclude the subject again")
        window.undo()
        self.wait()
        window.open_sheet(("data", title))
        window.edit_cell(title, 0, 2, "ricaduta")   # subject 1: censored at 14 becomes an event of interest
        self.wait()
        events = window.project.runs[index].result.tables[fg.MODEL]["Value"]["Events of interest"]
        self.expect(events == 62, f"an edited status gave {events} events of interest")
        window.undo()
        self.wait()
        self.check_sheets(window.project.runs[index].result.tables, "ricaduta")
        self.note("exclusion, edit, undo and redo recalculated the analysis; the project is back as loaded")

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
            self.ask(window.actions["analyze"].trigger, self.first_dialog("ricaduta"))
            self.wait()
            run = window.project.runs[-1]
            index = window.project.runs.index(run)
            self.note(f"first fit: {time.perf_counter() - started:.2f} s")
            self.expect(run.calculation_error is None and run.result is not None,
                        f"not calculated: {run.calculation_error}")
            tables = run.result.tables
            self.check_sheets(tables, "ricaduta")
            window.open_sheet(("result", index))
            for position, name in enumerate(tables):
                window.result_tabs.setCurrentIndex(position)
                self.shot(window, f"page-{position + 1}")
                if name == fg.COEFFICIENTS:
                    model = window.result_tabs.currentWidget().model()
                    frame = tables[name]
                    for column, header in enumerate(frame.columns, 1):
                        shown = model.display_text(0, column)
                        self.expect(shown == repr(float(frame[header].iloc[0])) or shown.replace(",", ".") == repr(
                            float(frame[header].iloc[0])), f"{header} shown as {shown!r}")
                if first and name == fg.COEFFICIENTS:
                    self.save_as(window.export, self.folder / "coefficienti.csv")
                    exported = pd.read_csv(self.folder / "coefficienti.csv")
                    self.expect(exported["Coefficient"].tolist() == tables[name]["Coefficient"].tolist(),
                                "the CSV lost digits of the coefficients")
            window.open_sheet(("graph", index))
            self.expect(window.project.runs[index].result.figure is not None, "no graph")
            self.shot(window, "graph")
            if first:
                for suffix in ("png", "svg", "pdf"):
                    self.save_as(window.export, self.folder / f"incidenza.{suffix}")
                svg = (self.folder / "incidenza.svg").read_text(encoding="utf-8")
                self.expect("<path" in svg and "<image" not in svg, "the SVG is not fully vector")
            self.without_refit(index)
            self.recalculate("dati", index)
            window.open_sheet(("data", "dati"))
            self.ask(window.actions["analyze"].trigger, self.first_dialog("altra"))
            self.wait()
            other = window.project.runs[-1]
            self.expect(other.calculation_error is None, f"altra not calculated: {other.calculation_error}")
            self.check_sheets(other.result.tables, "altra")
            if first:
                by_cause = {"ricaduta": window.project.runs[index].result.tables, "altra": other.result.tables}
                (self.folder / "candidato.json").write_text(json.dumps(candidate(by_cause), indent=1),
                                                            encoding="utf-8")
                self.reference = [{name: frame.copy() for name, frame in run_.result.tables.items()}
                                  for run_ in window.project.runs]
                self.saved = self.folder / "fine-gray.alab"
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
            for index in range(len(self.reference)):
                other.open_sheet(("graph", index))
                self.wait(other)
            self.note(f"reopened and recalculated in {time.perf_counter() - started:.2f} s")
            for index, tables in enumerate(self.reference):
                reopened = other.project.runs[index]
                for name, frame in tables.items():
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
        lines = [f"Trama Qt · Fine–Gray smoke · PySide6 {PYSIDE_VERSION} · platform {self.app.platformName()} · "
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
    smoke = FineGraySmoke(folder, dark, _size(size) if isinstance(size, str) else size)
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
        print("Usage: python -m trama_qt.fine_gray_smoke FOLDER [--dark] [--size 1024x768]")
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
    print(f"Fine–Gray smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
