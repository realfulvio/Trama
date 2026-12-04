"""Offscreen smoke for the exact conditional Cochran–Armitage trend.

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

os.environ.setdefault("MPLBACKEND", "QtAgg")

import matplotlib  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import scipy  # noqa: E402
from PySide6 import __version__ as PYSIDE_VERSION  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QListWidget  # noqa: E402
from unittest import mock  # noqa: E402

from analisi.contingency import EVENT, EXACT_TREND, LEVEL_ORDER, TREND, TREND_METHOD  # noqa: E402
from analisi.i18n import set_language  # noqa: E402

EXAMPLE = Path(__file__).resolve().parent.parent / "tests" / "data" / "cochran_armitage" / "bilanciato.csv"
P_BOTH = 0.012987012987012988


class CochranSmoke:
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

    def _pump(self, seconds=0.15):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.01)

    def wait(self, window=None, timeout=60):
        window = window or self.window
        end = time.monotonic() + timeout
        while window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.02)
        self.expect(window.job is None, "calculation did not finish in time")

    def shot(self, widget, name):
        self._pump(0.1)
        target = self.folder / f"{name}.png"
        ok = widget.grab().save(str(target))
        self.expect(ok and target.exists() and target.stat().st_size > 0, f"failed to capture {name}")

    def resize(self, window, width, height):
        window.setMinimumSize(width, height)
        window.resize(width, height)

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
        self._pump(0.2)
        self.note(f"theme={'dark' if dark else 'light'}, dpr={window.devicePixelRatioF():.2f}, "
                  f"window={window.width()}x{window.height()}")
        csv_path = self.folder / f"bilanciato-{tag}.csv"
        csv_path.write_bytes(EXAMPLE.read_bytes())
        window.open_path(csv_path)
        self.wait(window)
        title = window.selected[1]

        def configure(dialog):
            dialog.show()
            self._pump(0.1)
            layout = dialog.controls["Input format"][1]
            layout.setCurrentIndex(layout.findData("Count matrix"))
            titles = dialog.controls["Row titles"][1]
            titles.setCurrentIndex(max(titles.findData("Dose"), 0))
            counts = dialog.controls["Count columns"][1]
            if isinstance(counts, QListWidget):
                for row in range(counts.count()):
                    item = counts.item(row)
                    item.setCheckState(Qt.CheckState.Checked if item.text() in ("Event", "No event")
                                       else Qt.CheckState.Unchecked)
            test = dialog.controls["Test"][1]
            test.setCurrentIndex(test.findData(TREND))
            method = dialog.controls[TREND_METHOD][1]
            method.setCurrentIndex(method.findData(EXACT_TREND))
            self._pump(0.1)
            self.expect(dialog.controls[LEVEL_ORDER][1].values()[:2] == ["01", "02"]
                        or dialog.controls[EVENT][1].currentData() in ("Event", "1"),
                        "the trend fields did not fill")
            self.shot(dialog, f"{tag}-dialog-1024x768")
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", lambda dialog: configure(dialog)):
            window.analyze("Contingency table")
        self.wait(window)
        run = window.project.runs[0]
        self.expect(run.calculation_error is None, f"calculation error: {run.calculation_error}")
        if run.result is None:
            self.problems.append(f"[{lang}] no result")
            window.project.dirty = False
            window.close()
            return
        report = run.result.tables["Tests"]["Value"]
        found = float(report["Trend two-sided p"])
        self.expect(abs(found - P_BOTH) < 1e-12, f"two-sided p is {found}")
        self.expect(run.result.figure is None, "a graph was produced")
        self.note(f"bilanciato two-sided p {found}, T {report['Trend T']}")
        window.show_sheet("result", 0)
        self.shot(window, f"{tag}-result-1024x768")
        self.resize(window, 1600, 1000)
        self.shot(window, f"{tag}-result-1600x1000")
        if full:
            window.show_sheet("data", title)
            edited = window.edit_cell(title, 2, 1, "1")
            self.expect(edited is not False, "the last event count was not edited")
            self.wait(window)
            updated = float(window.project.runs[0].result.tables["Tests"]["Value"]["Trend T"])
            self.expect(updated != 10, f"editing the count left T at {updated}")
            self.note(f"after editing the last event count from 4 to 1: T {updated}")
            window.undo()
            self.wait(window)
            project_path = self.folder / "Cochran-Armitage.alab"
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
            again = float(reopened.project.runs[0].result.tables["Tests"]["Value"]["Trend two-sided p"])
            self.expect(abs(again - P_BOTH) < 1e-12, f"reopened p is {again}")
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
            self.app = QApplication.instance() or QApplication(["trama-cochran-smoke"])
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
    return CochranSmoke(parser.parse_args(argv).folder).run()


if __name__ == "__main__":
    raise SystemExit(main())
