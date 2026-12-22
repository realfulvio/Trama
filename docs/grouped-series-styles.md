# Stili di disegno per serie nei grafici raggruppati

Nei grafici raggruppati (**Grouped graph**) puoi scegliere un tipo di disegno specifico per ciascuna serie direttamente da **Formato grafico** (*Format Graph*), mantenendo l’impostazione globale come valore predefinito ereditato.

## Come funziona in Classica Qt

1. Apri il pannello **Formato grafico** (barra degli strumenti o menu *Cambia → Formato grafico…*) e seleziona la scheda **Aspetto** (*Appearance*).
2. Scegli la serie dall’elenco **Serie di dati** (*Data set*) e imposta **Disegno** (*Drawing*):
   - **Come il grafico** (*As graph*): eredita lo stile globale scelto nei parametri del grafico (**Barre** o **Centro e intervallo**).
   - **Barre** (*Bars*): disegna la serie come barre verticali con l’eventuale intervallo di errore.
   - **Centro e intervallo** (*Center and interval*): disegna solo il centro (simbolo) e l’intervallo.
   - **Linea e simboli** (*Line and symbols*): collega i centri della serie nell’esatta posizione orizzontale della serie (compreso lo scostamento in modalità *Affiancati*); le categorie prive di stima creano una lacuna che interrompe la linea senza spostare le altre categorie, mentre eventuali punti isolati restano disegnati con il proprio marcatore e intervallo.
3. Usa **Anteprima** (*Preview*) per aggiornare la vista in tempo reale senza confermare, **Applica** (*Apply*) per confermare o **Annulla** (*Cancel* / `Esc`) per scartare. Ogni conferma è reversibile con **Annulla** (`Ctrl+Z`) e **Ripeti** (`Ctrl+Y`).

In **Serie nel grafico**, scegli una serie e usa **Sposta in cima**, **Sposta su**, **Inverti ordine**, **Sposta giù** o **Sposta in fondo**. L’anteprima mostra il nuovo ordine. **Applica** lo salva nel grafico. La casella accanto al nome controlla la visibilità della stessa serie anche dopo uno spostamento. Con il focus sull’elenco, usa rispettivamente Alt+C, Alt+S, Alt+I, Alt+G e Alt+F.

In **Data sets on graph**, select a data set and use **Move to top**, **Move up**, **Reverse order**, **Move down** or **Move to bottom**. Check the preview and click **Apply** to save the order. The checkbox beside each name controls that data set’s visibility. With the list focused, the corresponding shortcuts are Alt+T, Alt+U, Alt+R, Alt+D and Alt+B.

## Modificare più serie insieme

In **Aspetto → Globale → Seleziona serie…** scegli quali serie modificare. I campioni accanto ai nomi mostrano il riempimento, il motivo e il bordo delle barre. **Pari** seleziona la seconda, la quarta e così via. Conferma con **OK**, cambia il campo desiderato e premi **Applica**. Per esempio, puoi accorciare i terminali delle barre d’errore delle serie pari conservando il colore di ciascuna.

![Selezione della seconda e della quarta serie su Windows al 150%](media/grouped-scope-it.png)

In English, open **Appearance → Global → Select data sets…**. Choose **Even** to select the second and fourth data sets in this example. Click **OK**, change the cap style, then click **Apply**. [English dialog on Windows](media/grouped-scope-en.png)

## Disposizione mista

Nei grafici raggruppati affiancati e sovrapposti, **Disposizione** imposta la posizione rispetto alla serie precedente nell’elenco. La prima serie apre il gruppo. Scegli **Come il grafico**, **Affianca**, **Sovrapponi**, **Impila** o **Distanzia**. La distanza lascia un margine aggiuntivo tra le barre. Una pila può essere affiancata a una barra indipendente o a un’altra pila.

