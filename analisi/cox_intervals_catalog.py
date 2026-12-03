"""Captions, result labels and messages of the Cox regression on intervals (start, stop], in English and Italian.

The English ``coxint.error.`` entries are the exact messages raised by ``cox_intervals`` (placeholders in braces). The
recipes keep the English canonical field names and choices, so nothing here reaches a calculation.
"""

EN = {
    # Fields and choices of the dialog.
    "coxint.field.format": "Time format",
    "coxint.field.subject": "Subject ID",
    "coxint.field.start": "Start",
    "coxint.field.stop": "Stop",
    "coxint.field.time": "Time",
    "coxint.field.variance": "Standard errors",
    "coxint.choice.single": "Single time",
    "coxint.choice.intervals": "Intervals (start, stop]",
    "coxint.choice.model": "Model-based",
    "coxint.choice.robust": "Robust (subject clusters)",
    "coxint.limits": "Each row is an interval (start, stop] of one subject; covariates are constant inside it and may "
                     "change between the intervals of a subject. Only the last interval of a subject may end with the "
                     "event. Exact ties, survival profiles, residuals, Schoenfeld and Cox–Snell diagnostics and the "
                     "proportional hazards test are not available for intervals.",
    # Engine messages.
    "coxint.error.ties": "Intervals (start, stop] use Efron or Breslow ties. Exact (conditional) ties are not "
                         "available for intervals.",
    "coxint.error.variance": "Choose model-based or robust standard errors.",
    "coxint.error.output": "{output} is not available for intervals (start, stop]. Turn it off or choose Single time.",
    "coxint.error.graph": "Intervals (start, stop] draw no graph. Set {field} to Automatic.",
    "coxint.error.single_robust": "Robust standard errors need Intervals (start, stop] with a Subject ID column.",
    "coxint.error.subject": "Choose the Subject ID column.",
    "coxint.error.start": "Choose the Start column.",
    "coxint.error.missing": "Choose an existing column for {field}.",
    "coxint.error.same": "{field} and {other} must be different columns.",
    "coxint.error.predictors": "Choose predictors and identify any categorical predictors from that list.",
    "coxint.error.predictor_missing": "Column \"{column}\" is not in the worksheet.",
    "coxint.error.predictor_role": "The {field} column cannot also be a predictor.",
    "coxint.error.strata_role": "The Strata column cannot also be the {field} column.",
    "coxint.error.no_subject": "Row {row}: the Subject ID cell is {state}, so the interval has no subject. Include the "
                               "cell (exclude another cell of the row to leave the subject out) or delete the row.",
    "coxint.error.invalid_bound": "Subject \"{subject}\": row {rows} has {value} in \"{column}\", which is not a "
                                  "finite number.",
    "coxint.error.negative_start": "Subject \"{subject}\": row {rows} starts before 0. Intervals need 0 <= start < "
                                   "stop.",
    "coxint.error.empty_interval": "Subject \"{subject}\": row {rows} is an empty interval (start >= stop). Intervals "
                                   "need 0 <= start < stop.",
    "coxint.error.overlap": "Subject \"{subject}\": the intervals of rows {rows} overlap. The intervals of a subject "
                            "must not overlap.",
    "coxint.error.event_not_last": "Subject \"{subject}\": row {rows} has the event but is not the last interval of "
                                   "the subject. Only the last interval may end with the event.",
    "coxint.error.stratum_changes": "Subject \"{subject}\": the stratum changes between rows {rows}. A subject keeps "
                                    "one stratum.",
    "coxint.error.all_excluded": "No interval is complete: every subject was excluded. See the cells named in the "
                                 "error.",
    "coxint.error.events": "Cox regression needs at least two events among the included intervals.",
    "coxint.error.robust": "The robust variance is not finite for these data.",
    "coxint.error.cancelled": "The Cox interval fit was cancelled.",
    # Result sheets.
    "coxint.sheet.Risk sets": "Risk sets",
    "coxint.sheet.Excluded subjects": "Excluded subjects",
    "coxint.sheet.Interval notes": "Interval notes",
    "coxint.header.Time": "Time",
    "coxint.header.At risk": "At risk",
    "coxint.header.Events": "Events",
    "coxint.header.Baseline hazard increment": "Baseline hazard increment",
    "coxint.header.Baseline cumulative hazard": "Baseline cumulative hazard",
    "coxint.header.Stratum": "Stratum",
    "coxint.header.Subject": "Subject",
    "coxint.header.Subjects": "Subjects",
    "coxint.header.Intervals": "Intervals",
    "coxint.header.Status": "Status",
    "coxint.header.Source rows": "Source rows",
    "coxint.header.Column": "Column",
    "coxint.header.Problem": "Problem",
    "coxint.header.Topic": "Topic",
    "coxint.header.Note": "Note",
    "coxint.header.Measure": "Measure",
    "coxint.header.Value": "Value",
    "coxint.header.Model SE": "Model SE",
    "coxint.problem.Empty cell": "Empty cell",
    "coxint.problem.Excluded cell": "Excluded cell",
    "coxint.problem.Not a number": "Not a number",
    "coxint.measure.Subjects": "Subjects",
    "coxint.measure.Intervals": "Intervals",
    "coxint.measure.Events": "Events",
    "coxint.measure.Excluded subjects": "Excluded subjects",
    "coxint.measure.Excluded rows": "Excluded rows",
    "coxint.measure.Strata with events": "Strata with events",
    "coxint.measure.Log likelihood (null model)": "Log likelihood (null model)",
    "coxint.measure.Log likelihood": "Log likelihood",
    "coxint.measure.Likelihood ratio χ²": "Likelihood ratio χ²",
    "coxint.measure.Likelihood ratio df": "Likelihood ratio df",
    "coxint.measure.Likelihood ratio p": "Likelihood ratio p",
    "coxint.measure.Iterations": "Iterations",
    "coxint.topic.Ties": "Ties",
    "coxint.topic.Standard errors": "Standard errors",
    "coxint.topic.Risk set": "Risk set",
    "coxint.topic.Baseline hazard": "Baseline hazard",
    "coxint.topic.Gaps": "Gaps",
    "coxint.topic.Not available": "Not available",
    "coxint.note.robust": "Robust sandwich clustered by subject; the tests and the intervals use it.",
    "coxint.note.model": "Model-based (inverse of the information).",
    "coxint.note.risk": "An interval (start, stop] is at risk at t when start < t <= stop: a subject entering at t is "
                        "not at risk at t.",
    "coxint.note.baseline": "Cumulative hazard at {reference}; predictors not centred.",
    "coxint.note.gaps": "{count} subjects have gaps between intervals and are not at risk during them: {subjects}.",
    "coxint.note.no_gaps": "No gaps between the intervals of a subject.",
    "coxint.note.unavailable": "Exact ties, survival profiles, residuals, Schoenfeld and Cox–Snell diagnostics and the "
                               "proportional hazards test are not available for intervals.",
    "coxint.status.estimated": "Contributes to the fit",
    "coxint.status.no_events": "No events: no baseline hazard, no contribution",
}

