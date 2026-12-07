"""Set intersections (UpSet view): English/Italian captions, UI strings, and engine messages.

``analisi.interface_catalog`` merges ``CAPTIONS`` and ``MESSAGES`` at the end of its own.
Canonical recipe keys and internal result column names stay English across languages.
"""

CAPTIONS = {
    "Set intersections": "Intersezioni tra insiemi",
    "Sets": "Insiemi",
    "Row label": "Etichetta di riga",
    "Max combinations": "Combinazioni mostrate",
    "Include empty combination": "Mostra combinazione vuota (000…)",
    "10": "10",
    "20": "20",
    "40": "40",
}

CHOICE_KEYS = {
    10: "set_intersections.choice.10",
    20: "set_intersections.choice.20",
    40: "set_intersections.choice.40",
    "10": "set_intersections.choice.10",
    "20": "set_intersections.choice.20",
    "40": "set_intersections.choice.40",
}

TAB_KEYS = {
    "Data": "set_intersections.tab.data",
    "Options": "set_intersections.tab.options",
}

LABEL_KEYS = {
    "Sets": "set_intersections.field.sets",
    "Row label": "set_intersections.field.row_id",
    "Max combinations": "set_intersections.field.max_combinations",
    "Include empty combination": "set_intersections.field.include_empty",
}

_E = "set_intersections.error."

