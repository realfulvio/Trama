"""New observations of a K-means fit in the Qt window: dialog, map, calculation, recalculation, persistence.

Offscreen; skipped when PySide6 (or the Qt platform libraries) are missing. "stima" is the estimation sheet and
"nuovi" the rows assigned to its clusters (``tests/data/kmeans_new_observations``); the map is X → misura_x,
Y → misura_y, with the columns of "nuovi" in another order.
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

from analisi import kmeans_new_observations as new
from analisi.i18n import active_language, set_language

DATA = Path(__file__).parent / "data" / "kmeans_new_observations"
METHOD = "K-means clustering"
ESTIMATION, NEW = "stima", "nuovi"
VARIABLES = ["X", "Y"]
MAP = {"X": "misura_x", "Y": "misura_y"}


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


def fill(dialog, *, mapping=None, sheet=NEW, label="id", detail=False, on=True, scale="Unscaled"):
    """What a user does: the K-means variables and options, then the New observations page."""
    check_variables(dialog, VARIABLES)
    choose(dialog.controls["Column scaling"][1], scale)
    dialog.controls["Clusters"][1].setText("2")
    dialog.controls["Seed"][1].fixed.setChecked(True)
    dialog.controls["Seed"][1].number.setText("42")
    editor = dialog.kmeans_new
    editor.enable.setChecked(on)
    if sheet is not None:
        choose(editor.sheet, sheet)
    for name, column in (MAP if mapping is None else mapping).items():
        choose(editor.mapping.cellWidget(map_row(editor, name), 1), column)
    if label is not None:
        choose(editor.label, label)
    editor.graph.setChecked(detail)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class QtKmeansNewObservationsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        from trama_qt.window import MainWindow
        self.language = active_language()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.home = tempfile.TemporaryDirectory()  # K-means remembers fit settings in the preferences
        self.addCleanup(self.home.cleanup)
        patcher = mock.patch.dict(os.environ, {"HOME": self.home.name, "APPDATA": self.home.name,
                                               "XDG_CONFIG_HOME": self.home.name})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.window = MainWindow()
        self.errors = []
        self.window.error = lambda error: self.errors.append(str(error))
        self.window.show()
        self.addCleanup(self._close)
        self.app.processEvents()
        new.clear_cache()
        self.window.project.add_tables({ESTIMATION: pd.read_csv(DATA / "stima.csv"),
                                        NEW: pd.read_csv(DATA / "nuovi.csv")})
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

        def run(dialog):
            self.assertTrue(pending, f"unexpected dialog: {dialog.banner.text()}")
            if not pending.pop(0)(dialog):
                return AnalysisDialog.DialogCode.Rejected
            dialog.accept()
            return AnalysisDialog.DialogCode.Accepted if dialog.result else AnalysisDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", run):
            yield
        self.assertFalse(pending, "a dialog did not open")

    def create(self, **choices):
        def step(dialog):
            self.assertEqual(dialog.method, METHOD)
            fill(dialog, **choices)
            return True

        self.window.show_sheet("data", ESTIMATION)
        with self.dialogs(step):
            self.window.analyze(METHOD)
            self.wait()
        return self.window.project.runs[-1]

    def dialog_for(self, options=None, title=ESTIMATION):
        from trama_qt.analysis_dialog import AnalysisDialog
        project = self.window.project
        frame = project.tables[title].frame(mask_excluded=True)
        dialog = AnalysisDialog(self.window, frame, current=(METHOD, dict(options or {})), only=METHOD,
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
    def assigned(run):
        return run.result.tables[new.ASSIGNMENTS_SHEET]

    # -- the dialog ----------------------------------------------------------------------------------------------
    def test_page_starts_off_and_a_recipe_without_the_option_gains_no_key(self):
        dialog = self.dialog_for()
        tabs = [dialog.tabs.tabText(i) for i in range(dialog.tabs.count())]
        self.assertEqual(tabs[-1], "New observations")
        editor = dialog.kmeans_new
        self.assertFalse(editor.enable.isChecked())
        self.assertFalse(editor.sheet.isEnabled())
        self.assertFalse(editor.graph.isChecked())
        check_variables(dialog, VARIABLES)
        self.assertEqual(editor.mapping.rowCount(), 2)
        self.assertFalse(new.OPTION_NAMES & set(dialog.options()))
        old = {"Variables": VARIABLES, "Clusters": 2, "Seed": 42}
        self.assertFalse(new.OPTION_NAMES & set(self.dialog_for(old).options()))

    def test_model_selection_has_no_new_observations_page(self):
        from trama_qt.analysis_dialog import AnalysisDialog
        frame = self.window.project.tables[ESTIMATION].frame(mask_excluded=True)
        dialog = AnalysisDialog(self.window, frame, current=("K-means model selection", {}),
                                only="K-means model selection",
                                join_sources=self.window.project.join_sources(ESTIMATION), join_left=ESTIMATION)
        self.addCleanup(dialog.deleteLater)
        self.assertIsNone(dialog.kmeans_new)

    def test_identical_names_are_proposed_and_problems_are_highlighted(self):
        renamed = pd.read_csv(DATA / "nuovi.csv").rename(columns={"misura_x": "X"})
        self.window.project.add_tables({"altri": renamed})
        dialog = self.dialog_for()
        check_variables(dialog, VARIABLES)
        editor = dialog.kmeans_new
        editor.enable.setChecked(True)
        choose(editor.sheet, "altri")
        self.assertEqual(editor.current_map(), {"X": "X", "Y": ""})
        self.assertEqual(editor.mapping.item(map_row(editor, "Y"), 2).text(), "Not assigned")
        choose(editor.mapping.cellWidget(map_row(editor, "Y"), 1), "X")
        self.assertEqual([editor.mapping.item(row, 2).text() for row in range(2)], ["Assigned twice"] * 2)
        self.assertFalse(editor.problem_note.isHidden())
        dialog.show()
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertEqual(dialog.error_field, new.COLUMNS)
        self.assertIn('"X" is assigned to both', dialog.banner.text())
        self.assertEqual(dialog.tabs.currentIndex(), dialog.tabs.count() - 1)
        self.assertIs(dialog.focusWidget(), editor.mapping.cellWidget(0, 1))
        choose(editor.mapping.cellWidget(map_row(editor, "Y"), 1), "misura_y")
        dialog.accept()
        self.assertEqual(dialog.result[1][new.COLUMNS], {"X": "X", "Y": "misura_y"})

    def test_tab_enter_and_f1(self):
        dialog = self.dialog_for()
        fill(dialog)
        dialog.show()
        dialog.tabs.setCurrentIndex(dialog.tabs.count() - 1)
        self.app.processEvents()
        editor = dialog.kmeans_new
        first = editor.mapping.cellWidget(0, 1)
        first.setFocus()
        self.app.processEvents()
        QTest.keyClick(first, Qt.Key.Key_Tab)
        self.assertIsNot(dialog.focusWidget(), first)
        self.assertTrue(dialog.run_button.isDefault())
        editor.mapping.setFocus()
        QTest.keyClick(editor.mapping, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertIsNotNone(dialog.result)
        self.assertEqual(dialog.result[1][new.COLUMNS], MAP)
        requests = []
        self.window.show_shortcuts = lambda: requests.append(True)
        other = self.dialog_for()
        other.show()
        other.activateWindow()
        other.tabs.setCurrentIndex(other.tabs.count() - 1)
        other.kmeans_new.enable.setFocus()
        self.app.processEvents()
        QTest.keyClick(other.kmeans_new.enable, Qt.Key.Key_F1)
        self.assertEqual(requests, [True])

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
            "saved = {'Variables': ['X', 'Y'], 'Clusters': 2, 'Seed': 42, 'Column scaling': 'Standardized',\n"
            "         'Assign new observations': True, 'New observations sheet': 'nuovi',\n"
            "         'New observations columns': {'X': 'misura_x', 'Y': 'misura_y'},\n"
            "         'New observations label column': 'id', 'Report distances to every cluster': True}\n"
            "dialog = AnalysisDialog(None, frame, current=('K-means clustering', saved), only='K-means clustering',\n"
            "                        join_sources={'nuovi': ['id', 'misura_y', 'misura_x']}, join_left='stima')\n"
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
            "assert dialog.kmeans_new.options()['New observations columns'] == saved['New observations columns']\n"
            "grid = dialog.kmeans_new.mapping\n"
            "for row in range(grid.rowCount()):\n"
            "    box = grid.cellWidget(row, 1)\n"
            "    assert box.width() >= box.minimumSizeHint().width(), (row, box.geometry(), box.minimumSizeHint())\n"
            "    assert box.geometry().right() < grid.columnViewportPosition(2), (row, box.geometry())\n"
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
    def test_menu_dialog_creates_the_oracle_assignment(self):
        fits = new.STATS["fits"]
        run = self.create(scale="Standardized")
        self.assertIsNone(run.calculation_error, run.calculation_error)
        self.assertEqual({key: run.options[key] for key in new.OPTION_NAMES},
                         {new.ENABLE: True, new.SHEET: NEW, new.COLUMNS: MAP, new.LABEL: "id", new.DETAIL: False})
        truth = pd.read_csv(DATA / "atteso.csv", keep_default_na=False)
        truth = truth[truth["scala"] == "standardizzata"].reset_index(drop=True)
        table = self.assigned(run)
        good = (truth["stato"] != "mancante").to_numpy()
        np.testing.assert_allclose(table["Distance"].to_numpy(float)[good], truth["distanza"][good].astype(float),
                                   rtol=1e-10, atol=1e-10)
        self.assertEqual(table["Label"].tolist(), truth["id"].tolist())
        self.assertEqual(new.STATS["fits"], fits + 1)
        self.assertEqual(self.errors, [])
        self.window.open_sheet(("result", 0))
        self.wait()
        tabs = [self.window.result_tabs.tabText(i) for i in range(self.window.result_tabs.count())]
        self.assertIn(new.ASSIGNMENTS_SHEET, tabs)

    def test_editing_only_the_new_sheet_reuses_the_fit_and_undo_redo(self):
        run = self.create(scale="Standardized")
        window = self.window
        centers = run.result.tables["Centers (fitting scale)"].copy()
        before = self.assigned(run).copy()
        fits = new.STATS["fits"]
        self.edit_cell(NEW, 2, 2, "-3")  # misura_x of "scala": it moves to the other cluster
        run = window.project.runs[0]
        self.assertEqual(new.STATS["fits"], fits)
        pd.testing.assert_frame_equal(run.result.tables["Centers (fitting scale)"], centers)
        changed = self.assigned(run).copy()
        self.assertNotEqual(changed.loc[3, "Cluster"], before.loc[3, "Cluster"])
        window.undo()
        self.wait()
        pd.testing.assert_frame_equal(self.assigned(window.project.runs[0]), before)
        window.undo(redo=True)
        self.wait()
        pd.testing.assert_frame_equal(self.assigned(window.project.runs[0]), changed)
        self.assertEqual(new.STATS["fits"], fits)
        self.edit_cell(ESTIMATION, 0, 1, "-4")
        self.assertEqual(new.STATS["fits"], fits + 1)

    def test_saved_project_reopens_with_the_recipe_and_the_same_assignment(self):
        run = self.create(detail=True)
        recipe = dict(run.options)
        first = self.assigned(run).copy()
        path = self.folder / "kmeans.alab"
        self.window.project.save(path)
        self.assertEqual(json.loads(Path(path).read_text(encoding="utf-8"))["version"], 42)
        self.assertTrue(self.window.close_project())
        self.window.open_path(path)
        self.app.processEvents()
        project = self.window.project
        self.assertEqual(project.runs[0].options, recipe)
        self.window.open_sheet(("result", 0))
        self.wait()
        pd.testing.assert_frame_equal(self.assigned(project.runs[0]), first)
        self.assertIn(new.DISTANCES_SHEET, project.runs[0].result.tables)
        dialog = self.dialog_for(project.runs[0].options)
        self.assertEqual(dialog.kmeans_new.options(), {key: recipe[key] for key in new.OPTION_NAMES})

    def test_renamed_sheet_follows_and_a_lost_column_asks_for_a_new_map(self):
        run = self.create()
        window = self.window
        window.project.rename_sheet(("data", NEW), "ospiti")
        self.assertEqual(window.project.runs[0].options[new.SHEET], "ospiti")
        dialog = self.dialog_for(window.project.runs[0].options)
        self.assertEqual(dialog.kmeans_new.sheet.currentData(), "ospiti")
        recipe = {**run.options, new.SHEET: "ospiti", new.COLUMNS: {**MAP, "Y": "peso"}}
        dialog = self.dialog_for(recipe)
        editor = dialog.kmeans_new
        box = editor.mapping.cellWidget(map_row(editor, "Y"), 1)
        self.assertEqual(box.currentData(), "peso")
        self.assertIn("missing", box.currentText())
        self.assertEqual(editor.mapping.item(map_row(editor, "Y"), 2).text(), "Column not found")
        dialog.show()
        dialog.accept()
        self.assertIsNone(dialog.result)
        self.assertEqual(dialog.error_field, new.COLUMNS)
        gone = self.dialog_for({**run.options, new.SHEET: "sparito"})
        self.assertIn("missing", gone.kmeans_new.sheet.currentText())
        gone.show()
        gone.accept()
        self.assertEqual(gone.error_field, new.SHEET)

    def test_deleted_source_is_diagnosed_on_the_sheet_field(self):
        from trama_qt.project import Project
        run = self.create()
        problem = Project.new_observations_problem(self.window.project, type("R", (), {
            "options": {**run.options, new.SHEET: "sparito"}, "source": None, "title": ESTIMATION})())
        self.assertEqual(problem.field, new.SHEET)
        self.assertIn("sparito", str(problem))
        same = Project.new_observations_problem(self.window.project, type("R", (), {
            "options": {**run.options, new.SHEET: ESTIMATION}, "source": None, "title": ESTIMATION})())
        self.assertEqual(same.field, new.SHEET)

    def test_italian_dialog_and_result(self):
        run = self.create(detail=True)
        set_language("it")
        dialog = self.dialog_for(run.options)
        self.assertEqual(dialog.tabs.tabText(dialog.tabs.count() - 1), "Nuove osservazioni")
        self.assertEqual(dialog.kmeans_new.mapping.item(0, 2).text(), "OK")
        self.assertEqual(dialog.kmeans_new.options()[new.COLUMNS], MAP)
        self.window.open_sheet(("result", 0))
        self.wait()
        tabs = [self.window.result_tabs.tabText(i) for i in range(self.window.result_tabs.count())]
        self.assertIn("Assegnazione delle nuove osservazioni", tabs)
        from trama_qt.result_tabs import result_cells, result_labels
        shown = result_cells(METHOD, new.ASSIGNMENTS_SHEET, self.assigned(run))
        self.assertEqual(shown["Status"].tolist()[:4], ["Assegnata", "Assegnata", "Assegnata", "Pari"])
        self.assertEqual(shown["Status"].tolist()[4], 'Valore mancante in "X" (colonna "misura_x")')
        caption, headers = result_labels(METHOD, new.DISTANCES_SHEET, run.result.tables[new.DISTANCES_SHEET])
        self.assertEqual(caption, "Distanze delle nuove osservazioni")
        self.assertEqual(headers["Distance to cluster 2"], "Distanza dal gruppo 2")
        rule = result_cells(METHOD, new.RULE_SHEET, run.result.tables[new.RULE_SHEET])
        self.assertIn("Regola di assegnazione", rule.index)
        self.assertEqual(rule.loc["Distanza", "Value"], "Euclidea (non al quadrato)")


if __name__ == "__main__":
    unittest.main()
