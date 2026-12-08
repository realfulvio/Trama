"""English and Italian text of the exact sign test: captions, notes, result words, settings and messages.

A leaf module (it imports nothing from Trama), so the engine takes its messages from here and ``i18n`` merges the
catalogs without a cycle. The engine raises the English text; ``translate_message`` with the prefix ``sign.error.``
shows it in the active language. ``{field}`` is a canonical field name (the dialog shows its caption); every other
placeholder is a worksheet value or a number copied literally. Recipes, sheets and columns stay English.
"""

INTERFACE = {
    "method": ("Exact sign test", "Test esatto dei segni"),
    "menu": ("Exact sign test…", "Test esatto dei segni…"),
    "tab.data": ("Data", "Dati"),
    "tab.test": ("Test and interval", "Test e intervallo"),
    "field.design": ("Data layout", "Struttura dei dati"),
    "field.values": ("Values", "Valori"),
    "field.first": ("First", "Prima"),
    "field.second": ("Second", "Seconda"),
    "field.id": ("Row identifier (optional)", "Identificativo di riga (facoltativo)"),
    "field.threshold": ("Threshold δ", "Soglia δ"),
    "field.alternative": ("Alternative", "Alternativa"),
    "field.level": ("Interval level (%)", "Livello dell’intervallo (%)"),
    "field.detail": ("Row detail table", "Tabella di dettaglio delle righe"),
    "name.detail": ("Row detail", "Dettaglio delle righe"),  # the recipe field, named in messages
    "choice.one": ("One sample", "Un campione"),
    "choice.paired": ("Paired columns (Second − First)", "Colonne appaiate (Seconda − Prima)"),
    "choice.two": ("Two-sided: Pr(Z > δ) ≠ 1/2", "Bilaterale: Pr(Z > δ) ≠ 1/2"),
    "choice.greater": ("Greater: Pr(Z > δ) > 1/2", "Maggiore: Pr(Z > δ) > 1/2"),
    "choice.less": ("Less: Pr(Z > δ) < 1/2", "Minore: Pr(Z > δ) < 1/2"),
    "caption.none": ("None", "Nessuno"),
    "caption.missing_column": ("{column} (missing)", "{column} (mancante)"),
    "note.data": (
        "Z is the value of the chosen column, or Second − First on the same row. A row with a blank, excluded, "
        "non-numeric or non-finite cell (in either column of a pair) is left out and counted with its reason; values "
        "are never paired across rows. Nothing in the worksheet changes.",
        "Z è il valore della colonna scelta, oppure Seconda − Prima sulla stessa riga. Una riga con una cella vuota, "
        "esclusa, non numerica o non finita (in una delle due colonne della coppia) viene scartata e contata con il "
        "motivo; i valori non vengono mai accoppiati fra righe diverse. Il foglio non viene modificato."),
    "note.test": (
        "The test counts the observations above and below δ and drops those equal to δ (M = positive + negative). "
        "Given M, it checks whether a positive sign has probability 1/2, with the exact binomial distribution: no "
        "continuity correction and no normal approximation. With discrete data and ties at δ this is not, in "
        "general, a test of every possible definition of the median.",
        "Il test conta le osservazioni sopra e sotto δ e scarta quelle uguali a δ (M = positivi + negativi). Dato "
        "M, verifica se un segno positivo ha probabilità 1/2, con la distribuzione binomiale esatta: niente "
        "correzione di continuità né approssimazione normale. Con dati discreti e pareggi su δ non è, in generale, "
        "un test di ogni possibile definizione della mediana."),
    "note.interval": (
        "The median and its interval use every complete Z, those equal to δ included: [Z(k), Z(n−k+1)] with the "
        "largest k whose binomial coverage reaches the requested level. The coverage is exact for continuous data "
        "and can be conservative when values pile up on the median. When no k qualifies the interval is unbounded.",
        "La mediana e il suo intervallo usano tutti gli Z completi, compresi quelli uguali a δ: [Z(k), Z(n−k+1)] con "
        "il k più grande la cui copertura binomiale raggiunge il livello richiesto. La copertura è esatta per dati "
        "continui e può essere conservativa quando molti valori coincidono con la mediana. Se nessun k è adatto "
        "l’intervallo è illimitato."),
    "note.detail": (
        "One row per worksheet row: Z and its sign, or the reason it was left out.",
        "Una riga per ogni riga del foglio: Z e il suo segno, oppure il motivo dello scarto."),
}

