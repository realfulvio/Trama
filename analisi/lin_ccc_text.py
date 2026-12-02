"""English and Italian text of Lin's concordance correlation coefficient: captions, notes, result words and messages.

A leaf module (it imports nothing from Trama), so the engine takes its messages from here and ``i18n`` merges the
catalogs without a cycle. The engine raises the English text; ``translate_message`` with the prefix ``lin.error.``
shows it in the active language. ``{field}`` and ``{other}`` are canonical field names (the dialog shows their
captions); every other placeholder is a worksheet value or a number copied literally. Recipes, sheets and columns
stay English.
"""

INTERFACE = {
    "method": ("Lin's concordance correlation coefficient", "Coefficiente di concordanza di Lin"),
    "tab.data": ("Methods", "Metodi"),
    "tab.interval": ("Interval and graph", "Intervallo e grafico"),
    "field.x": ("Method X", "Metodo X"),
    "field.y": ("Method Y", "Metodo Y"),
    "field.id": ("Row identifier (optional)", "Identificativo di riga (facoltativo)"),
    "field.interval": ("Confidence interval", "Intervallo di confidenza"),
    "field.level": ("Confidence level (%)", "Livello di confidenza (%)"),
    "field.resamples": ("Resamples", "Repliche"),
    "field.seed": ("Seed", "Seme"),
    "field.show_graph": ("Show graph", "Mostra grafico"),
    "choice.none": ("None", "Nessuno"),
    "choice.fisher": ("Asymptotic (Fisher z)", "Asintotico (z di Fisher)"),
    "choice.bootstrap": ("Bootstrap percentile", "Bootstrap percentile"),
    "note.data": (
        "One row per pair: the same subject or sample measured by method X and by method Y. Choose two different "
        "columns; the mean difference is Y − X, so swapping them changes only its sign. A row with a blank, "
        "excluded, non-numeric or non-finite value in either method is left out and listed with its reason.",
        "Una riga per coppia: lo stesso soggetto o campione misurato con il metodo X e con il metodo Y. Scegli due "
        "colonne diverse; la differenza media è Y − X, quindi scambiarle cambia solo il suo segno. Una riga con un "
        "valore vuoto, escluso, non numerico o non finito in uno dei due metodi viene omessa ed elencata con il "
        "motivo."),
    "note.concordance": (
        "CCC measures agreement with the line Y = X, not only linear association: Pearson r can be 1 while CCC is "
        "lower, when one method is shifted or scaled.",
        "Il CCC misura l’accordo con la retta Y = X, non solo l’associazione lineare: r di Pearson può valere 1 "
        "mentre il CCC è più basso, quando un metodo è spostato o in scala diversa."),
    "note.interval.None": ("No interval: only the estimates.", "Nessun intervallo: solo le stime."),
    "note.interval.Asymptotic (Fisher z)": (
        "Lin's asymptotic interval on the Fisher z scale (Lin 1989, 2000). It needs at least 3 pairs, a Pearson r "
        "different from 0 and |CCC| < 1.",
        "Intervallo asintotico di Lin sulla scala z di Fisher (Lin 1989, 2000). Richiede almeno 3 coppie, r di "
        "Pearson diverso da 0 e |CCC| < 1."),
    "note.interval.Bootstrap percentile": (
        "The bootstrap resamples whole pairs with replacement, with the given seed: the same recipe gives the same "
        "interval. A resample in which D = 0 has no CCC and is counted apart.",
        "Il bootstrap ricampiona coppie intere con reinserimento, con il seme indicato: la stessa ricetta dà lo "
        "stesso intervallo. Una replica in cui D = 0 non ha CCC e viene contata a parte."),
    "hint.identical": (
        '"{x}" and "{y}" hold the same value in every row: a valid comparison, CCC will be 1 if they vary.',
        '"{x}" e "{y}" hanno lo stesso valore in ogni riga: confronto valido, il CCC varrà 1 se variano.'),
    "word.ok": ("OK", "OK"),
    "word.r_undefined": ("CCC estimated; Pearson r not estimable: one method has SD = 0",
                         "CCC stimato; r di Pearson non stimabile: un metodo ha DS = 0"),
    "word.undefined": ("Not estimable: D = 0, every pair has the same value in both methods",
                       "Non stimabile: D = 0, ogni coppia ha lo stesso valore nei due metodi"),
    "word.not_requested": ("Not requested", "Non richiesto"),
    "word.too_few": ("No interval: fewer than 2 valid resamples", "Nessun intervallo: meno di 2 repliche valide"),
    "word.no_valid": ("No interval: every resample has D = 0", "Nessun intervallo: ogni replica ha D = 0"),
    "word.fisher_na": ("No interval: Fisher z needs 3 or more pairs, Pearson r defined and not 0, and |CCC| < 1",
                       "Nessun intervallo: la z di Fisher richiede 3 o più coppie, r di Pearson definito e diverso "
                       "da 0, e |CCC| < 1"),
    "word.no_ccc": ("No interval: CCC not estimable", "Nessun intervallo: CCC non stimabile"),
    "word.x_missing": ("X missing", "X mancante"),
    "word.x_excluded": ("X excluded", "X esclusa"),
    "word.x_text": ("X not a number", "X non numerica"),
    "word.x_infinite": ("X not finite", "X non finita"),
    "word.y_missing": ("Y missing", "Y mancante"),
    "word.y_excluded": ("Y excluded", "Y esclusa"),
    "word.y_text": ("Y not a number", "Y non numerica"),
    "word.y_infinite": ("Y not finite", "Y non finita"),
    "graph.title": ("Lin's CCC = {ccc} · {pairs} pairs", "CCC di Lin = {ccc} · {pairs} coppie"),
    "graph.undefined": ("Lin's CCC not estimable · {pairs} pairs", "CCC di Lin non stimabile · {pairs} coppie"),
    "graph.pairs": ("Pairs", "Coppie"),
    "graph.identity": ("Identity Y = X", "Identità Y = X"),
    "name.x": ("Method X", "Metodo X"),
    "name.y": ("Method Y", "Metodo Y"),
}

