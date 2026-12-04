"""Offscreen smoke for the Fligner–Killeen checkbox on ordinary one-way ANOVA.

``python -m trama_qt.fligner_killeen_smoke FOLDER`` or
``python -m trama_qt --smoke FOLDER --only qt-fligner-killeen``.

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

import matplotlib  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import scipy  # noqa: E402
from PySide6 import __version__ as PYSIDE_VERSION  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog  # noqa: E402

from analisi import variance_assumptions  # noqa: E402
from analisi.i18n import set_language, tr  # noqa: E402

EXAMPLE = Path(__file__).resolve().parent.parent / "tests" / "data" / "fligner_killeen" / "asimmetrico.csv"
CHI2 = 7.35610381153625


class FlignerSmoke:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.problems = []
        self.notes = []
        self.language = "en"
        self.app = None
        self.window = None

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
        self.app.processEvents()
        self.expect(window.job is None, "calculation did not finish in time")

    def shot(self, widget, name):
        self._pump(0.15)
        target = self.folder / f"{name}.png"
        ok = widget.grab().save(str(target))
        self.expect(ok and target.exists() and target.stat().st_size > 0, f"failed to capture {target.name}")

    def resize(self, window, width, height):
        window.setMinimumSize(width, height)
        window.resize(width, height)

    def _chi2(self, window):
        sheet = window.project.runs[0].result.tables[variance_assumptions.SHEET]
        row = sheet.loc[sheet["Test"] == variance_assumptions.FLIGNER_NAME].iloc[0]
        return float(row["Statistic"])

    def run_language(self, lang, *, dark=False, full=False):
        from . import theme
        from .analysis_dialog import AnalysisDialog
        from .window import MainWindow

        self.language = lang
        tag = f"{lang}-{'dark' if dark else 'light'}"
        set_language(lang)
        theme.apply(self.app, dark=dark)
        self._pump(0.1)
        window = MainWindow()
        self.window = window
        window.project.dirty = False
        self.resize(window, 1024, 768)
        window.show()
        self._pump(0.2)
        screen = window.screen().geometry() if window.screen() else None
        self.note(f"theme={'dark' if dark else 'light'}, dpr={window.devicePixelRatioF():.2f}, "
                  f"screen={screen}, window={window.width()}x{window.height()}")
        csv_path = self.folder / f"asimmetrico-{tag}.csv"
        csv_path.write_bytes(EXAMPLE.read_bytes())
        window.open_path(csv_path)
        self.wait(window)
        title = window.selected[1]

        def configure(dialog):
            if dialog.method != "One-way ANOVA":
                dialog.method = "One-way ANOVA"
                dialog.configure_fields()
            dialog.show()
            self._pump(0.1)
            box = dialog.controls[variance_assumptions.FLIGNER][1]
            self.expect(not box.isChecked(), "the checkbox starts selected")
            box.setChecked(True)
            index = dialog.tabs.indexOf(dialog._variance_scroll)
            dialog.tabs.setCurrentIndex(index)
            if lang == "it":
                self.expect(dialog.tabs.tabText(index) == tr("variance.assumptions.tab"),
                            f"tab is {dialog.tabs.tabText(index)!r}")
            self.shot(dialog, f"{tag}-dialog-1024x768")
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", lambda dialog: configure(dialog)):
            window.analyze("One-way ANOVA")
        self.wait(window)
        run = window.project.runs[0]
        self.expect(run.calculation_error is None, f"calculation error: {run.calculation_error}")
        if run.result is None:
            self.problems.append(f"[{lang}] no result")
            window.project.dirty = False
            window.close()
            return
        found = self._chi2(window)
        self.expect(abs(found - CHI2) < 1e-9, f"chi-square is {found}")
        self.expect(run.result.figure is None, "a graph was produced")
        self.note(f"asimmetrico chi-square {found}")
        window.show_sheet("result", 0)
        self.shot(window, f"{tag}-result-1024x768")
        self.resize(window, 1600, 1000)
        self._pump(0.1)
        self.shot(window, f"{tag}-result-1600x1000")
        if full:
            window.show_sheet("data", title)
            edited = window.edit_cell(title, 0, 1, "9")
            self.expect(edited is not False, "the first Y was not edited")
            self.wait(window)
            updated = self._chi2(window)
            self.expect(abs(updated - CHI2) > 1e-6, "editing Y left the chi-square unchanged")
            self.note(f"after editing the first Y from 1 to 9: chi-square {updated}")
            window.undo()
            self.wait(window)
            restored = self._chi2(window)
            self.expect(abs(restored - CHI2) < 1e-9, f"undo left chi-square at {restored}")
            project_path = self.folder / "Fligner-Killeen.alab"
            window.project.save(project_path)
            window.project.dirty = False
            window.close()
            self._pump(0.1)
            reopened = MainWindow()
            self.window = reopened
            self.resize(reopened, 1600, 1000)
            reopened.show()
            reopened.open_path(project_path)
            self.wait(reopened)
            reopened.open_sheet(("result", 0))
            self.wait(reopened)
            self.shot(reopened, f"{tag}-reopened-1600x1000")
            again = self._chi2(reopened)
            self.expect(abs(again - CHI2) < 1e-9, f"reopened chi-square is {again}")
            self.note("the project reopened with the same Fligner–Killeen row")
            reopened.project.dirty = False
            reopened.close()
            return
        window.project.dirty = False
        window.close()
        self._pump(0.1)

    def run(self):
        from . import theme
        preferences = self.folder / "preferences"
        preferences.mkdir(parents=True, exist_ok=True)
        old_xdg, old_appdata = os.environ.get("XDG_CONFIG_HOME"), os.environ.get("APPDATA")
        os.environ["XDG_CONFIG_HOME"] = os.environ["APPDATA"] = str(preferences)
        try:
            self.app = QApplication.instance() or QApplication(["trama-fligner-smoke"])
            theme.load_fonts()
            self.notes.append(
                f"env: platform={platform.platform()}, python={sys.version.split()[0]}, "
                f"PySide6={PYSIDE_VERSION}, numpy={np.__version__}, pandas={pd.__version__}, "
                f"scipy={scipy.__version__}, matplotlib={matplotlib.__version__}, "
                f"QPA={self.app.platformName()}, dpr="
                f"{(self.app.primaryScreen().devicePixelRatio() if self.app.primaryScreen() else 'n/a')}"
            )
            self.notes.append("Windows native 100% (96 DPI) and 150% (144 DPI): NON PROVATO. "
                              "1024x768 and 1600x1000 are the window, not a system scale.")
            self.run_language("en", dark=False, full=True)
            self.run_language("it", dark=False, full=False)
            self.run_language("it", dark=True, full=False)
            self.run_language("en", dark=True, full=False)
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
    return FlignerSmoke(parser.parse_args(argv).folder).run()


if __name__ == "__main__":
    raise SystemExit(main())
