"""English and Italian text of Fine–Gray regression: captions, notes, result words and every engine message.

A leaf module (it imports nothing from Trama), so the engine takes its messages from here and ``i18n`` merges the
catalogs without a cycle. The engine raises the English text; ``translate_message`` with the prefix ``fg.error.``
shows it in the active language. ``{field}`` is a canonical field name (the dialog shows its caption); every other
placeholder is a worksheet value or a number copied literally. Recipes, sheets and columns stay English.
"""

INTERFACE = {
    "method": ("Fine–Gray regression", "Regressione di Fine–Gray"),
    "tab.data": ("Data", "Dati"),
    "tab.model": ("Model", "Modello"),
    "tab.prediction": ("Prediction and graph", "Previsione e grafico"),
    "field.time": ("Time", "Tempo"),
    "field.status": ("Status", "Stato"),
    "field.censor": ("Censor code", "Codice di censura"),
    "field.events": ("Event codes", "Codici degli eventi"),
    "field.cause": ("Cause of interest", "Causa d’interesse"),
    "field.predictors": ("Predictors", "Predittori"),
    "field.categorical": ("Categorical predictors", "Predittori categorici"),
    "field.base_levels": ("Reference levels", "Livelli di riferimento"),
    "field.level_order": ("Level order", "Ordine dei livelli"),
    "field.level": ("Confidence level (%)", "Livello di confidenza (%)"),
    "field.profiles": ("Profiles", "Profili"),
    "field.times": ("Times", "Tempi"),
    "field.show_graph": ("Show graph", "Mostra grafico"),
    "caption.categorical": ("Categorical", "Categorico"),
    "caption.missing_column": ("{column} (missing)", "{column} (mancante)"),
    "caption.missing_level": ("{level} (missing)", "{level} (mancante)"),
    "header.predictor": ("Predictor", "Predittore"),
    "header.column": ("Column", "Colonna"),
    "header.reference": ("Reference level", "Livello di riferimento"),
    "header.levels": ("Levels in order", "Livelli in ordine"),
    "note.data": (
        "One row per subject. Status holds the censor code or one of the event codes: the cause of interest is "
        "modelled, every other event code is a competing event. Codes are read as the column holds them (whole "
        "numbers for a numeric column, text as written). A row with a blank or excluded time, status or predictor "
        "is left out and counted.",
        "Una riga per soggetto. Lo stato contiene il codice di censura o uno dei codici degli eventi: si modella "
        "la causa d’interesse, ogni altro codice di evento è un evento competitivo. I codici si leggono come li "
        "contiene la colonna (interi per una colonna numerica, testo così com’è scritto). Una riga con tempo, "
        "stato o predittore vuoto o escluso viene omessa e contata."),
    "note.codes": ("Separate the codes with a semicolon, for example 1; 2 or relapse; other.",
                   "Separa i codici con un punto e virgola, per esempio 1; 2 oppure ricaduta; altra."),
    "note.predictors": (
        "Tick the predictors. A text column is always categorical; tick Categorical to code a numeric column by "
        "its levels.",
        "Spunta i predittori. Una colonna di testo è sempre categorica; spunta Categorico per codificare una "
        "colonna numerica per livelli."),
    "note.model": (
        "The coefficients describe the subdistribution hazard of the cause of interest (Fine and Gray 1999): "
        "exp(coefficient) is a subdistribution hazard ratio (sHR). It is not a cause-specific hazard ratio and "
        "does not compare the rate of the cause among subjects still free of every event.",
        "I coefficienti descrivono l’hazard di sottodistribuzione della causa d’interesse (Fine e Gray 1999): "
        "exp(coefficiente) è un hazard ratio di sottodistribuzione (sHR). Non è un hazard ratio causa-specifico "
        "e non confronta il tasso della causa tra i soggetti ancora liberi da ogni evento."),
    "note.levels": ("The reference level of each categorical predictor; the other levels follow in the order shown.",
                    "Il livello di riferimento di ogni predittore categorico; gli altri livelli seguono nell’ordine "
                    "mostrato."),
    "note.levels_none": ("No categorical predictor is ticked.", "Nessun predittore categorico spuntato."),
    "note.prediction": (
        "Each profile gives the predicted cumulative incidence 1 − exp(−H₀(t)·exp(x′β)) of the cause of interest. "
        "A blank numeric value is 0 and a blank category is the reference level, as in the baseline. Without "
        "profiles, the baseline profile is used. A time after the last observed time is marked Beyond follow-up.",
        "Ogni profilo dà l’incidenza cumulativa prevista 1 − exp(−H₀(t)·exp(x′β)) della causa d’interesse. Un "
        "valore numerico vuoto vale 0 e una categoria vuota è il livello di riferimento, come nella baseline. "
        "Senza profili si usa il profilo di base. Un tempo oltre l’ultimo tempo osservato è segnato Oltre il "
        "follow-up."),
    "note.times": ("Separate the times with a semicolon, for example 3; 8; 14.",
                   "Separa i tempi con un punto e virgola, per esempio 3; 8; 14."),
    "graph.title": ("Predicted cumulative incidence · cause {cause}",
                    "Incidenza cumulativa prevista · causa {cause}"),
    "graph.y": ("Cumulative incidence", "Incidenza cumulativa"),
    "word.ok": ("OK", "OK"),
    "word.beyond": ("Beyond follow-up", "Oltre il follow-up"),
    "word.after_events": ("After the last event of interest", "Dopo l’ultimo evento d’interesse"),
    "word.baseline": ("Baseline", "Base"),
}

