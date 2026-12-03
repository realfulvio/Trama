"""English and Italian text of the time-dependent ROC analysis: captions, notes, result words and engine messages.

A leaf module (it imports nothing from Trama), so the engine takes its messages from here and ``i18n`` merges the
catalogs without a cycle. The engine raises the English text; ``translate_message`` with the prefix ``troc.error.``
shows it in the active language. ``{field}`` is a canonical field name (the dialog shows its caption); every other
placeholder is a worksheet value or a number copied literally. Recipes, sheets and columns stay English.
"""

INTERFACE = {
    "method": ("Time-dependent ROC", "ROC dipendente dal tempo"),
    "auc_graph": ("Time-dependent AUC graph", "AUC nel tempo"),
    "tab.data": ("Data", "Dati"),
    "tab.horizons": ("Horizons and graphs", "Orizzonti e grafici"),
    "tab.bootstrap": ("Bootstrap", "Bootstrap"),
    "field.time": ("Time", "Tempo"),
    "field.status": ("Status", "Stato"),
    "field.event": ("Event code", "Codice dell’evento"),
    "field.censor": ("Censor code", "Codice di censura"),
    "field.score": ("Score", "Punteggio"),
    "field.direction": ("Direction", "Verso"),
    "field.id": ("Subject ID", "Identificativo"),
    "field.horizons": ("Horizons", "Orizzonti"),
    "field.bootstrap": ("Bootstrap interval", "Intervallo bootstrap"),
    "field.replicates": ("Replicates", "Repliche"),
    "field.seed": ("Seed", "Seme"),
    "field.level": ("Confidence level (%)", "Livello di confidenza (%)"),
    "field.show_graph": ("ROC graph", "Grafico ROC"),
    "field.linked_auc": ("Add linked AUC graph", "Aggiungi grafico AUC collegato"),
    "direction.higher": ("Higher score, higher risk", "Punteggio più alto, rischio più alto"),
    "direction.lower": ("Lower score, higher risk", "Punteggio più basso, rischio più alto"),
    "direction.higher_word": ("Higher", "Più alto"),
    "direction.lower_word": ("Lower", "Più basso"),
    "caption.none": ("(none)", "(nessuno)"),
    "caption.missing_column": ("{column} (missing)", "{column} (mancante)"),
    "note.data": (
        "One row per subject: the observed time, the status (the event code or the censor code) and a numeric "
        "score. One type of event with right censoring. Codes are read as the column holds them (whole numbers for "
        "a numeric column, text as written). A row with a blank or excluded time, status or score is left out and "
        "listed in Data used. The subject ID only labels the rows and must not repeat.",
        "Una riga per soggetto: il tempo osservato, lo stato (il codice dell’evento o quello di censura) e un "
        "punteggio numerico. Un solo tipo di evento con censura a destra. I codici si leggono come li contiene la "
        "colonna (interi per una colonna numerica, testo così com’è scritto). Una riga con tempo, stato o "
        "punteggio vuoto o escluso viene omessa ed elencata in Dati usati. L’identificativo serve solo a "
        "riconoscere le righe e non deve ripetersi."),
    "note.direction": (
        "Choose which end of the score points to the event. A cutoff c classifies as positive every score at "
        "least as risky as c, ties included.",
        "Scegli quale estremo del punteggio indica l’evento. Una soglia c classifica come positivi tutti i "
        "punteggi rischiosi almeno quanto c, pareggi compresi."),
    "note.horizons": (
        "Cumulative/dynamic ROC at each horizon t (Blanche et al. 2013): cases have the event at a time T ≤ t, "
        "controls are still under observation after t (T > t). A subject censored at or before t belongs to "
        "neither group at t, but its censoring enters the weights. Cases weigh 1/G(T−) and controls 1/G(t), with "
        "G the Kaplan–Meier estimate of the censoring distribution on the whole cohort (IPCW). This assumes that "
        "censoring is independent of the event time and of the score. Separate the horizons with a semicolon, "
        "in the units of the time column, for example 1; 3,5; 5.",
        "ROC cumulativa/dinamica a ogni orizzonte t (Blanche et al. 2013): i casi hanno l’evento a un tempo "
        "T ≤ t, i controlli sono ancora osservati dopo t (T > t). Un soggetto censurato entro t non appartiene a "
        "nessuno dei due gruppi a t, ma la sua censura entra nei pesi. I casi pesano 1/G(T−) e i controlli 1/G(t), "
        "con G la stima di Kaplan–Meier della distribuzione di censura sull’intera coorte (IPCW). Si assume che "
        "la censura sia indipendente dal tempo dell’evento e dal punteggio. Separa gli orizzonti con un punto e "
        "virgola, nelle unità della colonna del tempo, per esempio 1; 3,5; 5."),
    "note.graphs": (
        "The ROC graph draws one curve for each horizon with an AUC, with the diagonal. The linked AUC graph "
        "reads the AUC summary only: changing its format never repeats the calculation, and the line is broken "
        "where the AUC cannot be estimated.",
        "Il grafico ROC disegna una curva per ogni orizzonte con AUC, insieme alla diagonale. Il grafico AUC "
        "collegato legge solo il riepilogo AUC: cambiarne il formato non ripete il calcolo, e la linea si "
        "interrompe dove l’AUC non è stimabile."),
    "note.bootstrap": (
        "Percentile bootstrap of the AUC, off by default. Each replicate resamples whole subjects of the cohort "
        "with replacement, the same sample for every horizon, and estimates G and the AUC again. A replicate "
        "without cases or controls at a horizon is discarded for that horizon only. Limits are shown only when at "
        "least 90% of the requested replicates are valid. The intervals are pointwise, one horizon at a time, not "
        "simultaneous bands. The seed is saved with the analysis, so the same data give the same intervals.",
        "Bootstrap percentile dell’AUC, spento per impostazione predefinita. Ogni replica ricampiona con "
        "reinserimento soggetti interi della coorte, lo stesso campione per ogni orizzonte, e stima di nuovo G e "
        "l’AUC. Una replica senza casi o controlli a un orizzonte si scarta solo per quell’orizzonte. I limiti "
        "compaiono solo se è valido almeno il 90% delle repliche richieste. Gli intervalli sono puntuali, un "
        "orizzonte alla volta, non bande simultanee. Il seme si salva con l’analisi, quindi gli stessi dati danno "
        "gli stessi intervalli."),
    "graph.title": ("Time-dependent ROC", "ROC dipendente dal tempo"),
    "graph.x": ("False positive rate (1 − specificity)", "Tasso di falsi positivi (1 − specificità)"),
    "graph.y": ("True positive rate (sensitivity)", "Tasso di veri positivi (sensibilità)"),
    "graph.curve": ("t = {time}", "t = {time}"),
    "graph.chance": ("Chance", "Casuale"),
    "graph.auc_title": ("AUC over time", "AUC nel tempo"),
    "graph.auc_y": ("AUC(t)", "AUC(t)"),
    "graph.auc_band": ("{level}% pointwise interval", "Intervallo puntuale al {level}%"),
    "graph.missing": ("The AUC summary of the time-dependent ROC is missing or incomplete.",
                      "Il riepilogo AUC della ROC dipendente dal tempo manca o è incompleto."),
    "word.ok": ("OK", "OK"),
    "word.yes": ("Yes", "Sì"),
    "word.no": ("No", "No"),
    "word.event": ("Event", "Evento"),
    "word.censored": ("Censored", "Censura"),
}

