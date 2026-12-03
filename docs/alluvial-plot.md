# Grafico alluviale

Il **Grafico alluviale** visualizza i flussi di osservazioni attraverso **2 o 3 variabili categoriche distinte** ordinate in sequenza da sinistra a destra (stadi). L’ampiezza di ogni nastro e di ogni blocco è proporzionale al conteggio (o alla percentuale sul totale delle righe valide) del percorso rappresentato.

## Apertura e posizionamento nei menu

* **Analizza → Grafici** (`Ctrl+G`) → *Grafici* → **Grafico alluviale** (accanto al *Grafico a mosaico*)
* **Inserisci → Grafico alluviale…**
* **Ricerca comandi** (`Ctrl+K`), digitando *Grafico alluviale*

Un progetto sintetico riapribile è disponibile in [`Grafico-alluviale.alab`](examples/Grafico-alluviale.alab).

## Controlli dati e tastiera

* **Stadi (2–3 colonne)**: seleziona 2 o 3 colonne distinte nell’ordine desiderato. Usa **Sposta su** / **Sposta giù** oppure `Alt+Su` / `Alt+Giù` da tastiera per cambiare la sequenza degli stadi; `Tab` sposta il focus al controllo successivo e `Invio` conferma la finestra (`F1` apre l’aiuto).
* **Ordine dei livelli**: per ciascuno stadio viene proposto l’ordine di prima apparizione sulle righe complete. Riordinando i livelli per stadio si controlla la disposizione verticale dall’alto verso il basso dei blocchi; l’ordine confermato è salvato nella ricetta `.alab`. Se una modifica ai dati introduce **nuovi livelli**, la finestra si riapre segnalando il campo coinvolto per confermare l’ordine prima di ricalcolare; i livelli momentaneamente assenti restano nella ricetta senza interrompere il calcolo.
* **Conteggio (facoltativo)**: lascia vuoto affinché ogni riga valida valga 1, oppure scegli una colonna numerica di **interi positivi** (`>= 1` ed entro `2^53`). Valori mancanti, esclusi, booleani, zero, negativi, decimali o non finiti mantengono aperta la finestra evidenziando il campo Conteggio.
* **Testo letterale e righe scartate**: valori come `B $` o `0` vengono trattati come testo letterale; omonimie in stadi diversi restano indipendenti. Una cella mancante o esclusa in uno qualunque degli stadi scarta l’intera riga e la registra nella scheda **Righe scartate** con il primo stadio mancante e il motivo. Il filtro righe agisce solo sulla vista del foglio senza alterare i calcoli dell’analisi.

## Visualizzazione, interazione e selezione nel foglio

* **Asse Y**: passa da **Conteggi** a **Percentuali** riusando i conteggi già aggregati e mantenendo i colori delle categorie del primo stadio associati all’ordine confermato (inclusi eventuali colori personalizzati nell’**Ispettore grafico**).
* **Mostra etichette dei nodi**: attiva o nasconde le etichette non sovrapposte con livello, conteggio e percentuale.
* **Ispezione e righe sorgenti**: passa il puntatore su nodi o nastri per leggere il tooltip e la descrizione accessibile; fai clic su un nastro (o usa il selettore **Percorso** o seleziona una riga nella tabella **Percorsi**) per evidenziare l’intero flusso (`Esc` annulla la selezione). Fai clic su **Mostra righe nel foglio** per selezionare nel foglio dati sorgente **esattamente** le righe contribuenti (anche dopo spostamento/riordinamento delle righe); se il risultato non è aggiornato o il foglio sorgente è stato rimosso, l’azione avvisa senza modificare la selezione.
* **Esportazione e layout**: i grafici sono puramente vettoriali (`SVG`, `PDF`, `PNG`) con un artista aggregato per segmento di flusso/nodo (non per singola riga) e supportano i **Layout collegati**.

## Limiti documentati

* Massimo **24 livelli distinti per stadio** e **256 percorsi distinti**, verificati prima della costruzione degli artisti grafici.
