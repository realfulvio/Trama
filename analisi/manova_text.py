"""English and Italian text of the MANOVA: captions, notes, result words, settings and messages.

A leaf module (it imports nothing from Trama), so the engine takes its messages from here and ``i18n`` merges the
catalogs without a cycle. The engine raises the English text; ``translate_message`` with the prefix ``manova.error.``
shows it in the active language. ``{field}`` is a canonical field name (the dialog shows its caption); every other
placeholder is a worksheet value or a number copied literally. Recipes, sheets and columns stay English.
"""

INTERFACE = {
    "method": ("MANOVA", "MANOVA"),
    "menu": ("MANOVA…", "MANOVA…"),
    "tab.data": ("Data", "Dati"),
    "tab.model": ("Model", "Modello"),
    "field.responses": ("Responses (in order)", "Risposte (in ordine)"),
    "field.factor_a": ("Factor A", "Fattore A"),
    "field.factor_b": ("Factor B (optional)", "Fattore B (facoltativo)"),
    "label.factor_b": ("Factor B", "Fattore B"),  # the recipe field name, shown where a recipe is listed
    "field.interaction": ("Interaction A × B", "Interazione A × B"),
    "field.covariates": ("Covariates (optional, up to 2)", "Covariate (facoltative, fino a 2)"),
    "field.id": ("Row identifier (optional)", "Identificativo di riga (facoltativo)"),
    "field.statistic": ("Test statistic", "Statistica del test"),
    "field.matrices": ("E and H matrices", "Matrici E e H"),
    "choice.pillai": ("Pillai–Bartlett trace", "Traccia di Pillai–Bartlett"),
    "choice.wilks": ("Wilks' lambda", "Lambda di Wilks"),
    "choice.hotelling": ("Hotelling–Lawley trace", "Traccia di Hotelling–Lawley"),
    "choice.roy": ("Roy's largest root", "Radice massima di Roy"),
    "choice.all": ("All four statistics", "Tutte e quattro le statistiche"),
    "choice.matrices_off": ("Not shown", "Non mostrate"),
    "choice.matrices_sscp": ("Sums of squares and products", "Somme dei quadrati e dei prodotti"),
    "choice.matrices_df": ("Divided by their degrees of freedom", "Divise per i loro gradi di libertà"),
    "caption.none": ("None", "Nessuno"),
    "caption.missing_column": ("{column} (missing)", "{column} (mancante)"),
    "order.up": ("Up", "Su"),
    "order.down": ("Down", "Giù"),
    "note.data": (
        "One row per observation. Tick 2 to 10 numeric responses: the tables keep the order of this list. A row "
        "enters the analysis when every chosen field is valid: a blank, excluded, non-numeric or non-finite cell "
        "leaves the row out, and the Omitted rows sheet lists it with its reason. The row identifier only helps to "
        "find rows again. View filters change only the rows shown; the analysis reads the whole worksheet and its "
        "exclusions.",
        "Una riga per osservazione. Spunta da 2 a 10 risposte numeriche: le tabelle seguono l’ordine di questo "
        "elenco. Una riga entra nell’analisi quando ogni campo scelto è valido: una cella vuota, esclusa, non "
        "numerica o non finita la scarta, e il foglio Righe omesse la elenca con il motivo. L’identificativo serve "
        "solo a ritrovare le righe. I filtri di vista cambiano solo le righe mostrate; l’analisi legge tutto il "
        "foglio e le sue esclusioni."),
    "note.model": (
        "Fixed factors with sum-to-zero contrasts and additive covariates centred on the mean of the rows used. "
        "Each term is tested partially: the full model against the same model without the columns of that term, "
        "with every other column unchanged (also when the model has the interaction). Independent observations "
        "only: no repeated measures, random effects or post hoc tests.",
        "Fattori fissi con contrasti a somma zero e covariate additive centrate sulla media delle righe usate. "
        "Ogni termine ha un test parziale: il modello completo contro lo stesso modello senza le colonne di quel "
        "termine, con tutte le altre colonne invariate (anche quando il modello ha l’interazione). Solo "
        "osservazioni indipendenti: niente misure ripetute, effetti casuali o test post hoc."),
    "note.interaction": (
        "With two factors the interaction is an explicit choice. Every combination of levels then needs at least "
        "one complete row.",
        "Con due fattori l’interazione è una scelta esplicita. In quel caso ogni combinazione di livelli deve avere "
        "almeno una riga completa."),
    "note.statistic": (
        "Pillai–Bartlett is the default and the most robust of the four. All four come from the same fit: changing "
        "the statistic shown, or how the matrices are shown, does not fit the model again. F is the usual "
        "approximation; for Roy with more than one degree of freedom it is an upper bound, so its p is a lower "
        "bound.",
        "Pillai–Bartlett è la scelta predefinita e la più robusta delle quattro. Tutte e quattro vengono dallo "
        "stesso adattamento: cambiare la statistica mostrata, o come si mostrano le matrici, non riadatta il "
        "modello. F è l’approssimazione consueta; per Roy con più di un grado di libertà è un limite superiore, "
        "quindi il suo p è un limite inferiore."),
    "note.matrices": (
        "E is the residual matrix of the full model, H the matrix of each term. Both are in the units of the "
        "responses (entry i, j in unit i × unit j); a unit is read from the column name, as in \"Weight (kg)\".",
        "E è la matrice residua del modello completo, H la matrice di ciascun termine. Sono entrambe nelle unità "
        "delle risposte (elemento i, j in unità i × unità j); l’unità si legge dal nome della colonna, come in "
        "\"Peso (kg)\"."),
    "preview.none": ("Choose the responses and Factor A to see which rows enter the analysis.",
                     "Scegli le risposte e il fattore A per vedere quali righe entrano nell’analisi."),
    "preview.rows": ("{used} of {total} rows enter the analysis; {omitted} omitted.",
                     "{used} righe su {total} entrano nell’analisi; {omitted} omesse."),
    "preview.cells": ("Cells: {cells}.", "Celle: {cells}."),
    "preview.empty": ("Combinations with no complete row: {cells}.",
                      "Combinazioni senza righe complete: {cells}."),
    "preview.first": ("First omitted rows: {rows}.", "Prime righe omesse: {rows}."),
    "preview.model": ("Model: {terms}. {responses} responses.", "Modello: {terms}. {responses} risposte."),
}

