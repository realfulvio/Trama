"""Title, column headers and fixed cell words of the Cumulative sheet of Meta-analysis of effect estimates.

The engine writes a canonical English frame (what a copy, an export, the linked graph and a linked table read). The
result view shows the translation of the title, the headers and the notes; study labels and numbers are shown
literally.
"""
from . import meta_cumulative as engine
from .i18n import active_language, tr, translate_message
from .meta_cumulative_text import HEADERS_IT, NOT_CALCULATED_IT, VALUES_IT

_PREFIX = engine.NOT_CALCULATED.format(reason="")


def owns(title):
    return title == engine.SHEET


def labels(title, frame=None):
    """(caption, header names) of the Cumulative sheet in the active language."""
    if active_language() == "en" or not owns(title):
        return str(title), {}
    names = list(frame.columns) if frame is not None else []
    return tr(f"metacum.table.{title}"), {name: HEADERS_IT[name] for name in names if name in HEADERS_IT}


def note(value):
    """A note of the sheet in the active language (the reason of a step not calculated is an engine message)."""
    if active_language() == "en" or not isinstance(value, str):
        return value
    if value.startswith(_PREFIX):
        return NOT_CALCULATED_IT + translate_message(value[len(_PREFIX):], "meta.error.")
    return VALUES_IT.get(value, value)


def cells(title, frame):
    """``frame`` with the notes translated; labels and numbers are unchanged."""
    if active_language() == "en" or not owns(title) or "Note" not in frame:
        return frame
    return frame.assign(Note=frame["Note"].map(note))


__all__ = ["cells", "labels", "note", "owns"]
