"""English and Italian text of the distance correlation: captions, notes, result words and messages.

A leaf module (it imports nothing from Trama), so the engine takes its messages from here and ``i18n`` merges the
catalogs without a cycle. The engine raises the English text; ``translate_message`` with the prefix ``dcor.error.``
shows it in the active language. ``{field}`` and ``{other}`` are canonical field names (the dialog shows their
captions); every other placeholder is a worksheet value or a number copied literally. Recipes, sheets and columns
stay English.
"""

INTERFACE = {
    "method": ("Distance correlation", "Correlazione di distanza"),
    "menu": ("Distance correlation…", "Correlazione di distanza…"),
    "tab.data": ("Variables", "Variabili"),
    "tab.test": ("Statistic and test", "Statistica e test"),
    "field.x": ("X variables", "Variabili X"),
    "field.y": ("Y variables", "Variabili Y"),
    "field.id": ("Row identifier (optional)", "Identificativo di riga (facoltativo)"),
    "field.scale": ("Scale", "Scala"),
    "field.statistic": ("Statistic", "Statistica"),
    "field.test": ("Permutation test", "Test di permutazione"),
    "field.permutations": ("Permutations", "Permutazioni"),
    "field.seed": ("Seed", "Seme"),
    "field.show_graph": ("Scatter plot", "Grafico a dispersione"),
    "choice.original": ("Original", "Originale"),
    "choice.zscores": ("Z-scores (complete cases)", "Z-score (casi completi)"),
    "choice.classical": ("dCor (classical)", "dCor (classica)"),
    "choice.corrected": ("Bias-corrected dCor² (U-centred)", "dCor² corretta (U-centratura)"),
    "choice.none": ("None", "Nessuno"),
    "choice.exact": ("Exact", "Esatto"),
    "choice.monte_carlo": ("Monte Carlo", "Monte Carlo"),
    "caption.none": ("None", "Nessuno"),
    "caption.missing_column": ("{column} (missing)", "{column} (mancante)"),
    "order.up": ("Move up", "Sposta su"),
    "order.down": ("Move down", "Sposta giù"),
    "note.data": (
        "One row per case. Tick the columns of the X block and of the Y block: two disjoint groups of numeric "
        "variables measured on the same rows; the order of the ticked columns is kept. A row with a blank, excluded, "
        "non-numeric or non-finite value in any chosen column is left out and listed with its reason.",
        "Una riga per caso. Spunta le colonne del blocco X e del blocco Y: due gruppi disgiunti di variabili "
        "numeriche misurate sulle stesse righe; l’ordine delle colonne spuntate viene conservato. Una riga con un "
        "valore vuoto, escluso, non numerico o non finito in una delle colonne scelte viene omessa ed elencata con "
        "il motivo."),
    "note.dependence": (
        "Distance correlation is 0 only under independence: it also detects non-linear and non-monotone "
        "dependence, where Pearson r can be 0.",
        "La correlazione di distanza vale 0 solo in caso di indipendenza: rileva anche dipendenze non lineari e "
        "non monotone, dove r di Pearson può valere 0."),
    "note.Original": ("Distances on the values as they are: a variable with a larger unit weighs more in its block.",
                      "Distanze sui valori così come sono: una variabile con un’unità più grande pesa di più nel suo "
                      "blocco."),
    "note.Z-scores (complete cases)": (
        "Each column is centred and divided by its SD (divisor N − 1), both on the complete cases, so the variables "
        "of a block weigh the same. A constant column has no z-score.",
        "Ogni colonna è centrata e divisa per la sua DS (divisore N − 1), entrambe sui casi completi, così le "
        "variabili di un blocco pesano allo stesso modo. Una colonna costante non ha z-score."),
    "note.dCor (classical)": (
        "dCor = √(dCov² / √(dVarX² · dVarY²)), between 0 and 1, with double-centred distance matrices.",
        "dCor = √(dCov² / √(dVarX² · dVarY²)), fra 0 e 1, con matrici delle distanze a doppia centratura."),
    "note.Bias-corrected dCor² (U-centred)": (
        "dCor² from the unbiased estimator of dCov² (U-centred matrices, N ≥ 4). It is a squared correlation that "
        "can be negative: a value below 0 is a genuine estimate near independence.",
        "dCor² dalla stima senza distorsione di dCov² (matrici U-centrate, N ≥ 4). È una correlazione al quadrato "
        "che può essere negativa: un valore sotto 0 è una stima vera vicino all’indipendenza."),
    "note.test.None": ("No test: only the estimates.", "Nessun test: solo le stime."),
    "note.test.Exact": (
        "Every one of the N! permutations of the Y rows (up to N = 9). p = extreme permutations / N!, ties "
        "included.",
        "Tutte le N! permutazioni delle righe Y (fino a N = 9). p = permutazioni estreme / N!, pareggi inclusi."),
    "note.test.Monte Carlo": (
        "B random permutations of the Y rows from the given seed: the same recipe gives the same p. p = (extreme + "
        "1) / (B + 1), with its Monte Carlo uncertainty.",
        "B permutazioni casuali delle righe Y dal seme indicato: la stessa ricetta dà lo stesso p. p = (estreme + "
        "1) / (B + 1), con la sua incertezza Monte Carlo."),
    "note.graph": ("The scatter plot needs one X and one Y variable.",
                   "Il grafico a dispersione richiede una variabile X e una Y."),
    "hint.cost": ("{n} complete rows: estimate {estimate}.", "{n} righe complete: stima {estimate}."),
    "hint.cost_test": ("{n} complete rows: estimate {estimate}, test {test}.",
                       "{n} righe complete: stima {estimate}, test {test}."),
    "hint.allowed": ("allowed", "ammessa"),
    "hint.refused": ("over the limit", "oltre il limite"),
    "hint.test_allowed": ("allowed", "ammesso"),
    "hint.test_refused": ("over the limit", "oltre il limite"),
    "word.ok": ("OK", "OK"),
    "word.constant_x": ("Not estimable: the X block is constant (dVarX² = 0)",
                        "Non stimabile: il blocco X è costante (dVarX² = 0)"),
    "word.constant_y": ("Not estimable: the Y block is constant (dVarY² = 0)",
                        "Non stimabile: il blocco Y è costante (dVarY² = 0)"),
    "word.constant_both": ("Not estimable: both blocks are constant (dVarX² = dVarY² = 0)",
                           "Non stimabile: entrambi i blocchi sono costanti (dVarX² = dVarY² = 0)"),
    "word.not_positive": ("Not estimable: a bias-corrected dVar² is not positive",
                          "Non stimabile: una dVar² corretta non è positiva"),
    "word.not_run": ("Not run: the correlation is not estimable", "Non eseguito: la correlazione non è stimabile"),
    "word.missing": ("missing", "mancante"),
    "word.excluded": ("excluded", "esclusa"),
    "word.text": ("not a number", "non numerica"),
    "word.infinite": ("not finite", "non finita"),
    "graph.classical": ("dCor = {value} · N = {n}", "dCor = {value} · N = {n}"),
    "graph.corrected": ("Bias-corrected dCor² = {value} · N = {n}", "dCor² corretta = {value} · N = {n}"),
    "graph.undefined": ("Distance correlation not estimable · N = {n}",
                        "Correlazione di distanza non stimabile · N = {n}"),
    "name.x": ("X variables", "Variabili X"),
    "name.y": ("Y variables", "Variabili Y"),
}

