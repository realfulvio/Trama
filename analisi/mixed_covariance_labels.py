"""Titles, headers and fixed words of the REML covariance tables (CSH, ARH1, UN) in the active language.

The engine keeps canonical English frames, which copies, exports and linked tables read. Only the sheets of the
heterogeneous structures are relabelled here: the Model sheet when its Covariance is CSH, ARH1 or UN, and the sheets
that only those structures write. Reports of subject random effects and AR(1) keep their established view.
Worksheet text (visit, group and subject labels) is copied literally.
"""
from .i18n import active_language, translate_message, tr
from .marginal_covariance import STRUCTURES
from .mixed_covariance_text import HEADER_PREFIX, PATTERN_PREFIX, REASON_PREFIX, SHEET_PREFIX
from .mixed_marginal import COMPARISON, MODEL, SHEETS

_WORD_COLUMNS = {MODEL: ("Method", "Covariance", "Fixed effects", "Fixed-effect estimator", "Denominator df", "Status"),
                 COMPARISON: ("Status",)}


def _ours(title, frame):
    if title in SHEETS:
        return True
    return (title == MODEL and frame is not None and "Covariance" in frame
            and len(frame) and frame["Covariance"].iloc[0] in STRUCTURES)


def _word(value):
    if not isinstance(value, str):
        return value
    key = REASON_PREFIX + value
    text = tr(key)
    if text != key:
        return text
    return translate_message(value, PATTERN_PREFIX)


def labels(title, frame=None):
    """(caption, header names) of ``title``; English or an unrelated sheet keeps its own labels."""
    if active_language() == "en" or not _ours(title, frame):
        return str(title), {}
    names = {}
    candidates = [] if frame is None else [*frame.columns, frame.index.name]
    for name in candidates:
        key = HEADER_PREFIX + str(name)
        if isinstance(name, str) and tr(key) != key:
            names[name] = tr(key)
    return tr(SHEET_PREFIX + title), names


def cells(title, frame):
    """``frame`` with the fixed words translated; numbers and worksheet labels are unchanged."""
    if active_language() == "en" or not _ours(title, frame):
        return frame
    shown = frame
    for column in _WORD_COLUMNS.get(title, ()):
        if column in shown:
            shown = shown.assign(**{column: shown[column].map(_word)})
    if title == COMPARISON:
        shown = shown.rename(index=_word)
    return shown
