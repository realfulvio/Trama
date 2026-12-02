import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from PySide6.QtCore import QRect, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialogButtonBox

from analisi.category_graphs import (
    BARS,
    HORIZONTAL_BARS,
    INTERLEAVED,
    LINE_SYMBOLS,
    PERCENT_STACKED,
    POINTS,
    RANGE,
    RIGHT_SIDE,
    SERIES_SIDE,
    STACKED,
    SYMBOLS,
    category_graph,
)
from analisi.data import Dataset
from analisi.figure_export import export_figure
from analisi.i18n import active_language, set_language, tr
from analisi.observation_labels import DEFAULT_LIMIT, LABELS, MAX_LIMIT, ROW_TITLE, label_layers, label_texts
from analisi.presentation import Layout, apply_style
from trama_qt import theme
from trama_qt.graph_format import GraphFormatDialog
from trama_qt.inspector import GraphInspector
from trama_qt.project import Project

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def _serie_dataset():
    raw = pd.DataFrame({
        "Row title": ["Ingresso", "R$2", "Duplicata", "Duplicata", "", "Dose $5", "Caffè α"],
        "A [1]": [2.0, 6.0, -3.0, 4.0, 8.0, 4.0, -4.0],
        "A [2]": [4.0, 8.0, -1.0, 6.0, 12.0, 8.0, -6.0],
        "B [1]": [10.0, np.nan, 2.0, -6.0, 1.0, -3.0, -4.0],
        "B [2]": [14.0, np.nan, 4.0, -2.0, 5.0, -5.0, -8.0],
    })
    return Dataset(raw=raw, table_format="grouped")


def _options(layout=INTERLEAVED, style=BARS):
    return {
        "Variables": ["A [1]", "A [2]", "B [1]", "B [2]"],
        "Graph style": style,
        "Placement of groups": layout,
    }


class GroupedRowLabelsQtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.addCleanup(set_language, active_language())
        set_language("en")

    def _open_dialog(self, dataset=None, options=None, style=None):
        ds = dataset or _serie_dataset()
        opts = options or _options()
        frame = ds.frame(mask_excluded=True)
        res = category_graph(frame, opts, grouped=True)
        if style:
            apply_style(res.figure, style)
        dialog = GraphFormatDialog(
            None, res.figure.axes[0], style or {},
            grouped={"frame": frame, "options": opts},
        )
        self.addCleanup(dialog.deleteLater)
        self.addCleanup(dialog.close)
        return dialog, res, opts

    def test_appearance_options_defaults_translations_themes_and_keyboard(self):
        dialog, _, _ = self._open_dialog()
        dialog.show()
        self.assertFalse(dialog.grouped_row_labels.isChecked())
        self.assertTrue(dialog.grouped_row_labels.isEnabled())
        self.assertEqual(dialog.grouped_row_labels.text(), "Label each point with its row title")
        self.assertEqual(dialog.grouped_row_label_color.placeholderText(), "Auto")
        self.assertEqual(dialog.grouped_row_label_limit.placeholderText(), str(DEFAULT_LIMIT))
        self.assertFalse(dialog.grouped_row_label_color.isEnabled())
        self.assertFalse(dialog.grouped_row_label_limit.isEnabled())
        self.assertFalse(dialog.grouped_row_label_color.button.autoDefault())
        # Wide desktops can use a larger preview. Request the compact viewport explicitly.
        screen = dialog.screen().availableGeometry()
        self.assertLessEqual(dialog.width(), screen.width())
        self.assertLessEqual(dialog.height(), screen.height())
        dialog.resize(min(dialog.width(), 992), min(dialog.height(), 690))
        self.app.processEvents()
        self.assertLessEqual(dialog.frameGeometry().width(), 1024)
        self.assertLessEqual(dialog.frameGeometry().height(), 768)

        # Visual focus chain (focusable widgets) walks visible -> row title -> color -> pick -> limit.
        dialog.grouped_row_labels.setChecked(True)
        chain = []
        w = dialog.series_fields["visible"]
        for _ in range(16):
            w = w.nextInFocusChain()
            if w.focusPolicy() != Qt.FocusPolicy.NoFocus and w.isEnabled():
                chain.append(w)
            if w is dialog.grouped_row_label_limit:
                break
        self.assertEqual(
            chain,
            [dialog.grouped_row_labels, dialog.grouped_row_label_color,
             dialog.grouped_row_label_color.button, dialog.grouped_row_label_limit],
        )
        # Keyboard Space, Enter, and Esc work cleanly; F1 wires parent.show_shortcuts.
        called = []
        host = type("Host", (), {"show_shortcuts": lambda self_: called.append("f1")})()
        parent = type("Parent", (), {"show_shortcuts": lambda: called.append("f1")})()
        _ = host
        dialog.grouped_row_labels.setChecked(False)
        dialog.grouped_row_labels.setFocus()
        QTest.keyClick(dialog.grouped_row_labels, Qt.Key.Key_Space)
        self.assertTrue(dialog.grouped_row_labels.isChecked())
        QTest.keyClick(dialog, Qt.Key.Key_Escape)
        self.assertIsNone(dialog.result)

        ds = _serie_dataset()
        opts = _options()
        frame = ds.frame(mask_excluded=True)
        res = category_graph(frame, opts, grouped=True)
        from PySide6.QtWidgets import QWidget
        pwidget = QWidget()
        pwidget.show_shortcuts = lambda: called.append("f1")
        self.addCleanup(pwidget.deleteLater)
        dlg_kb = GraphFormatDialog(pwidget, res.figure.axes[0], {}, grouped={"frame": frame, "options": opts})
        self.addCleanup(dlg_kb.deleteLater)
        dlg_kb.show()
        dlg_kb.activateWindow()
        self.assertTrue(QTest.qWaitForWindowActive(dlg_kb))
        dlg_kb.activateWindow()
        self.app.processEvents()
        dlg_kb.grouped_row_labels.setFocus()
        self.app.processEvents()
        QTest.keyClick(dlg_kb.grouped_row_labels, Qt.Key.Key_F1)
        self.assertEqual(called, ["f1"])
        QTest.keyClick(dlg_kb.grouped_row_labels, Qt.Key.Key_Space)
        QTest.keyClick(dlg_kb.grouped_row_labels, Qt.Key.Key_Return)
        self.assertIsNotNone(dlg_kb.result)
        self.assertEqual(dlg_kb.result[LABELS][0]["series"], "grouped:1:A")

        # Right Y axis with separate Log scale + Center and interval / Line and symbols in dialog.
        dlg_r, _, _ = self._open_dialog(
            dataset=Dataset(raw=pd.DataFrame({"Row title": ["R1", "R2"], "A": [1.0, 2.0], "B": [10.0, 100.0]}),
                            table_format="grouped"),
            options={"Variables": ["A", "B"], "Graph style": BARS},
        )
        dlg_r.selector.setCurrentIndex(1)
        dlg_r.grouped_draw.set(LINE_SYMBOLS)
        dlg_r.grouped_side.set(RIGHT_SIDE)
        dlg_r.right["scale"].set("Log")
        dlg_r.grouped_row_labels.setChecked(True)
        self.assertTrue(dlg_r.preview())
        r_layer = label_layers(dlg_r.preview_canvas.figure)[0]
        self.assertIs(r_layer._data, dlg_r.preview_canvas.figure.axes[1].transData)
        self.assertEqual([t.get_text() for t in r_layer.texts], ["R1", "R2"])

        # Italian translations
        set_language("it")
        dialog_it, _, _ = self._open_dialog()
        self.assertEqual(dialog_it.grouped_row_labels.text(), "Etichetta ogni punto con il titolo di riga")

        # Dark and light themes both keep auto text readable
        set_language("en")
        prev_mode = theme.saved_mode()
        self.addCleanup(lambda: (theme.set_mode(prev_mode, self.app), theme.apply(self.app)))
        for mode in ("dark", "light"):
            theme.set_mode(mode, self.app)
            theme.apply(self.app)
            dlg, _, _ = self._open_dialog()
            dlg.selector.setCurrentIndex(1)
            dlg.grouped_row_labels.setChecked(True)
            self.assertTrue(dlg.preview())
            layer = label_layers(dlg.preview_canvas.figure)[0]
            self.assertGreater(len(layer.texts), 0)
        theme.set_mode("light", self.app)
        theme.apply(self.app)

    def test_selected_series_only_preview_repeat_cancel_apply_and_reset(self):
        dialog, _, _ = self._open_dialog()
        dialog.show()
        # Activate ONLY on series B (index 1).
        dialog.selector.setCurrentIndex(1)
        dialog.grouped_row_labels.setChecked(True)
        dialog.grouped_row_label_color.setText("#2866ae")
        dialog.grouped_row_label_limit.setText("4")
        # Repeated previews must never duplicate label layers.
        for _ in range(3):
            self.assertTrue(dialog.preview())
        layers = label_layers(dialog.preview_canvas.figure)
        self.assertEqual(len(layers), 1)
        self.assertEqual(layers[0].series_key, "grouped:1:B")
        self.assertEqual(len(layers[0].texts), 4)
        self.assertTrue(dialog.grouped_row_label_note.isVisible())
        self.assertIn("1", dialog.grouped_row_label_note.text())

        # Switching back to series A keeps A unchecked and isolated.
        dialog.selector.setCurrentIndex(0)
        self.assertFalse(dialog.grouped_row_labels.isChecked())
        # Esc / Cancel discards edits.
        dialog.reject()
        self.assertIsNone(dialog.result)

        # Reopen, enable A too (R$2 appears on A only), clear B limit to default, and Accept.
        dialog2, _, _ = self._open_dialog()
        dialog2.selector.setCurrentIndex(1)
        dialog2.grouped_row_labels.setChecked(True)
        dialog2.selector.setCurrentIndex(0)
        dialog2.grouped_row_labels.setChecked(True)
        dialog2.accept()
        self.assertIsNotNone(dialog2.result)
        self.assertEqual([r["series"] for r in dialog2.result[LABELS]], ["grouped:1:A", "grouped:1:B"])

        # Reset turns grouped row-title labels back Off.
        dialog3, _, _ = self._open_dialog(style=dialog2.result)
        dialog3.selector.setCurrentIndex(0)
        self.assertTrue(dialog3.grouped_row_labels.isChecked())
        dialog3.reset()
        self.assertNotIn(LABELS, dialog3.result or {})

    def test_stacked_and_percent_stacked_support_row_labels_in_dialog(self):
        # Global Stacked
        dlg_stack, _, _ = self._open_dialog(options=_options(layout=STACKED))
        self.assertTrue(dlg_stack.grouped_row_labels.isEnabled())
        dlg_stack.selector.setCurrentIndex(1)
        dlg_stack.grouped_row_labels.setChecked(True)
        self.assertTrue(dlg_stack.preview())
        self.assertEqual(len(label_layers(dlg_stack.preview_canvas.figure)), 1)

        # Global 100% stacked
        pos = Dataset(raw=pd.DataFrame({"Row title": ["R1", "R2"], "A": [2.0, 3.0], "B": [8.0, 7.0]}),
                      table_format="grouped")
        dlg_pct, _, _ = self._open_dialog(dataset=pos, options={"Variables": ["A", "B"], "Graph style": BARS,
                                                                 "Placement of groups": PERCENT_STACKED})
        self.assertTrue(dlg_pct.grouped_row_labels.isEnabled())
        dlg_pct.selector.setCurrentIndex(1)
        dlg_pct.grouped_row_labels.setChecked(True)
        dlg_pct.accept()
        self.assertEqual(dlg_pct.result[LABELS], [{"series": "grouped:1:B", "from": {"kind": ROW_TITLE}}])

    def test_unavailable_styles_missing_titles_and_validation_errors(self):
        # Unavailable global styles: Points & Floating range
        for bad in (POINTS, RANGE):
            dlg, _, _ = self._open_dialog(options=_options(layout=INTERLEAVED, style=bad))
            dlg.show()
            self.assertFalse(dlg.grouped_row_labels.isEnabled())
            self.assertTrue(dlg.grouped_row_label_note.isVisible())
            self.assertIn("Individual points", dlg.grouped_row_label_note.text())

        # Missing row-title column
        ds_no_title = Dataset(raw=pd.DataFrame({"A": [1.0, 2.0], "B": [3.0, 4.0]}), table_format="grouped")
        dlg_nt, _, _ = self._open_dialog(dataset=ds_no_title, options={"Variables": ["A", "B"], "Graph style": BARS})
        dlg_nt.show()
        self.assertFalse(dlg_nt.grouped_row_labels.isEnabled())
        self.assertTrue(dlg_nt.grouped_row_label_note.isVisible())

        # All empty row titles
        ds_empty = Dataset(raw=pd.DataFrame({"Row title": ["", " "], "A": [1.0, 2.0], "B": [3.0, 4.0]}),
                           table_format="grouped")
        dlg_et, _, _ = self._open_dialog(dataset=ds_empty, options={"Variables": ["A", "B"], "Graph style": BARS})
        dlg_et.show()
        self.assertFalse(dlg_et.grouped_row_labels.isEnabled())
        self.assertTrue(dlg_et.grouped_row_label_note.isVisible())

        # Validation errors in Italian
        set_language("it")
        dlg_err, _, _ = self._open_dialog()
        dlg_err.show()
        dlg_err.selector.setCurrentIndex(1)
        dlg_err.grouped_row_labels.setChecked(True)
        dlg_err.grouped_row_label_color.setText("non-valido")
        self.assertFalse(dlg_err.preview())
        self.assertTrue(dlg_err.banner.isVisible())
        self.assertIs(dlg_err.tabs.currentWidget(), dlg_err.appearance_page)
        dlg_err.grouped_row_label_color.setText("")
        dlg_err.grouped_row_label_limit.setText("0")
        self.assertFalse(dlg_err.preview())
        self.assertTrue(dlg_err.banner.isVisible())
        self.assertIn(str(MAX_LIMIT), dlg_err.banner.text())

    def test_project_undo_redo_row_move_edit_save_reopen_layout_and_exports(self):
        from trama_qt.project import Run

        proj = Project()
        ds = _serie_dataset()
        opts = _options(layout=INTERLEAVED, style=BARS)
        frame = ds.frame(mask_excluded=True)
        proj.add_tables({"Serie": ds.frame()})
        proj.tables["Serie"].table_format = "grouped"
        initial_res = category_graph(frame, opts, grouped=True)
        idx, _ = proj.add_result(Run("Grouped graph", "Serie", opts, result=initial_res), initial_res)
        run = proj.runs[idx]

        # Open dialog from project, enable B labels, switch Bar direction to Horizontal, and Apply.
        dlg = GraphFormatDialog(None, run.result.figure.axes[0], run.style or {},
                                grouped=proj.grouped_format_inputs(run))
        self.addCleanup(dlg.deleteLater)
        dlg.selector.setCurrentIndex(1)
        dlg.grouped_row_labels.setChecked(True)
        dlg.bar_direction.set(HORIZONTAL_BARS)
        dlg.accept()
        proj.apply_format(run, dlg.result, grouped_update=dlg.grouped_update, grouped_result=dlg.grouped_result)

        run_after = proj.runs[idx]
        self.assertEqual(len(label_layers(run_after.result.figure)), 1)

        # Undo and Redo cleanly toggle grouped row-title labels.
        proj.undo()
        self.assertEqual(len(label_layers(proj.runs[idx].result.figure)), 0)
        proj.undo(redo=True)
        self.assertEqual(len(label_layers(proj.runs[idx].result.figure)), 1)

        # Move first Duplicata (row index 2 -> below row index 3) & rename other Duplicata -> source row tracks cleanly.
        proj.move_rows("Serie", 2, 3, 4)
        proj.edit_cell("Serie", 2, 0, "Modificata")
        job = proj.plan_refresh([proj.runs[idx]])
        proj.apply_refresh(job, Project.run_refresh(job))
        moved_run = proj.runs[idx]
        apply_style(moved_run.result.figure, moved_run.style)
        texts = [text for _, text in label_texts(moved_run.result.figure)]
        self.assertIn("Modificata", texts)
        self.assertIn("Duplicata", texts)

        # Save .alab, reload Project, verify labels & Layout SVG/PNG/PDF export preserve literal text.
        layout = Layout("Schema", 1, [("Serie", 0)])
        proj.put_layout(layout)
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            alab = tmp_dir / "example.alab"
            proj.save(alab)
            reopened = Project()
            reopened.load(alab)
            reopened_run = reopened.runs[0]
            rjob = reopened.plan_refresh([reopened_run])
            reopened.apply_refresh(rjob, Project.run_refresh(rjob))
            apply_style(reopened_run.result.figure, reopened_run.style)
            self.assertEqual(len(label_layers(reopened_run.result.figure)), 1)

            svg_out = tmp_dir / "panel.svg"
            png_out = tmp_dir / "panel.png"
            pdf_out = tmp_dir / "panel.pdf"
            export_figure(reopened_run.result.figure, svg_out, {"format": "svg", "svg_text": "text"})
            export_figure(reopened_run.result.figure, png_out, {"format": "png", "dpi": 150})
            export_figure(reopened_run.result.figure, pdf_out, {"format": "pdf"})
            layout_svg = tmp_dir / "layout.svg"
            reopened.export_layout(layout, layout_svg, {"format": "svg", "svg_text": "text"})

            self.assertIn("Modificata", svg_out.read_text(encoding="utf-8"))
            self.assertIn("Dose $5", svg_out.read_text(encoding="utf-8"))
            self.assertIn("Modificata", layout_svg.read_text(encoding="utf-8"))
            self.assertGreater(png_out.stat().st_size, 1000)
            self.assertGreater(pdf_out.stat().st_size, 1000)

    def test_label_inspector_shows_info_banner_on_grouped_series(self):
        from trama_qt.project import Run

        ds = _serie_dataset()
        for gstyle in (BARS, SYMBOLS):
            opts = _options(layout=INTERLEAVED, style=gstyle)
            res = category_graph(ds.frame(mask_excluded=True), opts, grouped=True)
            apply_style(res.figure, {})
            canvas = FigureCanvasQTAgg(res.figure)
            run = Run("Grouped graph", "Serie", opts, result=res, style={})
            inspector = GraphInspector(run, canvas, confirmed=lambda: {}, commit=lambda s: None, closed=lambda: None)
            self.addCleanup(inspector.deleteLater)
            inspector.show()
            series_idx = next(i for i, el in enumerate(inspector.elements) if el["kind"] == "series")
            inspector.selector.setCurrentIndex(series_idx)
            self.assertFalse(inspector.labels.source.isEnabled())
            self.assertTrue(inspector.labels.reason.isVisible())
            self.assertEqual(inspector.labels.reason.objectName(), "infoBanner")
            self.assertIn("Additional options", inspector.labels.reason.text())

    def test_high_dpi_150_percent_fits_within_1024x768_budget(self):
        code = (
            "import os, pandas as pd; "
            "os.environ['QT_QPA_PLATFORM'] = 'offscreen'; "
            "os.environ['QT_SCALE_FACTOR'] = '1.5'; "
            "from PySide6.QtWidgets import QApplication; "
            "from analisi.category_graphs import BARS, category_graph; "
            "from analisi.data import Dataset; "
            "from trama_qt.graph_format import GraphFormatDialog; "
            "app = QApplication([]); "
            "df = pd.DataFrame({'Row title': ['R1', 'R2'], 'A': [1.0, 2.0], 'B': [3.0, 4.0]}); "
            "ds = Dataset(raw=df, table_format='grouped'); "
            "opts = {'Variables': ['A', 'B'], 'Graph style': BARS}; "
            "frame = ds.frame(mask_excluded=True); "
            "res = category_graph(frame, opts, grouped=True); "
            "dlg = GraphFormatDialog(None, res.figure.axes[0], {}, grouped={'frame': frame, 'options': opts}); "
            "dlg.selector.setCurrentIndex(1); "
            "dlg.grouped_row_labels.setChecked(True); "
            "dlg.preview(); "
            "print(dlg.width(), dlg.height(), dlg.grouped_row_labels.height()); "
            "assert dlg.width() <= 1024 and dlg.height() <= 768; "
            "dlg.close()"
        )
        proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, proc.stderr + "\n" + proc.stdout)


if __name__ == "__main__":
    unittest.main()
