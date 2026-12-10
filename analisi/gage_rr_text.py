"""English and Italian text of the crossed Gage R&R study: captions, notes, sheets, headers, words and messages.

A leaf module (it imports nothing from Trama), so the engine takes its messages from here and ``i18n`` merges the
catalogs without a cycle. The engine raises the English text; ``translate_message`` with the prefix ``grr.error.``
shows it in the active language. ``{field}`` is a canonical field name (the dialog shows its caption); every other
placeholder is a worksheet value or a number copied literally. Recipes, sheets and columns stay English.
"""

INTERFACE = {
    "method": ("Measurement system study (Gage R&R)", "Studio del sistema di misura (Gage R&R)"),
    "menu": ("Measurement system study (Gage R&R)…", "Studio del sistema di misura (Gage R&R)…"),
    "tab.data": ("Data", "Dati"),
    "tab.model": ("Model", "Modello"),
    "field.values": ("Measurement", "Misura"),
    "field.part": ("Part", "Pezzo"),
    "field.operator": ("Operator", "Operatore"),
    "field.replicate": ("Replicate (optional)", "Replica (facoltativa)"),
    "field.id": ("Row identifier (optional)", "Identificativo di riga (facoltativo)"),
    "field.model": ("Model", "Modello"),
    "field.k": ("Study variation multiplier k", "Moltiplicatore della variazione di studio k"),
    "field.lsl": ("Lower specification limit (LSL)", "Limite di specifica inferiore (LSL)"),
    "field.usl": ("Upper specification limit (USL)", "Limite di specifica superiore (USL)"),
    "name.replicate": ("Replicate", "Replica"),
    "name.id": ("Row identifier", "Identificativo di riga"),
    "name.model": ("Model", "Modello"),
    "label.model": ("Gage R&R model", "Modello Gage R&R"),
    "name.k": ("Study variation multiplier k", "Moltiplicatore della variazione di studio k"),
    "name.lsl": ("Lower specification limit", "Limite di specifica inferiore"),
    "name.usl": ("Upper specification limit", "Limite di specifica superiore"),
    "choice.interaction": ("With part × operator interaction", "Con interazione pezzo × operatore"),
    "choice.additive": ("Additive (no interaction)", "Additivo (senza interazione)"),
    "field.design": ("Design", "Disegno"),
    "field.local_codes": ("Part codes are local to each operator", "Codici di pezzo locali a ogni operatore"),
    "name.design": ("Gage R&R design", "Disegno Gage R&R"),
    "name.local_codes": ("Part codes are local to each operator", "Codici di pezzo locali a ogni operatore"),
    "choice.crossed": ("Crossed", "Incrociato"),
    "choice.nested": ("Nested", "Annidato"),
    "caption.none": ("None", "Nessuna"),
    "caption.missing_column": ("{column} (missing)", "{column} (mancante)"),
    "placeholder.limit": ("blank: no tolerance", "vuoto: nessuna tolleranza"),
    "note.data": (
        "One row per measurement, in long format. Parts and operators are random factors of a crossed design: every "
        "operator measures every part the same number of times. Blank, excluded, non-numeric or non-finite values "
        "are left out with their reason; the study runs only if the remaining design is still balanced. Nothing in "
        "the worksheet is filled in or corrected.",
        "Una riga per misura, in formato lungo. Pezzi e operatori sono fattori casuali di un disegno incrociato: "
        "ogni operatore misura ogni pezzo lo stesso numero di volte. Valori vuoti, esclusi, non numerici o non "
        "finiti restano fuori con il loro motivo; lo studio parte solo se il disegno che resta è ancora bilanciato. "
        "Il foglio non viene completato né corretto."),
    "note.replicate": (
        "With a replicate column, every combination must hold the same distinct replicate identifiers; without it "
        "the valid measurements of each combination are counted.",
        "Con la colonna della replica ogni combinazione deve avere gli stessi identificativi di replica, tutti "
        "distinti; senza, si contano le misure valide di ogni combinazione."),
    "note.data_nested": (
        "One row per measurement, in long format. Nested design: each operator measures parts of its own, so a part "
        "is the pair (operator, part code) and a code may repeat under another operator for a different physical "
        "part. Every operator measures the same number of parts and every part the same number of times. Blank, "
        "excluded, non-numeric or non-finite values are left out with their reason; the study runs only if the "
        "remaining design is still balanced. Nothing in the worksheet is filled in or corrected.",
        "Una riga per misura, in formato lungo. Disegno annidato: ogni operatore misura pezzi propri, quindi un pezzo "
        "è la coppia (operatore, codice del pezzo) e un codice può ripetersi sotto un altro operatore per un pezzo "
        "fisico diverso. Ogni operatore misura lo stesso numero di pezzi e ogni pezzo lo stesso numero di volte. "
        "Valori vuoti, esclusi, non numerici o non finiti restano fuori con il loro motivo; lo studio parte solo se "
        "il disegno che resta è ancora bilanciato. Il foglio non viene completato né corretto."),
    "note.local_codes": (
        "Some part codes appear under more than one operator. Tick the box only if they are different physical "
        "parts (for example local labels P-01, P-02… of each operator); if the same parts were measured by every "
        "operator, choose the crossed design. The choice is saved in the recipe.",
        "Alcuni codici di pezzo compaiono sotto più operatori. Spunta la casella solo se sono pezzi fisici diversi "
        "(per esempio etichette locali P-01, P-02… di ogni operatore); se tutti gli operatori hanno misurato gli "
        "stessi pezzi, scegli il disegno incrociato. La scelta resta nella ricetta."),
    "design.title": ("Valid measurements per combination (parts × operators)",
                     "Misure valide per combinazione (pezzi × operatori)"),
    "design.ok": ("Balanced crossed design: {parts} parts × {operators} operators × {trials} measurements.",
                  "Disegno incrociato bilanciato: {parts} pezzi × {operators} operatori × {trials} misure."),
    "design.omitted": ("Rows left out: {count}.", "Righe lasciate fuori: {count}."),
    "design.nested_title": ("Valid measurements per part (operator / part)",
                            "Misure valide per pezzo (operatore / pezzo)"),
    "design.nested_ok": ("Balanced nested design: {operators} operators × {parts} parts each × {trials} measurements.",
                         "Disegno annidato bilanciato: {operators} operatori × {parts} pezzi ciascuno × {trials} "
                         "misure."),
    "design.shared": ("Codes under more than one operator: {count} (confirmed as different parts).",
                      "Codici sotto più operatori: {count} (confermati come pezzi diversi)."),
    "design.more_parts": ("The grid shows the first {shown} of {parts} parts.",
                          "La griglia mostra i primi {shown} pezzi su {parts}."),
    "design.header.operator": ("Operator", "Operatore"),
    "design.header.part": ("Part", "Pezzo"),
    "design.header.count": ("Measurements", "Misure"),
    "design.header.shared": ("Same code also under", "Stesso codice anche sotto"),
    "design.pending": ("Choose the measurement, the part and the operator to see the design.",
                       "Scegli la misura, il pezzo e l’operatore per vedere il disegno."),
    "design.more": ("The grid shows the first {shown} of {parts} parts.",
                    "La griglia mostra i primi {shown} pezzi su {parts}."),
    "note.model": (
        "The interaction model estimates repeatability, operator, part × operator and part from the two-way ANOVA "
        "with interaction; part and operator are tested against the interaction. The additive model pools the "
        "interaction into the error (sums of squares and degrees of freedom) and tests both factors against it. "
        "The model you confirm is kept whatever the p value of the interaction.",
        "Il modello con interazione stima ripetibilità, operatore, pezzo × operatore e pezzo dall’ANOVA a due vie "
        "con interazione; pezzo e operatore sono provati contro l’interazione. Il modello additivo somma "
        "l’interazione all’errore (somme dei quadrati e gradi di libertà) e prova i due fattori contro questo "
        "errore. Il modello che confermi resta quello scelto, qualunque sia il valore p dell’interazione."),
    "note.model_nested": (
        "The nested design has one model: the ANOVA of operator and part within operator, both random. The operator "
        "is tested against part (operator), part (operator) against repeatability. Reproducibility is the operator "
        "component; there is no part × operator interaction, because no part is measured by two operators.",
        "Il disegno annidato ha un solo modello: l’ANOVA di operatore e pezzo entro operatore, entrambi casuali. "
        "L’operatore è provato contro pezzo (operatore), pezzo (operatore) contro la ripetibilità. La riproducibilità "
        "è la componente dell’operatore; non c’è interazione pezzo × operatore, perché nessun pezzo è misurato da "
        "due operatori."),
    "note.components": (
        "A negative variance estimate is reported as zero and the raw value stays in the table. Study variation is "
        "k × SD (k = 6 by default, 5.15 in older practice). The % tolerance column needs both specification limits; "
        "with no limits it stays blank. No acceptance threshold is applied: the interpretation is yours.",
        "Una stima di varianza negativa è riportata come zero e il valore grezzo resta nella tabella. La variazione "
        "di studio è k × DS (k = 6 di norma, 5,15 nella pratica meno recente). La colonna % tolleranza richiede "
        "entrambi i limiti di specifica; senza limiti resta vuota. Non viene applicata alcuna soglia di "
        "accettazione: l’interpretazione resta a te."),
    "graph.components_title": ("Components of variation", "Componenti della variabilità"),
    "graph.interaction_title": ("Part × operator interaction", "Interazione pezzo × operatore"),
    "graph.components_sheet": ("Gage R&R components", "Gage R&R componenti"),
    "graph.interaction_sheet": ("Gage R&R interaction", "Gage R&R interazione"),
    "graph.components_method": ("Gage R&R components graph", "Grafico Gage R&R delle componenti"),
    "graph.interaction_method": ("Gage R&R interaction graph", "Grafico Gage R&R dell’interazione"),
    "graph.nested_title": ("Measurements by part within operator", "Misure per pezzo entro operatore"),
    "graph.nested_sheet": ("Gage R&R by operator", "Gage R&R per operatore"),
    "graph.nested_method": ("Gage R&R nested measurements graph", "Grafico Gage R&R delle misure annidate"),
    "graph.x_nested": ("Part (operator)", "Pezzo (operatore)"),
    "graph.y_measure": ("Measurement", "Misura"),
    "graph.part_mean": ("Part mean, minimum–maximum", "Media del pezzo, minimo–massimo"),
    "graph.operator_mean": ("Operator mean", "Media dell’operatore"),
    "graph.needs_crossed": ("The interaction graph needs a crossed study: in a nested design no part is measured by "
                            "two operators.",
                            "Il grafico dell’interazione richiede uno studio incrociato: nel disegno annidato nessun "
                            "pezzo è misurato da due operatori."),
    "graph.needs_nested": ("This graph shows a nested study: for a crossed study use the interaction graph.",
                           "Questo grafico mostra uno studio annidato: per uno studio incrociato usa il grafico "
                           "dell’interazione."),
    "graph.x_part": ("Part", "Pezzo"),
    "graph.y_mean": ("Mean of the measurements", "Media delle misure"),
    "graph.metric": ("Metric", "Metrica"),
    "graph.order": ("Part order", "Ordine dei pezzi"),
    "graph.metric.share": ("Variance share (%)", "Quota di varianza (%)"),
    "graph.metric.study": ("% study variation", "% della variazione di studio"),
    "graph.metric.tolerance": ("% tolerance", "% della tolleranza"),
    "graph.order.sheet": ("Worksheet order", "Ordine del foglio"),
    "graph.order.ascending": ("Ascending part mean", "Media del pezzo crescente"),
    "graph.order.descending": ("Descending part mean", "Media del pezzo decrescente"),
    "graph.subtotal": ("Subtotal (hatched)", "Subtotale (tratteggiato)"),
    "graph.component": ("Component", "Componente"),
    "graph.not_estimable": ("not estimable", "non stimabile"),
    "graph.no_tolerance": ("No specification limits: the % tolerance is not available.",
                           "Nessun limite di specifica: la % della tolleranza non è disponibile."),
    "graph.zero_total": ("The total variance is zero: the shares are not estimable.",
                         "La varianza totale è nulla: le quote non sono stimabili."),
    "graph.missing": ("The Gage R&R graph needs the table of its analysis.",
                      "Il grafico del Gage R&R richiede la tabella della sua analisi."),
    "graph.operator": ("Operator {operator}", "Operatore {operator}"),
    "select.show_rows": ("Show source rows", "Mostra righe sorgenti"),
    "select.hint": ("Click a point to select a combination; double-click or Show source rows selects its "
                    "worksheet rows.",
                    "Fai clic su un punto per scegliere una combinazione; il doppio clic o Mostra righe sorgenti "
                    "seleziona le sue righe del foglio."),
    "select.none": ("Select a point of the graph first.", "Seleziona prima un punto del grafico."),
    "select.point": ("Part {part} · operator {operator} · mean {mean} · n {count} · rows {rows}",
                     "Pezzo {part} · operatore {operator} · media {mean} · n {count} · righe {rows}"),
    "select.done": ("Rows of {part} / {operator} selected in {sheet}: {count}.",
                    "Righe di {part} / {operator} selezionate in {sheet}: {count}."),
    "select.rows_done": ("Rows selected in {sheet}: {count}.", "Righe selezionate in {sheet}: {count}."),
    "select.stale": ("The graph is out of date: recalculate the study before opening its rows.",
                     "Il grafico non è aggiornato: ricalcola lo studio prima di aprire le righe."),
    "select.missing": ("The rows of this combination are no longer in {sheet}.",
                       "Le righe di questa combinazione non sono più in {sheet}."),
    "select.hidden": ("The rows of this combination are hidden by the row filter.",
                      "Le righe di questa combinazione sono nascoste dal filtro delle righe."),
    "select.no_source": ("Select a row with a combination or a source row first.",
                         "Seleziona prima una riga con una combinazione o una riga sorgente."),
    "notice.truncated": ("Negative variance estimates reported as zero: {sources}. Their raw values stay in the "
                         "Variance components table.",
                         "Stime di varianza negative riportate come zero: {sources}. I valori grezzi restano nella "
                         "tabella Componenti della varianza."),
    "notice.zero_total": ("Every measurement is equal: all components are zero and the shares are not estimable.",
                          "Tutte le misure sono uguali: le componenti sono nulle e le quote non sono stimabili."),
}

