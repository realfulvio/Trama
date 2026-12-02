"""English and Italian text of Fleiss' kappa: captions, choices, notes, result words and every engine message.

A leaf module (it imports nothing from Trama), so the engine takes its messages from here and ``i18n`` merges the
catalogs without a cycle. The engine raises the English text; ``translate_message`` with the prefix
``fleiss.error.`` shows it in the active language. ``{field}`` and ``{other}`` are canonical field names (the dialog
shows their captions); every other placeholder is a worksheet value or a number copied literally. Recipes, sheets
and columns stay English.
"""

INTERFACE = {
    "method": ("Fleiss' kappa", "Concordanza tra più valutatori (kappa di Fleiss)"),
    "tab.data": ("Ratings", "Giudizi"),
    "tab.interval": ("Interval and graph", "Intervallo e grafico"),
    "field.input": ("Input format", "Formato dei dati"),
    "field.subject": ("Subject (optional)", "Soggetto (facoltativo)"),
    "field.raters": ("Rater columns", "Colonne dei valutatori"),
    "field.categories": ("Category count columns", "Colonne dei conteggi per categoria"),
    "field.interval": ("Confidence interval", "Intervallo di confidenza"),
    "field.level": ("Confidence level (%)", "Livello di confidenza (%)"),
    "field.resamples": ("Resamples", "Repliche"),
    "field.seed": ("Seed", "Seme"),
    "field.per_category": ("Per-category kappa", "Kappa per categoria"),
    "field.show_graph": ("Show graph", "Mostra grafico"),
    "field.graph_kind": ("Graph", "Grafico"),
    "choice.raters": ("One column per rater", "Una colonna per valutatore"),
    "choice.counts": ("Counts per category", "Conteggi per categoria"),
    "choice.none": ("None", "Nessuno"),
    "choice.bootstrap": ("Bootstrap percentile", "Bootstrap percentile"),
    "choice.graph_categories": ("Per-category kappa", "Kappa per categoria"),
    "choice.graph_subjects": ("Subject agreement", "Concordanza per soggetto"),
    # The recipe names of the fields, for generic captions and messages.
    "name.raters": ("Rater columns", "Colonne dei valutatori"),
    "name.categories": ("Category count columns", "Colonne dei conteggi per categoria"),
    "note.raters": (
        "One row per subject. Tick three or more rater columns: each cell is the category given by that rater "
        "(text, a number or a logical value; the text 01 and the number 1 are different categories). A subject "
        "with a blank or excluded rating is left out and listed with its worksheet row. The order of the raters "
        "does not change kappa.",
        "Una riga per soggetto. Spunta tre o più colonne di valutatori: ogni cella è la categoria data da quel "
        "valutatore (testo, numero o valore logico; il testo 01 e il numero 1 sono categorie diverse). Un "
        "soggetto con un giudizio vuoto o escluso viene omesso ed elencato con la sua riga del foglio. L’ordine "
        "dei valutatori non cambia il kappa."),
    "note.counts": (
        "One row per subject. Tick one column per category: each cell counts the raters who chose that category. "
        "Counts are whole numbers from 0 up and every subject must have the same total of at least 3 ratings. A "
        "blank or excluded count is never read as zero: that subject is left out and listed. The column names are "
        "the category labels, in the order of the list.",
        "Una riga per soggetto. Spunta una colonna per categoria: ogni cella conta i valutatori che hanno scelto "
        "quella categoria. I conteggi sono interi da 0 in su e ogni soggetto deve avere lo stesso totale di "
        "almeno 3 giudizi. Un conteggio vuoto o escluso non vale mai zero: il soggetto viene omesso ed elencato. "
        "I nomi delle colonne sono le etichette delle categorie, nell’ordine dell’elenco."),
    "note.interval": (
        "The bootstrap resamples whole subjects with replacement, with the given seed: the same recipe gives the "
        "same interval. A resample whose ratings all fall in one category has no kappa and is counted apart; the "
        "interval needs at least two valid resamples. Per-category kappa reuses the same resampled subjects without "
        "changing the global interval.",
        "Il bootstrap ricampiona soggetti interi con reinserimento, con il seme indicato: la stessa ricetta dà lo "
        "stesso intervallo. Una replica in cui tutti i giudizi cadono in una sola categoria non ha kappa e viene "
        "contata a parte; l’intervallo richiede almeno due repliche valide. Il kappa per categoria riusa gli stessi "
        "soggetti ricampionati senza cambiare l’intervallo globale."),
    "hint.same": ('"{first}" and "{second}" hold the same value in every row: check that one column was not '
                  'ticked twice under two names.',
                  '"{first}" e "{second}" hanno lo stesso valore in ogni riga: controlla di non aver spuntato due '
                  'volte la stessa colonna con nomi diversi.'),
    "hint.looks_counts": (
        "The ticked columns hold whole numbers with the same row total: if they count raters per category, "
        "choose Counts per category.",
        "Le colonne spuntate contengono interi con lo stesso totale per riga: se contano i valutatori per "
        "categoria, scegli Conteggi per categoria."),
    "word.ok": ("OK", "OK"),
    "word.undefined": ("Not estimable: every rating is in one category (expected agreement = 1)",
                       "Non stimabile: tutti i giudizi sono in una sola categoria (concordanza attesa = 1)"),
    "word.too_few": ("No interval: fewer than 2 valid resamples",
                     "Nessun intervallo: meno di 2 repliche valide"),
    "word.no_valid": ("No interval: every resample has all its ratings in one category",
                      "Nessun intervallo: in ogni replica tutti i giudizi sono in una sola categoria"),
    "word.cat_empty": ("Not estimable: empty category (no ratings)",
                       "Non stimabile: categoria vuota (nessun giudizio)"),
    "word.cat_unanimous": ("Not estimable: unanimous category (every rating is in this category)",
                           "Non stimabile: categoria unanime (tutti i giudizi sono in questa categoria)"),
    "word.cat_no_valid": ("No interval: no estimable resamples for this category",
                          "Nessun intervallo: nessuna replica stimabile per questa categoria"),
    "word.missing_rating": ("Blank or excluded rating", "Giudizio vuoto o escluso"),
    "word.missing_count": ("Blank or excluded count", "Conteggio vuoto o escluso"),
    "graph.title": ("Fleiss' kappa = {kappa} · {n} subjects", "Kappa di Fleiss = {kappa} · {n} soggetti"),
    "graph.undefined": ("Fleiss' kappa not estimable · {n} subjects",
                        "Kappa di Fleiss non stimabile · {n} soggetti"),
    "graph.subject": ("Subject", "Soggetto"),
    "graph.share": ("Share of agreeing rater pairs", "Quota di coppie di valutatori concordi"),
    "graph.subjects": ("Subjects", "Soggetti"),
    "graph.observed": ("Observed agreement {value}", "Concordanza osservata {value}"),
    "graph.expected": ("Expected agreement {value}", "Concordanza attesa {value}"),
    "graph.cat_title": ("Per-category Fleiss' kappa · {n} subjects",
                        "Kappa di Fleiss per categoria · {n} soggetti"),
    "graph.cat_title_ci": ("Per-category Fleiss' kappa ({level}% bootstrap CI) · {n} subjects",
                           "Kappa di Fleiss per categoria (IC bootstrap {level}%) · {n} soggetti"),
    "graph.kappa_axis": ("Category kappa (κ)", "Kappa di categoria (κ)"),
    "graph.category_axis": ("Category", "Categoria"),
    "graph.zero": ("Reference = 0", "Riferimento = 0"),
    "graph.global": ("Global κ = {value}", "κ globale = {value}"),
    "graph.ci_unestimable": ("CI not estimable", "IC non stimabile"),
    "graph.cat_empty": ("Not estimable (empty)", "Non stimabile (vuota)"),
    "graph.cat_unanimous": ("Not estimable (unanimous)", "Non stimabile (unanime)"),
}

