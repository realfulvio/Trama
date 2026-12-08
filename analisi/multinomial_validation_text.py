"""Captions, notes, result words and messages of the validation of a multinomial logistic model, in English and Italian.

The English ``mnlval.error.``, ``mnlval.reason.`` and ``mnlval.fold.`` entries are the exact text written by
``multinomial_validation``; ``i18n.translate_message`` turns them back into the active language and copies worksheet
names, levels and classes literally. Recipes and result frames keep the canonical English names.
"""

# Errors of the recipe (FieldError): the analysis stops and the dialog points at the field.
MESSAGES = {
    "mode": "Choose how to validate: off, cross-validation or an external worksheet.",
    "intercept": "Validation needs a model with predictors; turn off Intercept only or the validation.",
    "folds": "The number of folds must be a whole number from {low} to {high}.",
    "seed": "The seed must be a whole number from 0 to {high}.",
    "bins": "Calibration bins must be a whole number from {low} to {high}.",
    "flag": "{name} must be on or off.",
    "fold_column": 'The fold column "{name}" is not in the worksheet.',
    "fold_role": 'The fold column "{name}" is already the response or a predictor; choose another column.',
    "sheet": "Choose the worksheet of the external validation.",
    "sheet_missing": 'The validation worksheet "{name}" is not in the project. Choose another worksheet or map the '
                     "columns again.",
    "sheet_same": 'The external validation needs a worksheet other than "{name}", which holds the estimation data.',
    "sheet_unique": 'The worksheet "{name}" has repeated column names; give each column its own name.',
    "columns_shape": "Map the response and each predictor to a column of the validation worksheet.",
    "columns_missing": 'Choose the column of the validation worksheet for "{name}".',
    "columns_unknown": '"{name}" is neither the response nor a predictor of the model.',
    "columns_twice": 'The column "{column}" is used for both "{first}" and "{second}"; each one needs its own column.',
    "column_absent": 'The column "{column}" used for "{name}" is not in the worksheet "{sheet}". Choose another '
                     "column.",
    "rows": "The validation worksheet has {count} rows; the limit is {limit}.",
}

# Why the validation is incomplete or has no rows to score: the main fit stays, the measures stay empty.
FOLD = {
    "class_missing": 'Fold {fold}: the training rows have no row of class {names}, so the model of this fold cannot '
                     "estimate it.",
    "level_missing": 'Fold {fold}: the level "{level}" of "{name}" is in the held-out rows but not in the training '
                     "rows.",
    "level_single": 'Fold {fold}: the training rows hold a single level of "{name}" ("{level}").',
    "too_few": "Fold {fold}: {count} training rows for {parameters} coefficients.",
    "fit": "Fold {fold}: the model of the training rows cannot be estimated. {detail}",
    "empty": "Fold {fold} has no rows to hold out.",
    "fold_blank": 'Row {row} of the model has no value in the fold column "{name}".',
    "fold_count": 'The fold column "{name}" must hold from {low} to {high} distinct values; it holds {count}.',
    "fold_values": 'The fold column "{name}" holds a value that is neither text nor a number in row {row}.',
}

# The reason of a row of the external worksheet; worksheet text inside is quoted literally.
REASONS = {
    "missing": 'Missing value in "{column}"',
    "excluded": 'Excluded value in "{column}"',
    "number": 'Not a number in "{column}": {value}',
    "level": 'Level "{value}" of "{column}" is not in the estimation data',
    "class_new": 'Class "{value}" is not a class of the model',
    "class_missing": "No observed class",
    "response_excluded": 'Excluded observed class in "{column}"',
    "fold_failed": "Fold {fold} could not be estimated",
    "folds_failed": "{failed} of {folds} folds could not be estimated: see the sheet Validation folds.",
    "no_rows": "No row can enter the measures: see the sheet Validation rows.",
}

