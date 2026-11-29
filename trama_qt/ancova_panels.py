"""Simple slopes and prediction profile panels of the Classic Qt Multifactor ANOVA dialog.

Both panels sit on the *Covariate analyses* page. Each has a switch; while it is off the recipe gains
none of its keys, so an analysis saved before this release keeps the same sheets and numbers. The panels
read the covariates, the model factors and their levels from the dialog as it stands (``context``). Values
of covariates are typed in the units of the worksheet: with an Italian interface the decimal mark is a
comma and the separator a semicolon or a space; in English the decimal mark is a point and the separator a
comma, a semicolon or a space. A covariate that is left empty is held at its reference.
"""
import math
import re

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QSizePolicy, QVBoxLayout, QWidget)

from analisi import ancova_conditional as conditional
from analisi.data import decimal_comma
from analisi.field_error import FieldError
from analisi.i18n import active_language, tr

PERCENT_ERROR = "Enter a confidence percentage greater than 0 and less than 100."


def shown_number(value):
    """Every digit of a stored number, with the decimal mark of the interface language."""
    text = repr(float(value))
    if text.endswith(".0"):
        text = text[:-2]
    return text.replace(".", ",") if active_language() == "it" else text


def shown_list(values):
    separator = "; " if active_language() == "it" else ", "
    return separator.join(shown_number(value) for value in values)


def parse_values(text, field, name):
    """The numbers of a typed list, or a FieldError on ``field`` naming the entry that is not a number."""
    text = text.strip()
    if not text:
        return []
    italian = active_language() == "it"
    numbers = []
    for part in (piece for piece in re.split(r"[;\s]+" if italian else r"[;,\s]+", text) if piece):
        try:
            value = float(decimal_comma(part) if italian else part)
        except ValueError:
            value = math.nan
        if not math.isfinite(value):
            raise FieldError(field, conditional.ERRORS["values_number"].format(name=f"“{name}”", value=f"“{part}”"))
        numbers.append(value)
    return numbers


def percent_text(value, default=conditional.DEFAULT_CONFIDENCE):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        value = default
    text = f"{100 * float(value):.10g}"
    return text.replace(".", ",") if active_language() == "it" else text


def percent_value(text, field):
    try:
        percent = float(decimal_comma(text.strip()))
    except ValueError:
        raise FieldError(field, PERCENT_ERROR) from None
    if not math.isfinite(percent) or not 0 < percent < 100:
        raise FieldError(field, PERCENT_ERROR)
    return percent / 100.0


def note(text="", name=""):
    label = QLabel(text)
    label.setWordWrap(True)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setObjectName(name or "muted")
    return label


class _ColumnList(QListWidget):
    """Enter reaches the dialog's Run button; the list itself does not consume it."""

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            event.ignore()
            return
        super().keyPressEvent(event)


