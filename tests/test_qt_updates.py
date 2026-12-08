from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from dataclasses import replace
from tempfile import TemporaryDirectory
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch
from zipfile import ZipFile

from analisi._version import VERSION
from analisi.windows_release import RELEASES_URL, newer_release, windows_asset_name

try:
    from PySide6.QtWidgets import QApplication
except ImportError:
    QApplication = None


def release(version, *, beta=True, draft=False, setup=True):
    assets = []
    for installed in (False, True) if setup else (False,):
        name = windows_asset_name(version, installed)
        assets.append({"name": name, "state": "uploaded",
                       "browser_download_url": f"{RELEASES_URL}/download/v{version}/{name}"})
    return {"tag_name": f"v{version}", "draft": draft, "prerelease": beta, "assets": assets}


class ReleaseSelectionTests(unittest.TestCase):
    def test_in_app_requires_size_and_sha256_from_the_selected_asset(self):
        candidate = release("0.124.0")
        candidate["assets"][0].update(size=500, digest="sha256:" + "A" * 64)
        candidate["assets"][1].update(size=900, digest="sha256:" + "B" * 64)
        for installed, size, digest in ((False, 500, "a"), (True, 900, "b")):
            update = newer_release([candidate], installed=installed, current="0.123.0", channel="beta")
            self.assertEqual(update.size, size)
            self.assertEqual(update.sha256, digest * 64)
        for size, digest in ((True, "sha256:" + "a" * 64), (900, "md5:" + "a" * 32),
                             (900, "sha256:" + "x" * 64), (0, "sha256:" + "a" * 64)):
            candidate["assets"][1].update(size=size, digest=digest)
            update = newer_release([candidate], installed=True, current="0.123.0", channel="beta")
            self.assertIsNotNone(update.download_url)
            self.assertIsNone(update.sha256)
            self.assertIsNone(update.size)

    def test_numeric_version_order_and_correct_package(self):
        releases = [release("0.120.10"), release("0.120.2"), release("0.121.0", draft=True)]
        for installed in (False, True):
            update = newer_release(releases, installed=installed, current="0.120.1", channel="beta")
            self.assertEqual(update.version, "0.120.10")
            self.assertTrue(update.download_url.endswith(windows_asset_name(update.version, installed)))

    def test_stable_channel_and_no_downgrades(self):
        releases = [release("0.120.1", beta=False), release("0.121.0")]
        update = newer_release(releases, installed=False, current="0.120.0", channel="stable")
        self.assertEqual(update.version, "0.120.1")
        self.assertIsNone(newer_release(releases, installed=True, current="0.121.0"))

    def test_missing_or_unexpected_package_still_gives_release_notes(self):
        newest = release("0.123.0", beta=False, setup=False)
        self.assertIsNone(newer_release([newest], installed=True, current="0.122.0").download_url)
        newest["assets"][0]["browser_download_url"] = "https://example.com/untrusted.zip"
        update = newer_release([newest], installed=False, current="0.122.0")
        self.assertIsNone(update.download_url)
        self.assertEqual(update.notes_url, f"{RELEASES_URL}/tag/v0.123.0")


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class UpdatesDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["trama-updates", "-platform", "offscreen"])
        from trama_qt import updates
        cls.updates = updates

    def setUp(self):
        class ReleaseHandler(BaseHTTPRequestHandler):
            def do_GET(handler):
                handler.server.requests.append(handler.path)
                if handler.path == "/package":
                    package = handler.server.package
                    handler.send_response(200)
                    handler.send_header("Content-Length", str(len(package)))
                    handler.end_headers()
                    try:
                        midpoint = len(package) // 2
                        handler.wfile.write(package[:midpoint])
                        handler.server.resume.wait(timeout=5)
                        handler.wfile.write(package[midpoint:])
                    except (BrokenPipeError, ConnectionResetError):
                        pass
                    return
                handler.send_response(handler.server.status)
                handler.end_headers()
                handler.wfile.write(handler.server.stable_data if handler.path == "/latest" else handler.server.data)

            def log_message(self, *_args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), ReleaseHandler)
        server.status = 200
        server.data = b"[]"
        server.stable_data = b"{}"
        server.requests = []
        server.resume = threading.Event()
        server.resume.set()
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.addCleanup(server.resume.set)
        self.server = server
        endpoint = patch.object(self.updates, "RELEASES_API", f"http://127.0.0.1:{server.server_port}/releases")
        endpoint.start()
        self.addCleanup(endpoint.stop)
        channel = patch.object(self.updates, "RELEASE_CHANNEL", "beta")
        channel.start()
        self.addCleanup(channel.stop)

    def wait(self, dialog):
        self.wait_for(lambda: dialog.reply is None)

    def test_f1_opens_shortcuts_from_the_modal_dialog(self):
        from PySide6.QtCore import QTimer, Qt
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QWidget

        calls = []

        class Parent(QWidget):
            def show_shortcuts(self):
                calls.append(True)

        parent = Parent()
        parent.show()
        self.addCleanup(parent.close)
        dialog = self.updates.UpdatesDialog(parent)

        def press_f1():
            dialog.activateWindow()
            dialog.close_button.setFocus()
            self.app.processEvents()
            QTest.keyClick(dialog.close_button, Qt.Key.Key_F1)
            dialog.reject()

        QTimer.singleShot(0, press_f1)
        dialog.exec()
        self.assertEqual(calls, [True])

    def wait_for(self, condition):
        deadline = time.monotonic() + 5
        while not condition() and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.01)
        self.assertTrue(condition())

    def show(self, installed=False):
        with patch.object(self.updates, "is_installed", return_value=installed):
            dialog = self.updates.UpdatesDialog(None)
        dialog.show()
        self.addCleanup(dialog.close)
        self.wait(dialog)
        return dialog

    def downloadable(self, data, *, installed, expected=None):
        self.server.package = data
        major, minor, _ = map(int, VERSION.split("."))
        version = f"{major}.{minor + 1}.0"
        candidate = release(version, beta=False)
        checksum = sha256(data if expected is None else expected).hexdigest()
        candidate["assets"][int(installed)].update(size=len(data), digest=f"sha256:{checksum}")
        self.server.data = json.dumps([candidate]).encode()
        with patch.object(self.updates, "can_update_in_app", return_value=True):
            dialog = self.show(installed=installed)
        self.assertTrue(dialog.install_button.isVisible())
        dialog.release = replace(dialog.release, download_url=f"http://127.0.0.1:{self.server.server_port}/package")
        return dialog

    def test_installer_progress_then_explicit_apply(self):
        dialog = self.downloadable(b"installer" * 2048, installed=True)
        self.server.resume.clear()
        dialog.install_button.click()
        self.wait_for(lambda: dialog.progress.value() == 50)
        self.assertEqual(dialog.percent.text(), "50%")
        self.assertFalse(dialog.progress.isTextVisible())
        self.assertFalse(dialog.install_button.isEnabled())
        self.server.resume.set()
        self.wait_for(lambda: dialog.ready)
        self.assertEqual(dialog.progress.value(), 100)
        self.assertEqual(dialog.package.read_bytes(), self.server.package)
        with patch.object(self.updates, "launch_update") as launch:
            dialog.install_button.click()
            launch.assert_not_called()
            dialog.apply_update()
            self.assertEqual(launch.call_args.kwargs["installer"], dialog.package)
        self.addCleanup(dialog.package.parent.rmdir)
        dialog.package.unlink()

    def test_checksum_failure_removes_download_and_retry_works(self):
        dialog = self.downloadable(b"corrupted", installed=True, expected=b"installer")
        dialog.install_button.click()
        failed_dir = dialog.download_dir
        self.wait_for(lambda: dialog.transfer is None)
        self.assertFalse(dialog.ready)
        self.assertFalse(failed_dir.exists())
        self.assertTrue(dialog.error.isVisible())
        self.server.package = b"installer"
        dialog.install_button.click()
        self.wait_for(lambda: dialog.ready)
        self.assertFalse(dialog.error.isVisible())

    def test_cancel_during_download_discards_partial_file(self):
        dialog = self.downloadable(b"installer" * 2048, installed=True)
        self.server.resume.clear()
        dialog.install_button.click()
        self.wait_for(lambda: dialog.progress.value() == 50)
        failed_dir = dialog.download_dir
        dialog.close_button.click()
        self.server.resume.set()
        self.assertFalse(dialog.isVisible())
        self.assertFalse(dialog.ready)
        self.assertFalse(failed_dir.exists())

    def test_portable_opens_new_folder_without_touching_the_previous_one(self):
        data = BytesIO()
        with ZipFile(data, "w") as archive:
            archive.writestr("Trama/Trama.exe", b"new")
            archive.writestr("Trama/_internal/module.dll", b"runtime")
        dialog = self.downloadable(data.getvalue(), installed=False)
        with TemporaryDirectory() as folder:
            current = Path(folder) / "Portable" / "Trama.exe"
            current.parent.mkdir()
            current.write_bytes(b"old")
            project = current.with_name("Project.alab")
            project.write_bytes(b"saved project")
            with patch.object(self.updates.sys, "executable", str(current)):
                dialog.install_button.click()
                self.wait_for(lambda: dialog.ready)
                self.assertFalse(dialog.destination.exists())
                with patch.object(self.updates, "launch_update") as launch:
                    dialog.apply_update()
                    launched = launch.call_args.args[0]
            self.assertEqual(launched, dialog.destination / "Trama.exe")
            self.assertEqual(launched.read_bytes(), b"new")
            self.assertEqual(current.read_bytes(), b"old")
            self.assertEqual(project.read_bytes(), b"saved project")

    def test_portable_rejects_archive_entries_outside_the_bundle(self):
        data = BytesIO()
        with ZipFile(data, "w") as archive:
            archive.writestr("Trama/Trama.exe", b"new")
            archive.writestr("Trama/_internal/module.dll", b"runtime")
            archive.writestr("Trama/../../Trama.exe", b"unsafe")
        dialog = self.downloadable(data.getvalue(), installed=False)
        with TemporaryDirectory() as folder:
            current = Path(folder) / "Portable" / "Trama.exe"
            with patch.object(self.updates.sys, "executable", str(current)):
                dialog.install_button.click()
            staging = dialog.staging
            self.wait_for(lambda: dialog.error.isVisible())
            self.assertFalse(dialog.ready)
            self.assertFalse(staging.exists())
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_restart_respects_cancel_and_saves_before_launch(self):
        from PySide6.QtWidgets import QMessageBox
        from trama_qt.window import MainWindow

        window = MainWindow()
        self.addCleanup(window.deleteLater)
        window.project.dirty = True
        events = []
        window._pending_update = lambda: events.append("launch")
        with patch.object(window, "_ask_save", return_value=QMessageBox.StandardButton.Cancel):
            self.assertFalse(window.close())
        self.assertEqual(events, [])
        self.assertTrue(window.project.dirty)
        with patch.object(window, "_ask_save", return_value=QMessageBox.StandardButton.Save), \
                patch.object(window, "save", side_effect=lambda: events.append("save") or True):
            self.assertTrue(window.close())
        self.assertEqual(events, ["save", "launch"])

    def test_installed_download_and_notes_from_menu_actions(self):
        major, minor, patch_number = VERSION.split(".")
        version = f"{major}.{int(minor) + 1}.{patch_number}"
        self.server.data = json.dumps([release(version, beta=False)]).encode()
        dialog = self.show(installed=True)
        self.assertTrue(dialog.download.isVisible())
        self.assertIn(version, dialog.message.text())
        with patch.object(self.updates.QDesktopServices, "openUrl", return_value=True) as open_url:
            dialog.download.click()
            self.assertTrue(open_url.call_args.args[0].toString().endswith(windows_asset_name(version, True)))
            dialog.notes.click()
            self.assertEqual(open_url.call_args.args[0].toString(), f"{RELEASES_URL}/tag/v{version}")

    def test_stable_dialog_ignores_a_newer_beta(self):
        major, minor, _ = map(int, VERSION.split("."))
        version = f"{major}.{minor + 1}.0"
        betas = [release(f"{major}.{number}.0") for number in range(minor + 30, minor + 10, -1)]
        self.server.data = json.dumps(betas).encode()
        self.server.stable_data = json.dumps(release(version, beta=False)).encode()
        with patch.object(self.updates, "RELEASE_CHANNEL", "stable"), \
                patch.object(self.updates, "STABLE_RELEASE_API", f"http://127.0.0.1:{self.server.server_port}/latest"):
            dialog = self.show()
        self.assertEqual(self.server.requests, ["/latest"])
        self.assertEqual(dialog.release.version, version)
        self.assertFalse(dialog.release.beta)
        self.assertTrue(dialog.download.isVisible())

    def test_failed_browser_launch_does_not_replace_a_later_network_error(self):
        major, minor, _ = map(int, VERSION.split("."))
        self.server.data = json.dumps([release(f"{major}.{minor + 1}.0", beta=False)]).encode()
        dialog = self.show()
        with patch.object(self.updates.QDesktopServices, "openUrl", return_value=False):
            dialog.download.click()
        self.assertEqual(dialog.error.text(), self.updates.qt("qt.update_open_failed"))

        self.server.status = 503
        dialog.check()
        self.wait(dialog)
        self.assertTrue(dialog.error.isVisible())
        self.assertEqual(dialog.error.text(), self.updates.qt("qt.update_check_failed"))

    def test_error_can_retry_and_no_update_shows_latest(self):
        self.server.status = 503
        dialog = self.show()
        self.assertTrue(dialog.error.isVisible())
        self.assertFalse(dialog.download.isVisible())
        self.server.status = 200
        self.server.data = json.dumps([release(VERSION)]).encode()
        dialog.retry.click()
        self.wait(dialog)
        self.assertFalse(dialog.error.isVisible())
        self.assertEqual(dialog.message.text(), self.updates.qt("qt.up_to_date"))
