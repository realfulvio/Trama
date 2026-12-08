"""Desktop Qt smoke suite and screenshot generator for the calendar heat map (IT/EN, light/dark, two sizes)."""
from __future__ import annotations

import datetime as dt
import json
import math
from pathlib import Path
import time
from unittest import mock
import xml.etree.ElementTree as ET

import pandas as pd
from PySide6.QtWidgets import QApplication, QDialog

from analisi import calendar_heatmap as engine
from analisi.i18n import set_language
from analisi.presentation import Layout

from . import theme
from .analysis_dialog import AnalysisDialog
from .window import MainWindow, export_graph

GIORNI = """ID,Data,Valore
r1,2024-02-29,4
r2,2024-02-29,-1
r3,2024-03-01,0
r4,2024-03-03,2
r5,2024-03-04,
r6,2023-12-31,5
r7,2024-01-01,3
r8,2024-02-30,8
r9,2024-03-03,NaN
r10,2024-03-05,7
"""
LEAP = dt.date(2024, 2, 29).toordinal()


def two_years() -> pd.DataFrame:
    """Synthetic daily balance over 2023-2024: seasonal, signed, with gaps, zeros and repeated dates."""
    rows = []
    day = dt.date(2023, 1, 1)
    while day <= dt.date(2024, 12, 31):
        n = day.toordinal()
        if n % 11 == 3:  # a day with no reading
            day += dt.timedelta(days=1)
            continue
        season = math.sin(2 * math.pi * (day.timetuple().tm_yday - 80) / 365.25)
        weekday = -0.6 if day.weekday() >= 5 else 0.25
        value = round(12 * season + 4 * weekday + 3 * math.sin(n * 0.7), 2)
        if n % 29 == 0:
            value = 0.0
        rows.append((f"m{len(rows) + 1}", day.isoformat(), value))
        if n % 13 == 0:  # a second reading on the same day
            rows.append((f"m{len(rows) + 1}", day.isoformat(), round(value / 2, 2)))
        day += dt.timedelta(days=1)
    return pd.DataFrame(rows, columns=["Misura", "Giorno", "Saldo kWh"])


def _wait(app: QApplication, window: MainWindow, timeout: float = 60.0) -> None:
    end = time.monotonic() + timeout
    while window.job is not None and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.02)
    app.processEvents()
    assert window.job is None, "background analysis job timed out"


def _shot(widget, path: Path, app: QApplication, report: dict) -> None:
    app.processEvents()
    widget.grab().save(str(path))
    report["screenshots"].append(path.name)


def _days(window: MainWindow, index: int = 0) -> pd.DataFrame:
    return window.project.runs[index].result.tables[engine.DAYS_SHEET].set_index("Date")


def _selected_rows(window: MainWindow) -> list[int]:
    return sorted({i.row() for i in window.sheet.selectionModel().selectedRows()})


