"""Heterogeneous REML covariances (CSH, ARH1, UN) on the real Qt window:
``python -m trama_qt.mixed_covariance_smoke FOLDER [--dark] [--size 1024x768]``, or from the portable
``Trama.exe --smoke FOLDER --only qt-mixed-covariance [--theme dark] [--size 1024x768]``.

Conventions of ``python -m trama_qt --smoke`` (``trama_qt/smoke.py``): the real screen, preferences in a temporary
folder, synthetic data only, English then Italian. In each language it writes three synthetic worksheets into FOLDER
(four visits V1, V2, V10, V11 in shuffled rows, two groups, partial subjects; one with two disjoint pairs of visits;
one with a repeated subject-visit row) and opens the first. Through Analyze it picks the mixed model, sets the long
table roles and UN, records the dialog, runs it and checks the restricted log-likelihood and one correlation against
the R reference (nlme::gls). It records every result page and the graph, switches to the correlation matrix (the
fit is reused), changes to ARH1 and moves V11 first with Alt+Up (the fit changes), puts it back, presses Cancel once,
edits a cell, excludes a cell, undoes and redoes, saves the project and reopens it in a new window. Then UN on the
disjoint pairs shows the pairs and the status in the dialog, the report and the graph, and the repeated row is
refused in the dialog on the Subject field.

Writes into FOLDER: ``<lang>-*.png``; in the first language also ``correlazione.png/.svg/.pdf`` and
``covarianze-reml.alab``; ``report.txt`` and ``status.txt``. Exit code 0 on PASS, 1 on FAIL.
"""
import os
import random
import sys
import tempfile
import time
import traceback
from unittest import mock

os.environ.setdefault("MPLBACKEND", "QtAgg")  # before pyplot can be imported anywhere

import pandas as pd  # noqa: E402
from PySide6 import __version__ as PYSIDE_VERSION  # noqa: E402
from PySide6.QtCore import QRect, Qt  # noqa: E402
from PySide6.QtWidgets import QDialog, QFileDialog, QListWidget  # noqa: E402

from analisi import mixed_marginal as mm  # noqa: E402
from analisi.ar1 import COVARIANCE, VISIT_ORDER  # noqa: E402
from analisi.marginal_covariance import ARH1, UN  # noqa: E402

from .smoke import LANGUAGES, Smoke  # noqa: E402

METHOD = "Mixed-effects model (REML)"
VISITS = ["V1", "V2", "V10", "V11"]
# nlme::gls, REML, varIdent by visit, data visite-parziali (R 4.3.3, nlme 3.1.164, tolerances 1e-14).
EXPECTED = {UN: (-386.952400583017, 0.524310247320924), ARH1: (-387.151693918415, 0.521398787499232)}
SD = (0.7, 1.3, 1.9, 0.9)
MEANS = (3.1, 4.5, 6.2, 8.7)
EFFECTS = (0.2, 0.7, -0.4, 1.3)


def visits(subjects=76, rho=.57, seed=134):
    """The package generator (crea_dati.py): AR(1)-like errors, a skipped V2 and a blank V10 now and then."""
    rng = random.Random(seed)
    rows = []
    for i in range(subjects):
        group = "AB"[i % 2]
        previous = rng.gauss(0, 1)
        for index, visit in enumerate(VISITS):
            if index:
                previous = rho * previous + (1 - rho ** 2) ** .5 * rng.gauss(0, 1)
            if i > 0 and index == 1 and i % 7 == 0:
                continue
            response = MEANS[index] + (EFFECTS[index] if group == "B" else 0) + SD[index] * previous
            if i > 0 and index == 2 and i % 13 == 0:
                response = None
            rows.append([f"S{i + 1:05d}", group, visit, response])
    rng.shuffle(rows)
    return pd.DataFrame(rows, columns=["Soggetto", "Gruppo", "Visita", "Risposta"])


def fill(dialog, values):
    for name, value in values.items():
        _kind, control = dialog.controls[name]
        if name == VISIT_ORDER:
            control.levels = list(value)
            control._render()
        elif isinstance(control, QListWidget):
            for row in range(control.count()):
                item = control.item(row)
                item.setCheckState(Qt.CheckState.Checked if item.text() in value else Qt.CheckState.Unchecked)
        else:
            index = control.findData(value)
            if index < 0:
                index = control.findText(value)
            control.setCurrentIndex(index)


