"""Measure Classic Qt worksheet pagination, without sending anything to a printer.

Run python -m tests.bench_qt_print_pagination --rows 5000 from the checkout.
Run each size and mode in a fresh process. The 50000-row case can use over 1 GiB.

Modes:
  pages    sheet.pages() in one call, as the Print dialog does before it opens (default).
  preview  the real Print preview dialog, until its last page is painted.
  pdf      a complete PDF through Qt's PDF output, with page text and pixel digests.

The html digest checks the source HTML. The pdf mode also hashes each page's text and pixels,
to compare two checkouts on the same machine with the same fonts.
"""

import argparse
from hashlib import sha256
import json
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np
import pandas as pd
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from analisi.data import Dataset
from analisi.i18n import set_language
from tests._benchmark_memory import current_rss_mib, peak_rss_mib
from trama_qt.models import WorksheetModel
from trama_qt.printing import table_sheet


def _sheet(rows):
    frame = pd.DataFrame(np.random.default_rng(815).standard_normal((rows, 6)), columns=list("ABCDEF"))
    model = WorksheetModel(Dataset(frame), None, read_only=True)
    return frame, table_sheet("Misure", model, worksheet=True)


def _html_digest(sheet, width):
    digest = sha256()
    for chunk in sheet.html_chunks(width):
        digest.update(chunk.encode("utf-8"))
    return digest.hexdigest()


class _Clock:
    """A 5 ms timer: its gaps show how long the event loop was blocked."""

    def __init__(self):
        self.ticks, self.peak = [], current_rss_mib()
        self.timer = QTimer()
        self.timer.setInterval(5)
        self.timer.timeout.connect(self._tick)

    def _tick(self):
        self.ticks.append(perf_counter())
        self.peak = max(self.peak, current_rss_mib())

    def start(self):
        self.start_time = perf_counter()
        self.timer.start()

    def report(self, end):
        self.timer.stop()
        times = [self.start_time, *self.ticks, end]
        return {"first_event_seconds": (self.ticks[0] if self.ticks else end) - self.start_time,
                "max_event_gap_seconds": max(b - a for a, b in zip(times, times[1:]))}


def measure_pages(app, rows):
    frame, sheet = _sheet(rows)
    app.processEvents()
    before = current_rss_mib()
    delivered = []
    QTimer.singleShot(0, lambda: delivered.append(perf_counter()))
    start = perf_counter()
    pages = sheet.pages(570, 780)
    elapsed = perf_counter() - start
    app.processEvents()
    if not delivered:
        raise RuntimeError("Qt did not deliver the queued timer")
    after = current_rss_mib()
    return {
        "rows": rows,
        "columns": len(frame.columns),
        "pages": len(pages),
        "pagination_seconds": elapsed,
        "first_event_seconds": delivered[0] - start,
        "rss_delta_mib": after - before,
        "html_sha256": _html_digest(sheet, 570),
    }


def _printer(path=None):
    from PySide6.QtPrintSupport import QPrinter

    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    if path is not None:
        printer.setOutputFileName(str(path))
    return printer


def measure_preview(app, rows):
    from trama_qt.printing import PrintPreview

    frame, sheet = _sheet(rows)
    app.processEvents()
    before = current_rss_mib()
    clock = _Clock()
    clock.start()
    printer = _printer()  # The preview widget does not own the printer: keep it alive.
    dialog = PrintPreview(None, printer, sheet, lambda *_args: False, lambda *_args: False)
    dialog.show()
    first_page = perf_counter() if dialog.preview.pageCount() else None
    # The candidate prepares between events; the base prepares everything while it is shown.
    while getattr(dialog, "_size", None) is not None or not dialog.preview.pageCount():
        app.processEvents()
        if first_page is None and dialog.preview.pageCount():
            first_page = perf_counter()
    pages = dialog.preview.pageCount()
    dialog.preview.setCurrentPage(pages)
    app.processEvents()
    end = perf_counter()
    result = {"rows": rows, "columns": len(frame.columns), "pages": pages,
              "first_page_seconds": first_page - clock.start_time,
              "last_page_seconds": end - clock.start_time,
              **clock.report(end),
              "rss_open_delta_mib": current_rss_mib() - before,
              "rss_peak_delta_mib": clock.peak - before}
    dialog.close()
    dialog.deleteLater()
    return result


def measure_pdf(app, rows):
    import pypdfium2 as pdfium
    from trama_qt.printing import print_pages

    frame, sheet = _sheet(rows)
    app.processEvents()
    before = current_rss_mib()
    with TemporaryDirectory(prefix="trama-bench-") as folder:
        path = f"{folder}/table.pdf"
        clock = _Clock()
        clock.start()
        print_pages(_printer(path), sheet)
        end = perf_counter()
        peak = max(clock.peak, current_rss_mib())
        texts, pixels = sha256(), sha256()
        with pdfium.PdfDocument(path) as document:
            pages = len(document)
            for page in document:
                text = page.get_textpage()
                texts.update("".join(text.get_text_bounded().split()).encode("utf-8"))
                text.close()
                bitmap = page.render(scale=1)
                pixels.update(bitmap.to_pil().tobytes())
                bitmap.close()
                page.close()
    return {"rows": rows, "columns": len(frame.columns), "pages": pages, "pdf_seconds": end - clock.start_time,
            **clock.report(end), "rss_peak_delta_mib": peak - before,
            "text_sha256": texts.hexdigest(), "pixel_sha256": pixels.hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--rows", type=int, default=5000)
    parser.add_argument("--mode", choices=("pages", "preview", "pdf"), default="pages")
    args = parser.parse_args()
    if args.rows < 1:
        parser.error("--rows must be positive")
    app = QApplication([])
    set_language("it")
    measure = {"pages": measure_pages, "preview": measure_preview, "pdf": measure_pdf}[args.mode]
    measure(app, 10)
    result = measure(app, args.rows)
    print(json.dumps({"mode": args.mode, "platform": app.platformName(), "system": sys.platform, **result,
                      "process_peak_rss_mib": peak_rss_mib()}))


if __name__ == "__main__":
    main()