ERRORS = {
    "choice": ("{field}: choose one of the listed options.", "{field}: scegli una delle opzioni elencate."),
    "flag": ("{field} must be on or off.", "{field} deve essere attivo o disattivo."),
    "list": ("{field} must be a list of worksheet columns.", "{field} deve essere un elenco di colonne del foglio."),
    "responses": ("Tick from 2 to 10 response columns for {field}; {count} ticked.",
                  "Spunta da 2 a 10 colonne di risposta in {field}; ne sono spuntate {count}."),
    "covariates": ("Choose at most 2 covariates for {field}; {count} chosen.",
                   "Scegli al massimo 2 covariate in {field}; ne sono scelte {count}."),
    "factor": ("Choose a column for {field}.", "Scegli una colonna per {field}."),
    "exists": ('Choose an existing column for {field}: "{name}" is not in the worksheet.',
               'Scegli una colonna esistente per {field}: "{name}" non è nel foglio.'),
    "unique": ('Worksheet column names must be unique: "{name}" appears more than once.',
               'I nomi delle colonne del foglio devono essere univoci: "{name}" compare più volte.'),
    "duplicate": ('{field}: "{name}" is chosen twice.', '{field}: "{name}" è scelta due volte.'),
    "reused": ('{field}: "{name}" is already used in {other}.', '{field}: "{name}" è già usata in {other}.'),
    "rows": ("The MANOVA reads up to {limit} rows; this worksheet has {count}.",
             "La MANOVA legge fino a {limit} righe; questo foglio ne ha {count}."),
    "no_rows": ("{field}: no row has every chosen field valid ({count} rows read). See which cell is missing in "
                "each row.",
                "{field}: nessuna riga ha tutti i campi scelti validi ({count} righe lette). Controlla quale cella "
                "manca in ogni riga."),
    "levels": ('{field}: "{name}" needs at least two levels with complete rows; it has {count} ({levels}). '
               'Levels whose rows are all omitted: {dropped}.',
               '{field}: "{name}" deve avere almeno due livelli con righe complete; ne ha {count} ({levels}). '
               'Livelli con tutte le righe omesse: {dropped}.'),
    "many_levels": ('{field}: "{name}" has {count} levels with complete rows; the MANOVA accepts up to {limit}.',
                    '{field}: "{name}" ha {count} livelli con righe complete; la MANOVA ne accetta fino a {limit}.'),
    "empty_cells": ("{field}: these combinations have no complete row, so the interaction cannot be estimated: "
                    "{cells}. Untick the interaction or complete those cells.",
                    "{field}: queste combinazioni non hanno righe complete, quindi l’interazione non si può stimare: "
                    "{cells}. Togli l’interazione o completa quelle celle."),
    "disconnected": ("{field}: the levels of the two factors are not connected on the complete rows, so their "
                     "effects cannot be separated (combinations with no complete row: {cells}).",
                     "{field}: sulle righe complete i livelli dei due fattori non sono collegati, quindi i loro "
                     "effetti non si possono separare (combinazioni senza righe complete: {cells})."),
    "covariate_constant": ('{field}: "{name}" is constant on the {count} complete rows.',
                           '{field}: "{name}" è costante sulle {count} righe complete.'),
    "covariate_rank": ('{field}: "{name}" is a linear combination of the factors and of the other covariates on the '
                       'complete rows; the design is not estimable.',
                       '{field}: "{name}" è combinazione lineare dei fattori e delle altre covariate sulle righe '
                       'complete; il disegno non è stimabile.'),
    "response_constant": ('{field}: "{name}" is constant on the {count} complete rows.',
                          '{field}: "{name}" è costante sulle {count} righe complete.'),
    "residual_df": ("{field}: {rows} complete rows and {columns} model columns leave {df} residual degrees of "
                    "freedom; {responses} responses need at least {needed}.",
                    "{field}: {rows} righe complete e {columns} colonne del modello lasciano {df} gradi di libertà "
                    "residui; {responses} risposte ne richiedono almeno {needed}."),
    "collinear": ("{field}: the responses {names} are linearly dependent after the model (relative residual size "
                  "{size}), so E is singular and no test is possible. Leave out one of them.",
                  "{field}: le risposte {names} sono linearmente dipendenti dopo il modello (dimensione relativa del "
                  "residuo {size}), quindi E è singolare e non si può fare alcun test. Togline una."),
    "explained": ('{field}: "{name}" is fitted exactly by the model (relative residual size {size}), so E is '
                  'singular and no test is possible.',
                  '{field}: "{name}" è descritta esattamente dal modello (dimensione relativa del residuo {size}), '
                  'quindi E è singolare e non si può fare alcun test.'),
    "work": ("{field}: {rows} rows and {columns} model columns exceed the MANOVA work limit; use fewer levels or "
             "rows.",
             "{field}: {rows} righe e {columns} colonne del modello superano il limite di lavoro della MANOVA; usa "
             "meno livelli o meno righe."),
}

