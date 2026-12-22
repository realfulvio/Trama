"""English and Italian text of the process capability analysis: captions, notes, sheets, headers, words and messages.

A leaf module (it imports nothing from Trama), so the engine takes its messages from here and ``i18n`` merges the
catalogs without a cycle. The engine raises the English text; ``translate_message`` with the prefix ``pcap.error.``
shows it in the active language. ``{field}`` is a canonical field name (the dialog shows its caption); every other
placeholder is a worksheet value or a number copied literally. Recipes, sheets and columns stay English.
"""

INTERFACE = {
    "method": ("Process capability", "Capacità di processo"),
    "menu": ("Process capability…", "Capacità di processo…"),
    "tab.data": ("Data", "Dati"),
    "tab.specification": ("Specification", "Specifica"),
    "field.values": ("Measurement", "Misura"),
    "field.subgroup": ("Subgroup", "Sottogruppo"),
    "field.id": ("Row identifier (optional)", "Identificativo di riga (facoltativo)"),
    "field.lsl": ("Lower specification limit (LSL)", "Limite di specifica inferiore (LSL)"),
    "field.usl": ("Upper specification limit (USL)", "Limite di specifica superiore (USL)"),
    "field.unit": ("Unit (optional)", "Unità di misura (facoltativa)"),
    "field.histogram": ("Add the histogram with the specification limits",
                        "Aggiungi l’istogramma con i limiti di specifica"),
    "name.id": ("Row identifier", "Identificativo di riga"),
    "name.lsl": ("Lower specification limit", "Limite di specifica inferiore"),
    "name.usl": ("Upper specification limit", "Limite di specifica superiore"),
    "name.unit": ("Unit", "Unità di misura"),
    "name.histogram": ("Histogram", "Istogramma"),
    "caption.none": ("None", "Nessuno"),
    "caption.missing_column": ("{column} (missing)", "{column} (mancante)"),
    "placeholder.limit": ("Not set", "Non impostato"),
    "placeholder.unit": ("e.g. mm", "per es. mm"),
    "note.data": (
        "One continuous measurement and the subgroup of each row. Rows with the same subgroup value form one "
        "subgroup wherever they are in the worksheet (subgroups in order of first appearance). Rows with a blank, "
        "excluded, non-numeric or infinite measurement, or without a subgroup, are left out and listed. Nothing in "
        "the worksheet changes.",
        "Una misura continua e il sottogruppo di ogni riga. Le righe con lo stesso valore di sottogruppo formano un "
        "sottogruppo ovunque si trovino nel foglio (sottogruppi in ordine di prima comparsa). Le righe con misura "
        "vuota, esclusa, non numerica o infinita, oppure senza sottogruppo, sono escluse ed elencate. Il foglio non "
        "viene modificato."),
    "note.limits": (
        "Specification limits come from the requirement, not from the data: they are not control limits. Set at "
        "least one; with both, LSL must be below USL. A measurement exactly on a limit is within specification. "
        "Decimal comma accepted.",
        "I limiti di specifica vengono dal requisito, non dai dati: non sono limiti di controllo. Impostane almeno "
        "uno; con entrambi, LSL deve essere minore di USL. Una misura esattamente sul limite è conforme. Virgola "
        "decimale accettata."),
    "note.indices": (
        "Cp, Cpk, Cpl and Cpu use the within-subgroup SD (pooled over the subgroups, N − k degrees of freedom); "
        "Pp, Ppk, Ppl and Ppu use the overall SD (N − 1). No c4 correction. With one limit only the one-sided index "
        "of that side is given. Indices describe the data: their reading depends on the stability and on the "
        "distribution of the process; no defect rate is predicted and no verdict is given.",
        "Cp, Cpk, Cpl e Cpu usano la DS entro i sottogruppi (combinata sui sottogruppi, N − k gradi di libertà); "
        "Pp, Ppk, Ppl e Ppu usano la DS complessiva (N − 1). Nessuna correzione c4. Con un solo limite si dà solo "
        "l’indice unilaterale di quel lato. Gli indici descrivono i dati: la loro lettura dipende dalla stabilità e "
        "dalla distribuzione del processo; non si prevede alcun tasso di difetti e non si dà alcun verdetto."),
    "graph.method": ("Process capability histogram", "Istogramma della capacità di processo"),
    "graph.sheet": ("Capability histogram", "Istogramma di capacità"),
    "graph.title": ("Process capability histogram", "Istogramma della capacità di processo"),
    "graph.x": ("Measurement", "Misura"),
    "graph.x_unit": ("{column} ({unit})", "{column} ({unit})"),
    "graph.y": ("Density", "Densità"),
    "graph.bars": ("Observed (density)", "Osservato (densità)"),
    "graph.within": ("Normal, within SD = {sd}", "Normale, DS entro = {sd}"),
    "graph.overall": ("Normal, overall SD = {sd}", "Normale, DS complessiva = {sd}"),
    "graph.lsl": ("LSL = {value}", "LSL = {value}"),
    "graph.usl": ("USL = {value}", "USL = {value}"),
    "graph.off_scale": ("{label} (off scale)", "{label} (fuori scala)"),
    "graph.mean": ("Mean = {value}", "Media = {value}"),
    "graph.missing": ("The capability histogram needs the histogram sheet of its analysis.",
                      "L’istogramma di capacità richiede il foglio dell’istogramma della sua analisi."),
    "select.show_rows": ("Show source rows", "Mostra righe sorgenti"),
    "select.no_source": ("Select a row of Discarded rows or Outside specification first.",
                         "Seleziona prima una riga di Righe scartate o Fuori specifica."),
    "select.stale": ("The result is out of date: recalculate it before opening its rows.",
                     "Il risultato non è aggiornato: ricalcolalo prima di aprire le righe."),
    "notice.reading": (
        "Capability indices summarise the observed data. They are meaningful for a stable process (see the control "
        "charts) and their reading depends on the distribution; no defect rate is predicted and no conformity "
        "verdict is given.",
        "Gli indici di capacità riassumono i dati osservati. Hanno senso per un processo stabile (vedi le carte di "
        "controllo) e la loro lettura dipende dalla distribuzione; non si prevede alcun tasso di difetti e non si "
        "dà alcun verdetto di conformità."),
    "notice.no_within": (
        "Every subgroup has a single measurement: the within-subgroup SD has no degrees of freedom, so Cp, Cpk, Cpl "
        "and Cpu are not estimated.",
        "Ogni sottogruppo ha una sola misura: la DS entro i sottogruppi non ha gradi di libertà, quindi Cp, Cpk, Cpl "
        "e Cpu non sono stimati."),
    "notice.zero_within": (
        "The within-subgroup SD is zero: Cp, Cpk, Cpl and Cpu are not estimable.",
        "La DS entro i sottogruppi è zero: Cp, Cpk, Cpl e Cpu non sono stimabili."),
    "notice.zero_overall": (
        "Every valid measurement has the same value: the overall SD is zero and no index is estimable.",
        "Tutte le misure valide hanno lo stesso valore: la DS complessiva è zero e nessun indice è stimabile."),
}