ERRORS = {
    "column": ("Choose the column for {field}.", "Scegli la colonna per {field}."),
    "exists": ("The column {name} chosen for {field} is not in the worksheet.",
               "La colonna {name} scelta per {field} non è nel foglio."),
    "unique": ("The worksheet has more than one column named {name}.",
               "Il foglio ha più di una colonna chiamata {name}."),
    "reused": ("{name} already has another role: choose a different column for {field}.",
               "{name} ha già un altro ruolo: scegli una colonna diversa per {field}."),
    "choice": ("Choose a valid option for {field}.", "Scegli un’opzione valida per {field}."),
    "multiplier": ("The study variation multiplier k must be a positive finite number.",
                   "Il moltiplicatore della variazione di studio k deve essere un numero finito positivo."),
    "limit": ("{field} must be a finite number.", "{field} deve essere un numero finito."),
    "limits_pair": ("Enter both specification limits, or leave both blank.",
                    "Inserisci entrambi i limiti di specifica, oppure lasciali vuoti tutti e due."),
    "limits_order": ("The upper specification limit must be greater than the lower one.",
                     "Il limite di specifica superiore deve essere maggiore di quello inferiore."),
    "no_data": ("No row has a valid measurement with both a part and an operator.",
                "Nessuna riga ha una misura valida con pezzo e operatore."),
    "levels": ("The study needs at least 2 levels of {field}; the column {name} has {count}.",
               "Lo studio richiede almeno 2 livelli di {field}; la colonna {name} ne ha {count}."),
    "cell_empty": ("The combination {part} / {operator} has no valid measurement: every operator must measure every "
                   "part.",
                   "La combinazione {part} / {operator} non ha nessuna misura valida: ogni operatore deve misurare "
                   "ogni pezzo."),
    "unbalanced": ("The design is not balanced. Valid measurements in {part} / {operator}: {count}; in the other "
                   "combinations: {expected}. Worksheet rows of {part2} / {operator2}: {rows}.",
                   "Il disegno non è bilanciato. Misure valide in {part} / {operator}: {count}; nelle altre "
                   "combinazioni: {expected}. Righe del foglio di {part2} / {operator2}: {rows}."),
    "trials": ("Every combination needs at least 2 valid measurements; here each has {count}.",
               "Ogni combinazione richiede almeno 2 misure valide; qui ciascuna ne ha {count}."),
    "replicate_blank": ("The replicate is blank in worksheet rows {rows}: every valid measurement needs its "
                        "replicate identifier.",
                        "La replica è vuota nelle righe {rows} del foglio: ogni misura valida richiede il suo "
                        "identificativo di replica."),
    "replicate_duplicate": ("The replicate {replicate} appears more than once in {part} / {operator} (worksheet "
                            "rows {rows}).",
                            "La replica {replicate} compare più volte in {part} / {operator} (righe del foglio "
                            "{rows})."),
    "replicate_sets": ("The replicates of {part} / {operator} ({found}) differ from those of the other combinations "
                       "({wanted}).",
                       "Le repliche di {part} / {operator} ({found}) sono diverse da quelle delle altre combinazioni "
                       "({wanted})."),
    "nested_replicate_duplicate": ("The replicate {replicate} appears more than once for part {part} of operator "
                                   "{operator} (worksheet rows {rows}).",
                                   "La replica {replicate} compare più volte per il pezzo {part} dell’operatore "
                                   "{operator} (righe del foglio {rows})."),
    "nested_parts": ("Operator {operator} has {count} parts; the other operators have {expected}. In a nested design "
                     "every operator measures the same number of parts. Other operators with a different number: "
                     "{others}.",
                     "L’operatore {operator} ha {count} pezzi; gli altri operatori ne hanno {expected}. Nel disegno "
                     "annidato ogni operatore misura lo stesso numero di pezzi. Altri operatori con un numero "
                     "diverso: {others}."),
    "nested_parts_few": ("Every operator needs at least 2 parts of its own; here each has {count}.",
                         "Ogni operatore richiede almeno 2 pezzi propri; qui ciascuno ne ha {count}."),
    "nested_empty": ("Part {part} of operator {operator} has no valid measurement. Parts with a different number of "
                     "measurements (operator / part: count): {cases}.",
                     "Il pezzo {part} dell’operatore {operator} non ha nessuna misura valida. Pezzi con un numero "
                     "diverso di misure (operatore / pezzo: numero): {cases}."),
    "nested_unbalanced": ("The design is not balanced. Valid measurements of part {part} of operator {operator}: "
                          "{count}; of the other parts: {expected}. Parts with a different number (operator / part: "
                          "count): {cases}. Worksheet rows of {operator2} / {part2}: {rows}.",
                          "Il disegno non è bilanciato. Misure valide del pezzo {part} dell’operatore {operator}: "
                          "{count}; degli altri pezzi: {expected}. Pezzi con un numero diverso (operatore / pezzo: "
                          "numero): {cases}. Righe del foglio di {operator2} / {part2}: {rows}."),
    "nested_replicate_sets": ("The replicates of part {part} of operator {operator} ({found}) differ from those of "
                              "the other parts ({wanted}).",
                              "Le repliche del pezzo {part} dell’operatore {operator} ({found}) sono diverse da quelle "
                              "degli altri pezzi ({wanted})."),
    "nested_trials": ("Every part needs at least 2 valid measurements; here each has {count}.",
                      "Ogni pezzo richiede almeno 2 misure valide; qui ciascuno ne ha {count}."),
    "shared_codes": ("{count} part codes appear under more than one operator ({cases}). In a nested design they name "
                     "different physical parts: confirm it with “{field}” before running the study.",
                     "{count} codici di pezzo compaiono sotto più operatori ({cases}). Nel disegno annidato indicano "
                     "pezzi fisici diversi: confermalo con «{field}» prima di avviare lo studio."),
    "rows": ("The Gage R&R study reads up to {limit} rows; this worksheet has {count}.",
             "Lo studio Gage R&R legge fino a {limit} righe; questo foglio ne ha {count}."),
}

