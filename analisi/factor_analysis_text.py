"""English and Italian text of Exploratory factor analysis: captions, notes, result words and messages.

A leaf module (it imports nothing from Trama), so the engine takes its messages from here and ``i18n`` merges the
catalogs without a cycle. The engine raises the English text; ``translate_message`` with the prefix ``efa.error.``
shows it in the active language. ``{field}`` is a canonical field name (the dialog shows its caption); every other
placeholder is a worksheet value or a number copied literally. Recipes, sheets and columns stay English.
"""

INTERFACE = {
    "method": ("Exploratory factor analysis", "Analisi fattoriale esplorativa"),
    "tab.data": ("Variables", "Variabili"),
    "tab.model": ("Model", "Modello"),
    "field.variables": ("Variables", "Variabili"),
    "field.id": ("Row identifier (optional)", "Identificativo di riga (facoltativo)"),
    "field.factors": ("Number of factors", "Numero di fattori"),
    "field.rotation": ("Rotation", "Rotazione"),
    "field.tolerance": ("Varimax tolerance", "Tolleranza Varimax"),
    "field.scores": ("Publish factor scores", "Pubblica i punteggi fattoriali"),
    "field.show_graph": ("Show scree plot", "Mostra lo scree plot"),
    "choice.varimax": ("Varimax", "Varimax"),
    "choice.none": ("None", "Nessuna"),
    "note.data": (
        "Choose four or more numeric columns. The correlations use the rows with a finite number in every chosen "
        "column; a row with a blank, excluded, non-numeric or non-finite value is left out and listed with its "
        "reason. The identifier column is copied into the scores and the omitted rows; it is not analysed.",
        "Scegli quattro o più colonne numeriche. Le correlazioni usano le righe con un numero finito in ogni colonna "
        "scelta; una riga con un valore vuoto, escluso, non numerico o non finito viene omessa ed elencata con il "
        "motivo. La colonna identificativa viene copiata nei punteggi e nelle righe omesse; non entra nell’analisi."),
    "note.model": (
        "Maximum likelihood on the Pearson correlation matrix, as R factanal: uniquenesses between 0.005 and 1, "
        "χ² test of fit with Bartlett's correction. The model needs ((p − k)² − p − k) / 2 ≥ 0 degrees of freedom.",
        "Massima verosimiglianza sulla matrice di correlazione di Pearson, come factanal di R: unicità fra 0,005 e "
        "1, test χ² di adeguatezza con la correzione di Bartlett. Il modello richiede ((p − k)² − p − k) / 2 ≥ 0 "
        "gradi di libertà."),
    "note.rotation.Varimax": (
        "Orthogonal Varimax with Kaiser normalization. The iterations stop, as in R varimax, when the criterion grows "
        "by less than the tolerance (relative); 1e-05 reproduces R. A smaller tolerance (for example 1e-10) goes on "
        "to the maximum of the criterion. With one factor there is nothing to rotate.",
        "Varimax ortogonale con normalizzazione di Kaiser. Le iterazioni si fermano, come in varimax di R, quando il "
        "criterio cresce meno della tolleranza (relativa); 1e-05 riproduce R. Una tolleranza più piccola (per "
        "esempio 1e-10) prosegue fino al massimo del criterio. Con un fattore non c’è nulla da ruotare."),
    "note.rotation.None": (
        "Unrotated maximum likelihood loadings.",
        "Carichi di massima verosimiglianza senza rotazione."),
    "note.order": (
        "Factors are ordered by decreasing sum of squared loadings; in each factor the loading of largest absolute "
        "value is positive. Scores follow the same order and signs.",
        "I fattori sono ordinati per somma dei quadrati dei carichi decrescente; in ogni fattore il carico di valore "
        "assoluto massimo è positivo. I punteggi seguono lo stesso ordine e gli stessi segni."),
    "hint.df": ("{variables} variables allow at most {high} factors (degrees of freedom {df} with {factors}).",
                "{variables} variabili consentono al massimo {high} fattori (gradi di libertà {df} con {factors})."),
    "word.ok": ("OK", "OK"),
    "word.bound": ("Uniqueness at the lower bound", "Unicità al limite inferiore"),
    "word.ill": ("Ill-conditioned correlation matrix", "Matrice di correlazione mal condizionata"),
    "word.varimax_limit": ("Varimax iteration limit reached", "Raggiunto il limite di iterazioni Varimax"),
    "word.yes": ("Yes", "Sì"),
    "word.no": ("No", "No"),
    "word.missing": ("{column} missing", "{column} mancante"),
    "word.excluded": ("{column} excluded", "{column} esclusa"),
    "word.text": ("{column} not a number", "{column} non numerica"),
    "word.infinite": ("{column} not finite", "{column} non finita"),
    "word.overall": ("Overall", "Complessivo"),
    "word.ss": ("SS loadings", "Somma dei quadrati dei carichi"),
    "word.proportion": ("Proportion of variance", "Proporzione di varianza"),
    "word.cumulative": ("Cumulative proportion", "Proporzione cumulata"),
    "word.factor": ("Factor {number}", "Fattore {number}"),
    "word.unrotated": ("Unrotated {number}", "Non ruotato {number}"),
    "graph.title": ("Scree plot · {variables} variables · {rows} rows",
                    "Scree plot · {variables} variabili · {rows} righe"),
    "graph.x": ("Component", "Componente"),
    "graph.y": ("Eigenvalue of the correlation matrix", "Autovalore della matrice di correlazione"),
    "graph.eigenvalues": ("Eigenvalues", "Autovalori"),
    "graph.one": ("Eigenvalue = 1", "Autovalore = 1"),
    "graph.factors": ("Factors in the model: {count}", "Fattori nel modello: {count}"),
    "notice.bound": ("Exploratory factor analysis: uniqueness at the lower bound 0.005 for {names} (Heywood case).",
                     "Analisi fattoriale esplorativa: unicità al limite inferiore 0,005 per {names} (caso di Heywood)."),
    "notice.ill": ("Exploratory factor analysis: the correlation matrix is ill-conditioned (condition number "
                   "{value}); the results may be unstable.",
                   "Analisi fattoriale esplorativa: la matrice di correlazione è mal condizionata (numero di "
                   "condizione {value}); i risultati possono essere instabili."),
    "notice.df0": ("Exploratory factor analysis: 0 degrees of freedom, the χ² test of fit has no p value.",
                   "Analisi fattoriale esplorativa: 0 gradi di libertà, il test χ² di adeguatezza non ha valore p."),
}