ERRORS = {
    "rows_many": ("Time-dependent ROC reads up to {limit} rows; this worksheet has {count}.",
                  "La ROC dipendente dal tempo legge fino a {limit} righe; questo foglio ne ha {count}."),
    "event_code": ("Event code: enter the code of the event.", "Codice dell’evento: inserisci il codice dell’evento."),
    "censor_code": ("Censor code: enter the code of censoring.",
                    "Codice di censura: inserisci il codice della censura."),
    "score_column": ("Score: choose a numeric column of the worksheet.",
                     "Punteggio: scegli una colonna numerica del foglio."),
    "score_role": ('Score: "{name}" is already the time or the status column.',
                   'Punteggio: "{name}" è già la colonna del tempo o dello stato.'),
    "id_role": ('Subject ID: "{name}" is already the time, the status or the score column.',
                'Identificativo: "{name}" è già la colonna del tempo, dello stato o del punteggio.'),
    "id_missing": ('Subject ID: "{name}" is not in the worksheet.', 'Identificativo: "{name}" non è nel foglio.'),
    "id_repeat": ('Subject ID: {value} appears in source rows {first} and {second}. One row is one subject.',
                  'Identificativo: {value} compare nelle righe di origine {first} e {second}. Una riga è un '
                  'soggetto.'),
    "score_text": ('Score "{name}" holds text ({value}, source row {row}): the score must be numeric.',
                   'Il punteggio "{name}" contiene testo ({value}, riga di origine {row}): il punteggio deve essere '
                   'numerico.'),
    "score_finite": ('Score "{name}" must hold finite numbers (source row {row}).',
                     'Il punteggio "{name}" deve contenere numeri finiti (riga di origine {row}).'),
    "direction": ("Direction: choose Higher or Lower.", "Verso: scegli Più alto o Più basso."),
    "horizons_none": ("Horizons: enter at least one horizon.", "Orizzonti: inserisci almeno un orizzonte."),
    "horizons_many": ("Horizons: enter at most {limit} horizons; there are {count}.",
                      "Orizzonti: inserisci al massimo {limit} orizzonti; ce ne sono {count}."),
    "horizon_value": ("Horizons: value {position} ({value}) must be a finite number of 0 or more.",
                      "Orizzonti: il valore {position} ({value}) deve essere un numero finito maggiore o uguale a 0."),
    "horizon_repeat": ("Horizons: {value} is entered twice. Enter distinct horizons.",
                       "Orizzonti: {value} è inserito due volte. Inserisci orizzonti distinti."),
    "flag": ("{field} must be on or off.", "{field} deve essere attivo o disattivo."),
    "replicates": ("Replicates must be a whole number from {low} to {high}.",
                   "Le repliche devono essere un numero intero da {low} a {high}."),
    "seed": ("Seed must be a whole number from 0 to {high}.",
             "Il seme deve essere un numero intero da 0 a {high}."),
    "level": ("Confidence level (%) must be a number greater than 0 and less than 100.",
              "Il livello di confidenza (%) deve essere un numero maggiore di 0 e minore di 100."),
    "budget": ("Bootstrap: {replicates} replicates × {rows} subjects × {horizons} horizons is a load of {work}, above "
               "the limit of {limit}. Use fewer replicates or fewer horizons.",
               "Bootstrap: {replicates} repliche × {rows} soggetti × {horizons} orizzonti fanno un carico di {work}, "
               "oltre il limite di {limit}. Usa meno repliche o meno orizzonti."),
    "no_rows": ("No complete rows: every row misses the time, the status or the score.",
                "Nessuna riga completa: ogni riga manca del tempo, dello stato o del punteggio."),
}

