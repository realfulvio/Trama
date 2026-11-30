"""Restore positioned pages with worksheet-linked XY graphs."""

from copy import deepcopy
from itertools import pairwise
from math import hypot, isclose
from struct import Struct, error as StructError, unpack_from

from matplotlib.colors import is_color_like
from matplotlib.figure import Figure
from matplotlib.gridspec import GridSpec
from matplotlib.lines import Line2D
from matplotlib.offsetbox import AnchoredOffsetbox, HPacker, TextArea, VPacker
from matplotlib.patches import Polygon

from .graph_annotations import MAX_FONT_NAME, STYLE_FLAGS, TextUnderline, validate_annotation
from .info import NOTE_BOLD, NOTE_ITALIC, NOTE_STYLE_MASK, NOTE_UNDERLINE, _note_styles
from .layout_arrangement import validated_arrangement
from .layout_panels import bounded_translation
from .legacy_binary import _records
from .legacy_binary_editable import _one, _require, _subgroups
from .legacy_binary_layouts import _placement_references
from .legacy_import import _identifier
from .legacy_notes import normalize_note_lines
from .legacy_restore import LEGACY_TITLE
from .legacy_zip_xy import ZIP_SPARSE_XY, render_sparse_xy


ZIP_LAYOUT = "Legacy ZIP layout"
_MAX_BYTES = 2 * 1024 * 1024
_MAX_OBJECTS = 32
_ARROW_ENDS = {1: [1], 2: [0], 3: [0, 1]}
_TEXT_PROPERTY = Struct("<HI")
_PARAGRAPH_PROPERTY = Struct("<2H")
_PARAGRAPH_ALIGNMENT = {2: "right", 6: "center", 32: "justify"}
_TEXT_ANCHOR = {"left": 0, "center": 0.5, "right": 1, "justify": 0}
_TEXT_ENCODINGS = {1252: "cp1252", 1253: "cp1253", 65001: "utf-8"}
_TEXT_TRANSFORM = Struct("<5I").pack(0, 0, 0, 1, 0)


def imported_paper(run):
    """Return the recorded page size in inches for a positioned layout."""
    if run is not None and ZIP_LAYOUT in run.options:
        return tuple(run.options[ZIP_LAYOUT]["paper"])
    return None


def imported_placeholders(run):
    """Return the empty rectangles as fractions of the saved page, for the editor only."""
    layout = run.options.get(ZIP_LAYOUT, {})
    placeholders = layout.get("placeholders", ())
    if not placeholders:
        return ()
    width, height = _page_size(layout)
    return tuple((left / width, top / height, right / width, bottom / height)
                 for left, top, right, bottom in (panel["bounds"] for panel in placeholders))


def imported_graph_panels(run):
    """Return occupied rectangles in the same coordinates as the empty panels."""
    layout = run.options.get(ZIP_LAYOUT, {})
    records = layout.get("panels", ())
    if not records:
        return ()
    width, height = _page_size(layout)
    panels = [panel.get("slot_bounds", panel["bounds"]) for panel in records]
    return tuple((left / width, top / height, right / width, bottom / height)
                 for left, top, right, bottom in panels)


def positioned_object_count(layout):
    return sum(len(collection) for _, collection in _positioned_collections(layout))


def _positioned_collections(layout):
    return ((True, layout["panels"]), (False, layout.get("placeholders", [])),
            (None, layout["connectors"]), ("text", layout.get("texts", [])))


def positioned_objects(layout):
    """Map slots, connectors and text to records in scene index order."""
    return {(occupied, index): record
            for occupied, collection in _positioned_collections(layout)
            for index, record in enumerate(collection)}


def connector_bounds(connector):
    (x0, y0), (x1, y1) = connector["ends"]
    return min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)


def positioned_arrangement(layout):
    """Use scene indices independent of paint order."""
    record = layout.get("arrangement", {})
    _require(isinstance(record, dict) and record.keys() <= {"groups", "locked", "layers"})
    return validated_arrangement(record, positioned_object_count(layout))


def set_positioned_arrangement(layout, arrangement):
    record = {}
    if arrangement.groups:
        record["groups"] = [list(group) for group in arrangement.groups]
    if arrangement.locked:
        record["locked"] = list(arrangement.locked)
    if arrangement.layers:
        record["layers"] = list(arrangement.layers)
    if record:
        layout["arrangement"] = record
    else:
        layout.pop("arrangement", None)