ERRORS = {
    "rows_many": ("Fine–Gray regression reads up to {limit} rows; this worksheet has {count}.",
                  "La regressione di Fine–Gray legge fino a {limit} righe; questo foglio ne ha {count}."),
    "events_list": ("Event codes: enter 1 to {limit} codes separated by semicolons.",
                    "Codici degli eventi: inserisci da 1 a {limit} codici separati da punto e virgola."),
    "cause_missing": ("Cause of interest: choose one of the event codes.",
                      "Causa d’interesse: scegli uno dei codici degli eventi."),
    "predictors_none": ("Predictors: tick at least one predictor.", "Predittori: spunta almeno un predittore."),
    "predictors_many": ("Predictors: tick at most {limit} predictors; {count} are ticked.",
                        "Predittori: spunta al massimo {limit} predittori; ne sono spuntati {count}."),
    "predictor_role": ('Predictors: "{name}" is already the time or the status column.',
                       'Predittori: "{name}" è già la colonna del tempo o dello stato.'),
    "predictor_missing": ('Predictors: "{name}" is not in the worksheet.',
                          'Predittori: "{name}" non è nel foglio.'),
    "predictor_repeat": ('Predictors: "{name}" is ticked twice.', 'Predittori: "{name}" è spuntato due volte.'),
    "numeric_text": ('Predictor "{name}" holds text ({value}, source row {row}); mark it as categorical.',
                     'Il predittore "{name}" contiene testo ({value}, riga di origine {row}); segnalo come '
                     'categorico.'),
    "numeric_finite": ('Predictor "{name}" must hold finite numbers (source row {row}).',
                       'Il predittore "{name}" deve contenere numeri finiti (riga di origine {row}).'),
    "levels_few": ('Categorical predictor "{name}" has a single level ({level}) in the rows used: it cannot be '
                   'estimated.',
                   'Il predittore categorico "{name}" ha un solo livello ({level}) nelle righe usate: non è '
                   'stimabile.'),
    "levels_many": ('Categorical predictor "{name}" has {count} levels; at most {limit} are allowed.',
                    'Il predittore categorico "{name}" ha {count} livelli; ne sono ammessi al massimo {limit}.'),
    "levels_label": ('Categorical predictor "{name}": two levels are written {level}. Rename one of them.',
                     'Predittore categorico "{name}": due livelli si scrivono {level}. Rinominane uno.'),
    "reference_missing": ('Reference levels: {level} is not a level of "{name}" in the rows used.',
                          'Livelli di riferimento: {level} non è un livello di "{name}" nelle righe usate.'),
    "terms_many": ("The model has {count} coefficients; at most {limit} are allowed.",
                   "Il modello ha {count} coefficienti; ne sono ammessi al massimo {limit}."),
    "level": ("Confidence level (%) must be a number greater than 0 and less than 100.",
              "Il livello di confidenza (%) deve essere un numero maggiore di 0 e minore di 100."),
    "times_list": ("Times: enter at most {limit} times separated by semicolons.",
                   "Tempi: inserisci al massimo {limit} tempi separati da punto e virgola."),
    "time_value": ("Times: value {position} ({value}) must be a finite number of 0 or more.",
                   "Tempi: il valore {position} ({value}) deve essere un numero finito maggiore o uguale a 0."),
    "profiles_many": ("Profiles: enter at most {limit} profiles.", "Profili: inserisci al massimo {limit} profili."),
    "profile_label": ("Profiles: profile {position} needs a name.", "Profili: il profilo {position} deve avere un nome."),
    "profile_repeat": ('Profiles: the name "{name}" is used twice.', 'Profili: il nome "{name}" è usato due volte.'),
    "profile_number": ('Profiles: the value of "{name}" in profile "{profile}" must be a finite number.',
                       'Profili: il valore di "{name}" nel profilo "{profile}" deve essere un numero finito.'),
    "profile_level": ('Profiles: {level} is not a level of "{name}" (profile "{profile}").',
                      'Profili: {level} non è un livello di "{name}" (profilo "{profile}").'),
    "graph_flag": ("Show graph must be on or off.", "Mostra grafico deve essere attivo o disattivo."),
    "no_cause": ("No subject in the rows used has the cause of interest {cause}: the model cannot be estimated.",
                 "Nessun soggetto nelle righe usate ha la causa d’interesse {cause}: il modello non è stimabile."),
    "few_rows": ("The model needs more subjects than coefficients; {count} subjects for {terms} coefficients.",
                 "Il modello richiede più soggetti che coefficienti; {count} soggetti per {terms} coefficienti."),
    "constant": ('The term "{term}" is constant in the rows used: it cannot be estimated.',
                 'Il termine "{term}" è costante nelle righe usate: non è stimabile.'),
    "collinear": ('The term "{term}" is a linear combination of the terms before it (for example a duplicated '
                  'predictor): remove one of them.',
                  'Il termine "{term}" è combinazione lineare dei termini precedenti (per esempio un predittore '
                  'duplicato): togline uno.'),
    "separation": ('The estimate of "{term}" diverges (separation or monotone likelihood): the model cannot be '
                   'estimated. Check that term against the cause of interest.',
                   'La stima di "{term}" diverge (separazione o verosimiglianza monotona): il modello non è '
                   'stimabile. Controlla quel termine rispetto alla causa d’interesse.'),
    "convergence": ("The fit did not converge in {limit} Newton–Raphson iterations.",
                    "La stima non è arrivata a convergenza in {limit} iterazioni di Newton–Raphson."),
    "singular": ("The information matrix is singular: the coefficients are not identified by these data.",
                 "La matrice d’informazione è singolare: i coefficienti non sono identificati da questi dati."),
    "overflow": ('Profile "{profile}": the linear predictor is too large to give a finite incidence.',
                 'Profilo "{profile}": il predittore lineare è troppo grande per dare un’incidenza finita.'),
}

