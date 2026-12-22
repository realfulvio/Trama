"""Scatter plot with marginal histograms: English/Italian captions, UI strings and engine messages.

``analisi.interface_catalog`` merges ``CAPTIONS`` and ``MESSAGES`` at the end of its own.
Recipe keys and result table/column keys stay English in every language.
"""

CAPTIONS = {
    "Scatter plot with marginal histograms": "Dispersione con istogrammi marginali",
    "X bins": "Classi asse X",
    "Y bins": "Classi asse Y",
    "Marginal scale": "Scala istogrammi marginali",
    "Show X marginal": "Mostra istogramma X (sopra)",
    "Show Y marginal": "Mostra istogramma Y (a destra)",
    "Point marker": "Simbolo punti",
    "Point size": "Dimensione punti",
    "Point color": "Colore punti",
    "Bar color": "Colore barre",
    "Bar style": "Stile barre",
}

CHOICE_KEYS = {
    "Count": "marginal_scatter.choice.count",
    "Percent": "marginal_scatter.choice.percent",
    "Circle": "marginal_scatter.choice.marker_circle",
    "Square": "marginal_scatter.choice.marker_square",
    "Triangle": "marginal_scatter.choice.marker_triangle",
    "Diamond": "marginal_scatter.choice.marker_diamond",
    "Plus": "marginal_scatter.choice.marker_plus",
    "Cross": "marginal_scatter.choice.marker_cross",
    "Small": "marginal_scatter.choice.size_small",
    "Medium": "marginal_scatter.choice.size_medium",
    "Large": "marginal_scatter.choice.size_large",
    "Filled": "marginal_scatter.choice.bar_filled",
    "Outline": "marginal_scatter.choice.bar_outline",
    "Hatched": "marginal_scatter.choice.bar_hatched",
}

TAB_KEYS = {
    "Data": "marginal_scatter.tab.data",
    "Options": "marginal_scatter.tab.options",
}

LABEL_KEYS = {
    "X": "marginal_scatter.field.x",
    "Y": "marginal_scatter.field.y",
    "Row label": "marginal_scatter.field.row_id",
    "X bins": "marginal_scatter.field.bins_x",
    "Y bins": "marginal_scatter.field.bins_y",
    "Marginal scale": "marginal_scatter.field.scale",
    "Show X marginal": "marginal_scatter.field.show_x",
    "Show Y marginal": "marginal_scatter.field.show_y",
    "Point marker": "marginal_scatter.field.point_marker",
    "Point size": "marginal_scatter.field.point_size",
    "Point color": "marginal_scatter.field.point_color",
    "Bar color": "marginal_scatter.field.bar_color",
    "Bar style": "marginal_scatter.field.bar_style",
}

_E = "marginal_scatter.error."