ERRORS = {
    "choice": ("{field}: choose one of the listed options.", "{field}: scegli una delle opzioni elencate."),
    "flag": ("{field} must be on or off.", "{field} deve essere attivo o disattivo."),
    "level": ("{field} must be a number greater than 0 and less than 100.",
              "{field} deve essere un numero maggiore di 0 e minore di 100."),
    "whole": ("{field} must be a whole number from {low} to {high}.",
              "{field} deve essere un numero intero da {low} a {high}."),
    "columns": ("{field}: choose columns from the worksheet.", "{field}: scegli colonne del foglio."),
    "exists": ('Choose an existing column for {field}: "{name}" is not in the worksheet.',
               'Scegli una colonna esistente per {field}: "{name}" non è nel foglio.'),
    "unique": ('Worksheet column names must be unique: "{name}" appears more than once.',
               'I nomi delle colonne del foglio devono essere univoci: "{name}" compare più volte.'),
    "twice": ('{field}: "{name}" is chosen twice.', '{field}: "{name}" è scelta due volte.'),
    "reused": ('{field}: "{name}" is also chosen in {other}.', '{field}: "{name}" è scelta anche in {other}.'),
    "raters_few": ("Fleiss' kappa needs at least 3 rater columns; {count} chosen.",
                   "Il kappa di Fleiss richiede almeno 3 colonne di valutatori; scelte: {count}."),
    "raters_two": ("Fleiss' kappa needs at least 3 rater columns. For two raters use Cohen's kappa.",
                   "Il kappa di Fleiss richiede almeno 3 colonne di valutatori. Per due valutatori usa il kappa "
                   "di Cohen."),
    "raters_many": ("{field}: choose at most {limit} columns; {count} chosen.",
                    "{field}: scegli al massimo {limit} colonne; scelte: {count}."),
    "categories_few": ("{field}: choose at least 2 category columns; {count} chosen.",
                       "{field}: scegli almeno 2 colonne di categorie; scelte: {count}."),
    "rows": ("Fleiss' kappa reads up to {limit} rows; this worksheet has {count}.",
             "Il kappa di Fleiss legge fino a {limit} righe; questo foglio ne ha {count}."),
    "value": ('Source row {row}: the value {value} in column "{column}" is not a finite number.',
              'Riga di origine {row}: il valore {value} nella colonna "{column}" non è un numero finito.'),
    "value_type": ('Source row {row}: the value {value} in column "{column}" must be text, a finite number or a '
                   'logical value.',
                   'Riga di origine {row}: il valore {value} nella colonna "{column}" deve essere testo, un numero '
                   'finito o un valore logico.'),
    "collision_number": ('The text "{text}" and a number are different categories with the same label. Use one '
                         'type in every rater column or change the text.',
                         'Il testo "{text}" e un numero sono categorie diverse con la stessa etichetta. Usa un solo '
                         'tipo in tutte le colonne dei valutatori o cambia il testo.'),
    "collision_logical": ('The text "{text}" and a logical value are different categories with the same label. '
                          'Use one type in every rater column or change the text.',
                          'Il testo "{text}" e un valore logico sono categorie diverse con la stessa etichetta. '
                          'Usa un solo tipo in tutte le colonne dei valutatori o cambia il testo.'),
    "count_text": ('Source row {row}: the count {value} in column "{column}" is not a number.',
                   'Riga di origine {row}: il conteggio {value} nella colonna "{column}" non è un numero.'),
    "count_negative": ('Source row {row}: the count {value} in column "{column}" is negative.',
                       'Riga di origine {row}: il conteggio {value} nella colonna "{column}" è negativo.'),
    "count_fraction": ('Source row {row}: the count {value} in column "{column}" is not a whole number.',
                       'Riga di origine {row}: il conteggio {value} nella colonna "{column}" non è un numero intero.'),
    "count_infinite": ('Source row {row}: the count in column "{column}" is infinite.',
                       'Riga di origine {row}: il conteggio nella colonna "{column}" è infinito.'),
    "totals": ("Every subject needs the same number of ratings: source row {row} has {count}, source row {first} "
               "has {total}.",
               "Ogni soggetto deve avere lo stesso numero di giudizi: la riga di origine {row} ne ha {count}, la riga "
               "di origine {first} ne ha {total}."),
    "total_small": ("Fleiss' kappa needs at least 3 ratings per subject; the subjects have {total}.",
                    "Il kappa di Fleiss richiede almeno 3 giudizi per soggetto; i soggetti ne hanno {total}."),
    "total_large": ("Fleiss' kappa reads up to {limit} ratings per subject; the subjects have {total}.",
                    "Il kappa di Fleiss legge fino a {limit} giudizi per soggetto; i soggetti ne hanno {total}."),
    "subjects_few": ("Fleiss' kappa needs at least {minimum} complete subjects; found {count}.",
                     "Il kappa di Fleiss richiede almeno {minimum} soggetti completi; trovati {count}."),
    "subjects_many": ("Fleiss' kappa reads up to {limit} complete subjects; found {count}.",
                      "Il kappa di Fleiss legge fino a {limit} soggetti completi; trovati {count}."),
    "levels_many": ("Fleiss' kappa supports up to {limit} categories; the complete subjects have {count}.",
                    "Il kappa di Fleiss ammette al massimo {limit} categorie; i soggetti completi ne hanno {count}."),
}

