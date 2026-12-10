"""English and Italian text of the pivot table (analisi.pivot_table, trama_qt.pivot_table).

A leaf module: the recipe, the result frames and the engine messages stay English; these strings are what the window
shows. ``pivot.error.*`` are the exact engine messages: ``translate_message`` matches them and copies the placeholder
values literally (column names, aliases, levels and row numbers are never translated).
"""

INTERFACE = {
    "method": ("Pivot table", "Tabella pivot"),
    "menu": ("Pivot table…", "Tabella pivot…"),
    "tab.data": ("Keys", "Chiavi"),
    "tab.measures": ("Measures", "Misure"),
    "tab.preview": ("Preview", "Anteprima"),
    "field.rows": ("Row keys", "Chiavi in riga"),
    "field.column": ("Column key", "Chiave in colonna"),
    "field.measures": ("Measures", "Misure"),
    "field.missing": ("Missing keys", "Chiavi mancanti"),
    "field.total_row": ("Total row", "Riga dei totali"),
    "field.total_column": ("Total column", "Colonna dei totali"),
    "caption.none": ("None", "Nessuna"),
    "caption.missing_column": ("{column} (missing)", "{column} (mancante)"),
    "caption.no_column": ("—", "—"),
    "caption.up": ("Move up", "Sposta su"),
    "caption.down": ("Move down", "Sposta giù"),
    "caption.add": ("Add measure", "Aggiungi misura"),
    "caption.remove": ("Remove", "Rimuovi"),
    "caption.aggregation": ("Statistic", "Statistica"),
    "caption.column": ("Column", "Colonna"),
    "caption.alias": ("Name in the result", "Nome nel risultato"),
    "caption.measure": ("Measure {number}", "Misura {number}"),
    "caption.remove_measure": ("Remove measure {number}", "Rimuovi la misura {number}"),
    "caption.move_measure_up": ("Move measure {number} up", "Sposta su la misura {number}"),
    "caption.move_measure_down": ("Move measure {number} down", "Sposta giù la misura {number}"),
    "choice.omit": ("Omit and report", "Ometti e segnala"),
    "choice.include": ("Include as missing level", "Includi come livello mancante"),
    "aggregation.Row count": ("Row count", "Conteggio righe"),
    "aggregation.N": ("N (numeric)", "N (numerici)"),
    "aggregation.Sum": ("Sum", "Somma"),
    "aggregation.Mean": ("Mean", "Media"),
    "aggregation.Median": ("Median", "Mediana"),
    "aggregation.SD": ("Sample SD", "DS campionaria"),
    "aggregation.Minimum": ("Minimum", "Minimo"),
    "aggregation.Maximum": ("Maximum", "Massimo"),
    "alias.count": ("Rows", "Righe"),
    "alias.measure": ("{aggregation} of {column}", "{aggregation} di {column}"),
    "note.data": (
        "One row of the result for each combination of the row keys, in order of first appearance (an explicit "
        "category order of the column wins). The number 1, the text \"1\" and the text \"001\" are different keys. "
        "The worksheet stays editable: the table is recalculated when the data change.",
        "Una riga del risultato per ogni combinazione delle chiavi in riga, in ordine di prima comparsa (vale "
        "l'ordine delle categorie della colonna, se impostato). Il numero 1, il testo \"1\" e il testo \"001\" sono "
        "chiavi diverse. Il foglio resta modificabile: la tabella si ricalcola quando cambiano i dati."),
    "note.rows": ("1 to 3 keys; checked columns are used from top to bottom.",
                  "Da 1 a 3 chiavi; le colonne spuntate si usano dall'alto in basso."),
    "note.missing": (
        "Omitted rows are listed in Omitted rows. The missing level is a level of its own, never the same as a text "
        "with the same spelling.",
        "Le righe omesse sono elencate in Righe omesse. Il livello mancante è un livello a sé, mai uguale a un testo "
        "scritto allo stesso modo."),
    "note.totals": (
        "Totals are calculated from the underlying rows, not from the cell statistics.",
        "I totali si calcolano dalle righe sottostanti, non dalle statistiche delle celle."),
    "note.measures": (
        "Each measure is a statistic of a column, in this order. A blank, excluded, non-numeric or non-finite value "
        "does not count in N and in the statistics; Row count counts every row with valid keys. Each name must be "
        "unique.",
        "Ogni misura è una statistica di una colonna, in quest'ordine. Un valore vuoto, escluso, non numerico o non "
        "finito non conta in N e nelle statistiche; Conteggio righe conta ogni riga con chiavi valide. Ogni nome "
        "deve essere unico."),
    "preview.title": ("Result preview", "Anteprima del risultato"),
    "preview.rows_one": ("1 row", "1 riga"),
    "preview.rows_many": ("{count} rows", "{count} righe"),
    "preview.columns_one": ("1 column", "1 colonna"),
    "preview.columns_many": ("{count} columns", "{count} colonne"),
    "preview.summary": ("Result: {rows} and {columns}. Source rows used: {used}. Rows omitted for a missing key: "
                        "{omitted}.",
                        "Risultato: {rows} e {columns}. Righe di origine usate: {used}. Righe omesse per una chiave "
                        "mancante: {omitted}."),
    "preview.hidden_rows_one": ("1 more row is not shown.", "Un'altra riga non è mostrata."),
    "preview.hidden_rows_many": ("{count} more rows are not shown.", "Altre {count} righe non sono mostrate."),
    "preview.hidden_columns_one": ("1 more column is not shown.", "Un'altra colonna non è mostrata."),
    "preview.hidden_columns_many": ("{count} more columns are not shown.", "Altre {count} colonne non sono mostrate."),
    "preview.complete": ("The preview shows the whole result.", "L'anteprima mostra tutto il risultato."),
    "preview.limit": ("The preview shows at most {rows} rows and {columns} columns; the limits of the result are "
                      "checked before it is built.",
                      "L'anteprima mostra al massimo {rows} righe e {columns} colonne; i limiti del risultato si "
                      "controllano prima di costruirlo."),
    "preview.error": ("Not ready to run: {message}", "Non pronta per il calcolo: {message}"),
    # Source rows of a cell
    "rows.action": ("Show source rows…", "Mostra righe di origine…"),
    "rows.title": ("Source rows", "Righe di origine"),
    "rows.cell": ("Cell: {row} × {column}", "Cella: {row} × {column}"),
    "rows.key_cell": ("Row: {row}", "Riga: {row}"),
    "rows.statistic": ("{alias} = {aggregation} of {column}", "{alias} = {aggregation} di {column}"),
    "rows.count_statistic": ("{alias} = Row count", "{alias} = Conteggio righe"),
    "rows.summary_count": ("{used} rows with valid keys in this cell.", "{used} righe con chiavi valide in questa cella."),
    "rows.summary_measure": ("{used} of the {all} rows of this cell give a value of {column}; the others are blank, "
                             "excluded, non-numeric or non-finite.",
                             "{used} delle {all} righe di questa cella danno un valore di {column}; le altre sono "
                             "vuote, escluse, non numeriche o non finite."),
    "rows.summary_key": ("{used} rows with valid keys in this result row.",
                         "{used} righe con chiavi valide in questa riga del risultato."),
    "rows.total_note": ("A total lists the union of the rows behind its cells.",
                        "Un totale elenca l'unione delle righe delle sue celle."),
    "rows.header.row": ("Row", "Riga"),
    "rows.header.state": ("State", "Stato"),
    "rows.header.value": ("{column} (value used)", "{column} (valore usato)"),
    "rows.state.found": ("In the worksheet", "Nel foglio"),
    "rows.state.moved": ("In the worksheet, moved from row {row}", "Nel foglio, spostata dalla riga {row}"),
    "rows.state.gone": ("No longer in the worksheet (was row {row})", "Non più nel foglio (era la riga {row})"),
    "rows.state.unknown": ("Cannot be resolved", "Non risolvibile"),
    "rows.go": ("Go to source row", "Vai alla riga di origine"),
    "rows.close": ("Close", "Chiudi"),
    "rows.hint": ("Enter or double-click opens the row in the worksheet.",
                  "Invio o doppio clic apre la riga nel foglio."),
    "rows.none": ("Select a cell of the pivot table first.", "Seleziona prima una cella della tabella pivot."),
    "rows.stale": ("The pivot table is out of date or has no row details: recalculate it first.",
                   "La tabella pivot non è aggiornata o non ha il dettaglio delle righe: ricalcolala prima."),
    "rows.gone": ("Row {row} is no longer in {sheet}: nothing was selected.",
                  "La riga {row} non è più in {sheet}: nessuna selezione."),
    "rows.empty": ("This cell has no source rows.", "Questa cella non ha righe di origine."),
    "rows.wrong_sheet": ("Show source rows works on the Pivot table sheet.",
                         "Mostra righe di origine funziona sul foglio Tabella pivot."),
    "rows.selected": ("Row {row} selected in {sheet}.", "Riga {row} selezionata in {sheet}."),
}