ERRORS = {
    "choice": ("{field}: choose one of the listed options.", "{field}: scegli una delle opzioni elencate."),
    "flag": ("{field} must be on or off.", "{field} deve essere attivo o disattivo."),
    "whole": ("{field} must be a whole number from {low} to {high}.",
              "{field} deve essere un numero intero da {low} a {high}."),
    "columns": ("{field}: tick at least one column.", "{field}: spunta almeno una colonna."),
    "exists": ('Choose an existing column for {field}: "{name}" is not in the worksheet.',
               'Scegli una colonna esistente per {field}: "{name}" non è nel foglio.'),
    "unique": ('Worksheet column names must be unique: "{name}" appears more than once.',
               'I nomi delle colonne del foglio devono essere univoci: "{name}" compare più volte.'),
    "twice": ('{field}: "{name}" is ticked twice.', '{field}: "{name}" è spuntata due volte.'),
    "many": ("{field}: at most {limit} columns; {count} are ticked.",
             "{field}: al massimo {limit} colonne; ne sono spuntate {count}."),
    "overlap": ('{field} and {other} must be disjoint: "{name}" is in both.',
                '{field} e {other} devono essere disgiunte: "{name}" è in entrambe.'),
    "reused": ('{field}: "{name}" is also chosen in {other}.', '{field}: "{name}" è scelta anche in {other}.'),
    "rows": ("Distance correlation reads up to {limit} rows; this worksheet has {count}.",
             "La correlazione di distanza legge fino a {limit} righe; questo foglio ne ha {count}."),
    "rows_few": ("Distance correlation needs at least 2 complete rows; found {count}.",
                 "La correlazione di distanza richiede almeno 2 righe complete; trovate {count}."),
    "corrected_few": ("{field}: the bias-corrected dCor² needs at least 4 complete rows; found {count}.",
                      "{field}: la dCor² corretta richiede almeno 4 righe complete; trovate {count}."),
    "constant_z": ('{field}: column "{name}" is constant on the complete cases, so it has no z-score. Choose the '
                   'original scale or leave the column out.',
                   '{field}: la colonna "{name}" è costante sui casi completi e non ha z-score. Scegli la scala '
                   'originale o togli la colonna.'),
    "budget": ("{n} complete rows and {columns} columns need {work} distance operations (N² · columns); the limit is "
               "{limit}. Use fewer rows: nothing is subsampled automatically.",
               "{n} righe complete e {columns} colonne richiedono {work} operazioni sulle distanze (N² · colonne); il "
               "limite è {limit}. Usa meno righe: niente viene sottocampionato in automatico."),
    "exact_budget": ("The exact test enumerates N! permutations: at most {limit} (N ≤ 9) and {work} operations; "
                     "these data have {n} rows. Choose Monte Carlo.",
                     "Il test esatto enumera N! permutazioni: al massimo {limit} (N ≤ 9) e {work} operazioni; "
                     "questi dati hanno {n} righe. Scegli Monte Carlo."),
    "matrix_budget": ("A permutation test keeps two N × N matrices: at most {limit} rows; these data have {n}.",
                      "Un test di permutazione tiene due matrici N × N: al massimo {limit} righe; questi dati ne "
                      "hanno {n}."),
    "mc_budget": ("{field}: B · N² is {work} with {n} rows; the limit is {limit}. Choose at most {most} "
                  "permutations.",
                  "{field}: B · N² vale {work} con {n} righe; il limite è {limit}. Scegli al massimo {most} "
                  "permutazioni."),
}

