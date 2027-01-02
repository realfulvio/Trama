"""The active sheet drives Change, the middle of the ribbon and plot navigation."""
from collections import Counter
import os
import unittest

import pandas as pd

try:
    from PySide6.QtCore import QEvent, QPoint, QSize, Qt, QTimer
    from PySide6.QtGui import QIcon
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QToolButton
except ImportError:
    QApplication = None
else:
    from trama_qt import theme
    from trama_qt.classic_bar import GROUPS, OVERFLOW_ORDER, command_submenu
    from trama_qt.command_search import CommandSearchDialog
    from trama_qt.project import compute
    from trama_qt.window import MainWindow

from analisi.i18n import active_language, set_language
from analisi.info import InfoSheet
from analisi.presentation import Layout
from analisi.xy_series import XY_METHOD


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class ContextBarTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["context-bars", "-platform",
                                                           os.getenv("QT_QPA_PLATFORM", "offscreen")])
        theme.load_fonts()
        theme.apply(cls.app)

    def setUp(self):
        self.addCleanup(set_language, active_language())
        set_language("it")
        self.w = w = MainWindow()
        self.addCleanup(self.close)
        w.resize(1024, 610)
        w.show()
        self.actions = w.actions
        self.bar = w.toolbar
        self.table, = w.project.add_tables({"XY": pd.DataFrame({"X": [1., 2., 3., 4.], "Y": [2., 5., 3., 8.]})})
        self.open("data", self.table)
        self.run = w.project.candidate(self.table, XY_METHOD, {"X": "X", "Y columns": ["Y"]})
        w.project.add_result(self.run, compute(self.run, w.project.input_frame(self.run),
                                               xy_sources=w.project.xy_sources_snapshot(self.run)))
        note = InfoSheet("Study", notes="First visit")
        self.info = note.uid
        w.project.update_info_sheets({note.uid: note})
        self.layout = w.project.put_layout(Layout("Figure", 1, [self.run.reference], "A4 portrait"))

    def close(self):
        for session in self.w.sessions:
            session.project.dirty = False
        self.w.close()
        self.w.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def open(self, kind, key):
        self.w.show_sheet(kind, key)
        self.app.processEvents()

    def test_change_prioritizes_the_sheet_without_losing_actions_or_search_paths(self):
        menu = self.w.command_menus["Change"]
        expected = Counter(a for a in menu.actions() if not a.isSeparator())
        for _ in range(2):
            for kind, key, first in (("graph", 0, "change_graph_type"), ("layout", self.layout, "qt.menu_layout"),
                                     ("info", self.info, "info_properties"), ("result", 0, "change"),
                                     ("data", self.table, "format_data_table")):
                self.open(kind, key)
                items = menu.actions()
                self.assertEqual(Counter(a for a in items if not a.isSeparator()), expected)
                if first.startswith("qt."):
                    self.assertEqual(items[0].menu().objectName(), first)
                else:
                    self.assertIs(items[0], self.actions[first])
                self.assertFalse(items[-1].isSeparator())
                self.assertFalse(any(a.isSeparator() and b.isSeparator() for a, b in zip(items, items[1:])))
        search = CommandSearchDialog(self.w)
        self.assertIn(self.actions["format_axis_y"], search.locations)
        search.deleteLater()

    def test_context_switch_reactivates_cascades_and_keeps_info_typography(self):
        menu = self.w.command_menus["Change"]
        axes = command_submenu(self.w, "Change", "qt.menu_axes")
        for kind, key in (("data", self.table), ("graph", 0), ("info", self.info), ("graph", 0)):
            self.open(kind, key)
            menu.popup(self.w.mapToGlobal(QPoint(2, 25)))
            self.app.processEvents()
            try:
                self.assertEqual(axes.isEnabled(), kind == "graph")
                if kind == "info":
                    self.assertTrue(self.bar.fields["text_size"].isVisible())
                    self.assertTrue(self.bar.buttons["note_layout"].isVisible())
            finally:
                menu.close()

    def test_zoom_presets_show_one_choice_and_allow_intermediate_values(self):
        self.open("graph", 0)
        choices = self.w.zoom_choices
        group = choices[100].actionGroup()
        self.assertIsNotNone(group)
        self.assertTrue(group.isExclusive())
        self.assertIs(group.checkedAction(), choices[100])
        self.assertIsNone(self.actions["fit_layout_page"].actionGroup())
        choices[150].trigger()
        self.assertIs(group.checkedAction(), choices[150])
        self.w._apply_zoom(125)
        self.assertIsNone(group.checkedAction())
        self.assertFalse(any(action.isChecked() for action in choices.values()))
        choices[100].trigger()
        self.assertIs(group.checkedAction(), choices[100])

    def test_arrange_order_and_nudge_reach_the_active_layout(self):
        from analisi.layout_panels import panel_rectangle

        w = self.w
        menu = w.command_menus["Arrange"]
        keys = ["layout_align_edges", "layout_distribute", "layout_align_x", "layout_align_y",
                "layout_center_page", "layout_equalize", "layout_front", "layout_back",
                "layout_group", "layout_ungroup", "layout_lock", "layout_duplicate",
                "layout_position", "nudge"]
        expected = [self.actions[k] for k in keys]
        self.assertEqual([a for a in menu.actions() if a in expected], expected)
        action = self.actions["nudge"]
        self.assertFalse(action.isEnabled())
        self.open("info", self.info)
        self.assertFalse(action.isEnabled())
        self.open("graph", 0)
        self.assertFalse(action.isEnabled())  # No shapes on this graph.
        self.open("layout", self.layout)
        self.assertFalse(action.isEnabled())
        w.page.layout_selection.select((0,))
        self.assertTrue(action.isEnabled())
        self.assertEqual(action.text(), "Sposta con le frecce…")
        self.actions["layout_lock"].trigger()
        self.assertFalse(action.isEnabled())
        self.actions["layout_lock"].trigger()
        ctl = w.page.layout_selection
        before = panel_rectangle(ctl.panels[0])
        w.navigator.setFocus()
        seen = []

        def accept():
            box = self.app.activeModalWidget()
            seen.append(box.text())
            QTest.keyClick(box, Qt.Key.Key_Return)

        QTimer.singleShot(50, accept)
        action.trigger()
        self.app.processEvents()
        self.assertIn("1 punto", seen[0])
        self.assertIs(w.focusWidget(), ctl.canvas)
        self.assertEqual(panel_rectangle(ctl.panels[0]), before)
        QTest.keyClick(w.focusWidget(), Qt.Key.Key_Right)
        self.app.processEvents()
        after = panel_rectangle(w.page.layout_selection.panels[0])
        self.assertAlmostEqual(after[0] - before[0], 1 / 72)
        self.open("data", self.table)
        self.assertFalse(action.isEnabled())

    def test_arrange_switches_commands_without_losing_layout_actions(self):
        menu = self.w.command_menus["Arrange"]
        extra = {"layout_align_x", "layout_align_y", "layout_equalize"}
        sequence = ["layout_align_edges", "layout_distribute", "layout_align_x", "layout_align_y",
                    "layout_center_page", "layout_equalize", "layout_front", "layout_back",
                    "layout_group", "layout_ungroup", "layout_lock", "layout_duplicate", "layout_position", "nudge"]
        for kind, key in (("layout", self.layout), ("graph", 0), ("info", self.info), ("layout", self.layout)):
            self.open(kind, key)
            expected = [self.actions[k] for k in sequence if k not in extra or kind == "layout"]
            commands = [a for a in menu.actions() if a.isVisible() and not a.isSeparator()]
            self.assertEqual(commands[:len(expected)], expected)
            self.assertEqual(self.actions["layout_align_edges"].text(),
                             "Allinea pannelli" if kind == "layout" else "Allinea oggetti")
            self.assertIn(self.actions["arrange_shapes"], commands)
            self.assertIn(self.actions["layout_forward"], commands)
            self.assertEqual(len(commands), len(set(commands)))

    def test_arrange_opens_alignment_and_distribution_in_one_step(self):
        self.open("layout", self.layout)
        menu = self.w.command_menus["Arrange"]
        search = CommandSearchDialog(self.w)
        for group in ("layout_align_edges", "layout_distribute"):
            action = self.actions[group]
            self.assertIn(action, menu.actions())
            choices = action.menu().actions()
            self.assertEqual([i for i, child in enumerate(choices) if child.isSeparator()],
                             [3] if group == "layout_align_edges" else [])
            for child in choices:
                if child.isSeparator():
                    self.assertNotIn(child, search.locations)
                else:
                    self.assertIn(f"{menu.title()} → {action.text()}", search.locations[child])
        search.deleteLater()

        multiple = Layout("Plate", 2, [self.run.reference] * 3, "A4 portrait")
        self.open("layout", self.w.project.put_layout(multiple))
        self.w.page.layout_selection.select((0, 1, 2))
        self.app.processEvents()
        for key in ("layout_align_edges", "layout_distribute"):
            button = self.bar.buttons[key]
            self.assertTrue(button.isEnabled() and button.isVisible(), key)
            choices = self.actions[key].menu()
            seen = []

            def dismiss():
                seen.append(choices.isVisible())
                choices.close()

            QTimer.singleShot(60, dismiss)
            QTest.mouseClick(button, Qt.MouseButton.LeftButton)
            QTest.qWait(90)
            self.assertEqual(seen, [True], key)

    def test_toolbar_retains_each_command_once_when_resized_and_switched(self):
        bar = self.bar
        base = {key for _, first, second in GROUPS for key in first + second}
        for kind, key, tools in (("graph", 0, {"format_axis_x", "change_graph_type", "draw_arrow", "text_graph"}),
                                 ("layout", self.layout, {"layout_align_edges", "layout_group", "layout_front"}),
                                 ("result", 0, {"use_result", "recalculate"}),
                                 ("info", self.info, {"note_font", "info_properties", "note_link"}),
                                 ("data", self.table, {"formula"})):
            self.open(kind, key)
            controls = {**bar.buttons, **bar.fields}
            self.assertTrue(tools <= controls.keys(), kind)
            self.assertTrue(base <= controls.keys())
            for width in (1600, 1024, 715, 548, 1280):
                with self.subTest(kind=kind, width=width):
                    bar.setFixedWidth(width)
                    self.app.processEvents()
                    visible = {k: b for k, b in controls.items() if b.isVisible()}
                    if width >= 1024:
                        self.assertTrue(tools <= visible.keys(), tools - visible.keys())
                    listed = [a for item in bar.overflow.menu().actions() for a in item.menu().actions()]
                    self.assertCountEqual([self.actions[k] for k in visible] + listed,
                                          [self.actions[k] for k in controls])
                    shown = [g.name for g in bar.groups if g.widget.isVisible()]
                    self.assertEqual(set(shown), set(OVERFLOW_ORDER[-len(shown):]))
                    rects = []
                    for b in list(visible.values()) + ([bar.overflow] if bar.overflow.isVisible() else []):
                        rect = b.rect().translated(b.mapTo(bar, QPoint()))
                        self.assertTrue(bar.rect().contains(rect), b.toolTip())
                        self.assertFalse(any(rect.intersects(r) for r in rects))
                        rects.append(rect)
                        self.assertTrue(b.toolTip() and b.accessibleName())
                        if isinstance(b, QToolButton) and b is not bar.overflow:
                            self.assertFalse(b.icon().isNull(), b.toolTip())
            if kind == "data":
                self.assertEqual(set(controls), base)
                self.assertTrue(bar.fields["text_font"].isVisible())

    def test_drawing_and_page_buttons_share_state_and_have_distinct_scaled_artwork(self):
        self.open("graph", 0)
        page = self.w.page
        buttons = {b.defaultAction(): b for b in page.actions_row.parentWidget().findChildren(QToolButton)}
        for key in ("draw", "annotations", "linked_table", "linked_table_move", "inspector"):
            button = buttons[self.actions[key]]
            self.assertEqual(button.toolButtonStyle(), Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            self.assertTrue(button.accessibleName() and button.toolTip())
            self.assertFalse(button.icon().isNull())
        self.assertEqual(buttons[self.actions["draw"]].popupMode(), QToolButton.ToolButtonPopupMode.InstantPopup)
        button = self.bar.buttons["draw_arrow"]
        self.assertIn(button.defaultAction(), self.actions["draw"].menu().actions())
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        self.assertTrue(button.isChecked() and self.actions["draw_arrow"].isChecked())
        self.actions["draw_stop"].trigger()
        self.assertFalse(button.isChecked())
        self.open("data", self.table)
        self.open("graph", 0)
        self.assertIs(self.bar.buttons["draw_arrow"], button)

    def test_plot_navigation_uses_the_same_vector_palette_in_both_themes(self):
        self.addCleanup(theme.set_mode, theme.STATE["mode"], self.app, remember=False)
        self.open("graph", 0)
        for mode in ("light", "dark"):
            theme.set_mode(mode, self.app, remember=False)
            self.app.processEvents()
            toolbar = self.w.plot_tools
            images = []
            for key, action in toolbar._actions.items():
                button = toolbar.widgetForAction(action)
                self.assertTrue(action.toolTip())
                self.assertEqual(action.text(), action.toolTip())
                self.assertLessEqual(button.width(), 34)
                image = action.icon().pixmap(QSize(16, 16), 1.5, QIcon.Mode.Normal).toImage()
                self.assertEqual(image.size(), QSize(24, 24))
                self.assertEqual(image, theme.classic_icon(f"plot_{key}", toolbar=True).pixmap(QSize(16, 16), 1.5).toImage())
                self.assertNotIn(image, images)
                images.append(image)
