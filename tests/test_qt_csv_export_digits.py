"""Exporting a sheet to CSV writes every digit and sign the sheet holds, also in columns of mixed objects."""
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest import mock

import pandas as pd

from analisi.data import Dataset, save_project

try:
    from PySide6.QtWidgets import QApplication, QFileDialog
except ImportError:
    QApplication = None

BIG = 2 ** 53 + 1  # 9007199254740993: a float would write 9007199254740992.0


def objects(*values):
    return pd.Series(list(values), dtype=object)


def exported(path):
    with open(path, encoding="utf-8-sig", newline="") as handle:
        return list(csv.reader(handle))


@unittest.skipIf(QApplication is None, "PySide6 is not installed")
class CsvDigits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def test_object_columns_keep_their_cells_when_one_is_missing(self):
        from trama_qt.window import safe_csv

        frame = pd.DataFrame({
            "Count": objects(BIG, None, -7, 100),
            "Signal": objects(-0.0, None, 0.125, 1.0),
            "Flags": objects(True, None, False, True),
            "Mixed": objects("=1+1", BIG, None, 0.125),
            "Measured": pd.Series([BIG, None, -7, 100], dtype="Int64"),
            "Plain": [0.1, float("nan"), -0.0, 2.0],
            "Text": pd.Series(["001", None, "+3", "x"], dtype="string"),
        })
        path = self.folder / "misure.csv"
        safe_csv(path, frame)
        self.assertEqual(exported(path), [
            ["Count", "Signal", "Flags", "Mixed", "Measured", "Plain", "Text"],
            [str(BIG), "-0.0", "True", "'=1+1", str(BIG), "0.1", "001"],
            ["", "", "", str(BIG), "", "", ""],
            ["-7", "0.125", "False", "", "-7", "-0.0", "'+3"],
            ["100", "1.0", "True", "0.125", "100", "2.0", "x"],
        ])

    def test_a_result_with_labels_keeps_its_numbers(self):
        from trama_qt.window import safe_csv

        frame = pd.DataFrame({"Value": [BIG, None, 3]}, index=pd.Index(["n", "gap", "k"], name="Statistic"),
                             dtype=object)
        path = self.folder / "risultato.csv"
        safe_csv(path, frame, index=True)
        self.assertEqual(exported(path), [["Statistic", "Value"], ["n", str(BIG)], ["gap", ""], ["k", "3"]])

    def test_a_reopened_sheet_exports_from_the_window_with_every_digit(self):
        from trama_qt.window import MainWindow

        project = self.folder / "tipi.alab"
        save_project(project, {"Misure": Dataset(pd.DataFrame({"Count": objects(BIG, None, -7, 100),
                                                               "Signal": objects(-0.0, 0.125, None, 1.0)}))})
        window = MainWindow()
        self.addCleanup(window.close)
        window.open_path(project)
        window.show_sheet("data", "Misure")
        target = self.folder / "Misure.csv"
        with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(target), "")):
            window.export()
        self.assertEqual(exported(target), [["Count", "Signal"], [str(BIG), "-0.0"], ["", "0.125"], ["-7", ""],
                                            ["100", "1.0"]])
        window.project.dirty = False


if __name__ == "__main__":
    unittest.main()