class _Panel(QWidget):
    """Shared structure: a switch, the form, and the context read from the dialog."""

    ENABLED_KEY = ""
    PREFIX = ""

    def __init__(self, saved, caption, help_text, parent=None):
        super().__init__(parent)
        self.saved = saved or {}
        self.context = lambda: ([], [], {})  # covariates, model factors, levels by factor
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        self.layout_ = QVBoxLayout(self)
        self.layout_.setContentsMargins(0, 0, 0, 0)
        self.layout_.setSpacing(6)
        self.enabled = QCheckBox(caption)
        self.enabled.setObjectName(f"{self.PREFIX}Enabled")
        self.enabled.setChecked(self.saved.get(self.ENABLED_KEY) is True)
        self.layout_.addWidget(self.enabled)
        self.help = note(help_text)
        self.layout_.addWidget(self.help)
        self.body = QWidget()
        self.form = QFormLayout(self.body)
        self.form.setContentsMargins(0, 0, 0, 0)
        self.form.setSpacing(6)
        self.form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.layout_.addWidget(self.body)
        self.error_note = note(name=f"{self.PREFIX}Absent")
        self.error_note.hide()
        self.layout_.addWidget(self.error_note)
        self.enabled.toggled.connect(self._sync)

    def _sync(self, *_args):
        self.body.setEnabled(self.enabled.isChecked())

    @staticmethod
    def _combo(name):
        combo = QComboBox()
        combo.setObjectName(name)
        combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        combo.setMinimumContentsLength(14)
        return combo

    @staticmethod
    def _list(name):
        widget = _ColumnList()
        widget.setObjectName(name)
        widget.setMinimumHeight(64)
        widget.setMaximumHeight(120)
        widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        return widget

    @staticmethod
    def _fill_combo(combo, items, current):
        combo.blockSignals(True)
        combo.clear()
        for data, text in items:
            combo.addItem(text, data)
        index = combo.findData(current)
        combo.setCurrentIndex(index if index >= 0 else 0 if items else -1)
        combo.blockSignals(False)

    @staticmethod
    def _fill_checks(widget, names, checked, order):
        widget.blockSignals(True)
        widget.clear()
        for name in list(names) + [kept for kept in order if kept not in names]:
            item = QListWidgetItem(name)
            item.setData(Qt.ItemDataRole.UserRole, name)
            item.setToolTip(name)
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if name in checked else Qt.CheckState.Unchecked)
            widget.addItem(item)
        widget.blockSignals(False)

    @staticmethod
    def _checked(widget, order):
        present = [widget.item(row).data(Qt.ItemDataRole.UserRole) for row in range(widget.count())
                   if widget.item(row).checkState() == Qt.CheckState.Checked]
        ordered = [name for name in order if name in present]
        return ordered + [name for name in present if name not in ordered]

    def _held_rows(self, covariates, target, texts, saved_values, key):
        """One line edit for each covariate other than the target. Typed text is kept across refreshes."""
        while self.held_form.rowCount():
            self.held_form.removeRow(0)
        self.held_edits = {}
        for name in covariates:
            if name == target:
                continue
            edit = QLineEdit()
            edit.setObjectName(f"{self.PREFIX}Held-{name}")
            edit.setPlaceholderText(tr("ancova_ext.panel.reference"))
            if name in texts:
                edit.setText(texts[name])
            elif name in saved_values:
                edit.setText(shown_list(saved_values[name]))
            self.held_edits[name] = edit
            self.held_form.addRow(tr("ancova_ext.panel.held", name=name), edit)

    def _held_values(self, key):
        values = {}
        for name, edit in self.held_edits.items():
            numbers = parse_values(edit.text(), key, name)
            if numbers:
                values[name] = numbers
        return values

    def focus_problem(self, error=None, field=None):
        field = field or getattr(error, "field", None)
        self.enabled.setChecked(True)
        target = self.field_widgets().get(field) or self.enabled
        target.setFocus(Qt.FocusReason.OtherFocusReason)
        if isinstance(target, QLineEdit):
            target.selectAll()
        return True

    def field_widgets(self):
        return {}


