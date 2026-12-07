"""English and Italian text of the subgroup mode of Meta-analysis of effect estimates.

Captions of the Subgroups page, choices, notes, graph text, sheet titles, headers and fixed cell words. The
"metasub.error." entries are the exact English messages raised by ``meta_subgroups``; ``i18n.translate_message``
matches them and copies the placeholder values literally. Recipes, sheets and columns stay English.
"""

EN = {
    "metasub.tab": "Subgroups",
    "metasub.field.subgroup": "Subgroup column", "metasub.field.model": "Subgroup heterogeneity",
    "metasub.field.order": "Subgroup order", "metasub.field.pairwise": "Pairwise subgroup comparisons",
    "metasub.field.study_order": "Study order in graph", "metasub.field.shown": "Studies in graph",
    "metasub.field.per_group": "Studies per subgroup in graph",
    "metasub.choice.common": "Common effect (tau² = 0)", "metasub.choice.shared": "Shared tau² (REML)",
    "metasub.choice.separate": "Separate tau² per subgroup (REML)",
    "metasub.choice.sheet": "Sheet order", "metasub.choice.ascending": "Estimate (ascending)",
    "metasub.choice.descending": "Estimate (descending)", "metasub.choice.weight": "Weight (descending)",
    "metasub.choice.all": "All studies", "metasub.choice.largest": "Largest weights per subgroup",
    "metasub.choice.summaries": "Subgroup summaries only",
    "metasub.caption.none": "(none: one pooled analysis)",
    "metasub.caption.missing_column": "{column} (not in the worksheet)",
    "metasub.order.up": "Move up", "metasub.order.down": "Move down", "metasub.order.reset": "Restore",
    "metasub.note.intro": "Optional. Choose a categorical column to estimate one effect per subgroup and to test the "
                          "differences between subgroups. Without a subgroup column the meta-analysis is the usual "
                          "pooled analysis of the other pages.",
    "metasub.note.active": "With subgroups, Pooling model, Random interval and Leave one out of the Options page do "
                           "not apply: the heterogeneity model below replaces them. Measure, Confidence level, "
                           "Prediction interval and Show graph still apply.",
    "metasub.note.model.common": "Every subgroup uses tau² = 0 and inverse-variance weights 1/v.",
    "metasub.note.model.shared": "One tau² ≥ 0 estimated by REML for the model with a separate mean per subgroup. "
                                 "A subgroup with one study is allowed when there are more studies than subgroups.",
    "metasub.note.model.separate": "An independent REML tau² in every subgroup. Each subgroup needs at least 2 "
                                   "studies; the test of the differences is then a Wald plug-in test.",
    "metasub.note.singletons": "Separate tau² is not available: a single study in {names}.",
    "metasub.note.order": "Subgroups in the order of the sheets and the graph. Select one and move it; Restore "
                          "puts them back in order of first appearance. A level that appears later goes to the end, "
                          "one that disappears is dropped, and the result says so. Levels are never merged.",
    "metasub.note.changes": "The levels changed since this order was saved: {changes}.",
    "metasub.note.levels": "{count} subgroups found in the rows used.",
    "metasub.note.graph": "Graph choices only redraw the forest plot from the last fit. Above {limit} studies "
                          "choose the largest weights per subgroup or the subgroup summaries; the sheets always "
                          "keep every study.",
    "metasub.note.pairwise": "Pairwise contrasts use the SE √(1/W₁ + 1/W₂), pointwise Wald intervals and Holm's "
                             "adjustment over all pairs. For ratios the contrast is a ratio of ratios.",
    "metasub.graph.title": "Subgroup meta-analysis", "metasub.graph.x_difference": "Difference",
    "metasub.graph.x_ratio": "Ratio (log10 scale)", "metasub.graph.header": "{name} (k = {k})",
    "metasub.graph.header_drawn": "{name} (k = {k}; {drawn} drawn)",
    "metasub.graph.study": "Study estimate (area ∝ weight in subgroup)",
    "metasub.graph.diamond": "Subgroup estimate ({level}% CI)",
    "metasub.graph.prediction": "Prediction interval ({level}%, approximate)",
    "metasub.graph.estimate_row": "{name} · estimate", "metasub.graph.prediction_row": "{name} · prediction interval",
    "metasub.graph.null": "No effect ({value})", "metasub.graph.drawn": "Studies drawn: {shown} of {estimated}",
    "metasub.graph.thousands": ",",
    # sheets and headers
    "metasub.table.Subgroup studies": "Subgroup studies", "metasub.table.Subgroup omitted rows": "Subgroup omitted rows",
    "metasub.table.Subgroups": "Subgroups", "metasub.table.Subgroup heterogeneity": "Subgroup heterogeneity",
    "metasub.table.Subgroup differences": "Subgroup differences", "metasub.table.Subgroup pairs": "Subgroup pairs",
    # error messages (exact English text raised by the engine)
    "metasub.error.choice": "{field}: choose one of the listed options.",
    "metasub.error.order_list": "Subgroup order: the saved order must be a list of levels.",
    "metasub.error.order_twice": 'Subgroup order: "{level}" appears twice.',
    "metasub.error.per_group": "Studies per subgroup in graph: enter a whole number from 1 to {limit}.",
    "metasub.error.exists": 'Choose an existing column for Subgroup column: "{name}" is not in the worksheet.',
    "metasub.error.unique": 'Worksheet column names must be unique: "{name}" appears more than once.',
    "metasub.error.same": "Subgroup column: choose a column different from {other}.",
    "metasub.error.flag": "Pairwise subgroup comparisons: choose on or off.",
    "metasub.error.rows": "Subgroup meta-analysis reads up to {limit} rows; this worksheet has {count}.",
    "metasub.error.few": "Subgroup meta-analysis needs at least 2 studies with an estimate, a standard error and a "
                         "subgroup; {count} found.",
    "metasub.error.one_level": "Subgroup column: the studies used belong to {count} subgroup; compare at least {low}.",
    "metasub.error.levels": "Subgroup column: the studies used belong to {count} subgroups; the limit is {high}.",
    "metasub.error.singleton": "Subgroup heterogeneity: separate tau² needs at least 2 studies in every subgroup; a "
                               "single study in: {names}. Choose shared tau² or a common effect.",
    "metasub.error.shared_df": "Subgroup heterogeneity: shared tau² needs more studies than subgroups (N − G > 0); "
                               "there are {count} studies in {groups} subgroups.",
    "metasub.error.drawn": "Studies in graph: the graph draws up to {limit} studies one by one and {count} are "
                           "estimated. Choose the largest weights per subgroup or subgroup summaries only; every "
                           "study stays in the sheets.",
    "metasub.error.reml_decreasing": "Subgroup heterogeneity: the REML estimate of tau² did not converge (the "
                                     "criterion keeps decreasing).",
    "metasub.error.reml": "Subgroup heterogeneity: the REML estimate of tau² did not converge.",
    "metasub.error.range": "Estimate: the subgroup result is outside the representable range.",
    "metasub.error.tau": "Standard error: the values cannot represent tau² on the analysis scale.",
    "metasub.error.study_range": "Standard error: source row {row} gives an interval outside the representable range.",
}

