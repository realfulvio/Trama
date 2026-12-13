# K-medoids (PAM)

Scegli **Analisi → K-medoids (PAM)…** (nella finestra delle analisi si trova in **Raggruppamento**, dopo le voci del k-means). PAM (Partitioning Around Medoids) divide le righe in k gruppi attorno a k **medoid**. Un medoid è una riga vera del foglio, non una media: le k righe sono scelte in modo che la somma delle distanze di ogni riga dal medoid più vicino sia la più piccola che gli scambi riescono a ottenere.

Puoi scegliere la distanza euclidea o di Manhattan. Ogni centro corrisponde a un'osservazione che puoi aprire nel foglio. PAM conserva in memoria la matrice N × N delle distanze e accetta fino a 4.000 righe complete.

L'analisi scrive fino a otto fogli e aggiunge due grafici collegati: le assegnazioni su due delle variabili e la silhouette di ogni riga per gruppo. Il foglio di lavoro viene solo letto.

## Un esempio

`docs/examples/K-medoids-PAM.alab` contiene due fogli sintetici:

- `Misure`: altezza, peso e diametro di 45 campioni, k = 3, distanza euclidea. Il peso di C18 è vuoto, quindi C18 compare fra le **Righe omesse** e N = 44. I medoid sono C02, C06 e C07 (15, 15 e 14 righe), la somma delle distanze è 83,49353127548416 dopo uno scambio e la silhouette media è 0,6499758594624672. Il grafico delle assegnazioni mostra l'altezza contro il diametro.
- `Punti`: i nove punti di `swap.csv` del pacchetto, k = 3, distanza Manhattan (vedi sotto).

## I casi consegnati

I dati di collaudo sono in `tests/data/kmedoids/`. Su `swap.csv` (nove righe r1–r9, colonne X e Y) con k = 3:

| Distanza | Medoid | Somma delle distanze | Somme dopo ogni passo |
|---|---|---|---|
| Euclidea | r1, r2, r7 | 56,11480417853184 | 102,09841125558704, 78,03091080843888, 56,72232024041306 (BUILD), 56,11480417853184 (SWAP) |
| Manhattan | r1, r2, r7 | 68 | 129, 99, 76 (BUILD), 70, 68 (SWAP) |

In `parita.csv` r1 = r2 e r4 = r5, e la X dell'ultima riga è vuota. Con k = 2 e la distanza Manhattan i medoid sono r1 e r4 (la prima di ogni coppia di righe uguali), la somma è 4 e la riga `assente` viene omessa.

`oracolo.R` ricalcola medoid e somme di `swap.csv` con `cluster::pam` (cluster 2.1.6 dà r1, r2, r7, 56,11480417853183 e 68), `oracolo.py` prova ogni candidato di ogni passo BUILD e SWAP, e `verifica.py` confronta un risultato con `atteso.json`. L'uscita del motore si controlla con `python tests/kmedoids_adapter.py engine out.json` e poi `python tests/data/kmedoids/verifica.py out.json`; quella della finestra con `python -m trama_qt.kmedoids_smoke CARTELLA`.

## Dati

Scheda **Dati**:

| Campo | Significato |
|---|---|
| Variabili | Almeno due colonne numeriche diverse, spuntate nell'elenco; l'ordine che dai è quello della ricetta e delle colonne nei fogli. |
| Identificativo di riga (facoltativo) | Un'etichetta per le tabelle, i grafici e la barra della selezione. Non entra mai nel calcolo; due righe con lo stesso identificativo restano due righe. |

Una riga con un valore vuoto, escluso, testuale o non finito in una qualsiasi colonna spuntata viene omessa per intero ed elencata con il motivo. Il riquadro sotto i campi dice quante righe complete, variabili e punti distinti dà la scelta, prima di eseguire.

Se una variabile si chiama come una colonna dei risultati, Trama aggiunge un suffisso numerico al nome della variabile nei fogli **Medoid** e **Assegnazioni**. Per esempio, con una variabile chiamata `Cluster`, il gruppo calcolato e la misura originale restano in colonne separate. Le scelte degli assi e la ricetta mantengono il nome originale.

