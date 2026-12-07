"""Titles, headers and fixed cell values of the validation sheets of a Cox regression, in the active language.

The engine writes canonical English frames (what copies, exports, linked tables and the linked graphs read); the result
view shows the translation. Worksheet text (the sheet name, codes, values quoted in a reason) is copied literally.
"""
import re

from . import cox_validation as engine
from .cox_validation_text import EN, SETUP_ITEMS, SETUP_VALUES
from .i18n import active_language, tr, translate_message

_SURVIVAL = re.compile(r"Survival at (?P<time>.+)")
_ROLES = {"Time": "coxval.caption.role_time", "Event": "coxval.caption.role_event"}
_MEASURES = {f"coxval.measure.{name}" for name in ("Harrell C", "Uno C", "Integrated Brier score")}


def owns(title, frame=None):
    return title in engine.SHEETS


def _header(name):
    if not isinstance(name, str):
        return None
    if match := _SURVIVAL.fullmatch(name):
        return tr("coxval.header.survival", time=match.group("time"))
    key = f"coxval.header.{name}"
    return tr(key) if key in EN else None


def labels(title, frame=None):
    """(caption, header names) of ``title``; English keeps the canonical names."""
    if active_language() == "en" or title not in engine.SHEETS:
        return str(title), {}
    headers = {}
    for name in ((*frame.columns, frame.index.name) if frame is not None else ()):
        shown = _header(name)
        if shown is not None:
            headers[name] = shown
    return tr(f"coxval.sheet.{title}"), headers


def _status(value):
    if not isinstance(value, str) or not value:
        return value
    if value == engine.USED:
        return tr("coxval.outcome.Used")
    shown = translate_message(value, "coxval.status.")
    return translate_message(value, "coxval.reason.", convert={"role": _role}) if shown == value else shown


def _role(text):
    """Time and Event of a reason in the active language; a quoted predictor name stays literal."""
    return tr(_ROLES[text]) if text in _ROLES else text


def cells(title, frame):
    """``frame`` with statuses, reasons, measure names and the setup sheet in the active language."""
    if active_language() == "en" or title not in engine.SHEETS:
        return frame
    shown = frame
    for column in ("Status", "Interval", "Outcome"):
        if column in shown:
            shown = shown.assign(**{column: shown[column].map(_status)})
    if title == engine.VALIDATION_SHEET:
        shown = shown.rename(index=lambda name: tr(f"coxval.measure.{name}")
                             if f"coxval.measure.{name}" in _MEASURES else name)
        shown.index.name = tr("coxval.header.Measure")
    if title == engine.SETUP_SHEET and "Value" in shown:
        shown = shown.assign(Value=shown["Value"].map(lambda value: SETUP_VALUES.get(value, value)
                                                      if isinstance(value, str) else value))
        shown = shown.rename(index=lambda item: SETUP_ITEMS.get(item, item))
        shown.index.name = tr("coxval.header.Item")
    return shown


__all__ = ["cells", "labels", "owns"]
