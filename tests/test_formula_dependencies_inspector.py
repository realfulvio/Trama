"""Unit tests for the formula dependency inspector engine (analisi.formula_dependencies)."""
import gc
import unittest
from unittest.mock import patch
import weakref

import pandas as pd

from analisi.data import Dataset, rename_formula_columns
from analisi.formula_dependencies import (
    SheetDependencyIndex,
    filter_dependencies,
    format_dependencies_tsv,
)


class FormulaDependencyEngineTests(unittest.TestCase):
    def test_parser_handles_quotes_spaces_windows_conditions_and_excludes_strings_functions(self):
        df = pd.DataFrame({
            "ID": ["r1", "r2", "r3"],
            'Dose "mg"': [1.0, 2.0, 4.0],
            "A'B": [10.0, 20.0, 30.0],
            "Sito": ["Nord", "Sud", "Nord"],
            "Mean": [5.0, 6.0, 7.0],
        })
        ds = Dataset(df, info={"mean": "1.5"})
        ds.set_formula("Prima", '=COL("Dose \\"mg\\"") + COL("Dose \\"mg\\"")')
        ds.set_formula("Finestra", '=MEAN(COL("A\'B")) OVER Sito WHERE ID <> "Mean" ORDER BY ID DESC ROWS 1 PRECEDING')
        ds.set_formula("Testo", '=CONCATENATE("Dose \\"mg\\"", " | ", COL("Sito"), INFO("Mean"))')
        ds.set_formula("Cond", '=IF(COL("Sito") = "A\'B", COL("Prima"), MEAN(COL("Mean")))')
        # Calculated column placed before its dependencies in display order.
        ds.column_order = ("Cond", "ID", 'Dose "mg"', "A'B", "Sito", "Mean", "Prima", "Finestra", "Testo")

        index = SheetDependencyIndex()
        cond = index.inspect(ds, "Cond")
        self.assertEqual([e.column for e in cond.direct_uses], ["Sito", "Mean", "Prima"])
        self.assertEqual([e.column for e in cond.indirect_uses], ['Dose "mg"'])

        prima = index.inspect(ds, "Prima")
        self.assertEqual([e.column for e in prima.direct_uses], ['Dose "mg"'])
        self.assertEqual([e.column for e in prima.direct_used_by], ["Cond"])

        fin = index.inspect(ds, "Finestra")
        self.assertEqual([e.column for e in fin.direct_uses], ["ID", "A'B", "Sito"])

        testo = index.inspect(ds, "Testo")
        # Free strings "Dose \"mg\"" and INFO("Mean") must not become column edges.
        self.assertEqual([e.column for e in testo.direct_uses], ["Sito"])

    def test_deterministic_shortest_paths_sorting_and_filtering(self):
        df = pd.DataFrame({"X": [1.0, 2.0], "Y": [3.0, 4.0]})
        ds = Dataset(df, info={"mean": "1.5"})
        # Multiple equal-length shortest paths to X: Out -> A1 -> X and Out -> A2 -> X
        ds.set_formula("A1", "=X + 1")
        ds.set_formula("A2", "=X + Y")
        ds.set_formula("Mid", "=A2 + 1")
        ds.set_formula("Out", "=A1 + A2 + Mid")

        index = SheetDependencyIndex()
        out = index.inspect(ds, "Out")
        self.assertEqual([(e.column, e.distance, e.path) for e in out.uses], [
            ("A1", 1, ("Out", "A1")),
            ("A2", 1, ("Out", "A2")),
            ("Mid", 1, ("Out", "Mid")),
            ("X", 2, ("Out", "A1", "X")),  # A1 precedes A2 in column order
            ("Y", 2, ("Out", "A2", "Y")),
        ])

        # Search filters original names in both directions without changing structural paths/distances.
        a2 = index.inspect(ds, "A2")
        uses, used_by = filter_dependencies(a2, "mid")
        self.assertEqual(uses, ())
        self.assertEqual([(e.column, e.distance, e.path) for e in used_by], [
            ("Mid", 1, ("A2", "Mid")),
        ])

        uses_x, used_by_x = filter_dependencies(index.inspect(ds, "X"), "out")
        self.assertEqual(uses_x, ())
        self.assertEqual([(e.column, e.distance, e.path) for e in used_by_x], [
            ("Out", 2, ("X", "A1", "Out")),
        ])

    def test_tsv_export_handles_tabs_newlines_and_arrows_without_formula_eval(self):
        df = pd.DataFrame({"Col\tOne": [1.0, 2.0], "A → B": [3.0, 4.0]})
        ds = Dataset(df, info={"mean": "1.5"})
        ds.set_formula("Mid\nLine", '=COL("Col\\tOne") + COL("A → B")')
        ds.set_formula("Final", '=COL("Mid\\nLine") * 2')

        index = SheetDependencyIndex()
        with patch("analisi.data.formula", side_effect=AssertionError("Must not evaluate formulas")):
            insp = index.inspect(ds, "Final")
            tsv = format_dependencies_tsv(insp, language="it")

        lines = tsv.splitlines()
        self.assertEqual(len(lines), 4)
        for line in lines:
            self.assertEqual(len(line.split("\t")), 4, f"Expected 4 TSV fields in {line!r}")
        self.assertIn("Col\\tOne", lines[2])
        self.assertIn('"A → B"', lines[3])

    def test_iterative_paths_and_cycles_on_deep_chain_and_draft_preview(self):
        df = pd.DataFrame({"Base": [1.0, 2.0]})
        ds = Dataset(df, info={"mean": "1.5"})
        # Chain of 260 formulas (well beyond typical call stack concerns if recursive in bigger graphs).
        ds.formulas["C0"] = "=COL('Base') + 1"
        for i in range(1, 260):
            ds.formulas[f"C{i}"] = f"=COL('C{i - 1}') + 1"

        index = SheetDependencyIndex()
        last = index.inspect(ds, "C259")
        self.assertEqual(len(last.uses), 260)
        self.assertEqual(last.uses[-1].column, "Base")
        self.assertEqual(last.uses[-1].distance, 260)

        # Draft cycle on C0 -> C259 -> ... -> C0
        graph = index.get(ds)
        draft = graph.inspect_draft("C0", "=COL('C259')")
        self.assertEqual(len(draft.cycles), 1)
        self.assertEqual(draft.cycles[0].path[0], "C0")
        self.assertEqual(draft.cycles[0].path[-1], "C0")
        self.assertEqual(len(draft.cycles[0].path), 261)

        # Draft missing reference
        draft_missing = graph.inspect_draft("C0", '=COL("Missing col")')
        self.assertEqual(draft_missing.missing, ("Missing col",))

    def test_topology_reuse_on_value_edit_and_weakref_release(self):
        df = pd.DataFrame({"A": [1.0, 2.0], "B": [3.0, 4.0]})
        ds = Dataset(df, info={"mean": "1.5"})
        ds.set_formula("C", "=A + B")
        index = SheetDependencyIndex()

        with patch("analisi.formula_dependencies.formula_column_references",
                   wraps=__import__("analisi.data", fromlist=["formula_column_references"]).formula_column_references) as spy:
            g1 = index.get(ds)
            self.assertEqual(spy.call_count, 1)
            # Mutate cell value only -> topology reused without re-parsing.
            ds.raw.iat[0, 0] = 99.0
            g2 = index.get(ds)
            self.assertIs(g1, g2)
            self.assertEqual(spy.call_count, 1)
            # Mutate formula -> invalidated and re-parsed.
            ds.set_formula("C", "=A * 2")
            g3 = index.get(ds)
            self.assertIsNot(g1, g3)
            self.assertEqual(spy.call_count, 2)

        ref = weakref.ref(ds)
        del g1, g2, g3, ds
        gc.collect()
        self.assertIsNone(ref())
        self.assertEqual(len(index), 0)

    def test_50k_rows_zero_cell_reads_and_zero_fits(self):
        n_rows = 50_000
        data = {f"S{c}": [float(c)] * n_rows for c in range(15)}
        ds = Dataset(pd.DataFrame(data))
        for i in range(5):
            prev = f"S{i}" if i == 0 else f"F{i - 1}"
            ds.formulas[f"F{i}"] = f'=COL("{prev}") + COL("S{i + 1}")'

        index = SheetDependencyIndex()
        with patch.object(pd.DataFrame, "iat", property(lambda self: (_ for _ in ()).throw(AssertionError("cell read")))), \
                patch("analisi.data.formula", side_effect=AssertionError("formula eval")):
            insp = index.inspect(ds, "F4")
        self.assertEqual(len(insp.uses), 10)
        self.assertEqual(insp.uses[0].column, "S5")

    def test_acceptance_pack_dataset_matches_expected(self):
        df = pd.DataFrame({
            "ID": ["r1", "r2", "r3"],
            "Dose mg": [1, 2, 4],
            "Sito": ["Centro A", "Centro B", "Centro A"],
            "Controllo": [10, 11, 12],
        })
        formulas = {
            "Aggiustata": '=2*COL("Dose mg")',
            "Log": '=LN(COL("Aggiustata"))',
            "Centrata": '=COL("Log")-MEAN(COL("Log"))',
            "Indice": '=COL("Aggiustata")+COL("Centrata")',
            "Etichetta": '=CONCATENATE(COL("Sito")," | ",COL("ID"))',
        }

        ds = Dataset(df)
        for name, expr in formulas.items():
            ds.set_formula(name, expr)
        index = SheetDependencyIndex()
        ind = index.inspect(ds, "Indice")
        self.assertEqual([e.column for e in ind.direct_uses], ["Aggiustata", "Centrata"])
        self.assertEqual([e.column for e in ind.indirect_uses], ["Dose mg", "Log"])
        self.assertEqual([e.column for e in ind.used_by], [])

        dose = index.inspect(ds, "Dose mg")
        self.assertEqual([e.column for e in dose.direct_uses], [])
        self.assertEqual([e.column for e in dose.direct_used_by], ["Aggiustata"])
        self.assertEqual([e.column for e in dose.indirect_used_by], ["Log", "Indice", "Centrata"])

        ds.raw = ds.raw.rename(columns={"Dose mg": "Dose in mg"})
        ds.formulas = {k: rename_formula_columns(v, {"Dose mg": "Dose in mg"}) for k, v in ds.formulas.items()}
        ind_renamed = index.inspect(ds, "Indice")
        self.assertEqual(list(ind_renamed.independent_columns(ds.columns)),
                         ["ID", "Sito", "Controllo", "Etichetta"])


if __name__ == "__main__":
    unittest.main()
