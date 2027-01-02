"""Titles, headers and fixed words of the Theil–Sen tables, in the active language.

The engine writes canonical English frames. Copy and CSV keep those frames; the result view
shows the translation. Worksheet text stays literal.
"""
from . import theil_sen as engine
from .i18n import active_language, tr, translate_message

_ITEMS = {
    "Slope": "theil.item.Slope",
    "Intercept": "theil.item.Intercept",
    "Slope low": "theil.item.Slope low",
    "Slope high": "theil.item.Slope high",
    engine.INTERCEPT: "theil.item.Intercept method",
    engine.LEVEL: "theil.item.Confidence level (%)",
    "Interval": "theil.item.Interval",
    "Usable pairs": "theil.item.Usable pairs",
    "Omitted rows": "theil.item.Omitted rows",
    "Total pairs": "theil.item.Total pairs",
    "Tied X pairs": "theil.item.Tied X pairs",
    "Slopes used": "theil.item.Slopes used",
}
_VALUES = {
    engine.SEPARATE: "theil.value.Separate",
    engine.JOINT: "theil.value.Joint",
    "Sen approximate": "theil.value.Sen approximate",
    "Limits not estimable": "theil.value.Limits not estimable",
    "Used": "theil.value.Used",
    "Omitted": "theil.value.Omitted",
}


def labels(title, frame=None):
    if active_language() == "en" or title not in engine.TITLES:
        return str(title), {}
    found = {}
    for name in frame.columns if frame is not None else ():
        key = f"theil.header.{name}"
        if tr(key) != key:
            found[name] = tr(key)
    return tr(f"theil.table.{title}"), found


def cells(title, frame):
    if active_language() == "en" or title not in engine.TITLES:
        return frame
    shown = frame
    if "Item" in shown:
        shown = shown.assign(Item=shown["Item"].map(lambda value: tr(_ITEMS[value]) if value in _ITEMS else value))
    if "Value" in shown:
        shown = shown.assign(Value=shown["Value"].map(lambda value: tr(_VALUES[value]) if value in _VALUES else value))
    if "Outcome" in shown:
        shown = shown.assign(Outcome=shown["Outcome"].map(lambda value: tr(_VALUES[value]) if value in _VALUES else value))
    if title == "Notes" and "Note" in shown:
        notes = []
        for text in shown["Note"]:
            translated = translate_message(text, "theil.note.")
            notes.append(translated)
        shown = shown.assign(Note=notes)
    return shown
