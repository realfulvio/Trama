"""Worksheet references for clustered observations and heat-map cells."""

from dataclasses import dataclass

import numpy as np


PLOT_POINTS = "_trama_cluster_points"
PLOT_CELLS = "_trama_cluster_cells"


@dataclass(frozen=True, eq=False)
class SourceRows:
    dataset_uid: str
    positions: np.ndarray  # One-based worksheet positions at calculation time.
    spans: tuple


@dataclass(frozen=True)
class SourceColumns:
    dataset_uid: str
    names_and_ids: tuple[tuple[str, str], ...]


@dataclass(frozen=True, eq=False)
class ClusterCells:
    rows: SourceRows
    columns: SourceColumns


@dataclass(frozen=True, eq=False)
class DistanceCells:
    observations: SourceRows | SourceColumns


@dataclass(frozen=True, eq=False)
class ClusterPoints:
    coordinates: np.ndarray
    groups: np.ndarray | None
    source: SourceRows | SourceColumns
    leaf_dimension: str | None = None
