from copy import deepcopy
import json
from math import sqrt
from pathlib import Path
from struct import pack, pack_into
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from analisi.data import Dataset, load_project, load_tables, save_project
from analisi.legacy_restore import LEGACY_NOTES, SAVED_BINARY_LAYOUT, SAVED_XY
from analisi.legacy_zip_xy import ZIP_SPARSE_XY
from analisi.workbench import analyse
from test_legacy_binary_editable import _group
from test_legacy_binary_graphs import _record


def _graph(markers, fen_id=8, saved_presentation=False, *, source_id=14, datasets=(205, 206),
           replicates=False, saved_extents=None, intervals=None):
    graph = _record(0x14, pack("<2i", 1, source_id))
    graph += _record(0x15, pack("<3i", 2, 21, 20))
    selector = -2 if replicates and intervals is None else -1
    graph += _record(0x16, pack("<H6i", 2, datasets[0], selector, selector, datasets[1], selector, selector))
    y_max = 6 if intervals is None else 48
    for uid, limits, tick in ((1, (0, 4), 1), (2, (0, y_max), y_max / 3), (3, (0, y_max), y_max / 3)):
        low, high = limits
        axis, scale = bytearray(60), bytearray(134)
        pack_into("<2d", axis, 16, low, high)
        pack_into("<H", axis, 42, 1200)
        pack_into("<H", axis, 48, 30 + uid)
        pack_into("<H", axis, 54, uid)
        pack_into("<H3d", scale, 0, uid, low, high, (high - low) / 1200)
        pack_into("<d", scale, 54, tick)
        graph += _record(0x17, axis) + _group(0x8025, scale)
    objects = b""
    for key, uid, color in markers:
        header = bytearray(144)
        error = int(replicates)
        pack_into("<8H", header, 0, key, 0, uid, 1, 2, error, error, 2)
        pack_into("<4H", header, 58, 14 if replicates else 8, 3, 8, 0)
        if saved_extents is not None:
            pack_into("<4d", header, 26, *saved_extents[uid])
        header[68:71] = bytes.fromhex(color)
        if intervals is not None:
            measure, direction, override = intervals[uid]
            pack_into("<4H", header, 8, direction, 2, measure, 2)
            pack_into("<4H", header, 58, 8, 1 if uid == datasets[1] else 5, 5, 1)
            header[84:87] = header[88:91] = bytes.fromhex(color)
            points = bytearray(3 * 253)
            for row in range(3):
                pack_into("<II", points, row * 253 + 4, uid, row)
            points[2 * 253] = 0x41
            points[2 * 253 + 77] = override
            graph += _record(0xAE, pack("<3I", key, 3, 253) + points)
        objects += _group(0x8020, pack("<H", 9) + bytes(28), _group(0x8028, header))
    if saved_presentation:
        chart = bytearray(48)
        pack_into("<4h", chart, 0, 100, 200, 1300, 1400)
        pack_into("<H", chart, 32, 30)
        graph += _record(0x13, chart)
        background = pack("<H4h", 10, 40, 120, 1390, 1500) + bytes(20)
        objects += _group(0x8020, background, b"")
        for identity, hidden, caption in ((30, True, b"Saved title"), (31, False, b"Elapsed $ hours"),
                                          (32, True, b"Source units"), (33, True, b"Right axis")):
            flags = 0x200 if hidden else 0
            header = pack("<H", 2) + bytes(26) + pack("<H", flags)
            text = _record(0x102C, caption)
            text += _record(0x102D, pack("<HHIHIHI", 1, 2, 0, 1, 12, 10, 65001))
            objects += _group(0x8020, header, _group(0x902B, pack("<H", identity) + bytes(16), text))
        for key, _, _ in markers:
            header = pack("<H", 14) + bytes(26) + pack("<H", 0x202)
            legend = _record(0x9D, pack("<3i", 1, 203, key) + bytes(492))
            legend += _record(0x209D, pack("<IfI", 2, 8, key))
            objects += _group(0x8020, header, legend)
    graph += _group(0x8018, bytes(12), objects)
    return b"PCFFGRA4" + _group(0x8001, bytes(12), _group(0x8012, pack("<H", fen_id), graph))


_PANEL_BOUNDS = ((300, 400, 4000, 1800), (500, 2200, 4200, 3600))


def _layout_text(text, *, bounds=(1100, 1850, 2500, 2110), emphasis=1, color=0xFF000000, style_changes=(),
                 size=20, font_id=None, paragraph=(0, 1, 107, 100)):
    raw = text.encode("cp1252")
    header = pack("<H", 2) + bytes(16) + pack("<4h2H", *bounds, 0, 0)
    runs = 1 + len(style_changes)
    attributes = [(1, int(size)), (9, round(size * 1000)), (2, emphasis), (8, color), (10, 1252)]
    if font_id is not None:
        attributes.insert(0, (0, font_id))
    style = pack("<HHI", runs, len(attributes), 0)
    style += b"".join(pack("<HI", attribute, value) for attribute, value in attributes)
    style += b"".join(pack("<HIHI", 1, start, 2, mask) for start, mask in style_changes)
    children = (_record(0x2C, raw) + _record(0x2D, style)
                + _record(0x2E, pack(f"<{len(paragraph)}H", *paragraph)))
    text_header = pack("<4H", 9, runs, 1, len(raw)) + bytes(10)
    properties = _record(0x22, pack("<5I", 0, 0, 0, 1, 0))
    return _group(0x8020, header, properties + _group(0x802B, text_header, children))


def _layout_fonts(families):
    names, records = bytearray(), bytearray()
    for index, name in enumerate(families):
        raw = name.encode("ascii")
        records.extend(pack("<4I", index, 0, len(names), len(raw)) + bytes(28))
        names.extend(raw)
    return pack("<4s7I", b"PCFF", 32, len(families), 44, 32, len(names), 32 + len(names), len(records)) + names + records


