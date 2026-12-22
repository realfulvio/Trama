"""Italian captions for the two-sample Cramér–von Mises sheets. The stored frames stay in English."""
from .cramer_von_mises import DROPPED, JUMPS, SUMMARY
from .cramer_von_mises_text import EN as _EN
from .i18n import active_language, tr

_SHEETS = {SUMMARY: "cvm.sheet.summary", JUMPS: "cvm.sheet.jumps", DROPPED: "cvm.sheet.dropped"}
_HEADERS = {
    "n": "cvm.header.n", "m": "cvm.header.m", "N": "cvm.header.N", "T": "cvm.header.T", "p": "cvm.header.p",
    "Extremes": "cvm.header.extremes", "Assignments": "cvm.header.assignments",
    "Requested method": "cvm.header.requested", "Effective method": "cvm.header.effective",
    "Replications": "cvm.header.replications", "Seed": "cvm.header.seed",
    "Group A": "cvm.header.group_a", "Group B": "cvm.header.group_b",
    "Missing A": "cvm.header.missing_a", "Missing B": "cvm.header.missing_b",
    "Excluded A": "cvm.header.excluded_a", "Excluded B": "cvm.header.excluded_b",
    "Note": "cvm.header.note", "t": "cvm.header.t", "h": "cvm.header.h", "A": "cvm.header.A", "B": "cvm.header.B",
    "Fa": "cvm.header.Fa", "Fb": "cvm.header.Fb", "Difference": "cvm.header.difference",
    "Contribution": "cvm.header.contribution", "Source row": "cvm.header.row", "Column": "cvm.header.column",
    "Reason": "cvm.header.reason", "Value": "cvm.header.value",
}
_WORDS = {
    "Automatic": "cvm.choice.automatic", "Exact": "cvm.choice.exact", "Monte Carlo": "cvm.choice.monte_carlo",
    "Degenerate": "cvm.choice.degenerate",
    "missing": "cvm.reason.missing", "excluded": "cvm.reason.excluded",
    "response missing": "cvm.reason.response_missing", "group missing": "cvm.reason.group_missing",
    "response excluded": "cvm.reason.response_excluded", "group excluded": "cvm.reason.group_excluded",
}
_WORDS.update({_EN[key]: key for key in (
    "cvm.note.exact", "cvm.note.monte_carlo", "cvm.note.automatic_monte_carlo", "cvm.note.budget",
    "cvm.note.degenerate", "cvm.note.degenerate_budget",
)})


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
    if title == JUMPS:
        return frame
    shown = frame.copy()
    if "Reason" in shown:
        shown["Reason"] = shown["Reason"].map(_word)
    return shown


__all__ = ["cells", "labels"]
