"""Titles, headers and fixed words of the stratified 2×2 tables, in the active language.

The engine writes canonical English frames. A copy, an export and a linked table read those frames. The result
view translates titles, fixed headers and fixed words, and keeps stratum names and worksheet column names literal.
"""
import pandas as pd

from . import breslow_day
from . import cmh_strata as engine
from .cmh_strata_text import EN
from .i18n import active_language, tr

_SHEET = {
    engine.SUMMARY: "cmh.sheet.summary",
    engine.STRATA: "cmh.sheet.strata",
    engine.DISTRIBUTION: "cmh.sheet.distribution",
    engine.OMITTED: "cmh.sheet.omitted",
    engine.HOMOGENEITY_SHEET: "cmh.sheet.homogeneity",
    engine.HOMOGENEITY_STRATA: "cmh.sheet.homogeneity_strata",
}
_HEADER = {
    "Informative strata": "cmh.header.informative", "Observed": "cmh.header.observed",
    "Expected": "cmh.header.expected", "Variance": "cmh.header.variance", "z": "cmh.header.z",
    "Chi-square": "cmh.header.chi2", "df": "cmh.header.df", "MH odds ratio": "cmh.header.or",
    "Odds ratio status": "cmh.header.or_status", "Asymptotic p": "cmh.header.p_asymptotic",
    "Exact p less": "cmh.header.p_less", "Exact p greater": "cmh.header.p_greater",
    "Exact p two-sided": "cmh.header.p_two", "p": "cmh.header.p",
    "Support minimum": "cmh.header.support_min", "Support maximum": "cmh.header.support_max",
    "Method requested": "cmh.header.requested", "Method used": "cmh.header.used",
    "Alternative": "cmh.header.alternative", "Exposed label": "cmh.header.exposed_label",
    "Control label": "cmh.header.control_label", "Event label": "cmh.header.event_label",
    "Direction": "cmh.header.direction", "Omitted rows": "cmh.header.omitted",
    "Deterministic strata": "cmh.header.deterministic", "Informative subjects": "cmh.header.subjects",
    "Products": "cmh.header.products", "Support values": "cmh.header.support_values",
    "Exact status": "cmh.header.exact_status", "Note": "cmh.header.note",
    "Stratum": "cmh.header.stratum", "Row": "cmh.header.row",
    "Exposed event": "cmh.header.a", "Exposed other": "cmh.header.b",
    "Control event": "cmh.header.c", "Control other": "cmh.header.d",
    "n": "cmh.header.n", "Exposed total": "cmh.header.exposed_total", "Event total": "cmh.header.event_total",
    "OR numerator": "cmh.header.or_num", "OR denominator": "cmh.header.or_den", "Status": "cmh.header.status",
    "T": "cmh.header.t", "Weight": "cmh.header.weight", "Probability": "cmh.header.probability",
    "Column": "cmh.header.column", "Reason": "cmh.header.reason",
    "Test": "cmh.header.test", "Q": "cmh.header.q", "Included strata": "cmh.header.included",
    "Common odds ratio": "cmh.header.common_or", "Method": "cmh.header.homogeneity_method",
    "Contribution": "cmh.header.contribution",
}
_WORDS = {
    engine.INFORMATIVE: "cmh.word.informative", engine.DETERMINISTIC: "cmh.word.deterministic",
    engine.FINITE: "cmh.word.finite", engine.INFINITE: "cmh.word.infinite", engine.INDEFINITE: "cmh.word.indefinite",
    engine.COMPUTED: "cmh.word.computed", engine.REFUSED: "cmh.word.refused",
    engine.NOT_REQUESTED: "cmh.word.not_requested", engine.NO_VARIANCE: "cmh.word.no_variance",
    engine.EXCLUDED: "cmh.word.excluded", engine.MISSING: "cmh.word.missing", engine.NONFINITE: "cmh.word.nonfinite",
    breslow_day.BRESLOW: "cmh.word.breslow", breslow_day.TARONE: "cmh.word.tarone",
    breslow_day.INCLUDED: "cmh.word.included", breslow_day.EXCLUDED: "cmh.word.homogeneity_excluded",
    breslow_day.DETERMINISTIC: "cmh.word.deterministic_margins", breslow_day.UNUSABLE: "cmh.word.unusable_or",
    breslow_day.TOO_FEW: "cmh.word.too_few", breslow_day.NOT_POSITIVE: "cmh.word.not_positive",
    engine.AUTOMATIC: "cmh.choice.automatic", engine.EXACT: "cmh.choice.exact",
    engine.ASYMPTOTIC: "cmh.choice.asymptotic", engine.TWO_SIDED: "cmh.choice.two",
    engine.LESS: "cmh.choice.less", engine.GREATER: "cmh.choice.greater",
    engine.EXPOSED_ROW: "cmh.word.exposed_row", engine.CONTROL_ROW: "cmh.word.control_row",
    engine.ORIGINAL_CONTROL: "cmh.word.original_control", engine.ORIGINAL_EXPOSED: "cmh.word.original_exposed",
    engine.EVENT_WORD: "cmh.word.event",
}
_NOTES = (
    ("cmh.note.nocorrection", "cmh.note.nocorrection"),
    ("cmh.note.novariance", "cmh.note.novariance"),
    ("cmh.note.exact", "cmh.note.exact"),
    ("cmh.note.asymptotic", "cmh.note.asymptotic"),
    ("cmh.note.weight_factor", "cmh.note.weight_factor"),
    ("cmh.note.homogeneity", "cmh.note.homogeneity"),
    ("cmh.note.small", "cmh.note.small"),
)