def editable_positioned_slots(layout, *, occupied):
    if not layout:
        return ()
    slots = layout.get("panels" if occupied else "placeholders", ())
    if not slots:
        return ()
    arrangement = positioned_arrangement(layout)
    locked = {index for group in arrangement.objects(arrangement.locked) for index in group}
    offset = 0 if occupied else len(layout["panels"])
    return tuple(i for i in range(len(slots)) if offset + i not in locked)


def positioned_graph_geometry(panel, figure, units):
    """Measure a drawing in inches, including its Cartesian frame and source scale when known."""
    if "picture" in panel:
        return None, None, None
    left, top, right, bottom = panel["bounds"]
    width, height = right - left, bottom - top
    size = width / units, height / units
    scale = None
    plot = panel["style"].get("plot")
    source = plot.get("size") if isinstance(plot, dict) else None
    if (isinstance(source, (list, tuple)) and len(source) == 2
            and all(type(value) is int and value > 0 for value in source)
            and isclose(height, width * source[1] / source[0], rel_tol=0., abs_tol=2.)):
        scale = width / source[0]
    if len(figure.axes) != 1:
        return size, None, scale
    axis = figure.axes[0]
    if (not axis.get_visible() or not axis.axison or axis.name != "rectilinear"
            or axis.get_aspect() != "auto" or axis.get_box_aspect() is not None
            or axis.get_axes_locator() is not None):
        return size, None, scale
    x, y, w, h = axis.get_position().bounds
    slot_left, slot_top, slot_right, slot_bottom = panel.get("slot_bounds", panel["bounds"])
    slot_width, slot_height = slot_right - slot_left, slot_bottom - slot_top
    bounds = ((left + x * width - slot_left) / slot_width,
              (slot_bottom - bottom + y * height) / slot_height,
              w * width / slot_width, h * height / slot_height)
    return size, bounds, scale


def fitted_panel(bounds, title, size, *, style=None, picture=None):
    """Use the reserved origin and fit the drawing inside the rectangle with its aspect ratio."""
    left, top, right, bottom = bounds
    width, height = size
    plot = style.get("plot") if style is not None else None
    if plot is not None:
        width, height = plot["size"]
    fit = min((right - left) / width, (bottom - top) / height)
    panel = {"title": title, "bounds": [left, top, left + width * fit, top + height * fit]}
    if picture is not None:
        panel["picture"] = list(picture)
    else:
        panel["style"] = style
        if plot is not None:
            panel["axes_box"] = plot["axes_box"]
    return panel


def position_panels(layout, bounds_by_panel):
    """Position slots, connectors and text within the page."""
    units = layout["units_per_inch"]
    width, height = (size * units for size in layout["paper"])
    objects = positioned_objects(layout)
    for (occupied, index), bounds in bounds_by_panel.items():
        _require(type(index) is int and (occupied, index) in objects)
        record = objects[occupied, index]
        bounds = [
            min(max(value, 0.), edge) if -units * 1e-8 <= value <= edge + units * 1e-8 else value
            for value, edge in zip(bounds, (width, height, width, height), strict=True)
        ]
        new_left, new_top, new_right, new_bottom = bounds
        if occupied is None:
            left, top, right, bottom = connector_bounds(record)
            _require(0 <= new_left <= new_right <= width and 0 <= new_top <= new_bottom <= height
                     and (new_left == new_right) == (left == right)
                     and (new_top == new_bottom) == (top == bottom))
            record["ends"] = [[new_left if x == left else new_right, new_top if y == top else new_bottom]
                              for x, y in record["ends"]]
            continue
        _require(0 <= new_left < new_right <= width and 0 <= new_top < new_bottom <= height)
        current = record.get("slot_bounds", record["bounds"])
        if all(isclose(old, new, rel_tol=0., abs_tol=1e-9) for old, new in zip(current, bounds, strict=True)):
            continue
        if occupied == "text":
            old_height = current[3] - current[1]
            new_height = new_bottom - new_top
            if not isclose(old_height, new_height, rel_tol=0., abs_tol=1e-8):
                record["size"] *= new_height / old_height
            record["bounds"] = bounds
        elif "slot_bounds" in record:
            left, top, right, bottom = current
            old_left, old_top, old_right, old_bottom = record["bounds"]
            x_scale = (new_right - new_left) / (right - left)
            y_scale = (new_bottom - new_top) / (bottom - top)
            record["bounds"] = [
                new_left + (old_left - left) * x_scale, new_top + (old_top - top) * y_scale,
                new_left + (old_right - left) * x_scale, new_top + (old_bottom - top) * y_scale,
            ]
            record["slot_bounds"] = bounds
        else:
            record["bounds"] = bounds
    _page_size(layout)


def can_duplicate_positioned_panels(layout, count):
    return 0 < count <= _MAX_OBJECTS - positioned_object_count(layout)


