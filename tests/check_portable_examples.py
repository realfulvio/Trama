"""Exercise Classic Qt load/save on copies of the examples in a Windows portable ZIP."""
import argparse
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg

from trama_qt.project import Project


def signature(project):
    return (
        list(project.tables),
        [(run.title, run.method, run.reference) for run in project.runs],
        project.info_sheets.copy(),
        len(project.layouts),
    )


def round_trip(payload, folder, refresh):
    source = folder / "example.alab"
    source.write_bytes(payload)
    original = Project()
    original.load(source)
    expected = signature(original)
    figures = 0
    if refresh and original.runs:
        job = original.plan_refresh(original.runs)
        errors = original.apply_refresh(job, original.run_refresh(job))
        if errors:
            raise ValueError(" | ".join(errors))
        for run in original.runs:
            if run.result is None:
                raise ValueError(f"No result for {run.method}")
            if run.result.figure is not None:
                FigureCanvasAgg(run.result.figure).draw()
                figures += 1

    current = original
    first = folder / "first.alab"
    second = folder / "second.alab"
    for path in (first, second):
        current.save(path)
        current = Project()
        current.load(path)
        if signature(current) != expected:
            raise ValueError("Worksheet order, analysis references, Info sheets or layout count changed")
        for title, table in original.tables.items():
            for masked in (False, True):
                pd.testing.assert_frame_equal(
                    table.frame(mask_excluded=masked),
                    current.tables[title].frame(mask_excluded=masked),
                    check_exact=True,
                )
    if first.read_bytes() != second.read_bytes():
        raise ValueError("The second save changed the file")
    return len(current.tables), len(current.runs), figures


def check(archive, refresh):
    examples = sheets = runs = figures = 0
    failed = []
    with ZipFile(archive) as package:
        for entry in package.infolist():
            name = PurePosixPath(entry.filename)
            if name.parts[:3] != ("Trama", "docs", "examples") or name.suffix.lower() != ".alab":
                continue
            examples += 1
            try:
                with TemporaryDirectory() as temp:
                    counts = round_trip(package.read(entry), Path(temp), refresh)
            except Exception as exc:
                print(f"FAIL {name}: {type(exc).__name__}: {exc}", flush=True)
                failed.append(name)
                continue
            sheets += counts[0]
            runs += counts[1]
            figures += counts[2]
    print(f"{examples - len(failed)}/{examples} examples, {sheets} sheets, {runs} runs, {figures} figures drawn")
    if not examples or failed:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--refresh", action="store_true", help="Recalculate analyses and render figures before saving")
    args = parser.parse_args()
    check(args.archive, args.refresh)
