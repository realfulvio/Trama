"""Captions, hints, result labels and messages of the binary ridge logistic regression, in English and Italian.

The English ``rlogit.error.`` entries are the exact messages raised by ``ridge_logit`` (``str.format``), and
``rlogit.reason.`` / ``rlogit.note.`` the canonical sentences of the result tables; ``ridge_logit_labels`` turns them into
Italian with the same keys. Each placeholder appears once in a text (the translation reads them back with one named group
each). Recipes keep the English field names, so nothing here reaches a calculation. This module is a leaf: it imports
nothing from the package.
"""

EN = {
    "rlogit.method": "Binary ridge logistic regression",
    "rlogit.menu": "Binary ridge logistic regression…",
    "rlogit.field.response": "Response",
    "rlogit.field.event": "Event class",
    "rlogit.field.predictors": "Predictors",
    "rlogit.field.labels": "Row labels",
    "rlogit.field.standardize": "Standardize predictors",
    "rlogit.field.choice": "Lambda choice",
    "rlogit.field.lambda": "Lambda",
    "rlogit.field.lambdas": "Lambda values",
    "rlogit.field.folds": "Folds",
    "rlogit.field.seed": "Seed",
    "rlogit.field.linked": "Linked graph",
    "rlogit.field.sheet": "Prediction sheet",
    "rlogit.field.columns": "Prediction columns",
    "rlogit.field.column": "Column",
    "rlogit.field.sheet_labels": "Prediction row labels",
    "rlogit.tab.data": "Data",
    "rlogit.tab.model": "Model",
    "rlogit.tab.prediction": "Predictions",
    "rlogit.caption.none_column": "(none)",
    "rlogit.caption.choose": "(choose a column)",
    "rlogit.caption.missing_column": "{column} (missing)",
    "rlogit.caption.missing_level": "{level} (not in the rows used)",
    "rlogit.caption.none_sheet": "(no prediction sheet)",
    "rlogit.caption.missing_sheet": "{sheet} (missing)",
    "rlogit.caption.unmapped": "(choose a column)",
    "rlogit.order.up": "Up",
    "rlogit.order.down": "Down",
    "rlogit.choice.Fixed lambda": "Fixed λ",
    "rlogit.choice.Choose lambda by cross-validation": "Choose λ by cross-validation",
    "rlogit.hint.data": "A response with two classes, and from 1 to 32 numeric predictors ticked in the order the "
                        "results should list them. Separated classes and collinear predictors are allowed: the penalty "
                        "keeps the estimate finite.",
    "rlogit.hint.event": "P(event) is the probability of this class; the other class is the reference.",
    "rlogit.hint.event_empty": "Choose the response: its classes in the rows used appear here.",
    "rlogit.hint.event_count": "The rows used hold {count} classes: the response needs exactly two.",
    "rlogit.hint.roles": "Response: {response}. Predictors: {predictors}.",
    "rlogit.hint.roles_none": "(none)",
    "rlogit.hint.roles_rows": "Complete rows: {rows}.",
    "rlogit.hint.labels": "A column that identifies the rows (for example ID). It is copied into the row tables; it "
                          "does not enter the model.",
    "rlogit.hint.standardize": "Centres each predictor and divides it by its population standard deviation (n) in the "
                               "rows the model learns from, so λ weighs every predictor alike. Without it λ penalizes "
                               "the coefficients in the units of the worksheet. The intercept is never penalized; "
                               "coefficients are always also given in worksheet units.",
    "rlogit.hint.fixed": "The model minimizes the sum of the log-losses of the rows + λ/2 × the sum of the squared "
                         "coefficients, with this λ (a finite number greater than zero, for example 2.5 or 1e-3).",
    "rlogit.hint.cv": "Every λ of the list is scored on the same stratified folds; in each fold the centres and the "
                      "scales come from the training rows only. The smallest mean out-of-fold log-loss is chosen (the "
                      "smallest λ on a tie) and the final model is fitted on every complete row. The cross-validation "
                      "chooses λ: it is not an external validation.",
    "rlogit.hint.lambdas": "From 2 to 32 distinct values greater than zero, separated by semicolons. The proposed "
                           "list 0.01; 0.1; 1; 10; 100; 1000 spans six decades: the loss is a sum over the rows, so "
                           "with more rows the useful λ grows; widen the list if the smallest or the largest value is "
                           "chosen. A decimal comma is accepted.",
    "rlogit.hint.folds": "Each class needs at least as many complete rows as folds. The rows of each class, in "
                         "worksheet order, are shuffled with the seed and dealt to the folds in turn: the same data "
                         "and seed always give the same folds.",
    "rlogit.hint.linked": "Adds the graph of the mean out-of-fold log-loss against λ (logarithmic axis). It reads the "
                          "comparison sheet: changing its style never fits again.",
    "rlogit.hint.prediction": "Optional: P(event) for the rows of another worksheet of the project, with the centres, "
                              "scales and coefficients of the final model.",
    "rlogit.hint.mapping": "Each predictor reads one column of the prediction sheet; a column with the same name is "
                           "proposed. A row with an empty, excluded or unreadable cell keeps its reason.",
    "rlogit.hint.no_sheet": "The project has no other worksheet to predict.",
    "rlogit.hint.prediction_changed": "Editing only the prediction sheet updates the predictions without fitting "
                                      "again.",
    "rlogit.table.Summary": "Summary",
    "rlogit.table.Coefficients": "Coefficients",
    "rlogit.table.Predictions": "Predictions",
    "rlogit.table.Lambda comparison": "Lambda comparison",
    "rlogit.table.Cross-validation folds": "Cross-validation folds",
    "rlogit.table.External predictions": "External predictions",
    "rlogit.table.Prediction mapping": "Prediction mapping",
    "rlogit.table.Notes": "Notes",
    "rlogit.header.Item": "Item",
    "rlogit.header.Value": "Value",
    "rlogit.header.Term": "Term",
    "rlogit.header.Coefficient": "Coefficient",
    "rlogit.header.Penalized coefficient": "Penalized coefficient",
    "rlogit.header.Centre": "Centre",
    "rlogit.header.Scale": "Scale",
    "rlogit.header.Source row": "Source row",
    "rlogit.header.Row identity": "Row identity",
    "rlogit.header.Label": "Label",
    "rlogit.header.Status": "Status",
    "rlogit.header.Fold": "Fold",
    "rlogit.header.Observed": "Observed",
    "rlogit.header.Event": "Event",
    "rlogit.header.Linear predictor": "Linear predictor",
    "rlogit.header.P(event)": "P(event)",
    "rlogit.header.Out-of-fold P(event)": "Out-of-fold P(event)",
    "rlogit.header.Reason": "Reason",
    "rlogit.header.λ": "λ",
    "rlogit.header.Mean log-loss": "Mean log-loss",
    "rlogit.header.Brier score": "Brier score",
    "rlogit.header.Predictor": "Predictor",
    "rlogit.header.Column": "Column",
    "rlogit.header.Note": "Note",
    "rlogit.header.cv": "Out-of-fold P(event) (λ = {value})",
    "rlogit.value.Used": "Used",
    "rlogit.value.Incomplete": "Incomplete",
    "rlogit.value.Excluded": "Excluded",
    "rlogit.value.Invalid value": "Invalid value",
    "rlogit.value.Predicted": "Predicted",
    "rlogit.value.Chosen": "Chosen",
    "rlogit.value.Candidate": "Candidate",
    "rlogit.value.Intercept": "Intercept",
    "rlogit.value.Yes": "Yes",
    "rlogit.value.No": "No",
    "rlogit.value.Converged": "Converged",
    "rlogit.value.Population standard deviation (n)": "Population standard deviation (n)",
    "rlogit.value.None (worksheet units)": "None (worksheet units)",
    "rlogit.value.Fixed lambda": "Fixed λ",
    "rlogit.value.Choose lambda by cross-validation": "Chosen by cross-validation",
    "rlogit.item.Response": "Response",
    "rlogit.item.Event class": "Event class",
    "rlogit.item.Other class": "Other class",
    "rlogit.item.Predictors": "Predictors",
    "rlogit.item.Standardize predictors": "Standardize predictors",
    "rlogit.item.Scale of the predictors": "Scale of the predictors",
    "rlogit.item.Lambda choice": "Lambda choice",
    "rlogit.item.Lambda": "λ",
    "rlogit.item.Lambda values tried": "λ values tried",
    "rlogit.item.Folds": "Folds",
    "rlogit.item.Seed": "Seed",
    "rlogit.item.Mean log-loss (cross-validation)": "Mean log-loss (cross-validation, chosen λ)",
    "rlogit.item.Constant in a training block": "Constant in a training block",
    "rlogit.item.Rows used": "Rows used",
    "rlogit.item.Events": "Events",
    "rlogit.item.Non-events": "Non-events",
    "rlogit.item.Rows incomplete": "Rows incomplete",
    "rlogit.item.Rows with invalid values": "Rows with invalid values",
    "rlogit.item.Rows excluded": "Rows excluded",
    "rlogit.item.Mean log-loss (training)": "Mean log-loss (training)",
    "rlogit.item.Brier score (training)": "Brier score (training)",
    "rlogit.item.Penalized objective": "Penalized objective",
    "rlogit.item.Fit status": "Fit status",
    "rlogit.item.Newton iterations (final fit)": "Newton iterations (final fit)",
    "rlogit.item.Largest gradient component": "Largest gradient component",
    "rlogit.item.Newton fits": "Newton fits",
    "rlogit.constant_item": "{name} (fold {fold})",
    "rlogit.reason.excluded": "Excluded cell in {name}",
    "rlogit.reason.missing": "Missing value in {name}",
    "rlogit.reason.invalid": "{name} cannot be read: {value}",
    "rlogit.reason.prediction_excluded": "Excluded cell in {columns}",
    "rlogit.reason.prediction_missing": "Missing value in {columns}",
    "rlogit.reason.prediction_number": "{column} is not a finite number: {value}",
    "rlogit.note.model": "The coefficients minimize the sum over the rows of log(1 + exp(η)) − y·η plus λ/2 × the sum "
                         "of the squared coefficients of the predictors, with η = intercept + coefficients × "
                         "predictors and y = 1 for the event class; the intercept is not penalized. P(event) = "
                         "1 / (1 + exp(−η)).",
    "rlogit.note.standard": "Standardize predictors: each predictor is centred on its mean and divided by its "
                            "population standard deviation (n) in the rows the model learns from; λ penalizes the "
                            "Penalized coefficients, which are on that scale. Coefficient = penalized coefficient / "
                            "scale.",
    "rlogit.note.unscaled": "Predictors not standardized: they are centred only, and λ penalizes the coefficients in "
                            "the units of the worksheet (Penalized coefficient = Coefficient).",
    "rlogit.note.newton": "Newton's method with a line search on the convex penalized objective, until a full step "
                          "changes no coefficient by more than 1e-10 (1 + the largest coefficient). The log-loss and "
                          "P(event) are computed in forms that stay exact for extreme linear predictors.",
    "rlogit.note.folds": "Folds: {folds}; the complete rows of the other class, then those of the event class, each in "
                         "worksheet order, are shuffled with one Python random.Random({seed}) and dealt to the folds "
                         "in turn; the second list starts where the first one ends (its length mod K).",
    "rlogit.note.cv": "In each fold the centres and the scales are computed from the training rows only and applied to "
                      "the held-out rows. Mean log-loss = mean over every complete row of the log-loss of its "
                      "out-of-fold prediction, one per row and per λ, on the same folds for every λ.",
    "rlogit.note.choice": "Chosen: the smallest mean log-loss; values within a relative 1e-12 of it count as equal and "
                          "the smallest λ among them is chosen. The final model is fitted with that λ on every "
                          "complete row.",
    "rlogit.note.validation": "Three log-losses are distinct: the cross-validated one chooses λ (measured after the "
                              "choice, it is not an external validation), the training one describes the final model "
                              "on its own rows, and the external predictions have none, because their class is not "
                              "read.",
    "rlogit.note.constant": "A predictor constant in the training rows of a fold has coefficient zero in that fold only "
                            "(see Constant in a training block in the summary).",
    "rlogit.note.external": "External predictions use the centres, the scales and the coefficients of the final model; "
                            "editing only that worksheet does not fit again.",
    "rlogit.note.scope": "Not reported: standard errors, p values and intervals of the coefficients (the formulas of "
                         "the ordinary logistic regression do not apply to a penalized estimate).",
    "rlogit.error.flag": "{name} must be true or false.",
    "rlogit.error.choice": "{name}: {value} is not one of the choices.",
    "rlogit.error.folds": "The number of folds must be a whole number from {low} to {high}.",
    "rlogit.error.seed": "The seed must be a whole number from {low} to {high}.",
    "rlogit.error.lambda": "Lambda must be a finite number greater than zero: {value} is not.",
    "rlogit.error.lambdas_list": "The lambda values must be a list of numbers.",
    "rlogit.error.lambdas_value": "Every lambda value must be a finite number greater than zero: {value} is not.",
    "rlogit.error.lambdas_repeat": "The lambda value {value} is listed twice.",
    "rlogit.error.lambdas_count": "Give from {low} to {high} distinct lambda values ({count} given).",
    "rlogit.error.unique": "The worksheet has two columns with the same name.",
    "rlogit.error.response_none": "Choose the response column.",
    "rlogit.error.exists": "The column {name} is not in the worksheet.",
    "rlogit.error.event_choose": "Choose the event class.",
    "rlogit.error.list": "The predictors must be a list of columns.",
    "rlogit.error.repeat": "The predictor {name} is listed twice.",
    "rlogit.error.response_predictor": "{name} is the response: it cannot also be a predictor.",
    "rlogit.error.few": "Choose at least one predictor.",
    "rlogit.error.many": "At most {limit} predictors ({count} chosen).",
    "rlogit.error.labels": "The row label column {name} is not in the worksheet.",
    "rlogit.error.rows": "At most {limit} rows can be used ({count} complete).",
    "rlogit.error.no_rows": "No row has the response and every predictor filled in.",
    "rlogit.error.outcomes_many": "The response {name} has {count} classes in the rows used: it needs exactly two.",
    "rlogit.error.one_outcome": "The response {name} has only the class {value} in the rows used: both classes are "
                                "needed.",
    "rlogit.error.event_class": "The event class {name} is not one of the classes of the rows used ({first}, "
                                "{second}).",
    "rlogit.error.constant": "The predictor {name} is constant in the rows used.",
    "rlogit.error.fold_class": "{folds} folds need at least as many rows of each class; the class {name} has {count}.",
    "rlogit.error.extreme": "The values are too large for a stable calculation: rescale the predictors.",
    "rlogit.error.not_finite": "The calculation did not give finite results: check for extreme values or rescale the "
                               "predictors.",
    "rlogit.error.convergence": "The fit with λ = {value} did not converge: rescale the predictors or use a larger "
                                "λ.",
    "rlogit.error.convergence_fold": "The fit with λ = {value} did not converge in fold {fold}: rescale the "
                                     "predictors or remove the smallest λ.",
    "rlogit.error.columns_shape": "The prediction columns must map each predictor to a column.",
    "rlogit.error.columns_unknown": "{name} is not a predictor of the model.",
    "rlogit.error.columns_missing": "Choose the column of the prediction sheet that holds {name}.",
    "rlogit.error.columns_twice": "The column {column} is chosen for both {first} and {second}.",
    "rlogit.error.labels_prediction": "The row label column of the prediction sheet must be a column name.",
    "rlogit.error.sheet_missing": "The prediction sheet {name} is not in the project.",
    "rlogit.error.sheet_same": "The prediction sheet {name} is the worksheet of the model: choose another one.",
    "rlogit.error.sheet_unique": "The prediction sheet {name} has two columns with the same name.",
    "rlogit.error.column_absent": "The column {column} chosen for {name} is not in the prediction sheet {sheet}.",
    "rlogit.error.labels_absent": "The row label column {column} is not in the prediction sheet {sheet}.",
    "rlogit.error.sheet_rows": "The prediction sheet has {count} rows: at most {limit} can be predicted.",
    "rlogit.error.sheet_extreme": "The values of the prediction sheet {sheet} are too large for a stable calculation.",
    "rlogit.graph.method": "Ridge logistic log-loss graph",
    "rlogit.graph.sheet": "Log-loss–λ",
    "rlogit.graph.title": "Binary ridge logistic regression: cross-validated log-loss by λ",
    "rlogit.graph.x": "λ (logarithmic scale)",
    "rlogit.graph.y": "Mean log-loss (cross-validation)",
    "rlogit.graph.line": "Mean log-loss",
    "rlogit.graph.chosen": "Chosen: λ = {value}, log-loss = {loss}",
    "rlogit.graph.missing": "The sheet this graph reads is not in the analysis.",
    "rlogit.graph.no_cv": "This graph needs the comparison sheet: the analysis now uses a fixed λ.",
}

