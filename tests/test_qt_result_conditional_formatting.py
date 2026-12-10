"""End-to-end Qt verification for Result Table Conditional Formatting (Package 02)."""

from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from analisi.data import Dataset, load_workspace, project_document, save_project
from analisi.i18n import active_language, set_language
from analisi.result_conditional_formatting import (
    BETWEEN,
    CONTAINS_TEXT,
    FORMULA_ERROR,
    GREATER_EQUAL,
    GREATER_THAN,
    IS_EMPTY,
    LESS_EQUAL,
    LESS_THAN,
    NUM_EQUAL,
    RESULT_CONDITIONAL_FORMATTING,
    TEXT_EQUALS,
    ResultConditionalRule,
    compile_table_rules,
    is_empty_value,
    match_compiled,
    numeric_value,
    rule_matches,
    rule_status,
)
from analisi.workbench import Result
from analisi.worksheet_number_format import FIXED
from trama_qt import theme
from trama_qt.project import Run

try:
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QBrush, QColor, QFont, QImage
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QDialog
except ImportError:
    QApplication = None


def _app():
    app = QApplication.instance() or QApplication(["trama-qt-rcf-tests", "-platform", "offscreen"])
    theme.load_fonts()
    theme.apply(app)
    return app


def _synthetic_valori_frame():
    return pd.DataFrame({
        "ID": ["L", "H", "E", "T", "M", "V"],
        "p": pd.Series(
            [0.049999999999999996, 0.05000000000000001, 0.05, "0.05", None, None],
            dtype=object,
        ),
        "Esito": [
            "OK",
            "OK",
            "OK",
            "Avviso: gruppi piccoli",
            "Avviso",
            "",
        ],
    })


