"""Verify the clipboard before clearing a grid selection."""
from PySide6.QtCore import QThread
from PySide6.QtGui import QGuiApplication


def write_cell_text(text: str) -> bool:
    clipboard = QGuiApplication.clipboard()
    windows = QGuiApplication.platformName() == "windows"
    expected = text.replace("\r\n", "\n")
    # Give a clipboard manager time to release the clipboard, even when Qt skips its own wait.
    for attempt in range(2 if windows else 1):
        if attempt:
            QThread.msleep(200)
        clipboard.setText(text)
        if windows and not clipboard.ownsClipboard():
            continue
        if clipboard.text().replace("\r\n", "\n") == expected:
            return True
    return False
