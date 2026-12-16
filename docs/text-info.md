# Importare costanti e note insieme ai dati

Con **File → Importa dati…** scegli il [CSV di esempio](media/text-info/example.csv). Nella scheda **Info e note** controlla il nome della tabella, le costanti, le note e l’anteprima. Conferma con **Importa**. La tabella Signal contiene due misure. Il foglio Info associato conserva il codice di lotto `0017` con entrambi gli zeri.

- I blocchi `<Info>`, `<Notes>` e `<Title>` sono facoltativi. Scrivi ogni marcatore di apertura e chiusura su una riga separata prima dei dati, nell’ordine che preferisci. Il titolo vale per la tabella dati. Per leggere tutto come dati disattiva **Leggi i marcatori a inizio file**.
- Per le costanti usa un nome e un valore per riga. Sono ammessi virgola, punto e virgola e tabulazione. Racchiudi tra virgolette i campi che contengono il separatore.
- Per un file senza marcatori scegli **Righe del file** separatamente per le costanti e le note. Conta da 1 e includi gli estremi. Tutte le righe fino alla fine dell’ultimo intervallo vengono escluse dai dati, anche quelle tra i due intervalli. Controlla l’anteprima prima di importare.
- La destinazione predefinita è un nuovo foglio Info associato alla tabella. Se scegli un foglio esistente, Trama ne conserva l’associazione, aggiorna i valori con lo stesso nome, aggiunge le altre costanti e accoda le note. I nomi ambigui bloccano l’importazione.

L’importazione con queste opzioni crea una copia. Per mantenere un collegamento aggiornabile importa un file con i soli dati.

### Controllare le righe prima di importare

**File originale** mostra le righe fisiche, incluse intestazioni, righe vuote e sezioni Info. Se una riga è lunga, selezionala e scorri il testo nel campo sotto la griglia. Usa questi numeri di riga per indicare gli intervalli di costanti e note. **Apri file** usa l’applicazione predefinita. Se modifichi il file, annulla e riavvia l’importazione per rileggere il contenuto.

**Anteprima filtrata** mostra i campi selezionati prima del riconoscimento del tipo di colonna. Un campo tra virgolette che occupa più righe del file resta una sola cella. **Solo le prime 500 righe** e **Tutte le righe** cambiano solo la vista. Per limitare l’importazione usa i campi **Prima**, **Ultima** e **Salta dopo ciascuna**.

### Formattare le note

Nel foglio Info scegli **Cambia → Formato delle note…**. Per una nota flottante, fai clic destro sul testo e scegli **Formato delle note…**. Per regolare rientri, tabulazioni e interlinea di una parte della nota, seleziona il testo e attiva **Solo il paragrafo corrente o quelli selezionati**. Se i paragrafi hanno già misure diverse, questa opzione è attiva all’apertura. Disattivala per uniformare tutta la nota o cambiare il testo a capo. Imposta il rientro sinistro a 0,25 pollici e la prima riga a −0,125 per ottenere un rientro sporgente. Se disattivi **Testo a capo**, puoi scorrere in orizzontale. In stampa il testo va a capo sul margine della pagina.

Per inserire un simbolo, posiziona il cursore nella nota e scegli **Inserisci → Carattere**. Se hai selezionato del testo, il simbolo lo sostituisce. Puoi scegliere una categoria, usare un simbolo recente o inserire il codice Unicode. **Cambia → Carattere delle note…** modifica la selezione o il testo che digiterai.

L’anteprima mostra il testo con il carattere, le dimensioni, il colore e gli effetti scelti. Puoi combinare grassetto, corsivo e sottolineato con apice o pedice. **Automatico** ripristina il colore del tema. L’allineamento riguarda i paragrafi interessati. Se la selezione contiene stili diversi, le caselle con un trattino indicano gli effetti presenti solo su parte del testo. Le proprietà che lasci invariate vengono conservate. **OK** applica le modifiche alla selezione e un solo **Annulla** le ripristina.

### Filtri righe

Per importare solo una fase di una misura, nella scheda **Filtri righe** imposta l’inizio e la fine. Trama cerca la prima riga iniziale nell’intervallo scelto in **Dati**, poi cerca la prima riga finale a partire da quella iniziale. Entrambe sono incluse. **Salta le righe corrispondenti** scarta anche gli eventuali estremi che soddisfano la sua condizione. **Salta dopo ciascuna** si applica per ultimo.

Puoi filtrare su una colonna del file che non importerai. Il testo distingue maiuscole e minuscole, ignora gli spazi esterni e conserva gli zeri iniziali. I confronti numerici usano il separatore decimale scelto. I codici mancanti valgono come celle vuote. Un estremo introvabile o una selezione vuota bloccano l’importazione e l’aggiornamento.

Nei file collegati le intestazioni univoche identificano le colonne anche dopo uno spostamento. Senza intestazione o con nomi ripetuti conta la posizione. Se un nome salvato manca o si ripete, controlla il filtro in **Cambia origine…**. Le versioni prive di questi filtri aprono la copia dei dati senza aggiornare il collegamento.

