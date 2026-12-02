"""English and Italian strings for the Missing data patterns analysis, dialog, graph, and detail view."""

SHEET_PREFIX = "missing_patterns.sheet."
HEADER_PREFIX = "missing_patterns.header."
METRIC_PREFIX = "missing_patterns.metric."
ERROR_PREFIX = "missing_patterns.error."

EN = {
    "missing_patterns.method": "Missing data patterns",
    "missing_patterns.menu": "Missing data patterns…",
    "missing_patterns.tab.data": "Variables",
    "missing_patterns.tab.options": "Options",
    "missing_patterns.field.variables": "Columns (in order)",
    "missing_patterns.field.row_id": "Row identifier (optional)",
    "missing_patterns.field.max_plotted": "Maximum patterns in graph",
    "missing_patterns.field.graph": "Create pattern graph",
    "missing_patterns.order.up": "Move up",
    "missing_patterns.order.down": "Move down",
    "missing_patterns.order.all": "Select all",
    "missing_patterns.order.none": "Clear",
    "missing_patterns.note.data": (
        "Choose two or more columns in the order used to build the missingness mask (1 = missing, 0 = present). "
        "Numeric, categorical, boolean, and mixed columns are supported; 0, False, and non-blank text (including '$') "
        "count as observed. The optional row identifier is descriptive only."
    ),
    "missing_patterns.note.options": (
        "Read-only diagnostic analysis: no imputation is performed. Excluded cells count as missing in patterns and "
        "co-absence counts, while the source-row detail distinguishes excluded cells from empty cells. Active row "
        "filters exclude hidden rows from the denominator. Result tables always export every pattern."
    ),
    # Result sheets
    "missing_patterns.sheet.Summary": "Summary",
    "missing_patterns.sheet.By variable": "By variable",
    "missing_patterns.sheet.Patterns": "Patterns",
    "missing_patterns.sheet.Co-absence matrix": "Co-absence matrix",
    # Column headers
    "missing_patterns.header.Metric": "Metric",
    "missing_patterns.header.Count": "Count",
    "missing_patterns.header.Percent (%)": "Percent (%)",
    "missing_patterns.header.Variable": "Variable",
    "missing_patterns.header.Present N": "Present N",
    "missing_patterns.header.Missing N": "Missing N",
    "missing_patterns.header.Empty N": "Empty N",
    "missing_patterns.header.Excluded N": "Excluded N",
    "missing_patterns.header.Missing (%)": "Missing (%)",
    "missing_patterns.header.Present (%)": "Present (%)",
    "missing_patterns.header.Pattern": "Pattern",
    "missing_patterns.header.Missing variables": "Missing variables",
    "missing_patterns.header.Frequency": "Frequency",
    "missing_patterns.header.Cumulative (%)": "Cumulative (%)",
    "missing_patterns.header.Rows with excluded": "Rows with excluded",
    "missing_patterns.header.In graph": "In graph",
    # Summary metrics
    "missing_patterns.metric.Included rows (N)": "Included rows (N)",
    "missing_patterns.metric.Complete rows": "Complete rows",
    "missing_patterns.metric.Partial rows": "Partial rows",
    "missing_patterns.metric.All-missing rows": "All-missing rows",
    "missing_patterns.metric.Filtered-out rows": "Filtered-out rows",
    "missing_patterns.metric.Analyzed variables": "Analyzed variables",
    "missing_patterns.metric.Distinct patterns": "Distinct patterns",
    "missing_patterns.metric.Missing cells (total)": "Missing cells (total)",
    "missing_patterns.metric.Empty cells": "Empty cells",
    "missing_patterns.metric.Excluded cells": "Excluded cells",
    "missing_patterns.metric.Plotted patterns": "Plotted patterns",
    "missing_patterns.metric.Patterns omitted from graph": "Patterns omitted from graph",
    # Cell text
    "missing_patterns.cell.Yes": "Yes",
    "missing_patterns.cell.No": "No",
    # Graph labels and notices
    "missing_patterns.graph.title": "Missing data patterns",
    "missing_patterns.graph.subtitle": "N = {n} included rows · {shown} of {total} patterns shown",
    "missing_patterns.graph.omitted": "{omitted} additional patterns omitted from graph (limit {limit}; all patterns exported in tables)",
    "missing_patterns.graph.legend_present": "Present (0)",
    "missing_patterns.graph.legend_missing": "Missing (1)",
    "missing_patterns.graph.count_axis": "Rows (count)",
    "missing_patterns.graph.pattern_axis": "Pattern (1 = missing)",
    "missing_patterns.graph.empty": "No included rows (N = 0).",
    "missing_patterns.graph.no_missing_note": "No missing or excluded values in the included rows.",
    "missing_patterns.graph.all_missing_note": "All analyzed cells are missing or excluded.",
    "missing_patterns.notice.omitted": (
        "Graph displays the top {shown} of {total} patterns ({omitted} omitted by the limit of {limit}). "
        "The Patterns sheet exports all {total} combinations."
    ),
    "missing_patterns.notice.filtered": (
        "Active worksheet row filter: {included} of {total} rows included ({filtered} filtered out)."
    ),
    "missing_patterns.notice.empty_after_filter": (
        "No rows remain after filtering (N = 0 of {total} source rows). Percentages are undefined."
    ),
    # Detail dialog and page actions
    "missing_patterns.detail.action": "Source rows…",
    "missing_patterns.detail.graph_action": "Pattern details…",
    "missing_patterns.detail.title": "Pattern source rows · {pattern}",
    "missing_patterns.detail.pattern_label": "Pattern",
    "missing_patterns.detail.prev": "Previous",
    "missing_patterns.detail.next": "Next",
    "missing_patterns.detail.close": "Close",
    "missing_patterns.detail.col_row": "Source row",
    "missing_patterns.detail.col_status": "Status",
    "missing_patterns.detail.summary": (
        "Pattern {pattern} · {count} rows ({pct}) · {missing_vars} of {total_vars} variables missing · "
        "Read-only diagnostic view (no imputation)."
    ),
    "missing_patterns.detail.summary_excluded": " Rows with excluded cells: {excluded}.",
    "missing_patterns.detail.status_active": "Active",
    "missing_patterns.detail.status_filtered": "Filtered out now",
    "missing_patterns.detail.status_removed": "Source row removed",
    "missing_patterns.detail.status_sheet_removed": "Source worksheet removed",
    "missing_patterns.detail.row_removed": "— (removed)",
    "missing_patterns.detail.cell_empty": "— (empty)",
    "missing_patterns.detail.cell_excluded": "[Excluded]",
    "missing_patterns.detail.cell_excluded_val": "[Excluded] {value}",
    "missing_patterns.detail.cell_unavailable": "— (unavailable)",
    "missing_patterns.detail.banner_removed_rows": (
        "{removed} of {count} source rows in this pattern have been removed from the worksheet."
    ),
    "missing_patterns.detail.banner_sheet_removed": (
        "The source worksheet «{sheet}» is no longer in the project; live cell values are unavailable."
    ),
    "missing_patterns.detail.empty": "This analysis has no patterns to inspect (N = 0).",
    # Errors (exact canonical English text as key suffix)
    "missing_patterns.error.Choose at least two columns.": "Choose at least two columns.",
    "missing_patterns.error.Choose distinct existing columns.": "Choose distinct existing columns.",
    "missing_patterns.error.Column \"{name}\" is not in the worksheet.": "Column \"{name}\" is not in the worksheet.",
    "missing_patterns.error.Worksheet column names must be unique: \"{name}\" appears more than once.": (
        "Worksheet column names must be unique: \"{name}\" appears more than once."
    ),
    "missing_patterns.error.Column \"{name}\" is selected more than once.": "Column \"{name}\" is selected more than once.",
    "missing_patterns.error.Choose at most {limit} columns.": "Choose at most {limit} columns.",
    "missing_patterns.error.Row identifier \"{name}\" is not in the worksheet.": (
        "Row identifier \"{name}\" is not in the worksheet."
    ),
    "missing_patterns.error.Maximum patterns in graph must be an integer between {low} and {high}.": (
        "Maximum patterns in graph must be an integer between {low} and {high}."
    ),
    "missing_patterns.error.Graph option must be on or off.": "Graph option must be on or off.",
}

