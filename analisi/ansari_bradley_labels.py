"""Italian and English captions for the Ansari–Bradley result sheets."""

from .ansari_bradley import GROUPS, SUMMARY
from .i18n import tr, translate_message

_SHEETS = {SUMMARY: "ansari.sheet.summary", GROUPS: "ansari.sheet.groups"}
_HEADERS = {
    "Ansari A": "ansari.header.a", "Expected A": "ansari.header.expected",
    "Variance": "ansari.header.variance", "z": "ansari.header.z", "p": "ansari.header.p",
    "p greater scale": "ansari.header.p_greater", "p smaller scale": "ansari.header.p_smaller",
    "p different scales": "ansari.header.p_different", "N A": "ansari.header.n_a",
    "N B": "ansari.header.n_b", "Group A": "ansari.header.group_a", "Group B": "ansari.header.group_b",
    "Alternative": "ansari.header.alternative", "Requested method": "ansari.header.method",
    "Effective method": "ansari.header.effective", "Assignments": "ansari.header.assignments",
    "Tail count": "ansari.header.tail", "Replications": "ansari.header.replications",
    "Seed": "ansari.header.seed", "Monte Carlo SE": "ansari.header.se",
    "99% CI lower": "ansari.header.ci_low", "99% CI upper": "ansari.header.ci_high",
    "Missing": "ansari.header.missing", "Excluded": "ansari.header.excluded",
    "Status": "ansari.header.status", "Note": "ansari.header.note",
    "Group": "ansari.header.group", "N": "ansari.header.n", "Minimum": "ansari.header.minimum",
    "First quartile": "ansari.header.q1", "Median": "ansari.header.median",
    "Third quartile": "ansari.header.q3", "Maximum": "ansari.header.maximum",
}
_STATUS = {
    "ok": "ansari.status.ok",
    "varianza_nulla": "ansari.status.flat",
    "budget": "ansari.status.budget",
}


def labels(title, frame=None):
    names = () if frame is None else frame.columns
    headers = {name: tr(_HEADERS[name]) for name in names if name in _HEADERS}
    return tr(_SHEETS.get(title, title)), headers


def cells(title, frame):
    shown = frame.copy()
    if "Status" in shown:
        shown["Status"] = [tr(_STATUS.get(value, value)) for value in shown["Status"]]
    if "Note" in shown:
        shown["Note"] = [translate_message(value, "ansari.note.") if isinstance(value, str) and value else value
                         for value in shown["Note"]]
    for name in ("Alternative", "Requested method", "Effective method"):
        if name in shown:
            shown[name] = [translate_message(str(value), "ansari.choice.") if value else value for value in shown[name]]
    return shown
