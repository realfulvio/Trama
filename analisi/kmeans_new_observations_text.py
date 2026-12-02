"""Captions, hints, result labels and messages of the new observations of a K-means fit, in English and Italian.

The English ``kmeans.new.error.`` and ``kmeans.new.reason.`` entries are the exact text written by
``kmeans_new_observations``; ``i18n.translate_message`` turns them back into the active language and copies worksheet
names and values literally. Recipes and result frames keep the canonical English names.
"""
MESSAGES = {
    "flag": "{name} must be on or off.",
    "sheet": "Choose a worksheet for the new observations.",
    "sheet_missing": 'The worksheet "{name}" of the new observations is not in the project. '
                     "Choose another worksheet or map the columns again.",
    "sheet_same": 'The new observations must come from a worksheet other than "{name}", which holds the '
                  "estimation data.",
    "sheet_unique": 'The worksheet "{name}" has repeated column names; give each column its own name.',
    "columns_shape": "Map each K-means variable to a column of the new observations worksheet.",
    "columns_missing": 'Choose the column of the new observations worksheet for the variable "{name}".',
    "columns_twice": 'The column "{column}" is assigned to both "{first}" and "{second}"; each variable needs its own '
                     "column.",
    "columns_unknown": '"{name}" is not one of the K-means variables.',
    "column_absent": 'The column "{column}" mapped to "{name}" is not in the worksheet "{sheet}". Map the variable '
                     "to another column.",
    "label_absent": 'The label column "{column}" is not in the worksheet "{sheet}".',
    "rows": "The new observations worksheet has {count} rows; the limit is {limit}.",
    "detail": "The distances to every cluster would need {cells} cells; the limit is {limit}. Turn the report off "
              "or use fewer rows.",
}
REASONS = {
    "missing": 'Missing value in "{name}" (column "{column}")',
    "excluded": 'Excluded value in "{name}" (column "{column}")',
    "number": 'Not a number in "{name}" (column "{column}"): {value}',
    "range": "Out of the numeric range after scaling",
    "distance_range": "Distance to a cluster exceeds the numeric range",
    "zero": "Zero vector: no direction for the cosine distance",
    "constant": "Constant row: no Pearson correlation",
}
# Fixed values of the rule table (engine text) and their Italian form.
RULE_VALUES = {
    "Nearest final center in the selected distance": "Centro finale più vicino nella distanza scelta",
    "Euclidean (not squared)": "Euclidea (non al quadrato)",
    "Manhattan": "Manhattan",
    "Cosine (1 − cos)": "Coseno (1 − cos)",
    "Pearson correlation (1 − r)": "Correlazione di Pearson (1 − r)",
    "Unscaled": "Nessuna",
    "Centered on the estimation means": "Centrata sulle medie di stima",
    "Standardized with the estimation means and sample SD (n − 1)":
        "Standardizzata con medie e DS campionarie di stima (n − 1)",
    "First cluster in fit order; the row is marked Tie": "Primo gruppo nell'ordine del fit; la riga è segnata Pari",
    "None: a distance is not a probability": "Nessuna: una distanza non è una probabilità",
    "Hartigan–Wong places the estimation rows by transfers that minimize the squared Euclidean within-cluster sum of "
    "squares; new rows go to the nearest final center.":
        "Hartigan–Wong colloca le righe di stima con trasferimenti che minimizzano la somma dei quadrati euclidea "
        "entro i gruppi; le nuove righe vanno al centro finale più vicino.",
}
RULE_ITEMS = {
    "Assignment rule": "Regola di assegnazione",
    "Distance": "Distanza",
    "Column scaling": "Scala delle colonne",
    "Ties": "Pareggi",
    "Probabilities": "Probabilità",
    "Hartigan–Wong": "Hartigan–Wong",
    "Estimation rows not at their nearest center": "Righe di stima non al centro più vicino",
    "Rows assigned": "Righe assegnate",
    "Rows tied": "Righe pari",
    "Rows not assigned": "Righe non assegnate",
}

