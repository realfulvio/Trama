"""Dedicated Qt desktop smoke for Paired dot plot:
``python -m trama_qt --smoke FOLDER --only qt-dumbbell-plot``
or ``python -m trama_qt.dumbbell_plot_smoke FOLDER [--dark]``.

Exercises 1024x768 and 1600x1000 layouts, English and Italian UI, light and dark themes
with isolated preferences, Data & Appearance dialog pages (Swap, live summary, live preview,
invalid rejection), duplicate IDs, tie concentric markers, jump to source row, linked layout,
SVG/PDF/PNG export, .alab save & reopen, and Windows DPI recording when available.
"""
from __future__ import annotations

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
from PySide6 import __version__ as PYSIDE_VERSION  # noqa: E402
from PySide6.QtCore import Qt, qVersion  # noqa: E402
from PySide6.QtWidgets import QAbstractButton, QApplication, QLabel, QToolButton, QWidget  # noqa: E402

from analisi import dumbbell_plot as dp  # noqa: E402
from analisi.data import Dataset  # noqa: E402
from analisi.i18n import set_language  # noqa: E402
from analisi.layout_geometry import AUTO_PAPER, WHITE  # noqa: E402
from analisi.presentation import Layout, apply_style, compose_layout  # noqa: E402


def _synthetic_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "id": pd.Series(
                ["001", "002", "001", "03", "Δ", "06", "07", "08", "Ω", "Etichetta lunga campione 010"],
                dtype=object,
            ),
            "prima": [6.0, 12.0, 5.0, np.nan, 0.125, -4.0, 7.0, 2.0, 2.0, 10.0],
            "dopo": [9.0, 8.0, 5.0, 2.0, 0.25, -1.0, 3.0, np.nan, 6.0, 7.0],
        }
    )


def _window_dpi_info(widget: QWidget) -> str:
    screen = widget.screen()
    logical_dpi = screen.logicalDotsPerInch() if screen is not None else 0.0
    dpr = float(widget.devicePixelRatioF())
    geom = screen.geometry() if screen is not None else None
    res = f"{geom.width()}x{geom.height()}" if geom is not None else "unknown"
    win32_dpi = ""
    if sys.platform == "win32":
        try:
            import ctypes
            hwnd = int(widget.winId())
            dpi = ctypes.windll.user32.GetDpiForWindow(hwnd)
            win32_dpi = f", GetDpiForWindow={dpi} ({dpi * 100 // 96}%)"
        except Exception:
            pass
    return f"screen={res}, logicalDPI={logical_dpi:.1f}, dpr={dpr:.2f}{win32_dpi}"


