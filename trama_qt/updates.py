"""A user-initiated check of the public release channel."""

import json
from pathlib import Path
import sys

from PySide6.QtCore import QTimer, QUrl, Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QPushButton, QVBoxLayout

from analisi._version import RELEASE_CHANNEL, VERSION_LABEL
from analisi.windows_release import INSTALLER_APP_ID, RELEASES_API, RELEASES_URL, newer_release
from . import theme
from .strings import qt


def is_installed():
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return False
    import winreg

    key_path = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{INSTALLER_APP_ID}_is1"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0,
                           winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
            install_dir, _kind = winreg.QueryValueEx(key, "InstallLocation")
        return Path(install_dir).resolve() == Path(sys.executable).resolve().parent
    except (OSError, ValueError):
        return False


class UpdatesDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle(qt("qt.check_updates"))
        self.setObjectName("updatesDialog")
        self.installed = is_installed()
        self.network = QNetworkAccessManager(self)
        self.reply = None
        self.timeout = QTimer(self)
        self.timeout.setSingleShot(True)
        self.timeout.timeout.connect(self.abort)
        self.release = None

        layout = QVBoxLayout(self)
        current = qt("qt.installed_edition" if self.installed else "qt.portable_edition")
        layout.addWidget(QLabel(qt("qt.current_version", version=VERSION_LABEL, edition=current)))
        self.message = QLabel()
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        self.message.setWordWrap(True)
        self.message.setObjectName("infoBanner")
        layout.addWidget(self.message)
        self.error = QLabel(qt("qt.update_check_failed"), objectName="errorBanner", wordWrap=True)
        self.error.hide()
        layout.addWidget(self.error)
        layout.addStretch()

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        self.notes = buttons.addButton(qt("qt.release_notes"), QDialogButtonBox.ButtonRole.ActionRole)
        self.notes.clicked.connect(self.open_notes)
        self.download = QPushButton(qt("qt.download_installer" if self.installed else "qt.download_portable"))
        buttons.addButton(self.download, QDialogButtonBox.ButtonRole.ActionRole)
        self.download.clicked.connect(self.open_download)
        self.retry = buttons.addButton(qt("qt.update_try_again"), QDialogButtonBox.ButtonRole.ActionRole)
        self.retry.clicked.connect(self.check)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        buttons.button(QDialogButtonBox.StandardButton.Close).setDefault(True)
        theme.fit_dialog(self, 530, 190)
        self.finished.connect(self.abort)
        self.check()

    def abort(self):
        if self.reply is not None:
            self.reply.abort()

    def check(self):
        self.release = None
        self.retry.hide()
        self.download.hide()
        self.error.hide()
        self.message.setText(qt("qt.update_checking"))
        self.message.show()
        request = QNetworkRequest(QUrl(RELEASES_API))
        request.setRawHeader(b"Accept", b"application/vnd.github+json")
        request.setRawHeader(b"User-Agent", b"Trama")
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                             QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
        self.reply = self.network.get(request)
        self.reply.downloadProgress.connect(self.check_size)
        self.reply.finished.connect(self.read_release)
        self.timeout.start(15_000)

    def check_size(self, received, total):
        if max(received, total) > 2 * 1024 * 1024:
            self.abort()

    def read_release(self):
        reply, self.reply = self.reply, None
        self.timeout.stop()
        reply.deleteLater()
        try:
            if (reply.error() != QNetworkReply.NetworkError.NoError
                    or reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute) != 200):
                raise ValueError("Could not retrieve releases")
            releases = json.loads(bytes(reply.readAll()))
            self.release = newer_release(releases, installed=self.installed, channel=RELEASE_CHANNEL)
        except (ValueError, UnicodeError):
            self.message.hide()
            self.error.setText(qt("qt.update_check_failed"))
            self.error.show()
            self.retry.show()
            return
        if self.release is None:
            self.message.setText(qt("qt.up_to_date"))
            return
        version = self.release.version + (" beta" if self.release.beta else "")
        self.message.setText(qt("qt.update_available", version=version))
        if self.release.download_url:
            self.download.show()
        else:
            self.message.setText(self.message.text() + "\n" + qt("qt.release_missing_package"))

    def open_notes(self):
        url = self.release.notes_url if self.release else RELEASES_URL
        self.open_url(url)

    def open_download(self):
        if self.release and self.release.download_url:
            self.open_url(self.release.download_url)

    def open_url(self, url):
        if not QDesktopServices.openUrl(QUrl(url)):
            self.error.setText(qt("qt.update_open_failed"))
            self.error.show()
