"""Independent statistical workbench."""
from importlib import import_module

from . import blas_threads

blas_threads.pin()

_DATA_EXPORTS = ("Dataset", "formula", "load_tables")
_STATS_EXPORTS = ("describe", "ellipse", "factorial_anova", "hierarchical", "kmeans",
                  "linear", "nonlinear", "survival", "t_test")
__all__ = [*_DATA_EXPORTS, *_STATS_EXPORTS]


def __getattr__(name):
    if name in _DATA_EXPORTS:
        module = ".data"
    elif name in _STATS_EXPORTS:
        module = ".stats"
    elif name in {"data", "stats"}:
        return import_module(f".{name}", __name__)
    else:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(import_module(module, __name__), name)
    globals()[name] = value
    return value


def __dir__():
    return sorted(set(globals()).union(__all__, ("data", "stats")))