MESSAGES = {
    "marginal_scatter.menu": (
        "Scatter plot with marginal histograms…",
        "Dispersione con istogrammi marginali…",
    ),
    "marginal_scatter.tab.data": ("Data", "Dati"),
    "marginal_scatter.tab.options": ("Display", "Visualizzazione"),
    "marginal_scatter.field.x": ("X column", "Colonna X"),
    "marginal_scatter.field.y": ("Y column", "Colonna Y"),
    "marginal_scatter.field.row_id": ("Row ID (optional)", "ID riga (facoltativo)"),
    "marginal_scatter.field.bins_x": ("X bins (2–100)", "Numero di classi X (2–100)"),
    "marginal_scatter.field.bins_y": ("Y bins (2–100)", "Numero di classi Y (2–100)"),
    "marginal_scatter.field.scale": ("Marginal scale", "Scala marginali"),
    "marginal_scatter.field.show_x": ("Show top histogram (X)", "Mostra istogramma sopra (X)"),
    "marginal_scatter.field.show_y": ("Show right histogram (Y)", "Mostra istogramma a destra (Y)"),
    "marginal_scatter.field.point_marker": ("Point marker", "Simbolo punti"),
    "marginal_scatter.field.point_size": ("Point size", "Dimensione punti"),
    "marginal_scatter.field.point_color": ("Point color", "Colore punti"),
    "marginal_scatter.field.bar_color": ("Bar color", "Colore barre"),
    "marginal_scatter.field.bar_style": ("Bar style", "Stile barre"),
    "marginal_scatter.choice.count": ("Counts (frequency)", "Frequenze (conteggi)"),
    "marginal_scatter.choice.percent": ("Percentages (%)", "Percentuali (%)"),
    "marginal_scatter.choice.marker_circle": ("Circle", "Cerchio"),
    "marginal_scatter.choice.marker_square": ("Square", "Quadrato"),
    "marginal_scatter.choice.marker_triangle": ("Triangle", "Triangolo"),
    "marginal_scatter.choice.marker_diamond": ("Diamond", "Rombo"),
    "marginal_scatter.choice.marker_plus": ("Plus", "Più"),
    "marginal_scatter.choice.marker_cross": ("Cross", "Croce"),
    "marginal_scatter.choice.size_small": ("Small", "Piccola"),
    "marginal_scatter.choice.size_medium": ("Medium", "Media"),
    "marginal_scatter.choice.size_large": ("Large", "Grande"),
    "marginal_scatter.choice.bar_filled": ("Filled", "Piene"),
    "marginal_scatter.choice.bar_outline": ("Outline only", "Solo contorno"),
    "marginal_scatter.choice.bar_hatched": ("Hatched", "Tratteggiate"),
    "marginal_scatter.note.data": (
        "All three panels share the same population of valid (X, Y) pairs. An empty or excluded cell on either "
        "coordinate removes the pair from the scatter plot and both histograms and lists it in Skipped rows. "
        "Non-numeric text or infinite values in an included cell stop the calculation with an explicit error.",
        "Tutti e tre i pannelli usano la stessa popolazione di coppie valide (X, Y). Una cella vuota o esclusa "
        "su una coordinata rimuove la coppia dalla dispersione e da entrambi gli istogrammi, elencandola in "
        "Righe scartate. Testo non numerico o valori infiniti in una cella inclusa bloccano il calcolo con un "
        "messaggio preciso.",
    ),
    "marginal_scatter.note.options": (
        "Each axis uses uniform min–max bins: left bound included, right bound excluded except for the closed "
        "last bin (a constant axis uses one bin [v − 0.5, v + 0.5]). Changing bin count on one axis reuses the "
        "other axis; changing scale, marginal visibility or style reuses the aggregation.",
        "Ogni asse usa classi uniformi tra minimo e massimo: estremo sinistro compreso, destro escluso tranne "
        "l’ultima classe chiusa (un asse costante usa una sola classe [v − 0,5, v + 0,5]). Cambiare le classi "
        "di un asse riusa l’altro; cambiare scala, visibilità delle marginali o stile riusa l’aggregazione.",
    ),
    "marginal_scatter.graph.title": (
        "{y} vs {x} · marginal histograms",
        "{y} su {x} · istogrammi marginali",
    ),
    "marginal_scatter.graph.title_scatter_only": (
        "{y} vs {x}",
        "{y} su {x}",
    ),
    "marginal_scatter.axis.count": ("Count", "Frequenza"),
    "marginal_scatter.axis.percent": ("Percent (%)", "Percentuale (%)"),
    "marginal_scatter.note.sampled": (
        "Scatter shows {plotted} of {total} deterministically sampled points; histograms, tables, bar "
        "selection and exports use all {total} valid pairs.",
        "La dispersione mostra {plotted} punti su {total} campionati in modo deterministico; istogrammi, "
        "tabelle, selezione delle barre ed esportazioni usano tutte le {total} coppie valide.",
    ),
    "marginal_scatter.a11y.name": (
        "Scatter plot with marginal histograms",
        "Dispersione con istogrammi marginali",
    ),
    "marginal_scatter.a11y.summary": (
        "Scatter plot of {y} versus {x} with {n} valid pairs ({skipped} skipped), {nx} X bins and {ny} Y bins. "
        "Click a marginal bar or choose one from the selector to highlight its points; press Escape to clear.",
        "Dispersione di {y} su {x} con {n} coppie valide ({skipped} scartate), {nx} classi X e {ny} classi Y. "
        "Fai clic su una barra marginale o sceglila dal selettore per evidenziare i punti; premi Esc per annullare.",
    ),
    "marginal_scatter.select.label": ("Bar:", "Barra:"),
    "marginal_scatter.select.none": ("No bar selected", "Nessuna barra selezionata"),
    "marginal_scatter.select.hint": (
        "Click a bar on X or Y, or pick one from the list, to highlight its points and inspect rows (Esc clears).",
        "Fai clic su una barra di X o Y, oppure sceglila dall’elenco, per evidenziare i punti e vedere le righe (Esc annulla).",
    ),
    "marginal_scatter.select.bar_item": (
        "{axis} bin {index}: {interval} · n = {n} ({pct}%)",
        "Classe {axis} {index}: {interval} · n = {n} ({pct}%)",
    ),
    "marginal_scatter.select.summary": (
        "{axis} bin {index} {interval} · n = {n} · share = {share} ({pct}%)",
        "Classe {axis} {index} {interval} · n = {n} · quota = {share} ({pct}%)",
    ),
    "marginal_scatter.select.summary_empty": (
        "{axis} bin {index} {interval} · n = 0 (empty bin)",
        "Classe {axis} {index} {interval} · n = 0 (classe vuota)",
    ),
    "marginal_scatter.select.show_rows": ("Go to worksheet", "Vai al foglio"),
    "marginal_scatter.select.clear": ("Clear selection", "Annulla selezione"),
    "marginal_scatter.select.no_selection": (
        "Select a bar or row first.",
        "Seleziona prima una barra o una riga.",
    ),
    "marginal_scatter.select.no_rows": (
        "The selected bin contains no valid pairs.",
        "La classe selezionata non contiene coppie valide.",
    ),
    "marginal_scatter.select.sheet_missing": (
        "The source worksheet is not available.",
        "Il foglio dati di origine non è disponibile.",
    ),
    "marginal_scatter.select.stale": (
        "The worksheet changed after the calculation: recalculate the graph first.",
        "Il foglio è cambiato dopo il calcolo: ricalcola prima il grafico.",
    ),
    "marginal_scatter.select.rows_missing": (
        "The selected rows are no longer present in {sheet}.",
        "Le righe selezionate non sono più presenti in {sheet}.",
    ),
    "marginal_scatter.select.rows_hidden": (
        "The selected rows are hidden by the active row filter on {sheet}.",
        "Le righe selezionate sono nascoste dal filtro righe attivo su {sheet}.",
    ),
    "marginal_scatter.select.row_hidden_one": (
        "Row {row} is hidden by the active row filter on {sheet}.",
        "La riga {row} è nascosta dal filtro righe attivo su {sheet}.",
    ),
    "marginal_scatter.select.done_one": (
        "Row {row} selected in {sheet}.",
        "Selezionata la riga {row} in {sheet}.",
    ),
    "marginal_scatter.select.done": (
        "{count} rows selected in {sheet}.",
        "Selezionate {count} righe in {sheet}.",
    ),
    "marginal_scatter.select.done_hidden": (
        "{count} rows selected in {sheet}; {hidden} hidden by the active row filter.",
        "Selezionate {count} righe in {sheet}; {hidden} nascoste dal filtro righe attivo.",
    ),
    "marginal_scatter.select.cleared_recalc": (
        "Bar selection cleared after recalculation.",
        "Selezione della barra azzerata dopo il ricalcolo.",
    ),
    "marginal_scatter.row_removed": ("Removed", "Rimossa"),
    "marginal_scatter.table.X bins": ("X bins", "Classi X"),
    "marginal_scatter.table.Y bins": ("Y bins", "Classi Y"),
    "marginal_scatter.table.Valid pairs": ("Valid pairs", "Coppie valide"),
    "marginal_scatter.table.Skipped rows": ("Skipped rows", "Righe scartate"),
    "marginal_scatter.table.Settings": ("Settings", "Impostazioni"),
    "marginal_scatter.header.Value": ("Value", "Valore"),
    "marginal_scatter.header.Bin": ("Bin", "Classe"),
    "marginal_scatter.header.Lower": ("Lower", "Estremo inf."),
    "marginal_scatter.header.Upper": ("Upper", "Estremo sup."),
    "marginal_scatter.header.Interval": ("Interval", "Intervallo"),
    "marginal_scatter.header.Count": ("Count", "Frequenza (n)"),
    "marginal_scatter.header.Share": ("Share", "Quota"),
    "marginal_scatter.header.Percent (%)": ("Percent (%)", "Percentuale (%)"),
    "marginal_scatter.header.Source rows": ("Source rows", "Righe sorgenti"),
    "marginal_scatter.header.Row labels": ("Row labels", "ID righe"),
    "marginal_scatter.header.Source row": ("Source row", "Riga sorgente"),
    "marginal_scatter.header.Row label": ("Row ID", "ID"),
    "marginal_scatter.header.X": ("X", "X"),
    "marginal_scatter.header.Y": ("Y", "Y"),
    "marginal_scatter.header.X bin": ("X bin", "Classe X"),
    "marginal_scatter.header.Y bin": ("Y bin", "Classe Y"),
    "marginal_scatter.header.Column": ("Column", "Colonna"),
    "marginal_scatter.header.Reason": ("Reason", "Motivo"),
    "marginal_scatter.reason.Excluded cell": ("Excluded cell", "Cella esclusa"),
    "marginal_scatter.reason.Missing value": ("Missing value", "Valore mancante"),
    # Validation errors
    _E + "unique_columns": (
        "Worksheet column names must be unique.",
        "I nomi delle colonne del foglio devono essere univoci.",
    ),
    _E + "choose_x": (
        "Choose the numeric column for X.",
        "Scegli la colonna numerica per X.",
    ),
    _E + "choose_y": (
        "Choose the numeric column for Y.",
        "Scegli la colonna numerica per Y.",
    ),
    _E + "unknown_column": (
        'Column "{name}" is not in the worksheet.',
        "La colonna «{name}» non è nel foglio dati.",
    ),
    _E + "same_column": (
        "Choose two distinct columns for X and Y.",
        "Scegli due colonne distinte per X e Y.",
    ),
    _E + "bad_bins": (
        "The number of bins must be a whole number between 2 and 100.",
        "Il numero di classi deve essere un intero compreso tra 2 e 100.",
    ),
    _E + "bad_scale": (
        "Marginal scale must be Count or Percent.",
        "La scala delle marginali deve essere Frequenze o Percentuali.",
    ),
    _E + "bad_flag": (
        "Option {field} must be on or off.",
        "L’opzione {field} deve essere attiva o disattiva.",
    ),
    _E + "bad_marker": (
        "Choose one of the listed point markers.",
        "Scegli uno dei simboli punto elencati.",
    ),
    _E + "bad_point_size": (
        "Choose one of the listed point sizes.",
        "Scegli una delle dimensioni punto elencate.",
    ),
    _E + "bad_bar_style": (
        "Choose one of the listed bar styles.",
        "Scegli uno degli stili barra elencati.",
    ),
    _E + "bad_color": (
        '"{value}" is not a valid color (use a color name or hex code like #2866ae).',
        "«{value}» non è un colore valido (usa un nome colore o un codice esadecimale come #2866ae).",
    ),
    _E + "text_value": (
        'Non-numeric text "{value}" in included cell of column "{column}" at row {row}.',
        "Testo non numerico «{value}» nella cella inclusa della colonna «{column}» alla riga {row}.",
    ),
    _E + "non_finite_value": (
        'Non-finite value "{value}" in included cell of column "{column}" at row {row}.',
        "Valore non finito «{value}» nella cella inclusa della colonna «{column}» alla riga {row}.",
    ),
    _E + "no_valid_pairs": (
        "No valid (X, Y) pairs are available ({skipped} rows skipped because of empty or excluded cells).",
        "Nessuna coppia valida (X, Y) disponibile ({skipped} righe scartate per celle vuote o escluse).",
    ),
    _E + "empty_worksheet": (
        "The worksheet has no rows: at least one valid (X, Y) pair is required.",
        "Il foglio non contiene righe: serve almeno una coppia valida (X, Y).",
    ),
}
