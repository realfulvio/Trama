"""Individual response waterfall: Italian captions and engine messages.

``analisi.interface_catalog`` merges these tables at the end of its own. Recipes keep canonical
English keys and values; sheet names, column headings and worksheet labels stay literal.
"""

CAPTIONS = {
    "Individual response waterfall": "Risposta per soggetto (waterfall)",
    "Value mode": "Modalità valore",
    "Initial": "Iniziale",
    "Final": "Finale",
    "ID": "ID",
    "Color by group": "Colora per gruppo",
    "Sort order": "Ordinamento",
    "Lower threshold": "Soglia inferiore",
    "Upper threshold": "Soglia superiore",
}

CHOICE_KEYS = {
    "Precalculated value": "waterfall.choice.precalculated",
    "Difference": "waterfall.choice.difference",
    "Percent change": "waterfall.choice.percent_change",
    "Descending": "waterfall.choice.descending",
    "Ascending": "waterfall.choice.ascending",
    "Physical order": "waterfall.choice.physical",
    "Vertical": "waterfall.choice.vertical",
    "Horizontal": "waterfall.choice.horizontal",
}

_E = "waterfall.error."
MESSAGES = {
    "waterfall.graph.title": ("Individual response waterfall", "Risposta per soggetto"),
    "waterfall.graph.subject": ("Subject", "Soggetto"),
    "waterfall.graph.percent": (
        "Percent change ({final} vs {initial}, %)",
        "Variazione percentuale ({final} rispetto a {initial}, %)",
    ),
    "waterfall.graph.missing_group": ("(Missing)", "(Mancante)"),
    "waterfall.graph.above": ("Above (≥ {limit})", "Sopra (≥ {limit})"),
    "waterfall.graph.below": ("Below (≤ {limit})", "Sotto (≤ {limit})"),
    "waterfall.graph.positive": ("Positive (> 0)", "Positivo (> 0)"),
    "waterfall.graph.zero": ("Zero (0)", "Zero (0)"),
    "waterfall.graph.negative": ("Negative (< 0)", "Negativo (< 0)"),
    "waterfall.graph.lower": ("Lower threshold ({limit})", "Soglia inferiore ({limit})"),
    "waterfall.graph.upper": ("Upper threshold ({limit})", "Soglia superiore ({limit})"),
    "waterfall.choice.precalculated": ("Precalculated value", "Valore già calcolato"),
    "waterfall.choice.difference": ("Difference (Final − Initial)", "Differenza (Finale − Iniziale)"),
    "waterfall.choice.percent_change": (
        "Percent change (100 × (Final − Initial) / Initial)",
        "Variazione percentuale (100 × (Finale − Iniziale) / Iniziale)",
    ),
    "waterfall.choice.descending": ("Descending", "Decrescente"),
    "waterfall.choice.ascending": ("Ascending", "Crescente"),
    "waterfall.choice.physical": ("Physical order", "Ordine fisico"),
    "waterfall.choice.vertical": ("Vertical", "Verticale"),
    "waterfall.choice.horizontal": ("Horizontal", "Orizzontale"),
    "graph.inspector.show_kind.waterfall-group": ("Show group", "Mostra gruppo"),
    "graph.inspector.show_kind.waterfall-class": ("Show class", "Mostra classe"),
    "graph.inspector.show_kind.waterfall-bar": ("Show bars", "Mostra barre"),
    "graph.inspector.show_kind.waterfall-threshold": ("Show threshold line", "Mostra linea di soglia"),
    "waterfall.help.caption": ("Note", "Nota"),
    "waterfall.help.text": (
        "Draws one independent bar per subject starting from zero. Ties preserve physical worksheet order. "
        "Lower and upper thresholds are inclusive at boundaries (≤ lower, ≥ upper) and reject lower ≥ upper.",
        "Traccia una barra indipendente per soggetto a partire da zero. A parità di valore mantiene l’ordine "
        "fisico del foglio. Le soglie inferiore e superiore sono inclusive agli estremi (≤ inferiore, ≥ superiore) "
        "e richiedono inferiore < superiore.",
    ),
    "waterfall.table.Responses": ("Responses", "Risposte"),
    "waterfall.table.Skipped": ("Skipped", "Righe scartate"),
    "waterfall.table.Settings": ("Settings", "Impostazioni"),
    "waterfall.header.Source row": ("Source row", "Riga sorgente"),
    "waterfall.header.ID": ("ID", "ID"),
    "waterfall.header.Group": ("Group", "Gruppo"),
    "waterfall.header.Input": ("Input", "Input"),
    "waterfall.header.Value": ("Value", "Valore"),
    "waterfall.header.Rank": ("Rank", "Rango"),
    "waterfall.header.Class": ("Class", "Classe"),
    "waterfall.header.Reason": ("Reason", "Motivo"),
    "waterfall.class.Below": ("Below", "Sotto"),
    "waterfall.class.Intermediate": ("Intermediate", "Intermedia"),
    "waterfall.class.Above": ("Above", "Sopra"),
    "waterfall.reason.Excluded": ("Excluded", "Esclusa"),
    "waterfall.reason.Missing": ("Missing", "Mancante"),
    "waterfall.reason.Non-finite": ("Non-finite", "Non finito"),
    "waterfall.reason.Non-positive initial": ("Non-positive initial", "Iniziale non positivo"),
    _E + "unique_columns": (
        "Worksheet column names must be unique.",
        "I nomi delle colonne del foglio devono essere univoci.",
    ),
    _E + "value_mode": (
        "Choose a valid Value mode.",
        "Scegli una Modalità valore valida.",
    ),
    _E + "choose_value": (
        "Choose an existing column for Value.",
        "Scegli una colonna esistente per Valore.",
    ),
    _E + "choose_initial": (
        "Choose an existing column for Initial.",
        "Scegli una colonna esistente per Iniziale.",
    ),
    _E + "choose_final": (
        "Choose an existing column for Final.",
        "Scegli una colonna esistente per Finale.",
    ),
    _E + "distinct_final": (
        "Choose a Final column different from Initial.",
        "Scegli una colonna Finale diversa da Iniziale.",
    ),
    _E + "choose_id": (
        "Choose an existing column for ID.",
        "Scegli una colonna esistente per ID.",
    ),
    _E + "choose_group": (
        "Choose an existing column for Group.",
        "Scegli una colonna esistente per Gruppo.",
    ),
    _E + "distinct_group": (
        "Choose a Group column different from the value columns.",
        "Scegli una colonna Gruppo diversa dalle colonne di valore.",
    ),
    _E + "flag": (
        "{field}: choose on or off.",
        "{field}: scegli attivo o disattivo.",
    ),
    _E + "color_requires_group": (
        "Select a Group column before enabling Color by group.",
        "Seleziona una colonna Gruppo prima di attivare Colora per gruppo.",
    ),
    _E + "sort_order": (
        "Choose a valid Sort order (Descending, Ascending, or Physical order).",
        "Scegli un ordinamento valido (Decrescente, Crescente o Ordine fisico).",
    ),
    _E + "orientation": (
        "Choose a valid Orientation (Vertical or Horizontal).",
        "Scegli un orientamento valido (Verticale o Orizzontale).",
    ),
    _E + "threshold_number": (
        "{field} must be a finite number, or left blank.",
        "{field} deve essere un numero finito, oppure lasciata vuota.",
    ),
    _E + "threshold_order": (
        "Lower threshold must be strictly less than Upper threshold.",
        "La soglia inferiore deve essere strettamente minore della soglia superiore.",
    ),
    _E + "column_boolean": (
        "Column {field} cannot contain boolean values.",
        "La colonna {field} non può contenere valori booleani.",
    ),
    _E + "column_non_numeric": (
        "Column {field} must contain numeric values only (empty cells are skipped).",
        "La colonna {field} deve contenere solo valori numerici (le celle vuote vengono scartate).",
    ),
    _E + "no_usable_rows": (
        "No valid observations remain to plot after skipping excluded, missing, or invalid rows.",
        "Nessuna osservazione valida da disegnare dopo aver scartato righe escluse, mancanti o non valide.",
    ),
    _E + "too_many_groups": (
        "Color by group supports up to {limit} distinct groups.",
        "Colora per gruppo supporta al massimo {limit} gruppi distinti.",
    ),
}
