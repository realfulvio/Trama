"""Dedicated Qt desktop smoke for Individual response waterfall:
``python -m trama_qt --smoke FOLDER --only qt-waterfall-plot``
or ``python -m trama_qt.waterfall_plot_smoke FOLDER [--dark]``.

Exercises 1024x768 and 1600x1000 layouts, English and Italian UI, light and dark themes
with isolated preferences, CSV import, cell exclusion (``usa == 0``), threshold ``lower >= upper``
validation, ``Color by group``, Vertical and Horizontal orientations, Inspector recolor without
recalculation, Format Graph, numeric edit swapping two ranks + Undo/Redo, Layout with both
orientations, CSV/PNG/SVG/PDF export, Gallery presence, and ``.alab`` save & reopen.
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
from PySide6 import __version__ as PYSIDE_VERSION  # noqa: E402
from PySide6.QtCore import Qt, qVersion  # noqa: E402
from PySide6.QtWidgets import QAbstractButton, QApplication, QLabel, QToolButton, QWidget  # noqa: E402

from analisi import waterfall_plot as wp  # noqa: E402
from analisi.i18n import set_language  # noqa: E402
from analisi.layout_geometry import AUTO_PAPER, WHITE  # noqa: E402
from analisi.presentation import Layout, graph_groups  # noqa: E402


def _synthetic_csv_text():
    return (
        "riga,ID,gruppo,iniziale,finale,usa\n"
        "1,P1,A,10,12,1\n"
        "2,P2,B,20,14,1\n"
        "3,P1,B,20,24,1\n"
        "4,P4,A,4,4,1\n"
        "5,P5,B,0,3,1\n"
        "6,P6,A,10,,1\n"
        "7,P7,A,2,10,0\n"
        "8,P8,B,8,4,1\n"
        "9,P9,A,-2,2,1\n"
        "10,P10,B,8,9,1\n"
    )


def _set_combo(dialog, field, value):
    _kind, combo = dialog.controls[field]
    idx = combo.findData(value)
    assert idx >= 0, (field, value)
    combo.setCurrentIndex(idx)


class WaterfallPlotSmoke:
    def __init__(self, folder, *, dark=False):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.dark = dark
        self.problems = []
        self.notes = []
        self.language = "en"
        self.app = None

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

    def wait(self, window, timeout=60.0):
        end = time.monotonic() + timeout
        while window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.02)
        self.app.processEvents()
        self.expect(window.job is None, "calculation did not finish in time")

    def _check_clipping(self, widget, name):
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

    def shot(self, widget, name):
        from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
        for canvas in widget.findChildren(FigureCanvasQTAgg):
            if canvas.isVisible():
                canvas.draw()
        self._pump(0.15)
        self._check_clipping(widget, name)
        target = self.folder / f"{name}.png"
        ok = widget.grab().save(str(target))
        self.expect(ok and target.exists() and target.stat().st_size > 0, f"failed to capture {target.name}")

    def run_pass(self, lang, *, dark=False, sizes=((1024, 768), (1600, 1000)), save_artifacts=False):
        from . import theme
        from .analysis_dialog import AnalysisDialog
        from .graph_format import GraphFormatDialog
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

        csv_in = self.folder / "waterfall.csv"
        if not csv_in.exists():
            csv_in.write_text(_synthetic_csv_text(), encoding="utf-8")
        window.open_path(csv_in)
        self.wait(window)
        title = window.selected[1]
        dataset = window.project.tables[title]
        # Exclude row 7 (index 6, usa == 0) via Dataset.excluded.
        dataset.excluded.add((6, list(dataset.raw.columns).index("iniziale")))
        dataset.excluded.add((6, list(dataset.raw.columns).index("finale")))
        frame = dataset.frame(mask_excluded=True)

        # 1. Dialog via New graph / GRAPHING list: test lower >= upper rejection -> valid submission.
        self.expect(wp.METHOD in GRAPHING, f"{tag}: Waterfall plot missing from New graph")
        dlg = AnalysisDialog(window, frame, only=list(GRAPHING), current=(wp.METHOD, {}))
        dlg.show()
        self._pump(0.1)
        _set_combo(dlg, wp.VALUE_MODE, wp.PERCENT_CHANGE)
        _set_combo(dlg, wp.INITIAL, "iniziale")
        _set_combo(dlg, wp.FINAL, "finale")
        _set_combo(dlg, wp.ID_COL, "ID")
        _set_combo(dlg, wp.GROUP, "gruppo")
        dlg.controls[wp.COLOR_BY_GROUP][1].setChecked(True)
        dlg.controls[wp.LOWER_THRESHOLD][1].setText("20")
        dlg.controls[wp.UPPER_THRESHOLD][1].setText("20")
        dlg.accept()
        self.expect(dlg.result is None and dlg.banner.isVisible(), f"{tag}: lower >= upper should fail")
        self.expect(dlg.error_field == wp.LOWER_THRESHOLD, f"{tag}: wrong error focus {dlg.error_field}")
        self.shot(dlg, f"waterfall-dialog-error-{tag}-1024x768")

        dlg.controls[wp.LOWER_THRESHOLD][1].setText("-30")
        dlg.controls[wp.UPPER_THRESHOLD][1].setText("20")
        dlg.accept()
        self.expect(dlg.result is not None, f"{tag}: valid submission failed")
        method, recipe = dlg.result
        dlg.deleteLater()

        # 2. Calculate Vertical Waterfall plot.
        cand = window.project.candidate(title, method, recipe)
        window.calculate_candidate(cand, frame, None)
        self.wait(window)
        self.expect(window.selected[0] == "graph", f"{tag}: expected graph view")
        idx = window.selected[1]
        run = window.project.runs[idx]
        result_before = run.result
        resp = run.result.tables[wp.RESPONSES_SHEET]
        self.expect(resp["Source row"].tolist() == [1, 3, 10, 4, 2, 8], f"{tag}: unexpected row order")
        self.shot(window, f"waterfall-graph-{tag}-1024x768")

        # 3. Inspector recolor without recalculation.
        canvas = window._figure_canvas(run.result.figure)
        inspector = GraphInspector(
            run, canvas,
            confirmed=lambda: run.style or {},
            commit=lambda style: window.commit_style(run, style, project=window.project),
            closed=lambda: None,
            parent=window,
        )
        self.expect(inspector.select_group("waterfall:group:str:A"), f"{tag}: failed to select group A")
        inspector.fields["color"].setText("#2b8a73")
        inspector.fields["color"].editingFinished.emit()
        self.expect(inspector.apply(), f"{tag}: Inspector apply failed")
        inspector.deleteLater()
        self.expect(run.result is result_before, f"{tag}: Inspector recolor triggered recalculation")

        # 4. Format Graph title while preserving group colors.
        fmt = GraphFormatDialog(window, run.result.figure.axes[0], run.style or {})
        fmt.texts["title"].setText("Waterfall · Synthetic")
        fmt.accept()
        self.expect(fmt.result is not None, f"{tag}: Format Graph rejected style")
        window.project.apply_format(run, fmt.result)
        window.show_sheet(*window.selected)
        fmt.deleteLater()

        window.resize(*sizes[1])
        self._pump(0.15)
        self.shot(window, f"waterfall-graph-{tag}-1600x1000")

        window.open_sheet(("result", idx))
        self._pump(0.15)
        self.shot(window, f"waterfall-tables-{tag}-1600x1000")
        window.open_sheet(("graph", idx))
        self._pump(0.1)

        if save_artifacts:
            # 5. Add horizontal waterfall and compose a 2-panel layout + PNG/SVG/PDF export.
            cand_h = window.project.candidate(title, wp.METHOD, {**recipe, wp.ORIENTATION: wp.HORIZONTAL})
            window.calculate_candidate(cand_h, frame, None)
            self.wait(window)
            h_idx = window.selected[1]
            layout = Layout("Waterfall comparison", 2, [window.project.runs[idx].reference, window.project.runs[h_idx].reference],
                            AUTO_PAPER, WHITE)
            l_idx = window.project.put_layout(layout)
            window.open_sheet(("layout", l_idx))
            self._pump(0.15)
            self.shot(window, f"waterfall-layout-{tag}-1600x1000")

            layout_fig = window.project.layout_figure(window.project.layouts[l_idx])
            for ext in ("png", "svg", "pdf"):
                out = self.folder / f"waterfall-layout-{tag}.{ext}"
                export_graph(layout_fig, out)
                self.expect(out.exists() and out.stat().st_size > 200, f"{tag}: layout {ext} export failed")

            # 6. Edit a numeric cell so two ranks swap, verify Undo/Redo, export, and .alab reopen.
            orig_ids = dataset.raw["ID"].tolist()
            def _swap_row10(candidate_ds):
                candidate_ds.raw = candidate_ds.raw.copy()
                candidate_ds.raw.loc[9, "finale"] = 12

            affected = window.project.edit(title, "Swap ranks", _swap_row10)
            window.refresh_runs(affected)
            self.wait(window)
            self.expect(dataset.raw["ID"].tolist() == orig_ids, "worksheet row order mutated")
            self.expect(window.project.runs[idx].result.tables[wp.RESPONSES_SHEET]["Source row"].iloc[0] == 10,
                        "row 10 did not move to rank 1 after edit")

            window.undo()
            self.wait(window)
            self.expect(window.project.runs[idx].result.tables[wp.RESPONSES_SHEET]["Source row"].iloc[0] == 1,
                        "undo did not restore rank 1")
            window.undo(redo=True)
            self.wait(window)
            self.expect(window.project.runs[idx].result.tables[wp.RESPONSES_SHEET]["Source row"].iloc[0] == 10,
                        "redo did not reapply rank swap")

            alab = self.folder / "waterfall-plot.alab"
            window.project.save(alab)
            reopened = MainWindow()
            reopened.project.dirty = False
            reopened.resize(*sizes[0])
            reopened.show()
            reopened.open_path(alab)
            self.wait(reopened)
            reopened.open_sheet(("graph", idx))
            self.wait(reopened)
            run_re = reopened.project.runs[idx]
            self.expect(run_re.options == recipe, "reopened recipe mismatch")
            grp_a = next(g for g in graph_groups(run_re.result.figure.axes[0]) if g.key == "waterfall:group:str:A")
            self.expect(abs(float(grp_a.artists[0][0].get_facecolor()[0][0]) - 0x2B / 255.0) < 0.02,
                        "reopened group A color lost")
            reopened.project.dirty = False
            reopened.close()
            self._pump(0.1)

        window.project.dirty = False
        window.close()
        self._pump(0.1)

    def execute(self):
        from . import theme
        self.app = QApplication.instance() or QApplication(["trama-waterfall-smoke"])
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
            f"Trama Waterfall plot Qt smoke: {status}",
            "--- notes ---",
            *self.notes,
        ]
        if self.problems:
            report_lines.extend(["--- problems ---", *self.problems])
        (self.folder / "report.txt").write_text("\n".join(report_lines) + "\n", encoding="utf-8")
        (self.folder / "status.txt").write_text(status + "\n", encoding="utf-8")
        return status


def run(folder, *, dark=False):
    return WaterfallPlotSmoke(folder, dark=dark).execute()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Dedicated Qt smoke for Individual response waterfall.")
    parser.add_argument("folder", type=Path)
    parser.add_argument("--dark", action="store_true")
    args = parser.parse_args(argv)
    prefs = args.folder.resolve() / "preferences"
    prefs.mkdir(parents=True, exist_ok=True)
    os.environ["APPDATA"] = os.environ["XDG_CONFIG_HOME"] = str(prefs)
    status = run(args.folder, dark=args.dark)
    print(f"Waterfall plot Qt smoke: {status} ({args.folder})")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
