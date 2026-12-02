"""Extended ANCOVA in the Classic Qt dialog and window: terms, values, simple slopes, prediction profile. Offscreen."""
from contextlib import contextmanager
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

import numpy as np
import pandas as pd

try:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication, QDialog
except ImportError:
    QApplication = None

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ancova_extended_reference as reference  # noqa: E402

from analisi import ancova_conditional as conditional  # noqa: E402
from analisi import ancova_profile_plot  # noqa: E402
from analisi.anova_covariates import COVARIATES, REFERENCES, TERMS  # noqa: E402
from analisi.i18n import set_language  # noqa: E402
from analisi.workbench import analyse  # noqa: E402

METHOD = "Multifactor ANOVA"
ROOT = Path(__file__).resolve().parents[1]


def case():
    """The balanced case, without the identifier and the exclusion column, as a worksheet would hold it."""
    return reference.worksheet("bilanciato").drop(columns=["ID", "Usa"])


def _app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication(["trama-ancova", "-platform", "offscreen"])
    from trama_qt import theme
    theme.load_fonts()
    theme.apply(app)
    return app


def _tick(dialog, names):
    box = dialog.controls["Factors"][1]
    for row in range(box.count()):
        item = box.item(row)
        item.setCheckState(Qt.CheckState.Checked if item.text() in names else Qt.CheckState.Unchecked)


def _column(dialog, field, name):
    combo = dialog.controls[field][1]
    index = combo.findData(name)
    assert index >= 0, (field, name, [combo.itemData(i) for i in range(combo.count())])
    combo.setCurrentIndex(index)


def _check(panel, name, on=True):
    for row in range(panel.columns.count()):
        item = panel.columns.item(row)
        if item.text() == name:
            item.setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)
            return
    raise AssertionError(name)


def _items(widget):
    return [widget.item(row).text() for row in range(widget.count())]


def _tick_items(widget, names, on=True):
    for row in range(widget.count()):
        if widget.item(row).text() in names:
            widget.item(row).setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)


def _ticked(widget):
    return [widget.item(row).text() for row in range(widget.count())
            if widget.item(row).checkState() == Qt.CheckState.Checked]


def _select(combo, data):
    index = combo.findData(data)
    assert index >= 0, (data, [combo.itemData(i) for i in range(combo.count())])
    combo.setCurrentIndex(index)


def values(*numbers):
    """The text of a list of numbers as it is typed in the active language."""
    from trama_qt.ancova_panels import shown_list
    return shown_list(numbers)


