"""Interactive Qt legend editor: faithful samples, search, isolated preview and safe apply."""
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
from unittest.mock import patch
import unittest

import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.lines import Line2D

try:
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
except ImportError:
    QApplication = None

from analisi.graph_legend import LEGEND_OPTIONS_KEY, apply_legend_options, collect_legend_entries

from trama_qt.project import compute
from trama_qt.window import MainWindow
from analisi.i18n import active_language, set_language
from analisi.xy_series import XY_METHOD
from trama_qt import theme


def scene(n=6):
    figure = Figure(figsize=(7, 4), dpi=110)
    FigureCanvasAgg(figure)
    axes = figure.subplots()
    for index in range(n):
        names = ("Dose", "Dose", "Bianco", "Dose alta", "Caffè", "R&D $5")
        axes.plot([0, 1, 2], [index, index + 1, index + 0.3],
                  label=names[index] if index < 6 else f"Serie {index + 1}",
                  color="C" + str(index % 10), marker=("o", "s", "^")[index % 3],
                  linestyle=("-", "--")[index % 2])
    axes.legend(title="Origine")
    figure.canvas.draw()
    return figure


def figure_state(figure):
    state = []
    for scope, axes, legend in ((f"axes:{i}:main", ax, ax.get_legend())
                                for i, ax in enumerate(figure.axes)):
        if legend is None:
            continue
        frame = legend.get_frame()
        state.append({
            "scope": scope,
            "title": legend.get_title().get_text(),
            "title_math": bool(legend.get_title().get_parse_math()),
            "texts": [(text.get_text(), bool(text.get_parse_math())) for text in legend.get_texts()],
            "ncols": int(legend._ncols),
            "frameon": bool(legend.get_frame_on()),
            "facecolor": tuple(frame.get_facecolor()),
            "edgecolor": tuple(frame.get_edgecolor()),
            "alpha": frame.get_alpha(),
            "linewidth": float(frame.get_linewidth()),
            "handles": [
                (type(handle).__name__,
                 tuple(handle.get_color()) if isinstance(handle, Line2D) else None,
                 getattr(handle, "get_linestyle", lambda: None)(),
                 getattr(handle, "get_marker", lambda: None)())
                for handle in legend.legend_handles
            ],
        })
    for index, legend in enumerate(figure.legends):
        state.append({"scope": f"figure:{index}", "title": legend.get_title().get_text(),
                      "texts": [text.get_text() for text in legend.get_texts()]})
    canvas = FigureCanvasAgg(Figure())
    figure.set_canvas(canvas)
    figure.canvas.draw()
    stream = BytesIO()
    figure.savefig(stream, format="png", dpi=figure.dpi, facecolor=figure.get_facecolor())
    return {"properties": state, "render": sha256(stream.getvalue()).hexdigest()}