IT = {
    "metasub.tab": "Sottogruppi",
    "metasub.field.subgroup": "Colonna dei sottogruppi", "metasub.field.model": "Eterogeneità dei sottogruppi",
    "metasub.field.order": "Ordine dei sottogruppi", "metasub.field.pairwise": "Confronti a coppie tra sottogruppi",
    "metasub.field.study_order": "Ordine degli studi nel grafico", "metasub.field.shown": "Studi nel grafico",
    "metasub.field.per_group": "Studi per sottogruppo nel grafico",
    "metasub.choice.common": "Effetto comune (tau² = 0)", "metasub.choice.shared": "Tau² condivisa (REML)",
    "metasub.choice.separate": "Tau² separata per sottogruppo (REML)",
    "metasub.choice.sheet": "Ordine del foglio", "metasub.choice.ascending": "Stima (crescente)",
    "metasub.choice.descending": "Stima (decrescente)", "metasub.choice.weight": "Peso (decrescente)",
    "metasub.choice.all": "Tutti gli studi", "metasub.choice.largest": "Pesi maggiori per sottogruppo",
    "metasub.choice.summaries": "Solo le sintesi dei sottogruppi",
    "metasub.caption.none": "(nessuna: una sola sintesi)",
    "metasub.caption.missing_column": "{column} (non è nel foglio dati)",
    "metasub.order.up": "Sposta su", "metasub.order.down": "Sposta giù", "metasub.order.reset": "Ripristina",
    "metasub.note.intro": "Facoltativo. Scegli una colonna di categorie per stimare un effetto per sottogruppo e "
                          "verificare le differenze tra sottogruppi. Senza colonna dei sottogruppi la meta-analisi è "
                          "la consueta sintesi delle altre schede.",
    "metasub.note.active": "Con i sottogruppi Modello di sintesi, Intervallo (effetti casuali) e Omissione di uno "
                           "studio alla volta della scheda Opzioni non si applicano: li sostituisce il modello di "
                           "eterogeneità qui sotto. Misura, Livello di confidenza, Intervallo di predizione e Mostra "
                           "il grafico restano validi.",
    "metasub.note.model.common": "Ogni sottogruppo usa tau² = 0 e pesi inversi della varianza 1/v.",
    "metasub.note.model.shared": "Un’unica tau² ≥ 0 stimata con REML per il modello con una media separata per "
                                 "sottogruppo. Un sottogruppo con un solo studio è ammesso se gli studi sono più dei "
                                 "sottogruppi.",
    "metasub.note.model.separate": "Una tau² REML indipendente in ogni sottogruppo. Ogni sottogruppo richiede almeno "
                                   "2 studi; il test delle differenze diventa un test di Wald plug-in.",
    "metasub.note.singletons": "Tau² separata non disponibile: un solo studio in {names}.",
    "metasub.note.order": "Sottogruppi nell’ordine dei fogli e del grafico. Selezionane uno e spostalo; Ripristina "
                          "li rimette nell’ordine di prima comparsa. Un livello che compare dopo va in fondo, uno che "
                          "scompare viene tolto e il risultato lo segnala. I livelli non vengono mai accorpati.",
    "metasub.note.changes": "I livelli sono cambiati da quando l’ordine è stato salvato: {changes}.",
    "metasub.note.levels": "{count} sottogruppi trovati nelle righe usate.",
    "metasub.note.graph": "Le scelte del grafico ridisegnano soltanto il forest plot dall’ultimo calcolo. Oltre "
                          "{limit} studi scegli i pesi maggiori per sottogruppo o le sole sintesi; i fogli "
                          "conservano sempre tutti gli studi.",
    "metasub.note.pairwise": "I contrasti a coppie usano l’ES √(1/W₁ + 1/W₂), intervalli di Wald puntuali e la "
                             "correzione di Holm su tutte le coppie. Per i rapporti il contrasto è un rapporto tra "
                             "rapporti.",
    "metasub.graph.title": "Meta-analisi per sottogruppi", "metasub.graph.x_difference": "Differenza",
    "metasub.graph.x_ratio": "Rapporto (scala log10)", "metasub.graph.header": "{name} (k = {k})",
    "metasub.graph.header_drawn": "{name} (k = {k}; {drawn} disegnati)",
    "metasub.graph.study": "Stima dello studio (area ∝ peso nel sottogruppo)",
    "metasub.graph.diamond": "Stima del sottogruppo (IC {level}%)",
    "metasub.graph.prediction": "Intervallo di predizione ({level}%, approssimato)",
    "metasub.graph.estimate_row": "{name} · stima", "metasub.graph.prediction_row": "{name} · intervallo di predizione",
    "metasub.graph.null": "Nessun effetto ({value})", "metasub.graph.drawn": "Studi disegnati: {shown} su {estimated}",
    "metasub.graph.thousands": ".",
    "metasub.table.Subgroup studies": "Studi per sottogruppo",
    "metasub.table.Subgroup omitted rows": "Righe omesse (sottogruppi)", "metasub.table.Subgroups": "Sottogruppi",
    "metasub.table.Subgroup heterogeneity": "Eterogeneità dei sottogruppi",
    "metasub.table.Subgroup differences": "Differenze tra sottogruppi",
    "metasub.table.Subgroup pairs": "Confronti tra sottogruppi",
    "metasub.error.choice": "{field}: scegli una delle opzioni elencate.",
    "metasub.error.order_list": "Ordine dei sottogruppi: l’ordine salvato deve essere un elenco di livelli.",
    "metasub.error.order_twice": "Ordine dei sottogruppi: «{level}» compare due volte.",
    "metasub.error.per_group": "Studi per sottogruppo nel grafico: inserisci un numero intero da 1 a {limit}.",
    "metasub.error.exists": "Scegli una colonna esistente per Colonna dei sottogruppi: «{name}» non è nel foglio dati.",
    "metasub.error.unique": "I nomi delle colonne del foglio dati devono essere unici: «{name}» compare più volte.",
    "metasub.error.same": "Colonna dei sottogruppi: scegli una colonna diversa da {other}.",
    "metasub.error.flag": "Confronti a coppie tra sottogruppi: scegli attivo o disattivo.",
    "metasub.error.rows": "La meta-analisi per sottogruppi legge fino a {limit} righe; questo foglio ne ha {count}.",
    "metasub.error.few": "La meta-analisi per sottogruppi richiede almeno 2 studi con stima, errore standard e "
                         "sottogruppo; trovati {count}.",
    "metasub.error.one_level": "Colonna dei sottogruppi: gli studi usati appartengono a {count} sottogruppo; ne "
                               "servono almeno {low}.",
    "metasub.error.levels": "Colonna dei sottogruppi: gli studi usati appartengono a {count} sottogruppi; il limite è "
                            "{high}.",
    "metasub.error.singleton": "Eterogeneità dei sottogruppi: la tau² separata richiede almeno 2 studi in ogni "
                               "sottogruppo; un solo studio in: {names}. Scegli la tau² condivisa o l’effetto comune.",
    "metasub.error.shared_df": "Eterogeneità dei sottogruppi: la tau² condivisa richiede più studi che sottogruppi "
                               "(N − G > 0); ci sono {count} studi in {groups} sottogruppi.",
    "metasub.error.drawn": "Studi nel grafico: il grafico disegna uno per uno fino a {limit} studi e ne sono stimati "
                           "{count}. Scegli i pesi maggiori per sottogruppo o le sole sintesi dei sottogruppi; i fogli "
                           "conservano tutti gli studi.",
    "metasub.error.reml_decreasing": "Eterogeneità dei sottogruppi: la stima REML di tau² non è arrivata a "
                                     "convergenza (il criterio continua a diminuire).",
    "metasub.error.reml": "Eterogeneità dei sottogruppi: la stima REML di tau² non è arrivata a convergenza.",
    "metasub.error.range": "Stima: il risultato dei sottogruppi è fuori dall’intervallo rappresentabile.",
    "metasub.error.tau": "Errore standard: i valori non permettono di rappresentare tau² sulla scala di analisi.",
    "metasub.error.study_range": "Errore standard: la riga di origine {row} dà un intervallo fuori dall’intervallo "
                                 "rappresentabile.",
}

