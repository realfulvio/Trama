"""Interactive ternary plot: English/Italian captions, UI strings, and engine messages.

``analisi.interface_catalog`` merges ``CAPTIONS`` and ``MESSAGES`` at the end of its own.
Canonical recipe keys and internal result column names stay English across languages.
"""

CAPTIONS = {
    "Ternary plot": "Grafico ternario",
    "Left (A)": "Sinistra (A)",
    "Right (B)": "Destra (B)",
    "Top (C)": "Vertice alto (C)",
    "Group": "Gruppo",
    "ID": "ID",
    "Scale": "Scala",
    "Grid step (%)": "Passo griglia (%)",
    "Show ID labels": "Mostra etichette ID",
    "Percent (0–100%)": "Percentuale (0–100%)",
    "Fraction (0–1)": "Frazioni (0–1)",
}

CHOICE_KEYS = {
    "Percent (0–100%)": "ternary.choice.percent",
    "Fraction (0–1)": "ternary.choice.fraction",
    10: "ternary.choice.step_10",
    20: "ternary.choice.step_20",
    25: "ternary.choice.step_25",
    "10": "ternary.choice.step_10",
    "20": "ternary.choice.step_20",
    "25": "ternary.choice.step_25",
}

_E = "ternary.error."

MESSAGES = {
    "ternary.menu": ("Ternary plot…", "Grafico ternario…"),
    "ternary.tab.data": ("Data", "Dati"),
    "ternary.tab.appearance": ("Appearance", "Aspetto"),
    "ternary.field.left_a": ("Left vertex (A)", "Vertice sinistro (A)"),
    "ternary.field.right_b": ("Right vertex (B)", "Vertice destro (B)"),
    "ternary.field.top_c": ("Top vertex (C)", "Vertice alto (C)"),
    "ternary.field.group": ("Group (optional)", "Gruppo (facoltativo)"),
    "ternary.field.id": ("ID labels (optional)", "ID etichette (facoltativo)"),
    "ternary.field.scale": ("Axis scale", "Scala degli assi"),
    "ternary.field.grid_step": ("Grid step", "Passo della griglia"),
    "ternary.field.show_ids": ("Show ID labels on points", "Mostra etichette ID sui punti"),
    "ternary.option.none": ("(None)", "(Nessuna)"),
    "ternary.choice.percent": ("Percent (0–100%)", "Percentuale (0–100%)"),
    "ternary.choice.fraction": ("Fraction (0–1)", "Frazioni (0–1)"),
    "ternary.choice.step_10": ("10%", "10%"),
    "ternary.choice.step_20": ("20%", "20%"),
    "ternary.choice.step_25": ("25%", "25%"),
    "ternary.button.swap_ab": ("Swap A ↔ B", "Scambia A ↔ B"),
    "ternary.button.swap_ab_tip": (
        "Swap Left (A) and Right (B) columns while keeping column identities.",
        "Scambia le colonne Sinistra (A) e Destra (B) mantenendo le identità.",
    ),
    "ternary.button.rotate": ("Rotate A → B → C", "Ruota A → B → C"),
    "ternary.button.rotate_tip": (
        "Rotate vertex assignments cyclically (A, B, C → B, C, A).",
        "Ruota ciclicamente i vertici (A, B, C → B, C, A).",
    ),
    "ternary.preview.title": ("Preview", "Anteprima"),
    "ternary.preview.unavailable": (
        "Select three distinct numeric columns with at least one valid composition to preview.",
        "Seleziona tre colonne numeriche distinte con almeno una composizione valida per l’anteprima.",
    ),
    "ternary.note.data": (
        "Choose three distinct non-negative numeric columns for Left (A), Right (B), and Top (C). "
        "Each valid row is normalized by its sum without modifying the worksheet; zero in one or two parts is valid.",
        "Scegli tre colonne numeriche distinte non negative per Sinistra (A), Destra (B) e Vertice alto (C). "
        "Ogni riga valida è normalizzata per la sua somma senza modificare il foglio; uno zero in una o due parti è valido.",
    ),
    "ternary.summary.valid": (
        "Valid rows: {valid} · Skipped: {skipped}",
        "Righe valide: {valid} · Scartate: {skipped}",
    ),
    "ternary.summary.reasons": (
        " ({details})",
        " ({details})",
    ),
    "ternary.summary.reason_excluded": ("excluded: {n}", "escluse: {n}"),
    "ternary.summary.reason_missing": ("missing: {n}", "mancanti: {n}"),
    "ternary.summary.reason_non_finite": ("non-finite: {n}", "non finite: {n}"),
    "ternary.summary.reason_negative": ("negative: {n}", "negative: {n}"),
    "ternary.summary.reason_zero": ("zero sum: {n}", "somma nulla: {n}"),
    "ternary.summary.id_cap": (
        "ID labels shown for up to {cap} points ({total} valid rows total).",
        "Etichette ID mostrate fino a {cap} punti ({total} righe valide in totale).",
    ),
    # Graph titles, legends, inspector, a11y
    "ternary.graph.title": ("Ternary plot", "Grafico ternario"),
    "ternary.graph.all_points": ("Observations", "Osservazioni"),
    "ternary.graph.missing_group": ("(Missing)", "(Mancante)"),
    "ternary.graph.grid": ("Ternary grid", "Griglia ternaria"),
    "graph.inspector.show_kind.ternary-points": ("Show points", "Mostra punti"),
    "graph.inspector.show_kind.ternary-group": ("Show group", "Mostra gruppo"),
    "graph.inspector.show_kind.ternary-grid": ("Show grid", "Mostra griglia"),
    "ternary.a11y.name": ("Ternary plot", "Grafico ternario"),
    "ternary.a11y.summary": (
        "Ternary plot of {left} (left), {right} (right), and {top} (top) with {valid} valid observations ({skipped} skipped).",
        "Grafico ternario di {left} (sinistra), {right} (destra) e {top} (vertice alto) con {valid} osservazioni valide ({skipped} scartate).",
    ),
    # Interactive selector & worksheet navigation
    "ternary.select.hint": (
        "Click a point on the triangle or use Previous/Next to inspect observations and jump to the worksheet.",
        "Fai clic su un punto del triangolo o usa Precedente/Successivo per ispezionare le osservazioni e andare al foglio.",
    ),
    "ternary.select.single": (
        "Selected 1 observation: row {row} ({id}) · {left}={pa}, {right}={pb}, {top}={pc}",
        "Selezionata 1 osservazione: riga {row} ({id}) · {left}={pa}, {right}={pb}, {top}={pc}",
    ),
    "ternary.select.overlap": (
        "{count} overlapping/coincident observations at this point — choose a row below and click Go to worksheet.",
        "{count} osservazioni coincidenti o sovrapposte in questo punto — scegli una riga qui sotto e fai clic su Vai al foglio.",
    ),
    "ternary.select.none_hit": (
        "No observation at the clicked location.",
        "Nessuna osservazione nel punto selezionato.",
    ),
    "ternary.select.previous": ("Previous", "Precedente"),
    "ternary.select.next": ("Next", "Successivo"),
    "ternary.select.go": ("Go to worksheet", "Vai al foglio"),
    "ternary.select.clear": ("Clear", "Deseleziona"),
    "ternary.select.no_selection": (
        "Select an observation first to jump to the worksheet.",
        "Seleziona prima un’osservazione per andare al foglio.",
    ),
    "ternary.select.unresolvable": (
        "The source row is no longer available in the worksheet.",
        "La riga sorgente non è più disponibile nel foglio.",
    ),
    "ternary.select.stale": (
        "The source sheet changed or the analysis is frozen; recalculate before jumping to the worksheet.",
        "Il foglio sorgente è cambiato o l’analisi è congelata; ricalcola prima di andare al foglio.",
    ),
    "ternary.select.hidden": (
        "Row {row} ({id}) in “{sheet}” is hidden by the active view filter.",
        "La riga {row} ({id}) in «{sheet}» è nascosta dal filtro di vista attivo.",
    ),
    "ternary.select.done": (
        "Selected row {row} ({id}) in “{sheet}”.",
        "Selezionata la riga {row} ({id}) in «{sheet}».",
    ),
    "ternary.selector.col.row": ("Row", "Riga"),
    "ternary.selector.col.id": ("ID", "ID"),
    "ternary.selector.col.group": ("Group", "Gruppo"),
    "ternary.selector.accessible": ("Candidate observations", "Osservazioni candidate"),
    # Result tables and headers
    "ternary.table.Coordinates": ("Coordinates", "Coordinate"),
    "ternary.table.Skipped": ("Skipped rows", "Righe scartate"),
    "ternary.table.Settings": ("Settings", "Impostazioni"),
    "ternary.header.Source row": ("Source row", "Riga sorgente"),
    "ternary.header.ID": ("ID", "ID"),
    "ternary.header.Raw A": ("A (raw)", "A (originale)"),
    "ternary.header.Raw B": ("B (raw)", "B (originale)"),
    "ternary.header.Raw C": ("C (raw)", "C (originale)"),
    "ternary.header.Share A": ("Share A", "Quota A"),
    "ternary.header.Share B": ("Share B", "Quota B"),
    "ternary.header.Share C": ("Share C", "Quota C"),
    "ternary.header.x": ("x", "x"),
    "ternary.header.y": ("y", "y"),
    "ternary.header.Group": ("Group", "Gruppo"),
    "ternary.header.Code": ("Code", "Codice"),
    "ternary.header.Reason": ("Reason", "Motivo"),
    "ternary.header.Value": ("Value", "Valore"),
    "ternary.reason.excluded": ("Excluded cell", "Cella esclusa"),
    "ternary.reason.missing": ("Missing value", "Valore mancante"),
    "ternary.reason.non_finite": ("Non-finite value", "Valore non finito"),
    "ternary.reason.negative": ("Negative value", "Valore negativo"),
    "ternary.reason.zero": ("Zero sum", "Somma nulla"),
    # Validation errors
    _E + "unique_columns": (
        "Worksheet column names must be unique.",
        "I nomi delle colonne del foglio devono essere univoci.",
    ),
    _E + "choose_a": (
        "Choose an existing column for Left (A).",
        "Scegli una colonna esistente per Sinistra (A).",
    ),
    _E + "choose_b": (
        "Choose an existing column for Right (B).",
        "Scegli una colonna esistente per Destra (B).",
    ),
    _E + "choose_c": (
        "Choose an existing column for Top (C).",
        "Scegli una colonna esistente per Vertice alto (C).",
    ),
    _E + "distinct_columns": (
        "Left (A), Right (B), and Top (C) must be three distinct columns.",
        "Sinistra (A), Destra (B) e Vertice alto (C) devono essere tre colonne distinte.",
    ),
    _E + "choose_group": (
        "Choose an existing column for Group, or leave it unset.",
        "Scegli una colonna esistente per Gruppo, oppure lasciala vuota.",
    ),
    _E + "choose_id": (
        "Choose an existing column for ID, or leave it unset.",
        "Scegli una colonna esistente per ID, oppure lasciala vuota.",
    ),
    _E + "invalid_scale": (
        "Scale must be Percent (0–100%) or Fraction (0–1).",
        "La scala deve essere Percentuale (0–100%) oppure Frazioni (0–1).",
    ),
    _E + "invalid_grid_step": (
        "Grid step (%) must be 10, 20, or 25.",
        "Il passo della griglia (%) deve essere 10, 20 o 25.",
    ),
    _E + "invalid_show_ids": (
        "Show ID labels must be on or off.",
        "Mostra etichette ID deve essere attivo o disattivo.",
    ),
    _E + "column_boolean": (
        "Column {field} cannot contain boolean values.",
        "La colonna {field} non può contenere valori booleani.",
    ),
    _E + "column_non_numeric": (
        "Column {field} must contain numeric values only (empty cells are skipped).",
        "La colonna {field} deve contenere solo valori numerici (le celle vuote vengono scartate).",
    ),
    _E + "no_valid_rows": (
        "No valid rows remain for the ternary plot after skipping invalid compositions ({details}).",
        "Nessuna riga valida disponibile per il grafico ternario dopo gli scarti ({details}).",
    ),
    _E + "empty_worksheet": (
        "No valid rows remain for the ternary plot: the worksheet is empty.",
        "Nessuna riga valida disponibile per il grafico ternario: il foglio dati è vuoto.",
    ),
}
