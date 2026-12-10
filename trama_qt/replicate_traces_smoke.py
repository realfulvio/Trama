"""Desktop Qt smoke suite for XY traces per replicate: the package control case, edits, exports and screenshots.

It builds the control worksheet (two data sets × two replicates, R3 of Trattamento 2 excluded), creates the graph
from New graph…, reads the lines really drawn (the vertices of every trace artist, split where the line breaks),
writes them as ``trajectories`` JSON and runs the package verifier on it. The same check is repeated after row moves,
reversal, Undo/Redo, save and reopen; SVG and PDF are read back to count the drawn line pieces. Screenshots cover
IT/EN, light/dark, 1024×768 and 1600×1000.
"""
from __future__ import annotations

import csv
from dataclasses import replace
import json
import math
from pathlib import Path
import re
import runpy
import time
from unittest import mock
import xml.etree.ElementTree as ET

import numpy as np
from matplotlib.backend_bases import MouseEvent
from matplotlib.colors import to_rgb
from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog

from analisi import replicate_traces as engine
from analisi.i18n import set_language
from analisi.presentation import Layout
from analisi.table_templates import XY_FORMATS, _blank_xy, table_frame
from analisi.worksheet_column_identity import current_ids

from . import theme
from .analysis_dialog import AnalysisDialog
from .shortcuts_dialog import ShortcutsDialog
from .window import MainWindow, export_graph

DATA = Path(__file__).resolve().parent.parent / "tests" / "data" / "replicate_traces"
BLOCKS = ("Controllo", "Trattamento")


def _wait(app, window, timeout=60.0):
    end = time.monotonic() + timeout
    while window.job is not None and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.02)
    app.processEvents()
    assert window.job is None, "background job timed out"


def control_rows():
    with open(DATA / "serie.csv", encoding="utf-8") as handle:
        return list(csv.reader(handle))[1:]


