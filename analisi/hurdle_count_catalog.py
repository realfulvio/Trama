"""Captions, hints, result labels and validation messages of Hurdle count regression, in English and Italian.

The English ``hurdle.error.`` entries are the exact messages raised by ``hurdle_count`` (formatted with
``str.format``); ``hurdle_count_labels`` translates them. A few checks shared with Multinomial logistic regression
(reading of categorical columns) raise that catalog's ``mnl.error.`` messages. Recipes keep the English canonical
field names, so nothing here reaches a calculation.
"""

_PAIRS = {
    "hurdle.method": ("Hurdle count regression", "Regressione hurdle per conteggi"),
    # Fields of the recipe.
    "hurdle.field.count": ("Count", "Conteggio"),
    "hurdle.field.exposure": ("Exposure", "Esposizione"),
    "hurdle.field.zero_predictors": ("Predictors of a positive count",
                                     "Predittori della probabilità di un conteggio positivo"),
    "hurdle.field.zero_categorical": ("Categorical predictors (positive count)",
                                      "Predittori categorici (probabilità di un positivo)"),
    "hurdle.field.zero_intercept_only": ("Intercept only (probability of a positive count)",
                                         "Solo intercetta (probabilità di un positivo)"),
    "hurdle.field.count_predictors": ("Predictors of the count if positive",
                                      "Predittori del valore del conteggio se positivo"),
    "hurdle.field.count_categorical": ("Categorical predictors (count)", "Predittori categorici (conteggio)"),
    "hurdle.field.count_intercept_only": ("Intercept only (count value)", "Solo intercetta (valore del conteggio)"),
    "hurdle.field.base_levels": ("Reference levels", "Livelli di riferimento"),
    "hurdle.field.distribution": ("Count distribution", "Distribuzione del conteggio"),
    "hurdle.field.level": ("Confidence level (%)", "Livello di confidenza (%)"),
    "hurdle.field.sheet": ("Prediction sheet", "Foglio delle previsioni"),
    "hurdle.field.columns": ("Prediction columns", "Colonne delle previsioni"),
    "hurdle.field.column": ("Column of the prediction worksheet", "Colonna del foglio delle previsioni"),
    "hurdle.field.labels": ("Prediction row labels", "Etichette delle righe previste"),
    "hurdle.field.show_graph": ("Show graph", "Mostra il grafico"),
    "hurdle.field.graph_row": ("Graph row", "Riga del grafico"),
    "hurdle.field.graph_k": ("Largest count shown", "Conteggio massimo mostrato (K)"),
    # Pages and choices.
    "hurdle.tab.data": ("Data", "Dati"),
    "hurdle.tab.zero": ("Positive or zero", "Positivo o zero"),
    "hurdle.tab.count": ("Count if positive", "Conteggio se positivo"),
    "hurdle.tab.prediction": ("Prediction", "Previsioni"),
    "hurdle.tab.graph": ("Graph", "Grafico"),
    "hurdle.choice.Zero-truncated Poisson": ("Zero-truncated Poisson", "Poisson troncata a zero"),
    "hurdle.choice.Zero-truncated negative binomial (NB2)": (
        "Zero-truncated negative binomial (NB2)", "Binomiale negativa NB2 troncata a zero"),
    "hurdle.caption.predictors": ("Predictors", "Predittori"),
    "hurdle.caption.categorical": ("Categorical", "Categorico"),
    "hurdle.caption.intercept_only": ("Intercept only", "Solo intercetta"),
    "hurdle.caption.none": ("(none)", "(nessuna)"),
    "hurdle.caption.none_sheet": ("(none)", "(nessuno)"),
    "hurdle.caption.missing_sheet": ("{sheet} (missing)", "{sheet} (mancante)"),
    "hurdle.caption.missing_column": ("{column} (missing)", "{column} (mancante)"),
    "hurdle.caption.missing_level": ("{level} (missing)", "{level} (mancante)"),
    "hurdle.caption.unmapped": ("(choose a column)", "(scegli una colonna)"),
    "hurdle.caption.variable": ("Variable", "Variabile"),
    "hurdle.caption.role": ("Role", "Ruolo"),
    # Hints.
    "hurdle.hint.data": ("The count must be a whole number of 0 or more. Rows with a missing or excluded cell in the "
                         "count, the exposure or any predictor of either part are left out once, from both parts.",
                         "Il conteggio deve essere un numero intero maggiore o uguale a 0. Le righe con una cella "
                         "mancante o esclusa nel conteggio, nell'esposizione o in un predittore di una delle due parti "
                         "vengono tolte una volta sola, da entrambe le parti."),
    "hurdle.hint.exposure": ("Optional. A column of positive values: log(exposure) enters the count part with "
                             "coefficient 1.",
                             "Facoltativa. Una colonna di valori positivi: log(esposizione) entra nella parte del "
                             "conteggio con coefficiente 1."),
    "hurdle.hint.zero": ("Logit of P(Y > 0), estimated on every row used. Numeric columns are continuous unless you "
                         "check Categorical; text columns are always categorical.",
                         "Logit di P(Y > 0), stimato su tutte le righe usate. Le colonne numeriche sono continue "
                         "se non spunti Categorico; le colonne di testo sono sempre categoriche."),
    "hurdle.hint.count": ("Log of the mean of the base count model, estimated on the positive rows only, with the "
                          "probability of 0 removed (truncation).",
                          "Logaritmo della media del modello di conteggio di base, stimato solo sulle righe "
                          "positive, togliendo la probabilità dello 0 (troncamento)."),
    "hurdle.hint.intercept_only": ("Only a constant: no predictor for this part.",
                                   "Solo una costante: nessun predittore per questa parte."),
    "hurdle.hint.distribution": ("NB2 adds the dispersion α (Var = μ + αμ²). If its maximum is at the Poisson limit "
                                 "α → 0 the analysis stops and asks for the Poisson part.",
                                 "La NB2 aggiunge la dispersione α (Var = μ + αμ²). Se il massimo è al limite di "
                                 "Poisson α → 0 l'analisi si ferma e chiede la parte di Poisson."),
    "hurdle.hint.base_levels": ("Level of each categorical predictor that the other levels are compared with, the "
                                "same in both parts. The first level in the worksheet order is the default.",
                                "Livello di ogni predittore categorico con cui si confrontano gli altri, uguale nelle "
                                "due parti. Il primo livello nell'ordine del foglio è quello predefinito."),
    "hurdle.hint.levels_none": ("No categorical predictor.", "Nessun predittore categorico."),
    "hurdle.hint.prediction": ("Applies the fitted model to another worksheet of the project. Every row is kept in "
                               "order; a row with a missing value, a level the model has not seen or an exposure "
                               "that is not positive gets no prediction and the reason.",
                               "Applica il modello stimato a un altro foglio del progetto. Ogni riga resta al suo "
                               "posto; una riga con un valore mancante, un livello che il modello non conosce o "
                               "un'esposizione non positiva resta senza previsione, con il motivo."),
    "hurdle.hint.mapping": ("Each variable reads the column you choose here. A column with the same name is "
                            "proposed; check the association before running.",
                            "Ogni variabile legge la colonna scelta qui. Viene proposta la colonna con lo stesso "
                            "nome; controlla l'associazione prima di eseguire."),
    "hurdle.hint.no_sheet": ("The project has no other worksheet with data to predict.",
                             "Il progetto non ha un altro foglio con dati da prevedere."),
    "hurdle.hint.prediction_changed": ("Changing only the prediction worksheet, the graph row or K reuses the "
                                       "fitted model.",
                                       "Se cambi solo il foglio delle previsioni, la riga del grafico o K, il "
                                       "modello stimato viene riusato."),
    "hurdle.hint.graph": ("Bars of P(Y = 0), …, P(Y = K) and P(Y > K) for one row of the prediction worksheet "
                          "(its source row, from 1). K also sets the probability columns of the predictions.",
                          "Barre di P(Y = 0), …, P(Y = K) e P(Y > K) per una riga del foglio delle previsioni (la "
                          "riga di origine, da 1). K stabilisce anche le colonne di probabilità delle previsioni."),
    "hurdle.hint.graph_sheet": ("The graph needs a prediction worksheet.",
                                "Il grafico richiede un foglio delle previsioni."),
    # Words in cells.
    "hurdle.part.zero": ("zero hurdle", "probabilità di un positivo"),
    "hurdle.part.count": ("count part", "parte del conteggio"),
    "hurdle.type.categorical": ("Categorical", "Categorico"),
    "hurdle.type.continuous": ("Continuous", "Continuo"),
    "hurdle.role.zero": ("Zero hurdle", "Probabilità di un positivo"),
    "hurdle.role.count": ("Count", "Conteggio"),
    "hurdle.role.both": ("Both parts", "Entrambe le parti"),
    "hurdle.role.exposure": ("Exposure", "Esposizione"),
    "hurdle.value.log_alpha_scale": ("log(alpha)", "log(alfa)"),
    "hurdle.value.zeros": ("Zeros", "Zeri"),
    "hurdle.value.total": ("Total count", "Totale dei conteggi"),
    "hurdle.value.row_removed": ("Row removed", "Riga rimossa"),
    "hurdle.value.Intercept": ("Intercept", "Intercetta"),
    "hurdle.value.OK": ("OK", "OK"),
    "hurdle.value.Used": ("Used", "Usata"),
    "hurdle.value.Excluded": ("Excluded", "Esclusa"),
    "hurdle.value.Incomplete": ("Incomplete", "Incompleta"),
    "hurdle.value.Missing predictor": ("Missing predictor", "Predittore mancante"),
    "hurdle.value.Unknown level": ("Unknown level", "Livello sconosciuto"),
    "hurdle.value.Invalid value": ("Invalid value", "Valore non valido"),
    "hurdle.value.Invalid exposure": ("Invalid exposure", "Esposizione non valida"),
    "hurdle.value.Missing exposure": ("Missing exposure", "Esposizione mancante"),
    "hurdle.value.Zero hurdle": ("Zero hurdle", "Probabilità di un positivo"),
    "hurdle.value.Count": ("Count", "Conteggio"),
    "hurdle.value.Zero-truncated Poisson": ("Zero-truncated Poisson", "Poisson troncata a zero"),
    "hurdle.value.Zero-truncated negative binomial (NB2)": ("Zero-truncated negative binomial (NB2)",
                                                            "Binomiale negativa NB2 troncata a zero"),
    "hurdle.value.Inverse observed information, per block (Wald)": (
        "Inverse observed information, per block (Wald)", "Inversa dell'informazione osservata, per blocco (Wald)"),
    "hurdle.value.log(alpha)": ("log(alpha)", "log(alfa)"),
    # Notes.
    "hurdle.note.model": ("Hurdle model: logit P(Y > 0) on every row used; the positive counts follow the base model "
                          "truncated at zero. The two parts are estimated separately and their log likelihoods add "
                          "up.",
                          "Modello hurdle: logit di P(Y > 0) su tutte le righe usate; i conteggi positivi seguono il "
                          "modello di base troncato a zero. Le due parti si stimano separatamente e le loro "
                          "log-verosimiglianze si sommano."),
    "hurdle.note.ratio": ("Odds ratio: exp of a coefficient of the zero hurdle. Rate ratio: exp of a coefficient of "
                          "the count part, the ratio of the means of the base (untruncated) model; the ratio of the "
                          "conditional means E(Y | Y > 0) also depends on the truncation.",
                          "Odds ratio: esponenziale di un coefficiente della parte positiva. Rapporto dei tassi: "
                          "esponenziale di un coefficiente del conteggio, rapporto delle medie del modello di base "
                          "(non troncato); il rapporto delle medie condizionate E(Y | Y > 0) dipende anche dal "
                          "troncamento."),
    "hurdle.note.covariance": ("Standard errors, Wald intervals and z tests from the inverse observed information "
                               "of each part.",
                               "Errori standard, intervalli di Wald e test z dall'inversa dell'informazione "
                               "osservata di ciascuna parte."),
    "hurdle.note.dispersion": ("NB2 dispersion: Var_base(Y) = μ + αμ². Its standard error and interval are on the "
                               "log(α) scale; α and its limits are their exponentials; θ = 1/α.",
                               "Dispersione NB2: Var_base(Y) = μ + αμ². Errore standard e intervallo sono sulla scala "
                               "log(α); α e i suoi limiti ne sono gli esponenziali; θ = 1/α."),
    "hurdle.note.exposure": ("Exposure {name}: its logarithm enters the count part with coefficient 1.",
                             "Esposizione {name}: il suo logaritmo entra nella parte del conteggio con coefficiente "
                             "1."),
    # Reasons.
    "hurdle.reason.excluded": ("Excluded cell in column {column}.", "Cella esclusa nella colonna {column}."),
    "hurdle.reason.missing": ("Missing value in column {column}.", "Valore mancante nella colonna {column}."),
    "hurdle.reason.level": ("Level {value} of column {column} was not in the estimation data.",
                            "Il livello {value} della colonna {column} non era nei dati di stima."),
    "hurdle.reason.number": ("Column {column} holds {value}, which is not a finite number.",
                             "La colonna {column} contiene {value}, che non è un numero finito."),
    "hurdle.reason.exposure": ("Exposure column {column} holds {value}; it must be a positive number.",
                               "La colonna dell'esposizione {column} contiene {value}; deve essere un numero "
                               "positivo."),
    "hurdle.reason.exposure_missing": ("No exposure in column {column}.",
                                       "Esposizione mancante nella colonna {column}."),
    "hurdle.reason.row_excluded": ("Excluded row.", "Riga esclusa."),
    "hurdle.reason.row_incomplete": ("A chosen cell is empty.", "Una cella scelta è vuota."),
    "hurdle.reason.graph_removed": ("Row {row} is not in the prediction worksheet, which has {count} rows.",
                                    "La riga {row} non è nel foglio delle previsioni, che ha {count} righe."),
    # Graph.
    "hurdle.graph.title": ("Predicted distribution, row {row}", "Distribuzione prevista, riga {row}"),
    "hurdle.graph.x": ("Count", "Conteggio"),
    "hurdle.graph.y": ("Probability", "Probabilità"),
    "hurdle.graph.mass": ("P(Y = k)", "P(Y = k)"),
    "hurdle.graph.tail": ("P(Y > {k})", "P(Y > {k})"),
    "hurdle.graph.unavailable": ("No prediction for row {row}: {reason}", "Nessuna previsione per la riga {row}: "
                                                                          "{reason}"),
    # Errors (the English text is the exact message of the engine).
    "hurdle.error.flag": ("{name} must be on or off.", "{name} deve essere attivo o disattivo."),
    "hurdle.error.list": ("{name} must be a list of column names.", "{name} deve essere un elenco di colonne."),
    "hurdle.error.column_exists": ('{field}: "{name}" is not a column of the worksheet.',
                                   '{field}: "{name}" non è una colonna del foglio.'),
    "hurdle.error.column_repeat": ('{field}: "{name}" is chosen more than once.',
                                   '{field}: "{name}" è scelta più di una volta.'),
    "hurdle.error.unique": ("Worksheet column names must be unique.",
                            "I nomi delle colonne del foglio devono essere univoci."),
    "hurdle.error.count_choose": ("Choose a column for Count.", "Scegli una colonna per il conteggio."),
    "hurdle.error.exposure_count": ('The exposure cannot be the count column "{name}".',
                                    'L\'esposizione non può essere la colonna del conteggio "{name}".'),
    "hurdle.error.predictors_none": ("Choose at least one column for {field}, or turn on {flag}.",
                                     "Scegli almeno una colonna per {field}, oppure attiva {flag}."),
    "hurdle.error.predictors_count": ("Select up to {limit} columns for {field}; {count} were chosen.",
                                      "Seleziona al massimo {limit} colonne per {field}; ne sono state scelte "
                                      "{count}."),
    "hurdle.error.predictor_count": ('{field} cannot include the count column "{name}".',
                                     '{field} non può includere la colonna del conteggio "{name}".'),
    "hurdle.error.predictor_exposure": ('{field} cannot include the exposure column "{name}".',
                                        '{field} non può includere la colonna dell\'esposizione "{name}".'),
    "hurdle.error.categorical_subset": ('{field}: "{name}" is not one of the chosen {predictors}.',
                                        '{field}: "{name}" non è tra i {predictors} scelti.'),
    "hurdle.error.distribution": ('Count distribution: "{name}" is not one of Zero-truncated Poisson, '
                                  'Zero-truncated negative binomial (NB2).',
                                  'Distribuzione del conteggio: "{name}" non è Poisson troncata a zero né '
                                  'Binomiale negativa NB2 troncata a zero.'),
    "hurdle.error.level": ("Confidence level (%) must be a number greater than 0 and less than 100.",
                           "Il livello di confidenza (%) deve essere un numero maggiore di 0 e minore di 100."),
    "hurdle.error.graph_row": ("Graph row must be a whole number from {low} to {high}.",
                               "La riga del grafico deve essere un numero intero da {low} a {high}."),
    "hurdle.error.graph_k": ("Largest count shown must be a whole number from {low} to {high}.",
                             "Il conteggio massimo mostrato deve essere un numero intero da {low} a {high}."),
    "hurdle.error.graph_sheet": ("The graph shows a row of the prediction worksheet: choose a Prediction sheet first.",
                                 "Il grafico mostra una riga del foglio delle previsioni: scegli prima un foglio "
                                 "delle previsioni."),
    "hurdle.error.predict_sheet": ("Prediction sheet must be the title of a worksheet.",
                                   "Il foglio delle previsioni deve essere il titolo di un foglio."),
    "hurdle.error.predict_columns_shape": ("Prediction columns must map every variable to a column.",
                                           "Le colonne delle previsioni devono associare ogni variabile a una "
                                           "colonna."),
    "hurdle.error.predict_columns_missing": ('Choose the column of the prediction worksheet for "{name}".',
                                             'Scegli la colonna del foglio delle previsioni per "{name}".'),
    "hurdle.error.predict_columns_unknown": ('Prediction columns: "{name}" is not a variable of the model.',
                                             'Colonne delle previsioni: "{name}" non è una variabile del modello.'),
    "hurdle.error.predict_labels": ("Prediction row labels must be a column name.",
                                    "Le etichette delle righe previste devono essere il nome di una colonna."),
    "hurdle.error.predictor_number": ('Row {row}: predictor "{name}" holds {value}, which is not a finite number.',
                                      'Riga {row}: il predittore "{name}" contiene {value}, che non è un numero '
                                      'finito.'),
    "hurdle.error.category_levels": ('The categorical predictor "{name}" has a single level among the rows used.',
                                     'Il predittore categorico "{name}" ha un solo livello nelle righe usate.'),
    "hurdle.error.base_level": ('Reference level "{level}" of "{name}" is not one of its levels: {names}.',
                                'Il livello di riferimento "{level}" di "{name}" non è tra i suoi livelli: '
                                '{names}.'),
    "hurdle.error.base_shape": ("Reference levels must map categorical predictors to one of their levels.",
                                "I livelli di riferimento devono associare ai predittori categorici uno dei loro "
                                "livelli."),
    "hurdle.error.base_predictor": ('Reference levels: "{name}" is not a categorical predictor of the model.',
                                    'Livelli di riferimento: "{name}" non è un predittore categorico del modello.'),
    "hurdle.error.coefficients": ("The {part} would have {count} coefficients including the intercept; the limit is "
                                  "{limit}.",
                                  "La {part} avrebbe {count} coefficienti compresa l'intercetta; il limite è "
                                  "{limit}."),
    "hurdle.error.too_few": ("The {part} has {count} rows for {parameters} coefficients: it needs more rows than "
                             "coefficients.",
                             "La {part} ha {count} righe per {parameters} coefficienti: servono più righe che "
                             "coefficienti."),
    "hurdle.error.constant": ('The term "{name}" is constant in the rows of the {part}: it cannot be estimated.',
                              'Il termine "{name}" è costante nelle righe della {part}: non si può stimare.'),
    "hurdle.error.count_constant": ('The term "{name}" is constant among the positive counts (for example a level '
                                    'with no positive count): the {part} cannot estimate it.',
                                    'Il termine "{name}" è costante fra i conteggi positivi (per esempio un livello '
                                    'senza conteggi positivi): la {part} non lo può stimare.'),
    "hurdle.error.rank": ('The design of the {part} is rank deficient: "{name}" is a combination of other terms.',
                          'Il disegno della {part} è carente di rango: "{name}" è combinazione di altri termini.'),
    "hurdle.error.no_rows": ("No complete rows: every row misses the count, the exposure or a predictor, or has an "
                             "excluded cell.",
                             "Nessuna riga completa: ogni riga manca del conteggio, dell'esposizione o di un "
                             "predittore, oppure ha una cella esclusa."),
    "hurdle.error.rows": ("Hurdle count regression reads up to {limit} complete rows; this worksheet has {count}.",
                          "La regressione hurdle legge al massimo {limit} righe complete; questo foglio ne ha "
                          "{count}."),
    "hurdle.error.count_number": ('Row {row}: the count "{name}" holds {value}, which is not a number.',
                                  'Riga {row}: il conteggio "{name}" contiene {value}, che non è un numero.'),
    "hurdle.error.negative_count": ('Row {row}: the count "{name}" is {value}; counts must be 0 or more.',
                                    'Riga {row}: il conteggio "{name}" vale {value}; i conteggi devono essere 0 '
                                    'o più.'),
    "hurdle.error.noninteger_count": ('Row {row}: the count "{name}" is {value}, which is not a whole number.',
                                      'Riga {row}: il conteggio "{name}" vale {value}, che non è un numero intero.'),
    "hurdle.error.exposure_number": ('Row {row}: the exposure "{name}" holds {value}, which is not a finite number.',
                                     'Riga {row}: l\'esposizione "{name}" contiene {value}, che non è un numero '
                                     'finito.'),
    "hurdle.error.invalid_exposure": ('Row {row}: the exposure "{name}" is {value}; it must be greater than 0.',
                                      'Riga {row}: l\'esposizione "{name}" vale {value}; deve essere maggiore di 0.'),
    "hurdle.error.no_positive": ('Every count of "{name}" in the rows used is 0: the model needs positive counts.',
                                 'Tutti i conteggi di "{name}" nelle righe usate valgono 0: il modello richiede '
                                 'conteggi positivi.'),
    "hurdle.error.no_zero": ('No count of "{name}" in the rows used is 0: the hurdle needs zeros. Use a count '
                             'regression instead.',
                             'Nessun conteggio di "{name}" nelle righe usate vale 0: la parte hurdle richiede degli '
                             'zeri. Usa una regressione per conteggi.'),
    "hurdle.error.positive_boundary": ('Every positive count of "{name}" is 1: the truncated count part has its '
                                       'maximum at the boundary μ → 0 and no estimate.',
                                       'Tutti i conteggi positivi di "{name}" valgono 1: la parte del conteggio '
                                       'troncata ha il massimo al confine μ → 0 e nessuna stima.'),
    "hurdle.error.positive_boundary_mean": ("The truncated count part has its maximum at the boundary μ → 0 and no "
                                            "estimate.",
                                            "La parte del conteggio troncata ha il massimo al confine μ → 0 e "
                                            "nessuna stima."),
    "hurdle.error.converge": ("The {part} did not converge.", "La stima della {part} non converge."),
    "hurdle.error.separation": ('The zero hurdle is separated: "{term}" predicts which counts are positive (almost) '
                                'perfectly, so its coefficient has no finite estimate.',
                                'La parte positiva è separata: "{term}" prevede (quasi) perfettamente quali '
                                'conteggi sono positivi, quindi il suo coefficiente non ha una stima finita.'),
    "hurdle.error.curvature": ("The information matrix of the {part} is singular at the estimate: no standard "
                               "errors.",
                               "La matrice d'informazione della {part} è singolare nella stima: niente errori "
                               "standard."),
    "hurdle.error.count_numeric": ("The count part cannot be evaluated at its starting values.",
                                   "La parte del conteggio non si può valutare nei valori iniziali."),
    "hurdle.error.count_boundary": ('The count part runs to the boundary μ → 0 along "{term}" (for example a level '
                                    'whose positive counts are all 1): no finite estimate.',
                                    'La parte del conteggio va al confine μ → 0 lungo "{term}" (per esempio un '
                                    'livello con tutti i conteggi positivi pari a 1): nessuna stima finita.'),
    "hurdle.error.nb_curvature": ("NB2: the curvature of the likelihood is singular or not negative at the solution; "
                                  "the dispersion is not identified.",
                                  "NB2: la curvatura della verosimiglianza è singolare o non negativa nella "
                                  "soluzione; la dispersione non è identificata."),
    "hurdle.error.nb_converge": ("NB2: the estimate did not converge in {iterations} iterations.",
                                 "NB2: la stima non converge in {iterations} iterazioni."),
    "hurdle.error.poisson_limit": ("NB2: the likelihood is highest at the Poisson limit α → 0. Run the model again "
                                   "with Zero-truncated Poisson.",
                                   "NB2: la verosimiglianza è massima al limite di Poisson α → 0. Ripeti il modello "
                                   "con Poisson troncata a zero."),
    "hurdle.error.nb_unbounded": ("NB2: the dispersion α grows without bound (above 1e6); the count part is not "
                                  "identified.",
                                  "NB2: la dispersione α cresce senza limite (oltre 1e6); la parte del conteggio non "
                                  "è identificata."),
    "hurdle.error.predict_missing": ('The prediction worksheet "{name}" is not in the project.',
                                     'Il foglio delle previsioni "{name}" non è nel progetto.'),
    "hurdle.error.predict_same": ('The prediction worksheet "{name}" is the estimation worksheet; choose another '
                                  'one.',
                                  'Il foglio delle previsioni "{name}" è il foglio di stima; scegline un altro.'),
    "hurdle.error.predict_unique": ('Column names of the prediction worksheet "{name}" must be unique.',
                                    'I nomi delle colonne del foglio delle previsioni "{name}" devono essere '
                                    'univoci.'),
    "hurdle.error.predict_column": ('"{name}" reads column "{column}", which is not in the worksheet "{sheet}".',
                                    '"{name}" legge la colonna "{column}", che non è nel foglio "{sheet}".'),
    "hurdle.error.predict_label_column": ('Prediction row labels: column "{column}" is not in the worksheet '
                                          '"{sheet}".',
                                          'Etichette delle righe previste: la colonna "{column}" non è nel foglio '
                                          '"{sheet}".'),
    "hurdle.error.predict_rows": ("The prediction worksheet can have up to {limit} rows; it has {count}.",
                                  "Il foglio delle previsioni può avere al massimo {limit} righe; ne ha {count}."),
}

