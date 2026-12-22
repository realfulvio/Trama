"""Regression tests for the compact Classica toolbar More/Altro button and overflow group icons."""

from collections import Counter
import os
from pathlib import Path
import tempfile
import unittest

import pandas as pd

try:
    from PySide6.QtCore import QEvent, QPoint, QSize, Qt
    from PySide6.QtGui import QIcon
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QMenu
except ImportError:
    QApplication = None
else:
    from trama_qt import theme
    from trama_qt.classic_bar import GROUPS, OVERFLOW_ORDER, SPLIT_BUTTONS
    from trama_qt.project import compute
    from trama_qt.window import MainWindow

from analisi.i18n import active_language, set_language
from analisi.info import InfoSheet
from analisi.presentation import Layout
from analisi.xy_series import XY_METHOD


def _non_transparent_pixels(image):
    return sum(
        1
        for y in range(image.height())
        for x in range(image.width())
        if image.pixelColor(x, y).alpha() > 40
    )


def _pixel_colors(image):
    return {
        image.pixelColor(x, y).name()
        for y in range(image.height())
        for x in range(image.width())
        if image.pixelColor(x, y).alpha() > 200
    }


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class OverflowIconsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._env_backup = {}
        cls._tempdir = tempfile.TemporaryDirectory(prefix="trama-overflow-test-")
        for var in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA",
                    "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "MPLCONFIGDIR"):
            cls._env_backup[var] = os.environ.get(var)
            target = Path(cls._tempdir.name) / var
            target.mkdir(exist_ok=True)
            os.environ[var] = str(target)
        cls.app = QApplication.instance() or QApplication(
            ["overflow-icons", "-platform", os.getenv("QT_QPA_PLATFORM", "offscreen")]
        )
        theme.load_fonts()
        theme.set_mode("light", cls.app, remember=False)

    @classmethod
    def tearDownClass(cls):
        for var, old in cls._env_backup.items():
            if old is None:
                os.environ.pop(var, None)
            else:
                os.environ[var] = old
        cls._tempdir.cleanup()

    def _build_window(self, lang="it", mode="light"):
        self.addCleanup(set_language, active_language())
        self.addCleanup(theme.set_mode, theme.STATE["mode"], self.app, remember=False)
        set_language(lang)
        theme.set_mode(mode, self.app, remember=False)
        w = MainWindow()
        self.addCleanup(self._close, w)
        w.resize(1024, 768)
        data = pd.DataFrame({
            "Serie": ["A", "B", "C", "D", "E"],
            "X": [1., 2., 3., 5., 8.],
            "Y": [1.125, 2.033333333333333, 4.0, 6.0, 9.0],
        })
        w.project.add_tables({"Misure": data})
        graph = w.project.candidate("Misure", XY_METHOD, {"X": "X", "Y columns": ["Y"]})
        w.project.add_result(graph, compute(graph, w.project.input_frame(graph),
                                            xy_sources=w.project.xy_sources_snapshot(graph)))
        result = w.project.candidate("Misure", "Linear regression", {"X": "X", "Y": "Y"})
        w.project.add_result(result, compute(result, w.project.input_frame(result)))
        info = InfoSheet("Studio", notes="Giorno 1")
        w.project.update_info_sheets({info.uid: info})
        layout_key = w.project.put_layout(Layout("Figure", 1, [graph.reference], "A4 portrait"))
        w.show()
        self._open(w, "data", "Misure")
        return w, {"data": "Misure", "graph": 0, "result": 1, "info": info.uid, "layout": layout_key}

    def _close(self, w):
        popup = self.app.activePopupWidget()
        if popup is not None:
            popup.close()
        for session in w.sessions:
            session.project.dirty = False
        w.close()
        w.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def _open(self, w, kind, key):
        w.show_sheet(kind, key)
        self.app.processEvents()

    def test_overflow_button_has_icon_text_accessibility_and_keeps_bar_height(self):
        for lang, expected_text in (("it", "Altro"), ("en", "More")):
            with self.subTest(lang=lang):
                w, sheets = self._build_window(lang=lang, mode="light")
                bar = w.toolbar
                more = bar.overflow
                bar.setFixedWidth(1600)
                self.app.processEvents()
                height_without_overflow = bar.height()
                self.assertFalse(more.isVisibleTo(w))

                self.assertFalse(more.icon().isNull())
                self.assertEqual(more.iconSize(), QSize(16, 16))
                self.assertEqual(more.toolButtonStyle(), Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
                self.assertEqual(more.text(), expected_text)
                self.assertTrue(more.toolTip().strip())
                self.assertTrue(more.accessibleName().strip())

                for ratio, px in ((1.0, 16), (1.5, 24)):
                    for icon_mode in (QIcon.Mode.Normal, QIcon.Mode.Disabled):
                        img = more.icon().pixmap(QSize(16, 16), ratio, icon_mode).toImage()
                        self.assertEqual(img.size(), QSize(px, px))
                        self.assertGreater(_non_transparent_pixels(img), 20)

                for width in (715, 548):
                    self._open(w, "graph", sheets["graph"])
                    bar.setFixedWidth(width)
                    self.app.processEvents()
                    self.assertTrue(more.isVisibleTo(w))
                    self.assertEqual(bar.height(), height_without_overflow)
                    self.assertTrue(more.toolTip().strip())
                    self.assertTrue(more.accessibleName().strip())

    def test_every_overflow_group_has_semantic_distinct_icon_in_both_languages_and_themes(self):
        icons_by_lang = {}
        for mode in ("light", "dark"):
            for lang in ("it", "en"):
                with self.subTest(lang=lang, mode=mode):
                    w, sheets = self._build_window(lang=lang, mode=mode)
                    original_flags = {k: a.isIconVisibleInMenu() for k, a in w.actions.items()}
                    bar = w.toolbar
                    more = bar.overflow
                    # Disable the first command of several groups to prove icon choice does not depend on enabled state.
                    for key in ("change_graph_type", "format_axis_x", "formula", "format_data_table", "new_table"):
                        w.actions[key].setEnabled(False)
                    lang_images = {}
                    for kind in ("data", "graph", "layout", "result", "info"):
                        self._open(w, kind, sheets[kind])
                        # Narrow enough to force every group into Altro.
                        bar.setFixedWidth(180)
                        self.app.processEvents()
                        parents = [a for a in more.menu().actions() if a.isVisible()]
                        self.assertTrue(parents)
                        self.assertFalse(any(a.isSeparator() for a in more.menu().actions()))
                        seen_images = []
                        for action in parents:
                            self.assertIsNotNone(action.menu())
                            self.assertFalse(action.icon().isNull(), f"{kind}/{action.text()}")
                            self.assertTrue(action.isIconVisibleInMenu(), f"{kind}/{action.text()}")
                            img16 = action.icon().pixmap(QSize(16, 16), 1.0, QIcon.Mode.Normal).toImage()
                            img24 = action.icon().pixmap(QSize(16, 16), 1.5, QIcon.Mode.Normal).toImage()
                            img_off = action.icon().pixmap(QSize(16, 16), 1.0, QIcon.Mode.Disabled).toImage()
                            self.assertEqual(img16.size(), QSize(16, 16))
                            self.assertEqual(img24.size(), QSize(24, 24))
                            self.assertGreater(_non_transparent_pixels(img16), 15, f"{kind}/{action.text()}")
                            self.assertGreater(_non_transparent_pixels(img_off), 15, f"{kind}/{action.text()}")
                            # Every co-occurring group in Altro must be visually distinct.
                            self.assertNotIn(img16, seen_images, f"Duplicate icon in {kind}: {action.text()}")
                            seen_images.append(img16)
                        lang_images[kind] = seen_images
                    self.assertEqual(
                        {k: a.isIconVisibleInMenu() for k, a in w.actions.items()},
                        original_flags,
                    )
                    icons_by_lang[(mode, lang)] = lang_images
            # IT and EN must produce the exact same sequence of icons for every context.
            for kind in ("data", "graph", "layout", "result", "info"):
                self.assertEqual(icons_by_lang[(mode, "it")][kind], icons_by_lang[(mode, "en")][kind], (mode, kind))

    def test_keyboard_navigation_hot_theme_switch_and_trigger_semantics(self):
        w, sheets = self._build_window(lang="it", mode="light")
        bar = w.toolbar
        more = bar.overflow
        self._open(w, "graph", sheets["graph"])
        bar.setFixedWidth(715)
        self.app.processEvents()

        light_more_img = more.icon().pixmap(QSize(16, 16), 1.0, QIcon.Mode.Normal).toImage()
        light_group_img = more.menu().actions()[0].icon().pixmap(QSize(16, 16), 1.0, QIcon.Mode.Normal).toImage()

        # Keyboard navigation: open Altro -> Right opens submenu -> Left closes submenu -> Esc closes Altro.
        menu = more.menu()
        menu.popup(more.mapToGlobal(more.rect().bottomLeft()))
        QTest.qWait(30)
        self.assertTrue(menu.isVisible())
        first_parent = menu.actions()[0]
        menu.setActiveAction(first_parent)
        QTest.keyClick(menu, Qt.Key.Key_Right)
        QTest.qWait(40)
        sub = first_parent.menu()
        self.assertTrue(sub.isVisible())
        QTest.keyClick(sub, Qt.Key.Key_Left)
        QTest.qWait(30)
        self.assertFalse(sub.isVisible())
        self.assertTrue(menu.isVisible())
        QTest.keyClick(menu, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertFalse(menu.isVisible())
        self.assertIsNone(self.app.activePopupWidget())

        # Hot theme switch: icons update to dark palette and back to light.
        theme.set_mode("dark", self.app, remember=False)
        self.app.processEvents()
        dark_more_img = more.icon().pixmap(QSize(16, 16), 1.0, QIcon.Mode.Normal).toImage()
        dark_group_img = more.menu().actions()[0].icon().pixmap(QSize(16, 16), 1.0, QIcon.Mode.Normal).toImage()
        self.assertNotEqual(_pixel_colors(light_more_img), _pixel_colors(dark_more_img))
        self.assertNotEqual(_pixel_colors(light_group_img), _pixel_colors(dark_group_img))

        theme.set_mode("light", self.app, remember=False)
        self.app.processEvents()
        restored_more_img = more.icon().pixmap(QSize(16, 16), 1.0, QIcon.Mode.Normal).toImage()
        self.assertEqual(light_more_img, restored_more_img)

        # Triggering an enabled command activates it once; disabled commands remain inert.
        enabled_action = None
        disabled_action = None
        for parent in menu.actions():
            for child in parent.menu().actions():
                if child.isEnabled() and not child.isCheckable() and child is w.actions.get("about"):
                    enabled_action = child
                if not child.isEnabled() and disabled_action is None:
                    disabled_action = child
        self.assertIsNotNone(enabled_action)
        self.assertIsNotNone(disabled_action)

        enabled_hits = []
        disabled_hits = []
        # Test via signal observation without blocking on a modal dialog.
        disabled_action.triggered.connect(lambda: disabled_hits.append(1))
        self.addCleanup(lambda: disabled_action.triggered.disconnect())
        disabled_action.trigger()
        self.app.processEvents()
        self.assertEqual(disabled_hits, [])

        # Use a non-modal checkable/toggleable command inside Altro (e.g. fit_graph on graph at 715px).
        fit_action = w.actions["fit_graph"]
        self.assertTrue(fit_action.isEnabled())
        self.assertIn(fit_action, [a for p in menu.actions() for a in p.menu().actions()])
        fit_action.triggered.connect(lambda: enabled_hits.append(1))
        self.addCleanup(lambda: fit_action.triggered.disconnect())
        fit_action.trigger()
        self.app.processEvents()
        self.assertEqual(len(enabled_hits), 1)

        # Return to data page repeatedly: no residual popups.
        for _ in range(3):
            self._open(w, "data", sheets["data"])
            self._open(w, "graph", sheets["graph"])
        self._open(w, "data", sheets["data"])
        self.assertIsNone(self.app.activePopupWidget())

    def test_context_or_resize_change_while_overflow_menu_open_closes_safely(self):
        w, sheets = self._build_window(lang="it", mode="light")
        bar = w.toolbar
        more = bar.overflow
        self._open(w, "graph", sheets["graph"])
        bar.setFixedWidth(715)
        self.app.processEvents()

        # Open Altro and its first submenu, then switch sheet context to data.
        menu = more.menu()
        menu.popup(more.mapToGlobal(more.rect().bottomLeft()))
        QTest.qWait(30)
        graph_sub = menu.actions()[0].menu()
        menu.setActiveAction(menu.actions()[0])
        QTest.keyClick(menu, Qt.Key.Key_Right)
        QTest.qWait(40)
        self.assertTrue(menu.isVisible() and graph_sub.isVisible())

        self._open(w, "data", sheets["data"])
        self.assertFalse(graph_sub.isVisible())
        self.assertFalse(menu.isVisible())
        self.assertIsNone(self.app.activePopupWidget())
        # No graph-only group (Assi / Adatta / Oggetti e serie) may remain in data's overflow menu.
        data_titles = [a.text() for a in menu.actions()]
        for stale in ("Assi", "Adatta", "Oggetti e serie"):
            self.assertNotIn(stale, data_titles)

        # Open Altro on graph again, then resize toolbar to 1600px while open.
        self._open(w, "graph", sheets["graph"])
        bar.setFixedWidth(715)
        self.app.processEvents()
        menu.popup(more.mapToGlobal(more.rect().bottomLeft()))
        QTest.qWait(30)
        self.assertTrue(menu.isVisible())
        bar.setFixedWidth(1600)
        self.app.processEvents()
        self.assertFalse(menu.isVisible())
        self.assertIsNone(self.app.activePopupWidget())

    def test_thresholds_plus_minus_one_pixel_and_last_command_reachable(self):
        w, sheets = self._build_window(lang="it", mode="light")
        bar = w.toolbar
        more = bar.overflow
        base = {k for _, t, b in GROUPS for k in t + b}

        for kind in ("data", "graph", "layout", "result", "info"):
            self._open(w, kind, sheets[kind])
            controls = {**bar.buttons, **bar.fields}
            self.assertTrue(base <= controls.keys())

            # Find 3 threshold widths where the number of visible groups changes.
            thresholds = []
            prev_count = None
            for width in range(540, 1400, 4):
                bar.setFixedWidth(width)
                count = sum(1 for g in bar.groups if g.widget.isVisibleTo(w))
                if prev_count is not None and count != prev_count:
                    # Refine exact threshold within [width - 4, width].
                    for exact in range(width - 4, width + 1):
                        bar.setFixedWidth(exact)
                        c = sum(1 for g in bar.groups if g.widget.isVisibleTo(w))
                        if c != prev_count:
                            thresholds.append(exact)
                            break
                    if len(thresholds) >= 3:
                        break
                prev_count = count
            self.assertGreaterEqual(len(thresholds), 3, kind)

            probe_widths = [548, 715, 1024, 1280, 1600]
            for t in thresholds[:3]:
                probe_widths.extend((t - 1, t, t + 1))

            for width in probe_widths:
                with self.subTest(kind=kind, width=width):
                    bar.setFixedWidth(width)
                    self.app.processEvents()
                    visible = {k for k, btn in controls.items() if btn.isVisibleTo(w)}
                    shown_groups = [g.name for g in bar.groups if g.widget.isVisibleTo(w)]
                    self.assertEqual(set(shown_groups), set(OVERFLOW_ORDER[len(OVERFLOW_ORDER) - len(shown_groups):]))
                    parents = [a for a in more.menu().actions() if a.isVisible()]
                    self.assertEqual(bool(parents), more.isVisibleTo(w))
                    listed = [a for p in parents for a in p.menu().actions() if a.isVisible()]
                    self.assertEqual(
                        Counter([w.actions[k] for k in visible] + listed),
                        Counter(w.actions[k] for k in controls),
                    )
                    rects = []
                    for item in [controls[k] for k in visible] + ([more] if parents else []):
                        rect = item.rect().translated(item.mapTo(bar, QPoint()))
                        self.assertTrue(bar.rect().contains(rect), f"Clipped at {kind} {width}")
                        self.assertFalse(any(rect.intersects(r) for r in rects), f"Overlap at {kind} {width}")
                        rects.append(rect)
                    for k, (_, items) in SPLIT_BUTTONS.items():
                        if k in visible:
                            actual = [a for a in controls[k].menu().actions() if not a.isSeparator()]
                            self.assertEqual(actual, [w.actions[j] for j in items if j != "|"])

            # Extreme narrow width: even Analysis / last command remains reachable in Altro.
            bar.setFixedWidth(120)
            self.app.processEvents()
            self.assertTrue(more.isVisibleTo(w))
            all_overflow_actions = [a for p in more.menu().actions() for a in p.menu().actions()]
            self.assertIn(w.actions["analyze"], all_overflow_actions)

    def test_repeated_resizes_keep_qmenu_count_constant(self):
        w, sheets = self._build_window(lang="it", mode="light")
        bar = w.toolbar
        self._open(w, "graph", sheets["graph"])
        bar.setFixedWidth(715)
        self.app.processEvents()

        menus_before = len(bar.findChildren(QMenu))
        widths = [548, 715, 1024, 1280, 1600] * 20  # 100 width changes
        for width in widths:
            bar.setFixedWidth(width)
            self.app.processEvents()
        for kind in ("data", "layout", "result", "info", "graph"):
            self._open(w, kind, sheets[kind])
            bar.setFixedWidth(715)
            self.app.processEvents()
        menus_after = len(bar.findChildren(QMenu))
        self.assertEqual(menus_before, menus_after)
        self.assertIsNone(self.app.activePopupWidget())


if __name__ == "__main__":
    unittest.main()
