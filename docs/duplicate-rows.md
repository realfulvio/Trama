# Trova righe duplicate

Apri il foglio dati e scegli **Modifica → Trova righe duplicate…**. Puoi controllare se più righe hanno gli stessi valori in una o più colonne, ad esempio un lotto e una dose. La ricerca lascia intatte tutte le righe.

## Prova con un esempio

1. Apri [Trova righe duplicate](examples/Trova-righe-duplicate.alab). Nel foglio **Righe** seleziona D9 e apri il comando.
2. Scegli **Lotto** e **Dose** come chiavi e premi **Trova**. Con le opzioni iniziali vedrai tre gruppi di righe, rispettivamente 1 e 4, 2, 5, 6 e 16, 19 e 20.
3. Usa **Successiva**, **Precedente** o fai doppio clic su un risultato per raggiungere la prima colonna chiave della riga. Con **Solo successive** vedi cinque occorrenze, perché la prima riga di ogni gruppo viene nascosta nell’elenco.
4. **Copia elenco** trasferisce negli appunti le righe elencate con le intestazioni e i valori a precisione piena, separati da tabulazioni. **Conferma** lascia selezionata la destinazione. **Annulla** o **Esc** ripristina la selezione iniziale se il foglio è rimasto invariato. Durante una ricerca, il primo **Esc** interrompe il calcolo.

## Come confrontare le righe

Scegli da una a cinque colonne diverse. Il confronto usa i valori memorizzati. Nella riga 10 la dose 1,0000000000000002 è distinta da 1 anche se il formato le mostra uguali. I testi `001` e `1` sono distinti.

- **Ignora maiuscole e minuscole** include anche la riga 3 nel gruppo delle righe 1 e 4. Gli spazi restano significativi.
- **Includi chiavi parzialmente vuote** permette di confrontare le righe 7 e 8, che hanno il lotto ma non la dose. Una chiave del tutto vuota viene sempre scartata.
- **Solo righe visibili** limita il confronto alle righe mostrate dal filtro del foglio.

La riga 11 è esclusa dal confronto perché contiene una cella esclusa in **Dose**. La riga 5 resta perché la cella esclusa è in **Misura**. Anche un errore in una chiave impedisce il confronto. Dopo una modifica dei dati o del filtro ripeti **Trova** prima di copiare.
