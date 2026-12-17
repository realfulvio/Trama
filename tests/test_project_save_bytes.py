"""Saving a project writes the bytes of ``project_bytes``, the same cells as before, and never loses the last save."""
from hashlib import sha256
import json
from math import copysign
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest import mock
from uuid import UUID

import numpy as np
import pandas as pd

from analisi import data as data_module
from analisi.analysis_chain import ResultSource
from analisi.data import (Dataset, _document_pieces, _encode_cell, _encoded_rows, load_workspace, project_bytes,
                          project_document, save_project)
from analisi.info import InfoSheet
from analisi.presentation import Layout

BIG = 2 ** 53 + 1


def uid(number):
    return str(UUID(int=number))


def columns(n):
    """One column of every kind a worksheet can hold, ``n`` rows each, with missing, infinite and signed zero cells."""
    rng = np.random.default_rng(7)
    floats = rng.normal(size=n)
    floats[::5] = np.nan
    floats[1::11] = np.inf
    floats[2::13] = -np.inf
    floats[3::17] = -0.0
    picks = np.arange(n)
    return {
        "float64": floats,
        "float32": floats.astype(np.float32),
        "int64": rng.integers(-10 ** 12, 10 ** 12, size=n),
        "int8": rng.integers(-128, 128, size=n).astype(np.int8),
        "uint64": np.full(n, 2 ** 64 - 1, dtype=np.uint64),
        "bool": picks % 3 == 0,
        "Int64": pd.array([None if i % 4 == 0 else BIG + i for i in range(n)], dtype="Int64"),
        "Float64": pd.array([None if i % 4 == 1 else (-0.0 if i % 6 == 0 else i / 7) for i in range(n)],
                            dtype="Float64"),
        # NaN held as a value, not as a missing cell, as arithmetic can leave it.
        "Float64 NaN": pd.arrays.FloatingArray(np.where(picks % 4 == 2, np.nan, picks / 3.0), np.zeros(n, dtype=bool)),
        "boolean": pd.array([None if i % 5 == 2 else i % 2 == 0 for i in range(n)], dtype="boolean"),
        "string": pd.array([None if i % 6 == 3 else f"«{i}» \"q\" \\ \n\t\x00 ω 🙂" for i in range(n)],
                           dtype="string"),
        "str": pd.Series([f"00{i}" for i in range(n)]),  # The default string dtype of pandas 3.
        "object": pd.Series([[BIG, -0.0, 0.25, True, "001", None, np.nan, np.int64(3), float("inf")][i % 9]
                             for i in range(n)], dtype=object),
        "category": pd.Series(pd.Categorical([None if i % 7 == 0 else "ab"[i % 2] for i in range(n)])),
    }


def described(cell):
    """A cell as (type, value, sign, JSON): -0.0 and 0.0, 1 and 1.0, True and 1 all differ."""
    sign = copysign(1, cell) if isinstance(cell, float) else None
    return type(cell).__name__, cell, sign, json.dumps(cell, ensure_ascii=False)


def by_cells(frame):
    """The rows as the earlier save wrote them, one cell at a time."""
    return [[_encode_cell(value) for value in row] for row in frame.itertuples(index=False, name=None)]


def project(n=5000):
    """A project with every column kind, styles, an exclusion, a formula, linked analyses, an empty table,
    a Info sheet and a layout."""
    first = Dataset(pd.DataFrame(columns(n)), analyses=[("Transform", {}), ("Linear regression", {})])
    first.analysis_ids = {0: uid(1), 1: uid(2)}
    first.analysis_sources = {1: ResultSource(uid(1), "Transformed")}
    first.excluded = {(2, 0), (n - 1, 6)}
    first.set_formula("Doubled", "int64 * 2")
    first.set_number_format(["float64"], {"mode": "fixed", "digits": 3})
    first.set_background((0, 0, 1, 1), "#fde8c8")
    first.set_text_style((0, 2, 3, 3), {"bold": True})
    empty = Dataset(pd.DataFrame({"Vuota": pd.Series([], dtype=float), "Testo": pd.Series([], dtype=object)}))
    tables = {"Misure α": first, "Vuota": empty}
    return tables, [Layout("Pagina", 1, [("Misure α", 1)])], [InfoSheet("Note", (("operatore", "Anna"),))]


class EncodedRows(unittest.TestCase):
    def test_rows_hold_the_cells_encoded_one_by_one(self):
        for n in (0, 1, 2, 37, 2500):
            frame = pd.DataFrame(columns(n))
            for name in frame:
                with self.subTest(rows=n, column=name):
                    single = frame[[name]]
                    self.assertEqual([[described(cell) for cell in row] for row in _encoded_rows(single)],
                                     [[described(cell) for cell in row] for row in by_cells(single)])
            with self.subTest(rows=n, column="all"):
                self.assertEqual(json.dumps(_encoded_rows(frame), ensure_ascii=False),
                                 json.dumps(by_cells(frame), ensure_ascii=False))

    def test_a_document_holds_the_same_rows_as_before(self):
        tables, layouts, infos = project(300)
        document = project_document(tables, layouts=layouts, info_sheets=infos)
        for record, dataset in zip(document["tables"], tables.values()):
            with self.subTest(table=record["title"]):
                self.assertEqual(json.dumps(record["rows"]), json.dumps(by_cells(dataset.raw)))


