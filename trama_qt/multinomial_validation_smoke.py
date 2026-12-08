"""Validation of a multinomial logistic model on the real Qt window:
``python -m trama_qt.multinomial_validation_smoke FOLDER [--dark] [--size 1024x768]``, or from the portable
``Trama.exe --smoke FOLDER --only qt-multinomial-validation [--theme dark] [--size 1024x768]``.

Conventions of ``python -m trama_qt --smoke``: the real screen, preferences in a temporary folder, synthetic data
only, English then Italian. In each language it puts the two worksheets of the packet into a new project (``stima``,
44 rows with their Fold column, and ``valida``, 7 rows), picks the multinomial logistic regression in the catalog of
Analyze and turns on the cross-validation with the Fold column, 5 calibration bins and the linked graph; a wrong seed
is refused in the dialog first, then Return confirms. It records the dialog pages, every validation sheet and the
linked graph, switches the same run to the external worksheet (the main fit is reused), edits only the external
worksheet (no fit, the graph follows), undoes, changes the graph style (no fit), renames the external worksheet (the
recipe follows), saves and reopens the project. In the first language it also writes the package JSON from the
window's sheets and checks it with ``verifica.py``.

Writes into FOLDER: ``<lang>-*.png``; in the first language also ``risultato.json``, ``calibrazione.png/.svg/.pdf``,
``validazione.csv`` and ``validazione-multinomiale.alab``; ``report.txt`` and ``status.txt``. Exit code 0 on PASS.
"""
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile
import time
import traceback
from unittest import mock

os.environ.setdefault("MPLBACKEND", "QtAgg")  # before pyplot can be imported anywhere

import pandas as pd  # noqa: E402
from PySide6 import __version__ as PYSIDE_VERSION  # noqa: E402
from PySide6.QtCore import QRect, Qt, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog  # noqa: E402

from analisi import multinomial_logit as mnl, multinomial_validation as mv  # noqa: E402
from analisi import multinomial_validation_plot as plot  # noqa: E402

from .smoke import LANGUAGES, Smoke  # noqa: E402

DATA = Path(__file__).resolve().parent.parent / "tests" / "data" / "multinomial_validation"
ESTIMATION, EXTERNAL = "stima", "valida"


def worksheets():
    return {ESTIMATION: pd.read_csv(DATA / "dati" / "stima.csv"), EXTERNAL: pd.read_csv(DATA / "dati" / "valida.csv")}


def choose(box, value):
    position = box.findData(value)
    if position < 0:
        raise KeyError(f"{box.objectName()}: {value!r} not among {[box.itemData(i) for i in range(box.count())]}")
    box.setCurrentIndex(position)


def model(dialog):
    """Classe as the response, Gruppo as the only (categorical) predictor."""
    editor = dialog.multinomial
    choose(editor.response, "Classe")
    for row, name in enumerate(editor.predictors.columns):
        if name != "Classe":
            editor.predictors.item(row, 0).setCheckState(Qt.CheckState.Checked if name == "Gruppo"
                                                         else Qt.CheckState.Unchecked)


def verifier():
    source = (DATA / "verifica.py").read_text(encoding="utf-8")
    namespace = {}
    exec(compile(source.split("parser = argparse")[0], str(DATA / "verifica.py"), "exec"), namespace)
    return namespace["check"]


