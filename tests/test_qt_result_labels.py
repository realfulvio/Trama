import unittest

import pandas as pd

try:
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtWidgets import QApplication
except ImportError:
    QApplication = None

from analisi.distribution_graphs import BOX_VIOLIN, SEPARATE, VIOLIN
from analisi.i18n import active_language, set_language


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class ResultLabelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["result-labels", "-platform", "offscreen"])

    def test_ecdf_band_labels_keep_canonical_export_columns(self):
        from analisi import ecdf_graph as ecdf
        from trama_qt.result_tabs import result_labels

        self.addCleanup(set_language, active_language())
        frame = pd.DataFrame(columns=ecdf.BANDS_COLUMNS)
        for language, expected_title, expected_header in (
            ("it", "Bande di confidenza simultanee", "Semiampiezza (ε)"),
            ("en", ecdf.BANDS_SHEET, ecdf.EPSILON_COL),
        ):
            set_language(language)
            title, headers = result_labels(ecdf.METHOD, ecdf.BANDS_SHEET, frame)
            self.assertEqual(title, expected_title)
            self.assertEqual(headers[ecdf.EPSILON_COL], expected_header)
            self.assertEqual(tuple(frame.columns), ecdf.BANDS_COLUMNS)

    def test_linked_kmeans_plot_sheets_have_bilingual_titles(self):
        from analisi import kmeans_options as k, kmeans_reports as reports
        from trama_qt.result_tabs import result_labels

        self.addCleanup(set_language, active_language())
        for language, assignments, points in (("en", reports.ASSIGNMENTS_TABLE, "Plot values"),
                                               ("it", "Assegnazioni per ogni k", "Valori del grafico")):
            set_language(language)
            self.assertEqual(result_labels(k.SELECTION, reports.ASSIGNMENTS_TABLE), (assignments, {}))
            self.assertEqual(result_labels(reports.PARTITION_GRAPH, "Plot values"), (points, {}))

    def test_italian_distribution_labels_preserve_frame_and_copy_headers(self):
        from trama_qt.project import compute
        from trama_qt.window import MainWindow

        self.addCleanup(set_language, active_language())
        set_language("it")
        window = MainWindow()
        self.addCleanup(self.close_window, window)
        title, = window.project.add_tables({"Dati": pd.DataFrame({"Group": [1, 2, 3, 5], "Value": [5, 6, 8, 9]})})
        recipe = window.project.candidate(title, BOX_VIOLIN, {
            "Input": SEPARATE, "Variables": ["Group", "Value"], "Style": VIOLIN, "Overlay observations": True,
        })
        result = compute(recipe, window.project.input_frame(recipe))
        window.project.add_result(recipe, result)
        window.show_sheet("result", 0)
        tabs = window.result_tabs
        self.assertEqual([tabs.tabText(i) for i in range(tabs.count())],
                         ["Riepilogo dei gruppi", "Osservazioni nel grafico", "Densità del violino", "Impostazioni"])
        view = tabs.widget(0)
        model = view.model()
        self.assertIs(model.frame, result.tables["Group summary"])
        self.assertEqual(model.headerData(1, Qt.Orientation.Horizontal), "Gruppo")
        self.assertEqual(model.data(model.index(0, 1)), "Group")
        view.selectAll()
        view.copy()
        self.assertIn("Row\tGroup\tN\tMedian", self.app.clipboard().text())

    def test_linear_regression_display_and_copy_use_the_same_unmodified_report(self):
        from trama_qt.project import compute
        from trama_qt.window import MainWindow

        self.addCleanup(set_language, active_language())
        set_language("it")
        window = MainWindow()
        self.addCleanup(self.close_window, window)
        title, = window.project.add_tables({"Dati": pd.DataFrame({"Slope": [1., 2., 3.], "Intercept": [20., 14., 16.]})})
        options = {"X": "Slope", "Y": "Intercept", "Residual diagnostics": True,
                   "Band": "Prediction (new observation)", "Confidence level (%)": 92.5,
                   "Curve X minimum": 0, "Curve X maximum": 4, "Curve points": 5,
                   "Y confidence interval at X": True, "X value": 8.}
        run = window.project.candidate(title, "Linear regression", options)
        result = compute(run, window.project.input_frame(run))
        window.project.add_result(run, result)
        for language in ("it", "en"):
            with self.subTest(language=language):
                set_language(language)
                window.show_sheet("result", 0)
                tabs = window.result_tabs
                widgets = dict(zip(result.tables, (tabs.widget(i) for i in range(tabs.count()))))
                view = widgets["Regression"]
                model = view.model()
                it = language == "it"
                self.assertIs(model.frame, result.tables["Regression"])
                self.assertEqual(model.headerData(1, Qt.Orientation.Horizontal), "Valore" if it else "Value")
                self.assertEqual(model.display_text(1, 0), "Pendenza" if it else "Slope")
                self.assertEqual(model.display_text(2, 0), "Intercetta" if it else "Intercept")
                self.assertEqual(model.display_text(1, 1), "-2")
                rows = result.tables["Regression"].index
                self.assertEqual(model.display_text(rows.get_loc("X-intercept"), 0),
                                 "Intersezione con l’asse X" if it else "X-intercept")
                self.assertEqual(model.display_text(rows.get_loc("Reciprocal slope"), 0),
                                 "Reciproco della pendenza" if it else "Reciprocal slope")
                view.selectAll()
                view.copy()
                self.assertIn("Slope\t-2\n", self.app.clipboard().text())
                residuals = widgets["Residuals"].model()
                self.assertEqual(residuals.headerData(1, Qt.Orientation.Horizontal), "Riga di origine" if it else "Source row")
                curve = widgets["Curve coordinates"].model()
                self.assertEqual(curve.display_text(0, 3), "Sì" if it else "True")
                band = widgets["Pointwise prediction band"].model()
                self.assertIn("92.5%", band.display_text(0, 5))
                self.assertIn("alle coordinate della curva" if it else "the curve coordinates", band.display_text(0, 5))
                estimates = widgets["Linear estimates"].model()
                self.assertIn("Estrapolazione" if it else "Extrapolation", estimates.display_text(0, 9))
                self.assertEqual(run.options["X"], "Slope")
                self.assertEqual(run.options["Y"], "Intercept")

    def test_hierarchy_reports_and_saved_import_notes_follow_interface_language(self):
        from PySide6.QtWidgets import QLabel
        from analisi.legacy_recipes import restore_recipe
        from tests.test_legacy_hierarchical_recipes import fixture
        from trama_qt.project import compute
        from trama_qt.result_tabs import result_labels
        from trama_qt.window import MainWindow

        self.addCleanup(set_language, active_language())
        set_language("it")
        window = MainWindow()
        self.addCleanup(self.close_window, window)
        sheet, parameters, sources = fixture()
        source, method, options = restore_recipe(sheet, parameters, sources)
        title, = window.project.add_tables({"Misure": sources[source]})
        run = window.project.candidate(title, method, options)
        result = compute(run, window.project.input_frame(run))
        window.project.add_result(run, result)
        window.show_sheet("result", 0)
        tabs = window.result_tabs
        names = list(result.tables)
        self.assertEqual(tabs.tabText(names.index("Scaled data")), "Dati trasformati")
        self.assertEqual(tabs.tabText(names.index("Column Merges")), "Fusioni per le colonne")
        self.assertIn("Scaled data", result.tables)
        self.assertIn("Ricalcola direzioni", window.page.findChild(QLabel, "pageSubtitle").text())

        set_language("en")
        self.assertEqual(result_labels(method, "Column Merges")[0], "Column Merges")
        self.assertEqual(result_labels(method, "Row leaf order")[0], "Row leaf order")

    def test_generated_index_heading_is_translated_without_changing_copy_or_named_indices(self):
        from trama_qt.sheet import FrameView

        self.addCleanup(set_language, active_language())
        set_language("it")
        frame = pd.DataFrame({"Row": [12.]})
        view = FrameView(frame)
        self.addCleanup(view.deleteLater)
        model = view.model()
        heading = Qt.Orientation.Horizontal
        self.assertEqual(model.headerData(0, heading), "Riga")
        self.assertEqual(model.headerData(1, heading), "Row")
        self.assertEqual(model.plain_header(0), "Row")
        view.selectAll()
        view.copy()
        self.assertTrue(self.app.clipboard().text().startswith("Row\tRow\n"))

        named = FrameView(frame.rename_axis("Row"))
        self.addCleanup(named.deleteLater)
        self.assertEqual(named.model().headerData(0, heading), "Row")
        set_language("en")
        self.assertEqual(model.headerData(0, heading), "Row")

    def test_other_methods_and_unknown_result_names_stay_literal(self):
        from trama_qt.result_tabs import result_labels

        self.addCleanup(set_language, active_language())
        set_language("it")
        self.assertEqual(result_labels("Imported table", "Group summary"), ("Group summary", {}))
        self.assertEqual(result_labels("Descriptive statistics", "Summary"), ("Riepilogo", {}))
        self.assertEqual(result_labels("Linear regression", "Residuals"), ("Residui", {}))
        set_language("en")
        self.assertEqual(result_labels("Linear regression", "Residuals"), ("Residuals", {}))

    def close_window(self, window):
        for session in window.sessions:
            session.project.dirty = False
        window.close()
        window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
