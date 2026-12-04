"""Italian and English captions for the van Elteren result sheets."""

from .i18n import tr, translate_message
from .van_elteren import STRATA, SUMMARY
from .van_elteren_text import EN

_SHEETS = {SUMMARY: "ve.sheet.summary", STRATA: "ve.sheet.strata"}
_HEADERS = {
    "Statistic": "ve.header.statistic", "Variance": "ve.header.variance", "z": "ve.header.z",
    "p": "ve.header.p", "Requested method": "ve.header.requested", "Effective method": "ve.header.effective",
    "Alternative": "ve.header.alternative", "First group": "ve.header.first",
    "Valid rows": "ve.header.valid", "Omitted rows": "ve.header.omitted",
    "Excluded rows": "ve.header.excluded", "Informative strata": "ve.header.informative",
    "Note": "ve.header.note", "Stratum": "ve.header.stratum", "N first": "ve.header.n_first",
    "N second": "ve.header.n_second", "Weight": "ve.header.weight", "Rank sum": "ve.header.rank_sum",
    "Contribution": "ve.header.contribution", "Status": "ve.header.status",
}
_STATUS = {"ok": "ve.status.ok", "monogruppo": "ve.status.one_group", "costante": "ve.status.constant",
           "nessuno_informativo": "ve.status.none"}


def labels(title, frame=None):
    names = () if frame is None else frame.columns
    headers = {name: tr(_HEADERS[name]) for name in names if name in _HEADERS}
    return tr(_SHEETS.get(title, title)), headers


def cells(title, frame):
    shown = frame.copy()
    if "Status" in shown:
        shown["Status"] = [tr(_STATUS.get(value, value)) for value in shown["Status"]]
    if title == SUMMARY:
        for name in ("Requested method", "Effective method"):
            if name in shown:
                shown[name] = [translate_message(str(value), "ve.choice.") for value in shown[name]]
        if "Alternative" in shown:
            shown["Alternative"] = [translate_message(str(value), "ve.choice.") for value in shown["Alternative"]]
        if "Note" in shown:
            shown["Note"] = [translate_message(value, "ve.note.") if isinstance(value, str) else value
                             for value in shown["Note"]]
    return shown


def _registered():
    return EN
