"""Titles, headers and fixed words of the paired nominal sheets, in the active language.

The engine writes canonical English frames. Copy and export keep that English. The result view
translates the titles, the headers and the fixed words, and leaves category labels untouched.
"""
from . import nominal_paired as engine
from .i18n import active_language, tr, translate_message

_SHEET_KEYS = {
    engine.MATRIX_SHEET: "nominal.sheet.matrix",
    engine.MARGINS_SHEET: "nominal.sheet.margins",
    engine.TEST_SHEET: "nominal.sheet.test",
    engine.CONTRIBUTIONS_SHEET: "nominal.sheet.contributions",
}
_COLUMN_KEYS = {
    engine.CATEGORY: "nominal.header.category",
    engine.BEFORE_COUNT: "nominal.header.before_count",
    engine.AFTER_COUNT: "nominal.header.after_count",
    engine.DELTA: "nominal.header.delta",
    engine.BEFORE_SHARE: "nominal.header.before_share",
    engine.AFTER_SHARE: "nominal.header.after_share",
    engine.DELTA_SHARE: "nominal.header.delta_share",
    engine.TEST: "nominal.header.test",
    engine.STATISTIC: "nominal.header.statistic",
    engine.DF: "nominal.header.df",
    engine.NOMINAL_DF: "nominal.header.nominal_df",
    engine.P_VALUE: "nominal.header.p",
    engine.N_PAIRS: "nominal.header.n",
    engine.DISCORDANT: "nominal.header.discordant",
    engine.DISCARDED: "nominal.header.discarded",
    engine.STATUS: "nominal.header.status",
    engine.NOTE: "nominal.header.note",
    engine.CATEGORY_A: "nominal.header.category_a",
    engine.CATEGORY_B: "nominal.header.category_b",
    engine.FORWARD: "nominal.header.forward",
    engine.BACKWARD: "nominal.header.backward",
    engine.PAIR_TOTAL: "nominal.header.total",
    engine.CONTRIBUTION: "nominal.header.contribution",
}


def labels(title, frame=None):
    """(caption, header names) of the table ``title``."""
    if active_language() == "en" or title not in engine.SHEETS:
        return str(title), {}
    names = {}
    columns = []
    if frame is not None and frame.index.name:
        columns.append(frame.index.name)
    if frame is not None:
        columns.extend(frame.columns)
    category_columns = set(frame.columns) if frame is not None and title == engine.MATRIX_SHEET else set()
    for name in columns:
        if name in category_columns:
            continue
        key = _COLUMN_KEYS.get(name)
        if key and tr(key) != key:
            names[name] = tr(key)
    caption = tr(_SHEET_KEYS[title])
    return (caption if caption != _SHEET_KEYS[title] else str(title)), names


def cells(title, frame):
    """``frame`` with the fixed words of the test sheet translated."""
    if active_language() == "en" or title != engine.TEST_SHEET:
        return frame
    shown = frame.copy()
    for column in (engine.TEST, engine.STATUS, engine.NOTE):
        if column in shown.columns:
            shown[column] = shown[column].map(_sentence)
    return shown


def _sentence(value):
    if not isinstance(value, str) or not value:
        return value
    return translate_message(value, "nominal.")
