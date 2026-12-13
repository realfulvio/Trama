"""English and Italian text of the HC3 robust inference of the Multifactor ANOVA.

A leaf module (it imports nothing from Trama), so the engine takes its words from here and ``i18n`` merges the
catalogs without a cycle. The engine writes canonical English sheets, columns and fixed sentences (they are what a
copy, an export and the acceptance adapter read); the result view shows them in the active language through
``analisi.anova_hc3_labels``. Recipes keep the English key ``Robust inference`` and the values ``None`` and ``HC3``.
"""

PREFIX = "anova.hc3."
ERROR_PREFIX = PREFIX + "error."
SHEET_PREFIX, HEADER_PREFIX, WORD_PREFIX = PREFIX + "sheet.", PREFIX + "header.", PREFIX + "word."

INTERFACE = {
    "field": ("Robust inference", "Inferenza robusta"),
    "choice.none": ("None", "Nessuna"),
    "choice.hc3": ("HC3", "HC3"),
    "note": (
        "HC3 adds a robust Wald test for each term and robust planned contrasts, from the same least-squares fit. "
        "The classical ANOVA table is unchanged. Use it when the cells have different sizes and variances.",
        "HC3 aggiunge un test di Wald robusto per ogni termine e contrasti pianificati robusti, dallo stesso fit ai "
        "minimi quadrati. La tabella ANOVA classica non cambia. Usala quando le celle hanno numerosità e varianze "
        "diverse."),
}

ERRORS = {
    "choice": ("Choose None or HC3.", "Scegli Nessuna o HC3."),
    "scope": ("HC3 robust inference needs Type III sums of squares and no covariates.",
              "L’inferenza robusta HC3 richiede somme dei quadrati di Tipo III e nessuna covariata."),
}

SHEETS = {
    "Robust inference summary": ("Robust inference summary", "Riepilogo dell’inferenza robusta"),
    "HC3 Wald tests": ("HC3 Wald tests", "Test di Wald HC3"),
    "HC3 planned contrasts": ("HC3 planned contrasts", "Contrasti pianificati HC3"),
    "HC3 unit leverage": ("HC3 unit leverage", "Leva unitaria HC3"),
}

HEADERS = {
    "Item": ("Item", "Voce"), "Value": ("Value", "Valore"), "Term": ("Term", "Termine"),
    "Numerator df": ("Numerator df", "Gdl numeratore"), "Residual df": ("Residual df", "Gdl residui"),
    "F": ("F", "F"), "p": ("p", "p"), "Status": ("Status", "Stato"), "Reason": ("Reason", "Motivo"),
    "Contrast": ("Contrast", "Contrasto"), "Estimate": ("Estimate", "Stima"), "SE": ("SE", "ES"),
    "df": ("df", "gdl"), "t": ("t", "t"), "Pointwise p": ("Pointwise p", "p puntuale"),
    "Pointwise CI low": ("Pointwise CI low", "IC puntuale inf."),
    "Pointwise CI high": ("Pointwise CI high", "IC puntuale sup."),
    "Worksheet row": ("Worksheet row", "Riga del foglio"), "Cell": ("Cell", "Cella"),
    "Leverage": ("Leverage", "Leva"), "1 − leverage": ("1 − leverage", "1 − leva"),
}

WORDS = {
    "OK": ("OK", "OK"),
    "Unit leverage": ("Unit leverage", "Leva unitaria"),
    "Non-finite weights": ("Non-finite weights", "Pesi non finiti"),
    "Degenerate covariance": ("Degenerate covariance", "Covarianza degenere"),
    "Not estimable": ("Not estimable", "Non stimabile"),
    "No inference": ("No inference", "Nessuna inferenza"),
    "Singular covariance block": ("Singular covariance block", "Blocco di covarianza singolare"),
    "Non-finite covariance block": ("Non-finite covariance block", "Blocco di covarianza non finito"),
    "Singular contrast variance": ("Singular contrast variance", "Varianza del contrasto singolare"),
    "Contrast is zero by construction": ("Contrast is zero by construction", "Contrasto nullo per costruzione"),
}

