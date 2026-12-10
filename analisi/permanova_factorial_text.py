"""English and Italian text of the factorial PERMANOVA: captions, notes, result words and messages.

A leaf module (it imports nothing from Trama), so the engine takes its messages from here and ``i18n`` merges the
catalogs without a cycle. The engine raises the English text; ``translate_message`` with the prefix
``pfact.error.`` shows it in the active language. ``{field}`` and ``{other}`` are canonical field names (the dialog
shows their captions); every other placeholder is a worksheet value or a number copied literally. Recipes, sheets and
columns stay English.
"""

INTERFACE = {
    "method": ("Factorial PERMANOVA", "PERMANOVA fattoriale"),
    "menu": ("Factorial PERMANOVA…", "PERMANOVA fattoriale…"),
    "tab.data": ("Data", "Dati"),
    "tab.options": ("Model and test", "Modello e test"),
    "field.responses": ("Responses", "Risposte"),
    "field.factor_a": ("Factor A", "Fattore A"),
    "field.factor_b": ("Factor B", "Fattore B"),
    "field.model": ("Model", "Modello"),
    "field.block": ("Permutation block (optional)", "Blocco di permutazione (facoltativo)"),
    "field.id": ("Row identifier (optional)", "Identificativo di riga (facoltativo)"),
    "field.distance": ("Distance", "Distanza"),
    "field.p_value": ("P value", "Valore p"),
    "field.permutations": ("Permutations", "Permutazioni"),
    "field.seed": ("Seed", "Seme"),
    "choice.additive": ("Additive: A + B", "Additivo: A + B"),
    "choice.interaction": ("With interaction: A + B + A×B", "Con interazione: A + B + A×B"),
    "choice.euclidean": ("Euclidean", "Euclidea"),
    "choice.standardized": ("Euclidean (standardized)", "Euclidea (standardizzata)"),
    "choice.automatic": ("Automatic", "Automatico"),
    "choice.exact": ("Exact", "Esatto"),
    "choice.monte_carlo": ("Monte Carlo", "Monte Carlo"),
    "caption.none": ("None", "Nessuno"),
    "caption.missing_column": ("{column} (missing)", "{column} (mancante)"),
    "note.data": (
        "One row per unit. Tick at least two numeric response columns (their order is kept) and choose two different "
        "factors. A row with a blank, excluded or non-numeric response, or without a level of a factor (or of the "
        "block), is left out of every model of the analysis and listed with its reason.",
        "Una riga per unità. Spunta almeno due colonne numeriche di risposta (l’ordine viene conservato) e scegli due "
        "fattori diversi. Una riga con una risposta vuota, esclusa o non numerica, o senza livello di un fattore (o "
        "del blocco), viene omessa da tutti i modelli dell’analisi ed elencata con il motivo."),
    "note.block": (
        "The block only defines which rows are exchangeable: the residuals are permuted within each block. It is not "
        "a term of the model and adds no covariate.",
        "Il blocco definisce solo quali righe sono scambiabili: i residui sono permutati dentro ciascun blocco. Non è "
        "un termine del modello e non aggiunge una covariata."),
    "note.no_block": (
        "Without a block every row is exchangeable: the residuals are permuted across all rows.",
        "Senza blocco tutte le righe sono scambiabili: i residui sono permutati fra tutte le righe."),
    "note.dispersion": (
        "A difference in dispersion between groups can also make pseudo-F large. To check it, use Principal "
        "coordinates and PERMDISP.",
        "Anche una differenza di dispersione fra i gruppi può rendere grande la pseudo-F. Per verificarla usa "
        "Coordinate principali e PERMDISP."),
    "note.model.A + B": (
        "Tests the whole model against the intercept, A adjusted for B (A + B against B) and B adjusted for A (A + B "
        "against A).",
        "Verifica il modello intero contro la sola intercetta, A aggiustato per B (A + B contro B) e B aggiustato per "
        "A (A + B contro A)."),
    "note.model.A + B + A×B": (
        "Tests the whole model against the intercept and the interaction A×B against A + B. Main effects are not "
        "tested in this model: their meaning depends on the interaction. Every combination of the two factors needs "
        "at least one row.",
        "Verifica il modello intero contro la sola intercetta e l’interazione A×B contro A + B. Gli effetti principali "
        "non sono verificati in questo modello: il loro significato dipende dall’interazione. Ogni combinazione dei due "
        "fattori deve avere almeno una riga."),
    "note.permutation": (
        "Freedman–Lane: for each test the residuals of the reduced model are permuted and added back to its fitted "
        "values, with the designs fixed. These are not the label permutations of the one-factor PERMANOVA. The p "
        "values rely on the exchangeability of those residuals, also when every permutation is enumerated.",
        "Freedman–Lane: per ogni test i residui del modello ridotto sono permutati e riaggiunti ai suoi valori "
        "previsti, con i disegni fissi. Non sono le permutazioni delle etichette della PERMANOVA a un fattore. I "
        "valori p dipendono dalla scambiabilità di quei residui, anche quando si enumerano tutte le permutazioni."),
    "note.Euclidean": ("Euclidean distances on the values as they are: a response with a larger unit weighs more.",
                       "Distanze euclidee sui valori così come sono: una risposta con un’unità più grande pesa di "
                       "più."),
    "note.Euclidean (standardized)": (
        "Each response is centred and divided by its SD (divisor N − 1) on the rows used, so the responses weigh the "
        "same. A constant response has no standardized value.",
        "Ogni risposta è centrata e divisa per la sua DS (divisore N − 1) sulle righe usate, così le risposte pesano "
        "allo stesso modo. Una risposta costante non ha valore standardizzato."),
    "note.p.Automatic": (
        "Exact when every permutation of the rows within the blocks fits the limit ({limit}), otherwise Monte Carlo "
        "with the permutations and the seed below; the result says which one was used.",
        "Esatto se tutte le permutazioni delle righe dentro i blocchi rientrano nel limite ({limit}), altrimenti "
        "Monte Carlo con le permutazioni e il seme qui sotto; il risultato indica quale è stato usato."),
    "note.p.Exact": (
        "Every permutation of the rows within the blocks, the identity once (at most {limit}): p = permutations with "
        "pseudo-F ≥ the observed one / all permutations.",
        "Tutte le permutazioni delle righe dentro i blocchi, l’identità una volta (al massimo {limit}): p = "
        "permutazioni con pseudo-F ≥ quella osservata / tutte le permutazioni."),
    "note.p.Monte Carlo": (
        "B random permutations from the given seed: the same recipe gives the same p. p = (extreme + 1) / (B + 1).",
        "B permutazioni casuali dal seme indicato: la stessa ricetta dà lo stesso p. p = (estreme + 1) / (B + 1)."),
    "preview.none": ("Choose the responses and two factors to see the design.",
                     "Scegli le risposte e due fattori per vedere il disegno."),
    "preview.rows": ("{used} of {total} rows used, {omitted} omitted.",
                     "{used} righe usate su {total}, {omitted} omesse."),
    "preview.cells": ("Rows per cell (A × B): {cells}", "Righe per cella (A × B): {cells}"),
    "preview.empty": ("Empty cells: {cells}", "Celle vuote: {cells}"),
    "preview.blocks": ("Blocks: {blocks}", "Blocchi: {blocks}"),
    "preview.no_block": ("No block: one set of {rows} exchangeable rows.",
                         "Nessun blocco: un unico insieme di {rows} righe scambiabili."),
    "preview.permutations": ("Permutations of the rows within the blocks: {count} (exact limit {limit}).",
                             "Permutazioni delle righe dentro i blocchi: {count} (limite per il test esatto "
                             "{limit})."),
    "preview.more": ("more than {limit}", "più di {limit}"),
    "preview.rows_of_block": ("{name} {count} rows", "{name} {count} righe"),
    "word.ok": ("OK", "OK"),
    "word.none": ("None", "Nessuno"),
    "word.residual_zero": ("p not computed: the full model fits every row exactly (residual SS = 0)",
                           "p non calcolato: il modello pieno riproduce esattamente ogni riga (SS residua = 0)"),
    "word.single": ("p not computed: the blocks allow no exchange of rows (only the identity permutation)",
                    "p non calcolato: i blocchi non permettono scambi di righe (solo la permutazione identica)"),
    "word.automatic_mc": ("Monte Carlo (automatic: too many permutations for the exact test)",
                          "Monte Carlo (automatico: troppe permutazioni per il test esatto)"),
    "word.automatic_exact": ("Exact (automatic)", "Esatto (automatico)"),
    "word.not_computed": ("Not computed", "Non calcolato"),
    "word.over": ("more than 2^53", "più di 2^53"),
    "word.cell": ("Cell", "Cella"),
    "word.block": ("Block", "Blocco"),
    "word.all_rows": ("All rows (no block)", "Tutte le righe (nessun blocco)"),
    "word.missing": ("missing", "mancante"),
    "word.excluded": ("excluded", "esclusa"),
    "word.text": ("not a number", "non numerica"),
    "word.infinite": ("not finite", "non finita"),
    "name.responses": ("Responses", "Risposte"),
    "name.factor_a": ("Factor A", "Fattore A"),
    "name.factor_b": ("Factor B", "Fattore B"),
    "name.model": ("Model", "Modello"),
}

