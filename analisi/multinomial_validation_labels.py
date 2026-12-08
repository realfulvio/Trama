"""Titles, headers and fixed cells of the validation sheets of a multinomial logistic model, in the active language.

The engine writes canonical English frames (what copies, exports, linked tables and the linked graph read); the result
view shows the translation. Worksheet text (classes, levels, column and sheet names, values quoted in a reason) is
copied literally; class probabilities P(label) keep their header.
"""
from . import multinomial_validation as engine
from .i18n import active_language, tr, translate_message
from .multinomial_validation_text import EN, SETUP_ITEM_KEYS, STATE, STATUS, WORDS

_FIXED = {text: f"mnlval.status.{key}" for key, text in STATUS.items()}
_FIXED.update({text: f"mnlval.state.{key}" for key, text in STATE.items()})
_FIXED.update({text: f"mnlval.word.{key}" for key, text in WORDS.items()})
_COLUMNS = ("Mode", "State", "Status", "Predicted", "In measures")


def owns(title, frame=None):
    return title in engine.SHEETS


def _header(name):
    if not isinstance(name, str):
        return None
    key = f"mnlval.header.{name}"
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
    return tr(f"mnlval.sheet.{title}"), headers


def _fixed(value):
    return tr(_FIXED[value]) if isinstance(value, str) and value in _FIXED else value


def _detail(text):
    from .multinomial_logit_labels import translate_error
    return translate_error(text)


def _sentence(value):
    if not isinstance(value, str) or not value:
        return value
    shown = translate_message(value, "mnlval.fold.", convert={"detail": _detail})
    if shown == value:
        shown = translate_message(value, "mnlval.reason.")
    return shown if shown != value else _fixed(value)


def _setup_value(value):
    if isinstance(value, str) and value in engine.SETUP_CODES:
        return tr(f"mnlval.value.{value}")
    return _fixed(value)


def cells(title, frame):
    """``frame`` with states, statuses, reasons and the setup sheet in the active language."""
    if active_language() == "en" or title not in engine.SHEETS:
        return frame
    shown = frame
    for column in _COLUMNS:
        if column in shown:
            shown = shown.assign(**{column: shown[column].map(_fixed)})
    for column in ("Reason", "Note"):
        if column in shown:
            shown = shown.assign(**{column: shown[column].map(_sentence)})
    if title == engine.SUMMARY:
        shown = shown.rename(index=_fixed)
        shown.index.name = tr("mnlval.header.Set")
    if title == engine.SETUP and "Value" in shown:
        shown = shown.assign(Value=shown["Value"].map(_setup_value))
        shown = shown.rename(index=lambda item: tr(SETUP_ITEM_KEYS[item]) if item in SETUP_ITEM_KEYS else item)
        shown.index.name = tr("mnlval.header.Item")
    return shown


__all__ = ["cells", "labels", "owns"]