IT = {
    "missing_patterns.method": "Profilo dei dati mancanti",
    "missing_patterns.menu": "Profilo dei dati mancanti…",
    "missing_patterns.tab.data": "Variabili",
    "missing_patterns.tab.options": "Opzioni",
    "missing_patterns.field.variables": "Colonne (nell'ordine)",
    "missing_patterns.field.row_id": "Identificativo di riga (facoltativo)",
    "missing_patterns.field.max_plotted": "Massimo numero di pattern nel grafico",
    "missing_patterns.field.graph": "Crea grafico dei pattern",
    "missing_patterns.order.up": "Sposta su",
    "missing_patterns.order.down": "Sposta giù",
    "missing_patterns.order.all": "Seleziona tutte",
    "missing_patterns.order.none": "Deseleziona",
    "missing_patterns.note.data": (
        "Scegli due o più colonne nell'ordine usato per costruire la maschera di assenza (1 = mancante, 0 = presente). "
        "Sono supportate colonne numeriche, categoriali, booleane e miste; 0, False e testo non vuoto (anche «$») "
        "contano come osservazioni. L'identificativo di riga facoltativo è solo descrittivo."
    ),
    "missing_patterns.note.options": (
        "Vista diagnostica in sola lettura: non viene eseguita alcuna imputazione. Le celle escluse contano come "
        "assenti nei pattern e nella matrice di co-assenza, mentre il dettaglio delle righe sorgenti distingue le "
        "celle escluse da quelle vuote. I filtri di riga attivi escludono dal denominatore le righe nascoste. "
        "I fogli risultato esportano sempre tutti i pattern."
    ),
    # Result sheets
    "missing_patterns.sheet.Summary": "Riepilogo",
    "missing_patterns.sheet.By variable": "Per variabile",
    "missing_patterns.sheet.Patterns": "Pattern",
    "missing_patterns.sheet.Co-absence matrix": "Matrice di co-assenza",
    # Column headers
    "missing_patterns.header.Metric": "Metrica",
    "missing_patterns.header.Count": "Conteggio",
    "missing_patterns.header.Percent (%)": "Percentuale (%)",
    "missing_patterns.header.Variable": "Variabile",
    "missing_patterns.header.Present N": "N presenti",
    "missing_patterns.header.Missing N": "N mancanti",
    "missing_patterns.header.Empty N": "N vuote",
    "missing_patterns.header.Excluded N": "N escluse",
    "missing_patterns.header.Missing (%)": "Mancanti (%)",
    "missing_patterns.header.Present (%)": "Presenti (%)",
    "missing_patterns.header.Pattern": "Pattern",
    "missing_patterns.header.Missing variables": "Variabili mancanti",
    "missing_patterns.header.Frequency": "Frequenza",
    "missing_patterns.header.Cumulative (%)": "Cumulata (%)",
    "missing_patterns.header.Rows with excluded": "Righe con escluse",
    "missing_patterns.header.In graph": "Nel grafico",
    # Summary metrics
    "missing_patterns.metric.Included rows (N)": "Righe incluse (N)",
    "missing_patterns.metric.Complete rows": "Righe complete",
    "missing_patterns.metric.Partial rows": "Righe parziali",
    "missing_patterns.metric.All-missing rows": "Righe interamente mancanti",
    "missing_patterns.metric.Filtered-out rows": "Righe escluse dal filtro",
    "missing_patterns.metric.Analyzed variables": "Variabili analizzate",
    "missing_patterns.metric.Distinct patterns": "Pattern distinti",
    "missing_patterns.metric.Missing cells (total)": "Celle mancanti (totale)",
    "missing_patterns.metric.Empty cells": "Celle vuote",
    "missing_patterns.metric.Excluded cells": "Celle escluse",
    "missing_patterns.metric.Plotted patterns": "Pattern nel grafico",
    "missing_patterns.metric.Patterns omitted from graph": "Pattern omessi dal grafico",
    # Cell text
    "missing_patterns.cell.Yes": "Sì",
    "missing_patterns.cell.No": "No",
    # Graph labels and notices
    "missing_patterns.graph.title": "Profilo dei dati mancanti",
    "missing_patterns.graph.subtitle": "N = {n} righe incluse · mostrati {shown} pattern su {total}",
    "missing_patterns.graph.omitted": "{omitted} combinazioni ulteriori omesse dal grafico (limite {limit}; tutti i pattern nei fogli)",
    "missing_patterns.graph.legend_present": "Presente (0)",
    "missing_patterns.graph.legend_missing": "Mancante (1)",
    "missing_patterns.graph.count_axis": "Righe (frequenza)",
    "missing_patterns.graph.pattern_axis": "Pattern (1 = mancante)",
    "missing_patterns.graph.empty": "Nessuna riga inclusa (N = 0).",
    "missing_patterns.graph.no_missing_note": "Nessun valore mancante o escluso nelle righe incluse.",
    "missing_patterns.graph.all_missing_note": "Tutte le celle analizzate risultano mancanti o escluse.",
    "missing_patterns.notice.omitted": (
        "Il grafico mostra i primi {shown} pattern su {total} ({omitted} combinazioni omesse dal limite di {limit}). "
        "Il foglio Pattern esporta tutte le {total} combinazioni."
    ),
    "missing_patterns.notice.filtered": (
        "Filtro righe attivo sul foglio: incluse {included} righe su {total} ({filtered} escluse dal filtro)."
    ),
    "missing_patterns.notice.empty_after_filter": (
        "Nessuna riga rimane dopo il filtro (N = 0 su {total} righe sorgenti). Le percentuali non sono definite."
    ),
    # Detail dialog and page actions
    "missing_patterns.detail.action": "Righe sorgenti…",
    "missing_patterns.detail.graph_action": "Dettaglio pattern…",
    "missing_patterns.detail.title": "Righe sorgenti del pattern · {pattern}",
    "missing_patterns.detail.pattern_label": "Pattern",
    "missing_patterns.detail.prev": "Precedente",
    "missing_patterns.detail.next": "Successivo",
    "missing_patterns.detail.close": "Chiudi",
    "missing_patterns.detail.col_row": "Riga sorgente",
    "missing_patterns.detail.col_status": "Stato",
    "missing_patterns.detail.summary": (
        "Pattern {pattern} · {count} righe ({pct}) · {missing_vars} variabili mancanti su {total_vars} · "
        "Vista diagnostica in sola lettura (nessuna imputazione)."
    ),
    "missing_patterns.detail.summary_excluded": " Righe con celle escluse: {excluded}.",
    "missing_patterns.detail.status_active": "Attiva",
    "missing_patterns.detail.status_filtered": "Attualmente filtrata",
    "missing_patterns.detail.status_removed": "Riga sorgente rimossa",
    "missing_patterns.detail.status_sheet_removed": "Foglio sorgente rimosso",
    "missing_patterns.detail.row_removed": "— (rimossa)",
    "missing_patterns.detail.cell_empty": "— (vuota)",
    "missing_patterns.detail.cell_excluded": "[Esclusa]",
    "missing_patterns.detail.cell_excluded_val": "[Esclusa] {value}",
    "missing_patterns.detail.cell_unavailable": "— (non disponibile)",
    "missing_patterns.detail.banner_removed_rows": (
        "{removed} righe sorgenti su {count} di questo pattern sono state rimosse dal foglio."
    ),
    "missing_patterns.detail.banner_sheet_removed": (
        "Il foglio sorgente «{sheet}» non è più presente nel progetto; i valori correnti non sono disponibili."
    ),
    "missing_patterns.detail.empty": "Questa analisi non contiene pattern da ispezionare (N = 0).",
    # Errors
    "missing_patterns.error.Choose at least two columns.": "Scegli almeno due colonne.",
    "missing_patterns.error.Choose distinct existing columns.": "Scegli colonne esistenti e distinte.",
    "missing_patterns.error.Column \"{name}\" is not in the worksheet.": "La colonna «{name}» non è presente nel foglio.",
    "missing_patterns.error.Worksheet column names must be unique: \"{name}\" appears more than once.": (
        "I nomi delle colonne del foglio devono essere univoci: «{name}» compare più volte."
    ),
    "missing_patterns.error.Column \"{name}\" is selected more than once.": "La colonna «{name}» è selezionata più volte.",
    "missing_patterns.error.Choose at most {limit} columns.": "Scegli al massimo {limit} colonne.",
    "missing_patterns.error.Row identifier \"{name}\" is not in the worksheet.": (
        "L'identificativo di riga «{name}» non è presente nel foglio."
    ),
    "missing_patterns.error.Maximum patterns in graph must be an integer between {low} and {high}.": (
        "Il massimo numero di pattern nel grafico deve essere un intero tra {low} e {high}."
    ),
    "missing_patterns.error.Graph option must be on or off.": "L'opzione del grafico deve essere attiva o disattiva.",
}
