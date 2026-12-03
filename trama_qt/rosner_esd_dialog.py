"""Classic Qt parts of the generalized ESD dialog and its result navigation."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel

from analisi.i18n import tr
from analisi.rosner_esd import SOURCE_ROW, STATUS
from analisi import rosner_esd as engine
from . import theme


def attach(dialog, pages):
    """State the normality assumption, the per-column alpha and the N = 25 guidance."""
    note = QLabel(tr("rosner.note.dialog"))
    note.setObjectName("infoBanner")
    note.setWordWrap(True)
    pages["options"].addRow(note)


def message(error):
    """The banner text for a field error from this analysis."""
    return engine.describe_error(error)


def backgrounds(frame):
    """Status and flagged cells get a theme color. The words in those cells stay visible."""
    paint = {
        "ok": theme.color("tint").name(),
        "constant": theme.color("hint_bg").name(),
        "constant_remainder": theme.color("hint_bg").name(),
        "insufficient": theme.color("warning_bg").name(),
        "r_exceeds_limit": theme.color("warning_bg").name(),
    }
    if STATUS in frame.columns:
        column = list(frame.columns).index(STATUS) + 1
        return {(row, column): paint[status]
                for row, status in enumerate(frame[STATUS]) if status in paint}
    if "Flagged" in frame.columns:
        column = list(frame.columns).index("Flagged") + 1
        tint = theme.color("tint").name()
        return {(row, column): tint for row, flagged in enumerate(frame["Flagged"]) if bool(flagged)}
    return {}


def open_source(window, run):
    """Show the worksheet row named by the selected step or flagged observation."""
    tabs = window.result_tabs
    view = tabs.currentWidget() if tabs is not None else None
    frame = getattr(getattr(view, "model", lambda: None)(), "frame", None)
    index = view.currentIndex() if view is not None else None
    if frame is None or SOURCE_ROW not in getattr(frame, "columns", ()) or index is None or not index.isValid():
        window.status(tr("rosner.status.no_source"))
        return
    source = int(frame.iloc[index.row()][SOURCE_ROW])
    window.show_sheet("data", run.title)
    sheet = window.sheet
    if sheet is None:
        return
    model = sheet.model()
    row = source - 1
    if not 0 <= row < model.rowCount():
        window.status(tr("rosner.status.no_source"))
        return
    target = model.index(row, min(1, model.columnCount() - 1))
    sheet.setCurrentIndex(target)
    sheet.scrollTo(target, sheet.ScrollHint.PositionAtCenter)
    window.status(tr("rosner.action.source"))