EN = {
    "kmeans.new.tab": "New observations",
    "kmeans.new.field.enable": "Assign new observations",
    "kmeans.new.field.sheet": "New observations sheet",
    "kmeans.new.field.columns": "New observations columns",
    "kmeans.new.field.label": "New observations label column",
    "kmeans.new.field.detail": "Report distances to every cluster",
    "kmeans.new.header.variable": "Variable",
    "kmeans.new.header.column": "Column",
    "kmeans.new.header.check": "Check",
    "kmeans.new.check.ok": "OK",
    "kmeans.new.check.missing": "Not assigned",
    "kmeans.new.check.absent": "Column not found",
    "kmeans.new.check.twice": "Assigned twice",
    "kmeans.new.caption.none_sheet": "(choose a worksheet)",
    "kmeans.new.caption.unmapped": "(not assigned)",
    "kmeans.new.caption.no_label": "(none)",
    "kmeans.new.caption.missing_sheet": "{sheet} (missing)",
    "kmeans.new.caption.missing_column": "{column} (missing)",
    "kmeans.new.hint.intro": "Assign the rows of another worksheet to the clusters of this fit. Each row goes to the "
                             "nearest final center, in the distance and column scaling of the fit. New rows never "
                             "change the centers, the clusters of this worksheet or the reports.",
    "kmeans.new.hint.mapping": "Each K-means variable reads one column of the new observations sheet; columns with "
                               "the same name are proposed. The column order of the sheet does not matter.",
    "kmeans.new.hint.no_sheet": "The project has no other worksheet to read.",
    "kmeans.new.hint.changed": "Editing the new observations sheet recalculates only the assignment; editing this "
                               "worksheet fits K-means again once.",
    "kmeans.new.hint.problems": "Fix the highlighted rows: {names}.",
    "kmeans.new.table.New observation assignments": "New observation assignments",
    "kmeans.new.table.New observation model": "New observation model",
    "kmeans.new.table.New observation rule": "New observation rule",
    "kmeans.new.table.New observation distances": "New observation distances",
    "kmeans.new.header.Source row": "Source row",
    "kmeans.new.header.Row identity": "Row identity",
    "kmeans.new.header.Label": "Label",
    "kmeans.new.header.Cluster": "Cluster",
    "kmeans.new.header.Distance": "Distance",
    "kmeans.new.header.Second cluster": "Second cluster",
    "kmeans.new.header.Second distance": "Second distance",
    "kmeans.new.header.Margin": "Margin",
    "kmeans.new.header.Status": "Status",
    "kmeans.new.header.Variable": "Variable",
    "kmeans.new.header.Column": "Column",
    "kmeans.new.header.Shift": "Shift",
    "kmeans.new.header.Divisor": "Divisor",
    "kmeans.new.header.Value": "Value",
    "kmeans.new.header.cluster": "Cluster {number}",
    "kmeans.new.header.distance_to": "Distance to cluster {number}",
    "kmeans.new.status.Assigned": "Assigned",
    "kmeans.new.status.Tie": "Tie",
    **{f"kmeans.new.error.{key}": text for key, text in MESSAGES.items()},
    **{f"kmeans.new.reason.{key}": text for key, text in REASONS.items()},
}

