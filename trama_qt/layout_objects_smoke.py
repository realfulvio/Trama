"""Exercise the layout object tree and its export order in the desktop window."""

from __future__ import annotations

import json
import runpy
from pathlib import Path
import time
import xml.etree.ElementTree as ET

PACK = Path(__file__).resolve().parent.parent / "tests" / "data" / "layout_objects"

from matplotlib.figure import Figure
from matplotlib.patches import Circle, Rectangle
import pandas as pd
from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog

from analisi.figure_export import MM
from analisi.i18n import set_language
from analisi.layout_arrangement import PanelArrangement, positioned
from analisi.layout_geometry import PAPER_SIZES
from analisi.layout_panels import panel_rectangle, plan_panels
from analisi.layout_picture import capture_picture, picture_figure
from analisi.presentation import Layout
from analisi.workbench import analyse
from analisi.xy_series import XY_METHOD
from . import theme
from .layout_transfer import make_graph_link
from .project import Project
from .shortcuts_dialog import ShortcutsDialog
from .window import MainWindow


def wait_win(app: QApplication, win: MainWindow) -> None:
    deadline = time.perf_counter() + 15.0
    for _ in range(3):
        win.live_layout.tick()
        app.processEvents()
        QTest.qWait(10)
    while time.perf_counter() < deadline:
        win.live_layout.tick()
        if not (win.busy() or win.live_layout.pending is not None or win.live_layout.paint is not None):
            break
        app.processEvents()
        QTest.qWait(10)
    app.processEvents()


def make_source_project(title: str, y_vals: list[float], color: str, path: Path) -> Project:
    project = Project()
    frame = pd.DataFrame({"Tempo (min)": [1.0, 2.0, 3.0, 4.0], title: y_vals})
    project.add_tables({title: frame})
    options = {"X": "Tempo (min)", "Y columns": [title], "Series style": {title: "Line and points"}}
    run = project.candidate(title, XY_METHOD, options)
    run.label = "Risposta"
    res = analyse(XY_METHOD, frame, options)
    for ax in res.figure.axes:
        for line in ax.lines:
            line.set_color(color)
        ax.set_title(f"Risposta · {title}", fontsize=10, color=color, fontweight="bold")
    project.add_result(run, res)
    project.save(path)
    return project


def make_opaque_box_picture(width_mm: float, height_mm: float, *, bg: str, border: str, text: str, circle: bool):
    fig = Figure(figsize=(width_mm / MM, height_mm / MM), dpi=120, facecolor=bg)
    ax = fig.add_axes((0.02, 0.02, 0.96, 0.96), facecolor=bg)
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10)
    ax.axis("off")
    ax.add_patch(Rectangle((0.2, 0.2), 9.6, 9.6, facecolor=bg, edgecolor=border, linewidth=2.5))
    if circle:
        ax.add_patch(Circle((5, 5), 3.1, facecolor="#fb923c", edgecolor="#7c2d12", linewidth=2))
    ax.text(5, 5, text, ha="center", va="center", fontsize=11, fontweight="bold", color="#0f172a")
    return capture_picture(fig, clear_background=False)


