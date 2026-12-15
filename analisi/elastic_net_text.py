"""Captions, hints, result labels and messages of the elastic net regression, in English and Italian.

The English ``enet.error.`` entries are the exact messages raised by ``elastic_net`` (``str.format``), and
``enet.reason.`` / ``enet.note.`` the canonical sentences of the result tables; ``elastic_net_labels`` turns them into
Italian with the same keys. Each placeholder appears once in a text (the translation reads them back with one named group
each). Recipes keep the English field names, so nothing here reaches a calculation. This module is a leaf: it imports
nothing from the package.
"""

EN = {
    "enet.method": "Elastic net regression",
    "enet.menu": "Elastic net regression…",
    "enet.field.response": "Response",
    "enet.field.predictors": "Predictors",
    "enet.field.labels": "Row labels",
    "enet.field.alpha": "Alpha",
    "enet.field.standardize": "Standardize predictors",
    "enet.field.choice": "Lambda choice",
    "enet.field.lambda": "Lambda",
    "enet.field.lambdas": "Lambda values",
    "enet.field.assignment": "Fold assignment",
    "enet.field.folds": "Folds",
    "enet.field.seed": "Seed",
    "enet.field.fold_column": "Fold column",
    "enet.field.rule": "Lambda rule",
    "enet.field.linked": "Linked graphs",
    "enet.field.sheet": "Prediction sheet",
    "enet.field.columns": "Prediction columns",
    "enet.field.column": "Column",
    "enet.field.sheet_labels": "Prediction row labels",
    "enet.tab.data": "Data",
    "enet.tab.penalty": "Penalty",
    "enet.tab.validation": "Validation",
    "enet.tab.prediction": "Prediction",
    "enet.tab.graphs": "Graphs",
    "enet.caption.none_column": "(none)",
    "enet.caption.choose": "(choose a column)",
    "enet.caption.missing_column": "{column} (missing)",
    "enet.caption.none_sheet": "(no prediction sheet)",
    "enet.caption.missing_sheet": "{sheet} (missing)",
    "enet.caption.unmapped": "(choose a column)",
    "enet.order.up": "Up",
    "enet.order.down": "Down",
    "enet.choice.Fixed lambda": "Fixed λ",
    "enet.choice.Choose lambda by cross-validation": "Choose λ by cross-validation",
    "enet.choice.Random with seed": "Random with seed",
    "enet.choice.Fold column": "From a fold column",
    "enet.choice.Minimum mean MSE": "Minimum mean MSE",
    "enet.choice.One standard error": "One standard error",
    "enet.hint.data": "A numeric response and from 1 to 32 numeric predictors ticked in the order the results should "
                      "list them. A row is used when the response, every predictor and the fold (when it comes from "
                      "a column) hold numbers and no cell is excluded.",
    "enet.hint.roles": "Response: {response}. Predictors: {predictors}.",
    "enet.hint.roles_none": "(none)",
    "enet.hint.roles_rows": "Complete rows: {rows}.",
    "enet.hint.labels": "A column that identifies the rows (for example ID). It is copied into the row tables; it "
                        "does not enter the model.",
    "enet.hint.objective": "Objective: ‖y − b₀ − Zb‖² / (2n) + λ · [α‖b‖₁ + (1 − α)‖b‖² / 2]. n is the number of "
                           "rows the model learns from; Z holds the predictors on the chosen scale; b₀ is not "
                           "penalized. λ > 0 multiplies the whole penalty, α is the share of the L1 term.",
    "enet.hint.alpha": "α in (0, 1]: 1 is the lasso, smaller values add a ridge term that keeps correlated "
                       "predictors together. Proposed 0.6.",
    "enet.hint.standardize": "Centres each predictor and divides it by its population standard deviation (n) in the "
                             "rows the model learns from, so λ weighs every predictor alike. Without it the "
                             "predictors are only centred. The response is centred, never scaled. Coefficients are "
                             "always also given in worksheet units.",
    "enet.hint.fixed": "One fit with this λ (a finite number greater than zero, for example 0.4 or 1e-3). No path "
                       "and no cross-validation graph are made.",
    "enet.hint.cv": "Every λ of the list is fitted from the largest to the smallest, each fit starting from the "
                    "previous one, once on the complete rows and once in every fold. The rule picks the λ of the "
                    "model; changing it never fits again.",
    "enet.hint.lambdas": "From 2 to 100 distinct values greater than zero, separated by semicolons; they are used "
                         "from the largest to the smallest. A decimal comma is accepted.",
    "enet.hint.validation_fixed": "With a fixed λ there is no validation: choose λ by cross-validation on the Penalty "
                                  "page to use these fields.",
    "enet.hint.random": "The complete rows, in worksheet order, are shuffled with the seed and dealt to the folds in "
                        "turn: the same data and seed always give the same folds.",
    "enet.hint.fold_column": "Whole numbers from 1 to K (K from 2 to 10), every fold present among the complete "
                             "rows. The column is never a predictor; a row with an empty or excluded fold cell is not "
                             "used.",
    "enet.hint.rule": "Minimum: the largest λ with the smallest mean MSE. One standard error: the largest λ whose "
                      "mean MSE is at most the smallest one plus its SE. Mean MSE = mean of the K fold MSE (each "
                      "fold weighs the same); SE = their sample standard deviation / √K.",
    "enet.hint.prediction": "Optional: predictions for the rows of another worksheet of the project, with the "
                            "coefficients of the chosen λ.",
    "enet.hint.mapping": "Each predictor reads one column of the prediction sheet; a column with the same name is "
                         "proposed. A row with an empty, excluded or unreadable cell keeps its reason and no value.",
    "enet.hint.no_sheet": "The project has no other worksheet to predict.",
    "enet.hint.prediction_changed": "Editing only the prediction sheet updates the predictions without fitting again.",
    "enet.hint.linked": "Adds two graphs: the coefficients in worksheet units along λ, and the mean MSE with ±1 SE "
                        "bars, both on a logarithmic λ axis with the two chosen λ marked. They read the result "
                        "sheets: changing their style never fits again.",
    "enet.hint.graphs_fixed": "The graphs need the path of the cross-validation: with a fixed λ none is made.",
    "enet.table.Summary": "Summary",
    "enet.table.Coefficients": "Coefficients",
    "enet.table.Coefficient path": "Coefficient path",
    "enet.table.Observed, fitted and residuals": "Observed, fitted and residuals",
    "enet.table.Cross-validation": "Cross-validation",
    "enet.table.Out-of-fold predictions": "Out-of-fold predictions",
    "enet.table.External predictions": "External predictions",
    "enet.table.Prediction mapping": "Prediction mapping",
    "enet.table.Notes": "Notes",
    "enet.header.Item": "Item",
    "enet.header.Value": "Value",
    "enet.header.Term": "Term",
    "enet.header.Coefficient": "Coefficient",
    "enet.header.Penalized coefficient": "Penalized coefficient",
    "enet.header.Selection": "Selection",
    "enet.header.Centre": "Centre",
    "enet.header.Scale": "Scale",
    "enet.header.λ": "λ",
    "enet.header.Rule": "Rule",
    "enet.header.Status": "Status",
    "enet.header.Nonzero coefficients": "Nonzero coefficients",
    "enet.header.Intercept": "Intercept",
    "enet.header.Objective": "Objective",
    "enet.header.Sweeps": "Sweeps",
    "enet.header.Largest scaled KKT violation": "Largest scaled KKT violation",
    "enet.header.Source row": "Source row",
    "enet.header.Row identity": "Row identity",
    "enet.header.Label": "Label",
    "enet.header.Fold": "Fold",
    "enet.header.Observed": "Observed",
    "enet.header.Fitted": "Fitted",
    "enet.header.Residual": "Residual",
    "enet.header.Out-of-fold prediction": "Out-of-fold prediction",
    "enet.header.Out-of-fold residual": "Out-of-fold residual",
    "enet.header.Reason": "Reason",
    "enet.header.Mean MSE": "Mean MSE",
    "enet.header.SE": "SE",
    "enet.header.Prediction": "Prediction",
    "enet.header.Predictor": "Predictor",
    "enet.header.Column": "Column",
    "enet.header.Note": "Note",
    "enet.header.cv": "Out-of-fold prediction (λ = {value})",
    "enet.header.fold_mse": "MSE fold {fold}",
    "enet.header.path": "Coefficient · {name}",
    "enet.value.Used": "Used",
    "enet.value.Incomplete": "Incomplete",
    "enet.value.Excluded": "Excluded",
    "enet.value.Invalid value": "Invalid value",
    "enet.value.Predicted": "Predicted",
    "enet.value.Obsolete": "Obsolete",
    "enet.value.Chosen": "Chosen",
    "enet.value.Candidate": "Candidate",
    "enet.value.Intercept": "Intercept",
    "enet.value.Selected": "Selected",
    "enet.value.Exactly zero": "Exactly zero",
    "enet.value.Constant (zero)": "Constant (zero)",
    "enet.value.Not penalized": "Not penalized",
    "enet.value.Minimum mean MSE and one standard error": "Minimum mean MSE and one standard error",
    "enet.value.Yes": "Yes",
    "enet.value.No": "No",
    "enet.value.Converged": "Converged",
    "enet.value.Not guaranteed": "Not guaranteed",
    "enet.value.Population standard deviation (n)": "Population standard deviation (n)",
    "enet.value.None (worksheet units)": "None (worksheet units)",
    "enet.value.Fixed lambda": "Fixed λ",
    "enet.value.Choose lambda by cross-validation": "Chosen by cross-validation",
    "enet.value.Random with seed": "Random with seed",
    "enet.value.Fold column": "Fold column",
    "enet.value.Minimum mean MSE": "Minimum mean MSE",
    "enet.value.One standard error": "One standard error",
    "enet.item.Response": "Response",
    "enet.item.Predictors": "Predictors",
    "enet.item.Alpha (L1 share)": "α (L1 share)",
    "enet.item.Standardize predictors": "Standardize predictors",
    "enet.item.Scale of the predictors": "Scale of the predictors",
    "enet.item.Response centre": "Response centre",
    "enet.item.Lambda choice": "λ choice",
    "enet.item.Lambda": "λ",
    "enet.item.Lambda rule": "λ rule",
    "enet.item.Lambda (minimum mean MSE)": "λ (minimum mean MSE)",
    "enet.item.Lambda (one standard error)": "λ (one standard error)",
    "enet.item.Lambda values tried": "λ values tried",
    "enet.item.Fold assignment": "Fold assignment",
    "enet.item.Folds": "Folds",
    "enet.item.Seed": "Seed",
    "enet.item.Fold column": "Fold column",
    "enet.item.Mean MSE (cross-validation)": "Mean MSE (cross-validation, chosen λ)",
    "enet.item.SE of the mean MSE": "SE of the mean MSE (chosen λ)",
    "enet.item.Lambda with every coefficient zero": "Smallest λ with every coefficient zero",
    "enet.item.Constant predictors": "Constant predictors (coefficient zero)",
    "enet.item.Constant in a training block": "Constant in a training block",
    "enet.item.Rows used": "Rows used",
    "enet.item.Rows incomplete": "Rows incomplete",
    "enet.item.Rows with invalid values": "Rows with invalid values",
    "enet.item.Rows excluded": "Rows excluded",
    "enet.item.Nonzero coefficients": "Nonzero coefficients",
    "enet.item.Unique coefficients": "Unique coefficients",
    "enet.item.R squared (training)": "R squared (training)",
    "enet.item.RMSE (training)": "RMSE (training)",
    "enet.item.Objective": "Objective (chosen λ)",
    "enet.item.Fit status": "Fit status",
    "enet.item.Sweeps (chosen fit)": "Coordinate descent sweeps (chosen λ)",
    "enet.item.Largest scaled KKT violation": "Largest scaled KKT violation (chosen λ)",
    "enet.item.Paths fitted": "Paths fitted",
    "enet.item.External predictions": "External predictions",
    "enet.constant_item": "{name} (fold {fold})",
    "enet.reason.excluded": "Excluded cell in {name}",
    "enet.reason.missing": "Missing value in {name}",
    "enet.reason.invalid": "{name} cannot be read: {value}",
    "enet.reason.prediction_excluded": "Excluded cell in {columns}",
    "enet.reason.prediction_missing": "Missing value in {columns}",
    "enet.reason.prediction_number": "{column} is not a finite number: {value}",
    "enet.reason.obsolete": "The prediction sheet {sheet} is missing: value of the last calculation",
    "enet.note.model": "The coefficients minimize ‖y − b₀ − Zb‖² / (2n) + λ · [α‖b‖₁ + (1 − α)‖b‖² / 2], with n the "
                       "rows the model learns from; the intercept b₀ is not penalized and the response is centred, "
                       "never scaled.",
    "enet.note.standard": "Standardize predictors: each predictor is centred on its mean and divided by its "
                          "population standard deviation (n) in the rows the model learns from; λ penalizes the "
                          "Penalized coefficients, which are on that scale. Coefficient = penalized coefficient / "
                          "scale.",
    "enet.note.unscaled": "Predictors not standardized: they are centred only (scale 1), and λ penalizes the "
                          "coefficients in the units of the worksheet (Penalized coefficient = Coefficient).",
    "enet.note.solver": "Cyclic coordinate descent with soft thresholding on Z'Z / n, in the order of the predictors. "
                        "A sweep's change is max √(Z'Z/n)ⱼⱼ · |Δbⱼ| / SD of the response; below 1e-9 the signed "
                        "support is solved exactly and kept when its signs and the conditions of the other "
                        "coordinates hold, otherwise the sweeps go on to 1e-14. Every fit passes the KKT conditions "
                        "on all coordinates within 1e-9 (scaled by SD of the response × the largest √(Z'Z/n)ⱼⱼ) or "
                        "the analysis stops.",
    "enet.note.lasso": "α = 1 is the lasso: an exact zero means that the predictor is not selected at this λ.",
    "enet.note.lasso_unique": "α = 1 with collinear predictors: the minimum of the objective and the fitted values "
                              "are unique, the split of a coefficient among the collinear predictors is not "
                              "(coordinate descent in the listed order gives one of the equivalent solutions).",
    "enet.note.folds": "Folds: {folds}; the complete rows in worksheet order are shuffled with Python "
                       "random.Random({seed}) and position i goes to fold i mod K + 1.",
    "enet.note.fold_column": "Folds from the column {name}: {folds} folds, numbered 1 to K; the column is not a "
                             "predictor.",
    "enet.note.path": "The grid is used from the largest λ to the smallest, each fit started from the previous "
                      "solution: once on every complete row (Coefficient path) and once in each fold.",
    "enet.note.cv": "In each fold the centres and the scales come from its training rows only, and n is the number of "
                    "those rows. Fold MSE = mean squared out-of-fold error of its rows; Mean MSE = arithmetic mean of "
                    "the K fold MSE; SE = their sample standard deviation / √K.",
    "enet.note.rules": "Minimum mean MSE: the largest λ among the smallest mean MSE (within a relative 1e-12). One "
                       "standard error: the largest λ with mean MSE ≤ the smallest mean MSE + its SE. Changing the "
                       "rule only picks another line of the path.",
    "enet.note.validation": "The cross-validation chooses λ: its MSE, measured after the choice, is not an external "
                            "validation of the final model.",
    "enet.note.constant_fold": "A predictor constant in the training rows of a fold has coefficient zero in that fold "
                               "only (see Constant in a training block in the summary).",
    "enet.note.constant": "A predictor constant in the rows used has coefficient exactly zero and stays listed.",
    "enet.note.external": "External predictions use the coefficients of the chosen λ; editing only that worksheet "
                          "or changing the rule does not fit again.",
    "enet.note.obsolete": "The prediction sheet {sheet} cannot be read ({problem}): the external predictions are "
                          "obsolete; the fit is still valid.",
    "enet.note.scope": "Not reported: p values and ordinary least-squares intervals of the coefficients; they are not "
                       "valid for coefficients chosen by a penalty.",
    "enet.error.flag": "{name} must be true or false.",
    "enet.error.choice": "{name}: {value} is not one of the choices.",
    "enet.error.alpha": "α must be a number greater than 0 and at most 1: {value} is not.",
    "enet.error.folds": "The number of folds must be a whole number from {low} to {high}.",
    "enet.error.seed": "The seed must be a whole number from {low} to {high}.",
    "enet.error.lambda": "λ must be a finite number greater than zero: {value} is not.",
    "enet.error.lambdas_list": "The λ values must be a list of numbers.",
    "enet.error.lambdas_value": "Every λ value must be a finite number greater than zero: {value} is not.",
    "enet.error.lambdas_repeat": "The λ value {value} is listed twice.",
    "enet.error.lambdas_count": "Give from {low} to {high} distinct λ values ({count} given).",
    "enet.error.unique": "The worksheet has two columns with the same name.",
    "enet.error.response_none": "Choose the response column.",
    "enet.error.exists": "The column {name} is not in the worksheet.",
    "enet.error.list": "The predictors must be a list of columns.",
    "enet.error.repeat": "The predictor {name} is listed twice.",
    "enet.error.response_predictor": "{name} is the response: it cannot also be a predictor.",
    "enet.error.few": "Choose at least one predictor.",
    "enet.error.many": "At most {limit} predictors ({count} chosen).",
    "enet.error.labels": "The row label column {name} is not in the worksheet.",
    "enet.error.fold_column_none": "Choose the fold column.",
    "enet.error.fold_column_exists": "The fold column {name} is not in the worksheet.",
    "enet.error.fold_column_role": "{name} is the response or a predictor: it cannot also give the folds.",
    "enet.error.fold_value": "The fold column {name} holds {value} in row {row}: folds are whole numbers from 1 to "
                             "{high}.",
    "enet.error.fold_column_one": "The fold column {name} gives only one fold in the rows used.",
    "enet.error.fold_column_gap": "The fold column {name} has no row used in fold {fold}: folds 1 to {folds} must all "
                                  "be present.",
    "enet.error.rows": "At most {limit} rows can be used ({count} complete).",
    "enet.error.too_few": "At least 2 complete rows are needed ({count} found).",
    "enet.error.constant_response": "The response {name} is constant in the rows used.",
    "enet.error.folds_rows": "{folds} folds need at least as many complete rows ({rows} found).",
    "enet.error.fold_rows": "The training rows of fold {fold} are {rows}: at least 2 are needed.",
    "enet.error.extreme": "The values are too large for a stable calculation: rescale the predictors or the response.",
    "enet.error.not_finite": "The calculation did not give finite results: check for extreme values or rescale.",
    "enet.error.convergence": "The fit with λ = {value} did not converge in {sweeps} sweeps (last scaled change "
                              "{change}, KKT violation {violation}): use a larger λ, a smaller α or rescale.",
    "enet.error.convergence_fold": "The fit with λ = {value} did not converge in fold {fold} after {sweeps} sweeps "
                                   "(last scaled change {change}, KKT violation {violation}): remove the smallest λ or "
                                   "rescale.",
    "enet.error.columns_shape": "The prediction columns must map each predictor to a column.",
    "enet.error.columns_unknown": "{name} is not a predictor of the model.",
    "enet.error.columns_missing": "Choose the column of the prediction sheet that holds {name}.",
    "enet.error.columns_twice": "The column {column} is chosen for both {first} and {second}.",
    "enet.error.labels_prediction": "The row label column of the prediction sheet must be a column name.",
    "enet.error.sheet_missing": "The prediction sheet {name} is not in the project.",
    "enet.error.sheet_same": "The prediction sheet {name} is the worksheet of the model: choose another one.",
    "enet.error.sheet_unique": "The prediction sheet {name} has two columns with the same name.",
    "enet.error.column_absent": "The column {column} chosen for {name} is not in the prediction sheet {sheet}.",
    "enet.error.labels_absent": "The row label column {column} is not in the prediction sheet {sheet}.",
    "enet.error.sheet_rows": "The prediction sheet has {count} rows: at most {limit} can be predicted.",
    "enet.error.sheet_extreme": "The values of the prediction sheet {sheet} are too large for a stable calculation.",
    "enet.graph.path_method": "Elastic net coefficient path graph",
    "enet.graph.mse_method": "Elastic net cross-validation graph",
    "enet.graph.path_sheet": "Coefficient path",
    "enet.graph.mse_sheet": "Mean MSE–λ",
    "enet.graph.path_title": "Elastic net: coefficients along λ (worksheet units)",
    "enet.graph.mse_title": "Elastic net: cross-validated mean MSE by λ (±1 SE)",
    "enet.graph.x": "λ (logarithmic scale)",
    "enet.graph.path_y": "Coefficient (worksheet units)",
    "enet.graph.mse_y": "Mean MSE (cross-validation)",
    "enet.graph.mse_line": "Mean MSE ± 1 SE",
    "enet.graph.threshold": "Smallest mean MSE + its SE = {value}",
    "enet.graph.minimum": "Minimum mean MSE: λ = {value}",
    "enet.graph.one_se": "One standard error: λ = {value}",
    "enet.graph.missing": "The sheet this graph reads is not in the analysis.",
    "enet.graph.no_cv": "This graph needs the cross-validation sheets: the analysis now uses a fixed λ.",
}