IT = {
    "coxint.field.format": "Formato del tempo",
    "coxint.field.subject": "ID soggetto",
    "coxint.field.start": "Inizio",
    "coxint.field.stop": "Fine",
    "coxint.field.time": "Tempo",
    "coxint.field.variance": "Errori standard",
    "coxint.choice.single": "Tempo singolo",
    "coxint.choice.intervals": "Intervalli (inizio, fine]",
    "coxint.choice.model": "Del modello",
    "coxint.choice.robust": "Robusti (cluster per soggetto)",
    "coxint.limits": "Ogni riga è un intervallo (inizio, fine] di un soggetto; le covariate sono costanti al suo "
                     "interno e possono cambiare fra gli intervalli dello stesso soggetto. Solo l’ultimo intervallo di "
                     "un soggetto può terminare con l’evento. Pari merito esatti, profili di sopravvivenza, residui, "
                     "diagnostica di Schoenfeld e Cox–Snell e test dei rischi proporzionali non sono disponibili con "
                     "gli intervalli.",
    "coxint.error.ties": "Gli intervalli (inizio, fine] usano i pari merito di Efron o di Breslow. I pari merito "
                         "esatti (condizionali) non sono disponibili con gli intervalli.",
    "coxint.error.variance": "Scegli errori standard del modello o robusti.",
    "coxint.error.output": "{output}: non disponibile con gli intervalli (inizio, fine]. Disattivalo oppure scegli "
                           "Tempo singolo.",
    "coxint.error.graph": "Gli intervalli (inizio, fine] non disegnano grafici. Imposta {field} su Automatico.",
    "coxint.error.single_robust": "Gli errori standard robusti richiedono Intervalli (inizio, fine] con una colonna "
                                  "ID soggetto.",
    "coxint.error.subject": "Scegli la colonna dell’ID soggetto.",
    "coxint.error.start": "Scegli la colonna di inizio.",
    "coxint.error.missing": "Scegli una colonna esistente per {field}.",
    "coxint.error.same": "{field} e {other} devono essere colonne diverse.",
    "coxint.error.predictors": "Scegli i predittori e indica fra questi quelli categoriali.",
    "coxint.error.predictor_missing": "La colonna \"{column}\" non è nel foglio.",
    "coxint.error.predictor_role": "La colonna {field} non può essere anche un predittore.",
    "coxint.error.strata_role": "La colonna degli strati non può essere anche la colonna {field}.",
    "coxint.error.no_subject": "Riga {row}: la cella dell’ID soggetto è {state}, quindi l’intervallo non ha un "
                               "soggetto. Includi la cella (escludi un’altra cella della riga per lasciare fuori il "
                               "soggetto) oppure elimina la riga.",
    "coxint.error.invalid_bound": "Soggetto \"{subject}\": la riga {rows} contiene {value} in \"{column}\", che non è "
                                  "un numero finito.",
    "coxint.error.negative_start": "Soggetto \"{subject}\": la riga {rows} inizia prima di 0. Gli intervalli "
                                   "richiedono 0 <= inizio < fine.",
    "coxint.error.empty_interval": "Soggetto \"{subject}\": la riga {rows} è un intervallo vuoto (inizio >= fine). "
                                   "Gli intervalli richiedono 0 <= inizio < fine.",
    "coxint.error.overlap": "Soggetto \"{subject}\": gli intervalli delle righe {rows} si sovrappongono. Gli "
                            "intervalli di un soggetto non devono sovrapporsi.",
    "coxint.error.event_not_last": "Soggetto \"{subject}\": la riga {rows} ha l’evento ma non è l’ultimo intervallo "
                                   "del soggetto. Solo l’ultimo intervallo può terminare con l’evento.",
    "coxint.error.stratum_changes": "Soggetto \"{subject}\": lo strato cambia fra le righe {rows}. Un soggetto resta "
                                    "in un solo strato.",
    "coxint.error.all_excluded": "Nessun intervallo è completo: tutti i soggetti sono stati esclusi. Vedi le celle "
                                 "indicate nell’errore.",
    "coxint.error.events": "La regressione di Cox richiede almeno due eventi negli intervalli inclusi.",
    "coxint.error.robust": "La varianza robusta non è finita per questi dati.",
    "coxint.error.cancelled": "Il fit di Cox sugli intervalli è stato annullato.",
    "coxint.sheet.Risk sets": "Insiemi a rischio",
    "coxint.sheet.Excluded subjects": "Soggetti esclusi",
    "coxint.sheet.Interval notes": "Note sugli intervalli",
    "coxint.header.Time": "Tempo",
    "coxint.header.At risk": "A rischio",
    "coxint.header.Events": "Eventi",
    "coxint.header.Baseline hazard increment": "Incremento del rischio di base",
    "coxint.header.Baseline cumulative hazard": "Rischio cumulato di base",
    "coxint.header.Stratum": "Strato",
    "coxint.header.Subject": "Soggetto",
    "coxint.header.Subjects": "Soggetti",
    "coxint.header.Intervals": "Intervalli",
    "coxint.header.Status": "Stato",
    "coxint.header.Source rows": "Righe di origine",
    "coxint.header.Column": "Colonna",
    "coxint.header.Problem": "Problema",
    "coxint.header.Topic": "Voce",
    "coxint.header.Note": "Nota",
    "coxint.header.Measure": "Misura",
    "coxint.header.Value": "Valore",
    "coxint.header.Model SE": "ES del modello",
    "coxint.problem.Empty cell": "Cella vuota",
    "coxint.problem.Excluded cell": "Cella esclusa",
    "coxint.problem.Not a number": "Non è un numero",
    "coxint.measure.Subjects": "Soggetti",
    "coxint.measure.Intervals": "Intervalli",
    "coxint.measure.Events": "Eventi",
    "coxint.measure.Excluded subjects": "Soggetti esclusi",
    "coxint.measure.Excluded rows": "Righe escluse",
    "coxint.measure.Strata with events": "Strati con eventi",
    "coxint.measure.Log likelihood (null model)": "Log-verosimiglianza (modello nullo)",
    "coxint.measure.Log likelihood": "Log-verosimiglianza",
    "coxint.measure.Likelihood ratio χ²": "χ² del rapporto di verosimiglianza",
    "coxint.measure.Likelihood ratio df": "Gdl del rapporto di verosimiglianza",
    "coxint.measure.Likelihood ratio p": "p del rapporto di verosimiglianza",
    "coxint.measure.Iterations": "Iterazioni",
    "coxint.topic.Ties": "Pari merito",
    "coxint.topic.Standard errors": "Errori standard",
    "coxint.topic.Risk set": "Insieme a rischio",
    "coxint.topic.Baseline hazard": "Rischio di base",
    "coxint.topic.Gaps": "Lacune",
    "coxint.topic.Not available": "Non disponibile",
    "coxint.note.robust": "Sandwich robusto con cluster per soggetto; test e intervalli lo usano.",
    "coxint.note.model": "Del modello (inversa dell’informazione).",
    "coxint.note.risk": "Un intervallo (inizio, fine] è a rischio al tempo t se inizio < t <= fine: un soggetto che "
                        "entra al tempo t non è a rischio in t.",
    "coxint.note.baseline": "Rischio cumulato con {reference}; predittori non centrati.",
    "coxint.note.gaps": "{count} soggetti hanno lacune fra gli intervalli e non sono a rischio durante le lacune: "
                        "{subjects}.",
    "coxint.note.no_gaps": "Nessuna lacuna fra gli intervalli di un soggetto.",
    "coxint.note.unavailable": "Pari merito esatti, profili di sopravvivenza, residui, diagnostica di Schoenfeld e "
                               "Cox–Snell e test dei rischi proporzionali non sono disponibili con gli intervalli.",
    "coxint.status.estimated": "Contribuisce alla stima",
    "coxint.status.no_events": "Nessun evento: nessun rischio di base, nessun contributo",
}

# Field name -> catalog key, and recipe choice -> catalog key, as the classic dialog reads them.
LABEL_KEYS = {"Time format": "coxint.field.format", "Subject ID": "coxint.field.subject",
              "Start": "coxint.field.start", "Standard errors": "coxint.field.variance"}
CHOICE_KEYS = {"Single time": "coxint.choice.single", "Intervals (start, stop]": "coxint.choice.intervals",
               "Model-based": "coxint.choice.model", "Robust (subject clusters)": "coxint.choice.robust"}
