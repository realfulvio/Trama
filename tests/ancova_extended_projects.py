"""Write or check the synthetic projects of the extended ANCOVA (``docs/examples/Ancova-estesa-*.alab``).

``python tests/ancova_extended_projects.py write``  builds the two projects from ``tests/data/ancova-extended/casi``
by running the analysis in the application window (offscreen), so the linked graph is saved as it is
when a person does it. ``python tests/ancova_extended_projects.py check`` reopens them, recalculates every
analysis from the saved recipe and compares each table with the base-R oracle. Excluded cells stay excluded
in the saved worksheet; nothing is typed by hand.
"""
from pathlib import Path
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import pandas as pd  # noqa: E402

import ancova_extended_reference as reference  # noqa: E402
from analisi.data import load_project  # noqa: E402

EXAMPLES = HERE.parent / "docs" / "examples"
CASES = {"bilanciato": "Ancova-estesa-bilanciato.alab", "sbilanciato": "Ancova-estesa-sbilanciato.alab"}
METHOD = "Multifactor ANOVA"


def worksheet_of(case):
    """The worksheet a person sees: every observation, with the identifier and the use flag left out."""
    data = pd.read_csv(reference.DATA / "casi" / f"{case}.csv")
    return data.drop(columns=["ID", "Usa"]), [int(row) for row in data.index[data["Usa"] != 1]]


def write(case, path):
    from PySide6.QtWidgets import QApplication
    from trama_qt.window import MainWindow
    from trama_qt import theme
    app = QApplication.instance() or QApplication(["ancova-projects", "-platform", "offscreen"])
    theme.load_fonts()
    theme.apply(app)
    frame, excluded = worksheet_of(case)
    window = MainWindow()
    window.project.dirty = False
    window.show()
    with tempfile.TemporaryDirectory() as folder:
        csv = Path(folder) / f"{case.capitalize()}.csv"
        frame.to_csv(csv, index=False)
        window.open_path(csv)
        app.processEvents()
        title = window.selected[1]
        column = list(frame.columns).index("Y")
        window.project.tables[title].excluded.update((row, column) for row in excluded)
        options = reference.recipe()
        options["Add linked profile graph"] = True
        candidate = window.project.candidate(title, METHOD, options)
        window.calculate_candidate(candidate, window.project.tables[title].frame(mask_excluded=True), None)
        while window.job is not None:
            app.processEvents()
        for run in window.project.runs:
            if run.calculation_error:
                raise SystemExit(f"{case}: {run.calculation_error}")
        window.project.save(path)
        window.project.dirty = False
        window.close()


def check(path, case):
    tables = load_project(path)
    (name, data), = tables.items()
    frame = data.frame(mask_excluded=True)
    method, options = data.analyses[0]
    assert method == METHOD, method
    report = reference.check_case(case, frame=frame, options=options)
    assert len(data.analyses) == 2, [item[0] for item in data.analyses]
    assert data.analysis_sources, "the linked graph was not saved"
    return report


def main(argv):
    if len(argv) != 2 or argv[1] not in {"write", "check"}:
        print(__doc__)
        return 2
    bad = 0
    for case, file in CASES.items():
        path = EXAMPLES / file
        if argv[1] == "write":
            write(case, path)
            print(f"wrote {path.relative_to(HERE.parent)}")
        for label, failures in check(path, case):
            print(("FAIL " if failures else "ok   ") + f"{file}: {label}")
            for line in failures:
                print("     " + line)
            bad += bool(failures)
    print("PASS" if not bad else f"{bad} table(s) differ")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
