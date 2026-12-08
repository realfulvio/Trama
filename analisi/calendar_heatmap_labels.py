"""Localized captions, headers and cells of the Calendar heat map tables.

The engine keeps English identifiers and every stored digit for exports and Copy; the Qt result view only
translates tab titles, headers, weekdays, reasons and settings in Italian.
"""
from .calendar_heatmap_catalog import CHOICE_KEYS
from .i18n import active_language, tr

_SETTINGS_ROWS = {
    "Dates": "Date",
    "Values": "Valori",
    "Row label": "Etichetta di riga",
    "First day": "Primo giorno",
    "Last day": "Ultimo giorno",
    "Daily value": "Valore di un giorno con più righe",
    "Color scale": "Scala colore",
    "Palette": "Tavolozza",
    "Color minimum": "Minimo della scala",
    "Color maximum": "Massimo della scala",
    "Color bar label": "Etichetta della barra colore",
    "Days in range": "Giorni nell’intervallo",
    "Days with data": "Giorni con dati",
    "Days without data": "Giorni senza dati",
    "Rows used": "Righe usate",
    "Skipped rows": "Righe scartate",
}
_SETTINGS_VALUES = {
    "None": "Nessuna",
    "Sequential": "Sequenziale",
    "Diverging (centred on zero)": "Divergente (centrata sullo zero)",
    "Blue–red": "Blu–rosso",
}


def _reason(value):
    key = f"calendar_heatmap.reason.{value}"
    text = tr(key)
    return value if text == key else text


def _setting_row(name):
    if name.startswith("Rows skipped: "):
        return "Righe scartate: " + _reason(name.removeprefix("Rows skipped: ")).lower()
    return _SETTINGS_ROWS.get(name, name)


def labels(title, frame=None):
    """``(tab caption, header map)`` in the active language."""
    if active_language() == "en":
        return str(title), {}
    key = f"calendar_heatmap.table.{title}"
    caption = tr(key)
    caption = str(title) if caption == key else caption
    headers = {}
    if title == "Settings":
        return caption, {"Value": tr("calendar_heatmap.header.Value")}
    for name in (frame.columns if frame is not None else ()):
        hkey = f"calendar_heatmap.header.{name}"
        text = tr(hkey)
        if text != hkey:
            headers[name] = text
    return caption, headers


def cells(title, frame):
    """Translate weekdays, reasons and settings text; numbers are never touched."""
    if active_language() == "en":
        return frame
    if title == "Settings" and "Value" in frame:
        def value(v):
            if isinstance(v, str):
                if v in CHOICE_KEYS:
                    return tr(CHOICE_KEYS[v])
                text = tr("interface." + v)
                return _SETTINGS_VALUES.get(v, v if text == "interface." + v else text)
            return v
        return frame.assign(Value=frame["Value"].map(value)).rename(index=_setting_row)
    if title == "Days" and "Weekday" in frame:
        return frame.assign(Weekday=frame["Weekday"].map(lambda v: tr(f"calendar_heatmap.weekday_name.{v}")))
    if title == "Skipped rows" and "Reason" in frame:
        return frame.assign(Reason=frame["Reason"].map(_reason))
    return frame