class SlopesPanel(_Panel):
    ENABLED_KEY = conditional.SLOPES
    PREFIX = "slopes"

    def __init__(self, saved=None, parent=None):
        super().__init__(saved, tr("ancova_ext.slopes.enabled"), tr("ancova_ext.slopes.help"), parent)
        saved = self.saved
        on = saved.get(conditional.SLOPES) is True
        self._factor_order = [name for name in (saved.get(conditional.SLOPE_FACTORS) or []) if isinstance(name, str)] if on else []
        self._draft = {key: saved.get(key) for key in conditional.SLOPE_KEYS} if on else {}
        self.target = self._combo("slopesCovariate")
        self.form.addRow(tr("ancova_ext.slopes.covariate"), self.target)
        self.factors = self._list("slopesFactors")
        self.form.addRow(tr("ancova_ext.slopes.factors"), self.factors)
        self.held_form = QFormLayout()
        self.held_form.setContentsMargins(0, 0, 0, 0)
        self.held_form.setSpacing(6)
        self.held_edits = {}
        self.held_host = QWidget()
        self.held_host.setLayout(self.held_form)
        self.form.addRow(self.held_host)
        self.comparison = self._combo("slopesComparison")
        self.form.addRow(tr("ancova_ext.slopes.comparison"), self.comparison)
        self.compare_factor = self._combo("slopesCompareFactor")
        self.compare_caption = QLabel(tr("ancova_ext.slopes.compare_factor"))
        self.form.addRow(self.compare_caption, self.compare_factor)
        self.reference_level = self._combo("slopesReferenceLevel")
        self.reference_caption = QLabel(tr("ancova_ext.slopes.reference_level"))
        self.form.addRow(self.reference_caption, self.reference_level)
        self.reverse = QCheckBox(tr("ancova_ext.slopes.reverse"))
        self.reverse.setObjectName("slopesReverse")
        self.reverse.setChecked(bool(self._draft.get(conditional.SLOPE_REVERSE)))
        self.form.addRow(self.reverse)
        self.confidence = QLineEdit(percent_text(self._draft.get(conditional.SLOPE_CONFIDENCE)))
        self.confidence.setObjectName("slopesConfidence")
        self.confidence.setMaximumWidth(96)
        self.form.addRow(tr("ancova_ext.slopes.confidence"), self.confidence)
        self.families = note(tr("ancova_ext.slopes.families"))
        self.layout_.addWidget(self.families)
        self.factors.itemChanged.connect(self._factors_changed)
        self.comparison.currentIndexChanged.connect(self._comparison_changed)
        self.target.currentIndexChanged.connect(self._target_changed)
        self.compare_factor.currentIndexChanged.connect(self._compare_changed)
        self._texts = {}
        self.refresh()
        self._sync()

    def field_widgets(self):
        return {conditional.SLOPE_COVARIATE: self.target, conditional.SLOPE_FACTORS: self.factors,
                conditional.SLOPE_HELD: next(iter(self.held_edits.values()), self.target),
                conditional.SLOPE_COMPARISON: self.comparison, conditional.SLOPE_COMPARE_FACTOR: self.compare_factor,
                conditional.SLOPE_REFERENCE: self.reference_level, conditional.SLOPE_REVERSE: self.reverse,
                conditional.SLOPE_CONFIDENCE: self.confidence, conditional.SLOPES: self.enabled}

    def _remember_texts(self):
        self._texts = {name: edit.text() for name, edit in self.held_edits.items()}

    def refresh(self):
        """Rebuild the choices from the model as the dialog stands. What was chosen is kept while it exists."""
        covariates, model, levels = self.context()
        covariates, model = list(covariates or []), list(model or [])
        self._remember_texts()
        current_target = self.target.currentData() if self.target.count() else self._draft.get(conditional.SLOPE_COVARIATE)
        self._fill_combo(self.target, [(name, name) for name in covariates], current_target)
        checked = set(self._checked(self.factors, self._factor_order)) if self.factors.count() else set(self._factor_order)
        self._fill_checks(self.factors, model, checked, [])
        # An empty model (the dialog before the factors are known) leaves the saved choice alone.
        self._factor_order = [name for name in self._factor_order if name in model or not model] + [
            name for name in self._checked(self.factors, []) if name not in self._factor_order]
        self._held_rows(covariates, self.target.currentData(), self._texts,
                        self._draft.get(conditional.SLOPE_HELD) or {}, conditional.SLOPE_HELD)
        comparison = self.comparison.currentData() if self.comparison.count() else self._draft.get(
            conditional.SLOPE_COMPARISON, conditional.NO_COMPARISON)
        self._fill_combo(self.comparison, [
            (conditional.NO_COMPARISON, tr("ancova_ext.slopes.no_comparison")),
            (conditional.ALL_PAIRS, tr("ancova_ext.slopes.all_pairs")),
            (conditional.VERSUS_REFERENCE, tr("ancova_ext.slopes.versus_reference"))], comparison)
        self._levels = levels or {}
        self._refresh_compare()
        self._sync()

    def _refresh_compare(self):
        chosen = self._checked(self.factors, self._factor_order)
        compare = self.compare_factor.currentData() if self.compare_factor.count() else self._draft.get(
            conditional.SLOPE_COMPARE_FACTOR)
        self._fill_combo(self.compare_factor, [(name, name) for name in chosen], compare)
        factor = self.compare_factor.currentData()
        reference = self.reference_level.currentData() if self.reference_level.count() else self._draft.get(
            conditional.SLOPE_REFERENCE)
        self._fill_combo(self.reference_level, [(level, level) for level in self._levels.get(factor, [])], reference)
        self._sync()

    def _factors_changed(self, item):
        name = item.data(Qt.ItemDataRole.UserRole)
        if item.checkState() == Qt.CheckState.Checked:
            if name not in self._factor_order:
                self._factor_order.append(name)
        else:
            self._factor_order = [kept for kept in self._factor_order if kept != name]
        self._refresh_compare()

    def _target_changed(self, _index):
        self.refresh()

    def _comparison_changed(self, _index):
        self._sync()

    def _compare_changed(self, _index):
        factor = self.compare_factor.currentData()
        self._fill_combo(self.reference_level, [(level, level) for level in self._levels.get(factor, [])],
                         self.reference_level.currentData())

    def _sync(self, *_args):
        on = self.enabled.isChecked()
        self.body.setEnabled(on)
        mode = self.comparison.currentData()
        comparing = mode in (conditional.ALL_PAIRS, conditional.VERSUS_REFERENCE)
        for widget in (self.compare_caption, self.compare_factor, self.reverse):
            widget.setVisible(comparing)
        for widget in (self.reference_caption, self.reference_level):
            widget.setVisible(mode == conditional.VERSUS_REFERENCE)
        self.confidence.setVisible(True)
        self.held_host.setVisible(bool(self.held_edits))

    def values(self):
        """The recipe keys, or nothing while the option is off."""
        if not self.enabled.isChecked():
            return {}
        found = {conditional.SLOPES: True, conditional.SLOPE_COVARIATE: self.target.currentData() or "",
                 conditional.SLOPE_FACTORS: self._checked(self.factors, self._factor_order)}
        held = self._held_values(conditional.SLOPE_HELD)
        if held:
            found[conditional.SLOPE_HELD] = held
        comparison = self.comparison.currentData() or conditional.NO_COMPARISON
        found[conditional.SLOPE_COMPARISON] = comparison
        if comparison != conditional.NO_COMPARISON:
            found[conditional.SLOPE_COMPARE_FACTOR] = self.compare_factor.currentData() or ""
            found[conditional.SLOPE_REVERSE] = self.reverse.isChecked()
            if comparison == conditional.VERSUS_REFERENCE:
                found[conditional.SLOPE_REFERENCE] = self.reference_level.currentData() or ""
        found[conditional.SLOPE_CONFIDENCE] = percent_value(self.confidence.text(), conditional.SLOPE_CONFIDENCE)
        return found


