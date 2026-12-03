"""English and Italian text of the paired comparison of two time-dependent AUCs.

A leaf module (it imports nothing from Trama), merged by ``i18n`` with the prefix ``trocc.``. Captions shared with the
single-score time-dependent ROC (time, status, codes, horizons, bootstrap fields) keep their ``troc.`` keys. The engine
raises the English text; ``translate_message`` with the prefix ``trocc.error.`` shows it in the active language.
"""

INTERFACE = {
    "method": ("Compare time-dependent AUCs", "Confronta due AUC dipendenti dal tempo"),
    "auc_graph": ("Two time-dependent AUCs graph", "AUC dei due punteggi nel tempo"),
    "tab.data": ("Data", "Dati"),
    "field.score_a": ("Score A", "Punteggio A"),
    "field.direction_a": ("Direction A", "Verso A"),
    "field.score_b": ("Score B", "Punteggio B"),
    "field.direction_b": ("Direction B", "Verso B"),
    "field.show_graph": ("Difference graph", "Grafico della differenza"),
    "field.linked_auc": ("Add linked graph of both AUCs", "Aggiungi grafico collegato delle due AUC"),
    "note.data": (
        "One row per subject, both scores measured on the same subjects: the observed time, the status (the event "
        "code or the censor code), score A and score B. A row with a blank or excluded time, status or score is "
        "left out of both AUCs and listed in Data used with the score that is missing. A and B are two different "
        "columns; equal values are allowed. Each score has its own direction.",
        "Una riga per soggetto, con i due punteggi misurati sugli stessi soggetti: il tempo osservato, lo stato "
        "(il codice dell’evento o quello di censura), il punteggio A e il punteggio B. Una riga con tempo, stato o "
        "un punteggio vuoto o escluso viene omessa da entrambe le AUC ed elencata in Dati usati con il punteggio "
        "mancante. A e B sono due colonne diverse; valori uguali sono ammessi. Ogni punteggio ha il suo verso."),
    "note.graphs": (
        "The difference graph shows AUC(B) − AUC(A) at each horizon with the zero line; the line is broken where "
        "the difference cannot be estimated and bootstrap limits are drawn where they exist. The linked graph of "
        "both AUCs reads the comparison summary only: changing its format never repeats the calculation.",
        "Il grafico della differenza mostra AUC(B) − AUC(A) a ogni orizzonte con la linea dello zero; la linea si "
        "interrompe dove la differenza non è stimabile e i limiti bootstrap compaiono dove esistono. Il grafico "
        "collegato delle due AUC legge solo il riepilogo del confronto: cambiarne il formato non ripete il "
        "calcolo."),
    "note.bootstrap": (
        "Percentile bootstrap of the difference, off by default. Each replicate resamples whole subjects once, "
        "uses the same sample for both scores and every horizon, estimates G once and takes AUC(B) − AUC(A) inside "
        "the replicate. Limits are shown only when at least 90% of the requested replicates give a valid difference "
        "at that horizon. Pointwise intervals, without p-values or correction over the horizons. The seed is "
        "saved with the analysis.",
        "Bootstrap percentile della differenza, spento per impostazione predefinita. Ogni replica ricampiona una "
        "volta soggetti interi, usa lo stesso campione per i due punteggi e per ogni orizzonte, stima G una volta "
        "e calcola AUC(B) − AUC(A) dentro la replica. I limiti compaiono solo se almeno il 90% delle repliche "
        "richieste dà una differenza valida a quell’orizzonte. Intervalli puntuali, senza p-value né correzione "
        "sugli orizzonti. Il seme si salva con l’analisi."),
    "graph.title": ("Difference of AUC over time", "Differenza di AUC nel tempo"),
    "graph.y": ("AUC(B) − AUC(A)", "AUC(B) − AUC(A)"),
    "graph.line": ("B ({b}) − A ({a})", "B ({b}) − A ({a})"),
    "graph.interval": ("{level}% pointwise interval", "Intervallo puntuale al {level}%"),
    "graph.zero": ("No difference", "Nessuna differenza"),
    "graph.auc_title": ("AUC of both scores over time", "AUC dei due punteggi nel tempo"),
    "graph.auc_a": ("Score A", "Punteggio A"),
    "graph.auc_b": ("Score B", "Punteggio B"),
    "graph.missing": ("The summary of the time-dependent AUC comparison is missing or incomplete.",
                      "Il riepilogo del confronto delle AUC dipendenti dal tempo manca o è incompleto."),
}