# Headers and fixed words of the result sheets: English → Italian (English shows the canonical text itself).
HEADERS_IT = {
    "Subgroup": "Sottogruppo", "Study": "Studio", "Source row": "Riga di origine", "Estimate": "Stima",
    "Standard error": "Errore standard", "Lower": "Inferiore", "Upper": "Superiore",
    "Weight in subgroup (%)": "Peso nel sottogruppo (%)", "Cause": "Causa", "Studies": "Studi",
    "SE (model scale)": "ES (scala del modello)", "Tau²": "Tau²", "Tau² status": "Stato di Tau²",
    "Q (tau² = 0)": "Q (tau² = 0)", "Q df": "gdl di Q", "Q p": "p di Q", "I² (%)": "I² (%)",
    "Prediction lower": "Predizione inferiore", "Prediction upper": "Predizione superiore",
    "Prediction status": "Stato della predizione", "Subgroups": "Sottogruppi", "Omitted rows": "Righe omesse",
    "Measure": "Misura", "Model scale": "Scala del modello", "Heterogeneity model": "Modello di eterogeneità",
    "Inference": "Inferenza", "Confidence level (%)": "Livello di confidenza (%)", "Residual df": "gdl residui",
    "Level changes": "Cambi dei livelli", "Test": "Test", "Statistic": "Statistica", "df": "gdl", "p": "p",
    "Weights": "Pesi", "Subgroup 1": "Sottogruppo 1", "Subgroup 2": "Sottogruppo 2", "Contrast": "Contrasto",
    "z": "z", "Holm p": "p di Holm", "Comparisons": "Confronti",
}
VALUES_IT = {
    "Interior optimum": "Ottimo interno", "Boundary at zero": "Al confine (zero)",
    "Fixed at zero (common effect)": "Fissata a zero (effetto comune)", "Wald": "Wald", "Wald plug-in": "Wald plug-in",
    "Cochran χ² (fixed weights)": "χ² di Cochran (pesi fissi)", "ln(ratio)": "ln(rapporto)",
    "Difference": "Differenza", "Ratio": "Rapporto",
    "Between subgroups (Q_M)": "Tra sottogruppi (Q_M)", "Residual heterogeneity (Q_E)": "Eterogeneità residua (Q_E)",
    "1/(v + τ²) of the model": "1/(v + τ²) del modello", "1/v (tau² = 0)": "1/v (tau² = 0)",
    "Difference (1 − 2)": "Differenza (1 − 2)", "Ratio of ratios (1 / 2)": "Rapporto tra rapporti (1 / 2)",
    "None": "Nessuno", "Not requested.": "Non richiesto.",
    "Not available: the common-effect model has no between-study variance.":
        "Non disponibile: il modello a effetto comune non ha varianza tra studi.",
    "Not available: needs at least 3 studies in the subgroup (t with m − 2 df).":
        "Non disponibile: servono almeno 3 studi nel sottogruppo (t con m − 2 gdl).",
    "Approximate: μ ± t(m − 2)·√(τ² + SE²).": "Approssimato: μ ± t(m − 2)·√(τ² + ES²).",
    "Common effect (tau² = 0)": "Effetto comune (tau² = 0)", "Shared tau² (REML)": "Tau² condivisa (REML)",
    "Separate tau² per subgroup (REML)": "Tau² separata per sottogruppo (REML)",
    "Estimate: blank": "Stima: vuota", "Estimate: excluded": "Stima: esclusa", "Estimate: not a number":
        "Stima: non è un numero", "Estimate: not finite": "Stima: non finita",
    "Estimate: ratio not positive": "Stima: rapporto non positivo", "Standard error: blank": "Errore standard: vuoto",
    "Standard error: excluded": "Errore standard: escluso", "Standard error: not a number":
        "Errore standard: non è un numero", "Standard error: not finite": "Errore standard: non finito",
    "Standard error: not positive": "Errore standard: non positivo", "Subgroup: blank": "Sottogruppo: vuoto",
    "Subgroup: excluded": "Sottogruppo: escluso",
}
CHANGES_IT = {"added at the end: ": "aggiunti in fondo: ", "no longer present: ": "non più presenti: "}