SHEETS = {
    "Fleiss' kappa": ("Fleiss' kappa", "Kappa di Fleiss"),
    "Fleiss' kappa categories": ("Fleiss' kappa categories", "Kappa di Fleiss: categorie"),
    "Fleiss' kappa subjects": ("Fleiss' kappa subjects", "Kappa di Fleiss: soggetti"),
    "Fleiss' kappa discarded subjects": ("Fleiss' kappa discarded subjects", "Kappa di Fleiss: soggetti scartati"),
    "Fleiss' kappa settings": ("Fleiss' kappa settings", "Kappa di Fleiss: impostazioni"),
}

HEADERS = {
    "Subjects": ("Subjects", "Soggetti"), "Discarded subjects": ("Discarded subjects", "Soggetti scartati"),
    "Ratings per subject": ("Ratings per subject", "Giudizi per soggetto"),
    "Categories": ("Categories", "Categorie"), "Observed agreement": ("Observed agreement", "Concordanza osservata"),
    "Expected agreement": ("Expected agreement", "Concordanza attesa"), "Kappa": ("Kappa", "Kappa"),
    "CI lower": ("CI lower", "IC inferiore"), "CI upper": ("CI upper", "IC superiore"),
    "Valid resamples": ("Valid resamples", "Repliche valide"),
    "Non-estimable resamples": ("Non-estimable resamples", "Repliche non stimabili"),
    "Status": ("Status", "Stato"), "Category": ("Category", "Categoria"), "Ratings": ("Ratings", "Giudizi"),
    "Proportion": ("Proportion", "Proporzione"),
    "Pair agreement (q)": ("Pair agreement (q)", "Concordanza coppie (q)"),
    "Source row": ("Source row", "Riga di origine"),
    "Subject": ("Subject", "Soggetto"), "Agreement": ("Agreement", "Concordanza"),
    "Reason": ("Reason", "Motivo"), "Columns": ("Columns", "Colonne"),
    "Setting": ("Setting", "Impostazione"), "Value": ("Value", "Valore"),
}