IT = {
    "kmeans.new.tab": "Nuove osservazioni",
    "kmeans.new.field.enable": "Assegna nuove osservazioni",
    "kmeans.new.field.sheet": "Foglio delle nuove osservazioni",
    "kmeans.new.field.columns": "Colonne delle nuove osservazioni",
    "kmeans.new.field.label": "Colonna etichette delle nuove osservazioni",
    "kmeans.new.field.detail": "Riporta le distanze da ogni gruppo",
    "kmeans.new.header.variable": "Variabile",
    "kmeans.new.header.column": "Colonna",
    "kmeans.new.header.check": "Controllo",
    "kmeans.new.check.ok": "OK",
    "kmeans.new.check.missing": "Non assegnata",
    "kmeans.new.check.absent": "Colonna assente",
    "kmeans.new.check.twice": "Assegnata due volte",
    "kmeans.new.caption.none_sheet": "(scegli un foglio)",
    "kmeans.new.caption.unmapped": "(non assegnata)",
    "kmeans.new.caption.no_label": "(nessuna)",
    "kmeans.new.caption.missing_sheet": "{sheet} (mancante)",
    "kmeans.new.caption.missing_column": "{column} (mancante)",
    "kmeans.new.hint.intro": "Assegna le righe di un altro foglio ai gruppi di questo fit. Ogni riga va al centro "
                             "finale più vicino, con la distanza e la scala delle colonne del fit. Le nuove righe non "
                             "cambiano mai i centri, i gruppi di questo foglio o i report.",
    "kmeans.new.hint.mapping": "Ogni variabile del K-means legge una colonna del foglio delle nuove osservazioni; "
                               "vengono proposte le colonne con lo stesso nome. L'ordine delle colonne non conta.",
    "kmeans.new.hint.no_sheet": "Il progetto non ha un altro foglio da leggere.",
    "kmeans.new.hint.changed": "Se modifichi il foglio delle nuove osservazioni si ricalcola solo l'assegnazione; se "
                               "modifichi questo foglio il K-means si stima di nuovo una volta.",
    "kmeans.new.hint.problems": "Correggi le righe evidenziate: {names}.",
    "kmeans.new.table.New observation assignments": "Assegnazione delle nuove osservazioni",
    "kmeans.new.table.New observation model": "Modello per le nuove osservazioni",
    "kmeans.new.table.New observation rule": "Regola per le nuove osservazioni",
    "kmeans.new.table.New observation distances": "Distanze delle nuove osservazioni",
    "kmeans.new.header.Source row": "Riga di origine",
    "kmeans.new.header.Row identity": "Identità di riga",
    "kmeans.new.header.Label": "Etichetta",
    "kmeans.new.header.Cluster": "Gruppo",
    "kmeans.new.header.Distance": "Distanza",
    "kmeans.new.header.Second cluster": "Secondo gruppo",
    "kmeans.new.header.Second distance": "Seconda distanza",
    "kmeans.new.header.Margin": "Margine",
    "kmeans.new.header.Status": "Esito",
    "kmeans.new.header.Variable": "Variabile",
    "kmeans.new.header.Column": "Colonna",
    "kmeans.new.header.Shift": "Traslazione",
    "kmeans.new.header.Divisor": "Divisore",
    "kmeans.new.header.Value": "Valore",
    "kmeans.new.header.cluster": "Gruppo {number}",
    "kmeans.new.header.distance_to": "Distanza dal gruppo {number}",
    "kmeans.new.status.Assigned": "Assegnata",
    "kmeans.new.status.Tie": "Pari",
    "kmeans.new.error.flag": "{name} deve essere attivo o disattivo.",
    "kmeans.new.error.sheet": "Scegli un foglio per le nuove osservazioni.",
    "kmeans.new.error.sheet_missing": "Il foglio \"{name}\" delle nuove osservazioni non è nel progetto. "
                                      "Scegli un altro foglio o associa di nuovo le colonne.",
    "kmeans.new.error.sheet_same": "Le nuove osservazioni devono venire da un foglio diverso da \"{name}\", "
                                   "che contiene i dati di stima.",
    "kmeans.new.error.sheet_unique": "Il foglio \"{name}\" ha nomi di colonna ripetuti; dai a ogni colonna un nome "
                                     "diverso.",
    "kmeans.new.error.columns_shape": "Associa ogni variabile del K-means a una colonna del foglio delle nuove "
                                      "osservazioni.",
    "kmeans.new.error.columns_missing": "Scegli la colonna del foglio delle nuove osservazioni per la variabile "
                                        "\"{name}\".",
    "kmeans.new.error.columns_twice": "La colonna \"{column}\" è assegnata sia a \"{first}\" sia a \"{second}\"; "
                                      "ogni variabile ha bisogno di una colonna sua.",
    "kmeans.new.error.columns_unknown": "\"{name}\" non è una variabile del K-means.",
    "kmeans.new.error.column_absent": "La colonna \"{column}\" associata a \"{name}\" non è nel foglio \"{sheet}\". "
                                      "Associa la variabile a un'altra colonna.",
    "kmeans.new.error.label_absent": "La colonna etichette \"{column}\" non è nel foglio \"{sheet}\".",
    "kmeans.new.error.rows": "Il foglio delle nuove osservazioni ha {count} righe; il limite è {limit}.",
    "kmeans.new.error.detail": "Le distanze da ogni gruppo richiederebbero {cells} celle; il limite è {limit}. "
                               "Disattiva il report o usa meno righe.",
    "kmeans.new.reason.missing": "Valore mancante in \"{name}\" (colonna \"{column}\")",
    "kmeans.new.reason.excluded": "Valore escluso in \"{name}\" (colonna \"{column}\")",
    "kmeans.new.reason.number": "Non è un numero in \"{name}\" (colonna \"{column}\"): {value}",
    "kmeans.new.reason.distance_range": "La distanza da un gruppo supera l’intervallo numerico",
    "kmeans.new.reason.range": "Fuori dall'intervallo numerico dopo la scala",
    "kmeans.new.reason.zero": "Vettore nullo: nessuna direzione per la distanza coseno",
    "kmeans.new.reason.constant": "Riga costante: nessuna correlazione di Pearson",
}