SHEETS = {
    "Distance correlation": ("Distance correlation", "Correlazione di distanza"),
    "Distance correlation test": ("Distance correlation test", "Correlazione di distanza: test"),
    "Distance correlation variables": ("Distance correlation variables", "Correlazione di distanza: variabili"),
    "Distance correlation omitted rows": ("Distance correlation omitted rows",
                                          "Correlazione di distanza: righe omesse"),
    "Distance correlation settings": ("Distance correlation settings", "Correlazione di distanza: impostazioni"),
}

HEADERS = {
    "X variables": ("X variables", "Variabili X"), "Y variables": ("Y variables", "Variabili Y"),
    "N": ("N", "N"), "Omitted rows": ("Omitted rows", "Righe omesse"), "Scale": ("Scale", "Scala"),
    "Statistic": ("Statistic", "Statistica"), "dCov²": ("dCov²", "dCov²"), "dVarX²": ("dVarX²", "dVarX²"),
    "dVarY²": ("dVarY²", "dVarY²"), "dCor": ("dCor", "dCor"),
    "Bias-corrected dCor²": ("Bias-corrected dCor²", "dCor² corretta"), "Status": ("Status", "Stato"),
    "Method": ("Method", "Metodo"), "Permutations": ("Permutations", "Permutazioni"),
    "Extreme permutations": ("Extreme permutations", "Permutazioni estreme"), "p": ("p", "p"),
    "Tail rule": ("Tail rule", "Regola della coda"), "Monte Carlo SE": ("Monte Carlo SE", "ES Monte Carlo"),
    "MC 99% lower": ("MC 99% lower", "MC 99% inferiore"), "MC 99% upper": ("MC 99% upper", "MC 99% superiore"),
    "Seed": ("Seed", "Seme"), "Block": ("Block", "Blocco"), "Order": ("Order", "Ordine"),
    "Column": ("Column", "Colonna"), "Mean": ("Mean", "Media"), "SD (N − 1)": ("SD (N − 1)", "DS (N − 1)"),
    "Minimum": ("Minimum", "Minimo"), "Maximum": ("Maximum", "Massimo"),
    "Source row": ("Source row", "Riga di origine"), "Row identifier": ("Row identifier", "Identificativo"),
    "Reason": ("Reason", "Motivo"), "Setting": ("Setting", "Impostazione"), "Value": ("Value", "Valore"),
}

