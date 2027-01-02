"""Dialog layout minima and confirmation controls on a compact desktop."""

import os
from pathlib import Path
import unittest

try:
    from PySide6.QtCore import QRect
    from PySide6.QtWidgets import QApplication, QDialogButtonBox, QWidget
except ImportError:
    QApplication = None


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class CompactDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from trama_qt import theme

        platform = os.environ.get("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", platform])
        theme.load_fonts()
        theme.apply(cls.app)

    def setUp(self):
        from analisi.i18n import active_language, set_language

        self.addCleanup(set_language, active_language())
        set_language("it")

    def assert_compact(self, dialog, confirm):
        self.addCleanup(dialog.deleteLater)
        self.addCleanup(dialog.reject)
        QWidget.resize(dialog, 651, 464)  # 683 × 512 logical px, less the frame allowance.
        dialog.show()
        self.app.processEvents()
        self.assertLessEqual(QWidget.width(dialog), 651)
        self.assertLessEqual(QWidget.height(dialog), 464)
        self.assertTrue(dialog.rect().contains(QRect(confirm.mapTo(dialog, confirm.rect().topLeft()), confirm.size())))
        self.assertTrue(confirm.isVisibleTo(dialog))
        self.assertTrue(confirm.isDefault())

    def test_graph_annotation_toolbar_fits_in_italian(self):
        from matplotlib.figure import Figure
        from trama_qt.annotations import AnnotationEditor

        dialog = AnnotationEditor(None, Figure().add_subplot())
        confirm = dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok)
        self.assert_compact(dialog, confirm)

    def test_batch_export_keeps_confirmation_below_configuration(self):
        from trama_qt.batch_export_dialog import BatchExportDialog, BatchRow

        row = BatchRow(("graph", 0), "Graph", "Preview", "Preview", (80, 60), True)
        dialog = BatchExportDialog(None, None, [row])
        dialog.format.setCurrentIndex(dialog.format.findData("png"))
        self.assert_compact(dialog, dialog.export_button)
        self.assertIsNone(dialog.preview_raster())
        self.assertFalse(dialog.preview_panel.zoom_button.isEnabled())
        self.assertFalse(dialog.export_button.isEnabled())
        self.assertIn("progetto", dialog.summary.text())

    def test_planned_contrast_actions_fit_with_a_running_sum(self):
        from analisi.anova_contrast_editor import clean_state
        from trama_qt.planned_contrasts import ContrastEditor
        from trama_qt.theme import FitScrollArea

        dialog = ContrastEditor(None, clean_state({}), lambda: (["Visit"], {"Visit": ["A", "B"]}, lambda _: None))
        dialog.add_contrast()
        dialog.set_coefficient(0, "-1")
        dialog.set_coefficient(1, "1")
        self.assert_compact(dialog, dialog.ok_button)
        dialog.set_coefficient(1, "0.5")
        self.assertFalse(dialog.validate(show=True))
        self.app.processEvents()
        viewport = dialog.findChild(FitScrollArea).viewport()
        error = dialog.weights_error
        self.assertTrue(viewport.rect().contains(QRect(error.mapTo(viewport, error.rect().topLeft()), error.size())))

    def test_excel_workbook_header_and_import_fit_in_italian(self):
        from analisi.xlsx_exchange import WorkbookReader
        from trama_qt.excel_workbook import ExcelImportDialog

        path = Path(__file__).parent / "data" / "xlsx_exchange" / "quaderno-multifoglio.xlsx"
        with WorkbookReader(path) as reader:
            dialog = ExcelImportDialog(None, reader, path)
            self.assert_compact(dialog, dialog.import_button)
            dialog.set_header("Controlli", 9)
            self.app.processEvents()
            self.assertFalse(dialog.import_button.isEnabled())
            self.assertLessEqual(QWidget.width(dialog), 651)
