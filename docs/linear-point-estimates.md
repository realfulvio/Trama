# Stime puntuali nella regressione lineare

Nella regressione lineare puoi ora richiedere due risultati facoltativi:

- **Y confidence interval at X / IC della media Y per X:** specifica la X e ottieni la risposta media stimata con il suo intervallo di confidenza.
- **X confidence interval at Y / IC di X per Y:** specifica la Y e ottieni la X corrispondente con il suo insieme di confidenza. Con Y=0 si ottengono l'intercetta X e il suo intervallo asimmetrico.

Il livello di confidenza è configurabile e parte dal 95%. Il foglio **Linear estimates** indica direzione, valore richiesto, stima, componenti, limiti, livello e note. I valori sono nello stesso sistema di unità delle colonne sorgenti. Una virgola decimale è accettata nei campi numerici.

Le due opzioni sono inizialmente spente: le ricette precedenti mantengono i propri fogli, valori e grafici. L'attivazione aggiunge il foglio delle stime; non ricalcola un secondo modello e non modifica il grafico. Dati modificati o esclusi aggiornano le stime come gli altri risultati collegati. Ricetta e impostazioni restano canoniche anche passando fra italiano e inglese.

## Significato degli intervalli

Questi sono intervalli puntuali della **risposta media**, non intervalli di predizione di una nuova osservazione e non intervalli simultanei per una famiglia di richieste. Per Y a X fissata si usa la distribuzione t con N−2 gradi di libertà.

Per X a Y fissata si inverte la banda di confidenza della risposta media su tutta la retta reale. L'intervallo può essere asimmetrico, diviso in due intervalli illimitati, una semiretta, l'intera retta o vuoto. Il foglio mantiene ogni componente e i limiti infiniti; non trasforma questi casi in un intervallo finito. Una retta orizzontale non ha una stima inversa unica: la stima resta vuota e il foglio spiega il motivo, conservando l'insieme di confidenza.

È possibile estrapolare fuori dall'intervallo X osservato; il risultato lo segnala. I limiti inversi non vengono tagliati sull'intervallo dei dati. Il calcolo usa coordinate centrate, scale adatte al valore richiesto e radici quadratiche stabili. Norme e rapporti sono calcolati evitando prodotti intermedi troppo piccoli: questo è necessario anche su Windows, dove `longdouble` ha la precisione di `float64`.

## Origine e verifica

I test sono in `tests/test_linear_point_estimates.py`. Lo smoke dedicato guida i dialoghi veri, verifica errori e correzioni nello stesso dialogo, i campi EN/IT, il ricalcolo, salvataggio e riapertura, CSV/PNG/SVG/PDF e Use Result as Data. Si avvia con `TRAMASTAT_SMOKE_ONLY=linear-estimates` e `tramastat.py --smoke <cartella-di-prova>`; è incluso anche nello smoke completo. Il collaudo Windows usa la nuova UI della PR #80. Versione, merge e release restano separati.

## Anteprima Windows

![Opzioni delle stime puntuali nel dialogo reale Windows](media/linear-point-estimates/window-linear-estimates-options-it.png)

![Risultati delle stime dirette e inverse](media/linear-point-estimates/window-linear-estimates-results.png)

Le immagini provengono dal portabile candidato sulla UI A, con Segoe UI, scala applicazione 1.0 e display 1920×1200. Il dialogo misurato è 757×486 pixel. Il test controlla che rientri in 1024×768, ma questa cattura non è una prova di una sessione Windows con risoluzione impostata a 1024×768, né di DPI di sistema 125/150%. La prova Linux usa Xvfb 1024×768. La build resta privata e non è una nuova release.

## Stabilità delle unità in0.71

Il kernel storico poteva perdere R², p e SE quando il prodotto delle varianze X/Y andava fuori dall'intervallo numerico. La0.71 conserva il percorso ordinario e usa un fit normalizzato quando le unità rendono pericolosi i prodotti intermedi. Coefficienti e SE tornano nelle unità originali con rapporti di esponenti; risultati finali non rappresentabili danno un errore esplicito. I test verificano invarianti di scala con riferimento indipendente. Le vecchie registrazioni di collaudo del prototipo0.70 restano documentazione storica; la verifica della release0.71 è separata.

Un successivo collaudo dedicato ha impostato realmente la VM Windows a **1024×768**, eseguito lo stesso portabile e ripristinato la risoluzione iniziale 1920×1200. L'esito è PASS con Segoe UI e scala applicazione1.0; la [registrazione del ripristino](media/linear-point-estimates/resolution-acceptance.json) conserva prima, durante e dopo.

![UI A e risultati sul desktop Windows realmente a 1024×768](media/linear-point-estimates/window-linear-estimates-results-1024.png)


