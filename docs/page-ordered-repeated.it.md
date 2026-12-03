# Test di Page per misure ripetute ordinate

Il test di Page chiede se le misure ripetute sullo stesso soggetto tendono a crescere nell’ordine che confermi. Ogni riga è un blocco. Scegli da 3 a 10 colonne numeriche e disponile nell’ordine crescente previsto. Il test è unilaterale. Inverti l’ordine per chiedere il contrario. L’ordine non è una pendenza e non c’è una seconda alternativa.

Scegli **Confronto tra gruppi → Test di Page per misure ripetute ordinate**, accanto a Friedman. Una colonna soggetto usata solo per dare un nome alle righe non entra nel calcolo.

## Ranghi e L

Si usano solo le righe complete su ogni condizione selezionata. Una cella vuota o esclusa rende incompleto quel blocco. Meno di due blocchi completi è un errore sui dati. Il risultato riporta quanti blocchi sono stati usati e quanti sono stati scartati, distinti fra mancanti ed esclusi.

Dentro ogni riga i valori pari dividono il rango medio. L è la somma, sui blocchi e sulle condizioni, del rango osservato per il rango previsto di quella condizione. I ranghi previsti vanno da 1 a k nell’ordine confermato. L’intero usato internamente è 2L.

Il foglio delle condizioni elenca ogni condizione nell’ordine previsto, con il rango previsto e la somma dei ranghi. Il foglio delle impostazioni nomina l’ordine, per esempio V1 → V2 → V3, e dice che invertirlo verifica l’altra direzione.

## Valore p

L’ipotesi nulla esatta dà lo stesso peso a ogni assegnazione delle etichette previste, in modo indipendente in ciascun blocco. I pareggi conservano la molteplicità delle permutazioni etichettate, quindi il numero di assegnazioni è (k!) elevato al numero di blocchi. Il valore p è la coda superiore inclusiva.

L’enumerazione esatta è limitata a 200.000 assegnazioni. Il conteggio è verificato con moltiplicazioni saturate prima della ricerca. Oltre quel limite una richiesta esplicita di esatto riporta comunque L, la media nulla e la varianza nulla, mantiene Esatto come metodo richiesto e lascia vuoto il valore p con un motivo. Automatico passa all’approssimazione normale e lo dichiara.

L’approssimazione normale usa l’aspettativa nulla m·k·(k+1)²/4 e la varianza di permutazione dentro ogni blocco. z è (L − aspettativa) / radice della varianza, senza correzione di continuità, e il valore p è la coda superiore. Quando ogni blocco completo è costante la varianza è 0: Esatto e Automatico riportano p = 1 senza enumerare, e l’approssimazione normale lascia vuote z e p.

Non ci sono Monte Carlo né confronti post-hoc.

## Esempio

`docs/examples/Page-misure-ripetute.alab` conserva i quattro soggetti senza pareggi, nell’ordine V1, V2, V3, con il metodo esatto. L è 53 e il valore p esatto è 0,05632716049382716. Lo stesso foglio con l’ordine invertito ha L = 43.

Windows al 100% e al 150% nativi non fa parte di questa verifica. Le schermate offscreen restano con le note di prova e sono un controllo distinto da una sessione desktop Windows.
