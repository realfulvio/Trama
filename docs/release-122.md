# Trama 0.122.0 beta

## Italiano

- **Concordanza tra valutatori.** La kappa di Fleiss riporta la concordanza complessiva e quella per categoria, con intervalli bootstrap facoltativi. L’alfa di Krippendorff accetta giudizi mancanti e dati nominali, ordinali o su scala a intervalli. [Kappa di Fleiss](fleiss-kappa.it.md) · [Alfa di Krippendorff](krippendorff-alpha.it.md)
- **Rischi competitivi.** La regressione di Fine–Gray stima l’associazione tra i predittori e il rischio di sottodistribuzione per la causa scelta. [Guida a Fine–Gray](fine-gray.it.md)
- **Distribuzioni e dati mancanti.** Nel grafico della distribuzione cumulativa empirica puoi aggiungere una banda di confidenza simultanea DKW–Massart. Il profilo dei dati mancanti mostra quali variabili mancano insieme e permette di individuare le righe interessate. [Bande di confidenza](ecdf-graph.md) · [Profilo dei dati mancanti](missing-data-patterns.md)
- **K-means.** Nella scheda Opzioni puoi impostare l’intervallo di gruppi e decidere se chiedere una raccomandazione. Puoi ripetere una prova con lo stesso seme e riutilizzare le impostazioni per un nuovo foglio. Nella scheda Grafici puoi selezionare insieme gomito, silhouette e Gap. [Guida con esempio riapribile](kmeans-algorithms.md)
- **Regressione lineare.** Puoi adattare la retta alle singole repliche XY o alla loro media e vincolarla a un punto. Il report include il test sulla pendenza e, quando stimabili, i limiti di confidenza dell’intersezione con l’asse X. [Guida alla regressione](linear-point-estimates.md)
- **Fogli e navigazione.** La barra in basso permette di rinominare il foglio e spostarsi tra i fogli della stessa sezione. Il valore che stai scrivendo viene confermato prima di cambiare foglio o avviare un’analisi. Nei fogli Info puoi copiare, incollare e cancellare intervalli di costanti.

## English

- **Agreement between raters.** Fleiss’ kappa reports overall and category-specific agreement, with optional bootstrap intervals. Krippendorff’s alpha supports missing ratings and nominal, ordinal or interval data. [Fleiss’ kappa](fleiss-kappa.md) · [Krippendorff’s alpha](krippendorff-alpha.md)
- **Competing risks.** Fine–Gray regression estimates the association between predictors and the subdistribution hazard for the selected cause. [Fine–Gray guide](fine-gray.md)
- **Distributions and missing data.** Add a simultaneous DKW–Massart confidence band to an empirical cumulative distribution. The missing data profile shows which variables are missing together and identifies the affected rows. [Confidence bands](ecdf-graph.en.md) · [Missing data profile](missing-data-patterns.en.md)
- **K-means.** On the Options tab, set the range of cluster counts and choose whether to request a recommendation. Repeat a trial with the same seed or reuse the fitting settings on a new worksheet. On the Graphs tab, select elbow, silhouette and Gap plots together. [Open the example project](examples/Selezione-KMeans.alab)
- **Linear regression.** Fit a line to individual XY replicates or their row means, and optionally constrain the line through a fixed point. The report includes the slope test and confidence limits for the X-intercept when estimable.
- **Worksheets and navigation.** Use the bottom toolbar to rename the current sheet or move between sheets in the same section. Starting an analysis or switching sheets commits the cell you are editing. On Info sheets, copy, paste or clear ranges of constants.
