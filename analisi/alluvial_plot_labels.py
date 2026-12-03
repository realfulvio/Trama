"""Localized captions, headers, and cell values for Alluvial plot tables.

Engine tables keep canonical English identifiers and full numeric precision for programmatic access,
exports, and clipboard copies; the Qt result view translates displayed tab titles, column headers,
reasons, and settings labels when the active language is Italian.
"""
from .alluvial_plot_catalog import CHOICE_KEYS
from .i18n import active_language, tr

_SETTINGS_ROWS = {
    "Stages": "Stadi",
    "Count column": "Colonna Conteggio",
    "Y axis": "Asse Y",
    "Show labels": "Mostra etichette",
    "Distinct paths": "Percorsi distinti",
    "Total count": "Conteggio totale",
    "Included rows": "Righe incluse",
    "Excluded rows": "Righe escluse",
}

_SETTINGS_VALUES = {
    "None (row counts)": "Nessuna (conteggio righe)",
    "Yes": "Sì",
    "No": "No",
}

_REASONS = {
    "Missing value": "alluvial.reason.missing",
    "Excluded cell": "alluvial.reason.excluded",
}


def labels(title, frame=None):
    """Return ``(tab_caption, header_map)`` in the active language."""
    if active_language() == "en":
        return str(title), {}
    key = f"alluvial.table.{title}"
    caption = tr(key)
    if caption == key:
        caption = str(title)
    headers = {}
    if title == "Settings":
        headers["Value"] = tr("alluvial.header.Value")
        return caption, headers
    for name in (frame.columns if frame is not None else ()):
        hkey = f"alluvial.header.{name}"
        translated = tr(hkey)
        if translated != hkey:
            headers[name] = translated
    return caption, headers


def cells(title, frame):
    """Translate displayed settings and skip-reason labels without modifying numeric precision."""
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
    if title == "Skipped rows" and "Reason" in frame:
        return frame.assign(
            Reason=frame["Reason"].map(lambda v: tr(_REASONS[v]) if v in _REASONS else v)
        )
    return frame