ERRORS = {
    "choice": ("{field}: choose one of the listed options.", "{field}: scegli una delle opzioni elencate."),
    "flag": ("{field} must be on or off.", "{field} deve essere attivo o disattivo."),
    "column": ("Choose a numeric column for {field}.", "Scegli una colonna numerica per {field}."),
    "exists": ('Choose an existing column for {field}: "{name}" is not in the worksheet.',
               'Scegli una colonna esistente per {field}: "{name}" non è nel foglio.'),
    "unique": ('Worksheet column names must be unique: "{name}" appears more than once.',
               'I nomi delle colonne del foglio devono essere univoci: "{name}" compare più volte.'),
    "same": ('{field}: choose a column different from First ("{name}").',
             '{field}: scegli una colonna diversa da Prima ("{name}").'),
    "reused": ('{field}: "{name}" is also one of the data columns.',
               '{field}: "{name}" è anche una delle colonne dei dati.'),
    "threshold": ("{field} must be a finite number.", "{field} deve essere un numero finito."),
    "level": ("{field} must be a number greater than 0 and less than 100.",
              "{field} deve essere un numero maggiore di 0 e minore di 100."),
    "rows": ("The exact sign test reads up to {limit} rows; this worksheet has {count}.",
             "Il test esatto dei segni legge fino a {limit} righe; questo foglio ne ha {count}."),
}

SHEETS = {
    "Exact sign test": ("Exact sign test", "Test esatto dei segni"),
    "Exact sign test rows": ("Exact sign test rows", "Test esatto dei segni: righe"),
    "Exact sign test omitted rows": ("Exact sign test omitted rows", "Test esatto dei segni: righe scartate"),
    "Exact sign test settings": ("Exact sign test settings", "Test esatto dei segni: impostazioni"),
}

HEADERS = {
    "Z": ("Z", "Z"), "Threshold δ": ("Threshold δ", "Soglia δ"),
    "n": ("n", "n"), "M": ("M", "M"), "Positive": ("Positive", "Positivi"), "Negative": ("Negative", "Negativi"),
    "Tied": ("Tied", "Pari"), "Omitted rows": ("Omitted rows", "Righe scartate"), "Median": ("Median", "Mediana"),
    "CI lower": ("CI lower", "IC inferiore"), "CI upper": ("CI upper", "IC superiore"),
    "Requested level": ("Requested level", "Livello richiesto"),
    "Binomial coverage": ("Binomial coverage", "Copertura binomiale"),
    "Rank k": ("Rank k", "Rango k"), "Interval": ("Interval", "Intervallo"),
    "Alternative": ("Alternative", "Alternativa"), "p": ("p", "p"), "log10 p": ("log10 p", "log10 p"),
    "p status": ("p status", "Stato di p"),
    "Source row": ("Source row", "Riga di origine"), "Row identifier": ("Row identifier", "Identificativo"),
    "Sign": ("Sign", "Segno"), "Reason": ("Reason", "Motivo"),
    "Setting": ("Setting", "Impostazione"), "Value": ("Value", "Valore"),
}

# Fixed words of the result tables: status of p and of the interval, signs, alternatives and reasons.
WORDS = {
    "Exact": "Esatto",
    "Not estimable: M = 0, every complete value equals δ": "Non stimabile: M = 0, ogni valore completo è uguale a δ",
    "Not estimable: no complete observation": "Non stimabile: nessuna osservazione completa",
    "Below the double-precision range: p < 2.2250738585072014e-308 (see log10 p)":
        "Sotto l’intervallo della doppia precisione: p < 2.2250738585072014e-308 (vedi log10 p)",
    "Bounded": "Limitato",
    "Unbounded: no rank k ≥ 1 reaches the requested level": "Illimitato: nessun rango k ≥ 1 raggiunge il livello richiesto",
    "No estimate: no complete observation": "Nessuna stima: nessuna osservazione completa",
    "Two-sided": "Bilaterale", "Greater": "Maggiore", "Less": "Minore",
    "One sample": "Un campione", "Paired columns (Second − First)": "Colonne appaiate (Seconda − Prima)",
    "+": "+", "−": "−", "0 (tied)": "0 (pari)", "Omitted": "Scartata",
    "missing": "vuota", "excluded": "esclusa", "not a number": "non numerica", "not finite": "non finita",
    "difference not representable (overflow)": "differenza non rappresentabile (overflow)",
}

