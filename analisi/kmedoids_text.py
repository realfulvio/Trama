"""English and Italian text of K-medoids (PAM): captions, notes, result words, graphs and messages.

A leaf module (it imports nothing from Trama), so the engine takes its messages from here and ``i18n`` merges the
catalogs without a cycle. The engine raises the English text; ``translate_message`` with the prefix
``kmedoids.error.`` shows it in the active language. ``{field}`` and ``{other}`` are canonical field names (the dialog
shows their captions); every other placeholder is a worksheet value or a number copied literally. Each placeholder
appears once per message: the translation matches the English text with one named group per placeholder. Recipes,
sheets and columns stay English.
"""

INTERFACE = {
    "method": ("K-medoids (PAM)", "K-medoids (PAM)"),
    "menu": ("K-medoids (PAM)…", "K-medoids (PAM)…"),
    "tab.data": ("Data", "Dati"),
    "tab.options": ("Options", "Opzioni"),
    "tab.graphs": ("Graphs", "Grafici"),
    "field.variables": ("Variables", "Variabili"),
    "field.id": ("Row identifier (optional)", "Identificativo di riga (facoltativo)"),
    "field.k": ("Number of clusters (k)", "Numero di gruppi (k)"),
    "field.distance": ("Distance", "Distanza"),
    "field.assignment_graph": ("Add the linked assignment graph", "Aggiungi il grafico collegato delle assegnazioni"),
    "field.silhouette_graph": ("Add the linked silhouette graph", "Aggiungi il grafico collegato della silhouette"),
    "field.graph_x": ("Horizontal variable", "Variabile orizzontale"),
    "field.graph_y": ("Vertical variable", "Variabile verticale"),
    "name.variables": ("Variables", "Variabili"),
    "name.id": ("Row identifier", "Identificativo di riga"),
    "name.k": ("Clusters", "Gruppi"),
    "name.distance": ("Distance", "Distanza"),
    "name.assignment_graph": ("Linked assignment graph", "Grafico collegato delle assegnazioni"),
    "name.silhouette_graph": ("Linked silhouette graph", "Grafico collegato della silhouette"),
    "name.graph_x": ("Graph X", "X del grafico"),
    "name.graph_y": ("Graph Y", "Y del grafico"),
    "choice.euclidean": ("Euclidean", "Euclidea"),
    "choice.manhattan": ("Manhattan", "Manhattan"),
    "caption.none": ("None", "Nessuno"),
    "caption.missing_column": ("{column} (missing)", "{column} (mancante)"),
    "note.purpose": (
        "PAM splits the rows into k groups around k medoids: real rows of the worksheet, chosen so that the sum of the "
        "distances from every row to its nearest medoid is as small as the swaps can make it. The result is a local "
        "minimum: BUILD picks the starting medoids and SWAP exchanges a medoid with another row while the sum "
        "decreases.",
        "PAM divide le righe in k gruppi attorno a k medoid: righe reali del foglio, scelte in modo che la somma delle "
        "distanze di ogni riga dal medoid più vicino sia la più piccola che gli scambi riescono a ottenere. Il "
        "risultato è un minimo locale: BUILD sceglie i medoid iniziali e SWAP scambia un medoid con un’altra riga "
        "finché la somma diminuisce."),
    "note.data": (
        "One row per observation. Tick at least two numeric columns: the distances use their original values, in the "
        "order shown. A row with a blank, excluded, text or non-finite value in a ticked column is left out and "
        "listed with its reason. The identifier is only a caption: rows are linked by their identity in the "
        "worksheet, so two rows with the same caption stay two rows.",
        "Una riga per osservazione. Spunta almeno due colonne numeriche: le distanze usano i valori originali, "
        "nell’ordine mostrato. Una riga con una cella vuota, esclusa, di testo o non finita in una colonna spuntata "
        "viene omessa ed elencata con il motivo. L’identificativo è solo una didascalia: le righe sono collegate "
        "dalla loro identità nel foglio, quindi due righe con la stessa didascalia restano due righe."),
    "note.k": (
        "k from 2 to the number of complete rows minus 1, and not above the number of distinct points.",
        "k da 2 al numero di righe complete meno 1, e non oltre il numero di punti distinti."),
    "note.Euclidean": ("√Σ (xᵢ − yᵢ)² on the original values.", "√Σ (xᵢ − yᵢ)² sui valori originali."),
    "note.Manhattan": ("Σ |xᵢ − yᵢ| on the original values.", "Σ |xᵢ − yᵢ| sui valori originali."),
    "note.limits": (
        "At most {rows} complete rows (the N × N distance matrix is checked before it is allocated). The work of the "
        "swaps is limited to {work} distance reads; beyond it the calculation stops with an error and publishes "
        "nothing.",
        "Al massimo {rows} righe complete (la matrice N × N delle distanze viene controllata prima di allocarla). Il "
        "lavoro degli scambi è limitato a {work} letture di distanze; oltre, il calcolo si ferma con un errore e non "
        "pubblica nulla."),
    "note.graphs": (
        "The graphs read the result sheets: changing their axes or markers does not repeat BUILD and SWAP. A graph "
        "already linked to this analysis is kept; change its axes with Change on the graph.",
        "I grafici leggono i fogli dei risultati: cambiare assi o marcatori non ripete BUILD e SWAP. Un grafico già "
        "collegato a questa analisi resta com’è; i suoi assi si cambiano con Cambia sul grafico."),
    "hint.plan": ("{n} complete rows, {variables} variables, {distinct} distinct points, {omitted} omitted.",
                  "{n} righe complete, {variables} variabili, {distinct} punti distinti, {omitted} omesse."),
    "progress.build": ("K-medoids BUILD {step} of {k}: sum of distances {objective}",
                       "K-medoids BUILD {step} di {k}: somma delle distanze {objective}"),
    "progress.swap": ("K-medoids SWAP {step}: sum of distances {objective} (improvement {improvement})",
                      "K-medoids SWAP {step}: somma delle distanze {objective} (miglioramento {improvement})"),
    # graphs
    "graph.method_assignment": ("K-medoids assignment plot", "Grafico delle assegnazioni K-medoids"),
    "graph.method_silhouette": ("K-medoids silhouette plot", "Grafico della silhouette K-medoids"),
    "graph.sheet_assignment": ("K-medoids assignments", "Assegnazioni K-medoids"),
    "graph.sheet_silhouette": ("K-medoids silhouette", "Silhouette K-medoids"),
    "graph.assignment": ("K-medoids assignments · k = {k}", "Assegnazioni K-medoids · k = {k}"),
    "graph.silhouette": ("Silhouette by cluster · k = {k}", "Silhouette per gruppo · k = {k}"),
    "graph.cluster": ("Cluster {number}", "Gruppo {number}"),
    "graph.medoids": ("Medoids", "Medoid"),
    "graph.silhouette_axis": ("Silhouette", "Silhouette"),
    "graph.rows_axis": ("Rows, by cluster", "Righe, per gruppo"),
    "graph.mean": ("Mean of the cluster", "Media del gruppo"),
    "graph.overall": ("Overall mean {value}", "Media complessiva {value}"),
    "graph.field.x": ("Horizontal variable", "Variabile orizzontale"),
    "graph.field.y": ("Vertical variable", "Variabile verticale"),
    "graph.field.medoids": ("Mark the medoids", "Evidenzia i medoid"),
    "graph.name.medoids": ("Medoid markers", "Marcatori dei medoid"),
    "graph.tab": ("Axes", "Assi"),
    "graph.tab_display": ("Markers", "Marcatori"),
    "graph.note": ("The graph reads the assignments sheet: no distance is computed again.",
                   "Il grafico legge il foglio delle assegnazioni: nessuna distanza viene ricalcolata."),
    "select.show_rows": ("Show source row", "Mostra riga sorgente"),
    "select.no_source": ("Choose a row of Assignments, Medoids, Silhouette or Omitted rows.",
                         "Scegli una riga di Assegnazioni, Medoid, Silhouette o Righe omesse."),
    "select.stale": ("The result no longer matches the worksheet: recalculate the analysis.",
                     "Il risultato non corrisponde più al foglio: ricalcola l’analisi."),
    "word.yes": ("Yes", "Sì"),
    "word.no": ("No", "No"),
    "word.none": ("None", "Nessuno"),
    "word.build": ("BUILD", "BUILD"),
    "word.swap": ("SWAP", "SWAP"),
    "word.local": ("Local minimum: no swap lowers the sum of distances",
                   "Minimo locale: nessuno scambio riduce la somma delle distanze"),
    "word.all": ("All", "Tutti"),
    "word.missing": ("missing", "mancante"),
    "word.excluded": ("excluded", "esclusa"),
    "word.text": ("not a number", "non numerica"),
    "word.infinite": ("not finite", "non finita"),
}

