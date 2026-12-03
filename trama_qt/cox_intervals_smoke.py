"""Cox regression on intervals (start, stop] on the real Qt window:
``python -m trama_qt.cox_intervals_smoke FOLDER [--dark] [--size 1600x1000]``.

Conventions of ``python -m trama_qt --smoke`` (``trama_qt/smoke.py``): the real screen, preferences in a temporary
folder, synthetic data only, English then Italian. In each language it opens ``tests/data/cox-intervals/intervalli.csv``
and, in the Cox dialog, chooses Intervals: the same column as Start and Stop and Exact ties are refused on their
control, then the robust fit with two strata runs. It records the dialog and every result page, edits a covariate,
excludes a cell and undoes (automatic recalculation), saves the project and reopens it in a new window, opens a project
saved by the base version with a single-time Cox recipe (sheets identical to the base, bit for bit) and runs the four
invalid cases of the packet, whose error names the subject in the reopened dialog.

In the first language it also runs the five reference fits of the packet through the window, exports their
Coefficients, Model and Risk sets pages to CSV as the user would, assembles ``risultato.json`` from those files and
checks it with ``tests/data/cox-intervals/verifica.py``.

Writes into FOLDER: ``<lang>-*.png`` (as drawn at this scale); in the first language also ``cox-intervalli.alab``,
``risultato.json`` and the exported CSV files under ``export/``; ``report.txt`` and ``status.txt``. Exit code 0 on
PASS, 1 on FAIL.
"""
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

import pandas as pd  # noqa: E402
from PySide6 import __version__ as PYSIDE_VERSION  # noqa: E402
from PySide6.QtCore import QRect, Qt  # noqa: E402
from PySide6.QtWidgets import QDialog, QFileDialog  # noqa: E402

from analisi import cox_intervals as ci, cox_outputs as cox  # noqa: E402

from .smoke import LANGUAGES, Smoke  # noqa: E402

DATA = Path(__file__).resolve().parent.parent / "tests" / "data" / "cox-intervals"
EXPECTED = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))
COLUMNS = {"Time": "Fine", "Event": "Evento", "Predictors": ["X", "Arm"], "Categorical predictors": ["Arm"]}
RECIPE = {**COLUMNS, ci.FORMAT: ci.INTERVALS, ci.SUBJECT: "ID", ci.START: "Inizio", "Strata": "Sito",
          "Event value": "1", "Censor value": "0"}
CASES = (("intervalli_breslow", "intervalli", "Breslow", ci.MODEL_SE),
         ("intervalli_efron", "intervalli", "Efron", ci.MODEL_SE),
         ("intervalli_robusto", "intervalli", "Efron", ci.ROBUST_SE),
         ("singoli_efron", "singoli", "Efron", ci.MODEL_SE),
         ("spezzati_efron", "spezzati", "Efron", ci.MODEL_SE))
TERMS = {"X": "X", "Arm [B]": "ArmB"}


def choose(dialog, name, value):
    control = dialog.controls[name][1]
    control.setCurrentIndex(control.findData(value))


def pick(dialog, name, names):
    box = dialog.controls[name][1]
    for index in range(box.count()):
        item = box.item(index)
        item.setCheckState(Qt.CheckState.Checked if item.text() in names else Qt.CheckState.Unchecked)


def legacy_distance(value, saved):
    """Units in the last place between a reopened cell and the base one; ``None`` when they cannot match.

    The base sheets were computed on Linux. Another BLAS or another order of the sums (Windows) moves the last
    bits, so the check accepts 64 ulp and the report says whether the cells are identical."""
    if value == saved or (isinstance(value, float) and isinstance(saved, float)
                          and math.isnan(value) and math.isnan(saved)):
        return 0
    if isinstance(value, (int, float)) and isinstance(saved, (int, float)) and math.isfinite(saved):
        return round(abs(value - saved) / math.ulp(saved)) if saved else None
    return None


LEGACY_ULP = 64


def _number(text):
    """A count or a time as the packet writes it: whole values as integers (the CSV writes ``49.0``)."""
    value = float(text)
    return int(value) if value.is_integer() else value