class MultinomialValidationSmoke(Smoke):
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
                except Exception as error:  # noqa: BLE001 - handle errors once the dialog loop exits.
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
    def page_index(dialog):
        return next(i for i in range(dialog.tabs.count())
                    if dialog.tabs.widget(i).widget().layout() is dialog.multinomial.validation.form)

    def first_dialog(self, dialog):
        from PySide6.QtTest import QTest
        from .labels import method_label
        from .shortcuts_dialog import ShortcutsDialog
        dialog.query.setText(method_label(mnl.METHOD))
        items = [dialog.methods.topLevelItem(group).child(row)
                 for group in range(dialog.methods.topLevelItemCount())
                 for row in range(dialog.methods.topLevelItem(group).childCount())]
        dialog._picked(next(item for item in items if item.data(0, Qt.ItemDataRole.UserRole) == mnl.METHOD))
        model(dialog)
        page = dialog.multinomial.validation
        self.expect(page.mode.currentData() == mv.OFF, "a new recipe opened with the validation on")
        index = self.page_index(dialog)
        choose(page.mode, mv.CROSS)
        choose(page.fold_column, "")
        page.seed.setText("x")
        page.bins.setValue(5)
        with mock.patch.object(mnl, "_estimate", side_effect=AssertionError("a fit in the dialog")):
            dialog.accept()
        self.expect(dialog.result is None and self.window.job is None and dialog.error_field == mv.SEED,
                    f"the wrong seed reached the worker ({dialog.error_field})")
        self.expect(dialog.tabs.currentIndex() == index, "the refusal did not show the Validation page")
        self.shot(dialog, "dialog-refused")
        self.note(f"refused in the dialog: {dialog.banner.text()}")
        page.seed.setText("2026")
        choose(page.fold_column, "Fold")
        self.expect(not dialog.banner.isVisible(), "the correction did not clear the banner")
        dialog.tabs.setCurrentIndex(0)
        self.shot(dialog, "dialog-data")
        dialog.tabs.setCurrentIndex(index)
        self.shot(dialog, "dialog-validation-cross")
        page.seed.setFocus()
        QTest.keyClick(page.seed, Qt.Key.Key_Tab)
        focus = dialog.focusWidget()
        self.expect(focus is not None and focus is not page.seed, "Tab did not move focus in Validation")
        self.expect(dialog.run_button.isDefault(), "Run is not the default button")
        shortcuts_opened = []

        def close_shortcuts():
            shown = QApplication.activeModalWidget()
            if isinstance(shown, ShortcutsDialog):
                shortcuts_opened.append(True)
                shown.reject()

        QTimer.singleShot(150, close_shortcuts)
        QTest.keyClick(focus or page.seed, Qt.Key.Key_F1)
        QTest.qWait(250)
        self.expect(shortcuts_opened and dialog.isVisible(), "F1 did not open shortcuts from Validation")
        page.bins.setFocus()
        self.app.processEvents()
        QTest.keyClick(page.bins, Qt.Key.Key_Return)  # Return confirms
        self.expect(dialog.result is not None, f"Return did not confirm: {dialog.banner.text()!r}")
        return True

    def run_index(self, window, method):
        return next(i for i, run in enumerate(window.project.runs) if run.method == method)

    def result_pages(self, window, index, prefix):
        run = window.project.runs[index]
        window.open_sheet(("result", index))
        for position, name in enumerate(run.result.tables):
            if name in mv.SHEETS:
                window.result_tabs.setCurrentIndex(position)
                self.shot(window, f"{prefix}-{position + 1}")

    def check_digits(self, window, index):
        """Every digit of the log loss on screen."""
        tables = window.project.runs[index].result.tables
        window.open_sheet(("result", index))
        window.result_tabs.setCurrentIndex(list(tables).index(mv.SUMMARY))
        view = window.result_tabs.currentWidget()
        frame = tables[mv.SUMMARY]
        column = list(frame.columns).index("Log loss") + 1
        value = float(frame["Log loss"].iloc[0])
        shown = view.model().display_text(0, column).replace(",", ".")
        self.expect(shown == repr(value), f"log loss shown as {shown!r}, value {value!r}")

    def to_external(self, index):
        window = self.window
        fits = mnl.STATS["fits"]

        def script(dialog):
            page = dialog.multinomial.validation
            choose(page.mode, mv.EXTERNAL)
            choose(page.sheet, EXTERNAL)
            dialog.tabs.setCurrentIndex(self.page_index(dialog))
            self.shot(dialog, "dialog-validation-external")
            dialog.accept()
            return True

        window.open_sheet(("result", index))
        self.ask(window.change_parameters, script)
        self.wait()
        run = window.project.runs[index]
        self.expect(run.calculation_error is None, f"external validation not calculated: {run.calculation_error}")
        self.expect(mnl.STATS["fits"] == fits, f"the external mode refitted ({mnl.STATS['fits'] - fits})")
        statuses = run.result.tables[mv.PREDICTIONS]["Status"].tolist()
        self.expect(statuses == ["OK"] * 4 + ["New level", "Unknown class", "No observed class"],
                    f"external statuses {statuses}")
        self.expect(len([r for r in window.project.runs if r.method == plot.METHOD]) == 1,
                    "changing the parameters added a second linked graph")
        self.note("the same run switched to the external worksheet: 0 new fits, statuses as in the packet")

    def external_edit(self, index):
        window = self.window
        fits = mnl.STATS["fits"]
        before = window.project.runs[index].result.tables[mv.SUMMARY].copy()
        window.open_sheet(("data", EXTERNAL))
        window.edit_cell(EXTERNAL, 0, 1, "B")  # E01: A becomes B in the external worksheet only
        self.wait()
        run = window.project.runs[index]
        changed = run.result.tables[mv.SUMMARY]
        self.expect(mnl.STATS["fits"] == fits,
                    f"an edit of the external worksheet refitted ({mnl.STATS['fits'] - fits})")
        self.expect(not changed["Accuracy"].equals(before["Accuracy"]), "the accuracy did not change")
        graph = self.run_index(window, plot.METHOD)
        window.open_sheet(("graph", graph))
        self.wait()
        self.expect(window.project.runs[graph].result.figure is not None, "the linked graph did not follow")
        window.undo()
        self.wait()
        pd.testing.assert_frame_equal(window.project.runs[index].result.tables[mv.SUMMARY], before)
        self.expect(mnl.STATS["fits"] == fits, "undo refitted the model")
        self.note("an edit of the external worksheet and its undo: new measures, no fit, the graph followed")

    def style_without_fit(self):
        window = self.window
        graph = self.run_index(window, plot.METHOD)
        child = window.project.runs[graph]
        with mock.patch.object(mnl, "_estimate", side_effect=AssertionError("a new fit")) as fit, \
                mock.patch.object(mv, "cross_validate", side_effect=AssertionError("a new validation")) as cross:
            window.open_sheet(("graph", graph))
            window.project.apply_format(child, {**(child.style or {}), "title": "Calibrazione $p$"})
            window.show_sheet("graph", graph)
            self.app.processEvents()
            title = window.project.runs[graph].result.figure.axes[0].get_title()
            self.expect(title == "Calibrazione $p$", f"title not applied: {title!r}")
            self.expect(not fit.called and not cross.called, "a graph style repeated the validation")
        self.note("a style change of the linked calibration graph: no fit, no validation")

    def rename(self, index):
        window = self.window
        window.project.rename_sheet(("data", EXTERNAL), "esterno")
        self.expect(window.project.runs[index].options[mv.SHEET] == "esterno",
                    "the recipe did not follow the renamed worksheet")
        window.project.rename_sheet(("data", "esterno"), EXTERNAL)
        self.wait()
        self.note("the recipe followed a renamed external worksheet")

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
            mnl._CACHE.clear()
            mv.clear_cache()
            window.project.add_tables(worksheets())
            window.project.dirty = False
            window.show_sheet("data", ESTIMATION)
            self.app.processEvents()
            fits = mnl.STATS["fits"]
            started = time.perf_counter()
            self.ask(window.actions["analyze"].trigger, self.first_dialog)
            self.wait()
            index = self.run_index(window, mnl.METHOD)
            run = window.project.runs[index]
            self.note(f"fit, 3 folds and the linked graph: {time.perf_counter() - started:.2f} s")
            self.expect(run.calculation_error is None and run.result is not None,
                        f"not calculated: {run.calculation_error}")
            self.expect(mnl.STATS["fits"] == fits + 4, f"{mnl.STATS['fits'] - fits} fits for 1 + 3 folds")
            self.expect(not set(mv.LINKED) & set(run.options), "the one-time graph request stayed in the recipe")
            cross = {name: frame.copy() for name, frame in run.result.tables.items()}
            self.result_pages(window, index, "cross")
            self.check_digits(window, index)
            graph = self.run_index(window, plot.METHOD)
            window.open_sheet(("graph", graph))
            self.wait()
            self.expect(window.project.runs[graph].result.figure is not None, "no linked calibration graph")
            self.shot(window, "graph-cross")
            if first:
                for suffix in ("png", "svg", "pdf"):
                    self.save_as(window.export, self.folder / f"calibrazione.{suffix}")
                window.open_sheet(("result", index))
                window.result_tabs.setCurrentIndex(list(cross).index(mv.PREDICTIONS))
                self.save_as(window.export, self.folder / "validazione.csv")
            self.to_external(index)
            self.result_pages(window, index, "external")
            window.open_sheet(("graph", self.run_index(window, plot.METHOD)))
            self.wait()
            self.shot(window, "graph-external")
            if first:
                engine = runpy.run_path(str(DATA / "risultato_motore.py"))
                found = engine["from_tables"](cross, window.project.runs[index].result.tables)
                (self.folder / "risultato.json").write_text(json.dumps(found, indent=2, ensure_ascii=False) + "\n",
                                                            encoding="utf-8")
                try:
                    verifier()(json.loads((DATA / "atteso.json").read_text(encoding="utf-8")), found)
                    self.note("packet verifier on risultato.json (the window's sheets): PASS")
                except ValueError as error:
                    self.problem(f"packet verifier: {error}")
            self.external_edit(index)
            self.style_without_fit()
            self.rename(index)
            if first:
                self.reference = [{name: frame.copy() for name, frame in (r.result.tables if r.result else {}).items()}
                                  for r in window.project.runs]
                self.saved = self.folder / "validazione-multinomiale.alab"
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
            mnl._CACHE.clear()
            mv.clear_cache()
            fits = mnl.STATS["fits"]
            started = time.perf_counter()
            other.open_path(self.saved)
            self.wait(other)
            for index, run in enumerate(other.project.runs):
                if run.method in plot.METHODS or run.method == mnl.METHOD:
                    other.open_sheet(("graph" if run.method in plot.METHODS else "result", index))
                    self.wait(other)
            self.note(f"reopened and recalculated in {time.perf_counter() - started:.2f} s "
                      f"({mnl.STATS['fits'] - fits} fit in the new window)")
            for index, tables in enumerate(self.reference):
                reopened = other.project.runs[index]
                for name, frame in tables.items():
                    try:
                        pd.testing.assert_frame_equal(reopened.result.tables[name], frame, obj=name, check_exact=True)
                    except AssertionError as error:
                        self.problem(f"reopened {name} differs: {error}")
            index = self.run_index(other, mnl.METHOD)
            self.expect(not set(mv.LINKED) & set(other.project.runs[index].options), "the graph request was saved")
            self.expect(len([r for r in other.project.runs if r.method in plot.METHODS]) == 1,
                        "the reopened project does not have exactly one linked graph")
            other.open_sheet(("graph", self.run_index(other, plot.METHOD)))
            self.shot(other, "reopened-graph")
            self.note("saved project reopened with identical sheets and its graph")
        finally:
            other.project.dirty = False
            other.close()
            other.deleteLater()
            self.app.processEvents()

    def report(self):
        screen = self.app.primaryScreen()
        geometry = screen.availableGeometry() if screen else QRect()
        scale = os.environ.get("QT_SCALE_FACTOR")
        lines = [f"Trama Qt · multinomial validation smoke · PySide6 {PYSIDE_VERSION} · platform "
                 f"{self.app.platformName()} · theme {'dark' if self.dark else 'light'} · window "
                 f"{self.size or (1600, 1000)}" + (f" · QT_SCALE_FACTOR={scale} (emulated)" if scale else ""),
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
    smoke = MultinomialValidationSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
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
        print("Usage: python -m trama_qt.multinomial_validation_smoke FOLDER [--dark] [--size 1024x768]")
        return 2
    dark = "--dark" in argv
    with tempfile.TemporaryDirectory() as config, \
            mock.patch.dict(os.environ, {"APPDATA": config, "XDG_CONFIG_HOME": config}):
        from PySide6.QtGui import QGuiApplication
        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
        app = QApplication.instance() or QApplication([sys.argv[0]])
        app.setApplicationName("Trama")
        import matplotlib
        matplotlib.use("QtAgg")
        from . import theme
        theme.load_fonts()
        theme.apply(app, dark=dark)
        status = run(folders[0], dark=dark, size=size)
    print(f"Multinomial validation smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