def _cell_roles(model, row, col):
    idx = model.index(row, col)
    bg = model.data(idx, Qt.ItemDataRole.BackgroundRole)
    fg = model.data(idx, Qt.ItemDataRole.ForegroundRole)
    font = model.data(idx, Qt.ItemDataRole.FontRole)
    bg_hex = bg.color().name().lower() if isinstance(bg, QBrush) and bg.style() != Qt.BrushStyle.NoBrush else None
    fg_hex = fg.color().name().lower() if isinstance(fg, QBrush) and fg.style() != Qt.BrushStyle.NoBrush else None
    bold = bool(font.bold()) if isinstance(font, QFont) else False
    return {
        "display": model.data(idx, Qt.ItemDataRole.DisplayRole),
        "bg": bg_hex,
        "fg": fg_hex,
        "bold": bold,
    }


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class QtResultConditionalFormattingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        from trama_qt.window import MainWindow

        self.addCleanup(set_language, active_language())
        self.addCleanup(theme.set_mode, theme.STATE["mode"])
        set_language("it")
        theme.set_mode("light", self.app, remember=False)

        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)

        self.window = MainWindow()
        self.window.project.dirty = False
        self.window._ask = lambda *args, error=None, **kwargs: self.fail(f"unexpected ask/error: {error}")
        self.window.error = lambda error: self.fail(f"error shown: {error}")
        self.window.show()
        self.addCleanup(self._close)
        self.app.processEvents()

    def _close(self):
        for session in self.window.sessions:
            session.project.dirty = False
        self.window.close()
        self.window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def _wait_job(self, timeout=30):
        end = time.monotonic() + timeout
        while self.window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.02)
        self.app.processEvents()
        self.assertIsNone(self.window.job, "background calculation timed out")

    def test_engine_operators_native_numeric_nan_inf_text_and_empty(self):
        # Numeric operators compare native numbers only; strings, bools, NaN, inf never coerce/match.
        cases = [
            (LESS_THAN, (0.05,), 0.049999999999999996, True),
            (LESS_THAN, (0.05,), 0.05, False),
            (LESS_EQUAL, (0.05,), 0.05, True),
            (LESS_EQUAL, (0.05,), 0.05000000000000001, False),
            (GREATER_THAN, (0.05,), 0.05000000000000001, True),
            (GREATER_THAN, (0.05,), 0.05, False),
            (GREATER_EQUAL, (0.05,), 0.05, True),
            (BETWEEN, (1.0, 3.0), 1.0, True),
            (BETWEEN, (1.0, 3.0), 3.0, True),
            (BETWEEN, (1.0, 3.0), 0.9999999, False),
            (BETWEEN, (1.0, 3.0), 3.0000001, False),
            (NUM_EQUAL, (0.05,), 0.05, True),
            (NUM_EQUAL, (0.05,), 0.049999999999999996, False),
            (NUM_EQUAL, (0,), -0.0, True),
        ]
        for cond, vals, cell, want in cases:
            rule = ResultConditionalRule("r", "Tab", ("p",), cond, vals, bold=True)
            self.assertEqual(rule_matches(rule, cell), want, msg=f"{cond} {vals} on {cell!r}")
            for non_num in ("0.05", "1", "2.0", True, False, np.nan, np.inf, -np.inf, None, FORMULA_ERROR):
                self.assertFalse(rule_matches(rule, non_num), msg=f"{cond} must reject {non_num!r}")

        # Native integers above float64 exact precision (2**53) stay exact.
        big = (1 << 53) + 1
        eq_big = ResultConditionalRule("big", "Tab", ("p",), NUM_EQUAL, (big,), bold=True)
        self.assertTrue(rule_matches(eq_big, big))
        self.assertFalse(rule_matches(eq_big, 1 << 53))
        self.assertFalse(rule_matches(eq_big, float(1 << 53)))

        # Text operators distinguish strings from numeric values cleanly.
        r_teq = ResultConditionalRule("teq", "Tab", ("p",), TEXT_EQUALS, ("0.05",), text_color="#b3261e")
        r_tcon = ResultConditionalRule("tcon", "Tab", ("p",), CONTAINS_TEXT, ("0.05",), background="#fff0c2")
        self.assertTrue(rule_matches(r_teq, "0.05"))
        self.assertFalse(rule_matches(r_teq, 0.05))
        self.assertTrue(rule_matches(r_tcon, "Valore 0.05 OK"))
        self.assertFalse(rule_matches(r_tcon, 0.05))
        self.assertFalse(rule_matches(r_tcon, np.nan))
        self.assertFalse(rule_matches(r_tcon, None))

        # Empty follows worksheet semantics: missing values and blank/whitespace strings only.
        self.assertTrue(is_empty_value(None))
        self.assertTrue(is_empty_value(""))
        self.assertTrue(is_empty_value("   \t "))
        self.assertTrue(is_empty_value(np.nan))
        self.assertTrue(is_empty_value(pd.NA))
        self.assertFalse(is_empty_value(0))
        self.assertFalse(is_empty_value(False))
        self.assertFalse(is_empty_value(np.inf))
        self.assertFalse(is_empty_value(-np.inf))
        self.assertFalse(is_empty_value(FORMULA_ERROR))
        self.assertIsNone(numeric_value("0.05"))

    def test_synthetic_valori_oracle_rounding_priority_swap_copy_and_csv(self):
        from trama_qt.result_conditional_formatting import ResultConditionalFormattingDialog

        frame = _synthetic_valori_frame()
        csv_path = self.folder / "valori_src.csv"
        pd.DataFrame({"X": [1.0, 2.0]}).to_csv(csv_path, index=False)
        self.window.open_path(csv_path)
        run = self.window.project.candidate("valori_src", "Descriptive statistics", {"Variables": ["X"]})
        self.window.project.add_result(run, Result({"Tabella sintetica": frame.copy()}))
        self.window.show_sheet("result", 0)
        self.app.processEvents()

        # Apply 2-decimal display format on column p (position 2 in FrameView: index=0, ID=1, p=2, Esito=3).
        self.window.project.set_result_number_format(
            run.title, run.slot, "Tabella sintetica", [2], {"mode": FIXED, "digits": 2}
        )
        self.window._refresh_result_backgrounds(run)
        self.app.processEvents()

        # Apply the 4 rules from dati/valori.json in order.
        rules = (
            ResultConditionalRule("p_basso", "Tabella sintetica", ("p",), LESS_THAN, (0.05,), bold=True, analysis_id=run.uid),
            ResultConditionalRule("p_mancante", "Tabella sintetica", ("p",), IS_EMPTY, (), background="#fff0c2", analysis_id=run.uid),
            ResultConditionalRule("stato_specifico", "Tabella sintetica", ("Esito",), TEXT_EQUALS, ("Avviso: gruppi piccoli",), bold=True, analysis_id=run.uid),
            ResultConditionalRule("stato_avviso", "Tabella sintetica", ("Esito",), CONTAINS_TEXT, ("Avviso",), background="#fff0c2", analysis_id=run.uid),
        )
        self.window.project.set_result_conditional_formats(run.title, run.slot, rules, analysis_id=run.uid)
        self.window._refresh_result_backgrounds(run)
        self.app.processEvents()

        view = self.window.result_tabs.currentWidget()
        model = view.model()
        p_col, esito_col = 2, 3

        # Under 2-decimal screen rounding (active language is "it" -> "0,05"), L, H, E look identical yet styles distinguish exact values.
        expected_2dec = "0,05" if active_language() == "it" else "0.05"
        self.assertEqual(_cell_roles(model, 0, p_col)["display"], expected_2dec)
        self.assertEqual(_cell_roles(model, 1, p_col)["display"], expected_2dec)
        self.assertEqual(_cell_roles(model, 2, p_col)["display"], expected_2dec)

        # L/p -> p_basso (bold only, no #fff0c2 background)
        self.assertTrue(_cell_roles(model, 0, p_col)["bold"])
        self.assertIsNone(_cell_roles(model, 0, p_col)["bg"])
        # H/p, E/p, T/p ("0.05" str) -> no rule matched
        for r in (1, 2, 3):
            info = _cell_roles(model, r, p_col)
            self.assertFalse(info["bold"], msg=f"row {r} p should not be bold")
            self.assertNotEqual(info["bg"], "#fff0c2")
        # M/p (row 4) and V/p (row 5) -> p_mancante (#fff0c2)
        self.assertEqual(_cell_roles(model, 4, p_col)["bg"], "#fff0c2")
        self.assertEqual(_cell_roles(model, 5, p_col)["bg"], "#fff0c2")

        # T/Esito (row 3) matches both rules 3 & 4 -> first rule (stato_specifico, bold ONLY, NOT #fff0c2!) wins whole cell.
        t_esito = _cell_roles(model, 3, esito_col)
        self.assertTrue(t_esito["bold"])
        self.assertNotEqual(t_esito["bg"], "#fff0c2")
        # M/Esito (row 4) -> stato_avviso (#fff0c2, not bold)
        m_esito = _cell_roles(model, 4, esito_col)
        self.assertEqual(m_esito["bg"], "#fff0c2")
        self.assertFalse(m_esito["bold"])
        # V/Esito (row 5, "") -> no rule matched
        self.assertNotEqual(_cell_roles(model, 5, esito_col)["bg"], "#fff0c2")
        self.assertFalse(_cell_roles(model, 5, esito_col)["bold"])

        # Swap Esito rules inside the dialog (Move down on row 2): now stato_avviso wins T/Esito cleanly.
        dlg = ResultConditionalFormattingDialog(
            self.window.project, run, current_table_key="Tabella sintetica", parent=self.window
        )
        self.addCleanup(dlg.deleteLater)
        dlg.rules_table.selectRow(2)
        dlg._move_selected(1)
        dlg._apply()
        self.assertEqual(dlg.result(), QDialog.DialogCode.Accepted)
        self.window.project.set_result_conditional_formats(run.title, run.slot, dlg.rules(), analysis_id=run.uid)
        self.window._refresh_result_backgrounds(run)
        self.app.processEvents()

        t_esito_swapped = _cell_roles(model, 3, esito_col)
        self.assertEqual(t_esito_swapped["bg"], "#fff0c2")
        self.assertFalse(t_esito_swapped["bold"])

        # Copy & CSV keep full round-trip precision in BOTH EN and IT even with 2-decimal screen display!
        for lang in ("en", "it"):
            set_language(lang)
            self.window._refresh_result_backgrounds(run)
            self.app.processEvents()
            view.selectAll()
            view.copy()
            lines = QApplication.clipboard().text().rstrip("\n").splitlines()
            p_vals = [line.split("\t")[p_col] for line in lines[1:]]
            self.assertEqual(p_vals[0], "0.049999999999999996")
            self.assertEqual(p_vals[1], "0.05000000000000001")
            self.assertEqual(p_vals[2], "0.05")
            self.assertEqual(p_vals[3], "0.05")
            self.assertEqual(float(p_vals[0]), 0.049999999999999996)
            self.assertEqual(float(p_vals[1]), 0.05000000000000001)

        csv_out = self.folder / "export_valori.csv"
        with patch("trama_qt.window.QFileDialog.getSaveFileName", return_value=(str(csv_out), "CSV (*.csv)")):
            self.window.export()
        exported = pd.read_csv(csv_out, dtype={"p": str})
        self.assertEqual(exported.loc[0, "p"], "0.049999999999999996")
        self.assertEqual(exported.loc[1, "p"], "0.05000000000000001")

    def test_descriptive_stats_menu_recalculate_save_reopen_undo_redo_and_zero_fits(self):
        from trama_qt.result_conditional_formatting import ResultConditionalFormattingDialog, ResultRuleEditor

        csv_path = self.folder / "misure.csv"
        csv_path.write_text("A,B\n1,4\n3,6\n", encoding="utf-8")
        self.window.open_path(csv_path)
        self.app.processEvents()

        # Conditional formatting disabled on data if sheet has none, enabled once on result.
        run = self.window.project.candidate("misure", "Descriptive statistics", {"Variables": ["A", "B"]})
        from trama_qt.project import compute

        self.window.project.add_result(run, compute(run, self.window.project.input_frame(run)))
        self.window.show_sheet("result", 0)
        self.app.processEvents()
        self.assertTrue(self.window.actions["conditional_formatting"].isEnabled())

        # Count estimates/fits during rule opening, preview, cancel, apply, undo, redo.
        from analisi import workbench
        from trama_qt import project as project_mod

        fit_calls = []
        orig_analyse = workbench.analyse
        orig_run_refresh = project_mod.Project.run_refresh

        def wrapped_analyse(*args, **kwargs):
            fit_calls.append(("analyse", args[0] if args else None))
            return orig_analyse(*args, **kwargs)

        def wrapped_run_refresh(*args, **kwargs):
            fit_calls.append(("run_refresh", None))
            return orig_run_refresh(*args, **kwargs)

        with patch.object(workbench, "analyse", side_effect=wrapped_analyse), \
             patch.object(project_mod.Project, "run_refresh", side_effect=wrapped_run_refresh):
            # Cancel preview must NOT dirty project or store rules.
            self.window.project.dirty = False
            dlg_cancel = ResultConditionalFormattingDialog(
                self.window.project, run, current_table_key="Summary", parent=self.window
            )
            editor_tmp = ResultRuleEditor(
                dlg_cancel._catalog, default_table_key="Summary", preselected_columns=("Mean",),
                decimal_mark=",", parent=dlg_cancel
            )
            editor_tmp.name_edit.setText("Preview temp")
            editor_tmp.threshold_edit.setText("4")
            editor_tmp._set_bg_color("#fde68a")
            editor_tmp._accept()
            dlg_cancel._draft.append(editor_tmp.rule())
            dlg_cancel._refresh_all(select_row=0)
            # Preview displays colored Mean cell for A (row 0) while project stays clean!
            preview_mean_col = next(
                c for c in range(dlg_cancel.preview_table.columnCount())
                if dlg_cancel.preview_table.horizontalHeaderItem(c).text() == "Mean"
            )
            self.assertEqual(dlg_cancel.preview_table.item(0, preview_mean_col).background().color().name().lower(), "#fde68a")
            self.assertFalse(self.window.project.dirty)
            self.assertEqual(self.window.project.tables["misure"].result_conditional_formats, {})
            dlg_cancel.reject()
            editor_tmp.deleteLater()
            dlg_cancel.deleteLater()

            # Enter through the real normal Change menu action and apply Mean < 4.
            def drive_dialog():
                active = QApplication.activeModalWidget()
                self.assertIsInstance(active, ResultConditionalFormattingDialog)
                ed = ResultRuleEditor(
                    active._catalog, default_table_key="Summary", preselected_columns=("Mean",),
                    decimal_mark=",", analysis_id=run.uid, parent=active
                )
                ed.name_edit.setText("Media < 4")
                ed.threshold_edit.setText("4,0")
                ed._set_bg_color("#fff0c2")
                ed._set_fg_color("#7a2e12")
                ed.bold_check.setChecked(True)
                ed._accept()
                self.assertEqual(ed.result(), QDialog.DialogCode.Accepted)
                active._draft.append(ed.rule())
                ed.deleteLater()
                active._apply()

            from PySide6.QtCore import QTimer
            QTimer.singleShot(40, drive_dialog)
            self.window.actions["conditional_formatting"].trigger()
            self.app.processEvents()

            self.assertTrue(self.window.project.dirty)
            view = self.window.result_tabs.currentWidget()
            model = view.model()
            mean_col = list(model.frame.columns).index("Mean") + 1
            # Before changing A1: A Mean = 2 (highlighted), B Mean = 5 (normal)
            a_before = _cell_roles(model, 0, mean_col)
            b_before = _cell_roles(model, 1, mean_col)
            self.assertEqual(model.frame.at["A", "Mean"], 2.0)
            self.assertEqual(model.frame.at["B", "Mean"], 5.0)
            self.assertEqual(a_before["bg"], "#fff0c2")
            self.assertEqual(a_before["fg"], "#7a2e12")
            self.assertTrue(a_before["bold"])
            self.assertNotEqual(b_before["bg"], "#fff0c2")
            self.assertEqual(b_before["bg"], theme.color("panel2").name().lower())
            self.assertFalse(b_before["bold"])

            # Undo and Redo the rule step without triggering any fit!
            self.window.undo()
            self.app.processEvents()
            self.assertIsNone(_cell_roles(model, 0, mean_col)["bg"])
            self.assertFalse(_cell_roles(model, 0, mean_col)["bold"])
            self.window.undo(redo=True)
            self.app.processEvents()
            self.assertEqual(_cell_roles(model, 0, mean_col)["bg"], "#fff0c2")
            self.assertEqual(fit_calls, [], "Result rule editing/undo/redo must never launch any fit")

        # Edit A1 from 1 to 7 in the data worksheet -> recalculation updates Mean(A) to 5 -> no longer highlighted.
        self.window.show_sheet("data", "misure")
        self.app.processEvents()
        affected = self.window.project.edit_cell("misure", 0, 0, "7")
        self.assertTrue(affected)
        self.window.refresh_runs(affected)
        self._wait_job()
        self.window.show_sheet("result", 0)
        self.app.processEvents()

        view_after = self.window.result_tabs.currentWidget()
        model_after = view_after.model()
        mean_col_after = list(model_after.frame.columns).index("Mean") + 1
        self.assertEqual(model_after.frame.at["A", "Mean"], 5.0)
        self.assertIsNone(_cell_roles(model_after, 0, mean_col_after)["bg"])
        self.assertFalse(_cell_roles(model_after, 0, mean_col_after)["bold"])

        # Save .alab, reopen in a fresh MainWindow -> rules remain active (same uid), A1=1 highlights A again!
        alab_path = self.folder / "saved_misure.alab"
        self.window.project.save(alab_path)

        from trama_qt.window import MainWindow
        w2 = MainWindow()
        w2.show()
        self.addCleanup(lambda: (setattr(w2.project, "dirty", False), w2.close(), w2.deleteLater()))
        w2.open_path(alab_path)
        self._wait_job_on(w2)
        run2 = w2.project.runs[0]
        self.assertEqual(run2.uid, run.uid)
        self.assertEqual(len(w2.project.tables["misure"].result_conditional_formats.get(run2.slot, ())), 1)
        w2.open_sheet(("result", 0))
        self._wait_job_on(w2)
        # Trigger recalculation back to A1=1 via edit on w2 -> A highlights again!
        affected2 = w2.project.edit_cell("misure", 0, 0, "1")
        w2.refresh_runs(affected2)
        self._wait_job_on(w2)
        w2.show_sheet("result", 0)
        self.app.processEvents()
        m2 = w2.result_tabs.currentWidget().model()
        mc2 = list(m2.frame.columns).index("Mean") + 1
        self.assertEqual(_cell_roles(m2, 0, mc2)["bg"], "#fff0c2")

        # Undo last data edit on w2 restores A1=7 -> rule re-evaluates to normal again!
        title_u, aff_u = w2.project.undo()
        self.assertEqual(title_u, "misure")
        w2.refresh_runs(aff_u)
        self._wait_job_on(w2)
        w2.show_sheet("result", 0)
        self.app.processEvents()
        m3 = w2.result_tabs.currentWidget().model()
        self.assertEqual(m3.frame.at["A", "Mean"], 5.0)
        self.assertIsNone(_cell_roles(m3, 0, mc2)["bg"])

    def _wait_job_on(self, win, timeout=30):
        end = time.monotonic() + timeout
        while win.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.02)
        self.app.processEvents()
        self.assertIsNone(win.job)

    def test_independence_suspended_missing_table_or_column_and_frozen_lock(self):
        from trama_qt.project import compute
        from trama_qt.result_conditional_formatting import ResultConditionalFormattingDialog

        csv_path = self.folder / "multi.csv"
        csv_path.write_text("A,B\n1,4\n3,6\n", encoding="utf-8")
        self.window.open_path(csv_path)
        self.app.processEvents()

        # Two separate analyses of the same family keep independent rules.
        r1 = self.window.project.candidate("multi", "Descriptive statistics", {"Variables": ["A", "B"]})
        r2 = self.window.project.candidate("multi", "Descriptive statistics", {"Variables": ["A", "B"]})
        f1 = compute(r1, self.window.project.input_frame(r1))
        f2 = compute(r2, self.window.project.input_frame(r2))
        self.window.project.add_result(r1, f1)
        self.window.project.add_result(r2, f2)
        rule1 = ResultConditionalRule("Only R1", "Summary", ("Mean",), LESS_THAN, (4.0,), background="#bae6fd", analysis_id=r1.uid)
        self.window.project.set_result_conditional_formats("multi", r1.slot, (rule1,), analysis_id=r1.uid)

        self.window.show_sheet("result", 1)
        self.app.processEvents()
        m2 = self.window.result_tabs.currentWidget().model()
        mc2 = list(m2.frame.columns).index("Mean") + 1
        self.assertIsNone(_cell_roles(m2, 0, mc2)["bg"])

        # Reordered physical columns & translated labels keep canonical rule bound.
        set_language("it")
        reordered = f1.tables["Summary"][["Max", "Mean", "N"]]
        r1.result = Result({"Summary": reordered})
        self.window.show_sheet("result", 0)
        self.app.processEvents()
        m1 = self.window.result_tabs.currentWidget().model()
        new_mean_col = list(m1.frame.columns).index("Mean") + 1
        self.assertEqual(self.window.result_tabs.tabText(0), "Riepilogo")
        self.assertEqual(_cell_roles(m1, 0, new_mean_col)["bg"], "#bae6fd")

        # Temporarily missing column during recalculation suspends the rule without losing it.
        r1.result = Result({"Summary": f1.tables["Summary"][["N", "Max"]]})
        self.window.show_sheet("result", 0)
        self.app.processEvents()
        dlg_col_missing = ResultConditionalFormattingDialog(self.window.project, r1, current_table_key="Summary", parent=self.window)
        self.addCleanup(dlg_col_missing.deleteLater)
        self.assertEqual(dlg_col_missing.rules_table.item(0, 4).text(), "Sospesa · Colonna assente")
        self.assertEqual(rule_status(rule1, {"Summary": ["__trama_row_index__", "N", "Max"]})[0], "missing_columns")
        dlg_col_missing.reject()

        # Temporarily missing table during recalculation suspends the rule too.
        r1.result = Result({"Other": pd.DataFrame({"X": [1.0]})})
        self.window.show_sheet("result", 0)
        self.app.processEvents()
        dlg_tbl_missing = ResultConditionalFormattingDialog(self.window.project, r1, current_table_key="Other", parent=self.window)
        self.addCleanup(dlg_tbl_missing.deleteLater)
        self.assertEqual(dlg_tbl_missing.rules_table.item(0, 4).text(), "Sospesa · Tabella assente")
        dlg_tbl_missing.reject()

        # Reappearing with canonical key automatically reapplies the rule!
        r1.result = f1
        self.window.show_sheet("result", 0)
        self.app.processEvents()
        m1_back = self.window.result_tabs.currentWidget().model()
        self.assertEqual(_cell_roles(m1_back, 0, list(m1_back.frame.columns).index("Mean") + 1)["bg"], "#bae6fd")

        # Frozen result disables the command cleanly.
        self.window.project.set_sheet_frozen(("result", 0), True)
        self.window.update_actions()
        self.assertFalse(self.window.actions["conditional_formatting"].isEnabled())

    def test_ui_themes_languages_sizes_keyboard_focus_and_italian_decimal(self):
        from trama_qt.result_conditional_formatting import ResultConditionalFormattingDialog, ResultRuleEditor

        frame = _synthetic_valori_frame()
        csv_path = self.folder / "ui.csv"
        csv_path.write_text("X\n1\n2\n", encoding="utf-8")
        self.window.open_path(csv_path)
        run = self.window.project.candidate("ui", "Descriptive statistics", {"Variables": ["X"]})
        self.window.project.add_result(run, Result({"Tabella sintetica": frame}))
        rule = ResultConditionalRule(
            "p_low", "Tabella sintetica", ("p",), LESS_THAN, (0.05,), background="#fff0c2", bold=True, analysis_id=run.uid
        )
        self.window.project.set_result_conditional_formats(run.title, run.slot, (rule,), analysis_id=run.uid)
        self.window.show_sheet("result", 0)
        self.app.processEvents()

        # Select cell and render both light and dark views to verify ResultCellDelegate selection/focus paint never fails.
        view = self.window.result_tabs.currentWidget()
        view.setCurrentIndex(view.model().index(0, 2))
        for lang in ("it", "en"):
            set_language(lang)
            for mode in ("light", "dark"):
                theme.set_mode(mode, self.app, remember=False)
                for width, height in ((1024, 768), (1600, 1000)):
                    self.window.resize(width, height)
                    self.app.processEvents()
                    dlg = ResultConditionalFormattingDialog(
                        self.window.project, run, current_table_key="Tabella sintetica", parent=self.window
                    )
                    dlg.show()
                    self.app.processEvents()
                    self.assertLessEqual(dlg.width(), width)
                    self.assertLessEqual(dlg.height(), height)
                    self.assertTrue(dlg.apply_btn.isDefault())
                    dlg.deleteLater()
                # Exercise delegate paint over colored cell in light/dark.
                img = QImage(320, 160, QImage.Format.Format_ARGB32)
                img.fill(Qt.GlobalColor.transparent)
                view.viewport().render(img)

        # Verify keyboard flow: Tab exits table, F1 shows help defining Vuoto/Empty, Esc cancels, Enter accepts.
        set_language("it")
        dlg = ResultConditionalFormattingDialog(self.window.project, run, current_table_key="Tabella sintetica", parent=self.window)
        dlg.show()
        dlg.activateWindow()
        self.app.processEvents()
        self.assertFalse(dlg.help_banner.isVisible())
        dlg.rules_table.setFocus()
        QTest.keyClick(dlg.rules_table, Qt.Key.Key_F1)
        self.app.processEvents()
        self.assertTrue(dlg.help_banner.isVisible())
        self.assertIn("Vuoto", dlg.help_banner.text())
        QTest.keyClick(dlg.rules_table, Qt.Key.Key_Tab)
        self.app.processEvents()
        self.assertIsNot(self.app.focusWidget(), dlg.rules_table)
        dlg._remove_selected()
        QTest.keyClick(dlg, Qt.Key.Key_Escape)
        self.assertEqual(dlg.result(), QDialog.DialogCode.Rejected)
        self.assertEqual(len(self.window.project.tables["ui"].result_conditional_formats[run.slot]), 1)
        dlg.deleteLater()

        # Editor Italian comma decimal + Enter commits rule cleanly.
        dlg2 = ResultConditionalFormattingDialog(self.window.project, run, current_table_key="Tabella sintetica", parent=self.window)
        dlg2.show()
        ed = ResultRuleEditor(dlg2._catalog, default_table_key="Tabella sintetica", preselected_columns=("p",), decimal_mark=",", parent=dlg2)
        ed.show()
        ed.activateWindow()
        ed.threshold_edit.setText("0,05")
        ed.threshold_edit.setFocus()
        QTest.keyClick(ed.threshold_edit, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertEqual(ed.result(), QDialog.DialogCode.Accepted)
        self.assertAlmostEqual(ed.rule().values[0], 0.05)
        ed.deleteLater()
        dlg2.deleteLater()

    def test_benchmark_50k_by_20_plain_vs_10_rules_and_zero_fits(self):
        from trama_qt.result_conditional_formatting import ResultConditionalFormattingDialog

        rows = 50_000
        rng = np.random.default_rng(7)
        data = {f"C{c}": rng.uniform(0.0, 100.0, size=rows) for c in range(19)}
        data["State"] = np.where(np.arange(rows) % 7 == 0, "Warning: edge", "OK")
        big_frame = pd.DataFrame(data)

        csv_path = self.folder / "big_src.csv"
        csv_path.write_text("X\n1\n2\n", encoding="utf-8")
        self.window.open_path(csv_path)
        run = self.window.project.candidate("big_src", "Descriptive statistics", {"Variables": ["X"]})
        self.window.project.add_result(run, Result({"Big": big_frame}))
        self.window.show_sheet("result", 0)
        self.app.processEvents()

        view = self.window.result_tabs.currentWidget()
        model = view.model()
        self.assertEqual(model.rowCount(), 50_000)
        self.assertEqual(model.columnCount(), 21)

        # Counting wrapper without modifying production code
        call_counts = {"data": 0, "rule_eval": 0}
        orig_data = model.data
        orig_rule_style = model._rule_style

        def count_data(index, role=Qt.ItemDataRole.DisplayRole):
            call_counts["data"] += 1
            return orig_data(index, role)

        def count_rule_style(r, c):
            call_counts["rule_eval"] += 1
            return orig_rule_style(r, c)

        model.data = count_data
        model._rule_style = count_rule_style

        # Baseline plain (no rules): 0 compiled rules -> _rule_style returns immediately
        call_counts["data"] = 0
        t0 = time.perf_counter()
        view.scrollTo(model.index(25_000, 10))
        self.app.processEvents()
        plain_scroll_ms = (time.perf_counter() - t0) * 1000.0
        plain_calls = call_counts["data"]
        self.assertLess(plain_scroll_ms, 1500.0)

        rules = tuple(
            [
                ResultConditionalRule(f"R{i}", "Big", (f"C{i}",), LESS_THAN, (10.0,), background="#fde68a", analysis_id=run.uid)
                for i in range(6)
            ]
            + [
                ResultConditionalRule("R6", "Big", ("C6", "C7"), BETWEEN, (20.0, 40.0), background="#bbf7d0", analysis_id=run.uid),
                ResultConditionalRule("R7", "Big", ("C8",), GREATER_EQUAL, (80.0,), text_color="#b3261e", bold=True, analysis_id=run.uid),
                ResultConditionalRule("R8", "Big", ("State",), TEXT_EQUALS, ("Warning: edge",), bold=True, analysis_id=run.uid),
                ResultConditionalRule("R9", "Big", ("State",), CONTAINS_TEXT, ("Warning",), background="#fff0c2", analysis_id=run.uid),
            ]
        )
        self.assertEqual(len(rules), 10)

        from analisi import workbench
        fit_calls = []
        with patch.object(workbench, "analyse", side_effect=lambda *a, **kw: fit_calls.append(1)):
            t0 = time.perf_counter()
            self.window.project.set_result_conditional_formats(run.title, run.slot, rules, analysis_id=run.uid)
            self.window._refresh_result_backgrounds(run)
            self.app.processEvents()
            apply_ms = (time.perf_counter() - t0) * 1000.0
            self.assertLess(apply_ms, 500.0)

            t0 = time.perf_counter()
            dlg = ResultConditionalFormattingDialog(self.window.project, run, current_table_key="Big", parent=self.window)
            dlg.show()
            self.app.processEvents()
            dialog_open_ms = (time.perf_counter() - t0) * 1000.0
            self.assertEqual(dlg.preview_table.rowCount(), 18)
            self.assertLess(dialog_open_ms, 1500.0)
            dlg.reject()
            dlg.deleteLater()

            call_counts["data"] = 0
            call_counts["rule_eval"] = 0
            t0 = time.perf_counter()
            view.scrollTo(model.index(49_950, 10))
            self.app.processEvents()
            rules_scroll_ms = (time.perf_counter() - t0) * 1000.0
            self.assertLess(rules_scroll_ms, 1500.0)
            self.assertGreater(call_counts["rule_eval"], 0)
            self.assertLess(call_counts["rule_eval"], 5_000, "Must only evaluate visible viewport cells, not 50k x 20")
            self.assertEqual(fit_calls, [])

        print(
            f"\n[BENCH RESULT 50k x 20 x 10 rules] "
            f"plain_scroll={plain_scroll_ms:.1f}ms ({plain_calls} data), "
            f"apply={apply_ms:.1f}ms, dialog_open={dialog_open_ms:.1f}ms, "
            f"rules_scroll={rules_scroll_ms:.1f}ms ({call_counts['rule_eval']} rule_eval)"
        )

    def test_reopen_example_alab_fixture_and_backward_compat(self):
        fixture = Path(__file__).resolve().parents[1] / "docs" / "examples" / "Regole-condizionali-risultati.alab"
        self.assertTrue(fixture.is_file(), f"Missing fixture {fixture}")
        self.window.open_path(fixture)
        self._wait_job()
        self.window.open_sheet(("result", 0))
        self._wait_job()
        self.app.processEvents()
        model = self.window.result_tabs.currentWidget().model()
        mean_col = list(model.frame.columns).index("Mean") + 1
        a_roles = _cell_roles(model, 0, mean_col)
        b_roles = _cell_roles(model, 1, mean_col)
        self.assertEqual(a_roles["bg"], "#fff0c2")
        self.assertEqual(a_roles["fg"], "#7a2e12")
        self.assertTrue(a_roles["bold"])
        self.assertNotEqual(b_roles["bg"], "#fff0c2")
        self.assertEqual(b_roles["bg"], theme.color("panel2").name().lower())
        self.assertFalse(b_roles["bold"])

        # Saving preserves result_conditional_formatting without bumping format version for older readers.
        ds = self.window.project.tables["misure"]
        plain = Dataset(ds.raw.copy())
        self.assertEqual(
            project_document({"misure": ds})["version"],
            project_document({"misure": plain})["version"],
        )
        doc = project_document({"misure": ds})
        self.assertIn(RESULT_CONDITIONAL_FORMATTING, doc["tables"][0])
        tables, _ = load_workspace(fixture)
        self.assertIn(0, tables["misure"].result_conditional_formats)


if __name__ == "__main__":
    unittest.main()
