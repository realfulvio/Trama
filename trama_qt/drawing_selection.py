"""Operations on a selection of drawings in a Classic graph, in display coordinates."""
import numpy as np

from analisi.graph_shapes import MAX_SHAPES, validate_shapes
from analisi.i18n import tr
from analisi.layout_arrangement import PanelArrangement, step_layered
from analisi.shape_arrange import arrange_shapes
from analisi.shape_clipboard import FORMAT, MAX_TEXT, dump_object, dump_shape, load_shape, paste_shape
from analisi.shape_objects import (duplicate_object, edit_objects, is_locked, object_key, selected_objects,
                                   shape_transform, translated_shape)

from .strings import qt


def move_drawings(axes, records, ids, delta):
    chosen = set(ids)
    return validate_shapes([translated_shape(axes, r, delta) if r["id"] in chosen else r for r in records])


def copy_drawings(records):
    """Preserve interleaved layers and independent groups, with fresh identities."""
    objects = selected_objects(records, (r["id"] for r in records))
    copies = {r["id"]: c for group in objects for r, c in zip(group, duplicate_object(group), strict=True)}
    return [copies[r["id"]] for r in records]


# A selection is a bounded sequence of the existing single-shape records. Keeping
# their original order also preserves interleaved groups. Only the clipboard uses it.
_SELECTION_PREFIX = FORMAT + "/selection-v1\n"


def dump_selection(members):
    if len({object_key(r) for r in members}) == 1:
        text = dump_object(members)
    else:
        text = _SELECTION_PREFIX + "\n".join(dump_shape(r) for r in members)
    if len(text) > MAX_TEXT:
        raise ValueError(qt("qt.draw_clipboard_full"))
    return text


def paste_selection(records, text):
    if not text.startswith(_SELECTION_PREFIX):
        candidate, selected = paste_shape(records, text)
        return candidate, (selected,)
    if len(text) > MAX_TEXT:
        raise ValueError(tr("shape.clipboard.invalid"))
    lines = text[len(_SELECTION_PREFIX):].split("\n")
    if not 2 <= len(lines) <= MAX_SHAPES:
        raise ValueError(tr("shape.clipboard.invalid"))
    try:
        items = validate_shapes([load_shape(line) for line in lines])
    except ValueError:
        raise ValueError(tr("shape.clipboard.invalid")) from None
    if len(records) + len(items) > MAX_SHAPES:
        raise ValueError(tr("shape.error.limit"))
    copies = copy_drawings(items)
    return validate_shapes(records + copies), tuple(r["id"] for r in copies)


class DrawingSelection:
    """Snapshot for a menu refresh or a single command. Nothing survives a sheet change."""

    def __init__(self, records, ids):
        self.records = records
        self.objects = selected_objects(records, ids)
        self.ids = tuple(r["id"] for group in self.objects for r in group)
        self.locked = any(map(is_locked, self.objects))
        self.unlock = bool(self.objects) and all(map(is_locked, self.objects))

    def step(self, forward):
        """One step stays on the same side of the data and never splits a group."""
        if len(self.objects) != 1 or self.locked:
            return None
        layer = self.objects[0][0]["layer"]
        if any(r["layer"] != layer for r in self.objects[0]):
            return None
        slots = [i for i, r in enumerate(self.records) if r["layer"] == layer]
        groups = {}
        for i, record in enumerate(self.records):
            if "group" in record:
                groups.setdefault(record["group"], []).append(i)
        indices = [i for i in slots if self.records[i]["id"] in self.ids]
        # Include only whole groups. A neighbour spanning both layers is a boundary.
        whole = [group for group in groups.values() if all(i in slots for i in group)]
        partial = {i for group in groups.values() if group not in whole for i in group}
        positions = {i: pos for pos, i in enumerate(slots)}
        arrangement = PanelArrangement(groups=tuple(tuple(positions[i] for i in g) for g in whole))
        order = step_layered(arrangement, [positions[i] for i in indices], len(slots), forward=forward)
        if order is None:
            return None
        result = self.records.copy()
        for target, source in zip(slots, order.paint_order(len(slots)), strict=True):
            if target != slots[source] and target in partial:
                return None
            result[target] = self.records[slots[source]]
        return result

    def enabled(self, command):
        if not self.objects:
            return False
        if command in ("lock", "unlock"):
            return True
        if self.locked:
            return False
        if command in ("distribute_x", "distribute_y"):
            return len(self.objects) >= 3
        if command in ("group", "left", "center", "right", "top", "middle", "bottom"):
            return len(self.objects) >= 2
        if command == "ungroup":
            return any("group" in g[0] for g in self.objects)
        if command in ("forward", "backward"):
            return self.step(command == "forward") is not None
        if command == "position":
            return len(self.ids) == 1
        if command == "duplicate":
            return len(self.records) + len(self.ids) <= MAX_SHAPES
        return command in ("front", "back", "center_page", "remove")

    def apply(self, axes, command):
        records, ids = self.records, self.ids
        if command in ("group", "ungroup", "lock", "unlock"):
            if command == "lock" and self.unlock:
                command = "unlock"
            return edit_objects(records, ids, command), ids
        if command in ("forward", "backward"):
            return self.step(command == "forward"), ids
        if command in ("left", "center", "right", "distribute_x"):
            mode = "distribute" if command == "distribute_x" else command
            return arrange_shapes(axes, records, ids, horizontal=mode), ids
        if command in ("top", "middle", "bottom", "distribute_y"):
            mode = "distribute" if command == "distribute_y" else command
            return arrange_shapes(axes, records, ids, vertical=mode), ids
        selected = set(ids)
        picked = [r for r in records if r["id"] in selected]
        if command == "center_page":
            points = np.concatenate([shape_transform(axes, r).transform(r["points"]) for r in picked])
            delta = axes.figure.bbox.get_points().mean(axis=0) - (points.min(axis=0) + points.max(axis=0)) / 2
            delta[np.abs(delta) < 1e-7] = 0
            return move_drawings(axes, records, ids, delta), ids
        if command == "duplicate":
            copies = copy_drawings(picked)
            return validate_shapes(records + copies), tuple(r["id"] for r in copies)
        rest = [r for r in records if r["id"] not in selected]
        if command == "remove":
            return rest, ()
        if command not in ("front", "back"):
            raise ValueError(command)
        front = command == "front"
        picked = sorted(picked, key=lambda r: r["layer"] == "above")
        moved = [dict(r, layer="above" if front else "below") for r in picked]
        return (rest + moved if front else moved + rest), ids
