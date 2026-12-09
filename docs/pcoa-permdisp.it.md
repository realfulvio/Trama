# Coordinate principali e PERMDISP

Scegli **Analisi → Coordinate principali e PERMDISP…** (nella finestra delle analisi si trova in **Esplorazione e sintesi dei dati**, subito dopo la PERMANOVA). L'analisi lavora sulle distanze fra le righe e fa due cose:

- le **coordinate principali (PCoA)** dispongono le righe su pochi assi che ne conservano il più possibile le distanze, così la nuvola si può guardare in due dimensioni;
- la **PERMDISP** (facoltativa) verifica se i gruppi sono ugualmente dispersi: misura quanto ogni riga dista dal centroide del proprio gruppo e confronta queste distanze con un'ANOVA a una via, con p dalle permutazioni.

Le due domande non sono quelle della PERMANOVA. La PERMANOVA chiede se i gruppi occupano posizioni diverse nello spazio delle distanze; la PERMDISP chiede se sono dispersi allo stesso modo. Una PERMANOVA significativa con dispersioni molto diverse può dipendere dalla dispersione e non dalla posizione: per questo di solito si leggono insieme.

L'analisi scrive otto fogli e aggiunge due grafici collegati: l'ordinamento e, quando il test è attivo, le distanze dai centroidi. Il foglio di lavoro viene solo letto.

## Un esempio

`docs/examples/PCoA-PERMDISP.alab` contiene due fogli sintetici, analizzati entrambi con seme 147 e 999 permutazioni:

- `Comunità`: conteggi di cinque specie in 24 campioni di tre siti, distanza di Bray–Curtis. I campioni di `Margine` sono più dispersi di quelli di `Bosco` e `Prato` (distanza media dal centroide 0,41 contro 0,32); la PERMDISP dà F = 19,01 e p = 0,001. Il grafico di ordinamento mostra i segmenti da ogni campione al centroide del suo sito.
- `Misure`: pH, peso e densità di 30 soggetti in tre gruppi, distanza euclidea standardizzata. `Trattato 2` è il gruppo più disperso (distanza media 2,14 contro circa 0,8), F = 22,70 e p = 0,001. Un peso è vuoto, quindi quel soggetto compare fra le **Righe omesse** e N = 29.

I dati di collaudo consegnati sono in `tests/data/pcoa/` (`dati/euclidea.csv` e gli altri). Su `euclidea` (11 righe, tre gruppi, r11 ha Z vuoto) con la distanza euclidea:

| Asse | Autovalore | Inerzia (%) |
|---|---|---|
| 1 | 135,1874415511685 | 65,78464309059292 |
| 2 | 61,18201369089382 | 29,772269435958055 |
| 3 | 9,130544757937754 | 4,443087473449028 |

| Gruppo | N | Distanza media | DS delle distanze |
|---|---|---|---|
| A | 3 | 1,1146739375265573 | 0,3691246666081258 |
| B | 4 | 3,0318670996681845 | 0,7026444240150928 |
| C | 3 | 1,6355240204967083 | 0,5665025162351481 |

PERMDISP: somme dei quadrati 6,9946406668922405 (gruppi, 2 gdl) e 2,395483800597133 (residuo, 7 gdl), F = 10,219748648694802; con seme 147 e 999 permutazioni p = 0,017.

`oracolo.R` ricalcola i valori attesi con `cmdscale` e `vegan::betadisper` (vegan 2.6.4 concorda su tutti e cinque i casi) e `verifica.py` controlla l'uscita del motore (`python tests/pcoa_adapter.py out.tsv`) o della finestra rispetto ad `atteso.tsv`.

## Dati

Scheda **Dati**:

| Campo | Significato |
|---|---|
| Variabili | Almeno due colonne numeriche diverse, spuntate nell'elenco; l'ordine che dai è quello della ricetta. |
| Gruppo (facoltativo) | Colora i punti ed è necessario per il test. |
| Identificativo di riga (facoltativo) | Un'etichetta per i punti, le tabelle e la barra della selezione. Non entra mai nel calcolo; due righe con lo stesso identificativo restano due punti. |

I tre ruoli devono usare colonne diverse. Una riga con un valore vuoto, escluso, testuale o non finito in una qualsiasi variabile viene omessa per intero ed elencata con il motivo; se il gruppo è assegnato, viene omessa anche una riga senza livello del gruppo.

## Distanze

Nella scheda **Opzioni**:

- **Euclidea**: i valori così come sono. Una variabile con un'unità più grande pesa di più.
- **Euclidea (standardizzata)**: ogni variabile diventa (valore − media) / DS, con media e DS (divisore N − 1) calcolate sulle righe usate. Una colonna costante non si può standardizzare e il dialogo dice quale.
- **Bray–Curtis (correzione di Lingoes)**: Σ|x − y| / Σ(x + y) sui valori originali. I valori negativi vengono rifiutati indicando righe e colonne; una riga con tutti i valori a 0 è ammessa, due o più no, perché fra loro la dissimilarità non è definita. Bray–Curtis tiene matrici N × N ed è quindi limitata a **2.000 righe complete** (il dialogo e questa guida dichiarano lo stesso limite; niente viene sottocampionato).

