"""Promax and parallel analysis of Exploratory factor analysis on the real Qt window:
``python -m trama_qt.factor_promax_smoke FOLDER [--dark] [--size 1024x768]``, or from the portable
``Trama.exe --smoke FOLDER --only qt-factor-promax [--theme dark] [--size 1024x768]``.

Conventions of ``python -m trama_qt --smoke``: the real screen, preferences in a temporary folder, synthetic data
only, English then Italian. In each language it writes the delivered data ``fattori-correlati.csv`` as the project
``promax-iniziale.alab`` into FOLDER, opens it, picks the analysis in the catalog of Analyze, records the three pages
of the dialog (Promax power refused out of range, then the parallel analysis switched on), runs X1–X6 with ID, k = 2,
Promax 4 and 499 simulations, checks the sheets of the window against R (``tests/factor_promax_check.py``), records
every result page and the scree plot with its thresholds, changes percentile, power and rotation without a new fit or
simulation, and in the first language exports the scree plot (PNG, SVG, PDF) and every sheet to CSV (checked against
R as well), saves ``analisi-fattoriale-promax.alab`` and reopens it in a new window (identical sheets, no new fit and
no new simulation). ``report.txt`` and ``status.txt``; exit code 0 on PASS, 1 on FAIL.
"""
import json
import math
import os
from pathlib import Path
import sys
import tempfile
import time
import traceback
from unittest import mock

os.environ.setdefault("MPLBACKEND", "QtAgg")  # before pyplot can be imported anywhere

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from PySide6.QtCore import QRect, Qt  # noqa: E402

from analisi import factor_analysis as efa  # noqa: E402

from .factor_analysis_smoke import FactorSmoke, _size, fill  # noqa: E402
from .smoke import LANGUAGES  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tests" / "data" / "factor_promax"
SHEET = "fattori-correlati"
VARIABLES = [f"X{number}" for number in range(1, 7)]
RECIPE = {efa.VARIABLES: VARIABLES, efa.ID: "ID", efa.FACTORS: 2, efa.ROTATION: efa.PROMAX, efa.POWER: 4,
          efa.SCORES: True, efa.PARALLEL: True, efa.SIMULATIONS: 499, efa.PERCENTILE: 95, efa.SEED: 144056}


def _cell(value):
    if isinstance(value, float) and math.isnan(value):
        return None
    return value.item() if isinstance(value, np.generic) else value


def project():
    frame = pd.read_csv(DATA / "fattori-correlati.csv")
    return {"version": 2, "layouts": [], "tables": [{
        "title": SHEET, "columns": [str(column) for column in frame.columns],
        "kinds": ["text"] + ["numeric"] * (frame.shape[1] - 1),
        "rows": [[_cell(value) for value in row] for row in frame.itertuples(index=False)],
        "formulas": [], "analyses": [], "excluded": [], "table_format": "multivariable", "graph_styles": {}}]}


def _check():
    if str(ROOT / "tests") not in sys.path:
        sys.path.insert(0, str(ROOT / "tests"))
    import factor_promax_check
    return factor_promax_check


def verify(found):
    """The R check on a candidate: (passed, text)."""
    check = _check()
    errors = []
    fit = check.check_fit(found, check.reference(), errors)
    if errors:
        return False, "FAIL " + "; ".join(errors)
    return True, "PASS (" + ", ".join(f"{name} {value:.2g}" for name, value in fit.items()) + ")"


