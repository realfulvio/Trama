"""Titles, headers, fixed words and messages of the regularized discriminant analysis in the active language.

The tables shared with the linear analysis are shown by ``lda_labels``. Worksheet text is copied literally.
"""
import pandas as pd

from . import lda, lda_labels, rda
from .i18n import active_language, tr, translate_message

_TITLES = {rda.COVARIANCE: "rda.table.covariance", rda.CANDIDATES: "rda.table.candidates"}
_ITEMS = (rda.CHOICE_ITEM, rda.SHARE_ITEM, rda.SPHERE_ITEM, rda.COMPARED_ITEM, rda.FAILED_ITEM, rda.LOSS_ITEM,
          rda.CHOICE_LOSS_ITEM)
_STATES = (rda.CHOSEN, rda.VALID, rda.FAILED)
_FIELDS = {rda.SHARE: "rda.field.share", rda.SPHERE: "rda.field.sphere", rda.AUTOMATIC: "rda.field.automatic"}


def _own(prefix, name):
    text = tr(f"rda.{prefix}.{name}")
    return None if text == f"rda.{prefix}.{name}" else text


def labels(title, frame=None):
    """(caption, header names) of the table ``title``; English keeps the canonical names."""
    if active_language() == "en":
        return str(title), {}
    caption, headers = lda_labels.labels(title, frame)
    if title in _TITLES:
        caption = tr(_TITLES[title])
        headers = {name: shown for name in (frame.columns if frame is not None else ())
                   if (shown := _own("header", str(name)) or lda_labels._header(title, str(name)))}
    elif title == lda.CLASSES:
        headers["Degrees of freedom"] = tr("rda.header.Degrees of freedom")
    return caption, headers


def translate(text):
    """A message of the engine in the active language. A class or a fold may hold any punctuation, so the split of
    ``Class ... . problem`` is the first one whose problem is a known sentence."""
    text = str(text)
    if active_language() == "en":
        return text
    shown = lda_labels.translate_error(text)
    if shown != text:
        return shown
    for position in range(len(text)):
        if text.startswith(". ", position) and text.startswith(("Class ", "Fold ")):
            problem = text[position + 2:]
            inner = translate_message(problem, "rda.error.")
            if inner != problem:
                head = text[:position]
                if head.startswith("Class "):
                    return tr("rda.error.class", label=head[len("Class "):], problem=inner)
                fold, middle, label = head[len("Fold "):].partition(", class ")
                return (tr("rda.error.fold", fold=fold, label=label, problem=inner) if middle
                        else tr("rda.error.fold_only", fold=fold, problem=inner))
    return translate_message(text, "rda.error.")


def cells(title, frame):
    """``frame`` with the fixed words and the sentences of its text columns translated."""
    if active_language() == "en":
        return frame
    if title == rda.CANDIDATES:
        return frame.assign(Status=[tr(f"rda.value.{value}") if value in _STATES else value for value in frame["Status"]],
                            Reason=[translate(value) if value else value for value in frame["Reason"]])
    shown = lda_labels.cells(title, frame)
    if title == lda.SUMMARY:
        items = frame["Item"].tolist()
        shown = shown.assign(
            Item=[tr(f"rda.item.{item}") if item in _ITEMS else text for item, text in zip(items, shown["Item"])],
            Value=pd.Series([tr(f"rda.value.{value}") if item == rda.CHOICE_ITEM else value
                             for item, value in zip(items, shown["Value"])], index=shown.index, dtype=object))
    elif title == lda.NOTES:
        shown = shown.assign(Note=[translate_message(note, "rda.note.", {"problem": translate})
                                   for note in shown["Note"]])
    return shown


def describe_error(error, field=None):
    """The dialog banner for an error: translated, and naming the field it belongs to."""
    field = getattr(error, "field", field)
    text = translate(error)
    if field in _FIELDS:
        label = tr(_FIELDS[field])
        return text if label.lower() in text.lower() else f"{label}: {text}"
    return lda_labels.describe_error(text, field)
