# Distribuzione cumulativa empirica (ECDF)

Il comando **Distribuzione cumulativa empirica** (`Empirical cumulative distribution`), disponibile nella categoria **Grafici** (`Graphing`), consente di calcolare, confrontare e salvare funzioni di distribuzione cumulativa empirica (ECDF) a gradini per da 1 a 12 serie, con opzionale **Banda di confidenza simultanea** di Dvoretzky–Kiefer–Wolfowitz–Massart.

## Definizione statistica

Per un campione non vuoto di $N$ osservazioni finite $x_1, \dots, x_N$, la funzione di distribuzione cumulativa empirica in un punto $x \in \mathbb{R}$ è:

$$\hat{F}(x) = \frac{1}{N} \sum_{i=1}^{N} \mathbf{1}(x_i \le x)$$

- **Ordinamento e pareggi**: i valori distinti di $X$ vengono ordinati in senso strettamente crescente; eventuali osservazioni uguali (inclusi `0.0` e `-0.0`) vengono aggregate in un unico salto di ampiezza $\text{Count} / N$.
- **Continuità a destra**: ciascun tratto orizzontale si estende a destra del relativo salto (`steps-post`), con pendenza nulla tra salti consecutivi.
- **Livelli ai bordi visibili**: il grafico mostra il livello iniziale $0$ a sinistra del minimo osservato e il livello finale $1$ (o $100\%$) a destra del massimo osservato, senza introdurre righe fittizie nella tabella `ECDF points`.
- **Serie costante e singolo valore**: una serie con un unico valore distinto $c$ (anche $N = 1$) viene rappresentata da un solo salto da $0$ a $1$ in $x = c$ (con una sola riga in `ECDF points`).

### Banda di confidenza simultanea (DKW–Massart, 1990)

Quando è attiva l'opzione **Banda di confidenza simultanea** (`Simultaneous confidence band`, spenta per impostazione predefinita e nelle ricette salvate in precedenza), per ciascuna serie con $n$ osservazioni valide e livello di confidenza $100(1 - \alpha)\%$ compreso tra **90%** e **99,9%** (predefinito **95%**), Trama calcola la semiampiezza esatta di Massart (1990):

$$\varepsilon = \sqrt{\frac{\ln(2 / \alpha)}{2n}}, \qquad \alpha = 1 - \text{livello}$$

Gli estremi a ogni ascissa $x$ sono troncati nell'intervallo delle probabilità $[0, 1]$:

$$L(x) = \max\!\bigl(0,\; \hat{F}(x) - \varepsilon\bigr), \qquad U(x) = \min\!\bigl(1,\; \hat{F}(x) + \varepsilon\bigr)$$

