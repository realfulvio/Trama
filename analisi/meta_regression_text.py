"""English and Italian text of Meta-regression (REML): captions, notes, result words and engine messages.

The ``metareg.error.`` entries are the English messages raised by ``meta_regression`` with their placeholders;
``i18n.translate_message`` matches them and copies the values literally. Recipes, sheets and columns stay English.
"""

INTERFACE = {
    "method": ("Meta-regression (REML)", "Meta-regressione (REML)"),
    "tab.data": ("Studies and moderators", "Studi e moderatori"),
    "tab.model": ("Model", "Modello"),
    "tab.profile": ("Profile and graph", "Profilo e grafico"),
    "field.study": ("Study", "Studio"),
    "field.estimate": ("Estimate", "Stima"),
    "field.se": ("Standard error", "Errore standard"),
    "field.se_ratio": ("SE of ln(ratio)", "ES di ln(rapporto)"),
    "field.measure": ("Measure", "Misura"),
    "field.numeric": ("Numeric moderators", "Moderatori numerici"),
    "field.categorical": ("Categorical moderators", "Moderatori categoriali"),
    "field.reference": ("Reference levels", "Livelli di riferimento"),
    "field.inference": ("Inference", "Inferenza"),
    "field.level": ("Confidence level (%)", "Livello di confidenza (%)"),
    "field.profile": ("Profile variable", "Variabile del profilo"),
    "field.profile_values": ("Profile values", "Valori del profilo"),
    "field.fixed": ("Fixed moderator values", "Valori fissati degli altri moderatori"),
    "field.graph": ("Show graph", "Mostra il grafico"),
    "choice.wald": ("Wald", "Wald"),
    "note.data": (
        "One row per study with an effect estimate and its standard error. Choose the moderators: numeric columns "
        "enter the model as they are, categorical columns as indicators of every level except the reference. A row "
        "with a blank or excluded cell in any chosen column is left out, and the omitted rows are listed by their "
        "worksheet position.",
        "Una riga per studio, con la stima dell’effetto e il suo errore standard. Scegli i moderatori: le colonne "
        "numeriche entrano nel modello così come sono, quelle categoriali come indicatori di ogni livello tranne "
        "il riferimento. Una riga con una cella vuota o esclusa in una colonna scelta viene lasciata fuori, e le "
        "righe omesse sono elencate con la loro posizione nel foglio."),
    "note.ratio": (
        "Ratio: enter the ratios themselves and, as SE, the standard error of the NATURAL LOGARITHM of each ratio. "
        "The model is fitted on ln(ratio) and the coefficient table is on that scale; only the profile and the "
        "graph show ratios.",
        "Rapporto: inserisci i rapporti così come sono e, come ES, l’errore standard del LOGARITMO NATURALE di "
        "ciascun rapporto. Il modello è stimato su ln(rapporto) e la tabella dei coefficienti è su quella scala; "
        "solo il profilo e il grafico mostrano i rapporti."),
    "note.reference": (
        "Reference levels: one line (or entry separated by a semicolon) per categorical moderator, written "
        "Column = Level. Without an entry the first level in alphabetical order is the reference.",
        "Livelli di riferimento: una riga (oppure voci separate da punto e virgola) per ogni moderatore "
        "categoriale, scritta Colonna = Livello. Senza voce, il riferimento è il primo livello in ordine "
        "alfabetico."),
    "note.model": (
        "Tau² is estimated by REML and set to 0 when the criterion is lowest on that boundary. Wald uses the normal "
        "distribution. Modified Knapp–Hartung multiplies the covariance by max(1, QE/(N − rank)) and uses t with "
        "N − rank degrees of freedom.",
        "Tau² è stimato con REML e posto a 0 quando il criterio è minimo su quel confine. Wald usa la distribuzione "
        "normale. Knapp–Hartung modificato moltiplica la covarianza per max(1, QE/(N − rango)) e usa t con "
        "N − rango gradi di libertà."),
    "note.profile": (
        "The profile gives the mean effect and its confidence interval over the values of one numeric moderator, "
        "for every combination of the categorical levels. The other numeric moderators stay at the values written "
        "as Column = value (one per line), or at their mean. Leave the values empty for five evenly spaced values "
        "between the smallest and the largest. Separate values with semicolons or blanks.",
        "Il profilo dà l’effetto medio e il suo intervallo di confidenza sui valori di un moderatore numerico, per "
        "ogni combinazione dei livelli categoriali. Gli altri moderatori numerici restano ai valori scritti come "
        "Colonna = valore (uno per riga) oppure alla loro media. Lascia vuoti i valori per averne cinque "
        "equidistanti fra il minimo e il massimo. Separa i valori con punto e virgola o spazi."),
    "word.difference": ("Difference", "Differenza"),
    "word.ln_ratio": ("ln(ratio)", "ln(rapporto)"),
    "word.boundary": ("Boundary at zero", "Minimo al confine (zero)"),
    "word.interior": ("Interior optimum", "Ottimo interno"),
    "word.blank": ("Blank", "Vuoto"),
}