ERRORS = {
    "choice": ("{field}: choose one of the listed options.", "{field}: scegli una delle opzioni elencate."),
    "whole": ("{field} must be a whole number from {low} to {high}.",
              "{field} deve essere un numero intero da {low} a {high}."),
    "column": ("Choose a column for {field}.", "Scegli una colonna per {field}."),
    "columns": ("{field}: tick at least two numeric columns.", "{field}: spunta almeno due colonne numeriche."),
    "exists": ('Choose an existing column for {field}: "{name}" is not in the worksheet.',
               'Scegli una colonna esistente per {field}: "{name}" non è nel foglio.'),
    "unique": ('Worksheet column names must be unique: "{name}" appears more than once.',
               'I nomi delle colonne del foglio devono essere univoci: "{name}" compare più volte.'),
    "twice": ('{field}: "{name}" is ticked twice.', '{field}: "{name}" è spuntata due volte.'),
    "many": ("{field}: at most {limit} columns; {count} are ticked.",
             "{field}: al massimo {limit} colonne; ne sono spuntate {count}."),
    "reused": ('{field}: "{name}" is also chosen in {other}.', '{field}: "{name}" è scelta anche in {other}.'),
    "rows": ("The factorial PERMANOVA reads up to {limit} rows; this worksheet has {count}.",
             "La PERMANOVA fattoriale legge fino a {limit} righe; questo foglio ne ha {count}."),
    "levels": ("{field}: the complete rows have {count} level; at least 2 are needed.",
               "{field}: le righe complete hanno {count} livello; ne servono almeno 2."),
    "confounded": (
        "The model is not estimable: {other} and {field} are confounded in the complete rows (rank {rank} instead of "
        "{columns}; the levels split into {groups} groups that never meet in a row). Choose factors that cross, or "
        "add rows that combine their levels.",
        "Il modello non è stimabile: {other} e {field} sono confusi nelle righe complete (rango {rank} invece di "
        "{columns}; i livelli si dividono in {groups} gruppi che non si incontrano mai in una riga). Scegli fattori che "
        "si incrociano o aggiungi righe che combinino i loro livelli."),
    "empty_cells": (
        "{field}: the model with interaction is not estimable. Empty cells (combinations of the two factors without "
        "complete rows): {count} ({cells}); its rank would be {rank} instead of {columns}. Choose the additive model "
        "A + B or add rows to those cells.",
        "{field}: il modello con interazione non è stimabile. Celle vuote (combinazioni dei due fattori senza righe "
        "complete): {count} ({cells}); il suo rango sarebbe {rank} invece di {columns}. Scegli il modello additivo "
        "A + B o aggiungi righe a quelle celle."),
    "no_residual": (
        "{field}: {n} complete rows and a model of rank {rank} leave no residual degree of freedom. Choose the "
        "additive model or add rows.",
        "{field}: {n} righe complete e un modello di rango {rank} non lasciano gradi di libertà residui. Scegli il "
        "modello additivo o aggiungi righe."),
    "total_zero": ("{field}: all the complete rows have the same values (total SS = 0): there is nothing to test.",
                   "{field}: tutte le righe complete hanno gli stessi valori (SS totale = 0): non c’è nulla da "
                   "verificare."),
    "constant_z": ('{field}: column "{name}" is constant on the rows used, so it has no standardized value. Choose '
                   'the Euclidean distance on the original values or leave the column out.',
                   '{field}: la colonna "{name}" è costante sulle righe usate e non ha valore standardizzato. Scegli '
                   'la distanza euclidea sui valori originali o togli la colonna.'),
    "columns_limit": ("{field}: the model needs {columns} design columns; the limit is {limit}.",
                      "{field}: il modello richiede {columns} colonne del disegno; il limite è {limit}."),
    "design_work": ("{field}: the designs need {work} operations (N · columns², every comparison); the limit is "
                    "{limit}.",
                    "{field}: i disegni richiedono {work} operazioni (N · colonne², per ogni confronto); il limite è "
                    "{limit}."),
    "exact_budget": ("{field}: {permutations} permutations of the rows within the blocks ({work} operations); the "
                     "exact test allows at most {limit} permutations and {limit_work} operations. Choose Monte Carlo "
                     "or Automatic.",
                     "{field}: {permutations} permutazioni delle righe dentro i blocchi ({work} operazioni); il test "
                     "esatto ammette al massimo {limit} permutazioni e {limit_work} operazioni. Scegli Monte Carlo o "
                     "Automatico."),
    "mc_budget": ("{field}: {work} operations with {n} rows; the limit is {limit}. Choose at most {most} "
                  "permutations.",
                  "{field}: {work} operazioni con {n} righe; il limite è {limit}. Scegli al massimo {most} "
                  "permutazioni."),
}

