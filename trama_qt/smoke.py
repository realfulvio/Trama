"""Desktop acceptance of the Qt window: ``python -m trama_qt --smoke FOLDER``.

Runs on the real screen (not offscreen) in English and Italian. It opens a small project, calculates a result,
graphs and a layout, opens every window command that shows a dialog, drives a Multifactor ANOVA through its real
editors (model terms, an error with focus, the fix, Type I order, Cancel, save, reopen and recalculation), its
planned contrasts (trama_qt/planned_contrasts_smoke.py) and its estimated marginal means
(trama_qt/marginal_means_smoke.py), and writes into FOLDER:

- ``<lang>-<name>.png``: the main window on each sheet and every dialog, as drawn at the current scale;
- ``report.txt``: screen, scale and Qt version, then every problem found;
- ``status.txt``: ``PASS`` or ``FAIL``.

A dialog fails when it does not fit the available screen or when a button, check box or label is narrower than
its text needs (clipped at this scale). Exit code 0 on PASS, 1 on FAIL.
"""
from contextlib import contextmanager
from pathlib import Path
import time
import traceback

import pandas as pd
from PySide6 import __version__ as PYSIDE_VERSION
from PySide6.QtCore import QEvent, QRect, Qt
from PySide6.QtWidgets import QAbstractButton, QApplication, QDialog, QLabel, QMessageBox, QToolButton, QWidget

from .status_label import StatusLabel

LANGUAGES = ("en", "it")


