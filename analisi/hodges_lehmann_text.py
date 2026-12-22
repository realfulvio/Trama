"""English and Italian strings for the Mann–Whitney Hodges–Lehmann estimate."""

EN = {
    "hl.field.estimate": "Hodges–Lehmann estimate",
    "hl.field.level": "Hodges–Lehmann level",
    "hl.choice.90": "90%",
    "hl.choice.95": "95%",
    "hl.choice.99": "99%",
    "hl.note.dialog": (
        "The estimate is the median of all differences, {first} minus {second}, under a shift model. "
        "It is not the difference of the two sample medians. The interval is two-sided; "
        "the alternative of the p value does not change it."
    ),
    "hl.note.dialog_pending": (
        "The estimate is the median of all differences, first group minus second group, under a shift model. "
        "It is not the difference of the two sample medians. The interval is two-sided; "
        "the alternative of the p value does not change it."
    ),
    "hl.sheet": "Hodges–Lehmann",
    "hl.row.first": "First group",
    "hl.row.second": "Second group",
    "hl.row.n_first": "N first",
    "hl.row.n_second": "N second",
    "hl.row.differences": "Differences",
    "hl.row.direction": "Direction",
    "hl.row.level": "Requested level",
    "hl.row.estimate": "Estimate",
    "hl.row.lower": "Lower limit",
    "hl.row.upper": "Upper limit",
    "hl.row.coverage": "Actual coverage",
    "hl.row.index": "Critical index",
    "hl.row.outcome": "Outcome",
    "hl.row.note": "Note",
    "hl.outcome.ok": "Interval available",
    "hl.outcome.ties": "Ties in the pooled observations",
    "hl.outcome.budget": "More than 60 observations",
    "hl.outcome.insufficient": "No admissible critical index",
    "hl.outcome.unrepresentable": "A pairwise difference is not a finite number",
    "hl.note.model": "Shift estimate: median of all differences, first group minus second group.",
    "hl.note.ties": "Ties in the pooled observations. The estimate is kept; this version omits the interval.",
    "hl.note.budget": "More than 60 observations. The estimate is kept; this version omits the interval.",
    "hl.note.insufficient": "No admissible critical index. The estimate is kept; the interval is omitted.",
    "hl.note.unrepresentable": "A pairwise difference is not finite. Estimate and interval are omitted.",
    "hl.note.interval": "The interval is two-sided and does not follow the p-value alternative.",
    "hl.direction": "{first} minus {second}",
}

IT = {
    "hl.field.estimate": "Stima di Hodges–Lehmann",
    "hl.field.level": "Livello di Hodges–Lehmann",
    "hl.choice.90": "90%",
    "hl.choice.95": "95%",
    "hl.choice.99": "99%",
    "hl.note.dialog": (
        "La stima è la mediana di tutte le differenze, {first} meno {second}, in un modello di traslazione. "
        "Non è la differenza fra le due mediane campionarie. L'intervallo è bilaterale; "
        "il verso del valore p non lo cambia."
    ),
    "hl.note.dialog_pending": (
        "La stima è la mediana di tutte le differenze, primo gruppo meno secondo gruppo, in un modello di traslazione. "
        "Non è la differenza fra le due mediane campionarie. L'intervallo è bilaterale; "
        "il verso del valore p non lo cambia."
    ),
    "hl.sheet": "Hodges–Lehmann",
    "hl.row.first": "Primo gruppo",
    "hl.row.second": "Secondo gruppo",
    "hl.row.n_first": "N primo",
    "hl.row.n_second": "N secondo",
    "hl.row.differences": "Differenze",
    "hl.row.direction": "Direzione",
    "hl.row.level": "Livello richiesto",
    "hl.row.estimate": "Stima",
    "hl.row.lower": "Limite inferiore",
    "hl.row.upper": "Limite superiore",
    "hl.row.coverage": "Copertura effettiva",
    "hl.row.index": "Indice critico",
    "hl.row.outcome": "Esito",
    "hl.row.note": "Nota",
    "hl.outcome.ok": "Intervallo disponibile",
    "hl.outcome.ties": "Pareggi nelle osservazioni unite",
    "hl.outcome.budget": "Più di 60 osservazioni",
    "hl.outcome.insufficient": "Nessun indice critico ammissibile",
    "hl.outcome.unrepresentable": "Una differenza a coppie non è un numero finito",
    "hl.note.model": "Stima di traslazione: mediana di tutte le differenze, primo gruppo meno secondo gruppo.",
    "hl.note.ties": "Pareggi nelle osservazioni unite. La stima resta; questa versione omette l'intervallo.",
    "hl.note.budget": "Più di 60 osservazioni. La stima resta; questa versione omette l'intervallo.",
    "hl.note.insufficient": "Nessun indice critico ammissibile. La stima resta; l'intervallo è omesso.",
    "hl.note.unrepresentable": "Una differenza a coppie non è finita. Stima e intervallo sono omessi.",
    "hl.note.interval": "L'intervallo è bilaterale e non segue il verso del valore p.",
    "hl.direction": "{first} meno {second}",
}