ERRORS = {
    "exists": ('{field}: the column "{name}" is not in the worksheet.',
               '{field}: la colonna "{name}" non è nel foglio.'),
    "unique": ('The worksheet has more than one column named "{name}".',
               'Il foglio ha più di una colonna di nome "{name}".'),
    "twice": ('{field}: the column "{name}" is chosen twice.', '{field}: la colonna "{name}" è scelta due volte.'),
    "columns": ("{field}: choose at least two numeric columns.", "{field}: scegli almeno due colonne numeriche."),
    "many": ("{field}: at most {limit} columns ({count} chosen).",
             "{field}: al massimo {limit} colonne ({count} scelte)."),
    "reused": ('{field}: "{name}" is already used as {other}.', '{field}: "{name}" è già usata come {other}.'),
    "choice": ("{field}: choose one of the offered values.", "{field}: scegli uno dei valori proposti."),
    "flag": ("{field}: choose on or off.", "{field}: scegli sì o no."),
    "k_whole": ("{field}: type a whole number of at least 2.", "{field}: scrivi un numero intero di almeno 2."),
    "few_rows": ("{field}: {n} complete rows; PAM needs at least 3.",
                 "{field}: {n} righe complete; PAM ne richiede almeno 3."),
    "k_rows": ("{field}: k = {k} needs more complete rows than clusters (there are {n}).",
               "{field}: k = {k} richiede più righe complete che gruppi (ce ne sono {n})."),
    "k_distinct": ("{field}: k = {k} exceeds the {distinct} distinct points among the complete rows.",
                   "{field}: k = {k} supera i {distinct} punti distinti fra le righe complete."),
    "rows": ("{field}: {n} complete rows exceed the limit of {limit} (the N × N distance matrix would take {bytes} "
             "bytes).",
             "{field}: {n} righe complete superano il limite di {limit} (la matrice N × N delle distanze "
             "occuperebbe {bytes} byte)."),
    "sheet_rows": ("{field}: the worksheet has {count} rows, above the limit of {limit}.",
                   "{field}: il foglio ha {count} righe, oltre il limite di {limit}."),
    "work": ("{field}: BUILD and the first SWAP pass need {work} distance reads, above the budget of {limit}.",
             "{field}: BUILD e il primo passaggio di SWAP richiedono {work} letture di distanze, oltre il budget di "
             "{limit}."),
    "budget": ("{field}: SWAP stopped after {swaps} swaps without reaching a local minimum. The next pass would bring "
               "the work to {work} distance reads, above the budget of {limit}; the last sum of distances was "
               "{objective}. Nothing was published: choose fewer rows or a smaller k.",
               "{field}: SWAP si è fermato dopo {swaps} scambi senza raggiungere un minimo locale. Il passaggio "
               "successivo porterebbe il lavoro a {work} letture di distanze, oltre il budget di {limit}; l’ultima "
               "somma delle distanze era {objective}. Non è stato pubblicato nulla: scegli meno righe o un k più "
               "piccolo."),
    "range": ("{field}: distances or their sums exceed the numeric range. Scale all values down by a common factor.",
              "{field}: le distanze o le loro somme superano il limite numerico. Riduci i valori con un fattore di scala comune."),
    "graph_missing": ("The graph needs the linked assignments of a K-medoids analysis.",
                      "Il grafico richiede le assegnazioni collegate di un’analisi K-medoids."),
    "graph_silhouette": ("The graph needs the linked silhouette of a K-medoids analysis.",
                         "Il grafico richiede la silhouette collegata di un’analisi K-medoids."),
    "graph_variable": ("{field}: choose a variable used by the K-medoids analysis.",
                       "{field}: scegli una variabile usata dall’analisi K-medoids."),
    "graph_same": ("{field}: choose two different variables.", "{field}: scegli due variabili diverse."),
}

