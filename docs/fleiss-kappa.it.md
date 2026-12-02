# Kappa di Fleiss

Scegli **Confronto tra gruppi → Concordanza tra più valutatori (kappa di Fleiss)** quando ogni soggetto riceve **tre o più giudizi nominali** e vuoi misurare quanto concordano oltre il caso. I valutatori non devono essere gli stessi per tutti i soggetti, ma ogni soggetto deve avere lo stesso numero di giudizi. Per due valutatori usa il [kappa di Cohen](cohen-kappa.md), che ha anche i pesi lineari e quadratici; per misure quantitative usa la [correlazione intraclasse](icc.md).

Il foglio viene solo letto: l'analisi non cambia nessuna cella.

## Un esempio

`esempio-iniziale.alab` (nel portabile in `docs/examples/kappa-fleiss.alab`, sorgente `tests/data/fleiss_kappa/`) ha due fogli con gli stessi dati; `docs/examples/Fleiss-per-categoria.alab` include anche le ricette salvate con il dettaglio per categoria, l'intervallo bootstrap e il grafico a punti.

Nel foglio **dati** quattro valutatori V1–V4 classificano sette soggetti come *A*, *B* o *C $*. S07 non ha il giudizio di V2, quindi viene scartato e restano sei soggetti con m = 4 giudizi. Il foglio **conteggi** riporta per gli stessi sei soggetti quanti valutatori hanno scelto ciascuna categoria:

| Soggetto | A | B | C $ | Pᵢ |
|---|---|---|---|---|
| S01 | 4 | 0 | 0 | 1 |
| S02 | 2 | 2 | 0 | 1/3 |
| S03 | 0 | 3 | 1 | 1/2 |
| S04 | 0 | 0 | 4 | 1 |
| S05 | 0 | 2 | 2 | 1/3 |
| S06 | 1 | 1 | 2 | 1/6 |

La concordanza osservata è P̄o = 5/9 ≈ 0,5556. Le proporzioni dei 24 giudizi sono 7/24, 8/24 e 9/24, quindi la concordanza attesa è P̄e = 97/288 ≈ 0,3368 e **κ = 63/191 ≈ 0,3298**. Con il dettaglio per categoria attivo, le tre categorie hanno κ = 9/17 ≈ 0,5294 (*A*), κ = 1/8 = 0,125 (*B*) e κ = 47/135 ≈ 0,3481 (*C $*). I due formati danno lo stesso risultato fino all'ultima cifra.

## Dati

Il dialogo ha due pagine. Nella pagina **Giudizi** scegli il formato:

| Campo | Significato |
|---|---|
| Formato dei dati | **Una colonna per valutatore** oppure **Conteggi per categoria**. Il dialogo propone il formato adatto al foglio. |
| Soggetto (facoltativo) | Una colonna che etichetta i soggetti nei fogli dei risultati e nel grafico. Non può essere anche una colonna di giudizi o di conteggi. Il dialogo propone una prima colonna di testo con valori tutti diversi. |
| Colonne dei valutatori | Con **Una colonna per valutatore**: tre o più colonne. Ogni cella è la categoria scelta da un valutatore. |
| Colonne dei conteggi per categoria | Con **Conteggi per categoria**: due o più colonne, una per categoria. Ogni cella conta i valutatori che hanno scelto quella categoria. Il nome della colonna è l'etichetta della categoria e l'ordine dell'elenco (Su, Giù, Alt+Su, Alt+Giù) è l'ordine di presentazione. |

L'elenco del formato non scelto resta nascosto con le sue spunte: la ricetta salva entrambi gli elenchi e un'analisi riaperta torna esattamente com'era.

Un **riquadro informativo** (mai un errore) segnala due colonne spuntate che hanno lo stesso valore in ogni riga, per esempio la stessa colonna duplicata con un altro nome. Segnala anche colonne di valutatori che contengono solo interi con lo stesso totale per riga, perché probabilmente sono conteggi.

### Una colonna per valutatore

* Le categorie seguono le regole del kappa di Cohen. Il testo resta com'è scritto, spazi e simboli compresi (`C $`, `_x_{1}`). Un numero intero si scrive senza decimali (`1`, anche per `1,0`), gli altri numeri nella forma esatta più breve (`2.5`) e i valori logici come `True` e `False`.
* Testo e numeri sono categorie diverse: il testo `01` e il numero `1` restano distinti. Due categorie di tipo diverso con la stessa etichetta, come il testo `1` e il numero `1`, vengono rifiutate e non unite.
* Si usano **solo i soggetti completi**. Un giudizio vuoto, escluso o fatto solo di spazi scarta il soggetto, che compare nel foglio dei soggetti scartati con la riga del foglio e le colonne mancanti.
* Ordine automatico delle categorie: numeri crescenti, poi False e True, poi testo senza distinguere maiuscole.

