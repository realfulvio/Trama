"""A saved project reopens every worksheet column with the values and the types it had (.alab column kinds)."""
from copy import copy
import json
from math import copysign
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np
import pandas as pd

from analisi.data import Dataset, load_workspace, project_bytes, project_document, save_project
from analisi.variable_types import VARIABLE_TYPES, convert_type

BIG = 2 ** 53 + 1  # 9007199254740993, the first integer that a float cannot hold


def objects(*values):
    return pd.Series(list(values), dtype=object)


def sample():
    return pd.DataFrame({
        "Integers": objects(BIG, None, -7, 100),
        "Floats": objects(-0.0, 0.125, None, 1.0),
        "Numbers": objects(3, 2.5, None, -0.0),
        "Huge": objects(2 ** 70, -(2 ** 65), np.nan, 5),
        "NumPy": objects(np.int64(BIG), np.float64(-0.0), None, np.int64(1)),
        "Infinite": objects(float("inf"), 1.5, None, float("-inf")),
        "Flags": objects(True, False, None, True),
        "Padded": objects("001", "2", None, "007"),
        "ID": pd.Series(["001", "2", None, "007"], dtype="string"),
        "Mixed": objects("001", BIG, None, 0.125),
        "Blank": objects(None, None, None, None),
        "Measured": pd.Series([BIG, None, -7, 100], dtype="Int64"),
        "Signal": pd.Series([-0.0, None, 0.5, 2.0], dtype="Float64"),
    })


# Object columns of numbers or truth values: these came back as text before.
KEPT = ("Integers", "Floats", "Numbers", "Huge", "NumPy", "Infinite", "Flags", "Mixed")
KINDS = ["mixed"] * 7 + ["text", "text", "mixed", "text", "numeric", "numeric"]


def cells(series):
    """Each cell as (type, value, sign) with Python types; a missing cell is None. -0.0 and 0.0 differ by sign."""
    out = []
    for value in series.tolist():
        if value is None or value is pd.NA or (isinstance(value, float) and value != value):
            out.append(None)
            continue
        if isinstance(value, np.generic):
            value = value.item()
        sign = copysign(1, value) if isinstance(value, float) else None
        out.append((type(value).__name__, value, sign))
    return out


def reopen(tables, folder, name="project.alab"):
    path = Path(folder) / name
    save_project(path, tables)
    return path, load_workspace(path)[0]


