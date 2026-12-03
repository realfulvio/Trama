"""Qt smoke for Quade's test.

``python -m trama_qt.quade_smoke FOLDER`` or
``python -m trama_qt --smoke FOLDER --only qt-quade``.

Real window, isolated preferences. English light drives a rejected order, the exact
result, an edit, undo and redo, an exclusion and a reopened project. Italian covers the
captions. Both window sizes, light and dark.

Windows native at 100% (96 DPI) and 150% (144 DPI) is not part of this run: NON PROVATO.
The sizes below are the offscreen window, not a system scale.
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

from analisi.i18n import set_language, tr  # noqa: E402
from analisi.quade import BLOCK, CONDITIONS, EXACT, METHOD, P_METHOD, SUMMARY  # noqa: E402

EXAMPLE = Path(__file__).resolve().parent.parent / "tests" / "data" / "quade" / "completo.csv"
LEVELS = ["A", "B", "C"]


def _fill(dialog, columns):
    from .skillings_mack_dialog import ConditionOrder
    for name, value in ((BLOCK, "ID"), (P_METHOD, EXACT)):
        control = dialog.controls[name][1]
        index = control.findData(value)
        assert index >= 0, (name, value)
        control.setCurrentIndex(index)
    order = dialog.controls[CONDITIONS][1]
    assert isinstance(order, ConditionOrder)
    order.set_values(columns)


class QuadeSmoke:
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
        window.resize(1024, 768)
        window.show()
        self._pump(0.2)
        screen = window.screen().geometry() if window.screen() else None
        self.note(f"theme={'dark' if dark else 'light'}, dpr={window.devicePixelRatioF():.2f}, "
                  f"screen={screen}, offscreen size=1024x768")
        csv_path = self.folder / f"completo-{tag}.csv"
        csv_path.write_bytes(EXAMPLE.read_bytes())
        window.open_path(csv_path)
        self.wait(window)
        title = window.selected[1]

        def configure(dialog, *, fail=False):
            if dialog.method != METHOD:
                dialog.method = METHOD
                dialog.configure_fields()
            dialog.show()
            self._pump(0.1)
            self.expect(dialog.heading.text() == tr("quade.method"), f"heading is {dialog.heading.text()!r}")
            if lang == "it":
                self.expect(dialog.rows[CONDITIONS][0].text() == "Condizioni",
                            f"conditions caption is {dialog.rows[CONDITIONS][0].text()!r}")
                self.expect(dialog.rows[BLOCK][0].text() == "Blocco",
                            f"block caption is {dialog.rows[BLOCK][0].text()!r}")
                self.expect(dialog.controls[P_METHOD][1].itemText(dialog.controls[P_METHOD][1].findData(EXACT))
                            == "Esatto", "the exact choice is not Esatto")
            if fail:
                _fill(dialog, ["A", "B"])
                dialog.accept()
                self.expect(dialog.result is None and dialog.banner.isVisible(),
                            "a two-condition order did not keep the dialog open")
                self.expect(dialog.error_field == CONDITIONS, f"focus field is {dialog.error_field}")
                self.shot(dialog, f"{tag}-dialog-error-1024x768")
            _fill(dialog, LEVELS)
            self.expect(dialog.controls[CONDITIONS][1].values() == LEVELS, "the confirmed order was not kept")
            dialog.tabs.setCurrentIndex(0)
            self.shot(dialog, f"{tag}-dialog-1024x768")
            dialog.tabs.setCurrentIndex(1)
            self.shot(dialog, f"{tag}-test-1024x768")
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", lambda dialog: configure(dialog, fail=full)):
            window.analyze(METHOD)
        self.wait(window)
        run = window.project.runs[0]
        self.expect(run.calculation_error is None, f"calculation error: {run.calculation_error}")
        if run.result is None:
            self.problems.append(f"[{lang}] no result")
            window.project.dirty = False
            window.close()
            return
        summary = run.result.tables[SUMMARY].iloc[0]
        self.expect(abs(float(summary["F"]) - 2.7142857142857144) < 1e-12, f"F is {summary['F']}")
        self.expect(abs(float(summary["Permutation p"]) - 0.1574074074074074) < 1e-12,
                    f"exact p is {summary['Permutation p']}")
        self.expect(int(summary["Assignments"]) == 1296, f"assignments are {summary['Assignments']}")
        self.expect(int(summary["Tail count"]) == 204, f"tail is {summary['Tail count']}")
        self.expect(int(summary["Complete blocks"]) == 4, f"complete is {summary['Complete blocks']}")
        self.expect(run.result.figure is None, "a graph was produced")
        self.note("completo F 2.7142857142857144, exact p 204/1296, assignments 1296, complete 4")
        window.show_sheet("result", 0)
        for index in range(window.result_tabs.count()):
            window.result_tabs.setCurrentIndex(index)
            self._pump(0.05)
        if lang == "it":
            captions = [window.result_tabs.tabText(i) for i in range(window.result_tabs.count())]
            self.expect("Riepilogo" in captions, f"Italian sheet captions are {captions}")
            self.expect("Condizioni" in captions, f"Italian conditions caption missing in {captions}")
            self.expect("Blocchi scartati" in captions, f"Italian discarded caption missing in {captions}")
        self.shot(window, f"{tag}-result-1024x768")
        window.resize(1600, 1000)
        self._pump(0.15)

        def peek(dialog):
            dialog.show()
            self._pump(0.1)
            self.shot(dialog, f"{tag}-dialog-1600x1000")
            return QDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", peek):
            window.change_parameters()
        self.shot(window, f"{tag}-result-1600x1000")

        if full:
            window.show_sheet("data", title)
            edited = window.edit_cell(title, 0, 1, "9")
            self.expect(edited is not False, "the first A cell was not edited")
            self.wait(window)
            updated = float(window.project.runs[0].result.tables[SUMMARY].iloc[0]["F"])
            self.expect(abs(updated - 2.7142857142857144) > 1e-6, "editing the first A left F unchanged")
            self.note(f"after editing the first A from 1 to 9: F {updated}")
            window.undo()
            self.wait(window)
            restored = float(window.project.runs[0].result.tables[SUMMARY].iloc[0]["F"])
            self.expect(abs(restored - 2.7142857142857144) < 1e-9, f"undo left F at {restored}")
            window.undo(redo=True)
            self.wait(window)
            redone = float(window.project.runs[0].result.tables[SUMMARY].iloc[0]["F"])
            self.expect(abs(redone - updated) < 1e-9, f"redo left F at {redone}")
            window.undo()
            self.wait(window)
            affected = window.project.toggle_exclusion(title, [(0, 3)])
            window.refresh_runs(affected)
            self.wait(window)
            excluded = window.project.runs[0].result.tables[SUMMARY].iloc[0]
            self.expect(int(excluded["Complete blocks"]) == 3, f"complete after exclusion {excluded['Complete blocks']}")
            self.expect(int(excluded["Discarded blocks"]) == 1, f"discarded {excluded['Discarded blocks']}")
            self.note(f"excluding the first C: complete 3, discarded 1, F {float(excluded['F'])}")
            window.undo()
            self.wait(window)
            back = int(window.project.runs[0].result.tables[SUMMARY].iloc[0]["Discarded blocks"])
            self.expect(back == 0, f"undo left discarded blocks at {back}")
            project_path = self.folder / "quade.alab"
            window.project.save(project_path)
            saved = window.project.runs[0].result.tables[SUMMARY].copy()
            window.project.dirty = False
            window.close()
            self._pump(0.1)
            reopened = MainWindow()
            self.window = reopened
            reopened.resize(1600, 1000)
            reopened.show()
            reopened.open_path(project_path)
            self.wait(reopened)
            reopened.open_sheet(("result", 0))
            self.wait(reopened)
            self.shot(reopened, f"{tag}-reopened-1600x1000")
            reopened_run = reopened.project.runs[0]
            self.expect(reopened_run.calculation_error is None,
                        f"reopened calculation error: {reopened_run.calculation_error}")
            if reopened_run.result is None:
                self.expect(False, "reopened project has no result")
            else:
                try:
                    pd.testing.assert_frame_equal(reopened_run.result.tables[SUMMARY], saved, check_dtype=False)
                    self.note(".alab reopened with the same Summary and order A, B, C")
                except AssertionError as error:
                    self.expect(False, f".alab roundtrip mismatch: {error}")
            reopened.project.dirty = False
            reopened.close()
            self._pump(0.1)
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
            self.app = QApplication.instance() or QApplication(["trama-quade-smoke"])
            theme.load_fonts()
            self.notes.append(
                f"env: platform={platform.platform()}, python={sys.version.split()[0]}, "
                f"PySide6={PYSIDE_VERSION}, numpy={np.__version__}, pandas={pd.__version__}, "
                f"scipy={scipy.__version__}, matplotlib={matplotlib.__version__}, "
                f"QPA={self.app.platformName()}, dpr="
                f"{(self.app.primaryScreen().devicePixelRatio() if self.app.primaryScreen() else 'n/a')}"
            )
            self.notes.append(
                "Windows native 100% (96 DPI) and 150% (144 DPI): NON PROVATO. "
                "This run is offscreen Qt. The 1024x768 and 1600x1000 sizes are the window, "
                "not a system scale."
            )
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
        (self.folder / "status.txt").write_text(status + "\n", encoding="utf-8")
        lines = [f"STATUS: {status}", "", "NOTES:", *self.notes]
        if self.problems:
            lines += ["", "PROBLEMS:", *self.problems]
        (self.folder / "report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("\n".join(lines))
        return 0 if status == "PASS" else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    return QuadeSmoke(parser.parse_args(argv).folder).run()


if __name__ == "__main__":
    raise SystemExit(main())