Nei grafici a barre, **Inizia un blocco separato** ripete le categorie per le serie del nuovo blocco. **Sovrapponi con le barre corte davanti** condivide la posizione e lascia visibili le barre più corte sulla stessa scala. Quando più serie condividono la posizione su assi Y indipendenti, le barre corte restano visibili sulla propria scala. L’ordine delle serie stabilisce quale colore appare davanti dove le due scale si sovrappongono. Gli intervalli restano sopra le barre. Trama recupera entrambe le disposizioni dai PZF compatibili. Il salvataggio di queste opzioni richiede ALAB 33.

**Impila fino al cambio di asse** mantiene le barre nella stessa posizione. Le serie consecutive sullo stesso asse si sommano. Al passaggio da un asse all’altro la pila riparte da zero, anche quando si ritorna a un asse già usato. Il comando è disponibile in **Formato grafico → Aspetto**. Il salvataggio richiede ALAB 34.

Le pile accettano barre, con somme positive e negative separate. Una stima mancante lascia vuoto il segmento senza spostare le altre serie. Gli intervalli delle singole serie si spostano con la base del segmento. I punti delle repliche restano visibili fuori dalle pile. Il foglio numerico conserva i valori e gli intervalli di origine. Anteprima, Applica e Annulla valgono anche per la disposizione. I progetti con disposizione personalizzata richiedono ALAB 17.

Nei parametri del grafico, **Direzione dell’intervallo → Solo superiore** mostra la parte dell’intervallo sopra la stima. Il foglio dei risultati conserva entrambi i limiti. Questa impostazione richiede ALAB 18. Nei progetti ZIP e PZF compatibili, Trama recupera dal foglio di origine le pile affiancate con medie e SEM superiore, oltre ai limiti e alle etichette dell’asse supportati. Il grafico usa la formattazione di Trama.

Con **Solo inferiore**, l’intervallo termina alla stima. In **Formato grafico → Aspetto** puoi ereditare la direzione del grafico o scegliere entrambi i lati, solo quello superiore o solo quello inferiore per la serie selezionata. Le scelte sono disponibili quando hai impostato un intervallo nei parametri. L’anteprima e le esportazioni mantengono le scelte. La direzione per serie e l’opzione globale **Solo inferiore** richiedono ALAB 21.

Con le distanze asimmetriche o i limiti inseriti a mano, puoi lasciare vuota una delle due celle per ciascuna stima. Il grafico mostra il segmento verso l’estremo disponibile. Nel foglio dei risultati l’altro limite resta vuoto.

In **Formato grafico → Aspetto → Altre opzioni**, togli la spunta a **Mostra nella legenda** per escludere la voce della serie selezionata. Le barre e gli intervalli restano visibili. Se togli tutte le spunte, scompare anche il riquadro della legenda. Il progetto salva questa scelta in ALAB 40.

Se hai personalizzato il nome di una serie, selezionala e spunta **Ripristina il titolo della colonna in legenda**. L’anteprima mostra il titolo del foglio. Puoi togliere la spunta per rivedere il nome precedente oppure confermare con **Applica**. Anche i grafici raggruppati PZF compatibili mantengono le etichette personalizzate. Trama dispone le voci nella griglia della legenda seguendo le posizioni salvate, dall’alto in basso e da sinistra a destra a parità di altezza. Per salvare un ordine diverso da quello diretto o inverso serve ALAB 41.

![Ripristino del titolo della seconda serie nella legenda](media/grouped-series-title-it.png)

Nel riquadro **Barre di errore**, togli la spunta per nascondere gli intervalli della serie selezionata. Le stime e i limiti restano nel foglio dei risultati. Rimettendo la spunta ritrovi direzione, colore e spessore. Il salvataggio con intervalli nascosti richiede ALAB 39.

In **Formato grafico → Aspetto → Barre di errore**, scegli la serie e lo **Stile del terminale**. Le sei anteprime combinano il tratto continuo o tratteggiato con tre lunghezze (0, 4 e 8 pt). Per una misura diversa scrivi il valore in **Lunghezza dei cappucci (pt)**. Con una misura personalizzata puoi scegliere **Continua · Mantieni questa lunghezza** o **Tratteggiata · Mantieni questa lunghezza**. La direzione superiore, inferiore o doppia si imposta separatamente. Un progetto con intervalli tratteggiati richiede ALAB 43.

