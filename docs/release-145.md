# Trama 0.145.0 stabile

## Italiano

- **Salvataggio dei progetti.** Trama riconosce le modifiche apportate a un file `.alab` da un altro programma anche quando dimensione e data non cambiano. Se il disco segnala un errore durante la scrittura, il file precedente viene conservato.
- **Esportazioni.** Un ricalcolo fallito blocca l’esportazione rapida del risultato precedente. Se la scrittura di un CSV o di un foglio Info si interrompe con un errore, il file che era già nella cartella viene conservato.
- **Apertura dei file di testo.** L’apertura diretta di CSV, TSV e TXT applica i limiti del foglio durante la lettura, prima di caricare l’intero file.
- **Canale stabile.** Classica Qt verifica direttamente l’ultima versione stabile pubblicata. L’installer e il portabile restano disponibili separatamente.

## English

- **Project saves.** Trama detects external changes to an `.alab` file even when its size and timestamp match. If the drive reports a write error, the previous saved file is preserved.
- **Exports.** A failed recalculation blocks quick export of the previous result. If writing a CSV or an Info sheet fails, the existing file is preserved.
- **Opening text files.** Direct CSV, TSV and TXT opening enforces worksheet limits while reading, before collecting the entire file.
- **Stable updates.** Classica Qt checks the latest published stable release directly. Separate installer and portable downloads remain available.