class PromaxSmoke(FactorSmoke):
    def __init__(self, folder, dark=False, size=None):
        super().__init__(folder, dark, size)
        (self.folder / "esempio-iniziale.alab").unlink(missing_ok=True)  # written by the parent: not used here
        self.project = self.folder / "promax-iniziale.alab"
        self.project.write_text(json.dumps(project(), ensure_ascii=False), encoding="utf-8")

    def dialog_pages(self, dialog):
        from PySide6.QtTest import QTest
        self.pick(dialog)
        self.expect(dialog.tabs.count() == 3, f"{dialog.tabs.count()} pages instead of 3")
        fill(dialog, {efa.ID: "ID"})
        self.shot(dialog, "dialog-variables")
        dialog.tabs.setCurrentIndex(1)
        fill(dialog, {efa.ROTATION: efa.PROMAX, efa.SCORES: True})
        self.expect(efa.POWER not in dialog.hidden and efa.TOLERANCE not in dialog.hidden,
                    "power or tolerance hidden with Promax")
        fill(dialog, {efa.POWER: "7"})
        with mock.patch.object(efa, "fit", side_effect=AssertionError("a fit in the dialog")):
            dialog.accept()
        self.expect(dialog.result is None and dialog.error_field == efa.POWER, "power 7 accepted")
        self.shot(dialog, "dialog-power-refused")
        self.note(f"refused in the dialog: {dialog.banner.text()}")
        fill(dialog, {efa.POWER: "4"})
        self.shot(dialog, "dialog-model-promax")
        dialog.tabs.setCurrentIndex(2)
        self.expect(all(name in dialog.hidden for name in (efa.SIMULATIONS, efa.PERCENTILE, efa.SEED)),
                    "simulation settings shown with the parallel analysis off")
        self.shot(dialog, "dialog-parallel-off")
        fill(dialog, {efa.PARALLEL: True, efa.SIMULATIONS: "499", efa.PERCENTILE: "95", efa.SEED: "144056"})
        self.shot(dialog, "dialog-parallel")
        dialog.controls[efa.SIMULATIONS][1].setFocus()
        QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_Tab)
        self.expect(dialog.focusWidget() is dialog.controls[efa.PERCENTILE][1], "Tab did not reach the percentile")
        QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_Return)
        self.expect(dialog.result is not None, f"Return did not confirm: {dialog.banner.text()!r}")
        if dialog.result is not None:
            self.expect(dialog.result[1] == {**RECIPE, efa.TOLERANCE: 1e-05, efa.SHOW_GRAPH: True},
                        f"recipe {dialog.result[1]}")
        return True

    def change(self, index, values):
        window = self.window
        window.open_sheet(("result", index))

        def script(dialog):
            fill(dialog, values)
            dialog.accept()
            return True

        self.ask(window.change_parameters, script)
        self.wait()

    def run_language(self, language):
        from analisi.i18n import set_language
        from . import theme
        from .window import MainWindow
        self.language = language
        set_language(language)
        theme.install_qt_translations(self.app, language)
        first = language == LANGUAGES[0]
        efa.clear_cache()
        self.window = window = MainWindow()
        window.error = lambda error: self.problem(f"error shown: {error}")
        available = self.screen_rect(window)
        width, height = self.size or (1600, 1000)
        window.resize(min(width, available.width()), min(height, available.height()))
        window.show()
        theme.keep_on_screen(window)
        self.app.processEvents()
        check = _check()
        try:
            window.open_path(self.project)
            self.wait()
            window.open_sheet(("data", SHEET))
            started = time.perf_counter()
            progress = []
            self.ask(window.actions["analyze"].trigger, self.dialog_pages)
            while window.job is not None:
                progress.append(window.job.control.progress())
                self.app.processEvents()
                time.sleep(.02)
            self.wait()
            self.note(f"first calculation with 499 simulations: {time.perf_counter() - started:.2f} s, progress "
                      f"read {len(progress)} times, last {progress[-1] if progress else '—'}")
            index = len(window.project.runs) - 1
            run = window.project.runs[index]
            self.expect(run.calculation_error is None, f"not calculated: {run.calculation_error}")
            candidate = check.candidate(run.result.tables)
            path = self.folder / f"candidato-finestra-{language}.json"
            path.write_text(json.dumps(candidate, indent=1), encoding="utf-8")
            passed, output = verify(candidate)
            self.expect(passed, f"R check on the window sheets: {output}")
            self.note(f"R check on the sheets of the window: {output}")
            summary = run.result.tables[efa.PARALLEL_SUMMARY].iloc[0]
            self.note(f"parallel analysis: recommended {summary['Recommended factors']}, identified up to "
                      f"{summary['Identified up to']}, factors in the model {summary['Factors in the model']}")
            window.open_sheet(("result", index))
            tables = run.result.tables
            for position, title in enumerate(tables):
                window.result_tabs.setCurrentIndex(position)
                self.shot(window, f"page-{position + 1:02d}")
                if title == efa.PHI:
                    model = window.result_tabs.currentWidget().model()
                    value = float(tables[title].iloc[0, 1])
                    self.expect(model.display_text(0, 2) == repr(value),
                                f"Φ shows {model.display_text(0, 2)!r} for {value!r}")
            fits, simulations = efa.STATS["fits"], efa.STATS["simulations"]
            window.open_sheet(("graph", index))
            self.app.processEvents()
            figure = window.project.runs[index].result.figure
            line = next((line for line in figure.axes[0].lines if line.get_gid() == efa.GID_PARALLEL), None)
            self.expect(line is not None and np.array_equal(np.asarray(line.get_ydata(), dtype=float),
                                                            tables[efa.PARALLEL_SHEET]["Threshold"].to_numpy()),
                        "the scree plot does not draw the thresholds of the result")
            self.shot(window, "scree-parallel")
            if first:
                for suffix in ("png", "svg", "pdf"):
                    self.save_as(window.export, self.folder / f"scree-parallela.{suffix}")
                svg = (self.folder / "scree-parallela.svg").read_text(encoding="utf-8")
                self.expect(efa.GID_PARALLEL in svg and "<image" not in svg, "the SVG has no vector thresholds")
                folder = self.export_tables(index, "promax")
                exported = check.candidate(_adapter_exported(folder))
                (self.folder / "candidato-esportato.json").write_text(json.dumps(exported, indent=1),
                                                                        encoding="utf-8")
                passed, output = verify(exported)
                self.expect(passed, f"R check on the exported CSV files: {output}")
                self.note(f"R check on the exported CSV files: {output}")
            for values, name in (({efa.PERCENTILE: "99"}, "percentile-99"), ({efa.POWER: "2"}, "power-2"),
                                 ({efa.ROTATION: efa.VARIMAX}, "varimax")):
                self.change(index, values)
                self.expect(window.project.runs[index].calculation_error is None, f"{name} not calculated")
            self.expect((efa.STATS["fits"], efa.STATS["simulations"]) == (fits, simulations),
                        "percentile, power or rotation fitted or simulated again")
            self.note("percentile 99, power 2 and Varimax: no new fit and no new simulation")
            window.open_sheet(("graph", index))
            self.shot(window, "scree-varimax-99")
            self.change(index, {efa.ROTATION: efa.PROMAX, efa.POWER: "4", efa.PERCENTILE: "95"})
            if first:
                self.reference = [{name: frame.copy() for name, frame in run_.result.tables.items()}
                                  for run_ in window.project.runs]
                self.saved = self.folder / "analisi-fattoriale-promax.alab"
                window.project.save(self.saved)
                self.reopen_promax()
        except Exception:  # noqa: BLE001 - the report must say what broke, then the next language runs.
            self.problem("stopped:\n" + traceback.format_exc())
        finally:
            window.project.dirty = False
            window.close()
            window.deleteLater()
            self.app.processEvents()

    def reopen_promax(self):
        fits, simulations = efa.STATS["fits"], efa.STATS["simulations"]
        self.reopen()
        self.expect(efa.STATS["simulations"] == simulations and efa.STATS["fits"] == fits,
                    "reopening simulated or fitted again")

    def report(self):
        screen = self.app.primaryScreen()
        geometry = screen.availableGeometry() if screen else QRect()
        lines = [f"Trama Qt · Promax and parallel analysis smoke · platform {self.app.platformName()} · theme "
                 f"{'dark' if self.dark else 'light'} · window {self.size or (1600, 1000)}",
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


def _adapter_exported(folder):
    if str(ROOT / "tests") not in sys.path:
        sys.path.insert(0, str(ROOT / "tests"))
    import factor_analysis_adapter
    return factor_analysis_adapter.exported(folder)


def run(folder, languages=LANGUAGES, dark=False, size=None):
    from analisi.i18n import active_language, set_language
    from . import theme
    smoke = PromaxSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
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
        print("Usage: python -m trama_qt.factor_promax_smoke FOLDER [--dark] [--size 1024x768]")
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
    print(f"Promax and parallel analysis smoke: {status} ({folders[0]})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