# Status of a row: whether it was predicted and why it is outside the measures.
STATUS = {
    "ok": "OK",
    "level": "New level",
    "missing": "Missing value",
    "excluded": "Excluded",
    "number": "Not a number",
    "class_new": "Unknown class",
    "class_missing": "No observed class",
    "fold_failed": "Fold failed",
}

# The state of the whole validation.
STATE = {"complete": "Complete", "incomplete": "Incomplete", "empty": "No rows to evaluate"}

WORDS = {"yes": "Yes", "no": "No", "all": "All folds", "external": "External", "cross": "Cross-validation"}

_FIELDS = {
    "tab": ("Validation", "Validazione"),
    "mode": ("Validation mode", "Modalità di validazione"),
    "folds": ("Validation folds", "Fold di validazione"),
    "seed": ("Validation seed", "Seme della validazione"),
    "fold_column": ("Validation fold column", "Colonna dei fold"),
    "sheet": ("Validation sheet", "Foglio di validazione"),
    "columns": ("Validation columns", "Colonne di validazione"),
    "bins": ("Calibration bins", "Fasce di calibrazione"),
    "calibration_graph": ("Linked calibration graph", "Grafico di calibrazione collegato"),
}
EN = {f"mnlval.field.{key}": pair[0] for key, pair in _FIELDS.items()}
IT = {f"mnlval.field.{key}": pair[1] for key, pair in _FIELDS.items()}

_CAPTIONS = {
    "off": ("Off", "Disattivata"),
    "cross": ("Cross-validation", "Incrociata"),
    "external": ("External worksheet", "Foglio esterno"),
    "stratified": ("(stratified by class)", "(stratificati per classe)"),
    "none_sheet": ("(none)", "(nessuno)"),
    "missing_sheet": ("{sheet} (missing)", "{sheet} (mancante)"),
    "missing_column": ("{column} (missing)", "{column} (mancante)"),
    "unmapped": ("(choose a column)", "(scegli una colonna)"),
    "role": ("Model column", "Colonna del modello"),
    "use": ("Use", "Uso"),
    "column": ("Column of the validation worksheet", "Colonna del foglio di validazione"),
    "response": ("Observed class", "Classe osservata"),
    "predictor": ("Predictor", "Predittore"),
}
for key, (en, it) in _CAPTIONS.items():
    EN[f"mnlval.caption.{key}"] = en
    IT[f"mnlval.caption.{key}"] = it

_NOTES = {
    "intro": ("Validation estimates how the model predicts rows it was not fitted on. Cross-validation refits the "
              "model once per fold on the other folds of this worksheet; an external worksheet is scored with the "
              "fit of this worksheet, never refitted.",
              "La validazione stima come il modello prevede righe su cui non è stato stimato. L'incrociata ristima "
              "il modello una volta per fold sugli altri fold di questo foglio; un foglio esterno viene valutato con "
              "la stima di questo foglio, senza ristimarla."),
    "cross": ("Stratified folds deal the rows of each class at random from the seed (same seed, same folds). A fold "
              "column uses its own 2 to 10 values instead, text or numbers.",
              "I fold stratificati distribuiscono a caso, dal seme, le righe di ogni classe (stesso seme, stessi "
              "fold). Una colonna dei fold usa invece i suoi valori, da 2 a 10, testo o numeri."),
    "external": ("Map the observed class and every predictor to a column of the validation worksheet. A column with "
                 "the same name is proposed. Rows with a new class or no class are predicted but stay out of the "
                 "measures.",
                 "Associa la classe osservata e ogni predittore a una colonna del foglio di validazione. Viene "
                 "proposta la colonna con lo stesso nome. Le righe con una classe nuova o senza classe vengono "
                 "previste ma restano fuori dalle misure."),
    "no_sheet": ("The project has no other worksheet to validate on.",
                 "Il progetto non ha un altro foglio su cui validare."),
    "off": ("The validation is off: the results are those of the model alone.",
            "La validazione è disattivata: i risultati sono quelli del solo modello."),
    "intercept": ("The intercept-only model has no predictors to validate.",
                  "Il modello con la sola intercetta non ha predittori da validare."),
    "bins": ("Calibration bins have equal width on [0, 1], closed on the left; the last one also holds 1.",
             "Le fasce di calibrazione hanno uguale ampiezza su [0, 1], chiuse a sinistra; l'ultima comprende 1."),
    "graph": ("The linked graph reads the calibration sheet: its style and its export never refit the model.",
              "Il grafico collegato legge il foglio di calibrazione: stile ed esportazione non ristimano il "
              "modello."),
}
for key, (en, it) in _NOTES.items():
    EN[f"mnlval.hint.{key}"] = en
    IT[f"mnlval.hint.{key}"] = it