MESSAGES = {
    "set_intersections.menu": ("Set intersections…", "Intersezioni tra insiemi…"),
    "set_intersections.tab.data": ("Data", "Dati"),
    "set_intersections.tab.options": ("Display", "Visualizzazione"),
    "set_intersections.field.sets": ("Sets (3–12 binary columns)", "Insiemi (3–12 colonne binarie)"),
    "set_intersections.field.row_id": ("Row label (optional)", "Etichetta di riga (facoltativa)"),
    "set_intersections.field.max_combinations": ("Combinations in graph", "Combinazioni nel grafico"),
    "set_intersections.field.include_empty": (
        "Show empty combination (000…)",
        "Mostra combinazione senza appartenenze (000…)",
    ),
    "set_intersections.choice.10": ("Top 10", "Prime 10"),
    "set_intersections.choice.20": ("Top 20", "Prime 20"),
    "set_intersections.choice.40": ("Top 40", "Prime 40"),
    "set_intersections.order.up": ("Move up", "Sposta su"),
    "set_intersections.order.down": ("Move down", "Sposta giù"),
    "set_intersections.order.reverse": ("Reverse", "Inverti"),
    "set_intersections.note.data": (
        "Select and order 3–12 distinct binary columns (0/1 numeric or real booleans, including nullable; Alt+Up/Down). "
        "Bit 0 in Mask corresponds to the first set in the list. Rows with excluded cells or missing values are recorded in Skipped rows.",
        "Scegli e ordina da 3 a 12 colonne binarie distinte (0/1 numerici o booleani reali, anche nullable; Alt+Su/Giù). "
        "Il bit 0 di Maschera corrisponde al primo insieme in elenco. Le righe con celle escluse o mancanti finiscono in Righe scartate.",
    ),
    "set_intersections.note.options": (
        "Display limits (10, 20, or 40) and hiding the empty combination (000…) affect only the graph while keeping "
        "all observed combinations and exact denominators in the Intersections table. Changing display options reuses the counts.",
        "Il limite (10, 20 o 40) e l’opzione per la combinazione vuota (000…) agiscono solo sul grafico, mantenendo tutte le "
        "combinazioni osservate e i denominatori esatti nel foglio Intersezioni. Il cambio di visualizzazione riusa i conteggi.",
    ),
    # Graph titles, axes, summary notes, tooltips, a11y
    "set_intersections.graph.title": ("Set intersections: {sets}", "Intersezioni tra insiemi: {sets}"),
    "set_intersections.graph.title_many": (
        "Set intersections ({count} sets): {sets}, …",
        "Intersezioni tra insiemi ({count} insiemi): {sets}, …",
    ),
    "set_intersections.graph.empty_title": ("Set intersections", "Intersezioni tra insiemi"),
    "set_intersections.graph.empty_no_rows": (
        "No classifiable rows: the worksheet has no rows.",
        "Nessuna riga classificabile: il foglio dati è vuoto.",
    ),
    "set_intersections.graph.empty_all_skipped": (
        "No classifiable rows: {excluded} excluded and {missing} with missing values.",
        "Nessuna riga classificabile: {excluded} escluse e {missing} con valori mancanti.",
    ),
    "set_intersections.graph.empty_only_zero_hidden": (
        "All {classified} classified rows have no memberships (000…) and the empty combination is hidden in Display options.",
        "Tutte le {classified} righe classificabili non hanno appartenenze (000…) e la combinazione vuota è nascosta.",
    ),
    "set_intersections.yaxis.count": ("Intersection size", "Dimensione intersezione"),
    "set_intersections.xaxis.set_size": ("Set size", "Dimensione insieme"),
    "set_intersections.note.classified": ("Classified: {n}", "Classificate: {n}"),
    "set_intersections.note.skipped": ("Skipped: {n}", "Scartate: {n}"),
    "set_intersections.note.showing_all": (
        "Showing all {shown} combinations",
        "Mostrate tutte le {shown} combinazioni",
    ),
    "set_intersections.note.showing_limited": (
        "Showing {shown} of {total}\n({omitted} more in Intersections)",
        "Mostrate {shown} di {total}\n({omitted} altre in Intersezioni)",
    ),
    "set_intersections.note.empty_hidden": (
        "Empty (000…): {count} hidden",
        "Vuota (000…): {count} nascoste",
    ),
    "set_intersections.note.legend_on": ("● Member (1)", "● Appartiene (1)"),
    "set_intersections.note.legend_off": ("○ Non-member (0)", "○ Assente (0)"),
    "set_intersections.label.empty_set": ("∅ (none)", "∅ (nessuno)"),
    "set_intersections.tooltip.intersection": (
        "{label}\nMask: {mask} ({bits})\nCount: {count} ({pct})\nSource rows: {n_rows} ({rows})",
        "{label}\nMaschera: {mask} ({bits})\nConteggio: {count} ({pct})\nRighe sorgenti: {n_rows} ({rows})",
    ),
    "set_intersections.tooltip.set": (
        "Set: {name}\nMarginal size: {count} ({pct})",
        "Insieme: {name}\nDimensione marginale: {count} ({pct})",
    ),
    "set_intersections.a11y.summary": (
        "UpSet set intersections of {n_sets} sets ({classified} classified rows, {shown} of {total_combos} combinations plotted). {details}",
        "Grafico delle intersezioni di {n_sets} insiemi ({classified} righe classificabili, {shown} di {total_combos} combinazioni nel grafico). {details}",
    ),
    "set_intersections.a11y.intersection": (
        "{label} (mask {mask}): {count} ({pct}), {n_rows} source rows",
        "{label} (maschera {mask}): {count} ({pct}), {n_rows} righe sorgenti",
    ),
    "set_intersections.a11y.set": (
        "Set {name}: marginal size {count} ({pct})",
        "Insieme {name}: dimensione marginale {count} ({pct})",
    ),
    "graph.inspector.show_kind.setint": ("Show bars", "Mostra barre"),
    # Interactive selection & worksheet navigation
    "set_intersections.select.label": ("Intersection", "Intersezione"),
    "set_intersections.select.none": ("(None — show all combinations)", "(Nessuna — mostra tutte)"),
    "set_intersections.select.hint": (
        "Click a bar/column or choose an intersection below (or in the Intersections table) to inspect and show source rows in the worksheet.",
        "Fai clic su una barra/colonna o scegli un’intersezione qui sotto (o nella tabella Intersezioni) per mostrare le righe nel foglio.",
    ),
    "set_intersections.select.detail": (
        "Selected: {label} (mask {mask})  ·  Count: {count} ({pct})  ·  Rows: {n_rows} ({rows})",
        "Selezionata: {label} (maschera {mask})  ·  Conteggio: {count} ({pct})  ·  Righe: {n_rows} ({rows})",
    ),
    "set_intersections.select.show_rows": ("Show rows in worksheet", "Mostra righe nel foglio"),
    "set_intersections.select.no_selection": (
        "Select an intersection on the graph or in the Intersections table first.",
        "Seleziona prima un’intersezione sul grafico o nella tabella Intersezioni.",
    ),
    "set_intersections.select.sheet_missing": (
        "The source worksheet is no longer available; no rows were selected.",
        "Il foglio dati sorgente non è più disponibile; nessuna riga selezionata.",
    ),
    "set_intersections.select.stale": (
        "The recipe or result is not up to date. Recalculate the analysis before showing rows in the worksheet.",
        "La ricetta o il risultato non sono aggiornati. Ricalcola l’analisi prima di mostrare le righe nel foglio.",
    ),
    "set_intersections.select.rows_missing": (
        "None of the selected intersection’s source rows remain in “{sheet}”.",
        "Nessuna delle righe sorgenti dell’intersezione selezionata è più presente in «{sheet}».",
    ),
    "set_intersections.select.rows_hidden": (
        "All source rows of the selected intersection are hidden by the active view filter in “{sheet}”.",
        "Tutte le righe sorgenti dell’intersezione selezionata sono nascoste dal filtro di vista attivo in «{sheet}».",
    ),
    "set_intersections.select.done": (
        "Selected {count} source row(s) for {label} in “{sheet}”.",
        "Selezionate {count} righe sorgenti per {label} in «{sheet}».",
    ),
    "set_intersections.select.done_partial_hidden": (
        "Selected {count} visible source row(s) for {label} in “{sheet}” ({hidden} hidden by the active view filter).",
        "Selezionate {count} righe sorgenti visibili per {label} in «{sheet}» ({hidden} nascoste dal filtro di vista attivo).",
    ),
    # Result tables and headers
    "set_intersections.table.Intersections": ("Intersections", "Intersezioni"),
    "set_intersections.table.Sets": ("Sets", "Insiemi"),
    "set_intersections.table.Skipped rows": ("Skipped rows", "Righe scartate"),
    "set_intersections.table.Settings": ("Settings", "Impostazioni"),
    "set_intersections.header.Value": ("Value", "Valore"),
    "set_intersections.header.Mask": ("Mask", "Maschera"),
    "set_intersections.header.Bits": ("Bitmask", "Bit"),
    "set_intersections.header.Combination": ("Combination", "Combinazione"),
    "set_intersections.header.Degree": ("Degree", "Grado"),
    "set_intersections.header.Count": ("Count", "Conteggio"),
    "set_intersections.header.Share": ("Share", "Quota"),
    "set_intersections.header.Percent (%)": ("Percent (%)", "Percentuale (%)"),
    "set_intersections.header.In graph": ("In graph", "Nel grafico"),
    "set_intersections.header.Source row count": ("Source row count", "Righe sorgenti (conteggio)"),
    "set_intersections.header.Source rows": ("Source rows", "Righe sorgenti"),
    "set_intersections.header.Row labels": ("Row labels", "Etichette di riga"),
    "set_intersections.header.Set": ("Set", "Insieme"),
    "set_intersections.header.Bit": ("Bit", "Bit"),
    "set_intersections.header.Source row": ("Source row", "Riga sorgente"),
    "set_intersections.header.Row label": ("Row label", "Etichetta di riga"),
    "set_intersections.header.Detail": ("Detail", "Dettaglio"),
    "set_intersections.header.Reason": ("Reason", "Motivo"),
    "set_intersections.reason.missing": ("Missing value", "Valore mancante"),
    "set_intersections.reason.excluded": ("Excluded cell", "Cella esclusa"),
    "set_intersections.flag.yes": ("Yes", "Sì"),
    "set_intersections.flag.no": ("No", "No"),
    # Validation errors
    _E + "unique_columns": (
        "Worksheet column names must be unique.",
        "I nomi delle colonne del foglio devono essere univoci.",
    ),
    _E + "choose_sets": (
        "Select between {min} and {max} distinct binary columns for Sets.",
        "Seleziona da {min} a {max} colonne binarie distinte per gli Insiemi.",
    ),
    _E + "set_count": (
        "Choose between {min} and {max} set columns.",
        "Scegli da {min} a {max} colonne per gli Insiemi.",
    ),
    _E + "unknown_set": (
        'Set column "{name}" is not in the worksheet.',
        'La colonna insieme «{name}» non è presente nel foglio dati.',
    ),
    _E + "duplicate_set": (
        'Set column "{name}" cannot be selected more than once.',
        'La colonna insieme «{name}» non può essere selezionata più di una volta.',
    ),
    _E + "choose_row_id": (
        "Choose an existing column for Row label.",
        "Scegli una colonna esistente per Etichetta di riga.",
    ),
    _E + "distinct_row_id": (
        "Choose a Row label column different from all selected set columns.",
        "Scegli una colonna Etichetta di riga diversa dalle colonne degli Insiemi.",
    ),
    _E + "invalid_max_combinations": (
        "Combinations in graph must be 10, 20, or 40.",
        "Combinazioni nel grafico deve essere 10, 20 o 40.",
    ),
    _E + "invalid_include_empty": (
        "Show empty combination must be on or off.",
        "Mostra combinazione senza appartenenze deve essere attivo o disattivo.",
    ),
    _E + "invalid_membership": (
        'Invalid membership value at row {row_desc}, column "{column}": only numeric 0/1 or booleans are allowed.',
        'Valore di appartenenza non valido alla riga {row_desc}, colonna «{column}»: sono ammessi solo 0/1 numerici o booleani.',
    ),
}