SHEETS = {
    "Summary": ("Summary", "Riepilogo"),
    "Medoids": ("Medoids", "Medoid"),
    "Assignments": ("Assignments", "Assegnazioni"),
    "Objective by step": ("Objective by step", "Obiettivo per passo"),
    "Silhouette": ("Silhouette", "Silhouette"),
    "Silhouette by cluster": ("Silhouette by cluster", "Silhouette per gruppo"),
    "Omitted rows": ("Omitted rows", "Righe omesse"),
    "Settings": ("Settings", "Impostazioni"),
}

HEADERS = {
    "Distance": ("Distance", "Distanza"),
    "k": ("k", "k"),
    "N": ("N", "N"),
    "Omitted rows": ("Omitted rows", "Righe omesse"),
    "Variables": ("Variables", "Variabili"),
    "Distinct points": ("Distinct points", "Punti distinti"),
    "Sum of distances to medoids": ("Sum of distances to medoids", "Somma delle distanze dai medoid"),
    "Mean distance to medoid": ("Mean distance to medoid", "Distanza media dal medoid"),
    "BUILD steps": ("BUILD steps", "Passi BUILD"),
    "Swaps": ("Swaps", "Scambi"),
    "Mean silhouette": ("Mean silhouette", "Silhouette media"),
    "Status": ("Status", "Stato"),
    "Cluster": ("Cluster", "Gruppo"),
    "Source row": ("Source row", "Riga sorgente"),
    "Row identifier": ("Row identifier", "Identificativo di riga"),
    "Size": ("Size", "Numerosità"),
    "Medoid source row": ("Medoid source row", "Riga sorgente del medoid"),
    "Medoid identifier": ("Medoid identifier", "Identificativo del medoid"),
    "Distance to medoid": ("Distance to medoid", "Distanza dal medoid"),
    "Medoid": ("Medoid", "Medoid"),
    "Step": ("Step", "Passo"),
    "Phase": ("Phase", "Fase"),
    "Added row": ("Added row", "Riga aggiunta"),
    "Added identifier": ("Added identifier", "Identificativo aggiunto"),
    "Removed row": ("Removed row", "Riga tolta"),
    "Removed identifier": ("Removed identifier", "Identificativo tolto"),
    "Improvement": ("Improvement", "Miglioramento"),
    "Mean distance within cluster (a)": ("Mean distance within cluster (a)", "Distanza media nel gruppo (a)"),
    "Mean distance to nearest cluster (b)": ("Mean distance to nearest cluster (b)",
                                             "Distanza media dal gruppo più vicino (b)"),
    "Nearest cluster": ("Nearest cluster", "Gruppo più vicino"),
    "Minimum silhouette": ("Minimum silhouette", "Silhouette minima"),
    "Maximum silhouette": ("Maximum silhouette", "Silhouette massima"),
    "Reason": ("Reason", "Motivo"),
    "Value": ("Value", "Valore"),
    "Setting": ("Setting", "Impostazione"),
}