SHEETS = {
    "Pivot table": ("Pivot table", "Tabella pivot"),
    "Rows": ("Rows", "Righe"),
    "Columns": ("Columns", "Colonne"),
    "Source map": ("Source map", "Mappa di origine"),
    "Omitted rows": ("Omitted rows", "Righe omesse"),
    "Settings": ("Settings", "Impostazioni"),
}

HEADERS = {
    "Result row": "Riga del risultato", "Key column": "Colonna chiave", "Kind": "Tipo", "Value": "Valore",
    "Label": "Etichetta", "Result column": "Colonna del risultato", "Name": "Nome", "Role": "Ruolo",
    "Alias": "Nome della misura", "Aggregation": "Statistica", "Measure column": "Colonna misurata",
    "Source row": "Riga di origine", "Column level": "Livello in colonna", "Reason": "Motivo",
    "Setting": "Impostazione",
}

WORDS = {
    "Number": "Numero", "Text": "Testo", "Logical": "Logico", "Date": "Data", "Missing": "Mancante",
    "Total": "Totale", "Row key": "Chiave in riga", "Measure": "Misura",
    "Row count": "Conteggio righe", "N": "N (valori numerici)", "Sum": "Somma", "Mean": "Media",
    "Median": "Mediana", "SD": "DS campionaria", "Minimum": "Minimo", "Maximum": "Massimo",
    "[Total]": "[Totale]", "[Missing level]": "[Livello mancante]",
    "Omit and report": "Ometti e segnala", "Include as missing level": "Includi come livello mancante",
    "Yes": "Sì", "No": "No", "None": "Nessuna",
}