ERRORS = {
    "choice": ("{field}: choose one of the listed options.", "{field}: scegli una delle opzioni elencate."),
    "flag": ("{field} must be on or off.", "{field} deve essere attivo o disattivo."),
    "column": ("{field}: choose a column of the worksheet.", "{field}: scegli una colonna del foglio."),
    "exists": ('Choose an existing column for {field}: "{name}" is not in the worksheet.',
               'Scegli una colonna esistente per {field}: "{name}" non è nel foglio.'),
    "unique": ('Worksheet column names must be unique: "{name}" appears more than once.',
               'I nomi delle colonne del foglio devono essere univoci: "{name}" compare più volte.'),
    "repeated": ('{field}: "{name}" is chosen twice.', '{field}: "{name}" è scelta due volte.'),
    "reused": ('{field}: "{name}" is also one of the analysed variables.',
               '{field}: "{name}" è anche una delle variabili analizzate.'),
    "few_variables": ("{field}: choose at least 4 columns; {count} chosen.",
                      "{field}: scegli almeno 4 colonne; ne hai scelte {count}."),
    "not_numeric": ('{field}: column "{name}" has no number in the complete rows.',
                    '{field}: la colonna "{name}" non ha numeri nelle righe complete.'),
    "rows": ("Exploratory factor analysis reads up to {limit} rows; this worksheet has {count}.",
             "L’analisi fattoriale esplorativa legge fino a {limit} righe; questo foglio ne ha {count}."),
    "few_rows": ("Exploratory factor analysis needs more complete rows than variables: {rows} complete rows for "
                 "{count} variables.",
                 "L’analisi fattoriale esplorativa richiede più righe complete che variabili: {rows} righe complete "
                 "per {count} variabili."),
    "constant": ('Column "{name}" has the same value in every complete row: it has no correlation. Remove it from '
                 '{field}.',
                 'La colonna "{name}" ha lo stesso valore in ogni riga completa: non ha correlazione. Toglila da '
                 '{field}.'),
    "rank_pair": ('The correlation matrix is singular (rank {rank} of {count}): "{name}" and "{other}" are perfectly '
                  'correlated. Remove one of them from {field}.',
                  'La matrice di correlazione è singolare (rango {rank} su {count}): "{name}" e "{other}" sono '
                  'perfettamente correlate. Togline una da {field}.'),
    "rank": ("The correlation matrix is singular (rank {rank} of {count}): some columns are linear combinations of "
             "others. Remove them from {field}.",
             "La matrice di correlazione è singolare (rango {rank} su {count}): alcune colonne sono combinazioni "
             "lineari di altre. Toglile da {field}."),
    "factors": ("{field} must be a whole number from 1 to {high}.",
                "{field} deve essere un numero intero da 1 a {high}."),
    "identified": ("{factors} factors are not identified with {count} variables: the degrees of freedom "
                   "((p − k)² − p − k) / 2 = {df} are negative. Use at most {high} factors.",
                   "{factors} fattori non sono identificati con {count} variabili: i gradi di libertà "
                   "((p − k)² − p − k) / 2 = {df} sono negativi. Usa al massimo {high} fattori."),
    "tolerance": ("{field} must be a number greater than 0 and at most 0.01.",
                  "{field} deve essere un numero maggiore di 0 e al massimo 0,01."),
    "not_converged": ("Maximum likelihood did not converge for {factors} factors from any of the {starts} starting "
                      "points. Try fewer factors.",
                      "La massima verosimiglianza non è giunta a convergenza per {factors} fattori da nessuno dei "
                      "{starts} punti di partenza. Prova con meno fattori."),
}

