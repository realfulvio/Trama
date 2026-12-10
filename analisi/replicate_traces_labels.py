"""Localized caption and headers of the Replicate values sheet of XY traces per replicate.

The engine keeps English sheet and column names and every stored digit for exports and Copy; the Qt result view
only translates the tab title, the headers and the Yes/No of In graph. Series and subcolumn names are worksheet
text and stay as written.
"""
from .i18n import active_language, tr
from .replicate_traces_text import HEADER_PREFIX, HEADERS, PREFIX, SHEET_PREFIX, SHEETS

SHOWN = "In graph"


def owns(title):
    return title in SHEETS


def labels(title, frame=None):
    """``(tab caption, header map)`` in the active language."""
    if active_language() == "en" or title not in SHEETS:
        return str(title), {}
    names = (*(frame.columns if frame is not None else ()), *([frame.index.name] if frame is not None else ()))
    headers = {name: tr(HEADER_PREFIX + name) for name in names if name in HEADERS}
    return tr(SHEET_PREFIX + title), headers


def cells(title, frame):
    """``frame`` with In graph shown as Yes/No in the active language; the stored values stay booleans."""
    if title not in SHEETS or SHOWN not in frame:
        return frame
    words = {True: tr(PREFIX + "yes"), False: tr(PREFIX + "no")}
    return frame.assign(**{SHOWN: frame[SHOWN].map(lambda value: words.get(bool(value), value))})
