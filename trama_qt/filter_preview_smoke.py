"""Packaged Qt check of the distinct values filter and batch preview, using the shipped examples."""
from pathlib import Path
import sys
import time
from unittest.mock import patch

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from analisi.i18n import active_language, set_language
from analisi.row_filter import VALUE_IN
from . import theme
from .batch_export_dialog import BatchExportDialog
from .filter_values import DistinctValuesDialog
from .row_filter import FilterRowsDialog
from .smoke import LANGUAGES, Smoke


class FilterPreviewSmoke(Smoke):
    def ready(self, condition):
        end = time.monotonic() + 20
        while not condition():
            if time.monotonic() >= end:
                raise TimeoutError("Preview did not finish")
            QTest.qWait(20)

    def filter_rows(self):
        def choose(picker):
            picker.show()
            picker.search_edit.setText("caff")
            self.app.processEvents()
            self.expect(picker.model.rowCount() == 2, "expected independent accented and unaccented entries")
            self.shot(picker, "values")
            picker.search_edit.setText("caffe\u0300")
            self.app.processEvents()
            self.expect(picker.model.rowCount() == 1, "Unicode search")
            picker.select_visible_btn.click()
            picker.ok_button.setFocus()
            QTest.keyClick(picker.ok_button, Qt.Key.Key_Return)
            return picker.result()

        def apply(dialog):
            dialog.show()
            self.app.processEvents()
            row = dialog._rows[0]
            row.column_combo.setCurrentIndex(1)
            row.op_combo.setCurrentIndex(row.op_combo.findData(VALUE_IN))
            row.values_btn.click()
            self.shot(dialog, "filter")
            dialog.ok_button.click()
            return dialog.result()

        with patch.object(FilterRowsDialog, "exec", apply), patch.object(DistinctValuesDialog, "exec", choose):
            self.window.actions["filter_rows"].trigger()
        self.wait()
        sheet = self.window.sheet
        frame = sheet.model().frame
        visible = [frame.iat[i, 0] for i in range(len(frame)) if not sheet.isRowHidden(i)]
        self.expect(visible == ["P06", "P07"], f"unexpected filtered IDs {visible}")
        self.shot(self.window, "filtered")

    def preview(self):
        window = self.window
        for index in range(len(window.project.runs)):
            window.open_sheet(("graph", index))
            self.wait()

        def inspect(dialog):
            dialog.show()
            self.app.processEvents()
            panel, tree = dialog.preview_panel, dialog.tree
            tree.setFocus()
            for kind in ("graph", "layout"):
                index = next(i for i, row in enumerate(dialog.rows) if row.ready and row.ref[0] == kind)
                item = tree.topLevelItem(index)
                tree.setCurrentItem(item)
                ref = dialog.rows[index].ref
                self.ready(lambda: panel.shown_ref() == ref and panel.is_rendered() and not panel.is_pending())
                self.expect(not panel.image().isNull(), f"empty {kind} preview")
                self.shot(dialog, "preview-" + kind)
            before = item.checkState(0)
            QTest.keyClick(tree, Qt.Key.Key_Space)
            self.expect(before != item.checkState(0) and panel.current_ref() == ref, "checkbox and selection")
            panel.zoom_button.click()
            self.ready(lambda: panel.zoom_dialog is not None and panel.zoom_dialog.zoom_ready)
            zoom = panel.zoom_dialog
            self.expect(zoom.ref == ref, "wrong enlarged layout")
            self.shot(zoom, "preview-zoom")
            QTest.keyClick(zoom, Qt.Key.Key_Escape)
            self.app.processEvents()
            self.expect(tree.currentItem() is item, "lost active row")
            dialog.reject()
            return dialog.result()

        with patch.object(BatchExportDialog, "exec", inspect):
            window.actions["export_batch"].trigger()

    def exercise(self, example, action):
        from .window import MainWindow
        root = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1]
        path = root / "docs" / "examples" / example
        initial = path.read_bytes()
        self.window = window = MainWindow()
        window.error = lambda error: self.problem(str(error))
        available = self.screen_rect(window)
        width, height = self.size
        window.resize(min(width, available.width() - 12), min(height, available.height() - 50))
        window.show()
        try:
            window.open_path(path)
            self.wait()
            QTest.qWait(300)
            before = self.shots
            action()
            self.expect(self.shots == before + 3, f"incomplete checks for {example}")
            self.expect(not window.project.dirty and path.read_bytes() == initial, "modified example")
        finally:
            window.project.dirty = False
            window.close()
            window.deleteLater()
            self.app.processEvents()


def run(folder, size=None):
    smoke = FilterPreviewSmoke(folder, tuple(map(int, (size or "1600x1000").split("x"))))
    previous = active_language()
    try:
        for language in LANGUAGES:
            set_language(language)
            smoke.language = language
            theme.install_qt_translations(smoke.app, language)
            smoke.exercise("Filtro-valori-distinti.alab", smoke.filter_rows)
            smoke.exercise("Anteprima-lotto.alab", smoke.preview)
    finally:
        set_language(previous)
        theme.install_qt_translations(smoke.app, previous)
    return smoke.report()