def duplicate_positioned_panels(layout, selected):
    """Append a copy of each selected object in the foreground, keeping groups together."""
    arrangement = positioned_arrangement(layout)
    collections = dict(_positioned_collections(layout))
    objects = positioned_objects(layout)
    keys = tuple(objects)
    count = len(keys)
    _require(all(type(i) is int and 0 <= i < count for i in selected))
    picked = sorted(index for group in arrangement.objects(selected) for index in group)
    _require(can_duplicate_positioned_panels(layout, len(picked)))
    width, height = _page_size(layout)
    bounds = {}
    for index in picked:
        key = keys[index]
        record = objects[key]
        bounds[index] = connector_bounds(record) if key[0] is None else record.get("slot_bounds", record["bounds"])
    left, top, right, bottom = zip(*bounds.values(), strict=True)
    rect = min(left), min(top), max(right), max(bottom)
    step = layout["units_per_inch"] / 12  # Six points on the saved page.
    dx, dy = bounded_translation(rect, (step if rect[2] + step <= width else -step,
                                        step if rect[3] + step <= height else -step), (width, height))

    copies = {index: count + offset for offset, index in enumerate(picked)}
    layers = {occupied: [] for occupied in collections}
    for index, (occupied, _) in enumerate(keys):
        layers[occupied].append(index)
    targets, copied_keys = {}, {}
    for index in picked:
        key = keys[index]
        occupied, _ = key
        collection = collections[occupied]
        target = occupied, len(collection)
        collection.append(deepcopy(objects[key]))
        layers[occupied].append(copies[index])
        left, top, right, bottom = bounds[index]
        targets[target] = (left + dx, top + dy, right + dx, bottom + dy)
        copied_keys[index] = target
    order = [index for collection in layers.values() for index in collection]
    set_positioned_arrangement(layout, arrangement.append_copies(copies).remap(order))
    position_panels(layout, targets)
    copied_indices = {key: index for index, key in enumerate(positioned_objects(layout))}
    return {index: copied_indices[target] for index, target in copied_keys.items()}


def _positioned_records(data, fen_id, *, zip_profile=False):
    records, identifiers, factors = [], [], []
    for tag, path, payload in _records(data):
        if path == (1,) and tag == 0x8035:
            _require(len(payload) == 2)
            identifiers.append(unpack_from("<H", payload)[0])
        elif path == (1,) and tag == 0xA1:
            _require(len(payload) == 104)
            units, = unpack_from("<i", payload)
            # This ZIP document profile stores layout rectangles at 600 units per inch.
            if zip_profile and units == 500 and unpack_from("<2i", payload, 16) == (1100, 2):
                units = 600
            factors.append(units)
        elif path[:2] == (1, 53):
            records.append((tag, path[2:], payload))
    _require(identifiers == [fen_id] and len(factors) == 1 and 0 < factors[0] <= 2400)
    return records, factors[0]


def _connector(records):
    style = _one(records, 0x23)
    _require(len(style) == 26 and style[7] == 0)
    thickness, = unpack_from("<f", style, 22)
    (path_header, points), = list(_subgroups(records, 0x80D8))
    _require(len(path_header) == 32 and unpack_from("<I", path_header)[0] == 2)
    points = [payload for tag, path, payload in points if tag == 0xD9 and not path]
    _require(len(points) == 2 and 0 < thickness <= 200)
    ends, endpoint_flags = [], []
    for point in points:
        _require(len(point) == 20 and unpack_from("<I", point)[0] == 2)
        ends.append(list(unpack_from("<2i", point, 4)))
        endpoint_flags.append(unpack_from("<2I", point, 12))
    _require(ends[0] != ends[1] and endpoint_flags in ([(0, 0), (0, 0)], [(0, 0x400), (0, 0x401)]))
    connector = {"ends": ends, "color": "#" + bytes(style[4:7]).hex(), "thickness": thickness}
    direction, profile, size = unpack_from("<3H", style, 8)
    if direction in _ARROW_ENDS and (profile, size) == (1, 0):
        connector["arrow_ends"] = _ARROW_ENDS[direction].copy()
    return connector


