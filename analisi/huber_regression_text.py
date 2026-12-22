"""Captions, hints, result labels and messages of the Huber robust regression, in English and Italian.

The English ``huber.error.`` entries are the exact messages raised by ``huber_regression`` (``str.format``), and
``huber.reason.`` / ``huber.note.`` the canonical sentences of the result tables; ``huber_regression_labels`` turns them
into Italian with the same keys. Each placeholder appears once in a text (the translation reads them back with one named
group each). Recipes keep the English field names, so nothing here reaches a calculation. This module is a leaf: it
imports nothing from the package.
"""

EN = {
    "huber.method": "Huber robust regression",
    "huber.menu": "Huber robust regression…",
    "huber.field.response": "Response",
    "huber.field.predictors": "Predictors",
    "huber.field.labels": "Row labels",
    "huber.field.k": "Huber constant k",
    "huber.field.linked": "Linked weight graph",
    "huber.field.sheet": "Prediction sheet",
    "huber.field.columns": "Prediction columns",
    "huber.field.column": "Column",
    "huber.field.sheet_labels": "Prediction row labels",
    "huber.tab.data": "Data",
    "huber.tab.model": "Model",
    "huber.tab.prediction": "Prediction",
    "huber.tab.graph": "Graph",
    "huber.caption.none_column": "(none)",
    "huber.caption.choose": "(choose a column)",
    "huber.caption.missing_column": "{column} (missing)",
    "huber.caption.none_sheet": "(no prediction sheet)",
    "huber.caption.missing_sheet": "{sheet} (missing)",
    "huber.order.up": "Up",
    "huber.order.down": "Down",
    "huber.match": "Match by name",
    "huber.hint.data": "A numeric response and from 1 to 32 numeric predictors, ticked in the order the results should "
                       "list them. The intercept is always included.",
    "huber.hint.roles": "Response: {response}. Predictors: {predictors}.",
    "huber.hint.roles_none": "(none)",
    "huber.hint.rows": "Usable rows: {used}. Discarded: {incomplete} incomplete, {invalid} with invalid values, "
                       "{excluded} excluded.",
    "huber.hint.rows_few": "The fit needs at least {needed} usable rows.",
    "huber.hint.labels": "A column that identifies the rows (for example ID). It is copied into the row tables; it "
                         "does not enter the model.",
    "huber.hint.k": "Residuals up to k times the scale keep weight 1; larger ones weigh k · scale / |residual|. The "
                    "proposed 1.345 keeps about 95% of the efficiency of least squares when the errors are normal. A "
                    "smaller k reduces the weight of more rows; a very large k gives ordinary least squares.",
    "huber.hint.scale": "The scale is the median of |residual| / 0.6745, updated at every iteration.",
    "huber.hint.limits": "A low weight does not delete the row, and the weights look at the residuals only: a point "
                         "with extreme predictor values can still attract the fit and keep weight 1.",
    "huber.hint.linked": "Adds a graph of the weights against the fitted values. It reads the row diagnostics: "
                         "changing its style never fits again.",
    "huber.hint.prediction": "Optional: predictions for the rows of another worksheet of the project.",
    "huber.hint.mapping": "Each predictor reads one column of the prediction sheet, whatever its position; a column "
                          "with the same name is proposed. A row that cannot be predicted keeps its reason and never "
                          "stops the others.",
    "huber.hint.no_sheet": "The project has no other worksheet to predict.",
    "huber.hint.prediction_changed": "Editing only the prediction sheet updates the predictions without fitting again.",
    "huber.table.Summary": "Summary",
    "huber.table.Coefficients": "Coefficients",
    "huber.table.Row diagnostics": "Row diagnostics",
    "huber.table.External predictions": "External predictions",
    "huber.table.Prediction mapping": "Prediction mapping",
    "huber.table.Notes": "Notes",
    "huber.header.Item": "Item",
    "huber.header.Value": "Value",
    "huber.header.Term": "Term",
    "huber.header.Coefficient": "Coefficient",
    "huber.header.Least-squares coefficient": "Least-squares coefficient",
    "huber.header.Source row": "Source row",
    "huber.header.Row identity": "Row identity",
    "huber.header.Label": "Label",
    "huber.header.Status": "Status",
    "huber.header.Observed": "Observed",
    "huber.header.Fitted": "Fitted",
    "huber.header.Residual": "Residual",
    "huber.header.Weight": "Weight",
    "huber.header.Reason": "Reason",
    "huber.header.Prediction": "Prediction",
    "huber.header.Predictor": "Predictor",
    "huber.header.Column": "Column",
    "huber.header.Note": "Note",
    "huber.value.Used": "Used",
    "huber.value.Incomplete": "Incomplete",
    "huber.value.Excluded": "Excluded",
    "huber.value.Invalid value": "Invalid value",
    "huber.value.Predicted": "Predicted",
    "huber.value.Obsolete": "Obsolete",
    "huber.value.Up to date": "Up to date",
    "huber.value.Obsolete (the sheet is missing)": "Obsolete (the sheet is missing)",
    "huber.value.Intercept": "Intercept",
    "huber.value.Converged": "Converged",
    "huber.value.Exact fit (zero scale)": "Exact fit (zero scale)",
    "huber.value.Median of |residual| / 0.6745": "Median of |residual| / 0.6745",
    "huber.item.Response": "Response",
    "huber.item.Predictors": "Predictors",
    "huber.item.Rows used": "Rows used",
    "huber.item.Rows discarded": "Rows discarded",
    "huber.item.Rows incomplete": "Rows incomplete",
    "huber.item.Rows with invalid values": "Rows with invalid values",
    "huber.item.Rows excluded": "Rows excluded",
    "huber.item.Rank (intercept included)": "Rank (intercept included)",
    "huber.item.Huber constant k": "Huber constant k",
    "huber.item.Scale": "Scale",
    "huber.item.Scale estimate": "Scale estimate",
    "huber.item.Iterations": "Iterations",
    "huber.item.Fit status": "Fit status",
    "huber.item.Last relative change of the residuals": "Last relative change of the residuals",
    "huber.item.Rows with weight below 1": "Rows with weight below 1",
    "huber.item.Smallest weight": "Smallest weight",
    "huber.item.External predictions": "External predictions",
    "huber.item.External rows": "External rows",
    "huber.item.External rows predicted": "External rows predicted",
    "huber.reason.excluded": "Excluded cell in {names}",
    "huber.reason.missing": "Missing value in {names}",
    "huber.reason.invalid": "{name} is not a finite number: {value}",
    "huber.reason.overflow": "The prediction is too large to be represented",
    "huber.reason.obsolete": "The prediction sheet {sheet} is missing: value of the last calculation",
    "huber.note.model": "Huber M estimate with the intercept, by iteratively reweighted least squares started from "
                        "ordinary least squares. It stops when the residuals change by less than 1e-10 relative and "
                        "the scale has settled, within 300 iterations.",
    "huber.note.weights": "Weight 1: |residual| up to k · scale. Below 1: weight = k · scale / |residual|, computed "
                          "on the final residuals. A low weight does not delete the row: it still takes part in the "
                          "fit, with less influence.",
    "huber.note.leverage": "The weights look at the residuals only. They do not protect against every high-leverage "
                           "point: a row with extreme predictor values can attract the fit, leave a small residual and "
                           "keep weight 1. Check the predictors as well.",
    "huber.note.scale": "Scale = median of |residual| / 0.6745, the one used by the last iteration. It is not the "
                        "residual standard deviation of least squares.",
    "huber.note.exact": "The model passes through every row used: every residual is zero to rounding, the fit is exact "
                        "and the scale is null. All the weights are 1 and no row can be called anomalous.",
    "huber.note.least_squares": "Least-squares coefficient: the starting point, where every row weighs the same. A "
                                "large difference from the robust coefficient shows the pull of the rows with a low "
                                "weight.",
    "huber.note.external": "External predictions use the coefficients of this fit; editing only that worksheet does "
                           "not fit again.",
    "huber.note.obsolete": "The prediction sheet {sheet} cannot be read ({problem}): the external predictions are "
                           "obsolete; the fit is still valid.",
    "huber.note.scope": "Not reported: p values and intervals. The ordinary least-squares ones are not valid with "
                        "weights estimated from the same residuals.",
    "huber.error.constant": "The constant k must be a finite number greater than zero: {value} is not.",
    "huber.error.unique": "The worksheet has two columns with the same name.",
    "huber.error.response_none": "Choose the response column.",
    "huber.error.exists": "The column {name} is not in the worksheet.",
    "huber.error.list": "The predictors must be a list of columns.",
    "huber.error.repeat": "The predictor {name} is listed twice.",
    "huber.error.response_predictor": "{name} is the response: it cannot also be a predictor.",
    "huber.error.few": "Choose at least one predictor.",
    "huber.error.many": "At most {limit} predictors ({count} chosen).",
    "huber.error.labels": "The row label column {name} is not in the worksheet.",
    "huber.error.rows": "At most {limit} rows can be used ({count} complete).",
    "huber.error.too_few": "The rows must exceed the coefficients, intercept included: at least {needed} usable rows "
                           "are needed, {count} found.",
    "huber.error.too_few_row": "The rows must exceed the coefficients, intercept included: at least {needed} usable "
                               "rows are needed, {count} found. First discarded: row {row} ({reason}).",
    "huber.error.constant_predictor": "The predictor {name} is constant in the rows used: it cannot be told apart from "
                                      "the intercept. Remove it.",
    "huber.error.collinear": "Insufficient rank: in the rows used the predictor {name} is a linear combination of the "
                             "intercept and {others}. Remove one of them.",
    "huber.error.weighted_rank": "At iteration {iteration} the rows with a sizeable weight no longer determine every "
                                 "coefficient: remove a predictor or use a larger k.",
    "huber.error.zero_scale": "No robust fit: the scale is zero but the fit is not exact. {zero} of {rows} residuals "
                              "are zero to rounding and {other} are not, so the weights are not defined. Check the "
                              "rows with a discrepancy or the number of predictors.",
    "huber.error.convergence": "The fit did not converge in {iterations} iterations (last relative change of the "
                               "residuals {change}): no result is given. Try a larger k or fewer predictors.",
    "huber.error.extreme": "The values are too large or too small for coefficients that can be represented: rescale "
                           "the response or the predictors.",
    "huber.error.columns_shape": "The prediction columns must map each predictor to a column.",
    "huber.error.columns_unknown": "{name} is not a predictor of the model.",
    "huber.error.columns_missing": "Choose the column of the prediction sheet that holds {name}.",
    "huber.error.columns_twice": "The column {column} is chosen for both {first} and {second}.",
    "huber.error.labels_prediction": "The row label column of the prediction sheet must be a column name.",
    "huber.error.sheet_missing": "The prediction sheet {name} is not in the project.",
    "huber.error.sheet_same": "The prediction sheet {name} is the worksheet of the model: choose another one.",
    "huber.error.sheet_unique": "The prediction sheet {name} has two columns with the same name.",
    "huber.error.column_absent": "The column {column} chosen for {name} is not in the prediction sheet {sheet}.",
    "huber.error.labels_absent": "The row label column {column} is not in the prediction sheet {sheet}.",
    "huber.error.sheet_rows": "The prediction sheet has {count} rows: at most {limit} can be predicted.",
    "huber.graph.method": "Huber weight graph",
    "huber.graph.sheet": "Weights",
    "huber.graph.title": "Huber robust regression: weight of each row",
    "huber.graph.x": "Fitted value",
    "huber.graph.y": "Weight",
    "huber.graph.full": "Weight 1 ({count})",
    "huber.graph.reduced": "Weight below 1 ({count})",
    "huber.graph.row": "row {row}",
    "huber.graph.missing": "The sheet this graph reads is not in the analysis.",
}

