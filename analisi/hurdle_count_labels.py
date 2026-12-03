"""Titles, column headers and fixed cell values of the Hurdle count regression tables, in the active language.

The engine writes canonical English frames (they are what a copy, an export and a linked table read). The result view
shows the translation of the titles, the headers and the fixed words, and copies worksheet text (levels, labels,
column names) literally.
"""
from . import hurdle_count as engine
from .hurdle_count_catalog import EN as _EN
from .i18n import _message_patterns, active_language, localized_count as number, tr, translate_message, ui

TITLES = (engine.SUMMARY, engine.ZERO_TABLE, engine.COUNT_TABLE, engine.DISPERSION, engine.CALIBRATION,
          engine.FITTED, engine.PREDICTOR_TABLE, engine.NOTES, engine.NEW_PREDICTIONS, engine.MAPPING,
          engine.GRAPH_TABLE)
_WORDS = {key[len("hurdle.value."):]: key for key in _EN if key.startswith("hurdle.value.")}
# Words a cell can hold whatever its column (status, roles, parts, distributions…), by their canonical English text.
_FIXED = {**_WORDS,
          **{_EN[key]: key for key in _EN if key.startswith(("hurdle.type.", "hurdle.role."))},
          _EN["hurdle.value.zeros"]: "hurdle.value.zeros", _EN["hurdle.value.total"]: "hurdle.value.total",
          _EN["hurdle.value.row_removed"]: "hurdle.value.row_removed"}
_TEXT_COLUMNS = ("Term", "Status", "Type", "Role", "Part", "Count distribution", "Covariance", "Parameter",
                 "Scale of SE", "Quantity")
_SENTENCES = {"Reason": "hurdle.reason.", "Note": "hurdle.note."}
_PARTS = {_EN["hurdle.part.zero"]: "hurdle.part.zero", _EN["hurdle.part.count"]: "hurdle.part.count"}


def caption(title):
    return tr(f"hurdle.table.{title}") if title in TITLES else str(title)


def _header(name):
    key = f"hurdle.header.{name}"
    if key in _EN:
        return tr(key)
    for prefix in ("P(Y = ", "P(Y > "):   # probability columns keep their notation
        if name.startswith(prefix):
            return name
    return None


def headers(frame):
    """Display names for the columns of ``frame`` that have one; predictor columns keep their worksheet name."""
    shown = {}
    for name in (*frame.columns, *frame.index.names):
        if isinstance(name, str):
            text = _header(name)
            if text is not None and text != name:
                shown[name] = text
    return shown


def labels(title, frame=None):
    """(caption, header names) of the table ``title``; ``frame`` is needed for the headers only."""
    if active_language() == "en" or title not in TITLES:
        return str(title), {}
    return caption(title), headers(frame) if frame is not None else {}


def _word(value):
    if isinstance(value, str) and value in _FIXED:
        return tr(_FIXED[value])
    return value


def cells(title, frame):
    """``frame`` with the fixed words and the sentences of its text columns translated."""
    if active_language() == "en" or title not in TITLES:
        return frame
    shown = frame
    if title == engine.SUMMARY:   # the one-row summary is labelled by the word "Model"
        shown = shown.rename(index={"Model": tr("hurdle.header.Model")})
    for column in _TEXT_COLUMNS:
        if column in shown:
            shown = shown.assign(**{column: shown[column].map(_word)})
    for column, prefix in _SENTENCES.items():
        if column in shown:
            shown = shown.assign(**{column: shown[column].map(
                lambda value, prefix=prefix: translate_message(value, prefix) if isinstance(value, str) and value
                else value)})
    return shown


def _part(value):
    return tr(_PARTS[value]) if value in _PARTS else value


def translate_error(error):
    """An engine message in the active language; worksheet names inside it are copied literally. The checks shared
    with Multinomial logistic regression raise that analysis's messages."""
    convert = {"limit": number, "count": number, "parameters": number, "iterations": number, "field": ui,
               "flag": ui, "predictors": ui, "part": _part}
    text = str(error)
    if active_language() == "en":   # the recipe field names inside become their (clearer) display names
        for key, pattern in _message_patterns("hurdle.error."):
            match = pattern.match(text)
            if match:
                values = match.groupdict()
                for name in ("field", "flag", "predictors"):
                    if name in values:
                        values[name] = ui(values[name])
                return _EN[key].format(**values)
        return text
    shown = translate_message(text, "hurdle.error.", convert)
    if shown == text:
        shown = translate_message(text, "mnl.error.", convert)
    return shown


def describe_error(error, field=None):
    """The dialog banner for an error: translated, and naming the field it belongs to."""
    field = getattr(error, "field", field)
    message = translate_error(error)
    if not field:
        return message
    label = ui(field)
    named = message.lower()
    if field.lower() not in named and label.lower() not in named:
        message = f"{label}: {message}"
    return message
