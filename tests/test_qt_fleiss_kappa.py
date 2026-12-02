"""Fleiss' kappa in the Qt window, offscreen: catalog entry, the two formats in one dialog, hidden fields kept in the
recipe, checks before the worker, live hints, keyboard, 1024×768, the delivered project through the real window and
its verifier, recalculation after an edit and an exclusion, undo and redo, graph-only changes without a new bootstrap,
exports at full precision and a project round trip in the other language.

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

from analisi import fleiss_kappa as fk
from analisi.i18n import set_language

DATA = Path(__file__).resolve().parent / "data" / "fleiss_kappa"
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
class FleissDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def tearDown(self):
        set_language("en")

    def dialog(self, data=None, current=None):
        from trama_qt.analysis_dialog import AnalysisDialog
        dialog = AnalysisDialog(None, frame() if data is None else data, current=current or (fk.METHOD, {}))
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
        self.assertEqual(self.listed(dialog, "fleiss"), [fk.METHOD])
        self.assertEqual(self.listed(dialog, "kappa"), ["Cohen's kappa", fk.METHOD])
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Ratings", "Interval and graph"])
        self.assertEqual(dialog.options(), {fk.INPUT: fk.BY_RATER, fk.SUBJECT: "ID", fk.RATERS: RATERS,
                                            fk.CATEGORIES: [], fk.INTERVAL: fk.NO_INTERVAL, fk.LEVEL: 95.0,
                                            fk.RESAMPLES: 1999, fk.SEED: 0, fk.PER_CATEGORY: False,
                                            fk.SHOW_GRAPH: True, fk.GRAPH_KIND: fk.GRAPH_CATEGORIES})
        self.assertIn(fk.GRAPH_KIND, dialog.hidden)
        dialog.controls[fk.PER_CATEGORY][1].setChecked(True)
        self.assertNotIn(fk.GRAPH_KIND, dialog.hidden)
        dialog.controls[fk.SHOW_GRAPH][1].setChecked(False)
        self.assertIn(fk.GRAPH_KIND, dialog.hidden)
        dialog.controls[fk.PER_CATEGORY][1].setChecked(False)
        dialog.controls[fk.SHOW_GRAPH][1].setChecked(True)
        set_language("it")
        dialog = self.dialog()
        self.assertEqual(dialog.heading.text(), "Concordanza tra più valutatori (kappa di Fleiss)")
        self.assertEqual(self.listed(dialog, "fleiss"), [fk.METHOD])
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Giudizi", "Intervallo e grafico"])
        self.assertEqual(dialog.rows[fk.RATERS][0].text(), "Colonne dei valutatori")
        self.assertEqual(dialog.controls[fk.INPUT][1].currentText(), "Una colonna per valutatore")
        self.assertEqual(dialog.rows[fk.PER_CATEGORY][0].text(), "Kappa per categoria")
        self.assertEqual(dialog.rows[fk.GRAPH_KIND][0].text(), "Grafico")

    def test_formats_hide_their_lists_with_captions_and_keep_them_in_the_recipe(self):
        counts = frame("conteggi.csv")
        dialog = self.dialog(counts)
        self.assertEqual(dialog.options()[fk.INPUT], fk.BY_COUNT)
        self.assertEqual(dialog.options()[fk.CATEGORIES], ["A", "B", "C $"])
        caption, control, form = dialog.rows[fk.RATERS]
        self.assertFalse(caption.isVisible() or control.isVisible())
        self.assertTrue(dialog.rows[fk.CATEGORIES][0].isVisible())
        saved = {fk.INPUT: fk.BY_COUNT, fk.SUBJECT: "ID", fk.RATERS: ["B", "A", "C $"],
                 fk.CATEGORIES: ["C $", "A", "B"], fk.INTERVAL: fk.NO_INTERVAL, fk.LEVEL: "abc",
                 fk.RESAMPLES: 198, fk.SEED: 7, fk.PER_CATEGORY: False, fk.SHOW_GRAPH: False,
                 fk.GRAPH_KIND: fk.GRAPH_SUBJECTS}
        reopened = self.dialog(counts, current=(fk.METHOD, saved))
        self.assertEqual(reopened.options(), saved)  # exactly as it was, hidden fields included
        fmt = reopened.controls[fk.INPUT][1]
        fmt.setCurrentIndex(fmt.findData(fk.BY_RATER))
        self.assertTrue(reopened.rows[fk.RATERS][0].isVisible())
        self.assertEqual(reopened.options()[fk.CATEGORIES], ["C $", "A", "B"])

    def test_refusals_before_the_worker_and_hints(self):
        set_language("it")
        dialog = self.dialog()
        dialog.controls[fk.RATERS][1].set_values(["V1", "V2"])
        with mock.patch.object(fk, "estimate", side_effect=AssertionError("a calculation in the dialog")):
            dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertEqual(dialog.error_field, fk.RATERS)
        self.assertIn("Per due valutatori usa il kappa di Cohen", dialog.banner.text())
        self.assertIs(dialog.focusWidget(), dialog.controls[fk.RATERS][1].list)
        subject = dialog.controls[fk.SUBJECT][1]
        dialog.controls[fk.RATERS][1].set_values(RATERS)
        subject.setCurrentIndex(subject.findData("V1"))
        dialog.accept()
        self.assertEqual(dialog.banner.text(), 'Soggetto (facoltativo): "V1" è scelta anche in Colonne dei valutatori.')
        copied = frame().assign(V5=lambda f: f["V3"])
        dialog = self.dialog(copied, current=(fk.METHOD, {fk.RATERS: ["V1", "V3", "V5"]}))
        self.assertTrue(dialog.fleiss_hint.isVisible())
        self.assertEqual(dialog.fleiss_hint.objectName(), "infoBanner")
        self.assertIn('"V3" e "V5" hanno lo stesso valore in ogni riga', dialog.fleiss_hint.text())
        dialog.controls[fk.RATERS][1].set_values(["V1", "V2", "V3"])
        self.assertFalse(dialog.fleiss_hint.isVisible())
        looks = self.dialog(frame("conteggi.csv"), current=(fk.METHOD, {fk.RATERS: ["A", "B", "C $"]}))
        self.assertIn("scegli Conteggi per categoria", looks.fleiss_hint.text())

    def test_bootstrap_fields_follow_the_interval(self):
        dialog = self.dialog()
        self.assertTrue({fk.LEVEL, fk.RESAMPLES, fk.SEED} <= dialog.hidden)
        interval = dialog.controls[fk.INTERVAL][1]
        interval.setCurrentIndex(interval.findData(fk.BOOTSTRAP))
        self.assertFalse({fk.LEVEL, fk.RESAMPLES, fk.SEED} & dialog.hidden)
        dialog.controls[fk.RESAMPLES][1].setText("198")
        dialog.controls[fk.LEVEL][1].setText("90,0")
        dialog.accept()
        self.assertEqual(dialog.error_field, fk.RESAMPLES)
        dialog.controls[fk.RESAMPLES][1].setText("499")
        dialog.accept()
        self.assertIsNotNone(dialog.result, dialog.banner.text())
        self.assertEqual(dialog.options()[fk.LEVEL], 90.0)

    def test_return_confirms_escape_cancels_and_tab_moves(self):
        dialog = self.dialog()
        default = next(button for button in dialog.findChildren(QPushButton) if button.isDefault())
        box = next(box for box in dialog.findChildren(QDialogButtonBox) if default in box.buttons())
        self.assertIn(box.buttonRole(default), (QDialogButtonBox.ButtonRole.AcceptRole,
                                                QDialogButtonBox.ButtonRole.ApplyRole))
        order = dialog.controls[fk.RATERS][1]
        self.assertFalse(order.up.autoDefault() or order.down.autoDefault())
        order.list.setFocus()
        QTest.keyClick(order.list, Qt.Key.Key_Return)
        self.assertIsNotNone(dialog.result)
        dialog = self.dialog()
        dialog.controls[fk.INPUT][1].setFocus()
        QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_Tab)
        self.assertIsNot(dialog.focusWidget(), dialog.controls[fk.INPUT][1])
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
                    hint = self.dialog().minimumSizeHint()
                    self.assertLessEqual(hint.width(), 1024, (dark, language))
                    self.assertLessEqual(hint.height(), 768, (dark, language))
        finally:
            theme.apply(self.app)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class FleissWindowTests(unittest.TestCase):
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
        from trama_qt.fleiss_kappa_smoke import fill

        def exec_(dialog):
            if dialog.method != fk.METHOD:
                dialog.method = fk.METHOD
                dialog.configure_fields()
            fill(dialog, values)
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", exec_):
            command()

    def first_run(self, **values):
        project = self.folder / "esempio-iniziale.alab"
        shutil.copy2(DATA / "esempio-iniziale.alab", project)
        self.window.open_path(project)
        self.wait()
        self.window.open_sheet(("data", "dati"))
        self.through_dialog(lambda: self.window.analyze(fk.METHOD),
                            {fk.SUBJECT: "ID", fk.RATERS: RATERS, fk.INTERVAL: fk.BOOTSTRAP, fk.SEED: 2026,
                             fk.RESAMPLES: 999, **values})
        self.wait()
        run = self.window.project.runs[-1]
        self.assertIsNone(run.calculation_error)
        return run

    def test_delivered_project_passes_the_verifier(self):
        from trama_qt.fleiss_kappa_smoke import candidate
        run = self.first_run()
        path = self.folder / "candidato.json"
        path.write_text(json.dumps(candidate(run.result.tables)), encoding="utf-8")
        result = subprocess.run([sys.executable, str(DATA / "verifica.py"), str(path)], capture_output=True,
                                text=True, cwd=DATA)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("PASS candidato", result.stdout)
        self.assertEqual(self.errors, [])

    def test_result_grid_shows_every_digit(self):
        window = self.window
        run = self.first_run()
        window.show_sheet("result", 0)
        window.result_tabs.setCurrentIndex(list(run.result.tables).index(fk.SUMMARY))
        model = window.result_tabs.currentWidget().model()
        frame = run.result.tables[fk.SUMMARY]
        for name in ("Observed agreement", "Expected agreement", "Kappa", "CI lower", "CI upper"):
            column = list(frame.columns).index(name) + 1
            value = float(frame[name].iloc[0])
            self.assertEqual(model.display_text(0, column), repr(value), name)
        view = window.result_tabs.currentWidget()
        view.setCurrentIndex(model.index(0, list(frame.columns).index("Kappa") + 1))
        view.copy()
        self.assertEqual(QApplication.clipboard().text().splitlines()[-1], "0.3298429319371728")
        self.assertEqual(model.display_text(0, list(frame.columns).index("Subjects") + 1), "6")
        self.assertEqual(self.errors, [])

    def test_edit_exclude_undo_redo(self):
        window = self.window
        self.first_run()
        window.show_sheet("data", "dati")
        window.edit_cell("dati", 6, 2, "B")
        self.wait()
        tables = window.project.runs[0].result.tables
        self.assertEqual(tables[fk.SUMMARY]["Subjects"].tolist(), [7])
        self.assertNotIn(fk.DISCARDED_SHEET, tables)
        window.show_sheet("data", "dati")
        window.sheet.setCurrentIndex(window.sheet.model().index(0, 1))
        window.toggle_exclusion()
        self.wait()
        discarded = window.project.runs[0].result.tables[fk.DISCARDED_SHEET]
        self.assertEqual(discarded.to_dict("records"),
                         [{"Source row": 1, "Subject": "S01", "Reason": fk.MISSING_RATING, "Columns": "V1"}])
        window.undo()
        self.wait()
        self.assertEqual(window.project.runs[0].result.tables[fk.SUMMARY]["Subjects"].tolist(), [7])
        window.undo(redo=True)
        self.wait()
        self.assertEqual(window.project.runs[0].result.tables[fk.SUMMARY]["Subjects"].tolist(), [6])
        self.assertEqual(self.errors, [])

    def test_graph_changes_do_not_draw_the_resamples_again(self):
        window = self.window
        run = self.first_run()
        before = run.result.tables[fk.SUMMARY].copy()
        with mock.patch.object(fk, "_draw", side_effect=AssertionError("a new bootstrap")):
            window.show_sheet("graph", 0)
            window.project.apply_format(run, {"title": "Per soggetto $x$"})
            self.assertEqual(run.result.figure.axes[0].get_title(), "Per soggetto $x$")
            window.show_sheet("result", 0)
            self.through_dialog(window.change_parameters, {fk.SHOW_GRAPH: False})
            self.wait()
            self.assertIsNone(window.project.runs[0].result.figure)
            self.through_dialog(window.change_parameters, {fk.SHOW_GRAPH: True})
            self.wait()
        pd.testing.assert_frame_equal(window.project.runs[0].result.tables[fk.SUMMARY], before, check_exact=True)
        self.assertEqual(self.errors, [])

    def test_exports_italian_view_and_project_round_trip(self):
        from trama_qt.result_tabs import result_cells, result_labels
        from trama_qt.window import MainWindow
        window = self.window
        run = self.first_run()
        tables = {name: frame.copy() for name, frame in run.result.tables.items()}
        window.show_sheet("result", 0)
        window.result_tabs.setCurrentIndex(list(tables).index(fk.SUBJECT_SHEET))
        target = self.folder / "soggetti.csv"
        with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(target), "")):
            window.export()
        exported = pd.read_csv(target)
        self.assertEqual(exported["Agreement"].tolist(), tables[fk.SUBJECT_SHEET]["Agreement"].tolist())
        self.assertEqual(list(exported.columns)[1:], ["Source row", "Subject", "A", "B", "C $", "Agreement"])
        window.show_sheet("graph", 0)
        for suffix in ("png", "svg", "pdf"):
            graph = self.folder / f"concordanza.{suffix}"
            with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(graph), "")):
                window.export()
            self.assertGreater(graph.stat().st_size, 1000, suffix)
        self.assertNotIn("<image", (self.folder / "concordanza.svg").read_text(encoding="utf-8"))

        project = self.folder / "kappa fleiss.alab"
        window.project.save(project)
        set_language("it")
        caption, headers = result_labels(fk.METHOD, fk.SUMMARY, tables[fk.SUMMARY])
        self.assertEqual((caption, headers["Kappa"], headers["CI lower"]), ("Kappa di Fleiss", "Kappa", "IC inferiore"))
        self.assertEqual(result_labels(fk.METHOD, fk.SUBJECT_SHEET, tables[fk.SUBJECT_SHEET])[1],
                         {"Source row": "Riga di origine", "Subject": "Soggetto", "Agreement": "Concordanza"})
        shown = result_cells(fk.METHOD, fk.SUMMARY, tables[fk.SUMMARY])
        self.assertEqual(shown["Status"].tolist(), ["OK"])
        settings = result_cells(fk.METHOD, fk.SETTINGS_SHEET, tables[fk.SETTINGS_SHEET])
        self.assertIn("Colonna del valutatore 2", settings.index)
        self.assertEqual(settings.loc["Formato dei dati", "Value"], "Una colonna per valutatore")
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

    def test_per_category_workflow_dot_plot_view_switching_seed_and_round_trip(self):
        from trama_qt.result_tabs import result_cells, result_labels
        from trama_qt.window import MainWindow
        window = self.window
        run = self.first_run(**{fk.PER_CATEGORY: True, fk.GRAPH_KIND: fk.GRAPH_CATEGORIES})
        cats = run.result.tables[fk.CATEGORY_SHEET]
        self.assertEqual(list(cats.columns), fk.CATEGORY_DETAIL_COLUMNS)
        self.assertEqual(cats["Category"].tolist(), ["A", "B", "C $"])
        # Exact full precision displayed and copied for per-category kappa
        window.show_sheet("result", 0)
        window.result_tabs.setCurrentIndex(list(run.result.tables).index(fk.CATEGORY_SHEET))
        view = window.result_tabs.currentWidget()
        model = view.model()
        kappa_col = list(cats.columns).index("Kappa") + 1
        q_col = list(cats.columns).index("Pair agreement (q)") + 1
        self.assertEqual(model.display_text(0, kappa_col), repr(float(cats.loc[0, "Kappa"])))
        self.assertEqual(model.display_text(2, q_col), repr(float(cats.loc[2, "Pair agreement (q)"])))
        view.setCurrentIndex(model.index(0, kappa_col))
        view.copy()
        self.assertEqual(QApplication.clipboard().text().splitlines()[-1], repr(float(cats.loc[0, "Kappa"])))

        # Switching views (result <-> graph <-> tabs) causes 0 recalculations and 0 bootstrap draws
        with mock.patch.object(fk, "fleiss_kappa", side_effect=AssertionError("recalculated on view switch")), \
                mock.patch.object(fk, "_draw", side_effect=AssertionError("bootstrap repeated on view switch")):
            window.show_sheet("graph", 0)
            self.app.processEvents()
            window.show_sheet("result", 0)
            window.result_tabs.setCurrentIndex(0)
            self.app.processEvents()
            window.result_tabs.setCurrentIndex(1)
            self.app.processEvents()
            window.show_sheet("graph", 0)
            self.app.processEvents()

        # Dot plot verification: category order, zero reference line, literal C $, SVG/PDF/PNG export
        ax = run.result.figure.axes[0]
        self.assertEqual([t.get_text() for t in ax.get_yticklabels()], ["A", "B", "C $"])
        gids = {artist.get_gid() for artist in ax.get_children() if artist.get_gid()}
        self.assertIn(fk.GID_ZERO, gids)
        self.assertIn(fk.GID_CAT_DOT.format(index=2), gids)
        self.assertIn(fk.GID_CAT_CI.format(index=2), gids)
        for suffix in ("png", "svg", "pdf"):
            target = self.folder / f"dotplot.{suffix}"
            with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(target), "")):
                window.export()
            self.assertGreater(target.stat().st_size, 1000, suffix)
        self.assertNotIn("<image", (self.folder / "dotplot.svg").read_text(encoding="utf-8"))

        # Switching graph type (Per-category <-> Subject agreement) does NOT repeat bootstrap
        with mock.patch.object(fk, "_draw", side_effect=AssertionError("bootstrap repeated on graph switch")):
            window.show_sheet("result", 0)
            self.through_dialog(window.change_parameters, {fk.GRAPH_KIND: fk.GRAPH_SUBJECTS})
            self.wait()
            gids_subj = {a.get_gid() for a in window.project.runs[0].result.figure.axes[0].get_children() if a.get_gid()}
            self.assertIn(fk.GID_OBSERVED, gids_subj)
            self.through_dialog(window.change_parameters, {fk.GRAPH_KIND: fk.GRAPH_CATEGORIES})
            self.wait()

        # Italian localization of category sheet headers and statuses
        set_language("it")
        cap, hdrs = result_labels(fk.METHOD, fk.CATEGORY_SHEET, cats)
        self.assertEqual(cap, "Kappa di Fleiss: categorie")
        self.assertEqual(hdrs["Pair agreement (q)"], "Concordanza coppie (q)")
        self.assertEqual(hdrs["CI lower"], "IC inferiore")
        shown_cats = result_cells(fk.METHOD, fk.CATEGORY_SHEET, cats)
        self.assertEqual(shown_cats["Status"].tolist(), ["OK", "OK", "OK"])
        set_language("en")

        # Save and reopen preserves per-category options and exact tables
        saved_tables = {name: df.copy() for name, df in window.project.runs[0].result.tables.items()}
        project_path = self.folder / "per_categoria.alab"
        window.project.save(project_path)
        other = self.make_window(MainWindow)
        other.error = lambda error: self.errors.append(str(error))
        other.open_path(project_path)
        self.wait(other)
        other.open_sheet(("graph", 0))
        self.wait(other)
        reopened = other.project.runs[0]
        self.assertTrue(reopened.options[fk.PER_CATEGORY])
        self.assertEqual(reopened.options[fk.GRAPH_KIND], fk.GRAPH_CATEGORIES)
        self.assertIsNotNone(reopened.result.figure)
        for name, df in saved_tables.items():
            pd.testing.assert_frame_equal(reopened.result.tables[name], df, obj=name, check_exact=True)

        # Single data edit triggers exactly 1 recalculation (and Undo restores exact tables)
        recalc_calls = []
        orig_fleiss = fk.fleiss_kappa

        def counted_fleiss(*args, **kwargs):
            recalc_calls.append(1)
            return orig_fleiss(*args, **kwargs)

        with mock.patch("analisi.workbench.fleiss_kappa", side_effect=counted_fleiss):
            window.show_sheet("data", "dati")
            window.edit_cell("dati", 6, 2, "B")
            self.wait()
        self.assertEqual(len(recalc_calls), 1)
        window.undo()
        self.wait()

        # Changing seed updates bootstrap results deterministically
        window.show_sheet("result", 0)
        before_boot = window.project.runs[0].result.tables[fk.CATEGORY_SHEET][
            ["CI lower", "CI upper", "Valid resamples"]].values.tolist()
        self.through_dialog(window.change_parameters, {fk.SEED: 777, fk.RESAMPLES: 199})
        self.wait()
        self.assertEqual(window.project.runs[0].options[fk.SEED], 777)
        after_boot = window.project.runs[0].result.tables[fk.CATEGORY_SHEET][
            ["CI lower", "CI upper", "Valid resamples"]].values.tolist()
        self.assertNotEqual(before_boot, after_boot)
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
