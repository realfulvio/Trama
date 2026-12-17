"""Saving never replaces a file that changed after Trama looked at it, and a window close that waited for a
calculation leaves nothing queued behind it.

Offscreen like ``test_qt_projects``; temporary folders and profile. The other program that writes a file while
Trama serialises is simulated inside ``_document_pieces``, after the project bytes are written and before the
temporary file replaces the destination. The two projects are the synthetic A and B of the 0.159 package: the
same sheet, names and identifiers, lot A or B, a missing third value and a last value that must keep every bit.
"""
from concurrent.futures import Future
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

try:
    from PySide6.QtCore import QEvent
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QMessageBox
except ImportError:  # PySide6 missing, or libEGL/libGL missing on a headless machine.
    QApplication = None

from analisi import data as data_module
from analisi.data import load_project
from analisi.i18n import active_language, set_language

LOT = ('{"version":2,"tables":[{"title":"Misure","columns":["ID","Segnale","Lotto"],'
       '"kinds":["text","numeric","text"],"rows":[["0001",1.25,"%s"],["0002",2.5,"%s"],["0003",null,"%s"],'
       '["0004",1.2345678901234567,"%s"]],"formulas":[],"analyses":[],"excluded":[],'
       '"table_format":"multivariable","graph_styles":{}}],"layouts":[]}')


def lot_bytes(lot):
    return (LOT % ((lot,) * 4)).encode("utf-8")


