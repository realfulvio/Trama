"""Localized captions, headers, and cell values for Individual response waterfall tables.

Engine tables keep canonical English identifiers and full numeric precision for programmatic access,
exports, and clipboard copies; the Qt result view translates displayed tab titles, column headers,
and categorical status/class/settings labels when the active language is Italian.
"""
from .i18n import active_language, tr

_SETTINGS_ROWS = {
    "Value mode": "Modalità valore",
    "Value column": "Colonna Valore",
    "Initial column": "Colonna Iniziale",
    "Final column": "Colonna Finale",
    "ID column": "Colonna ID",
    "Group column": "Colonna Gruppo",
    "Color by group": "Colora per gruppo",
    "Sort order": "Ordinamento",
    "Orientation": "Orientamento",
    "Lower threshold": "Soglia inferiore",
    "Upper threshold": "Soglia superiore",
    "Observations plotted": "Osservazioni disegnate",
    "Rows skipped": "Righe scartate",
    "Skipped (excluded)": "Scartate (esclusa)",
    "Skipped (missing)": "Scartate (mancante)",
    "Skipped (non-finite)": "Scartate (non finito)",
    "Skipped (non-positive initial)": "Scartate (iniziale non positivo)",
    "Above upper threshold": "Sopra la soglia superiore",
    "Intermediate": "Intermedia",
    "Below lower threshold": "Sotto la soglia inferiore",
}

_SETTINGS_VALUES = {
    "Precalculated value": "Valore già calcolato",
    "Difference": "Differenza",
    "Percent change": "Variazione percentuale",
    "Descending": "Decrescente",
    "Ascending": "Crescente",
    "Physical order": "Ordine fisico",
    "Vertical": "Verticale",
    "Horizontal": "Orizzontale",
    "Disabled": "Disattivata",
    "None": "Nessuna",
    "Yes": "Sì",
    "No": "No",
}


def labels(title, frame=None):
    """Return ``(tab_caption, header_map)`` in the active language."""
    if active_language() == "en":
        return str(title), {}
    key = f"waterfall.table.{title}"
    caption = tr(key)
    if caption == key:
        caption = str(title)
    headers = {}
    if title == "Settings":
        headers["Value"] = tr("waterfall.header.Value")
        return caption, headers
    for name in (frame.columns if frame is not None else ()):
        hkey = f"waterfall.header.{name}"
        translated = tr(hkey)
        if translated != hkey:
            headers[name] = translated
    return caption, headers


def cells(title, frame):
    """Translate displayed categorical cells (Class, Reason, Settings) without altering numbers."""
    if active_language() == "en":
        return frame
    if title == "Responses" and "Class" in frame:
        return frame.assign(
            Class=frame["Class"].map(
                lambda v: tr(f"waterfall.class.{v}") if isinstance(v, str) and v and tr(f"waterfall.class.{v}") != f"waterfall.class.{v}" else v
            )
        )
    if title == "Skipped" and "Reason" in frame:
        return frame.assign(
            Reason=frame["Reason"].map(
                lambda v: tr(f"waterfall.reason.{v}") if isinstance(v, str) and v and tr(f"waterfall.reason.{v}") != f"waterfall.reason.{v}" else v
            )
        )
    if title == "Settings" and "Value" in frame:
        def _val(v):
            if isinstance(v, bool):
                return "Sì" if v else "No"
            if isinstance(v, str):
                return _SETTINGS_VALUES.get(v, v)
            return v

        shown = frame.assign(Value=frame["Value"].map(_val))
        return shown.rename(index=lambda idx: _SETTINGS_ROWS.get(idx, idx))
    return frame
