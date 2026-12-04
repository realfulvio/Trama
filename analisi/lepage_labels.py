"""Italian and English captions for Lepage's result sheets."""

from .i18n import tr, translate_message
from .lepage import SETTINGS, SUMMARY

_SHEETS = {SUMMARY: "lepage.sheet.summary", SETTINGS: "lepage.sheet.settings"}
_HEADERS = {
    "Statistic": "lepage.header.statistic", "p": "lepage.header.p",
    "Location component": "lepage.header.z_pos", "Dispersion component": "lepage.header.z_disp",
    "N first": "lepage.header.n_first", "N second": "lepage.header.n_second",
    "Excluded observations": "lepage.header.excluded", "Missing observations": "lepage.header.missing",
    "Status": "lepage.header.status", "Note": "lepage.header.note",
    "Tail count": "lepage.header.tail", "Assignments": "lepage.header.assignments",
    "First sample": "lepage.header.first", "Second sample": "lepage.header.second",
    "Requested method": "lepage.header.method", "Effective method": "lepage.header.effective",
    "Replications": "lepage.header.replications", "Seed": "lepage.header.seed",
    "Monte Carlo SE": "lepage.header.se",
}
_STATUS = {"ok": "lepage.status.ok", "varianza_nulla": "lepage.status.flat"}


def labels(title, frame=None):
    names = () if frame is None else frame.columns
    headers = {name: tr(_HEADERS[name]) for name in names if name in _HEADERS}
    return tr(_SHEETS.get(title, title)), headers


def cells(title, frame):
    shown = frame.copy()
    if "Status" in shown:
        shown["Status"] = [tr(_STATUS.get(value, value)) for value in shown["Status"]]
    if title == SUMMARY and "Note" in shown:
        shown["Note"] = [translate_message(value, "lepage.note.") if isinstance(value, str) else value
                         for value in shown["Note"]]
    if title == SETTINGS:
        for name in ("Requested method", "Effective method"):
            if name in shown:
                shown[name] = [translate_message(str(value), "lepage.choice.") for value in shown[name]]
    return shown