class SavedBytes(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.path = self.folder / "progetto.alab"

    def leftovers(self):
        return sorted(item.name for item in self.folder.iterdir() if item != self.path)

    @unittest.skipUnless(os.name == "posix", "POSIX file modes")
    def test_replacing_a_shared_project_preserves_access_bits(self):
        tables = {"A": Dataset(pd.DataFrame({"n": [1]}))}
        save_project(self.path, tables)
        self.assertEqual(self.path.stat().st_mode & 0o077, 0)
        for mode in (0o664, 0o640, 0o600):
            with self.subTest(mode=mode):
                self.path.chmod(mode)
                save_project(self.path, tables)
                self.assertEqual(self.path.stat().st_mode & 0o777, mode)

    def test_pieces_join_to_the_bytes_of_project_bytes_for_any_batch(self):
        tables, layouts, infos = project(5000)
        expected = project_bytes(tables, layouts=layouts, info_sheets=infos)
        for batch in (1, 7, 2048, 5000, 10 ** 6):
            with self.subTest(batch=batch):
                document = project_document(tables, layouts=layouts, info_sheets=infos)
                self.assertEqual(b"".join(_document_pieces(document, batch=batch)), expected)

    def test_the_saved_file_is_the_bytes_of_project_bytes_and_reopens_whole(self):
        tables, layouts, infos = project(5000)
        save_project(self.path, tables, layouts=layouts, info_sheets=infos)
        self.assertEqual(self.path.read_bytes(), project_bytes(tables, layouts=layouts, info_sheets=infos))
        self.assertEqual(self.leftovers(), [])
        restored, saved_layouts, saved_infos = load_workspace(self.path, include_info=True)
        self.assertEqual(list(restored), ["Misure α", "Vuota"])
        first, source = restored["Misure α"], tables["Misure α"]
        self.assertEqual(first.raw.shape, source.raw.shape)
        self.assertEqual(first.excluded, source.excluded)
        self.assertEqual(first.formulas, {"Doubled": "int64 * 2"})
        self.assertEqual(first.number_formats, source.number_formats)
        self.assertEqual(first.cell_backgrounds, source.cell_backgrounds)
        self.assertEqual(first.text_styles, source.text_styles)
        self.assertEqual(first.analysis_ids, source.analysis_ids)
        self.assertEqual(first.analysis_sources, source.analysis_sources)
        self.assertEqual(restored["Vuota"].raw.shape, (0, 2))
        self.assertEqual(saved_layouts, layouts)
        self.assertEqual([sheet.title for sheet in saved_infos], ["Note"])
        self.assertTrue(pd.isna(first.raw.at[0, "Int64"]))
        self.assertEqual(first.raw.at[1, "Int64"], BIG + 1)
        self.assertEqual(json.dumps(by_cells(first.raw)), json.dumps(by_cells(source.raw)))
        # Saving what was reopened writes the same file again.
        again = self.folder / "di nuovo.alab"
        save_project(again, restored, layouts=saved_layouts, info_sheets=saved_infos)
        self.assertEqual(again.read_bytes(), self.path.read_bytes())

    def test_the_size_limit_is_the_one_of_project_bytes(self):
        tables, layouts, infos = project(50)
        expected = project_bytes(tables, layouts=layouts, info_sheets=infos)
        with mock.patch.object(data_module, "MAX_ENTRY", len(expected)):
            save_project(self.path, tables, layouts=layouts, info_sheets=infos)
        self.assertEqual(self.path.read_bytes(), expected)
        with mock.patch.object(data_module, "MAX_ENTRY", len(expected) - 1):
            with self.assertRaisesRegex(ValueError, "32 MiB"):
                project_bytes(tables, layouts=layouts, info_sheets=infos)
            with self.assertRaisesRegex(ValueError, "32 MiB"):
                save_project(self.path, {"Altro": Dataset(pd.DataFrame({"A": [1.0]}))} | tables,
                             layouts=layouts, info_sheets=infos)
        self.assertEqual(self.path.read_bytes(), expected)
        self.assertEqual(self.leftovers(), [])

    def test_a_failed_save_keeps_the_previous_project_and_leaves_no_temporary_file(self):
        tables, layouts, infos = project(50)
        save_project(self.path, tables, layouts=layouts, info_sheets=infos)
        previous = self.path.read_bytes()

        def refuse():
            raise OSError("destination changed")

        failures = {
            "check before replacing": (OSError, {"before_replace": refuse}, tables),
            "value JSON cannot hold": (TypeError, {}, {"T": Dataset(pd.DataFrame({"A": pd.Series([{1, 2}],
                                                                                         dtype=object)}))}),
            "text UTF-8 cannot hold": (UnicodeEncodeError, {}, {"T": Dataset(pd.DataFrame({"A": ["\ud800"]}))}),
        }
        for label, (error, options, failing) in failures.items():
            with self.subTest(label):
                with self.assertRaises(error):
                    save_project(self.path, failing, **options)
                self.assertEqual(self.path.read_bytes(), previous)
                self.assertEqual(self.leftovers(), [])

    def test_the_recorded_source_describes_the_committed_file(self):
        tables, layouts, infos = project(50)
        size, mtime, digest = save_project(self.path, tables, layouts=layouts, info_sheets=infos,
                                           record_source=True)
        status = os.stat(self.path)
        self.assertEqual((size, mtime), (status.st_size, status.st_mtime_ns))
        self.assertEqual(digest, sha256(self.path.read_bytes()).hexdigest())


if __name__ == "__main__":
    unittest.main()
