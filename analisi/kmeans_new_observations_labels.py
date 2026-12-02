"""Titles, headers and fixed cell values of the new-observation tables of a K-means fit, in the active language.

The engine writes canonical English frames (what copies, exports and linked tables read); the result view shows the
translation. Worksheet text (labels, column names, values quoted in a reason) is copied literally.
"""
import re

from . import kmeans_new_observations as engine
from .i18n import active_language, tr, translate_message
from .kmeans_new_observations_text import RULE_ITEMS, RULE_VALUES

_CLUSTER = re.compile(r"Cluster ([1-9][0-9]*)")
_DISTANCE_TO = re.compile(r"Distance to cluster ([1-9][0-9]*)")


def _header(name):
    if not isinstance(name, str):
        return None
    if match := _CLUSTER.fullmatch(name):
        return tr("kmeans.new.header.cluster", number=match.group(1))
    if match := _DISTANCE_TO.fullmatch(name):
        return tr("kmeans.new.header.distance_to", number=match.group(1))
    key = f"kmeans.new.header.{name}"
    return tr(key) if tr(key) != key else None


def labels(title, frame=None):
    """(caption, header names) of ``title``; English keeps the canonical names."""
    if active_language() == "en" or title not in engine.SHEETS:
        return str(title), {}
    headers = {}
    for name in (frame.columns if frame is not None else ()):
        shown = _header(name)
        if shown is not None:
            headers[name] = shown
    return tr(f"kmeans.new.table.{title}"), headers


def cells(title, frame):
    """``frame`` with the Status column and the rule table in the active language."""
    if active_language() == "en":
        return frame
    if title == engine.RULE_SHEET and "Value" in frame:
        shown = frame.assign(Value=frame["Value"].map(lambda value: RULE_VALUES.get(value, value)
                                                      if isinstance(value, str) else value))
        return shown.rename(index=lambda item: RULE_ITEMS.get(item, item))
    if title != engine.ASSIGNMENTS_SHEET or "Status" not in frame:
        return frame

    def shown(value):
        if value in (engine.ASSIGNED, engine.TIE):
            return tr(f"kmeans.new.status.{value}")
        return translate_message(value, "kmeans.new.reason.") if isinstance(value, str) and value else value

    return frame.assign(Status=frame["Status"].map(shown))
