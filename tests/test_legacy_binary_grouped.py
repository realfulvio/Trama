from pathlib import Path
from struct import pack
from tempfile import TemporaryDirectory
import unittest

from matplotlib.colors import to_hex
from numpy.testing import assert_allclose
from pandas.testing import assert_frame_equal

from analisi.category_graphs import (
    BOTH_INTERVALS, GROUPED_BAR_SPACING, GROUPED_SERIES_ORDER, INTERVAL_DIRECTION, LOWER_INTERVAL, NEW_BLOCK,
    OVERLAY_SHORTER, RIGHT_SIDE,
    RIGHT_TICK_FIELDS, SERIES_INTERVAL_DIRECTION, SERIES_PLACEMENT, SERIES_SIDE, SHOW_RIGHT_TITLE,
    SHOW_UNUSED_LEFT_AXIS, STACK_BY_AXIS, UPPER_INTERVAL,
)
from analisi.data import Dataset, GROUPED_AXIS_STACK_VERSION, GROUPED_BAR_BLOCK_VERSION, load_project, load_tables, project_document, save_project
from analisi.grouped_summaries import SERIES_SUMMARY
from analisi.presentation import apply_style
from analisi.workbench import analyse
from test_legacy_binary import dataset, group, record, worksheet_note
from test_legacy_binary_graphs import _project
from test_legacy_zip_grouped import graph_group, write_fixture


