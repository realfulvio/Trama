# Filtro per elenco di valori distinti

In **Visualizza → Filtra righe…** (`Ctrl+Maiusc+L`) o dal menu dell’intestazione di colonna scegli il criterio **Uno dei valori…** per selezionare più valori distinti della stessa colonna in un’unica condizione. Il filtro resta di sola vista e di sessione: non modifica i dati, la cronologia Annulla/Ripeti, il file `.alab`, le esportazioni complete o i risultati delle analisi.

## Prova con un esempio

1. Apri [Filtro valori distinti](examples/Filtro-valori-distinti.alab) e seleziona il foglio **Campioni**.
2. Apri **Visualizza → Filtra righe…**, scegli la colonna **Centro** e il criterio **Uno dei valori…**, quindi fai clic sul pulsante **Scegli valori…**.
3. L’elenco mostra i valori distinti nell’ordine di prima comparsa con le frequenze allineate sull’intera colonna sorgente, inclusa la voce **(Vuote)** per le celle mancanti o vuote.
4. Digita `caff` nel campo **Cerca**: compaiono `Caffè` (2, che unisce forma Unicode composta e decomposta) e `Caffe` (1). Gli accenti restano distinti.
5. Usa ricerche successive per selezionare `Nord`, `B $` e `(Vuote)`. Quando restano selezioni fuori dai risultati mostrati, un avviso indica quante selezioni sono nascoste dalla ricerca. I pulsanti **Tutti i risultati** e **Deseleziona risultati** agiscono solo sui valori attualmente filtrati dalla ricerca; svuotando **Cerca** le scelte restano attive.
6. Aggiungi una seconda condizione su **Dose** (`>= 4`) e confronta **Tutte le condizioni (E)** con **Almeno una condizione (O)**.
7. Prova separatamente la colonna **Segnale** (formattata a 1 decimale): `1,2345678901234567` e `1,24` compaiono nel foglio come `1,2`, ma nel selettore mostrano le cifre complete per restare distinguibili. Copiando la cella visibile si mantengono tutte le cifre memorizzate.

## Regole principali

- Le chiavi di confronto sono tipizzate: `1` e `1.0` coincidono, mentre il testo `"1"` e i booleani restano distinti; gli interi oltre `2^53` non perdono precisione.
- La ricerca è una sottostringa letterale (anche con `$` o parentesi), con normalizzazione Unicode NFC e `casefold` senza rimozione degli accenti.
- Gli errori di formula non vengono mai confusi con le celle vuote.
- **Spazio** commuta la voce focalizzata, **Tab** raggiunge tutti i controlli, **Esc** o **X** nel selettore scartano solo la bozza e riportano il focus sulla riga di partenza; **Applica** nel dialogo principale aggiorna il foglio e il banner in un solo passaggio.
- Selezionare tutti i valori crea un insieme esplicito: nuovi valori digitati successivamente non vengono inclusi automaticamente. Se un valore selezionato sparisce dai dati, resta correggibile nel selettore con frequenza `0`.