def _layout(graph_id=9, arrow_direction=0, saved_presentation=False, *, extended_page=False, empty_slot=None,
            resaved_page=False, retained_empty=(), panel_bounds=_PANEL_BOUNDS, grouped=False, locked_panels=(),
            grouped_connector=None, layout_text=None):
    if extended_page or resaved_page:
        dimensions = pack("<2i", 826, 1169) + bytes(293 if extended_page else 292)
    else:
        dimensions = pack("<2i", 850, 1100) + bytes(292)
    linked_ids = (8, 9) if empty_slot is None and not resaved_page else (8,)
    references = pack("<H", len(linked_ids))
    references += b"".join(pack("<IH6s", uid, 65535, bytes(6)) for uid in linked_ids)
    graphs = []
    panel_ids = (8, graph_id if empty_slot is None else 65535) + (8,) * (len(panel_bounds) - 2)
    for index, (uid, bounds) in enumerate(zip(panel_ids, panel_bounds, strict=True)):
        panel = pack("<H", 11) + bytes(16) + pack("<4h2H", *bounds, 0, 8 if index in locked_panels else 0)
        link = _record(0x2F, pack("<H", uid))
        if index in retained_empty:
            link += _record(0x84, bytes(2))
        if saved_presentation:
            link += _record(0x30, pack("<2H", 1398, 1428))
        if empty_slot is not None and uid == 65535:
            link += _record(0xAC, bytes(48)) + _record(0x20C7, pack("<I", empty_slot))
        graphs.append(_group(0x8020, panel, link))
    line = pack("<H", 3) + bytes(28)
    ends = grouped_connector or ((3900, 1750), (600, 2300))
    points = b"".join(_record(0xD9, pack("<iiiII", 2, x, y, 0, 0x400 + i if grouped_connector else 0))
                      for i, (x, y) in enumerate(ends))
    stroke = bytearray(26)
    stroke[4:7] = bytes.fromhex("236789")
    pack_into("<3H", stroke, 8, arrow_direction, 1, 0)
    pack_into("<f", stroke, 22, 6)
    endpoint_group = _group(0x80D8, pack("<I", 2) + bytes(28), points)
    connector = _group(0x8020, line, _record(0x23, stroke) + endpoint_group)
    if grouped_connector:
        objects = b"".join(graphs[1:]) + _group(0x8019, pack("<H", 1), graphs[0] + connector)
    else:
        objects = (_group(0x8019, pack("<H", 1), b"".join(graphs)) if grouped else b"".join(graphs)) + connector
    if layout_text is not None:
        objects += layout_text
    scene = _group(0x8018, pack("<3I", 11, len(panel_ids) + 1 + (layout_text is not None),
                               int(grouped or bool(grouped_connector))), objects)
    layout = _record(0xA, dimensions) + _record(0x37, references) + scene
    header = bytearray(pack("<i", 500 if extended_page or resaved_page else 600) + bytes(100))
    if resaved_page:
        pack_into("<2i", header, 16, 1100, 2)
    units = _record(0xA1, header)
    return b"PCFFGRA4" + _group(0x8001, bytes(12), units + _group(0x8035, pack("<H", 0), layout))


def _write(project, *, bad_link=False, layout_link=None, arrow_direction=0, saved_presentation=False,
           second_source=False, replicates=False, saved_extents=None, opening=None, intervals=None,
           detail_intervals=None, extended_page=False, empty_slot=None, media=None, resaved_page=False,
           retained_empty=(), panel_bounds=_PANEL_BOUNDS, grouped=False, locked_panels=(),
           grouped_connector=None, layout_text=None, layout_fonts=(), graph_notes=False, note_appearance=None):
    replicates = replicates or intervals is not None
    table = {"format": "xy", "dataFormat": "y_replicates" if replicates else "y_single", "uid": "raw",
             "xDataSet": "x", "dataSets": ["first", "second"]}
    if replicates:
        table["replicatesCount"] = 2 if intervals is None else 3
    columns = 1 + 2 * table.get("replicatesCount", 1)
    members = {
        "document.json": {"sheets": {"data": ["source"], "graphs": ["chart"], "info": []}},
        "data/sheets/source/sheet.json": {"uid": "source", "fenID": 14, "title": "Signals", "table": table},
        "data/tables/raw/content.json": {"numberOfColumns": columns, "numberOfRows": 3},
        "data/sets/x.json": {"title": "Time", "dataType": "real", "fenID": 204},
        "data/sets/first.json": {"title": "A", "dataType": "real", "fenID": 205},
        "data/sets/second.json": {"title": "B", "dataType": "real", "fenID": 206},
        "graphs/chart/sheet.json": {"uid": "chart", "fenID": 8, "title": "Signals by date",
                                    "inputDataSets": ["first", "second"]},
    }
    if graph_notes:
        members["graphs/chart/sheet.json"]["floatingNotes"] = ["check", "missing", "check", "auto"]
        members["graphs/chart/floating_notes/check.json"] = {
            "@class": "FloatingNote", "uid": "check",
            "text": {"string": "Check α\r\nLimits", "formatting": [
                {"range": "0~4", "attributes": {"fontWeight": "bold", "tabSpacing": .75}},
                {"range": "5~14", "attributes": {"tabSpacing": .75}}]},
            **(note_appearance or {}),
        }
        members["graphs/chart/floating_notes/auto.json"] = {
            "@class": "FloatingNote", "uid": "auto", "isCompatibilityNote": True, "text": {"string": "Status"},
        }
    if opening is not None:
        members["document.json"]["uiSettings"] = opening
        members["document.json"]["sheets"]["info"] = ["notes"]
        members["info/notes/sheet.json"] = {"@class": "InfoSheet", "uid": "notes", "title": "Notes"}
    if layout_link is not None:
        sheets = members["document.json"]["sheets"]
        sheets["graphs"].append("detail")
        sheets["layouts"] = ["page"]
        chart = members["graphs/chart/sheet.json"]
        members["graphs/detail/sheet.json"] = {**chart, "uid": "detail", "fenID": 9, "title": "Detailed signals"}
        members["layouts/page/sheet.json"] = {"uid": "page", "fenID": 0, "title": "Results page",
                                              "linkedGraphSheets": (["chart", "detail"] if empty_slot is None and not resaved_page
                                                                    else ["chart"]),
                                              "mediaCollection": [] if media is None else media}
    detail_datasets = (205, 206)
    if second_source:
        members["document.json"]["sheets"]["data"].append("separate")
        members["data/sheets/separate/sheet.json"] = {
            "uid": "separate", "fenID": 15, "title": "Independent signals",
            "table": {**table, "uid": "other", "xDataSet": "time-2", "dataSets": ["first-2", "second-2"]},
        }
        members["data/tables/other/content.json"] = members["data/tables/raw/content.json"]
        for uid, title, fen_id in (("time-2", "Time", 214), ("first-2", "A", 215), ("second-2", "B", 216)):
            members[f"data/sets/{uid}.json"] = {"title": title, "dataType": "real", "fenID": fen_id}
        members["graphs/detail/sheet.json"]["inputDataSets"] = ["first-2", "second-2"]
        detail_datasets = (215, 216)
    with ZipFile(project, "w") as archive:
        for name, data in members.items():
            archive.writestr(name, json.dumps(data))
        if layout_fonts:
            archive.writestr("misc/used_fonts.bin", _layout_fonts(layout_fonts))
        csv = "1,3,4,2,\n2,,,1,2\n3,5,,3,2\n" if replicates else "1,3,\n2,,\n3,5,\n"
        if intervals is not None:
            csv = "1,2,4,9,12,14,19\n2,6,8,13,16,18,23\n3,10,12,17,20,22,27\n"
        archive.writestr("data/tables/raw/data.csv", csv)
        archive.writestr("graphs/chart/data.bin", _graph([(20, 205, "22aaff"),
                                                         (21, 207 if bad_link else 206, "ff0088")],
                                                        saved_presentation=saved_presentation,
                                                        replicates=replicates, saved_extents=saved_extents,
                                                        intervals=intervals))
        if second_source:
            other = "1,2,\n2,,\n3,6,\n" if detail_intervals is None else (
                "1,5,8,11,17,20,29\n2,7,10,13,19,22,31\n3,9,12,15,21,24,33\n"
            )
            archive.writestr("data/tables/other/data.csv", other)
        if layout_link is not None:
            detail = _graph([(20, detail_datasets[0], "22aaff"), (21, detail_datasets[1], "ff0088")], fen_id=9,
                            saved_presentation=saved_presentation, source_id=15 if second_source else 14,
                            datasets=detail_datasets, replicates=detail_intervals is not None,
                            intervals=detail_intervals)
            archive.writestr("graphs/detail/data.bin", detail)
            archive.writestr("layouts/page/data.bin", _layout(layout_link, arrow_direction, saved_presentation,
                                                            extended_page=extended_page, empty_slot=empty_slot,
                                                            resaved_page=resaved_page, retained_empty=retained_empty,
                                                            panel_bounds=panel_bounds, grouped=grouped,
                                                            locked_panels=locked_panels,
                                                            grouped_connector=grouped_connector, layout_text=layout_text))


