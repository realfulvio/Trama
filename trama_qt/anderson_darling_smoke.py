"""Offscreen smoke for the k-sample Anderson–Darling test.

Windows native 100% (96 DPI) and 150% (144 DPI) are not exercised here.
1024×768 and 1600×1000 are the window size on the offscreen platform.
"""
import argparse
import os
from pathlib import Path
import platform
import sys
import time
import traceback
from unittest import mock

os.environ.setdefault("MPLBACKEND", "QtAgg")

import matplotlib
import numpy as np
import pandas as pd
import scipy
from PySide6 import __version__ as PYSIDE_VERSION
from PySide6.QtWidgets import QApplication, QDialog

from analisi.anderson_darling import EXACT, GROUP, INPUT, METHOD, P_METHOD, RESPONSE, SHOW_GRAPH
from analisi.i18n import set_language, tr
from analisi.ttest_options import GROUPED

EXAMPLE = Path(__file__).resolve().parent.parent / "tests" / "data" / "anderson_darling" / "distribuzioni.csv"
A2 = 3.155233876167301
P_EXACT = 0.13214285714285715


def _choose(dialog, name, value):
    control = dialog.controls[name][1]
    position = control.findData(value)
    if position < 0:
        position = control.findText(str(value))
    control.setCurrentIndex(max(position, 0))