def run(folder, *, dark: bool = False) -> str:
    """Exercise the calendar heat map end to end and save screenshots and smoke_report.json in folder."""
    out = Path(folder)
    out.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance()
    assert app is not None
    csv = out / "giorni.csv"
    csv.write_text(GIORNI, encoding="utf-8")
    report: dict = {"screenshots": [], "checks": {}, "timings_s": {}}
    tag = "dark" if dark else "light"

    def accept(summary=None, values=None, dates=None, shot=None):
        def inner(dlg: AnalysisDialog):
            if dlg.method != engine.METHOD:
                dlg.method = engine.METHOD
                dlg.configure_fields()
            for field, column in ((engine.DATES, dates), (engine.VALUES, values)):
                if column is not None:
                    box = dlg.controls[field][1]
                    box.setCurrentIndex(box.findData(column))
            if summary is not None:
                box = dlg.controls[engine.SUMMARY][1]
                box.setCurrentIndex(box.findData(summary))
            if shot is not None:
                _shot(dlg, out / shot, app, report)
            dlg.accept()
            return QDialog.DialogCode.Accepted if dlg.result else QDialog.DialogCode.Rejected
        return inner

    def close(win: MainWindow) -> None:
        win.project.dirty = False
        win.close()
        app.processEvents()

    try:
        # 1. Italian, 1024x768: package data, dialog, day reading, rows, exclusion and undo.
        set_language("it")
        theme.apply(app, dark=dark)
        win = MainWindow()
        win.resize(1024, 768)
        win.show()
        win.open_path(csv)
        _wait(app, win)
        title = win.selected[1]
        start = time.perf_counter()
        with mock.patch.object(AnalysisDialog, "exec", accept(shot=f"calendario_dialogo_it_{tag}_1024x768.png")):
            win.analyze(engine.METHOD)
        _wait(app, win)
        report["timings_s"]["first_analysis"] = round(time.perf_counter() - start, 3)
        run_obj = win.project.runs[0]
        assert run_obj.calculation_error is None, run_obj.calculation_error
        days = _days(win)
        assert (days.loc["2024-02-29", "Sum"], days.loc["2024-02-29", "N"]) == (3, 2)
        assert days.loc["2024-03-01", "Value"] == 0 and days.loc["2024-03-02", "N"] == 0
        skipped = run_obj.result.tables[engine.SKIPPED_SHEET]
        assert dict(zip(skipped["Row label"], skipped["Reason"])) == {
            "r5": engine.MISSING_VALUE, "r8": engine.INVALID_DATE, "r9": engine.NON_FINITE}
        report["checks"]["package_days_and_skipped_rows"] = True

        win.open_sheet(("graph", 0))
        app.processEvents()
        win.page.calendar_select(LEAP)
        app.processEvents()
        banner = win.page.calendar_banner.text()
        assert "2024-02-29" in banner and "N = 2" in banner, banner
        report["checks"]["banner_it"] = banner
        _shot(win, out / f"calendario_grafico_it_{tag}_1024x768.png", app, report)

        win.page.calendar_show_rows_btn.click()
        app.processEvents()
        assert _selected_rows(win) == [0, 1], _selected_rows(win)
        report["checks"]["show_rows_29_feb"] = [0, 1]
        _shot(win, out / f"calendario_righe_it_{tag}_1024x768.png", app, report)

        win.show_sheet("data", title)
        cols = [str(c) for c in win.sheet.model().frame.columns]
        win.sheet.select_block(1, cols.index("Valore"), 1, cols.index("Valore"))
        start = time.perf_counter()
        win.toggle_exclusion()
        _wait(app, win)
        report["timings_s"]["exclude_and_recalculate"] = round(time.perf_counter() - start, 3)
        days = _days(win)
        assert (days.loc["2024-02-29", "Sum"], days.loc["2024-02-29", "N"]) == (4, 1)
        start = time.perf_counter()
        win.undo()
        _wait(app, win)
        report["timings_s"]["undo"] = round(time.perf_counter() - start, 3)
        days = _days(win)
        assert (days.loc["2024-02-29", "Sum"], days.loc["2024-02-29", "N"]) == (3, 2)
        win.undo(redo=True)
        _wait(app, win)
        assert _days(win).loc["2024-02-29", "N"] == 1
        win.undo()
        _wait(app, win)
        report["checks"]["exclusion_undo_redo"] = "4/N1 -> 3/N2 -> 4/N1 -> 3/N2"

        win.open_sheet(("result", 0))
        app.processEvents()
        _shot(win, out / f"calendario_risultati_it_{tag}_1024x768.png", app, report)

        # 2. Two years of signed data at 1600x1000: diverging scale, Mean, recalculation keeps the day.
        win.resize(1600, 1000)
        win.project.add_tables({"Saldo": two_years()})
        win.show_sheet("data", "Saldo")
        with mock.patch.object(AnalysisDialog, "exec", accept(dates="Giorno", values="Saldo kWh")):
            win.analyze(engine.METHOD)
        _wait(app, win)
        second = len(win.project.runs) - 1
        assert win.project.runs[second].calculation_error is None
        win.open_sheet(("graph", second))
        app.processEvents()
        meta = getattr(win.page.canvases[0].figure, engine.ATTR_DATA)
        assert meta["scale"] == "diverging", "mixed signs must use the diverging scale"
        chosen = dt.date(2024, 7, 16).toordinal()
        win.page.calendar_select(chosen)
        with mock.patch.object(AnalysisDialog, "exec", accept(summary="Mean")):
            win.change_parameters()
        _wait(app, win)
        win.open_sheet(("graph", second))
        app.processEvents()
        assert win.page.calendar_day == chosen
        report["checks"]["selection_kept_after_recalc"] = "2024-07-16"
        win.page.canvases[0].draw()
        _shot(win, out / f"calendario_due_anni_it_{tag}_1600x1000.png", app, report)

        figure = win.project.runs[second].result.figure
        for ext in ("png", "svg", "pdf"):
            path = out / f"calendario_due_anni.{ext}"
            export_graph(figure, path)
            assert path.stat().st_size > 1000, ext
        svg = ET.fromstring((out / "calendario_due_anni.svg").read_text(encoding="utf-8"))
        ns = "{http://www.w3.org/2000/svg}"
        assert not svg.findall(f".//{ns}image") and svg.findall(f".//{ns}text")
        report["checks"]["export_png_svg_pdf_vector"] = True

        key = win.project.put_layout(Layout(name="Calendario", columns=1,
                                            panels=[(win.project.runs[second].title, win.project.runs[second].slot)]))
        win.open_sheet(("layout", key))
        app.processEvents()
        _shot(win, out / f"calendario_layout_it_{tag}_1600x1000.png", app, report)

        alab = out / "calendario_smoke.alab"
        win.project.save(alab)
        close(win)

        # 3. English, the other theme: reopen the project and read a day.
        set_language("en")
        theme.apply(app, dark=not dark)
        other = "light" if dark else "dark"
        win2 = MainWindow()
        win2.resize(1024, 768)
        win2.show()
        win2.open_path(alab)
        app.processEvents()
        _wait(app, win2)
        win2.open_sheet(("graph", 0))
        app.processEvents()
        _wait(app, win2)
        assert win2.project.runs[0].calculation_error is None
        win2.page.calendar_select(LEAP)
        app.processEvents()
        text = win2.page.calendar_banner.text()
        assert "Sum = 3" in text and "Thursday" in text, text
        report["checks"]["banner_en"] = text
        _shot(win2, out / f"calendar_graph_en_{other}_1024x768.png", app, report)
        win2.resize(1600, 1000)
        win2.open_sheet(("graph", 1))
        app.processEvents()
        _wait(app, win2)
        win2.page.canvases[0].draw()
        _shot(win2, out / f"calendar_two_years_en_{other}_1600x1000.png", app, report)
        close(win2)

        (out / "smoke_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        return "PASS"
    finally:
        set_language("en")
        theme.apply(app, dark=False)
