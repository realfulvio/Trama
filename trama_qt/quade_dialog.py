"""Classic Qt parts of Quade's dialog.

The condition list is the Skillings–Mack order list: tick boxes, Alt+Up and Alt+Down,
and Return left to the dialog's default button.
"""

from PySide6.QtWidgets import QLabel

from analisi.i18n import tr
from analisi import quade as engine


def attach(dialog, pages):
    """Show the Monte Carlo fields only for that method, and state the complete-block rule."""
    method = dialog.controls[engine.P_METHOD][1]
    order = dialog.controls[engine.CONDITIONS][1]

    def sync_visibility():
        dialog._set_field_visibility(engine.visibility(method.currentData()))
        if dialog.error_field in dialog.hidden:
            dialog.clear_field_error(dialog.error_field)

    order.changed.connect(lambda: dialog.clear_field_error(engine.CONDITIONS))
    method.currentIndexChanged.connect(sync_visibility)
    sync_visibility()
    note = QLabel(tr("quade.note.dialog"))
    note.setObjectName("infoBanner")
    note.setWordWrap(True)
    pages["options"].addRow(note)


def message(error):
    """The banner text for a field error from this analysis."""
    return engine.describe_error(error)
