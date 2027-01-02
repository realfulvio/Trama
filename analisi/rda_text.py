"""Captions, hints and messages of the regularized discriminant analysis, in English and Italian.

Everything shared with the linear analysis (class, predictors, folds, new cases) stays in ``lda_text``. The English
``rda.error.`` and ``rda.note.`` entries are the exact sentences the engine writes; ``rda_labels`` shows the Italian
ones under the same keys. A placeholder appears once in a sentence. This module imports nothing from the package.
"""

EN = {
    "rda.method": "Regularized discriminant analysis",
    "rda.menu": "Regularized discriminant analysis…",
    "rda.graph.method": "Regularized discriminant loss graph",
    "rda.graph.sheet": "Candidate log-loss",
    "rda.field.share": "Covariance sharing a",
    "rda.field.sphere": "Spherical shrinkage b",
    "rda.field.automatic": "Automatic selection",
    "rda.caption.automatic": "12 combinations of a and b",
    "rda.caption.linked": "Link log-loss graph",
    "rda.hint.model": "a from 0 (each class keeps its own covariance, as in the quadratic analysis) to 1 (one common "
                      "covariance, as in the linear analysis). b from 0 (nothing added) to 1 (the same variance in every "
                      "direction). The predictors stay in the worksheet units.",
    "rda.hint.chosen": "a and b are chosen automatically on the Validation page.",
    "rda.hint.automatic": "Compares a = 0, 0.5, 1 with b = 0, 0.1, 0.5, 1 and keeps the lowest mean log-loss outside "
                          "the fold. A combination that fails in even one fold is left out.",
    "rda.hint.linked": "Draws the log-loss of every combination and marks the chosen one.",
    "rda.hint.counts": "Row and class counts will appear in the results after calculation.",
    "rda.table.covariance": "Effective covariance matrices",
    "rda.table.candidates": "Candidate parameters",
    "rda.header.Candidate": "Candidate",
    "rda.header.Out-of-fold log-loss": "Out-of-fold log-loss",
    "rda.header.Status": "Status",
    "rda.header.Reason": "Reason",
    "rda.header.Degrees of freedom": "Degrees of freedom",
    "rda.value.Selected": "Selected",
    "rda.value.Valid": "Valid",
    "rda.value.Not estimable": "Not estimable",
    "rda.value.Fixed": "Fixed",
    "rda.value.Lowest out-of-fold log-loss": "Lowest out-of-fold log-loss",
    "rda.value.None can be estimated": "None can be estimated",
    "rda.item.Parameter choice": "Parameter choice",
    "rda.item.Covariance sharing a": "Covariance sharing a",
    "rda.item.Spherical shrinkage b": "Spherical shrinkage b",
    "rda.item.Candidates compared": "Candidates compared",
    "rda.item.Candidates not estimable": "Candidates not estimable",
    "rda.item.Out-of-fold log-loss": "Out-of-fold log-loss",
    "rda.item.Out-of-fold log-loss used for the choice": "Out-of-fold log-loss used for the choice",
    "rda.note.model": "Covariance of a class: C = (1 − b) M + b tr(M)/p I, with M = (1 − a) S + a Sp, S the sample "
                      "covariance of the class and Sp the pooled one. Score: log(prior) − ½ [log det C + (x − mean)ᵀ C⁻¹ "
                      "(x − mean)]. The largest score wins; scores equal within 1e-12 go to the first class.",
    "rda.note.units": "The predictors are used in the worksheet units. b adds the same variance to every predictor, so "
                      "the result depends on those units.",
    "rda.note.loss": "Log-loss: mean over the rows of −log of the probability given to the observed class, without "
                     "clipping. It is computed from the scores, so a probability shown as 0 still has a finite loss.",
    "rda.note.choice": "a and b have the lowest log-loss among the combinations estimable in every fold; within 1e-12 the "
                       "first one wins. The model was then estimated again on every row used.",
    "rda.note.optimistic": "The same folds chose a and b: their log-loss, accuracy and recall are optimistic and are not an "
                           "independent estimate of the error. New cases take no part in the choice.",
    "rda.note.no_choice": "No combination of a and b can be estimated in every fold, so none was chosen and no row was "
                          "classified. The reasons are in the table of the candidates.",
    "rda.note.no_refit": "The chosen combination cannot be estimated on all the rows used, so no row was classified. "
                         "{problem}",
    "rda.error.parameter": "{name} must be a number from 0 to 1, not {value}.",
    "rda.error.automatic_flag": "Automatic selection must be on or off, not {value}.",
    "rda.error.automatic_folds": "The automatic choice of a and b needs the fold validation: turn it on and choose the "
                                 "fold column.",
    "rda.error.scores": "Fold {fold}: some rows have scores too large to be represented. Rescale the predictors.",
    "rda.error.class": "Class {label}. {problem}",
    "rda.error.fold": "Fold {fold}, class {label}. {problem}",
    "rda.error.constant": "The covariance matrix is not positive definite: the predictor {name} does not vary. Raise a or "
                          "b, or remove the predictor.",
    "rda.error.collinear": "The covariance matrix is not positive definite: the predictor {name} is a linear combination "
                           "of {others}. Raise a or b, or remove a predictor.",
    "rda.error.null_class": "Every predictor is constant in the class, so b has no variance to spread. Raise a above 0 to "
                            "use the covariance of the other classes.",
    "rda.error.null": "Every predictor is constant within every class: no value of a and b gives a usable covariance.",
    "rda.error.extreme": "The values are too large or too small for results that can be represented: rescale the "
                         "predictors.",
    "rda.error.fold_only": "Fold {fold}. {problem}",
    "rda.graph.missing": "Recalculate the regularized analysis with the automatic choice of a and b to draw this graph.",
    "rda.graph.x": "Spherical shrinkage b",
    "rda.graph.y": "Out-of-fold log-loss",
    "rda.graph.line": "a = {a}",
    "rda.graph.chosen": "Chosen: a = {a}, b = {b}",
    "rda.graph.line_gaps": "a = {a} (not estimable: b = {values})",
    "rda.graph.none": "No combination can be estimated in every fold",
}

