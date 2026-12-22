"""Localized captions, headers and cells of the Scatter plot with marginal histograms tables.

The engine keeps English keys and full numerical precision for exports and Copy; the Qt result view
translates tab titles, column headers, reasons and settings labels in Italian.
"""
from .i18n import active_language, tr
from .marginal_scatter_catalog import CHOICE_KEYS

_SETTINGS_ROWS = {
    "X column": "Colonna X",
    "Y column": "Colonna Y",
    "Row label": "ID riga",
    "Requested X bins": "Classi X richieste",
    "Actual X bins": "Classi X effettive",
    "Requested Y bins": "Classi Y richieste",
    "Actual Y bins": "Classi Y effettive",
    "Marginal scale": "Scala marginali",
    "Show X marginal": "Mostra istogramma X (sopra)",
    "Show Y marginal": "Mostra istogramma Y (a destra)",
    "Point marker": "Simbolo punti",
    "Point size": "Dimensione punti",
    "Point color": "Colore punti",
    "Bar color": "Colore barre",
    "Bar style": "Stile barre",
    "Valid pairs": "Coppie valide",
    "Skipped rows": "Righe scartate",
    "Plotted scatter points": "Punti tracciati nella dispersione",
    "Scatter display sampling": "Campionamento solo grafico",
    "Binning rule": "Regola classi",
    "X axis note": "Nota asse X",
    "Y axis note": "Nota asse Y",
}

_SETTINGS_VALUES = {
    "None": "Nessuno",
    "Yes": "Sì",
    "No": "No",
    "Uniform min–max bins: [lo, hi), last bin closed [lo, hi]; constant value v uses [v − 0.5, v + 0.5].": (
        "Classi uniformi min–max: [lo, hi), ultima classe chiusa [lo, hi]; valore costante v in [v − 0,5, v + 0,5]."
    ),
    "Constant axis collapsed to one bin [v − 0.5, v + 0.5].": (
        "Asse costante ridotto a una sola classe [v − 0,5, v + 0,5]."
    ),
    "Duplicate non-representable bin edges merged to preserve exact counts.": (
        "Estremi coincidenti non rappresentabili unificati per preservare i conteggi esatti."
    ),
}


def _reason(value):
    key = f"marginal_scatter.reason.{value}"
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
    key = f"marginal_scatter.table.{title}"
    caption = tr(key)
    caption = str(title) if caption == key else caption
    if title == "Settings":
        return caption, {"Value": tr("marginal_scatter.header.Value")}
    headers = {}
    for name in (frame.columns if frame is not None else ()):
        hkey = f"marginal_scatter.header.{name}"
        text = tr(hkey)
        if text != hkey:
            headers[name] = text
    return caption, headers


def cells(title, frame):
    """Translate reasons and settings text; numbers are never touched."""
    if active_language() == "en":
        return frame
    if title == "Settings" and "Value" in frame:
        def value(v):
            if isinstance(v, str):
                if v in CHOICE_KEYS:
                    return tr(CHOICE_KEYS[v])
                return _SETTINGS_VALUES.get(v, v)
            return v

        return frame.assign(Value=frame["Value"].map(value)).rename(index=_setting_row)
    if title == "Skipped rows" and "Reason" in frame:
        return frame.assign(Reason=frame["Reason"].map(_reason))
    return frame
