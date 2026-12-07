# Trama 0.134.0 beta

## Italiano

- **Trasformazioni rapide.** In **Seleziona e trasforma** puoi applicare logit, probit di coda destra, ranghi con media nei pareggi e standardizzazione in punteggi z a più variabili numeriche. Le formule restano modificabili e si ricalcolano sulle righe selezionate.
- **Probit importato.** Le ricette compatibili recuperano la coda destra salvata, anche quando il probit compare in una formula più ampia. Per correggere una ricetta importata con una versione precedente, riapri il progetto sorgente. Vedi la [guida alle formule](distribution-formulas.md).
- **Grafici.** Le [densità sovrapposte](ridgeline-plot.md) confrontano le distribuzioni dei gruppi sulla stessa scala orizzontale. Il grafico delle [intersezioni tra insiemi](set-intersections.md) mostra conteggi e combinazioni con accesso alle righe di origine.
- **Confronto tra campioni.** [Ansari–Bradley](ansari-bradley.it.md) confronta la dispersione di due campioni indipendenti. [Anderson–Darling](anderson-darling-campioni.it.md) confronta le distribuzioni di più campioni, con confronti a coppie e grafico cumulativo facoltativi.
- **Meta-analisi.** La nuova scheda [Sottogruppi](meta-subgroups.md) stima un effetto per categoria, confronta gli effetti e li visualizza in un forest plot.
- **Regressione di Cox.** La [validazione esterna](cox-validation.it.md) valuta il modello su una seconda coorte con indici C di Harrell e di Uno, punteggi di Brier e calibrazione.

## English

- **Quick transformations.** In **Select and Transform**, apply logit, upper-tail probit, average ranks for ties, and z-score standardization to several numeric variables. The editable formulas recalculate on the retained rows.
- **Imported probit.** Compatible recipes recover the saved upper-tail convention, including probit calls within larger expressions. To correct a recipe imported with an earlier version, reopen the source project. See the [formula guide](distribution-formulas.md).
- **Graphs.** [Ridgeline plots](ridgeline-plot.en.md) compare group distributions on a shared horizontal scale. [Set intersection plots](set-intersections.en.md) show counts and membership combinations with links to the source rows.
- **Sample comparisons.** [Ansari–Bradley](ansari-bradley.md) compares the spread of two independent samples. [Anderson–Darling](anderson-darling-campioni.md) compares distributions across samples, with optional pairwise comparisons and a cumulative distribution plot.
- **Meta-analysis.** The new [Subgroups](meta-subgroups.en.md) tab estimates an effect for each category, compares the effects and displays them in a forest plot.
- **Cox regression.** [External validation](cox-validation.md) evaluates the model on a second cohort using Harrell’s and Uno’s C indices, Brier scores and calibration.
