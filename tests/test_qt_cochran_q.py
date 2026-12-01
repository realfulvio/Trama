"""Cochran's Q for repeated measures in the Qt window, offscreen: the two-page dialog, the ordered condition list, the
checks before the worker, recalculation after an edit and an exclusion, undo and redo, a change of order, exports
and a project round trip in the other language.

Skipped when PySide6 (or the Qt platform libraries) are not installed.
"""
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock
import zipfile

try:
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QPushButton
except ImportError:  # PySide6 missing, or libEGL/libGL missing on a headless machine.
    QApplication = None

import pandas as pd

from analisi import cochran_q as cq
from analisi.i18n import set_language

CSV = Path(__file__).resolve().parent / "data" / "cochran_q" / "risposte.csv"
VISITS = ["V1", "V2", "V3", "V4"]


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


def fill(dialog, **values):
    from trama_qt.cochran_q_dialog import ConditionOrder
    for name, value in values.items():
        _kind, control = dialog.controls[name]
        if isinstance(control, ConditionOrder):
            control.set_values(value)
        elif isinstance(control, QCheckBox):
            control.setChecked(bool(value))
        else:
            position = control.findData(value if value is not None else "")
            assert position >= 0, (name, value)
            control.setCurrentIndex(position)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class CochranDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def tearDown(self):
        set_language("en")

    def dialog(self, frame=None, current=None):
        from trama_qt.analysis_dialog import AnalysisDialog
        frame = pd.read_csv(CSV) if frame is None else frame
        dialog = AnalysisDialog(None, frame, current=current or (cq.METHOD, {}))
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
        self.assertEqual(self.listed(dialog, "cochran"), [cq.METHOD])
        self.assertEqual(dialog.methods.topLevelItem(0).text(0), "Group Comparison")
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Subjects and conditions", "Comparisons and graph"])
        self.assertEqual(dialog.options(), {cq.SUBJECT: "ID", cq.CONDITIONS: VISITS, cq.PAIRWISE: False,
                                            cq.GRAPH: False})
        variables = dialog.tabs.widget(0).widget().layout()
        for name in (cq.SUBJECT, cq.CONDITIONS):
            self.assertIs(dialog.rows[name][2], variables, name)
        set_language("it")
        dialog = self.dialog()
        self.assertEqual(dialog.heading.text(), "Q di Cochran per misure ripetute")
        self.assertEqual(self.listed(dialog, "cochran"), [cq.METHOD])
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Soggetti e condizioni", "Confronti e grafico"])
        self.assertEqual({name: dialog.rows[name][0].text() for name in cq.OPTIONS},
                         {cq.SUBJECT: "Soggetto (facoltativo)", cq.CONDITIONS: "Condizioni (in ordine)",
                          cq.PAIRWISE: "Confronti a coppie con McNemar esatto e correzione di Holm",
                          cq.GRAPH: "Grafico delle proporzioni osservate"})

    def test_order_buttons_and_keyboard(self):
        dialog = self.dialog()
        order = dialog.controls[cq.CONDITIONS][1]
        self.assertFalse(order.up.autoDefault() or order.down.autoDefault())
        self.assertFalse(order.up.isEnabled())
        order.list.setCurrentRow(2)
        order.up.click()
        self.assertEqual(order.values(), ["V1", "V3", "V2", "V4"])
        order.list.setFocus()
        QTest.keyClick(order.list, Qt.Key.Key_Down, Qt.KeyboardModifier.AltModifier)
        QTest.keyClick(order.list, Qt.Key.Key_Down, Qt.KeyboardModifier.AltModifier)
        self.assertEqual(order.values(), ["V1", "V2", "V4", "V3"])
        self.assertEqual(order.list.currentRow(), 3)
        order.list.setCurrentRow(order.list.count() - 1)
        self.assertFalse(order.down.isEnabled())
        order.list.item(0).setCheckState(Qt.CheckState.Unchecked)  # the ID column comes last, unticked
        self.assertEqual(dialog.options()[cq.CONDITIONS], ["V2", "V4", "V3"])
        self.assertEqual(order.names()[-1], "ID")

    def test_saved_order_is_restored(self):
        dialog = self.dialog(current=(cq.METHOD, {cq.CONDITIONS: ["V4", "V2", "V1"], cq.PAIRWISE: True}))
        self.assertEqual(dialog.options()[cq.CONDITIONS], ["V4", "V2", "V1"])
        self.assertEqual(dialog.controls[cq.CONDITIONS][1].names()[:3], ["V4", "V2", "V1"])
        self.assertTrue(dialog.options()[cq.PAIRWISE])

    def test_two_conditions_point_to_paired_proportions_before_the_worker(self):
        dialog = self.dialog()
        self.assertFalse(dialog.cochran_two.isVisible())
        fill(dialog, **{cq.CONDITIONS: ["V1", "V2"]})
        self.assertTrue(dialog.cochran_two.isVisible())
        self.assertEqual(dialog.cochran_two.objectName(), "infoBanner")
        with mock.patch.object(cq, "cochran_statistic", side_effect=AssertionError("a test in the dialog")):
            dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertIn("For two conditions use Paired proportions (McNemar)", dialog.banner.text())
        self.assertIs(dialog.focusWidget(), dialog.controls[cq.CONDITIONS][1].list)
        fill(dialog, **{cq.CONDITIONS: VISITS})
        self.assertFalse(dialog.cochran_two.isVisible())

    def test_bad_cell_and_subject_are_refused_on_their_fields_in_italian(self):
        set_language("it")
        frame = pd.read_csv(CSV)
        frame["V3"] = frame["V3"].astype(object)
        frame.loc[4, "V3"] = "sì"
        dialog = self.dialog(frame, current=(cq.METHOD, {cq.CONDITIONS: VISITS}))
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertEqual(dialog.banner.text(), 'Condizioni (in ordine): colonna "V3", riga di origine 5: contiene "sì", '
                                               'che non è né 0 né 1.')
        dialog = self.dialog()
        fill(dialog, **{cq.SUBJECT: "V1"})
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertEqual(dialog.banner.text(), 'Soggetto (facoltativo): "V1" è anche una delle condizioni.')

    def test_return_confirms_and_escape_cancels(self):
        dialog = self.dialog()
        default = next(button for button in dialog.findChildren(QPushButton) if button.isDefault())
        box = next(box for box in dialog.findChildren(QDialogButtonBox) if default in box.buttons())
        self.assertIn(box.buttonRole(default), (QDialogButtonBox.ButtonRole.AcceptRole,
                                                QDialogButtonBox.ButtonRole.ApplyRole))
        dialog.controls[cq.CONDITIONS][1].list.setFocus()
        QTest.keyClick(dialog.controls[cq.CONDITIONS][1].list, Qt.Key.Key_Return)
        self.assertIsNotNone(dialog.result)
        dialog = self.dialog()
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
class CochranWindowTests(unittest.TestCase):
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
            time.sleep(0.02)
        self.app.processEvents()
        self.assertIsNone(window.job, "calculation still running")

    def through_dialog(self, command, values):
        from trama_qt.analysis_dialog import AnalysisDialog

        def exec_(dialog):
            if dialog.method != cq.METHOD:
                dialog.method = cq.METHOD
                dialog.configure_fields()
            fill(dialog, **values)
            dialog.accept()
            return QDialog.DialogCode.Accepted if dialog.result else QDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", exec_):
            command()

    def first_run(self, **values):
        self.window.open_path(CSV)
        self.wait()
        self.title = self.window.selected[1]
        self.through_dialog(lambda: self.window.analyze(cq.METHOD),
                            {cq.SUBJECT: "ID", cq.CONDITIONS: VISITS, cq.PAIRWISE: True, cq.GRAPH: True, **values})
        self.wait()
        run = self.window.project.runs[-1]
        self.assertIsNone(run.calculation_error)
        return run

    def test_edit_exclude_undo_redo(self):
        window = self.window
        run = self.first_run()
        tables = run.result.tables
        self.assertEqual(list(tables), [cq.TEST_SHEET, cq.CONDITION_SHEET, cq.OMITTED_SHEET, cq.PAIRS_SHEET])
        self.assertEqual(tables[cq.TEST_SHEET]["Q"].tolist(), [15.0])
        self.assertIsNotNone(run.result.figure)
        # Completing V2 of S13 recalculates with all thirteen subjects.
        window.show_sheet("data", self.title)
        window.edit_cell(self.title, 12, 2, "1")
        self.wait()
        run = window.project.runs[0]
        self.assertEqual(run.result.tables[cq.TEST_SHEET]["Subjects"].tolist(), [13])
        self.assertNotIn(cq.OMITTED_SHEET, run.result.tables)
        # Excluding V1 of S01 omits that subject; one undo restores the previous state, redo repeats it.
        window.show_sheet("data", self.title)
        window.sheet.setCurrentIndex(window.sheet.model().index(0, 1))
        window.toggle_exclusion()
        self.wait()
        omitted = window.project.runs[0].result.tables[cq.OMITTED_SHEET]
        self.assertEqual(omitted.to_dict("records"), [{"Source row": 1, "Subject": "S01", "Blank or excluded": "V1"}])
        window.undo()
        self.wait()
        self.assertEqual(window.project.runs[0].result.tables[cq.TEST_SHEET]["Subjects"].tolist(), [13])
        window.undo(redo=True)
        self.wait()
        self.assertEqual(window.project.runs[0].result.tables[cq.TEST_SHEET]["Subjects"].tolist(), [12])
        self.assertEqual(self.errors, [])

    def test_changing_the_order_reorders_tables_and_bars_and_keeps_p(self):
        window = self.window
        run = self.first_run()
        before = run.result.tables[cq.PAIRS_SHEET]
        window.show_sheet("result", 0)
        self.through_dialog(window.change_parameters, {cq.CONDITIONS: VISITS[::-1]})
        self.wait()
        run = window.project.runs[0]
        self.assertEqual(len(window.project.runs), 1)
        self.assertEqual(run.options[cq.CONDITIONS], VISITS[::-1])
        self.assertEqual(run.result.tables[cq.CONDITION_SHEET]["Condition"].tolist(), VISITS[::-1])
        labels = [label.get_text() for label in run.result.figure.axes[0].get_xticklabels()]
        self.assertEqual(labels, VISITS[::-1])
        after = run.result.tables[cq.PAIRS_SHEET]
        key = lambda frame: {frozenset(pair): p for pair, p in zip(zip(frame["First"], frame["Second"]), frame["p"])}
        self.assertEqual(key(after), key(before))

    def test_italian_view_exports_and_project_round_trip(self):
        from trama_qt.result_tabs import result_cells, result_labels
        from trama_qt.window import MainWindow
        window = self.window
        run = self.first_run()
        tables = {name: frame.copy() for name, frame in run.result.tables.items()}
        target = self.folder / "coppie.csv"
        window.show_sheet("result", 0)
        window.result_tabs.setCurrentIndex(list(tables).index(cq.PAIRS_SHEET))
        with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(target), "")):
            window.export()
        exported = pd.read_csv(target)
        self.assertEqual(float(exported["p (Holm)"][2]), tables[cq.PAIRS_SHEET]["p (Holm)"][2])  # every digit
        window.show_sheet("graph", 0)
        for suffix in ("png", "svg", "pdf"):
            graph = self.folder / f"proporzioni.{suffix}"
            with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(graph), "")):
                window.export()
            self.assertGreater(graph.stat().st_size, 1000, suffix)

        project = self.folder / "cochran q.alab"
        window.project.save(project)
        with zipfile.ZipFile(project) if zipfile.is_zipfile(project) else open(project, "rb") as handle:
            raw = handle.read("project.json") if isinstance(handle, zipfile.ZipFile) else handle.read()
        method, options = json.loads(raw)["tables"][0]["analyses"][0]
        self.assertEqual((method, options), (cq.METHOD, run.options))

        set_language("it")
        self.assertEqual(result_labels(cq.METHOD, cq.PAIRS_SHEET, tables[cq.PAIRS_SHEET]),
                         ("Q di Cochran: McNemar a coppie", {"First": "Prima", "Second": "Seconda", "b": "b", "c": "c",
                                                             "p": "p", "p (Holm)": "p (Holm)"}))
        shown = result_cells(cq.METHOD, cq.TEST_SHEET, tables[cq.TEST_SHEET])
        self.assertEqual(shown["Distribution"].tolist(), ["Chi quadrato (asintotica)"])
        other = self.make_window(MainWindow)
        other.error = lambda error: self.errors.append(str(error))
        other.open_path(project)
        self.wait(other)
        other.open_sheet(("graph", 0))
        self.wait(other)
        reopened = other.project.runs[0]
        self.assertIsNotNone(reopened.result.figure)
        self.assertEqual(reopened.options, run.options)
        for name, frame in tables.items():
            pd.testing.assert_frame_equal(reopened.result.tables[name], frame, obj=name, check_exact=True)
        other.open_sheet(("result", 0))
        self.app.processEvents()
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
