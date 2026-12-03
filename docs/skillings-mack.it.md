# Test di Skillings–Mack

Il comando è in **Confronto tra gruppi → Test di Skillings–Mack** (in inglese *Skillings–Mack test*), accanto a Friedman e a Page. Ogni riga è un blocco e ogni colonna selezionata è una condizione: da tre a dodici colonne numeriche distinte, nell’ordine che si conferma. La colonna blocco dà solo il nome alle righe. Non c’è un grafico.

Un blocco con almeno due osservazioni finite è messo in rango su quelle osservazioni. I pareggi usano il rango medio e il rango cresce con il valore. Un blocco con meno di due osservazioni finite resta nel foglio **Blocchi** con il motivo e non entra in Q. Una cella mancante e una cella esclusa si contano a parte; ciascuna toglie solo quell’osservazione, non il resto del blocco.

## Che cosa si calcola

Per un blocco con k valori osservati, ogni condizione osservata riceve `sqrt(12 / (k + 1)) * (rango − (k + 1) / 2)`. La covarianza è il laplaciano dei conteggi di co-occorrenza. La diagonale è la somma delle volte in cui la condizione è stata osservata insieme a ciascuna delle altre. Fuori diagonale c’è l’opposto del numero di blocchi in cui compaiono entrambe le condizioni. Non è la correzione per pareggi di Friedman: quella correzione è un fattore unico per una tabella completa e non si applica a una tabella incompleta.

Su un disegno **connesso** la statistica Q è la forma quadratica del laplaciano ridotto (si toglie l’ultima condizione dell’ordine confermato). I gradi di libertà sono K − 1. Il valore p asintotico è la coda superiore del chi-quadro. Invertire o permutare le colonne non cambia Q né quel valore p; riordina le tabelle.

Se il disegno è completo e non ci sono pareggi, Q coincide con la statistica di Friedman. Se il disegno è completo e ci sono pareggi, Q usa comunque i ranghi medi e questo laplaciano, quindi resta con la formula di Friedman che non divide per la correzione dei pareggi. Differisce allora dalla statistica di Friedman corretta per i pareggi.

Se ogni blocco incluso è costante, Q è 0 e il valore p asintotico resta vuoto. Il valore p esatto è 1, perché ogni riassegnazione ha la stessa statistica.

Se il disegno delle co-occorrenze ha più di una componente, la cella **Componenti** le elenca nell’ordine delle colonne e non si pubblica un valore p omnibus. Si confrontano condizioni osservate insieme.

## Metodo del valore p

| Scelta | Che cosa si riporta |
|---|---|
| Asintotico | La coda del chi-quadro. |
| Permutazione esatta | La coda superiore sulle riassegnazioni distinte dei valori osservati entro ciascun blocco. La covarianza non si ricalcola. Il prodotto dei coefficienti multinomiali si confronta con 200.000 prima di generare una permutazione. Oltre quel limite il valore p esatto resta vuoto e la nota dice perché; la coda del chi-quadro è comunque mostrata. |
| Permutazione Monte Carlo | Le stesse riassegnazioni, estratte con un seme salvato. p = (coda + 1) / (repliche + 1). Annulla ferma il worker e non conserva un risultato parziale. |
| Automatico | L’esatto quando il numero di riassegnazioni non supera 200.000, compreso il valore p esatto 1 per i blocchi costanti; altrimenti la coda del chi-quadro, e la nota indica il metodo usato. |

Il riepilogo mostra il metodo richiesto e quello effettivo, Q, i gradi di libertà, entrambi i valori p quando sono stati calcolati, e il numero di assegnazioni o le repliche.

## Limiti

- Da 3 a 12 condizioni.
- Fino a 2.000.000 di righe.
- L’enumerazione esatta non parte se le riassegnazioni distinte superano 200.000.
- Monte Carlo accetta da 1 a 100.000 repliche e rifiuta la corsa quando repliche per blocchi superano 50.000.000.
- Un valore che non è un numero finito, compreso un booleano, ferma il dialogo su quella cella.

L’esempio [Skillings-Mack.alab](examples/Skillings-Mack.alab) è la tabella completa di quattro blocchi, con l’ordine confermato A, B, C.

Le ricette conservano i nomi inglesi dei campi, qualunque sia la lingua dell’interfaccia. I nomi delle condizioni e le etichette dei blocchi non si traducono.