SHEETS = {
    "MANOVA tests": ("MANOVA tests", "MANOVA: test multivariati"),
    "MANOVA cell statistics": ("MANOVA cell statistics", "MANOVA: medie e dispersione per cella"),
    "MANOVA matrices": ("MANOVA matrices", "MANOVA: matrici E e H"),
    "MANOVA omitted rows": ("MANOVA omitted rows", "MANOVA: righe omesse"),
    "MANOVA settings": ("MANOVA settings", "MANOVA: impostazioni"),
}

HEADERS = {
    "Term": ("Term", "Termine"), "Df": ("Df", "Gdl"), "Statistic": ("Statistic", "Statistica"),
    "Value": ("Value", "Valore"), "Approx. F": ("Approx. F", "F approssimata"),
    "Num df": ("Num df", "Gdl num."), "Den df": ("Den df", "Gdl den."), "p": ("p", "p"),
    "Note": ("Note", "Nota"),
    "Response": ("Response", "Risposta"), "n": ("n", "n"), "Mean": ("Mean", "Media"), "SD": ("SD", "DS"),
    "Matrix": ("Matrix", "Matrice"), "Unit": ("Unit", "Unità"),
    "Source row": ("Source row", "Riga di origine"), "Row identifier": ("Row identifier", "Identificativo"),
    "Reason": ("Reason", "Motivo"), "Setting": ("Setting", "Impostazione"),
}

# Fixed words of the result tables: statistic names, notes, cell labels, matrix names and reasons.
WORDS = {
    "Pillai": "Pillai", "Wilks": "Wilks", "Hotelling-Lawley": "Hotelling-Lawley", "Roy": "Roy",
    "Roy: F is an upper bound, p a lower bound": "Roy: F è un limite superiore, p un limite inferiore",
    "Not estimable: the denominator degrees of freedom are not positive":
        "Non stimabile: i gradi di libertà al denominatore non sono positivi",
    "Not estimable: the approximation is not defined for these degrees of freedom":
        "Non stimabile: l’approssimazione non è definita per questi gradi di libertà",
    "p below 5e-324, the smallest number a double can hold: shown as 0":
        "p sotto 5e-324, il più piccolo numero rappresentabile in doppia precisione: mostrato come 0",
    "All rows": "Tutte le righe",
    "E (residual)": "E (residua)",
    "missing": "vuota", "excluded": "esclusa", "not a number": "non numerica", "not finite": "non finita",
    "Pillai–Bartlett trace": "Traccia di Pillai–Bartlett", "Wilks' lambda": "Lambda di Wilks",
    "Hotelling–Lawley trace": "Traccia di Hotelling–Lawley", "Roy's largest root": "Radice massima di Roy",
    "All four statistics": "Tutte e quattro le statistiche",
    "Not shown": "Non mostrate", "Sums of squares and products": "Somme dei quadrati e dei prodotti",
    "Divided by their degrees of freedom": "Divise per i loro gradi di libertà",
}