class Smoke:
    def __init__(self, folder, size=None):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.app = QApplication.instance()
        self.problems, self.shots, self.language = [], 0, "en"
        self.notes = []
        self.window = None
        self.scenario = None
        self.size = size

    # -- checks ---------------------------------------------------------------------------------------
    def problem(self, text):
        self.problems.append(f"[{self.language}] {text}")

    def screen_rect(self, widget):
        screen = widget.screen() or self.app.primaryScreen()
        return screen.availableGeometry()

    def check(self, widget, name):
        """Fits the screen; no visible button, check box or one-line label is clipped."""
        frame = widget.frameGeometry()
        available = self.screen_rect(widget)
        if frame.width() > available.width() or frame.height() > available.height():
            self.problem(f"{name}: {frame.width()}×{frame.height()} does not fit the screen "
                         f"{available.width()}×{available.height()}")
        for child in widget.findChildren(QWidget):
            if not child.isVisibleTo(widget) or QWidget.width(child) <= 0:
                continue
            if isinstance(child, QToolButton) and child.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonIconOnly:
                continue  # Its label is in the tooltip by design, as on the Tk Classica toolbar.
            if isinstance(child, StatusLabel) and (child.toolTip() == child.text()
                                                   or child.toolTip().startswith(child.text() + "\n")):
                continue  # Status labels paint an ellipsis and keep the full message in the tooltip.
            if isinstance(child, QAbstractButton) and child.text():
                needed = child.minimumSizeHint().width()
            elif isinstance(child, QLabel) and child.text() and not child.wordWrap() and child.pixmap().isNull():
                needed = child.minimumSizeHint().width()
            else:
                continue
            if QWidget.width(child) + 1 < needed:
                text = child.text().replace("\n", " ")[:60]
                self.problem(f"{name}: '{text}' is {QWidget.width(child)} px wide, its text needs {needed} px")

    def shot(self, widget, name):
        self.app.processEvents()
        self.check(widget, name)
        path = self.folder / f"{self.language}-{name}.png"
        if not widget.grab().save(str(path)):
            self.problem(f"{name}: screenshot not written")
        self.shots += 1
        # The smoke drives Qt without exec(); release sheets and dialogs that already closed.
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def dialog(self, dialog, name):
        """Show a dialog the smoke built itself, record it and close it."""
        dialog.show()
        self.app.processEvents()
        self.shot(dialog, name)
        dialog.reject()
        dialog.deleteLater()

    @contextmanager
    def dialogs(self, prefix):
        """Every dialog a command opens is shown, recorded and cancelled instead of waiting for a click."""
        original = QDialog.exec
        seen = []

        def capture(dialog):
            if isinstance(dialog, QMessageBox):
                self.problem(f"{prefix}: message shown: {dialog.text()}")
                return QMessageBox.StandardButton.Ok
            name = f"{prefix}-{type(dialog).__name__}"
            seen.append(name)
            dialog.show()
            self.app.processEvents()
            self.shot(dialog, name)
            dialog.reject()
            return QDialog.DialogCode.Rejected

        QDialog.exec = capture
        try:
            yield seen
        finally:
            QDialog.exec = original
        if not seen:
            self.problem(f"{prefix}: no dialog opened")

    # -- project -----------------------------------------------------------------------------------
    def wait(self, timeout=120):
        end = time.monotonic() + timeout
        while self.window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.02)
        self.app.processEvents()
        if self.window.job is not None:
            raise RuntimeError("calculation still running")

    def calculate(self, method, options):
        from .analysis_dialog import AnalysisDialog
        window = self.window
        title = "groups"
        frame = window.project.tables[title].frame(mask_excluded=True)
        dialog = AnalysisDialog(window, frame, current=(method, {}))
        for name, value in options.items():
            control = dialog.controls[name][1]
            if isinstance(value, list) and hasattr(control, "item"):
                from PySide6.QtCore import Qt
                for row in range(control.count()):
                    item = control.item(row)
                    item.setCheckState(Qt.CheckState.Checked if item.text() in value else Qt.CheckState.Unchecked)
        values = dialog.options()
        dialog.deleteLater()
        values.update(options)
        candidate = window.project.candidate(title, method, values)
        window.calculate_candidate(candidate, frame, None)
        self.wait()
        run = window.project.runs[-1]
        if run.result is None or run.calculation_error:
            raise RuntimeError(f"{method} was not calculated: {run.calculation_error}")
        return window.project.runs.index(run)

    def build(self):
        from analisi.grid_data import clipboard_decimal_mark, copy_block
        from analisi.layout_geometry import AUTO_PAPER, WHITE
        from analisi.presentation import Layout
        window = self.window
        data = self.folder / "groups.csv"
        pd.DataFrame({"Control": [4.1, 5.0, 4.7, 5.3, 4.9, 5.1], "Treated": [5.9, 6.3, 6.1, 5.7, 6.6, 6.2]}).to_csv(
            data, index=False)
        window.open_path(data)
        self.wait()
        dataset = window.project.tables["groups"]
        before = dataset.raw.copy()
        window.sheet.setCurrentIndex(window.sheet.model().index(0, 0))
        copied = copy_block(before, (0, 0, 0, 0), dataset.excluded, decimal_mark=clipboard_decimal_mark())
        window.toolbar.buttons["cut"].click()
        actual = self.app.clipboard().text()
        cut_ok = pd.isna(dataset.raw.iat[0, 0]) and actual.rstrip("\r\n") == copied.rstrip("\r\n")
        self.expect(cut_ok, "worksheet toolbar cut did not copy and clear the selected cell")
        window.actions["undo"].trigger()
        restored = dataset.raw.equals(before)
        self.expect(restored, "worksheet undo did not restore the cell after cutting")
        if cut_ok and restored:
            self.notes.append(f"[{self.language}] worksheet toolbar cut and undo OK")
        refs = {"result": self.calculate("Transform", {"Variables": ["Control", "Treated"],
                                                       "Operation": "Absolute value"}),
                "paired": self.calculate("Paired t-test (columns)", {"First": "Control", "Second": "Treated"}),
                "column": self.calculate("Column graph", {"Variables": ["Control", "Treated"]}),
                "box": self.calculate("Box / violin plot", {"Variables": ["Control", "Treated"]}),
                "xy": self.calculate("XY series", {"X": "Control", "Y columns": ["Treated"]})}
        runs = window.project.runs
        layout = Layout("Figure 1", 2, [runs[refs["column"]].reference, runs[refs["box"]].reference],
                        AUTO_PAPER, WHITE)
        refs["layout"] = window.project.put_layout(layout)
        window.refresh()
        return refs

    # -- the run -----------------------------------------------------------------------------------
    def run_language(self, language):
        from analisi.i18n import set_language
        from . import theme
        from .window import MainWindow
        self.language = language
        set_language(language)
        theme.install_qt_translations(self.app, language)
        self.window = window = MainWindow()
        window.error = lambda error: self.problem(f"error shown: {error}")
        available = self.screen_rect(window)
        width, height = self.size or (1280, 800)
        window.resize(min(width, available.width()), min(height, available.height()))
        window.show()
        theme.keep_on_screen(window)
        self.app.processEvents()
        if self.size is not None:
            self.notes.append(f"[{language}] Requested {width}×{height}, actual window {window.width()}×{window.height()}")
        try:
            self.shot(window, "home")
            if self.scenario is not None:  # --scenario NAME: only that part of the acceptance.
                SCENARIOS[self.scenario](self, window)
                return
            refs = self.build()
            window.project.dirty = False
            pages = [("data", ("data", "groups")), ("result", ("result", refs["result"])),
                     ("graph-column", ("graph", refs["column"])), ("graph-xy", ("graph", refs["xy"])),
                     ("layout", ("layout", refs["layout"]))]
            for name, ref in pages:
                window.open_sheet(ref)
                self.wait()
                self.shot(window, f"page-{name}")
            self.shot(window.toolbar, "classic-toolbar")

            window.open_sheet(("data", "groups"))
            text = self.folder / "import.txt"
            text.write_text("ID;Dose;Response\n1;0,5;10,2\n2;1,0;11,8\n", encoding="utf-8")
            for name, command in (("analyze", window.analyze), ("layout", window.new_layout),
                                  ("info", window.new_info), ("family", window.duplicate_family),
                                  ("pdf", window.export_pdf_bundle),
                                  ("text-import", lambda: window.open_path(text, import_data=True))):
                with self.dialogs(name):
                    command()
            window.actions["formula"].trigger()
            panel = window.formula_editor
            if panel is None or not window.sheet.isVisible():
                self.problem("formula: the editor and worksheet are not visible together")
            else:
                panel.name.setText("Difference")
                panel.expression.setPlainText("=Control *")
                panel.apply_button.click()
                if not panel.problem.isVisible():
                    self.problem("formula: invalid expression was not shown in the editor")
                panel.expression.setPlainText("=Control * 2")
                if window.sheet.formula_columns != (0,):
                    self.problem("formula: the referenced worksheet column was not marked")
                self.shot(window, "formula-editor")
                panel.cancel_button.click()
                if "Difference" in window.project.tables["groups"].formulas or window.sheet.formula_columns:
                    self.problem("formula: cancelling did not clear the draft")
            window.open_sheet(("result", refs["result"]))
            with self.dialogs("change-input"):
                window.change_input_result()
            window.open_sheet(("graph", refs["column"]))
            self.wait()
            for name, command in (("format", window.format_graph), ("figure-styles", window.graph_style_presets),
                                  ("annotations", window.edit_annotations),
                                  ("shapes", window.edit_shapes), ("pairwise", window.pairwise_comparisons),
                                  ("export-options", window.export_with_options)):
                with self.dialogs(name):
                    command()
            window.toggle_inspector()
            self.shot(window, "inspector")
            window.dispose_inspector()
            self.editors(window, refs)
            from .batch_export_smoke import check_in_smoke
            check_in_smoke(self, window)
            from .batch_figure_styles_smoke import check_in_smoke as check_batch_styles
            check_batch_styles(self, window)
            self.gallery(window)
            self.anova(window)
            from .planned_contrasts_smoke import exercise as planned_contrasts
            planned_contrasts(self, window)
            from .marginal_means_smoke import exercise as marginal_means
            marginal_means(self, window)
            from .global_fit_smoke import exercise as global_fit
            global_fit(self, window)
            from .reshape_smoke import exercise as reshape_long_wide  # Reshape long and wide (0.96)
            reshape_long_wide(self, window)
            from .join_smoke import exercise as worksheet_join
            worksheet_join(self, window)
            from .projects_smoke import run as project_tabs
            project_tabs(self, window)
            from .report_smoke import run as analysis_report
            analysis_report(self, window)
            from .templates_smoke import run as analysis_templates
            analysis_templates(self, window)
            from .excel_smoke import run as excel_workbook
            excel_workbook(self, window, timings=language == LANGUAGES[0])
            from .repeat_smoke import run as repeat_analysis
            repeat_analysis(self, window)
            from .canvas_smoke import check_canvas
            self.notes += check_canvas(self)  # Last: it replaces the project with its own.
        except Exception:  # noqa: BLE001 - the report must say what broke, then the next language runs.
            self.problem("stopped:\n" + traceback.format_exc())
        finally:
            for session in window.sessions:
                session.project.dirty = False
            window.close()
            window.deleteLater()
            self.app.processEvents()
            self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def editors(self, window, refs):
        """The sub-dialogs that Format Graph and the drawing lists open, built directly."""
        from .annotations import AnnotationEditor
        from .axis_breaks import AxisBreaksDialog
        from .axis_guides import AxisBandsDialog, AxisGuidesDialog, BandEditor, GuideEditor
        from .legend import LegendEditor
        from .shapes import ShapeEditor
        figure = window.project.runs[refs["column"]].result.figure
        axes = figure.axes[0]
        xy = window.project.runs[refs["xy"]].result.figure.axes[0]
        for name, dialog in (("guides", lambda: AxisGuidesDialog(window, axes, [])),
                             ("bands", lambda: AxisBandsDialog(window, axes, [])),
                             ("guide-editor", lambda: GuideEditor(window, axes)),
                             ("band-editor", lambda: BandEditor(window, axes)),
                             ("breaks", lambda: AxisBreaksDialog(window, xy, {})),
                             ("legend", lambda: LegendEditor(window, figure, {})),
                             ("annotation-editor", lambda: AnnotationEditor(window, axes)),
                             ("shape-editor", lambda: ShapeEditor(window, axes))):
            try:
                self.dialog(dialog(), name)
            except Exception as error:  # noqa: BLE001
                self.problem(f"{name}: {type(error).__name__}: {error}")

    def anova(self, window):
        """Multifactor ANOVA through the real editors: model terms, an error with focus, the fix, Type I
        order, Run, a cancelled change, save, reopen and recalculation (synthetic 2×2 data, literal names)."""
        from copy import deepcopy
        from unittest import mock
        from analisi.anova_terms import ALLOW_NONHIERARCHICAL, MODEL_TERMS, OMITTED_LOWER_TERMS
        from analisi.anova_terms import SELECTED, TERM_SELECTION, label
        from analisi.anova_ss import KEY as SUMS_OF_SQUARES, TYPE_I
        from PySide6.QtCore import Qt, QTimer
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QComboBox
        from .analysis_dialog import AnalysisDialog
        from .shortcuts_dialog import ShortcutsDialog
        a, b = "Treatment $", "Visit : phase"
        data = self.folder / "anova.csv"
        pd.DataFrame({"Response": [9, 11, 13, 15, 15, 17, 23, 25, 12, 22, 26],
                      a: ["Control"] * 4 + ["Drug"] * 4 + ["Control", "Drug", "Drug"],
                      b: ["Start", "Start", "End", "End"] * 2 + ["Start", "End", "End"]}).to_csv(data, index=False)
        window.open_path(data)
        self.wait()

        def choose(dialog, field, value):
            combo = dialog.controls[field][1]
            combo.setCurrentIndex(combo.findData(value))

        def new_model(dialog):
            factors = dialog.controls["Factors"][1]
            for row in range(factors.count()):
                item = factors.item(row)
                item.setCheckState(Qt.CheckState.Checked if item.text() in (a, b) else Qt.CheckState.Unchecked)
            dialog.tabs.setCurrentIndex(0)
            kinds = dialog.findChild(QComboBox, "anovaColumnTypeFilter")
            kinds.setCurrentIndex(kinds.findData("numeric"))
            visible = [factors.item(i).text() for i in range(factors.count()) if not factors.item(i).isHidden()]
            self.expect(visible == ["Response"] and dialog.options()["Factors"] == [a, b],
                        "anova: filtering columns changed the assigned factors or showed the wrong types")
            self.shot(dialog, "anova-variables-filtered")
            kinds.setCurrentIndex(kinds.findData("all"))
            self.shot(dialog, "anova-variables")
            dialog.tabs.setCurrentIndex(1)
            choose(dialog, TERM_SELECTION, SELECTED)
            editor = dialog.controls[MODEL_TERMS][1]
            editor.boxes[(a, b)].setChecked(True)
            editor.boxes[(a,)].setChecked(False)
            editor.boxes[(b,)].setChecked(False)
            dialog.tabs.widget(1).ensureWidgetVisible(editor)
            self.shot(dialog, "anova-terms")
            dialog.tabs.setCurrentIndex(0)
            dialog.accept()  # the interaction alone breaks the hierarchy
            self.app.processEvents()
            if dialog.result is not None or not dialog.banner.isVisible():
                self.problem("anova: an interaction without its main effects was accepted")
            if dialog.tabs.currentIndex() != 1 or dialog.focusWidget() is not editor.add_button:
                self.problem(f"anova: the error did not focus Add required terms ({dialog.focusWidget()})")
            self.shot(dialog, "anova-error")
            editor.add_button.click()
            choose(dialog, SUMS_OF_SQUARES, TYPE_I)
            order = dialog.anova.order
            order.list.setCurrentRow(0)
            order.down.click()
            dialog.tabs.widget(1).ensureWidgetVisible(order)
            self.shot(dialog, "anova-type-one")
            squeezed = [box.text() for box in editor.boxes.values()
                        if box.isVisible() and box.height() < box.minimumSizeHint().height()]
            if squeezed:
                self.problem(f"anova: term check boxes drawn below their height: {squeezed}")
            dialog.accept()
            return dialog.result is not None

        def change_then_cancel(dialog):
            dialog.tabs.setCurrentIndex(1)
            dialog.anova.order.list.setCurrentRow(0)
            dialog.anova.order.down.click()
            dialog.controls[MODEL_TERMS][1].boxes[(a, b)].setChecked(False)
            self.shot(dialog, "anova-cancelled-change")
            dialog.reject()
            return False

        steps = [new_model]
        execute = AnalysisDialog.exec

        def drive(dialog):
            if not steps:
                self.problem(f"anova: unexpected dialog: {dialog.banner.text()}")
                return QDialog.DialogCode.Rejected
            step = steps.pop(0)
            errors = []

            def interact():
                try:
                    accepted = step(dialog)
                    dialog.done(QDialog.DialogCode.Accepted if accepted else QDialog.DialogCode.Rejected)
                except Exception as error:
                    errors.append(error)
                    dialog.reject()

            QTimer.singleShot(0, dialog, interact)
            result = execute(dialog)
            if errors:
                raise errors[0]
            return result

        expected = [[b], [a], [b, a]]
        with mock.patch.object(AnalysisDialog, "exec", drive):
            window.analyze(method="Multifactor ANOVA")
            self.wait()
            run = window.project.runs[-1]
            if run.method != "Multifactor ANOVA" or run.result is None:
                raise RuntimeError("Multifactor ANOVA was not calculated")
            if run.options.get("Factors") != [b, a] or run.options.get(MODEL_TERMS) != expected:
                self.problem(f"anova: recipe {run.options.get('Factors')} {run.options.get(MODEL_TERMS)}")
            if list(run.result.tables["Model terms"].index) != [label(term) for term in expected]:
                self.problem("anova: Model terms sheet does not list the selected terms")
            self.shot(window, "anova-result")
            confirmed, result = deepcopy(run.options), run.result
            steps.append(change_then_cancel)
            window.change_parameters()
            self.wait()
            if run.options != confirmed or window.project.runs[-1].result is not result:
                self.problem("anova: Cancel changed the confirmed analysis")
        saved = self.folder / "anova.alab"
        window.project.save(saved)
        window.close_project()
        window.open_path(saved)
        self.wait()
        index = next(i for i, item in enumerate(window.project.runs) if item.method == "Multifactor ANOVA")
        window.open_sheet(("result", index))
        self.wait()
        reopened = window.project.runs[index]
        if reopened.options != confirmed or reopened.result is None:
            self.problem("anova: the reopened analysis differs or was not recalculated")
        self.shot(window, "anova-reopened")

        def nonhierarchical(dialog):
            dialog.tabs.setCurrentIndex(1)
            editor = dialog.controls[MODEL_TERMS][1]
            editor.group_selection[1].click()
            dialog.accept()
            self.expect(dialog.result is None and dialog.focusWidget() is editor.add_button,
                        "anova: strong hierarchy did not report the missing terms")
            option = editor.allow_nonhierarchical
            option.setChecked(True)
            self.expect(not dialog.banner.isVisible(), "anova: the corrected hierarchy warning stayed visible")
            option.setFocus()
            dialog.tabs.widget(1).ensureWidgetVisible(option)
            self.shot(dialog, "anova-nonhierarchical-options")
            QTest.keyClick(option, Qt.Key.Key_Tab)
            self.expect(dialog.focusWidget() is not option, "anova: Tab did not move focus from the hierarchy option")
            with mock.patch.object(ShortcutsDialog, "exec", return_value=QDialog.DialogCode.Rejected) as shortcuts:
                QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_F1)
            self.expect(shortcuts.called and dialog.isVisible(), "anova: F1 did not open the shortcuts")
            dialog.run_button.setFocus()
            QTest.keyClick(dialog.run_button, Qt.Key.Key_Return)
            return dialog.result is not None

        steps.append(nonhierarchical)
        with mock.patch.object(AnalysisDialog, "exec", drive):
            window.change_parameters()
        self.wait()
        run = window.project.runs[index]
        terms = run.result.tables["Model terms"]
        self.expect(run.options.get(ALLOW_NONHIERARCHICAL) is True and run.options[MODEL_TERMS] == [[b, a]],
                    "anova: the recipe did not retain the interaction alone")
        self.expect(list(terms.index) == [label((b, a))] and OMITTED_LOWER_TERMS in terms,
                    "anova: the terms sheet did not identify omitted lower-order terms")
        # For these two-level factors the interaction has two values, −1 and +1.
        # With an intercept it is equivalent to fitting the means of those two groups independently.
        source = pd.read_csv(data)
        y = source["Response"]
        coding = (source[a] == "Control") == (source[b] == "Start")
        residual = y - y.groupby(coding).transform("mean")
        error = float(residual @ residual)
        centered = y - y.mean()
        statistic = (float(centered @ centered) - error) / (error / (len(y) - 2))
        table = run.result.tables["ANOVA (type I)"]
        self.expect(abs(float(table.at[label((b, a)), "F"]) - statistic) < 1e-10,
                    "anova: interaction statistic differs from the two-group oracle")
        window.result_tabs.setCurrentIndex(list(run.result.tables).index("Model terms"))
        self.shot(window, "anova-nonhierarchical-terms")
        saved = self.folder / "anova-nonhierarchical.alab"
        window.project.save(saved)
        window.close_project()
        window.open_path(saved)
        self.wait()
        window.open_sheet(("result", index))
        self.wait()
        run = window.project.runs[index]
        self.expect(run.options.get(ALLOW_NONHIERARCHICAL) is True and run.result is not None
                    and run.result.tables["ANOVA (type I)"].equals(table),
                    "anova: the nonhierarchical result did not survive save and reopen")
        if run.result is not None:
            self.shot(window, "anova-nonhierarchical-reopened")

    # -- the gallery -------------------------------------------------------------------------------
    def previews(self, gallery, timeout=40):
        """Wait until every visible card that can have a preview has one."""
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            for _ in range(8):
                self.app.processEvents()
                time.sleep(0.01)
            shown = [entry for entry in gallery.visible_entries() if entry.previewable]
            if (gallery.service.task is None and not gallery.service.queue and not gallery._scan_timer.isActive()
                    and all(gallery.service.cache.get(entry) is not None for entry in shown)):
                return
        self.problem("gallery: previews were not drawn in time")

    def expect(self, condition, text):
        if not condition:
            self.problem(f"gallery: {text}")

    def gallery(self, window):
        """View → Gallery on a project that was just opened (no result yet), then recalculated and broken."""
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QFileDialog
        from analisi.layout_geometry import AUTO_PAPER, WHITE
        from analisi.presentation import Layout
        from . import theme

        project = window.project
        project.layouts.clear()  # One numbered layout of two graphs, as a user names them: "Figure 1".
        runs = project.runs
        graphs = [index for index, run in enumerate(runs) if run.method in ("Column graph", "Box / violin plot")]
        project.put_layout(Layout("Figure 1", 2, [runs[index].reference for index in graphs], AUTO_PAPER, WHITE))
        path = self.folder / f"gallery-{self.language}.alab"
        project.save(path)
        window.close_project()
        window.open_path(path)  # Opened from the file: every sheet waits for its calculation.
        self.wait()
        window.project.dirty = False
        project = window.project
        xy = next(index for index, run in enumerate(project.runs) if run.method == "XY series")
        project.runs[xy].label = "Calibration $ A"
        window.open_sheet(("data", "groups"))
        self.shot(window, "gallery-origin")
        before = [run.result for run in project.runs]

        window.actions["gallery"].trigger()
        self.app.processEvents()
        page = window.gallery
        if page is None:
            self.problem("gallery: the Gallery action did not open the gallery")
            return
        self.expect(page.view.objectName() == "sheetGallery" and page.search.objectName() == "gallerySearch",
                    "object names of the list and the search box")
        self.expect(page.view.model().rowCount() == len([e for e in page.entries]), "every card is listed")
        self.expect(all(run.result is a for run, a in zip(project.runs, before)),
                    "opening the gallery calculated or replaced a result")
        self.previews(page)
        self.shot(window, "gallery-pending")  # Placeholders say that there is no result yet.
        QTest.keyClicks(page.search, "$")
        self.app.processEvents()
        self.expect(page.view.model().rowCount() == 1, f"search $ found {page.view.model().rowCount()} cards")
        self.shot(window, "gallery-search-dollar")
        page.view.setFocus()
        QTest.keyClick(page.view, Qt.Key.Key_Return)  # Another sheet, with Enter: calculated the ordinary way.
        self.wait()
        self.expect(window.gallery is None and window.selected == ("graph", xy), "Enter did not open the graph")
        self.expect(project.runs[xy].result is not None and all(
            run.result is None for index, run in enumerate(project.runs) if index != xy), "only the opened sheet "
                    "should be calculated")
        self.shot(window, "gallery-opened-graph")

        window.actions["gallery"].trigger()  # The "$" search is remembered: it is a state of the view.
        page = window.gallery
        self.expect(page is not None and page.search.text() == "$", "the search text is not remembered")
        self.previews(page)
        self.shot(window, "gallery-ready-card")
        entry = page.entries and next((e for e in page.entries if e.ref == ("graph", xy)), None)
        thumb = page.service.cache.get(entry) if entry is not None else None
        self.expect(thumb is not None and thumb.pixmap is not None, "the calculated graph has no preview")
        first = thumb
        page.search.clear()
        self.app.processEvents()
        self.expect(page.view.model().rowCount() == len(page.entries), "clearing the search lists every card")
        for row in range(page.view.model().rowCount()):  # The numbered layout opens as a layout.
            if page.view.model().entry(row).name == "Figure 1":
                page.view.setCurrentIndex(page.view.model().index(row))
        page.view.setFocus()
        QTest.keyClick(page.view, Qt.Key.Key_Return)
        self.wait()
        self.expect(window.selected is not None and window.selected[0] == "layout", "the layout did not open as a layout")
        self.shot(window, "gallery-opened-layout")

        window.open_sheet(("graph", xy))  # Recalculate: the preview must follow.
        self.wait()
        window.recalculate()
        self.wait()
        window.actions["gallery"].trigger()
        page = window.gallery
        self.previews(page)
        self.shot(window, "gallery-recalculated")
        entry = next((e for e in page.entries if e.ref == ("graph", xy)), None)
        again = page.service.cache.get(entry) if entry is not None else None
        self.expect(again is not None and again is not first, "the preview was not redrawn after the recalculation")
        page.closed.emit()  # Esc: back to the sheet it came from.
        self.expect(window.gallery is None and window.selected == ("graph", xy), "Back did not return to the graph")

        export = self.folder / f"gallery-export-{self.language}.png"  # Export from the page, as before.
        original = QFileDialog.getSaveFileName
        QFileDialog.getSaveFileName = staticmethod(lambda *args, **kwargs: (str(export), "PNG (*.png)"))
        try:
            window.export()
        finally:
            QFileDialog.getSaveFileName = original
        self.expect(export.is_file() and export.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n", "the figure was not exported")

        window.project.dirty = False  # A graph whose calculation fails the first time it is opened.
        window.close_project()
        window.open_path(path)
        self.wait()
        project = window.project
        box = next(index for index, run in enumerate(project.runs) if run.method == "Column graph")
        project.runs[box].options["Variables"] = ["Missing column"]  # Column graph 1/2 of the layout "Figure 1".
        window.actions["gallery"].trigger()
        page = window.gallery
        for row in range(page.view.model().rowCount()):
            if page.view.model().entry(row).ref == ("graph", box):
                page.view.setCurrentIndex(page.view.model().index(row))
        page.view.setFocus()
        QTest.keyClick(page.view, Qt.Key.Key_Return)  # The ordinary calculation fails: a message, not a dialog.
        self.wait()
        self.expect(project.runs[box].result is None and project.runs[box].calculation_error, "the failure was not kept")
        window.actions["gallery"].trigger()
        page = window.gallery
        self.previews(page)
        states = {e.ref: e.state for e in page.entries}
        self.expect(states.get(("graph", box)) == "error", f"a failed calculation is {states.get(('graph', box))}")
        self.expect(states.get(("layout", 0)) == "error", f"its layout is {states.get(('layout', 0))}")
        self.shot(window, "gallery-error")
        page.closed.emit()

        theme.apply(self.app, dark=True)  # The same page in the dark theme.
        window.actions["gallery"].trigger()
        page = window.gallery
        self.shot(window, "gallery-dark")
        theme.apply(self.app, dark=False)
        page.closed.emit()
        window.open_sheet(("graph", xy))  # One calculated graph, so that there is a preview to clean up.
        self.wait()
        window.actions["gallery"].trigger()
        page = window.gallery
        self.previews(page)

        service = page.service
        self.expect(len(service.cache) > 0, "no preview to clean up")
        window.close_gallery()  # Closing frees every preview and every result it held.
        self.expect(len(service.cache) == 0 and service.task is None and not service.queue,
                    "the preview cache was not emptied when the gallery closed")
        window.actions["gallery"].trigger()
        page = window.gallery
        self.previews(page)
        service = page.service
        window.project.dirty = False
        window.new_project()  # Another project: nothing of the old one stays.
        self.expect(window.gallery is None and len(service.cache) == 0,
                    "the previews of the old project survived a new project")

    def report(self):
        from analisi import blas_threads

        screen = self.app.primaryScreen()
        geometry = screen.availableGeometry() if screen else QRect()
        lines = [f"Trama Qt smoke · PySide6 {PYSIDE_VERSION} · platform {self.app.platformName()}",
                 f"Screen {screen.name() if screen else '?'}: available {geometry.width()}×{geometry.height()}, "
                 f"device pixel ratio {screen.devicePixelRatio() if screen else '?'}, "
                 f"logical DPI {screen.logicalDotsPerInch() if screen else '?'}",
                 f"BLAS configured before NumPy: {blas_threads.BEFORE_NUMPY}",
                 f"Screenshots: {self.shots}", ""]
        lines += self.problems or ["No problems found."]
        if self.notes:
            lines += ["", "Desktop checks (widget events at the current display scale):", *self.notes]
        (self.folder / "report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        status = "FAIL" if self.problems else "PASS"
        (self.folder / "status.txt").write_text(status + "\n", encoding="utf-8")
        return status


def _excel_scenario(smoke, window):
    from .excel_smoke import run as excel_workbook
    excel_workbook(smoke, window, timings=smoke.language == LANGUAGES[0])


def _worksheet_preview_scenario(smoke, window):
    window.project.add_tables({"groups": pd.DataFrame({"Dose": [1., 2., 4., 8.], "Response": [4., 7., 8., 10.]})})
    window.show_sheet("data", "groups")
    index = smoke.calculate("XY series", {"X": "Dose", "Y columns": ["Response"]})
    run = window.project.runs[index]
    original = run.result.figure
    title = original.axes[0].get_title()
    window.open_sheet(("data", run.title))
    sheet = window.sheet
    window.actions["worksheet_preview"].trigger()
    preview = window.page.worksheet_preview
    preview.choice.setCurrentIndex(preview.choice.findData(run.uid))
    preview.format_box.click()
    inspector = window.inspector
    if inspector is None or preview.canvas is None:
        smoke.problem("the worksheet has no preview or formatting panel")
        return
    smoke.shot(window, "worksheet-preview")
    inspector.widgets["title"].setText("Control / Treatment")
    inspector._now("title")
    smoke.expect(original.axes[0].get_title() == title, "the preview changed the original figure")
    smoke.expect(inspector.apply(), "the worksheet Inspector failed to apply")
    smoke.expect(original.axes[0].get_title() == "Control / Treatment", "the graph did not receive the style")
    inspector.cancel()
    smoke.expect(window.sheet is sheet and window.job is None, "the preview replaced or recalculated the worksheet")
    preview.open_button.click()
    smoke.expect(window.selected == ("graph", index), "Open graph did not select the linked figure")
    smoke.shot(window, "worksheet-linked-graph")


def _number_format_scenario(smoke, window):
    from .number_format_smoke import run as number_format
    number_format(smoke, window, timings=smoke.language == LANGUAGES[0])


def _repeat_scenario(smoke, window):
    from .repeat_smoke import run as repeat_analysis
    repeat_analysis(smoke, window)


def _batch_figure_styles_scenario(smoke, window):
    smoke.build()
    from .batch_figure_styles_smoke import check_in_smoke as check_batch_styles
    check_batch_styles(smoke, window)


def _axis_previews_scenario(smoke, window):
    from .axis_previews_smoke import run
    run(smoke, window)


def _special_cells_walsh_scenario(smoke, window):
    from .special_cells_walsh_smoke import run
    run(smoke, window)


def _formula_assistance_scenario(smoke, window):
    from .formula_assistance_smoke import run
    run(smoke, window)


def _worksheet_properties_scenario(smoke, window):
    from .worksheet_properties_smoke import run as worksheet_properties
    worksheet_properties(smoke, window)


def _layout_crop_scenario(smoke, window):
    from PySide6.QtCore import QTimer
    from PySide6.QtTest import QTest

    from analisi.layout_panels import panel_rectangle
    from .layout_dialog import LayoutGraphDialog
    from .layout_geometry_dialog import PanelPositionDialog

    ref = ("layout", smoke.build()["layout"])
    window.open_sheet(ref)
    smoke.wait()
    controller = window.page.layout_selection
    controller.select((0,))
    before = panel_rectangle(controller.panels[0])

    def crop():
        dialog = smoke.app.activeModalWidget()
        if not isinstance(dialog, PanelPositionDialog):
            smoke.problem("the layout panel did not open its geometry dialog")
            if dialog is not None:
                dialog.reject()
            return
        try:
            dialog.tabs.setCurrentIndex(1)
            for field, value in zip(dialog.crop_fields, (1., .6, -1., 0.), strict=True):
                field.setValue(value)
            smoke.shot(dialog, "layout-crop-dialog")
            field = dialog.crop_fields[-1]
            field.setFocus()
            QTest.keyClick(field, Qt.Key.Key_Return)
            smoke.expect(dialog.targets is not None, "Enter did not apply the crop")
        finally:
            if dialog.isVisible():
                dialog.reject()

    QTimer.singleShot(100, crop)
    window.actions["layout_position"].trigger()
    after = panel_rectangle(window.page.layout_selection.panels[0])
    smoke.expect(before[:2] == after[:2], "crop moved the panel anchor")
    smoke.expect(abs(before[2] - after[2]) < 1e-8 and abs((before[3] - after[3]) * 2.54 - .6) < 1e-8,
                 "crop did not preserve width and remove 0.6 cm of height")
    smoke.shot(window, "layout-cropped")
    root = smoke.folder / f"{smoke.language}-layout-cropped"
    layout = window.project.layouts[ref[1]]
    for suffix in (".pdf", ".svg"):
        window.project.export_layout(layout, root.with_suffix(suffix))
    window.project.save(root.with_suffix(".alab"))

    def clear():
        dialog = smoke.app.activeModalWidget()
        if not isinstance(dialog, LayoutGraphDialog):
            smoke.problem("the layout panel did not open its graph selector")
            if dialog is not None:
                dialog.reject()
            return
        dialog.graphs.setFocus()
        QTest.keyClick(dialog.graphs, Qt.Key.Key_Home)
        smoke.shot(dialog, "layout-clear-dialog")
        QTest.keyClick(dialog.graphs, Qt.Key.Key_Return)
        if dialog.isVisible():
            dialog.reject()

    window.page.layout_selection.select((0,))
    QTimer.singleShot(100, clear)
    window.actions["replace_layout_graph"].trigger()
    cleared = window.project.layouts[ref[1]]
    controller = window.page.layout_selection
    smoke.expect(cleared.panels == [None, layout.panels[1]], "clearing changed more than one panel")
    smoke.expect(panel_rectangle(controller.panels[0]) == after, "clearing changed the panel rectangle")
    smoke.shot(window, "layout-cleared")
    path = smoke.folder / f"{smoke.language}-layout-cleared.alab"
    window.project.save(path)
    window.close_project()
    window.open_path(path)
    window.open_sheet(ref)
    smoke.wait()
    controller = window.page.layout_selection
    smoke.expect(controller.panels[0].figure is None and panel_rectangle(controller.panels[0]) == after,
                 "the empty panel and its geometry did not reopen")

    def embed():
        dialog = smoke.app.activeModalWidget()
        if not isinstance(dialog, LayoutGraphDialog) or not dialog.embed.isEnabled():
            smoke.problem("the graph selector did not offer to embed the drawing")
            if dialog is not None:
                dialog.reject()
            return
        dialog.embed.setFocus()
        QTest.keyClick(dialog.embed, Qt.Key.Key_Space)
        smoke.shot(dialog, "layout-embed-dialog")
        QTest.keyClick(dialog.embed, Qt.Key.Key_Return)
        if dialog.isVisible():
            dialog.reject()

    QTimer.singleShot(100, embed)
    window.place_layout_graph(0)
    layout = window.project.layouts[ref[1]]
    picture = layout.arrangement.picture(0)
    smoke.expect(picture is not None and not layout.empty_panels, "the panel did not embed a drawing")
    root = smoke.folder / f"{smoke.language}-layout-picture"
    window.project.export_layout(layout, root.with_suffix(".pdf"))
    window.project.save(root.with_suffix(".alab"))
    window.close_project()
    window.open_path(root.with_suffix(".alab"))
    window.open_sheet(ref)
    smoke.wait()
    smoke.expect(window.project.layouts[ref[1]].arrangement.picture(0) == picture,
                 "the embedded drawing did not survive reopening")
    smoke.shot(window, "layout-picture")


def _layout_background_scenario(smoke, window):
    from dataclasses import replace

    ref = ("layout", smoke.build()["layout"])
    layout = window.project.layouts[ref[1]]
    arrangement = replace(layout.arrangement, offsets=((1, -.36, .12),), scales=((1, .75),))
    window.project.put_layout(replace(layout, arrangement=arrangement, background="#e4ebf3"), ref[1])
    window.open_sheet(ref)
    window.page.layout_selection.select((1,))
    command = window.actions["layout_clear_background"]
    smoke.expect(command.isEnabled() and not command.isChecked(), "the panel has no background command")
    smoke.shot(window, "panel-background-before")
    command.trigger()
    smoke.expect(command.isChecked(), "the panel background command did not remain checked")
    smoke.shot(window, "panel-background-after")
    window.undo()
    smoke.expect(not window.project.layouts[ref[1]].arrangement.clear_backgrounds, "the background did not undo")
    window.undo(redo=True)
    layout = window.project.layouts[ref[1]]
    smoke.expect(layout.arrangement.clear_backgrounds == (1,), "the background did not redo")
    root = smoke.folder / f"{smoke.language}-panel-background"
    for suffix in (".pdf", ".svg", ".png"):
        window.project.export_layout(layout, root.with_suffix(suffix))
    window.project.save(root.with_suffix(".alab"))
    window.close_project()
    window.open_path(root.with_suffix(".alab"))
    window.open_sheet(ref)
    smoke.wait()
    smoke.expect(window.project.layouts[ref[1]].arrangement.clear_backgrounds == (1,),
                 "the panel background did not survive reopening")


def _layout_copy_center_scenario(smoke, window):
    from dataclasses import replace

    from PySide6.QtTest import QTest

    from analisi.layout_panels import enclosing_rectangle

    ref = ("layout", smoke.build()["layout"])
    layout = window.project.layouts[ref[1]]
    window.project.put_layout(replace(layout, paper="A4 landscape"), ref[1])
    window.open_sheet(ref)
    controller = window.page.layout_selection
    controller.select((0, 1))
    window.actions["layout_group"].trigger()
    grouped = window.project.layouts[ref[1]]
    controller = window.page.layout_selection
    before = enclosing_rectangle(controller.panels, (0, 1))
    QTest.keyClick(controller.canvas, Qt.Key.Key_D, Qt.KeyboardModifier.ControlModifier)
    controller = window.page.layout_selection
    copies = window.project.layouts[ref[1]]
    smoke.expect(copies.panels == grouped.panels * 2 and controller.selected == {2, 3}, "Ctrl+D did not copy the group")
    smoke.expect(copies.arrangement.groups == ((0, 1), (2, 3)), "the copied panels lost their group")
    after = enclosing_rectangle(controller.panels, (0, 1))
    smoke.expect(all(abs(a - b) < 1e-8 for a, b in zip(before, after, strict=True)),
                 "the original panels moved when a row was added")
    smoke.shot(window, "layout-panels-copied")
    window.actions["layout_center_page"].trigger()
    controller = window.page.layout_selection
    left, top, right, bottom = enclosing_rectangle(controller.panels, (2, 3))
    smoke.expect(abs(left + right - controller.page[0]) < 1e-8 and abs(top + bottom - controller.page[1]) < 1e-8,
                 "the duplicated group did not center on the page")
    layout = window.project.layouts[ref[1]]
    window.undo()
    smoke.expect(window.project.layouts[ref[1]] == copies, "centering did not undo")
    window.undo(redo=True)
    smoke.expect(window.project.layouts[ref[1]] == layout, "centering did not redo")
    smoke.shot(window, "layout-panels-centered-preview")
    root = smoke.folder / f"{smoke.language}-layout-panels-centered"
    for suffix in (".pdf", ".svg", ".png"):
        window.project.export_layout(layout, root.with_suffix(suffix))
    window.project.save(root.with_suffix(".alab"))
    window.close_project()
    window.open_path(root.with_suffix(".alab"))
    window.open_sheet(ref)
    smoke.wait()
    smoke.expect(window.project.layouts[ref[1]] == layout, "the arranged groups did not survive reopening")


def _layout_rulers_scenario(smoke, window):
    from dataclasses import replace

    from PySide6.QtTest import QTest

    from .window import ZOOM_LEVELS

    ref = ("layout", smoke.build()["layout"])
    layout = replace(window.project.layouts[ref[1]], paper="A4 landscape")
    window.project.put_layout(layout, ref[1])
    window.open_sheet(ref)
    smoke.app.processEvents()
    view = window.page.layout_view
    root = smoke.folder / f"{smoke.language}-layout-page"
    baseline = root.with_name(root.name + "-baseline.png")
    window.project.export_layout(layout, baseline)

    view.canvas.setFocus()
    QTest.keyClick(view.canvas, Qt.Key.Key_R, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier)
    QTest.keyClick(view.canvas, Qt.Key.Key_G, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier
                   | Qt.KeyboardModifier.ShiftModifier)
    smoke.app.processEvents()
    smoke.expect(view.top.isVisible() and view.left.isVisible() and view.overlay.lines,
                 "the ruler and grid shortcuts did not show the layout aids")
    smoke.shot(window, "layout-rulers-fit")
    scale = view.pixels_per_mm

    window._set_status_zoom(ZOOM_LEVELS.index(200))
    smoke.app.processEvents()
    horizontal, vertical = view.view.horizontalScrollBar(), view.view.verticalScrollBar()
    horizontal.setValue(horizontal.maximum() // 3)
    vertical.setValue(vertical.maximum() // 3)
    smoke.app.processEvents()
    smoke.expect(view.pixels_per_mm > 1.8 * scale, "the rulers did not scale with the layout")
    point = view.visible_page(view.overlay).center().toPoint()
    target = view.corner.mapFromGlobal(view.overlay.mapToGlobal(point))
    QTest.mousePress(view.corner, Qt.MouseButton.LeftButton, pos=view.corner.rect().center())
    QTest.mouseMove(view.corner, target)
    smoke.expect(view.overlay.guide == ("both", view.overlay.mapToGlobal(point)),
                 "the ruler corner did not place the two guides under the pointer")
    smoke.shot(window, "layout-rulers-guides")
    for suffix in (".pdf", ".svg", ".png"):
        window.project.export_layout(layout, root.with_suffix(suffix))
    smoke.expect(root.with_suffix(".png").read_bytes() == baseline.read_bytes(),
                 "the grid or guides appeared in the exported layout")
    QTest.mouseRelease(view.corner, Qt.MouseButton.LeftButton, pos=target)
    smoke.expect(view.overlay.guide is None, "the temporary guides stayed visible after release")
    smoke.expect(window.project.layouts[ref[1]] == layout, "the view tools edited the project")
    window.project.save(root.with_suffix(".alab"))


def _graph_axis_click_scenario(smoke, window):
    from .graph_axis_click_smoke import check_axis_clicks
    check_axis_clicks(smoke, window)

def _graph_legend_direct_scenario(smoke, window):
    from .graph_legend_direct_smoke import check_direct_legend
    check_direct_legend(smoke, window)

def _xy_series_layers_scenario(smoke, window):
    from .xy_series_layers_smoke import check_xy_series_layers
    check_xy_series_layers(smoke, window)

def _imported_xy_errors_scenario(smoke, window):
    from .imported_xy_error_smoke import check_imported_xy_errors
    check_imported_xy_errors(smoke, window)

def _imported_xy_layout_scenario(smoke, window):
    from .imported_xy_layout_smoke import check_imported_xy_layout
    check_imported_xy_layout(smoke, window)

def _grouped_series_scenario(smoke, window):
    from .grouped_series_smoke import check_grouped_series
    check_grouped_series(smoke, window)

def _grouped_placement_scenario(smoke, window):
    from .grouped_placement_smoke import check_grouped_placement
    check_grouped_placement(smoke, window)

def _grouped_spacing_scenario(smoke, window):
    from .grouped_spacing_smoke import check_grouped_bar_spacing
    check_grouped_bar_spacing(smoke, window)

def _grouped_bar_style_scenario(smoke, window):
    from .grouped_bar_style_smoke import check_grouped_bar_style
    check_grouped_bar_style(smoke, window)

def _bar_series_appearance_scenario(smoke, window):
    from .bar_series_appearance_smoke import check_bar_series_appearance
    check_bar_series_appearance(smoke, window)

def _filled_selection_scenario(smoke, window):
    from .worksheet_filled_selection_smoke import check_filled_selection
    check_filled_selection(smoke, window)

def _workspace_pane_scenario(smoke, window):
    from .workspace_pane_smoke import check_workspace_panes
    check_workspace_panes(smoke, window)

def _linked_sheets_scenario(smoke, window):
    from .linked_sheets_smoke import check_linked_sheets
    check_linked_sheets(smoke, window)

def _result_table_keys_scenario(smoke, window):
    from .result_table_keys_smoke import check_result_table_keys
    check_result_table_keys(smoke, window)


def _bubble_multivariate_scenario(smoke, window):
    from .bubble_multivariate_smoke import check_bubble_multivariate
    check_bubble_multivariate(smoke, window)


def _pca_supplementary_scenario(smoke, window):
    from .pca_supplementary_smoke import check_pca_supplementary
    check_pca_supplementary(smoke, window)


def _kmeans_new_observations_scenario(smoke, window):
    from .kmeans_new_observations_smoke import check_kmeans_new_observations
    check_kmeans_new_observations(smoke, window)


def _release_120_scenario(smoke, window):
    from .release_120_smoke import check_release_120
    check_release_120(smoke, window)


def _xy_transform_scenario(smoke, window):
    from .xy_transform_smoke import check_xy_transform
    check_xy_transform(smoke, window)


def _curve_pipeline_scenario(smoke, window):
    from .curve_pipeline_smoke import check_curve_pipeline
    check_curve_pipeline(smoke, window)

def _auc_uncertainty_scenario(smoke, window):
    from .auc_uncertainty_smoke import check_auc_uncertainty
    check_auc_uncertainty(smoke, window)

def _auc_worksheet_scenario(smoke, window):
    from .auc_worksheet_smoke import check_auc_worksheet
    check_auc_worksheet(smoke, window)


def _segmental_scenario(smoke, window):
    from .segmental_smoke import check_segmental
    check_segmental(smoke, window)

def _breakpoint_ci_scenario(smoke, window):
    from .segmental_smoke import check_segmental
    check_segmental(smoke, window, profile=True)

def _release_143_scenario(smoke, window):
    from .release_143_smoke import check_release_143
    check_release_143(smoke, window)


def _text_info_scenario(smoke, window):
    from .text_info_smoke import run
    run(smoke, window)


def _info_notes_scenario(smoke, window):
    from .info_notes_smoke import run
    run(smoke, window)


def _xy_error_bands_scenario(smoke, window):
    from .release_153_worksheet_smoke import check_xy_bands
    check_xy_bands(smoke, window)


def _project_search_scenario(smoke, window):
    from .release_153_worksheet_smoke import check_project_search
    check_project_search(smoke, window)


def _analysis_defaults_scenario(smoke, window):
    from .analysis_defaults_smoke import check_analysis_defaults
    check_analysis_defaults(smoke, window)


SCENARIOS = {"qt-analysis-defaults": _analysis_defaults_scenario,
             "qt-xy-error-bands": _xy_error_bands_scenario, "qt-project-search": _project_search_scenario,
             "qt-axis-previews": _axis_previews_scenario,
             "qt-special-cells-walsh": _special_cells_walsh_scenario,
             "qt-formula-assistance": _formula_assistance_scenario,
             "qt-worksheet-properties": _worksheet_properties_scenario, "qt-excel-workbook": _excel_scenario, "qt-worksheet-preview": _worksheet_preview_scenario,
             "qt-info-notes": _info_notes_scenario,
             "qt-text-info": _text_info_scenario,
             "qt-number-format": _number_format_scenario, "qt-repeat-analysis": _repeat_scenario,
             "qt-batch-figure-styles": _batch_figure_styles_scenario, "qt-layout-crop": _layout_crop_scenario,
             "qt-layout-background": _layout_background_scenario, "qt-layout-copy-center": _layout_copy_center_scenario,
             "qt-layout-rulers": _layout_rulers_scenario, "qt-graph-axis-click": _graph_axis_click_scenario,
             "qt-graph-legend-direct": _graph_legend_direct_scenario, "qt-xy-series-layers": _xy_series_layers_scenario,
             "qt-xy-transform": _xy_transform_scenario, "qt-curve-pipeline": _curve_pipeline_scenario,
             "qt-auc-uncertainty": _auc_uncertainty_scenario, "qt-auc-worksheet-series": _auc_worksheet_scenario,
             "qt-anova-terms": Smoke.anova,
             "qt-segmental": _segmental_scenario, "qt-breakpoint-ci": _breakpoint_ci_scenario,
             "qt-release-143": _release_143_scenario,
             "qt-imported-xy-errors": _imported_xy_errors_scenario,
             "qt-imported-xy-layout": _imported_xy_layout_scenario,
             "qt-grouped-series": _grouped_series_scenario, "qt-grouped-placement": _grouped_placement_scenario,
             "qt-grouped-bar-spacing": _grouped_spacing_scenario, "qt-grouped-bar-style": _grouped_bar_style_scenario,
             "qt-bar-series-appearance": _bar_series_appearance_scenario, "qt-filled-selection": _filled_selection_scenario,
             "qt-workspace-panes": _workspace_pane_scenario, "qt-linked-sheets": _linked_sheets_scenario,
             "qt-result-table-keys": _result_table_keys_scenario, "qt-bubble-multivariate": _bubble_multivariate_scenario,
             "qt-release-120": _release_120_scenario, "qt-pca-supplementary": _pca_supplementary_scenario,
             "qt-kmeans-new-observations": _kmeans_new_observations_scenario}


def run(folder, languages=LANGUAGES, scenario=None, *, size=None):
    """Run the acceptance in each language; returns "PASS" or "FAIL" (also written to ``status.txt``).
    ``scenario`` (a key of ``SCENARIOS``) runs only that part."""
    from analisi.i18n import active_language, set_language
    if scenario is not None and scenario not in SCENARIOS:
        raise ValueError(f"Unknown smoke scenario: {scenario}. Choose {', '.join(SCENARIOS)}.")
    smoke = Smoke(folder, size)
    smoke.scenario = scenario
    previous = active_language()
    try:
        for language in languages:
            smoke.run_language(language)
    finally:
        set_language(previous)
        from . import theme
        theme.install_qt_translations(smoke.app, previous)
    return smoke.report()