def _layout_font_names(archive):
    """Read the font identifiers and names in the ZIP project's font table."""
    try:
        member = archive.getinfo("misc/used_fonts.bin")
        _require(32 <= member.file_size <= _MAX_BYTES)
        data = archive.read(member)
        magic, header_size, count, stride, names, name_bytes, rows, row_bytes = unpack_from("<4s7I", data)
        _require((magic, header_size, stride, names) == (b"PCFF", 32, 44, 32)
                 and rows == names + name_bytes and row_bytes == count * stride and rows + row_bytes == len(data))
        fonts = {}
        for offset in range(rows, len(data), stride):
            identifier, _, start, length = unpack_from("<4I", data, offset)
            _require(identifier not in fonts and 0 < length <= MAX_FONT_NAME and start + length <= name_bytes)
            name = data[names + start:names + start + length].decode("ascii")
            _require(name.isprintable() and bool(name.strip()))
            fonts[identifier] = name
        return fonts
    except (KeyError, ValueError, StructError):
        return {}


def _layout_text(header, records, fonts):
    """Restore a horizontal note and its saved typography."""
    _require(bytes(_one(records, 0x22)) == _TEXT_TRANSFORM)
    base = 0x1000 if any(tag == 0x902B and not path for tag, path, _ in records) else 0
    group = base + 0x2B
    text_header = _one(records, 0x8000 + group)
    raw, = (payload for tag, path, payload in records if tag == base + 0x2C and path == (group,))
    style, = (payload for tag, path, payload in records if tag == base + 0x2D and path == (group,))
    paragraph, = (payload for tag, path, payload in records if tag == base + 0x2E and path == (group,))
    _require(len(text_header) == 18 and unpack_from("<H", text_header, 6)[0] == len(raw))
    start, fields = _PARAGRAPH_PROPERTY.unpack_from(paragraph)
    _require(start == 0 and len(paragraph) == (fields + 1) * _PARAGRAPH_PROPERTY.size)
    paragraph_properties = dict(_PARAGRAPH_PROPERTY.iter_unpack(paragraph[_PARAGRAPH_PROPERTY.size:]))
    _require(len(paragraph_properties) == fields and paragraph_properties.keys() <= {100, 107}
             and paragraph_properties.get(107) == 100)
    count, = unpack_from("<H", text_header, 2)
    properties, runs = _layout_note_runs(style, count)
    font = fonts[properties[0]]
    size = properties[9] / 1000
    _require(abs(properties[1] - size) < 1)
    encoding = properties[10]
    _require(encoding in _TEXT_ENCODINGS and (not base or encoding == 65001))
    rgba = properties.get(8, 0xFF000000).to_bytes(4, "little")
    _require(rgba[3] == 255)
    source = bytes(raw).decode(_TEXT_ENCODINGS[encoding])
    _require(runs[-1][0] < len(source))
    spans = [(start, stop, mask) for (start, mask), (stop, _) in pairwise([*runs, (len(source), 0)]) if mask]
    text, spans = normalize_note_lines(source, spans)
    result = {"bounds": list(unpack_from("<4h", header, 18)), "font": font, "size": size,
              "color": "#" + rgba[:3].hex()}
    if 100 in paragraph_properties:
        result["align"] = _PARAGRAPH_ALIGNMENT[paragraph_properties[100]]
    set_layout_note_text(result, text, spans)
    return result


def _layout_note_runs(style, count):
    stored, = unpack_from("<H", style)
    _require(count == stored and 0 < count <= 500)
    common, runs, offset, mask = {}, [], 2, 0
    for index in range(count):
        fields, start = _TEXT_PROPERTY.unpack_from(style, offset)
        offset += _TEXT_PROPERTY.size
        end = offset + fields * _TEXT_PROPERTY.size
        _require(end <= len(style) and (start > runs[-1][0] if index else start == 0))
        props = dict(_TEXT_PROPERTY.iter_unpack(style[offset:end]))
        _require(len(props) == fields and props.keys() <= {0, 1, 2, 8, 9, 10})
        mask = props.pop(2, mask)
        _require(0 <= mask <= NOTE_STYLE_MASK)
        if index:
            _require(all(value == common.get(key) for key, value in props.items()))
        else:
            common = {0: 0, 8: 0xFF000000, **props}
        runs.append((start, mask))
        offset = end
    _require(offset == len(style))
    return common, runs


def layout_note_styles(record):
    if "note_styles" in record:
        return _note_styles(record["note_styles"], len(record["text"]))
    mask = sum(1 << index for index, flag in enumerate(STYLE_FLAGS) if record.get(flag))
    return ((0, len(record["text"]), mask),) if mask else ()


def set_layout_note_text(record, text, styles):
    """Keep the existing uniform representation when a note has only one style."""
    spans = _note_styles(styles, len(text))
    record["text"] = text
    for key in (*STYLE_FLAGS, "note_styles"):
        record.pop(key, None)
    if len(spans) == 1 and spans[0][:2] == (0, len(text)):
        record.update({flag: True for index, flag in enumerate(STYLE_FLAGS) if spans[0][2] & (1 << index)})
    elif spans:
        record["note_styles"] = [list(span) for span in spans]