# Names and fixed sentences of the settings sheet (the engine writes the English, the result view shows Italian).
SETTINGS = {
    "X variables": "Variabili X", "Y variables": "Variabili Y",
    "Row identifier column": "Colonna dell’identificativo", "None (source rows)": "Nessuna (righe di origine)",
    "Cases used": "Casi usati",
    "Rows with a finite number in every chosen column. A blank, excluded, non-numeric or non-finite value leaves the "
    "whole row out; it is listed in the omitted rows with its reason.":
        "Righe con un numero finito in ogni colonna scelta. Un valore vuoto, escluso, non numerico o non finito omette "
        "l’intera riga, che viene elencata fra le righe omesse con il motivo.",
    "N": "N", "Omitted rows": "Righe omesse", "Scale": "Scala",
    "Original": "Originale", "Z-scores (complete cases)": "Z-score (casi completi)",
    "Z-scores": "Z-score",
    "(value − mean) / SD of each column, mean and SD (divisor N − 1) on the complete cases":
        "(valore − media) / DS di ogni colonna, media e DS (divisore N − 1) sui casi completi",
    "Distances": "Distanze",
    "Euclidean distances between the rows of each block": "Distanze euclidee fra le righe di ciascun blocco",
    "Statistic": "Statistica",
    "dCor (classical)": "dCor (classica)", "Bias-corrected dCor² (U-centred)": "dCor² corretta (U-centratura)",
    "Definition": "Definizione",
    "U-centring: Ã_ij = a_ij − a_i·/(N − 2) − a_·j/(N − 2) + a··/((N − 1)(N − 2)) for i ≠ j, Ã_ii = 0; dCov² = "
    "Σ Ã_ij B̃_ij / (N(N − 3)) is the unbiased estimator of dCov²; dCor² = dCov² / √(dVarX² · dVarY²), negative "
    "values kept":
        "U-centratura: Ã_ij = a_ij − a_i·/(N − 2) − a_·j/(N − 2) + a··/((N − 1)(N − 2)) per i ≠ j, Ã_ii = 0; dCov² = "
        "Σ Ã_ij B̃_ij / (N(N − 3)) è la stima senza distorsione di dCov²; dCor² = dCov² / √(dVarX² · dVarY²), valori "
        "negativi conservati",
    "Double centring: A_ij = a_ij − a_i·/N − a_·j/N + a··/N²; dCov² = Σ A_ij B_ij / N², dVar² = Σ A_ij² / N²; dCor = "
    "√(dCov² / √(dVarX² · dVarY²))":
        "Doppia centratura: A_ij = a_ij − a_i·/N − a_·j/N + a··/N²; dCov² = Σ A_ij B_ij / N², dVar² = Σ A_ij² / N²; "
        "dCor = √(dCov² / √(dVarX² · dVarY²))",
    "Permutation test": "Test di permutazione", "None": "Nessuno", "Exact": "Esatto", "Monte Carlo": "Monte Carlo",
    "Null hypothesis": "Ipotesi nulla",
    "X and Y independent: the rows of the Y block are permuted jointly, the X block stays; centring and denominators "
    "are those of the observed data":
        "X e Y indipendenti: le righe del blocco Y sono permutate insieme, il blocco X resta fermo; centrature e "
        "denominatori sono quelli dei dati osservati",
    "Tail rule": "Regola della coda",
    "dCov² ≥ observed, ties included": "dCov² ≥ osservata, pareggi inclusi",
    "Tie tolerance": "Tolleranza dei pareggi",
    "Permutations enumerated": "Permutazioni enumerate",
    "p value": "Valore p",
    "Extreme permutations / N!; every permutation of the row indices, the identity included; identical Y rows give "
    "distinct permutations, counted separately":
        "Permutazioni estreme / N!; tutte le permutazioni degli indici di riga, identità inclusa; righe Y identiche "
        "danno permutazioni distinte, contate separatamente",
    "Permutations": "Permutazioni", "Seed": "Seme", "Random generator": "Generatore casuale",
    "numpy Generator(PCG64(seed)), one permutation(N) per draw":
        "numpy Generator(PCG64(seed)), una permutation(N) per estrazione",
    "(extreme + 1) / (B + 1)": "(estreme + 1) / (B + 1)",
    "Monte Carlo uncertainty": "Incertezza Monte Carlo",
    "SE = √(p̂(1 − p̂)/B) with p̂ = extreme / B; 99% Clopper–Pearson interval of the exact permutation p":
        "ES = √(p̂(1 − p̂)/B) con p̂ = estreme / B; intervallo di Clopper–Pearson al 99% del p di permutazione esatto",
    "Not run: the correlation is not estimable": "Non eseguito: la correlazione non è stimabile",
    "Graph": "Grafico",
    "Scatter plot of the worksheet values of the cases used":
        "Grafico a dispersione dei valori del foglio per i casi usati",
    "Not requested": "Non richiesto",
    "Not available: a block has more than one variable": "Non disponibile: un blocco ha più di una variabile",
    "Limits": "Limiti",
    "Reference": "Riferimento",
}

LIMITS = ("Estimate N² · (p + q) ≤ {estimate}; permutation tests N ≤ {rows}; exact N! ≤ {exact} and N! · N² ≤ "
          "{exact_work}; Monte Carlo B · N² ≤ {mc}. A larger calculation is refused, never subsampled.",
          "Stima N² · (p + q) ≤ {estimate}; test di permutazione N ≤ {rows}; esatto N! ≤ {exact} e N! · N² ≤ "
          "{exact_work}; Monte Carlo B · N² ≤ {mc}. Un calcolo più grande viene rifiutato, mai sottocampionato.")

PREFIX = "dcor."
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