Il riepilogo della regressione riporta anche l’errore standard dell’intercetta Y, i limiti del suo intervallo al 95% e la deviazione standard residua (Sy.x). Questi valori usano le righe incluse nel fit e N − 2 gradi di libertà. Il livello scelto per le bande e le stime puntuali è indipendente dall’intervallo al 95% del riepilogo.

The regression summary also reports the Y-intercept standard error and its 95% confidence limits, along with the residual standard deviation (Sy.x). These use the observations included in the fit and N − 2 degrees of freedom. Changing the confidence level for bands or point estimates leaves the summary interval at 95%.

## Retta vincolata a un punto

In **Analizza → Regressione lineare**, attiva **Vincola la retta a passare per un punto** e indica X e Y. Il valore iniziale di entrambe le coordinate è zero. La retta segue il modello Y = Y₀ + pendenza × (X − X₀). Il punto fisso non aggiunge una riga di dati. Si stima un solo parametro, con N − 1 gradi di libertà residui. R² è omesso perché il risultato dipenderebbe dalla scelta della retta orizzontale di confronto. Al punto fisso la banda per la media si chiude su Y₀, mentre quella di predizione include la dispersione delle osservazioni.

## Fitting a line through a fixed point

In **Analyze → Linear regression**, turn on **Force line through a point** and enter its X and Y coordinates. Both default to zero. The model is Y = Y₀ + slope × (X − X₀). The fixed point contributes no additional observation. The fit estimates one parameter with N − 1 residual degrees of freedom. The summary omits R² because it depends on the choice of horizontal reference line. At the fixed point, the mean-response band collapses to Y₀ and the prediction band includes residual variation.

### Verifica della retta vincolata

Per X = (1, 2, 3, 4), Y = (4, 8, 9, 13) e il punto fisso (2, 5), il risultato è Y = 3,5 X − 2. Il residuo dell’osservazione a X = 2 è 3. La banda di confidenza per la media ha ampiezza zero in quel punto, ma la banda di predizione ha ampiezza positiva. La stima usa quattro osservazioni e tre gradi di libertà residui, con Sy.x = 2,345207879911714 e p = 0,03535284700251737.

La verifica indipendente con R ha confrontato pendenza, intercetta, errore standard della pendenza, p e Sy.x su altri 36 campioni. Sul sorgente `5866371`, il test ha impostato le due coordinate nel dialogo di Classica Qt, eseguito l’analisi da tastiera, copiato i risultati e riaperto il progetto. La prova è passata su Windows 11 in italiano e inglese a entrambe le scale native, 100% e 150%. Tab ha raggiunto i campi X e Y, F1 ha aperto le scorciatoie e Invio ha confermato il vincolo.

[Opzioni in italiano al 150%](media/qt-fixed-line-parameters-it.png) · [Risultati in inglese al 100%](media/qt-fixed-line-results-en.png)

## Repliche nei fogli XY

In una nuova regressione lineare, seleziona X e una sottocolonna della serie Y. In **Opzioni → Gestione delle repliche**, **Usa tutte le repliche** attribuisce lo stesso peso a ciascuna misura valida della serie. **Usa una media per riga del foglio** attribuisce lo stesso peso a ogni riga con almeno una misura valida. Due righe con la stessa X mantengono due medie distinte. La scelta vale per la retta, le bande, i residui e le stime. N conta le osservazioni effettivamente usate. Le ricette precedenti continuano a usare la sola colonna Y selezionata.

## Replicates in XY worksheets

For a new linear regression, select X and one subcolumn of the Y series. In **Options → Replicate handling**, **Fit every replicate** gives each valid measurement in the series equal weight. **Fit one mean per worksheet row** gives each row containing a valid response equal weight. Two rows with the same X retain separate means. The line, bands, residuals and estimates all use this choice. N counts the observations used in the fit. Earlier recipes continue to fit only their selected Y column.

Il collaudo di Classica Qt dal sorgente `8e53a79` ha usato le X 1, 2, 2 e 4 con rispettivamente 2, 1, 3 e 2 misure valide. Le otto misure hanno dato una pendenza di 18/19. Le quattro medie di riga hanno dato 23/19. Entrambi i risultati concordano con due fit indipendenti in R. Il progetto salvato e riaperto ha conservato la scelta. Su Windows 11 sono passati 107 test a 96 DPI e 107 a 144 DPI di sistema. La prova del dialogo ha usato Tab, F1 e Invio in italiano e inglese a entrambe le scale.

[Opzioni in italiano al 150%](media/linear-point-estimates/replicates-it-144dpi.png) · [Risultati in inglese al 100%](media/linear-point-estimates/replicates-en-96dpi.png)


## Verifica della linearità