IT = {
    "rda.method": "Analisi discriminante regolarizzata",
    "rda.menu": "Analisi discriminante regolarizzata…",
    "rda.graph.method": "Grafico della perdita della discriminante regolarizzata",
    "rda.graph.sheet": "Log-loss delle combinazioni",
    "rda.field.share": "Condivisione della covarianza a",
    "rda.field.sphere": "Contrazione sferica b",
    "rda.field.automatic": "Scelta automatica",
    "rda.caption.automatic": "12 combinazioni di a e b",
    "rda.caption.linked": "Collega il grafico della log-loss",
    "rda.hint.model": "a va da 0 (ogni classe tiene la propria covarianza, come nella quadratica) a 1 (una covarianza "
                      "comune, come nella lineare). b va da 0 (nessuna aggiunta) a 1 (stessa varianza in ogni direzione). "
                      "I predittori restano nelle unità del foglio.",
    "rda.hint.chosen": "a e b sono scelti automaticamente nella pagina Validazione.",
    "rda.hint.automatic": "Confronta a = 0; 0,5; 1 con b = 0; 0,1; 0,5; 1 e tiene la log-loss media più bassa fuori dal "
                          "fold. Se anche un solo fold non permette la stima, la combinazione è esclusa.",
    "rda.hint.linked": "Disegna la log-loss di ogni combinazione e segna quella scelta.",
    "rda.hint.counts": "Il conteggio delle righe e delle classi comparirà nei risultati dopo il calcolo.",
    "rda.table.covariance": "Matrici di covarianza effettive",
    "rda.table.candidates": "Combinazioni confrontate",
    "rda.header.Candidate": "Combinazione",
    "rda.header.Out-of-fold log-loss": "Log-loss fuori fold",
    "rda.header.Status": "Stato",
    "rda.header.Reason": "Motivo",
    "rda.header.Degrees of freedom": "Gradi di libertà",
    "rda.value.Selected": "Scelta",
    "rda.value.Valid": "Valida",
    "rda.value.Not estimable": "Non stimabile",
    "rda.value.Fixed": "Valori fissati",
    "rda.value.Lowest out-of-fold log-loss": "Log-loss fuori fold più bassa",
    "rda.value.None can be estimated": "Nessuna combinazione stimabile",
    "rda.item.Parameter choice": "Scelta dei parametri",
    "rda.item.Covariance sharing a": "Condivisione della covarianza a",
    "rda.item.Spherical shrinkage b": "Contrazione sferica b",
    "rda.item.Candidates compared": "Combinazioni confrontate",
    "rda.item.Candidates not estimable": "Combinazioni non stimabili",
    "rda.item.Out-of-fold log-loss": "Log-loss fuori fold",
    "rda.item.Out-of-fold log-loss used for the choice": "Log-loss fuori fold usata per la scelta",
    "rda.note.model": "Covarianza di una classe: C = (1 − b) M + b tr(M)/p I, con M = (1 − a) S + a Sp, S la covarianza "
                      "campionaria della classe e Sp quella comune. Punteggio: log(a priori) − ½ [log det C + (x − media)ᵀ "
                      "C⁻¹ (x − media)]. Vince il punteggio più alto; a parità entro 1e-12 vale la prima classe.",
    "rda.note.units": "I predittori sono usati nelle unità del foglio. b aggiunge la stessa varianza a tutti i predittori, "
                      "quindi il risultato dipende da quelle unità.",
    "rda.note.loss": "Log-loss: media sulle righe di −log della probabilità data alla classe osservata, senza tagli. È "
                     "calcolata dai punteggi, quindi anche una probabilità mostrata come 0 ha una perdita finita.",
    "rda.note.choice": "a e b hanno la log-loss più bassa fra le combinazioni stimabili in tutti i fold; entro 1e-12 vale "
                       "la prima. Il modello è stato poi ristimato su tutte le righe usate.",
    "rda.note.optimistic": "Gli stessi fold hanno scelto a e b: la loro log-loss, l’accuratezza e il richiamo sono "
                           "ottimistici e non sono una stima indipendente dell’errore. I nuovi casi non entrano nella scelta.",
    "rda.note.no_choice": "Nessuna combinazione di a e b è stimabile in tutti i fold: non ne è stata scelta alcuna e nessuna "
                          "riga è stata classificata. I motivi sono nella tabella delle combinazioni.",
    "rda.note.no_refit": "La combinazione scelta non è stimabile su tutte le righe usate, quindi nessuna riga è stata "
                         "classificata. {problem}",
    "rda.error.parameter": "{name} deve essere un numero da 0 a 1, non {value}.",
    "rda.error.automatic_flag": "La scelta automatica deve essere attiva o no, non {value}.",
    "rda.error.automatic_folds": "La scelta automatica di a e b richiede la validazione per fold: attivala e scegli la "
                                 "colonna dei fold.",
    "rda.error.scores": "Fold {fold}: alcune righe hanno punteggi troppo grandi per essere rappresentati. Riscala i "
                        "predittori.",
    "rda.error.class": "Classe {label}. {problem}",
    "rda.error.fold": "Fold {fold}, classe {label}. {problem}",
    "rda.error.constant": "La matrice di covarianza non è definita positiva: il predittore {name} non varia. Aumenta a o "
                          "b, oppure togli il predittore.",
    "rda.error.collinear": "La matrice di covarianza non è definita positiva: il predittore {name} è una combinazione "
                           "lineare di {others}. Aumenta a o b, oppure togli un predittore.",
    "rda.error.null_class": "Tutti i predittori sono costanti nella classe, quindi b non ha varianza da distribuire. Porta a "
                            "sopra 0 per usare la covarianza delle altre classi.",
    "rda.error.null": "Tutti i predittori sono costanti entro ogni classe: nessun valore di a e b dà una covarianza "
                      "utilizzabile.",
    "rda.error.extreme": "I valori sono troppo grandi o troppo piccoli per risultati rappresentabili: riscala i "
                         "predittori.",
    "rda.error.fold_only": "Fold {fold}. {problem}",
    "rda.graph.missing": "Ricalcola l’analisi regolarizzata con la scelta automatica di a e b per disegnare questo grafico.",
    "rda.graph.x": "Contrazione sferica b",
    "rda.graph.y": "Log-loss fuori fold",
    "rda.graph.line": "a = {a}",
    "rda.graph.chosen": "Scelta: a = {a}, b = {b}",
    "rda.graph.line_gaps": "a = {a} (non stimabile: b = {values})",
    "rda.graph.none": "Nessuna combinazione è stimabile in tutti i fold",
}
