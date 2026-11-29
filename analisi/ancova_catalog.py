"""ANCOVA with interactions, conditional means, simple slopes and prediction profiles: English/Italian text.

``analisi.interface_catalog`` merges ``MESSAGES`` into the shared catalog. Recipes, sheet names, column
headings and worksheet labels stay literal English identifiers; only text shown to the person is here.
Names of columns, factors and levels are placeholders and are copied exactly as typed.
"""
from .ancova_conditional import ERRORS as _CONDITIONAL
from .anova_covariates import ERRORS as _COVARIATES

_IT_CONDITIONAL = {
    "values_type": "Inserisci i valori delle covariate come numeri per ogni covariata.",
    "values_covariate": "{name} non è una covariata del modello, quindi non può avere valori.",
    "values_empty": "Inserisci almeno un valore per {name}, oppure lascia vuoto per usare il suo riferimento.",
    "values_number": "Il valore {value} di {name} deve essere un numero finito.",
    "values_many": "{name} ha più di {limit} valori.",
    "values_repeat": "Il valore {value} di {name} compare più di una volta.",
    "grid": "La tabella avrebbe {rows} righe. Il limite è {limit}.",
    "enabled": "Scegli se riportare questa tabella.",
    "covariate": "Scegli una delle covariate del modello.",
    "held": "I valori fissi non possono riguardare {name}: è la covariata che si analizza.",
    "factors_type": "Scegli i fattori tra i fattori del modello.",
    "factors_absent": "{name} non è un fattore del modello.",
    "factors_repeat": "{name} è scelto più di una volta.",
    "comparison": "Scegli nessun confronto, tutte le coppie oppure un livello di riferimento per i confronti fra pendenze.",
    "compare_factor": "Scegli il fattore di cui confrontare i livelli: deve essere uno dei fattori delle pendenze.",
    "reference": "Il livello di riferimento {level} non è un livello di {name}.",
    "reference_missing": "Scegli il livello di riferimento per i confronti fra pendenze.",
    "reverse": "Scegli se invertire la direzione dei confronti.",
    "confidence": "Il livello di confidenza deve essere un numero finito maggiore di 0 e minore di 1.",
    "interval": "Scegli l’intervallo di confidenza per la media oppure l’intervallo di previsione per una singola osservazione.",
    "observations": "Scegli se mostrare le osservazioni.",
    "points": "Scegli un numero intero di punti della griglia da 2 a {limit}.",
    "range": "Inserisci un intervallo X finito con il minimo sotto il massimo.",
    "no_covariate": "Questa tabella richiede almeno una covariata nel modello.",
    "levels": "{name} ha meno di due livelli nelle righe usate dal calcolo.",
}

_IT_COVARIATES = {
    "terms_type": "Scegli i termini con covariate come elenco; ogni termine indica le sue covariate e i suoi fattori.",
    "terms_shape": ("Il termine con covariate {term} deve combinare una covariata con uno o due fattori, "
                    "oppure due covariate."),
    "terms_repeat": "Il termine con covariate {term} compare più di una volta.",
    "terms_covariate": "Il termine con covariate {term} usa {name}, che non è una delle covariate.",
    "terms_factor": "Il termine con covariate {term} usa {name}, che non è un fattore del modello.",
    "terms_hierarchy": "Il termine con covariate {term} richiede prima {needed} nel modello (gerarchia forte).",
    "terms_factor_term": ("Il termine con covariate {term} richiede l’interazione {needed} fra i termini del "
                          "modello dei fattori."),
    "terms_count": "Le interazioni con covariate supportano al massimo due covariate.",
}

MESSAGES = {}
for _key, _english in _CONDITIONAL.items():
    MESSAGES[f"ancova_ext.error.{_key}"] = (_english, _IT_CONDITIONAL[_key])
for _key, _italian in _IT_COVARIATES.items():
    MESSAGES[f"anova.covariate.error.{_key}"] = (_COVARIATES[_key], _italian)