ERRORS = {
    "choice": ("{field}: choose one of the listed options.", "{field}: scegli una delle opzioni elencate."),
    "flag": ("{field} must be on or off.", "{field} deve essere attivo o disattivo."),
    "level": ("{field} must be a number greater than 0 and less than 100.",
              "{field} deve essere un numero maggiore di 0 e minore di 100."),
    "whole": ("{field} must be a whole number from {low} to {high}.",
              "{field} deve essere un numero intero da {low} a {high}."),
    "column": ("{field}: choose a column of the worksheet.", "{field}: scegli una colonna del foglio."),
    "exists": ('Choose an existing column for {field}: "{name}" is not in the worksheet.',
               'Scegli una colonna esistente per {field}: "{name}" non è nel foglio.'),
    "unique": ('Worksheet column names must be unique: "{name}" appears more than once.',
               'I nomi delle colonne del foglio devono essere univoci: "{name}" compare più volte.'),
    "same": ('{field} and {other} are the same column "{name}": choose two different methods. Two different '
             'columns with identical values are a valid comparison.',
             '{field} e {other} sono la stessa colonna "{name}": scegli due metodi diversi. Due colonne diverse con '
             'valori identici sono un confronto valido.'),
    "reused": ('{field}: "{name}" is also chosen in {other}.', '{field}: "{name}" è scelta anche in {other}.'),
    "rows": ("Lin's CCC reads up to {limit} rows; this worksheet has {count}.",
             "Il CCC di Lin legge fino a {limit} righe; questo foglio ne ha {count}."),
    "pairs_few": ("Lin's CCC needs at least 2 complete pairs; found {count}.",
                  "Il CCC di Lin richiede almeno 2 coppie complete; trovate {count}."),
}

SHEETS = {
    "Lin's CCC": ("Lin's CCC", "CCC di Lin"),
    "Lin's CCC methods": ("Lin's CCC methods", "CCC di Lin: metodi"),
    "Lin's CCC pairs": ("Lin's CCC pairs", "CCC di Lin: coppie"),
    "Lin's CCC omitted rows": ("Lin's CCC omitted rows", "CCC di Lin: righe omesse"),
    "Lin's CCC settings": ("Lin's CCC settings", "CCC di Lin: impostazioni"),
}

HEADERS = {
    "Method X": ("Method X", "Metodo X"), "Method Y": ("Method Y", "Metodo Y"),
    "Pairs": ("Pairs", "Coppie"), "Omitted rows": ("Omitted rows", "Righe omesse"),
    "CCC": ("CCC", "CCC"), "CI lower": ("CI lower", "IC inferiore"), "CI upper": ("CI upper", "IC superiore"),
    "Pearson r": ("Pearson r", "r di Pearson"),
    "Bias correction factor Cb": ("Bias correction factor Cb", "Fattore di correzione Cb"),
    "Mean difference (Y − X)": ("Mean difference (Y − X)", "Differenza media (Y − X)"),
    "Scale shift (SD Y / SD X)": ("Scale shift (SD Y / SD X)", "Spostamento di scala (DS Y / DS X)"),
    "Location shift": ("Location shift", "Spostamento di posizione"),
    "Covariance (divisor N)": ("Covariance (divisor N)", "Covarianza (divisore N)"),
    "Valid resamples": ("Valid resamples", "Repliche valide"),
    "Non-estimable resamples": ("Non-estimable resamples", "Repliche non stimabili"),
    "Status": ("Status", "Stato"), "Interval status": ("Interval status", "Stato dell’intervallo"),
    "Role": ("Role", "Ruolo"), "Column": ("Column", "Colonna"), "Mean": ("Mean", "Media"),
    "SD (divisor N)": ("SD (divisor N)", "DS (divisore N)"),
    "Variance (divisor N)": ("Variance (divisor N)", "Varianza (divisore N)"),
    "Minimum": ("Minimum", "Minimo"), "Maximum": ("Maximum", "Massimo"),
    "Source row": ("Source row", "Riga di origine"), "Row identifier": ("Row identifier", "Identificativo"),
    "Difference (Y − X)": ("Difference (Y − X)", "Differenza (Y − X)"),
    "Mean of X and Y": ("Mean of X and Y", "Media di X e Y"),
    "Reason": ("Reason", "Motivo"), "Setting": ("Setting", "Impostazione"), "Value": ("Value", "Valore"),
}

