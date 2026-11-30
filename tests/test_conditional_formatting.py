"""Unit tests for conditional formatting model, precision, validation, and .alab persistence."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
import pandas as pd

from analisi.conditional_formatting import (
    BETWEEN,
    CONDITIONAL_FORMATTING,
    CONTAINS_TEXT,
    FORMULA_ERROR,
    GREATER_EQUAL,
    IS_EMPTY,
    LESS_THAN,
    ColumnRef,
    ConditionalRule,
    compile_column_rules,
    format_threshold,
    is_empty_value,
    match_compiled,
    missing_columns,
    numeric_value,
    parse_threshold,
    read_rules,
    resolved_column_names,
    rule_matches,
    rules_records,
    sync_rule_names,
    validate_rule,
    validate_rules,
)
from analisi.data import Dataset, load_workspace, project_document, save_project
from analisi.family_workflow import duplicate_family
from analisi.worksheet_column_identity import current_ids
from analisi.worksheet_history import WorksheetHistory, WorksheetState
from trama_qt.project import Project


def _oracle_fixture():
    raw = pd.DataFrame({
        "ID": ["r01", "r02", "r03", "r04", "r05", "r06", "r07", "r08", "r09", "r10"],
        "Dose": [9.999, 10.0, 11.0, 12.0, 20.0, np.nan, 0.0, 7.5, 12.001, 22.0],
        "Stato": [
            "Attesa",
            "da RIVEDERE",
            "Dose $ alto",
            "DA rivedere",
            "Valida",
            "",
            "Dose $ basso",
            "Coerente µ",
            "Attesa",
            "Valida",
        ],
    })
    dataset = Dataset(raw)
    dataset.excluded = {(4, 1), (9, 1)}  # r05, r10 on Dose
    dataset.cell_backgrounds = {(2, "Dose"): "#e3d9f6", (9, "Dose"): "#e3d9f6"}
    ids = current_ids(dataset.raw, dataset.formulas)
    dose_ref = ColumnRef(ids["Dose"], "Dose")
    stato_ref = ColumnRef(ids["Stato"], "Stato")
    rules = (
        ConditionalRule("Dose alta", (dose_ref,), GREATER_EQUAL, (10,), "#c4e7d3"),
        ConditionalRule("Dose media", (dose_ref,), BETWEEN, (10, 12), "#ffd8af"),
        ConditionalRule("Dose vuota", (dose_ref,), IS_EMPTY, (), "#dce3ed"),
        ConditionalRule("Rivedere", (stato_ref,), CONTAINS_TEXT, ("rivedere",), "#f8cfd1"),
        ConditionalRule("Dose dollar", (stato_ref,), CONTAINS_TEXT, ("dose $",), "#e5d8f1"),
        ConditionalRule("Micro", (stato_ref,), CONTAINS_TEXT, ("µ",), "#f1e6bd"),
    )
    dataset.conditional_formats = rules
    expected = {
        "r01": {"Dose": None, "Stato": None},
        "r02": {"Dose": "#c4e7d3", "Stato": "#f8cfd1"},
        "r03": {"Dose": "#e3d9f6", "Stato": "#e5d8f1"},
        "r04": {"Dose": "#c4e7d3", "Stato": "#f8cfd1"},
        "r05": {"Dose": None, "Stato": None},
        "r06": {"Dose": "#dce3ed", "Stato": None},
        "r07": {"Dose": None, "Stato": "#e5d8f1"},
        "r08": {"Dose": None, "Stato": "#f1e6bd"},
        "r09": {"Dose": "#c4e7d3", "Stato": None},
        "r10": {"Dose": "#e3d9f6", "Stato": None},
    }
    return dataset, expected


class ConditionalFormattingCoreTests(unittest.TestCase):
    def test_oracle_dataset_and_precedence(self):
        dataset, expected = _oracle_fixture()
        frame = dataset.frame()
        ids = current_ids(dataset.raw, dataset.formulas)
        tokens = [ids[col] for col in frame.columns]
        compiled = compile_column_rules(dataset.conditional_formats, tokens)

        for row in range(len(frame)):
            row_id = frame.at[row, "ID"]
            for col_name in ("Dose", "Stato"):
                col_idx = list(frame.columns).index(col_name)
                manual = dataset.cell_backgrounds.get((row, col_name))
                if manual:
                    bg = manual
                elif (row, col_idx) in dataset.excluded:
                    bg = None
                else:
                    bg = match_compiled(compiled[col_idx], frame.iat[row, col_idx])
                self.assertEqual(bg, expected[row_id][col_name], msg=f"{row_id} {col_name}")

    def test_pack_oracle_if_available(self):
        pack_dir = Path("/home/accorsiluca/.gemini/antigravity/scratch/trama-formattazione-condizionale-pack/"
                        "Trama-Agy-Formattazione-condizionale")
        csv_path = pack_dir / "casi" / "misure.csv"
        json_path = pack_dir / "casi" / "regole.json"
        if not csv_path.exists() or not json_path.exists():
            self.skipTest("Spec pack not mounted on this runner.")
        raw = pd.read_csv(csv_path)
        spec = json.loads(json_path.read_text(encoding="utf-8"))
        dataset = Dataset(raw)
        ids = current_ids(dataset.raw, dataset.formulas)
        cond_map = {
            "maggiore_uguale": GREATER_EQUAL,
            "minore": LESS_THAN,
            "tra": BETWEEN,
            "vuota": IS_EMPTY,
            "contiene": CONTAINS_TEXT,
        }
        rules = []
        for idx, item in enumerate(spec["regole"]):
            rules.append(ConditionalRule(
                name=f"R{idx + 1}",
                columns=(ColumnRef(ids[item["colonna"]], item["colonna"]),),
                condition=cond_map[item["condizione"]],
                values=tuple(item["valori"]),
                background=item["sfondo"],
            ))
        compiled = compile_column_rules(rules, [ids[c] for c in raw.columns])
        row_by_id = {raw.at[r, "ID"]: r for r in range(len(raw))}
        excluded = {(row_by_id[rid], list(raw.columns).index(col)) for rid, col in spec["escluse"]}
        manual = {(row_by_id[rid], col): clr for rid, cols in spec["manuali"].items() for col, clr in cols.items()}
        for rid, cols in spec["attesi"].items():
            r = row_by_id[rid]
            for col_name, want in cols.items():
                c = list(raw.columns).index(col_name)
                if (r, col_name) in manual:
                    got = manual[(r, col_name)]
                elif (r, c) in excluded:
                    got = None
                else:
                    got = match_compiled(compiled[c], raw.iat[r, c])
                self.assertEqual(got, want, msg=f"{rid} {col_name}")

    def test_full_precision_boundaries_and_large_integers(self):
        col = (ColumnRef("base:1", "X"),)
        r_lt = ConditionalRule("lt10", col, LESS_THAN, (10,), "#fde68a")
        r_ge = ConditionalRule("ge10", col, GREATER_EQUAL, (10,), "#c4e7d3")
        r_btw = ConditionalRule("btw", col, BETWEEN, (10, 12), "#ffd8af")

        self.assertTrue(rule_matches(r_lt, 9.999999999999))
        self.assertFalse(rule_matches(r_lt, 10.0))
        self.assertFalse(rule_matches(r_ge, 9.999999999999))
        self.assertTrue(rule_matches(r_ge, 10.0))
        self.assertTrue(rule_matches(r_btw, 10.0))
        self.assertTrue(rule_matches(r_btw, 12.0))
        self.assertFalse(rule_matches(r_btw, 12.0000000001))

        # Above float64 2^53 exact integer boundary: exact integer equality must remain distinct!
        big = (1 << 53) + 1
        r_big = ConditionalRule("big", col, GREATER_EQUAL, (big,), "#bae6fd")
        self.assertFalse(rule_matches(r_big, (1 << 53)))
        self.assertTrue(rule_matches(r_big, big))
        self.assertFalse(rule_matches(r_big, float(1 << 53)))
        # Negative zero matches zero cleanly.
        self.assertTrue(rule_matches(ConditionalRule("z", col, GREATER_EQUAL, (0,), "#bae6fd"), -0.0))
        # Booleans and non-numeric strings never trigger numeric comparisons.
        self.assertIsNone(numeric_value(True))
        self.assertIsNone(numeric_value("abc"))
        self.assertIsNone(numeric_value(np.inf))
        self.assertIsNone(numeric_value(FORMULA_ERROR))

    def test_empty_vs_whitespace_vs_formula_error_vs_literal_text(self):
        col = (ColumnRef("base:1", "S"),)
        r_empty = ConditionalRule("emp", col, IS_EMPTY, (), "#dce3ed")
        self.assertTrue(is_empty_value(None))
        self.assertTrue(is_empty_value(""))
        self.assertTrue(is_empty_value("   \t "))
        self.assertTrue(is_empty_value(np.nan))
        self.assertTrue(is_empty_value(pd.NA))
        self.assertFalse(is_empty_value(0))
        self.assertFalse(is_empty_value(FORMULA_ERROR))
        self.assertFalse(rule_matches(r_empty, FORMULA_ERROR))

        r_dollar = ConditionalRule("dol", col, CONTAINS_TEXT, ("dose $",), "#e5d8f1")
        self.assertTrue(rule_matches(r_dollar, "Dose $ alto"))
        self.assertFalse(rule_matches(r_dollar, "dose"))
        self.assertFalse(rule_matches(r_dollar, FORMULA_ERROR))

    def test_threshold_parsing_and_formatting_locales(self):
        self.assertEqual(parse_threshold("10"), 10)
        self.assertEqual(parse_threshold("10,5"), 10.5)
        self.assertEqual(parse_threshold(" -2.25 "), -2.25)
        self.assertEqual(parse_threshold("1,5e2"), 150.0)
        self.assertEqual(format_threshold(10.5, ","), "10,5")
        self.assertEqual(format_threshold(-0.0, "."), "0")
        for bad in ("", " ", "NaN", "inf", "-Infinity", "1_000", "1,234.5", "abc"):
            with self.assertRaises(ValueError):
                parse_threshold(bad)

    def test_validation_rejects_invalid_inputs_and_preserves_missing_refs(self):
        ref = ColumnRef("base:1", "A")
        valid = validate_rule({"name": " ok ", "columns": [{"id": "base:1", "name": "A"}],
                               "condition": BETWEEN, "values": [1, 5], "background": "#FDE68A"})
        self.assertEqual(valid.background, "#fde68a")
        self.assertEqual(valid.name, "ok")

        bad_cases = [
            {"name": "x", "columns": [], "condition": IS_EMPTY, "background": "#fde68a"},
            {"name": "x", "columns": [ref, ref], "condition": IS_EMPTY, "background": "#fde68a"},
            {"name": "x", "columns": [ref], "condition": BETWEEN, "values": [5, 1], "background": "#fde68a"},
            {"name": "x", "columns": [ref], "condition": LESS_THAN, "values": [float("nan")], "background": "#fde68a"},
            {"name": "x", "columns": [ref], "condition": CONTAINS_TEXT, "values": [""], "background": "#fde68a"},
            {"name": "x", "columns": [ref], "condition": IS_EMPTY, "values": [1], "background": "#fde68a"},
            {"name": "x", "columns": [ref], "condition": IS_EMPTY, "background": "red"},
            {"name": "x", "columns": [ref], "condition": IS_EMPTY, "background": "#fde68a", "extra": 1},
        ]
        for case in bad_cases:
            with self.assertRaises(ValueError):
                validate_rule(case)

        missing_ref = ColumnRef("0123456789abcdef0123456789abcdef:1", "Gone")
        missing_rule = ConditionalRule("M", (ref, missing_ref), IS_EMPTY, (), "#fde68a")
        by_id = {"base:1": "RenamedA"}
        self.assertEqual([c.id for c in missing_columns(missing_rule, by_id)], ["0123456789abcdef0123456789abcdef:1"])
        self.assertEqual(resolved_column_names(missing_rule, by_id),
                         [(ref, "RenamedA", False), (missing_ref, "Gone", True)])

    def test_alab_roundtrip_and_older_reader_compatibility(self):
        dataset, _expected = _oracle_fixture()
        plain = Dataset(dataset.raw.copy())
        baseline_doc = project_document({"Misure": plain})
        doc = project_document({"Misure": dataset})
        self.assertEqual(doc["version"], baseline_doc["version"])
        self.assertIn(CONDITIONAL_FORMATTING, doc["tables"][0])

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.alab"
            save_project(path, {"Misure": dataset})
            reopened, _ = load_workspace(path)
            loaded = reopened["Misure"]
            self.assertEqual(loaded.conditional_formats, dataset.conditional_formats)

            # Simulate an older Trama reader ignoring unknown worksheet key "conditional_formatting".
            legacy_doc = copy.deepcopy(doc)
            legacy_doc["tables"][0].pop(CONDITIONAL_FORMATTING)
            legacy_path = Path(tmp) / "legacy_reader_view.alab"
            legacy_path.write_text(json.dumps(legacy_doc), encoding="utf-8")
            old_loaded, _ = load_workspace(legacy_path)
            pd.testing.assert_frame_equal(old_loaded["Misure"].raw, loaded.raw)
            self.assertEqual(old_loaded["Misure"].conditional_formats, ())

    def test_converting_and_freezing_a_column_keeps_its_rules(self):
        project = Project()
        table = project.tables["Misure"] = Dataset(pd.DataFrame({"A": [1.0, 3.0], "B": [None, None]}),
                                                  table_format="multivariable")
        token = current_ids(table.raw)["B"]
        color = "#c4e7d3"
        project.set_conditional_formats("Misure", [
            ConditionalRule("B ≥ 4", (ColumnRef(token, "B"),), GREATER_EQUAL, (4,), color),
        ])

        def backgrounds(dataset):
            token = current_ids(dataset.raw, dataset.formulas)["B"]
            rules, = compile_column_rules(dataset.conditional_formats, [token])
            return [match_compiled(rules, value) for value in dataset.frame()["B"]]

        project.edit("Misure", "Calculate", lambda data: data.set_worksheet_formula(1, "=A*2"))
        self.assertEqual(backgrounds(table), [None, color])
        project.edit("Misure", "Freeze", lambda data: data.freeze_worksheet_formula(1))
        self.assertEqual(backgrounds(table), [None, color])
        project.undo()
        self.assertIn("B", table.formulas)
        self.assertEqual(backgrounds(table), [None, color])
        project.undo(redo=True)

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "misure.alab"
            save_project(path, project.tables)
            tables, _ = load_workspace(path)
        self.assertEqual(backgrounds(tables["Misure"]), [None, color])

        project.delete_columns("Misure", [1])
        earlier_rule = ConditionalRule("Old formula", (ColumnRef("formula:B", "B"),),
                                       GREATER_EQUAL, (1,), "#fde68a")
        project.set_conditional_formats("Misure", [*table.conditional_formats, earlier_rule])
        project.set_formula("Misure", "B", "=A*4")
        self.assertEqual(backgrounds(table), [None, None])

    def test_history_snapshot_duplicate_sheet_and_duplicate_family(self):
        dataset, _ = _oracle_fixture()
        before = WorksheetState.capture(dataset)
        dataset.conditional_formats = dataset.conditional_formats[:2]
        after = WorksheetState.capture(dataset)
        self.assertTrue(before.changed(after))
        self.assertFalse(before.data_changed(after))

        hist = WorksheetHistory()
        self.assertTrue(hist.record("Misure", "Conditional formatting", before, after))
        change = hist.apply({"Misure": dataset})
        self.assertEqual(len(dataset.conditional_formats), 6)
        self.assertEqual(change.title, "Misure")

        project = Project()
        project.tables["Misure"] = dataset
        twin_snapshot = project.snapshot()
        self.assertEqual(twin_snapshot.tables["Misure"].conditional_formats, dataset.conditional_formats)

        copy_ref = project.duplicate_sheet(("data", "Misure"))
        self.assertEqual(project.tables[copy_ref[1]].conditional_formats, dataset.conditional_formats)

        bundle = duplicate_family(project.tables, project.layouts, project.info_sheets,
                                  ("data", "Misure"), name="Copia famiglia", include_layouts=False)
        copied_ds = next(iter(bundle.tables.values()))
        self.assertEqual(copied_ds.conditional_formats, dataset.conditional_formats)


if __name__ == "__main__":
    unittest.main()
