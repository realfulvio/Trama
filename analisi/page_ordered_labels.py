"""Italian and English captions for Page's test results."""

from .i18n import translate_message
from .page_ordered import (
    CONDITION, CONDITIONS_SHEET, DISCARDED, EFFECTIVE, NOTE, NULL_MEAN, NULL_VARIANCE, PREDICTED_RANK,
    RANK_SUM, REASON, REQUESTED, SETTINGS, TEST,
)
from .page_ordered_text import text

_SHEETS = {
    TEST: "page.sheet.test",
    CONDITIONS_SHEET: "page.sheet.conditions",
    SETTINGS: "page.sheet.settings",
}
_HEADERS = {
    "N": "page.header.n",
    "Conditions": "page.header.k",
    "L": "page.header.l",
    NULL_MEAN: "page.header.null_mean",
    NULL_VARIANCE: "page.header.null_variance",
    "p": "page.header.p",
    "z": "page.header.z",
    "Assignments": "page.header.assignments",
    "Status": "page.header.status",
    CONDITION: "page.header.condition",
    PREDICTED_RANK: "page.header.predicted",
    RANK_SUM: "page.header.rank_sum",
    "Setting": "page.header.setting",
    "Value": "page.header.value",
}
_SETTINGS = {
    REQUESTED: "page.setting.requested",
    EFFECTIVE: "page.setting.effective",
    REASON: "page.setting.reason",
    "Predicted order": "page.setting.order",
    DISCARDED: "page.setting.discarded",
    "Detail": "page.setting.detail",
    NOTE: "page.setting.note",
}


def labels(title, frame):
    """Translate a Page sheet title and its column headers."""
    names = list(frame.columns)
    if frame.index.name:
        names = [frame.index.name, *names]
    headers = {name: translate_message(text(key), "page.") for name, key in _HEADERS.items() if name in names}
    return translate_message(text(_SHEETS[title]), "page."), headers


def cells(title, frame):
    """Translate stored English words. Condition names stay as written."""
    shown = frame.copy()
    if title == SETTINGS:
        shown.index = [translate_message(text(_SETTINGS[name]), "page.") if name in _SETTINGS else str(name)
                       for name in frame.index]
        shown["Value"] = [translate_message(value, "page.") if isinstance(value, str) else value
                          for value in shown["Value"]]
    elif title == TEST and "Status" in shown.columns:
        shown["Status"] = [translate_message(value, "page.") if isinstance(value, str) else value
                           for value in shown["Status"]]
    return shown