def candidate_case(folder):
    """One packet case from the CSV pages exported by the window."""
    coefficients = pd.read_csv(folder / "coefficients.csv", index_col=0)
    model = pd.read_csv(folder / "model.csv", index_col=0, dtype=str)["Value"]
    risk = pd.read_csv(folder / "risk-sets.csv", index_col=0, dtype={"Stratum": str})
    return {"riepilogo": {"soggetti": _number(model["Subjects"]), "intervalli": _number(model["Intervals"]),
                          "eventi": _number(model["Events"]), "loglik0": float(model["Log likelihood (null model)"]),
                          "loglik": float(model["Log likelihood"])},
            "coefficienti": [{"termine": TERMS[name], "beta": float(row["Estimate"]), "se": float(row["SE"]),
                              "hr": float(row["Exp(estimate)"]), "ci_low": float(row["Exp CI 95% low"]),
                              "ci_high": float(row["Exp CI 95% high"])} for name, row in coefficients.iterrows()],
            "rischio": [{"strato": str(row["Stratum"]), "tempo": _number(str(row["Time"])),
                         "a_rischio": _number(str(row["At risk"])), "eventi": _number(str(row["Events"])),
                         "H0": float(row["Baseline cumulative hazard"])} for _, row in risk.iterrows()]}