@unittest.skipIf(QApplication is None, "PySide6 is not available")
class SaveGuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["trama-qt-save-guards", "-platform", "offscreen"])
        from trama_qt import theme
        theme.load_fonts()
        theme.apply(cls.app)

    def setUp(self):
        from trama_qt.window import MainWindow
        language = active_language()
        set_language("en")
        self.addCleanup(set_language, language)
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        profile = self.enterContext(tempfile.TemporaryDirectory(prefix="trama-save-guards-prefs-"))
        self.enterContext(mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": profile, "APPDATA": profile}))
        self.a, self.b = self.folder / "A.alab", self.folder / "B.alab"
        self.a.write_bytes(lot_bytes("A"))
        self.b.write_bytes(lot_bytes("B"))
        self.window = MainWindow()
        self.window.resize(1024, 700)
        self.errors = []
        self.window.error = lambda error: self.errors.append(str(error))
        self.window.show()
        self.addCleanup(self._close)
        self.app.processEvents()

    def _close(self):
        window = self.window
        for session in window.sessions:
            session.project.dirty = False
        window._close_pending = False
        window._deferred.clear()
        window._queued.clear()
        if window.job is not None:
            window.job = None
            window.timer.stop()
        with mock.patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Discard):
            window.close()
        window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    # -- helpers ---------------------------------------------------------------------------------------------
    def wait(self, timeout=30):
        end = time.monotonic() + timeout
        while self.window.job is not None and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.02)
        self.app.processEvents()
        self.assertIsNone(self.window.job, "calculation still running")

    def open_and_edit(self, path, text="17.125"):
        self.window.open_path(path)
        self.wait()
        self.assertTrue(self.window.edit_cell("Misure", 1, 1, text))
        self.wait()
        return self.window.project

    def value(self, path, row=1):
        return load_project(path)["Misure"].raw.iat[row, 1]

    def written_meanwhile(self, target, content):
        """Another program writes ``target`` once the project bytes are serialised, before they replace it."""
        pieces = data_module._document_pieces

        def serialise_then_revise(document, *args, **options):
            yield from pieces(document, *args, **options)
            target.write_bytes(content)

        return mock.patch("analisi.data._document_pieces", side_effect=serialise_then_revise)

    def save_dialog(self, target):
        return mock.patch("trama_qt.window.QFileDialog.getSaveFileName", return_value=(str(target), ""))

    def busy(self):
        """The window state of a calculation still running, without the engine."""
        future = Future()
        control = mock.Mock()
        control.cancel = threading.Event()
        control.progress.return_value = (0, 0)
        control.note.return_value = ""
        self.window._start(future, control, lambda _future, _cancelled: None, "Calculating…")
        return future, control

    # -- a destination that changes while Trama saves ------------------------------------------------------
    def test_read_only_file_is_not_replaced_by_save_or_save_copy(self):
        project = self.open_and_edit(self.a)
        for target in (self.a, self.b):
            original = target.read_bytes()
            mode = target.stat().st_mode
            target.chmod(0o444)
            try:
                with self.save_dialog(target):
                    self.assertFalse(self.window.save(as_copy=target == self.b))
                self.assertEqual(target.read_bytes(), original)
                self.assertIn("read-only", self.errors[-1])
                self.assertIn(target.name, self.errors[-1])
                self.assertTrue(project.dirty)
            finally:
                target.chmod(mode)
        self.assertTrue(self.window.save())

    @unittest.skipUnless(os.name == "posix" and os.geteuid() != 0, "needs ordinary POSIX permissions")
    def test_read_only_folder_names_the_destination_not_the_temporary_file(self):
        project = self.open_and_edit(self.a)
        folder = self.folder / "archive"
        folder.mkdir()
        target = folder / "draft.alab"
        folder.chmod(0o555)
        try:
            for language, phrase in [("en", "folder"), ("it", "cartella")]:
                set_language(language)
                with self.save_dialog(target):
                    self.assertFalse(self.window.save(as_new=True))
                self.assertIn(phrase, self.errors[-1])
                self.assertIn(folder.name, self.errors[-1])
                self.assertIn(target.name, self.errors[-1])
                self.assertNotIn("tmp", self.errors[-1])
                self.assertTrue(project.dirty)
                self.assertFalse(target.exists())
        finally:
            folder.chmod(0o755)
        self.assertTrue(self.window.save())

    def test_first_save_as_onto_a_confirmed_file_changed_meanwhile_keeps_that_file(self):
        window = self.window
        window.new_table()
        title = next(iter(window.project.tables))
        self.assertTrue(window.edit_cell(title, 0, 0, "17.125"))
        self.wait()
        project = window.project
        target = self.folder / "existing.alab"
        target.write_bytes(lot_bytes("B"))  # The file the user agreed to replace in the dialog...
        revised = lot_bytes("Z")  # ...and what another program writes there meanwhile.
        with self.save_dialog(target), self.written_meanwhile(target, revised):
            self.assertFalse(window.save(as_new=True))
        self.assertEqual(target.read_bytes(), revised)
        self.assertIsNone(project.path)
        self.assertTrue(project.dirty)
        self.assertIn("changed on disk", self.errors[-1])
        self.assertEqual(sorted(path.name for path in self.folder.iterdir()), ["A.alab", "B.alab", "existing.alab"])
        other = self.folder / "other.alab"  # The work is still there and can go to another file.
        with self.save_dialog(other):
            self.assertTrue(window.save(as_new=True))
        self.assertEqual(load_project(other)[title].raw.iat[0, 0], 17.125)
        self.assertFalse(project.dirty)

    def test_save_as_of_an_open_project_onto_a_file_changed_meanwhile(self):
        project = self.open_and_edit(self.a)
        target = self.folder / "existing.alab"
        target.write_bytes(lot_bytes("B"))
        revised = lot_bytes("Z")
        with self.save_dialog(target), self.written_meanwhile(target, revised):
            self.assertFalse(self.window.save(as_new=True))
        self.assertEqual(target.read_bytes(), revised)
        self.assertEqual(project.path, self.a)
        self.assertTrue(project.dirty)
        self.assertEqual(self.a.read_bytes(), lot_bytes("A"))

    def test_save_copy_onto_a_file_changed_meanwhile(self):
        project = self.open_and_edit(self.a)
        target = self.folder / "existing.alab"
        target.write_bytes(lot_bytes("B"))
        revised = lot_bytes("Z")
        with self.save_dialog(target), self.written_meanwhile(target, revised):
            self.assertFalse(self.window.save(as_copy=True))
        self.assertEqual(target.read_bytes(), revised)
        self.assertTrue(project.dirty)
        self.assertEqual(self.a.read_bytes(), lot_bytes("A"))

    def test_save_as_to_a_new_name_that_another_program_creates_meanwhile(self):
        project = self.open_and_edit(self.a)
        target = self.folder / "new.alab"
        revised = lot_bytes("Z")
        with self.save_dialog(target), self.written_meanwhile(target, revised):
            self.assertFalse(self.window.save(as_new=True))
        self.assertEqual(target.read_bytes(), revised)
        self.assertEqual(project.path, self.a)
        self.assertTrue(project.dirty)

    def test_same_size_and_time_revision_of_the_destination_is_seen(self):
        project = self.open_and_edit(self.a)
        target = self.folder / "existing.alab"
        target.write_bytes(lot_bytes("B"))
        before = target.stat()
        revised = lot_bytes("Z")
        self.assertEqual(len(revised), before.st_size)
        pieces = data_module._document_pieces

        def serialise_then_revise(document, *args, **options):
            yield from pieces(document, *args, **options)
            target.write_bytes(revised)
            os.utime(target, ns=(before.st_atime_ns, before.st_mtime_ns))

        with self.save_dialog(target), mock.patch("analisi.data._document_pieces", side_effect=serialise_then_revise):
            self.assertFalse(self.window.save(as_new=True))
        self.assertEqual(target.read_bytes(), revised)
        self.assertTrue(project.dirty)

    def test_save_as_onto_an_unchanged_confirmed_file_still_replaces_it(self):
        project = self.open_and_edit(self.a)
        target = self.folder / "existing.alab"
        target.write_bytes(lot_bytes("B"))
        with self.save_dialog(target):
            self.assertTrue(self.window.save(as_new=True))
        self.assertEqual(self.errors, [])
        raw = load_project(target)["Misure"].raw
        self.assertEqual(raw["Lotto"].tolist(), ["A"] * 4)
        self.assertEqual(float(raw.iat[1, 1]).hex(), (17.125).hex())
        self.assertEqual(float(raw.iat[3, 1]).hex(), (1.2345678901234567).hex())
        self.assertEqual(project.path, target)
        self.assertFalse(project.dirty)
        self.assertEqual(self.a.read_bytes(), lot_bytes("A"))

    # -- a project opened through a link -------------------------------------------------------------------
    @unittest.skipIf(sys.platform.startswith("win"), "file links need extra rights on Windows")
    def test_save_through_a_link_updates_the_linked_file_and_keeps_the_link(self):
        link = self.folder / "link.alab"
        link.symlink_to(self.a)
        project = self.open_and_edit(link)
        self.assertTrue(self.window.save())
        self.assertTrue(link.is_symlink())
        self.assertEqual(float(self.value(self.a)).hex(), (17.125).hex())
        self.assertFalse(project.dirty)
        self.assertEqual(self.errors, [])
        self.assertTrue(self.window.edit_cell("Misure", 1, 1, "18.5"))  # A second save still checks the file.
        self.wait()
        self.assertTrue(self.window.save())
        self.assertEqual(float(self.value(link)), 18.5)
        self.assertEqual(sorted(path.name for path in self.folder.iterdir()), ["A.alab", "B.alab", "link.alab"])

    @unittest.skipIf(os.name == "nt", "Creating file links needs extra rights on Windows")
    def test_removed_link_during_save_cannot_hide_a_concurrent_write(self):
        link = self.folder / "link.alab"
        link.symlink_to(self.a)
        project = self.open_and_edit(link)
        pieces = data_module._document_pieces

        def edit_and_unlink(*args, **kwargs):
            yield from pieces(*args, **kwargs)
            link.unlink()
            self.a.write_bytes(lot_bytes("Z"))

        with mock.patch("analisi.data._document_pieces", side_effect=edit_and_unlink):
            self.assertFalse(self.window.save())
        self.assertEqual(self.a.read_bytes(), lot_bytes("Z"))
        self.assertTrue(project.dirty)

    # -- a window close that waited for a calculation -----------------------------------------------------
    def test_cancelled_close_after_a_calculation_leaves_no_save_or_open_for_later(self):
        window = self.window
        project = self.open_and_edit(self.a)
        future, control = self.busy()
        window.open_path(self.b)  # Dropped during the calculation: waits for it.
        self.assertTrue(window._queued)

        def save_after_edit():  # What Save leaves when the edit it stored started a recalculation.
            if window.project is project:
                window.save()

        window._deferred.append(save_after_edit)
        window.close()  # Stops the calculation first and asks once it has ended.
        self.assertTrue(control.cancel.is_set())
        future.set_result(None)
        with mock.patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Cancel) as asked:
            self.wait()
            QTest.qWait(20)
            self.app.processEvents()
        self.assertEqual(asked.call_count, 1)
        self.assertTrue(window.isVisible())
        self.assertEqual(window._deferred, [])
        self.assertEqual(window._queued, [])
        self.assertEqual(self.a.read_bytes(), lot_bytes("A"))  # The user said Cancel when asked about A.
        self.assertTrue(project.dirty)
        self.assertEqual(float(project.tables["Misure"].raw.iat[1, 1]), 17.125)
        opened = window.sessions.find(self.b)  # The dropped file opened right after the cancelled close.
        self.assertIsNotNone(opened)
        later, _control = self.busy()  # An unrelated calculation later on...
        later.set_result(None)
        self.wait()
        self.assertEqual(self.a.read_bytes(), lot_bytes("A"))  # ...saves nothing behind the user's back.
        self.assertEqual(len(window.sessions), 2)
        self.assertEqual(self.errors, [])

    def test_close_after_a_calculation_still_closes_when_confirmed(self):
        window = self.window
        project = self.open_and_edit(self.a)
        future, _control = self.busy()
        window._deferred.append(lambda: window.save())
        window.close()
        future.set_result(None)
        with mock.patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Discard):
            self.wait()
            QTest.qWait(20)
            self.app.processEvents()
        self.assertFalse(window.isVisible())
        self.assertEqual(self.a.read_bytes(), lot_bytes("A"))
        self.assertTrue(project.dirty)  # Discarded at the close, never saved.


if __name__ == "__main__":
    unittest.main()