# Item names of the summary sheet and the fixed sentences of its values.
SUMMARY = {
    "Robust inference": "Inferenza robusta",
    "Covariance estimator": "Stimatore della covarianza",
    "HC3 heteroskedasticity-consistent covariance (MacKinnon and White, 1985): C = B diag((eᵢ / (1 − hᵢᵢ))²) Bᵀ, "
    "B = (XᵀX)⁻¹Xᵀ":
        "Covarianza HC3 consistente con l’eteroschedasticità (MacKinnon e White, 1985): C = B diag((eᵢ / (1 − hᵢᵢ))²) "
        "Bᵀ, B = (XᵀX)⁻¹Xᵀ",
    "Fit": "Fit",
    "The least-squares fit of the classical table: same rows, sum-to-zero design, coefficients, residuals and df":
        "Il fit ai minimi quadrati della tabella classica: stesse righe, disegno a somma zero, coefficienti, residui "
        "e gdl",
    "Term test": "Test dei termini",
    "Wald F = (Lβ)ᵀ (L C Lᵀ)⁻¹ (Lβ) / q on the coefficient block of each term, q = number of its columns":
        "F di Wald = (Lβ)ᵀ (L C Lᵀ)⁻¹ (Lβ) / q sul blocco dei coefficienti di ogni termine, q = numero delle sue "
        "colonne",
    "Reference distribution": "Distribuzione di riferimento",
    "F(q, N − rank), approximate": "F(q, N − rango), approssimata",
    "N": "N", "Rank": "Rango", "Residual df": "Gdl residui",
    "Leverage tolerance": "Tolleranza della leva",
    "1 − hᵢᵢ ≤ 1e-10 is unit leverage": "1 − hᵢᵢ ≤ 1e-10 è leva unitaria",
    "Singular block tolerance": "Tolleranza dei blocchi singolari",
    "Smallest / largest eigenvalue of the correlation of a block ≤ 1e-12; a contrast variance ≤ 1e-12 · its "
    "Cauchy–Schwarz bound":
        "Autovalore minimo / massimo della correlazione di un blocco ≤ 1e-12; una varianza di contrasto ≤ 1e-12 · il "
        "suo limite di Cauchy–Schwarz",
    "Status": "Stato", "Reason": "Motivo",
    "Rows with unit leverage": "Righe con leva unitaria",
    "Planned contrasts": "Contrasti pianificati",
    "Planned contrast alpha": "Alfa dei contrasti pianificati",
    "Robust SE = √(L C Lᵀ); pointwise two-sided p and t intervals with N − rank df. Family corrections stay in the "
    "classical sheet":
        "ES robusto = √(L C Lᵀ); p a due code e intervalli t puntuali con N − rango gdl. Le correzioni di famiglia "
        "restano nel foglio classico",
    "Classical ANOVA": "ANOVA classica",
    "Unchanged: sums of squares, F and p of the classical table use the pooled residual variance":
        "Invariata: somme dei quadrati, F e p della tabella classica usano la varianza residua comune",
    "Robust tests and intervals are computed": "I test e gli intervalli robusti sono calcolati",
    "At least one observation has leverage 1 (it is alone in its cell of the model): its HC3 weight "
    "(eᵢ / (1 − hᵢᵢ))² is undefined, so no robust test or interval is given. The classical ANOVA is available":
        "Almeno un’osservazione ha leva 1 (è sola nella sua cella del modello): il suo peso HC3 (eᵢ / (1 − hᵢᵢ))² non "
        "è definito, quindi non si dà alcun test o intervallo robusto. L’ANOVA classica è disponibile",
    "The HC3 weights are not finite numbers, so no robust test or interval is given. The classical ANOVA is "
    "available":
        "I pesi HC3 non sono numeri finiti, quindi non si dà alcun test o intervallo robusto. L’ANOVA classica è "
        "disponibile",
    "The robust covariance is not finite or has no positive variance, so no robust test or interval is given. The "
    "classical ANOVA is available":
        "La covarianza robusta non è finita o non ha varianze positive, quindi non si dà alcun test o intervallo "
        "robusto. L’ANOVA classica è disponibile",
}

EN, IT = {}, {}
for _key, (_english, _italian) in INTERFACE.items():
    EN[PREFIX + _key], IT[PREFIX + _key] = _english, _italian
for _key, (_english, _italian) in ERRORS.items():
    EN[ERROR_PREFIX + _key], IT[ERROR_PREFIX + _key] = _english, _italian
for _key, (_english, _italian) in SHEETS.items():
    EN[SHEET_PREFIX + _key], IT[SHEET_PREFIX + _key] = _english, _italian
for _key, (_english, _italian) in HEADERS.items():
    EN[HEADER_PREFIX + _key], IT[HEADER_PREFIX + _key] = _english, _italian
for _key, (_english, _italian) in WORDS.items():
    EN[WORD_PREFIX + _key], IT[WORD_PREFIX + _key] = _english, _italian
