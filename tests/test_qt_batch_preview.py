"""File → Export multiple figures…: the interactive preview of the current row.

The preview is a real export rendered at widget resolution from an isolated copy/state, shown beside the
batch list without touching checks, destination folder, project or figure state.
"""
import glob
import hashlib
import os
import tempfile
import time
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
except ImportError:  # pragma: no cover - Qt missing on a headless machine
    QApplication = None


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform",
                                                  os.environ.get("QT_QPA_PLATFORM", "offscreen")])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app, dark=False)
    return app


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class BatchPreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        from trama_qt import export_options
        from trama_qt.window import MainWindow
        saved = dict(export_options.SESSION)
        self.addCleanup(lambda: (export_options.SESSION.clear(), export_options.SESSION.update(saved)))
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.out = self.root / "figures"
        self.out.mkdir()
        self.window = MainWindow()
        self.window._ask = lambda *args, error=None, **kwargs: self.fail(f"calculation failed: {error}")
        self.errors = []
        self.window.error = self.errors.append
        self.window.show()
        self.addCleanup(self._close)
        self.app.processEvents()
        self.example = Path(__file__).resolve().parent.parent / "docs/examples/Anteprima-lotto.alab"
        self.open_example()

    def _close(self):
        from PySide6.QtCore import QEvent
        for session in self.window.sessions:
            session.project.dirty = False
        self.window.dispose_inspector()
        self.window.close()
        self.window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def wait(self, timeout=60):
        end = time.monotonic() + timeout
        while self.window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.02)
        self.app.processEvents()
        self.assertIsNone(self.window.job)

    def open_example(self):
        self.window.open_path(self.example)
        self.wait()
        for index in range(len(self.window.project.runs)):
            self.window.open_sheet(("graph", index))
            self.wait()
        self.assertTrue(all(run.result is not None and not run.calculation_error for run in self.window.project.runs))
        for run in self.window.project.runs:
            run.result.figure.set_size_inches(7.56, 4.70, forward=False)
        self.window.open_sheet(("data", "Calibrazione $ A"))
        self.window.project.dirty = False

    def rows(self):
        from trama_qt.batch_export_dialog import batch_rows
        return batch_rows(self.window.project, ())

    def open_dialog(self):
        from trama_qt.batch_export_dialog import BatchExportDialog
        dialog = BatchExportDialog(self.window, self.window.project, self.rows())
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        return dialog

    def wait_preview(self, dialog, timeout=20):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            self.app.processEvents()
            panel = getattr(dialog, "preview_panel", None)
            if panel is not None and getattr(panel, "is_rendered", lambda: False)() and not panel.is_pending():
                return panel
            time.sleep(0.01)
        self.app.processEvents()
        return getattr(dialog, "preview_panel", None)

    def set_png(self, dialog, width="127", dpi="120", transparent=True):
        dialog.format.setCurrentText("PNG")
        dialog.width.setText(width)
        dialog.dpi.setText(dpi)
        dialog.transparent.setChecked(bool(transparent))
        self.app.processEvents()

    def choose(self, dialog, folder):
        with mock.patch("trama_qt.batch_export_dialog.QFileDialog.getExistingDirectory", return_value=str(folder)):
            dialog.choose_button.click()
        self.app.processEvents()

    def checked_refs(self, dialog):
        return [row.ref for position, row in enumerate(dialog.rows) if row.ready
                and dialog.tree.topLevelItem(position).checkState(0) == Qt.CheckState.Checked]

    def select_only(self, dialog, refs):
        refs = set(refs)
        for position, row in enumerate(dialog.rows):
            if row.ready:
                dialog.tree.topLevelItem(position).setCheckState(
                    0, Qt.CheckState.Checked if row.ref in refs else Qt.CheckState.Unchecked)
        self.app.processEvents()

    def wait_until(self, predicate, timeout=30):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            self.app.processEvents()
            if predicate():
                return True
            time.sleep(0.01)
        self.app.processEvents()
        return predicate()

    def wait_zoom(self, dialog, timeout=20):
        def ready():
            zoom = dialog.preview_panel.zoom_dialog
            return zoom is not None and zoom.zoom_ready
        self.assertTrue(self.wait_until(ready, timeout), "anteprima ingrandita non pronta")
        from PySide6.QtTest import QTest
        zoom = dialog.preview_panel.zoom_dialog
        zoom.activateWindow()
        self.assertTrue(QTest.qWaitForWindowActive(zoom))
        return zoom

    def run_export(self, dialog, timeout=120):
        dialog.start_export()
        end = time.monotonic() + timeout
        while dialog.running and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.005)
        self.app.processEvents()
        self.assertFalse(dialog.running)
        self.assertIsNotNone(dialog.outcomes)

    def project_state(self):
        project = self.window.project
        frames = {title: hashlib.sha256(table.frame(mask_excluded=True).to_csv(index=False).encode()).hexdigest()
                  for title, table in project.tables.items()}
        figures = [(run.name, run.method, run.calculation_error,
                    tuple(float(v) for v in run.result.figure.get_size_inches()), run.result.figure.dpi,
                    type(run.result.figure.canvas).__name__)
                   for run in project.runs if run.result is not None]
        layouts = [(layout.name, layout.columns, tuple(layout.panels), str(layout.paper))
                   for layout in project.layouts]
        return (project.dirty, project.revision, self.window.selected, project.history.can_apply(),
                project.history.can_apply(redo=True), frames, figures, layouts)

    def test_measurements_formats_bounded_resolution_and_invalid_requests(self):
        dialog = self.open_dialog()
        self.wait_preview(dialog)
        self.set_png(dialog)
        panel = self.wait_preview(dialog)
        self.assertEqual(panel.pixels(), (600, 373))
        self.assertIn("127.0 × 79.0 mm", panel.size_text())
        self.assertIn("600 × 373 px", panel.size_text())
        self.assertIn("Included", panel.info()["meta"])
        self.assertIn("checkerboard", panel.info()["note"])
        # 240 dpi: the panel reports the final pixels, but the preview itself stays bounded by the widget.
        dialog.dpi.setText("240")
        self.app.processEvents()
        panel = self.wait_preview(dialog)
        self.assertEqual(panel.pixels(), (1200, 746))
        self.assertIn("1200 × 746 px", panel.size_text())
        self.assertLess(panel.image().width(), 1000)
        self.assertLessEqual(panel.image().width(), 1600)
        # A very high final DPI must not allocate the final image: 600 dpi final is 3000 x 1865 px.
        dialog.dpi.setText("600")
        self.app.processEvents()
        panel = self.wait_preview(dialog)
        self.assertEqual(panel.pixels(), (3000, 1865))
        self.assertIn("3000 × 1865 px", panel.size_text())
        self.assertLess(panel.image().width(), 1000)
        self.assertLessEqual(panel.image().width(), 1600)
        self.assertLessEqual(panel.render_count, 6)
        # SVG and PDF show final millimetres only and declare the raster preview; the raster is still drawn.
        dialog.dpi.setText("120")
        self.app.processEvents()
        self.wait_preview(dialog)
        for fmt, label in (("SVG", "SVG"), ("PDF", "PDF")):
            dialog.format.setCurrentText(fmt)
            self.app.processEvents()
            self.assertTrue(self.wait_until(lambda: dialog.preview_panel.is_rendered()))
            panel = dialog.preview_panel
            self.assertEqual(panel.pixels(), None)
            self.assertIn("127.0 × 79.0 mm", panel.size_text())
            self.assertNotIn(" px", panel.size_text())
            self.assertIn("Raster preview", panel.info()["note"])
            self.assertIn("vector", panel.info()["note"])
            self.assertIsNotNone(panel.image())
            self.assertIn(" · " + label + " · ", panel.info()["meta"])
            self.assertEqual(dialog.export_button.isEnabled(), True)
        dialog.format.setCurrentText("PNG")
        self.app.processEvents()
        self.wait_preview(dialog)
        # Invalid width: reason, previous image cleared, export validation unchanged in the summary.
        dialog.width.setText("abc")
        self.app.processEvents()
        panel = dialog.preview_panel
        self.assertFalse(panel.has_image())
        self.assertFalse(panel.is_rendered())
        self.assertIn("millimetres", panel.message_text())
        self.assertFalse(dialog.export_button.isEnabled())
        self.assertIn("millimetres", dialog.summary.text())
        self.assertFalse(panel.zoom_button.isEnabled())
        # Valid syntax but outside the allowed range: plan_export's translated problem.
        dialog.width.setText("5000")
        self.app.processEvents()
        panel = dialog.preview_panel
        self.assertFalse(panel.has_image())
        self.assertIn("500", panel.message_text())
        self.assertIn("mm", panel.message_text())
        # Invalid DPI.
        dialog.width.setText("127")
        dialog.dpi.setText("2.5")
        self.app.processEvents()
        panel = dialog.preview_panel
        self.assertFalse(panel.has_image())
        self.assertIn("DPI", panel.message_text())
        # Restoring valid settings restores the image.
        dialog.dpi.setText("120")
        self.app.processEvents()
        panel = self.wait_preview(dialog)
        self.assertTrue(panel.is_rendered())
        self.assertIn("600 × 373 px", panel.size_text())
        self.assertEqual(panel.current_ref(), ("graph", 0))
        dialog.reject()
        self.app.processEvents()

    def test_unavailable_and_no_ready_rows_show_reason_and_clear_image(self):
        from trama_qt.batch_export_dialog import BatchExportDialog, BatchRow
        ready = self.rows()[0]
        unavailable = BatchRow(("graph", 99), "Graph", "Da calcolare", "Grafico · Da calcolare", None, False,
                               "Non calcolato: aprilo o ricalcolalo prima.")
        dialog = BatchExportDialog(self.window, self.window.project, [ready, unavailable])
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        self.set_png(dialog)
        panel = self.wait_preview(dialog)
        self.assertTrue(panel.is_rendered())
        self.assertIsNotNone(panel.image())
        # The unavailable row stays disabled (existing contract); clicking it still shows its reason.
        item = dialog.tree.topLevelItem(1)
        self.assertFalse(bool(item.flags() & Qt.ItemFlag.ItemIsEnabled))
        self.assertFalse(bool(item.flags() & Qt.ItemFlag.ItemIsUserCheckable))
        rect = dialog.tree.visualItemRect(item)
        from PySide6.QtTest import QTest
        QTest.mouseClick(dialog.tree.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         rect.center())
        self.app.processEvents()
        self.assertEqual(panel.current_ref(), unavailable.ref)
        self.assertFalse(panel.has_image())
        self.assertEqual(panel.message_text(), unavailable.reason)
        self.assertEqual(panel.info()["meta"].split(" · ")[-1], "Not exportable")
        self.assertFalse(panel.zoom_button.isEnabled())
        self.assertEqual(dialog.tree.currentItem(), dialog.tree.topLevelItem(0))
        self.assertEqual(self.checked_refs(dialog), [ready.ref])
        # Going back to the ready row brings the preview back.
        rect0 = dialog.tree.visualRect(dialog.tree.currentIndex())
        QTest.mouseClick(dialog.tree.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         rect0.center())
        self.app.processEvents()
        panel = self.wait_preview(dialog)
        self.assertTrue(panel.is_rendered())
        self.assertEqual(panel.current_ref(), ready.ref)
        self.assertEqual(self.checked_refs(dialog), [ready.ref])
        dialog.reject()
        self.app.processEvents()
        # A dialog with no ready row at all still explains the first row.
        only_bad = BatchExportDialog(self.window, self.window.project, [unavailable])
        self.addCleanup(only_bad.deleteLater)
        only_bad.show()
        self.app.processEvents()
        self.assertEqual(only_bad.preview_panel.current_ref(), unavailable.ref)
        self.assertFalse(only_bad.preview_panel.has_image())
        self.assertEqual(only_bad.preview_panel.message_text(), unavailable.reason)
        self.assertFalse(only_bad.export_button.isEnabled())
        only_bad.reject()
        self.app.processEvents()

    def test_zoom_fit_focus_and_return_to_same_row(self):
        from PySide6.QtTest import QTest
        dialog = self.open_dialog()
        self.set_png(dialog)
        self.wait_preview(dialog)
        tree = dialog.tree
        tree.setFocus()
        self.app.processEvents()
        QTest.keyClick(tree, Qt.Key.Key_Down)
        self.app.processEvents()
        panel = self.wait_preview(dialog)
        self.assertEqual(panel.current_ref(), ("graph", 1))
        # Leave the active row unchecked: it must still be previewed, and zoom must not change that.
        QTest.keyClick(tree, Qt.Key.Key_Space)
        self.app.processEvents()
        self.assertEqual(tree.topLevelItem(1).checkState(0), Qt.CheckState.Unchecked)
        before_checks = [tree.topLevelItem(i).checkState(0) for i in range(tree.topLevelItemCount())]
        before_current = tree.currentItem()
        before_ref = panel.shown_ref()
        fit_width = panel.image().width()
        self.assertGreaterEqual(fit_width, 240)
        self.app.processEvents()
        QTest.mouseClick(panel.zoom_button, Qt.MouseButton.LeftButton)
        self.app.processEvents()
        zoom = self.wait_zoom(dialog)
        self.assertTrue(zoom.isVisible())
        self.assertEqual(zoom.ref, ("graph", 1))
        self.assertEqual(panel.current_ref(), ("graph", 1))
        self.assertEqual(panel.shown_ref(), before_ref)
        self.assertEqual(tree.currentItem(), before_current)
        self.assertEqual([tree.topLevelItem(i).checkState(0) for i in range(tree.topLevelItemCount())],
                         before_checks)
        raster = panel.raster()
        self.assertIsNotNone(raster)
        self.assertGreaterEqual(raster.width(), 320)
        self.assertGreaterEqual(raster.width(), fit_width)
        self.assertAlmostEqual(raster.width() / raster.height(), 600 / 373, delta=0.02)
        # Raw raster exported for visual checks has no checkerboard or frame: corners stay transparent.
        self.assertEqual(raster.pixelColor(0, 0).alpha(), 0)
        self.assertIs(panel.raster(), zoom.canvas.image())
        # Fit action keeps proportions and does not crop.
        zoom.fit_button.click()
        self.app.processEvents()
        rect = zoom.canvas.image_rect()
        bounds = zoom.canvas.rect().adjusted(8, 8, -8, -8)
        self.assertTrue(bounds.contains(rect))
        self.assertTrue(rect.width() == bounds.width() or rect.height() == bounds.height())
        self.assertLessEqual((rect.center() - bounds.center()).manhattanLength(), 1)
        self.assertAlmostEqual(rect.width() / rect.height(), raster.width() / raster.height(), delta=0.03)
        self.assertIsNotNone(zoom.canvas.grab())
        # Esc closes the enlarged view and returns to the same row, checks and focus.
        zoom.canvas.setFocus()
        self.app.processEvents()
        QTest.keyClick(zoom, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertTrue(self.wait_until(lambda: panel.zoom_dialog is None, 10))
        self.assertEqual(tree.currentItem(), before_current)
        self.assertEqual(panel.current_ref(), ("graph", 1))
        self.assertEqual(panel.shown_ref(), before_ref)
        self.assertEqual([tree.topLevelItem(i).checkState(0) for i in range(tree.topLevelItemCount())],
                         before_checks)
        self.assertTrue(self.wait_until(panel.zoom_button.hasFocus, timeout=3))
        # Reopen and close with the window close button (X): same row and focus again.
        QTest.mouseClick(panel.zoom_button, Qt.MouseButton.LeftButton)
        self.app.processEvents()
        zoom = self.wait_zoom(dialog)
        zoom.close()
        self.app.processEvents()
        self.assertTrue(self.wait_until(lambda: panel.zoom_dialog is None, 10))
        self.assertEqual(tree.currentItem(), before_current)
        self.assertEqual([tree.topLevelItem(i).checkState(0) for i in range(tree.topLevelItemCount())],
                         before_checks)
        self.assertTrue(self.wait_until(panel.zoom_button.hasFocus, timeout=3))
        # Fit button keeps the image fitted with its proportions inside the panel.
        panel.fit_button.click()
        self.app.processEvents()
        rect = panel.canvas.image_rect()
        self.assertAlmostEqual(rect.width() / rect.height(), raster.width() / raster.height(), delta=0.04)
        self.assertGreaterEqual(rect.left(), panel.canvas.rect().left() + 7)
        self.assertLessEqual(rect.right(), panel.canvas.rect().right() - 7)
        dialog.reject()
        self.app.processEvents()

    def test_changed_point_color_refreshes_even_without_a_project_edit(self):
        dialog = self.open_dialog()
        self.set_png(dialog)
        ax = self.window.project.runs[0].result.figure.axes[0]
        points = ax.scatter([sum(ax.get_xlim()) / 2], [sum(ax.get_ylim()) / 2],
                            s=700, c="tab:red", zorder=30)
        dialog.refresh()
        panel = self.wait_preview(dialog)
        original = panel.image().copy()
        count = panel.render_count
        points.set_facecolor("tab:blue")
        dialog.refresh()
        self.wait_preview(dialog)
        self.assertEqual(panel.render_count, count + 1)
        self.assertNotEqual(panel.image(), original)
        from trama_qt.batch_preview import render_preview
        fresh = render_preview(self.window.project, panel._row, panel._plan,
                               panel.stack.width(), panel.stack.height(), panel.stack.devicePixelRatioF())
        self.assertEqual(panel.image(), fresh.image)
        dialog.refresh()
        self.wait_preview(dialog)
        self.assertEqual(panel.render_count, count + 1)

    def test_cache_folder_invalidation_and_rapid_changes(self):
        from PySide6.QtTest import QTest
        dialog = self.open_dialog()
        self.set_png(dialog)
        panel = self.wait_preview(dialog)
        self.assertTrue(panel.is_rendered())
        count = panel.render_count
        # Checkbox and folder changes never render: the subject and its options are unchanged.
        tree = dialog.tree
        QTest.keyClick(tree, Qt.Key.Key_Space)  # uncheck current row
        self.app.processEvents()
        self.assertEqual(tree.topLevelItem(0).checkState(0), Qt.CheckState.Unchecked)
        self.assertEqual(panel.render_count, count)
        self.assertTrue(panel.has_image())
        self.assertIn("Not included", panel.info()["meta"])
        self.choose(dialog, self.out)
        self.app.processEvents()
        self.assertEqual(dialog.folder.text(), str(self.out))
        self.assertEqual(panel.render_count, count)
        self.assertTrue(panel.is_rendered())
        # Same row from cache: moving away and back reuses the raster.
        QTest.keyClick(tree, Qt.Key.Key_Down)
        self.app.processEvents()
        panel = self.wait_preview(dialog)
        self.assertEqual(panel.shown_ref(), ("graph", 1))
        first_count = panel.render_count
        hits = panel.cache_hits
        QTest.keyClick(tree, Qt.Key.Key_Up)
        self.app.processEvents()
        self.assertTrue(self.wait_until(lambda: panel.shown_ref() == ("graph", 0) and panel.is_rendered(), 5))
        self.assertEqual(panel.render_count, first_count)
        self.assertEqual(panel.cache_hits, hits + 1)
        self.assertGreater(panel.cache_bytes, 0)
        # A tiny byte budget evicts everything and forces a real render on the next request.
        panel.set_cache_limit(1)
        self.assertEqual(panel.cache_bytes, 0)
        QTest.keyClick(tree, Qt.Key.Key_Down)
        self.app.processEvents()
        panel = self.wait_preview(dialog)
        self.assertEqual(panel.render_count, first_count + 1)
        panel.set_cache_limit(24 * 1024 * 1024)
        # Direct content change invalidates the cache even without changing the project revision.
        figure = self.window.project.runs[1].result.figure
        title = figure.axes[0].get_title()
        figure.axes[0].set_title("Titolo cambiato")
        dialog.refresh()
        self.app.processEvents()
        panel = self.wait_preview(dialog)
        self.assertEqual(panel.render_count, first_count + 2)
        figure.axes[0].set_title(title)
        dialog.refresh()
        self.app.processEvents()
        self.wait_preview(dialog)
        # Figure size is part of the cache key.
        figure.set_size_inches(8.0, 5.0, forward=False)
        dialog.refresh()
        self.app.processEvents()
        self.wait_preview(dialog)
        self.assertEqual(dialog.preview_panel.render_count, first_count + 4)
        figure.set_size_inches(7.56, 4.70, forward=False)
        dialog.refresh()
        self.app.processEvents()
        self.wait_preview(dialog)
        # Rapid changes are grouped by the short timer: only the last subject is rendered.
        count_before = dialog.preview_panel.render_count
        QTest.keyClick(tree, Qt.Key.Key_Home)
        QTest.keyClick(tree, Qt.Key.Key_Down)
        QTest.keyClick(tree, Qt.Key.Key_Down)
        self.app.processEvents()
        panel = self.wait_preview(dialog)
        self.assertEqual(panel.shown_ref(), ("graph", 2))
        self.assertLessEqual(panel.render_count - count_before, 2)
        count_before = panel.render_count
        for width in ("100", "110", "127"):
            dialog.width.setText(width)
            self.app.processEvents()
        panel = self.wait_preview(dialog)
        self.assertIn("127.0 × 79.0 mm", panel.size_text())
        self.assertLessEqual(panel.render_count - count_before, 2)
        # Only the current row was rendered at open; the rest of the list was not drawn.
        self.assertLessEqual(panel.render_count, 12)
        dialog.reject()
        self.app.processEvents()

    def test_preview_failure_is_local_and_private_temp_is_cleaned(self):
        from trama_qt import batch_preview as bp
        dialog = self.open_dialog()
        self.set_png(dialog)
        panel = self.wait_preview(dialog)
        self.assertTrue(panel.is_rendered())
        self.choose(dialog, self.out)
        self.app.processEvents()
        summary = dialog.summary.text()
        export_enabled = dialog.export_button.isEnabled()
        checks = [dialog.tree.topLevelItem(i).checkState(0) for i in range(dialog.tree.topLevelItemCount())]
        # Preview-only failure: explicit translated message, old image cleared, batch validation untouched.
        with mock.patch.object(bp, "render_preview", side_effect=RuntimeError("esploso")):
            dialog.dpi.setText("150")
            self.app.processEvents()
            self.assertTrue(self.wait_until(lambda: dialog.preview_panel.info()["state"] == "error", 10))
            self.assertFalse(dialog.preview_panel.has_image())
            self.assertIn("Preview could not be drawn", dialog.preview_panel.message_text())
            self.assertIn("esploso", dialog.preview_panel.message_text())
            self.assertEqual(dialog.summary.text(), summary)
            self.assertEqual(dialog.export_button.isEnabled(), export_enabled)
            self.assertEqual([dialog.tree.topLevelItem(i).checkState(0)
                              for i in range(dialog.tree.topLevelItemCount())], checks)
            self.assertFalse(dialog.preview_panel.zoom_button.isEnabled())
            self.assertEqual(dialog.outcomes, None)
        # The next valid render recovers and the export stays valid.
        dialog.dpi.setText("120")
        self.app.processEvents()
        panel = self.wait_preview(dialog)
        self.assertTrue(panel.is_rendered())
        self.assertIn("600 × 373 px", panel.size_text())
        self.assertEqual(dialog.export_button.isEnabled(), True)
        dialog.reject()
        self.app.processEvents()
        # A real exporter error inside the isolated render leaves no private temporary folder.
        before = set(glob.glob(str(Path(tempfile.gettempdir()) / "trama-batch-preview-*")))
        rows = self.rows()
        plan = bp.fe.plan_export(rows[0].size, {"format": "png", "width_mm": 127.0, "dpi": 120,
                                                "transparent": True})
        figure = self.window.project.runs[0].result.figure
        state = bp.save_figure_state(figure)
        def broken(fig, path, settings):
            Path(path).write_bytes(b"partial")
            raise RuntimeError("export rotto")
        with mock.patch.object(bp, "_PREVIEW_EXPORT_FIGURE", side_effect=broken):
            with self.assertRaises(RuntimeError):
                bp.render_preview(self.window.project, rows[0], plan, 400, 300)
        self.assertEqual(set(glob.glob(str(Path(tempfile.gettempdir()) / "trama-batch-preview-*"))), before)
        self.assertEqual(bp.save_figure_state(figure), state)
        self.assertEqual(self.errors, [])

    def test_export_only_checked_files_and_state_unchanged(self):
        from PIL import Image
        from PySide6.QtTest import QTest
        before = self.project_state()
        counts = {"refresh": 0, "calculate": 0, "plan": 0}
        window, project = self.window, self.window.project
        original_refresh, original_calc = window.refresh_runs, window.calculate_candidate
        original_plan = project.plan_refresh
        def wrap_refresh(*args, **kwargs):
            counts["refresh"] += 1
            return original_refresh(*args, **kwargs)
        def wrap_calc(*args, **kwargs):
            counts["calculate"] += 1
            return original_calc(*args, **kwargs)
        def wrap_plan(*args, **kwargs):
            counts["plan"] += 1
            return original_plan(*args, **kwargs)
        with mock.patch.object(window, "refresh_runs", side_effect=wrap_refresh), \
                mock.patch.object(window, "calculate_candidate", side_effect=wrap_calc), \
                mock.patch.object(project, "plan_refresh", side_effect=wrap_plan):
            dialog = self.open_dialog()
            self.set_png(dialog)
            self.wait_preview(dialog)
            self.select_only(dialog, [("graph", 0), ("layout", 0)])
            self.assertEqual(self.checked_refs(dialog), [("graph", 0), ("layout", 0)])
            self.choose(dialog, self.out)
            self.app.processEvents()
            self.assertEqual(list(self.out.iterdir()), [])
            # The active row may be unchecked (Discesa) and still drives the preview.
            dialog.tree.setFocus()
            QTest.keyClick(dialog.tree, Qt.Key.Key_Down)
            self.app.processEvents()
            panel = self.wait_preview(dialog)
            self.assertEqual(panel.shown_ref(), ("graph", 1))
            self.assertEqual(dialog.tree.topLevelItem(1).checkState(0), Qt.CheckState.Unchecked)
            self.assertEqual(list(self.out.iterdir()), [])
            # Export through the real button.
            QTest.mouseClick(dialog.export_button, Qt.MouseButton.LeftButton)
            self.app.processEvents()
            end = time.monotonic() + 120
            while dialog.running and time.monotonic() < end:
                self.app.processEvents()
                time.sleep(0.005)
            self.app.processEvents()
            self.assertFalse(dialog.running)
            self.assertEqual([o.filename for o in dialog.outcomes], ["Salita.png", "Confronto.png"])
            self.assertEqual(sorted(p.name for p in self.out.iterdir()), ["Confronto.png", "Salita.png"])
            with Image.open(self.out / "Salita.png") as image:
                self.assertEqual(image.size, (600, 373))
                self.assertEqual(image.mode, "RGBA")
                self.assertEqual(image.getpixel((0, 0))[3], 0)
            with Image.open(self.out / "Confronto.png") as image:
                self.assertEqual(image.size, (600, 257))
                self.assertEqual(image.getpixel((0, 0))[3], 0)
            self.assertTrue(dialog.isVisible())
            dialog.reject()
            self.app.processEvents()
        self.assertEqual(counts, {"refresh": 0, "calculate": 0, "plan": 0})
        self.assertEqual(self.project_state(), before)
        self.assertEqual(self.errors, [])
        # After closing, the figure sizes are still the ones prepared for the smoke.
        self.assertEqual([tuple(float(v) for v in run.result.figure.get_size_inches())
                          for run in self.window.project.runs], [(7.56, 4.70)] * 3)

    def test_layout_preview_and_vector_exports_keep_raster_measure_rules(self):
        from PIL import Image
        from PySide6.QtTest import QTest
        import pypdfium2 as pdfium
        from xml.etree import ElementTree
        window, project = self.window, self.window.project
        figures_before = [self._figure_state(figure) for figure in project.layout_figures(project.layouts[0])]
        dialog = self.open_dialog()
        self.set_png(dialog)
        self.wait_preview(dialog)
        dialog.tree.setFocus()
        QTest.keyClick(dialog.tree, Qt.Key.Key_End)
        self.app.processEvents()
        panel = self.wait_preview(dialog)
        self.assertEqual(panel.current_ref(), ("layout", 0))
        self.assertEqual(panel.shown_ref(), ("layout", 0))
        self.assertIn("127.0 × 54.4 mm", panel.size_text())
        self.assertIn("600 × 257 px", panel.size_text())
        image = panel.image()
        self.assertAlmostEqual(image.width() / image.height(), 600 / 257, delta=0.02)
        self.assertGreater(panel.info()["last_metrics"]["content_bbox_area_px"], 0)
        self.assertEqual(panel.info()["last_metrics"]["plot_area_px"], None)
        # Both panel colours are actually present in the real layout preview.
        rgba = image.convertToFormat(image.Format.Format_RGBA8888)
        raw = rgba.constBits().tobytes()
        import numpy as np
        pixels = np.frombuffer(raw, dtype=np.uint8).reshape((image.height(), rgba.bytesPerLine()))[:, :image.width() * 4]
        pixels = pixels.reshape((image.height(), image.width(), 4))
        for colour in ((22, 136, 115), (206, 65, 45)):
            mask = (np.abs(pixels[..., :3].astype(np.int16) - np.array(colour, dtype=np.int16)).max(axis=2) <= 48) \
                & (pixels[..., 3] > 50)
            self.assertGreater(int(mask.sum()), 5, f"colore {colour} assente nel layout")
        self.assertEqual([self._figure_state(figure)
                          for figure in project.layout_figures(project.layouts[0])], figures_before)
        self.select_only(dialog, [("layout", 0)])
        # PNG layout export: real file matches the panel measures.
        layout_dir = self.root / "layout"
        layout_dir.mkdir()
        self.choose(dialog, layout_dir)
        self.app.processEvents()
        QTest.mouseClick(dialog.export_button, Qt.MouseButton.LeftButton)
        self.app.processEvents()
        end = time.monotonic() + 60
        while dialog.running and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.005)
        self.app.processEvents()
        self.assertEqual([o.filename for o in dialog.outcomes], ["Confronto.png"])
        with Image.open(layout_dir / "Confronto.png") as exported:
            self.assertEqual(exported.size, (600, 257))
        # Back to a graph for SVG: vector file, raster preview, no pixel measure in the panel.
        dialog.reject()
        self.app.processEvents()
        dialog = self.open_dialog()
        self.set_png(dialog)
        self.wait_preview(dialog)
        self.select_only(dialog, [("graph", 0)])
        dialog.format.setCurrentText("SVG")
        self.app.processEvents()
        self.assertTrue(self.wait_until(lambda: dialog.preview_panel.is_rendered()))
        panel = dialog.preview_panel
        self.assertEqual(panel.pixels(), None)
        self.assertIn("Raster preview", panel.info()["note"])
        self.assertIn("127.0 × 79.0 mm", panel.size_text())
        self.assertNotIn(" px", panel.size_text())
        svg_dir = self.root / "svg"
        svg_dir.mkdir()
        self.choose(dialog, svg_dir)
        self.app.processEvents()
        QTest.mouseClick(dialog.export_button, Qt.MouseButton.LeftButton)
        self.app.processEvents()
        end = time.monotonic() + 60
        while dialog.running and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.005)
        self.app.processEvents()
        files = sorted(p.name for p in svg_dir.iterdir())
        self.assertEqual(len(files), 1)
        root = ElementTree.parse(svg_dir / files[0]).getroot()
        self.assertTrue(root.tag.endswith("svg"))
        def millimetres(value):
            if value.endswith("mm"):
                return float(value[:-2])
            if value.endswith("pt"):
                return float(value[:-2]) / 72 * 25.4
            if value.endswith("in"):
                return float(value[:-2]) * 25.4
            return float(value) / 96 * 25.4
        self.assertAlmostEqual(millimetres(root.attrib["width"]), 127.0, delta=0.2)
        self.assertAlmostEqual(millimetres(root.attrib["height"]), 78.955, delta=0.2)
        self.assertIn("<svg", (svg_dir / files[0]).read_text(encoding="utf-8")[:2000])
        dialog.reject()
        self.app.processEvents()
        # PDF: page size in millimetres matches the panel; the preview stays raster.
        dialog = self.open_dialog()
        self.set_png(dialog)
        self.wait_preview(dialog)
        self.select_only(dialog, [("graph", 0)])
        dialog.format.setCurrentText("PDF")
        self.app.processEvents()
        self.assertTrue(self.wait_until(lambda: dialog.preview_panel.is_rendered()))
        panel = dialog.preview_panel
        self.assertEqual(panel.pixels(), None)
        self.assertIn("Raster preview", panel.info()["note"])
        self.assertIn("127.0 × 79.0 mm", panel.size_text())
        pdf_dir = self.root / "pdf"
        pdf_dir.mkdir()
        self.choose(dialog, pdf_dir)
        self.app.processEvents()
        QTest.mouseClick(dialog.export_button, Qt.MouseButton.LeftButton)
        self.app.processEvents()
        end = time.monotonic() + 60
        while dialog.running and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.005)
        self.app.processEvents()
        pdfs = sorted(pdf_dir.iterdir())
        self.assertEqual([p.name for p in pdfs], ["Salita.pdf"])
        document = pdfium.PdfDocument(str(pdfs[0]))
        try:
            page = document[0]
            try:
                width_pt, height_pt = page.get_size()
            finally:
                page.close()
        finally:
            document.close()
        self.assertAlmostEqual(width_pt / 72 * 25.4, 127.0, delta=0.2)
        self.assertAlmostEqual(height_pt / 72 * 25.4, 78.955, delta=0.2)
        dialog.reject()
        self.app.processEvents()

    def test_isolated_state_exact_export_raster_and_stale_responses(self):
        import numpy as np
        from trama_qt import batch_preview as bp
        from analisi import figure_export as fe
        project = self.window.project
        rows = self.rows()
        figure_states = [self._figure_state(run.result.figure) for run in project.runs]
        panel_states = [self._figure_state(figure) for figure in project.layout_figures(project.layouts[0])]
        project_before = self.project_state()
        settings = {"format": "png", "width_mm": 127.0, "dpi": 120, "transparent": True}
        work = Path(tempfile.mkdtemp())
        # Graph: rendering the preview at 600 x 600 produces the same 600 x 373 raster as the real export.
        plan = fe.plan_export(rows[0].size, settings)
        preview = bp.render_preview(project, rows[0], plan, 600, 600, 1.0)
        self.assertEqual(preview.metrics["raster_px"], [600, 373])
        direct = work / "graph.png"
        with bp.isolated_figures([project.runs[0].result.figure]):
            fe.export_figure(project.runs[0].result.figure, direct, settings)
        from PySide6.QtGui import QImage
        self.assertEqual(self._rgba(preview.image), self._rgba(QImage(str(direct))))
        self.assertEqual([self._figure_state(run.result.figure) for run in project.runs], figure_states)
        # Layout: the real composition at the same target is pixel-identical to the preview raster.
        layout_plan = fe.plan_export(rows[3].size, settings)
        layout_preview = bp.render_preview(project, rows[3], layout_plan, 600, 600, 1.0)
        self.assertEqual(layout_preview.metrics["raster_px"], [600, 257])
        direct_layout = work / "layout.png"
        with bp.isolated_figures(project.layout_figures(project.layouts[0])):
            project.export_layout(project.layouts[0], direct_layout, settings)
        self.assertEqual(self._rgba(layout_preview.image), self._rgba(QImage(str(direct_layout))))
        self.assertEqual([self._figure_state(figure)
                          for figure in project.layout_figures(project.layouts[0])], panel_states)
        self.assertEqual(self.project_state(), project_before)
        # A response for a request superseded by a settings change must be discarded.
        dialog = self.open_dialog()
        self.set_png(dialog)
        panel = self.wait_preview(dialog)
        self.assertTrue(panel.is_rendered())
        real = bp.render_preview
        calls = []
        def racing(*args, **kwargs):
            calls.append(1)
            if len(calls) == 1:
                dialog.dpi.setText("150")
                self.app.processEvents()
            return real(*args, **kwargs)
        with mock.patch.object(bp, "render_preview", side_effect=racing):
            count_before = panel.render_count
            dialog.width.setText("130")
            self.app.processEvents()
            self.assertTrue(self.wait_until(lambda: panel.is_rendered() and panel.pixels() == (768, 477), 15))
            self.assertGreaterEqual(len(calls), 2)
            self.assertEqual(panel.shown_ref(), ("graph", 0))
            self.assertIn("768 × 477 px", panel.size_text())
            self.assertEqual(panel.render_count, count_before + 1)  # the stale response was not applied or counted
        dialog.reject()
        self.app.processEvents()
        # Closing while a render is in flight discards its result and leaves no preview/temp behind.
        before_temp = set(glob.glob(str(Path(tempfile.gettempdir()) / "trama-batch-preview-*")))
        dialog = self.open_dialog()
        self.set_png(dialog)
        self.app.processEvents()
        panel = dialog.preview_panel
        closed = []
        def closing(*args, **kwargs):
            closed.append(1)
            dialog.reject()
            self.app.processEvents()
            return real(*args, **kwargs)
        with mock.patch.object(bp, "render_preview", side_effect=closing):
            dialog.width.setText("131")
            self.app.processEvents()
            self.assertTrue(self.wait_until(lambda: bool(closed), 10))
            self.app.processEvents()
            time.sleep(0.05)
            self.app.processEvents()
        self.assertFalse(dialog.isVisible())
        self.assertEqual(panel.render_count, 0)
        self.assertFalse(panel.has_image())
        self.assertFalse(panel.is_pending())
        self.assertEqual(set(glob.glob(str(Path(tempfile.gettempdir()) / "trama-batch-preview-*"))), before_temp)
        dialog.deleteLater()
        self.app.processEvents()

    def _rgba(self, image):
        converted = image.convertToFormat(image.Format.Format_RGBA8888)
        return (converted.width(), converted.height(), bytes(converted.constBits()))

    def _figure_state(self, figure):
        from trama_qt import batch_preview as bp
        return bp.save_figure_state(figure)

    def test_hundred_reopen_cycles_and_close_during_pending(self):
        from PySide6.QtCore import QCoreApplication, QEvent
        from trama_qt import batch_preview as bp
        from trama_qt.batch_export_dialog import BatchExportDialog
        rows = self.rows()
        before_widgets = len([w for w in QApplication.allWidgets() if isinstance(w, bp.BatchPreviewPanel)])
        before_figures = len([obj for obj in __import__("gc").get_objects() if isinstance(obj, bp.Figure)])
        before_timers = len([obj for obj in __import__("gc").get_objects() if isinstance(obj, bp.QTimer)])
        started = time.monotonic()
        for index in range(100):
            dialog = BatchExportDialog(self.window, self.window.project, rows)
            dialog.show()
            self.app.processEvents()
            if index % 10 == 0:
                self.wait_until(lambda: dialog.preview_panel.is_rendered(), 10)
            dialog.reject()
            dialog.deleteLater()
            if index % 10 == 0:
                QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
                self.app.processEvents()
        elapsed = time.monotonic() - started
        self.app.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()
        import gc
        gc.collect()
        self.app.processEvents()
        visible = [w for w in self.app.topLevelWidgets() if isinstance(w, __import__("PySide6.QtWidgets", fromlist=["QDialog"]).QDialog) and w.isVisible()]
        previews = len([w for w in QApplication.allWidgets() if isinstance(w, bp.BatchPreviewPanel)])
        figures = len([obj for obj in gc.get_objects() if isinstance(obj, bp.Figure)])
        timers = len([obj for obj in gc.get_objects() if isinstance(obj, bp.QTimer)])
        self.assertEqual(visible, [])
        self.assertEqual(previews, before_widgets)
        self.assertLessEqual(figures, before_figures)
        self.assertLessEqual(timers, before_timers + 1)
        self.assertLess(elapsed, 90.0)
        # No stale preview callback survives; emitting the theme signal is harmless.
        from trama_qt import theme
        theme.SIGNALS.changed.emit()
        self.app.processEvents()
        # Close while a debounced render is still pending: no render, no timer/callback after closing.
        dialog = BatchExportDialog(self.window, self.window.project, rows)
        dialog.show()
        self.app.processEvents()
        dialog.reject()
        self.app.processEvents()
        time.sleep(0.15)
        self.app.processEvents()
        self.assertEqual(dialog.preview_panel.render_count, 0)
        self.assertFalse(dialog.preview_panel.is_pending())
        dialog.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def test_identity_is_by_type_and_key_with_equal_titles_and_long_names(self):
        from PySide6.QtTest import QTest
        from trama_qt.batch_export_dialog import BatchExportDialog
        rows = self.rows()
        long_name = "Figura con un nome molto lungo " + "Lungo " * 20
        first = replace(rows[0], name="Titolo comune", label="Graph · Titolo comune")
        second = replace(rows[1], name="Titolo comune", label="Graph · Titolo comune (2)")
        third = replace(rows[2], name=long_name, label="Graph · " + long_name)
        dialog = BatchExportDialog(self.window, self.window.project, [first, second, third])
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        self.set_png(dialog)
        panel = self.wait_preview(dialog)
        # Equal sheet names do not collapse the identity: the preview comes from the figure of the ref.
        self.assertEqual(panel.current_ref(), ("graph", 0))
        self.assertEqual(panel.name_label.text(), "Titolo comune")
        self.assertIn("Salita", panel.title_label.text())
        dialog.tree.setFocus()
        self.app.processEvents()
        QTest.keyClick(dialog.tree, Qt.Key.Key_Down)
        self.app.processEvents()
        panel = self.wait_preview(dialog)
        self.assertEqual(panel.current_ref(), ("graph", 1))
        self.assertEqual(panel.shown_ref(), ("graph", 1))
        self.assertEqual(panel.name_label.text(), "Titolo comune")
        self.assertIn("Discesa", panel.title_label.text())
        self.assertEqual(dialog.tree.topLevelItem(1).text(0), "Graph · Titolo comune (2)")
        self.assertEqual(dialog.tree.topLevelItem(1).checkState(0), Qt.CheckState.Checked)
        QTest.keyClick(dialog.tree, Qt.Key.Key_Down)
        self.app.processEvents()
        panel = self.wait_preview(dialog)
        self.assertEqual(panel.current_ref(), ("graph", 2))
        self.assertEqual(panel.name_label.text(), long_name)
        self.assertIn(long_name, panel.name_label.accessibleName())
        self.assertLessEqual(panel.name_label.width(), panel.width())
        self.assertGreater(panel.name_label.height(), 20)
        # Long file names and labels are elided in the list but complete in tooltips, with no horizontal scroll.
        self.assertEqual(dialog.tree.topLevelItem(2).toolTip(0), third.label)
        self.assertGreater(len(dialog.tree.topLevelItem(2).toolTip(1)), 70)
        self.assertFalse(dialog.tree.horizontalScrollBar().isVisible())
        dialog.reject()
        self.app.processEvents()

    def test_compact_dialog_with_live_preview(self):
        from PySide6.QtWidgets import QWidget
        from trama_qt.batch_export_dialog import BatchExportDialog

        dialog = BatchExportDialog(self.window, self.window.project, self.rows())
        self.addCleanup(dialog.deleteLater)
        self.addCleanup(dialog.reject)
        dialog.resize(651, 464)
        dialog.show()
        panel = self.wait_preview(dialog)
        self.assertTrue(panel.is_rendered())
        self.assertLessEqual(QWidget.width(dialog), 651)
        self.assertLessEqual(dialog.height(), 464)
        for control in (dialog.export_button, dialog.close_button):
            self.assertTrue(control.isVisible())
            self.assertTrue(dialog.rect().contains(control.mapTo(dialog, control.rect().bottomRight())))
        self.assertTrue(panel.zoom_button.isEnabled())

    def test_italian_dark_long_names_accessibility_and_focus(self):
        from PySide6.QtTest import QTest
        from trama_qt import theme
        from analisi.i18n import active_language, set_language
        previous_language = active_language()
        self.addCleanup(set_language, previous_language)
        self.addCleanup(theme.apply, self.app, dark=False)
        set_language("it")
        theme.apply(self.app, dark=True)
        self.app.processEvents()
        base_row = self.rows()[0]
        long_name = "Figura con un nome molto lungo " + "Lungo " * 18
        long_row = replace(base_row, name=long_name, label="Grafico · " + long_name)
        from trama_qt.batch_export_dialog import BatchExportDialog
        dialog = BatchExportDialog(self.window, self.window.project, [long_row, *self.rows()[1:]])
        self.addCleanup(dialog.deleteLater)
        dialog.resize(992, 720)
        dialog.show()
        dialog.activateWindow()
        self.assertTrue(QTest.qWaitForWindowActive(dialog))
        self.set_png(dialog)
        panel = self.wait_preview(dialog)
        self.assertEqual(dialog.windowTitle(), "Esporta più figure")
        self.assertEqual(dialog.tree.currentItem().text(0), long_row.label)
        self.assertEqual(panel.current_ref(), ("graph", 0))
        self.assertEqual(panel.name_label.text(), long_name)
        self.assertIn("Titolo della figura", panel.title_label.text())
        self.assertIn("Grafico · PNG · Inclusa nel lotto", panel.info()["meta"])
        self.assertIn("127.0 × 79.0 mm · 600 × 373 px", panel.size_text())
        self.assertIn("controllo a scacchi", panel.info()["note"])
        self.assertIn(long_name, panel.name_label.accessibleName())
        self.assertIn(long_name, panel.canvas.accessibleName())
        self.assertEqual(panel.fit_button.text(), "Adatta")
        self.assertEqual(panel.zoom_button.text(), "Ingrandisci")
        self.assertTrue(panel.name_label.wordWrap())
        self.assertLessEqual(panel.name_label.width(), panel.width())
        self.assertLessEqual(panel.title_label.width(), panel.width())
        self.assertLessEqual(panel.size_label.width(), panel.width())
        self.assertGreater(panel.name_label.height(), 20)
        self.assertTrue(panel.zoom_button.isVisible())
        self.assertTrue(dialog.export_button.isVisible())
        self.assertTrue(dialog.close_button.isVisible())
        # Fit keeps proportions and does not crop.
        rect = panel.canvas.image_rect()
        raster = panel.image()
        self.assertAlmostEqual(rect.width() / rect.height(), raster.width() / raster.height(), delta=0.04)
        self.assertGreaterEqual(rect.left(), panel.canvas.rect().left() + 7)
        self.assertLessEqual(rect.right(), panel.canvas.rect().right() - 7)
        self.assertGreaterEqual(rect.top(), panel.canvas.rect().top() + 7)
        self.assertLessEqual(rect.bottom(), panel.canvas.rect().bottom() - 7)
        # Focus order: Tab from the list reaches Fit and Zoom; Shift+Tab comes back.
        dialog.tree.setFocus()
        self.app.processEvents()
        seen = []
        for _ in range(12):
            QTest.keyClick(self.app.focusWidget() or dialog, Qt.Key.Key_Tab)
            self.app.processEvents()
            seen.append(self.app.focusWidget())
            if panel.zoom_button in seen:
                break
        self.assertIn(panel.zoom_button, seen)
        QTest.keyClick(panel.zoom_button, Qt.Key.Key_Tab, Qt.KeyboardModifier.ShiftModifier)
        self.app.processEvents()
        self.assertIsNotNone(self.app.focusWidget())
        # F1 reaches the main window shortcut handler, both in the dialog and in the enlarged view.
        calls = []
        with mock.patch.object(self.window, "show_shortcuts", side_effect=lambda: calls.append("f1")):
            dialog.tree.setFocus()
            self.app.processEvents()
            QTest.keyClick(dialog.tree, Qt.Key.Key_F1)
            self.app.processEvents()
            self.assertEqual(calls, ["f1"])
            QTest.mouseClick(panel.zoom_button, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
            self.app.processEvents()
            zoom = self.wait_zoom(dialog)
            QTest.keyClick(zoom, Qt.Key.Key_F1)
            self.app.processEvents()
            self.assertEqual(calls, ["f1", "f1"])
            # Enter on the default Reduce button closes the enlarged view and returns focus.
            QTest.keyClick(zoom, Qt.Key.Key_Return)
            self.app.processEvents()
            self.assertTrue(self.wait_until(lambda: panel.zoom_dialog is None, 10))
            self.assertEqual(dialog.tree.currentItem(), dialog.tree.topLevelItem(0))
            self.assertTrue(self.wait_until(panel.zoom_button.hasFocus, timeout=3))
        dialog.reject()
        self.app.processEvents()

    def test_current_row_drives_preview_and_checks_are_independent(self):
        dialog = self.open_dialog()
        panel = getattr(dialog, "preview_panel", None)
        self.assertIsNotNone(panel, "dialogo senza pannello di anteprima")
        panel = self.wait_preview(dialog)
        # The first ready row is current and guides the preview.
        self.assertEqual(dialog.tree.currentItem().text(0), self.rows()[0].label)
        self.assertEqual(panel.current_ref(), ("graph", 0))
        self.assertTrue(panel.is_rendered(), "l'anteprima della prima riga non è stata disegnata")
        self.assertIsNotNone(panel.image(), "anteprima senza immagine")
        self.assertEqual(dialog.tree.currentItem().checkState(0), Qt.CheckState.Checked)
        # PNG 127 mm at 120 dpi: final measures from the panel.
        dialog.format.setCurrentText("PNG")
        dialog.width.setText("127")
        dialog.dpi.setText("120")
        dialog.transparent.setChecked(True)
        self.app.processEvents()
        panel = self.wait_preview(dialog)
        self.assertIn("127.0 × 79.0 mm", panel.size_text())
        self.assertIn("600 × 373 px", panel.size_text())
        # Keyboard row change: preview follows, checks do not change.
        tree = dialog.tree
        tree.setFocus()
        self.app.processEvents()
        self.assertEqual(tree.currentItem(), tree.topLevelItem(0))
        from PySide6.QtTest import QTest
        QTest.keyClick(tree, Qt.Key.Key_Down)
        self.app.processEvents()
        panel = self.wait_preview(dialog)
        self.assertEqual(panel.current_ref(), ("graph", 1))
        self.assertEqual(panel.shown_ref(), ("graph", 1))
        self.assertEqual(tree.topLevelItem(1).checkState(0), Qt.CheckState.Checked)
        self.assertEqual(tree.topLevelItem(0).checkState(0), Qt.CheckState.Checked)
        # Space toggles only the check of the current row; current row and preview stay.
        QTest.keyClick(tree, Qt.Key.Key_Space)
        self.app.processEvents()
        self.assertEqual(tree.topLevelItem(1).checkState(0), Qt.CheckState.Unchecked)
        self.assertEqual(tree.currentItem(), tree.topLevelItem(1))
        self.assertEqual(panel.shown_ref(), ("graph", 1))
        self.assertEqual(tree.topLevelItem(0).checkState(0), Qt.CheckState.Checked)
        # Clicking another row does not check it and moves the preview there.
        rect = tree.visualItemRect(tree.topLevelItem(2))
        QTest.mouseClick(tree.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         rect.center())
        self.app.processEvents()
        panel = self.wait_preview(dialog)
        self.assertEqual(panel.current_ref(), ("graph", 2))
        self.assertEqual(panel.shown_ref(), ("graph", 2))
        self.assertEqual(tree.topLevelItem(2).checkState(0), Qt.CheckState.Checked)
        self.assertEqual(tree.topLevelItem(1).checkState(0), Qt.CheckState.Unchecked)
        dialog.reject()
        self.app.processEvents()


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class BatchPreviewModelTests(unittest.TestCase):
    """No window: preferred pixel budget, proportions and isolated figure state."""

    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def test_fit_rect_preserves_proportions_and_centres(self):
        from PySide6.QtCore import QRect
        from trama_qt import batch_preview as bp
        bounds = QRect(10, 20, 400, 300)
        wide = bp.fit_rect(bounds, 2.0)
        self.assertEqual((wide.width(), wide.height()), (400, 200))
        self.assertEqual(wide.top(), 70)
        tall = bp.fit_rect(bounds, 0.5)
        self.assertEqual((tall.width(), tall.height()), (150, 300))
        self.assertEqual(tall.left(), 135)
        square = bp.fit_rect(bounds, 1.0)
        self.assertEqual((square.width(), square.height()), (300, 300))

    def test_preview_caps_are_applied_to_actual_pixels_after_dpi_rounding(self):
        from trama_qt import batch_preview as bp
        from analisi.figure_export import plan_export
        for width, height in ((480, 400), (40, 490), (490, 490), (20, 500), (500, 20)):
            with self.subTest(width=width, height=height):
                size = (width / 25.4, height / 25.4)
                plan = plan_export(size, {"format": "pdf", "width_mm": width})
                target = bp.preview_target(plan, 2048, 2048)
                actual = plan_export(size, bp.preview_settings(plan, target))["pixels"]
                self.assertEqual(target["pixels"], actual)
                self.assertLessEqual(max(actual), bp.MAX_PREVIEW_SIDE)
                self.assertLessEqual(actual[0] * actual[1], bp.MAX_PREVIEW_PIXELS)
                self.assertIsNone(plan["pixels"])

    def test_preview_resolution_is_bounded_by_widget_and_dpr_not_final_dpi(self):
        from trama_qt import batch_preview as bp
        huge = {"format": "png", "width_mm": 500.0, "height_mm": 300.0, "dpi": 1200,
                "pixels": [23622, 14173], "transparent": True, "svg_text": None}
        target = bp.preview_target(huge, 400, 300, 2.0)
        self.assertLessEqual(max(target["pixels"]), bp.MAX_PREVIEW_SIDE)
        self.assertLessEqual(target["pixels"][0] * target["pixels"][1], bp.MAX_PREVIEW_PIXELS)
        self.assertLess(target["pixels"][0], huge["pixels"][0] // 10)
        self.assertGreaterEqual(target["dpi"], bp.MIN_PREVIEW_DPI)
        self.assertLessEqual(target["dpi"], bp.MAX_PREVIEW_DPI)
        settings = bp.preview_settings(huge, target)
        self.assertEqual(settings["format"], "png")
        self.assertEqual(settings["width_mm"], 500.0)
        self.assertTrue(settings["transparent"])
        small = bp.preview_target(huge, 400, 300, 1.0)
        big = bp.preview_target(huge, 400, 300, 2.0)
        self.assertGreaterEqual(big["pixels"][0], small["pixels"][0])
        # Aspect ratio of the requested plan is preserved by the predicted preview pixels.
        self.assertAlmostEqual(target["pixels"][0] / target["pixels"][1], 500 / 300, delta=0.02)
        normal = {"format": "png", "width_mm": 127.0, "height_mm": 78.955, "dpi": 120,
                  "pixels": [600, 373], "transparent": True, "svg_text": None}
        preview = bp.preview_target(normal, 400, 300, 1.0)
        self.assertLessEqual(preview["pixels"][0], 400)
        self.assertLess(preview["dpi"], 600)

    def test_figure_signature_detects_content_and_size_changes(self):
        import matplotlib
        matplotlib.use("Agg", force=False)
        from matplotlib.figure import Figure
        from trama_qt import batch_preview as bp
        figure = Figure(figsize=(4, 3))
        axes = figure.add_subplot()
        axes.plot([1, 2, 3], [2, 1, 3])
        original = bp.figure_signature(figure)
        self.assertEqual(bp.figure_signature(figure), original)
        axes.set_title("Cambiato")
        changed_title = bp.figure_signature(figure)
        self.assertNotEqual(changed_title, original)
        axes.set_title("")
        self.assertEqual(bp.figure_signature(figure), original)
        axes.lines[0].set_ydata([5, 4, 3])
        self.assertNotEqual(bp.figure_signature(figure), original)
        axes.lines[0].set_ydata([2, 1, 3])
        figure.set_size_inches(5, 3.5, forward=False)
        self.assertNotEqual(bp.figure_signature(figure), original)

    def test_save_restore_figure_state_roundtrip(self):
        import matplotlib
        matplotlib.use("Agg", force=False)
        from matplotlib.figure import Figure
        from trama_qt import batch_preview as bp
        figure = Figure(figsize=(4, 3))
        axes = figure.add_subplot()
        axes.plot([1, 2, 3], [1, 4, 2])
        original = bp.save_figure_state(figure)
        figure.set_size_inches(5, 2, forward=False)
        figure.dpi = 72
        axes.set_position((0.2, 0.2, 0.5, 0.5))
        axes.set_xlim(0, 10)
        bp.restore_figure_state(figure, original)
        self.assertEqual(bp.save_figure_state(figure), original)

    def test_env_does_not_depend_on_the_reference_json(self):
        # The result extractor is separate; the module never reads atteso.json or the kit folder.
        from trama_qt import batch_preview as bp
        source = Path(bp.__file__).read_text(encoding="utf-8")
        self.assertNotIn("atteso.json", source)
        self.assertNotIn("verifica.py", source)
        self.assertNotIn("riferimenti", source)


if __name__ == "__main__":
    unittest.main()
