# Coordinate principali e PERMDISP

Scegli **Analisi → Coordinate principali e PERMDISP…** (nella finestra delle analisi si trova in **Esplorazione e sintesi dei dati**, subito dopo la PERMANOVA). L'analisi lavora sulle distanze fra le righe e fa due cose:

- le **coordinate principali (PCoA)** dispongono le righe su pochi assi che ne conservano il più possibile le distanze, così la nuvola si può guardare in due dimensioni;
- la **PERMDISP** (facoltativa) verifica se i gruppi sono ugualmente dispersi: misura quanto ogni riga dista dal centroide o dalla mediana spaziale del proprio gruppo e confronta queste distanze con un'ANOVA a una via, con p dalle permutazioni.

Le due domande non sono quelle della PERMANOVA. La PERMANOVA chiede se i gruppi occupano posizioni diverse nello spazio delle distanze; la PERMDISP chiede se sono dispersi allo stesso modo. Una PERMANOVA significativa con dispersioni molto diverse può dipendere dalla dispersione e non dalla posizione: per questo di solito si leggono insieme.

L'analisi scrive otto fogli, più **Dispersioni a coppie** quando i confronti sono richiesti e **Mediana spaziale** quando si sceglie quel centro, e aggiunge due grafici collegati: l'ordinamento e, quando il test è attivo, le distanze dal centro. Il foglio di lavoro viene solo letto. Un progetto salvato prima di blocchi e coppie si riapre sul test dei residui, senza coppie. Un progetto salvato senza centro della dispersione si riapre sul centroide.

## Un esempio

`docs/examples/PCoA-PERMDISP.alab` contiene due fogli sintetici, analizzati entrambi con seme 147 e 999 permutazioni:

- `Comunità`: conteggi di cinque specie in 24 campioni di tre siti, distanza di Bray–Curtis. I campioni di `Margine` sono più dispersi di quelli di `Bosco` e `Prato` (distanza media dal centroide 0,41 contro 0,32); la PERMDISP dà F = 19,01 e p = 0,001. Il grafico di ordinamento mostra i segmenti da ogni campione al centroide del suo sito.
- `Misure`: pH, peso e densità di 30 soggetti in tre gruppi, distanza euclidea standardizzata. `Trattato 2` è il gruppo più disperso (distanza media 2,14 contro circa 0,8), F = 22,70 e p = 0,001. Un peso è vuoto, quindi quel soggetto compare fra le **Righe omesse** e N = 29.

`docs/examples/PCoA-PERMDISP-mediana.alab` usa la mediana spaziale. `Misure` è una nuvola euclidea le cui mediane sono punti già presenti nei dati (gruppi A e B, una colonna di blocco, enumerazione completa). `Lingoes` è una piccola nuvola di Bray–Curtis con la correzione di Lingoes. La riga incompleta di `Misure` è elencata fra le **Righe omesse**.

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

I casi della mediana spaziale sono in `tests/data/pcoa/mediana/` (`mediana.csv`, `lingoes.csv`, `oracolo.py`, `atteso.json`, `verifica.py`). Il riferimento archiviato è l'oracolo Python, che restituisce un punto dei dati esattamente quando soddisfa la condizione di subgradiente. `oracolo.R` è un secondo confronto con `vegan::betadisper(type = "median")` (vegan 2.7-8). Quel solutore può fermarsi prima di una mediana che è uno dei punti dei dati, quindi una distanza che l'oracolo riporta come 0 può essere una frazione di milionesimo in vegan. Il motore segue l'oracolo Python.

## Dati

Scheda **Dati**:

| Campo | Significato |
|---|---|
| Variabili | Almeno due colonne numeriche diverse, spuntate nell'elenco; l'ordine che dai è quello della ricetta. |
| Gruppo (facoltativo) | Colora i punti ed è necessario per il test. |
| Blocco (facoltativo) | Limita le permutazioni condizionali e i confronti a coppie agli scambi dentro un blocco. Un blocco mancante o escluso omette la riga. Il numero 1, il decimale 1,0 e il testo "1" sono blocchi diversi. Un blocco di una riga resta un blocco a sé e non viene unito agli altri. |
| Identificativo di riga (facoltativo) | Un'etichetta per i punti, le tabelle e la barra della selezione. Non entra mai nel calcolo; due righe con lo stesso identificativo restano due punti. |

