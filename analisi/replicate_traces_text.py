"""English and Italian text of the XY traces per replicate: captions, notes, sheet, headers, notices and messages.

A leaf module (it imports nothing from Trama), so the engine takes its messages from here and ``i18n`` merges the
catalogs without a cycle. The engine raises the English text; ``translate_message`` with the prefix
``xytraces.error.`` shows it in the active language. ``{field}`` is a canonical field name (the dialog shows its
caption); every other placeholder is a worksheet name or a number copied literally. Recipes, sheets and columns
stay English.
"""

INTERFACE = {
    "method": ("XY traces per replicate", "Tracciati XY per replica"),
    "menu": ("XY traces per replicate…", "Tracciati XY per replica…"),
    "tab.data": ("Data", "Dati"),
    "tab.options": ("Options", "Opzioni"),
    "field.x": ("X column", "Colonna X"),
    "field.replicates": ("Replicate subcolumns", "Sottocolonne delle repliche"),
    "field.draw": ("Draw", "Disegno"),
    "field.hidden": ("Legend entries shown", "Voci della legenda mostrate"),
    "recipe.x_identity": ("X identity", "Identità della colonna X"),
    "recipe.hidden_replicates": ("Hidden replicates", "Repliche nascoste"),
    "recipe.lines": ("Lines, points where isolated", "Linee, punti isolati"),
    "choice.points_and_lines": ("Points and lines", "Punti e linee"),
    "choice.lines": ("Lines, points only where a value is isolated",
                     "Linee, punti solo dove un valore è isolato"),
    "caption.missing": ("{name} (missing)", "{name} (mancante)"),
    "caption.subcolumn": ("{series} · {subcolumn}", "{series} · {subcolumn}"),
    "caption.titled": ("{series} · {subcolumn} — {title}", "{series} · {subcolumn} — {title}"),
    "note.data": (
        "One trace for each checked subcolumn. Points are joined in worksheet row order inside the same subcolumn: "
        "equal X values are kept, nothing is averaged or sorted. A missing or excluded X breaks every trace; a missing "
        "or excluded Y breaks only its own. A point between two breaks is drawn on its own.",
        "Un tracciato per ogni sottocolonna spuntata. I punti sono uniti nell’ordine delle righe del foglio dentro "
        "la stessa sottocolonna: le X uguali restano, nulla viene mediato o riordinato. Una X mancante o esclusa "
        "interrompe tutti i tracciati; una Y mancante o esclusa interrompe solo il suo. Un punto fra due "
        "interruzioni viene disegnato da solo."),
    "note.names": (
        "The list shows the data set and the position of each subcolumn. A title written in the worksheet is only a "
        "label: two subcolumns can share it.",
        "L’elenco mostra la serie e la posizione di ogni sottocolonna. Un titolo scritto nel foglio è solo "
        "un’etichetta: due sottocolonne possono averlo uguale."),
    "note.options": (
        "Each trace keeps the color of its data set and a symbol of its own. Unchecked entries stay in the Replicate "
        "values sheet but are not drawn.",
        "Ogni tracciato tiene il colore della sua serie e un simbolo proprio. Le voci non spuntate restano nel "
        "foglio Valori delle repliche ma non vengono disegnate."),
    "note.unavailable": (
        "XY traces per replicate need an XY worksheet with replicate subcolumns (Y1, Y2, …) of raw values.",
        "I tracciati XY per replica richiedono un foglio XY con sottocolonne di repliche (Y1, Y2, …) di valori "
        "grezzi."),
    "note.summary": (
        "This worksheet holds summary values (mean with SD, SEM or N, or a center with upper and lower limits): "
        "they are not individual replicates, so there is no trace to follow. Enter the replicate values in an XY "
        "worksheet with replicates, or use XY series to plot the summaries.",
        "Questo foglio contiene valori riassuntivi (media con DS, SEM o N, oppure un centro con estremi superiore "
        "e inferiore): non sono repliche singole, quindi non c’è un tracciato da seguire. Inserisci i valori "
        "delle repliche in un foglio XY con repliche, oppure usa Serie XY per tracciare i riassunti."),
    "note.single": (
        "This worksheet has one Y subcolumn per data set. Use XY series for it, or choose an XY worksheet with "
        "replicates.",
        "Questo foglio ha una sola sottocolonna Y per serie. Usa Serie XY, oppure scegli un foglio XY con "
        "repliche."),
}

