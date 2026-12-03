"""Qt smoke for the generalized ESD test of Rosner.

``python -m trama_qt.rosner_esd_smoke FOLDER`` or
``python -m trama_qt --smoke FOLDER --only qt-rosner-esd``.

Real window, isolated preferences. English light drives a rejected r, the masking
result, source-row navigation, an edit, undo and redo, an exclusion and a reopened
project. Italian covers the captions. Both window sizes, light and dark.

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
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QLineEdit, QListWidget  # noqa: E402

from analisi.i18n import set_language, tr  # noqa: E402
from analisi.rosner_esd import ALPHA, COLUMNS, METHOD, ROW_TITLES, STEPS, SUMMARY, SUSPECTS  # noqa: E402

EXAMPLE = Path(__file__).resolve().parent.parent / "tests" / "data" / "rosner_esd" / "mascheramento.csv"


def _fill(dialog, suspects, columns=("Misura",)):
    wanted = set(columns)
    listing = dialog.controls[COLUMNS][1]
    assert isinstance(listing, QListWidget)
    for index in range(listing.count()):
        item = listing.item(index)
        item.setCheckState(Qt.CheckState.Checked if item.text() in wanted else Qt.CheckState.Unchecked)
    titles = dialog.controls[ROW_TITLES][1]
    position = titles.findData("id")
    assert position >= 0
    titles.setCurrentIndex(position)
    for name, value in ((SUSPECTS, suspects), (ALPHA, "0.05")):
        control = dialog.controls[name][1]
        assert isinstance(control, QLineEdit)
        control.setText(str(value))


class RosnerEsdSmoke:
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
        csv_path = self.folder / f"mascheramento-{tag}.csv"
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
            self.expect(dialog.heading.text() == tr("rosner.method"), f"heading is {dialog.heading.text()!r}")
            if lang == "it":
                self.expect(dialog.rows[COLUMNS][0].text() == "Colonne",
                            f"columns caption is {dialog.rows[COLUMNS][0].text()!r}")
                self.expect(dialog.rows[SUSPECTS][0].text() == "Sospetti massimi",
                            f"suspects caption is {dialog.rows[SUSPECTS][0].text()!r}")
            if fail:
                _fill(dialog, "0")
                dialog.accept()
                self.expect(dialog.result is None and dialog.banner.isVisible(),
                            "a non-positive r did not keep the dialog open")
                self.expect(dialog.error_field == SUSPECTS, f"focus field is {dialog.error_field}")
                self.shot(dialog, f"{tag}-dialog-error-1024x768")
            _fill(dialog, "4")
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
        self.expect(int(summary["Flagged"]) == 3, f"flagged is {summary['Flagged']}")
        self.expect(int(summary["N"]) == 30, f"N is {summary['N']}")
        self.expect(summary["Status"] == "ok", f"status is {summary['Status']}")
        steps = run.result.tables[STEPS]
        flagged_rows = [int(row) for row, flag in zip(steps["Source row"], steps["Flagged"]) if flag]
        self.expect(flagged_rows == [30, 29, 28], f"flagged source rows are {flagged_rows}")
        self.expect(run.result.figure is None, "a graph was produced")
        self.note(f"Misura N 30, flagged 3, source rows {flagged_rows}, status ok")
        window.show_sheet("result", 0)
        for index in range(window.result_tabs.count()):
            window.result_tabs.setCurrentIndex(index)
            self._pump(0.05)
        if lang == "it":
            captions = [window.result_tabs.tabText(i) for i in range(window.result_tabs.count())]
            self.expect("Riepilogo" in captions, f"Italian sheet captions are {captions}")
            self.expect("Passi" in captions, f"Italian steps caption missing in {captions}")
            self.expect("Osservazioni segnalate" in captions, f"Italian flagged caption missing in {captions}")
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
            window.result_tabs.setCurrentIndex(1)
            view = window.result_tabs.currentWidget()
            view.setCurrentIndex(view.model().index(0, 1))
            window.page.rosner_source_action.trigger()
            self._pump(0.1)
            self.expect(window.selected == ("data", title), f"source navigation left {window.selected}")
            self.expect(window.sheet.currentIndex().row() == 29, "source row 30 was not selected")
            self.shot(window, f"{tag}-source-row-1600x1000")
            window.show_sheet("data", title)
            edited = window.edit_cell(title, 29, 1, "0")
            self.expect(edited is not False, "the extreme Misura cell was not edited")
            self.wait(window)
            updated = int(window.project.runs[0].result.tables[SUMMARY].iloc[0]["Flagged"])
            self.expect(updated != 3, "editing 4.2 to 0 left the flagged count at 3")
            self.note(f"after editing source row 30 from 4.2 to 0: flagged {updated}")
            window.undo()
            self.wait(window)
            restored = int(window.project.runs[0].result.tables[SUMMARY].iloc[0]["Flagged"])
            self.expect(restored == 3, f"undo left flagged at {restored}")
            window.undo(redo=True)
            self.wait(window)
            redone = int(window.project.runs[0].result.tables[SUMMARY].iloc[0]["Flagged"])
            self.expect(redone == updated, f"redo left flagged at {redone}")
            window.undo()
            self.wait(window)
            affected = window.project.toggle_exclusion(title, [(29, 1)])
            window.refresh_runs(affected)
            self.wait(window)
            excluded = window.project.runs[0].result.tables[SUMMARY].iloc[0]
            self.expect(int(excluded["Discarded rows"]) == 1, f"discarded rows {excluded['Discarded rows']}")
            self.expect(int(excluded["N"]) == 29, f"N after exclusion {excluded['N']}")
            self.note(f"excluding source row 30: N {int(excluded['N'])}, discarded 1, "
                      f"flagged {int(excluded['Flagged'])}")
            window.undo()
            self.wait(window)
            back = int(window.project.runs[0].result.tables[SUMMARY].iloc[0]["Discarded rows"])
            self.expect(back == 0, f"undo left discarded rows at {back}")
            project_path = self.folder / "rosner-esd.alab"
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
                    self.note(".alab reopened with the same Summary, r 4 and alpha 0.05")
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
            self.app = QApplication.instance() or QApplication(["trama-rosner-esd-smoke"])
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
    return RosnerEsdSmoke(parser.parse_args(argv).folder).run()


if __name__ == "__main__":
    raise SystemExit(main())