class LegacyZipSparseXYTests(unittest.TestCase):
    def test_graph_note_stays_with_its_graph_when_another_sheet_was_active(self):
        from analisi.info import NOTE_BOLD
        from trama_qt.project import Project

        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "notes.pzt"
            focused = {"viewMode": "sheet", "currentSheetType": "Data", "currentSheets": {"data": "source"}}
            _write(path, opening=focused, graph_notes=True, note_appearance={
                "isAuto": False, "isCollapsed": False, "color": ["unknown"],
                "position": "-1;-1", "positionCollapsed": "9999999;9",
                "size": {"width": 1e100, "height": 450},
                "screenWidth": {"width": 1500, "height": 900}, "screenDPI": 96,
            })
            project = Project()
            opening = []
            project.load(path, initial_sheet=opening)
            self.assertEqual(opening, [("data", "Signals")])
            note, = [item for item in project.info_sheets.values() if item.floating]
            self.assertEqual(note.notes, "Check α\nLimits")
            self.assertEqual(note.note_layout.tab, .75)
            self.assertEqual(note.note_styles, ((0, 5, NOTE_BOLD),))
            self.assertFalse(note.use_constants)
            self.assertIsNone(note.table)
            self.assertIsNone(note.note_appearance.color)
            self.assertIsNone(note.note_appearance.size)
            self.assertIsNone(note.note_appearance.position)
            self.assertIsNone(note.note_appearance.collapsed_position)
            self.assertEqual(note.worksheet, project.sheet_key(("graph", 0)))

            project.load(path)
            native = Path(scratch) / "twice.alab"
            project.save(native)
            project = Project()
            project.load(native)
            owners = [item.worksheet for item in project.info_sheets.values() if item.floating]
            self.assertEqual(len(set(owners)), 2)
            self.assertEqual(owners, [project.sheet_key(("graph", i)) for i in (0, 1)])

    def test_saved_intervals_follow_replicate_rows_in_the_linked_graph(self):
        from trama_qt.project import Project

        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "mixed.pzt"
            _write(path, intervals={205: (4, 2, 1), 206: (2, 0, 2)})
            project = Project()
            project.load(path)
            self.assertEqual(list(project.tables), ["Signals"])
            project.move_rows("Signals", 2, 3, 0)
            project.paste("Signals", 1, 1, [["8"]])
            saved = Path(scratch) / "reopened.alab"
            project.save(saved)
            project.load(saved)
            source = project.tables["Signals"]
            method, options = source.analyses[0]
            result = analyse(method, source.frame(mask_excluded=True), options)
            points = result.tables["Saved XY coordinates"]
            a, b = (points.loc[points["Series"].eq(label)] for label in ("A", "B"))
            self.assertEqual(a["X"].tolist(), [3, 1, 2])
            self.assertEqual(a["Y"].tolist(), [13, 7, 9])
            self.assertEqual(a["Y minus"].tolist(), [3, 3, 3])
            self.assertEqual(a["Y plus"].tolist(), [0, 2, 4])
            self.assertAlmostEqual(b["Y minus"].iloc[0], sqrt(13 / 3))
            self.assertEqual(b["Y minus"].iloc[1:].tolist(), [0, 0])
            self.assertTrue(all(abs(value - sqrt(13 / 3)) < 1e-12 for value in b["Y plus"]))

    def test_unknown_interval_measure_or_point_direction_keeps_the_saved_view(self):
        for a in ((99, 2, 1), (4, 2, 9)):
            with self.subTest(series=a), TemporaryDirectory() as scratch:
                path = Path(scratch) / "invalid-intervals.pzt"
                _write(path, intervals={205: a, 206: (2, 0, 2)})
                tables = load_tables(path, restore_legacy=True)
                self.assertEqual(list(tables), ["Signals", "Imported graph · Signals by date"])
                self.assertFalse(Dataset(tables["Signals"]).analyses)
                snapshot = Dataset(tables["Imported graph · Signals by date"])
                self.assertNotIn(ZIP_SPARSE_XY, snapshot.analyses[0][1])

    def test_opening_sheet_references_use_the_imported_identities_and_recipe_slots(self):
        examples = (
            ("Data", "data", "separate", ("data", "Independent signals")),
            ("Graph", "graph", "detail", ("run", ("Independent signals", 0))),
            ("Layout", "layout", "page", ("run", ("Signals", 1))),
            ("Info", "info", "notes", ("info", None)),
            ("Data", "data", "unknown", None),
            ("Data", "graph", "detail", None),
        )
        for kind, key, uid, expected in examples:
            with self.subTest(kind=kind, key=key, uid=uid), TemporaryDirectory() as scratch:
                path = Path(scratch) / "focused.pzt"
                focused = {"viewMode": "sheet", "currentSheetType": kind, "currentSheets": {key: uid}}
                _write(path, layout_link=9, second_source=True, opening=focused)
                initial_sheet, info_sheets = [], []
                tables = load_tables(path, restore_legacy=True, info_sheets=info_sheets, initial_sheet=initial_sheet)
                self.assertEqual(list(tables), ["Signals", "Independent signals"])
                if expected == ("info", None):
                    expected = "info", info_sheets[0].uid
                self.assertEqual(initial_sheet, [expected] if expected else [])
                if kind == "Layout":
                    title, slot = initial_sheet[0][1]
                    method, _ = Dataset(tables[title]).analyses[slot]
                    self.assertEqual(method, SAVED_BINARY_LAYOUT)

    def test_missing_layout_view_does_not_change_opening_to_an_unrelated_recipe(self):
        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "missing-layout.pzt"
            focused = {"viewMode": "sheet", "currentSheetType": "Layout", "currentSheets": {"layout": "page"}}
            _write(path, layout_link=99, opening=focused)
            initial_sheet = []
            tables = load_tables(path, restore_legacy=True, initial_sheet=initial_sheet)
            self.assertFalse(initial_sheet)
            self.assertEqual(len(Dataset(tables["Signals"]).analyses), 2)

    def test_confirmed_cached_extents_restore_sample_sd_and_recalculate_after_exclusion(self):
        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "replicates.pzt"
            deviation = sqrt(.5)
            _write(path, replicates=True, saved_extents={
                205: (1., 3., 3.5 - deviation, 5.),
                206: (1., 3., 1.5 - deviation, 2.5 + deviation),
            })
            data = Dataset(load_tables(path, restore_legacy=True)["Signals"])
            method, options = data.analyses[0]
            self.assertTrue(options[ZIP_SPARSE_XY]["sample_sd"])
            report = analyse(method, data.frame(mask_excluded=True), options)
            axes, = report.figure.axes
            self.assertEqual(len(axes.containers), 2)
            a = report.tables["Saved XY coordinates"].query("Series == 'A'")
            self.assertEqual(a["Y"].tolist(), [3.5, 5.])
            self.assertAlmostEqual(a["Y minus"].iloc[0], deviation)
            self.assertAlmostEqual(a["Y plus"].iloc[0], deviation)
            self.assertTrue(a["Y plus"].isna().iloc[1])
            data.excluded.add((0, data.raw.columns.get_loc("A [1]")))
            out = Path(scratch) / "reopened.alab"
            save_project(out, {"Signals": data})
            saved = load_project(out)["Signals"]
            method, options = saved.analyses[0]
            report = analyse(method, saved.frame(mask_excluded=True), options)
            a = report.tables["Saved XY coordinates"].query("Series == 'A'")
            self.assertEqual(a["Y"].tolist(), [4., 5.])
            self.assertTrue(a[["Y minus", "Y plus"]].isna().all().all())

    def test_replicates_share_one_series_and_recalculate_from_the_original_sheet(self):
        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "replicates.pzt"
            _write(path, replicates=True, saved_presentation=True)
            tables = load_tables(path, restore_legacy=True)
            self.assertEqual(list(tables), ["Signals"])
            data = Dataset(tables["Signals"])
            method, options = data.analyses[0]
            self.assertEqual(method, SAVED_XY)
            self.assertIn("shown individually", options[LEGACY_NOTES])
            self.assertIn(ZIP_SPARSE_XY, options)
            self.assertNotIn("sample_sd", options[ZIP_SPARSE_XY])
            result = analyse(method, data.frame(mask_excluded=True), options)
            axes, = result.figure.axes
            self.assertEqual(axes.get_xlim(), (0, 4))
            self.assertEqual(axes.get_ylim(), (0, 6))
            self.assertEqual(axes.get_xlabel(), "Elapsed $ hours")
            points = result.tables["Saved XY coordinates"]
            self.assertEqual(points.groupby("Series")["Y"].apply(list).to_dict(),
                             {"A": [3., 4., 5.], "B": [2., 1., 2., 3., 2.]})
            data.raw.loc[0, "A [1]"] = 7.
            result = analyse(method, data.frame(mask_excluded=True), options)
            self.assertEqual(result.tables["Saved XY coordinates"].query("Series == 'A'")["Y"].tolist(),
                             [7., 4., 5.])
            self.assertEqual(result.figure.axes[0].get_xlim(), (0, 4))

    def test_replicates_with_an_unmatched_dataset_keep_the_snapshot(self):
        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "replicates.pzt"
            _write(path, replicates=True, bad_link=True)
            tables = load_tables(path, restore_legacy=True)
            self.assertEqual(list(tables), ["Signals", "Imported graph · Signals by date"])
            self.assertFalse(Dataset(tables["Signals"]).analyses)

    def test_saved_labels_and_marker_presentation_apply_to_graph_and_layout(self):
        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "saved-style.pzt"
            _write(path, layout_link=9, saved_presentation=True)
            table = Dataset(load_tables(path, restore_legacy=True)["Signals"])
            for method, settings in (table.analyses[0], table.analyses[2]):
                figure = analyse(method, table.frame(mask_excluded=True), settings).figure
                for axes in figure.axes:
                    self.assertEqual(axes.get_title(), "")
                    self.assertEqual(axes.get_xlabel(), "Elapsed $ hours")
                    self.assertEqual(axes.get_ylabel(), "")
                    self.assertIsNone(axes.get_legend())
                    self.assertEqual([line.get_marker() for line in axes.lines], ["v"])
                    self.assertEqual([line.get_markersize() for line in axes.lines], [8])
                    if method == SAVED_BINARY_LAYOUT:
                        x, y, width, height = axes.get_position().bounds
                        self.assertAlmostEqual(x, 84 / 1398)
                        self.assertAlmostEqual(y, 124 / 1428)
                        self.assertAlmostEqual(width, 1200 / 1398)
                        self.assertAlmostEqual(height, 1200 / 1428)

    def test_initially_empty_series_remains_linked_to_its_original_column(self):
        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "test.pzt"
            _write(path)
            tables = load_tables(path, restore_legacy=True)
            self.assertEqual(list(tables), ["Signals"])
            data = Dataset(tables["Signals"])
            method, options = data.analyses[0]
            report = analyse(method, data.frame(mask_excluded=True), options)
            self.assertEqual(report.tables["Saved XY coordinates"]["Y"].tolist(), [3, 5])
            self.assertEqual(report.figure.axes[0].get_xlim(), (0, 4))
            self.assertEqual(report.figure.axes[0].get_ylim(), (0, 6))
            data.raw.loc[1, "B"] = 4
            data.excluded.add((0, 1))
            out = Path(scratch) / "roundtrip.alab"
            save_project(out, {"Signals": data})
            restored = load_project(out)["Signals"]
            method, options = restored.analyses[0]
            report = analyse(method, restored.frame(mask_excluded=True), options)
            points = report.tables["Saved XY coordinates"]
            self.assertEqual(points["Series"].tolist(), ["B", "A"])
            self.assertEqual(points["Y"].tolist(), [4, 5])
            self.assertEqual([line.get_color() for line in report.figure.axes[0].lines], ["#ff0088", "#22aaff"])

    def test_rejects_a_binary_series_that_does_not_match_the_document(self):
        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "invalid.pzt"
            _write(path, bad_link=True)
            data = Dataset(load_tables(path, restore_legacy=True)["Signals"])
            self.assertFalse(data.analyses)

    def test_positioned_layout_round_trips_and_redraws_panels_from_the_edited_table(self):
        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "positioned.pzt"
            _write(path, layout_link=9)
            tables = load_tables(path, restore_legacy=True)
            self.assertEqual(list(tables), ["Signals"])
            dataset = Dataset(tables["Signals"])
            method, options = dataset.analyses[2]
            self.assertEqual(method, SAVED_BINARY_LAYOUT)
            figure = analyse(method, dataset.frame(mask_excluded=True), options).figure
            self.assertEqual(tuple(figure.get_size_inches()), (8.5, 11.0))
            self.assertEqual([axes.get_title() for axes in figure.axes], ["Signals by date", "Detailed signals"])
            self.assertAlmostEqual(figure.subfigs[0].bbox.x0 / figure.bbox.width, 300 / 5100)
            self.assertAlmostEqual(figure.subfigs[1].bbox.x0 / figure.bbox.width, 500 / 5100)
            self.assertAlmostEqual(figure.subfigs[1].bbox.y1 / figure.bbox.height, 1 - 2200 / 6600)
            line, = figure.artists
            self.assertEqual(tuple(line.get_xdata()), (3900 / 5100, 600 / 5100))
            self.assertEqual(tuple(line.get_ydata()), (1 - 1750 / 6600, 1 - 2300 / 6600))
            self.assertEqual(line.get_color(), "#236789")

            dataset.raw.loc[1, "B"] = 4
            saved = Path(scratch) / "positioned.alab"
            save_project(saved, {"Signals": dataset})
            restored = load_project(saved)["Signals"]
            method, options = restored.analyses[2]
            figure = analyse(method, restored.frame(mask_excluded=True), options).figure
            self.assertEqual([axes.lines[0].get_ydata().tolist() for axes in figure.axes], [[4], [4]])
            svg = Path(scratch) / "positioned.svg"
            figure.savefig(svg)
            self.assertNotIn("<image", svg.read_text(encoding="utf-8"))

    def test_positioned_layout_saves_an_empty_panel_and_keeps_the_graph_live(self):
        from analisi.legacy_zip_layout import ZIP_LAYOUT
        from trama_qt.project import Project

        def refresh(project, runs):
            job = project.plan_refresh(runs)
            self.assertFalse(project.apply_refresh(job, project.run_refresh(job)))

        with TemporaryDirectory() as scratch:
            folder = Path(scratch)
            path = folder / "reserved.pzt"
            _write(path, layout_link=8, empty_slot=1, extended_page=True,
                   media=[{"@class": "MediaObject", "uid": "empty", "fenID": 1, "representations": []}])
            project = Project()
            project.load(path)
            layout, = [run for run in project.runs if run.method == SAVED_BINARY_LAYOUT]
            refresh(project, [layout])
            expected = [{"bounds": [500, 2200, 4200, 3600]}]
            self.assertEqual(layout.options[ZIP_LAYOUT]["placeholders"], expected)
            self.assertEqual(tuple(layout.result.figure.get_size_inches()), (8.26, 11.69))
            self.assertEqual(len(layout.result.figure.axes), 1)
            self.assertEqual(len(layout.result.figure.artists), 1)  # Only the connector.
            self.assertEqual(layout.result.figure.axes[0].lines[0].get_ydata().tolist(), [3, 5])
            project.paste("Signals", 0, 1, [["7"]])
            refresh(project, project.table_runs("Signals"))
            saved = folder / "reserved.alab"
            project.save(saved)
            project.load(saved)
            layout, = [run for run in project.runs if run.method == SAVED_BINARY_LAYOUT]
            refresh(project, [layout])
            self.assertEqual(layout.options[ZIP_LAYOUT]["placeholders"], expected)
            self.assertEqual(layout.result.figure.axes[0].lines[0].get_ydata().tolist(), [7, 5])

    def test_positioned_layout_rejects_media_without_a_unique_empty_reference(self):
        empty = {"@class": "MediaObject", "uid": "empty", "fenID": 1, "representations": []}
        for media in ([], [{**empty, "representations": [{"format": "png"}]}],
                      [{**empty, "fenID": 3}], [empty, {**empty, "uid": "other"}],
                      [empty, {**empty, "fenID": 2, "uid": "other"}]):
            with self.subTest(media=media), TemporaryDirectory() as scratch:
                path = Path(scratch) / "invalid-slot.pzt"
                _write(path, layout_link=8, empty_slot=1, media=media)
                dataset = Dataset(load_tables(path, restore_legacy=True)["Signals"])
                self.assertEqual(len(dataset.analyses), 2)
                self.assertFalse(any(method == SAVED_BINARY_LAYOUT for method, _ in dataset.analyses))

    def test_resaved_layout_repeats_the_same_graph_at_the_saved_page_scale(self):
        from analisi.legacy_zip_layout import ZIP_LAYOUT

        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "resaved.pzt"
            _write(path, layout_link=8, resaved_page=True)
            table = Dataset(load_tables(path, restore_legacy=True)["Signals"])
            method, options = table.analyses[-1]
            self.assertEqual(method, SAVED_BINARY_LAYOUT)
            self.assertEqual(options[ZIP_LAYOUT]["units_per_inch"], 600)
            figure = analyse(method, table.frame(mask_excluded=True), options).figure
            self.assertEqual([axes.get_title() for axes in figure.axes], ["Signals by date"] * 2)
            self.assertAlmostEqual(figure.subfigs[1].bbox.x0 / figure.bbox.width, 500 / 4956)

    def test_layout_recovers_a_cleared_rectangle_even_if_the_old_graph_link_is_retained(self):
        from analisi.legacy_zip_layout import ZIP_LAYOUT
        from trama_qt.project import Project

        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "cleared.pzt"
            for hidden in ((1,), (0, 1)):
                with self.subTest(hidden=hidden):
                    _write(path, layout_link=9, second_source=True, retained_empty=hidden)
                    project = Project()
                    project.load(path)
                    run, = [item for item in project.runs if item.method == SAVED_BINARY_LAYOUT]
                    layout = run.options[ZIP_LAYOUT]
                    self.assertEqual(len(layout["panels"]), 2 - len(hidden))
                    self.assertEqual(len(layout["placeholders"]), len(hidden))
                    self.assertEqual(layout["placeholders"][-1]["bounds"], [500, 2200, 4200, 3600])
                    plan = project.plan_refresh([run])
                    self.assertFalse(project.apply_refresh(plan, project.run_refresh(plan)))
                    self.assertEqual(len(run.result.figure.axes), 2 - len(hidden))
                    self.assertEqual(len(run.result.figure.artists), 1)

    def test_clear_and_replace_imported_panels_keep_independent_data_links_and_rectangles(self):
        from analisi.legacy_zip_layout import ZIP_LAYOUT
        from trama_qt.project import Project

        def refresh(project, seeds):
            job = project.plan_refresh(seeds)
            self.assertFalse(project.apply_refresh(job, project.run_refresh(job)))

        with TemporaryDirectory() as scratch:
            folder = Path(scratch)
            path = folder / "occupied.pzt"
            _write(path, layout_link=9, second_source=True)
            project = Project()
            project.load(path)
            run, = [item for item in project.runs if item.method == SAVED_BINARY_LAYOUT]
            chart, detail = project.imported_layout_candidates()
            refresh(project, [run, chart, detail])
            original = deepcopy(run.options[ZIP_LAYOUT])
            self.assertTrue(project.put_imported_layout_panel(run, 0, None, None, occupied=True))
            self.assertEqual(run.options[ZIP_LAYOUT]["placeholders"], [{"bounds": original["panels"][0]["bounds"]}])
            self.assertEqual(project.layout_panel_graphs(run), {"1": detail})
            self.assertEqual(run.result.figure.axes[0].lines[0].get_ydata().tolist(), [2, 6])
            project.undo()
            self.assertEqual(run.options[ZIP_LAYOUT], original)
            project.undo(redo=True)
            bounds = list(run.options[ZIP_LAYOUT]["panels"][0]["bounds"])
            self.assertTrue(project.put_imported_layout_panel(run, 0, chart, chart.result.figure, occupied=True))
            self.assertEqual(project.layout_panel_graphs(run), {"1": chart})
            self.assertEqual(run.options[ZIP_LAYOUT]["panels"][0]["slot_bounds"], bounds)
            self.assertTrue(project.put_imported_layout_panel(run, 0, None, None, occupied=True))
            self.assertEqual(run.options[ZIP_LAYOUT]["placeholders"][-1]["bounds"], bounds)
            self.assertEqual(run.result.figure.axes, [])
            saved = folder / "empty.alab"
            project.save(saved)
            project.load(saved)
            run, = [item for item in project.runs if item.method == SAVED_BINARY_LAYOUT]
            chart, detail = project.imported_layout_candidates()
            refresh(project, [run, chart])
            self.assertTrue(project.put_imported_layout_panel(run, 1, chart, chart.result.figure, picture=True))
            self.assertEqual(len(run.result.figure.axes[0].images), 1)
            self.assertFalse(project.layout_panel_graphs(run))

    def test_place_live_graph_recalculates_its_own_sheet_and_round_trips(self):
        from analisi.legacy_zip_layout import ZIP_LAYOUT
        from trama_qt.project import Project

        def refresh(project, seeds):
            job = project.plan_refresh(seeds)
            self.assertFalse(project.apply_refresh(job, project.run_refresh(job)))

        def values(layout):
            return [list(axis.lines[0].get_ydata()) for axis in layout.result.figure.axes]

        with TemporaryDirectory() as scratch:
            folder = Path(scratch)
            path = folder / "reserved.pzt"
            _write(path, layout_link=8, empty_slot=1, second_source=True,
                   media=[{"@class": "MediaObject", "uid": "empty", "fenID": 1, "representations": []}])
            project = Project()
            project.load(path)
            layout, = [run for run in project.runs if run.method == SAVED_BINARY_LAYOUT]
            graph, = [run for run in project.imported_layout_candidates() if run.title == "Independent signals"]
            refresh(project, [layout, graph])
            self.assertTrue(project.put_imported_layout_panel(layout, 0, graph, graph.result.figure))
            self.assertEqual(values(layout), [[3, 5], [2, 6]])
            self.assertEqual(layout.options[ZIP_LAYOUT]["placeholders"], [])
            self.assertEqual(layout.options[ZIP_LAYOUT]["panels"][1]["bounds"][:2], [500, 2200])
            project.undo()
            self.assertEqual(values(layout), [[3, 5]])
            self.assertEqual(len(layout.options[ZIP_LAYOUT]["placeholders"]), 1)
            project.undo(redo=True)
            self.assertEqual(values(layout), [[3, 5], [2, 6]])
            project.paste("Independent signals", 0, 1, [["7"]])
            refresh(project, project.table_runs("Independent signals"))
            self.assertEqual(values(layout), [[3, 5], [7, 6]])
            saved = folder / "placed.alab"
            project.save(saved)
            project.load(saved)
            layout, = [run for run in project.runs if run.method == SAVED_BINARY_LAYOUT]
            refresh(project, [layout])
            self.assertEqual(values(layout), [[3, 5], [7, 6]])

    def test_picture_in_an_imported_panel_stays_fixed_after_source_edit(self):
        from analisi.legacy_zip_layout import ZIP_LAYOUT
        from trama_qt.project import Project

        def refresh(project, seeds):
            job = project.plan_refresh(seeds)
            self.assertFalse(project.apply_refresh(job, project.run_refresh(job)))

        with TemporaryDirectory() as scratch:
            folder = Path(scratch)
            path = folder / "image-slot.pzt"
            _write(path, layout_link=8, empty_slot=1,
                   media=[{"@class": "MediaObject", "uid": "empty", "fenID": 1, "representations": []}])
            project = Project()
            project.load(path)
            layout, = [run for run in project.runs if run.method == SAVED_BINARY_LAYOUT]
            graph = project.imported_layout_candidates()[0]
            refresh(project, [layout, graph])
            self.assertTrue(project.put_imported_layout_panel(layout, 0, graph, graph.result.figure, picture=True))
            picture = layout.options[ZIP_LAYOUT]["panels"][1]["picture"]
            self.assertFalse(project.layout_panel_graphs(layout))
            project.paste("Signals", 0, 1, [["20"]])
            project.save(folder / "placed.alab")
            project.load(folder / "placed.alab")
            layout, = [run for run in project.runs if run.method == SAVED_BINARY_LAYOUT]
            refresh(project, [layout])
            self.assertEqual(layout.options[ZIP_LAYOUT]["panels"][1]["picture"], picture)
            self.assertEqual(layout.result.figure.axes[0].lines[0].get_ydata().tolist(), [20, 5])
            self.assertEqual(len(layout.result.figure.axes[1].images), 1)

    def test_layout_with_two_sources_recalculates_following_each_original_sheet(self):
        from analisi.family_workflow import duplicate_family
        from analisi.legacy_restore import layout_panel_sources
        from trama_qt.project import Project

        def samples(run):
            return [axes.lines[0].get_ydata().tolist() for axes in run.result.figure.axes]

        def refresh(project, seeds):
            job = project.plan_refresh(seeds)
            self.assertFalse(project.apply_refresh(job, project.run_refresh(job)))

        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "independent.pzt"
            _write(path, layout_link=9, second_source=True)
            project = Project()
            project.load(path)
            layout, = [run for run in project.runs if run.method == SAVED_BINARY_LAYOUT]
            self.assertEqual([graph.title for graph in project.layout_panel_graphs(layout).values()],
                             ["Signals", "Independent signals"])
            refresh(project, [layout])
            self.assertEqual(samples(layout), [[3, 5], [2, 6]])
            self.assertEqual(layout_panel_sources(layout, project.layout_panel_graphs(layout)),
                             [("1 · Signals by date", "Signals"), ("2 · Detailed signals", "Independent signals")])

            project.tables["Independent signals"].raw.loc[0, "A"] = 4
            refresh(project, project.table_runs("Independent signals"))
            self.assertEqual(samples(layout), [[3, 5], [4, 6]])
            project.tables["Signals"].excluded.add((0, 1))
            refresh(project, project.table_runs("Signals"))
            self.assertEqual(samples(layout), [[5], [4, 6]])

            saved = Path(scratch) / "independent.alab"
            project.save(saved)
            restored = Project()
            restored.load(saved)
            page, = [run for run in restored.runs if run.method == SAVED_BINARY_LAYOUT]
            refresh(restored, [page])
            self.assertEqual(samples(page), [[5], [4, 6]])

            family = duplicate_family(restored.tables, (), (), ("saved-layout", page.reference), name="Copy")
            self.assertEqual(len(family.tables), 2)
            copied = Path(scratch) / "copy.alab"
            save_project(copied, family.tables)
            separate = Project()
            separate.load(copied)
            copy, = [run for run in separate.runs if run.method == SAVED_BINARY_LAYOUT]
            refresh(separate, [copy])
            self.assertEqual(samples(copy), [[5], [4, 6]])

            restored.add_tables(load_tables(path, restore_legacy=True))
            pages = [run for run in restored.runs if run.method == SAVED_BINARY_LAYOUT]
            self.assertEqual([[graph.title for graph in restored.layout_panel_graphs(run).values()] for run in pages],
                             [["Signals", "Independent signals"], ["Signals (2)", "Independent signals (2)"]])
            restored.runs = [run for run in restored.runs
                             if (run.method, run.title) != (SAVED_XY, "Independent signals")]
            job = restored.plan_refresh([page])
            errors = restored.apply_refresh(job, restored.run_refresh(job))
            self.assertRegex(errors[0], "Panel 2.*source")
            self.assertEqual(samples(page), [[5], [4, 6]])
            self.assertEqual(layout_panel_sources(page, restored.layout_panel_graphs(page)),
                             [("1 · Signals by date", "Signals")])

    def test_positioned_layout_preserves_each_replicate_interval_after_edit_and_reopen(self):
        from trama_qt.project import Project

        def refresh(project, seeds):
            job = project.plan_refresh(seeds)
            self.assertFalse(project.apply_refresh(job, project.run_refresh(job)))

        def segments(page):
            return [axes.containers[1].lines[2][0].get_segments() for axes in page.result.figure.axes]

        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "interval-layout.pzt"
            focused = {"viewMode": "sheet", "currentSheetType": "Layout", "currentSheets": {"layout": "page"}}
            _write(path, intervals={205: (4, 2, 1), 206: (2, 0, 2)}, layout_link=9, second_source=True,
                   detail_intervals={215: (4, 0, 2), 216: (3, 1, 2)}, opening=focused, extended_page=True)
            project = Project()
            initial_sheet = []
            project.load(path, initial_sheet=initial_sheet)
            layout, = [item for item in project.runs if item.method == SAVED_BINARY_LAYOUT]
            self.assertEqual(initial_sheet, [("run", ("Signals", 1))])
            self.assertEqual([graph.title for graph in project.layout_panel_graphs(layout).values()],
                             ["Signals", "Independent signals"])
            refresh(project, [layout])
            figure = layout.result.figure
            self.assertEqual(tuple(figure.get_size_inches()), (8.26, 11.69))
            self.assertAlmostEqual(figure.subfigs[0].bbox.x0 / figure.bbox.width, 300 / 4956)
            self.assertAlmostEqual(figure.subfigs[1].bbox.y1 / figure.bbox.height, 1 - 2200 / 7014)
            a, b = segments(layout)
            self.assertEqual(a[0].tolist(), [[1, 2], [1, 9]])
            self.assertEqual(b[0].tolist(), [[1, 8], [1, 11]])

            project.move_rows("Independent signals", 2, 3, 0)
            project.paste("Independent signals", 1, 1, [["20"]])
            refresh(project, project.table_runs("Independent signals"))
            a, b = segments(layout)
            self.assertEqual(a[0].tolist(), [[1, 2], [1, 9]])
            self.assertEqual([bar.tolist() for bar in b],
                             [[[3, 9], [3, 15]], [[1, 13], [1, 20]], [[2, 10], [2, 13]]])

            saved = Path(scratch) / "positioned.alab"
            project.save(saved)
            project.load(saved)
            page, = [item for item in project.runs if item.method == SAVED_BINARY_LAYOUT]
            refresh(project, [page])
            self.assertEqual([[bar.tolist() for bar in side] for side in segments(page)],
                             [[bar.tolist() for bar in side] for side in (a, b)])

    def test_layout_text_preserves_page_placement_and_literal_vector_text(self):
        from matplotlib import rc_context

        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "label.pzt"
            _write(path, layout_link=9, layout_text=_layout_text("Dose $ en µmol", emphasis=3, color=0xFF896723))
            dataset = Dataset(load_tables(path, restore_legacy=True)["Signals"])
            layouts = [options for method, options in dataset.analyses if method == SAVED_BINARY_LAYOUT]
            self.assertEqual(len(layouts), 1)
            options, = layouts
            figure = analyse(SAVED_BINARY_LAYOUT, dataset.frame(), options).figure
            label, = figure.texts
            self.assertEqual(label.get_text(), "Dose $ en µmol")
            self.assertEqual(label.get_fontsize(), 20)
            self.assertEqual(label.get_fontweight(), "bold")
            self.assertEqual(label.get_fontstyle(), "italic")
            self.assertEqual(label.get_color(), "#236789")
            self.assertEqual(label.get_position(), (1100 / 5100, 1 - 1850 / 6600))
            self.assertGreater(label.get_zorder(), max(panel.get_zorder() for panel in figure.subfigs))
            svg = Path(scratch) / "label.svg"
            with rc_context({"svg.fonttype": "none"}):
                figure.savefig(svg)
            self.assertIn("Dose $ en µmol", svg.read_text(encoding="utf-8"))

    def test_layout_text_preserves_style_changes_in_vector_export(self):
        from matplotlib import rc_context
        from xml.etree.ElementTree import parse
        from analisi.legacy_zip_layout import ZIP_LAYOUT

        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "label.pzt"
            _write(path, layout_link=9, layout_text=_layout_text(
                "Dose was doubled µmol", style_changes=((9, 3), (16, 0))))
            dataset = Dataset(load_tables(path, restore_legacy=True)["Signals"])
            options, = (options for method, options in dataset.analyses if method == SAVED_BINARY_LAYOUT)
            note, = options[ZIP_LAYOUT]["texts"]
            self.assertEqual(note["note_styles"], [[0, 9, 1], [9, 16, 3]])
            figure = analyse(SAVED_BINARY_LAYOUT, dataset.frame(), options).figure
            svg = Path(scratch) / "layout.svg"
            with rc_context({"svg.fonttype": "none"}):
                figure.savefig(svg)
            labels = {node.text: node for node in parse(svg).iter("{http://www.w3.org/2000/svg}text")}
            bold = labels["Dose was "]
            italic = labels["doubled"]
            plain = labels[" µmol"]
            self.assertIn("700", bold.attrib["style"])
            self.assertIn("italic", italic.attrib["style"])
            self.assertNotIn("italic", plain.attrib["style"])
            self.assertEqual(bold.attrib["y"], italic.attrib["y"])
            self.assertLess(float(bold.attrib["x"]), float(italic.attrib["x"]))

    def test_imported_layout_note_keeps_its_font_and_point_size(self):
        from matplotlib import rc_context
        from xml.etree.ElementTree import parse
        from analisi.legacy_zip_layout import ZIP_LAYOUT

        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "label.pzt"
            note = _layout_text("Dose was doubled", size=28, font_id=2, style_changes=((9, 3),))
            _write(path, layout_link=9, layout_text=note, layout_fonts=("Arial", "Verdana", "Calibri"))
            dataset = Dataset(load_tables(path, restore_legacy=True)["Signals"])
            options, = (options for method, options in dataset.analyses if method == SAVED_BINARY_LAYOUT)
            saved, = options[ZIP_LAYOUT]["texts"]
            self.assertEqual((saved["font"], saved["size"], saved["note_styles"]),
                             ("Calibri", 28, [[0, 9, 1], [9, 16, 3]]))
            figure = analyse(SAVED_BINARY_LAYOUT, dataset.frame(), options).figure
            svg = Path(scratch) / "layout.svg"
            with rc_context({"svg.fonttype": "none"}):
                figure.savefig(svg)
            labels = {node.text: node.attrib for node in parse(svg).iter("{http://www.w3.org/2000/svg}text")}
            for name in ("Dose was ", "doubled"):
                self.assertIn("Calibri", labels[name]["style"])
                self.assertIn("28px", labels[name]["style"])

    def test_centered_layout_note_keeps_its_anchor_after_edit(self):
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from analisi.legacy_zip_layout import ZIP_LAYOUT
        from trama_qt.project import Project, compute

        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "label.pzt"
            note = _layout_text("A centered note", paragraph=(0, 2, 100, 6, 107, 100))
            _write(path, layout_link=9, layout_text=note)
            project = Project()
            project.load(path)
            run, = (run for run in project.runs if run.method == SAVED_BINARY_LAYOUT)
            self.assertTrue(project.edit_imported_layout_text(run, 0, "A longer centered note"))
            saved = Path(scratch) / "label.alab"
            project.save(saved)
            reopened = Project()
            reopened.load(saved)
            run, = (run for run in reopened.runs if run.method == SAVED_BINARY_LAYOUT)
            note, = run.options[ZIP_LAYOUT]["texts"]
            left, top, right, _ = note["bounds"]
            self.assertEqual(note["align"], "center")
            self.assertAlmostEqual((left + right) / 2, 1800)
            self.assertEqual(top, 1850)
            result = compute(run, reopened.input_frame(run), layout_data=reopened.layout_panel_data(run))
            figure = result.figure
            canvas = FigureCanvasAgg(figure)
            box = figure.trama_layout_texts[0].get_window_extent(canvas.get_renderer())
            self.assertAlmostEqual((box.x0 + box.x1) / 2 / figure.bbox.width, 1800 / 5100)

    def test_editing_a_layout_note_near_the_edge_keeps_it_on_the_page(self):
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from analisi.legacy_zip_layout import ZIP_LAYOUT
        from trama_qt.project import Project

        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "edge.pzt"
            note = _layout_text("A", bounds=(160, 6440, 350, 6580),
                                paragraph=(0, 2, 100, 2, 107, 100))
            _write(path, layout_link=9, layout_text=note)
            project = Project()
            project.load(path)
            run, = (run for run in project.runs if run.method == SAVED_BINARY_LAYOUT)
            self.assertTrue(project.edit_imported_layout_text(run, 0, "A longer note", size=28))
            note, = run.options[ZIP_LAYOUT]["texts"]
            self.assertEqual((note["text"], note["align"]), ("A longer note", "right"))
            self.assertEqual((note["bounds"][0], note["bounds"][3]), (0, 6600))
            figure = run.result.figure
            canvas = FigureCanvasAgg(figure)
            box = figure.trama_layout_texts[0].get_window_extent(canvas.get_renderer())
            self.assertAlmostEqual(box.x0, 0)
            self.assertAlmostEqual(box.y0, 0)

    def test_layout_arrows_keep_the_saved_direction_at_each_endpoint(self):
        from matplotlib.patches import Polygon

        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "arrows.pzt"
            for direction, expected in ((1, ((600, 2300),)),
                                        (2, ((3900, 1750),)),
                                        (3, ((3900, 1750), (600, 2300)))):
                with self.subTest(direction=direction):
                    _write(path, layout_link=9, arrow_direction=direction)
                    dataset = Dataset(load_tables(path, restore_legacy=True)["Signals"])
                    method, options = dataset.analyses[2]
                    figure = analyse(method, dataset.frame(mask_excluded=True), options).figure
                    heads = [artist for artist in figure.artists if isinstance(artist, Polygon)]
                    self.assertEqual(len(heads), len(expected))
                    for head, (x, y) in zip(heads, expected, strict=True):
                        self.assertAlmostEqual(head.get_xy()[0][0], x / 5100)
                        self.assertAlmostEqual(head.get_xy()[0][1], 1 - y / 6600)

    def test_layout_with_a_missing_panel_keeps_the_two_viewable_graphs(self):
        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "invalid-panel.pzt"
            _write(path, layout_link=10)
            frame = load_tables(path, restore_legacy=True)["Signals"]
            self.assertEqual(len(Dataset(frame).analyses), 2)
            self.assertIn("Layout unavailable for Results page.", " ".join(frame.attrs.get("import_warnings", ())))
