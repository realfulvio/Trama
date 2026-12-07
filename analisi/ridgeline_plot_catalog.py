"""Ridgeline plot: English/Italian captions, UI strings, and engine messages.

``analisi.interface_catalog`` merges ``CAPTIONS`` and ``MESSAGES`` at import time.
Canonical English option keys/values stay on recipes and internal DataFrames; visible
sheet names, headers, dialog labels, tooltips, and validation errors are localized.
"""

CAPTIONS = {
    "Ridgeline plot": "Densità sovrapposte",
    "Long": "Lungo",
    "Wide": "Largo",
    "Bandwidth mode": "Modalità banda",
    "Automatic": "Automatica",
    "Manual": "Manuale",
    "Bandwidth": "Larghezza di banda",
    "Height": "Altezza",
    "Show median": "Mostra mediana",
    "Group order": "Ordine gruppi",
    "Ridgeline summary": "Riepilogo densità sovrapposte",
    "Ridgeline coordinates": "Coordinate densità sovrapposte",
}

CHOICE_KEYS = {
    "Long": "ridgeline.choice.long",
    "Wide": "ridgeline.choice.wide",
    "Automatic": "ridgeline.choice.automatic",
    "Manual": "ridgeline.choice.manual",
}

_E = "ridgeline.error."
MESSAGES = {
    "ridgeline.menu": ("Ridgeline plot…", "Densità sovrapposte…"),
    "ridgeline.choice.long": ("Long (value + group)", "Lungo (valore + gruppo)"),
    "ridgeline.choice.wide": ("Wide (columns)", "Largo (colonne)"),
    "ridgeline.choice.automatic": ("Automatic", "Automatica"),
    "ridgeline.choice.manual": ("Manual", "Manuale"),
    "graph.inspector.show_kind.ridgeline": ("Show ridgeline curve", "Mostra curva densità"),
    "ridgeline.graph.title": ("Ridgeline plot", "Densità sovrapposte"),
    "ridgeline.axis.value": ("Value", "Valore"),
    "ridgeline.axis.series": ("Group", "Gruppo"),
    "ridgeline.help.caption": ("Note", "Nota"),
    "ridgeline.help.text": (
        "Shared Gaussian kernel density curves with baseline 0 growing upward. "
        "Missing or excluded cells, incomplete rows, and groups with fewer than two observations are omitted from the plot.",
        "Curve di densità gaussiane su griglia condivisa con base 0 crescente verso l’alto. "
        "Celle mancanti o escluse, righe incomplete e gruppi con meno di due osservazioni vengono omessi dal grafico.",
    ),
    "ridgeline.order.up": ("Up", "Su"),
    "ridgeline.order.down": ("Down", "Giù"),
    "ridgeline.order.reverse": ("Reverse", "Inverti"),
    "ridgeline.order.reset": ("Reset", "Ripristina"),
    "ridgeline.order.all": ("Select all", "Seleziona tutte"),
    "ridgeline.order.none": ("Clear", "Deseleziona"),
    "ridgeline.order.note_both": (
        "Worksheet groups changed (new: {added}; missing: {removed}). Update or reset the order.",
        "I gruppi nel foglio sono cambiati (nuovi: {added}; assenti: {removed}). Aggiorna o ripristina l’ordine.",
    ),
    "ridgeline.order.note_added": (
        "New groups appeared in the worksheet ({added}). Update or reset the order.",
        "Nuovi gruppi sono comparsi nel foglio ({added}). Aggiorna o ripristina l’ordine.",
    ),
    "ridgeline.order.note_removed": (
        "Some saved groups disappeared from the worksheet ({removed}). Update or reset the order.",
        "Alcuni gruppi salvati non sono più presenti nel foglio ({removed}). Aggiorna o ripristina l’ordine.",
    ),
    "ridgeline.order.wide_removed": (
        "Some saved columns are no longer in the worksheet ({removed}). Review the selection.",
        "Alcune colonne salvate non sono più nel foglio ({removed}). Controlla la selezione.",
    ),
    "ridgeline.tooltip.group": (
        "{label}\nN = {n}\nMedian = {median}",
        "{label}\nN = {n}\nMediana = {median}",
    ),
    "ridgeline.a11y.summary": (
        "Ridgeline plot with {count} groups on shared grid [{lo}, {hi}].",
        "Grafico delle densità sovrapposte con {count} gruppi su griglia condivisa [{lo}, {hi}].",
    ),
    "ridgeline.a11y.active": (
        "{base} Selected group: {label}, N = {n}, median = {median}.",
        "{base} Gruppo selezionato: {label}, N = {n}, mediana = {median}.",
    ),
    "ridgeline.sheet.summary": ("Ridgeline summary", "Riepilogo densità sovrapposte"),
    "ridgeline.sheet.coordinates": ("Ridgeline coordinates", "Coordinate densità sovrapposte"),
    "ridgeline.sheet.settings": ("Settings", "Impostazioni"),
    "ridgeline.col.group": ("Group", "Gruppo"),
    "ridgeline.col.n": ("N", "N"),
    "ridgeline.col.median": ("Median", "Mediana"),
    "ridgeline.col.bandwidth": ("Bandwidth", "Larghezza di banda"),
    "ridgeline.col.discarded": ("Discarded", "Scartate"),
    "ridgeline.col.plotted": ("Plotted", "Disegnato"),
    "ridgeline.col.note": ("Note", "Nota"),
    "ridgeline.col.index": ("Index", "Indice"),
    "ridgeline.col.x": ("X", "X"),
    "ridgeline.col.density": ("Density", "Densità"),
    "ridgeline.col.baseline": ("Baseline", "Base"),
    "ridgeline.col.y": ("Y", "Y"),
    "ridgeline.bool.yes": ("Yes", "Sì"),
    "ridgeline.bool.no": ("No", "No"),
    "ridgeline.note.omitted": (
        "Fewer than 2 observations (omitted from plot).",
        "Meno di 2 osservazioni (omesso dal grafico).",
    ),
    "ridgeline.note.constant": (
        "Constant values (plotted with manual bandwidth).",
        "Valori costanti (disegnato con banda manuale).",
    ),
    "ridgeline.setting.input": ("Input", "Struttura"),
    "ridgeline.setting.response": ("Response", "Risposta"),
    "ridgeline.setting.group": ("Group", "Gruppo"),
    "ridgeline.setting.variables": ("Variables", "Variabili"),
    "ridgeline.setting.group_order": ("Group order", "Ordine gruppi"),
    "ridgeline.setting.bandwidth_mode": ("Bandwidth mode", "Modalità banda"),
    "ridgeline.setting.bandwidth": ("Bandwidth", "Larghezza di banda"),
    "ridgeline.setting.height": ("Height", "Altezza"),
    "ridgeline.setting.show_median": ("Show median", "Mostra mediana"),
    "ridgeline.setting.drawable_groups": ("Drawable groups", "Gruppi disegnabili"),
    "ridgeline.setting.omitted_groups": ("Omitted groups (< 2 observations)", "Gruppi omessi (< 2 osservazioni)"),
    "ridgeline.setting.observations_used": ("Observations used", "Osservazioni utilizzate"),
    "ridgeline.setting.discarded_total": ("Rows or cells discarded", "Righe o celle scartate"),
    "ridgeline.setting.discarded_response": ("Discarded (missing or non-finite value)", "Scartate (valore mancante o non finito)"),
    "ridgeline.setting.discarded_excluded": ("Discarded (excluded cell)", "Scartate (cella esclusa)"),
    "ridgeline.setting.discarded_group": ("Discarded (missing group label)", "Scartate (etichetta gruppo mancante)"),
    "ridgeline.setting.grid_points": ("Grid points", "Punti griglia"),
    "ridgeline.setting.grid_min": ("Grid minimum", "Minimo griglia"),
    "ridgeline.setting.grid_max": ("Grid maximum", "Massimo griglia"),
    "ridgeline.setting.global_peak": ("Global peak density", "Massimo globale densità"),
    "ridgeline.setting.kernel": ("Kernel", "Kernel"),
    "ridgeline.setting.kernel_value": (
        "Gaussian (standard normal, common bandwidth)",
        "Gaussiano (normale standard, banda comune)",
    ),
    _E + "unique_columns": (
        "Worksheet column names must be unique.",
        "I nomi delle colonne del foglio devono essere univoci.",
    ),
    _E + "input_mode": (
        "Choose a valid Input arrangement (Long or Wide).",
        "Scegli una struttura dei dati valida (Lungo o Largo).",
    ),
    _E + "choose_response": (
        "Choose an existing numeric column for Response.",
        "Scegli una colonna numerica esistente per Risposta.",
    ),
    _E + "choose_group": (
        "Choose an existing categorical column for Group.",
        "Scegli una colonna categoriale esistente per Gruppo.",
    ),
    _E + "distinct_group": (
        "Choose a Group column different from Response.",
        "Scegli una colonna Gruppo diversa da Risposta.",
    ),
    _E + "choose_variables": (
        "Select at least one numeric column in Wide mode.",
        "Seleziona almeno una colonna numerica in modalità Largo.",
    ),
    _E + "missing_variable": (
        "Selected column is missing from the worksheet: {name}.",
        "La colonna selezionata non è più presente nel foglio: {name}.",
    ),
    _E + "duplicate_variable": (
        "Each column can be selected only once: {name}.",
        "Ogni colonna può essere selezionata una sola volta: {name}.",
    ),
    _E + "order_invalid": (
        "Group order must list the categories without duplicates.",
        "L’ordine dei gruppi deve elencare le categorie senza duplicati.",
    ),
    _E + "order_duplicate": (
        "Group order lists a category more than once: {name}.",
        "L’ordine dei gruppi elenca una categoria più di una volta: {name}.",
    ),
    _E + "order_both": (
        "Update Group order: removed ({removed}) and added ({added}).",
        "Aggiorna l’ordine dei gruppi: mancanti ({removed}) e nuovi ({added}).",
    ),
    _E + "order_removed": (
        "Update Group order: category no longer present ({removed}).",
        "Aggiorna l’ordine dei gruppi: categoria non più presente ({removed}).",
    ),
    _E + "order_added": (
        "Update Group order: new category found ({added}).",
        "Aggiorna l’ordine dei gruppi: nuova categoria trovata ({added}).",
    ),
    _E + "bandwidth_mode": (
        "Choose Automatic or Manual for Bandwidth mode.",
        "Scegli Automatica o Manuale per Modalità banda.",
    ),
    _E + "bandwidth_number": (
        "Enter a finite number for Bandwidth.",
        "Inserisci un numero finito per Larghezza di banda.",
    ),
    _E + "bandwidth_positive": (
        "Bandwidth must be finite and greater than zero.",
        "La larghezza di banda deve essere finita e maggiore di zero.",
    ),
    _E + "zero_bandwidth": (
        "Automatic bandwidth is zero because all observations in drawable groups are identical. Enter a positive Manual bandwidth.",
        "La banda automatica vale zero perché tutte le osservazioni dei gruppi disegnabili sono identiche. Inserisci una banda manuale positiva.",
    ),
    _E + "height_number": (
        "Enter a finite number for Height.",
        "Inserisci un numero finito per Altezza.",
    ),
    _E + "height_range": (
        "Height must be between 0.5 and 2.0.",
        "L’altezza deve essere compresa tra 0,5 e 2,0.",
    ),
    _E + "flag": (
        "{field}: choose on or off.",
        "{field}: scegli attivo o disattivo.",
    ),
    _E + "no_drawable_group": (
        "No group has at least two valid finite observations to draw a density curve.",
        "Nessun gruppo ha almeno due osservazioni valide e finite per disegnare una curva di densità.",
    ),
    _E + "too_many_groups": (
        "Plot up to {limit} groups at once.",
        "È possibile disegnare al massimo {limit} gruppi alla volta.",
    ),
    _E + "domain_invalid": (
        "The shared density grid domain is non-finite or collapsed.",
        "Il dominio della griglia di densità condivisa non è finito o è collassato.",
    ),
    _E + "bandwidth_range": (
        "The bandwidth or density is outside the supported numeric range.",
        "La larghezza di banda o la densità supera l’intervallo numerico supportato.",
    ),
    _E + "numeric_range": (
        "The selected values exceed the supported numeric range.",
        "I valori selezionati superano l’intervallo numerico supportato.",
    ),
    _E + "duplicate_group_label": (
        "Two distinct categories share the same display label: {label}.",
        "Due categorie distinte hanno la stessa etichetta visibile: {label}.",
    ),
}
