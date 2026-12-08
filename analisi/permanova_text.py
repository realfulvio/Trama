"""English and Italian text of PERMANOVA: captions, notes, result words and messages.

A leaf module (it imports nothing from Trama), so the engine takes its messages from here and ``i18n`` merges the
catalogs without a cycle. The engine raises the English text; ``translate_message`` with the prefix
``permanova.error.`` shows it in the active language. ``{field}`` and ``{other}`` are canonical field names (the dialog
shows their captions); every other placeholder is a worksheet value or a number copied literally. Recipes, sheets and
columns stay English.
"""

INTERFACE = {
    "method": ("PERMANOVA", "PERMANOVA"),
    "menu": ("PERMANOVA…", "PERMANOVA…"),
    "tab.data": ("Data", "Dati"),
    "tab.options": ("Options", "Opzioni"),
    "field.responses": ("Responses", "Risposte"),
    "field.factor": ("Factor", "Fattore"),
    "field.block": ("Block (optional)", "Blocco (facoltativo)"),
    "field.id": ("Row identifier (optional)", "Identificativo di riga (facoltativo)"),
    "field.distance": ("Distance", "Distanza"),
    "field.p_value": ("P value", "Valore p"),
    "field.permutations": ("Permutations", "Permutazioni"),
    "field.seed": ("Seed", "Seme"),
    "choice.euclidean": ("Euclidean", "Euclidea"),
    "choice.standardized": ("Euclidean (standardized)", "Euclidea (standardizzata)"),
    "choice.bray": ("Bray–Curtis", "Bray–Curtis"),
    "choice.automatic": ("Automatic", "Automatico"),
    "choice.exact": ("Exact", "Esatto"),
    "choice.monte_carlo": ("Monte Carlo", "Monte Carlo"),
    "caption.none": ("None", "Nessuno"),
    "caption.missing_column": ("{column} (missing)", "{column} (mancante)"),
    "note.data": (
        "One row per unit. Tick at least two numeric response columns (their order is kept) and choose the factor "
        "that defines the groups. A row with a blank, excluded or non-numeric response, or without a factor (or block) "
        "level, is left out and listed with its reason.",
        "Una riga per unità. Spunta almeno due colonne numeriche di risposta (l’ordine viene conservato) e scegli il "
        "fattore che definisce i gruppi. Una riga con una risposta vuota, esclusa o non numerica, o senza livello del "
        "fattore (o del blocco), viene omessa ed elencata con il motivo."),
    "note.block": (
        "The block only defines which rows are exchangeable: the factor labels are permuted within each block and the "
        "count of each group within each block is kept. The block is not a term of the model.",
        "Il blocco definisce solo quali righe sono scambiabili: le etichette del fattore sono permutate dentro ciascun "
        "blocco e la numerosità di ogni gruppo dentro ciascun blocco resta la stessa. Il blocco non è un termine del "
        "modello."),
    "note.no_block": (
        "Without a block every row is exchangeable: the factor labels are permuted across all rows.",
        "Senza blocco tutte le righe sono scambiabili: le etichette del fattore sono permutate fra tutte le righe."),
    "note.dispersion": (
        "A difference in dispersion between groups can also make pseudo-F large: PERMANOVA does not separate a shift "
        "of the centroids from a difference in spread.",
        "Anche una differenza di dispersione fra i gruppi può rendere grande la pseudo-F: la PERMANOVA non separa uno "
        "spostamento dei centroidi da una diversa variabilità."),
    "note.Euclidean": ("Euclidean distances on the values as they are: a response with a larger unit weighs more.",
                       "Distanze euclidee sui valori così come sono: una risposta con un’unità più grande pesa di "
                       "più."),
    "note.Euclidean (standardized)": (
        "Each response is centred and divided by its SD (divisor N − 1) on the rows used, so the responses weigh the "
        "same. A constant response has no standardized value.",
        "Ogni risposta è centrata e divisa per la sua DS (divisore N − 1) sulle righe usate, così le risposte pesano "
        "allo stesso modo. Una risposta costante non ha valore standardizzato."),
    "note.Bray–Curtis": (
        "Bray–Curtis dissimilarity Σ|x − y| / Σ(x + y) on the original values, which must not be negative; two rows "
        "whose values are all 0 have no dissimilarity.",
        "Dissimilarità di Bray–Curtis Σ|x − y| / Σ(x + y) sui valori originali, che non devono essere negativi; due "
        "righe con tutti i valori a 0 non hanno dissimilarità."),
    "note.p.Automatic": (
        "Exact when every distinct assignment of the labels fits the limit, otherwise Monte Carlo with the "
        "permutations and the seed below; the result says which one was used.",
        "Esatto se tutte le assegnazioni distinte delle etichette rientrano nel limite, altrimenti Monte Carlo con le "
        "permutazioni e il seme qui sotto; il risultato indica quale è stato usato."),
    "note.p.Exact": (
        "Every distinct assignment of the labels, the observed one included: p = assignments with pseudo-F ≥ the "
        "observed one / all assignments.",
        "Tutte le assegnazioni distinte delle etichette, compresa quella osservata: p = assegnazioni con pseudo-F ≥ "
        "quella osservata / tutte le assegnazioni."),
    "note.p.Monte Carlo": (
        "B random permutations from the given seed: the same recipe gives the same p. p = (extreme + 1) / (B + 1).",
        "B permutazioni casuali dal seme indicato: la stessa ricetta dà lo stesso p. p = (estreme + 1) / (B + 1)."),
    "hint.plan": ("{n} complete rows, {groups} groups, {blocks}: {assignments} distinct assignments of the labels.",
                  "{n} righe complete, {groups} gruppi, {blocks}: {assignments} assegnazioni distinte delle "
                  "etichette."),
    "hint.blocks": ("{count} blocks", "{count} blocchi"),
    "hint.no_block": ("no block", "nessun blocco"),
    "hint.more": ("more than {limit}", "più di {limit}"),
    "word.ok": ("OK", "OK"),
    "word.none": ("None", "Nessuno"),
    "word.total_zero": ("Not estimable: all rows used are identical (total SS = 0)",
                        "Non stimabile: le righe usate sono tutte identiche (SS totale = 0)"),
    "word.residual_zero": ("p not computed: the rows are identical within every group (residual SS = 0)",
                           "p non calcolato: le righe sono identiche dentro ogni gruppo (SS residua = 0)"),
    "word.single": ("p not computed: the labels have a single distinct assignment (no informative permutation)",
                    "p non calcolato: le etichette hanno una sola assegnazione distinta (nessuna permutazione "
                    "informativa)"),
    "word.automatic_mc": ("Monte Carlo (automatic: too many assignments for the exact test)",
                          "Monte Carlo (automatico: troppe assegnazioni per il test esatto)"),
    "word.automatic_exact": ("Exact (automatic)", "Esatto (automatico)"),
    "word.not_computed": ("Not computed", "Non calcolato"),
    "word.over": ("more than 2^53", "più di 2^53"),
    "word.groups": ("Groups", "Gruppi"),
    "word.residual": ("Residual", "Residuo"),
    "word.total": ("Total", "Totale"),
    "word.missing": ("missing", "mancante"),
    "word.excluded": ("excluded", "esclusa"),
    "word.text": ("not a number", "non numerica"),
    "word.infinite": ("not finite", "non finita"),
    "name.responses": ("Responses", "Risposte"),
    "name.factor": ("Factor", "Fattore"),
    "name.p_value": ("P value", "Valore p"),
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
    "rows": ("PERMANOVA reads up to {limit} rows; this worksheet has {count}.",
             "La PERMANOVA legge fino a {limit} righe; questo foglio ne ha {count}."),
    "levels": ("{field}: the complete rows have {count} level; at least 2 are needed.",
               "{field}: le righe complete hanno {count} livello; ne servono almeno 2."),
    "residual_df": ("{field}: {n} complete rows and {groups} groups leave no residual degree of freedom; each group "
                    "needs more rows.",
                    "{field}: {n} righe complete e {groups} gruppi non lasciano gradi di libertà residui; servono più "
                    "righe per gruppo."),
    "constant_z": ('{field}: column "{name}" is constant on the rows used, so it has no standardized value. Choose '
                   'the Euclidean distance on the original values or leave the column out.',
                   '{field}: la colonna "{name}" è costante sulle righe usate e non ha valore standardizzato. '
                   'Scegli la '
                   'distanza euclidea sui valori originali o togli la colonna.'),
    "negative": ("{field}: Bray–Curtis needs values that are not negative; {count} rows have a negative value "
                 "(source rows {rows}).",
                 "{field}: Bray–Curtis richiede valori non negativi; {count} righe hanno un valore negativo (righe di "
                 "origine {rows})."),
    "zero_rows": ("{field}: Bray–Curtis has no dissimilarity between two rows whose values are all 0; {count} rows "
                  "are all 0 (source rows {rows}).",
                  "{field}: Bray–Curtis non ha dissimilarità fra due righe con tutti i valori a 0; {count} righe "
                  "sono tutte a 0 (righe di origine {rows})."),
    "bray_rows": ("{field}: Bray–Curtis keeps an N × N matrix of squared distances: at most {limit} rows; these data "
                  "have {n}. Use the Euclidean distance or fewer rows: nothing is subsampled automatically.",
                  "{field}: Bray–Curtis tiene una matrice N × N dei quadrati delle distanze: al massimo {limit} righe; "
                  "questi dati ne hanno {n}. Usa la distanza euclidea o meno righe: niente viene sottocampionato in "
                  "automatico."),
    "bray_work": ("{field}: the distances need {work} operations (N² · responses); the limit is {limit}.",
                  "{field}: le distanze richiedono {work} operazioni (N² · risposte); il limite è {limit}."),
    "exact_budget": ("{field}: {assignments} distinct assignments of the labels ({work} operations); the exact test "
                     "allows at most {limit} assignments and {limit_work} operations. Choose Monte Carlo or Automatic.",
                     "{field}: {assignments} assegnazioni distinte delle etichette ({work} operazioni); il test "
                     "esatto ammette al massimo {limit} assegnazioni e {limit_work} operazioni. Scegli Monte Carlo o "
                     "Automatico."),
    "mc_budget": ("{field}: {work} operations with {n} rows; the limit is {limit}. Choose at most {most} "
                  "permutations.",
                  "{field}: {work} operazioni con {n} righe; il limite è {limit}. Scegli al massimo {most} "
                  "permutazioni."),
}

