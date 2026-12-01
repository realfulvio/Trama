"""Desktop acceptance of File → File links… and synchronized batch updates, with screenshots.

    python -m trama_qt.source_links_smoke OUT [--lang en|it] [--theme light|dark] [--size 1024x768]
"""
import argparse
from dataclasses import replace
from fractions import Fraction
from hashlib import sha256
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time
import traceback

ROOT = Path(__file__).resolve().parent.parent


def _build_fixture(folder: Path):
    from openpyxl import Workbook
    from analisi import source_link, worksheet_join, xlsx_source
    from analisi.text_import import ImportOptions, TextImport, read_text_bytes
    from trama_qt.project import Project, compute

    origini = folder / "Origini"
    origini.mkdir(parents=True, exist_ok=True)

    csv_path = origini / "misure.csv"
    csv_path.write_text("ID,Dose,Segnale\nA,1,3\nB,2,5\nC,3,7\nD,4,9\n", encoding="utf-8")

    wb_path = origini / "visite.xlsx"
    book = Workbook()
    book.active.title = "Taratura"
    book.active.append(["ID", "Fattore"])
    for row in [["A", 2], ["B", 3], ["C", 4], ["D", 5]]:
        book.active.append(row)
    controls = book.create_sheet("Controlli")
    controls.append(["ID", "Valore"])
    for row in [["Q1", 10], ["Q2", 20], ["Q3", 30]]:
        controls.append(row)
    book.save(wb_path)

    project = Project()
    raw_bytes, text = read_text_bytes(csv_path)
    parsed = TextImport.parse(text, csv_path.suffix, "Automatic")
    opts = ImportOptions()
    sources = source_link.column_sources(parsed, opts, parsed.plan(opts).columns)
    project.add_tables({"Misure": parsed.table(opts)})
    project.attach_source("Misure", source_link.LinkSpec(
        csv_path, len(raw_bytes), sha256(raw_bytes).hexdigest(), parsed.delimiter, opts, sources, "ID",
    ))

    wb_bytes = wb_path.read_bytes()
    wb_sha = sha256(wb_bytes).hexdigest()
    for name in ("Taratura", "Controlli"):
        wb_opts = xlsx_source.WorkbookOptions(name, 1)
        sheet = xlsx_source.read_sheet(wb_bytes, wb_opts)
        positions = list(range(sheet.width))
        project.add_tables({name: sheet.table(positions)})
        project.attach_source(name, source_link.LinkSpec(
            wb_path, len(wb_bytes), wb_sha, "", wb_opts,
            source_link.header_sources(sheet.header, positions), "ID", kind=xlsx_source.WORKBOOK,
        ))

    project.edit_cell("Misure", 1, 2, "6")
    project.edit_cell("Taratura", 1, 1, "4")
    project.edit_cell("Controlli", 1, 1, "22")
    project.set_table_background("Misure", (1, 0, 1, 2), "#ffcc66")
    project.toggle_exclusion("Controlli", {(1, 1)})

    join_opts = {
        worksheet_join.RIGHT_SHEET: "Taratura",
        worksheet_join.LEFT_KEYS: ["ID"],
        worksheet_join.RIGHT_KEYS: ["ID"],
        worksheet_join.JOIN_TYPE: worksheet_join.LEFT,
        worksheet_join.CARDINALITY: worksheet_join.ONE_TO_ONE,
    }
    join = project.candidate("Misure", worksheet_join.METHOD, join_opts)
    project.add_result(join, compute(join, project.input_frame(join), join_data=project.join_data(join)))
    fit = project.candidate("Misure", "Linear regression", {"X": "Dose", "Y": "Segnale"})
    project.add_result(fit, compute(fit, project.input_frame(fit)))

    for dataset in project.tables.values():
        dataset.source_link = dataset.source_link.with_relative(folder)
    proj_path = folder / "prova.alab"
    project.save(proj_path)

    # Write updated files on disk (without touching project).
    csv_path.write_text("ID,Dose,Segnale\nC,3,8\nB,2,9\nA,1,3\nE,5,11\n", encoding="utf-8")
    book2 = Workbook()
    book2.active.title = "Taratura"
    book2.active.append(["ID", "Fattore"])
    for row in [["A", 2], ["B", 7], ["C", 5], ["E", 6]]:
        book2.active.append(row)
    controls2 = book2.create_sheet("Controlli")
    controls2.append(["ID", "Valore"])
    for row in [["Q3", 36], ["Q1", 10], ["Q2", 20], ["Q4", 40]]:
        controls2.append(row)
    book2.save(wb_path)
    return proj_path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("out", type=Path)
    parser.add_argument("--lang", choices=("en", "it"), default="en")
    parser.add_argument("--theme", choices=("light", "dark"), default="light")
    parser.add_argument("--size", default="1024x768")
    args = parser.parse_args(argv)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    width, height = (int(value) for value in args.size.lower().split("x"))
    prefs = Path(tempfile.mkdtemp(prefix="trama-source-links-prefs-"))
    os.environ["XDG_CONFIG_HOME"] = os.environ["APPDATA"] = str(prefs)
    sys.path.insert(0, str(ROOT))

    from PySide6 import __version__ as pyside
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from analisi.i18n import set_language
    set_language(args.lang)
    app = QApplication.instance() or QApplication(["trama-source-links-smoke"])
    from trama_qt import theme
    theme.load_fonts()
    theme.set_mode(args.theme, app, remember=False)
    theme.install_qt_translations(app, args.lang)
    from trama_qt.shortcuts_dialog import ShortcutsDialog
    from trama_qt.source_link import UpdatePreviewDialog
    from trama_qt.source_link import t as link_text
    from trama_qt.source_link_batch import BatchUpdatePreviewDialog, FileLinksDialog
    from trama_qt.window import MainWindow

    problems, shots, timings = [], [], {}
    tag = f"{args.lang}-{args.theme}-{width}x{height}"
    italian = args.lang == "it"

    def check(condition, text):
        if not condition:
            problems.append(text)

    def settle():
        for _ in range(6):
            app.processEvents()
            time.sleep(0.02)

    def shot(widget, name):
        settle()
        frame, available = widget.frameGeometry(), (widget.screen() or app.primaryScreen()).availableGeometry()
        check(frame.width() <= available.width() and frame.height() <= available.height(),
              f"{name}: {frame.width()}x{frame.height()} does not fit {available.width()}x{available.height()}")
        path = out / f"{tag}-{len(shots) + 1:02d}-{name}.png"
        check(widget.grab().save(str(path)), f"{name}: screenshot not written")
        shots.append(path.name)

    def when_modal(kind, act):
        timer = QTimer()
        timer.setInterval(30)

        def poll():
            widget = app.activeModalWidget()
            if isinstance(widget, kind):
                timer.stop()
                try:
                    act(widget)
                except Exception:  # noqa: BLE001
                    problems.append(f"{kind.__name__}:\n{traceback.format_exc()}")
                if widget.isVisible():
                    banner = getattr(widget, "blocked", None)
                    problems.append(f"{kind.__name__} stayed open"
                                    + (f": {banner.text()}" if banner is not None else ""))
                    widget.reject()

        timer.timeout.connect(poll)
        timer.start()
        return timer

    work = out / f"{tag}-files"
    shutil.rmtree(work, ignore_errors=True)
    proj_path = _build_fixture(work)

    window = MainWindow()
    errors = []
    window.error = lambda error: errors.append(str(error))
    window._ask = lambda *a, error=None, **k: errors.append(f"calculation failed: {error}")
    available = (window.screen() or app.primaryScreen()).availableGeometry()
    window.resize(min(width, available.width()), min(height, available.height()))
    window.show()
    app.processEvents()
    theme.keep_on_screen(window)

    def wait():
        end = time.monotonic() + 120
        while window.job is not None and time.monotonic() < end:
            app.processEvents()
            time.sleep(0.02)
        settle()

    try:
        window.open_path(proj_path)
        settle()
        check(window.actions["source_links"].isEnabled(), "File links action disabled with linked worksheets")

        # 1. Open File -> File links... while on a Result sheet, press Check, inspect status, Esc to test keyboard cancel.
        result_idx = next(i for i, run in enumerate(window.project.runs) if run.method == "Linear regression")
        window.open_sheet(("result", result_idx))
        settle()
        check(not window.actions["refresh_source"].isEnabled(), "single-sheet Update should be off on result sheet")
        check(window.actions["source_links"].isEnabled(), "File links should remain enabled on result sheet")

        def check_and_cancel(dialog):
            shot(dialog, "file-links")
            QTest.keyClick(dialog, Qt.Key.Key_Tab)
            settle()
            dialog.check_button.click()
            end = time.monotonic() + 30
            while dialog._check_future is not None and time.monotonic() < end:
                app.processEvents()
                time.sleep(0.01)
            settle()
            check("conflicts" in dialog.table.item(0, 5).text() or "conflitti" in dialog.table.item(0, 5).text(),
                  f"unexpected check text: {dialog.table.item(0, 5).text()}")
            QTest.keyClick(dialog, Qt.Key.Key_Escape)

        t0 = time.perf_counter()
        timer = when_modal(FileLinksDialog, check_and_cancel)
        window.actions["source_links"].trigger()
        settle()
        timer.stop()
        timings["check"] = time.perf_counter() - t0

        # 2. Re-open File links and launch Update... -> BatchUpdatePreviewDialog -> Details... -> Apply via Enter.
        def launch_update(dialog):
            QTest.keyClick(dialog.update_button, Qt.Key.Key_Return)

        def act_batch(batch):
            shot(batch, "batch-preview")
            check(not batch.apply_button.isEnabled(), "Apply should be disabled with open conflicts")
            check(batch.blocked.objectName() == "infoBanner", f"expected infoBanner, got {batch.blocked.objectName()}")

            # Resolve Misure (keep project) and Taratura (use file) through real Details... modal dialogs.
            for row, btn_name in ((0, "all_project"), (1, "all_file")):
                batch.table.selectRow(row)
                batch.table.setCurrentCell(row, 0)
                settle()

                def decide(dlg, attr=btn_name, r=row):
                    if r == 0:
                        shot(dlg, "details-misure")
                    getattr(dlg.conflicts, attr).click()
                    settle()
                    dlg.accept()

                d_timer = when_modal(UpdatePreviewDialog, decide)
                batch.details_button.click()
                settle()
                d_timer.stop()

            settle()
            check(batch.apply_button.isEnabled(), f"Apply stayed disabled: {batch.blocked.text()}")
            shot(batch, "batch-ready")
            QTest.keyClick(batch.apply_button, Qt.Key.Key_Return)

        t0 = time.perf_counter()
        t_links = when_modal(FileLinksDialog, launch_update)
        t_batch = when_modal(BatchUpdatePreviewDialog, act_batch)
        window.actions["source_links"].trigger()
        wait()
        t_links.stop()
        t_batch.stop()
        timings["update_and_recalc"] = time.perf_counter() - t0

        fit = next(run for run in window.project.runs if run.method == "Linear regression")
        slope = float(fit.result.tables["Regression"]["Value"]["Slope"])
        check(abs(slope - float(Fraction(68, 35))) < 1e-12, f"slope {slope} != 68/35")
        shot(window, "after-apply")

        # 3. Single Undo & Redo.
        t0 = time.perf_counter()
        window.undo()
        wait()
        timings["undo"] = time.perf_counter() - t0
        check(abs(float(fit.result.tables["Regression"]["Value"]["Slope"]) - 1.9) < 1e-12, "Undo did not restore slope 1.9")

        window.undo(redo=True)
        wait()
        check(abs(float(fit.result.tables["Regression"]["Value"]["Slope"]) - float(Fraction(68, 35))) < 1e-12,
              "Redo did not restore slope 68/35")

        # 4. F1 shortcut still works.
        shortcuts_opened = []
        f1_timer = when_modal(ShortcutsDialog, lambda d: (shortcuts_opened.append(d.windowTitle()), d.reject()))
        window.activateWindow()
        settle()
        QTest.keyClick(window, Qt.Key.Key_F1)
        settle()
        f1_timer.stop()
        check(bool(shortcuts_opened), "F1 did not open ShortcutsDialog")

        window.project.save(proj_path)
        check(link_text("File links…") == ("Collegamenti ai file…" if italian else "File links…"), "menu i18n text")
        check(not errors, f"window errors: {errors}")
    except Exception:  # noqa: BLE001
        problems.append("stopped:\n" + traceback.format_exc())
    finally:
        for session in window.sessions:
            session.project.dirty = False
        window.close()
        app.processEvents()

    screen = app.primaryScreen()
    geometry = screen.availableGeometry()
    lines = [
        f"Source links smoke · {tag} · PySide6 {pyside} · platform {app.platformName()} · {sys.platform}",
        f"Screen {screen.name()}: available {geometry.width()}x{geometry.height()}, device pixel ratio "
        f"{screen.devicePixelRatio()}, logical DPI {screen.logicalDotsPerInch()}"
        + (f" (QT_SCALE_FACTOR={os.environ['QT_SCALE_FACTOR']}; scale override)"
           if "QT_SCALE_FACTOR" in os.environ else " (system scale)"),
        f"Window {window.width()}x{window.height()}",
        f"Screenshots: {len(shots)}",
        *(f"{name}: {seconds:.3f} s" for name, seconds in timings.items()),
        "",
    ] + (problems or ["No problems found."])
    (out / f"{tag}-report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    status = "FAIL" if problems else "PASS"
    (out / f"{tag}-status.txt").write_text(status + "\n", encoding="utf-8")
    print(f"Source links smoke {tag}: {status} ({out})")
    for problem in problems:
        print("  -", problem)
    return 0 if status == "PASS" else 1


def run_dedicated(folder, sizes=((1024, 768), (1600, 1000))):
    folder = Path(folder)
    failures = [
        main([str(folder / f"{language}-{mode}"), "--lang", language, "--theme", mode, "--size", f"{w}x{h}"])
        for language in ("en", "it") for mode in ("light", "dark") for w, h in sizes
    ]
    status = "FAIL" if any(failures) else "PASS"
    (folder / "status.txt").write_text(status + "\n", encoding="utf-8")
    return status


if __name__ == "__main__":
    raise SystemExit(main())
