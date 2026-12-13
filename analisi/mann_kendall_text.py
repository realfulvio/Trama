"""English and Italian text of the Mann–Kendall trend: captions, notes, result words and messages.

A leaf module (it imports nothing from Trama), so the engine takes its messages from here and ``i18n`` merges the
catalogs without a cycle. The engine raises the English text; ``translate_message`` with the prefix ``mk.error.``
shows it in the active language. ``{field}`` is a canonical field name (the dialog shows its caption); every other
placeholder is a number copied literally. Recipes, sheets and columns stay English.
"""

INTERFACE = {
    "method": ("Mann–Kendall trend", "Tendenza di Mann–Kendall"),
    "menu": ("Mann–Kendall trend…", "Tendenza di Mann–Kendall…"),
    "tab.data": ("Data", "Dati"),
    "tab.test": ("Trend", "Tendenza"),
    "field.response": ("Response", "Risposta"),
    "field.time": ("Time", "Tempo"),
    "field.id": ("Row identifier (optional)", "Identificativo di riga (facoltativo)"),
    "field.method": ("p-value method", "Metodo del valore p"),
    "field.alternative": ("Alternative", "Alternativa"),
    "field.sen": ("Sen slope", "Pendenza di Sen"),
    "choice.automatic": ("Automatic", "Automatico"),
    "choice.exact": ("Exact", "Esatto"),
    "choice.normal": ("Normal", "Normale"),
    "choice.increasing": ("Increasing", "Crescente"),
    "choice.decreasing": ("Decreasing", "Decrescente"),
    "choice.two": ("Two-sided", "Bilaterale"),
    "caption.none": ("None", "Nessuno"),
    "caption.missing_column": ("{column} (missing)", "{column} (mancante)"),
    "note.data": (
        "Y is one numeric column, ordered by an optional numeric Time. With no Time column the time is the physical "
        "row number, so a gap from a missing or excluded row stays a gap. Rows are sorted by increasing time. A row "
        "with a blank, excluded, non-numeric or non-finite cell is left out and listed with its original row and the "
        "reason. Equal times on the rows that remain are refused. Nothing in the worksheet changes.",
        "Y è una colonna numerica, ordinata da un Tempo numerico facoltativo. Senza la colonna Tempo il tempo è il "
        "numero fisico della riga, così un salto per un dato mancante o escluso resta un salto. Le righe si ordinano "
        "per tempo crescente. Una riga con una cella vuota, esclusa, non numerica o non finita viene scartata ed "
        "elencata con la riga originale e il motivo. Tempi uguali fra le righe che restano vengono rifiutati. Il "
        "foglio non viene modificato."),
    "note.test": (
        "S counts concordant minus discordant pairs of Y in time order. τ-b divides S by the number of pairs that "
        "are not tied in Y. Automatic uses the exact distribution of S when there are no Y ties and n ≤ 50, and the "
        "normal approximation otherwise, and the result says which. Exact with ties or with n > 50 keeps S and τ and "
        "leaves p empty. Normal always uses the normal approximation, with no continuity correction. At least 3 "
        "complete pairs are required.",
        "S conta le coppie concordanti meno le discordanti di Y nell’ordine del tempo. τ-b divide S per il numero di "
        "coppie non pari in Y. Automatico usa la distribuzione esatta di S quando non ci sono pareggi in Y e n ≤ 50, "
        "e l’approssimazione normale negli altri casi, e il risultato dice quale. Esatto con pareggi o con n > 50 "
        "tiene S e τ e lascia p vuoto. Normale usa sempre l’approssimazione normale, senza correzione di continuità. "
        "Servono almeno 3 coppie complete."),
    "note.sen": (
        "The Sen slope is the median of (Yj − Yi) / (Xj − Xi) over the pairs i < j, in units of Time (Y per unit of "
        "X, or Y per row when Time is absent). It is computed for up to 2,000,000 slopes; beyond that the slope "
        "stays empty and the result says why, before those differences are stored. No interval is reported.",
        "La pendenza di Sen è la mediana di (Yj − Yi) / (Xj − Xi) sulle coppie i < j, in unità del Tempo (Y per "
        "unità di X, oppure Y per riga se Tempo manca). Si calcola fino a 2.000.000 di pendenze; oltre, la pendenza "
        "resta vuota e il risultato dice perché, prima di memorizzare quelle differenze. Non viene riportato un "
        "intervallo."),
    "note.dependence": (
        "A standard p value can be invalid when the series is serially dependent or seasonal. This test does not "
        "correct for autocorrelation or seasonality.",
        "Un valore p ordinario può non essere valido se la serie è autocorrelata o stagionale. Questo test non "
        "corregge l’autocorrelazione né la stagionalità."),
}