# Table titles and column headers.
_TABLES = {
    "Model summary": "Riepilogo del modello", "Zero hurdle coefficients": "Coefficienti della probabilità di un "
                                                                          "positivo",
    "Count coefficients": "Coefficienti del conteggio", "Dispersion": "Dispersione", "Calibration": "Calibrazione",
    "Fitted values": "Valori stimati", "Predictors": "Predittori", "Notes": "Note",
    "Predictions on sheet": "Previsioni sul foglio", "Prediction mapping": "Associazione delle colonne",
    "Graph masses": "Masse del grafico",
}
_HEADERS = {
    "Count": "Conteggio", "Exposure": "Esposizione", "Count distribution": "Distribuzione del conteggio", "N": "N",
    "N positive": "N positivi", "N zero": "N zeri", "Rows excluded": "Righe escluse",
    "Rows incomplete": "Righe incomplete", "Parameters": "Parametri", "Alpha": "Alfa",
    "Log likelihood (zero hurdle)": "Log-verosimiglianza (probabilità di un positivo)",
    "Log likelihood (count)": "Log-verosimiglianza (conteggio)", "Log likelihood": "Log-verosimiglianza",
    "AIC": "AIC", "BIC": "BIC", "Covariance": "Covarianza", "Confidence level (%)": "Livello di confidenza (%)",
    "Iterations (zero hurdle)": "Iterazioni (probabilità di un positivo)",
    "Iterations (count)": "Iterazioni (conteggio)", "Max |score| (zero hurdle)": "Max |score| (probabilità di un "
                                                                                "positivo)",
    "Max |score| (count)": "Max |score| (conteggio)", "Model": "Modello",
    "Term": "Termine", "Estimate": "Stima", "SE": "ES", "CI lower": "IC inferiore", "CI upper": "IC superiore",
    "z": "z", "p": "p", "Odds ratio": "Odds ratio", "Odds ratio lower": "Odds ratio inferiore",
    "Odds ratio upper": "Odds ratio superiore", "Rate ratio": "Rapporto dei tassi",
    "Rate ratio lower": "Rapporto dei tassi inferiore", "Rate ratio upper": "Rapporto dei tassi superiore",
    "Parameter": "Parametro", "Alpha lower": "Alfa inferiore", "Alpha upper": "Alfa superiore", "Theta": "Theta",
    "Scale of SE": "Scala dell'ES", "Quantity": "Quantità", "Observed": "Osservato", "Expected": "Atteso",
    "Observed − expected": "Osservato − atteso", "Source row": "Riga di origine", "P(Y > 0)": "P(Y > 0)",
    "Conditional mean": "Media condizionata", "Mean": "Media", "P(Y = 0)": "P(Y = 0)", "Status": "Stato",
    "Reason": "Motivo", "Part": "Parte", "Predictor": "Predittore", "Type": "Tipo",
    "Reference level": "Livello di riferimento", "Levels": "Livelli", "Terms": "Termini", "Note": "Nota",
    "Label": "Etichetta", "Variable": "Variabile", "Column": "Colonna", "Role": "Ruolo",
    "Probability": "Probabilità", "Row": "Riga",
}

EN = {key: pair[0] for key, pair in _PAIRS.items()}
IT = {key: pair[1] for key, pair in _PAIRS.items()}
for _title, _italian in _TABLES.items():
    EN[f"hurdle.table.{_title}"], IT[f"hurdle.table.{_title}"] = _title, _italian
for _header, _italian in _HEADERS.items():
    EN[f"hurdle.header.{_header}"], IT[f"hurdle.header.{_header}"] = _header, _italian