### Separare le misure per gruppo

In **Importa dati…** o **Incolla speciale…** apri **Colonne** e attiva **Separa per numero di gruppo**. Scegli una colonna per i valori e una diversa per i numeri interi dei gruppi. Negli appunti conta le colonne da 1 a partire dal bordo sinistro della selezione copiata.

Se le misure `12, 11, 21, 22` hanno i codici `9, 7, 7, 9`, la prima colonna contiene 11 e 21, la seconda resta vuota per il gruppo 8 e la terza contiene 12 e 22. Trama mantiene l’ordine delle misure in ciascun gruppo. Un valore mancante conserva il posto. Un codice di gruppo mancante o frazionario ferma l’operazione e indica la riga da correggere.

I filtri sulle righe si applicano prima del raggruppamento. La separazione sostituisce le impostazioni di intervallo e salto delle colonne. **Controlla l’area di incolla** perché anche le celle vuote sostituiscono i valori presenti. Se attivi **Escludi con \***, i marcatori iniziali e finali determinano le esclusioni nell’area incollata. **Annulla** ripristina anche le esclusioni precedenti.

### Disporre i dati nel foglio

Apri **Disposizione** in **Importa dati…** o **Incolla speciale…**. I filtri e la separazione per gruppo vengono applicati prima della disposizione. Con **Salta le righe vuote** Trama elimina solo le righe in cui tutti i campi selezionati sono vuoti o mancanti. Lo zero rimane un dato.

- **Mantieni l’ordine originale** conserva le colonne e le intestazioni.
- **Trasponi** trasforma ogni riga in una colonna.
- **Riempi per righe** legge da sinistra a destra, poi continua sulla riga seguente. Per sistemare 30 misure in triplicati scegli 3 **Valori per riga** e attiva **Righe per blocco** con valore 5. Otterrai cinque righe e sei colonne. Nella prima riga troverai 1, 2, 3, 16, 17 e 18.
- **Riempi per colonne** legge i valori nello stesso ordine e li inserisce dall’alto in basso. Con tre valori per colonna, la quarta misura finisce in cima alla seconda colonna.

Le nuove colonne ricevono nomi progressivi. Controlla l’anteprima prima di confermare. Un blocco incompleto può incollare anche celle vuote. Per partire da una posizione diversa dalla cella attiva, in **Incolla speciale…** seleziona **Scegli un’altra cella iniziale**. Conta righe e colonne da 1. Le righe nascoste vengono saltate.

Quando aggiorni un file collegato, Trama usa l’ordine salvato delle colonne di origine. Se cambiano i gruppi o il numero delle colonne di destinazione, verifica la disposizione in **Cambia origine…**. Per scegliere un nuovo intervallo di colonne disattiva **Mantieni l’ordine salvato delle colonne**. Nelle versioni precedenti i dati così disposti restano disponibili come copia scollegata.

### Valori esclusi nei file di testo

In **Valori** attiva **Escludi con \*** per importare `*2,5` e `2,5*` come valori esclusi. Con **Prima o dopo** Trama riconosce entrambe le posizioni. Con **Solo dopo** mantiene l’asterisco iniziale come testo. Lascia disattivata la casella per conservare gli asterischi letterali. Il codice mancante ha la precedenza dopo la rimozione del marcatore.

I collegamenti salvati con la vecchia opzione continuano a usare **Solo dopo**. Se apri un nuovo collegamento **Prima o dopo** in una versione che non lo supporta, ritrovi i dati e le esclusioni senza il collegamento.

### Incollare nel foglio aperto

Seleziona la prima cella di destinazione e scegli **Modifica → Incolla speciale…**. I dati negli appunti devono avere colonne separate da tabulazioni. Scegli i marcatori o le **Righe degli appunti** per costanti e note. I filtri sulla destra contano le righe dei dati rimasti. Puoi usare un nuovo foglio Info o uno già associato alla tabella di destinazione. La tabella conserva il nome corrente anche in presenza di `<Title>`.

**Annulla** ripristina celle e foglio Info in un solo passo. Se hai modificato nel frattempo il contenuto del foglio Info, Trama blocca il ripristino per proteggere le modifiche successive.

# Import constants and notes with your data

Choose **File → Import data…** and open the [sample CSV](media/text-info/example.csv). On **Info and notes**, review the table name, constants, notes and data preview. Select **Import**. Signal contains two measurements. The linked Info sheet keeps both leading zeros in batch code `0017`.

- The optional `<Info>`, `<Notes>` and `<Title>` blocks can appear in any order before the data. Put each opening and closing tag on its own line. The title names the data table. Clear **Read tags at the start of the file** to read the entire file as data.
- Use one name and value per line. Separate them with a comma, semicolon or tab. Quote fields containing the separator.
- For untagged files select **File lines** separately for constants and notes. Line numbers start at 1 and include both endpoints. All lines through the last range are excluded from the data, including gaps between ranges. Check the preview before importing.
- The default destination is a new Info sheet linked to the table. An existing sheet keeps its association. Matching names update existing values. New constants and notes are appended. Ambiguous names block the import.