ERRORS = {
    "not_xy": (
        "XY traces per replicate need an XY worksheet with replicate subcolumns of raw values.",
        "I tracciati XY per replica richiedono un foglio XY con sottocolonne di repliche di valori grezzi."),
    "summary": (
        "This worksheet holds summary values (SD, SEM, N or upper and lower limits), not individual replicates.",
        "Questo foglio contiene valori riassuntivi (DS, SEM, N o estremi superiore e inferiore), non repliche "
        "singole."),
    "recipe": ("The saved settings of this graph are not valid.",
               "Le impostazioni salvate di questo grafico non sono valide."),
    "x_missing": ("The X column {name} is no longer in the worksheet.",
                  "La colonna X {name} non è più nel foglio."),
    "x_choose": ("Choose the X column.", "Scegli la colonna X."),
    "too_few": ("Check at least two replicate subcolumns.", "Spunta almeno due sottocolonne di repliche."),
    "none_left": ("None of the checked subcolumns is in the worksheet any more.",
                  "Nessuna delle sottocolonne spuntate è ancora nel foglio."),
    "not_replicate": ("{name} is not a replicate subcolumn of this worksheet.",
                      "{name} non è una sottocolonna di repliche di questo foglio."),
}

NOTICES = {
    "missing": ("Missing subcolumn: {name}. It was chosen for this graph and is no longer in the worksheet.",
                "Sottocolonna mancante: {name}. Era scelta per questo grafico e non è più nel foglio."),
    "empty": ("None of the chosen replicates has a value that can be drawn.",
              "Nessuna delle repliche scelte ha un valore che si possa disegnare."),
    "log": ("Values that are not greater than 0 cannot be drawn on a logarithmic axis: they break the trace.",
            "I valori non maggiori di 0 non si possono disegnare su un asse logaritmico: interrompono il tracciato."),
}

SHEETS = {"Replicate values": ("Replicate values", "Valori delle repliche")}

HEADERS = {
    "Row": ("Row", "Riga"),
    "Row title": ("Row title", "Titolo di riga"),
    "Series": ("Series", "Serie"),
    "Replicate": ("Replicate", "Replica"),
    "Subcolumn": ("Subcolumn", "Sottocolonna"),
    "Segment": ("Segment", "Tratto"),
    "In graph": ("In graph", "Nel grafico"),
    "Point": ("Point", "Punto"),
}

WORDS = {"yes": ("Yes", "Sì"), "no": ("No", "No")}

PREFIX = "xytraces."
ERROR_PREFIX = PREFIX + "error."
NOTICE_PREFIX = PREFIX + "notice."
SHEET_PREFIX, HEADER_PREFIX = PREFIX + "sheet.", PREFIX + "header."
MESSAGES = {key: english for key, (english, _) in ERRORS.items()}
NOTICE_TEXT = {key: english for key, (english, _) in NOTICES.items()}
TEXT = {key: english for key, (english, _) in INTERFACE.items()}

EN, IT = {}, {}
for _table, _prefix in ((INTERFACE, PREFIX), (ERRORS, ERROR_PREFIX), (NOTICES, NOTICE_PREFIX),
                        (SHEETS, SHEET_PREFIX), (HEADERS, HEADER_PREFIX), (WORDS, PREFIX)):
    for _key, (_english, _italian) in _table.items():
        EN[_prefix + _key], IT[_prefix + _key] = _english, _italian
