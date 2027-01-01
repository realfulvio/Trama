"""English and Italian strings for the paired Wilcoxon Hodges–Lehmann estimate."""

EN = {
    "walsh.field.estimate": "Paired Hodges–Lehmann estimate",
    "walsh.field.level": "Paired Hodges–Lehmann level",
    "walsh.note.dialog": (
        "The estimate is the median of the Walsh averages of First minus Second. "
        "It is not the median of the raw differences. Zero differences stay in the estimate. "
        "The interval is two-sided; the alternative of the p value does not change it."
    ),
    "walsh.sheet": "Paired Hodges–Lehmann",
    "walsh.row.pairs": "Pairs",
    "walsh.row.zeros": "Zero differences",
    "walsh.row.averages": "Walsh averages",
    "walsh.row.zero_policy": "Zero convention",
    "walsh.row.direction": "Direction",
    "walsh.row.level": "Requested level",
    "walsh.row.estimate": "Estimate",
    "walsh.row.raw": "Raw median",
    "walsh.row.lower": "Lower limit",
    "walsh.row.upper": "Upper limit",
    "walsh.row.coverage": "Actual coverage",
    "walsh.row.index": "Critical index",
    "walsh.row.method": "Interval method",
    "walsh.row.outcome": "Outcome",
    "walsh.row.note": "Note",
    "walsh.outcome.ok": "Interval available",
    "walsh.outcome.zeros": "Zero differences are present",
    "walsh.outcome.ties": "Tied absolute differences or Walsh averages",
    "walsh.outcome.budget": "More than 60 pairs",
    "walsh.outcome.small": "Sample too small for the requested level",
    "walsh.outcome.unrepresentable": "A difference or Walsh average is not a finite number",
    "walsh.note.model": (
        "Paired pseudomedian: median of the Walsh averages of First minus Second. "
        "It is not the median of the raw differences."
    ),
    "walsh.note.zeros": "Zero differences stay in the estimate. This version omits the interval when a zero is present.",
    "walsh.note.ties": "Absolute differences or Walsh averages are tied. The estimate is kept; this version omits the interval.",
    "walsh.note.budget": "More than 60 pairs. The estimate is kept; this version omits the exact interval.",
    "walsh.note.small": "The sample is too small for the requested level. The estimate is kept; the interval is omitted.",
    "walsh.note.unrepresentable": "A difference or Walsh average is not finite. Estimate and interval are omitted.",
    "walsh.note.interval": "The interval is two-sided and does not follow the p-value alternative.",
    "walsh.direction": "First minus Second",
    "walsh.method": "Exact signed-rank",
    "walsh.zero.discard": "Discard",
    "walsh.zero.pratt": "Pratt",
}

IT = {
    "walsh.field.estimate": "Stima appaiata di Hodges–Lehmann",
    "walsh.field.level": "Livello della stima appaiata di Hodges–Lehmann",
    "walsh.note.dialog": (
        "La stima è la mediana delle medie di Walsh di Prima meno Seconda. "
        "Non è la mediana delle differenze grezze. Le differenze nulle restano nella stima. "
        "L'intervallo è bilaterale; il verso del valore p non lo cambia."
    ),
    "walsh.sheet": "Hodges–Lehmann appaiato",
    "walsh.row.pairs": "Coppie",
    "walsh.row.zeros": "Differenze nulle",
    "walsh.row.averages": "Medie di Walsh",
    "walsh.row.zero_policy": "Convenzione sugli zeri",
    "walsh.row.direction": "Direzione",
    "walsh.row.level": "Livello richiesto",
    "walsh.row.estimate": "Stima",
    "walsh.row.raw": "Mediana grezza",
    "walsh.row.lower": "Limite inferiore",
    "walsh.row.upper": "Limite superiore",
    "walsh.row.coverage": "Copertura effettiva",
    "walsh.row.index": "Indice critico",
    "walsh.row.method": "Metodo dell'intervallo",
    "walsh.row.outcome": "Esito",
    "walsh.row.note": "Nota",
    "walsh.outcome.ok": "Intervallo disponibile",
    "walsh.outcome.zeros": "Sono presenti differenze nulle",
    "walsh.outcome.ties": "Valori assoluti o medie di Walsh in pareggio",
    "walsh.outcome.budget": "Più di 60 coppie",
    "walsh.outcome.small": "Campione troppo piccolo per il livello richiesto",
    "walsh.outcome.unrepresentable": "Una differenza o una media di Walsh non è un numero finito",
    "walsh.note.model": (
        "Pseudomediana appaiata: mediana delle medie di Walsh di Prima meno Seconda. "
        "Non è la mediana delle differenze grezze."
    ),
    "walsh.note.zeros": "Le differenze nulle restano nella stima. Questa versione omette l'intervallo quando è presente uno zero.",
    "walsh.note.ties": "Valori assoluti o medie di Walsh in pareggio. La stima resta; questa versione omette l'intervallo.",
    "walsh.note.budget": "Più di 60 coppie. La stima resta; questa versione omette l'intervallo esatto.",
    "walsh.note.small": "Il campione è troppo piccolo per il livello richiesto. La stima resta; l'intervallo è omesso.",
    "walsh.note.unrepresentable": "Una differenza o una media di Walsh non è finita. Stima e intervallo sono omessi.",
    "walsh.note.interval": "L'intervallo è bilaterale e non segue il verso del valore p.",
    "walsh.direction": "Prima meno Seconda",
    "walsh.method": "Ranghi con segno esatti",
    "walsh.zero.discard": "Escludi",
    "walsh.zero.pratt": "Pratt",
}
