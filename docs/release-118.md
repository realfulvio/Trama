# Trama 0.118.0 beta

- **Fogli.** Trova e sostituisci nelle celle del foglio attivo, con anteprima, conteggio delle corrispondenze e un solo passaggio di Annulla per l’operazione. Puoi fissare righe e colonne per la sessione corrente. La ricerca nell’editor delle formule mantiene in vista gli esempi corrispondenti. [Guida alla ricerca](cell-search.md)
- **ANOVA multifattoriale.** Supporto per una o due covariate additive, confronti Newman–Keuls e controllo del tasso di false scoperte. I grafici collegati delle medie e degli intervalli riusano il modello già stimato. [Covariate](covariate-anova.md) · [Confronti](anova-terms-083.md)
- **Correlazione parziale.** Pearson e Spearman per le variabili selezionate, controllando le covariate. Il foglio riporta la numerosità utilizzata. [Guida alla correlazione parziale](partial-correlation.md)
- **Clustering.** Grafici collegati per dendrogrammi, distanze, silhouette e Gap. Le importazioni compatibili conservano ulteriori metodi di collegamento e impostazioni di k-means. Nei raggruppamenti importati per riga, la sola standardizzazione delle colonne usa tutti i valori disponibili di ciascuna colonna. Le distanze del clustering si calcolano sulle righe complete. [Importazioni gerarchiche](hierarchical-import.md) · [Algoritmi k-means](kmeans-algorithms.md)
- **Grafici e layout.** Le interruzioni dell’asse temporale Kaplan–Meier restano allineate alla tabella dei soggetti a rischio. Nei layout puoi agganciare i pannelli alla griglia e ai bordi della pagina o di altri pannelli.

## English

- **Worksheets.** Find and replace within the active sheet, with a preview, match count and one-step undo. Freeze rows and columns for the current session. The formula editor keeps matching examples in view as you search. [Find and replace guide](cell-search.md)
- **Multifactor ANOVA.** Add one or two additive covariates, use Newman–Keuls comparisons or control the false discovery rate. Linked mean and interval plots reuse the fitted model. [Covariates](covariate-anova.md) · [Comparisons](anova-terms-083.md)
- **Partial correlation.** Compute Pearson or Spearman correlations between selected variables while controlling for covariates. The result reports the sample size used. [Partial correlation guide](partial-correlation.md)
- **Clustering.** Link dendrogram, distance, silhouette and Gap plots to a fitted hierarchy. Compatible imports retain more linkage methods and k-means settings. Imported row clustering with column standardization alone uses all available values in each column when scaling. Distances are calculated on complete rows. [Hierarchical imports](hierarchical-import.md) · [K-means algorithms](kmeans-algorithms.md)
- **Graphs and layouts.** Kaplan–Meier time-axis breaks stay aligned with the risk table. Snap layout panels to the grid, page edges or edges of other panels.