Le dissimilarità di Bray–Curtis di solito non si possono rappresentare esattamente in uno spazio euclideo: la matrice doppiamente centrata ha autovalori negativi. Quando il più negativo supera il rumore di arrotondamento, la correzione di Lingoes aggiunge una costante c = −λmin a ogni dissimilarità al quadrato fuori diagonale (d' = √(d² + 2c)); il Riepilogo riporta l'autovalore minimo originale e c.

## Ordinamento

B = −½ J D² J con J = I − 11ᵀ/N; le coordinate delle righe sull'asse j sono v_j √λ_j per ogni autovalore positivo λ_j, e la quota di inerzia di un asse è λ_j / Σ λ positivi. Con le distanze euclidee Trama ottiene gli stessi assi da una SVD ridotta dei valori centrati, senza costruire matrici N × N. Il segno di ogni asse è fissato in modo che la sua coordinata più grande sia positiva: gli stessi dati danno sempre la stessa figura.

Quando tutte le righe usate sono identiche non c'è nessun asse positivo (rango zero): il Riepilogo lo dice e il grafico non è disponibile. Con un solo asse positivo il grafico mostra le righe lungo una linea orizzontale.

## PERMDISP

Spunta **Test della dispersione (PERMDISP)** per calcolare, per ogni riga, la distanza dal centroide del suo gruppo nello spazio di tutti gli assi positivi, e poi un'ANOVA a una via di queste distanze (somme dei quadrati, gdl, medie dei quadrati e F). Il test richiede un gruppo con almeno due livelli e almeno due righe complete per livello; altrimenti il dialogo spiega cosa manca, e togliendo la spunta si può eseguire comunque il solo ordinamento.

p viene dalle permutazioni dei residui del modello completo (come `vegan::permutest.betadisper`): i residui vengono rimescolati, sommati ai valori stimati e l'ANOVA viene ricalcolata. Una permutazione è estrema quando F* ≥ F − √ε, e p = (estreme + 1) / (B + 1). **Permutazioni** va da 99 a 9.999 (999 predefinito) e **Seme** è un intero: lo stesso seme con lo stesso numero di permutazioni dà lo stesso p, anche dopo aver riaperto il progetto.

**Correzione per la numerosità** moltiplica ogni distanza per √(n_g / (n_g − 1)), come `betadisper(bias.adjust = TRUE)`; è spenta in partenza.

Quando le distanze sono uguali dentro ogni gruppo la varianza residua è zero: F e p restano vuoti e la colonna Stato ne dice il motivo.

## Risultati e grafici

- **Riepilogo**: distanza, N, righe omesse, variabili, assi positivi, inerzia totale, autovalore minimo originale e costante di Lingoes, gruppi, F, p, permutazioni, permutazioni estreme, seme e stato.
- **Autovalori e inerzia**: ogni asse positivo con autovalore, quota e quota cumulata di inerzia.
- **Coordinate per osservazione**: una riga per osservazione con riga di origine, identificativo, gruppo e coordinate (al massimo 100 colonne di assi; il foglio Impostazioni lo segnala quando gli assi sono di più).
- **Distanze dai centroidi**, **Dispersione per gruppo** (N, media e DS delle distanze), **Tabella PERMDISP**.
- **Righe omesse** con il motivo, e **Impostazioni** con la ricetta e le formule.

Tutti i numeri sono mostrati, copiati ed esportati con tutte le cifre memorizzate.

Il **grafico di ordinamento** mostra due assi (1 e 2 in partenza) con la quota di inerzia nei titoli, un colore e un simbolo per gruppo, i centroidi dei gruppi (una sola voce in legenda) e, a scelta, un segmento da ogni punto al suo centroide. **Assi e segmenti…** nella pagina del grafico cambia gli assi, i centroidi e i segmenti: il grafico viene solo ridisegnato dal foglio delle coordinate, senza nuove decomposizioni né nuove permutazioni. Il **grafico della dispersione** mostra le distanze dal centroide per gruppo con la media di ogni gruppo.

Fai clic su un punto di uno dei due grafici per selezionarlo; la barra indica riga, identificativo e gruppo. Con il doppio clic, o con **Mostra righe sorgenti**, la sua riga viene selezionata nel foglio. Le righe sono ritrovate per identità, quindi funziona anche dopo aver riordinato il foglio o quando due righe hanno lo stesso identificativo. Per stile, esportazione (PNG, SVG, PDF) e layout i due grafici si comportano come tutti gli altri; l'anello della selezione non viene mai esportato.

Cambiare le variabili, le righe usate o la distanza ricalcola l'ordinamento. Cambiare solo il seme, il numero di permutazioni o la correzione, oppure un gruppo che lascia le stesse righe, riusa l'ultimo ordinamento.

## Velocità

Misure nel container di build (4 core): euclidea, 50.000 righe × 8 variabili in 5 gruppi, solo ordinamento circa 1 s e con 999 permutazioni circa 6 s, con un picco di memoria tracciata di circa 70 MiB (una sola matrice N × N occuperebbe 19 GB). Bray–Curtis, 1.500 × 8 con 999 permutazioni circa 0,8 s, e 2.000 righe circa 1,3 s. Il calcolo si può annullare; i risultati precedenti restano come erano.

## Non incluso

Permutazioni dentro i blocchi, confronti a coppie delle dispersioni, la mediana spaziale come centro e le righe supplementari proiettate sugli assi.

## Bibliografia

Gower J. C. (1966), Some distance properties of latent root and vector methods used in multivariate analysis, *Biometrika* 53, 325–338. Legendre P., Legendre L., *Numerical Ecology*, 3ª ed., Elsevier 2012, §9.3. Anderson M. J. (2006), Distance-based tests for homogeneity of multivariate dispersions, *Biometrics* 62, 245–253. Oksanen J. et al., *vegan: Community Ecology Package* (`cmdscale`, `betadisper`, `permutest.betadisper`).
