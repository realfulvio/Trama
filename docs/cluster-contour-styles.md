# Stili indipendenti dei contorni per cluster

[English version](cluster-contour-styles.en.md) · [Ellissi di confidenza](confidence-ellipses.md)

Nei grafici collegati delle assegnazioni di **K-means** (`K-means assignment plot`) e del **clustering gerarchico** (`Hierarchy graph` con vista **Grafico dei dati per gruppo** / `Clustered data plot`), è possibile personalizzare l’aspetto di una singola ellisse, regione di confidenza della media o inviluppo convesso lasciando gli altri cluster sulle impostazioni globali del grafico.

## Come aprire l’editor

1. Dal grafico collegato delle assegnazioni, fai clic su **Ellissi e contorni…** nella barra dei comandi del foglio oppure in **Cambia → Ellissi e contorni…** (`Ctrl+Alt+E`).
2. Nella scheda **Ellisse**, scegli il tipo di contorno (**Ellisse dei dati**, **Regione di confidenza della media** o **Inviluppo convesso**) e mantieni il raggruppamento **Come i gruppi dei punti** (`Match point groups`).
3. Nella scheda **Riempimento e bordo**, imposta **Per gruppo** su **Riempimento**, **Bordo** o entrambi.
4. Fai clic su **Modifica stili per gruppo…**.

Il pulsante **Modifica stili per gruppo…** viene mostrato solo quando il contorno è per gruppo e almeno uno fra Riempimento e Bordo è impostato su **Per gruppo**. Con **Tutti i dati XY** (`All XY data`) si applica lo stile globale del grafico; con **Nessuno** o **Colore unico** resta attivo il comportamento globale per quel controllo.

## Campi e convalida

L’editor propone il selettore del gruppo (solo i gruppi effettivamente presenti nella vista) e i soli campi dei modi impostati su **Per gruppo**:

- **Riempimento**: colore (con selettore **Scegli colore…**) e opacità (`0`–`100%`).
- **Bordo**: colore (con selettore **Scegli colore…**), opacità (`0`–`100%`), spessore (`0,1`–`72` pt) e stile/tratteggio.

Regole di ereditarietà e convalida:

- Un campo vuoto eredita il valore globale del grafico.
- Impostare opacità `0` nasconde solo la componente scelta (solo il riempimento oppure solo il bordo) del gruppo selezionato.
- Ogni campo viene convalidato prima di cambiare gruppo, cambiare direzione o confermare con **OK**. In caso di errore compare il banner di errore, il focus si sposta sul campo errato e l’avviso scompare automaticamente appena quel campo viene modificato.
- Rimuovendo l’ultima personalizzazione rimasta (svuotando tutti i campi personalizzati), la chiave delle personalizzazioni viene rimossa dalla ricetta e il grafico torna allo stile globale.

## Ambiti espliciti e separazione dal dendrogramma

- **K-means**: ogni partizione `k` ha il proprio ambito (`k=2`, `k=3`, …). Lo stile del gruppo `2` in `k=3` resta indipendente dal gruppo `2` in `k=2`.
- **Clustering gerarchico**: le direzioni **Righe** (`row`) e **Colonne** (`column`) hanno due serie di stili indipendenti. Se la vista mostra una sola direzione, l’editor si apre direttamente su quella direzione; se la vista mostra entrambe le direzioni (**Tutti gli assi stimati**), l’editor include il selettore **Asse del raggruppamento gerarchico** per passare fra **Righe** e **Colonne**.
- **Conservazione su ambiti inattivi**: se una partizione `k` o una direzione non è attiva nella vista corrente (o se si passa temporaneamente a **Tutti i dati XY**, **Nessuno** o **Dendrogramma**), le personalizzazioni salvate vengono conservate nella ricetta e tornano attive quando l’ambito ridiventa disponibile.
- **Separazione dal dendrogramma**: gli stili dei contorni per cluster sono memorizzati nella ricetta del grafico (`Ellipse group styles`) e restano completamente separati dagli stili di foglie e rami del dendrogramma (`hierarchical`).

## Prestazioni, Annulla/Ripeti, salvataggio ed export

- **Nessun ricalcolo del modello**: cambiare lo stile dei contorni riusa il fit già stimato del modello K-means o gerarchico (0 nuovi fit) e lascia identici punti, coordinate e tabelle dei risultati (`Confidence overlays` e `Plot values`).
- **Annulla e Ripeti**: la conferma della finestra **Ellissi e contorni…** applica la bozza in un unico passo annullabile (`Ctrl+Z` / `Ctrl+Y`). **Annulla** nel dialogo lascia invariata la ricetta e ripristina la vista.
- **Salvataggio `.alab` e budget**: le personalizzazioni sono salvate nel progetto `.alab` nella chiave esistente `Ellipse group styles` con ambiti espliciti (`"k=<k>"` per K-means, `"row"` e `"column"` per il clustering gerarchico) e chiavi di gruppo tipizzate (`"int:<n>"`), entro il budget normalizzato già esistente di 512 record complessivi. Non è richiesta alcuna modifica incompatibile dello schema `.alab`.
- **Export vettoriale**: gli export **SVG** e **PDF** preservano colori, opacità, spessori e tratteggi vettoriali di ciascun contorno.

## Progetto di esempio e schermate

- Progetto riapribile: [Contorni-per-cluster.alab](examples/Contorni-per-cluster.alab)
- Grafico K-means (`k=3`, gruppo 2 personalizzato): [100_it_light_1024x768_kmeans_graph.png](media/cluster-contour-styles/100_it_light_1024x768_kmeans_graph.png)
- Editor stili per gruppo K-means: [100_it_light_1024x768_kmeans_group_dialog.png](media/cluster-contour-styles/100_it_light_1024x768_kmeans_group_dialog.png)
- Grafico gerarchico con direzioni indipendenti: [100_it_light_1024x768_hierarchy_graph.png](media/cluster-contour-styles/100_it_light_1024x768_hierarchy_graph.png)
- Editor stili gerarchico con selettore direzione: [100_it_light_1024x768_hierarchy_group_dialog.png](media/cluster-contour-styles/100_it_light_1024x768_hierarchy_group_dialog.png)
- Convalida in linea e tema scuro EN: [100_it_light_1024x768_validation_error.png](media/cluster-contour-styles/100_it_light_1024x768_validation_error.png) · [100_en_dark_1024x768_kmeans_group_dialog.png](media/cluster-contour-styles/100_en_dark_1024x768_kmeans_group_dialog.png)
