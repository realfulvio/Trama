"""Resolve the right worksheet of a join in either desktop interface."""
from . import (canonical_correlation, cox_validation, firth_logit, hurdle_count, kmeans_new_observations, multinomial_logit,
               pca_supplementary, quantile_regression, worksheet_join)
from . import multinomial_validation, pls_regression, ridge_logit
from . import elastic_net
from . import enet_logit
from . import huber_regression
from . import lda, qda, rda
from .field_error import FieldError
from .legacy_restore import BINARY_GRAPH_COLLECTION, BINARY_LAYOUT_COLLECTION, SAVED_BINARY_RESULT


def side_title(method, options):
    """The exact title of the second worksheet an analysis reads: the right sheet of a join, the prediction sheet of a
    multinomial model, the supplementary observations of a PCA, the new observations of a K-means fit. None for every
    other analysis, and when no sheet is chosen."""
    if method == worksheet_join.METHOD:
        return worksheet_join.right_title(options)
    if method in (multinomial_logit.METHOD, firth_logit.METHOD, hurdle_count.METHOD, quantile_regression.METHOD):
        return multinomial_logit.prediction_title(options)
    if method == pca_supplementary.METHOD:
        return pca_supplementary.sheet_title(options)
    if method == kmeans_new_observations.METHOD:
        return kmeans_new_observations.sheet_title(options)
    if method == canonical_correlation.METHOD:
        return canonical_correlation.sheet_title(options)
    if method == pls_regression.METHOD:
        return pls_regression.sheet_title(options)
    if method == ridge_logit.METHOD:
        return ridge_logit.sheet_title(options)
    if method == elastic_net.METHOD:
        return elastic_net.sheet_title(options)
    if method == enet_logit.METHOD:
        return enet_logit.sheet_title(options)
    if method == huber_regression.METHOD:
        return huber_regression.sheet_title(options)
    if method in (lda.METHOD, qda.METHOD, rda.METHOD):
        return lda.sheet_title(options)
    if method == cox_validation.METHOD:
        return cox_validation.sheet_title(options)
    return None


def side_titles(method, options):
    """Every other worksheet an analysis reads: ``side_title`` and, for a multinomial model validated on an external
    worksheet, that worksheet as well."""
    titles = [side_title(method, options)]
    if method == multinomial_logit.METHOD:
        titles.append(multinomial_validation.sheet_title(options))
    return tuple(dict.fromkeys(title for title in titles if title))


def side_references(method, options):
    """(recipe field, exact title) of every other worksheet an analysis reads, for renaming and copying."""
    found = []
    title, name = side_title(method, options), side_field(method)
    if title and name:
        found.append((name, title))
    if method == multinomial_logit.METHOD and (validation := multinomial_validation.sheet_title(options)):
        found.append((multinomial_validation.SHEET, validation))
    return found


def side_field(method):
    """The recipe field that holds ``side_title``."""
    return {worksheet_join.METHOD: worksheet_join.RIGHT_SHEET,
            multinomial_logit.METHOD: multinomial_logit.PREDICT_SHEET,
            firth_logit.METHOD: firth_logit.PREDICT_SHEET,
            quantile_regression.METHOD: quantile_regression.PREDICT_SHEET,
            hurdle_count.METHOD: hurdle_count.PREDICT_SHEET,
            pca_supplementary.METHOD: pca_supplementary.SHEET,
            kmeans_new_observations.METHOD: kmeans_new_observations.SHEET,
            canonical_correlation.METHOD: canonical_correlation.SHEET,
            pls_regression.METHOD: pls_regression.SHEET,
            ridge_logit.METHOD: ridge_logit.SHEET,
            elastic_net.METHOD: elastic_net.SHEET,
            enet_logit.METHOD: enet_logit.SHEET,
            huber_regression.METHOD: huber_regression.SHEET,
            lda.METHOD: lda.SHEET,
            qda.METHOD: lda.SHEET,
            rda.METHOD: lda.SHEET,
            cox_validation.METHOD: cox_validation.SHEET}.get(method)


def stored_legacy_view(dataset):
    return (dataset.table_format in {BINARY_GRAPH_COLLECTION, BINARY_LAYOUT_COLLECTION}
            or any(method == SAVED_BINARY_RESULT for method, _ in dataset.analyses))