MESSAGES.update({
    "ancova_ext.page": ("Covariate analyses", "Analisi con covariate"),
    "ancova_ext.panel.reference": ("reference", "riferimento"),
    "ancova_ext.panel.held": ("Values of {name} to hold fixed", "Valori di {name} da tenere fissi"),
    "ancova_ext.slopes.enabled": ("Simple slopes", "Pendenze semplici"),
    "ancova_ext.slopes.help": (
        "The slope of one covariate for each combination of the chosen factors, at the values you give for the "
        "other covariate. Factors left unticked are averaged with the same weight on every level. Slopes are in "
        "the units of the worksheet.",
        "La pendenza di una covariata per ogni combinazione dei fattori scelti, ai valori indicati per l’altra "
        "covariata. I fattori senza spunta sono mediati con lo stesso peso su ogni livello. Le pendenze sono nelle "
        "unità del foglio."),
    "ancova_ext.slopes.covariate": ("Covariate", "Covariata"),
    "ancova_ext.slopes.factors": ("Factors for the rows", "Fattori per riga"),
    "ancova_ext.slopes.comparison": ("Compare slopes", "Confronta le pendenze"),
    "ancova_ext.slopes.no_comparison": ("No comparison", "Nessun confronto"),
    "ancova_ext.slopes.all_pairs": ("All pairs of levels", "Tutte le coppie di livelli"),
    "ancova_ext.slopes.versus_reference": ("Each level versus a reference level", "Ogni livello contro un livello di riferimento"),
    "ancova_ext.slopes.compare_factor": ("Factor to compare", "Fattore da confrontare"),
    "ancova_ext.slopes.reference_level": ("Reference level", "Livello di riferimento"),
    "ancova_ext.slopes.reverse": ("Reverse the direction of every difference", "Inverti la direzione di ogni differenza"),
    "ancova_ext.slopes.confidence": ("Confidence (%)", "Confidenza (%)"),
    "ancova_ext.slopes.families": (
        "Raw p values and Holm p values are reported for each family: the comparisons that share the same held "
        "values (all of them when no covariate is held). The intervals are pointwise t intervals, not adjusted for "
        "multiplicity.",
        "Si riportano i p grezzi e i p di Holm per ogni famiglia: i confronti che hanno gli stessi valori fissi "
        "(tutti insieme se nessuna covariata è tenuta fissa). Gli intervalli sono intervalli t puntuali, non "
        "corretti per i confronti multipli."),
    "ancova_ext.profile.title": ("Prediction profile", "Profilo di previsione"),
    "ancova_ext.profile.enabled": ("Prediction profile", "Profilo di previsione"),
    "ancova_ext.profile.help": (
        "The predicted response against one covariate for each group, with a band for the mean or for an "
        "individual observation. The other covariate is held at the values you give. The factors left unticked "
        "are averaged with the same weight on every level.",
        "La risposta prevista in funzione di una covariata per ogni gruppo, con una banda per la media o per una "
        "singola osservazione. L’altra covariata è tenuta ai valori indicati. I fattori senza spunta sono mediati "
        "con lo stesso peso su ogni livello."),
    "ancova_ext.profile.covariate": ("Covariate on the X axis", "Covariata sull’asse X"),
    "ancova_ext.profile.groups": ("Groups (one curve each)", "Gruppi (una curva ciascuno)"),
    "ancova_ext.profile.interval": ("Band", "Banda"),
    "ancova_ext.profile.mean_interval": ("Confidence interval for the mean", "Intervallo di confidenza per la media"),
    "ancova_ext.profile.individual_interval": ("Prediction interval for an individual observation",
                                           "Intervallo di previsione per una singola osservazione"),
    "ancova_ext.profile.observations": ("Show the complete observations", "Mostra le osservazioni complete"),
    "ancova_ext.profile.points": ("Grid points per curve", "Punti della griglia per curva"),
    "ancova_ext.profile.minimum": ("X minimum", "X minimo"),
    "ancova_ext.profile.maximum": ("X maximum", "X massimo"),
    "ancova_ext.profile.observed_range": ("observed range", "intervallo osservato"),
    "ancova_ext.profile.x_range_name": ("X range", "Intervallo X"),
    "ancova_ext.profile.confidence": ("Confidence (%)", "Confidenza (%)"),
    "ancova_ext.profile.linked": ("Add a linked graph", "Aggiungi un grafico collegato"),
    "ancova_ext.profile.reading": (
        "A dotted stretch lies outside the range observed in that group. The individual interval adds the "
        "residual variance to the variance of the mean. With two covariates the separate ranges do not show "
        "whether a combination of values lies in the joint support.",
        "Un tratto punteggiato è fuori dall’intervallo osservato in quel gruppo. L’intervallo individuale somma la "
        "varianza residua alla varianza della media. Con due covariate gli intervalli separati non dicono se una "
        "combinazione di valori sta nel supporto congiunto."),
    "ancova_ext.plot.missing": (
        "The prediction profile table is missing or has changed. Calculate the analysis again.",
        "La tabella del profilo di previsione manca o è cambiata. Ricalcola l’analisi."),
    "anova.means.values": (
        "Covariate values for the means, in the units of the worksheet. Leave a field empty to use the reference. "
        "Separate several values with a comma, a semicolon or a space (in Italian, a semicolon or a space).",
        "Valori delle covariate per le medie, nelle unità del foglio. Lascia vuoto un campo per usare il "
        "riferimento. Separa più valori con punto e virgola o spazio."),
    "anova.means.values_of": ("Values of {name}", "Valori di {name}"),
    "anova.covariate.terms": (
        "Interaction terms. Ticking a term also ticks the lower terms it needs (strong hierarchy).",
        "Termini di interazione. Spuntando un termine si spuntano anche i termini inferiori che richiede "
        "(gerarchia forte)."),
    "anova.covariate.terms.caption": ("Covariate terms", "Termini con covariate"),
    "anova.covariate.terms.lost": (
        "These saved terms are not available now and are left out of the model: {terms}.",
        "Questi termini salvati non sono disponibili ora e restano fuori dal modello: {terms}."),
    "anova.covariate.terms.needed": (
        "{term} is needed by {needed_by}. Untick the higher term first.",
        "{term} serve a {needed_by}. Togli prima la spunta al termine superiore."),
    "anova.covariate.note.interactions": (
        "With interaction terms the main effects are conditional: each is the effect at the reference of every "
        "covariate. Sums of squares are Type III, with sum-to-zero factor coding.",
        "Con i termini di interazione gli effetti principali sono condizionali: ognuno è l’effetto al riferimento "
        "di ogni covariata. Le somme dei quadrati sono di tipo III, con codifica dei fattori a somma zero."),
})

