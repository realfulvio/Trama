"""Print the current Qt sheet and render figures for direct Office insertion."""
from collections import OrderedDict
from html import escape
from math import ceil
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QRectF, QSignalBlocker, QSizeF, Qt, QTimer
from PySide6.QtGui import (QFont, QGuiApplication, QImage, QKeySequence, QPageLayout, QPageRanges, QPainter, QShortcut,
                           QTextCursor, QTextDocument, QTextOption, QTextTable)
from PySide6.QtPrintSupport import QPageSetupDialog, QPrintDialog, QPrintPreviewWidget, QPrinter
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QSpinBox, QVBoxLayout
from PIL.ImageQt import ImageQt

from analisi.figure_export import DEFAULT_DPI, MAX_MM, MM, export_figure
from analisi.i18n import tr
from analisi.info import NOTE_BOLD, NOTE_ITALIC, NOTE_UNDERLINE, NoteLayout
from analisi.info_typography import note_pieces
from analisi.layout_geometry import PT
from analisi.legacy_pdf_preview import pdf_dimensions, render_pdf
from analisi.legacy_zip_layout import imported_paper
from analisi.text_markup import SUBSCRIPT, SUPERSCRIPT
from analisi.worksheet_appearance import text_on_background

from . import office, theme
from .strings import qt
from .theme import fit_dialog
from .print_preview import TablePreview

FIGURE_KINDS = {"graph", "layout", "saved-layout"}
_IMAGE_MAX_SIDE = 5000


class FigureSheet:
    def __init__(self, title, pdf, *, cache_image=True):
        self.title, self.pdf = title, pdf
        self.cache_image = cache_image
        self.size = pdf_dimensions(pdf)
        self._image_side, self._image = None, None

    def pages(self, _width, _height):
        return (self.draw,)

    def prepare(self, _width, _height):
        return True

    is_ready = prepare
    ready_pages = pages

    def release(self, _cells=0):
        self._image_side, self._image = None, None

    def draw(self, painter, width, height):
        # Fit to the real printable area. Rasterize the common PDF renderer at print resolution
        # so clipping, ink colours and embedded images match the export.
        drawn_width, drawn_height = office.fit_picture(self.size, (width, height))
        side = min(_IMAGE_MAX_SIDE, ceil(max(drawn_width, drawn_height) * DEFAULT_DPI / PT))
        if side != self._image_side:
            self._image = ImageQt(render_pdf(self.pdf, side))
            self._image_side = side
        target = QRectF((width - drawn_width) / 2, (height - drawn_height) / 2, drawn_width, drawn_height)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawImage(target, self._image)
        if not self.cache_image:
            self._image_side, self._image = None, None

    def office_image(self, path):
        # About 300 dpi across a standard widescreen slide or an Office document page.
        render_pdf(self.pdf, 4000).save(path, dpi=(DEFAULT_DPI, DEFAULT_DPI))


def figure_sheet(project, ref, *, cache_image=True):
    kind, key = ref
    with TemporaryDirectory(prefix="trama-output-") as directory:
        path = Path(directory) / "figure.pdf"
        if kind == "layout":
            layout = project.layouts[key]
            title = layout.name
            project.export_layout(layout, path)
        else:
            run = project.runs[key]
            title = project.sheet_title(ref)
            if run.calculation_error:
                raise ValueError(tr("reference.stale_export"))
            figure = run.result.figure if run.result is not None else None
            if figure is None:
                if project.imported_vector_format(run) != "pdf":
                    raise ValueError(qt("qt.not_calculated"))
                project.export_imported_vector(run, path)
            else:
                size = tuple(imported_paper(run) or figure.get_size_inches())
                scale = min(1, MAX_MM / MM / max(size))
                export_figure(figure, path, {"format": "pdf"}, size_inches=tuple(side * scale for side in size))
        return FigureSheet(title, path.read_bytes(), cache_image=cache_image)


_FIRST_BLOCK_CELLS = 1_200  # Small first block: the preview can show its first pages quickly.
_BLOCK_CELLS = 3_000
_RESIDENT_CELLS = 120_000  # About 300 MiB of laid-out table text.
_IDLE_CELLS = 12_000


