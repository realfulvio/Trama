"""Calendar heat map: English/Italian captions, UI strings and engine messages.

``analisi.interface_catalog`` merges ``CAPTIONS`` and ``MESSAGES`` at the end of its own.
Recipe keys and result column names stay English in every language.
"""

CAPTIONS = {
    "Calendar heat map": "Mappa di calore a calendario",
    "Dates": "Date",
    "First day": "Primo giorno",
    "Last day": "Ultimo giorno",
    "Daily value": "Valore giornaliero",
    "Sequential palette": "Tavolozza sequenziale",
    "Color bar label": "Etichetta della barra colore",
}

CHOICE_KEYS = {
    "Sum": "calendar_heatmap.choice.sum",
    "Mean": "calendar_heatmap.choice.mean",
    "Count": "calendar_heatmap.choice.count",
}

TAB_KEYS = {
    "Data": "calendar_heatmap.tab.data",
    "Options": "calendar_heatmap.tab.options",
}

LABEL_KEYS = {
    "Dates": "calendar_heatmap.field.dates",
    "Values": "calendar_heatmap.field.values",
    "Row label": "calendar_heatmap.field.row_id",
    "First day": "calendar_heatmap.field.first",
    "Last day": "calendar_heatmap.field.last",
    "Daily value": "calendar_heatmap.field.summary",
    "Sequential palette": "calendar_heatmap.field.palette",
    "Color bar label": "calendar_heatmap.field.units",
}

_E = "calendar_heatmap.error."

_WEEKDAYS = (("Monday", "lunedì", "Mon", "Lun"), ("Tuesday", "martedì", "Tue", "Mar"),
             ("Wednesday", "mercoledì", "Wed", "Mer"), ("Thursday", "giovedì", "Thu", "Gio"),
             ("Friday", "venerdì", "Fri", "Ven"), ("Saturday", "sabato", "Sat", "Sab"),
             ("Sunday", "domenica", "Sun", "Dom"))
_MONTHS = (("January", "gennaio", "Jan", "Gen"), ("February", "febbraio", "Feb", "Feb"),
           ("March", "marzo", "Mar", "Mar"), ("April", "aprile", "Apr", "Apr"), ("May", "maggio", "May", "Mag"),
           ("June", "giugno", "Jun", "Giu"), ("July", "luglio", "Jul", "Lug"),
           ("August", "agosto", "Aug", "Ago"), ("September", "settembre", "Sep", "Set"),
           ("October", "ottobre", "Oct", "Ott"), ("November", "novembre", "Nov", "Nov"),
           ("December", "dicembre", "Dec", "Dic"))

