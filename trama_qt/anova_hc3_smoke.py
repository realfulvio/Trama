"""HC3 robust inference of the Multifactor ANOVA on the real Qt window:
``python -m trama_qt.anova_hc3_smoke FOLDER [--dark] [--size 1024x768] [--languages en,it]``.

Conventions of ``python -m trama_qt --smoke``: preferences in a temporary folder, synthetic data only, English then
Italian. In each language the two delivered CSV files are imported through File → Import (the text import dialog),
plus a synthetic worksheet of 50,000 rows with a 4 × 3 design. Analyze → Multifactor ANOVA is filled through its
widgets: Response, the two factors, order 2, ``Robust inference`` (hidden under Type I, shown again under Type III,
its note under HC3) and the planned contrast A0·B0 − A1·B2 through the real **Planned contrasts…** editor. Tab, F1
and Enter are checked in the dialog. The classical table and the robust sheets are exported from the window as CSV
and read back by ``tests/anova_hc3_adapter.py``; with the unit-leverage worksheet (status and row read from the
window, numeric robust sheets absent) they make ``risultato-finestra.json``, which the delivered ``verifica.py`` must
PASS. Then: every result page is recorded, shown cells keep every stored digit and Copy writes them; Type I with HC3
is refused on its field; a cell edit recalculates, Undo and Redo give back both results; the project is saved and
reopened with identical sheets; the 50,000-row recipe is timed through the window.

Writes into FOLDER: ``<lang>-*.png``; in the first language also the exported CSV files, ``risultato-finestra.json``
and ``ANOVA-HC3.alab``; ``report.txt`` and ``status.txt``. Exit code 0 on PASS, 1 on FAIL.
"""
from copy import deepcopy
import importlib.util
import json
import math
import os
from pathlib import Path
import subprocess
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
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog  # noqa: E402

from analisi import anova_hc3 as hc3  # noqa: E402
from analisi import anova_planned_contrasts as planned  # noqa: E402

from .smoke import LANGUAGES, Smoke  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tests" / "data" / "anova_hc3"
METHOD = "Multifactor ANOVA"
CLASSICAL = "ANOVA (type III)"
BIG_ROWS = 50_000


def _module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def big_frame():
    """50,000 rows, 4 × 3 cells of different sizes and spreads (seeded)."""
    rng = np.random.default_rng(20261212)
    a = rng.choice(["a1", "a2", "a3", "a4"], size=BIG_ROWS, p=[.4, .3, .2, .1])
    b = rng.choice(["b1", "b2", "b3"], size=BIG_ROWS, p=[.5, .3, .2])
    spread = 1 + (a == "a4") * 2 + (b == "b3")
    y = 10 + (a == "a2") * .3 + (b == "b2") * .2 + rng.normal(size=BIG_ROWS) * spread
    return pd.DataFrame({"A": a, "B": b, "Y": y})


def _choose(box, value):
    index = box.findData(value)
    if index >= 0:
        box.setCurrentIndex(index)
    return index >= 0


