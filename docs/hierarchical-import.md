# Editable clustering imports

Supported hierarchical analyses in imported ZIP projects can reopen as native **Hierarchical clustering** analyses. They remain connected to their imported source worksheet.

On the **Data** tab, choose rows, columns or both under **Clustering direction**. On **Options**, choose the distance and linkage method. The cut settings follow the selected direction.

The converter restores row, column or combined clustering, supported column and row transforms, and observation labels using the saved column identifiers or original worksheet row numbers. A saved tree can use a cluster count, a cut height or no cut. Supported transforms are None, Center and Standardize. Standardization uses the sample standard deviation and transforms columns before rows. New Classica Qt analyses and imported recipes transform the available cells in each column, then in each row. The row tree uses fully observed rows across the selected variables. The column tree uses fully observed variables across all rows. The optional scaled worksheet keeps partial rows, partial columns and their blank cells. An undefined standard deviation prevents a standardized fit. Earlier native recipes retain their saved calculation convention on reopening. The clustered heat map shows the rows and columns retained by their respective fits. A direction with no complete observations is omitted. The other fit remains available, and the combined heat map states which direction needs complete data. A direction with a single complete observation has a distance of zero to itself and no merges.

Editable imports support Euclidean, Manhattan, cosine and Pearson correlation distances with complete, single, group-average (UPGMA) and simple-average (WPGMA) linkage. Group average weights the children by their numbers of observations. Simple average gives the two children equal weight.

Compatible saved centroid, median and Ward recipes open with the corresponding **linear distances** variant in **Linkage**. These versions update the original dissimilarities directly with the Lance–Williams recurrence. Ward.D is available with Manhattan distance as well as Euclidean distance. The regular centroid, median and Ward choices continue to use their existing Euclidean convention. Count cuts use the merge sequence, including at a tied height.

In Classica Qt, choose the clustering direction on **Data**. A new analysis starts with rows, worksheet row numbers, standardized columns, Euclidean distance and complete linkage. On **Options**, a **Cut height** activates **Height cut rule**. The default **Subtree below threshold** requires each merge in a branch to be below the cut. Newly imported height cuts include all merges through the last one at or below the cut. If the threshold is below every merge distance, **Merge order, at least one merge** still includes the first merge. Recipes saved with **Merge order, including threshold** keep the previous boundary rule. With an inversion, this can include an earlier merge with a greater height.

If a count cut requests more groups than there are complete observations on its axis, each complete observation becomes a group and the result shows a notice. The other axis keeps its own cut. The recipe retains the requested count so it can be used when more observations become available. This applies to new Classica Qt analyses and compatible imports.

Assignment tables retain the input values in worksheet order. An incomplete observation has a blank cluster cell. The row table retains the other worksheet variables alongside the fitted variables. Row labels use the chosen worksheet field or the original row number, including when an individual label is blank. The column table uses those labels as headers and distinguishes repeated headers with numeric suffixes. Clustered-data graphs use only the observations assigned to a group.

**Options → Cluster numbering** controls the numbering in tables, dendrograms and linked plots. **Merge order** numbers the cut branches when they first meet another group in the merge sequence. At each split, the branch containing the later worksheet observation appears second. New Classica Qt analyses and compatible imports use this setting. Existing Trama recipes keep their saved choice. **Worksheet order** keeps the previous numbering.

Selected scaled-data, distance-matrix, merge map and cophenetic reports are restored, including full or lower-triangle matrix display. When a saved heat map is the only supported graph selection, the native result contains the heat map with its row and column trees. When a saved dendrogram is also selected, it remains the primary native figure. Compatible saved heat maps, individual dendrograms and elbow plots can reopen as separate graphs linked to that same calculation.

When an imported project contains several graph sheets, each supported sheet reopens in the Qt navigator. Row and column plots retain their own source. A generated plot can be recovered from its result-sheet link even when the file contains no cached points. If the source analysis cannot run, its error remains visible. A scatter with only saved coordinates, or a single saved silhouette value for one cluster, can reopen as a snapshot. Saving the project as an `.alab` preserves these sheets.