SHEETS = {
    "AUC summary": ("AUC summary", "Riepilogo AUC"),
    "ROC coordinates": ("ROC coordinates", "Coordinate ROC"),
    "Data used": ("Data used", "Dati usati"),
    "Time-dependent ROC settings": ("Time-dependent ROC settings", "Impostazioni della ROC dipendente dal tempo"),
}

HEADERS = {
    "Time": ("Time", "Tempo"), "N": ("N", "N"), "Cases": ("Cases", "Casi"), "Controls": ("Controls", "Controlli"),
    "Censored by time": ("Censored by time", "Censurati entro il tempo"), "G(t)": ("G(t)", "G(t)"),
    "Case weight sum": ("Case weight sum", "Somma dei pesi dei casi"),
    "Control weight sum": ("Control weight sum", "Somma dei pesi dei controlli"),
    "AUC": ("AUC", "AUC"), "Status": ("Status", "Esito"),
    "Valid replicates": ("Valid replicates", "Repliche valide"),
    "AUC CI lower": ("AUC CI lower", "AUC IC inferiore"), "AUC CI upper": ("AUC CI upper", "AUC IC superiore"),
    "Interval": ("Interval", "Intervallo"),
    "Cutoff": ("Cutoff", "Soglia"), "FPR": ("FPR", "FPR"), "TPR": ("TPR", "TPR"),
    "Source row": ("Source row", "Riga di origine"), "Subject ID": ("Subject ID", "Identificativo"),
    "Status code": ("Status code", "Codice di stato"),
    "Event or censoring": ("Event or censoring", "Evento o censura"), "Score": ("Score", "Punteggio"), "Used": ("Used", "Usata"),
    "Reason": ("Reason", "Motivo"), "Setting": ("Setting", "Impostazione"), "Value": ("Value", "Valore"),
}

# Fixed words and sentences in the cells (the engine writes the English).
WORDS = {
    "OK": "OK", "Yes": "Sì", "No": "No", "Event": "Evento", "Censored": "Censura",
    "No cases by this time": "Nessun caso entro questo tempo",
    "No controls after this time": "Nessun controllo dopo questo tempo",
    "No cases and no controls": "Né casi né controlli",
    "Censoring weight not computable": "Peso di censura non calcolabile",
    "Fewer than 90% valid replicates": "Meno del 90% di repliche valide",
    "Not requested": "Non richiesto",
    "AUC not estimable": "AUC non stimabile",
    "Blank or excluded time": "Tempo vuoto o escluso",
    "Blank or excluded status": "Stato vuoto o escluso",
    "Blank or excluded score": "Punteggio vuoto o escluso",
    "Higher score, higher risk": "Punteggio più alto, rischio più alto",
    "Lower score, higher risk": "Punteggio più basso, rischio più alto",
}

