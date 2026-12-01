"""English and Italian text of the heterogeneous REML covariance structures (CSH, ARH1, UN).

Recipes, sheet keys and frame columns stay English. ``mixed.error.`` entries are the exact English messages of
the engine and of the dialog checks, with placeholders copied literally by ``i18n.translate_message``.
"""
from .marginal_covariance import (
    ARH1,
    CSH,
    REASON_CONVERGENCE,
    REASON_DF,
    REASON_EVEN_LAGS,
    REASON_NO_PAIRS,
    REASON_NUMERIC_RANGE,
    REASON_PAIRS,
    REASON_PD_LIMIT,
    REASON_RANK,
    REASON_RHO_LIMIT,
    REASON_SD_LIMIT,
    REASON_VARIANCE,
    REASON_VISIT,
    UN,
)
from .mixed_marginal import (
    COMPARISON,
    CORRELATION_GRAPH,
    DUPLICATES,
    FIXED_COVARIANCE,
    GRAPH,
    MEANS_GRAPH,
    ONE_WITHIN,
    PAIRS,
    VISIT_CORRELATION,
    VISIT_COVARIANCE,
    VISITS,
)

# Choices and captions the dialog looks up by their English label.
CAPTIONS = {
    CSH: "Simmetria composta eterogenea (CSH)",
    ARH1: "AR(1) eterogenea per visite ordinate (ARH1)",
    UN: "Non strutturata (UN)",
    GRAPH: "Grafico",
    MEANS_GRAPH: "Medie marginali stimate",
    CORRELATION_GRAPH: "Matrice di correlazione delle visite",
}

INTERFACE = {
    "coverage": (
        "{partial} subjects are missing at least one visit. Responses left out: {excluded}. "
        "Fixed effects by GLS; Wald tests with approximate residual df N − rank(X) = {df}.",
        "{partial} soggetti hanno almeno una visita mancante. Risposte escluse: {excluded}. "
        "Effetti fissi con GLS; test di Wald con gdl residui approssimati N − rango(X) = {df}.",
    ),
    "order_arh1": (
        "ARH1 uses the distance between positions in this order: confirm it before running.",
        "ARH1 usa la distanza tra le posizioni in questo ordine: confermalo prima di calcolare.",
    ),
    "order_display": (
        "The order sets the rows and columns of the covariance tables and of the correlation graph.",
        "L’ordine stabilisce righe e colonne delle tabelle di covarianza e del grafico di correlazione.",
    ),
    "pairs": (
        "Pairs of visits never observed in the same subject: {pairs}. UN cannot estimate their covariance.",
        "Coppie di visite mai osservate nello stesso soggetto: {pairs}. UN non può stimarne la covarianza.",
    ),
    "duplicates": (
        "Duplicate subject-visit rows: {count} (for example {subject} at {visit}). Each subject needs one row "
        "per visit.",
        "Righe doppie soggetto-visita: {count} (per esempio {subject} a {visit}). Ogni soggetto deve avere una "
        "riga per visita.",
    ),
    "graph.correlation": ("Visit correlation · {structure}", "Correlazione tra visite · {structure}"),
    "graph.means": ("Mixed-effects estimated marginal means · {structure}",
                    "Medie marginali stimate del modello misto · {structure}"),
    "graph.visit": ("Visit", "Visita"),
    "graph.colorbar": ("Correlation", "Correlazione"),
    "graph.unavailable": ("Not estimable: {reason}", "Non stimabile: {reason}"),
}

ERRORS = {
    "one_within_marginal": (ONE_WITHIN, "Questa struttura di covarianza richiede esattamente un fattore entro i "
                                        "soggetti."),
    "duplicates": (DUPLICATES,
                   "Misure doppie soggetto-visita: {count}, per esempio il soggetto {subject} alla visita {visit}."),
}