@unittest.skipIf(QApplication is None, "PySide6 required")
class LegendEditorInteractiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["trama-qt-legend-editor"])
        theme.load_fonts()
        theme.apply(cls.app, dark=False)

    def setUp(self):
        from trama_qt.legend import LegendEditor
        self.LegendEditor = LegendEditor
        self._language = active_language()
        set_language("it")
        self.addCleanup(set_language, self._language)
        self._dark = theme.STATE["dark"]
        self.addCleanup(theme.apply, self.app, dark=self._dark)
        theme.set_mode("light", self.app, remember=False)
        self.figure = scene()
        self.addCleanup(lambda: self.figure.clear())

    def open_editor(self, figure=None, options=None, **kwargs):
        editor = self.LegendEditor(None, figure or self.figure, options or {}, **kwargs)
        self.addCleanup(editor.deleteLater)
        editor.show()
        self.app.processEvents()
        return editor

    def visible_keys(self, editor):
        return [entry.key for entry in editor.entries if editor.rows[entry.key].isVisible()]

    def indices(self, editor, keys):
        order = {entry.key: index + 1 for index, entry in enumerate(editor.entries)}
        return [order[key] for key in keys]

    def test_search_is_normalized_counts_clears_and_keeps_edited_values(self):
        editor = self.open_editor()
        self.assertEqual([entry.label for entry in editor.entries],
                         ["Dose", "Dose", "Bianco", "Dose alta", "Caffè", "R&D $5"])
        editor.search.setText("dOsE")
        self.app.processEvents()
        self.assertEqual(self.indices(editor, self.visible_keys(editor)), [1, 2, 4])
        self.assertIn("3", editor.search_count.text())
        editor.clear_search.click()
        self.app.processEvents()
        self.assertEqual(len(self.visible_keys(editor)), 6)

        editor.search.setText("CAFFÈ")
        self.app.processEvents()
        self.assertEqual(self.indices(editor, self.visible_keys(editor)), [5])
        editor.search.setText("nessuna voce così")
        self.app.processEvents()
        self.assertEqual(self.visible_keys(editor), [])
        self.assertTrue(editor.no_matches.isVisible())
        self.assertTrue(editor.no_matches.text())

        editor.search.setText("")
        second = editor.entries[1]
        editor.labels[second.key].setText("Delta")
        editor.search.setText("Delta")
        self.app.processEvents()
        self.assertEqual(self.indices(editor, self.visible_keys(editor)), [2])
        self.assertEqual(editor.labels[second.key].text(), "Delta")
        editor.search.setText("dose (line:2)")
        self.app.processEvents()
        self.assertEqual(self.indices(editor, self.visible_keys(editor)), [2])
        self.assertEqual(editor.labels[second.key].text(), "Delta")

    def test_samples_follow_handles_and_distinguish_the_two_dose_series(self):
        editor = self.open_editor()
        images = {entry.key: editor.sample_images[entry.key] for entry in editor.entries}
        self.assertTrue(all(not image.isNull() for image in images.values()))
        first, second = (editor.entries[0].key, editor.entries[1].key)
        self.assertNotEqual(images[first], images[second])
        self.assertNotEqual(editor.handle_descriptions[first], editor.handle_descriptions[second])
        self.assertIn("line:C0:-:o", editor.handle_descriptions[first])
        self.assertIn("line:C1:--:s", editor.handle_descriptions[second])
        # A dark theme change re-renders or repaints without losing the samples.
        theme.set_mode("dark", self.app, remember=False)
        self.app.processEvents()
        self.assertTrue(all(not editor.sample_images[entry.key].isNull() for entry in editor.entries))
        theme.set_mode("light", self.app, remember=False)
        self.app.processEvents()

    def test_preview_is_isolated_updates_options_and_cancel_keeps_figure(self):
        before = figure_state(self.figure)
        editor = self.open_editor()
        self.app.processEvents()
        self.assertEqual(figure_state(self.figure), before, "opening the editor changed the live figure")
        editor.title.setText("Studio")
        editor.columns.setText("2")
        editor.reverse.setChecked(True)
        editor.labels[editor.entries[1].key].setText("Delta")
        editor.flush_preview()
        self.app.processEvents()
        self.assertEqual([editor.entries_index[key] for key in editor.preview_order], [6, 5, 4, 3, 2, 1])
        self.assertEqual(figure_state(self.figure), before, "preview changed the live figure")
        # Incomplete typing keeps the last valid preview and never opens a modal error.
        previous = deepcopy(editor.preview_state)
        editor.columns.setText("abc")
        editor.flush_preview()
        self.assertEqual(editor.preview_state, previous)
        self.assertFalse(editor.problem.isVisible())
        column = editor.fields["columns"] if hasattr(editor, "fields") else editor.columns
        editor.columns.setText("2")
        editor.flush_preview()
        self.assertIsNotNone(editor.preview_state)
        editor.reject()
        self.app.processEvents()
        self.assertEqual(editor.result, None)
        self.assertEqual(figure_state(self.figure), before, "cancel changed the live figure")
        self.assertTrue(self.figure.axes[0].get_legend().get_frame_on())

    def test_apply_once_and_read_back_drawn_legend(self):
        editor = self.open_editor()
        editor.title.setText("Studio")
        editor.columns.setText("2")
        editor.reverse.setChecked(True)
        editor.labels[editor.entries[1].key].setText("Delta")
        editor.accept()
        self.assertIsNotNone(editor.result, editor.problem.text())
        apply_legend_options(self.figure, editor.result)
        legend = self.figure.axes[0].get_legend()
        self.assertEqual(legend.get_title().get_text(), "Studio")
        self.assertEqual(int(legend._ncols), 2)
        self.assertEqual([text.get_text() for text in legend.get_texts()],
                         ["R&D $5", "Caffè", "Dose alta", "Bianco", "Delta", "Dose"])
        first, second = collect_legend_entries(self.figure)[:2]
        self.assertEqual((first.key, second.key), ("line:1:Dose", "line:2:Dose"))

    def test_hidden_invalid_field_is_revealed_on_apply(self):
        editor = self.open_editor()
        second = editor.entries[1]
        editor.labels[second.key].setText("_non valido")
        editor.search.setText("Bianco")
        self.app.processEvents()
        self.assertFalse(editor.rows[second.key].isVisible())
        editor.accept()
        self.assertIsNone(editor.result)
        self.assertTrue(editor.rows[second.key].isVisible())
        self.assertTrue(editor.labels[second.key].isVisible())
        self.assertTrue(editor.problem.isVisible())
        self.assertEqual(editor.search.text(), "")

    def test_empty_figure_and_non_native_figure_explicit(self):
        empty = Figure(figsize=(5, 4), dpi=100)
        FigureCanvasAgg(empty)
        empty.subplots()
        editor = self.open_editor(empty)
        self.assertEqual(editor.entries, [])
        self.assertIn("nessuna legenda", editor.preview_message.lower())
        self.assertTrue(editor.read_options() == {})
        editor.reject()
        from PIL import Image
        from analisi.workbench import _preview_figure
        raster = _preview_figure(Image.new("RGBA", (32, 32), (255, 255, 255, 255)))
        editor = self.open_editor(raster, {})
        self.assertTrue(editor.non_native)
        self.assertFalse(editor.apply_button.isEnabled())
        with self.assertRaises(ValueError):
            editor.read_options()
        editor.reject()

    def test_multiple_legends_are_previewed_and_edited_separately(self):
        figure = Figure(figsize=(7, 3), dpi=100)
        FigureCanvasAgg(figure)
        first_axes, second_axes = figure.subplots(1, 2)
        for axes, title, colour in ((first_axes, "Prima", "C0"), (second_axes, "Seconda", "C1")):
            axes.plot([0, 1], [0, 1], label="Serie", color=colour)
            axes.legend(title=title)
        figure.canvas.draw()
        before = figure_state(figure)
        editor = self.open_editor(figure)
        self.assertEqual(len(editor.entries), 2)
        self.assertEqual(len({entry.display_name for entry in editor.entries}), 2)
        self.assertEqual(len(editor.preview.legends), 2)
        self.assertTrue(all(caption for caption, _image in editor.preview.legends))
        self.assertEqual(len(editor.preview_by_scope), 2)
        self.assertEqual(self.indices(editor, self.visible_keys(editor)), [1, 2])
        editor.search.setText("serie")
        self.app.processEvents()
        self.assertEqual(self.indices(editor, self.visible_keys(editor)), [1, 2])
        editor.clear_search.click()
        editor.title.setText("Comune")
        editor.columns.setText("2")
        editor.frame.set("shown")
        editor.colors["facecolor"].setText("#112233")
        editor.colors["edgecolor"].setText("#445566")
        editor.width.setText("2.5")
        editor.alpha.setText("0.4")
        editor.labels[editor.entries[0].key].setText("Solo prima")
        editor.flush_preview()
        self.app.processEvents()
        self.assertEqual(editor.preview_state["options"]["title"], "Comune")
        self.assertEqual(editor.preview_state["options"]["columns"], 2)
        self.assertEqual(figure_state(figure), before, "live preview changed the source figure")
        editor.accept()
        self.assertIsNotNone(editor.result, editor.problem_message)
        apply_legend_options(figure, editor.result)
        for axes, title in ((first_axes, "Prima"), (second_axes, "Seconda")):
            legend = axes.get_legend()
            self.assertEqual(legend.get_title().get_text(), "Comune")
            self.assertEqual(int(legend._ncols), 2)
            self.assertTrue(legend.get_frame_on())
            self.assertAlmostEqual(legend.get_frame().get_alpha(), 0.4)
            self.assertAlmostEqual(legend.get_frame().get_linewidth(), 2.5)
        self.assertEqual(first_axes.get_legend().get_texts()[0].get_text(), "Solo prima")
        self.assertEqual(second_axes.get_legend().get_texts()[0].get_text(), "Serie")

    def test_bar_and_line_samples_keep_style_and_transparency(self):
        figure = Figure(figsize=(5, 3), dpi=100)
        FigureCanvasAgg(figure)
        axes = figure.subplots()
        axes.bar([0], [2], color="red", alpha=0.2, label="Chiaro")
        axes.bar([1], [2], color="red", alpha=1.0, label="Pieno")
        axes.plot([0, 1], [0.5, 0.8], color="blue", linestyle=":", marker="o", label="Linea")
        axes.legend()
        figure.canvas.draw()
        editor = self.open_editor(figure)
        keys = {entry.label: entry.key for entry in editor.entries}
        descriptions = editor.handle_descriptions
        self.assertTrue(descriptions[keys["Chiaro"]].startswith("patch:"))
        self.assertIn("0.2", descriptions[keys["Chiaro"]])
        self.assertTrue(descriptions[keys["Pieno"]].startswith("patch:"))
        self.assertTrue(descriptions[keys["Linea"]].startswith("line:blue"))
        self.assertIn(":", descriptions[keys["Linea"]])
        self.assertNotEqual(editor.sample_images[keys["Chiaro"]], editor.sample_images[keys["Pieno"]])

        def minimum_green(key):
            image = editor.sample_images[key]
            values = []
            for y in range(image.height()):
                for x in range(image.width()):
                    colour = image.pixelColor(x, y)
                    if colour.alpha() > 200 and colour.red() > 200 and colour.green() < 250:
                        values.append(colour.green())
            return min(values) if values else 255

        self.assertGreater(minimum_green(keys["Chiaro"]), 150)
        self.assertLess(minimum_green(keys["Pieno"]), 60)

    def test_grouped_order_hidden_labels_and_reset_follow_engine_contract(self):
        legend = self.figure.axes[0].get_legend()
        legend._trama_grouped_names = ["a", "b", "c", "d", "e", "f"]
        initial = {
            "grouped_order": ["f", "e", "d", "c", "b", "a"],
            "labels": {"line:9:Nascosto": "Segreto"},
        }
        editor = self.open_editor(options=initial)
        self.assertEqual(editor.hidden_labels, {"line:9:Nascosto": "Segreto"})
        options = editor.read_options()
        self.assertEqual(options["grouped_order"], initial["grouped_order"])
        self.assertEqual(options["labels"], initial["labels"])
        editor.flush_preview()
        self.assertEqual([editor.entries_index[key] for key in editor.preview_order], [6, 5, 4, 3, 2, 1])
        editor.reset_fields()
        self.assertEqual(editor.read_options(), {})

    def test_literal_long_labels_spaces_and_invalid_values(self):
        editor = self.open_editor()
        second = editor.entries[1]
        literal = ("R&D $5 <x> & " + "è " * 100)[:160]
        field = editor.labels[second.key]
        field.setText(literal)
        editor.title.setText("Titolo $x$ & <b>")
        editor.flush_preview()
        self.assertIsNotNone(editor.preview_state)
        editor.accept()
        self.assertIsNotNone(editor.result, editor.problem_message)
        apply_legend_options(self.figure, editor.result)
        legend = self.figure.axes[0].get_legend()
        self.assertEqual(legend.get_texts()[1].get_text(), literal)
        self.assertFalse(legend.get_texts()[1].get_parse_math())
        self.assertEqual(legend.get_title().get_text(), "Titolo $x$ & <b>")
        self.assertFalse(legend.get_title().get_parse_math())
        spaced = self.open_editor()
        spaced.labels[spaced.entries[1].key].setText("  con spazi  ")
        spaced.accept()
        self.assertEqual(spaced.result["labels"]["line:2:Dose"], "  con spazi  ")

        before = figure_state(self.figure)
        broken = self.open_editor()
        broken.columns.setText("0")
        broken.accept()
        self.assertIsNone(broken.result)
        self.assertTrue(broken.problem.isVisible())
        self.assertIs(broken.focusWidget(), broken.columns)
        broken.columns.setText("2")
        broken.alpha.setText("nan")
        broken.accept()
        self.assertIsNone(broken.result)
        self.assertIs(broken.focusWidget(), broken.alpha)
        broken.alpha.setText("0.5")
        broken.colors["facecolor"].setText("not-a-colour")
        broken.accept()
        self.assertIsNone(broken.result)
        self.assertIs(broken.focusWidget(), broken.colors["facecolor"])
        broken.colors["facecolor"].setText("#112233")
        broken.labels[broken.entries[1].key].setText("_vietato")
        broken.accept()
        self.assertIsNone(broken.result)
        self.assertIs(broken.focusWidget(), broken.labels[broken.entries[1].key])
        self.assertEqual(figure_state(self.figure), before)

    def test_escape_and_close_reject_without_touching_figure(self):
        before = figure_state(self.figure)
        editor = self.open_editor()
        editor.title.setText("Da non applicare")
        editor.flush_preview()
        QTest.keyClick(editor, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertIsNone(editor.result)
        self.assertEqual(figure_state(self.figure), before)
        editor.close()
        self.app.processEvents()
        second = self.open_editor()
        second.title.setText("Ancora da non applicare")
        second.flush_preview()
        second.close()
        self.app.processEvents()
        self.assertIsNone(second.result)
        self.assertEqual(figure_state(self.figure), before)

    def test_project_apply_is_one_change_no_recalculation_and_undo_redo(self):
        window = MainWindow()
        self.addCleanup(self.close_window, window)
        project = window.project
        project.add_tables({"Prova": pd.DataFrame({"X": [0.0, 1.0, 2.0], "Dose": [1.0, 2.0, 3.0],
                                                   "Altra": [3.0, 2.0, 1.0]})})
        run = project.candidate("Prova", XY_METHOD, {"X": "X", "Y columns": ["Dose", "Altra"]})
        project.add_result(run, compute(run, project.input_frame(run)))
        window.show_sheet("graph", 0)
        window.show()
        self.app.processEvents()
        project.dirty = False
        original_options = deepcopy(run.options)
        original_state = figure_state(run.result.figure)
        history_before = len(project.history.changes)

        def cancel(dialog):
            dialog.show()
            self.app.processEvents()
            dialog.title.setText("Annulla")
            return self.LegendEditor.DialogCode.Rejected

        with patch.object(self.LegendEditor, "exec", cancel):
            window.format_legend()
        self.assertEqual(run.style, None)
        self.assertEqual(figure_state(run.result.figure), original_state)
        self.assertEqual(len(project.history.changes), history_before)
        self.assertFalse(project.dirty)

        counters = {"changes": 0, "refresh": 0}
        original_change = project.change_graph_style_option
        original_refresh = window.refresh_runs

        def change(*args, **kwargs):
            counters["changes"] += 1
            return original_change(*args, **kwargs)

        def refresh(*args, **kwargs):
            counters["refresh"] += 1
            return original_refresh(*args, **kwargs)

        project.change_graph_style_option = change
        window.refresh_runs = refresh

        def accept(dialog):
            dialog.show()
            self.app.processEvents()
            dialog.title.setText("Studio")
            dialog.columns.setText("2")
            dialog.reverse.setChecked(True)
            dialog.labels[dialog.entries[1].key].setText("Delta")
            dialog.flush_preview()
            dialog.accept()
            self.assertIsNotNone(dialog.result, dialog.problem_message)
            return self.LegendEditor.DialogCode.Accepted

        with patch.object(self.LegendEditor, "exec", accept):
            window.format_legend()
        self.app.processEvents()
        self.assertEqual(counters, {"changes": 1, "refresh": 0})
        self.assertEqual(run.options, original_options)
        self.assertEqual(run.style[LEGEND_OPTIONS_KEY]["title"], "Studio")
        def legend():
            return run.result.figure.axes[0].get_legend()

        self.assertEqual([text.get_text() for text in legend().get_texts()], ["Delta", "Dose"])
        self.assertEqual(legend().get_title().get_text(), "Studio")
        self.assertEqual(int(legend()._ncols), 2)
        self.assertEqual(len(project.history.changes), history_before + 1)
        window.actions["undo"].trigger()
        self.app.processEvents()
        self.assertEqual([text.get_text() for text in legend().get_texts()], ["Dose", "Altra"])
        window.actions["redo"].trigger()
        self.app.processEvents()
        self.assertEqual([text.get_text() for text in legend().get_texts()], ["Delta", "Dose"])

    def close_window(self, window):
        window.project.dirty = False
        window.close()
        window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def test_scene_with_120_entries_opens_searches_and_renders_preview(self):
        figure = scene(120)
        self.addCleanup(figure.clear)
        editor = self.open_editor(figure)
        self.assertEqual(len(editor.entries), 120)
        self.assertEqual(len(editor.sample_images), 120)
        editor.search.setText("Serie 12")
        self.app.processEvents()
        keys = self.visible_keys(editor)
        self.assertTrue(keys)
        self.assertTrue(all("Serie 12" in editor.labels[key].placeholderText() or "Serie 12" in editor.labels[key].text()
                            for key in keys))
        editor.clear_search.click()
        editor.title.setText("Molte serie")
        editor.columns.setText("2")
        editor.flush_preview()
        self.assertEqual(len(editor.preview_order), 120)
        self.assertIsNotNone(editor.preview_state)
        editor.reject()

    def test_unsupported_handle_uses_neutral_indicator_and_explanation(self):
        from analisi.graph_legend import collect_legend_entries
        collect_legend_entries(self.figure)
        snapshot = self.figure.axes[0].get_legend()._tramastat_legend_snapshot
        snapshot["entries"][1]["proxy"] = object()
        editor = self.open_editor()
        second = editor.entries[1].key
        self.assertIn(second, editor.unsupported_samples)
        self.assertFalse(editor.sample_images[second].isNull())
        self.assertTrue(editor.unsupported_hint.isVisible())
        self.assertIn("indicatore neutro", editor.unsupported_hint.text())
        self.assertIn("non disponibile", editor.sample_labels[second].toolTip())
        self.assertIsNotNone(editor.preview_state)
        editor.title.setText("Neutro")
        editor.flush_preview()
        self.assertIn("Neutro", editor.preview_state["options"]["title"])
        editor.reject()

    def test_responsive_layout_two_areas_then_stacked_below_fields(self):
        editor = self.open_editor()
        editor.resize(1080, 700)
        self.app.processEvents()
        self.assertTrue(editor._wide_layout)
        self.assertGreater(editor.preview_group.x(), editor.fields_scroll.x())
        self.assertEqual(editor.preview_group.y(), editor.fields_scroll.y())
        editor.resize(680, 650)
        self.app.processEvents()
        self.assertFalse(editor._wide_layout)
        self.assertGreater(editor.preview_group.y(), editor.fields_scroll.y())
        self.assertTrue(editor.fields_scroll.isVisible())
        self.assertTrue(editor.preview_group.isVisible())
        editor.reject()

    def test_new_texts_are_translated_in_english_and_italian(self):
        set_language("en")
        editor = self.open_editor()
        self.assertIn("Search", editor.search.placeholderText())
        self.assertEqual(editor.clear_search.text(), "Clear search")
        self.assertEqual(editor.preview_group.title(), "Legend preview")
        self.assertFalse(editor.clear_search.isEnabled())
        editor.search.setText("Dose")
        self.app.processEvents()
        self.assertTrue(editor.clear_search.isEnabled())
        editor.reject()
        set_language("it")
        editor = self.open_editor()
        self.assertIn("Cerca", editor.search.placeholderText())
        self.assertEqual(editor.clear_search.text(), "Cancella ricerca")
        self.assertEqual(editor.preview_group.title(), "Anteprima legenda")
        editor.reject()

    def test_moved_legend_position_is_preserved_after_apply(self):
        legend = self.figure.axes[0].get_legend()
        legend.set_bbox_to_anchor((0.12, 0.18, 0.55, 0.55), transform=self.figure.axes[0].transAxes)
        legend.set_loc("upper left")
        before_loc = legend._loc
        before_anchor = tuple(float(value) for value in legend.get_bbox_to_anchor()._bbox.bounds)
        editor = self.open_editor()
        editor.title.setText("Spostata")
        editor.accept()
        self.assertIsNotNone(editor.result, editor.problem_message)
        apply_legend_options(self.figure, editor.result)
        moved = self.figure.axes[0].get_legend()
        self.assertEqual(moved._loc, before_loc)
        self.assertEqual(tuple(float(value) for value in moved.get_bbox_to_anchor()._bbox.bounds), before_anchor)
        self.assertEqual(moved.get_title().get_text(), "Spostata")


if __name__ == "__main__":
    unittest.main()