SHEETS = {
    "Factorial PERMANOVA model test": ("Factorial PERMANOVA model test", "PERMANOVA fattoriale: test del modello"),
    "Factorial PERMANOVA term tests": ("Factorial PERMANOVA term tests", "PERMANOVA fattoriale: test dei termini"),
    "Factorial PERMANOVA design": ("Factorial PERMANOVA design", "PERMANOVA fattoriale: disegno"),
    "Factorial PERMANOVA omitted rows": ("Factorial PERMANOVA omitted rows", "PERMANOVA fattoriale: omissioni"),
    "Factorial PERMANOVA settings": ("Factorial PERMANOVA settings", "PERMANOVA fattoriale: impostazioni"),
}

HEADERS = {
    "Model": ("Model", "Modello"), "Term": ("Term", "Termine"), "Full model": ("Full model", "Modello pieno"),
    "Reduced model": ("Reduced model", "Modello ridotto"), "N": ("N", "N"), "Df term": ("Df term", "Gdl termine"),
    "Df residual": ("Df residual", "Gdl residui"), "SS term": ("SS term", "SS termine"),
    "SS residual": ("SS residual", "SS residua"), "SS total": ("SS total", "SS totale"),
    "Pseudo-F": ("Pseudo-F", "Pseudo-F"),
    "R² (SS term / SS total)": ("R² (SS term / SS total)", "R² (SS termine / SS totale)"), "p": ("p", "p"),
    "p method": ("p method", "Metodo per p"), "Permutations": ("Permutations", "Permutazioni"),
    "Extreme permutations": ("Extreme permutations", "Permutazioni estreme"),
    "Monte Carlo SE": ("Monte Carlo SE", "ES Monte Carlo"), "Seed": ("Seed", "Seme"), "Status": ("Status", "Stato"),
    "Section": ("Section", "Sezione"), "Factor A level": ("Factor A level", "Livello del fattore A"),
    "Factor B level": ("Factor B level", "Livello del fattore B"), "Block": ("Block", "Blocco"),
    "Row permutations": ("Row permutations", "Permutazioni delle righe"),
    "Source row": ("Source row", "Riga di origine"), "Row identifier": ("Row identifier", "Identificativo"),
    "Reason": ("Reason", "Motivo"), "Setting": ("Setting", "Impostazione"), "Value": ("Value", "Valore"),
}