### Conteggi per categoria

* Ogni conteggio deve essere un **intero da 0 in su**. 4,0 vale 4. Un valore frazionario (1,5), negativo, infinito, testuale o logico ferma l'analisi sul campo dei conteggi, con riga e colonna. Non viene mai arrotondato.
* Un conteggio **vuoto o escluso non vale zero**: il soggetto viene scartato ed elencato con il motivo.
* Tutti i soggetti usati devono avere lo **stesso totale m ≥ 3**. Un totale diverso viene rifiutato e il messaggio indica le due righe.

Le esclusioni del progetto arrivano all'analisi come celle vuote e seguono la regola del formato. I filtri di **Visualizza → Filtra righe…** cambiano solo le righe mostrate: come per le altre analisi, il calcolo usa tutto il foglio e le esclusioni.

## Calcolo

Con N soggetti, m giudizi per soggetto e nᵢⱼ il numero di giudizi del soggetto i nella categoria j:

```text
Pᵢ = Σⱼ nᵢⱼ(nᵢⱼ − 1) / (m(m − 1))
P̄o = media dei Pᵢ
pⱼ = Σᵢ nᵢⱼ / (N·m)
P̄e = Σⱼ pⱼ²
κ  = (P̄o − P̄e) / (1 − P̄e)
```

Pᵢ è la quota di coppie di giudizi concordi del soggetto i. La concordanza attesa usa le **proporzioni marginali comuni** pⱼ di tutti i giudizi, come nella definizione di Fleiss (1971): non c'è una distribuzione marginale per valutatore. Tutte le somme sono interi esatti e ogni valore è arrotondato una sola volta. Il kappa coincide con `statsmodels.stats.inter_rater.fleiss_kappa(..., method="fleiss")`.

* Il kappa può essere **negativo**, quando i giudizi concordano meno del caso.
* Quando tutti i giudizi cadono in una sola categoria P̄e = 1 e il kappa è **non stimabile**: lo Stato lo dice e le concordanze restano visibili.
* Etichette, ordine delle categorie e ordine dei valutatori non cambiano κ né l'intervallo.

### Kappa per singola categoria

Nella pagina **Intervallo e grafico**, l'opzione **Kappa per categoria** è inizialmente spenta, così le ricette già salvate conservano il comportamento precedente. Quando è attiva, per ogni categoria j si calcolano:

```text
pⱼ = Σᵢ nᵢⱼ / (N·m)
qⱼ = Σᵢ nᵢⱼ(nᵢⱼ − 1) / [N·m(m − 1)]
κⱼ = (qⱼ − pⱼ²) / [pⱼ(1 − pⱼ)]
```

* La media delle κⱼ ponderata con i pesi positivi pⱼ(1 − pⱼ) coincide esattamente con il kappa globale.
* Per una categoria **vuota** (pⱼ = 0, per esempio una colonna di soli zeri nel formato conteggi) o **unanime** (pⱼ = 1), la riga resta presente in tabella con Stato esplicito e κ vuota, senza alterare le altre categorie.
* Il kappa di categoria può essere **negativo** in caso di disaccordo sistematico.

### Intervallo bootstrap

Nella pagina **Intervallo e grafico** scegli **Bootstrap percentile** per l'intervallo di confidenza. Livello (default 95%, accetta la virgola), Repliche (da 199 a 20.000, default 1.999) e Seme (da 0 a 2⁶⁴ − 1) compaiono solo con il bootstrap. Quando sono nascosti non vengono controllati e conservano il loro contenuto.

Ogni replica estrae N **soggetti interi** con reinserimento, non singoli giudizi. I soggetti con lo stesso vettore di conteggi sono intercambiabili, quindi l'estrazione avviene con una multinomiale sui vettori distinti. La distribuzione è la stessa dell'estrazione degli indici di riga ed è più rapida con molti soggetti. Una replica in cui tutti i giudizi cadono in una sola categoria è **non stimabile**: viene contata a parte e non entra nell'intervallo. L'intervallo è percentile bilaterale con interpolazione lineare fra le statistiche d'ordine, la stessa regola di `numpy.quantile(..., method="linear")`, calcolata in frazioni esatte. Servono almeno **due repliche valide**. Lo stesso seme dà lo stesso intervallo e un calcolo con il bootstrap ha il pulsante **Annulla**.