def configure(dialog, *, slopes=True, profile=True, means=True, linked=True, terms="all"):
    """Fill the dialog with the recipe of the oracle: A × B, two covariates at 0, every term, the three tables."""
    _column(dialog, "Response", "Y")
    _tick(dialog, ["A", "B"])
    dialog.controls["Interaction order"][1].setText("2")
    panel = dialog.controls[COVARIATES][1]
    _check(panel, "X")
    _check(panel, "Z")
    panel.edits["X"].setText("0")
    panel.edits["Z"].setText("0")
    if terms == "all":
        for row in range(panel.terms.count()):
            panel.terms.item(row).setCheckState(Qt.CheckState.Checked)
    if means:
        panel_means = dialog.controls["Estimated marginal means"][1]
        panel_means.enabled.setChecked(True)
        _tick_items(panel_means.factor_list, ["A"])
        panel_means.values_edits["X"].setText(values(0))
        panel_means.values_edits["Z"].setText(values(-0.5, 0.5))
    if slopes:
        panel_slopes = dialog.controls[conditional.SLOPES][1]
        panel_slopes.enabled.setChecked(True)
        _select(panel_slopes.target, "X")
        _tick_items(panel_slopes.factors, ["A", "B"])
        panel_slopes.held_edits["Z"].setText(values(-0.5, 0.5))
        _select(panel_slopes.comparison, conditional.ALL_PAIRS)
        _select(panel_slopes.compare_factor, "A")
    if profile:
        panel_profile = dialog.controls[conditional.PROFILE][1]
        panel_profile.enabled.setChecked(True)
        _select(panel_profile.target, "X")
        _tick_items(panel_profile.groups, ["A", "B"])
        panel_profile.held_edits["Z"].setText(values(-0.5, 0.5))
        panel_profile.points.setText("3")
        panel_profile.minimum.setText(values(-1))
        panel_profile.maximum.setText(values(1))
        panel_profile.linked.setChecked(linked)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class AncovaDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()
        cls.frame = case()

    def setUp(self):
        set_language("en")
        self.addCleanup(set_language, "en")

    def dialog(self, recipe=None, frame=None):
        from trama_qt.analysis_dialog import AnalysisDialog
        dialog = AnalysisDialog(None, self.frame if frame is None else frame, current=(METHOD, recipe or {}),
                                only=METHOD)
        dialog.show()
        self.app.processEvents()
        self.addCleanup(dialog.deleteLater)
        self.addCleanup(dialog.reject)
        return dialog

    def prepared(self, recipe=None, frame=None):
        dialog = self.dialog(recipe, frame)
        _column(dialog, "Response", "Y")
        _tick(dialog, ["A", "B"])
        dialog.controls["Interaction order"][1].setText("2")
        self.app.processEvents()
        return dialog

    # -- terms --------------------------------------------------------------------------------------------
    def test_terms_follow_the_covariates_the_factors_and_the_factor_interaction(self):
        dialog = self.prepared()
        panel = dialog.controls[COVARIATES][1]
        self.assertFalse(panel.terms.isVisible())
        _check(panel, "X")
        self.app.processEvents()
        self.assertEqual(_items(panel.terms), ["X × A", "X × B", "X × A × B"])
        _check(panel, "Z")
        self.app.processEvents()
        self.assertEqual(_items(panel.terms), ["X × A", "X × B", "Z × A", "Z × B", "X × A × B", "Z × A × B", "X × Z"])
        dialog.controls["Interaction order"][1].setText("1")
        self.app.processEvents()
        self.assertEqual(_items(panel.terms), ["X × A", "X × B", "Z × A", "Z × B", "X × Z"])

    def test_ticking_a_high_term_ticks_what_it_needs_and_the_lower_term_cannot_be_removed(self):
        dialog = self.prepared()
        panel = dialog.controls[COVARIATES][1]
        _check(panel, "X")
        self.app.processEvents()
        _tick_items(panel.terms, ["X × A × B"])
        self.assertEqual(_ticked(panel.terms), ["X × A", "X × B", "X × A × B"])
        _tick_items(panel.terms, ["X × A"], on=False)
        self.assertEqual(_ticked(panel.terms), ["X × A", "X × B", "X × A × B"])
        self.assertFalse(panel.terms_note.isHidden())
        self.assertIn("X × A × B", panel.terms_note.text())
        _tick_items(panel.terms, ["X × A × B"], on=False)
        _tick_items(panel.terms, ["X × A"], on=False)
        self.assertEqual(_ticked(panel.terms), ["X × B"])
        self.assertTrue(panel.terms_note.isHidden())

    def test_the_ticked_terms_are_written_in_the_recipe_and_nothing_else_is_added(self):
        dialog = self.prepared()
        panel = dialog.controls[COVARIATES][1]
        _check(panel, "X")
        self.assertNotIn(TERMS, dialog.options())
        _tick_items(panel.terms, ["X × A"])
        self.assertEqual(dialog.options()[TERMS], [{"Covariates": ["X"], "Factors": ["A"]}])
        for key in (conditional.SLOPES, conditional.PROFILE, conditional.VALUES):
            self.assertNotIn(key, dialog.options())

    def test_a_term_is_dropped_with_a_note_when_its_factor_leaves_the_model(self):
        dialog = self.prepared()
        panel = dialog.controls[COVARIATES][1]
        _check(panel, "X")
        _tick_items(panel.terms, ["X × B"])
        _tick(dialog, ["A"])
        self.app.processEvents()
        self.assertNotIn(TERMS, dialog.options())
        self.assertFalse(panel.terms_note.isHidden())
        self.assertIn("X × B", panel.terms_note.text())

    def test_the_names_of_columns_are_literal_in_the_term_list(self):
        frame = self.frame.rename(columns={"X": "Age (years) [x]", "A": "Dose 'mg'"})
        dialog = self.dialog(frame=frame)
        _column(dialog, "Response", "Y")
        _tick(dialog, ["Dose 'mg'", "B"])
        panel = dialog.controls[COVARIATES][1]
        _check(panel, "Age (years) [x]")
        self.app.processEvents()
        self.assertEqual(_items(panel.terms)[0], "Age (years) [x] × Dose 'mg'")
        _tick_items(panel.terms, ["Age (years) [x] × Dose 'mg'"])
        self.assertEqual(dialog.options()[TERMS], [{"Covariates": ["Age (years) [x]"], "Factors": ["Dose 'mg'"]}])

    # -- the three panels --------------------------------------------------------------------------------
    def test_the_dialog_recipe_gives_the_tables_of_the_reference_recipe(self):
        dialog = self.prepared()
        configure(dialog, linked=True)
        options = dialog.options()
        for key in (TERMS, conditional.VALUES, conditional.SLOPES, conditional.SLOPE_HELD, conditional.PROFILE,
                    conditional.PROFILE_HELD, conditional.LINKED_PROFILE):
            self.assertIn(key, options, key)
        self.assertEqual(options[conditional.VALUES], {"X": [0.0], "Z": [-0.5, 0.5]})
        self.assertEqual(options[conditional.SLOPE_HELD], {"Z": [-0.5, 0.5]})
        self.assertEqual(options[conditional.SLOPE_COMPARISON], conditional.ALL_PAIRS)
        self.assertEqual(options[conditional.SLOPE_COMPARE_FACTOR], "A")
        self.assertEqual(options[conditional.PROFILE_POINTS], 3)
        self.assertEqual((options[conditional.PROFILE_MINIMUM], options[conditional.PROFILE_MAXIMUM]), (-1.0, 1.0))
        fitted = analyse(METHOD, reference.worksheet("bilanciato"), options)
        expected = analyse(METHOD, reference.worksheet("bilanciato"), reference.recipe())
        for sheet in ("ANOVA (type III)", "Simple slopes", "Simple slope comparisons", "Prediction profile",
                      "Estimated marginal means"):
            pd.testing.assert_frame_equal(fitted.tables[sheet].reset_index(), expected.tables[sheet].reset_index(),
                                          check_exact=False, rtol=1e-12, atol=1e-12)

    def test_switching_a_panel_off_removes_its_keys(self):
        dialog = self.prepared()
        configure(dialog)
        dialog.controls[conditional.SLOPES][1].enabled.setChecked(False)
        dialog.controls[conditional.PROFILE][1].enabled.setChecked(False)
        dialog.controls["Estimated marginal means"][1].enabled.setChecked(False)
        options = dialog.options()
        for key in (*conditional.SLOPE_KEYS, *conditional.PROFILE_KEYS, conditional.VALUES):
            self.assertNotIn(key, options, key)

    def test_a_saved_recipe_is_shown_again_and_written_back_unchanged(self):
        first = self.prepared()
        configure(first)
        saved = first.options()
        second = self.dialog(saved)
        self.app.processEvents()
        again = second.options()
        for key, value in saved.items():
            self.assertEqual(again.get(key), value, key)
        panel = second.controls[conditional.SLOPES][1]
        self.assertTrue(panel.enabled.isChecked())
        self.assertEqual(panel.held_edits["Z"].text(), values(-0.5, 0.5))

    def test_the_comparison_choices_follow_the_chosen_factors(self):
        dialog = self.prepared()
        panel = dialog.controls[conditional.SLOPES][1]
        panel.enabled.setChecked(True)
        _tick_items(panel.factors, ["A", "B"])
        _select(panel.comparison, conditional.VERSUS_REFERENCE)
        self.app.processEvents()
        self.assertFalse(panel.compare_factor.isHidden())
        self.assertEqual([panel.compare_factor.itemText(i) for i in range(panel.compare_factor.count())], ["A", "B"])
        _select(panel.compare_factor, "B")
        self.assertEqual([panel.reference_level.itemText(i) for i in range(panel.reference_level.count())],
                         ["B0", "B1"])
        _tick_items(panel.factors, ["B"], on=False)
        self.assertEqual([panel.compare_factor.itemText(i) for i in range(panel.compare_factor.count())], ["A"])
        _select(panel.comparison, conditional.NO_COMPARISON)
        self.assertTrue(panel.compare_factor.isHidden())
        self.assertNotIn(conditional.SLOPE_COMPARE_FACTOR, panel.values())

    def test_the_second_covariate_is_held_and_the_target_has_no_field(self):
        dialog = self.prepared()
        configure(dialog)
        panel = dialog.controls[conditional.SLOPES][1]
        self.assertEqual(list(panel.held_edits), ["Z"])
        _select(panel.target, "Z")
        self.assertEqual(list(panel.held_edits), ["X"])
        self.assertEqual(panel.held_edits["X"].placeholderText(), "reference")

    # -- numbers ---------------------------------------------------------------------------------------------
    def test_english_and_italian_number_lists(self):
        from trama_qt.ancova_panels import parse_values, shown_list
        self.assertEqual(parse_values("1.5, 2; 3", "f", "X"), [1.5, 2.0, 3.0])
        set_language("it")
        self.assertEqual(parse_values("1,5; 2", "f", "X"), [1.5, 2.0])
        self.assertEqual(parse_values("1,5 2", "f", "X"), [1.5, 2.0])
        self.assertEqual(shown_list([1.5, 2.0, 0.1]), "1,5; 2; 0,1")
        set_language("en")
        self.assertEqual(shown_list([1.5, 2.0, 0.1]), "1.5, 2, 0.1")

    def test_every_digit_of_a_typed_value_survives_the_round_trip(self):
        from trama_qt.ancova_panels import parse_values, shown_list
        value = 0.1 + 0.2
        self.assertEqual(parse_values(shown_list([value]), "f", "X"), [value])
        tiny = 1.2345678901234567e-9
        self.assertEqual(parse_values(shown_list([tiny]), "f", "X"), [tiny])

    def test_italian_entry_with_a_decimal_comma_reaches_the_engine_as_numbers(self):
        set_language("it")
        dialog = self.prepared()
        configure(dialog, slopes=False, profile=False, means=False)
        panel = dialog.controls["Estimated marginal means"][1]
        panel.enabled.setChecked(True)
        _tick_items(panel.factor_list, ["A"])
        panel.values_edits["Z"].setText("-0,5; 0,5")
        self.assertEqual(dialog.options()[conditional.VALUES], {"Z": [-0.5, 0.5]})

    def test_a_value_that_is_not_a_number_stays_open_and_names_the_field(self):
        dialog = self.prepared()
        configure(dialog)
        panel = dialog.controls["Estimated marginal means"][1]
        panel.values_edits["Z"].setText("1, abc")
        dialog.accept()
        self.app.processEvents()
        self.assertIsNone(dialog.result)
        self.assertTrue(dialog.banner.isVisible())
        self.assertIn("abc", dialog.banner.text())
        self.assertIs(dialog.focusWidget(), next(iter(panel.values_edits.values())))

    def test_italian_error_text_keeps_the_names_literal(self):
        set_language("it")
        dialog = self.prepared()
        configure(dialog)
        panel = dialog.controls[conditional.SLOPES][1]
        panel.held_edits["Z"].setText("1; due")
        dialog.accept()
        self.app.processEvents()
        self.assertIsNone(dialog.result)
        self.assertIn("deve essere un numero finito", dialog.banner.text())
        self.assertIn("due", dialog.banner.text())
        self.assertIs(dialog.focusWidget(), panel.held_edits["Z"])

    def test_a_bad_confidence_or_grid_focuses_its_own_field(self):
        cases = ((conditional.PROFILE, "confidence", "150"), (conditional.PROFILE, "points", "1"),
                 (conditional.SLOPES, "confidence", "0"))
        for key, attribute, text in cases:
            with self.subTest(panel=key, field=attribute):
                dialog = self.prepared()
                configure(dialog)
                panel = dialog.controls[key][1]
                getattr(panel, attribute).setText(text)
                dialog.accept()
                self.app.processEvents()
                self.assertIsNone(dialog.result)
                self.assertTrue(dialog.banner.isVisible())
                self.assertIs(dialog.focusWidget(), getattr(panel, attribute))

    def test_a_term_that_needs_its_lower_terms_is_refused_from_a_saved_recipe(self):
        recipe = {"Response": "Y", "Factors": ["A", "B"], "Interaction order": 2, COVARIATES: ["X"],
                  REFERENCES: {"X": 0}, TERMS: [{"Covariates": ["X"], "Factors": ["A", "B"]}]}
        dialog = self.dialog(recipe)
        # The dialog repairs what it shows: the lower terms are ticked together with the higher one.
        panel = dialog.controls[COVARIATES][1]
        self.assertEqual(_ticked(panel.terms), ["X × A × B"])
        dialog.accept()
        self.app.processEvents()
        self.assertIsNone(dialog.result)
        self.assertIn("strong hierarchy", dialog.banner.text())
        self.assertIs(dialog.focusWidget(), panel.terms)

    def test_a_table_over_its_limit_is_refused_before_the_calculation(self):
        dialog = self.prepared()
        configure(dialog, slopes=False)
        panel = dialog.controls[conditional.PROFILE][1]
        panel.points.setText("2000")
        panel.held_edits["Z"].setText(", ".join(str(number) for number in range(40)))
        dialog.accept()
        self.app.processEvents()
        self.assertIsNone(dialog.result)
        self.assertTrue(dialog.banner.isVisible())
        self.assertIn(str(conditional.MAX_PROFILE_ROWS), dialog.banner.text().replace(",", "").replace(" ", ""))

    # -- appearance ---------------------------------------------------------------------------------------
    def test_light_and_dark_style_the_new_notes_with_tokens_only(self):
        from trama_qt import theme
        dialog = self.prepared()
        configure(dialog)
        theme.apply(self.app, dark=False)
        light = self.app.styleSheet()
        theme.apply(self.app, dark=True)
        dark = self.app.styleSheet()
        theme.apply(self.app, dark=False)
        self.assertNotEqual(light, dark)
        for widget in dialog.findChildren(type(dialog.banner)):
            self.assertNotIn("#", widget.styleSheet(), widget.objectName())

    def test_the_new_page_and_labels_exist_in_italian(self):
        set_language("it")
        dialog = self.prepared()
        self.assertIn("Analisi con covariate", [dialog.tabs.tabText(i) for i in range(dialog.tabs.count())])
        self.assertTrue(dialog.controls[conditional.SLOPES][1].enabled.text())
        self.assertNotEqual(dialog.controls[conditional.SLOPES][1].enabled.text(),
                            "Report simple slopes of a covariate")

    def test_emulated_screens_keep_the_dialog_with_the_new_page_inside_the_display(self):
        cases = (("100", 1024, 768, 96), ("150", 1366, 768, 144))
        for name, width, height, dpi in cases:
            with self.subTest(scale=name):
                with tempfile.TemporaryDirectory() as directory:
                    config = Path(directory) / "schermo.json"
                    config.write_text(json.dumps({"screens": [{
                        "name": "s", "x": 0, "y": 0, "width": width, "height": height,
                        "logicalDpi": dpi, "logicalBaseDpi": 96, "dpr": 1.0}]}), encoding="utf-8")
                    env = os.environ.copy()
                    env["QT_QPA_PLATFORM"] = f"offscreen:configfile={config.name}"
                    project = str(Path(__file__).resolve().parents[1])
                    env["PYTHONPATH"] = os.pathsep.join(filter(None, (project, env.get("PYTHONPATH"))))
                    env.pop("QT_SCALE_FACTOR", None)
                    fixture = ROOT / "tests/data/ancova-extended/casi/bilanciato.csv"
                    probe = subprocess.run([sys.executable, "-c", PROBE, fixture], cwd=config.parent,
                                           env=env, check=False, capture_output=True, text=True)
                self.assertEqual(probe.returncode, 0, probe.stderr)
                screen_w, screen_h, dialog_w, dialog_h, button, page = (int(part) for part in probe.stdout.split())
                self.assertLessEqual(dialog_w, screen_w)
                self.assertLessEqual(dialog_h, screen_h)
                self.assertGreaterEqual(button, 1)
                self.assertGreaterEqual(page, 1)


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class AncovaWindowTests(unittest.TestCase):
    """Dialog, worker, results, linked graph, save, reopen, recalculation, format and export."""

    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        from trama_qt.window import MainWindow
        set_language("en")
        self.addCleanup(set_language, "en")
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.window = MainWindow()
        self.window.project.dirty = False
        self.window.error = lambda error: self.fail(f"error shown: {error}")
        self.window.show()
        self.addCleanup(self._close)
        self.app.processEvents()

    def _close(self):
        self.window.project.dirty = False
        self.window.close()
        self.app.processEvents()

    def wait(self, timeout=90):
        end = time.monotonic() + timeout
        while self.window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.02)
        self.app.processEvents()
        self.assertIsNone(self.window.job, "calculation still running")

    def open_frame(self, frame, name="ancova"):
        path = self.folder / f"{name}.csv"
        frame.to_csv(path, index=False)
        self.window.open_path(path)
        self.app.processEvents()
        self.assertEqual(self.window.selected, ("data", name))

    @contextmanager
    def drive(self, *steps):
        from trama_qt.analysis_dialog import AnalysisDialog
        queue = list(steps)

        def run(dialog):
            self.assertTrue(queue, f"unexpected dialog: {dialog.banner.text()}")
            dialog.show()
            self.app.processEvents()
            accepted = queue.pop(0)(dialog)
            return QDialog.DialogCode.Accepted if accepted and dialog.result else QDialog.DialogCode.Rejected

        with mock.patch.object(AnalysisDialog, "exec", run):
            yield
        self.assertEqual(queue, [], "a step did not run")

    def fill(self, dialog):
        configure(dialog)
        dialog.accept()
        return True

    def run_case(self):
        from analisi import workbench
        self.open_frame(case())
        fit = workbench.engine._factorial_anova_components
        with mock.patch.object(workbench.engine, "_factorial_anova_components", wraps=fit) as traced:
            with self.drive(self.fill):
                self.window.analyze(method=METHOD)
            self.wait()
        return traced

    def test_one_fit_gives_the_tables_and_one_linked_graph(self):
        traced = self.run_case()
        self.assertEqual(traced.call_count, 1)
        project = self.window.project
        self.assertEqual(len(project.runs), 2)
        parent, graph = project.runs
        self.assertEqual(parent.method, METHOD)
        for sheet in ("ANOVA (type III)", "Estimated marginal means", "Simple slopes", "Simple slope comparisons",
                      "Prediction profile"):
            self.assertIn(sheet, parent.result.tables)
        self.assertNotIn(conditional.LINKED_PROFILE, parent.options)
        self.assertEqual(graph.method, ancova_profile_plot.METHOD)
        self.assertEqual((graph.source.analysis_id, graph.source.table), (parent.uid, conditional.PROFILE_SHEET))
        self.assertIsNone(graph.calculation_error)
        self.assertIsNotNone(graph.result.figure)
        axes = graph.result.figure.axes[0]
        self.assertEqual(axes.get_xlabel(), "X")
        self.assertEqual(axes.get_ylabel(), "Y")
        self.assertGreaterEqual(len(axes.lines), 4)

    def test_without_the_switch_there_is_no_graph(self):
        self.open_frame(case())

        def only_tables(dialog):
            configure(dialog, linked=False)
            dialog.accept()
            return True

        with self.drive(only_tables):
            self.window.analyze(method=METHOD)
        self.wait()
        self.assertEqual(len(self.window.project.runs), 1)

    def test_the_numbers_of_the_window_match_the_oracle_tables(self):
        self.run_case()
        parent = self.window.project.runs[0]
        tables = parent.result.tables
        slopes = tables["Simple slopes"].copy()
        slopes["cell"] = slopes["A"] + "/" + slopes["B"]
        slopes = slopes.rename(columns={"Slope": "estimate", "CI low": "lower", "CI high": "upper"})
        report = []
        wanted = pd.read_csv(reference.DATA / "attesi" / "bilanciato-pendenze.tsv", sep="\t")
        reference.compare("pendenze", slopes.loc[:, ["cell", "Z", "estimate", "SE", "df", "t", "p", "lower", "upper"]],
                          wanted, ["cell", "Z"], report)
        self.assertEqual(report[0][1], [])

    def test_reopen_from_disk_fits_once_on_first_use_and_reuses_the_profile(self):
        from analisi import workbench
        self.run_case()
        project = self.window.project
        ids = [run.uid for run in project.runs]
        profile = project.runs[0].result.tables[conditional.PROFILE_SHEET].copy()
        path = self.folder / "ancova.alab"
        project.save(path)
        self.assertTrue(self.window.close_project())
        self.assertTrue(self.window.project.is_empty())
        fit = workbench.engine._factorial_anova_components
        with mock.patch.object(workbench.engine, "_factorial_anova_components", wraps=fit) as traced:
            self.window.open_path(path)
            self.wait()
            reopened = self.window.project
            self.assertIsNot(reopened, project)
            self.assertEqual(reopened.path, path)
            traced.assert_not_called()
            self.window.open_sheet(("graph", 1))
            self.wait()
            self.assertEqual(traced.call_count, 1)
            self.window.open_sheet(("result", 0))
            self.window.open_sheet(("graph", 1))
            self.wait()
            self.assertEqual(traced.call_count, 1)
        self.assertEqual([run.uid for run in reopened.runs], ids)
        graph = reopened.runs[1]
        self.assertIsNotNone(graph.result.figure)
        pd.testing.assert_frame_equal(reopened.runs[0].result.tables[conditional.PROFILE_SHEET], profile)
        self.assertEqual(reopened.runs[0].options[conditional.SLOPE_HELD], {"Z": [-0.5, 0.5]})
        self.assertEqual(reopened.runs[0].options[TERMS][0], {"Covariates": ["X"], "Factors": ["A"]})

    def test_changing_the_parameters_keeps_the_same_graph_and_does_not_duplicate_it(self):
        self.run_case()
        project = self.window.project
        ids = [run.uid for run in project.runs]

        def again(dialog):
            dialog.controls[conditional.PROFILE][1].points.setText("5")
            dialog.accept()
            return True

        with self.drive(again):
            self.window.change_parameters()
        self.wait()
        self.assertEqual([run.uid for run in project.runs], ids)
        curve = project.runs[0].result.tables["Prediction profile"]
        self.assertEqual(len(curve[curve["Row type"] == "Profile"]), 4 * 2 * 5)
        lines = project.runs[1].result.figure.axes[0].lines
        self.assertTrue(any(len(line.get_xdata()) >= 5 for line in lines))

    def first_curve(self):
        figure = self.window.project.runs[1].result.figure
        return np.array(figure.axes[0].lines[0].get_ydata(), dtype=float)

    def test_an_edit_or_an_exclusion_recalculates_the_tables_and_redraws_the_graph(self):
        self.run_case()
        window = self.window
        project = window.project
        before = self.first_curve()
        slope_before = float(project.runs[0].result.tables["Simple slopes"]["Slope"].iloc[0])
        df_before = int(project.runs[0].result.tables["ANOVA (type III)"].loc["Residual", "df"])
        window.open_sheet(("data", "ancova"))
        model = window.sheet.model()
        self.assertTrue(model.setData(model.index(0, 4), "100"))  # the first response
        self.app.processEvents()
        self.wait()
        for run in project.runs:
            self.assertIsNone(run.calculation_error)
        self.assertNotEqual(float(project.runs[0].result.tables["Simple slopes"]["Slope"].iloc[0]), slope_before)
        edited = self.first_curve()
        self.assertFalse(np.allclose(before, edited))
        window.sheet.setCurrentIndex(model.index(1, 4))
        window.toggle_exclusion()
        self.app.processEvents()
        self.wait()
        for run in project.runs:
            self.assertIsNone(run.calculation_error)
        self.assertEqual(int(project.runs[0].result.tables["ANOVA (type III)"].loc["Residual", "df"]), df_before - 1)
        self.assertFalse(np.allclose(edited, self.first_curve()))

    def test_a_calculation_that_fails_leaves_an_explicit_state_and_the_next_fix_recovers(self):
        self.run_case()
        window = self.window
        project = window.project
        window.open_sheet(("data", "ancova"))
        # Exclude every response of the last cell: its slopes cannot be fitted, so the ANOVA reports it.
        window.error = lambda error: None
        window.sheet.select_block(27, 4, 35, 4)
        window.toggle_exclusion()
        self.app.processEvents()
        self.wait()
        parent, graph = project.runs
        self.assertIsNotNone(parent.calculation_error)
        self.assertIsNotNone(graph.calculation_error)
        # Taking the exclusion off restores both.
        window.sheet.select_block(27, 4, 35, 4)
        window.toggle_exclusion()
        self.app.processEvents()
        self.wait()
        parent, graph = project.runs
        self.assertIsNone(parent.calculation_error)
        self.assertIsNone(graph.calculation_error)
        self.assertIsNotNone(graph.result.figure)

    def test_a_cancelled_recalculation_keeps_the_previous_recipe_and_results_and_the_window_stays_usable(self):
        from copy import deepcopy
        from analisi import workbench
        self.run_case()
        window, project = self.window, self.window.project
        options = deepcopy(project.runs[0].options)
        slopes = project.runs[0].result.tables["Simple slopes"].copy()
        controls, start = [], window._start

        def capture(future, control, done, label):
            controls.append(control)
            return start(future, control, done, label)

        real = workbench.engine._factorial_anova_components

        def cancelling(*args, **kwargs):
            end = time.monotonic() + 10
            while not controls and time.monotonic() < end:
                time.sleep(0.01)
            controls[0].cancel.set()
            return real(*args, **kwargs)

        def more_points(dialog):
            dialog.controls[conditional.PROFILE][1].points.setText("5")
            dialog.accept()
            return True

        with mock.patch.object(window, "_start", capture), \
                mock.patch.object(workbench.engine, "_factorial_anova_components", cancelling):
            with self.drive(more_points):
                window.change_parameters()
            self.wait()
        self.assertEqual(len(project.runs), 2)
        self.assertEqual(project.runs[0].options, options)
        self.assertIsNone(project.runs[0].calculation_error)
        pd.testing.assert_frame_equal(project.runs[0].result.tables["Simple slopes"], slopes)
        self.assertIsNotNone(project.runs[1].result.figure)
        with self.drive(more_points):
            window.change_parameters()
        self.wait()
        self.assertEqual(project.runs[0].options[conditional.PROFILE_POINTS], 5)
        self.assertIsNone(project.runs[1].calculation_error)

    def test_format_graph_zoom_and_exports(self):
        from trama_qt.graph_format import GraphFormatDialog
        from trama_qt.window import export_graph
        self.run_case()
        project = self.window.project
        graph = project.runs[1]
        self.window.open_sheet(("graph", 1))
        self.wait()
        figure = graph.result.figure
        dialog = GraphFormatDialog(self.window, figure.axes[0], graph.style or {})
        dialog.texts["title"].setText("Prediction profile of Y")
        dialog.grid.setChecked(True)
        dialog.accept()
        self.assertIsNotNone(dialog.result)
        project.apply_format(graph, dialog.result)
        self.window.show_sheet(*self.window.selected)
        dialog.deleteLater()
        self.assertEqual(project.runs[1].result.figure.axes[0].get_title(), "Prediction profile of Y")
        for suffix, header in (("png", b"\x89PNG"), ("svg", b"<?xml"), ("pdf", b"%PDF")):
            path = self.folder / f"profile.{suffix}"
            export_graph(project.runs[1].result.figure, path)
            self.assertTrue(path.exists() and path.stat().st_size > 500, suffix)
            self.assertTrue(path.read_bytes().startswith(header), suffix)
        svg = (self.folder / "profile.svg").read_text(encoding="utf-8")
        self.assertIn("Prediction profile of Y", svg)

    def test_a_wide_profile_legend_can_scroll_at_a_narrow_window(self):
        data = case()
        data["A"] = data["A"].replace({
            "A0": "Controllo seconda somministrazione – 100 mg",
            "A1": "Trattamento seconda somministrazione – 100 mg",
        })
        self.open_frame(data)
        self.window.resize(810, 660)

        def long_labels(dialog):
            configure(dialog)
            dialog.controls[conditional.PROFILE][1].held_edits["Z"].setText(values(-1, -.6, -.2, .2, .6, 1))
            dialog.accept()
            return True

        with self.drive(long_labels):
            self.window.analyze(method=METHOD)
        self.wait()
        self.window.open_sheet(("graph", 1))
        self.wait()
        canvas = self.window.page.canvases[0]
        view = self.window.page.figure_view
        canvas.draw()
        self.app.processEvents()
        figure = canvas.figure
        legend = figure.axes[0].get_legend()
        self.assertEqual(len(legend.get_texts()), 24)
        box = legend.get_window_extent(canvas.get_renderer())
        self.assertGreaterEqual(box.x0, 0)
        self.assertLessEqual(box.x1, figure.bbox.width)
        self.assertGreater(max(view.horizontalScrollBar().maximum(), view.verticalScrollBar().maximum()), 0)

    def test_the_profile_sheet_is_exported_with_every_digit(self):
        from trama_qt.window import safe_csv
        self.run_case()
        table = self.window.project.runs[0].result.tables["Prediction profile"]
        path = self.folder / "profile.csv"
        safe_csv(path, table, index=False)
        again = pd.read_csv(path)
        np.testing.assert_array_equal(again["Fit"].to_numpy(dtype=float), table["Fit"].to_numpy(dtype=float))
        np.testing.assert_array_equal(again["Prediction high"].to_numpy(dtype=float),
                                      table["Prediction high"].to_numpy(dtype=float))


PROBE = r"""
import sys
import os
from PySide6.QtWidgets import QApplication
import pandas as pd
from analisi.i18n import set_language
from trama_qt.analysis_dialog import AnalysisDialog
from trama_qt import theme

set_language("en")
app = QApplication(["trama-ancova-scale"])
theme.load_fonts()
theme.apply(app)
frame = pd.read_csv(sys.argv[1]).drop(columns=["ID", "Usa"])
dialog = AnalysisDialog(None, frame, current=("Multifactor ANOVA", {}), only="Multifactor ANOVA")
dialog.show()
dialog.tabs.setCurrentIndex(dialog.tabs.count() - 1)
app.processEvents()
screen = dialog.screen().availableGeometry()
button = dialog.run_button
assert button.width() + 4 >= button.sizeHint().width(), (button.width(), button.sizeHint().width())
page = dialog.tabs.currentWidget().width()
print(screen.width(), screen.height(), dialog.width(), dialog.height(), button.width(), page)
"""


if __name__ == "__main__":
    unittest.main()