MESSAGES = {
    "calendar_heatmap.menu": ("Calendar heat map…", "Mappa di calore a calendario…"),
    "calendar_heatmap.tab.data": ("Data", "Dati"),
    "calendar_heatmap.tab.options": ("Display", "Visualizzazione"),
    "calendar_heatmap.field.dates": ("Dates", "Date"),
    "calendar_heatmap.field.values": ("Values", "Valori"),
    "calendar_heatmap.field.row_id": ("Row label (optional)", "Etichetta di riga (facoltativa)"),
    "calendar_heatmap.field.first": ("First day", "Primo giorno"),
    "calendar_heatmap.field.last": ("Last day", "Ultimo giorno"),
    "calendar_heatmap.field.summary": ("Value of a day with several rows", "Valore di un giorno con più righe"),
    "calendar_heatmap.field.palette": ("Palette for values of one sign", "Tavolozza per valori di un solo segno"),
    "calendar_heatmap.field.units": ("Color bar label (units)", "Etichetta della barra colore (unità)"),
    "calendar_heatmap.choice.sum": ("Sum", "Somma"),
    "calendar_heatmap.choice.mean": ("Mean", "Media"),
    "calendar_heatmap.choice.count": ("Count", "Conteggio"),
    "calendar_heatmap.summary.sum": ("Sum", "Somma"),
    "calendar_heatmap.summary.mean": ("Mean", "Media"),
    "calendar_heatmap.summary.count": ("Count", "Conteggio"),
    "calendar_heatmap.note.data": (
        "Dates are read from date values or from YYYY-MM-DD text; other spellings are never guessed. The range "
        "includes both days and may cover at most five calendar years. Leave a day blank to use the first or last "
        "valid date. Rows with an excluded, missing, invalid or non-finite cell are listed in Skipped rows.",
        "Le date si leggono da valori data o da testo AAAA-MM-GG; altre scritture non vengono mai indovinate. "
        "L’intervallo comprende entrambi i giorni e copre al massimo cinque anni civili. Lascia vuoto un giorno per "
        "usare la prima o l’ultima data valida. Le righe con una cella esclusa, mancante, non valida o non finita "
        "sono elencate in Righe scartate.",
    ),
    "calendar_heatmap.note.options": (
        "Sum, Mean and Count use the finite values of each day. One sign uses the palette chosen here; values of both "
        "signs use Blue–red centred on zero. Changing these options reuses the daily totals.",
        "Somma, Media e Conteggio usano i valori finiti di ogni giorno. Un solo segno usa la tavolozza scelta qui; "
        "valori di entrambi i segni usano Blu–rosso centrata sullo zero. Cambiare queste opzioni riusa i totali "
        "giornalieri.",
    ),
    "calendar_heatmap.graph.title": ("Calendar heat map: {summary} of {values}",
                                     "Mappa di calore a calendario: {summary} di {values}"),
    "calendar_heatmap.legend.no_data": ("No data", "Nessun dato"),
    "calendar_heatmap.legend.outside": ("Outside the date range", "Fuori dall’intervallo"),
    "calendar_heatmap.legend.default_units": ("{summary} of {values}", "{summary} di {values}"),
    "calendar_heatmap.scale.sequential": ("sequential scale", "scala sequenziale"),
    "calendar_heatmap.scale.diverging": ("diverging scale centred on zero", "scala divergente centrata sullo zero"),
    "calendar_heatmap.scale.none": ("no color scale", "nessuna scala colore"),
    "calendar_heatmap.note": (
        "{with_data} of {days} days with data · {skipped} skipped rows · {scale}",
        "{with_data} giorni con dati su {days} · {skipped} righe scartate · {scale}",
    ),
    "calendar_heatmap.day.value": (
        "{date} ({weekday}) · {summary} = {value} · N = {n} · rows: {rows}",
        "{date} ({weekday}) · {summary} = {value} · N = {n} · righe: {rows}",
    ),
    "calendar_heatmap.day.empty": ("{date} ({weekday}) · no data · N = 0", "{date} ({weekday}) · nessun dato · N = 0"),
    "calendar_heatmap.a11y.summary": (
        "Calendar heat map from {first} to {last}: {with_data} of {days} days with data, {skipped} skipped rows. "
        "Use the arrow keys to move between days and Enter to show the rows of a day.",
        "Mappa di calore a calendario dal {first} al {last}: {with_data} giorni con dati su {days}, {skipped} righe "
        "scartate. Usa le frecce per spostarti tra i giorni e Invio per mostrare le righe di un giorno.",
    ),
    "calendar_heatmap.placeholder.day": ("YYYY-MM-DD; blank = first or last valid date", "AAAA-MM-GG; vuoto = prima o ultima data valida"),
    "calendar_heatmap.a11y.name": ("Calendar heat map", "Mappa di calore a calendario"),
    "calendar_heatmap.select.hint": (
        "Point at a day or click the graph and use the arrow keys (Up/Down one day, Left/Right one week). "
        "Enter shows the rows of the day in the worksheet.",
        "Punta un giorno oppure fai clic sul grafico e usa le frecce (Su/Giù un giorno, Sinistra/Destra una "
        "settimana). Invio mostra le righe del giorno nel foglio.",
    ),
    "calendar_heatmap.select.show_rows": ("Show rows in worksheet", "Mostra righe nel foglio"),
    "calendar_heatmap.select.no_selection": ("Select a day with data first.", "Seleziona prima un giorno con dati."),
    "calendar_heatmap.select.no_rows": ("{date} has no rows in the calendar.", "Il {date} non ha righe nel calendario."),
    "calendar_heatmap.select.sheet_missing": ("The source worksheet is not available.",
                                              "Il foglio dati di origine non è disponibile."),
    "calendar_heatmap.select.stale": (
        "The worksheet changed after the calculation: recalculate the graph first.",
        "Il foglio è cambiato dopo il calcolo: ricalcola prima il grafico.",
    ),
    "calendar_heatmap.select.rows_missing": ("The rows of this day are no longer in {sheet}.",
                                             "Le righe di questo giorno non sono più in {sheet}."),
    "calendar_heatmap.select.rows_hidden": ("The rows of this day are hidden by the row filter of {sheet}.",
                                            "Le righe di questo giorno sono nascoste dal filtro righe di {sheet}."),
    "calendar_heatmap.select.done_one": ("{date}: row {row} selected in {sheet}.",
                                         "{date}: selezionata la riga {row} in {sheet}."),
    "calendar_heatmap.select.done": ("{date}: {count} rows selected in {sheet}.",
                                     "{date}: selezionate {count} righe in {sheet}."),
    "calendar_heatmap.select.done_hidden": (
        "{date}: {count} rows selected in {sheet}; {hidden} hidden by the row filter.",
        "{date}: selezionate {count} righe in {sheet}; {hidden} nascoste dal filtro righe.",
    ),
    "calendar_heatmap.table.Days": ("Days", "Giorni"),
    "calendar_heatmap.table.Skipped rows": ("Skipped rows", "Righe scartate"),
    "calendar_heatmap.table.Settings": ("Settings", "Impostazioni"),
    "calendar_heatmap.header.Date": ("Date", "Data"),
    "calendar_heatmap.header.Weekday": ("Weekday", "Giorno della settimana"),
    "calendar_heatmap.header.Value": ("Value", "Valore"),
    "calendar_heatmap.header.Sum": ("Sum", "Somma"),
    "calendar_heatmap.header.Mean": ("Mean", "Media"),
    "calendar_heatmap.header.N": ("N", "N"),
    "calendar_heatmap.header.Source rows": ("Source rows", "Righe sorgenti"),
    "calendar_heatmap.header.Row labels": ("Row labels", "Etichette di riga"),
    "calendar_heatmap.header.Source row": ("Source row", "Riga sorgente"),
    "calendar_heatmap.header.Row label": ("Row label", "Etichetta di riga"),
    "calendar_heatmap.header.Column": ("Column", "Colonna"),
    "calendar_heatmap.header.Reason": ("Reason", "Motivo"),
    "calendar_heatmap.reason.Excluded cell": ("Excluded cell", "Cella esclusa"),
    "calendar_heatmap.reason.Missing date": ("Missing date", "Data mancante"),
    "calendar_heatmap.reason.Invalid date": ("Invalid date", "Data non valida"),
    "calendar_heatmap.reason.Outside the date range": ("Outside the date range", "Fuori dall’intervallo"),
    "calendar_heatmap.reason.Missing value": ("Missing value", "Valore mancante"),
    "calendar_heatmap.reason.Invalid value": ("Invalid value", "Valore non numerico"),
    "calendar_heatmap.reason.Non-finite value": ("Non-finite value", "Valore non finito"),
    # Validation errors
    _E + "unique_columns": ("Worksheet column names must be unique.",
                            "I nomi delle colonne del foglio devono essere univoci."),
    _E + "choose_dates": ("Choose the column with the dates.", "Scegli la colonna con le date."),
    _E + "choose_values": ("Choose the column with the values.", "Scegli la colonna con i valori."),
    _E + "unknown_column": ('Column "{name}" is not in the worksheet.', "La colonna «{name}» non è nel foglio dati."),
    _E + "same_column": ("Choose different columns for Dates and Values.",
                         "Scegli colonne diverse per Date e Valori."),
    _E + "bad_summary": ("Value of a day must be Sum, Mean or Count.",
                         "Valore di un giorno deve essere Somma, Media o Conteggio."),
    _E + "bad_palette": ("Choose one of the listed palettes.", "Scegli una delle tavolozze elencate."),
    _E + "bad_units": ("The color bar label must be text.", "L’etichetta della barra colore deve essere testo."),
    _E + "bad_day": ('"{value}" is not a valid day: write it as YYYY-MM-DD.',
                     "«{value}» non è un giorno valido: scrivilo come AAAA-MM-GG."),
    _E + "no_dates": (
        "No row has a valid date: write the first and last day or check the Dates column.",
        "Nessuna riga ha una data valida: scrivi il primo e l’ultimo giorno o controlla la colonna Date.",
    ),
    _E + "empty_range": ("The range is empty: the first day {first} comes after the last day {last}.",
                         "L’intervallo è vuoto: il primo giorno {first} viene dopo l’ultimo giorno {last}."),
    _E + "too_many_years": (
        "The range from {first} to {last} covers {years} calendar years; a calendar shows at most {max}.",
        "L’intervallo dal {first} al {last} copre {years} anni civili; un calendario ne mostra al massimo {max}.",
    ),
}

for _index, (_en, _it, _en_short, _it_short) in enumerate(_WEEKDAYS):
    MESSAGES[f"calendar_heatmap.weekday.{_index}"] = (_en, _it)
    MESSAGES[f"calendar_heatmap.weekday_short.{_index}"] = (_en_short, _it_short)
    MESSAGES[f"calendar_heatmap.weekday_name.{_en}"] = (_en, _it)
for _index, (_en, _it, _en_short, _it_short) in enumerate(_MONTHS, 1):
    MESSAGES[f"calendar_heatmap.month.{_index}"] = (_en, _it)
    MESSAGES[f"calendar_heatmap.month_short.{_index}"] = (_en_short, _it_short)