I ruoli devono usare colonne diverse. Una riga con un valore vuoto, escluso, testuale o non finito in una qualsiasi variabile viene omessa per intero ed elencata con il motivo; se il gruppo o il blocco è assegnato, viene omessa anche una riga senza quel livello.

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

Spunta **Test della dispersione (PERMDISP)** per calcolare, per ogni riga, la distanza dal centro del suo gruppo nello spazio di tutti gli assi positivi, e poi un'ANOVA a una via di queste distanze (somme dei quadrati, gdl, medie dei quadrati e F). Il test richiede un gruppo con almeno due livelli e almeno due righe complete per livello; altrimenti il dialogo spiega cosa manca, e togliendo la spunta si può eseguire comunque il solo ordinamento.

I progetti con mediana spaziale richiedono Trama 0.151 o successiva. Questo evita che le versioni precedenti calcolino il centroide senza avvisare. I progetti con centroide mantengono la compatibilità precedente.

Il **centro della dispersione** è **Centroide** (il valore iniziale) o **Mediana spaziale**. La mediana spaziale di un gruppo minimizza la somma delle distanze euclidee da quel punto alle righe del gruppo, usando tutti gli assi positivi. Il grafico può mostrarne solo due; le distanze del test usano comunque tutti gli assi. Un gruppo che sta su una retta usa la mediana univariata, e con un numero pari di punti il punto medio dei due valori centrali. Un punto dei dati che soddisfa la condizione di subgradiente viene restituito come quella riga. Altrimenti parte un'iterazione di Weiszfeld modificata, in scala, così il criterio di convergenza è relativo alla grandezza del gruppo, con un limite di iterazioni e un controllo di annullamento a ogni passo. Se un gruppo non converge, il Riepilogo e il foglio Impostazioni lo nominano, F e p restano vuoti, e non vengono pubblicate né le distanze né un centro provvisorio. Il centro scelto resta fisso durante le permutazioni e i confronti a coppie. Cambiare solo il centro riusa l'ordinamento già calcolato. La correzione per la numerosità moltiplica le distanze dopo che il centro è noto; le coordinate memorizzate del centro non vengono scalate.

Lo **schema di permutazione** sceglie come si ottiene il p omnibus.

- **Permutazione dei residui** (il predefinito, come `vegan::permutest.betadisper`): i residui di distanza ~ gruppo sono rimescolati su tutto il campione, gli stessi gruppi vengono adattati di nuovo e si calcola F*. I centroidi osservati restano fissi. Una colonna di blocco filtra ancora le righe, ma non restringe questo rimescolamento. p = (estreme + 1) / (B + 1).
- **Permutazione condizionale delle distanze**: le distanze osservate sono rimescolate dentro ogni blocco. Centroidi ed etichette dei gruppi restano sulle righe in cui sono stati stimati, quindi il risultato è condizionato a quelle distanze. Senza colonna di blocco tutto il campione è un solo blocco. Se ogni blocco ha una sola riga, niente si può muovere: F resta e p resta vuoto.

**Permutazioni condizionali** è **Enumerazione completa** o **Monte Carlo**. L'enumerazione elenca ogni ordine degli indici dentro ogni blocco, identità compresa, che riproduce la F osservata. Si ferma, senza rifiutare l'analisi, quando il prodotto dei fattoriali dei blocchi supera 100.000 o quando quel prodotto per N supera 500.000.000: p resta vuoto, l'ANOVA osservata resta e il foglio Impostazioni dice quale limite è stato superato. L'enumerazione usa p = estreme / totale. Il Monte Carlo estrae B ordini da `numpy.random.Generator(PCG64(seed))`, con random(n_b) chiavi dentro ogni blocco nell'ordine dei blocchi, e usa p = (estreme + 1) / (B + 1). Una richiesta Monte Carlo oltre il budget di lavoro è rifiutata prima di qualsiasi estrazione.

Una permutazione è estrema quando F* ≥ F − √ε (ε di float64). **Permutazioni** va da 99 a 9.999 (999 predefinito) e **Seme** è un intero da 0 a 2^64 − 1. Restano nascosti quando il calcolo non estrae (enumerazione completa condizionale). Lo stesso seme con lo stesso B dà lo stesso p, anche dopo aver riaperto il progetto. L'omnibus e ogni confronto a coppie avviano un proprio generatore da quel seme.

