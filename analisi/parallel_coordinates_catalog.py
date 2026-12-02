"""Parallel coordinates: English/Italian captions, UI strings, and engine messages.

``analisi.interface_catalog`` merges ``CAPTIONS`` and ``MESSAGES`` at the end of its own.
Canonical recipe keys and internal table column identifiers stay English across languages.
"""

CAPTIONS = {
    "Parallel coordinates": "Coordinate parallele",
    "Min–max per variable (0–1)": "Min–max per variabile (0–1)",
    "Common scale (original units)": "Scala comune (unità originali)",
    "Parallel coordinates data": "Dati delle coordinate parallele",
    "Axis limits": "Limiti degli assi",
    "Skipped rows": "Righe scartate",
}

_E = "parallel.error."

MESSAGES = {
    "parallel.menu": ("Parallel coordinates…", "Coordinate parallele…"),
    "parallel.tab.data": ("Data", "Dati"),
    "parallel.tab.options": ("Scale and display", "Scala e visualizzazione"),
    "parallel.field.variables": ("Axes (variables)", "Assi (variabili)"),
    "parallel.field.inverted": ("Inverted variables", "Variabili invertite"),
    "parallel.field.id": ("ID (optional)", "ID (facoltativo)"),
    "parallel.field.group": ("Group (optional)", "Gruppo (facoltativo)"),
    "parallel.field.scale": ("Scale mode", "Modalità di scala"),
    "parallel.field.display_limit": ("Display limit (lines)", "Limite di visualizzazione (linee)"),
    "parallel.choice.minmax": ("Min–max per variable (0–1)", "Min–max per variabile (0–1)"),
    "parallel.choice.common": ("Common scale (original units)", "Scala comune (unità originali)"),
    "parallel.order.variable": ("Variable", "Variabile"),
    "parallel.order.invert": ("Invert axis", "Inverti asse"),
    "parallel.order.up": ("Move up", "Sposta su"),
    "parallel.order.down": ("Move down", "Sposta giù"),
    "parallel.order.all": ("Select all", "Seleziona tutte"),
    "parallel.order.none": ("Clear", "Deseleziona"),
    "parallel.order.non_numeric_tag": ("(text)", "(testo)"),
    "parallel.note.data": (
        "Select 2 to 12 numeric columns in axis order. Use Move up / Move down (or Alt+Up / Alt+Down) "
        "to reorder axes, and tick Invert axis independently on any variable. Missing or excluded cells "
        "break polylines without altering source data; rows with fewer than 2 valid values go to Skipped rows.",
        "Seleziona da 2 a 12 colonne numeriche nell’ordine degli assi. Usa Sposta su / Sposta giù "
        "(o Alt+Su / Alt+Giù) per riordinare gli assi e spunta Inverti asse in modo indipendente per "
        "ciascuna variabile. Le celle mancanti o escluse interrompono la polilinea senza modificare il "
        "foglio; le righe con meno di 2 valori validi finiscono in Righe scartate.",
    ),
    "parallel.note.options": (
        "Min–max per variable normalizes each axis to [0, 1] using all finite usable values of that column "
        "(constant columns sit at 0.5) and shows original units as axis ticks. Common scale plots all axes "
        "in shared original units. Display limit caps plotted polylines deterministically while keeping the "
        "full data report complete.",
        "Min–max per variabile normalizza ciascun asse in [0, 1] su tutti i valori finiti utilizzabili della "
        "colonna (le colonne costanti stanno a 0,5) mostrando le unità originali nelle tacche. Scala comune "
        "usa le stesse unità originali su tutti gli assi. Il limite di visualizzazione riduce in modo "
        "riproducibile le linee tracciate lasciando completo il report dei dati.",
    ),
    "parallel.graph.title": ("Parallel coordinates", "Coordinate parallele"),
    "parallel.graph.minmax_ylabel": ("Normalized scale (0–1)", "Scala normalizzata (0–1)"),
    "parallel.graph.common_ylabel": ("Common scale (original units)", "Scala comune (unità originali)"),
    "parallel.graph.mode_minmax": (
        "Scale: Min–max per variable (0–1) · {plotted} observations",
        "Scala: Min–max per variabile (0–1) · {plotted} osservazioni",
    ),
    "parallel.graph.mode_common": (
        "Scale: Common scale (original units) · {plotted} observations",
        "Scala: Scala comune (unità originali) · {plotted} osservazioni",
    ),
    "parallel.graph.truncated": (
        "Showing {plotted} of {usable} usable observations (display limit: {limit}); full report preserved",
        "Visualizzate {plotted} su {usable} osservazioni utilizzabili (limite: {limit}); report completo",
    ),
    "parallel.graph.all_groups": ("All observations", "Tutte le osservazioni"),
    "parallel.graph.missing_group": ("(No group)", "(Senza gruppo)"),
    "parallel.graph.inv_suffix": ("{name}\n(inv.)", "{name}\n(inv.)"),
    "parallel.select.label": ("Observation", "Osservazione"),
    "parallel.select.none": ("(None — show all)", "(Nessuna — mostra tutte)"),
    "parallel.select.row": ("Row {row}", "Riga {row}"),
    "parallel.select.hint": (
        "Click a line or pick an observation in the toolbar to highlight it and inspect original values.",
        "Fai clic su una linea o scegli un’osservazione nella barra in basso per evidenziarla e leggere i valori originali.",
    ),
    "parallel.select.missing_val": ("—", "—"),
    "graph.inspector.show_kind.parallel": ("Show group", "Mostra gruppo"),
    # Sheet names & columns
    "parallel.sheet.data": ("Parallel coordinates data", "Dati coordinate parallele"),
    "parallel.sheet.limits": ("Axis limits", "Limiti degli assi"),
    "parallel.sheet.skipped": ("Skipped rows", "Righe scartate"),
    "parallel.sheet.settings": ("Settings", "Impostazioni"),
    "parallel.col.source_row": ("Source row", "Riga sorgente"),
    "parallel.col.id": ("ID", "ID"),
    "parallel.col.group": ("Group", "Gruppo"),
    "parallel.col.axis_order": ("Axis order", "Ordine asse"),
    "parallel.col.variable": ("Variable", "Variabile"),
    "parallel.col.original_value": ("Original value", "Valore originale"),
    "parallel.col.normalized": ("Normalized position", "Posizione normalizzata"),
    "parallel.col.plotted_y": ("Plotted Y", "Y tracciata"),
    "parallel.col.inverted": ("Inverted", "Invertita"),
    "parallel.col.plotted": ("Plotted", "Tracciata"),
    "parallel.col.n_finite": ("Finite values", "Valori finiti"),
    "parallel.col.minimum": ("Minimum", "Minimo"),
    "parallel.col.maximum": ("Maximum", "Massimo"),
    "parallel.col.constant": ("Constant", "Costante"),
    "parallel.col.scale_lower": ("Scale lower", "Estremo inferiore scala"),
    "parallel.col.scale_upper": ("Scale upper", "Estremo superiore scala"),
    "parallel.col.valid_values": ("Valid values", "Valori validi"),
    "parallel.col.reason": ("Reason", "Motivo"),
    "parallel.col.excluded_cells": ("Excluded cells", "Celle escluse"),
    "parallel.reason.all_excluded_or_empty": (
        "All selected cells excluded or empty",
        "Tutte le celle selezionate escluse o vuote",
    ),
    "parallel.reason.fewer_than_two": (
        "Fewer than 2 valid values",
        "Meno di 2 valori validi",
    ),
    "parallel.bool.yes": ("Yes", "Sì"),
    "parallel.bool.no": ("No", "No"),
    "parallel.none": ("None", "Nessuno"),
    # Errors
    _E + "unique_columns": (
        "Worksheet column names must be unique.",
        "I nomi delle colonne del foglio devono essere univoci.",
    ),
    _E + "choose_variables": (
        "Select 2 to 12 numeric columns.",
        "Seleziona da 2 a 12 colonne numeriche.",
    ),
    _E + "min_variables": (
        "Select at least {min} numeric variables.",
        "Seleziona almeno {min} variabili numeriche.",
    ),
    _E + "max_variables": (
        "Select at most {max} numeric variables.",
        "Seleziona al massimo {max} variabili numeriche.",
    ),
    _E + "duplicate_variable": (
        'Variable "{name}" is listed more than once.',
        'La variabile "{name}" è elencata più di una volta.',
    ),
    _E + "unknown_variable": (
        'Column "{name}" is not in the worksheet.',
        'La colonna "{name}" non è presente nel foglio dati.',
    ),
    _E + "boolean_variable": (
        'Variable "{name}" contains boolean values and cannot be used as a numeric axis.',
        'La variabile "{name}" contiene valori booleani e non può essere usata come asse numerico.',
    ),
    _E + "non_numeric_variable": (
        'Variable "{name}" must contain numeric values only.',
        'La variabile "{name}" deve contenere solo valori numerici.',
    ),
    _E + "non_finite_variable": (
        'Variable "{name}" contains infinite or complex values.',
        'La variabile "{name}" contiene valori infiniti o complessi.',
    ),
    _E + "no_finite_values": (
        'Variable "{name}" has no finite usable values.',
        'La variabile "{name}" non ha valori finiti utilizzabili.',
    ),
    _E + "unknown_inverted": (
        'Inverted variable "{name}" must be one of the selected axes.',
        'La variabile invertita "{name}" deve appartenere agli assi selezionati.',
    ),
    _E + "unknown_id": (
        "Choose an existing column for ID.",
        "Scegli una colonna esistente per ID.",
    ),
    _E + "unknown_group": (
        "Choose an existing column for Group.",
        "Scegli una colonna esistente per Gruppo.",
    ),
    _E + "too_many_groups": (
        "Choose a Group column with at most {limit} distinct groups (found {found}).",
        "Scegli una colonna Gruppo con al massimo {limit} gruppi distinti (trovati {found}).",
    ),
    _E + "invalid_scale": (
        "Choose a valid scale mode.",
        "Scegli una modalità di scala valida.",
    ),
    _E + "invalid_display_limit": (
        "Display limit must be a whole number from {min} to {max}.",
        "Il limite di visualizzazione deve essere un numero intero tra {min} e {max}.",
    ),
    _E + "no_usable_rows": (
        "No observation has at least 2 valid finite values across the selected axes.",
        "Nessuna osservazione ha almeno 2 valori finiti validi tra gli assi selezionati.",
    ),
    _E + "overflow_range": (
        'Variable "{name}" exceeds the finite floating-point range.',
        'La variabile "{name}" supera l’intervallo numerico finito.',
    ),
}
