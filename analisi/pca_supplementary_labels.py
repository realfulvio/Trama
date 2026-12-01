"""Titles, headers and fixed cell values of the supplementary-observation tables of a PCA, in the active language.

The engine writes canonical English frames (what copies, exports and linked tables read); the result view shows the
translation. Worksheet text (labels, column names, values quoted in a reason) is copied literally.
"""
from . import pca_supplementary as engine
from .i18n import active_language, tr, translate_message


def labels(title, frame=None):
    """(caption, header names) of ``title``; English keeps the canonical names."""
    if active_language() == "en" or title not in engine.SHEETS:
        return str(title), {}
    headers = {}
    for name in (frame.columns if frame is not None else ()):
        key = f"pca.supp.header.{name}"
        if isinstance(name, str) and tr(key) != key:
            headers[name] = tr(key)
    return tr(f"pca.supp.table.{title}"), headers


def cells(title, frame):
    """``frame`` with the Status column in the active language."""
    if active_language() == "en" or title != engine.SCORES_SHEET or "Status" not in frame:
        return frame

    def shown(value):
        if value == engine.PROJECTED:
            return tr("pca.supp.status.Projected")
        return translate_message(value, "pca.supp.reason.") if isinstance(value, str) and value else value

    return frame.assign(Status=frame["Status"].map(shown))