ERRORS = {
    "column": ("Choose the column for {field}.", "Scegli la colonna per {field}."),
    "exists": ("The column {name} chosen for {field} is not in the worksheet.",
               "La colonna {name} scelta per {field} non è nel foglio."),
    "unique": ("The worksheet has more than one column named {name}.",
               "Il foglio ha più di una colonna chiamata {name}."),
    "reused": ("{name} is already used by another field: choose a different column for {field}.",
               "{name} è già usata da un altro campo: scegli una colonna diversa per {field}."),
    "limit": ("{field} must be a finite number, or blank.", "{field} deve essere un numero finito, oppure vuoto."),
    "no_limit": ("Set at least one specification limit (LSL or USL).",
                 "Imposta almeno un limite di specifica (LSL o USL)."),
    "limits_order": ("The lower specification limit must be below the upper one.",
                     "Il limite di specifica inferiore deve essere minore di quello superiore."),
    "unit": ("The unit must be text of at most 40 characters on one line.",
             "L’unità di misura deve essere un testo di al massimo 40 caratteri su una riga."),
    "flag": ("{field} must be on or off.", "{field} deve essere attivo o spento."),
    "too_few": ("Process capability needs at least two valid measurements with a subgroup; {count} found.",
                "La capacità di processo richiede almeno due misure valide con un sottogruppo; trovate: {count}."),
    "rows": ("Process capability reads up to {limit} rows; this worksheet has {count}.",
             "La capacità di processo legge fino a {limit} righe; questo foglio ne ha {count}."),
}