# Names and fixed sentences of the settings sheet (the engine writes the English, the result view shows Italian).
SETTINGS = {
    "Responses": "Risposte", "Factor A": "Fattore A", "Factor B": "Fattore B", "Model": "Modello",
    "Block": "Blocco", "Row identifier column": "Colonna dell’identificativo",
    "None (source rows)": "Nessuna (righe di origine)", "None": "Nessuno",
    "Cases used": "Casi usati",
    "One mask for every model: rows with a finite number in every response and a level of both factors (and of the "
    "block). A blank, excluded, non-numeric or non-finite value leaves the whole row out; it is listed in the omitted "
    "rows with its reason.":
        "Un’unica maschera per tutti i modelli: righe con un numero finito in ogni risposta e un livello di entrambi i "
        "fattori (e del blocco). Un valore vuoto, escluso, non numerico o non finito omette l’intera riga, che viene "
        "elencata fra le omissioni con il motivo.",
    "N": "N", "Omitted rows": "Righe omesse", "Levels of Factor A": "Livelli del fattore A",
    "Levels of Factor B": "Livelli del fattore B", "Blocks": "Blocchi", "Distance": "Distanza",
    "Euclidean": "Euclidea", "Euclidean (standardized)": "Euclidea (standardizzata)",
    "Standardization": "Standardizzazione",
    "(value − mean) / SD of each response, mean and SD (divisor N − 1) on the rows used":
        "(valore − media) / DS di ogni risposta, media e DS (divisore N − 1) sulle righe usate",
    "Definition": "Definizione", "d_ij = √Σ_k (x_ik − x_jk)²": "d_ij = √Σ_k (x_ik − x_jk)²",
    "Design": "Disegno",
    "Intercept and treatment coding (first level of each factor as reference); degrees of freedom are the ranks of "
    "the designs":
        "Intercetta e codifica a trattamento (il primo livello di ogni fattore come riferimento); i gradi di libertà "
        "sono i ranghi dei disegni",
    "Comparisons": "Confronti",
    "Additive model: omnibus (A + B against 1), A adjusted for B (A + B against B), B adjusted for A (A + B against "
    "A)":
        "Modello additivo: omnibus (A + B contro 1), A aggiustato per B (A + B contro B), B aggiustato per A (A + B "
        "contro A)",
    "Model with interaction: omnibus (A + B + A×B against 1) and A×B (against A + B); main effects are not tested in "
    "this model":
        "Modello con interazione: omnibus (A + B + A×B contro 1) e A×B (contro A + B); gli effetti principali non "
        "sono verificati in questo modello",
    "Sums of squares": "Somme dei quadrati",
    "SS term = ||(Q_full Q_fullᵀ − Q_reduced Q_reducedᵀ) Y||², SS residual = ||(I − Q_full Q_fullᵀ) Y||² of the full "
    "model, SS total = ||Y − Ȳ||²; adjusted sums of squares need not add up to the total":
        "SS termine = ||(Q_pieno Q_pienoᵀ − Q_ridotto Q_ridottoᵀ) Y||², SS residua = ||(I − Q_pieno Q_pienoᵀ) Y||² "
        "del modello pieno, SS totale = ||Y − Ȳ||²; le somme dei quadrati aggiustate possono non sommare al totale",
    "Calculation": "Calcolo",
    "Euclidean: from the N × responses matrix and QR factorizations of the designs, no N × N matrix":
        "Euclidea: dalla matrice N × risposte e dalle fattorizzazioni QR dei disegni, senza matrice N × N",
    "Pseudo-F": "Pseudo-F",
    "(SS term / Df term) / (SS residual / Df residual)": "(SS termine / Gdl termine) / (SS residua / Gdl residui)",
    "R²": "R²",
    "SS term / SS total (centred): the share of the total sum of squares, not a partial R²":
        "SS termine / SS totale (centrata): la quota della somma dei quadrati totale, non un R² parziale",
    "Permutation method": "Metodo di permutazione",
    "Freedman–Lane: the residuals of the reduced model are permuted and added back to its fitted values; the design "
    "matrices and their ranks stay fixed. These are not the permutations of the labels used by the one-factor "
    "PERMANOVA":
        "Freedman–Lane: i residui del modello ridotto sono permutati e riaggiunti ai suoi valori previsti; le matrici "
        "del disegno e i loro ranghi restano fissi. Non sono le permutazioni delle etichette usate dalla PERMANOVA a "
        "un fattore",
    "Exchangeability": "Scambiabilità",
    "Without a block: rows are permuted across all rows": "Senza blocco: le righe sono permutate fra tutte le righe",
    "Within blocks: rows are permuted only within each block; the block defines the exchangeable rows and is not a "
    "term of the model":
        "Dentro i blocchi: le righe sono permutate solo dentro ciascun blocco; il blocco definisce le righe "
        "scambiabili e non è un termine del modello",
    "Validity": "Validità",
    "The p values rely on the exchangeability of the residuals of the reduced model, also when every permutation is "
    "enumerated: they are approximate, exact only in special cases":
        "I valori p dipendono dalla scambiabilità dei residui del modello ridotto, anche quando si enumerano tutte le "
        "permutazioni: sono approssimati, esatti solo in casi particolari",
    "P value (choice)": "Valore p (scelta)", "Automatic": "Automatico", "Exact": "Esatto", "Monte Carlo": "Monte Carlo",
    "Row permutations": "Permutazioni delle righe",
    "Tail rule": "Regola della coda",
    "pseudo-F ≥ observed − 1e-10 · max(1, observed); the identity permutation is counted in the exact test":
        "pseudo-F ≥ osservata − 1e-10 · max(1, osservata); la permutazione identica è contata nel test esatto",
    "Tie tolerance": "Tolleranza dei pareggi", "relative 1e-10": "relativa 1e-10",
    "Permutations": "Permutazioni", "Seed": "Seme", "p calculation": "Calcolo di p",
    "p = extreme permutations / all permutations of the rows within the blocks, the identity included once":
        "p = permutazioni estreme / tutte le permutazioni delle righe dentro i blocchi, l’identità inclusa una volta",
    "Random generator": "Generatore casuale",
    "numpy Generator(PCG64(seed)), a new one for each comparison; each permutation draws random(N) keys and orders the "
    "rows of each block by them":
        "numpy Generator(PCG64(seed)), uno nuovo per ogni confronto; ogni permutazione estrae random(N) chiavi e ordina "
        "le righe di ciascun blocco secondo le chiavi",
    "p = (extreme + 1) / (B + 1), B random permutations within the blocks":
        "p = (estreme + 1) / (B + 1), B permutazioni casuali dentro i blocchi",
    "Monte Carlo uncertainty": "Incertezza Monte Carlo",
    "SE = √(p̂(1 − p̂)/B) with p̂ = extreme / B": "ES = √(p̂(1 − p̂)/B) con p̂ = estreme / B",
    "Residual of 0": "Residuo nullo",
    "Residual SS ≤ 1e-12 · SS total: pseudo-F and p are not computed":
        "SS residua ≤ 1e-12 · SS totale: pseudo-F e p non vengono calcolati",
    "Dispersion": "Dispersione",
    "A difference in dispersion between groups can also make pseudo-F large: check it with Principal coordinates and "
    "PERMDISP":
        "Anche una differenza di dispersione fra i gruppi può rendere grande la pseudo-F: verificala con Coordinate "
        "principali e PERMDISP",
    "Not included": "Non incluso",
    "Bray–Curtis and other non-Euclidean distances, random or nested factors, covariates and pairwise comparisons":
        "Bray–Curtis e altre distanze non euclidee, fattori casuali o annidati, covariate e confronti a coppie",
    "Limits": "Limiti",
    "Reference": "Riferimento",
}

LIMITS = ("At most {rows} rows and {columns} design columns; N · columns² over the comparisons ≤ {design}; "
          "permutations · N · rank · responses over the comparisons ≤ {work}; exact at most {exact} permutations. "
          "A larger calculation is refused, never subsampled.",
          "Al massimo {rows} righe e {columns} colonne del disegno; N · colonne² sui confronti ≤ {design}; "
          "permutazioni · N · rango · risposte sui confronti ≤ {work}; esatto al massimo {exact} permutazioni. Un "
          "calcolo più grande viene rifiutato, mai sottocampionato.")

PREFIX = "pfact."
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