ERRORS = {
    "choice": ("{field}: choose one of the listed options.", "{field}: scegli una delle opzioni elencate."),
    "flag": ("{field} must be on or off.", "{field} deve essere attivo o disattivo."),
    "column": ("Choose a numeric column for {field}.", "Scegli una colonna numerica per {field}."),
    "exists": ('Choose an existing column for {field}: "{name}" is not in the worksheet.',
               'Scegli una colonna esistente per {field}: "{name}" non è nel foglio.'),
    "unique": ('Worksheet column names must be unique: "{name}" appears more than once.',
               'I nomi delle colonne del foglio devono essere univoci: "{name}" compare più volte.'),
    "same": ('{field}: choose a column different from Response ("{name}").',
             '{field}: scegli una colonna diversa da Risposta ("{name}").'),
    "reused": ('{field}: "{name}" is also a data column.',
               '{field}: "{name}" è anche una colonna dei dati.'),
    "pairs": ("{field}: at least 3 complete pairs are required ({count} remain).",
              "{field}: servono almeno 3 coppie complete ({count} restano)."),
    "times": ("{field}: rows {first} and {second} have the same time.",
              "{field}: le righe {first} e {second} hanno lo stesso tempo."),
    "times_many": ("{field}: rows {rows} have the same time.",
                   "{field}: le righe {rows} hanno lo stesso tempo."),
}

SHEETS = {
    "Mann–Kendall trend": ("Mann–Kendall trend", "Tendenza di Mann–Kendall"),
    "Mann–Kendall omitted rows": ("Mann–Kendall omitted rows", "Tendenza di Mann–Kendall: righe scartate"),
    "Mann–Kendall settings": ("Mann–Kendall settings", "Tendenza di Mann–Kendall: impostazioni"),
}

HEADERS = {
    "Response": ("Response", "Risposta"),
    "Time": ("Time", "Tempo"),
    "n": ("n", "n"),
    "Concordant pairs": ("Concordant pairs", "Coppie concordanti"),
    "Discordant pairs": ("Discordant pairs", "Coppie discordanti"),
    "Tied pairs": ("Tied pairs", "Coppie pari in Y"),
    "S": ("S", "S"),
    "Variance of S": ("Variance of S", "Varianza di S"),
    "Kendall tau-b": ("Kendall tau-b", "Tau-b di Kendall"),
    "Alternative": ("Alternative", "Alternativa"),
    "p increasing": ("p increasing", "p crescente"),
    "p decreasing": ("p decreasing", "p decrescente"),
    "p two-sided": ("p two-sided", "p bilaterale"),
    "p": ("p", "p"),
    "Requested p method": ("Requested p method", "Metodo p richiesto"),
    "p method": ("p method", "Metodo p"),
    "Status": ("Status", "Stato"),
    "Sen slope": ("Sen slope", "Pendenza di Sen"),
    "Sen slope unit": ("Sen slope unit", "Unità della pendenza"),
    "Omitted rows": ("Omitted rows", "Righe scartate"),
    "Source row": ("Source row", "Riga di origine"),
    "Row identifier": ("Row identifier", "Identificativo"),
    "Reason": ("Reason", "Motivo"),
    "Setting": ("Setting", "Impostazione"),
    "Value": ("Value", "Valore"),
}

WORDS = {
    "Increasing": "Crescente",
    "Decreasing": "Decrescente",
    "Two-sided": "Bilaterale",
    "Automatic": "Automatico",
    "Exact": "Esatto",
    "Normal": "Normale",
    "Row number": "Numero di riga",
    "Y per unit of X": "Y per unità di X",
    "Y per row": "Y per riga",
    "On": "Sì",
    "Off": "No",
    "missing": "vuota",
    "excluded": "esclusa",
    "not a number": "non numerica",
    "not finite": "non finita",
    "All values equal": "Valori tutti uguali",
    "Exact distribution": "Distribuzione esatta",
    "Normal approximation": "Approssimazione normale",
    "Normal approximation: tied values": "Approssimazione normale: valori pari",
    "Normal approximation: more than 50 observations": "Approssimazione normale: più di 50 osservazioni",
    "Exact p is not available with tied values": "Il p esatto non è disponibile con valori pari",
    "Exact p is not available for more than 50 observations":
        "Il p esatto non è disponibile per più di 50 osservazioni",
    "Exact p is not available with tied values or for more than 50 observations":
        "Il p esatto non è disponibile con valori pari o per più di 50 osservazioni",
    "Sen slope not computed: more than 2,000,000 pairwise slopes":
        "Pendenza di Sen non calcolata: più di 2.000.000 di pendenze a coppie",
}

