"""English and Italian text of Principal coordinates and PERMDISP: captions, notes, result words, graphs and messages.

A leaf module (it imports nothing from Trama), so the engine takes its messages from here and ``i18n`` merges the
catalogs without a cycle. The engine raises the English text; ``translate_message`` with the prefix ``pcoa.error.``
shows it in the active language. ``{field}``, ``{other}`` and ``{test}`` are canonical field names (the dialog shows
their captions); every other placeholder is a worksheet value or a number copied literally. Recipes, sheets and
columns stay English.
"""

INTERFACE = {
    "method": ("Principal coordinates and PERMDISP", "Coordinate principali e PERMDISP"),
    "menu": ("Principal coordinates and PERMDISP…", "Coordinate principali e PERMDISP…"),
    "tab.data": ("Data", "Dati"),
    "tab.options": ("Options", "Opzioni"),
    "field.variables": ("Variables", "Variabili"),
    "field.group": ("Group (optional)", "Gruppo (facoltativo)"),
    "field.id": ("Row identifier (optional)", "Identificativo di riga (facoltativo)"),
    "field.distance": ("Distance", "Distanza"),
    "field.test": ("Dispersion test (PERMDISP)", "Test della dispersione (PERMDISP)"),
    "field.bias": ("Small-sample correction √(n/(n − 1))", "Correzione per la numerosità √(n/(n − 1))"),
    "field.permutations": ("Permutations", "Permutazioni"),
    "field.seed": ("Seed", "Seme"),
    "name.variables": ("Variables", "Variabili"),
    "name.group": ("Group", "Gruppo"),
    "name.test": ("Dispersion test", "Test della dispersione"),
    "name.bias": ("Small-sample correction", "Correzione per la numerosità"),
    "name.linked": ("Linked graphs", "Grafici collegati"),
    "choice.euclidean": ("Euclidean", "Euclidea"),
    "choice.standardized": ("Euclidean (standardized)", "Euclidea (standardizzata)"),
    "choice.bray": ("Bray–Curtis (Lingoes correction)", "Bray–Curtis (correzione di Lingoes)"),
    "caption.none": ("None", "Nessuno"),
    "caption.missing_column": ("{column} (missing)", "{column} (mancante)"),
    "note.purpose": (
        "Principal coordinates place the rows in a few axes that keep their distances. PERMANOVA asks whether the "
        "groups differ in position in the space of the distances; a different dispersion can also affect PERMANOVA. "
        "PERMDISP asks how far the rows lie from the centre of their own group.",
        "Le coordinate principali dispongono le righe su pochi assi che conservano le loro distanze. La PERMANOVA "
        "riguarda le differenze di posizione fra gruppi nello spazio delle distanze; una dispersione diversa può "
        "influenzare la PERMANOVA. PERMDISP riguarda quanto le osservazioni si allontanano dal centro del proprio "
        "gruppo."),
    "note.data": (
        "One row per unit. Tick at least two numeric columns (their order is kept). The group colours the graph and is "
        "needed by the dispersion test; the identifier is a label only. A row with a blank, excluded or non-numeric "
        "value, or without a group when the group is chosen, is left out and listed with its reason.",
        "Una riga per unità. Spunta almeno due colonne numeriche (l’ordine viene conservato). Il gruppo colora il "
        "grafico ed è necessario per il test della dispersione; l’identificativo è solo un’etichetta. Una riga con un "
        "valore vuoto, escluso o non numerico, o senza gruppo quando il gruppo è scelto, viene omessa ed elencata con "
        "il motivo."),
    "note.Euclidean": ("Euclidean distances on the values as they are: a variable with a larger unit weighs more.",
                       "Distanze euclidee sui valori così come sono: una variabile con un’unità più grande pesa di "
                       "più."),
    "note.Euclidean (standardized)": (
        "Each variable is centred and divided by its SD (divisor N − 1) on the rows used, so the variables weigh the "
        "same. A constant variable has no standardized value.",
        "Ogni variabile è centrata e divisa per la sua DS (divisore N − 1) sulle righe usate, così le variabili pesano "
        "allo stesso modo. Una variabile costante non ha valore standardizzato."),
    "note.Bray–Curtis (Lingoes correction)": (
        "Bray–Curtis dissimilarity Σ|x − y| / Σ(x + y) on the original values, which must not be negative. When the "
        "dissimilarities cannot be drawn exactly in a Euclidean space (a negative eigenvalue), the Lingoes correction "
        "adds the same constant 2c to every squared distance: c and the original eigenvalue are reported. At most "
        "{limit} complete rows.",
        "Dissimilarità di Bray–Curtis Σ|x − y| / Σ(x + y) sui valori originali, che non devono essere negativi. Se le "
        "dissimilarità non si possono rappresentare esattamente in uno spazio euclideo (un autovalore negativo), la "
        "correzione di Lingoes aggiunge la stessa costante 2c a ogni distanza al quadrato: c e l’autovalore originale "
        "sono riportati. Al massimo {limit} righe complete."),
    "note.test": (
        "PERMDISP: distance of each row from the centroid of its group, compared by a one-way ANOVA; p from "
        "permutations of the residuals. It needs a group with at least two levels and at least two complete rows in "
        "every level.",
        "PERMDISP: distanza di ogni riga dal centroide del suo gruppo, confrontata con un’ANOVA a una via; p dalle "
        "permutazioni dei residui. Servono un gruppo con almeno due livelli e almeno due righe complete per livello."),
    "note.seed": ("The same seed and the same number of permutations give the same p. p = (extreme + 1) / (B + 1).",
                  "Lo stesso seme e lo stesso numero di permutazioni danno lo stesso p. p = (estreme + 1) / (B + 1)."),
    "hint.plan": ("{n} complete rows, {variables} variables, {groups}.", "{n} righe complete, {variables} variabili, "
                                                                         "{groups}."),
    "hint.groups": ("{count} groups", "{count} gruppi"),
    "hint.no_group": ("no group", "nessun gruppo"),
    "word.ok": ("OK", "OK"),
    "word.none": ("None", "Nessuno"),
    "word.yes": ("Yes", "Sì"),
    "word.no": ("No", "No"),
    "word.not_requested": ("Not requested", "Non richiesto"),
    "word.rank_zero": ("No positive axis: every row used is identical (rank zero), so there is no ordination",
                       "Nessun asse positivo: tutte le righe usate sono identiche (rango zero), quindi non c’è "
                       "ordinamento"),
    "word.one_axis": ("One positive axis: the graph shows a single coordinate",
                      "Un solo asse positivo: il grafico mostra una sola coordinata"),
    "word.residual_zero": ("F and p not computed: the distances to the centroid are equal within every group "
                           "(residual variance 0)",
                           "F e p non calcolati: le distanze dal centroide sono uguali dentro ogni gruppo (varianza "
                           "residua 0)"),
    "word.groups": ("Groups", "Gruppi"),
    "word.residual": ("Residual", "Residuo"),
    "word.total": ("Total", "Totale"),
    "word.missing": ("missing", "mancante"),
    "word.excluded": ("excluded", "esclusa"),
    "word.text": ("not a number", "non numerica"),
    "word.infinite": ("not finite", "non finita"),
    # graphs
    "graph.ordination": ("Principal coordinates", "Coordinate principali"),
    "graph.dispersion": ("Distances to the group centroid", "Distanze dal centroide del gruppo"),
    "graph.axis": ("Axis {axis} ({share} % of inertia)", "Asse {axis} ({share} % dell’inerzia)"),
    "graph.axis_plain": ("Axis {axis}", "Asse {axis}"),
    "graph.rows": ("Rows", "Righe"),
    "graph.centroids": ("Group centroids", "Centroidi dei gruppi"),
    "graph.mean": ("Mean distance", "Distanza media"),
    "graph.distance": ("Distance to centroid", "Distanza dal centroide"),
    "graph.group": ("Group", "Gruppo"),
    "graph.missing": ("The linked sheet is not available: recalculate the analysis.",
                      "Il foglio collegato non è disponibile: ricalcola l’analisi."),
    "graph.no_distances": ("The distances to the centroids exist only with the dispersion test: tick it in the "
                           "analysis to draw this graph.",
                           "Le distanze dai centroidi esistono solo con il test della dispersione: attivalo "
                           "nell’analisi per disegnare questo grafico."),
    "graph.rank_zero": ("No positive axis (rank zero): every row used is identical, so there is nothing to draw.",
                        "Nessun asse positivo (rango zero): tutte le righe usate sono identiche, quindi non c’è nulla "
                        "da disegnare."),
    "graph.axis_range": ("{field}: choose an axis from 1 to {count}.", "{field}: scegli un asse da 1 a {count}."),
    "graph.same_axis": ("Choose two different axes.", "Scegli due assi diversi."),
    "graph.sheet_ordination": ("PCoA graph", "Grafico PCoA"),
    "graph.sheet_dispersion": ("PERMDISP graph", "Grafico PERMDISP"),
    "graph.method_ordination": ("PCoA ordination graph", "Grafico di ordinamento PCoA"),
    "graph.method_dispersion": ("PERMDISP distances graph", "Grafico delle distanze PERMDISP"),
    "graph.tab": ("Axes", "Assi"),
    "graph.tab_display": ("Display", "Elementi"),
    "graph.note": (
        "Axes, centroids and segments change the drawing only: the ordination is not calculated again. The second axis "
        "is off when the ordination has a single positive axis.",
        "Assi, centroidi e segmenti cambiano solo il disegno: l’ordinamento non viene ricalcolato. Il secondo asse è "
        "disattivato quando l’ordinamento ha un solo asse positivo."),
    "graph.field.x": ("Horizontal axis", "Asse orizzontale"),
    "graph.field.y": ("Vertical axis", "Asse verticale"),
    "graph.field.centroids": ("Show the group centroids", "Mostra i centroidi dei gruppi"),
    "graph.field.segments": ("Segments from each point to its centroid", "Segmenti da ogni punto al suo centroide"),
    "graph.name.centroids": ("Centroids", "Centroidi"),
    "graph.name.segments": ("Segments to centroids", "Segmenti ai centroidi"),
    "graph.choice.axis": ("Axis {axis} ({share} %)", "Asse {axis} ({share} %)"),
    "graph.choice.off": ("Off (single axis)", "Disattivato (un solo asse)"),
    "select.show_rows": ("Show source rows", "Mostra righe sorgenti"),
    "select.axes": ("Axes and segments…", "Assi e segmenti…"),
    "select.hint": ("Click a point to select it; double-click or Show source rows selects its worksheet row.",
                    "Fai clic su un punto per selezionarlo; il doppio clic o Mostra righe sorgenti seleziona la sua "
                    "riga del foglio."),
    "select.point": ("Row {row} · {name} · {group} · {values}", "Riga {row} · {name} · {group} · {values}"),
    "select.none": ("Select a point of the graph first.", "Seleziona prima un punto del grafico."),
    "select.done": ("Source row of the point selected in {sheet}.", "Riga sorgente del punto selezionata in {sheet}."),
    "select.stale": ("The graph is out of date: recalculate it before opening its rows.",
                     "Il grafico non è aggiornato: ricalcolalo prima di aprire le sue righe."),
    "select.missing": ("The source row of this point is no longer in {sheet}.",
                       "La riga sorgente di questo punto non è più in {sheet}."),
    "select.hidden": ("The source row of this point is hidden by the row filter.",
                      "La riga sorgente di questo punto è nascosta dal filtro delle righe."),
    "select.no_source": ("Select a row with a source row first.", "Seleziona prima una riga con una riga sorgente."),
}