SHEETS = {
    "EFA loadings": ("EFA loadings", "AFE carichi"),
    "EFA factor variance": ("EFA factor variance", "AFE varianza dei fattori"),
    "EFA model fit": ("EFA model fit", "AFE adattamento del modello"),
    "EFA sampling adequacy": ("EFA sampling adequacy", "AFE adeguatezza campionaria"),
    "EFA Bartlett sphericity": ("EFA Bartlett sphericity", "AFE sfericità di Bartlett"),
    "EFA eigenvalues": ("EFA eigenvalues", "AFE autovalori"),
    "EFA observed correlations": ("EFA observed correlations", "AFE correlazioni osservate"),
    "EFA reproduced correlations": ("EFA reproduced correlations", "AFE correlazioni riprodotte"),
    "EFA residual correlations": ("EFA residual correlations", "AFE residui di correlazione"),
    "EFA rotation matrix": ("EFA rotation matrix", "AFE matrice di rotazione"),
    "EFA factor scores": ("EFA factor scores", "AFE punteggi fattoriali"),
    "EFA omitted rows": ("EFA omitted rows", "AFE righe omesse"),
    "EFA settings": ("EFA settings", "AFE impostazioni"),
}

HEADERS = {
    "Variable": ("Variable", "Variabile"), "Communality": ("Communality", "Comunalità"),
    "Uniqueness": ("Uniqueness", "Unicità"), "At lower bound": ("At lower bound", "Al limite inferiore"),
    "Quantity": ("Quantity", "Quantità"),
    "Rows used": ("Rows used", "Righe usate"), "Rows omitted": ("Rows omitted", "Righe omesse"),
    "Variables": ("Variables", "Variabili"), "Factors": ("Factors", "Fattori"), "Rotation": ("Rotation", "Rotazione"),
    "Objective": ("Objective", "Funzione obiettivo"), "Chi-square": ("Chi-square", "Chi quadrato"),
    "df": ("df", "gl"), "p": ("p", "p"), "Starts": ("Starts", "Partenze"),
    "Varimax iterations": ("Varimax iterations", "Iterazioni Varimax"),
    "Condition number": ("Condition number", "Numero di condizione"), "Status": ("Status", "Stato"),
    "KMO": ("KMO", "KMO"),
    "Component": ("Component", "Componente"), "Eigenvalue": ("Eigenvalue", "Autovalore"),
    "Proportion": ("Proportion", "Proporzione"), "Cumulative": ("Cumulative", "Cumulata"),
    "Source row": ("Source row", "Riga di origine"), "Row identity": ("Row identity", "Identità di riga"),
    "Row identifier": ("Row identifier", "Identificativo"), "Reason": ("Reason", "Motivo"),
    "Setting": ("Setting", "Impostazione"), "Value": ("Value", "Valore"),
}

