"""Covariates on the model page of the Classic Qt multifactor ANOVA dialog.

Nothing is written into the recipe until at least one numeric column is checked. An empty reference
uses the mean of the rows the fit will use; a typed number is stored as that reference. The note
says which model options this release does not calculate, and when a reference leaves the observed
range.

With one or two covariates the panel also lists the interaction terms that can be added: covariate by
factor, covariate by two factors (when the factor interaction is in the model) and covariate by
covariate. The list is the effective one. Ticking a term ticks the lower terms it needs (strong
hierarchy) and a lower term cannot be unticked while a higher term that needs it is ticked; the note
says why. Names are literal column titles, never read as a formula.
"""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QSizePolicy, QVBoxLayout, QWidget)

from analisi.anova_covariates import (COVARIATES, ERRORS, MAX_TERM_COVARIATES, REFERENCES, TERM_COVARIATES,
                                      TERM_FACTORS, TERMS, preview, term_label)
from analisi.data import decimal_comma
from analisi.field_error import FieldError
from analisi.i18n import active_language, tr


class _ColumnList(QListWidget):
    """Enter reaches the dialog's Run button; the list itself does not consume it."""

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            event.ignore()
            return
        super().keyPressEvent(event)


class CovariatePanel(QWidget):
    """The covariate columns and one reference field for each column that is checked."""

    changed = Signal()  # the checked covariates or the terms changed

    def __init__(self, data, saved=None, parent=None):
        super().__init__(parent)
        saved = saved or {}
        self.data = data
        self._saved = [name for name in (saved.get(COVARIATES) or []) if isinstance(name, str)]
        stored = saved.get(REFERENCES) or {}
        self._saved_refs = {name: stored[name] for name in self._saved if isinstance(stored, dict) and name in stored}
        self._offered = None
        self._response, self._factors, self._pairs = None, [], []
        self._saved_terms = self._read_terms(saved.get(TERMS))
        self._term_keys = {}
        self.edits = {}
        self.captions = {}
        self.holders = {}

        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.columns = _ColumnList()
        self.columns.setObjectName("covariateColumns")
        self.columns.itemChanged.connect(self._toggled)
        layout.addWidget(self.columns)
        self.references = QWidget()
        self.reference_form = QFormLayout(self.references)
        self.reference_form.setContentsMargins(0, 0, 0, 0)
        self.reference_form.setSpacing(4)
        layout.addWidget(self.references)
        self.note = QLabel()
        self.note.setObjectName("infoBanner")
        self.note.setWordWrap(True)
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.note)
        self.note.hide()
        self.references.hide()
        self.terms_caption = QLabel(tr("anova.covariate.terms"))
        self.terms_caption.setObjectName("muted")
        self.terms_caption.setWordWrap(True)
        layout.addWidget(self.terms_caption)
        self.terms = _ColumnList()
        self.terms.setObjectName("covariateTerms")
        self.terms.setMinimumHeight(48)
        self.terms.setMaximumHeight(160)
        self.terms.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.terms.itemChanged.connect(self._term_toggled)
        layout.addWidget(self.terms)
        self.terms_note = QLabel()
        self.terms_note.setObjectName("infoBanner")
        self.terms_note.setWordWrap(True)
        self.terms_note.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.terms_note)
        self.terms_caption.hide()
        self.terms.hide()
        self.terms_note.hide()

    @staticmethod
    def _read_terms(saved):
        """Saved ``Covariate terms`` as ``(covariates, factors)`` tuples; anything malformed is left out."""
        found = []
        for item in saved if isinstance(saved, (list, tuple)) else ():
            if not isinstance(item, dict):
                continue
            covariates, factors = item.get(TERM_COVARIATES), item.get(TERM_FACTORS) or []
            if (isinstance(covariates, (list, tuple)) and isinstance(factors, (list, tuple))
                    and all(isinstance(name, str) for name in (*covariates, *factors))):
                found.append((tuple(covariates), tuple(factors)))
        return found

    def set_roles(self, response, factors, pairs=None):
        """Offer the numeric columns that are neither the response nor a model factor.

        ``pairs`` lists the two-factor interactions that the model has (tuples of factor names).
        """
        factors = [name for name in factors if isinstance(name, str)]
        pairs = [tuple(pair) for pair in (pairs or [])]
        numeric = [str(name) for name in self.data.select_dtypes(include="number").columns]
        offered = [name for name in numeric if name != response and name not in factors]
        if (offered == self._offered and response == self._response and factors == self._factors
                and pairs == self._pairs):
            self._refresh_note()
            return
        self._pairs = pairs
        checked = set(self.checked()) if self._offered is not None else set(self._saved)
        texts = {name: self.edits[name].text() for name in self.edits}
        self._offered, self._response, self._factors = offered, response, factors
        self.columns.blockSignals(True)
        self.columns.clear()
        while self.reference_form.rowCount():
            self.reference_form.removeRow(0)
        self.edits.clear()
        self.captions.clear()
        self.holders.clear()
        for name in offered:
            item = QListWidgetItem(name)
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if name in checked else Qt.CheckState.Unchecked)
            self.columns.addItem(item)
            edit = QLineEdit()
            edit.setObjectName(f"covariateReference-{name}")
            if name in texts:
                edit.setText(texts[name])
            elif name in self._saved_refs and not isinstance(self._saved_refs[name], bool):
                shown = format(float(self._saved_refs[name]), ".12g")
                edit.setText(shown.replace(".", ",") if active_language() == "it" else shown)
            caption = QLabel()
            caption.setObjectName("muted")
            caption.setWordWrap(True)
            edit.textChanged.connect(lambda _text, column=name: self._refresh_note(column))
            row = QHBoxLayout()
            holder = QWidget()
            holder.setLayout(row)
            row.setContentsMargins(0, 0, 0, 0)
            row.addWidget(edit, 1)
            row.addWidget(caption, 2)
            self.reference_form.addRow(tr("anova.covariate.reference_caption", name=name), holder)
            self.edits[name] = edit
            self.captions[name] = caption
            self.holders[name] = holder
        self.columns.setMaximumHeight(max(72, min(160, 24 * max(len(offered), 1) + 8)))
        self.columns.blockSignals(False)
        self._toggled()

    def checked(self):
        return [self.columns.item(row).text() for row in range(self.columns.count())
                if self.columns.item(row).checkState() == Qt.CheckState.Checked]

    def values(self):
        """Recipe keys, or nothing when no covariate is checked."""
        chosen = self.checked()
        if not chosen:
            return {}
        references = {}
        for name in chosen:
            text = self.edits[name].text().strip() if name in self.edits else ""
            if not text:
                continue
            try:
                number = float(decimal_comma(text))
            except ValueError:
                raise FieldError(COVARIATES, ERRORS["reference"].format(name=name)) from None
            if number != number or number in (float("inf"), float("-inf")):
                raise FieldError(COVARIATES, ERRORS["reference"].format(name=name))
            references[name] = number
        found = {COVARIATES: chosen}
        if references:
            found[REFERENCES] = references
        terms = self.term_values() if len(chosen) <= MAX_TERM_COVARIATES else []
        if terms:
            found[TERMS] = terms
        return found

    def focus_problem(self, _error=None, field=None):
        if field == TERMS and self.terms.isVisible():
            self.terms.setFocus()
        else:
            self.columns.setFocus()
        return True

    def _toggled(self, _item=None):
        self._refresh_terms()
        chosen = set(self.checked())
        for name, holder in self.holders.items():
            self.reference_form.setRowVisible(holder, name in chosen)
        self.references.setVisible(bool(chosen))
        self._refresh_note()
        self.changed.emit()

    # -- interaction terms -----------------------------------------------------------------------------
    def candidates(self):
        """The interaction terms that the checked covariates and the model factors allow, lowest first."""
        chosen = self.checked()
        if not chosen or len(chosen) > MAX_TERM_COVARIATES:
            return []
        found = []
        for covariate in chosen:
            found.extend(((covariate,), (factor,)) for factor in self._factors)
        for covariate in chosen:
            for pair in self._pairs:
                if all(name in self._factors for name in pair):
                    found.append(((covariate,), tuple(pair)))
        if len(chosen) == 2:
            found.append((tuple(chosen), ()))
        return found

    @staticmethod
    def _needs(term):
        """The terms a term needs by strong hierarchy."""
        covariates, factors = term
        if len(covariates) == 1 and len(factors) == 2:
            return [(covariates, (factor,)) for factor in factors]
        return []

    def _checked_terms(self):
        return [term for row, term in self._term_keys.items()
                if self.terms.item(row).checkState() == Qt.CheckState.Checked]

    def _refresh_terms(self):
        keep = set(self._checked_terms()) if self._term_keys else set(self._saved_terms)
        offered = self.candidates()
        self.terms.blockSignals(True)
        self.terms.clear()
        self._term_keys = {}
        for row, term in enumerate(offered):
            item = QListWidgetItem(term_label(*term))
            item.setToolTip(item.text())
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if term in keep else Qt.CheckState.Unchecked)
            self.terms.addItem(item)
            self._term_keys[row] = term
        self.terms.setMaximumHeight(max(48, min(160, 24 * max(len(offered), 1) + 8)))
        self.terms.blockSignals(False)
        lost = [term for term in keep if term not in offered]
        visible = bool(offered)
        for widget in (self.terms_caption, self.terms):
            widget.setVisible(visible)
        self._show_terms_note(lost=lost if visible or lost else [])

    def _show_terms_note(self, text=None, lost=()):
        if text is None and lost:
            text = tr("anova.covariate.terms.lost", terms=", ".join(term_label(*term) for term in lost))
        if text:
            self.terms_note.setText(text)
            self.terms_note.show()
        else:
            self.terms_note.hide()

    def _term_toggled(self, item):
        row = self.terms.row(item)
        term = self._term_keys.get(row)
        if term is None:
            return
        self.terms.blockSignals(True)
        try:
            checked_now = item.checkState() == Qt.CheckState.Checked
            index = {value: key for key, value in self._term_keys.items()}
            if checked_now:
                for needed in self._needs(term):
                    if needed in index:
                        self.terms.item(index[needed]).setCheckState(Qt.CheckState.Checked)
                self._show_terms_note(text="")
            else:
                dependents = [other for other in self._checked_terms() if term in self._needs(other)]
                if dependents:
                    item.setCheckState(Qt.CheckState.Checked)
                    self._show_terms_note(text=tr("anova.covariate.terms.needed", term=term_label(*term),
                                                  needed_by=", ".join(term_label(*d) for d in dependents)))
                else:
                    self._show_terms_note(text="")
        finally:
            self.terms.blockSignals(False)

    def term_values(self):
        """``Covariate terms`` of the recipe: ticked terms, lowest first, in the order of the covariates."""
        return [{TERM_COVARIATES: list(covariates), TERM_FACTORS: list(factors)}
                for covariates, factors in self._checked_terms()]

    def _refresh_note(self, _name=None):
        chosen = self.checked()
        if not chosen:
            self.note.hide()
            return
        try:
            typed = self.values().get(REFERENCES, {})
        except FieldError:
            typed = {}
        shown = preview(self.data, self._response, self._factors, chosen, typed)
        lines = [tr("anova.covariate.note.limits"), tr("anova.covariate.note.range")]
        if self._term_keys and any(term for term in self._checked_terms()):
            lines.append(tr("anova.covariate.note.interactions"))
        details = {row["name"]: row for row in shown} if shown else {}
        for name in chosen:
            row = details.get(name)
            caption = self.captions.get(name)
            if row is None or caption is None:
                continue
            if row["source"] == "Explicit":
                text = tr("anova.covariate.explicit", value=format(row["reference"], ".8g"))
            else:
                text = tr("anova.covariate.mean", value=format(row["mean"], ".8g"))
            if row["outside"]:
                text = f"{text} {tr('anova.covariate.outside')}"
            cells = [part for part in row["cells"].split("; ") if part]
            if cells:
                text = f"{text} {tr('anova.covariate.cells', count=len(cells))}"
            caption.setText(text)
        self.note.setText("\n".join(lines))
        self.note.show()