def write_binary_fixture(path, *, damaged_index=False, missing=False, recent_binary=False,
                         asymmetric_replicates=False, empty_group=False, **graph_variations):
    def field(uid, role, title, values, *extra, repeats=1, text_size=0):
        mode = 12 if role == 256 else 61
        header = pack("<15i", uid, 0, 1, -1, 14, 101, 0, 2 if role == 256 else 1, role, mode,
                      repeats, 199, 0, len(values) // repeats, len(values))
        cells = pack("<HI", 0, len(values))
        cells += b"".join(pack("<IIf", status, 0, value) for status, value in values)
        return group(0xF, header, record(9, title + b"\0"), record(0x10, cells),
                     record(0x8F, pack("<6i", 3, 0, -1, 1, text_size, len(title))),
                     record(0x90, b"\x01\x00"), *extra)

    text = b"BeforeAfter"
    first, second = 6 << 16, (5 << 16) | 6
    names = field(199, 256, b"", [(1, first), (1, second)],
                  record(0x11, pack("<I", len(text)) + text),
                  record(0x92, pack("<3I", 2, first, second + int(damaged_index))),
                  record(0xB6, pack("<7I", 2, 0, 0, 6, 1, 6, 5)), text_size=len(text))
    if asymmetric_replicates:
        data = ((1, 3, 7, 2, 4, 8), (4, 6, 9, 3, 5, 8), (2, 4, 9, 6, 8, 11), (7, 9, 12, 1, 3, 5))
    else:
        data = ((1, 3, 2, 4), (4, 6, 3, 5), (2, 4, 6, 8), (7, 9, 1, 3))
    repeats = len(data[0]) // 2
    links, datasets = [], []
    for index, (title, raw) in enumerate(zip(b"ABCD", data, strict=True)):
        uid = 200 + index
        links.append(record(0xD, pack("<3I", index, uid, repeats) + bytes(12 * repeats)))
        values = [(105, value) for value in raw]
        if missing and index == 0:
            values[-1] = (0, 3.4e38)
        datasets.append(field(uid, 8, bytes([title]), values, repeats=repeats))
    source = group(0x8, pack("<H", 14), record(9, b"Visits\0"),
                   record(0x8E, pack("<8i", 199, 107, 3, 3, 61, 0, 3, 3)), *links, names, *datasets)
    if recent_binary:
        current_names = dataset(199, 14, 256, b"", [(1, 0), (1, 0)], mode=12, text=[b"Before", b"After"], linked_x=199)
        current_cells = [[(1, value) for value in values] for values in data]
        if empty_group:
            current_cells[1][:repeats] = [(0, 3.4e38)] * repeats
        current_data = [
            dataset(200 + i, 14, 8, bytes([title]), values, mode=61,
                    repeats=repeats, linked_x=199, format_sentinels=True)
            for i, (title, values) in enumerate(zip(b"ABCD", current_cells, strict=True))
        ]
        layout = pack("<22i", 199, 81, 0, 0, 61, 0, 3, 3, -2, 10, 0, 1, 0, 0, -1, -1, 0, -1, 0, 3, 3, 3)
        source = group(0x8, pack("<H", 14), record(9, b"Visits\0"),
                       record(0x8E, layout), *links, current_names, *current_data)
    chart = graph_group(legacy=not recent_binary, recent_binary=recent_binary, empty_group=empty_group, **graph_variations)
    if recent_binary:
        chart = chart[:-2] + worksheet_note(0, b"Check the stacked intervals.") + chart[-2:]
    path.write_bytes(_project([7], source, chart, source_ids=[14]))


class LegacyBinaryGroupedTests(unittest.TestCase):
    def test_binary_and_zip_projects_restore_the_same_linked_chart(self):
        with TemporaryDirectory() as scratch:
            binary, modern = [Path(scratch) / f"grouped.{suffix}" for suffix in ("pzf", "pzt")]
            write_binary_fixture(binary)
            write_fixture(modern)
            first, second = [load_tables(path, restore_legacy=True)["Visits"] for path in (binary, modern)]
            self.assertFalse(first.attrs.get("import_warnings"))
            assert_frame_equal(first, second, check_dtype=False)
            legacy, zipped = Dataset(first), Dataset(second)
            self.assertEqual(len(legacy.analyses), 1)
            self.assertEqual(legacy.analyses, zipped.analyses)
            self.assertEqual(legacy.graph_styles, zipped.graph_styles)
            method, options = legacy.analyses[0]
            figure = analyse(method, legacy.frame(), options).figure
            bars = figure.axes[0]._tramastat_grouped["handles"]
            self.assertEqual(bars["B"].patches[0].get_y(), 2.)
            self.assertEqual(bars["D"].patches[0].get_y(), 3.)
            legacy.raw.loc[0, "C [2]"] = 6.
            updated = analyse(method, legacy.frame(), options).figure
            self.assertEqual(updated.axes[0]._tramastat_grouped["handles"]["D"].patches[0].get_y(), 4.)

    def test_custom_legend_caption_and_automatic_column_title_on_split_axes(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "legend.pzf"
            write_binary_fixture(path, recent_binary=True, adjacent=True, sides=(1, 2, 1, 2),
                                 legend_text={1: b"Saved B", 2: b"Old text"}, custom_legend=(1,))
            dataset = Dataset(load_tables(path, restore_legacy=True)["Visits"])
            method, options = dataset.analyses[0]
            figure = analyse(method, dataset.frame(), options).figure
            apply_style(figure, dataset.graph_styles[0])
            labels = [text.get_text() for text in figure.axes[0].get_legend().get_texts()]
            self.assertEqual(labels, ["D", "C", "Saved B", "A"])

    def test_saved_legend_after_hiding_and_redisplaying_a_custom_caption(self):
        for hidden, expected in ((True, ["D", "Alias C", "A"]), (False, ["D", "Alias C", "A", "Legend"])):
            with self.subTest(hidden=hidden), TemporaryDirectory() as directory:
                path = Path(directory) / "edited.pzf"
                write_binary_fixture(path, recent_binary=True, adjacent=True, sides=(1, 2, 1, 2),
                                     legend_text={1: b"Legend", 2: b"Alias C"}, custom_legend=(1, 2),
                                     omitted_legend=(1,) if hidden else (), legend_positions={1: (1663, 683)})
                dataset = Dataset(load_tables(path, restore_legacy=True)["Visits"])
                method, options = dataset.analyses[0]
                figure = analyse(method, dataset.frame(), options).figure
                apply_style(figure, dataset.graph_styles[0])
                self.assertEqual([text.get_text() for text in figure.axes[0].get_legend().get_texts()], expected)

    def test_recent_binary_keeps_all_bars_when_only_some_legend_entries_are_saved(self):
        for omitted, expected in (((1, 2), ["D", "A"]), ((0, 1, 2, 3), [])):
            with self.subTest(omitted=omitted), TemporaryDirectory() as scratch:
                path = Path(scratch) / "legend.pzf"
                write_binary_fixture(path, recent_binary=True, omitted_legend=omitted)
                dataset = Dataset(load_tables(path, restore_legacy=True)["Visits"])
                method, options = dataset.analyses[0]
                figure = analyse(method, dataset.frame(), options).figure
                apply_style(figure, dataset.graph_styles[0])
                axes = figure.axes[0]
                legend = axes.get_legend()
                self.assertEqual([t.get_text() for t in legend.get_texts()] if legend else [], expected)
                handles = axes._tramastat_grouped["handles"]
                self.assertEqual(set(handles), set("ABCD"))
                self.assertTrue(all(bar.get_visible() for handle in handles.values() for bar in handle.patches))

    def test_recent_binary_restores_linked_bars_and_their_saved_appearance(self):
        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "replicates.pzf"
            write_binary_fixture(path, recent_binary=True)
            worksheet = Dataset(load_tables(path, restore_legacy=True)["Visits"])
            (method, options), = worksheet.analyses
            self.assertEqual(options[GROUPED_BAR_SPACING], {
                "adjacent": 25, "groups": 50, "empty": 100, "leading": 50, "trailing": 50,
            })
            before = analyse(method, worksheet.frame(), options)
            apply_style(before.figure, worksheet.graph_styles[0])
            axes, = before.figure.axes
            bars = axes._tramastat_grouped["handles"]
            self.assertEqual(axes.get_ylim(), (0., 40.))
            self.assertEqual([item.get_text() for item in axes.get_legend().get_texts()], list("DCBA"))
            self.assertEqual(bars["A"].patches[0].get_y(), 0.)
            self.assertEqual(bars["B"].patches[0].get_y(), 2.)
            self.assertEqual(bars["B"].patches[0].get_x(), bars["A"].patches[0].get_x())
            self.assertGreater(bars["C"].patches[0].get_x(), bars["B"].patches[0].get_x())
            self.assertEqual(to_hex(bars["A"].patches[0].get_facecolor()), "#175573")
            self.assertEqual(bars["C"].patches[0].get_hatch(), "-")
            self.assertEqual(bars["D"].patches[0].get_linewidth(), 1.44)
            line = bars["B"]._tramastat_grouped_series["errorbar"].lines[2][0]
            self.assertEqual(line.get_segments()[0][:, 1].tolist(), [7., 8.])
            self.assertEqual(to_hex(line.get_colors()[0]), "#332211")
            self.assertEqual(line.get_linewidths()[0], 1.44)
            worksheet.raw.loc[0, "A [2]"] = 9.
            alab = Path(scratch) / "edited.alab"
            save_project(alab, {"Visits": worksheet})
            reopened = load_project(alab)["Visits"]
            self.assertEqual(reopened.analyses, worksheet.analyses)
            self.assertEqual(reopened.graph_styles, worksheet.graph_styles)
            after = analyse(method, reopened.frame(), options)
            changed = after.figure.axes[0]._tramastat_grouped["handles"]["B"]
            self.assertEqual(changed.patches[0].get_y(), 5.)
            self.assertEqual(changed._tramastat_grouped_series["errorbar"].lines[2][0]
                             .get_segments()[0][:, 1].tolist(), [10., 11.])

    def test_regular_short_and_uncapped_intervals_survive_import_and_reopen(self):
        with TemporaryDirectory() as directory:
            source = Path(directory) / "caps.pzf"
            write_binary_fixture(source, recent_binary=True, asymmetric_replicates=True, intervals=(4,) * 4,
                                 directions=(1, 2, 0, 2), cap_styles=((2, 2), (1, 5), (1, 1), (1, 1)))
            dataset = Dataset(load_tables(source, restore_legacy=True)["Visits"])
            path = Path(directory) / "caps.alab"
            save_project(path, {"Visits": dataset})
            for sheet in (dataset, load_project(path)["Visits"]):
                (method, options), = sheet.analyses
                self.assertEqual(options["Series interval cap lengths"], dict.fromkeys("ABCD", [6., 12.]))
                figure = analyse(method, sheet.frame(), options).figure
                apply_style(figure, sheet.graph_styles[0])
                bars = figure.axes[0]._tramastat_grouped["handles"]
                for name, length in zip("ABCD", (0., 6., 12., 12.), strict=True):
                    _, caps, stems = bars[name]._tramastat_grouped_series["errorbar"].lines
                    self.assertTrue(stems[0].get_visible())
                    self.assertTrue(caps)
                    for cap in caps:
                        self.assertEqual(cap.get_visible(), length > 0)
                        self.assertAlmostEqual(cap.get_markersize(), length)
            write_binary_fixture(source, recent_binary=True, cap_styles=((2, 5), (1, 5), (1, 1), (1, 1)))
            self.assertFalse(Dataset(load_tables(source, restore_legacy=True)["Visits"]).analyses)

    def test_recent_binary_restores_directions_and_range_before_recalculation(self):
        with TemporaryDirectory() as scratch:
            file = Path(scratch) / "mixed.pzf"
            write_binary_fixture(file, recent_binary=True, asymmetric_replicates=True,
                                 directions=(1, 2, 0, 2), intervals=(4,) * 4)
            worksheet = Dataset(load_tables(file, restore_legacy=True)["Visits"])
            (method, options), = worksheet.analyses
            self.assertEqual(options["Interval"], "Range")
            self.assertEqual(options[INTERVAL_DIRECTION], UPPER_INTERVAL)
            self.assertEqual(options[SERIES_INTERVAL_DIRECTION],
                             {"A": LOWER_INTERVAL, "B": BOTH_INTERVALS, "D": BOTH_INTERVALS})
            original = analyse(method, worksheet.frame(), options)
            self.assertEqual(original.tables["Graph data"].loc[0, ["Lower", "Upper"]].tolist(), [1., 7.])

            worksheet.raw.loc[0, "A [2]"] = 9.
            alab = Path(scratch) / "edited.alab"
            save_project(alab, {"Visits": worksheet})
            reopened = load_project(alab)["Visits"]
            self.assertEqual(reopened.analyses, worksheet.analyses)
            result = analyse(method, reopened.frame(), options)
            handles = result.figure.axes[0]._tramastat_grouped["handles"]
            for name, limits, caps in (("A", [1., 17 / 3], [[1.], []]),
                                       ("B", [29 / 3, 44 / 3], [[29 / 3], [44 / 3]]),
                                       ("C", [5., 9.], [[], [9.]])):
                error = handles[name]._tramastat_grouped_series["errorbar"]
                assert_allclose(error.lines[2][0].get_segments()[0][:, 1], limits, atol=1e-12, rtol=0.)
                for cap, expected in zip(error.lines[1], caps, strict=True):
                    assert_allclose([float(value) for value in cap.get_ydata()[:1]], expected, atol=1e-12, rtol=0.)
            self.assertEqual(result.tables["Graph data"].loc[0, ["Lower", "Upper"]].tolist(), [1., 9.])

    def test_adjacent_bars_keep_graph_order_separate_from_worksheet_order(self):
        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "adjacent.pzf"
            write_binary_fixture(path, recent_binary=True, adjacent=True, graph_order=(3, 2, 1, 0),
                                 sides=(1, 1, 2, 2), directions=(1, 2, 0, 2), intervals=(4,) * 4)
            sheet = Dataset(load_tables(path, restore_legacy=True)["Visits"])
            (method, options), = sheet.analyses
            self.assertEqual(options[GROUPED_SERIES_ORDER], list("DCBA"))
            self.assertNotIn(SERIES_PLACEMENT, options)
            self.assertEqual(options[GROUPED_BAR_SPACING], {
                "adjacent": 0, "groups": 100, "empty": 100, "leading": 50, "trailing": 50,
            })
            self.assertEqual(options[SERIES_SIDE], {"C": RIGHT_SIDE, "D": RIGHT_SIDE})
            saved = Path(scratch) / "adjacent-edited.alab"
            sheet.raw.loc[0, "B [2]"] = 10.
            save_project(saved, {"Visits": sheet})
            reopened = load_project(saved)["Visits"]
            self.assertEqual(reopened.analyses, sheet.analyses)
            self.assertEqual(list(reopened.raw.columns[1::2]), ["A [1]", "B [1]", "C [1]", "D [1]"])
            result = analyse(method, reopened.frame(), options)
            left, right = result.figure.axes
            apply_style(result.figure, reopened.graph_styles[0])
            self.assertEqual([item.get_text() for item in left.get_legend().get_texts()], list("ABCD"))
            groups = left._tramastat_grouped
            self.assertEqual(groups["worksheet_order"], list("ABCD"))
            self.assertEqual(groups["series_order"], list("DCBA"))
            bars = groups["handles"]
            self.assertEqual([bars[name].patches[0].get_x() for name in "DCBA"], [.5, 1.5, 2.5, 3.5])
            self.assertTrue(all(bars[name].patches[0].axes is right for name in "DC"))
            self.assertEqual(bars["B"].patches[0].get_height(), 7.)
            self.assertEqual(bars["A"].patches[0].get_height(), 2.)

    def test_recent_binary_uses_common_direction_as_graph_default(self):
        with TemporaryDirectory() as scratch:
            file = Path(scratch) / "below.pzf"
            write_binary_fixture(file, recent_binary=True, directions=(1,) * 4)
            worksheet = Dataset(load_tables(file, restore_legacy=True)["Visits"])
            (_, options), = worksheet.analyses
            self.assertEqual(options[INTERVAL_DIRECTION], LOWER_INTERVAL)
            self.assertNotIn(SERIES_INTERVAL_DIRECTION, options)

    def test_adjacent_bars_use_saved_gap_for_an_empty_series_slot(self):
        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "one-empty-slot.pzf"
            write_binary_fixture(path, recent_binary=True, adjacent=True, empty_group=True)
            sheet = Dataset(load_tables(path, restore_legacy=True)["Visits"])
            (method, options), = sheet.analyses
            self.assertEqual(options[GROUPED_BAR_SPACING], {
                "adjacent": 25, "groups": 90, "empty": 30, "leading": 70, "trailing": 35,
            })
            self.assertTrue(sheet.raw.loc[0, ["B [1]", "B [2]"]].isna().all())
            result = analyse(method, sheet.frame(), options)
            axes, = result.figure.axes
            bars = axes._tramastat_grouped["handles"]
            self.assertEqual(len(bars["B"].patches), 1)
            self.assertAlmostEqual(bars["C"].patches[0].get_x(), 2.5)
            self.assertAlmostEqual(axes.get_xlim()[1], 11.)
            sheet.raw.loc[0, "B [1]"] = 8.
            after = analyse(method, sheet.frame(), options).figure.axes[0]
            moved = after._tramastat_grouped["handles"]
            self.assertEqual(moved["B"].patches[0].get_height(), 8.)
            self.assertAlmostEqual(moved["C"].patches[0].get_x(), 3.2)

    def test_overlaid_and_separated_series_remain_editable_after_reopening(self):
        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "blocks.pzf"
            write_binary_fixture(path, recent_binary=True, separate_overlay=True, empty_group=True)
            sheet = Dataset(load_tables(path, restore_legacy=True)["Visits"])
            (method, options), = sheet.analyses
            self.assertEqual(options[SERIES_PLACEMENT], {"B": OVERLAY_SHORTER, "C": NEW_BLOCK})
            self.assertEqual(options[GROUPED_BAR_SPACING], {
                "adjacent": 25, "groups": 90, "empty": 30, "leading": 70, "trailing": 35,
            })
            before = analyse(method, sheet.frame(), options).figure.axes[0]
            self.assertEqual([tick.get_text() for tick in before.get_xticklabels()], ["Before", "After"] * 2)
            bars = before._tramastat_grouped["handles"]
            self.assertEqual(len(bars["B"].patches), 1)
            self.assertAlmostEqual(bars["C"].patches[0].get_x(), 4.1)
            self.assertAlmostEqual(before.get_xlim()[1], 10.1)

            sheet.raw.loc[0, "B [1]"] = 1.
            saved = Path(scratch) / "reopened.alab"
            self.assertEqual(project_document({"Visits": sheet})["version"], GROUPED_BAR_BLOCK_VERSION)
            save_project(saved, {"Visits": sheet})
            reopened = load_project(saved)["Visits"]
            self.assertEqual(reopened.analyses, sheet.analyses)
            after = analyse(method, reopened.frame(), options).figure.axes[0]
            bars = after._tramastat_grouped["handles"]
            first, overlay = (bars[name].patches[0] for name in "AB")
            self.assertEqual(first.get_x(), overlay.get_x())
            self.assertEqual((overlay.get_y(), overlay.get_height()), (0., 1.))
            self.assertGreater(overlay.get_zorder(), first.get_zorder())
            self.assertEqual(after.get_xlim(), before.get_xlim())

    def test_recent_overlay_can_share_a_position_across_independent_axes(self):
        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "two-scales.pzf"
            write_binary_fixture(path, recent_binary=True, separate_overlay=True, empty_group=True,
                                 sides=(1, 2, 1, 2))
            sheet = Dataset(load_tables(path, restore_legacy=True)["Visits"])
            (method, options), = sheet.analyses
            self.assertEqual(options[SERIES_PLACEMENT]["B"], OVERLAY_SHORTER)
            left, right = analyse(method, sheet.frame(), options).figure.axes
            bars = left._tramastat_grouped["handles"]
            self.assertIs(bars["B"].patches[0].axes, right)
            self.assertEqual(bars["B"].patches[0].get_x(), bars["A"].patches[1].get_x())

    def test_separated_graph_with_inconsistent_centers_keeps_only_the_data(self):
        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "inconsistent-spacing.pzf"
            write_binary_fixture(path, recent_binary=True, separate_overlay=True, empty_group=True,
                                 wrong_position=True)
            frame = load_tables(path, restore_legacy=True)["Visits"]
            self.assertEqual(frame.shape, (2, 9))
            self.assertFalse(Dataset(frame).analyses)

    def test_recent_binary_keeps_mixed_summaries_when_recalculated_and_saved(self):
        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "mixed-summary.pzf"
            write_binary_fixture(path, recent_binary=True, asymmetric_replicates=True, intervals=(7, 0, 1, 3),
                                 center_codes=(4, 0, 0, 4), geometric=(False, True, True, False),
                                 directions=(2, 0, 0, 2), sides=(1, 1, 2, 2))
            sheet = Dataset(load_tables(path, restore_legacy=True)["Visits"])
            (method, options), = sheet.analyses
            self.assertEqual(options[SERIES_SUMMARY], {
                "A": "Median and 95% CI", "B": "Geometric mean", "C": "Geometric mean and geometric SD",
                "D": "Median and interquartile range (n + 1)",
            })
            self.assertEqual(options[SERIES_SIDE], {"C": RIGHT_SIDE, "D": RIGHT_SIDE})
            self.assertIn(GROUPED_BAR_SPACING, options)
            first = analyse(method, sheet.frame(), options).tables["Graph data"]
            values = first.loc[first["Row"] == "Before"].set_index("Group")
            self.assertEqual(values.loc["A", ["Estimate", "Lower", "Upper", "Actual confidence (%)"]].tolist(),
                             [3., 1., 7., 75.])
            self.assertAlmostEqual(values.loc["B", "Estimate"], 6.)
            self.assertTrue(values.loc["B", ["Lower", "Upper"]].isna().all())
            self.assertEqual(values.loc["D", ["Estimate", "Lower", "Upper"]].tolist(), [9., 7., 12.])
            sheet.raw.loc[0, "A [3]"] = 11.
            saved = Path(scratch) / "mixed-summary.alab"
            save_project(saved, {"Visits": sheet})
            reopened = load_project(saved)["Visits"]
            self.assertEqual(reopened.analyses, sheet.analyses)
            result = analyse(method, reopened.frame(), options)
            self.assertEqual(result.tables["Graph data"].loc[0, "Upper"], 11.)
            error = result.figure.axes[0]._tramastat_grouped["handles"]["A"]._tramastat_grouped_series["errorbar"]
            assert_allclose(error.lines[2][0].get_segments()[0][:, 1], [1., 11.], rtol=0., atol=1e-12)

    def test_recent_grouped_right_axis_keeps_ticks_title_and_intervals_after_edit(self):
        with TemporaryDirectory() as scratch:
            file = Path(scratch) / "dual-axis.pzf"
            write_binary_fixture(file, recent_binary=True, sides=(1, 1, 2, 2), directions=(1, 2, 0, 2),
                                 intervals=(4,) * 4, right_caption=(b"Load (units)", True))
            sheet = Dataset(load_tables(file, restore_legacy=True)["Visits"])
            (method, options), = sheet.analyses
            self.assertEqual(options[SERIES_SIDE], {"C": RIGHT_SIDE, "D": RIGHT_SIDE})
            self.assertEqual(options[RIGHT_TICK_FIELDS["step"]], 7.5)
            self.assertEqual(options[RIGHT_TICK_FIELDS["start"]], 2.5)
            self.assertEqual(options["Right title"], "Load (units)")
            self.assertEqual(options["Interval"], "Range")

            sheet.raw.loc[0, "C [2]"] = 10.
            saved = Path(scratch) / "changed.alab"
            save_project(saved, {"Visits": sheet})
            reopened = load_project(saved)["Visits"]
            self.assertEqual(reopened.analyses, sheet.analyses)
            result = analyse(method, reopened.frame(), options)
            apply_style(result.figure, reopened.graph_styles[0])
            left, right = result.figure.axes
            self.assertEqual(left.get_ylim(), (0., 30.))
            self.assertEqual(right.get_ylim(), (0., 60.))
            self.assertEqual(right.get_yticks().tolist(), [2.5, 10., 17.5, 25., 32.5, 40., 47.5, 55.])
            self.assertEqual(right.get_ylabel(), "Load (units)")
            handles = left._tramastat_grouped["handles"]
            self.assertIs(handles["A"].patches[0].axes, left)
            self.assertIs(handles["D"].patches[0].axes, right)
            self.assertEqual(handles["D"].patches[0].get_y(), 6.)
            error = handles["D"]._tramastat_grouped_series["errorbar"]
            self.assertEqual(error.lines[2][0].get_segments()[0][:, 1].tolist(), [13., 15.])

    def test_right_only_series_preserve_saved_left_axis_and_hidden_caption(self):
        with TemporaryDirectory() as scratch:
            file = Path(scratch) / "right-only.pzf"
            for left_visible in (False, True):
                with self.subTest(left_visible=left_visible):
                    write_binary_fixture(file, recent_binary=True, sides=(2, 2, 2, 2), left_visible=left_visible,
                                         right_caption=(b"Stored caption", False))
                    sheet = Dataset(load_tables(file, restore_legacy=True)["Visits"])
                    (method, options), = sheet.analyses
                    self.assertEqual(options.get(SHOW_UNUSED_LEFT_AXIS, False), left_visible)
                    self.assertEqual(options["Right title"], "Stored caption")
                    self.assertIs(options[SHOW_RIGHT_TITLE], False)
                    result = analyse(method, sheet.frame(), options)
                    apply_style(result.figure, sheet.graph_styles[0])
                    left, right = result.figure.axes
                    self.assertEqual(left.yaxis.get_visible(), left_visible)
                    self.assertEqual(left.get_ylim(), (0., 1.))
                    self.assertEqual(right.get_ylabel(), "")

    def test_recent_split_stack_remains_an_editable_graph_after_reopening(self):
        with TemporaryDirectory() as scratch:
            file = Path(scratch) / "split-stack.pzf"
            write_binary_fixture(file, recent_binary=True, sides=(1, 2, 2, 2))
            frame = load_tables(file, restore_legacy=True)["Visits"]
            self.assertEqual(frame.shape, (2, 9))
            sheet = Dataset(frame)
            (method, options), = sheet.analyses
            self.assertEqual(options[SERIES_PLACEMENT], dict.fromkeys("BD", STACK_BY_AXIS))
            self.assertEqual(project_document({"Visits": sheet})["version"], GROUPED_AXIS_STACK_VERSION)
            saved = Path(scratch) / "split-stack.alab"
            save_project(saved, {"Visits": sheet})
            reopened = load_project(saved)["Visits"]
            self.assertEqual(reopened.analyses, sheet.analyses)
            bars = analyse(method, reopened.frame(), options).figure.axes[0]._tramastat_grouped["handles"]
            self.assertEqual([p.get_y() for p in bars["B"].patches], [0., 0.])
            self.assertEqual([p.get_y() for p in bars["D"].patches], [3., 7.])

    def test_compact_stack_with_an_empty_series_cell_uses_the_saved_centers(self):
        with TemporaryDirectory() as scratch:
            file = Path(scratch) / "compact.pzf"
            write_binary_fixture(file, recent_binary=True, compact_stack=True, empty_group=True)
            sheet = Dataset(load_tables(file, restore_legacy=True)["Visits"])
            (method, options), = sheet.analyses
            axes = analyse(method, sheet.frame(), options).figure.axes[0]
            self.assertEqual(list(axes.get_xlim()), [0., 3.])
            for name, handle in axes._tramastat_grouped["handles"].items():
                centers = [p.get_x() + p.get_width() / 2 for p in handle.patches]
                self.assertEqual(centers, [2.] if name == "B" else [1., 2.])

    def test_recent_scene_with_a_conflicting_dataset_keeps_the_worksheet(self):
        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "replicates.pzf"
            for invalid in ("wrong_detail", "reversed_links"):
                with self.subTest(invalid=invalid):
                    write_binary_fixture(path, recent_binary=True, **{invalid: True})
                    restored = load_tables(path, restore_legacy=True)["Visits"]
                    self.assertEqual(restored.shape, (2, 9))
                    self.assertEqual(Dataset(restored).analyses, [])
                    self.assertIn("Unavailable imported graph previews (1)", restored.attrs["import_warnings"][0])

    def test_cleared_cells_remain_empty_and_a_contradictory_graph_stays_unavailable(self):
        with TemporaryDirectory() as scratch:
            binary = Path(scratch) / "inconsistent.pzf"
            write_binary_fixture(binary, wrong_detail=True, missing=True)
            frame = load_tables(binary, restore_legacy=True)["Visits"]
            self.assertTrue(frame["A [2]"].isna().iloc[1])
            self.assertEqual(Dataset(frame).analyses, [])
            self.assertIn("Unavailable imported graph previews (1)", frame.attrs["import_warnings"][0])

    def test_corrupt_text_index_does_not_import_mislabelled_rows(self):
        with TemporaryDirectory() as scratch:
            binary = Path(scratch) / "inconsistent-index.pzf"
            write_binary_fixture(binary, damaged_index=True)
            with self.assertRaisesRegex(ValueError, "no supported populated tables"):
                load_tables(binary, restore_legacy=True)
