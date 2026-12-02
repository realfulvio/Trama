import json
from pathlib import Path
from struct import pack, pack_into
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from analisi.category_graphs import GROUPED_GRAPH, INTERVAL_DIRECTION, SERIES_PLACEMENT, STACK_PREVIOUS, UPPER_INTERVAL
from analisi.data import Dataset, load_project, load_tables, save_project
from analisi.presentation import apply_style
from analisi.workbench import analyse
from test_legacy_binary_editable import _group
from test_legacy_binary_graphs import _record


def write_fixture(path, **variations):
    ids = ["a", "b", "c", "d"]
    members = {
        "document.json": {
            "sheets": {"data": ["source"], "graphs": ["chart"]},
            "uiSettings": {"viewMode": "sheet", "currentSheetType": "Graph", "currentSheets": {"graph": "chart"}},
        },
        "data/sheets/source/sheet.json": {
            "uid": "source", "fenID": 14, "title": "Visits",
            "table": {"uid": "raw", "format": "grouped", "dataFormat": "y_replicates", "replicatesCount": 2,
                      "rowTitlesDataSet": "labels", "dataSets": ids},
        },
        "data/sets/labels.json": {"dataType": "text"},
        "graphs/chart/sheet.json": {"uid": "chart", "fenID": 7, "title": "Four series", "inputDataSets": ids},
    }
    for dataset, name in enumerate(ids, 200):
        members[f"data/sets/{name}.json"] = {"title": name.upper(), "dataType": "real", "fenID": dataset}
    with ZipFile(path, "w") as archive:
        for member, value in members.items():
            archive.writestr(member, json.dumps(value))
        archive.writestr("data/tables/raw/data.csv", "Before,1,3,4,6,2,4,7,9\nAfter,2,4,3,5,6,8,1,3\n")
        archive.writestr("graphs/chart/data.bin",
                         b"PCFFGRA4" + _group(0x8001, bytes(12), graph_group(**variations)))


