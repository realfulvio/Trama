"""Captions, notes, result words and messages of the external validation of a Cox model, in English and Italian.

The English ``coxval.error.`` and ``coxval.reason.`` entries are the exact text written by ``cox_validation``;
``i18n.translate_message`` turns them back into the active language and copies worksheet names and values literally.
Recipes and result frames keep the canonical English names.
"""
MESSAGES = {
    "flag": "{name} must be on or off.",
    "format": "External validation needs a single-time Cox model without strata: turn off the interval format and "
              "the strata, or turn the validation off.",
    "ties": "External validation needs Breslow or Efron ties; the exact conditional fit has no baseline hazard.",
    "sheet": "Choose a validation worksheet.",
    "sheet_missing": 'The validation worksheet "{name}" is not in the project. Choose another worksheet or map the '
                     "columns again.",
    "sheet_same": 'The validation cohort must come from a worksheet other than "{name}", which holds the estimation '
                  "data.",
    "sheet_unique": 'The worksheet "{name}" has repeated column names; give each column its own name.',
    "role_missing": "Choose the column of the validation worksheet for {role}.",
    "columns_shape": "Map each predictor of the model to a column of the validation worksheet.",
    "columns_missing": 'Choose the column of the validation worksheet for the predictor "{name}".',
    "columns_unknown": '"{name}" is not a predictor of the model.',
    "columns_twice": 'The column "{column}" is used for both {first} and {second}; each role needs its own column.',
    "column_absent": 'The column "{column}" used for {name} is not in the worksheet "{sheet}". Choose another '
                     "column.",
    "column_text": 'The column "{column}" mapped to the numeric predictor "{name}" holds no number.',
    "time_text": 'The validation time column "{column}" holds no number.',
    "event_empty": "Enter the event value of the validation worksheet.",
    "censor_empty": "Enter the censor value of the validation worksheet.",
    "codes_same": "The validation event and censor values must be different.",
    "codes_absent": 'No row of the validation column "{column}" equals the event value {code} or the censor value '
                    "{censor}. Values present: {values}.",
    "units": "Confirm that the validation times use the same unit as the estimation times.",
    "horizons_none": "Enter at least one horizon for the Brier score.",
    "horizons_many": "Enter at most {limit} horizons; there are {count}.",
    "horizon_value": "Horizon {position} is not a positive number: {value}.",
    "horizon_repeat": "The horizon {value} is entered twice.",
    "tau": "Enter a positive number for the Uno horizon τ.",
    "calibration_time": "Enter a positive number for the calibration horizon.",
    "groups": "Calibration groups must be a whole number from 1 to {limit}.",
    "replicates": "Bootstrap replicates must be a whole number from {low} to {high}.",
    "seed": "The seed must be a whole number from 0 to {high}.",
    "level": "The confidence level must be a number strictly between 50 and 100.",
    "rows": "The validation worksheet has {count} rows; the limit is {limit}.",
    "load": "The bootstrap would draw {work} subject replicates; the limit is {limit}. Use fewer replicates.",
    "no_rows": "No row of the validation worksheet can be used: {reason}",
    "no_rows_plain": "No row of the validation worksheet can be used.",
}
REASONS = {
    "missing": 'Missing value in {role} (column "{column}")',
    "excluded": 'Excluded value in {role} (column "{column}")',
    "number": 'Not a number in {role} (column "{column}"): {value}',
    "negative": 'Negative time in column "{column}": {value}',
    "status": 'Column "{column}" holds {value}, which is neither the event value nor the censor value',
    "category": 'Category {value} of "{name}" (column "{column}") was not seen in the estimation data',
    "range": "The linear predictor is not finite",
}
STATUS = {
    "ok": "OK",
    "beyond": "Beyond the estimation follow-up ({limit})",
    "g_zero": "G(t) = 0: no estimation subject remains uncensored at t",
    "g_left_zero": "G(T−) = 0 for an event at {time}",
    "no_pairs": "No comparable pairs",
    "no_events": "No event in the validation cohort",
    "few": "Fewer than two distinct valid horizons",
    "broken": "Interrupted by the horizon {time}, which is not valid",
    "group_beyond": "No support: the last time of the group ({limit}) is before the horizon",
    "no_ci_ends": "Survival is 0 or 1: the interval is the point",
    "replicates_few": "Only {valid} of {requested} replicates are valid; at least {needed} are needed",
    "off": "Bootstrap off",
}
MEASURES = {"harrell": "Harrell C", "uno": "Uno C", "ibs": "Integrated Brier score"}

