# Confidence ellipses by group

In **Scatter / confidence ellipse**, choose the X and Y columns and enable an overlay. The overlay can use the scatter groups, all complete XY pairs together, or a separate grouping column. A data ellipse describes scatter, while the confidence region of the mean describes uncertainty about its center.

From a scatter graph, PCA scores or a PCA biplot, choose **Ellipses and hulls…** in the graph controls or the **Change** menu. The shortcut is **Ctrl+Alt+E**. The dialog opens on the overlay settings. Use **Run analysis** to apply the change to the saved recipe.

For grouped overlays, choose **By group** for the fill, the border or both on **Fill and border**. Open **Edit group styles…** and select the group to edit. You can set its fill color and opacity, and its border color, opacity, width and pattern. Clear any field to restore the graph setting for that group. Opacity zero hides that part of the contour. The editor's **Cancel** button discards its edits.

Save the project to retain the overrides. Trama stores them with the grouping column and the underlying value, so numeric `1` and text `"1"` have separate styles. Changes to source values still recalculate each contour. The per-group settings apply whenever the corresponding fill or border is set to **By group**.

In the Qt analysis dialog, open **Fill and border → Edit group styles…** after choosing a grouping column and **By group** for the fill or border. Choose the group by its displayed value. Changing groups keeps your edits in the open dialog. **OK** returns them to the analysis and **Run analysis** confirms them. Cancelling either dialog discards its pending edits.

Confidence ellipses use linear coordinates. If either axis changes to a logarithmic or probability scale, the graph shows the observations and hides the ellipses and their center markers. The automatic ranges use the observations in this view. Return both axes to linear to display the same ellipses again. Convex hulls still follow the range rules for the chosen scales.

Nel grafico a dispersione, nei punteggi PCA e nel biplot PCA, scegli **Ellissi e contorni…** nei comandi del grafico oppure nel menu **Cambia**. La scorciatoia è **Ctrl+Alt+E**. La finestra si apre direttamente sulle impostazioni delle ellissi. Premi **Esegui analisi** per applicare le modifiche alla ricetta.

On PCA scores and biplots, choose the center marker on **Overlays**. **Fill and border** sets the contour colors, opacity, border width and line pattern. **Automatic** fill uses the saved appearance when available and the standard PCA appearance otherwise. Explicit settings take precedence for the fields you change. The contour coordinates, PCA scores and variance are unaffected by styling.

Nei punteggi e nei biplot PCA scegli il simbolo del centro in **Contorni**. In **Riempimento e bordo** imposti colori, opacità, spessore e tratteggio del bordo. Il riempimento **Automatico** usa l’aspetto salvato se disponibile e quello predefinito della PCA negli altri casi. I campi che modifichi hanno precedenza. Le coordinate dei contorni, i punteggi e la varianza restano identici.

## Cluster assignment graphs

In the linked K-means and hierarchical cluster assignment graphs, choose **Ellipses and hulls…** and select an overlay. **Fill and border** controls colors, opacity, border width and line pattern. **Ellipse** also lets you show a center marker. Choose **By group** to use the point colors for the contours. When the overlay groups match the point clusters and at least one of **Fill** or **Border** is **By group**, **Edit group styles…** lets you override an individual cluster contour while leaving the remaining clusters on the global graph style. Overrides are scoped by partition (`k=<count>`) in K-means and independently by direction (`row` and `column`) in hierarchical clustering, remain separate from dendrogram branch/leaf styles, and reuse the existing fit without recalculating it. See [Cluster contour styles](cluster-contour-styles.en.md).

Nei grafici collegati delle assegnazioni K-means e del clustering gerarchico, scegli **Ellissi e contorni…** e seleziona un contorno. In **Riempimento e bordo** imposti colori, opacità, spessore e tratteggio del bordo. In **Ellisse** puoi anche mostrare un simbolo al centro. Con **Per gruppo** il contorno segue i colori dei punti. Quando il contorno è per gruppo e almeno uno fra **Riempimento** e **Bordo** è impostato su **Per gruppo**, il pulsante **Modifica stili per gruppo…** permette di personalizzare il contorno di un singolo cluster lasciando gli altri sulle impostazioni globali. Gli stili sono separati per partizione (`k=<count>`) nel K-means e per direzione (`row` e `column`) nel clustering gerarchico, restano distinti dagli stili di foglie e rami del dendrogramma e riusano il fit esistente senza ricalcolarlo. Vedi [Stili dei contorni per cluster](cluster-contour-styles.md).
