"""The grouped data-set tab keeps series identities across preview, cancel and apply."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest

import numpy as np
import pandas as pd
from PySide6.QtCore import QEvent, QTimer, Qt
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QApplication

from xml.etree import ElementTree as ET

from analisi.category_graphs import (
    AS_GRAPH, BARS, GROUPED_BAR_SPACING, GROUPED_SERIES_ORDER, NEW_BLOCK, OVERLAY_PREVIOUS, OVERLAY_SHORTER,
    PERCENT_STACKED, POINTS, SERIES_BOUNDARY_SPACING, SERIES_DIVIDERS, SERIES_PLACEMENT, SIDE_BY_SIDE, STACKED,
    STACK_BY_AXIS, STACK_PREVIOUS, SUPERIMPOSED, category_graph, grouped_graph_metadata,
)
from analisi.i18n import active_language, set_language, tr
from analisi.layout_svg import export_layout_svg
from analisi.presentation import Layout, compose_layout
from trama_qt.graph_format import GraphFormatDialog
from trama_qt.grouped_data_sets import GroupedDataSets
from trama_qt.project import Project, Run
from trama_qt.shortcuts_dialog import ShortcutsDialog

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class GroupedDataSetOrderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.project = Project()
        frame = pd.DataFrame({"A": [2, 4], "B": [4, 8], "C": [8, 16]})
        self.project.add_tables({"Groups": frame})
        self.project.tables["Groups"].table_format = "grouped"
        self.options = {"Variables": list(frame.columns), "Graph style": BARS}
        result = category_graph(frame, self.options, grouped=True)
        self.project.add_result(Run("Grouped graph", "Groups", self.options, result=result), result)

    def open_editor(self):
        run = self.project.runs[0]
        dialog = GraphFormatDialog(None, run.result.figure.axes[0], run.style or {},
                                   grouped=self.project.grouped_format_inputs(run))
        self.addCleanup(dialog.deleteLater)
        self.addCleanup(dialog.close)
        panel = dialog.findChild(GroupedDataSets)
        dialog.tabs.setCurrentWidget(panel)
        return dialog, panel

    def apply(self, dialog):
        dialog.accept()
        self.assertIsNotNone(dialog.result)
        self.project.apply_format(self.project.runs[0], dialog.result,
                                  grouped_update=dialog.grouped_update, grouped_result=dialog.grouped_result)

    def test_move_buttons_preview_and_cancel(self):
        dialog, page = self.open_editor()
        self.assertTrue(page.isAncestorOf(dialog.preview_canvas))
        self.assertEqual(list(page.buttons), ["top", "up", "reverse", "down", "bottom"])
        self.assertFalse(page.buttons["top"].isEnabled())
        for button, expected in (("down", "BAC"), ("bottom", "BCA"), ("up", "BAC"),
                                 ("top", "ABC"), ("reverse", "CBA")):
            page.buttons[button].click()
            self.assertEqual(dialog.grouped_order, list(expected))
            self.assertEqual(dialog.preview_canvas.figure.axes[0]._tramastat_grouped["series_order"], list(expected))
            self.assertEqual(page.list.currentItem().text(), "A")
            self.assertEqual(dialog.series[dialog.selector.currentIndex()].name, "A")
        self.assertFalse(page.buttons["down"].isEnabled())
        dialog.reject()
        self.assertNotIn(GROUPED_SERIES_ORDER, self.project.runs[0].options)

    def test_order_mnemonics_from_the_list_in_both_languages(self):
        self.addCleanup(set_language, active_language())
        for language, letters in (("en", "DBUTR"), ("it", "GFSCI")):
            with self.subTest(language=language):
                set_language(language)
                dialog, page = self.open_editor()
                dialog.show()
                dialog.activateWindow()
                page.list.setFocus()
                self.assertTrue(QTest.qWaitForWindowActive(dialog))
                steps = (("down", "BAC"), ("bottom", "BCA"), ("up", "BAC"), ("top", "ABC"), ("reverse", "CBA"))
                for letter, (command, expected) in zip(letters, steps):
                    clicked = QSignalSpy(page.buttons[command].clicked)
                    key = getattr(Qt.Key, "Key_" + letter)
                    QTest.keyClick(page.list, key, Qt.KeyboardModifier.AltModifier)
                    self.assertTrue(clicked.count() or clicked.wait(1000), f"Alt+{letter} should move the series")
                    self.assertEqual(dialog.grouped_order, list(expected))
                    self.assertEqual(page.list.currentItem().text(), "A")
                dialog.reject()
                self.assertNotIn(GROUPED_SERIES_ORDER, self.project.runs[0].options)

    def test_visibility_undo_reopen_and_restore_original_order(self):
        dialog, page = self.open_editor()
        page.list.setCurrentRow(1)
        page.buttons["top"].click()
        item = page.list.currentItem()
        self.assertEqual(item.text(), "B")
        item.setCheckState(Qt.CheckState.Unchecked)
        self.apply(dialog)
        run = self.project.runs[0]
        self.assertEqual(run.options[GROUPED_SERIES_ORDER], ["B", "A", "C"])
        self.assertIs(run.style["series"]["grouped:1:B"]["visible"], False)
        self.project.undo()
        self.assertNotIn(GROUPED_SERIES_ORDER, self.project.runs[0].options)
        self.project.undo(redo=True)
        with TemporaryDirectory() as tmp:
            file = Path(tmp) / "Order.alab"
            self.project.save(file)
            reopened = Project()
            reopened.load(file)
            self.project = reopened
            run = reopened.runs[0]
            self.assertEqual(run.options[GROUPED_SERIES_ORDER], ["B", "A", "C"])
            self.assertIs(run.style["series"]["grouped:1:B"]["visible"], False)
            if run.result is None:
                run.result = category_graph(reopened.input_frame(run), run.options, grouped=True)
            dialog, page = self.open_editor()
            self.assertEqual(page.list.item(0).text(), "B")
            self.assertEqual(page.list.item(0).checkState(), Qt.CheckState.Unchecked)
            page.list.setCurrentRow(0)
            page.buttons["down"].click()
            self.apply(dialog)
            self.assertNotIn(GROUPED_SERIES_ORDER, run.options)

    def _preview_divider_coords(self, dialog):
        axes = dialog.preview_canvas.figure.axes[0]
        return sorted(
            round(float(seg[0, 0]), 10)
            for col in axes.collections if getattr(col, "_tramastat_grouped_divider", False)
            for seg in col.get_segments()
        )

    def test_boundary_controls_en_it_preview_cancel_apply_undo_redo_reset_and_reopen(self):
        self.addCleanup(set_language, active_language())
        run = self.project.runs[0]
        for lang, heading in (("en", "Distance from previous data set"), ("it", "Distanza dalla serie precedente")):
            with self.subTest(lang=lang):
                set_language(lang)
                dialog, page = self.open_editor()
                page.list.setCurrentRow(0)
                self.assertTrue(page.boundary_note.isVisibleTo(page) or bool(page.boundary_note.text()))
                self.assertIn(tr("grouped.boundary.reason_first"), page.boundary_note.text())
                self.assertFalse(page.spacing_custom.isEnabled())
                page.list.setCurrentRow(2)
                self.assertEqual(page.boundary_note.text(), "")
                self.assertTrue(page.spacing_custom.isEnabled())
                self.assertEqual(page.boundary_group.title(), heading)
                dialog.reject()

        # Preview edits and Cancel discards
        dialog, page = self.open_editor()
        page.list.setCurrentRow(2)
        base_c = grouped_graph_metadata(dialog.preview_canvas.figure.axes[0])["handles"]["C"].patches[0].get_x()
        page.spacing_custom.click()
        page.spacing_percent.setValue(200.0)
        page.divider_enabled.click()
        page.divider_color.setText("#28608f")
        page.divider_width.setText("2")
        page.divider_style.setCurrentIndex(page.divider_style.findData("dotted"))
        page._apply_boundary_preview()
        preview_ax = dialog.preview_canvas.figure.axes[0]
        self.assertGreater(grouped_graph_metadata(preview_ax)["handles"]["C"].patches[0].get_x(), base_c)
        self.assertEqual(len(self._preview_divider_coords(dialog)), 2)
        self.assertEqual([t.get_text() for t in preview_ax.get_legend().get_texts()], ["A", "B", "C"])
        dialog.reject()
        self.assertNotIn(SERIES_BOUNDARY_SPACING, run.options)
        self.assertNotIn(SERIES_DIVIDERS, run.style or {})

        # Apply in one undoable step, Undo/Redo, .alab save/reopen, Reset
        dialog, page = self.open_editor()
        page.list.setCurrentRow(2)
        page.spacing_custom.click()
        page.spacing_percent.setValue(200.0)
        page.divider_enabled.click()
        page.divider_color.setText("#28608f")
        page.divider_width.setText("2")
        page.divider_style.setCurrentIndex(page.divider_style.findData("dotted"))
        history_before = self.project.history.position
        self.apply(dialog)
        self.assertEqual(self.project.history.position, history_before + 1)
        self.assertEqual(run.options[SERIES_BOUNDARY_SPACING], {"C": 200.0})
        self.assertEqual(run.style[SERIES_DIVIDERS], {"C": {"color": "#28608f", "width": 2.0, "line_style": "dotted"}})

        self.project.undo()
        self.assertNotIn(SERIES_BOUNDARY_SPACING, run.options)
        self.assertNotIn(SERIES_DIVIDERS, run.style or {})
        self.project.undo(redo=True)
        self.assertEqual(run.options[SERIES_BOUNDARY_SPACING], {"C": 200.0})
        self.assertEqual(run.style[SERIES_DIVIDERS]["C"]["line_style"], "dotted")

        with TemporaryDirectory() as tmp:
            file = Path(tmp) / "Boundary.alab"
            self.project.save(file)
            reopened = Project()
            reopened.load(file)
            self.project = reopened
            run = reopened.runs[0]
            if run.result is None:
                run.result = category_graph(reopened.input_frame(run), run.options, grouped=True)
            dialog, page = self.open_editor()
            page.list.setCurrentRow(2)
            self.assertTrue(page.spacing_custom.isChecked())
            self.assertEqual(page.spacing_percent.value(), 200.0)
            self.assertTrue(page.divider_enabled.isChecked())
            self.assertEqual(page.divider_color.text(), "#28608f")
            self.assertEqual(float(page.divider_width.text().replace(",", ".")), 2.0)
            self.assertEqual(page.divider_style.currentData(), "dotted")
            dialog.reset()
            self.assertIsNotNone(dialog.result)
            self.project.apply_format(run, dialog.result,
                                      grouped_update=dialog.grouped_update, grouped_result=dialog.grouped_result)
            self.assertNotIn(SERIES_BOUNDARY_SPACING, run.options)
            self.assertNotIn(SERIES_DIVIDERS, run.style or {})

    def test_boundary_preserves_values_across_reordering_and_all_disabled_states(self):
        dialog, page = self.open_editor()
        page.list.setCurrentRow(2)
        page.spacing_custom.click()
        page.spacing_percent.setValue(250.0)
        page.divider_enabled.click()
        page.divider_color.setText("#d1495b")
        page.divider_width.setText("3")
        page.divider_style.setCurrentIndex(page.divider_style.findData("solid"))
        self.apply(dialog)

        # Move C to first position -> disabled, value preserved across apply & move back
        dialog, page = self.open_editor()
        page.list.setCurrentRow(2)
        page.buttons["top"].click()
        self.assertEqual(page.boundary_disable_reason("C"), "first")
        self.assertFalse(page.spacing_custom.isEnabled())
        self.assertFalse(page.divider_enabled.isEnabled())
        self.assertFalse(page.divider_color.isEnabled())
        self.apply(dialog)
        run = self.project.runs[0]
        self.assertEqual(run.options[SERIES_BOUNDARY_SPACING], {"C": 250.0})
        self.assertEqual(run.style[SERIES_DIVIDERS]["C"]["color"], "#d1495b")

        dialog, page = self.open_editor()
        page.list.setCurrentRow(0)
        page.buttons["bottom"].click()
        self.assertIsNone(page.boundary_disable_reason("C"))
        self.assertTrue(page.spacing_custom.isChecked())
        self.assertEqual(page.spacing_percent.value(), 250.0)
        self.assertTrue(page.divider_enabled.isChecked())
        self.assertEqual(page.divider_color.text(), "#d1495b")
        self.assertEqual(float(page.divider_width.text().replace(",", ".")), 3.0)
        self.assertEqual(page.divider_style.currentData(), "solid")

        # Check all remaining disable reasons in-place without losing saved values
        for mode, expected_reason in (
            (NEW_BLOCK, "block"),
            (OVERLAY_PREVIOUS, "shared"),
            (STACK_PREVIOUS, "shared"),
            (OVERLAY_SHORTER, "shared"),
            (STACK_BY_AXIS, "shared"),
        ):
            dialog.grouped_placement_map["C"] = mode
            page.refresh_boundary()
            self.assertEqual(page.boundary_disable_reason("C"), expected_reason)
            self.assertFalse(page.spacing_custom.isEnabled())
            self.assertTrue(page.boundary_note.text())

        dialog.grouped_placement_map["C"] = AS_GRAPH
        dialog._grouped_layout = SUPERIMPOSED
        page.refresh_boundary()
        self.assertEqual(page.boundary_disable_reason("C"), "shared")

        dialog._grouped_layout = "Interleaved"
        dialog._grouped_stacked = True
        page.refresh_boundary()
        self.assertEqual(page.boundary_disable_reason("C"), "stacked")

        dialog._grouped_stacked = False
        dialog._grouped_global_style = POINTS
        page.refresh_boundary()
        self.assertEqual(page.boundary_disable_reason("C"), "not_bars")

        dialog._grouped_global_style = BARS
        page.refresh_boundary()
        self.assertIsNone(page.boundary_disable_reason("C"))
        self.assertEqual(page.spacing_percent.value(), 250.0)
        self.assertTrue(page.divider_enabled.isChecked())
        dialog.reject()

    def test_boundary_validation_focus_keyboard_shortcuts_linked_layout_and_cell_edit(self):
        from trama_qt.window import MainWindow

        # Invalid color focuses divider_color without closing
        dialog, page = self.open_editor()
        dialog.show()
        page.list.setCurrentRow(2)
        page.divider_enabled.click()
        page.divider_color.setText("not-a-color")
        dialog.tabs.setCurrentIndex(0)
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertTrue(dialog.banner.text())
        self.assertIs(dialog.tabs.currentWidget(), page)
        self.assertIs(dialog.focusWidget(), page.divider_color)
        dialog.reject()

        # End-to-end MainWindow: F1, Tab, Enter, linked Layout, cell edit and exclusion recalculation
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            csv_path = folder / "dati.csv"
            pd.DataFrame({"Visita": ["Prima", "Dopo"], "A": [2., 3.], "B": [4., np.nan], "C": [8., 9.]}).to_csv(
                csv_path, index=False
            )
            window = MainWindow()
            self.addCleanup(lambda: (
                setattr(window.project, "dirty", False),
                window.close(),
                window.deleteLater(),
                self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete),
                self.app.processEvents(),
            ))
            window.show()
            window.open_path(csv_path)
            title = next(iter(window.project.tables))
            window.project.tables[title].table_format = "grouped"
            unit_spacing = {"adjacent": 25., "groups": 100., "empty": 0., "leading": 0., "trailing": 0.}
            opts = {"Variables": ["A", "B", "C"], "Row titles": "Visita", "Graph style": BARS,
                    GROUPED_BAR_SPACING: unit_spacing}
            cand = window.project.candidate(title, "Grouped graph", opts)
            res = category_graph(window.project.tables[title].frame(mask_excluded=True), opts, grouped=True)
            index, _ = window.project.add_result(cand, res)
            window.show_sheet("graph", index)
            self.app.processEvents()
            run = window.project.runs[index]
            dialog = GraphFormatDialog(window, run.result.figure.axes[0], run.style or {},
                                       grouped=window.project.grouped_format_inputs(run))
            dialog.show()
            dialog.activateWindow()
            self.assertTrue(QTest.qWaitForWindowActive(dialog))
            page = dialog.findChild(GroupedDataSets)
            dialog.tabs.setCurrentWidget(page)
            page.list.setCurrentRow(2)
            for button in (*page.buttons.values(), page.divider_color_button):
                self.assertFalse(button.autoDefault())

            seen_shortcuts = []
            def close_help():
                help_dialog = self.app.activeModalWidget()
                seen_shortcuts.append(isinstance(help_dialog, ShortcutsDialog))
                if isinstance(help_dialog, ShortcutsDialog):
                    help_dialog.reject()
            QTimer.singleShot(50, close_help)
            QTest.keyClick(dialog, Qt.Key.Key_F1)
            end = time.monotonic() + 2.0
            while not seen_shortcuts and time.monotonic() < end:
                self.app.processEvents()
                time.sleep(0.01)
            self.assertEqual(seen_shortcuts, [True])

            page.spacing_custom.click()
            page.spacing_percent.setValue(200.0)
            page.divider_enabled.click()
            page.divider_color.setText("#28608f")
            page.divider_color.setFocus()
            QTest.keyClick(page.divider_color, Qt.Key.Key_Tab)
            self.assertIs(dialog.focusWidget(), page.divider_color_button)
            QTest.keyClick(page.divider_color, Qt.Key.Key_Return)
            self.assertIsNotNone(dialog.result)
            window.project.apply_format(run, dialog.result,
                                        grouped_update=dialog.grouped_update, grouped_result=dialog.grouped_result)

            # Linked layout renders divider in vector SVG export and raster compose_layout
            layout = Layout("Comparison", 1, [run.reference])
            window.project.put_layout(layout)
            figs = window.project.layout_figures(layout)
            composed = compose_layout(layout.name, layout.columns, figs)
            self.assertEqual(len(composed.axes), 1)
            layout_svg = folder / "layout.svg"
            export_layout_svg(layout.name, layout.columns, figs, layout_svg,
                              {"format": "svg", "width_mm": 160., "svg_text": "text"})
            layout_ids = [el.get("id", "") for el in ET.fromstring(layout_svg.read_bytes()).iter() if el.get("id")]
            self.assertTrue(any("trama-series-divider" in item for item in layout_ids))

            def wait_jobs():
                deadline = time.monotonic() + 10.0
                while time.monotonic() < deadline:
                    self.app.processEvents()
                    if window.job is None:
                        time.sleep(0.05)
                        self.app.processEvents()
                        if window.job is None:
                            break
                    else:
                        time.sleep(0.02)
                self.assertIsNone(window.job)

            # Edit worksheet cell (Dopo, B) -> 5.0 adds second divider; excluding reverts to one
            window.show_sheet("data", run.title)
            self.app.processEvents()
            model = window.sheet.model()
            b_col = window.project.tables[run.title].raw.columns.get_loc("B")
            self.assertTrue(model.setData(model.index(1, b_col), "5"))
            wait_jobs()
            divs_after_edit = sorted(
                round(float(seg[0, 0]), 10)
                for col in run.result.figure.axes[0].collections if getattr(col, "_tramastat_grouped_divider", False)
                for seg in col.get_segments()
            )
            self.assertEqual(divs_after_edit, [2.5, 7.5])

            window.sheet.setCurrentIndex(model.index(1, b_col))
            window.toggle_exclusion()
            wait_jobs()
            divs_after_exclude = sorted(
                round(float(seg[0, 0]), 10)
                for col in run.result.figure.axes[0].collections if getattr(col, "_tramastat_grouped_divider", False)
                for seg in col.get_segments()
            )
            self.assertEqual(divs_after_exclude, [2.5])