_FIELDS = {
    "tab": ("Validation", "Validazione"),
    "enable": ("External validation", "Validazione esterna"),
    "sheet": ("Validation sheet", "Foglio di verifica"),
    "time": ("Validation time", "Tempo di verifica"),
    "event": ("Validation event", "Evento di verifica"),
    "event_value": ("Validation event value", "Valore evento di verifica"),
    "censor_value": ("Validation censor value", "Valore censura di verifica"),
    "columns": ("Validation columns", "Colonne di verifica"),
    "units": ("Same time unit confirmed", "Stessa unità dei tempi confermata"),
    "horizons": ("Brier horizons", "Orizzonti del Brier"),
    "tau": ("Uno horizon τ", "Orizzonte τ di Uno"),
    "calibration_time": ("Calibration horizon", "Orizzonte di calibrazione"),
    "groups": ("Calibration groups", "Gruppi di calibrazione"),
    "level": ("Validation confidence level (%)", "Livello di confidenza della verifica (%)"),
    "bootstrap": ("Validation bootstrap", "Bootstrap della verifica"),
    "replicates": ("Validation replicates", "Repliche della verifica"),
    "seed": ("Validation seed", "Seme della verifica"),
    "calibration_graph": ("Linked calibration graph", "Grafico di calibrazione collegato"),
    "brier_graph": ("Linked Brier graph", "Grafico del Brier collegato"),
}
EN = {f"coxval.field.{key}": pair[0] for key, pair in _FIELDS.items()}
IT = {f"coxval.field.{key}": pair[1] for key, pair in _FIELDS.items()}

_CAPTIONS = {
    "none_sheet": ("(choose a worksheet)", "(scegli un foglio)"),
    "missing_sheet": ('"{sheet}" (not in the project)', '"{sheet}" (non è nel progetto)'),
    "missing_column": ('"{column}" (not in the worksheet)', '"{column}" (non è nel foglio)'),
    "unmapped": ("(choose a column)", "(scegli una colonna)"),
    "role": ("Role", "Ruolo"),
    "column": ("Validation column", "Colonna di verifica"),
    "check": ("Check", "Controllo"),
    "role_time": ("Time", "Tempo"),
    "role_event": ("Event", "Evento"),
    "check_ok": ("OK", "OK"),
    "check_missing": ("Not assigned", "Non assegnata"),
    "check_absent": ("Not found", "Non trovata"),
    "check_twice": ("Assigned twice", "Assegnata due volte"),
    "check_text": ("No numbers", "Nessun numero"),
}
for key, (en, it) in _CAPTIONS.items():
    EN[f"coxval.caption.{key}"] = en
    IT[f"coxval.caption.{key}"] = it