**Correzione per la numerosità** moltiplica ogni distanza per √(n_g / (n_g − 1)), come `betadisper(bias.adjust = TRUE)`; è spenta in partenza.

Quando le distanze sono uguali dentro ogni gruppo la varianza residua è zero: F e p restano vuoti e la colonna Stato ne dice il motivo.

## Dispersioni a coppie

**Confronti** offre **Nessuno** (il predefinito), **Tutte le coppie** o **Contro il riferimento**. La scelta è salvata nel progetto. Le coppie usano sempre lo schema condizionale sopra, con la stessa enumerazione o lo stesso Monte Carlo, lo stesso B e lo stesso seme, anche quando l'omnibus permuta i residui.

Per una coppia A/B l'ANOVA a due gruppi usa le distanze dal centro scelto nel fit globale, limitate alle righe dei due gruppi. Quelle distanze sono poi permutate dentro i blocchi della coppia (i blocchi vuoti si tolgono, gli altri si rinumerano). Il centro non viene stimato di nuovo. Le etichette sono ordinate alfabeticamente, quindi l'ordine del foglio è A–B, A–C, B–C. La **differenza (B − A)** è la distanza media della seconda etichetta meno la distanza media della prima.

Il foglio riporta N e la media di ciascun gruppo, quella differenza, F, i gradi di libertà del numeratore e del residuo, il conteggio delle estreme, il numero di assegnazioni, p, il p di Holm e, quando p non è stato calcolato, il motivo. Holm si applica solo alle coppie di cui esiste p: quei p sono ordinati in modo crescente (i pari tengono l'ordine), moltiplicati per (m − rango) con rango che parte da 0, sostituiti dal massimo cumulato e limitati a 1. Una coppia non è stimabile quando ogni suo blocco ha una sola riga, quando la sua enumerazione supera uno dei due limiti, o quando la sua varianza residua è 0. Un blocco che contiene un solo gruppo, con più righe, è un test valido: ogni riassegnazione lascia F invariata e p è 1.

## Risultati e grafici

- **Riepilogo**: distanza, N, righe omesse, variabili, assi positivi, inerzia totale, autovalore minimo originale e costante di Lingoes, gruppi, F, p, permutazioni, permutazioni estreme, seme e stato.
- **Autovalori e inerzia**: ogni asse positivo con autovalore, quota e quota cumulata di inerzia.
- **Coordinate per osservazione**: una riga per osservazione con riga di origine, identificativo, gruppo e coordinate (al massimo 100 colonne di assi; il foglio Impostazioni lo segnala quando gli assi sono di più).
- **Distanze dai centroidi**, **Dispersione per gruppo** (N, media e DS delle distanze), **Tabella PERMDISP**. Con la mediana spaziale il foglio delle distanze tiene quel titolo, così un grafico collegato salvato con quel nome si riapre, e la colonna è **Distanza dalla mediana spaziale**.
- **Mediana spaziale**, una riga per gruppo, solo quando quel centro è stato calcolato. Le coordinate sono la mediana dello spazio completo, scritte sugli assi che mostra il foglio delle coordinate (al massimo 100). Non sono una mediana ricalcolata nelle due dimensioni disegnate. Posizioni dei punti, autovalori e inerzia restano quelli della PCoA originale.
- **Dispersioni a coppie**, solo quando i confronti sono stati richiesti e il test è stato eseguito.
- **Righe omesse** con il motivo, e **Impostazioni** con la ricetta e le formule.

Tutti i numeri sono mostrati, copiati ed esportati con tutte le cifre memorizzate.

Il **grafico di ordinamento** mostra due assi (1 e 2 in partenza) con la quota di inerzia nei titoli, un colore e un simbolo per gruppo, i centroidi dei gruppi (una sola voce in legenda) e, a scelta, un segmento da ogni punto al suo centroide. Con la mediana spaziale la legenda dice **Mediane spaziali**, la stella è la proiezione della mediana dello spazio completo sui due assi disegnati, e i segmenti finiscono in quel punto memorizzato. **Assi e segmenti…** nella pagina del grafico cambia gli assi, i centri e i segmenti: il grafico viene solo ridisegnato dal foglio delle coordinate, senza nuove decomposizioni né nuove permutazioni. Per la mediana spaziale le caselle dicono **Mostra le mediane spaziali** e **Segmenti da ogni punto alla sua mediana spaziale**; i nomi salvati nel progetto restano quelli dei centroidi. Il **grafico della dispersione** mostra le distanze dal centro per gruppo con la media di ogni gruppo, e il titolo segue il centro.

Fai clic su un punto di uno dei due grafici per selezionarlo; la barra indica riga, identificativo e gruppo. Con il doppio clic, o con **Mostra righe sorgenti**, la sua riga viene selezionata nel foglio. Le righe sono ritrovate per identità, quindi funziona anche dopo aver riordinato il foglio o quando due righe hanno lo stesso identificativo. Per stile, esportazione (PNG, SVG, PDF) e layout i due grafici si comportano come tutti gli altri; l'anello della selezione non viene mai esportato.

Cambiare le variabili, le righe usate o la distanza ricalcola l'ordinamento. Cambiare schema, seme, numero di permutazioni, coppie, correzione per la numerosità o centro della dispersione riusa l'ultimo ordinamento se restano le stesse righe. Una colonna di blocco che toglie una riga (blocco mancante o escluso) è una maschera nuova e un ordinamento nuovo. I grafici collegati continuano a leggere i fogli già calcolati.

## Velocità

Misure nel container di build (4 core): euclidea, 50.000 righe × 8 variabili in 5 gruppi, solo ordinamento circa 1 s e con 999 permutazioni circa 6 s, con un picco di memoria tracciata di circa 70 MiB (una sola matrice N × N occuperebbe 19 GB). Bray–Curtis, 1.500 × 8 con 999 permutazioni circa 0,8 s, e 2.000 righe circa 1,3 s.

Su questo notebook (Python 3.13.14, numpy 2.5.4): euclidea, 50.000 righe × 6 risposte in 8 gruppi, con il campione Monte Carlo più grande ammesso, B = 9.999. Sono 499.950.000 distanze permutate, dentro il limite di 500.000.000. Il calcolo ha impiegato 50,13 s, con un picco tracciato di 73,5 MiB e un picco del processo di 292 MB, e non ha allocato una matrice N × N. Annullare a 0,5 s di una seconda esecuzione l’ha fermato in 0,182 s senza pubblicare nulla. B = 10.000 è rifiutato prima di qualsiasi permutazione perché è fuori da 99–9.999.

Su questo notebook (Python 3.13.14, numpy 2.5.4) la mediana spaziale di 50.000 righe euclidee × 6 variabili in 5 gruppi, con B = 99 permutazioni dei residui, ha impiegato 2,15 s, con un picco tracciato di 72,3 MiB e un picco del processo di 273 MB, e non ha allocato una matrice N × N. Bray–Curtis al limite di 2.000 righe, 6 variabili, 5 gruppi, B = 99, ha impiegato 29,68 s, con un picco tracciato di 153,1 MiB e un picco del processo di 386 MB. Quella nuvola aveva 1.998 assi positivi, quindi la mediana è calcolata in quasi tutto lo spazio corretto. `python tests/bench_pcoa.py --only-median`.

Il calcolo si può annullare; i risultati precedenti restano come erano.

## Non incluso

Le righe supplementari proiettate sugli assi.

## Bibliografia

Gower J. C. (1966), Some distance properties of latent root and vector methods used in multivariate analysis, *Biometrika* 53, 325–338. Legendre P., Legendre L., *Numerical Ecology*, 3ª ed., Elsevier 2012, §9.3. Anderson M. J. (2006), Distance-based tests for homogeneity of multivariate dispersions, *Biometrics* 62, 245–253. Weiszfeld E. (1937), Sur le point pour lequel la somme des distances de n points donnés est minimum, *Tôhoku Mathematical Journal* 43, 355–386. Vardi Y., Zhang C.-H. (2000), The multivariate L1-median and associated data depth, *Proceedings of the National Academy of Sciences* 97, 1423–1426. Oksanen J. et al., *vegan: Community Ecology Package* (`cmdscale`, `betadisper`, `permutest.betadisper`).
