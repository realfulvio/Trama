"""Recalculate the requested diagnostic outputs of an imported multifactor ANOVA."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import numpy as np
from scipy.stats import norm, rankdata

from analisi import anova_diagnostics as diag, workbench
from tests.test_legacy_recipes import var
from trama_qt.project import Project, run_view


def write_project(path, tests, graphs, *, presentation=False, saved_only=False, residual_units=False):
    a, b = {"varIdx": 0, "varID": var("a")}, {"varIdx": 1, "varID": var("b", 1)}
    content = {
        "model": {"response": {"variable": {"id": var("y", 2)}, "definition": ""},
                  "predictor": {"variables": [{"id": a["varID"], "effectType": "FIXED"},
                                              {"id": b["varID"], "effectType": "FIXED"}],
                                "definition": [[], [a], [b], [a, b]]}},
        "postTests": {"type": "NO_TESTS"},
        "residuals": {"diagnostics": tests, "graphs": graphs},
    }
    method = "MULTI_FACTOR_ANOVA"
    records = {
        "document.json": {"sheets": {"data": ["data"], "analyses": ["model"]}},
        "data/sheets/data/sheet.json": {"title": "Observations", "table": {
            "uid": "raw", "format": "multivariable", "dataFormat": "y_single", "dataSets": ["a", "b", "y"]}},
        "analyses/model/sheet.json": {"analysisClass": method, "title": "Treatment and time",
                                      "inputSheets": [{"uid": "data"}], "isAllDataAnalyzed": True},
        "analyses/model/parameters.json": {"analysisClass": method, "version": "0.0.0", "content": content},
        **{f"data/sets/{key}.json": {"title": label} for key, label in
           {"a": "Treatment", "b": "Time", "y": "Response"}.items()},
    }
    if presentation:
        records["document.json"]["uiSettings"] = {
            "viewMode": "sheet", "currentSheetType": "Analysis", "currentSheets": {"analysis": "model"},
        }
        records["analyses/model/sheet.json"].update(uid="model", floatingNotes=["review", "compatibility"])
        records["analyses/model/floating_notes/review.json"] = {
            "@class": "FloatingNote", "uid": "review", "isAuto": False, "isCollapsed": True, "color": "blue",
            "position": "180;140", "positionCollapsed": "1030;725", "size": {"width": 540, "height": 300},
            "screenWidth": {"width": 1600, "height": 900}, "screenDPI": 96,
            "text": {"string": "Read α\r\nResiduals", "formatting": [
                {"range": "0~3", "attributes": {"fontWeight": "bold"}},
            ]},
        }
        records["analyses/model/floating_notes/compatibility.json"] = {
            "@class": "FloatingNote", "uid": "compatibility", "isCompatibilityNote": True,
            "text": {"string": "Made by an earlier release."},
        }
    if saved_only:
        sheet = records["analyses/model/sheet.json"]
        sheet.update(analysisClass="UNAVAILABLE_ANALYSIS", currentResultSheet="detail",
                     resultSheets=[{"uid": "overview"}, {"uid": "detail"}])
        for view in ("overview", "detail"):
            records[f"analyses/model/result_sheets/{view}.json"] = {
                "name": view.capitalize(), "dataSheet": view, "isVisible": True,
            }
            records[f"data/sheets/{view}/sheet.json"] = {"table": {
                "uid": view, "format": "column", "dataFormat": "y_single", "dataSets": [view],
            }}
            records[f"data/sets/{view}.json"] = {"title": view.capitalize()}
    if residual_units:
        records["analyses/model/sheet.json"]["resultSheets"] = [{"uid": "qq", "title": "QQ plot"}]
        records["analyses/model/result_sheets/qq.json"] = {"name": "QQ plot", "dataSheet": "qq"}
        records["data/sheets/qq/sheet.json"] = {"table": {
            "uid": "qq", "format": "xy", "dataFormat": "y_single", "xDataSet": "actual", "dataSets": ["expected"],
        }}
        records["data/sets/actual.json"] = {"title": "Actual residual"}
        records["data/sets/expected.json"] = {"title": "Predicted residual"}
    with ZipFile(path, "w") as archive:
        for name, value in records.items():
            archive.writestr(name, json.dumps(value))
        archive.writestr("data/tables/raw/data.csv",
                         "A,Early,1\nA,Early,3\nA,Early,5\nA,Late,7\nA,Late,8\nA,Late,9\n"
                         "B,Early,9\nB,Early,10\nB,Early,11\nB,Late,14\nB,Late,17\nB,Late,20\n")
        if saved_only:
            archive.writestr("data/tables/overview/data.csv", "11\n")
            archive.writestr("data/tables/detail/data.csv", "29\n")
        if residual_units:
            archive.writestr("data/tables/qq/data.csv", "-2,-2.1\n2,2.1\n")


def refresh(project, runs):
    job = project.plan_refresh(runs)
    return project.apply_refresh(job, project.run_refresh(job))


class ImportedANOVADiagnosticsTests(unittest.TestCase):
    def test_saved_qq_axes_are_preserved_on_a_linked_and_recalculated_graph(self):
        raw = np.array([-2., 0., 2., -1., 0., 1., -1., 0., 1., -3., 0., 3.])
        expected = raw.mean() + raw.std(ddof=1) * norm.ppf((rankdata(raw) - 0.5) / len(raw))
        with TemporaryDirectory() as folder:
            source = Path(folder) / "qq.pzt"
            write_project(source, {}, {"qqPlot": True}, residual_units=True)
            project = Project()
            project.load(source)
            saved = Path(folder) / "qq.alab"
            project.save(saved)
            project = Project()
            project.load(saved)
            graph, = (run for run in project.runs if run.method == diag.METHOD)
            self.assertEqual(graph.options[diag.QQ_SCALE], diag.QQ_RESPONSE)
            self.assertEqual(refresh(project, [graph]), [])
            points = graph.result.figure.axes[0].collections[0].get_offsets()
            np.testing.assert_allclose(points, np.column_stack((raw, expected)), atol=1e-12, rtol=0)

    def test_analysis_notes_follow_the_results_after_two_imports_and_a_round_trip(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "notes.pzt"
            write_project(path, {"normalityTests": True}, {"qqPlot": True}, presentation=True)
            project = Project()
            opening = []
            project.load(path, initial_sheet=opening)
            self.assertEqual(opening, [("run", ("Observations", 0))])
            project.load(path)
            first, graph, second, other_graph = project.runs
            result_keys = [f"result:{run.uid}" for run in (first, second)]
            self.assertNotEqual(*result_keys)
            self.assertEqual([note.worksheet for note in project.info_sheets.values()], result_keys)
            self.assertEqual(first.name, second.name)
            self.assertEqual(refresh(project, [first, second]), [])
            for note in project.info_sheets.values():
                self.assertEqual(note.notes, "Read α\nResiduals")
                self.assertEqual(note.note_appearance.color, "blue")
                self.assertTrue(note.note_appearance.collapsed)
            saved = Path(folder) / "notes.alab"
            project.save(saved)
            reopened = Project()
            reopened.load(saved)
            self.assertEqual(reopened.info_sheets, project.info_sheets)
            self.assertEqual([reopened.sheet_key(("result", i)) for i in (0, 2)], result_keys)

    def test_analysis_without_native_recipe_keeps_the_note_on_its_selected_snapshot(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "snapshot.pzt"
            write_project(path, {}, {}, presentation=True, saved_only=True)
            project = Project()
            opening = []
            project.load(path, initial_sheet=opening)
            self.assertEqual(project.runs, [])
            note, = project.info_sheets.values()
            self.assertEqual(note.notes, "Read α\nResiduals")
            self.assertEqual(note.table, "Imported result · Treatment and time · Detail")
            self.assertEqual(opening, [("data", note.table)])
            self.assertEqual(project.tables[note.table].raw.iloc[0, 0], 29)

    def test_graphs_share_one_fit_and_refresh_after_reopen(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "diagnostics.prismt"
            write_project(path, {"normalityTests": True, "heteroscedasticityTests": True},
                          {"residualsPlot": True, "homoscedasticityPlot": True, "qqPlot": True})
            project = Project()
            project.load(path)
            parent, *plots = project.runs
            self.assertEqual(parent.method, "Multifactor ANOVA")
            self.assertEqual([plot.options[diag.GRAPH] for plot in plots], list(diag.GRAPHS[1:]))
            self.assertTrue(all(plot.source.analysis_id == parent.uid and plot.source.table == diag.SHEET
                                and run_view(plot.method) == "graph" for plot in plots))
            fit = workbench.engine._factorial_anova_components
            with patch.object(workbench.engine, "_factorial_anova_components", wraps=fit) as fit_count:
                self.assertEqual(refresh(project, plots), [])
                self.assertEqual(fit_count.call_count, 1)
            self.assertEqual(parent.result.tables[diag.ASSUMPTION_SHEET]["Test"].to_list(), list(diag.TESTS))
            expected = [-2., 0., 2., -1., 0., 1., -1., 0., 1., -3., 0., 3.]
            fitted = np.repeat([3., 8., 10., 17.], 3)
            for plot, residual in zip(plots[:2], (expected, np.abs(expected)), strict=True):
                points = plot.result.figure.axes[0].collections[0].get_offsets()
                np.testing.assert_allclose(points, np.column_stack((fitted, residual)), atol=1e-12)
            points = plots[2].result.figure.axes[0].collections[0].get_offsets()
            np.testing.assert_allclose(points[:, 1], np.sort(expected), atol=1e-12)
            saved = Path(folder) / "diagnostics.alab"
            project.save(saved)
            reopened = Project()
            reopened.load(saved)
            self.assertEqual(refresh(reopened, reopened.paste(parent.title, 0, 2, [["4"]])), [])
            residuals = reopened.runs[1].result.figure.axes[0].collections[0].get_offsets()
            np.testing.assert_allclose(residuals[:3, 1], [0., -1., 1.], atol=1e-12)

    def test_keeps_the_requested_test_family_and_graphs(self):
        cases = (({"normalityTests": True}, diag.NORMALITY_TESTS, diag.TESTS[1:]),
                 ({"heteroscedasticityTests": True}, diag.VARIANCE_TEST, diag.TESTS[:1]))
        for flags, kind, expected in cases:
            with self.subTest(kind=kind), TemporaryDirectory() as folder:
                path = Path(folder) / "diagnostics.prismt"
                write_project(path, flags, {"qqPlot": True})
                project = Project()
                project.load(path)
                parent, graph = project.runs
                self.assertEqual(parent.options[diag.TEST_SET], kind)
                self.assertEqual(graph.options[diag.GRAPH], diag.GRAPH_QQ)
                self.assertEqual(refresh(project, [graph]), [])
                self.assertEqual(parent.result.tables[diag.ASSUMPTION_SHEET]["Test"].to_list(), list(expected))