ERRORS = {
    "choice": ("{field}: choose one of the listed options.", "{field}: scegli una delle opzioni elencate."),
    "flag": ("{field} must be on or off.", "{field} deve essere attivo o disattivo."),
    "whole": ("{field} must be a whole number from {low} to {high}.",
              "{field} deve essere un numero intero da {low} a {high}."),
    "columns": ("{field}: tick at least two numeric columns.", "{field}: spunta almeno due colonne numeriche."),
    "exists": ('Choose an existing column for {field}: "{name}" is not in the worksheet.',
               'Scegli una colonna esistente per {field}: "{name}" non è nel foglio.'),
    "unique": ('Worksheet column names must be unique: "{name}" appears more than once.',
               'I nomi delle colonne del foglio devono essere univoci: "{name}" compare più volte.'),
    "twice": ('{field}: "{name}" is ticked twice.', '{field}: "{name}" è spuntata due volte.'),
    "many": ("{field}: at most {limit} columns; {count} are ticked.",
             "{field}: al massimo {limit} colonne; ne sono spuntate {count}."),
    "reused": ('{field}: "{name}" is also chosen in {other}.', '{field}: "{name}" è scelta anche in {other}.'),
    "rows": ("Principal coordinates read up to {limit} rows; this worksheet has {count}.",
             "Le coordinate principali leggono fino a {limit} righe; questo foglio ne ha {count}."),
    "few_rows": ("{field}: {n} complete rows; at least {low} are needed.",
                 "{field}: {n} righe complete; ne servono almeno {low}."),
    "test_group": ("{field}: choose the group column, or untick {test} to run the ordination only.",
                   "{field}: scegli la colonna del gruppo, oppure togli {test} per eseguire solo l’ordinamento."),
    "levels": ("{field}: the complete rows have {count} level; {test} needs at least 2.",
               "{field}: le righe complete hanno {count} livello; {test} ne richiede almeno 2."),
    "single": ("{field}: group {levels} has a single complete row; {test} needs at least two complete rows in every "
               "group. Untick it to run the ordination only, or correct the group.",
               "{field}: il gruppo {levels} ha una sola riga completa; {test} richiede almeno due righe complete per "
               "gruppo. Toglilo per eseguire solo l’ordinamento, oppure correggi il gruppo."),
    "constant_z": ('{field}: column "{name}" is constant on the rows used, so it has no standardized value. Choose '
                   'the Euclidean distance on the original values or leave the column out.',
                   '{field}: la colonna "{name}" è costante sulle righe usate e non ha valore standardizzato. Scegli '
                   'la distanza euclidea sui valori originali o togli la colonna.'),
    "negative": ("{field}: Bray–Curtis needs values that are not negative. Negative values in {count} of the rows "
                 "used (row (identifier): columns): {rows}. Correct them or choose a Euclidean distance.",
                 "{field}: Bray–Curtis richiede valori non negativi. Valori negativi in {count} delle righe usate "
                 "(riga (identificativo): colonne): {rows}. Correggili o scegli una distanza euclidea."),
    "zero_rows": ("{field}: Bray–Curtis has no dissimilarity between two rows whose values are all 0. Rows with every "
                  "value 0 ({count}): {rows}. Correct them or leave all but one out.",
                  "{field}: Bray–Curtis non ha dissimilarità fra due righe con tutti i valori a 0. Righe con tutti i "
                  "valori a 0 ({count}): {rows}. Correggile o omettile tranne una."),
    "bray_rows": ("{field}: Bray–Curtis keeps N × N matrices: at most {limit} complete rows; these data have {n}. Use "
                  "the Euclidean distance or fewer rows: nothing is subsampled automatically.",
                  "{field}: Bray–Curtis tiene matrici N × N: al massimo {limit} righe complete; questi dati ne hanno "
                  "{n}. Usa la distanza euclidea o meno righe: niente viene sottocampionato in automatico."),
    "cells": ("{field}: {cells} values (rows · variables); the limit is {limit}.",
              "{field}: {cells} valori (righe · variabili); il limite è {limit}."),
    "work": ("{field}: {work} shuffled distances with {n} rows; the limit is {limit}. Choose at most {most} "
             "permutations.",
             "{field}: {work} distanze permutate con {n} righe; il limite è {limit}. Scegli al massimo {most} "
             "permutazioni."),
}