SETTINGS = {
    "Column key": "Chiave in colonna", "Missing keys": "Chiavi mancanti", "Total row": "Riga dei totali",
    "Total column": "Colonna dei totali", "Source rows used": "Righe di origine usate",
    "Rows omitted for a missing key": "Righe omesse per una chiave mancante",
    "Empty rows skipped": "Righe vuote saltate", "Excluded measure values": "Valori misurati esclusi",
    "Result rows": "Righe del risultato", "Result columns": "Colonne del risultato",
    "Row key {number}": "Chiave in riga {number}", "Measure {number}": "Misura {number}",
}

ERRORS = {
    "list": ("The column list is not valid.", "L'elenco delle colonne non è valido."),
    "no_rows_keys": ("Choose at least one row key.", "Scegli almeno una chiave in riga."),
    "too_many_keys": ("Choose at most {limit} row keys.", "Scegli al massimo {limit} chiavi in riga."),
    "missing_column": ('Column "{column}" is not in the table.', 'La colonna "{column}" non è nella tabella.'),
    "twice": ('Column "{column}" is listed twice.', 'La colonna "{column}" è indicata due volte.'),
    "column_key": ("The column key is not valid.", "La chiave in colonna non è valida."),
    "already_row": ('Column "{column}" is already a row key.', 'La colonna "{column}" è già una chiave in riga.'),
    "measure_list": ("The list of measures is not valid.", "L'elenco delle misure non è valido."),
    "no_measures": ("Add at least one measure.", "Aggiungi almeno una misura."),
    "too_many_measures": ("Use at most {limit} measures.", "Usa al massimo {limit} misure."),
    "measure_invalid": ("Measure {number} is not valid.", "La misura {number} non è valida."),
    "aggregation": ("Measure {number}: choose an aggregation.", "Misura {number}: scegli una statistica."),
    "measure_column": ("Measure {number}: choose the column to aggregate.",
                       "Misura {number}: scegli la colonna da riassumere."),
    "measure_missing": ('Measure {number}: column "{column}" is not in the table.',
                        'Misura {number}: la colonna "{column}" non è nella tabella.'),
    "alias_invalid": ("Measure {number}: the name is not valid.", "Misura {number}: il nome non è valido."),
    "alias_long": ("Measure {number}: the name is longer than {limit} characters.",
                   "Misura {number}: il nome supera {limit} caratteri."),
    "alias_twice": ('Measures {first} and {second} have the same name "{alias}". Give each measure its own name.',
                    'Le misure {first} e {second} hanno lo stesso nome "{alias}". Dai a ogni misura un nome '
                    'diverso.'),
    "missing_choice": ('Choose "Omit and report" or "Include as missing level".',
                       'Scegli "Ometti e segnala" o "Includi come livello mancante".'),
    "flag": ("Choose yes or no.", "Scegli sì o no."),
    "key_measure": ('Column "{column}" is a key and cannot be aggregated.',
                    'La colonna "{column}" è una chiave e non si può riassumere.'),
    "no_rows": ("The table has no rows with valid keys in the chosen columns.",
                "La tabella non ha righe con chiavi valide nelle colonne scelte."),
    "columns": ("The result would have {count} columns; the limit is {limit}.",
                "Il risultato avrebbe {count} colonne; il limite è {limit}."),
    "cells": ("The result would have {count} cells ({rows} rows × {columns} columns); the limit is {limit}.",
              "Il risultato avrebbe {count} celle ({rows} righe × {columns} colonne); il limite è {limit}."),
    "map": ("The source map would have {count} rows; the limit is {limit}.",
            "La mappa di origine avrebbe {count} righe; il limite è {limit}."),
    "work": ("The calculation would visit {count} values; the limit is {limit}. Use fewer measures or totals, or "
             "fewer rows.",
             "Il calcolo leggerebbe {count} valori; il limite è {limit}. Usa meno misure o totali, oppure meno "
             "righe."),
    "cancelled": ("Pivot table cancelled.", "Tabella pivot annullata."),
}

EN, IT = {}, {}
for _key, (_en, _it) in INTERFACE.items():
    EN[f"pivot.{_key}"], IT[f"pivot.{_key}"] = _en, _it
for _key, (_en, _it) in SHEETS.items():
    EN[f"pivot.sheet.{_key}"], IT[f"pivot.sheet.{_key}"] = _en, _it
for _key, _it in HEADERS.items():
    EN[f"pivot.header.{_key}"], IT[f"pivot.header.{_key}"] = _key, _it
for _key, (_en, _it) in ERRORS.items():
    EN[f"pivot.error.{_key}"], IT[f"pivot.error.{_key}"] = _en, _it

__all__ = ["EN", "IT", "HEADERS", "SETTINGS", "WORDS"]
SETTINGS.update({"Measure {number} statistic": "Misura {number}, statistica",
                 "Measure {number} column": "Misura {number}, colonna"})
