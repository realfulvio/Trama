# Trova e sostituisci nelle celle

Apri **Modifica → Trova nelle celle…** per cercare nel foglio dati o nella tabella dei risultati visibile. Puoi limitare la ricerca alla selezione, anche se comprende intervalli separati. **Cella intera** richiede la corrispondenza di tutto il contenuto. Puoi scegliere se distinguere maiuscole e minuscole.

Premi **Invio** o **F3** per raggiungere la corrispondenza successiva. **Maiusc+F3** torna indietro. Trama mostra l’indirizzo e la posizione nell’elenco e avvisa quando riparte dall’altro capo del foglio. Puoi interrompere la ricerca mentre è in corso.

**Ctrl+H** apre lo stesso pannello per la sostituzione. **Sostituisci tutto** mostra un’anteprima con indirizzo, valore attuale e nuovo valore. La sostituzione riguarda le celle di testo modificabili. L’anteprima conta le altre corrispondenze e spiega perché sono escluse. Numeri e risultati si possono cercare sia con le cifre memorizzate sia con il testo a schermo.

**Applica** conferma le modifiche insieme e aggiorna le analisi dipendenti. **Annulla** ripristina tutte le celle in un passaggio. Se nel frattempo cambi foglio o dati, riapri l’anteprima prima di applicare.

Nel [progetto di esempio](examples/Ricerca-celle.alab), cerca `dose` e sostituisci con `serie`. L’anteprima elenca sei modifiche. I numeri e il carattere `$` conservano il loro valore.

## Find and replace in cells

Use **Edit → Find in Cells…** to search the active worksheet or visible result table. You can search the whole sheet or the original selection, including separate ranges. **Whole cell** matches the entire value. Case sensitivity is optional.

Press **Enter** or **F3** to go to the next match or **Shift+F3** to go back. Trama shows the cell address, position, and wraparound. You can stop a scan while it is running.

Use **Ctrl+H** to open the same panel for replacement. **Replace All** previews the address and the old and new values. Editable text cells can be replaced. The preview counts other matches and explains why they are skipped. Numbers and results can be found by stored digits or by the text displayed on screen.

**Apply** commits the changes together and updates dependent analyses. One **Undo** restores every affected cell. If you change sheets or edit the data, preview again before applying.

In the [example project](examples/Ricerca-celle.alab), find `dose` and replace it with `serie`. The preview lists six changes. The numbers and the `$` character keep their values.