def build_sheet(window, app, name="Serie"):
    """The control worksheet: row titles, X, Controllo [1..2], Trattamento [1..2], block captions written."""
    template = _blank_xy(XY_FORMATS["Replicates in side-by-side subcolumns"], 2, 2, True)
    title, = window.project.add_tables({name: table_frame(template, False)})
    window.project.paste(title, 0, 0, control_rows())
    dataset = window.project.tables[title]
    ids = current_ids(dataset.raw)
    y_columns = [str(column) for column in dataset.raw.columns if "[" in str(column)]
    captions = {ids[column]: BLOCKS[index // 2] for index, column in enumerate(y_columns)}
    window.project.set_worksheet_titles(title, replace(dataset.worksheet_titles, columns=captions))
    window.show_sheet("data", title)
    app.processEvents()
    exclusions = json.loads((DATA / "esclusioni.json").read_text(encoding="utf-8"))
    columns = [str(column) for column in dataset.raw.columns]
    titles = [str(value) for value in dataset.raw.iloc[:, 0]]
    for row_title, targets in exclusions.items():
        for target in targets:
            block, replicate = target.rsplit(" ", 1)
            column = columns.index(y_columns[BLOCKS.index(block) * 2 + int(replicate) - 1])
            row = titles.index(row_title)
            window.sheet.select_block(row, column, row, column)
            window.toggle_exclusion()
            _wait(app, window)
    return title


def _number(value):
    value = float(value)
    return int(value) if value.is_integer() else value


def drawn_trajectories(figure, dataset):
    """``trajectories`` read from the trace artists: vertices where the line has finite x and y, in runs."""
    row_titles = [str(value) for value in dataset.raw.iloc[:, 0]]
    out = []
    for artist in engine.trace_artists(figure):
        item = artist._tramastat_replicate
        xy = np.asarray(artist.get_xydata(), dtype=float)
        finite = np.isfinite(xy).all(axis=1)
        runs, current = [], []
        for row, ok in enumerate(finite):
            if ok:
                current.append([row_titles[row], _number(xy[row, 0]), _number(xy[row, 1])])
            elif current:
                runs.append(current)
                current = []
        if current:
            runs.append(current)
        out.append({"series": item.series, "replicate": item.position, "runs": runs})
    return {"trajectories": out}


def sheet_trajectories(table):
    """``trajectories`` read from the Replicate values sheet (the grid the user can export)."""
    out, order = [], []
    for record in table.to_dict("records"):
        key = (record[engine.SERIES], int(record[engine.REPLICATE]))
        if key not in order:
            order.append(key)
            out.append({"series": key[0], "replicate": key[1], "runs": []})
        runs = out[order.index(key)]["runs"]
        while len(runs) < int(record[engine.SEGMENT]):
            runs.append([])
        runs[int(record[engine.SEGMENT]) - 1].append(
            [str(record[engine.ROW_TITLE]), _number(record[engine.X]), _number(record["Y"])])
    return {"trajectories": out}


def expected_trajectories(dataset):
    """Independent reading of the worksheet: rows in sheet order, a missing or excluded cell breaks the line."""
    raw = dataset.raw
    columns = [str(column) for column in raw.columns]
    x_col = columns.index("X")
    y_columns = [index for index, column in enumerate(columns) if "[" in column]
    excluded = {(int(row), int(col)) for row, col in dataset.excluded}

    def value(row, col):
        text = raw.iat[row, col]
        try:
            number = float(text)
        except (TypeError, ValueError):
            return None
        return None if not math.isfinite(number) or (row, col) in excluded else number

    out = []
    for order, col in enumerate(y_columns):
        runs, current = [], []
        for row in range(len(raw)):
            x, y = value(row, x_col), value(row, col)
            if x is not None and y is not None:
                current.append([str(raw.iat[row, 0]), _number(x), _number(y)])
            elif current:
                runs.append(current)
                current = []
        if current:
            runs.append(current)
        out.append({"series": BLOCKS[order // 2], "replicate": order % 2 + 1, "runs": runs})
    return {"trajectories": out}


def verify(result, folder, name):
    """Write the window result and check it with the bundled verifier."""
    path = Path(folder) / name
    path.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    verify_file = runpy.run_path(str(DATA / "verifica.py"))["verify_file"]
    try:
        return verify_file(path)
    except (AssertionError, OSError, ValueError) as error:
        raise AssertionError(f"{name}: {error}") from error


def svg_pieces(path):
    """Per trace gid: (line pieces with at least two vertices, markers drawn)."""
    root = ET.fromstring(Path(path).read_text(encoding="utf-8"))
    ns = "{http://www.w3.org/2000/svg}"
    out = {}
    for group in root.iter(f"{ns}g"):
        gid = group.get("id") or ""
        if not gid.startswith(engine.GID):
            continue
        pieces = 0
        marker_shapes = {id(path) for defs in group.iter(f"{ns}defs") for path in defs.iter(f"{ns}path")}
        for item in (path for path in group.iter(f"{ns}path") if id(path) not in marker_shapes):
            commands = re.findall(r"[ML]", item.get("d") or "")
            pieces += sum(1 for index, command in enumerate(commands)
                          if command == "M" and index + 1 < len(commands) and commands[index + 1] == "L")
        out[gid] = (pieces, len(list(group.iter(f"{ns}use"))))
    return out


def pdf_pieces(path):
    """(stroke colour, line pieces) of the coloured path objects drawn on the PDF page before the legend frame.

    A line piece is a moveto followed by a lineto; the trace lines come first, in drawing order, then the legend."""
    import ctypes

    import pypdfium2 as pdfium
    from pypdfium2 import raw

    document = pdfium.PdfDocument(str(path))
    found = []
    try:
        page = document[0]
        for obj in page.get_objects(max_depth=0):
            if obj.type != raw.FPDF_PAGEOBJ_PATH:
                continue
            red, green, blue, alpha = (ctypes.c_uint() for _ in range(4))
            raw.FPDFPageObj_GetStrokeColor(obj.raw, red, green, blue, alpha)
            color = (red.value, green.value, blue.value)
            if len(set(color)) == 1:  # white background, grey legend frame, black axes
                if found and color != (0, 0, 0):
                    break
                continue
            count = raw.FPDFPath_CountSegments(obj.raw)
            kinds = [raw.FPDFPathSegment_GetType(raw.FPDFPath_GetPathSegment(obj.raw, index)) for index in range(count)]
            found.append((color, sum(1 for index, kind in enumerate(kinds[:-1])
                                     if kind == raw.FPDF_SEGMENT_MOVETO and kinds[index + 1] == raw.FPDF_SEGMENT_LINETO)))
        page.close()
    finally:
        document.close()
    return found


def expected_pieces(trajectories):
    return [sum(1 for run in item["runs"] if len(run) > 1) for item in trajectories["trajectories"]]


def run(folder, *, dark: bool = False, size: str | None = None) -> str:
    from .worksheet_titles import TableFormatDialog

    out = Path(folder)
    out.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance()
    assert app is not None
    requested = tuple(map(int, size.lower().split("x"))) if size else None
    small = requested or (1024, 768)
    large = requested or (1600, 1000)
    report: dict = {"checks": {}, "timings_s": {}, "screenshots": [], "verifier": {},
                    "requested_window_size": requested, "window_sizes": {}}
    tag = "dark" if dark else "light"
    expected = json.loads((DATA / "atteso.json").read_text(encoding="utf-8"))

    def shot(widget, name):
        app.processEvents()
        if isinstance(widget, MainWindow):
            dimensions = widget.width(), widget.height()
            assert requested is None or dimensions == requested, (name, dimensions, requested)
            name = f"{name}_{dimensions[0]}x{dimensions[1]}.png"
            report["window_sizes"][name] = dimensions
        widget.grab().save(str(out / name))
        report["screenshots"].append(name)

    def accept_with_keys(dialog, editor):
        errors = []

        def exercise_keys():
            try:
                dialog.activateWindow()
                assert QTest.qWaitForWindowActive(dialog, 3000), "The keyboard dialog did not activate"
                editor.x.setFocus()
                assert dialog.focusWidget() is editor.x, "X lost focus"
                QTest.keyClick(editor.x, Qt.Key.Key_Tab)
                focus = dialog.focusWidget()
                assert focus is editor.replicates, "Tab did not reach the subcolumn list"
                opened = []

                def inspect_shortcuts():
                    active = QApplication.activeModalWidget()
                    opened.append(isinstance(active, ShortcutsDialog))
                    if isinstance(active, QDialog) and active is not dialog:
                        active.reject()

                QTimer.singleShot(150, inspect_shortcuts)
                QTest.keyClick(focus, Qt.Key.Key_F1)
                QTest.qWait(250)
                assert opened == [True] and dialog.isVisible(), "F1 did not open the shortcuts dialog"
                assert dialog.run_button.isDefault(), "Run is not the default button"
                QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_Return)
                assert dialog.result is not None, f"Enter did not run the analysis: {dialog.banner.text()!r}"
                report["checks"]["dialog_keyboard"] = {"tab": True, "f1": True, "enter": True}
            except Exception as error:
                errors.append(error)
                dialog.reject()

        QTimer.singleShot(0, exercise_keys)
        outcome = QDialog.exec(dialog)
        if errors:
            raise errors[0]
        return outcome

    def accept(*, hidden=None, draw=None, shots=None, keyboard=False):
        def inner(dlg):
            if dlg.method != engine.METHOD:
                dlg.method = engine.METHOD
                dlg.configure_fields()
            editor = dlg.replicate_traces
            assert editor is not None, "dedicated editor missing"
            if draw is not None:
                editor.draw.setCurrentIndex(editor.draw.findData(draw))
            if hidden is not None:
                for index in range(editor.legend.count()):
                    item = editor.legend.item(index)
                    item.setCheckState(Qt.CheckState.Unchecked if item.text() in hidden else Qt.CheckState.Checked)
            if shots:
                dlg.show()
                app.processEvents()
                shot(dlg, shots[0])
                dlg.tabs.setCurrentIndex(1)
                app.processEvents()
                shot(dlg, shots[1])
                dlg.tabs.setCurrentIndex(0)
            if keyboard:
                return accept_with_keys(dlg, editor)
            dlg.accept()
            return QDialog.DialogCode.Accepted if dlg.result else QDialog.DialogCode.Rejected
        return inner

    def check(window, index, title, name):
        run_obj = window.project.runs[index]
        assert run_obj.calculation_error is None, run_obj.calculation_error
        dataset = window.project.tables[title]
        drawn = drawn_trajectories(run_obj.result.figure, dataset)
        grid = sheet_trajectories(run_obj.result.tables[engine.SHEET])
        independent = expected_trajectories(dataset)
        assert drawn == grid == independent, f"{name}: drawn, sheet and worksheet disagree"
        return drawn

    try:
        # 1. Italian: the package case from New graph…
        set_language("it")
        theme.apply(app, dark=dark)
        win = MainWindow()
        win.resize(*small)
        win.show()
        app.processEvents()
        title = build_sheet(win, app)
        shot(win, f"tracciati_foglio_it_{tag}")
        start = time.perf_counter()
        dialog_shots = (f"tracciati_dialogo_it_{tag}.png", f"tracciati_opzioni_it_{tag}.png")
        with mock.patch.object(AnalysisDialog, "exec", accept(shots=dialog_shots, keyboard=True)):
            win.new_graph()
        _wait(app, win)
        report["timings_s"]["first_graph"] = round(time.perf_counter() - start, 3)
        index = len(win.project.runs) - 1
        drawn = check(win, index, title, "package")
        report["verifier"]["window"] = verify(drawn, out, "risultato.json")
        assert drawn == expected
        figure = win.project.runs[index].result.figure
        assert figure.axes[0].get_title() == "Tracciati XY per replica", figure.axes[0].get_title()
        win.open_sheet(("graph", index))
        app.processEvents()
        shot(win, f"tracciati_grafico_it_{tag}")

        # Point ↔ row through the docked source sheet: R1 lights four points, a click on (2, 12) finds R4.
        win.actions["xy_source_sheet"].trigger()
        app.processEvents()
        dock = win.page.xy_source_dock
        assert dock.is_open
        dock.table.selectRow(0)
        app.processEvents()
        points = dock.highlighted_points()
        assert dock.selected_row_id() == "R1" and len(points) == 4, points
        canvas = dock.canvas
        px, py = canvas.figure.axes[0].transData.transform((2, 12))
        canvas.callbacks.process("button_press_event", MouseEvent("button_press_event", canvas, px, py, button=1))
        app.processEvents()
        assert dock.selected_row_id() == "R4", dock.selected_row_id()
        report["checks"]["point_row_navigation"] = "R1 → 4 points; click (2, 12) → R4"
        shot(win, f"tracciati_dock_it_{tag}")
        win.actions["xy_source_sheet"].trigger()
        app.processEvents()

        # Values sheet: Italian headers, Yes/No, all digits.
        win.open_sheet(("result", index))
        app.processEvents()
        shot(win, f"tracciati_valori_it_{tag}")

        # 2. Edits on the worksheet: move a row, reverse, edit a cell; Undo/Redo back to the package case.
        win.show_sheet("data", title)
        app.processEvents()
        win.sheet.select_block(5, 0, 5, 0)
        start = time.perf_counter()
        win.move_rows(5, 6, 0)  # R6 to the top
        _wait(app, win)
        report["timings_s"]["move_and_recalculate"] = round(time.perf_counter() - start, 3)
        moved = check(win, index, title, "move")
        assert moved != expected and moved["trajectories"][0]["runs"][0][0][0] == "R6"
        win.undo()
        _wait(app, win)
        report["verifier"]["after_move_undo"] = verify(check(win, index, title, "move undo"), out,
                                                       "risultato_dopo_annulla.json")
        win.undo(redo=True)
        _wait(app, win)
        assert check(win, index, title, "move redo") == moved
        win.undo()
        _wait(app, win)
        win.show_sheet("data", title)
        app.processEvents()
        win.reverse_rows()
        _wait(app, win)
        reversed_case = check(win, index, title, "reverse")
        assert reversed_case["trajectories"][0]["runs"][0][0][0] == "R6"
        win.undo()
        _wait(app, win)
        win.show_sheet("data", title)
        win.edit_cell(title, 1, 2, "")  # R2 Controllo 1 empty: its line breaks after R1
        _wait(app, win)
        edited = check(win, index, title, "edit")
        assert [len(run) for run in edited["trajectories"][0]["runs"]] == [1, 1, 1], edited["trajectories"][0]
        win.undo()
        _wait(app, win)
        report["verifier"]["after_edits_undo"] = verify(check(win, index, title, "edits undo"), out,
                                                        "risultato_dopo_modifiche.json")
        report["checks"]["move_reverse_edit_undo_redo"] = True

        # 3. Options: lines with points only where isolated, one legend entry off.
        win.open_sheet(("graph", index))
        app.processEvents()
        with mock.patch.object(AnalysisDialog, "exec", accept(hidden={"Trattamento · Y2"}, draw=engine.LINES)):
            win.change_parameters()
        _wait(app, win)
        run_obj = win.project.runs[index]
        artists = engine.trace_artists(run_obj.result.figure)
        assert [artist.get_visible() for artist in artists] == [True, True, True, False]
        legend = run_obj.result.figure.axes[0].get_legend()
        assert [text.get_text() for text in legend.get_texts()] == ["Controllo · Y1", "Controllo · Y2",
                                                                    "Trattamento · Y1"]
        assert artists[0].get_markevery() == [3, 5], artists[0].get_markevery()
        shown = run_obj.result.tables[engine.SHEET][engine.SHOWN]
        assert int((~shown).sum()) == 4
        win.open_sheet(("graph", index))
        app.processEvents()
        shot(win, f"tracciati_linee_it_{tag}")
        with mock.patch.object(AnalysisDialog, "exec", accept(hidden=set(), draw=engine.POINTS_AND_LINES)):
            win.change_parameters()
        _wait(app, win)
        assert all(artist.get_visible() for artist in engine.trace_artists(win.project.runs[index].result.figure))
        report["checks"]["lines_mode_and_hidden_legend_entry"] = True

        # 4. Exports: the pieces of line drawn in SVG and PDF match the runs of two or more vertices.
        figure = win.project.runs[index].result.figure
        for ext in ("png", "svg", "pdf"):
            export_graph(figure, out / f"tracciati.{ext}")
            assert (out / f"tracciati.{ext}").stat().st_size > 1000, ext
        svg = svg_pieces(out / "tracciati.svg")
        artists = engine.trace_artists(figure)
        wanted = expected_pieces(expected)
        assert [svg[artist.get_gid()][0] for artist in artists] == wanted, svg
        assert [svg[artist.get_gid()][1] for artist in artists] == [
            sum(len(run) for run in item["runs"]) for item in expected["trajectories"]], svg
        pdf = pdf_pieces(out / "tracciati.pdf")
        drawn_lines = [(tuple(round(255 * value) for value in to_rgb(artist.get_color())), count)
                       for artist, count in zip(artists, wanted) if count]
        assert pdf == drawn_lines, (pdf, drawn_lines)
        report["checks"]["svg_pdf_geometry"] = {"svg_pieces": wanted, "pdf_pieces": [count for _, count in pdf]}

        # 5. Layout and save.
        key = win.project.put_layout(Layout(name="Tracciati", columns=1,
                                            panels=[(win.project.runs[index].title, win.project.runs[index].slot)]))
        win.resize(*large)
        win.open_sheet(("layout", key))
        app.processEvents()
        shot(win, f"tracciati_layout_it_{tag}")
        alab = out / "tracciati_smoke.alab"
        win.project.save(alab)
        win.project.dirty = False
        win.close()
        app.processEvents()

        # 6. English, the other theme: reopen and check again.
        set_language("en")
        other = "light" if dark else "dark"
        theme.apply(app, dark=not dark)
        win2 = MainWindow()
        win2.resize(*large)
        win2.show()
        win2.open_path(alab)
        _wait(app, win2)
        title2 = next(iter(win2.project.tables))
        index2 = next(i for i, item in enumerate(win2.project.runs) if item.method == engine.METHOD)
        win2.open_sheet(("graph", index2))
        app.processEvents()
        _wait(app, win2)
        reopened = check(win2, index2, title2, "reopen")
        report["verifier"]["after_reopen"] = verify(reopened, out, "risultato_riaperto.json")
        assert win2.project.runs[index2].result.figure.axes[0].get_title() == "XY traces per replicate"
        shot(win2, f"traces_graph_en_{other}")
        win2.open_sheet(("result", index2))
        app.processEvents()
        shot(win2, f"traces_values_en_{other}")

        # Two identical subcolumn titles: both stay, each with its position.
        def duplicate_titles(dialog):
            dialog.shared.setChecked(True)
            titles = dialog.subcolumns.model()
            for row in range(2):
                assert titles.setData(titles.index(row, 0), "Misura")
            return QDialog.DialogCode.Accepted

        win2.show_sheet("data", title2)
        with mock.patch.object(TableFormatDialog, "exec", duplicate_titles):
            win2.format_data_table(tab=2)
        _wait(app, win2)
        labels = [artist.get_label() for artist in engine.trace_artists(win2.project.runs[index2].result.figure)]
        assert labels == ["Controllo · Misura (Y1)", "Controllo · Misura (Y2)", "Trattamento · Misura (Y1)",
                          "Trattamento · Misura (Y2)"], labels
        report["verifier"]["duplicate_titles"] = verify(check(win2, index2, title2, "duplicate titles"), out,
                                                        "risultato_titoli_doppi.json")
        win2.open_sheet(("graph", index2))
        app.processEvents()
        shot(win2, f"traces_duplicate_titles_en_{other}")
        win2.project.dirty = False
        win2.close()
        app.processEvents()

        (out / "smoke_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        return "PASS"
    finally:
        set_language("en")
        theme.apply(app, dark=False)