# Names and fixed sentences of the settings sheet (the engine writes the English, the result view shows Italian).
SETTINGS = {
    "Input format": "Formato dei dati", "Subject column": "Colonna del soggetto",
    "None (source rows)": "Nessuna (righe di origine)", "Category order": "Ordine delle categorie",
    "The order of the category columns": "L’ordine delle colonne delle categorie",
    "Automatic: numbers ascending, then False and True, then text ignoring case":
        "Automatico: numeri crescenti, poi False e True, poi testo senza distinguere maiuscole",
    "Ratings per subject (m)": "Giudizi per soggetto (m)", "Subjects": "Soggetti",
    "Discarded subjects": "Soggetti scartati", "Subjects used": "Soggetti usati",
    "Only complete subjects: a blank or excluded rating or count leaves the whole subject out (never read as zero) "
    "and lists it in the discarded subjects.":
        "Solo soggetti completi: un giudizio o un conteggio vuoto o escluso omette l’intero soggetto (mai letto come "
        "zero) e lo elenca tra i soggetti scartati.",
    "Category labels": "Etichette delle categorie",
    "Text is kept as written. A whole number is written without decimals (1), any other finite number in its "
    "shortest exact form (2.5, 1e+20), a logical value as True or False. Text and numbers are different categories; "
    "two categories with the same label are refused. Labels and their order do not change kappa.":
        "Il testo resta com’è scritto. Un numero intero si scrive senza decimali (1), ogni altro numero finito nella "
        "forma esatta più breve (2.5, 1e+20), un valore logico come True o False. Testo e numeri sono categorie "
        "diverse; due categorie con la stessa etichetta vengono rifiutate. Etichette e ordine non cambiano il kappa.",
    "Subject agreement": "Concordanza del soggetto",
    "Pᵢ = Σⱼ nᵢⱼ(nᵢⱼ − 1) / (m(m − 1)), the share of agreeing pairs of ratings":
        "Pᵢ = Σⱼ nᵢⱼ(nᵢⱼ − 1) / (m(m − 1)), la quota di coppie di giudizi concordi",
    "Observed agreement": "Concordanza osservata", "P̄o = mean of Pᵢ": "P̄o = media dei Pᵢ",
    "Expected agreement": "Concordanza attesa",
    "P̄e = Σⱼ pⱼ², with pⱼ the share of all ratings in category j: the marginal proportions are common to all raters "
    "(Fleiss 1971)":
        "P̄e = Σⱼ pⱼ², con pⱼ la quota di tutti i giudizi nella categoria j: le proporzioni marginali sono comuni a "
        "tutti i valutatori (Fleiss 1971)",
    "Kappa": "Kappa",
    "(P̄o − P̄e) / (1 − P̄e), from exact integer sums with one rounding; not estimable when P̄e = 1":
        "(P̄o − P̄e) / (1 − P̄e), da somme intere esatte con un solo arrotondamento; non stimabile quando P̄e = 1",
    "Confidence interval": "Intervallo di confidenza", "None": "Nessuno",
    "Bootstrap percentile": "Bootstrap percentile", "Confidence level (%)": "Livello di confidenza (%)",
    "Resamples": "Repliche", "Seed": "Seme", "Bootstrap method": "Metodo bootstrap",
    "Whole subjects with replacement: one multinomial draw of N subjects over the distinct count vectors (in order of "
    "first appearance) per resample, from Generator(PCG64(seed)). Resamples with every rating in one category are "
    "non-estimable and left out. Two-sided percentile interval with linear interpolation between order statistics; "
    "at least 2 valid resamples.":
        "Soggetti interi con reinserimento: per ogni replica un’estrazione multinomiale di N soggetti sui vettori di "
        "conteggi distinti (in ordine di prima comparsa), da Generator(PCG64(seed)). Le repliche con tutti i giudizi "
        "in una categoria sono non stimabili e vengono escluse. Intervallo percentile bilaterale con interpolazione "
        "lineare fra statistiche d’ordine; almeno 2 repliche valide.",
    "Valid resamples": "Repliche valide", "Non-estimable resamples": "Repliche non stimabili",
    "Per-category kappa": "Kappa per categoria",
    "On": "Attivo",
    "Off": "Disattivo",
    "Graph": "Grafico",
    "Subject agreement": "Concordanza per soggetto",
    "Per-category pair agreement": "Concordanza coppie per categoria",
    "qⱼ = Σᵢ nᵢⱼ(nᵢⱼ − 1) / (N·m·(m − 1))": "qⱼ = Σᵢ nᵢⱼ(nᵢⱼ − 1) / (N·m·(m − 1))",
    "Per-category formula": "Formula per categoria",
    "κⱼ = (qⱼ − pⱼ²) / (pⱼ(1 − pⱼ)); not estimable when pⱼ = 0 (empty) or pⱼ = 1 (unanimous). "
    "The weighted mean of κⱼ with weights pⱼ(1 − pⱼ) equals global κ.":
        "κⱼ = (qⱼ − pⱼ²) / (pⱼ(1 − pⱼ)); non stimabile quando pⱼ = 0 (vuota) o pⱼ = 1 (unanime). "
        "La media ponderata delle κⱼ con pesi pⱼ(1 − pⱼ) coincide con il κ globale.",
    "Per-category bootstrap": "Bootstrap per categoria",
    "Reuses the exact same resampled subjects as global kappa without changing the global draw sequence; "
    "estimable resamples (0 < pⱼ* < 1) are counted per category with the same ≥ 2 valid resamples rule.":
        "Riusa gli stessi soggetti ricampionati del kappa globale senza cambiare la sequenza globale; "
        "le repliche stimabili (0 < pⱼ* < 1) sono contate per categoria con la stessa regola di almeno 2 repliche valide.",
    "Not included": "Non incluso",
    "Weighted or ordinal agreement, p values and asymptotic standard errors, subjects rated by "
    "different numbers of raters.":
        "Concordanza pesata o ordinale, valori p ed errori standard asintotici, soggetti valutati "
        "da un numero diverso di valutatori.",
    "One column per rater": "Una colonna per valutatore", "Counts per category": "Conteggi per categoria",
}
NUMBERED_SETTINGS = {"Rater column": "Colonna del valutatore", "Category column": "Colonna della categoria",
                     "Category": "Categoria"}

PREFIX = "fleiss."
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