def _empty_media(collection):
    """Recognize the empty media entries used by graph placeholders."""
    if collection is None:
        return set()
    _require(isinstance(collection, list) and len(collection) <= _MAX_OBJECTS)
    ids, uids = set(), set()
    for item in collection:
        _require(isinstance(item, dict) and item.get("@class") == "MediaObject"
                 and item.get("representations") == [])
        number, uid = item["fenID"], _identifier(item["uid"])
        _require(type(number) is int and 0 <= number <= 0xFFFFFFFF and number not in ids and uid not in uids)
        ids.add(number)
        uids.add(uid)
    return ids


def _scene_objects(scene, count, group_count):
    ungrouped = iter(_subgroups(scene, 0x8020))
    groups = list(_subgroups(scene, 0x8019))
    _require(len(groups) == group_count and 0 < count <= _MAX_OBJECTS)
    grouped = iter(enumerate(groups))
    objects = []
    for tag, parents, _ in scene:
        if not parents and tag == 0x8020:
            header, details = next(ungrouped)
            objects.append((header, details, None))
        elif not parents and tag == 0x8019:
            index, (header, children) = next(grouped)
            _require(len(header) == 2 and not any(child == 0x8019 and not path for child, path, _ in children))
            members = list(_subgroups(children, 0x8020))
            _require(len(members) >= 2)
            objects.extend((member, details, index) for member, details in members)
    _require(len(objects) == count)
    return objects


def _linked_objects(records, graphs, empty_media=(), *, retained_links=False, fonts=None):
    _require(_placement_references(_one(records, 0x37)) == graphs.keys())
    (header, scene), = list(_subgroups(records, 0x8018))
    _require(len(header) == 12)
    count, groups = unpack_from("<II", header, 4)
    objects = _scene_objects(scene, count, groups)
    panels, connectors, references, placeholders, texts = [], [], [], [], []
    membership = []
    seen_graphs = set()
    unplaced = set(empty_media)
    note_fonts = {0: "Arial", **(fonts or {})}
    for header, details, group in objects:
        _require(len(header) == 30)
        kind, = unpack_from("<H", header)
        locked = bool(unpack_from("<H", header, 28)[0] & 0x08)
        if kind == 11:
            link = _one(details, 0x2F)
            _require(len(link) == 2)
            graph, = unpack_from("<H", link)
            bounds = list(unpack_from("<4h", header, 18))
            if graph == 0xFFFF:
                media = _one(details, 0x20C7)
                _require(len(media) == 4 and _one(details, 0xAC) == bytes(48))
                number, = unpack_from("<I", media)
                _require(number in unplaced)
                unplaced.remove(number)
                membership.append((group, "empty", len(placeholders), locked))
                placeholders.append({"bounds": bounds})
                continue
            title, style = graphs[graph]
            seen_graphs.add(graph)
            visibility = [data for tag, path, data in details if tag == 0x84 and not path]
            if retained_links and visibility == [bytes(2)]:
                membership.append((group, "empty", len(placeholders), locked))
                placeholders.append({"bounds": bounds})
                continue
            panel = {"title": title, "style": style, "bounds": bounds}
            original = [data for tag, path, data in details if tag == 0x30 and not path]
            if style.get("plot") and len(original) == 1 and len(original[0]) == 4:
                if list(unpack_from("<2H", original[0])) == style["plot"]["size"]:
                    panel["axes_box"] = style["plot"]["axes_box"]
            membership.append((group, "panel", len(panels), locked))
            panels.append(panel)
            references.append(graph)
        elif kind == 3:
            membership.append((group, "connector", len(connectors), locked))
            connectors.append(_connector(details))
        elif kind == 2:
            membership.append((group, "text", len(texts), locked))
            texts.append(_layout_text(header, details, note_fonts))
        else:
            raise ValueError("Unrecognized object on the saved layout.")
    _require(seen_graphs == graphs.keys() and not unplaced)
    grouped, locked_indices, layers = {}, [], []
    first_connector = len(panels) + len(placeholders)
    offsets = {"panel": 0, "empty": len(panels), "connector": first_connector, "text": first_connector + len(connectors)}
    for group, kind, i, locked in membership:
        index = offsets[kind] + i
        layers.append(index)
        if group is not None:
            grouped.setdefault(group, []).append(index)
        if locked:
            locked_indices.append(index)
    arrangement = validated_arrangement(
        {"groups": list(grouped.values()), "locked": locked_indices, "layers": layers}, count)
    return panels, connectors, references, placeholders, texts, arrangement


