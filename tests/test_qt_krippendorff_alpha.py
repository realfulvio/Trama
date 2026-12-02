"""Krippendorff's alpha in the Qt window, offscreen: catalog entry, captions in both languages, the category order
editor (complete list, keyboard, Reverse, Automatic, hidden but saved), checks before the worker, live hints,
keyboard, 1024×768, the delivered project through the real window and its verifier, recalculation after an edit
and an exclusion, undo and redo, graph-only changes without a new bootstrap, exports at full precision and a
project round trip in the other language.

Skipped when PySide6 (or the Qt platform libraries) are not installed.
"""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

try:
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QDialog, QDialogButtonBox, QFileDialog, QPushButton
except ImportError:  # PySide6 missing, or libEGL/libGL missing on a headless machine.
    QApplication = None

import pandas as pd

from analisi import krippendorff_alpha as ka
from analisi.i18n import set_language

DATA = Path(__file__).resolve().parent / "data" / "krippendorff_alpha"
RATERS = ["V1", "V2", "V3", "V4"]


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


def frame(name="dati.csv"):
    return pd.read_csv(DATA / name)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class KrippendorffDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def tearDown(self):
        set_language("en")

    def dialog(self, data=None, current=None):
        from trama_qt.analysis_dialog import AnalysisDialog
        dialog = AnalysisDialog(None, frame() if data is None else data, current=current or (ka.METHOD, {}))
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        return dialog

    def listed(self, dialog, query):
        dialog.query.setText(query)
        return [dialog.methods.topLevelItem(group).child(row).data(0, Qt.ItemDataRole.UserRole)
                for group in range(dialog.methods.topLevelItemCount())
                for row in range(dialog.methods.topLevelItem(group).childCount())]

    def test_catalog_pages_captions_and_defaults(self):
        dialog = self.dialog()
        self.assertEqual(self.listed(dialog, "krippendorff"), [ka.METHOD])
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Ratings", "Interval and graph"])
        self.assertEqual(dialog.options(), {ka.SUBJECT: "id", ka.RATERS: RATERS, ka.METRIC: ka.NOMINAL,
                                            ka.PERIOD: 360, ka.ORDER: [], ka.INTERVAL: ka.NO_INTERVAL, ka.LEVEL: 95.0,
                                            ka.RESAMPLES: 1999, ka.SEED: 0, ka.SHOW_GRAPH: True})
        self.assertTrue({ka.ORDER, ka.LEVEL, ka.RESAMPLES, ka.SEED} <= dialog.hidden)
        set_language("it")
        dialog = self.dialog()
        self.assertEqual(dialog.heading.text(), "Affidabilità tra valutatori (alfa di Krippendorff)")
        self.assertEqual(self.listed(dialog, "alfa di krippendorff"), [ka.METHOD])
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Giudizi", "Intervallo e grafico"])
        self.assertEqual(dialog.rows[ka.METRIC][0].text(), "Metrica")
        self.assertEqual(dialog.controls[ka.METRIC][1].currentText(), "Nominale")

    def test_category_order_editor(self):
        dialog = self.dialog()
        metric = dialog.controls[ka.METRIC][1]
        metric.setCurrentIndex(metric.findData(ka.ORDINAL))
        order = dialog.controls[ka.ORDER][1]
        self.assertTrue(dialog.rows[ka.ORDER][0].isVisible())
        self.assertEqual((order.labels(), order.values()), (["1", "2", "4"], []))
        self.assertTrue(all(not button.autoDefault() for button in order.buttons.values()))
        order.list.setFocus()
        order.list.setCurrentRow(2)
        QTest.keyClick(order.list, Qt.Key.Key_Up, Qt.KeyboardModifier.AltModifier)
        self.assertEqual(dialog.options()[ka.ORDER], ["1", "4", "2"])
        order.automatic()
        self.assertEqual(dialog.options()[ka.ORDER], [])
        order.reverse()
        self.assertEqual(dialog.options()[ka.ORDER], ["4", "2", "1"])
        metric.setCurrentIndex(metric.findData(ka.NOMINAL))
        self.assertIn(ka.ORDER, dialog.hidden)
        self.assertEqual(dialog.options()[ka.ORDER], ["4", "2", "1"])  # hidden, still in the recipe
        saved = {ka.SUBJECT: "id", ka.RATERS: RATERS, ka.METRIC: ka.ORDINAL, ka.ORDER: ["2", "1", "4"],
                 ka.INTERVAL: ka.NO_INTERVAL, ka.LEVEL: "abc", ka.RESAMPLES: 198, ka.SEED: 7, ka.SHOW_GRAPH: False}
        reopened = self.dialog(current=(ka.METHOD, saved))
        self.assertEqual(reopened.options(), saved)  # exactly as it was, hidden fields included
        added = frame().assign(V1=lambda f: f["V1"].replace(1.0, 3.0))  # 3 appears, 1 stays in the other raters
        reopened = self.dialog(added, current=(ka.METHOD, saved))
        self.assertEqual(reopened.controls[ka.ORDER][1].labels(), ["2", "1", "4", "3"])
        self.assertIn("Added at the end", reopened.controls[ka.ORDER][1].note.text())
        stale = self.dialog(current=(ka.METHOD, {**saved, ka.ORDER: ["2", "3", "1", "4"]}))
        self.assertEqual(stale.controls[ka.ORDER][1].labels(), ["2", "3", "1", "4"])
        self.assertIn("No longer in the data (no effect on alpha): 3", stale.controls[ka.ORDER][1].note.text())
        stale.accept()
        self.assertIsNotNone(stale.result, stale.banner.text())

    def test_refusals_before_the_worker_and_hints(self):
        set_language("it")
        dialog = self.dialog()
        dialog.controls[ka.RATERS][1].set_values(["V1"])
        with mock.patch.object(ka, "estimate", side_effect=AssertionError("a calculation in the dialog")):
            dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertEqual(dialog.error_field, ka.RATERS)
        self.assertIn("almeno 2 colonne di valutatori", dialog.banner.text())
        self.assertIs(dialog.focusWidget(), dialog.controls[ka.RATERS][1].list)
        text = pd.DataFrame({"a": ["x", "y"], "b": ["x", "x"]})
        dialog = self.dialog(text, current=(ka.METHOD, {ka.RATERS: ["a", "b"], ka.METRIC: ka.INTERVAL_METRIC}))
        dialog.accept()
        self.assertEqual(dialog.error_field, ka.METRIC)
        self.assertIn('La metrica Intervallo richiede numeri finiti: la categoria "x"', dialog.banner.text())
        copied = frame().assign(V5=lambda f: f["V3"])
        dialog = self.dialog(copied, current=(ka.METHOD, {ka.RATERS: ["V1", "V3", "V5"]}))
        self.assertTrue(dialog.kripp_hint.isVisible())
        self.assertEqual(dialog.kripp_hint.objectName(), "infoBanner")
        self.assertIn('"V3" e "V5" hanno lo stesso valore in ogni riga', dialog.kripp_hint.text())
        dialog.controls[ka.RATERS][1].set_values(["V1", "V2", "V3"])
        self.assertFalse(dialog.kripp_hint.isVisible())

    def test_bootstrap_fields_follow_the_interval(self):
        dialog = self.dialog()
        interval = dialog.controls[ka.INTERVAL][1]
        interval.setCurrentIndex(interval.findData(ka.BOOTSTRAP))
        self.assertFalse({ka.LEVEL, ka.RESAMPLES, ka.SEED} & dialog.hidden)
        dialog.controls[ka.RESAMPLES][1].setText("198")
        dialog.controls[ka.LEVEL][1].setText("90,0")
        dialog.accept()
        self.assertEqual(dialog.error_field, ka.RESAMPLES)
        dialog.controls[ka.RESAMPLES][1].setText("499")
        dialog.accept()
        self.assertIsNotNone(dialog.result, dialog.banner.text())
        self.assertEqual(dialog.options()[ka.LEVEL], 90.0)

    def test_return_confirms_escape_cancels_and_tab_moves(self):
        dialog = self.dialog()
        default = next(button for button in dialog.findChildren(QPushButton) if button.isDefault())
        box = next(box for box in dialog.findChildren(QDialogButtonBox) if default in box.buttons())
        self.assertIn(box.buttonRole(default), (QDialogButtonBox.ButtonRole.AcceptRole,
                                                QDialogButtonBox.ButtonRole.ApplyRole))
        metric = dialog.controls[ka.METRIC][1]
        metric.setCurrentIndex(metric.findData(ka.ORDINAL))
        order = dialog.controls[ka.ORDER][1]
        order.list.setFocus()
        QTest.keyClick(order.list, Qt.Key.Key_Return)
        self.assertIsNotNone(dialog.result)
        dialog = self.dialog()
        dialog.controls[ka.METRIC][1].setFocus()
        QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_Tab)
        self.assertIsNot(dialog.focusWidget(), dialog.controls[ka.METRIC][1])
        QTest.keyClick(dialog, Qt.Key.Key_Escape)
        self.assertIsNone(dialog.result)
        self.assertFalse(dialog.isVisible())

    def test_fits_1024_by_768_in_both_themes_and_languages(self):
        from trama_qt import theme
        try:
            for dark in (False, True):
                theme.apply(self.app, dark=dark)
                for language in ("en", "it"):
                    set_language(language)
                    dialog = self.dialog(current=(ka.METHOD, {ka.METRIC: ka.ORDINAL, ka.INTERVAL: ka.BOOTSTRAP}))
                    hint = dialog.minimumSizeHint()
                    self.assertLessEqual(hint.width(), 1024, (dark, language))
                    self.assertLessEqual(hint.height(), 768, (dark, language))
        finally:
            theme.apply(self.app)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class KrippendorffWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        from trama_qt.window import MainWindow
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.window = self.make_window(MainWindow)
        self.errors = []
        self.window.error = lambda error: self.errors.append(str(error))

    def tearDown(self):
        set_language("en")

    def make_window(self, factory):
        window = factory()
        window.project.dirty = False
        window.show()
        self.app.processEvents()

        def close():
            window.project.dirty = False
            window.close()
            self.app.processEvents()
        self.addCleanup(close)
        return window

    def wait(self, window=None, timeout=60):
        window = window or self.window
        end = time.monotonic() + timeout
        while window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(.02)
        self.app.processEvents()
        self.assertIsNone(window.job, "calculation still running")

    def through_dialog(self, command, values):
        from trama_qt.analysis_dialog import AnalysisDialog
        from trama_qt.krippendorff_alpha_smoke import fill

        def exec_(dialog):
            if dialog.method != ka.METHOD:
                dialog.method = ka.METHOD
                dialog.configure_fields()
            fill(dialog, values)
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", exec_):
            command()

    def open_project(self):
        project = self.folder / "esempio-iniziale.alab"
        shutil.copy2(DATA / "esempio-iniziale.alab", project)
        self.window.open_path(project)
        self.wait()
        self.window.open_sheet(("data", "dati"))

    def analyse(self, **values):
        self.window.open_sheet(("data", "dati"))
        self.through_dialog(lambda: self.window.analyze(ka.METHOD), {ka.SUBJECT: "id", ka.RATERS: RATERS, **values})
        self.wait()
        run = self.window.project.runs[-1]
        self.assertIsNone(run.calculation_error)
        return run

    def first_run(self, **values):
        self.open_project()
        return self.analyse(**{ka.METRIC: ka.ORDINAL, ka.ORDER: ["4", "2", "1"], ka.INTERVAL: ka.BOOTSTRAP,
                               ka.SEED: 2026, ka.RESAMPLES: 999, **values})

    def test_delivered_project_passes_the_verifier(self):
        from trama_qt.krippendorff_alpha_smoke import candidate
        runs = {ka.ORDINAL: self.first_run().result.tables}
        for metric in (ka.NOMINAL, ka.INTERVAL_METRIC):
            runs[metric] = self.analyse(**{ka.METRIC: metric}).result.tables
        path = self.folder / "candidato.json"
        path.write_text(json.dumps(candidate(runs)), encoding="utf-8")
        result = subprocess.run([sys.executable, str(DATA / "verifica.py"), str(path)], capture_output=True,
                                text=True, cwd=DATA)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("PASS export", result.stdout)
        self.assertEqual(self.errors, [])

    def test_result_grid_shows_every_digit_and_copies_them(self):
        window = self.window
        run = self.first_run()
        window.show_sheet("result", 0)
        window.result_tabs.setCurrentIndex(list(run.result.tables).index(ka.SUMMARY))
        model = window.result_tabs.currentWidget().model()
        frame_ = run.result.tables[ka.SUMMARY]
        for name in ("Observed disagreement", "Expected disagreement", "Alpha", "CI lower", "CI upper"):
            column = list(frame_.columns).index(name) + 1
            self.assertEqual(model.display_text(0, column), repr(float(frame_[name].iloc[0])), name)
        view = window.result_tabs.currentWidget()
        view.setCurrentIndex(model.index(0, list(frame_.columns).index("Alpha") + 1))
        view.copy()
        self.assertEqual(QApplication.clipboard().text().splitlines()[-1], "0.30958515169041484")
        window.result_tabs.setCurrentIndex(list(run.result.tables).index(ka.COINCIDENCE_SHEET))
        model = window.result_tabs.currentWidget().model()
        self.assertEqual([model.display_text(row, 1) for row in range(3)], ["4", "2", "1"])
        self.assertEqual(self.errors, [])

    def test_edit_exclude_undo_redo(self):
        window = self.window
        self.first_run()
        window.show_sheet("data", "dati")
        window.edit_cell("dati", 5, 2, "4")  # S6, V2
        self.wait()
        tables = window.project.runs[0].result.tables
        self.assertEqual(tables[ka.SUMMARY]["Subjects"].tolist(), [7])
        self.assertEqual(tables[ka.OMITTED_SHEET]["Source row"].tolist(), [7])
        window.show_sheet("data", "dati")
        window.sheet.setCurrentIndex(window.sheet.model().index(4, 2))  # S5, V2
        window.toggle_exclusion()
        self.wait()
        omitted = window.project.runs[0].result.tables[ka.OMITTED_SHEET]
        self.assertEqual(omitted.to_dict("records"),
                         [{"Source row": 5, "Subject": "S5", "Reason": ka.ONE_RATING, "Ratings": 1},
                          {"Source row": 7, "Subject": "S7", "Reason": ka.NO_RATINGS, "Ratings": 0}])
        window.undo()
        self.wait()
        self.assertEqual(window.project.runs[0].result.tables[ka.SUMMARY]["Subjects"].tolist(), [7])
        window.undo(redo=True)
        self.wait()
        self.assertEqual(window.project.runs[0].result.tables[ka.SUMMARY]["Subjects"].tolist(), [6])
        self.assertEqual(self.errors, [])

    def test_graph_changes_do_not_draw_the_resamples_again(self):
        window = self.window
        run = self.first_run()
        before = run.result.tables[ka.SUMMARY].copy()
        with mock.patch.object(ka, "_draw", side_effect=AssertionError("a new bootstrap")):
            window.show_sheet("graph", 0)
            window.project.apply_format(run, {"title": "Coincidenze $x$"})
            self.assertEqual(run.result.figure.axes[0].get_title(), "Coincidenze $x$")
            window.show_sheet("result", 0)
            self.through_dialog(window.change_parameters, {ka.SHOW_GRAPH: False})
            self.wait()
            self.assertIsNone(window.project.runs[0].result.figure)
            self.through_dialog(window.change_parameters, {ka.SHOW_GRAPH: True})
            self.wait()
        pd.testing.assert_frame_equal(window.project.runs[0].result.tables[ka.SUMMARY], before, check_exact=True)
        self.assertEqual(self.errors, [])

    def test_exports_italian_view_and_project_round_trip(self):
        from trama_qt.result_tabs import result_cells, result_labels
        from trama_qt.window import MainWindow
        window = self.window
        run = self.first_run()
        tables = {name: frame_.copy() for name, frame_ in run.result.tables.items()}
        window.show_sheet("result", 0)
        window.result_tabs.setCurrentIndex(list(tables).index(ka.COINCIDENCE_SHEET))
        target = self.folder / "coincidenze.csv"
        with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(target), "")):
            window.export()
        exported = pd.read_csv(target)
        self.assertEqual(list(exported.columns)[1:], ["Category", "4", "2", "1", "Total"])
        self.assertEqual(exported["Total"].tolist(), tables[ka.COINCIDENCE_SHEET]["Total"].tolist())
        window.show_sheet("graph", 0)
        for suffix in ("png", "svg", "pdf"):
            graph = self.folder / f"coincidenze.{suffix}"
            with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(graph), "")):
                window.export()
            self.assertGreater(graph.stat().st_size, 1000, suffix)
        self.assertNotIn("<image", (self.folder / "coincidenze.svg").read_text(encoding="utf-8"))

        project = self.folder / "alfa krippendorff.alab"
        window.project.save(project)
        set_language("it")
        caption, headers = result_labels(ka.METHOD, ka.SUMMARY, tables[ka.SUMMARY])
        self.assertEqual((caption, headers["Alpha"], headers["CI lower"]), ("Alfa di Krippendorff", "Alfa",
                                                                           "IC inferiore"))
        self.assertEqual(result_labels(ka.METHOD, ka.COINCIDENCE_SHEET, tables[ka.COINCIDENCE_SHEET])[1],
                         {"Category": "Categoria", "Total": "Totale"})
        shown = result_cells(ka.METHOD, ka.SUMMARY, tables[ka.SUMMARY])
        self.assertEqual((shown["Status"].tolist(), shown["Metric"].tolist()), (["OK"], ["Ordinale"]))
        omitted = result_cells(ka.METHOD, ka.OMITTED_SHEET, tables[ka.OMITTED_SHEET])
        self.assertEqual(omitted["Reason"].tolist(), ["Un solo giudizio", "Nessun giudizio"])
        settings = result_cells(ka.METHOD, ka.SETTINGS_SHEET, tables[ka.SETTINGS_SHEET])
        self.assertIn("Colonna del valutatore 2", settings.index)
        self.assertEqual(settings.loc["Ordine delle categorie", "Value"], "Impostato a mano")
        self.assertEqual(settings.loc["Colonna del soggetto", "Value"], "id")
        other = self.make_window(MainWindow)
        other.error = lambda error: self.errors.append(str(error))
        other.open_path(project)
        self.wait(other)
        other.open_sheet(("graph", 0))
        self.wait(other)
        reopened = other.project.runs[0]
        self.assertIsNotNone(reopened.result.figure)
        self.assertEqual(reopened.options, run.options)
        for name, frame_ in tables.items():
            pd.testing.assert_frame_equal(reopened.result.tables[name], frame_, obj=name, check_exact=True)
        other.open_sheet(("result", 0))
        self.app.processEvents()
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
