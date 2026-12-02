"""English and Italian text of Krippendorff's alpha: captions, choices, notes, result words and every engine message.

A leaf module (it imports nothing from Trama), so the engine takes its messages from here and ``i18n`` merges the
catalogs without a cycle. The engine raises the English text; ``translate_message`` with the prefix
``kripp.error.`` shows it in the active language. ``{field}`` and ``{other}`` are canonical field names (the dialog
shows their captions); every other placeholder is a worksheet value or a number copied literally. Recipes, sheets
and columns stay English.
"""

INTERFACE = {
    "method": ("Krippendorff's alpha", "Affidabilità tra valutatori (alfa di Krippendorff)"),
    "tab.data": ("Ratings", "Giudizi"),
    "tab.interval": ("Interval and graph", "Intervallo e grafico"),
    "field.subject": ("Subject (optional)", "Soggetto (facoltativo)"),
    "field.raters": ("Rater columns", "Colonne dei valutatori"),
    "field.metric": ("Metric", "Metrica"),
    "field.period": ("Period (U)", "Periodo (U)"),
    "field.order": ("Category order", "Ordine delle categorie"),
    "field.interval": ("Confidence interval", "Intervallo di confidenza"),
    "field.level": ("Confidence level (%)", "Livello di confidenza (%)"),
    "field.resamples": ("Resamples", "Repliche"),
    "field.seed": ("Seed", "Seme"),
    "field.show_graph": ("Show graph", "Mostra grafico"),
    "choice.nominal": ("Nominal", "Nominale"),
    "choice.ordinal": ("Ordinal", "Ordinale"),
    "choice.interval": ("Interval", "Intervallo"),
    "choice.ratio": ("Ratio", "Rapporto"),
    "choice.circular": ("Circular", "Circolare"),
    "choice.none": ("None", "Nessuno"),
    "choice.bootstrap": ("Bootstrap percentile", "Bootstrap percentile"),
    "name.metric": ("Metric", "Metrica"),
    "note.data": (
        "One row per subject (unit), one column per rater; tick two or more rater columns. A subject needs at "
        "least two ratings to count: the others are listed with their worksheet row. Blank and excluded cells are "
        "missing ratings, never the category 0. Text, numbers and logical values are kept as written (the text 01 "
        "and the number 1 are different categories).",
        "Una riga per soggetto (unità), una colonna per valutatore; spunta due o più colonne di valutatori. Un "
        "soggetto conta se ha almeno due giudizi: gli altri vengono elencati con la loro riga del foglio. Le celle "
        "vuote ed escluse sono giudizi mancanti, mai la categoria 0. Testo, numeri e valori logici restano come "
        "sono scritti (il testo 01 e il numero 1 sono categorie diverse)."),
    "note.metric.Nominal": (
        "Nominal: every disagreement weighs the same.",
        "Nominale: ogni disaccordo pesa allo stesso modo."),
    "note.metric.Ordinal": (
        "Ordinal: the distance between two categories grows with the share of ratings that lie between them "
        "(Krippendorff). Only the order counts: reversing the whole order gives the same alpha.",
        "Ordinale: la distanza fra due categorie cresce con la quota di giudizi che stanno fra loro "
        "(Krippendorff). Conta solo l’ordine: invertire l’intero ordine dà la stessa alfa."),
    "note.metric.Interval": (
        "Interval: squared difference of the values; every category must be a finite number.",
        "Intervallo: quadrato della differenza dei valori; ogni categoria deve essere un numero finito."),
    "note.metric.Ratio": (
        "Ratio: squared difference divided by the squared sum, ((c − k)/(c + k))²; two zeros have distance 0. Every "
        "category must be a finite number of zero or more. Changing the unit (×100, grams to milligrams) leaves "
        "alpha unchanged.",
        "Rapporto: quadrato della differenza diviso il quadrato della somma, ((c − k)/(c + k))²; due zeri hanno "
        "distanza 0. Ogni categoria deve essere un numero finito maggiore o uguale a zero. Cambiare unità (×100, "
        "da grammi a milligrammi) non cambia l’alfa."),
    "note.metric.Circular": (
        "Circular: sin²(π d/U), with d the difference reduced modulo the period U. Use 360 for degrees, 24 for "
        "hours of the day, 2π for radians. Negative values and several turns are allowed: 359 and 1 are close.",
        "Circolare: sin²(π d/U), con d la differenza ridotta modulo il periodo U. Usa 360 per i gradi, 24 per le "
        "ore del giorno, 2π per i radianti. Sono ammessi valori negativi e più giri: 359 e 1 sono vicini."),
    "note.interval": (
        "The bootstrap resamples whole subjects with replacement, with the given seed: the same recipe gives the "
        "same interval. Each resample recomputes the expected disagreement and, for the ordinal metric, the "
        "distances. A resample with a single value has no alpha and is counted apart.",
        "Il bootstrap ricampiona soggetti interi con reinserimento, con il seme indicato: la stessa ricetta dà lo "
        "stesso intervallo. Ogni replica ricalcola il disaccordo atteso e, per la metrica ordinale, le distanze. "
        "Una replica con un solo valore non ha alfa e viene contata a parte."),
    "order.up": ("Up", "Su"),
    "order.down": ("Down", "Giù"),
    "order.reverse": ("Reverse", "Inverti"),
    "order.automatic": ("Automatic", "Automatico"),
    "order.state.automatic": (
        "Automatic order: numbers ascending, then False and True, then text ignoring case.",
        "Ordine automatico: numeri crescenti, poi False e True, poi testo senza distinguere maiuscole."),
    "order.state.manual": ("Order set by hand: it is saved with the analysis.",
                           "Ordine impostato a mano: viene salvato con l’analisi."),
    "order.keys": ("Alt+Up and Alt+Down move the selected category.",
                   "Alt+Su e Alt+Giù spostano la categoria selezionata."),
    "order.new": ("Added at the end, check their place: {levels}",
                  "Aggiunte in fondo, controlla la posizione: {levels}"),
    "order.stale": ("No longer in the data (no effect on alpha): {levels}",
                    "Non più presenti nei dati (nessun effetto sull’alfa): {levels}"),
    "order.problem": ("Categories not available: {reason}", "Categorie non disponibili: {reason}"),
    "hint.same": ('"{first}" and "{second}" hold the same value in every row: check that one column was not '
                  'ticked twice under two names.',
                  '"{first}" e "{second}" hanno lo stesso valore in ogni riga: controlla di non aver spuntato due '
                  'volte la stessa colonna con nomi diversi.'),
    "word.ok": ("OK", "OK"),
    "word.undefined": ("Not estimable: a single value among the pairable ratings (expected disagreement = 0)",
                       "Non stimabile: un solo valore fra i giudizi abbinabili (disaccordo atteso = 0)"),
    "word.undefined_period": (
        "Not estimable: every pairable rating is the same angle modulo the period (expected disagreement = 0)",
        "Non stimabile: tutti i giudizi abbinabili sono lo stesso angolo modulo il periodo (disaccordo atteso = 0)"),
    "word.too_few": ("No interval: fewer than 2 valid resamples",
                     "Nessun intervallo: meno di 2 repliche valide"),
    "word.no_valid": ("No interval: every resample has a single value",
                      "Nessun intervallo: ogni replica ha un solo valore"),
    "word.none": ("No ratings", "Nessun giudizio"),
    "word.one": ("One rating only", "Un solo giudizio"),
    "graph.title": ("Krippendorff's alpha ({metric}) = {alpha} · {units} subjects",
                    "Alfa di Krippendorff ({metric}) = {alpha} · {units} soggetti"),
    "graph.undefined": ("Krippendorff's alpha ({metric}) not estimable · {units} subjects",
                        "Alfa di Krippendorff ({metric}) non stimabile · {units} soggetti"),
    "graph.circular": ("{metric}, U = {period}", "{metric}, U = {period}"),
    "graph.first": ("Value", "Valore"),
    "graph.second": ("Paired value", "Valore abbinato"),
    "graph.scale": ("Observed coincidences", "Coincidenze osservate"),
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
    "raters_few": ("Krippendorff's alpha needs at least 2 rater columns; {count} chosen.",
                   "L’alfa di Krippendorff richiede almeno 2 colonne di valutatori; scelte: {count}."),
    "raters_many": ("{field}: choose at most {limit} columns; {count} chosen.",
                    "{field}: scegli al massimo {limit} colonne; scelte: {count}."),
    "rows": ("Krippendorff's alpha reads up to {limit} rows; this worksheet has {count}.",
             "L’alfa di Krippendorff legge fino a {limit} righe; questo foglio ne ha {count}."),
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
    "interval_numeric": ('The Interval metric needs finite numbers: the category "{text}" is not a number. Choose '
                         'Nominal or Ordinal, or correct the worksheet.',
                         'La metrica Intervallo richiede numeri finiti: la categoria "{text}" non è un numero. Scegli '
                         'Nominale o Ordinale, oppure correggi il foglio.'),
    "ratio_numeric": ("The Ratio metric needs finite numbers of zero or more; categories that are not numbers among "
                      "the pairable ratings ({count}): {values}. Choose Nominal or Ordinal, or correct the worksheet.",
                      "La metrica Rapporto richiede numeri finiti maggiori o uguali a zero; categorie che non sono "
                      "numeri fra i giudizi abbinabili ({count}): {values}. Scegli Nominale o Ordinale, oppure "
                      "correggi il foglio."),
    "ratio_negative": ('The Ratio metric needs values of zero or more; negative values among the pairable ratings '
                       '({count}): {values}. The first is in source row {row}, column "{column}". Choose Interval, '
                       'or correct the worksheet.',
                       'La metrica Rapporto richiede valori maggiori o uguali a zero; valori negativi fra i giudizi '
                       'abbinabili ({count}): {values}. Il primo è nella riga di origine {row}, colonna "{column}". '
                       'Scegli Intervallo, oppure correggi il foglio.'),
    "circular_numeric": ("The Circular metric needs finite numbers; categories that are not numbers among the "
                         "pairable ratings ({count}): {values}. Choose Nominal or Ordinal, or correct the worksheet.",
                         "La metrica Circolare richiede numeri finiti; categorie che non sono numeri fra i giudizi "
                         "abbinabili ({count}): {values}. Scegli Nominale o Ordinale, oppure correggi il foglio."),
    "period": ("{field} must be a finite number greater than 0, or a multiple of π: 360 for degrees, 24 for hours, "
               "2π for radians.",
               "{field} deve essere un numero finito maggiore di 0, oppure un multiplo di π: 360 per i gradi, 24 per "
               "le ore, 2π per i radianti."),
    "units_few": ("Krippendorff's alpha needs at least one subject with two or more ratings; found none.",
                  "L’alfa di Krippendorff richiede almeno un soggetto con due o più giudizi; non ce ne sono."),
    "units_many": ("Krippendorff's alpha reads up to {limit} subjects with two or more ratings; found {count}.",
                   "L’alfa di Krippendorff legge fino a {limit} soggetti con due o più giudizi; trovati {count}."),
    "levels_many": ("Krippendorff's alpha supports up to {limit} categories; the ratings have {count}.",
                    "L’alfa di Krippendorff ammette al massimo {limit} categorie; i giudizi ne hanno {count}."),
    "order_list": ("{field} must be a list of category labels.",
                   "{field} deve essere un elenco di etichette di categorie."),
    "order_item": ("{field}: item {position} is not a category label.",
                   "{field}: l’elemento {position} non è un’etichetta di categoria."),
    "order_repeat": ('{field}: "{name}" is listed twice.', '{field}: "{name}" è elencata due volte.'),
    "order_missing": ("{field}: place every category; missing {names}.",
                      "{field}: posiziona ogni categoria; mancano {names}."),
}

