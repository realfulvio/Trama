# Distribuzione normale e lognormale

[Indice delle guide](indice.md) · [English](lognormality.md)

Molte misure biologiche (concentrazioni, titoli, tempi, dimensioni) sono asimmetriche verso destra: quasi tutti i valori sono piccoli e pochi sono molto più grandi. Spesso i loro logaritmi sono circa normali, cioè i dati seguono una distribuzione **lognormale**. **Esplorazione e sintesi dei dati → Test di normalità** verifica la normalità, la lognormalità o entrambe, e può dire quale delle due distribuzioni si adatta meglio.

## Opzioni

| Campo | A cosa serve |
|---|---|
| Variabili | Le colonne da verificare, ognuna per conto suo. |
| Distribuzione | **Normale** (predefinita), **Lognormale** o **Entrambe**. |
| Test | Shapiro–Wilk, D’Agostino–Pearson, Anderson–Darling, Kolmogorov–Smirnov (Lilliefors). |
| Alfa | Il livello di significatività usato nei risultati (predefinito 0,05). |
| Confronta le distribuzioni | Aggiunge una tabella che confronta il fit normale e lognormale di ogni colonna. Spento di base. |
| Grafico Q–Q, Variabile Q–Q | Il grafico Q–Q di una delle colonne scelte. Con **Entrambe** ci sono un pannello normale e uno lognormale. |

**Lognormale** applica gli stessi test ai logaritmi naturali dei dati. Una distribuzione lognormale ha solo valori positivi, quindi una colonna con uno zero o un valore negativo risulta **Not tested** con il motivo; le altre colonne e i test di normalità non cambiano. Trama non scarta mai quei valori per far sembrare lognormale una colonna. Le celle vuote ed escluse restano fuori, come in ogni analisi.

## Confrontare le due distribuzioni

Con **Confronta le distribuzioni** Trama adatta a ogni colonna una distribuzione normale e una lognormale con la massima verosimiglianza e le confronta con il criterio di Akaike (AIC). I due modelli hanno due parametri ciascuno, quindi il confronto si riduce a quale verosimiglianza è più alta. La tabella **Distribution comparison** riporta per ogni modello posizione e scala stimate, log-verosimiglianza, AIC, ΔAIC e il **peso relativo**, una percentuale che sui due modelli fa 100.

Per il modello lognormale posizione e scala sono la media e la deviazione standard dei logaritmi naturali. La sua verosimiglianza è calcolata sui valori originali, così i due AIC si possono confrontare direttamente.

### Esempio

Dodici concentrazioni:

`2.1, 3.4, 1.8, 7.9, 4.2, 2.9, 12.5, 3.1, 5.6, 2.4, 1.5, 9.8`

| Distribuzione | Posizione | Scala | Log-verosimiglianza | AIC | ΔAIC | Peso relativo (%) |
|---|---:|---:|---:|---:|---:|---:|
| Normale | 4,7667 | 3,3700 | −31,606 | 67,213 | 7,245 | 2,60 |
| Lognormale | 1,3386 | 0,6534 | −27,984 | 59,968 | 0 | 97,40 |

Shapiro–Wilk rifiuta la normalità dei valori grezzi (W = 0,837, p = 0,025) e non la rifiuta per i logaritmi (W = 0,950, p = 0,64). Il confronto va nella stessa direzione: il modello lognormale ha un AIC più basso di 7,2 e il 97% del peso relativo. La media geometrica è e^1,3386 ≈ 3,81.

### Come leggere il peso

Il peso relativo dice quale dei **due** modelli è più sostenuto dai dati. Non è un valore p e non è la probabilità che i dati siano davvero lognormali. Se nessuno dei due descrive bene i dati (per esempio un campione bimodale), uno dei due prende comunque quasi tutto il peso. Guarda il grafico Q–Q prima di fidarti.

Con meno di tre valori, valori tutti uguali, oppure uno zero o un valore negativo, il confronto non viene calcolato e la tabella spiega perché. In questi casi Trama non inventa una ripartizione 50/50 o 100/0.

## Grafico Q–Q

Con **Entrambe** il grafico Q–Q ha un pannello normale e uno lognormale per la variabile scelta. Nel pannello lognormale i punti sono i logaritmi dei dati, centrati sul valore più grande; il titolo dell'asse lo dice e il foglio delle impostazioni riporta lo spostamento. La centratura non cambia la forma del grafico. Se chiedi il pannello lognormale, la variabile Q–Q deve avere solo valori positivi.

## Risultati

I nomi dei fogli e delle colonne dei risultati restano in inglese in entrambe le lingue, così un progetto salvato o un file esportato non dipendono dalla lingua dell'interfaccia. I test lognormali sono in **Lognormality tests**, il confronto in **Distribution comparison**, i punti del Q–Q lognormale in **Lognormal Q–Q coordinates**.

I progetti salvati prima di queste opzioni si aprono come prima e danno gli stessi risultati.
