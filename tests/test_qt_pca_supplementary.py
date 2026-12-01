"""Supplementary observations of a PCA in the Qt window: dialog, map, calculation, recalculation, persistence.

Offscreen; skipped when PySide6 (or the Qt platform libraries) are missing. "stima" is the estimation sheet and
"nuove" the rows projected on the PCA (``tests/data/pca_supplementary``); the map is Durezza → Hard, Massa → Weight,
Luce → Light, with the columns of "nuove" in another order.
"""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

try:
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
except ImportError:  # PySide6 missing, or libEGL/libGL missing on a headless machine.
    QApplication = None

import numpy as np
import pandas as pd

from analisi import pca_supplementary as supp
from analisi.i18n import active_language, set_language

DATA = Path(__file__).parent / "data" / "pca_supplementary"
PCA = "Principal component analysis"
ESTIMATION, NEW = "stima", "nuove"
VARIABLES = ["Durezza", "Massa", "Luce"]
MAP = {"Durezza": "Hard", "Massa": "Weight", "Luce": "Light"}
COMPONENTS = ["PC1", "PC2", "PC3"]


def expected(standardize=True):
    table = pd.read_csv(DATA / "atteso.csv")
    return table[table["standardizza"] == standardize].reset_index(drop=True)


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-tests", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


def choose(box, value):
    position = box.findData(value)
    assert position >= 0, (box.objectName(), value, [box.itemData(i) for i in range(box.count())])
    box.setCurrentIndex(position)


def check_variables(dialog, names):
    box = dialog.controls["Variables"][1]
    for row in range(box.count()):
        item = box.item(row)
        item.setCheckState(Qt.CheckState.Checked if item.text() in names else Qt.CheckState.Unchecked)


def map_row(editor, name):
    for row in range(editor.mapping.rowCount()):
        if editor.mapping.item(row, 0).text() == name:
            return row
    raise AssertionError(name)


