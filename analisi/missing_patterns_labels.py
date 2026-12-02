"""Localized result sheet captions, column headers, and display cell values for Missing data patterns."""
from . import missing_patterns as engine
from .i18n import active_language, tr
from .missing_patterns_text import HEADER_PREFIX, METRIC_PREFIX, SHEET_PREFIX


def _lookup(prefix, text):
    key = prefix + text
    translated = tr(key)
    return text if translated == key else translated


def labels(title, frame=None):
    """Return localized (sheet_caption, header_map) while leaving canonical DataFrame columns intact."""
    caption = _lookup(SHEET_PREFIX, title) if title in engine.SHEETS else str(title)
    headers = {}
    if frame is not None:
        for column in frame.columns:
            text = str(column)
            translated = _lookup(HEADER_PREFIX, text)
            if translated != text:
                headers[text] = translated
    return caption, headers


def cells(title, frame):
    """Return a display copy with localized categorical labels when Italian is active."""
    if active_language() == "en":
        return frame
    if title == engine.SUMMARY_SHEET and "Metric" in frame.columns:
        return frame.assign(Metric=frame["Metric"].map(lambda value: _lookup(METRIC_PREFIX, str(value))))
    if title == engine.PATTERNS_SHEET and "In graph" in frame.columns:
        mapping = {"Yes": tr("missing_patterns.cell.Yes"), "No": tr("missing_patterns.cell.No")}
        return frame.assign(**{"In graph": frame["In graph"].map(lambda value: mapping.get(str(value), value))})
    return frame
