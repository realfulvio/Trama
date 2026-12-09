"""English and Italian text of the Shewhart control charts: captions, notes, sheets, headers, words and messages.

A leaf module (it imports nothing from Trama), so the engine takes its messages from here and ``i18n`` merges the
catalogs without a cycle. The engine raises the English text; ``translate_message`` with the prefix ``spc.error.``
shows it in the active language. ``{field}`` is a canonical field name (the dialog shows its caption); every other
placeholder is a worksheet value or a number copied literally. Recipes, sheets and columns stay English.
"""

INTERFACE = {
    "method": ("Shewhart control charts", "Carte di controllo di Shewhart"),
    "menu": ("Control charts…", "Carte di controllo…"),
    "tab.data": ("Data", "Dati"),
    "tab.options": ("Options", "Opzioni"),
    "field.chart": ("Chart", "Carta"),
    "field.values": ("Measurement", "Misura"),
    "field.phase": ("Phase column", "Colonna della fase"),
    "field.reference": ("Reference phase", "Fase di riferimento"),
    "field.monitoring": ("Monitoring phase", "Fase di monitoraggio"),
    "field.order": ("Order", "Ordine"),
    "field.id": ("Row identifier (optional)", "Identificativo di riga (facoltativo)"),
    "field.subgroup": ("Subgroup", "Sottogruppo"),
    "field.size": ("Subgroup size n", "Numerosità del sottogruppo n"),
    "field.rule8": ("Flag the 8th consecutive point on one side of the center line",
                    "Segnala l’ottavo punto consecutivo dallo stesso lato della linea centrale"),
    "name.id": ("Row identifier", "Identificativo di riga"),
    "name.rule8": ("Eight on one side", "Otto dallo stesso lato"),
    "choice.imr": ("Individuals and moving range (I–MR)", "Valori individuali e range mobile (I–MR)"),
    "choice.xbar": ("Subgroup mean and range (X̄–R)", "Media e range per sottogruppi (X̄–R)"),
    "choice.sheet_order": ("Worksheet order", "Ordine del foglio"),
    "caption.none": ("None", "Nessuno"),
    "caption.missing_column": ("{column} (missing)", "{column} (mancante)"),
    "caption.missing_level": ("{level} (not in the column)", "{level} (non presente nella colonna)"),
    "note.data": (
        "One point per row (I–MR) or per subgroup (X̄–R), in worksheet order or ascending by the chosen column "
        "(worksheet order on ties). Every reference row must come before every monitoring row. Blank, excluded, "
        "non-numeric or non-finite values leave a gap in the sequence: nothing is interpolated and nothing in the "
        "worksheet changes.",
        "Un punto per riga (I–MR) o per sottogruppo (X̄–R), nell’ordine del foglio o crescente per la colonna scelta "
        "(ordine del foglio a parità). Ogni riga di riferimento deve precedere ogni riga di monitoraggio. Valori "
        "vuoti, esclusi, non numerici o non finiti lasciano una lacuna nella sequenza: nulla viene interpolato e il "
        "foglio non viene modificato."),
    "note.subgroup": (
        "Each subgroup is one contiguous block of rows of one phase. Only complete reference subgroups (n valid "
        "values out of n) estimate the limits; an incomplete subgroup keeps its place as a gap.",
        "Ogni sottogruppo è un blocco contiguo di righe della stessa fase. Solo i sottogruppi di riferimento completi "
        "(n valori validi su n) stimano i limiti; un sottogruppo incompleto resta al suo posto come lacuna."),
    "note.limits": (
        "Control limits are estimated from the reference phase only, at three sigma: I–MR uses the mean and the "
        "mean moving range of two observations (d2 = 1.128, D3 = 0, D4 = 3.267); X̄–R uses the grand mean and the "
        "mean range with the tabulated A2, D3 and D4. They describe the variation of the reference and are not "
        "specification limits.",
        "I limiti di controllo sono stimati solo dalla fase di riferimento, a tre sigma: la I–MR usa la media e la "
        "media dei range mobili di due osservazioni (d2 = 1,128, D3 = 0, D4 = 3,267); la X̄–R usa la media generale "
        "e il range medio con A2, D3 e D4 tabulati. Descrivono la variabilità del riferimento e non sono limiti di "
        "specifica."),
    "note.rules": (
        "A point is a signal when it is strictly beyond a control limit; a point on the limit is not. The optional "
        "rule flags the 8th consecutive value (or mean) on the same side of the center line; the count restarts at "
        "a value equal to the center, at a gap and at the change of phase. Signals never remove or change data.",
        "Un punto è un segnale quando è strettamente oltre un limite di controllo; un punto sul limite non lo è. La "
        "regola facoltativa segnala l’ottavo valore (o media) consecutivo dallo stesso lato della linea centrale; il "
        "conteggio riparte da un valore uguale al centro, da una lacuna e dal cambio di fase. I segnali non "
        "eliminano né modificano alcun dato."),
    "graph.values_imr": ("Individuals chart", "Carta dei valori individuali"),
    "graph.dispersion_imr": ("Moving range chart", "Carta del range mobile"),
    "graph.values_xbar": ("Subgroup means chart (X̄)", "Carta delle medie dei sottogruppi (X̄)"),
    "graph.dispersion_xbar": ("Subgroup ranges chart (R)", "Carta dei range dei sottogruppi (R)"),
    "graph.sheet_xbar_values": ("Subgroup means chart", "Carta delle medie dei sottogruppi"),
    "graph.sheet_xbar_ranges": ("Subgroup ranges chart", "Carta dei range dei sottogruppi"),
    "graph.values_generic": ("Control chart: values", "Carta di controllo: valori"),
    "graph.dispersion_generic": ("Control chart: dispersion", "Carta di controllo: dispersione"),
    "graph.x_observation": ("Observation (sequence order)", "Osservazione (ordine della sequenza)"),
    "graph.x_subgroup": ("Subgroup (sequence order)", "Sottogruppo (ordine della sequenza)"),
    "graph.y_values": ("Individual value", "Valore individuale"),
    "graph.y_moving_range": ("Moving range", "Range mobile"),
    "graph.y_mean": ("Subgroup mean", "Media del sottogruppo"),
    "graph.y_range": ("Subgroup range", "Range del sottogruppo"),
    "graph.center": ("Center line", "Linea centrale"),
    "graph.ucl": ("UCL", "LSC"),
    "graph.lcl": ("LCL", "LIC"),
    "graph.points": ("In control", "Sotto controllo"),
    "graph.beyond": ("Beyond a limit (□)", "Oltre un limite (□)"),
    "graph.run": ("8th on one side (▲)", "Ottavo dallo stesso lato (▲)"),
    "graph.gap": ("Gap (×)", "Lacuna (×)"),
    "graph.phase": ("Change of phase", "Cambio di fase"),
    "graph.missing": ("The control chart graph needs the points sheet of its analysis.",
                      "Il grafico della carta di controllo richiede il foglio dei punti della sua analisi."),
    "select.show_rows": ("Show source rows", "Mostra righe sorgenti"),
    "select.hint": ("Click a point to select it; double-click or Show source rows selects its worksheet rows.",
                    "Fai clic su un punto per selezionarlo; il doppio clic o Mostra righe sorgenti seleziona le righe "
                    "del foglio."),
    "select.none": ("Select a point of the chart first.", "Seleziona prima un punto della carta."),
    "select.point": ("Point {position} · {point} · rows {rows} · {status}",
                     "Punto {position} · {point} · righe {rows} · {status}"),
    "select.done": ("Source rows of point {position} selected in {sheet}: {count}.",
                    "Righe sorgenti del punto {position} selezionate in {sheet}: {count}."),
    "select.stale": ("The chart is out of date: recalculate it before opening its rows.",
                     "La carta non è aggiornata: ricalcolala prima di aprire le righe."),
    "select.missing": ("The source rows of this point are no longer in {sheet}.",
                       "Le righe sorgenti di questo punto non sono più in {sheet}."),
    "select.hidden": ("The source rows of this point are hidden by the row filter.",
                      "Le righe sorgenti di questo punto sono nascoste dal filtro delle righe."),
    "select.no_source": ("Select a row with a position or a source row first.",
                         "Seleziona prima una riga con una posizione o una riga sorgente."),
    "status.ok": ("in control", "sotto controllo"),
    "status.signal": ("signal", "segnale"),
    "status.gap": ("gap", "lacuna"),
    "notice.zero": (
        "The reference has zero variability: the control limits coincide with the center line, so every value "
        "different from it is a signal. No other estimate of the dispersion is used.",
        "Il riferimento ha variabilità nulla: i limiti di controllo coincidono con la linea centrale, quindi ogni "
        "valore diverso è un segnale. Non viene usata nessun’altra stima della dispersione."),
}

