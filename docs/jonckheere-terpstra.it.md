# Test di Jonckheere–Terpstra

Scegli **Confronto tra gruppi → Test di Jonckheere–Terpstra** (in inglese: *Group Comparison → Jonckheere–Terpstra test*) quando vuoi confrontare tre o più campioni **indipendenti** lungo un ordine che scegli tu. Il test dice se le distribuzioni si spostano in quell’ordine. Crescente e decrescente parlano di quell’ordine: non sono una retta e non sono una pendenza.

Il progetto di esempio è [Jonckheere-Terpstra.alab](examples/Jonckheere-Terpstra.alab): riapre la tabella di nove righe e ricalcola. Versione inglese: [jonckheere-terpstra.md](jonckheere-terpstra.md).

## Dati

Due disposizioni.

| Campo | Significato |
|---|---|
| Disposizione dei campioni | **Colonne numeriche distinte**, oppure **Risposta e gruppo**. |
| Colonne dei campioni | Almeno tre colonne numeriche. L’ordine nell’elenco è l’ordine dei gruppi. Spunta, poi **Su**, **Giù** o **Inverti**. **Alt+Su** e **Alt+Giù** spostano la riga corrente. |
| Risposta, Gruppo | Una risposta numerica e una colonna di gruppo. |
| Ordine dei gruppi | I livelli nell’ordine da sottoporre al test. **Su**, **Giù**, **Inverti** e **Ripristina**. **Alt+Su** e **Alt+Giù** spostano il livello corrente. Ripristina rimette l’ordine proposto dal foglio. |

La proposta elenca i livelli che hanno una risposta utilizzabile, nell’ordine di categoria già salvato nel foglio se c’è, altrimenti nell’ordine in cui compaiono. Nella tabella della dose il primo ordine visto è Alta, Bassa, Media. Prima di calcolare conferma **Bassa, Media, Alta**. L’ordine confermato resta nella ricetta.

Se una modifica successiva toglie un livello o ne aggiunge uno, la finestra tiene il tuo ordine, mostra un avviso e non calcola finché l’ordine non coincide con i livelli che hanno ancora una risposta.

Invio conferma. Esc annulla. Tab passa da un controllo all’altro. F1 elenca le scorciatoie.

Una cella vuota è mancante. Una cella esclusa si conta a parte. Entrambe si scartano prima di J, e Impostazioni dice quante righe (formato lungo) o celle (colonne) sono state scartate. Un booleano viene rifiutato, così vero non diventa 1. La virgola decimale viene rifiutata: scrivi `1.5`, come nel resto del foglio di lavoro. Servono almeno tre livelli con un valore.

## Statistica

Per ogni coppia di osservazioni di due gruppi diversi, nell’ordine che hai confermato, aggiungi 1 se il valore del gruppo precedente è più basso e 0,5 se i due valori sono pari. La somma è **J**. **M** è il numero di quelle coppie. Sotto l’ipotesi nulla il centro di J è M/2. Le coppie dentro lo stesso gruppo sono pareggi sul margine dei gruppi e non entrano in J.

Le code usano l’intero 2J.

* **Esatto.** Ogni modo di assegnare le numerosità osservate alle righe ha lo stesso peso, anche se dei valori coincidono. Il numero di assegnazioni è il multinomiale delle numerosità e si confronta con il budget (200.000) **prima** di elencarle. Le code sono inclusive. Il bilaterale usa la distanza assoluta di 2J da M. Una risposta costante dà p = 1 senza enumerazione, perché ogni assegnazione ha la stessa J.
* **Approssimazione normale.** Centrata su S = 2J − M. La varianza è quella di Kendall con la correzione dei pareggi su **entrambi** i margini e **senza** correzione di continuità. Non è il valore p esatto di Kendall, e non lo sostituisce quando ci sono pareggi. Se la varianza è 0, z e p restano vuoti.
* **Permutazione Monte Carlo.** Solo se la chiedi. p = (1 + estremi) / (1 + B), con seme e B salvati nella ricetta. Lo stesso seme ripete lo stesso p. Annulla si ferma fra una permutazione e l’altra. Una risposta costante riporta p = 1 senza estrazioni.
* **Automatico.** Esatto se il numero di assegnazioni sta nel budget, oppure se la risposta è costante. Altrimenti passa all’approssimazione normale e Impostazioni dice perché. Una richiesta esplicita di Esatto o di Monte Carlo fuori budget tiene quella scelta, riporta comunque J e lascia p vuoto con il motivo.

## La tabella della dose

`tests/data/jonckheere_terpstra/dati.csv`, ordine Bassa, Media, Alta. Nove righe, numerosità 3, 3, 3, 1.680 assegnazioni.

| Ordine | J | p crescente | p decrescente | p bilaterale |
|---|---|---|---|---|
| Bassa, Media, Alta | 25,5 | 1/280 | 1 | 1/140 |
| Alta, Media, Bassa | 1,5 | 1 | 1/280 | 1/140 |

L’approssimazione normale sulla stessa tabella, come R `cor.test(..., method="kendall", exact=FALSE, continuity=FALSE)`, ha z ≈ 2,7287329256 e p bilaterale ≈ 0,006357817216. Invertire l’ordine cambia il segno di z e lascia p invariato.

## Fogli

I nomi dei fogli restano in inglese, come le altre ricette. La vista li traduce.

* **Test:** J, M, N, p, z quando l’approssimazione normale ha varianza positiva, Assegnazioni se la distribuzione esatta è stata contata, Permutazioni se Monte Carlo ha estratto, e Stato.
* **Gruppi nell’ordine scelto:** Livello, N, Mediana, Q1, Q3. I quartili sono quelli lineari (tipo 7).
* **Impostazioni:** metodo richiesto, metodo effettivo, motivo, alternativa, seme e B quando servono, disposizione dei campioni, ordine dei gruppi, quante righe o celle sono state scartate, e la nota che l’alternativa non è una retta e non è una pendenza.

Non c’è un grafico. Copia ed esportazione tengono le cifre memorizzate.

## Limiti

* Campioni indipendenti. L’ordine è quello che confermi, non una pendenza.
* L’enumerazione esatta si ferma a 200.000 assegnazioni. Monte Carlo si ferma a 100.000 permutazioni e a 50.000.000 valori (permutazioni × righe). Il percorso normale accetta fino a 2.000.000 di righe.
* Fino a 256 gruppi.
* Windows al 96 DPI e al 144 DPI: **NON PROVATO** in questo passaggio. I controlli Qt fuori schermo hanno coperto italiano e inglese, chiaro e scuro, 1024×768 e 1600×1000.

Il calcolo sta in `analisi/jonckheere_terpstra.py`. I riferimenti della statistica sono la documentazione di clinfun per `jonckheere.test` e il ramo di Kendall di `cor.test` in R.