SETTINGS = {
    "Variables": "Variabili",
    "Row identifier column": "Colonna dell’identificativo",
    "None (source rows)": "Nessuna (righe sorgente)",
    "Cases used": "Casi usati",
    "Rows with a finite number in every variable. A blank, excluded, non-numeric or non-finite value leaves the whole "
    "row out; it is listed in the omitted rows with its reason. The identifier is a caption only.":
        "Righe con un numero finito in ogni variabile. Un valore vuoto, escluso, non numerico o non finito omette "
        "l’intera riga, elencata fra le righe omesse con il motivo. L’identificativo è solo una didascalia.",
    "N": "N", "Omitted rows": "Righe omesse", "Distinct points": "Punti distinti", "k": "k",
    "Distance": "Distanza", "Definition": "Definizione",
    "d(x, y) = √Σ (xᵢ − yᵢ)², original values": "d(x, y) = √Σ (xᵢ − yᵢ)², valori originali",
    "d(x, y) = Σ |xᵢ − yᵢ|, original values": "d(x, y) = Σ |xᵢ − yᵢ|, valori originali",
    "Objective": "Obiettivo",
    "Sum over the rows of the distance to the nearest medoid; the mean distance is that sum divided by N":
        "Somma sulle righe della distanza dal medoid più vicino; la distanza media è quella somma divisa per N",
    "BUILD": "BUILD",
    "k steps; each adds the row that lowers the sum of distances the most. A row identical to a medoid already "
    "chosen is not a candidate, so the starting medoids are distinct points":
        "k passi; ognuno aggiunge la riga che riduce di più la somma delle distanze. Una riga identica a un medoid "
        "già scelto non è candidata, quindi i medoid iniziali sono punti distinti",
    "SWAP": "SWAP",
    "Each pass evaluates every exchange of a medoid with a row that is not a medoid (and not identical to one) and "
    "makes the exchange with the lowest sum, while it lowers the sum by more than the tie tolerance":
        "Ogni passaggio valuta ogni scambio di un medoid con una riga che non è un medoid (né identica a uno) ed "
        "esegue quello con la somma più bassa, finché riduce la somma di più della tolleranza ai pareggi",
    "Optimum": "Ottimo",
    "Local: PAM stops at a set of medoids that no single swap improves; another start could reach a lower sum":
        "Locale: PAM si ferma su un insieme di medoid che nessuno scambio singolo migliora; un altro punto di "
        "partenza potrebbe raggiungere una somma più bassa",
    "Tie tolerance": "Tolleranza ai pareggi",
    "Ties": "Pareggi",
    "Two candidates tie when their sums differ by at most the tie tolerance; the one whose medoid set, sorted by "
    "source row, comes first wins. A row at the same distance from two medoids joins the one on the earlier source "
    "row. Clusters are numbered in the order of their medoids' source rows":
        "Due candidati sono pari quando le loro somme differiscono al massimo della tolleranza ai pareggi; vince "
        "quello il cui insieme di medoid, ordinato per riga sorgente, viene prima. Una riga alla stessa distanza da "
        "due medoid va con quello sulla riga sorgente precedente. I gruppi sono numerati nell’ordine delle righe "
        "sorgente dei loro medoid",
    "Silhouette": "Silhouette",
    "s = (b − a) / max(a, b); a = mean distance to the other rows of the cluster, b = the smallest mean distance to "
    "the rows of another cluster; a single-row cluster has s = 0":
        "s = (b − a) / max(a, b); a = distanza media dalle altre righe del gruppo, b = la minima distanza media dalle "
        "righe di un altro gruppo; un gruppo di una sola riga ha s = 0",
    "Work": "Lavoro",
    "Swaps": "Scambi",
    "Status": "Stato",
    "Limits": "Limiti",
    "Reference": "Riferimento",
}

