"""Alluvial plot: English/Italian captions, UI strings, and engine messages.

``analisi.interface_catalog`` merges ``CAPTIONS`` and ``MESSAGES`` at the end of its own.
Canonical recipe keys and internal result column names stay English across languages.
"""

CAPTIONS = {
    "Alluvial plot": "Grafico alluviale",
    "Stages": "Stadi",
    "Level orders": "Ordine dei livelli",
    "Y axis": "Asse Y",
    "Show labels": "Mostra etichette",
    "Counts": "Conteggi",
    "Percentages": "Percentuali",
}

CHOICE_KEYS = {
    "Counts": "alluvial.choice.counts",
    "Percentages": "alluvial.choice.percentages",
}

TAB_KEYS = {
    "Data": "alluvial.tab.data",
    "Options": "alluvial.tab.options",
}

LABEL_KEYS = {
    "Stages": "alluvial.field.stages",
    "Level orders": "alluvial.field.orders",
    "Count": "alluvial.field.count",
    "Y axis": "alluvial.field.axis_mode",
    "Show labels": "alluvial.field.show_labels",
}

_E = "alluvial.error."

MESSAGES = {
    "alluvial.menu": ("Alluvial plot…", "Grafico alluviale…"),
    "alluvial.tab.data": ("Data", "Dati"),
    "alluvial.tab.options": ("Display", "Visualizzazione"),
    "alluvial.field.stages": ("Stages (2–3 columns)", "Stadi (2–3 colonne)"),
    "alluvial.field.orders": ("Level orders", "Ordine dei livelli"),
    "alluvial.field.count": ("Count (optional)", "Conteggio (facoltativo)"),
    "alluvial.field.axis_mode": ("Y axis", "Asse Y"),
    "alluvial.field.show_labels": ("Show node labels", "Mostra etichette dei nodi"),
    "alluvial.choice.counts": ("Counts", "Conteggi"),
    "alluvial.choice.percentages": ("Percentages", "Percentuali"),
    "alluvial.order.up": ("Move up", "Sposta su"),
    "alluvial.order.down": ("Move down", "Sposta giù"),
    "alluvial.order.reverse": ("Reverse", "Inverti"),
    "alluvial.order.reset": ("Reset", "Ripristina"),
    "alluvial.order.stage_select": ("Stage column", "Colonna stadio"),
    "alluvial.note.data": (
        "Choose 2–3 distinct columns (Alt+Up/Down) and level order (max {max_levels} levels/stage, {max_paths} paths). "
        "Leave Count empty for 1 per complete row, or use positive whole integers (<= 2^53).",
        "Scegli 2–3 colonne distinte (Alt+Su/Giù) e ordina i livelli (max {max_levels} livelli/stadio, {max_paths} percorsi). "
        "Lascia Conteggio vuoto (1 per riga valida) o usa interi positivi (<= 2^53).",
    ),
    "alluvial.note.options": (
        "Colors represent categories of the first stage and preserve their association across Counts and "
        "Percentages views. Switching Y axis or label visibility reuses already aggregated counts.",
        "I colori rappresentano le categorie del primo stadio e restano associati all’ordine confermato passando "
        "da Conteggi a Percentuali. Il cambio di rappresentazione riusa i conteggi già calcolati.",
    ),
    "alluvial.note.order_added": (
        'New levels appeared in "{stage}": {added}. Confirm or reorder before applying.',
        'Nuovi livelli comparsi in «{stage}»: {added}. Conferma o riordina prima di applicare.',
    ),
    "alluvial.note.order_removed": (
        'Levels currently absent in "{stage}": {removed}.',
        'Livelli attualmente assenti in «{stage}»: {removed}.',
    ),
    "alluvial.note.order_both": (
        'Updated levels in "{stage}": added {added}; absent {removed}. Confirm the order.',
        'Livelli aggiornati in «{stage}»: aggiunti {added}; assenti {removed}. Conferma l’ordine.',
    ),
    "alluvial.graph.title": ("Alluvial: {stages}", "Grafico alluviale: {stages}"),
    "alluvial.yaxis.counts": ("Count", "Conteggio"),
    "alluvial.yaxis.percent": ("Percent of total (%)", "Percentuale sul totale (%)"),
    "alluvial.tooltip.node": (
        "{stage}: {level}\nCount: {count}\nPercent: {pct}",
        "{stage}: {level}\nConteggio: {count}\nPercentuale: {pct}",
    ),
    "alluvial.tooltip.ribbon": (
        "{path}\nCount: {count}\nPercent: {pct}\nSource rows: {n_rows} ({rows})",
        "{path}\nConteggio: {count}\nPercentuale: {pct}\nRighe sorgenti: {n_rows} ({rows})",
    ),
    "alluvial.a11y.summary": (
        "Alluvial plot of {stages} (total count {total}, {n_paths} paths, {n_nodes} nodes). {details}",
        "Grafico alluviale di {stages} (conteggio totale {total}, {n_paths} percorsi, {n_nodes} nodi). {details}",
    ),
    "alluvial.a11y.node": (
        "{stage} {level}: {count} ({pct})",
        "{stage} {level}: {count} ({pct})",
    ),
    "alluvial.a11y.path": (
        "Path {path}: {count} ({pct}), {n_rows} source rows",
        "Percorso {path}: {count} ({pct}), {n_rows} righe sorgenti",
    ),
    "graph.inspector.show_kind.alluvial": ("Show category", "Mostra categoria"),
    # Interactive path selection & worksheet navigation
    "alluvial.select.label": ("Path", "Percorso"),
    "alluvial.select.none": ("(None — show all paths)", "(Nessuno — mostra tutti i percorsi)"),
    "alluvial.select.hint": (
        "Click a ribbon or choose a path below (or in the Paths table) to inspect and show source rows in the worksheet.",
        "Fai clic su un nastro o scegli un percorso qui sotto (o nella tabella Percorsi) per ispezionarlo e mostrare le righe nel foglio.",
    ),
    "alluvial.select.detail": (
        "Selected path: {path}  ·  Count: {count} ({pct})  ·  Source rows: {n_rows} ({rows})",
        "Percorso selezionato: {path}  ·  Conteggio: {count} ({pct})  ·  Righe sorgenti: {n_rows} ({rows})",
    ),
    "alluvial.select.show_rows": ("Show rows in worksheet", "Mostra righe nel foglio"),
    "alluvial.select.no_selection": (
        "Select a path on the graph or in the Paths table first.",
        "Seleziona prima un percorso sul grafico o nella tabella Percorsi.",
    ),
    "alluvial.select.sheet_missing": (
        "The source worksheet is no longer available; no rows were selected.",
        "Il foglio dati sorgente non è più disponibile; nessuna riga selezionata.",
    ),
    "alluvial.select.stale": (
        "The recipe or result is not up to date. Recalculate the analysis before showing rows in the worksheet.",
        "La ricetta o il risultato non sono aggiornati. Ricalcola l’analisi prima di mostrare le righe nel foglio.",
    ),
    "alluvial.select.rows_missing": (
        "None of the selected path’s source rows remain in “{sheet}”.",
        "Nessuna delle righe sorgenti del percorso selezionato è più presente in «{sheet}».",
    ),
    "alluvial.select.rows_hidden": (
        "All source rows of the selected path are hidden by the active view filter in “{sheet}”.",
        "Tutte le righe sorgenti del percorso selezionato sono nascoste dal filtro di vista attivo in «{sheet}».",
    ),
    "alluvial.select.done": (
        "Selected {count} source row(s) for {path} in “{sheet}”.",
        "Selezionate {count} righe sorgenti per {path} in «{sheet}».",
    ),
    "alluvial.select.done_partial_hidden": (
        "Selected {count} visible source row(s) for {path} in “{sheet}” ({hidden} hidden by the active view filter).",
        "Selezionate {count} righe sorgenti visibili per {path} in «{sheet}» ({hidden} nascoste dal filtro di vista attivo).",
    ),
    # Tables and headers
    "alluvial.table.Paths": ("Paths", "Percorsi"),
    "alluvial.table.Nodes": ("Nodes", "Nodi"),
    "alluvial.table.Skipped rows": ("Skipped rows", "Righe scartate"),
    "alluvial.table.Settings": ("Settings", "Impostazioni"),
    "alluvial.header.Value": ("Value", "Valore"),
    "alluvial.header.Stage": ("Stage", "Stadio"),
    "alluvial.header.Level": ("Level", "Livello"),
    "alluvial.header.Count": ("Count", "Conteggio"),
    "alluvial.header.Fraction": ("Fraction", "Frazione"),
    "alluvial.header.Percent (%)": ("Percent (%)", "Percentuale (%)"),
    "alluvial.header.Source row count": ("Source row count", "Righe sorgenti (conteggio)"),
    "alluvial.header.Source rows": ("Source rows", "Righe sorgenti"),
    "alluvial.header.Source row": ("Source row", "Riga sorgente"),
    "alluvial.header.First missing stage": ("First missing stage", "Primo stadio mancante"),
    "alluvial.header.Reason": ("Reason", "Motivo"),
    "alluvial.reason.missing": ("Missing value", "Valore mancante"),
    "alluvial.reason.excluded": ("Excluded cell", "Cella esclusa"),
    # Validation errors
    _E + "unique_columns": (
        "Worksheet column names must be unique.",
        "I nomi delle colonne del foglio devono essere univoci.",
    ),
    _E + "choose_stages": (
        "Select 2 or 3 distinct categorical columns for Stages.",
        "Seleziona 2 o 3 colonne categoriche distinte per gli Stadi.",
    ),
    _E + "stage_count": (
        "Choose between {min} and {max} stage columns.",
        "Scegli da {min} a {max} colonne per gli Stadi.",
    ),
    _E + "unknown_stage": (
        'Stage column "{name}" is not in the worksheet.',
        'La colonna stadio «{name}» non è presente nel foglio dati.',
    ),
    _E + "duplicate_stage": (
        'Stage column "{name}" cannot be selected more than once.',
        'La colonna stadio «{name}» non può essere selezionata più di una volta.',
    ),
    _E + "choose_count": (
        "Choose an existing column for Count.",
        "Scegli una colonna esistente per Conteggio.",
    ),
    _E + "distinct_count": (
        "Choose a Count column different from all selected stage columns.",
        "Scegli una colonna Conteggio diversa dalle colonne degli Stadi.",
    ),
    _E + "invalid_axis_mode": (
        "Choose a valid option for Y axis.",
        "Scegli un’opzione valida per Asse Y.",
    ),
    _E + "invalid_show_labels": (
        "Show labels must be on or off.",
        "Mostra etichette deve essere attivo o disattivo.",
    ),
    _E + "invalid_level_orders": (
        "Level orders must map each selected stage to a list of distinct levels.",
        "Ordine dei livelli deve associare a ogni stadio selezionato un elenco di livelli distinti.",
    ),
    _E + "duplicate_level": (
        'Level "{level}" appears more than once in stage "{stage}".',
        'Il livello «{level}» compare più di una volta nello stadio «{stage}».',
    ),
    _E + "new_levels": (
        'New levels appeared in stage "{stage}": {levels}. Confirm the level order.',
        'Nel campo «{stage}» sono comparsi nuovi livelli ({levels}). Conferma l’ordine dei livelli.',
    ),
    _E + "no_observations": (
        "No valid observations with all selected stages present were found.",
        "Nessuna osservazione valida trovata con tutti gli stadi selezionati presenti.",
    ),
    _E + "count_missing": (
        "{field}: missing or excluded count at row {row}.",
        "{field}: conteggio mancante o escluso alla riga {row}.",
    ),
    _E + "count_boolean": (
        "{field}: boolean count value is not allowed at row {row}.",
        "{field}: il valore booleano non è consentito in Conteggio alla riga {row}.",
    ),
    _E + "count_negative": (
        "{field}: negative count value is not allowed at row {row}.",
        "{field}: un conteggio negativo non è consentito alla riga {row}.",
    ),
    _E + "count_zero": (
        "{field}: zero count is not allowed; positive whole integers are required at row {row}.",
        "{field}: il conteggio zero non è consentito; sono richiesti interi positivi alla riga {row}.",
    ),
    _E + "count_non_finite": (
        "{field}: non-finite count value is not allowed at row {row}.",
        "{field}: un valore di conteggio non finito non è consentito alla riga {row}.",
    ),
    _E + "count_non_integer": (
        "{field}: count must be a positive whole integer at row {row}.",
        "{field}: il conteggio deve essere un intero positivo alla riga {row}.",
    ),
    _E + "count_too_large": (
        "{field}: count at row {row} exceeds the exact integer representation limit ({limit}).",
        "{field}: il conteggio alla riga {row} supera il limite di rappresentazione intera esatta ({limit}).",
    ),
    _E + "total_zero": (
        "The total count across valid observations must be strictly greater than zero.",
        "Il totale complessivo dei conteggi sulle osservazioni valide deve essere maggiore di zero.",
    ),
    _E + "total_too_large": (
        "{field}: total count ({total}) exceeds the exact integer representation limit ({limit}).",
        "{field}: il totale dei conteggi ({total}) supera il limite di rappresentazione intera esatta ({limit}).",
    ),
    _E + "too_many_levels": (
        'Stage "{stage}" has {found} distinct levels, exceeding the readability limit of {limit}.',
        'Lo stadio «{stage}» contiene {found} livelli distinti, oltre il limite di leggibilità ({limit}).',
    ),
    _E + "too_many_paths": (
        "Found {count} distinct paths, exceeding the readability limit of {limit} before drawing.",
        "Trovati {count} percorsi distinti, oltre il limite di leggibilità ({limit}) prima della costruzione grafica.",
    ),
}
