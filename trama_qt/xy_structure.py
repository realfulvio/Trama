"""Lossless structural changes for editable native XY tables."""
from dataclasses import dataclass

import pandas as pd

from analisi.grid_headings import heading_bands, xy_source_roles, xy_replicate_groups
from analisi.xy_axis import AXIS, coordinates, series_values
from .strings import qt

SUMMARIES = (
    ("Mean", "SD", "N"), ("Mean", "SEM", "N"), ("Mean", "CV%", "N"),
    ("Mean", "SD"), ("Mean", "SEM"), ("Mean", "CV%"),
    ("Center", "Plus", "Minus"), ("Center", "Upper", "Lower"),
)


def field_label(field):
    if field == "Mean":
        return qt("qt.result_mean")
    if field in ("Center", "Upper", "Lower"):
        return qt("qt.xy_" + field.lower())
    return {"Plus": "+", "Minus": "−"}.get(field, field)


@dataclass(frozen=True)
class YLayout:
    family: str
    fields: tuple

    @property
    def kind(self):
        return {"single": "xy", "replicates": "XY with replicates", "summary": "XY with precomputed error"}[self.family]

    def names(self, title):
        return [f"{title} [{field}]" if field else title for field in self.fields]


def replicates(count):
    return YLayout("replicates", tuple(str(i) for i in range(1, count + 1)))


def y_structure(dataset):
    """Return a layout only when every group can be round-tripped without guessing."""
    raw, kind = dataset.raw, dataset.table_format
    roles = xy_source_roles(raw, kind)
    if not roles or not roles["y"] or not roles["x"]:
        return None
    names = list(raw.columns)
    bands, _ = heading_bands(raw, names, len(names), kind)
    actual = [names[start:stop] for i, (start, stop, band, _) in enumerate(bands)
              if start == i and band.startswith("Group ")]
    if actual != roles["y"]:
        return None
    if kind.casefold() == "xy":
        layout = YLayout("single", ("",))
    elif groups := xy_replicate_groups(raw, kind):
        layout = replicates(len(groups[0][1]))
    elif kind.casefold() == "xy with precomputed error":
        fields = tuple(name.rpartition(" [")[2].removesuffix("]") for name in roles["y"][0])
        if fields not in SUMMARIES:
            return None
        layout = YLayout("summary", fields)
    else:
        return None
    groups = []
    for group in roles["y"]:
        title = group[0] if layout.family == "single" else group[0].rpartition(" [")[0]
        if not title or group != layout.names(title):
            return None
        first = dataset.columns.index(group[0])
        if list(dataset.columns[first:first + len(group)]) != group:
            return None
        groups.append((title, group))
    return layout, groups


def convert_y(dataset, target):
    current = y_structure(dataset)
    if not current:
        raise ValueError(qt("qt.replicate_count_unavailable"))
    _, groups = current
    replacements, rename, removed, added = {}, {}, [], {}
    for title, old in groups:
        new = target.names(title)
        if old[0] != new[0]:
            rename[old[0]] = new[0]
        # Never reinterpret a measurement as an uncertainty, or SD as SEM.
        removed.extend(name for name in old[1:] if name not in new)
        added[old[0]] = [name for name in new[1:] if name not in old]
        replacements[old[0]] = new
        replacements.update((name, []) for name in old[1:])
    return replacements, rename, removed, added


def change_axis(frame, name, spec, confirm):
    """The dialog can replace existing measurements only after explicit confirmation."""
    old = frame.attrs.pop(AXIS, {})
    values = frame[name]
    if spec["mode"] == "manual":
        if old.get("mode") in ("dates", "elapsed"):
            frame[name] = coordinates(values, old)
        return
    if spec["mode"] == "series":
        numbers = series_values(spec, len(frame))
        if old.get("mode") != "series" and values.notna().any() and not confirm:
            raise ValueError(qt("qt.xy_confirm_needed"))
        frame[name] = pd.Series(numbers, index=values.index, dtype="Float64")
    else:
        if pd.api.types.is_numeric_dtype(values):
            if values.notna().any() and not confirm:
                raise ValueError(qt("qt.xy_confirm_needed"))
            frame[name] = pd.Series(pd.NA, index=values.index, dtype="string")
        coordinates(frame[name], spec)
    frame.attrs[AXIS] = dict(spec)
