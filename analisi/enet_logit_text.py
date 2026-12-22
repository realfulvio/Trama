"""Captions, hints, result labels and messages of the binary elastic net logistic regression, in English and Italian.

The English ``elogit.error.`` entries are the exact messages raised by ``enet_logit`` (``str.format``), and
``elogit.reason.`` / ``elogit.note.`` the canonical sentences of the result tables; ``enet_logit_labels`` turns them into
Italian with the same keys. Each placeholder appears once in a text (the translation reads them back with one named group
each). Recipes keep the English field names, so nothing here reaches a calculation. This module is a leaf: it imports
nothing from the package.
"""

EN = {
    "elogit.method": "Binary elastic net logistic regression",
    "elogit.menu": "Binary elastic net logistic regression…",
    "elogit.field.response": "Response",
    "elogit.field.event": "Event class",
    "elogit.field.predictors": "Predictors",
    "elogit.field.labels": "Row labels",
    "elogit.field.alpha": "Alpha",
    "elogit.field.choice": "Lambda choice",
    "elogit.field.lambda": "Lambda",
    "elogit.field.lambdas": "Lambda values",
    "elogit.field.assignment": "Fold assignment",
    "elogit.field.folds": "Folds",
    "elogit.field.seed": "Seed",
    "elogit.field.fold_column": "Fold column",
    "elogit.field.linked": "Linked graph",
    "elogit.field.sheet": "Prediction sheet",
    "elogit.field.columns": "Prediction columns",
    "elogit.field.column": "Column",
    "elogit.field.sheet_labels": "Prediction row labels",
    "elogit.tab.data": "Data",
    "elogit.tab.penalty": "Penalty",
    "elogit.tab.validation": "Validation",
    "elogit.tab.prediction": "Predictions",
    "elogit.tab.graph": "Graph",
    "elogit.caption.none_column": "(none)",
    "elogit.caption.choose": "(choose a column)",
    "elogit.caption.missing_column": "{column} (missing)",
    "elogit.caption.missing_level": "{level} (not in the rows used)",
    "elogit.caption.none_sheet": "(no prediction sheet)",
    "elogit.caption.missing_sheet": "{sheet} (missing)",
    "elogit.caption.unmapped": "(choose a column)",
    "elogit.order.up": "Up",
    "elogit.order.down": "Down",
    "elogit.choice.Fixed lambda": "Fixed λ",
    "elogit.choice.Choose lambda by cross-validation": "Choose λ by cross-validation",
    "elogit.choice.Stratified with seed": "Stratified, with a seed",
    "elogit.choice.Fold column": "From a fold column",
    "elogit.hint.data": "A response with two classes, and from 1 to 32 numeric predictors ticked in the order the "
                        "results should list them. Correlated predictors and separated classes are allowed: the "
                        "penalty keeps the estimate finite and can set coefficients exactly to zero.",
    "elogit.hint.event": "P(event) is the probability of this class; the other class is the reference.",
    "elogit.hint.event_empty": "Choose the response: its classes in the rows used appear here.",
    "elogit.hint.event_count": "The rows used hold {count} classes: the response needs exactly two.",
    "elogit.hint.roles": "Response: {response}. Predictors: {predictors}.",
    "elogit.hint.roles_none": "(none)",
    "elogit.hint.roles_rows": "Complete rows: {rows}.",
    "elogit.hint.labels": "A column that identifies the rows (for example ID). It is copied into the row tables; it "
                          "does not enter the model.",
    "elogit.hint.objective": "The model minimizes the sum over the rows of the log-losses + λ × [α × Σ|b| + (1 − α) × "
                             "Σb²/2]. b are the coefficients of the predictors standardized with their population "
                             "standard deviation (n) in the rows the model learns from; the intercept is never "
                             "penalized. Coefficients are also given in the units of the worksheet.",
    "elogit.hint.alpha": "Share of the L1 (lasso) part, from 0 to less than 1: 0 is the ridge logistic regression; "
                         "larger values set more coefficients exactly to zero. α = 1 (pure lasso) is not offered: with "
                         "duplicated or collinear predictors its solution is not unique.",
    "elogit.hint.lambda_unit": "Unit of λ: it multiplies the penalty added to the SUM of the log-losses over the rows "
                               "(not their mean), as in the binary ridge logistic regression. λ here = n × the λ of a "
                               "program that uses the mean (for example glmnet).",
    "elogit.hint.fixed": "Fixed λ: a finite number greater than zero, for example 2.5 or 1e-3.",
    "elogit.hint.cv": "Every λ of the list is scored on the same folds; in each fold the centres and the scales come "
                      "from the training rows only and every complete row is predicted once per λ. The smallest total "
                      "out-of-fold log-loss / N is chosen (the larger λ when two differ by at most 1e-12) and the final "
                      "model is fitted on every complete row. The cross-validation chooses λ: it is not an external "
                      "validation.",
    "elogit.hint.lambdas": "From 2 to 100 distinct values greater than zero, separated by semicolons. The proposed "
                           "list 0.01; 0.1; 1; 10; 100; 1000 spans six decades: the loss is a sum over the rows, so with "
                           "more rows the useful λ grows; widen the list if the smallest or the largest value is "
                           "chosen. A decimal comma is accepted.",
    "elogit.hint.validation_fixed": "These fields apply when λ is chosen by cross-validation (Penalty page).",
    "elogit.hint.stratified": "Each class needs at least as many complete rows as folds. The rows of each class, in "
                              "worksheet order, are shuffled with the seed and dealt to the folds in turn: the same "
                              "data and seed always give the same folds.",
    "elogit.hint.fold_column": "A column of whole numbers from 1 to K (at most 10), every fold present: the row is "
                               "held out in that fold. It is reserved to the validation (never the response or a "
                               "predictor). Every training block must hold both classes.",
    "elogit.hint.linked": "Adds the graph of the out-of-fold log-loss against λ (logarithmic axis), the chosen λ "
                          "ringed. It reads the comparison sheet: changing its style never fits again.",
    "elogit.hint.graph_fixed": "The graph needs cross-validation: with a fixed λ there is nothing to compare.",
    "elogit.hint.prediction": "Optional: P(event) for the rows of another worksheet of the project, with the centres, "
                              "scales and coefficients of the final model.",
    "elogit.hint.mapping": "Each predictor reads one column of the prediction sheet; a column with the same name is "
                           "proposed. A row with an empty, excluded or unreadable cell keeps its reason.",
    "elogit.hint.no_sheet": "The project has no other worksheet to predict.",
    "elogit.marker": "↑ Correct this field: the message at the top says why.",
    "elogit.hint.prediction_changed": "Editing only the prediction sheet updates the predictions without fitting "
                                      "again. If the sheet is removed the predictions are marked obsolete; no other "
                                      "sheet is read in its place.",
    "elogit.table.Summary": "Summary",
    "elogit.table.Coefficients": "Coefficients",
    "elogit.table.Coefficient path": "Coefficient path",
    "elogit.table.Lambda comparison": "Lambda comparison",
    "elogit.table.Folds": "Folds",
    "elogit.table.Convergence": "Convergence",
    "elogit.table.Predictions": "Predictions",
    "elogit.table.Out-of-fold predictions": "Out-of-fold predictions",
    "elogit.table.External predictions": "External predictions",
    "elogit.table.Prediction mapping": "Prediction mapping",
    "elogit.table.Notes": "Notes",
    "elogit.header.Item": "Item",
    "elogit.header.Value": "Value",
    "elogit.header.Term": "Term",
    "elogit.header.Coefficient": "Coefficient",
    "elogit.header.Standardized coefficient": "Standardized coefficient",
    "elogit.header.Selection": "Selection",
    "elogit.header.Centre": "Centre",
    "elogit.header.Scale": "Scale",
    "elogit.header.Source row": "Source row",
    "elogit.header.Row identity": "Row identity",
    "elogit.header.Label": "Label",
    "elogit.header.Status": "Status",
    "elogit.header.Fold": "Fold",
    "elogit.header.Fit": "Fit",
    "elogit.header.Observed": "Observed",
    "elogit.header.Event": "Event",
    "elogit.header.Linear predictor": "Linear predictor",
    "elogit.header.P(event)": "P(event)",
    "elogit.header.Out-of-fold P(event)": "Out-of-fold P(event)",
    "elogit.header.Out-of-fold log-loss": "Out-of-fold log-loss",
    "elogit.header.Reason": "Reason",
    "elogit.header.λ": "λ",
    "elogit.header.Mean log-loss": "Mean log-loss",
    "elogit.header.Brier score": "Brier score",
    "elogit.header.Nonzero coefficients": "Nonzero coefficients",
    "elogit.header.Intercept": "Intercept",
    "elogit.header.Penalized objective": "Penalized objective",
    "elogit.header.Largest KKT residual / n": "Largest KKT residual / n",
    "elogit.header.Newton iterations": "Newton iterations",
    "elogit.header.Coordinate sweeps": "Coordinate sweeps",
    "elogit.header.Held-out rows": "Held-out rows",
    "elogit.header.Events": "Events",
    "elogit.header.Non-events": "Non-events",
    "elogit.header.Training rows": "Training rows",
    "elogit.header.Mean log-loss (chosen λ)": "Mean log-loss (chosen λ)",
    "elogit.header.Predictor": "Predictor",
    "elogit.header.Column": "Column",
    "elogit.header.Note": "Note",
    "elogit.header.cv": "Out-of-fold P(event) (λ = {value})",
    "elogit.header.path": "Coefficient · {name}",
    "elogit.value.Used": "Used",
    "elogit.value.Incomplete": "Incomplete",
    "elogit.value.Excluded": "Excluded",
    "elogit.value.Invalid value": "Invalid value",
    "elogit.value.Predicted": "Predicted",
    "elogit.value.Obsolete": "Obsolete",
    "elogit.value.Chosen": "Chosen",
    "elogit.value.Candidate": "Candidate",
    "elogit.value.Intercept": "Intercept",
    "elogit.value.Selected": "Selected",
    "elogit.value.Exactly zero": "Exactly zero",
    "elogit.value.Not penalized": "Not penalized",
    "elogit.value.Yes": "Yes",
    "elogit.value.No": "No",
    "elogit.value.Converged": "Converged",
    "elogit.value.All used rows": "All used rows",
    "elogit.value.Population standard deviation (n)": "Population standard deviation (n), training rows",
    "elogit.value.Fixed lambda": "Fixed λ",
    "elogit.value.Choose lambda by cross-validation": "Chosen by cross-validation",
    "elogit.value.Stratified with seed": "Stratified, with a seed",
    "elogit.value.Fold column": "From a fold column",
    "elogit.item.Response": "Response",
    "elogit.item.Event class": "Event class",
    "elogit.item.Other class": "Other class",
    "elogit.item.Predictors": "Predictors",
    "elogit.item.Alpha (L1 share)": "α (L1 share)",
    "elogit.item.Scale of the predictors": "Scale of the predictors",
    "elogit.item.Lambda choice": "Lambda choice",
    "elogit.item.Lambda": "λ",
    "elogit.item.Lambda values tried": "λ values tried",
    "elogit.item.Fold assignment": "Fold assignment",
    "elogit.item.Folds": "Folds",
    "elogit.item.Seed": "Seed",
    "elogit.item.Fold column": "Fold column",
    "elogit.item.Mean log-loss (cross-validation)": "Out-of-fold log-loss / N (chosen λ)",
    "elogit.item.Lambda with every coefficient zero": "λ with every coefficient zero",
    "elogit.item.Rows used": "Rows used",
    "elogit.item.Events": "Events",
    "elogit.item.Non-events": "Non-events",
    "elogit.item.Rows incomplete": "Rows incomplete",
    "elogit.item.Rows with invalid values": "Rows with invalid values",
    "elogit.item.Rows excluded": "Rows excluded",
    "elogit.item.Nonzero coefficients": "Nonzero coefficients",
    "elogit.item.Mean log-loss (training)": "Mean log-loss (training)",
    "elogit.item.Brier score (training)": "Brier score (training)",
    "elogit.item.Penalized objective": "Penalized objective",
    "elogit.item.Fit status": "Fit status",
    "elogit.item.Newton iterations (final fit)": "Newton iterations (final fit)",
    "elogit.item.Coordinate sweeps (final fit)": "Coordinate sweeps (final fit)",
    "elogit.item.Largest KKT residual / n": "Largest KKT residual / n (final fit)",
    "elogit.item.Penalized fits": "Penalized fits",
    "elogit.item.External predictions": "External predictions",
    "elogit.reason.excluded": "Excluded cell in {name}",
    "elogit.reason.missing": "Missing value in {name}",
    "elogit.reason.invalid": "{name} cannot be read: {value}",
    "elogit.reason.prediction_excluded": "Excluded cell in {columns}",
    "elogit.reason.prediction_missing": "Missing value in {columns}",
    "elogit.reason.prediction_number": "{column} is not a finite number: {value}",
    "elogit.reason.obsolete": "The prediction sheet {sheet} is no longer in the project",
    "elogit.note.model": "The coefficients minimize the sum over the rows of log(1 + exp(η)) − y·η plus λ × [α × the "
                         "sum of |b| + (1 − α) × the sum of b²/2], with η = b0 + b × standardized predictors and y = 1 "
                         "for the event class; the intercept b0 is not penalized. P(event) = 1 / (1 + exp(−η)). The "
                         "loss and P(event) are computed in forms that stay exact for extreme η.",
    "elogit.note.standard": "Each predictor is centred on its mean and divided by its population standard deviation "
                            "(n) in the rows the model learns from (in cross-validation the training rows of the fold "
                            "only). Standardized coefficient = b; Coefficient = b / scale; Intercept = b0 − the sum of "
                            "Coefficient × Centre.",
    "elogit.note.solver": "Proximal Newton: the quadratic model of the loss is minimized with its penalty by cyclic "
                          "coordinate descent with soft thresholding and an exact solve on the signed support, then a "
                          "step-halving line search. A fit is accepted when the largest Karush–Kuhn–Tucker residual of "
                          "the sum objective divided by n is at most 1e-9 and the last full step changes no coefficient "
                          "by more than 1e-10 (1 + the largest coefficient); otherwise the analysis stops with λ and "
                          "the fold. See Convergence for every fit.",
    "elogit.note.ridge": "α = 0: the penalty is the ridge one alone; no coefficient is set exactly to zero.",
    "elogit.note.folds": "Folds: {folds}; the complete rows of the other class, then those of the event class, each in "
                         "worksheet order, are shuffled with one Python random.Random({seed}) and dealt to the folds "
                         "in turn; the second list starts where the first one ends (its length mod K).",
    "elogit.note.fold_column": "Folds: {folds}, read from the column {name}; a row is held out in its fold.",
    "elogit.note.path": "The λ values are fitted from the largest to the smallest; each fit starts from the solution "
                        "of the previous λ of the same training rows only.",
    "elogit.note.cv": "In each fold the centres and the scales are computed from the training rows only and applied to "
                      "the held-out rows. Every complete row is predicted once per λ; score = total out-of-fold "
                      "log-loss / N.",
    "elogit.note.choice": "Chosen: the smallest score; when two scores differ by at most 1e-12 the larger λ is chosen. "
                          "The final model is fitted with that λ on every complete row.",
    "elogit.note.validation": "Three log-losses are distinct: the cross-validated one chooses λ (measured after the "
                              "choice, it is not an external validation), the training one describes the final model "
                              "on its own rows, and the external predictions have none, because their class is not "
                              "read.",
    "elogit.note.external": "External predictions use the centres, the scales and the coefficients of the final model; "
                            "editing only that worksheet does not fit again.",
    "elogit.note.obsolete": "The prediction sheet {sheet} cannot be read ({problem}): the external predictions are "
                            "obsolete; the fit is unchanged.",
    "elogit.note.scope": "Not reported: standard errors, p values and intervals of the coefficients (the formulas of "
                         "the ordinary logistic regression do not apply to a penalized estimate).",
    "elogit.error.choice": "{name}: {value} is not one of the choices.",
    "elogit.error.folds": "The number of folds must be a whole number from {low} to {high}.",
    "elogit.error.seed": "The seed must be a whole number from {low} to {high}.",
    "elogit.error.alpha": "Alpha must be a number from 0 to less than 1: {value} is not.",
    "elogit.error.alpha_one": "Alpha = 1 (pure lasso) is not offered: with duplicated or collinear predictors its "
                              "solution is not unique. Use a value below 1, for example 0.95.",
    "elogit.error.lambda": "Lambda must be a finite number greater than zero: {value} is not.",
    "elogit.error.lambdas_list": "The lambda values must be a list of numbers.",
    "elogit.error.lambdas_value": "Every lambda value must be a finite number greater than zero: {value} is not.",
    "elogit.error.lambdas_repeat": "The lambda value {value} is listed twice.",
    "elogit.error.lambdas_count": "Give from {low} to {high} distinct lambda values ({count} given).",
    "elogit.error.unique": "The worksheet has two columns with the same name.",
    "elogit.error.response_none": "Choose the response column.",
    "elogit.error.exists": "The column {name} is not in the worksheet.",
    "elogit.error.event_choose": "Choose the event class.",
    "elogit.error.list": "The predictors must be a list of columns.",
    "elogit.error.repeat": "The predictor {name} is listed twice.",
    "elogit.error.response_predictor": "{name} is the response: it cannot also be a predictor.",
    "elogit.error.few": "Choose at least one predictor.",
    "elogit.error.many": "At most {limit} predictors ({count} chosen).",
    "elogit.error.labels": "The row label column {name} is not in the worksheet.",
    "elogit.error.fold_column_none": "Choose the fold column.",
    "elogit.error.fold_column_exists": "The fold column {name} is not in the worksheet.",
    "elogit.error.fold_column_role": "{name} is the response or a predictor: it cannot also hold the folds.",
    "elogit.error.fold_value": "The fold column {name} must hold whole numbers from 1 to {high}: row {row} holds "
                               "{value}.",
    "elogit.error.fold_column_one": "The fold column {name} holds a single fold in the rows used: at least two are "
                                    "needed.",
    "elogit.error.fold_column_gap": "The fold column {name} has no row in fold {fold} (folds 1 to {folds}).",
    "elogit.error.fold_training_class": "The training rows of fold {fold} hold no row of the class {name}: both "
                                        "classes are needed.",
    "elogit.error.rows": "At most {limit} rows can be used ({count} complete).",
    "elogit.error.no_rows": "No row has the response and every predictor filled in.",
    "elogit.error.outcomes_many": "The response {name} has {count} classes in the rows used: it needs exactly two.",
    "elogit.error.one_outcome": "The response {name} has only the class {value} in the rows used: both classes are "
                                "needed.",
    "elogit.error.event_class": "The event class {name} is not one of the classes of the rows used ({first}, "
                                "{second}).",
    "elogit.error.constant": "The predictor {name} is constant in the rows used.",
    "elogit.error.constant_fold": "The predictor {name} is constant in the training rows of fold {fold}.",
    "elogit.error.fold_class": "{folds} folds need at least as many rows of each class; the class {name} has {count}.",
    "elogit.error.extreme": "The values are too large for a stable calculation: rescale the predictors.",
    "elogit.error.not_finite": "The calculation did not give finite results: check for extreme values or rescale the "
                               "predictors.",
    "elogit.error.convergence": "The fit with λ = {value} did not converge in {iterations} Newton iterations (largest "
                                "KKT residual / n {kkt}): use a larger λ.",
    "elogit.error.convergence_fold": "The fit with λ = {value} did not converge in fold {fold} in {iterations} Newton "
                                     "iterations (largest KKT residual / n {kkt}): remove the smallest λ.",
    "elogit.error.columns_shape": "The prediction columns must map each predictor to a column.",
    "elogit.error.columns_unknown": "{name} is not a predictor of the model.",
    "elogit.error.columns_missing": "Choose the column of the prediction sheet that holds {name}.",
    "elogit.error.columns_twice": "The column {column} is chosen for both {first} and {second}.",
    "elogit.error.labels_prediction": "The row label column of the prediction sheet must be a column name.",
    "elogit.error.sheet_missing": "The prediction sheet {name} is not in the project.",
    "elogit.error.sheet_same": "The prediction sheet {name} is the worksheet of the model: choose another one.",
    "elogit.error.sheet_unique": "The prediction sheet {name} has two columns with the same name.",
    "elogit.error.column_absent": "The column {column} chosen for {name} is not in the prediction sheet {sheet}.",
    "elogit.error.labels_absent": "The row label column {column} is not in the prediction sheet {sheet}.",
    "elogit.error.sheet_rows": "The prediction sheet has {count} rows: at most {limit} can be predicted.",
    "elogit.error.sheet_extreme": "The values of the prediction sheet {sheet} are too large for a stable calculation.",
    "elogit.graph.method": "Elastic net logistic log-loss graph",
    "elogit.graph.sheet": "Log-loss–λ (elastic net)",
    "elogit.graph.title": "Binary elastic net logistic regression: out-of-fold log-loss by λ",
    "elogit.graph.x": "λ (logarithmic scale)",
    "elogit.graph.y": "Out-of-fold log-loss / N",
    "elogit.graph.line": "Out-of-fold log-loss / N",
    "elogit.graph.chosen": "Chosen: λ = {value}, log-loss = {loss}",
    "elogit.graph.missing": "The sheet this graph reads is not in the analysis.",
    "elogit.graph.no_cv": "This graph needs the comparison sheet: the analysis now uses a fixed λ.",
}

