import os
import unittest

import pandas as pd
from PySide6.QtWidgets import QApplication, QDialog

from analisi.category_graphs import AS_GRAPH, BARS, GROUPED_GRAPH, LOWER_INTERVAL, SERIES_INTERVAL_DIRECTION, category_graph
from analisi.graph_legend import LEGEND_OPTIONS_KEY, collect_legend_entries
from analisi.presentation import apply_style
from analisi.grouped_summaries import SERIES_SUMMARY
from analisi.i18n import active_language, set_language
from trama_qt.graph_format import GraphFormatDialog
from trama_qt.legend import LegendEditor
from trama_qt.result_tabs import result_cells, result_labels

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class GroupedIntervalDirectionDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def dialog(self, interval, *, options_extra=None, style=None):
        frame = pd.DataFrame({"Visit": ["First", "Second"], "A [1]": [1., 2.], "A [2]": [2., 7.],
                              "B [1]": [3., 4.], "B [2]": [4., 6.]})
        options = {"Variables": list(frame.columns[1:]), "Row titles": "Visit", "Graph style": BARS, "Interval": interval}
        options.update(options_extra or {})
        result = category_graph(frame, options, grouped=True)
        if style:
            apply_style(result.figure, style)
        dialog = GraphFormatDialog(None, result.figure.axes[0], style or {}, grouped={"frame": frame, "options": options})
        self.addCleanup(dialog.deleteLater)
        self.addCleanup(dialog.close)
        return dialog, options

    def test_editing_one_series_preserves_the_other_and_previews_without_commit(self):
        self.addCleanup(set_language, active_language())
        set_language("it")
        dialog, options = self.dialog("SEM")
        direction = dialog.grouped_interval
        dialog.selector.setCurrentIndex(1)
        self.assertTrue(direction.isEnabled())
        direction.set(LOWER_INTERVAL)
        self.assertEqual(direction.currentText(), "Solo inferiore")
        dialog.selector.setCurrentIndex(0)
        self.assertEqual(direction.value(), AS_GRAPH)
        self.assertTrue(dialog.preview())
        self.assertNotIn(SERIES_INTERVAL_DIRECTION, options)
        dialog.accept()
        self.assertEqual(QDialog.result(dialog), QDialog.DialogCode.Accepted)
        self.assertEqual(dialog.grouped_update[SERIES_INTERVAL_DIRECTION], {"B": LOWER_INTERVAL})

    def test_without_intervals_the_control_explains_how_to_enable_it(self):
        self.addCleanup(set_language, active_language())
        set_language("en")
        dialog, _ = self.dialog("None")
        self.assertFalse(dialog.grouped_interval.isEnabled())
        self.assertIn("Set the interval type", dialog.grouped_interval.toolTip())

    def test_hide_only_one_interval_and_keep_its_format_when_switching_series(self):
        dialog, _ = self.dialog("SEM")
        box = dialog.series_fields["interval_visible"]
        width = dialog.series_fields["interval_width"]
        dialog.selector.setCurrentIndex(1)
        width.setText("2.5")
        box.setChecked(False)
        dialog.selector.setCurrentIndex(0)
        self.assertTrue(box.isChecked())
        dialog.selector.setCurrentIndex(1)
        self.assertFalse(box.isChecked())
        self.assertFalse(width.isEnabled())
        self.assertFalse(dialog.grouped_interval.isEnabled())
        self.assertTrue(dialog.preview())
        axes = dialog.preview_canvas.figure.axes[0]
        handles = axes._tramastat_grouped["handles"]
        for name in ("A", "B"):
            bars = handles[name]
            self.assertTrue(bars.patches[0].get_visible())
            _, caps, stems = bars._tramastat_grouped_series["errorbar"].lines
            self.assertTrue(all(artist.get_visible() == (name == "A") for artist in (*caps, *stems)))
        box.setChecked(True)
        self.assertEqual(width.text(), "2.5")
        self.assertTrue(width.isEnabled())
        self.assertTrue(dialog.preview())
        self.assertNotIn("interval_visible", dialog.read_style()["series"]["grouped:1:B"])
        box.setChecked(False)
        dialog.accept()
        self.assertEqual(dialog.result["series"], {"grouped:1:B": {"interval_width": 2.5, "interval_visible": False}})

    def test_hide_legend_entries_independently_of_their_bars_and_intervals(self):
        dialog, _ = self.dialog("SEM")
        entry = dialog.series_fields["legend_entry_visible"]
        for index, expected in ((1, ["A"]), (0, []), (1, ["B"])):
            dialog.selector.setCurrentIndex(index)
            entry.click()
            self.assertTrue(dialog.preview())
            axes = dialog.preview_canvas.figure.axes[0]
            legend = axes.get_legend()
            self.assertEqual([text.get_text() for text in legend.get_texts()] if legend else [], expected)
            for handle in axes._tramastat_grouped["handles"].values():
                self.assertTrue(all(bar.get_visible() for bar in handle.patches))
                stems = handle._tramastat_grouped_series["errorbar"].lines[2]
                self.assertTrue(all(stem.get_visible() for stem in stems))
        dialog.accept()
        self.assertEqual(dialog.result["series"], {"grouped:1:A": {"legend_entry_visible": False}})

    def test_restore_one_column_title_then_uncheck_or_cancel(self):
        style = {"series": {"grouped:1:B": {"label": "Series caption", "color": "red"}},
                 LEGEND_OPTIONS_KEY: {"labels": {"grouped:1:B": "Alias B", "grouped:1:A": "Alias A"}, "reverse": True}}
        dialog, _ = self.dialog("SEM", options_extra={"Series side": {"B": "Right"}}, style=style)
        dialog.selector.setCurrentIndex(1)
        restore = dialog.grouped_labels
        self.assertTrue(restore.isEnabled())
        restore.click()
        self.assertTrue(dialog.preview())
        labels = lambda: [t.get_text() for t in dialog.preview_canvas.figure.axes[0].get_legend().get_texts()]
        self.assertEqual(labels(), ["B", "Alias A"])
        dialog.selector.setCurrentIndex(0)
        self.assertFalse(restore.isChecked())
        dialog.selector.setCurrentIndex(1)
        self.assertTrue(restore.isChecked())
        restore.click()
        self.assertEqual(labels(), ["Alias B", "Alias A"])
        restore.click()
        draft = dialog.read_style()
        self.assertEqual(draft["series"]["grouped:1:B"], {"color": "red"})
        self.assertEqual(draft[LEGEND_OPTIONS_KEY], {"labels": {"grouped:1:A": "Alias A"}, "reverse": True})
        dialog.reject()
        self.assertEqual(dialog.style, style)
        self.assertEqual([t.get_text() for t in dialog.axes.get_legend().get_texts()], ["Alias B", "Alias A"])

    def test_legend_editor_edits_and_clears_the_right_series_by_name(self):
        hidden = {"grouped:1:A": {"legend_entry_visible": False}}
        options = {"reverse": True, "labels": {"grouped:1:A": "Hidden A", "grouped:1:B": "Alias B"}}
        graph, _ = self.dialog("SEM", options_extra={"Series side": {"B": "Right"}},
                               style={"series": hidden, LEGEND_OPTIONS_KEY: options})
        figure = graph.axes.figure
        key = collect_legend_entries(figure)[0].key
        self.assertNotEqual(key, "grouped:1:B")
        for legacy in (False, True):
            with self.subTest(legacy=legacy):
                initial = {**options, "labels": dict(options["labels"])}
                if legacy:
                    initial["labels"][key] = "Legacy B"
                apply_style(figure, {"series": hidden, LEGEND_OPTIONS_KEY: initial})
                editor = LegendEditor(graph, figure, initial, entry=key)
                self.addCleanup(editor.deleteLater)
                field = editor.labels[key]
                self.assertEqual(field.text(), "Legacy B" if legacy else "Alias B")
                field.setText("Renamed B")
                self.assertEqual(editor.read_options()["labels"], {"grouped:1:A": "Hidden A", "grouped:1:B": "Renamed B"})
                field.clear()
                editor.accept()
                self.assertEqual(editor.result, {"reverse": True, "labels": {"grouped:1:A": "Hidden A"}})
                apply_style(figure, {LEGEND_OPTIONS_KEY: editor.result})
                self.assertEqual([text.get_text() for text in graph.axes.get_legend().get_texts()], ["B", "Hidden A"])

    def test_restore_saved_positional_alias_after_showing_hidden_right_axis_entry(self):
        options = {"Series side": {"B": "Right"}}
        graph, _ = self.dialog("SEM", options_extra=options)
        key = collect_legend_entries(graph.axes.figure)[1].key
        style = {"series": {"grouped:1:B": {"legend_entry_visible": False}},
                 LEGEND_OPTIONS_KEY: {"labels": {key: "Alias B"}}}
        dialog, _ = self.dialog("SEM", options_extra=options, style=style)
        dialog.selector.setCurrentIndex(1)
        self.assertFalse(dialog.grouped_labels.isEnabled())
        dialog.series_fields["legend_entry_visible"].click()
        dialog.grouped_labels.click()
        dialog.accept()
        self.assertNotIn(LEGEND_OPTIONS_KEY, dialog.result)
        self.assertNotIn("series", dialog.result)

    def test_summary_enables_intervals_for_one_series_and_saves_only_on_accept(self):
        self.addCleanup(set_language, active_language())
        set_language("it")
        dialog, options = self.dialog("None")
        self.assertEqual(dialog.grouped_summary.accessibleName(), "Statistica della serie")
        dialog.grouped_summary.set("Median and 95% CI")
        self.assertTrue(dialog.grouped_interval.isEnabled())
        dialog.grouped_interval.set(LOWER_INTERVAL)
        dialog.selector.setCurrentIndex(1)
        self.assertEqual(dialog.grouped_summary.value(), AS_GRAPH)
        self.assertFalse(dialog.grouped_interval.isEnabled())
        self.assertTrue(dialog.preview())
        self.assertNotIn(SERIES_SUMMARY, options)
        dialog.accept()
        self.assertEqual(QDialog.result(dialog), QDialog.DialogCode.Accepted)
        self.assertEqual(dialog.grouped_update[SERIES_SUMMARY], {"A": "Median and 95% CI"})
        self.assertEqual(dialog.grouped_update[SERIES_INTERVAL_DIRECTION], {"A": LOWER_INTERVAL})
        frame = dialog.grouped_result.tables["Graph data"]
        title, headers = result_labels(GROUPED_GRAPH, "Graph data", frame)
        self.assertEqual(title, "Dati del grafico")
        self.assertEqual(headers["Actual confidence (%)"], "Confidenza effettiva (%)")
        view = result_cells(GROUPED_GRAPH, "Graph data", frame)
        self.assertEqual(view.loc[0, "Center"], "Mediana")
        self.assertEqual(frame.loc[0, "Center"], "Median")
        self.assertEqual(view.loc[0, "Estimate"], frame.loc[0, "Estimate"])
