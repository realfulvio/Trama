"""XY traces per replicate in the Qt analysis dialog.

Two pages hold the recipe. Data: the X column and the replicate subcolumns, one checkable entry each, named by the
data set and the position of the subcolumn (Y1, Y2, …) with the title written in the worksheet after it, because two
subcolumns can share a title. Options: how traces are drawn and which legend entries are shown. A worksheet that
cannot be drawn (summary values, a single subcolumn per data set, not an XY sheet) shows why in an info banner.

Subcolumns are stored by their column identity, so the dialog finds them again after a rename or a move; a checked
subcolumn that was deleted stays in the list as missing until it is unchecked.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QAbstractItemView, QLabel, QListWidget, QListWidgetItem

from analisi import replicate_traces as engine
from analisi.i18n import tr, translate_message, ui
from analisi.worksheet_column_identity import COLUMN_IDS, current_ids

from .multinomial_dialog import _caption, _combo, _note, _select, _stretch

PAGES = (("variables", "xytraces.tab.data"), ("options", "xytraces.tab.options"))
TOKEN = Qt.ItemDataRole.UserRole
NAME = Qt.ItemDataRole.UserRole + 1


def entry_caption(item):
    """``Controllo · Y2`` or ``Controllo · Y2 — Mattina`` when the worksheet gives the subcolumn a title."""
    if item.title:
        return tr("xytraces.caption.titled", series=item.series, subcolumn=item.key, title=item.title)
    return tr("xytraces.caption.subcolumn", series=item.series, subcolumn=item.key)


def _ids(frame):
    if COLUMN_IDS in frame.attrs:
        return {name: frame.attrs[COLUMN_IDS].get(name) or f"name:{name}" for name in frame.columns}
    return current_ids(frame)


def _checklist(name, accessible):
    box = QListWidget()
    box.setObjectName(name)
    box.setAccessibleName(accessible)
    box.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    box.setMinimumHeight(140)
    return box


class ReplicateTracesEditor:
    """Binds the recipe fields of an AnalysisDialog: pages, values, checks, focus and messages."""

    def __init__(self, dialog, pages, saved):
        self.dialog = dialog
        self.data = dialog.data
        self.layout = engine.layout(self.data)
        if not isinstance(saved.get(engine.REPLICATES), list):
            saved = {**engine.defaults(self.data), **{key: value for key, value in saved.items()
                                                     if key in (engine.DRAW,)}}
        self.saved = saved
        data_form, options_form = pages["variables"], pages["options"]
        self.forms = {}

        def row(form, name, widget):
            caption = _caption(tr(engine.LABEL_KEYS[name]))
            widget.setAccessibleName(tr(engine.LABEL_KEYS[name]))
            caption.setBuddy(widget)
            form.addRow(caption, widget)
            self.forms[name] = (form, widget)

        # ---- Data
        self.banner = QLabel()
        self.banner.setObjectName("infoBanner")
        self.banner.setWordWrap(True)
        self.banner.setTextFormat(Qt.TextFormat.PlainText)
        problem = self.layout.problem
        self.banner.setText(tr(f"xytraces.note.{'unavailable' if problem == 'not_xy' else problem}") if problem else "")
        self.banner.setVisible(bool(problem))
        data_form.addRow(self.banner)
        data_form.addRow(_note(tr("xytraces.note.data")))
        ids = _ids(self.data)
        self.x = _combo("xytracesX")
        for name in self.layout.x[:1]:
            self.x.addItem(name, ids.get(name))
        saved_x = saved.get(engine.X_ID)
        if saved_x is None and saved.get(engine.X) in ids:
            saved_x = ids[saved[engine.X]]
        _select(self.x, saved_x, missing=lambda _token: tr("xytraces.caption.missing", name=saved.get(engine.X, "X")))
        self.x_names = {ids.get(name): name for name in self.layout.x[:1]}
        if self.x.currentData() not in self.x_names and saved.get(engine.X):
            self.x_names[self.x.currentData()] = saved[engine.X]
        row(data_form, engine.X, self.x)

        self.replicates = _checklist("xytracesReplicates", tr(engine.LABEL_KEYS[engine.REPLICATES]))
        chosen = {entry.get("id"): entry.get("name") for entry in saved.get(engine.REPLICATES, ())
                  if isinstance(entry, dict)}
        present = set()
        for item in self.layout.subcolumns:
            entry = QListWidgetItem(entry_caption(item))
            entry.setData(TOKEN, item.token)
            entry.setData(NAME, item.name)
            entry.setToolTip(item.name)
            entry.setFlags(entry.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            entry.setCheckState(Qt.CheckState.Checked if item.token in chosen else Qt.CheckState.Unchecked)
            self.replicates.addItem(entry)
            present.add(item.token)
        for token, name in chosen.items():
            if token in present or not isinstance(token, str) or not isinstance(name, str):
                continue
            entry = QListWidgetItem(tr("xytraces.caption.missing", name=name))
            entry.setData(TOKEN, token)
            entry.setData(NAME, name)
            entry.setFlags(entry.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            entry.setCheckState(Qt.CheckState.Checked)
            self.replicates.addItem(entry)
        row(data_form, engine.REPLICATES, self.replicates)
        data_form.addRow(_note(tr("xytraces.note.names")))

        # ---- Options
        self.draw = _combo("xytracesDraw")
        for choice in engine.DRAWS:
            self.draw.addItem(tr(engine.CHOICE_KEYS[choice]), choice)
        _select(self.draw, saved.get(engine.DRAW, engine.POINTS_AND_LINES))
        row(options_form, engine.DRAW, self.draw)
        self.legend = _checklist("xytracesLegend", tr(engine.LABEL_KEYS[engine.HIDDEN]))
        self.hidden = set(saved.get(engine.HIDDEN) or ())
        row(options_form, engine.HIDDEN, self.legend)
        options_form.addRow(_note(tr("xytraces.note.options")))
        for form in (data_form, options_form):
            _stretch(form)
        self._fill_legend()

        self.x.currentIndexChanged.connect(lambda _index: self.dialog.clear_field_error(engine.X))
        self.replicates.itemChanged.connect(self._replicates_changed)
        self.legend.itemChanged.connect(self._legend_changed)
        self.draw.currentIndexChanged.connect(lambda _index: self.dialog.clear_field_error(engine.DRAW))

    # -- reactions -----------------------------------------------------------------------------------------------
    def _checked(self):
        return [self.replicates.item(row) for row in range(self.replicates.count())
                if self.replicates.item(row).checkState() == Qt.CheckState.Checked]

    def _fill_legend(self):
        self.legend.blockSignals(True)
        self.legend.clear()
        for source in self._checked():
            entry = QListWidgetItem(source.text())
            entry.setData(TOKEN, source.data(TOKEN))
            entry.setFlags(entry.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            entry.setCheckState(Qt.CheckState.Unchecked if source.data(TOKEN) in self.hidden
                                else Qt.CheckState.Checked)
            self.legend.addItem(entry)
        self.legend.blockSignals(False)

    def _replicates_changed(self, _item):
        self.dialog.clear_field_error(engine.REPLICATES)
        self._fill_legend()

    def _legend_changed(self, item):
        token = item.data(TOKEN)
        if item.checkState() == Qt.CheckState.Checked:
            self.hidden.discard(token)
        else:
            self.hidden.add(token)
        self.dialog.clear_field_error(engine.HIDDEN)

    # -- values --------------------------------------------------------------------------------------------------
    def options(self):
        token = self.x.currentData()
        options = {engine.X: self.x_names.get(token) or (self.layout.x[0] if self.layout.x else ""),
                   engine.X_ID: token,
                   engine.REPLICATES: [{"id": item.data(TOKEN), "name": item.data(NAME)} for item in self._checked()],
                   engine.DRAW: self.draw.currentData() or engine.POINTS_AND_LINES}
        chosen = {entry["id"] for entry in options[engine.REPLICATES]}
        options[engine.HIDDEN] = [token for token in (self.legend.item(row).data(TOKEN)
                                                      for row in range(self.legend.count()))
                                  if token in self.hidden and token in chosen]
        return options

    def check(self, options):
        """The recipe resolved against the worksheet; nothing is drawn here."""
        engine.plan(self.data, options)

    # -- errors --------------------------------------------------------------------------------------------------
    def focus(self, field, error=None):
        target = self.forms.get(field)
        if target is None:
            return False
        form, widget = target
        tabs = self.dialog.tabs
        for index in range(tabs.count()):
            scroll = tabs.widget(index)
            if scroll.widget().layout() is form:
                tabs.setCurrentIndex(index)
                scroll.ensureWidgetVisible(widget)
                break
        widget.setFocus()
        return True


def attach(dialog, pages, saved):
    """The editor when the dialog shows XY traces per replicate, else None."""
    if dialog.method != engine.METHOD:
        return None
    return ReplicateTracesEditor(dialog, pages, saved)


def message(error, field=None):
    """An engine message in the active language."""
    shown = translate_message(error, engine.ERROR_PREFIX)
    return ui(shown) if shown == str(error) else shown


def notice(text):
    """A notice of the graph page in the active language."""
    return translate_message(text, engine.NOTICE_PREFIX)


def page_specs():
    return tuple((key, tr(caption)) for key, caption in PAGES)


__all__ = ["ReplicateTracesEditor", "attach", "message", "notice", "page_specs", "entry_caption"]
