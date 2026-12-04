"""Canonical correlation in the Qt window: dialog, calculation, projection sheet, graph, rename and persistence.

Offscreen; skipped when PySide6 (or the Qt platform libraries) are missing. The data are the delivered oracle cases
(``tests/data/canonical_correlation``); the delivered verifier runs on the tables of the window.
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

from analisi import canonical_correlation as cca
from analisi.i18n import active_language, set_language

sys.path.insert(0, str(Path(__file__).parent))
import canonical_adapter  # noqa: E402

DATA = canonical_adapter.DATA
VERIFIER = DATA.parent / "verifica.py"
SHEETS = {"stima": "stima", "proiezione": "proiezione", "singolare": "singolare"}


def sheet_frame(name):
    return pd.read_csv(DATA / f"{name}.csv", keep_default_na=True)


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


def fill(dialog, recipe):
    """What a user does in the dialog to write ``recipe``."""
    editor = dialog.canonical
    editor.y.set_values([])
    editor.x.set_values(recipe[cca.X_VARIABLES])
    editor.y.set_values(recipe[cca.Y_VARIABLES])
    choose(editor.labels, recipe.get(cca.ROW_LABELS) or "")
    choose(editor.pairs, recipe.get(cca.PAIRS, 0))
    editor.scores.setChecked(bool(recipe.get(cca.SCORES, True)))
    editor.graph.setChecked(bool(recipe.get(cca.GRAPH)))
    if recipe.get(cca.GRAPH):
        choose(editor.graph_pair, recipe.get(cca.GRAPH_PAIR, 1))
    if recipe.get(cca.SHEET):
        choose(editor.sheet, recipe[cca.SHEET])
        for name, column in recipe[cca.COLUMNS].items():
            for row in range(editor.mapping.rowCount()):
                if editor.mapping.item(row, 0).text() == name:
                    choose(editor.mapping.cellWidget(row, 2), column)
        if recipe.get(cca.SHEET_LABELS):
            choose(editor.sheet_labels, recipe[cca.SHEET_LABELS])


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class QtCanonicalTests(unittest.TestCase):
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
        cca.clear_cache()
        self.window.project.add_tables({title: sheet_frame(name) for title, name in SHEETS.items()})
        self.window.project.dirty = False
        self.app.processEvents()

    def _close(self):
        set_language(self.language)
        for session in self.window.sessions:
            session.project.dirty = False
        self.window.close()
        self.window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def wait(self, timeout=120):
        end = time.monotonic() + timeout
        while self.window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.02)
        self.app.processEvents()
        self.assertIsNone(self.window.job, "calculation still running")

    @contextmanager
    def dialogs(self, *steps):
        """Answer the analysis dialogs that open, in order: each step returns True to press Run, False to cancel."""
        from trama_qt.analysis_dialog import AnalysisDialog
        pending = list(steps)

        def run(dialog):
            self.assertTrue(pending, f"unexpected dialog: {dialog.banner.text()}")
            step = pending.pop(0)
            if not step(dialog):
                return AnalysisDialog.DialogCode.Rejected
            dialog.accept()
            return AnalysisDialog.DialogCode.Accepted if dialog.result else AnalysisDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", run):
            yield
        self.assertFalse(pending, "a dialog did not open")

    def create(self, case="stima", **extra):
        """A delivered case through the dialog; ``extra`` changes the recipe. Returns the run."""
        recipe = {**canonical_adapter.recipe(case), **extra}
        window = self.window
        window.show_sheet("data", case)

        def step(dialog):
            self.assertEqual(dialog.method, cca.METHOD)
            fill(dialog, recipe)
            return True

        with self.dialogs(step):
            window.analyze(cca.METHOD)
            self.wait()
        run = window.project.runs[-1]
        self.assertIsNone(run.calculation_error, run.calculation_error)
        self.assertEqual(window.selected, ("result", len(window.project.runs) - 1))
        return run

    def dialog_for(self, run=None, title="stima"):
        from trama_qt.analysis_dialog import AnalysisDialog
        project = self.window.project
        frame = project.tables[title].frame(mask_excluded=True)
        dialog = AnalysisDialog(self.window, frame, current=(cca.METHOD, dict(run.options) if run else {}),
                                join_sources=project.join_sources(title), join_left=title)
        self.addCleanup(dialog.deleteLater)
        return dialog

    def edit_cell(self, title, row, column, value):
        window = self.window
        window.show_sheet("data", title)
        model = window.sheet.model()
        self.assertTrue(model.setData(model.index(row, column), value))
        self.app.processEvents()
        self.wait()

    @staticmethod
    def table(run, name):
        return run.result.tables[name]

    def refused(self, case, recipe):
        """Run ``recipe`` on ``case`` through the dialog; returns (banner, field, page) of the refusal."""
        window = self.window
        window.show_sheet("data", case)
        banners = []

        def step(dialog):
            fill(dialog, recipe)
            return True

        def again(dialog):
            banners.append((dialog.banner.text(), dialog.error_field, dialog.tabs.currentIndex()))
            return False

        runs = len(window.project.runs)
        with self.dialogs(step, again):
            window.analyze(cca.METHOD)
            self.wait()
        self.assertEqual(len(window.project.runs), runs)  # refused: no result, the dialog opens again
        return banners[0]

    # -- menu and dialog -------------------------------------------------------------------------------------------
    def test_menu_entry_and_method_tree_in_both_languages(self):
        from analisi.workbench import GROUPS
        from trama_qt.classic_bar import MENUS
        from trama_qt.labels import method_label
        analyze = dict(MENUS)["Analyze"]
        self.assertEqual(analyze.index("canonical_correlation"), analyze.index("partial_correlation") + 1)
        group = GROUPS["Data Exploration and Summary"]
        self.assertEqual(group.index(cca.METHOD), group.index("Partial correlation") + 1)
        self.window.show_sheet("data", "stima")
        self.app.processEvents()
        action = self.window.actions["canonical_correlation"]
        self.assertTrue(action.isEnabled())
        self.assertEqual(action.text(), "Canonical correlation…")
        set_language("it")
        self.assertEqual(method_label(cca.METHOD), "Correlazione canonica")

    def test_dialog_pages_roles_and_disjoint_sets(self):
        dialog = self.dialog_for()
        editor = dialog.canonical
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Data", "Options", "Projection"])
        self.assertNotIn("id", editor.x.names())  # text column: not offered
        self.assertEqual(editor.x.names(), ["X1", "X2", "X3", "Y1", "Y2"])
        editor.x.set_values(["X3", "X1", "X2"])
        editor.y.set_values(["Y2", "Y1"])
        self.assertIn("X: X3, X1, X2. Y: Y2, Y1. Canonical pairs: 2.", editor.roles.text())
        self.assertIn("Complete rows: 94", editor.roles.text())
        self.assertEqual([editor.pairs.itemData(i) for i in range(editor.pairs.count())], [0, 1, 2])
        # Ticking in Y a column of X moves it: the two sets never overlap in the dialog.
        editor.y.set_values(["Y2", "Y1", "X1"])
        self.assertEqual(editor.x.values(), ["X3", "X2"])
        self.assertEqual(editor.y.values(), ["Y2", "Y1", "X1"])
        # Up and Down reorder the set; the order is the recipe's.
        editor.x.list.setCurrentRow(editor.x.names().index("X2"))
        editor.x.up.click()
        editor.x.up.click()
        self.assertEqual(editor.x.values(), ["X2", "X3"])
        options = editor.options()
        self.assertEqual(options[cca.X_VARIABLES], ["X2", "X3"])
        self.assertEqual(options[cca.Y_VARIABLES], ["Y2", "Y1", "X1"])
        self.assertEqual(options[cca.PAIRS], 0)

    def test_enter_confirms_and_internal_buttons_are_not_default(self):
        from PySide6.QtWidgets import QPushButton
        dialog = self.dialog_for()
        dialog.show()
        self.app.processEvents()
        fill(dialog, canonical_adapter.recipe("stima"))
        for button in dialog.findChildren(QPushButton):
            if button is not dialog.run_button and button.text() != "Cancel":
                self.assertFalse(button.autoDefault(), button.text())
        dialog.canonical.x.list.setFocus()
        QTest.keyClick(dialog.canonical.x.list, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertIsNotNone(dialog.result)
        self.assertEqual(dialog.result[1][cca.X_VARIABLES], ["X1", "X2", "X3"])

    def test_tab_leaves_every_page(self):
        from PySide6.QtWidgets import QPushButton
        dialog = self.dialog_for()
        dialog.show()
        fill(dialog, {**canonical_adapter.recipe("stima"), cca.GRAPH: True})
        self.app.processEvents()
        editor = dialog.canonical
        firsts = {0: editor.x.list, 1: editor.pairs, 2: editor.sheet}
        for index, first in firsts.items():
            dialog.tabs.setCurrentIndex(index)
            self.app.processEvents()
            first.setFocus()
            reached = []
            for _ in range(40):
                QTest.keyClick(self.app.focusWidget(), Qt.Key.Key_Tab)
                self.app.processEvents()
                reached.append(self.app.focusWidget())
            self.assertTrue(any(w is dialog.run_button for w in reached), f"Tab never leaves page {index}")
            self.assertTrue(any(isinstance(w, QPushButton) and w.text() == "Cancel" for w in reached), index)

    def test_every_page_fits_light_and_dark(self):
        from trama_qt import theme
        dialog = self.dialog_for()
        fill(dialog, {**canonical_adapter.recipe("stima"), cca.GRAPH: True})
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
        theme.apply(self.app, dark=False)

    def _emulated_screen(self, width, height, dpi):
        """Offscreen screen. 96 dpi is 100%; 144 dpi is the 150% emulation. Every page must fit."""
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
            "saved = {'X variables': ['X1', 'X2', 'X3'], 'Y variables': ['Y1', 'Y2'], 'Row labels': 'id',\n"
            "         'Show graph': True, 'Graph pair': 2, 'Projection sheet': 'proiezione',\n"
            "         'Projection columns': {'X1': 'A1', 'X2': 'A2', 'X3': 'A3', 'Y1': 'B1', 'Y2': 'B2'}}\n"
            "dialog = AnalysisDialog(None, frame, current=('Canonical correlation', saved),\n"
            "                        only='Canonical correlation',\n"
            "                        join_sources={'proiezione': ['id', 'B2', 'A3', 'A1', 'B1', 'A2']},\n"
            "                        join_left='stima')\n"
            "dialog.show()\n"
            "app.processEvents()\n"
            "screen = dialog.screen().availableGeometry()\n"
            "assert dialog.width() <= screen.width() and dialog.height() <= screen.height(), (dialog.size(), screen)\n"
            "assert dialog.run_button.isVisible()\n"
            "assert dialog.run_button.width() >= dialog.run_button.sizeHint().width() - 4\n"
            "for index in range(dialog.tabs.count()):\n"
            "    dialog.tabs.setCurrentIndex(index)\n"
            "    app.processEvents()\n"
            "    scroll = dialog.tabs.widget(index)\n"
            "    assert scroll.horizontalScrollBar().maximum() == 0, (index, scroll.horizontalScrollBar().maximum())\n"
            "editor = dialog.canonical\n"
            "for button in (editor.x.up, editor.x.down, editor.y.up, editor.y.down):\n"
            "    assert button.width() >= button.sizeHint().width() - 4, button.text()\n"
            "for row in range(editor.mapping.rowCount()):\n"
            "    box = editor.mapping.cellWidget(row, 2)\n"
            "    assert box.width() >= box.minimumSizeHint().width() - 4, (row, box.width())\n"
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
        for size in ((1024, 768, 96), (1366, 768, 144), (1600, 1000, 96)):
            self.assertIn("scale-dialog", self._emulated_screen(*size))

    # -- the oracle, from the window ---------------------------------------------------------------------------------
    def test_dialog_creates_the_oracle_results_and_the_verifier_passes(self):
        run = self.create("stima")
        banner, field, page = self.refused("singolare", canonical_adapter.recipe("singolare"))
        self.assertEqual((field, page), (cca.X_VARIABLES, 0))
        self.assertIn("CopiaX1", banner)
        target = self.folder / "risultato.json"
        target.write_text(json.dumps(canonical_adapter.cases(run.result, banner), ensure_ascii=False),
                          encoding="utf-8")
        completed = subprocess.run([sys.executable, str(VERIFIER), str(target)], capture_output=True, text=True,
                                   check=False)
        self.assertEqual(completed.returncode, 0, completed.stderr + completed.stdout)
        self.assertIn("PASS: 3 casi", completed.stdout)
        self.assertEqual(list(run.result.tables), [cca.SUMMARY, cca.CORRELATIONS, cca.WEIGHTS, cca.STRUCTURE,
                                                   cca.CROSS, cca.REDUNDANCY, cca.SCORE_TABLE, cca.PROJECTED_TABLE,
                                                   cca.MAPPING_TABLE, cca.NOTES])
        self.assertEqual(self.window.selected, ("data", "singolare"))

    def test_refusals_name_the_field_before_any_result(self):
        fits = cca.STATS["fits"]
        recipe = canonical_adapter.recipe("singolare")
        cases = (
            ({**recipe, cca.X_VARIABLES: ["X1", "X2"], cca.Y_VARIABLES: ["Y1", "Y2"],
              cca.SHEET: "proiezione", cca.COLUMNS: {"X1": "A1", "X2": "A1", "Y1": "B1", "Y2": "B2"}},
             cca.COLUMNS, 2, "mappa_duplicata"),
            ({**recipe, cca.X_VARIABLES: ["X1"], cca.Y_VARIABLES: ["Y1", "Y2"]}, cca.X_VARIABLES, 0, "few"),
        )
        dialog = self.dialog_for(title="singolare")
        dialog.show()
        for options, field, page, code in cases:
            with self.subTest(code=code):
                fill(dialog, options)
                dialog.tabs.setCurrentIndex(1)
                dialog.accept()
                self.assertIsNone(dialog.result)
                self.assertTrue(dialog.banner.isVisible())
                self.assertEqual((dialog.error_field, dialog.tabs.currentIndex()), (field, page),
                                 dialog.banner.text())
                self.assertEqual(canonical_adapter.error_code(dialog.banner.text()), code)
        self.assertEqual(cca.STATS["fits"], fits)

    def test_every_stored_digit_is_on_screen(self):
        run = self.create("stima")
        window = self.window
        index = window.project.runs.index(run)
        window.open_sheet(("result", index))
        tables = run.result.tables
        for title, column_name in ((cca.CORRELATIONS, "Canonical correlation"), (cca.WEIGHTS, "Pair 1")):
            window.result_tabs.setCurrentIndex(list(tables).index(title))
            model = window.result_tabs.currentWidget().model()
            frame = tables[title]
            column = list(frame.columns).index(column_name) + 1
            for row in range(len(frame)):
                value = float(frame[column_name].iloc[row])
                shown = model.display_text(row, column)
                self.assertEqual(float(shown), value, (title, shown, value))

    # -- what fits again and what does not ---------------------------------------------------------------------------
    def test_editing_only_the_projection_sheet_does_not_fit_again(self):
        run = self.create("stima")
        fits = cca.STATS["fits"]
        weights = self.table(run, cca.WEIGHTS).copy()
        before = self.table(run, cca.PROJECTED_TABLE)["U1"].tolist()
        self.edit_cell("proiezione", 2, 3, "0.4")  # s3: A1 was empty
        run = self.window.project.runs[-1]
        table = self.table(run, cca.PROJECTED_TABLE)
        self.assertEqual(table["Status"].tolist(), [cca.PROJECTED] * 4)
        np.testing.assert_array_equal(np.array(before, dtype=float)[[0, 1, 3]],
                                      table["U1"].to_numpy(dtype=float)[[0, 1, 3]])
        pd.testing.assert_frame_equal(self.table(run, cca.WEIGHTS), weights)
        self.edit_cell("proiezione", 0, 1, "")  # s1: B2 emptied
        row = self.table(self.window.project.runs[-1], cca.PROJECTED_TABLE).iloc[0]
        self.assertEqual(row["Status"], cca.MISSING_VALUE)
        self.assertEqual(row["Reason"], "Missing value in B2 (Y2)")
        self.assertTrue(np.isnan(float(row["V1"])))
        self.assertEqual(cca.STATS["fits"], fits)
        self.assertFalse(self.errors)

    def test_editing_the_estimation_sheet_fits_once_and_updates_the_projection(self):
        run = self.create("stima")
        window = self.window
        fits = cca.STATS["fits"]
        projected = lambda: self.table(window.project.runs[-1], cca.PROJECTED_TABLE)["U1"].tolist()  # noqa: E731
        before = projected()
        self.edit_cell("stima", 0, 1, "3.5")  # r001: X1
        self.assertEqual(cca.STATS["fits"], fits + 1)
        changed = projected()
        self.assertNotEqual(before[0], changed[0])
        window.undo()
        self.wait()
        np.testing.assert_array_equal(projected(), before)
        self.assertEqual(cca.STATS["fits"], fits + 1)  # undo is answered by the cache
        self.assertFalse(self.errors)
        del run

    def test_graph_of_the_chosen_pair_with_projected_rows(self):
        run = self.create("stima", **{cca.GRAPH: True, cca.GRAPH_PAIR: 2})
        fits = cca.STATS["fits"]
        window = self.window
        index = window.project.runs.index(run)
        window.open_sheet(("graph", index))
        self.wait()
        figure = window.project.runs[index].result.figure
        axes = figure.axes[0]
        gids = {str(artist.get_gid()): artist for artist in axes.collections}
        estimation = gids[cca.ESTIMATION_GID].get_offsets()
        np.testing.assert_allclose(np.asarray(estimation)[0], self.table(run, cca.SCORE_TABLE)
                                   .query("Status == 'Used'")[["U2", "V2"]].to_numpy(dtype=float)[0], rtol=0, atol=0)
        self.assertEqual(len(gids[cca.PROJECTION_GID].get_offsets()), 3)
        self.assertIn("pair 2", axes.get_title())
        self.assertEqual(cca.STATS["fits"], fits)

    def test_renaming_the_projection_sheet_keeps_the_dependency(self):
        run = self.create("stima")
        window = self.window
        index = window.project.runs.index(run)
        window.project.rename_sheet(("data", "proiezione"), "nuove righe")
        self.app.processEvents()
        self.wait()
        self.assertEqual(window.project.runs[index].options[cca.SHEET], "nuove righe")
        fits = cca.STATS["fits"]
        self.edit_cell("nuove righe", 0, 3, "1.2")
        self.assertEqual(self.table(window.project.runs[index], cca.PROJECTED_TABLE)["Status"].iloc[0],
                         cca.PROJECTED)
        self.assertEqual(cca.STATS["fits"], fits)

    # -- save, close, reopen ----------------------------------------------------------------------------------------
    def test_recipe_survives_save_close_and_reopen_with_identical_tables(self):
        run = self.create("stima", **{cca.GRAPH: True, cca.GRAPH_PAIR: 1})
        recipe = dict(run.options)
        first = {name: frame.copy() for name, frame in run.result.tables.items()}
        path = self.folder / "canonica.alab"
        window = self.window
        window.project.save(path)
        self.assertTrue(window.close_project())
        window.open_path(path)
        self.app.processEvents()
        project = window.project
        self.assertEqual(project.runs[0].options, recipe)
        window.open_sheet(("result", 0))
        self.wait()
        again = project.runs[0].result.tables
        self.assertEqual(list(again), list(first))
        for name, frame in first.items():
            if name in (cca.SCORE_TABLE, cca.PROJECTED_TABLE):
                frame = frame.drop(columns=["Row identity"])
                other = again[name].drop(columns=["Row identity"])
            else:
                other = again[name]
            pd.testing.assert_frame_equal(other, frame, check_exact=True, obj=name)
        dialog = self.dialog_for(project.runs[0])
        self.assertEqual(dialog.canonical.options(), recipe)

    # -- language ---------------------------------------------------------------------------------------------------
    def test_italian_dialog_and_result(self):
        run = self.create("stima")
        set_language("it")
        window = self.window
        dialog = self.dialog_for(run)
        self.assertEqual(dialog.heading.text(), "Correlazione canonica")
        self.assertEqual([dialog.tabs.tabText(i) for i in range(dialog.tabs.count())],
                         ["Dati", "Opzioni", "Proiezione"])
        self.assertEqual(dialog.canonical.options(), run.options)
        index = window.project.runs.index(run)
        window.open_sheet(("result", index))
        self.wait()
        tabs = [window.result_tabs.tabText(i) for i in range(window.result_tabs.count())]
        self.assertIn("Pesi standardizzati", tabs)
        self.assertNotIn("Standardized weights", tabs)
        window.result_tabs.setCurrentIndex(list(run.result.tables).index(cca.WEIGHTS))
        model = window.result_tabs.currentWidget().model()
        headers = [model.headerData(c, Qt.Orientation.Horizontal) for c in range(model.columnCount())]
        self.assertIn("Coppia 1", headers)
        self.assertIn("Blocco", headers)
        window.result_tabs.setCurrentIndex(list(run.result.tables).index(cca.PROJECTED_TABLE))
        model = window.result_tabs.currentWidget().model()
        texts = [model.display_text(row, c) for row in range(model.rowCount()) for c in range(model.columnCount())]
        self.assertIn("Proiettata", texts)
        self.assertIn("Valore mancante in A1 (X1)", texts)


if __name__ == "__main__":
    unittest.main()