SHEETS = {
    "PERMANOVA": ("PERMANOVA", "PERMANOVA"),
    "PERMANOVA table": ("PERMANOVA table", "PERMANOVA: tabella"),
    "PERMANOVA groups": ("PERMANOVA groups", "PERMANOVA: gruppi"),
    "PERMANOVA blocks": ("PERMANOVA blocks", "PERMANOVA: blocchi"),
    "PERMANOVA omitted rows": ("PERMANOVA omitted rows", "PERMANOVA: righe omesse"),
    "PERMANOVA settings": ("PERMANOVA settings", "PERMANOVA: impostazioni"),
}

HEADERS = {
    "Factor": ("Factor", "Fattore"), "Block": ("Block", "Blocco"), "Distance": ("Distance", "Distanza"),
    "N": ("N", "N"), "Omitted rows": ("Omitted rows", "Righe omesse"), "Groups": ("Groups", "Gruppi"),
    "Blocks": ("Blocks", "Blocchi"), "Pseudo-F": ("Pseudo-F", "Pseudo-F"), "R²": ("R²", "R²"), "p": ("p", "p"),
    "p method": ("p method", "Metodo per p"), "Distinct assignments": ("Distinct assignments", "Assegnazioni distinte"),
    "Permutations": ("Permutations", "Permutazioni"),
    "Extreme permutations": ("Extreme permutations", "Permutazioni estreme"),
    "Monte Carlo SE": ("Monte Carlo SE", "ES Monte Carlo"), "Seed": ("Seed", "Seme"), "Status": ("Status", "Stato"),
    "Source": ("Source", "Fonte"), "Df": ("Df", "Gdl"), "Sum of squares": ("Sum of squares", "Somma dei quadrati"),
    "Mean square": ("Mean square", "Media dei quadrati"), "Group": ("Group", "Gruppo"),
    "Group counts": ("Group counts", "Numerosità per gruppo"),
    "Source row": ("Source row", "Riga di origine"), "Row identifier": ("Row identifier", "Identificativo"),
    "Reason": ("Reason", "Motivo"), "Setting": ("Setting", "Impostazione"), "Value": ("Value", "Valore"),
}