class SavedColumnTypes(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name

    def test_object_numbers_and_truth_values_reopen_with_their_types(self):
        frame = sample()
        _, project = reopen({"Misure": Dataset(frame)}, self.folder)
        restored = project["Misure"].raw
        for name in KEPT:
            with self.subTest(column=name):
                self.assertEqual(restored[name].dtype, object)
                self.assertEqual(cells(restored[name]), cells(frame[name]))
        self.assertEqual(restored.at[0, "Integers"], BIG)
        self.assertIs(type(restored.at[0, "Integers"]), int)
        self.assertEqual(copysign(1, restored.at[0, "Floats"]), -1)
        self.assertEqual(restored.at[0, "Huge"], 2 ** 70)
        self.assertIs(restored.at[1, "Flags"], False)

    def test_text_numeric_and_blank_columns_keep_their_previous_kinds(self):
        frame = sample()
        document = project_document({"Misure": Dataset(frame)})
        self.assertEqual(document["tables"][0]["kinds"], KINDS)
        _, project = reopen({"Misure": Dataset(frame)}, self.folder)
        restored = project["Misure"].raw
        for name in ("Padded", "ID"):
            self.assertEqual(str(restored[name].dtype), "string")
            self.assertEqual(restored[name].tolist()[:2], ["001", "2"])
            self.assertEqual(restored.at[3, name], "007")
        self.assertEqual(str(restored["Blank"].dtype), "string")
        self.assertTrue(restored["Blank"].isna().all())
        self.assertEqual(str(restored["Measured"].dtype), "Int64")
        self.assertEqual(restored.at[0, "Measured"], BIG)
        self.assertEqual(str(restored["Signal"].dtype), "Float64")
        self.assertEqual(copysign(1, restored.at[0, "Signal"]), -1)

    def test_exact_integers_are_written_as_json_integers(self):
        data = project_bytes({"Misure": Dataset(sample())})
        rows = json.loads(data)["tables"][0]["rows"]
        self.assertIn(b"[9007199254740993,", data)
        self.assertEqual(rows[0][0], BIG)
        self.assertEqual(rows[0][3], 2 ** 70)
        self.assertEqual(rows[0][4], BIG)

    def test_saving_again_writes_the_same_file(self):
        path, project = reopen({"Misure": Dataset(sample())}, self.folder)
        first = path.read_bytes()
        self.assertEqual(project_bytes(project), first)
        again, project = reopen(project, self.folder, "again.alab")
        self.assertEqual(again.read_bytes(), first)
        self.assertEqual(project_bytes(project), first)

    def test_copies_exclusions_and_formulas_keep_the_types(self):
        dataset = Dataset(sample()[["Integers", "Floats", "Mixed", "Measured"]])
        dataset.excluded.add((2, 0))
        dataset.set_formula("Twice", "Measured * 2")
        twin = copy(dataset)
        twin.raw = dataset.raw.copy(deep=True)
        _, project = reopen({"Misure": dataset, "Copia": twin}, self.folder)
        for title in ("Misure", "Copia"):
            restored = project[title]
            self.assertEqual(restored.excluded, {(2, 0)})
            self.assertEqual(restored.formulas, {"Twice": "Measured * 2"})
            for name in ("Integers", "Floats", "Mixed"):
                self.assertEqual(cells(restored.raw[name]), cells(dataset.raw[name]))
            computed = restored.frame()
            self.assertEqual(computed.at[0, "Integers"], BIG)
            self.assertEqual(computed.at[3, "Twice"], 200)

    def test_older_text_columns_and_explicit_types_keep_their_meaning(self):
        # Trama 0.148 and earlier wrote object columns of numbers as "text". Those files still open as text, with
        # every digit written in the file: the type stays what the file says, the value never becomes a float.
        frame = pd.DataFrame({"Count": objects(BIG, None), "Signal": objects(-0.0, 1.0),
                              "Flag": objects(True, None)})
        document = project_document({"Old": Dataset(frame)})
        document["tables"][0]["kinds"] = ["text", "text", "text"]
        path = Path(self.folder) / "old.alab"
        path.write_text(json.dumps(document), encoding="utf-8")
        restored = load_workspace(path)[0]["Old"].raw
        self.assertEqual(restored["Count"].tolist(), ["9007199254740993", pd.NA])
        self.assertEqual(restored["Signal"].tolist(), ["-0.0", "1.0"])
        self.assertEqual(restored["Flag"].tolist(), ["True", pd.NA])
        self.assertEqual(project_document(load_workspace(path)[0])["tables"][0]["kinds"], ["text"] * 3)

        chosen = pd.DataFrame({"Code": convert_type(pd.Series([1, 20, None], dtype="Int64"), "text"),
                               "Group": convert_type(objects(1, 2, None), "categorical"),
                               "Dose": convert_type(pd.Series(["0,5", "2", None], dtype="string"), "numeric")})
        chosen.attrs[VARIABLE_TYPES] = {"Code": "text", "Group": "categorical", "Dose": "numeric"}
        _, project = reopen({"Chosen": Dataset(chosen)}, self.folder, "chosen.alab")
        restored = project["Chosen"].raw
        self.assertEqual(restored.attrs[VARIABLE_TYPES], chosen.attrs[VARIABLE_TYPES])
        self.assertEqual(restored["Code"].tolist(), ["1", "20", pd.NA])
        self.assertEqual(restored["Group"].tolist(), ["1", "2", pd.NA])
        self.assertEqual(restored["Dose"].tolist(), [0.5, 2.0, pd.NA])
        self.assertEqual([str(restored[name].dtype) for name in restored], ["string", "string", "Float64"])

    def test_analysis_and_result_sheet_columns_survive_save(self):
        from trama_qt.project import Project, compute, result_as_table

        project = Project()
        project.add_tables({"Misure": sample()[["Integers", "Floats", "Numbers"]]})

        def summary(target):
            run = target.candidate("Misure", "Descriptive statistics", {"Variables": ["Integers", "Floats", "Numbers"]})
            return compute(run, target.tables["Misure"].frame()).tables["Summary"]

        before = summary(project)
        result = pd.DataFrame({"Statistic": [BIG, -0.0, 0.25], "Label": ["a", 1, None]}, dtype=object,
                              index=pd.Index(["n", "zero", "p"], name="Row"))
        title = project.add_tables({"From result": result_as_table(result)})[0]
        path = Path(self.folder) / "chain.alab"
        project.save(path)
        reopened = Project()
        reopened.load(path)
        pd.testing.assert_frame_equal(summary(reopened), before)
        sheet = reopened.tables[title].raw
        self.assertEqual(cells(sheet["Statistic"]), [("int", BIG, None), ("float", -0.0, -1), ("float", 0.25, 1)])
        self.assertEqual(cells(sheet["Label"]), cells(result["Label"]))
        self.assertEqual(sheet["Row"].tolist(), ["n", "zero", "p"])


if __name__ == "__main__":
    unittest.main()