# Captions of the recipe fields (English caption to Italian caption). Recipe keys stay English identifiers.
CAPTIONS = {
    "Marginal mean covariate values": "Valori delle covariate per le medie",
    "Simple slope covariate": "Covariata delle pendenze semplici",
    "Simple slope factors": "Fattori delle pendenze semplici",
    "Simple slope held values": "Valori fissi per le pendenze semplici",
    "Simple slope comparison": "Confronto fra pendenze",
    "Simple slope comparison factor": "Fattore del confronto fra pendenze",
    "Simple slope reference level": "Livello di riferimento delle pendenze",
    "Simple slope reverse comparison": "Inverti il confronto fra pendenze",
    "Simple slope confidence": "Confidenza delle pendenze semplici",
    "Profile covariate": "Covariata del profilo",
    "Profile group factors": "Fattori dei gruppi del profilo",
    "Profile held values": "Valori fissi per il profilo",
    "Profile interval": "Banda del profilo",
    "Profile show observations": "Osservazioni nel profilo",
    "Profile grid points": "Punti della griglia del profilo",
    "Profile X minimum": "X minimo del profilo",
    "Profile X maximum": "X massimo del profilo",
    "Profile confidence": "Confidenza del profilo",
    "Add linked profile graph": "Aggiungi il grafico collegato del profilo",
}