IT = {
    "rlogit.method": "Regressione logistica binaria ridge",
    "rlogit.menu": "Regressione logistica binaria ridge…",
    "rlogit.field.response": "Risposta",
    "rlogit.field.event": "Esito evento",
    "rlogit.field.predictors": "Predittori",
    "rlogit.field.labels": "Etichette di riga",
    "rlogit.field.standardize": "Standardizza predittori",
    "rlogit.field.choice": "Scelta di lambda",
    "rlogit.field.lambda": "Lambda",
    "rlogit.field.lambdas": "Valori di lambda",
    "rlogit.field.folds": "Fold",
    "rlogit.field.seed": "Seme",
    "rlogit.field.linked": "Grafico collegato",
    "rlogit.field.sheet": "Foglio di previsione",
    "rlogit.field.columns": "Colonne di previsione",
    "rlogit.field.column": "Colonna",
    "rlogit.field.sheet_labels": "Etichette di riga della previsione",
    "rlogit.tab.data": "Dati",
    "rlogit.tab.model": "Modello",
    "rlogit.tab.prediction": "Previsioni",
    "rlogit.caption.none_column": "(nessuna)",
    "rlogit.caption.choose": "(scegli una colonna)",
    "rlogit.caption.missing_column": "{column} (mancante)",
    "rlogit.caption.missing_level": "{level} (non presente nelle righe usate)",
    "rlogit.caption.none_sheet": "(nessun foglio di previsione)",
    "rlogit.caption.missing_sheet": "{sheet} (mancante)",
    "rlogit.caption.unmapped": "(scegli una colonna)",
    "rlogit.order.up": "Su",
    "rlogit.order.down": "Giù",
    "rlogit.choice.Fixed lambda": "λ fisso",
    "rlogit.choice.Choose lambda by cross-validation": "Scegli λ con validazione incrociata",
    "rlogit.hint.data": "Una risposta con due esiti e da 1 a 32 predittori numerici, spuntati nell'ordine in cui i "
                        "risultati devono elencarli. Esiti separati e predittori collineari sono ammessi: la "
                        "penalizzazione mantiene finita la stima.",
    "rlogit.hint.event": "P(evento) è la probabilità di questo esito; l'altro esito è il riferimento.",
    "rlogit.hint.event_empty": "Scegli la risposta: qui compaiono i suoi esiti nelle righe usate.",
    "rlogit.hint.event_count": "Le righe usate hanno {count} esiti: la risposta ne richiede esattamente due.",
    "rlogit.hint.roles": "Risposta: {response}. Predittori: {predictors}.",
    "rlogit.hint.roles_none": "(nessuno)",
    "rlogit.hint.roles_rows": "Righe complete: {rows}.",
    "rlogit.hint.labels": "Una colonna che identifica le righe (per esempio ID). Viene copiata nelle tabelle per riga; "
                          "non entra nel modello.",
    "rlogit.hint.standardize": "Centra ogni predittore e lo divide per la sua deviazione standard della popolazione "
                               "(n) nelle righe da cui il modello impara, così λ pesa allo stesso modo ogni "
                               "predittore. Senza, λ penalizza i coefficienti nelle unità del foglio. L'intercetta non "
                               "è mai penalizzata; i coefficienti sono sempre dati anche nelle unità del foglio.",
    "rlogit.hint.fixed": "Il modello minimizza la somma delle log-loss delle righe + λ/2 × la somma dei quadrati dei "
                         "coefficienti, con questo λ (un numero finito maggiore di zero, per esempio 2,5 o 1e-3).",
    "rlogit.hint.cv": "Ogni λ della lista è valutato sugli stessi fold stratificati; in ogni fold centri e scale "
                      "vengono dalle sole righe di addestramento. Si sceglie la log-loss media fuori fold minima (il λ "
                      "più piccolo a parità) e il modello finale è stimato su tutte le righe complete. La validazione "
                      "incrociata sceglie λ: non è una validazione esterna.",
    "rlogit.hint.lambdas": "Da 2 a 32 valori distinti maggiori di zero, separati da punto e virgola. La lista "
                           "proposta 0,01; 0,1; 1; 10; 100; 1000 copre sei decadi: la perdita è una somma sulle righe, "
                           "quindi con più righe il λ utile cresce; allarga la lista se viene scelto il valore più "
                           "piccolo o il più grande. Si accetta anche il punto decimale.",
    "rlogit.hint.folds": "Ogni esito richiede almeno tante righe complete quanti sono i fold. Le righe di ciascun "
                         "esito, nell'ordine del foglio, vengono mescolate con il seme e distribuite a turno nei fold: "
                         "stessi dati e stesso seme danno sempre gli stessi fold.",
    "rlogit.hint.linked": "Aggiunge il grafico della log-loss media fuori fold in funzione di λ (asse logaritmico). "
                          "Legge il foglio del confronto: cambiarne lo stile non rifà mai la stima.",
    "rlogit.hint.prediction": "Facoltativo: P(evento) per le righe di un altro foglio del progetto, con centri, scale e "
                              "coefficienti del modello finale.",
    "rlogit.hint.mapping": "Ogni predittore legge una colonna del foglio di previsione; si propone la colonna con lo "
                           "stesso nome. Una riga con una cella vuota, esclusa o non leggibile conserva il motivo.",
    "rlogit.hint.no_sheet": "Il progetto non ha altri fogli su cui fare previsioni.",
    "rlogit.hint.prediction_changed": "Modificare solo il foglio di previsione aggiorna le previsioni senza rifare la "
                                      "stima.",
    "rlogit.table.Summary": "Riepilogo",
    "rlogit.table.Coefficients": "Coefficienti",
    "rlogit.table.Predictions": "Previsioni",
    "rlogit.table.Lambda comparison": "Confronto λ",
    "rlogit.table.Cross-validation folds": "Fold delle osservazioni",
    "rlogit.table.External predictions": "Previsioni esterne",
    "rlogit.table.Prediction mapping": "Associazione delle colonne",
    "rlogit.table.Notes": "Note",
    "rlogit.header.Item": "Voce",
    "rlogit.header.Value": "Valore",
    "rlogit.header.Term": "Termine",
    "rlogit.header.Coefficient": "Coefficiente",
    "rlogit.header.Penalized coefficient": "Coefficiente penalizzato",
    "rlogit.header.Centre": "Centro",
    "rlogit.header.Scale": "Scala",
    "rlogit.header.Source row": "Riga di origine",
    "rlogit.header.Row identity": "Identità di riga",
    "rlogit.header.Label": "Etichetta",
    "rlogit.header.Status": "Stato",
    "rlogit.header.Fold": "Fold",
    "rlogit.header.Observed": "Osservato",
    "rlogit.header.Event": "Evento",
    "rlogit.header.Linear predictor": "Predittore lineare",
    "rlogit.header.P(event)": "P(evento)",
    "rlogit.header.Out-of-fold P(event)": "P(evento) fuori fold",
    "rlogit.header.Reason": "Motivo",
    "rlogit.header.λ": "λ",
    "rlogit.header.Mean log-loss": "Log-loss media",
    "rlogit.header.Brier score": "Punteggio di Brier",
    "rlogit.header.Predictor": "Predittore",
    "rlogit.header.Column": "Colonna",
    "rlogit.header.Note": "Nota",
    "rlogit.header.cv": "P(evento) fuori fold (λ = {value})",
    "rlogit.value.Used": "Usata",
    "rlogit.value.Incomplete": "Incompleta",
    "rlogit.value.Excluded": "Esclusa",
    "rlogit.value.Invalid value": "Valore non valido",
    "rlogit.value.Predicted": "Prevista",
    "rlogit.value.Chosen": "Scelto",
    "rlogit.value.Candidate": "Candidato",
    "rlogit.value.Intercept": "Intercetta",
    "rlogit.value.Yes": "Sì",
    "rlogit.value.No": "No",
    "rlogit.value.Converged": "Convergenza raggiunta",
    "rlogit.value.Population standard deviation (n)": "Deviazione standard della popolazione (n)",
    "rlogit.value.None (worksheet units)": "Nessuna (unità del foglio)",
    "rlogit.value.Fixed lambda": "λ fisso",
    "rlogit.value.Choose lambda by cross-validation": "Scelto con validazione incrociata",
    "rlogit.item.Response": "Risposta",
    "rlogit.item.Event class": "Esito evento",
    "rlogit.item.Other class": "Altro esito",
    "rlogit.item.Predictors": "Predittori",
    "rlogit.item.Standardize predictors": "Standardizza predittori",
    "rlogit.item.Scale of the predictors": "Scala dei predittori",
    "rlogit.item.Lambda choice": "Scelta di λ",
    "rlogit.item.Lambda": "λ",
    "rlogit.item.Lambda values tried": "Valori di λ provati",
    "rlogit.item.Folds": "Fold",
    "rlogit.item.Seed": "Seme",
    "rlogit.item.Mean log-loss (cross-validation)": "Log-loss media (validazione incrociata, λ scelto)",
    "rlogit.item.Constant in a training block": "Costante in un blocco di addestramento",
    "rlogit.item.Rows used": "Righe usate",
    "rlogit.item.Events": "Eventi",
    "rlogit.item.Non-events": "Non eventi",
    "rlogit.item.Rows incomplete": "Righe incomplete",
    "rlogit.item.Rows with invalid values": "Righe con valori non validi",
    "rlogit.item.Rows excluded": "Righe escluse",
    "rlogit.item.Mean log-loss (training)": "Log-loss media (addestramento)",
    "rlogit.item.Brier score (training)": "Punteggio di Brier (addestramento)",
    "rlogit.item.Penalized objective": "Obiettivo penalizzato",
    "rlogit.item.Fit status": "Stato della stima",
    "rlogit.item.Newton iterations (final fit)": "Iterazioni di Newton (stima finale)",
    "rlogit.item.Largest gradient component": "Componente massima del gradiente",
    "rlogit.item.Newton fits": "Stime di Newton",
    "rlogit.constant_item": "{name} (fold {fold})",
    "rlogit.reason.excluded": "Cella esclusa in {name}",
    "rlogit.reason.missing": "Valore mancante in {name}",
    "rlogit.reason.invalid": "{name} non è leggibile: {value}",
    "rlogit.reason.prediction_excluded": "Cella esclusa in {columns}",
    "rlogit.reason.prediction_missing": "Valore mancante in {columns}",
    "rlogit.reason.prediction_number": "{column} non è un numero finito: {value}",
    "rlogit.note.model": "I coefficienti minimizzano la somma sulle righe di log(1 + exp(η)) − y·η più λ/2 × la somma "
                         "dei quadrati dei coefficienti dei predittori, con η = intercetta + coefficienti × predittori "
                         "e y = 1 per l'esito evento; l'intercetta non è penalizzata. P(evento) = 1 / (1 + exp(−η)).",
    "rlogit.note.standard": "Standardizza predittori: ogni predittore è centrato sulla media e diviso per la sua "
                            "deviazione standard della popolazione (n) nelle righe da cui il modello impara; λ "
                            "penalizza i coefficienti penalizzati, che sono su quella scala. Coefficiente = "
                            "coefficiente penalizzato / scala.",
    "rlogit.note.unscaled": "Predittori non standardizzati: sono solo centrati e λ penalizza i coefficienti nelle unità "
                            "del foglio (Coefficiente penalizzato = Coefficiente).",
    "rlogit.note.newton": "Metodo di Newton con ricerca lineare sull'obiettivo penalizzato convesso, finché un passo "
                          "intero non cambia alcun coefficiente di più di 1e-10 (1 + il coefficiente più grande). "
                          "Log-loss e P(evento) sono calcolate in forme che restano esatte per predittori lineari "
                          "estremi.",
    "rlogit.note.folds": "Fold: {folds}; le righe complete dell'altro esito, poi quelle dell'esito evento, ciascuna "
                         "nell'ordine del foglio, sono mescolate con un unico random.Random({seed}) di Python e "
                         "distribuite a turno nei fold; la seconda lista riparte dove finisce la prima (la sua "
                         "lunghezza mod K).",
    "rlogit.note.cv": "In ogni fold centri e scale si calcolano dalle sole righe di addestramento e si applicano alle "
                      "righe escluse. Log-loss media = media su tutte le righe complete della log-loss della loro "
                      "previsione fuori fold, una per riga e per λ, sugli stessi fold per ogni λ.",
    "rlogit.note.choice": "Scelto: la log-loss media minima; i valori entro un 1e-12 relativo dal minimo contano come "
                          "uguali e fra questi si sceglie il λ più piccolo. Il modello finale è stimato con quel λ su "
                          "tutte le righe complete.",
    "rlogit.note.validation": "Le log-loss sono tre e distinte: quella della validazione incrociata sceglie λ "
                              "(misurata dopo la scelta, non è una validazione esterna), quella di addestramento "
                              "descrive il modello finale sulle sue righe, e le previsioni esterne non ne hanno, perché "
                              "il loro esito non viene letto.",
    "rlogit.note.constant": "Un predittore costante nelle righe di addestramento di un fold ha coefficiente zero solo "
                            "in quel fold (vedi Costante in un blocco di addestramento nel riepilogo).",
    "rlogit.note.external": "Le previsioni esterne usano centri, scale e coefficienti del modello finale; modificare "
                            "solo quel foglio non rifà la stima.",
    "rlogit.note.scope": "Non riportati: errori standard, valori p e intervalli dei coefficienti (le formule della "
                         "regressione logistica ordinaria non valgono per una stima penalizzata).",
    "rlogit.error.flag": "{name} deve essere vero o falso.",
    "rlogit.error.choice": "{name}: {value} non è una delle scelte.",
    "rlogit.error.folds": "Il numero di fold deve essere un intero da {low} a {high}.",
    "rlogit.error.seed": "Il seme deve essere un intero da {low} a {high}.",
    "rlogit.error.lambda": "Lambda deve essere un numero finito maggiore di zero: {value} non lo è.",
    "rlogit.error.lambdas_list": "I valori di lambda devono essere un elenco di numeri.",
    "rlogit.error.lambdas_value": "Ogni valore di lambda deve essere un numero finito maggiore di zero: {value} non "
                                  "lo è.",
    "rlogit.error.lambdas_repeat": "Il valore di lambda {value} è elencato due volte.",
    "rlogit.error.lambdas_count": "Indica da {low} a {high} valori di lambda distinti (indicati: {count}).",
    "rlogit.error.unique": "Il foglio ha due colonne con lo stesso nome.",
    "rlogit.error.response_none": "Scegli la colonna della risposta.",
    "rlogit.error.exists": "La colonna {name} non è nel foglio.",
    "rlogit.error.event_choose": "Scegli l'esito evento.",
    "rlogit.error.list": "I predittori devono essere un elenco di colonne.",
    "rlogit.error.repeat": "Il predittore {name} è elencato due volte.",
    "rlogit.error.response_predictor": "{name} è la risposta: non può essere anche un predittore.",
    "rlogit.error.few": "Scegli almeno un predittore.",
    "rlogit.error.many": "Al massimo {limit} predittori (scelti: {count}).",
    "rlogit.error.labels": "La colonna delle etichette {name} non è nel foglio.",
    "rlogit.error.rows": "Si possono usare al massimo {limit} righe ({count} complete).",
    "rlogit.error.no_rows": "Nessuna riga ha la risposta e tutti i predittori compilati.",
    "rlogit.error.outcomes_many": "La risposta {name} ha {count} esiti nelle righe usate: ne servono esattamente due.",
    "rlogit.error.one_outcome": "La risposta {name} ha solo l'esito {value} nelle righe usate: servono entrambi gli "
                                "esiti.",
    "rlogit.error.event_class": "L'esito evento {name} non è fra gli esiti delle righe usate ({first}, {second}).",
    "rlogit.error.constant": "Il predittore {name} è costante nelle righe usate.",
    "rlogit.error.fold_class": "{folds} fold richiedono almeno altrettante righe per esito; l'esito {name} ne ha "
                               "{count}.",
    "rlogit.error.extreme": "I valori sono troppo grandi per un calcolo stabile: cambia la scala dei predittori.",
    "rlogit.error.not_finite": "Il calcolo non ha dato risultati finiti: controlla i valori estremi o cambia la scala "
                               "dei predittori.",
    "rlogit.error.convergence": "La stima con λ = {value} non ha raggiunto la convergenza: cambia la scala dei "
                                "predittori o usa un λ più grande.",
    "rlogit.error.convergence_fold": "La stima con λ = {value} non ha raggiunto la convergenza nel fold {fold}: "
                                     "cambia la scala dei predittori o togli il λ più piccolo.",
    "rlogit.error.columns_shape": "Le colonne di previsione devono associare ogni predittore a una colonna.",
    "rlogit.error.columns_unknown": "{name} non è un predittore del modello.",
    "rlogit.error.columns_missing": "Scegli la colonna del foglio di previsione che contiene {name}.",
    "rlogit.error.columns_twice": "La colonna {column} è scelta sia per {first} sia per {second}.",
    "rlogit.error.labels_prediction": "La colonna delle etichette del foglio di previsione deve essere un nome di "
                                      "colonna.",
    "rlogit.error.sheet_missing": "Il foglio di previsione {name} non è nel progetto.",
    "rlogit.error.sheet_same": "Il foglio di previsione {name} è il foglio del modello: scegline un altro.",
    "rlogit.error.sheet_unique": "Il foglio di previsione {name} ha due colonne con lo stesso nome.",
    "rlogit.error.column_absent": "La colonna {column} scelta per {name} non è nel foglio di previsione {sheet}.",
    "rlogit.error.labels_absent": "La colonna delle etichette {column} non è nel foglio di previsione {sheet}.",
    "rlogit.error.sheet_rows": "Il foglio di previsione ha {count} righe: se ne possono prevedere al massimo {limit}.",
    "rlogit.error.sheet_extreme": "I valori del foglio di previsione {sheet} sono troppo grandi per un calcolo "
                                  "stabile.",
    "rlogit.graph.method": "Grafico log-loss della logistica ridge",
    "rlogit.graph.sheet": "Log-loss–λ",
    "rlogit.graph.title": "Regressione logistica binaria ridge: log-loss della validazione incrociata per λ",
    "rlogit.graph.x": "λ (scala logaritmica)",
    "rlogit.graph.y": "Log-loss media (validazione incrociata)",
    "rlogit.graph.line": "Log-loss media",
    "rlogit.graph.chosen": "Scelto: λ = {value}, log-loss = {loss}",
    "rlogit.graph.missing": "Il foglio che questo grafico legge non è nell'analisi.",
    "rlogit.graph.no_cv": "Questo grafico richiede il foglio del confronto: l'analisi ora usa un λ fisso.",
}
