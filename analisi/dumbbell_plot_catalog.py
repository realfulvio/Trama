"""Paired dot plot (dumbbell): Italian captions and engine/UI messages.

``analisi.interface_catalog`` merges these tables at the end of its own. Recipes keep canonical
English keys and values; sheet names, column headings and worksheet labels stay literal.
"""

CAPTIONS = {
    "Paired dot plot": "Punti collegati per coppie",
    "First": "Prima misura",
    "Second": "Seconda misura",
    "Label": "Etichetta",
    "First label": "Legenda prima misura",
    "Second label": "Legenda seconda misura",
    "Sort order": "Ordinamento",
    "Show delta": "Mostra delta a destra",
    "Zero guide": "Guida verticale allo zero",
    "Window start": "Riga iniziale",
    "Window count": "Righe visualizzate",
}

CHOICE_KEYS = {
    "Worksheet order": "dumbbell.choice.worksheet_order",
    "Difference ascending": "dumbbell.choice.diff_asc",
    "Difference descending": "dumbbell.choice.diff_desc",
    "Absolute difference descending": "dumbbell.choice.abs_diff_desc",
}

_E = "dumbbell.error."
MESSAGES = {
    "dumbbell.menu": ("Paired dot plot…", "Punti collegati per coppie…"),
    "dumbbell.tab.data": ("Data", "Dati"),
    "dumbbell.tab.appearance": ("Appearance", "Aspetto"),
    "dumbbell.button.swap": ("Swap", "Scambia"),
    "dumbbell.button.swap_tip": (
        "Swap first and second measurement columns and their legend labels.",
        "Scambia prima e seconda misura e le relative etichette di legenda.",
    ),
    "dumbbell.option.none": ("(None — use source row)", "(Nessuna — usa numero di riga)"),
    "dumbbell.placeholder.legend": ("Column title", "Titolo colonna"),
    "dumbbell.preview.title": ("Preview", "Anteprima"),
    "dumbbell.preview.unavailable": (
        "Select two distinct numeric columns with at least one valid pair to preview.",
        "Seleziona due colonne numeriche distinte con almeno una coppia valida per l’anteprima.",
    ),
    "dumbbell.window.caption": ("Row window", "Finestra righe"),
    "dumbbell.window.hint": (
        "With more than 50 pairs, a row window keeps the plot readable while the table retains every observation.",
        "Oltre 50 coppie, una finestra di righe mantiene leggibile il grafico mentre la tabella conserva tutte le osservazioni.",
    ),
    "dumbbell.window.range": (
        "Rows {start}–{end} of {total}",
        "Righe {start}–{end} di {total}",
    ),
    "dumbbell.window.first": ("First", "Prima"),
    "dumbbell.window.prev": ("Prev", "Prec."),
    "dumbbell.window.next": ("Next", "Succ."),
    "dumbbell.window.last": ("Last", "Ultima"),
    "dumbbell.window.start_label": ("Start:", "Inizio:"),
    "dumbbell.window.count_label": ("Rows:", "Righe:"),
    "dumbbell.summary.valid": (
        "Valid pairs: {valid} · Skipped: {skipped}",
        "Coppie valide: {valid} · Scartate: {skipped}",
    ),
    "dumbbell.summary.reasons": (
        " (excluded: {excluded}, missing: {missing}, non-finite: {non_finite})",
        " (escluse: {excluded}, mancanti: {missing}, non finite: {non_finite})",
    ),
    "dumbbell.graph.title": ("Paired dot plot", "Punti collegati per coppie"),
    "dumbbell.graph.value_axis": ("Value", "Valore"),
    "dumbbell.graph.row_axis": ("Observation", "Osservazione"),
    "dumbbell.graph.segments": ("Connecting segments", "Segmenti di collegamento"),
    "dumbbell.graph.zero_guide": ("Zero reference line", "Guida allo zero"),
    "dumbbell.choice.worksheet_order": ("Worksheet order", "Ordine del foglio"),
    "dumbbell.choice.diff_asc": ("Difference ascending", "Differenza crescente"),
    "dumbbell.choice.diff_desc": ("Difference descending", "Differenza decrescente"),
    "dumbbell.choice.abs_diff_desc": (
        "Absolute difference descending",
        "Valore assoluto della differenza decrescente",
    ),
    "graph.inspector.show_kind.dumbbell-first": ("Show first measure", "Mostra prima misura"),
    "graph.inspector.show_kind.dumbbell-second": ("Show second measure", "Mostra seconda misura"),
    "graph.inspector.show_kind.dumbbell-segments": ("Show segments", "Mostra segmenti"),
    "graph.inspector.show_kind.dumbbell-zero": ("Show zero guide", "Mostra guida allo zero"),
    "dumbbell.a11y.name": ("Paired dot plot", "Grafico a punti collegati per coppie"),
    "dumbbell.a11y.summary": (
        "Paired dot plot showing rows {start} to {end} of {total} valid pairs ({first} vs {second}).",
        "Grafico a punti collegati per coppie: righe da {start} a {end} di {total} coppie valide ({first} rispetto a {second}).",
    ),
    "dumbbell.select.hint": (
        "Click a pair to inspect full label and values; double-click or use Go to source row to jump to the worksheet.",
        "Fai clic su una coppia per leggere etichetta completa e valori; doppio clic o Vai alla riga sorgente per aprire la riga del foglio.",
    ),
    "dumbbell.select.detail": (
        "Pos. {position} · Row {row} · {label}: {first_name} = {first_val}, {second_name} = {second_val}, Δ = {delta}",
        "Pos. {position} · Riga {row} · {label}: {first_name} = {first_val}, {second_name} = {second_val}, Δ = {delta}",
    ),
    "dumbbell.select.show_row": ("Go to source row", "Vai alla riga sorgente"),
    "dumbbell.select.none": (
        "Select a pair first to jump to its source row.",
        "Seleziona prima una coppia per raggiungere la riga sorgente.",
    ),
    "dumbbell.select.unresolvable": (
        "Source row is no longer resolvable in the worksheet.",
        "La riga sorgente non è più risolvibile nel foglio.",
    ),
    "dumbbell.select.hidden": (
        "Source row {row} in '{sheet}' is hidden by the active view filter.",
        "La riga sorgente {row} in «{sheet}» è nascosta dal filtro di sola vista attivo.",
    ),
    "dumbbell.select.done": (
        "Selected source row {row} ({label}) in '{sheet}'.",
        "Selezionata la riga sorgente {row} ({label}) in «{sheet}».",
    ),
    "dumbbell.table.Pairs": ("Pairs", "Coppie"),
    "dumbbell.table.Skipped": ("Skipped", "Righe scartate"),
    "dumbbell.table.Settings": ("Settings", "Impostazioni"),
    "dumbbell.header.Source row": ("Source row", "Riga sorgente"),
    "dumbbell.header.Label": ("Label", "Etichetta"),
    "dumbbell.header.First": ("First", "Prima"),
    "dumbbell.header.Second": ("Second", "Seconda"),
    "dumbbell.header.Delta": ("Delta (Second − First)", "Delta (Seconda − Prima)"),
    "dumbbell.header.Position": ("Position", "Posizione"),
    "dumbbell.header.Reason": ("Reason", "Motivo"),
    "dumbbell.header.Value": ("Value", "Valore"),
    "dumbbell.reason.Excluded": ("Excluded", "Esclusa"),
    "dumbbell.reason.Missing": ("Missing", "Mancante"),
    "dumbbell.reason.Non-finite": ("Non-finite", "Non finito"),
    _E + "unique_columns": (
        "Worksheet column names must be unique.",
        "I nomi delle colonne del foglio devono essere univoci.",
    ),
    _E + "choose_first": (
        "Choose an existing column for First measurement.",
        "Scegli una colonna esistente per Prima misura.",
    ),
    _E + "choose_second": (
        "Choose an existing column for Second measurement.",
        "Scegli una colonna esistente per Seconda misura.",
    ),
    _E + "distinct_measures": (
        "Choose two distinct columns for First and Second measurements.",
        "Scegli due colonne distinte per Prima misura e Seconda misura.",
    ),
    _E + "choose_label": (
        "Choose an existing column for Label, or leave it unset.",
        "Scegli una colonna esistente per Etichetta, oppure lasciala vuota.",
    ),
    _E + "sort_order": (
        "Choose a valid Sort order.",
        "Scegli un ordinamento valido.",
    ),
    _E + "flag": (
        "{field}: choose on or off.",
        "{field}: scegli attivo o disattivo.",
    ),
    _E + "window_start": (
        "Window start must be an integer greater than or equal to 1.",
        "La riga iniziale della finestra deve essere un intero maggiore o uguale a 1.",
    ),
    _E + "window_count": (
        "Window count must be an integer greater than or equal to 1.",
        "Il numero di righe della finestra deve essere un intero maggiore o uguale a 1.",
    ),
    _E + "column_boolean": (
        "Column {field} cannot contain boolean values.",
        "La colonna {field} non può contenere valori booleani.",
    ),
    _E + "column_non_numeric": (
        "Column {field} must contain numeric values only (empty cells are skipped).",
        "La colonna {field} deve contenere solo valori numerici (le celle vuote vengono scartate).",
    ),
    _E + "no_valid_pairs": (
        "No valid pairs remain after skipping excluded, missing, or non-finite rows.",
        "Nessuna coppia valida disponibile dopo aver scartato righe escluse, mancanti o non finite.",
    ),
}