IT = {
    "enet.method": "Regressione Elastic Net",
    "enet.menu": "Regressione Elastic Net…",
    "enet.field.response": "Risposta",
    "enet.field.predictors": "Predittori",
    "enet.field.labels": "Etichette di riga",
    "enet.field.alpha": "Alfa",
    "enet.field.standardize": "Standardizza i predittori",
    "enet.field.choice": "Scelta di lambda",
    "enet.field.lambda": "Lambda",
    "enet.field.lambdas": "Valori di lambda",
    "enet.field.assignment": "Assegnazione dei fold",
    "enet.field.folds": "Fold",
    "enet.field.seed": "Seme",
    "enet.field.fold_column": "Colonna dei fold",
    "enet.field.rule": "Regola per lambda",
    "enet.field.linked": "Grafici collegati",
    "enet.field.sheet": "Foglio di previsione",
    "enet.field.columns": "Colonne di previsione",
    "enet.field.column": "Colonna",
    "enet.field.sheet_labels": "Etichette di riga della previsione",
    "enet.tab.data": "Dati",
    "enet.tab.penalty": "Penalizzazione",
    "enet.tab.validation": "Validazione",
    "enet.tab.prediction": "Previsione",
    "enet.tab.graphs": "Grafici",
    "enet.caption.none_column": "(nessuna)",
    "enet.caption.choose": "(scegli una colonna)",
    "enet.caption.missing_column": "{column} (mancante)",
    "enet.caption.none_sheet": "(nessun foglio di previsione)",
    "enet.caption.missing_sheet": "{sheet} (mancante)",
    "enet.caption.unmapped": "(scegli una colonna)",
    "enet.order.up": "Su",
    "enet.order.down": "Giù",
    "enet.choice.Fixed lambda": "λ fisso",
    "enet.choice.Choose lambda by cross-validation": "Scegli λ con la validazione incrociata",
    "enet.choice.Random with seed": "Casuale con seme",
    "enet.choice.Fold column": "Da una colonna dei fold",
    "enet.choice.Minimum mean MSE": "MSE medio minimo",
    "enet.choice.One standard error": "Un errore standard",
    "enet.hint.data": "Una risposta numerica e da 1 a 32 predittori numerici spuntati nell'ordine in cui i risultati "
                      "devono elencarli. Una riga è usata quando risposta, predittori e fold (se presi da una colonna) "
                      "contengono numeri e nessuna cella è esclusa.",
    "enet.hint.roles": "Risposta: {response}. Predittori: {predictors}.",
    "enet.hint.roles_none": "(nessuno)",
    "enet.hint.roles_rows": "Righe complete: {rows}.",
    "enet.hint.labels": "Una colonna che identifica le righe (per esempio ID). È copiata nelle tabelle delle righe; "
                        "non entra nel modello.",
    "enet.hint.objective": "Obiettivo: ‖y − b₀ − Zb‖² / (2n) + λ · [α‖b‖₁ + (1 − α)‖b‖² / 2]. n è il numero di righe "
                           "su cui il modello impara; Z contiene i predittori sulla scala scelta; b₀ non è "
                           "penalizzata. λ > 0 moltiplica tutta la penalità, α è la quota del termine L1.",
    "enet.hint.alpha": "α in (0, 1]: 1 è il Lasso, valori minori aggiungono un termine ridge che tiene insieme i "
                       "predittori correlati. Proposto 0,6.",
    "enet.hint.standardize": "Centra ogni predittore e lo divide per la sua deviazione standard della popolazione (n) "
                             "nelle righe su cui il modello impara, così λ pesa allo stesso modo ogni predittore. "
                             "Senza, i predittori sono solo centrati. La risposta è centrata, mai scalata. I "
                             "coefficienti sono sempre dati anche nelle unità del foglio.",
    "enet.hint.fixed": "Una sola stima con questo λ (un numero finito maggiore di zero, per esempio 0,4 o 1e-3). Non "
                       "si producono percorso né grafico della validazione incrociata.",
    "enet.hint.cv": "Ogni λ della lista è stimato dal più grande al più piccolo, partendo ogni volta dalla soluzione "
                    "precedente, una volta sulle righe complete e una in ogni fold. La regola sceglie il λ del "
                    "modello; cambiarla non ripete mai la stima.",
    "enet.hint.lambdas": "Da 2 a 100 valori distinti maggiori di zero, separati da punto e virgola; si usano dal più "
                         "grande al più piccolo. È accettata la virgola decimale.",
    "enet.hint.validation_fixed": "Con λ fisso non c'è validazione: scegli λ con la validazione incrociata nella "
                                  "pagina Penalizzazione per usare questi campi.",
    "enet.hint.random": "Le righe complete, nell'ordine del foglio, sono mescolate con il seme e distribuite a turno "
                        "nei fold: stessi dati e stesso seme danno sempre gli stessi fold.",
    "enet.hint.fold_column": "Numeri interi da 1 a K (K da 2 a 10), con ogni fold presente tra le righe complete. La "
                             "colonna non è mai un predittore; una riga con la cella del fold vuota o esclusa non è "
                             "usata.",
    "enet.hint.rule": "Minimo: il λ più grande con l'MSE medio più piccolo. Un errore standard: il λ più grande con "
                      "MSE medio non oltre il minimo più il suo SE. MSE medio = media degli MSE dei K fold (ogni fold "
                      "pesa uguale); SE = loro deviazione standard campionaria / √K.",
    "enet.hint.prediction": "Facoltativo: previsioni per le righe di un altro foglio del progetto, con i coefficienti "
                            "del λ scelto.",
    "enet.hint.mapping": "Ogni predittore legge una colonna del foglio di previsione; è proposta la colonna con lo "
                         "stesso nome. Una riga con una cella vuota, esclusa o illeggibile conserva il motivo e non ha "
                         "valore.",
    "enet.hint.no_sheet": "Il progetto non ha un altro foglio da prevedere.",
    "enet.hint.prediction_changed": "Modificare solo il foglio di previsione aggiorna le previsioni senza ripetere la "
                                    "stima.",
    "enet.hint.linked": "Aggiunge due grafici: i coefficienti nelle unità del foglio lungo λ e l'MSE medio con barre "
                        "±1 SE, entrambi con asse λ logaritmico e i due λ scelti segnati. Leggono i fogli dei "
                        "risultati: cambiarne lo stile non ripete mai la stima.",
    "enet.hint.graphs_fixed": "I grafici richiedono il percorso della validazione incrociata: con λ fisso non se ne "
                              "producono.",
    "enet.table.Summary": "Riepilogo",
    "enet.table.Coefficients": "Coefficienti",
    "enet.table.Coefficient path": "Percorso dei coefficienti",
    "enet.table.Observed, fitted and residuals": "Osservati, stime e residui",
    "enet.table.Cross-validation": "Validazione incrociata",
    "enet.table.Out-of-fold predictions": "Previsioni fuori campione",
    "enet.table.External predictions": "Previsioni esterne",
    "enet.table.Prediction mapping": "Associazione delle colonne",
    "enet.table.Notes": "Note",
    "enet.header.Item": "Voce",
    "enet.header.Value": "Valore",
    "enet.header.Term": "Termine",
    "enet.header.Coefficient": "Coefficiente",
    "enet.header.Penalized coefficient": "Coefficiente penalizzato",
    "enet.header.Selection": "Selezione",
    "enet.header.Centre": "Centro",
    "enet.header.Scale": "Scala",
    "enet.header.λ": "λ",
    "enet.header.Rule": "Regola",
    "enet.header.Status": "Stato",
    "enet.header.Nonzero coefficients": "Coefficienti non nulli",
    "enet.header.Intercept": "Intercetta",
    "enet.header.Objective": "Obiettivo",
    "enet.header.Sweeps": "Passate",
    "enet.header.Largest scaled KKT violation": "Massima violazione KKT scalata",
    "enet.header.Source row": "Riga di origine",
    "enet.header.Row identity": "Identità della riga",
    "enet.header.Label": "Etichetta",
    "enet.header.Fold": "Fold",
    "enet.header.Observed": "Osservato",
    "enet.header.Fitted": "Stimato",
    "enet.header.Residual": "Residuo",
    "enet.header.Out-of-fold prediction": "Previsione fuori fold",
    "enet.header.Out-of-fold residual": "Residuo fuori fold",
    "enet.header.Reason": "Motivo",
    "enet.header.Mean MSE": "MSE medio",
    "enet.header.SE": "SE",
    "enet.header.Prediction": "Previsione",
    "enet.header.Predictor": "Predittore",
    "enet.header.Column": "Colonna",
    "enet.header.Note": "Nota",
    "enet.header.cv": "Previsione fuori fold (λ = {value})",
    "enet.header.fold_mse": "MSE fold {fold}",
    "enet.header.path": "Coefficiente · {name}",
    "enet.value.Used": "Usata",
    "enet.value.Incomplete": "Incompleta",
    "enet.value.Excluded": "Esclusa",
    "enet.value.Invalid value": "Valore non valido",
    "enet.value.Predicted": "Prevista",
    "enet.value.Obsolete": "Obsoleta",
    "enet.value.Chosen": "Scelto",
    "enet.value.Candidate": "Candidato",
    "enet.value.Intercept": "Intercetta",
    "enet.value.Selected": "Selezionato",
    "enet.value.Exactly zero": "Esattamente zero",
    "enet.value.Constant (zero)": "Costante (zero)",
    "enet.value.Not penalized": "Non penalizzata",
    "enet.value.Minimum mean MSE and one standard error": "MSE medio minimo e un errore standard",
    "enet.value.Yes": "Sì",
    "enet.value.No": "No",
    "enet.value.Converged": "Convergenza raggiunta",
    "enet.value.Not guaranteed": "Non garantita",
    "enet.value.Population standard deviation (n)": "Deviazione standard della popolazione (n)",
    "enet.value.None (worksheet units)": "Nessuna (unità del foglio)",
    "enet.value.Fixed lambda": "λ fisso",
    "enet.value.Choose lambda by cross-validation": "Scelto con la validazione incrociata",
    "enet.value.Random with seed": "Casuale con seme",
    "enet.value.Fold column": "Colonna dei fold",
    "enet.value.Minimum mean MSE": "MSE medio minimo",
    "enet.value.One standard error": "Un errore standard",
    "enet.item.Response": "Risposta",
    "enet.item.Predictors": "Predittori",
    "enet.item.Alpha (L1 share)": "α (quota L1)",
    "enet.item.Standardize predictors": "Standardizza i predittori",
    "enet.item.Scale of the predictors": "Scala dei predittori",
    "enet.item.Response centre": "Centro della risposta",
    "enet.item.Lambda choice": "Scelta di λ",
    "enet.item.Lambda": "λ",
    "enet.item.Lambda rule": "Regola per λ",
    "enet.item.Lambda (minimum mean MSE)": "λ (MSE medio minimo)",
    "enet.item.Lambda (one standard error)": "λ (un errore standard)",
    "enet.item.Lambda values tried": "Valori di λ provati",
    "enet.item.Fold assignment": "Assegnazione dei fold",
    "enet.item.Folds": "Fold",
    "enet.item.Seed": "Seme",
    "enet.item.Fold column": "Colonna dei fold",
    "enet.item.Mean MSE (cross-validation)": "MSE medio (validazione incrociata, λ scelto)",
    "enet.item.SE of the mean MSE": "SE dell'MSE medio (λ scelto)",
    "enet.item.Lambda with every coefficient zero": "λ più piccolo con tutti i coefficienti nulli",
    "enet.item.Constant predictors": "Predittori costanti (coefficiente zero)",
    "enet.item.Constant in a training block": "Costante in un blocco di addestramento",
    "enet.item.Rows used": "Righe usate",
    "enet.item.Rows incomplete": "Righe incomplete",
    "enet.item.Rows with invalid values": "Righe con valori non validi",
    "enet.item.Rows excluded": "Righe escluse",
    "enet.item.Nonzero coefficients": "Coefficienti non nulli",
    "enet.item.Unique coefficients": "Coefficienti unici",
    "enet.item.R squared (training)": "R quadro (addestramento)",
    "enet.item.RMSE (training)": "RMSE (addestramento)",
    "enet.item.Objective": "Obiettivo (λ scelto)",
    "enet.item.Fit status": "Stato della stima",
    "enet.item.Sweeps (chosen fit)": "Passate della discesa per coordinate (λ scelto)",
    "enet.item.Largest scaled KKT violation": "Massima violazione KKT scalata (λ scelto)",
    "enet.item.Paths fitted": "Percorsi stimati",
    "enet.item.External predictions": "Previsioni esterne",
    "enet.constant_item": "{name} (fold {fold})",
    "enet.reason.excluded": "Cella esclusa in {name}",
    "enet.reason.missing": "Valore mancante in {name}",
    "enet.reason.invalid": "{name} non è leggibile: {value}",
    "enet.reason.prediction_excluded": "Cella esclusa in {columns}",
    "enet.reason.prediction_missing": "Valore mancante in {columns}",
    "enet.reason.prediction_number": "{column} non è un numero finito: {value}",
    "enet.reason.obsolete": "Il foglio di previsione {sheet} manca: valore dell'ultimo calcolo",
    "enet.note.model": "I coefficienti minimizzano ‖y − b₀ − Zb‖² / (2n) + λ · [α‖b‖₁ + (1 − α)‖b‖² / 2], con n le "
                       "righe su cui il modello impara; l'intercetta b₀ non è penalizzata e la risposta è centrata, "
                       "mai scalata.",
    "enet.note.standard": "Standardizza i predittori: ogni predittore è centrato sulla sua media e diviso per la sua "
                          "deviazione standard della popolazione (n) nelle righe su cui il modello impara; λ penalizza "
                          "i coefficienti penalizzati, che sono su quella scala. Coefficiente = coefficiente "
                          "penalizzato / scala.",
    "enet.note.unscaled": "Predittori non standardizzati: sono solo centrati (scala 1) e λ penalizza i coefficienti "
                          "nelle unità del foglio (Coefficiente penalizzato = Coefficiente).",
    "enet.note.solver": "Discesa ciclica per coordinate con soglia morbida su Z'Z / n, nell'ordine dei predittori. La "
                        "variazione di una passata è max √(Z'Z/n)ⱼⱼ · |Δbⱼ| / DS della risposta; sotto 1e-9 il "
                        "supporto con i segni è risolto esattamente e tenuto se i segni e le condizioni delle altre "
                        "coordinate valgono, altrimenti le passate continuano fino a 1e-14. Ogni stima rispetta le "
                        "condizioni KKT su tutte le coordinate entro 1e-9 (scalate per DS della risposta × il "
                        "massimo √(Z'Z/n)ⱼⱼ) oppure l'analisi si ferma.",
    "enet.note.lasso": "α = 1 è il Lasso: uno zero esatto indica che il predittore non è selezionato a questo λ.",
    "enet.note.lasso_unique": "α = 1 con predittori collineari: il minimo dell'obiettivo e i valori stimati sono "
                              "unici, la ripartizione di un coefficiente fra i predittori collineari no (la discesa "
                              "per coordinate nell'ordine elencato dà una delle soluzioni equivalenti).",
    "enet.note.folds": "Fold: {folds}; le righe complete nell'ordine del foglio sono mescolate con Python "
                       "random.Random({seed}) e la posizione i va nel fold i mod K + 1.",
    "enet.note.fold_column": "Fold dalla colonna {name}: {folds} fold, numerati da 1 a K; la colonna non è un "
                             "predittore.",
    "enet.note.path": "La griglia è usata dal λ più grande al più piccolo, partendo ogni volta dalla soluzione "
                      "precedente: una volta su tutte le righe complete (Percorso dei coefficienti) e una in ogni "
                      "fold.",
    "enet.note.cv": "In ogni fold centri e scale vengono solo dalle sue righe di addestramento, e n è il numero di "
                    "quelle righe. MSE del fold = media degli errori fuori fold al quadrato delle sue righe; MSE "
                    "medio = media aritmetica dei K MSE; SE = loro deviazione standard campionaria / √K.",
    "enet.note.rules": "MSE medio minimo: il λ più grande fra gli MSE medi minimi (entro 1e-12 relativo). Un errore "
                       "standard: il λ più grande con MSE medio ≤ il minimo + il suo SE. Cambiare regola sceglie solo "
                       "un'altra riga del percorso.",
    "enet.note.validation": "La validazione incrociata sceglie λ: il suo MSE, misurato dopo la scelta, non è una "
                            "validazione esterna del modello finale.",
    "enet.note.constant_fold": "Un predittore costante nelle righe di addestramento di un fold ha coefficiente zero "
                               "solo in quel fold (vedi Costante in un blocco di addestramento nel riepilogo).",
    "enet.note.constant": "Un predittore costante nelle righe usate ha coefficiente esattamente zero e resta "
                          "nell'elenco.",
    "enet.note.external": "Le previsioni esterne usano i coefficienti del λ scelto; modificare solo quel foglio o "
                          "cambiare regola non ripete la stima.",
    "enet.note.obsolete": "Il foglio di previsione {sheet} non è leggibile ({problem}): le previsioni esterne sono "
                          "obsolete; la stima resta valida.",
    "enet.note.scope": "Non riportati: valori p e intervalli dei minimi quadrati ordinari per i coefficienti; non "
                       "valgono per coefficienti scelti da una penalità.",
    "enet.error.flag": "{name} deve essere vero o falso.",
    "enet.error.choice": "{name}: {value} non è una delle scelte.",
    "enet.error.alpha": "α deve essere un numero maggiore di 0 e al massimo 1: {value} non lo è.",
    "enet.error.folds": "Il numero di fold deve essere un intero da {low} a {high}.",
    "enet.error.seed": "Il seme deve essere un intero da {low} a {high}.",
    "enet.error.lambda": "λ deve essere un numero finito maggiore di zero: {value} non lo è.",
    "enet.error.lambdas_list": "I valori di λ devono essere una lista di numeri.",
    "enet.error.lambdas_value": "Ogni valore di λ deve essere un numero finito maggiore di zero: {value} non lo "
                                "è.",
    "enet.error.lambdas_repeat": "Il valore di λ {value} compare due volte.",
    "enet.error.lambdas_count": "Indica da {low} a {high} valori distinti di λ (ne sono stati dati {count}).",
    "enet.error.unique": "Il foglio ha due colonne con lo stesso nome.",
    "enet.error.response_none": "Scegli la colonna della risposta.",
    "enet.error.exists": "La colonna {name} non è nel foglio.",
    "enet.error.list": "I predittori devono essere una lista di colonne.",
    "enet.error.repeat": "Il predittore {name} compare due volte.",
    "enet.error.response_predictor": "{name} è la risposta: non può essere anche un predittore.",
    "enet.error.few": "Scegli almeno un predittore.",
    "enet.error.many": "Al massimo {limit} predittori (ne sono stati scelti {count}).",
    "enet.error.labels": "La colonna delle etichette di riga {name} non è nel foglio.",
    "enet.error.fold_column_none": "Scegli la colonna dei fold.",
    "enet.error.fold_column_exists": "La colonna dei fold {name} non è nel foglio.",
    "enet.error.fold_column_role": "{name} è la risposta o un predittore: non può dare anche i fold.",
    "enet.error.fold_value": "La colonna dei fold {name} contiene {value} nella riga {row}: i fold sono interi da 1 a "
                             "{high}.",
    "enet.error.fold_column_one": "La colonna dei fold {name} dà un solo fold nelle righe usate.",
    "enet.error.fold_column_gap": "La colonna dei fold {name} non ha righe usate nel fold {fold}: i fold da 1 a "
                                  "{folds} devono esserci tutti.",
    "enet.error.rows": "Si possono usare al massimo {limit} righe ({count} complete).",
    "enet.error.too_few": "Servono almeno 2 righe complete (trovate {count}).",
    "enet.error.constant_response": "La risposta {name} è costante nelle righe usate.",
    "enet.error.folds_rows": "{folds} fold richiedono almeno altrettante righe complete (trovate {rows}).",
    "enet.error.fold_rows": "Le righe di addestramento del fold {fold} sono {rows}: ne servono almeno 2.",
    "enet.error.extreme": "I valori sono troppo grandi per un calcolo stabile: riscala i predittori o la risposta.",
    "enet.error.not_finite": "Il calcolo non ha dato risultati finiti: controlla i valori estremi o riscala.",
    "enet.error.convergence": "La stima con λ = {value} non è arrivata a convergenza in {sweeps} passate (ultima "
                              "variazione scalata {change}, violazione KKT {violation}): usa un λ più grande, un α più "
                              "piccolo o riscala.",
    "enet.error.convergence_fold": "La stima con λ = {value} non è arrivata a convergenza nel fold {fold} dopo "
                                   "{sweeps} passate (ultima variazione scalata {change}, violazione KKT {violation}): "
                                   "togli il λ più piccolo o riscala.",
    "enet.error.columns_shape": "Le colonne di previsione devono associare ogni predittore a una colonna.",
    "enet.error.columns_unknown": "{name} non è un predittore del modello.",
    "enet.error.columns_missing": "Scegli la colonna del foglio di previsione che contiene {name}.",
    "enet.error.columns_twice": "La colonna {column} è scelta sia per {first} sia per {second}.",
    "enet.error.labels_prediction": "La colonna delle etichette del foglio di previsione deve essere un nome di "
                                    "colonna.",
    "enet.error.sheet_missing": "Il foglio di previsione {name} non è nel progetto.",
    "enet.error.sheet_same": "Il foglio di previsione {name} è il foglio del modello: scegline un altro.",
    "enet.error.sheet_unique": "Il foglio di previsione {name} ha due colonne con lo stesso nome.",
    "enet.error.column_absent": "La colonna {column} scelta per {name} non è nel foglio di previsione {sheet}.",
    "enet.error.labels_absent": "La colonna delle etichette {column} non è nel foglio di previsione {sheet}.",
    "enet.error.sheet_rows": "Il foglio di previsione ha {count} righe: se ne possono prevedere al massimo {limit}.",
    "enet.error.sheet_extreme": "I valori del foglio di previsione {sheet} sono troppo grandi per un calcolo "
                                "stabile.",
    "enet.graph.path_method": "Grafico del percorso Elastic Net",
    "enet.graph.mse_method": "Grafico della validazione Elastic Net",
    "enet.graph.path_sheet": "Percorso dei coefficienti",
    "enet.graph.mse_sheet": "MSE medio–λ",
    "enet.graph.path_title": "Elastic Net: coefficienti lungo λ (unità del foglio)",
    "enet.graph.mse_title": "Elastic Net: MSE medio di validazione incrociata per λ (±1 SE)",
    "enet.graph.x": "λ (scala logaritmica)",
    "enet.graph.path_y": "Coefficiente (unità del foglio)",
    "enet.graph.mse_y": "MSE medio (validazione incrociata)",
    "enet.graph.mse_line": "MSE medio ± 1 SE",
    "enet.graph.threshold": "MSE medio minimo + il suo SE = {value}",
    "enet.graph.minimum": "MSE medio minimo: λ = {value}",
    "enet.graph.one_se": "Un errore standard: λ = {value}",
    "enet.graph.missing": "Il foglio che questo grafico legge non è nell'analisi.",
    "enet.graph.no_cv": "Questo grafico richiede i fogli della validazione incrociata: ora l'analisi usa un λ fisso.",
}