ERRORS = {
    "columns": ("{field}: choose columns from the worksheet.", "{field}: scegli colonne del foglio."),
    "exists": ('Choose an existing column for {field}: "{name}" is not in the worksheet.',
               'Scegli una colonna esistente per {field}: "{name}" non è nel foglio.'),
    "unique": ('Worksheet column names must be unique: "{name}" appears more than once.',
               'I nomi delle colonne del foglio devono essere univoci: "{name}" compare più volte.'),
    "twice": ('{field}: "{name}" is chosen twice.', '{field}: "{name}" è scelta due volte.'),
    "choose": ("Choose a column for {field}.", "Scegli una colonna per {field}."),
    "different": ("{field}: choose a column different from {other}.", "{field}: scegli una colonna diversa da {other}."),
    "text": ("{field}: enter text.", "{field}: inserisci del testo."),
    "level": ("Confidence level (%) must be a finite number strictly between 0 and 100.",
              "Il livello di confidenza (%) deve essere un numero finito compreso fra 0 e 100, estremi esclusi."),
    "entry": ('{field}: write each entry as Column = value ("{entry}" is not).',
              '{field}: scrivi ogni voce come Colonna = valore ("{entry}" non lo è).'),
    "entry_column": ('{field}: "{name}" is not one of the moderators of the model.',
                     '{field}: "{name}" non è uno dei moderatori del modello.'),
    "entry_twice": ('{field}: "{name}" appears twice.', '{field}: "{name}" compare due volte.'),
    "not_number": ('{field}: "{part}" is not a number.', '{field}: "{part}" non è un numero.'),
    "not_finite": ('{field}: "{part}" must be a finite number.', '{field}: "{part}" deve essere un numero finito.'),
    "options": ("{field}: choose one of the listed options.", "{field}: scegli una delle opzioni elencate."),
    "flag": ("{field}: choose on or off.", "{field}: scegli attivo o disattivo."),
    "also_numeric": ('{field}: "{name}" is already a numeric moderator.',
                     '{field}: "{name}" è già un moderatore numerico.'),
    "no_moderator": ("Choose at least one moderator.", "Scegli almeno un moderatore."),
    "profile_numeric": ("{field}: choose one of the numeric moderators.",
                        "{field}: scegli uno dei moderatori numerici."),
    "profile_values": ("{field}: choose the numeric moderator that the profile values belong to.",
                       "{field}: scegli il moderatore numerico a cui appartengono i valori del profilo."),
    "profile_many": ("{field}: enter at most {limit} values; {count} were entered.",
                     "{field}: inserisci al massimo {limit} valori; ne hai inseriti {count}."),
    "fixed_profile": ('{field}: "{name}" is the profile variable and runs over the profile values.',
                      '{field}: "{name}" è la variabile del profilo e percorre i valori del profilo.'),
    "fixed_one": ('{field}: enter one number for "{name}".', '{field}: inserisci un numero per "{name}".'),
    "moderator_number": ('{field}: column "{name}", source row {row} is not a finite number ({value}).',
                         '{field}: colonna "{name}", riga di origine {row}: non è un numero finito ({value}).'),
    "rows": ("Meta-regression reads up to {limit} rows; this worksheet has {count}.",
             "La meta-regressione legge fino a {limit} righe; questo foglio ne ha {count}."),
    "ratio": ("Estimate: source row {row} must be greater than zero for a ratio ({value}).",
              "Stima: la riga di origine {row} deve essere maggiore di zero per un rapporto ({value})."),
    "se": ("Standard error: source row {row} must be greater than zero ({value}).",
           "Errore standard: la riga di origine {row} deve essere maggiore di zero ({value})."),
    "few": ("Meta-regression needs at least 2 studies with every selected cell filled; {count} found.",
            "La meta-regressione richiede almeno 2 studi con tutte le celle scelte compilate; trovati {count}."),
    "levels": ('{field}: "{name}" has {count} levels; the limit is {limit}.',
               '{field}: "{name}" ha {count} livelli; il limite è {limit}.'),
    "reference": ('{field}: the reference level "{level}" of "{name}" is not among the rows used.',
                  '{field}: il livello di riferimento "{level}" di "{name}" non è fra le righe usate.'),
    "terms": ("The model has {count} terms; the limit is {limit}.", "Il modello ha {count} termini; il limite è {limit}."),
    "unusable": ('{field}: "{name}" has no usable values.', '{field}: "{name}" non ha valori utilizzabili.'),
    "collinear": ('{field}: "{name}" is collinear with the preceding terms of the model (the term "{term}").',
                  '{field}: "{name}" è collineare con i termini che la precedono nel modello (il termine "{term}").'),
    "saturated": ("{field}: the model has {count} rows and {width} terms, so no residual degrees of freedom remain. "
                  "Remove a moderator or add studies.",
                  "{field}: il modello ha {count} righe e {width} termini, quindi non restano gradi di libertà "
                  "residui. Togli un moderatore o aggiungi studi."),
    "combinations": ("{field}: the profile would cover {count} level combinations; the limit is {limit}.",
                     "{field}: il profilo coprirebbe {count} combinazioni di livelli; il limite è {limit}."),
    "converge": ("Inference: the REML estimate of tau² did not converge.",
                 "Inferenza: la stima REML di tau² non è arrivata a convergenza."),
    "decreasing": ("Inference: the REML estimate of tau² did not converge (the criterion keeps decreasing).",
                   "Inferenza: la stima REML di tau² non è arrivata a convergenza (il criterio continua a "
                   "diminuire)."),
    "scale": ("Standard error: the values cannot be combined on a common scale.",
              "Errore standard: i valori non possono essere combinati su una scala comune."),
    "range": ("Estimate: the model result is outside the representable range.",
              "Stima: il risultato del modello è fuori dall’intervallo rappresentabile."),
    "profile_range": ("Estimate: the profile is outside the representable range.",
                      "Stima: il profilo è fuori dall’intervallo rappresentabile."),
}

