# Formattazione condizionale del foglio dati

[English](worksheet-conditional-formatting.en.md)

Per evidenziare le misurazioni sopra una soglia, seleziona una cella della colonna e scegli **Cambia → Formattazione condizionale…**. Lo stesso comando è nel menu contestuale del foglio.

1. Scegli **Aggiungi…**, assegna un nome alla regola e spunta le colonne a cui applicarla.
2. Scegli **Maggiore o uguale a (≥)**, imposta la soglia e seleziona un colore. Premi **Conferma** per vedere il risultato nell’anteprima.
3. Premi **Applica** per confermare le regole del foglio in un solo passo annullabile. Con **Annulla** puoi scartare le modifiche ancora in anteprima.

Puoi anche evidenziare valori minori di una soglia, compresi tra due estremi inclusi, celle vuote o celle che contengono un testo. La ricerca del testo ignora le maiuscole e tratta i simboli come caratteri letterali. Le condizioni numeriche usano tutti i decimali del valore memorizzato o della formula. Un valore `9,999` che appare come `10` resta sotto la soglia `10`.

Lo sfondo manuale ha precedenza. Tra le regole vince la prima attiva che corrisponde alla cella. Usa **Sposta su** o **Sposta giù** per cambiarne l’ordine. Le regole saltano celle escluse ed errori di formula. Una cella contenente solo spazi corrisponde a **È vuota**.

Le regole si salvano nel progetto `.alab` e si aggiornano quando cambiano i dati. Seguono la colonna dopo una rinomina, uno spostamento o il congelamento di una formula. Se la colonna viene eliminata, il gestore la segnala come mancante. Puoi aprire **Modifica…** per scegliere a quale colonna applicare la regola.

Anteprima di stampa e PDF del foglio includono gli sfondi. La copia come testo e l’esportazione CSV riportano i valori delle celle. Premi **F1** nel gestore per rivedere la precedenza delle regole.