# Names and fixed sentences of the settings sheet (the engine writes the English, the result view shows Italian).
SETTINGS = {
    "Method X column": "Colonna del metodo X", "Method Y column": "Colonna del metodo Y",
    "Row identifier column": "Colonna dell’identificativo", "None (source rows)": "Nessuna (righe di origine)",
    "Pairs used": "Coppie usate",
    "Rows with a finite number in both methods. A blank, excluded, non-numeric or non-finite value in either "
    "method leaves the whole row out; it is listed in the omitted rows with its reason.":
        "Righe con un numero finito in entrambi i metodi. Un valore vuoto, escluso, non numerico o non finito in uno "
        "dei due metodi omette l’intera riga, che viene elencata fra le righe omesse con il motivo.",
    "Moments": "Momenti",
    "Central moments with divisor N (also the covariance), from exact sums of the input values with one rounding "
    "per reported value":
        "Momenti centrali con divisore N (anche la covarianza), da somme esatte dei valori in ingresso con un solo "
        "arrotondamento per valore riportato",
    "CCC": "CCC",
    "D = var X + var Y + (mean X − mean Y)²; CCC = 2 cov / D; not estimable when D = 0":
        "D = var X + var Y + (media X − media Y)²; CCC = 2 cov / D; non stimabile quando D = 0",
    "Pearson r and Cb": "r di Pearson e Cb",
    "r = cov / (SD X · SD Y), not estimable when an SD is 0; Cb = 2 SD X SD Y / D; CCC = r · Cb":
        "r = cov / (DS X · DS Y), non stimabile quando una DS è 0; Cb = 2 DS X DS Y / D; CCC = r · Cb",
    "Shifts": "Spostamenti",
    "Scale shift v = SD Y / SD X; location shift u = (mean Y − mean X) / √(SD X · SD Y) (Lin 1989)":
        "Spostamento di scala v = DS Y / DS X; spostamento di posizione u = (media Y − media X) / √(DS X · DS Y) "
        "(Lin 1989)",
    "Confidence interval": "Intervallo di confidenza", "None": "Nessuno",
    "Asymptotic (Fisher z)": "Asintotico (z di Fisher)", "Bootstrap percentile": "Bootstrap percentile",
    "Confidence level (%)": "Livello di confidenza (%)",
    "Interval method": "Metodo dell’intervallo",
    "Fisher z = atanh(CCC) ± z(1 − α/2) · σz, with σz² = [(1 − r²) CCC² / ((1 − CCC²) r²) + 2 CCC³ (1 − CCC) u² / "
    "(r (1 − CCC²)²) − CCC⁴ u⁴ / (2 r² (1 − CCC²)²)] / (N − 2), back-transformed with tanh (Lin 1989, 2000)":
        "z di Fisher = atanh(CCC) ± z(1 − α/2) · σz, con σz² = [(1 − r²) CCC² / ((1 − CCC²) r²) + 2 CCC³ (1 − CCC) "
        "u² / (r (1 − CCC²)²) − CCC⁴ u⁴ / (2 r² (1 − CCC²)²)] / (N − 2), riportata con tanh (Lin 1989, 2000)",
    "Resamples": "Repliche", "Seed": "Seme",
    "Whole pairs with replacement: for every resample N row indices drawn uniformly from Generator(PCG64(seed)), the "
    "same indices for X and Y. Resamples with D = 0 are non-estimable and left out. Two-sided percentile interval "
    "with linear interpolation between order statistics; at least 2 valid resamples.":
        "Coppie intere con reinserimento: per ogni replica N indici di riga estratti uniformemente da "
        "Generator(PCG64(seed)), gli stessi indici per X e Y. Le repliche con D = 0 sono non stimabili e vengono "
        "escluse. Intervallo percentile bilaterale con interpolazione lineare fra statistiche d’ordine; almeno 2 "
        "repliche valide.",
    "Valid resamples": "Repliche valide", "Non-estimable resamples": "Repliche non stimabili",
    "Not included": "Non incluso",
    "Replicated measurements per subject, more than two methods (overall CCC), weighted pairs, tests against a "
    "minimum CCC.":
        "Misure ripetute per soggetto, più di due metodi (CCC complessivo), coppie pesate, test rispetto a un CCC "
        "minimo.",
    "Reference": "Riferimento",
    "Lin L. I-K. A concordance correlation coefficient to evaluate reproducibility. Biometrics 45 (1989) 255–268; "
    "correction 56 (2000) 324–325":
        "Lin L. I-K. A concordance correlation coefficient to evaluate reproducibility. Biometrics 45 (1989) "
        "255–268; correzione 56 (2000) 324–325",
}

PREFIX = "lin."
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