RECIPE = {"Input format": "Long table", "Y": "Risposta", "Subject": "Soggetto", "Within factors": ["Visita"],
          "Between factors": ["Gruppo"], COVARIANCE: UN, mm.GRAPH: mm.MEANS_GRAPH, "Post-hoc": "Unadjusted",
          "Comparison factor": "Gruppo", "Condition on factors": ["Visita"]}


class MixedCovarianceSmoke(Smoke):
    def __init__(self, folder, dark=False, size=None):
        super().__init__(folder)
        self.dark = dark
        self.size = size
        self.saved = None
        self.reference = None
        data = visits()
        self.csv = self.folder / "visite-parziali.csv"
        data.to_csv(self.csv, index=False)
        pairs = (set(VISITS[:2]), set(VISITS[2:]))
        separate = data[[row.Visita in pairs[(int(row.Soggetto[1:]) // 2) % 2] for row in data.itertuples()]]
        self.separate = self.folder / "visite-coppie-separate.csv"
        separate.to_csv(self.separate, index=False)
        self.duplicate = self.folder / "visite-duplicate.csv"
        pd.concat([data, data[data["Risposta"].notna()].iloc[:1]]).to_csv(self.duplicate, index=False)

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

    def ask(self, command, script, window=None):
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

    def show_field(self, dialog, name):
        _caption, widget, form = dialog.rows[name]
        for index in range(dialog.tabs.count()):
            scroll = dialog.tabs.widget(index)
            if scroll.widget().layout() is form:
                dialog.tabs.setCurrentIndex(index)
                scroll.ensureWidgetVisible(widget)
                break
        self.app.processEvents()

    def pick(self, dialog):
        from .labels import method_label
        dialog.query.setText(method_label(METHOD))
        items = [dialog.methods.topLevelItem(group).child(row)
                 for group in range(dialog.methods.topLevelItemCount())
                 for row in range(dialog.methods.topLevelItem(group).childCount())]
        dialog._picked(next(item for item in items if item.data(0, Qt.ItemDataRole.UserRole) == METHOD))

    def first_dialog(self, dialog):
        self.pick(dialog)
        fill(dialog, RECIPE)
        editor = dialog.controls[VISIT_ORDER][1]
        self.expect(editor.values() == VISITS, f"proposed order {editor.values()}")
        self.expect("Denominator method" in dialog.hidden and mm.GRAPH not in dialog.hidden,
                    "UN did not hide the denominator method or show the graph choice")
        self.expect("281" in editor.note.text() and "15" in editor.note.text(), f"note {editor.note.text()!r}")
        self.show_field(dialog, VISIT_ORDER)
        self.shot(dialog, "dialog-un")
        self.note(f"dialog note: {editor.note.text()!r}")
        dialog.accept()
        self.expect(dialog.result is not None, f"the dialog was refused: {dialog.banner.text()!r}")
        return True

    def check_fit(self, run, structure):
        model = run.result.tables[mm.MODEL].iloc[0]
        loglik, value = EXPECTED[structure]
        correlation = run.result.tables[mm.VISIT_CORRELATION]
        reported = model["Correlation (rho)"] if structure == ARH1 else correlation.at["V1", "V2"]
        self.expect(model["Status"] == "Converged", f"{structure}: status {model['Status']}")
        self.expect(abs(model["Restricted log-likelihood"] - loglik) < 1e-6,
                    f"{structure}: logLik {model['Restricted log-likelihood']!r}, R {loglik!r}")
        self.expect(abs(reported - value) < 1e-5, f"{structure}: correlation {reported!r}, R {value!r}")
        self.note(f"{structure}: logLik {model['Restricted log-likelihood']!r} (R {loglik!r}), "
                  f"correlation {reported!r} (R {value!r}), df {model['Residual df']}")

    def change(self, index, script):
        window = self.window
        window.open_sheet(("result", index))
        self.ask(window.change_parameters, script)
        self.wait()
        return window.project.runs[index]

    def graph_switch(self, index):
        before = dict(mm.STATS)

        def script(dialog):
            fill(dialog, {mm.GRAPH: mm.CORRELATION_GRAPH})
            dialog.accept()
            return True

        run = self.change(index, script)
        self.expect(run.options[mm.GRAPH] == mm.CORRELATION_GRAPH, "graph choice not saved")
        fits, reused = mm.STATS["fits"] - before["fits"], mm.STATS["reused"] - before["reused"]
        self.expect(fits == 0 and reused == 3, f"graph change fitted {fits} and reused {reused}")
        self.note(f"graph change: {fits} new fits, {reused} reused")
        self.window.open_sheet(("graph", index))
        self.shot(self.window, "graph-correlation")

    def arh1_order(self, index):
        from PySide6.QtTest import QTest
        model_before = None

        def to_arh1(dialog):
            fill(dialog, {COVARIANCE: ARH1})
            editor = dialog.controls[VISIT_ORDER][1]
            self.expect(editor.values() == VISITS, f"ARH1 order {editor.values()}")
            self.show_field(dialog, VISIT_ORDER)
            self.shot(dialog, "dialog-arh1")
            dialog.accept()
            return True

        run = self.change(index, to_arh1)
        self.check_fit(run, ARH1)
        model_before = run.result.tables[mm.MODEL].iloc[0]["Restricted log-likelihood"]

        def move(dialog):
            editor = dialog.controls[VISIT_ORDER][1]
            editor.list.setFocus()
            editor.list.setCurrentRow(3)
            for _ in range(3):
                QTest.keyClick(editor.list, Qt.Key.Key_Up, Qt.KeyboardModifier.AltModifier)
            self.expect(editor.values() == ["V11", "V1", "V2", "V10"], f"Alt+Up order {editor.values()}")
            dialog.accept()
            return True

        run = self.change(index, move)
        moved = run.result.tables[mm.MODEL].iloc[0]
        self.expect(moved["Visit order"] == "V11, V1, V2, V10" and moved["Restricted log-likelihood"] != model_before,
                    "moving V11 first did not change the ARH1 fit")
        self.expect(list(run.result.tables[mm.VISIT_CORRELATION].index) == ["V11", "V1", "V2", "V10"],
                    "the correlation sheet does not follow the order")
        self.note(f"ARH1 with V11 first: logLik {moved['Restricted log-likelihood']!r}")

        def back(dialog):
            fill(dialog, {VISIT_ORDER: VISITS, COVARIANCE: UN})
            dialog.accept()
            return True

        run = self.change(index, back)
        self.check_fit(run, UN)

    def dismiss(self, index):
        window = self.window
        run = window.project.runs[index]
        options, result = dict(run.options), run.result

        def script(dialog):
            fill(dialog, {COVARIANCE: ARH1})
            dialog.reject()
            return False

        self.change(index, script)
        run = window.project.runs[index]
        self.expect(window.job is None and run.options == options and run.result is result,
                    "Cancel in the dialog changed the recipe")
        self.note("Change parameters → Cancel kept the confirmed recipe")

    def recalculate(self, title, index):
        window = self.window
        before = window.project.runs[index].result.tables[mm.MODEL].iloc[0]
        window.open_sheet(("data", title))
        window.edit_cell(title, 0, 3, "9.5")
        self.wait()
        edited = window.project.runs[index].result.tables[mm.MODEL].iloc[0]
        self.expect(edited["Restricted log-likelihood"] != before["Restricted log-likelihood"],
                    "editing a response did not recalculate")
        window.open_sheet(("data", title))
        window.sheet.setCurrentIndex(window.sheet.model().index(1, 3))
        window.toggle_exclusion()
        self.wait()
        excluded = window.project.runs[index].result.tables[mm.MODEL].iloc[0]
        self.expect(excluded["Observations used"] == edited["Observations used"] - 1,
                    f"an excluded cell left {excluded['Observations used']} observations")
        window.undo()
        self.wait()
        self.expect(window.project.runs[index].result.tables[mm.MODEL].iloc[0]["Observations used"]
                    == edited["Observations used"], "undo did not restore the excluded response")
        window.undo(redo=True)
        self.wait()
        self.expect(window.project.runs[index].result.tables[mm.MODEL].iloc[0]["Observations used"]
                    == excluded["Observations used"], "redo did not exclude it again")
        window.undo()
        self.wait()
        window.undo()
        self.wait()
        restored = window.project.runs[index].result.tables[mm.MODEL].iloc[0]
        self.expect(restored["Restricted log-likelihood"] == before["Restricted log-likelihood"],
                    "undoing the edit did not restore the fit")
        self.note("edit, exclusion, undo and redo recalculated the analysis")

    def failures(self):
        """UN on disjoint pairs: note, status and graph; a repeated row refused on the Subject field."""
        window = self.window
        window.open_path(self.separate)
        self.wait()

        def separate(dialog):
            self.pick(dialog)
            fill(dialog, {**RECIPE, mm.GRAPH: mm.CORRELATION_GRAPH})
            editor = dialog.controls[VISIT_ORDER][1]
            self.expect("V1–V10" in editor.note.text(), f"pairs note {editor.note.text()!r}")
            self.show_field(dialog, VISIT_ORDER)
            self.shot(dialog, "dialog-un-pairs")
            dialog.accept()
            return True

        self.ask(window.actions["analyze"].trigger, separate)
        self.wait()
        run = window.project.runs[-1]
        index = window.project.runs.index(run)
        status = run.result.tables[mm.MODEL]["Status"].iloc[0]
        self.expect("V1–V10" in status, f"UN status {status!r}")
        self.expect(run.result.tables[mm.PAIRS]["Subjects with both"].tolist() == [33, 0, 0, 0, 0, 35],
                    f"pair counts {run.result.tables[mm.PAIRS]['Subjects with both'].tolist()}")
        texts = [text.get_text() for text in run.result.figure.axes[0].texts if text.get_gid() == "fit-status"]
        self.expect(texts and "V1–V10" in texts[0], f"graph status {texts}")
        window.open_sheet(("result", index))
        self.shot(window, "result-un-pairs")
        window.open_sheet(("graph", index))
        self.shot(window, "graph-un-pairs")
        self.note(f"UN on disjoint pairs: {status}")

        window.open_path(self.duplicate)
        self.wait()

        def duplicate(dialog):
            self.pick(dialog)
            fill(dialog, RECIPE)
            dialog.accept()
            self.expect(dialog.result is None and dialog.error_field == "Subject",
                        f"duplicate accepted, field {dialog.error_field}")
            self.shot(dialog, "dialog-duplicate")
            self.note(f"duplicate refused: {dialog.banner.text()!r}")
            dialog.reject()
            return False

        self.ask(window.actions["analyze"].trigger, duplicate)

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
            mm.clear_cache()
            window.open_path(self.csv)
            self.wait()
            title = window.selected[1]
            started = time.perf_counter()
            self.ask(window.actions["analyze"].trigger, self.first_dialog)
            self.wait()
            run = window.project.runs[-1]
            index = window.project.runs.index(run)
            self.note(f"first calculation (three structures): {time.perf_counter() - started:.2f} s")
            self.expect(run.calculation_error is None and run.result is not None,
                        f"not calculated: {run.calculation_error}")
            self.check_fit(run, UN)
            tables = run.result.tables
            window.open_sheet(("result", index))
            for position, _name in enumerate(tables):
                window.result_tabs.setCurrentIndex(position)
                self.shot(window, f"page-{position + 1:02d}")
            window.open_sheet(("graph", index))
            self.shot(window, "graph-means")
            self.graph_switch(index)
            if first:
                for suffix in ("png", "svg", "pdf"):
                    self.save_as(window.export, self.folder / f"correlazione.{suffix}")
            self.dismiss(index)
            self.arh1_order(index)
            self.recalculate(title, index)
            if first:
                self.saved = self.folder / "covarianze-reml.alab"
                window.project.save(self.saved)
                self.reference = {name: frame.copy() for name, frame in window.project.runs[index].result.tables.items()}
            self.reopen()
            self.failures()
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
        mm.clear_cache()
        before = dict(mm.STATS)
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
            self.expect(reopened.options.get(mm.GRAPH) == mm.CORRELATION_GRAPH, "the graph choice was not restored")
            fits, reused = mm.STATS["fits"] - before["fits"], mm.STATS["reused"] - before["reused"]
            self.shot(other, "reopened")
            self.note(f"saved project reopened with identical sheets: {fits} fits, {reused} reused")
        finally:
            other.project.dirty = False
            other.close()
            other.deleteLater()
            self.app.processEvents()

    def report(self):
        screen = self.app.primaryScreen()
        geometry = screen.availableGeometry() if screen else QRect()
        lines = [f"Trama Qt · REML covariances smoke · PySide6 {PYSIDE_VERSION} · platform {self.app.platformName()} · "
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
    smoke = MixedCovarianceSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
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
        print("Usage: python -m trama_qt.mixed_covariance_smoke FOLDER [--dark] [--size 1024x768]")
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
    print(f"REML covariances smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