In **Graphs → Additional linked graphs**, select the views to add beside the main graph. Dendrograms, heat maps and the elbow, silhouette and Gap plots reuse the fitted trees. Choose **Clustered data plot** to add the points in their original units when at least one fitted direction has a count or height cut. Distance maps are offered for the fitted directions within the same 512-observation limit. Repeating the selection updates the existing graphs. After a direction change, links follow the current Merges result.

In Classica Qt, **Graph output** includes distance heat maps for rows and columns. Choose a clustering direction fitted by the analysis. Both axes of the map follow the same dendrogram and show the full symmetric matrix of distances calculated after scaling. The limit is 512 observations in the direction shown. Add a linked **Hierarchy graph** from a **Merges** result to keep a separate distance map alongside the primary graph. Supported saved distance heat maps reopen with their original direction and remain linked to the native analysis.

In **Output**, set the number of significant digits shown in result tables. Use zero for automatic display. Copy and export use the stored values. Classica Qt restores this setting from compatible imported hierarchical and K-means recipes.

Use the checkboxes at the end of **Options**, **Output** and **Graphs** to remember the settings of each page for new hierarchical analyses. **Options** includes the selected clustering direction and both active cuts. Worksheet variables and row-label columns belong to the current analysis. Confirm with **Run analysis** to save the selected defaults in your local preferences. A distance or cophenetic matrix still requires at most 512 complete observations per fitted direction. If a remembered report exceeds that limit on another worksheet, the dialog takes you to the report so you can turn it off or adjust the input.

The editable dendrogram and heat map can restore an opaque single branch color, stroke width and style, tree visibility and supported linear distance-axis limits, direction and spacing. An opaque per-cluster line palette can also be mapped to native group order when the saved count cut covers every observation without duplicates. The heat map can restore the Viridis palette and the visibility of the color bar. Each figure has its own formatting. The column dendrogram retains the saved font, weight, rotation and spacing of the variable names. Open **Format Graph** or the **Inspector** to edit the settings.

On a tree with a cut, use **Per-cluster branches** in the hierarchical style editor to select a cluster and set its color, width, line style and opacity. Clear a value or choose **Use tree style** to inherit the tree setting. The row and column trees have independent settings, and branches that join different clusters retain the tree style. The standalone dendrogram legend uses the corresponding strokes. The settings follow the displayed cluster number and are stored with the figure in ALAB 49.

Enable **Output → Merge map** to see one table per clustering direction with the one-based merge order, two child labels and the cophenetic distance at which they join. A child displayed as **Cluster 3** refers to the third merge in that report. Children are ordered by the last source observation in each child. The numeric **Merges** sheet and the dendrogram retain their existing ordering. The optional report recalculates with the analysis, so equal distances can produce a different merge sequence in a recomputed tree.

Enable **Output → Elbow data** to report within-cluster sums of squares (WCSS) for each cut from one cluster to one fewer than the number of observations. WCSS uses squared deviations from cluster centers on the same scaled data and merge sequence as the fitted tree. Select **Graph output → Elbow plot** to show those values, with separate panels for row and column clustering. The importer links a saved elbow graph when both its graph identifier and its source dataset match the saved result.

Choose **Graph output → Silhouette plot** to compare cluster counts, or enable **Output → Silhouette data** alongside the dendrogram or heat map. Trama uses the fitted tree and the chosen distance metric on the same scaled data. It evaluates cuts in merge order up to one fewer cluster than the number of observations. The one-cluster score is blank because it has no alternative cluster. Singletons contribute zero. For clustering in both directions, rows and columns each have their own results and graph panel. Compatible saved silhouette graphs link to the matching Merges result and recalculate with it when the direction contains at least two cluster counts.

Choose **Graph output → Gap plot** to compare within-cluster dispersion with simulated reference data. To keep the current figure, enable **Output → Gap data**. The **Output** page also lets you choose the reference method, 5–100 reference datasets and a seed. With either method, the same inputs and seed give the same results regardless of the number of processes.

