"""Italian and English captions for the k-sample Anderson–Darling sheets."""

from .anderson_darling import GROUPS, PAIR_SHEET, POINTS, SUMMARY
from .i18n import tr, translate_message

_SHEETS = {
    SUMMARY: "adk.sheet.summary", GROUPS: "adk.sheet.groups",
    PAIR_SHEET: "adk.sheet.pairs", POINTS: "adk.sheet.points",
}
_HEADERS = {
    "A²": "adk.header.a2", "p": "adk.header.p", "p (Holm)": "adk.header.holm",
    "Family size": "adk.header.family", "Groups": "adk.header.groups", "N": "adk.header.n",
    "Group": "adk.header.group", "Missing": "adk.header.missing", "Excluded": "adk.header.excluded",
    "Requested method": "adk.header.method", "Effective method": "adk.header.effective",
    "Assignments": "adk.header.assignments", "Tail count": "adk.header.tail",
    "Replications": "adk.header.replications", "Seed": "adk.header.seed",
    "Monte Carlo SE": "adk.header.se", "99% CI lower": "adk.header.ci_low",
    "99% CI upper": "adk.header.ci_high", "Status": "adk.header.status", "Note": "adk.header.note",
    "First group": "adk.header.first", "Second group": "adk.header.second",
}
_STATUS = {"ok": "adk.status.ok", "varianza_nulla": "adk.status.flat", "budget": "adk.status.budget"}


def labels(title, frame=None):
    names = () if frame is None else frame.columns
    headers = {name: tr(_HEADERS[name]) for name in names if name in _HEADERS}
    return tr(_SHEETS.get(title, title)), headers


def cells(title, frame):
    shown = frame.copy()
    if "Status" in shown:
        shown["Status"] = [tr(_STATUS.get(value, value)) for value in shown["Status"]]
    if "Note" in shown:
        shown["Note"] = [translate_message(value, "adk.note.") if isinstance(value, str) and value else value
                         for value in shown["Note"]]
    for name in ("Requested method", "Effective method"):
        if name in shown:
            shown[name] = [translate_message(str(value), "adk.choice.") if value else value for value in shown[name]]
    return shown
