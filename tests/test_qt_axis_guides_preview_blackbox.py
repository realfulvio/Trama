"""Black-box regression test: the existing guide/band dialogs expose the preview and numeric fields.

It only imports the pre-existing dialog classes, so on the base revision it fails on the missing behaviour
rather than on a missing module.
"""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from trama_qt.axis_guides import AxisBandsDialog, AxisGuidesDialog

try:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication, QAbstractButton, QWidget
except ImportError:
    QApplication = None


def _app():
    app = QApplication.instance() or QApplication(["trama-blackbox-tests", "-platform",
                                                  os.environ.get("QT_QPA_PLATFORM", "offscreen")])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app, dark=False)
    return app


def _axes():
    fig = Figure(figsize=(8, 5))
    FigureCanvasAgg(fig)
    ax = fig.add_subplot()
    ax.plot([1, 2, 3, 4], [1, 3, 2, 4], linestyle="None", marker="o", label="A")
    ax.set_xlim(0.5, 4.5)
    ax.set_ylim(0.5, 4.5)
    ax.legend()
    return ax


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class GuidePreviewBlackBoxTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def test_existing_dialogs_offer_preview_and_editable_numeric_position(self):
        import uuid

        ax = _axes()
        guide = {"id": str(uuid.uuid4()), "axis": "y", "value": 2.5, "tick": True, "line": True,
                 "label": "Soglia", "color": "#657486", "width": 1.0, "style": "--", "visible": True}
        band = {"id": str(uuid.uuid4()), "axis": "x", "lower": 1.5, "upper": 3.5,
                "color": "#489acc", "alpha": 0.15, "hatch": "/", "visible": True}
        dialogs = [AxisGuidesDialog(None, ax, [guide], {"y": "linear"}),
                   AxisBandsDialog(None, ax, [band], {"x": "linear"})]
        try:
            for dialog in dialogs:
                dialog.show()
                self.app.processEvents()
                self.app.processEvents()
                self.assertTrue(hasattr(dialog, "preview"), "dialogo senza anteprima")
                self.assertIsInstance(dialog.preview, QWidget)
                self.assertTrue(dialog.preview.isVisible())
                field = getattr(dialog, "value_field", None) or getattr(dialog, "lower_field", None)
                self.assertIsNotNone(field, "dialogo senza campo numerico")
                self.assertTrue(field.isVisible())
                self.assertFalse(field.text() == "")
                self.assertTrue(dialog.buttons["add"].isVisible())
                self.assertTrue(dialog.apply_button.isVisible())
                self.assertTrue(dialog.cancel_button.isVisible())
                self.assertGreaterEqual(dialog.preview.width(), 200)
                self.assertGreaterEqual(dialog.preview.height(), 150)
                dialog.reject()
                self.app.processEvents()
        finally:
            for dialog in dialogs:
                dialog.deleteLater()
            self.app.processEvents()


if __name__ == "__main__":
    unittest.main()