Nella stessa scheda, **Colore dell’intervallo**, **Spessore dell’intervallo** e **Lunghezza dei cappucci** formattano solo l’intervallo della serie. Lascia un campo vuoto per mantenere l’aspetto predefinito. Imposta i cappucci a zero per mostrare solo il segmento. La formattazione indipendente richiede ALAB 23.

Nei grafici raggruppati verticali, **Formato grafico → Aspetto → Asse dei valori** può assegnare una serie all’asse destro indipendente. L’asse destro è lineare e condivide le categorie con quello sinistro. Imposta titolo e limiti nella scheda **Assi**, raggiungibile anche con un doppio clic sull’asse destro. Ogni pila usa un solo asse dei valori. Per usare un asse destro collegato con conversione, mantieni tutte le serie a sinistra. Un asse destro indipendente richiede ALAB 25.

**Cambia → Ordine di disegno delle serie…** sposta le serie nel grafico. Le barre affiancate vanno da sinistra a destra, quelle impilate dal basso verso l’alto. La disposizione relativa segue la serie e si applica alla nuova precedente. La prima serie apre sempre il gruppo. La legenda ha un ordine proprio. Puoi invertire l’elenco, ripristinare l’ordine del foglio e usare Annulla o Ripeti. Un ordine personalizzato richiede ALAB 19. Il dialogo offre campioni, selezione multipla, trascinamento a blocchi e un’anteprima isolata di slot e pile: [Ordine di disegno delle serie con anteprima](series-drawing-order.md) ([English](series-drawing-order.en.md)).

In **Formato grafico → Serie nel grafico → Distanza dalla serie precedente**, puoi regolare lo spazio prima della serie selezionata (**Spazio normale** o **Personalizzato** da 0% a 500%, dove 100% conserva la distanza effettiva già calcolata inclusa l’eventuale regola relativa) e attivare **Mostra separatore** per tracciare una linea al centro della distanza risultante (sul confine con 0%), dietro le barre e senza voce in legenda, personalizzando **Colore**, **Spessore (pt)** e **Tratto**. La regolazione segue la serie quando cambi ordine; i controlli si disabilitano (conservando i valori) per la prima serie, l’inizio di un blocco, le posizioni condivise, le disposizioni globali impilate o sovrapposte e i grafici non a barre. Se una delle due posizioni adiacenti del confine è invisibile o priva di barre nella categoria, quel confine mantiene la spaziatura normale e non mostra il separatore (uno zero osservato è una barra presente). La funzione supporta anche grafici orizzontali, asse Y destro indipendente, layout collegati ed esportazione SVG/PDF/PNG, e richiede ALAB 45 (vedi l’esempio `docs/examples/Spaziatura-separatori-serie.alab`).

## Spaziatura delle barre

In **Formato grafico → Disposizione barre** attiva **Spaziatura personalizzata** per impostare la distanza tra barre adiacenti, lo spazio aggiuntivo tra gruppi e i margini prima e dopo le barre. Le misure sono percentuali della larghezza di una barra. **Spazio per valori mancanti** può riservare da zero alla larghezza intera di una barra. Una pila o un insieme di serie sovrapposte occupa una sola posizione. Uno zero osservato conta come valore.

L’anteprima mostra la geometria aggiornata. Il foglio numerico resta uguale. Per tornare alla disposizione automatica, disattiva **Spaziatura personalizzata**. L’impostazione segue il grafico nel layout e nell’esportazione. Il salvataggio con spaziatura personalizzata richiede ALAB 20.

Nella stessa scheda, scegli **Direzione delle barre → Orizzontale** per mettere i valori sull’asse X e le categorie sull’asse Y. I limiti, le etichette, le linee di riferimento e gli oggetti ancorati ai dati seguono gli assi. Le pile, la spaziatura e le opzioni degli intervalli restano disponibili. Il salvataggio con barre orizzontali richiede ALAB 22.