def fill(dialog, *, mapping=None, sheet=NEW, label="ID", graph=True, on=True, standardize=True):
    """What a user does: the PCA variables, then the Supplementary page."""
    check_variables(dialog, VARIABLES)
    dialog.controls["Standardize"][1].setChecked(standardize)
    editor = dialog.pca_supplementary
    editor.enable.setChecked(on)
    if sheet is not None:
        choose(editor.sheet, sheet)
    for name, column in (MAP if mapping is None else mapping).items():
        choose(editor.mapping.cellWidget(map_row(editor, name), 1), column)
    if label is not None:
        choose(editor.label, label)
    editor.graph.setChecked(graph)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class QtPcaSupplementaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        from trama_qt.window import MainWindow
        self.language = active_language()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.window = MainWindow()
        self.errors = []
        self.window.error = lambda error: self.errors.append(str(error))
        self.window.show()
        self.addCleanup(self._close)
        self.app.processEvents()
        supp.clear_cache()
        self.window.project.add_tables({ESTIMATION: pd.read_csv(DATA / "stima.csv"),
                                        NEW: pd.read_csv(DATA / "nuove.csv")})
        self.window.project.dirty = False
        self.window.show_sheet("data", ESTIMATION)
        self.app.processEvents()

    def _close(self):
        set_language(self.language)
        from trama_qt import theme
        theme.apply(self.app, dark=False)
        for session in self.window.sessions:
            session.project.dirty = False
        self.window.close()
        self.window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def wait(self, timeout=60):
        end = time.monotonic() + timeout
        while self.window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.02)
        self.app.processEvents()
        self.assertIsNone(self.window.job, "calculation still running")

    @contextmanager
    def dialogs(self, *steps):
        from trama_qt.analysis_dialog import AnalysisDialog
        pending = list(steps)
        seen = []

        def run(dialog):
            self.assertTrue(pending, f"unexpected dialog: {dialog.banner.text()}")
            seen.append(dialog)
            if not pending.pop(0)(dialog):
                return AnalysisDialog.DialogCode.Rejected
            dialog.accept()
            return AnalysisDialog.DialogCode.Accepted if dialog.result else AnalysisDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", run):
            yield seen
        self.assertFalse(pending, "a dialog did not open")

    def create(self, **choices):
        def step(dialog):
            self.assertEqual(dialog.method, PCA)
            fill(dialog, **choices)
            return True

        self.window.show_sheet("data", ESTIMATION)
        with self.dialogs(step):
            self.window.analyze(PCA)
            self.wait()
        return self.window.project.runs[-1]

    def dialog_for(self, options=None, title=ESTIMATION):
        from trama_qt.analysis_dialog import AnalysisDialog
        project = self.window.project
        frame = project.tables[title].frame(mask_excluded=True)
        dialog = AnalysisDialog(self.window, frame, current=(PCA, dict(options or {})), only=PCA,
                                join_sources=project.join_sources(title), join_left=title)
        self.addCleanup(dialog.deleteLater)
        return dialog

    def edit_cell(self, title, row, column, value):
        self.window.show_sheet("data", title)
        model = self.window.sheet.model()
        self.assertTrue(model.setData(model.index(row, column), value))
        self.app.processEvents()
        self.wait()

    @staticmethod
    def scores(run):
        return run.result.tables[supp.SCORES_SHEET]

    # -- the dialog ----------------------------------------------------------------------------------------------
    def test_page_starts_off_and_a_recipe_without_the_option_gains_no_key(self):
        dialog = self.dialog_for()
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())][-1], "Supplementary")
        editor = dialog.pca_supplementary
        self.assertFalse(editor.enable.isChecked())
        self.assertFalse(editor.sheet.isEnabled())
        check_variables(dialog, VARIABLES)
        self.assertEqual(editor.mapping.rowCount(), 3)
        options = dialog.options()
        self.assertFalse(supp.OPTION_NAMES & set(options), options)
        old = {"Variables": VARIABLES, "Standardize": True}
        self.assertFalse(supp.OPTION_NAMES & set(self.dialog_for(old).options()))

    def test_identical_names_are_proposed_and_problems_are_highlighted(self):
        renamed = pd.read_csv(DATA / "nuove.csv").rename(columns={"Hard": "Durezza", "Weight": "Massa"})
        self.window.project.add_tables({"altre": renamed})
        dialog = self.dialog_for()
        check_variables(dialog, VARIABLES)
        editor = dialog.pca_supplementary
        editor.enable.setChecked(True)
        choose(editor.sheet, "altre")
        self.assertEqual(editor.current_map(), {"Durezza": "Durezza", "Massa": "Massa", "Luce": ""})
        self.assertEqual(editor.mapping.item(map_row(editor, "Luce"), 2).text(), "Not assigned")
        choose(editor.mapping.cellWidget(map_row(editor, "Luce"), 1), "Durezza")
        checks = [editor.mapping.item(row, 2).text() for row in range(3)]
        self.assertEqual(checks, ["Assigned twice", "OK", "Assigned twice"])
        self.assertFalse(editor.problem_note.isHidden())
        self.assertIn("Durezza", editor.problem_note.text())
        dialog.show()
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertEqual(dialog.error_field, supp.COLUMNS)
        self.assertIn('"Durezza" is assigned to both', dialog.banner.text())
        self.assertEqual(dialog.tabs.currentIndex(), dialog.tabs.count() - 1)
        self.assertIs(dialog.focusWidget(), editor.mapping.cellWidget(0, 1))
        choose(editor.mapping.cellWidget(map_row(editor, "Luce"), 1), "Light")
        self.assertFalse(dialog.banner.isVisible())
        dialog.accept()
        self.assertEqual(dialog.result[1][supp.COLUMNS], {"Durezza": "Durezza", "Massa": "Massa", "Luce": "Light"})

    def test_tab_enter_and_f1(self):
        dialog = self.dialog_for()
        fill(dialog)
        dialog.show()
        dialog.tabs.setCurrentIndex(dialog.tabs.count() - 1)
        self.app.processEvents()
        editor = dialog.pca_supplementary
        first = editor.mapping.cellWidget(0, 1)
        first.setFocus()
        self.app.processEvents()
        QTest.keyClick(first, Qt.Key.Key_Tab)
        self.assertIsNot(dialog.focusWidget(), first)
        # Enter in the map confirms the dialog (the default button), it never opens anything else.
        self.assertTrue(dialog.run_button.isDefault())
        editor.mapping.setFocus()
        QTest.keyClick(editor.mapping, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertIsNotNone(dialog.result)
        self.assertEqual(dialog.result[1][supp.COLUMNS], MAP)
        requests = []
        self.window.show_shortcuts = lambda: requests.append(True)
        other = self.dialog_for()
        other.show()
        other.activateWindow()
        other.tabs.setCurrentIndex(other.tabs.count() - 1)
        other.pca_supplementary.enable.setFocus()
        self.app.processEvents()
        QTest.keyClick(other.pca_supplementary.enable, Qt.Key.Key_F1)
        self.assertEqual(requests, [True])
        QTest.keyClick(other.pca_supplementary.enable, Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertFalse(other.isVisible())
        self.assertIsNone(other.result)

    def test_every_page_fits_light_and_dark(self):
        from trama_qt import theme
        dialog = self.dialog_for()
        fill(dialog)
        dialog.show()
        for dark in (False, True):
            theme.apply(self.app, dark=dark)
            self.app.processEvents()
            for index in range(dialog.tabs.count()):
                dialog.tabs.setCurrentIndex(index)
                self.app.processEvents()
                scroll = dialog.tabs.widget(index)
                self.assertEqual(scroll.horizontalScrollBar().maximum(), 0, (dark, dialog.tabs.tabText(index)))
            self.assertTrue(dialog.run_button.isVisible())

    def _emulated_screen(self, width, height, dpi):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        config = Path(folder.name) / "screen.json"
        config.write_text(json.dumps({"screens": [{
            "name": "s", "x": 0, "y": 0, "width": width, "height": height,
            "logicalDpi": dpi, "logicalBaseDpi": 96, "dpr": 1.0}]}), encoding="utf-8")
        script = (
            "import pandas as pd\n"
            "from PySide6.QtWidgets import QApplication\n"
            "app = QApplication(['scale'])\n"
            "from trama_qt import theme\n"
            "theme.load_fonts()\n"
            "theme.apply(app)\n"
            "from trama_qt.analysis_dialog import AnalysisDialog\n"
            f"frame = pd.read_csv({str(DATA / 'stima.csv')!r})\n"
            "saved = {'Variables': ['Durezza', 'Massa', 'Luce'], 'Standardize': True,\n"
            "         'Supplementary observations': True, 'Supplementary sheet': 'nuove',\n"
            "         'Supplementary columns': {'Durezza': 'Hard', 'Massa': 'Weight', 'Luce': 'Light'},\n"
            "         'Supplementary label column': 'ID', 'Show supplementary observations': True}\n"
            "dialog = AnalysisDialog(None, frame, current=('Principal component analysis', saved),\n"
            "                        only='Principal component analysis',\n"
            "                        join_sources={'nuove': ['ID', 'Light', 'Nota', 'Weight', 'Hard']}, join_left='stima')\n"
            "dialog.show()\n"
            "app.processEvents()\n"
            "screen = dialog.screen().availableGeometry()\n"
            "assert dialog.width() <= screen.width() and dialog.height() <= screen.height(), (dialog.size(), screen)\n"
            "assert dialog.run_button.isVisible()\n"
            "for index in range(dialog.tabs.count()):\n"
            "    dialog.tabs.setCurrentIndex(index)\n"
            "    app.processEvents()\n"
            "    scroll = dialog.tabs.widget(index)\n"
            "    assert scroll.horizontalScrollBar().maximum() == 0, (index, scroll.horizontalScrollBar().maximum())\n"
            "assert dialog.pca_supplementary.options()['Supplementary columns'] == saved['Supplementary columns']\n"
            "grid = dialog.pca_supplementary.mapping\n"
            "for row in range(grid.rowCount()):\n"
            "    box = grid.cellWidget(row, 1)\n"
            "    assert box.width() >= box.minimumSizeHint().width(), (row, box.geometry(), box.minimumSizeHint())\n"
            "    assert box.geometry().right() < grid.columnViewportPosition(2), (row, box.geometry(), grid.columnWidth(1))\n"
            "print(f'scale-dialog {dialog.width()}x{dialog.height()} screen {screen.width()}x{screen.height()}')\n")
        env = os.environ.copy()
        env.pop("QT_SCALE_FACTOR", None)
        env["QT_QPA_PLATFORM"] = f"offscreen:configfile={config.name}"
        project = str(Path(__file__).resolve().parents[1])
        env["PYTHONPATH"] = os.pathsep.join(filter(None, (project, env.get("PYTHONPATH"))))
        completed = subprocess.run([sys.executable, "-c", script], cwd=config.parent, env=env, capture_output=True,
                                   text=True, check=False)
        self.assertEqual(completed.returncode, 0, completed.stderr[-2000:])
        return completed.stdout.strip()

    def test_compact_and_emulated_one_and_a_half_scale_keep_the_controls(self):
        for size in ((1024, 768, 96), (1366, 768, 144)):
            self.assertIn("scale-dialog", self._emulated_screen(*size))

    # -- calculation ---------------------------------------------------------------------------------------------
    def test_menu_dialog_creates_the_oracle_projection(self):
        fits = supp.STATS["fits"]
        run = self.create()
        self.assertIsNone(run.calculation_error, run.calculation_error)
        self.assertEqual({key: run.options[key] for key in supp.OPTION_NAMES},
                         {supp.ENABLE: True, supp.SHEET: NEW, supp.COLUMNS: MAP, supp.LABEL: "ID", supp.GRAPH: True})
        table = self.scores(run)
        truth = expected(True)
        np.testing.assert_allclose(table[COMPONENTS].to_numpy(float)[:5], truth[COMPONENTS].to_numpy(float)[:5],
                                   rtol=1e-8, atol=1e-8)
        self.assertEqual(table["Label"].tolist(), truth["id"].tolist())
        self.assertEqual(supp.STATS["fits"], fits + 1)
        gids = [item.get_gid() for item in run.result.figure.axes[0].collections]
        self.assertIn(supp.SUPPLEMENTARY_GID, gids)
        self.assertEqual(self.errors, [])

    def test_editing_only_the_supplementary_sheet_reuses_the_fit_and_undo_redo(self):
        run = self.create()
        window = self.window
        eigen = run.result.tables["Explained variance"].copy()
        before = self.scores(run).copy()
        fits = supp.STATS["fits"]
        self.edit_cell(NEW, 2, 3, "35")  # Weight of E
        run = window.project.runs[0]
        self.assertEqual(supp.STATS["fits"], fits)
        pd.testing.assert_frame_equal(run.result.tables["Explained variance"], eigen)
        changed = self.scores(run).copy()
        self.assertNotAlmostEqual(changed.loc[3, "PC1"], before.loc[3, "PC1"])
        window.undo()
        self.wait()
        pd.testing.assert_frame_equal(self.scores(window.project.runs[0]), before)
        window.undo(redo=True)
        self.wait()
        pd.testing.assert_frame_equal(self.scores(window.project.runs[0]), changed)
        self.assertEqual(supp.STATS["fits"], fits)
        self.edit_cell(ESTIMATION, 0, 2, "12")
        self.assertEqual(supp.STATS["fits"], fits + 1)

    def test_saved_project_reopens_with_the_recipe_and_the_same_scores(self):
        run = self.create(standardize=False)
        recipe = dict(run.options)
        first = self.scores(run).copy()
        path = self.folder / "pca.alab"
        self.window.project.save(path)
        self.assertTrue(self.window.close_project())
        self.window.open_path(path)
        self.app.processEvents()
        project = self.window.project
        self.assertEqual(project.runs[0].options, recipe)
        self.window.open_sheet(("result", 0))
        self.wait()
        pd.testing.assert_frame_equal(self.scores(project.runs[0]), first, check_exact=False, rtol=1e-12, atol=1e-12)
        dialog = self.dialog_for(project.runs[0].options)
        self.assertEqual(dialog.pca_supplementary.options(), {key: recipe[key] for key in supp.OPTION_NAMES})

    def test_renamed_sheet_follows_and_a_lost_column_asks_for_a_new_map(self):
        run = self.create()
        window = self.window
        window.project.rename_sheet(("data", NEW), "ospiti")
        self.assertEqual(window.project.runs[0].options[supp.SHEET], "ospiti")
        # The worksheet is renamed through the project: the dialog now proposes the new title.
        dialog = self.dialog_for(window.project.runs[0].options)
        self.assertEqual(dialog.pca_supplementary.sheet.currentData(), "ospiti")
        # A column that disappears from the second sheet is shown as missing, and OK asks for another column.
        recipe = {**run.options, supp.SHEET: "ospiti", supp.COLUMNS: {**MAP, "Massa": "Peso"}}
        dialog = self.dialog_for(recipe)
        editor = dialog.pca_supplementary
        box = editor.mapping.cellWidget(map_row(editor, "Massa"), 1)
        self.assertEqual(box.currentData(), "Peso")
        self.assertIn("missing", box.currentText())
        self.assertEqual(editor.mapping.item(map_row(editor, "Massa"), 2).text(), "Column not found")
        dialog.show()
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertEqual(dialog.error_field, supp.COLUMNS)
        # A recipe whose sheet is gone keeps the title visible as missing.
        gone = self.dialog_for({**run.options, supp.SHEET: "sparito"})
        self.assertIn("missing", gone.pca_supplementary.sheet.currentText())
        gone.show()
        gone.accept()
        self.assertEqual(gone.error_field, supp.SHEET)

    def test_lost_sheet_in_a_saved_project_fails_on_the_sheet_field(self):
        from trama_qt.project import Project
        run = self.create()
        problem = Project.supplementary_problem(self.window.project, type("R", (), {
            "options": {**run.options, supp.SHEET: "sparito"}, "source": None, "title": ESTIMATION})())
        self.assertEqual(problem.field, supp.SHEET)
        self.assertIn("sparito", str(problem))

    def test_italian_dialog_and_result(self):
        run = self.create()
        set_language("it")
        dialog = self.dialog_for(run.options)
        self.assertEqual(dialog.tabs.tabText(dialog.tabs.count() - 1), "Supplementari")
        self.assertEqual(dialog.pca_supplementary.mapping.item(0, 2).text(), "OK")
        self.assertEqual(dialog.pca_supplementary.options()[supp.COLUMNS], MAP)
        self.window.open_sheet(("result", 0))
        self.wait()
        tabs = [self.window.result_tabs.tabText(i) for i in range(self.window.result_tabs.count())]
        self.assertIn("Punteggi supplementari", tabs)
        from trama_qt.result_tabs import result_cells
        shown = result_cells(PCA, supp.SCORES_SHEET, self.scores(run))
        self.assertEqual(shown["Status"].tolist()[0], "Proiettata")
        self.assertEqual(shown["Status"].tolist()[-1], 'Valore mancante in "Massa" (colonna "Weight")')


if __name__ == "__main__":
    unittest.main()
