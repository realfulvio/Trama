"""Qt print output, preview, menu routing and Office insertion without a printer or Office."""
from contextlib import closing
from pathlib import Path
import os
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from matplotlib.figure import Figure
import pandas as pd
from PIL import Image
import pypdfium2 as pdfium

from analisi.i18n import active_language, set_language, tr
from analisi.info import InfoSheet, NOTE_BOLD
from analisi.presentation import Layout
from analisi.reporting import Result
from trama_qt import office

try:
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QPageRanges
    from PySide6.QtPrintSupport import QPrintDialog, QPrinter
    from PySide6.QtWidgets import QApplication, QMessageBox
except ImportError:
    QApplication = None


class ComError(Exception):
    strerror = "test COM error"


class OfficeTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(set_language, active_language())
        set_language("en")
        self.application = Mock()
        self.dispatch = Mock(return_value=self.application)
        self.com = SimpleNamespace(CoInitializeEx=Mock(return_value=1), CoUninitialize=Mock())
        self.enterContext(patch.object(office, "ON_WINDOWS", True))
        self.enterContext(patch.object(office.ctypes, "WinDLL", return_value=self.com, create=True))
        self.enterContext(patch.dict(sys.modules, {"pywintypes": SimpleNamespace(com_error=ComError),
                                                   "win32com.client.dynamic": SimpleNamespace(Dispatch=self.dispatch)}))
        self.path = Path("figure.png")

    def test_word_embeds_the_figure_in_a_new_document(self):
        document = self.application.Documents.Add.return_value
        document.PageSetup = SimpleNamespace(PageWidth=600, PageHeight=800, LeftMargin=50, RightMargin=50,
                                             TopMargin=50, BottomMargin=50)
        office.send_picture("Word", self.path, "Famiglia α", (600, 300))
        self.dispatch.assert_called_once_with("Word.Application")
        self.application.Documents.Add.assert_called_once_with()
        document.Range.assert_called_once_with(0, 0)
        document.InlineShapes.AddPicture.assert_called_once_with(str(self.path), False, True, document.Range.return_value)
        picture = document.InlineShapes.AddPicture.return_value
        self.assertEqual((picture.Width, picture.Height, picture.AlternativeText), (500, 250, "Famiglia α"))
        self.assertIs(self.application.Visible, True)
        document.Activate.assert_called_once_with()
        document.Close.assert_not_called()
        self.com.CoInitializeEx.assert_called_once_with(None, 2)
        self.com.CoUninitialize.assert_called_once_with()

    def test_powerpoint_embeds_and_centres_the_figure_on_a_new_blank_slide(self):
        presentation = self.application.Presentations.Add.return_value
        presentation.PageSetup = SimpleNamespace(SlideWidth=960, SlideHeight=540)
        office.send_picture("PowerPoint", self.path, "Figure β", (300, 600))
        self.dispatch.assert_called_once_with("PowerPoint.Application")
        self.application.Presentations.Add.assert_called_once_with(-1)
        presentation.Slides.Add.assert_called_once_with(1, 12)
        shapes = presentation.Slides.Add.return_value.Shapes
        shapes.AddPicture.assert_called_once()
        args = shapes.AddPicture.call_args.args
        self.assertEqual(args[:3], (str(self.path), 0, -1))
        for actual, expected in zip(args[3:], (357, 24, 246, 492), strict=True):
            self.assertAlmostEqual(actual, expected)
        self.assertEqual(shapes.AddPicture.return_value.AlternativeText, "Figure β")
        presentation.Close.assert_not_called()

    def test_an_existing_different_com_apartment_is_not_uninitialized(self):
        self.com.CoInitializeEx.return_value = -2147417850  # RPC_E_CHANGED_MODE
        with office._office_apartment():
            self.com.CoUninitialize.assert_not_called()
        self.com.CoUninitialize.assert_not_called()

    def test_other_com_initialization_failures_do_not_start_office(self):
        self.com.CoInitializeEx.return_value = -2147024882
        with self.assertRaisesRegex(office.OfficeError, "0x8007000E"):
            office.send_picture("Word", self.path, "Figure", (400, 200))
        self.com.CoUninitialize.assert_not_called()
        self.dispatch.assert_not_called()

    def test_missing_app_and_failed_insert_are_reported_separately(self):
        self.dispatch.side_effect = ComError()
        with self.assertRaisesRegex(office.OfficeError, "Check that the desktop application is installed"):
            office.send_picture("Word", self.path, "Figure", (400, 200))
        self.dispatch.side_effect = None
        presentation = self.application.Presentations.Add.return_value
        presentation.PageSetup = SimpleNamespace(SlideWidth=960, SlideHeight=540)
        presentation.Slides.Add.return_value.Shapes.AddPicture.side_effect = ComError()
        with self.assertRaisesRegex(office.OfficeError, "Could not insert the figure in PowerPoint"):
            office.send_picture("PowerPoint", self.path, "Figure", (400, 200))
        presentation.Close.assert_called_once_with()
        self.application.Quit.assert_not_called()
        self.assertEqual(self.com.CoUninitialize.call_count, 2)


