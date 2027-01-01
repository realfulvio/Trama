"""Exercise the packaged quadratic analysis in both languages and read back the exported numbers."""
import json
import traceback
from unittest import mock

from analisi import lda, lda_plot, qda, qda_plot
from analisi.i18n import active_language, set_language

from . import theme
from .elastic_net_smoke import _load, _size
from .huber_smoke import HuberSmoke
from .lda_smoke import DiscriminantSmoke, ROOT, SHEETS
from .smoke import LANGUAGES, Smoke


class QuadraticSmoke(DiscriminantSmoke):
    action = "qda"
    model = qda
    graph_method = qda_plot.METHOD

    def __init__(self, folder, dark=False, size=None):
        Smoke.__init__(self, folder)
        self.dark, self.size, self.saved = dark, size, None
        self.adapter = _load("qda_adapter_smoke", ROOT / "tests" / "qda_adapter.py")

    def open_window(self, language):
        with mock.patch("trama_qt.huber_smoke.DATA", self.adapter.DATA), mock.patch("trama_qt.huber_smoke.SHEETS", SHEETS):
            window = HuberSmoke.open_window(self, language)
        qda.clear_cache()
        return window

    def graph(self, first, run):
        window = self.window
        index = self._graph(run)
        fits = qda.STATS["fits"]
        for label, sheet in (("R03", "stima"), ("E03", "nuovi")):
            window.open_sheet(("graph", index))
            self.wait()
            figure = window.project.runs[index].result.figure
            axes = figure.axes[0]
            self.expect(any(item.get_gid() == "qda-regions" for item in axes.collections), "Missing regions")
            self.expect((axes.get_xlabel(), axes.get_ylabel()) == ("X", "Y"), "Wrong predictor labels")
            meta = getattr(figure, lda_plot.ATTR_DATA)
            window.page.lda_select(meta["names"].index(label))
            self.shot(window, f"graph-{sheet}")
            window.page.lda_row_action.trigger()
            self.app.processEvents()
            rows = [item.row() for item in window.sheet.selectionModel().selectedRows()]
            self.expect(window.selected == ("data", sheet) and rows == [2], f"{label} opens {window.selected} {rows}")
        window.open_sheet(("graph", index))
        self.wait()
        window.page.lda_select(None)
        self.shot(window, "regions")
        if first:
            for suffix in ("png", "svg", "pdf"):
                self.save_as(window.export, self.folder / f"regions.{suffix}")
        self.expect(qda.STATS["fits"] == fits, "Graph navigation fitted again")

    def run_language(self, language):
        first = language == LANGUAGES[0]
        window = self.open_window(language)
        try:
            self.note(f"window {window.width()}×{window.height()} logical pixels")
            self.escape()
            fits = qda.STATS["fits"]
            initial = self.analyse(self.adapter.recipe(), linked=True, record=True)
            self.expect(qda.STATS["fits"] == fits + 4, "Expected one model and three held-out folds")
            self.digits(initial)
            self.graph(first, initial)
            if first:
                self.saved = self.folder / "qda.alab"
                window.project.save(self.saved)
                self.reopen(initial)
            before = initial.result.tables[lda.EXTERNAL].copy()
            window.open_sheet(("data", "nuovi"))
            window.edit_cell("nuovi", 0, 2, "9")
            self.wait()
            self.expect(not initial.result.tables[lda.EXTERNAL].equals(before), "New cases did not refresh")
            self.expect(qda.STATS["fits"] == fits + 4, "Editing a new case fitted again")
            window.undo()
            self.wait()
            self.expect(initial.result.tables[lda.EXTERNAL].equals(before), "Undo changed predictions")
            cases = {}
            for key, priors in self.adapter.CASES.items():
                run = initial if priors == lda.EMPIRICAL else self.analyse(self.adapter.recipe(priors))
                folder = self.folder / "csv" / language / key
                folder.mkdir(parents=True, exist_ok=True)
                window.open_sheet(("result", window.project.runs.index(run)))
                for pos, title in enumerate(run.result.tables):
                    window.result_tabs.setCurrentIndex(pos)
                    self.save_as(window.export, folder / f"{title}.csv")
                    if title == lda.CROSS_MATRIX:
                        self.shot(window, f"validation-{key}")
                cases[key] = self.adapter.case(self.adapter.from_csv(folder))
            dest = self.folder / ("finestra.json" if first else f"finestra-{language}.json")
            dest.write_text(json.dumps(cases, allow_nan=False, ensure_ascii=False, indent=2), encoding="utf-8")
            self.adapter.compare(json.loads((self.adapter.DATA / "atteso.json").read_text(encoding="utf-8")), cases)
            self.note("Both priors, covariance matrices, validation and external predictions from CSV verified")
        except Exception:
            self.problem("stopped:\n" + traceback.format_exc())
        finally:
            self.close_window()


def run(folder, languages=LANGUAGES, dark=False, size=None):
    smoke = QuadraticSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
    previous = active_language()
    try:
        for language in languages:
            smoke.run_language(language)
    finally:
        set_language(previous)
        theme.install_qt_translations(smoke.app, previous)
    return smoke.report()