_NOTES = {
    "intro": ("Evaluates the fitted model on a second cohort. The model is never refitted there: coefficients, "
              "reference levels and the baseline hazard stay those of the estimation worksheet. Single time, right "
              "censoring, no strata, Breslow or Efron ties.",
              "Valuta il modello stimato su una seconda coorte. Il modello non viene mai ristimato: coefficienti, "
              "livelli di riferimento e rischio di base restano quelli del foglio di stima. Tempo singolo, censura "
              "a destra, nessuno strato, legami Breslow o Efron."),
    "mapping": ("Columns with the same name are proposed; check every row and the codes before OK.",
                "Le colonne con lo stesso nome sono proposte; controlla ogni riga e i codici prima di OK."),
    "no_sheet": ("The project has no other worksheet to validate on.",
                 "Il progetto non ha un altro foglio su cui verificare."),
    "problems": ("Check the map: {names}.", "Controlla le associazioni: {names}."),
    "metrics": ("Harrell C uses every comparable pair; Uno C weighs the pairs with an event by τ with 1/G(T−)². "
                "The Brier score at t weighs the events by t with 1/G(T−) and the subjects still at risk with "
                "1/G(t). G is the Kaplan–Meier curve of censoring of the estimation rows.",
                "La C di Harrell usa tutte le coppie confrontabili; la C di Uno pesa le coppie con evento entro τ con "
                "1/G(T−)². Il Brier a t pesa gli eventi entro t con 1/G(T−) e i soggetti ancora a rischio con "
                "1/G(t). G è la curva di Kaplan–Meier della censura delle righe di stima."),
    "bootstrap": ("Resamples the validation subjects; the model and G stay fixed. Percentile intervals, shown when "
                  "at least 90% of the replicates are valid.",
                  "Ricampiona i soggetti di verifica; modello e G restano fissi. Intervalli percentili, mostrati "
                  "quando almeno il 90% delle repliche è valido."),
    "graphs": ("The linked graphs read the Calibration and Brier sheets: their style and export never refit.",
               "I grafici collegati leggono i fogli Calibrazione e Brier: stile ed esportazione non ristimano."),
}
for key, (en, it) in _NOTES.items():
    EN[f"coxval.hint.{key}"] = en
    IT[f"coxval.hint.{key}"] = it

for key, text in MESSAGES.items():
    EN[f"coxval.error.{key}"] = text
for key, text in REASONS.items():
    EN[f"coxval.reason.{key}"] = text
for key, text in STATUS.items():
    EN[f"coxval.status.{key}"] = text

