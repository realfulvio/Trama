"""Optional preamble in a Classic Qt text import. Line numbers are physical, before CSV decoding."""
import csv
from dataclasses import replace
import re

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QGroupBox, QHBoxLayout, QLabel, QPlainTextEdit,
                               QSpinBox, QVBoxLayout, QWidget)

from analisi.info import InfoSheet, MAX_INFO_FIELDS, MAX_INFO_NAME, MAX_INFO_NOTES, MAX_INFO_VALUE
from .strings import qt

_TAG = re.compile(r"<(/?)(Info|Notes|Title)>", re.I)
_LINE = re.compile(r"[^\r\n]*(?:\r\n|[\n\r]|\Z)")
_SECTIONS = ("Info", "Notes")


def _lines(text):
    for number, match in enumerate(_LINE.finditer(text), 1):
        if match.start() < len(text):
            yield number, match.group().rstrip("\r\n"), match.end()


def _preamble(text, structured, ranges):
    """Stop at the first data line, leaving quoted multiline records and line endings untouched."""
    blocks, offset, last = {}, 0, 0
    active = None
    if ranges["Info"] and ranges["Notes"]:
        (a, b), (c, d) = ranges["Info"], ranges["Notes"]
        if max(a, c) <= min(b, d):
            raise ValueError(qt("qt.text_range_error"))
    end = max((pair[1] for pair in ranges.values() if pair), default=0)
    reading_tags = structured
    notes_size = 0
    for number, line, after in _lines(text):
        marker = _TAG.fullmatch(line.strip()) if reading_tags else None
        section = None
        if marker:
            name = marker[2].title()
            if marker[1] and name == active:
                active = None
            elif not marker[1] and not active and name not in blocks:
                blocks[name] = []
                active = name
            else:
                raise ValueError(qt("qt.text_tags_error", line=number))
        elif active:
            section = active
        elif line.strip() or number <= end:
            reading_tags = False
            if number > end:
                break
            section = next((name for name, pair in ranges.items() if pair and pair[0] <= number <= pair[1]), None)
        if any(pair and pair[0] <= number <= pair[1] and (marker or active) for pair in ranges.values()):
            raise ValueError(qt("qt.text_range_error"))
        if section:
            entries = blocks.setdefault(section, [])
            if section == "Notes":
                notes_size += len(line) + bool(entries)
                if notes_size > MAX_INFO_NOTES:
                    raise ValueError(qt("qt.text_size_error"))
            elif not line.strip():
                offset, last = after, number
                continue
            elif section == "Title":
                if entries or len(line.strip()) > MAX_INFO_NAME:
                    raise ValueError(qt("qt.text_title_error"))
            elif len(entries) >= MAX_INFO_FIELDS or len(line) > 2 * (MAX_INFO_NAME + MAX_INFO_VALUE) + 10:
                raise ValueError(qt("qt.text_size_error"))
            entries.append((number, line))
        offset, last = after, number
    if active:
        raise ValueError(qt("qt.text_tags_error", line=last))
    if last < end:
        raise ValueError(qt("qt.text_range_error"))
    return blocks, last + 1, text[offset:]


def _constants(lines):
    fields, seen = [], set()
    for number, line in lines:
        # Resolve the separator after the name, outside quotes. Decimal commas belong to the value.
        line = line.strip(" ")
        match = re.match(r'^(?:"(?:[^"]|"")*"|[^"\t;,]+)([\t;,])', line)
        try:
            pair = next(csv.reader([line], delimiter=match[1], skipinitialspace=True, strict=True)) if match else ()
        except csv.Error:
            pair = ()
        if len(pair) != 2:
            raise ValueError(qt("qt.text_pair_error", line=number))
        name, value = pair[0].strip(), pair[1]
        if not name or name.casefold() in seen:
            raise ValueError(qt("qt.text_pair_error", line=number))
        seen.add(name.casefold())
        fields.append((name, value))
    return fields


def _merge(sheet, fields, notes, others):
    rows = list(sheet.fields)
    blocked = {name.strip().casefold() for other in others if other.uid != sheet.uid and other.use_constants
               and other.table == sheet.table for name, _ in other.fields}
    for name, value in fields:
        key = name.casefold()
        indices = [i for i, (label, _) in enumerate(rows) if label.strip().casefold() == key]
        if len(indices) > 1 or (sheet.use_constants and key in blocked):
            raise ValueError(qt("qt.paste_conflict" if sheet.table else "qt.text_conflict", name=name))
        if indices:
            index, = indices
            rows[index] = rows[index][0], value
        else:
            rows.append((name, value))
    separator = "\n" if notes and sheet.notes and not sheet.notes.endswith("\n") else ""
    try:
        return replace(sheet, fields=tuple(rows), notes=sheet.notes + separator + notes)
    except ValueError:
        raise ValueError(qt("qt.text_size_error")) from None