In **Opzioni**, attiva la verifica della linearità. Con tutte le repliche, Trama confronta la dispersione delle misure nella stessa riga con lo scostamento delle medie di riga dalla retta. Due righe con la stessa X restano distinte. Il riepilogo riporta le due deviazioni standard, i gradi di libertà, F e p. Con una media per riga o una sola colonna Y, il test delle sequenze conta invece i cambi di segno dei residui in ordine di X crescente. Se due X coincidono, il riepilogo spiega perché la probabilità del test delle sequenze non è stimabile.

## Testing for departure from linearity

Enable the linearity check under **Options**. When fitting individual replicates, the F test compares the spread within worksheet rows with the departure of the row means from the fitted line. Rows sharing an X remain distinct. The summary gives both standard deviations, degrees of freedom, F and p. With row means or a single Y column, the runs test instead counts consecutive runs of residual signs in increasing X order. Repeated X values make the runs probability unavailable; the summary gives the reason.

Sul campione di otto misure distribuite su quattro righe, la verifica delle repliche ha restituito F = 27,2456140351 con 2 e 4 gradi di libertà e p = 0,00467668914. Su altri dodici fogli con repliche incomplete, le differenze assolute rispetto al confronto tra modelli in R sono rimaste sotto 8 × 10⁻¹⁵ per F e p. Su nove medie con X distinte e disordinate, la prova ha contato cinque punti sopra la retta, quattro sotto e sei sequenze in ordine di X, con p = 99/126.

Sul sorgente `32da0d4` sono passati 122 test mirati su Linux e 122 a ciascuna delle scale Windows native, 96 e 144 DPI. Le prove sul desktop hanno verificato Tab, F1 e Invio, il cambio di test, la copia dei risultati e la riapertura del progetto nelle due lingue. Windows è tornato alla risoluzione e alla scala iniziali.

[Opzioni in italiano al 150%](media/linear-point-estimates/linearity-options-144-it.png) · [Risultato in inglese al 100%](media/linear-point-estimates/linearity-results-96-en.png)

## Collaudo del portabile e dell’installer

Su Windows 11 il candidato `6f8115d` ha aperto un progetto contenente soltanto dati e ricette. Sia dal portabile sia dalla versione installata, al 100% e al 150% nativi, i valori copiati dal foglio dei risultati hanno riprodotto il test F sulle repliche e il test delle sequenze sulle medie descritti sopra. La terza ricetta, vincolata al punto (2, 5), ha restituito pendenza 3,5 e intercetta −2 in tutte e quattro le prove.

[Versione installata in italiano, 100%](media/linear-point-estimates/linear-installed-96-A.png) · [Portabile in inglese, 150%](media/linear-point-estimates/linear-portable-144-B.png)

Nel candidato `d8aeed4`, l’installer e il portabile hanno ricalcolato quattro rette su Windows 11 al 100% e al 150%. Per le otto osservazioni con repliche, l’intervallo al 95% comprende X ≤ 0,953379 oppure X ≥ 4,465108. Per le nove medie di riga i limiti sono −4,765782 e −1,910976. Per la retta vincolata al punto (2, 5) sono −9,036562 e 1,236287. Per la retta perfetta i campi del test della pendenza e i limiti dell’intersezione restano vuoti. I valori sono stati riletti dagli appunti dopo il ricalcolo in tutte e quattro le configurazioni.

[Due regioni, edizione installata al 100%](media/linear-point-estimates/packaged-xci-split-96-it.png) · [Bounded interval, portable edition at 150%](media/linear-point-estimates/packaged-xci-bounded-144-en.png)

## Intersezione con l’asse X e reciproco della pendenza

Nel riepilogo della regressione, **Intersezione con l’asse X** è il valore di X per cui la retta raggiunge Y = 0. **Reciproco della pendenza** indica la variazione di X corrispondente a un aumento di una unità di Y lungo la retta. Ad esempio, per Y = 7 − 2X i valori sono 3,5 e −0,5. Con una retta orizzontale entrambe le celle restano vuote. Un valore fuori dall’intervallo numerico lascia vuota solo la propria cella.

## X-intercept and reciprocal slope

The regression summary reports where the fitted line crosses the X-axis and how far X changes along the line for a one-unit increase in Y. For Y = 7 − 2X, these values are 3.5 and −0.5. Both cells are blank for a horizontal line. A value outside the numeric range leaves its own cell blank.

[Italiano, Windows al 150%](media/linear-point-estimates/crossing-144-it.png) · [English, Windows at 100%](media/linear-point-estimates/crossing-96-en.png)

## Conteggi delle osservazioni

Nel foglio **Regressione**, **N** indica quante osservazioni hanno contribuito al fit. **Osservazioni XY possibili** conta i posti disponibili per la serie Y selezionata. **Osservazioni mancanti** è la differenza tra questi due conteggi.