Nelle disposizioni senza pile, **Base delle barre** imposta il valore da cui partono le barre. Le stime e gli intervalli si leggono ancora nelle unità del foglio. Il campo vuoto usa zero. Una base personalizzata richiede ALAB 24.

## Formato di una singola barra

Fai clic destro su una barra oppure apri **Cambia → Formato singola barra…**. L’elenco indica la riga del foglio, la categoria e la serie. Puoi cambiare riempimento, bordo, spessore e motivo anche per un segmento impilato. I campi vuoti seguono la serie. **Ripristina barra** rimuove le modifiche della barra selezionata.

**Anteprima** mostra le modifiche prima di salvarle. **Applica** le registra in un solo passaggio che puoi annullare o ripetere. Il formato segue la riga quando la sposti, rimane in attesa se la barra scompare e si vede anche nei layout e nelle esportazioni. Le stime, gli intervalli e la legenda della serie restano uguali. Il salvataggio con formati individuali richiede ALAB 27.

## Aspetto delle barre di una serie

Nei grafici raggruppati apri **Formato grafico → Aspetto**, scegli la **Serie di dati** e vai a **Barre e riquadri**. Attiva **Motivo di riempimento** e scegli uno dei 19 campioni. Puoi regolare il colore del motivo separatamente dal riempimento. Le frecce passano alla serie precedente o successiva. Per estendere il formato alle altre serie a barre usa **Globale → Copia aspetto su tutte le serie a barre**.

Il motivo compare nell’anteprima, nella legenda e nelle esportazioni. **Applica** registra la modifica e tiene aperta la finestra. **Annulla** scarta le modifiche successive all’ultima conferma. Sui grafici a colonne e XY i controlli si trovano in **Serie → Aspetto delle barre**. Le singole barre mantengono le proprie personalizzazioni. I motivi aggiuntivi richiedono ALAB 38.

![Scelta di un motivo per la serie in Classica Qt su Windows](media/grouped-fill-patterns-it.png)

## Regole di compatibilità e persistenza

- Supporta sia **Affiancati** (*Interleaved*) sia **Sovrapposti** (*Superimposed*), sia con **Repliche grezze** (*Raw replicates*) sia con **Riepiloghi precalcolati** (*Precomputed summaries*).
- Con la disposizione globale **Impilati** (*Stacked*) o **Impilati al 100%** (*100% stacked*), oppure quando lo stile globale è **Osservazioni individuali** (*Individual points*) o **Intervalli flottanti** (*Floating range*), il selettore **Disegno** viene disabilitato con una nota esplicativa nella stessa scheda. Se nei parametri dell’analisi sposti il grafico verso una modalità incompatibile mentre esistono override per serie, Trama chiede conferma per ripristinare tutte le serie su **Come il grafico**.
- Ogni serie conserva la propria impostazione di legenda, i colori, la visibilità, l’etichetta (inclusi caratteri letterali come `$`) e formattazione anche riordinando le colonne selezionate, modificando i parametri compatibili e riaprendo il file `.alab`.
- I progetti con disegni specifici dei grafici raggruppati e disposizione globale usano ALAB 16. Le versioni precedenti dell’app che non lo supportano chiedono di aggiornare. L’esempio preparato prima di questa modifica si apre e viene aggiornato al salvataggio.
- I grafici e i layout conservano il disegno misto nell’export. SVG e PDF mantengono le serie vettoriali.

---

## English

In **Grouped graph** plots, you can assign a dedicated drawing mode to individual series from **Format Graph → Appearance**, while keeping the global **Graph style** as the inherited default.

