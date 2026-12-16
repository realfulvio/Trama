"""Operations on a rectangular selection, in worksheet (including formula) coordinates."""
from dataclasses import dataclass

import pandas as pd

from analisi.data import MAX_CELLS, MAX_COLUMNS
from analisi.grid_data import grow_rows
from analisi.grid_headings import xy_source_roles
from analisi.worksheet_column_identity import after_insertion, store
from analisi.worksheet_text import TextStyles
from .strings import qt
from .xy_structure import YLayout, y_structure


def check_size(height, width):
    if width > MAX_COLUMNS or height * max(1, width) > MAX_CELLS:
        raise ValueError(qt("qt.table_structure_limit"))


def shiftable(dataset, box):
    top, left, bottom, right = box
    if not (0 <= top <= bottom < len(dataset.raw) and 0 <= left <= right < len(dataset.columns)):
        return False
    return all(i is not None and i not in dataset.locked_columns
               for i in dataset.source_indices[left:right + 1])


def shift_block(dataset, box, deleting):
    """Shift selected source columns vertically. Only extend the sheet for occupied cells."""
    if not shiftable(dataset, box):
        raise ValueError(qt("qt.shift_sources"))
    top, left, bottom, right = box
    count = bottom - top + 1
    raw = dataset.raw
    positions = set(dataset.source_indices[left:right + 1])
    keys = set(dataset.columns[left:right + 1])
    styles = dataset.text_styles
    selected = TextStyles({name: styles.runs[name] for name in keys if name in styles.runs})
    if deleting:
        shifted = selected.delete_rows(range(top, bottom + 1))
    else:
        shifted = selected.insert_rows(top, count)

    def move(row):
        if row < top:
            return row
        if not deleting:
            return row + count
        return row - count if row > bottom else None

    excluded = {(new, col) for row, col in dataset.excluded
                if (new := move(row) if col in positions else row) is not None}
    backgrounds = {(new, name): color for (row, name), color in dataset.cell_backgrounds.items()
                   if (new := move(row) if name in keys else row) is not None}
    height = len(raw)
    if not deleting:
        # Only the last 'count' cells of each column can overflow into spare rows.
        start = max(top, len(raw) - count)
        for key in keys:
            tail = raw[key].iloc[start:].notna().to_numpy().nonzero()[0]
            if len(tail):
                height = max(height, start + int(tail[-1]) + 1 + count)
        height = max(height, max((r + 1 for r, _ in excluded), default=0),
                     max((r + 1 for r, _ in backgrounds), default=0),
                     max((runs[-1][1] for runs in shifted.runs.values()), default=0))
        check_size(height, len(dataset.columns))

    frame = grow_rows(raw, height)
    for name in keys:
        series = frame[name]
        # pandas shifts ordinary integers through float64, losing low bits above 2**53.
        if pd.api.types.is_integer_dtype(series) or pd.api.types.is_bool_dtype(series):
            series = series.convert_dtypes()
        changed = series.copy()
        changed.iloc[top:] = series.iloc[top:].shift(-count if deleting else count).array
        frame[name] = changed
    dataset.raw = frame
    dataset.excluded = excluded
    dataset.cell_backgrounds = backgrounds
    dataset.text_styles = TextStyles({**styles.drop(keys).runs, **shifted.runs})


@dataclass(frozen=True)
class ColumnBlock:
    first: int
    stop: int
    count: int
    layout: YLayout | None = None
    group: int = 0

    def new_groups(self, title):
        title = title.strip()
        if not title:
            raise ValueError(qt("qt.block_need_name"))
        labels = [title] if self.count == 1 else [f"{title} {i + 1}" for i in range(self.count)]
        return [self.layout.names(label) if self.layout else [label] for label in labels]

    def validate(self, dataset, title):
        groups = self.new_groups(title)
        names = [name for group in groups for name in group]
        check_size(len(dataset.raw), len(dataset.columns) + len(names))
        if set(names).intersection(dataset.columns):
            raise ValueError(qt("qt.table_column_collision"))
        return groups, names


def column_block(dataset, left, right, *, after=False):
    """Expand a partial XY selection to all the members of each series it touches."""
    roles = xy_source_roles(dataset.raw, dataset.table_format)
    if roles is None:
        if (dataset.table_format.casefold() in {"grouped", "nested", "twoway", "two way"}
                or "worksheet_roles" in dataset.raw.attrs or left < 0
                or dataset.source_span(left, right + 1) is None):
            return None
        return ColumnBlock(left, right + 1, right - left + 1)
    structure = y_structure(dataset)
    if not structure:
        return None
    layout, groups = structure
    columns = dataset.columns
    members = {name: i for i, (_, names) in enumerate(groups) for name in names}
    picked = columns[left:right + 1]
    if after and (not picked or picked[0] not in members):
        # Quick insert after X or a row title still leaves the complete X block first.
        if not picked or left >= columns.index(groups[-1][1][-1]):
            return ColumnBlock(len(columns), len(columns), 1, layout, len(groups))
        if left < columns.index(groups[0][1][0]):
            at = columns.index(groups[0][1][0])
            return ColumnBlock(at, at, 1, layout, 0)
    if not picked or any(name not in members for name in picked):
        return None
    first, last = members[picked[0]], members[picked[-1]]
    start = columns.index(groups[first][1][0])
    stop = columns.index(groups[last][1][-1]) + 1
    if after:
        return ColumnBlock(stop, stop, 1, layout, last + 1)
    if stop - start != (last - first + 1) * len(layout.fields):
        return None
    return ColumnBlock(start, stop, last - first + 1, layout, first)


def spare_series_block(dataset, column, height):
    """A spare column on a structured XY sheet begins a complete new Y group."""
    roles = xy_source_roles(dataset.raw, dataset.table_format)
    if not roles:
        return None
    block = column_block(dataset, column, column, after=True)
    if not block or not block.layout:
        if dataset.table_format.casefold() == "xy" and "worksheet_roles" not in dataset.raw.attrs:
            return None
        raise ValueError(qt("qt.series_layout"))
    check_size(height, len(dataset.columns) + len(block.layout.fields))
    return block


def insert_groups(dataset, block, title):
    """Insert complete groups before the anchor in a single worksheet edit."""
    groups, names = block.validate(dataset, title)
    raw = dataset.raw
    at = block.first
    position = sum(index is not None for index in dataset.source_indices[:at])
    order = list(raw.columns)
    order[position:position] = names
    appended = pd.DataFrame(pd.NA, columns=names, index=raw.index, dtype="Float64")
    frame = pd.concat([raw, appended], axis=1).loc[:, order]
    frame.attrs = dict(raw.attrs)
    if block.layout:
        roles = xy_source_roles(raw, dataset.table_format)
        y = list(roles["y"])
        y[block.group:block.group] = groups
        frame.attrs["worksheet_roles"] = {"x": roles["x"], "y": y}
    store(frame, after_insertion(raw, *names))
    if dataset.column_order is not None:
        dataset.column_order = (*dataset.column_order[:at], *names, *dataset.column_order[at:])
    dataset.excluded = {(row, column + len(names) if column >= position else column)
                        for row, column in dataset.excluded}
    dataset.raw = frame
