"""Time and memory of the extended ANCOVA on a large synthetic worksheet.

``python tests/bench_ancova_extended.py``            engine only: fit, tables, graph artists and draw, each with its own time and peak memory
``python tests/bench_ancova_extended.py --window``   also the application window (offscreen): add the linked graph,
                                                    save, reopen, open the graph and cancel, counting the fits

The worksheet is 50,000 observations, two factors with 4 and 3 levels, two covariates. The recipe fits every
covariate term, reports the means at several covariate values, the simple slopes with all pairs and a
prediction profile with a 200-point grid for every factor combination and two values of the second covariate.
Times are wall-clock seconds (``time.perf_counter``) on this machine; the peak is Python's ``tracemalloc`` peak
of that step alone, so it does not include the memory of NumPy's own allocator pools or of Qt.
"""
from pathlib import Path
import argparse
import os
import platform
import sys
import tempfile
import time
import tracemalloc
from unittest import mock

import numpy as np
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from analisi import ancova_profile_plot, workbench  # noqa: E402
from analisi.anova_covariates import TERMS  # noqa: E402

METHOD = "Multifactor ANOVA"
ROWS = 50_000


def worksheet(rows=ROWS, seed=11):
    rng = np.random.default_rng(seed)
    a = np.arange(rows) % 4
    b = (np.arange(rows) // 4) % 3
    x = rng.normal(size=rows)
    z = rng.normal(size=rows)
    y = (2.0 * a + 1.0 * b + (1.5 + 0.3 * a) * x - (0.7 + 0.2 * b) * z + 0.25 * x * z
         + rng.normal(scale=0.4, size=rows))
    return pd.DataFrame({"A": [f"A{i}" for i in a], "B": [f"B{i}" for i in b], "X": x, "Z": z, "Y": y})


def term(covariates, factors=()):
    return {"Covariates": list(covariates), "Factors": list(factors)}


def recipe():
    terms = [term(["X"], ["A"]), term(["X"], ["B"]), term(["X"], ["A", "B"]), term(["Z"], ["A"]),
             term(["Z"], ["B"]), term(["X", "Z"])]
    return {"Response": "Y", "Factors": ["A", "B"], "Interaction order": 2, "Covariates": ["X", "Z"],
            "Covariate references": {"X": 0.0, "Z": 0.0}, TERMS: terms,
            "Estimated marginal means": True, "Marginal mean factors": ["A", "B"],
            "Marginal mean covariate values": {"X": [-1.0, 0.0, 1.0], "Z": [-1.0, 1.0]},
            "Simple slopes": True, "Simple slope covariate": "X", "Simple slope factors": ["A", "B"],
            "Simple slope held values": {"Z": [-1.0, 0.0, 1.0]}, "Simple slope comparison": "All pairs",
            "Simple slope comparison factor": "A",
            "Prediction profile": True, "Profile covariate": "X", "Profile group factors": ["A", "B"],
            "Profile held values": {"Z": [-1.0, 1.0]}, "Profile grid points": 200,
            "Profile interval": "Individual prediction interval", "Profile show observations": False}


def measure(label, function):
    tracemalloc.start()
    started = time.perf_counter()
    value = function()
    seconds = time.perf_counter() - started
    _current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    print(f"{label:<34} {seconds:8.3f} s   peak {peak / 2**20:9.1f} MiB (tracemalloc)")
    return value, seconds, peak


def engine(frame):
    options = recipe()
    fit_options = {key: value for key, value in options.items()
                   if key not in {"Estimated marginal means", "Marginal mean factors", "Marginal mean covariate values",
                                  "Simple slopes", "Prediction profile"} and not key.startswith(("Simple slope ", "Profile "))}
    _, fit_seconds, _ = measure("fit and ANOVA (terms, Type III)", lambda: workbench.analyse(METHOD, frame, fit_options))
    # The tables read the same fit: time them as the difference between the whole recipe and the fit alone.
    result, whole_seconds, whole_peak = measure("whole recipe (fit + tables)", lambda: workbench.analyse(METHOD, frame, options))
    print(f"{'tables on top of the fit':<34} {whole_seconds - fit_seconds:8.3f} s")
    profile = result.tables["Prediction profile"]
    print(f"rows: means {len(result.tables['Estimated marginal means'])}, slopes {len(result.tables['Simple slopes'])}, "
          f"comparisons {len(result.tables['Simple slope comparisons'])}, profile {len(profile)}")
    # The graph reads the sheet only: building its artists and rasterising them are timed apart. The figure is
    # drawn with the Agg canvas, 8 × 5 inches at 100 dpi, as the application does for an export to PNG.
    figure, _, _ = measure("graph artists from the sheet", lambda: ancova_profile_plot.profile_graph(profile, {}).figure)
    canvas = FigureCanvasAgg(figure)
    measure("first draw (Agg, 800 x 500 px)", canvas.draw)
    started = time.perf_counter()
    figure.stale = True
    canvas.draw()
    print(f"{'second draw of the same figure':<34} {time.perf_counter() - started:8.3f} s")
    return result


def window(frame):
    from PySide6.QtWidgets import QApplication
    from trama_qt import theme
    from trama_qt.window import MainWindow
    app = QApplication.instance() or QApplication(["bench-ancova", "-platform", "offscreen"])
    theme.load_fonts()
    theme.apply(app)
    win = MainWindow()
    win.project.dirty = False
    win.show()

    def wait():
        while win.job is not None:
            app.processEvents()
            time.sleep(0.01)
        app.processEvents()

    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        csv = folder / "grande.csv"
        frame.to_csv(csv, index=False)
        started = time.perf_counter()
        win.open_path(csv)
        wait()
        print(f"{'open the worksheet':<34} {time.perf_counter() - started:8.3f} s")
        title = win.selected[1]
        options = recipe()
        options["Add linked profile graph"] = True
        fit = workbench.engine._factorial_anova_components
        with mock.patch.object(workbench.engine, "_factorial_anova_components", wraps=fit) as traced:
            started = time.perf_counter()
            candidate = win.project.candidate(title, METHOD, options)
            win.calculate_candidate(candidate, win.project.tables[title].frame(mask_excluded=True), None)
            wait()
            print(f"{'calculate: fit, tables and graph':<34} {time.perf_counter() - started:8.3f} s   fits: {traced.call_count}")
            assert traced.call_count == 1 and len(win.project.runs) == 2, (traced.call_count, len(win.project.runs))
        path = folder / "grande.alab"
        started = time.perf_counter()
        win.project.save(path)
        print(f"{'save .alab':<34} {time.perf_counter() - started:8.3f} s   {path.stat().st_size / 2**20:.1f} MiB")
        with mock.patch.object(workbench.engine, "_factorial_anova_components", wraps=fit) as traced:
            started = time.perf_counter()
            win.open_path(path)
            wait()
            win.open_sheet(("graph", 1))
            wait()
            print(f"{'reopen and open the graph':<34} {time.perf_counter() - started:8.3f} s   fits: {traced.call_count}")
            assert traced.call_count == 0, "reopening the project fitted the model again"
        controls, start = [], win._start

        def capture(future, control, done, label):
            controls.append(control)
            return start(future, control, done, label)

        def cancelling(*args, **kwargs):
            while not controls:
                time.sleep(0.005)
            time.sleep(0.05)
            controls[0].cancel.set()
            return fit(*args, **kwargs)

        run = win.project.runs[0]
        before = (dict(run.options), run.result.tables["Simple slopes"].copy())
        with mock.patch.object(win, "_start", capture), mock.patch.object(workbench.engine, "_factorial_anova_components", cancelling):
            win.error = lambda error: print("error:", error)
            started = time.perf_counter()
            win.refresh_runs([run])
            wait()
            print(f"{'cancel during the fit':<34} {time.perf_counter() - started:8.3f} s")
        run = win.project.runs[0]
        assert run.options == before[0]
        pd.testing.assert_frame_equal(run.result.tables["Simple slopes"], before[1])
        started = time.perf_counter()
        win.refresh_runs([run])
        wait()
        print(f"{'recalculate after the cancel':<34} {time.perf_counter() - started:8.3f} s   "
              f"error: {win.project.runs[0].calculation_error}")
        win.project.dirty = False
        win.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--window", action="store_true", help="also run the window flow")
    parser.add_argument("--rows", type=int, default=ROWS)
    arguments = parser.parse_args()
    import scipy
    import statsmodels
    print(f"Python {platform.python_version()}, NumPy {np.__version__}, pandas {pd.__version__}, SciPy {scipy.__version__}, "
          f"statsmodels {statsmodels.__version__}, {platform.platform()}, {os.cpu_count()} CPUs")
    frame = worksheet(arguments.rows)
    print(f"worksheet: {len(frame)} rows, 4 × 3 factors, 2 covariates")
    engine(frame)
    if arguments.window:
        window(frame)


if __name__ == "__main__":
    main()
