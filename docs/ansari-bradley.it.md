# Test di Ansari–Bradley

**Analizza → Confronto tra gruppi → Test di Ansari–Bradley**, accanto a Lepage. Confronta la scala di due campioni indipendenti. Il risultato congiunto di Lepage non cambia.

L’ipotesi di permutazione è la scambiabilità. Leggere il risultato come differenza di scala assume anche una posizione comune. A è il primo campione, scelto esplicitamente nel formato lungo. Scambiare i campioni scambia le code unilaterali e lascia invariata la coda bilaterale.

## Punteggi e code

Si riuniscono i valori e al rango r si assegna min(r, N+1−r). Ogni membro di un blocco di pareggi, anche se il blocco attraversa il centro, riceve la media dei punteggi del blocco. A è la somma del primo campione. E[A] = n_A × media(punteggi). La varianza è quella condizionale esatta n_A n_B / (N(N−1)) × Σ(punteggio − media)², senza correzione di continuità. z = (A − E[A]) / √Var.

Una scala maggiore mette più valori nelle code, quindi la sua somma è più piccola. La coda «scala maggiore» conta le assegnazioni con A* ≤ A. La coda «scala minore» conta A* ≥ A. La coda bilaterale conta |A* − E[A]| ≥ |A − E[A]|, pareggi compresi. I confronti usano i punteggi razionali. Le code unilaterali senza pareggi coincidono con SciPy 1.18.1. Il p bilaterale di SciPy segue un’altra convenzione e non è quello riportato qui.

## Metodi

Automatico enumera finché le assegnazioni sono al massimo 200.000 e poi usa la coda normale di z. Il conteggio è stimato prima di costruire le combinazioni e il prodotto si ferma appena supera 200.000. Esatto esplicito oltre quel limite conserva A e lascia p vuoto. Un campione senza varianza dei punteggi ha p esatto 1 entro il budget. L’approssimazione normale esplicita lascia allora p vuoto. Automatico, quando il conteggio esatto supera il budget e i punteggi non variano, riporta p = 1 con metodo effettivo Analitico.

Monte Carlo estrae sottoinsiemi uniformi di indici con un seme salvato, riporta (superamenti + 1) / (B + 1), l’errore standard di quella stima e l’intervallo di Clopper–Pearson al 99% sul numero di superamenti su B. L’estrazione è rifiutata se B × N supera 50.000.000. Annulla scarta il risultato parziale. Seme e numero di repliche restano nella ricetta anche quando è selezionato un altro metodo.

Ogni campione richiede almeno due valori finiti. Mancanti ed esclusi sono contati per gruppo. I quartili del foglio Gruppi usano la posizione lineare p(n−1).

Il progetto di esempio è [examples/Ansari-Bradley.alab](examples/Ansari-Bradley.alab). Le schermate fuori schermo sono in [examples/ansari-bradley](examples/ansari-bradley).