- **Prima del primo salto e dopo l'ultimo**: poiché $\hat{F}(x) = 0$ prima del minimo osservato, la banda a gradini vale $[0,\, \min(1, \varepsilon)]$ sul tratto iniziale; poiché $\hat{F}(x) = 1$ dal massimo osservato in poi, vale $[\max(0, 1 - \varepsilon),\, 1]$ sul tratto finale.
- **Copertura per singola curva**: la copertura nominale $1 - \alpha$ è **simultanea lungo tutto l'asse $X$ per una singola distribuzione** ($\mathbb{P}(\sup_x |\hat{F}(x) - F(x)| \le \varepsilon) \ge 1 - \alpha$). Quando il grafico contiene più serie, ciascuna banda ha copertura simultanea individuale; non rappresenta una banda congiunta simultanea sull'insieme di tutte le curve.
- **Riferimento primario**: Massart, P. (1990), *The tight constant in the Dvoretzky–Kiefer–Wolfowitz inequality*, The Annals of Probability, 18(3), 1269–1283 ([doi:10.1214/aop/1176990746](https://doi.org/10.1214/aop/1176990746)).

## Modalità di ingresso e gestione dei dati

Il metodo riusa la selezione dei grafici di distribuzione e mantiene nel progetto `.alab` le chiavi canoniche in inglese:

1. **Risposta singola** (`Single response`):
   - **Risposta** (`Response`): colonna numerica di $X$.
   - **Gruppo** (`Group`, opzionale): colonna di raggruppamento. Se lasciata vuota viene tracciata una sola curva (`All`).
   - Vengono normalizzate insieme solo la colonna $X$ e la colonna di gruppo della stessa riga; le altre colonne del foglio non vengono considerate.
   - Le etichette di gruppo mantengono identità tipizzata (es. l'intero `1` e il testo `"1"` restano distinti) e rispettano l'eventuale ordine categorie del foglio, altrimenti l'ordine di prima apparizione. Caratteri speciali come `$` (es. `B $`) sono resi in forma letterale senza interpretazione matematica.
2. **Colonne separate** (`Separate columns`):
   - **Variabili** (`Variables`): da 1 a 12 colonne numeriche distinte.
   - L'ordine di selezione spuntato dall'utente viene preservato sia nel calcolo sia alla riapertura della ricetta.
   - Ogni colonna gestisce in modo indipendente celle mancanti ed esclusioni del foglio.

### Dati mancanti, esclusioni, filtri di vista ed errori

- **Celle mancanti ed esclusioni**: le celle mancanti (`NaN`/vuote) e le celle escluse dal foglio sono escluse dal calcolo di $\hat{F}$ e di $\varepsilon$ e conteggiate per ciascuna serie nella colonna `Excluded` di `ECDF summary`.
- **Filtri di vista del foglio**: il filtro righe del foglio dati agisce **solo sulla vista** della sessione corrente; non rimuove righe dal calcolo ECDF né dalle bande simultanee, che usano sempre tutte le osservazioni non escluse del foglio. Per escludere specifiche osservazioni dal calcolo usare **Escludi/includi celle**.
- **Errori espliciti**: valori testuali, complessi o non finiti (`±inf`) in una colonna selezionata, serie o gruppi privi di osservazioni numeriche valide, più di **12 curve**, oppure un **Livello di confidenza (%)** fuori dall'intervallo `[90, 99.9]` producono un errore mirato sul campo interessato.

## Risultati ed esportazioni

Il metodo genera tre fogli di risultato (quattro quando la banda simultanea è attiva) e una figura nativa:

- **`ECDF points`**: tabella lunga con colonne `Group`, `X`, `Count`, `Cumulative count`, `Probability`. La colonna `Probability` resta sempre nell'intervallo $[0, 1]$ a piena precisione `float64` anche quando il grafico è visualizzato in percentuale, così i CSV esportati risultano identici nelle due modalità.
- **`Simultaneous confidence bands`** *(presente solo con Banda di confidenza simultanea attiva)*: tabella lunga con colonne `Group`, `X`, `Count`, `Cumulative count`, `Probability`, `Simultaneous CI lower`, `Simultaneous CI upper`, `Half-width (epsilon)`. Tutte le probabilità e gli estremi restano sempre nell'intervallo $[0, 1]$ indipendentemente dalle unità dell'asse Y.
- **`ECDF summary`**: riepilogo per serie con `Group`, `N` (valido), `Excluded` (righe escluse), `Distinct values`, `Minimum`, `Maximum`, `Half-width (epsilon)` *(quando la banda è attiva)* e `Note`.
- **`Settings`**: parametri della ricetta, numero di curve, conteggio osservazioni, convenzione a gradini, formula DKW–Massart e nota sulla copertura simultanea per singola curva.

La copia dalle tabelle dei risultati (`Copia` / `Ctrl+C`) trasferisce sempre i valori memorizzati a piena precisione numerica.

## Grafico, unità dell'asse Y e personalizzazione

- **Asse Y** (`Y axis`): scelta tra **Proporzione** (`Proportion`, scala $0\text{–}1$) e **Percentuale** (`Percent`, scala $0\%\text{–}100\%$). Il cambio di unità moltiplica esclusivamente l'ordinata del grafico (curve e poligoni a gradini delle bande) senza modificare i valori esportati nelle tabelle.
- Ogni banda riprende il colore della sua curva. La legenda riporta i nomi delle serie e una sola voce per il livello di confidenza. Con più serie, «95% per curva» indica che la copertura si applica separatamente a ciascuna distribuzione. Da **Formato grafico** o dall’**Ispettore grafico** puoi cambiare il colore di una curva o nasconderla insieme alla sua banda. La figura conserva le personalizzazioni della legenda quando modifichi il livello di confidenza.
- **Esportazione e persistenza**: la figura supporta tema chiaro e scuro, **Formato grafico**, **Ispettore grafico**, assi collegati, Annulla/Ripeti, aggiornamento automatico dopo modifiche al foglio ed esportazione in **PNG**, **SVG** e **PDF** vettoriali.

Con lo zoom al 100%, anche nelle finestre strette la legenda resta a fianco delle curve. Puoi leggere il livello di confidenza con il Navigatore aperto.

![Due distribuzioni con le bande al 95% e la legenda accanto alle curve, su Windows al 150%](media/agreement-and-competing-risks/ecdf-windows-150-it.png)

## Esempio incluso

Il progetto riapribile [`docs/examples/Bande-ECDF.alab`](examples/Bande-ECDF.alab) contiene la tabella `dati` (due gruppi `A` e `B $` con pareggi, numerosità differenti $n = 8$ e $n = 5$ e un valore mancante) insieme all'analisi ECDF configurata con banda simultanea DKW–Massart al 95%.

## Contratto programmatico

In `analisi/ecdf_graph.py`:
- `ecdf_points(values)` accetta un vettore 1D non vuoto di numeri finiti e restituisce un `pandas.DataFrame` con `["X", "Count", "Cumulative count", "Probability"]`.
- `dkw_epsilon(n, level=95.0)` calcola $\varepsilon = \sqrt{\ln(2 / \alpha) / (2n)}$ per $n \ge 1$ e `level` in `[90.0, 99.9]`.
- `ecdf_confidence_band(values, level=95.0)` restituisce un `pandas.DataFrame` con le colonne di `ecdf_points` più `Simultaneous CI lower`, `Simultaneous CI upper` e `Half-width (epsilon)`.
