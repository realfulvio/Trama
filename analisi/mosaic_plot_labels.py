"""Localized captions, headers, and cell values for Mosaic plot tables.

Engine tables keep canonical English identifiers and full numeric precision for programmatic access,
exports, and clipboard copies; the Qt result view translates displayed tab titles, column headers,
and settings labels when the active language is Italian.
"""
from .i18n import active_language, tr
from .mosaic_plot_catalog import CHOICE_KEYS

_SETTINGS_ROWS = {
    "X category": "Categoria X",
    "Y category": "Categoria Y",
    "Count column": "Colonna Conteggio",
    "Color mode": "Modalità colore",
    "Tile values": "Valori nelle tessere",
    "X levels": "Livelli X",
    "Y levels": "Livelli Y",
    "Non-empty cells": "Celle non vuote",
    "Total count": "Conteggio totale",
    "Observations used": "Osservazioni usate",
    "Rows discarded": "Righe scartate",
}

_SETTINGS_VALUES = {
    "None (row counts)": "Nessuna (conteggio righe)",
}


def labels(title, frame=None):
    """Return ``(tab_caption, header_map)`` in the active language."""
    if active_language() == "en":
        return str(title), {}
    key = f"mosaic.table.{title}"
    caption = tr(key)
    if caption == key:
        caption = str(title)
    headers = {}
    if title == "Settings":
        headers["Value"] = tr("mosaic.header.Value")
        return caption, headers
    for name in (frame.columns if frame is not None else ()):
        hkey = f"mosaic.header.{name}"
        translated = tr(hkey)
        if translated != hkey:
            headers[name] = translated
    return caption, headers


def cells(title, frame):
    """Translate displayed settings labels without modifying user data or numbers."""
    if active_language() == "en":
        return frame
    if title == "Settings" and "Value" in frame:
        def _val(v):
            if isinstance(v, str):
                if v in CHOICE_KEYS:
                    return tr(CHOICE_KEYS[v])
                return _SETTINGS_VALUES.get(v, v)
            return v

        shown = frame.assign(Value=frame["Value"].map(_val))
        return shown.rename(index=lambda idx: _SETTINGS_ROWS.get(idx, idx))
    return frame