# Names and fixed sentences of the settings sheet (the engine writes the English, the result view shows Italian).
SETTINGS = {
    "Responses": "Risposte", "Factor A": "Fattore A", "Factor B": "Fattore B", "Interaction A × B": "Interazione A × B",
    "Covariates": "Covariate", "Row identifier column": "Colonna dell’identificativo",
    "None": "Nessuno", "None (source rows)": "Nessuna (righe di origine)", "Yes": "Sì", "No": "No",
    "Model": "Modello", "Rows used": "Righe usate", "Omitted rows": "Righe omesse",
    "Model columns": "Colonne del modello", "Residual df": "Gdl residui",
    "Test type": "Tipo di test",
    "Partial test of each term: the full model against the model without the columns of that term, every other "
    "column fixed (also with the interaction). Sum-to-zero contrasts for the factors. This is the usual type III "
    "comparison.":
        "Test parziale di ogni termine: il modello completo contro il modello senza le colonne di quel termine, con "
        "tutte le altre colonne fisse (anche con l’interazione). Contrasti a somma zero per i fattori. È il consueto "
        "confronto di tipo III.",
    "Contrasts": "Contrasti",
    "Sum to zero: level j minus the last level, for each of the first L − 1 levels; interaction columns are the "
    "products of the factor columns.":
        "Somma zero: livello j meno l’ultimo livello, per ognuno dei primi L − 1 livelli; le colonne dell’interazione "
        "sono i prodotti delle colonne dei fattori.",
    "Levels": "Livelli", "Levels without complete rows": "Livelli senza righe complete",
    "Covariate centre": "Centro della covariata",
    "Statistic shown": "Statistica mostrata", "Matrices": "Matrici",
    "Cases used": "Casi usati",
    "Rows where every response, factor and covariate is valid. A blank, excluded, non-numeric or non-finite cell "
    "leaves the row out. View filters do not change the rows used.":
        "Righe in cui ogni risposta, fattore e covariata è valida. Una cella vuota, esclusa, non numerica o non "
        "finita scarta la riga. I filtri di vista non cambiano le righe usate.",
    "Roots": "Radici",
    "Eigenvalues of E⁻¹H from the Cholesky factor of E (taken from a QR decomposition of the design and the "
    "responses, never a matrix of all rows against all rows) and triangular solves, as squared singular values. "
    "The responses are centred and scaled first, which leaves the tests unchanged.":
        "Autovalori di E⁻¹H dal fattore di Cholesky di E (preso da una decomposizione QR del disegno e delle "
        "risposte, mai una matrice di tutte le righe contro tutte le righe) e da soluzioni triangolari, come "
        "quadrati dei valori singolari. Le risposte vengono prima centrate e scalate, il che lascia invariati i "
        "test.",
    "Approximations": "Approssimazioni",
    "With s = min(p, q), m = (|p − q| − 1)/2, n = (dfE − p − 1)/2: Pillai F = (2n + s + 1)V / ((2m + s + 1)(s − V)) on "
    "s(2m + s + 1), s(2n + s + 1) df; Wilks Rao F with t = √((p²q² − 4)/(p² + q² − 5)); Hotelling–Lawley F = "
    "2(sn + 1)U / (s²(2m + s + 1)) on s(2m + s + 1), 2(sn + 1) df; Roy F = (dfE − max(p, q) + q)θ / max(p, q), an "
    "upper bound when q > 1. As R summary.manova and anova.mlm.":
        "Con s = min(p, q), m = (|p − q| − 1)/2, n = (dfE − p − 1)/2: Pillai F = (2n + s + 1)V / ((2m + s + 1)(s − V)) "
        "con s(2m + s + 1), s(2n + s + 1) gdl; Wilks F di Rao con t = √((p²q² − 4)/(p² + q² − 5)); Hotelling–Lawley "
        "F = 2(sn + 1)U / (s²(2m + s + 1)) con s(2m + s + 1), 2(sn + 1) gdl; Roy F = (dfE − max(p, q) + q)θ / "
        "max(p, q), limite superiore quando q > 1. Come summary.manova e anova.mlm di R.",
    "Rank check": "Controllo del rango",
    "Design: pivoted QR of the columns scaled to unit length, relative tolerance 1e-9. Responses: singular values "
    "of the residual part of the centred responses scaled to unit length, relative tolerance 1e-9. Both are "
    "unchanged when a response or a covariate is multiplied by a constant.":
        "Disegno: QR con pivot delle colonne scalate a lunghezza unitaria, tolleranza relativa 1e-9. Risposte: "
        "valori singolari della parte residua delle risposte centrate e scalate a lunghezza unitaria, tolleranza "
        "relativa 1e-9. Entrambi non cambiano se una risposta o una covariata viene moltiplicata per una costante.",
    "Reference": "Riferimento",
}

PREFIX = "manova."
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