SETTINGS = {
    "Response": "Risposta",
    "Time": "Tempo",
    "Row identifier": "Identificativo di riga",
    "None (source rows)": "Nessuno (righe di origine)",
    "Alternative": "Alternativa",
    "p-value method": "Metodo del valore p",
    "Sen slope": "Pendenza di Sen",
    "Cases used": "Casi usati",
    "Rows with a finite response and, when Time is chosen, a finite time. A blank, excluded, non-numeric or "
    "non-finite cell leaves the row out. With no Time column the time is the physical row number, so gaps remain. "
    "The rows that remain are ordered by increasing time. Equal times are refused.":
        "Righe con una risposta finita e, se Tempo è scelto, un tempo finito. Una cella vuota, esclusa, non numerica "
        "o non finita scarta la riga. Senza la colonna Tempo il tempo è il numero fisico della riga, così i salti "
        "restano. Le righe che restano sono ordinate per tempo crescente. I tempi uguali vengono rifiutati.",
    "n": "n",
    "Omitted rows": "Righe scartate",
    "Hypothesis": "Ipotesi",
    "H0: no monotone trend. Increasing is an upward trend, decreasing a downward trend, two-sided either. "
    "The pairs are the observations in time order.":
        "H0: nessuna tendenza monotona. Crescente è una tendenza in aumento, decrescente in diminuzione, "
        "bilaterale una delle due. Le coppie sono le osservazioni nell’ordine del tempo.",
    "S and tau-b": "S e tau-b",
    "S = C − D from an O(n log n) inversion count of Y after sorting by time (tied Y are not inversions). "
    "τ-b = S / √(N(N − T)) with N = n(n − 1) / 2 and T the number of tied Y pairs. Counts are integers. "
    "When every Y is equal, S = 0 and τ is left empty.":
        "S = C − D da un conteggio delle inversioni di Y in O(n log n) dopo l’ordinamento per tempo (i pareggi in Y "
        "non sono inversioni). τ-b = S / √(N(N − T)) con N = n(n − 1) / 2 e T il numero di coppie pari in Y. I "
        "conteggi sono interi. Quando tutti gli Y sono uguali, S = 0 e τ resta vuoto.",
    "Variance of S": "Varianza di S",
    "Var(S) = [n(n − 1)(2n + 5) − Σ t(t − 1)(2t + 5)] / 18 over the sizes of the Y tie groups. "
    "There is no time-tie term: equal times are refused.":
        "Var(S) = [n(n − 1)(2n + 5) − Σ t(t − 1)(2t + 5)] / 18 sulle dimensioni dei gruppi di pareggio di Y. "
        "Non c’è un termine per i tempi pari: i tempi uguali vengono rifiutati.",
    "p value": "Valore p",
    "Exact, when there are no Y ties and n ≤ 50: the integer distribution of inversions, inclusive tails, "
    "two-sided = min(1, 2 × the smaller tail). Otherwise the normal approximation of S with no continuity "
    "correction. Automatic chooses and the result names the method. Exact outside that region keeps S and τ and "
    "leaves p empty. When the variance is 0, p is left empty and the status says that all values are equal.":
        "Esatto, senza pareggi in Y e con n ≤ 50: la distribuzione intera delle inversioni, code inclusive, "
        "bilaterale = min(1, 2 × la coda minore). Altrimenti l’approssimazione normale di S senza correzione di "
        "continuità. Automatico sceglie e il risultato nomina il metodo. Esatto fuori da quella regione tiene S e τ "
        "e lascia p vuoto. Quando la varianza è 0, p resta vuoto e lo stato dice che i valori sono tutti uguali.",
    "Sen slope": "Pendenza di Sen",
    "Median of (Yj − Yi) / (Xj − Xi) for i < j, at most 2,000,000 slopes, checked before they are stored. "
    "No square matrix and no rounding. The unit is Y per unit of X, or Y per row when Time is absent. "
    "No confidence interval.":
        "Mediana di (Yj − Yi) / (Xj − Xi) per i < j, al massimo 2.000.000 di pendenze, controllate prima di "
        "memorizzarle. Niente matrice quadrata e niente arrotondamento. L’unità è Y per unità di X, oppure Y per "
        "riga se Tempo manca. Nessun intervallo di confidenza.",
    "Serial dependence": "Dipendenza seriale",
    "A standard p value can be invalid when the series is serially dependent or seasonal. This test does not "
    "correct for autocorrelation or seasonality, and it does not give an interval for the Sen slope.":
        "Un valore p ordinario può non essere valido se la serie è autocorrelata o stagionale. Questo test non "
        "corregge l’autocorrelazione né la stagionalità, e non dà un intervallo per la pendenza di Sen.",
    "Reference": "Riferimento",
    "Mann H. B. (1945); Kendall M. G. (1975); Sen P. K. (1968).":
        "Mann H. B. (1945); Kendall M. G. (1975); Sen P. K. (1968).",
}

PREFIX = "mk."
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