Quando **Kappa per categoria** è attivo insieme al bootstrap, le repliche per categoria **riusano esattamente gli stessi soggetti ricampionati** del kappa globale senza modificare la sequenza globale. Per ciascuna categoria viene registrato il numero di repliche valide (0 < pⱼ* < 1) e non stimabili, applicando lo stesso criterio di almeno due repliche valide per l'intervallo.

## Risultati

1. **Kappa di Fleiss**: Soggetti, Soggetti scartati, Giudizi per soggetto, Categorie, Concordanza osservata, Concordanza attesa, Kappa, IC inferiore, IC superiore, Repliche valide, Repliche non stimabili e Stato. Lo Stato può essere *OK*, *Non stimabile*, *Nessun intervallo: meno di 2 repliche valide* oppure *Nessun intervallo: in ogni replica tutti i giudizi sono in una sola categoria*.
2. **Categorie**: per ogni categoria l'etichetta originale, il numero di giudizi e la proporzione pⱼ. Con **Kappa per categoria** attivo compaiono anche **Concordanza coppie (q)**, **Kappa**, **IC inferiore**, **IC superiore**, **Repliche valide**, **Repliche non stimabili** e **Stato** (compresi gli esiti espliciti per categoria vuota, unanime o con intervallo non stimabile).
3. **Soggetti**: riga di origine, soggetto, conteggio per categoria e concordanza Pᵢ. Se un'etichetta coincide con il nome di una colonna fissa (Source row, Subject, Agreement), le colonne delle categorie diventano `Count · etichetta`.
4. **Soggetti scartati** (solo se ce ne sono): riga di origine, soggetto, motivo e colonne vuote o escluse.
5. **Impostazioni**: formato, colonne, ordine delle categorie, regole, formule, dettaglio per categoria, tipo di grafico e impostazioni del bootstrap.

A schermo ogni numero reale mostra tutte le sue cifre (la forma più breve che rilegge lo stesso valore, per esempio 0.3298429319371728), salvo che tu scelga un formato numerico per la colonna. Anche la copia e l'esportazione CSV conservano tutte le cifre.

Il **grafico** (opzione **Mostra grafico**, attiva di default) mostra:

* **Concordanza per soggetto** (unico grafico quando **Kappa per categoria** è spento): la quota di coppie concordi Pᵢ di ogni soggetto fino a 40 soggetti, oppure la distribuzione di Pᵢ oltre 40 soggetti, con linee tratteggiate per la concordanza osservata e attesa.
* **Kappa per categoria** (selezionabile dal campo **Grafico** quando **Kappa per categoria** e **Mostra grafico** sono attivi): grafico a punti orizzontale nell'ordine esatto delle categorie, con linea di riferimento a zero, linea del κ globale, supporto per κ negative, intervalli bootstrap facoltativi ed etichetta leggibile per categorie o intervalli non stimabili.

Il testo del foglio è disegnato letteralmente (`$`, `_` e parentesi graffe non sono formule). **Formato grafico** e **Ispettore** cambiano testi e aspetto senza ricalcolare. Anche passare tra le viste dei risultati e il grafico, nascondere/mostrare il grafico o cambiare il tipo di grafico non ripete il bootstrap, perché le repliche già estratte per gli stessi dati e lo stesso seme vengono riusate.

Modificare o escludere una cella ricalcola l'analisi e un Annulla la riporta allo stato precedente. La ricetta si salva con il progetto e dopo la riapertura i risultati sono identici.

## Limiti

100.000 soggetti completi, da 3 a 200 giudizi per soggetto, 50 categorie, 200 colonne di valutatori e 5.000.000 di righe nel foglio. Il tempo delle repliche bootstrap cresce con il numero di vettori di conteggi distinti, non con il numero di soggetti, e il calcolo per categoria riusa la stessa estrazione senza ripetere il ricampionamento.

## Non incluso

Concordanza pesata o ordinale, valori p ed errori standard asintotici, soggetti con un numero diverso di giudizi e un editor dell'ordine per le categorie nel formato a colonne per valutatore.

## Bibliografia

* J. L. Fleiss (1971), *Measuring nominal scale agreement among many raters*, Psychological Bulletin 76, 378–382.
* J. L. Fleiss, B. Levin, M. C. Paik (2003), *Statistical Methods for Rates and Proportions*, 3ª ed., cap. 18, Wiley.