SHEETS = {
    "Fine–Gray coefficients": ("Fine–Gray coefficients", "Fine–Gray: coefficienti"),
    "Fine–Gray model": ("Fine–Gray model", "Fine–Gray: modello"),
    "Fine–Gray reference levels": ("Fine–Gray reference levels", "Fine–Gray: livelli di riferimento"),
    "Fine–Gray baseline": ("Fine–Gray baseline", "Fine–Gray: base"),
    "Fine–Gray profiles": ("Fine–Gray profiles", "Fine–Gray: profili"),
    "Fine–Gray predicted incidence": ("Fine–Gray predicted incidence", "Fine–Gray: incidenza prevista"),
    "Fine–Gray settings": ("Fine–Gray settings", "Fine–Gray: impostazioni"),
}

HEADERS = {
    "Term": ("Term", "Termine"), "Coefficient": ("Coefficient", "Coefficiente"),
    "Robust SE": ("Robust SE", "ES robusto"), "z": ("z", "z"), "p": ("p", "p"), "sHR": ("sHR", "sHR"),
    "sHR CI lower": ("sHR CI lower", "sHR IC inferiore"), "sHR CI upper": ("sHR CI upper", "sHR IC superiore"),
    "Measure": ("Measure", "Misura"), "Value": ("Value", "Valore"), "Predictor": ("Predictor", "Predittore"),
    "Reference level": ("Reference level", "Livello di riferimento"), "Levels": ("Levels", "Livelli"),
    "Time": ("Time", "Tempo"), "Events of interest": ("Events of interest", "Eventi d’interesse"),
    "Weighted at risk": ("Weighted at risk", "A rischio pesati"),
    "Baseline cumulative subdistribution hazard": ("Baseline cumulative subdistribution hazard",
                                                   "Hazard cumulativo di sottodistribuzione di base"),
    "Baseline cumulative incidence": ("Baseline cumulative incidence", "Incidenza cumulativa di base"),
    "Profile": ("Profile", "Profilo"), "Linear predictor": ("Linear predictor", "Predittore lineare"),
    "Relative sHR": ("sHR vs baseline", "sHR rispetto alla base"),
    "Cumulative incidence": ("Cumulative incidence", "Incidenza cumulativa"), "Status": ("Status", "Stato"),
    "Setting": ("Setting", "Impostazione"),
}