Con le repliche individuali, ogni X presente conta una volta per ogni sottocolonna Y prevista, anche quando una sottocolonna è interamente vuota. Il conteggio parte dall’inizio dei dati e termina con l’ultima riga che contiene un valore nella serie Y. Con le medie per riga si conta un solo posto per X, dalla prima all’ultima riga con almeno una Y presente. Una X vuota non crea posti. I limiti di fit e le esclusioni vengono applicati prima del conteggio.

Per esempio, una serie con 12 posti possibili e 5 coppie XY utilizzabili ha 7 osservazioni mancanti. Se queste 5 coppie occupano 3 delle 4 righe considerate, passando alle medie il foglio mostra 4 posti, N = 3 e una sola osservazione mancante.

## Observation counts

In the **Regression** sheet, **N** is the number of observations used for the fit. **Possible XY observations** counts the slots for the selected Y series. **Missing observations** is the difference between the two counts.

For individual replicates, each available X contributes one slot per configured Y subcolumn, including empty subcolumns. Counting stops at the last row with a value in the selected response series. When fitting row means, each available X contributes one slot between the first and last populated response rows. Blank X cells contribute no slots. Counts use the data remaining after exclusions and fit limits.

[Conteggi in italiano, Windows al 150%](media/linear-point-estimates/counts-144-it.png) · [Counts in English, Windows at 100%](media/linear-point-estimates/counts-96-en.png)

## Test della pendenza

Nel foglio **Regressione**, il test F verifica se la pendenza è diversa da zero. Con N coppie utilizzate, i gradi di libertà sono 1 e N − 2 per una retta ordinaria, oppure 1 e N − 1 quando si impone il passaggio per un punto. La decisione «Sì» corrisponde a p < 0,05.

Una retta orizzontale con osservazioni disperse attorno alla media dà F = 0 e p = 1. Se i punti sono esattamente allineati, o se la variabilità residua è indistinguibile da zero alla precisione della somma dei quadrati totale, il foglio lascia vuoti il test e la decisione e ne indica il motivo. Per una retta quasi perfetta che ammette il test, Trama usa direttamente i residui per calcolare F.

## Slope test

The **Regression** sheet tests whether the slope differs from zero. For N fitted pairs, the F test uses 1 and N − 2 degrees of freedom for an ordinary line, or 1 and N − 1 when the line must pass through a fixed point. “Yes” means p < 0.05.

A horizontal line with scatter around its mean gives F = 0 and p = 1. If the observations lie exactly on the line, or residual variation is indistinguishable from zero at the precision of the total sum of squares, the sheet leaves the test and decision blank and explains why. For a nearly perfect fit with distinguishable residual variation, Trama computes F from the residuals directly.

[Test della pendenza in italiano, Windows al 150%](media/linear-point-estimates/slope-test-144-it.png) · [Perfect fit in English, Windows at 100%](media/linear-point-estimates/slope-perfect-96-en.png)

## Intervallo al 95% dell’intersezione con l’asse X

Il riepilogo indica per quali coordinate X la banda di confidenza puntuale della risposta media raggiunge Y = 0. I due estremi possono essere asimmetrici. Per esempio, con X da 0 a 5 e Y pari a 12, 10, 7, 5, 4 e 0, l’intersezione stimata è 5,271 e i limiti sono 4,711 e 6,062.

Se la pendenza è incerta, si possono ottenere due regioni separate. Per gli stessi valori di X e Y pari a 6, 2, 8, 2, 8 e 4, il foglio indica X ≤ 0,8153 **oppure** X ≥ 4,3216. Se tutta la retta reale è ammissibile, il foglio lo indica. I limiti restano vuoti quando manca un’intersezione unica, la variabilità residua è indistinguibile da zero o un estremo finito supera l’intervallo numerico supportato. Nel fit vincolato il calcolo tiene conto del punto fisso.

## 95% confidence limits for the X-intercept

The summary reports the X coordinates at which the pointwise confidence band for mean Y reaches zero. The limits can extend beyond the observed X range. If there are two separate regions, both are reported, with an explicit “or” between them. For the six observations in the second example above, both X ≤ 0.8153 and X ≥ 4.3216 are compatible with the observations. Values between those bounds are excluded. The summary identifies a confidence set covering all real values. Blank limits indicate that the crossing is undefined, residual variation is unmeasurable, or a finite endpoint is outside the supported numeric range.

For a fixed point (2, 5), Y is known there without estimation error. When both slope limits are positive, the two X-intercept limits follow directly by applying X = 2 − 5/slope to each slope limit. The summary and the optional inverse estimate at Y = 0 use the same mean band.

[Intervallo in due parti, Windows al 150%](media/linear-point-estimates/xci-split-144-it.png) · [Bounded interval, Windows at 100%](media/linear-point-estimates/xci-bounded-96-en.png)