class InfoImport(QWidget):
    changed = Signal()

    def __init__(self, window, text, *, table=None):
        super().__init__()
        self.table = table
        self.project = getattr(window, "project", None)
        self.defaults = getattr(window, "info_defaults", None)
        self.text = text
        self.modes, self.bounds = {}, {}
        layout = QVBoxLayout(self)
        self.structured = QCheckBox(qt("qt.text_markers" if table is None else "qt.paste_markers"))
        self.structured.setChecked(bool(re.match(r"\s*<(Info|Notes|Title)>[ \t]*(?:\r|\n|$)", text, re.I)))
        self.structured.setEnabled(self.structured.isChecked())
        layout.addWidget(self.structured)
        found = {}
        if self.structured.isChecked():
            try:
                found, _, _ = _preamble(text, True, dict.fromkeys(_SECTIONS))
            except ValueError:
                pass  # The preview reports the offending line.
        for name, key in zip(_SECTIONS, ("qt.text_fields", "qt.text_notes")):
            group = QGroupBox(qt(key))
            form = QVBoxLayout(group)
            mode = self.modes[name] = QComboBox()
            mode.setAccessibleName(qt(key))
            mode.addItems([qt("qt.text_none"), f"<{name}> … </{name}>",
                           qt("qt.text_rows" if table is None else "qt.paste_lines")])
            mode.setCurrentIndex(int(name in found))
            mode.currentIndexChanged.connect(self._changed)
            form.addWidget(mode)
            row = QHBoxLayout()
            self.bounds[name] = (QSpinBox(), QSpinBox())
            for box, label in zip(self.bounds[name], ("qt.text_first", "qt.text_last")):
                box.setRange(1, len(text) + 1)
                box.setAccessibleName(f"{qt(key)} · {qt(label)}")
                box.valueChanged.connect(self._changed)
                row.addWidget(QLabel(qt(label)))
                row.addWidget(box)
            form.addLayout(row)
            layout.addWidget(group)
        self.target = QComboBox()
        self.target.setAccessibleName(qt("qt.text_target"))
        self.target.addItem(qt("qt.text_linked"), None)
        if self.project:
            for uid, sheet in self.project.info_sheets.items():
                if table is not None and sheet.table != table:
                    continue
                if not sheet.floating and not self.project.sheet_locked(("info", uid)):
                    label = sheet.title + (f" · {sheet.table}" if sheet.table and table is None else "")
                    self.target.addItem(f"{self.target.count()}. {label}", uid)
        self.target.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        layout.addWidget(QLabel(qt("qt.text_target")))
        layout.addWidget(self.target)
        for key in ("qt.text_help", "qt.text_append"):
            note = QLabel(qt(key))
            note.setWordWrap(True)
            note.setMaximumWidth(310)
            layout.addWidget(note)
        layout.addStretch()
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setAccessibleName(qt("qt.text_info"))
        self.preview.setMaximumHeight(150)
        self.target.currentIndexChanged.connect(self._changed)
        self.structured.toggled.connect(self._changed)
        self._changed()

    def _changed(self):
        for name, mode in self.modes.items():
            mode.model().item(1).setEnabled(self.structured.isChecked())
            if not self.structured.isChecked() and mode.currentIndex() == 1:
                mode.setCurrentIndex(0)
            for box in self.bounds[name]:
                box.setEnabled(mode.currentIndex() == 2)
        self.target.setEnabled(any(mode.currentIndex() for mode in self.modes.values()))
        self.changed.emit()

    def selection(self):
        return (self.structured.isChecked(), *(tuple(box.value() for box in self.bounds[name])
                if mode.currentIndex() == 2 else mode.currentIndex() for name, mode in self.modes.items()),
                self.target.currentData())

    def read(self, stem):
        structured, *choices, uid = self.selection()
        ranges = {name: choice if isinstance(choice, tuple) else None for name, choice in zip(_SECTIONS, choices)}
        if any(pair and pair[0] > pair[1] for pair in ranges.values()):
            raise ValueError(qt("qt.text_range_error"))
        blocks, start, data = _preamble(self.text, structured, ranges)
        for name, choice in zip(_SECTIONS, choices):
            if choice == 1 and name not in blocks:
                raise ValueError(qt("qt.text_missing", tag=f"<{name}>"))
            if not choice:
                blocks.pop(name, None)
            elif isinstance(choice, tuple):
                blocks[name] = [(n, v) for n, v in blocks.get(name, ()) if n >= choice[0]]
        if "Title" in blocks and self.table is None:
            titles = [line.strip() for _, line in blocks["Title"] if line.strip()]
            if len(titles) != 1 or len(titles[0]) > MAX_INFO_NAME or "\0" in titles[0]:
                raise ValueError(qt("qt.text_title_error"))
            stem, = titles
        title = self.table or (self.project.unique_title(stem) if self.project else stem)
        summary = qt("qt.text_table", name=title, line=start)
        if "Title" in blocks and self.table is not None:
            summary += "\n" + qt("qt.paste_info_title")
        sheet = None
        if any(choices):
            fields = _constants(blocks.get("Info", ()))
            notes = "\n".join(line for _, line in blocks.get("Notes", ()))
            if uid:
                sheet = self.project.info_sheets[uid]
            elif self.defaults and self.defaults.automatic and self.table is None:
                sheet = self.defaults.linked_sheet(title)
            else:
                sheet = InfoSheet(f"Info · {title}"[:MAX_INFO_NAME], table=title)
            sheet = _merge(sheet, fields, notes, self.project.info_sheets.values() if self.project else ())
            summary += "\n" + sheet.title
            if sheet.fields:
                summary += "\n" + "\n".join(f"{n} = {v}" for n, v in sheet.fields)
            if sheet.notes:
                summary += "\n\n" + qt("qt.text_notes") + "\n" + sheet.notes
        self.preview.setPlainText(summary)
        return data, title, sheet