ERRORS = {
    "column": ("Choose the column for {field}.", "Scegli la colonna per {field}."),
    "exists": ("The column {name} chosen for {field} is not in the worksheet.",
               "La colonna {name} scelta per {field} non è nel foglio."),
    "unique": ("The worksheet has more than one column named {name}.",
               "Il foglio ha più di una colonna chiamata {name}."),
    "reused": ("{name} is already used by another field: choose a different column for {field}.",
               "{name} è già usata da un altro campo: scegli una colonna diversa per {field}."),
    "choice": ("Choose a valid option for {field}.", "Scegli un’opzione valida per {field}."),
    "flag": ("{field} must be on or off.", "{field} deve essere attivo o spento."),
    "level": ("Choose the level of {field} among the values of the phase column.",
              "Scegli il livello di {field} fra i valori della colonna della fase."),
    "level_missing": ("The level {level} chosen for {field} is not in the column {column}.",
                      "Il livello {level} scelto per {field} non è nella colonna {column}."),
    "same_level": ("The reference and monitoring phases must be two different levels.",
                   "Le fasi di riferimento e di monitoraggio devono essere due livelli diversi."),
    "order_kind": ("The order column {name} must hold numbers or dates.",
                   "La colonna d’ordine {name} deve contenere numeri o date."),
    "size": ("The subgroup size n must be a whole number from 2 to 10.",
             "La numerosità del sottogruppo n deve essere un intero da 2 a 10."),
    "no_reference": ("No row of the reference phase {level} is in the sequence.",
                     "Nessuna riga della fase di riferimento {level} è nella sequenza."),
    "not_contiguous": ("Every reference row must precede the monitoring rows: worksheet row {row} ({reference}) "
                       "comes after worksheet row {first} ({monitoring}).",
                       "Ogni riga di riferimento deve precedere le righe di monitoraggio: la riga {row} del foglio "
                       "({reference}) viene dopo la riga {first} ({monitoring})."),
    "group_phases": ("The subgroup {group} has rows of both phases (worksheet rows {rows}).",
                     "Il sottogruppo {group} ha righe di entrambe le fasi (righe del foglio {rows})."),
    "group_split": ("The subgroup {group} appears in two separate stretches of the sequence (worksheet rows {first} "
                    "and {row}).",
                    "Il sottogruppo {group} compare in due tratti separati della sequenza (righe del foglio {first} e "
                    "{row})."),
    "imr_limits": ("The limits cannot be estimated: the reference has {count} valid moving ranges and needs at least "
                   "2 (three consecutive valid values in the reference).",
                   "I limiti non sono stimabili: il riferimento ha {count} range mobili validi e ne servono almeno 2 "
                   "(tre valori validi consecutivi nel riferimento)."),
    "xbar_limits": ("The limits cannot be estimated: the reference has {count} complete subgroups of size {size} "
                    "and needs at least 2.",
                    "I limiti non sono stimabili: il riferimento ha {count} sottogruppi completi di numerosità {size} "
                    "e ne servono almeno 2."),
    "rows": ("Control charts read up to {limit} rows; this worksheet has {count}.",
             "Le carte di controllo leggono fino a {limit} righe; questo foglio ne ha {count}."),
}