def saved_positioned_layout(archive, uid, sheet, restored_graphs):
    """Return the worksheet and geometry when every layout link is understood."""
    if not isinstance(sheet.get("linkedGraphSheets"), list):
        return None
    try:
        linked = [_identifier(graph) for graph in sheet["linkedGraphSheets"]]
        _require(sheet.get("uid") == uid and type(sheet.get("fenID")) is int
                 and 0 < len(linked) <= 16 and len(set(linked)) == len(linked))
        empty_media = _empty_media(sheet.get("mediaCollection"))
        graph_data = [restored_graphs[link] for link in linked]
        frame = graph_data[0][0]
        options = {graph_id: recipe for _, graph_id, recipe in graph_data}
        graphs = {graph_id: (recipe[LEGACY_TITLE], recipe[ZIP_SPARSE_XY])
                  for graph_id, recipe in options.items()}
        _require(len(graphs) == len(linked))
        member = archive.getinfo(f"layouts/{uid}/data.bin")
        _require(0 < member.file_size <= _MAX_BYTES)
        records, units = _positioned_records(archive.read(member), sheet["fenID"], zip_profile=True)
        page = _one(records, 0xA)
        if len(page) == 301:
            # The extended page profile stores its rectangles at 600 units per inch.
            # In this profile the 500 in the document header is not the page scale.
            _require(units in (500, 600) and page[300] == 0)
            units = 600
        else:
            _require(len(page) == 300)
        paper = [value / 100 for value in unpack_from("<2i", page)]
        panels, connectors, references, placeholders, texts, arrangement = _linked_objects(
            records, graphs, empty_media, retained_links=True, fonts=_layout_font_names(archive))
        layout = {"paper": paper, "units_per_inch": units, "panels": panels, "connectors": connectors}
        if placeholders:
            layout["placeholders"] = placeholders
        if texts:
            layout["texts"] = texts
        set_positioned_arrangement(layout, arrangement)
        _page_size(layout)
        sources = [] if all(item[0] is frame for item in graph_data) else [options[key] for key in references]
        return frame, layout, sources
    except (KeyError, TypeError, ValueError, IndexError, StructError):
        return None


def _page_size(layout):
    width, height = layout["paper"]
    units = layout["units_per_inch"]
    _require(1 <= width <= 36 and 1 <= height <= 36 and 0 < units <= 2400)
    panels, placeholders, connectors, texts = (collection for _, collection in _positioned_collections(layout))
    _require(all(isinstance(collection, list) for collection in (panels, connectors, placeholders, texts))
             and bool(panels or placeholders) and positioned_object_count(layout) <= _MAX_OBJECTS)
    positioned_arrangement(layout)
    w, h = width * units, height * units
    boxes = [panel["bounds"] for panel in (*panels, *placeholders, *texts)]
    boxes.extend(panel["slot_bounds"] for panel in panels if "slot_bounds" in panel)
    for left, top, right, bottom in boxes:
        _require(0 <= left < right <= w and 0 <= top < bottom <= h)
    for panel in panels:
        if "axes_box" in panel:
            x, y, width, height = panel["axes_box"]
            _require(0 <= x < x + width <= 1 and 0 <= y < y + height <= 1)
    for connector in connectors:
        start, end = connector["ends"]
        arrow_ends = connector.get("arrow_ends", [])
        _require(start != end and all(0 <= x <= w and 0 <= y <= h for x, y in (start, end))
                 and 0 < connector["thickness"] <= 200 and is_color_like(connector["color"])
                 and arrow_ends in ([], [0], [1], [0, 1]) and all(type(end) is int for end in arrow_ends))
    for text in texts:
        _require(text.get("align", "left") in _TEXT_ANCHOR)
        fields = {key: value for key, value in text.items() if key not in {"align", "bounds", "note_styles"}}
        _require(fields.keys() <= {"text", "font", "size", "color", *STYLE_FLAGS})
        validate_annotation({**fields, "position": (0, 0), "units": "axes", "align": "left"})
        if "note_styles" in text:
            _require(not any(flag in fields for flag in STYLE_FLAGS))
            layout_note_styles(text)
    return w, h


