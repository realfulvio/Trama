"""Result captions for separate covariance matrices and decision regions."""
from . import lda, lda_labels, qda
from .i18n import active_language, tr, translate_message


def labels(title, frame):
    caption, headers = lda_labels.labels(title, frame)
    if active_language() == "en":
        return caption, headers
    if title in (qda.COVARIANCE, qda.POINTS):
        caption = tr("qda.covariance" if title == qda.COVARIANCE else "qda.points")
        if frame is not None:
            headers = {name: label for name in frame.columns if (label := lda_labels._header(title, name))}
    elif title == lda.CLASSES:
        headers["Degrees of freedom"] = tr("qda.df")
    return caption, headers


def cells(title, frame):
    if active_language() == "en":
        return frame
    shown = lda_labels.cells(lda.SCORES if title == qda.POINTS else title, frame)
    if title == lda.NOTES:
        shown = shown.assign(Note=shown["Note"].map(lambda note: translate_message(note, "qda.note.")))
    return shown
