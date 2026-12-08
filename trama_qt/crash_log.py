"""Keep a local traceback when the Windows windowed executable has no console."""

from datetime import datetime
import faulthandler
from pathlib import Path
import sys
import threading
import traceback

LOG_NAME = "trama-errors.log"
MAX_BYTES = 1_000_000
_stream = None


def install(folder, version, *, notify=None):
    global _stream
    if _stream is not None:
        return Path(_stream.name)
    path = Path(folder) / LOG_NAME
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and path.stat().st_size >= MAX_BYTES:
            try:
                path.replace(path.with_suffix(".log.1"))
            except OSError:
                pass  # Another Trama process may still be writing to the file.
        stream = path.open("a", encoding="utf-8", buffering=1, errors="backslashreplace")
    except OSError:
        return None
    try:
        stream.write(f"\n=== Trama {version} · {datetime.now().isoformat(timespec='seconds')} ===\n")
        faulthandler.enable(file=stream, all_threads=True)
    except (OSError, RuntimeError):
        stream.close()
        return None
    _stream = stream  # faulthandler keeps the file descriptor, so keep the file open.
    original = sys.excepthook
    original_thread = threading.excepthook

    def record(exc_type, exc, tb, thread_name=None):
        try:
            if thread_name is not None:
                stream.write(f"Thread {thread_name}\n")
            traceback.print_exception(exc_type, exc, tb, file=stream)
        except (OSError, ValueError):
            pass

    def excepthook(exc_type, exc, tb):
        if not issubclass(exc_type, KeyboardInterrupt):
            record(exc_type, exc, tb)
        if sys.stderr is not None:
            original(exc_type, exc, tb)
        if notify is not None and not issubclass(exc_type, (KeyboardInterrupt, SystemExit)):
            try:
                notify(path)
            except Exception:
                record(*sys.exc_info())

    def thread_hook(args):
        if args.exc_type is not SystemExit:
            record(args.exc_type, args.exc_value, args.exc_traceback, getattr(args.thread, "name", None))
        if sys.stderr is not None:
            original_thread(args)

    sys.excepthook = excepthook
    threading.excepthook = thread_hook
    return path


def notify_window(path):
    from PySide6.QtCore import QThread, Qt
    from PySide6.QtWidgets import QApplication, QMessageBox

    from analisi.i18n import tr

    app = QApplication.instance()
    if app is None or QThread.currentThread() != app.thread():
        return
    parent = app.activeWindow()
    if parent is None or isinstance(parent, QMessageBox):
        return
    message = QMessageBox(QMessageBox.Icon.Warning, "Trama", tr("crash.unexpected", path=path),
                          QMessageBox.StandardButton.Ok, parent)
    message.setTextFormat(Qt.TextFormat.PlainText)
    message.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    message.open()