def graph_group(*, dashed_series=None, legacy=False, recent_binary=False, wrong_sheet=False, wrong_position=False,
                wrong_relation=False, wrong_detail=False, reversed_links=False,
                directions=(0, 0, 0, 0), intervals=(2, 2, 2, 2), sides=(1, 1, 1, 1),
                cap_styles=None, center_codes=(0, 0, 0, 0), geometric=(False, False, False, False),
                right_caption=None, left_visible=True, adjacent=False, graph_order=(0, 1, 2, 3), empty_group=False,
                separate_overlay=False, compact_stack=False, omitted_legend=(),
                legend_text=None, custom_legend=(), legend_positions=None):
    chart = bytearray(48)
    width = (1795 if adjacent else 1250) if recent_binary else 1400
    bar_width = 179 if adjacent else 200
    adjacent_gap, group_gap, empty, leading, trailing = (0, 100, 100, 50, 50) if adjacent else (25, 50, 100, 50, 50)
    if empty_group:
        bar_width = 163
        adjacent_gap, group_gap, empty, leading, trailing = 25, 90, 30, 70, 35
    if separate_overlay:
        width, bar_width = 1795, 177
        adjacent_gap, group_gap, empty, leading, trailing = 25, 90, 30, 70, 35
    if compact_stack:
        width, bar_width = 1800, 600
        adjacent_gap, group_gap, empty, leading, trailing = 0, 100, 100, 50, 50
    pack_into("<4h", chart, 0, 100, 200, 100 + width, 1400)
    if recent_binary:
        pack_into("<2H", chart, 16, bar_width, adjacent_gap)
        pack_into("<H", chart, 36, group_gap)
    body = _record(9, b"Four series\0") + _record(0x13, chart) + _record(0x14, pack("<2i", 1, 15 if wrong_sheet else 14))
    body += _record(0x15, pack("<5i", 4, *(20 + index for index in graph_order)))
    link_fields = (-1, -2) if dashed_series is not None else (0, -1) if recent_binary else (1, 1) if legacy else (0, -2)
    link_order = reversed(graph_order) if reversed_links else graph_order
    datasets = [200 + index for index in link_order]
    body += _record(0x16, pack("<H", 4) + b"".join(pack("<3i", dataset, *link_fields) for dataset in datasets))
    if recent_binary:
        settings = bytearray(142)
        pack_into("<I", settings, 0, 18)
        pack_into("<3H", settings, 88, empty, leading, trailing)
        body += _record(0x9E, settings)
    objects = []
    has_right = 2 in sides
    left_maximum = 1. if all(side == 2 for side in sides) else 30. if has_right else 40.
    right_maximum = 60. if has_right else 100.
    for axis_id, length, low, high in ((1, width, 1., 4. if separate_overlay else 2.), (2, 1200, 0., left_maximum),
                                       (3, 1200, 0., right_maximum)):
        axis, scale = bytearray(60), bytearray(122 if legacy else 134)
        pack_into("<2d", axis, 16, low, high)
        pack_into("<4H", axis, 42, length, 0, 0, 30 + axis_id)
        pack_into("<H", axis, 54, axis_id)
        pack_into("<H2d", scale, 0, axis_id, low, high)
        step, start = {1: (1., 1.), 2: (.2 if left_maximum == 1. else 10., 0.),
                       3: (7.5, 2.5) if has_right else (10., 0.)}[axis_id]
        pack_into("<2d", scale, 54, step, start)
        body += _record(0x17, axis) + _group(0x8025, scale, b"")
        if axis_id == 1 or axis_id == 2 and left_visible or axis_id == 3 and has_right:
            objects.append(_group(0x8020, pack("<H", 8) + bytes(28), _record(0x2A, pack("<H", axis_id))))
    if right_caption is not None:
        text, visible = right_caption
        rect = bytearray(30)
        pack_into("<H", rect, 0, 2)
        pack_into("<H", rect, 28, 0 if visible else 0x200)
        attributes = pack("<HHIHIHI", 1, 2, 0, 1, 12, 10, 1252)
        text_object = _group(0x802B, pack("<H", 33) + bytes(16),
                             _record(0x2C, text) + _record(0x2D, attributes))
        objects.append(_group(0x8020, rect, text_object))
    for index in range(4):
        key, dataset = 20 + index, 200 + index
        position = graph_order.index(index)
        saved, rect = bytearray(144), bytearray(30)
        pack_into("<8H", saved, 0, key, 1, dataset, sides[index], directions[index], 1, intervals[index], 2)
        pack_into("<H", saved, 58, 14)
        if index in custom_legend:
            saved[58] = 6
        if index in omitted_legend:
            saved[58] = 4 if index in custom_legend else 12
            saved[113] |= 8
        saved[59] = center_codes[index]
        if geometric[index]:
            saved[112] |= 0x20
        relation = (0, 1, 1, 1)[position] if adjacent else (0, 2, 1, 3 if wrong_relation else 2)[position]
        if compact_stack:
            relation = 2 if position else 0
        if separate_overlay:
            relation = (0, 3, 0, 1)[position]
        pack_into("<H", saved, 104, min(relation, 2) if recent_binary and not wrong_relation else relation)
        if legacy:
            detail = bytearray(173)
            pack_into("<2I", detail, 0, 15, 0xFFFFFFFF)
            pack_into("<H", saved, 60, index)
            pack_into("<I", detail, 109, index + int(wrong_detail))
            pack_into("<3I", detail, 129, 1, 1, 0xFFFFFFFF)
        else:
            detail = bytearray(321)
            pack_into("<2I", detail, 0, 27, 0xFFFFFFFF)
            pack_into("<3I", detail, 293, 1, 1, 0x2FFFF if recent_binary else 0x20000)
            pack_into("<I", detail, 313, dataset + int(wrong_detail))
        if recent_binary:
            pack_into("<2H", detail, 32, relation, 3)
            if dashed_series is not None:
                pack_into("<I", detail, 317, int(index in dashed_series))
            if cap_styles is not None:
                mode, cap = cap_styles[index]
                pack_into("<H", saved, 10, mode)
                pack_into("<I", detail, 71, cap)
            fill = bytes.fromhex(("175573", "91c7c2", "808080", "ffffff")[index])
            border = bytes.fromhex("202124")
            pattern = bytes.fromhex("ffffff")
            for compact, extended, rgb in ((72, 209, fill), (76, 217, border), (80, 221, pattern)):
                saved[compact:compact + 3] = rgb
                detail[extended:extended + 4] = rgb + b"\xff"
            pack_into("<2H", saved, 96, 4 if index == 2 else 16, bar_width)
            saved[68:71] = bytes.fromhex("332211")
            for offset in (205, 225, 229):
                detail[offset:offset + 4] = bytes.fromhex("332211ff")
            pack_into("<I", detail, 85, 4 if index == 2 else 20)
            pack_into("<f", detail, 265, (0., 0., 6., 12.)[index])
            pack_into("<f", detail, 269, 12.)
        left = 200 + bar_width * position if adjacent else (200, 201 if wrong_position else 200, 340, 340)[position]
        if separate_overlay:
            left = (200, 200, 805, 1026)[position]
        if compact_stack:
            left = 200
        pack_into("<H4h", rect, 0, 9, left, 300, left + 600, 1250)
        attributes = _record(0x9C, detail)
        if recent_binary:
            if separate_overlay:
                first, second = ((213, 435), (212, 435), (817, 1421), (1039, 1643))[position]
                if wrong_position and position == 2:
                    first += 20
            elif compact_stack:
                first, second = 600, 1200
            elif empty_group:
                first, second = ((195, 1044), (398, 1248), (489, 1452), (693, 1656))[position]
            elif adjacent:
                first, second = ((179, 1077), (359, 1256), (538, 1436), (718, 1615))[position]
            else:
                first, second = (200, 800) if position < 2 else (450, 1050)
            offsets = (0, 3, 4, 2) if intervals[index] else (0, 3)
            first_offsets = (-1,) * len(offsets) if empty_group and index == 1 else offsets
            points = (first, *first_offsets, second, *offsets)
            coordinates = pack(f"<{len(points) + 1}i", len(points), *points)
            attributes += _record(0x29, coordinates)
        objects.append(_group(0x8020, rect, _group(0x8028, saved, attributes)))
        if recent_binary and index not in omitted_legend:
            legend = bytearray(30)
            left, top = (legend_positions or {}).get(index, (1510, 620 - 48 * position))
            pack_into("<H4h", legend, 0, 12, left, top, left + 200, top + 55)
            text = (legend_text or {}).get(index, bytes([ord("A") + index]))
            attributes = pack("<HHIHIHI", 1, 2, 0, 1, 12, 10, 1252)
            caption = _group(0x802B, bytes(18), _record(0x2C, text) + _record(0x2D, attributes))
            objects.append(_group(0x8020, legend, _record(0x2F, pack("<3H", key, key, 0))
                                  + _record(0x30, pack("<I", dataset)) + caption))
    body += _group(0x8018, bytes(12), b"".join(reversed(objects)))
    return _group(0x8012, pack("<H", 7), body)


