"""English and Italian text of the cumulative mode of Meta-analysis of effect estimates.

Captions of the Cumulative page, choices, notes, the linked graph, the sheet title, headers and fixed cell words. The
"metacum.error." entries are the exact English messages raised by ``meta_cumulative``; ``i18n.translate_message``
matches them and copies the placeholder values literally. Recipes, sheets and columns stay English.
"""

EN = {
    "metacum.tab": "Cumulative",
    "metacum.field.on": "Cumulative analysis", "metacum.field.order": "Cumulative order column",
    "metacum.field.direction": "Cumulative order direction", "metacum.field.graph": "Cumulative graph",
    "metacum.choice.ascending": "Ascending", "metacum.choice.descending": "Descending",
    "metacum.caption.sheet": "(sheet order)",
    "metacum.caption.missing_column": "{column} (not in the worksheet)",
    "metacum.caption.graph": "Add the linked cumulative graph",
    "metacum.note.intro": "Optional. The cumulative analysis pools the first two studies, then adds one study at a "
                          "time, for example in order of publication, with the model of the Options page. Step 1 is "
                          "the first study alone with its normal interval; the last step is the pooled estimate.",
    "metacum.note.order": "Order by the sheet or by a numeric column (for example the year). Equal values keep the "
                          "order of the sheet, also in descending order. Every study used needs a finite value; view "
                          "filters and sorts do not change the order. No order is chosen automatically and no test "
                          "is made at every step.",
    "metacum.note.graph": "The linked graph reads the Cumulative sheet: one row per step, effect on the X axis. The "
                          "forest plot of the analysis stays as it is; both graphs keep their own style.",
    "metacum.note.subgroups": "Not available with subgroups: the cumulative analysis uses the single pooled model. "
                              "Choose (none) as Subgroup column on the Subgroups page to use it.",
    "metacum.method": "Meta-analysis cumulative graph",
    "metacum.graph.title": "Cumulative meta-analysis",
    "metacum.graph.x_difference": "Difference", "metacum.graph.x_ratio": "Ratio (log10 scale)",
    "metacum.graph.y": "Study added at each step",
    "metacum.graph.row": "{step}. + {label} (row {row})",
    "metacum.graph.estimate": "Cumulative estimate ({level}% CI)",
    "metacum.graph.first": "Step 1: one study ({level}% normal CI)",
    "metacum.graph.final": "Last step = pooled estimate",
    "metacum.graph.null": "No effect ({value})",
    "metacum.graph.missing": "The Cumulative sheet of the meta-analysis is not available: calculate the analysis "
                             "with Cumulative analysis on.",
    "metacum.graph.skipped": "not calculated",
    "metacum.table.Cumulative": "Cumulative",
    # error messages (exact English text raised by the engine)
    "metacum.error.flag": "{field}: choose on or off.",
    "metacum.error.subgroups": "Cumulative analysis is not available with a subgroup column: turn one of them off.",
    "metacum.error.exists": 'Choose an existing column for Cumulative order column: "{name}" is not in the '
                            "worksheet.",
    "metacum.error.unique": 'Worksheet column names must be unique: "{name}" appears more than once.',
    "metacum.error.direction": "Cumulative order direction: choose one of the listed options.",
    "metacum.error.excluded": "Cumulative order column: source row {row} is excluded.",
    "metacum.error.blank": "Cumulative order column: source row {row} is blank.",
    "metacum.error.number": "Cumulative order column: source row {row} is not a number ({value}).",
    "metacum.error.finite": "Cumulative order column: source row {row} must be a finite number.",
}