def _draw_panel(page, frame, panel, panel_data, number):
    from .legacy_xml_binding_layout import render_binding_graph

    if "picture" in panel:
        from .layout_picture import picture_figure, validate_picture

        validate_picture(*panel["picture"])
        drawing = picture_figure(panel["picture"])
        axes = page.add_axes((0, 0, 1, 1))
        axes.imshow(drawing.axes[0].images[0].get_array(), aspect="auto")
        axes.set_axis_off()
        return
    source, style = panel_data.get(str(number), (frame, panel["style"]))
    axes = page.add_axes(panel.get("axes_box", (.09, .18, .86, .67)))
    if style.get("kind") in ("binding", "ratio"):
        render_binding_graph(source, style, panel["title"],
                             binding=panel_data.get(panel.get("binding_panel")), axes=axes)
    else:
        render_sparse_xy(source, style, panel["title"], axes=axes)
    axes.title.set_fontsize(10)
    axes.tick_params(labelsize=8)
    if axes.get_legend():
        handles, captions = axes.get_legend_handles_labels()
        axes.get_legend().remove()
        legend = axes.legend(handles, captions, ncols=(len(handles) + 3) // 4, fontsize=7)
        for label in legend.get_texts():
            label.set_parse_math(False)


def positioned_panel_figure(frame, layout, index, panel_data=None):
    panel = layout["panels"][index]
    left, top, right, bottom = panel["bounds"]
    units = layout["units_per_inch"]
    figure = Figure(figsize=((right - left) / units, (bottom - top) / units))
    _draw_panel(figure, frame, panel, panel_data or {}, index + 1)
    return figure


def _draw_connector(figure, connector, width, height, units, zorder):
    color = connector["color"]
    x = tuple(point[0] / width for point in connector["ends"])
    y = tuple(1 - point[1] / height for point in connector["ends"])
    line = Line2D(x, y, transform=figure.transFigure, color=color,
                  linewidth=72 * connector["thickness"] / units, zorder=zorder)
    figure.add_artist(line)
    artists = [line]
    for end in connector.get("arrow_ends", []):
        tip_x, tip_y = connector["ends"][end]
        other_x, other_y = connector["ends"][1 - end]
        dx, dy = other_x - tip_x, other_y - tip_y
        length = hypot(dx, dy)
        # The default filled cap measures 90 by 72 file units at 600 units/inch
        # in the reference drawings, independently of the stroke width.
        head = min(units * .15, length / 2) / length
        base_x, base_y = tip_x + dx * head, tip_y + dy * head
        side_x, side_y = -.4 * dy * head, .4 * dx * head
        vertices = ((tip_x / width, 1 - tip_y / height),
                    ((base_x + side_x) / width, 1 - (base_y + side_y) / height),
                    ((base_x - side_x) / width, 1 - (base_y - side_y) / height))
        arrow = Polygon(vertices, transform=figure.transFigure, facecolor=color,
                        edgecolor="none", zorder=zorder)
        figure.add_artist(arrow)
        artists.append(arrow)
    return artists


def _draw_layout_text(figure, record, width, height, zorder):
    left, top, right, _ = record["bounds"]
    alignment = record.get("align", "left")
    x = (left + (right - left) * _TEXT_ANCHOR[alignment]) / width
    y = 1 - top / height
    # Saved lines end at paragraph breaks, so the final line of each justified paragraph is left aligned.
    align = "left" if alignment == "justify" else alignment
    if record.get("note_styles"):
        return _draw_mixed_layout_text(figure, record, x, y, align, zorder)
    artist = figure.text(x, y, record["text"], va="top", ha=align, multialignment=align,
                         fontsize=record["size"], fontfamily=[record.get("font", "Arial"), "sans-serif"],
                         fontweight="bold" if record.get("bold") else "normal",
                         fontstyle="italic" if record.get("italic") else "normal",
                         color=record["color"], parse_math=False, zorder=zorder)
    if record.get("underline"):
        figure.add_artist(TextUnderline(artist, record["color"]))
    return artist


def _draw_mixed_layout_text(figure, record, x, y, align, zorder):
    text = record["text"]
    runs = [0] * len(text)
    for start, stop, mask in layout_note_styles(record):
        runs[start:stop] = [mask] * (stop - start)
    font = {"fontsize": record["size"], "family": [record.get("font", "Arial"), "sans-serif"],
            "color": record["color"], "parse_math": False}
    rows, underlined, position = [], [], 0
    for line in text.split("\n"):
        start = position
        position += len(line) + 1
        boxes = []
        while start < position - 1:
            stop = start + 1
            mask = runs[start]
            while stop < position - 1 and runs[stop] == mask:
                stop += 1
            box = TextArea(text[start:stop], textprops={
                **font, "weight": "bold" if mask & NOTE_BOLD else "normal",
                "style": "italic" if mask & NOTE_ITALIC else "normal",
            })
            boxes.append(box)
            if mask & NOTE_UNDERLINE:
                underlined.extend(box.get_children())
            start = stop
        rows.append(HPacker(children=boxes or [TextArea("", textprops=font)], pad=0, sep=0, align="baseline"))
    packed = VPacker(children=rows, pad=0, sep=record["size"] * 0.18, align=align)
    artist = AnchoredOffsetbox(f"upper {align}", child=packed, pad=0, borderpad=0, frameon=False,
                               bbox_to_anchor=(x, y), bbox_transform=figure.transFigure)
    artist.set_zorder(zorder)
    figure.add_artist(artist)
    for glyphs in underlined:
        underline = TextUnderline(glyphs, record["color"])
        underline.set_zorder(zorder)
        figure.add_artist(underline)
    return artist


def _layout_text_extent(label, figure, units):
    from matplotlib.backends.backend_agg import FigureCanvasAgg

    renderer = FigureCanvasAgg(figure).get_renderer()
    extent = label.get_window_extent(renderer)
    scale = units / figure.dpi
    return float(extent.width) * scale, float(extent.height) * scale


def append_centered_layout_text(layout, record):
    """Measure a new note without rebuilding the linked figures, then center it."""
    width, height = _page_size(layout)
    count = positioned_object_count(layout)
    arrangement = positioned_arrangement(layout)
    note = {**record, "bounds": [0, 0, width, height]}
    figure = Figure(figsize=layout["paper"])
    label = _draw_layout_text(figure, note, width, height, 0)
    text_width, text_height = _layout_text_extent(label, figure, layout["units_per_inch"])
    if not (0 < text_width <= width and 0 < text_height <= height):
        return False
    left, top = (width - text_width) / 2, (height - text_height) / 2
    note["bounds"] = [round(value, 9) for value in (left, top, left + text_width, top + text_height)]
    layout.setdefault("texts", []).append(note)
    set_positioned_arrangement(layout, arrangement.remap([*range(count), None]))
    return True


def fit_edited_layout_text(layout, index, figure):
    """Report movement from the original anchor, or None if the note cannot fit."""
    page_width, page_height = _page_size(layout)
    width, height = _layout_text_extent(figure.trama_layout_texts[index], figure, layout["units_per_inch"])
    if not (0 < width <= page_width and 0 < height <= page_height):
        return None
    record = layout["texts"][index]
    left, top, right, _ = record["bounds"]
    fraction = _TEXT_ANCHOR[record.get("align", "left")]
    anchor = left + (right - left) * fraction
    anchored_left = anchor - width * fraction
    left = min(max(anchored_left, 0), page_width - width)
    fitted_top = min(top, page_height - height)
    record["bounds"] = [round(left, 9) if fraction else left, fitted_top,
                        min(round(left + width, 9), page_width), min(round(fitted_top + height, 9), page_height)]
    _page_size(layout)
    return left != anchored_left or fitted_top != top


def render_positioned_layout(frame, layout, panel_data=None, *, required_links=None):
    """Redraw the worksheet-linked panels in their saved page rectangles."""
    if panel_data is not None and isinstance(layout, dict) and isinstance(layout.get("panels"), list):
        if required_links is None:
            required_links = (str(number) for number in range(1, len(layout["panels"]) + 1))
        for number in required_links:
            if number not in panel_data:
                raise ValueError(f"Panel {number} has no unique source worksheet.")
    try:
        width, height = _page_size(layout)
        figure = Figure(figsize=layout["paper"])
        count = positioned_object_count(layout)
        order = positioned_arrangement(layout).paint_order(count)
        levels = {index: level for level, index in enumerate(order)}
        for number, panel in enumerate(layout["panels"], 1):
            left, top, right, bottom = panel["bounds"]
            grid = GridSpec(3, 3, figure=figure, left=0, right=1, bottom=0, top=1, wspace=0, hspace=0,
                            width_ratios=(left, right - left, width - right),
                            height_ratios=(top, bottom - top, height - bottom))
            page = figure.add_subfigure(grid[1, 1])
            page.set_zorder(levels[number - 1])
            _draw_panel(page, frame, panel, panel_data or {}, number)
        texts = layout.get("texts", ())
        first_text = count - len(texts)
        first_connector = first_text - len(layout["connectors"])
        figure.trama_layout_connectors = [
            _draw_connector(figure, connector, width, height, layout["units_per_inch"], levels[index])
            for index, connector in enumerate(layout["connectors"], first_connector)
        ]
        figure.trama_layout_texts = [
            _draw_layout_text(figure, record, width, height, levels[index])
            for index, record in enumerate(texts, first_text)
        ]
        return figure
    except (KeyError, TypeError, ValueError, OverflowError) as error:
        raise ValueError("Invalid page geometry or source data for the saved layout.") from error
