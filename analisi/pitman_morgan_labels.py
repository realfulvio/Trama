"""Italian captions for the Pitman–Morgan sheets. The stored frames stay in English."""
from .i18n import active_language, tr
from .pitman_morgan import DROPPED, PAIRS, SUMMARY
from .pitman_morgan_text import EN as _EN

_SHEETS = {SUMMARY: "pm.sheet.summary", PAIRS: "pm.sheet.pairs", DROPPED: "pm.sheet.dropped"}
_HEADERS = {
    "n": "pm.header.n", "Discarded": "pm.header.dropped", "Variance X": "pm.header.vx",
    "Variance Y": "pm.header.vy", "Ratio X/Y": "pm.header.ratio", "r": "pm.header.r", "t": "pm.header.t",
    "df": "pm.header.df", "Two-sided p": "pm.header.two", "Var X greater p": "pm.header.greater",
    "Var X smaller p": "pm.header.smaller", "Alternative": "pm.header.alternative", "p": "pm.header.p",
    "Note": "pm.header.note", "Value": "pm.header.value", "Identity": "pm.header.identity",
    "Source row": "pm.header.row", "X": "pm.header.x", "Y": "pm.header.y", "S": "pm.header.s",
    "D": "pm.header.d", "Reason": "pm.header.reason",
}
_WORDS = {
    "Two-sided": "pm.choice.two_sided", "Var X greater": "pm.choice.greater", "Var X smaller": "pm.choice.smaller",
    "X missing": "pm.reason.x_missing", "Y missing": "pm.reason.y_missing",
    "X excluded": "pm.reason.x_excluded", "Y excluded": "pm.reason.y_excluded",
}
_WORDS.update({_EN[key]: key for key in ("pm.note.ok", "pm.note.singular")})


def labels(title, frame=None):
    names = () if frame is None else frame.columns
    headers = {name: tr(_HEADERS[name]) for name in names if name in _HEADERS}
    if active_language() == "en" or title not in _SHEETS:
        return str(title), headers
    return tr(_SHEETS[title]), headers


def _word(value):
    if isinstance(value, str) and value in _WORDS:
        return tr(_WORDS[value])
    return value


def cells(title, frame):
    if title not in _SHEETS:
        return frame
    if title == SUMMARY:
        shown = frame.copy()
        shown["Value"] = [_word(value) for value in shown["Value"]]
        if active_language() != "en":
            shown = shown.rename(index=lambda name: tr(_HEADERS[name]) if name in _HEADERS else name)
        return shown
    if title == PAIRS:
        return frame
    shown = frame.copy()
    if "Reason" in shown:
        shown["Reason"] = shown["Reason"].map(_word)
    return shown


__all__ = ["cells", "labels"]
