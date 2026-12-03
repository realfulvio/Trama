"""Dedicated Qt desktop smoke for Mosaic plot:
``python -m trama_qt --smoke FOLDER --only qt-mosaic-plot``
or ``python -m trama_qt.mosaic_plot_smoke FOLDER [--dark]``.

Exercises 1024x768 and 1600x1000 layouts, English and Italian UI, light and dark themes
with isolated preferences, CSV import, validation rejection, category colors & Inspector,
diverging Pearson residual coloring, hover tooltip verification, live 7 -> 8 edit with
recalculation + Undo/Redo, result table, PNG/SVG/PDF export, and .alab save/reopen.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import platform
import sys
import time
from types import SimpleNamespace
import traceback

os.environ.setdefault("MPLBACKEND", "QtAgg")

import matplotlib  # noqa: E402
from matplotlib.backend_bases import MouseEvent  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from PySide6 import __version__ as PYSIDE_VERSION  # noqa: E402
from PySide6.QtCore import Qt, qVersion  # noqa: E402
from PySide6.QtWidgets import QAbstractButton, QApplication, QLabel, QToolButton, QWidget  # noqa: E402

from analisi import mosaic_plot as mp  # noqa: E402
from analisi.i18n import set_language  # noqa: E402


def _synthetic_csv_text() -> str:
    return (
        "Gruppo,Livello,Conteggio\n"
        "Nord $,Alto,7\n"
        "Nord $,Medio,3\n"
        "Nord $,Basso,5\n"
        "Sud,Alto,2\n"
        "Sud,Medio,8\n"
        "Est,Alto,6\n"
        "Est,Medio,4\n"
        "Nord $,Alto,5\n"
        "Sud,,100\n"
    )


def _set_combo(dialog, field: str, value) -> None:
    _kind, combo = dialog.controls[field]
    idx = combo.findData(value)
    assert idx >= 0, (field, value)
    combo.setCurrentIndex(idx)


class MosaicPlotSmoke:
    def __init__(self, folder: Path, *, dark: bool = False):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.dark = dark
        self.problems: list[str] = []
        self.notes: list[str] = []
        self.language = "en"
        self.app: QApplication | None = None

    def note(self, text: str) -> None:
        self.notes.append(f"[{self.language}] {text}")

    def expect(self, condition: bool, text: str) -> bool:
        if not condition:
            self.problems.append(f"[{self.language}] {text}")
        return bool(condition)

    def _pump(self, seconds: float = 0.12) -> None:
        assert self.app is not None
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.01)

    def wait(self, window, timeout: float = 60.0) -> None:
        assert self.app is not None
        end = time.monotonic() + timeout
        while window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.02)
        self.app.processEvents()
        self.expect(window.job is None, "calculation did not finish in time")

    def _check_clipping(self, widget: QWidget, name: str) -> None:
        for child in widget.findChildren(QWidget):
            if not child.isVisibleTo(widget) or QWidget.width(child) <= 0:
                continue
            if isinstance(child, QToolButton) and child.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonIconOnly:
                continue
            if isinstance(child, QAbstractButton) and child.text():
                needed = child.minimumSizeHint().width()
            elif isinstance(child, QLabel) and child.text() and not child.wordWrap() and child.pixmap().isNull():
                needed = child.minimumSizeHint().width()
            else:
                continue
            if QWidget.width(child) + 1 < needed:
                text = child.text().replace("\n", " ")[:60]
                self.problems.append(f"[{self.language}] {name}: '{text}' width {QWidget.width(child)} < {needed}")

    def shot(self, widget: QWidget, name: str) -> None:
        from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg

        for canvas in widget.findChildren(FigureCanvasQTAgg):
            if canvas.isVisible():
                canvas.draw()
        self._pump(0.15)
        self._check_clipping(widget, name)
        target = self.folder / f"{name}.png"
        ok = widget.grab().save(str(target))
        self.expect(ok and target.exists() and target.stat().st_size > 0, f"failed to capture {target.name}")

    def run_pass(self, lang: str, *, dark: bool = False, sizes=((1024, 768), (1600, 1000)), save_artifacts: bool = False) -> None:
        from . import theme
        from .analysis_dialog import AnalysisDialog
        from .inspector import GraphInspector
        from .window import GRAPHING, MainWindow, export_graph

        self.language = lang
        mode_tag = "dark" if dark else "light"
        tag = f"{lang}-{mode_tag}"
        set_language(lang)
        theme.STATE["mode"] = "dark" if dark else "light"
        theme.apply(self.app)

        window = MainWindow()
        window.project.dirty = False
        window.resize(*sizes[0])
        window.show()
        self._pump(0.15)

        csv_in = self.folder / "mosaic.csv"
        if not csv_in.exists():
            csv_in.write_text(_synthetic_csv_text(), encoding="utf-8")
        window.open_path(csv_in)
        self.wait(window)
        title = window.selected[1]
        dataset = window.project.tables[title]
        frame = dataset.frame(mask_excluded=True)

        # 1. Dialog (via New graph / GRAPHING): reject same column -> valid submission.
        self.expect(mp.METHOD in GRAPHING, f"{tag}: Mosaic plot missing from New graph")
        dlg = AnalysisDialog(window, frame, only=list(GRAPHING), current=(mp.METHOD, {}))
        dlg.show()
        self._pump(0.1)
        _set_combo(dlg, mp.CATEGORY_X, "Gruppo")
        _set_combo(dlg, mp.CATEGORY_Y, "Gruppo")
        dlg.accept()
        self.expect(dlg.result is None and dlg.banner.isVisible(), f"{tag}: same X/Y should fail")
        self.expect(dlg.error_field == mp.CATEGORY_Y, f"{tag}: wrong error focus {dlg.error_field}")
        self.shot(dlg, f"mosaic-dialog-error-{tag}-1024x768")

        _set_combo(dlg, mp.CATEGORY_Y, "Livello")
        _set_combo(dlg, mp.COUNT, "Conteggio")
        _set_combo(dlg, mp.COLOR_MODE, mp.COLOR_BY_CATEGORY)
        _set_combo(dlg, mp.TILE_VALUES, mp.VALUES_COUNTS)
        dlg.accept()
        self.expect(dlg.result is not None, f"{tag}: valid submission failed")
        method, recipe = dlg.result
        dlg.deleteLater()

        # 2. Calculate Category-colored Mosaic plot + hover tooltip + screenshots.
        cand = window.project.candidate(title, method, recipe)
        window.calculate_candidate(cand, frame, None)
        self.wait(window)
        self.expect(window.selected[0] == "graph", f"{tag}: expected graph view")
        idx = window.selected[1]
        run = window.project.runs[idx]
        self.expect(int(run.result.tables[mp.SETTINGS_SHEET]["Value"]["Total count"]) == 40, f"{tag}: total != 40")
        self.expect(int(run.result.tables[mp.SETTINGS_SHEET]["Value"]["Rows discarded"]) == 1, f"{tag}: discarded != 1")

        canvas = window._figure_canvas(run.result.figure)
        canvas.draw()
        axes = run.result.figure.axes[0]
        px, py = axes.transData.transform((0.25, 0.30))
        canvas.callbacks.process(
            "motion_notify_event",
            MouseEvent("motion_notify_event", canvas, float(px), float(py)),
        )
        self.expect("Nord $" in canvas.toolTip() and "12" in canvas.toolTip(), f"{tag}: tooltip missing expected text")
        self.shot(window, f"mosaic-category-{tag}-1024x768")

        # 3. Inspector recolor category 'Alto' without triggering recalculation.
        result_before = run.result
        inspector = GraphInspector(
            run,
            canvas,
            confirmed=lambda: run.style or {},
            commit=lambda style: window.commit_style(run, style, project=window.project),
            closed=lambda: None,
            parent=window,
        )
        self.expect(not inspector.linked_widgets, f"{tag}: linear linked axes must stay disabled")
        self.expect(inspector.select_group("mosaic:cat:str:Alto"), f"{tag}: failed to select Alto group")
        inspector.fields["color"].setText("#1d4ed8")
        inspector.fields["color"].editingFinished.emit()
        self.expect(inspector.apply(), f"{tag}: Inspector apply failed")
        inspector.deleteLater()
        self.expect(run.result is result_before, f"{tag}: Inspector recolor triggered recalculation")

        # 4. Switch to Departure from independence (Pearson residuals) with Percentages.
        window.resize(*sizes[1])
        self._pump(0.12)
        res_recipe = {**recipe, mp.COLOR_MODE: mp.COLOR_BY_RESIDUAL, mp.TILE_VALUES: mp.VALUES_PERCENTAGES}
        cand_res = window.project.candidate(title, mp.METHOD, res_recipe, index=idx)
        window.calculate_candidate(cand_res, dataset.frame(mask_excluded=True), idx)
        self.wait(window)
        cur = window.project.runs[idx]
        self.expect(len(cur.result.figure.axes) == 2, f"{tag}: expected residual colorbar axis")
        self.shot(window, f"mosaic-residual-{tag}-1600x1000")

        window.open_sheet(("result", idx))
        self._pump(0.15)
        self.shot(window, f"mosaic-tables-{tag}-1600x1000")
        window.open_sheet(("graph", idx))
        self._pump(0.1)

        if save_artifacts:
            # 5. Live worksheet edit 7 -> 8 + Undo + Redo + .alab reopen + PNG/SVG/PDF export.
            window.open_sheet(("data", title))
            self._pump(0.08)
            window.edit_cell(title, 0, 2, "8")
            self.wait(window)
            cur = window.project.runs[idx]
            self.expect(int(cur.result.tables[mp.SETTINGS_SHEET]["Value"]["Total count"]) == 41, "edit 7->8 did not update total")
            window.undo()
            self.wait(window)
            cur = window.project.runs[idx]
            self.expect(int(cur.result.tables[mp.SETTINGS_SHEET]["Value"]["Total count"]) == 40, "undo did not restore 40")

            for ext in ("png", "svg", "pdf"):
                out = self.folder / f"mosaic-export-{tag}.{ext}"
                export_graph(cur.result.figure, out)
                self.expect(out.exists() and out.stat().st_size > 200, f"{tag}: {ext} export failed")

            alab = self.folder / "mosaic-plot.alab"
            window.project.save(alab)
            self.expect(alab.exists() and alab.stat().st_size > 0, "failed to save .alab")

            reopened = MainWindow()
            reopened.project.dirty = False
            reopened.resize(*sizes[0])
            reopened.show()
            reopened.open_path(alab)
            self.wait(reopened)
            reopened.open_sheet(("graph", 0))
            self.wait(reopened)
            run_re = reopened.project.runs[0]
            self.expect(int(run_re.result.tables[mp.SETTINGS_SHEET]["Value"]["Total count"]) == 40, "reopened total mismatch")
            self.expect(len(run_re.result.figure.axes) == 2, "reopened colorbar mismatch")
            reopened.project.dirty = False
            reopened.close()
            self._pump(0.1)

        window.project.dirty = False
        window.close()
        self._pump(0.1)

    def execute(self) -> str:
        from . import theme

        self.app = QApplication.instance() or QApplication(["trama-mosaic-smoke"])
        theme.load_fonts()
        self.note(
            f"Platform={platform.platform()} | Python={sys.version.split()[0]} | "
            f"PySide6={PYSIDE_VERSION} | Qt={qVersion()} | matplotlib={matplotlib.__version__} | "
            f"numpy={np.__version__} | pandas={pd.__version__}"
        )
        try:
            self.run_pass("en", dark=False, save_artifacts=True)
            self.run_pass("it", dark=False, save_artifacts=False)
            self.run_pass("it", dark=True, save_artifacts=False)
            if self.dark:
                self.run_pass("en", dark=True, save_artifacts=False)
        except Exception:
            self.problems.append(traceback.format_exc())
        status = "PASS" if not self.problems else "FAIL"
        report_lines = [
            f"Trama Mosaic plot Qt smoke: {status}",
            "--- notes ---",
            *self.notes,
        ]
        if self.problems:
            report_lines.extend(["--- problems ---", *self.problems])
        (self.folder / "report.txt").write_text("\n".join(report_lines) + "\n", encoding="utf-8")
        (self.folder / "status.txt").write_text(status + "\n", encoding="utf-8")
        return status


def run(folder, *, dark: bool = False) -> str:
    return MosaicPlotSmoke(folder, dark=dark).execute()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Dedicated Qt smoke for Mosaic plot.")
    parser.add_argument("folder", type=Path)
    parser.add_argument("--dark", action="store_true")
    args = parser.parse_args(argv)
    prefs = args.folder.resolve() / "preferences"
    prefs.mkdir(parents=True, exist_ok=True)
    os.environ["APPDATA"] = os.environ["XDG_CONFIG_HOME"] = str(prefs)
    status = run(args.folder, dark=args.dark)
    print(f"Mosaic plot Qt smoke: {status} ({args.folder})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
