"""Decision regions calculated on the worker with the full quadratic model."""
from matplotlib.colors import ListedColormap

from . import lda_plot, qda
from .analysis_chain import RESULT_CONTEXT
from .field_error import FieldError
from .i18n import tr
from .pcoa_plot import palette

METHOD = "Quadratic decision region graph"
METHODS = (METHOD,)
SOURCE_TABLES = {METHOD: qda.POINTS}


def sheet_name(method=METHOD):
    return tr("qda.graph.sheet")


def graph(method, frame, options=None):
    regions = getattr(frame, "attrs", {}).get(RESULT_CONTEXT)
    if not isinstance(regions, qda.Regions) or not {"X", "Y", *lda_plot._COLUMNS}.issubset(frame.columns):
        raise FieldError(METHOD, tr("qda.graph.missing"))
    x, y = regions.x, regions.y
    result = lda_plot.draw_points(frame, "X", "Y", tr("qda.method"), regions.names, METHOD)
    axes = result.figure.axes[0]
    for label in (axes.xaxis.label, axes.yaxis.label):
        label.set_parse_math(False)
    colors = palette()
    count = int(regions.codes.max()) + 1
    cmap = ListedColormap([colors[i % len(colors)] for i in range(count)])
    mesh = axes.pcolormesh(x, y, regions.codes, shading="nearest", alpha=0.16, rasterized=True, zorder=-1,
                           cmap=cmap, vmin=-0.5, vmax=count - 0.5)
    mesh.set_gid("qda-regions")
    axes.set_xlim(float(x[0]), float(x[-1]))
    axes.set_ylim(float(y[0]), float(y[-1]))
    return result