SHEETS = {
    "Krippendorff's alpha": ("Krippendorff's alpha", "Alfa di Krippendorff"),
    "Krippendorff's alpha coincidences": ("Krippendorff's alpha coincidences",
                                          "Alfa di Krippendorff: coincidenze osservate"),
    "Krippendorff's alpha expected coincidences": ("Krippendorff's alpha expected coincidences",
                                                   "Alfa di Krippendorff: coincidenze attese"),
    "Krippendorff's alpha distances": ("Krippendorff's alpha distances", "Alfa di Krippendorff: distanze"),
    "Krippendorff's alpha subjects": ("Krippendorff's alpha subjects", "Alfa di Krippendorff: soggetti"),
    "Krippendorff's alpha omitted rows": ("Krippendorff's alpha omitted rows", "Alfa di Krippendorff: righe omesse"),
    "Krippendorff's alpha settings": ("Krippendorff's alpha settings", "Alfa di Krippendorff: impostazioni"),
}

HEADERS = {
    "Metric": ("Metric", "Metrica"), "Period": ("Period", "Periodo"), "Subjects": ("Subjects", "Soggetti"),
    "Pairable ratings": ("Pairable ratings", "Giudizi abbinabili"),
    "Rows without ratings": ("Rows without ratings", "Righe senza giudizi"),
    "Rows with one rating": ("Rows with one rating", "Righe con un giudizio"),
    "Categories": ("Categories", "Categorie"),
    "Observed disagreement": ("Observed disagreement", "Disaccordo osservato"),
    "Expected disagreement": ("Expected disagreement", "Disaccordo atteso"),
    "Alpha": ("Alpha", "Alfa"), "CI lower": ("CI lower", "IC inferiore"), "CI upper": ("CI upper", "IC superiore"),
    "Valid resamples": ("Valid resamples", "Repliche valide"),
    "Non-estimable resamples": ("Non-estimable resamples", "Repliche non stimabili"),
    "Status": ("Status", "Stato"), "Category": ("Category", "Categoria"), "Total": ("Total", "Totale"),
    "Source row": ("Source row", "Riga di origine"), "Subject": ("Subject", "Soggetto"),
    "Ratings": ("Ratings", "Giudizi"), "Reason": ("Reason", "Motivo"),
    "Setting": ("Setting", "Impostazione"), "Value": ("Value", "Valore"),
}

