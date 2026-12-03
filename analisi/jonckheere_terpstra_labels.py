"""Titles, headers and fixed words of the Jonckheere–Terpstra sheets, in the active language.

The engine writes canonical English frames. Copy and export keep that English. The result view translates
the titles, the headers and the fixed words, and leaves group labels and numbers untouched.
"""
from . import jonckheere_terpstra as engine
from .i18n import active_language, tr, translate_message

_HEADER = "jt.header."
_SHEET_KEYS = {
    engine.TEST_SHEET: "jt.sheet.test",
    engine.GROUPS_SHEET: "jt.sheet.groups",
    engine.SETTINGS_SHEET: "jt.sheet.settings",
}


def labels(title, frame=None):
    """(caption, header names) of the table ``title``."""
    if active_language() == "en" or title not in engine.SHEETS:
        return str(title), {}
    names = {}
    columns = list(frame.columns) if frame is not None else []
    if frame is not None and frame.index.name:
        columns = [frame.index.name, *columns]
    for name in columns:
        key = _HEADER + str(name)
        if isinstance(name, str) and tr(key) != key:
            names[name] = tr(key)
    caption = tr(_SHEET_KEYS[title])
    return (caption if caption != _SHEET_KEYS[title] else str(title)), names


def cells(title, frame):
    """``frame`` with the fixed words of the sheet translated."""
    if active_language() == "en" or title not in engine.SHEETS:
        return frame
    shown = frame
    if title == engine.TEST_SHEET and "Status" in shown.columns:
        shown = shown.assign(Status=shown["Status"].map(_sentence))
    if title == engine.SETTINGS_SHEET:
        shown = shown.rename(index=_sentence)
        if "Value" in shown.columns:
            shown = shown.assign(Value=shown["Value"].map(_sentence))
    return shown


def _sentence(value):
    if not isinstance(value, str) or not value:
        return value
    return translate_message(value, "jt.")