IT = {
    "huber.method": "Regressione robusta di Huber",
    "huber.menu": "Regressione robusta di Huber…",
    "huber.field.response": "Risposta",
    "huber.field.predictors": "Predittori",
    "huber.field.labels": "Etichette di riga",
    "huber.field.k": "Costante k di Huber",
    "huber.field.linked": "Grafico dei pesi collegato",
    "huber.field.sheet": "Foglio di previsione",
    "huber.field.columns": "Colonne di previsione",
    "huber.field.column": "Colonna",
    "huber.field.sheet_labels": "Etichette di riga della previsione",
    "huber.tab.data": "Dati",
    "huber.tab.model": "Modello",
    "huber.tab.prediction": "Previsione",
    "huber.tab.graph": "Grafico",
    "huber.caption.none_column": "(nessuna)",
    "huber.caption.choose": "(scegli una colonna)",
    "huber.caption.missing_column": "{column} (mancante)",
    "huber.caption.none_sheet": "(nessun foglio di previsione)",
    "huber.caption.missing_sheet": "{sheet} (mancante)",
    "huber.order.up": "Su",
    "huber.order.down": "Giù",
    "huber.match": "Associa per nome",
    "huber.hint.data": "Una risposta numerica e da 1 a 32 predittori numerici, spuntati nell'ordine in cui i risultati "
                       "devono elencarli. L'intercetta è sempre inclusa.",
    "huber.hint.roles": "Risposta: {response}. Predittori: {predictors}.",
    "huber.hint.roles_none": "(nessuno)",
    "huber.hint.rows": "Righe utilizzabili: {used}. Scartate: {incomplete} incomplete, {invalid} con valori non "
                       "validi, {excluded} escluse.",
    "huber.hint.rows_few": "La stima richiede almeno {needed} righe utilizzabili.",
    "huber.hint.labels": "Una colonna che identifica le righe (per esempio ID). È copiata nelle tabelle delle righe; "
                         "non entra nel modello.",
    "huber.hint.k": "I residui fino a k volte la scala conservano peso 1; quelli maggiori pesano "
                    "k · scala / |residuo|. Il valore proposto 1,345 conserva circa il 95% dell'efficienza dei minimi quadrati quando gli "
                    "errori sono normali. Un k più piccolo riduce il peso di più righe; un k molto grande dà i minimi "
                    "quadrati ordinari.",
    "huber.hint.scale": "La scala è la mediana di |residuo| / 0,6745, aggiornata a ogni iterazione.",
    "huber.hint.limits": "Un peso basso non elimina la riga, e i pesi guardano solo i residui: un punto con valori "
                         "estremi dei predittori può comunque attirare la stima e conservare peso 1.",
    "huber.hint.linked": "Aggiunge il grafico dei pesi contro i valori stimati. Legge la diagnostica delle righe: "
                         "cambiarne lo stile non ripete mai la stima.",
    "huber.hint.prediction": "Facoltativo: previsioni per le righe di un altro foglio del progetto.",
    "huber.hint.mapping": "Ogni predittore legge una colonna del foglio di previsione, qualunque sia la sua posizione; "
                          "è proposta la colonna con lo stesso nome. Una riga che non si può prevedere conserva il "
                          "motivo e non ferma le altre.",
    "huber.hint.no_sheet": "Il progetto non ha un altro foglio da prevedere.",
    "huber.hint.prediction_changed": "Modificare solo il foglio di previsione aggiorna le previsioni senza ripetere la "
                                     "stima.",
    "huber.table.Summary": "Riepilogo",
    "huber.table.Coefficients": "Coefficienti",
    "huber.table.Row diagnostics": "Diagnostica delle righe",
    "huber.table.External predictions": "Previsioni esterne",
    "huber.table.Prediction mapping": "Associazione delle colonne",
    "huber.table.Notes": "Note",
    "huber.header.Item": "Voce",
    "huber.header.Value": "Valore",
    "huber.header.Term": "Termine",
    "huber.header.Coefficient": "Coefficiente",
    "huber.header.Least-squares coefficient": "Coefficiente ai minimi quadrati",
    "huber.header.Source row": "Riga di origine",
    "huber.header.Row identity": "Identità della riga",
    "huber.header.Label": "Etichetta",
    "huber.header.Status": "Esito",
    "huber.header.Observed": "Osservato",
    "huber.header.Fitted": "Stimato",
    "huber.header.Residual": "Residuo",
    "huber.header.Weight": "Peso",
    "huber.header.Reason": "Motivo",
    "huber.header.Prediction": "Previsione",
    "huber.header.Predictor": "Predittore",
    "huber.header.Column": "Colonna",
    "huber.header.Note": "Nota",
    "huber.value.Used": "Usata",
    "huber.value.Incomplete": "Incompleta",
    "huber.value.Excluded": "Esclusa",
    "huber.value.Invalid value": "Valore non valido",
    "huber.value.Predicted": "Prevista",
    "huber.value.Obsolete": "Obsoleta",
    "huber.value.Up to date": "Aggiornate",
    "huber.value.Obsolete (the sheet is missing)": "Obsolete (manca il foglio)",
    "huber.value.Intercept": "Intercetta",
    "huber.value.Converged": "Convergenza raggiunta",
    "huber.value.Exact fit (zero scale)": "Stima esatta (scala nulla)",
    "huber.value.Median of |residual| / 0.6745": "Mediana di |residuo| / 0,6745",
    "huber.item.Response": "Risposta",
    "huber.item.Predictors": "Predittori",
    "huber.item.Rows used": "Righe usate",
    "huber.item.Rows discarded": "Righe scartate",
    "huber.item.Rows incomplete": "Righe incomplete",
    "huber.item.Rows with invalid values": "Righe con valori non validi",
    "huber.item.Rows excluded": "Righe escluse",
    "huber.item.Rank (intercept included)": "Rango (intercetta inclusa)",
    "huber.item.Huber constant k": "Costante k di Huber",
    "huber.item.Scale": "Scala",
    "huber.item.Scale estimate": "Stima della scala",
    "huber.item.Iterations": "Iterazioni",
    "huber.item.Fit status": "Stato della stima",
    "huber.item.Last relative change of the residuals": "Ultima variazione relativa dei residui",
    "huber.item.Rows with weight below 1": "Righe con peso minore di 1",
    "huber.item.Smallest weight": "Peso minimo",
    "huber.item.External predictions": "Previsioni esterne",
    "huber.item.External rows": "Righe esterne",
    "huber.item.External rows predicted": "Righe esterne previste",
    "huber.reason.excluded": "Cella esclusa in {names}",
    "huber.reason.missing": "Valore mancante in {names}",
    "huber.reason.invalid": "{name} non è un numero finito: {value}",
    "huber.reason.overflow": "La previsione è troppo grande per essere rappresentata",
    "huber.reason.obsolete": "Il foglio di previsione {sheet} manca: valore dell'ultimo calcolo",
    "huber.note.model": "Stima M di Huber con intercetta, per minimi quadrati ripesati iterativamente a partire dai "
                        "minimi quadrati ordinari. Si ferma quando i residui cambiano meno di 1e-10 in termini "
                        "relativi e la scala si è stabilizzata, entro 300 iterazioni.",
    "huber.note.weights": "Peso 1: |residuo| fino a k · scala. Minore di 1: peso = k · scala / |residuo|, calcolato "
                          "sui residui finali. Un peso basso non elimina la riga: partecipa ancora alla stima, con meno "
                          "influenza.",
    "huber.note.leverage": "I pesi guardano solo i residui. Non proteggono da ogni punto ad alta leva: una riga con "
                           "valori estremi dei predittori può attirare la stima, lasciare un residuo piccolo e "
                           "conservare peso 1. Controlla anche i predittori.",
    "huber.note.scale": "Scala = mediana di |residuo| / 0,6745, quella usata dall'ultima iterazione. Non è la "
                        "deviazione standard dei residui dei minimi quadrati.",
    "huber.note.exact": "Il modello passa per tutte le righe usate: ogni residuo è nullo a meno dell'arrotondamento, "
                        "la stima è esatta e la scala è nulla. Tutti i pesi sono 1 e nessuna riga si può dire anomala.",
    "huber.note.least_squares": "Coefficiente ai minimi quadrati: il punto di partenza, dove ogni riga pesa uguale. "
                                "Una differenza grande dal coefficiente robusto mostra quanto tirano le righe con peso "
                                "basso.",
    "huber.note.external": "Le previsioni esterne usano i coefficienti di questa stima; modificare solo quel foglio "
                           "non ripete la stima.",
    "huber.note.obsolete": "Il foglio di previsione {sheet} non è leggibile ({problem}): le previsioni esterne sono "
                           "obsolete; la stima resta valida.",
    "huber.note.scope": "Non riportati: valori p e intervalli. Quelli dei minimi quadrati ordinari non valgono con "
                        "pesi stimati dagli stessi residui.",
    "huber.error.constant": "La costante k deve essere un numero finito maggiore di zero: {value} non lo è.",
    "huber.error.unique": "Il foglio ha due colonne con lo stesso nome.",
    "huber.error.response_none": "Scegli la colonna della risposta.",
    "huber.error.exists": "La colonna {name} non è nel foglio.",
    "huber.error.list": "I predittori devono essere un elenco di colonne.",
    "huber.error.repeat": "Il predittore {name} è elencato due volte.",
    "huber.error.response_predictor": "{name} è la risposta: non può essere anche un predittore.",
    "huber.error.few": "Scegli almeno un predittore.",
    "huber.error.many": "Al massimo {limit} predittori ({count} scelti).",
    "huber.error.labels": "La colonna delle etichette di riga {name} non è nel foglio.",
    "huber.error.rows": "Si possono usare al massimo {limit} righe ({count} complete).",
    "huber.error.too_few": "Le righe devono superare i coefficienti, intercetta inclusa: servono almeno {needed} righe "
                           "utilizzabili, trovate {count}.",
    "huber.error.too_few_row": "Le righe devono superare i coefficienti, intercetta inclusa: servono almeno {needed} "
                               "righe utilizzabili, trovate {count}. Prima scartata: riga {row} ({reason}).",
    "huber.error.constant_predictor": "Il predittore {name} è costante nelle righe usate: non si distingue "
                                      "dall'intercetta. Toglilo.",
    "huber.error.collinear": "Rango insufficiente: nelle righe usate il predittore {name} è una combinazione lineare "
                             "dell'intercetta e di {others}. Togline uno.",
    "huber.error.weighted_rank": "All'iterazione {iteration} le righe con un peso apprezzabile non determinano più "
                                 "tutti i coefficienti: togli un predittore o usa un k più grande.",
    "huber.error.zero_scale": "Nessuna stima robusta: la scala è nulla ma la stima non è esatta. {zero} residui su "
                              "{rows} sono nulli a meno dell'arrotondamento e {other} no, quindi i pesi non sono "
                              "definiti. Controlla le righe con uno scarto o il numero di predittori.",
    "huber.error.convergence": "La stima non è arrivata a convergenza in {iterations} iterazioni (ultima variazione "
                               "relativa dei residui {change}): nessun risultato. Prova un k più grande o meno "
                               "predittori.",
    "huber.error.extreme": "I valori sono troppo grandi o troppo piccoli per coefficienti rappresentabili: riscala la "
                           "risposta o i predittori.",
    "huber.error.columns_shape": "Le colonne di previsione devono associare ogni predittore a una colonna.",
    "huber.error.columns_unknown": "{name} non è un predittore del modello.",
    "huber.error.columns_missing": "Scegli la colonna del foglio di previsione che contiene {name}.",
    "huber.error.columns_twice": "La colonna {column} è scelta sia per {first} sia per {second}.",
    "huber.error.labels_prediction": "Le etichette di riga del foglio di previsione devono essere il nome di una "
                                     "colonna.",
    "huber.error.sheet_missing": "Il foglio di previsione {name} non è nel progetto.",
    "huber.error.sheet_same": "Il foglio di previsione {name} è il foglio del modello: scegline un altro.",
    "huber.error.sheet_unique": "Il foglio di previsione {name} ha due colonne con lo stesso nome.",
    "huber.error.column_absent": "La colonna {column} scelta per {name} non è nel foglio di previsione {sheet}.",
    "huber.error.labels_absent": "La colonna delle etichette {column} non è nel foglio di previsione {sheet}.",
    "huber.error.sheet_rows": "Il foglio di previsione ha {count} righe: se ne possono prevedere al massimo {limit}.",
    "huber.graph.method": "Grafico dei pesi di Huber",
    "huber.graph.sheet": "Pesi",
    "huber.graph.title": "Regressione robusta di Huber: peso di ogni riga",
    "huber.graph.x": "Valore stimato",
    "huber.graph.y": "Peso",
    "huber.graph.full": "Peso 1 ({count})",
    "huber.graph.reduced": "Peso minore di 1 ({count})",
    "huber.graph.row": "riga {row}",
    "huber.graph.missing": "Il foglio letto da questo grafico non è nell'analisi.",
}
