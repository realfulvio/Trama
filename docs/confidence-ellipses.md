# Confidence ellipses by group

In **Scatter / confidence ellipse**, choose the X and Y columns and enable an overlay. The overlay can use the scatter groups, all complete XY pairs together, or a separate grouping column. A data ellipse describes scatter, while the confidence region of the mean describes uncertainty about its center.

From a scatter graph, PCA scores or a PCA biplot, choose **Ellipses and hulls…** in the graph controls or the **Change** menu. The shortcut is **Ctrl+Alt+E**. The dialog opens on the overlay settings. Use **Run analysis** to apply the change to the saved recipe.

For grouped overlays, choose **By group** for the fill, the border or both on **Fill and border**. Open **Edit group styles…** and select the group to edit. You can set its fill color and opacity, and its border color, opacity, width and pattern. Clear any field to restore the graph setting for that group. Opacity zero hides that part of the contour. The editor's **Cancel** button discards its edits.

Save the project to retain the overrides. Trama stores them with the grouping column and the underlying value, so numeric `1` and text `"1"` have separate styles. Changes to source values still recalculate each contour. The per-group settings apply whenever the corresponding fill or border is set to **By group**.

In the Qt analysis dialog, open **Fill and border → Edit group styles…** after choosing a grouping column and **By group** for the fill or border. Choose the group by its displayed value. Changing groups keeps your edits in the open dialog. **OK** returns them to the analysis and **Run analysis** confirms them. Cancelling either dialog discards its pending edits.

Confidence ellipses use linear coordinates. If either axis changes to a logarithmic or probability scale, the graph shows the observations and hides the ellipses and their center markers. The automatic ranges use the observations in this view. Return both axes to linear to display the same ellipses again. Convex hulls still follow the range rules for the chosen scales.

Nel grafico a dispersione, nei punteggi PCA e nel biplot PCA, scegli **Ellissi e contorni…** nei comandi del grafico oppure nel menu **Cambia**. La scorciatoia è **Ctrl+Alt+E**. La finestra si apre direttamente sulle impostazioni delle ellissi. Premi **Esegui analisi** per applicare le modifiche alla ricetta.
