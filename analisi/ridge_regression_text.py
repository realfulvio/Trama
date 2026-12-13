"""Captions, hints, result labels and messages of the ridge regression, in English and Italian.

The English ``ridge.error.`` entries are the exact messages raised by ``ridge_regression`` (``str.format``), and
``ridge.reason.`` / ``ridge.note.`` the canonical sentences of the result tables; ``ridge_regression_labels`` turns them
into Italian with the same keys. Each placeholder appears once in a text (the translation reads them back with one named
group each). Recipes keep the English field names, so nothing here reaches a calculation. This module is a leaf: it
imports nothing from the package.
"""

EN = {
    "ridge.method": "Ridge regression",
    "ridge.menu": "Ridge regression…",
    "ridge.field.response": "Response",
    "ridge.field.predictors": "Predictors",
    "ridge.field.labels": "Row labels",
    "ridge.field.standardize": "Standardize predictors",
    "ridge.field.choice": "Lambda choice",
    "ridge.field.lambda": "Lambda",
    "ridge.field.lambdas": "Lambda values",
    "ridge.field.folds": "Folds",
    "ridge.field.seed": "Seed",
    "ridge.field.linked": "Linked graph",
    "ridge.tab.data": "Data",
    "ridge.tab.model": "Model",
    "ridge.caption.none_column": "(none)",
    "ridge.caption.choose": "(choose a column)",
    "ridge.caption.missing_column": "{column} (missing)",
    "ridge.order.up": "Up",
    "ridge.order.down": "Down",
    "ridge.choice.Fixed lambda": "Fixed λ",
    "ridge.choice.Choose lambda by cross-validation": "Choose λ by cross-validation",
    "ridge.hint.data": "One numeric response and from 1 to 64 numeric predictors, ticked in the order the results "
                       "should list them. Collinear predictors are allowed: the penalty keeps the estimate stable.",
    "ridge.hint.roles": "Response: {response}. Predictors: {predictors}.",
    "ridge.hint.roles_none": "(none)",
    "ridge.hint.roles_rows": "Complete rows: {rows}.",
    "ridge.hint.labels": "A column that identifies the rows (for example ID). It is copied into the row tables; it "
                         "does not enter the model.",
    "ridge.hint.standardize": "Centres each predictor and divides it by its population standard deviation (n) in "
                              "the rows the model learns from, so λ weighs every predictor alike. Without it λ "
                              "penalizes the coefficients in the units of the worksheet. The intercept is never "
                              "penalized; coefficients are always also given in worksheet units.",
    "ridge.hint.fixed": "The model minimizes the sum of squared residuals + λ × the sum of the squared coefficients, "
                        "with this λ (a finite number greater than zero, for example 2.5 or 1e-3).",
    "ridge.hint.cv": "Every λ of the list is scored on the same folds; in each fold the centres and the scales come "
                     "from the training rows only. The smallest RMSE is chosen (the smallest λ on a tie) and the final "
                     "model is fitted on every complete row. The cross-validation chooses λ: it is not an external "
                     "validation.",
    "ridge.hint.lambdas": "From 2 to 32 distinct values greater than zero, separated by semicolons (for example "
                          "0.01; 0.1; 1; 10). A decimal comma is accepted.",
    "ridge.hint.folds": "The complete rows, in worksheet order, are shuffled with the seed and dealt to the folds in "
                        "turn: the same data and seed always give the same folds.",
    "ridge.hint.linked": "Adds the graph of the cross-validated RMSE against λ (logarithmic axis). It reads the "
                         "comparison sheet: changing its style never fits again.",
    "ridge.table.Summary": "Summary",
    "ridge.table.Coefficients": "Coefficients",
    "ridge.table.Predictions and residuals": "Predictions and residuals",
    "ridge.table.Lambda comparison": "Lambda comparison",
    "ridge.table.Cross-validation folds": "Cross-validation folds",
    "ridge.table.Notes": "Notes",
    "ridge.header.Item": "Item",
    "ridge.header.Value": "Value",
    "ridge.header.Term": "Term",
    "ridge.header.Coefficient": "Coefficient",
    "ridge.header.Penalized coefficient": "Penalized coefficient",
    "ridge.header.Centre": "Centre",
    "ridge.header.Scale": "Scale",
    "ridge.header.Source row": "Source row",
    "ridge.header.Row identity": "Row identity",
    "ridge.header.Label": "Label",
    "ridge.header.Status": "Status",
    "ridge.header.Fold": "Fold",
    "ridge.header.Observed": "Observed",
    "ridge.header.Fitted": "Fitted",
    "ridge.header.Residual": "Residual",
    "ridge.header.Out-of-fold prediction": "Out-of-fold prediction",
    "ridge.header.Out-of-fold residual": "Out-of-fold residual",
    "ridge.header.Reason": "Reason",
    "ridge.header.λ": "λ",
    "ridge.header.MSE": "MSE",
    "ridge.header.RMSE": "RMSE",
    "ridge.header.Effective degrees of freedom": "Effective degrees of freedom",
    "ridge.header.Note": "Note",
    "ridge.header.cv": "Out-of-fold prediction (λ = {value})",
    "ridge.value.Used": "Used",
    "ridge.value.Incomplete": "Incomplete",
    "ridge.value.Excluded": "Excluded",
    "ridge.value.Invalid value": "Invalid value",
    "ridge.value.Chosen": "Chosen",
    "ridge.value.Candidate": "Candidate",
    "ridge.value.Intercept": "Intercept",
    "ridge.value.Yes": "Yes",
    "ridge.value.No": "No",
    "ridge.value.Population standard deviation (n)": "Population standard deviation (n)",
    "ridge.value.None (worksheet units)": "None (worksheet units)",
    "ridge.value.Fixed lambda": "Fixed λ",
    "ridge.value.Choose lambda by cross-validation": "Chosen by cross-validation",
    "ridge.item.Response": "Response",
    "ridge.item.Predictors": "Predictors",
    "ridge.item.Standardize predictors": "Standardize predictors",
    "ridge.item.Scale of the predictors": "Scale of the predictors",
    "ridge.item.Response centre": "Response centre",
    "ridge.item.Lambda choice": "Lambda choice",
    "ridge.item.Lambda": "λ",
    "ridge.item.Lambda values tried": "λ values tried",
    "ridge.item.Folds": "Folds",
    "ridge.item.Seed": "Seed",
    "ridge.item.RMSE (cross-validation)": "RMSE (cross-validation)",
    "ridge.item.Constant in a training block": "Constant in a training block",
    "ridge.item.Rows used": "Rows used",
    "ridge.item.Rows incomplete": "Rows incomplete",
    "ridge.item.Rows with invalid values": "Rows with invalid values",
    "ridge.item.Rows excluded": "Rows excluded",
    "ridge.item.R squared (training)": "R squared (training)",
    "ridge.item.RMSE (training)": "RMSE (training)",
    "ridge.item.Effective degrees of freedom": "Effective degrees of freedom",
    "ridge.item.Decompositions (SVD)": "Decompositions (SVD)",
    "ridge.constant_item": "{name} (fold {fold})",
    "ridge.reason.excluded": "Excluded cell in {name}",
    "ridge.reason.missing": "Missing value in {name}",
    "ridge.reason.invalid": "{name} is not a finite number: {value}",
    "ridge.note.model": "The coefficients minimize the sum of squared residuals + λ × the sum of the squared "
                        "coefficients of the predictors; the intercept is not penalized. Fitted value = intercept + "
                        "sum of coefficient × predictor, in the units of the worksheet.",
    "ridge.note.standard": "Standardize predictors: each predictor is centred on its mean and divided by its "
                           "population standard deviation (n) in the rows the model learns from; λ penalizes the "
                           "Penalized coefficients, which are on that scale. Coefficient = penalized coefficient / "
                           "scale.",
    "ridge.note.unscaled": "Predictors not standardized: they are centred only, and λ penalizes the coefficients in "
                           "the units of the worksheet (Penalized coefficient = Coefficient).",
    "ridge.note.svd": "Calculated from a singular value decomposition of the centred predictors, which stays stable "
                      "with collinear predictors; one decomposition per training block serves every λ.",
    "ridge.note.folds": "Folds: {folds}; the complete rows in worksheet order are permuted with Python's "
                        "random.Random({seed}).shuffle and position i of the permutation goes to fold i mod K + 1, "
                        "where K is the number of folds.",
    "ridge.note.cv": "In each fold the centres and the scales are computed from the training rows only and applied to "
                     "the held-out rows. RMSE = square root of the sum of the squared out-of-fold errors of every "
                     "complete row divided by their number.",
    "ridge.note.choice": "Chosen: the smallest RMSE; values within a relative 1e-12 of it count as equal and the "
                         "smallest λ among them is chosen. The final model is fitted with that λ on every complete "
                         "row.",
    "ridge.note.validation": "The cross-validation serves to choose λ: its RMSE, measured after the choice, is not an "
                             "external validation of the final model.",
    "ridge.note.constant": "A predictor constant in the training rows of a fold contributes zero in that fold only "
                           "(see Constant in a training block in the summary).",
    "ridge.note.scope": "Not reported: p values and intervals of the coefficients (the ordinary least squares "
                        "formulas do not apply to a penalized estimate).",
    "ridge.error.flag": "{name} must be true or false.",
    "ridge.error.choice": "{name}: {value} is not one of the choices.",
    "ridge.error.folds": "The number of folds must be a whole number from {low} to {high}.",
    "ridge.error.seed": "The seed must be a whole number from {low} to {high}.",
    "ridge.error.lambda": "Lambda must be a finite number greater than zero: {value} is not.",
    "ridge.error.lambdas_list": "The lambda values must be a list of numbers.",
    "ridge.error.lambdas_value": "Every lambda value must be a finite number greater than zero: {value} is not.",
    "ridge.error.lambdas_repeat": "The lambda value {value} is listed twice.",
    "ridge.error.lambdas_count": "Give from {low} to {high} distinct lambda values ({count} given).",
    "ridge.error.unique": "The worksheet has two columns with the same name.",
    "ridge.error.response_none": "Choose the response column.",
    "ridge.error.exists": "The column {name} is not in the worksheet.",
    "ridge.error.list": "The predictors must be a list of columns.",
    "ridge.error.repeat": "The predictor {name} is listed twice.",
    "ridge.error.response_predictor": "{name} is the response: it cannot also be a predictor.",
    "ridge.error.few": "Choose at least one predictor.",
    "ridge.error.many": "At most {limit} predictors ({count} chosen).",
    "ridge.error.labels": "The row label column {name} is not in the worksheet.",
    "ridge.error.rows": "At most {limit} rows can be used ({count} complete).",
    "ridge.error.too_few": "Only {count} complete rows: the final model needs at least 2.",
    "ridge.error.constant": "The predictor {name} is constant in the rows used.",
    "ridge.error.folds_rows": "{folds} folds need as many complete rows; there are {rows}.",
    "ridge.error.fold_rows": "Fold {fold} leaves {rows} training rows: at least 2 are needed.",
    "ridge.error.extreme": "The values are too large for a stable calculation: rescale the response or the predictors.",
    "ridge.error.not_finite": "The calculation did not give finite results: check for extreme values or rescale the "
                              "variables.",
    "ridge.graph.method": "Ridge RMSE graph",
    "ridge.graph.sheet": "RMSE–λ",
    "ridge.graph.title": "Ridge regression: cross-validated RMSE by λ",
    "ridge.graph.x": "λ (logarithmic scale)",
    "ridge.graph.y": "RMSE (cross-validation)",
    "ridge.graph.line": "RMSE",
    "ridge.graph.chosen": "Chosen: λ = {value}, RMSE = {rmse}",
    "ridge.graph.missing": "The sheet this graph reads is not in the analysis.",
    "ridge.graph.no_cv": "This graph needs the comparison sheet: the analysis now uses a fixed λ.",
}

