"""Display labels for simple linear regression reports. Stored tables retain their schema."""
import re

from analisi import linear_diagnostics as diag, linear_departure, linear_replicates, linear_estimates as est, regression_range as ranges
from analisi.i18n import active_language, ui

_BAND_COLUMNS = ("X", "Fitted Y", "Lower", "Upper", "Band")
_COLUMNS = {
    "Regression": ("Value",),
    diag.RESIDUALS_SHEET: ("Source row", linear_replicates.MEMBER, "X", "Y", "Fitted Y", "Residual", "Leverage",
                           "Internally studentized residual", "Cook's distance"),
    ranges.CURVE_SHEET: ("X", "Predicted", "Extrapolated"),
    diag.MEAN_BAND_SHEET: _BAND_COLUMNS,
    diag.PREDICTION_BAND_SHEET: _BAND_COLUMNS,
    est.SHEET: est.COLUMNS,
}
_METRICS = (*linear_departure.METRICS, linear_replicates.MODE, "Slope", "Intercept", "Slope SE", "Slope CI 95% low", "Slope CI 95% high",
            est.SLOPE_F, est.SLOPE_DFN, est.SLOPE_DFD, est.SLOPE_DECISION, est.UNRESOLVED, *est.XCI_FIELDS,
            linear_replicates.SLOTS, linear_replicates.WIDTH, linear_replicates.MISSING,
            "X-intercept", "Reciprocal slope", "Intercept SE", "Intercept CI 95% low", "Intercept CI 95% high", "Residual SD (Sy.x)",
            diag.POINT_X, diag.POINT_Y, "Residual df", ranges.FIT_MIN, ranges.FIT_MAX, diag.NOTE_KEY)
_DIAGNOSTIC_NOTE = ("Internally studentized residuals and Cook's distance are blank where the "
                    "residual standard deviation is zero or leverage is one.")
_BAND = re.compile(r"Pointwise ([\d.eE+\-]+)% (confidence band for the mean|prediction band for a new observation)"
                   r" at (observed X|the curve coordinates) \(not simultaneous\)")
_NOTES = (
    "Pointwise confidence interval for mean Y; not a prediction interval.",
    "Inverse pointwise mean-response confidence set; not clipped to observed X.",
    "Extrapolation beyond the observed X range.",
    "No unique X estimate for a horizontal fitted line.",
    "The confidence band does not reach the selected Y.",
)


def headers(title, frame):
    if frame is None or active_language() != "it":
        return {}
    labels = {"Lower": "Limite inferiore", "Upper": "Limite superiore"}
    return {col: labels.get(col, ui(col)) for col in _COLUMNS.get(title, ()) if col in frame.columns}


def _band(text):
    match = _BAND.fullmatch(text)
    if not match:
        return text
    level, kind, domain = match.groups()
    interval = ("Banda di confidenza puntuale per la media" if kind.startswith("confidence")
                else "Banda di predizione puntuale per una nuova osservazione")
    where = "ai valori X osservati" if domain == "observed X" else "alle coordinate della curva"
    return f"{interval} al {level}%, {where} (non simultanea)"


def _note(text):
    sentences = [sentence + "." for sentence in text.removesuffix(".").split(". ")]
    return " ".join(ui(sentence) for sentence in sentences) if all(s in _NOTES for s in sentences) else text


def cell_labels(title):
    if title == "Regression":
        def value_label(text):
            if text in ("True", "False"):
                return ui("Yes" if text == "True" else "No")
            return ui(text) if text in ("Yes", "No", _DIAGNOSTIC_NOTE, *linear_departure.NOTES, *linear_replicates.MODES) else text

        return {None: lambda text: ui(text) if text in _METRICS else text, "Value": value_label}
    if active_language() != "it":
        return {}
    if title in (diag.MEAN_BAND_SHEET, diag.PREDICTION_BAND_SHEET):
        return {"Band": _band}
    if title == est.SHEET:
        return {"Direction": lambda text: ui(text) if text in ("X from Y", "Y from X") else text,
                "Confidence set": lambda text: ui(text) if text in (
                    "Bounded", "Half-line", "Two unbounded intervals", "All real values", "Empty") else text,
                "Note": _note}
    if title == ranges.CURVE_SHEET:
        return {"Extrapolated": lambda text: {"True": "Sì", "False": "No"}.get(text, text)}
    return {}
