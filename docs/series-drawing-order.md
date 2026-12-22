# Ordine di disegno delle serie con anteprima

In Classica Qt apri **Cambia → Ordine di disegno delle serie…** (`Ctrl+Alt+Y`) per scegliere quali serie portare davanti quando i loro segni si sovrappongono. La finestra è disponibile per i grafici **XY series** e per i **Grouped graph**; l’ordine della legenda resta indipendente e non viene modificato.

## Elenco, campioni e ruoli

Le serie sono elencate dallo sfondo al primo piano. Ogni riga mostra un **campione reale** preso dall’handle della legenda: colore, simbolo, tratto, riempimento o motivo delle barre. Se il grafico non ha legenda, il campione usa lo stile effettivo dell’artista; se un tipo di serie non è riproducibile, compare un campione neutro con una nota.

Accanto al nome trovi il ruolo nella pila: **Sfondo**, **Livello N** o **Primo piano**. Nei grafici raggruppati il ruolo usa la semantica della disposizione: **Posizione N** per le barre affiancate e **Pila N** per quelle impilate. Su due assi compare anche il badge dell’asse (`Asse Y`, oppure `Asse Y sinistro`/`Asse Y destro` quando il selettore mostra due assi). Il nome completo, il ruolo e l’asse sono disponibili anche come testo accessibile e nel suggerimento della riga: titoli duplicati e nomi lunghi restano distinguibili, mentre il nome lungo viene accorciato al centro solo nella riga.

## Selezionare e spostare

- **Mouse:** fai clic per selezionare una serie. **Ctrl** aggiunge o toglie singole voci; **Maiusc** seleziona un intervallo.
- **Trascinamento:** trascina un blocco anche non contiguo. Una riga evidenziata mostra il varco di inserimento; se il puntatore esce dall’elenco il varco scompare. Rilasciare nello stesso posto, fuori dall’elenco, sulla finestra o su un altro asse non cambia l’ordine. Il trascinamento scorre da solo oltre la parte visibile.
- **Tastiera:** **Alt+Su/Giù** sposta di una posizione ogni blocco contiguo selezionato senza invertirne l’ordine; **Alt+Inizio/Fine** compatta tutte le voci selezionate all’estremo. I pulsanti **Sposta in cima**, **Sposta indietro**, **Sposta avanti** e **Sposta in fondo** eseguono le stesse operazioni, con **Sposta su/Giù** nella finestra raggruppata.
- **Focus e conferma:** all’apertura il focus è sull’elenco e la prima voce è selezionata. Con la prima voce selezionata, **Tab** raggiunge il pulsante di avanzamento; **Shift+Tab** torna all’elenco. **Invio** applica, **F1** apre l’aiuto delle scorciatoie, **Esc** chiude senza applicare (durante un trascinamento lo annulla) e la **X** chiude senza applicare. **Annulla** è tradotto anche dai traduttori Qt dell’app.
- Lo scorrimento, il focus e la selezione restano quelli dell’elenco dopo uno spostamento o un rilascio.

## Anteprima

![Le serie B e D si spostano insieme. D è in primo piano.](media/series-drawing-order/preview-it.png)

L’anteprima è un grafico separato, costruito dai dati già disegnati sulla figura viva; non è una seconda lista e non ricalcola statistiche. Mostra le stesse serie, colori, simboli, tratti e barre nell’ordine scelto:

- **XY:** la sovrapposizione si aggiorna nell’anteprima; su due assi ogni immagine riguarda solo le serie del proprio asse, quindi cambiare il sinistro non altera il destro. I punti comuni sono evidenziati dal colore della serie in primo piano.
- **Barre raggruppate:** l’anteprima ricostruisce gli slot o la pila reali, con la geometria che avrà il grafico confermato; per le barre impilate la base segue l’ordine.
- **Limiti dichiarati:** assi spezzati, barre d’errore, overlay di punti, scale non lineari, disposizioni raggruppate personalizzate o non a barre, serie molto lunghe campionate e serie temporaneamente assenti non sono rappresentati per intero. In questi casi compare una nota sotto l’anteprima e, dove possibile, uno schema semplificato con gli stili reali; la resa definitiva non cambia.

L’aggiornamento avviene dopo una breve pausa (circa 130 ms): modifiche rapide si condensano in un solo ridisegno e gli aggiornamenti superati vengono scartati. All’apertura l’anteprima mostra subito lo stato corrente. Le immagini logiche sono 360×240 per asse e restano leggibili anche a 1024×768; in una finestra larga l’anteprima sta a destra, in una stretta va sotto l’elenco con scorrimento. Se non c’è spazio, l’anteprima usa un’area scorrevole invece di comprimersi.

## Applicare, ripristinare, annullare

**Applica** conferma una sola operazione, annullabile e ripetibile con **Annulla**/**Ripeti**; se l’ordine non è cambiato non viene registrata alcuna modifica né eseguito un ricalcolo. **Ripristina** riporta la bozza all’ordine predefinito su tutti gli assi, senza applicare: **Annulla** o **Esc** dopo **Ripristina** non modificano il progetto.

La figura viva, lo stile salvato, la legenda e la cronologia non cambiano durante l’anteprima o il trascinamento: la conferma avviene solo alla chiusura. Se nel frattempo il progetto, il foglio, la figura, lo stile o la ricetta sono cambiati, la conferma viene scartata e nulla viene applicato. Le etichette e il contenuto della legenda restano invariati, così come il collegamento dei punti e degli intervalli. Le serie temporaneamente assenti conservano la loro posizione salvata quando si sposta una serie visibile.

Il salvataggio usa gli stessi campi di stile già esistenti (`xy_series_order` e `grouped_series_order`), quindi non introduce un nuovo formato: il riordino segue il grafico in layout, PNG, PDF e SVG e sopravvive a salvataggio e riapertura. Per i grafici XY un ordine personalizzato richiede ALAB 15; per i raggruppati ALAB 19.

## Esempio

Apri `docs/examples/Ordine-serie.alab` (dati interamente sintetici). Contiene:

- una serie XY a un asse A–F;
- un grafico XY su due assi (A–D a sinistra, E–F a destra);
- barre raggruppate affiancate e una variante impilata;
- barre d’errore con stili dedicati, assi spezzati, nomi con `$` e nomi lunghi, una chiave temporaneamente assente;
- un layout collegato con il grafico XY e le barre raggruppate.

Apri un grafico e scegli **Cambia → Ordine di disegno delle serie…**. La figura e la legenda restano quelle salvate finché non premi **Applica**.
