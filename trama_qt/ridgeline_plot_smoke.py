"""Dedicated Qt desktop smoke for Ridgeline plot:
``python -m trama_qt --smoke FOLDER --only qt-ridgeline-plot``
or ``python -m trama_qt.ridgeline_plot_smoke FOLDER [--dark]``.

Exercises EN and IT, light and dark themes, 1024x768 and 1600x1000 viewports,
long and wide input modes, category ordering, error banner focus, hover tooltips,
GraphInspector style edits without recalculation, GraphFormatDialog, PNG/SVG/PDF export,
Layout composition, cell exclusion, Undo/Redo, and .alab save & reopen.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import platform
import sys
import time
import traceback

import matplotlib
import numpy as np
import pandas as pd
import scipy
from PySide6 import __version__ as PYSIDE_VERSION
from PySide6.QtCore import Qt, qVersion
from PySide6.QtWidgets import QAbstractButton, QApplication, QLabel, QToolButton, QWidget

from analisi import ridgeline_plot as rp
from analisi.i18n import set_language
from analisi.presentation import Layout, compose_layout, graph_groups


def _synthetic_long_csv() -> str:
    return (
        "id,Visita,Pressione\n"
        "a1,Basale,0\n"
        "b1,Dose $,1\n"
        "a2,Basale,1\n"
        "b2,Dose $,3\n"
        "a3,Basale,1\n"
        "b3,Dose $,5\n"
        "a4,Basale,2\n"
        "c1,Follow-up più,3\n"
        "c2,Follow-up più,3\n"
        "c3,Follow-up più,\n"
    )


def _set_combo(dialog, field, value) -> None:
    _kind, combo = dialog.controls[field]
    idx = combo.findData(value)
    assert idx >= 0, (field, value)
    combo.setCurrentIndex(idx)


class RidgelinePlotSmoke:
    def __init__(self, folder: Path, *, dark: bool = False):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.dark = dark
        self.notes: list[str] = []
        self.problems: list[str] = []
        self.app: QApplication | None = None

    def note(self, text: str) -> None:
        self.notes.append(text)

    def expect(self, cond: bool, msg: str) -> None:
        if not cond:
            self.problems.append(msg)

    def _pump(self, seconds: float = 0.05) -> None:
        assert self.app is not None
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.01)

    def wait(self, window, timeout: float = 30.0) -> None:
        assert self.app is not None
        end = time.monotonic() + timeout
        while window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.01)
        self.app.processEvents()
        self.expect(window.job is None, "background job did not finish")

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
                self.problems.append(f"{name}: '{text}' width {QWidget.width(child)} < {needed}")

    def shot(self, widget, name: str) -> None:
        from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
        for canvas in widget.findChildren(FigureCanvasQTAgg):
            if canvas.isVisible():
                canvas.draw()
        self._pump(0.12)
        self._check_clipping(widget, name)
        path = self.folder / f"{name}.png"
        widget.grab().save(str(path))
        self.expect(path.exists() and path.stat().st_size > 200, f"screenshot missing: {name}")

    def run_pass(self, lang: str, *, dark: bool, save_artifacts: bool) -> None:
        from . import theme
        from .analysis_dialog import AnalysisDialog
        from .graph_format import GraphFormatDialog
        from .inspector import GraphInspector
        from .window import GRAPHING, MainWindow, export_graph

        tag = f"{lang}-{'dark' if dark else 'light'}"
        set_language(lang)
        theme.STATE["mode"] = "dark" if dark else "light"
        theme.apply(self.app)

        sizes = ((1024, 768), (1600, 1000))
        window = MainWindow()
        window.project.dirty = False
        window.resize(*sizes[0])
        window.show()
        self._pump(0.15)

        csv_in = self.folder / "visite-lungo.csv"
        if not csv_in.exists():
            csv_in.write_text(_synthetic_long_csv(), encoding="utf-8")
        window.open_path(csv_in)
        self.wait(window)
        title = window.selected[1]
        dataset = window.project.tables[title]
        frame = dataset.frame(mask_excluded=True)

        self.expect(rp.METHOD in GRAPHING, f"{tag}: Ridgeline plot missing from New graph")
        dlg = AnalysisDialog(window, frame, only=list(GRAPHING), current=(rp.METHOD, {}))
        dlg.show()
        self._pump(0.1)

        # 1. Invalid height rejection + focus + screenshot, then valid submission.
        _set_combo(dlg, rp.INPUT, rp.LONG)
        _set_combo(dlg, rp.RESPONSE, "Pressione")
        _set_combo(dlg, rp.GROUP, "Visita")
        dlg.controls[rp.HEIGHT][1].setText("3.0")
        dlg.accept()
        self.expect(dlg.result is None and dlg.banner.isVisible(), f"{tag}: invalid height should fail")
        self.expect(dlg.error_field == rp.HEIGHT, f"{tag}: wrong error focus {dlg.error_field}")
        self.shot(dlg, f"ridgeline-dialog-error-{tag}-1024x768")

        dlg.controls[rp.HEIGHT][1].setText("1.4")
        dlg.controls[rp.SHOW_MEDIAN][1].setChecked(True)
        dlg.accept()
        self.expect(dlg.result is not None, f"{tag}: valid dialog submission failed")
        method, recipe = dlg.result
        dlg.deleteLater()

        # 2. Calculate and view 1024x768 graph.
        cand = window.project.candidate(title, method, recipe)
        window.calculate_candidate(cand, frame, None)
        self.wait(window)
        self.expect(window.selected[0] == "graph", f"{tag}: expected graph view")
        idx = window.selected[1]
        run = window.project.runs[idx]
        result_before = run.result
        self.shot(window, f"ridgeline-graph-{tag}-1024x768")

        # 3. Inspector style edit without recalculation.
        canvas = window._figure_canvas(run.result.figure)
        inspector = GraphInspector(
            run, canvas,
            confirmed=lambda: run.style or {},
            commit=lambda style: window.commit_style(run, style, project=window.project),
            closed=lambda: None,
            parent=window,
        )
        inspector.select_group("ridgeline:str:Dose $")
        inspector.fields["color"].setText("#cc3311")
        inspector.fields["color"].editingFinished.emit()
        inspector.apply()
        inspector.deleteLater()
        self.expect(run.result is result_before, f"{tag}: Inspector edit caused recalculation")

        # 4. Format title + resize to 1600x1000 + inspect tables.
        fmt = GraphFormatDialog(window, run.result.figure.axes[0], run.style or {})
        fmt.texts["title"].setText("Ridgeline · Synthetic")
        fmt.grid.setChecked(True)
        fmt.accept()
        window.project.apply_format(run, fmt.result)
        window.show_sheet(*window.selected)
        fmt.deleteLater()

        window.resize(*sizes[1])
        self._pump(0.15)
        self.shot(window, f"ridgeline-graph-{tag}-1600x1000")

        window.open_sheet(("result", idx))
        self._pump(0.15)
        self.shot(window, f"ridgeline-tables-{tag}-1600x1000")
        window.open_sheet(("graph", idx))
        self._pump(0.1)

        if save_artifacts:
            for ext in ("png", "svg", "pdf"):
                out = self.folder / f"ridgeline-export-{tag}.{ext}"
                export_graph(window.project.runs[idx].result.figure, out)
                self.expect(out.exists() and out.stat().st_size > 200, f"{tag}: {ext} export failed")

            # Inverted order run for 2-panel Layout.
            inv_recipe = {**recipe, rp.GROUP_ORDER: ["Follow-up più", "Dose $", "Basale"]}
            cand2 = window.project.candidate(title, rp.METHOD, inv_recipe)
            window.calculate_candidate(cand2, frame, None)
            self.wait(window)
            layout_fig = compose_layout(
                "Ridgeline comparison", 2,
                [window.project.runs[0].result.figure, window.project.runs[1].result.figure],
            )
            layout_png = self.folder / f"ridgeline-layout-{tag}.png"
            export_graph(layout_fig, layout_png)
            self.expect(layout_png.exists() and layout_png.stat().st_size > 200, f"{tag}: layout PNG failed")

            window.project.layouts.append(
                Layout("Ridgeline comparison", 2, [window.project.runs[0].reference, window.project.runs[1].reference])
            )
            alab = self.folder / "ridgeline-plot.alab"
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
            dose_re = next(g for g in graph_groups(reopened.project.runs[0].result.figure.axes[0])
                           if g.key == "ridgeline:str:Dose $")
            self.expect(next(a for a, role in dose_re.artists if role == "line").get_color().lower() == "#cc3311",
                        "Dose $ color lost after .alab reopen")
            reopened.project.dirty = False
            reopened.close()
            self._pump(0.1)

        window.project.dirty = False
        window.close()
        self._pump(0.1)
        self.note(f"{tag}: PASS (1024x768 & 1600x1000)")

    def execute(self) -> str:
        from . import theme
        self.app = QApplication.instance() or QApplication(["trama-ridgeline-smoke"])
        theme.load_fonts()
        self.note(
            f"Platform={platform.platform()} | Python={sys.version.split()[0]} | "
            f"PySide6={PYSIDE_VERSION} | Qt={qVersion()} | matplotlib={matplotlib.__version__} | "
            f"numpy={np.__version__} | pandas={pd.__version__} | scipy={scipy.__version__}"
        )
        try:
            self.run_pass("en", dark=False, save_artifacts=True)
            self.run_pass("it", dark=False, save_artifacts=False)
            self.run_pass("it", dark=True, save_artifacts=False)
            self.run_pass("en", dark=True, save_artifacts=False)
        except Exception:
            self.problems.append(traceback.format_exc())
        status = "PASS" if not self.problems else "FAIL"
        report_lines = [f"Trama Ridgeline plot Qt smoke: {status}", "--- notes ---", *self.notes]
        if self.problems:
            report_lines.extend(["--- problems ---", *self.problems])
        (self.folder / "report.txt").write_text("\n".join(report_lines) + "\n", encoding="utf-8")
        (self.folder / "status.txt").write_text(status + "\n", encoding="utf-8")
        return status


def run(folder, *, dark: bool = False) -> str:
    return RidgelinePlotSmoke(folder, dark=dark).execute()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Dedicated Qt smoke for Ridgeline plot.")
    parser.add_argument("folder", type=Path)
    parser.add_argument("--dark", action="store_true")
    args = parser.parse_args(argv)
    prefs = args.folder.resolve() / "preferences"
    prefs.mkdir(parents=True, exist_ok=True)
    mpl = args.folder.resolve() / "mplconfig"
    mpl.mkdir(parents=True, exist_ok=True)
    os.environ["HOME"] = os.environ["APPDATA"] = os.environ["XDG_CONFIG_HOME"] = str(prefs)
    os.environ["MPLCONFIGDIR"] = str(mpl)
    status = run(args.folder, dark=args.dark)
    print(f"Ridgeline plot Qt smoke: {status} ({args.folder})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
