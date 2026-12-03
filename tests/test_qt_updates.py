import json
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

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
                handler.send_response(handler.server.status)
                handler.end_headers()
                handler.wfile.write(handler.server.data)

            def log_message(self, *_args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), ReleaseHandler)
        server.status = 200
        server.data = b"[]"
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.server = server
        endpoint = patch.object(self.updates, "RELEASES_API", f"http://127.0.0.1:{server.server_port}/releases")
        endpoint.start()
        self.addCleanup(endpoint.stop)

    def wait(self, dialog):
        deadline = time.monotonic() + 5
        while dialog.reply is not None and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.01)
        self.assertIsNone(dialog.reply)

    def show(self, installed=False):
        with patch.object(self.updates, "is_installed", return_value=installed):
            dialog = self.updates.UpdatesDialog(None)
        dialog.show()
        self.addCleanup(dialog.close)
        self.wait(dialog)
        return dialog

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
        self.server.data = json.dumps([release(f"{major}.{minor + 2}.0"), release(version, beta=False)]).encode()
        with patch.object(self.updates, "RELEASE_CHANNEL", "stable"):
            dialog = self.show()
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