class WorksheetJoinSources:
    def join_sources(self, title, source=None):
        """The worksheets a join of ``title`` can read on the right, with their columns: the native data
        sheets of this project except the left one (a join of a result table may read its own data sheet)."""
        return {name: [*dataset.raw.columns, *dataset.formulas] for name, dataset in self.tables.items()
                if not stored_legacy_view(dataset) and (source is not None or name != title)}

    def join_problem(self, run):
        """Why the right worksheet of a join cannot be read, as a FieldError on Join right sheet, or None.
        The exact title is the identity of the sheet: a missing one is never replaced by another."""
        title = worksheet_join.right_title(run.options)
        if title is None or title not in self.tables:
            return worksheet_join.missing_source(title)
        if stored_legacy_view(self.tables[title]):
            return worksheet_join.view_source(title)
        if run.source is None and title == run.title:
            return worksheet_join.same_source(title)
        return None

    def prediction_problem(self, run):
        """Why the prediction worksheet of a multinomial or Firth logistic model cannot be read, or None: the exact
        title is the identity of the sheet, and a missing one is never replaced by another."""
        engine = {firth_logit.METHOD: firth_logit,
                  hurdle_count.METHOD: hurdle_count,
                  quantile_regression.METHOD: quantile_regression}.get(run.method, multinomial_logit)
        title = multinomial_logit.prediction_title(run.options)
        if title is None:
            return None
        if title not in self.tables or stored_legacy_view(self.tables[title]):
            return FieldError(engine.PREDICT_SHEET, engine.message("predict_missing", name=title))
        if run.source is None and title == run.title:
            return FieldError(engine.PREDICT_SHEET, engine.message("predict_same", name=title))
        return None

    def supplementary_problem(self, run):
        """Why the worksheet of the supplementary observations of a PCA cannot be read, or None. The exact title is
        the identity of the sheet: a missing one is never replaced by another, the dialog asks for a new map."""
        title = pca_supplementary.sheet_title(run.options)
        if title is None:
            return None
        if title not in self.tables or stored_legacy_view(self.tables[title]):
            return FieldError(pca_supplementary.SHEET, pca_supplementary.message("sheet_missing", name=title))
        if run.source is None and title == run.title:
            return FieldError(pca_supplementary.SHEET, pca_supplementary.message("sheet_same", name=title))
        return None

    def new_observations_problem(self, run):
        """Why the worksheet of the new observations of a K-means fit cannot be read, or None. The exact title is the
        identity of the sheet: a missing one is never replaced by another, the dialog asks for a new map."""
        title = kmeans_new_observations.sheet_title(run.options)
        if title is None:
            return None
        if title not in self.tables or stored_legacy_view(self.tables[title]):
            return FieldError(kmeans_new_observations.SHEET,
                              kmeans_new_observations.message("sheet_missing", name=title))
        if run.source is None and title == run.title:
            return FieldError(kmeans_new_observations.SHEET, kmeans_new_observations.message("sheet_same", name=title))
        return None

    def projection_problem(self, run):
        """Why the projection worksheet of a canonical correlation cannot be read, or None. The exact title is the
        identity of the sheet: a missing one is never replaced by another."""
        title = canonical_correlation.sheet_title(run.options)
        if title is None:
            return None
        if title not in self.tables or stored_legacy_view(self.tables[title]):
            return FieldError(canonical_correlation.SHEET, canonical_correlation.message("sheet_missing", name=title))
        if run.source is None and title == run.title:
            return FieldError(canonical_correlation.SHEET, canonical_correlation.message("sheet_same", name=title))
        return None

    def pls_prediction_problem(self, run):
        """Why the prediction worksheet of a PLS regression cannot be read, or None. The exact title is the identity of
        the sheet: a missing one is never replaced by another."""
        title = pls_regression.sheet_title(run.options)
        if title is None:
            return None
        if title not in self.tables or stored_legacy_view(self.tables[title]):
            return FieldError(pls_regression.SHEET, pls_regression.message("sheet_missing", name=title))
        if run.source is None and title == run.title:
            return FieldError(pls_regression.SHEET, pls_regression.message("sheet_same", name=title))
        return None

    def ridge_logit_prediction_problem(self, run):
        """Why the prediction worksheet of a binary ridge logistic regression cannot be read, or None. The exact title is
        the identity of the sheet: a missing one is never replaced by another."""
        title = ridge_logit.sheet_title(run.options)
        if title is None:
            return None
        if title not in self.tables or stored_legacy_view(self.tables[title]):
            return FieldError(ridge_logit.SHEET, ridge_logit.message("sheet_missing", name=title))
        if run.source is None and title == run.title:
            return FieldError(ridge_logit.SHEET, ridge_logit.message("sheet_same", name=title))
        return None

    def elastic_net_prediction_problem(self, run):
        """Why the prediction worksheet of an elastic net regression cannot be read, or None. A missing sheet is a
        ``MissingSheet``: the analysis keeps its fit and marks the external predictions obsolete."""
        title = elastic_net.sheet_title(run.options)
        if title is None:
            return None
        if title not in self.tables or stored_legacy_view(self.tables[title]):
            return elastic_net.missing_sheet(title)
        if run.source is None and title == run.title:
            return FieldError(elastic_net.SHEET, elastic_net.message("sheet_same", name=title))
        return None

    def enet_logit_prediction_problem(self, run):
        """Why the prediction worksheet of a binary elastic net logistic regression cannot be read, or None. A missing
        sheet is a ``MissingSheet``: the analysis keeps its fit and marks the external predictions obsolete. The exact
        title is the identity of the sheet: a missing one is never replaced by another."""
        title = enet_logit.sheet_title(run.options)
        if title is None:
            return None
        if title not in self.tables or stored_legacy_view(self.tables[title]):
            return enet_logit.missing_sheet(title)
        if run.source is None and title == run.title:
            return FieldError(enet_logit.SHEET, enet_logit.message("sheet_same", name=title))
        return None

    def huber_prediction_problem(self, run):
        """Why the prediction worksheet of a Huber robust regression cannot be read, or None. A missing sheet is a
        ``MissingSheet``: the analysis keeps its fit and marks the external predictions obsolete. The exact title is
        the identity of the sheet: a missing one is never replaced by another."""
        title = huber_regression.sheet_title(run.options)
        if title is None:
            return None
        if title not in self.tables or stored_legacy_view(self.tables[title]):
            return huber_regression.missing_sheet(title)
        if run.source is None and title == run.title:
            return FieldError(huber_regression.SHEET, huber_regression.message("sheet_same", name=title))
        return None

    def lda_prediction_problem(self, run):
        """Why the worksheet of the new cases of a linear discriminant analysis cannot be read, or None. A missing
        sheet is a ``MissingSheet``: the analysis keeps its model and classifies no new case. The exact title is the
        identity of the sheet: a missing one is never replaced by another."""
        title = lda.sheet_title(run.options)
        if title is None:
            return None
        if title not in self.tables or stored_legacy_view(self.tables[title]):
            return lda.missing_sheet(title)
        if run.source is None and title == run.title:
            return FieldError(lda.SHEET, lda.message("sheet_same", name=title))
        return None

    def validation_problem(self, run):
        """Why the validation worksheet of a Cox regression cannot be read, or None. The exact title is the identity
        of the sheet: a missing one is never replaced by another, the dialog asks for a new map."""
        title = cox_validation.sheet_title(run.options)
        if title is None:
            return None
        if title not in self.tables or stored_legacy_view(self.tables[title]):
            return FieldError(cox_validation.SHEET, cox_validation.message("sheet_missing", name=title))
        if run.source is None and title == run.title:
            return FieldError(cox_validation.SHEET, cox_validation.message("sheet_same", name=title))
        return None

    def external_validation_problem(self, run):
        """Why the external validation worksheet of a multinomial model cannot be read, or None. The exact title is the
        identity of the sheet: a missing one is never replaced by another, the dialog asks for a new map."""
        title = multinomial_validation.sheet_title(run.options)
        if title is None:
            return None
        if title not in self.tables or stored_legacy_view(self.tables[title]):
            return FieldError(multinomial_validation.SHEET, multinomial_validation.message("sheet_missing", name=title))
        if run.source is None and title == run.title:
            return FieldError(multinomial_validation.SHEET, multinomial_validation.message("sheet_same", name=title))
        return None

    def join_data(self, run):
        """The evaluated second worksheet of an analysis (excluded cells blank), read on the window thread so the
        worker gets a consistent copy: the right sheet of a join or the prediction sheet of a multinomial model. The
        FieldError of a source that cannot be read; None for other runs and when no sheet is chosen. A multinomial
        model validated on an external worksheet gets both of its other sheets in a ``SideSheets``."""
        if run.method == multinomial_logit.METHOD and multinomial_validation.sheet_title(run.options) is not None:
            title = multinomial_logit.prediction_title(run.options)
            prediction = None
            if title is not None:
                prediction = self.prediction_problem(run) or self.tables[title].frame(mask_excluded=True)
            validation = self.external_validation_problem(run) or self.tables[
                multinomial_validation.sheet_title(run.options)].frame(mask_excluded=True)
            return multinomial_validation.SideSheets(prediction=prediction, validation=validation)
        if run.method in (multinomial_logit.METHOD, firth_logit.METHOD, hurdle_count.METHOD, quantile_regression.METHOD):
            title = multinomial_logit.prediction_title(run.options)
            if title is None:
                return None
            problem = self.prediction_problem(run)
            return problem if problem is not None else self.tables[title].frame(mask_excluded=True)
        if run.method == pca_supplementary.METHOD:
            title = pca_supplementary.sheet_title(run.options)
            if title is None:
                return None
            problem = self.supplementary_problem(run)
            return problem if problem is not None else self.tables[title].frame(mask_excluded=True)
        if run.method == kmeans_new_observations.METHOD:
            title = kmeans_new_observations.sheet_title(run.options)
            if title is None:
                return None
            problem = self.new_observations_problem(run)
            return problem if problem is not None else self.tables[title].frame(mask_excluded=True)
        if run.method == canonical_correlation.METHOD:
            title = canonical_correlation.sheet_title(run.options)
            if title is None:
                return None
            problem = self.projection_problem(run)
            return problem if problem is not None else self.tables[title].frame(mask_excluded=True)
        if run.method == pls_regression.METHOD:
            title = pls_regression.sheet_title(run.options)
            if title is None:
                return None
            problem = self.pls_prediction_problem(run)
            return problem if problem is not None else self.tables[title].frame(mask_excluded=True)
        if run.method == ridge_logit.METHOD:
            title = ridge_logit.sheet_title(run.options)
            if title is None:
                return None
            problem = self.ridge_logit_prediction_problem(run)
            return problem if problem is not None else self.tables[title].frame(mask_excluded=True)
        if run.method == elastic_net.METHOD:
            title = elastic_net.sheet_title(run.options)
            if title is None:
                return None
            problem = self.elastic_net_prediction_problem(run)
            return problem if problem is not None else self.tables[title].frame(mask_excluded=True)
        if run.method == enet_logit.METHOD:
            title = enet_logit.sheet_title(run.options)
            if title is None:
                return None
            problem = self.enet_logit_prediction_problem(run)
            return problem if problem is not None else self.tables[title].frame(mask_excluded=True)
        if run.method == huber_regression.METHOD:
            title = huber_regression.sheet_title(run.options)
            if title is None:
                return None
            problem = self.huber_prediction_problem(run)
            return problem if problem is not None else self.tables[title].frame(mask_excluded=True)
        if run.method in (lda.METHOD, qda.METHOD, rda.METHOD):
            title = lda.sheet_title(run.options)
            if title is None:
                return None
            problem = self.lda_prediction_problem(run)
            return problem if problem is not None else self.tables[title].frame(mask_excluded=True)
        if run.method == cox_validation.METHOD:
            title = cox_validation.sheet_title(run.options)
            if title is None:
                return None
            problem = self.validation_problem(run)
            return problem if problem is not None else self.tables[title].frame(mask_excluded=True)
        if run.method != worksheet_join.METHOD:
            return None
        problem = self.join_problem(run)
        if problem is not None:
            return problem
        return self.tables[worksheet_join.right_title(run.options)].frame(mask_excluded=True)