class AndersonDarlingSmoke:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.problems, self.notes = [], []
        self.language = "en"
        self.app = self.window = None

    def note(self, text):
        self.notes.append(f"[{self.language}] {text}")

    def expect(self, condition, text):
        if not condition:
            self.problems.append(f"[{self.language}] {text}")
        return bool(condition)

    def _pump(self, seconds=0.12):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.01)

    def wait(self, window=None, timeout=90):
        window = window or self.window
        end = time.monotonic() + timeout
        while window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.02)
        self.expect(window.job is None, "calculation did not finish in time")

    def shot(self, widget, name):
        self._pump(0.1)
        target = self.folder / f"{name}.png"
        self.expect(widget.grab().save(str(target)) and target.stat().st_size > 0, f"failed to capture {name}")

    def resize(self, window, width, height):
        window.setMinimumSize(width, height)
        window.resize(width, height)

    def _summary(self, window):
        return window.project.runs[0].result.tables["Summary"].iloc[0]

    def run_language(self, lang, *, dark=False, full=False):
        from . import theme
        from .analysis_dialog import AnalysisDialog
        from .window import MainWindow

        self.language = lang
        tag = f"{lang}-{'dark' if dark else 'light'}"
        set_language(lang)
        theme.apply(self.app, dark=dark)
        window = MainWindow()
        self.window = window
        window.project.dirty = False
        self.resize(window, 1024, 768)
        window.show()
        self._pump(0.15)
        self.note(f"theme={'dark' if dark else 'light'}, dpr={window.devicePixelRatioF():.2f}, "
                  f"window={window.width()}x{window.height()}")
        table = pd.read_csv(EXAMPLE, dtype=str)
        rows = table.loc[table["caso"] == "tre", ["gruppo", "valore"]]
        rows.columns = ["Group", "Y"]
        csv_path = self.folder / f"tre-{tag}.csv"
        rows.to_csv(csv_path, index=False)
        window.open_path(csv_path)
        self.wait(window)
        title = window.selected[1]

        def configure(dialog):
            dialog.show()
            self._pump(0.1)
            _choose(dialog, INPUT, GROUPED)
            _choose(dialog, RESPONSE, "Y")
            _choose(dialog, GROUP, "Group")
            self._pump(0.05)
            _choose(dialog, P_METHOD, EXACT)
            dialog.controls["Pairwise comparisons"][1].setChecked(False)
            dialog.controls[SHOW_GRAPH][1].setChecked(False)
            if lang == "it":
                self.expect(dialog.heading.text() == tr("adk.method"), f"heading {dialog.heading.text()!r}")
            self.shot(dialog, f"{tag}-dialog-1024x768")
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", lambda dialog: configure(dialog)):
            window.analyze(METHOD)
        self.wait(window)
        run = window.project.runs[0]
        self.expect(run.calculation_error is None, f"calculation error: {run.calculation_error}")
        if run.result is None:
            self.problems.append(f"[{lang}] no result")
            window.project.dirty = False
            window.close()
            return
        summary = self._summary(window)
        self.expect(abs(float(summary["A²"]) - A2) < 1e-12, f"A² is {summary['A²']}")
        self.expect(abs(float(summary["p"]) - P_EXACT) < 1e-12, f"exact p is {summary['p']}")
        self.expect(run.result.figure is None, "a graph was produced")
        self.note(f"tre A² {summary['A²']} p {summary['p']}")
        window.show_sheet("result", 0)
        self.shot(window, f"{tag}-result-1024x768")
        self.resize(window, 1600, 1000)
        self.shot(window, f"{tag}-result-1600x1000")
        if full:
            window.show_sheet("data", title)
            edited = window.edit_cell(title, 0, 1, "99")
            self.expect(edited is not False, "the first Y was not edited")
            self.wait(window)
            updated = float(self._summary(window)["A²"])
            self.expect(abs(updated - A2) > 1e-8, "editing Y left A² unchanged")
            self.note(f"after editing the first Y: A² {updated}")
            window.undo()
            self.wait(window)
            project_path = self.folder / "Anderson-Darling.alab"
            window.project.save(project_path)
            window.project.dirty = False
            window.close()
            reopened = MainWindow()
            self.window = reopened
            self.resize(reopened, 1600, 1000)
            reopened.show()
            reopened.open_path(project_path)
            self.wait(reopened)
            reopened.open_sheet(("result", 0))
            self.wait(reopened)
            self.shot(reopened, f"{tag}-reopened-1600x1000")
            again = self._summary(reopened)
            self.expect(abs(float(again["A²"]) - A2) < 1e-12, f"reopened A² is {again['A²']}")
            self.expect(abs(float(again["p"]) - P_EXACT) < 1e-12, f"reopened p is {again['p']}")
            reopened.project.dirty = False
            reopened.close()
            return
        window.project.dirty = False
        window.close()

    def run(self):
        from . import theme
        preferences = self.folder / "preferences"
        preferences.mkdir(parents=True, exist_ok=True)
        old_xdg, old_appdata = os.environ.get("XDG_CONFIG_HOME"), os.environ.get("APPDATA")
        os.environ["XDG_CONFIG_HOME"] = os.environ["APPDATA"] = str(preferences)
        try:
            self.app = QApplication.instance() or QApplication(["trama-ad-smoke"])
            theme.load_fonts()
            self.notes.append(
                f"env: platform={platform.platform()}, python={sys.version.split()[0]}, "
                f"PySide6={PYSIDE_VERSION}, numpy={np.__version__}, pandas={pd.__version__}, "
                f"scipy={scipy.__version__}, matplotlib={matplotlib.__version__}, "
                f"QPA={self.app.platformName()}, dpr="
                f"{(self.app.primaryScreen().devicePixelRatio() if self.app.primaryScreen() else 'n/a')}")
            self.notes.append("Windows native 100% (96 DPI) and 150% (144 DPI): NON PROVATO. "
                              "1024x768 and 1600x1000 are the window, not a system scale.")
            self.run_language("en", full=True)
            self.run_language("it")
            self.run_language("it", dark=True)
            self.run_language("en", dark=True)
        except Exception:
            self.problems.append(traceback.format_exc())
        finally:
            set_language("en")
            if old_xdg is None:
                os.environ.pop("XDG_CONFIG_HOME", None)
            else:
                os.environ["XDG_CONFIG_HOME"] = old_xdg
            if old_appdata is None:
                os.environ.pop("APPDATA", None)
            else:
                os.environ["APPDATA"] = old_appdata
        status = "PASS" if not self.problems else "FAIL"
        lines = [f"STATUS: {status}", "", "NOTES:", *self.notes]
        if self.problems:
            lines += ["", "PROBLEMS:", *self.problems]
        (self.folder / "report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("\n".join(lines))
        return 0 if status == "PASS" else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    return AndersonDarlingSmoke(parser.parse_args(argv).folder).run()


if __name__ == "__main__":
    raise SystemExit(main())