IT.update({
    "coxval.error.flag": "{name} deve essere attivo o disattivo.",
    "coxval.error.format": "La validazione esterna richiede una Cox a tempo singolo senza strati: disattiva il formato "
                           "a intervalli e gli strati, oppure disattiva la validazione.",
    "coxval.error.ties": "La validazione esterna richiede legami Breslow o Efron; il fit condizionale esatto non ha "
                         "rischio di base.",
    "coxval.error.sheet": "Scegli un foglio di verifica.",
    "coxval.error.sheet_missing": "Il foglio di verifica \"{name}\" non è nel progetto. Scegli un altro foglio o "
                                  "associa di nuovo le colonne.",
    "coxval.error.sheet_same": "La coorte di verifica deve venire da un foglio diverso da \"{name}\", che contiene i "
                               "dati di stima.",
    "coxval.error.sheet_unique": "Il foglio \"{name}\" ha nomi di colonna ripetuti; dai a ogni colonna un nome "
                                 "diverso.",
    "coxval.error.role_missing": "Scegli la colonna del foglio di verifica per {role}.",
    "coxval.error.columns_shape": "Associa ogni predittore del modello a una colonna del foglio di verifica.",
    "coxval.error.columns_missing": "Scegli la colonna del foglio di verifica per il predittore \"{name}\".",
    "coxval.error.columns_unknown": "\"{name}\" non è un predittore del modello.",
    "coxval.error.columns_twice": "La colonna \"{column}\" è usata sia per {first} sia per {second}; ogni ruolo ha "
                                  "bisogno di una colonna sua.",
    "coxval.error.column_absent": "La colonna \"{column}\" usata per {name} non è nel foglio \"{sheet}\". Scegli "
                                  "un'altra colonna.",
    "coxval.error.column_text": "La colonna \"{column}\" associata al predittore numerico \"{name}\" non contiene "
                                "numeri.",
    "coxval.error.time_text": "La colonna dei tempi di verifica \"{column}\" non contiene numeri.",
    "coxval.error.event_empty": "Inserisci il valore evento del foglio di verifica.",
    "coxval.error.censor_empty": "Inserisci il valore censura del foglio di verifica.",
    "coxval.error.codes_same": "I valori di evento e di censura della verifica devono essere diversi.",
    "coxval.error.codes_absent": "Nessuna riga della colonna di verifica \"{column}\" è uguale al valore evento "
                                 "{code} o al valore censura {censor}. Valori presenti: {values}.",
    "coxval.error.units": "Conferma che i tempi di verifica usano la stessa unità dei tempi di stima.",
    "coxval.error.horizons_none": "Inserisci almeno un orizzonte per il Brier.",
    "coxval.error.horizons_many": "Inserisci al massimo {limit} orizzonti; ce ne sono {count}.",
    "coxval.error.horizon_value": "L'orizzonte {position} non è un numero positivo: {value}.",
    "coxval.error.horizon_repeat": "L'orizzonte {value} è inserito due volte.",
    "coxval.error.tau": "Inserisci un numero positivo per l'orizzonte τ di Uno.",
    "coxval.error.calibration_time": "Inserisci un numero positivo per l'orizzonte di calibrazione.",
    "coxval.error.groups": "I gruppi di calibrazione devono essere un numero intero da 1 a {limit}.",
    "coxval.error.replicates": "Le repliche bootstrap devono essere un numero intero da {low} a {high}.",
    "coxval.error.seed": "Il seme deve essere un numero intero da 0 a {high}.",
    "coxval.error.level": "Il livello di confidenza deve essere un numero tra 50 e 100, estremi esclusi.",
    "coxval.error.rows": "Il foglio di verifica ha {count} righe; il limite è {limit}.",
    "coxval.error.load": "Il bootstrap estrarrebbe {work} repliche di soggetti; il limite è {limit}. Usa meno "
                         "repliche.",
    "coxval.error.no_rows": "Nessuna riga del foglio di verifica è utilizzabile: {reason}",
    "coxval.error.no_rows_plain": "Nessuna riga del foglio di verifica è utilizzabile.",
    "coxval.reason.missing": "Valore mancante in {role} (colonna \"{column}\")",
    "coxval.reason.excluded": "Valore escluso in {role} (colonna \"{column}\")",
    "coxval.reason.number": "Non è un numero in {role} (colonna \"{column}\"): {value}",
    "coxval.reason.negative": "Tempo negativo nella colonna \"{column}\": {value}",
    "coxval.reason.status": "La colonna \"{column}\" contiene {value}, che non è né il valore evento né il valore "
                            "censura",
    "coxval.reason.category": "La categoria {value} di \"{name}\" (colonna \"{column}\") non compare nei dati di stima",
    "coxval.reason.range": "Il predittore lineare non è finito",
    "coxval.status.ok": "OK",
    "coxval.status.beyond": "Oltre il follow-up di stima ({limit})",
    "coxval.status.g_zero": "G(t) = 0: nessun soggetto di stima resta non censurato a t",
    "coxval.status.g_left_zero": "G(T−) = 0 per un evento a {time}",
    "coxval.status.no_pairs": "Nessuna coppia confrontabile",
    "coxval.status.no_events": "Nessun evento nella coorte di verifica",
    "coxval.status.few": "Meno di due orizzonti validi distinti",
    "coxval.status.broken": "Interrotto dall'orizzonte {time}, che non è valido",
    "coxval.status.group_beyond": "Senza supporto: l'ultimo tempo del gruppo ({limit}) precede l'orizzonte",
    "coxval.status.no_ci_ends": "Sopravvivenza 0 o 1: l'intervallo coincide con il punto",
    "coxval.status.replicates_few": "Solo {valid} repliche valide su {requested}; ne servono almeno {needed}",
    "coxval.status.off": "Bootstrap disattivato",
})