1. Open **Format Graph → Appearance**, pick a **Data set**, and set **Drawing**: **As graph**, **Bars**, **Center and interval**, or **Line and symbols**.
2. Use **Preview** to inspect edits immediately, **Apply** to commit, or **Cancel** (`Esc`) to discard. Every change supports **Undo** (`Ctrl+Z`) and **Redo** (`Ctrl+Y`), preserves each series’ legend setting, keeps exact interleaved X positions, breaks lines cleanly at missing category estimates without shifting other categories, renders isolated markers and intervals, and persists across `.alab` save/reopen, Layout composition, and vector **PDF/SVG** export.
3. With **Stacked** / **100% stacked** placements or **Individual points** / **Floating range** global styles, **Drawing** is disabled with an inline explanation, and switching an analysis with overrides to an incompatible placement prompts before resetting series overrides to **As graph**.

Esempio riapribile: [Grafico-raggruppato-stili-serie.alab](examples/Grafico-raggruppato-stili-serie.alab)

With an interleaved or superimposed grouped graph, **Placement** controls the relation to the previous series. You can inherit the graph setting, use a separate slot, add extra spacing, overlay an independent bar, or stack the series. Stacks use bars and separate positive and negative sums. Individual intervals are translated with their bar segments. A missing value leaves its segment empty. Placement edits preserve the numeric table and are saved as ALAB 17.

For bar charts, **Start a separate block** repeats the categories for the series in the new block. **Overlay shorter bars in front** shares a position and keeps shorter bars visible on the same scale. When series share a position across independent Y axes, shorter bars remain visible within their own scale. Series order determines which color appears in front where the two scales overlap. Error bars remain above the fills. Trama recovers both arrangements from compatible PZF files. Saving either option requires ALAB 33.

**Stack until the value axis changes** keeps bars at the same position. Consecutive series on the same axis stack. Switching axes starts a new stack at zero, even when returning to an earlier axis. Choose the placement in **Format Graph → Appearance**. Saving it requires ALAB 34.

In the graph parameters, **Interval direction → Upper only** draws the portion above the estimate and keeps both limits in the results. This setting requires ALAB 18. For supported ZIP and PZF projects, Trama restores side-by-side stacks with means and upper SEM from the original worksheet, together with supported axis settings. The graph uses Trama’s formatting.

**Lower only** draws the portion below the estimate. In **Format Graph → Appearance**, each series can inherit the graph direction or use both sides, the upper side or the lower side. Set an interval type in the graph parameters to enable the selector. The choices appear in the preview and in exports. Per-series overrides and the global **Lower only** option require ALAB 21.

With asymmetric distances or entered limits, leave one endpoint cell empty to draw from the estimate toward the available endpoint. The missing endpoint stays empty in the result table.

In **Format Graph → Appearance → Additional options**, clear **Show in legend** to omit the selected series from the legend. Its bars and intervals remain visible. Clearing every entry removes the legend frame. Saving this choice requires ALAB 40.

To replace a custom caption, select the series and check **Revert legend to column title**. The preview shows the worksheet title. Clear the checkbox to recover the previous caption or choose **Apply** to confirm. Compatible grouped PZF graphs also retain custom legend captions. Trama places the entries in its legend grid in the order of their saved positions, top to bottom and left to right at the same height. A sequence other than forward or reverse requires ALAB 41.

Clear **Error bars** to hide the intervals for the selected data set. The results sheet retains its estimates and interval limits. Select the checkbox again to restore the previous direction, color and thickness. Saving hidden intervals requires ALAB 39.

In **Format Graph → Appearance → Error bars**, select a data set and choose **Cap style**. The six previews combine a solid or dashed stroke with cap lengths of 0, 4 and 8 pt. Enter a different value in **Cap length (pt)** for a custom length. For a custom length, choose **Solid · Keep this length** or **Dashed · Keep this length** to change the stroke. Use **Interval direction** to choose which ends to draw. Projects containing dashed intervals require ALAB 43.

Use **Interval color**, **Interval thickness** and **Cap length** to format the selected interval. Leave a field empty to keep its default. Set the cap length to zero to show just the segment. Independent interval formatting requires ALAB 23.

