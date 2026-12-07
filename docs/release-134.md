# Trama 0.134.0 beta

## Italiano

- **Trasformazioni rapide.** In **Seleziona e trasforma** puoi applicare logit, probit di coda destra, ranghi con media nei pareggi e standardizzazione in punteggi z a più variabili numeriche. Le formule restano modificabili e si ricalcolano sulle righe selezionate.
- **Probit importato.** Le ricette compatibili recuperano la coda destra salvata, anche quando il probit compare in una formula più ampia. Per correggere una ricetta importata con una versione precedente, riapri il progetto sorgente. Vedi la [guida alle formule](distribution-formulas.md).
- **Dipendenze delle formule.** L’[ispettore](formula-dependencies.md) mostra quali colonne usa una formula e quali la usano a loro volta. Nell’editor puoi controllare i riferimenti e i cicli di una bozza prima di applicarla.
- **Grafici.** Le [densità sovrapposte](ridgeline-plot.md) confrontano le distribuzioni dei gruppi sulla stessa scala orizzontale. Il grafico delle [intersezioni tra insiemi](set-intersections.md) mostra conteggi e combinazioni con accesso alle righe di origine.
- **Dettagli nei grafici XY.** I [riquadri di ingrandimento](plot-insets.md) mostrano una porzione del grafico con limiti propri. Si salvano nel progetto e restano vettoriali in SVG e PDF.
- **Confronto tra campioni.** [Ansari–Bradley](ansari-bradley.it.md) confronta la dispersione di due campioni indipendenti. [Anderson–Darling](anderson-darling-campioni.it.md) confronta le distribuzioni di più campioni, con confronti a coppie e grafico cumulativo facoltativi.
- **Meta-analisi.** La nuova scheda [Sottogruppi](meta-subgroups.md) stima un effetto per categoria, confronta gli effetti e li visualizza in un forest plot.
- **Regressione di Cox.** La [validazione esterna](cox-validation.it.md) valuta il modello su una seconda coorte con indici C di Harrell e di Uno, punteggi di Brier e calibrazione.

## English

- **Quick transformations.** In **Select and Transform**, apply logit, upper-tail probit, average ranks for ties, and z-score standardization to several numeric variables. The editable formulas recalculate on the retained rows.
- **Imported probit.** Compatible recipes recover the saved upper-tail convention, including probit calls within larger expressions. To correct a recipe imported with an earlier version, reopen the source project. See the [formula guide](distribution-formulas.md).
- **Formula dependencies.** The [inspector](formula-dependencies.en.md) shows which columns a formula uses and which depend on it. Check references and cycles in a draft before applying it.
- **Graphs.** [Ridgeline plots](ridgeline-plot.en.md) compare group distributions on a shared horizontal scale. [Set intersection plots](set-intersections.en.md) show counts and membership combinations with links to the source rows.
- **XY plot details.** [Zoom insets](plot-insets.en.md) show part of a graph with their own limits. They are saved in the project and remain vector graphics in SVG and PDF.
- **Sample comparisons.** [Ansari–Bradley](ansari-bradley.md) compares the spread of two independent samples. [Anderson–Darling](anderson-darling-campioni.md) compares distributions across samples, with optional pairwise comparisons and a cumulative distribution plot.
- **Meta-analysis.** The new [Subgroups](meta-subgroups.en.md) tab estimates an effect for each category, compares the effects and displays them in a forest plot.
- **Cox regression.** [External validation](cox-validation.md) evaluates the model on a second cohort using Harrell’s and Uno’s C indices, Brier scores and calibration.
