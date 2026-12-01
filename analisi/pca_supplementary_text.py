"""Captions, hints, result labels and messages of the supplementary observations of a PCA, in English and Italian.

The English ``pca.supp.error.`` and ``pca.supp.reason.`` entries are the exact text written by ``pca_supplementary``;
``i18n.translate_message`` turns them back into the active language and copies worksheet names and values literally.
Recipes and result frames keep the canonical English names.
"""
# Canonical English messages written by pca_supplementary (engine text, the recipe language).
MESSAGES = {
    "flag": "{name} must be on or off.",
    "sheet": "Choose a worksheet for the supplementary observations.",
    "sheet_missing": 'The worksheet "{name}" of the supplementary observations is not in the project. '
                     "Choose another worksheet or map the columns again.",
    "sheet_same": 'The supplementary observations must come from a worksheet other than "{name}", which holds the '
                  "estimation data.",
    "sheet_unique": 'The worksheet "{name}" has repeated column names; give each column its own name.',
    "columns_shape": "Map each PCA variable to a column of the supplementary worksheet.",
    "columns_missing": 'Choose the column of the supplementary worksheet for the variable "{name}".',
    "columns_twice": 'The column "{column}" is assigned to both "{first}" and "{second}"; each variable needs its own '
                     "column.",
    "columns_unknown": '"{name}" is not one of the PCA variables.',
    "column_absent": 'The column "{column}" mapped to "{name}" is not in the worksheet "{sheet}". Map the variable '
                     "to another column.",
    "label_absent": 'The label column "{column}" is not in the worksheet "{sheet}".',
    "rows": "The supplementary worksheet has {count} rows; the limit is {limit}.",
}
REASONS = {
    "missing": 'Missing value in "{name}" (column "{column}")',
    "excluded": 'Excluded value in "{name}" (column "{column}")',
    "number": 'Not a number in "{name}" (column "{column}"): {value}',
}


EN = {
    "pca.supp.tab": "Supplementary",
    "pca.supp.field.enable": "Supplementary observations",
    "pca.supp.field.sheet": "Supplementary sheet",
    "pca.supp.field.columns": "Supplementary columns",
    "pca.supp.field.label": "Supplementary label column",
    "pca.supp.field.graph": "Show supplementary observations",
    "pca.supp.header.variable": "Variable",
    "pca.supp.header.column": "Column",
    "pca.supp.header.check": "Check",
    "pca.supp.check.ok": "OK",
    "pca.supp.check.missing": "Not assigned",
    "pca.supp.check.absent": "Column not found",
    "pca.supp.check.twice": "Assigned twice",
    "pca.supp.caption.none_sheet": "(choose a worksheet)",
    "pca.supp.caption.unmapped": "(not assigned)",
    "pca.supp.caption.no_label": "(none)",
    "pca.supp.caption.missing_sheet": "{sheet} (missing)",
    "pca.supp.caption.missing_column": "{column} (missing)",
    "pca.supp.hint.intro": "Project the rows of another worksheet on this PCA. They get scores on the retained "
                           "components and can be drawn on the scores graph, but they never change the estimate: "
                           "eigenvalues, loadings, retention and regions come from this worksheet only.",
    "pca.supp.hint.mapping": "Each PCA variable reads one column of the supplementary sheet; columns with the same "
                             "name are proposed. The column order of the sheet does not matter.",
    "pca.supp.hint.no_sheet": "The project has no other worksheet to read.",
    "pca.supp.hint.changed": "Editing the supplementary sheet recalculates only the projection; editing this "
                             "worksheet refits the PCA once.",
    "pca.supp.hint.problems": "Fix the highlighted rows: {names}.",
    "pca.supp.legend.active": "Estimation rows",
    "pca.supp.legend.supplementary": "Supplementary observations",
    "pca.supp.table.Supplementary scores": "Supplementary scores",
    "pca.supp.table.Supplementary mapping": "Supplementary mapping",
    "pca.supp.header.Source row": "Source row",
    "pca.supp.header.Row identity": "Row identity",
    "pca.supp.header.Label": "Label",
    "pca.supp.header.Status": "Status",
    "pca.supp.header.Variable": "Variable",
    "pca.supp.header.Column": "Column",
    "pca.supp.status.Projected": "Projected",
    **{f"pca.supp.error.{key}": text for key, text in MESSAGES.items()},
    **{f"pca.supp.reason.{key}": text for key, text in REASONS.items()},
}

