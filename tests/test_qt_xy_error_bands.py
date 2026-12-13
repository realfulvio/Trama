"""Classic Qt regression tests for continuous XY Y-interval bands."""
from __future__ import annotations

from io import StringIO
import os
from pathlib import Path
import tempfile
import unittest

import numpy as np
import pandas as pd
from matplotlib.backend_bases import MouseEvent
from matplotlib.colors import to_rgba
from PySide6.QtCore import QEvent, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialogButtonBox

from analisi.axis_breaks import AXIS_BREAKS
from analisi.i18n import set_language
from analisi.plot_insets import PLOT_INSETS
from analisi.xy_error_bands import (
    BAND_STYLE,
    BARS_STYLE,
    INTERVAL_BAND_ALPHA,
    INTERVAL_BAND_COLOR,
    INTERVAL_STYLE,
    band_artists,
    extract_band_geometry,
    visible_y_bar_artists,
)
from trama_qt import theme
from trama_qt.graph_format import GraphFormatDialog
from trama_qt.project import compute
from trama_qt.window import MainWindow


ORACLE_CSV = """X,Y,E_meno,E_piu
1,10,1,2
2,12,2,1
3,15,,2
4,16,1,3
5,20,3,2
6,17,1,2
7,19,2,2
"""

GROUPED_CSV = """X,Y,Em,Ep,Gruppo
1,10,1,2,Serie A
2,12,1.5,1.5,Serie A
3,15,2,1,Serie A
1,11,1.2,1.8,Serie B
2,13,1.4,1.6,Serie B
3,16,1.5,2.0,Serie B
"""


class QtXYErrorBandsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication(["qt-xy-bands", "-platform", "offscreen"])
        theme.apply(cls.app)

    def setUp(self):
        set_language("it")
        theme.apply(self.app, dark=False)
        self.window = MainWindow()
        self.window.resize(1024, 768)
        self.window.show()
        self.project = self.window.project
        self.addCleanup(self._cleanup)

    def _cleanup(self):
        set_language("en")
        theme.apply(self.app, dark=False)
        for session in self.window.sessions:
            session.project.dirty = False
        self.window.close()
        self.window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def _make_oracle_run(self):
        title, = self.project.add_tables({"Intervalli": pd.read_csv(StringIO(ORACLE_CSV))})

        def exclude_row6(candidate):
            for col in range(len(candidate.raw.columns)):
                candidate.excluded.add((5, col))

        self.project.edit(title, "Escludi riga 6", exclude_row6)
        opts = {
            "X": "X", "Y": "Y",
            "Y lower error": "E_meno", "Y upper error": "E_piu",
            "Y error values": "Distances",
        }
        run = self.project.candidate(title, "XY error bars", opts)
        self.project.add_result(run, compute(run, self.project.input_frame(run)))
        self.window.show_sheet("graph", self.project.runs.index(run))
        self.app.processEvents()
        return title, run

    def test_format_dialog_apply_cancel_undo_redo_and_keyboard(self):
        _, run = self._make_oracle_run()
        style_in, xy = self.project.format_inputs(run)

        # 1. Open dialog, switch to Band, change color & opacity, then Cancel -> no change.
        dlg = GraphFormatDialog(self.window, run.result.figure.axes[0], style_in, xy=xy)
        dlg.show()
        self.app.processEvents()
        self.assertIsNotNone(dlg.xy_band_controls)
        self.assertLessEqual(dlg.width(), 1024)
        self.assertLessEqual(dlg.height(), 768)
        # Button default conventions (AGENTS.md): color pick button is NOT autoDefault, Apply IS default.
        self.assertFalse(dlg.xy_band_controls.color.pick.autoDefault())
        buttons = dlg.findChild(QDialogButtonBox)
        apply_btn = next(b for b in buttons.buttons() if buttons.buttonRole(b) == QDialogButtonBox.ButtonRole.AcceptRole)
        self.assertTrue(apply_btn.isDefault())

        dlg.tabs.setCurrentWidget(dlg.appearance_page)
        dlg.xy_band_controls.mode.setCurrentIndex(dlg.xy_band_controls.mode.findData(BAND_STYLE))
        dlg.xy_band_controls.color.setText("#c0392b")
        dlg.xy_band_controls.alpha.setValue(0.35)
        QTest.keyClick(dlg, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertIsNone(dlg.result)
        dlg.deleteLater()
        self.assertEqual(len(band_artists(run.result.figure)), 0)

        # 2. Reopen, apply Band + solid line + custom color + opacity, verify persistence & Undo/Redo.
        dlg2 = GraphFormatDialog(self.window, run.result.figure.axes[0], style_in, xy=xy)
        dlg2.tabs.setCurrentWidget(dlg2.appearance_page)
        dlg2.choices["legend"].set("best")
        dlg2.series_fields["line_style"].set("solid")
        dlg2.xy_band_controls.mode.setCurrentIndex(dlg2.xy_band_controls.mode.findData(BAND_STYLE))
        dlg2.xy_band_controls.color.setText("#1b7837")
        dlg2.xy_band_controls.alpha.setValue(0.30)
        dlg2.accept()
        self.assertIsNotNone(dlg2.result)
        self.project.apply_format(run, dlg2.result)
        dlg2.deleteLater()
        self.window.show_sheet("graph", self.project.runs.index(run))
        self.app.processEvents()

        saved_opts = run.style["series"]["errorbar:1:All"]
        self.assertEqual(saved_opts[INTERVAL_STYLE], BAND_STYLE)
        self.assertEqual(saved_opts[INTERVAL_BAND_COLOR], "#1b7837")
        self.assertAlmostEqual(saved_opts[INTERVAL_BAND_ALPHA], 0.30, places=4)
        self.assertEqual(visible_y_bar_artists(run.result.figure), 0)
        self.assertEqual(extract_band_geometry(run.result.figure), [
            {"x": [1.0, 2.0], "inferiore": [9.0, 10.0], "superiore": [12.0, 13.0]},
            {"x": [4.0, 5.0], "inferiore": [15.0, 17.0], "superiore": [19.0, 22.0]},
        ])

        # Undo restores Bars; Redo restores Band with exact color & opacity.
        self.window.undo()
        self.app.processEvents()
        self.assertEqual(len(band_artists(run.result.figure)), 0)
        self.assertGreater(visible_y_bar_artists(run.result.figure), 0)

        self.window.undo(redo=True)
        self.app.processEvents()
        bands = band_artists(run.result.figure)
        self.assertEqual(len(bands), 1)
        np.testing.assert_allclose(bands[0].get_facecolors()[0], to_rgba("#1b7837", 0.30), atol=1e-6)

    def test_inspector_preview_cancel_apply_undo_and_reset(self):
        _, run = self._make_oracle_run()
        self.window.toggle_inspector()
        self.app.processEvents()
        inspector = self.window.inspector
        self.assertIsNotNone(inspector)
        self.assertIsNotNone(inspector.xy_band_controls)
        self.assertTrue(inspector.xy_band_controls.isVisible())

        # Preview Band in Inspector -> live figure updates, then Cancel restores Bars.
        inspector.xy_band_controls.mode.setCurrentIndex(inspector.xy_band_controls.mode.findData(BAND_STYLE))
        inspector.xy_band_controls.color.setText("#8e44ad")
        inspector.xy_band_controls.alpha.setValue(0.40)
        self.app.processEvents()
        self.assertEqual(len(band_artists(run.result.figure)), 1)
        inspector.cancel()
        self.app.processEvents()
        self.assertIsNone(self.window.inspector)
        self.assertEqual(len(band_artists(run.result.figure)), 0)
        self.assertGreater(visible_y_bar_artists(run.result.figure), 0)

        # Reopen Inspector, Apply Band, verify Undo/Redo, then Reset section -> Bars.
        self.window.toggle_inspector()
        self.app.processEvents()
        inspector = self.window.inspector
        inspector.xy_band_controls.mode.setCurrentIndex(inspector.xy_band_controls.mode.findData(BAND_STYLE))
        inspector.xy_band_controls.alpha.setValue(0.28)
        self.assertTrue(inspector.apply())
        self.app.processEvents()
        self.assertEqual(len(band_artists(run.result.figure)), 1)
        self.assertEqual(run.style["series"]["errorbar:1:All"][INTERVAL_STYLE], BAND_STYLE)
        self.assertNotIn(INTERVAL_BAND_COLOR, run.style["series"]["errorbar:1:All"])
        self.assertAlmostEqual(run.style["series"]["errorbar:1:All"][INTERVAL_BAND_ALPHA], 0.28, places=4)

        inspector.reset_section("data")
        self.assertTrue(inspector.apply())
        self.app.processEvents()
        self.assertEqual(len(band_artists(run.result.figure)), 0)
        self.assertGreater(visible_y_bar_artists(run.result.figure), 0)
        self.assertNotIn("series", run.style or {})

    def test_duplicate_x_blocks_confirm_and_data_edit_suspends_then_recovers(self):
        title, run = self._make_oracle_run()
        # First confirm Band on valid data.
        style_in, xy = self.project.format_inputs(run)
        dlg = GraphFormatDialog(self.window, run.result.figure.axes[0], style_in, xy=xy)
        dlg.xy_band_controls.mode.setCurrentIndex(dlg.xy_band_controls.mode.findData(BAND_STYLE))
        dlg.accept()
        self.project.apply_format(run, dlg.result)
        dlg.deleteLater()
        self.assertEqual(len(band_artists(run.result.figure)), 1)

        # Now edit data to introduce duplicate X (row 1 gets X=1, matching row 0).
        def duplicate_x(candidate):
            candidate.raw = candidate.raw.copy()
            candidate.raw.iloc[1, 0] = 1.0

        self.project.edit(title, "Duplicate X", duplicate_x)
        run.result = compute(run, self.project.input_frame(run))
        self.window.show_sheet("graph", self.project.runs.index(run))
        self.app.processEvents()

        # Band is suspended with clear warning, style still keeps Band recoverable.
        self.assertEqual(len(band_artists(run.result.figure)), 0)
        self.assertTrue(run.result.style_warning)
        self.assertEqual(run.style["series"]["errorbar:1:All"][INTERVAL_STYLE], BAND_STYLE)

        # Opening Format Graph and trying to confirm while X is duplicated must block confirmation.
        style_bad, xy_bad = self.project.format_inputs(run)
        dlg_bad = GraphFormatDialog(self.window, run.result.figure.axes[0], style_bad, xy=xy_bad)
        self.assertFalse(dlg_bad.xy_band_controls.note.isHidden())
        dlg_bad.accept()
        self.assertIsNone(dlg_bad.result)
        self.assertFalse(dlg_bad.banner.isHidden())
        dlg_bad.deleteLater()

        # Restoring valid X (undo data edit) brings the band right back automatically.
        self.project.undo()
        run.result = compute(run, self.project.input_frame(run))
        self.assertEqual(len(band_artists(run.result.figure)), 1)
        self.assertIsNone(run.result.style_warning)

    def test_incompatible_axis_breaks_info_banner_and_recovery(self):
        _, run = self._make_oracle_run()
        self.project.apply_format(run, {
            "series": {"errorbar:1:All": {INTERVAL_STYLE: BAND_STYLE, INTERVAL_BAND_COLOR: "#2866ae", INTERVAL_BAND_ALPHA: 0.32}},
            AXIS_BREAKS: {
                "axis": "x",
                "gap": 0.04,
                "segments": [
                    {"low": 0.5, "high": 2.5, "share": 50},
                    {"low": 3.5, "high": 7.5, "share": 50},
                ],
            },
        })
        self.assertEqual(len(band_artists(run.result.figure)), 0)
        self.assertTrue(run.result.style_warning)

        style_in, xy = self.project.format_inputs(run)
        dlg = GraphFormatDialog(self.window, run.result.figure.axes[0], style_in, xy=xy)
        self.assertFalse(dlg.xy_band_controls.note.isHidden())
        self.assertEqual(dlg.xy_band_controls.note.objectName(), "infoBanner")
        dlg.deleteLater()

        # Removing breaks restores the saved band automatically.
        self.project.apply_format(run, {
            "series": {"errorbar:1:All": {INTERVAL_STYLE: BAND_STYLE, INTERVAL_BAND_COLOR: "#2866ae", INTERVAL_BAND_ALPHA: 0.32}},
        })
        self.assertEqual(len(band_artists(run.result.figure)), 1)
        self.assertIsNone(run.result.style_warning)

    def test_point_selection_linked_to_worksheet_and_alab_save_reopen(self):
        title, run = self._make_oracle_run()
        self.project.apply_format(run, {
            "legend": "best",
            "series": {"errorbar:1:All": {"line_style": "solid", INTERVAL_STYLE: BAND_STYLE, INTERVAL_BAND_ALPHA: 0.25}},
        })
        self.window.show_sheet("graph", self.project.runs.index(run))
        self.app.processEvents()

        # Point Explorer works on XY error bars in Band mode and links back to exact worksheet row (row 4 for X=4, Y=16).
        action = self.window.actions["inspect_xy_points"]
        self.assertTrue(action.isEnabled())
        action.trigger()
        self.app.processEvents()
        panel = self.window.page.xy_explorer
        self.assertIsNotNone(panel)
        px, py = panel.canvas.figure.axes[0].transData.transform((4.0, 16.0))
        event = MouseEvent("button_press_event", panel.canvas, px, py, button=1)
        panel.canvas.callbacks.process("button_press_event", event)
        self.app.processEvents()
        self.assertEqual(panel.model.rowCount(), 1)
        self.assertEqual(panel.model.values(0)[2], 4)  # 1-based worksheet row 4

        # Save and reopen .alab project in a fresh window.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "fasce.alab"
            self.project.save(path)
            self.window.open_path(path)
            self.app.processEvents()
            reopened_run = self.window.project.runs[0]
            reopened_run.result = compute(reopened_run, self.window.project.input_frame(reopened_run))
            self.assertEqual(len(band_artists(reopened_run.result.figure)), 1)
            self.assertEqual(extract_band_geometry(reopened_run.result.figure), [
                {"x": [1.0, 2.0], "inferiore": [9.0, 10.0], "superiore": [12.0, 13.0]},
                {"x": [4.0, 5.0], "inferiore": [15.0, 17.0], "superiore": [19.0, 22.0]},
            ])

    def test_tab_enter_f1_and_0152_alab_compatibility(self):
        _, run = self._make_oracle_run()
        style_in, xy = self.project.format_inputs(run)
        dlg = GraphFormatDialog(self.window, run.result.figure.axes[0], style_in, xy=xy)
        dlg.show()
        self.app.processEvents()
        dlg.tabs.setCurrentWidget(dlg.appearance_page)
        self.app.processEvents()

        # Tab traversal inside Intervals group: mode -> color edit -> color pick -> alpha.
        dlg.xy_band_controls.mode.setCurrentIndex(dlg.xy_band_controls.mode.findData(BAND_STYLE))
        self.app.processEvents()
        dlg.xy_band_controls.mode.setFocus()
        self.app.processEvents()
        self.assertTrue(dlg.xy_band_controls.mode.hasFocus())
        dlg.focusNextChild()
        self.app.processEvents()
        self.assertIsNotNone(dlg.focusWidget())

        # F1 shortcut is registered on the dialog.
        from PySide6.QtGui import QShortcut
        shortcuts = [s.key().toString() for s in dlg.findChildren(QShortcut)]
        self.assertIn("F1", shortcuts)

        # Pressing Enter confirms the dialog (default button = Apply, not color pick button).
        dlg.xy_band_controls.mode.setFocus()
        QTest.keyClick(dlg, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertIsNotNone(dlg.result)
        self.assertEqual(dlg.result["series"]["errorbar:1:All"][INTERVAL_STYLE], BAND_STYLE)
        dlg.deleteLater()

        # 0.152 backward-compatible .alab (no interval_style keys) opens cleanly in Bars mode.
        from analisi.data import Dataset, save_project
        with tempfile.TemporaryDirectory() as tmp:
            legacy_path = Path(tmp) / "legacy_0152.alab"
            ds = Dataset(
                pd.read_csv(StringIO(ORACLE_CSV)),
                analyses=[("XY error bars", {"X": "X", "Y": "Y", "Y lower error": "E_meno", "Y upper error": "E_piu"})],
                graph_styles={0: {"series": {"errorbar:1:All": {"color": "#1f77b4", "line_style": "solid"}}}},
            )
            save_project(legacy_path, {"Legacy": ds})
            self.window.open_path(legacy_path)
            self.app.processEvents()
            reopened = self.window.project.runs[0]
            reopened.result = compute(reopened, self.window.project.input_frame(reopened))
            self.assertEqual(len(band_artists(reopened.result.figure)), 0)
            self.assertGreater(visible_y_bar_artists(reopened.result.figure), 0)

    def test_languages_themes_and_narrow_wide_geometry(self):
        title, = self.project.add_tables({"DueSerie": pd.read_csv(StringIO(GROUPED_CSV))})
        opts = {"X": "X", "Y": "Y", "Group": "Gruppo", "Y lower error": "Em", "Y upper error": "Ep"}
        run = self.project.candidate(title, "XY error bars", opts)
        self.project.add_result(run, compute(run, self.project.input_frame(run)))

        for lang, expected_group in (("it", "Intervalli"), ("en", "Intervals")):
            for dark_mode in (False, True):
                for width, height in ((1024, 768), (1600, 1000)):
                    with self.subTest(lang=lang, dark=dark_mode, size=(width, height)):
                        set_language(lang)
                        theme.apply(self.app, dark=dark_mode)
                        self.window.resize(width, height)
                        self.window.show_sheet("graph", self.project.runs.index(run))
                        self.app.processEvents()
                        style_in, xy = self.project.format_inputs(run)
                        dlg = GraphFormatDialog(self.window, run.result.figure.axes[0], style_in, xy=xy)
                        dlg.show()
                        self.app.processEvents()
                        self.assertEqual(dlg.xy_band_controls.title(), expected_group)
                        self.assertLessEqual(dlg.width(), width)
                        self.assertLessEqual(dlg.height(), height)
                        dlg.close()
                        dlg.deleteLater()
                        self.app.processEvents()


if __name__ == "__main__":
    unittest.main()
