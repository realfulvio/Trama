# Trama 0.152.0 beta

## Italiano

Questa versione di manutenzione interviene su Classica Qt. Il formato dei progetti `.alab` resta invariato.

- **Fogli Info e note flottanti.** Quando elimini un foglio o annulli la duplicazione di una famiglia, Trama rimuove anche i riferimenti alle note eliminate. La modifica di una costante evita di ricostruire i collegamenti estranei.
- **Salvataggio e riapertura.** I progetti con molti fogli Info si riaprono più velocemente. La lettura delle colonne miste conserva gli interi oltre le 15 cifre e distingue una stringa vuota da un valore mancante.
- **Stampa.** Nelle tabelle lunghe le righe restano allineate sotto le intestazioni ripetute. L’anteprima prepara le pagine a blocchi e disegna quelle visibili. Puoi cambiare pagina mentre prosegue l’impaginazione.
- **PERMDISP.** La ricerca della mediana spaziale è più rapida quando ci sono molti assi. Il calcolo mantiene la doppia precisione anche con osservazioni molto vicine.

## English

This maintenance release focuses on Classic Qt. The `.alab` project format is unchanged.

- **Info sheets and floating notes.** Deleting a sheet or undoing a family duplication also removes references to deleted notes. Editing a constant avoids rebuilding unrelated links.
- **Saving and reopening.** Projects with many Info sheets open faster. Mixed columns retain large integers beyond 15 digits and distinguish empty strings from missing values.
- **Printing.** Rows stay aligned below repeating headers in long tables. The preview lays out pages in batches and draws the visible pages. You can navigate the prepared pages while pagination continues.
- **PERMDISP.** Computing the spatial median is faster with many axes. The calculation retains double precision even for observations that are very close together.
