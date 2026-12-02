"""Recover a grouped bar chart from the worksheet and saved graph records."""

from math import isfinite
from struct import Struct, error as StructError, unpack_from

import numpy as np
import pandas as pd

from .category_graphs import (
    BAR_BLOCK_PLACEMENTS, BAR_SPACING_DEFAULTS, BAR_SPACING_MAXIMUMS, BARS, BOTH_INTERVALS, GROUPED_BAR_SPACING,
    GROUPED_SERIES_ORDER, INTERLEAVED, INTERVAL_DIRECTION, LOWER_INTERVAL, MAX_CATEGORIES, MAX_PLOT_CELLS, MAX_POINTS,
    NEW_BLOCK, OVERLAY_SHORTER, RAW, RIGHT_SIDE,
    RIGHT_TICK_FIELDS, SERIES_INTERVAL_DIRECTION, SERIES_PLACEMENT, SERIES_SIDE, SHOW_RIGHT_TITLE,
    SHOW_UNUSED_LEFT_AXIS, STACK_BY_AXIS, STACK_PREVIOUS, UPPER_INTERVAL, _series_positions, grouped_bar_geometry, grouped_series_names,
)
from .graph_legend import LEGEND_OPTIONS_KEY, MAX_LEGEND_KEY_LENGTH
from .grouped_bar_style import BAR_APPEARANCE, CAP_PRESETS
from .grouped_summaries import GROUPED_SUMMARIES, SERIES_SUMMARY
from .legacy_binary_editable import _id_array, _one, _project_records, _require, _subgroups
from .legacy_import import _identifier, _json_object
from .legacy_zip_xy import _MAX_GRAPH_BYTES, _MAX_TICKS, _graph_records, _plain_zip_text, _saved_captions
from .presentation import GROUPED_PREFIX, _check_axis_options, validated_style


_LINK = Struct("<3i")
_LEGEND_LINK = Struct("<3H")
_SAVED_PATTERNS = ("dots", "dense_dots", "checker", "horizontal", "vertical", "diagonal",
                   "back_diagonal", "grid", "cross", "bands_down", "bands_up", "bands_vertical",
                   "bands_horizontal", "blocks", "weave", "brick", "dark_brick", "flecks", "sprigs", "none")
_BAR_PATTERNS = {(min(index, 16), index): name for index, name in enumerate(_SAVED_PATTERNS, 1)}
_BAR_DIRECTIONS = {0: UPPER_INTERVAL, 1: LOWER_INTERVAL, 2: BOTH_INTERVALS}
_BAR_RELATIONS = {0: NEW_BLOCK, 2: STACK_PREVIOUS, 3: OVERLAY_SHORTER}
_BAR_SUMMARIES = {
    (0, False, 0): "Mean",
    (0, False, 1): "Mean and SD",
    (0, False, 2): "Mean and SEM",
    (0, False, 3): "Mean and 95% CI",
    (0, False, 4): "Mean and range",
    (4, False, 0): "Median",
    (4, False, 3): "Median and interquartile range (n + 1)",
    (4, False, 4): "Median and range",
    (4, False, 7): "Median and 95% CI",
    (0, True, 0): "Geometric mean",
    (0, True, 1): "Geometric mean and geometric SD",
    (0, True, 3): "Geometric mean and 95% CI",
}
_GRAPH_UNIT_IN_POINTS = 0.12
_BAR_COORDINATES = Struct("<5i")
_BAR_WITHOUT_INTERVAL_COORDINATES = Struct("<3i")


