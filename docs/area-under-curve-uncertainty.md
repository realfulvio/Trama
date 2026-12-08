# Incertezza dell’area sotto la curva

In Classica Qt apri **Area sotto la curva** dal catalogo **Analisi**. Scegli la colonna X e il formato in **Dati per l’area**.

- **Misure replicate** calcola media ed errore standard per riga dalle colonne di un’unica serie selezionate come repliche.
- **Medie con errore standard** legge una colonna di medie e una di errori standard (SEM).
- **Medie con deviazione standard e numerosità** calcola il SEM come SD / √N con N intero almeno pari a 2.

In **Opzioni** imposta il riferimento e il livello di confidenza. Il foglio **Incertezza dell’area** mostra l’area netta, il suo errore standard e i limiti dell’intervallo con approssimazione normale. Ogni media pesa per metà della larghezza di ciascun trapezio adiacente. L’errore standard dell’area è la radice della somma dei quadrati dei SEM moltiplicati per i rispettivi pesi. Il calcolo assume indipendenza tra le misure a valori X diversi e un riferimento fisso.

Ogni X deve essere distinta. Una media mancante interrompe la curva. Se manca il SEM di un punto che contribuisce all’area, la stima dell’area resta visibile e l’errore standard e i limiti restano vuoti. Le aree sopra e sotto il riferimento e i picchi mantengono le stime descrittive. Il foglio **Dati** riporta i pesi e i numeri delle righe di origine.

Per X = 0, 1, 3, medie = 2, 4, 6, SEM = 1 su ogni riga e riferimento 0, l’area netta è 13, l’errore standard è √3,5 e l’intervallo al 95% è circa [9,33, 16,67].

### Più serie

Seleziona **Serie del foglio XY** in **Dati per l’area** e scegli le curve da analizzare sulla stessa colonna X. Trama usa i gruppi del foglio e riconosce le sottocolonne dei riepiloghi per nome. Su un foglio semplice le colonne numeriche sono serie singole. I picchi, i pesi e le interruzioni restano separati per serie.

Il foglio dell’incertezza elenca le serie che hanno repliche, SEM o SD con N. Con una sola misurazione per riga o con riepiloghi che riportano soltanto limiti o CV, resta disponibile la stima dell’area. Se una serie selezionata ha meno di due osservazioni consecutive, il messaggio indica quale serie va corretta.

## Area under curve uncertainty

In Classic Qt, open **Area under curve** from **Analyze**. Choose the X column and an **AUC input** format.

- **Replicate measurements** obtains a mean and standard error at each row from the columns selected as replicates of one data set.
- **Means with SEM** reads the mean and standard error from separate columns.
- **Means with SD and N** computes the SEM as SD / √N for integer sample sizes of at least two.

Set the baseline and confidence level under **Options**. **Area uncertainty** gives the net area, its standard error and the confidence limits using the normal approximation. Each mean is weighted by half the width of each adjacent trapezoid. The area standard error is the square root of the sum of the squared weighted SEMs. Measurements at different X values are assumed independent and the baseline is treated as fixed.

X values must be distinct. A missing mean breaks the curve. If an observation that contributes to the area has no SEM, the area estimate is still shown and its uncertainty fields are blank. Areas above and below the baseline and the peak results remain descriptive. **Data** reports the weights and worksheet row numbers.

With X = 0, 1, 3, means = 2, 4, 6, SEM = 1 at each row and a baseline of 0, the net area is 13, the standard error is √3.5 and the 95% interval is approximately [9.33, 16.67].

### Multiple series

Choose **XY worksheet series** under **AUC input** and select the curves that share an X column. Trama uses the worksheet groups and recognizes summary subcolumns by name. Numeric columns on a plain worksheet are separate series. Peaks, weights and gaps are tracked separately for each series.

The uncertainty tab lists the series that have replicates, SEM or SD with N. Series with one measurement per row, supplied bounds only or CV only still have an area estimate. If a selected series has fewer than two consecutive observations, the error identifies the series that needs attention.