On a vertical grouped graph, use **Format Graph → Appearance → Value axis** to assign a series to an independent right axis. Both sides share categories. Set the title, scale and limits in **Axes**, or double-click the right axis to reach them. A stack uses one value axis and needs a linear scale. On the right logarithmic axis, estimates, intervals drawn and individual points must be positive. Bars start at 1 by default on this axis, or at the positive starting value set in **Bar arrangement**. The Results sheet retains the original estimates and interval limits. Keep the series on the left when using a linked right axis with unit conversion. Independent right axes require ALAB 25, or ALAB 26 with a logarithmic scale.

Use **Change → Series drawing order…** to arrange the plotted series. Side-by-side bars run left to right and stacks run bottom to top. Each relative placement follows its series and refers to the series that now comes before it. The first series always starts a group. The legend has its own order. You can reverse the list, restore worksheet order, and undo or redo edits. A custom order requires ALAB 19. The dialog now offers samples, multi-selection, block dragging and an isolated preview of real slots and stacks: [Series drawing order with preview](series-drawing-order.en.md) ([Italian guide](series-drawing-order.md)).

In **Format Graph → Data sets on graph → Distance from previous data set**, adjust the gap before the selected series (**Normal spacing** or **Custom** from 0% to 500%, where 100% keeps the effective gap including relative placement) and enable **Show separator** to draw a vertical line (or horizontal on horizontal bar charts) at the midpoint of the resulting gap (on the border at 0%), behind the bars and excluded from the legend, choosing **Color**, **Thickness (pt)**, and **Line style**. The setting follows the target series when reordered; controls are disabled while preserving values for the first series, block starts, shared positions, globally stacked/superimposed layouts, and non-bar graphs. Whenever either adjacent boundary position is hidden or lacks bars in a category, that boundary keeps normal spacing and omits the separator (an observed zero counts as present). Supported on horizontal charts, independent right Y axes, linked layouts, and SVG/PDF/PNG exports; requires ALAB 45 (see example `docs/examples/Spaziatura-separatori-serie.alab`).

Use **Format Graph → Bar arrangement → Custom spacing** to set distances between adjacent bars, extra group spacing and the leading and trailing margins. Measurements are percentages of a bar’s width. **Space for missing values** can reserve between zero and one bar width. A stack or overlay shares one position, and an observed zero counts as data. The preview shows the adjusted graph. Custom spacing leaves the result table unchanged, follows the graph into layouts and export, and requires ALAB 20.

On the same tab, choose **Bar direction → Horizontal** to put the values on X and the categories on Y. Limits, labels, reference lines and data-anchored objects follow the axes. Stacks, spacing and interval options remain available. Horizontal bars require ALAB 22.

For charts without stacks, **Bar baseline** sets where the bars start. The estimates and intervals stay in the worksheet’s units. Leave the field empty to start at zero. A custom baseline requires ALAB 24.

### Format an individual bar

Right-click a bar or choose **Change → Format individual bar…**. Choose a bar by its worksheet row, category and series. Customize the fill, border, border width and fill pattern, including for a single segment in a stack. Empty fields inherit the series appearance. **Reset bar** removes the selected bar’s changes.

**Preview** shows what will change. **Apply** saves the edits as one step you can undo or redo. Formatting follows the worksheet row when you move it, is suspended if the bar disappears, and appears in layouts and exports. The estimates, intervals and series legend keep their original values and appearance. Individual bar formats require ALAB 27.

### Format the bars of a series

For grouped graphs, open **Format Graph → Appearance**, pick a **Data set**, and go to **Bars and boxes**. Enable **Fill pattern** to choose from 19 swatches. The pattern and the background have separate colors. Use the arrows to switch series or **Global → Copy bar appearance to all bar series** to share the style.

The preview, legend and exports show the selected pattern. **Apply** saves your edits and keeps the dialog open. **Cancel** discards edits made after the last confirmation. On column and XY graphs the controls are under **Series → Bar appearance**. Individual bars retain their overrides. The additional patterns require ALAB 38.
