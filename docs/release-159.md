# Trama 0.159.0 beta

## Italiano

Questa beta di Classica Qt corregge problemi di precisione nelle tabelle e riduce i tempi di modifica dei fogli grandi.

- **Salvataggio e chiusura.** Salva con nome e Salva una copia si fermano se un altro programma modifica la destinazione durante la scrittura. I collegamenti simbolici conservano il file di destinazione e i percorsi relativi delle sorgenti. Trama protegge i file in sola lettura e indica la cartella di destinazione quando manca il permesso di scrittura. Sui sistemi POSIX il salvataggio conserva i permessi di accesso del file. Annullare la chiusura dopo un calcolo evita che vecchi comandi si ripetano al calcolo successivo.
- **Recupero.** Se il tema di Windows cambia mentre la finestra è aperta, le colonne si adattano al testo per mantenere leggibili le date e lo stato delle copie.
- **Modifica e incolla.** Trama segnala i valori che perderebbero precisione prima di modificare il foglio. Quando un incolla introduce decimali, il controllo protegge gli interi che rimangono nella colonna. Le formule vengono verificate una sola volta sui dati finali, comprese le esclusioni incollate.
- **File collegati.** Quando si aggiunge una chiave numerica grande o si cambia la scrittura di un identificativo, le righe corrispondenti conservano esclusioni e colori. Se si apre il progetto tramite un collegamento simbolico, Aggiorna da file cerca la sorgente relativa accanto al progetto originale. Il controllo delle chiavi duplicate è più rapido.
- **Serie numeriche.** Se il foglio cambia dopo l’anteprima, Trama chiede di riaprire il dialogo prima di scrivere. Le serie decimali coincidono con le X generate anche oltre 5.000 righe. Allungare una serie geometrica conserva tutte le cifre dei termini precedenti, anche con valori estremi.

## English

This Classic Qt beta fixes worksheet precision issues and reduces editing time on large sheets.

- **Saving and closing.** Save As and Save a Copy stop if another application changes the destination during the save. Saving through a symbolic link updates the target and keeps its relative data links. Trama protects read-only files and names the destination folder when write permission is missing. On POSIX systems, existing file access permissions are preserved. Cancelling a close after a calculation prevents queued commands from unexpectedly running after the next calculation.
- **Recovery.** When the Windows theme changes while the dialog is open, columns expand to keep timestamps and copy status readable.
- **Editing and pasting.** Trama reports values that would lose precision before changing the sheet. When a paste introduces decimals, the check protects integers that remain in the column. Formulas are checked once against the final data, including pasted exclusions.
- **Linked files.** When a large numeric key is added or an identifier is written in an equivalent form, matching rows keep their exclusions and colors. When a project is opened through a symbolic link, Refresh from File looks for relative sources beside the original project. Duplicate key checks are faster.
- **Number series.** If the sheet changes after preview, Trama asks you to reopen the dialog before writing. Decimal series match generated X values even beyond 5,000 rows. Extending a geometric series preserves all digits of earlier terms, even at extreme values.