# Names of the model measures and the settings, and their fixed sentences (the engine writes the English).
SETTINGS = {
    "Subjects used": "Soggetti usati", "Rows omitted (incomplete)": "Righe omesse (incomplete)",
    "Events of interest": "Eventi d’interesse", "Competing events": "Eventi competitivi", "Censored": "Censurati",
    "Distinct times with an event of interest": "Tempi distinti con un evento d’interesse",
    "Last observed time": "Ultimo tempo osservato", "Last time with an event of interest":
        "Ultimo tempo con un evento d’interesse",
    "Log pseudo-likelihood": "Log pseudo-verosimiglianza", "Iterations": "Iterazioni",
    "Robust Wald chi-square": "Chi quadrato di Wald robusto", "Wald df": "Gradi di libertà di Wald",
    "Wald p": "p di Wald",
    "Time column": "Colonna del tempo", "Status column": "Colonna dello stato", "Censor code": "Codice di censura",
    "Event codes": "Codici degli eventi", "Cause of interest": "Causa d’interesse",
    "Competing codes": "Codici competitivi", "Predictors": "Predittori",
    "Categorical predictors": "Predittori categorici", "None": "Nessuno",
    "Confidence level (%)": "Livello di confidenza (%)", "Model": "Modello",
    "Proportional subdistribution hazards (Fine and Gray 1999), no intercept. exp(coefficient) is a "
    "subdistribution hazard ratio, not a cause-specific hazard ratio.":
        "Hazard di sottodistribuzione proporzionali (Fine e Gray 1999), senza intercetta. exp(coefficiente) è un "
        "hazard ratio di sottodistribuzione, non un hazard ratio causa-specifico.",
    "Estimation": "Stima",
    "Weighted partial likelihood of R survival::finegray + coxph: a subject with a competing event stays in the "
    "risk set after its event with weight G(t−)/G(T−), G the Kaplan–Meier estimate of the censoring distribution "
    "for all subjects together, a censoring tied with an event counted just after it. Newton–Raphson.":
        "Verosimiglianza parziale pesata di R survival::finegray + coxph: un soggetto con un evento competitivo "
        "resta nell’insieme a rischio dopo il suo evento con peso G(t−)/G(T−), con G la stima di Kaplan–Meier "
        "della distribuzione di censura per tutti i soggetti insieme, e una censura in parità con un evento "
        "contata subito dopo. Newton–Raphson.",
    "Ties": "Pareggi", "Breslow": "Breslow",
    "Variance": "Varianza",
    "Robust sandwich I⁻¹(Σᵢ UᵢUᵢ′)I⁻¹ with the weighted score residuals summed over each subject (coxph cluster = "
    "subject, weights included). The censoring weights are treated as known, as in coxph.":
        "Sandwich robusto I⁻¹(Σᵢ UᵢUᵢ′)I⁻¹ con i residui score pesati sommati per soggetto (coxph cluster = "
        "soggetto, pesi inclusi). I pesi di censura sono trattati come noti, come in coxph.",
    "Intervals": "Intervalli",
    "Wald on the coefficient, exponentiated for the sHR; two-sided p from the normal distribution.":
        "Wald sul coefficiente, esponenziato per lo sHR; p bilaterale dalla distribuzione normale.",
    "Baseline": "Base",
    "Breslow cumulative subdistribution hazard at the baseline profile (numeric predictors 0, categorical "
    "predictors at their reference level).":
        "Hazard cumulativo di sottodistribuzione di Breslow al profilo di base (predittori numerici a 0, "
        "categorici al livello di riferimento).",
    "Prediction": "Previsione",
    "1 − exp(−H₀(t)·exp(x′β)), a right-continuous step function in [0, 1]. Times after the last observed time "
    "are left blank and marked Beyond follow-up.":
        "1 − exp(−H₀(t)·exp(x′β)), una funzione a gradini continua a destra in [0, 1]. I tempi oltre l’ultimo "
        "tempo osservato restano vuoti e sono segnati Oltre il follow-up.",
    "Not included": "Non incluso",
    "Time-varying covariates, delayed entry, clustered or weighted subjects, censoring that depends on covariates "
    "or strata, confidence bands of the predicted incidence.":
        "Covariate dipendenti dal tempo, entrata ritardata, soggetti raggruppati o pesati, censura dipendente da "
        "covariate o strati, bande di confidenza dell’incidenza prevista.",
}

PREFIX = "fg."
ERROR_PREFIX = PREFIX + "error."
SHEET_PREFIX, HEADER_PREFIX = PREFIX + "sheet.", PREFIX + "header."
MESSAGES = {key: english for key, (english, _) in ERRORS.items()}

EN, IT = {}, {}
for _key, (_english, _italian) in INTERFACE.items():
    EN[PREFIX + _key], IT[PREFIX + _key] = _english, _italian
for _key, (_english, _italian) in ERRORS.items():
    EN[ERROR_PREFIX + _key], IT[ERROR_PREFIX + _key] = _english, _italian
for _key, (_english, _italian) in SHEETS.items():
    EN[SHEET_PREFIX + _key], IT[SHEET_PREFIX + _key] = _english, _italian
for _key, (_english, _italian) in HEADERS.items():
    EN[HEADER_PREFIX + _key], IT[HEADER_PREFIX + _key] = _english, _italian