SHEETS = {
    "Summary": ("Summary", "Riepilogo"),
    "Eigenvalues and inertia": ("Eigenvalues and inertia", "Autovalori e inerzia"),
    "Coordinates": ("Coordinates", "Coordinate per osservazione"),
    "Distances to centroids": ("Distances to centroids", "Distanze dai centroidi"),
    "Dispersion by group": ("Dispersion by group", "Dispersione per gruppo"),
    "PERMDISP table": ("PERMDISP table", "Tabella PERMDISP"),
    "Omitted rows": ("Omitted rows", "Righe omesse"),
    "Settings": ("Settings", "Impostazioni"),
}

HEADERS = {
    "Distance": ("Distance", "Distanza"), "N": ("N", "N"), "Omitted rows": ("Omitted rows", "Righe omesse"),
    "Variables": ("Variables", "Variabili"), "Positive axes": ("Positive axes", "Assi positivi"),
    "Total inertia": ("Total inertia", "Inerzia totale"),
    "Minimum eigenvalue (original)": ("Minimum eigenvalue (original)", "Autovalore minimo (originale)"),
    "Lingoes constant": ("Lingoes constant", "Costante di Lingoes"), "Group": ("Group", "Gruppo"),
    "Groups": ("Groups", "Gruppi"), "Dispersion test": ("Dispersion test", "Test della dispersione"),
    "F": ("F", "F"), "p": ("p", "p"), "Permutations": ("Permutations", "Permutazioni"),
    "Extreme permutations": ("Extreme permutations", "Permutazioni estreme"), "Seed": ("Seed", "Seme"),
    "Status": ("Status", "Stato"), "Axis": ("Axis", "Asse"), "Eigenvalue": ("Eigenvalue", "Autovalore"),
    "Inertia (%)": ("Inertia (%)", "Inerzia (%)"),
    "Cumulative inertia (%)": ("Cumulative inertia (%)", "Inerzia cumulata (%)"),
    "Source row": ("Source row", "Riga di origine"), "Row identifier": ("Row identifier", "Identificativo"),
    "Distance to centroid": ("Distance to centroid", "Distanza dal centroide"),
    "Mean distance": ("Mean distance", "Distanza media"), "SD of distances": ("SD of distances", "DS delle distanze"),
    "Source": ("Source", "Fonte"), "Df": ("Df", "Gdl"), "Sum of squares": ("Sum of squares", "Somma dei quadrati"),
    "Mean square": ("Mean square", "Media dei quadrati"), "Reason": ("Reason", "Motivo"),
    "Setting": ("Setting", "Impostazione"), "Value": ("Value", "Valore"),
}