# Fixed sentences of the report (Status, comparison), translated in the result view only.
REASONS = {
    REASON_DF: "I gradi di libertà residui sono zero.",
    REASON_VARIANCE: "Nessuna variabilità residua misurabile per il modello misto.",
    REASON_NUMERIC_RANGE: "La varianza della risposta è fuori dall’intervallo numerico. Cambia la scala dei valori "
                          "della risposta.",
    REASON_RANK: "Gli effetti fissi non hanno rango pieno, quindi il modello non è stimabile.",
    REASON_NO_PAIRS: "Nessun soggetto ha due visite osservate, quindi la correlazione entro i soggetti non è "
                     "stimabile.",
    REASON_EVEN_LAGS: "Le sole distanze pari tra le visite non consentono di stimare il segno della correlazione.",
    REASON_RHO_LIMIT: "La correlazione è al limite e non è stimabile.",
    REASON_PD_LIMIT: "La covarianza non strutturata raggiunge il limite della definitezza positiva e non è "
                     "stimabile.",
    REASON_CONVERGENCE: "L’ottimizzazione REML non è arrivata a convergenza per questa struttura di covarianza.",
    "Converged": "Convergenza raggiunta",
    "Unavailable": "Non disponibile",
    "Restricted maximum likelihood (REML)": "Massima verosimiglianza ristretta (REML)",
    "Full factorial, Type III (equal cell weights)": "Fattoriale completo, tipo III (pesi uguali delle celle)",
    "Generalized least squares (GLS)": "Minimi quadrati generalizzati (GLS)",
    "Wald (approximate residual df)": "Wald (gdl residui approssimati)",
    **CAPTIONS,
}
# Sentences with a placeholder: (English pattern, Italian pattern).
PATTERNS = {
    "pairs": (REASON_PAIRS, "La covarianza non strutturata richiede che ogni coppia di visite sia osservata "
                            "insieme. Coppie senza informazione: {pairs}."),
    "visit": (REASON_VISIT, "La visita {visit} non ha osservazioni, quindi la sua varianza non è stimabile."),
    "sd": (REASON_SD_LIMIT, "La deviazione standard alla visita {visit} tende a zero e non è stimabile."),
}

SHEETS = {
    VISITS: "Varianze per visita",
    VISIT_COVARIANCE: "Covarianza tra visite",
    VISIT_CORRELATION: "Correlazione tra visite",
    PAIRS: "Coppie di visite",
    FIXED_COVARIANCE: "Covarianza degli effetti fissi",
    COMPARISON: "Confronto delle strutture",
    "Model": "Modello",
}

HEADERS = {
    "Method": "Metodo", "Covariance": "Covarianza", "Fixed effects": "Effetti fissi",
    "Fixed-effect estimator": "Stimatore degli effetti fissi", "Denominator df": "Gdl del denominatore",
    "Inference": "Inferenza", "Visit order": "Ordine delle visite", "Correlation (rho)": "Correlazione (rho)",
    "Rank of X": "Rango di X", "Residual df": "Gdl residui",
    "Restricted log-likelihood": "Log-verosimiglianza ristretta", "Covariance parameters": "Parametri di covarianza",
    "Parameters (logLik)": "Parametri (logLik)", "Effective N (BIC)": "N effettivo (BIC)", "AIC": "AIC",
    "BIC": "BIC", "ΔAIC": "ΔAIC", "Within-subject factors": "Fattori entro i soggetti",
    "Between-subject factors": "Fattori tra i soggetti", "Status": "Stato",
    "Observations used": "Osservazioni usate", "Response rows omitted": "Righe di risposta omesse",
    "Subject cells missing": "Celle soggetto mancanti", "Subjects used": "Soggetti usati",
    "Subjects partial": "Soggetti parziali", "Subjects excluded": "Soggetti esclusi",
    "Visit": "Visita", "Position": "Posizione", "Observations": "Osservazioni", "Variance": "Varianza",
    "SD": "DS", "Pair": "Coppia", "First": "Prima", "Second": "Seconda", "Distance": "Distanza",
    "Subjects with both": "Soggetti con entrambe", "Correlation": "Correlazione", "Structure": "Struttura",
    "Cell": "Cella",
}

PREFIX = "mixedcov."
SHEET_PREFIX, HEADER_PREFIX, REASON_PREFIX = PREFIX + "sheet.", PREFIX + "header.", PREFIX + "reason."
PATTERN_PREFIX = PREFIX + "pattern."

EN, IT = {}, {}
for _key, (_english, _italian) in INTERFACE.items():
    EN[PREFIX + _key], IT[PREFIX + _key] = _english, _italian
for _key, (_english, _italian) in ERRORS.items():
    EN["mixed.error." + _key], IT["mixed.error." + _key] = _english, _italian
for _english, _italian in SHEETS.items():
    EN[SHEET_PREFIX + _english], IT[SHEET_PREFIX + _english] = _english, _italian
for _english, _italian in HEADERS.items():
    EN[HEADER_PREFIX + _english], IT[HEADER_PREFIX + _english] = _english, _italian
for _english, _italian in REASONS.items():
    EN[REASON_PREFIX + _english], IT[REASON_PREFIX + _english] = _english, _italian
for _key, (_english, _italian) in PATTERNS.items():
    EN[PATTERN_PREFIX + _key], IT[PATTERN_PREFIX + _key] = _english, _italian
