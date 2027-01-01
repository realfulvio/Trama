"""Bilingual labels and field diagnostics for quadratic discrimination."""
EN = {
    "qda.hint.counts": "Row and class counts will appear in the results after calculation.",
    "qda.method": "Quadratic discriminant analysis",
    "qda.menu": "Quadratic discriminant analysis…",
    "qda.graph.method": "Quadratic decision region graph",
    "qda.graph.sheet": "Decision regions",
    "qda.points": "Decision region points",
    "qda.covariance": "Class covariance matrices",
    "qda.df": "Degrees of freedom",
    "qda.hint.model": "Each class has its own covariance matrix. Each needs more usable rows than predictors, "
                      "including in every training fold. Predictors must be linearly independent within each class.",
    "qda.hint.linked": "With exactly two predictors, show the decision regions and observations in their original "
                       "units. Hollow markers show new cases.",
    "qda.linked": "Link decision region graph",
    "qda.note.model": "Each class uses its own sample covariance. The largest score wins. Ties within 1e-12 "
                      "go to the first class in worksheet order.",
    "qda.note.regions": "Coordinates in worksheet units. X = {x}, Y = {y}. The shaded regions use the full model.",
    "qda.note.no_graph": "The decision region graph requires exactly two predictors.",
    "qda.error.class": "Class {label}. {problem}",
    "qda.error.fold": "Fold {fold}, class {label}. {problem}",
    "qda.error.scores": "Fold {fold} produced non-finite scores. Rescale the predictors.",
    "qda.graph.missing": "Recalculate the quadratic analysis with exactly two predictors to draw decision regions.",
}
IT = {
    "qda.hint.counts": "Il conteggio delle righe e delle classi comparirà nei risultati dopo il calcolo.",
    "qda.method": "Analisi discriminante quadratica",
    "qda.menu": "Analisi discriminante quadratica…",
    "qda.graph.method": "Grafico delle regioni di decisione quadratiche",
    "qda.graph.sheet": "Regioni di decisione",
    "qda.points": "Punti delle regioni di decisione",
    "qda.covariance": "Matrici di covarianza per classe",
    "qda.df": "Gradi di libertà",
    "qda.hint.model": "Ogni classe ha una propria matrice di covarianza e richiede più righe utilizzabili che "
                      "predittori, anche in ogni campione di addestramento. I predittori devono essere linearmente "
                      "indipendenti in ogni classe.",
    "qda.hint.linked": "Con esattamente due predittori il grafico mostra le regioni di decisione e le osservazioni "
                       "nelle unità originali. I simboli vuoti indicano i nuovi casi.",
    "qda.linked": "Collega il grafico delle regioni di decisione",
    "qda.note.model": "Ogni classe usa la propria covarianza campionaria. Vince il punteggio più alto. A parità "
                      "entro 1e-12 prevale la prima classe in ordine di comparsa nel foglio.",
    "qda.note.regions": "Coordinate nelle unità del foglio. X = {x}, Y = {y}. Le aree colorate usano il modello completo.",
    "qda.note.no_graph": "Il grafico delle regioni di decisione richiede esattamente due predittori.",
    "qda.error.class": "Classe {label}. {problem}",
    "qda.error.fold": "Gruppo {fold}, classe {label}. {problem}",
    "qda.error.scores": "Il gruppo {fold} ha prodotto punteggi non finiti. Riscala i predittori.",
    "qda.graph.missing": "Ricalcola l’analisi quadratica con esattamente due predittori per tracciare le regioni.",
}