# Names and fixed sentences of the settings sheet (the engine writes the English, the result view shows Italian).
SETTINGS = {
    "Variables": "Variabili", "Group": "Gruppo", "Row identifier column": "Colonna dell’identificativo",
    "None (source rows)": "Nessuna (righe di origine)", "None": "Nessuno", "Cases used": "Casi usati",
    "Rows with a finite number in every variable (and a level of the group when it is assigned). A blank, excluded, "
    "non-numeric or non-finite value leaves the whole row out; it is listed in the omitted rows with its reason. The "
    "identifier is a label only.":
        "Righe con un numero finito in ogni variabile (e un livello del gruppo quando è assegnato). Un valore vuoto, "
        "escluso, non numerico o non finito omette l’intera riga, che viene elencata fra le righe omesse con il "
        "motivo. L’identificativo è solo un’etichetta.",
    "N": "N", "Omitted rows": "Righe omesse", "Distance": "Distanza",
    "Euclidean": "Euclidea", "Euclidean (standardized)": "Euclidea (standardizzata)",
    "Bray–Curtis (Lingoes correction)": "Bray–Curtis (correzione di Lingoes)",
    "Standardization": "Standardizzazione",
    "(value − mean) / SD of each variable, mean and SD (divisor N − 1) on the rows used":
        "(valore − media) / DS di ogni variabile, media e DS (divisore N − 1) sulle righe usate",
    "Definition": "Definizione",
    "d_ij = √Σ_k (x_ik − x_jk)²": "d_ij = √Σ_k (x_ik − x_jk)²",
    "d_ij = Σ_k |x_ik − x_jk| / Σ_k (x_ik + x_jk), original values not negative":
        "d_ij = Σ_k |x_ik − x_jk| / Σ_k (x_ik + x_jk), valori originali non negativi",
    "Ordination": "Ordinamento",
    "B = −½ J D² J, J = I − 11ᵀ/N; coordinate of row i on axis j = v_ij √λ_j for every positive eigenvalue λ_j; share "
    "of inertia = λ_j / Σ positive λ":
        "B = −½ J D² J, J = I − 11ᵀ/N; coordinata della riga i sull’asse j = v_ij √λ_j per ogni autovalore positivo "
        "λ_j; quota di inerzia = λ_j / Σ λ positivi",
    "Calculation": "Calcolo",
    "Euclidean: thin SVD of the centred values (eigenvalues s², coordinates U·S), no N × N matrix":
        "Euclidea: SVD sottile dei valori centrati (autovalori s², coordinate U·S), senza matrice N × N",
    "Bray–Curtis: the N × N matrix of dissimilarities and a symmetric eigendecomposition":
        "Bray–Curtis: la matrice N × N delle dissimilarità e un’autodecomposizione simmetrica",
    "Axes kept": "Assi tenuti",
    "eigenvalues above 1e-10 · the largest one": "autovalori sopra 1e-10 · il più grande",
    "Axis signs": "Segni degli assi",
    "the entry of largest absolute value of each axis is positive":
        "l’elemento di valore assoluto massimo di ogni asse è positivo",
    "Lingoes correction": "Correzione di Lingoes",
    "When the smallest eigenvalue λ_min is below −10⁻¹⁰ · max |λ|: c = −λ_min, every distance off the diagonal becomes "
    "√(d² + 2c) and B is decomposed again":
        "Quando l’autovalore minimo λ_min è sotto −10⁻¹⁰ · max |λ|: c = −λ_min, ogni distanza fuori diagonale diventa "
        "√(d² + 2c) e B viene decomposta di nuovo",
    "Minimum eigenvalue (original)": "Autovalore minimo (originale)", "Lingoes constant": "Costante di Lingoes",
    "Positive axes": "Assi positivi", "Coordinates sheet": "Foglio delle coordinate",
    "the first 100 axes; the eigenvalues sheet and the distances to the centroids use every positive axis":
        "i primi 100 assi; il foglio degli autovalori e le distanze dai centroidi usano tutti gli assi positivi",
    "Dispersion test": "Test della dispersione",
    "PERMDISP: distance of every row from the centroid of its group in the space of every positive axis; one-way "
    "ANOVA of the distances":
        "PERMDISP: distanza di ogni riga dal centroide del suo gruppo nello spazio di tutti gli assi positivi; ANOVA a "
        "una via delle distanze",
    "Group center": "Centro del gruppo", "Centroid": "Centroide",
    "Small-sample correction": "Correzione per la numerosità",
    "distances × √(n_group / (n_group − 1))": "distanze × √(n_gruppo / (n_gruppo − 1))",
    "No": "No", "Yes": "Sì", "Not requested": "Non richiesto",
    "Permutations": "Permutazioni", "Seed": "Seme", "Random generator": "Generatore casuale",
    "numpy Generator(PCG64(seed)); each permutation draws random(N) keys and orders the residuals by their keys":
        "numpy Generator(PCG64(seed)); ogni permutazione estrae random(N) chiavi e ordina i residui secondo le chiavi",
    "Permutation of residuals": "Permutazione dei residui",
    "the residuals of distance ~ group are shuffled, the same groups are fitted again and F is computed; the observed "
    "centroids stay fixed":
        "i residui di distanza ~ gruppo sono rimescolati, gli stessi gruppi vengono adattati di nuovo e si calcola F; "
        "i centroidi osservati restano fissi",
    "Tail rule": "Regola della coda",
    "F* ≥ observed F − √ε (ε of float64), the observed F is counted once":
        "F* ≥ F osservata − √ε (ε di float64), la F osservata è contata una volta",
    "p calculation": "Calcolo di p", "p = (extreme + 1) / (B + 1)": "p = (estreme + 1) / (B + 1)",
    "Not included": "Non incluso",
    "Designs with blocks, pairwise comparisons, the spatial median and supplementary rows":
        "Disegni con blocchi, confronti a coppie, mediana spaziale e righe supplementari",
    "Limits": "Limiti", "Reference": "Riferimento",
}

LIMITS = ("Bray–Curtis at most {bray_rows} complete rows (N × N matrices, refused before they are allocated); "
          "permutations · N ≤ {work}; permutations from {low} to {high}. A larger calculation is refused, never "
          "subsampled.",
          "Bray–Curtis al massimo {bray_rows} righe complete (matrici N × N, rifiutate prima di allocarle); "
          "permutazioni · N ≤ {work}; permutazioni da {low} a {high}. Un calcolo più grande viene rifiutato, mai "
          "sottocampionato.")

PREFIX = "pcoa."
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
