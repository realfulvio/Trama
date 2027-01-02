"""Classica Qt integration for quadratic discrimination."""
import unittest
from unittest.mock import patch

import pandas as pd

from analisi import lda, qda
from analisi.field_error import FieldError
from tests import qda_adapter
from tests.test_qt_lda import _app, boxes, choose
from trama_qt.analysis_dialog import AnalysisDialog
from trama_qt.project import Project

from analisi.workbench import GROUPS
from trama_qt.classic_bar import MENU_LAYOUT, Submenu


class QuadraticMenuTests(unittest.TestCase):
    def test_after_linear_in_both_lists(self):
        menu = next(item for item in dict(MENU_LAYOUT)["Analyze"] if isinstance(item, Submenu) and "lda" in item.keys)
        self.assertEqual(menu.keys[menu.keys.index("lda") + 1:], ("qda", "rda"))
        self.assertEqual(tuple(GROUPS["Data Exploration and Summary"][-3:-1]),
                         ("Linear discriminant analysis", "Quadratic discriminant analysis"))


class QuadraticDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def dialog(self, *, rows=1, **options):
        frame, new = qda_adapter.frames()
        project = Project()
        frame = pd.concat([frame] * rows, ignore_index=True)
        frame["Third"] = frame.index
        project.add_tables({"stima": frame, "nuovi": new})
        dialog = AnalysisDialog(None, frame, current=(qda.METHOD, qda_adapter.recipe() | options),
                                join_sources=project.join_sources("stima"), join_left="stima")
        self.addCleanup(dialog.deleteLater)
        return dialog

    def test_existing_recipe_round_trip(self):
        dialog = self.dialog()
        editor = dialog.lda
        self.assertEqual(dialog.tabs.count(), 4)
        self.assertTrue(editor.linked.isEnabled())
        editor.linked.setChecked(False)
        editor.check(editor.options())
        self.assertEqual(editor.options(), qda_adapter.recipe())

    def test_third_predictor_only_disables_the_graph(self):
        editor = self.dialog(**{lda.SHEET: ""}).lda
        editor.linked.setChecked(True)
        editor.predictors.set_values(["X", "Y", "Third"])
        self.assertFalse(editor.linked.isEnabled())
        self.assertTrue(editor.linked.toolTip())
        self.assertNotIn(lda.LINKED, editor.options())
        editor.check(editor.options())
        editor.predictors.set_values(["X", "Y"])
        self.assertTrue(editor.options()[lda.LINKED])

    def test_duplicate_mapping(self):
        editor = self.dialog().lda
        choose(boxes(editor)["X"], "AltY")
        with self.assertRaises(FieldError) as error:
            editor.check(editor.options())
        self.assertEqual(error.exception.field, lda.COLUMNS)

    def test_stale_mapping_does_not_silently_change_inputs(self):
        editor = self.dialog(**{lda.COLUMNS: {"X": "Removed", "Y": "AltY"}}).lda
        with self.assertRaises(FieldError) as error:
            editor.check(editor.options())
        self.assertEqual(error.exception.field, lda.COLUMNS)

    def test_large_sheet_defers_counts_to_the_worker(self):
        with patch.object(lda, "row_counts", side_effect=AssertionError("synchronous scan")):
            editor = self.dialog(rows=800).lda
            editor.check(editor.options())