SETTINGS = {
    "Time column": "Colonna del tempo", "Status column": "Colonna dello stato", "Event code": "Codice dell’evento",
    "Censor code": "Codice di censura", "Score column": "Colonna del punteggio", "Direction": "Verso",
    "Subject ID column": "Colonna dell’identificativo", "None": "Nessuna", "Horizons": "Orizzonti",
    "Rows in the worksheet": "Righe del foglio", "Subjects used": "Soggetti usati",
    "Rows omitted (incomplete)": "Righe omesse (incomplete)", "Events": "Eventi", "Censored": "Censure",
    "Last observed time": "Ultimo tempo osservato",
    "Definition": "Definizione",
    "Cumulative/dynamic ROC (Blanche et al. 2013): at horizon t the cases have the event at T ≤ t and the controls "
    "have T > t. A subject censored at or before t is in neither group.":
        "ROC cumulativa/dinamica (Blanche et al. 2013): all’orizzonte t i casi hanno l’evento a T ≤ t e i "
        "controlli hanno T > t. Un soggetto censurato entro t non è in nessuno dei due gruppi.",
    "Weights": "Pesi",
    "Marginal IPCW: cases 1/G(T−), controls 1/G(t). G is the Kaplan–Meier estimate of the censoring distribution on "
    "the whole cohort, with event and censoring swapped; at time u every subject with T ≥ u is at risk, so an event "
    "and a censoring at the same time share the risk set just before it.":
        "IPCW marginale: casi 1/G(T−), controlli 1/G(t). G è la stima di Kaplan–Meier della distribuzione di censura "
        "sull’intera coorte, con evento e censura scambiati; al tempo u è a rischio ogni soggetto con T ≥ u, quindi "
        "un evento e una censura allo stesso tempo condividono l’insieme a rischio immediatamente precedente.",
    "Assumption": "Ipotesi",
    "Censoring independent of the event time and of the score (marginally independent censoring).":
        "Censura indipendente dal tempo dell’evento e dal punteggio (censura marginalmente indipendente).",
    "AUC": "AUC",
    "Trapezoidal area under the weighted ROC curve, equal to the weighted proportion of case–control pairs where the "
    "case is riskier, with half a point for tied scores.":
        "Area trapezoidale sotto la curva ROC pesata, uguale alla proporzione pesata di coppie caso–controllo in cui "
        "il caso è più rischioso, con mezzo punto per i punteggi pari.",
    "Cutoffs": "Soglie",
    "Scores in the chosen direction, ties grouped. A cutoff classifies as positive every score at least as risky, "
    "ties included. The first point (0, 0) has no cutoff. Scores of subjects that are neither cases nor controls at "
    "a horizon are not listed for it.":
        "Punteggi nel verso scelto, pareggi raggruppati. Una soglia classifica come positivi tutti i punteggi "
        "rischiosi almeno quanto essa, pareggi compresi. Il primo punto (0, 0) non ha soglia. I punteggi dei "
        "soggetti che a un orizzonte non sono né casi né controlli non sono elencati per quell’orizzonte.",
    "Bootstrap": "Bootstrap", "Off": "Spento",
    "Replicates": "Repliche", "Seed": "Seme", "Confidence level (%)": "Livello di confidenza (%)",
    "Random numbers": "Numeri casuali",
    "Intervals": "Intervalli",
    "Percentile bootstrap, pointwise at each horizon (not simultaneous). Whole subjects of the cohort are resampled, "
    "the same sample for every horizon; G and the AUC are estimated again. A replicate without cases or controls at "
    "a horizon is discarded for that horizon. Limits are shown when at least 90% of the requested replicates are "
    "valid.":
        "Bootstrap percentile, puntuale a ogni orizzonte (non simultaneo). Si ricampionano soggetti interi della "
        "coorte, lo stesso campione per ogni orizzonte; G e l’AUC si stimano di nuovo. Una replica senza casi o "
        "controlli a un orizzonte si scarta per quell’orizzonte. I limiti compaiono quando è valido almeno il 90% "
        "delle repliche richieste.",
    "Quantiles": "Quantili",
    'Linear interpolation (numpy.quantile, method="linear")':
        'Interpolazione lineare (numpy.quantile, method="linear")',
    "Not included": "Non incluso",
    "Competing events, left truncation, censoring that depends on covariates (conditional IPCW), simultaneous "
    "confidence bands, comparison of two scores.":
        "Eventi competitivi, troncamento a sinistra, censura dipendente da covariate (IPCW condizionale), bande di "
        "confidenza simultanee, confronto fra due punteggi.",
}

PREFIX = "troc."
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
