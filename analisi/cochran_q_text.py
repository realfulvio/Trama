"""English and Italian text of Cochran's Q for repeated measures: captions, notes, result words and engine messages.

The ``cochran.error.`` entries are the English messages raised by ``cochran_q`` with their placeholders;
``i18n.translate_message`` matches them and copies the values literally. Recipes, sheets and columns stay English.
"""

INTERFACE = {
    "method": ("Cochran's Q for repeated measures", "Q di Cochran per misure ripetute"),
    "tab.data": ("Subjects and conditions", "Soggetti e condizioni"),
    "tab.test": ("Comparisons and graph", "Confronti e grafico"),
    "field.subject": ("Subject (optional)", "Soggetto (facoltativo)"),
    "field.conditions": ("Conditions (in order)", "Condizioni (in ordine)"),
    "field.pairwise": ("Pairwise exact McNemar tests with Holm correction",
                       "Confronti a coppie con McNemar esatto e correzione di Holm"),
    "field.graph": ("Graph of the observed proportions", "Grafico delle proporzioni osservate"),
    # The recipe names of the fields, for messages and generic captions; the dialog shows the field.* captions.
    "name.conditions": ("Conditions", "Condizioni"),
    "name.pairwise": ("Pairwise McNemar tests (Holm)", "Test di McNemar a coppie (Holm)"),
    "order.up": ("Up", "Su"),
    "order.down": ("Down", "Giù"),
    "note.data": (
        "One row per subject. Tick three or more condition columns holding 0 or 1; their order in the list is the "
        "order of the tables and of the bars (Up and Down, or Alt+Up and Alt+Down). A subject with a blank or "
        "excluded cell in any ticked condition is left out as a whole and listed with its worksheet row. The "
        "subject column only labels the rows.",
        "Una riga per soggetto. Spunta tre o più colonne di condizioni con valori 0 o 1; il loro ordine nell’elenco "
        "è l’ordine delle tabelle e delle barre (Su e Giù, oppure Alt+Su e Alt+Giù). Un soggetto con una cella "
        "vuota o esclusa in una delle condizioni spuntate viene omesso per intero ed elencato con la sua riga del "
        "foglio. La colonna del soggetto serve solo a etichettare le righe."),
    "note.two": (
        "Two conditions are ticked: for two paired binary measures use Group Comparison → Paired proportions "
        "(McNemar). Cochran's Q needs at least three.",
        "Sono spuntate due condizioni: per due misure binarie appaiate usa Confronto fra gruppi → Proporzioni "
        "appaiate (McNemar). Il Q di Cochran ne richiede almeno tre."),
    "note.test": (
        "Q is referred to the chi-square distribution with k − 1 degrees of freedom (asymptotic). The pairwise "
        "comparisons are two-sided exact McNemar tests on the same subjects as Q, over every pair of conditions; "
        "b counts subjects with 0 in the first condition and 1 in the second, c the opposite. Holm's correction "
        "covers all the pairs.",
        "Q è riferito alla distribuzione chi quadrato con k − 1 gradi di libertà (asintotica). I confronti a coppie "
        "sono test di McNemar esatti bilaterali sugli stessi soggetti di Q, per ogni coppia di condizioni; b conta "
        "i soggetti con 0 nella prima condizione e 1 nella seconda, c il contrario. La correzione di Holm copre "
        "tutte le coppie."),
    "word.chi_square": ("Chi-square (asymptotic)", "Chi quadrato (asintotica)"),
    "word.no_variation": (
        "Every subject gives the same response in all conditions, so the denominator of Q is zero: Q and p "
        "cannot be computed.",
        "Ogni soggetto dà la stessa risposta in tutte le condizioni, quindi il denominatore di Q è zero: Q e p non "
        "si possono calcolare."),
    "graph.title": ("Cochran's Q · {n} subjects", "Q di Cochran · {n} soggetti"),
    "graph.x": ("Condition", "Condizione"),
    "graph.y": ("Proportion positive", "Proporzione di positivi"),
}

ERRORS = {
    "flag": ("{field}: choose on or off.", "{field}: scegli attivo o disattivo."),
    "columns": ("{field}: choose columns from the worksheet.", "{field}: scegli colonne del foglio."),
    "exists": ('Choose an existing column for {field}: "{name}" is not in the worksheet.',
               'Scegli una colonna esistente per {field}: "{name}" non è nel foglio.'),
    "unique": ('Worksheet column names must be unique: "{name}" appears more than once.',
               'I nomi delle colonne del foglio devono essere univoci: "{name}" compare più volte.'),
    "twice": ('{field}: "{name}" is chosen twice.', '{field}: "{name}" è scelta due volte.'),
    "two": ("Cochran's Q needs at least 3 conditions. For two conditions use Paired proportions (McNemar).",
            "Il Q di Cochran richiede almeno 3 condizioni. Per due condizioni usa Proporzioni appaiate (McNemar)."),
    "few": ("Cochran's Q needs at least 3 conditions; {count} chosen.",
            "Il Q di Cochran richiede almeno 3 condizioni; scelte: {count}."),
    "many": ("{field}: choose at most {limit} columns; {count} chosen.",
             "{field}: scegli al massimo {limit} colonne; scelte: {count}."),
    "subject_condition": ('{field}: "{name}" is also one of the conditions.',
                          '{field}: "{name}" è anche una delle condizioni.'),
    "rows": ("Cochran's Q reads up to {limit} rows; this worksheet has {count}.",
             "Il Q di Cochran legge fino a {limit} righe; questo foglio ne ha {count}."),
    "infinite": ('{field}: column "{name}", source row {row} holds an infinite value.',
                 '{field}: colonna "{name}", riga di origine {row}: contiene un valore infinito.'),
    "binary": ('{field}: column "{name}", source row {row} holds "{value}", which is neither 0 nor 1.',
               '{field}: colonna "{name}", riga di origine {row}: contiene "{value}", che non è né 0 né 1.'),
    "complete": ("No subject has a 0 or 1 in every chosen condition.",
                 "Nessun soggetto ha 0 o 1 in tutte le condizioni scelte."),
}

SHEETS = {
    "Cochran's Q test": ("Cochran's Q test", "Test Q di Cochran"),
    "Cochran's Q conditions": ("Cochran's Q conditions", "Q di Cochran: condizioni"),
    "Cochran's Q omitted subjects": ("Cochran's Q omitted subjects", "Q di Cochran: soggetti omessi"),
    "Cochran's Q pairwise McNemar": ("Cochran's Q pairwise McNemar", "Q di Cochran: McNemar a coppie"),
}

HEADERS = {
    "Subjects": ("Subjects", "Soggetti"), "Omitted subjects": ("Omitted subjects", "Soggetti omessi"),
    "Conditions": ("Conditions", "Condizioni"), "Q": ("Q", "Q"), "df": ("df", "gdl"), "p": ("p", "p"),
    "Distribution": ("Distribution", "Distribuzione"), "Note": ("Note", "Nota"),
    "Condition": ("Condition", "Condizione"), "Successes": ("Successes", "Successi"), "N": ("N", "N"),
    "Proportion": ("Proportion", "Proporzione"), "Source row": ("Source row", "Riga di origine"),
    "Subject": ("Subject", "Soggetto"), "Blank or excluded": ("Blank or excluded", "Vuote o escluse"),
    "First": ("First", "Prima"), "Second": ("Second", "Seconda"), "b": ("b", "b"), "c": ("c", "c"),
    "p (Holm)": ("p (Holm)", "p (Holm)"),
}

PREFIX = "cochran."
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
