"""Localized captions, headers, and categorical cells for Ternary plot tables.

Engine tables keep canonical English column names and full float64 precision for programmatic
access, exports, and clipboard copies; the Qt result view translates displayed tab titles,
column headers, and categorical reasons/settings when the active language is Italian.
"""
from .i18n import active_language, tr

_SETTINGS_ROWS = {
    "Left (A)": "Sinistra (A)",
    "Right (B)": "Destra (B)",
    "Top (C)": "Vertice alto (C)",
    "Group": "Gruppo",
    "ID": "ID",
    "Scale": "Scala",
    "Grid step (%)": "Passo griglia (%)",
    "Show ID labels": "Mostra etichette ID",
    "Valid rows": "Righe valide",
    "Skipped rows": "Righe scartate",
    "Skipped (excluded)": "Scartate (escluse)",
    "Skipped (missing)": "Scartate (mancanti)",
    "Skipped (non-finite)": "Scartate (non finite)",
    "Skipped (negative)": "Scartate (negative)",
    "Skipped (zero sum)": "Scartate (somma nulla)",
}

_SETTINGS_VALUES = {
    "Percent (0–100%)": "Percentuale (0–100%)",
    "Fraction (0–1)": "Frazioni (0–1)",
    "None": "Nessuna",
    "Yes": "Sì",
    "No": "No",
}


def labels(title, frame=None):
    """Return ``(tab_caption, header_map)`` in the active language."""
    col_names = frame.attrs.get("ternary_vertex_columns") if frame is not None else None
    headers = {}
    if active_language() == "en":
        if col_names and title in ("Coordinates", "Skipped"):
            a_name, b_name, c_name = col_names
            if frame is not None:
                if "Raw A" in frame.columns:
                    headers["Raw A"] = f"A ({a_name})"
                if "Raw B" in frame.columns:
                    headers["Raw B"] = f"B ({b_name})"
                if "Raw C" in frame.columns:
                    headers["Raw C"] = f"C ({c_name})"
                if "Share A" in frame.columns:
                    headers["Share A"] = f"Share A ({a_name})"
                if "Share B" in frame.columns:
                    headers["Share B"] = f"Share B ({b_name})"
                if "Share C" in frame.columns:
                    headers["Share C"] = f"Share C ({c_name})"
        return str(title), headers

    key = f"ternary.table.{title}"
    caption = tr(key)
    if caption == key:
        caption = str(title)
    if title == "Settings":
        headers["Value"] = tr("ternary.header.Value")
        return caption, headers
    for name in (frame.columns if frame is not None else ()):
        if col_names and name in ("Raw A", "Raw B", "Raw C", "Share A", "Share B", "Share C"):
            a_name, b_name, c_name = col_names
            mapping = {
                "Raw A": f"A ({a_name})",
                "Raw B": f"B ({b_name})",
                "Raw C": f"C ({c_name})",
                "Share A": f"Quota A ({a_name})",
                "Share B": f"Quota B ({b_name})",
                "Share C": f"Quota C ({c_name})",
            }
            headers[name] = mapping[name]
            continue
        hkey = f"ternary.header.{name}"
        translated = tr(hkey)
        if translated != hkey:
            headers[name] = translated
    return caption, headers


def cells(title, frame):
    """Translate displayed categorical cells (Reason, Settings) without altering numeric precision."""
    if active_language() == "en":
        return frame
    if title == "Skipped" and "Reason" in frame:
        if "Code" in frame:
            reasons = [
                tr(f"ternary.reason.{code}")
                if isinstance(code, str) and tr(f"ternary.reason.{code}") != f"ternary.reason.{code}"
                else reason
                for code, reason in zip(frame["Code"], frame["Reason"], strict=True)
            ]
            return frame.assign(Reason=reasons)
        return frame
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
