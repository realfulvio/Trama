"""Canonical correlation on the real Qt window:
``python -m trama_qt.canonical_smoke FOLDER [--dark] [--size 1024x768]``, or from the portable
``Trama.exe --smoke FOLDER --only qt-canonical-correlation [--theme dark] [--size 1024x768]``.

Conventions of ``python -m trama_qt --smoke``: the real screen, preferences in a temporary folder, synthetic data
only, English then Italian. In each language the window gets the delivered cases as worksheets (stima, proiezione,
singolare), picks the analysis in the catalog of Analyze, has a duplicated projection map refused on the Projection
page before any worker starts, records the three pages of the dialog (Tab, F1 and Enter are tried), fits stima with
the projection of proiezione and the graph, has the singular recipe refused, and runs the delivered verifier on the
window's own tables. In the first language every table the verifier reads is also exported to CSV and the verifier
runs again on the exported files. Then: every result page is recorded and the canonical correlations and weights are
checked to show every stored digit; the graph is shown and exported, its pair changed, the projection sheet edited and
undone, all without a new fit; an estimation cell is edited (one fit, projection updated), undone; the project is saved
and reopened with identical sheets.

Writes into FOLDER: ``<lang>-*.png``; in the first language also ``punteggi-canonici.png/.svg``, one CSV per exported
table, ``candidato-finestra.json`` and ``candidato-export.json`` (the verifier's JSON read from the window and from the
exported files) and ``correlazione-canonica.alab``; ``report.txt`` and ``status.txt``. Exit code 0 on PASS, 1 on FAIL.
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

import pandas as pd  # noqa: E402
from PySide6 import __version__ as PYSIDE_VERSION  # noqa: E402
from PySide6.QtCore import QRect, Qt, QTimer  # noqa: E402
from PySide6.QtWidgets import QDialog, QFileDialog  # noqa: E402

from analisi import canonical_correlation as cca  # noqa: E402

from .smoke import LANGUAGES, Smoke  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tests" / "data" / "canonical_correlation"
SHEETS = ("stima", "proiezione", "singolare")
EXTRA = {cca.GRAPH: True, cca.GRAPH_PAIR: 1}
EXPORTED = {cca.SUMMARY: "riepilogo.csv", cca.CORRELATIONS: "correlazioni.csv", cca.WEIGHTS: "pesi.csv",
            cca.STRUCTURE: "carichi.csv", cca.CROSS: "carichi-incrociati.csv", cca.REDUNDANCY: "ridondanza.csv",
            cca.SCORE_TABLE: "punteggi.csv", cca.PROJECTED_TABLE: "proiezione.csv"}


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _adapter():
    return _load("canonical_adapter_smoke", ROOT / "tests" / "canonical_adapter.py")


def _verifier():
    return _load("canonical_verifica_smoke", DATA / "verifica.py")


def fill(dialog, options):
    """Write ``options`` through the widgets of the Canonical correlation editor."""
    editor = dialog.canonical

    def choose(box, value):
        box.setCurrentIndex(box.findData(value))

    editor.y.set_values([])
    editor.x.set_values(options[cca.X_VARIABLES])
    editor.y.set_values(options[cca.Y_VARIABLES])
    choose(editor.labels, options.get(cca.ROW_LABELS) or "")
    choose(editor.pairs, options.get(cca.PAIRS, 0))
    editor.scores.setChecked(bool(options.get(cca.SCORES, True)))
    editor.graph.setChecked(bool(options.get(cca.GRAPH)))
    if options.get(cca.GRAPH):
        choose(editor.graph_pair, options.get(cca.GRAPH_PAIR, 1))
    choose(editor.sheet, options.get(cca.SHEET) or "")
    if options.get(cca.SHEET):
        for name, column in options[cca.COLUMNS].items():
            for row in range(editor.mapping.rowCount()):
                if editor.mapping.item(row, 0).text() == name:
                    choose(editor.mapping.cellWidget(row, 2), column)
        if options.get(cca.SHEET_LABELS):
            choose(editor.sheet_labels, options[cca.SHEET_LABELS])


class CanonicalSmoke(Smoke):
    def __init__(self, folder, dark=False, size=None):
        super().__init__(folder)
        self.dark = dark
        self.size = size
        self.saved = None
        self.reference = None
        self.adapter = _adapter()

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

    def wait(self, window=None, timeout=300):
        window = window or self.window
        end = time.monotonic() + timeout
        while window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(.02)
        self.app.processEvents()
        self.expect(window.job is None, "a calculation is still running")

    def ask(self, command, script, wait=False):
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
                except Exception as error:
                    errors.append(error)
                    dialog.reject()

            QTimer.singleShot(0, drive)
            outcome = execute(dialog)
            if errors:
                raise errors[0]
            return outcome

        with mock.patch.object(AnalysisDialog, "exec", exec_):
            command()
            if wait:   # a refusal of the worker opens the dialog again while the calculation ends
                self.wait()
        self.expect(seen, "the analysis dialog did not open")
        return seen

    def save_as(self, command, path):
        with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), "")):
            command()
        self.expect(path.exists() and path.stat().st_size > 0, f"{path.name} was not written")

    def pick(self, dialog):
        from .labels import method_label
        dialog.query.setText(method_label(cca.METHOD))
        items = [dialog.methods.topLevelItem(group).child(row)
                 for group in range(dialog.methods.topLevelItemCount())
                 for row in range(dialog.methods.topLevelItem(group).childCount())]
        dialog._picked(next(item for item in items if item.data(0, Qt.ItemDataRole.UserRole) == cca.METHOD))

    def estimation_script(self, options):
        def script(dialog):
            from PySide6.QtTest import QTest
            from PySide6.QtWidgets import QApplication
            from .shortcuts_dialog import ShortcutsDialog
            self.pick(dialog)
            fill(dialog, {**options, cca.COLUMNS: {**options[cca.COLUMNS], "Y2": options[cca.COLUMNS]["Y1"]}})
            with mock.patch.object(cca, "estimate", side_effect=AssertionError("a fit in the dialog")):
                dialog.accept()
            self.expect(dialog.result is None and self.window.job is None and dialog.error_field == cca.COLUMNS
                        and dialog.tabs.currentIndex() == 2, "a duplicated projection map reached the worker")
            self.shot(dialog, "dialog-mappa-duplicata")
            self.note(f"refused in the dialog: {dialog.banner.text()}")
            fill(dialog, options)
            self.expect(not dialog.banner.isVisible(), "the correction did not clear the banner")
            for index, name in enumerate(("data", "options", "projection")):
                dialog.tabs.setCurrentIndex(index)
                self.shot(dialog, f"dialog-{name}")
            dialog.tabs.setCurrentIndex(0)
            dialog.canonical.x.list.setFocus()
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
            dialog.canonical.x.list.setFocus()
            QTest.keyClick(dialog.canonical.x.list, Qt.Key.Key_Return)
            self.expect(dialog.result is not None, f"Enter did not run the analysis: {dialog.banner.text()!r}")
            return dialog.result is not None
        return script

    def singular(self):
        """The singular recipe is refused by the worker; the dialog opens again with the reason on the Data page."""
        window = self.window
        window.open_sheet(("data", "singolare"))
        runs = len(window.project.runs)
        banners = []
        options = self.adapter.recipe("singolare")

        def refused(dialog):
            banners.append((dialog.banner.text(), dialog.error_field, dialog.tabs.currentIndex()))
            self.shot(dialog, "dialog-rango-insufficiente")
            return False

        def first(dialog):
            self.pick(dialog)
            fill(dialog, options)
            dialog.accept()
            if dialog.result is None:
                return refused(dialog)
            return True

        scripts = [first, refused]
        self.ask(window.actions["canonical_correlation"].trigger, lambda dialog: scripts.pop(0)(dialog), wait=True)
        self.expect(len(window.project.runs) == runs, "the singular recipe created a result")
        self.expect(banners and banners[0][1:] == (cca.X_VARIABLES, 0), f"singular refusal: {banners}")
        if banners:
            self.note(f"singular: {banners[0][0]}")
        return banners[0][0] if banners else ""

    def verify(self, candidate, label):
        expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
        tolerance = json.loads((DATA / "tolleranze.json").read_text(encoding="utf-8"))
        errors = []
        _verifier().compare(candidate, expected, "$", tolerance["assoluta"], tolerance["relativa"], errors)
        if errors:
            self.problem(f"verifier on {label}: FAIL " + "; ".join(sorted(errors)[:10]))
        else:
            self.note(f"verifier on {label}: PASS {len(expected)} casi")

    def export_tables(self, index, tables):
        """Every table the verifier reads, exported from the window as CSV and read back."""
        window = self.window
        window.open_sheet(("result", index))
        read = {}
        for title, name in EXPORTED.items():
            window.result_tabs.setCurrentIndex(list(tables).index(title))
            path = self.folder / name
            self.save_as(window.export, path)
            read[title] = pd.read_csv(path, keep_default_na=False, na_values=[""])
        return read

    def digits(self, index, tables):
        """Every stored digit of the correlations and the weights is on screen."""
        window = self.window
        window.open_sheet(("result", index))
        for title in (cca.CORRELATIONS, cca.WEIGHTS, cca.REDUNDANCY):
            window.result_tabs.setCurrentIndex(list(tables).index(title))
            model = window.result_tabs.currentWidget().model()
            frame = tables[title]
            for column, header in enumerate(frame.columns, 1):
                for row in range(len(frame)):
                    value = frame[header].iloc[row]
                    if isinstance(value, str) or pd.isna(value):
                        continue
                    shown = model.display_text(row, column)
                    try:
                        same = float(shown.replace(",", ".")) == float(value)
                    except ValueError:
                        same = False
                    self.expect(same, f"{title} {header} row {row} shown as {shown!r}, stored {value!r}")

    def without_refit(self, index):
        """Graph pair, projection sheet edit and undo: no new fit."""
        window = self.window
        run = window.project.runs[index]
        before = run.result.tables[cca.WEIGHTS].copy()
        fits = cca.STATS["fits"]
        with mock.patch.object(cca, "estimate", side_effect=AssertionError("a new fit")) as estimate:
            window.open_sheet(("data", "proiezione"))
            window.edit_cell("proiezione", 2, 3, "0.4")
            self.wait()
            status = window.project.runs[index].result.tables[cca.PROJECTED_TABLE]["Status"].iloc[2]
            self.expect(status == cca.PROJECTED, f"the completed projection row is {status}")
            window.undo()
            self.wait()

            def second_pair(dialog):
                dialog.canonical.graph_pair.setCurrentIndex(dialog.canonical.graph_pair.findData(2))
                dialog.accept()
                return True

            window.open_sheet(("result", index))
            self.ask(window.change_parameters, second_pair)
            self.wait()
            title = window.project.runs[index].result.figure.axes[0].get_title()
            self.expect("2" in title, f"the graph does not show pair 2: {title!r}")
            self.expect(not estimate.called, "a graph or projection change refitted")
        self.expect(cca.STATS["fits"] == fits, f"fits changed: {fits} -> {cca.STATS['fits']}")
        pd.testing.assert_frame_equal(window.project.runs[index].result.tables[cca.WEIGHTS], before, check_exact=True)
        self.note("projection sheet edit and undo, graph pair 2: no new fit")

    def recalculate(self, index):
        window = self.window
        fits = cca.STATS["fits"]
        projected = lambda: window.project.runs[index].result.tables[cca.PROJECTED_TABLE]["U1"].tolist()  # noqa
        before = projected()
        window.open_sheet(("data", "stima"))
        window.edit_cell("stima", 0, 1, "3.5")
        self.wait()
        changed = projected()
        self.expect(changed[0] != before[0] and cca.STATS["fits"] == fits + 1,
                    f"an estimation edit fitted {cca.STATS['fits'] - fits} times")
        window.undo()
        self.wait()
        self.expect(pd.Series(projected()).equals(pd.Series(before)), "undo did not restore the projection")
        self.note(f"estimation edit and undo: {cca.STATS['fits'] - fits} new fit, projection updated and restored")

    def run_language(self, language):
        from analisi.i18n import set_language
        from . import theme
        from .window import MainWindow
        self.language = language
        set_language(language)
        theme.install_qt_translations(self.app, language)
        first = language == LANGUAGES[0]
        cca.clear_cache()
        self.window = window = MainWindow()
        window.error = lambda error: self.problem(f"error shown: {error}")
        available = self.screen_rect(window)
        width, height = self.size or (1600, 1000)
        window.resize(min(width, available.width()), min(height, available.height()))
        window.show()
        theme.keep_on_screen(window)
        self.app.processEvents()
        try:
            window.project.add_tables({name: self.adapter.read(name) for name in SHEETS})
            window.project.dirty = False
            options = {**self.adapter.recipe("stima"), **EXTRA}
            window.open_sheet(("data", "stima"))
            started = time.perf_counter()
            self.ask(window.actions["canonical_correlation"].trigger, self.estimation_script(options))
            self.wait()
            run = window.project.runs[-1]
            self.note(f"stima + proiezione: calculated in {time.perf_counter() - started:.2f} s")
            self.expect(run.calculation_error is None and run.result is not None,
                        f"not calculated: {run.calculation_error}")
            index = window.project.runs.index(run)
            tables = run.result.tables
            banner = self.singular()
            candidate = self.adapter.cases(run.result, banner)
            self.verify(candidate, "the window's tables")
            self.expect(list(tables) == [cca.SUMMARY, cca.CORRELATIONS, cca.WEIGHTS, cca.STRUCTURE, cca.CROSS,
                                         cca.REDUNDANCY, cca.SCORE_TABLE, cca.PROJECTED_TABLE, cca.MAPPING_TABLE,
                                         cca.NOTES], f"sheets {list(tables)}")
            window.open_sheet(("result", index))
            for position, _name in enumerate(tables):
                window.result_tabs.setCurrentIndex(position)
                self.shot(window, f"page-{position + 1}")
            self.digits(index, tables)
            if first:
                exported = self.export_tables(index, tables)
                from_files = self.adapter.cases(exported, banner)
                self.verify(from_files, "the exported CSV files")
                (self.folder / "candidato-export.json").write_text(json.dumps(from_files, ensure_ascii=False,
                                                                              indent=1), encoding="utf-8")
                (self.folder / "candidato-finestra.json").write_text(json.dumps(candidate, ensure_ascii=False,
                                                                                indent=1), encoding="utf-8")
            window.open_sheet(("graph", index))
            self.expect(window.project.runs[index].result.figure is not None, "no graph")
            self.shot(window, "graph")
            if first:
                for suffix in ("png", "svg"):
                    self.save_as(window.export, self.folder / f"punteggi-canonici.{suffix}")
            self.without_refit(index)
            self.recalculate(index)
            if first:
                self.reference = [(run_.title, dict(run_.options),
                                   {name: frame.copy() for name, frame in run_.result.tables.items()})
                                  for run_ in window.project.runs]
                self.saved = self.folder / "correlazione-canonica.alab"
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
            cca.clear_cache()
            fits = cca.STATS["fits"]
            started = time.perf_counter()
            other.open_path(self.saved)
            self.wait(other)
            for index in range(len(self.reference)):
                other.open_sheet(("result", index))
                self.wait(other)
            self.note(f"reopened and recalculated in {time.perf_counter() - started:.2f} s, "
                      f"{cca.STATS['fits'] - fits} fit(s) with the fit cache emptied first")
            for title, options, tables in self.reference:
                matches = [run for run in other.project.runs if run.title == title and run.options == options]
                if not self.expect(len(matches) == 1, f"reopened: {len(matches)} results for {title} {options}"):
                    continue
                reopened = matches[0]
                if not self.expect(list(reopened.result.tables) == list(tables), f"reopened sheets of {title}"):
                    continue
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
        lines = [f"Trama Qt · Canonical correlation smoke · PySide6 {PYSIDE_VERSION} · platform "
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
    smoke = CanonicalSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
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
        print("Usage: python -m trama_qt.canonical_smoke FOLDER [--dark] [--size 1024x768]")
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
    print(f"Canonical correlation smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
