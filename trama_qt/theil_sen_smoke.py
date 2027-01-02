"""Theil–Sen regression on the real Qt window.

``python -m trama_qt.theil_sen_smoke FOLDER [--dark] [--size 1024x768]``
or ``python -m trama_qt --smoke FOLDER --only qt-theil-sen``.

Imports the six synthetic sheets, excludes the marked row, runs both intercepts, exports the
result pages and writes the numbers read back from those CSV files. Screenshots stay in FOLDER.
"""
import json
import os
from pathlib import Path
import sys
import tempfile
from unittest import mock

os.environ.setdefault("MPLBACKEND", "QtAgg")

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QDialog

from analisi import theil_sen as engine
from analisi.data import load_tables

from .elastic_net_smoke import ElasticNetSmoke
from .smoke import LANGUAGES, Smoke

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tests" / "data" / "theil_sen" / "campioni.csv"


def _size(text):
    if not text:
        return None
    width, height = text.lower().split("x")
    return int(width), int(height)


class TheilSenSmoke(ElasticNetSmoke):
    def __init__(self, folder, dark=False, size=None):
        Smoke.__init__(self, folder)
        self.dark, self.size, self.saved = dark, size, None
        sys.path.insert(0, str(ROOT / "tests"))
        import theil_sen_adapter as adapter
        self.adapter = adapter

    def open_window(self, language):
        from analisi.i18n import set_language
        from . import theme
        from .window import MainWindow
        self.language = language
        set_language(language)
        theme.install_qt_translations(self.app, language)
        engine.clear_cache()
        self.window = MainWindow()
        self.window.error = lambda error: self.problem(f"error shown: {error}")
        available = self.screen_rect(self.window)
        width, height = self.size or (1600, 1000)
        self.window.resize(min(width, max(640, available.width() - 8)),
                           min(height, max(480, available.height() - 8)))
        self.window.show()
        self.app.processEvents()
        return self.window

    def close_window(self):
        self.window.project.dirty = False
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()

    def choose(self, box, value):
        position = box.findData(value)
        self.expect(position >= 0, f"missing choice {value}")
        box.setCurrentIndex(position)

    def fill(self, dialog, method, level):
        editor = dialog.theil_sen
        self.choose(editor.x, "X")
        self.choose(editor.y, "Y")
        self.choose(editor.identifier, "ID")
        self.choose(editor.intercept, method)
        editor.level.setText(str(level).replace(".", ",") if self.language == "it" else str(level))
        editor.graph.setChecked(True)

    def analyse(self, sheet, method, level):
        window = self.window
        window.open_sheet(("data", sheet))
        self.app.processEvents()

        def script(dialog):
            self.fill(dialog, method, level)
            dialog.accept()
            self.expect(dialog.result is not None, dialog.banner.text())
            return True

        self.ask(window.actions["theil_sen"].trigger, script)
        run = next(item for item in reversed(window.project.runs) if item.method == engine.METHOD and item.title == sheet)
        self.expect(run.calculation_error is None and run.result is not None, str(run.calculation_error))
        return run

    def export_sheet(self, run, folder, prefix):
        window = self.window
        folder.mkdir(parents=True, exist_ok=True)
        window.open_sheet(("result", window.project.runs.index(run)))
        for position, title in enumerate(run.result.tables):
            if title not in (engine.SHEET, engine.COUNTS):
                continue
            window.result_tabs.setCurrentIndex(position)
            self.save_as(window.export, folder / f"{prefix}-{title}.csv")

    def exclude_marked(self, sheet, rows):
        window = self.window
        window.open_sheet(("data", sheet))
        columns = list(window.project.tables[sheet].raw.columns)
        for index, row in enumerate(rows):
            if row["esclusa"] != "1":
                continue
            for name in ("X", "Y"):
                window.sheet.setCurrentIndex(window.sheet.model().index(index, columns.index(name)))
                window.toggle_exclusion()
                self.app.processEvents()
        self.wait()

    def run_language(self, language):
        from analisi.i18n import set_language
        from . import theme
        set_language(language)
        theme.install_qt_translations(self.app, language)
        self.language = language
        self.open_window(language)
        try:
            theme.keep_on_screen(self.window)
            self.app.processEvents()
            grouped = self.adapter.samples()
            tables = {}
            for name, rows in grouped.items():
                frame = self.adapter.frame_of(rows)
                # Keep excluded values visible; exclusion is applied in the sheet.
                frame = frame.copy()
                for index, row in enumerate(rows):
                    if row["esclusa"] == "1":
                        frame.loc[index, "X"] = float(row["X"])
                        frame.loc[index, "Y"] = float(row["Y"])
                tables[name] = frame
            self.window.project.add_tables(tables)
            self.window.project.dirty = False
            self.app.processEvents()
            csv_folder = self.folder / "csv"
            document = {}
            for name, rows in grouped.items():
                self.exclude_marked(name, rows)
                level = rows[0]["IC"]
                separate = self.analyse(name, engine.SEPARATE, level)
                joint = self.analyse(name, engine.JOINT, level)
                self.export_sheet(separate, csv_folder, f"{name}-separata")
                self.export_sheet(joint, csv_folder, f"{name}-congiunta")
                self.window.open_sheet(("graph", self.window.project.runs.index(separate)))
                self.app.processEvents()
                self.shot(self.window, name)
            document = self.adapter.from_csv(csv_folder)
            (self.folder / f"{language}-finestra.json").write_text(
                json.dumps(document, ensure_ascii=False, indent=2), encoding="utf-8")
            if language == "en":
                (self.folder / "finestra.json").write_text(
                    json.dumps(document, ensure_ascii=False, indent=2), encoding="utf-8")
            dialog_sheet = "anomalia"
            self.window.open_sheet(("data", dialog_sheet))

            def show(dialog):
                self.fill(dialog, engine.SEPARATE, 95)
                self.shot(dialog, "dialog")
                dialog.theil_sen.level.setText("0")
                dialog.accept()
                self.expect(dialog.result is None, "level 0 was accepted")
                self.shot(dialog, "error")
                self.fill(dialog, engine.SEPARATE, 95)
                return False

            self.ask(self.window.actions["theil_sen"].trigger, show)
            self.shot(self.window, "window")
        finally:
            self.close_window()

    def report(self):
        from PySide6 import __version__ as PYSIDE_VERSION
        from PySide6.QtCore import QRect
        screen = self.app.primaryScreen()
        geometry = screen.availableGeometry() if screen else QRect()
        lines = [f"Trama Qt · Theil–Sen regression smoke · PySide6 {PYSIDE_VERSION} · platform "
                 f"{self.app.platformName()} · theme {'dark' if self.dark else 'light'} · window "
                 f"{self.size or (1600, 1000)}",
                 f"Screen {screen.name() if screen else '?'}: available {geometry.width()}×{geometry.height()}, "
                 f"device pixel ratio {screen.devicePixelRatio() if screen else '?'}, "
                 f"logical DPI {screen.logicalDotsPerInch() if screen else '?'}, "
                 f"QT_SCALE_FACTOR {os.environ.get('QT_SCALE_FACTOR', '(not set)')}",
                 f"Screenshots: {self.shots}", ""]
        lines += self.problems or ["No problems found."]
        (self.folder / "report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        status = "FAIL" if self.problems else "PASS"
        (self.folder / "status.txt").write_text(status + "\n", encoding="utf-8")
        return status


def extract(folder):
    with tempfile.TemporaryDirectory() as config, mock.patch.dict(
            os.environ, {"APPDATA": config, "XDG_CONFIG_HOME": config, "HOME": config}):
        app = QApplication.instance() or QApplication([sys.argv[0]])
        from . import theme
        theme.load_fonts()
        theme.apply(app)
        smoke = TheilSenSmoke(folder)
        smoke.run_language("en")
        if smoke.problems:
            raise RuntimeError("\n".join(smoke.problems))
        return json.loads((Path(folder) / "finestra.json").read_text(encoding="utf-8"))


def run(folder, languages=LANGUAGES, dark=False, size=None):
    from analisi.i18n import active_language, set_language
    from . import theme
    smoke = TheilSenSmoke(folder, dark, _size(size) if isinstance(size, str) else size)
    previous = active_language()
    try:
        for language in languages:
            smoke.run_language(language)
    finally:
        set_language(previous)
        theme.install_qt_translations(smoke.app, previous)
    return smoke.report()


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    folder = next(value for value in argv if not value.startswith("--"))
    dark = "--dark" in argv
    size = argv[argv.index("--size") + 1] if "--size" in argv else None
    app = QApplication.instance() or QApplication([sys.argv[0]])
    from . import theme
    theme.load_fonts()
    theme.apply(app, dark=dark)
    raise SystemExit(run(folder, dark=dark, size=size))


if __name__ == "__main__":
    main()
