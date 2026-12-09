"""The Qt dialog saves only the options of the selected clustering algorithm."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pandas as pd

from analisi import kmeans_options as km, kmeans_reports
from analisi.analysis_chain import result_frame
from analisi.i18n import active_language, set_language
from analisi.workbench import analyse

try:
    from PySide6.QtWidgets import QApplication
except ImportError:
    QApplication = None


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class QtKmeansOptionsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["trama-kmeans-test", "-platform", "offscreen"])

    def setUp(self):
        self.addCleanup(set_language, active_language())
        set_language("it")
        self.frame = pd.DataFrame({"Signal": [0., 1., 2., 3., 4., 6.]})

    def dialog(self, method, options):
        from trama_qt.analysis_dialog import AnalysisDialog
        dialog = AnalysisDialog(None, self.frame, current=(method, options), only=method)
        dialog.show()
        self.app.processEvents()
        self.addCleanup(dialog.deleteLater)
        self.addCleanup(dialog.reject)
        return dialog

    def test_assignment_plot_accepts_one_variable_and_reports_an_unavailable_count(self):
        from trama_qt.analysis_dialog import AnalysisDialog

        source = analyse(km.SELECTION, self.frame, {
            "Variables": ["Signal"], "Maximum k": 2, "Seed": 7, "Criterion": "Silhouette",
            kmeans_reports.ASSIGNMENTS: True,
        })
        linked = result_frame(source, kmeans_reports.ASSIGNMENTS_TABLE)
        method = kmeans_reports.PARTITION_GRAPH
        dialog = AnalysisDialog(None, linked, only=method)
        self.addCleanup(dialog.deleteLater)
        self.assertEqual(dialog.method, method)
        self.assertEqual(dialog.controls["Y"][1].currentText(), "Gruppo")
        self.assertEqual(dialog.options(), {"Number of clusters": 2, "X": "Signal", "Y": None})
        dialog.accept()
        self.assertIsNotNone(dialog.result)
        graph = analyse(method, linked, dialog.result[1])
        self.assertEqual(graph.figure.axes[0].get_ylabel(), "Gruppo")
        stale = AnalysisDialog(None, linked, current=(method, {**dialog.result[1], "Number of clusters": 3}))
        self.addCleanup(stale.deleteLater)
        stale.accept()
        self.assertIsNone(stale.result)
        self.assertEqual(stale.error_field, "Number of clusters")

    def test_linked_assignment_plot_requests_its_source_table_only_on_confirmation(self):
        for language, caption in (("en", "Add linked assignment plot"),
                                  ("it", "Aggiungi il grafico collegato delle assegnazioni")):
            with self.subTest(language=language):
                set_language(language)
                dialog = self.dialog(km.SELECTION, {"Variables": ["Signal"], "Maximum k": 3})
                box = dialog.add_kmeans_assignment_plot
                self.assertEqual(box.text(), caption)
                self.assertFalse(box.isChecked())
                self.assertNotIn(kmeans_reports.ADD_PARTITION_GRAPH, dialog.options())
                box.setChecked(True)
                self.assertTrue(dialog.options()[kmeans_reports.ASSIGNMENTS])
                self.assertTrue(dialog.options()[kmeans_reports.ADD_PARTITION_GRAPH])
                box.setChecked(False)
                self.assertFalse(dialog.options().get(kmeans_reports.ASSIGNMENTS, False))
                self.assertNotIn(kmeans_reports.ADD_PARTITION_GRAPH, dialog.options())

    def test_evaluation_plots_share_a_page_and_defaults_apply_only_to_new_recipes(self):
        from analisi.i18n import load_preferences, save_preferences
        from trama_qt.analysis_dialog import AnalysisDialog
        with TemporaryDirectory() as root:
            path = Path(root) / "preferences.json"
            save_preferences(path, language="it")
            with patch("trama_qt.analysis_dialog.config_path", return_value=path):
                dialog = self.dialog(km.SELECTION, {"Variables": ["Signal"], "Maximum k": 3})
                plots = [dialog.controls[field][1] for field in km.PLOTS]
                self.assertEqual([box.text() for box in plots],
                                 ["Grafico a gomito", "Grafico della silhouette", "Grafico Gap"])
                self.assertTrue(dialog.focus_field(km.GAP_PLOT))
                self.assertEqual(dialog.tabs.tabText(dialog.tabs.currentIndex()), "Grafici")
                self.assertTrue(all(box.isVisible() for box in plots))
                plots[2].setChecked(True)
                dialog.remember_kmeans_plots.setChecked(True)
                dialog.accept()
                self.assertTrue(dialog.result[1][km.GAP_PLOT])
                self.assertEqual(load_preferences(path),
                                 {"language": "it", "kmeans_evaluation_plots": [km.GAP_PLOT]})
                new = AnalysisDialog(None, self.frame, only=km.SELECTION)
                self.addCleanup(new.deleteLater)
                self.assertTrue(new.controls[km.GAP_PLOT][1].isChecked())
                new.controls[km.GAP_PLOT][1].setChecked(False)
                new.remember_kmeans_plots.setChecked(True)
                new.reject()
                self.assertEqual(load_preferences(path)["kmeans_evaluation_plots"], [km.GAP_PLOT])
                old = self.dialog(km.SELECTION, {"Variables": ["Signal"]})
                self.assertFalse(any(old.controls[field][1].isChecked() for field in km.PLOTS))

    def test_output_choices_and_precision_are_defaults_only_for_the_same_new_analysis(self):
        from analisi import result_display
        from analisi.i18n import load_preferences
        from trama_qt.analysis_dialog import AnalysisDialog

        with TemporaryDirectory() as root:
            path = Path(root) / "settings.json"
            with patch("trama_qt.analysis_dialog.config_path", return_value=path):
                dialog = self.dialog(km.SELECTION, {"Variables": ["Signal"], "Maximum k": 3})
                first = [kmeans_reports.DETAILS, kmeans_reports.DISTANCES, kmeans_reports.CENTROIDS,
                         kmeans_reports.SCALED]
                form = dialog.rows[first[0]][2]
                positions = [form.getWidgetPosition(dialog.controls[name][1])[0] for name in first]
                self.assertEqual(positions, sorted(positions))
                for key in first:
                    self.assertTrue(dialog.controls[key][1].text())
                dialog.controls[kmeans_reports.CENTROIDS][1].setChecked(True)
                dialog.controls[result_display.DIGITS][1].setText("6")
                dialog.remember_kmeans_output.setChecked(True)
                dialog.remember_kmeans_plots.setChecked(True)
                dialog.accept()
                self.assertIsNotNone(dialog.result)
                self.assertTrue(load_preferences(path)["kmeans_selection_output"][kmeans_reports.CENTROIDS])
                for method, expected in ((km.SELECTION, True), (km.CLUSTERING, False)):
                    new = AnalysisDialog(None, self.frame, only=method)
                    self.addCleanup(new.deleteLater)
                    self.assertEqual(new.controls[kmeans_reports.CENTROIDS][1].isChecked(), expected)
                    self.assertEqual(new.controls[result_display.DIGITS][1].text(), "6" if expected else "0")
                    new.controls[result_display.DIGITS][1].setText("1")
                    new.remember_kmeans_output.setChecked(True)
                    new.reject()
                self.assertEqual(load_preferences(path)["kmeans_selection_output"][result_display.DIGITS], 6)
                reopened = self.dialog(km.SELECTION, {"Variables": ["Signal"]})
                self.assertFalse(reopened.controls[kmeans_reports.CENTROIDS][1].isChecked())
                self.assertEqual(reopened.controls[result_display.DIGITS][1].text(), "0")

    def test_automatic_seed_is_generated_once_and_can_be_replayed_as_a_fixed_trial(self):
        from trama_qt.analysis_dialog import AnalysisDialog
        from analisi.data import Dataset, load_project, save_project

        for method in km.METHODS:
            with self.subTest(method=method), patch("trama_qt.kmeans_seed.randbelow", return_value=53272) as draw:
                dialog = AnalysisDialog(None, self.frame, only=method)
                self.addCleanup(dialog.deleteLater)
                field = dialog.controls["Seed"][1]
                self.assertTrue(field.automatic.isChecked())
                self.assertIn("53273", field.automatic.text())
                self.assertFalse(field.number.isEnabled())
                if method == km.SELECTION:
                    dialog.controls["Maximum k"][1].setText("3")
                auto = dialog.options()
                self.assertEqual((auto[km.SEED_MODE], auto["Seed"]), (km.AUTO_SEED, 53273))
                field.fixed.click()
                fixed = dialog.options()
                self.assertEqual((fixed[km.SEED_MODE], fixed["Seed"]), (km.FIXED_SEED, 53273))
                repeated = analyse(method, self.frame, fixed).tables
                for key, table in analyse(method, self.frame, auto).tables.items():
                    pd.testing.assert_frame_equal(table, repeated[key])
                field.number.setText("71")
                field.automatic.click()
                self.assertEqual(dialog.options()["Seed"], 53273)
                field.fixed.click()
                self.assertEqual(dialog.options()["Seed"], 71)
                with TemporaryDirectory() as tmp:
                    path = Path(tmp) / "seed.alab"
                    save_project(path, {"Data": Dataset(self.frame, analyses=[(method, auto)])})
                    reopened = self.dialog(*load_project(path)["Data"].analyses[0])
                    self.assertTrue(reopened.controls["Seed"][1].automatic.isChecked())
                    self.assertEqual(reopened.options()["Seed"], 53273)
                draw.assert_called_once()

    def test_repeated_trial_requires_positive_seed_and_preserves_old_zero(self):
        from trama_qt.analysis_dialog import AnalysisDialog

        dialog = AnalysisDialog(None, self.frame, only=km.CLUSTERING)
        self.addCleanup(dialog.deleteLater)
        field = dialog.controls["Seed"][1]
        field.fixed.click()
        for value in ("0", "-1", "1.5", ""):
            field.number.setText(value)
            dialog.accept()
            self.assertIsNone(dialog.result)
            self.assertIn("intero positivo", dialog.banner.text())
        old = self.dialog(km.CLUSTERING, {"Seed": 0, "Variables": ["Signal"]})
        self.assertTrue(old.controls["Seed"][1].fixed.isChecked())
        self.assertEqual(old.options()["Seed"], 0)

    def test_reuse_fitting_options_on_new_sheets_without_copying_rows_or_variables(self):
        from analisi.i18n import load_preferences
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt import kmeans_preferences

        with TemporaryDirectory() as root:
            path = Path(root) / "settings.json"
            with patch("trama_qt.analysis_dialog.config_path", return_value=path):
                saved = {"Variables": ["Signal"], "Clusters": 3, "Seed": 71, km.SCALE: km.CENTERED,
                         km.ALGORITHM: km.MACQUEEN, km.INITIALIZATION: km.FARTHEST_START,
                         km.MACQUEEN_ITERATIONS: 21, km.INITIAL_ROWS: "1, 3, 5"}
                source = self.dialog(km.CLUSTERING, saved)
                source.remember_kmeans_fit.setChecked(True)
                source.accept()
                self.assertIsNotNone(source.result)
                defaults = load_preferences(path)[source.kmeans_fit_key]
                self.assertNotIn(km.INITIAL_ROWS, defaults)
                self.assertNotIn("Variables", defaults)
                self.assertNotIn(km.MAX_ITERATIONS, defaults)
                other = AnalysisDialog(None, self.frame.rename(columns={"Signal": "Other"}), only=km.CLUSTERING)
                self.addCleanup(other.deleteLater)
                options = other.options()
                for key in ["Clusters", "Seed", km.SCALE, km.ALGORITHM, km.INITIALIZATION, km.MACQUEEN_ITERATIONS]:
                    self.assertEqual(options[key], saved[key])
                self.assertEqual(options["Variables"], ["Other"])
                self.assertFalse(options.get(km.INITIAL_ROWS))
                self.assertEqual(options[km.SEED_MODE], km.FIXED_SEED)
                self.assertEqual(kmeans_preferences.reusable({"Variables": ["wrong"], "Clusters": False,
                                 km.ALGORITHM: ["bad"]}, {"Clusters": 2, km.ALGORITHM: km.ALGORITHMS}), {})
                reopened = self.dialog(km.CLUSTERING, {"Variables": ["Signal"], "Seed": 8})
                self.assertEqual(reopened.options()["Clusters"], 2)
                self.assertEqual(reopened.options()["Seed"], 8)
                scan = AnalysisDialog(None, self.frame, only=km.SELECTION)
                self.addCleanup(scan.deleteLater)
                self.assertEqual(scan.options()[km.SEED_MODE], km.AUTO_SEED)

    def test_auto_seed_preference_draws_a_fresh_trial_and_saves_all_tabs_together(self):
        from analisi.i18n import load_preferences, save_preferences
        from trama_qt.analysis_dialog import AnalysisDialog

        with TemporaryDirectory() as root:
            path = Path(root) / "prefs.json"
            with patch("trama_qt.analysis_dialog.config_path", return_value=path):
                dialog = self.dialog(km.SELECTION, {"Variables": ["Signal"], "Maximum k": 3,
                                     "Seed": 53273, km.SEED_MODE: km.AUTO_SEED, km.WSS_PLOT: True})
                for box in (dialog.remember_kmeans_fit, dialog.remember_kmeans_output, dialog.remember_kmeans_plots):
                    box.setChecked(True)
                dialog.controls["Minimum k"][1].setText("4")
                dialog.accept()
                self.assertIsNone(dialog.result)
                self.assertFalse(path.exists())
                self.assertIn("minimo", dialog.banner.text())
                dialog.controls["Minimum k"][1].setText("1")
                with patch("trama_qt.analysis_dialog.save_preferences", side_effect=OSError("read-only")):
                    dialog.accept()
                self.assertIsNone(dialog.result)
                self.assertEqual(dialog.tabs.tabText(dialog.tabs.currentIndex()), "Opzioni")
                self.assertFalse(path.exists())
                with patch("trama_qt.analysis_dialog.save_preferences", wraps=save_preferences) as write:
                    dialog.accept()
                    write.assert_called_once()
                defaults = load_preferences(path)
                self.assertEqual(defaults[dialog.kmeans_fit_key][km.SEED_MODE], km.AUTO_SEED)
                self.assertNotIn("Seed", defaults[dialog.kmeans_fit_key])
                self.assertEqual(defaults["kmeans_evaluation_plots"], [km.WSS_PLOT])
                with patch("trama_qt.kmeans_seed.randbelow", return_value=80):
                    other = AnalysisDialog(None, self.frame, only=km.SELECTION)
                self.addCleanup(other.deleteLater)
                self.assertEqual(other.options()["Seed"], 81)
                self.assertEqual(other.options()["Maximum k"], 3)
                other.controls["Maximum k"][1].setText("4")
                other.remember_kmeans_fit.setChecked(True)
                other.reject()
                self.assertEqual(load_preferences(path), defaults)

    def test_graph_examples_toggle_their_own_native_checkbox(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        from trama_qt.kmeans_plot_choice import PlotExample
        for lang, labels in (("en", ["Data", "Options", "Output", "Graphs"]),
                             ("it", ["Dati", "Opzioni", "Risultati", "Grafici"])):
            with self.subTest(lang=lang):
                set_language(lang)
                dialog = self.dialog(km.SELECTION, {})
                self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())], labels)
                dialog.focus_field(km.GAP_PLOT)
                self.app.processEvents()
                examples = dialog.tabs.currentWidget().findChildren(PlotExample)
                self.assertEqual(len(examples), 3)
                for example in examples:
                    self.assertFalse(example.checkbox.isChecked())
                    QTest.mouseClick(example, Qt.MouseButton.LeftButton)
                    self.assertTrue(example.checkbox.isChecked())
                    self.assertFalse(example.grab().isNull())

    def test_failed_graph_preference_save_can_be_retried_without_changing_the_recipe(self):
        set_language("en")
        dialog = self.dialog(km.SELECTION, {"Variables": ["Signal"], "Maximum k": 3,
                                            km.SILHOUETTE_PLOT: True})
        dialog.remember_kmeans_plots.setChecked(True)
        with patch("trama_qt.analysis_dialog.save_preferences", side_effect=PermissionError("read-only")):
            dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertTrue(dialog.banner.isVisible())
        self.assertIn("read-only", dialog.banner.text())
        self.assertEqual(dialog.tabs.tabText(dialog.tabs.currentIndex()), "Graphs")
        dialog.remember_kmeans_plots.setChecked(False)
        dialog.accept()
        self.assertTrue(dialog.result[1][km.SILHOUETTE_PLOT])

    def test_angular_distances_are_selectable_and_keep_recipe_values(self):
        for distance, label in (("Cosine", "Coseno"), ("Pearson correlation", "Correlazione di Pearson")):
            for method in (km.CLUSTERING, km.SELECTION):
                with self.subTest(distance=distance, method=method):
                    dialog = self.dialog(method, {"K-means distance": distance})
                    box = dialog.controls["K-means distance"][1]
                    self.assertEqual(box.currentData(), distance)
                    self.assertEqual(box.currentText(), label)
                    self.assertEqual(dialog.options()["K-means distance"], distance)

    def test_fitting_choices_are_visible_and_keyboard_changes_the_saved_metric(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest

        dialog = self.dialog(km.SELECTION, {km.DISTANCE: km.EUCLIDEAN})
        self.assertTrue(dialog.focus_field(km.DISTANCE))
        self.app.processEvents()
        metric = dialog.controls[km.DISTANCE][1]
        buttons = {value: metric.group.button(metric.findData(value)) for value in km.DISTANCES}
        self.assertTrue(all(button.isVisible() for button in buttons.values()))
        self.assertEqual(buttons[km.EUCLIDEAN].y(), buttons[km.PEARSON].y())
        self.assertEqual(buttons[km.MANHATTAN].y(), buttons[km.COSINE].y())
        self.assertGreater(buttons[km.PEARSON].x(), buttons[km.EUCLIDEAN].x())
        self.assertGreater(buttons[km.MANHATTAN].y(), buttons[km.EUCLIDEAN].y())
        self.assertIs(dialog.focusWidget(), buttons[km.EUCLIDEAN])
        QTest.keyClick(buttons[km.EUCLIDEAN], Qt.Key.Key_Right)
        self.assertEqual(dialog.options()[km.DISTANCE], km.PEARSON)
        self.assertEqual(sum(button.isChecked() for button in buttons.values()), 1)
        dlg2 = self.dialog(km.SELECTION, dialog.options())
        restored = dlg2.controls[km.DISTANCE][1]
        self.assertEqual(restored.currentText(), "Correlazione di Pearson")

    def test_distance_is_visible_and_saved_in_both_kmeans_dialogs(self):
        for method in (km.CLUSTERING, km.SELECTION):
            with self.subTest(method=method):
                dialog = self.dialog(method, {"K-means distance": "Manhattan"})
                box = dialog.controls["K-means distance"][1]
                self.assertEqual(dialog.rows["K-means distance"][0].text(), "Distanza k-means")
                self.assertFalse(box.isHidden())
                self.assertEqual(box.currentData(), "Manhattan")
                self.assertEqual(dialog.options()["K-means distance"], "Manhattan")
                self.assertTrue(box.toolTip())
        dialog = self.dialog(km.SELECTION, {})
        self.assertEqual(dialog.options()["K-means distance"], "Euclidean")

    def test_only_active_iterations_are_saved_and_drafts_survive_switches(self):
        dialog = self.dialog(km.SELECTION, {km.ALGORITHM: km.HARTIGAN, km.MAX_ITERATIONS: 31})
        algorithm = dialog.controls[km.ALGORITHM][1]
        hartigan = dialog.controls[km.MAX_ITERATIONS][1]
        macqueen = dialog.controls[km.MACQUEEN_ITERATIONS][1]
        hartigan.setText("draft")
        algorithm.setCurrentIndex(algorithm.findData(km.MACQUEEN))
        self.assertTrue(hartigan.isHidden())
        self.assertFalse(macqueen.isHidden())
        self.assertEqual(dialog.options()[km.MACQUEEN_ITERATIONS], km.DEFAULT_ITERATIONS)
        self.assertNotIn(km.MAX_ITERATIONS, dialog.options())
        self.assertNotIn(km.INITIAL_ROWS, dialog.options())
        algorithm.setCurrentIndex(algorithm.findData(km.HARTIGAN))
        self.assertEqual(hartigan.text(), "draft")
        algorithm.setCurrentIndex(algorithm.findData(km.LLOYD))
        self.assertTrue(hartigan.isHidden())
        self.assertTrue(macqueen.isHidden())
        self.assertNotIn(km.MACQUEEN_ITERATIONS, dialog.options())

    def test_manual_scan_keeps_the_range_and_shows_gap_settings_only_when_used(self):
        dialog = self.dialog(km.SELECTION, {"Criterion": "Compare without recommendation",
                                            "Minimum k": 2, "Maximum k": 4, "Gap simulations": 17,
                                            km.GAP_REFERENCE: km.GAP_PRINCIPAL_AXES})
        criterion = dialog.controls["Criterion"][1]
        self.assertFalse(dialog.recommend_kmeans.isChecked())
        self.assertFalse(criterion.isEnabled())
        self.assertIn("Gap simulations", dialog.hidden)
        self.assertIn(km.GAP_REFERENCE, dialog.hidden)
        self.assertIn("Krzanowski–Lai scaling", dialog.hidden)
        self.assertEqual(dialog.options()["Gap simulations"], 17)
        self.assertEqual(dialog.options()[km.GAP_REFERENCE], km.GAP_PRINCIPAL_AXES)
        dialog.controls[km.GAP_PLOT][1].setChecked(True)
        self.assertNotIn("Gap simulations", dialog.hidden)
        self.assertNotIn(km.GAP_REFERENCE, dialog.hidden)
        options = dialog.options()
        self.assertEqual(options["Criterion"], "Compare without recommendation")
        self.assertEqual([options["Minimum k"], options["Maximum k"]], [2, 4])

    def test_switching_recommendation_retains_the_chosen_criterion_and_range(self):
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtTest import QTest
        for language in ("it", "en"):
            with self.subTest(language=language):
                set_language(language)
                dialog = self.dialog(km.SELECTION, {"Criterion": "Elbow", "Minimum k": 2, "Maximum k": 4})
                dialog.resize(780, 500)
                dialog.focus_field("Minimum k")
                self.app.processEvents()
                first, last = (dialog.controls[key][1] for key in ("Minimum k", "Maximum k"))
                left, right = (widget.mapTo(dialog, QPoint(0, 0)) for widget in (first, last))
                self.assertEqual(left.y(), right.y())
                self.assertLess(left.x() + first.width(), right.x())
                self.assertIs(dialog.rows["Maximum k"][0].buddy(), last)
                toggle, criterion = dialog.recommend_kmeans, dialog.controls["Criterion"][1]
                self.assertTrue(toggle.isChecked())
                toggle.setFocus()
                QTest.keyClick(toggle, Qt.Key.Key_Space)
                self.assertFalse(criterion.isEnabled())
                self.assertEqual(dialog.options()["Criterion"], km.MANUAL_COMPARISON)
                QTest.keyClick(toggle, Qt.Key.Key_Space)
                self.assertTrue(criterion.isEnabled())
                self.assertEqual(dialog.options()["Criterion"], "Elbow")
                self.assertEqual([dialog.options()[key] for key in ("Minimum k", "Maximum k")], [2, 4])

    def test_farthest_start_is_editable_in_macqueen_and_forgy_lloyd(self):
        for algorithm in (km.MACQUEEN, km.FORGY_LLOYD):
            with self.subTest(algorithm=algorithm):
                dialog = self.dialog(km.SELECTION, {km.ALGORITHM: algorithm})
                control = dialog.controls[km.INITIALIZATION][1]
                self.assertFalse(control.isHidden())
                self.assertEqual(dialog.options()[km.INITIALIZATION], km.KMEANS_PLUS_PLUS)
                control.setCurrentIndex(control.findData(km.FARTHEST_START))
                self.assertEqual(control.currentText(), "Centri più distanti (con seme)")
                self.assertEqual(dialog.options()[km.INITIALIZATION], km.FARTHEST_START)

    def test_uncentered_gap_geometry_is_visible_in_the_imported_recipe(self):
        dialog = self.dialog(km.SELECTION, {"Criterion": "Consensus (17 indices)", "Gap simulations": 100,
                                            km.ALGORITHM: km.HARTIGAN, km.INITIALIZATION: km.FARTHEST_START,
                                            km.GAP_REFERENCE: km.GAP_UNCENTERED_AXES})
        geometry = dialog.controls[km.GAP_REFERENCE][1]
        self.assertFalse(geometry.isHidden())
        self.assertEqual(geometry.currentText(), "Componenti senza centratura")
        self.assertEqual(dialog.options()[km.GAP_REFERENCE], km.GAP_UNCENTERED_AXES)
        self.assertEqual(dialog.options()["Gap simulations"], 100)

    def test_saved_initialization_is_visible_and_saves_the_canonical_value(self):
        dialog = self.dialog(km.SELECTION, {km.ALGORITHM: km.HARTIGAN,
                                          km.INITIALIZATION: km.KMEANS_PLUS_PLUS})
        algorithm = dialog.controls[km.ALGORITHM][1]
        initialization = dialog.controls[km.INITIALIZATION][1]
        self.assertEqual(dialog.rows[km.INITIALIZATION][0].text(), "Inizializzazione k-means")
        self.assertEqual(initialization.currentData(), km.KMEANS_PLUS_PLUS)
        self.assertFalse(initialization.isHidden())
        algorithm.setCurrentIndex(algorithm.findData(km.MACQUEEN))
        self.assertFalse(initialization.isHidden())
        self.assertEqual(dialog.options()[km.INITIALIZATION], km.KMEANS_PLUS_PLUS)
        best = initialization.findData(km.BEST_OF_TEN)
        self.assertFalse(initialization.model().item(best).isEnabled())
        algorithm.setCurrentIndex(algorithm.findData(km.HARTIGAN))
        self.assertEqual(dialog.options()[km.INITIALIZATION], km.KMEANS_PLUS_PLUS)

    def test_seeded_farthest_start_survives_confirming_the_imported_recipe(self):
        from tests.test_kmeans_archive import initial_centroids_fixture
        from trama_qt.project import Project

        with TemporaryDirectory() as root:
            path = Path(root) / "centers.prism"
            initial_centroids_fixture(path)
            project = Project()
            project.load(path)
        run, = (run for run in project.runs if run.method == km.SELECTION)
        self.frame = project.input_frame(run)
        dialog = self.dialog(run.method, run.options)
        initialization = dialog.controls[km.INITIALIZATION][1]
        self.assertEqual(initialization.currentText(), "Centri più distanti (con seme)")
        dialog.accept()
        self.assertIsNotNone(dialog.result)
        self.assertEqual(dialog.result[1][km.INITIALIZATION], "Farthest-first (seeded)")

    def test_initial_centroid_report_is_localized_without_renaming_result_keys(self):
        from trama_qt.models import FrameModel
        from trama_qt.result_tabs import result_cells, result_labels

        title, headers = result_labels(km.SELECTION, "Initial centroids")
        self.assertEqual(title, "Centri iniziali")
        self.assertEqual(headers["Initial center"], "Centro iniziale")
        info = pd.DataFrame({"Value": [178, "Saved for maximum k"]}, index=["N", "Initial centroids"])
        model = FrameModel(result_cells(km.SELECTION, "Selection", info))
        self.assertEqual(model.display_text(1, 0), "Centri iniziali")
        self.assertEqual(model.display_text(1, 1), "Salvati per il k massimo")
        self.assertEqual(info.at["Initial centroids", "Value"], "Saved for maximum k")

    def test_imported_kmeans_subtitle_follows_the_result_source_and_language(self):
        from PySide6.QtWidgets import QLabel
        from tests.test_kmeans_archive import initial_centroids_fixture
        from trama_qt.result_tabs import result_cells, result_labels
        from trama_qt.window import MainWindow

        window = MainWindow()
        self.addCleanup(window.deleteLater)
        self.addCleanup(window.close)
        with TemporaryDirectory() as root:
            path = Path(root) / "centers.prism"
            initial_centroids_fixture(path)
            window.project.load(path)
        window.project.dirty = False
        index, = [index for index, run in enumerate(window.project.runs) if run.method == km.SELECTION]
        run = window.project.runs[index]
        frame = window.project.input_frame(run)
        original_note = run.notes
        self.assertIn("Uses the saved K-means partitions", original_note)

        def subtitle():
            page = window._run_page("result", index)
            self.addCleanup(page.deleteLater)
            return page.findChild(QLabel, "pageSubtitle").text()

        self.assertEqual(subtitle(), "Impostazioni K-means importate.")
        run.result = analyse(run.method, frame, run.options)
        self.assertEqual(subtitle(), "Partizioni K-means ripristinate dal progetto importato.")
        selection = run.result.tables["Selection"]
        self.assertEqual(result_labels(km.SELECTION, "Selection")[0], "Selezione")
        localized = result_cells(km.SELECTION, "Selection", selection)
        self.assertEqual(localized.at["Provenienza del risultato", "Value"], "Partizioni salvate")
        self.assertEqual(selection.at["Result source", "Value"], "Saved partitions")
        set_language("en")
        self.assertEqual(subtitle(), "K-means partitions restored from the imported project.")
        set_language("it")
        changed = frame.copy()
        changed.iloc[-1, 0] += 0.5
        run.result = analyse(run.method, changed, run.options)
        self.assertEqual(subtitle(), "Risultati K-means ricalcolati in Trama con le impostazioni correnti.")
        self.assertEqual(run.notes, original_note)

    def test_gap_report_labels_show_dispersion_even_when_the_metric_is_not_euclidean(self):
        from trama_qt.result_tabs import result_labels

        title, headers = result_labels(km.SELECTION, "Gap statistics")
        self.assertEqual(title, "Statistiche Gap")
        self.assertEqual(headers["Log WSS observed"], "Log della dispersione osservata")

    def test_fit_diagnostics_is_optional_and_has_italian_result_labels(self):
        from trama_qt.result_tabs import result_labels

        key = kmeans_reports.FIT_DIAGNOSTICS
        dialog = self.dialog(km.SELECTION, {})
        self.assertEqual(dialog.rows[key][0].text(), "Mostra il resoconto delle iterazioni k-means")
        self.assertFalse(dialog.options().get(key, False))
        dialog.controls[key][1].setChecked(True)
        self.assertIs(dialog.options()[key], True)
        caption, headers = result_labels(km.SELECTION, kmeans_reports.FIT_DIAGNOSTICS_TABLE)
        self.assertEqual(caption, "Iterazioni k-means")
        self.assertEqual(headers["Iterations"], "Iterazioni")

    def test_metric_plot_requires_a_linked_scan_and_reports_missing_gap_on_its_field(self):
        from trama_qt.analysis_dialog import AnalysisDialog

        ordinary = AnalysisDialog(None, self.frame)
        self.addCleanup(ordinary.deleteLater)
        self.assertFalse(ordinary._offered(kmeans_reports.MODEL_GRAPH))
        scan = analyse(km.SELECTION, self.frame, {"Variables": ["Signal"], "Seed": 42, "Maximum k": 3,
                                                 "Criterion": "Silhouette"})
        self.frame = result_frame(scan, "Selection")
        dialog = self.dialog(kmeans_reports.MODEL_GRAPH, {kmeans_reports.METRIC: "Gap"})
        self.assertTrue(dialog._offered(kmeans_reports.MODEL_GRAPH))
        metric = dialog.controls[kmeans_reports.METRIC][1]
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertIs(dialog.focusWidget(), metric)
        self.assertIn("non fornisce questa metrica", dialog.banner.text())
        metric.setCurrentIndex(metric.findData("Silhouette"))
        dialog.accept()
        self.assertEqual(dialog.result, (kmeans_reports.MODEL_GRAPH, {kmeans_reports.METRIC: "Silhouette"}))

    def test_forgy_lloyd_preserves_its_iteration_limit_in_the_italian_dialog(self):
        dialog = self.dialog(km.SELECTION, {km.ALGORITHM: km.FORGY_LLOYD, km.LLOYD_ITERATIONS: 12})
        iterations = dialog.controls[km.LLOYD_ITERATIONS][1]
        self.assertFalse(iterations.isHidden())
        self.assertEqual(dialog.rows[km.LLOYD_ITERATIONS][0].text(), "Limite di iterazioni Lloyd")
        self.assertEqual(dialog.rows[km.ALGORITHM][0].text(), "Algoritmo k-means")
        self.assertEqual(dialog.rows[km.SCALE][0].text(), "Scala delle colonne")
        self.assertEqual(dialog.rows[km.GAP_REFERENCE][0].text(), "Geometria del riferimento Gap")
        iterations.setText("0")
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertIs(dialog.focusWidget(), iterations)
        iterations.setText("12")
        dialog.accept()
        _, options = dialog.result
        self.assertEqual(options[km.ALGORITHM], km.FORGY_LLOYD)
        self.assertEqual(options[km.LLOYD_ITERATIONS], 12)
        self.assertNotIn(km.MAX_ITERATIONS, options)

    def test_invalid_initial_rows_focus_in_place_and_corrected_fit_is_canonical(self):
        dialog = self.dialog(km.CLUSTERING, {km.ALGORITHM: km.MACQUEEN, "Standardize": False,
                                           km.INITIAL_ROWS: "1, 1", km.MACQUEEN_ITERATIONS: 0})
        iterations = dialog.controls[km.MACQUEEN_ITERATIONS][1]
        initial = dialog.controls[km.INITIAL_ROWS][1]
        self.assertEqual(dialog.rows[km.MACQUEEN_ITERATIONS][0].text(), "Limite di iterazioni MacQueen")
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertIs(dialog.focusWidget(), iterations)
        iterations.setText("10")
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertIs(dialog.focusWidget(), initial)
        self.assertIn("virgole", dialog.banner.text())
        initial.setText("1, 2")
        dialog.accept()
        method, request = dialog.result
        self.assertEqual(request[km.ALGORITHM], "MacQueen")
        self.assertEqual(request[km.MACQUEEN_ITERATIONS], 10)
        self.assertEqual(request[km.SCALE], km.UNSCALED)
        self.assertEqual(analyse(method, self.frame, request).tables["Assignments"]["Cluster"].tolist(),
                         [1, 1, 1, 2, 2, 2])

    def test_confirming_legacy_project_preserves_fit_and_scan_without_scale_fields(self):
        from analisi.data import Dataset, load_project, save_project

        self.frame = self.frame.assign(Other=[20., 0., 22., 1., 24., 2.])
        recipes = [
            (km.CLUSTERING, {"Variables": ["Other", "Signal"], "Seed": 42, "Clusters": 2}),
            (km.SELECTION, {"Variables": ["Other", "Signal"], "Seed": 42, "Minimum k": 1,
                            "Maximum k": 3, "Criterion": "Silhouette", "Gap simulations": 20}),
        ]
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "legacy.alab"
            save_project(path, {"Data": Dataset(self.frame, analyses=recipes)})
            sheet = load_project(path)["Data"]
            for method, saved in sheet.analyses:
                with self.subTest(method=method):
                    reference = analyse(method, sheet.raw, saved).tables
                    dialog = self.dialog(method, saved)
                    dialog.accept()
                    self.assertIsNotNone(dialog.result)
                    confirmed = dialog.result[1]
                    actual = analyse(method, sheet.raw, confirmed).tables
                    table = "Centers (fitting scale)" if method == km.CLUSTERING else "Model metrics"
                    pd.testing.assert_frame_equal(actual[table], reference[table], check_exact=True)
                    self.assertEqual(confirmed[km.SCALE], km.UNSCALED)
                    self.assertEqual(confirmed["Variables"], saved["Variables"])

    def test_new_kmeans_analyses_open_with_standardization(self):
        for method in km.METHODS:
            with self.subTest(method=method):
                self.assertEqual(self.dialog(method, {}).controls[km.SCALE][1].currentData(), km.STANDARDIZED)

    def test_centering_control_restores_old_recipes_and_exposes_scaled_report(self):
        dialog = self.dialog(km.CLUSTERING, {"Standardize": False, kmeans_reports.SCALED: True})
        scale = dialog.controls[km.SCALE][1]
        scaled = dialog.controls[kmeans_reports.SCALED][1]
        self.assertEqual(scale.currentData(), km.UNSCALED)
        self.assertTrue(scaled.isHidden())
        self.assertNotIn(kmeans_reports.SCALED, dialog.options())
        scale.setCurrentIndex(scale.findData(km.CENTERED))
        self.assertEqual(scale.currentText(), "Centrati")
        self.assertFalse(scaled.isHidden())
        self.assertTrue(dialog.options()[kmeans_reports.SCALED])
        self.assertEqual(dialog.options()[km.SCALE], km.CENTERED)