class ProfilePanel(_Panel):
    ENABLED_KEY = conditional.PROFILE
    PREFIX = "profile"

    def __init__(self, saved=None, parent=None):
        super().__init__(saved, tr("ancova_ext.profile.enabled"), tr("ancova_ext.profile.help"), parent)
        saved = self.saved
        on = saved.get(conditional.PROFILE) is True
        self._group_order = [name for name in (saved.get(conditional.PROFILE_GROUPS) or []) if isinstance(name, str)] if on else []
        self._draft = {key: saved.get(key) for key in conditional.PROFILE_KEYS} if on else {}
        self.target = self._combo("profileCovariate")
        self.form.addRow(tr("ancova_ext.profile.covariate"), self.target)
        self.groups = self._list("profileGroups")
        self.form.addRow(tr("ancova_ext.profile.groups"), self.groups)
        self.held_form = QFormLayout()
        self.held_form.setContentsMargins(0, 0, 0, 0)
        self.held_form.setSpacing(6)
        self.held_edits = {}
        self.held_host = QWidget()
        self.held_host.setLayout(self.held_form)
        self.form.addRow(self.held_host)
        self.interval = self._combo("profileInterval")
        self.form.addRow(tr("ancova_ext.profile.interval"), self.interval)
        self._fill_combo(self.interval, [(conditional.MEAN_INTERVAL, tr("ancova_ext.profile.mean_interval")),
                                         (conditional.INDIVIDUAL_INTERVAL, tr("ancova_ext.profile.individual_interval"))],
                         self._draft.get(conditional.PROFILE_INTERVAL, conditional.MEAN_INTERVAL))
        self.observations = QCheckBox(tr("ancova_ext.profile.observations"))
        self.observations.setObjectName("profileObservations")
        self.observations.setChecked(bool(self._draft.get(conditional.PROFILE_OBSERVATIONS)))
        self.form.addRow(self.observations)
        self.points = QLineEdit(str(self._draft.get(conditional.PROFILE_POINTS, conditional.DEFAULT_POINTS)))
        self.points.setObjectName("profilePoints")
        self.points.setMaximumWidth(96)
        self.form.addRow(tr("ancova_ext.profile.points"), self.points)
        self.minimum = QLineEdit("" if self._draft.get(conditional.PROFILE_MINIMUM) is None
                                 else shown_number(self._draft[conditional.PROFILE_MINIMUM]))
        self.minimum.setObjectName("profileMinimum")
        self.minimum.setPlaceholderText(tr("ancova_ext.profile.observed_range"))
        self.maximum = QLineEdit("" if self._draft.get(conditional.PROFILE_MAXIMUM) is None
                                 else shown_number(self._draft[conditional.PROFILE_MAXIMUM]))
        self.maximum.setObjectName("profileMaximum")
        self.maximum.setPlaceholderText(tr("ancova_ext.profile.observed_range"))
        self.form.addRow(tr("ancova_ext.profile.minimum"), self.minimum)
        self.form.addRow(tr("ancova_ext.profile.maximum"), self.maximum)
        self.confidence = QLineEdit(percent_text(self._draft.get(conditional.PROFILE_CONFIDENCE)))
        self.confidence.setObjectName("profileConfidence")
        self.confidence.setMaximumWidth(96)
        self.form.addRow(tr("ancova_ext.profile.confidence"), self.confidence)
        self.linked = QCheckBox(tr("ancova_ext.profile.linked"))
        self.linked.setObjectName("profileLinked")
        self.linked.setChecked(saved.get(conditional.LINKED_PROFILE, True) is not False)
        self.form.addRow(self.linked)
        self.reading = note(tr("ancova_ext.profile.reading"))
        self.layout_.addWidget(self.reading)
        self.groups.itemChanged.connect(self._groups_changed)
        self.target.currentIndexChanged.connect(lambda _index: self.refresh())
        self._texts = {}
        self.refresh()
        self._sync()

    def field_widgets(self):
        return {conditional.PROFILE_COVARIATE: self.target, conditional.PROFILE_GROUPS: self.groups,
                conditional.PROFILE_HELD: next(iter(self.held_edits.values()), self.target),
                conditional.PROFILE_INTERVAL: self.interval, conditional.PROFILE_OBSERVATIONS: self.observations,
                conditional.PROFILE_POINTS: self.points, conditional.PROFILE_MINIMUM: self.minimum,
                conditional.PROFILE_MAXIMUM: self.maximum, conditional.PROFILE_CONFIDENCE: self.confidence,
                conditional.LINKED_PROFILE: self.linked, conditional.PROFILE: self.enabled}

    def refresh(self):
        covariates, model, _levels = self.context()
        covariates, model = list(covariates or []), list(model or [])
        self._texts = {name: edit.text() for name, edit in self.held_edits.items()}
        current = self.target.currentData() if self.target.count() else self._draft.get(conditional.PROFILE_COVARIATE)
        self._fill_combo(self.target, [(name, name) for name in covariates], current)
        checked = set(self._checked(self.groups, self._group_order)) if self.groups.count() else set(self._group_order)
        self._fill_checks(self.groups, model, checked, [])
        self._group_order = [name for name in self._group_order if name in model or not model] + [
            name for name in self._checked(self.groups, []) if name not in self._group_order]
        self._held_rows(covariates, self.target.currentData(), self._texts,
                        self._draft.get(conditional.PROFILE_HELD) or {}, conditional.PROFILE_HELD)
        self._sync()

    def _groups_changed(self, item):
        name = item.data(Qt.ItemDataRole.UserRole)
        if item.checkState() == Qt.CheckState.Checked:
            if name not in self._group_order:
                self._group_order.append(name)
        else:
            self._group_order = [kept for kept in self._group_order if kept != name]

    def _sync(self, *_args):
        self.body.setEnabled(self.enabled.isChecked())
        self.held_host.setVisible(bool(self.held_edits))

    def _optional_number(self, edit, field):
        text = edit.text().strip()
        if not text:
            return None
        numbers = parse_values(text, field, tr("ancova_ext.profile.x_range_name"))
        if len(numbers) != 1:
            raise FieldError(field, conditional.ERRORS["range"])
        return numbers[0]

    def values(self):
        if not self.enabled.isChecked():
            return {}
        found = {conditional.PROFILE: True, conditional.PROFILE_COVARIATE: self.target.currentData() or "",
                 conditional.PROFILE_GROUPS: self._checked(self.groups, self._group_order)}
        held = self._held_values(conditional.PROFILE_HELD)
        if held:
            found[conditional.PROFILE_HELD] = held
        found[conditional.PROFILE_INTERVAL] = self.interval.currentData() or conditional.MEAN_INTERVAL
        found[conditional.PROFILE_OBSERVATIONS] = self.observations.isChecked()
        try:
            points = int(self.points.text().strip())
        except ValueError:
            raise FieldError(conditional.PROFILE_POINTS,
                             conditional.ERRORS["points"].format(limit=conditional.MAX_POINTS)) from None
        found[conditional.PROFILE_POINTS] = points
        for key, edit in ((conditional.PROFILE_MINIMUM, self.minimum), (conditional.PROFILE_MAXIMUM, self.maximum)):
            value = self._optional_number(edit, key)
            if value is not None:
                found[key] = value
        found[conditional.PROFILE_CONFIDENCE] = percent_value(self.confidence.text(), conditional.PROFILE_CONFIDENCE)
        if self.linked.isChecked():
            found[conditional.LINKED_PROFILE] = True
        return found


__all__ = ["PERCENT_ERROR", "ProfilePanel", "SlopesPanel", "parse_values", "percent_text", "percent_value",
           "shown_list", "shown_number"]