# Names and fixed sentences of the settings sheet (the engine writes the English, the result view shows Italian).
SETTINGS = {
    "Data": "Dati", "Values": "Valori", "First": "Prima", "Second": "Seconda", "Z": "Z",
    "Row identifier column": "Colonna dell’identificativo", "None (source rows)": "Nessuna (righe di origine)",
    "Cases used": "Casi usati",
    "Rows with a finite value (both values for a pair). A blank, excluded, non-numeric or non-finite cell leaves "
    "the row out; Second − First that overflows the double range is left out as not representable. Rows are never "
    "paired across the worksheet.":
        "Righe con un valore finito (entrambi i valori per una coppia). Una cella vuota, esclusa, non numerica o non "
        "finita scarta la riga; Seconda − Prima che supera l’intervallo della doppia precisione viene scartata come "
        "non rappresentabile. Le righe non vengono mai accoppiate fra posizioni diverse del foglio.",
    "Threshold δ": "Soglia δ", "Alternative": "Alternativa",
    "Hypothesis": "Ipotesi",
    "Conditional on M = positive + negative (values equal to δ are dropped), H0: Pr(Z > δ) = 1/2 among the values "
    "different from δ. With discrete data and ties this is not, in general, a test of every definition of the median.":
        "Condizionato a M = positivi + negativi (i valori uguali a δ sono scartati), H0: Pr(Z > δ) = 1/2 fra i "
        "valori diversi da δ. Con dati discreti e pareggi non è, in generale, un test di ogni definizione della "
        "mediana.",
    "Signs": "Segni",
    "Positive Z > δ, negative Z < δ, tied Z = δ. For pairs the sign of Second − First − δ is exact, also when Z is "
    "rounded.":
        "Positivo Z > δ, negativo Z < δ, pari Z = δ. Per le coppie il segno di Seconda − Prima − δ è esatto, anche "
        "quando Z è arrotondato.",
    "p value": "Valore p",
    "Exact binomial tails with B positive of M, both bounds included: greater Pr(Bin(M, 1/2) ≥ B), less "
    "Pr(Bin(M, 1/2) ≤ B), two-sided min(1, 2 × the smaller tail). No continuity correction, no tie tolerance, no "
    "normal approximation.":
        "Code binomiali esatte con B positivi su M, estremi inclusi: maggiore Pr(Bin(M, 1/2) ≥ B), minore "
        "Pr(Bin(M, 1/2) ≤ B), bilaterale min(1, 2 × la coda minore). Niente correzione di continuità, tolleranza "
        "sui pareggi o approssimazione normale.",
    "Numerical method": "Metodo numerico",
    "Whole binomial counts for M and n up to {exact}; up to {precise} the exact C(n, k) times a 192-bit fixed-point "
    "series (relative error below 2^-170); each tail rounded once to double precision. Above {precise}, the "
    "regularized incomplete beta function (relative error of order 1e-12). A p below the double range is not "
    "reported as 0: the p cell stays empty and log10 p gives its size.":
        "Conteggi binomiali interi per M e n fino a {exact}; fino a {precise} il C(n, k) esatto per una serie in "
        "virgola fissa a 192 bit (errore relativo sotto 2^-170); ogni coda arrotondata una sola volta alla doppia "
        "precisione. Oltre {precise}, la funzione beta incompleta regolarizzata (errore relativo dell’ordine di "
        "1e-12). Un p sotto l’intervallo della doppia precisione non viene riportato come 0: la cella p resta vuota "
        "e log10 p ne dà l’ordine di grandezza.",
    "Median": "Mediana", "Interval": "Intervallo",
    "Sample median of every complete Z, those equal to δ included":
        "Mediana campionaria di tutti gli Z completi, compresi quelli uguali a δ",
    "[Z(k), Z(n−k+1)] of the sorted complete Z with the largest k ≤ floor(n/2), k ≥ 1, such that "
    "2 Pr(Bin(n, 1/2) ≤ k − 1) ≤ 1 − level; binomial coverage 1 − 2 Pr(Bin(n, 1/2) ≤ k − 1). Exact for continuous "
    "data, conservative when values pile up on the median. With k = 0 the interval is unbounded.":
        "[Z(k), Z(n−k+1)] degli Z completi ordinati con il k ≤ floor(n/2) più grande, k ≥ 1, tale che "
        "2 Pr(Bin(n, 1/2) ≤ k − 1) ≤ 1 − livello; copertura binomiale 1 − 2 Pr(Bin(n, 1/2) ≤ k − 1). Esatta per "
        "dati continui, conservativa quando molti valori coincidono con la mediana. Con k = 0 l’intervallo è "
        "illimitato.",
    "Requested level": "Livello richiesto",
    "Row detail": "Dettaglio delle righe", "On": "Sì", "Off": "No",
    "n": "n", "Omitted rows": "Righe scartate",
    "Reference": "Riferimento",
}

PREFIX = "sign."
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