Se una distanza o una somma supera il limite numerico, il calcolo si interrompe senza salvare risultati parziali. Riduci tutte le variabili con lo stesso fattore di scala e riprova. Le distanze e la loro somma saranno espresse nella nuova unità.

## Opzioni

**Numero di gruppi (k)** è un intero da 2 al numero di righe complete meno 1, e non oltre il numero di punti distinti (le righe uguali contano una volta). Il dialogo rifiuta ogni altro valore sul campo.

**Distanza**, sui valori originali (Trama non standardizza: se le variabili hanno unità diverse, standardizzale prima nel foglio):

- **Euclidea**: d(x, y) = √Σ (xᵢ − yᵢ)².
- **Manhattan**: d(x, y) = Σ |xᵢ − yᵢ|.

## Come lavora PAM qui

L'obiettivo è la somma, sulle righe usate, della distanza dal medoid più vicino.

1. **BUILD** fa k passi. Ogni passo aggiunge la riga che riduce di più la somma. Una riga identica a un medoid già scelto non è candidata, quindi i medoid iniziali sono punti distinti.
2. **SWAP** valuta poi, a ogni passaggio, ogni scambio di un medoid con una riga che non è un medoid (né identica a uno) ed esegue lo scambio con la somma più bassa. Si ferma quando nessuno scambio riduce la somma di più della tolleranza ai pareggi.

Il risultato è un minimo **locale**: nessuno scambio singolo lo migliora, ma un altro punto di partenza potrebbe arrivare a una somma più bassa. Il Riepilogo lo dice nella colonna Stato.

I pareggi si risolvono sempre nello stesso modo:

- due candidati sono pari quando le loro somme differiscono al massimo della tolleranza, 10⁻¹² × T, dove T è la più piccola somma delle distanze di una riga da tutte le altre;
- fra candidati pari vince quello il cui insieme di medoid, ordinato per riga sorgente, viene prima;
- una riga alla stessa distanza da due medoid va con il medoid sulla riga sorgente precedente;
- i gruppi sono numerati nell'ordine delle righe sorgente dei medoid finali.

Lo stesso foglio dà quindi sempre gli stessi medoid. Spostare le righe può cambiare quale di due righe uguali diventa medoid, perché vince la prima.

## Risultati

- **Riepilogo**: distanza, k, N, righe omesse, variabili, punti distinti, somma delle distanze dai medoid, distanza media dal medoid (la somma divisa per N), passi BUILD, scambi, silhouette media e stato.
- **Medoid**: una riga per gruppo con riga sorgente e identificativo del medoid, numerosità, somma e media delle distanze delle sue righe, e i valori del medoid.
- **Assegnazioni**: ogni riga usata, con il gruppo, il medoid, la distanza dal medoid, se è un medoid, e i suoi valori.
- **Obiettivo per passo**: ogni passo BUILD e ogni scambio, con la riga aggiunta, il medoid tolto, la somma dopo il passo e il miglioramento.
- **Silhouette**: ogni riga con a (distanza media dalle altre righe del suo gruppo), b (la minima distanza media da un altro gruppo), il gruppo più vicino e s = (b − a) / max(a, b). Un gruppo di una sola riga ha s = 0, con a e b vuoti.
- **Silhouette per gruppo**: numerosità, media, minimo e massimo di s per gruppo e per tutte le righe.
- **Righe omesse** (solo se ce ne sono), con il motivo.
- **Impostazioni**: la ricetta, le definizioni, la tolleranza ai pareggi, il lavoro usato e i limiti.

La somma e la distanza media hanno sempre etichette diverse. Tutti i numeri sono mostrati, copiati ed esportati con tutte le cifre memorizzate.

## Grafici

Il **grafico delle assegnazioni** disegna le righe su due delle variabili (le prime due spuntate, o quelle scelte nella scheda **Grafici**), con un colore e un simbolo per gruppo e i medoid come stelle. **Cambia → Cambia parametri…** sul grafico sceglie altre variabili o nasconde le stelle: il grafico viene ridisegnato dal foglio Assegnazioni, senza rifare il calcolo.