SHEETS = {
    "Control chart statistics": ("Statistics", "Statistiche"),
    "Control chart limits": ("Limits", "Limiti"),
    "Control chart signals": ("Signals", "Segnali"),
    "Control chart omitted rows": ("Omitted rows", "Righe omesse"),
    "Control chart points": ("Points", "Punti"),
    "Control chart settings": ("Settings", "Impostazioni"),
}

HEADERS = {
    "Statistic": ("Statistic", "Statistica"), "Value": ("Value", "Valore"),
    "Position": ("Position", "Posizione"), "Phase": ("Phase", "Fase"), "Phase value": ("Phase value", "Valore della fase"),
    "Point": ("Point", "Punto"), "Source rows": ("Source rows", "Righe sorgenti"),
    "n expected": ("n expected", "n previsto"), "n valid": ("n valid", "n valido"),
    "Individual value": ("Individual value", "Valore individuale"), "Moving range": ("Moving range", "Range mobile"),
    "Subgroup mean": ("Subgroup mean", "Media del sottogruppo"), "Subgroup range": ("Subgroup range", "Range del sottogruppo"),
    "Center": ("Center", "Centro"), "LCL": ("LCL", "LIC"), "UCL": ("UCL", "LSC"),
    "Dispersion center": ("Dispersion center", "Centro della dispersione"),
    "Dispersion LCL": ("Dispersion LCL", "LIC della dispersione"),
    "Dispersion UCL": ("Dispersion UCL", "LSC della dispersione"),
    "Value signal": ("Value signal", "Segnale sul valore"),
    "Dispersion signal": ("Dispersion signal", "Segnale sulla dispersione"),
    "Eight on one side": ("Eight on one side", "Otto dallo stesso lato"),
    "Status": ("Status", "Stato"), "Chart": ("Chart", "Carta"),
    "Limit": ("Limit", "Limite"), "Rule": ("Rule", "Regola"),
    "Constants": ("Constants", "Costanti"), "Formula": ("Formula", "Formula"),
    "Reference points": ("Reference points", "Punti di riferimento"), "Note": ("Note", "Nota"),
    "Kind": ("Kind", "Tipo"), "Source row": ("Source row", "Riga sorgente"),
    "Row identifier": ("Row identifier", "Identificativo"), "Reason": ("Reason", "Motivo"),
    "Setting": ("Setting", "Impostazione"),
}