# Sheet titles and column headers shown by the result view in the active language.
SHEETS = {
    "Meta-regression model": ("Meta-regression model", "Modello di meta-regressione"),
    "Meta-regression coefficients": ("Meta-regression coefficients", "Coefficienti della meta-regressione"),
    "Meta-regression studies": ("Meta-regression studies", "Studi della meta-regressione"),
    "Meta-regression omitted rows": ("Meta-regression omitted rows", "Righe omesse della meta-regressione"),
    "Meta-regression profile": ("Meta-regression profile", "Profilo della meta-regressione"),
}
HEADERS = {
    "N": ("N", "N"), "Omitted rows": ("Omitted rows", "Righe omesse"), "Rank": ("Rank", "Rango"),
    "Residual df": ("Residual df", "gdl residui"), "Scale": ("Scale", "Scala"),
    "Inference": ("Inference", "Inferenza"), "Confidence level (%)": ("Confidence level (%)", "Livello di confidenza (%)"),
    "Tau²": ("Tau²", "Tau²"), "Tau² status": ("Tau² status", "Stato di tau²"),
    "Weighted residual SS (REML weights)": ("Weighted residual SS (REML weights)",
                                            "SS residua pesata (pesi REML)"),
    "Weighted residual SS (tau² = 0)": ("Weighted residual SS (tau² = 0)", "SS residua pesata (tau² = 0)"),
    "Residual Q p (tau² = 0)": ("Residual Q p (tau² = 0)", "p della Q residua (tau² = 0)"),
    "−2 REML log-likelihood": ("−2 REML log-likelihood", "−2 log-verosimiglianza REML"),
    "−2 REML log-likelihood (tau² = 0)": ("−2 REML log-likelihood (tau² = 0)", "−2 log-verosimiglianza REML (tau² = 0)"),
    "Positive optimum tau²": ("Positive optimum tau²", "Ottimo positivo di tau²"),
    "−2 REML log-likelihood (positive optimum)": ("−2 REML log-likelihood (positive optimum)",
                                                  "−2 log-verosimiglianza REML (ottimo positivo)"),
    "Score at estimate": ("Score at estimate", "Punteggio alla stima"),
    "Brent iterations": ("Brent iterations", "Iterazioni di Brent"), "Grid points": ("Grid points", "Punti della griglia"),
    "Term": ("Term", "Termine"), "Moderator": ("Moderator", "Moderatore"), "Level": ("Level", "Livello"),
    "Reference level": ("Reference level", "Livello di riferimento"), "Estimate": ("Estimate", "Stima"),
    "SE": ("SE", "ES"), "Lower": ("Lower", "Inferiore"), "Upper": ("Upper", "Superiore"),
    "Statistic": ("Statistic", "Statistica"), "df": ("df", "gdl"), "p": ("p", "p"),
    "Study": ("Study", "Studio"), "Source row": ("Source row", "Riga di origine"),
    "Standard error": ("Standard error", "Errore standard"),
    "Effect (model scale)": ("Effect (model scale)", "Effetto (scala del modello)"),
    "Fitted (model scale)": ("Fitted (model scale)", "Previsto (scala del modello)"),
    "Residual (model scale)": ("Residual (model scale)", "Residuo (scala del modello)"),
    "Weight (%)": ("Weight (%)", "Peso (%)"), "Blank or excluded": ("Blank or excluded", "Vuote o escluse"),
    "Mean": ("Mean", "Media"),
}

PREFIX = "metareg."
ERROR_PREFIX = PREFIX + "error."
SHEET_PREFIX, HEADER_PREFIX = PREFIX + "sheet.", PREFIX + "header."

EN, IT = {}, {}
for _key, (_english, _italian) in INTERFACE.items():
    EN[PREFIX + _key], IT[PREFIX + _key] = _english, _italian
for _key, (_english, _italian) in ERRORS.items():
    EN[ERROR_PREFIX + _key], IT[ERROR_PREFIX + _key] = _english, _italian
for _key, (_english, _italian) in SHEETS.items():
    EN[SHEET_PREFIX + _key], IT[SHEET_PREFIX + _key] = _english, _italian
for _key, (_english, _italian) in HEADERS.items():
    EN[HEADER_PREFIX + _key], IT[HEADER_PREFIX + _key] = _english, _italian
