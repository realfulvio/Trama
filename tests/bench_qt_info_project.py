"""Exercise Classic Qt projects at the Info sheet limit. Run with python -m tests.bench_qt_info_project."""
import argparse
from dataclasses import replace
import json
from pathlib import Path
import platform
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np
import pandas as pd

from analisi.info import InfoSheet, MAX_INFO_SHEETS, NoteAppearance
from trama_qt.info_defaults import InfoDefaults
from trama_qt.project import Project


def benchmark(folder, rows):
    values = np.random.default_rng(99).standard_normal((rows, 6))
    values[::191, 0] = np.nan
    values[1, 2] = -0.0
    data = pd.DataFrame(values, columns=list("XYZUVW"))
    defaults = InfoDefaults(True, False, (("Scale", "2,5"), ("Batch", "009")))
    project = Project()
    names = ["Curve Ω"] + [f"Table {i}" for i in range(1, MAX_INFO_SHEETS // 2)]
    project.add_tables({s: data if i == 0 else data.iloc[:4].copy() for i, s in enumerate(names)},
                       info_defaults=defaults)
    colors = ("red", "green", "purple", "blue", "yellow", "orange", "steel")
    notes = [
        InfoSheet(f"Note {i}", notes=f"{i:03d} Ω.\nCaffè", table=name, floating=True, use_constants=False,
                  note_appearance=NoteAppearance(size=(640, 378), color=colors[i % len(colors)], collapsed=i % 2 == 0))
        for i, name in enumerate(names)
    ]
    project.update_info_sheets({**project.info_sheets, **{s.uid: s for s in notes}})
    expected = dict(project.info_sheets)
    assert len(expected) == MAX_INFO_SHEETS
    try:
        project.add_tables({"Overflow": data.iloc[:4].copy()}, info_defaults=defaults)
    except ValueError:
        pass
    else:
        raise AssertionError("An automatic Info sheet exceeded the project limit")
    assert list(project.tables) == names and project.info_sheets == expected
    for name in names[:2]:
        project.tables[name].set_formula("Result", '=X * INFO("Scale")')
    head = next(iter(expected.values()))

    def check(current, factor):
        assert current.info_sheets == expected
        assert list(current.tables) == names
        frame = current.tables[names[0]].frame()
        np.testing.assert_array_equal(frame["Result"], values[:, 0] * factor)
        np.testing.assert_array_equal(current.tables[names[1]].frame()["Result"], values[:4, 0] * 2.5)
        actual = frame[list(data.columns)].to_numpy(dtype=float)
        np.testing.assert_array_equal(actual, values)
        assert np.signbit(actual[1, 2]), "Signed zero changed"

    path = folder / "info.alab"
    samples = []
    for i, factor in enumerate((2.5, 4.0, 1.5)):
        if i:
            updated = replace(head, fields=(("Scale", str(factor)), head.fields[1]))
            expected[head.uid] = updated
            project.change_info(updated)
        check(project, factor)
        start = perf_counter()
        project.save(path)
        saved = perf_counter() - start
        project = Project()
        start = perf_counter()
        project.load(path)
        opened = perf_counter() - start
        check(project, factor)
        samples.append(dict(factor=factor, save_seconds=saved, load_seconds=opened, bytes=path.stat().st_size))
    return dict(platform=platform.system(), rows=rows, tables=len(names), notes=len(notes),
                save_median=median(s["save_seconds"] for s in samples),
                load_median=median(s["load_seconds"] for s in samples), samples=samples)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=50_000)
    args = parser.parse_args()
    if args.rows < 4:
        parser.error("Use at least four rows.")
    with TemporaryDirectory() as temp:
        print(json.dumps(benchmark(Path(temp), args.rows), indent=2))