# Sheets, headers and fixed words of the result view.
_WORDS = {
    "sheet.Validation": ("Validation", "Validazione"),
    "sheet.Brier": ("Brier", "Brier"),
    "sheet.Calibration": ("Calibration", "Calibrazione"),
    "sheet.Predictions": ("Predictions", "Previsioni"),
    "sheet.Validation setup": ("Validation setup", "Impostazioni della verifica"),
    "measure.Harrell C": ("Harrell C", "C di Harrell"),
    "measure.Uno C": ("Uno C", "C di Uno"),
    "measure.Integrated Brier score": ("Integrated Brier score", "Brier integrato"),
    "outcome.Used": ("Used", "Usata"),
    "header.Row": ("Row", "Riga"),
    "header.Measure": ("Measure", "Misura"),
    "header.Estimate": ("Estimate", "Stima"),
    "header.CI lower": ("CI lower", "IC inferiore"),
    "header.CI upper": ("CI upper", "IC superiore"),
    "header.Valid replicates": ("Valid replicates", "Repliche valide"),
    "header.Discarded replicates": ("Discarded replicates", "Repliche scartate"),
    "header.Interval": ("Interval", "Intervallo"),
    "header.Status": ("Status", "Esito"),
    "header.Time limit": ("Time limit", "Limite di tempo"),
    "header.From": ("From", "Da"),
    "header.To": ("To", "A"),
    "header.Subjects": ("Subjects", "Soggetti"),
    "header.Events": ("Events", "Eventi"),
    "header.Comparable pairs": ("Comparable pairs", "Coppie confrontabili"),
    "header.Concordant": ("Concordant", "Concordanti"),
    "header.Discordant": ("Discordant", "Discordanti"),
    "header.Tied risk": ("Tied risk", "Rischio pari"),
    "header.Tied event times": ("Tied event times", "Tempi d'evento pari"),
    "header.Weight sum": ("Weight sum", "Somma dei pesi"),
    "header.Time": ("Time", "Tempo"),
    "header.N": ("N", "N"),
    "header.Events by t": ("Events by t", "Eventi entro t"),
    "header.Censored by t": ("Censored by t", "Censurati entro t"),
    "header.At risk after t": ("At risk after t", "A rischio dopo t"),
    "header.G(t)": ("G(t)", "G(t)"),
    "header.Brier": ("Brier", "Brier"),
    "header.Group": ("Group", "Gruppo"),
    "header.Risk from": ("Risk from", "Rischio da"),
    "header.Risk to": ("Risk to", "Rischio a"),
    "header.Mean predicted risk": ("Mean predicted risk", "Rischio previsto medio"),
    "header.Observed risk": ("Observed risk", "Rischio osservato"),
    "header.Source row": ("Source row", "Riga di origine"),
    "header.Row identity": ("Row identity", "Identità di riga"),
    "header.Event": ("Event", "Evento"),
    "header.Linear predictor": ("Linear predictor", "Predittore lineare"),
    "header.Calibration group": ("Calibration group", "Gruppo di calibrazione"),
    "header.Outcome": ("Outcome", "Esito di validazione"),
    "header.survival": ("Survival at {time}", "Sopravvivenza a {time}"),
    "header.Item": ("Item", "Voce"),
    "header.Value": ("Value", "Valore"),
    "graph.calibration_title": ("Calibration at {time}", "Calibrazione a {time}"),
    "graph.calibration_x": ("Predicted risk", "Rischio previsto"),
    "graph.calibration_y": ("Observed risk (1 − Kaplan–Meier)", "Rischio osservato (1 − Kaplan–Meier)"),
    "graph.diagonal": ("Perfect calibration", "Calibrazione perfetta"),
    "graph.groups": ("Groups", "Gruppi"),
    "graph.brier_title": ("Brier score over time", "Brier nel tempo"),
    "graph.brier_y": ("Brier score (IPCW)", "Brier (IPCW)"),
    "graph.missing": ("The source sheet of this graph is missing or changed. Recalculate the Cox regression.",
                      "Il foglio di origine del grafico manca o è cambiato. Ricalcola la regressione di Cox."),
    "calibration_graph": ("Cox validation calibration graph", "Grafico di calibrazione della verifica Cox"),
    "brier_graph": ("Cox validation Brier graph", "Grafico del Brier della verifica Cox"),
}
for key, (en, it) in _WORDS.items():
    EN[f"coxval.{key}"] = en
    IT[f"coxval.{key}"] = it

