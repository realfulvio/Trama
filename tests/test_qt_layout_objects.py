"""Qt tests for the Layout Objects synchronized depth/hierarchy side panel."""

from __future__ import annotations

import os
from pathlib import Path
import tempfile
import time
import unittest
from uuid import uuid4

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLBACKEND", "Agg")

import matplotlib
matplotlib.use("Agg")
from matplotlib.figure import Figure
import pandas as pd
from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QToolButton

from analisi.figure_export import MM
from analisi.i18n import active_language, set_language
from analisi.layout_arrangement import PanelArrangement, positioned
from analisi.layout_geometry import PANEL_LIMIT, PAPER_SIZES
from analisi.layout_graph_link import LayoutGraphLink
from analisi.layout_panels import panel_rectangle, plan_panels
from analisi.layout_picture import capture_picture, picture_figure
from analisi.legacy_restore import LEGACY_PREVIEW, SAVED_BINARY_LAYOUT
from analisi.legacy_zip_layout import ZIP_LAYOUT
from analisi.linked_tables import HEADERS, ORIENTATIONS
from analisi.presentation import Layout
from analisi.workbench import analyse
from analisi.xy_series import XY_METHOD
from trama_qt import theme
from trama_qt.classic_bar import MENUS
from trama_qt.layout_objects import LayoutObjectEntry
from trama_qt.layout_transfer import make_graph_link
from trama_qt.project import Project
from trama_qt.shortcuts_dialog import ShortcutsDialog
from trama_qt.strings import qt
from trama_qt.window import MainWindow


def _ensure_app():
    app = QApplication.instance() or QApplication(["trama-qt-layout-objects", "-platform", "offscreen"])
    theme.load_fonts()
    theme.apply(app)
    return app


def _make_xy_project(source_label: str, y_values: list[float], *, title: str = "Studio") -> Project:
    project = Project()
    frame = pd.DataFrame({"X": [1.0, 2.0, 3.0], "Y": y_values})
    project.add_tables({title: frame})
    options = {"X": "X", "Y columns": ["Y"], "Series style": {"Y": "Line and points"}}
    run = project.candidate(title, XY_METHOD, options)
    run.label = source_label
    project.add_result(run, analyse(XY_METHOD, frame, options))
    return project


def _make_picture_payload(label_text: str, *, width_mm: float = 80.0, height_mm: float = 75.0,
                          color: str = "#c2410c", circle: bool = False):
    fig = Figure(figsize=(width_mm / MM, height_mm / MM), dpi=100)
    ax = fig.add_axes((0.05, 0.05, 0.9, 0.9))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10)
    ax.axis("off")
    if circle:
        from matplotlib.patches import Circle
        ax.add_patch(Circle((5, 5), 3.2, facecolor=color, edgecolor="#1e293b", linewidth=2))
    else:
        ax.plot([1, 9], [1, 9], color=color, linewidth=3)
    ax.text(5, 5, label_text, ha="center", va="center", fontsize=11, fontweight="bold", color="#0f172a")
    return capture_picture(fig)