class IntervalsSmoke(Smoke):
    def __init__(self, folder, dark=False, size=(1600, 1000)):
        super().__init__(folder)
        self.dark = dark
        self.size = size
        self.saved = None
        self.reference = None

    def note(self, text):
        self.notes.append(f"[{self.language}] {text}")

    def passed(self, problems, text):
        """Write ``text`` only when no problem was added since ``problems``."""
        if len(self.problems) == problems:
            self.note(text)

    def expect(self, condition, text):
        if not condition:
            self.problem(text)
        return bool(condition)

    def shot(self, widget, name):
        from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
        for canvas in widget.findChildren(FigureCanvasQTAgg):
            if canvas.isVisible():
                canvas.draw()
        end = time.monotonic() + .25
        while time.monotonic() < end:
            self.app.processEvents()
            time.sleep(.01)
        super().shot(widget, name)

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
        return seen

    def save_as(self, command, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), "")):
            command()
        self.expect(path.exists() and path.stat().st_size > 0, f"{path.name} was not written")

    # -- the dialog ------------------------------------------------------------------------------------
    def dialog_script(self, dialog):
        from analisi.i18n import tr
        from .labels import method_label
        dialog.query.setText(method_label(cox.METHOD))
        items = [dialog.methods.topLevelItem(group).child(row)
                 for group in range(dialog.methods.topLevelItemCount())
                 for row in range(dialog.methods.topLevelItem(group).childCount())]
        dialog._picked(next(item for item in items if item.data(0, Qt.ItemDataRole.UserRole) == cox.METHOD))
        self.expect(dialog.controls[ci.FORMAT][1].currentData() == ci.SINGLE, "the format does not start on Single")
        self.expect(dialog.cox_intervals_note.isHidden(), "the interval banner shows with Single time")
        self.shot(dialog, "dialog-single")
        choose(dialog, ci.FORMAT, ci.INTERVALS)
        self.app.processEvents()
        self.expect(dialog.rows["Time"][0].text() == tr("coxint.field.stop"),
                    f"the Time caption is {dialog.rows['Time'][0].text()!r}")
        for name, value in (("Time", "Fine"), ("Event", "Evento"), (ci.SUBJECT, "ID"), (ci.START, "Fine"),
                            ("Strata", "Sito"), ("Ties", "Efron"), (ci.VARIANCE, ci.ROBUST_SE)):
            choose(dialog, name, value)
        pick(dialog, "Predictors", {"X", "Arm"})
        pick(dialog, "Categorical predictors", {"Arm"})
        # The same column as Start and Stop is refused on the Stop control.
        dialog.accept()
        self.expect(dialog.result is None and dialog.error_field == "Time",
                    f"Start = Stop was not refused on Stop: {dialog.error_field!r}")
        self.shot(dialog, "dialog-error-same-column")
        self.note(f"refused in the dialog: {dialog.banner.text()}")
        choose(dialog, ci.START, "Inizio")
        # Exact ties are not available on intervals: refused on Ties, the choice kept.
        choose(dialog, "Ties", "Exact (conditional)")
        dialog.accept()
        self.expect(dialog.result is None and dialog.error_field == "Ties"
                    and dialog.controls["Ties"][1].currentData() == "Exact (conditional)",
                    "Exact ties on intervals were not refused on Ties with the method kept")
        self.shot(dialog, "dialog-error-exact")
        self.note(f"refused in the dialog: {dialog.banner.text()}")
        choose(dialog, "Ties", "Efron")
        self.shot(dialog, "dialog-options")
        dialog.banner.hide()
        dialog.focus_field(ci.FORMAT)
        self.shot(dialog, "dialog")
        dialog.accept()
        self.expect(dialog.result is not None, f"the corrected dialog was refused: {dialog.banner.text()!r}")
        return True

    # -- one language ----------------------------------------------------------------------------------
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
        window.resize(min(self.size[0], available.width()), min(self.size[1], available.height()))
        window.show()
        theme.keep_on_screen(window)
        self.app.processEvents()
        try:
            window.open_path(DATA / "intervalli.csv")
            self.wait()
            title = window.selected[1]
            started = time.perf_counter()
            self.ask(window.actions["analyze"].trigger, self.dialog_script)
            self.wait()
            run = window.project.runs[-1]
            index = window.project.runs.index(run)
            self.note(f"calculation (85 intervals, 49 subjects, 2 strata, robust SE): "
                      f"{time.perf_counter() - started:.2f} s")
            self.expect(run.calculation_error is None and run.result is not None,
                        f"not calculated: {run.calculation_error}")
            self.expect(run.options[ci.FORMAT] == ci.INTERVALS and run.options[ci.VARIANCE] == ci.ROBUST_SE,
                        f"recipe {run.options}")
            tables = run.result.tables
            self.expect(list(tables) == [ci.COEFFICIENTS, ci.MODEL, ci.REFERENCES, ci.RISK_SHEET, ci.STRATA_SHEET,
                                         ci.NOTES_SHEET], f"sheets {list(tables)}")
            expected = EXPECTED["intervalli_robusto"]["coefficienti"][0]["se"]
            se = float(tables[ci.COEFFICIENTS].loc["X", "SE"])
            self.expect(math.isclose(se, expected, rel_tol=1e-7), f"robust SE of X {se!r} differs from R {expected!r}")
            self.note(f"robust SE of X {se!r} (R {expected!r})")
            window.open_sheet(("result", index))
            for position, name in enumerate(tables):
                window.result_tabs.setCurrentIndex(position)
                self.shot(window, "page-" + name.lower().replace(" ", "-"))
            if first:
                self.saved = self.folder / "cox-intervalli.alab"
                window.project.save(self.saved)
                self.reference = {name: frame.copy() for name, frame in tables.items()}
            self.recalculate(title, index)
            self.reopen()
            self.legacy()
            self.invalid()
            if first:
                self.reference_cases()
        except Exception:  # noqa: BLE001 - the report must say what broke, then the next language runs.
            self.problem("stopped:\n" + traceback.format_exc())
        finally:
            for session in getattr(window, "sessions", ()):
                session.project.dirty = False
            window.project.dirty = False
            window.close()
            window.deleteLater()
            self.app.processEvents()

    def recalculate(self, title, index):
        problems = len(self.problems)
        window = self.window
        project = window.project
        before = project.runs[index].result.tables[ci.COEFFICIENTS].copy()
        window.open_sheet(("data", title))
        window.edit_cell(title, 0, 4, "1.5")  # a covariate of the first interval
        self.wait()
        changed = project.runs[index].result.tables[ci.COEFFICIENTS]
        data = pd.read_csv(DATA / "intervalli.csv")
        data["X"] = data["X"].astype(float)
        data.loc[0, "X"] = 1.5
        direct = ci.cox_intervals_result(data, project.runs[index].options).tables[ci.COEFFICIENTS]
        self.expect(changed.equals(direct) and not changed.equals(before),
                    "editing a covariate did not refit the model")
        window.undo()
        self.wait()
        self.expect(project.runs[index].result.tables[ci.COEFFICIENTS].equals(before),
                    "undo did not restore the coefficients")
        self.passed(problems, "editing a covariate refitted the model; undo restored it bit for bit")
        problems = len(self.problems)
        # An excluded cell drops the whole subject and lists it.
        window.open_sheet(("data", title))
        subject = str(project.tables[title].frame()["ID"].iat[2])
        window.sheet.setCurrentIndex(window.sheet.model().index(2, 4))
        window.toggle_exclusion()
        self.wait()
        tables = project.runs[index].result.tables
        excluded = tables.get(ci.EXCLUDED_SHEET)
        if self.expect(excluded is not None, f"no Excluded subjects sheet after excluding a cell: {list(tables)}"):
            listed = excluded["Subject"].tolist(), excluded["Problem"].tolist()
            self.expect(listed == ([subject], [ci.EXCLUDED_CELL]), f"excluded subjects {excluded.to_dict('list')}")
            window.open_sheet(("result", index))
            window.result_tabs.setCurrentIndex(list(tables).index(ci.EXCLUDED_SHEET))
            self.shot(window, "page-excluded-subjects")
            self.passed(problems, f"excluding the X cell of row 3 left out subject {subject} "
                      f"({int(tables[ci.MODEL].loc['Subjects', 'Value'])} subjects)")
        window.undo()
        self.wait()
        self.expect(project.runs[index].result.tables[ci.COEFFICIENTS].equals(before),
                    "undo of the exclusion did not restore the coefficients")

    def reopen(self):
        from .window import MainWindow
        if self.saved is None:
            return
        problems = len(self.problems)
        other = MainWindow()
        other.error = lambda error: self.problem(f"error shown on reopen: {error}")
        other.show()
        try:
            other.open_path(self.saved)
            self.wait(other)
            other.open_sheet(("result", 0))
            self.wait(other)
            reopened = other.project.runs[0]
            for name, frame in self.reference.items():
                try:
                    pd.testing.assert_frame_equal(reopened.result.tables[name], frame, check_exact=True, obj=name)
                except AssertionError as error:
                    self.problem(f"reopened {name} differs: {error}")
            self.shot(other, "reopened")
            self.passed(problems, "saved project reopened with identical sheets")
        finally:
            other.project.dirty = False
            other.close()
            other.deleteLater()
            self.app.processEvents()

    def legacy(self):
        """A project saved by the base version, single-time recipe without the new keys."""
        from .window import MainWindow
        problems = len(self.problems)
        other = MainWindow()
        other.error = lambda error: self.problem(f"error shown on the legacy project: {error}")
        other.show()
        try:
            other.open_path(DATA / "legacy-singolo.alab")
            self.wait(other)
            other.open_sheet(("result", 0))
            self.wait(other)
            run = other.project.runs[0]
            self.expect(ci.FORMAT not in run.options, f"the legacy recipe gained keys: {run.options}")
            reference = json.loads((DATA / "legacy-singolo-base.json").read_text(encoding="utf-8"))
            self.expect(list(run.result.tables) == list(reference), f"legacy sheets {list(run.result.tables)}")
            worst = 0
            for name, stored in reference.items():
                frame = run.result.tables[name]
                self.expect(list(map(str, frame.columns)) == stored["columns"] and list(frame.index) == stored["index"],
                            f"legacy {name}: other rows or columns than the base version")
                distances = [legacy_distance(value, saved)
                             for row, saved_row in zip(frame.itertuples(index=False), stored["data"], strict=True)
                             for value, saved in zip(row, saved_row, strict=True)]
                bad = [d for d in distances if d is None or d > LEGACY_ULP]
                self.expect(not bad, f"legacy {name} differs from the base version beyond {LEGACY_ULP} ulp")
                worst = max([worst, *(d for d in distances if d is not None)])
            self.shot(other, "legacy-single-time")
            same = "bit for bit" if worst == 0 else f"within {worst} ulp of the base computed on Linux"
            self.passed(problems, "project saved by the base version (single time) reopened with the base "
                                  f"sheets, {same}")
        finally:
            other.project.dirty = False
            other.close()
            other.deleteLater()
            self.app.processEvents()

    def invalid(self):
        from .analysis_dialog import AnalysisDialog
        frame = pd.read_csv(DATA / "invalidi.csv")
        window = self.window
        for case, part in frame.groupby("Caso", sort=False):
            source = self.folder / "invalid" / f"{case}.csv"
            source.parent.mkdir(exist_ok=True)
            part.drop(columns="Caso").to_csv(source, index=False)
            window.open_path(source)
            self.wait()
            title = window.selected[1]
            seen = []

            def exec_(dialog, case=case, seen=seen):
                seen.append((dialog.error_field, dialog.banner.text()))
                dialog.show()
                self.app.processEvents()
                if case == "sovrapposto":
                    self.shot(dialog, "dialog-error-overlap")
                return QDialog.DialogCode.Rejected

            candidate = window.project.candidate(title, cox.METHOD, dict(RECIPE, Ties="Efron"))
            with mock.patch.object(AnalysisDialog, "exec", exec_):
                window.calculate_candidate(candidate, window.project.tables[title].frame(mask_excluded=True), None)
                self.wait()
            subject = EXPECTED["invalidi"][case]["id"]
            published = [run for run in window.project.runs if run.result is not None and run.title == title]
            self.expect(seen and f'"{subject}"' in seen[0][1] and not published,
                        f"{case}: error {seen!r}, published {len(published)}")
            if seen:
                self.note(f"{case}: refused on {seen[0][0]!r}: {seen[0][1]}")

    def reference_cases(self):
        """The packet fits through the window, pages exported to CSV, checked by verifica.py."""
        window = self.window
        result = {}
        for case, name, ties, variance in CASES:
            window.open_path(DATA / f"{name}.csv")
            self.wait()
            title = window.selected[1]
            candidate = window.project.candidate(title, cox.METHOD, dict(RECIPE, Ties=ties, **{ci.VARIANCE: variance}))
            window.calculate_candidate(candidate, window.project.tables[title].frame(mask_excluded=True), None)
            self.wait()
            index = len(window.project.runs) - 1
            run = window.project.runs[index]
            if not self.expect(run.result is not None, f"{case}: not calculated: {run.calculation_error}"):
                continue
            window.open_sheet(("result", index))
            folder = self.folder / "export" / case
            names = list(run.result.tables)
            for sheet, stem in ((ci.COEFFICIENTS, "coefficients"), (ci.MODEL, "model"), (ci.RISK_SHEET, "risk-sets")):
                window.result_tabs.setCurrentIndex(names.index(sheet))
                self.save_as(window.export, folder / f"{stem}.csv")
            result[case] = candidate_case(folder)
        frame = pd.read_csv(DATA / "invalidi.csv")
        result["invalidi"] = {}
        for case in frame["Caso"].unique():
            note = next((line for line in self.notes if f"] {case}:" in line), "")
            subject = EXPECTED["invalidi"][case]["id"]
            result["invalidi"][case] = ({"esito": "errore_strutturale", "id": subject} if f'"{subject}"' in note
                                        else {"esito": "accettato"})
        path = self.folder / "risultato.json"
        path.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        check = subprocess.run([sys.executable, "-I", str(DATA / "verifica.py"), str(path)], capture_output=True,
                               text=True, check=False)
        verdict = (check.stdout + check.stderr).strip()
        self.expect(check.returncode == 0 and verdict == "PASS", f"verifica.py: {verdict}")
        self.note(f"risultato.json from the exported pages: verifica.py {verdict}")

    def report(self):
        screen = self.app.primaryScreen()
        geometry = screen.availableGeometry() if screen else QRect()
        lines = [(f"Trama Qt · Cox on intervals smoke · PySide6 {PYSIDE_VERSION} · platform "
                  f"{self.app.platformName()} · theme {'dark' if self.dark else 'light'} · window "
                  f"{self.size[0]}×{self.size[1]}"),
                 (f"Screen {screen.name() if screen else '?'}: available {geometry.width()}×{geometry.height()}, "
                  f"device pixel ratio {screen.devicePixelRatio() if screen else '?'}, "
                  f"logical DPI {screen.logicalDotsPerInch() if screen else '?'}"),
                 f"Screenshots: {self.shots}", ""]
        lines += self.notes + [""]
        lines += self.problems or ["No problems found."]
        (self.folder / "report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        status = "FAIL" if self.problems else "PASS"
        (self.folder / "status.txt").write_text(status + "\n", encoding="utf-8")
        return status


def run(folder, languages=LANGUAGES, dark=False, size=(1600, 1000)):
    from analisi.i18n import active_language, set_language
    from . import theme
    smoke = IntervalsSmoke(folder, dark, size)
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
    size = (1600, 1000)
    if "--size" in argv:
        position = argv.index("--size")
        width, height = argv[position + 1].lower().split("x")
        size = (int(width), int(height))
        del argv[position:position + 2]
    folders = [argument for argument in argv if not argument.startswith("--")]
    if len(folders) != 1:
        print("Usage: python -m trama_qt.cox_intervals_smoke FOLDER [--dark] [--size 1600x1000]")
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
    print(f"Cox on intervals smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