def _cap_lengths(bar_width):
    # The drawing rounds each half-cap down to an integer coordinate.
    return [round(2 * (bar_width // divisor) * _GRAPH_UNIT_IN_POINTS, 2) for divisor in (8, 4)]


def _series_style(series, detail):
    appearance = {}
    # Colors are saved both in the series record and in the extended appearance.
    # Preserve fields that agree and use the explicit stroke width from the latter.
    for field, compact, extended in (("fill", 72, 209), ("border", 76, 217), ("pattern_color", 80, 221)):
        rgba = detail[extended:extended + 4]
        if rgba[3] == 255 and series[compact:compact + 3] == rgba[:3]:
            appearance[field] = "#" + bytes(rgba[:3]).hex()
    border_width, = unpack_from("<f", detail, 265)
    if 0 <= border_width <= 72 / _GRAPH_UNIT_IN_POINTS:
        appearance["width"] = border_width * _GRAPH_UNIT_IN_POINTS
    compact_pattern, = unpack_from("<H", series, 96)
    extended_pattern, = unpack_from("<I", detail, 85)
    if pattern := _BAR_PATTERNS.get((compact_pattern, extended_pattern)):
        appearance["pattern"] = pattern
    style = {BAR_APPEARANCE: appearance} if appearance else {}
    cap, = unpack_from("<I", detail, 71)
    mode, = unpack_from("<H", series, 10)
    if mode == 2:
        _require(cap == 2)
        style["interval_caps"] = 0.
    elif cap in (1, 5):
        bar_width, = unpack_from("<H", series, 98)
        short, normal = _cap_lengths(bar_width)
        length = normal if cap == 1 else short
        if bar_width and length <= 72:
            style["interval_caps"] = length
    width, = unpack_from("<f", detail, 269)
    if 0.1 <= width * _GRAPH_UNIT_IN_POINTS <= 72:
        style["interval_width"] = width * _GRAPH_UNIT_IN_POINTS
    rgb = series[68:71]
    opaque = bytes(rgb) + b"\xff"
    if all(detail[offset:offset + 4] == opaque for offset in (205, 225, 229)):
        style["interval_color"] = "#" + bytes(rgb).hex()
    return style


def _saved_centers(body, rows, *, with_intervals=True):
    try:
        coordinates, = [payload for tag, parents, payload in body if tag == 0x29 and parents == (40,)]
        count, = unpack_from("<I", coordinates)
        point = _BAR_COORDINATES if with_intervals else _BAR_WITHOUT_INTERVAL_COORDINATES
        stride = point.size // 4
        if count not in (rows * stride, (rows + 1) * stride) or len(coordinates) != 4 + 4 * count:
            return ()
        return tuple(None if all(value == -1 for value in fields[1:]) else fields[0]
                     for fields in point.iter_unpack(coordinates[4:4 + point.size * rows]))
    except (ValueError, StructError):
        return ()


def _saved_spacing(records, chart, series_centers, names, placements, rows, plot_width):
    """Recover spacing when the saved positions confirm the category layout."""
    try:
        settings = _one(records, 0x9E)
        _require(len(settings) == 142 and unpack_from("<I", settings)[0] == 18)
        empty, leading, trailing = unpack_from("<3H", settings, 88)
        width, adjacent = unpack_from("<2H", chart, 16)
        between, = unpack_from("<H", chart, 36)
        _require(width > 0 and all(saved_width == width and len(centers) == rows
                                  for saved_width, centers in series_centers))
        spacing = {"adjacent": adjacent, "groups": between, "empty": empty, "leading": leading, "trailing": trailing}
        if all(0 <= value <= BAR_SPACING_MAXIMUMS[key] for key, value in spacing.items()):
            saved = np.asarray([centers for _, centers in series_centers], dtype=float).T
            observed = np.isfinite(saved)
            offsets, _, _ = _series_positions(names, placements, INTERLEAVED)
            row_positions = np.arange(rows, dtype=float)[:, None] + np.asarray(offsets)[None, :]
            positions, _, (_, extent) = grouped_bar_geometry(
                row_positions, observed, names, range(rows), True, placements,
                {key: value / 100 for key, value in spacing.items()},
            )
            unit = plot_width / extent
            if abs(unit - width) <= 1 and np.all(np.abs(saved[observed] - positions[observed] * unit) <= 2):
                return spacing

        # Older cached layouts can confirm uniform spacing when the settings and geometry disagree.
        _require(rows > 1 and BAR_BLOCK_PLACEMENTS.isdisjoint(placements.values()))
        positions = []
        for (_, centers), name in zip(series_centers, names, strict=True):
            if placements.get(name) == STACK_PREVIOUS:
                previous = positions[-1]
                _require(all(a is None or b is None or a == b for a, b in zip(previous, centers, strict=True)))
                positions[-1] = tuple(a if a is not None else b for a, b in zip(previous, centers, strict=True))
            else:
                positions.append(centers)
        _require(len(positions) > 1)
        slots = list(zip(*positions, strict=True))
        _require(all(center is not None for row in slots for center in row))
        gaps = [right - left for group in slots for left, right in zip(group, group[1:])]
        row_gaps = [after[0] - before[-1] for before, after in zip(slots, slots[1:])]
        adjacent = round(100 * (gaps[0] / width - 1))
        between = round(100 * (row_gaps[0] / width - 1)) - adjacent
        _require(abs(slots[0][0] - width * (0.5 + leading / 100)) <= 2
                 and abs(plot_width - slots[-1][-1] - width * (0.5 + trailing / 100)) <= 2
                 and all(abs(gap - width * (1 + adjacent / 100)) <= 2 for gap in gaps)
                 and all(abs(gap - width * (1 + (adjacent + between) / 100)) <= 2 for gap in row_gaps))
        spacing.update(adjacent=adjacent, groups=between, empty=BAR_SPACING_DEFAULTS["empty"])
        _require(all(0 <= value <= BAR_SPACING_MAXIMUMS[key] for key, value in spacing.items()))
        return spacing
    except (ValueError, StructError):
        return None


def _saved_legend(objects, keys, datasets, names, omitted, custom_labels):
    entries = {}
    linked = dict(zip(keys, datasets, strict=True))
    for header, body in objects:
        if unpack_from("<H", header)[0] != 12:
            continue
        try:
            key, marker, reserved = _LEGEND_LINK.unpack(_one(body, 0x2F))
            dataset, = Struct("<I").unpack(_one(body, 0x30))
            left, top = unpack_from("<2h", header, 2)
            _, label, _, _ = _plain_zip_text(body)
            _require(key not in entries and linked.get(key) == dataset and marker == key and reserved == 0
                     and not unpack_from("<H", header, 28)[0] & 0x200)
        except (ValueError, StructError):
            return {}
        entries[key] = left, top, label
    keys_in_order = [key for key in keys if key not in omitted]
    if not entries or set(entries) != set(keys_in_order):
        return {}
    positions = {key: (top, left) for key, (left, top, _) in entries.items()}
    order = sorted(entries, key=positions.get)
    legend = {"frame": False}
    if len(set(positions.values())) == len(order):
        if order in (keys_in_order, keys_in_order[::-1]):
            legend["reverse"] = order != keys_in_order
        else:
            by_key = dict(zip(keys, names, strict=True))
            ordered_names = [by_key[key] for key in order]
            if len(ordered_names) <= 512 and all(0 < len(name) <= MAX_LEGEND_KEY_LENGTH for name in ordered_names):
                legend["grouped_order"] = ordered_names
    labels = {}
    for key, name in zip(keys, names, strict=True):
        if key not in custom_labels:
            continue
        label = entries[key][2]
        reference = GROUPED_PREFIX + name
        if len(reference) <= 1024 and label != name and 1 <= len(label) <= 160 and not label.startswith("_"):
            labels[reference] = label
    if labels:
        legend["labels"] = labels
    return legend


def _saved_value_axis(records, raw, height):
    _require(len(raw) == 60)
    length, _, kind, title = unpack_from("<4H", raw, 42)
    axis_id, = unpack_from("<H", raw, 54)
    low, high = unpack_from("<2d", raw, 16)
    _require(kind == 0 and length == height > 0 and isfinite(low) and isfinite(high) and low < high)
    scale, = [header for header, _ in _subgroups(records, 0x8025) if unpack_from("<H", header)[0] == axis_id]
    step, origin = unpack_from("<2d", scale, 54)
    _require(unpack_from("<2d", scale, 2) == (low, high) and unpack_from("<H", scale, 28)[0] == kind
             and isfinite(step) and step > 0 and isfinite(origin) and (high - low) / step <= _MAX_TICKS)
    limits = {"min": low, "max": high, "step": step, "start": origin}
    _check_axis_options(limits, "linear")
    return axis_id, title, limits


def _placement(records, datasets, rows, names, *, legacy_encoding=None):
    keys = _id_array(_one(records, 0x15))
    raw_links = _one(records, 0x16)
    _require(len(keys) == len(datasets) == len(set(keys)) and len(raw_links) == 2 + len(keys) * _LINK.size
             and unpack_from("<H", raw_links)[0] == len(keys))
    links = list(_LINK.iter_unpack(raw_links[2:]))
    linked_datasets = [dataset for dataset, _, _ in links]
    extended_link = (-1, -2) if legacy_encoding is None else (0, -1)
    extended_style = (sorted(linked_datasets) == sorted(datasets)
                      and all((kind, source) == extended_link for _, kind, source in links))
    if not extended_style:
        link_fields = (0, -2) if legacy_encoding is None else (1, 1)
        _require(links == [(dataset, *link_fields) for dataset in datasets])
    names_by_dataset = dict(zip(datasets, names, strict=True))
    graph_names = [names_by_dataset[dataset] for dataset in linked_datasets]

    scene, = _subgroups(records, 0x8018)
    objects = list(_subgroups(scene[1], 0x8020))
    series, appearances, series_centers = {}, {}, {}
    directions, saved_summaries, right_keys, visible_axes = {}, {}, set(), set()
    omitted, custom_labels = set(), set()
    for header, body in objects:
        _require(len(header) == 30)
        kind, = unpack_from("<H", header)
        flags, = unpack_from("<H", header, 28)
        if kind == 8 and not flags & 0x800:
            axis_id, = Struct("<H").unpack(_one(body, 0x2A))
            visible_axes.add(axis_id)
        if kind != 9:
            continue
        style = _one(body, 0x8028)
        key, family, dataset, side, direction, mode, interval, profile = unpack_from("<8H", style)
        _require(len(style) == 144 and key not in series and not flags & 0x200
                 and (family, profile) == (1, 2) and (mode == 1 or (extended_style and mode == 2))
                 and side in (1, 2)
                 and direction in _BAR_DIRECTIONS)
        if extended_style and style[58] in (4, 12) and style[113] & 8:
            omitted.add(key)
        elif extended_style and style[58] == 6:
            custom_labels.add(key)
        else:
            _require(style[58] == 14)
        if extended_style:
            statistic = _BAR_SUMMARIES.get((style[59], bool(style[112] & 0x20), interval))
        else:
            _require(style[59] == 0 and interval in (2, 4))
            statistic = _BAR_SUMMARIES[(0, False, interval)]
        _require(statistic is not None)
        if side == 2:
            right_keys.add(key)
        # The coordinate cache stores both bounds even when only one is drawn.
        directions[key] = _BAR_DIRECTIONS[direction]
        saved_summaries[key] = statistic
        detail, = [payload for tag, parent, payload in body if tag == 0x9C and parent == (40,)]
        if legacy_encoding is None or extended_style:
            detail_profile = 0x2FFFF if extended_style else 0x20000
            _require(len(detail) == 321 and unpack_from("<2I", detail) == (27, 0xFFFFFFFF)
                     and unpack_from("<3I", detail, 293) == (1, 1, detail_profile)
                     and unpack_from("<I", detail, 313)[0] == dataset)
            if extended_style:
                appearance = _series_style(style, detail)
                if legacy_encoding is None and unpack_from("<I", detail, 317)[0] == 1:
                    appearance["interval_dashed"] = True
                if appearance:
                    appearances[key] = appearance
                if key in omitted:
                    appearances.setdefault(key, {})["legend_entry_visible"] = False
                series_centers[key] = (unpack_from("<H", style, 98)[0],
                                       _saved_centers(body, rows, with_intervals=interval != 0))
        else:
            _require(len(detail) == 173 and unpack_from("<2I", detail) == (15, 0xFFFFFFFF)
                     and unpack_from("<I", detail, 109)[0] == unpack_from("<H", style, 60)[0]
                     and unpack_from("<3I", detail, 129) == (1, 1, 0xFFFFFFFF))
        left, _, right, _ = unpack_from("<4h", header, 2)
        relation, = unpack_from("<H", style, 104)
        if extended_style:
            # The drawing uses the same slot code for stacks and overlays.
            placement, = unpack_from("<H", detail, 32)
            _require(placement in (0, 1, 2, 3) and relation == min(placement, 2))
            relation = placement
        _require(left < right)
        series[key] = dataset, relation, left, right

    _require(set(series) == set(keys) and [series[key][0] for key in keys] == linked_datasets)
    _require(extended_style or len(set(saved_summaries.values())) == 1)
    relations = [series[key][1] for key in keys]
    _require(relations[0] == 0 and (extended_style or (
        all(relation in (1, 2) for relation in relations[1:]) and 2 in relations)))
    split_stack = False
    for previous, key in zip(keys, keys[1:]):
        _, relation, left, right = series[key]
        _, _, previous_left, previous_right = series[previous]
        if relation in (2, 3):
            if relation == 2:
                if (key in right_keys) != (previous in right_keys):
                    _require(extended_style)
                    split_stack = True
                _require((left, right) == (previous_left, previous_right))
        else:
            _require(left > previous_left and right > previous_right)

    x, y, right_y = [payload for tag, parent, payload in records if tag == 0x17 and not parent]
    chart = _one(records, 0x13)
    categories = rows * relations.count(0)
    _require(len(chart) == 48 and len(x) == 60 and unpack_from("<2d", x, 16) == (1., float(categories)))
    left, top, right, bottom = unpack_from("<4h", chart)
    x_id, = unpack_from("<H", x, 54)
    _require(right - left == unpack_from("<H", x, 42)[0] > 0)
    y_id, y_title, y_limits = _saved_value_axis(records, y, bottom - top)
    _require(x_id != y_id)
    titles = (unpack_from("<H", x, 48)[0], y_title)
    if right_keys:
        right_id, right_title, right_limits = _saved_value_axis(records, right_y, bottom - top)
        _require(right_id not in {x_id, y_id})
        required = {x_id, right_id}
        if len(right_keys) != len(keys):
            required.add(y_id)
        _require(required <= visible_axes <= {x_id, y_id, right_id})
        titles += (right_title,)
    else:
        _require(visible_axes == {x_id, y_id})
    captions = _saved_captions(records, objects, axis_titles=titles,
                               legacy_encoding=None if extended_style else legacy_encoding)
    caption, show_right_title = captions.pop("Right title", ("", False))
    style = {"yscale": "linear", "axis": {"y": y_limits},
             **{name: value for name, value in captions.items() if len(value) <= 160}}
    series_styles = {GROUPED_PREFIX + name: appearances[key] for key, name in zip(keys, graph_names, strict=True)
                     if key in appearances and len(GROUPED_PREFIX + name) <= 1024}
    if series_styles:
        style["series"] = series_styles
    options = {}
    placements = {name: STACK_BY_AXIS if split_stack and relation == 2 else _BAR_RELATIONS[relation]
                  for name, relation in zip(graph_names[1:], relations[1:], strict=True) if relation in _BAR_RELATIONS}
    if placements:
        options[SERIES_PLACEMENT] = placements
    if graph_names != names:
        options[GROUPED_SERIES_ORDER] = graph_names
    distinct_summaries = set(saved_summaries.values())
    if len(distinct_summaries) == 1:
        point, spread = GROUPED_SUMMARIES[next(iter(distinct_summaries))]
        if point in ("Mean", "Median") and spread in ("None", "SD", "SEM", "Confidence interval", "Range"):
            options.update(Center=point, Interval=spread)
    if "Center" not in options:
        options[SERIES_SUMMARY] = {name: saved_summaries[key] for key, name in zip(keys, graph_names, strict=True)}
    if right_keys:
        options[SERIES_SIDE] = {name: RIGHT_SIDE for key, name in zip(keys, graph_names, strict=True) if key in right_keys}
        options["Right minimum"], options["Right maximum"] = right_limits["min"], right_limits["max"]
        options.update({name: right_limits[key] for key, name in RIGHT_TICK_FIELDS.items()})
        if caption:
            _require(len(caption) <= 160)
            options["Right title"] = caption
        if not (caption and show_right_title):
            options[SHOW_RIGHT_TITLE] = False
        if len(right_keys) == len(keys) and y_id in visible_axes:
            options[SHOW_UNUSED_LEFT_AXIS] = True
    distinct_directions = set(directions.values())
    if len(distinct_directions) == 1:
        options[INTERVAL_DIRECTION], = distinct_directions
    else:
        options[INTERVAL_DIRECTION] = UPPER_INTERVAL
        options[SERIES_INTERVAL_DIRECTION] = {name: directions[key] for key, name in zip(keys, graph_names, strict=True)
                                              if directions[key] != UPPER_INTERVAL}
    if extended_style:
        # The editable legend starts in worksheet order independently of bar paint order.
        key_by_dataset = dict(zip(linked_datasets, keys, strict=True))
        legend_keys = [key_by_dataset[dataset] for dataset in datasets]
        if legend := _saved_legend(objects, legend_keys, datasets, names, omitted, custom_labels):
            style[LEGEND_OPTIONS_KEY] = legend
        centers = [series_centers[key] for key in keys]
        presets = {}
        for (width, _), name in zip(centers, graph_names, strict=True):
            short, normal = _cap_lengths(width)
            if 0 < short < normal <= 72:
                presets[name] = [short, normal]
        if presets:
            options[CAP_PRESETS] = presets
        spacing = _saved_spacing(records, chart, centers, graph_names, placements, rows, right - left)
        if spacing is None and not split_stack and all(relation == 2 for relation in relations[1:]):
            # A single shared slot can use compact category spacing on just one axis too.
            compact = dict.fromkeys(graph_names[1:], STACK_BY_AXIS)
            spacing = _saved_spacing(records, chart, centers, graph_names, compact, rows, right - left)
            if spacing:
                placements = options[SERIES_PLACEMENT] = compact
        _require(spacing is not None or BAR_BLOCK_PLACEMENTS.isdisjoint(placements.values()))
        if spacing:
            options[GROUPED_BAR_SPACING] = spacing
    return options, validated_style(style)


def _recipe(frame, columns, row_title, records, datasets, *, legacy_encoding=None):
    options = {"Variables": columns, "Input": RAW, "Graph style": BARS, "Placement of groups": INTERLEAVED,
               "Center": "Mean"}
    if row_title is not None:
        options["Row titles"] = row_title
    names = grouped_series_names(frame, options)
    _require(len(names) == len(datasets))
    saved, style = _placement(records, datasets, len(frame), names, legacy_encoding=legacy_encoding)
    options.update(saved)
    return options, style


def _valid_data(frame, columns, series_count):
    return (0 < len(frame) <= MAX_CATEGORIES and 2 <= series_count <= MAX_CATEGORIES
            and len(frame) * series_count <= MAX_PLOT_CELLS and len(frame) * len(columns) <= MAX_POINTS
            and len(set(columns)) == len(columns)
            and all(pd.api.types.is_numeric_dtype(frame[column]) for column in columns)
            and frame[columns].notna().any(axis=1).all())


def saved_grouped_bars(archive, graph, uid, sources):
    """Bind supported grouped stacks with raw replicates and saved intervals."""
    try:
        selected = graph.get("inputDataSets")
        _require(graph.get("uid") == uid and type(graph.get("fenID")) is int
                 and isinstance(selected, list) and 2 <= len(selected) <= MAX_CATEGORIES)
        ids = [_identifier(value) for value in selected]
        _require(len(set(ids)) == len(ids))
        (sheet_uid, frame), = [(name, frame) for name, frame in sources.items()
                               if frame.attrs.get("table_format") == "grouped"
                               and frame.attrs.get("legacy_y") == ids]
        _require(frame.attrs["legacy_y_format"] == "y_replicates" and frame.attrs["legacy_x"] is None)
        columns_by_id = frame.attrs["legacy_columns"]
        columns = [column for dataset in ids for column in columns_by_id[dataset]]
        _require(_valid_data(frame, columns, len(ids)))
        sheet = _json_object(archive, f"data/sheets/{sheet_uid}/sheet.json")
        _require(sheet.get("uid") == sheet_uid and type(sheet.get("fenID")) is int)
        datasets = [_json_object(archive, f"data/sets/{dataset}.json")["fenID"] for dataset in ids]
        _require(all(type(number) is int and number >= 0 for number in datasets)
                 and len(set(datasets)) == len(datasets))

        member = archive.getinfo(f"graphs/{uid}/data.bin")
        _require(0 < member.file_size <= _MAX_GRAPH_BYTES)
        records = _graph_records(archive.read(member), graph["fenID"])
        _require(_id_array(_one(records, 0x14)) == [sheet["fenID"]])
        title_id = sheet["table"].get("rowTitlesDataSet")
        row_title = None
        if title_id is not None:
            row_title, = columns_by_id[_identifier(title_id)]
        options, style = _recipe(frame, columns, row_title, records, datasets)
        return frame, options, style
    except (AttributeError, KeyError, TypeError, ValueError, StructError, OverflowError):
        return None


def saved_binary_grouped_bars(data, sources):
    """Read linked grouped bar charts from the supported binary worksheet profiles."""
    eligible = {uid: frame for uid, frame in sources.items() if "legacy_binary_grouped_series" in frame.attrs}
    if not eligible:
        return
    _, encoding, graphs, _ = _project_records(data, eligible.keys())
    for uid, records in graphs.items():
        if records is None:
            continue
        try:
            sheet_id, = _id_array(_one(records, 0x14))
            frame = eligible[sheet_id]
            datasets = list(frame.attrs["legacy_binary_grouped_series"])
            columns = [name for series in frame.attrs["worksheet_roles"]["y"] for name in series]
            _require(_valid_data(frame, columns, len(datasets)))
            other_columns = [name for name in frame if name not in columns]
            _require(len(other_columns) <= 1)
            options, style = _recipe(frame, columns, next(iter(other_columns), None), records, datasets,
                                     legacy_encoding=encoding)
        except (KeyError, TypeError, ValueError, StructError, OverflowError):
            continue
        yield uid, frame, options, style
