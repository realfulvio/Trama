"""Qt smoke for Page's test for ordered repeated measures.

``python -m trama_qt.page_ordered_smoke FOLDER`` or
``python -m trama_qt --smoke FOLDER --only qt-page-ordered``.

Real window, isolated preferences. English light drives validation, the order, an edit,
exclusion and a reopened project. Italian covers the captions. Both window sizes, light and dark.
Evidence stays in FOLDER. Native Windows at 100% and 150% is not part of this run: the platform
here is offscreen.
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

from analisi import page_ordered as page  # noqa: E402
from analisi.i18n import set_language  # noqa: E402

EXAMPLE = Path(__file__).resolve().parent.parent / "tests" / "data" / "page_ordered" / "senza-pareggi.csv"
ORDER = ["V1", "V2", "V3"]


def _fill(dialog, *, columns=ORDER, method=page.EXACT):
    from .page_ordered_dialog import ConditionOrder
    control = dialog.controls[page.P_METHOD][1]
    index = control.findData(method)
    assert index >= 0, method
    control.setCurrentIndex(index)
    order = dialog.controls[page.CONDITIONS][1]
    assert isinstance(order, ConditionOrder)
    order.set_values(columns)


class PageOrderedSmoke:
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
                  f"screen={screen}, size=1024x768, platform={self.app.platformName()}")

        csv_path = self.folder / f"visits-{tag}.csv"
        csv_path.write_bytes(EXAMPLE.read_bytes())
        window.open_path(csv_path)
        self.wait(window)
        title = window.selected[1]

        def configure(dialog, *, fail=False):
            if dialog.method != page.METHOD:
                dialog.method = page.METHOD
                dialog.configure_fields()
            dialog.show()
            self._pump(0.1)
            if fail:
                _fill(dialog, columns=["V1", "V2"])
                dialog.accept()
                self.expect(dialog.result is None and dialog.banner.isVisible(),
                            "two conditions did not keep the dialog open")
                self.expect(dialog.error_field == page.CONDITIONS, f"focus field is {dialog.error_field}")
                self.shot(dialog, f"{tag}-dialog-error-1024x768")
            _fill(dialog)
            self.expect(dialog.controls[page.CONDITIONS][1].values() == ORDER, "the confirmed order was not kept")
            dialog.tabs.setCurrentIndex(0)
            self.shot(dialog, f"{tag}-dialog-1024x768")
            dialog.tabs.setCurrentIndex(1)
            self.shot(dialog, f"{tag}-test-1024x768")
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", lambda dialog: configure(dialog, fail=full)):
            window.analyze(page.METHOD)
        self.wait(window)
        run = window.project.runs[0]
        self.expect(run.calculation_error is None, f"calculation error: {run.calculation_error}")
        if run.result is None:
            self.problems.append(f"[{lang}] no result")
            window.project.dirty = False
            window.close()
            return
        row = run.result.tables[page.TEST].iloc[0]
        self.expect(float(row["L"]) == 53.0, f"L is {row['L']}")
        self.expect(abs(float(row["p"]) - 0.05632716049382716) < 1e-15, f"p is {row['p']}")
        self.note(f"L {float(row['L'])}, p {float(row['p'])}, assignments {int(row['Assignments'])}")
        window.show_sheet("result", 0)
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
            self.expect(edited is not False, "V1 was not edited")
            self.wait(window)
            updated = float(window.project.runs[0].result.tables[page.TEST].iloc[0]["L"])
            self.expect(updated != 53.0, "editing V1 from 1 to 9 left L unchanged")
            self.note(f"after editing row A, V1 from 1 to 9: L {updated}")
            window.undo()
            self.wait(window)
            restored = float(window.project.runs[0].result.tables[page.TEST].iloc[0]["L"])
            self.expect(restored == 53.0, f"undo left L at {restored}")
            window.undo(redo=True)
            self.wait(window)
            redone = float(window.project.runs[0].result.tables[page.TEST].iloc[0]["L"])
            self.expect(redone == updated, f"redo left L at {redone}")
            window.undo()
            self.wait(window)
            affected = window.project.toggle_exclusion(title, [(0, 2)])
            window.refresh_runs(affected)
            self.wait(window)
            after = window.project.runs[0].result.tables[page.TEST].iloc[0]
            self.expect(int(after["N"]) == 3, f"exclusion left N at {after['N']}")
            window.undo()
            self.wait(window)
            back = window.project.runs[0].result.tables[page.TEST].iloc[0]
            self.expect(int(back["N"]) == 4 and float(back["L"]) == 53.0, "undo did not restore the excluded cell")

            project_path = self.folder / "page-ordered.alab"
            window.project.save(project_path)
            saved = window.project.runs[0].result.tables[page.TEST].copy()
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
                    pd.testing.assert_frame_equal(
                        reopened_run.result.tables[page.TEST], saved, check_dtype=False)
                    self.note(".alab reopened with the same Test sheet")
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
            self.app = QApplication.instance() or QApplication(["trama-page-ordered-smoke"])
            theme.load_fonts()
            self.notes.append(
                f"env: platform={platform.platform()}, python={sys.version.split()[0]}, "
                f"PySide6={PYSIDE_VERSION}, numpy={np.__version__}, pandas={pd.__version__}, "
                f"scipy={scipy.__version__}, matplotlib={matplotlib.__version__}, "
                f"QPA={self.app.platformName()}, dpr="
                f"{(self.app.primaryScreen().devicePixelRatio() if self.app.primaryScreen() else 'n/a')}"
            )
            self.notes.append("Windows native 100% and 150% DPI: NON PROVATO. This run uses the offscreen platform.")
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
    return PageOrderedSmoke(parser.parse_args(argv).folder).run()


if __name__ == "__main__":
    raise SystemExit(main())
