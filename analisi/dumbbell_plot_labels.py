"""Localized captions, headers, and categorical cells for Paired dot plot tables.

Engine tables keep canonical English column names and full float64 precision for programmatic access,
exports, and clipboard copies; the Qt result view translates displayed tab titles, column headers,
and categorical reasons/settings when the active language is Italian.
"""
from .i18n import active_language, tr

_SETTINGS_ROWS = {
    "First column": "Colonna prima misura",
    "Second column": "Colonna seconda misura",
    "Label column": "Colonna etichetta",
    "First legend label": "Etichetta legenda (prima)",
    "Second legend label": "Etichetta legenda (seconda)",
    "Sort order": "Ordinamento",
    "Show delta": "Mostra delta a destra",
    "Zero guide": "Guida verticale allo zero",
    "Valid pairs": "Coppie valide",
    "Rows skipped": "Righe scartate",
    "Skipped (excluded)": "Scartate (esclusa)",
    "Skipped (missing)": "Scartate (mancante)",
    "Skipped (non-finite)": "Scartate (non finito)",
    "Displayed window": "Finestra visualizzata",
}

_SETTINGS_VALUES = {
    "Worksheet order": "Ordine del foglio",
    "Difference ascending": "Differenza crescente",
    "Difference descending": "Differenza decrescente",
    "Absolute difference descending": "Valore assoluto della differenza decrescente",
    "None": "Nessuna",
    "Yes": "Sì",
    "No": "No",
}


def labels(title, frame=None):
    """Return ``(tab_caption, header_map)`` in the active language."""
    if active_language() == "en":
        headers = {}
        if frame is not None and title == "Pairs" and "Delta" in frame.columns:
            headers["Delta"] = tr("dumbbell.header.Delta")
        return str(title), headers
    key = f"dumbbell.table.{title}"
    caption = tr(key)
    if caption == key:
        caption = str(title)
    headers = {}
    if title == "Settings":
        headers["Value"] = tr("dumbbell.header.Value")
        return caption, headers
    for name in (frame.columns if frame is not None else ()):
        hkey = f"dumbbell.header.{name}"
        translated = tr(hkey)
        if translated != hkey:
            headers[name] = translated
    return caption, headers


def cells(title, frame):
    """Translate displayed categorical cells (Reason, Settings) without altering numbers."""
    if active_language() == "en":
        return frame
    if title == "Skipped" and "Reason" in frame:
        return frame.assign(
            Reason=frame["Reason"].map(
                lambda v: (
                    tr(f"dumbbell.reason.{v}")
                    if isinstance(v, str) and v and tr(f"dumbbell.reason.{v}") != f"dumbbell.reason.{v}"
                    else v
                )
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