SHEETS = {
    "Capability summary": ("Summary", "Riepilogo"),
    "Capability indices": ("Indices", "Indici"),
    "Capability subgroups": ("Subgroups", "Sottogruppi"),
    "Capability discarded rows": ("Discarded rows", "Righe scartate"),
    "Capability out-of-specification rows": ("Outside specification", "Fuori specifica"),
    "Capability histogram": ("Histogram data", "Dati dell’istogramma"),
    "Capability settings": ("Settings", "Impostazioni"),
}

HEADERS = {
    "Statistic": ("Statistic", "Statistica"), "Value": ("Value", "Valore"), "Setting": ("Setting", "Impostazione"),
    "Index": ("Index", "Indice"), "Dispersion": ("Dispersion", "Dispersione"), "Side": ("Side", "Lato"),
    "SD used": ("SD used", "DS usata"), "Formula": ("Formula", "Formula"), "Note": ("Note", "Nota"),
    "Subgroup": ("Subgroup", "Sottogruppo"), "n": ("n", "n"), "Mean": ("Mean", "Media"), "SD": ("SD", "DS"),
    "SS within": ("SS within", "SQ entro"), "df": ("df", "gdl"),
    "Source row": ("Source row", "Riga sorgente"), "Row identifier": ("Row identifier", "Identificativo"),
    "Reason": ("Reason", "Motivo"), "Measurement": ("Measurement", "Misura"), "Limit": ("Limit", "Limite"),
    "Beyond the limit by": ("Beyond the limit by", "Oltre il limite di"),
    "Bin": ("Bin", "Classe"), "Lower edge": ("Lower edge", "Estremo inferiore"),
    "Upper edge": ("Upper edge", "Estremo superiore"), "Count": ("Count", "Conteggio"),
    "Density": ("Density", "Densità"), "Within SD": ("Within SD", "DS entro"),
    "Overall SD": ("Overall SD", "DS complessiva"), "LSL": ("LSL", "LSL"), "USL": ("USL", "USL"),
    "N": ("N", "N"), "Unit": ("Unit", "Unità"), "Column": ("Column", "Colonna"),
}

# Fixed words of the result tables (dispersions, sides, notes, reasons).
WORDS = {
    "Within subgroups": "Entro i sottogruppi", "Overall": "Complessiva",
    "Lower": "Inferiore", "Upper": "Superiore", "Width": "Ampiezza", "Critical side": "Lato critico",
    "Below LSL": "Sotto LSL", "Above USL": "Sopra USL",
    "missing": "vuota", "excluded": "esclusa", "not a number": "non numerica", "not finite": "non finita",
    "subgroup missing": "sottogruppo vuoto",
    "Not defined: LSL is not set": "Non definito: LSL non impostato",
    "Not defined: USL is not set": "Non definito: USL non impostato",
    "Not defined: needs both limits": "Non definito: servono entrambi i limiti",
    "One-sided: only LSL is set (Cpk = Cpl)": "Unilaterale: solo LSL impostato (Cpk = Cpl)",
    "One-sided: only USL is set (Cpk = Cpu)": "Unilaterale: solo USL impostato (Cpk = Cpu)",
    "One-sided: only LSL is set (Ppk = Ppl)": "Unilaterale: solo LSL impostato (Ppk = Ppl)",
    "One-sided: only USL is set (Ppk = Ppu)": "Unilaterale: solo USL impostato (Ppk = Ppu)",
    "Not estimable: no within-subgroup degrees of freedom":
        "Non stimabile: nessun grado di libertà entro i sottogruppi",
    "Not estimable: the within-subgroup SD is zero": "Non stimabile: la DS entro i sottogruppi è zero",
    "Not estimable: the overall SD is zero": "Non stimabile: la DS complessiva è zero",
    "Negative: the mean is beyond this limit": "Negativo: la media è oltre questo limite",
    "Not set": "Non impostato", "None": "Nessuna",
}