def run(folder, *, dark=False, size=None) -> str:
    out = Path(folder)
    out.mkdir(parents=True, exist_ok=True)
    spec = json.loads((PACK / "dati" / "layout.json").read_text(encoding="utf-8"))
    app = QApplication.instance()
    assert app is not None
    width, height = (map(int, size.lower().split("x")) if size else (1024, 768))
    set_language("it")
    theme.set_mode("dark" if dark else "light", app, remember=False)
    theme.install_qt_translations(app, "it")

    def fit_window(window):
        area = app.primaryScreen().availableGeometry()
        window.resize(min(width, area.width() - 24), min(height, area.height() - 48))

    def capture(window, name):
        app.processEvents()
        candidate = window.frameGeometry()
        available = window.screen().availableGeometry()
        assert candidate.width() <= available.width() and candidate.height() <= available.height()
        assert window.grab().save(str(out / name)), name

    def select(dock, slot):
        item = dock.row_for_slot(slot)
        dock.tree.scrollToItem(item)
        app.processEvents()
        cell = dock.tree.visualItemRect(item)
        assert dock.tree.viewport().rect().contains(cell.center()), slot
        QTest.mouseClick(dock.tree.viewport(), Qt.MouseButton.LeftButton, pos=cell.center())
        app.processEvents()

    work = out / "controllo_work"
    work.mkdir(parents=True, exist_ok=True)

    src_a_path = work / "studio_a.alab"
    src_b_path = work / "studio_b.alab"
    src_missing_path = work / "studio_mancante.alab"

    proj_a = make_source_project("Studio A", [1.2, 2.8, 2.1, 3.6], "#1d4ed8", src_a_path)
    proj_b = make_source_project("Studio B", [3.4, 1.8, 4.1, 2.5], "#047857", src_b_path)
    proj_missing = make_source_project("Studio Perso", [1.0, 2.0, 3.0, 4.0], "#dc2626", src_missing_path)

    pic_a = capture_picture(proj_a.runs[0].result.figure)
    pic_b = capture_picture(proj_b.runs[0].result.figure)
    pic_missing = capture_picture(proj_missing.runs[0].result.figure)

    # Dimensions in mm matching dati/layout.json:
    # slot 0 [10, 10, 90, 85] -> 80x75 mm
    # slot 1 [15, 15, 85, 30] -> 70x15 mm ("Nota")
    # slot 2 [10, 10, 90, 85] -> 80x75 mm ("Riferimento", locked)
    # slot 3 [105, 10, 185, 85] -> 80x75 mm
    nota_pic = make_opaque_box_picture(70.0, 15.0, bg="#fef08a", border="#a16207", text="NOTA (slot 1)", circle=False)
    rif_pic = make_opaque_box_picture(80.0, 75.0, bg="#fed7aa", border="#9a3412", text="RIFERIMENTO (slot 2)", circle=True)

    link_a = make_graph_link(proj_a, src_a_path, proj_a.runs[0].reference)
    link_b = make_graph_link(proj_b, src_b_path, proj_b.runs[0].reference)
    link_broken = make_graph_link(proj_missing, src_missing_path, proj_missing.runs[0].reference)
    src_missing_path.unlink()

    base_arr = PanelArrangement(
        groups=tuple(tuple(g) for g in spec["groups"]),
        locked=spec["locked"],
        layers=() if tuple(spec["paint_order"]) == (0, 1, 2, 3) else tuple(spec["paint_order"]),
        pictures=((0, *pic_a), (1, *nota_pic), (2, *rif_pic), (3, *pic_b)),
    )
    planned = plan_panels(
        2,
        [proj_a.runs[0].result.figure, picture_figure(nota_pic), picture_figure(rif_pic), proj_b.runs[0].result.figure],
        paper="A4 landscape",
        panel_size="original",
        arrangement=base_arr,
    )
    rects_mm = {p["slot"]: p["rect"] for p in spec["panels"]}
    targets = {}
    for slot, rect in rects_mm.items():
        ow, oh = planned[slot].oriented_size
        tw, th = (rect[2] - rect[0]) / MM, (rect[3] - rect[1]) / MM
        scale = min(tw / ow, th / oh)
        targets[slot] = (rect[0] / MM, rect[1] / MM, scale)
    arrangement = positioned(base_arr, planned, targets, PAPER_SIZES["A4 landscape"])

    layout_1 = Layout(
        name="Controllo 1",
        columns=2,
        panels=(None, None, None, None),
        arrangement=arrangement,
        graph_links=((0, link_a), (3, link_b)),
        paper="A4 landscape",
        panel_size="original",
    )
    layout_2 = Layout(
        name="Controllo 2 (vuoto e rotto)",
        columns=2,
        panels=(None, None, None),
        arrangement=PanelArrangement(pictures=((1, *pic_missing), (2, *pic_a))),
        graph_links=((1, link_broken), (2, link_a)),
        paper="A4 landscape",
    )

    project = Project()
    project.put_layout(layout_1)
    project.put_layout(layout_2)
    main_path = work / "controllo.alab"
    project.save(main_path)

    def snapshot_state(win: MainWindow) -> dict:
        dock = win.page.layout_objects_dock
        sel = sorted(win.page.layout_selection.selected)
        layout = win.project.layouts[0]
        return {
            "list": dock.visible_panel_slots(),
            "locked": sorted(layout.arrangement.locked),
            "selected": sel,
        }

    # --- 1. GUI Session for CONTROLLO.md ---
    win = MainWindow()
    fit_window(win)
    win.show()
    win.activateWindow()
    app.processEvents()
    win.open_path(main_path)
    wait_win(app, win)
    win.show_sheet("layout", 0)
    wait_win(app, win)

    # Toggle without dirtying project
    win.project.dirty = False
    win.actions["layout_objects"].trigger()
    app.processEvents()
    assert not win.project.dirty, "Opening layout objects dirtied the project!"
    dock = win.page.layout_objects_dock
    dock.group_items()[0].setExpanded(True)
    app.processEvents()

    risultato = {}
    risultato["initial"] = snapshot_state(win)

    # Verify duplicate title distinction & 1024x768 screenshot
    row0 = dock.row_for_slot(0)
    row3 = dock.row_for_slot(3)
    assert "Risposta" in row0.text(0) and "Studio A" in row0.text(0), row0.text(0)
    assert "Risposta" in row3.text(0) and "Studio B" in row3.text(0), row3.text(0)

    # Click member 1 via viewport QTest click
    select(dock, 1)
    risultato["click_group_member"] = snapshot_state(win)

    # Bring group to front via pane button
    dock.pane.buttons["front"].click()
    app.processEvents()
    dock = win.page.layout_objects_dock
    risultato["front"] = snapshot_state(win)

    capture(win, "objects-it.png")

    # Export front SVG & PDF
    front_svg = work / "front.svg"
    front_pdf = work / "front.pdf"
    win.project.export_layout(win.project.layouts[0], front_svg)
    win.project.export_layout(win.project.layouts[0], front_pdf)

    # Undo
    win.actions["undo"].trigger()
    app.processEvents()
    dock = win.page.layout_objects_dock
    undo_state = snapshot_state(win)
    risultato["undo"] = {"list": undo_state["list"], "locked": undo_state["locked"]}

    # Export undo SVG & PDF
    undo_svg = work / "undo.svg"
    undo_pdf = work / "undo.pdf"
    win.project.export_layout(win.project.layouts[0], undo_svg)
    win.project.export_layout(win.project.layouts[0], undo_pdf)

    # Redo
    win.actions["redo"].trigger()
    app.processEvents()
    dock = win.page.layout_objects_dock
    redo_state = snapshot_state(win)
    risultato["redo"] = {"list": redo_state["list"], "locked": redo_state["locked"]}

    # Save .alab and reopen in fresh MainWindow
    win.project.save(main_path)
    for s in win.sessions:
        s.project.dirty = False
    win.close()
    win.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()

    win2 = MainWindow()
    fit_window(win2)
    win2.show()
    win2.activateWindow()
    app.processEvents()
    win2.open_path(main_path)
    wait_win(app, win2)
    win2.show_sheet("layout", 0)
    wait_win(app, win2)
    win2.actions["layout_objects"].trigger()
    app.processEvents()
    dock2 = win2.page.layout_objects_dock
    dock2.group_items()[0].setExpanded(True)
    app.processEvents()
    risultato["reopen"] = snapshot_state(win2)

    # Dark EN screenshot 1024x768 + checks on second layout, F1, F6, step, lock/unlock, origin, 2nd tab
    set_language("en")
    theme.set_mode("light" if dark else "dark", app, remember=False)
    theme.install_qt_translations(app, "en")
    win_dark = MainWindow()
    fit_window(win_dark)
    win_dark.show()
    win_dark.open_path(main_path)
    wait_win(app, win_dark)
    win_dark.show_sheet("layout", 0)
    wait_win(app, win_dark)
    win_dark.actions["layout_objects"].trigger()
    app.processEvents()
    win_dark.page.layout_objects_dock.group_items()[0].setExpanded(True)
    capture(win_dark, "objects-en.png")
    win_dark.show_sheet("layout", 1)
    wait_win(app, win_dark)
    dock_l2 = win_dark.page.layout_objects_dock
    # Select broken link slot 1 -> banner visible & origin disabled
    select(dock_l2, 1)
    assert dock_l2.pane.info_banner.isVisible(), "Broken link banner not shown!"
    assert not dock_l2.pane.buttons["origin"].isEnabled()
    capture(win_dark, "objects-broken-link-en.png")

    # Select empty panel slot 0 & lock/unlock & step move
    select(dock_l2, 0)
    assert win_dark.page.layout_selection.selected == {0}, win_dark.page.layout_selection.selected
    assert dock_l2.pane.buttons["lock"].isEnabled()
    dock_l2.pane.buttons["lock"].click()
    app.processEvents()
    dock_l2 = win_dark.page.layout_objects_dock
    assert 0 in win_dark.project.layouts[1].arrangement.locked
    assert dock_l2.pane.buttons["forward"].isEnabled()
    dock_l2.pane.buttons["forward"].click()
    app.processEvents()
    dock_l2 = win_dark.page.layout_objects_dock
    assert dock_l2.visible_panel_slots()[1] == 0

    win_dark.activateWindow()
    assert QTest.qWaitForWindowActive(win_dark, 3000)
    dock_l2.tree.setFocus()
    seen = []

    def dismiss_shortcuts():
        current = app.activeModalWidget()
        seen.append(isinstance(current, ShortcutsDialog))
        if isinstance(current, QDialog):
            current.reject()

    QTimer.singleShot(150, dismiss_shortcuts)
    QTest.keyClick(dock_l2.tree, Qt.Key.Key_F1)
    QTest.qWait(250)
    assert seen == [True], "F1 did not open the shortcuts"

    # Go to origin on valid linked slot 2 in layout 1 -> opens second project tab
    select(dock_l2, 2)
    assert dock_l2.pane.buttons["origin"].isEnabled()
    dock_l2.pane.buttons["origin"].click()
    wait_win(app, win_dark)
    assert len(win_dark.sessions) == 2

    for w in (win2, win_dark):
        for s in w.sessions:
            s.project.dirty = False
        w.close()
        w.deleteLater()
    set_language("it")
    theme.set_mode("light", app, remember=False)
    app.processEvents()

    # Write risultato.json and verify with verifica.py
    ris_path = out / "risultato.json"
    ris_path.write_text(json.dumps(risultato, indent=2), encoding="utf-8")
    verify = runpy.run_path(str(PACK / "verifica.py"))["verify_file"]
    assert verify(ris_path).startswith("PASS")

    # Check SVG group DOM order: in SVG back-to-front order, later element draws on top
    svg_ns = "{http://www.w3.org/2000/svg}"
    def svg_panel_order(svg_file: Path) -> list[str]:
        root = ET.parse(svg_file).getroot()
        return [
            el.get("id")
            for el in root.iter(f"{svg_ns}g")
            if (el.get("id") or "").startswith("panel") and "-" not in (el.get("id") or "")
        ]

    front_svg_order = svg_panel_order(front_svg)
    undo_svg_order = svg_panel_order(undo_svg)

    assert front_svg_order == ["panel3", "panel4", "panel1", "panel2"], front_svg_order
    assert undo_svg_order == ["panel1", "panel2", "panel3", "panel4"], undo_svg_order

    import pypdfium2 as pdfium

    for source in (front_pdf, undo_pdf):
        with pdfium.PdfDocument(source) as document:
            assert len(document) == 1
            document[0].render(scale=1.5).to_pil().save(out / (source.stem + "-pdf.png"))

    (out / "smoke_report.json").write_text(json.dumps({
        "verifier": "PASS",
        "front_svg_panel_dom_order": front_svg_order,
        "undo_svg_panel_dom_order": undo_svg_order,
        "keyboard_shortcuts": True,
    }, indent=2), encoding="utf-8")
    (out / "status.txt").write_text("PASS\n", encoding="utf-8")
    return "PASS"
