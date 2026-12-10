"""Tables and plots returned by workbench analyses."""
from dataclasses import dataclass, field

from matplotlib.figure import Figure
from matplotlib.lines import Line2D
import pandas as pd


@dataclass
class Result:
    tables: dict[str, pd.DataFrame]
    figure: Figure | None = None
    style_warning: str | None = None
    table_contexts: dict[str, object] = field(default_factory=dict, repr=False, compare=False)
    notices: tuple[str, ...] = ()


class ScreenOnlyLine(Line2D):
    """An interactive indicator that does not appear in exports or layout renders."""

    def draw(self, renderer):
        figure = self.get_figure(root=True)
        canvas = figure.canvas if figure is not None else None
        if canvas is None or not canvas.is_saving():
            super().draw(renderer)


def _report(values):
    return pd.DataFrame({"Value": pd.Series(values, dtype=object)})


def _plot(title, x="", y="", *, axes_class=None):
    figure = Figure(figsize=(8, 5), dpi=100, layout="constrained")
    axes = figure.add_subplot(axes_class=axes_class)
    axes.set(title=title, xlabel=x, ylabel=y)
    axes.spines[["right", "top"]].set_visible(False)
    return figure, axes