# Fixed words of the result tables (phases, charts, rules, states, reasons).
WORDS = {
    "Reference": "Riferimento", "Monitoring": "Monitoraggio",
    "Individuals": "Valori individuali", "Moving range": "Range mobile",
    "Subgroup means": "Medie dei sottogruppi", "Subgroup ranges": "Range dei sottogruppi",
    "Above UCL": "Sopra LSC", "Below LCL": "Sotto LIC",
    "Beyond UCL": "Oltre LSC", "Beyond LCL": "Oltre LIC",
    "8th consecutive point above the center line": "Ottavo punto consecutivo sopra la linea centrale",
    "8th consecutive point below the center line": "Ottavo punto consecutivo sotto la linea centrale",
    "In control": "Sotto controllo", "Signal": "Segnale", "Gap": "Lacuna",
    "Row": "Riga", "Subgroup": "Sottogruppo",
    "missing": "vuota", "excluded": "esclusa", "not a number": "non numerica", "not finite": "non finita",
    "phase missing": "fase vuota", "phase not selected": "fase non scelta",
    "order key missing": "chiave d’ordine vuota", "subgroup missing": "sottogruppo vuoto",
    "outside the sequence": "fuori dalla sequenza",
    "incomplete subgroup": "sottogruppo incompleto", "subgroup larger than n": "sottogruppo più grande di n",
    "no phase": "nessuna fase",
    "Zero variability in the reference: the limits coincide with the center line":
        "Variabilità nulla nel riferimento: i limiti coincidono con la linea centrale",
    "Yes": "Sì", "No": "No", "On": "Sì", "Off": "No",
}

# Names and fixed sentences of the statistics, limits and settings sheets.
SETTINGS = {
    "Chart": "Carta", "Measurement": "Misura", "Phase column": "Colonna della fase",
    "Reference phase": "Fase di riferimento", "Monitoring phase": "Fase di monitoraggio",
    "Order": "Ordine", "Row identifier column": "Colonna dell’identificativo", "None": "Nessuna",
    "Subgroup column": "Colonna del sottogruppo", "Subgroup size n": "Numerosità del sottogruppo n",
    "Worksheet order": "Ordine del foglio",
    "Points": "Punti", "Reference points": "Punti di riferimento", "Monitoring points": "Punti di monitoraggio",
    "Gaps": "Lacune", "Omitted rows": "Righe omesse", "Omitted subgroups": "Sottogruppi omessi",
    "Reference interval": "Intervallo di riferimento", "Monitoring interval": "Intervallo di monitoraggio",
    "Valid reference values": "Valori di riferimento validi",
    "Valid reference moving ranges": "Range mobili di riferimento validi",
    "Complete reference subgroups": "Sottogruppi di riferimento completi",
    "Reference mean": "Media di riferimento", "Mean moving range": "Media dei range mobili",
    "Grand mean": "Media generale", "Mean range": "Range medio",
    "Sigma estimate": "Stima di sigma", "Signals": "Segnali", "Signal points": "Punti con segnale",
    "Limits": "Limiti", "Signal rule": "Regola del segnale", "Eight on one side": "Otto dallo stesso lato",
    "Specification limits": "Limiti di specifica", "Reference": "Riferimento",
    "Estimated from the reference phase only, at three sigma": "Stimati solo dalla fase di riferimento, a tre sigma",
    "A point strictly beyond a control limit; a point on the limit is not a signal":
        "Un punto strettamente oltre un limite di controllo; un punto sul limite non è un segnale",
    "Not used: control limits describe the reference process, they are not specification limits":
        "Non usati: i limiti di controllo descrivono il processo di riferimento, non sono limiti di specifica",
    "positions {first}–{last}": "posizioni {first}–{last}",
    "none": "nessuno",
    "ascending by {column}, worksheet order on ties": "crescente per {column}, ordine del foglio a parità",
}

PREFIX = "spc."
ERROR_PREFIX = PREFIX + "error."
SHEET_PREFIX, HEADER_PREFIX = PREFIX + "sheet.", PREFIX + "header."
MESSAGES = {key: english for key, (english, _) in ERRORS.items()}
TEXT = {key: english for key, (english, _) in INTERFACE.items()}

EN, IT = {}, {}
for _key, (_english, _italian) in INTERFACE.items():
    EN[PREFIX + _key], IT[PREFIX + _key] = _english, _italian
for _key, (_english, _italian) in ERRORS.items():
    EN[ERROR_PREFIX + _key], IT[ERROR_PREFIX + _key] = _english, _italian
for _key, (_english, _italian) in SHEETS.items():
    EN[SHEET_PREFIX + _key], IT[SHEET_PREFIX + _key] = _english, _italian
for _key, (_english, _italian) in HEADERS.items():
    EN[HEADER_PREFIX + _key], IT[HEADER_PREFIX + _key] = _english, _italian
