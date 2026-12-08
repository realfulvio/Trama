"""Check the release channel and apply Windows updates from Classica Qt."""

from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys
from tempfile import mkdtemp

from PySide6.QtCore import QTimer, QUrl, Qt
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QProgressBar, QVBoxLayout, QWidget

from analisi.i18n import active_language
from analisi._version import RELEASE_CHANNEL, VERSION_LABEL
from analisi.windows_release import (INSTALLER_APP_ID, RELEASES_API, RELEASES_URL, STABLE_RELEASE_API,
                                     newer_release, windows_asset_name)
from . import theme
from .strings import qt
from .windows_update import PreparePortable, launch_update


def can_update_in_app():
    return sys.platform == "win32" and getattr(sys, "frozen", False)


def is_installed():
    if not can_update_in_app():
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
        if (show_shortcuts := getattr(parent, "show_shortcuts", None)) is not None:
            QShortcut(QKeySequence("F1"), self, activated=show_shortcuts)
        self.installed = is_installed()
        self.channel = RELEASE_CHANNEL
        self.network = QNetworkAccessManager(self)
        self.reply = None
        self.timeout = QTimer(self)
        self.timeout.setSingleShot(True)
        self.timeout.timeout.connect(self.abort)
        self.release = None
        self.transfer = None
        self.archive_file = None
        self.download_dir = None
        self.staging = None
        self.destination = None
        self.prepare = None
        self.ready = False
        self.cancelling = False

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
        self.progress_row = QWidget()
        progress_layout = QHBoxLayout(self.progress_row)
        progress_layout.setContentsMargins(0, 0, 0, 0)
        self.progress = QProgressBar(accessibleName=qt("qt.update_progress"))
        self.progress.setRange(0, 100)
        self.progress.setTextVisible(False)
        progress_layout.addWidget(self.progress, 1)
        self.percent = QLabel(alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.percent.setMinimumWidth(self.percent.fontMetrics().horizontalAdvance("100%") + 4)
        self.progress.valueChanged.connect(self.show_percent)
        progress_layout.addWidget(self.percent)
        self.progress_row.hide()
        layout.addWidget(self.progress_row)
        layout.addStretch()

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        self.notes = buttons.addButton(qt("qt.release_notes"), QDialogButtonBox.ButtonRole.ActionRole)
        self.notes.clicked.connect(self.open_notes)
        edition = "qt.download_installer" if self.installed else "qt.download_portable"
        self.download = buttons.addButton(qt(edition), QDialogButtonBox.ButtonRole.ActionRole)
        self.download.clicked.connect(self.open_download)
        self.retry = buttons.addButton(qt("qt.update_try_again"), QDialogButtonBox.ButtonRole.ActionRole)
        self.retry.clicked.connect(self.check)
        self.install_button = buttons.addButton(qt("qt.update_in_app"), QDialogButtonBox.ButtonRole.AcceptRole)
        self.install_button.clicked.connect(self.download_or_apply)
        self.install_button.hide()
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.close_button = buttons.button(QDialogButtonBox.StandardButton.Close)
        self.close_button.setText(qt("qt.update_close"))
        self.close_button.setDefault(True)
        self.install_button.setAutoDefault(False)
        theme.fit_dialog(self, 530, 155)
        self.finished.connect(self.abort)
        self.check()

    def abort(self):
        if self.reply is not None:
            self.reply.abort()

    def check(self):
        self.release = None
        self.retry.hide()
        self.download.hide()
        self.install_button.hide()
        self.progress_row.hide()
        self.close_button.setDefault(True)
        self.error.hide()
        self.message.setText(qt("qt.update_checking"))
        self.message.show()
        request = QNetworkRequest(QUrl(STABLE_RELEASE_API if self.channel == "stable" else RELEASES_API))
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
            if self.channel == "stable":
                if not isinstance(releases, dict):
                    raise ValueError("Invalid stable release")
                releases = [releases]
            self.release = newer_release(releases, installed=self.installed, channel=self.channel)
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
            if can_update_in_app() and self.release.sha256:
                self.install_button.show()
                self.install_button.setDefault(True)
        else:
            self.message.setText(self.message.text() + "\n" + qt("qt.release_missing_package"))

    def download_or_apply(self):
        if self.ready:
            self.accept()
            return
        if self.transfer is not None or self.prepare is not None:
            return
        self.error.hide()
        try:
            if not self.installed:
                self.destination = Path(sys.executable).resolve().parent.parent / f"Trama-{self.release.version}"
                if self.destination.exists():
                    self.show_error("qt.update_destination_exists")
                    return
                self.staging = Path(mkdtemp(prefix=".trama-update-", dir=self.destination.parent))
            self.download_dir = Path(mkdtemp(prefix="TramaUpdate-"))
            self.package = self.download_dir / windows_asset_name(self.release.version, self.installed)
            self.archive_file = self.package.open("xb")
        except OSError:
            self.clean_up()
            self.show_error("qt.update_prepare_failed")
            return

        self.received = 0
        self.digest = sha256()
        self.transfer_failed = False
        self.message.setText(qt("qt.update_downloading", version=self.release.version))
        self.progress.setValue(0)
        self.progress_row.show()
        self.set_working(True)
        request = QNetworkRequest(QUrl(self.release.download_url))
        request.setRawHeader(b"User-Agent", b"Trama")
        request.setRawHeader(b"Accept-Encoding", b"identity")
        request.setTransferTimeout(30_000)
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                             QNetworkRequest.RedirectPolicy.UserVerifiedRedirectPolicy)
        self.transfer = self.network.get(request)
        self.transfer.setReadBufferSize(1024**2)
        self.transfer.redirected.connect(self.allow_redirect)
        self.transfer.readyRead.connect(self.read_package)
        self.transfer.finished.connect(self.finish_download)

    def allow_redirect(self, target):
        url = self.transfer.url().resolved(target)
        if (url.scheme() == "https" and url.host() in {
                "release-assets.githubusercontent.com", "objects.githubusercontent.com",
                "github-releases.githubusercontent.com"}
                and url.port(443) == 443 and not url.userInfo()):
            self.transfer.redirectAllowed.emit()
        else:
            self.transfer.abort()

    def read_package(self):
        reply = self.transfer
        if reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute) != 200:
            reply.readAll()
            return
        try:
            while reply.bytesAvailable():
                block = bytes(reply.read(1024**2))
                if not block:
                    break
                self.received += len(block)
                if self.received > self.release.size:
                    raise ValueError("Unexpected package size")
                self.archive_file.write(block)
                self.digest.update(block)
                self.progress.setValue(self.received * 100 // self.release.size)
        except (OSError, ValueError):
            self.transfer_failed = True
            if not reply.isFinished():
                reply.abort()

    def finish_download(self):
        if not self.cancelling:
            self.read_package()
        reply, self.transfer = self.transfer, None
        reply.deleteLater()
        try:
            self.archive_file.close()
        except OSError:
            self.transfer_failed = True
        self.archive_file = None
        if self.cancelling:
            self.reject()
            return
        if (self.transfer_failed or reply.error() != QNetworkReply.NetworkError.NoError
                or reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute) != 200
                or self.received != self.release.size or self.digest.hexdigest() != self.release.sha256):
            self.update_failed("qt.update_download_failed")
            return
        if self.installed:
            self.package_ready()
            return
        self.message.setText(qt("qt.update_extracting"))
        self.progress.setValue(0)
        self.prepare = PreparePortable(self.package, self.staging, self)
        self.prepare.progress.connect(self.progress.setValue)
        self.prepare.finished.connect(self.finish_prepare)
        self.prepare.start()

    def finish_prepare(self):
        worker, self.prepare = self.prepare, None
        worker.deleteLater()
        if self.cancelling:
            self.reject()
        elif worker.ready:
            self.remove_download()
            self.package_ready()
        else:
            self.update_failed("qt.update_prepare_failed")

    def package_ready(self):
        self.ready = True
        self.set_working(False)
        self.progress.setValue(100)
        message = qt("qt.update_ready")
        if not self.installed:
            message += "\n" + qt("qt.update_portable_destination", path=self.destination)
        self.message.setText(message)
        self.install_button.setText(qt("qt.update_apply"))
        self.install_button.setFocus()

    def set_working(self, working):
        self.install_button.setEnabled(not working)
        self.download.setEnabled(not working)
        self.notes.setEnabled(not working)
        self.close_button.setText(qt("qt.update_cancel" if working else "qt.update_close"))
        self.close_button.setDefault(working)
        self.install_button.setDefault(not working)

    def show_percent(self, value):
        self.percent.setText(f"{value}%")

    def update_failed(self, key):
        self.clean_up()
        self.set_working(False)
        self.progress_row.hide()
        self.message.setText(qt("qt.update_available", version=self.release.version))
        self.show_error(key)

    def show_error(self, key):
        self.error.setText(qt(key))
        self.error.show()

    def remove_download(self):
        if self.download_dir is not None:
            shutil.rmtree(self.download_dir, ignore_errors=True)
            self.download_dir = None

    def clean_up(self):
        self.remove_download()
        if self.staging is not None:
            shutil.rmtree(self.staging, ignore_errors=True)
            self.staging = None

    def reject(self):
        self.cancelling = True
        if self.transfer is not None:
            self.transfer.abort()
            return
        if self.prepare is not None:
            self.prepare.requestInterruption()
            return
        self.clean_up()
        super().reject()

    def apply_update(self):
        options = dict(italian=active_language() == "it", error_message=qt("qt.update_launch_failed"))
        if self.installed:
            launch_update(Path(sys.executable).resolve(), installer=self.package, **options)
            self.download_dir = None  # The installer launcher now owns the download.
            return
        if self.destination.exists():
            raise FileExistsError(self.destination)
        bundle = self.staging / "Trama"
        bundle.rename(self.destination)
        try:
            launch_update(self.destination / "Trama.exe", **options)
        except OSError:
            self.destination.rename(bundle)
            raise
        self.clean_up()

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