Il **grafico della silhouette** mostra una barra orizzontale per riga, raggruppate per gruppo (il gruppo 1 in alto, dentro un gruppo i valori più alti per primi), con la media complessiva tratteggiata.

Fai clic su un punto o su una barra per selezionarlo; la barra sotto il grafico indica la riga e il gruppo. Con il doppio clic, o con **Mostra riga sorgente**, la sua riga viene selezionata nel foglio. Quando più punti stanno nello stesso posto, un elenco ti fa scegliere quale. Nei fogli dei risultati il doppio clic su una riga di Medoid, Assegnazioni, Silhouette o Righe omesse, o **Mostra riga sorgente**, fa lo stesso. Le righe sono ritrovate per identità, quindi funziona anche dopo aver ordinato il foglio o quando due righe hanno lo stesso identificativo.

Le due caselle della scheda **Grafici** aggiungono i grafici una volta sola e non fanno parte della ricetta. Per stile, esportazione (PNG, SVG, PDF) e layout i grafici si comportano come tutti gli altri.

## Limiti, avanzamento e annullamento

- Al massimo **4.000 righe complete**. La matrice N × N (128.000.000 byte al limite) viene controllata prima di allocare qualsiasi cosa: a 4.001 righe il dialogo rifiuta l'analisi sul campo Variabili e dice quanta memoria servirebbe.
- Al massimo 50.000.000 valori (righe × variabili).
- Un budget di lavoro di 100.000.000.000 letture di distanze per BUILD e SWAP insieme (BUILD legge Σ (N − t) · N sui suoi k passi, un passaggio di SWAP legge k · (N − k) · N). Se il passaggio di SWAP successivo lo supererebbe, il calcolo si ferma, il dialogo torna sul campo Gruppi con il numero di scambi fatti e l'ultima somma, e non viene pubblicato nulla.

Durante il calcolo la barra di stato mostra l'ultimo passo BUILD o l'ultimo scambio con la somma e il miglioramento. **Annulla** viene controllato fra i blocchi della matrice, fra i passi BUILD e fra i blocchi di SWAP; un calcolo annullato non pubblica nulla e i risultati precedenti restano come erano. La ricetta viene salvata solo se il calcolo riesce.

## Velocità

Misure nel container di build (4 core, Python 3.13, NumPy 2.5), sei variabili, k = 8, con `python tests/bench_kmedoids.py`:

| Righe | Matrice | BUILD | SWAP (3 passaggi) | Silhouette | Analisi intera | Picco di memoria tracciata |
|---|---|---|---|---|---|---|
| 500 | 0,003 s | 0,003 s | 0,006 s | < 0,001 s | 0,07 s | 8 MB |
| 1.000 | 0,009 s | 0,011 s | 0,027 s | < 0,001 s | 0,11 s | 32 MB |
| 4.000 | 0,11 s | 0,28 s | 0,58 s | 0,007 s | 1,2 s | 289 MB |

Il rifiuto di 4.001 righe richiede circa 2 ms. Un annullamento durante la matrice, BUILD o SWAP a 4.000 righe chiude il calcolo in pochi millisecondi; nella finestra, dal clic su Annulla alla fine, 0,06–0,10 s. BUILD costa circa N² operazioni per passo, quindi un k grande richiede più tempo: a 4.000 righe, k = 100 richiede circa 5 s di BUILD e k = 400 circa 23 s.

## Non incluso

CLARA e le altre varianti a campione, FastPAM, altre distanze (Gower, correlazione), la standardizzazione dentro l'analisi, la scelta di k (silhouette su un intervallo di k) e l'assegnazione di righe nuove ai medoid esistenti.

## Bibliografia

Kaufman L., Rousseeuw P. J. (1990), *Finding Groups in Data: An Introduction to Cluster Analysis*, Wiley, capitolo 2. Rousseeuw P. J. (1987), Silhouettes: a graphical aid to the interpretation and validation of cluster analysis, *Journal of Computational and Applied Mathematics* 20, 53–65. Maechler M. et al., *cluster: Cluster Analysis Basics and Extensions* (`pam`).