LIMITS = ("At most {rows} complete rows (the N × N distance matrix, {bytes} bytes at the limit, is checked before it "
          "is allocated); at most {cells} values; BUILD plus SWAP at most {work} distance reads (a SWAP pass reads "
          "k · (N − k) · N). Beyond the budget the calculation stops with an error and publishes nothing.",
          "Al massimo {rows} righe complete (la matrice N × N delle distanze, {bytes} byte al limite, viene "
          "controllata prima di allocarla); al massimo {cells} valori; BUILD più SWAP al massimo {work} letture di "
          "distanze (un passaggio di SWAP legge k · (N − k) · N). Oltre il budget il calcolo si ferma con un errore e "
          "non pubblica nulla.")

PREFIX = "kmedoids."
ERROR_PREFIX = PREFIX + "error."
SHEET_PREFIX, HEADER_PREFIX = PREFIX + "sheet.", PREFIX + "header."
MESSAGES = {key: english for key, (english, _) in ERRORS.items()}

EN, IT = {}, {}
for _key, (_english, _italian) in INTERFACE.items():
    EN[PREFIX + _key], IT[PREFIX + _key] = _english, _italian
for _key, (_english, _italian) in ERRORS.items():
    EN[ERROR_PREFIX + _key], IT[ERROR_PREFIX + _key] = _english, _italian
for _key, (_english, _italian) in SHEETS.items():
    EN[SHEET_PREFIX + _key], IT[SHEET_PREFIX + _key] = _english, _italian
for _key, (_english, _italian) in HEADERS.items():
    EN[HEADER_PREFIX + _key], IT[HEADER_PREFIX + _key] = _english, _italian
