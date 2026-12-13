"""Measure Classic Qt worksheet pagination, without sending anything to a printer.

Run python -m tests.bench_qt_print_pagination --rows 5000 from the checkout.
Run each size in a fresh process. The 50000-row case can use over 1 GiB.
The digest checks source HTML, not the appearance of the final pages.
"""

import argparse
from hashlib import sha256
import json
import sys
from time import perf_counter

import numpy as np
import pandas as pd
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from analisi.data import Dataset
from analisi.i18n import set_language
from tests._benchmark_memory import current_rss_mib
from trama_qt.models import WorksheetModel
from trama_qt.printing import table_sheet


def measure(app, rows):
    frame = pd.DataFrame(np.random.default_rng(815).standard_normal((rows, 6)), columns=list("ABCDEF"))
    model = WorksheetModel(Dataset(frame), None, read_only=True)
    sheet = table_sheet("Misure", model, worksheet=True)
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

    # Build the digest separately so the measured time only includes pagination.
    digest = sha256()
    for chunk in sheet.html_chunks(570):
        digest.update(chunk.encode("utf-8"))
    return {
        "platform": app.platformName(),
        "system": sys.platform,
        "rows": rows,
        "columns": len(frame.columns),
        "pages": len(pages),
        "pagination_seconds": elapsed,
        "first_event_seconds": delivered[0] - start,
        "rss_delta_mib": after - before,
        "html_sha256": digest.hexdigest(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=5000)
    args = parser.parse_args()
    if args.rows < 1:
        parser.error("--rows must be positive")
    app = QApplication([])
    set_language("it")
    measure(app, 10)
    print(json.dumps(measure(app, args.rows)))


if __name__ == "__main__":
    main()
