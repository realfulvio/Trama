# Regressione di Deming

[Indice delle guide](indice.md) · [English](deming-multiseries-093.md)

Usa **Regressione e curve → Regressione di Deming** quando sia X sia Y sono misurate con errore, tipicamente quando confronti due metodi di misura sugli stessi campioni. La regressione ordinaria presuppone X senza errore; quando non è così, la pendenza ordinaria viene schiacciata verso zero. La regressione di Deming tiene conto dell'errore su entrambi gli assi.

Per confrontare due metodi senza ipotesi sulla distribuzione degli errori vedi la [regressione di Passing–Bablok](passing-bablok.md); per confrontare le pendenze di due rette di Deming sugli stessi campioni, il [confronto appaiato di due rette di Deming](deming-paired.md).

## Dati e opzioni

Il dialogo ha tre pagine, **Variabili**, **Incertezza** e **Risultati**.

| Campo | A cosa serve |
|---|---|
| X, Y | Le due colonne numeriche. Si usano solo le righe con entrambi i valori. |
| Serie Y | Facoltativo, fino a 12 colonne: più Y adattate separatamente contro la stessa X. Vuoto vuol dire la sola Y. |
| Specifica dell'incertezza | **Rapporto tra le varianze** (predefinito) o **SD note**. |
| Varianza dell'errore Y / X | Con Rapporto tra le varianze: il rapporto λ fra le varianze dell'errore di misura di Y e di X. 1 vuol dire che i due metodi sono ugualmente precisi. |
| SD dell'errore X, SD dell'errore Y | Con SD note: le deviazioni standard dell'errore di misura di ciascun metodo, nelle sue unità (da studi di ripetibilità, non dalla dispersione dei dati). Trama usa λ = (SD_Y / SD_X)². |
| Intervalli dei parametri | **Nessuno** (predefinito) o **Jackknife (t)**. |
| Livello di confidenza (%) | Predefinito 95. |
| Retta di identità | Disegna la retta y = x, utile per confrontare metodi sulla stessa scala. |
| Mostra le proiezioni | Collega ogni punto al punto della retta in cui il modello di Deming lo colloca. |

Con più serie Y la stessa incertezza vale per tutte, quindi ha senso solo se le serie hanno unità e precisione simili.

## Esempio

Dieci campioni misurati con il metodo A (X) e il metodo B (Y):

| A | 52 | 68 | 75 | 91 | 104 | 118 | 133 | 147 | 160 | 182 |
|---|---|---|---|---|---|---|---|---|---|---|
| B | 55 | 70 | 80 | 95 | 110 | 121 | 140 | 155 | 166 | 191 |

Con **Rapporto tra le varianze** 1 e **Jackknife (t)**:

| | Stima | ES | IC 95% |
|---|---:|---:|---|
| Pendenza | 1,0449 | 0,0095 | da 1,0235 a 1,0663 |
| Intercetta | 0,221 | 1,127 | da −2,329 a 2,771 |

L'intervallo della pendenza non comprende 1, quindi B legge circa il 4,5% più di A su tutto l'intervallo (una differenza proporzionale); l'intervallo dell'intercetta comprende 0, quindi non c'è segno di uno scarto costante. Con **SD note** 2 (A) e 3 (B), λ = 2,25 e la pendenza diventa 1,0448: qui il risultato dipende poco da λ, perché i dati stanno vicini a una retta.

## Come si calcola

La regressione di Deming cerca la retta che rende minima λ·(x − x\*)² + (y − y\*)², dove (x\*, y\*) è il punto della retta attribuito a ogni osservazione. Con λ = 1 sono le distanze perpendicolari (regressione ortogonale). Il risultato dipende dalle SD solo attraverso λ.

Gli intervalli **Jackknife (t)** rifanno il calcolo togliendo una coppia alla volta e usano la dispersione di quelle stime con una distribuzione t a n − 1 gradi di libertà. Servono almeno quattro coppie.

Con **Mostra le proiezioni** ogni punto è collegato a

x\* = x + b·r / (λ + b²),  y\* = a + b·x\*,  con r = y − a − b·x.

## Risultati

I nomi dei fogli restano in inglese anche con l'interfaccia in italiano.

* **Deming regression**: N, pendenza, intercetta, il λ usato (e le SD, con SD note) e, con il jackknife, ES e intervallo di pendenza e intercetta. Con più serie, una riga per serie; **Interval status** spiega un intervallo mancante.
* **Data**: i valori usati.
* **Pairs**: ogni coppia con la riga d'origine, la Y adattata, il residuo verticale e, con le proiezioni, il punto proiettato.

Il grafico mostra i punti, la retta e, a scelta, la retta di identità e le proiezioni; con più serie ognuna ha colore, marcatore e retta propri.

## Come leggere il risultato

* Per confrontare due metodi guarda entrambi gli intervalli: pendenza diversa da 1 vuol dire una differenza proporzionale, intercetta diversa da 0 una differenza costante.
* Un buon adattamento non vuol dire che i metodi concordino abbastanza per l'uso pratico. Per l'ampiezza delle differenze fra i due usa un'analisi di Bland–Altman.
* λ conta di più quando i dati sono dispersi. Se non conosci la precisione dei metodi, λ = 1 è il punto di partenza abituale, ma scrivilo nel resoconto.

## Bibliografia

Linnet K. Evaluation of regression procedures for methods comparison studies. *Clin Chem* 1993;39:424–432. [doi:10.1093/clinchem/39.3.424](https://doi.org/10.1093/clinchem/39.3.424)
