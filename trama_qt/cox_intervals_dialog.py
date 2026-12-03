"""Intervals (start, stop] in the Classica Qt Cox regression dialog.

The Time format choice sits first on the Data page. Single time keeps the dialog as it was: the Subject ID, Start and
Standard errors fields are hidden and left out of the recipe. Intervals shows them, calls the Time column Stop and
explains, in an information banner, what an interval row is and which outputs the format does not build; those
outputs are refused on their own control when the analysis runs.
"""
from PySide6.QtWidgets import QLabel

from analisi import cox_intervals as engine
from analisi.i18n import tr


def attach(dialog, pages):
    """Bind the format choice of an open Cox dialog; returns the banner (tests read it)."""
    choice = dialog.controls[engine.FORMAT][1]
    variables = pages["variables"]
    time_caption = dialog.rows[engine.TIME][0]
    note = QLabel(tr("coxint.limits"))
    note.setObjectName("infoBanner")
    note.setWordWrap(True)
    row = variables.getWidgetPosition(choice)[0]
    variables.insertRow(row + 1, note)

    def sync(*_args):
        intervals = choice.currentData() == engine.INTERVALS
        dialog._set_field_visibility({engine.SUBJECT: intervals, engine.START: intervals,
                                      engine.VARIANCE: intervals})
        variables.setRowVisible(note, intervals)
        time_caption.setText(tr("coxint.field.stop" if intervals else "coxint.field.time"))
        if dialog.error_field in dialog.hidden:
            dialog.clear_field_error(dialog.error_field)

    choice.currentIndexChanged.connect(sync)
    sync()
    return note