for key, text in MESSAGES.items():
    EN[f"mnlval.error.{key}"] = text
for key, text in FOLD.items():
    EN[f"mnlval.fold.{key}"] = text
for key, text in REASONS.items():
    EN[f"mnlval.reason.{key}"] = text
for key, text in STATUS.items():
    EN[f"mnlval.status.{key}"] = text
for key, text in STATE.items():
    EN[f"mnlval.state.{key}"] = text
for key, text in WORDS.items():
    EN[f"mnlval.word.{key}"] = text

IT.update({
    "mnlval.error.mode": "Scegli come validare: disattivata, incrociata o su un foglio esterno.",
    "mnlval.error.intercept": "La validazione richiede un modello con predittori; disattiva Solo intercetta o la "
                              "validazione.",
    "mnlval.error.folds": "Il numero di fold deve essere un intero da {low} a {high}.",
    "mnlval.error.seed": "Il seme deve essere un numero intero da 0 a {high}.",
    "mnlval.error.bins": "Le fasce di calibrazione devono essere un numero intero da {low} a {high}.",
    "mnlval.error.flag": "{name} deve essere attivo o disattivo.",
    "mnlval.error.fold_column": "La colonna dei fold \"{name}\" non è nel foglio.",
    "mnlval.error.fold_role": "La colonna dei fold \"{name}\" è già la risposta o un predittore; scegline un'altra.",
    "mnlval.error.sheet": "Scegli il foglio della validazione esterna.",
    "mnlval.error.sheet_missing": "Il foglio di validazione \"{name}\" non è nel progetto. Scegli un altro foglio o "
                                  "associa di nuovo le colonne.",
    "mnlval.error.sheet_same": "La validazione esterna richiede un foglio diverso da \"{name}\", che contiene i dati "
                               "di stima.",
    "mnlval.error.sheet_unique": "Il foglio \"{name}\" ha nomi di colonna ripetuti; dai a ogni colonna un nome "
                                 "diverso.",
    "mnlval.error.columns_shape": "Associa la risposta e ogni predittore a una colonna del foglio di validazione.",
    "mnlval.error.columns_missing": "Scegli la colonna del foglio di validazione per \"{name}\".",
    "mnlval.error.columns_unknown": "\"{name}\" non è né la risposta né un predittore del modello.",
    "mnlval.error.columns_twice": "La colonna \"{column}\" è usata sia per \"{first}\" sia per \"{second}\"; ognuno "
                                  "ha bisogno di una colonna sua.",
    "mnlval.error.column_absent": "La colonna \"{column}\" usata per \"{name}\" non è nel foglio \"{sheet}\". Scegli "
                                  "un'altra colonna.",
    "mnlval.error.rows": "Il foglio di validazione ha {count} righe; il limite è {limit}.",
    "mnlval.fold.class_missing": "Fold {fold}: le righe di addestramento non hanno righe della classe {names}, quindi "
                                 "il modello di questo fold non può stimarla.",
    "mnlval.fold.level_missing": "Fold {fold}: il livello \"{level}\" di \"{name}\" è nelle righe tenute fuori ma non "
                                 "in quelle di addestramento.",
    "mnlval.fold.level_single": "Fold {fold}: le righe di addestramento hanno un solo livello di \"{name}\" "
                                "(\"{level}\").",
    "mnlval.fold.too_few": "Fold {fold}: {count} righe di addestramento per {parameters} coefficienti.",
    "mnlval.fold.fit": "Fold {fold}: il modello delle righe di addestramento non si può stimare. {detail}",
    "mnlval.fold.empty": "Il fold {fold} non ha righe da tenere fuori.",
    "mnlval.fold.fold_blank": "La riga {row} del modello non ha un valore nella colonna dei fold \"{name}\".",
    "mnlval.fold.fold_count": "La colonna dei fold \"{name}\" deve avere da {low} a {high} valori distinti; ne ha "
                              "{count}.",
    "mnlval.fold.fold_values": "La colonna dei fold \"{name}\" ha nella riga {row} un valore che non è né testo né "
                               "numero.",
    "mnlval.reason.missing": "Valore mancante in \"{column}\"",
    "mnlval.reason.excluded": "Valore escluso in \"{column}\"",
    "mnlval.reason.number": "Non è un numero in \"{column}\": {value}",
    "mnlval.reason.level": "Il livello \"{value}\" di \"{column}\" non è nei dati di stima",
    "mnlval.reason.class_new": "La classe \"{value}\" non è una classe del modello",
    "mnlval.reason.class_missing": "Nessuna classe osservata",
    "mnlval.reason.response_excluded": "Classe osservata esclusa in \"{column}\"",
    "mnlval.reason.fold_failed": "Il fold {fold} non si è potuto stimare",
    "mnlval.reason.folds_failed": "{failed} fold su {folds} non si sono potuti stimare: vedi il foglio Fold di "
                                  "validazione.",
    "mnlval.reason.no_rows": "Nessuna riga può entrare nelle misure: vedi il foglio Righe di validazione.",
    "mnlval.status.ok": "OK",
    "mnlval.status.level": "Livello nuovo",
    "mnlval.status.missing": "Valore mancante",
    "mnlval.status.excluded": "Escluso",
    "mnlval.status.number": "Non numerico",
    "mnlval.status.class_new": "Classe sconosciuta",
    "mnlval.status.class_missing": "Classe assente",
    "mnlval.status.fold_failed": "Fold non stimato",
    "mnlval.state.complete": "Completa",
    "mnlval.state.incomplete": "Incompleta",
    "mnlval.state.empty": "Nessuna riga da valutare",
    "mnlval.word.yes": "Sì",
    "mnlval.word.no": "No",
    "mnlval.word.all": "Tutti i fold",
    "mnlval.word.external": "Esterna",
    "mnlval.word.cross": "Incrociata",
})