# Names and fixed sentences of the settings sheet (the engine writes the English, the result view shows Italian).
SETTINGS = {
    "Variables": "Variabili", "Row identifier column": "Colonna dell’identificativo",
    "None (source rows)": "Nessuna (righe di origine)",
    "Rows used": "Righe usate", "Rows omitted": "Righe omesse", "Complete rows": "Righe complete",
    "Rows with a finite number in every chosen column. A blank, excluded, non-numeric or non-finite value leaves "
    "the whole row out; it is listed in the omitted rows with its reason.":
        "Righe con un numero finito in ogni colonna scelta. Un valore vuoto, escluso, non numerico o non finito "
        "omette l’intera riga, che viene elencata fra le righe omesse con il motivo.",
    "Correlations": "Correlazioni",
    "Pearson correlation matrix of the rows used (sample means and standard deviations, divisor N − 1)":
        "Matrice di correlazione di Pearson delle righe usate (medie e deviazioni standard campionarie, divisore "
        "N − 1)",
    "Factors": "Fattori",
    "Estimation": "Stima",
    "Maximum likelihood as R factanal: uniquenesses Ψ minimize log det(ΛΛ' + Ψ) + tr(R (ΛΛ' + Ψ)⁻¹) − log det R − p "
    "within [0.005, 1] (L-BFGS-B), loadings from the eigenvectors of Ψ^−½ R Ψ^−½. Five deterministic starts, the "
    "first (1 − k / 2p) / diag(R⁻¹); the lowest objective is kept.":
        "Massima verosimiglianza come factanal di R: le unicità Ψ minimizzano log det(ΛΛ' + Ψ) + tr(R (ΛΛ' + Ψ)⁻¹) "
        "− log det R − p in [0,005, 1] (L-BFGS-B), carichi dagli autovettori di Ψ^−½ R Ψ^−½. Cinque partenze "
        "deterministiche, la prima (1 − k / 2p) / diag(R⁻¹); si tiene la funzione obiettivo più bassa.",
    "Test of fit": "Test di adeguatezza",
    "χ² = (N − 1 − (2p + 5) / 6 − 2k / 3) · objective, df = ((p − k)² − p − k) / 2; no p value when df = 0":
        "χ² = (N − 1 − (2p + 5) / 6 − 2k / 3) · funzione obiettivo, gl = ((p − k)² − p − k) / 2; nessun valore p "
        "quando gl = 0",
    "Rotation": "Rotazione", "Varimax": "Varimax", "None": "Nessuna",
    "Varimax tolerance": "Tolleranza Varimax",
    "Order and signs": "Ordine e segni",
    "Factors by decreasing sum of squared loadings (ties keep the order of the columns); the loading of largest "
    "absolute value of each factor is positive. Scores and rotation matrix use the same order and signs.":
        "Fattori per somma dei quadrati dei carichi decrescente (a parità resta l’ordine delle colonne); il carico di "
        "valore assoluto massimo di ogni fattore è positivo. Punteggi e matrice di rotazione usano lo stesso ordine "
        "e gli stessi segni.",
    "Factor scores": "Punteggi fattoriali",
    "Thomson regression scores Z · R⁻¹ Λ, with Z standardized by the mean and sample standard deviation of the "
    "rows used":
        "Punteggi di Thomson per regressione Z · R⁻¹ Λ, con Z standardizzata con media e deviazione standard "
        "campionaria delle righe usate",
    "Not published": "Non pubblicati",
    "Sampling adequacy": "Adeguatezza campionaria",
    "KMO = Σr² / (Σr² + Σq²) over the off-diagonal pairs, q partial correlations from R⁻¹; Bartlett χ² = −(N − 1 − "
    "(2p + 5) / 6) · log det R, df = p(p − 1) / 2":
        "KMO = Σr² / (Σr² + Σq²) sulle coppie fuori diagonale, q correlazioni parziali da R⁻¹; χ² di Bartlett = "
        "−(N − 1 − (2p + 5) / 6) · log det R, gl = p(p − 1) / 2",
    "Not included": "Non incluso",
    "Oblique rotations, other estimators (principal axis, minimum residual), Bartlett scores, polychoric "
    "correlations, parallel analysis.":
        "Rotazioni oblique, altri stimatori (assi principali, residuo minimo), punteggi di Bartlett, correlazioni "
        "policoriche, analisi parallela.",
    "Reference": "Riferimento",
    "Lawley D. N., Maxwell A. E. Factor analysis as a statistical method, 2nd ed. (1971); Kaiser H. F. The varimax "
    "criterion for analytic rotation in factor analysis. Psychometrika 23 (1958) 187–200; R stats::factanal":
        "Lawley D. N., Maxwell A. E. Factor analysis as a statistical method, 2ª ed. (1971); Kaiser H. F. The varimax "
        "criterion for analytic rotation in factor analysis. Psychometrika 23 (1958) 187–200; R stats::factanal",
}

PREFIX = "efa."
ERROR_PREFIX = PREFIX + "error."
SHEET_PREFIX, HEADER_PREFIX = PREFIX + "sheet.", PREFIX + "header."
MESSAGES = {key: english for key, (english, _) in ERRORS.items()}
WORDS = {key: english for key, (english, _) in INTERFACE.items()}

EN, IT = {}, {}
for _key, (_english, _italian) in INTERFACE.items():
    EN[PREFIX + _key], IT[PREFIX + _key] = _english, _italian
for _key, (_english, _italian) in ERRORS.items():
    EN[ERROR_PREFIX + _key], IT[ERROR_PREFIX + _key] = _english, _italian
for _key, (_english, _italian) in SHEETS.items():
    EN[SHEET_PREFIX + _key], IT[SHEET_PREFIX + _key] = _english, _italian
for _key, (_english, _italian) in HEADERS.items():
    EN[HEADER_PREFIX + _key], IT[HEADER_PREFIX + _key] = _english, _italian