SHEETS = {
    "Gage R&R design": ("Design", "Disegno"),
    "Gage R&R omitted rows": ("Omitted rows", "Righe omesse"),
    "Gage R&R ANOVA": ("ANOVA", "ANOVA"),
    "Gage R&R variance components": ("Variance components", "Componenti della varianza"),
    "Gage R&R means": ("Means", "Medie"),
    "Gage R&R summary": ("Summary", "Riepilogo"),
    "Gage R&R settings": ("Settings", "Impostazioni"),
}

HEADERS = {
    "Part": ("Part", "Pezzo"), "Operator": ("Operator", "Operatore"),
    "Source": ("Source", "Fonte"), "DF": ("DF", "gdl"), "SS": ("SS", "SQ"), "MS": ("MS", "MQ"),
    "F": ("F", "F"), "F denominator": ("F denominator", "Denominatore di F"),
    "Denominator DF": ("Denominator DF", "gdl del denominatore"), "p": ("p", "p"), "Note": ("Note", "Nota"),
    "Model": ("Model", "Modello"), "Kind": ("Kind", "Tipo"), "Within": ("Within", "Dentro"),
    "Raw estimate": ("Raw estimate", "Stima grezza"), "Variance": ("Variance", "Varianza"),
    "SD": ("SD", "DS"), "Study variation": ("Study variation", "Variazione di studio"),
    "Variance share (%)": ("Variance share (%)", "Quota di varianza (%)"),
    "% study variation": ("% study variation", "% variazione di studio"),
    "% tolerance": ("% tolerance", "% tolleranza"),
    "Measurements": ("Measurements", "Misure"), "Mean": ("Mean", "Media"), "Range": ("Range", "Range"),
    "Minimum": ("Minimum", "Minimo"), "Maximum": ("Maximum", "Massimo"),
    "Source rows": ("Source rows", "Righe sorgenti"), "Row": ("Row", "Riga"),
    "Row identifier": ("Row identifier", "Identificativo"), "Reason": ("Reason", "Motivo"),
    "Parts": ("Parts", "Pezzi"), "Measurements per part": ("Measurements per part", "Misure per pezzo"),
    "Codes also under other operators": ("Codes also under other operators", "Codici anche sotto altri operatori"),
    "Statistic": ("Statistic", "Statistica"), "Value": ("Value", "Valore"), "Setting": ("Setting", "Impostazione"),
}

