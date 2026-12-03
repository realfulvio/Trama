"""Qt smoke for the Jonckheere–Terpstra test.

``python -m trama_qt.jonckheere_terpstra_smoke FOLDER`` or
``python -m trama_qt --smoke FOLDER --only qt-jonckheere-terpstra``.

Real window, isolated preferences. English light drives validation, the order, an edit and a
reopened project. Italian covers the captions. Both window sizes, light and dark. Evidence stays
in FOLDER. Native Windows at 96 and 144 DPI is not part of this run.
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
from PySide6.QtWidgets import QApplication, QDialog  # noqa: E402

from analisi import jonckheere_terpstra as jt  # noqa: E402
from analisi.i18n import set_language  # noqa: E402

EXAMPLE = Path(__file__).resolve().parent.parent / "tests" / "data" / "jonckheere_terpstra" / "dati.csv"
ORDER = ["Bassa", "Media", "Alta"]


def _fill(dialog, *, order=ORDER, method=jt.EXACT, alternative=jt.TWO_SIDED, layout=jt.GROUPED):
    from .jonckheere_terpstra_dialog import LevelOrder
    for name, value in ((jt.INPUT, layout), (jt.P_METHOD, method), (jt.ALTERNATIVE, alternative)):
        control = dialog.controls[name][1]
        index = control.findData(value)
        assert index >= 0, (name, value)
        control.setCurrentIndex(index)
    levels = dialog.controls[jt.GROUP_ORDER][1]
    assert isinstance(levels, LevelOrder)
    levels.set_levels(order)


class JonckheereTerpstraSmoke:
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
                  f"screen={screen}, size=1024x768")

        csv_path = self.folder / f"dose-{tag}.csv"
        csv_path.write_bytes(EXAMPLE.read_bytes())
        window.open_path(csv_path)
        self.wait(window)
        title = window.selected[1]

        def configure(dialog, *, fail=False):
            if dialog.method != jt.METHOD:
                dialog.method = jt.METHOD
                dialog.configure_fields()
            dialog.show()
            self._pump(0.1)
            if fail:
                _fill(dialog, order=["Bassa", "Media"])
                dialog.accept()
                self.expect(dialog.result is None and dialog.banner.isVisible(),
                            "a two-level order did not keep the dialog open")
                self.expect(dialog.error_field == jt.GROUP_ORDER, f"focus field is {dialog.error_field}")
                self.shot(dialog, f"{tag}-dialog-error-1024x768")
            _fill(dialog)
            self.expect(dialog.controls[jt.GROUP_ORDER][1].values() == ORDER, "the confirmed order was not kept")
            dialog.tabs.setCurrentIndex(0)
            self.shot(dialog, f"{tag}-dialog-1024x768")
            dialog.tabs.setCurrentIndex(1)
            self.shot(dialog, f"{tag}-test-1024x768")
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", lambda dialog: configure(dialog, fail=full)):
            window.analyze(jt.METHOD)
        self.wait(window)
        run = window.project.runs[0]
        self.expect(run.calculation_error is None, f"calculation error: {run.calculation_error}")
        if run.result is None:
            self.problems.append(f"[{lang}] no result")
            window.project.dirty = False
            window.close()
            return
        row = run.result.tables[jt.TEST_SHEET].iloc[0]
        self.expect(float(row["J"]) == 25.5, f"J is {row['J']}")
        self.expect(abs(float(row["p"]) - 0.007142857142857143) < 1e-15, f"p is {row['p']}")
        self.note(f"J {float(row['J'])}, p {float(row['p'])}, assignments {int(row['Assignments'])}")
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
            edited = window.edit_cell(title, 1, 1, "9")
            self.expect(edited is not False, "the Bassa response was not edited")
            self.wait(window)
            updated = float(window.project.runs[0].result.tables[jt.TEST_SHEET].iloc[0]["J"])
            self.expect(updated != 25.5, "editing the response left J unchanged")
            self.note(f"after editing the Bassa response 1 to 9: J {updated}")
            window.undo()
            self.wait(window)
            restored = float(window.project.runs[0].result.tables[jt.TEST_SHEET].iloc[0]["J"])
            self.expect(restored == 25.5, f"undo left J at {restored}")
            window.undo(redo=True)
            self.wait(window)
            redone = float(window.project.runs[0].result.tables[jt.TEST_SHEET].iloc[0]["J"])
            self.expect(redone == updated, f"redo left J at {redone}")
            window.undo()
            self.wait(window)

            project_path = self.folder / "jonckheere-terpstra.alab"
            window.project.save(project_path)
            saved = window.project.runs[0].result.tables[jt.TEST_SHEET].copy()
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
                        reopened_run.result.tables[jt.TEST_SHEET], saved, check_dtype=False)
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
            self.app = QApplication.instance() or QApplication(["trama-jonckheere-terpstra-smoke"])
            theme.load_fonts()
            self.notes.append(
                f"env: platform={platform.platform()}, python={sys.version.split()[0]}, "
                f"PySide6={PYSIDE_VERSION}, numpy={np.__version__}, pandas={pd.__version__}, "
                f"scipy={scipy.__version__}, matplotlib={matplotlib.__version__}, "
                f"QPA={self.app.platformName()}, dpr="
                f"{(self.app.primaryScreen().devicePixelRatio() if self.app.primaryScreen() else 'n/a')}"
            )
            screen = self.app.primaryScreen()
            if screen is not None:
                self.notes.append(f"platform {self.app.platformName()}, device pixel ratio {screen.devicePixelRatio()}")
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
    return JonckheereTerpstraSmoke(parser.parse_args(argv).folder).run()


if __name__ == "__main__":
    raise SystemExit(main())