# Names and fixed sentences of the settings sheet (the engine writes the English, the result view shows Italian).
SETTINGS = {
    "Subject column": "Colonna del soggetto", "None (source rows)": "Nessuna (righe di origine)",
    "Metric": "Metrica", "Nominal": "Nominale", "Ordinal": "Ordinale", "Interval": "Intervallo",
    "Ratio": "Rapporto", "Circular": "Circolare", "Period (U)": "Periodo (U)",
    "Category order": "Ordine delle categorie",
    "Automatic: numbers ascending, then False and True, then text ignoring case":
        "Automatico: numeri crescenti, poi False e True, poi testo senza distinguere maiuscole",
    "Set by hand": "Impostato a mano",
    "Subjects": "Soggetti", "Pairable ratings (n)": "Giudizi abbinabili (n)",
    "Rows without ratings": "Righe senza giudizi", "Rows with one rating": "Righe con un giudizio",
    "Subjects used": "Soggetti usati",
    "Every subject with at least two ratings, also when other ratings are missing. Rows with zero or one rating "
    "are left out before the marginal frequencies are counted and listed in the omitted rows.":
        "Ogni soggetto con almeno due giudizi, anche se mancano altri giudizi. Le righe con zero o un giudizio sono "
        "omesse prima di contare le frequenze marginali ed elencate fra le righe omesse.",
    "Category labels": "Etichette delle categorie",
    "Text is kept as written. A whole number is written without decimals (1), any other finite number in its "
    "shortest exact form (2.5, 1e+20), a logical value as True or False. Text and numbers are different categories; "
    "two categories with the same label are refused. Blank and excluded cells are missing ratings.":
        "Il testo resta com’è scritto. Un numero intero si scrive senza decimali (1), ogni altro numero finito nella "
        "forma esatta più breve (2.5, 1e+20), un valore logico come True o False. Testo e numeri sono categorie "
        "diverse; due categorie con la stessa etichetta vengono rifiutate. Le celle vuote ed escluse sono giudizi "
        "mancanti.",
    "Coincidences": "Coincidenze",
    "o(c,k) = Σᵤ (number of ordered pairs of ratings c, k in subject u) / (mᵤ − 1); the row totals are the "
    "pairable ratings per category and the grand total is n":
        "o(c,k) = Σᵤ (numero di coppie ordinate di giudizi c, k nel soggetto u) / (mᵤ − 1); i totali di riga sono "
        "i giudizi abbinabili per categoria e il totale generale è n",
    "Expected coincidences": "Coincidenze attese",
    "e(c,k) = n(c) · (n(k) − [c = k]) / (n − 1)": "e(c,k) = n(c) · (n(k) − [c = k]) / (n − 1)",
    "Distance": "Distanza",
    "Nominal: 1 for different categories, 0 for the same": "Nominale: 1 per categorie diverse, 0 per la stessa",
    "Ordinal: (Σ n(g) for g from c to k − (n(c) + n(k)) / 2)², from the marginal frequencies (Krippendorff)":
        "Ordinale: (Σ n(g) per g da c a k − (n(c) + n(k)) / 2)², dalle frequenze marginali (Krippendorff)",
    "Interval: (c − k)²": "Intervallo: (c − k)²",
    "Ratio: ((c − k) / (c + k))², 0 between two zeros; finite values of zero or more, computed exactly (a positive "
    "change of unit leaves alpha unchanged)":
        "Rapporto: ((c − k) / (c + k))², 0 fra due zeri; valori finiti maggiori o uguali a zero, calcolo esatto (un "
        "cambio positivo di unità non cambia l’alfa)",
    "Circular: sin²(π d / U), with d = (c − k) reduced modulo the period U; negative angles and whole turns are "
    "allowed and a value is next to the one a period away":
        "Circolare: sin²(π d / U), con d = (c − k) ridotta modulo il periodo U; sono ammessi angoli negativi e giri "
        "interi e un valore coincide con quello distante un periodo",
    "Circular distances": "Distanze circolari",
    "Each sin² is computed once in double precision from the exact difference reduced modulo U; the sums are exact.":
        "Ogni sin² è calcolato una volta in doppia precisione dalla differenza esatta ridotta modulo U; le somme "
        "sono esatte.",
    "Alpha": "Alfa",
    "1 − Do / De, with Do = Σ o(c,k) δ²(c,k) / n and De = Σ e(c,k) δ²(c,k) / n, from exact sums with one rounding; "
    "not estimable when De = 0":
        "1 − Do / De, con Do = Σ o(c,k) δ²(c,k) / n e De = Σ e(c,k) δ²(c,k) / n, da somme esatte con un solo "
        "arrotondamento; non stimabile quando De = 0",
    "Confidence interval": "Intervallo di confidenza", "None": "Nessuno",
    "Bootstrap percentile": "Bootstrap percentile", "Confidence level (%)": "Livello di confidenza (%)",
    "Resamples": "Repliche", "Seed": "Seme", "Bootstrap method": "Metodo bootstrap",
    "Whole subjects with replacement: one multinomial draw of the subjects over their distinct rating patterns (in "
    "order of first appearance) per resample, from Generator(PCG64(seed)). Each resample recomputes the marginal "
    "frequencies, the expected disagreement and, for the ordinal metric, the distances. Resamples with a single "
    "value are non-estimable and left out. Two-sided percentile interval with linear interpolation between order "
    "statistics; at least 2 valid resamples.":
        "Soggetti interi con reinserimento: per ogni replica un’estrazione multinomiale dei soggetti sui loro "
        "schemi di giudizi distinti (in ordine di prima comparsa), da Generator(PCG64(seed)). Ogni replica ricalcola "
        "le frequenze marginali, il disaccordo atteso e, per la metrica ordinale, le distanze. Le repliche con un "
        "solo valore sono non stimabili e vengono escluse. Intervallo percentile bilaterale con interpolazione "
        "lineare fra statistiche d’ordine; almeno 2 repliche valide.",
    "Valid resamples": "Repliche valide", "Non-estimable resamples": "Repliche non stimabili",
    "Not included": "Non incluso",
    "Ratio and circular metrics, Krippendorff's bootstrap of pairable values, p values against a minimum alpha.":
        "Metriche di rapporto e circolare, bootstrap dei valori abbinabili di Krippendorff, valori p rispetto a "
        "un’alfa minima.",  # results saved before the ratio and circular metrics
    "Krippendorff's bootstrap of pairable values, p values against a minimum alpha.":
        "Bootstrap dei valori abbinabili di Krippendorff, valori p rispetto a un’alfa minima.",
    "Reference": "Riferimento",
    "Krippendorff K. Computing Krippendorff's Alpha-Reliability (2011)":
        "Krippendorff K. Computing Krippendorff's Alpha-Reliability (2011)",
}
NUMBERED_SETTINGS = {"Rater column": "Colonna del valutatore", "Category": "Categoria"}

PREFIX = "kripp."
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
