"""Localized captions, headers, and cell values for Set intersections tables.

Engine tables keep canonical English identifiers and full numeric precision for programmatic access,
exports, and clipboard copies; the Qt result view translates displayed tab titles, column headers,
flags, reasons, and settings labels when the active language is Italian.
"""
from .i18n import active_language, tr
from .set_intersections_catalog import CHOICE_KEYS

_SETTINGS_ROWS = {
    "Sets": "Insiemi",
    "Row label": "Etichetta di riga",
    "Combinations in graph": "Combinazioni nel grafico",
    "Include empty combination": "Mostra combinazione vuota (000…)",
    "Classified rows": "Righe classificabili",
    "Skipped rows": "Righe scartate",
    "Excluded rows": "Righe escluse",
    "Missing-value rows": "Righe con valori mancanti",
    "Observed intersections": "Intersezioni osservate",
    "Plotted intersections": "Intersezioni nel grafico",
    "Omitted intersections": "Intersezioni non mostrate nel grafico",
}

_SETTINGS_VALUES = {
    "None": "Nessuna",
    "Yes": "Sì",
    "No": "No",
}

_REASONS = {
    "Missing value": "set_intersections.reason.missing",
    "Excluded cell": "set_intersections.reason.excluded",
}

_FLAGS = {
    "Yes": "set_intersections.flag.yes",
    "No": "set_intersections.flag.no",
}


def labels(title, frame=None):
    """Return ``(tab_caption, header_map)`` in the active language."""
    if active_language() == "en":
        return str(title), {}
    key = f"set_intersections.table.{title}"
    caption = tr(key)
    if caption == key:
        caption = str(title)
    headers = {}
    if title == "Settings":
        headers["Value"] = tr("set_intersections.header.Value")
        return caption, headers
    for name in (frame.columns if frame is not None else ()):
        hkey = f"set_intersections.header.{name}"
        translated = tr(hkey)
        if translated != hkey:
            headers[name] = translated
    return caption, headers


def cells(title, frame):
    """Translate displayed settings, graph-inclusion flags, and skip reasons without altering numeric precision."""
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
    if title == "Intersections":
        updates = {}
        if "In graph" in frame:
            updates["In graph"] = frame["In graph"].map(lambda v: tr(_FLAGS[v]) if v in _FLAGS else v)
        if "Combination" in frame:
            empty_en = "∅ (none)"
            empty_it = tr("set_intersections.label.empty_set")
            updates["Combination"] = frame["Combination"].map(lambda v: empty_it if v == empty_en else v)
        if updates:
            return frame.assign(**updates)
        return frame
    if title == "Skipped rows" and "Reason" in frame:
        return frame.assign(
            Reason=frame["Reason"].map(lambda v: tr(_REASONS[v]) if v in _REASONS else v)
        )
    return frame