IT = {
    "ridge.method": "Regressione ridge",
    "ridge.menu": "Regressione ridge…",
    "ridge.field.response": "Risposta",
    "ridge.field.predictors": "Predittori",
    "ridge.field.labels": "Etichette di riga",
    "ridge.field.standardize": "Standardizza predittori",
    "ridge.field.choice": "Scelta di lambda",
    "ridge.field.lambda": "Lambda",
    "ridge.field.lambdas": "Valori di lambda",
    "ridge.field.folds": "Fold",
    "ridge.field.seed": "Seme",
    "ridge.field.linked": "Grafico collegato",
    "ridge.tab.data": "Dati",
    "ridge.tab.model": "Modello",
    "ridge.caption.none_column": "(nessuna)",
    "ridge.caption.choose": "(scegli una colonna)",
    "ridge.caption.missing_column": "{column} (mancante)",
    "ridge.order.up": "Su",
    "ridge.order.down": "Giù",
    "ridge.choice.Fixed lambda": "λ fisso",
    "ridge.choice.Choose lambda by cross-validation": "Scegli λ con validazione incrociata",
    "ridge.hint.data": "Una risposta numerica e da 1 a 64 predittori numerici, spuntati nell'ordine in cui i risultati "
                       "devono elencarli. I predittori collineari sono ammessi: la penalizzazione mantiene stabile la "
                       "stima.",
    "ridge.hint.roles": "Risposta: {response}. Predittori: {predictors}.",
    "ridge.hint.roles_none": "(nessuno)",
    "ridge.hint.roles_rows": "Righe complete: {rows}.",
    "ridge.hint.labels": "Una colonna che identifica le righe (per esempio ID). Viene copiata nelle tabelle per riga; "
                         "non entra nel modello.",
    "ridge.hint.standardize": "Centra ogni predittore e lo divide per la sua deviazione standard della popolazione "
                              "(n) nelle righe da cui il modello impara, così λ pesa allo stesso modo ogni predittore. "
                              "Senza, λ penalizza i coefficienti nelle unità del foglio. L'intercetta non è mai "
                              "penalizzata; i coefficienti sono sempre dati anche nelle unità del foglio.",
    "ridge.hint.fixed": "Il modello minimizza la somma dei quadrati dei residui + λ × la somma dei quadrati dei "
                        "coefficienti, con questo λ (un numero finito maggiore di zero, per esempio 2,5 o 1e-3).",
    "ridge.hint.cv": "Ogni λ della lista è valutato sugli stessi fold; in ogni fold centri e scale vengono dalle sole "
                     "righe di addestramento. Si sceglie l'RMSE minimo (il λ più piccolo a parità) e il modello finale "
                     "è stimato su tutte le righe complete. La validazione incrociata sceglie λ: non è una validazione "
                     "esterna.",
    "ridge.hint.lambdas": "Da 2 a 32 valori distinti maggiori di zero, separati da punto e virgola (per esempio "
                          "0,01; 0,1; 1; 10). Si accetta anche il punto decimale.",
    "ridge.hint.folds": "Le righe complete, nell'ordine del foglio, vengono mescolate con il seme e distribuite a turno "
                        "nei fold: stessi dati e stesso seme danno sempre gli stessi fold.",
    "ridge.hint.linked": "Aggiunge il grafico dell'RMSE della validazione incrociata in funzione di λ (asse "
                         "logaritmico). Legge il foglio del confronto: cambiarne lo stile non rifà mai la stima.",
    "ridge.table.Summary": "Riepilogo",
    "ridge.table.Coefficients": "Coefficienti",
    "ridge.table.Predictions and residuals": "Previsioni e residui",
    "ridge.table.Lambda comparison": "Confronto λ",
    "ridge.table.Cross-validation folds": "Fold delle osservazioni",
    "ridge.table.Notes": "Note",
    "ridge.header.Item": "Voce",
    "ridge.header.Value": "Valore",
    "ridge.header.Term": "Termine",
    "ridge.header.Coefficient": "Coefficiente",
    "ridge.header.Penalized coefficient": "Coefficiente penalizzato",
    "ridge.header.Centre": "Centro",
    "ridge.header.Scale": "Scala",
    "ridge.header.Source row": "Riga di origine",
    "ridge.header.Row identity": "Identità di riga",
    "ridge.header.Label": "Etichetta",
    "ridge.header.Status": "Stato",
    "ridge.header.Fold": "Fold",
    "ridge.header.Observed": "Osservato",
    "ridge.header.Fitted": "Stimato",
    "ridge.header.Residual": "Residuo",
    "ridge.header.Out-of-fold prediction": "Previsione fuori fold",
    "ridge.header.Out-of-fold residual": "Residuo fuori fold",
    "ridge.header.Reason": "Motivo",
    "ridge.header.λ": "λ",
    "ridge.header.MSE": "MSE",
    "ridge.header.RMSE": "RMSE",
    "ridge.header.Effective degrees of freedom": "Gradi di libertà effettivi",
    "ridge.header.Note": "Nota",
    "ridge.header.cv": "Previsione fuori fold (λ = {value})",
    "ridge.value.Used": "Usata",
    "ridge.value.Incomplete": "Incompleta",
    "ridge.value.Excluded": "Esclusa",
    "ridge.value.Invalid value": "Valore non valido",
    "ridge.value.Chosen": "Scelto",
    "ridge.value.Candidate": "Candidato",
    "ridge.value.Intercept": "Intercetta",
    "ridge.value.Yes": "Sì",
    "ridge.value.No": "No",
    "ridge.value.Population standard deviation (n)": "Deviazione standard della popolazione (n)",
    "ridge.value.None (worksheet units)": "Nessuna (unità del foglio)",
    "ridge.value.Fixed lambda": "λ fisso",
    "ridge.value.Choose lambda by cross-validation": "Scelto con validazione incrociata",
    "ridge.item.Response": "Risposta",
    "ridge.item.Predictors": "Predittori",
    "ridge.item.Standardize predictors": "Standardizza predittori",
    "ridge.item.Scale of the predictors": "Scala dei predittori",
    "ridge.item.Response centre": "Centro della risposta",
    "ridge.item.Lambda choice": "Scelta di λ",
    "ridge.item.Lambda": "λ",
    "ridge.item.Lambda values tried": "Valori di λ provati",
    "ridge.item.Folds": "Fold",
    "ridge.item.Seed": "Seme",
    "ridge.item.RMSE (cross-validation)": "RMSE (validazione incrociata)",
    "ridge.item.Constant in a training block": "Costante in un blocco di addestramento",
    "ridge.item.Rows used": "Righe usate",
    "ridge.item.Rows incomplete": "Righe incomplete",
    "ridge.item.Rows with invalid values": "Righe con valori non validi",
    "ridge.item.Rows excluded": "Righe escluse",
    "ridge.item.R squared (training)": "R² (addestramento)",
    "ridge.item.RMSE (training)": "RMSE (addestramento)",
    "ridge.item.Effective degrees of freedom": "Gradi di libertà effettivi",
    "ridge.item.Decompositions (SVD)": "Decomposizioni (SVD)",
    "ridge.constant_item": "{name} (fold {fold})",
    "ridge.reason.excluded": "Cella esclusa in {name}",
    "ridge.reason.missing": "Valore mancante in {name}",
    "ridge.reason.invalid": "{name} non è un numero finito: {value}",
    "ridge.note.model": "I coefficienti minimizzano la somma dei quadrati dei residui + λ × la somma dei quadrati dei "
                        "coefficienti dei predittori; l'intercetta non è penalizzata. Valore stimato = intercetta + "
                        "somma di coefficiente × predittore, nelle unità del foglio.",
    "ridge.note.standard": "Standardizza predittori: ogni predittore è centrato sulla media e diviso per la sua "
                           "deviazione standard della popolazione (n) nelle righe da cui il modello impara; λ "
                           "penalizza i coefficienti penalizzati, che sono su quella scala. Coefficiente = "
                           "coefficiente penalizzato / scala.",
    "ridge.note.unscaled": "Predittori non standardizzati: sono solo centrati e λ penalizza i coefficienti nelle unità "
                           "del foglio (Coefficiente penalizzato = Coefficiente).",
    "ridge.note.svd": "Calcolato da una decomposizione ai valori singolari dei predittori centrati, che resta stabile "
                      "con predittori collineari; una sola decomposizione per blocco di addestramento serve tutti i "
                      "valori di λ.",
    "ridge.note.folds": "Fold: {folds}; le righe complete nell'ordine del foglio sono permutate con "
                        "random.Random({seed}).shuffle di Python e la posizione i della permutazione va nel fold "
                        "i mod K + 1, dove K è il numero di fold.",
    "ridge.note.cv": "In ogni fold centri e scale si calcolano dalle sole righe di addestramento e si applicano alle "
                     "righe escluse. RMSE = radice quadrata della somma dei quadrati degli errori fuori fold di tutte "
                     "le righe complete divisa per il loro numero.",
    "ridge.note.choice": "Scelto: l'RMSE minimo; i valori entro un 1e-12 relativo dal minimo contano come uguali e fra "
                         "questi si sceglie il λ più piccolo. Il modello finale è stimato con quel λ su tutte le righe "
                         "complete.",
    "ridge.note.validation": "La validazione incrociata serve a scegliere λ: il suo RMSE, misurato dopo la scelta, non "
                             "è una validazione esterna del modello finale.",
    "ridge.note.constant": "Un predittore costante nelle righe di addestramento di un fold contribuisce zero solo in "
                           "quel fold (vedi Costante in un blocco di addestramento nel riepilogo).",
    "ridge.note.scope": "Non riportati: valori p e intervalli dei coefficienti (le formule dei minimi quadrati "
                        "ordinari non valgono per una stima penalizzata).",
    "ridge.error.flag": "{name} deve essere vero o falso.",
    "ridge.error.choice": "{name}: {value} non è una delle scelte.",
    "ridge.error.folds": "Il numero di fold deve essere un intero da {low} a {high}.",
    "ridge.error.seed": "Il seme deve essere un intero da {low} a {high}.",
    "ridge.error.lambda": "Lambda deve essere un numero finito maggiore di zero: {value} non lo è.",
    "ridge.error.lambdas_list": "I valori di lambda devono essere un elenco di numeri.",
    "ridge.error.lambdas_value": "Ogni valore di lambda deve essere un numero finito maggiore di zero: {value} non lo "
                                 "è.",
    "ridge.error.lambdas_repeat": "Il valore di lambda {value} è elencato due volte.",
    "ridge.error.lambdas_count": "Indica da {low} a {high} valori di lambda distinti (indicati: {count}).",
    "ridge.error.unique": "Il foglio ha due colonne con lo stesso nome.",
    "ridge.error.response_none": "Scegli la colonna della risposta.",
    "ridge.error.exists": "La colonna {name} non è nel foglio.",
    "ridge.error.list": "I predittori devono essere un elenco di colonne.",
    "ridge.error.repeat": "Il predittore {name} è elencato due volte.",
    "ridge.error.response_predictor": "{name} è la risposta: non può essere anche un predittore.",
    "ridge.error.few": "Scegli almeno un predittore.",
    "ridge.error.many": "Al massimo {limit} predittori (scelti: {count}).",
    "ridge.error.labels": "La colonna delle etichette {name} non è nel foglio.",
    "ridge.error.rows": "Si possono usare al massimo {limit} righe ({count} complete).",
    "ridge.error.too_few": "Solo {count} righe complete: il modello finale ne richiede almeno 2.",
    "ridge.error.constant": "Il predittore {name} è costante nelle righe usate.",
    "ridge.error.folds_rows": "{folds} fold richiedono altrettante righe complete; ce ne sono {rows}.",
    "ridge.error.fold_rows": "Il fold {fold} lascia {rows} righe di addestramento: ne servono almeno 2.",
    "ridge.error.extreme": "I valori sono troppo grandi per un calcolo stabile: cambia la scala della risposta o dei "
                           "predittori.",
    "ridge.error.not_finite": "Il calcolo non ha dato risultati finiti: controlla i valori estremi o cambia la scala "
                              "delle variabili.",
    "ridge.graph.method": "Grafico RMSE della ridge",
    "ridge.graph.sheet": "RMSE–λ",
    "ridge.graph.title": "Regressione ridge: RMSE della validazione incrociata per λ",
    "ridge.graph.x": "λ (scala logaritmica)",
    "ridge.graph.y": "RMSE (validazione incrociata)",
    "ridge.graph.line": "RMSE",
    "ridge.graph.chosen": "Scelto: λ = {value}, RMSE = {rmse}",
    "ridge.graph.missing": "Il foglio che questo grafico legge non è nell'analisi.",
    "ridge.graph.no_cv": "Questo grafico richiede il foglio del confronto: l'analisi ora usa un λ fisso.",
}