# Names and fixed sentences of the summary and settings sheets.
SETTINGS = {
    "Valid measurements N": "Misure valide N", "Subgroups k": "Sottogruppi k",
    "Single-measurement subgroups": "Sottogruppi con una sola misura", "Rows discarded": "Righe scartate",
    "Mean": "Media", "Within-subgroup SD": "DS entro i sottogruppi",
    "Within-subgroup degrees of freedom (N − k)": "Gradi di libertà entro i sottogruppi (N − k)",
    "Overall SD": "DS complessiva", "Overall degrees of freedom (N − 1)": "Gradi di libertà complessivi (N − 1)",
    "Lower specification limit (LSL)": "Limite di specifica inferiore (LSL)",
    "Upper specification limit (USL)": "Limite di specifica superiore (USL)",
    "Below LSL (count)": "Sotto LSL (conteggio)", "Above USL (count)": "Sopra USL (conteggio)",
    "Outside specification (count)": "Fuori specifica (conteggio)",
    "Below LSL (share)": "Sotto LSL (quota)", "Above USL (share)": "Sopra USL (quota)",
    "Outside specification (share)": "Fuori specifica (quota)",
    "Below LSL (observed PPM)": "Sotto LSL (PPM osservate)", "Above USL (observed PPM)": "Sopra USL (PPM osservate)",
    "Outside specification (observed PPM)": "Fuori specifica (PPM osservate)",
    "Measurement column": "Colonna della misura", "Subgroup column": "Colonna del sottogruppo",
    "Row identifier column": "Colonna dell’identificativo", "Unit": "Unità di misura",
    "Subgroups": "Sottogruppi", "Mean formula": "Formula della media",
    "Within-subgroup SD formula": "Formula della DS entro", "Overall SD formula": "Formula della DS complessiva",
    "Bias correction": "Correzione della distorsione", "Index formulas": "Formule degli indici",
    "Counts": "Conteggi", "Reading": "Lettura", "Reference": "Riferimento",
    "Rows with the same value form one subgroup, in order of first appearance":
        "Le righe con lo stesso valore formano un sottogruppo, in ordine di prima comparsa",
    "Weighted by the number of measurements: the mean of the N valid values":
        "Pesata per il numero di misure: la media delle N misure valide",
    "√(Σ over subgroups of Σ (x − subgroup mean)² / (N − k)); a single-measurement subgroup adds no degrees of "
    "freedom":
        "√(Σ sui sottogruppi di Σ (x − media del sottogruppo)² / (N − k)); un sottogruppo con una sola misura non "
        "aggiunge gradi di libertà",
    "√(Σ (x − mean)² / (N − 1))": "√(Σ (x − media)² / (N − 1))",
    "None (no c4)": "Nessuna (niente c4)",
    "lower = (mean − LSL)/(3s), upper = (USL − mean)/(3s), width = (USL − LSL)/(6s), critical side = the smaller "
    "side; C indices with the within SD, P indices with the overall SD":
        "inferiore = (media − LSL)/(3s), superiore = (USL − media)/(3s), ampiezza = (USL − LSL)/(6s), lato critico "
        "= il lato minore; indici C con la DS entro, indici P con la DS complessiva",
    "Observed: strictly below LSL or strictly above USL; a value on a limit is within specification":
        "Osservati: strettamente sotto LSL o strettamente sopra USL; un valore sul limite è conforme",
    "The indices describe the data; they assume a stable process and their reading depends on the distribution. "
    "No tail-based defect prediction and no conformity verdict":
        "Gli indici descrivono i dati; presuppongono un processo stabile e la loro lettura dipende dalla "
        "distribuzione. Nessuna previsione di difetti dalle code e nessun verdetto di conformità",
    "NIST/SEMATECH e-Handbook of Statistical Methods, §6.1.6 (Process capability)":
        "NIST/SEMATECH e-Handbook of Statistical Methods, §6.1.6 (Capacità di processo)",
}

PREFIX = "pcap."
ERROR_PREFIX = PREFIX + "error."
SHEET_PREFIX, HEADER_PREFIX = PREFIX + "sheet.", PREFIX + "header."
MESSAGES = {key: english for key, (english, _) in ERRORS.items()}
TEXT = {key: english for key, (english, _) in INTERFACE.items()}

EN, IT = {}, {}
for _key, (_english, _italian) in INTERFACE.items():
    EN[PREFIX + _key], IT[PREFIX + _key] = _english, _italian
for _key, (_english, _italian) in ERRORS.items():
    EN[ERROR_PREFIX + _key], IT[ERROR_PREFIX + _key] = _english, _italian
for _key, (_english, _italian) in SHEETS.items():
    EN[SHEET_PREFIX + _key], IT[SHEET_PREFIX + _key] = _english, _italian
for _key, (_english, _italian) in HEADERS.items():
    EN[HEADER_PREFIX + _key], IT[HEADER_PREFIX + _key] = _english, _italian