def _word(value):
    key = _WORDS.get(value)
    return tr(key) if key else value


def labels(title, frame=None):
    """(caption, header names) of the table ``title``."""
    if active_language() == "en" or title not in engine.SHEETS:
        return str(title), {}
    names = {}
    for name in (frame.columns if frame is not None else ()):
        key = _HEADER.get(name)
        if key and tr(key) != name:
            names[name] = tr(key)
    return tr(_SHEET[title]), names


def _note(text):
    if not isinstance(text, str):
        return text
    for key, _same in _NOTES:
        text = text.replace(EN[key], tr(key))
    prefix = EN["cmh.note.deterministic"].split("{names}")[0]
    if prefix in text:
        text = text.replace(prefix, tr("cmh.note.deterministic").split("{names}")[0])
    auto = EN["cmh.note.refused_auto"].split("{detail}")[0]
    exact = EN["cmh.note.refused_exact"].split("{detail}")[0]
    if auto in text:
        text = text.replace(auto, tr("cmh.note.refused_auto").split("{detail}")[0])
    if exact in text:
        text = text.replace(exact, tr("cmh.note.refused_exact").split("{detail}")[0])
    return text


def _direction(row):
    return tr("cmh.sentence.odds", exposed=_word(row["Exposed label"]), control=_word(row["Control label"]),
              event=_word(row["Event label"]))


def cells(title, frame):
    """``frame`` with the fixed words in Italian. Numbers, stratum names and column names stay literal."""
    if active_language() == "en" or title not in engine.SHEETS or frame is None or frame.empty:
        return frame
    shown = frame.copy()
    if title == engine.SUMMARY:
        shown["Odds ratio status"] = shown["Odds ratio status"].map(_word)
        shown["Method requested"] = shown["Method requested"].map(_word)
        shown["Method used"] = shown["Method used"].map(_word)
        shown["Alternative"] = shown["Alternative"].map(_word)
        shown["Exact status"] = shown["Exact status"].map(_word)
        shown["Note"] = shown["Note"].map(_note)
        shown["Direction"] = [_direction(row) for _, row in shown.iterrows()]
        return shown
    if title == engine.STRATA:
        shown["Status"] = shown["Status"].map(_word)
        return shown
    if title == engine.OMITTED:
        shown["Reason"] = shown["Reason"].map(_word)
        return shown
    if title == engine.HOMOGENEITY_SHEET:
        shown["Test"] = shown["Test"].map(_word)
        shown["Method"] = shown["Method"].map(_word)
        shown["Note"] = shown["Note"].map(_note)
        return shown
    if title == engine.HOMOGENEITY_STRATA:
        shown["Status"] = shown["Status"].map(_word)
        shown["Reason"] = shown["Reason"].map(_word)
        shown["Note"] = shown["Note"].map(_note)
        return shown
    return shown