# Fixed words of the result tables (sources, kinds, notes, reasons).
WORDS = {
    "Part": "Pezzo", "Operator": "Operatore", "Part × operator": "Pezzo × operatore",
    "Repeatability": "Ripetibilità", "Repeatability (pooled)": "Ripetibilità (errore raggruppato)",
    "Reproducibility": "Riproducibilità", "Total Gage R&R": "Gage R&R totale", "Part-to-part": "Pezzo a pezzo",
    "Total variation": "Variazione totale", "Total": "Totale",
    "Component": "Componente", "Subtotal": "Subtotale",
    "Interaction": "Con interazione", "Additive": "Additivo",
    "Part (operator)": "Pezzo (operatore)", "Nested": "Annidato", "Crossed": "Incrociato",
    "Denominator mean square is zero": "Il quadrato medio del denominatore è nullo",
    "Negative estimate reported as zero": "Stima negativa riportata come zero",
    "Zero total variance": "Varianza totale nulla",
    "missing": "vuota", "excluded": "esclusa", "not a number": "non numerica", "not finite": "non finita",
    "Yes": "Sì", "No": "No",
}

# Names and fixed sentences of the summary and settings sheets.
SETTINGS = {
    "Model": "Modello", "Measurement": "Misura", "Part column": "Colonna del pezzo",
    "Operator column": "Colonna dell’operatore", "Replicate column": "Colonna della replica",
    "Row identifier column": "Colonna dell’identificativo", "None": "Nessuna",
    "Parts": "Pezzi", "Operators": "Operatori", "Measurements per combination": "Misure per combinazione",
    "Measurements": "Misure", "Omitted rows": "Righe omesse",
    "Study variation multiplier k": "Moltiplicatore della variazione di studio k",
    "Lower specification limit": "Limite di specifica inferiore",
    "Upper specification limit": "Limite di specifica superiore",
    "Tolerance (USL − LSL)": "Tolleranza (USL − LSL)", "Not set": "Non impostato",
    "Gage R&R variance": "Varianza Gage R&R", "Gage R&R SD": "DS Gage R&R",
    "Gage R&R study variation": "Variazione di studio Gage R&R",
    "Gage R&R variance share (%)": "Quota di varianza Gage R&R (%)",
    "Gage R&R % study variation": "Gage R&R % variazione di studio",
    "Gage R&R % tolerance": "Gage R&R % tolleranza",
    "Part-to-part SD": "DS pezzo a pezzo", "Total variation SD": "DS della variazione totale",
    "Number of distinct categories": "Numero di categorie distinguibili",
    "Distinct categories": "Categorie distinguibili",
    "Interaction p (information only)": "p dell’interazione (solo informativo)",
    "Negative estimates reported as zero": "Stime negative riportate come zero",
    "Interpretation": "Interpretazione",
    "No acceptance threshold is applied": "Non viene applicata alcuna soglia di accettazione",
    "Design": "Disegno", "Estimation": "Stima", "Tests": "Prove",
    "Percentages": "Percentuali", "Reference": "Riferimento",
    "Balanced crossed design: every operator measures every part the same number of times":
        "Disegno incrociato bilanciato: ogni operatore misura ogni pezzo lo stesso numero di volte",
    "Two-way ANOVA with random part and operator; expected mean squares; negative estimates reported as zero":
        "ANOVA a due vie con pezzo e operatore casuali; quadrati medi attesi; stime negative riportate come zero",
    "Part and operator against part × operator; part × operator against repeatability":
        "Pezzo e operatore contro pezzo × operatore; pezzo × operatore contro la ripetibilità",
    "Part and operator against the pooled error": "Pezzo e operatore contro l’errore raggruppato",
    "Share = 100 × variance / total variance; % study variation = 100 × SD / total SD; "
    "% tolerance = 100 × k × SD / (USL − LSL)":
        "Quota = 100 × varianza / varianza totale; % variazione di studio = 100 × DS / DS totale; "
        "% tolleranza = 100 × k × DS / (USL − LSL)",
    "ndc = max(1, floor(1.41 × part SD / Gage R&R SD))":
        "ndc = max(1, floor(1,41 × DS del pezzo / DS Gage R&R))",
    "Not estimable: the Gage R&R SD is zero": "Non stimabile: la DS Gage R&R è nulla",
    "Not estimable: the total variance is zero": "Non stimabile: la varianza totale è nulla",
    "Gage R&R design": "Disegno Gage R&R", "Parts per operator": "Pezzi per operatore",
    "Measurements per part": "Misure per pezzo", "Part codes": "Codici dei pezzi",
    "Not needed: each code under one operator":
        "Non necessaria: ogni codice sotto un solo operatore",
    "Confirmed: codes local to each operator":
        "Confermata: codici locali a ogni operatore",
    "Measurement column (original units)": "Colonna della misura (unità originali)",
    "Measurement resolution (smallest step between distinct values)":
        "Risoluzione della misura (passo minimo tra valori distinti)",
    "Not estimable: fewer than 2 distinct values": "Non stimabile: meno di 2 valori distinti",
    "Part codes local to each operator": "Codici di pezzo locali a ogni operatore",
    "Balanced nested design: each operator measures its own parts, every part the same number of times":
        "Disegno annidato bilanciato: ogni operatore misura pezzi propri, ogni pezzo lo stesso numero di volte",
    "Nested ANOVA with random operator and part within operator; expected mean squares; negative estimates reported "
    "as zero":
        "ANOVA annidata con operatore e pezzo entro operatore casuali; quadrati medi attesi; stime negative riportate "
        "come zero",
    "Operator against part (operator); part (operator) against repeatability":
        "Operatore contro pezzo (operatore); pezzo (operatore) contro la ripetibilità",
    "Components": "Componenti",
    "Repeatability = MS error; reproducibility = (MS operator − MS part (operator)) / (b × r); part = "
    "(MS part (operator) − MS error) / r":
        "Ripetibilità = MQ errore; riproducibilità = (MQ operatore − MQ pezzo (operatore)) / (b × r); pezzo = "
        "(MQ pezzo (operatore) − MQ errore) / r",
}

PREFIX = "grr."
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