# Sheets, headers and fixed cells of the results.
_SHEETS = {
    "Validation summary": "Riepilogo validazione",
    "Validation folds": "Fold di validazione",
    "Validation rows": "Righe di validazione",
    "Validation predictions": "Predizioni di validazione",
    "Validation confusion": "Confusione di validazione",
    "Validation fold confusion": "Confusione per fold",
    "Validation calibration": "Calibrazione di validazione",
    "Validation setup": "Impostazioni della validazione",
}
for name, it in _SHEETS.items():
    EN[f"mnlval.sheet.{name}"] = name
    IT[f"mnlval.sheet.{name}"] = it

_HEADERS = {
    "Mode": "Modalità", "State": "Stato", "Rows read": "Righe lette", "Predicted rows": "Righe previste",
    "Evaluated": "Valutate", "Outside measures": "Fuori dalle misure", "Accuracy": "Accuratezza",
    "Log loss": "Log loss", "Brier score": "Brier multiclasse", "Note": "Nota", "Set": "Insieme",
    "Fold": "Fold", "Train rows": "Righe di addestramento", "Held-out rows": "Righe tenute fuori",
    "Iterations": "Iterazioni", "Reason": "Motivo", "Status": "Esito", "Rows": "Righe",
    "Predicted": "Prevista", "In measures": "Nelle misure", "Source row": "Riga di origine",
    "Observed": "Osservata", "Class": "Classe", "Bin": "Fascia", "Lower": "Inferiore", "Upper": "Superiore",
    "N": "N", "Mean predicted": "Probabilità media", "Observed fraction": "Frazione osservata",
    "Item": "Voce", "Value": "Valore", "Row": "Riga",
}
for name, it in _HEADERS.items():
    EN[f"mnlval.header.{name}"] = name
    IT[f"mnlval.header.{name}"] = it

