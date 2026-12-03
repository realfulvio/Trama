"""Mosaic plot: Italian captions and engine/UI messages.

``analisi.interface_catalog`` merges these tables at the end of its own. Recipes keep canonical
English keys and values; sheet names, column headings, and worksheet labels stay literal.
"""

CAPTIONS = {
    "Mosaic plot": "Grafico a mosaico",
    "X category": "Categoria X",
    "Y category": "Categoria Y",
    "Color mode": "Modalità colore",
    "Tile values": "Valori nelle tessere",
    "Category colors": "Colore per categoria",
    "Departure from independence": "Scostamento dall’indipendenza",
}

CHOICE_KEYS = {
    "Category colors": "mosaic.choice.category",
    "Departure from independence": "mosaic.choice.residual",
    "Counts": "mosaic.choice.counts",
    "Percentages": "mosaic.choice.percentages",
    "None": "mosaic.choice.none",
}

_E = "mosaic.error."
MESSAGES = {
    "graph.inspector.show_kind.mosaic": ("Show category", "Mostra categoria"),
    "mosaic.choice.category": ("Category colors", "Colore per categoria"),
    "mosaic.choice.residual": ("Departure from independence", "Scostamento dall’indipendenza"),
    "mosaic.choice.counts": ("Counts", "Conteggi"),
    "mosaic.choice.percentages": ("Percentages", "Percentuali"),
    "mosaic.choice.none": ("None", "Nessuno"),
    "mosaic.help.caption": ("Note", "Nota"),
    "mosaic.help.text": (
        "Leave Count empty so each complete observation counts as 1. With both categories present, "
        "Count requires non-negative whole integers. Departure from independence colors tiles by "
        "Pearson residuals (O − E) / √E centered neutrally at 0.",
        "Lascia Conteggio vuoto affinché ogni osservazione completa valga 1. Con entrambe le categorie "
        "valide, Conteggio richiede numeri interi non negativi. Scostamento dall’indipendenza colora le "
        "tessere con i residui di Pearson (O − E) / √E centrati su zero neutro.",
    ),
    "mosaic.table.Mosaic cells": ("Mosaic cells", "Celle del mosaico"),
    "mosaic.table.Settings": ("Settings", "Impostazioni"),
    "mosaic.header.Value": ("Value", "Valore"),
    "mosaic.header.Observed": ("Observed", "Osservato"),
    "mosaic.header.Expected": ("Expected", "Atteso"),
    "mosaic.header.Total percent (%)": ("Total percent (%)", "% sul totale"),
    "mosaic.header.Group percent (%)": ("Group percent (%)", "% nel gruppo"),
    "mosaic.header.Pearson residual": ("Pearson residual", "Residuo di Pearson"),
    "mosaic.graph.title": ("Mosaic: {x} × {y}", "Mosaico: {x} × {y}"),
    "mosaic.colorbar.label": (
        "Pearson residual (O − E) / √E",
        "Residuo di Pearson (O − E) / √E",
    ),
    "mosaic.tooltip.tile": (
        "{x_col}: {x_val}\n{y_col}: {y_val}\nObserved: {obs}\nExpected: {exp}\n"
        "Total %: {tot_pct}\nGroup %: {grp_pct}\nPearson residual: {resid}",
        "{x_col}: {x_val}\n{y_col}: {y_val}\nOsservato: {obs}\nAtteso: {exp}\n"
        "% totale: {tot_pct}\n% gruppo: {grp_pct}\nResiduo di Pearson: {resid}",
    ),
    "mosaic.tooltip.na": ("N/A", "N/D"),
    "mosaic.a11y.summary": (
        "Mosaic plot of {x_col} by {y_col} (total count {total}, {n_tiles} visible tiles). {details}",
        "Grafico a mosaico di {x_col} rispetto a {y_col} (conteggio totale {total}, {n_tiles} tessere visibili). {details}",
    ),
    "mosaic.a11y.cell": (
        "{x_val} / {y_val}: observed {obs}, expected {exp}, residual {resid}",
        "{x_val} / {y_val}: osservato {obs}, atteso {exp}, residuo {resid}",
    ),
    _E + "unique_columns": (
        "Worksheet column names must be unique.",
        "I nomi delle colonne del foglio devono essere univoci.",
    ),
    _E + "choose_x": (
        "Choose an existing column for X category.",
        "Scegli una colonna esistente per Categoria X.",
    ),
    _E + "choose_y": (
        "Choose an existing column for Y category.",
        "Scegli una colonna esistente per Categoria Y.",
    ),
    _E + "distinct_y": (
        "Choose two distinct columns for X category and Y category.",
        "Scegli due colonne distinte per Categoria X e Categoria Y.",
    ),
    _E + "choose_count": (
        "Choose an existing column for Count.",
        "Scegli una colonna esistente per Conteggio.",
    ),
    _E + "distinct_count": (
        "Choose a Count column different from X category and Y category.",
        "Scegli una colonna Conteggio diversa da Categoria X e Categoria Y.",
    ),
    _E + "color_mode": (
        "Choose a valid Color mode.",
        "Scegli una modalità colore valida.",
    ),
    _E + "tile_values": (
        "Choose a valid option for Tile values.",
        "Scegli un’opzione valida per Valori nelle tessere.",
    ),
    _E + "no_observations": (
        "No valid observations with both X category and Y category present were found.",
        "Nessuna osservazione valida trovata con entrambe le categorie X e Y presenti.",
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
    _E + "count_non_finite": (
        "{field}: non-finite count value is not allowed at row {row}.",
        "{field}: un valore di conteggio non finito non è consentito alla riga {row}.",
    ),
    _E + "count_non_integer": (
        "{field}: count must be a non-negative whole integer at row {row}.",
        "{field}: il conteggio deve essere un intero non negativo alla riga {row}.",
    ),
    _E + "total_zero": (
        "The total count across valid observations must be strictly greater than zero.",
        "Il totale complessivo dei conteggi sulle osservazioni valide deve essere maggiore di zero.",
    ),
    _E + "too_many_x": (
        "Plot up to {limit} distinct categories on the X axis at once.",
        "È possibile rappresentare al massimo {limit} categorie distinte sull’asse X alla volta.",
    ),
    _E + "too_many_y": (
        "Plot up to {limit} distinct categories on the Y axis at once.",
        "È possibile rappresentare al massimo {limit} categorie distinte sull’asse Y alla volta.",
    ),
    _E + "too_many_cells": (
        "Plot up to {limit} cells in the mosaic grid at once.",
        "È possibile rappresentare al massimo {limit} celle nella griglia del mosaico alla volta.",
    ),
}