@unittest.skipIf(QApplication is None, "Qt Print Support is unavailable")
class PrintTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # On Windows the offscreen plugin may have no fonts, leaving PDF text empty.
        platform = os.environ.get("QT_QPA_PLATFORM", "windows" if sys.platform == "win32" else "offscreen")
        cls.app = QApplication.instance() or QApplication(["trama-print-test", "-platform", platform])

    def setUp(self):
        self.addCleanup(set_language, active_language())
        set_language("en")
        self.folder = Path(self.enterContext(TemporaryDirectory()))

    def printer(self, file):
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        printer.setOutputFileName(str(file))
        return printer

    def read_pages(self, file):
        with pdfium.PdfDocument(file) as pdf:
            pages = []
            for page in pdf:
                with closing(page), closing(page.get_textpage()) as text:
                    pages.append(text.get_text_range())
        return pages

    def test_wide_table_paginates_and_selected_pages_are_printed(self):
        from trama_qt.models import FrameModel
        from trama_qt.printing import print_pages, table_sheet

        model = FrameModel(pd.DataFrame({f"Column {col}": [f"Cell{col}_{row}" for row in range(90)] for col in range(9)}))
        sheet = table_sheet("Results <checked>", model)
        output = self.folder / "whole.pdf"
        printer = self.printer(output)
        print_pages(printer, sheet)
        pages = self.read_pages(output)
        self.assertGreater(len(pages), 3)
        # Windows PDFium can put line breaks between individually positioned glyphs.
        compact = ["".join(page.split()) for page in pages]
        self.assertTrue(all("Row" in page for page in compact))
        self.assertIn("Results<checked>", compact[0])
        self.assertIn("Cell8_89", compact[-1])
        self.assertEqual(sum(page.count("Cell") for page in compact), 90 * 9)

        subset = self.folder / "range.pdf"
        printer.setOutputFileName(str(subset))
        printer.setPageRanges(QPageRanges.fromString("2"))
        print_pages(printer, sheet)
        self.assertEqual(self.read_pages(subset), [pages[1]])

    def test_long_table_keeps_rows_under_the_repeated_header_on_fractional_paper(self):
        from PySide6.QtCore import QRectF
        from PySide6.QtGui import QColor, QImage, QPainter
        from trama_qt.models import FrameModel
        from trama_qt.printing import table_sheet

        # Native printers can report a printable height that is not a whole multiple of 1/64 point.
        width, height = 300.0, 697.89
        model = FrameModel(pd.DataFrame({"Name": [f"N{row}" for row in range(2400)], "Value": range(2400)}))
        pages = table_sheet("Long", model).pages(width, height)
        self.assertGreater(len(pages), 60)

        def borders(page):
            # Horizontal rules crossing the middle of the "Name" column, in quarter points.
            image = QImage(int(width * 4), 400, QImage.Format.Format_Grayscale8)
            image.fill(QColor("white"))
            painter = QPainter(image)
            painter.scale(4, 4)
            painter.setClipRect(QRectF(0, 0, width, height))
            pages[page](painter, width, height)
            painter.end()
            dark = [y for y in range(image.height()) if image.pixelColor(int(width * 2), y).value() < 224]
            return [y for y in dark if y - 1 not in dark][:4]

        first, last = borders(1), borders(len(pages) - 1)
        self.assertEqual(len(first), 4)
        # The repeated header and the rows below it stay in place, within a quarter point, on every page.
        for expected, actual in zip(first, last, strict=True):
            self.assertLessEqual(abs(actual - expected), 1, (first, last))

    def page_images(self, pages, width, height):
        from PySide6.QtCore import QRectF
        from PySide6.QtGui import QColor, QImage, QPainter

        images = []
        for page in pages:
            image = QImage(int(width * 2), int(height * 2), QImage.Format.Format_ARGB32)
            image.fill(QColor("white"))
            painter = QPainter(image)
            painter.scale(2, 2)
            painter.setClipRect(QRectF(0, 0, width, height))
            page(painter, width, height)
            painter.end()
            images.append(image)
        return images

    def long_table(self, rows=420):
        from trama_qt.models import FrameModel

        # Tall rows that Qt splits across pages, long numbers that wrap, and a column group break.
        return FrameModel(pd.DataFrame({
            "Note": [("parola " * (row % 9 + 1)) + ("\nseconda riga" * (row % 5 == 0)) for row in range(rows)],
            "Value": [1234567.891011121 * (row + 1) for row in range(rows)],
            "Code": [f"C{row:04d}" for row in range(rows)],
            "Tall": ["a\nb" * (1 + 60 * (row % 97 == 3)) for row in range(rows)],
        }))

    def test_long_table_blocks_paint_the_same_pages_with_few_documents_resident(self):
        from trama_qt import printing
        from trama_qt.printing import TextSheet, table_sheet

        self.enterContext(patch.object(printing, "_FIRST_BLOCK_CELLS", 40))
        self.enterContext(patch.object(printing, "_BLOCK_CELLS", 90))
        # Whole points, as Qt's PDF output: pixels are compared exactly.
        width, height = 380.0, 540.0
        sheet = table_sheet("Long <table>", self.long_table())
        sheet.resident_cells = 300
        resident = []
        while not sheet.prepare(width, height):
            resident.append((sheet._resident, len(sheet._documents)))
        pages = sheet.pages(width, height)
        plan = sheet._plans[(width, height)]
        self.assertGreater(len(plan.blocks), 10)
        self.assertGreater(len(plan.blocks), max(count for _cells, count in resident))
        for cells, count in resident:
            self.assertTrue(cells <= 300 or count == 1, (cells, count))

        whole = TextSheet("Long <table>", sheet.html_chunks)
        expected = self.page_images(whole.pages(width, height), width, height)
        # Pages are painted in a different order from their preparation: released blocks are laid out again.
        actual = self.page_images(pages, width, height)
        self.assertEqual(len(actual), len(expected))
        for number, (image, reference) in enumerate(zip(actual, expected, strict=True)):
            self.assertEqual(image, reference, f"page {number + 1}")
        self.assertLessEqual(sheet._resident, 300 + 90)
        sheet.release()
        self.assertEqual((sheet._resident, len(sheet._documents)), (0, 0))

    def test_split_rows_do_not_trigger_repeated_full_prefix_layouts(self):
        from trama_qt import printing
        from trama_qt.models import FrameModel

        # No complete row starts a page. The remaining group fits within the cache.
        model = FrameModel(pd.DataFrame({"value": range(1200)}))
        sheet = printing.table_sheet("Repeated splits", model)
        with patch.object(printing, "_whole_row_page", return_value=None), \
                patch.object(printing, "_FIRST_BLOCK_CELLS", 120), \
                patch.object(sheet, "_build", wraps=sheet._build) as build:
            pages = sheet.pages(570, 130)
        self.assertGreater(len(pages), 10)
        self.assertEqual(build.call_count, 2)
        self.assertEqual(len(pages), len(printing.TextSheet("Whole", sheet.html_chunks).pages(570, 130)))

    def test_idle_limit_evicts_even_a_single_oversized_block(self):
        from trama_qt.printing import table_sheet

        sheet = table_sheet("Oversized block", self.long_table(rows=8))
        sheet.resident_cells = 2
        size = (570, 780)
        pages = sheet.pages(*size)
        self.assertGreater(sheet._resident, sheet.resident_cells)
        self.assertEqual(len(sheet._documents), 1)
        expected = self.page_images(pages, *size)
        sheet.release(2)
        self.assertEqual(sheet._resident, 0)
        self.assertFalse(sheet._documents)
        self.assertEqual(self.page_images(pages, *size), expected)

    def test_long_preview_only_draws_the_visible_pages_and_preserves_navigation(self):
        from trama_qt.printing import PrintPreview, table_sheet
        from PySide6.QtGui import QPageLayout

        printer = self.printer(self.folder / "never.pdf")
        sheet = table_sheet("Long", self.long_table(rows=2550))
        painted = set()
        make_page = sheet._page

        def track(size, index, group, start, stop, number):
            draw = make_page(size, index, group, start, stop, number)

            def paint(*args):
                painted.add((size, index, start, number))
                draw(*args)

            return paint

        sheet._page = track
        dialog = PrintPreview(None, printer, sheet, Mock(return_value=False), Mock(return_value=False))
        self.addCleanup(dialog.deleteLater)
        self.addCleanup(dialog.close)
        dialog.show()
        self.app.processEvents()
        self.assertTrue(painted)
        first = set(painted)
        self.assertGreater(dialog.preview.pageCount(), 1)
        dialog.page.setValue(2)
        for _ in range(500):
            if not dialog._work.isActive():
                break
            self.app.processEvents()
        self.assertFalse(dialog._work.isActive())
        self.app.processEvents()
        self.assertIsNone(dialog.error)
        count = dialog.preview.pageCount()
        self.assertGreater(count, 100)
        self.assertLess(len(painted), count // 2)
        self.assertEqual(dialog.page.maximum(), count)
        self.assertEqual(dialog.page.value(), 2)
        painted.clear()
        dialog.page.setValue(count)
        self.app.processEvents()
        self.assertEqual(dialog.preview.currentPage(), count)
        self.assertTrue(painted - first)
        self.assertLess(len(painted), 10)
        dialog.preview.zoomIn()
        for _ in range(18):
            dialog.preview.zoomOut()
        self.app.processEvents()
        self.assertEqual(dialog.page.value(), count)
        dialog.page.setValue(1)
        self.app.processEvents()
        self.assertEqual(dialog.preview.currentPage(), 1)
        dialog.page.setValue(count)
        dialog.preview.fitInView()
        self.app.processEvents()
        self.assertEqual(dialog.page.value(), count)
        dialog.preview.setCurrentPage(1)
        self.app.processEvents()
        self.assertEqual(dialog.page.value(), 1)
        self.assertTrue(first & painted)
        printer.setPageOrientation(QPageLayout.Orientation.Landscape)
        dialog.preview.updatePreview()
        self.app.processEvents()
        self.assertGreater(dialog.preview.pageCount(), 0)
        dialog.close()
        self.app.processEvents()
        self.assertEqual(sheet._resident, 0)
        self.assertFalse(dialog._work.isActive())
        self.assertFalse((self.folder / "never.pdf").exists())

    def test_long_family_preview_keeps_page_ranges_and_reports_late_drawing_errors(self):
        from trama_qt import printing
        from trama_qt.models import FrameModel

        self.enterContext(patch.object(printing, "_IDLE_CELLS", 8))
        family = printing.FamilyDocument.__new__(printing.FamilyDocument)
        family.title = "Family"
        family.parts = [printing.table_sheet(name, FrameModel(pd.DataFrame({"ID": range(6)})))
                        for name in ("First", "Second", "Third")]
        output = self.folder / "family-range.pdf"
        printer = self.printer(output)
        printer.setPageRanges(QPageRanges.fromString("2"))
        dialog = printing.PrintPreview(None, printer, family, Mock(return_value=False), Mock(return_value=False))
        self.addCleanup(dialog.deleteLater)
        self.addCleanup(dialog.close)
        dialog.show()
        for _ in range(10):
            self.app.processEvents()
        self.assertIsNone(dialog.error)
        self.assertEqual(dialog.preview.pageCount(), 3)
        self.assertFalse(output.exists())
        printing.print_pages(printer, family)
        pages = self.read_pages(output)
        self.assertEqual(len(pages), 1)
        self.assertIn("Second", "".join(pages[0].split()))

        # A page may be drawn for the first time after pagination has finished.
        with patch.object(family.parts[-1], "_document", side_effect=ValueError("test draw")):
            dialog.page.setValue(3)
            dialog.preview.viewport().repaint()
            for _ in range(5):
                self.app.processEvents()
        self.assertEqual(str(dialog.error), "test draw")
        self.assertFalse(dialog.isVisible())
        self.assertTrue(all(not part._resident for part in family.parts))

    def test_preview_prepares_between_events_and_drops_obsolete_work(self):
        from PySide6.QtCore import QEvent
        from PySide6.QtGui import QPageLayout
        import weakref
        from trama_qt import printing
        from trama_qt.printing import PrintPreview, _page_size, table_sheet

        self.enterContext(patch.object(printing, "_FIRST_BLOCK_CELLS", 40))
        self.enterContext(patch.object(printing, "_BLOCK_CELLS", 90))
        self.enterContext(patch.object(printing, "_IDLE_CELLS", 200))
        printer = self.printer(self.folder / "never.pdf")
        sheet = table_sheet("Long", self.long_table())
        dialog = PrintPreview(None, printer, sheet, Mock(return_value=False), Mock(return_value=False))
        dialog.show()  # The preview paints its first pages while it is shown, before any queued event.
        portrait = _page_size(printer)
        self.assertGreater(dialog.preview.pageCount(), 0)
        self.assertTrue(dialog._work.isActive())
        self.assertFalse(dialog.progress.isHidden())
        self.assertLess(dialog.preview.pageCount(), len(table_sheet("Long", self.long_table()).pages(*portrait)))

        # A change of paper replaces the work planned for the previous one and frees its documents.
        printer.setPageOrientation(QPageLayout.Orientation.Landscape)
        dialog.preview.updatePreview()
        landscape = _page_size(printer)
        self.assertNotEqual(portrait, landscape)
        self.assertEqual(dialog._size, landscape)
        self.assertTrue(all(key[0] == landscape for key in sheet._documents))

        steps = 0
        while dialog._work.isActive():
            self.app.processEvents()
            steps += 1
            self.assertLess(steps, 10_000)
        expected = len(table_sheet("Long", self.long_table()).pages(*landscape))
        self.assertEqual(dialog.preview.pageCount(), expected)
        self.assertTrue(dialog.progress.isHidden())
        self.assertLessEqual(sheet._resident, 200)
        dialog.preview.setCurrentPage(expected)
        dialog.preview.setCurrentPage(1)

        # Back to portrait: the known page breaks are reused and the preview is prepared again.
        printer.setPageOrientation(QPageLayout.Orientation.Portrait)
        dialog.preview.updatePreview()
        self.assertEqual(dialog._size, portrait)
        self.assertTrue(dialog._work.isActive())

        # Closing during the work stops it: no step runs afterwards and nothing keeps the dialog alive.
        calls = []
        original = sheet.prepare
        sheet.prepare = lambda *args: calls.append(args) or original(*args)
        dialog.close()
        self.assertFalse(dialog._work.isActive())
        self.assertEqual((sheet._resident, len(sheet._documents)), (0, 0))
        for _ in range(20):
            self.app.processEvents()
        self.assertEqual(calls, [])
        self.assertIsNone(dialog.error)
        reference = weakref.ref(dialog)
        dialog.deleteLater()
        del dialog
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.assertIsNone(reference())

    def window(self):
        from trama_qt.project import Run
        from trama_qt.window import MainWindow

        window = MainWindow()
        self.addCleanup(self.close_window, window)
        window.error = Mock()
        window._ask_save = lambda: QMessageBox.StandardButton.Discard
        dataset = pd.DataFrame({"Dose": [1, 2], "Signal": [2, 4]})
        info = InfoSheet("Sheet notes", (("Researcher", "A < B"),), "Lorem\nIpsum", table="Assay",
                         note_styles=((0, 5, NOTE_BOLD),))
        window.project.add_tables({"Assay": dataset}, [info])
        figure = Figure(figsize=(4, 3))
        axes = figure.add_subplot()
        axes.plot([1, 2], [2, 4], color="crimson", linewidth=5)
        run = Run("XY series", "Assay", {}, label="Dose response")
        window.project.add_result(run, Result({"Summary": dataset, "Details": pd.DataFrame({"Field": ["Last tab"]})},
                                              figure))
        window.project.put_layout(Layout("Composite page", 1, [run.reference]))
        window.project.dirty = False
        window.refresh()
        return window, info.uid

    def close_window(self, window):
        window.project.dirty = False
        window.close()
        window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def test_file_actions_and_native_preview_of_current_sheet(self):
        from trama_qt.printing import PrintPreview

        window, info_id = self.window()
        actions = window.actions
        file_actions = window.command_menus["File"].actions()
        for key in ("print", "print_preview", "page_setup", "send_word", "send_powerpoint"):
            self.assertIn(actions[key], file_actions)
        self.assertEqual(actions["print"].shortcut().toString(), "Ctrl+P")
        self.assertEqual(actions["change"].shortcut().toString(), "Ctrl+Shift+P")

        ref = ("info", info_id)
        window.open_sheet(ref)
        output = self.folder / "notes.pdf"
        window.printing._printer = self.printer(output)

        def preview_dialog(dialog):
            dialog.show()
            self.app.processEvents()
            self.assertIsNone(dialog.error)
            self.assertEqual(dialog.preview.pageCount(), 1)
            self.assertIn("Sheet notes", dialog.windowTitle())
            dialog.close()
            return dialog.DialogCode.Rejected

        with patch.object(PrintPreview, "exec", preview_dialog):
            actions["print_preview"].trigger()
        self.assertFalse(output.exists())

        with patch.object(office, "ON_WINDOWS", False), patch.object(QPrintDialog, "exec", return_value=1):
            actions["print"].trigger()
        notes = self.read_pages(output)[0]
        # PDF text extraction may introduce spaces inside words with the Windows offscreen font fallback.
        text = "".join(notes.split())
        self.assertIn("Researcher·A<B", text)
        self.assertIn("Ipsum", text)
        window.error.assert_not_called()
        self.assertEqual(window.selected, ref)
        self.assertFalse(window.project.dirty)

    def test_dark_theme_uses_paper_ink_and_preserves_note_color(self):
        from ctypes import byref, c_uint
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QPalette
        from trama_qt.printing import info_sheet, print_pages

        previous = self.app.palette()
        self.addCleanup(self.app.setPalette, previous)
        dark_palette = QPalette(previous)
        dark_palette.setColor(QPalette.ColorRole.Text, Qt.GlobalColor.white)
        self.app.setPalette(dark_palette)
        sheet = InfoSheet("Paper", notes="Signal", note_colors=((0, 6, "#268049"),))
        output = self.folder / "paper.pdf"
        print_pages(self.printer(output), info_sheet(sheet))
        with pdfium.PdfDocument(output) as pdf:
            with closing(pdf[0]) as page, closing(page.get_textpage()) as printed:
                content = printed.get_text_range()
                for word, expected in (("Paper", [0, 0, 0, 255]), ("Signal", [38, 128, 73, 255])):
                    with self.subTest(word=word):
                        index = pdfium.raw.FPDFText_GetCharIndexFromTextIndex(printed.raw, content.index(word))
                        channels = [c_uint() for _ in range(4)]
                        self.assertTrue(pdfium.raw.FPDFText_GetFillColor(
                            printed.raw, index, *(byref(channel) for channel in channels)))
                        self.assertEqual([channel.value for channel in channels], expected)

    def test_print_family_previews_all_result_tabs_and_only_related_sheets(self):
        from trama_qt.printing import PrintPreview, print_pages

        window, _ = self.window()
        project = window.project
        project.add_tables({"Unrelated": pd.DataFrame({"Private": [77]})})
        window.open_sheet(("data", "Assay"))
        window.sheet_search.setText("unmatched")
        project.dirty = False
        action = window.actions["family_print"]
        self.assertIn(action, window.command_menus["Family"].actions())
        output = self.folder / "family.pdf"
        window.printing._printer = self.printer(output)
        printed = []

        def capture(dialog):
            print_pages(window.printing.printer, dialog.sheet)
            # PDFium can insert line breaks between individually positioned glyphs.
            printed.extend("".join(page.split()) for page in self.read_pages(output))
            return 0

        with patch.object(PrintPreview, "exec", capture), patch.object(window.printing, "_submit") as submit:
            action.trigger()
            submit.assert_not_called()
        window.error.assert_not_called()
        self.assertEqual(len(printed), 6)
        self.assertIn("Assay", printed[0])
        self.assertIn("Lorem", printed[1])
        self.assertIn("Signal", printed[2])
        self.assertIn("Lasttab", printed[3])
        self.assertNotIn("Private", "".join(printed))
        self.assertFalse(project.dirty)
        self.assertEqual(window.selected, ("data", "Assay"))

    def test_print_family_keeps_conditional_fills_with_manual_overrides(self):
        from analisi.result_conditional_formatting import LESS_THAN, ResultConditionalRule
        from trama_qt.printing import FamilyDocument

        window, _ = self.window()
        project = window.project
        run = project.runs[0]
        rule = ResultConditionalRule("low", "Summary", ("Signal",), LESS_THAN, (5.,),
                                     background="#bae6fd", analysis_id=run.uid)
        project.set_result_conditional_formats("Assay", run.slot, (rule,), analysis_id=run.uid)
        project.tables["Assay"].result_backgrounds[run.slot] = {"Summary": {(1, 2): "#fff0c2"}}
        window.open_sheet(("data", "Assay"))
        document = FamilyDocument(window, [("result", 0)])
        html = "".join(document.parts[0].html_chunks(600))
        self.assertEqual(html.count("background-color:#bae6fd"), 1)
        self.assertEqual(html.count("background-color:#fff0c2"), 1)
        # Alternate screen rows are a theme hint, not a document fill.
        self.assertEqual(html.count("background-color:"), 2)

    def test_print_family_refuses_stale_graph_before_opening_preview(self):
        from trama_qt.printing import PrintPreview

        window, _ = self.window()
        window.project.runs[0].calculation_error = "Failed"
        window.open_sheet(("data", "Assay"))
        with patch.object(PrintPreview, "exec") as preview:
            window.actions["family_print"].trigger()
            preview.assert_not_called()
        window.error.assert_called_once()

    def test_prints_used_worksheet_and_the_active_result_table(self):
        window, _ = self.window()
        printer = window.printing._printer = self.printer(self.folder / "table.pdf")
        window.open_sheet(("data", "Assay"))
        with patch.object(office, "ON_WINDOWS", False), patch.object(QPrintDialog, "exec", return_value=1):
            window.actions["print"].trigger()
            text = self.read_pages(Path(printer.outputFileName()))
            self.assertEqual(len(text), 1)
            printed = "".join(text[0].split())
            for value in ("Assay", "Dose", "Signal"):
                self.assertIn(value, printed)
            self.assertNotIn("51", printed)  # The worksheet's spare editing rows.

            printer.setOutputFileName(str(self.folder / "result.pdf"))
            window.open_sheet(("result", 0))
            window.result_tabs.setCurrentIndex(1)
            window.actions["print"].trigger()
            printed = "".join(self.read_pages(Path(printer.outputFileName()))[0].split())
            for value in ("Details", "Lasttab"):
                self.assertIn(value, printed)
            self.assertNotIn("Signal", printed)
        window.error.assert_not_called()

    def test_graph_and_layout_print_and_office_share_the_figure_renderer(self):
        from trama_qt.printing import figure_sheet, print_pages

        window, _ = self.window()
        for kind in ("graph", "layout"):
            with self.subTest(kind=kind):
                ref = (kind, 0)
                window.open_sheet(ref)
                sheet = figure_sheet(window.project, ref)
                output = self.folder / f"{kind}.pdf"
                print_pages(self.printer(output), sheet)
                with pdfium.PdfDocument(output) as printed:
                    self.assertEqual(len(printed), 1)
                    with closing(printed[0]) as page, closing(page.render(scale=0.25)) as bmp:
                        image = bmp.to_pil().convert("RGB")
                        colours = image.getcolors(maxcolors=image.width * image.height)
                        self.assertTrue(any(r > 140 and g < 80 and b < 130 for _, (r, g, b) in colours))

                inserted = []

                def send(app, path, title, size):
                    self.assertEqual(app, "PowerPoint")
                    self.assertEqual((title, size), (sheet.title, sheet.size))
                    with Image.open(path) as image:
                        self.assertEqual(max(image.size), 4000)
                        self.assertAlmostEqual(image.info["dpi"][0], 300, places=0)
                    inserted.append(path)

                with patch.object(office, "ON_WINDOWS", True), patch.object(office, "send_picture", side_effect=send):
                    window.update_actions()
                    window.actions["send_powerpoint"].trigger()
                self.assertEqual(len(inserted), 1)
                self.assertFalse(inserted[0].exists())
                self.assertEqual(window.selected, ref)
                self.assertFalse(window.project.dirty)

        window.project.runs[0].calculation_error = "stale"
        with self.assertRaisesRegex(ValueError, tr("reference.stale_export")):
            figure_sheet(window.project, ("graph", 0))
