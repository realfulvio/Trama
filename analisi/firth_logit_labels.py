"""Titles, column headers and fixed cell values of the Firth logistic regression tables, in the active language.

The engine writes canonical English frames (they are what a copy, an export and a linked table read). The result view
shows the translation of the titles, the headers and the fixed words, and copies worksheet text (outcomes, levels,
column names) literally.
"""
from . import firth_logit as engine
from .i18n import active_language, localized_count as number, tr, translate_message, ui

TITLES = (engine.COEFFICIENTS, engine.MODEL_FIT, engine.PREDICTIONS, engine.PREDICTOR_TABLE, engine.NOTES,
          engine.NEW_PREDICTIONS, engine.MAPPING, engine.GRAPH_PROFILE, engine.GRAPH_DATA)
_STATUS = ("OK", "Fitted", "Predicted only", "Excluded", "Missing predictor", "Unknown level", "Invalid value")
# Fixed words a cell can hold, by the column that holds them.
_CELLS = {
    "Role": {"X axis": "firth.role.x_axis", "Fixed": "firth.role.fixed"},
    "Type": {"Categorical": "firth.type.categorical", "Continuous": "firth.type.continuous"},
    "Source": {"Recipe": "firth.source.recipe", "Default": "firth.source.default"},
    "Term": {"Intercept": "firth.value.Intercept"},
    "Test": {word: f"firth.value.{word}" for word in (engine.WALD_TEST, engine.PROFILE_TEST)},
    "Inference": {word: f"firth.value.{word}" for word in engine.INFERENCE_CHOICES},
}
# Cells that hold a sentence with worksheet text inside, or a fixed sentence.
_SENTENCES = {"Reason": "firth.reason.", "Note": "firth.note."}


def caption(title):
    return tr(f"firth.table.{title}") if title in TITLES else str(title)


def headers(frame):
    """Display names for the row index and result columns covered by the catalog."""
    names = (*frame.columns, frame.index.name)
    return {name: label for name in names
            if isinstance(name, str) and (label := tr(f"firth.header.{name}")) != f"firth.header.{name}"}


def labels(title, frame=None):
    """(caption, header names) of the table ``title``; ``frame`` is needed for the headers only."""
    if active_language() == "en" or title not in TITLES:
        return str(title), {}
    return caption(title), headers(frame) if frame is not None else {}


def _status(value):
    if not isinstance(value, str):
        return value
    if value in _STATUS:
        return tr(f"firth.value.{value}")
    # Coefficient status: one or more fixed sentences.
    parts = [key for key, text in _STATUS_SENTENCES.items() if text in value]
    if not parts:
        return value
    return " ".join(tr(key) for key in parts)


def cells(title, frame):
    """``frame`` with the fixed words and the sentences of its text columns translated."""
    if active_language() == "en" or title not in TITLES:
        return frame
    shown = frame
    for column, words in _CELLS.items():
        if column in shown:
            shown = shown.assign(**{column: shown[column].map(lambda value, words=words: tr(words[value])
                                                              if isinstance(value, str) and value in words else value)})
    if "Status" in shown:
        shown = shown.assign(Status=shown["Status"].map(_status))
    for column, prefix in _SENTENCES.items():
        if column in shown:
            shown = shown.assign(**{column: shown[column].map(
                lambda value, prefix=prefix: translate_message(value, prefix) if isinstance(value, str) and value
                else value)})
    return shown


def translate_error(error):
    """An engine message in the active language; worksheet names inside it are copied literally. The checks shared
    with Multinomial logistic regression raise that analysis's messages."""
    convert = {"limit": number, "count": number, "parameters": number, "iterations": number}
    text = str(error)
    shown = translate_message(text, "firth.error.", convert)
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


from .firth_logit_catalog import EN as _EN  # noqa: E402

_STATUS_SENTENCES = {key: text for key, text in _EN.items() if key.startswith("firth.status.") and key != "firth.status.ok"}