# Items and fixed values of the setup sheet.
SETUP_ITEMS = {
    "Validation worksheet": "Foglio di verifica",
    "Validation rows used": "Righe di verifica usate",
    "Validation rows not used": "Righe di verifica non usate",
    "Validation events": "Eventi di verifica",
    "Estimation rows": "Righe di stima",
    "Estimation follow-up": "Follow-up di stima",
    "Last estimation event time": "Ultimo tempo d'evento di stima",
    "Event value": "Valore evento",
    "Censor value": "Valore censura",
    "Time unit": "Unità dei tempi",
    "Ties": "Legami",
    "Risk score": "Punteggio di rischio",
    "Risk ties": "Rischi pari",
    "Pairs": "Coppie",
    "Censoring distribution G": "Distribuzione della censura G",
    "Support of G": "Supporto di G",
    "Predicted survival": "Sopravvivenza prevista",
    "Calibration": "Calibrazione",
    "Observed risk interval": "Intervallo del rischio osservato",
    "Bootstrap": "Bootstrap",
    "Seed": "Seme",
    "Replicates": "Repliche",
    "Valid share needed": "Quota valida necessaria",
    "Differences from R survival / scikit-survival": "Differenze da R survival / scikit-survival",
}
SETUP_VALUES = {
    "Same unit as the estimation times (confirmed)": "Stessa unità dei tempi di stima (confermata)",
    "Linear predictor x·β of the estimation fit; higher means riskier":
        "Predittore lineare x·β del fit di stima; più alto significa più rischio",
    "Exact equality of the computed linear predictor, no tolerance; a tie counts one half":
        "Uguaglianza esatta del predittore lineare calcolato, nessuna tolleranza; un pari vale mezzo punto",
    "First subject with an event; second observed later, or censored at the same time; two events at the same time "
    "form no pair":
        "Primo soggetto con evento; secondo osservato dopo, o censurato allo stesso tempo; due eventi allo stesso "
        "tempo non formano una coppia",
    "Kaplan–Meier of censoring on the valid estimation rows; events leave the risk set before a censoring at the "
    "same time":
        "Kaplan–Meier della censura sulle righe di stima valide; gli eventi escono dal rischio prima di una censura "
        "allo stesso tempo",
    "S(t) = exp(−H0(t)·exp(x·β)), Breslow H0 of the estimation fit (also with Efron)":
        "S(t) = exp(−H0(t)·exp(x·β)), H0 di Breslow del fit di stima (anche con Efron)",
    "Groups of predicted risk 1 − S(t) as equal as possible; equal predictions share a group; order by risk, then "
    "by source row":
        "Gruppi di rischio previsto 1 − S(t) il più possibile uguali; previsioni uguali nello stesso gruppo; ordine "
        "per rischio, poi per riga di origine",
    "Pointwise, complementary log-log of the Kaplan–Meier curve of the group (Greenwood)":
        "Puntuale, log-log complementare della curva di Kaplan–Meier del gruppo (Greenwood)",
    "Percentile, validation subjects resampled with replacement; model and G fixed":
        "Percentile, soggetti di verifica ricampionati con reinserimento; modello e G fissi",
    "Off": "Disattivato",
    "Uno C counts a censored partner at the same time (R survival concordance does; the Uno oracle in R compares "
    "T_j > T_i only); G takes events out of the risk set before a censoring at the same time (survfit keeps both); "
    "a horizon beyond the estimation follow-up is not extrapolated":
        "La C di Uno conta un compagno censurato allo stesso tempo (come concordance di R survival; l'oracolo di Uno "
        "in R confronta solo T_j > T_i); G toglie gli eventi dal rischio prima di una censura allo stesso tempo "
        "(survfit li tiene entrambi); un orizzonte oltre il follow-up di stima non viene estrapolato",
}

__all__ = ["EN", "IT", "MEASURES", "MESSAGES", "REASONS", "SETUP_ITEMS", "SETUP_VALUES", "STATUS"]