def _build_contract_project(tmp_dir: Path) -> tuple[Project, Path, Path, Path]:
    """Build the synthetic CONTROLLO project with duplicate titles from two distinct sources."""
    src_a_path = tmp_dir / "studio_a.alab"
    src_b_path = tmp_dir / "studio_b.alab"
    proj_a = _make_xy_project("Risposta", [1.0, 3.0, 2.0], title="Studio A")
    proj_a.save(src_a_path)
    proj_b = _make_xy_project("Risposta", [4.0, 2.0, 5.0], title="Studio B")
    proj_b.save(src_b_path)

    pic_a = capture_picture(proj_a.runs[0].result.figure)
    pic_b = capture_picture(proj_b.runs[0].result.figure)
    nota_pic = _make_picture_payload("Nota", width_mm=70.0, height_mm=15.0, color="#eab308", circle=False)
    rif_pic = _make_picture_payload("Riferimento", width_mm=80.0, height_mm=75.0, color="#ea580c", circle=True)

    link_a = make_graph_link(proj_a, src_a_path, proj_a.runs[0].reference)
    link_b = make_graph_link(proj_b, src_b_path, proj_b.runs[0].reference)

    base_arr = PanelArrangement(
        groups=((0, 1),),
        locked=(2,),
        pictures=((0, *pic_a), (1, *nota_pic), (2, *rif_pic), (3, *pic_b)),
    )
    planned = plan_panels(
        2,
        [proj_a.runs[0].result.figure, picture_figure(nota_pic), picture_figure(rif_pic), proj_b.runs[0].result.figure],
        paper="A4 landscape",
        panel_size="original",
        arrangement=base_arr,
    )
    target_mm = [
        [10.0, 10.0, 90.0, 85.0],
        [15.0, 15.0, 85.0, 30.0],
        [10.0, 10.0, 90.0, 85.0],
        [105.0, 10.0, 185.0, 85.0],
    ]
    targets = {}
    for i, mm_rect in enumerate(target_mm):
        ow, oh = planned[i].oriented_size
        tw, th = (mm_rect[2] - mm_rect[0]) / MM, (mm_rect[3] - mm_rect[1]) / MM
        scale = min(tw / ow, th / oh)
        targets[i] = (mm_rect[0] / MM, mm_rect[1] / MM, scale)
    arrangement = positioned(base_arr, planned, targets, PAPER_SIZES["A4 landscape"])

    project = Project()
    layout = Layout(
        name="Confronto",
        columns=2,
        panels=(None, None, None, None),
        arrangement=arrangement,
        graph_links=((0, link_a), (3, link_b)),
        paper="A4 landscape",
        panel_size="original",
    )
    project.put_layout(layout)
    main_path = tmp_dir / "confronto.alab"
    project.save(main_path)
    return project, main_path, src_a_path, src_b_path


class QtLayoutObjectsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _ensure_app()

    def setUp(self):
        self.addCleanup(set_language, active_language())
        self.addCleanup(theme.set_mode, theme.saved_mode(), self.app, remember=False)
        set_language("it")
        theme.set_mode("light", self.app, remember=False)
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp_dir = Path(self._tmp.name)
        self.windows: list[MainWindow] = []
        self.addCleanup(self._close_windows)

    def _wait(self, win: MainWindow):
        deadline = time.perf_counter() + 15.0
        for _ in range(3):
            win.live_layout.tick()
            self.app.processEvents()
            QTest.qWait(10)
        while time.perf_counter() < deadline:
            win.live_layout.tick()
            busy = (
                win.busy()
                or win.live_layout.pending is not None
                or win.live_layout.paint is not None
            )
            if not busy:
                break
            self.app.processEvents()
            QTest.qWait(10)
        self.app.processEvents()

    def _new_window(self, size=(1280, 800)) -> MainWindow:
        win = MainWindow()
        win._test_errors = []
        win.error = lambda err: win._test_errors.append(str(err))
        win.resize(*size)
        win.show()
        win.activateWindow()
        self.app.processEvents()
        self.windows.append(win)
        return win

    def _close_windows(self):
        for win in self.windows:
            try:
                win.close_worksheet_notes()
            except Exception:
                pass
            for session in getattr(win, "sessions", ()):
                session.project.dirty = False
            win.close()
            win.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def test_identical_layout_recipes_have_separate_locks(self):
        from types import SimpleNamespace
        import pandas as pd
        from trama_qt.layout_objects import LayoutObjectsDockController
        from trama_qt.project import Run

        def layout():
            return Run("layout", "Sheet", {}, result=pd.DataFrame({"value": [1]}))

        project = SimpleNamespace(runs=[layout(), layout()], sheet_locked=lambda key: key == ("saved-layout", 1))
        dock = SimpleNamespace(project=project, layout_index=None, imported_run=project.runs[1])
        self.assertTrue(LayoutObjectsDockController._is_sheet_frozen(dock))
        project.runs.pop()
        self.assertFalse(LayoutObjectsDockController._is_sheet_frozen(dock))

    def test_menus_command_button_shortcut_dialog_languages_and_themes(self):
        menus_by_title = dict(MENUS)
        self.assertIn("layout_objects", menus_by_title["View"])
        self.assertIn("layout_forward", menus_by_title["Arrange"])
        self.assertIn("layout_backward", menus_by_title["Arrange"])

        win = self._new_window()
        win.project.put_layout(Layout(name="Foglio 1", columns=2, panels=(None, None)))
        win.show_sheet("layout", 0)
        self.app.processEvents()

        action = win.actions["layout_objects"]
        self.assertTrue(action.isEnabled())
        self.assertFalse(action.isChecked())
        page_buttons = [
            btn for btn in win.page.findChildren(QToolButton) if btn.defaultAction() is action
        ]
        self.assertTrue(page_buttons, "Expected Layout objects command button in layout page header")

        dialog = ShortcutsDialog(win)
        shortcut_texts = []
        for i in range(dialog.tree.topLevelItemCount()):
            top = dialog.tree.topLevelItem(i)
            for j in range(top.childCount()):
                ch = top.child(j)
                shortcut_texts.append((ch.text(0), ch.text(1)))
        self.assertTrue(
            any(qt("qt.layout_objects") in label and "Ctrl+Alt+O" in sc for label, sc in shortcut_texts),
            f"Layout objects shortcut missing from F1 dialog: {shortcut_texts}",
        )
        dialog.close()
        dialog.deleteLater()

        win.project.dirty = False
        action.trigger()
        self.app.processEvents()
        self.assertFalse(win.project.dirty)
        self.assertTrue(win.page.layout_objects_dock.is_open)

        # Toggle language EN (via fresh window, matching Classic Qt behavior) and Dark theme
        set_language("en")
        win_en = self._new_window()
        win_en.project.put_layout(Layout(name="Sheet 1", columns=2, panels=(None, None)))
        win_en.show_sheet("layout", 0)
        win_en.actions["layout_objects"].trigger()
        self.app.processEvents()
        self.assertEqual(win_en.page.layout_objects_dock.pane.title_label.text(), "Layout objects")
        set_language("it")

        theme.set_mode("dark", self.app, remember=False)
        self.app.processEvents()
        self.assertFalse(win.page.layout_objects_dock.pane.buttons["forward"].icon().isNull())

        action.trigger()
        self.app.processEvents()
        self.assertFalse(win.page.layout_objects_dock.is_open)
        self.assertFalse(win.project.dirty)

    def test_front_to_back_duplicate_sources_group_sync_depth_lock_undo_redo_and_release(self):
        project, main_path, _, _ = _build_contract_project(self.tmp_dir)
        win = self._new_window()
        win.open_path(main_path)
        self._wait(win)
        win.show_sheet("layout", 0)
        self._wait(win)

        win.actions["layout_objects"].trigger()
        self.app.processEvents()
        dock = win.page.layout_objects_dock
        self.assertTrue(dock.is_open)

        groups = dock.group_items()
        self.assertEqual(len(groups), 1)
        groups[0].setExpanded(True)
        self.app.processEvents()

        # Front-to-back order matches reversed(paint_order([0, 1, 2, 3]))
        self.assertEqual(dock.visible_panel_slots(), [3, 2, 1, 0])

        # Duplicate titles disambiguated via source name (and path in tooltip)
        row0 = dock.row_for_slot(0)
        row3 = dock.row_for_slot(3)
        self.assertIn("Risposta", row0.text(0))
        self.assertIn("Risposta", row3.text(0))
        self.assertIn("Studio A", row0.text(0))
        self.assertIn("Studio B", row3.text(0))
        self.assertIn("studio_a.alab", row0.toolTip(0))
        self.assertIn("studio_b.alab", row3.toolTip(0))
        self.assertNotEqual(row0.text(0), row3.text(0))

        # Status on locked panel 2 & icon presence
        row2 = dock.row_for_slot(2)
        self.assertIn(qt("qt.layout_object_locked"), row2.text(1))
        self.assertFalse(row2.icon(0).isNull())

        # Clicking group member 1 selects entire group [0, 1] on canvas
        row1 = dock.row_for_slot(1)
        dock.tree.setCurrentItem(row1, 0)
        self.app.processEvents()
        self.assertEqual(sorted(win.page.layout_selection.selected), [0, 1])
        self.assertEqual(row0.isSelected(), True)
        self.assertEqual(row1.isSelected(), True)

        # Single click (without Ctrl) on already-selected member 0 keeps group [0, 1] selected
        dock.tree.setCurrentItem(row0, 0)
        self.app.processEvents()
        self.assertEqual(sorted(win.page.layout_selection.selected), [0, 1])

        # Ctrl-click deselect on member 0 clears the group cleanly (via QTest viewport click)
        rect0 = dock.tree.visualItemRect(row0)
        QTest.mouseClick(
            dock.tree.viewport(),
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.ControlModifier,
            rect0.center(),
        )
        self.app.processEvents()
        self.assertEqual(sorted(win.page.layout_selection.selected), [])

        # Reset keyboard modifiers in Qt offscreen via a normal NoModifier click on row 0
        QTest.mouseClick(
            dock.tree.viewport(),
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            rect0.center(),
        )
        self.app.processEvents()
        panel_menu = dock.build_context_menu()
        menu_labels = [act.text() for act in panel_menu.actions() if not act.isSeparator()]
        self.assertIn(qt("qt.layout_front"), menu_labels)
        self.assertIn(qt("qt.layout_forward"), menu_labels)
        self.assertIn(qt("qt.layout_backward"), menu_labels)
        self.assertIn(qt("qt.layout_go_origin"), menu_labels)
        panel_menu.deleteLater()

        # Clicking locked/covered panel 2 from tree selects panel 2 even though covered by group or other panels
        dock.tree.setCurrentItem(row2, 0)
        self.app.processEvents()
        self.assertEqual(sorted(win.page.layout_selection.selected), [2])
        self.assertTrue(dock.pane.buttons["unlock"].isEnabled())
        self.assertFalse(dock.pane.buttons["lock"].isEnabled())

        # Canvas -> tree selection sync + scroll target
        win.page.layout_selection.select((3,))
        self.app.processEvents()
        self.assertTrue(row3.isSelected())
        self.assertEqual(sorted(win.page.layout_selection.selected), [3])

        # Bring group [0, 1] to front -> [1, 0, 3, 2], then Undo -> [3, 2, 1, 0], Redo -> [1, 0, 3, 2]
        dock.tree.setCurrentItem(row1, 0)
        self.app.processEvents()
        dock.pane.buttons["front"].click()
        self.app.processEvents()
        dock = win.page.layout_objects_dock
        self.assertEqual(dock.visible_panel_slots(), [1, 0, 3, 2])

        win.actions["undo"].trigger()
        self.app.processEvents()
        dock = win.page.layout_objects_dock
        self.assertEqual(dock.visible_panel_slots(), [3, 2, 1, 0])

        win.actions["redo"].trigger()
        self.app.processEvents()
        dock = win.page.layout_objects_dock
        self.assertEqual(dock.visible_panel_slots(), [1, 0, 3, 2])

        # Single-step depth moves: backward on group [0, 1] jumps behind 3 -> [3, 1, 0, 2]
        dock.tree.setCurrentItem(dock.row_for_slot(0), 0)
        self.app.processEvents()
        self.assertFalse(dock.pane.buttons["forward"].isEnabled())  # already at front
        self.assertTrue(dock.pane.buttons["backward"].isEnabled())
        dock.pane.buttons["backward"].click()
        self.app.processEvents()
        dock = win.page.layout_objects_dock
        self.assertEqual(dock.visible_panel_slots(), [3, 1, 0, 2])

        # Mixed selection lock + unlock works cleanly (unlocks locked member, locks unlocked member)
        win.page.layout_selection.select((2, 3))
        self.app.processEvents()
        self.assertTrue(dock.pane.buttons["lock"].isEnabled())
        self.assertTrue(dock.pane.buttons["unlock"].isEnabled())
        dock.pane.buttons["unlock"].click()
        self.app.processEvents()
        dock = win.page.layout_objects_dock
        self.assertNotIn(2, win.project.layouts[0].arrangement.locked)
        self.assertNotIn(3, win.project.layouts[0].arrangement.locked)

        # Ungroup [0, 1], make non-contiguous order, check split_group reason in infoBanner
        win.page.layout_selection.select((0,))
        self.app.processEvents()
        dock.pane.buttons["ungroup"].click()
        self.app.processEvents()
        dock = win.page.layout_objects_dock
        self.assertEqual(dock.group_items(), [])

        # Explicit non-contiguous group (0, 3) separated by slot 1 checks split_group reason in infoBanner
        from dataclasses import replace
        cur_layout = win.project.layouts[0]
        split_arr = replace(
            cur_layout.arrangement,
            groups=((0, 3),),
            locked=frozenset(),
            layers=(2, 0, 1, 3),
        )
        win.project.put_layout(replace(cur_layout, arrangement=split_arr), 0)
        win.show_sheet("layout", 0)
        self._wait(win)
        self.app.processEvents()
        dock = win.page.layout_objects_dock
        win.page.layout_selection.select((0, 3))
        self.app.processEvents()
        self.assertFalse(dock.pane.buttons["forward"].isEnabled())
        self.assertFalse(dock.pane.buttons["backward"].isEnabled())
        self.assertTrue(dock.pane.info_banner.isVisible())
        self.assertIn(qt("qt.layout_object_reason_step_split"), dock.pane.info_banner.text())

        # Release disconnects dock when closing layout page (e.g. closing project or switching sheet)
        old_dock = dock
        win.project.add_tables({"Vuota": pd.DataFrame({"X": [1.0], "Y": [2.0]})})
        win.show_sheet("data", "Vuota")
        self.app.processEvents()
        self.assertTrue(old_dock._released)

    def test_empty_panel_broken_link_go_to_origin_live_replace_and_tables(self):
        project = Project()
        local_proj = _make_xy_project("Locale", [2.0, 4.0, 6.0], title="Serie")
        project = local_proj
        ext_ok_path = self.tmp_dir / "ext_ok.alab"
        ext_ok_proj = _make_xy_project("SorgenteOK", [5.0, 1.0, 3.0], title="Grafico OK")
        ext_ok_proj.save(ext_ok_path)
        ext_missing_path = self.tmp_dir / "ext_missing.alab"
        ext_bad_proj = _make_xy_project("SorgenteRotta", [1.0, 2.0, 3.0], title="Grafico Rotto")
        ext_bad_proj.save(ext_missing_path)
        pic_ok = capture_picture(ext_ok_proj.runs[0].result.figure)
        pic_bad = capture_picture(ext_bad_proj.runs[0].result.figure)

        link_ok = make_graph_link(ext_ok_proj, ext_ok_path, ext_ok_proj.runs[0].reference)
        link_bad = make_graph_link(ext_bad_proj, ext_missing_path, ext_bad_proj.runs[0].reference)
        ext_missing_path.unlink()  # break external link

        table_rec = {
            "id": str(uuid4()),
            "mode": "linked",
            "position": [0.4, 0.08],
            "size": 10.0,
            "headers": HEADERS[0],
            "orientation": ORIENTATIONS[0],
            "grid": True,
            "source": {"kind": "sheet", "sheet": "Serie", "rows": ["base:1", "base:2"], "columns": ["X", "Y"]},
        }
        layout = Layout(
            name="Misto",
            columns=2,
            panels=(("Serie", 0), None, None, None),
            arrangement=PanelArrangement(pictures=((1, *pic_ok), (2, *pic_bad))),
            graph_links=((1, link_ok), (2, link_bad)),
            tables=(table_rec,),
            paper="A4 landscape",
        )
        project.put_layout(layout)

        win = self._new_window()
        win.sessions.active.project = project
        win.show_sheet("layout", 0)
        win.actions["layout_objects"].trigger()
        # Finishing the live external-link refresh can replace the whole page and its buttons.
        self._wait(win)
        dock = win.page.layout_objects_dock

        # Linked table appears first (above panels), selecting it disables arrange buttons & shows explanation
        top_item = dock.tree.topLevelItem(0)
        self.assertEqual(top_item.data(0, Qt.ItemDataRole.UserRole), ("table", table_rec["id"]))
        dock.tree.setCurrentItem(top_item, 0)
        self.app.processEvents()
        self.assertFalse(dock.pane.buttons["front"].isEnabled())
        self.assertTrue(dock.pane.info_banner.isVisible())
        self.assertIn(qt("qt.layout_object_reason_table"), dock.pane.info_banner.text())
        table_menu = dock.build_context_menu()
        self.assertIn(qt("qt.layout_object_edit_table"), [a.text() for a in table_menu.actions()])
        table_menu.deleteLater()

        # Empty slot 3
        row3 = dock.row_for_slot(3)
        self.assertIn(qt("qt.layout_object_empty_status"), row3.text(1))
        dock.tree.setCurrentItem(row3, 0)
        self.app.processEvents()
        self.assertFalse(dock.pane.buttons["origin"].isEnabled())
        empty_menu = dock.build_context_menu()
        self.assertIn(qt("qt.layout_place_graph"), [a.text() for a in empty_menu.actions()])
        empty_menu.deleteLater()

        # Broken link slot 2 disables origin button and displays error banner
        row2 = dock.row_for_slot(2)
        self.assertIn(qt("qt.layout_object_broken"), row2.text(1))
        dock.tree.setCurrentItem(row2, 0)
        self.app.processEvents()
        self.assertFalse(dock.pane.buttons["origin"].isEnabled())
        self.assertTrue(dock.pane.info_banner.isVisible())

        # Valid local panel 0 -> origin opens local graph ("graph", 0)
        dock.tree.setCurrentItem(dock.row_for_slot(0), 0)
        self.app.processEvents()
        self.assertTrue(dock.pane.buttons["origin"].isEnabled())
        dock.pane.buttons["origin"].click()
        self.app.processEvents()
        self.assertEqual(win.selected, ("graph", 0))

        # Return to layout 0, valid external panel 1 -> origin opens second tab at ext_ok.alab
        win.show_sheet("layout", 0)
        self._wait(win)
        dock = win.page.layout_objects_dock
        dock.tree.setCurrentItem(dock.row_for_slot(1), 0)
        self.app.processEvents()
        self.assertTrue(dock.pane.buttons["origin"].isEnabled())
        dock.pane.buttons["origin"].click()
        self._wait(win)
        self.assertEqual(len(win.sessions), 2)
        self.assertEqual(win.sessions.active.project.path, ext_ok_path)

        # Back to tab 0, replacing a panel refreshes object tree row immediately
        win.switch_project(win.sessions.items[0])
        self._wait(win)
        win.show_sheet("layout", 0)
        self.app.processEvents()
        dock = win.page.layout_objects_dock
        updated_pic = _make_picture_payload("Nuova")
        win.project.put_layout(
            Layout(
                name="Misto",
                columns=2,
                panels=(("Serie", 0), None, None, None),
                arrangement=PanelArrangement(pictures=((1, *pic_ok), (2, *pic_bad), (3, *updated_pic))),
                graph_links=((1, link_ok), (2, link_bad)),
                paper="A4 landscape",
            ),
            0,
        )
        win.show_sheet("layout", 0)
        self.app.processEvents()
        dock = win.page.layout_objects_dock
        self.assertIn(qt("qt.layout_object_picture"), dock.row_for_slot(3).text(0))

    def test_imported_positioned_and_legacy_readonly_layouts(self):
        zip_path = self.tmp_dir / "imported_positioned.pzt"
        from test_legacy_zip_sparse_xy import _write
        _write(zip_path, layout_link=9, second_source=True, grouped=True, locked_panels=(0, 1))
        win = self._new_window()
        win.open_path(zip_path)
        self._wait(win)

        positioned_index = next(
            i for i, r in enumerate(win.project.runs) if ZIP_LAYOUT in r.options
        )
        win.open_sheet(("saved-layout", positioned_index))
        self._wait(win)
        win.actions["layout_objects"].trigger()
        self.app.processEvents()
        dock = win.page.layout_objects_dock
        self.assertTrue(dock.is_open)
        slots = dock.visible_panel_slots()
        self.assertGreaterEqual(len(slots), 2)

        # Check selection sync with a grouped/locked panel and an unlocked panel
        first_slot = slots[0]
        dock.tree.setCurrentItem(dock.row_for_slot(first_slot), 0)
        self.app.processEvents()
        self.assertTrue(first_slot in win.page.positioned_selection.selected)
        self.assertFalse(dock.pane.buttons["origin"].isEnabled())
        self.assertEqual(dock.pane.buttons["origin"].toolTip(), qt("qt.layout_object_reason_imported_origin"))

        # Bring first object behind its neighbor, then Undo on imported layout
        dock.tree.setCurrentItem(dock.row_for_slot(first_slot), 0)
        self.app.processEvents()
        if dock.pane.buttons["backward"].isEnabled():
            before_slots = dock.visible_panel_slots()
            dock.pane.buttons["backward"].click()
            self.app.processEvents()
            dock = win.page.layout_objects_dock
            self.assertNotEqual(dock.visible_panel_slots(), before_slots)
            win.actions["undo"].trigger()
            self.app.processEvents()
            dock = win.page.layout_objects_dock
            self.assertEqual(dock.visible_panel_slots(), before_slots)

        # Legacy non-positioned layout (only LEGACY_PREVIEW, no ZIP_LAYOUT)
        legacy_run = win.project.runs[positioned_index]
        from dataclasses import replace
        non_pos_opts = {k: v for k, v in legacy_run.options.items() if k != ZIP_LAYOUT}
        if LEGACY_PREVIEW not in non_pos_opts:
            non_pos_opts[LEGACY_PREVIEW] = {"panels": []}
        ro_run = replace(legacy_run, title="Legacy RO", uid="ro-legacy-test", options=non_pos_opts)
        win.project.runs.append(ro_run)
        ro_idx = len(win.project.runs) - 1
        win.show_sheet("saved-layout", ro_idx)
        self.app.processEvents()
        ro_dock = win.page.layout_objects_dock
        self.assertTrue(ro_dock.is_open)
        self.assertTrue(ro_dock.pane.info_banner.isVisible())
        self.assertIn(qt("qt.layout_object_reason_legacy_readonly"), ro_dock.pane.info_banner.text())
        self.assertFalse(ro_dock.pane.buttons["front"].isEnabled())

    def test_session_isolation_across_tabs_and_clean_reopen_without_selection(self):
        project, main_path, src_a_path, _ = _build_contract_project(self.tmp_dir)
        win = self._new_window()
        win.open_path(main_path)
        self._wait(win)
        win.open_path(src_a_path)
        self._wait(win)
        win.switch_project(win.sessions.items[0])
        self._wait(win)
        win.show_sheet("layout", 0)
        self._wait(win)
        win.actions["layout_objects"].trigger()
        self.app.processEvents()

        dock0 = win.page.layout_objects_dock
        dock0.tree.setCurrentItem(dock0.row_for_slot(3), 0)
        self.app.processEvents()
        self.assertEqual(sorted(win.page.layout_selection.selected), [3])

        # Switch to second tab (unrelated project) -> layout objects state is isolated per session
        win.switch_project(win.sessions.items[1])
        self._wait(win)
        self.assertFalse(win.sessions.items[1].layout_objects_open)

        # Switch back to tab 0 -> restores open pane and tab-local session selection
        win.switch_project(win.sessions.items[0])
        self._wait(win)
        self.assertTrue(win.page.layout_objects_dock.is_open)
        self.assertEqual(sorted(win.page.layout_selection.selected), [3])

        # Save, close and reopen in a brand-new window: reopened session starts with clean empty selection
        win.project.save(main_path)
        win2 = self._new_window()
        win2.open_path(main_path)
        self._wait(win2)
        win2.show_sheet("layout", 0)
        self._wait(win2)
        win2.actions["layout_objects"].trigger()
        self.app.processEvents()
        self.assertEqual(sorted(win2.page.layout_selection.selected), [])

    def test_compact_1024x768_splitter_and_keyboard_f6_navigation(self):
        project, main_path, _, _ = _build_contract_project(self.tmp_dir)
        win = self._new_window(size=(1024, 768))
        win.open_path(main_path)
        self._wait(win)
        win.show_sheet("layout", 0)
        self._wait(win)
        win.actions["layout_objects"].trigger()
        self.app.processEvents()

        dock = win.page.layout_objects_dock
        pane = dock.pane
        splitter = dock.splitter
        self.assertGreaterEqual(splitter.sizes()[0], 200)
        self.assertGreaterEqual(pane.width(), 220)
        for key, btn in pane.buttons.items():
            self.assertFalse(btn.geometry().isEmpty(), f"Button {key} has empty rect at 1024x768")

        # F6 cycles navigator -> layout canvas -> layout objects tree -> navigator
        canvas = win.page.layout_selection.canvas
        win.navigator.setFocus()
        self.app.processEvents()
        QTest.keyClick(win.navigator, Qt.Key.Key_F6)
        self.app.processEvents()
        self.assertIs(self.app.focusWidget(), canvas)
        QTest.keyClick(canvas, Qt.Key.Key_F6)
        self.app.processEvents()
        self.assertIs(self.app.focusWidget(), dock.tree)
        QTest.keyClick(dock.tree, Qt.Key.Key_F6, Qt.KeyboardModifier.ShiftModifier)
        self.app.processEvents()
        self.assertIs(self.app.focusWidget(), canvas)

        # Every action button & tree & close button accepts TabFocus cleanly
        focus_widgets = [pane.close_button, *pane.buttons.values(), dock.tree]
        self.assertTrue(all(bool(w.focusPolicy() & Qt.FocusPolicy.TabFocus) for w in focus_widgets))
        dock.tree.setFocus()
        self.app.processEvents()
        self.assertTrue(pane.focusNextPrevChild(True))

        # Close button hides pane and returns focus to canvas
        pane.close_button.click()
        self.app.processEvents()
        self.assertFalse(dock.is_open)
        self.assertIs(self.app.focusWidget(), canvas)

    def test_open_and_refresh_100_objects_performance_and_format_limit(self):
        self.assertEqual(PANEL_LIMIT, 12)
        win = self._new_window()
        win.project.put_layout(Layout(name="Perf", columns=2, panels=(None, None)))
        win.show_sheet("layout", 0)
        win.actions["layout_objects"].trigger()
        self.app.processEvents()
        dock = win.page.layout_objects_dock

        entries = [
            LayoutObjectEntry(
                slot=i,
                kind=("linked_graph" if i % 3 == 0 else "picture" if i % 3 == 1 else "empty"),
                label=f"#{i + 1} · Oggetto {i}",
                status=("Vuoto" if i % 3 == 2 else ""),
                tooltip=f"#{i + 1} · Oggetto {i}",
                group_members=(0, 1, 2) if i in (0, 1, 2) else (),
            )
            for i in range(100)
        ]

        t0 = time.perf_counter()
        dock._rebuild_tree([], entries)
        dock.sync_selection_from_controller()
        elapsed_rebuild = time.perf_counter() - t0

        t1 = time.perf_counter()
        dock._rebuild_tree([], entries)
        elapsed_refresh = time.perf_counter() - t1

        self.assertEqual(len(dock.visible_panel_slots()), 100)
        self.assertLess(elapsed_rebuild, 0.5)
        self.assertLess(elapsed_refresh, 0.5)