class LegacyZipGroupedTests(unittest.TestCase):
    def test_dashed_intervals_from_current_archive_roundtrip(self):
        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "dashed.pzt"
            write_fixture(path, recent_binary=True, dashed_series={0, 1, 2},
                          cap_styles=[(2, 2), (1, 5), (1, 1), (1, 1)])
            frame = load_tables(path, restore_legacy=True)["Visits"]
            worksheet = Dataset(frame)
            style, = worksheet.graph_styles.values()
            series = style["series"]
            self.assertEqual([series["grouped:1:" + key].get("interval_dashed", False) for key in "ABCD"],
                             [True, True, True, False])
            out = Path(scratch) / "grouped.alab"
            save_project(out, {"Visits": worksheet})
            self.assertEqual(json.loads(out.read_text(encoding="utf-8"))["version"], 43)
            self.assertEqual(load_project(out)["Visits"].graph_styles, worksheet.graph_styles)

    def test_grouped_stack_import_recalculates_and_persists(self):
        with TemporaryDirectory() as scratch:
            project = Path(scratch) / "grouped.pzt"
            write_fixture(project)
            source = load_tables(project, restore_legacy=True)["Visits"]
            worksheet = Dataset(source)
            self.assertFalse(source.attrs.get("import_warnings"))
            (method, options), = worksheet.analyses
            self.assertEqual(method, GROUPED_GRAPH)
            self.assertEqual(options[SERIES_PLACEMENT], {"B": STACK_PREVIOUS, "D": STACK_PREVIOUS})
            self.assertEqual(options[INTERVAL_DIRECTION], UPPER_INTERVAL)
            result = analyse(method, worksheet.frame(), options)
            apply_style(result.figure, worksheet.graph_styles[0])
            axes, = result.figure.axes
            self.assertEqual(axes.get_ylim(), (0., 40.))
            self.assertEqual([text.get_text() for text in axes.get_xticklabels()], ["Before", "After"])
            handles = axes._tramastat_grouped["handles"]
            bars = {name: handle.patches[0] for name, handle in handles.items()}
            self.assertEqual([patch.get_y() for patch in bars.values()], [0., 2., 0., 3.])
            self.assertEqual(bars["A"].get_x(), bars["B"].get_x())
            self.assertEqual(bars["C"].get_x(), bars["D"].get_x())
            self.assertLess(bars["B"].get_x(), bars["C"].get_x())
            error = handles["B"]._tramastat_grouped_series["errorbar"]
            self.assertEqual(error.lines[2][0].get_segments()[0][:, 1].tolist(), [7., 8.])
            self.assertEqual(len(error.lines[1][0].get_xdata()), 0)
            self.assertEqual(result.tables["Graph data"].loc[2, ["Lower", "Upper"]].tolist(), [4., 6.])
            worksheet.raw.loc[0, "A [2]"] = 9.
            saved = Path(scratch) / "grouped.alab"
            save_project(saved, {"Visits": worksheet})
            self.assertEqual(json.loads(saved.read_text(encoding="utf-8"))["version"], 18)
            reopened = load_project(saved)["Visits"]
            self.assertEqual(reopened.analyses, worksheet.analyses)
            self.assertEqual(reopened.graph_styles, worksheet.graph_styles)
            updated = analyse(method, reopened.frame(), options)
            self.assertEqual(updated.figure.axes[0]._tramastat_grouped["handles"]["B"].patches[0].get_y(), 5.)

    def test_unknown_or_contradictory_records_keep_the_tables_and_warning(self):
        variations = ("wrong_sheet", "wrong_position", "wrong_relation", "wrong_detail")
        with TemporaryDirectory() as scratch:
            for name in variations:
                with self.subTest(name=name):
                    project = Path(scratch) / f"{name}.pzt"
                    write_fixture(project, **{name: True})
                    source = load_tables(project, restore_legacy=True)["Visits"]
                    self.assertEqual(source.shape, (2, 9))
                    self.assertEqual(Dataset(source).analyses, [])
                    self.assertIn("Graph unavailable for Four series.", source.attrs["import_warnings"][0])