- **Hierarchy fitted to reference samples** is the default. It draws uniform samples over the ranges of the scaled input variables and fits each with the same linkage and distance as the observed tree. It uses within-cluster sums of squares and reports **Gap SE**, the reference log standard deviation multiplied by √(1 + 1/B), where B is the number of samples.
- **K-means in principal component ranges** draws uniform samples over the uncentered component ranges of the scaled data and projects them back to the original axes. It fits each reference with Hartigan–Wong at each eligible cut. Dispersion is the sum of squared pairwise distances in each cluster divided by that cluster's size, summed over clusters. It reports the population standard deviation of the simulated logs as **Gap SD**. The method supports Euclidean and Manhattan distances within a work budget that depends on the data dimensions and number of references.

The report gives the observed log dispersion, mean reference log dispersion and their difference (Gap). The chosen count is the first with Gap(k) at least Gap(k + 1) minus the uncertainty displayed at k + 1. If no adjacent pair satisfies the rule, Trama marks the largest count with a defined Gap. A cut with zero dispersion leaves the corresponding log and Gap undefined.

Compatible saved Gap plots link to their matching Merges results and recalculate with 100 component references and seed 1. Plots outside the supported settings or work budget retain the saved values and error bars when available. Selecting a Gap plot generates its data table automatically. A linked plot uses its source tree and reference settings.

Choose **Graph output → Clustered data plot** to show observations in their original units, colored according to the count or height cut. Trama uses the first two measurements along each fitted direction. With one measurement, it plots that measurement against the cluster number. An uncut direction is omitted when the other direction has a cut. With many clusters the plot uses a numeric color scale. To choose another pair of measurements, run **Scatter / confidence ellipse** from an **Assignments** result and select the coordinates and grouping column.

On the clustered data plot, double-click an isolated point to select its row or column in the worksheet. When points overlap, choose the observation from the list and use **Show source row** or **Show source column**. This works in the analysis graph and in a linked hierarchy graph whose analysis uses a data worksheet. References follow their observations when rows are reordered or other columns are inserted.

In a standalone or linked dendrogram, double-click a leaf or its visible label to select the corresponding observation. It uses the displayed leaf order, including optimal ordering, and works with either orientation and with or without a cut.

In the clustered data heat map, click a tile to find its original row and column. Double-click it or choose **Show source cell** to select the cell in the worksheet. This also works when the colors show centered or standardized values.

In a row or column distance heat map, selecting a tile shows its distance and the pair of worksheet observations. Double-click to choose either observation, or use **Show source observations**. Double-clicking a diagonal tile opens its single observation directly.

Nel **Grafico dei dati per gruppo**, fai doppio clic su un punto isolato per selezionare la riga o la colonna nel foglio. Se più punti si sovrappongono, scegli l’osservazione dall’elenco e premi **Mostra riga sorgente** o **Mostra colonna sorgente**. Il comando è disponibile nel grafico dell’analisi e nel grafico gerarchico collegato quando l’analisi parte da un foglio dati. I riferimenti seguono le osservazioni dopo il riordino delle righe o l’inserimento di altre colonne.

Nel dendrogramma principale o collegato, fai doppio clic su una foglia o sulla sua etichetta visibile per selezionare l’osservazione corrispondente. Il comando segue l’ordine che vedi, compreso quello ottimale, e funziona in entrambi gli orientamenti, con o senza taglio.

Nella mappa di calore dei dati raggruppati, fai clic su un riquadro per conoscere la riga e la colonna di origine. Fai doppio clic sul riquadro o scegli **Mostra cella sorgente** per selezionarla nel foglio. Il comando funziona anche quando i colori rappresentano valori centrati o standardizzati.

Nelle mappe delle distanze fra righe o fra colonne, seleziona un riquadro per vedere la distanza e le due osservazioni. Fai doppio clic oppure usa **Mostra osservazioni sorgenti** per scegliere quale raggiungere nel foglio. Sulla diagonale il doppio clic apre direttamente l’unica osservazione.