IT = {
    "pca.supp.tab": "Supplementari",
    "pca.supp.field.enable": "Osservazioni supplementari",
    "pca.supp.field.sheet": "Foglio supplementare",
    "pca.supp.field.columns": "Colonne supplementari",
    "pca.supp.field.label": "Colonna etichette supplementari",
    "pca.supp.field.graph": "Mostra le osservazioni supplementari",
    "pca.supp.header.variable": "Variabile",
    "pca.supp.header.column": "Colonna",
    "pca.supp.header.check": "Controllo",
    "pca.supp.check.ok": "OK",
    "pca.supp.check.missing": "Non assegnata",
    "pca.supp.check.absent": "Colonna assente",
    "pca.supp.check.twice": "Assegnata due volte",
    "pca.supp.caption.none_sheet": "(scegli un foglio)",
    "pca.supp.caption.unmapped": "(non assegnata)",
    "pca.supp.caption.no_label": "(nessuna)",
    "pca.supp.caption.missing_sheet": "{sheet} (mancante)",
    "pca.supp.caption.missing_column": "{column} (mancante)",
    "pca.supp.hint.intro": "Proietta le righe di un altro foglio su questa PCA. Ricevono i punteggi sulle componenti "
                           "trattenute e si possono disegnare nel grafico dei punteggi, ma non cambiano mai la stima: "
                           "autovalori, carichi, ritenzione e regioni vengono solo da questo foglio.",
    "pca.supp.hint.mapping": "Ogni variabile della PCA legge una colonna del foglio supplementare; vengono proposte "
                             "le colonne con lo stesso nome. L'ordine delle colonne del foglio non conta.",
    "pca.supp.hint.no_sheet": "Il progetto non ha un altro foglio da leggere.",
    "pca.supp.hint.changed": "Se modifichi il foglio supplementare si ricalcola solo la proiezione; se modifichi "
                             "questo foglio la PCA si stima di nuovo una volta.",
    "pca.supp.hint.problems": "Correggi le righe evidenziate: {names}.",
    "pca.supp.legend.active": "Righe di stima",
    "pca.supp.legend.supplementary": "Osservazioni supplementari",
    "pca.supp.table.Supplementary scores": "Punteggi supplementari",
    "pca.supp.table.Supplementary mapping": "Mappa supplementare",
    "pca.supp.header.Source row": "Riga di origine",
    "pca.supp.header.Row identity": "Identità di riga",
    "pca.supp.header.Label": "Etichetta",
    "pca.supp.header.Status": "Esito",
    "pca.supp.header.Variable": "Variabile",
    "pca.supp.header.Column": "Colonna",
    "pca.supp.status.Projected": "Proiettata",
    "pca.supp.error.flag": "{name} deve essere attivo o disattivo.",
    "pca.supp.error.sheet": "Scegli un foglio per le osservazioni supplementari.",
    "pca.supp.error.sheet_missing": "Il foglio \"{name}\" delle osservazioni supplementari non è nel progetto. "
                                    "Scegli un altro foglio o associa di nuovo le colonne.",
    "pca.supp.error.sheet_same": "Le osservazioni supplementari devono venire da un foglio diverso da \"{name}\", "
                                 "che contiene i dati di stima.",
    "pca.supp.error.sheet_unique": "Il foglio \"{name}\" ha nomi di colonna ripetuti; dai a ogni colonna un nome "
                                   "diverso.",
    "pca.supp.error.columns_shape": "Associa ogni variabile della PCA a una colonna del foglio supplementare.",
    "pca.supp.error.columns_missing": "Scegli la colonna del foglio supplementare per la variabile \"{name}\".",
    "pca.supp.error.columns_twice": "La colonna \"{column}\" è assegnata sia a \"{first}\" sia a \"{second}\"; "
                                    "ogni variabile ha bisogno di una colonna sua.",
    "pca.supp.error.columns_unknown": "\"{name}\" non è una variabile della PCA.",
    "pca.supp.error.column_absent": "La colonna \"{column}\" associata a \"{name}\" non è nel foglio \"{sheet}\". "
                                    "Associa la variabile a un'altra colonna.",
    "pca.supp.error.label_absent": "La colonna etichette \"{column}\" non è nel foglio \"{sheet}\".",
    "pca.supp.error.rows": "Il foglio supplementare ha {count} righe; il limite è {limit}.",
    "pca.supp.reason.missing": "Valore mancante in \"{name}\" (colonna \"{column}\")",
    "pca.supp.reason.excluded": "Valore escluso in \"{name}\" (colonna \"{column}\")",
    "pca.supp.reason.number": "Non è un numero in \"{name}\" (colonna \"{column}\"): {value}",
}