class _HtmlGroup:
    """A chunk of rich text that is laid out as one document."""
    rows = None
    cells = 1

    def __init__(self, html):
        self._html = html

    def html(self, _start=None, _stop=None):
        return self._html


class _TableGroup:
    """One column group of a table, which can be laid out a block of rows at a time."""

    def __init__(self, title, head, rows, columns, row_html):
        self.title, self.head, self.rows, self.columns, self._row = title, head, rows, columns, row_html

    def html(self, start, stop):
        rows = "".join(self._row(row) for row in range(start, stop))
        return f"{self.title if start == 0 else ''}{self.head}{rows}</tbody></table>"


class _Pagination:
    """The pages of one paper size, prepared one block of rows at a time."""

    def __init__(self, groups):
        self.groups = list(groups)
        self.pages = []
        self.blocks = []  # (document key, cells, first page, page count) in page order
        self.cells = 0
        self.group = self.start = 0

    @property
    def done(self):
        return self.group >= len(self.groups)


class TextSheet:
    """Paginate in points, with optional finer metrics for fractional font sizes.

    Long tables are laid out in blocks of rows. A block ends where a page starts with a whole row,
    so its pages are the same as those of the whole table. Only a limited number of laid-out
    blocks stay in memory; a page whose block was released is laid out again when it is drawn.
    """

    def __init__(self, title, html_chunks, *, metrics_scale=1, groups=None, format_document=None):
        self.title, self.html_chunks = title, html_chunks
        self._format_document = format_document
        self._groups = groups or (lambda width: (_HtmlGroup(html) for html in html_chunks(width)))
        self._plans = OrderedDict()
        self._documents = OrderedDict()
        self._resident, self._active = 0, None
        self.resident_cells = _RESIDENT_CELLS
        self._metrics_scale = metrics_scale
        self._metrics_device = QImage(1, 1, QImage.Format.Format_RGB32)
        points_per_metre = round(metrics_scale * PT * 1000 / MM)
        self._metrics_device.setDotsPerMeterX(points_per_metre)
        self._metrics_device.setDotsPerMeterY(points_per_metre)

    def pages(self, width, height):
        plan = self._pagination(width, height)
        while not plan.done:
            self._step(plan, (width, height))
        return list(plan.pages)

    def prepare(self, width, height):
        """Lay out one more block for this paper size. Return True once the sheet is ready."""
        plan = self._pagination(width, height)
        count = self._resident_count(plan)
        if count < len(plan.blocks):
            # Lay out again, in page order, a block released earlier: for example after a change of paper.
            (size, index, start, stop), *_rest = plan.blocks[count]
            self._document(size, index, plan.groups[index], start, stop)
        elif not plan.done:
            self._step(plan, (width, height))
        return self.is_ready(width, height)

    def is_ready(self, width, height):
        """True when every page is known and, if they fit in memory, every block is laid out."""
        plan = self._pagination(width, height)
        return plan.done and self._resident_count(plan) == len(plan.blocks)

    def ready_pages(self, width, height):
        """The leading pages that can be painted now without laying anything out again."""
        plan = self._pagination(width, height)
        if plan.cells > self.resident_cells:
            return list(plan.pages)
        count = self._resident_count(plan)
        if count == len(plan.blocks):
            return list(plan.pages)
        if not count:
            return []
        _key, _cells, first, pages = plan.blocks[count - 1]
        return plan.pages[:first + pages]

    def _resident_count(self, plan):
        if plan.cells > self.resident_cells:
            return len(plan.blocks)  # Too large to keep: pages are laid out again when painted.
        count = 0
        for key, *_rest in plan.blocks:
            if key not in self._documents:
                break
            count += 1
        return count

    def release(self, cells=0):
        """Enforce the idle cache limit even if the last block alone exceeds it."""
        while self._documents and self._resident > cells:
            _key, (_document, size) = self._documents.popitem(last=False)
            self._resident -= size

    def _pagination(self, width, height):
        size = (width, height)
        if size != self._active:
            # Another paper size: the blocks laid out for the previous one are obsolete.
            for key in [key for key in self._documents if key[0] != size]:
                self._resident -= self._documents.pop(key)[1]
            self._active = size
        plan = self._plans.pop(size, None) or _Pagination(self._groups(width))
        self._plans[size] = plan
        while len(self._plans) > 2:
            self._plans.popitem(last=False)
        return plan

    def _step(self, plan, size):
        index, group = plan.group, plan.groups[plan.group]
        start = plan.start
        if group.rows is None:
            stop = following = None
            document = self._build(size, group, start, stop)
            count = document.pageCount()
        else:
            block = max(1, (_FIRST_BLOCK_CELLS if start == 0 else _BLOCK_CELLS) // group.columns)
            while True:
                stop = min(group.rows, start + block)
                document = self._build(size, group, start, stop)
                count = document.pageCount()
                if stop == group.rows:
                    following = None
                    break
                found = _whole_row_page(document, _page_step(size[1] * self._metrics_scale))
                if found is not None:
                    count, offset = found
                    following = start + offset
                    break
                # Some paper sizes split a multiline row at every page break. Do
                # not repeatedly lay out the same long prefix at increasing sizes.
                # Keep the fallback bounded and preserve Qt's exact page breaks.
                remaining = group.rows - start
                if count >= 8 and remaining * group.columns <= min(self.resident_cells, 30_000):
                    block = remaining
                else:
                    block *= 2
                del document
        cells = self._cells(group, start, stop)
        self._keep((size, index, start, stop), document, cells)
        plan.blocks.append(((size, index, start, stop), cells, len(plan.pages), count))
        plan.cells += cells
        plan.pages.extend(self._page(size, index, group, start, stop, number) for number in range(count))
        if following is None:
            plan.group, plan.start = index + 1, 0
        else:
            plan.start = following

    @staticmethod
    def _cells(group, start, stop):
        return group.cells if group.rows is None else max(1, (stop - start) * group.columns)

    def _keep(self, key, document, cells):
        self._documents[key] = (document, cells)
        self._resident += cells
        # Only an active layout needs to retain an oversized block across its pages.
        self.release(max(self.resident_cells, cells))

    def _document(self, size, index, group, start, stop):
        key = (size, index, start, stop)
        entry = self._documents.get(key)
        if entry is not None:
            self._documents.move_to_end(key)
            return entry[0]
        document = self._build(size, group, start, stop)
        self._keep(key, document, self._cells(group, start, stop))
        return document

    def _build(self, size, group, start, stop):
        width, height = size
        scale = self._metrics_scale
        document = QTextDocument()
        document.documentLayout().setPaintDevice(self._metrics_device)
        document.setDocumentMargin(0)
        font = QFont(document.defaultFont())
        font.setPointSize(9)
        document.setDefaultFont(font)
        option = document.defaultTextOption()
        option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        document.setDefaultTextOption(option)
        document.setPageSize(QSizeF(width * scale, _page_step(height * scale)))
        # Paper has a white background even when the application uses a dark palette.
        document.setHtml(f'<body style="color: black">{group.html(start, stop)}</body>')
        if self._format_document is not None:
            self._format_document(document, PT * scale)
        document.pageCount()
        return document

    def _page(self, size, index, group, start, stop, number):
        scale = self._metrics_scale
        step = _page_step(size[1] * scale)

        def draw(painter, width, _height):
            document = self._document(size, index, group, start, stop)
            painter.scale(1 / scale, 1 / scale)
            offset = number * step
            painter.translate(0, -offset)
            document.drawContents(painter, QRectF(0, offset, width * scale, step))
        return draw


def _whole_row_page(document, step):
    """Find the last page, after the first, that starts with a whole table row.

    Return the number of pages before it and the block row that starts it, or None. Qt can split a
    tall row across pages, so a page that starts with the end of a row is not a valid block start.
    """
    table = next((frame for frame in document.rootFrame().childFrames() if isinstance(frame, QTextTable)), None)
    if table is None:
        return None
    layout = document.documentLayout()
    header = table.format().headerRowCount()

    def bounds(row):
        cells = [table.cellAt(row, column) for column in range(table.columns())]
        top = min(layout.blockBoundingRect(cell.firstCursorPosition().block()).top() for cell in cells)
        bottom = max(layout.blockBoundingRect(cell.lastCursorPosition().block()).bottom() for cell in cells)
        return top, bottom

    following = bounds(table.rows() - 1)
    for row in range(table.rows() - 2, header - 1, -1):
        current = bounds(row)
        page = int(following[0] // step)
        if page < 1:
            return None
        if int(current[0] // step) < page and current[1] <= page * step:
            return page, row + 1 - header
        following = current
    return None


def _page_step(height):
    """Return the page height that Qt's text layout really uses.

    QTextDocument places rows at whole multiples of 1/64 point but repeats table headers at the
    page height given. Using the truncated height for both keeps long tables from creeping up.
    """
    return int(height * 64) / 64


def _html(value):
    return escape("" if value is None else str(value)).replace("\n", "<br>")


def table_sheet(title, model, *, worksheet=False):
    """Reuse the current table's display roles, without the worksheet's blank editing rows."""
    rows = len(model.frame)
    columns = len(model.frame.columns) if worksheet else model.columnCount()
    display = Qt.ItemDataRole.DisplayRole
    horizontal = Qt.Orientation.Horizontal

    def header(column):
        return qt("qt.print_row") if column == -1 else model.headerData(column, horizontal, display)

    def cell(row, column):
        if column == -1:
            return f'<td align="right">{row + 1}</td>'
        index = model.index(row, column)
        text = _html(model.data(index, display))
        font = model.data(index, Qt.ItemDataRole.FontRole)
        if font is not None and font.strikeOut():
            text = f"<s>{text}</s>"
        alignment = model.data(index, Qt.ItemDataRole.TextAlignmentRole)
        align = ' align="right"' if alignment & Qt.AlignmentFlag.AlignRight else ""
        colour = model.effective_background(row, column)
        look = model.cell_style(column, row)
        css = []
        if colour:
            css += [f"background-color:{colour}", f"color:{look.get('color') or text_on_background(colour)}"]
        elif "color" in look:
            css.append(f"color:{look['color']}")
        elif worksheet and column in getattr(model, "formula_errors", ()):
            css.append(f"color:{theme.color('error').name()}")
        if "font" in look:
            css.append(f"font-family:'{escape(look['font'])}'")
        if "size" in look:
            css.append(f"font-size:{look['size']:g}pt")
        if look.get("bold"):
            css.append("font-weight:bold")
        if look.get("italic"):
            css.append("font-style:italic")
        if look.get("underline"):
            css.append("text-decoration:underline")
        if "align" in look:
            align = f' align="{look["align"]}"'
        style = f' style="{"; ".join(css)}"' if css else ""
        return f"<td{align}{style}>{text}</td>"

    def groups(width):
        # Long tables continue down the sheet. Wide tables continue in column groups,
        # repeating the row identifier so groups can be read together.
        group_size = max(1, int(width // 90) - 1)
        start, label = (0, -1) if worksheet else (1, 0)
        for group_start in range(start, max(start + 1, columns), group_size):
            group = [label, *range(group_start, min(group_start + group_size, columns))]
            cells = "".join(f'<th width="{100 / len(group):g}%">{_html(header(column))}</th>' for column in group)
            head = ('<table width="100%" border="1" cellspacing="0" cellpadding="3">'
                    f"<thead><tr>{cells}</tr></thead><tbody>")
            yield _TableGroup(f"<h1>{_html(title)}</h1>", head, rows, len(group),
                              lambda row, group=group: "<tr>" + "".join(cell(row, column) for column in group) + "</tr>")

    def html_chunks(width):
        for group in groups(width):
            yield group.html(0, rows)

    sheet = TextSheet(title, html_chunks, groups=groups)
    sheet.table_cells = rows * (columns + int(worksheet))
    return sheet


def _note_piece_html(text, mask, family, size, color, url):
    part = _html(text)
    css = []
    if family is not None:
        css.append("font-family:'" + family.replace("\\", "\\\\").replace("'", "\\'") + "'")
    if size is not None:
        css.append(f"font-size:{size:g}pt")
    if color is not None:
        css.append(f"color:{color}")
    if css:
        part = f'<span style="{escape(";".join(css), quote=True)}">{part}</span>'
    for flag, tag in ((NOTE_BOLD, "b"), (NOTE_ITALIC, "i"), (NOTE_UNDERLINE, "u"),
                      (SUBSCRIPT, "sub"), (SUPERSCRIPT, "sup")):
        if mask & flag:
            part = f"<{tag}>{part}</{tag}>"
    if url is not None:
        part = f'<a href="{escape(url, quote=True)}">{part}</a>'
    return part


def _note_paragraphs_html(sheet):
    pieces = note_pieces(sheet.notes, sheet.note_styles, sheet.note_typography, sheet.note_colors,
                         sheet.note_links, sheet.note_scripts)
    custom_layout = sheet.note_layout != NoteLayout() or bool(sheet.note_paragraphs)
    if not sheet.note_alignments and not custom_layout:
        return f"<p>{''.join(_note_piece_html(*piece) for piece in pieces)}</p>"
    paragraphs = [[]]
    for text, *formatting in pieces:
        parts = text.split("\n")
        for index, part in enumerate(parts):
            if index:
                paragraphs.append([])
            if part:
                paragraphs[-1].append(_note_piece_html(part, *formatting))
    alignments = {index: alignment for start, stop, alignment in sheet.note_alignments
                  for index in range(start, stop)}
    css = "margin:0;white-space:pre-wrap" if custom_layout else "margin:0"
    return "".join(f'<p align="{alignments.get(index, "left")}" style="{css}">'
                   f'{"".join(parts) or "&nbsp;"}</p>' for index, parts in enumerate(paragraphs))


def info_sheet(sheet):
    def html_chunks(_width):
        title = f"<h1>{_html(sheet.title)}</h1>"
        linked = f"<p>{_html(tr('interface.linked_to', table=sheet.table))}</p>" if sheet.table else ""
        fields = "".join(f"<p><b>{_html(name)}</b> · {_html(value)}</p>" for name, value in sheet.fields)
        notes = f"<h2>{_html(qt('qt.text_notes'))}</h2>{_note_paragraphs_html(sheet)}" if sheet.notes else ""
        yield title + linked + fields + notes

    def format_notes(document, units):
        from .note_layout import block_format, format_paragraphs
        # Only the final paragraphs are note text. The heading and fields keep their styles.
        index = document.blockCount() - sheet.notes.count("\n") - 1
        cursor = QTextCursor(document.findBlockByNumber(index))
        cursor.movePosition(QTextCursor.MoveOperation.End, QTextCursor.MoveMode.KeepAnchor)
        layout = sheet.note_layout
        if layout.tab:
            option = document.defaultTextOption()
            # Unlike block margins, Qt scales tab distances to the paint device itself.
            option.setTabStopDistance(layout.tab * QGuiApplication.primaryScreen().logicalDotsPerInchX())
            document.setDefaultTextOption(option)
        cursor.mergeBlockFormat(block_format(layout, units))
        if sheet.note_paragraphs:
            format_paragraphs(document, sheet.note_paragraphs, layout, units,
                              QGuiApplication.primaryScreen().logicalDotsPerInchX(), offset=index)

    custom = sheet.notes and (sheet.note_layout != NoteLayout() or bool(sheet.note_paragraphs))
    return TextSheet(sheet.title, html_chunks, metrics_scale=10 if sheet.note_typography or custom else 1,
                     format_document=format_notes if custom else None)


class FamilyDocument:
    """One print job in navigator order, with a continuous page range across sheets."""

    def __init__(self, window, refs):
        project = window.project
        self.title = f"{tr('nav.family')} · {project.sheet_title(window.selected)}"
        self.notice = qt("qt.family_shared_panels") if window._family_shared_panels else ""
        self.parts = []
        for ref in refs:
            try:
                self.parts.extend(self._sheets(window, ref))
            except (RuntimeError, ValueError, OSError) as exc:
                raise ValueError(qt("qt.family_print_error", name=project.sheet_title(ref), reason=str(exc))) from exc

    @staticmethod
    def _sheets(window, ref):
        from .models import FrameModel, WorksheetModel

        kind, key = ref
        project = window.project
        if kind in FIGURE_KINDS:
            # Keep the PDF only. A long family can contain dozens of high-resolution pictures.
            yield figure_sheet(project, ref, cache_image=False)
        elif kind == "info":
            yield info_sheet(project.info_sheets[key])
        elif kind == "data":
            model = WorksheetModel(project.tables[key], None, read_only=True)
            yield table_sheet(key, model, worksheet=True)
        else:
            run = project.runs[key]
            if run.calculation_error:
                raise ValueError(tr("reference.stale_export"))
            if run.result is None or not run.result.tables:
                raise ValueError(qt("qt.not_calculated"))
            for title, frame in run.result.tables.items():
                caption, cells, options = window.result_table_spec(run, title, frame)
                yield table_sheet(f"{project.sheet_title(ref)} · {caption}", FrameModel(cells, **options))

    def pages(self, width, height):
        return [page for part in self.parts for page in part.pages(width, height)]

    def prepare(self, width, height):
        for part in self.parts:
            if not part.is_ready(width, height):
                part.prepare(width, height)
                break
        return self.is_ready(width, height)

    def is_ready(self, width, height):
        return all(part.is_ready(width, height) for part in self.parts)

    def ready_pages(self, width, height):
        # Pages are known in order: stop after the first part that is still being prepared.
        pages = []
        for part in self.parts:
            pages += part.ready_pages(width, height)
            if not part.is_ready(width, height):
                break
        return pages

    def release(self, cells=0):
        for part in self.parts:
            part.release(cells)


def _page_size(printer):
    area = printer.pageLayout().paintRect(QPageLayout.Unit.Point)
    if area.isEmpty():
        raise ValueError(qt("qt.print_area"))
    return area.width(), area.height()


def print_pages(printer, sheet, *, preview=False, partial=False):
    """Paint the same printable pages for a preview, a printer or Qt's PDF output.

    A partial preview paints only the pages the sheet has already prepared.
    """
    printer.setFullPage(False)
    width, height = _page_size(printer)
    pages = sheet.ready_pages(width, height) if partial else sheet.pages(width, height)
    if not preview:
        ranges = printer.pageRanges()
        if not ranges.isEmpty():
            pages = [page for number, page in enumerate(pages, 1) if ranges.contains(number)]
        if printer.pageOrder() == QPrinter.PageOrder.LastPageFirst:
            pages = list(reversed(pages))
        if not printer.supportsMultipleCopies():
            copies = max(1, printer.copyCount())
            pages = list(pages) * copies if printer.collateCopies() else [page for page in pages for _ in range(copies)]
    if not pages:
        raise ValueError(qt("qt.print_range"))
    printer.setDocName(sheet.title)
    painter = QPainter()
    if not painter.begin(printer):
        raise OSError(qt("qt.print_begin"))
    try:
        scale = printer.resolution() / PT
        for number, draw in enumerate(pages):
            if number and not printer.newPage():
                raise OSError(qt("qt.print_failed"))
            painter.save()
            try:
                painter.scale(scale, scale)
                painter.setClipRect(QRectF(0, 0, width, height))
                draw(painter, width, height)
            finally:
                painter.restore()
    except Exception:
        if not preview:
            printer.abort()
        raise
    finally:
        finished = painter.end()
    if not finished or (not preview and printer.printerState() in {QPrinter.PrinterState.Error,
                                                                    QPrinter.PrinterState.Aborted}):
        raise OSError(qt("qt.print_failed"))


class PrintPreview(QDialog):
    def __init__(self, parent, printer, sheet, submit, setup):
        super().__init__(parent)
        self.setWindowTitle(f"{qt('qt.print_preview_title')} · {sheet.title}")
        parts = getattr(sheet, "parts", (sheet,))
        tables = [part for part in parts if getattr(part, "table_cells", 0)]
        self._virtual = sum(table.table_cells for table in tables) > _IDLE_CELLS
        if self._virtual:
            for table in tables:
                table.resident_cells = min(table.resident_cells, max(1, _IDLE_CELLS // len(tables)))
            self.preview = TablePreview(printer, self)
            self.preview.failed.connect(self._fail, Qt.ConnectionType.QueuedConnection)
        else:
            self.preview = QPrintPreviewWidget(printer, self)
        self.preview.paintRequested.connect(self._paint)
        self.preview.previewChanged.connect(self._update_page)
        self.sheet, self.error = sheet, None

        self.page = QSpinBox()
        self.page.setRange(1, 1)
        self.page.setPrefix(f"{qt('qt.print_page')} ")
        self.page.setAccessibleName(qt("qt.print_page"))
        self.page.valueChanged.connect(self.preview.setCurrentPage)
        tools = QHBoxLayout()
        tools.addWidget(self.page)
        for label, tip, handler in (("−", qt("qt.print_zoom_out"), self.preview.zoomOut),
                                    ("+", qt("qt.print_zoom_in"), self.preview.zoomIn),
                                    (qt("qt.fit_entire_page"), qt("qt.fit_entire_page"), self.preview.fitInView)):
            button = QPushButton(label)
            button.setAccessibleName(tip)
            button.setToolTip(tip)
            button.clicked.connect(lambda _checked=False, handler=handler: handler())
            tools.addWidget(button)
        self.progress = QLabel()
        # Room for the longest count, so the text is not cut while it grows.
        self.progress.setMinimumWidth(self.progress.fontMetrics().horizontalAdvance(
            qt("qt.print_preparing", pages=88888)))
        self.progress.hide()
        tools.addWidget(self.progress)
        tools.addStretch(1)
        self.setup_button = QPushButton(qt("qt.page_setup"))
        self.setup_button.clicked.connect(lambda: self.preview.updatePreview() if setup(self) else None)
        tools.addWidget(self.setup_button)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        print_button = QPushButton(qt("qt.print_action"))
        print_button.setObjectName("primary")
        print_button.setShortcut(QKeySequence(QKeySequence.StandardKey.Print))
        print_button.clicked.connect(lambda: self.accept() if submit(self.sheet, self) else None)
        buttons.addWidget(print_button)
        close = QPushButton(qt("qt.print_close"))
        close.clicked.connect(self.reject)
        buttons.addWidget(close)

        layout = QVBoxLayout(self)
        if getattr(sheet, "notice", ""):
            notice = QLabel(sheet.notice)
            notice.setWordWrap(True)
            notice.setObjectName("infoBanner")
            layout.addWidget(notice)
        layout.addLayout(tools)
        layout.addWidget(self.preview, 1)
        layout.addLayout(buttons)
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)
        print_button.setDefault(True)
        if hasattr(parent, "show_shortcuts"):
            QShortcut(QKeySequence("F1"), self, parent.show_shortcuts)
        # Long tables are prepared a block at a time between events, so the window stays responsive.
        # The timer belongs to the dialog: closing or deleting the dialog stops the work.
        self._size = None
        self._work = QTimer(self)
        self._work.setInterval(0)
        self._work.timeout.connect(self._prepare)
        self.finished.connect(self._stop)
        fit_dialog(self, 900, 760)

    def _paint(self, printer):
        try:
            printer.setFullPage(False)
            size = _page_size(printer)
            if not self.sheet.ready_pages(*size):
                self.sheet.prepare(*size)  # Show the first pages at once.
            ready = self.sheet.is_ready(*size)
            if self._virtual:
                self.preview.setPages(self.sheet.ready_pages(*size))
            else:
                print_pages(printer, self.sheet, preview=True, partial=not ready)
        except (RuntimeError, ValueError, OSError) as error:
            self._fail(error)
            return
        if ready:
            self._size = None
            self._work.stop()
            self.sheet.release(_IDLE_CELLS)
        else:
            # A new paper size replaces the work still planned for the previous one.
            self._size = size
            self._work.start()
        self._show_progress()

    def _prepare(self):
        size = self._size
        if size is None or not self.isVisible():
            self._work.stop()
            return
        try:
            ready = self.sheet.prepare(*size)
        except (RuntimeError, ValueError, OSError) as error:
            self._fail(error)
            return
        if ready:
            self._work.stop()
            self.preview.updatePreview()
        else:
            self._show_progress()

    def _show_progress(self):
        if self._size is None:
            self.progress.hide()
            return
        count = len(self.sheet.ready_pages(*self._size))
        self.progress.setText(qt("qt.print_preparing", pages=count))
        self.progress.show()

    def _fail(self, error):
        self._stop()
        self.error = error
        self.reject()

    def _stop(self, *_args):
        self._work.stop()
        self._size = None
        if self._virtual:
            self.preview.clear()
        self.sheet.release()

    def _update_page(self):
        with QSignalBlocker(self.page):
            count = max(1, self.preview.pageCount())
            self.page.setMaximum(count)
            self.page.setSuffix(f" / {count}")
            self.page.setValue(self.preview.currentPage())


class PrintCommands:
    def __init__(self, window):
        self.window = window
        self._printer = None

    @property
    def printer(self):
        if self._printer is None:
            self._printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        return self._printer

    def _selected_sheet(self):
        window = self.window
        if window.busy() or window.gallery is not None or not window.selected or not window.settle_graph_draft():
            return None
        kind, key = window.selected
        if kind in FIGURE_KINDS:
            return figure_sheet(window.project, window.selected)
        if kind == "data":
            window._commit_sheet_edit()
            if not window.busy() and window.sheet is not None:
                return table_sheet(key, window.sheet.model(), worksheet=True)
            return None
        if kind == "info":
            window.flush_info()
            return info_sheet(window.project.info_sheets[key])
        run = window.project.runs[key]
        if run.calculation_error:
            raise ValueError(tr("reference.stale_export"))
        tabs = window.result_tabs
        if tabs is None or tabs.currentWidget() is None:
            raise ValueError(qt("qt.not_calculated"))
        name = f"{run.name} · {tabs.tabText(tabs.currentIndex())}"
        return table_sheet(name, tabs.currentWidget().model())

    def _submit(self, sheet, parent):
        printer = self.printer
        try:
            if office.ON_WINDOWS:
                printer.setOutputFormat(QPrinter.OutputFormat.NativeFormat)
                if not printer.isValid() or not printer.printerName():
                    raise ValueError(qt("qt.print_no_printer"))
            dialog = QPrintDialog(printer, parent)
            dialog.setWindowTitle(qt("qt.print_title"))
            page_count = len(sheet.pages(*_page_size(printer)))
            dialog.setMinMax(1, page_count)
            dialog.setOption(QPrintDialog.PrintDialogOption.PrintPageRange, page_count > 1)
            printer.setPageRanges(QPageRanges())
            printer.setPrintRange(QPrinter.PrintRange.AllPages)
            accepted = dialog.exec() == QDialog.DialogCode.Accepted
            dialog.deleteLater()
            if not accepted:
                return False
            print_pages(printer, sheet)
        except (RuntimeError, ValueError, OSError) as error:
            self.window.error(error)
            return False
        self.window.status(qt("qt.print_sent", name=sheet.title))
        return True

    def print_sheet(self):
        try:
            sheet = self._selected_sheet()
            if sheet is not None:
                self._submit(sheet, self.window)
        except (RuntimeError, ValueError, OSError) as error:
            self.window.error(error)

    def print_family(self):
        refs = self.window.confirmed_family_sheets()
        if refs:
            self._preview(lambda: FamilyDocument(self.window, refs))

    def preview(self):
        self._preview(self._selected_sheet)

    def _preview(self, source):
        try:
            sheet = source()
            if sheet is None:
                return
            dialog = PrintPreview(self.window, self.printer, sheet, self._submit, self.page_setup)
            try:
                dialog.exec()
                if dialog.error is not None:
                    raise dialog.error
            finally:
                dialog.deleteLater()
        except (RuntimeError, ValueError, OSError) as error:
            self.window.error(error)

    def page_setup(self, parent=None):
        printer = self.printer
        if printer.outputFormat() != QPrinter.OutputFormat.NativeFormat:
            printer.setOutputFileName("")
        if not printer.isValid() or not printer.printerName():
            self.window.error(qt("qt.print_no_printer"))
            return False
        dialog = QPageSetupDialog(printer, parent or self.window)
        try:
            return dialog.exec() == QDialog.DialogCode.Accepted
        finally:
            dialog.deleteLater()

    def send(self, app_name):
        window = self.window
        if not office.ON_WINDOWS:
            window.error(qt("qt.office_windows", app=app_name))
            return
        if not window.selected or window.selected[0] not in FIGURE_KINDS:
            window.error(qt("qt.office_figure"))
            return
        try:
            sheet = self._selected_sheet()
            if sheet is None:
                return
            QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            try:
                with TemporaryDirectory(prefix="trama-office-") as directory:
                    path = Path(directory) / "figure.png"
                    sheet.office_image(path)
                    office.send_picture(app_name, path, sheet.title, sheet.size)
            finally:
                QGuiApplication.restoreOverrideCursor()
        except (RuntimeError, ValueError, OSError) as error:
            window.error(error)
            return
        window.status(qt("qt.office_sent", app=app_name, name=sheet.title))