A compatible imported scatter plot keeps its coordinates, marker colors and saved axes when you change the cut. When more than 40 groups are visible, the group numbers appear on a color scale. The coordinates and group labels remain available in the results table.

## Working with an imported analysis

1. Open the imported analysis or graph in the project navigator.
2. Use **Change parameters** to edit clustering direction, transforms, cuts or output options.
3. Edit or exclude a source cell. The native result recalculates from the eligible rows and columns.
4. Save the project as `.alab` to retain the editable recipe, native graph style and exclusions.

Saved result snapshots remain independent of the native calculation and keep their original values. They can be useful for reviewing the imported project after source edits.

To add another view, select **Merges** (or **Row Merges** or **Column Merges** when clustering both directions) and choose **Analyze this result… → Hierarchy graph**. Choose the figure and, for a dendrogram, clustered data, elbow, silhouette or Gap plot, the axis. The graph uses the fitted tree, then updates when the worksheet or clustering parameters change. If a change removes its input result sheet, use **Change input result…** to choose the current Merges sheet.

In Classic Qt, open a linked **Clustered data plot** and choose **Confidence overlays…** (**Ctrl+Alt+E**). Add a data ellipse, a confidence region of the mean or a convex hull. Choose one contour per cluster or a pooled contour for each visible panel. The settings use its two plotted coordinates in the original units. The **Confidence overlays** table reports centers, sample sizes and groups with insufficient geometry. Editing the settings reuses the fitted tree and cut.

In Classica Qt, apri un **Grafico dei dati per gruppo** collegato e scegli **Ellissi e contorni…** (**Ctrl+Alt+E**). Puoi aggiungere un’ellisse dei dati, una regione di confidenza della media o un inviluppo convesso. Puoi scegliere un contorno per gruppo oppure uno comune per ogni pannello visibile. Si usano le due coordinate del pannello nelle unità originali. La tabella **Contorni di confidenza** riporta centri, numerosità e i gruppi per cui il contorno non si può calcolare. Modificare le impostazioni riusa l’albero e il taglio già calcolati.

To choose coordinates, open **Change parameters** on the linked clustered data plot and go to **Coordinates**. Select two variables for the row panel, or two observations for the column panel. The automatic choices use the first two available dimensions. A manually selected component follows its worksheet variable or observation through a reorder. If a selected component is no longer available, choose another in the same control.

Per cambiare le coordinate del grafico collegato, apri **Modifica parametri** e vai su **Coordinate**. Scegli due variabili per il pannello delle righe o due osservazioni per il pannello delle colonne. In automatico si usano le prime due coordinate disponibili. Una scelta esplicita segue la sua variabile o osservazione quando riordini il foglio. Se la coordinata viene meno, il campo te lo segnala e puoi sceglierne un’altra.

## Limits

The native figure uses Trama's graph presentation. Complex palette settings, exact label positions and drawing objects are outside the supported settings above. The importer reports unavailable saved views. Additional saved cut methods, linkages or distances that the converter does not recognize stay as saved content where available.

These additions concern supported hierarchical analysis metadata in ZIP project files. They do not add general binary-project recipe restoration or external-format save support.

## Native Windows preview

![Editable imported heat map and both clustering trees in Trama, using a synthetic project.](media/hierarchical-import/modern-windows.png)

Unedited capture of the Windows 0.80 beta portable, optional Modern theme, 96 DPI. Source data are synthetic. The native graph uses Trama styling; the saved result snapshot is retained separately. Accepted application source: `74a5d75dff56bde4f2088afa6064033678db8e9e`.

### Verifica su Windows delle scale dei dendrogrammi

Nel progetto GeneExpression la scala delle righe ha sei tacche, da 0 a 10 a passi di 2. Quella delle colonne ne ha cinque, da 0 a 20 a passi di 5. Nel progetto Cities le sei tacche delle righe vanno da 0 a 2,5 a passi di 0,5. Le posizioni e i numeri esportati in SVG sono stati confrontati con i valori salvati in entrambi i progetti, sia all'importazione sia dopo la riapertura del file Trama.