SETUP_ITEMS = {
    "Mode": "Modalità", "Folds": "Fold", "Seed": "Seme", "Fold column": "Colonna dei fold",
    "Fold assignment": "Assegnazione dei fold", "Validation sheet": "Foglio di validazione",
    "Observed class column": "Colonna della classe osservata", "Class order": "Ordine delle classi",
    "Reference class": "Classe di riferimento", "Calibration bins": "Fasce di calibrazione",
    "Bin rule": "Regola delle fasce", "Tie rule": "Regola dei pareggi", "Log loss": "Log loss",
    "Brier score": "Brier multiclasse", "Refits": "Ristime",
}
SETUP_ITEM_KEYS = {item: f"mnlval.setup.{item}" for item in SETUP_ITEMS}
for item, it in SETUP_ITEMS.items():
    EN[f"mnlval.setup.{item}"] = item
    IT[f"mnlval.setup.{item}"] = it

SETUP_VALUES = {
    "stratified": ("Stratified by class: Generator(PCG64(seed)) permutes the rows of each class in the class order "
                   "and deals them round-robin to folds 1…K from fold 1",
                   "Stratificata per classe: Generator(PCG64(seme)) permuta le righe di ogni classe nell'ordine delle "
                   "classi e le distribuisce a turno ai fold 1…K partendo dal fold 1"),
    "column": ("The values of the fold column", "I valori della colonna dei fold"),
    "bins": ("Equal width on [0, 1], closed on the left and open on the right; the last bin holds 1",
             "Uguale ampiezza su [0, 1], chiuse a sinistra e aperte a destra; l'ultima fascia comprende 1"),
    "ties": ("Highest probability; a tie goes to the class listed first in the class order",
             "Probabilità più alta; in caso di pareggio vince la prima classe nell'ordine delle classi"),
    "log_loss": ("−mean(ln p of the observed class), from the stable log-softmax of the scores",
                 "−media(ln p della classe osservata), dal log-softmax stabile dei punteggi"),
    "brier": ("Mean over rows of the sum over classes of (p − observed)², not divided by the number of classes",
              "Media sulle righe della somma sulle classi di (p − osservato)², senza dividere per il numero di "
              "classi"),
    "external_refits": ("None: the fit of the estimation worksheet is applied as it is",
                        "Nessuna: si applica la stima del foglio di stima così com'è"),
    "cross_refits": ("One per fold, on its training rows only (levels, scales and coefficients)",
                     "Una per fold, solo sulle sue righe di addestramento (livelli, scale e coefficienti)"),
}
for key, (en, it) in SETUP_VALUES.items():
    EN[f"mnlval.value.{key}"] = en
    IT[f"mnlval.value.{key}"] = it

_GRAPH = {
    "title": ("Calibration of the validation", "Calibrazione della validazione"),
    "x": ("Mean predicted probability", "Probabilità prevista media"),
    "y": ("Observed fraction", "Frazione osservata"),
    "diagonal": ("Perfect calibration", "Calibrazione perfetta"),
    "missing": ("The calibration sheet of the validation is missing or has other columns.",
                "Il foglio di calibrazione della validazione manca o ha altre colonne."),
    "empty": ("No bin has rows: there is nothing to draw.", "Nessuna fascia ha righe: non c'è niente da disegnare."),
}
for key, (en, it) in _GRAPH.items():
    EN[f"mnlval.graph.{key}"] = en
    IT[f"mnlval.graph.{key}"] = it


def _check():
    missing = sorted(set(EN) - set(IT))
    if missing:
        raise RuntimeError("Italian text missing for: " + ", ".join(missing))


_check()
