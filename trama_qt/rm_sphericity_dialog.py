"""Repeated measures ANOVA in the Qt analysis dialog: the Sphericity correction choice.

The generic dialog draws the fields of ``analisi.workbench.METHODS``: Response, Factors, Subject and Sphericity
correction (None, Geisser–Greenhouse, Huynh-Feldt, Lower bound; a saved recipe that uses the one-way spelling keeps
it, named as a saved recipe). This binding adds what is specific to the method: a note under the choice that says
what it does and does not do, in the active language; the design check of the engine, which runs when the user presses
Run and before the worker starts, so that a design problem names the field to correct; and the English engine
sentences shown in the active language, led by the caption of that field. Recipes keep the canonical English keys
and values.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel

from analisi import rm_sphericity
from analisi.field_error import FieldError
from analisi.i18n import tr

NOTES = {rm_sphericity.NONE: "rm.sphericity.note.none",
         rm_sphericity.CANONICAL: "rm.sphericity.note.gg",
         rm_sphericity.HF: "rm.sphericity.note.hf",
         rm_sphericity.LOWER: "rm.sphericity.note.lower",
         rm_sphericity.LEGACY: "rm.sphericity.note.legacy"}


def result_caption(options, tables):
    """Describe the fit shown in this result, including a frozen or previously calculated result."""
    method = options.get(rm_sphericity.ROUTE_FIELD)
    if method not in (rm_sphericity.AUTO, rm_sphericity.REML):
        return None
    if "Model" in tables:
        caption = tr("rm.result.incomplete" if method == rm_sphericity.AUTO else "rm.result.mixed")
        denominator = tables["Model"].iloc[0]["Denominator df"]
        if denominator in (rm_sphericity.KR, "Satterthwaite"):
            return caption + " " + tr("rm.result.df", method=denominator)
        return caption + " " + tr("rm.result.df_unavailable")
    if method == rm_sphericity.AUTO and "ANOVA" in tables:
        return tr("rm.result.complete")
    return None


def result_hint(tables):
    """Explain missing measurements and a boundary estimate using the displayed fit."""
    model = tables.get("Model")
    if model is None or model.empty:
        return ""
    row = model.iloc[0]
    parts = []
    if row.get("Subject cells missing", 0) > 0:
        parts.append(tr("rm.result.missing_hint", missing=int(row["Subject cells missing"]),
                        used=int(row["Observations used"])))
    variances = tables.get("Variance components")
    if (variances is not None and "Variance" in variances and "Subject random intercept" in variances.index
            and variances.at["Subject random intercept", "Variance"] == 0):
        parts.append(tr("rm.result.zero_intercept_hint"))
    return " ".join(parts)


class SphericityBinding:
    def __init__(self, dialog):
        self.dialog = dialog
        _caption, self.choice, form = dialog.rows[rm_sphericity.FIELD]
        legacy = self.choice.findData(rm_sphericity.LEGACY)
        if legacy >= 0:
            self.choice.setItemText(legacy, tr("rm.sphericity.choice.legacy"))
        self.note = QLabel()
        self.note.setObjectName("muted")
        self.note.setWordWrap(True)
        row, _role = form.getWidgetPosition(self.choice)
        form.insertRow(row + 1, self.note)
        self.method = dialog.controls[rm_sphericity.ROUTE_FIELD][1]
        self.factors = dialog.controls[rm_sphericity.FACTORS][1]
        new_recipe = not dialog.current or dialog.current[0] != rm_sphericity.METHOD or not dialog.current[1]
        for name in (rm_sphericity.MATCHING, rm_sphericity.SUMMARY):
            caption, control, _form = dialog.rows[name]
            control.setAccessibleName(caption.text())
            if new_recipe:
                control.setChecked(True)
        self.factors.itemChanged.connect(self.update_reports)
        self.update_reports()
        self.method.currentIndexChanged.connect(self.update)
        self.choice.currentIndexChanged.connect(self.update)
        self.update()

    def update(self, *_):
        method = self.method.currentData()
        ordinary = method == rm_sphericity.ANOVA
        self.dialog.rows[rm_sphericity.FIELD][0].setVisible(ordinary)
        self.choice.setVisible(ordinary)
        caption, denominator, _form = self.dialog.rows[rm_sphericity.DENOMINATOR]
        caption.setVisible(method == rm_sphericity.REML)
        denominator.setVisible(method == rm_sphericity.REML)
        if ordinary:
            note = NOTES.get(self.choice.currentData(), NOTES[rm_sphericity.CANONICAL])
        else:
            note = "rm.sphericity.note.auto" if method == rm_sphericity.AUTO else "rm.sphericity.note.mixed"
        self.note.setText(tr(note))

    def update_reports(self):
        count = sum(self.factors.item(i).checkState() == Qt.CheckState.Checked
                    for i in range(self.factors.count()))
        for name in (rm_sphericity.MATCHING, rm_sphericity.SUMMARY):
            caption, control, _form = self.dialog.rows[name]
            caption.setEnabled(count == 1)
            control.setEnabled(count == 1)

    def check(self, options):
        """Raise the engine's ``FieldError`` for recipe and worksheet; nothing is fitted here.

        The corrections that need a complete design check it now. None keeps the engine's plain value errors.
        """
        if options.get(rm_sphericity.ROUTE_FIELD, rm_sphericity.ANOVA) != rm_sphericity.ANOVA:
            rm_sphericity.analysis_method(self.dialog.data, options)
            return
        token = rm_sphericity.correction(options, len(options.get(rm_sphericity.FACTORS, ())))
        if token in rm_sphericity.STRICT:
            rm_sphericity.check_design(self.dialog.data, options[rm_sphericity.RESPONSE],
                                       options[rm_sphericity.FACTORS], options[rm_sphericity.SUBJECT])

    @staticmethod
    def message(error, field=None):
        """An engine sentence of this method in the active language; any other message is returned unchanged.

        A dialog reopened after a failed calculation receives the sentence and its field apart.
        """
        if field and not hasattr(error, "field"):
            error = FieldError(field, str(error))
        return rm_sphericity.format_error(error) or str(error)


def attach(dialog):
    """The binding for Repeated measures ANOVA, or None for every other analysis."""
    if dialog.method != rm_sphericity.METHOD or rm_sphericity.FIELD not in dialog.rows:
        return None
    return SphericityBinding(dialog)