# Names and fixed sentences of the settings sheet (the engine writes the English, the result view shows Italian).
SETTINGS = {
    "Responses": "Risposte", "Factor": "Fattore", "Block": "Blocco",
    "Row identifier column": "Colonna dell’identificativo",
    "None (source rows)": "Nessuna (righe di origine)", "None": "Nessuno",
    "Cases used": "Casi usati",
    "Rows with a finite number in every response and a level of the factor (and of the block). A blank, excluded, "
    "non-numeric or non-finite value leaves the whole row out; it is listed in the omitted rows with its reason.":
        "Righe con un numero finito in ogni risposta e un livello del fattore (e del blocco). Un valore vuoto, "
        "escluso, "
        "non numerico o non finito omette l’intera riga, che viene elencata fra le righe omesse con il motivo.",
    "N": "N", "Omitted rows": "Righe omesse", "Groups": "Gruppi", "Blocks": "Blocchi", "Distance": "Distanza",
    "Euclidean": "Euclidea", "Euclidean (standardized)": "Euclidea (standardizzata)", "Bray–Curtis": "Bray–Curtis",
    "Standardization": "Standardizzazione",
    "(value − mean) / SD of each response, mean and SD (divisor N − 1) on the rows used":
        "(valore − media) / DS di ogni risposta, media e DS (divisore N − 1) sulle righe usate",
    "Definition": "Definizione",
    "d_ij = √Σ_k (x_ik − x_jk)²": "d_ij = √Σ_k (x_ik − x_jk)²",
    "d_ij = Σ_k |x_ik − x_jk| / Σ_k (x_ik + x_jk), original values not negative":
        "d_ij = Σ_k |x_ik − x_jk| / Σ_k (x_ik + x_jk), valori originali non negativi",
    "Sums of squares": "Somme dei quadrati",
    "One factor from the squared distances: SS total = Σ_{i<j} d_ij² / N, SS residual = Σ_groups Σ_{i<j in the "
    "group} d_ij² / n_group, SS groups = SS total − SS residual":
        "Un fattore dai quadrati delle distanze: SS totale = Σ_{i<j} d_ij² / N, SS residua = Σ_gruppi Σ_{i<j nel "
        "gruppo} d_ij² / n_gruppo, SS gruppi = SS totale − SS residua",
    "Calculation": "Calcolo",
    "Euclidean: the same sums from the group centroids, no N × N matrix":
        "Euclidea: le stesse somme dai centroidi dei gruppi, senza matrice N × N",
    "Bray–Curtis: one N × N matrix of squared distances, kept for the permutations and reused when only the "
    "permutations or the seed change":
        "Bray–Curtis: una matrice N × N dei quadrati delle distanze, tenuta per le permutazioni e riusata quando "
        "cambiano solo le permutazioni o il seme",
    "Pseudo-F": "Pseudo-F",
    "(SS groups / (groups − 1)) / (SS residual / (N − groups)); R² = SS groups / SS total":
        "(SS gruppi / (gruppi − 1)) / (SS residua / (N − gruppi)); R² = SS gruppi / SS totale",
    "Exchangeability": "Scambiabilità",
    "Without a block: the factor labels are permuted across all rows":
        "Senza blocco: le etichette del fattore sono permutate fra tutte le righe",
    "Within blocks: the factor labels are permuted only within each block, keeping the count of each group in each "
    "block; the block defines the exchangeable rows and is not a term of the model":
        "Dentro i blocchi: le etichette del fattore sono permutate solo dentro ciascun blocco, mantenendo la "
        "numerosità di ogni gruppo in ogni blocco; il blocco definisce le righe scambiabili e non è un termine del "
        "modello",
    "P value (choice)": "Valore p (scelta)", "p calculation": "Calcolo di p", "Automatic": "Automatico",
    "Exact": "Esatto", "Monte Carlo": "Monte Carlo",
    "p method": "Metodo per p",
    "Distinct assignments": "Assegnazioni distinte",
    "Tail rule": "Regola della coda",
    "pseudo-F ≥ observed, ties included; the observed assignment is counted":
        "pseudo-F ≥ osservata, pareggi inclusi; l’assegnazione osservata viene contata",
    "Tie tolerance": "Tolleranza dei pareggi",
    "p = extreme assignments / distinct assignments; every distinct assignment of the labels within the blocks, the "
    "observed one included":
        "p = assegnazioni estreme / assegnazioni distinte; tutte le assegnazioni distinte delle etichette dentro i "
        "blocchi, compresa quella osservata",
    "p = (extreme + 1) / (B + 1), B random permutations within the blocks":
        "p = (estreme + 1) / (B + 1), B permutazioni casuali dentro i blocchi",
    "Permutations": "Permutazioni", "Seed": "Seme", "Random generator": "Generatore casuale",
    "numpy Generator(PCG64(seed)); each permutation draws random(N) keys and orders the labels of each block by "
    "their keys":
        "numpy Generator(PCG64(seed)); ogni permutazione estrae random(N) chiavi e ordina le etichette di ciascun "
        "blocco secondo le chiavi",
    "Monte Carlo uncertainty": "Incertezza Monte Carlo",
    "SE = √(p̂(1 − p̂)/B) with p̂ = extreme / B": "ES = √(p̂(1 − p̂)/B) con p̂ = estreme / B",
    "Dispersion": "Dispersione",
    "A difference in dispersion between groups can also make pseudo-F large: PERMANOVA does not separate a shift of "
    "the centroids from a difference in spread":
        "Anche una differenza di dispersione fra i gruppi può rendere grande la pseudo-F: la PERMANOVA non separa uno "
        "spostamento dei centroidi da una diversa variabilità",
    "Not included": "Non incluso",
    "Dispersion test (PERMDISP), pairwise comparisons and designs with more than one factor":
        "Test della dispersione (PERMDISP), confronti a coppie e disegni con più di un fattore",
    "Limits": "Limiti",
    "Reference": "Riferimento",
}

LIMITS = ("Euclidean permutations · N · responses ≤ {euclid}; Bray–Curtis N ≤ {bray_rows}, N² · responses ≤ "
          "{bray_work} and permutations · N² · groups ≤ {bray_perm}; exact at most {exact} assignments. A larger "
          "calculation is refused, never subsampled.",
          "Euclidea permutazioni · N · risposte ≤ {euclid}; Bray–Curtis N ≤ {bray_rows}, N² · risposte ≤ "
          "{bray_work} e permutazioni · N² · gruppi ≤ {bray_perm}; esatto al massimo {exact} assegnazioni. Un "
          "calcolo più grande viene rifiutato, mai sottocampionato.")

PREFIX = "permanova."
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
