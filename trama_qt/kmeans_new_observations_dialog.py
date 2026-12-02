"""New observations of a K-means fit in the Qt analysis dialog.

The page is the one of the supplementary observations of a PCA: the switch, the worksheet of the new rows (another
worksheet of the project), the map from each K-means variable to a column of that worksheet, an optional label column
and the switch of the per-cluster distance report. Columns with the same name as a variable are proposed; any other
choice is explicit. A variable without a column, mapped to a column the worksheet no longer has, or sharing its column
with another variable is highlighted in the map and blocks OK.

The recipe keeps the canonical English field names of ``analisi.kmeans_new_observations``. A K-means fit that never
turned the option on writes none of its keys, so older recipes stay byte for byte the same.
"""
from analisi import kmeans_new_observations as engine

from .pca_supplementary_dialog import SupplementaryEditor

PAGE = "new-observations"


class NewObservationsEditor(SupplementaryEditor):
    """Binds the new-observation keys of a K-means recipe to its page of the AnalysisDialog."""
    engine = engine
    prefix = "kmeans.new"
    names = "kmeansNew"
    flag = engine.DETAIL
    flag_key = "detail"
    flag_default = False


def message(error, field=None):
    return NewObservationsEditor.message(error, field)


def attach(dialog, pages, saved):
    """The editor when the dialog shows K-means clustering, else None."""
    if dialog.method != engine.METHOD or PAGE not in pages:
        return None
    return NewObservationsEditor(dialog, pages[PAGE], saved)


__all__ = ["NewObservationsEditor", "PAGE", "attach", "message"]
