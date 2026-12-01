# Q di Cochran per misure ripetute

Scegli **Confronto fra gruppi → Q di Cochran per misure ripetute** quando gli stessi soggetti danno una risposta **binaria** (0 o 1) in **tre o più** condizioni, per esempio quattro visite, e vuoi sapere se la proporzione di 1 cambia fra le condizioni. Per due condizioni usa [Proporzioni appaiate](paired-proportions.md) (McNemar). Questo Q non è il Q di eterogeneità della [meta-analisi](meta-analysis.md).

## Dati

Una riga per soggetto.

| Campo | Significato |
|---|---|
| Soggetto (facoltativo) | Una colonna descrittiva che serve solo a etichettare le righe dei soggetti omessi. Un'etichetta vuota è ammessa. Non può essere anche una condizione. |
| Condizioni (in ordine) | Tre o più colonne con valori **0** o **1**. Spuntale nell'elenco; **Su** e **Giù** (oppure **Alt+Su** e **Alt+Giù** sulla riga corrente) ne fissano l'ordine, che è l'ordine delle tabelle, delle coppie e delle barre. |

Le celle possono essere numeri o testi come `1`, `0`, `1,0`. Qualsiasi altro valore (2, `sì`, un booleano, un valore infinito) ferma l'analisi prima di ogni calcolo, sul campo Condizioni, con la colonna e la riga del foglio. Una colonna scelta due volte viene rifiutata. Con **due** condizioni il dialogo mostra una nota e rimanda a Proporzioni appaiate; con meno di due chiede di sceglierne tre.

Un soggetto con una cella **vuota o esclusa** in una delle condizioni scelte viene **omesso per intero**: il test globale, le proporzioni e ogni confronto a coppie usano gli stessi soggetti completi. I soggetti omessi sono elencati con la riga del foglio (contata da 1) e le condizioni vuote. I soggetti che rispondono sempre allo stesso modo restano: contano nelle proporzioni e non aggiungono nulla a Q.

Il dialogo propone come Soggetto una prima colonna di testo e come condizioni tutte le colonne che contengono solo 0, 1 e celle vuote. Le altre colonne partono non spuntate.

## Test

Con k condizioni, rᵢ gli 1 del soggetto i, Sⱼ gli 1 della condizione j e T = Σ rᵢ:

  Q = (k − 1)·(k·Σ Sⱼ² − T²) / (k·T − Σ rᵢ²)

con distribuzione **chi quadrato asintotica** a k − 1 gradi di libertà. Tutte le somme sono interi esatti. Per dati 0/1 Q coincide con la statistica di Friedman corretta per i pareggi.

* Se ogni soggetto dà la stessa risposta in tutte le condizioni il denominatore è zero: **Q e p restano vuoti** e la Nota spiega il motivo.
* Se i totali di colonna sono uguali e almeno un soggetto varia, **Q = 0 e p = 1**.

### Confronti a coppie (opzione)

**Confronti a coppie con McNemar esatto e correzione di Holm** confronta ogni coppia di condizioni, nell'ordine scelto, sugli stessi soggetti completi di Q. **b** conta i soggetti con 0 nella prima condizione e 1 nella seconda, **c** il contrario. p è il p esatto bilaterale di McNemar (lo stesso codice di Proporzioni appaiate); con b + c = 0 vale 1. **p (Holm)** applica la correzione step-down di Holm su tutte le k(k − 1)/2 coppie. Cambiare l'ordine delle condizioni riordina le righe e scambia b e c dentro una coppia; non cambia mai un p.

## Risultati

* **Test Q di Cochran**: Soggetti, Soggetti omessi, Condizioni, Q, gdl, p, Distribuzione e Nota.
* **Q di Cochran: condizioni**: Condizione, Successi, N e Proporzione (Successi / N) per ogni condizione.
* **Q di Cochran: soggetti omessi** (solo se qualche soggetto è omesso): Riga di origine, Soggetto e le condizioni vuote o escluse.
* **Q di Cochran: McNemar a coppie** (con l'opzione): Prima, Seconda, b, c, p e p (Holm).

Ogni numero conserva le cifre del calcolo; copia ed esportazione le scrivono tutte.

Il **grafico** facoltativo mostra la proporzione osservata di ogni condizione come barra, nell'ordine scelto, con l'etichetta successi/N. È un normale grafico di Trama: Ispettore e Formato grafico funzionano.

Modificare una cella, escluderla o annullare ricalcola l'analisi; la ricetta si salva con il progetto e il risultato è identico dopo la riapertura.

## Non incluso

Versioni esatte o per permutazione di Q, intervalli di confidenza per le proporzioni o le loro differenze, altre correzioni per la molteplicità e risposte categoriali con più di due livelli.

## Bibliografia

* W. G. Cochran (1950), *The comparison of percentages in matched samples*, Biometrika 37, 256–266.
* S. Holm (1979), *A simple sequentially rejective multiple test procedure*, Scandinavian Journal of Statistics 6, 65–70.
* Q. McNemar (1947), *Note on the sampling error of the difference between correlated proportions or percentages*, Psychometrika 12, 153–157.