Nel dendrogramma autonomo di Cities il titolo della distanza è nascosto. L'editor permette di mostrarlo in anteprima, annullare o applicare la modifica conservando tutte e sei le tacche. Nella mappa dello stesso progetto i numeri della scala laterale ruotano quando lo spazio si riduce. Su Windows lo spazio minimo misurato tra due numeri vicini è di 1,06 pixel nella finestra da 1000 × 700 e di 14,42 pixel in quella da 1500 × 900.

Le etichette delle categorie mantengono il carattere, la dimensione, il colore, il grassetto, la rotazione e la cadenza riconosciuti nel progetto. GeneExpression mantiene le otto intestazioni verticali a 11 punti; Cities mantiene le due intestazioni di colonna in grassetto anche se il clustering riguarda solo le righe. Nella finestra compatta l’anteprima di Cities mostra nove nomi distanziati, con tutte le 43 posizioni di riga. Allargando la finestra a 1500 × 900 compaiono quindici nomi. Lo zoom permette di leggere un tratto più piccolo. Con un intervallo fisso, l’esportazione conserva le etichette selezionate: scegliere un’altezza sufficiente per leggerle tutte.

[Vista Qt a 1000 × 700](media/hierarchical-distance/windows-1000.png) · [Vista Qt a 1500 × 900](media/hierarchical-distance/windows-1500.png)

Le barre dei colori riportano «Table values» e «Log₂(Fold Change)» sopra la scala, con i valori in Arial 12. I titoli, il pedice e i valori si conservano dopo la riapertura in Trama e nell’SVG. I limiti automatici seguono i dati ricalcolati. Nel dendrogramma delle colonne di GeneExpression, le cinque tacche rimangono alle distanze 0, 5, 10, 15 e 20. La finestra da 1000 × 700 mostra i due estremi per lasciare spazio alle scritte. A 1500 × 900 si leggono tutti e cinque i numeri. [GeneExpression in Vetro su Windows a 1000 × 700](media/hierarchical-distance/windows-gene-1000.png)

Nel dendrogramma autonomo di Cities ogni nome rimane associato alla propria foglia. Tutti e 43 i nomi si esportano in Arial 11, neri e ruotati di 90°. La legenda riprende i cinque gruppi nell’ordine salvato. Ogni simbolo usa il colore dei rami assegnati al suo gruppo. Modificando la palette dall’editor gerarchico, la legenda si aggiorna con i rami. **Formato legenda** permette di cambiare titolo, voci e ordine.

In Classica Qt, dopo aver applicato un taglio, apri **Rami per cluster** nell’editor gerarchico e scegli il cluster. Puoi regolare colore, spessore, tratteggio e opacità. I campi vuoti e l’opzione **Usa lo stile dell’albero** riprendono lo stile generale, che si applica anche ai rami misti. Gli alberi di righe e colonne hanno impostazioni indipendenti. La legenda del dendrogramma mostra gli stessi tratti. Le impostazioni seguono il numero visualizzato del cluster e si salvano con la figura in ALAB 49.

Su Windows a 1000 × 700 l’anteprima mostra 22 nomi distanziati. A 1500 × 900 mostra tutti e 43. Il collaudo ha confrontato i 42 rami, le cinque voci della legenda e i 43 nomi nell’originale e dopo salvataggio e riapertura in Trama.

[Albero di Cities a 1000 × 700](media/hierarchical-distance/windows-cities-tree-1000.png) · [Albero di Cities a 1500 × 900](media/hierarchical-distance/windows-cities-tree-1500.png)

In the Classic Qt Options tab, **Define clusters** has separate switches for rows and columns. For each fitted axis, choose a cluster count or enter a cut height. Turning an axis switch off removes its cut. Switching it back on while editing restores the previous choice and value.