IT = {
    "metacum.tab": "Cumulativa",
    "metacum.field.on": "Analisi cumulativa", "metacum.field.order": "Colonna dell'ordine cumulativo",
    "metacum.field.direction": "Verso dell'ordine cumulativo", "metacum.field.graph": "Grafico cumulativo",
    "metacum.choice.ascending": "Crescente", "metacum.choice.descending": "Decrescente",
    "metacum.caption.sheet": "(ordine del foglio)",
    "metacum.caption.missing_column": "{column} (non è nel foglio)",
    "metacum.caption.graph": "Aggiungi il grafico cumulativo collegato",
    "metacum.note.intro": "Facoltativa. L'analisi cumulativa combina i primi due studi e poi aggiunge uno studio alla "
                          "volta, per esempio in ordine di pubblicazione, con il modello della pagina Opzioni. Il "
                          "passo 1 è il primo studio da solo con il suo intervallo normale; l'ultimo passo è la stima "
                          "complessiva.",
    "metacum.note.order": "Ordina secondo il foglio o secondo una colonna numerica (per esempio l'anno). I valori "
                          "uguali conservano l'ordine del foglio, anche in senso decrescente. Ogni studio usato deve "
                          "avere un valore finito; filtri e ordinamenti di sola vista non cambiano l'ordine. Nessun "
                          "ordine viene scelto in automatico e non si fa alcun test a ogni passo.",
    "metacum.note.graph": "Il grafico collegato legge il foglio Cumulativa: una riga per passo, effetto sull'asse X. "
                          "Il forest plot dell'analisi resta com'è; ciascuno dei due grafici conserva il proprio "
                          "stile.",
    "metacum.note.subgroups": "Non disponibile con i sottogruppi: l'analisi cumulativa usa il modello combinato unico. "
                              "Per usarla scegli (nessuna) come colonna dei sottogruppi nella pagina Sottogruppi.",
    "metacum.method": "Grafico della meta-analisi cumulativa",
    "metacum.graph.title": "Meta-analisi cumulativa",
    "metacum.graph.x_difference": "Differenza", "metacum.graph.x_ratio": "Rapporto (scala log10)",
    "metacum.graph.y": "Studio aggiunto a ogni passo",
    "metacum.graph.row": "{step}. + {label} (riga {row})",
    "metacum.graph.estimate": "Stima cumulativa (IC {level}%)",
    "metacum.graph.first": "Passo 1: un solo studio (IC normale {level}%)",
    "metacum.graph.final": "Ultimo passo = stima complessiva",
    "metacum.graph.null": "Nessun effetto ({value})",
    "metacum.graph.missing": "Il foglio Cumulativa della meta-analisi non è disponibile: calcola l'analisi con "
                             "Analisi cumulativa attiva.",
    "metacum.graph.skipped": "non calcolato",
    "metacum.table.Cumulative": "Cumulativa",
    "metacum.error.flag": "{field}: scegli attivo o disattivo.",
    "metacum.error.subgroups": "L'analisi cumulativa non è disponibile con una colonna dei sottogruppi: disattiva una "
                               "delle due.",
    "metacum.error.exists": "Scegli una colonna esistente come colonna dell'ordine cumulativo: «{name}» non è nel "
                            "foglio.",
    "metacum.error.unique": "I nomi delle colonne del foglio devono essere unici: «{name}» compare più di una volta.",
    "metacum.error.direction": "Verso dell'ordine cumulativo: scegli una delle opzioni elencate.",
    "metacum.error.excluded": "Colonna dell'ordine cumulativo: la riga di origine {row} è esclusa.",
    "metacum.error.blank": "Colonna dell'ordine cumulativo: la riga di origine {row} è vuota.",
    "metacum.error.number": "Colonna dell'ordine cumulativo: la riga di origine {row} non è un numero ({value}).",
    "metacum.error.finite": "Colonna dell'ordine cumulativo: la riga di origine {row} deve essere un numero finito.",
}

# Result sheet headers and fixed cell words in Italian (the sheet itself stays English).
HEADERS_IT = {
    "Step": "Passo", "Study added": "Studio aggiunto", "Source row": "Riga di origine", "Order": "Ordine",
    "Studies": "Studi", "Estimate": "Stima", "SE (analysis scale)": "ES (scala di analisi)", "Lower": "Inferiore",
    "Upper": "Superiore", "Q": "Q", "I² (%)": "I² (%)", "Tau²": "Tau²", "Note": "Nota",
}
VALUES_IT = {
    "One study: its estimate and normal interval; Q, I² and tau² are not defined.":
        "Un solo studio: la sua stima e l'intervallo normale; Q, I² e tau² non sono definiti.",
}
NOT_CALCULATED_IT = "Non calcolato: "