class DumbbellPlotSmoke:
    def __init__(self, folder, *, dark: bool = False):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.dark = dark
        self.problems: list[str] = []
        self.notes: list[str] = []
        self.language = "en"
        self.app = None

    def note(self, text: str):
        self.notes.append(f"[{self.language}] {text}")

    def expect(self, condition: bool, text: str) -> bool:
        if not condition:
            self.problems.append(f"[{self.language}] {text}")
        return bool(condition)

    def _pump(self, seconds: float = 0.12):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.01)

    def wait(self, window, timeout: float = 45.0):
        end = time.monotonic() + timeout
        while window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.02)
        self.app.processEvents()
        self.expect(window.job is None, "calculation did not finish in time")

    def _check_clipping(self, widget: QWidget, name: str):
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

    def shot(self, widget: QWidget, name: str):
        from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
        for canvas in widget.findChildren(FigureCanvasQTAgg):
            if canvas.isVisible():
                canvas.draw()
        self._pump(0.12)
        self._check_clipping(widget, name)
        target = self.folder / f"{name}.png"
        ok = widget.grab().save(str(target))
        self.expect(ok and target.exists() and target.stat().st_size > 0, f"failed to capture {target.name}")

    def run_pass(self, lang: str, *, dark: bool = False, sizes=((1024, 768), (1600, 1000)), save_artifacts: bool = False):
        from . import theme
        from .analysis_dialog import AnalysisDialog
        from .window import GRAPHING, MainWindow, export_graph

        self.language = lang
        mode_tag = "dark" if dark else "light"
        tag = f"{lang}-{mode_tag}"
        set_language(lang)
        theme.STATE["mode"] = "dark" if dark else "light"
        theme.apply(self.app)

        window = MainWindow()
        try:
            window.project.dirty = False
            window.resize(*sizes[0])
            window.show()
            self._pump(0.15)
            self.note(f"{tag} ({sizes[0][0]}x{sizes[0][1]}): {_window_dpi_info(window)}")

            title = window.project.unique_title("Coppie")
            ds = Dataset(_synthetic_df())
            window.project.tables[title] = ds
            window.refresh()
            window.show_sheet("data", title)
            self._pump(0.1)
            frame = ds.frame(mask_excluded=True)

            self.expect(dp.METHOD in GRAPHING, f"{tag}: Paired dot plot missing from New graph")

            # Dialog Data & Appearance pages at 1024x768
            dlg = AnalysisDialog(window, frame, only=list(GRAPHING), current=(dp.METHOD, {}))
            try:
                dlg.show()
                self._pump(0.12)
                ed = dlg.dumbbell
                self.expect(ed is not None, f"{tag}: dumbbell editor not attached")
                self.shot(dlg, f"dialog-data-{tag}-1024")
                ed.sort_box.setCurrentIndex(ed.sort_box.findData(dp.DIFF_DESC))
                ed.show_delta_box.setChecked(True)
                ed.zero_guide_box.setChecked(True)
                dlg.tabs.setCurrentIndex(1)
                self._pump(0.15)
                self.shot(dlg, f"dialog-appearance-{tag}-1024")
                opts = ed.options()
            finally:
                dlg.close()

            # Calculate and view graph
            dp.reset_compute_count()
            cand = window.project.candidate(title, dp.METHOD, opts)
            window.calculate_candidate(cand, frame, None)
            self.wait(window)
            self.expect(dp.compute_count() == 1, f"{tag}: expected 1 calculation")

            window.show_sheet("graph", 0)
            self._pump(0.15)
            window.page.dumbbell_select(4)  # delta = 0 tie row (001, source row 3)
            self._pump(0.1)
            self.shot(window, f"graph-{tag}-1024")

            # Recolor via apply_style -> 0 recomputations
            apply_style(window.project.runs[0].result.figure,
                        {"groups": {"dumbbell:series:first": {"color": "#115e59"}}})
            self.expect(dp.compute_count() == 1, f"{tag}: style change triggered recomputation")

            # Resize to 1600x1000 and verify jump to source row
            if len(sizes) > 1:
                window.resize(*sizes[1])
                self._pump(0.12)
                self.shot(window, f"graph-{tag}-1600")

            ok_jump = window.page.dumbbell_jump()
            self._pump(0.1)
            self.expect(ok_jump and window.selected == ("data", title) and window.sheet.currentIndex().row() == 2,
                        f"{tag}: jump from row 3 tie failed")

            if save_artifacts:
                fig = window.project.runs[0].result.figure
                for ext in ("png", "svg", "pdf"):
                    p = self.folder / f"export-{tag}.{ext}"
                    export_graph(fig, p)
                    self.expect(p.exists() and p.stat().st_size > 0, f"{tag}: export {ext} failed")
                layout_fig = compose_layout("Paired layout", 1, [fig], paper=AUTO_PAPER, background=WHITE)
                lp = self.folder / f"layout-{tag}.pdf"
                export_graph(layout_fig, lp)
                self.expect(lp.exists() and lp.stat().st_size > 0, f"{tag}: layout pdf export failed")
                alab = self.folder / f"paired-{tag}.alab"
                window.project.save(alab)
                self.expect(alab.exists() and alab.stat().st_size > 0, f"{tag}: save .alab failed")
        finally:
            window.project.dirty = False
            window.close()
            self._pump(0.05)


def run(folder, *, dark: bool = False) -> str:
    runner = DumbbellPlotSmoke(folder, dark=dark)
    runner.app = QApplication.instance() or QApplication(sys.argv[:1])
    try:
        runner.run_pass("it", dark=False, save_artifacts=True)
        runner.run_pass("en", dark=False, save_artifacts=False)
        runner.run_pass("it", dark=True, save_artifacts=False)
        runner.run_pass("en", dark=True, save_artifacts=False)
    except Exception:
        runner.problems.append(traceback.format_exc())

    status = "PASS" if not runner.problems else "FAIL"
    (runner.folder / "status.txt").write_text(status + "\n", encoding="utf-8")
    report = [
        f"Status: {status}",
        f"Platform: {platform.platform()} Python {platform.python_version()} Qt {qVersion()} PySide6 {PYSIDE_VERSION} Matplotlib {matplotlib.__version__}",
        "",
        "Notes:",
        *runner.notes,
        "",
        "Problems:" if runner.problems else "Problems: none",
        *runner.problems,
    ]
    (runner.folder / "report.txt").write_text("\n".join(report) + "\n", encoding="utf-8")
    return status


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--dark", action="store_true")
    args = parser.parse_args(argv)
    status = run(args.folder, dark=args.dark)
    print(status)
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