These options import a single copy. Use a file containing only data for a refreshable link.

### Checking rows before import

**Source file** displays physical lines, including headers, blank lines and Info sections. Select a long line and scroll through its full text below the grid. Use these line numbers when setting ranges for constants and notes. **Open file** uses the default application. If you edit the file, cancel and restart the import to read the changes.

**Filtered preview** shows the selected fields before column type detection. A quoted field spanning multiple file lines remains one cell. **First 500 rows only** and **All rows** affect just the view. To limit the import itself, use **First**, **Last** and **Skip after each**.

### Format notes

On an Info sheet choose **Change → Notes format…**. In a floating note, right-click the text and choose **Notes format…**. To set indents, tab stops and line spacing for part of a note, select the text and check **Only the current or selected paragraphs**. This option starts checked when paragraph settings differ. Clear it to apply the same settings throughout the note or change text wrapping. Try a left indent of 0.25 inches and a first line of −0.125 inches for a hanging indent. Turn off **Wrap text** to scroll horizontally. Printed notes always wrap to the page.

Place the cursor in a note and choose **Insert → Character** to insert a symbol or replace the selected text. Pick a category, reuse a recent symbol or enter a Unicode code. **Change → Notes font…** formats the selection or the text you type next.

The preview shows your text with the chosen font, size, color and effects. You can combine bold, italic and underline with either superscript or subscript. **Automatic** restores the theme color. Alignment applies to the affected paragraphs. A dash in a checkbox means that only part of the selection has that effect. Settings you leave untouched retain their original values. **OK** applies the changes to the selection and a single **Undo** restores it.

### Row filters

To load one phase of a measurement, set the start and end on **Row filters**. Within the range selected on **Data**, the first start match opens the interval. The first end match at or after that row closes it. Both endpoints are included. **Skip matching rows** can remove either endpoint too. **Skip after each** applies last.

You can filter on a file column outside the imported range. Text comparisons are case sensitive, ignore surrounding spaces and preserve leading zeros. Numeric comparisons use the selected decimal mark. Missing codes count as empty cells. A missing boundary or an empty selection stops the import or refresh.

Linked files use unique column headers even after columns move. Unnamed or repeated headers use positions. If a saved name disappears or becomes ambiguous, check the filter in **Change source…**. Versions without these filters open the data as an offline copy.

### Unstack measurements by group

In **Import data…** or **Paste Special…**, open **Columns** and select **Unstack by group number**. Choose one column for measurements and another for integer group numbers. For clipboard data, count columns from 1 at the left edge of the copied range.

For measurements `12, 11, 21, 22` with group numbers `9, 7, 7, 9`, the first column holds 11 and 21, the second is blank for group 8 and the third holds 12 and 22. Measurements retain their order within each group. A missing measurement keeps its position. A missing or fractional group number stops the operation and identifies the row to correct.

Row filters run before grouping. Grouping replaces the column range and skip settings. **Check the paste area** because empty cells also overwrite existing values. With **Exclude with \*** selected, leading and trailing markers determine the exclusions in that area. **Undo** also restores the previous exclusions.

### Arranging data in the worksheet

Open **Placement** in **Import data…** or **Paste Special…**. Row filters and unstacking run first. **Skip empty rows** removes a row only when all selected fields are empty or missing. Zero counts as a value.

- **Keep the original order** retains columns and headers.
- **Transpose** turns each row into a column.
- **Fill by rows** reads across each row from left to right. To arrange measurements 1 to 30 in triplicates, set **Values per row** to 3 and enable **Rows per block** with a value of 5. This gives five rows and six columns. The first row contains 1, 2, 3, 16, 17 and 18.
- **Fill by columns** reads in the same order and fills each column from the top. With three values per column, measurement four starts the second column.

New columns have sequential names. Review the preview before confirming. An incomplete block can paste blank cells. To start somewhere other than the active cell in **Paste Special…**, select **Choose a different starting cell**. Row and column numbers start at 1. Hidden rows are skipped.

When refreshing a linked file, Trama uses the saved input column order. If group numbers or the output column count change, review placement under **Change source…**. Clear **Keep the saved column order** to select a new range of columns. Earlier versions retain the arranged data as an offline copy.

### Excluded values in text files

Under **Values**, select **Exclude with \*** to import `*2.5` and `2.5*` as excluded values. Select **Before or after** to recognise both positions or **After only** to keep a leading asterisk as text. Clear the checkbox to keep literal asterisks. The missing code takes precedence after marker removal.

Existing links that used the old exclusion setting retain **After only**. Earlier versions open a new **Before or after** worksheet with its data and exclusions but without the link.

### Paste into the active worksheet

Select the first destination cell and choose **Edit → Paste Special…**. Use tabs between data columns. Choose tags or **Clipboard lines** for constants and notes. The filters on the right count the remaining data rows. Use a new Info sheet or one already linked to this table. The current table keeps its name even when the clipboard contains `<Title>`.

**Undo** restores the cells and the Info sheet in one step. If you have since changed the contents of the Info sheet, Trama blocks the restore to protect those later edits.