ERRORS = {
    "score_column": ("{field}: choose a numeric column of the worksheet.",
                     "{field}: scegli una colonna numerica del foglio."),
    "score_role": ('{field}: "{name}" is already the time or the status column.',
                   '{field}: "{name}" è già la colonna del tempo o dello stato.'),
    "score_missing": ('Choose an existing column for {field}: "{name}" is not in the worksheet.',
                      'Scegli una colonna esistente per {field}: "{name}" non è nel foglio.'),
    "same_scores": ('Score B: "{name}" is already score A. Choose two different columns.',
                    'Punteggio B: "{name}" è già il punteggio A. Scegli due colonne diverse.'),
    "id_role": ('Subject ID: "{name}" is already the time, the status or a score column.',
                'Identificativo: "{name}" è già la colonna del tempo, dello stato o di un punteggio.'),
    "direction": ("{field}: choose Higher or Lower.", "{field}: scegli Più alto o Più basso."),
    "budget": ("Bootstrap: {replicates} replicates × {rows} subjects × {horizons} horizons × 2 scores is a load of "
               "{work}, above the limit of {limit}. Use fewer replicates or fewer horizons.",
               "Bootstrap: {replicates} repliche × {rows} soggetti × {horizons} orizzonti × 2 punteggi fanno un carico "
               "di {work}, oltre il limite di {limit}. Usa meno repliche o meno orizzonti."),
    "no_rows": ("No complete rows: every row misses the time, the status or one of the two scores.",
                "Nessuna riga completa: ogni riga manca del tempo, dello stato o di uno dei due punteggi."),
}

SHEETS = {
    "AUC comparison": ("AUC comparison", "Confronto delle AUC"),
    "ROC coordinates": ("ROC coordinates", "Coordinate ROC"),
    "Data used": ("Data used", "Dati usati"),
    "AUC comparison settings": ("AUC comparison settings", "Impostazioni del confronto delle AUC"),
}

HEADERS = {
    "AUC A": ("AUC A", "AUC A"), "AUC B": ("AUC B", "AUC B"),
    "Difference (B − A)": ("Difference (B − A)", "Differenza (B − A)"),
    "Difference CI lower": ("Difference CI lower", "Differenza IC inferiore"),
    "Difference CI upper": ("Difference CI upper", "Differenza IC superiore"),
    "Score A": ("Score A", "Punteggio A"), "Score B": ("Score B", "Punteggio B"),
}

WORDS = {
    "Difference not estimable": "Differenza non stimabile",
    "Blank or excluded score A": "Punteggio A vuoto o escluso",
    "Blank or excluded score B": "Punteggio B vuoto o escluso",
    "Blank or excluded scores A and B": "Punteggi A e B vuoti o esclusi",
}

SETTINGS = {
    "Score A column": "Colonna del punteggio A", "Direction A": "Verso A",
    "Score B column": "Colonna del punteggio B", "Direction B": "Verso B",
    "Cohort": "Coorte",
    "The rows with a time, a status, score A and score B, fixed before the horizons. Both AUCs use the same subjects, "
    "cases, controls, weights and denominators.":
        "Le righe con tempo, stato, punteggio A e punteggio B, fissate prima degli orizzonti. Le due AUC usano gli "
        "stessi soggetti, casi, controlli, pesi e denominatori.",
    "Difference": "Differenza",
    "AUC(B) − AUC(A) at each horizon, on the same subjects.":
        "AUC(B) − AUC(A) a ogni orizzonte, sugli stessi soggetti.",
    "Each score in its own direction and units, ties grouped. A cutoff classifies as positive every score at least as "
    "risky, ties included. The first point (0, 0) has no cutoff.":
        "Ogni punteggio nel suo verso e nelle sue unità, pareggi raggruppati. Una soglia classifica come positivi "
        "tutti i punteggi rischiosi almeno quanto essa, pareggi compresi. Il primo punto (0, 0) non ha soglia.",
    "Percentile bootstrap of the difference, pointwise at each horizon (not simultaneous). One resample of whole "
    "subjects per replicate serves both scores and every horizon; G is estimated once per replicate and the "
    "difference is taken inside the replicate. A replicate is valid at a horizon when both AUCs are estimable. Limits "
    "are shown when at least 90% of the requested replicates are valid.":
        "Bootstrap percentile della differenza, puntuale a ogni orizzonte (non simultaneo). Un ricampionamento di "
        "soggetti interi per replica serve entrambi i punteggi e ogni orizzonte; G si stima una volta per replica e "
        "la differenza si calcola dentro la replica. Una replica è valida a un orizzonte quando entrambe le AUC sono "
        "stimabili. I limiti compaiono quando è valido almeno il 90% delle repliche richieste.",
    "PCG64: Generator(PCG64(seed)); per replicate integers(0, n, size=n) over the subjects of the cohort in time order, "
    "counted as multiplicities; the same draw serves both scores and every horizon":
        "PCG64: Generator(PCG64(seed)); per replica integers(0, n, size=n) sui soggetti della coorte in ordine di "
        "tempo, contati come molteplicità; la stessa estrazione serve entrambi i punteggi e ogni orizzonte",
    "P-values, IID (influence function) inference, competing events, left truncation, simultaneous correction over "
    "the horizons.":
        "P-value, inferenza IID (funzione d’influenza), eventi competitivi, troncamento a sinistra, correzione "
        "simultanea sugli orizzonti.",
}

PREFIX = "trocc."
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