class AnovaHC3Smoke(Smoke):
    def __init__(self, folder, dark=False, size=None):
        super().__init__(folder)
        self.dark = dark
        self.size = size
        self.saved = None
        self.reference = None
        self.adapter = _module("anova_hc3_adapter_smoke", ROOT / "tests" / "anova_hc3_adapter.py")

    def note(self, text):
        self.notes.append(f"[{self.language}] {text}")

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

    # -- driving dialogs -------------------------------------------------------------------------------
    def ask(self, command, script):
        """Run ``command``; the analysis dialog it opens runs ``script`` instead of waiting for clicks."""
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

    def import_csv(self, path):
        """File → Import of a text file: the import dialog proposes the columns, Import accepts them."""
        from .text_import import TextImportDialog

        def accept(dialog):
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result is not None else QDialog.DialogCode.Rejected

        with mock.patch.object(TextImportDialog, "exec", accept):
            self.window.open_path(path, import_data=True)
        self.wait()

    @staticmethod
    def contrast(editor):
        editor.add_contrast()
        editor.name.setText(hc3_name())
        editor._renamed(hc3_name())
        while len(editor.contrast()["weights"]) < 2:
            editor.add_weight()
        for row, (a, b, text) in enumerate((("A0", "B0", "1"), ("A1", "B2", "-1"))):
            editor.set_level(row, "A", a)
            editor.set_level(row, "B", b)
            editor.set_coefficient(row, text)
        return editor.validate(show=True)

    def fill(self, dialog, robust=hc3.HC3):
        factors = dialog.controls["Factors"][1]
        for row in range(factors.count()):
            item = factors.item(row)
            item.setCheckState(Qt.CheckState.Checked if item.text() in ("A", "B") else Qt.CheckState.Unchecked)
        _choose(dialog.controls["Response"][1], "Y")
        dialog.controls["Interaction order"][1].setText("2")
        _choose(dialog.controls[hc3.KEY][1], robust)
        self.app.processEvents()

    def first_dialog(self, dialog):
        from PySide6.QtTest import QTest
        from .shortcuts_dialog import ShortcutsDialog
        self.fill(dialog)
        robust = dialog.controls[hc3.KEY][1]
        kind = dialog.controls["Sums of squares"][1]
        dialog.tabs.setCurrentIndex(1)
        page = dialog.tabs.widget(1)
        if hasattr(page, "ensureWidgetVisible"):
            page.ensureWidgetVisible(robust)
        self.app.processEvents()
        self.expect(not robust.isHidden() and not dialog.anova.robust_note.isHidden(),
                    "Robust inference or its note is hidden under Type III and HC3")
        self.shot(dialog, "dialog-options-hc3")
        _choose(kind, "Type I")
        self.app.processEvents()
        self.expect(robust.isHidden() and hc3.KEY not in dialog.options(), "Robust inference shown under Type I")
        self.shot(dialog, "dialog-type-i")
        _choose(kind, "Type III")
        self.app.processEvents()
        self.expect(not robust.isHidden() and robust.currentData() == hc3.HC3, "HC3 lost after Type I and back")
        panel = dialog.controls[planned.CONTRASTS][1]
        self.ask_editor(panel)
        if hasattr(page, "ensureWidgetVisible"):
            page.ensureWidgetVisible(panel)
        self.shot(dialog, "dialog-contrasts")
        options = dialog.anova.canonical(dialog.options())
        self.expect(options.get(hc3.KEY) == hc3.HC3 and options.get(planned.CONTRASTS),
                    f"the dialog wrote {options}")
        robust.setFocus()
        focus = dialog.focusWidget()
        QTest.keyClick(focus, Qt.Key.Key_Tab)
        self.expect(dialog.focusWidget() is not focus, "Tab did not move the focus")
        self.expect(dialog.run_button.isDefault(), "Run is not the default button")
        seen = []

        def close_shortcuts():
            shown = QApplication.activeModalWidget()
            seen.append(isinstance(shown, ShortcutsDialog))
            if isinstance(shown, QDialog) and shown is not dialog:
                shown.reject()
        dialog.activateWindow()
        self.app.processEvents()
        QTimer.singleShot(150, close_shortcuts)
        QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_F1)
        QTest.qWait(250)
        self.expect(seen == [True], f"F1 did not open the keyboard shortcuts ({seen}, active "
                                    f"{type(QApplication.activeWindow()).__name__})")
        self.expect(dialog.isVisible(), "F1 closed the dialog")
        dialog.controls["Interaction order"][1].setFocus()
        QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_Return)
        self.expect(dialog.result is not None, f"Enter did not run the analysis: {dialog.banner.text()!r}")
        return dialog.result is not None

    def ask_editor(self, panel):
        """The real Planned contrasts… editor, driven through its API."""
        from .planned_contrasts import ContrastEditor
        with mock.patch.object(ContrastEditor, "exec", lambda editor: self._editor_exec(editor)):
            panel.open_editor()

    def _editor_exec(self, editor):
        editor.show()
        self.app.processEvents()
        accepted = self.contrast(editor)
        self.expect(accepted, f"the contrast was refused: {editor.weights_error.text()}")
        self.shot(editor, "contrast-editor")
        editor.accept()
        return QDialog.DialogCode.Accepted if editor.result_state is not None else QDialog.DialogCode.Rejected

    def analyse(self, sheet, script):
        window = self.window
        window.open_sheet(("data", sheet))
        self.ask(lambda: window.analyze(method=METHOD), script)
        self.wait()
        run = window.project.runs[-1]
        self.expect(run.calculation_error is None and run.result is not None,
                    f"{sheet} not calculated: {run.calculation_error}")
        return len(window.project.runs) - 1

    def recipe_dialog(self, options):
        """A script that sets the dialog through its widgets and the contrast editor, then runs."""
        def script(dialog):
            self.fill(dialog, options.get(hc3.KEY, hc3.HC3))
            if options.get("Sums of squares"):
                _choose(dialog.controls["Sums of squares"][1], options["Sums of squares"])
            if options.get(planned.CONTRASTS):
                self.ask_editor(dialog.controls[planned.CONTRASTS][1])
            dialog.accept()
            return True
        return script

    # -- reading the window ----------------------------------------------------------------------------
    def exported(self, index, case):
        """The classical and robust sheets exported from the window as CSV, read back as frames."""
        window = self.window
        window.open_sheet(("result", index))
        tables = window.project.runs[index].result.tables
        frames = {}
        for title in (CLASSICAL, *hc3.SHEETS):
            if title not in tables:
                continue
            window.result_tabs.setCurrentIndex(list(tables).index(title))
            self.app.processEvents()
            path = self.folder / f"{case}-{title.replace(' ', '-').lower()}.csv"
            self.save_as(window.export, path)
            frames[title] = pd.read_csv(path, dtype=object, keep_default_na=False)
        return frames

    def digits_and_copy(self, index):
        """The shown numeric cells of the robust sheets keep every stored digit, and Copy writes them."""
        window = self.window
        window.open_sheet(("result", index))
        tables = window.project.runs[index].result.tables
        for title in (hc3.WALD_SHEET, hc3.CONTRAST_SHEET):
            window.result_tabs.setCurrentIndex(list(tables).index(title))
            self.app.processEvents()
            view = window.result_tabs.currentWidget()
            model = view.model()
            frame = tables[title]
            for row in range(len(frame)):
                for column, header in enumerate(frame.columns, 1):
                    value = frame[header].iloc[row]
                    if isinstance(value, str) or not np.isfinite(float(value)):
                        continue
                    text = model.display_text(row, column).replace("−", "-")
                    shown = text.replace(".", "").replace(",", ".") \
                        if self.language == "it" and float(value).is_integer() and abs(float(value)) >= 1000 \
                        else text.replace(",", ".")
                    try:
                        same = float(shown) == float(value)
                    except ValueError:
                        same = False
                    self.expect(same, f"{title} · {header} shown as {text!r}, stored {value!r}")
            header = "F" if title == hc3.WALD_SHEET else "SE"
            column = list(frame.columns).index(header) + 1
            view.setCurrentIndex(model.index(0, column))
            view.copy()
            lines = QApplication.clipboard().text().splitlines()
            if self.expect(lines, "Copy left the clipboard empty"):
                copied = lines[-1].replace(",", ".")
                self.expect(float(copied) == float(frame[header].iloc[0]) and copied == repr(float(frame[header].iloc[0])),
                            f"{title} {header} copied as {copied!r}")

    def pages(self, index, stem):
        window = self.window
        window.open_sheet(("result", index))
        tables = window.project.runs[index].result.tables
        for title in (CLASSICAL, *hc3.SHEETS):
            if title in tables:
                window.result_tabs.setCurrentIndex(list(tables).index(title))
                self.app.processEvents()
                self.app.processEvents()  # a narrow window swaps the tab bar for a list one cycle later
                self.shot(window, f"{stem}-{title.replace(' ', '-').lower()}")

    def refuse_type_one(self):
        """Type I with HC3 never reaches the worker: Robust inference is hidden, a hand-made recipe is refused."""
        from .analysis_dialog import AnalysisDialog
        window = self.window
        options = {**self.adapter.recipe(), "Sums of squares": "Type I"}
        frame = window.project.tables["sbilanciata"].frame(mask_excluded=True)
        dialog = AnalysisDialog(window, frame, current=(METHOD, deepcopy(options)), only=METHOD)
        try:
            dialog.show()
            self.app.processEvents()
            self.expect(dialog.controls[hc3.KEY][1].isHidden(), "Robust inference shown for a Type I recipe")
            self.expect(hc3.KEY not in dialog.anova.canonical(dialog.options()), "a hidden HC3 reached the recipe")
            with mock.patch("analisi.workbench.analyse", side_effect=AssertionError("calculated in the dialog")):
                try:
                    dialog.anova.check(options)
                except Exception as error:  # noqa: BLE001 - the FieldError is the expected outcome
                    self.expect(getattr(error, "field", None) == hc3.KEY, f"Type I + HC3 refused on {error!r}")
                    self.note(f"Type I + HC3 refused: {dialog.anova.message(error)}")
                else:
                    self.problem("Type I + HC3 was accepted by the dialog check")
        finally:
            dialog.reject()
            dialog.deleteLater()

    def undo_redo(self, index):
        window = self.window
        def f_value():
            return float(window.project.runs[index].result.tables[hc3.WALD_SHEET]["F"].iloc[0])
        before = f_value()
        window.open_sheet(("data", "sbilanciata"))
        column = list(window.project.tables["sbilanciata"].frame(mask_excluded=True).columns).index("Y")
        self.expect(window.edit_cell("sbilanciata", 0, column, "30"), "the cell edit was refused")
        self.wait()
        window.open_sheet(("result", index))
        self.wait()
        edited = f_value()
        self.expect(edited != before, "a cell edit did not recalculate the robust test")
        window.undo()
        self.wait()
        window.open_sheet(("result", index))
        self.wait()
        self.expect(f_value() == before, "Undo did not give back the robust test")
        window.undo(redo=True)
        self.wait()
        window.open_sheet(("result", index))
        self.wait()
        self.expect(f_value() == edited, "Redo did not give back the edited robust test")
        window.undo()
        self.wait()
        window.open_sheet(("result", index))
        self.wait()
        self.note(f"edit, Undo, Redo: F(A) {before!r} → {edited!r} → {before!r} → {edited!r} → {f_value()!r}")

    def run_language(self, language, *, first):
        from analisi.i18n import set_language
        from . import theme
        from .window import MainWindow
        self.language = language
        set_language(language)
        theme.install_qt_translations(self.app, language)
        theme.apply(self.app, dark=self.dark)
        self.window = window = MainWindow()
        window.error = lambda error: self.problem(f"error shown: {error}")
        available = self.screen_rect(window)
        width, height = self.size or (1600, 1000)
        window.resize(min(width, available.width()), min(height, available.height()))
        window.show()
        theme.keep_on_screen(window)
        self.app.processEvents()
        try:
            for name in ("sbilanciata", "leva-unitaria"):
                self.import_csv(DATA / f"{name}.csv")
            self.expect({"sbilanciata", "leva-unitaria"} <= set(window.project.tables),
                        f"imported worksheets: {list(window.project.tables)}")
            window.project.add_tables({"grande": big_frame()})
            window.project.dirty = False
            started = time.perf_counter()
            index = self.analyse("sbilanciata", self.first_dialog)
            self.note(f"sbilanciata through the dialog: {time.perf_counter() - started:.2f} s (dialog included)")
            run = window.project.runs[index]
            names = list(run.result.tables)
            self.expect([name for name in names if name in hc3.SHEETS]
                        == [hc3.SUMMARY_SHEET, hc3.WALD_SHEET, hc3.CONTRAST_SHEET], f"sheets {names}")
            lonely = self.analyse("leva-unitaria", self.recipe_dialog(self.adapter.recipe()))
            frames = {"unbalanced": self.exported(index, "sbilanciata") if first else
                      self.adapter.table_frames(run.result.tables),
                      "unit_leverage": self.exported(lonely, "leva-unitaria") if first else
                      self.adapter.table_frames(window.project.runs[lonely].result.tables)}
            found = {key: self.adapter.case(value) for key, value in frames.items()}
            self.expect(found["unit_leverage"].get("unit_leverage_rows") == [22],
                        f"unit leverage rows {found['unit_leverage'].get('unit_leverage_rows')}")
            path = self.folder / ("risultato-finestra.json" if first else f"risultato-finestra-{language}.json")
            path.write_text(json.dumps(found, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
            passed, output = self.adapter.check(path)
            self.expect(passed, f"verifica.py on the window: {output}")
            self.note(f"verifica.py on {'the CSV exported from' if first else 'the tables of'} the window: {output}")
            self.digits_and_copy(index)
            self.pages(index, "sbilanciata")
            self.pages(lonely, "leva-unitaria")
            summary = window.project.runs[lonely].result.tables[hc3.SUMMARY_SHEET]["Value"]
            self.note(f"leva-unitaria: status {summary['Status']}, rows {summary['Rows with unit leverage']}; "
                      f"classical F(A) {float(window.project.runs[lonely].result.tables[CLASSICAL]['F'].iloc[0])!r}")
            self.refuse_type_one()
            started = time.perf_counter()
            big = self.analyse("grande", self.recipe_dialog({hc3.KEY: hc3.HC3}))
            self.note(f"grande ({BIG_ROWS:,} rows, 4 × 3) with HC3 through the window: "
                      f"{time.perf_counter() - started:.2f} s (dialog included)")
            self.pages(big, "grande")
            if first:
                self.reference = {position: {name: frame.copy() for name, frame in item.result.tables.items()}
                                  for position, item in enumerate(window.project.runs) if item.result is not None}
            self.undo_redo(index)
            if first:
                self.saved = self.folder / "ANOVA-HC3.alab"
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
            for position, reference in self.reference.items():
                other.open_sheet(("result", position))  # a reopened project calculates each result on first view
                self.wait(other)
                reopened = other.project.runs[position]
                self.expect(reopened.options.get(hc3.KEY) == hc3.HC3, f"run {position + 1} reopened without HC3")
                for name, frame in reference.items():
                    try:
                        pd.testing.assert_frame_equal(reopened.result.tables[name], frame, obj=name, check_exact=True)
                    except (AssertionError, KeyError) as error:
                        self.problem(f"reopened run {position + 1} {name} differs: {error}")
            self.note(f"reopened and recalculated in {time.perf_counter() - started:.2f} s, identical sheets "
                      f"({len(other.project.runs)} analyses)")
            other.open_sheet(("result", 0))
            tables = other.project.runs[0].result.tables
            other.result_tabs.setCurrentIndex(list(tables).index(hc3.WALD_SHEET))
            self.app.processEvents()
            self.shot(other, "reopened-wald")
        finally:
            other.project.dirty = False
            other.close()
            other.deleteLater()
            self.app.processEvents()

    def report(self):
        screen = self.app.primaryScreen()
        geometry = screen.availableGeometry() if screen else QRect()
        lines = [f"Trama Qt · ANOVA HC3 smoke · PySide6 {PYSIDE_VERSION} · platform {self.app.platformName()} · "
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


def hc3_name():
    return "A0 B0 − A1 B2"


def _size(text):
    if not text:
        return None
    width, _, height = text.lower().partition("x")
    return int(width), int(height)


def run(folder, languages=LANGUAGES, dark=False, size=None):
    from analisi.i18n import active_language, set_language
    from . import theme
    smoke = AnovaHC3Smoke(folder, dark, _size(size) if isinstance(size, str) else size)
    previous = active_language()
    try:
        for index, language in enumerate(languages):
            smoke.run_language(language, first=index == 0)
    finally:
        set_language(previous)
        theme.install_qt_translations(smoke.app, previous)
    return smoke.report()


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    size = argv[argv.index("--size") + 1] if "--size" in argv and argv.index("--size") + 1 < len(argv) else None
    languages = (argv[argv.index("--languages") + 1].split(",")
                 if "--languages" in argv and argv.index("--languages") + 1 < len(argv) else LANGUAGES)
    skip = {size, ",".join(languages)}
    folders = [argument for argument in argv if not argument.startswith("--") and argument not in skip]
    if len(folders) != 1:
        print("Usage: python -m trama_qt.anova_hc3_smoke FOLDER [--dark] [--size 1024x768] [--languages en,it]")
        return 2
    dark = "--dark" in argv
    with tempfile.TemporaryDirectory() as config, \
            mock.patch.dict(os.environ, {"APPDATA": config, "XDG_CONFIG_HOME": config, "HOME": config}):
        from PySide6.QtGui import QGuiApplication
        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
        app = QApplication.instance() or QApplication([sys.argv[0]])
        app.setApplicationName("Trama")
        import matplotlib
        matplotlib.use("QtAgg")
        from . import theme
        theme.load_fonts()
        theme.apply(app, dark=dark)
        Path(folders[0]).mkdir(parents=True, exist_ok=True)
        status = run(folders[0], languages=tuple(languages), dark=dark, size=size)
    print(f"ANOVA HC3 smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