IT = {
    "elogit.method": "Regressione logistica binaria Elastic Net",
    "elogit.menu": "Regressione logistica binaria Elastic Net…",
    "elogit.field.response": "Risposta",
    "elogit.field.event": "Esito evento",
    "elogit.field.predictors": "Predittori",
    "elogit.field.labels": "Etichette di riga",
    "elogit.field.alpha": "Alfa",
    "elogit.field.choice": "Scelta di lambda",
    "elogit.field.lambda": "Lambda",
    "elogit.field.lambdas": "Valori di lambda",
    "elogit.field.assignment": "Assegnazione dei fold",
    "elogit.field.folds": "Fold",
    "elogit.field.seed": "Seme",
    "elogit.field.fold_column": "Colonna dei fold",
    "elogit.field.linked": "Grafico collegato",
    "elogit.field.sheet": "Foglio di previsione",
    "elogit.field.columns": "Colonne di previsione",
    "elogit.field.column": "Colonna",
    "elogit.field.sheet_labels": "Etichette di riga della previsione",
    "elogit.tab.data": "Dati",
    "elogit.tab.penalty": "Penalità",
    "elogit.tab.validation": "Validazione",
    "elogit.tab.prediction": "Previsioni",
    "elogit.tab.graph": "Grafico",
    "elogit.caption.none_column": "(nessuna)",
    "elogit.caption.choose": "(scegli una colonna)",
    "elogit.caption.missing_column": "{column} (mancante)",
    "elogit.caption.missing_level": "{level} (non presente nelle righe usate)",
    "elogit.caption.none_sheet": "(nessun foglio di previsione)",
    "elogit.caption.missing_sheet": "{sheet} (mancante)",
    "elogit.caption.unmapped": "(scegli una colonna)",
    "elogit.order.up": "Su",
    "elogit.order.down": "Giù",
    "elogit.choice.Fixed lambda": "λ fisso",
    "elogit.choice.Choose lambda by cross-validation": "Scegli λ con validazione incrociata",
    "elogit.choice.Stratified with seed": "Stratificata, con seme",
    "elogit.choice.Fold column": "Da una colonna dei fold",
    "elogit.hint.data": "Una risposta con due esiti e da 1 a 32 predittori numerici, spuntati nell'ordine in cui i "
                        "risultati devono elencarli. Predittori correlati ed esiti separati sono ammessi: la "
                        "penalizzazione mantiene finita la stima e può portare coefficienti esattamente a zero.",
    "elogit.hint.event": "P(evento) è la probabilità di questo esito; l'altro esito è il riferimento.",
    "elogit.hint.event_empty": "Scegli la risposta: qui compaiono i suoi esiti nelle righe usate.",
    "elogit.hint.event_count": "Le righe usate hanno {count} esiti: la risposta ne richiede esattamente due.",
    "elogit.hint.roles": "Risposta: {response}. Predittori: {predictors}.",
    "elogit.hint.roles_none": "(nessuno)",
    "elogit.hint.roles_rows": "Righe complete: {rows}.",
    "elogit.hint.labels": "Una colonna che identifica le righe (per esempio ID). Viene copiata nelle tabelle per riga; "
                          "non entra nel modello.",
    "elogit.hint.objective": "Il modello minimizza la somma sulle righe delle log-loss + λ × [α × Σ|b| + (1 − α) × "
                             "Σb²/2]. b sono i coefficienti dei predittori standardizzati con la loro deviazione "
                             "standard della popolazione (n) nelle righe da cui il modello impara; l'intercetta non è "
                             "mai penalizzata. I coefficienti sono dati anche nelle unità del foglio.",
    "elogit.hint.alpha": "Quota della parte L1 (lasso), da 0 a meno di 1: 0 è la regressione logistica ridge; valori "
                         "più grandi portano più coefficienti esattamente a zero. α = 1 (lasso puro) non è proposto: "
                         "con predittori duplicati o collineari la sua soluzione non è unica.",
    "elogit.hint.lambda_unit": "Unità di λ: moltiplica la penalità aggiunta alla SOMMA delle log-loss sulle righe "
                               "(non alla media), come nella regressione logistica binaria ridge. λ qui = n × il λ di "
                               "un programma che usa la media (per esempio glmnet).",
    "elogit.hint.fixed": "λ fisso: un numero finito maggiore di zero, per esempio 2,5 o 1e-3.",
    "elogit.hint.cv": "Ogni λ della lista è valutato sugli stessi fold; in ogni fold centri e scale vengono dalle sole "
                      "righe di addestramento e ogni riga completa è prevista una volta per λ. Si sceglie la log-loss "
                      "totale fuori fold / N minima (il λ più grande quando due differiscono al più di 1e-12) e il "
                      "modello finale è stimato su tutte le righe complete. La validazione incrociata sceglie λ: non è "
                      "una validazione esterna.",
    "elogit.hint.lambdas": "Da 2 a 100 valori distinti maggiori di zero, separati da punto e virgola. La lista "
                           "proposta 0,01; 0,1; 1; 10; 100; 1000 copre sei decadi: la perdita è una somma sulle righe, "
                           "quindi con più righe il λ utile cresce; allarga la lista se viene scelto il valore più "
                           "piccolo o il più grande. Si accetta anche il punto decimale.",
    "elogit.hint.validation_fixed": "Questi campi valgono quando λ è scelto con la validazione incrociata (pagina "
                                    "Penalità).",
    "elogit.hint.stratified": "Ogni esito richiede almeno tante righe complete quanti sono i fold. Le righe di ciascun "
                              "esito, nell'ordine del foglio, vengono mescolate con il seme e distribuite a turno nei "
                              "fold: stessi dati e stesso seme danno sempre gli stessi fold.",
    "elogit.hint.fold_column": "Una colonna di interi da 1 a K (al massimo 10), con ogni fold presente: la riga è "
                               "esclusa dall'addestramento nel suo fold. È riservata alla validazione (mai risposta o "
                               "predittore). Ogni blocco di addestramento deve contenere entrambi gli esiti.",
    "elogit.hint.linked": "Aggiunge il grafico della log-loss fuori fold in funzione di λ (asse logaritmico), con il λ "
                          "scelto cerchiato. Legge il foglio del confronto: cambiarne lo stile non rifà mai la stima.",
    "elogit.hint.graph_fixed": "Il grafico richiede la validazione incrociata: con un λ fisso non c'è nulla da "
                               "confrontare.",
    "elogit.hint.prediction": "Facoltativo: P(evento) per le righe di un altro foglio del progetto, con centri, scale e "
                              "coefficienti del modello finale.",
    "elogit.hint.mapping": "Ogni predittore legge una colonna del foglio di previsione; si propone la colonna con lo "
                           "stesso nome. Una riga con una cella vuota, esclusa o non leggibile conserva il motivo.",
    "elogit.hint.no_sheet": "Il progetto non ha altri fogli su cui fare previsioni.",
    "elogit.marker": "↑ Correggi questo campo: il messaggio in alto spiega perché.",
    "elogit.hint.prediction_changed": "Modificare solo il foglio di previsione aggiorna le previsioni senza rifare la "
                                      "stima. Se il foglio viene eliminato le previsioni diventano obsolete; nessun "
                                      "altro foglio viene letto al suo posto.",
    "elogit.table.Summary": "Riepilogo",
    "elogit.table.Coefficients": "Coefficienti",
    "elogit.table.Coefficient path": "Percorso dei coefficienti",
    "elogit.table.Lambda comparison": "Confronto λ",
    "elogit.table.Folds": "Fold",
    "elogit.table.Convergence": "Convergenza",
    "elogit.table.Predictions": "Previsioni",
    "elogit.table.Out-of-fold predictions": "Previsioni fuori fold",
    "elogit.table.External predictions": "Previsioni esterne",
    "elogit.table.Prediction mapping": "Associazione delle colonne",
    "elogit.table.Notes": "Note",
    "elogit.header.Item": "Voce",
    "elogit.header.Value": "Valore",
    "elogit.header.Term": "Termine",
    "elogit.header.Coefficient": "Coefficiente",
    "elogit.header.Standardized coefficient": "Coefficiente standardizzato",
    "elogit.header.Selection": "Selezione",
    "elogit.header.Centre": "Centro",
    "elogit.header.Scale": "Scala",
    "elogit.header.Source row": "Riga di origine",
    "elogit.header.Row identity": "Identità di riga",
    "elogit.header.Label": "Etichetta",
    "elogit.header.Status": "Stato",
    "elogit.header.Fold": "Fold",
    "elogit.header.Fit": "Stima",
    "elogit.header.Observed": "Osservato",
    "elogit.header.Event": "Evento",
    "elogit.header.Linear predictor": "Predittore lineare",
    "elogit.header.P(event)": "P(evento)",
    "elogit.header.Out-of-fold P(event)": "P(evento) fuori fold",
    "elogit.header.Out-of-fold log-loss": "Log-loss fuori fold",
    "elogit.header.Reason": "Motivo",
    "elogit.header.λ": "λ",
    "elogit.header.Mean log-loss": "Log-loss media",
    "elogit.header.Brier score": "Punteggio di Brier",
    "elogit.header.Nonzero coefficients": "Coefficienti non nulli",
    "elogit.header.Intercept": "Intercetta",
    "elogit.header.Penalized objective": "Obiettivo penalizzato",
    "elogit.header.Largest KKT residual / n": "Residuo KKT massimo / n",
    "elogit.header.Newton iterations": "Iterazioni di Newton",
    "elogit.header.Coordinate sweeps": "Passate per coordinate",
    "elogit.header.Held-out rows": "Righe escluse dall'addestramento",
    "elogit.header.Events": "Eventi",
    "elogit.header.Non-events": "Non eventi",
    "elogit.header.Training rows": "Righe di addestramento",
    "elogit.header.Mean log-loss (chosen λ)": "Log-loss media (λ scelto)",
    "elogit.header.Predictor": "Predittore",
    "elogit.header.Column": "Colonna",
    "elogit.header.Note": "Nota",
    "elogit.header.cv": "P(evento) fuori fold (λ = {value})",
    "elogit.header.path": "Coefficiente · {name}",
    "elogit.value.Used": "Usata",
    "elogit.value.Incomplete": "Incompleta",
    "elogit.value.Excluded": "Esclusa",
    "elogit.value.Invalid value": "Valore non valido",
    "elogit.value.Predicted": "Prevista",
    "elogit.value.Obsolete": "Obsoleta",
    "elogit.value.Chosen": "Scelto",
    "elogit.value.Candidate": "Candidato",
    "elogit.value.Intercept": "Intercetta",
    "elogit.value.Selected": "Selezionato",
    "elogit.value.Exactly zero": "Esattamente zero",
    "elogit.value.Not penalized": "Non penalizzata",
    "elogit.value.Yes": "Sì",
    "elogit.value.No": "No",
    "elogit.value.Converged": "Convergenza raggiunta",
    "elogit.value.All used rows": "Tutte le righe usate",
    "elogit.value.Population standard deviation (n)": "Deviazione standard della popolazione (n), righe di "
                                                      "addestramento",
    "elogit.value.Fixed lambda": "λ fisso",
    "elogit.value.Choose lambda by cross-validation": "Scelto con validazione incrociata",
    "elogit.value.Stratified with seed": "Stratificata, con seme",
    "elogit.value.Fold column": "Da una colonna dei fold",
    "elogit.item.Response": "Risposta",
    "elogit.item.Event class": "Esito evento",
    "elogit.item.Other class": "Altro esito",
    "elogit.item.Predictors": "Predittori",
    "elogit.item.Alpha (L1 share)": "α (quota L1)",
    "elogit.item.Scale of the predictors": "Scala dei predittori",
    "elogit.item.Lambda choice": "Scelta di λ",
    "elogit.item.Lambda": "λ",
    "elogit.item.Lambda values tried": "Valori di λ provati",
    "elogit.item.Fold assignment": "Assegnazione dei fold",
    "elogit.item.Folds": "Fold",
    "elogit.item.Seed": "Seme",
    "elogit.item.Fold column": "Colonna dei fold",
    "elogit.item.Mean log-loss (cross-validation)": "Log-loss fuori fold / N (λ scelto)",
    "elogit.item.Lambda with every coefficient zero": "λ con tutti i coefficienti nulli",
    "elogit.item.Rows used": "Righe usate",
    "elogit.item.Events": "Eventi",
    "elogit.item.Non-events": "Non eventi",
    "elogit.item.Rows incomplete": "Righe incomplete",
    "elogit.item.Rows with invalid values": "Righe con valori non validi",
    "elogit.item.Rows excluded": "Righe escluse",
    "elogit.item.Nonzero coefficients": "Coefficienti non nulli",
    "elogit.item.Mean log-loss (training)": "Log-loss media (addestramento)",
    "elogit.item.Brier score (training)": "Punteggio di Brier (addestramento)",
    "elogit.item.Penalized objective": "Obiettivo penalizzato",
    "elogit.item.Fit status": "Stato della stima",
    "elogit.item.Newton iterations (final fit)": "Iterazioni di Newton (stima finale)",
    "elogit.item.Coordinate sweeps (final fit)": "Passate per coordinate (stima finale)",
    "elogit.item.Largest KKT residual / n": "Residuo KKT massimo / n (stima finale)",
    "elogit.item.Penalized fits": "Stime penalizzate",
    "elogit.item.External predictions": "Previsioni esterne",
    "elogit.reason.excluded": "Cella esclusa in {name}",
    "elogit.reason.missing": "Valore mancante in {name}",
    "elogit.reason.invalid": "{name} non è leggibile: {value}",
    "elogit.reason.prediction_excluded": "Cella esclusa in {columns}",
    "elogit.reason.prediction_missing": "Valore mancante in {columns}",
    "elogit.reason.prediction_number": "{column} non è un numero finito: {value}",
    "elogit.reason.obsolete": "Il foglio di previsione {sheet} non è più nel progetto",
    "elogit.note.model": "I coefficienti minimizzano la somma sulle righe di log(1 + exp(η)) − y·η più λ × [α × la "
                         "somma di |b| + (1 − α) × la somma di b²/2], con η = b0 + b × predittori standardizzati e "
                         "y = 1 per l'esito evento; l'intercetta b0 non è penalizzata. P(evento) = 1 / (1 + exp(−η)). "
                         "Perdita e P(evento) sono calcolate in forme che restano esatte per η estremi.",
    "elogit.note.standard": "Ogni predittore è centrato sulla media e diviso per la sua deviazione standard della "
                            "popolazione (n) nelle righe da cui il modello impara (nella validazione incrociata le sole "
                            "righe di addestramento del fold). Coefficiente standardizzato = b; Coefficiente = b / "
                            "scala; Intercetta = b0 − la somma di Coefficiente × Centro.",
    "elogit.note.solver": "Newton prossimale: il modello quadratico della perdita è minimizzato con la sua penalità per "
                          "discesa ciclica per coordinate con soglia morbida e soluzione esatta sul supporto con i "
                          "segni, poi ricerca lineare per dimezzamenti. Una stima è accettata quando il residuo "
                          "massimo di Karush–Kuhn–Tucker dell'obiettivo in somma diviso per n non supera 1e-9 e "
                          "l'ultimo passo intero non cambia alcun coefficiente di più di 1e-10 (1 + il coefficiente "
                          "più grande); altrimenti l'analisi si ferma indicando λ e fold. Vedi Convergenza per ogni "
                          "stima.",
    "elogit.note.ridge": "α = 0: resta la sola penalità ridge; nessun coefficiente è portato esattamente a zero.",
    "elogit.note.folds": "Fold: {folds}; le righe complete dell'altro esito, poi quelle dell'esito evento, ciascuna "
                         "nell'ordine del foglio, sono mescolate con un unico random.Random({seed}) di Python e "
                         "distribuite a turno nei fold; la seconda lista riparte dove finisce la prima (la sua "
                         "lunghezza mod K).",
    "elogit.note.fold_column": "Fold: {folds}, letti dalla colonna {name}; ogni riga è esclusa dall'addestramento nel "
                               "suo fold.",
    "elogit.note.path": "I valori di λ sono stimati dal più grande al più piccolo; ogni stima parte dalla soluzione del "
                        "λ precedente delle sole stesse righe di addestramento.",
    "elogit.note.cv": "In ogni fold centri e scale si calcolano dalle sole righe di addestramento e si applicano alle "
                      "righe escluse. Ogni riga completa è prevista una volta per λ; punteggio = log-loss totale fuori "
                      "fold / N.",
    "elogit.note.choice": "Scelto: il punteggio minimo; quando due punteggi differiscono al più di 1e-12 si sceglie "
                          "il λ più grande. Il modello finale è stimato con quel λ su tutte le righe complete.",
    "elogit.note.validation": "Le log-loss sono tre e distinte: quella della validazione incrociata sceglie λ "
                              "(misurata dopo la scelta, non è una validazione esterna), quella di addestramento "
                              "descrive il modello finale sulle sue righe, e le previsioni esterne non ne hanno, perché "
                              "il loro esito non viene letto.",
    "elogit.note.external": "Le previsioni esterne usano centri, scale e coefficienti del modello finale; modificare "
                            "solo quel foglio non rifà la stima.",
    "elogit.note.obsolete": "Il foglio di previsione {sheet} non è leggibile ({problem}): le previsioni esterne sono "
                            "obsolete; la stima non cambia.",
    "elogit.note.scope": "Non riportati: errori standard, valori p e intervalli dei coefficienti (le formule della "
                         "regressione logistica ordinaria non valgono per una stima penalizzata).",
    "elogit.error.choice": "{name}: {value} non è una delle scelte.",
    "elogit.error.folds": "Il numero di fold deve essere un intero da {low} a {high}.",
    "elogit.error.seed": "Il seme deve essere un intero da {low} a {high}.",
    "elogit.error.alpha": "Alfa deve essere un numero da 0 a meno di 1: {value} non lo è.",
    "elogit.error.alpha_one": "Alfa = 1 (lasso puro) non è proposto: con predittori duplicati o collineari la sua "
                              "soluzione non è unica. Usa un valore minore di 1, per esempio 0,95.",
    "elogit.error.lambda": "Lambda deve essere un numero finito maggiore di zero: {value} non lo è.",
    "elogit.error.lambdas_list": "I valori di lambda devono essere un elenco di numeri.",
    "elogit.error.lambdas_value": "Ogni valore di lambda deve essere un numero finito maggiore di zero: {value} non "
                                  "lo è.",
    "elogit.error.lambdas_repeat": "Il valore di lambda {value} è elencato due volte.",
    "elogit.error.lambdas_count": "Indica da {low} a {high} valori di lambda distinti (indicati: {count}).",
    "elogit.error.unique": "Il foglio ha due colonne con lo stesso nome.",
    "elogit.error.response_none": "Scegli la colonna della risposta.",
    "elogit.error.exists": "La colonna {name} non è nel foglio.",
    "elogit.error.event_choose": "Scegli l'esito evento.",
    "elogit.error.list": "I predittori devono essere un elenco di colonne.",
    "elogit.error.repeat": "Il predittore {name} è elencato due volte.",
    "elogit.error.response_predictor": "{name} è la risposta: non può essere anche un predittore.",
    "elogit.error.few": "Scegli almeno un predittore.",
    "elogit.error.many": "Al massimo {limit} predittori (scelti: {count}).",
    "elogit.error.labels": "La colonna delle etichette {name} non è nel foglio.",
    "elogit.error.fold_column_none": "Scegli la colonna dei fold.",
    "elogit.error.fold_column_exists": "La colonna dei fold {name} non è nel foglio.",
    "elogit.error.fold_column_role": "{name} è la risposta o un predittore: non può contenere anche i fold.",
    "elogit.error.fold_value": "La colonna dei fold {name} deve contenere interi da 1 a {high}: la riga {row} contiene "
                               "{value}.",
    "elogit.error.fold_column_one": "La colonna dei fold {name} ha un solo fold nelle righe usate: ne servono almeno "
                                    "due.",
    "elogit.error.fold_column_gap": "La colonna dei fold {name} non ha righe nel fold {fold} (fold da 1 a {folds}).",
    "elogit.error.fold_training_class": "Le righe di addestramento del fold {fold} non contengono l'esito {name}: "
                                        "servono entrambi gli esiti.",
    "elogit.error.rows": "Si possono usare al massimo {limit} righe ({count} complete).",
    "elogit.error.no_rows": "Nessuna riga ha la risposta e tutti i predittori compilati.",
    "elogit.error.outcomes_many": "La risposta {name} ha {count} esiti nelle righe usate: ne servono esattamente due.",
    "elogit.error.one_outcome": "La risposta {name} ha solo l'esito {value} nelle righe usate: servono entrambi gli "
                                "esiti.",
    "elogit.error.event_class": "L'esito evento {name} non è fra gli esiti delle righe usate ({first}, {second}).",
    "elogit.error.constant": "Il predittore {name} è costante nelle righe usate.",
    "elogit.error.constant_fold": "Il predittore {name} è costante nelle righe di addestramento del fold {fold}.",
    "elogit.error.fold_class": "{folds} fold richiedono almeno altrettante righe per esito; l'esito {name} ne ha "
                               "{count}.",
    "elogit.error.extreme": "I valori sono troppo grandi per un calcolo stabile: cambia la scala dei predittori.",
    "elogit.error.not_finite": "Il calcolo non ha dato risultati finiti: controlla i valori estremi o cambia la scala "
                               "dei predittori.",
    "elogit.error.convergence": "La stima con λ = {value} non ha raggiunto la convergenza in {iterations} iterazioni di "
                                "Newton (residuo KKT massimo / n {kkt}): usa un λ più grande.",
    "elogit.error.convergence_fold": "La stima con λ = {value} non ha raggiunto la convergenza nel fold {fold} in "
                                     "{iterations} iterazioni di Newton (residuo KKT massimo / n {kkt}): togli il λ "
                                     "più piccolo.",
    "elogit.error.columns_shape": "Le colonne di previsione devono associare ogni predittore a una colonna.",
    "elogit.error.columns_unknown": "{name} non è un predittore del modello.",
    "elogit.error.columns_missing": "Scegli la colonna del foglio di previsione che contiene {name}.",
    "elogit.error.columns_twice": "La colonna {column} è scelta sia per {first} sia per {second}.",
    "elogit.error.labels_prediction": "La colonna delle etichette del foglio di previsione deve essere un nome di "
                                      "colonna.",
    "elogit.error.sheet_missing": "Il foglio di previsione {name} non è nel progetto.",
    "elogit.error.sheet_same": "Il foglio di previsione {name} è il foglio del modello: scegline un altro.",
    "elogit.error.sheet_unique": "Il foglio di previsione {name} ha due colonne con lo stesso nome.",
    "elogit.error.column_absent": "La colonna {column} scelta per {name} non è nel foglio di previsione {sheet}.",
    "elogit.error.labels_absent": "La colonna delle etichette {column} non è nel foglio di previsione {sheet}.",
    "elogit.error.sheet_rows": "Il foglio di previsione ha {count} righe: se ne possono prevedere al massimo {limit}.",
    "elogit.error.sheet_extreme": "I valori del foglio di previsione {sheet} sono troppo grandi per un calcolo "
                                  "stabile.",
    "elogit.graph.method": "Grafico log-loss della logistica Elastic Net",
    "elogit.graph.sheet": "Log-loss–λ (Elastic Net)",
    "elogit.graph.title": "Regressione logistica binaria Elastic Net: log-loss fuori fold per λ",
    "elogit.graph.x": "λ (scala logaritmica)",
    "elogit.graph.y": "Log-loss fuori fold / N",
    "elogit.graph.line": "Log-loss fuori fold / N",
    "elogit.graph.chosen": "Scelto: λ = {value}, log-loss = {loss}",
    "elogit.graph.missing": "Il foglio che questo grafico legge non è nell'analisi.",
    "elogit.graph.no_cv": "Questo grafico richiede il foglio del confronto: l'analisi ora usa un λ fisso.",
}
