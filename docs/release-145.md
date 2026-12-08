# Trama 0.145.0 stabile

## Italiano

- **Salvataggio dei progetti.** Trama riconosce le modifiche apportate a un file `.alab` da un altro programma anche quando dimensione e data non cambiano. Se il disco segnala un errore durante la scrittura, il file precedente viene conservato.
- **Progetti danneggiati.** Trama distingue un file illeggibile, dati interni danneggiati e un formato non supportato e indica come riprovare con una copia valida.
- **Esportazioni.** Un ricalcolo fallito blocca l’esportazione rapida del risultato precedente. Se la scrittura di un CSV o di un foglio Info si interrompe con un errore, il file che era già nella cartella viene conservato.
- **Apertura dei file di testo.** L’apertura diretta di CSV, TSV e TXT applica i limiti durante la lettura. Il riconoscimento degli identificativi con zero iniziale è più rapido e conserva i valori originali.
- **Collegamenti CSV ed Excel.** Il controllo rileva file sostituiti anche a parità di data e dimensione. L’anteprima segnala i valori testuali al posto dei numeri e conserva le celle logiche vuote.
- **Annullamento dei calcoli.** Dopo Annulla, Trama smette di avviare i ricalcoli in coda e interrompe prima Kaplan–Meier e i confronti tra curve.
- **Diagnostica e avvio.** Gli errori imprevisti vengono registrati in un file locale. I cataloghi delle traduzioni si caricano prima dei motori numerici e Statsmodels e Patsy si caricano al primo utilizzo.
- **Schermi compatti.** Restano raggiungibili i comandi di conferma nei dialoghi di annotazione, contrasti, importazione Excel ed esportazione multipla.
- **Canale stabile.** Classica Qt verifica direttamente l’ultima versione stabile pubblicata. L’installer e il portabile restano disponibili separatamente.

## English

- **Project saves.** Trama detects external changes to an `.alab` file even when its size and timestamp match. If the drive reports a write error, the previous saved file is preserved.
- **Damaged projects.** Trama distinguishes an unreadable file, damaged project data and an unsupported format. The message explains how to retry with a valid copy.
- **Exports.** A failed recalculation blocks quick export of the previous result. If writing a CSV or an Info sheet fails, the existing file is preserved.
- **Opening text files.** Direct CSV, TSV and TXT opening enforces worksheet limits while reading. Leading-zero identifiers are recognised faster and keep their original values.
- **Linked CSV and Excel files.** A refresh detects source replacements even when the size and timestamp match. The preview flags text in numeric columns and preserves missing logical cells.
- **Cancelling calculations.** Cancel prevents queued recalculations from starting and stops Kaplan–Meier and curve comparisons sooner.
- **Diagnostics and startup.** Unexpected errors are written to a local log. Translation catalogs load before the numerical engines, and Statsmodels and Patsy load on first use.
- **Compact displays.** Confirmation controls remain available in the annotation, contrasts, Excel import and batch export dialogs.
- **Stable updates.** Classica Qt checks the latest published stable release directly. Separate installer and portable downloads remain available.

## Validation

On Linux with Python 3.13, the linked Kaplan–Meier cancellation check used 50,000 rows and six Holm-adjusted pairs. The median time after requesting cancellation fell from 566 ms to under 1 ms. The eight tables of the completed analysis matched exactly.

The 600-case project corruption check reported nine unexpected runtime errors before the fix and zero afterward. Both versions opened the same 123 cases.

On a synthetic CSV with 100,000 rows and ten numerical columns, the median opening time fell from 2.38 s to 1.62 s in eight alternating runs. All values and column types matched exactly. A separate set of 300,000 short sequences matched the previous leading-zero detection rule.

The initial translation catalog loaded in 0.023 s, down from 0.829 s. Overall startup on this Linux run was 2.66 s before and 2.74 s after. Statsmodels and Patsy stayed unloaded until a model required them.
