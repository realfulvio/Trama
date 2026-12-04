# Correlazione di distanza

Scegli **Esplorazione e sintesi dei dati → Correlazione di distanza** (subito dopo la correlazione parziale) quando vuoi sapere se due gruppi di variabili numeriche sono **dipendenti in qualsiasi modo**, non solo in linea retta. La correlazione di distanza (Székely, Rizzo e Bakirov 2007) confronta le distanze fra le righe nel blocco X con quelle nel blocco Y: vale 0 nella popolazione solo se i due blocchi sono indipendenti, e funziona con blocchi di più colonne.

Il foglio viene solo letto: l'analisi non cambia nessuna cella.

## r di Pearson non vede una parabola

Nel foglio `non-lineare` Y vale esattamente X². La dipendenza è totale, ma è simmetrica: r di Pearson vale 0. La correlazione di distanza la vede: **dCor = 0,5053197494397452** su 7 righe. Con così poche righe però il test esatto su tutte le 5.040 permutazioni dà **p = 0,573015873015873** (2.888 permutazioni almeno estreme): il valore descrive i dati, il test dice che 7 punti non bastano per escludere il caso.

## Un esempio

`docs/examples/Correlazione-di-distanza.alab` (sorgente `tests/data/distance_correlation/`) contiene i quattro fogli del pacchetto e le cinque analisi già calcolate.

| Caso | Blocchi | Scala | Statistica | N | Valore | Test esatto |
|---|---|---|---|---|---|---|
| non-lineare | X / Y | originale | dCor | 7 | 0,5053197494397452 | p = 0,573015873015873 (2.888 / 5.040) |
| multivariata | X1, X2 / Y1, Y2 | originale | dCor | 7 | 0,7925930652426291 | p = 0,1111111111111111 (560 / 5.040) |
| multivariata | X1, X2 / Y1, Y2 | z-score | dCor | 7 | 0,8149726112857301 | p = 0,14801587301587302 (746 / 5.040) |
| negativa | X / Y | originale | dCor² corretta | 6 | −0,42857142857142855 | p = 1 (720 / 720) |
| costante | X / Y | originale | dCor | 5 | non stimabile (X costante) | non eseguito |

La riga m8 di `multivariata` non ha X2: viene omessa e compare fra le righe omesse con il motivo `X2: mancante`.

Gli stessi valori escono dall'oracolo del pacchetto (`oracolo.py`) e da R con il pacchetto **energy** 1.7.11 (`oracolo-energy.R`, risultati in `riferimento-energy.tsv`: `dcov`, `dcor` per la statistica classica, `dcovU`, `bcdcor` per quella corretta), con scarti sotto 10⁻¹² anche su un file di 300 righe con un blocco spostato di 5·10⁴. Unica differenza voluta: con un blocco costante energy restituisce dCor = 0, Trama scrive *non stimabile* perché dVar² = 0 e il rapporto non è definito.

## Pagina Variabili

| Campo | Significato |
|---|---|
| Variabili X | Le colonne numeriche del primo blocco, spuntate nell'ordine voluto (frecce per riordinare). |
| Variabili Y | Le colonne del secondo blocco. Una colonna non può stare in tutti e due i blocchi. |
| Identificatore di riga | Facoltativo: una colonna di testo che nomina le righe omesse. |

Si usano solo le righe complete in **tutte** le colonne dei due blocchi; le altre (cella vuota, testo, valore non finito, cella esclusa) finiscono nel foglio delle righe omesse con colonna e motivo. Sotto i campi un riquadro dice quante righe complete ci sono e se stima e test rientrano nei limiti, prima di premere OK.

## Pagina Statistica e test

| Campo | Scelte |
|---|---|
| Scala | **Originale**: le distanze euclidee sui valori del foglio. **Z-score (casi completi)**: ogni colonna standardizzata con media e DS (N − 1) delle righe usate, utile quando le colonne hanno unità diverse. Una colonna costante con gli z-score è un errore sul campo. |
| Statistica | **dCor (classica)**: doppio centraggio, divisore N², valore fra 0 e 1. **dCor² corretta (U-centrata)**: stimatore non distorto con divisore N(N − 3), può essere negativo (atteso circa 0 sotto indipendenza); serve N ≥ 4. |
| Test di permutazione | **Nessuno**, **Esatto** (tutte le N! permutazioni delle righe del blocco Y, anche le righe identiche contano separatamente) o **Monte Carlo** (p = (estreme + 1) / (B + 1), con errore standard e intervallo di Clopper–Pearson al 99% della quota di estreme). |
| Permutazioni, Seme | Solo Monte Carlo: B da 199 a 100.000 (predefinito 1.999), seme da 0 a 2⁶⁴ − 1. Lo stesso seme ridà le stesse permutazioni. |
| Grafico a dispersione | Solo con una colonna per blocco: X contro Y sulle righe usate, con dCor nel titolo; i punti sono collegati alle righe del foglio. |

Una permutazione è *estrema* se il suo dCov² è almeno quello osservato, con una tolleranza relativa di 2⁻³⁶ per non perdere i pareggi numerici.

## Limiti e prestazioni

La stima non costruisce mai la matrice N × N: le distanze sono calcolate a blocchi di righe in due passate, con somme compensate. I limiti sono controllati **prima** di iniziare e un calcolo rifiutato non viene mai ridotto a un campione:

| Calcolo | Limite |
|---|---|
| Stima | N² · (colonne X + colonne Y) ≤ 2,5·10⁹ (circa 35.000 righe con una colonna per blocco) |
| Test di permutazione | N ≤ 3.000 (le due matrici centrate stanno in memoria) |
| Test esatto | N! ≤ 362.880 e N! · N² ≤ 3·10⁷ (al massimo 9 righe) |
| Monte Carlo | B · N² ≤ 2,5·10⁹ |

Il test si può annullare in qualsiasi momento: non resta nessun risultato parziale. Cambiare solo il grafico non rifà stima e test. Le misure di tempi e memoria (1.000, 5.000, 50.000 righe) sono nella descrizione della PR e in `tests/bench_distance_correlation.py`.

## Fogli dei risultati

- **Correlazione di distanza**: blocchi, N, righe omesse, scala, statistica, dCov², dVarX², dVarY², dCor o dCor² corretta e stato.
- **Correlazione di distanza: test**: metodo, permutazioni, estreme, p, regola della coda, errore standard e intervallo Monte Carlo, seme.
- **Correlazione di distanza: variabili**, **Correlazione di distanza: righe omesse**, **Correlazione di distanza: impostazioni** (con i limiti in vigore).

Tutte le cifre sono mostrate; copie ed esportazioni usano i valori completi.

Riferimenti: Székely G. J., Rizzo M. L., Bakirov N. K. (2007), *Annals of Statistics* 35, 2769–2794; Székely G. J., Rizzo M. L. (2014), *Annals of Statistics* 42, 2382–2412 (versione corretta).
